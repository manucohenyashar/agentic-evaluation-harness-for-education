"""`TC-LIVE-ORCH-04` — release protection and deletion arbitration.

Test plan §4.8.1.3 (`TC-LIVE-ORCH-04`, `FR-ORCH-50/51`, rung 2–3, P0). Issue #979.

**What is asserted.**

* **Both orders on two real handles.** Release first: the marker is durable and a Delete
  from the other connection is refused `run_protected` with no tombstone. Delete first: the
  tombstone commits, the other handle sees `deleted`, a release is refused `run_deleted`, and
  the run's disposable rows — including a provisional grade's bytes — are gone while its
  neighbour survives.
* **Every protection kind.** An export marker, a finalized grade and a validation-promotion
  marker each protect the run; a retry of the promotion finds the marker already recorded and
  still refuses the Delete. A holdback-only results read (no affected grade) records no
  release, so the run stays deletable.
* **Legacy history.** An unmanaged run that already holds a grade is protected by that
  unknown delivery history; adoption by Start marks the same legacy release and the run stays
  undeletable.
* **Refusals.** Active, unconfirmed and stale Deletes are named refusals with no tombstone.
* **No resurrection.** After deletion, status is `deleted`, claims are fenced, releases are
  refused, and the tombstone is the minimal content-free record. An exact Delete replay
  returns its receipt; the deleted id cannot be reused, while a fresh run takes a new identity.

**Not written ahead.** Release protection and deletion landed with #993, so these arms are
expected green and carry no `writtenahead` marker. Rung 2: two real `open_store` handles over
the same cohort SQLite file; the arbitration is durable state across connections.
"""

from __future__ import annotations

import pytest

from aeh.grade.results import run_grade_records
from aeh.orch import (
    Orchestrator, RunKey, StaleAttemptError, WorkLedgerError, delete_confirmation,
)
from aeh.store import RunReleaseRefusedError, open_store
from tests.support.clock import FrozenClock
from tests.support.live_orch_world import (
    ORCH_COHORT_ID,
    build_world,
    cfg_for,
    issue,
    new_run,
    rows,
)

pytestmark = pytest.mark.integration

_SUBMISSION = "SYN-001"
_TOMBSTONE_KEYS = {
    "run_id", "command_id", "payload_digest", "revision", "actor_context", "deleted_at",
}


def _stopped(orchestrator: Orchestrator, key: RunKey) -> int:
    """Start then Stop: a quiescent state Delete may be considered from."""
    assert issue(orchestrator, key, "start", f"{key.run_id}-start", 0).accepted
    assert issue(orchestrator, key, "stop", f"{key.run_id}-stop", 1).accepted
    status = orchestrator.status(key)
    assert status.state == "stopped", status
    return status.revision


def _delete(orchestrator: Orchestrator, key: RunKey, command_id: str, revision: int) -> Any:
    return orchestrator.command(
        key, "delete", command_id, revision,
        confirmation=delete_confirmation(key, revision))


def _seed_grade(store, run_id: str, version: str, state: str = "provisional") -> None:
    """A grade's bytes, the disposable output Delete must remove (FR-ORCH-50).

    Written directly in the shipped table shape, disclosed: this is fixture seeding of a row
    M-GRADE would own, not a production write path, and the case is about the deletion's
    write set and protection, not about how the grade was computed.
    """
    with store.cohort(ORCH_COHORT_ID).transaction() as tx:
        tx.execute(
            "INSERT INTO submission_grade (run_id, submission_id, revision, is_current, "
            "state, computed_at, package_version_id) VALUES (:r, :s, 0, 1, :st, "
            "'2026-01-01T00:00:00+00:00', :v)",
            r=run_id, s=_SUBMISSION, st=state, v=version)


def _release_count(store, run_id: str) -> int:
    return rows(
        store, "SELECT COUNT(*) AS n FROM run_release WHERE run_id = :r",
        r=run_id)[0]["n"]


