"""`TC-LIVE-REQ-01` — `M-DET → M-INGEST`: only a pinned eligible leaf scores zero.

Test plan §4.8.1.5 (real `Requires` pairs), issue #981 (TS-183). Traces to
`FR-INGEST-42`/`NFR-INGEST-09`/`FR-DET-12`/`FR-DET-14`; relied-on clauses `CT-INGEST-24`,
`CT-INGEST-26`; rung 2–3, P0.

Real intake records fixture B's blank facts for a paper. The same `M-DET` provider is then
handed:

* a *new* target (another admitted paper) together with the first paper's facts — a fact of
  another submission is not evidence for this leaf, so nothing is scored;
* the target's own pinned facts — the typed zero, naming exactly those facts;
* an ineligible target (not admitted, or a composite grouping record) with legitimate
  facts — still no score;
* a partly covered leaf — still no score.

Only the admitted, atomic leaf fully covered by its own pinned `confirmed_blank` facts
scores zero. Red if a foreign or stale fact is accepted, if an ineligible leaf scores, or if
the zero carries a band or judge.

Isolation: rung 2–3 — real Tier C SQLite, a real blob directory, a real registered form and
a real local pixel check (`aeh.ingest.area_check`). The sanitiser, rasteriser and model are
the disclosed scripted seams of `tests/support/live_blank_intake.py`; the provider under
test, `score_nonresponse`, reads only its two arguments.
"""

from __future__ import annotations

import pytest

from aeh.det import (
    AdmittedLeaf,
    ConfirmedBlankScore,
    NotApplicable,
    SCORE_KIND_CONFIRMED_BLANK,
    score_nonresponse,
)
from aeh.det.nonresponse import (
    NA_COMPOSITE,
    NA_FOREIGN_FACT,
    NA_NOT_ADMITTED,
    NA_NO_FACT,
    NA_REVISION_MISMATCH,
)
from aeh.ingest import CONFIRMED_BLANK
from tests.support.live_blank_intake import (
    AREAS,
    IntakeWorld,
    blank_region,
    page_png,
    sheet_transcript,
)

pytestmark = pytest.mark.integration

QUESTIONS = ("Q1", "Q2")


def _leaf(world: IntakeWorld, submission_id: str, revision: str, *,
          assesses: tuple[tuple[str, str | None], ...] = (("Q1", None), ("Q2", None)),
          admitted: bool = True, composite: bool = False,
          criterion_id: str = "C1") -> AdmittedLeaf:
    return AdmittedLeaf(
        run_id="run-live-req-01",
        submission_id=submission_id,
        criterion_id=criterion_id,
        package_version_id=world.version,
        source_revision=revision,
        assesses=assesses,
        admitted=admitted,
        composite=composite,
    )


def test_tc_live_req_01_only_the_pinned_eligible_leaf_scores_zero(tmp_data_dir,
                                                                  monkeypatch):
    """`TC-LIVE-REQ-01` (CT-INGEST-24/26, rung 2–3): real intake's facts authorise exactly
    one admitted leaf; another paper's facts never do."""
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = IntakeWorld(tmp_data_dir, "req01", kinds=("open", "open"))
    try:
        world.register_form(QUESTIONS)
        regions = (
            blank_region("Q1", AREAS["Q1"]),
            blank_region("Q2", AREAS["Q2"]),
        )
        paper_a = world.submit(world.put(page_png(), sheet_transcript(*regions)),
                               name="paper-a.png")
        paper_b = world.submit(
            world.put(page_png(), sheet_transcript(*regions, name="bao-w")),
            name="paper-b.png")
        for report in (paper_a, paper_b):
            assert report.ingest_status == "ok", (report.gates, report.ingest_status)
        facts_a = world.facts(paper_a.submission_id, paper_a.document_id)
        facts_b = world.facts(paper_b.submission_id, paper_b.document_id)
        assert {fact.state for fact in facts_a} == {CONFIRMED_BLANK}
        assert {fact.state for fact in facts_b} == {CONFIRMED_BLANK}
        assert {fact.question_id for fact in facts_a} == set(QUESTIONS)

        # The new target (B) handed A's facts: a fact is pinned to the paper it describes.
        foreign = score_nonresponse(
            _leaf(world, paper_b.submission_id, paper_b.document_id), facts_a)
        assert isinstance(foreign, NotApplicable), (
            "a leaf accepted another paper's confirmed-blank facts as evidence for its own "
            f"zero: {foreign!r}")
        assert foreign.reason == NA_FOREIGN_FACT, foreign.reason

        # The target's legitimate pinned facts: the typed zero.
        score = score_nonresponse(
            _leaf(world, paper_b.submission_id, paper_b.document_id), facts_b)
        assert isinstance(score, ConfirmedBlankScore), (
            f"an admitted leaf fully covered by its own pinned facts produced {score!r}")
        assert score.kind == SCORE_KIND_CONFIRMED_BLANK
        assert score.band is None and score.points == 0.0
        assert (score.state, score.routing, score.judge_count) == ("final", "auto", 0)
        assert score.source_fact_ids == tuple(fact.fact_id for fact in facts_b)
        assert score.source_revision == paper_b.document_id
        assert score.package_version_id == world.version

        # The mirror arm: A's own facts on A's leaf still score (the foreign refusal above
        # is about whose facts they are, not a blanket refusal).
        assert isinstance(
            score_nonresponse(_leaf(world, paper_a.submission_id, paper_a.document_id),
                              facts_a),
            ConfirmedBlankScore)

        # An ineligible target with legitimate facts: not admitted, and a composite.
        parked = score_nonresponse(
            _leaf(world, paper_a.submission_id, paper_a.document_id, admitted=False),
            facts_a)
        assert isinstance(parked, NotApplicable) and parked.reason == NA_NOT_ADMITTED
        composite = score_nonresponse(
            _leaf(world, paper_a.submission_id, paper_a.document_id, composite=True),
            facts_a)
        assert isinstance(composite, NotApplicable) and composite.reason == NA_COMPOSITE

        # A partly covered leaf: only Q1's fact, while the leaf assesses Q1 and Q2.
        partly = score_nonresponse(
            _leaf(world, paper_a.submission_id, paper_a.document_id),
            [fact for fact in facts_a if fact.question_id == "Q1"])
        assert isinstance(partly, NotApplicable) and partly.reason == NA_NO_FACT

        # A stale target: the paper was replaced, so the old revision's facts are not
        # evidence for a leaf pinned to the new revision (NFR-INGEST-09).
        replacement = world.revise(paper_a.document_id, page_png(),
                                   sheet_transcript(*regions))
        stale = score_nonresponse(
            _leaf(world, paper_a.submission_id, replacement), facts_a)
        assert isinstance(stale, NotApplicable), (
            f"the new revision's target accepted the old revision's facts: {stale!r}")
        assert stale.reason == NA_REVISION_MISMATCH, stale.reason
    finally:
        world.close()
