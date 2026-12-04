"""`TC-LIVE-ORCH-C-36` — `CT-ORCH-36` (observe): status projects true execution, a valid
bounded wait, an expired owner and a passed step deadline, from the lifecycle projection
and not from a worker or global row.

Oracle (§4.8.1.3, row C-36): a heartbeat just before the owner TTL keeps the run `running`
and moves only the heartbeat timestamp; a frozen heartbeat past the TTL projects
`interrupted` / `owner_expired` with the last heartbeat visible and Resume offered; a
declared bounded wait is `running` with its condition and deadline and is not called
stalled; a live owner whose step deadline passes projects `blocked` /
`step_deadline_passed`.

**Red if the worker/global row alone means Running.** The expiry arm asserts the underlying
`run.status` still says `running` while `status()` reports `interrupted`: the projection,
not the ledger mirror, is the truth (NFR-ORCH-07 — the next poll sees the expiry with no
worker acknowledgement).

Rung 2: real `Orchestrator`, real cohort SQLite, injected `FrozenClock`. Intervals are
pinned through seam-3 knobs so an ambient value cannot move the boundaries under the case.
"""

from __future__ import annotations

import contextlib
from datetime import timedelta

import pytest

from aeh.orch import RunKey, StaleAttemptError
from aeh.store import open_store
from tests.contract.orch._live_orch import build, cfg_for, rows
from tests.support.clock import EPOCH, FrozenClock
from tests.support.orch_run import ORCH_COHORT_ID

pytestmark = [pytest.mark.contract]

#: The design's assumed starting intervals (§4.8.5), pinned so the case is deterministic.
TTL_S = 20
HEARTBEAT_S = 5
STEP_S = 5
WAIT_S = 10


def _stamp(moment) -> str:
    return moment.astimezone(EPOCH.tzinfo).isoformat(timespec="microseconds")


def _pin_intervals(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARNESS_ORCH_DRIVER_TTL_S", str(TTL_S))
    monkeypatch.setenv("HARNESS_ORCH_DRIVER_HEARTBEAT_S", str(HEARTBEAT_S))
    monkeypatch.setenv("HARNESS_ORCH_PICKUP_DEADLINE_S", "60")
    monkeypatch.setenv("HARNESS_ORCH_NO_HEADWAY_S", "60")
    monkeypatch.setenv("HARNESS_ORCH_MAX_WAIT_S", "900")
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)


def _new_run(orch, cohort_id, version, run_id: str) -> RunKey:
    return RunKey(cohort_id, orch.create_run(
        cohort_id, version, cfg_for(cohort_id), run_id=run_id))


def test_tc_live_orch_c36_status_projects_owner_wait_and_step_deadlines(tmp_data_dir, monkeypatch):
    _pin_intervals(monkeypatch)
    clock = FrozenClock()
    store = open_store(tmp_data_dir)
    try:
        orch, key, version = build(store, clock=clock, run_id="run-live-c36")
        assert orch.command(key, "start", "c36-start", 0).accepted

        # (a) A heartbeat just before the TTL: still running, heartbeat moves, progress does not.
        lease = orch.acquire_driver(key, "driver-a")
        first_progress = orch.status(key).last_progress_at
        clock.advance(TTL_S - 1)
        orch.heartbeat_driver(lease)
        running = orch.status(key)
        assert running.state == "running", running
        assert running.last_heartbeat_at == _stamp(EPOCH + timedelta(seconds=TTL_S - 1)), (
            "a heartbeat just before expiry did not move last_heartbeat_at")
        assert running.last_progress_at == first_progress, (
            "a heartbeat counted as progress: FR-ORCH-47 separates the heartbeat from work")

        # (b) Freeze the heartbeat and pass the TTL: the owner is gone, by the next poll.
        clock.advance(TTL_S + 1)
        expired = orch.status(key)
        assert (expired.state, expired.reason) == ("interrupted", "owner_expired"), expired
        assert expired.last_heartbeat_at == _stamp(EPOCH + timedelta(seconds=TTL_S - 1)), (
            "the interrupted status lost the last heartbeat the owner actually sent")
        assert "resume" in expired.available_actions, expired.available_actions
        assert rows(store, "SELECT status FROM run WHERE run_id = :r",
                    r=key.run_id)[0]["status"] == "running", (
            "fixture: the ledger mirror moved; the case needs it to still read running")

        # (c) A declared bounded wait: running with its condition and deadline, not stalled.
        wait_key = _new_run(orch, ORCH_COHORT_ID, version, "run-live-c36-wait")
        assert orch.command(wait_key, "start", "c36-wait-start", 0).accepted
        wait_lease = orch.acquire_driver(wait_key, "driver-wait")
        deadline = orch.declare_wait(wait_lease, "provider_retry", WAIT_S)
        waiting = orch.status(wait_key)
        assert waiting.state == "running", waiting
        assert waiting.wait_condition == "provider_retry", waiting.wait_condition
        assert waiting.wait_deadline_at == deadline, (waiting.wait_deadline_at, deadline)
        assert waiting.reason is None, waiting.reason
        clock.advance(WAIT_S + 1)
        past_wait = orch.status(wait_key)
        assert (past_wait.state, past_wait.reason) == ("blocked", "wait_deadline_passed"), past_wait
        assert "resume" in past_wait.available_actions, past_wait.available_actions

        # (d) A live owner whose bounded step passes its deadline: blocked, named.
        step_key = _new_run(orch, ORCH_COHORT_ID, version, "run-live-c36-step")
        assert orch.command(step_key, "start", "c36-step-start", 0).accepted
        step_lease = orch.acquire_driver(step_key, "driver-step")
        # Past the step deadline the projected Block fences the owner's own cleanup; the
        # supervisor's reconciliation is the door that persists it (run_commands.py). The
        # oracle is the projected status inside the step, so its exit refusal is expected.
        with contextlib.suppress(StaleAttemptError):
            with orch.driver_step(step_lease, "preparing_grades", seconds=STEP_S):
                clock.advance(STEP_S + 1)
                past_step = orch.status(step_key)
                assert (past_step.state, past_step.reason) == (
                    "blocked", "step_deadline_passed"), past_step
                assert "resume" in past_step.available_actions, past_step.available_actions
        assert orch.reconcile(step_key).state == "blocked", (
            "reconciliation did not persist the projected step-deadline block")
    finally:
        store.close()
