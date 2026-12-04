"""`TS-180` (#978) — the grade regressions, `TC-LIVE-GRADE-01`.

Source: `docs/design/test-plan.md` §4.8.1.3 (design v1.5 §4.8.4). This is the functional
case beside TS-174's provider clause suite (`TC-LIVE-GRADE-C-23/24`): the plan's full arm
table over a real store, real Tier P package and the real grading service.

| Arm | Input | Expected |
|---|---|---|
| checklist `0,3` | composite parent `P1` over children `C1` (confirmed blank) and `C2` (3) | complete `3`, each child counted once, parent no row |
| all blank `0,0` | both children confirmed blank | complete `0` |
| `0,missing` | `C1` confirmed blank, `C2` has no row | incomplete; no total/grade, subtotal 0 |
| weight `×2` | answered child `C2` weighted 2 | complete `6` |
| best-one | `best_k_of_n` `k=1` over `0` and `3` | complete `3` |
| gate `≥0` | gate on the blank child at `0` | complete (the zero passes the gate) |
| gate `≥1` | gate on the blank child at `1` | withheld by policy, not missing |

**Written-ahead status.** The issue says "Written ahead of implementation: yes", but #991
landed the surface (`prepare_results`, `GradingService.results_revision`), so every arm runs
green and unmarked. A `writtenahead` marker keyed on a landed symbol fails the harness
registry gate.

**Isolation.** Rung 2: a real Tier C store, a real Tier P package version, the real grading
service. The `criterion_score` rows are the disclosed `M-AGG`/`M-DET` stand-ins the grade
suites already use; the confirmed-blank row is the shape the nonresponse writer writes (the
table's own CHECKs refuse a band on it). No provider is reachable.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Iterable, Sequence

import pytest

from aeh.grade import (
    CRITERION_NO_ANSWER,
    NO_ANSWER_TEXT,
    RESULT_COMPLETE,
    RESULT_INCOMPLETE,
    RESULT_WITHHELD_BY_POLICY,
    open_grade,
)
from aeh.pkg import COMPOSITE_METHOD, GateRule, GradePolicy, PackageCatalog
from aeh.store import open_store
from tests.support.grade_vocabulary import write_criterion_scores
from tests.support.orch_run import ORCH_COHORT_ID, seed_run

pytestmark = pytest.mark.contract

#: The evidence checklist: a composite parent over two scored children. The parent is a
#: grouping record and never a grade input of its own (FR-PKG-25).
_CHECKLIST = (
    {"criterion_id": "P1", "kind": "open", "scoring_model": "atomic",
     "score_method": COMPOSITE_METHOD},
    {"criterion_id": "C1", "kind": "open", "scoring_model": "atomic",
     "component_of": "P1"},
    {"criterion_id": "C2", "kind": "open", "scoring_model": "atomic",
     "component_of": "P1"},
)

_FLAT = (
    {"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"},
    {"criterion_id": "C2", "kind": "open", "scoring_model": "atomic"},
)


def _data_dir(root: Any) -> Any:
    """A fresh store root, in the layout `tmp_data_dir` provides, so one test can open
    several independent worlds (each pins its own package policy)."""
    for name in ("packages", "cohorts", "blobs"):
        (root / name).mkdir(parents=True, exist_ok=True)
    return root


def _world(
    root: Any,
    *,
    submissions: Sequence[str],
    criteria: Sequence[dict[str, Any]],
    policy: GradePolicy | None = None,
    boundaries: Sequence[tuple[str, float]] | None = None,
) -> SimpleNamespace:
    """A real store, package version and run; the pinned policy and boundary table are
    installed through the shipped catalog so the service resolves what the run pinned."""
    store = open_store(_data_dir(root))
    _orchestrator, run_id, version = seed_run(
        store, submissions=submissions, criteria=criteria)
    if policy is not None or boundaries is not None:
        catalog = PackageCatalog(store.package("pkg-orch"), package_id="pkg-orch")
        if policy is not None:
            catalog.set_grade_policy(version, policy)
        if boundaries is not None:
            catalog.set_boundaries(version, boundaries)
    return SimpleNamespace(
        store=store,
        run_id=run_id,
        version=version,
        cohort=store.cohort(ORCH_COHORT_ID),
        service=open_grade(store),
    )


def _write_blank(cohort: Any, run_id: str, submission_id: str, criterion_id: str) -> None:
    """One confirmed blank's typed zero (FR-DET-12): no band, 0 points, final, automatic,
    naming the facts that authorised it. The database's CHECKs refuse the other shapes."""
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT OR REPLACE INTO criterion_score "
            "(run_id, submission_id, criterion_id, band, points, routing, state, "
            "score_kind, source_fact_ids) "
            "VALUES (:r, :s, :c, NULL, 0, 'auto', 'final', 'confirmed_blank', :f)",
            r=run_id, s=submission_id, c=criterion_id,
            f=json.dumps([f"fact-{submission_id}-{criterion_id}"]),
        )


