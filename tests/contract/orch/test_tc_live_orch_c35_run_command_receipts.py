"""`TC-LIVE-ORCH-C-35` — `CT-ORCH-35` (surface): a run command's acceptance or refusal is
durable and ordered, and the replay/collision/stale rules hold across a store reopen.

Oracle (§4.8.1.3, row C-35): drive a managed run to revision 7, Pause it, then **reopen the
store before replaying**. Exactly one durable receipt and one durable intent exist for the
Pause; the exact replay returns that same receipt, a reused command id with different input
is a `conflict` that records nothing, and a stale revision is a `conflict` that leaves the
lifecycle where it was. An invalid Delete (no confirmation, wrong confirmation) is a named
refusal with no lifecycle effect and no tombstone.

**Red if the reply precedes the durable write.** The Pause is read back through a *second
connection* opened after `command()` returned, and again after the first store is closed and
reopened; a receipt/state visible only in memory fails both reads. This is the case's whole
point: `FR-ORCH-46` says acceptance is recorded *atomically with* the state or intent, not
before it.

Rung 2: real `Orchestrator`, real cohort SQLite file, real second connection. No clock
injection is needed — the case asserts ordering and durability, not time.
"""

from __future__ import annotations

import pytest

from aeh.orch import Orchestrator
from aeh.store import open_store
from tests.contract.orch._live_orch import build, rows

pytestmark = [pytest.mark.contract]

#: Seven accepted transitions from the unmanaged row: start, then three pause/resume cycles.
#: Each accepted transition advances the revision by one, so the run is `queued` at revision 7.
_TO_REVISION_SEVEN = ("start", "pause", "resume", "pause", "resume", "pause", "resume")


def test_tc_live_orch_c35_pause_receipt_is_durable_and_replay_rules_hold(tmp_data_dir, monkeypatch):
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    store = open_store(tmp_data_dir)
    try:
        orch, key, _version = build(store, run_id="run-live-c35")

        revision = 0
        for index, action in enumerate(_TO_REVISION_SEVEN):
            receipt = orch.command(key, action, f"cmd-{index}", revision)
            assert receipt.accepted, f"{action} at revision {revision} was refused: {receipt}"
            revision = receipt.revision
        assert revision == 7
        before = orch.status(key)
        assert (before.state, before.revision) == ("queued", 7)

        # The case's Pause: the status the teacher saw says revision 7.
        pause = orch.command(key, "pause", "cmd-pause-at-7", 7)
        assert pause.accepted and (pause.state, pause.revision) == ("paused", 8)

        # The same id/payload replayed before the reopen returns the stored receipt and applies
        # nothing twice: a client retrying a lost response cannot queue a second Pause.
        assert orch.command(key, "pause", "cmd-pause-at-7", 7) == pause, (
            "a replay of the Pause before reopen did not return the stored receipt")
        assert rows(store, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r",
                    r=key.run_id)[0]["n"] == 8, (
            "replaying one command id applied more than one transition")

        # Durability BEFORE the reply is trusted: a second connection, opened after the call
        # returned, must already see the receipt and the lifecycle revision it reports.
        peer = open_store(tmp_data_dir)
        try:
            assert rows(peer, "SELECT COUNT(*) AS n FROM run_command WHERE command_id = :c",
                        c="cmd-pause-at-7")[0]["n"] == 1, (
                "the Pause receipt is not durable when command() returns: the reply preceded "
                "the write (FR-ORCH-46)")
            lifecycle = rows(peer, "SELECT revision, state FROM run_lifecycle WHERE run_id = :r",
                             r=key.run_id)[0]
            assert (lifecycle["revision"], lifecycle["state"]) == (8, "paused"), (
                "the accepted Pause's lifecycle is not durable on a peer connection: the reply "
                "preceded the write (FR-ORCH-46)")
        finally:
            peer.close()
    finally:
        store.close()

    # Reopen the store: the receipt and intent survive a restart, not just a second connection.
    reopened = open_store(tmp_data_dir)
    try:
        orch2 = Orchestrator(reopened)
        replay = orch2.command(key, "pause", "cmd-pause-at-7", 7)
        assert replay == pause, (
            "the exact replay after reopen did not return the durable receipt: a command id's "
            "outcome must be the stored one, before any revision check (FR-ORCH-46)")

        # A reused command id with different input is a conflict and records nothing.
        collision = orch2.command(key, "resume", "cmd-pause-at-7", 7)
        assert (collision.outcome, collision.reason, collision.state, collision.revision) == (
            "conflict", "command_id_reused", "paused", 8), collision
        assert rows(reopened, "SELECT COUNT(*) AS n FROM run_command WHERE command_id = :c",
                    c="cmd-pause-at-7")[0]["n"] == 1, (
            "the collision recorded a second receipt for the same command id")

        # A stale revision on a fresh id is a conflict with no lifecycle change.
        stale = orch2.command(key, "resume", "cmd-stale", 6)
        assert (stale.outcome, stale.reason, stale.state, stale.revision) == (
            "conflict", "stale_revision", "paused", 8), stale
        after = orch2.status(key)
        assert (after.state, after.revision) == ("paused", 8), (
            "a stale-revision command moved the run — a refusal may record a receipt but never "
            "change the lifecycle (FR-ORCH-46)")

        # An invalid Delete has no effect: no confirmation, then a confirmation for another
        # state. Both are named refusals; neither deletes or moves the run.
        no_confirmation = orch2.command(key, "delete", "cmd-delete-bare", 8)
        assert (no_confirmation.outcome, no_confirmation.reason) == (
            "refused", "confirmation_required"), no_confirmation
        wrong_confirmation = orch2.command(
            key, "delete", "cmd-delete-wrong", 8, confirmation="delete-run:not-this-one")
        assert (wrong_confirmation.outcome, wrong_confirmation.reason) == (
            "refused", "confirmation_mismatch"), wrong_confirmation

        final = orch2.status(key)
        assert (final.state, final.revision) == ("paused", 8), (
            "an invalid Delete changed the run's lifecycle")
        assert rows(reopened, "SELECT COUNT(*) AS n FROM run_tombstone WHERE run_id = :r",
                    r=key.run_id)[0]["n"] == 0, (
            "an invalid Delete left a tombstone: a refused Delete must have no effect (FR-ORCH-50)")

        # One durable intent for the Pause: exactly one transition at its revision, and one
        # receipt for its command id. (Refusals do record their own receipt, as FR-ORCH-46
        # requires; they record no transition.)
        assert rows(reopened, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r "
                    "AND revision = 8", r=key.run_id)[0]["n"] == 1, (
            "the Pause did not record exactly one durable transition")
        assert rows(reopened, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r",
                    r=key.run_id)[0]["n"] == 8, (
            "the refused/colliding commands added a transition: only accepted commands move "
            "the lifecycle")
    finally:
        reopened.close()
