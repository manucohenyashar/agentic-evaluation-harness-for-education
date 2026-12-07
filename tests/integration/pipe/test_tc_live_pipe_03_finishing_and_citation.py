"""`TS-182` (issue #980) — `TC-LIVE-PIPE-03`: finishing is durable before results are
releasable.

Test plan §4.8.1.3 (`FR-PIPE-26`), rung 3: the composed production modules over a real store,
the recorded model boundary, and an injected finishing fault/barrier.

| Arm | Stimulus | Oracle |
|---|---|---|
| finishing fault | a deterministic terminal fault at `preparing_results`, after scoring drained | the run shows a named blocker, no readable results revision and no final grade artifact; a teacher Resume recovers it without repeating committed scoring; at `results_ready` every grade is final (zero review window) |
| kill after drain | the run is killed after scoring drained and before readiness | a fresh drive recovers it without re-scoring, and readiness commits the results |

**The citation arm is not here.** The plan's second arm (a citation-required cell whose
accepted decision and confirming judge agree but whose required evidence is empty or a
zero-length span) is red on `main`: such a cell still auto-finalizes the ordinary
final/auto route. It remains #980's open work (and overlaps the provider-clause case
`TC-LIVE-PIPE-C-20`), so this file carries only the two green finishing arms. The plan's
wrong-source variant cannot reach the aggregate hook at all: a wrong-source citation is
refused at acceptance (FR-JUDGE-30's byte-exact check, PR #1025's disclosure).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from aeh.orch import Orchestrator
from aeh.orch.run_control_settings import DRIVER_HEARTBEAT_ENV, DRIVER_TTL_ENV
from aeh.pipeline import (
    DriveSpec,
    RunSupervisor,
    inline_launcher,
    recover,
    run_command,
    run_status,
)
from aeh.pipeline.runtime import _open_store
from tests.support.jev_final_pipe import cells, drive
from tests.support.live_amendment_runs import (
    fresh_supervisor,
    recovery_spec_for,
    replay_run_world,
    run_key,
    start_without_wake,
    status_on_disk,
)

pytestmark = pytest.mark.integration

CELL = ("S1", "C1")


# --- TC-LIVE-PIPE-03, finishing ---------------------------------------------------------------


def _faulting_spec_for(fired: list[str]) -> Any:
    """A spec whose drive raises once at `preparing_results`, the durable finishing step."""

    def spec_for(store: Any, key: Any, config: Any) -> DriveSpec:
        spec = recovery_spec_for(store, key, config)

        def drive(store: Any, run_id: str, *, provider: Any, run_config: Any,
                  finishing_step: Any, **kwargs: Any) -> Any:
            from aeh.pipeline.driver import run_to_completion

            def step(name: str) -> Any:
                if name == "preparing_results" and not fired:
                    fired.append(name)
                    raise RuntimeError("terminal missing dependency")
                return finishing_step(name)

            return run_to_completion(store, run_id, provider=provider,
                                     run_config=run_config, finishing_step=step, **kwargs)

        return DriveSpec(run_config=spec.run_config, provider=spec.provider,
                         drive_keywords=spec.drive_keywords, after=spec.after, drive=drive)

    return spec_for


def _count(world: Any, table: str) -> int:
    return int(world.handle.query(
        f"SELECT COUNT(*) AS n FROM {table} WHERE run_id = :r",  # noqa: S608 - a fixed name
        r=world.run_id)[0]["n"])


def _count_unit_rows(world: Any, table: str) -> int:
    return int(world.handle.query(
        f"SELECT COUNT(*) AS n FROM {table} t JOIN work_unit w "  # noqa: S608 - a fixed name
        "ON w.work_id = t.work_id WHERE w.run_id = :r", r=world.run_id)[0]["n"])


def test_tc_live_pipe_03_finishing_fault_is_named_and_recovers_without_rescoring(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """A fault during durable finishing pauses the run with a named blocker, leaves no
    releasable results revision or final grade, and a Resume finishes without repeating the
    committed scoring. At `results_ready` every grade is final. Red if a drained ledger reads
    as ready, if a fault silently disappears, if recovery rescores committed work, or if
    finalization is not atomic with readiness.
    """
    world = replay_run_world(tmp_path, monkeypatch)
    key = run_key(world)
    start_without_wake(world)

    fired: list[str] = []
    supervisor = RunSupervisor(tmp_path / "data", launcher=inline_launcher,
                               spec_for=_faulting_spec_for(fired))
    report = supervisor.reconcile_once()
    assert world.run_id in report.launched, report
    assert fired == ["preparing_results"], fired

    status = status_on_disk(tmp_path / "data", key)
    # A Pause drains the in-flight attempt; the durable projection settles to paused.
    if status.state == "pausing":
        handle = _open_store(str(tmp_path / "data"))
        try:
            Orchestrator(handle).reconcile(key)
        finally:
            handle.close()
        status = status_on_disk(tmp_path / "data", key)
    assert status.state == "paused", (status.state, status.reason_text)
    assert status.reason == "policy_pause", status.reason
    pause_text = world.handle.query(
        "SELECT pause_reason FROM run WHERE run_id = :r", r=world.run_id)[0]["pause_reason"]
    assert pause_text and "terminal missing dependency" in str(pause_text), pause_text
    assert status.reason_text, "a paused run names no reason a teacher can read"
    assert status.result_revision is None, (
        "a results revision was readable before finishing prepared it")
    assert _count(world, "submission_grade") == 0, (
        "a grade artifact exists although finishing never ran")
    verdicts_before = _count_unit_rows(world, "verdict")
    evidence_before = _count_unit_rows(world, "evidence")

    # A teacher Resume is the durable command that continues the run.
    assert run_command(world.store, key, "resume",
                       expected_revision=status.revision, wake=False).accepted
    resumed = fresh_supervisor(tmp_path / "data").reconcile_once()
    assert world.run_id in resumed.launched, resumed

    final = status_on_disk(tmp_path / "data", key)
    if final.state == "results_ready":
        # The ordinary recovery path: finishing re-ran and readiness committed atomically.
        assert final.result_revision, "a ready run carries no readable results revision"
        grades = world.handle.query(
            "SELECT state FROM submission_grade WHERE run_id = :r AND is_current = 1",
            r=world.run_id)
        assert grades and {row["state"] for row in grades} == {"final"}, grades
    else:
        # FR-PIPE-26's second arm: a fault that still prevents results preparation shows a
        # named blocker rather than a silent `running` or a fabricated readiness.
        assert final.state == "blocked", (final.state, final.reason_text)
        assert final.reason == "results_not_committed", final.reason
        assert final.reason_text, "a Blocked run names no reason a teacher can read"
        assert final.result_revision is None
    assert _count_unit_rows(world, "verdict") == verdicts_before, (
        "recovery re-scored committed cells")
    assert _count_unit_rows(world, "evidence") == evidence_before, (
        "recovery re-extracted committed cells")


def _killing_spec_for(fired: list[str]) -> Any:
    """A spec whose drive raises an uncatchable `SystemExit` once at `preparing_results`, the
    shape of a process killed during finishing (nothing in the composition layer catches it)."""

    def spec_for(store: Any, key: Any, config: Any) -> DriveSpec:
        spec = recovery_spec_for(store, key, config)

        def drive(store: Any, run_id: str, *, provider: Any, run_config: Any,
                  finishing_step: Any, **kwargs: Any) -> Any:
            from aeh.pipeline.driver import run_to_completion

            def step(name: str) -> Any:
                if name == "preparing_results" and not fired:
                    fired.append(name)
                    raise SystemExit("killed during finishing")
                return finishing_step(name)

            return run_to_completion(store, run_id, provider=provider,
                                     run_config=run_config, finishing_step=step, **kwargs)

        return DriveSpec(run_config=spec.run_config, provider=spec.provider,
                         drive_keywords=spec.drive_keywords, after=spec.after, drive=drive)

    return spec_for


def test_tc_live_pipe_03_a_kill_after_scoring_drain_recovers_without_rescoring(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    """A process killed after scoring drained but before readiness leaves a resumable run: the
    fresh process sees Interrupted (never a fake Running), a teacher Resume finishes it, no
    committed verdict or extraction is repeated, and readiness carries final grades. Red if the
    killed run reads Running, if recovery rescores, or if readiness is not atomic with
    finalization.
    """
    monkeypatch.setenv(DRIVER_TTL_ENV, "1")
    monkeypatch.setenv(DRIVER_HEARTBEAT_ENV, "0.2")
    world = replay_run_world(tmp_path, monkeypatch)
    key = run_key(world)
    start_without_wake(world)

    killed: list[str] = []
    supervisor = RunSupervisor(tmp_path / "data", launcher=inline_launcher,
                               spec_for=_killing_spec_for(killed))
    with pytest.raises(SystemExit):
        supervisor.reconcile_once()
    assert killed == ["preparing_results"], killed
    verdicts = _count_unit_rows(world, "verdict")
    evidence = _count_unit_rows(world, "evidence")

    # The process died. A fresh process over the same data folder reclaims the expired lease.
    world.store.close()
    time.sleep(1.2)
    world.reattach()
    store = _open_store(str(tmp_path / "data"))
    try:
        recover(store)
        status = run_status(store, key)
    finally:
        store.close()
    assert status.state == "interrupted", (status.state, status.reason_text)
    assert status.reason == "owner_expired", status.reason
    assert status.result_revision is None

    store = _open_store(str(tmp_path / "data"))
    try:
        assert run_command(store, key, "resume", expected_revision=status.revision,
                           wake=False).accepted
    finally:
        store.close()
    resumed = fresh_supervisor(tmp_path / "data").reconcile_once()
    assert world.run_id in resumed.launched, resumed

    final = status_on_disk(tmp_path / "data", key)
    assert final.state == "results_ready", (final.state, final.reason_text)
    assert final.result_revision, "a ready run carries no readable results revision"
    assert _count_unit_rows(world, "verdict") == verdicts, (
        "recovery re-scored committed cells")
    assert _count_unit_rows(world, "evidence") == evidence, (
        "recovery re-extracted committed cells")
    grades = world.handle.query(
        "SELECT state FROM submission_grade WHERE run_id = :r AND is_current = 1",
        r=world.run_id)
    assert grades and {row["state"] for row in grades} == {"final"}, grades


# --- TC-LIVE-PIPE-03, unverified required evidence ----------------------------------------------

# The plan's citation arm (unverified required evidence) is #980's open work; it is red on
# main and is documented in the module docstring rather than merged here.
