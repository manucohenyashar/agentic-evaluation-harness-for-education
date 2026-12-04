"""`TC-LIVE-REQ-05` (#982, TS-184) — `M-PIPE → M-ORCH`, `CT-ORCH-35..39`: a teacher's Stop
while a provider answer is blocked fences the old owner, and the supervisor sees the run's
durable manifest, release protection and retirement.

Test plan §4.8.1.5 (the real `Requires` pair). Rung 3: the composed production pipeline over a
real cohort SQLite file, with the recorded model boundary (`F-DEV-PIPE`'s committed
recordings) and an injected clock/launcher. No live provider is contacted.

Stimulus and oracle:

- **Queued command.** A durable Start is sent with the wake suppressed, so the run reads
  `queued` and only the supervisor's durable-intent scan gives it a worker.
- **Blocked provider answer.** The supervisor's worker drives the real pipeline; its provider
  blocks on the first `complete` call at a barrier. The run is genuinely mid-execution, with a
  live claim and a claimed attempt.
- **Stop and reclaim.** While the answer is blocked, a teacher's Stop is accepted. Acceptance
  is the fence (`CT-ORCH-38`): the owner is cleared in the same transaction, so every write
  the old generation makes is refused as `superseded_generation`. A peer connection opened
  afterwards reads `stopping`, not a false `running`; reconciliation then reclaims the
  outstanding tokens and finishes the Stop without a worker.
- **Pipeline rejects the old owner.** The captured attempt token is submitted after the Stop;
  `M-ORCH` refuses it (`StaleAttemptError`) and the unit stays not-done. Releasing the blocked
  answer lets the worker finish its own (now stale) write, which is swallowed; the unit is
  still not done, so the stop did not merely rename the state.
- **Obeys the manifest.** The first command pinned a frozen manifest; every planned unit
  belongs to its expected and admitted sets, and the plan is the pinned one, not a re-read of
  the cohort.
- **Durable release and retirement.** Release protection recorded on the stopped run makes a
  later Delete refuse `run_protected`; a second stopped run is retired by a confirmed Delete,
  and a peer connection reads `deleted` with the tombstone, never a resurrected run.

Written ahead of implementation: no — #992 (commands/fences), #993 (release/deletion), #994
(manifest), #995 (supervisor) and #997 (results readiness) are merged.
"""

from __future__ import annotations

import threading

import pytest

from aeh.conf import CohortRef, resolve_run_config
from aeh.orch import (
    Attempt,
    Orchestrator,
    RunKey,
    StaleAttemptError,
    delete_confirmation,
)
from aeh.pipeline import DriveSpec, RunSupervisor, run_command, run_status, thread_launcher
from aeh.store import open_store
from tests.support.conf_builders import edge_cfg
from tests.support.pipe_world import corpus_refs, replay_world

pytestmark = [pytest.mark.integration]

_WAIT_S = 60
#: A paper that is parked when the run pins its manifest and admitted afterwards. The frozen
#: manifest must keep it out of the plan; a planner that re-reads the cohort would admit it.
_PARKED = "S-parked"


def _add_parked_submission(world: Any, submission_id: str) -> None:
    """One unreadable paper in the run's cohort, before the manifest is pinned."""
    with world.handle.transaction() as tx:
        tx.execute(
            "INSERT INTO submission (submission_id, cohort_id, student_ref) "
            "VALUES (:s, :c, :r)",
            s=submission_id, c=world.cohort_id, r=f"ref-{submission_id}")
        tx.execute("UPDATE submission SET ingest_status = 'unreadable' "
                   "WHERE submission_id = :s", s=submission_id)


def _admit_submission(world: Any, submission_id: str) -> None:
    """Make the parked paper admitted after the pin: only the frozen manifest may keep it out."""
    with world.handle.transaction() as tx:
        tx.execute("UPDATE submission SET ingest_status = 'ok' WHERE submission_id = :s",
                   s=submission_id)


