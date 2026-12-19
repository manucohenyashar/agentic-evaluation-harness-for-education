"""`ReviewService`: builds the budgeted queue, and closes sessions and runs."""

from __future__ import annotations

from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Callable, Mapping, Sequence

from .settings import (
    _calibration_knobs, often_changed_rate, REVIEW_DEFAULT_BANDS, REVIEW_DEFAULT_BUDGET_MINUTES,
)
from .errors import ReviewError, StaleReviewItemError
from .schema import _queue_id_for, REVIEW_QUEUE_STATEMENTS, REVIEW_STATEMENTS
from .records import (
    DRAW_OPEN,
    BlindSession,
    BuildEvent,
    CounterEmission,
    LabelRecord,
    QueryPlan,
    ResidualReport,
    ReviewGroup,
    ReviewItem,
    ReviewQueue,
    WriteRecord,
)
from .ranking import (
    _admitted,
    _ADVISORY_ROUTINGS,
    _EXCLUDED_ORIGINS,
    _expected_value,
    _fill_to_budget,
    _flag_reasons,
    _group_identical,
    _itemize,
    _items_shown_count,
    _JUDGED_MODE,
    _ranked_rows,
    _RESIDUAL_STATE,
    _score_id_of,
    _signature_of,
)
from .stored_rows import _row_mapping
from .actions import ActionsMixin
from .blind import BlindSamplingMixin
from .observability import ObservabilityMixin


def _cell_of(row: Any) -> tuple[str, str]:
    return (str(getattr(row, "submission_id", "") or ""), str(getattr(row, "criterion_id", "") or ""))


# --- the service ------------------------------------------------------------------------------------


