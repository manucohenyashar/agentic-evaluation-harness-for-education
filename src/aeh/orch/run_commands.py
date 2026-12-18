"""Durable run commands, status, driver ownership and scoped claims (design §4.8.5).

A run becomes **managed** when its first command is accepted: from then on only the holder of
the current generation may execute it, and the unscoped lease and completion calls are refused.
A run no command has addressed keeps its earlier behaviour.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterator

from aeh.store import StoreError

from .errors import (
    RunControlUnavailableError, RunDeletedError, RunNotFoundError, RunStateError,
    StaleAttemptError, WorkLedgerError,
)
from .run_control_settings import run_control_intervals, step_deadline_s
from .run_control_statements import RUN_CONTROL_STATEMENTS
from .run_control_types import (
    BLOCKED, CANCELLED, CANCELLING, DELETABLE_STATES, DELETE, DELETE_REFUSAL_TEXT, DELETED,
    FAILED, FINISHING, INTERRUPTED, OTHER_REASON_TEXT, PAUSED, PAUSING, PHASE_FINISHING, QUEUED,
    REASON_TEXT, RESULTS_READY, RESUME, RUN_ACTIONS, RUNNING, START, STATUS_UNAVAILABLE, STOPPED,
    STOPPING, TERMINAL_STATES, TRANSITIONS, Attempt, CommandReceipt, DriverLease, RunKey,
    RunStatus, instant,
)
from .run_deletion import (
    deletable, delete_refusal, delete_rows, mark_legacy_release, receipt_after_deletion,
    record_release, refuse_if_deleted, tombstone_by_command, tombstone_of, write_tombstone,
)
from .run_fencing import (
    LIFECYCLE_COLUMNS, LOGGER, Lifecycle, Projection, RunAuthority, bind_authority,
    check_authority, config_digest, count_event, current_authority, headway_limit, is_managed, load_lifecycle,
    project, reject_stale,
)
from .run_manifest import RunManifest, freeze_manifest, has_expected_papers, load_manifest, replay_hold
from .run_records import _refuse_profile_switch
from .statements import ORCH_STATEMENTS

#: A driver's own reason is a code, so it cannot carry a name, an answer or an id into status.
_REASON_CODE = re.compile(r"[a-z][a-z_]{0,63}\Z")

#: States whose entry ends the owner and returns its claimed units to the queue.
_QUIESCENT = frozenset({PAUSED, STOPPED, INTERRUPTED, BLOCKED, *TERMINAL_STATES})


def _stamp(moment: datetime) -> str:
    """One fixed-width UTC form, so stored deadlines order the same as text and as time."""
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _run_key(value: Any) -> RunKey:
    if isinstance(value, RunKey):
        return value
    if isinstance(value, tuple) and len(value) == 2 and all(isinstance(v, str) for v in value):
        return RunKey(*value)
    raise WorkLedgerError(f"run_key must name a cohort and a run, got {value!r}")


def _text_for(reason: str | None) -> str | None:
    return None if reason is None else REASON_TEXT.get(reason, OTHER_REASON_TEXT)


@contextmanager
def _control_storage() -> Iterator[None]:
    """A store that cannot answer is `unavailable`, never a state and never a success. A refused
    constraint is a defect and propagates as itself."""
    try:
        yield
    except sqlite3.IntegrityError:
        raise
    except (sqlite3.Error, StoreError, OSError) as error:
        raise RunControlUnavailableError("the run's control storage is unavailable") from error


class RunCommandsMixin:
    """`command`, `status` and `claim`, and the driver's side of the same lifecycle."""

    # -- clocks and lookups -----------------------------------------------------------------------

    def _control_now(self) -> datetime:
        """The UTC instant deadlines are written and compared in."""
        now = self._wall_clock() if self._wall_clock is not None else self._control_clock().now()
        return instant(now)

    def _control_clock(self) -> Any:
        """The injected clock, or the store's. Reading it issues no lease."""
        return self._clock if self._clock is not None else self._lease_clock().clock

    def _cohort_of(self, key: RunKey) -> Any:
        # Looked up before it is opened: opening an unknown cohort would create its file.
        if key.cohort_id not in self._cohort_keys():
            data_dir = getattr(self._store, "data_dir", None)
            if data_dir is not None:
                os.scandir(Path(data_dir, "cohorts")).close()  # unreadable is not "no such run"
            raise RunNotFoundError("no such run exists in the named cohort")
        return self._store.cohort(key.cohort_id)

    @staticmethod
    def _lifecycle(read: Any, key: RunKey) -> Lifecycle:
        run = load_lifecycle(read, key.run_id)
        if run is None:
            refuse_if_deleted(read, key.run_id)
        if run is None or run.cohort_id != key.cohort_id:
            raise RunNotFoundError("no such run exists in the named cohort")
        return run

    def run_manifest(self, run_id: str) -> RunManifest | None:
        """The run's frozen manifest (FR-ORCH-52, CT-ORCH-39): expected and admitted papers, each
        paper's pinned source revision and qualifying blank facts, and the blank-policy version.
        None for a run no command has pinned yet."""
        cohort, _row = self._find_run(run_id)
        return load_manifest(cohort.query, run_id)

    def is_managed_run(self, run_id: str) -> bool:
        """Whether a command has ever been accepted for this run."""
        cohort, _row = self._find_run(run_id)
        return is_managed(cohort.query, run_id)

    # -- release protection (FR-ORCH-51, CT-ORCH-38) ------------------------------------------------

    def authorize_release(
        self, run_key: Any, artifact: str, result_revision: str, kind: str = "release",
    ) -> bool:
        """Record, before anything is sent or promoted, that one artifact and revision of the
        run's results is released; from then on the run cannot be deleted individually.

        The same arbitration `aeh.store.release_run_output` gives modules that do not import
        M-ORCH, on this orchestrator's clock. True when this call recorded the first release;
        False when it was already recorded, or the run is one no command manages (its results
        are protected as history). Raises `RunReleaseRefusedError` for a deleted run: nothing
        may be sent. Call it only when the response carries a grade: a fully held-back read
        releases nothing."""
        key = _run_key(run_key)
        with _control_storage():
            cohort = self._cohort_of(key)
            return record_release(cohort, key.run_id, artifact, result_revision, kind,
                                  self._control_now())

    # -- command (FR-ORCH-46/48, CT-ORCH-35) ------------------------------------------------------

    def command(
        self, run_key: Any, action: str, command_id: str, expected_revision: int,
        confirmation: str | None = None,
    ) -> CommandReceipt:
        """Accept or refuse one run command, durably, and return its receipt.

        The receipt and the state or intent it reports are one transaction. The same id with the
        same input returns the same receipt, before any revision is checked; the same id with a
        different input is a `conflict` and records nothing. `expected_revision` is the revision
        a status reported. A refusal changes no lifecycle state.

        Delete (FR-ORCH-50) carries `confirmation`, the value `delete_confirmation(run_key,
        expected_revision)` gives for the run and revision the teacher confirmed. It is accepted
        only from a quiescent state, with no active attempt and no release protection; it
        removes the run's disposable rows and leaves a content-free tombstone in the same
        transaction. Its receipt lives in the tombstone: an exact replay returns it, and every
        other command addressed to the deleted run is refused `run_deleted` and records nothing.

        Raises `WorkLedgerError` for input that is not a command, `RunNotFoundError` for a run
        the cohort does not hold, and `RunControlUnavailableError` when storage cannot answer:
        repeating the same command id is then safe.
        """
        key = _run_key(run_key)
        if action not in RUN_ACTIONS:
            raise WorkLedgerError(f"{action!r} is not a run command; they are {RUN_ACTIONS}")
        if not isinstance(command_id, str) or not command_id.strip():
            raise WorkLedgerError("a run command carries a non-empty command_id")
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
            raise WorkLedgerError("expected_revision is the integer revision a status reported")
        if confirmation is not None and not isinstance(confirmation, str):
            raise WorkLedgerError("a confirmation is the string delete_confirmation gives")
        intervals = run_control_intervals()
        digest = sha256(json.dumps(
            [key.cohort_id, key.run_id, action, expected_revision, confirmation],
        ).encode("utf-8")).hexdigest()
        with _control_storage():
            cohort = self._cohort_of(key)
            now = self._control_now()
            with cohort.transaction() as tx:
                tomb = tombstone_of(tx.execute, key.run_id)
                earlier = () if tomb is not None else tx.execute(
                    RUN_CONTROL_STATEMENTS["select_receipt"], command_id=command_id)
                reused = None if tomb is not None or earlier else tombstone_by_command(
                    tx.execute, command_id)
                if tomb is not None:
                    receipt = receipt_after_deletion(tomb, key, action, command_id, digest, now)
                elif reused is not None:
                    # The id deleted another run: reusing it is a conflict, recorded nowhere.
                    seen = project(self._lifecycle(tx.execute, key), now)
                    receipt = CommandReceipt(command_id, key, action, "conflict",
                                             "command_id_reused", seen.state, seen.revision,
                                             _stamp(now))
                elif earlier:
                    receipt = self._replayed(tx, key, action, digest, earlier[0], now)
                elif action == DELETE:
                    run = self._lifecycle(tx.execute, key)
                    receipt = self._delete(tx, run, key, command_id, expected_revision,
                                           confirmation, digest, now)
                else:
                    run = self._lifecycle(tx.execute, key)
                    receipt = self._decide(
                        tx, run, key, action, command_id, expected_revision, now,
                        intervals.pickup_s)
                if (tomb is None and not earlier and reused is None
                        and receipt.state != DELETED):
                    tx.execute(
                        RUN_CONTROL_STATEMENTS["insert_receipt"],
                        command_id=command_id, run_id=key.run_id, action=action,
                        payload_digest=digest, expected_revision=expected_revision,
                        outcome=receipt.outcome, reason=receipt.reason, state=receipt.state,
                        revision=receipt.revision, recorded_at=receipt.recorded_at)
        count_event("command", receipt.outcome)
        LOGGER.info("run command: action=%s outcome=%s reason=%s state=%s revision=%s",
                    action, receipt.outcome, receipt.reason, receipt.state, receipt.revision)
        self._invalidate_order_cache(key.run_id)
        return receipt

    def _replayed(
        self, tx: Any, key: RunKey, action: str, digest: str, row: Any, now: datetime,
    ) -> CommandReceipt:
        if row["payload_digest"] != digest:
            seen = project(self._lifecycle(tx.execute, key), now)
            return CommandReceipt(str(row["command_id"]), key, action, "conflict",
                                  "command_id_reused", seen.state, seen.revision, _stamp(now))
        return CommandReceipt(
            command_id=str(row["command_id"]), run_key=key, action=str(row["action"]),
            outcome=str(row["outcome"]), reason=row["reason"], state=str(row["state"]),
            revision=int(row["revision"]), recorded_at=str(row["recorded_at"]))

    def _decide(
        self, tx: Any, run: Lifecycle, key: RunKey, action: str, command_id: str,
        expected_revision: int, now: datetime, pickup_s: float,
    ) -> CommandReceipt:
        seen = project(run, now)

        def receipt(outcome: str, reason: str | None, at: Projection) -> CommandReceipt:
            return CommandReceipt(command_id, key, action, outcome, reason, at.state,
                                  at.revision, _stamp(now))

        refusal = self._refusal(run, seen, action, expected_revision)
        if refusal is None and action in (START, RESUME):
            # FR-ORCH-52: a run whose pin cannot be honoured is not executed under it.
            refusal = replay_hold(tx.execute, run.run_id)
        if refusal is None and action == START and not has_expected_papers(tx.execute, run.run_id):
            refusal = "no_expected_papers"
        if refusal is not None:
            return receipt(
                "conflict" if refusal == "stale_revision" else "refused", refusal, seen)
        target = TRANSITIONS[seen.state][action]
        if not run.managed and self._adopt(tx, run, now) and action == START:
            # A pause asked for before the run started still wins over the start (CT-ORCH-13).
            target, reason = PAUSED, "pause_requested"
        else:
            reason = f"{action}_requested"
        self._settle(tx, run, now, seen)
        run.pickup_deadline_at = None
        if target == QUEUED:
            run.pickup_deadline_at = _stamp(now + timedelta(seconds=pickup_s))
        elif target == PAUSING:
            run.drain_deadline_at = self._drain_deadline(run, now)
        elif target in (STOPPING, CANCELLING):
            # Fenced here, at acceptance: nothing the previous owner holds can land from now on,
            # whether or not it ever notices. Reclaiming its units is reconciliation's.
            run.clear_owner()
        self._enter(tx, run, target, reason, now)
        return receipt("accepted", None, Projection(run.state, run.reason, run.revision))

    @staticmethod
    def _refusal(
        run: Lifecycle, seen: Projection, action: str, expected_revision: int,
    ) -> str | None:
        if expected_revision != seen.revision:
            return "stale_revision"
        if action not in TRANSITIONS.get(seen.state, {}):
            return "illegal_transition"
        if action == RESUME:
            from aeh.conf import BackendMismatchError

            try:
                _refuse_profile_switch(
                    {"run_id": run.run_id, "backend_profile": run.backend_profile})
            except BackendMismatchError:
                return "backend_profile_changed"
        return None

    def _delete(
        self, tx: Any, run: Lifecycle, key: RunKey, command_id: str, expected_revision: int,
        confirmation: str | None, digest: str, now: datetime,
    ) -> CommandReceipt:
        """Accept or refuse one Delete, inside the command's transaction (FR-ORCH-50/51)."""
        seen = project(run, now)
        refusal = delete_refusal(tx.execute, run, seen, key, expected_revision, confirmation)
        if refusal is not None:
            outcome = "conflict" if refusal == "stale_revision" else "refused"
            return CommandReceipt(command_id, key, DELETE, outcome, refusal, seen.state,
                                  seen.revision, _stamp(now))
        # Reconciliation first, in this transaction: a projected Interrupted revokes the expired
        # owner's attempts, so none is active when the rows go.
        self._settle(tx, run, now, seen)
        revision = run.revision + 1
        counts = delete_rows(tx, key.run_id)
        write_tombstone(tx, key.run_id, command_id, digest, revision, "local_operator", now)
        count_event("transition", DELETED)
        LOGGER.info("run deleted: run=%s from=%s revision=%s rows=%s", key.run_id, seen.state,
                    revision, sum(counts.values()))
        self._dispatch_attempts.pop(key.run_id, None)
        return CommandReceipt(command_id, key, DELETE, "accepted", None, DELETED, revision,
                              _stamp(now))

    @staticmethod
    def _adopt(tx: Any, run: Lifecycle, now: datetime) -> bool:
        """Bring an unmanaged run under command. Its unscoped leases return to the queue, so a
        worker still holding one has nothing left to complete; grades it already holds are
        protected as history of unknown delivery. Its manifest is pinned here, with its
        configuration (FR-ORCH-52). True when a pause was already waiting for it."""
        freeze_manifest(tx.execute, run.run_id, _stamp(now))
        tx.execute(RUN_CONTROL_STATEMENTS["requeue_leased_units"], run_id=run.run_id)
        mark_legacy_release(tx, run.run_id, now)
        waiting = tx.execute(ORCH_STATEMENTS["select_unapplied_control"], run_id=run.run_id)
        if waiting:
            tx.execute(RUN_CONTROL_STATEMENTS["apply_open_controls"], run_id=run.run_id,
                       applied_at=_stamp(now))
        run.managed = True
        return bool(waiting) and waiting[-1]["action"] == "pause"

    # -- transitions, inside a caller's transaction -------------------------------------------------

    @staticmethod
    def _drain_deadline(run: Lifecycle, now: datetime) -> str:
        """A Pause waits for the admitted attempts and step, and for no longer than theirs."""
        return max((d for d in (run.last_step_deadline_at, run.step_deadline_at) if d),
                   default=_stamp(now))

    @staticmethod
    def _save(tx: Any, run: Lifecycle) -> None:
        tx.execute(RUN_CONTROL_STATEMENTS["upsert_lifecycle"],
                   **{name: getattr(run, name) for name in LIFECYCLE_COLUMNS})

    def _enter(
        self, tx: Any, run: Lifecycle, state: str, reason: str | None, now: datetime,
        *, pause_text: str | None = None,
    ) -> None:
        """Make one effective transition: the row, the revision, the audit row, the units a
        quiescent state releases, and the ledger's own `run.status`."""
        came_from, at = run.state, _stamp(now)
        age = (None if run.state_entered_at is None
               else (now - instant(run.state_entered_at)).total_seconds())
        if state in _QUIESCENT:
            tx.execute(RUN_CONTROL_STATEMENTS["requeue_active_units"], run_id=run.run_id)
            tx.execute(RUN_CONTROL_STATEMENTS["revoke_active_attempts"], run_id=run.run_id,
                       ended_at=at)
            run.active_attempts = 0
            run.first_step_deadline_at = run.last_step_deadline_at = None
            run.clear_owner()
        if state in TERMINAL_STATES:
            run.ended_at = at
        if state == FINISHING:
            run.phase = PHASE_FINISHING
        # A transition that continues the same stop (the drain finishing a Pause: PAUSING ->
        # PAUSED under one reason) names no new cause, so the cause the stop was entered with -
        # an outage's `ProviderUnavailableError: ...`, the alert's content (FR-ORCH-16/17) -
        # stays on the run row instead of being replaced by the reason's generic sentence.
        continued = pause_text is None and reason is not None and reason == run.reason
        run.state, run.reason, run.state_entered_at = state, reason, at
        run.revision += 1
        self._save(tx, run)
        tx.execute(
            RUN_CONTROL_STATEMENTS["insert_transition"], run_id=run.run_id,
            revision=run.revision, from_state=came_from, to_state=state, phase=run.phase,
            reason=reason, recorded_at=at)
        self._mirror(tx, run, at, pause_text, keep_text=continued)
        count_event("transition", state)
        if state == BLOCKED:
            count_event("blocker", str(reason))
        LOGGER.info("run transition: run=%s from=%s to=%s phase=%s reason=%s age_s=%s",
                    run.run_id, came_from, state, run.phase, reason, age)

    @staticmethod
    def _mirror(tx: Any, run: Lifecycle, at: str, pause_text: str | None, *,
                keep_text: bool = False) -> None:
        """Keep `run.status` saying what its existing readers need, within its own five values:
        a run nobody is executing is `paused`, a cancelled one `failed`. A run whose scoring
        drained stays `complete` until it is cancelled or fails. `keep_text`: the transition
        continues the stop already mirrored, so a row already showing that status keeps its
        stored reason."""
        text = pause_text or _text_for(run.reason)
        if run.state in (CANCELLED, CANCELLING, FAILED):
            status, completed_at = "failed", at
        elif run.state in (PAUSING, PAUSED, STOPPING, STOPPED, INTERRUPTED, BLOCKED):
            status, completed_at = "paused", None
        else:
            return
        if keep_text and status == run.run_status:
            return
        if run.run_status == "complete" and status == "paused":
            tx.execute(RUN_CONTROL_STATEMENTS["mirror_run_pause_reason"], run_id=run.run_id,
                       pause_reason=text)
            return
        # FR-ORCH-33 subtracts paused intervals from the run's wall clock: one begins here.
        if status == "paused" and run.run_status == "running":
            tx.execute(RUN_CONTROL_STATEMENTS["mirror_control"], run_id=run.run_id,
                       control_id=f"control-{uuid.uuid4().hex}", action="pause", reason=text,
                       at=at)
        tx.execute(RUN_CONTROL_STATEMENTS["mirror_run_status"], run_id=run.run_id, status=status,
                   pause_reason=text, completed_at=completed_at)
        run.run_status = status

    def _settle(
        self, tx: Any, run: Lifecycle, now: datetime, seen: Projection | None = None,
    ) -> Projection:
        """Persist the state `run` has moved to by `now`, if it has moved."""
        seen = project(run, now) if seen is None else seen
        if run.managed and (seen.state, seen.revision) != (run.state, run.revision):
            self._enter(tx, run, seen.state, seen.reason, now)
        return seen

    # -- status and reconciliation (FR-ORCH-47, CT-ORCH-36) ------------------------------------------

    def status(self, run_key: Any, now: datetime | None = None) -> RunStatus:
        """The run's lifecycle at `now` (the injected wall clock when omitted). Writes nothing.

        An expired owner, a passed deadline or a drained intent shows here at once, reconciled
        or not. Storage that cannot answer reads `status_unavailable`, which is no run state."""
        key = _run_key(run_key)
        try:
            with _control_storage():
                at = self._control_now() if now is None else instant(now)
                read = self._cohort_of(key).query
                try:
                    run = self._lifecycle(read, key)
                except RunDeletedError as deleted:
                    return _deleted_status(key, deleted, at)
                actions, resume_hold = self._actions(read, run, at)
        except RunControlUnavailableError:
            moment = instant(now) if now is not None else datetime.now(timezone.utc)
            return RunStatus(
                run_key=key, revision=0, state=STATUS_UNAVAILABLE, observed_at=_stamp(moment),
                reason="control_storage_unavailable",
                reason_text="The state of grading could not be read.")
        return self._status_of(key, run, at, actions, resume_hold)

    @staticmethod
    def _actions(read: Any, run: Lifecycle, at: datetime) -> tuple[tuple[str, ...], str | None]:
        """The permitted commands and the reason a pinned source prevents Start or Resume."""
        seen = project(run, at)
        actions = tuple(TRANSITIONS.get(seen.state, {}))
        hold = replay_hold(read, run.run_id) if START in actions or RESUME in actions else None
        if hold:
            actions = tuple(a for a in actions if a not in (START, RESUME))
        if seen.state in DELETABLE_STATES and deletable(read, run, seen):
            actions += (DELETE,)
        return actions, hold

    @staticmethod
    def _status_of(
        key: RunKey, run: Lifecycle, at: datetime, actions: tuple[str, ...] | None = None,
        resume_hold: str | None = None,
    ) -> RunStatus:
        seen = project(run, at)
        waiting = seen.state == run.state and run.drained
        end = instant(run.ended_at) if run.ended_at and seen.state in TERMINAL_STATES else at
        return RunStatus(
            run_key=key, revision=seen.revision, state=seen.state, observed_at=_stamp(at),
            phase=run.phase, reason=seen.reason, reason_text=_text_for(seen.reason),
            last_heartbeat_at=run.last_heartbeat_at, last_progress_at=run.last_progress_at,
            wait_condition=run.wait_condition if waiting else None,
            wait_deadline_at=run.wait_deadline_at if waiting else None,
            available_actions=(tuple(TRANSITIONS.get(seen.state, {})) if actions is None
                               else actions),
            generation=run.generation, active_attempts=run.active_attempts,
            checkpoint=run.checkpoint, result_revision=run.result_revision,
            started_at=run.started_at, ended_at=run.ended_at,
            elapsed_seconds=(None if run.started_at is None else
                             max((end - instant(run.started_at)).total_seconds(), 0.0)),
            state_age_seconds=(
                None if run.state_entered_at is None or seen.state != run.state
                else max((at - instant(run.state_entered_at)).total_seconds(), 0.0)),
            resume_hold=resume_hold)

    def reconcile(self, run_key: Any, now: datetime | None = None) -> RunStatus:
        """Persist what `status` projects, and finish an accepted Stop or Cancel without a driver
        by reclaiming its outstanding tokens. Never starts anything; an unmanaged run is left
        as it is."""
        key = _run_key(run_key)
        with _control_storage():
            cohort = self._cohort_of(key)
            at = self._control_now() if now is None else instant(now)
            try:
                with cohort.transaction() as tx:
                    run = self._lifecycle(tx.execute, key)
                    if run.managed:
                        if run.state in (STOPPING, CANCELLING):
                            done = STOPPED if run.state == STOPPING else CANCELLED
                            self._enter(tx, run, done, run.reason, at)
                        else:
                            self._settle(tx, run, at)
                    actions, resume_hold = self._actions(tx.execute, run, at)
            except RunDeletedError as deleted:
                return _deleted_status(key, deleted, at)
        self._invalidate_order_cache(key.run_id)
        return self._status_of(key, run, at, actions, resume_hold)

    def managed_run_keys(self, states: tuple[str, ...]) -> tuple[RunKey, ...]:
        """The runs a command manages whose stored lifecycle state is one of `states`, across
        every cohort: what a supervisor reconciles (FR-PIPE-23). Reads one lifecycle row per
        managed run, never the work ledger. A cohort whose storage cannot answer is skipped
        here: its own status read names that."""
        wanted = tuple(states)
        found: list[RunKey] = []
        for cohort_id in sorted(self._cohort_keys()):
            try:
                with _control_storage():
                    rows = self._store.cohort(cohort_id).query(
                        RUN_CONTROL_STATEMENTS["select_lifecycle_states"])
            except RunControlUnavailableError:
                continue
            found.extend(RunKey(cohort_id, str(row["run_id"])) for row in rows
                         if row["state"] in wanted)
        return tuple(found)

    def block_queued(self, run_key: Any, reason: str, now: datetime | None = None) -> RunStatus:
        """Block a queued run that no compatible worker can take, naming why (§4.8.5: a launch
        that cannot obtain a compatible worker becomes Blocked with a named cause). No owner is
        recorded, so the run never reads as Running. Resume after the cause is fixed.

        Refused (`RunStateError`) unless the run is queued at `now`: a run another worker has
        claimed, or one a teacher paused or stopped meanwhile, is left as it is."""
        key, code = _run_key(run_key), _code(reason)
        with _control_storage():
            cohort = self._cohort_of(key)
            at = self._control_now() if now is None else instant(now)
            with cohort.transaction() as tx:
                run = self._lifecycle(tx.execute, key)
                seen = project(run, at)
                if not run.managed or seen.state != QUEUED:
                    raise RunStateError(
                        f"the run is {seen.state!r}, not queued: only a queued run is blocked "
                        "for want of a worker")
                run.pickup_deadline_at = None
                self._enter(tx, run, BLOCKED, code, at)
                actions, resume_hold = self._actions(tx.execute, run, at)
        self._invalidate_order_cache(key.run_id)
        return self._status_of(key, run, at, actions, resume_hold)

    # -- ownership -----------------------------------------------------------------------------------

    def acquire_driver(self, run_key: Any, owner_id: str) -> DriverLease:
        """Claim a queued run for one driver, under a new generation.

        `queued` becomes `running`, or `finishing` when scoring had already drained. Refused
        (`RunStateError`) from any other state, and when the run's frozen configuration is not
        the one its first command pinned. A run's first claim records its cost estimate, as
        `start` does."""
        key, intervals = _run_key(run_key), run_control_intervals()
        with _control_storage():
            cohort = self._cohort_of(key)
            before = self._lifecycle(cohort.query, key)
            if before.state == QUEUED and before.started_at is None:
                self._record_start_estimate(cohort, key.run_id)
            now = self._control_now()
            lease = DriverLease(
                run_key=key, generation=0, token=uuid.uuid4().hex, owner_id=owner_id,
                deadline=self._control_clock().monotonic() + intervals.ttl_s)
            with cohort.transaction() as tx:
                run = self._lifecycle(tx.execute, key)
                seen = project(run, now)
                if not run.managed or seen.state != QUEUED:
                    raise RunStateError(
                        f"the run is {seen.state!r}, not queued: only a queued run is claimed")
                row = tx.execute(RUN_CONTROL_STATEMENTS["select_lifecycle"], run_id=key.run_id)[0]
                if config_digest(row) != run.config_digest:
                    raise RunStateError("the run's frozen configuration changed after its start")
                run.generation = lease.generation = run.generation + 1
                run.owner_id, run.owner_token = owner_id, lease.token
                run.lease_expires_at = _stamp(now + timedelta(seconds=intervals.ttl_s))
                run.last_heartbeat_at = run.last_progress_at = run.idle_since = _stamp(now)
                run.started_at = run.started_at or _stamp(now)
                run.pickup_deadline_at = None
                finishing = (run.phase == PHASE_FINISHING or run.run_status == "complete")
                self._enter(tx, run, FINISHING if finishing else RUNNING, None, now)
                if run.run_status == "paused":
                    tx.execute(RUN_CONTROL_STATEMENTS["mirror_control"], run_id=key.run_id,
                               control_id=f"control-{uuid.uuid4().hex}", action="resume",
                               reason=None, at=_stamp(now))
                tx.execute(RUN_CONTROL_STATEMENTS["mirror_run_acquired"], run_id=key.run_id,
                           started_at=_stamp(now))
        self._invalidate_order_cache(key.run_id)
        return lease

    def _authority_of(
        self, lease: DriverLease | None = None, *, attempt: Attempt | None = None,
        key: RunKey | None = None, generation: int | None = None,
    ) -> RunAuthority:
        holder = lease if lease is not None else attempt
        key = key if key is not None else holder.run_key
        return RunAuthority(
            cohort_id=key.cohort_id, run_id=key.run_id,
            generation=holder.generation if generation is None else generation,
            now=self._control_now, monotonic=self._control_clock().monotonic,
            lease=lease, attempt=attempt)

    @contextmanager
    def driving(self, lease: DriverLease) -> Iterator[None]:
        """Bind a driver's authority to this thread: every guarded write inside must prove it.

        A thread started inside does not inherit it; bind again there."""
        with bind_authority(self._authority_of(lease)):
            yield

    @contextmanager
    def attempting(self, attempt: Attempt) -> Iterator[None]:
        """Bind one attempt to this thread, on top of the driver's authority if that is bound."""
        bound = current_authority(attempt.run_key.run_id)
        lease = bound.lease if bound is not None else None
        authority = self._authority_of(lease, attempt=attempt, generation=attempt.generation,
                                       key=attempt.run_key)
        with bind_authority(authority):
            yield

    @contextmanager
    def _owned(self, lease: DriverLease) -> Iterator[tuple[Any, Lifecycle, datetime]]:
        """One transaction whose caller proved it still owns the run."""
        with _control_storage():
            cohort = self._cohort_of(lease.run_key)
            with cohort.transaction() as tx:
                authority = self._authority_of(lease)
                run = check_authority(tx.execute, lease.run_key.run_id, authority)
                assert run is not None
                yield tx, run, self._control_now()

    def heartbeat_driver(self, lease: DriverLease) -> None:
        """Renew an ownership that has not expired. It moves no step deadline and is no progress,
        and it does not change the command revision."""
        ttl = run_control_intervals().ttl_s
        began = self._control_clock().monotonic()
        with self._owned(lease) as (tx, run, now):
            run.last_heartbeat_at = _stamp(now)
            run.lease_expires_at = _stamp(now + timedelta(seconds=ttl))
            self._save(tx, run)
        lease.deadline = began + ttl

    def record_progress(self, lease: DriverLease, checkpoint: str | None = None) -> None:
        """Record a meaningful advance: the no-headway clock restarts and a wait ends."""
        with self._owned(lease) as (tx, run, now):
            self._progressed(run, now)
            if checkpoint is not None:
                run.checkpoint = _code(checkpoint)
            self._save(tx, run)

    @staticmethod
    def _progressed(run: Lifecycle, now: datetime) -> None:
        run.last_progress_at = run.idle_since = _stamp(now)
        run.wait_condition = run.wait_deadline_at = None

    @contextmanager
    def driver_step(
        self, lease: DriverLease, step: str, seconds: float | None = None,
    ) -> Iterator[None]:
        """A bounded step that is not a unit (preparing feedback, grades). While it is open the
        run has work in progress; past its deadline the run is Blocked."""
        bound = step_deadline_s() if seconds is None else seconds
        with self._owned(lease) as (tx, run, now):
            if run.state == PAUSING:
                reject_stale(run, run.run_id, "run_is_pausing")
            run.active_step = _code(step)
            run.step_deadline_at = _stamp(now + timedelta(seconds=bound))
            self._save(tx, run)
        finished = False
        try:
            yield
            finished = True
        finally:
            try:
                with self._owned(lease) as (tx, run, now):
                    run.active_step = run.step_deadline_at = None
                    run.idle_since = _stamp(now)
                    if finished:
                        self._progressed(run, now)
                    self._save(tx, run)
                    self._settle(tx, run, now)
            except StaleAttemptError:
                # A step that committed the results ended its own ownership by succeeding.
                if finished and self.status(lease.run_key).state != RESULTS_READY:
                    raise

    def declare_wait(self, lease: DriverLease, condition: str, seconds: float) -> str:
        """Record a bounded wait, and return its deadline. Waits are bounded together: none may
        end later than `headway_limit`, counted from the run's last progress."""
        with self._owned(lease) as (tx, run, now):
            limit = headway_limit(run, now)
            run.wait_condition = _code(condition)
            run.wait_deadline_at = _stamp(min(now + timedelta(seconds=seconds), limit))
            self._save(tx, run)
        return run.wait_deadline_at

    def block_run(self, lease: DriverLease, reason: str) -> None:
        """End this ownership with a named, resumable blocker."""
        self._leave(lease, BLOCKED, _code(reason))

    def fail_run(self, lease: DriverLease, reason: str) -> None:
        """End the run: not retryable for this pinned run."""
        self._leave(lease, FAILED, _code(reason))

    def _leave(self, lease: DriverLease, state: str, reason: str) -> None:
        with self._owned(lease) as (tx, run, now):
            if run.state == PAUSING:
                # The teacher's Pause was accepted first; it keeps the run, with the new reason.
                state = state if state == FAILED else PAUSED
            self._enter(tx, run, state, reason, now)
        self._invalidate_order_cache(lease.run_key.run_id)

    def commit_results_ready(self, tx: Any, run_id: str, result_revision: str) -> None:
        """Record that a coherent results revision is durable, in the transaction that made it so.

        `finishing` becomes `results_ready` and the ownership ends with it: a later write must be
        made outside `driving`. Refused for a driver that no longer owns the run,
        and while a Pause is draining: it waits for Resume. The contents, and what may be
        released, are #997's and #993's."""
        authority = current_authority(run_id)
        run = check_authority(tx.execute, run_id, authority)
        if run is None or run.state != FINISHING or run.active_attempts:
            reject_stale(run, run_id, "not_finishing")
        run.result_revision = result_revision
        self._enter(tx, run, RESULTS_READY, None, self._control_now())

    # -- claims and attempts (FR-ORCH-49, CT-ORCH-37) -------------------------------------------------

    def claim(self, run_key: Any, generation: int, stage: str, n: int) -> tuple[Attempt, ...]:
        """Claim up to `n` ready units of one stage of THIS run, each under a fresh token.

        Empty when nothing is ready or a Pause is draining. `StaleAttemptError` when
        `generation` does not own the run now."""
        key = _run_key(run_key)
        if n <= 0:
            raise WorkLedgerError(f"claim(n={n}) claims a positive number of units")
        bound = current_authority(key.run_id)
        lease = bound.lease if bound is not None else None
        authority = self._authority_of(lease, key=key, generation=generation)
        with _control_storage(), bind_authority(authority):
            cohort = self._cohort_of(key)
            run = check_authority(cohort.query, key.run_id, authority)
            if run is None:
                raise StaleAttemptError("run_is_not_managed")
            if run.state == PAUSING:
                return ()
            attempts: list[Attempt] = []
            self._claim_pass(f"driver-{generation}", stage, n, run_id=key.run_id,
                             attempts=attempts)
            if not attempts and key.run_id in self._runs_missing_units():
                self.enumerate_units(key.run_id)
                self._claim_pass(f"driver-{generation}", stage, n, run_id=key.run_id,
                                 attempts=attempts)
        return tuple(attempts)

    def _open_attempt(self, tx: Any, row: Any, stage: str) -> Attempt:
        """Record the attempt behind a claim, in the claim's own transaction."""
        authority = current_authority(row["run_id"])
        now, token = self._control_now(), uuid.uuid4().hex
        deadline = _stamp(now + timedelta(seconds=step_deadline_s()))
        tx.execute(
            RUN_CONTROL_STATEMENTS["insert_attempt"], attempt_token=token,
            run_id=row["run_id"], work_id=row["work_id"], generation=authority.generation,
            stage=stage, claimed_at=_stamp(now), step_deadline_at=deadline)
        return Attempt(
            run_key=RunKey(authority.cohort_id, authority.run_id), work_id=row["work_id"],
            generation=authority.generation, token=token, stage=stage,
            step_deadline_at=deadline, unit=self._unit_from_row(row))

    def _attempt_authority(self, run_id: str, attempt: Attempt | None) -> RunAuthority | None:
        """The authority a unit's outcome is reported under: the attempt named, else the bound
        one. An explicit attempt of another run keeps its own run, and is refused as foreign."""
        bound = current_authority()
        if attempt is None:
            return bound
        lease = bound.lease if bound is not None and bound.run_id == run_id else None
        return self._authority_of(lease, attempt=attempt, key=attempt.run_key,
                                  generation=attempt.generation)

    def _close_attempt(
        self, tx: Any, run: Lifecycle, attempt: Attempt, outcome: str, *, progressed: bool,
    ) -> None:
        """End one attempt and, when a Pause was waiting only for it, the drain."""
        now = self._control_now()
        tx.execute(RUN_CONTROL_STATEMENTS["close_attempt"], attempt_token=attempt.token,
                   state=outcome, ended_at=_stamp(now))
        run.active_attempts -= 1
        run.idle_since = _stamp(now)
        if progressed:
            self._progressed(run, now)
        self._save(tx, run)
        if run.state == PAUSING and run.drained:
            self._enter(tx, run, PAUSED, run.reason, now)

    def _report_attempt(
        self, cohort: Any, run_id: str, work_id: str, attempt: Attempt | None, outcome: str,
        statement: str | None, **params: Any,
    ) -> bool:
        """Commit one attempt's outcome on a managed run: the fence, the unit and the attempt in
        one transaction. False when this same attempt had already reported `outcome`."""
        authority = self._attempt_authority(run_id, attempt)
        with cohort.transaction() as tx:
            if authority is not None and authority.attempt is not None:
                rows = tx.execute(RUN_CONTROL_STATEMENTS["select_attempt"],
                                  attempt_token=authority.attempt.token)
                if (rows and rows[0]["state"] == outcome and rows[0]["work_id"] == work_id
                        and rows[0]["run_id"] == run_id):
                    return False  # a report replayed after its own commit changes nothing
            run = check_authority(tx.execute, run_id, authority, work_id=work_id)
            assert run is not None and authority is not None and authority.attempt is not None
            if statement is not None:
                tx.execute(ORCH_STATEMENTS[statement], work_id=work_id, **params)
            self._close_attempt(tx, run, authority.attempt, outcome,
                                progressed=outcome != "requeued")
        self._invalidate_order_cache(run_id)
        return True

    def _strike_attempt(
        self, cohort: Any, run_id: str, work_id: str, message: str, max_attempts: int,
    ) -> None:
        """A worker's failed try at the unit it is still holding. The attempt stays open until
        the ledger quarantines the unit, so the worker may try again under the same token."""
        authority = current_authority(run_id)
        with cohort.transaction() as tx:
            rows = tx.execute(RUN_CONTROL_STATEMENTS["select_attempt"],
                              attempt_token=authority.attempt.token)
            if rows and rows[0]["state"] == "failed" and rows[0]["work_id"] == work_id:
                return  # already quarantined by this attempt; the record stands
            run = check_authority(tx.execute, run_id, authority, work_id=work_id)
            tx.execute(RUN_CONTROL_STATEMENTS["record_strike"], work_id=work_id,
                       max_attempts=max_attempts, last_error=message)
            unit = tx.execute(ORCH_STATEMENTS["select_unit_status"], work_id=work_id)
            if unit and unit[0]["status"] == "quarantined":
                self._close_attempt(tx, run, authority.attempt, "failed", progressed=True)
            else:
                # A counted strike is headway: the ledger's ceiling bounds how many there are.
                self._progressed(run, self._control_now())
                self._save(tx, run)
        self._invalidate_order_cache(run_id)

    # -- what the driver's own ledger calls mean on a managed run ------------------------------------

    def _policy_pause(
        self, tx: Any, run: Lifecycle, reason: str, pause_text: str,
    ) -> None:
        """Pause a run from inside its own execution (a ceiling, an outage, a fault): admitted
        attempts drain first, exactly as after a teacher's Pause."""
        now = self._control_now()
        if run.state == PAUSING:
            return
        run.drain_deadline_at = self._drain_deadline(run, now)
        self._enter(tx, run, PAUSED if run.drained else PAUSING, reason, now,
                    pause_text=pause_text)

    def _pause_managed(self, cohort: Any, run_id: str, pause_text: str) -> str:
        with cohort.transaction() as tx:
            run = check_authority(tx.execute, run_id, current_authority())
            self._policy_pause(tx, run, "policy_pause", pause_text)
        self._invalidate_order_cache(run_id)
        return run.run_status

    def _complete_managed(
        self, cohort: Any, run_id: str, generation: int | None = None,
    ) -> None:
        """`running` becomes `finishing` once no unit is open: scoring drained, results are not
        ready. Decided in the same transaction as the write."""
        with cohort.transaction() as tx:
            run = load_lifecycle(tx.execute, run_id)
            now = self._control_now()
            bound = current_authority(run_id)
            if generation is None:
                generation = bound.generation if bound is not None else None
            if run is not None and generation != run.generation:
                return  # a superseded driver's follow-on
            if (run is None or project(run, now).state != RUNNING or run.active_attempts
                    or tx.execute(ORCH_STATEMENTS["select_run_open_units"],
                                  run_id=run_id)[0]["n"]):
                return
            self._scoring_drained(tx, run, now)

    def finish_parked_run(self, lease: DriverLease) -> bool:
        """Enter finishing for a pinned, nonempty run whose real plan has no scoring work.

        Enumeration also checks the deterministic-only exception for held papers. The
        ordinary completion probe still requires work rows; an unplanned ledger is not proof.
        """
        run_id = lease.run_key.run_id
        manifest = self.run_manifest(run_id)
        if manifest is None or not manifest.expected or manifest.admitted:
            return False
        report = self.enumerate_units(run_id)
        if report.units_enumerated or report.by_status:
            return False
        with self._owned(lease) as (tx, run, now):
            if run.active_attempts or tx.execute(ORCH_STATEMENTS["select_any_work_unit"], run_id=run_id):
                return False
            state = project(run, now).state
            if state == RUNNING:
                self._scoring_drained(tx, run, now)
                return True
            # A resumed finishing pass rechecks the same manifest and does not rescore.
            return state == FINISHING

    def _scoring_drained(self, tx: Any, run: Lifecycle, now: datetime) -> None:
        tx.execute(
            ORCH_STATEMENTS["transition_run_status"], run_id=run.run_id, to_status="complete",
            pause_reason=None, completed_at=_stamp(now), from_status="running")
        self._progressed(run, now)
        run.checkpoint = "scoring_drained"
        self._enter(tx, run, FINISHING, None, now)


def _deleted_status(key: RunKey, deleted: RunDeletedError, at: datetime) -> RunStatus:
    """A deleted run's status: its tombstone and nothing else. No owner, no actions, no
    elapsed time."""
    return RunStatus(
        run_key=key, revision=deleted.revision, state=DELETED, observed_at=_stamp(at),
        reason="run_deleted", reason_text=DELETE_REFUSAL_TEXT["run_deleted"],
        ended_at=deleted.deleted_at)


def _code(value: str) -> str:
    if not isinstance(value, str) or not _REASON_CODE.match(value):
        raise WorkLedgerError(
            f"a run reason, step or checkpoint is a short lower-case code, got {value!r}")
    return value
