"""Run ownership and attempt fences: what a write must prove before it may land (FR-ORCH-49).

`project` is the one definition of a run's state at an instant. A status read, a command, a
claim and a guarded write all go through it, so an expiry takes effect for all four at the same
moment and needs nobody to acknowledge it (NFR-ORCH-07).

**Clocks.** Deadlines are stored and compared as UTC instants, because the reader of a status is
usually another process and the store's lease counter means nothing outside the process that
issued it. The owner also holds its deadline on its own monotonic clock (`DriverLease`), so a
wall clock that moves backwards cannot extend an ownership its holder let lapse, and
`project` reads an owner whose heartbeat lies in the future as unverifiable (CT-STORE-14).
"""

from __future__ import annotations

import logging
import threading
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterator

from aeh.store.run_fence import register_run_guard

from .errors import StaleAttemptError
from .run_control_settings import run_control_intervals, step_deadline_s
from .run_control_statements import RUN_CONTROL_STATEMENTS
from .run_control_types import (
    BLOCKED, CANCELLED, CANCELLING, FAILED, FINISHING, INTERRUPTED, NOT_STARTED, OWNED_STATES,
    PAUSED, PAUSING, PHASE_FINISHING, PHASE_SCORING, QUEUED, RESULTS_READY, RUNNING, STOPPED,
    STOPPING, Attempt, DriverLease, instant,
)

LOGGER = logging.getLogger("aeh.orch.run_control")

#: Reads one declared statement: a transaction's `execute` or a handle's `query`.
Reader = Callable[..., Any]

_COUNTS: Counter[tuple[str, str]] = Counter()
_COUNTS_LOCK = threading.Lock()


def count_event(kind: str, detail: str) -> None:
    with _COUNTS_LOCK:
        _COUNTS[(kind, detail)] += 1


def run_control_counters() -> dict[tuple[str, str], int]:
    """This process's content-free counts, keyed `(kind, detail)`: `transition` by state,
    `blocker` and `stale_rejection` by reason, `command` by outcome."""
    with _COUNTS_LOCK:
        return dict(_COUNTS)


# --- the lifecycle row -----------------------------------------------------------------------


@dataclass
class Lifecycle:
    """One run's lifecycle row, beside the run columns and attempt totals read with it."""

    run_id: str
    cohort_id: str
    run_status: str
    backend_profile: str
    managed: bool
    revision: int
    state: str
    phase: str
    reason: str | None
    config_digest: str
    generation: int
    owner_id: str | None
    owner_token: str | None
    lease_expires_at: str | None
    last_heartbeat_at: str | None
    last_progress_at: str | None
    idle_since: str | None
    active_step: str | None
    step_deadline_at: str | None
    wait_condition: str | None
    wait_deadline_at: str | None
    pickup_deadline_at: str | None
    drain_deadline_at: str | None
    checkpoint: str | None
    result_revision: str | None
    state_entered_at: str | None
    started_at: str | None
    ended_at: str | None
    active_attempts: int
    first_step_deadline_at: str | None
    last_step_deadline_at: str | None

    @property
    def drained(self) -> bool:
        """Nothing admitted is still running: no active attempt and no open step."""
        return self.active_attempts == 0 and self.active_step is None

    def clear_owner(self) -> None:
        """End the current ownership. The generation moves, so its tokens cannot come back."""
        self.generation += 1
        self.owner_id = self.owner_token = self.lease_expires_at = None
        self.active_step = self.step_deadline_at = None
        self.wait_condition = self.wait_deadline_at = None
        self.drain_deadline_at = None


#: The columns `upsert_lifecycle` writes, in the row's own names.
LIFECYCLE_COLUMNS = (
    "run_id", "revision", "state", "phase", "reason", "config_digest", "generation", "owner_id",
    "owner_token", "lease_expires_at", "last_heartbeat_at", "last_progress_at", "idle_since", "active_step",
    "step_deadline_at", "wait_condition", "wait_deadline_at", "pickup_deadline_at",
    "drain_deadline_at", "checkpoint", "result_revision", "state_entered_at", "started_at",
    "ended_at",
)


def config_digest(row: Any) -> str:
    """The identity of the run's frozen configuration. Its panel may shrink after an OOM
    (RES-13) and is not part of it."""
    from hashlib import sha256

    frozen = "\x00".join((str(row["package_version_id"] or ""),
                          str(row["backend_profile"] or ""), str(row["provider_config"] or ""),
                          str(row["run_config"] or "")))
    return sha256(frozen.encode("utf-8")).hexdigest()


