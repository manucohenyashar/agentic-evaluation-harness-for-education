"""The run's results as the two surfaces read them (#631, FR-CONSOLE-44).

The console's results views and the `aeh results show | export` subcommands answer the
same questions about a run — its per-student grade records and its class rollup. This
module is the one implementation both call, so the two surfaces cannot drift: the
console's JSON reads and the CLI's printed JSON are built from the same records, and
TC-CONSOLE-57 compares them record for record against the stored ledger.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from aeh.store import RunReleaseRefusedError, release_run_output

from .records import GradeError
from .schema import GRADE_STATEMENTS
from .service import GradingService


def release_grades(cohort: Any, run_id: str, *, artifact: str, revision: str,
                   kind: str = "release") -> None:
    """Record, before any of it is sent, that this run's grades are leaving (FR-ORCH-51), and
    refuse with `GradeError`, the error a missing run already raises, when the run was deleted
    meanwhile: whichever of the release and a Delete committed first wins. Called only when
    the response carries a grade."""
    try:
        release_run_output(cohort, run_id, artifact=artifact, revision=revision, kind=kind)
    except RunReleaseRefusedError as refused:
        raise GradeError(f"run {run_id!r} has no results to send ({refused.reason})") from refused


def run_grade_records(store: Any, run_id: str) -> list[dict[str, Any]]:
    """The run's per-student records: the CURRENT revision's grade, total, state and the
    five coverage counters — the columns the vocabulary calls `GRADE_KEYS +
    COVERAGE_KEYS`, and the same mapping the school-facing export reads its coverage
    from. Ordered by submission id.

    The first read that carries a grade records the release before returning it, so a run
    whose grades were shown cannot then be deleted (FR-ORCH-51).

    Raises `GradeError` for a run no cohort ledger of this store holds, or one deleted."""
    cohort, _row = GradingService(store)._find_run(run_id)  # fail-closed on a missing run
    records = [
        dict(row)
        for row in cohort.query(
            GRADE_STATEMENTS["select_run_current_grade_records"], run_id=run_id
        )
    ]
    if records:
        release_grades(cohort, run_id, artifact="results", revision="current")
    # FR-GRADE-24 (#991): a paper with a missing required input has no school-facing total or
    # grade, so neither is served; the stored figure rides only as the labelled `subtotal`.
    for record in records:
        incomplete = int(record.get("criteria_missing") or 0) > 0
        record["subtotal"] = record["total"] if incomplete else None
        if incomplete:
            record["total"] = None
            record["grade"] = None
    return records


def run_grade_boundaries(store: Any, run_id: str) -> dict[str, dict[str, Any]]:
    """The run's per-student boundary risk as M-GRADE stored it (FR-GRADE-05), by submission:
    `boundary_at_risk` (0/1), `score_low` and `score_high` — the current revision's row, read
    and never recomputed (FR-CONSOLE-94). M-GRADE withholds the range (NULL) whenever the
    student is not at risk. Raises `GradeError` for a run no cohort ledger of this store holds."""
    cohort, _row = GradingService(store)._find_run(run_id)
    # FR-GRADE-24 (#991): an incomplete paper has no school-facing grade, so it has no range
    # of grades either — the stored flag is read as "not at risk" for it, never shown.
    return {
        str(row["submission_id"]): (
            {"boundary_at_risk": 0, "score_low": None, "score_high": None}
            if int(row["criteria_missing"] or 0) > 0 else {
                "boundary_at_risk": row["boundary_at_risk"],
                "score_low": row["score_low"],
                "score_high": row["score_high"],
            })
        for row in cohort.query(
            GRADE_STATEMENTS["select_run_current_grade_boundaries"], run_id=run_id
        )
    }


def run_class_view(store: Any, run_id: str) -> dict[str, Any]:
    """The class view: the run's rollup (`ClassRollup` — M-GRADE's version-split
    segments) as JSON-ready plain data. Raises `GradeError` for a missing run."""
    return {"rollup": _rollup_json(_released_rollup(store, run_id))}


def run_results(store: Any, run_id: str) -> dict[str, Any]:
    """Both views at once — what `aeh results show` prints as JSON. Raises `GradeError`
    for a missing run."""
    students = run_grade_records(store, run_id)
    rollup = _released_rollup(store, run_id)
    return {"students": students, "rollup": _rollup_json(rollup)}


def _released_rollup(store: Any, run_id: str) -> Any:
    """The run's rollup, released (FR-ORCH-51) when it summarizes any grade."""
    service = GradingService(store)
    rollup = service.rollup(run_id)
    if any(segment.submission_count for segment in rollup.segments):
        cohort, _row = service._find_run(run_id)
        release_grades(cohort, run_id, artifact="results", revision="current")
    return rollup


def _rollup_json(rollup: Any) -> Any:
    """A `ClassRollup` as JSON-ready plain data (`dataclasses.asdict` recurses into the
    frozen `RollupSegment`s)."""
    return dataclasses.asdict(rollup)
