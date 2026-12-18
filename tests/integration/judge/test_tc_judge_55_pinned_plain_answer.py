"""TC-JUDGE-55: a pinned plain answer is judged on its whole text (regression).

A defect fix with no prior TC coverage (CLAUDE.md's defect exception; row added to
`test-plan.md`). Under `judge-prompt/7` the judge reads the answer from the run manifest's
pinned revision and projects it onto the unit's question. A plain document — a text-layer or
synthetic canonical artifact with no question regions — has nothing to project, and the
projection came back *empty* without an error. So once a run had a manifest, the judge
read an empty answer, every quote was "not located", every verdict was uncited, and the
cell escalated. Extraction already read such a paper whole (`extract/worker.py`); the
judge's assembly and its citation gate now do the same.

The world is TC-SMOKE-09's three-unit run (one plain submission, one mcq and one judged
criterion, a one-judge panel), with the manifest frozen before enumeration the way the Start
command pins a run.
"""

from __future__ import annotations

import pytest

from aeh.orch.run_manifest import freeze_manifest, load_manifest
from aeh.store import open_store
from tests.smoke import test_smoke_pipeline as smoke

pytestmark = [pytest.mark.integration]


def test_tc_judge_55_a_pinned_plain_answer_is_judged_on_its_whole_text(
        tmp_data_dir, make_fixture_provider, monkeypatch):
    from aeh.orch import Orchestrator

    enumerate_units = Orchestrator.enumerate_units

    def pin_then_enumerate(self, run_id, *args, **kwargs):
        with self._store.cohort(smoke.COHORT_ID).transaction() as tx:
            freeze_manifest(tx.execute, run_id, "2026-12-18T00:00:00+00:00")
        return enumerate_units(self, run_id, *args, **kwargs)

    monkeypatch.setattr(Orchestrator, "enumerate_units", pin_then_enumerate)
    store = open_store(tmp_data_dir)
    world = smoke._build_world(store, make_fixture_provider())
    manifest = load_manifest(world.handle.query, world.run_id)
    assert manifest is not None and manifest.member(smoke.SUBMISSION_ID).admitted, (
        "fixture: the run carries a frozen manifest admitting the plain paper")

    assert world.orchestrator.start(world.run_id) == "running"
    smoke._record_replies(world)
    result = smoke._drive_composed(world)

    verdicts = [dict(row) for row in world.handle.query(smoke.statement(
        "SELECT judge_id, uncited, evidence_assessment FROM verdict"))]
    assert verdicts, "the judged criterion produced no verdict"
    assert all(not row["uncited"] for row in verdicts), (
        "TC-JUDGE-55: the judge's quote from a pinned plain answer was not located — the "
        f"answer it read was not the paper's text: {verdicts}")
    assert result.status == "complete", (
        f"TC-JUDGE-55: the run did not complete ({result.status}, {result.pause_reason!r})")
    units = [dict(row) for row in world.handle.query(smoke.statement(
        "SELECT stage, origin FROM work_unit WHERE run_id = :r"), r=world.run_id)]
    assert sorted(u["stage"] for u in units) == ["deterministic", "extract", "score"], (
        f"TC-JUDGE-55: a cited, agreeing panel of one widened: {units}")
