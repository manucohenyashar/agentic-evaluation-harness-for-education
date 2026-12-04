"""`TS-182` (issue #980) — `TC-LIVE-RES-02`: killing the local process at a command, release or
nonresponse barrier leaves an atomic commit or a recoverable pending state, never a partial one.

Test plan §4.8.1.6 (`FR-ORCH-50`, `FR-ORCH-51`, `FR-PIPE-24`, `FR-PIPE-26`), rung 3: a real
cohort SQLite file and the real command/release/worker transaction boundaries.

| Barrier | Oracle |
|---|---|
| intent commit | a failure writing the receipt rolls the lifecycle change back with it (neither survives); the committed intent and receipt survive a reopen together and replay to the same receipt |
| release protection | a release marker and a Delete arbitrate in one transaction: a failed marker write leaves the run deletable, a committed marker refuses the Delete `run_protected`, and after a winning Delete no release is emitted |
| nonresponse | the typed zero, the unit's `done` and its Tier-D audit survive together exactly once (owned by #996) |

**Written-ahead state.** The intent and release arms are green on `main`. The nonresponse arm is
#996 (open, PR #1029), so it is marked `writtenahead` and registered against #996. Grade
readiness is exercised by `TC-LIVE-PIPE-03`'s kill/fault arms (this case's sibling) and is
cross-referenced rather than duplicated here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import aeh.agg  # noqa: F401 — the full migration chain (CLAUDE.md)
import aeh.det  # noqa: F401
import aeh.extract  # noqa: F401
import aeh.grade  # noqa: F401
import aeh.ingest  # noqa: F401
import aeh.integ  # noqa: F401
import aeh.judge  # noqa: F401
import aeh.orch  # noqa: F401
import aeh.pkg  # noqa: F401
import aeh.review  # noqa: F401
import aeh.synth  # noqa: F401
from aeh.orch import Orchestrator, RunKey
from aeh.orch.errors import RunControlUnavailableError
from aeh.orch.run_control_statements import RUN_CONTROL_STATEMENTS, RUN_DELETION_STATEMENTS
from aeh.orch.run_control_types import delete_confirmation
from aeh.pipeline import run_command, run_status
from aeh.store import RunReleaseRefusedError, Statement, open_store
from tests.support.impl import require
from tests.support.live_amendment_runs import (
    build_run_without_enumeration,
    fresh_supervisor,
    replay_unbuilt_world,
    run_key,
    seed_confirmed_blank,
    start_without_wake,
    status_on_disk,
)
from tests.support.orch_run import ORCH_COHORT_ID, orch_cfg, seed_run

pytestmark = pytest.mark.integration

CRITERIA = ({"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"},)


def _stopped_run(tmp_path: Path) -> tuple[Any, tuple[str, str], str]:
    """A managed run in `stopped`: quiescent and deletable, with no grade or release yet."""
    store = open_store(tmp_path / "data")
    _orch, run_id, version = seed_run(store, submissions=("S1",), criteria=CRITERIA)
    key = (ORCH_COHORT_ID, run_id)
    status = run_status(store, key)
    assert run_command(store, key, "start", expected_revision=status.revision,
                       wake=False).accepted
    status = run_status(store, key)
    assert run_command(store, key, "stop", expected_revision=status.revision,
                       wake=False).accepted
    assert run_status(store, key).state == "stopped"
    return store, key, version


# --- TC-LIVE-RES-02, intent commit --------------------------------------------------------------


def test_tc_live_res_02_the_command_intent_and_receipt_commit_together(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """A failure writing the receipt rolls the lifecycle change back with it, and a committed
    intent survives a reopen with a receipt that replays exactly. Red if the reply precedes the
    durable write, if a partial intent survives, or if a replay returns a different receipt.
    """
    store = open_store(tmp_path / "data")
    try:
        _orch, run_id, _version = seed_run(store, submissions=("S1",), criteria=CRITERIA)
        key = (ORCH_COHORT_ID, run_id)
        status = run_status(store, key)
        real_insert = RUN_CONTROL_STATEMENTS["insert_receipt"]
        monkeypatch.setitem(
            RUN_CONTROL_STATEMENTS, "insert_receipt",
            Statement("INSERT INTO table_that_does_not_exist (x) VALUES (1)"))
        with pytest.raises(RunControlUnavailableError):
            run_command(store, key, "start", expected_revision=status.revision,
                        wake=False)
        monkeypatch.setitem(RUN_CONTROL_STATEMENTS, "insert_receipt", real_insert)

        assert run_status(store, key).state == "not_started", (
            "the lifecycle change survived although its receipt rolled back")
        assert not store.cohort(ORCH_COHORT_ID).query(
            "SELECT 1 FROM run_command WHERE run_id = :r", r=run_id), (
            "a receipt survived although its transaction rolled back")

        # The committed intent: both rows exist together.
        receipt = run_command(store, key, "start", expected_revision=status.revision,
                              wake=False)
        assert receipt.accepted and receipt.state == "queued", receipt
        store.close()
        store = open_store(tmp_path / "data")
        replayed = run_command(store, key, "start", command_id=receipt.command_id,
                               expected_revision=status.revision, wake=False)
        assert replayed == receipt, (replayed, receipt)
        assert run_status(store, key).state == "queued"
    finally:
        store.close()


# --- TC-LIVE-RES-02, release protection and Delete ----------------------------------------------


def test_tc_live_res_02_release_and_delete_arbitrate_one_winner(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """A release marker that fails to commit leaves the run deletable; a committed marker
    refuses the Delete `run_protected`; after a winning Delete no release is emitted and the
    tombstone stands. Red if a failed marker still protects, if a released run is deleted, or
    if output is emitted after deletion.
    """
    store, key, version = _stopped_run(tmp_path)
    try:
        orch = Orchestrator(store)
        real_marker = RUN_DELETION_STATEMENTS["insert_release_marker"]
        monkeypatch.setitem(
            RUN_DELETION_STATEMENTS, "insert_release_marker",
            Statement("INSERT INTO table_that_does_not_exist (x) VALUES (1)"))
        with pytest.raises(RunControlUnavailableError):
            orch.authorize_release(key, "results", "rev-1")
        monkeypatch.setitem(RUN_DELETION_STATEMENTS, "insert_release_marker", real_marker)
        assert not store.cohort(ORCH_COHORT_ID).query(
            "SELECT 1 FROM run_release WHERE run_id = :r", r=key[1]), (
            "a release marker survived although its transaction rolled back")
        # The failed marker leaves the run deletable: a confirmed Delete is accepted.
        status = run_status(store, key)
        deletable = orch.command(key, "delete", "delete-after-failed-marker",
                                 expected_revision=status.revision,
                                 confirmation=delete_confirmation(RunKey(*key),
                                                                 status.revision))
        assert deletable.outcome == "accepted", deletable
        assert deletable.state == "deleted", deletable.state

        # A committed marker refuses the Delete.
        released_key = (ORCH_COHORT_ID, Orchestrator(store).create_run(
            ORCH_COHORT_ID, version, orch_cfg()))
        status = run_status(store, released_key)
        run_command(store, released_key, "start", expected_revision=status.revision,
                    wake=False)
        status = run_status(store, released_key)
        run_command(store, released_key, "stop", expected_revision=status.revision,
                    wake=False)
        assert orch.authorize_release(released_key, "results", "rev-1") is True
        status = run_status(store, released_key)
        refused = orch.command(released_key, "delete", "delete-released",
                               expected_revision=status.revision,
                               confirmation=delete_confirmation(RunKey(*released_key),
                                                               status.revision))
        assert refused.outcome == "refused", refused
        assert refused.reason == "run_protected", refused.reason

        # A third, unreleased run: the Delete wins, and no output may leave afterwards.
        run_id = Orchestrator(store).create_run(ORCH_COHORT_ID, version, orch_cfg())
        deleted_key = (ORCH_COHORT_ID, run_id)
        status = run_status(store, deleted_key)
        run_command(store, deleted_key, "start", expected_revision=status.revision,
                    wake=False)
        status = run_status(store, deleted_key)
        run_command(store, deleted_key, "stop", expected_revision=status.revision,
                    wake=False)
        status = run_status(store, deleted_key)
        accepted = orch.command(deleted_key, "delete", "delete-winner",
                                expected_revision=status.revision,
                                confirmation=delete_confirmation(RunKey(*deleted_key),
                                                                status.revision))
        assert accepted.outcome == "accepted", accepted
        assert accepted.state == "deleted", accepted.state
        with pytest.raises(RunReleaseRefusedError):
            orch.authorize_release(deleted_key, "results", "rev-after-delete")
        assert run_status(store, deleted_key).state == "deleted"
        assert not store.cohort(ORCH_COHORT_ID).query(
            "SELECT 1 FROM run_release WHERE run_id = :r", r=run_id), (
            "a release was recorded after the run was deleted")
    finally:
        store.close()


# --- TC-LIVE-RES-02, nonresponse ----------------------------------------------------------------


@pytest.mark.writtenahead
def test_tc_live_res_02_nonresponse_score_completion_and_audit_commit_atomically(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """The typed zero, the nonresponse unit's completion and its Tier-D audit exist together,
    exactly once, after a fresh process reads the run. Red if a partial commit leaves a score
    without its completion (or the reverse), or if the audit is missing or duplicated.
    """
    require("aeh.det", "NonresponseWorker", issue="#996")
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = replay_unbuilt_world(tmp_path, monkeypatch)
    build_run_without_enumeration(world)
    blank_sid = world.sid_of(1)
    seed_confirmed_blank(world, blank_sid)
    start_without_wake(world)

    fresh_supervisor(tmp_path / "data").reconcile_once()
    final = status_on_disk(tmp_path / "data", run_key(world))
    assert final.state == "results_ready", (final.state, final.reason_text)

    units = world.handle.query(
        "SELECT stage, status FROM work_unit WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id IN ('C1', 'C2')", r=world.run_id, s=blank_sid)
    assert {row["stage"] for row in units} == {"nonresponse"}, units
    assert all(row["status"] == "done" for row in units), units
    scores = world.handle.query(
        "SELECT criterion_id, points, score_kind FROM criterion_score "
        "WHERE run_id = :r AND submission_id = :s AND criterion_id IN ('C1', 'C2') "
        "ORDER BY criterion_id", r=world.run_id, s=blank_sid)
    assert [row["criterion_id"] for row in scores] == ["C1", "C2"], scores
    assert all(row["score_kind"] == "confirmed_blank" for row in scores), scores

    audits = world.store.durable().query(
        "SELECT audit_record_id, criterion_id, final_points, decided_by FROM audit_record "
        "WHERE run_id = :r AND submission_id = :s AND criterion_id IN ('C1', 'C2') "
        "ORDER BY criterion_id", r=world.run_id, s=blank_sid)
    assert [row["criterion_id"] for row in audits] == ["C1", "C2"], audits
    assert len({row["audit_record_id"] for row in audits}) == 2, audits
    assert all(float(row["final_points"]) == 0.0 for row in audits), audits
    assert all(row["decided_by"] for row in audits), audits
