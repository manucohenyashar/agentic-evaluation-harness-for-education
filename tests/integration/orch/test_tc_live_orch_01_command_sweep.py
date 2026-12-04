"""`TC-LIVE-ORCH-01` — the durable command sweep against design §4.8.5's decision oracle.

Test plan §4.8.1.3 (`TC-LIVE-ORCH-01`, `FR-ORCH-46/48`, rung 1 then 2, P0). Issue #979.

**What is asserted.**

* **The sweep.** Every command in `RUN_ACTIONS` is issued against every §4.8.5 state, and
  the receipt's acceptance target and revision are compared to a hand-authored table copied
  from the design — never to `aeh.orch.run_control_types.TRANSITIONS`. An unlisted pair is a
  refusal with no lifecycle change (the design's `—`); a "No extra transition" cell is held
  to no lifecycle move without inventing a return code. A command that quietly moves a state
  the design says is `—`, or that reports a target the table does not name, fails.
* **Durability.** An accepted command's receipt and the lifecycle revision it reports are
  read back through a peer connection and after a full store reopen. The plan's "receipt and
  its intent survive reopen together or neither does" is the differential: a reply that
  preceded its write fails both reads.
* **Replay and reuse.** An exact replay returns the stored receipt and applies nothing
  twice; the same id with a different payload is a `command_id_reused` conflict that records
  nothing; a stale revision is a `stale_revision` conflict that leaves the lifecycle alone.
* **Drain.** A Pause accepted while an attempt is admitted stays `pausing` until that
  attempt's step deadline, then becomes `paused`; the admitted unit is requeued, never
  committed, so "Pause commits only admitted work before deadline" is observable.
* **Readiness vs Pause, both orders.** A Pause that wins the finishing revision bars the
  late readiness commit, and the deferral completes only after Resume; readiness that wins
  makes a later Pause a terminal refusal.
* **Resumability.** A stopped run resumes; a cancelled one does not (the sweep's
  `cancelled → resume` arm).

**Not written ahead.** The durable command surface landed with #992 (`command`, `status`,
the lifecycle row and the fence), so these arms are expected green and carry no
`writtenahead` marker. Rung 2 is the real `Orchestrator` over a real cohort SQLite file with
an injected `FrozenClock`; the state drivers use only the shipped doors.
"""

from __future__ import annotations

import pytest

from aeh.orch import Orchestrator, StaleAttemptError, delete_confirmation
from aeh.store import open_store
from tests.support.clock import FrozenClock
from tests.support.live_orch_world import (
    COMMAND_TABLE,
    NO_TRANSITION,
    STEP_S,
    build_world,
    drive_to,
    issue,
    new_run,
    pin_intervals,
    rows,
)

pytestmark = pytest.mark.integration

STATES = tuple(COMMAND_TABLE)
ACTIONS = ("pause", "resume", "stop", "cancel", "delete")

