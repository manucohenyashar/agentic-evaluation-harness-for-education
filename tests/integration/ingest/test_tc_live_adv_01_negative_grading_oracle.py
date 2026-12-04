"""`TS-180` (#978) — the negative grading oracle, `TC-LIVE-ADV-01`.

Source: `docs/design/test-plan.md` §4.8.1.6 (design v1.5 §4.8.3/§4.8.6). The case pairs two
independent attacks on "a blank is a zero nobody judged":

* **the physical oracle (rung 2, green)** — a truly empty sheet and a physically written
  sheet carry *identical empty OCR*; only the picture differs. The empty one is a pinned
  confirmed blank; the written one authorizes no zero and leaves no zero artifact.
* **the certainty oracle (rung 3, written ahead of #998)** — a citation-required cell
  whose required evidence is empty or unverified must not auto-finalize even when the
  accepted decision and the confirming judge agree. Neither apparent certainty nor
  blank-looking OCR may create an automatic final result.

**Written-ahead status.** The issue says "Written ahead of implementation: yes". The
physical oracle's surface (#988/#989) is shipped and runs green, unmarked. The certainty
oracle's surface is #998's `_cites_a_span` in `aeh.pipeline.hooks` (PR #1025 unmerged), so
that arm is red by design with `@pytest.mark.writtenahead` and a `WRITTEN_AHEAD_BLOCKERS`
entry keyed on `aeh.pipeline.hooks:_cites_a_span`.

**Isolation.** The physical arm is rung 2 (real store, real registered form, real local
pixel check). The certainty arm is rung 3: the composed production pipeline over a real
store with the recorded model boundary (`tests/support/jev_final_pipe.py`'s capture-mode
world, which opens no connection). No live provider is contacted.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.support.impl import require
from tests.support.live_blank_world import (
    AREAS,
    BlankWorld,
    blank_region,
    page_png,
    sheet_transcript,
)
from tests.support.jev_final_pipe import JevFinalPipeWorld, cells, drive

pytestmark = pytest.mark.integration

BLANK_RULE = "HARNESS_INGEST_BLANK_RULE"
CELL = ("S1", "C1")


# --- the physical oracle (rung 2, green) ------------------------------------------------------


def test_tc_live_adv_01_blank_looking_ocr_never_creates_a_zero(tmp_data_dir, monkeypatch):
    """`TC-LIVE-ADV-01` (rung 2, P0) — identical empty OCR over a truly empty area and over
    physical writing: the empty one is a pinned confirmed blank, the written one is not and
    leaves no zero artifact.

    Red if an empty transcript alone is accepted as a zero, or if the written sheet's
    refusal still leaves a confirmed-blank score/audit record behind.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, "adv01-physical", kinds=("mcq", "open"))
    try:
        world.register_form((
            blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
            blank_region("Q2", AREAS["Q2"]),
        ))
        transcript = sheet_transcript(
            blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
            blank_region("Q2", AREAS["Q2"]),
        )

        empty = world.submit(world.put(page_png(), transcript), name="empty.png")
        assert empty.ingest_status == "ok", empty.gates
        empty_facts = world.facts(empty.submission_id, empty.document_id)
        assert {fact.state for fact in empty_facts} == {"confirmed_blank"}, (
            "the truly empty control must be a confirmed blank: "
            f"{[(f.question_id, f.state, f.reason) for f in empty_facts]!r}")

        written = world.submit(
            world.put(page_png(ink=(120, 430, 300, 120)), transcript),
            name="written.png")
        assert written.ingest_status != "ok", (
            "physical writing with the same empty OCR was admitted: "
            f"{written.gates!r}")
        written_facts = world.facts(written.submission_id, written.document_id)
        assert all(fact.state == "indeterminate" for fact in written_facts), (
            "physical writing authorized a zero: "
            f"{[(f.question_id, f.state, f.reason) for f in written_facts]!r}")
        assert all(fact.reason for fact in written_facts)

        # The persisted artifacts: the empty control carries a confirmed-blank fact and the
        # `blank_proof` signal; the written sheet carries neither, so no zero was authorized
        # or recorded. These are real rows, unlike a `criterion_score` table this world never
        # populates.
        empty_zeros = world.handle.query(
            "SELECT question_id FROM answer_fact WHERE submission_id = :s "
            "AND state = 'confirmed_blank'", s=empty.submission_id)
        assert len(empty_zeros) == 2, (
            f"the empty control's confirmed-blank facts are missing: {empty_zeros!r}")
        empty_signals = json.loads(world.handle.query(
            "SELECT v4_signals FROM submission WHERE submission_id = :s",
            s=empty.submission_id)[0]["v4_signals"] or "{}")
        assert empty_signals.get("blank_proof"), (
            "the empty control's blank proof was not recorded on the paper")

        written_zeros = world.handle.query(
            "SELECT question_id FROM answer_fact WHERE submission_id = :s "
            "AND state = 'confirmed_blank'", s=written.submission_id)
        assert written_zeros == [], (
            f"the written sheet left confirmed-blank facts behind: {written_zeros!r}")
        written_signals = json.loads(world.handle.query(
            "SELECT v4_signals FROM submission WHERE submission_id = :s",
            s=written.submission_id)[0]["v4_signals"] or "{}")
        assert "blank_proof" not in written_signals, (
            "the written sheet recorded a blank proof: "
            f"{written_signals.get('blank_proof')!r}")
    finally:
        world.close()


