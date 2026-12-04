"""`TC-LIVE-REQ-02` — `M-GRADE → M-DET`: a typed zero is a present zero in grade arithmetic.

Test plan §4.8.1.5 (real `Requires` pairs), issue #981 (TS-183). Traces to
`FR-DET-12`/`FR-GRADE-23`/`FR-GRADE-25`; relied-on clause `CT-DET-16`; rung 2, P0.

Two limbs, both on a real store and the real pinned policy surface:

* **The real typed zero.** A blank MCQ on a paper with a recorded `confirmed_blank` fact is
  scored by the real `DeterministicEvaluator`. Its rubric's both keyed bands are strictly
  positive (`2` and `4`), so an implementation that looked up a band would write `2`. The
  stored row is the typed zero instead (`score_kind='confirmed_blank'`, NULL band, `0`
  points), and `M-GRADE`'s results revision reads it as a complete, present
  `No answer — 0` with total `0`. Red if the grade reads a band, substitutes `2`, or treats
  the zero as missing.
* **No double counting of parents.** A composite (`evidence_sum`) parent with two scored
  aspects: one confirmed blank, one ordinary `3`. The results revision counts the two
  children once each and totals `3`; the composite is never a third grade input. Red if the
  parent is counted again or the blank child is dropped.

**Disclosed scaffolding.** The blank's document region and recorded fact are seeded through
the same disclosed helpers the existing `M-DET` suites use (`seed_selection_answers`,
`seed_confirmed_blank`), and the keyed bands' points are raised to the positive fixture
values through a direct `band` write — the package API writes `incorrect` at `0`. The
evaluator, the store, the package version, the grading service and the policy surface are
real.

Isolation: rung 2 — real Tier C/P SQLite, real package version, real evaluator and grading
service; no provider is reachable.
"""

from __future__ import annotations

import json

import pytest

from aeh.det import DeterministicEvaluator
from aeh.grade import (
    CRITERION_NO_ANSWER,
    CRITERION_SCORED,
    NO_ANSWER_TEXT,
    RESULT_COMPLETE,
    open_grade,
)
from aeh.store import open_store
from tests.support.det_vocabulary import (
    seed_confirmed_blank,
    seed_det_world,
    seed_selection_answers,
)
from tests.support.orch_run import ORCH_COHORT_ID, seed_run

pytestmark = pytest.mark.integration

_COMPOSITE_CRITERIA = (
    {"criterion_id": "C0", "kind": "open", "scoring_model": "holistic",
     "score_method": "evidence_sum"},
    {"criterion_id": "C1", "kind": "open", "scoring_model": "holistic",
     "score_method": "bands", "band_count": 2, "component_of": "C0"},
    {"criterion_id": "C2", "kind": "open", "scoring_model": "holistic",
     "score_method": "bands", "band_count": 2, "component_of": "C0"},
)


def _write_confirmed_blank(cohort, run_id: str, submission_id: str,
                           criterion_id: str) -> None:
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT OR REPLACE INTO criterion_score "
            "(run_id, submission_id, criterion_id, band, points, routing, state, "
            "score_kind, source_fact_ids) "
            "VALUES (:r, :s, :c, NULL, 0, 'auto', 'final', 'confirmed_blank', :f)",
            r=run_id, s=submission_id, c=criterion_id,
            f=json.dumps([f"fact-{submission_id}-{criterion_id}"]),
        )


def _write_scored(cohort, run_id: str, submission_id: str, criterion_id: str,
                  points: float) -> None:
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT OR REPLACE INTO criterion_score "
            "(run_id, submission_id, criterion_id, band, points, routing, state) "
            "VALUES (:r, :s, :c, 'B1', :p, 'auto', 'final')",
            r=run_id, s=submission_id, c=criterion_id, p=points,
        )


def _student(revision, submission_id: str):
    matches = [s for s in revision.students if s.submission_id == submission_id]
    assert len(matches) == 1, (submission_id, [s.submission_id for s in revision.students])
    return matches[0]


