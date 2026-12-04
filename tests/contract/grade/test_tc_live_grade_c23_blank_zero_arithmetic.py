"""`TC-LIVE-GRADE-C-23` — `CT-GRADE-23`: a confirmed blank is a complete actual zero.

Test plan §4.8.1.4 (provider clause suite, results arithmetic), issue #972. Traces to
`FR-GRADE-23`/`FR-GRADE-25`; consumer `M-PIPE`; rung 1–2, P0.

The clause: `prepare_results` counts a confirmed blank as complete actual zero and applies
the pinned policy unchanged. The red conditions the case exists to catch are named in the
plan: **zero counts as incomplete** (a blank child made the paper missing), and **zero
bypasses policy** (a gate the blank cannot reach still let the grade stand).

Three named arms, run independently:

- **B children `0,3`** — one confirmed-blank child and one scored child yield a complete
  total of `3`; the blank child is present as `No answer — 0`, not absent.
- **all blank** — a wholly confirmed-blank checklist is complete with total `0`, not an
  incomplete paper with no figure.
- **gate of `1` on the blank child** — the pinned policy withholds the grade
  (`withheld_by_policy`/`gate_not_met`), not `incomplete`/`missing_input`; an answered
  sibling under the same policy is complete, so the gate is what decided.

**Not written ahead.** The issue body says `Written ahead of implementation: yes`, but the
implementing story #991 landed on `main` as 25d67d2a (`#1023`): `GradingService
.results_revision` and the pure `prepare_results` it composes are shipped. The cases are
therefore green and run unmarked in the fast tier — a `writtenahead` marker here would key a
`WRITTEN_AHEAD_BLOCKERS` entry that already resolves, which the harness gate fails by design.

Isolation: rung 2 — real store, real Tier P package, real grading service; the
`criterion_score` rows are the disclosed `M-AGG`/`M-DET` stand-ins in
`_results_revision_drive.py`.
"""

from __future__ import annotations

import pytest

from aeh.grade import (
    CRITERION_NO_ANSWER,
    CRITERION_SCORED,
    NO_ANSWER_TEXT,
    RESULT_COMPLETE,
    RESULT_WITHHELD_BY_POLICY,
)
from aeh.pkg import GateRule, GradePolicy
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


def test_tc_live_grade_c23_a_blank_child_beside_a_scored_child_yields_complete_three(
    tmp_data_dir,
):
    """Arm 1 (`CT-GRADE-23`, rung 2) — B children `0,3`: the confirmed-blank child is a
    complete zero input beside the scored child, so the paper is complete at `3`. Red if
    the zero counts as incomplete or is dropped from coverage."""
    store = open_grade_store(tmp_data_dir)
    try:
        world = seed_results_world(store, submissions=("S-B",), criteria=_CRITERIA)
        write_scored(world.cohort, [("S-B", "C2", "B1", 3.0, "auto")])
        write_confirmed_blank(world.cohort, world.run_id, "S-B", "C1")

        result = student(results(world), "S-B")

        assert result.status == RESULT_COMPLETE, (
            f"S-B's status is {result.status!r}; a confirmed blank is complete coverage, "
            "so the paper must be complete (CT-GRADE-23, FR-GRADE-23)"
        )
        assert result.total == 3.0, (
            f"S-B's total is {result.total!r}, expected 3.0 — the blank child contributes "
            "its actual zero and the scored child its 3 (CT-GRADE-23)"
        )
        assert result.subtotal is None, (
            "a complete paper has no partial subtotal; `subtotal` is set only for an "
            "incomplete paper (CT-GRADE-24's distinction)"
        )
        assert result.missing == (), (
            f"S-B's missing inputs are {result.missing!r}; a confirmed blank is not "
            "missing (FR-GRADE-23/25)"
        )
        assert result.no_answer == ("C1",), (
            f"S-B's no-answer criteria are {result.no_answer!r}, expected ('C1',) — the "
            "blank must stay visible as a scored zero, not vanish from the record"
        )
        assert result.coverage.criteria_missing == 0, (
            "a confirmed blank counted as a missing criterion — zero must be complete "
            "coverage (CT-GRADE-23)"
        )
        assert result.coverage.criteria_auto == 2, (
            f"the confirmed blank did not count in coverage: {result.coverage!r}. The "
            "blank's routing is `auto` like any scored input (FR-GRADE-23)"
        )

        criteria = {c.criterion_id: c for c in result.criteria}
        assert criteria["C1"].status == CRITERION_NO_ANSWER
        assert criteria["C1"].points == 0.0
        assert criteria["C1"].text == NO_ANSWER_TEXT
        assert criteria["C2"].status == CRITERION_SCORED
        assert criteria["C2"].points == 3.0
    finally:
        store.close()


