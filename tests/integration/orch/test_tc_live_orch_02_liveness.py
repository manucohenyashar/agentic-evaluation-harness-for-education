"""`TC-LIVE-ORCH-02` — liveness: owner TTL, step deadline, wait, pickup and no headway.

Test plan §4.8.1.3 (`TC-LIVE-ORCH-02`, `FR-ORCH-47`, `NFR-ORCH-07`, rung 2–3, P0).
Issue #979.

**What is asserted.**

* **The exact owner boundary.** At `t−1 ms` the owner is live; at `t` and `t+1 ms` the next
  poll projects `interrupted` / `owner_expired` — with no worker acknowledgement and without
  persisting the change (`status` writes nothing). A 3 s poll cadence over the 20 s fixture
  TTL shows the first successful poll at or after expiry reflecting it.
* **A fresh heartbeat does not save a missed step deadline.** The owner heartbeats just
  before its lease expires but its attempt's independent step deadline passes: the run is
  `blocked` / `step_deadline_passed`, not `running`.
* **A declared bounded wait is not stalled.** Before its deadline the run is `running` with
  the condition and deadline visible; past it the run is `blocked` / `wait_deadline_passed`.
* **Pickup and no-headway expiry.** A queued run no worker claims becomes `blocked` /
  `no_worker_picked_up`; an owned run with no progress becomes `blocked` / `no_headway`.
* **A wall-clock discontinuity is not a revived owner.** Wall time jumping backwards past
  the last heartbeat projects `interrupted` / `owner_clock_unverifiable`; the owner's
  heartbeat is refused and the status read persists nothing (CT-STORE-14).
* **Unavailable storage fails closed.** The status read shows `status_unavailable`; a claim,
  a release and every mutating command raise the storage error rather than inventing a state,
  a receipt or a transition.

**Not written ahead.** `status`, `reconcile`, `declare_wait` and the projection landed with
#992, so these arms are expected green and carry no `writtenahead` marker. Rung 2: the real
`Orchestrator` over real cohort SQLite with an injected `FrozenClock`; the storage fault is
injected at the single door `_control_storage` guards.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from aeh.orch import RunControlUnavailableError, StaleAttemptError, delete_confirmation
from tests.support.clock import EPOCH, FrozenClock
from tests.support.live_orch_world import (
    NO_HEADWAY_S,
    PICKUP_S,
    STEP_S,
    TTL_S,
    UnavailableStorage,
    build_world,
    issue,
    new_run,
    pin_intervals,
    rows,
)

pytestmark = pytest.mark.integration


def _managed(store, orchestrator, version, run_id: str, clock: FrozenClock):
    """One started run with a live driver, returned as `(key, lease)`."""
    key = new_run(orchestrator, version, run_id)
    assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
    return key, orchestrator.acquire_driver(key, f"driver-{run_id}")


def test_tc_live_orch_02_owner_ttl_boundary_and_poll_cadence(tmp_data_dir, monkeypatch) -> None:
    pin_intervals(monkeypatch)
    clock = FrozenClock()
    store, orchestrator, _key, version = build_world(
        tmp_data_dir, clock=clock)
    try:
        key, _lease = _managed(store, orchestrator, version, "run-live-02-ttl", clock)

        # t−1 ms: live.
        clock.advance(TTL_S - 0.001)
        live = orchestrator.status(key)
        assert live.state == "running", live

        # t: the next poll sees the expired ownership, with no worker acknowledgement.
        clock.advance(0.001)
        expired = orchestrator.status(key)
        assert (expired.state, expired.reason) == ("interrupted", "owner_expired"), expired
        assert "resume" in expired.available_actions, expired.available_actions
        stored = rows(
            store, "SELECT state FROM run_lifecycle WHERE run_id = :r", r=key.run_id)[0]["state"]
        assert stored == "running", (
            "the status poll persisted the expiry; a read must project it without a worker "
            "acknowledgement (NFR-ORCH-07)")

        # t+1 ms: still expired, and the owner's own heartbeat is refused.
        clock.advance(0.001)
        assert orchestrator.status(key).state == "interrupted"
        with pytest.raises(StaleAttemptError):
            orchestrator.heartbeat_driver(_lease)

        # Reconciliation is the door that persists it.
        assert orchestrator.reconcile(key).state == "interrupted"

        # A 3 s poll cadence over the 20 s fixture: the first poll at/after expiry reflects it.
        poll_key, _poll_lease = _managed(
            store, orchestrator, version, "run-live-02-poll", clock)
        polls = []
        for _ in range(7):  # 3, 6, ... 21 s after acquisition
            clock.advance(3)
            polls.append(orchestrator.status(poll_key).state)
        assert polls[:6] == ["running"] * 6, polls
        assert polls[6] == "interrupted", (
            f"the first scheduled poll at or after expiry did not reflect it: {polls}")
    finally:
        store.close()


def test_tc_live_orch_02_wall_clock_discontinuity_does_not_revive_the_owner(
    tmp_data_dir, monkeypatch,
) -> None:
    """A wall clock that jumps backwards is unverifiable, not a revived ownership."""
    pin_intervals(monkeypatch)
    clock = FrozenClock()
    store, orchestrator, _key, version = build_world(
        tmp_data_dir, clock=clock)
    try:
        key, lease = _managed(
            store, orchestrator, version, "run-live-02-clock", clock)
        clock.advance(10)
        orchestrator.heartbeat_driver(lease)

        # Monotonic keeps counting; wall time jumps backwards past the heartbeat. The
        # owner's own deadline is still ahead on the monotonic clock, but the heartbeat is
        # now in the future, so the owner is unverifiable (CT-STORE-14).
        clock.set_wall_clock(EPOCH - timedelta(days=1))
        status = orchestrator.status(key)
        assert (status.state, status.reason) == (
            "interrupted", "owner_clock_unverifiable"), status
        with pytest.raises(StaleAttemptError):
            orchestrator.heartbeat_driver(lease)
        assert (orchestrator.status(key).state, orchestrator.status(key).reason) == (
            "interrupted", "owner_clock_unverifiable")
        stored = rows(
            store, "SELECT state FROM run_lifecycle WHERE run_id = :r",
            r=key.run_id)[0]["state"]
        assert stored == "running", (
            "the status read persisted a clock fault it must only project")
    finally:
        store.close()


def test_tc_live_orch_02_fresh_heartbeat_misses_the_step_deadline(
    tmp_data_dir, monkeypatch,
) -> None:
    pin_intervals(monkeypatch, step_s=STEP_S)
    clock = FrozenClock()
    store, orchestrator, _key, version = build_world(
        tmp_data_dir, clock=clock)
    try:
        key, lease = _managed(store, orchestrator, version, "run-live-02-step", clock)
        (attempt,) = orchestrator.claim(key, lease.generation, "extract", 1)

        # A fresh heartbeat just before the lease would expire.
        clock.advance(STEP_S - 0.001)
        orchestrator.heartbeat_driver(lease)
        live = orchestrator.status(key)
        assert live.state == "running", live
        assert live.last_heartbeat_at is not None

        # The independent step deadline passes even though the heartbeat is fresh.
        clock.advance(0.002)
        blocked = orchestrator.status(key)
        assert (blocked.state, blocked.reason) == ("blocked", "step_deadline_passed"), (
            f"a fresh heartbeat hid a missed step deadline: {blocked}")
        assert blocked.active_attempts == 1, (
            "the attempt should still be active; the step deadline is the block, not a "
            "silent requeue")
        assert attempt.work_id
    finally:
        store.close()


def test_tc_live_orch_02_declared_wait_is_bounded_not_stalled(tmp_data_dir, monkeypatch) -> None:
    pin_intervals(monkeypatch)
    clock = FrozenClock()
    store, orchestrator, _key, version = build_world(
        tmp_data_dir, clock=clock)
    try:
        key, lease = _managed(store, orchestrator, version, "run-live-02-wait", clock)
        deadline = orchestrator.declare_wait(lease, "provider_retry", 10)

        waiting = orchestrator.status(key)
        assert waiting.state == "running", waiting
        assert waiting.reason is None
        assert waiting.wait_condition == "provider_retry"
        assert waiting.wait_deadline_at == deadline

        clock.advance(10 - 0.001)
        assert orchestrator.status(key).state == "running", (
            "a declared bounded wait was called stalled before its deadline")
        clock.advance(0.002)
        past = orchestrator.status(key)
        assert (past.state, past.reason) == ("blocked", "wait_deadline_passed"), past
        assert "resume" in past.available_actions
    finally:
        store.close()


def test_tc_live_orch_02_pickup_and_no_headway_expire_to_blocked(
    tmp_data_dir, monkeypatch,
) -> None:
    pin_intervals(monkeypatch)
    # Keep the owner live past the no-headway window, so the arm isolates no-headway from
    # owner expiry (the TTL boundary is the previous test's arm).
    monkeypatch.setenv("HARNESS_ORCH_DRIVER_TTL_S", "120")
    clock = FrozenClock()
    store, orchestrator, _key, version = build_world(
        tmp_data_dir, clock=clock)
    try:
        # Pickup: a queued run no worker claims.
        pickup_key = new_run(orchestrator, version, "run-live-02-pickup")
        assert issue(orchestrator, pickup_key, "start", "pickup-start", 0).accepted
        clock.advance(PICKUP_S - 0.001)
        assert orchestrator.status(pickup_key).state == "queued"
        clock.advance(0.002)
        pickup = orchestrator.status(pickup_key)
        assert (pickup.state, pickup.reason) == ("blocked", "no_worker_picked_up"), pickup
        assert orchestrator.reconcile(pickup_key).state == "blocked"

        # No headway: an owned run with no admitted work, step or wait.
        headway_key, _lease = _managed(
            store, orchestrator, version, "run-live-02-headway", clock)
        clock.advance(NO_HEADWAY_S - 0.001)
        assert orchestrator.status(headway_key).state == "running", (
            "a run still inside its no-headway window was called blocked")
        clock.advance(0.002)
        headway = orchestrator.status(headway_key)
        assert (headway.state, headway.reason) == ("blocked", "no_headway"), headway
    finally:
        store.close()


def test_tc_live_orch_02_unavailable_storage_fails_closed(tmp_data_dir, monkeypatch) -> None:
    pin_intervals(monkeypatch)
    clock = FrozenClock()
    store, orchestrator, _key, version = build_world(
        tmp_data_dir, clock=clock)
    try:
        key, _lease = _managed(
            store, orchestrator, version, "run-live-02-unavailable", clock)
        revision = orchestrator.status(key).revision
        with UnavailableStorage(orchestrator):
            unavailable = orchestrator.status(key)
            assert unavailable.state == "status_unavailable", unavailable
            assert unavailable.reason == "control_storage_unavailable"
            with pytest.raises(RunControlUnavailableError):
                orchestrator.claim(key, 1, "extract", 1)
            with pytest.raises(RunControlUnavailableError):
                orchestrator.authorize_release(key, "results", "rev-1")
            # The oracle's last row: every command from "Storage unavailable" makes no
            # transition claim. A mutation must fail closed, not invent a receipt.
            with pytest.raises(RunControlUnavailableError):
                orchestrator.command(key, "stop", "unavailable-stop", revision)
            with pytest.raises(RunControlUnavailableError):
                orchestrator.command(
                    key, "delete", "unavailable-delete", revision,
                    confirmation=delete_confirmation(key, revision))
        # The fault was a fault, not a state: the run is still running afterwards, with no
        # command receipt and no transition from the failed mutations.
        assert orchestrator.status(key).state == "running"
        assert rows(
            store, "SELECT COUNT(*) AS n FROM run_command WHERE command_id IN "
            "('unavailable-stop', 'unavailable-delete')")[0]["n"] == 0
        assert rows(
            store, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r",
            r=key.run_id)[0]["n"] == revision
    finally:
        store.close()
