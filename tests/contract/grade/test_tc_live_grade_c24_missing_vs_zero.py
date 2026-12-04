"""`TC-LIVE-GRADE-C-24` — `CT-GRADE-24`: a results revision separates blank zeros from
missing inputs.

Test plan §4.8.1.4 (provider clause suite, results arithmetic), issue #972. Traces to
`FR-GRADE-24`; consumer `M-PIPE`; rung 2, P0.

The clause: a results revision separates blank zeros from missing inputs and exposes no
school-facing total or grade for missing required inputs. The failure the case exists to
catch is in the plan's own words: **the export emits a subtotal or an empty sum as the
grade**. Four arms, run independently:

- **required input missing** — the paper is `incomplete`; `total` and `grade` are `None`,
  the ledger's figure appears only as a labelled `subtotal`.
- **the same inputs with a confirmed zero** — the paper is `complete`; the zero is an actual
  input, so a numerical total (and a resolved grade, including a legitimate zero) may stand.
- **empty sum** — a paper with no score rows at all has no total or grade; the empty sum is
  only a labelled subtotal, never a `0`/grade.
- **the shared export projection** — the CSV/workbook/PDF projection (`export_projections`)
  over the stored grades never promotes the subtotal to `total`/`grade`.

**Not written ahead.** The issue body says `Written ahead of implementation: yes`, but the
implementing story #991 landed on `main` as 25d67d2a (`#1023`): `results_revision`,
`prepare_results`, `school_facing` and the export projection are shipped. The cases are
therefore green and run unmarked in the fast tier — a `writtenahead` marker here would key a
`WRITTEN_AHEAD_BLOCKERS` entry that already resolves, which the harness gate fails by design.

Isolation: rung 2 — real store, real Tier P package, real grading service; the
`criterion_score` rows are the disclosed `M-AGG`/`M-DET` stand-ins in
`_results_revision_drive.py`.
"""

from __future__ import annotations

import pytest

from aeh.grade import RESULT_COMPLETE, RESULT_INCOMPLETE
from aeh.grade.exports import export_projections
from tests.contract.grade._drive import current_grades
from tests.contract.grade._results_revision_drive import (
    open_grade_store,
    results,
    seed_results_world,
    student,
    write_confirmed_blank,
    write_scored,
)

pytestmark = [pytest.mark.contract]

_CRITERIA = (
    {"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"},
    {"criterion_id": "C2", "kind": "open", "scoring_model": "atomic"},
)

#: A boundary table so a resolved grade exists to be wrongly promoted: 3 is A, 0 is B.
#: Without it every `grade` is `None` and the distinction under test is invisible.
_BOUNDARIES = (("A", 3.0), ("B", 0.0))


def test_tc_live_grade_c24_a_missing_required_input_has_no_total_or_grade(tmp_data_dir):
    """Arm 1 (`CT-GRADE-24`, rung 2) — C2 has no score row, so the paper is `incomplete`:
    `total`/`grade` are `None` even though the arrived input is worth 3, and the 3 appears
    only as a labelled partial `subtotal`. Red if the subtotal is emitted as the total or
    resolved to the A grade."""
    store = open_grade_store(tmp_data_dir)
    try:
        world = seed_results_world(
            store, submissions=("S-MISS",), criteria=_CRITERIA, boundaries=_BOUNDARIES
        )
        write_scored(world.cohort, [("S-MISS", "C1", "B1", 3.0, "auto")])
        # C2 is missing on purpose: no criterion_score row at all.

        result = student(results(world), "S-MISS")

        assert result.status == RESULT_INCOMPLETE, (
            f"S-MISS reads {result.status!r}; a missing required input leaves the paper "
            "incomplete (CT-GRADE-24, FR-GRADE-24)"
        )
        assert result.total is None, (
            f"S-MISS's school-facing total is {result.total!r}; a missing required input "
            "yields no total — the arrived 3 is a partial subtotal, not the total "
            "(FR-GRADE-24)"
        )
        assert result.grade is None, (
            f"S-MISS's grade is {result.grade!r}; the subtotal must not resolve to a "
            "school-facing grade (FR-GRADE-24)"
        )
        assert result.subtotal == 3.0, (
            f"S-MISS's partial subtotal is {result.subtotal!r}, expected 3.0 — the arrived "
            "inputs' sum is available only as a labelled subtotal"
        )
        assert result.reason == "missing_input"
        assert result.missing == ("C2",)
        assert result.coverage.criteria_missing == 1
        assert "not the total" in result.note, (
            f"S-MISS's note does not label the subtotal as partial: {result.note!r}"
        )
    finally:
        store.close()