#: A target such as `pausing` is the state acceptance records; a run with nothing in flight
#: drains through it immediately. The projection is allowed to show the drained completion,
#: never a different command's target.
_DRAINED = {"pausing": "paused", "stopping": "stopped", "cancelling": "cancelled"}


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("state", STATES)
def test_tc_live_orch_01_every_command_against_every_state(
    state: str, action: str, tmp_data_dir, monkeypatch,
) -> None:
    """One `(state, action)` pair: the receipt and the lifecycle must match §4.8.5."""
    pin_intervals(monkeypatch)
    clock = FrozenClock()
    store, orchestrator, key, _version = build_world(
        tmp_data_dir, clock=clock, run_id=f"run-live-01-{state}-{action}")
    try:
        revision, _lease, _attempt = drive_to(orchestrator, key, state, clock, store)
        before = orchestrator.status(key)
        assert before.state == state, (
            f"fixture: drive_to({state!r}) produced {before.state!r}")
        transitions_before = rows(
            store, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r",
            r=key.run_id)[0]["n"]

        confirmation = (delete_confirmation(key, revision) if action == "delete" else None)
        command_id = f"{state}-{action}-cmd"
        receipt = orchestrator.command(
            key, action, command_id, revision, confirmation=confirmation)
        expected = COMMAND_TABLE[state][action]
        after = orchestrator.status(key)

        if expected == NO_TRANSITION:
            # The design's "No extra transition" cells: assert the lifecycle and the audit
            # hold still, but do not invent a return code (§4.8.1.3, line 609). An accepted
            # idempotent no-op and a named refusal are both conformant.
            assert (receipt.state, receipt.revision) == (before.state, before.revision), (
                "a 'No extra transition' command reported a lifecycle move")
            assert (after.state, after.revision) == (before.state, before.revision), (
                f"a 'No extra transition' {action!r} from {state!r} moved the lifecycle to "
                f"{after.state!r} at revision {after.revision}")
            transitions = rows(
                store, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r",
                r=key.run_id)[0]["n"]
            assert transitions == transitions_before, (
                "a 'No extra transition' command recorded a lifecycle transition")
            return

        if expected is None:
            assert not receipt.accepted, (
                f"§4.8.5 says {action!r} from {state!r} is '—'; the command was accepted "
                f"and moved the run to {receipt.state!r}")
            assert (receipt.state, receipt.revision) == (before.state, before.revision), (
                "a refused command's receipt did not report the unchanged lifecycle")
            assert (after.state, after.revision) == (before.state, before.revision), (
                f"a refused {action!r} from {state!r} changed the lifecycle to "
                f"{after.state!r} at revision {after.revision}")
            transitions = rows(
                store, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r",
                r=key.run_id)[0]["n"]
            assert transitions == transitions_before, (
                "a refused command recorded a lifecycle transition")
            return

        assert receipt.accepted, (
            f"§4.8.5 says {action!r} from {state!r} is {expected!r}; it was refused "
            f"{receipt.outcome!r}/{receipt.reason!r}")
        assert (receipt.state, receipt.revision) == (expected, before.revision + 1), (
            "the receipt did not record the design's target and the next revision")
        if after.state == expected:
            assert after.revision == before.revision + 1, (
                f"the projected {after.state!r} did not carry the accepted revision")
        else:
            assert after.state == _DRAINED.get(expected), (
                f"after {action!r} from {state!r} the run projects {after.state!r}, neither "
                f"{expected!r} nor its immediate drained completion")
            # A drain is a second effective transition, so the projection is one past the
            # acceptance revision (the `Projection` contract: a client sees the same number
            # whether or not anybody persisted the drain).
            assert after.revision == before.revision + 2, (
                "the drained completion did not advance the projected revision by one")
        if expected == "deleted":
            assert after.state == "deleted"
            assert rows(
                store, "SELECT COUNT(*) AS n FROM run_tombstone WHERE run_id = :r",
                r=key.run_id)[0]["n"] == 1, "an accepted Delete left no tombstone"
    finally:
        store.close()


def test_tc_live_orch_01_receipt_and_intent_survive_reopen(tmp_data_dir, monkeypatch) -> None:
    """The plan's durability differential: receipt and intent are both durable, or neither."""
    pin_intervals(monkeypatch)
    clock = FrozenClock()
    store, orchestrator, key, _version = build_world(
        tmp_data_dir, clock=clock, run_id="run-live-01-reopen")
    try:
        assert issue(orchestrator, key, "start", "reopen-start", 0).accepted
        revision = orchestrator.status(key).revision
        pause = issue(orchestrator, key, "pause", "reopen-pause", revision)
        assert pause.accepted and (pause.state, pause.revision) == ("paused", revision + 1)

        # Exact replay before the reopen: one durable receipt, one transition.
        assert issue(orchestrator, key, "pause", "reopen-pause", revision) == pause
        assert rows(
            store, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r AND revision = :v",
            r=key.run_id, v=pause.revision)[0]["n"] == 1

        # A peer connection opened after command() returned already sees both halves.
        peer = open_store(tmp_data_dir)
        try:
            assert rows(
                peer, "SELECT COUNT(*) AS n FROM run_command WHERE command_id = :c",
                c="reopen-pause")[0]["n"] == 1, (
                "the accepted Pause's receipt is not durable when command() returns: the "
                "reply preceded the write (FR-ORCH-46)")
            lifecycle = rows(
                peer, "SELECT revision, state FROM run_lifecycle WHERE run_id = :r",
                r=key.run_id)[0]
            assert (lifecycle["revision"], lifecycle["state"]) == (
                pause.revision, pause.state), (
                "the accepted Pause's intent is not durable on a peer connection")
        finally:
            peer.close()
    finally:
        store.close()

    # Reopen the store: the receipt and the intent survive a restart, not just a connection.
    reopened = open_store(tmp_data_dir)
    try:
        second = Orchestrator(reopened, clock=clock, wall_clock=clock.now)
        assert issue(second, key, "pause", "reopen-pause", revision) == pause, (
            "the exact replay after reopen did not return the durable receipt")
        collision = issue(second, key, "resume", "reopen-pause", revision)
        assert (collision.outcome, collision.reason) == ("conflict", "command_id_reused"), (
            "a reused command id with a changed payload was not a conflict")
        stale = issue(second, key, "resume", "reopen-stale", revision - 1)
        assert (stale.outcome, stale.reason) == ("conflict", "stale_revision"), (
            "a stale revision was not a conflict")
        status = second.status(key)
        assert (status.state, status.revision) == (pause.state, pause.revision), (
            "a replay/collision/stale command moved the lifecycle")
    finally:
        reopened.close()


