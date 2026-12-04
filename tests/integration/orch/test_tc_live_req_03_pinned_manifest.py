"""`TC-LIVE-REQ-03` — `M-ORCH → M-INGEST`: the manifest tracks pinned facts, never replacement.

Test plan §4.8.1.5 (real `Requires` pairs), issue #981 (TS-183). Traces to
`FR-INGEST-44`/`FR-ORCH-52`; relied-on clauses `CT-INGEST-24`, `CT-INGEST-25`,
`CT-INGEST-26`; rung 2–3, P0.

Real intake produces three papers — one clean admitted blank, one parked for identity, one
mismatched assessment — and the run pins its manifest from that state. Then the clean
paper's document is replaced by a new revision that records no facts. The manifest, the
admitted set and the planned nonresponse work must still come from the **pinned** revision's
facts:

* expected membership names all three papers; admitted membership only the clean one;
* the parked paper keeps its identity hold, the mismatched paper its intake hold;
* only the clean paper's pinned questions get nonresponse units — no extraction, no judging,
  and none for a parked or mismatched paper;
* replacing the source changes neither the manifest nor the plan; a Resume is refused with
  `pinned_source_changed` while the pinned work is unfinished.

Red if the planner rereads the cohort, if a replacement revision's (absent) facts are
substituted, or if a parked/mismatched paper gets work.

**Disclosed pinning.** `freeze_manifest` is called directly with the cohort transaction the
production Start command uses; the run is left unmanaged so the plan can be read without a
driver lease. `enumerate_units` is M-ORCH's own planner.

Isolation: rung 2–3 — real Tier C/P SQLite, real intake, real local pixel check, real
manifest and enumeration.
"""

from __future__ import annotations

import pytest

from aeh.conf import CohortRef, resolve_run_config
from aeh.orch import Orchestrator
from aeh.orch.run_manifest import (
    PINNED_SOURCE_CHANGED,
    freeze_manifest,
    load_manifest,
    replay_hold,
)
from tests.support.conf_builders import EDGE_JUDGE, edge_cfg
from tests.support.live_blank_intake import (
    AREAS,
    COHORT,
    IntakeWorld,
    blank_region,
    page_png,
    sheet_transcript,
)

pytestmark = pytest.mark.integration

QUESTIONS = ("Q1", "Q2")
_RUN_ID = "run-live-req-03"


def _blank_regions() -> tuple[str, str]:
    return (
        blank_region("Q1", AREAS["Q1"]),
        blank_region("Q2", AREAS["Q2"]),
    )


def _units(handle, run_id: str) -> list[dict]:
    return [dict(row) for row in handle.query(
        "SELECT work_id, submission_id, criterion_id, stage FROM work_unit "
        "WHERE run_id = :r ORDER BY submission_id, criterion_id, stage", r=run_id)]


