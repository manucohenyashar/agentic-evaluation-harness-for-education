"""The doors a run's output passes through: its writes (CT-ORCH-37) and its release (CT-ORCH-38).

M-ORCH owns the run's lifecycle, so it decides whether such a write may land and whether results
may leave; M-DET, M-INTEG and M-GRADE do not import M-ORCH. M-ORCH registers its checks here.
Every writer calls `guard_run_write` as the first statement of the transaction it writes in, and
every reader that sends a run's grades out calls `release_run_output` before sending them.
"""

from __future__ import annotations

from typing import Any, Callable

_RUN_GUARD: Callable[..., None] | None = None


def register_run_guard(guard: Callable[..., None]) -> None:
    """Install M-ORCH's check. Called once, when `aeh.orch` is imported."""
    global _RUN_GUARD
    _RUN_GUARD = guard


def guard_run_write(
    tx: Any, run_id: str | None = None, *, work_id: str | None = None,
    after_results: bool = False, teacher_action: bool = False,
) -> None:
    """Refuse a run-output write its caller no longer has the authority to make.

    Name the run, or a unit of it (`work_id`), or both. A unit write needs that unit's own live
    attempt. `after_results` admits a write that legitimately follows delivered results (a
    recomputation, a lapsed review window). `teacher_action` admits a teacher's own decision,
    which no driver makes, unless the run was cancelled or failed. A run no command ever managed
    is unaffected.
    """
    if _RUN_GUARD is not None:
        _RUN_GUARD(tx, run_id, work_id=work_id, after_results=after_results,
                   teacher_action=teacher_action)


# --- the door a run's results pass through on their way out (CT-ORCH-38) -------------------------

_RELEASE_GUARD: Callable[..., None] | None = None


class RunReleaseRefusedError(LookupError):
    """A run's results may not leave: the run was deleted, or no longer exists (FR-ORCH-51).
    Nothing was recorded and nothing may be sent. `reason` is a content-free code."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"run results refused: {reason}")
        self.reason = reason


def register_release_guard(guard: Callable[..., None]) -> None:
    """Install M-ORCH's release arbitration. Called once, when `aeh.orch` is imported."""
    global _RELEASE_GUARD
    _RELEASE_GUARD = guard


def release_run_output(
    cohort: Any, run_id: str, *, artifact: str, revision: str, kind: str = "release",
) -> None:
    """Record that one artifact and revision of a run's results is about to leave, BEFORE any of
    it is sent; refuse (`RunReleaseRefusedError`) when the run was deleted.

    Call it only when the response actually carries a grade: a read that holds back every
    candidate (a blind holdback) or finds none releases nothing. `kind` is `release` (the
    first exposure in a results read), `export`, `finalization` or `promotion`. The record
    serializes with Delete in the cohort's write transaction, so whichever commits first wins:
    a release protects the run from deletion even if the reader then disconnects, and a
    deletion makes this refuse. A run no command manages is unaffected: its results are
    already protected as history of unknown delivery. A storage failure propagates: release
    fails closed."""
    if _RELEASE_GUARD is not None:
        _RELEASE_GUARD(cohort, run_id, artifact=artifact, revision=revision, kind=kind)
