"""Shared world for the TS-181 live regressions (`TC-LIVE-ORCH-01..05`, `TC-LIVE-FUZZ-02`).

These cases sit at **rung 2**: a real `Orchestrator`, the real cohort SQLite file and the
injected `FrozenClock`. Nothing here stands in for the store (§4.2 forbids it); the fixture
seeds only what `M-INGEST`/`M-PKG` would have written (the `tests/support/orch_run`
precedent), and every behavioural assertion is made through the shipped M-ORCH doors.

The hand-authored `COMMAND_TABLE` below is copied from design §4.8.5's lifecycle decision
oracle, **not** from `aeh.orch.run_control_types.TRANSITIONS`. The sweep compares production
against it; importing the production table would make the comparison vacuous. `None` means
"refuse with no lifecycle change" — the design's `—` — while an accepted action names the
state acceptance records.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Sequence

from aeh.conf import CohortRef, resolve_run_config
from aeh.orch import Orchestrator, RunKey, delete_confirmation
from aeh.store import open_store
from tests.support.conf_builders import EDGE_PANEL_3, edge_cfg
from tests.support.clock import FrozenClock
from tests.support.orch_run import ORCH_COHORT_ID, seed_cohort, seed_package

#: The design's assumed starting intervals (§4.8.5), pinned so no ambient value moves a
#: boundary under a case.
TTL_S = 20.0
HEARTBEAT_S = 5.0
PICKUP_S = 60.0
NO_HEADWAY_S = 60.0
MAX_WAIT_S = 900.0
STEP_S = 5.0

#: The run-scoped tables a refused/foreign write must leave untouched (CT-ORCH-37). The
#: `run_manifest*` pair is included because a stale writer must not re-pin the frozen scope.
SNAPSHOT_TABLES = (
    "work_unit",
    "run_attempt",
    "run_lifecycle",
    "criterion_score",
    "submission_grade",
    "run_transition",
    "run_command",
    "run_manifest",
    "run_manifest_member",
)

#: Design §4.8.5's lifecycle decision oracle. States are the table's rows; `None` is `—`
#: (a refusal), and `NO_TRANSITION` is the design's "No extra transition" cell. The plan
#: (§4.8.1.3, line 609) says those same-state cells are asserted as "no extra work/state
#: transition rather than inventing a return code": the sweep therefore allows either a
#: refusal or an accepted idempotent no-op there, but requires the lifecycle and the
#: transition audit to hold still.
NO_TRANSITION = "no_transition"

COMMAND_TABLE: dict[str, dict[str, str | None]] = {
    "queued": {
        "pause": "paused", "resume": None, "stop": "stopped", "cancel": "cancelled",
        "delete": None,
    },
    "running": {
        "pause": "pausing", "resume": None, "stop": "stopping", "cancel": "cancelling",
        "delete": None,
    },
    "finishing": {
        "pause": "pausing", "resume": None, "stop": "stopping", "cancel": "cancelling",
        "delete": None,
    },
    "pausing": {
        "pause": NO_TRANSITION, "resume": None, "stop": "stopping", "cancel": "cancelling",
        "delete": None,
    },
    "stopping": {
        "pause": None, "resume": None, "stop": NO_TRANSITION, "cancel": "cancelling",
        "delete": None,
    },
    "cancelling": {
        "pause": None, "resume": None, "stop": None, "cancel": NO_TRANSITION, "delete": None,
    },
    "paused": {
        "pause": NO_TRANSITION, "resume": "queued", "stop": "stopped", "cancel": "cancelled",
        "delete": "deleted",
    },
    "interrupted": {
        "pause": None, "resume": "queued", "stop": "stopped", "cancel": "cancelled",
        "delete": "deleted",
    },
    "blocked": {
        "pause": None, "resume": "queued", "stop": "stopped", "cancel": "cancelled",
        "delete": "deleted",
    },
    "stopped": {
        "pause": None, "resume": "queued", "stop": NO_TRANSITION, "cancel": "cancelled",
        "delete": "deleted",
    },
    "results_ready": {
        "pause": None, "resume": None, "stop": None, "cancel": None, "delete": "deleted",
    },
    "failed": {
        "pause": None, "resume": None, "stop": None, "cancel": None, "delete": "deleted",
    },
    "cancelled": {
        "pause": None, "resume": None, "stop": None, "cancel": NO_TRANSITION,
        "delete": "deleted",
    },
    "deleted": {
        "pause": None, "resume": None, "stop": None, "cancel": None, "delete": None,
    },
}

#: The states whose projection keeps an accepted command's state visible only while an
#: attempt is active; a run with nothing in flight projects straight through them.
IN_FLIGHT_STATES = frozenset({"pausing", "stopping", "cancelling"})

DEFAULT_SUBMISSIONS = ("SYN-001",)
DEFAULT_CRITERIA = ({"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"},)


def pin_intervals(monkeypatch: Any, *, step_s: float = STEP_S) -> None:
    """Pin every run-control interval through the seam-3 knobs."""
    monkeypatch.setenv("HARNESS_ORCH_DRIVER_TTL_S", str(TTL_S))
    monkeypatch.setenv("HARNESS_ORCH_DRIVER_HEARTBEAT_S", str(HEARTBEAT_S))
    monkeypatch.setenv("HARNESS_ORCH_PICKUP_DEADLINE_S", str(PICKUP_S))
    monkeypatch.setenv("HARNESS_ORCH_NO_HEADWAY_S", str(NO_HEADWAY_S))
    monkeypatch.setenv("HARNESS_ORCH_MAX_WAIT_S", str(MAX_WAIT_S))
    monkeypatch.setenv("HARNESS_ORCH_STEP_DEADLINE_S", str(step_s))
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)


def cfg_for(cohort_id: str, *, profile: str = "edge-local", panel: Any = None) -> Any:
    """A resolved `RunConfig` naming `cohort_id` over the given profile/panel."""
    return resolve_run_config(
        edge_cfg(HARNESS_PROFILE=profile, panel=panel or EDGE_PANEL_3),
        CohortRef(cohort_id=cohort_id, consent_class="synthetic"),
    )


def build_world(
    tmp_data_dir: Any,
    *,
    clock: FrozenClock | None = None,
    submissions: Sequence[str] = DEFAULT_SUBMISSIONS,
    criteria: Sequence[dict[str, Any]] = DEFAULT_CRITERIA,
    cohort_id: str = ORCH_COHORT_ID,
    run_id: str = "run-live-orch",
    package_id: str = "pkg-orch",
) -> tuple[Any, Orchestrator, RunKey, str]:
    """Seed the cohort/package and create one run; return `(store, orchestrator, key, version)`.

    The run is born `pending` and unmanaged. A case makes it managed with its first
    `command` (Start/Resume), which is also where `FR-ORCH-52`'s manifest is pinned.
    """
    clock = clock or FrozenClock()
    store = open_store(tmp_data_dir)
    seed_cohort(store, submissions, cohort_id=cohort_id)
    version = seed_package(store, criteria, package_id=package_id)
    orchestrator = Orchestrator(store, clock=clock, wall_clock=clock.now)
    orchestrator.create_run(cohort_id, version, cfg_for(cohort_id), run_id=run_id)
    return store, orchestrator, RunKey(cohort_id, run_id), version


def new_run(
    orchestrator: Orchestrator,
    version: str,
    run_id: str,
    *,
    cohort_id: str = ORCH_COHORT_ID,
) -> RunKey:
    """Create one more run in an already-seeded cohort."""
    orchestrator.create_run(cohort_id, version, cfg_for(cohort_id), run_id=run_id)
    return RunKey(cohort_id, run_id)


def rows(store: Any, sql: str, cohort_id: str = ORCH_COHORT_ID, **params: Any) -> list[Any]:
    """One query on a cohort file, for assertions the Orchestrator has no read for."""
    return store.cohort(cohort_id).query(sql, **params)


def typed_state(store: Any, cohort_id: str, run_id: str) -> dict[str, list[tuple]]:
    """The run's stored typed state, table by table, in row order.

    The snapshot is the CT-ORCH-37 differential: a refused stale/foreign write must leave
    every tuple exactly as it was. `SELECT *` keeps the projection tied to the schema the
    real writers produced rather than a hand-listed subset that could miss a column.
    """
    handle = store.cohort(cohort_id)
    return {
        table: [tuple(row) for row in handle.query(
            f"SELECT * FROM {table} WHERE run_id = :r ORDER BY rowid", r=run_id)]
        for table in SNAPSHOT_TABLES
    }


def issue(
    orchestrator: Orchestrator, key: RunKey, action: str, command_id: str, revision: int,
    confirmation: str | None = None,
) -> Any:
    return orchestrator.command(key, action, command_id, revision, confirmation=confirmation)


def drive_units(orchestrator: Orchestrator, key: RunKey, lease: Any) -> int:
    """Enumerate the run and complete every unit it can claim; return the number completed."""
    with orchestrator.driving(lease):
        orchestrator.enumerate_units(key.run_id)
    completed = 0
    for _ in range(8):
        round_completed = 0
        for stage in ("extract", "score", "deterministic", "nonresponse"):
            attempts = orchestrator.claim(key, lease.generation, stage, 16)
            for attempt in attempts:
                orchestrator.complete(attempt.work_id, attempt=attempt)
                round_completed += 1
        completed += round_completed
        if not round_completed:
            break
    return completed


def drive_to(
    orchestrator: Orchestrator,
    key: RunKey,
    state: str,
    clock: FrozenClock,
    store: Any,
) -> tuple[int, Any | None, Any | None]:
    """Drive a fresh run to `state` through the shipped doors.

    Returns `(revision, lease, attempt)`: the status revision a client would send back, and
    the driver lease/attempt when the state needs one to stay projected (pausing/stopping/
    cancelling keep an admitted attempt in flight).
    """
    run_id = key.run_id
    if state == "queued":
        assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
    elif state in {"running", "pausing", "stopping", "cancelling", "finishing",
                   "results_ready", "failed"}:
        assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
        lease = orchestrator.acquire_driver(key, f"driver-{run_id}")
        if state in IN_FLIGHT_STATES:
            attempts = orchestrator.claim(key, lease.generation, "extract", 1)
            assert attempts, f"fixture: no extract unit to keep {state} projected"
            revision = orchestrator.status(key).revision
            assert issue(orchestrator, key, {
                "pausing": "pause", "stopping": "stop", "cancelling": "cancel"}[state],
                f"{run_id}-{state}", revision).accepted
            return orchestrator.status(key).revision, lease, attempts[0]
        if state == "running":
            return orchestrator.status(key).revision, lease, None
        if state == "failed":
            orchestrator.fail_run(lease, "policy_pause")
            return orchestrator.status(key).revision, None, None
        assert drive_units(orchestrator, key, lease) > 0, "fixture: the run planned no units"
        assert orchestrator.status(key).state == "finishing", (
            f"fixture: scoring drained into {orchestrator.status(key).state!r}, not finishing")
        if state == "finishing":
            return orchestrator.status(key).revision, lease, None
        with orchestrator.driving(lease):
            with store.cohort(key.cohort_id).transaction() as tx:
                orchestrator.commit_results_ready(tx, run_id, "rev-1")
        return orchestrator.status(key).revision, None, None
    elif state == "paused":
        assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
        assert issue(orchestrator, key, "pause", f"{run_id}-pause", 1).accepted
    elif state == "interrupted":
        assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
        orchestrator.acquire_driver(key, f"driver-{run_id}")
        clock.advance(TTL_S + 1)
        assert orchestrator.reconcile(key).state == "interrupted"
    elif state == "blocked":
        assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
        clock.advance(PICKUP_S + 1)
        assert orchestrator.reconcile(key).state == "blocked"
    elif state == "stopped":
        assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
        assert issue(orchestrator, key, "stop", f"{run_id}-stop", 1).accepted
    elif state == "cancelled":
        assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
        assert issue(orchestrator, key, "cancel", f"{run_id}-cancel", 1).accepted
    elif state == "deleted":
        assert issue(orchestrator, key, "start", f"{run_id}-start", 0).accepted
        assert issue(orchestrator, key, "stop", f"{run_id}-stop", 1).accepted
        receipt = orchestrator.command(
            key, "delete", f"{run_id}-delete", 2,
            confirmation=delete_confirmation(key, 2))
        assert receipt.accepted and receipt.state == "deleted", receipt
    else:
        raise AssertionError(f"unknown state {state!r}")
    return orchestrator.status(key).revision, None, None


class UnavailableStorage:
    """A context manager that makes the orchestrator's control-storage door fail.

    The fault is injected at `_cohort_of`, the single read/write door `_control_storage`
    guards, so `status`, `claim` and `authorize_release` all see a storage failure rather
    than a state. This is the plan's "simulate unavailable storage" seam, not a fake store.
    """

    def __init__(self, orchestrator: Orchestrator) -> None:
        self._orchestrator = orchestrator
        self._original: Any = None

    def __enter__(self) -> "UnavailableStorage":
        self._original = self._orchestrator._cohort_of

        def _boom(_key: RunKey) -> Any:
            raise sqlite3.OperationalError("disk I/O error")

        self._orchestrator._cohort_of = _boom  # type: ignore[method-assign]
        return self

    def __exit__(self, *exc: Any) -> None:
        self._orchestrator._cohort_of = self._original  # type: ignore[method-assign]


__all__ = [
    "COMMAND_TABLE",
    "DEFAULT_CRITERIA",
    "DEFAULT_SUBMISSIONS",
    "HEARTBEAT_S",
    "IN_FLIGHT_STATES",
    "MAX_WAIT_S",
    "NO_HEADWAY_S",
    "NO_TRANSITION",
    "ORCH_COHORT_ID",
    "PICKUP_S",
    "SNAPSHOT_TABLES",
    "STEP_S",
    "TTL_S",
    "UnavailableStorage",
    "build_world",
    "cfg_for",
    "drive_to",
    "drive_units",
    "issue",
    "new_run",
    "pin_intervals",
    "rows",
    "typed_state",
]