def test_tc_live_orch_04_release_and_delete_arbitrate_in_both_orders(
    tmp_data_dir, monkeypatch,
) -> None:
    clock = FrozenClock()
    store_a, orch_a, key, version = build_world(
        tmp_data_dir, clock=clock, run_id="run-live-04-orders")
    try:
        store_b = open_store(tmp_data_dir)
        try:
            orch_b = Orchestrator(store_b, clock=clock, wall_clock=clock.now)
            revision = _stopped(orch_a, key)

            # --- Ordering 1: release wins. Recorded on A, Delete attempted on B. ----------
            assert orch_a.authorize_release(
                key, "results", "rev-1", kind="release") is True
            refused = _delete(orch_b, key, "delete-after-release", revision)
            assert (refused.outcome, refused.reason) == ("refused", "run_protected"), refused
            assert rows(
                store_b, "SELECT COUNT(*) AS n FROM run_tombstone WHERE run_id = :r",
                r=key.run_id)[0]["n"] == 0, "a protected Delete left a tombstone"
            assert orch_b.status(key).state == "stopped", "a protected Delete moved the run"
            assert orch_a.authorize_release(key, "results", "rev-1") is False, (
                "the first release marker was not durable: a repeat re-recorded it")
            assert _release_count(store_b, key.run_id) == 1, (
                "the release marker written on one connection is not visible on the other")

            # --- Ordering 2: Delete wins. Accepted on B, release attempted on A. ----------
            delete_key = RunKey(ORCH_COHORT_ID, "run-live-04-delete")
            orch_a.create_run(
                ORCH_COHORT_ID, version, cfg_for(ORCH_COHORT_ID),
                run_id=delete_key.run_id)
            revision = _stopped(orch_a, delete_key)
            _seed_grade(store_a, delete_key.run_id, version)
            accepted = _delete(orch_b, delete_key, "delete-wins", revision)
            assert accepted.accepted and (accepted.state, accepted.revision) == (
                "deleted", revision + 1), accepted

            assert orch_a.status(delete_key).state == "deleted", (
                "the deletion committed on handle B is not visible on handle A")
            with pytest.raises(RunReleaseRefusedError) as refusal:
                orch_a.authorize_release(delete_key, "results", "rev-1")
            assert refusal.value.reason == "run_deleted", refusal.value

            for table in ("submission_grade", "criterion_score", "work_unit", "run_lifecycle",
                          "run_manifest", "run_manifest_member", "run_command"):
                assert rows(
                    store_a, f"SELECT COUNT(*) AS n FROM {table} WHERE run_id = :r",
                    r=delete_key.run_id)[0]["n"] == 0, (
                    f"deletion left {table} rows for the deleted run")
            assert rows(
                store_a, "SELECT COUNT(*) AS n FROM run WHERE run_id = :r",
                r=delete_key.run_id)[0]["n"] == 0
            assert _release_count(store_a, delete_key.run_id) == 0
            tombstone = rows(
                store_a, "SELECT * FROM run_tombstone WHERE run_id = :r",
                r=delete_key.run_id)
            assert len(tombstone) == 1, "the successful deletion left no tombstone"
            assert set(tombstone[0].keys()) == _TOMBSTONE_KEYS, (
                "the tombstone carries more than the minimal, content-free record")

            # The neighbour run survives with its lifecycle and its release marker.
            assert rows(
                store_a, "SELECT COUNT(*) AS n FROM run WHERE run_id = :r",
                r=key.run_id)[0]["n"] == 1, "deleting one run removed its neighbour"
            assert rows(
                store_a, "SELECT COUNT(*) AS n FROM run_lifecycle WHERE run_id = :r",
                r=key.run_id)[0]["n"] == 1
            assert _release_count(store_a, key.run_id) == 1, (
                "deleting one run removed its neighbour's release protection")
        finally:
            store_b.close()
    finally:
        store_a.close()


def test_tc_live_orch_04_refuses_active_unconfirmed_and_stale_deletes(
    tmp_data_dir, monkeypatch,
) -> None:
    clock = FrozenClock()
    store, orch, key, _version = build_world(tmp_data_dir, clock=clock, run_id="run-live-04-refusals")
    try:
        # Active: a running run cannot be deleted.
        assert issue(orch, key, "start", "refuse-start", 0).accepted
        lease = orch.acquire_driver(key, "driver-refuse")
        revision = orch.status(key).revision
        active = _delete(orch, key, "delete-active", revision)
        assert (active.outcome, active.reason) == ("refused", "run_active"), active

        # Unconfirmed: a quiescent run still needs the confirmation.
        assert issue(orch, key, "stop", "refuse-stop", revision).accepted
        revision = orch.status(key).revision
        unconfirmed = orch.command(key, "delete", "delete-unconfirmed", revision)
        assert (unconfirmed.outcome, unconfirmed.reason) == (
            "refused", "confirmation_required"), unconfirmed

        # Stale: a confirmation for an earlier revision.
        stale = _delete(orch, key, "delete-stale", revision - 1)
        assert (stale.outcome, stale.reason) == ("conflict", "stale_revision"), stale

        assert orch.status(key).state == "stopped"
        assert rows(
            store, "SELECT COUNT(*) AS n FROM run_tombstone WHERE run_id = :r",
            r=key.run_id)[0]["n"] == 0, "a refused Delete left a tombstone"
        assert orch.status(key).generation > lease.generation, (
            "fixture: the accepted Stop did not fence the running generation")
    finally:
        store.close()


