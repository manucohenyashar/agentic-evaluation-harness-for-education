"""The control actions: the enumerated write surface and how each action writes its rows."""

from __future__ import annotations

import contextlib
import json
import uuid
from typing import Any, Callable, Iterator

from .settings import headless_batch_size
from .routes import REPLAY_ROUTES
from .vocabulary import CONSOLE_WRITE_FIELDS, CONTROL_SURFACE_ACTIONS, REVIEW_BANDS
from .queries import _INSERT_RUN_CONTROL, _SELECT_GRADES
from .errors import _RefreshRequired
from .html import _now, _row_get
from .records import ControlOutcome, GradeRecord, _HeldAction
from .write_rows import _rows_for
from .authoring_actions import AUTHORING_CONTROL_ACTIONS
from .errors import (
    RunCommandInvalid,
    RunCommandNotFound,
    RunCommandUnavailable,
)


#: §4.8.7 (FR-CONSOLE-102, #1001): the enumerated run commands and the M-ORCH action each one
#: is. Their slugs are the design's (`pause-run`, `resume-run`, `stop-run`, `cancel-run`,
#: `delete-run`), so the API route is the command's own name rather than an alias.
RUN_COMMAND_ACTIONS: dict[str, str] = {
    "pause run": "pause",
    "resume run": "resume",
    "stop run": "stop",
    "cancel run": "cancel",
    "delete run": "delete",
}

_RUN_COMMAND_DETAIL: dict[str, str] = {
    "pause": "Pause requested: grading stops once the work in progress is saved.",
    "resume": "Resume requested. This run is queued for a worker.",
    "stop": "Stop requested: the run keeps what it has finished and can be resumed.",
    "cancel": "Cancel requested: the run ends and cannot be resumed.",
    "delete": "Delete confirmed: the run and its grade data are removed.",
}