def _write_scored(cohort: Any, rows: Iterable[tuple[str, str, str, float, str]]) -> None:
    write_criterion_scores(cohort, list(rows))


def _result(world: SimpleNamespace, submission_id: str) -> Any:
    revision = world.service.results_revision(world.run_id)
    matches = [student for student in revision.students
               if student.submission_id == submission_id]
    assert len(matches) == 1, (
        f"expected exactly one result for {submission_id!r}, got {len(matches)}")
    return matches[0]


def test_tc_live_grade_01_a_checklist_sums_each_child_once_and_an_all_blank_checklist_is_zero(
    tmp_data_dir,
):
    """`TC-LIVE-GRADE-01` (rung 2, P0) — children `0,3` yield complete `3`; the composite
    parent is not a row of its own and is not counted; all blank `0,0` yields complete `0`.

    Red if the composite parent is treated as a missing input, if a child is counted twice,
    or if an all-confirmed-blank checklist reads incomplete.
    """
    world = _world(tmp_data_dir, submissions=("S-MIX", "S-BLANK"), criteria=_CHECKLIST)
    try:
        _write_scored(world.cohort, [("S-MIX", "C2", "B1", 3.0, "auto")])
        _write_blank(world.cohort, world.run_id, "S-MIX", "C1")
        _write_blank(world.cohort, world.run_id, "S-BLANK", "C1")
        _write_blank(world.cohort, world.run_id, "S-BLANK", "C2")

        mixed = _result(world, "S-MIX")
        assert mixed.status == RESULT_COMPLETE, (
            f"the checklist with a blank child reads {mixed.status!r}; a confirmed blank "
            "is complete coverage (FR-GRADE-23/25)")
        assert mixed.total == 3.0, (
            f"the checklist totals {mixed.total!r}, expected 3.0 — the blank child's "
            "actual zero plus the scored child's 3, each child once (FR-GRADE-25)")
        assert mixed.missing == (), (
            f"the composite parent {mixed.missing!r} was counted as a missing input; the "
            "parent is a grouping record with no row of its own (FR-PKG-25)")
        assert mixed.no_answer == ("C1",)
        assert mixed.coverage.criteria_missing == 0
        assert mixed.coverage.criteria_auto == 2, (
            "both children count in coverage exactly once; the composite parent does not")
        assert mixed.subtotal is None
        criteria = {criterion.criterion_id: criterion for criterion in mixed.criteria}
        assert "P1" not in criteria, (
            "the composite parent appears as a grade input of its own")
        assert criteria["C1"].status == CRITERION_NO_ANSWER
        assert criteria["C1"].text == NO_ANSWER_TEXT
        assert criteria["C2"].points == 3.0

        all_blank = _result(world, "S-BLANK")
        assert all_blank.status == RESULT_COMPLETE, (
            f"an all-confirmed-blank checklist reads {all_blank.status!r}; the zero is "
            "actual, not missing (FR-GRADE-25)")
        assert all_blank.total == 0.0
        assert all_blank.subtotal is None
        assert all_blank.missing == ()
        assert set(all_blank.no_answer) == {"C1", "C2"}
    finally:
        world.store.close()


def test_tc_live_grade_01_a_missing_required_child_leaves_the_checklist_incomplete(
    tmp_data_dir,
):
    """`TC-LIVE-GRADE-01` (rung 2, P0) — children `0,missing`: the paper is incomplete,
    with no school-facing total or grade and only a labelled subtotal of 0.

    Red if the missing child is silently zero-filled, or if the arrived blank child is
    reported as the missing input.
    """
    world = _world(tmp_data_dir, submissions=("S-MISS",), criteria=_CHECKLIST)
    try:
        _write_blank(world.cohort, world.run_id, "S-MISS", "C1")
        # C2 has no score row at all: the missing required child.

        result = _result(world, "S-MISS")
        assert result.status == RESULT_INCOMPLETE, (
            f"a checklist missing a required child reads {result.status!r} "
            "(FR-GRADE-25)")
        assert result.total is None and result.grade is None, (
            "a missing required child yields no school-facing total or grade "
            "(FR-GRADE-24)")
        assert result.subtotal == 0.0, (
            f"the arrived blank child's partial subtotal is {result.subtotal!r}, expected 0")
        assert result.missing == ("C2",), (
            f"the missing input is named {result.missing!r}; the confirmed blank C1 is "
            "not missing")
        assert "not the total" in result.note
    finally:
        world.store.close()


