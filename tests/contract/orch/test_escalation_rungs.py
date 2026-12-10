"""Escalation moves rung by rung (owner decision 2026-12-09; FR-AGG-08, FR-ORCH-10,
CT-ORCH-08): a cell that widened once can widen again.

The earlier enqueue treated *any* escalation-origin unit as "this pair is already
escalated", so a three-judge panel that still disagreed could never reach five even
when the run had the seats for it. Each target rung now owns a content-addressed
request: replaying the same rung is a no-op, while the next rung writes the units it
needs. The per-cell budget and breaker accounting are unchanged.

Isolation: rung 2 — real store, real package, the real ledger enqueue path, no model
call (completion is recorded at the ledger boundary).
"""

from __future__ import annotations

import pytest

from aeh.store import open_store
from tests.support.orch_run import ORCH_COHORT_ID, seed_run

pytestmark = [pytest.mark.contract]

_CRITERION = {"criterion_id": "C1", "kind": "open", "scoring_model": "atomic",
              "band_count": 2}


def _units(store, run_id):
    return store.cohort(ORCH_COHORT_ID).query(
        "SELECT work_id, judge_id, origin FROM work_unit WHERE run_id = :r AND "
        "stage = 'score' ORDER BY work_id", r=run_id)


def test_a_cell_widens_to_three_then_five_and_replays_are_no_ops(
        tmp_data_dir, monkeypatch) -> None:
    monkeypatch.setenv("HARNESS_ORCH_CRITERION_BREAKER_MIN_N", "20")
    store = open_store(tmp_data_dir)
    try:
        orchestrator, run_id, _version = seed_run(
            store, submissions=("SYN-001",), criteria=(_CRITERION,),
            run_id="run-rung-ladder")
        orchestrator.enumerate_units(run_id)
        orchestrator.start(run_id)

        pair = (run_id, "SYN-001", "C1")

        def enqueue():
            with store.cohort(ORCH_COHORT_ID).transaction() as tx:
                (report,) = orchestrator.enqueue_escalation(tx, pair)
            return report

        base = _units(store, run_id)
        assert len(base) == 1, base
        # The aggregate hook runs only after the base panel has answered; a rung is bought
        # on its verdicts, never while the panel that would produce them is still running.
        for row in base:
            orchestrator.complete(row["work_id"])
        first = enqueue()
        assert first.decision == "admitted" and first.units_inserted == 2, first
        assert len(_units(store, run_id)) == 3

        # The same rung again is the same request: nothing is bought twice.
        replay = enqueue()
        assert replay.decision == "admitted" and replay.units_inserted == 0, replay
        assert len(_units(store, run_id)) == 3

        # The widened panel answers and still does not settle: the next rung widens.
        for row in _units(store, run_id):
            orchestrator.complete(row["work_id"])
        second = enqueue()
        assert second.decision == "admitted" and second.units_inserted == 2, second
        assert len(_units(store, run_id)) == 5
        assert len({row["judge_id"] for row in _units(store, run_id)}) == 5
    finally:
        store.close()
