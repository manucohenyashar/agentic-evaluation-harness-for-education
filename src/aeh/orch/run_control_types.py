"""The values the run-control interface exchanges, and the transition table (design §4.8.5)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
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
#: A run's tombstone, outside working and history reads (FR-ORCH-50). Read from the tombstone,
#: never stored as a lifecycle state.
DELETED = "deleted"

PHASE_SCORING = "scoring"
PHASE_FINISHING = "finishing"

#: A live owner may be executing in these states, and only in these.
OWNED_STATES = frozenset({RUNNING, FINISHING, PAUSING})
TERMINAL_STATES = frozenset({RESULTS_READY, FAILED, CANCELLED})

START, PAUSE, RESUME, STOP, CANCEL, DELETE = (
    "start", "pause", "resume", "stop", "cancel", "delete")
#: The command vocabulary.
RUN_ACTIONS = (START, PAUSE, RESUME, STOP, CANCEL, DELETE)

#: The quiescent states Delete is considered from (§4.8.5); it still needs a fresh
#: confirmation, no active attempt and no release protection. Delete is not in `TRANSITIONS`:
#: its target is a tombstone, not a lifecycle state, and protection decides it as much as state.
DELETABLE_STATES = frozenset({
    NOT_STARTED, PAUSED, STOPPED, INTERRUPTED, BLOCKED, RESULTS_READY, FAILED, CANCELLED})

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
    "no_expected_papers": "There are no answer sheets for this class. Load the papers before starting grading.",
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
    # Why no worker could take a queued run, or why a worker gave its run up (FR-PIPE-23).
    "backend_profile_changed":
        "This grading run started with settings this computer is not using now. Switch back "
        "to them, then resume.",
    "run_config_unavailable":
        "The settings this grading run started with could not be loaded.",
    "frozen_config_changed":
        "This grading run's settings changed after it started, so it cannot continue.",
    "worker_unavailable": "A worker could not be started for this grading run.",
    "start_refused": "Grading could not start with the settings this run started with.",
    "results_not_committed": "Grading stopped before its results were prepared.",
    "legacy_source_unpinned":
        "A paper was read again after this grading run began, so it cannot continue. "
        "Start a new grading run for the class.",
    "pinned_source_changed":
        "A paper was replaced or read again after this grading run began, so it cannot "
        "continue on the paper it started with. Cancel it and start a new grading run.",
})

#: Shown for a reason a driver named itself (`block_run`, `fail_run`).
OTHER_REASON_TEXT = "Grading stopped because of a problem that needs attention."

#: Why a Delete was refused, in words a teacher reads: content-free, no ids.
DELETE_REFUSAL_TEXT: Mapping[str, str] = MappingProxyType({
    "confirmation_required": "Confirm that you want to delete this grading run.",
    "confirmation_mismatch":
        "The confirmation was for another grading run or an earlier state of it. "
        "Check the run and confirm again.",
    "run_active": "Grading is still running. Stop or cancel it first, then delete it.",
    "run_protected":
        "This grading run cannot be deleted: its grades were shown, exported, finalized "
        "or recorded.",
    "run_deleted": "This grading run was deleted.",
})


def delete_confirmation(run_key: "RunKey", revision: int) -> str:
    """The confirmation a Delete of `run_key` at `revision` carries (FR-ORCH-50).

    It names the run and the revision the teacher saw, so a confirmation given for another run,
    or before the run changed, does not delete it. It proves intent, not identity: the console
    sends it only from the teacher's explicit confirmation."""
    digest = sha256(json.dumps(
        ["delete", run_key.cohort_id, run_key.run_id, int(revision)]).encode("utf-8"))
    return f"delete-run:{digest.hexdigest()[:32]}"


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
    resume_hold: str | None = None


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