def test_tc_live_grade_01_a_weighted_answered_child_and_a_best_one_selection_apply_the_policy(
    tmp_data_dir,
):
    """`TC-LIVE-GRADE-01` (rung 2, P0) — the answered child weighted ×2 totals `6`, and
    `best_k_of_n k=1` over `0,3` totals `3`. Both keep the blank child complete coverage.

    Red if the confirmed zero bypasses the weights or the selection rule, or if the policy
    arithmetic is applied to the band rather than the actual points.
    """
    weighted = _world(
        tmp_data_dir.parent / "weighted",
        submissions=("S-WEIGHT",),
        criteria=_FLAT,
        policy=GradePolicy(combination="weighted_sum", weights=(("C2", 2.0),)),
    )
    try:
        _write_blank(weighted.cohort, weighted.run_id, "S-WEIGHT", "C1")
        _write_scored(weighted.cohort, [("S-WEIGHT", "C2", "B1", 3.0, "auto")])
        result = _result(weighted, "S-WEIGHT")
        assert result.status == RESULT_COMPLETE
        assert result.total == 6.0, (
            f"the weighted total is {result.total!r}, expected 6.0 (the answered child's "
            "3 × 2; the blank child's actual zero contributes nothing)")
        assert result.no_answer == ("C1",)
    finally:
        weighted.store.close()

    best = _world(
        tmp_data_dir.parent / "best",
        submissions=("S-BEST",),
        criteria=_FLAT,
        policy=GradePolicy(combination="best_k_of_n", k=1),
    )
    try:
        _write_blank(best.cohort, best.run_id, "S-BEST", "C1")
        _write_scored(best.cohort, [("S-BEST", "C2", "B1", 3.0, "auto")])
        result = _result(best, "S-BEST")
        assert result.status == RESULT_COMPLETE
        assert result.total == 3.0, (
            f"the best-one total is {result.total!r}, expected 3.0 — the best single "
            "input, with the blank's zero counted once")
    finally:
        best.store.close()


def test_tc_live_grade_01_a_gate_at_zero_passes_and_a_gate_at_one_withholds_by_policy(
    tmp_data_dir,
):
    """`TC-LIVE-GRADE-01` (rung 2, P0) — a gate of `0` on the confirmed-blank child passes;
    a gate of `1` withholds the grade by policy (`withheld_by_policy`/`gate_not_met`), not
    by missingness.

    Red if the zero is treated as missing to dodge the gate, or if a gate of `0` refuses a
    confirmed blank. The answered control under the gate of `1` is complete, so the refusal
    is the gate's decision.
    """
    zero_gate = _world(
        tmp_data_dir.parent / "gate-zero",
        submissions=("S-GATE0",),
        criteria=_FLAT,
        policy=GradePolicy(gate=GateRule(criterion_id="C1", minimum=0)),
    )
    try:
        _write_blank(zero_gate.cohort, zero_gate.run_id, "S-GATE0", "C1")
        _write_scored(zero_gate.cohort, [("S-GATE0", "C2", "B1", 3.0, "auto")])
        result = _result(zero_gate, "S-GATE0")
        assert result.status == RESULT_COMPLETE, (
            f"a gate of 0 on a confirmed blank reads {result.status!r}; the actual zero "
            "meets the minimum and the grade stands (FR-GRADE-23)")
        assert result.total == 3.0
    finally:
        zero_gate.store.close()

    one_gate = _world(
        tmp_data_dir.parent / "gate-one",
        submissions=("S-GATE1", "S-CONTROL"),
        criteria=_FLAT,
        policy=GradePolicy(gate=GateRule(criterion_id="C1", minimum=1)),
    )
    try:
        _write_blank(one_gate.cohort, one_gate.run_id, "S-GATE1", "C1")
        _write_scored(one_gate.cohort, [("S-GATE1", "C2", "B1", 3.0, "auto")])
        _write_scored(one_gate.cohort, [("S-CONTROL", "C1", "B1", 3.0, "auto")])
        _write_blank(one_gate.cohort, one_gate.run_id, "S-CONTROL", "C2")

        refused = _result(one_gate, "S-GATE1")
        assert refused.status == RESULT_WITHHELD_BY_POLICY, (
            f"a gate of 1 on a confirmed blank reads {refused.status!r}; the policy must "
            "withhold the grade (FR-GRADE-23)")
        assert refused.reason == "gate_not_met", (
            f"the refusal reason is {refused.reason!r}; it is the gate, not missingness")
        assert refused.total is None and refused.grade is None
        assert refused.missing == () and refused.coverage.criteria_missing == 0, (
            "the gate refusal was reported as a missing input; a confirmed blank is "
            "complete coverage")
        assert refused.no_answer == ("C1",)

        control = _result(one_gate, "S-CONTROL")
        assert control.status == RESULT_COMPLETE, (
            f"the answered control reads {control.status!r}; under the same policy the "
            "gate is met, so the refusal above is the gate's decision")
    finally:
        one_gate.store.close()
