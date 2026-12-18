"""`TC-ORCH-63` — a run started directly with `Orchestrator.start()` is pinned first (FR-ORCH-52).

Regression for a defect found while clearing the carried-over reds. Since `judge-prompt/7`
became the only contract, extraction and judging read each answer from the run manifest's
admitted revision (`pinned_document`). A Start *command* pins the manifest (`_adopt`), but a
run started with `Orchestrator.start()` directly was never pinned unless its caller did it by
hand: `conform/local_check.py` did, `conform/live_acceptance.py` (the paid acceptance check)
did not. Every judged unit of an unpinned run quarantines with "the grading run has no pinned
answer", and the run still completes with no judged score: the silent-failure shape.

`start()` itself does not pin, on purpose: a manifest frozen at start excludes papers added to
the cohort later, which is FR-ORCH-52's rule for a commanded run and would change the meaning
of every direct-start caller. So the fix is one door, `pin_new_run`, and two arms:

a. the door works: a direct start pinned through it grades every judged cell over the
   committed F-DEV-PIPE recordings, with a `frozen` manifest;
b. every direct start in `src/` goes through it: each function that calls an orchestrator's
   `start(` also calls `pin_new_run` (or is the command path, which pins in `_adopt`).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from aeh.orch.run_manifest import pin_new_run
from tests.support.e2e_world import SynthWorld
from tests.support.pipe_world import drive_composed, replay_world

pytestmark = [pytest.mark.integration]

SRC = Path(__file__).resolve().parents[3] / "src" / "aeh"
#: Modules that start runs through the Start command (`run_commands._adopt` pins) or that
#: define `start` itself.
COMMAND_PATH = {"orch/run_commands.py", "orch/run_lifecycle.py", "orch/__init__.py"}


def _manifest(world) -> list[dict]:  # noqa: ANN001
    return [dict(row) for row in world.handle.query(
        "SELECT run_id, kind FROM run_manifest WHERE run_id = :r", r=world.run_id)]


@pytest.fixture
def unpinned_world(tmp_path, monkeypatch):
    """A replay world whose `build_run` does NOT pin, like a direct-start caller."""
    monkeypatch.setattr(SynthWorld, "pin_run_manifest", lambda self: None, raising=False)
    world = replay_world(tmp_path / "data", monkeypatch=monkeypatch)
    yield world
    world.store.close()


def test_tc_orch_63_a_a_direct_start_pinned_by_the_door_scores_every_judged_cell(
        unpinned_world, monkeypatch):
    world = unpinned_world
    # The door is called where a direct-start caller calls it: after create_run, before the
    # run has units.
    from aeh.orch import Orchestrator

    enumerate_units = Orchestrator.enumerate_units

    def pin_then_enumerate(self, run_id, *args, **kwargs):
        pin_new_run(world.handle, run_id)
        return enumerate_units(self, run_id, *args, **kwargs)

    monkeypatch.setattr(Orchestrator, "enumerate_units", pin_then_enumerate)
    world.build_run()
    assert [row["kind"] for row in _manifest(world)] == ["frozen"], (
        "pin_new_run before the units exist writes the frozen manifest a Start writes")
    again = pin_new_run(world.handle, world.run_id)
    assert again is not None and len(_manifest(world)) == 1, "the pin is insert-once"

    world.start_run()
    result = drive_composed(world)
    assert result.status == "complete", f"the run did not complete: {result.status}"
    quarantined = world.handle.query(
        "SELECT stage, criterion_id, last_error FROM work_unit WHERE status = 'quarantined'")
    assert not quarantined, (
        "units quarantined on a directly started, pinned run: "
        f"{[dict(row) for row in quarantined][:3]}")
    scored = {(row["submission_id"], row["criterion_id"]) for row in world.handle.query(
        "SELECT submission_id, criterion_id FROM criterion_score")}
    assert len(scored) == 9, f"expected 3 papers x 3 criteria scored, got {sorted(scored)}"


def _direct_start_sites() -> list[tuple[str, str, bool]]:
    """(module, function, pins) for every function in `src/aeh` that calls `<orch...>.start(`."""
    sites = []
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC).as_posix()
        if rel in COMMAND_PATH:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            calls = [c for c in ast.walk(node) if isinstance(c, ast.Call)]
            starts = [c for c in calls if isinstance(c.func, ast.Attribute)
                      and c.func.attr == "start" and isinstance(c.func.value, ast.Name)
                      and "orch" in c.func.value.id.lower()]
            if not starts:
                continue
            names = {c.func.id if isinstance(c.func, ast.Name) else
                     c.func.attr if isinstance(c.func, ast.Attribute) else "" for c in calls}
            sites.append((rel, node.name, bool(names & {"pin_new_run", "_pin_manifest"})))
    return sites


def test_tc_orch_63_b_every_direct_start_in_src_pins_first():
    sites = _direct_start_sites()
    assert sites, "the census found no direct start at all: the scanner is blind"
    unpinned = [f"{module}::{function}" for module, function, pins in sites if not pins]
    assert not unpinned, (
        "TC-ORCH-63: these functions start a run with Orchestrator.start() and never pin its "
        f"manifest, so a /7 run grades no region-marked answer: {unpinned}. Call "
        "aeh.orch.run_manifest.pin_new_run after create_run and before start (FR-ORCH-52).")
