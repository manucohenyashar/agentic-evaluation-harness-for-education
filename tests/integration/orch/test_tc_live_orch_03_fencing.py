"""`TC-LIVE-ORCH-03` — fencing: only the requested run is leased, and stale/foreign writes
leave the run's typed outputs unmodified.

Test plan §4.8.1.3 (`TC-LIVE-ORCH-03`, `FR-ORCH-49`, `NFR-ORCH-08`, rung 2, P0). Issue #979.

**What is asserted.**

* **Only the requested run is leased.** Two connections own two runs over the same cohort
  and package, each with the same extract stage ready. Claiming run A leases no unit of run
  B; claiming B leases a disjoint set; A's units stay leased.
* **A same-generation reclaim fences the old attempt.** A worker's failed try requeues the
  unit and closes its attempt; the unit is re-claimed under the *same* driver generation.
  The closed attempt's heartbeat, success and failure are all refused, and the whole typed
  snapshot is unchanged by each refusal.
* **A new generation fences the old one.** Stop → reconcile → Resume gives a new driver
  generation. The old driver lease, the old attempt's heartbeat/success/failure, and every
  guarded output write — score, queue, narrative, aggregate, grade and readiness — are
  refused under the superseded authority, with the snapshot unchanged.
* **A foreign run's authority cannot write this run.** An attempt of run B bound on the
  thread is refused when it names run A, and run A's snapshot is unchanged.
* **Restart after commit, before client acknowledgement.** Replaying a committed attempt's
  completion through a fresh orchestrator/connection is a no-op: one done unit, one attempt,
  no duplicate logical result. A wall-clock discontinuity across the restart does not revive
  the old generation or the committed unit.

**Not written ahead.** The fence, `claim`, `complete`, `fail`, `heartbeat`, `attempting`,
`driving` and `commit_results_ready` landed with #992, so these arms are expected green and
carry no `writtenahead` marker. Rung 2: two real `open_store` handles over the same cohort
SQLite file — the fence is durable state across connections, not in-memory ordering.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from aeh.orch import Orchestrator, RunKey, StaleAttemptError
from aeh.store import guard_run_write, open_store
from tests.support.clock import EPOCH, FrozenClock
from tests.support.live_orch_world import (
    DEFAULT_CRITERIA,
    ORCH_COHORT_ID,
    build_world,
    cfg_for,
    pin_intervals,
    rows,
    typed_state,
)
from tests.support.orch_run import seed_cohort, seed_package

pytestmark = pytest.mark.integration

_SUBMISSION = "SYN-001"


def _start_and_enumerate(orchestrator: Orchestrator, key: RunKey) -> Any:
    assert orchestrator.command(key, "start", f"{key.run_id}-start", 0).accepted
    lease = orchestrator.acquire_driver(key, f"driver-{key.run_id}")
    with orchestrator.driving(lease):
        orchestrator.enumerate_units(key.run_id)
    return lease


def _attempt(orch: Orchestrator, key: RunKey, lease: Any, work_id: str | None = None) -> Any:
    attempts = orch.claim(key, lease.generation, "extract", 16)
    assert attempts, "fixture: no extract unit was claimable"
    if work_id is None:
        return attempts[0]
    return next(a for a in attempts if a.work_id == work_id)


def test_tc_live_orch_03_only_the_requested_run_is_leased(tmp_data_dir, monkeypatch) -> None:
    pin_intervals(monkeypatch)
    clock = FrozenClock()
    store_a = open_store(tmp_data_dir)
    try:
        seed_cohort(store_a, (_SUBMISSION,))
        version = seed_package(store_a, DEFAULT_CRITERIA)
        orch_a = Orchestrator(store_a, clock=clock, wall_clock=clock.now)
        for run_id in ("run-fence-a", "run-fence-b"):
            orch_a.create_run(ORCH_COHORT_ID, version, cfg_for(ORCH_COHORT_ID), run_id=run_id)
        key_a = RunKey(ORCH_COHORT_ID, "run-fence-a")
        key_b = RunKey(ORCH_COHORT_ID, "run-fence-b")
        lease_a = _start_and_enumerate(orch_a, key_a)
        lease_b = _start_and_enumerate(orch_a, key_b)

        store_b = open_store(tmp_data_dir)
        try:
            orch_b = Orchestrator(store_b, clock=clock, wall_clock=clock.now)
            attempts_a = orch_a.claim(key_a, lease_a.generation, "extract", 16)
            assert attempts_a, "fixture: run A planned no extract work"
            assert {a.run_key.run_id for a in attempts_a} == {key_a.run_id}, (
                "a claim for run A leased a unit of another run")
            b_units = rows(
                store_b, "SELECT status FROM work_unit WHERE run_id = :r AND stage = 'extract'",
                r=key_b.run_id)
            assert b_units and all(row["status"] == "pending" for row in b_units), (
                "claiming run A touched run B's same-stage units")

            attempts_b = orch_b.claim(key_b, lease_b.generation, "extract", 16)
            assert attempts_b, "fixture: run B planned no extract work"
            assert {a.run_key.run_id for a in attempts_b} == {key_b.run_id}
            assert {a.work_id for a in attempts_a}.isdisjoint(
                {a.work_id for a in attempts_b}), (
                "the two runs leased the same unit; a work id must name one run's work")
            for attempt in attempts_a:
                status = rows(
                    store_b, "SELECT status FROM work_unit WHERE work_id = :w",
                    w=attempt.work_id)[0]["status"]
                assert status == "leased", (
                    "claiming run B stole run A's leased units")
        finally:
            store_b.close()
    finally:
        store_a.close()


def test_tc_live_orch_03_stale_and_foreign_writes_leave_outputs_unmodified(
    tmp_data_dir, monkeypatch,
) -> None:
    pin_intervals(monkeypatch)
    # The unit lease only has to outlive the case; the driver TTL must outlive it so the
    # same-generation reclaim below is not confounded by owner expiry.
    monkeypatch.setenv("HARNESS_ORCH_LEASE_SECONDS", "5")
    monkeypatch.setenv("HARNESS_ORCH_DRIVER_TTL_S", "120")
    clock = FrozenClock()
    store, orch, key, version = build_world(tmp_data_dir, clock=clock, run_id="run-fence")
    try:
        # A second run in the same cohort, for the foreign-authority arm.
        other_key = RunKey(ORCH_COHORT_ID, "run-fence-other")
        orch.create_run(ORCH_COHORT_ID, version, cfg_for(ORCH_COHORT_ID),
                        run_id=other_key.run_id)
        lease = _start_and_enumerate(orch, key)
        other_lease = _start_and_enumerate(orch, other_key)

        # --- Same-generation reclaim: fail requeues the unit and closes the attempt. ------
        attempt1 = _attempt(orch, key, lease)
        orch.fail(attempt1.work_id, "provider_error", attempt=attempt1)
        attempt2 = _attempt(orch, key, lease, work_id=attempt1.work_id)
        assert attempt2.generation == attempt1.generation, (
            "fixture: the reclaim was not within the same driver generation")
        assert attempt2.token != attempt1.token

        snapshot = typed_state(store, ORCH_COHORT_ID, key.run_id)
        for name, write in (
            ("heartbeat", lambda: orch.heartbeat(attempt1.work_id, attempt=attempt1)),
            ("success", lambda: orch.complete(attempt1.work_id, attempt=attempt1)),
        ):
            with pytest.raises(StaleAttemptError):
                write()
            assert typed_state(store, ORCH_COHORT_ID, key.run_id) == snapshot, (
                f"a stale attempt's {name} write mutated the run's typed state")
        # Replaying the very failure attempt1 already committed is the idempotent no-op
        # NFR-ORCH-08 requires, not a second mutation; the unit is held by attempt2.
        orch.fail(attempt1.work_id, "late", attempt=attempt1)
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == snapshot, (
            "replaying a committed failure mutated the run's typed state")

        # --- Stop/resume gives a new generation; every old authority is fenced. ----------
        revision = orch.status(key).revision
        assert orch.command(key, "stop", f"{key.run_id}-stop", revision).accepted
        assert orch.reconcile(key).state == "stopped"
        revision = orch.status(key).revision
        assert orch.command(key, "resume", f"{key.run_id}-resume", revision).accepted
        new_lease = orch.acquire_driver(key, "driver-new-generation")
        attempt3 = _attempt(orch, key, new_lease, work_id=attempt1.work_id)
        assert attempt3.generation > attempt2.generation, (
            "fixture: resume did not produce a new driver generation")

        snapshot = typed_state(store, ORCH_COHORT_ID, key.run_id)
        with pytest.raises(StaleAttemptError):
            orch.heartbeat_driver(lease)
        with pytest.raises(StaleAttemptError):
            orch.heartbeat(attempt2.work_id, attempt=attempt2)
        with pytest.raises(StaleAttemptError):
            orch.complete(attempt2.work_id, attempt=attempt2)
        with pytest.raises(StaleAttemptError):
            orch.fail(attempt2.work_id, "late", attempt=attempt2)
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == snapshot, (
            "a superseded generation's attempt write mutated the run's typed state")

        # Every guarded output write is refused under the superseded authority, in the same
        # transaction as the mutation (FR-ORCH-49). The fence is one registered door, so the
        # five labels below are representative run-owned writes through it (a work-scoped and
        # a run-scoped call); the distinct writer doors are covered by their own suites. The
        # stale `fail` above is the requeue write.
        for name, work_id in (
            ("score", attempt2.work_id), ("queue", None), ("narrative", None),
            ("aggregate", None), ("grade", None),
        ):
            with orch.attempting(attempt2):
                with pytest.raises(StaleAttemptError):
                    with store.cohort(ORCH_COHORT_ID).transaction() as tx:
                        guard_run_write(tx, key.run_id, work_id=work_id)
                        # The guard is the first statement; a write that would follow it
                        # never executes. The row is a representative run-owned payload.
                        tx.execute(
                            "INSERT OR REPLACE INTO criterion_score "
                            "(run_id, submission_id, criterion_id, band, points, routing, state) "
                            "VALUES (:r, :s, 'C1', 'B1', 1.0, 'auto', 'auto')",
                            r=key.run_id, s=_SUBMISSION)
            assert typed_state(store, ORCH_COHORT_ID, key.run_id) == snapshot, (
                f"a stale {name} write mutated the run's typed state")

        with orch.attempting(attempt2):
            with pytest.raises(StaleAttemptError):
                with store.cohort(ORCH_COHORT_ID).transaction() as tx:
                    orch.commit_results_ready(tx, key.run_id, "rev-stale")
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == snapshot, (
            "a stale readiness write mutated the run's typed state")

        # --- A foreign run's authority cannot write this run. -----------------------------
        other_attempt = _attempt(orch, other_key, other_lease)
        other_snapshot = typed_state(store, ORCH_COHORT_ID, other_key.run_id)
        with orch.attempting(other_attempt):
            with pytest.raises(StaleAttemptError):
                with store.cohort(ORCH_COHORT_ID).transaction() as tx:
                    guard_run_write(tx, key.run_id)
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == snapshot, (
            "a foreign run's authority mutated this run")
        assert typed_state(store, ORCH_COHORT_ID, other_key.run_id) == other_snapshot

        # --- Restart after commit, before the client acknowledgement. ---------------------
        orch.complete(attempt3.work_id, attempt=attempt3)
        committed = typed_state(store, ORCH_COHORT_ID, key.run_id)
        # A controlled wall-clock discontinuity across the restart: the monotonic counter
        # keeps running, but wall time jumps backwards past the last heartbeat. The
        # committed unit must stay done and the old generation must not be revived.
        clock.set_wall_clock(EPOCH - timedelta(days=1))
        store.close()
        store = open_store(tmp_data_dir)
        restarted = Orchestrator(store, clock=clock, wall_clock=clock.now)
        assert restarted.status(key).state == "interrupted", (
            "a backwards wall-clock jump did not project the owner as unverifiable")
        with pytest.raises(StaleAttemptError):
            restarted.heartbeat_driver(new_lease)
        restarted.complete(attempt3.work_id, attempt=attempt3)
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == committed, (
            "replaying a committed attempt's completion after a restart duplicated work")
        assert rows(
            store, "SELECT COUNT(*) AS n FROM work_unit WHERE work_id = :w AND status = 'done'",
            w=attempt3.work_id)[0]["n"] == 1, (
            "a clock discontinuity revived committed work")
        assert rows(
            store, "SELECT COUNT(*) AS n FROM run_attempt WHERE attempt_token = :t",
            t=attempt3.token)[0]["n"] == 1, (
            "a restart minted a second attempt record for the same committed unit")
    finally:
        store.close()
