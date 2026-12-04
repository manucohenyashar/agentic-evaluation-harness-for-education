"""`TC-LIVE-FUZZ-02` — bounded command/replay and evidence sequences against an independent
reference model, on real SQLite.

Test plan §4.8.1.6 (`TC-LIVE-FUZZ-02`, `FR-ORCH-46/49`, `NFR-ORCH-08`, `FR-DET-14`, rung 1–2,
P0). Issue #979.

**The properties, and why each would fail a wrong implementation.**

* **The reference model.** Each example is a bounded sequence of commands (action, command id,
  expected revision, confirmation) applied both to a small hand-authored model of §4.8.5's
  command/replay rules and to a real `Orchestrator` over a fresh cohort SQLite file. Every
  receipt's outcome, reason, state and revision must agree, and the projected status must
  agree after every step. The model is built from the design text, not from
  `run_control_types.TRANSITIONS`; a production table that quietly changes a target or a
  replay rule fails here.
* **No resurrection.** Once the model's run is deleted, only an exact Delete replay is
  accepted; any other id is refused `run_deleted` and the real run stays `deleted`. A
  production path that revived the lifecycle row fails.
* **No foreign mutation.** A second run in the same cohort is snapshotted before the sequence
  and compared after it: commands addressed to the first run must not touch the second.
* **No duplicate logical score, and no zero without proof.** Commands never create a grade or
  a criterion score, so both tables stay empty for the run across the whole sequence. A
  command path that fabricated a zero or a duplicate result fails.
* **At least 100 examples, counterexamples on real SQLite.** `max_examples=100`; a falsifying
  example is reproduced against the real store the property already uses (rung 2).

**Not written ahead.** The durable command surface landed with #992, so the case is expected
green and carries no `writtenahead` marker. The store is real (no fake store): the point of
the case is that the replay/fence semantics hold over durable state.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from aeh.orch import RunKey, delete_confirmation
from tests.support.clock import FrozenClock
from tests.support.live_orch_world import (
    NO_TRANSITION,
    ORCH_COHORT_ID,
    build_world,
    new_run,
    rows,
    typed_state,
)

pytestmark = pytest.mark.property

EXAMPLES = 100
ACTIONS = ("start", "pause", "resume", "stop", "cancel", "delete")

#: The command-only states reachable from `queued` (the design's §4.8.5 rows). `None` is `—`;
#: `NO_TRANSITION` is the design's "No extra transition" cell, whose return code is not
#: invented (§4.8.1.3, line 609). Delete is handled separately: its target is a tombstone
#: and protection decides it too.
_MODEL_TABLE: dict[str, dict[str, str | None]] = {
    "queued": {"pause": "paused", "resume": None, "stop": "stopped", "cancel": "cancelled",
               "start": None},
    "paused": {"pause": NO_TRANSITION, "resume": "queued", "stop": "stopped",
               "cancel": "cancelled", "start": None},
    "stopped": {"pause": None, "resume": "queued", "stop": NO_TRANSITION,
                "cancel": "cancelled", "start": None},
    "cancelled": {"pause": None, "resume": None, "stop": None, "cancel": NO_TRANSITION,
                  "start": None},
}

_DELETABLE = frozenset({"paused", "stopped", "cancelled"})


@dataclass(frozen=True)
class _Receipt:
    outcome: str
    reason: str | None
    state: str
    revision: int


class _Model:
    """The independent reference: §4.8.5's command and replay rules, no production table."""

    def __init__(self, key: RunKey) -> None:
        self.key = key
        self.state = "queued"
        self.revision = 1
        self.receipts: dict[str, tuple[tuple, _Receipt]] = {
            "fuzz-start": (("start", 0, None), _Receipt("accepted", None, "queued", 1)),
        }
        self.tombstone: tuple[str, tuple, int] | None = None

    def apply(
        self, command_id: str, action: str, expected_revision: int,
        confirmation: str | None,
    ) -> _Receipt:
        payload = (action, expected_revision, confirmation)
        if self.tombstone is not None:
            tomb_id, tomb_payload, tomb_revision = self.tombstone
            if command_id == tomb_id:
                if payload == tomb_payload:
                    return _Receipt("accepted", None, "deleted", tomb_revision)
                return _Receipt("conflict", "command_id_reused", "deleted", tomb_revision)
            return _Receipt("refused", "run_deleted", "deleted", tomb_revision)
        if command_id in self.receipts:
            stored_payload, stored = self.receipts[command_id]
            if payload == stored_payload:
                return stored
            return _Receipt("conflict", "command_id_reused", self.state, self.revision)
        if expected_revision != self.revision:
            return self._record(command_id, payload, _Receipt(
                "conflict", "stale_revision", self.state, self.revision))
        if action == "delete":
            return self._record(
                command_id, payload, self._delete(command_id, payload, confirmation))
        target = _MODEL_TABLE.get(self.state, {}).get(action)
        if target == NO_TRANSITION:
            # The design fixes the lifecycle outcome but not the return code. The caller
            # records the actual receipt so a later exact replay still compares exactly.
            return _Receipt("no_transition", None, self.state, self.revision)
        if target is None:
            return self._record(command_id, payload, _Receipt(
                "refused", "illegal_transition", self.state, self.revision))
        self.state, self.revision = target, self.revision + 1
        return self._record(command_id, payload, _Receipt(
            "accepted", None, target, self.revision))

    def _delete(
        self, command_id: str, payload: tuple, confirmation: str | None,
    ) -> _Receipt:
        if confirmation is None:
            return _Receipt("refused", "confirmation_required", self.state, self.revision)
        if confirmation != delete_confirmation(self.key, self.revision):
            return _Receipt("refused", "confirmation_mismatch", self.state, self.revision)
        if self.state not in _DELETABLE:
            return _Receipt("refused", "run_active", self.state, self.revision)
        self.state, self.revision = "deleted", self.revision + 1
        self.tombstone = (command_id, payload, self.revision)
        return _Receipt("accepted", None, "deleted", self.revision)

    def _record(
        self, command_id: str, payload: tuple, receipt: _Receipt,
    ) -> _Receipt:
        self.receipts[command_id] = (payload, receipt)
        return receipt


