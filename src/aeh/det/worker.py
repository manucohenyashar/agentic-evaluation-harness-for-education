"""The nonresponse stage's worker: the typed zero and the unit's completion commit together.

`M-ORCH` enumerates one `nonresponse` unit per qualified leaf of an admitted paper
(`FR-ORCH-52`, `CT-ORCH-39`) — in place of that leaf's extraction and judged work — and M-PIPE
executes it. This module is that execution's scoring half, owned here because the row it writes
is `criterion_score` (`CT-PIPE-05`: the pipeline executes no SQL; every row is written by the
module that owns it, the way `M-JUDGE`'s worker writes the verdict and `M-EXTRACT`'s writes the
evidence beside the same ledger transition).

`NonresponseWorker.score_unit(unit)` scores ONE unit and, when it scores, commits the typed
zero and the unit's `done` in ONE guarded cohort transaction: an abort between the two leaves
neither (`FR-PIPE-24`'s atomic commit, `TC-LIVE-PIPE-02`'s "atomic score+done or neither"). It
makes no model call and reads nothing but the run's pinned manifest and the facts pinned with
it — the paper as the run admitted it, never the cohort as it stands now (`FR-PIPE-24`).

A leaf the pinned facts do not authorize returns `NotApplicable` with its named reason and
commits nothing: a stale, missing or contradictory fact never becomes a zero (`FR-DET-14`), and
the caller reports the failure so the unit quarantines under its own record rather than being
re-inferred. A run whose manifest cannot answer for the unit at all is a dispatch defect and
raises — a nonresponse unit exists only where the manifest planned one.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from aeh.ingest import answer_facts
from aeh.orch import ORCH_STATEMENTS
from aeh.orch.run_manifest import load_manifest
from aeh.pkg import PackageCatalog
from aeh.store import guard_run_write, lease_clock

from .constants import (
    DECIDED_BY_SYSTEM,
    EVALUATION_MODE_DETERMINISTIC,
    REASON_CONFIRMED_BLANK,
)
from .errors import UnknownRun
from .evaluator import _nonresponse_audit_id
from .ledger import _cohort_keys_on_filesystem, _now, _score_row
from .nonresponse import (
    AdmittedLeaf,
    ConfirmedBlankScore,
    NotApplicable,
    score_nonresponse,
)
from .schema import DET_STATEMENTS


class NonresponseWorker:
    """Executes one nonresponse work unit: the typed zero from the run's pinned manifest,
    committed with the unit's completion (`FR-PIPE-24`, `FR-DET-12/14`, `CT-PIPE-19`).

    `NonresponseWorker(store)` — the store the manifest, the facts and both writes are read
    and written through, with the evaluator's optional `cohort_keys_for` seam for a store
    whose cohort layout is not the filesystem's. One worker serves a whole dispatch pass; the per-run reads (the run
    row, the manifest, the criterion-to-question map) are resolved once per run and kept, so a
    pass over a cohort of blanks costs one read of each, not one per unit (`NFR-DET-01`'s
    single-pass discipline applied to the execution stage).

    Like every stage worker, it never invents an outcome: the score comes only from
    `score_nonresponse` over the pinned facts, and a unit whose leaf does not qualify is
    returned unscored with the reason — never a band, never a lowest band, never a zero.
    """

    def __init__(self, store: Any, *,
                 cohort_keys_for: Callable[[Any], tuple[str, ...]] | None = None) -> None:
        self._store = store
        self._cohort_keys_for = cohort_keys_for or _cohort_keys_on_filesystem
        #: `(run_id, (cohort handle, manifest, {criterion_id: question_id}))`, resolved once
        #: per run. A run's manifest is written once and never updated (`FR-ORCH-52`), so a
        #: pass can hold its read; the criterion map reads the pinned package version only.
        self._runs: dict[str, tuple[Any, Any, dict[str, str]]] = {}

    # -- one unit ---------------------------------------------------------------------------

    def score_unit(self, unit: Any) -> "ConfirmedBlankScore | NotApplicable":
        """Score one nonresponse unit from the run's pinned manifest, committing score and
        completion together, or return `NotApplicable` with the reason it does not qualify.

        Raises `UnknownRun` for a unit the manifest cannot answer for — a run the store does
        not hold, a paper the manifest does not expect or does not admit, a criterion whose
        question the manifest pinned no blank fact for: a nonresponse unit exists only where
        a pinned manifest planned one from an admitted member's pinned facts, so reaching
        this door without that pin is a dispatch defect, not a condition to score around."""
        cohort, manifest, questions = self._run_context(unit.run_id)
        member = manifest.member(unit.submission_id)
        if member is None:
            raise UnknownRun(
                f"nonresponse unit {unit.work_id[:12]} names submission "
                f"{unit.submission_id!r}, which run {unit.run_id!r}'s pinned manifest "
                f"does not expect; a nonresponse unit exists only where the manifest "
                f"planned one (FR-ORCH-52)."
            )
        if not member.admitted:
            raise UnknownRun(
                f"nonresponse unit {unit.work_id[:12]} names submission "
                f"{unit.submission_id!r}, which run {unit.run_id!r}'s pinned manifest "
                f"does not admit ({member.hold_reason!r}); a parked paper is never scored "
                f"(FR-PIPE-24)."
            )
        question = questions.get(unit.criterion_id)
        if question is None or question not in {q for q, _ in member.blank_facts}:
            raise UnknownRun(
                f"nonresponse unit {unit.work_id[:12]} names criterion "
                f"{unit.criterion_id!r}, whose question the manifest pinned no blank fact "
                f"for; the unit was planned from the manifest and must score from it "
                f"(FR-ORCH-52, CT-ORCH-39)."
            )
        leaf = AdmittedLeaf(
            run_id=unit.run_id,
            submission_id=unit.submission_id,
            criterion_id=unit.criterion_id,
            package_version_id=manifest.package_version_id,
            source_revision=member.source_revision,
            assesses=((question, None),) if question else (),
            admitted=True,
        )
        pinned_ids = {fact_id for q, fact_id in member.blank_facts if q == question}
        facts = [
            fact for fact in answer_facts(
                cohort, unit.submission_id, member.source_revision,
                manifest.package_version_id,
            )
            if fact.fact_id in pinned_ids
        ] if member.source_revision is not None else []
        verdict = score_nonresponse(leaf, facts)
        if isinstance(verdict, NotApplicable):
            return verdict
        self._commit(unit, verdict)
        return verdict

    # -- the commit -------------------------------------------------------------------------

    def _commit(self, unit: Any, score: ConfirmedBlankScore) -> None:
        """The typed zero and the unit's `done`, in one guarded cohort transaction.

        `mark_done`'s `won` read is the at-least-once guard: when another completion landed
        first, its row stands and this pass' score is discarded with it — the same shape
        `M-EXTRACT`'s and `M-JUDGE`'s workers commit their payloads under."""
        with self._cohort(unit.run_id).transaction() as tx:
            guard_run_write(tx, work_id=unit.work_id)
            tx.execute(
                ORCH_STATEMENTS["mark_done"],
                work_id=unit.work_id,
                done_ticks=lease_clock(self._store).ticks(),
            )
            won = int(tx.execute(ORCH_STATEMENTS["select_changes"])[0]["n"])
            if won:
                tx.execute(
                    DET_STATEMENTS["upsert_det_criterion_score"],
                    **_score_row(
                        unit.run_id, unit.submission_id, unit.criterion_id, score, 0.0,
                    ),
                )
        if won:
            self._write_audit(unit, score)

    def _write_audit(self, unit: Any, score: ConfirmedBlankScore) -> None:
        """The confirmed blank's audit record, idempotent on its fact-derived id.

        The same record the deterministic pass appends for an MCQ blank (`FR-DET-10`): the
        trail records the grading event, names the facts that authorised it, and replays
        append nothing. A judged leaf declares bands, not an answer key, so `answer_key_ref`
        and `selection_read` carry nothing — the provenance is the record's own facts."""
        record = {
            "audit_record_id": _nonresponse_audit_id(
                unit.run_id, unit.submission_id, unit.criterion_id, score.source_fact_ids,
            ),
            "run_id": unit.run_id,
            "recorded_at": _now(),
            "profile_summary": json.dumps(
                {
                    "band": None,
                    "reason": REASON_CONFIRMED_BLANK,
                    "kind": score.kind,
                    "source_fact_ids": list(score.source_fact_ids),
                },
                sort_keys=True, separators=(",", ":"),
            ),
            "submission_id": unit.submission_id,
            "criterion_id": unit.criterion_id,
            "final_points": 0.0,
            "decided_by": DECIDED_BY_SYSTEM,
            "package_version_id": score.package_version_id,
            "evaluation_mode": EVALUATION_MODE_DETERMINISTIC,
            "panel_config": None,
            "prompt_template_v": None,
            "answer_key_ref": None,
            "selection_read": None,
        }
        with self._store.durable().transaction() as tx:
            tx.execute(DET_STATEMENTS["insert_det_audit_record_once"], **record)

    # -- per-run context --------------------------------------------------------------------

    def _run_context(self, run_id: str) -> tuple[Any, Any, dict[str, str]]:
        """`(cohort handle, manifest, {criterion_id: question_id})` for one run, resolved once.

        The manifest answers `None` only for a run never pinned, and a nonresponse unit
        cannot exist on such a run (`FR-ORCH-52`) — so a `None` here is the dispatch defect
        the door refuses rather than a condition to score around."""
        cached = self._runs.get(run_id)
        if cached is not None:
            return cached
        cohort = self._cohort(run_id)
        manifest = load_manifest(cohort.query, run_id)
        if manifest is None:
            raise UnknownRun(
                f"run {run_id!r} is not pinned, so it has no manifest to score a "
                f"nonresponse unit against; a nonresponse unit exists only on a run "
                f"whose pinned manifest planned one (FR-ORCH-52)."
            )
        run_row = cohort.query(DET_STATEMENTS["select_det_run"], run_id=run_id)[0]
        catalog = PackageCatalog(
            self._store.package(run_row["package_id"]),
            package_id=str(run_row["package_id"]),
        )
        questions = {
            str(row["criterion_id"]): str(row["question_id"])
            for row in catalog.criteria(manifest.package_version_id)
            if row["question_id"]
        }
        context = (cohort, manifest, questions)
        self._runs[run_id] = context
        return context

    def _cohort(self, run_id: str) -> Any:
        """The cohort handle whose ledger holds the run, found the way the evaluator finds one."""
        for key in self._cohort_keys_for(self._store):
            cohort = self._store.cohort(key)
            if cohort.query(DET_STATEMENTS["select_det_run"], run_id=run_id):
                return cohort
        raise UnknownRun(
            f"no run row named {run_id!r} exists in any cohort ledger; a nonresponse "
            "unit names a run the store does not hold."
        )


__all__ = ["NonresponseWorker"]