def test_tc_live_orch_04_export_finalization_promotion_and_holdback(
    tmp_data_dir, monkeypatch,
) -> None:
    clock = FrozenClock()
    store, orch, _key, version = build_world(tmp_data_dir, clock=clock, run_id="run-live-04-protect")
    try:
        # Export protection.
        export_key = new_run(orch, version, "run-live-04-export")
        export_revision = _stopped(orch, export_key)
        assert orch.authorize_release(export_key, "export", "rev-1", kind="export")
        assert _delete(orch, export_key, "delete-export", export_revision).reason == (
            "run_protected")

        # Finalization protection.
        final_key = new_run(orch, version, "run-live-04-final")
        final_revision = _stopped(orch, final_key)
        _seed_grade(store, final_key.run_id, version, state="final")
        assert _delete(orch, final_key, "delete-final", final_revision).reason == (
            "run_protected")

        # Cross-tier promotion: protection precedes the Tier D write and a retry finds it.
        promotion_key = new_run(orch, version, "run-live-04-promotion")
        promotion_revision = _stopped(orch, promotion_key)
        assert orch.authorize_release(
            promotion_key, "validation", version, kind="promotion") is True
        assert orch.authorize_release(
            promotion_key, "validation", version, kind="promotion") is False, (
            "a retried promotion re-recorded its protection instead of finding it durable")
        assert _delete(orch, promotion_key, "delete-promotion", promotion_revision).reason == (
            "run_protected")

        # Holdback-only response: the ORCH invariant is that a read carrying no grade records
        # no release, so the run is still deletable. "A holdback response exposing no affected
        # grade is not a release." The console's blind-holdback projection is the separate
        # consuming case TC-LIVE-CONSOLE-02 (#1001); this arm pins the ORCH-side door.
        holdback_key = new_run(orch, version, "run-live-04-holdback")
        holdback_revision = _stopped(orch, holdback_key)
        assert run_grade_records(store, holdback_key.run_id) == []
        assert _release_count(store, holdback_key.run_id) == 0
        accepted = _delete(orch, holdback_key, "delete-holdback", holdback_revision)
        assert accepted.accepted, (
            "a holdback-only response protected the run although no grade left it")
    finally:
        store.close()


def test_tc_live_orch_04_legacy_history_is_protected(tmp_data_dir, monkeypatch) -> None:
    clock = FrozenClock()
    store, orch, _key, version = build_world(tmp_data_dir, clock=clock, run_id="run-live-04-legacy")
    try:
        legacy_key = new_run(orch, version, "run-live-04-legacy-history")
        _seed_grade(store, legacy_key.run_id, version)
        # Unmanaged, but already holding a grade: unknown delivery history protects it.
        legacy = _delete(orch, legacy_key, "delete-legacy", 0)
        assert (legacy.outcome, legacy.reason) == ("refused", "run_protected"), legacy

        # Adoption records the same legacy release; the run stays undeletable.
        assert issue(orch, legacy_key, "start", "legacy-start", 0).accepted
        assert issue(orch, legacy_key, "stop", "legacy-stop", 1).accepted
        revision = orch.status(legacy_key).revision
        assert _delete(orch, legacy_key, "delete-legacy-adopted", revision).reason == (
            "run_protected")
        assert _release_count(store, legacy_key.run_id) == 1
    finally:
        store.close()


def test_tc_live_orch_04_delete_leaves_no_resurrection_and_a_fresh_run_gets_new_identity(
    tmp_data_dir, monkeypatch,
) -> None:
    clock = FrozenClock()
    store, orch, key, version = build_world(tmp_data_dir, clock=clock, run_id="run-live-04-fresh")
    try:
        revision = _stopped(orch, key)
        _seed_grade(store, key.run_id, version)
        accepted = _delete(orch, key, "delete-fresh", revision)
        assert accepted.accepted

        # Exact replay returns the tombstone's receipt; anything else is refused.
        replay = _delete(orch, key, "delete-fresh", revision)
        assert replay == accepted, (
            "an exact Delete replay after deletion did not return the tombstone's receipt")
        other = orch.command(key, "resume", "resume-deleted", 0)
        assert (other.outcome, other.reason, other.state) == (
            "refused", "run_deleted", "deleted"), other
        with pytest.raises(StaleAttemptError):
            orch.claim(key, 1, "extract", 1)
        assert orch.status(key).state == "deleted"

        # The deleted id is not reusable; a fresh run takes a new identity and a new manifest.
        with pytest.raises(WorkLedgerError):
            orch.create_run(
                ORCH_COHORT_ID, version, cfg_for(ORCH_COHORT_ID), run_id=key.run_id)
        fresh = new_run(orch, version, "run-live-04-fresh-new")
        assert orch.status(fresh).state == "not_started"
        assert orch.run_manifest(fresh.run_id) is None, (
            "a fresh run inherited the deleted run's frozen manifest")
        assert issue(orch, fresh, "start", "fresh-start", 0).accepted
        assert orch.run_manifest(fresh.run_id) is not None
    finally:
        store.close()