@st.composite
def _sequences(draw: Any) -> list[tuple[str, bool, int, int, str]]:
    """A bounded sequence of `(action, replay?, replay_index, revision_offset, confirmation)`."""
    length = draw(st.integers(min_value=1, max_value=12))
    steps = []
    for _ in range(length):
        steps.append((
            draw(st.sampled_from(ACTIONS)),
            draw(st.booleans()),
            draw(st.integers(min_value=0, max_value=15)),
            draw(st.sampled_from([0, 0, 0, -1, 1, -3])),
            draw(st.sampled_from(["correct", "none", "wrong"])),
        ))
    return steps


def _prepare_env() -> dict[str, str | None]:
    saved = {
        name: os.environ.get(name)
        for name in (
            "HARNESS_ORCH_DRIVER_TTL_S", "HARNESS_ORCH_DRIVER_HEARTBEAT_S",
            "HARNESS_ORCH_PICKUP_DEADLINE_S", "HARNESS_ORCH_NO_HEADWAY_S",
            "HARNESS_ORCH_MAX_WAIT_S", "HARNESS_ORCH_STEP_DEADLINE_S", "HARNESS_PROFILE",
        )
    }
    os.environ["HARNESS_ORCH_DRIVER_TTL_S"] = "20"
    os.environ["HARNESS_ORCH_DRIVER_HEARTBEAT_S"] = "5"
    os.environ["HARNESS_ORCH_PICKUP_DEADLINE_S"] = "60"
    os.environ["HARNESS_ORCH_NO_HEADWAY_S"] = "60"
    os.environ["HARNESS_ORCH_MAX_WAIT_S"] = "900"
    os.environ["HARNESS_ORCH_STEP_DEADLINE_S"] = "5"
    os.environ.pop("HARNESS_PROFILE", None)
    return saved


def _restore_env(saved: dict[str, str | None]) -> None:
    for name, value in saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


