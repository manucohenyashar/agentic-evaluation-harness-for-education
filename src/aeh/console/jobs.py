"""The console-initiated work registry (`ADR-47`, FR-CONSOLE-52): console memory, not pipeline state.

A job is one piece of work the console itself started — today a grading run (whose record
mirrors the run row; the run is the pipeline's own state and this only *reads* it), and from
#760 the authoring jobs whose state is this registry alone. The registry holds no pipeline
state and writes no store row (`ADR-47`: jobs are console memory): a console restart drops
the finished-job history, which is the specified behaviour — the work's real state is
wherever the work itself lives (the run row, the draft files), never in this dict.

Every job record carries exactly the field set `CT-CONSOLE-37` pins, so the SPA renders one
shape whatever the job's kind. The key naming follows the module discipline of the read
surface: no payload here names a value `band`, `confidence` or `scoring_engine` (ADV-15).
"""

from __future__ import annotations

import logging
import threading
import traceback
from typing import Any

LOGGER = logging.getLogger("aeh.console")

#: The closed state set `CT-CONSOLE-37` pins. Adding a value is additive (`CT-CONSOLE-38`):
#: the SPA maps an unknown one to its neutral "needs attention" label rather than erroring.
#: `paused` (FR-CONSOLE-97) is a reading job stopped at its cost limit, waiting for Resume.
JOB_STATES: tuple[str, ...] = (
    "queued", "running", "succeeded", "failed", "cancelled", "paused",
    # §4.8.7 (#1007): the lifecycle states a run job now carries truthfully instead of the
    # ledger's mirrored running/complete. Additive (`CT-CONSOLE-38`).
    "interrupted", "blocked", "finishing", "stopped",
    "pausing", "stopping", "cancelling", "unavailable",
)


def job_record(
    *,
    job_id: str,
    kind: str,
    state: str,
    done: int | None = None,
    total: int | None = None,
    current: str | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
    cost_usd: float | None = None,
    error_detail: str | None = None,
    error_next_action: str | None = None,
    stage: str | None = None,
    attempt: int | None = None,
    attempts: int | None = None,
) -> dict[str, Any]:
    """One job record in `CT-CONSOLE-37`'s shape, exactly: the identity fields, the progress
    triple, the two stamps, the cost where it is known (`None` is "not known yet", never a
    fabricated zero — `CT-PROV-03`'s rule for cost figures), and the error pair. A job with
    no error answers `error.detail` of `None`; the SPA renders no error block from it.

    `stage`, `attempt` and `attempts` are the authoring job's step-boundary fields (`#760`,
    mapped from `AuthoringProgress`, `FR-AUTHOR-30`); a run job leaves them `None`, and the
    SPA renders no step line from a `None`."""
    return {
        "job_id": str(job_id),
        "kind": str(kind),
        "state": str(state),
        "progress": {"done": done, "total": total, "current": current},
        "started_at": started_at,
        "finished_at": finished_at,
        "cost_usd": cost_usd,
        "stage": stage,
        "attempt": attempt,
        "attempts": attempts,
        "error": {"detail": error_detail, "next_action": error_next_action},
    }


def job_failure_detail(error: BaseException, fallback: str) -> str:
    """Recognize operational failure categories without copying exception payloads.

    The job's record carries only the category, and its next step sends the operator to the
    server log, so the log gets what the record leaves out: the error's type and where it was
    raised. Never its message, which can hold a student's words or a build id."""
    kinds = [kind.__name__ for kind in type(error).__mro__]
    LOGGER.error("a background job failed: %s\n%s", type(error).__name__,
                 "".join(traceback.format_tb(error.__traceback__)).rstrip())
    details = {
        "ProviderUnavailableError": "The model service could not answer.",
        "BuildChangedError": "The model service answered with a different version than expected.",
        "RunConfigError": "The job’s settings could not be used.",
        "RateLimitedError": "The model service is receiving too many requests.",
        "TransportError": "The model service connection failed.",
    }
    return next((details[kind] for kind in kinds if kind in details), fallback)