def load_lifecycle(read: Reader, run_id: str) -> Lifecycle | None:
    """The run's lifecycle, or None when there is no such run.

    A run no command ever managed has no row. It is read as revision 0 in the state its ledger
    proves, and never as Running: no owner was recorded, so none is invented."""
    rows = read(RUN_CONTROL_STATEMENTS["select_lifecycle"], run_id=run_id)
    if not rows:
        return None
    row = rows[0]
    managed = row["state"] is not None
    values = {name: row[name] for name in LIFECYCLE_COLUMNS if name != "run_id"}
    found = Lifecycle(
        run_id=str(row["run_id"]), cohort_id=str(row["cohort_id"]),
        run_status=str(row["run_status"]), backend_profile=str(row["backend_profile"] or ""),
        managed=managed, active_attempts=int(row["active_attempts"] or 0),
        first_step_deadline_at=row["first_step_deadline_at"],
        last_step_deadline_at=row["last_step_deadline_at"], **values)
    if managed:
        return found
    state, phase, reason = _unmanaged_state(read, found)
    return replace(
        found, revision=0, generation=0, state=state, phase=phase, reason=reason,
        config_digest=config_digest(row), started_at=row["run_started_at"],
        ended_at=row["run_completed_at"])


def _unmanaged_state(read: Reader, run: Lifecycle) -> tuple[str, str, str | None]:
    status = run.run_status
    if status == "pending":
        return NOT_STARTED, PHASE_SCORING, None
    if status == "paused":
        return PAUSED, PHASE_SCORING, "policy_pause"
    if status == "failed":
        return FAILED, PHASE_SCORING, None
    if status == "complete":
        # Scoring drained is not results ready: only stored grades for every submission are.
        graded = (read(RUN_CONTROL_STATEMENTS["select_any_grade"], run_id=run.run_id)
                  and not read(RUN_CONTROL_STATEMENTS["select_ungraded_submission"],
                               run_id=run.run_id))
        if graded:
            return RESULTS_READY, PHASE_FINISHING, None
        return INTERRUPTED, PHASE_FINISHING, "earlier_run_grades_unfinished"
    return INTERRUPTED, PHASE_SCORING, "earlier_run_has_no_worker"


def run_presence(read: Reader, run_id: str) -> tuple[bool, bool]:
    """Whether a command manages the run, and whether the run was deleted (FR-ORCH-50)."""
    row = read(RUN_CONTROL_STATEMENTS["select_managed"], run_id=run_id)[0]
    return row["managed"] is not None, row["deleted"] is not None


def is_managed(read: Reader, run_id: str) -> bool:
    return run_presence(read, run_id)[0]


# --- the state at an instant -------------------------------------------------------------------


@dataclass(frozen=True)
class Projection:
    """A run's state at one instant. `revision` is one past the stored one when the instant has
    moved the state, so a client sees the same number whether or not anybody persisted it."""

    state: str
    reason: str | None
    revision: int


def _reached(deadline: str | None, now: datetime) -> bool:
    return deadline is not None and instant(deadline) <= now


def project(run: Lifecycle, now: datetime) -> Projection:
    """The state `run` is in at `now`. At most one hop from the stored one."""
    moved = _moved(run, now)
    if moved is None:
        return Projection(run.state, run.reason, run.revision)
    return Projection(moved[0], moved[1], run.revision + 1)


def _moved(run: Lifecycle, now: datetime) -> tuple[str, str | None] | None:
    if run.state == QUEUED and _reached(run.pickup_deadline_at, now):
        return BLOCKED, "no_worker_picked_up"
    if run.state in (RUNNING, FINISHING):
        return _execution_fault(run, now)
    if run.state == PAUSING and (
            run.drained or _owner_fault(run, now) is not None
            or _reached(run.drain_deadline_at, now)):
        return PAUSED, run.reason
    if run.state == STOPPING and run.active_attempts == 0:
        return STOPPED, run.reason
    if run.state == CANCELLING and run.active_attempts == 0:
        return CANCELLED, run.reason
    return None


def _owner_fault(run: Lifecycle, now: datetime) -> str | None:
    if run.lease_expires_at is None or _reached(run.lease_expires_at, now):
        return "owner_expired"
    if run.last_heartbeat_at is not None:
        beat = instant(run.last_heartbeat_at)
        ttl = instant(run.lease_expires_at) - beat
        if beat - now > ttl:
            return "owner_clock_unverifiable"
    return None


def _execution_fault(run: Lifecycle, now: datetime) -> tuple[str, str] | None:
    """Why a run with a recorded owner is not executing: its owner is gone, or it is stuck."""
    owner = _owner_fault(run, now)
    if owner is not None:
        return INTERRUPTED, owner
    if _reached(run.first_step_deadline_at, now) or _reached(run.step_deadline_at, now):
        return BLOCKED, "step_deadline_passed"
    if not run.drained:
        return None
    if run.wait_deadline_at is not None:
        # A declared wait is bounded when it is declared, so it cannot renew a run for ever.
        return (BLOCKED, "wait_deadline_passed") if _reached(run.wait_deadline_at, now) else None
    # Idle since the last admitted work ended. Work that ends without progress restarts this
    # clock too, but not for ever: `headway_limit` bounds it from the last real progress.
    idle = timedelta(seconds=run_control_intervals().no_headway_s)
    since = run.idle_since or run.last_progress_at
    if since is not None and instant(since) + idle <= now:
        return BLOCKED, "no_headway"
    if headway_limit(run, now) <= now:
        return BLOCKED, "no_headway"
    return None


