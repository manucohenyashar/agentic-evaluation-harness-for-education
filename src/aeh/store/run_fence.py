"""The door a module's run-output write passes through (CT-ORCH-37).

M-ORCH owns the run's lifecycle, so it decides whether such a write may land; M-DET, M-INTEG
and M-GRADE do not import M-ORCH. M-ORCH registers its check here, and every writer calls
`guard_run_write` as the first statement of the transaction it writes in.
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
