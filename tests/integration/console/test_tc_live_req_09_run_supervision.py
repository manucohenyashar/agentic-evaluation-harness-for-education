"""`TC-LIVE-REQ-09` (#982, TS-184) — `M-CONSOLE → M-PIPE`, `CT-PIPE-17..20`: the console's run
door and reads address the same pinned run as the headless supervisor, and never present a
false Running or a false ready.

Test plan §4.8.1.5 (the real `Requires` pair). Rung 3: the composed pipeline over a real store,
the recorded model boundary (`F-DEV-PIPE`'s committed recordings), injected clock/launcher, and
the console application's own API door (`ConsoleApp.perform`, the handler
`POST /api/v1/actions/<slug>` dispatches to; `screen_reads.monitor_read`, the handler
`GET /api/v1/monitor` dispatches to). The HTTP transport itself is `TC-LIVE-REQ-11`'s scope.

The issue says "Written ahead of implementation: yes". That is true for parts of this case and
stale for others, so each clause is an independently-run arm:

| Arm | Clause | Surface | State |
|---|---|---|---|
| `resume_after_worker_exit` | `CT-PIPE-17` | Console Resume through the pinned-run control, then an independent headless supervisor picks the durable intent up | **green** (#995 landed) |
| `finishing_is_not_ready` | `CT-PIPE-18` | The console read while finishing is blocked: it must not say complete/ready before the results revision is durable | **red, #1001** — the read still projects the ledger's `run.status`, which is `complete` once scoring drained |
| `worker_exit_is_not_running` | `CT-PIPE-18` / `CT-ORCH-36` consumer | After the owner expires, the console read must not say Running | **red, #1001** |
| `confirmed_blank_is_a_zero` | `CT-PIPE-19` | A confirmed blank is a typed zero and the console result record has no missing required input | **red, #996** — no `NonresponseWorker` executes the nonresponse unit |
| `unverified_judgment_is_not_final` | `CT-PIPE-20` | A citation-required cell with empty evidence does not auto-finalize, and the console result record stays provisional | **red, #998** — no `_cites_a_span` integrity check in the aggregate hook |

The two #1001 arms carry no `require()`: they run today and fail on the console read's own
assertion (the required red behavior), not on a missing import. The #996/#998 arms `require()`
the symbol the providing story adds, so they fail with a stated `NotImplementedYet` naming the
issue instead of an `AttributeError` deep in a drive.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest

import aeh.pipeline as pipe
import aeh.pipeline.supervisor as supervisor_module
from aeh.conf import CohortRef, resolve_run_config
from aeh.console import build_console
from aeh.console.results_reads import results_student_read
from aeh.console.screen_reads import monitor_read
from aeh.ingest import INGEST_STATEMENTS
from aeh.ingest.answer_facts import blank_rule_version, source_digest
from aeh.orch import Orchestrator, RunKey, run_control_intervals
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
from tests.support.clock import FrozenClock
from tests.support.conf_builders import edge_cfg
from tests.support.impl import require
from tests.support.jev_final_pipe import JevFinalPipeWorld, cells, drive
from tests.support.pipe_world import corpus_refs, recordings_dir, replay_world

pytestmark = [pytest.mark.integration]

_WAIT_S = 60
OPEN_CRITERIA = ("C1", "C2")
BLANK_INDEX = 1
CONTROL_INDEX = 2
CELL = ("S1", "C1")


# --- shared worlds ------------------------------------------------------------------------------


def _world(root: Path, monkeypatch: Any) -> Any:
    """A replayed F-DEV-PIPE world with its run built and units enumerated."""
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    monkeypatch.setenv("HARNESS_PIPE_MAX_PASSES", "300")
    world = replay_world(root / "data", monkeypatch=monkeypatch)
    world.build_run()
    return world


def _build_without_enumeration(world: Any) -> None:
    """Create the run and stage its extraction spans, but do not enumerate: a manifest pins on
    the first command, and a run whose units already exist pins as `legacy` (no blank policy),
    which would make the nonresponse path unreachable."""
    world.orchestrator = Orchestrator(world.store, provider=world.provider)
    resolved = resolve_run_config(
        edge_cfg(panel=world.panel_refs, **world._run_cfg_overrides()),
        CohortRef(cohort_id=world.cohort_id, consent_class="synthetic"),
    )
    world.resolved = resolved
    world.run_id = world.orchestrator.create_run(
        world.cohort_id, world.version, resolved, run_id=world.run_id)
    world._stage_spans()


def _key(world: Any) -> RunKey:
    return RunKey(world.cohort_id, world.run_id)


def _start_queued(world: Any, clock: Any = None) -> Any:
    status = run_status(world.store, _key(world), clock=clock)
    receipt = run_command(world.store, _key(world), "start",
                          expected_revision=status.revision, wake=False, clock=clock)
    assert receipt.accepted, receipt
    return receipt


def _spec(world: Any, provider: Any = None, drive: Any = None) -> DriveSpec:
    return DriveSpec(run_config=world.resolved, provider=provider or world.provider,
                     drive_keywords=corpus_refs(), drive=drive)


def _monitor(world: Any, run_id: str | None = None) -> dict[str, Any]:
    app = build_console(store=world.store)
    return monitor_read(app, app, {"run_id": run_id or world.run_id})


def _student_record(world: Any, submission_id: str) -> dict[str, Any]:
    app = build_console(store=world.store)
    records = results_student_read(app, {"run_id": world.run_id})["students"]
    found = next((r for r in records if r["submission_id"] == submission_id), None)
    assert found is not None, (
        f"the console result read has no record for {submission_id!r}: {records!r}")
    return found


def _seed_confirmed_blank(world: Any, submission_id: str) -> str:
    """Record one confirmed-blank fact for Q1 on the paper's head document, under the rule
    version the run will pin, and make the paper admitted (the TS-176 `C-19` recipe)."""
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


# --- CT-PIPE-17: console Resume after worker exit, headless driver -----------------------------


def test_tc_live_req_09_resume_after_worker_exit_through_the_console(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-17`: a worker that dies mid-run leaves an Interrupted projection; the console's
    pinned-run Resume persists the durable intent through the shared door, and an independent
    headless supervisor picks that intent up from the run's frozen snapshot without a browser.
    Red if there is no wake path (the run stays queued), or if the driver uses the serving
    process's ambient configuration instead of the run's frozen one."""
    clock = FrozenClock()
    world = _world(tmp_path, monkeypatch)
    key = _key(world)
    orch = Orchestrator(world.store, clock=clock)
    _start_queued(world, clock)

    # A worker claims the run, then dies without a heartbeat. The injected clock moves past the
    # owner TTL, so the injury is the clock seam's, not a test-authored durable write.
    lease = orch.acquire_driver(key, "worker-that-dies")
    assert orch.status(key, now=clock.now()).state == "running"
    assert lease.generation == 1
    clock.advance(run_control_intervals().ttl_s + 1.0)
    interrupted = orch.status(key, now=clock.now())
    assert (interrupted.state, interrupted.reason) == ("interrupted", "owner_expired"), interrupted

    # The console's pinned-run Resume is the shared door. Its wake is lost: no browser is open
    # and no live supervisor answers, so only the durable intent survives.
    monkeypatch.setattr(supervisor_module, "supervisor_for", lambda *a, **k: None)
    monkeypatch.setattr(pipe, "supervisor_for", lambda *a, **k: None)
    app = build_console(store=world.store)
    revision = run_status(world.store, key).revision
    outcome = app.perform("pause/resume", run_id=world.run_id, state="running",
                          revision=revision)
    assert outcome.dispatched and outcome.rows_written, outcome.detail
    assert run_status(world.store, key).state == "queued", (
        "the console's Resume did not persist the intent the headless boundary reads")

    # An independent headless supervisor rebuilds the frozen snapshot and drives the run. The
    # ambient profile is dev-ci; the run froze edge-local, and that is what the driver uses.
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    monkeypatch.setenv("HARNESS_FIXTURE_DIR", str(recordings_dir()))
    frozen = frozen_drive_spec(world.store, key, {"HARNESS_PROFILE": "dev-ci"})
    assert frozen.run_config.backend_profile == world.resolved.backend_profile == "edge-local", (
        "the driver picked the ambient backend profile instead of the run's frozen one")
    supervisor = RunSupervisor(tmp_path / "data", launcher=inline_launcher)
    supervisor.register(key, DriveSpec(run_config=frozen.run_config,
                                       provider=world.provider,
                                       drive_keywords=corpus_refs()))
    report = supervisor.reconcile_once()
    assert world.run_id in report.launched, report
    final = run_status(world.store, key)
    assert final.state == "results_ready", (final.state, final.reason_text)
    assert final.result_revision, "a ready run carries no readable results revision"