def test_tc_live_adv_01_a_missing_continuation_never_leaves_a_zero_artifact(
    tmp_data_dir, monkeypatch,
):
    """`TC-LIVE-ADV-01` (rung 2, P0) — a form with a continuation area, submitted without
    that area: the paper proves no blank and leaves no confirmed-blank fact or blank-proof
    artifact, even though the OCR of every area it does carry is empty.

    Red if a partially covered answer is treated as a zero because the missing continuation
    is invisible to a submission-only lookup.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, "adv01-continuation", kinds=("open", "open"))
    try:
        from tests.support.live_blank_world import CONTINUATION

        world.register_form(
            (
                blank_region("Q1", AREAS["Q1"]),
                blank_region("Q2", AREAS["Q2"]),
                blank_region("Q2", CONTINUATION),
            ),
            boxes=(AREAS["Q1"], AREAS["Q2"], CONTINUATION),
        )
        source = world.put(
            page_png(boxes=(AREAS["Q1"], AREAS["Q2"], CONTINUATION)),
            sheet_transcript(
                blank_region("Q1", AREAS["Q1"]),
                blank_region("Q2", AREAS["Q2"]),
            ),
        )
        report = world.submit(source)

        from aeh.ingest.answer_facts import evaluate_answers

        evaluation = evaluate_answers(
            world.handle, world.blobs, report.document_id, world.version, world.catalog,
            intake_successful=True)
        by_question = {answer.question_id: (answer.state, answer.reason)
                       for answer in evaluation.answers}
        assert by_question["Q2"] == ("indeterminate", "area_not_located"), (
            f"the missing continuation reads {by_question['Q2']!r}")
        zeros = world.handle.query(
            "SELECT question_id FROM answer_fact WHERE submission_id = :s "
            "AND state = 'confirmed_blank'", s=report.submission_id)
        assert zeros == [], (
            f"a missing continuation left a confirmed-blank fact behind: {zeros!r}")
        signals = json.loads(world.handle.query(
            "SELECT v4_signals FROM submission WHERE submission_id = :s",
            s=report.submission_id)[0]["v4_signals"] or "{}")
        assert "blank_proof" not in signals, signals.get("blank_proof")
    finally:
        world.close()


def test_tc_live_adv_01_a_replaced_revision_never_substitutes_the_old_blank(
    tmp_data_dir, monkeypatch,
):
    """`TC-LIVE-ADV-01` (rung 2, P0) — revision A is a confirmed blank; revision B replaces
    it. Reading B must not return A's zero: B has no confirmed-blank fact, and A's pinned
    fact is unchanged. The negative oracle is that a replaced revision never inherits the
    blank it replaced.

    Red if facts are looked up by submission alone, or if the replacement copies A's fact.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, "adv01-replaced", kinds=("open", "open"))
    try:
        from aeh.ingest import PageReplacement

        world.register_form((
            blank_region("Q1", AREAS["Q1"]),
            blank_region("Q2", AREAS["Q2"]),
        ))
        report = world.submit(world.put(page_png(), sheet_transcript(
            blank_region("Q1", AREAS["Q1"]),
            blank_region("Q2", AREAS["Q2"]),
        )))
        assert report.ingest_status == "ok", report.gates
        pinned = world.facts(report.submission_id, report.document_id)
        assert {fact.state for fact in pinned} == {"confirmed_blank"}

        replacement = world.put(page_png(), sheet_transcript(
            blank_region("Q1", AREAS["Q1"]),
            blank_region("Q2", AREAS["Q2"]),
        ))
        revision = world.ingestor.revise_document(
            report.document_id,
            [PageReplacement(page_no=1, blob_hash=replacement)],
        )
        assert revision != report.document_id

        after_b = world.facts(report.submission_id, revision)
        assert {fact.state for fact in after_b} == {"indeterminate"}, (
            f"revision B inherited a blank: {[(f.question_id, f.state) for f in after_b]!r}")
        b_zeros = world.handle.query(
            "SELECT question_id FROM answer_fact WHERE document_id = :d "
            "AND state = 'confirmed_blank'", d=revision)
        assert b_zeros == [], (
            f"the replacement revision has confirmed-blank facts: {b_zeros!r}")
        a_zeros = world.handle.query(
            "SELECT question_id FROM answer_fact WHERE document_id = :d "
            "AND state = 'confirmed_blank'", d=report.document_id)
        assert len(a_zeros) == 2, (
            f"the original revision lost its pinned facts: {a_zeros!r}")
        assert world.facts(report.submission_id, report.document_id) == pinned
    finally:
        world.close()


