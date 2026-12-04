"""`TC-LIVE-ORCH-C-37` — `CT-ORCH-37` (state): a stale attempt, an expired owner and a write
from another cohort leave the run's stored outputs unmodified.

Oracle (§4.8.1.3, row C-37): compare the run's **typed state** — its units, attempts,
lifecycle, scores, grades and the command/transition audit — before and after each refused
mutation. The stale arm reuses the *same work id* as the live attempt, so a fence that only
checks the work id would mark the unit `done` and fail the differential.

The readiness arm is the `FR-ORCH-49` half the plan names explicitly: `commit_results_ready`
from an authority that does not own the run must leave `result_revision` unset.

Rung 2: real `Orchestrator`, real cohort SQLite, injected `FrozenClock`. The second cohort
is a real cohort file, not a fabricated authority.
"""

from __future__ import annotations

import pytest

from aeh.orch import RunKey, StaleAttemptError
from aeh.store import open_store
from tests.contract.orch._live_orch import build, cfg_for, typed_state
from tests.support.clock import FrozenClock
from tests.support.grade_vocabulary import write_criterion_scores
from tests.support.orch_run import ORCH_COHORT_ID, seed_cohort

pytestmark = [pytest.mark.contract]

_SUBMISSION = "SYN-001"


def _live_attempt(orch, key, owner: str):
    """Claim one extract unit for the run under a fresh driver generation."""
    lease = orch.acquire_driver(key, owner)
    (attempt,) = orch.claim(key, lease.generation, "extract", 1)
    return lease, attempt


def test_tc_live_orch_c37_stale_expired_and_foreign_writes_leave_outputs_unmodified(
    tmp_data_dir, monkeypatch,
):
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    # Pin the ownership intervals so an ambient value cannot move the expiry under the case.
    monkeypatch.setenv("HARNESS_ORCH_DRIVER_TTL_S", "20")
    monkeypatch.setenv("HARNESS_ORCH_DRIVER_HEARTBEAT_S", "5")
    clock = FrozenClock()
    store = open_store(tmp_data_dir)
    try:
        orch, key, version = build(store, clock=clock, run_id="run-live-c37")
        assert orch.command(key, "start", "c37-start", 0).accepted
        _lease_a, attempt_a = _live_attempt(orch, key, "driver-a")

        # Commit a payload row the stale/foreign writers could overwrite: the differential is
        # meaningful only if there is committed output to protect.
        write_criterion_scores(
            store.cohort(ORCH_COHORT_ID), [(_SUBMISSION, "C1", "B1", 1.0, "provisional")])

        # Supersede generation 1 with a stop + reconcile + resume + fresh claim. Attempt A is
        # now revoked and its token stale; the unit is leased again under attempt B, SAME work id.
        status = orch.status(key)
        assert orch.command(key, "stop", "c37-stop", status.revision).accepted
        stopped = orch.reconcile(key)
        assert stopped.state == "stopped", stopped
        assert orch.command(key, "resume", "c37-resume", stopped.revision).accepted
        _lease_b, attempt_b = _live_attempt(orch, key, "driver-b")
        assert attempt_b.work_id == attempt_a.work_id, (
            "fixture: the stale attempt must name the same unit the live attempt holds")

        before = typed_state(store, ORCH_COHORT_ID, key.run_id)

        # (1) Stale attempt: the same work id, an old generation/token. Only a work-id check
        # would let this land; the fence must refuse and write nothing.
        with pytest.raises(StaleAttemptError):
            orch.complete(attempt_a.work_id, attempt=attempt_a)
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == before, (
            "a stale attempt mutated the run's typed state (CT-ORCH-37)")

        # (2) Expired owner: attempt B was live; pass its lease TTL, then report its result.
        clock.advance(25)
        assert orch.status(key).state == "interrupted"
        with pytest.raises(StaleAttemptError):
            orch.complete(attempt_b.work_id, attempt=attempt_b)
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == before, (
            "an expired owner mutated the run's typed state (CT-ORCH-37)")

        # (3) Another cohort writes: bind a real attempt of a real run in a second cohort, then
        # try to complete run A's unit and to commit run A's readiness under that authority.
        other_cohort = "c-other-c37"
        seed_cohort(store, ("SYN-OTHER",), cohort_id=other_cohort)
        orch.create_run(other_cohort, version, cfg_for(other_cohort), run_id="run-other-c37")
        other_key = RunKey(other_cohort, "run-other-c37")
        assert orch.command(other_key, "start", "c37-other-start", 0).accepted
        _other_lease, attempt_c = _live_attempt(orch, other_key, "driver-other")

        with orch.attempting(attempt_c):
            with pytest.raises(StaleAttemptError):
                orch.complete(attempt_b.work_id)
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == before, (
            "a foreign cohort's authority mutated run A's typed state (CT-ORCH-37)")

        with orch.attempting(attempt_c):
            with pytest.raises(StaleAttemptError):
                with store.cohort(ORCH_COHORT_ID).transaction() as tx:
                    orch.commit_results_ready(tx, key.run_id, "rev-foreign")
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == before, (
            "a foreign authority committed run A's grade readiness (CT-ORCH-37)")

        # Readiness under a superseded authority OF THIS RUN: `current_authority(run_id)`
        # resolves the bound attempt, so the generation fence (not a missing authority) is
        # what must refuse. An implementation that ignored the generation would set the
        # result revision and fail the differential.
        with orch.attempting(attempt_a):
            with pytest.raises(StaleAttemptError):
                with store.cohort(ORCH_COHORT_ID).transaction() as tx:
                    orch.commit_results_ready(tx, key.run_id, "rev-stale")
        assert typed_state(store, ORCH_COHORT_ID, key.run_id) == before, (
            "a superseded same-run authority committed grade readiness (CT-ORCH-37)")

        lifecycle = store.cohort(ORCH_COHORT_ID).query(
            "SELECT result_revision, state FROM run_lifecycle WHERE run_id = :r",
            r=key.run_id)[0]
        assert lifecycle["result_revision"] is None, (
            "grade readiness was recorded by a writer that does not own the run")
        assert lifecycle["state"] != "results_ready", lifecycle["state"]
    finally:
        store.close()
