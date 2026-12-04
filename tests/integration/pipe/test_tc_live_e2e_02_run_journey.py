"""`TC-LIVE-E2E-02` (#985, TS-187) — the run journey: pause, resume, stop, delete and the
truthful status the console shows while it happens.

Test plan §4.8.1.6: *"Pause mid-call, wait for checkpoint, close browser, resume and verify same
run and remaining work. Repeat with Stop/Cancel in finishing, late provider reply, then deletion
or protected refusal after exporting provisional grades. Check durable ledger, Jobs, Monitor and
grade artifacts; race on a real store, not a fake response."* Rung 3, P0.

**The journey.** Every arm runs against a real `TierHandle` cohort ledger and M-PIPE's real
supervisor; the "browser" is closed by discarding the first supervisor and letting an
independent one pick the durable intent up (the same thing a restarted console does). Barriers
are events, never sleeps. The model boundary is `REFUSING_PROVIDER`: the arms are deterministic,
so reaching a model is a failure, and "late provider reply" is realized as a drive whose writes
arrive after Pause/Stop won the revision — the fencing the case is about.

| Arm | What is asserted |
|---|---|
| pause → resume | Pause is accepted while the run is claimed; releasing the held drive settles `paused`; an independent supervisor resumes the SAME run from its durable intent and reaches `results_ready` with the remaining work done. |
| stop in finishing | With finishing held at its step barrier, Stop is accepted; the run ends `stopped`, no results revision is committed, and the held drive's later write does not resurrect it. |
| delete after export | A results read releases the run's grades; a confirmed Delete is then refused `run_protected`. A stopped run whose grades were never read is deleted with its confirmation. |
| monitor truth | After the owner's TTL expires, M-ORCH projects `interrupted`/`owner_expired`; the console's Monitor read must not still say `running`. |

**Written-ahead state.** The issue says "yes"; the lifecycle half is shipped (#993/#995), but
the Monitor arm is **#1001** ("Serve accurate run status and lifecycle actions"): the console
read projects the raw `run.status` row, so an expired owner still reads `running`. The arm runs
today and fails on that assertion — the required red behavior — and the `WRITTEN_AHEAD_BLOCKERS`
entry is the route-table probe the implementing story adds (`stop-run`/`cancel-run`/`delete-run`
beside `pause-run`/`resume-run`). No `require()`: the failure is a read's own wrong answer, not
a missing import.
"""

from __future__ import annotations

import contextlib
import threading

import pytest

from aeh.console import build_console
from aeh.console.screen_reads import monitor_read
from aeh.grade.results import run_grade_records
from aeh.orch import Orchestrator, delete_confirmation, run_control_intervals
from aeh.pipeline import (
    DriveSpec,
    RunSupervisor,
    run_command,
    run_status,
    thread_launcher,
)
from tests.support.clock import FrozenClock
from tests.support.live_release_journeys import (
    BlockingDrive,
    REFUSING_PROVIDER,
    run_key,
    seed_queued_run,
    wait_until,
)

pytestmark = [pytest.mark.integration, pytest.mark.writtenahead]


def _start(store, key, *, clock=None) -> None:
    receipt = run_command(store, key, "start",
                          expected_revision=run_status(store, key, clock=clock).revision,
                          wake=False, clock=clock)
    assert receipt.accepted, f"TC-LIVE-E2E-02: Start was refused: {receipt!r}"


def _supervisor(data_dir, spec) -> RunSupervisor:
    return RunSupervisor(data_dir, launcher=thread_launcher,
                         spec_for=lambda *_a, **_k: spec)


