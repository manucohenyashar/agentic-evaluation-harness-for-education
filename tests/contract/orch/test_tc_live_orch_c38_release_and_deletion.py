"""`TC-LIVE-ORCH-C-38` — `CT-ORCH-38` (behaviour): first release and Delete arbitrate
atomically, and after a successful deletion no release or execution can touch the run.

Oracle (§4.8.1.3, row C-38): force **both orderings** on two real handles. Release first:
the release marker is durable, and a Delete from the other connection is refused
`run_protected` with no tombstone. Delete first: the tombstone is committed, the run is
`deleted` on both handles, a release is refused `run_deleted`, and the run's disposable
rows — including a provisional grade's bytes and every unit — are gone while its neighbour
run survives.

**Red if the marker is written after exposure.** The release-first arm records the marker
before the Delete is attempted and then asserts the Delete *sees* it; a release that wrote
its marker only after sending would let the Delete win. **Red if a past run stays
addressable**: after deletion `status` is `deleted`, an exact Delete replay returns its
receipt, every other command is refused `run_deleted`, and a claim is fenced.

Rung 2: two `open_store` handles over the same real cohort SQLite file — the arbitration is
durable state across connections, not in-memory ordering.
"""

from __future__ import annotations

import pytest

from aeh.orch import Orchestrator, RunKey, delete_confirmation, StaleAttemptError
from aeh.store import RunReleaseRefusedError, open_store
from tests.contract.orch._live_orch import build, cfg_for, rows
from tests.support.clock import FrozenClock
from tests.support.orch_run import ORCH_COHORT_ID

pytestmark = [pytest.mark.contract]

_SUBMISSION = "SYN-001"


def _stopped_run(orch, key: RunKey) -> int:
    """Start then Stop an unmanaged run: a quiescent state Delete may be considered from."""
    assert orch.command(key, "start", f"{key.run_id}-start", 0).accepted
    assert orch.command(key, "stop", f"{key.run_id}-stop", 1).accepted
    status = orch.status(key)
    assert status.state == "stopped", status
    return status.revision


def _seed_provisional_grade(store, run_id: str, version: str) -> None:
    """A provisional grade's bytes, the disposable output Delete must remove (FR-ORCH-50).

    Written directly in the shipped table shape, disclosed: this is fixture seeding of a row
    M-GRADE would own, not a production write path, and the case is about the deletion's
    write set, not about how the grade was computed.
    """
    with store.cohort(ORCH_COHORT_ID).transaction() as tx:
        tx.execute(
            "INSERT INTO submission_grade (run_id, submission_id, revision, is_current, "
            "state, computed_at, package_version_id) VALUES (:r, :s, 0, 1, 'provisional', "
            "'2026-01-01T00:00:00+00:00', :v)",
            r=run_id, s=_SUBMISSION, v=version)


