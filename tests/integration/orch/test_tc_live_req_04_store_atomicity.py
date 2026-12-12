"""`TC-LIVE-REQ-04` (#982, TS-184) — `M-ORCH → M-STORE`, `CT-STORE-03`: a run's paired writes
are atomic on the real cohort SQLite file, and a crash between them leaves neither.

Test plan §4.8.1.5 (the real `Requires` pair) and §4.8.1.3's `CT-STORE-03` wording: *"A work
unit's result and its ledger status transition committed inside one `transaction()` are both
present or both absent after any crash."* Rung 2: the real `Orchestrator`, the real cohort
database, and a second connection opened **after** the failed write to read what survived.

The stimulus is a real SQLite `BEFORE` trigger that `RAISE(ABORT)`s on the second write of a
paired transaction. That is the only way to make the failure land *between* the two writes
without simulating the store: the first write executes inside the same real transaction and is
then rolled back when the abort propagates. A fake store would not prove this — it can model
"commit" and "rollback" as whatever the test says, which is exactly the property under test.

Three pairs, each a real shipped write path:

1. **Guarded intent and its receipt** (`Orchestrator.command`, `CT-ORCH-35`): the lifecycle
   transition is written first, the `run_command` receipt second. Abort the receipt insert;
   neither the receipt nor the lifecycle transition may survive, and a retry of the same
   command id is then accepted rather than replayed.
2. **The unit's ledger transition and its attempt bookkeeping** (`Orchestrator.complete` on a
   managed run): `work_unit` becomes `done`, the `run_attempt` closes, the run's active count
   drops. Abort the attempt close; the unit must still be `leased`, the attempt still `active`.
3. **A work unit's result and its ledger transition** (`ScoringWorker.persist`): the verdict
   row and `mark_done` share one transaction. Abort the `mark_done`; the verdict must be gone
   too. This is the clause's own example, through the shipped judge writer.

Each arm drops the trigger and repeats the write, so the failure is attributable to the
injected abort and the path is otherwise healthy.

Written ahead of implementation: no — #992/#993/#994 landed the run-control and fence surfaces
this case consumes, and the store's transaction has been atomic since #10/#11.
"""

from __future__ import annotations

import sqlite3

import pytest

from aeh.judge.results import ScoringResult
from aeh.judge.worker import ScoringWorker
from aeh.orch import Orchestrator, RunKey
from aeh.store import open_store
from tests.support.orch_run import ORCH_COHORT_ID, seed_run

pytestmark = [pytest.mark.integration]

_COHORT = ORCH_COHORT_ID
_SUBMISSION = "S1"
_CRITERIA = ({"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"},)


def _trigger(handle, name: str, table: str, event: str) -> None:
    """Install a real `RAISE(ABORT)` trigger on the cohort database."""
    with handle.transaction() as tx:
        tx.execute(
            f"CREATE TRIGGER {name} BEFORE {event} ON {table} "
            "BEGIN SELECT RAISE(ABORT, 'injected crash between the paired writes'); END"
        )


def _drop(handle, name: str) -> None:
    with handle.transaction() as tx:
        tx.execute(f"DROP TRIGGER {name}")


def _count(store, table: str, run_id: str) -> int:
    return int(store.cohort(_COHORT).query(
        f"SELECT COUNT(*) AS n FROM {table} WHERE run_id = :r", r=run_id)[0]["n"])


def _fresh(tmp_data_dir):
    """A second connection opened after the failed write: what a restarted process sees."""
    return open_store(tmp_data_dir)


