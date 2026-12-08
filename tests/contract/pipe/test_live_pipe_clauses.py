"""`TS-176` (#974): the supervised-pipeline provider clause suite, `TC-LIVE-PIPE-C-17..C-20`.

Source: `docs/design/test-plan.md` §4.8.1.3/§4.8.1.4 (design v1.5 §4.8.6). Each case is a
provider-owned clause assertion at rung 3 (the composed production modules over a real store,
with the recorded model boundary); the named consumer is `M-CONSOLE`.

| Case | Clause | Assertion (breaks if the clause is broken) |
|---|---|---|
| TC-LIVE-PIPE-C-17 | CT-PIPE-17 | A Resume persisted through the console's pinned-run control is driven by an independent headless supervisor from the durable intent alone, and the driver rebuilds the run's frozen snapshot rather than the serving process's ambient configuration. |
| TC-LIVE-PIPE-C-18 | CT-PIPE-18 | With scoring drained and finishing blocked, the projection reads `finishing`/`scoring_drained` with no results revision; only after the barrier opens does it become `results_ready` with a durable readable revision. |
| TC-LIVE-PIPE-C-19 | CT-PIPE-19 | On a mixed paper (one confirmed-blank open answer plus answered controls) the blank is a typed zero, its nonresponse units complete, and no extract/score unit, verdict or blind-draw seat exists for the blank scope, while the answered controls are judged ordinarily. |
| TC-LIVE-PIPE-C-20 | CT-PIPE-20 | A citation-required cell whose required evidence is empty does not auto-finalize even when the accepted decision and the confirming judge agree; the correctly cited control still does, and a confident no-credit (`absent`) band settles because it claims no evidence to cite. |

**Written-ahead state.** The issue says "Written ahead of implementation: yes", but the
surfaces differ per clause:

- `CT-PIPE-17` landed with #995 (the supervisor and the shared `run_command`/`run_status`
  door), so `C-17` is green and unmarked. The issue's blanket flag is stale for this case.
- `CT-PIPE-18`'s checkpoint projection and durable results revision are shipped in
  `aeh.orch`/`aeh.pipeline` today, so `C-18` is green and unmarked as well. The stale flag
  is noted in the PR.
- `CT-PIPE-19` is #996 (open; PR #1029 unmerged), so `C-19` is red by design and carries
  `writtenahead`, blocked on `aeh.det:NonresponseWorker` — the worker #996 adds to execute
  the run's nonresponse units.
- `CT-PIPE-20` is #998 (open; PR #1025 unmerged), so `C-20` is red by design and carries
  `writtenahead`, blocked on `aeh.pipeline.hooks:_cites_a_span` — the accepted-verdict
  citation check #998 adds to the aggregate hook.

**Isolation.** Rung 3 for every case. The model boundary is the recorded provider
(`tests/support/pipe_world.py`'s `StrictReplayProvider` over F-DEV-PIPE's committed
recordings, and `tests/support/jev_final_pipe.py`'s capture-mode world, which records its
replies locally and opens no connection). The store is real; the clock and launcher are
injected; barriers are events, never sleeps. No live provider is contacted.

**Disclosed scaffolding.** `C-19`'s blank is seeded directly into `answer_fact` (deleting
the real ingest's Q1 fact first, which the schema permits: deletion stays open) because the
F-DEV-PIPE corpus is a written paper, not the B-form blank fixture; the fact carries the
pinned `blank_rule_version()` so the run's manifest can qualify it. `C-20`'s empty-evidence
arm is produced by clearing one cell's staged extraction spans, which is exactly the
"evidence_present is not True" state #998 holds back. `C-17` simulates a lost wake by
replacing `supervisor_for` with a factory returning `None`, so the console persists the
intent and the independent supervisor below is the only driver.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest

import aeh.pipeline as pipe
from aeh.conf import CohortRef, resolve_run_config
from aeh.ingest import INGEST_STATEMENTS
from aeh.ingest.answer_facts import blank_rule_version, source_digest
from aeh.orch import Orchestrator, RunKey
from aeh.pipeline import (
    DriveSpec,
    RunSupervisor,
    frozen_drive_spec,
    inline_launcher,
    run_command,
    run_status,
    thread_launcher,
)
from aeh.pipeline.driver import run_to_completion
from tests.support.conf_builders import edge_cfg
from tests.support.impl import require
from tests.support.jev_final_pipe import (
    AbsentBandWorld, CreditBandWorld, EmptyEvidenceWorld, NO_CREDIT_CELL, cells, drive)
from tests.support.pipe_world import corpus_refs, recordings_dir, replay_world

CELL = ("S1", "C1")
BLANK_INDEX = 1
CONTROL_INDEX = 2
OPEN_CRITERIA = ("C1", "C2")
_WAIT_S = 60


# --- shared fixtures ----------------------------------------------------------------------------


def _world(root: Path, monkeypatch: Any) -> Any:
    """A replayed F-DEV-PIPE world with its run built and units enumerated."""
    # The run resolves edge-local explicitly; a process profile exported by the box must not
    # turn a command or drive into `backend_profile_changed` (a setup error, not an oracle).
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    monkeypatch.setenv("HARNESS_PIPE_MAX_PASSES", "300")
    world = replay_world(root / "data", monkeypatch=monkeypatch)
    world.build_run()
    return world


def _key(world: Any) -> tuple[str, str]:
    return world.cohort_id, world.run_id


def _start_queued(world: Any) -> Any:
    """Persist a Start through the shared door, with the wake suppressed (no browser)."""
    status = run_status(world.store, _key(world))
    receipt = run_command(world.store, _key(world), "start",
                          expected_revision=status.revision, wake=False)
    assert receipt.accepted, receipt
    return receipt


def _build_without_enumeration(world: Any) -> None:
    """Create the run and stage its extraction spans, but do not enumerate: a manifest pins
    on the first command, and a run whose units already exist pins as `legacy` (no blank
    policy), which would make the nonresponse path unreachable."""
    world.orchestrator = Orchestrator(world.store, provider=world.provider)
    resolved = resolve_run_config(
        edge_cfg(panel=world.panel_refs, **world._run_cfg_overrides()),
        CohortRef(cohort_id=world.cohort_id, consent_class="synthetic"),
    )
    world.resolved = resolved
    world.run_id = world.orchestrator.create_run(
        world.cohort_id, world.version, resolved, run_id=world.run_id)
    world._stage_spans()


def _seed_confirmed_blank(world: Any, submission_id: str) -> str:
    """Record one confirmed-blank fact for Q1 on the paper's head document, under the rule
    version the run will pin, and make the paper admitted. Deletion of the real ingest's
    fact is permitted by the schema (NFR-INGEST-09 leaves deletion open)."""
    head = world.handle.query(
        "SELECT (SELECT d.document_id FROM document d "
        "WHERE d.submission_id = s.submission_id "
        "ORDER BY d.created_at DESC, d.document_id DESC LIMIT 1) AS head_document_id "
        "FROM submission s WHERE s.submission_id = :s", s=submission_id,
    )[0]["head_document_id"]
    document = world.handle.query(INGEST_STATEMENTS["select_document"],
                                  document_id=head)[0]
    fact_id = f"fact-{submission_id}-Q1"
    with world.handle.transaction() as tx:
        tx.execute(
            "UPDATE submission SET ingest_status = 'ok', quarantined = 0, "
            "v3_identity = 'pass' WHERE submission_id = :s", s=submission_id)
        tx.execute(
            "DELETE FROM answer_fact WHERE submission_id = :s AND document_id = :d "
            "AND package_version_id = :v AND question_id = 'Q1'",
            s=submission_id, d=head, v=world.version)
        tx.execute(
            "INSERT INTO answer_fact (fact_id, document_id, submission_id, "
            "package_version_id, question_id, subpart, position, state, reason, "
            "source_digest, region_ids, areas, form_document_id, evidence_rule_version, "
            "thresholds, recorded_at) VALUES (:f, :d, :s, :v, 'Q1', NULL, 0, "
            "'confirmed_blank', NULL, :digest, '[]', '[]', NULL, :rule, '{}', "
            "'2026-01-01T00:00:00Z')",
            f=fact_id, d=head, s=submission_id, v=world.version,
            digest=source_digest(document), rule=blank_rule_version())
    return fact_id


def _supervisor(root: Path, world: Any, *, launcher: Any, drive: Any = None,
                spec: DriveSpec | None = None) -> RunSupervisor:
    if spec is None:
        spec = DriveSpec(run_config=world.resolved, provider=world.provider,
                         drive_keywords=corpus_refs(), drive=drive)
    supervisor = RunSupervisor(root / "data", launcher=launcher)
    supervisor.register(RunKey(*_key(world)), spec)
    return supervisor


# --- TC-LIVE-PIPE-C-17 --------------------------------------------------------------------------


@pytest.mark.integration
def test_tc_live_pipe_c_17_console_resume_is_driven_by_the_shared_headless_supervisor(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-17`: the console and the headless boundary address the same pinned run, and a
    lost wake does not stop an independent driver from picking the run up on its frozen
    snapshot. Red if there is no wake path (the run stays queued) or if the serving process's
    ambient configuration is used instead of the run's frozen one."""
    world = _world(tmp_path, monkeypatch)
    key = _key(world)

    # Start headless, then Pause: the durable state the console resumes.
    _start_queued(world)
    status = run_status(world.store, key)
    assert run_command(world.store, key, "pause", expected_revision=status.revision,
                       wake=False).accepted
    assert run_status(world.store, key).state == "paused"

    # The console's Resume persists the intent. A wake failing to open the worker store
    # after that commit must not turn the accepted command into a refusal.
    class LostWake:
        def wake(self, run_key: Any) -> None:
            assert run_key == key
            raise OSError("worker storage temporarily unavailable")

    monkeypatch.setattr(pipe, "supervisor_for", lambda *a, **k: LostWake())
    from aeh.console.app import ConsoleApp

    app = ConsoleApp(store=world.store)
    app.run_config = {"HARNESS_PROFILE": "dev-ci"}  # ambient, not the run's frozen edge-local
    revision = run_status(world.store, key).revision
    rows, _detail, ok, failed, _reason = app._run_command_effect("resume run", {
        "cohort_id": world.cohort_id, "run_id": world.run_id,
        "command_id": "jobs-resume-test", "expected_revision": revision,
    })
    assert rows and ok and not failed
    assert run_status(world.store, key).state == "queued", (
        "the console's Resume did not persist the intent the headless boundary reads")

    # An independent headless driver rebuilds the frozen snapshot from the run row. The
    # ambient profile is dev-ci; the run froze edge-local, and that is what the driver uses.
    # `frozen_drive_spec` refuses when the *process* profile differs from the run's, so pin
    # the environment empty: the ambient contrast is the explicit config below, and a box
    # that exports a different HARNESS_PROFILE must not turn this into a setup error.
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    monkeypatch.setenv("HARNESS_FIXTURE_DIR", str(recordings_dir()))
    frozen = frozen_drive_spec(world.store, key, {"HARNESS_PROFILE": "dev-ci"})
    assert frozen.run_config.backend_profile == world.resolved.backend_profile == "edge-local", (
        "the driver picked the ambient backend profile instead of the run's frozen one")
    assert tuple(ref.build_id for ref in frozen.run_config.panel) == tuple(
        ref.build_id for ref in world.resolved.panel), (
        "the driver picked the ambient panel instead of the run's frozen one")

    supervisor = _supervisor(
        tmp_path, world, launcher=inline_launcher,
        spec=DriveSpec(run_config=frozen.run_config, provider=world.provider,
                       drive_keywords=corpus_refs()))
    report = supervisor.reconcile_once()
    assert world.run_id in report.launched, report
    final = run_status(world.store, key)
    assert final.state == "results_ready", (final.state, final.reason_text)
    assert final.result_revision, "a ready run carries no readable results revision"