def test_tc_live_orch_c38_release_and_delete_arbitrate_on_two_real_handles(
    tmp_data_dir, monkeypatch,
):
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    clock = FrozenClock()
    handle_a = open_store(tmp_data_dir)
    try:
        orch_a, _key, version = build(
            handle_a, clock=clock, run_id="run-live-c38-release")
        release_key = RunKey(ORCH_COHORT_ID, "run-live-c38-release")
        revision = _stopped_run(orch_a, release_key)

        handle_b = open_store(tmp_data_dir)
        try:
            orch_b = Orchestrator(handle_b, clock=clock)

            # --- Ordering 1: release wins. Recorded on handle A, Delete attempted on handle B.
            assert orch_a.authorize_release(
                release_key, "results", "rev-1", kind="release") is True
            refused = orch_b.command(
                release_key, "delete", "c38-release-delete", revision,
                confirmation=delete_confirmation(release_key, revision))
            assert (refused.outcome, refused.reason) == ("refused", "run_protected"), refused
            assert rows(handle_b, "SELECT COUNT(*) AS n FROM run_tombstone WHERE run_id = :r",
                        r=release_key.run_id)[0]["n"] == 0, (
                "a protected Delete left a tombstone")
            assert orch_b.status(release_key).state == "stopped", (
                "a protected Delete moved the run")
            assert orch_a.authorize_release(release_key, "results", "rev-1") is False, (
                "the first release marker was not durable: a repeat re-recorded it")

            # --- Ordering 2: Delete wins. Accepted on handle B, release attempted on handle A.
            delete_key = RunKey(ORCH_COHORT_ID, "run-live-c38-delete")
            orch_a.create_run(
                ORCH_COHORT_ID, version, cfg_for(ORCH_COHORT_ID), run_id=delete_key.run_id)
            revision = _stopped_run(orch_a, delete_key)
            _seed_provisional_grade(handle_a, delete_key.run_id, version)
            accepted = orch_b.command(
                delete_key, "delete", "c38-delete", revision,
                confirmation=delete_confirmation(delete_key, revision))
            assert accepted.accepted and (accepted.state, accepted.revision) == (
                "deleted", revision + 1), accepted

            assert orch_a.status(delete_key).state == "deleted", (
                "the deletion committed on handle B is not visible on handle A")
            with pytest.raises(RunReleaseRefusedError) as refusal:
                orch_a.authorize_release(delete_key, "results", "rev-1")
            assert refusal.value.reason == "run_deleted", refusal.value

            # No grade bytes, no units, no lifecycle, no manifest — only the content-free
            # tombstone remains, and the neighbour run is untouched.
            for table in ("submission_grade", "criterion_score", "work_unit", "run_lifecycle",
                          "run_manifest", "run_manifest_member", "run_command"):
                assert rows(handle_a, f"SELECT COUNT(*) AS n FROM {table} WHERE run_id = :r",
                            r=delete_key.run_id)[0]["n"] == 0, (
                    f"deletion left {table} rows for the deleted run")
            assert rows(handle_a, "SELECT COUNT(*) AS n FROM run WHERE run_id = :r",
                        r=delete_key.run_id)[0]["n"] == 0
            assert rows(handle_a, "SELECT COUNT(*) AS n FROM run_release WHERE run_id = :r",
                        r=delete_key.run_id)[0]["n"] == 0
            tombstone = rows(handle_a, "SELECT * FROM run_tombstone WHERE run_id = :r",
                             r=delete_key.run_id)
            assert len(tombstone) == 1, "the successful deletion left no tombstone"
            assert set(tombstone[0].keys()) == {
                "run_id", "command_id", "payload_digest", "revision", "actor_context",
                "deleted_at"}, "the tombstone carries more than the minimal, content-free record"

            # The neighbour run survives with its lifecycle and units intact.
            assert rows(handle_a, "SELECT COUNT(*) AS n FROM run WHERE run_id = :r",
                        r=release_key.run_id)[0]["n"] == 1, (
                "deleting one run removed its neighbour")
            assert rows(handle_a, "SELECT COUNT(*) AS n FROM run_lifecycle WHERE run_id = :r",
                        r=release_key.run_id)[0]["n"] == 1

            # Exact Delete replay returns its receipt; anything else is refused and changes
            # nothing; execution is fenced by the tombstone.
            replay = orch_a.command(
                delete_key, "delete", "c38-delete", revision,
                confirmation=delete_confirmation(delete_key, revision))
            assert replay == accepted, (
                "an exact Delete replay after deletion did not return the tombstone's receipt")
            other = orch_a.command(delete_key, "resume", "c38-resume", 0)
            assert (other.outcome, other.reason, other.state) == (
                "refused", "run_deleted", "deleted"), other
            with pytest.raises(StaleAttemptError):
                orch_a.claim(delete_key, 1, "extract", 1)
            assert rows(handle_a, "SELECT COUNT(*) AS n FROM run_attempt WHERE run_id = :r",
                        r=delete_key.run_id)[0]["n"] == 0
        finally:
            handle_b.close()
    finally:
        handle_a.close()
