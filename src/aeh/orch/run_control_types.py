"""The values the run-control interface exchanges, and the transition table (design §4.8.5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any, Mapping

NOT_STARTED = "not_started"
QUEUED = "queued"
RUNNING = "running"
FINISHING = "finishing"
PAUSING = "pausing"
STOPPING = "stopping"
CANCELLING = "cancelling"
PAUSED = "paused"
STOPPED = "stopped"
INTERRUPTED = "interrupted"
BLOCKED = "blocked"
RESULTS_READY = "results_ready"
FAILED = "failed"
CANCELLED = "cancelled"
STATUS_UNAVAILABLE = "status_unavailable"

PHASE_SCORING = "scoring"
PHASE_FINISHING = "finishing"

#: A live owner may be executing in these states, and only in these.
OWNED_STATES = frozenset({RUNNING, FINISHING, PAUSING})
TERMINAL_STATES = frozenset({RESULTS_READY, FAILED, CANCELLED})

START, PAUSE, RESUME, STOP, CANCEL, DELETE = (
    "start", "pause", "resume", "stop", "cancel", "delete")
#: The command vocabulary. `delete` is a known word, refused by name until #993 implements it.
RUN_ACTIONS = (START, PAUSE, RESUME, STOP, CANCEL, DELETE)

_RESUMABLE_EXITS = {RESUME: QUEUED, STOP: STOPPED, CANCEL: CANCELLED}
_OWNED_EXITS = {PAUSE: PAUSING, STOP: STOPPING, CANCEL: CANCELLING}

#: Every legal command, as state -> action -> the state acceptance records.
TRANSITIONS: Mapping[str, Mapping[str, str]] = MappingProxyType({
    NOT_STARTED: {START: QUEUED, CANCEL: CANCELLED},
    QUEUED: {PAUSE: PAUSED, STOP: STOPPED, CANCEL: CANCELLED},
    RUNNING: _OWNED_EXITS,
    FINISHING: _OWNED_EXITS,
    PAUSING: {STOP: STOPPING, CANCEL: CANCELLING},
    STOPPING: {CANCEL: CANCELLING},
    PAUSED: _RESUMABLE_EXITS,
    INTERRUPTED: _RESUMABLE_EXITS,
    BLOCKED: _RESUMABLE_EXITS,
    STOPPED: {RESUME: QUEUED, CANCEL: CANCELLED},
})

#: What each reason means, in words a teacher reads: content-free, no ids.
REASON_TEXT: Mapping[str, str] = MappingProxyType({
    "start_requested": "Grading is waiting for a worker.",
    "resume_requested": "Grading is waiting for a worker.",
    "pause_requested": "Grading was paused.",
    "stop_requested": "Grading was stopped.",
    "cancel_requested": "Grading was cancelled.",
    "cost_ceiling": "Grading paused at its cost limit.",
    "policy_pause": "Grading paused because of a problem that needs attention.",
    "owner_expired": "The program grading this class stopped responding.",
    "owner_clock_unverifiable": "The computer's clock changed while grading was running.",
    "step_deadline_passed": "A grading step took longer than allowed.",
    "wait_deadline_passed": "Grading waited longer than allowed to try again.",
    "no_headway": "Grading stopped making progress.",
    "no_worker_picked_up": "No worker started grading in time.",
    "earlier_run_has_no_worker": "Grading was started earlier and no worker is running it.",
    "earlier_run_grades_unfinished":
        "Scoring finished earlier but the grades were not prepared.",
})

#: Shown for a reason a driver named itself (`block_run`, `fail_run`).
OTHER_REASON_TEXT = "Grading stopped because of a problem that needs attention."


@dataclass(frozen=True)
class RunKey:
    """The cohort and run a command names. Both must match the ledger."""

    cohort_id: str
    run_id: str


@dataclass(frozen=True)
class CommandReceipt:
    """What one command durably recorded. Replaying the command returns an equal receipt.

    `state` is what acceptance recorded (an intent such as `pausing`, not its completion), or
    the unchanged state on a refusal. `outcome` is `accepted`, `refused` or `conflict`."""

    command_id: str
    run_key: RunKey
    action: str
    outcome: str
    reason: str | None
    state: str
    revision: int
    recorded_at: str

    @property
    def accepted(self) -> bool:
        return self.outcome == "accepted"


@dataclass(frozen=True)
class RunStatus:
    """One run's lifecycle as of `observed_at`. Reading it writes nothing."""

    run_key: RunKey
    revision: int
    state: str
    observed_at: str
    phase: str = PHASE_SCORING
    reason: str | None = None
    reason_text: str | None = None
    last_heartbeat_at: str | None = None
    last_progress_at: str | None = None
    wait_condition: str | None = None
    wait_deadline_at: str | None = None
    available_actions: tuple[str, ...] = ()
    generation: int = 0
    active_attempts: int = 0
    checkpoint: str | None = None
    result_revision: str | None = None
    started_at: str | None = None
    ended_at: str | None = None
    elapsed_seconds: float | None = None
    state_age_seconds: float | None = None


@dataclass(eq=False)
class DriverLease:
    """One driver's ownership of one run. Only `heartbeat_driver` moves its deadline.

    The deadline is on this process's monotonic clock, so the owner sees its own expiry even
    when the wall clock moves backwards (CT-STORE-14)."""

    run_key: RunKey
    generation: int
    token: str = field(repr=False)
    owner_id: str
    deadline: float = field(repr=False)


@dataclass(frozen=True)
class Attempt:
    """One claim of one unit, by one driver generation, under its own token."""

    run_key: RunKey
    work_id: str
    generation: int
    token: str = field(repr=False)
    stage: str
    step_deadline_at: str
    unit: Any = field(repr=False, default=None, compare=False)


def instant(value: "str | datetime") -> datetime:
    """A stored or supplied time as an aware datetime; a naive one is read as UTC."""
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