class _BlockingProvider:
    """The recorded provider with one call held at a barrier: the run is genuinely mid-flight
    when the teacher's Stop arrives, and the answer that comes back afterwards is the old
    owner's attempt to land a write after it lost the run."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.entered = threading.Event()
        self.release = threading.Event()

    def complete(self, prompt, model_ref, params):
        # Hold EVERY answer, not just the first: the run's claimed attempts then stay active
        # at the Stop deterministically, so the stale-write probe below cannot race a
        # concurrent completion.
        self.entered.set()
        assert self.release.wait(_WAIT_S), "the provider barrier was never released"
        return self._inner.complete(prompt, model_ref, params)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _world(root, monkeypatch):
    """A replayed F-DEV-PIPE run created but **not enumerated**: a run whose units already
    exist pins a `legacy` manifest, and this case is about the frozen manifest a first command
    pins (FR-ORCH-52). The pipeline's first claim enumerates against that frozen plan."""
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    monkeypatch.setenv("HARNESS_PIPE_MAX_PASSES", "300")
    world = replay_world(root / "data", monkeypatch=monkeypatch)
    world.orchestrator = Orchestrator(world.store, provider=world.provider)
    resolved = resolve_run_config(
        edge_cfg(panel=world.panel_refs, **world._run_cfg_overrides()),
        CohortRef(cohort_id=world.cohort_id, consent_class="synthetic"),
    )
    world.resolved = resolved
    world.run_id = world.orchestrator.create_run(
        world.cohort_id, world.version, resolved, run_id=world.run_id)
    world._stage_spans()
    return world


def _active_attempt(store, run_id: str, key: RunKey) -> Attempt:
    row = store.cohort(key.cohort_id).query(
        "SELECT attempt_token, work_id, generation, stage, step_deadline_at "
        "FROM run_attempt WHERE run_id = :r AND state = 'active' ORDER BY claimed_at LIMIT 1",
        r=run_id)[0]
    return Attempt(key, str(row["work_id"]), int(row["generation"]),
                   str(row["attempt_token"]), str(row["stage"]), str(row["step_deadline_at"]))