def test_tc_live_req_02_typed_zero_is_present_in_grade_arithmetic(tmp_data_dir):
    """`TC-LIVE-REQ-02` (CT-DET-16, rung 2): the real typed zero becomes a present zero, and
    a composite parent is not counted beside its children."""
    store = open_store(tmp_data_dir)
    try:
        # Limb 1: the real typed zero from a positive-minimum rubric.
        run_id, version, cohort_id = seed_det_world(
            store,
            submissions=("S-BLANK",),
            criteria=[{"criterion_id": "M1", "question_id": "Q1",
                       "options": ("A", "B"), "key": ("A",)}],
        )
        seed_selection_answers(
            store, cohort_id,
            [{"submission_id": "S-BLANK", "content_state": "blank"}])
        fact_id = seed_confirmed_blank(store, cohort_id, "S-BLANK", "Q1", version)
        # The positive-minimum rubric: both keyed bands strictly positive. The package
        # API writes `incorrect` at 0, so the fixture raises it here (disclosed).
        with store.package("pkg-det").transaction() as tx:
            tx.execute(
                "UPDATE band SET points = 2.0 WHERE package_version_id = :v "
                "AND criterion_id = 'M1' AND band = 'incorrect'", v=version)
            tx.execute(
                "UPDATE band SET points = 4.0 WHERE package_version_id = :v "
                "AND criterion_id = 'M1' AND band = 'correct'", v=version)
        bands = {row["band"]: float(row["points"]) for row in store.package("pkg-det").query(
            "SELECT band, points FROM band WHERE package_version_id = :v "
            "AND criterion_id = 'M1'", v=version)}
        assert bands == {"incorrect": 2.0, "correct": 4.0}, (
            f"the positive-minimum rubric premise failed: {bands!r}")

        DeterministicEvaluator(store).evaluate_cohort(run_id)
        row = dict(store.cohort(cohort_id).query(
            "SELECT band, points, routing, state, judge_count, score_kind, source_fact_ids "
            "FROM criterion_score WHERE run_id = :r AND submission_id = 'S-BLANK' "
            "AND criterion_id = 'M1'", r=run_id)[0])
        assert row["score_kind"] == "confirmed_blank", row
        assert row["band"] is None, (
            f"the typed zero carries band {row['band']!r}; a positive declared band must "
            "not be substituted (FR-DET-12, CT-DET-16)")
        assert float(row["points"]) == 0.0, (
            f"the typed zero carries {row['points']!r} points; the lowest positive band "
            "(2) must not be substituted")
        assert (row["routing"], row["state"], int(row["judge_count"])) == (
            "auto", "final", 0), row
        assert fact_id in json.loads(row["source_fact_ids"])

        revision = open_grade(store).results_revision(run_id)
        student = _student(revision, "S-BLANK")
        assert student.status == RESULT_COMPLETE, (
            f"the blank paper reads {student.status!r}; a confirmed blank is complete "
            "coverage (FR-GRADE-23)")
        assert student.total == 0.0, student.total
        assert student.missing == () and student.subtotal is None
        assert student.no_answer == ("M1",), student.no_answer
        criterion = student.criteria[0]
        assert criterion.status == CRITERION_NO_ANSWER
        assert criterion.points == 0.0
        assert criterion.text == NO_ANSWER_TEXT

        # Limb 2: a composite parent is a grouping record, not a third input.
        _orchestrator, composite_run, _version = seed_run(
            store, submissions=("S-COMP",), criteria=_COMPOSITE_CRITERIA,
            package_id="pkg-composite")
        _write_confirmed_blank(store.cohort(ORCH_COHORT_ID), composite_run, "S-COMP", "C1")
        _write_scored(store.cohort(ORCH_COHORT_ID), composite_run, "S-COMP", "C2", 3.0)
        composite = open_grade(store).results_revision(composite_run)
        comp_student = _student(composite, "S-COMP")
        assert comp_student.status == RESULT_COMPLETE, comp_student
        assert comp_student.total == 3.0, (
            f"the composite paper totals {comp_student.total!r}; the children are counted "
            "once each (0 + 3), never with the parent again (FR-GRADE-25)")
        assert comp_student.coverage.criteria_total == 2, (
            f"the composite paper counts {comp_student.coverage.criteria_total} criteria; "
            "the composite parent is a grouping record, not a grade input")
        lines = {c.criterion_id: c for c in comp_student.criteria}
        assert set(lines) == {"C1", "C2"}, lines
        assert lines["C1"].status == CRITERION_NO_ANSWER and lines["C1"].points == 0.0
        assert lines["C2"].status == CRITERION_SCORED and lines["C2"].points == 3.0
        assert "C0" not in lines
    finally:
        store.close()