# --- the certainty oracle (rung 3, written ahead of #998) -------------------------------------


class _EmptyEvidenceWorld(JevFinalPipeWorld):
    """The Jev-final world with the chosen cell's extraction returning no spans, so the
    integrity gate reads `evidence_present` as not-True and the accepted decision has
    nothing to cite."""

    def _stage_spans(self) -> None:
        super()._stage_spans()
        self.spans_by_cell[(self.sid_of(1), CELL[1])] = []


def _jev_world(root: Path, world_class: type) -> Any:
    for sub in ("packages", "cohorts", "blobs"):
        (root / "data" / sub).mkdir(parents=True, exist_ok=True)
    (root / "recordings").mkdir(parents=True, exist_ok=True)
    return world_class(root / "data", root / "recordings", engine=True, panel_size=1,
                       knob=True, agreeing=True)


def _drive_jev(world: Any) -> None:
    result, _observed = drive(world)
    assert result.status == "complete", result.pause_reason


@pytest.mark.writtenahead
def test_tc_live_adv_01_agreement_on_unverifiable_evidence_never_auto_finalizes(
    tmp_path: Path, monkeypatch,
):
    """`TC-LIVE-ADV-01` (rung 3, P0, written ahead of #998) — a citation-required cell whose
    required evidence is empty does not auto-finalize even when the accepted decision and
    the confirming judge agree; the correctly cited control still does.

    Red if Jev confirmation short-circuits the integrity route: the empty-evidence cell is
    stored `final`/`auto` without a verified citation. This is #998's `_cites_a_span`
    route; the test is expected to fail with `NotImplementedYet` until that lands, and the
    `WRITTEN_AHEAD_BLOCKERS` entry removes the marker when the symbol appears.
    """
    require("aeh.pipeline.hooks", "_cites_a_span", issue="#998")
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)

    # Control: verified, correctly cited evidence keeps the ordinary final/auto path.
    control = _jev_world(tmp_path / "control", JevFinalPipeWorld)
    try:
        _drive_jev(control)
        band, points, state, routing, judge_count, _confidence, reason = cells(control)[CELL]
        assert (state, routing) == ("final", "auto"), (state, routing, reason)
    finally:
        control.store.close()

    # Empty required evidence: the decision is accepted and the judge confirms, but the
    # citation-required cell must stay unresolved with a named outcome.
    empty = _jev_world(tmp_path / "empty", _EmptyEvidenceWorld)
    try:
        _drive_jev(empty)
        seen = cells(empty)[CELL]
        assert seen["prescreen"] is not None and seen["prescreen"][0] == "accepted", (
            "the precondition failed: the decision was not accepted")
        band, points, state, routing, judge_count, _confidence, reason = seen["score"]
        assert (state, routing) != ("final", "auto"), (
            "a citation-required cell with empty required evidence auto-finalized "
            f"(state={state!r}, routing={routing!r})")
        assert state == "provisional_unreviewed", state
        assert routing == "provisional", routing
        assert reason in ("evidence_not_found", "quote_not_verified"), reason
    finally:
        empty.store.close()