def test_tc_live_orch_01_pause_drains_admitted_work_at_the_step_deadline(
    tmp_data_dir, monkeypatch,
) -> None:
    """Pause waits for the admitted attempt, commits only at its deadline, and requeues it."""
    pin_intervals(monkeypatch, step_s=STEP_S)
    clock = FrozenClock()
    store, orchestrator, key, _version = build_world(
        tmp_data_dir, clock=clock, run_id="run-live-01-drain")
    try:
        assert issue(orchestrator, key, "start", "drain-start", 0).accepted
        lease = orchestrator.acquire_driver(key, "driver-drain")
        (attempt,) = orchestrator.claim(key, lease.generation, "extract", 1)
        revision = orchestrator.status(key).revision
        pause = issue(orchestrator, key, "pause", "drain-pause", revision)
        assert pause.accepted and pause.state == "pausing", pause

        # Before the admitted attempt's step deadline the Pause has not committed.
        clock.advance(STEP_S - 0.001)
        waiting = orchestrator.status(key)
        assert waiting.state == "pausing", (
            f"a Pause with an admitted attempt committed early as {waiting.state!r}")
        assert waiting.active_attempts == 1
        assert rows(
            store, "SELECT status FROM work_unit WHERE work_id = :w",
            w=attempt.work_id)[0]["status"] == "leased", (
            "the admitted attempt's unit was requeued before the drain deadline")

        # At the deadline the Pause commits and the unit returns to the queue — never done.
        # `status` is a read; `reconcile` is the door that persists the projected pause and
        # reclaims the admitted attempt (the supervisor's next pass does the same).
        clock.advance(0.002)
        projected = orchestrator.status(key)
        assert projected.state == "paused", (
            f"the Pause did not project as committed at the step deadline: {projected}")
        paused = orchestrator.reconcile(key)
        assert paused.state == "paused", paused
        assert paused.active_attempts == 0
        assert rows(
            store, "SELECT status FROM work_unit WHERE work_id = :w",
            w=attempt.work_id)[0]["status"] == "pending", (
            "a drained Pause left the admitted unit leased instead of requeued")
        assert rows(
            store, "SELECT COUNT(*) AS n FROM work_unit WHERE run_id = :r AND status = 'done'",
            r=key.run_id)[0]["n"] == 0, (
            "a drained Pause committed the admitted work as done")
    finally:
        store.close()


def test_tc_live_orch_01_readiness_competes_with_pause_in_both_orders(
    tmp_data_dir, monkeypatch,
) -> None:
    """Readiness and Pause contend on the same revision; the winner bars the late commit."""
    pin_intervals(monkeypatch)
    clock = FrozenClock()
    store, orchestrator, key, version = build_world(
        tmp_data_dir, clock=clock, run_id="run-live-01-readiness")
    try:
        # Order 1: Pause wins. The late readiness must not publish, and the deferral must
        # survive Resume: only then does the readiness commit.
        revision, lease, _attempt = drive_to(orchestrator, key, "finishing", clock, store)
        assert lease is not None
        pause = issue(orchestrator, key, "pause", "pause-before-ready", revision)
        assert pause.accepted and pause.state == "pausing", pause
        with pytest.raises(StaleAttemptError):
            with orchestrator.driving(lease):
                with store.cohort(key.cohort_id).transaction() as tx:
                    orchestrator.commit_results_ready(tx, key.run_id, "rev-late")
        paused = orchestrator.reconcile(key)
        assert paused.state == "paused", paused
        assert paused.result_revision is None, (
            "a Pause that won the revision still let a late readiness publish")

        resumed = issue(orchestrator, key, "resume", "resume-after-pause", paused.revision)
        assert resumed.accepted, resumed
        after_resume = orchestrator.acquire_driver(key, "driver-after-pause")
        with orchestrator.driving(after_resume):
            with store.cohort(key.cohort_id).transaction() as tx:
                orchestrator.commit_results_ready(tx, key.run_id, "rev-after-resume")
        ready = orchestrator.status(key)
        assert ready.state == "results_ready", (
            f"the deferred readiness did not complete after Resume: {ready}")
        assert ready.result_revision == "rev-after-resume"

        # Order 2: readiness wins on a second run; a later Pause is a terminal refusal.
        second = new_run(orchestrator, version, "run-live-01-ready-wins")
        revision, lease2, _attempt = drive_to(
            orchestrator, second, "finishing", clock, store)
        assert lease2 is not None
        with orchestrator.driving(lease2):
            with store.cohort(second.cohort_id).transaction() as tx:
                orchestrator.commit_results_ready(tx, second.run_id, "rev-ready")
        ready2 = orchestrator.status(second)
        assert ready2.state == "results_ready", ready2
        refused = issue(orchestrator, second, "pause", "pause-after-ready", ready2.revision)
        assert not refused.accepted and refused.state == "results_ready", refused
    finally:
        store.close()