class ReviewService(ActionsMixin, BlindSamplingMixin, ObservabilityMixin):
    """The review service: builds the budgeted queue, ranks it, and records the teacher's decisions
    as labels.

    Constructed by ``build_review`` (rung 0/1, over score rows in memory) or
    ``open_review`` (rung 2, over a stored run). The three §3.15 members #108
    owns are here with #110's label store (``label``, ``points_for_band``,
    ``edit_views``, ``act_from_view`` and the observability surface), plus
    #109's admission plan, write audit and residual reads (``admission_query``,
    ``write_audit``, ``scores``, ``labels_for``, ``end_session``/``close_run``)
    and #111's two samples (``blind_sample``/``submit_blind``,
    ``whole_grade_sample``) with the skip (``skip_blind_sample``) and the
    rendered blind flow (``render_blind_flow``).
    """

    def __init__(
        self,
        rows: Sequence[Any],
        *,
        actor: str = "teacher",
        clock: Callable[[], str] | None = None,
        catalog: Any = None,
        config: Any = None,
        blind_reserve_minutes: int | None = None,
        blind_n: int | None = None,
        whole_grade_n: int | None = None,
        default_budget_minutes: int | None = None,
        seed: int | None = None,
        administration_id: str | None = None,
        previous_administration: Any = None,
        store: Any = None,
        review_window_hours: float | None = None,
    ) -> None:
        self._rows = tuple(rows)
        self._rows_by_id = {_score_id_of(row): row for row in self._rows}
        self._actor_name = actor
        self._clock = clock or (lambda: datetime.now(timezone.utc).isoformat())
        # The points route (`FR-REVIEW-10`): a catalog attached at construction
        # is read per criterion; without one the declared default scale below
        # is read through the same mapping function (see the interpretations).
        self._catalog = catalog
        self._blind_reserve = blind_reserve_minutes
        self._blind_n = blind_n
        self._whole_grade_n = whole_grade_n
        self._default_budget = default_budget_minutes
        # #111's sampling: one seed per service, both samples draw from it; the
        # administration identity rides along for attribution and for the skip
        # report's context. `previous_administration` is held, never read: the
        # carry-forward RISK-08 forbids is a *value* a skip report could
        # present, and holding the earlier administration's result without
        # reading it is what makes `current_figure=None` an honest None.
        self._seed = seed
        self._administration_id = administration_id
        self._previous_administration = previous_administration
        self._store = store
        #: A store-backed service's judged cells, `(submission, criterion) -> (routing, band)`:
        #: what the blind sample draws from (`blind.py`, `_blind_population`).
        self._judged_cells: dict[tuple[str, str], tuple[str, str]] = {}
        self._cohort_ids: tuple[str, ...] = ()
        self._labels: list[LabelRecord] = []
        self._labels_by_id: dict[str, LabelRecord] = {}
        self._audit: list[WriteRecord] = []
        # -- observability bookkeeping (CT-REVIEW-18) -----------------------------------------------
        self._current_run_id: str | None = None
        #: The run a store-backed service was built for (FR-REVIEW-25, #867): what a label
        #: written before any queue build belongs to — never the cohort's id.
        self._scope_run_id: str | None = None
        self._run_labels: dict[str, list[LabelRecord]] = {}
        self._builds: dict[str, dict[str, Any]] = {}
        self._emissions: dict[str, list[CounterEmission]] = {}
        self._exhaustions: dict[str, list[str]] = {}
        self._acted: set[str] = set()
        self._versions: dict[str, int] = {}
        # -- #111's blind-flow bookkeeping ------------------------------------------------------------
        self._blind_sessions: dict[str, BlindSession] = {}
        self._blind_submitted: set[str] = set()
        self._blind_drawn: dict[str, int] = {}
        self._blind_answered: dict[str, int] = {}
        self._skipped_runs: set[str] = set()
        #: The storeless service's blind draws by run (#875). A store-backed service keeps
        #: none: its draw, seats, draw-time routing and drafts are read from the cohort file,
        #: so every console request sees the same draw.
        self._draws: dict[str, Any] = {}
        self._review_window_hours = review_window_hours
        self._whole_grade_draws = 0

    # -- the queue -----------------------------------------------------------------------------------

    def build_queue(
        self, run_id: str, budget_minutes: int, *, record: bool = True
    ) -> ReviewQueue:
        """Build the queue that fits the teacher's minute budget (FR-REVIEW-01).

        `record=False` builds the same queue and writes nothing. `FR-REVIEW-20` makes a build
        a writer — the shown items' `rank_score`, `est_seconds` and `shown_at` land on their
        queue rows — and `FR-CONSOLE-35` puts this call on a console screen, which is a READ
        (`FR-CONSOLE-01`: a console open during a run leaves the run identical). Rendering S9
        must therefore be able to ask for the figures without recording a build that never
        happened, and that is what this flag is for. Nothing else about the queue differs.

        Stage order is the contract, not an implementation detail
        (`CT-REVIEW-02`): the blind reserve is subtracted **before** anything is
        ranked, and the trace says so. The queue fills in rank order, takes what
        fits, and states what is left over — and never bills its own build
        seconds to the teacher (`CT-REVIEW-16`).
        """
        started = perf_counter()
        trace: list[BuildEvent] = []
        knobs = _calibration_knobs()

        admitted = self._admitted_rows()
        # FR-CONSOLE-89/19, FR-REVIEW-07 (#868): a cell drawn for the open blind sample, or
        # widened by the random arm, is not the teacher's to review, so it is neither counted
        # as flagged nor ranked, grouped or budgeted.
        held_out = self.held_out_cells(run_id)
        if held_out:
            admitted = [row for row in admitted if _cell_of(row) not in held_out]
        flagged_total = len(admitted)
        trace.append(BuildEvent(
            "count_flagged",
            f"{flagged_total} queued judged rows"
            + (f" ({len(held_out)} drawn or random-arm cells held out)" if held_out else ""),
        ))

        reserve = min(self._blind_reserve, budget_minutes)
        available_seconds = max(budget_minutes - reserve, 0) * 60
        trace.append(
            BuildEvent(
                "reserve_blind_minutes",
                f"{reserve} of {budget_minutes} minutes reserved; "
                f"{available_seconds}s spendable",
            )
        )

        ranked = _ranked_rows(admitted, knobs)
        trace.append(BuildEvent("rank_items", f"{len(ranked)} items ranked"))

        groups, leftovers = _group_identical(ranked, knobs)
        trace.append(
            BuildEvent(
                "group_identical_signatures",
                f"{len(groups)} groups over "
                f"{sum(len(group.members) for group in groups)} items",
            )
        )

        shown = _fill_to_budget([*groups, *leftovers], available_seconds)
        trace.append(
            BuildEvent(
                "truncate_to_budget", f"{len(shown)} entries shown within {available_seconds}s"
            )
        )

        residual = flagged_total - _items_shown_count(shown)
        trace.append(
            BuildEvent(
                "compute_residual", f"{residual} of {flagged_total} remain provisional"
            )
        )

        # CT-REVIEW-18's bookkeeping: this build is the run's queue as it now
        # stands, and its honesty pair is emitted together or not at all —
        # which is the shape the pairing assertion reads.
        self._current_run_id = run_id
        self._builds[run_id] = {
            "shown_items": _items_shown_count(shown),
            "flagged": flagged_total,
            "est_seconds": tuple(entry.est_seconds for entry in shown),
        }
        self._record_emission(
            run_id,
            ("review_items_shown", "review_items_flagged"),
            {
                "review_items_shown": _items_shown_count(shown),
                "review_items_flagged": flagged_total,
            },
        )
        if record:
            self._record_shown_rows(run_id, shown, knobs)

        return ReviewQueue(
            run_id=run_id,
            budget_minutes=budget_minutes,
            reserved_for_blind_minutes=reserve,
            flagged_total=flagged_total,
            shown=tuple(shown),
            residual_provisional=residual,
            groups=tuple(groups),
            build_seconds=perf_counter() - started,
            build_trace=tuple(trace),
        )

    def queue(
        self, run_id: str = "run-1", budget_minutes: int | None = None
    ) -> tuple["ReviewItem | ReviewGroup", ...]:
        """The built queue's shown entries, in presentation order: groups collapsed, single items
        as they are (design §3.15).

        ``build_review(store).queue()`` is the store form's declared read
        (the c05/c07/c09 consumer limbs' shape): no run id and no budget
        arrive, so the module's default budget governs. The residual header
        and the per-stage trace stay on ``build_queue`` — this is the queue's
        face, not its bookkeeping."""
        budget = (
            int(budget_minutes)
            if budget_minutes is not None
            else int(self._default_budget or REVIEW_DEFAULT_BUDGET_MINUTES)
        )
        return self.build_queue(run_id, budget).shown

    def flag_reasons(self, item: Any) -> tuple[str, ...]:
        """Why a queue item (or a stored row) is flagged, as `FLAG_REASONS` codes read from the
        ranking's own inputs (FR-REVIEW-03, FR-CONSOLE-91). The stored row is read rather than
        the item, whose boundary distance reads 0.0 where the row knows none."""
        row = self._rows_by_id.get(str(getattr(item, "score_id", ""))) or item
        return _flag_reasons(row, _calibration_knobs(), often_changed_rate())

    def is_stale(self, item: ReviewItem) -> bool:
        """Whether an action on `item`, at the version it carries, would be refused as stale
        (CT-REVIEW-15): the same check `act` and `act_on_group` make, asked before acting so a
        group action can name the members it cannot mark and mark the rest."""
        try:
            self._check_not_stale(item)
        except StaleReviewItemError:
            return True
        return False

    def held_out_cells(self, run_id: str) -> frozenset[tuple[str, str]]:
        """The run's cells the queue leaves out: the seats of an OPEN blind draw (read without
        settling it, so a `record=False` build writes nothing) and, over a store, the cells the
        random arm widened. Unreadable sources hold nothing out."""
        cells: set[tuple[str, str]] = set()
        try:
            draw = self._load_draw(self._draw_key(run_id))
        except Exception:  # noqa: BLE001 — no readable draw holds nothing out
            draw = None
        if draw is not None and draw.state == DRAW_OPEN:
            cells.update((str(seat.submission_id), str(seat.criterion_id)) for seat in draw.seats)
        cohort_id = self._writable_cohort() if self._store is not None else None
        if cohort_id is not None:
            try:
                for row in self._store.cohort(cohort_id).query(
                        REVIEW_STATEMENTS["select_run_random_arm_cells"],
                        run_id=str(self._draw_key(run_id))):
                    mapping = _row_mapping(row)
                    cells.add((str(mapping["submission_id"]), str(mapping["criterion_id"])))
            except Exception:  # noqa: BLE001 — a ledger without work units holds nothing out
                pass
        return frozenset(cells)

    def rank_queue_items(self, run_id: str) -> tuple[ReviewItem, ...]:
        """Every admitted item ranked best first, each with its `expected_value`, before the budget
        cuts the list (FR-REVIEW-03)."""
        knobs = _calibration_knobs()
        admitted = self._admitted_rows()
        ranked = _ranked_rows(admitted, knobs)
        return tuple(_itemize(row, knobs) for row in ranked)

    def group_signature(self, row: Any) -> dict[str, Any]:
        """The grouping signature: exactly the five declared components (CT-REVIEW-20). Fewer would
        group items that differ; more would never group anything."""
        return _signature_of(row)

    def admission_query(self, run_id: str = "run-1") -> QueryPlan:
        """The admission query as a plan (CT-REVIEW-05): the routing values it reads, the
        evaluation mode it requires, and the origins it can never reach.

        ``_admitted`` is the single predicate the plan restates — the in-memory
        filter executes it, and the store form runs it on every fetched row
        beneath its WHERE clause — so the plan cannot drift from what the
        service runs. The store's routing narrow is a declared SQL literal
        (SEC-15 permits no runtime assembly), matching this tuple by
        transcription rather than by construction; the mode and origin halves
        ride the predicate. The routings are both of the teacher's (`CT-AGG-06`'s
        ``queued``, plus the provisional family whose rows `CT-AGG-07` binds
        this module to surface); ``triage``, the operator's queue, is reachable
        by neither. The mode is gated on the evaluation-mode column
        (`FR-REVIEW-06`, `CT-DET-06`), not by convention.

        ``run_id`` is bookkeeping: the plan is the same over every run the
        service carries, and is stated for the run the caller names."""
        return QueryPlan(
            routing_values=tuple(_ADVISORY_ROUTINGS),
            evaluation_modes=(_JUDGED_MODE,),
            excluded_origins=tuple(sorted(_EXCLUDED_ORIGINS)),
        )

    # -- actions -------------------------------------------------------------------------------------

    def _record_shown_rows(self, run_id: str, shown: Sequence[Any], knobs: Any) -> None:
        """Write the build columns (FR-REVIEW-20) for the items this build showed.

        Best-effort against the store, and only there: the in-memory service has no
        `review_queue` to write to, and a queue build is a READ as far as the teacher is
        concerned — a store that refuses the write must not take the screen down with it."""
        if self._store is None:
            return
        cohort_id = self._writable_cohort()
        if cohort_id is None:
            return
        shown_at = self._clock()
        try:
            handle = self._store.cohort(cohort_id)
            with handle.transaction() as tx:
                for entry in shown:
                    for member in getattr(entry, "members", None) or (entry,):
                        submission_id = str(getattr(member, "submission_id", ""))
                        criterion_id = str(getattr(member, "criterion_id", ""))
                        if not submission_id:
                            continue
                        queue_id = _queue_id_for(run_id, submission_id, criterion_id)
                        tx.execute(
                            REVIEW_QUEUE_STATEMENTS["ensure_queue_row"],
                            queue_id=queue_id, run_id=run_id,
                            submission_id=submission_id, criterion_id=criterion_id,
                            reason="queued for review",
                        )
                        tx.execute(
                            REVIEW_QUEUE_STATEMENTS["record_shown"],
                            queue_id=queue_id, run_id=run_id,
                            rank_score=float(_expected_value(member, knobs)),
                            est_seconds=float(getattr(member, "est_seconds", 0.0) or 0.0),
                            shown_at=shown_at,
                        )
        except Exception:  # noqa: BLE001 — the queue still renders; the row is bookkeeping
            return

    def _record_queue_action(self, item: Any, action: str, label: Any) -> None:
        """Write the action columns (FR-REVIEW-20) for one item acted on."""
        if self._store is None:
            return
        cohort_id = self._writable_cohort()
        run_id = self._current_run_id or ""
        if cohort_id is None or not run_id:
            return
        submission_id = str(getattr(item, "submission_id", ""))
        criterion_id = str(getattr(item, "criterion_id", ""))
        if not submission_id:
            return
        try:
            handle = self._store.cohort(cohort_id)
            with handle.transaction() as tx:
                tx.execute(
                    REVIEW_QUEUE_STATEMENTS["record_action"],
                    queue_id=_queue_id_for(run_id, submission_id, criterion_id),
                    action=action,
                    new_band=getattr(label, "teacher_band", None),
                    new_points=getattr(label, "new_points", None),
                    acted_at=self._clock(),
                )
        except Exception:  # noqa: BLE001 — the label is the record of the decision either way
            return

    def _points_for_band(
        self,
        package_version_id: str | None = None,
        criterion_id: str | None = None,
        band: str | None = None,
    ) -> float:
        """Map a band to points through the one pinned mapping (FR-REVIEW-10, NFR-AGG-02). With a
        catalog attached, the criterion's own table is used (`PackageCatalog.points_for_band`);
        without one, the default scale (`REVIEW_DEFAULT_BANDS`). A band missing from the table
        raises `PackageError` rather than defaulting. `package_version_id`, when the item
        names one, binds the catalog's per-run cache to THAT version first: the catalog's
        band table is the current version's, which is the file's newest until a version is
        read — and a package with several versions (a key correction, a re-publish) would
        otherwise map the item's band against another version's table."""
        if band is None:
            raise ReviewError(
                "a score edit is a band selection; there is no band here to map"
            )
        if self._catalog is not None:
            if package_version_id:
                self._catalog.criteria(package_version_id)  # binds the per-run cache to v
            return self._catalog.points_for_band(criterion_id, band)
        from aeh import pkg as _pkg  # lazy: pkg's import graph must not pull review in

        return float(_pkg.points_for_band(REVIEW_DEFAULT_BANDS, band))

    # The public face, aliased to the body above. Deliberately an alias and not
    # a second definition: NFR-AGG-02 keeps the mapping *defined* in exactly
    # one module (aeh.pkg — CT-PKG-05's pinned mapping), and the artifact sweep
    # enforcing it reads the source.
    points_for_band = _points_for_band

    def close(self) -> None:
        """Release the store handle, if this service was opened over one."""
        if self._store is not None:
            self._store.close()
            self._store = None

    def _with_store(
        self,
        store: Any,
        cohort_ids: Sequence[str] = (),
        owning_cohorts: Sequence[str] = (),
        run_id: str | None = None,
    ) -> "ReviewService":
        """Attach the store handle (used by `open_review`), with the cohort ids, so a label written
        before any queue build can still be attributed to the only cohort, and never to an invented
        run (NFR-REVIEW-04)."""
        self._store = store
        self._cohort_ids = tuple(cohort_ids)
        #: The cohorts whose rows this service actually loaded — a subset of `cohort_ids`
        #: once a run scope is given, and what `FR-REVIEW-20`'s writes are addressed to.
        self._owning_cohorts = tuple(owning_cohorts)
        self._scope_run_id = run_id
        return self

    #: The run's declared criteria and their scoring models, attached when the service is
    #: built over a store. The PACKAGE is the authority on which criteria exist
    #: (`CT-SETUP-05`); the queue only knows which of them need a teacher.
    _declared_models: "Mapping[str, str]" = {}

    def scoring_model_for(self, criterion_id: str) -> str:
        """The criterion's stored scoring model for this service's run (FR-REVIEW-19).

        Raises for a criterion the run does not score, rather than answering `"atomic"`.
        The guess is the failure mode this replaces: a holistic criterion silently read
        as atomic is budgeted at half the minutes a teacher needs, and the queue that
        results overruns without ever reporting that it did."""
        declared = self._declared_models
        if criterion_id in declared:
            model = declared[criterion_id]
            if model:
                return str(model)
            raise ReviewError(
                f"criterion {criterion_id!r} is declared by this run's package version, "
                "but the version declares no model for it (FR-REVIEW-19). The "
                "model is the package's to declare; the review will not assume one."
            )
        for row in self._rows:
            if getattr(row, "criterion_id", None) != criterion_id:
                continue
            carried = getattr(row, "scoring_model", None)
            if carried:
                return str(carried)
            break
        raise ReviewError(
            f"criterion {criterion_id!r} is not declared by this run (FR-REVIEW-19)"
        )

    def _writable_cohort(self) -> "str | None":
        """The cohort the FR-REVIEW-20 columns are written to.

        The cohort whose rows this service actually loaded, when exactly one did — not
        `_attribution_run`, which answers "which run does a label belong to". Asking the store
        for a cohort keyed by a run id would create that cohort's file."""
        owning = getattr(self, "_owning_cohorts", ())
        if len(owning) == 1:
            return owning[0]
        if len(self._cohort_ids) == 1:
            return self._cohort_ids[0]
        return None

    # -- the write audit, and the residual's read path (#109) -----------------------------------------

    def write_audit(self) -> tuple[WriteRecord, ...]:
        """Every write this service's actions made, in order (CT-REVIEW-06).

        In the in-memory service the writes land on the service's own state —
        the label list and the acted set — and each ``WriteRecord`` names the
        store table that state stands in for: ``criterion_score`` for the
        reduction through the score row (the acted row leaves the flagged count
        *through* ``criterion_score``, never through a grade table — this
        module never writes a grade) and ``label`` for the label itself. #110's
        store writes keep the same tables, so the audit reads the same after."""
        return tuple(self._audit)

    def scores(self, run_id: str = "run-1") -> tuple[Any, ...]:
        """The run's still-flagged score rows: the admitted population minus what this service
        acted on (FR-REVIEW-08). This is what `build_queue` counts as `flagged_total`.

        States ride through exactly as stored. Review writes no state it did
        not decide: the residual's ``provisional_unreviewed`` mark is the
        producer's (``aeh.agg`` writes it when it routes the row), and the
        three prohibitions keep it that way — ``end_session`` and ``close_run``
        persist the residual by leaving it exactly where it stands. The acted
        rows' state updates are #110's store write; until then an acted row is
        visible through ``labels_for`` and has left the count through the
        acted set."""
        return tuple(self._admitted_rows())

    def labels_for(self, run_id: str = "run-1") -> tuple[LabelRecord, ...]:
        """The labels this service has written, in order. The residual's checks read this
        (FR-REVIEW-08, CT-REVIEW-15); `run_id` is only bookkeeping."""
        return tuple(self._labels)

    def end_session(self, run_id: str = "run-1") -> ResidualReport:
        """Close the sitting (FR-REVIEW-08). Everything unreviewed stays unreviewed: the acted set,
        the labels and each residual row's `provisional_unreviewed` state are untouched, so the
        next sitting still owes what this one did not finish. Nothing is changed; the report
        describes the moment."""
        return self._residual_report(run_id, moment="end_session")

    def close_run(self, run_id: str = "run-1") -> ResidualReport:
        """Close the run (FR-REVIEW-08). No residual row is finalized or given a label nobody
        entered, and `scores()` still returns every one of them. Nothing is changed; the report
        describes the moment."""
        return self._residual_report(run_id, moment="close_run")

    def _residual_report(self, run_id: str, *, moment: str) -> ResidualReport:
        """The residual as it stands: every still-flagged row, in its FR-REVIEW-08 state.
        `finalized` and `backfilled` are empty, because nothing is written at a session or run
        boundary.

        ``state`` reports the ordinary residual mark. A residual can also hold
        an unacted ``ungradeable_by_panel`` row (it routes ``provisional``,
        so it is admitted and still unreviewed); consumers keep that state
        distinct per `CT-AGG-07`, and #110's store form carries the per-state
        counts when the report gains them."""
        residual = self._admitted_rows()
        return ResidualReport(
            run_id=run_id,
            moment=moment,
            residual_provisional=len(residual),
            state=_RESIDUAL_STATE,
            finalized=(),
            backfilled=(),
        )

    # -- internals -----------------------------------------------------------------------------------

    def _admitted_rows(self) -> list[Any]:
        """The run's admitted, still-flagged rows, minus those this service already acted on."""
        return [
            row for row in _admitted(self._rows) if _score_id_of(row) not in self._acted
        ]

    def _as_item(self, item: Any) -> ReviewItem:
        """The queue item an action targets. A group is not an action target; use `act_on_group`
        for groups."""
        if getattr(item, "members", None) is not None:
            raise ReviewError(
                "act() takes a single review item; a group is acted on through "
                "act_on_group, which writes one label per member"
            )
        if getattr(item, "score_id", None) is None:
            raise ReviewError("act() takes a queue item carrying score_id")
        return item

    def _check_not_stale(self, item: ReviewItem) -> None:
        current = self._versions.get(item.score_id)
        if current is None and self._store is not None:
            # A store-backed service (one per console request, #398) compares against the
            # stored row it loaded: that row is the current version of the score.
            stored = [row for row in self._rows if _score_id_of(row) == item.score_id]
            if stored:
                current = int(getattr(stored[0], "version", 1) or 1)
        if current is not None and current != item.version:
            raise StaleReviewItemError(
                f"score {item.score_id!r} is stale: it was superseded by an escalation "
                f"(the store now carries version {current}, the queue built version "
                f"{item.version}); refresh the queue before acting"
            )