class ControlActionsMixin:
    """The enumerated control actions and the rows each one writes."""

    def finalize_batch(self, run_id: str = "r-unaddressed", *, actor: str = "operator") -> dict[str, GradeRecord]:
        """Finalize the batch and write the audit line §11.8 requires. The actor is whatever name
        the form supplied, and the console labels it as such, not as a logged-in identity (there
        are no accounts).

        A configured review window delays finalization (`FR-CONSOLE-22`): the batch
        settles with `finalized_at` still unset and every grade marked provisional — the
        window delays the timestamp and never withholds a grade, and the grades export
        normally throughout it (RISK-11).

        With a store attached the settled grades are the store's; with none, the headless
        driver settles a deterministic batch (`headless_batch_size()` submissions) through
        the same revision ledger an amendment writes — a grade the driver settles is
        readable back by submission id, which is what makes the amendment path runnable
        end to end without a store."""
        outcome = self.perform("finalize batch", run_id=run_id, actor=actor)
        on_store = getattr(self._store, "data_dir", None) is not None
        # RISK-47: on a store, a batch M-GRADE refused (or a held action) did not settle, so the
        # audit line and every grade say so. Only the storeless double has no door to refuse.
        settled = outcome.dispatched or not on_store
        if settled:
            self._audit.append(
                f"finalized_by {actor} (actor as supplied by the form, not an authenticated "
                "identity; the console keeps no accounts)"
            )
        else:
            self._audit.append(f"finalize batch not settled for {actor}: {outcome.detail}")
        grades: dict[str, GradeRecord] = {}
        window_open = (
            self._review_window_hours(run_id) not in (None, 0) if on_store
            else self._review_windows.get(run_id) is not None
        )
        if on_store:
            # `#398` (`FR-CONSOLE-34`): the suppressed second `finalize_batch` that stood here
            # is gone. `perform("finalize batch", …)` above already calls M-GRADE's door and
            # already reports a refusal rather than swallowing it, so this call finalized the
            # same run a SECOND time per screen render — which is what made a double-clicked
            # post change `run_metrics` when `FR-CONSOLE-02` says a replay writes nothing.
            #
            # `contextlib.suppress(Exception)` was the worse half: a refusal from the owning
            # module became a screen that rendered as though the batch had settled. The
            # console reports what the door did, and the door is called once: a refused batch
            # returns its grades provisional and writes no `finalized_by` audit line.
            for row in self._read_cohort_files(_SELECT_GRADES, [], run_id=run_id):
                sid = str(_row_get(row, "submission_id"))
                record = GradeRecord(
                    finalized_at=None,
                    revision=_row_get(row, "revision"),
                    bands=(),
                    provisional=window_open or not settled,
                )
                grades[sid] = record
            return grades
        finalized_at = None if window_open else _now()
        for index in range(headless_batch_size()):
            sid = f"s-{index + 1:04d}"
            record = GradeRecord(
                finalized_at=finalized_at,
                revision=1,
                bands=(REVIEW_BANDS[index % len(REVIEW_BANDS)],),
                provisional=window_open,
            )
            grades[sid] = record
            self._grade_ledger.setdefault(sid, []).append(record)
        return grades

    # -- the control surface -----------------------------------------------------------------------------

    def write_surface(self) -> tuple[str, ...]:
        """The names of the enumerated control actions, checked at runtime (FR-CONSOLE-32). Tests
        compare this set exactly, so any undeclared write path shows up."""
        return CONTROL_SURFACE_ACTIONS

    def write_fields(self, action: str) -> tuple[str, ...]:
        """The store fields `action` may write (the Effect column of §11.8)."""
        if action not in CONSOLE_WRITE_FIELDS:
            raise KeyError(f"{action!r} is not one of the declared control actions (CONTROL_SURFACE_ACTIONS)")
        return CONSOLE_WRITE_FIELDS[action]

    def control_actions(self) -> dict[str, Callable[..., ControlOutcome]]:
        """The same actions as callables, each bound to `perform`."""
        return {action: self._bind(action) for action in CONTROL_SURFACE_ACTIONS}

    def _bind(self, action: str) -> Callable[..., ControlOutcome]:
        def _call(**params: Any) -> ControlOutcome:
            return self.perform(action, **params)

        return _call

    @contextlib.contextmanager
    def hold_after(self, stage: str, *, action: str) -> Iterator[_HeldAction]:
        """Pause the named action after `stage`, so tests can simulate a stale screen without
        racing (§3.19). While paused, `perform` writes nothing; `release()` returns the "refused,
        please refresh" outcome. Leaving the `with` block removes the pause."""
        held = _HeldAction(self, action)
        self._held.add(action)
        try:
            yield held
        finally:
            self._held.discard(action)

    def perform(self, action: str, *, replay: str | None = None, **params: Any) -> ControlOutcome:
        """Carry out one control action as stored rows, following §11.8 end to end:

        - a replay through any route writes nothing and reports the already-settled rows
          (`FR-CONSOLE-02`: no additional row, not merely no exception);
        - a held action suspends and writes nothing;
        - otherwise each declared effect is one row carrying only that action's declared
          fields — on the suite's write-audit double as payload dicts, on a real store as
          the row the schema actually admits for it: `pause/resume` as a `run_control`
          row addressed to the run's cohort ledger, which the orchestrator applies on its
          next read (`CT-ORCH-13` — the control queue admits pause and resume rows only,
          orch migration 12's CHECK), the landed domain effects through the module that
          owns them, and quarantine resolution as the S8 close. An action with neither a
          row the schema admits nor a landed owner reports `dispatched=False` with the
          deferral named — never a silent success, never an inert row written for a
          module that never reads it.
        """
        if action not in CONSOLE_WRITE_FIELDS:
            raise KeyError(f"{action!r} is not one of the declared control actions (CONTROL_SURFACE_ACTIONS)")
        if replay is not None:
            if replay not in REPLAY_ROUTES:
                raise ValueError(f"unknown replay route {replay!r}")
            settled = self._applied.get(action, ())
            return ControlOutcome(
                rows_written=settled,
                refused=False,
                dispatched=False,
                detail=f"replayed via {replay}: the action was already settled, no additional row",
            )
        if action in self._held:
            return ControlOutcome(
                rows_written=(),
                refused=False,
                dispatched=False,
                detail="held after the read stage; the write stage is suspended",
            )
        if action in AUTHORING_CONTROL_ACTIONS:
            # The authoring actions (#760) dispatch before the row machinery: four of the
            # five write no store row the control surface owns (the draft's state is the
            # draft files, `ADR-45`; a review and an edit rewrite those files through
            # `aeh.author`; an approval builds through M-PKG's own door), and the draft
            # carries a job id the row path has no place for. The lazy import keeps this
            # module's import surface unchanged.
            from .authoring_actions import apply_authoring_action

            return apply_authoring_action(self, action, params)
        if action.startswith("examples "):
            # The marked examples (#886, FR-CONSOLE-87): each writes through the module that
            # owns it (M-CALIB, M-SETUP/M-PKG), and the two long steps carry the job id the
            # step follows, which the row path has no place for.
            from .examples_actions import apply_examples_action

            return apply_examples_action(self, action, params)
        if action == "resume reading":
            # FR-CONSOLE-97: restarts the class's reading worker — console memory, no row —
            # and carries the job id the papers screen follows, which the row path cannot.
            from .paper_intake import resume_reading

            return resume_reading(self, params)
        rows = _rows_for(action, params)
        try:
            if not rows:
                # An action whose declared field tuple is empty admits no store row: its
                # effect lands outside the store, through the module that owns it (the
                # enumerated-but-rowless shape, `FR-CONF-34`'s configuration edit). Routing
                # through the rowless branch keeps the action enumerated without writing a
                # row for a table no tier owns.
                detail, dispatched = self._apply_domain_effects(action, params)
                return ControlOutcome(rows_written=(), refused=False, dispatched=dispatched,
                                      detail=detail)
            written, detail, dispatched, refused, next_action = self._write_rows(action, rows, params)
        except _RefreshRequired as stale:
            return ControlOutcome(rows_written=(), refused=True, refresh_required=True,
                                  dispatched=False, detail=str(stale))
        self._applied[action] = written
        return ControlOutcome(rows_written=written, refused=refused, dispatched=dispatched,
                              detail=detail, next_action=next_action)

    def _write_rows(
        self, action: str, rows: list[tuple[str, dict[str, Any]]], params: dict[str, Any]
    ) -> tuple[tuple[Any, ...], str, bool, bool, str | None]:
        """Write one action's rows to the store. Returns the rows written, the message
        owed to the operator, whether anything was actually dispatched, whether the action
        was refused, and the next action a refusal names (`CT-CONSOLE-33`; `None` when the
        action does not carry one). On the audit double the payload is stored with the
        row. On a real store each write goes to the tier that owns its table, in that
        tier's own transaction, never nested inside another tier's transaction
        (CT-STORE-03).
        """
        if getattr(self._store, "data_dir", None) is not None:
            return self._write_rows_real(action, rows, params)
        handle = self._tier("durable")
        if handle is None:
            return (), "no store is attached; nothing was written", False, False, None
        written: list[Any] = []
        with handle.transaction() as tx:
            if getattr(tx, "execute", None) is None:
                # The write-audit double: the payload arrives with the row, which is what
                # makes the declared-field contract checkable per write.
                for table, fields in rows:
                    payload = {"table": table, **fields}
                    tx.enqueue_write(payload)
                    written.append(payload)
                return (tuple(written), "row payload recorded on the write-audit double",
                        True, False, None)
        return (), "the store's write seam is not the audit double; nothing was written", \
            False, False, None

    def _pinned_run_control(
        self, cohort_key: str, run_id: str, action: str, params: dict[str, Any],
    ) -> tuple[tuple[Any, ...], str, bool, bool, str | None]:
        """Pause or Resume of a run a command manages (FR-PIPE-23): a durable command through
        M-PIPE's `run_command`, the door the command line shares, never a control-queue row
        the lifecycle would ignore. A Resume wakes this process's worker supervisor, so no
        browser has to stay open. The outcome reports the accepted intent, not its completion,
        and a refusal is a refusal."""
        from aeh.pipeline import run_command, run_status, supervisor_for

        key = (cohort_key, run_id)
        supervisor = supervisor_for(self._store, config=self.run_config)
        expected = params.get("revision")
        receipt = run_command(
            self._store, key, action,
            expected_revision=None if expected is None else int(expected),
            origin=str(params.get("request_key") or ""), supervisor=supervisor)
        if receipt.accepted:
            detail = ("Pause requested: grading stops once the work in progress is saved."
                      if action == "pause" else
                      "Resume requested. This run is queued for a worker.")
            return (receipt.command_id,), detail, True, False, None
        status = run_status(self._store, key)
        verb = "paused" if action == "pause" else "resumed"
        detail = (f"This grading run cannot be {verb} now: it is "
                  f"{status.state.replace('_', ' ')}."
                  + (f" {status.reason_text}" if status.reason_text else "")
                  + " Nothing was changed.")
        return (), detail, False, True, None

    def _run_command_effect(
        self, action: str, params: dict[str, Any],
    ) -> tuple[tuple[Any, ...], str, bool, bool, str | None]:
        """Carry one enumerated run command through M-ORCH (§4.8.7, FR-CONSOLE-102, #1001).

        The body carries the cohort, the run, the caller's idempotency key (`command_id`) and
        the revision it last saw; Delete also carries the confirmation value. The answer is the
        durable receipt: accepted is a dispatch (the transport answers `202`), and a refusal is
        raised with the status the design pins — `400` malformed, `404` unknown or out of
        scope, `409` stale or illegal, `503` authority unavailable. A transport-level success
        is never manufactured from a refusal.
        """
        import sqlite3

        from aeh.orch import RunControlUnavailableError, RunNotFoundError, WorkLedgerError
        from aeh.pipeline import run_command, supervisor_for

        code = RUN_COMMAND_ACTIONS[action]
        run_id = str(params.get("run_id") or "").strip()
        cohort_id = str(params.get("cohort_id") or "").strip()
        revision = params.get("expected_revision")
        if (not run_id or not cohort_id
                or (revision is not None
                    and (isinstance(revision, bool) or not isinstance(revision, int)))):
            raise RunCommandInvalid(
                "a run command needs cohort_id and run_id, and an integer expected_revision "
                "when it names one")
        command_id = str(params.get("command_id") or "").strip() or None
        if command_id is None:
            # FR-CONSOLE-02: a browser repeats a request without any replay flag. The
            # idempotency key is derived from what the request names, so a repeat never
            # queues a second command. (When the state moved between two genuinely distinct
            # requests, M-ORCH's receipt replay reports the changed payload as a conflict —
            # never a new write; a client that sends its own key gets exact replay.)
            from hashlib import sha256

            command_id = "console-" + sha256(
                f"{cohort_id}\x00{run_id}\x00{code}".encode("utf-8")).hexdigest()[:24]
        confirmation = params.get("confirmation")
        if confirmation is not None and not isinstance(confirmation, str):
            raise RunCommandInvalid("a confirmation is the string the screen showed")
        # §4.8.7: a run is addressed only in the cohort that holds it. M-ORCH's `_find_run`
        # searches every cohort by id, so a caller naming the wrong cohort must be refused
        # here rather than writing to the run's real one (`404`, unknown or out of scope).
        try:
            actual_cohort = self._cohort_for_run(run_id)
        except sqlite3.OperationalError as refused:
            raise RunCommandUnavailable("The run state could not be read. Refresh and try again.") from refused
        if actual_cohort is None or actual_cohort != cohort_id:
            raise RunCommandNotFound(
                "no run of that id exists in the named cohort")
        # A run no command has ever managed has no lifecycle row to command: its pause or
        # resume is the queued `run_control` intent the console already writes for such a
        # run (`CT-ORCH-13`), not a durable lifecycle receipt M-ORCH would refuse as an
        # illegal transition from "no owner recorded".
        from aeh.pipeline import run_is_pinned

        try:
            unmanaged = code in ("pause", "resume") and not run_is_pinned(
                self._store, (cohort_id, run_id))
        except RunNotFoundError as refused:
            raise RunCommandNotFound(str(refused)) from refused
        except sqlite3.OperationalError as refused:
            raise RunCommandUnavailable("The run state could not be read. Refresh and try again.") from refused
        if unmanaged:
            if revision not in (None, 0):
                # An unmanaged run has no lifecycle revision to match; a caller naming one
                # saw a different run state, which is the stale-refusal case (§4.8.7 `409`).
                return (), ("This grading run changed since that screen was drawn; refresh "
                            "and choose again."), False, True, "Refresh the run screen."
            rows = _rows_for("pause/resume", {
                "run_id": run_id,
                "state": "paused" if code == "pause" else "running",
            })
            written, detail, dispatched, refused, next_action = self._write_rows_real(
                "pause/resume", rows, params)
            if not dispatched:
                return (), detail, False, True, next_action
            return written, detail, dispatched, refused, next_action
        supervisor = supervisor_for(self._store, config=self.run_config)
        try:
            receipt = run_command(
                self._store, (cohort_id, run_id), code,
                expected_revision=revision, command_id=command_id,
                confirmation=confirmation, supervisor=supervisor)
        except RunNotFoundError as refused:
            raise RunCommandNotFound(str(refused)) from refused
        except RunControlUnavailableError as refused:
            raise RunCommandUnavailable("The run state could not be read. Refresh and try again.") from refused
        except WorkLedgerError as refused:
            raise RunCommandInvalid(str(refused)) from refused
        except sqlite3.OperationalError as refused:
            raise RunCommandUnavailable("The run state could not be read. Refresh and try again.") from refused
        if not receipt.accepted:
            from aeh.orch.run_control_types import DELETE_REFUSAL_TEXT, REASON_TEXT

            reason = str(receipt.reason or "")
            why = REASON_TEXT.get(reason) or DELETE_REFUSAL_TEXT.get(
                reason, "This run command cannot be accepted now.")
            # A refusal the lifecycle itself made is an outcome, not a transport error: the
            # screen's word for it is `refused`, and the transport answers 409 from that.
            return (), why, False, True, None
        return ((receipt.command_id,), _RUN_COMMAND_DETAIL[code], True, False, None)

    def _write_rows_real(
        self, action: str, rows: list[tuple[str, dict[str, Any]]], params: dict[str, Any]
    ) -> tuple[tuple[Any, ...], str, bool, bool, str | None]:
        """The real-store path: each action writes the row its schema allows, in one tier and one
        transaction, and reports only what actually happened."""
        if action in RUN_COMMAND_ACTIONS:
            return self._run_command_effect(action, params)
        if action == "pause/resume":
            run_id = str(params.get("run_id") or "")
            if not run_id:
                return (), "pause/resume names no run; nothing was written", False, False, None
            cohort_key = self._cohort_for_run(run_id)
            if cohort_key is None:
                return (
                    (),
                    f"no cohort ledger holds run {run_id!r}; nothing was written",
                    False,
                    False,
                    None,
                )
            state = str(params.get("state") or params.get("status") or "paused")
            control_action = "resume" if state in ("running", "resumed") else "pause"
            from aeh.pipeline import run_is_pinned

            if run_is_pinned(self._store, (cohort_key, run_id)):
                return self._pinned_run_control(cohort_key, run_id, control_action, params)
            control_id = f"ctl-{uuid.uuid4().hex[:12]}"
            with self._store.cohort(cohort_key).transaction() as cohort_tx:
                cohort_tx.execute(
                    _INSERT_RUN_CONTROL,
                    control_id=control_id,
                    run_id=run_id,
                    action=control_action,
                    reason=json.dumps({"table": rows[0][0], **rows[0][1]}, sort_keys=True),
                    requested_at=_now(),
                )
            return (
                (control_id,),
                f"queued as run_control row {control_id} on the run's cohort ledger; "
                "the orchestrator applies it on its next read (CT-ORCH-13)",
                True,
                False,
                None,
            )
        # The class vocabulary's three actions (`ADR-48`, #761): their effects carry a
        # refusal's next action alongside the detail, which the generic domain-effect
        # path below does not.
        # The blind sample's three actions (#882, FR-CONSOLE-81/83): Finish reports the
        # labels it wrote as its rows (FR-CONSOLE-89, SV-15), and a refusal rides
        # `refused=True` — neither of which the generic domain-effect path below carries.
        if action in ("blind-sample draft", "blind-sample finish", "blind-sample skip"):
            from .blind_actions import BLIND_ACTION_EFFECTS

            written, detail, dispatched, refused = BLIND_ACTION_EFFECTS[action](self, params)
            return written, detail, dispatched, refused, None
        if action in ("create class", "create cohort from class", "import roster file"):
            from .class_actions import CLASS_ACTION_EFFECTS

            detail, dispatched, next_action = CLASS_ACTION_EFFECTS[action](self._store, params)
            # Each class effect dispatches exactly when it refused nothing: `False` is a
            # refusal (the "… refused: …" detail), `True` a landed effect. The refusal
            # rides `refused=True` the way the authoring actions' outcomes carry theirs
            # (PR #794's finding 3 — the shipped shape left it False here).
            return (), detail, dispatched, not dispatched, next_action
        # The whole-grade sample's two answers (#869, FR-CONSOLE-93): one audit row through
        # M-REVIEW, reported as the row written (none on a repeat); a refusal rides
        # `refused=True`.
        if action in ("whole-grade confirm", "whole-grade skip"):
            from .whole_grade import whole_grade_effect

            written, detail, dispatched, refused = whole_grade_effect(self, action, params)
            return written, detail, dispatched, refused, None
        # The review queue's group action (#868, FR-CONSOLE-92) dispatches exactly when it
        # marked something, so a refusal rides `refused=True`.
        if action == "review group action":
            from .review_actions import review_group_effect

            detail, dispatched = review_group_effect(self, params)
            return (), detail, dispatched, not dispatched, None
        # The teacher's corrections (FR-CONSOLE-64..68) dispatch exactly when nothing was
        # refused, like the class actions above, so a refusal rides `refused=True`.
        if action in ("rename student", "remove student", "move paper to student",
                      "remove paper", "replace test paper"):
            detail, dispatched = self._apply_domain_effects(action, params)
            return (), detail, dispatched, not dispatched, None
        detail, dispatched = self._apply_domain_effects(action, params)
        return (), detail, dispatched, False, None
