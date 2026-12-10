"""Grader trail on the Student review (FR-UI-16, owner report 2026-12-09): a grading point
behind on confidence names every grader's own result and confidence — including a Jev
suggestion that never passed its gate — and says which results counted, instead of the run's
stage log.

Fixture: the ENG7 Jev-final seed (`tests/support/clarity_world.py`), plus the scoring work,
pre-screen and verdict rows for one cell, written the way M-JUDGE and M-PRESCREEN write
them. The shape is the owner's live case: Jev suggested one band just below its threshold,
one AI judge gave the same band at high confidence, and the aggregate stayed provisional.

Markers. `integration`.
"""

from __future__ import annotations

import pytest

from aeh.console import build_console
from aeh.console.screen_reads import student_detail_read
from aeh.store import open_store
from tests.support.clarity_world import STUDENT_A, seed_jev_final

pytestmark = pytest.mark.integration

TWO_PROVISIONAL = {"C_Q1_aspect1": "decision_accepted", "C_Q1_aspect2": "decision_accepted",
                   "C_Q2": "llm_single", "C_Q3": "llm_single"}


def test_the_trail_names_each_grader_and_what_counted(tmp_path) -> None:
    store = open_store(tmp_path / "data")
    try:
        seed = seed_jev_final(store, kinds=TWO_PROVISIONAL)
        console = build_console(store=store)
        submission = seed.submissions[STUDENT_A]
        handle = store.cohort(seed.cohort_id)
        work_id = "work-c-q2-seat-1"
        with handle.transaction() as tx:
            tx.execute(
                "INSERT INTO work_unit (work_id, run_id, submission_id, criterion_id, stage, "
                "status, judge_id, origin) VALUES (:w, :r, :s, 'C_Q2', 'score', 'done', "
                "'judge-1', 'base')",
                w=work_id, r=seed.run_id, s=submission)
            tx.execute(
                "INSERT INTO decision_prescreen (work_id, run_id, submission_id, "
                "criterion_id, engine_build, outcome, gate_confidence, band_confidence, "
                "argmax_band, threshold) VALUES (:w, :r, :s, 'C_Q2', 'jev@recorded', "
                "'below_gate', 0.76, 0.76, 'Limited', 0.80)",
                w=work_id, r=seed.run_id, s=submission)
            tx.execute(
                "INSERT INTO verdict (verdict_id, work_id, judge_id, band, self_confidence, "
                "scoring_engine) VALUES (:v, :w, 'judge-1', 'Limited', 0.96, 'llm')",
                v=work_id, w=work_id)
            # The aggregate the screen reads: one counted vote, provisional at 75%.
            tx.execute(
                "UPDATE criterion_score SET band = 'Limited', state = 'provisional_unreviewed', "
                "routing = 'provisional', state_reason = NULL, judge_count = 1, "
                "confidence = 0.75, caps_fired = '[]' "
                "WHERE run_id = :r AND submission_id = :s AND criterion_id = 'C_Q2'",
                r=seed.run_id, s=submission)

        detail = student_detail_read(None, console, {
            "run_id": seed.run_id, "submission_id": submission})
        line = next(c for c in detail["criteria"] if c["criterion_id"] == "C_Q2")
    finally:
        store.close()

    assert line["confidence"] == pytest.approx(0.75), line
    jev = next(g for g in line["graders"] if g["source"] == "jev")
    ai = next(g for g in line["graders"] if g["source"] == "ai")
    assert jev["score_level"] == "Limited" and jev["counted"] is False, jev
    assert jev["confidence"] == pytest.approx(0.76), jev
    assert "threshold" in jev["note"], jev
    assert ai["score_level"] == "Limited" and ai["counted"] is True, ai
    assert ai["confidence"] == pytest.approx(0.96), ai
    # The card's figure is the aggregate's, and stays separate from either grader's.
    assert line["confidence"] not in (jev["confidence"], ai["confidence"])


def test_a_judge_without_a_stored_confidence_says_so(tmp_path) -> None:
    store = open_store(tmp_path / "data")
    try:
        seed = seed_jev_final(store, kinds=TWO_PROVISIONAL)
        console = build_console(store=store)
        submission = seed.submissions[STUDENT_A]
        handle = store.cohort(seed.cohort_id)
        with handle.transaction() as tx:
            tx.execute(
                "INSERT INTO work_unit (work_id, run_id, submission_id, criterion_id, stage, "
                "status, judge_id, origin) VALUES ('w-c-q2', :r, :s, 'C_Q2', 'score', 'done', "
                "'judge-9', 'base')", r=seed.run_id, s=submission)
            tx.execute(
                "INSERT INTO verdict (verdict_id, work_id, judge_id, band, scoring_engine) "
                "VALUES ('w-c-q2', 'w-c-q2', 'judge-9', 'Limited', 'llm')")

        detail = student_detail_read(None, console, {
            "run_id": seed.run_id, "submission_id": submission})
        line = next(c for c in detail["criteria"] if c["criterion_id"] == "C_Q2")
    finally:
        store.close()

    ai = next(g for g in line["graders"] if g["source"] == "ai")
    assert ai["confidence"] is None, ai
    assert ai["counted"] is True, ai