@pytest.mark.integration
def test_tc_live_pipe_c_17_resume_finishes_a_score_with_exhausted_evidence(tmp_path, monkeypatch):
    """Resume the same run; the impossible judge call stays unmade and the paper is incomplete."""
    world = _world(tmp_path, monkeypatch)
    key = _key(world)
    _start_queued(world)
    extract = world.handle.query(
        "SELECT submission_id, criterion_id FROM work_unit WHERE run_id=:r AND stage='extract' "
        "ORDER BY work_id LIMIT 1", r=world.run_id)[0]
    cell = {"r": world.run_id, "s": extract["submission_id"], "c": extract["criterion_id"]}
    with world.handle.transaction() as tx:
        tx.execute("UPDATE work_unit SET status='quarantined', attempts=3 "
                   "WHERE run_id=:r AND submission_id=:s AND criterion_id=:c AND stage='extract'",
                   **cell)
    # Model the persisted blocked state without changing the run or its frozen configuration.
    assert Orchestrator(world.store).block_queued(key, "results_not_committed").state == "blocked"
    revision = run_status(world.store, key).revision
    assert run_command(world.store, key, "resume", expected_revision=revision, wake=False).accepted
    supervisor = _supervisor(tmp_path, world, launcher=inline_launcher)
    assert world.run_id in supervisor.reconcile_once().launched
    status = run_status(world.store, key)
    assert status.state == "results_ready", (status.state, status.reason)
    scores = world.handle.query(
        "SELECT status, attempts, last_error FROM work_unit "
        "WHERE run_id=:r AND submission_id=:s AND criterion_id=:c AND stage='score'", **cell)
    assert scores and all(row['status'] == 'quarantined' and row['attempts'] == 0
                          and row['last_error'] == 'extract_dependency_quarantined' for row in scores)
    grade = world.handle.query(
        "SELECT state, criteria_missing FROM submission_grade "
        "WHERE run_id=:r AND submission_id=:s AND is_current=1", r=cell["r"], s=cell["s"])[0]
    assert grade['state'] == 'incomplete' and grade['criteria_missing'] > 0