def test_tc_live_e2e_02_pause_resume_stop_delete_and_truthful_monitor(tmp_data_dir) -> None:
    """`TC-LIVE-E2E-02`: the same run survives a closed supervisor, finishing stops cleanly,
    delete obeys release protection, and the Monitor never lies about an expired owner."""
    from aeh.store import open_store

    store = open_store(tmp_data_dir)
    try:
        # --- pause mid-drive, then resume from an independent supervisor --------------------
        world = seed_queued_run(store, cohort_id="c-e2e02-a", run_id="r-e2e02-a",
                                package_id="pkg-e2e02-a")
        key = run_key(world)
        _start(store, key)
        drive = BlockingDrive()
        first = _supervisor(tmp_data_dir, DriveSpec(
            run_config=world["run_config"], provider=REFUSING_PROVIDER, drive=drive))
        first.reconcile_once()
        assert drive.entered.wait(timeout=30.0), "TC-LIVE-E2E-02: the run was never claimed"
        paused = run_command(store, key, "pause",
                             expected_revision=run_status(store, key).revision, wake=False)
        assert paused.accepted, f"TC-LIVE-E2E-02: Pause was refused: {paused!r}"
        drive.release.set()
        first.worker(key).join(timeout=60.0)
        wait_until(lambda: run_status(store, key).state == "paused",
                   "the run to settle paused", timeout_s=60.0)

        # The browser is closed: a fresh supervisor, nothing handed over, resumes the SAME run.
        resumed = run_command(store, key, "resume",
                              expected_revision=run_status(store, key).revision, wake=False)
        assert resumed.accepted, f"TC-LIVE-E2E-02: Resume was refused: {resumed!r}"
        second = _supervisor(tmp_data_dir, DriveSpec(
            run_config=world["run_config"], provider=REFUSING_PROVIDER))
        second.reconcile_once()
        wait_until(lambda: run_status(store, key).state == "results_ready",
                   "the resumed run to become results_ready", timeout_s=120.0)
        assert run_grade_records(store, world["run_id"]), (
            "TC-LIVE-E2E-02: the resumed run reached results_ready with no readable grade")

        # --- stop in finishing: no results revision is committed ---------------------------
        world_b = seed_queued_run(store, cohort_id="c-e2e02-b", run_id="r-e2e02-b",
                                  package_id="pkg-e2e02-b")
        key_b = run_key(world_b)
        _start(store, key_b)
        finishing_entered = threading.Event()
        finishing_release = threading.Event()

        @contextlib.contextmanager
        def finishing_step(_step):
            finishing_entered.set()
            assert finishing_release.wait(timeout=60.0), (
                "TC-LIVE-E2E-02: the test never released the finishing barrier")
            yield

        def held_drive(store, run_id, **kwargs):
            from aeh.pipeline.driver import run_to_completion

            kwargs.pop("finishing_step", None)
            return run_to_completion(store, run_id, finishing_step=finishing_step, **kwargs)

        third = _supervisor(tmp_data_dir, DriveSpec(
            run_config=world_b["run_config"], provider=REFUSING_PROVIDER, drive=held_drive))
        third.reconcile_once()
        assert finishing_entered.wait(timeout=60.0), (
            "TC-LIVE-E2E-02: the run never reached finishing")
        stopped = run_command(store, key_b, "stop",
                              expected_revision=run_status(store, key_b).revision, wake=False)
        assert stopped.accepted, f"TC-LIVE-E2E-02: Stop was refused: {stopped!r}"
        finishing_release.set()
        third.worker(key_b).join(timeout=60.0)
        wait_until(lambda: run_status(store, key_b).state == "stopped",
                   "the run to settle stopped", timeout_s=60.0)
        after_stop = run_status(store, key_b)
        assert after_stop.state == "stopped" and after_stop.result_revision is None, after_stop

        # --- delete: release protection refuses; a stopped unread run deletes --------------
        world_c = seed_queued_run(store, cohort_id="c-e2e02-c", run_id="r-e2e02-c",
                                  package_id="pkg-e2e02-c")
        key_c = run_key(world_c)
        _start(store, key_c)
        _supervisor(tmp_data_dir, DriveSpec(
            run_config=world_c["run_config"], provider=REFUSING_PROVIDER)).reconcile_once()
        wait_until(lambda: run_status(store, key_c).state == "results_ready",
                   "the protected run to become results_ready", timeout_s=120.0)
        run_grade_records(store, world_c["run_id"])  # exporting/shown grades records release
        revision = run_status(store, key_c).revision
        refused = run_command(store, key_c, "delete", expected_revision=revision,
                              confirmation=delete_confirmation(key_c, revision), wake=False)
        assert not refused.accepted and refused.reason == "run_protected", refused

        revision_b = run_status(store, key_b).revision
        deleted = run_command(store, key_b, "delete", expected_revision=revision_b,
                              confirmation=delete_confirmation(key_b, revision_b), wake=False)
        assert deleted.accepted, f"TC-LIVE-E2E-02: the unprotected Delete was refused: {deleted!r}"

        # --- the Monitor must not present an expired owner as Running ----------------------
        clock = FrozenClock()
        world_d = seed_queued_run(store, cohort_id="c-e2e02-d", run_id="r-e2e02-d",
                                  package_id="pkg-e2e02-d")
        key_d = run_key(world_d)
        _start(store, key_d, clock=clock)
        orch = Orchestrator(store, clock=clock)
        lease = orch.acquire_driver(key_d, "worker-that-dies")
        assert lease.generation == 1
        clock.advance(run_control_intervals().ttl_s + 1.0)
        projected = run_status(store, key_d, clock=clock)
        assert (projected.state, projected.reason) == ("interrupted", "owner_expired"), projected
        app = build_console(store=store)
        monitor = monitor_read(app, app, {"run_id": world_d["run_id"]})
        assert monitor["status"] == projected.state, (
            f"TC-LIVE-E2E-02: the Monitor says {monitor['status']!r} while the durable run is "
            f"{projected.state!r}/{projected.reason!r} (FR-CONSOLE-102, FR-UI-60); #1001 must "
            "serve the projected run status, not the raw run.status row")
    finally:
        store.close()
