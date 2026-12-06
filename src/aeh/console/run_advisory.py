"""Read-only run advice. The number of awards never determines lifecycle readiness."""

from __future__ import annotations

from typing import Any

from .queries import _SELECT_RUN_GRADED_STUDENTS

_READY_STATES = frozenset({"complete", "results_ready"})
_NO_AWARDS = (
    "Grading finished, but no papers received a grade. "
    "Double-check the results and any parked papers."
)


def grade_award_count(store: Any, cohort_id: str, run_id: str) -> int | None:
    """Count complete numeric totals without releasing results or masking an unavailable read."""
    try:
        rows = list(store.cohort(cohort_id).query(_SELECT_RUN_GRADED_STUDENTS, run_id=run_id))
        return int(rows[0]["n"]) if rows else None
    except Exception:  # noqa: BLE001 — no ledger answer is not a known zero
        return None


def no_grade_award_notice(store: Any, cohort_id: str, run_id: str, status: str) -> str | None:
    """Warn only for a known zero after completion, never while a run is active or blocked."""
    if status in _READY_STATES and grade_award_count(store, cohort_id, run_id) == 0:
        return _NO_AWARDS
    return None