# --- TC-LIVE-PIPE-C-18 --------------------------------------------------------------------------


@pytest.mark.integration
def test_tc_live_pipe_c_18_drained_scoring_is_not_ready_until_the_release_barrier(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-18`: the projection distinguishes scoring, finishing and a durable readable
    results revision. Red if the ledger's drain (no open unit) is reported as ready, i.e. if
    `results_ready` appears before finishing has actually prepared the results."""
    world = _world(tmp_path, monkeypatch)
    key = _key(world)
    _start_queued(world)

    entered, release = threading.Event(), threading.Event()

    def drive(store: Any, run_id: str, *, provider: Any, run_config: Any,
              finishing_step: Any, **kwargs: Any) -> Any:
        def blocked_step(step: str) -> Any:
            entered.set()
            assert release.wait(_WAIT_S), "the release barrier was never opened"
            return finishing_step(step)

        return run_to_completion(store, run_id, provider=provider, run_config=run_config,
                                 finishing_step=blocked_step, **kwargs)

    supervisor = _supervisor(tmp_path, world, launcher=thread_launcher, drive=drive)
    report = supervisor.reconcile_once()
    assert world.run_id in report.launched, report
    worker = supervisor.worker(RunKey(*key))
    try:
        assert entered.wait(_WAIT_S), "finishing was never entered"
        # Scoring has drained (the checkpoint says so) but results are NOT ready.
        blocked = run_status(world.store, key)
        assert blocked.state == "finishing", (blocked.state, blocked.reason_text)
        assert blocked.phase == "finishing", blocked.phase
        assert blocked.checkpoint == "scoring_drained", blocked.checkpoint
        assert blocked.result_revision is None, (
            "a results revision was readable before finishing prepared it")
        assert {"pause", "stop", "cancel"} <= set(blocked.available_actions), (
            blocked.available_actions)
    finally:
        release.set()
        worker.join(_WAIT_S)

    ready = run_status(world.store, key)
    assert ready.state == "results_ready", (ready.state, ready.reason_text)
    assert ready.result_revision, "a ready run carries no readable results revision"
    assert run_status(world.store, key).result_revision == ready.result_revision, (
        "the results revision is not durable/readable on a second projection")


@pytest.mark.integration
@pytest.mark.parametrize("fail_revision", [False, True])
def test_tc_live_pipe_c_18_parked_results_use_the_readiness_gate(
    tmp_path: Path, monkeypatch: Any, fail_revision: bool,
) -> None:
    """The pinned held outcomes, not grades or a work-unit count, make a result readable."""
    from aeh.grade import GradingService, open_grade

    world = replay_world(tmp_path / "data", monkeypatch=monkeypatch)
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    with world.handle.transaction() as tx:
        tx.execute("UPDATE submission SET v3_identity = 'unmatched'")
    _build_without_enumeration(world)
    _start_queued(world)
    manifest = world.orchestrator.run_manifest(world.run_id)
    assert manifest and manifest.expected and not manifest.admitted

    def unexpected_drive(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("a verified all-parked run reached the grading driver")

    if fail_revision:
        def unavailable(*args: Any, **kwargs: Any) -> Any:
            raise OSError("results store unavailable")

        monkeypatch.setattr(GradingService, "results_revision", unavailable)
    supervisor = _supervisor(tmp_path, world, launcher=inline_launcher, drive=unexpected_drive)
    assert world.run_id in supervisor.reconcile_once().launched
    status = run_status(world.store, _key(world))
    if fail_revision:
        assert (status.state, status.reason) == ("blocked", "results_not_committed")
        assert status.result_revision is None
    else:
        assert status.state == "results_ready" and status.result_revision
        outcomes = open_grade(world.store).results_revision(world.run_id, manifest).students
        assert {paper.submission_id for paper in outcomes} == set(manifest.expected)
        assert all(paper.status == "not_marked" and paper.reason and paper.total is None
                   and paper.grade is None for paper in outcomes)
    for table in ("work_unit", "criterion_score", "submission_grade"):
        assert not world.handle.query(f"SELECT 1 FROM {table} WHERE run_id = :r", r=world.run_id)

    from aeh.console.app import ConsoleApp
    from aeh.console.screen_reads import monitor_read, results_screen_read
    from aeh.console.spa_reads import job_read, jobs_read

    app = ConsoleApp(store=world.store)
    listing = jobs_read(None, app, {})["jobs"]
    row = next(job for job in listing if job["job_id"] == world.run_id)
    detail = job_read(None, app, {"job_id": world.run_id})
    assert detail["statistics"]["items_graded"] == 0
    if fail_revision:
        assert row["state"] == "blocked" and "award_warning" not in row
    else:
        assert row["state"] == "succeeded" and row["error"]["detail"] is None
        assert "no papers received a grade" in row["award_warning"]
        assert detail["award_warning"] == row["award_warning"]
        query = {"run_id": world.run_id}
        assert monitor_read(None, app, query)["award_warning"] == row["award_warning"]
        assert results_screen_read(None, app, query)["award_warning"] == row["award_warning"]


def test_tc_live_pipe_c_18_empty_start_is_refused_before_queuing(tmp_path: Path) -> None:
    from aeh.store import open_store
    from tests.support.orch_run import ORCH_COHORT_ID, seed_run

    store = open_store(tmp_path / "data")
    try:
        _, run_id, _ = seed_run(
            store, submissions=(),
            criteria=[{"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"}],
        )
        key = (ORCH_COHORT_ID, run_id)
        revision = run_status(store, key).revision
        receipt = run_command(store, key, "start", expected_revision=revision, wake=False)
        assert not receipt.accepted and receipt.reason == "no_expected_papers"
        assert run_status(store, key).state == "not_started"
    finally:
        store.close()


# --- TC-LIVE-PIPE-C-19 --------------------------------------------------------------------------


@pytest.mark.integration
def test_tc_live_pipe_c_19_a_confirmed_blank_is_a_zero_with_no_judged_observation(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-19`: a confirmed blank is a scored zero and never a judged observation. Red if
    the zero goes through ordinary judgment (an extract/score unit, verdict, blind-draw seat,
    or a band score for the blank scope), or if the zero never reaches the run so it cannot
    become ready."""
    require("aeh.det", "NonresponseWorker", issue="#996")

    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = replay_world(tmp_path / "data", monkeypatch=monkeypatch)
    _build_without_enumeration(world)
    key = _key(world)
    blank_sid = world.sid_of(BLANK_INDEX)
    control_sid = world.sid_of(CONTROL_INDEX)
    fact_id = _seed_confirmed_blank(world, blank_sid)

    # The first command pins the manifest; only a run pinned before enumeration carries the
    # blank policy and the confirmed fact.
    _start_queued(world)
    manifest = world.orchestrator.run_manifest(world.run_id)
    assert manifest is not None and manifest.blank_policy.startswith("blank-evidence/"), (
        None if manifest is None else (manifest.kind, manifest.blank_policy))
    blank_member = next(m for m in manifest.members if m.submission_id == blank_sid)
    assert (("Q1", fact_id) in blank_member.blank_facts), blank_member.blank_facts

    supervisor = _supervisor(tmp_path, world, launcher=inline_launcher)
    supervisor.reconcile_once()

    final = run_status(world.store, key)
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

    # No blank-scoped inference: no extraction or judging unit, no verdict, no blind-draw seat.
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
        "SELECT 1 FROM blind_draw_seat WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid), (
        "the blank was entered into the blind draw")

    # The answered control is judged ordinarily; the zero did not swallow the control's work.
    control = world.handle.query(
        "SELECT criterion_id, score_kind, judge_count FROM criterion_score "
        "WHERE run_id = :r AND submission_id = :s AND criterion_id IN ('C1', 'C2') "
        "ORDER BY criterion_id", r=world.run_id, s=control_sid)
    assert [row["criterion_id"] for row in control] == list(OPEN_CRITERIA), control
    for row in control:
        assert row["score_kind"] == "band", dict(row)
        assert int(row["judge_count"]) >= 1, dict(row)


# --- TC-LIVE-PIPE-C-20 --------------------------------------------------------------------------


def _jev_world(root: Path, world_class: type) -> Any:
    for sub in ("packages", "cohorts", "blobs"):
        (root / "data" / sub).mkdir(parents=True, exist_ok=True)
    (root / "recordings").mkdir(parents=True, exist_ok=True)
    return world_class(root / "data", root / "recordings", engine=True, panel_size=1,
                       knob=True, agreeing=True)


def _drive_jev(world: Any) -> None:
    result, _observed = drive(world)
    assert result.status == "complete", result.pause_reason


@pytest.mark.integration
def test_tc_live_pipe_c_20_unverified_required_evidence_does_not_auto_finalize(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-20`: a citation-required cell without verified evidence does not auto-finalize
    even when the accepted decision and the confirming judge agree. Red if Jev confirmation
    short-circuits the integrity route and the cell is stored `final`/`auto`. The cell is
    placed at a credit-awarding band (`CreditBandWorld`), because the clause is about a
    verdict that CLAIMS the answer is there."""
    require("aeh.pipeline.hooks", "_cites_a_span", issue="#998")
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)

    # Control: verified, correctly cited evidence keeps the ordinary final/auto path.
    control = _jev_world(tmp_path / "control", CreditBandWorld)
    try:
        _drive_jev(control)
        band, points, state, routing, judge_count, _confidence, reason = (
            cells(control)[NO_CREDIT_CELL]["score"])
        assert (state, routing) == ("final", "auto"), (state, routing, reason)
    finally:
        control.store.close()

    # Empty required evidence: the decision is accepted and the judge confirms, but the
    # citation-required cell must stay unresolved with a named outcome.
    empty = _jev_world(tmp_path / "empty", EmptyEvidenceWorld)
    try:
        _drive_jev(empty)
        seen = cells(empty)[NO_CREDIT_CELL]
        assert seen["prescreen"] is not None and seen["prescreen"][0] == "accepted", (
            "the precondition failed: the decision was not accepted")
        band, points, state, routing, judge_count, _confidence, reason = seen["score"]
        assert (state, routing) != ("final", "auto"), (
            "a citation-required cell with empty required evidence auto-finalized "
            f"(state={state!r}, routing={routing!r})")
        assert state == "provisional_unreviewed", state
        assert routing == "provisional", routing
        assert reason in ("evidence_not_found", "quote_not_verified"), reason
    finally:
        empty.store.close()


