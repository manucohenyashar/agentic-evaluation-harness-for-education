"""`TC-LIVE-REQ-06` — `M-PIPE → M-DET`: one typed score+completion only where eligible.

Test plan §4.8.1.5 (real `Requires` pairs), issue #981 (TS-183). Traces to
`FR-DET-12`/`FR-DET-14`/`NFR-DET-04`; relied-on clauses `CT-DET-16`, `CT-DET-17`; rung 3,
P0.

The pipeline executes the run's nonresponse units. For an authorised blank leaf the typed
zero and the unit's completion commit together, with no extraction, judge or verdict — the
zero never goes through ordinary judgment. For a stale/missing fact the unit does not score
and does not complete: no band, no lowest band, no judged fallback. One typed score and one
completion exist, on the eligible leaf only.

**Written ahead.** The issue body says "Written ahead of implementation: yes", and this case
is genuinely blocked: the executing worker (`aeh.det:NonresponseWorker`) is #996's, still
open (PR #1029 unmerged). The test carries `writtenahead` and a `WRITTEN_AHEAD_BLOCKERS`
entry keyed on that symbol; it fails today with `NotImplementedYet` naming #996, and runs
green — without an edit — the moment the worker lands.

**Fixture.** The world is the real intake of `tests/support/live_blank_intake.py`: two
admitted blank papers. The stale arm deletes one paper's recorded facts after the manifest
pinned them, which the schema permits (NFR-INGEST-09 leaves deletion open) and which is the
"stale/missing" input `score_nonresponse` refuses. The manifest is pinned by the production
`freeze_manifest` the Start command calls; the run is left unmanaged so the worker's
completion guard has no driver authority to satisfy.

Isolation: rung 3 — real intake, real manifest, real worker, real store; no model call is
made by this path.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from aeh.conf import CohortRef, resolve_run_config
from aeh.det.nonresponse import NA_NO_FACT, ConfirmedBlankScore, NotApplicable
from aeh.orch import Orchestrator
from aeh.orch.run_manifest import freeze_manifest
from tests.support.conf_builders import EDGE_JUDGE, edge_cfg
from tests.support.impl import require
from tests.support.live_blank_intake import (
    AREAS,
    COHORT,
    IntakeWorld,
    blank_region,
    page_png,
    sheet_transcript,
)

pytestmark = [pytest.mark.integration, pytest.mark.writtenahead]

QUESTIONS = ("Q1", "Q2")
_RUN_ID = "run-live-req-06"


def _unit(world: IntakeWorld, run_id: str, submission_id: str, criterion_id: str) -> Any:
    row = world.handle.query(
        "SELECT work_id FROM work_unit WHERE run_id = :r AND submission_id = :s "
        "AND criterion_id = :c AND stage = 'nonresponse'",
        r=run_id, s=submission_id, c=criterion_id)[0]
    return SimpleNamespace(work_id=row["work_id"], run_id=run_id,
                           submission_id=submission_id, criterion_id=criterion_id)


def test_tc_live_req_06_nonresponse_stage_scores_only_eligible_leaves(tmp_data_dir,
                                                                     monkeypatch):
    """`TC-LIVE-REQ-06` (CT-DET-16/17, rung 3): the authorised leaf commits the typed zero
    with its completion; the stale leaf commits neither and is never judged."""
    worker_class = require("aeh.det", "NonresponseWorker", issue="#996")

    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = IntakeWorld(tmp_data_dir, "req06", kinds=("open", "open"))
    try:
        world.register_form(QUESTIONS)
        regions = (blank_region("Q1", AREAS["Q1"]), blank_region("Q2", AREAS["Q2"]))
        authorized = world.submit(world.put(page_png(), sheet_transcript(*regions)),
                                  name="authorized.png")
        stale = world.submit(
            world.put(page_png(), sheet_transcript(*regions, name="bao-w")),
            name="stale.png")
        for report in (authorized, stale):
            assert report.ingest_status == "ok", (report.gates, report.ingest_status)
        assert {f.state for f in world.facts(authorized.submission_id,
                                             authorized.document_id)} == {"confirmed_blank"}

        resolved = resolve_run_config(
            edge_cfg(panel=(EDGE_JUDGE,), **{"HARNESS_DECISION_ENGINE": "off"}),
            CohortRef(cohort_id=COHORT, consent_class="synthetic"),
        )
        run_id = Orchestrator(world.store).create_run(
            COHORT, world.version, resolved, run_id=_RUN_ID)
        with world.handle.transaction() as tx:
            manifest = freeze_manifest(tx.execute, run_id, "2026-12-04T00:00:00+00:00")
        assert manifest is not None
        assert manifest.blank_policy.startswith("blank-evidence/"), manifest.blank_policy

        # The stale arm: the facts the manifest pinned are gone, so nothing can authorise
        # the zero at execution time.
        with world.handle.transaction() as tx:
            tx.execute("DELETE FROM answer_fact WHERE submission_id = :s",
                       s=stale.submission_id)

        Orchestrator(world.store).enumerate_units(run_id)
        planned = [dict(row) for row in world.handle.query(
            "SELECT submission_id, criterion_id, stage FROM work_unit "
            "WHERE run_id = :r ORDER BY submission_id, criterion_id", r=run_id)]
        assert {row["stage"] for row in planned} == {"nonresponse"}, planned
        assert len(planned) == 4, planned

        worker = worker_class(world.store)

        eligible = worker.score_unit(_unit(world, run_id, authorized.submission_id, "C1"))
        assert isinstance(eligible, ConfirmedBlankScore), (
            f"the authorised leaf produced {eligible!r}; the pinned fact must authorise the "
            "typed zero (FR-DET-12)")
        assert eligible.kind == "confirmed_blank"
        assert eligible.band is None and eligible.points == 0.0
        assert eligible.judge_count == 0

        refused = worker.score_unit(_unit(world, run_id, stale.submission_id, "C1"))
        assert isinstance(refused, NotApplicable), (
            f"the stale leaf produced {refused!r}; a missing fact must never become a zero "
            "or a band (FR-DET-14, CT-DET-17)")
        assert refused.reason == NA_NO_FACT, refused.reason

        # One typed score and one completion, on the eligible leaf only.
        scores = [dict(row) for row in world.handle.query(
            "SELECT submission_id, criterion_id, band, points, routing, state, score_kind, "
            "judge_count FROM criterion_score WHERE run_id = :r", r=run_id)]
        assert len(scores) == 1, scores
        assert scores[0]["submission_id"] == authorized.submission_id
        assert scores[0]["score_kind"] == "confirmed_blank"
        assert scores[0]["band"] is None and float(scores[0]["points"]) == 0.0
        assert (scores[0]["state"], scores[0]["routing"],
                int(scores[0]["judge_count"])) == ("final", "auto", 0)

        done = {(row["submission_id"], row["criterion_id"]): row["status"]
                for row in world.handle.query(
                    "SELECT submission_id, criterion_id, status FROM work_unit "
                    "WHERE run_id = :r", r=run_id)}
        assert done[(authorized.submission_id, "C1")] == "done"
        assert done[(stale.submission_id, "C1")] != "done", (
            "the stale leaf's unit completed without a score: score and completion must "
            "commit together (FR-PIPE-24)")
        assert done[(stale.submission_id, "C2")] != "done", (
            "the stale paper's second unit completed without a score")
        assert done[(authorized.submission_id, "C2")] != "done", (
            "an unexecuted authorised unit completed without its score")

        # No judged fallback for a confirmed blank: no extraction, no verdict.
        assert not world.handle.query(
            "SELECT 1 FROM work_unit WHERE run_id = :r AND stage IN ('extract', 'score')",
            r=run_id), "the blank scope was sent through ordinary judgment"
        assert not world.handle.query(
            "SELECT 1 FROM verdict v JOIN work_unit w ON w.work_id = v.work_id "
            "WHERE w.run_id = :r", r=run_id), "a verdict exists for a confirmed blank"
    finally:
        world.close()
