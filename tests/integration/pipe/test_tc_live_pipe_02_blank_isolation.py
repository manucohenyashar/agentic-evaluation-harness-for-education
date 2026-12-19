"""`TS-182` (issue #980) — `TC-LIVE-PIPE-02`: a confirmed blank is scored as a typed zero with
no judged or feedback traffic, and the run's nonresponse work commits atomically.

Test plan §4.8.1.3 (`FR-PIPE-24`, `FR-PIPE-25`, `FR-PIPE-27`), rung 3: the composed production
modules over a real store, the recorded provider as the only model boundary, and the real AI-call
journal recording every outbound attempt. Fixture recipe B's physical-blank distinction is
staged as the pinned `confirmed_blank` fact the intake would have recorded; the F-DEV-PIPE
corpus is a written paper, so the fact is the fixture, not an inference from empty OCR.

**Fixture limitation, disclosed.** The F-DEV-PIPE corpus's two open criteria (`C1`, `C2`) both
bind question `Q1`, so one confirmed-blank fact makes a paper's open work *wholly* blank; the
"mixed" arm is therefore a mixed **cohort** (one blank paper plus an answered control), not a
paper with one blank and one answered open criterion. Recipe B's per-question blank form is not
part of this corpus, and inventing a second question would change the recorded request keys.
The blank-vs-answered, all-blank and all-parked distinctions the oracle names are all exercised.

| Arm | Oracle |
|---|---|
| mixed blank + answered control | the blank leaf is `confirmed_blank`, points 0, band NULL, final/auto, judge_count 0; no extract/score unit, verdict, review item, blind-draw seat or label for it; no extraction/judge/feedback call for its paper; the control is judged and written normally; coverage and MCQ counts keep the blank |
| all-blank paper | no grading or feedback model call at all for that paper; its open leaves still complete as typed zeros |
| atomic commit | a failure after `mark_done` rolls the typed zero back with it: neither the score nor the completion survives |
| all-parked cohort | named `incomplete` grades from the frozen expected manifest, with no invented units or scores |
| empty cohort | a start over no expected papers is refused, not queued into a run nothing can grade |

**Written-ahead state.** The issue's "written ahead: yes" is stale: #996 supplies
`aeh.det.NonresponseWorker` and the run-scoped admission on `main`, so every arm runs unmarked,
including the all-parked run that reaches `results_ready` and the empty-cohort Start refusal.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from aeh.det.schema import DET_STATEMENTS
from aeh.pipeline import run_command, run_status
from aeh.prov import journal_installed
from aeh.store import Statement
from tests.support.live_amendment_runs import (
    build_run_without_enumeration,
    fresh_supervisor,
    replay_unbuilt_world,
    run_key,
    seed_confirmed_blank,
    start_without_wake,
    status_on_disk,
)
from tests.support.orch_run import seed_run

pytestmark = pytest.mark.integration

OPEN_CRITERIA = ("C1", "C2")
GRADING_KINDS = ("answer_extraction", "ai_judge", "jev_decision", "feedback_writing")


def _blank_world(tmp_path: Path, monkeypatch: Any) -> Any:
    """A run created and span-staged but NOT enumerated, so its first command pins a frozen
    manifest (with the blank policy) rather than a `legacy` one."""
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = replay_unbuilt_world(tmp_path, monkeypatch)
    build_run_without_enumeration(world)
    return world


def _blank_run(tmp_path: Path, monkeypatch: Any, *,
               blank_questions: tuple[str, ...] = ("Q1",)) -> Any:
    world = _blank_world(tmp_path, monkeypatch)
    blank_sid = world.sid_of(1)
    for question in blank_questions:
        seed_confirmed_blank(world, blank_sid, question)
    start_without_wake(world)
    manifest = world.orchestrator.run_manifest(world.run_id)
    assert manifest is not None and manifest.blank_policy.startswith("blank-evidence/"), (
        None if manifest is None else (manifest.kind, manifest.blank_policy))
    member = next(m for m in manifest.members if m.submission_id == blank_sid)
    assert member.admitted and member.blank_facts, member
    return world, blank_sid


def _drive(world: Any, tmp_path: Path, records: list[Any] | None = None) -> Any:
    supervisor = fresh_supervisor(tmp_path / "data")
    if records is None:
        supervisor.reconcile_once()
    else:
        with journal_installed(records.append):
            supervisor.reconcile_once()
    return status_on_disk(tmp_path / "data", run_key(world))


def _grading_calls(records: list[Any], submission_id: str) -> list[Any]:
    return [record for record in records
            if record.submission_id == submission_id and record.kind in GRADING_KINDS]


# --- TC-LIVE-PIPE-02 ----------------------------------------------------------------------------


def test_tc_live_pipe_02_a_confirmed_blank_is_a_zero_with_no_judged_traffic(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """On a mixed paper the confirmed-blank leaves are typed zeros and never judged: no
    extract/score unit, verdict, review item, blind-draw seat, label, or extraction/judge/
    feedback model call exists for them, while the answered control is judged and written
    normally and coverage/MCQ counts keep the blank. Red if the zero goes through ordinary
    judgment, if a blank is sampled or reviewed as a judged observation, or if the blank
    swallows the control's work.
    """
    world, blank_sid = _blank_run(tmp_path, monkeypatch)
    control_sid = world.sid_of(2)

    records: list[Any] = []
    final = _drive(world, tmp_path, records)
    assert final.state == "results_ready", (final.state, final.reason_text)
    assert final.result_revision

    # The blank is a typed zero, not a band.
    zeros = world.handle.query(
        "SELECT criterion_id, band, points, state, routing, judge_count, score_kind "
        "FROM criterion_score WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2') ORDER BY criterion_id",
        r=world.run_id, s=blank_sid)
    assert [row["criterion_id"] for row in zeros] == list(OPEN_CRITERIA), zeros
    for row in zeros:
        assert row["score_kind"] == "confirmed_blank", dict(row)
        assert row["band"] is None, dict(row)
        assert float(row["points"]) == 0.0, dict(row)
        assert (row["state"], row["routing"]) == ("final", "auto"), dict(row)
        assert int(row["judge_count"]) == 0, dict(row)

    # No blank-scoped inference: no extract/score unit, verdict, review item, blind-draw seat,
    # or review label.
    blank_units = world.handle.query(
        "SELECT stage, status FROM work_unit WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid)
    assert {row["stage"] for row in blank_units} == {"nonresponse"}, blank_units
    assert all(row["status"] == "done" for row in blank_units), blank_units
    assert not world.handle.query(
        "SELECT 1 FROM verdict v JOIN work_unit w ON w.work_id = v.work_id "
        "WHERE w.run_id = :r AND w.submission_id = :s "
        "AND w.criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid), (
        "a verdict exists for the blank scope: the zero went through ordinary judgment")
    assert not world.handle.query(
        "SELECT 1 FROM review_queue WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid), (
        "the blank was entered into the review queue as a judged observation")
    assert not world.handle.query(
        "SELECT 1 FROM blind_draw_seat WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid), (
        "the blank was entered into the blind draw")
    student_ref = world.handle.query(
        "SELECT student_ref FROM submission WHERE submission_id = :s", s=blank_sid
    )[0]["student_ref"]
    assert not world.store.durable().query(
        "SELECT 1 FROM label WHERE run_id = :r AND student_ref = :ref "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, ref=student_ref), (
        "a review label exists for the blank scope")

    # No grading or feedback dispatch for the blank paper. Intake reads happen before the run
    # and are outside this journal's window; every grading kind is named here.
    assert _grading_calls(records, blank_sid) == [], (
        "the blank paper made a grading or feedback model call: "
        f"{[(r.kind, r.criterion_id) for r in _grading_calls(records, blank_sid)]}")

    # The comparable answered control is judged and written normally.
    control = world.handle.query(
        "SELECT criterion_id, score_kind, judge_count FROM criterion_score "
        "WHERE run_id = :r AND submission_id = :s AND criterion_id IN ('C1', 'C2') "
        "ORDER BY criterion_id", r=world.run_id, s=control_sid)
    assert [row["criterion_id"] for row in control] == list(OPEN_CRITERIA), control
    for row in control:
        assert row["score_kind"] == "band", dict(row)
        assert int(row["judge_count"]) >= 1, dict(row)
    assert _grading_calls(records, control_sid), (
        "the answered control made no grading call: the journal window is wrong")

    # Coverage and the deterministic MCQ count keep the blank: the typed zero is a scored
    # leaf, and the paper's answer-sheet criterion is still marked.
    coverage = world.handle.query(
        "SELECT COUNT(*) AS n FROM criterion_score WHERE run_id = :r AND submission_id = :s",
        r=world.run_id, s=blank_sid)[0]["n"]
    assert int(coverage) == 3, coverage  # C1, C2 (blank) + C3 (deterministic MCQ)
    mcq = world.handle.query(
        "SELECT score_kind, band FROM criterion_score WHERE run_id = :r "
        "AND submission_id = :s AND criterion_id = 'C3'", r=world.run_id, s=blank_sid)
    assert len(mcq) == 1 and mcq[0]["score_kind"] == "band", mcq


def test_tc_live_pipe_02_an_all_blank_paper_makes_no_grading_or_feedback_call(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """An all-blank paper completes with real nonresponse units and no model call: the blank
    leaves are typed zeros and the deterministic answer sheet is marked locally, so synthesis
    and grading invent nothing. Red if an all-blank paper dispatches any grading or feedback
    call.
    """
    world, blank_sid = _blank_run(tmp_path, monkeypatch, blank_questions=("Q1",))

    records: list[Any] = []
    final = _drive(world, tmp_path, records)
    assert final.state == "results_ready", (final.state, final.reason_text)
    assert _grading_calls(records, blank_sid) == [], (
        "an all-blank paper dispatched a grading or feedback call: "
        f"{[(r.kind, r.criterion_id) for r in _grading_calls(records, blank_sid)]}")
    scores = world.handle.query(
        "SELECT criterion_id, score_kind, points FROM criterion_score "
        "WHERE run_id = :r AND submission_id = :s ORDER BY criterion_id",
        r=world.run_id, s=blank_sid)
    assert [row["criterion_id"] for row in scores] == ["C1", "C2", "C3"], scores
    assert all(row["score_kind"] == "confirmed_blank" for row in scores[:2]), scores
    assert all(float(row["points"]) == 0.0 for row in scores[:2]), scores


def test_tc_live_pipe_02_score_and_unit_completion_commit_together(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """A failure after the unit's completion but before its score rolls the completion back:
    the typed zero and the `done` transition are one commit. Red if a crash between them leaves
    a completed unit with no score (or a score on a unit that never completed).
    """
    world, blank_sid = _blank_run(tmp_path, monkeypatch)

    # Force the nonresponse worker's score write, which follows `mark_done` inside its
    # transaction, to fail. The transaction must roll the completion back with it. Only the
    # worker's copy of the statement table is broken: the deterministic MCQ evaluator writes
    # through the same statement, and failing it would pause the run before any nonresponse
    # unit exists, which tests nothing about this commit.
    import aeh.det.worker as nonresponse_worker

    monkeypatch.setattr(nonresponse_worker, "DET_STATEMENTS", {
        **DET_STATEMENTS,
        "upsert_det_criterion_score": Statement(
            "INSERT INTO table_that_does_not_exist (x) VALUES (1)")})

    _drive(world, tmp_path)

    units = world.handle.query(
        "SELECT stage, status FROM work_unit WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid)
    assert {row["stage"] for row in units} == {"nonresponse"}, units
    assert all(row["status"] != "done" for row in units), (
        "a unit completed although its score rolled back")
    assert not world.handle.query(
        "SELECT 1 FROM criterion_score WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid), (
        "a score survived although its unit's completion rolled back")


def test_tc_live_pipe_02_all_parked_papers_yield_a_named_incomplete(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """A cohort whose papers are all held for identity triage gets no invented work or score:
    the frozen expected manifest drives named `incomplete` grades. Red if a parked paper earns
    units, a score, or a fabricated grade, or if a run with no runnable units never reaches a
    terminal result. Owned by #996 ("Distinguish all-parked from no expected papers")."""
    world = replay_unbuilt_world(tmp_path, monkeypatch)
    with world.handle.transaction() as tx:
        tx.execute("UPDATE submission SET v3_identity = 'unmatched'")
    world.build_run()
    start_without_wake(world)

    supervisor = fresh_supervisor(tmp_path / "data")
    report = supervisor.reconcile_once()
    assert world.run_id in report.launched, report
    final = status_on_disk(tmp_path / "data", run_key(world))
    assert final.state == "results_ready", (final.state, final.reason_text)

    assert not world.handle.query(
        "SELECT 1 FROM work_unit WHERE run_id = :r", r=world.run_id), (
        "a parked cohort was given work units")
    assert not world.handle.query(
        "SELECT 1 FROM criterion_score WHERE run_id = :r", r=world.run_id), (
        "a parked cohort was given scores")
    # The named outcome is the results revision's (FR-GRADE-24, CT-GRADE-23): every expected
    # paper keeps its place with the run's hold reason as `not_marked`, never a fabricated
    # ledger grade. (This arm first asked for `incomplete` grade rows; #996 shipped the
    # results revision, where a paper held back from the run reads "Not marked", and the
    # ledger stays empty for papers nothing graded.)
    assert not world.handle.query(
        "SELECT 1 FROM submission_grade WHERE run_id = :r", r=world.run_id), (
        "a parked cohort was given grade rows")
    from aeh.grade import open_grade

    revision = open_grade(world.store).results_revision(
        world.run_id, world.orchestrator.run_manifest(world.run_id))
    assert len(revision.students) == len(world.cohort), revision.students
    assert {student.status for student in revision.students} == {"not_marked"}, revision
    assert all(student.reason for student in revision.students), (
        "a parked paper's outcome carries no named reason")
    assert all(student.grade is None and student.total is None
               for student in revision.students), (
        "a parked paper was given a school-facing total or grade")


def test_tc_live_pipe_02_an_empty_cohort_refuses_start(tmp_path: Path) -> None:
    """A run over a cohort with no expected papers is refused at Start, not queued into a run
    that can never grade anything. Red if the command is accepted and the empty run reads as a
    legitimate queued intent. Owned by #996 ("Distinguish all-parked from no expected papers").
    """
    from aeh.store import open_store

    store = open_store(tmp_path / "data")
    try:
        _orch, run_id, _version = seed_run(
            store, submissions=(),
            criteria=[{"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"}])
        key = ("c-2026-7B-orch", run_id)
        before = run_status(store, key)
        receipt = run_command(store, key, "start", expected_revision=before.revision,
                              wake=False)
        assert not receipt.accepted, (
            "an empty cohort (no expected papers) accepted a Start")
        assert receipt.reason, "the refusal names no reason"
        assert run_status(store, key).state == "not_started", (
            "a refused empty-cohort Start changed the lifecycle")
    finally:
        store.close()