def test_tc_live_grade_c24_a_confirmed_zero_is_a_complete_input_and_may_award_zero(
    tmp_data_dir,
):
    """Arm 2 (`CT-GRADE-24`, rung 2) — the same expected inputs, with C2 a confirmed blank
    instead of missing: the paper is `complete`, the total is a real number, and an
    all-blank paper legitimately resolves the numerical zero to a grade. Red if a confirmed
    zero is reported as missing."""
    store = open_grade_store(tmp_data_dir)
    try:
        world = seed_results_world(
            store,
            submissions=("S-ZERO", "S-ALL-BLANK"),
            criteria=_CRITERIA,
            boundaries=_BOUNDARIES,
        )
        write_scored(world.cohort, [("S-ZERO", "C1", "B1", 3.0, "auto")])
        write_confirmed_blank(world.cohort, world.run_id, "S-ZERO", "C2")
        write_confirmed_blank(world.cohort, world.run_id, "S-ALL-BLANK", "C1")
        write_confirmed_blank(world.cohort, world.run_id, "S-ALL-BLANK", "C2")

        revision = results(world)

        zero = student(revision, "S-ZERO")
        assert zero.status == RESULT_COMPLETE, (
            f"S-ZERO reads {zero.status!r}; a confirmed zero is a complete input, not a "
            "missing one (FR-GRADE-24)"
        )
        assert zero.total == 3.0, (
            f"S-ZERO's total is {zero.total!r}, expected 3.0 (3 + the confirmed zero)"
        )
        assert zero.grade == "A"
        assert zero.subtotal is None
        assert zero.missing == ()
        assert zero.no_answer == ("C2",)
        assert zero.coverage.criteria_missing == 0

        all_blank = student(revision, "S-ALL-BLANK")
        assert all_blank.status == RESULT_COMPLETE
        assert all_blank.total == 0.0, (
            f"an all-confirmed-blank paper totals {all_blank.total!r}; a confirmed zero "
            "is an actual input, so the numerical zero may be awarded (FR-GRADE-24)"
        )
        assert all_blank.grade == "B", (
            f"the numerical zero resolved to {all_blank.grade!r}, expected B — the "
            "boundary table applies to a confirmed zero unchanged (FR-GRADE-24)"
        )
        assert all_blank.subtotal is None
        assert set(all_blank.no_answer) == {"C1", "C2"}
    finally:
        store.close()


def test_tc_live_grade_c24_an_empty_sum_is_never_the_school_facing_total(tmp_data_dir):
    """Arm 3 (`CT-GRADE-24`, rung 2) — a paper with no score rows: the empty sum is not a
    `0` total and not a resolved grade; the paper is `incomplete` with no school-facing
    figure. Red if the empty sum is emitted as the grade."""
    store = open_grade_store(tmp_data_dir)
    try:
        world = seed_results_world(
            store, submissions=("S-EMPTY",), criteria=_CRITERIA, boundaries=_BOUNDARIES
        )
        # No criterion_score rows at all: the empty-sum shape.

        result = student(results(world), "S-EMPTY")

        assert result.status == RESULT_INCOMPLETE
        assert result.total is None, (
            f"S-EMPTY's total is {result.total!r}; an empty sum must not become a 0 "
            "school-facing total (CT-GRADE-24)"
        )
        assert result.grade is None, (
            f"S-EMPTY's grade is {result.grade!r}; an empty sum must not resolve to the "
            "B grade (CT-GRADE-24)"
        )
        assert result.subtotal == 0.0, (
            "the empty partial sum may be shown only as a labelled subtotal, not a grade"
        )
        assert "not the total" in result.note
        assert result.reason == "missing_input"
        assert set(result.missing) == {"C1", "C2"}
        assert result.coverage.criteria_missing == 2
    finally:
        store.close()


def test_tc_live_grade_c24_the_export_projection_never_promotes_a_subtotal_to_a_grade(
    tmp_data_dir,
):
    """Arm 4 (`CT-GRADE-24`, rung 2) — the one projection every export reads
    (`export_projections`) over the stored grades: an incomplete paper's `total`/`grade`
    stay `None` and its figure stays a labelled `subtotal`; a confirmed zero is complete.
    Red if any export surface emits the subtotal or the empty sum as the grade."""
    store = open_grade_store(tmp_data_dir)
    try:
        world = seed_results_world(
            store,
            submissions=("S-MISS", "S-ZERO", "S-EMPTY"),
            criteria=_CRITERIA,
            boundaries=_BOUNDARIES,
        )
        write_scored(world.cohort, [("S-MISS", "C1", "B1", 3.0, "auto")])
        write_scored(world.cohort, [("S-ZERO", "C1", "B1", 3.0, "auto")])
        write_confirmed_blank(world.cohort, world.run_id, "S-ZERO", "C2")
        # S-EMPTY has no rows.

        world.service.compute_all(world.run_id)
        rows = current_grades(world.cohort, world.run_id)
        projections = export_projections(store, world.run_id, rows)

        missing = projections["S-MISS"]
        assert missing["status"] == RESULT_INCOMPLETE
        assert missing["total"] is None
        assert missing["grade"] is None
        assert missing["subtotal"] == 3.0, (
            "the export projection promoted S-MISS's subtotal; the arrived 3 is not the "
            "school-facing total (FR-GRADE-24)"
        )
        assert missing["reason"] == "missing_input"

        zero = projections["S-ZERO"]
        assert zero["status"] == RESULT_COMPLETE
        assert zero["total"] == 3.0
        assert zero["grade"] == "A"
        assert zero["subtotal"] is None

        empty = projections["S-EMPTY"]
        assert empty["status"] == RESULT_INCOMPLETE
        assert empty["total"] is None, (
            "the export projection emitted the empty sum as S-EMPTY's total "
            "(FR-GRADE-24)"
        )
        assert empty["grade"] is None
        assert empty["subtotal"] == 0.0
    finally:
        store.close()