def test_tc_live_req_03_manifest_and_plan_track_pinned_facts(tmp_data_dir, monkeypatch):
    """`TC-LIVE-REQ-03` (CT-INGEST-24/25/26, rung 2–3): a replaced source cannot change what
    the run grades or which leaves are nonresponse work."""
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = IntakeWorld(tmp_data_dir, "req03", kinds=("open", "open"))
    try:
        world.register_form(QUESTIONS)
        regions = _blank_regions()

        clean = world.submit(world.put(page_png(), sheet_transcript(*regions)),
                             name="clean.png")
        assert clean.ingest_status == "ok", (clean.gates, clean.ingest_status)
        parked = world.submit(
            world.put(page_png(), sheet_transcript(*regions, name="unlisted-student")),
            name="parked.png")
        assert parked.gates["v3"] != "pass" and parked.ingest_status != "ok", (
            parked.gates, parked.ingest_status)
        mismatched = world.submit(
            world.put(page_png(), sheet_transcript(
                *regions, name="bao-w", printed="A different examination")),
            name="mismatched.png")
        assert mismatched.gates["v4"] != "match" and mismatched.ingest_status != "ok", (
            mismatched.gates, mismatched.ingest_status)

        clean_facts = world.facts(clean.submission_id, clean.document_id)
        assert {fact.state for fact in clean_facts} == {"confirmed_blank"}
        pinned_facts = tuple((fact.question_id, fact.fact_id) for fact in clean_facts)

        resolved = resolve_run_config(
            edge_cfg(panel=(EDGE_JUDGE,), **{"HARNESS_DECISION_ENGINE": "off"}),
            CohortRef(cohort_id=COHORT, consent_class="synthetic"),
        )
        orchestrator = Orchestrator(world.store)
        run_id = orchestrator.create_run(COHORT, world.version, resolved, run_id=_RUN_ID)

        with world.handle.transaction() as tx:
            manifest = freeze_manifest(tx.execute, run_id, "2026-12-04T00:00:00+00:00")
        assert manifest is not None

        expected = set(manifest.expected)
        assert expected == {clean.submission_id, parked.submission_id,
                            mismatched.submission_id}, (
            f"the manifest expects {expected!r}; every paper the class held at the pin is "
            "expected (FR-ORCH-52)")
        assert manifest.admitted == (clean.submission_id,), manifest.admitted

        clean_member = manifest.member(clean.submission_id)
        assert clean_member is not None
        assert clean_member.source_revision == clean.document_id
        assert clean_member.blank_facts == pinned_facts, (
            f"the clean paper's pinned blank facts are {clean_member.blank_facts!r}, "
            f"expected {pinned_facts!r} (CT-INGEST-24)")
        assert clean_member.nonresponse_questions == frozenset(QUESTIONS)

        parked_member = manifest.member(parked.submission_id)
        mismatched_member = manifest.member(mismatched.submission_id)
        assert parked_member is not None and not parked_member.admitted
        assert parked_member.hold_reason == "identity_triage", parked_member.hold_reason
        assert mismatched_member is not None and not mismatched_member.admitted
        assert mismatched_member.hold_reason == "ingest_unmatched_assessment", (
            mismatched_member.hold_reason)
        assert parked_member.blank_facts == () and mismatched_member.blank_facts == ()

        # The plan: nonresponse work only, only for the clean paper's pinned questions.
        orchestrator.enumerate_units(run_id)
        before = _units(world.handle, run_id)
        clean_units = [u for u in before if u["submission_id"] == clean.submission_id]
        assert {u["stage"] for u in clean_units} == {"nonresponse"}, clean_units
        assert {u["criterion_id"] for u in clean_units} == {"C1", "C2"}
        assert not [u for u in before if u["submission_id"] in (
            parked.submission_id, mismatched.submission_id)], (
            "a parked or mismatched paper got work: the planner read the cohort, not the "
            "manifest")

        # Replace the clean paper: a new revision records no facts.
        replacement = world.revise(clean.document_id, page_png(),
                                   sheet_transcript(*regions))
        assert replacement != clean.document_id
        replaced_facts = world.facts(clean.submission_id, replacement)
        assert {fact.state for fact in replaced_facts} == {"indeterminate"}, (
            [(f.question_id, f.state, f.reason) for f in replaced_facts])

        reloaded = load_manifest(world.handle.query, run_id)
        assert reloaded == manifest, (
            "replacing the source changed the pinned manifest (FR-ORCH-52)")
        assert replay_hold(world.handle.query, run_id) == PINNED_SOURCE_CHANGED, (
            "the pinned run did not refuse a resume after its source moved")

        # Re-enumeration plans from the same pinned facts; the replacement adds nothing.
        orchestrator.enumerate_units(run_id)
        after = _units(world.handle, run_id)
        assert after == before, (
            "re-enumerating after the replacement changed the planned work; the plan must "
            "track the pinned facts, never the new revision")
        assert {u["stage"] for u in after} == {"nonresponse"}, after
    finally:
        world.close()