def test_tc_live_req_05_stop_while_blocked_fences_the_old_owner_and_obeys_the_manifest(
    tmp_path, monkeypatch,
) -> None:
    world = _world(tmp_path, monkeypatch)
    key = RunKey(world.cohort_id, world.run_id)
    orch = Orchestrator(world.store)

    # A parked paper is in the cohort when the manifest pins, and admitted afterwards: the
    # frozen manifest must keep it out of the plan even though a re-read of the cohort would
    # admit it. This is the CT-ORCH-39 discriminating shape (expected != admitted).
    _add_parked_submission(world, _PARKED)

    # The durable Start, with no browser and no wake: the run is queued until the supervisor
    # finds the intent. The first command pins the frozen manifest (FR-ORCH-52).
    start = run_command(world.store, key, "start", expected_revision=0, wake=False)
    assert start.accepted and start.state == "queued", start
    manifest = orch.run_manifest(world.run_id)
    assert manifest is not None and manifest.kind == "frozen", manifest
    assert _PARKED in manifest.expected, manifest.expected
    assert _PARKED not in manifest.admitted, manifest.admitted
    assert set(manifest.expected) != set(manifest.admitted), (
        "fixture: the pinned manifest does not separate expected from admitted")
    _admit_submission(world, _PARKED)

    provider = _BlockingProvider(world.provider)
    spec = DriveSpec(run_config=world.resolved, provider=provider,
                     drive_keywords=corpus_refs())
    supervisor = RunSupervisor(tmp_path / "data", launcher=thread_launcher)
    supervisor.register(key, spec)
    report = supervisor.reconcile_once()
    assert world.run_id in report.launched, report
    worker = supervisor.worker(key)
    try:
        assert provider.entered.wait(_WAIT_S), (
            "the pipeline never reached the blocked provider call")
        assert worker is not None and worker.is_alive()

        # The run is genuinely executing: a live claim and an active attempt.
        running = run_status(world.store, key)
        assert running.state == "running", (running.state, running.reason_text)
        assert running.active_attempts >= 1, running
        stale = _active_attempt(world.store, world.run_id, key)

        # The teacher's Stop is accepted while the answer is blocked. It is the fence.
        stop = run_command(world.store, key, "stop", expected_revision=running.revision,
                           wake=False)
        assert stop.accepted, stop

        peer = open_store(tmp_path / "data")
        try:
            stopped = run_status(peer, key)
            assert stopped.state in ("stopping", "stopped"), (
                stopped.state, stopped.reason_text)

            # The pipeline's old owner is rejected: the captured attempt writes nothing.
            with pytest.raises(StaleAttemptError):
                orch.complete(stale.work_id, attempt=stale)
            state = peer.cohort(key.cohort_id).query(
                "SELECT status FROM work_unit WHERE work_id = :w",
                w=stale.work_id)[0]["status"]
            assert state != "done", (
                "the old owner's completion landed after the Stop: a stale attempt was "
                "accepted (CT-ORCH-37)")

            # The frozen manifest is what the run planned against: the parked-then-admitted
            # paper gets no judged work (extract/score/nonresponse), and the admitted papers
            # do get judged work. A deterministic unit is exempt: FR-ORCH-08 admits every
            # submission to the deterministic stage, which reads structured answers, not the
            # extracted evidence the manifest's admission gate protects.
            parked = peer.cohort(key.cohort_id).query(
                "SELECT stage FROM work_unit WHERE run_id = :r AND submission_id = :s",
                r=world.run_id, s=_PARKED)
            assert {row["stage"] for row in parked} <= {"deterministic"}, (
                "the driver re-read the cohort and admitted a paper the frozen manifest "
                f"held out of judged work (CT-ORCH-39): {parked!r}")
            judged = peer.cohort(key.cohort_id).query(
                "SELECT DISTINCT submission_id FROM work_unit WHERE run_id = :r "
                "AND stage IN ('extract', 'score', 'nonresponse')", r=world.run_id)
            judged_ids = {str(row["submission_id"]) for row in judged}
            assert judged_ids, "fixture: the run planned no judged work at all"
            assert judged_ids <= set(manifest.admitted), (judged_ids, manifest.admitted)
            assert manifest.blank_policy == "off", (
                "a written paper's run pinned a blank policy it never declared")
        finally:
            peer.close()
    finally:
        # Never leave the worker blocked at the barrier when an assertion above fails.
        provider.release.set()
        if worker is not None:
            worker.join(_WAIT_S)

    # The worker's own stale write was swallowed, and the unit is still not done.
    assert not worker.is_alive(), "the worker did not end after the Stop"
    assert world.handle.query(
        "SELECT status FROM work_unit WHERE work_id = :w", w=stale.work_id)[0]["status"] != "done"

    supervisor.reconcile_once()
    settled = run_status(world.store, key)
    assert settled.state == "stopped", (settled.state, settled.reason_text)
    assert settled.active_attempts == 0

    # Durable release: recorded before any result leaves, it bars a Delete of this run.
    assert orch.authorize_release(key, "results", "rev-req-05") is True
    revision = run_status(world.store, key).revision
    protected = orch.command(
        key, "delete", "cmd-req-05-protected", revision,
        confirmation=delete_confirmation(key, revision))
    assert (protected.outcome, protected.reason) == ("refused", "run_protected"), protected
    peer = open_store(tmp_path / "data")
    try:
        assert run_status(peer, key).state == "stopped", (
            "a protected Delete changed the run's lifecycle")
        assert int(peer.cohort(key.cohort_id).query(
            "SELECT COUNT(*) AS n FROM run_tombstone WHERE run_id = :r",
            r=world.run_id)[0]["n"]) == 0
    finally:
        peer.close()

    # Durable retirement: a second stopped run is deleted, and a fresh connection reads the
    # tombstone and no resurrected lifecycle. The supervisor's next scan does not relaunch it.
    retire_id = "run-req-05-retire"
    orch.create_run(world.cohort_id, world.version, world.resolved, run_id=retire_id)
    retire = RunKey(world.cohort_id, retire_id)
    assert orch.command(retire, "start", "cmd-retire-start", 0).accepted
    retire_status = orch.status(retire)
    assert orch.command(retire, "stop", "cmd-retire-stop",
                        retire_status.revision).accepted
    orch.reconcile(retire)
    retire_status = orch.status(retire)
    assert retire_status.state == "stopped", retire_status
    deleted = orch.command(
        retire, "delete", "cmd-retire-delete", retire_status.revision,
        confirmation=delete_confirmation(retire, retire_status.revision))
    assert deleted.accepted and (deleted.state, deleted.revision) == (
        "deleted", retire_status.revision + 1), deleted

    peer = open_store(tmp_path / "data")
    try:
        assert run_status(peer, retire).state == "deleted"
        tombstone = peer.cohort(retire.cohort_id).query(
            "SELECT command_id FROM run_tombstone WHERE run_id = :r", r=retire_id)
        assert len(tombstone) == 1, "the retirement left no durable tombstone"
    finally:
        peer.close()
    supervisor.reconcile_once()
    assert run_status(world.store, retire).state == "deleted", (
        "the supervisor resurrected a retired run")