class JobsRegistry:
    """The console's in-memory registry of the jobs it started (`ADR-47`).

    Thread-safe: the server answers every request on its own thread, and the thread that
    registers a job is never the one that polls it. Reads answer copies, so a caller holding
    a record cannot mutate the registry's view of the world."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def register(
        self, *, job_id: str, kind: str, total: int | None = None, current: str | None = None,
        started_at: str | None = None, cohort_id: str | None = None,
    ) -> dict[str, Any]:
        """Declare a new job, `queued`. A re-register of a live id is refused — two pieces of
        work answering to one id would let a poller read the wrong one's progress."""
        with self._lock:
            if job_id in self._jobs:
                raise ValueError(f"a job named {job_id!r} is already registered.")
            record = job_record(
                job_id=job_id, kind=kind, state="queued", total=total, current=current,
                started_at=started_at,
            )
            if cohort_id is not None:
                record["cohort_id"] = cohort_id
            self._jobs[job_id] = record
            return dict(record)

    def update(
        self, job_id: str, *, state: str | None = None, done: int | None = None,
        total: int | None = None, current: str | None = None, cost_usd: float | None = None,
        stage: str | None = None, attempt: int | None = None, attempts: int | None = None,
    ) -> dict[str, Any] | None:
        """Move a live job forward. Only the fields the caller names change; an unknown id
        answers `None` (the job is gone — a console restart dropped it — and the caller
        re-registers rather than resurrecting a stale row)."""
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return None
            if state is not None:
                record["state"] = str(state)
            progress = record["progress"]
            if done is not None:
                progress["done"] = int(done)
            if total is not None:
                progress["total"] = int(total)
            if current is not None:
                progress["current"] = str(current)
            if cost_usd is not None:
                record["cost_usd"] = float(cost_usd)
            if stage is not None:
                record["stage"] = str(stage)
            if attempt is not None:
                record["attempt"] = int(attempt)
            if attempts is not None:
                record["attempts"] = int(attempts)
            return dict(record)

    def finish(
        self, job_id: str, *, state: str, finished_at: str | None = None,
        cost_usd: float | None = None, error_detail: str | None = None,
        error_next_action: str | None = None,
    ) -> dict[str, Any] | None:
        """Settle a job into one of the terminal states. A terminal job keeps its record —
        the finished history is what the jobs page shows — until the console process ends."""
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return None
            record["state"] = str(state)
            record["finished_at"] = finished_at
            if cost_usd is not None:
                record["cost_usd"] = float(cost_usd)
            record["error"] = {
                "detail": error_detail, "next_action": error_next_action,
            }
            return dict(record)

    def get(self, job_id: str) -> dict[str, Any] | None:
        """One job's record, or `None` when the registry holds none under that id."""
        with self._lock:
            record = self._jobs.get(job_id)
            return dict(record) if record is not None else None

    def all(self) -> list[dict[str, Any]]:
        """Every registered job's record, oldest first (registration order is the order the
        console started the work in)."""
        with self._lock:
            return [dict(record) for record in self._jobs.values()]


#: The run projection's states mapped onto job states (`ADR-47`). A paused run remains
#: visibly paused; an unknown state falls through to the browser's neutral label.
RUN_STATE_TO_JOB_STATE: dict[str, str] = {
    "pending": "queued",
    "not_started": "queued",
    "queued": "queued",
    "running": "running",
    "finishing": "finishing",
    # The transient intents render by their own name, so Monitor and Jobs agree about what
    # the run is doing (`CT-CONSOLE-38`, FR-UI-60).
    "pausing": "pausing",
    "stopping": "stopping",
    "cancelling": "cancelling",
    "status_unavailable": "unavailable",
    "paused": "paused",
    # §4.8.7 (#1007): the named non-running states render as themselves, never as Running.
    "interrupted": "interrupted",
    "blocked": "blocked",
    "stopped": "stopped",
    "cancelled": "cancelled",
    "complete": "succeeded",
    "results_ready": "succeeded",
    "failed": "failed",
}