@pytest.mark.integration
def test_tc_live_pipe_c_20_a_no_credit_band_settles_without_evidence(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-20` (owner observation, 2026-12-08): FR-PIPE-28's hold-back is for a cell
    that CLAIMS the answer is there. A confident `absent` verdict has no quotation to
    give, and holding it provisional contradicts both agreeing graders — the live ENG7
    run's Q1 aspect2 (Jev 0.90, confirming judge 0.90) was held by exactly this rule."""
    require("aeh.pipeline.hooks", "_claims_answer_evidence", issue="#998")
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)

    world = _jev_world(tmp_path / "absent", AbsentBandWorld)
    try:
        _drive_jev(world)
        seen = cells(world)[NO_CREDIT_CELL]
        assert seen["prescreen"] is not None and seen["prescreen"][0] == "accepted", (
            "the precondition failed: the decision was not accepted")
        band, points, state, routing, judge_count, _confidence, reason = seen["score"]
        assert band == "absent" and float(points) == 0.0, (band, points)
        assert (state, routing) == ("final", "auto"), (
            "a confident no-credit verdict was held provisional for a quotation it cannot "
            f"have (state={state!r}, routing={routing!r}, reason={reason!r})")
        assert int(judge_count) == 1, judge_count
    finally:
        world.store.close()