def test_tc_live_grade_c23_an_all_blank_checklist_is_complete_zero_not_incomplete(
    tmp_data_dir,
):
    """Arm 2 (`CT-GRADE-23`, rung 2) — all blank: every child is a confirmed blank, so the
    checklist totals actual `0` and is complete. Red if zero counts as incomplete."""
    store = open_grade_store(tmp_data_dir)
    try:
        world = seed_results_world(store, submissions=("S-ALL-BLANK",), criteria=_CRITERIA)
        write_confirmed_blank(world.cohort, world.run_id, "S-ALL-BLANK", "C1")
        write_confirmed_blank(world.cohort, world.run_id, "S-ALL-BLANK", "C2")

        result = student(results(world), "S-ALL-BLANK")

        assert result.status == RESULT_COMPLETE, (
            f"an all-confirmed-blank paper reads {result.status!r}; a zero earned by "
            "confirmed blanks is a scored result, not an incomplete one (FR-GRADE-23)"
        )
        assert result.total == 0.0, (
            f"an all-confirmed-blank paper totals {result.total!r}, expected 0.0 — the "
            "zero is actual, not an absent figure (FR-GRADE-25)"
        )
        assert result.total is not None
        assert result.subtotal is None
        assert result.missing == ()
        assert set(result.no_answer) == {"C1", "C2"}, (
            f"the all-blank record names {result.no_answer!r}; both children are scored "
            "zeros (FR-GRADE-25)"
        )
        assert result.coverage.criteria_missing == 0
        assert result.coverage.criteria_auto == 2
        for criterion in result.criteria:
            assert criterion.status == CRITERION_NO_ANSWER
            assert criterion.points == 0.0
            assert criterion.text == NO_ANSWER_TEXT
    finally:
        store.close()


def test_tc_live_grade_c23_a_gate_of_one_on_a_blank_refuses_by_policy_not_missingness(
    tmp_data_dir,
):
    """Arm 3 (`CT-GRADE-23`, rung 2) — a gate of `1` on the confirmed-blank child: the
    pinned policy withholds the grade (`withheld_by_policy`/`gate_not_met`), never
    `incomplete`/`missing_input`. Red if zero bypasses policy or is reported as missing.

    The answered control under the same pinned policy is complete, so the refusal is the
    gate deciding and not blankness itself.
    """
    policy = GradePolicy(gate=GateRule(criterion_id="C1", minimum=1))
    store = open_grade_store(tmp_data_dir)
    try:
        world = seed_results_world(
            store,
            submissions=("S-BLANK", "S-GATE-MET"),
            criteria=_CRITERIA,
            policy=policy,
        )
        write_confirmed_blank(world.cohort, world.run_id, "S-BLANK", "C1")
        write_confirmed_blank(world.cohort, world.run_id, "S-BLANK", "C2")
        write_scored(world.cohort, [("S-GATE-MET", "C1", "B1", 3.0, "auto")])
        write_confirmed_blank(world.cohort, world.run_id, "S-GATE-MET", "C2")

        revision = results(world)

        blank = student(revision, "S-BLANK")
        assert blank.status == RESULT_WITHHELD_BY_POLICY, (
            f"the all-blank paper under a gate of 1 reads {blank.status!r}; the blank "
            "does not satisfy the gate, so the pinned policy must withhold the grade "
            "(CT-GRADE-23, FR-GRADE-23)"
        )
        assert blank.reason == "gate_not_met", (
            f"the refusal reason is {blank.reason!r}; it must be the policy's gate, not "
            "`missing_input` — the blank is complete coverage (CT-GRADE-23)"
        )
        assert blank.total is None and blank.grade is None, (
            "a policy-withheld grade exposes no school-facing total or grade "
            "(CT-GRADE-24)"
        )
        assert blank.subtotal is None, (
            "no input is missing, so there is no partial subtotal to show"
        )
        assert blank.missing == () and blank.coverage.criteria_missing == 0, (
            "the gate refusal was reported as missingness; a confirmed blank is not a "
            "missing input (CT-GRADE-23)"
        )
        assert set(blank.no_answer) == {"C1", "C2"}

        met = student(revision, "S-GATE-MET")
        assert met.status == RESULT_COMPLETE, (
            f"the answered control reads {met.status!r}; under the same policy the gate "
            "is satisfied, so the refusal above is the gate's decision, not blankness"
        )
        assert met.total == 3.0
    finally:
        store.close()