def test_tc_live_req_04_command_receipt_and_lifecycle_intent_survive_together(
    tmp_data_dir,
) -> None:
    """Arm 1 (`CT-ORCH-35`): a crash between the lifecycle transition and the receipt leaves
    neither. Red if the receipt is written outside the transition's transaction (the reply
    precedes durability) or if a failed command id is later replayed as if it had succeeded."""
    store = open_store(tmp_data_dir)
    try:
        orch, run_id, _version = seed_run(
            store, submissions=(_SUBMISSION,), criteria=_CRITERIA, run_id="run-req-04-receipt")
        key = RunKey(_COHORT, run_id)
        handle = store.cohort(_COHORT)
        assert orch.status(key).revision == 0

        _trigger(handle, "fail_receipt", "run_command", "INSERT")
        with pytest.raises(sqlite3.IntegrityError, match="injected crash"):
            orch.command(key, "start", "cmd-req-04-start", 0)
    finally:
        store.close()

    peer = _fresh(tmp_data_dir)
    try:
        # Neither half of the pair survived the abort.
        assert _count(peer, "run_command", run_id) == 0, (
            "the command receipt survived a rollback of its lifecycle transition: the reply "
            "was not written inside the same transaction (CT-STORE-03, CT-ORCH-35)")
        assert _count(peer, "run_transition", run_id) == 0, (
            "the lifecycle transition survived a rollback of its receipt")
        lifecycle = peer.cohort(_COHORT).query(
            "SELECT COUNT(*) AS n FROM run_lifecycle WHERE run_id = :r", r=run_id)[0]["n"]
        assert int(lifecycle) == 0, "a lifecycle row survived the rolled-back Start"
        status = peer.cohort(_COHORT).query(
            "SELECT status FROM run WHERE run_id = :r", r=run_id)[0]["status"]
        assert status == "pending", f"the rolled-back Start moved the run row to {status!r}"
    finally:
        peer.close()

    # Drop the trigger and retry the same command id: the failed attempt recorded nothing, so
    # this is a first acceptance, not a replay of a phantom receipt.
    store = open_store(tmp_data_dir)
    try:
        orch = Orchestrator(store)
        key = RunKey(_COHORT, run_id)
        _drop(store.cohort(_COHORT), "fail_receipt")
        receipt = orch.command(key, "start", "cmd-req-04-start", 0)
        assert receipt.accepted and (receipt.state, receipt.revision) == ("queued", 1), receipt
        assert _count(store, "run_command", run_id) == 1
        assert _count(store, "run_transition", run_id) == 1
    finally:
        store.close()


def test_tc_live_req_04_unit_transition_and_attempt_bookkeeping_survive_together(
    tmp_data_dir,
) -> None:
    """Arm 2 (`CT-STORE-03` at the unit): a crash while closing the attempt rolls back the
    unit's `done` transition too. Red if the unit can read `done` while its attempt is still
    open (or the run's active count disagrees), which is a half-committed ledger."""
    store = open_store(tmp_data_dir)
    try:
        orch, run_id, _version = seed_run(
            store, submissions=(_SUBMISSION,), criteria=_CRITERIA, run_id="run-req-04-unit")
        key = RunKey(_COHORT, run_id)
        handle = store.cohort(_COHORT)
        assert orch.command(key, "start", "cmd-unit-start", 0).accepted
        lease = orch.acquire_driver(key, "owner-req-04")
        with orch.driving(lease):
            attempts = orch.claim(key, lease.generation, "extract", 1)
        assert len(attempts) == 1, "fixture: the claim returned no attempt"
        attempt = attempts[0]

        _trigger(handle, "fail_close_attempt", "run_attempt", "UPDATE")
        with pytest.raises(sqlite3.IntegrityError, match="injected crash"):
            orch.complete(attempt.work_id, attempt=attempt)
    finally:
        store.close()

    peer = _fresh(tmp_data_dir)
    try:
        unit = peer.cohort(_COHORT).query(
            "SELECT status FROM work_unit WHERE work_id = :w", w=attempt.work_id)[0]
        assert unit["status"] == "leased", (
            "the unit reads done while its attempt close rolled back: the result and its "
            "ledger transition did not commit together (CT-STORE-03)")
        opened = peer.cohort(_COHORT).query(
            "SELECT state FROM run_attempt WHERE attempt_token = :t",
            t=attempt.token)[0]
        assert opened["state"] == "active", opened
        assert Orchestrator(peer).status(key).active_attempts == 1, (
            "the rolled-back close still decremented the run's active attempts")
    finally:
        peer.close()

    # Healthy retry: the pair commits together once the abort is gone.
    store = open_store(tmp_data_dir)
    try:
        orch = Orchestrator(store)
        _drop(store.cohort(_COHORT), "fail_close_attempt")
        orch.complete(attempt.work_id, attempt=attempt)
        unit = store.cohort(_COHORT).query(
            "SELECT status FROM work_unit WHERE work_id = :w", w=attempt.work_id)[0]
        assert unit["status"] == "done", unit
        closed = store.cohort(_COHORT).query(
            "SELECT state FROM run_attempt WHERE attempt_token = :t", t=attempt.token)[0]
        assert closed["state"] == "done", closed
        assert Orchestrator(store).status(key).active_attempts == 0
    finally:
        store.close()