# --- CT-PIPE-18 / CT-ORCH-36 consumer: the console must not lie --------------------------------


@pytest.mark.writtenahead
def test_tc_live_req_09_finishing_is_not_presented_as_ready(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-18` at the console: while finishing is held open, the M-PIPE projection reads
    `finishing`/`scoring_drained` with no results revision, so the console read must not say
    complete/ready either. Red (written ahead of #1001) because the console still projects the
    ledger's `run.status`, which is `complete` the moment scoring drained."""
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

    supervisor = RunSupervisor(tmp_path / "data", launcher=thread_launcher)
    supervisor.register(key, _spec(world, drive=drive))
    report = supervisor.reconcile_once()
    assert world.run_id in report.launched, report
    worker = supervisor.worker(key)
    try:
        assert entered.wait(_WAIT_S), "finishing was never entered"
        blocked = run_status(world.store, key)
        assert blocked.state == "finishing", (blocked.state, blocked.reason_text)
        assert blocked.phase == "finishing", blocked.phase
        assert blocked.checkpoint == "scoring_drained", blocked.checkpoint
        assert blocked.result_revision is None, (
            "a results revision was readable before finishing prepared it")

        seen = _monitor(world)
        assert seen["status"] not in ("complete", "results_ready"), (
            "the console presents a finishing run as complete/ready before its results "
            "revision is durable (CT-PIPE-18, written ahead of #1001): "
            f"status={seen['status']!r}")
    finally:
        release.set()
        worker.join(_WAIT_S)

    ready = run_status(world.store, key)
    assert ready.state == "results_ready", (ready.state, ready.reason_text)
    assert ready.result_revision
    assert _monitor(world)["status"] in ("complete", "results_ready"), (
        "the console does not present the run as complete once its results are ready")


@pytest.mark.writtenahead
def test_tc_live_req_09_worker_exit_is_not_presented_as_running(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-ORCH-36` at the console: once the owner has expired, the M-PIPE projection reads
    Interrupted, so the console read must not keep saying Running. Red (written ahead of #1001)
    because the console still reads the ledger's mirrored `run.status`, which no projection
    writes."""
    clock = FrozenClock()
    world = _world(tmp_path, monkeypatch)
    key = _key(world)
    orch = Orchestrator(world.store, clock=clock)
    _start_queued(world, clock)
    orch.acquire_driver(key, "worker-that-dies")
    clock.advance(run_control_intervals().ttl_s + 1.0)

    projected = orch.status(key, now=clock.now())
    assert projected.state == "interrupted", projected
    seen = _monitor(world)
    assert seen["status"] not in ("running", "queued"), (
        "the console presents a run whose owner has expired as Running (CT-ORCH-36, written "
        f"ahead of #1001): status={seen['status']!r}")


# --- CT-PIPE-19: a confirmed blank is a typed zero --------------------------------------------


@pytest.mark.writtenahead
def test_tc_live_req_09_confirmed_blank_is_a_zero_without_inference(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-19` at the console: a confirmed blank is a typed zero, no inference unit is
    dispatched for it, and the console's result record has no missing required input. Red
    (written ahead of #996) because no `NonresponseWorker` executes the run's nonresponse
    units."""
    require("aeh.det", "NonresponseWorker", issue="#996")

    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    monkeypatch.setenv("HARNESS_PIPE_MAX_PASSES", "300")
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = replay_world(tmp_path / "data", monkeypatch=monkeypatch)
    _build_without_enumeration(world)
    key = _key(world)
    blank_sid = world.sid_of(BLANK_INDEX)
    control_sid = world.sid_of(CONTROL_INDEX)
    fact_id = _seed_confirmed_blank(world, blank_sid)

    # The first command pins the frozen manifest; only a run pinned before enumeration carries
    # the blank policy and the confirmed fact.
    _start_queued(world)
    manifest = world.orchestrator.run_manifest(world.run_id)
    assert manifest is not None and manifest.blank_policy.startswith("blank-evidence/"), (
        None if manifest is None else (manifest.kind, manifest.blank_policy))
    blank_member = next(m for m in manifest.members if m.submission_id == blank_sid)
    assert (("Q1", fact_id) in blank_member.blank_facts), blank_member.blank_facts

    supervisor = RunSupervisor(tmp_path / "data", launcher=inline_launcher)
    supervisor.register(key, _spec(world))
    supervisor.reconcile_once()

    final = run_status(world.store, key)
    assert final.state == "results_ready", (final.state, final.reason_text)
    assert final.result_revision

    # The blank is a typed zero, not a band; no inference work exists for its scope.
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
    blank_units = world.handle.query(
        "SELECT stage FROM work_unit WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid)
    assert {row["stage"] for row in blank_units} == {"nonresponse"}, blank_units
    control = world.handle.query(
        "SELECT criterion_id, score_kind, judge_count FROM criterion_score "
        "WHERE run_id = :r AND submission_id = :s AND criterion_id IN ('C1', 'C2') "
        "ORDER BY criterion_id", r=world.run_id, s=control_sid)
    assert [row["criterion_id"] for row in control] == list(OPEN_CRITERIA), control
    for row in control:
        assert row["score_kind"] == "band", dict(row)
        assert int(row["judge_count"]) >= 1, dict(row)

    # The console's result record for the blank paper has no missing required input: the zero
    # is a present score, not an unverified hole.
    record = _student_record(world, blank_sid)
    assert int(record["criteria_missing"]) == 0, record
    assert record["grade"] is not None, record


# --- CT-PIPE-20: an unverified required-evidence judgment does not finalize --------------------


class _EmptyEvidenceWorld(JevFinalPipeWorld):
    """The Jev-final world with the chosen cell's extraction returning no spans, so the gate
    reads `evidence_present` as not-True and the accepted decision has nothing to cite."""

    def _stage_spans(self) -> None:
        super()._stage_spans()
        self.spans_by_cell[(self.sid_of(1), CELL[1])] = []


def _jev_world(root: Path, world_class: type) -> Any:
    for sub in ("packages", "cohorts", "blobs"):
        (root / "data" / sub).mkdir(parents=True, exist_ok=True)
    (root / "recordings").mkdir(parents=True, exist_ok=True)
    return world_class(root / "data", root / "recordings", engine=True, panel_size=1,
                       knob=True, agreeing=True)


def _drive_jev(world: Any) -> None:
    result, _observed = drive(world)
    assert result.status == "complete", result.pause_reason


@pytest.mark.writtenahead
def test_tc_live_req_09_unverified_required_evidence_is_not_final(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """`CT-PIPE-20` at the console: a citation-required cell whose required evidence is empty
    does not auto-finalize even when the accepted decision and the confirming judge agree, and
    the console's result record stays provisional. Red (written ahead of #998) because the
    aggregate hook has no accepted-verdict citation check."""
    require("aeh.pipeline.hooks", "_cites_a_span", issue="#998")
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)

    # Control: verified, correctly cited evidence keeps the ordinary final/auto path.
    control = _jev_world(tmp_path / "control", JevFinalPipeWorld)
    try:
        _drive_jev(control)
        band, points, state, routing, judge_count, _confidence, reason = cells(control)[CELL]
        assert (state, routing) == ("final", "auto"), (state, routing, reason)
        app = build_console(store=control.store)
        records = results_student_read(app, {"run_id": control.run_id})["students"]
        record = next(r for r in records if r["submission_id"] == control.sid_of(1))
        assert record["state"] == "final", record
    finally:
        control.store.close()

    # Empty required evidence: the decision is accepted and the judge confirms, but the
    # citation-required cell must stay unresolved with a named outcome.
    empty = _jev_world(tmp_path / "empty", _EmptyEvidenceWorld)
    try:
        _drive_jev(empty)
        seen = cells(empty)[CELL]
        assert seen["prescreen"] is not None and seen["prescreen"][0] == "accepted", (
            "the precondition failed: the decision was not accepted")
        band, points, state, routing, judge_count, _confidence, reason = seen["score"]
        assert (state, routing) != ("final", "auto"), (
            "a citation-required cell with empty required evidence auto-finalized "
            f"(state={state!r}, routing={routing!r})")
        assert state == "provisional_unreviewed", state
        assert routing == "provisional", routing
        assert reason in ("evidence_not_found", "quote_not_verified"), reason

        # The console's result record for that paper is not presented as final either.
        app = build_console(store=empty.store)
        records = results_student_read(app, {"run_id": empty.run_id})["students"]
        record = next(r for r in records if r["submission_id"] == empty.sid_of(1))
        assert record["state"] != "final", (
            "the console presents an unverified required-evidence judgment as final: "
            f"{record!r}")
    finally:
        empty.store.close()