def headway_limit(run: Lifecycle, now: datetime) -> datetime:
    """The latest instant a run may reach without real progress: one whole step, and then the
    longest the declared waits may last."""
    since = instant(run.last_progress_at) if run.last_progress_at else now
    return since + timedelta(seconds=step_deadline_s() + run_control_intervals().max_wait_s)


# --- authority -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class RunAuthority:
    """What the code running on this thread may write: one run's, as one driver generation, and
    one unit of it when an attempt is bound."""

    cohort_id: str
    run_id: str
    generation: int
    now: Callable[[], datetime]
    monotonic: Callable[[], float]
    lease: DriverLease | None = None
    attempt: Attempt | None = None


_AUTHORITY: ContextVar[RunAuthority | None] = ContextVar("aeh_run_authority", default=None)


def current_authority(run_id: str | None = None) -> RunAuthority | None:
    """The authority bound on this thread; with `run_id`, only if it is for that run."""
    bound = _AUTHORITY.get()
    if bound is None or (run_id is not None and bound.run_id != run_id):
        return None
    return bound


@contextmanager
def bind_authority(authority: RunAuthority | None) -> Iterator[None]:
    token = _AUTHORITY.set(authority)
    try:
        yield
    finally:
        _AUTHORITY.reset(token)


def reject_stale(run: "Lifecycle | None", run_id: str, reason: str) -> None:
    """Refuse a write, counting the rejection by reason without its content."""
    count_event("stale_rejection", reason)
    LOGGER.warning("run write refused: reason=%s run=%s phase=%s state=%s", reason, run_id,
                   run.phase if run else None, run.state if run else None)
    raise StaleAttemptError(reason)


def check_authority(
    read: Reader, run_id: str, authority: RunAuthority | None, *,
    work_id: str | None = None, after_results: bool = False, teacher_action: bool = False,
) -> Lifecycle | None:
    """The run's lifecycle when `authority` may write to it now. None on an unmanaged run.

    Called with the reader of the transaction that is about to write: BEGIN IMMEDIATE holds the
    database's write lock, so what is true here is still true at the commit. A deleted run
    accepts no write from anybody: nothing may bring its rows back (CT-ORCH-38)."""
    managed, deleted = run_presence(read, run_id)
    if deleted:
        reject_stale(None, run_id, "run_deleted")
    if not managed:
        if authority is not None:
            reject_stale(None, run_id, "foreign_run")
        return None
    run = load_lifecycle(read, run_id)
    assert run is not None
    now = authority.now() if authority is not None else datetime.now(timezone.utc)
    state = project(run, now).state
    if authority is None:
        allowed = ((after_results and state == RESULTS_READY)
                   or (teacher_action and state not in (CANCELLING, CANCELLED, FAILED)))
        if not allowed or work_id is not None:
            reject_stale(run, run_id, "no_run_authority")
        return run
    if authority.run_id != run_id or authority.cohort_id != run.cohort_id:
        reject_stale(run, run_id, "foreign_run")
    if authority.generation != run.generation:
        reject_stale(run, run_id, "superseded_generation")
    if state not in OWNED_STATES:
        reject_stale(run, run_id, f"run_is_{state}")
    lease = authority.lease
    if lease is not None and (lease.token != run.owner_token
                              or authority.monotonic() >= lease.deadline):
        reject_stale(run, run_id, "owner_expired")
    if authority.attempt is not None:
        _check_attempt(read, run, authority.attempt, now, work_id)
    elif work_id is not None:
        reject_stale(run, run_id, "no_attempt")
    return run


def _check_attempt(
    read: Reader, run: Lifecycle, attempt: Attempt, now: datetime, work_id: str | None,
) -> None:
    rows = read(RUN_CONTROL_STATEMENTS["select_attempt"], attempt_token=attempt.token)
    if (not rows or rows[0]["run_id"] != run.run_id or rows[0]["work_id"] != attempt.work_id
            or int(rows[0]["generation"]) != run.generation):
        reject_stale(run, run.run_id, "foreign_attempt")
    if work_id is not None and work_id != attempt.work_id:
        reject_stale(run, run.run_id, "foreign_unit")
    if rows[0]["state"] != "active":
        reject_stale(run, run.run_id, "superseded_attempt")
    if _reached(rows[0]["step_deadline_at"], now):
        reject_stale(run, run.run_id, "step_deadline_passed")


def _guard_run_write(
    tx: Any, run_id: str | None, *, work_id: str | None = None, after_results: bool = False,
    teacher_action: bool = False,
) -> None:
    bound = current_authority()
    if run_id is None:
        rows = tx.execute(RUN_CONTROL_STATEMENTS["select_unit_run"], work_id=work_id)
        if not rows:
            return  # no such unit: the writer's own guarded statement touches nothing
        run_id = str(rows[0]["run_id"])
    check_authority(tx.execute, run_id, bound, work_id=work_id, after_results=after_results,
                    teacher_action=teacher_action)


register_run_guard(_guard_run_write)