def test_tc_live_req_04_work_unit_result_and_ledger_transition_survive_together(
    tmp_data_dir,
) -> None:
    """Arm 3 (the clause's own example): the verdict row and `mark_done` are one transaction.
    Red if the verdict is committed while the unit is not marked done (or vice versa) after
    the crash, which is exactly the "result without its transition" the clause forbids."""
    store = open_store(tmp_data_dir)
    try:
        orch, run_id, _version = seed_run(
            store, submissions=(_SUBMISSION,), criteria=_CRITERIA, run_id="run-req-04-result")
        handle = store.cohort(_COHORT)
        orch.enumerate_units(run_id)
        # A score unit is not claimable until its extraction is done (Sweep 2's readiness
        # gate), so finish the extract unit first; the pair under test is then the score
        # unit's verdict and its `mark_done`, which the judge's shipped writer records in one
        # transaction — the clause's own "result and ledger status transition" example.
        extract = orch.lease("owner-req-04-result", "extract", 1)
        assert len(extract) == 1, "fixture: the ledger enumerated no extract unit"
        orch.complete(extract[0].work_id)
        units = orch.lease("owner-req-04-result", "score", 1)
        assert len(units) == 1, "fixture: the ledger enumerated no claimable score unit"
        unit = units[0]
        worker = ScoringWorker(store=store)
        result = ScoringResult(
            work_id=unit.work_id, judge_id="judge-req-04", band="B", band_ordinal=1,
            self_confidence=0.9, cited_spans=(), uncited=True,
            evidence_assessment="sufficient", evidence_sufficient=True,
            resolved_build="judge-build", attempts=1,
        )

        _trigger(handle, "fail_mark_done", "work_unit", "UPDATE")
        with pytest.raises(sqlite3.IntegrityError, match="injected crash"):
            worker.persist(unit, result)
    finally:
        store.close()

    peer = _fresh(tmp_data_dir)
    try:
        verdicts = peer.cohort(_COHORT).query(
            "SELECT COUNT(*) AS n FROM verdict WHERE work_id = :w", w=unit.work_id)[0]["n"]
        assert int(verdicts) == 0, (
            "the verdict survived a rollback of its unit transition: the result and its "
            "ledger status were not committed in one transaction (CT-STORE-03)")
        state = peer.cohort(_COHORT).query(
            "SELECT status FROM work_unit WHERE work_id = :w", w=unit.work_id)[0]["status"]
        assert state == "leased", state
    finally:
        peer.close()

    store = open_store(tmp_data_dir)
    try:
        _drop(store.cohort(_COHORT), "fail_mark_done")
        ScoringWorker(store=store).persist(unit, result)
        verdicts = store.cohort(_COHORT).query(
            "SELECT COUNT(*) AS n FROM verdict WHERE work_id = :w", w=unit.work_id)[0]["n"]
        assert int(verdicts) == 1, "the healthy retry did not record the verdict"
        state = store.cohort(_COHORT).query(
            "SELECT status FROM work_unit WHERE work_id = :w", w=unit.work_id)[0]["status"]
        assert state == "done", state
    finally:
        store.close()