@settings(
    max_examples=EXAMPLES,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(steps=_sequences())
def test_tc_live_fuzz_02_command_and_replay_sequences_match_the_reference_model(
    steps: list[tuple[str, bool, int, int, str]],
) -> None:
    saved = _prepare_env()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            for part in ("packages", "cohorts", "blobs"):
                (data_dir / part).mkdir(parents=True)
            clock = FrozenClock()
            store, orch, key, version = build_world(
                data_dir, clock=clock, run_id="fuzz-run")
            try:
                other = new_run(orch, version, "fuzz-other")
                other_snapshot = typed_state(store, ORCH_COHORT_ID, other.run_id)

                assert orch.command(key, "start", "fuzz-start", 0).accepted
                model = _Model(key)
                used_ids = ["fuzz-start"]

                for index, (action, replay, replay_index, offset, conf) in enumerate(steps):
                    if replay and used_ids:
                        command_id = used_ids[replay_index % len(used_ids)]
                    else:
                        command_id = f"cmd-{index}"
                        used_ids.append(command_id)
                    expected_revision = model.revision + offset
                    confirmation = None
                    if action == "delete":
                        if conf == "correct":
                            confirmation = delete_confirmation(key, expected_revision)
                        elif conf == "wrong":
                            confirmation = "delete-run:not-this-one"

                    payload = (action, expected_revision, confirmation)
                    revision_before = model.revision
                    expected = model.apply(
                        command_id, action, expected_revision, confirmation)
                    before_transitions = rows(
                        store, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r",
                        r=key.run_id)[0]["n"]

                    actual = orch.command(
                        key, action, command_id, expected_revision,
                        confirmation=confirmation)
                    if expected.outcome == "no_transition":
                        # "No extra transition": the lifecycle must hold still, but the
                        # return code is not the design's to invent. Record the actual
                        # receipt so a later exact replay still compares exactly.
                        assert (actual.state, actual.revision) == (
                            model.state, model.revision), (
                            f"step {index}: a same-state command moved the lifecycle: {actual}")
                        assert actual.outcome in ("accepted", "refused"), actual
                        model.receipts[command_id] = (payload, _Receipt(
                            actual.outcome, actual.reason, actual.state, actual.revision))
                    else:
                        assert (
                            actual.outcome, actual.state, actual.revision
                        ) == (
                            expected.outcome, expected.state, expected.revision
                        ), (
                            f"step {index} ({action}, id={command_id}, "
                            f"rev={expected_revision}, conf={confirmation!r}) diverged from "
                            f"§4.8.5: {actual} != {expected}")
                        # §4.8.5 names the replay, stale-revision, confirmation and deleted
                        # refusals, but an unspecified pair is "—" with no invented code.
                        if expected.reason == "illegal_transition":
                            assert actual.reason is not None, (
                                f"step {index}: an illegal transition was not a named refusal")
                        else:
                            assert actual.reason == expected.reason, (
                                f"step {index}: reason {actual.reason!r} != "
                                f"{expected.reason!r}")

                    status = orch.status(key)
                    assert (status.state, status.revision) == (
                        model.state, model.revision), (
                        f"step {index}: status {status.state!r}@{status.revision} does not "
                        f"match the model {model.state!r}@{model.revision}")

                    after_transitions = rows(
                        store, "SELECT COUNT(*) AS n FROM run_transition WHERE run_id = :r",
                        r=key.run_id)[0]["n"]
                    if expected.outcome == "accepted" and action == "delete":
                        assert rows(
                            store, "SELECT COUNT(*) AS n FROM run_lifecycle WHERE run_id = :r",
                            r=key.run_id)[0]["n"] == 0, (
                            "an accepted Delete left a lifecycle row")
                    elif model.revision > revision_before:
                        assert after_transitions == before_transitions + 1, (
                            f"step {index}: an accepted command recorded "
                            f"{after_transitions - before_transitions} transitions")
                    else:
                        assert after_transitions == before_transitions, (
                            f"step {index}: a replay/refused/conflicting command recorded a "
                            "transition")

                    # No command path creates a grade or a score: no zero without proof, and
                    # no duplicate logical result.
                    assert rows(
                        store, "SELECT COUNT(*) AS n FROM submission_grade WHERE run_id = :r",
                        r=key.run_id)[0]["n"] == 0
                    assert rows(
                        store, "SELECT COUNT(*) AS n FROM criterion_score WHERE run_id = :r",
                        r=key.run_id)[0]["n"] == 0

                if model.state == "deleted":
                    assert orch.status(key).state == "deleted", "a deleted run resurrected"
                    assert rows(
                        store, "SELECT COUNT(*) AS n FROM run_tombstone WHERE run_id = :r",
                        r=key.run_id)[0]["n"] == 1
                assert typed_state(store, ORCH_COHORT_ID, other.run_id) == other_snapshot, (
                    "a command addressed to one run mutated another run in the cohort")
            finally:
                store.close()
    finally:
        _restore_env(saved)
