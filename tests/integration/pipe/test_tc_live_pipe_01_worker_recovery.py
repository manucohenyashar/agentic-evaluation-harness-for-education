"""`TS-182` (issue #980) — `TC-LIVE-PIPE-01`: a persisted Start/Resume is recovered by a fresh
worker, on the run's frozen configuration, and nothing else is started.

Test plan §4.8.1.3 (`FR-PIPE-23`, `NFR-PIPE-04`), rung 3: the composed production modules over
a real store, the recorded provider as the only model boundary, and injected launchers/clocks.
The case's named consumer is `M-CONSOLE`, but every arm drives through the shared headless
`run_command`/`run_status` door, so no console or external service is required.

| Arm | Stimulus | Oracle |
|---|---|---|
| persisted intent | Start with the wake suppressed; close the store (browser/server gone); reopen and reconcile from the durable intent | the run is found Queued and one fresh worker drives it to `results_ready` |
| frozen work | the serving process's ambient config differs from the run's frozen one | the recovered driver rebuilds the run's frozen profile/panel, never the ambient one |
| no compatible worker | the process runs under a different backend profile | the run becomes Blocked with the named `backend_profile_changed`, no owner |
| two launchers | two supervisors reconcile the same durable intent at once | exactly one claim succeeds; the run is driven once |
| paused/stopped | the teacher paused (or stopped) the run and did not Resume | reconciliation launches nothing and the state stands |

**Written-ahead state.** The issue says "Written ahead of implementation: yes", but #995 landed
the supervisor and the shared door (`aeh.pipeline.supervisor`), so every arm here runs green and
carries no `writtenahead` marker. The stale flag is noted in the PR.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest

from aeh.orch import Orchestrator
from aeh.pipeline import frozen_drive_spec, run_command, run_status, thread_launcher
from aeh.pipeline.runtime import _open_store
from tests.support.live_amendment_runs import (
    WAIT_S,
    fresh_supervisor,
    replay_run_world,
    run_key,
    start_without_wake,
    status_on_disk,
)

pytestmark = pytest.mark.integration


def _wait_for_results_ready(data_dir: Path, key: tuple[str, str]) -> Any:
    status = status_on_disk(data_dir, key)
    assert status.state == "results_ready", (status.state, status.reason_text)
    assert status.result_revision, "a ready run carries no readable results revision"
    return status


# --- TC-LIVE-PIPE-01 ----------------------------------------------------------------------------


def test_tc_live_pipe_01_persisted_intent_is_driven_by_a_fresh_supervisor(
    tmp_path: Path, monkeypatch: Any, network_guard: Any,
) -> None:
    """A Start persisted with the wake suppressed is found by a fresh process from the durable
    intent alone and driven on the run's frozen configuration. Red if there is no wake path (the
    run stays queued), if the driver uses the serving process's ambient configuration, or if an
    external service/UI is required (the recorded provider and the socket guard prove neither).
    """
    world = replay_run_world(tmp_path, monkeypatch)
    key = run_key(world)
    start_without_wake(world)

    # The browser and the serving process are gone: close the store the console held. Only the
    # durable intent survives.
    world.store.close()
    assert status_on_disk(tmp_path / "data", key).state == "queued", (
        "the persisted Start did not survive the serving process")

    # The recovered driver rebuilds the run's frozen configuration, not today's ambient one.
    store = _open_store(str(tmp_path / "data"))
    try:
        frozen = frozen_drive_spec(store, key, {"HARNESS_PROFILE": "dev-ci"})
    finally:
        store.close()
    assert frozen.run_config.backend_profile == world.resolved.backend_profile, (
        "the recovered driver picked the ambient backend profile instead of the run's frozen one")
    assert tuple(ref.build_id for ref in frozen.run_config.panel) == tuple(
        ref.build_id for ref in world.resolved.panel), (
        "the recovered driver picked the ambient panel instead of the run's frozen one")

    driven: list[Any] = []
    supervisor = fresh_supervisor(tmp_path / "data", seen=driven)
    report = supervisor.reconcile_once()
    assert world.run_id in report.launched, report
    assert driven, "the supervisor did not rebuild the queued run's drive spec"
    assert driven[0].run_config.backend_profile == world.resolved.backend_profile
    assert tuple(ref.build_id for ref in driven[0].run_config.panel) == tuple(
        ref.build_id for ref in world.resolved.panel)
    _wait_for_results_ready(tmp_path / "data", key)
    assert network_guard.attempts == [], (
        f"a recorded run opened a network connection: {network_guard.attempts}")


def test_tc_live_pipe_01_no_compatible_worker_blocks_the_run_by_name(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """A queued run this process cannot drive (its frozen backend profile is not the process's)
    becomes Blocked with the named reason, without an owner, rather than Running or stranded.
    Red if the run is driven under a profile it never froze, or left queued for a worker that
    will never come.
    """
    world = replay_run_world(tmp_path, monkeypatch)
    key = run_key(world)
    start_without_wake(world)

    # The run froze edge-local; this process now runs dev-ci.
    monkeypatch.setenv("HARNESS_PROFILE", "dev-ci")
    report = fresh_supervisor(tmp_path / "data").reconcile_once()

    assert (world.run_id, "backend_profile_changed") in report.blocked, report
    assert world.run_id not in report.launched, report
    status = run_status(world.store, key)
    assert status.state == "blocked", (status.state, status.reason_text)
    assert status.reason == "backend_profile_changed", status.reason
    assert status.reason_text, "a Blocked run names no reason a teacher can read"
    assert status.active_attempts == 0, "a run no worker could take acquired an owner"


def test_tc_live_pipe_01_two_launchers_claim_one_run_exactly_once(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """Two supervisors reconciling the same durable intent launch workers, but M-ORCH's claim
    lets exactly one own and drive the run. Red if the claim is not exclusive (two drivers
    write), or if the second worker prevents the first from finishing.
    """
    world = replay_run_world(tmp_path, monkeypatch)
    key = run_key(world)
    start_without_wake(world)

    claims: list[Any] = []
    claims_lock = threading.Lock()
    real_acquire = Orchestrator.acquire_driver

    def counted(self: Any, run_key_value: Any, owner_id: str) -> Any:
        lease = real_acquire(self, run_key_value, owner_id)
        with claims_lock:
            claims.append(lease)
        return lease

    monkeypatch.setattr(Orchestrator, "acquire_driver", counted)

    first = fresh_supervisor(tmp_path / "data", launcher=thread_launcher)
    second = fresh_supervisor(tmp_path / "data", launcher=thread_launcher)
    barrier = threading.Barrier(2)
    reports: list[Any] = []

    def reconcile(supervisor: Any) -> None:
        barrier.wait(WAIT_S)
        reports.append(supervisor.reconcile_once())

    threads = [threading.Thread(target=reconcile, args=(supervisor,))
               for supervisor in (first, second)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(WAIT_S)
        assert not thread.is_alive(), "a reconciling thread never returned"

    for supervisor in (first, second):
        worker = supervisor.worker(key)
        if worker is not None:
            worker.join(WAIT_S)

    assert len(claims) == 1, (
        f"two launchers both acquired the run's driver claim: {len(claims)} leases")
    assert sum(world.run_id in report.launched for report in reports) >= 1, reports
    _wait_for_results_ready(tmp_path / "data", key)


def test_tc_live_pipe_01_a_paused_or_stopped_run_is_never_started_without_resume(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """An explicitly paused or stopped run is not resumed by reconciliation: only a teacher's
    Resume (a durable command) starts it. Red if a scheduler's restart outranks the teacher's
    pause/stop.
    """
    world = replay_run_world(tmp_path, monkeypatch)
    key = run_key(world)
    start_without_wake(world)

    status = run_status(world.store, key)
    assert run_command(world.store, key, "pause",
                       expected_revision=status.revision, wake=False).accepted
    assert run_status(world.store, key).state == "paused"
    paused_report = fresh_supervisor(tmp_path / "data").reconcile_once()
    assert world.run_id not in paused_report.launched, paused_report
    assert run_status(world.store, key).state == "paused", (
        "reconciliation resumed a run the teacher paused")

    status = run_status(world.store, key)
    assert run_command(world.store, key, "stop",
                       expected_revision=status.revision, wake=False).accepted
    assert run_status(world.store, key).state == "stopped"
    stopped_report = fresh_supervisor(tmp_path / "data").reconcile_once()
    assert world.run_id not in stopped_report.launched, stopped_report
    assert run_status(world.store, key).state == "stopped", (
        "reconciliation resumed a run the teacher stopped")
