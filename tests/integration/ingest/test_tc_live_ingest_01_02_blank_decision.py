"""`TS-180` (#978) — the blank-decision regressions, `TC-LIVE-INGEST-01`/`-02`.

Source: `docs/design/test-plan.md` §4.8.1.3 (design v1.5 §4.8.3). Fixture B of §4.8.1.2:
a synthetic roster, a clean registered test paper, and paired sheets whose answer-area OCR
is identical between the truly empty and the physically written variants.

| Case | Rung | Assertion |
|---|---|---|
| TC-LIVE-INGEST-01 | 1 then 3 | A ground-truth empty sheet with every check yields pinned `confirmed_blank` facts; physical writing with identical empty OCR, partial coverage, an incomplete continuation, a visible diagram, a clipped area, a faint mark, a disagreement, an unregistered but bounded area and a white sheet are never blank; requesting revision A after replacement B returns A's pinned facts unchanged and B's `no_recorded_evidence`. |
| TC-LIVE-INGEST-02 | 3 | A clean empty MCQ passes V2 and an all-blank matched form is admitted; genuine V2 (ambiguous/multiple/absent), V3 (unmatched roster), V4 (wrong assessment/uncertain version) and V1 (missing page) failures still halt; missing answer prose alone is not an assessment mismatch. The named gate findings are inspected. |

**Written-ahead status.** The issue says "Written ahead of implementation: yes", but the
surfaces these cases target landed before the story was picked up: #988 (`answer_facts`,
the blank-evidence rule), #989 (verified-empty V2 admission) and #994 (the frozen manifest).
The cases therefore run green and unmarked. A `writtenahead` marker keyed on a landed
symbol fails the harness registry gate.

**Isolation.** Rung 1–3 as the plan's rows say: the pure fact rule is exercised through real
intake at rung 2–3 — real Tier C SQLite, a real blob directory, a real registered form and
the real local pixel check (`aeh.ingest.area_check`). The sanitiser, rasteriser and model
are the scripted seams every `M-INGEST` suite uses; no live provider is contacted.
"""

from __future__ import annotations

import json

import pytest

from aeh.ingest import PageReplacement
from tests.support.live_blank_world import (
    AREAS,
    BlankWorld,
    CLIPPED_AREAS,
    CONTINUATION,
    SECOND_STUDENT,
    STUDENT,
    answered_region,
    blank_region,
    page_png,
    sheet_transcript,
    shifted_png,
    untagged_graphic,
)

pytestmark = pytest.mark.integration

BLANK_RULE = "HARNESS_INGEST_BLANK_RULE"

_OPEN_FORM = (
    blank_region("Q1", AREAS["Q1"]),
    blank_region("Q2", AREAS["Q2"]),
)
_MCQ_OPEN_FORM = (
    blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
    blank_region("Q2", AREAS["Q2"]),
)
_OPEN_SHEET = (
    blank_region("Q1", AREAS["Q1"]),
    blank_region("Q2", AREAS["Q2"]),
)
_MCQ_OPEN_SHEET = (
    blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
    blank_region("Q2", AREAS["Q2"]),
)


def _reasons(facts) -> dict[str, tuple[str, str | None]]:
    return {fact.question_id: (fact.state, fact.reason) for fact in facts}


def _admitted(report) -> None:
    assert report.gates == {"v0": "pass", "v1": "pass", "v2": "pass",
                            "v3": "pass", "v4": "match"}, (
        f"the fixture must be an admitted paper, got {report.gates} / "
        f"{report.ingest_status!r}")
    assert report.ingest_status == "ok", report.ingest_status


# --- TC-LIVE-INGEST-01 ------------------------------------------------------------------------


def test_tc_live_ingest_01_a_ground_truth_empty_sheet_is_a_pinned_confirmed_blank(
    tmp_data_dir, monkeypatch,
):
    """`TC-LIVE-INGEST-01` (rung 2, P0) — a truly empty sheet whose every area is located,
    confidently read and proved empty by the form comparison yields `confirmed_blank` for
    every question, with the fact ids and source revision pinned to the admitted revision.

    Red if an empty OCR string alone is enough (the physical proof is the clause), if the
    fact loses its revision/version pin, or if the blank is recorded as anything but
    `confirmed_blank`.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, "i01-empty", kinds=("mcq", "open"))
    try:
        world.register_form(_MCQ_OPEN_FORM)
        source = world.put(page_png(), sheet_transcript(*_MCQ_OPEN_SHEET))
        report = world.submit(source)
        _admitted(report)

        facts = world.facts(report.submission_id, report.document_id)
        assert _reasons(facts) == {
            "Q1": ("confirmed_blank", None),
            "Q2": ("confirmed_blank", None),
        }, (
            "a ground-truth empty sheet with every check must be a confirmed blank on "
            f"both questions, got {_reasons(facts)!r}")
        for fact in facts:
            assert fact.source_revision == report.document_id
            assert fact.package_version_id == world.version
            assert fact.fact_id, "a recorded confirmed blank must carry its fact id"
            assert fact.region_ids and fact.areas, (
                "the confirmed blank must name the located regions and areas that proved "
                "it — evidence, not an empty string")
            assert fact.source_digest
            assert fact.evidence_rule_version.startswith("blank-evidence/")
    finally:
        world.close()


def test_tc_live_ingest_01_physical_writing_with_identical_empty_ocr_is_not_blank(
    tmp_data_dir, monkeypatch,
):
    """`TC-LIVE-INGEST-01` (rung 2, P0) — the plan's decision-table B discriminator: one
    truly empty sheet and one physically written sheet carry *exactly the same empty
    transcript*, and only the picture differs. The written sheet records no confirmed
    blank.

    Red if empty OCR alone authorizes a zero — the failure RISK-130 names. The control in
    the same world proves the identical transcript is otherwise a blank, so the only
    variable is the ink.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, "i01-written", kinds=("mcq", "open"))
    try:
        world.register_form(_MCQ_OPEN_FORM)
        transcript = sheet_transcript(*_MCQ_OPEN_SHEET)

        control = world.submit(world.put(page_png(), transcript), name="control.png")
        _admitted(control)
        assert {fact.state for fact in world.facts(control.submission_id,
                                                   control.document_id)} == {
            "confirmed_blank"}, "the control must be a confirmed blank"

        # Ink inside Q2's answer area; the transcript is byte-identical to the control's.
        written = world.put(page_png(ink=(120, 430, 300, 120)), transcript)
        report = world.submit(written, name="scan-02.png")
        assert report.ingest_status != "ok", (
            "a written sheet whose OCR says empty must not be admitted as blank, got "
            f"{report.ingest_status!r} / {report.gates}")
        facts = world.facts(report.submission_id, report.document_id)
        assert all(fact.state == "indeterminate" for fact in facts), (
            "physical writing with an empty transcript was recorded as "
            f"{_reasons(facts)!r}; the evidence check must refuse it")
        assert all(fact.reason for fact in facts)
    finally:
        world.close()


def test_tc_live_ingest_01_a_meaningful_continuation_yields_answered(
    tmp_data_dir, monkeypatch,
):
    """`TC-LIVE-INGEST-01` (rung 2, P0) — Q2 has a main area and a continuation area on the
    form; a sheet whose continuation carries a drawing is `answered`, not blank, even
    though the main area is empty.

    Red if the proof looks only at the first area, or if any content beside an empty area is
    discarded as "blank".
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, "i01-continuation", kinds=("mcq", "open"))
    try:
        world.register_form(
            (
                blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
                blank_region("Q2", AREAS["Q2"]),
                blank_region("Q2", CONTINUATION),
            ),
            boxes=(AREAS["Q1"], AREAS["Q2"], CONTINUATION),
        )
        source = world.put(page_png(boxes=(AREAS["Q1"], AREAS["Q2"], CONTINUATION)),
                           sheet_transcript(
                               blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
                               blank_region("Q2", AREAS["Q2"]),
                               answered_region("Q2", "the cycle drawn as arrows"),
                           ))
        report = world.submit(source)
        _admitted(report)

        facts = _reasons(world.facts(report.submission_id, report.document_id))
        assert facts["Q2"] == ("answered", None), (
            "a meaningful continuation drawing beside an empty main area was not "
            f"answered: {facts!r}")
        assert facts["Q1"] == ("confirmed_blank", None), (
            "the untouched MCQ lost its confirmed blank beside the answered continuation")
    finally:
        world.close()


@pytest.mark.parametrize("arm", ["partial", "unregistered"])
def test_tc_live_ingest_01_partial_coverage_and_an_unregistered_area_are_not_blank(
    tmp_data_dir, monkeypatch, arm,
):
    """`TC-LIVE-INGEST-01` (rung 2, P0) — a form comparison that cannot place every one of
    a question's areas (`partial`) or that finds an area the form does not have
    (`unregistered`, but safely inside the page) is `indeterminate` with the named reason.

    Red if a partially covered or unexpectedly placed area is silently accepted as blank.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, f"i01-{arm}", kinds=("open", "open"))
    try:
        world.register_form(
            (
                blank_region("Q1", AREAS["Q1"]),
                blank_region("Q2", AREAS["Q2"]),
                blank_region("Q2", CONTINUATION),
            ),
            boxes=(AREAS["Q1"], AREAS["Q2"], CONTINUATION),
        )
        if arm == "partial":
            regions = (
                blank_region("Q1", AREAS["Q1"]),
                blank_region("Q2", AREAS["Q2"]),  # the continuation area is missing
            )
            expected = "area_not_located"
        else:
            # Q2's located area is safely inside the page (below every form area) but the
            # form registers no area there.
            regions = (
                blank_region("Q1", AREAS["Q1"]),
                blank_region("Q2", (300, 1200, 200, 100)),
            )
            expected = "area_unexpected"
        source = world.put(page_png(boxes=(AREAS["Q1"], AREAS["Q2"], CONTINUATION)),
                           sheet_transcript(*regions))
        report = world.submit(source)

        facts = _reasons(world.facts(report.submission_id, report.document_id))
        assert all(state == "indeterminate" for state, _reason in facts.values()), (
            f"{arm}: a halted paper recorded a confirmed blank: {facts!r}")
        # The recorded fact names the intake outcome; the fact rule's own named reason is
        # asserted through the same pure provider with a successful-intake premise, so the
        # oracle pins *why* the area proves nothing rather than only that it was refused.
        from aeh.ingest.answer_facts import evaluate_answers

        evaluation = evaluate_answers(
            world.handle, world.blobs, report.document_id, world.version, world.catalog,
            intake_successful=True)
        by_question = {answer.question_id: (answer.state, answer.reason)
                       for answer in evaluation.answers}
        assert by_question["Q1"] == ("confirmed_blank", None), (
            "the independently proved Q1 must keep its confirmed blank")
        assert by_question["Q2"] == ("indeterminate", expected), (
            f"{arm}: the fact rule reads Q2 as {by_question['Q2']!r}, expected "
            f"indeterminate/{expected}")
    finally:
        world.close()


@pytest.mark.parametrize("arm", ["diagram", "disagreement"])
def test_tc_live_ingest_01_a_visible_diagram_or_a_disagreement_is_not_blank(
    tmp_data_dir, monkeypatch, arm,
):
    """`TC-LIVE-INGEST-01` (rung 2, P0) — an untagged visible drawing (`diagram`) and a
    region the reader called empty while writing content into it (`disagreement`) are
    `indeterminate` with the named reason, never a confirmed blank.

    Red if an unattributed drawing is ignored, or if a self-contradictory reading is
    treated as empty.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, f"i01-{arm}", kinds=("open", "open"))
    try:
        world.register_form(_OPEN_FORM)
        if arm == "diagram":
            regions = (*_OPEN_SHEET, untagged_graphic())
        else:
            regions = (
                blank_region("Q1", AREAS["Q1"]),
                blank_region("Q2", AREAS["Q2"], body="a drawing the reader called empty"),
            )
        source = world.put(page_png(), sheet_transcript(*regions))
        report = world.submit(source)

        facts = _reasons(world.facts(report.submission_id, report.document_id))
        if arm == "diagram":
            assert facts == {
                "Q1": ("indeterminate", "unattributed_content"),
                "Q2": ("indeterminate", "unattributed_content"),
            }, (
                "an untagged visible drawing must leave every question indeterminate: "
                f"{facts!r}")
        else:
            assert facts["Q2"] == ("indeterminate", "contradictory_reading"), (
                f"{arm}: Q2 reads {facts['Q2']!r}, expected "
                "indeterminate/contradictory_reading")
    finally:
        world.close()


@pytest.mark.parametrize("arm", ["clipped", "faint", "white"])
def test_tc_live_ingest_01_a_clipped_area_faint_mark_or_white_sheet_is_not_blank(
    tmp_data_dir, monkeypatch, arm,
):
    """`TC-LIVE-INGEST-01` (rung 2, P0) — a near-edge area carried off the sheet
    (`clipped`), a faint pencil stroke inside an area (`faint`) and a white sheet with no
    form print (`white`) all answer `indeterminate`; none is a confirmed blank.

    Red if any uncertain picture is read as empty. The faint arm is why the threshold is
    small on purpose: a faint stroke must count.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, f"i01-{arm}", kinds=("open", "open"))
    try:
        if arm == "clipped":
            form_regions = (
                blank_region("Q1", CLIPPED_AREAS["Q1"]),
                blank_region("Q2", CLIPPED_AREAS["Q2"]),
            )
            boxes = tuple(CLIPPED_AREAS.values())
            world.register_form(form_regions, boxes=boxes)
            sheet_regions = form_regions
            png = shifted_png(boxes=boxes)
            expected = {"Q2": ("indeterminate", "area_clipped")}
            unaffected = {"Q1": ("confirmed_blank", None)}
        elif arm == "faint":
            world.register_form(_OPEN_FORM)
            sheet_regions = _OPEN_SHEET
            png = page_png(ink=(120, 430, 300, 120), ink_fill=180)
            expected = {"Q2": ("indeterminate", "area_marked")}
            unaffected = {"Q1": ("confirmed_blank", None)}
        else:  # white: no form print at all
            world.register_form(_OPEN_FORM)
            sheet_regions = _OPEN_SHEET
            png = page_png()
            from PIL import Image

            import io

            buffer = io.BytesIO()
            Image.new("L", (1000, 1400), 255).save(buffer, format="PNG")
            png = buffer.getvalue()
            expected = {}
            unaffected = {}

        source = world.put(png, sheet_transcript(*sheet_regions))
        report = world.submit(source)

        facts = _reasons(world.facts(report.submission_id, report.document_id))
        for question, want in expected.items():
            assert facts[question] == want, (
                f"{arm}: {question} reads {facts[question]!r}, expected {want!r}")
        for question, want in unaffected.items():
            assert facts[question] == want, (
                f"{arm}: the independently proved {question} lost its confirmed blank: "
                f"{facts[question]!r}")
        if arm == "white":
            assert all(state == "indeterminate" for state, _reason in facts.values()), (
                f"a white sheet was read as blank: {facts!r}")
            assert all(reason for _state, reason in facts.values()), (
                "every refused zero must name why it was refused")
    finally:
        world.close()


def test_tc_live_ingest_01_revision_a_after_replacement_b_keeps_its_pinned_facts(
    tmp_data_dir, monkeypatch,
):
    """`TC-LIVE-INGEST-01` (rung 2, P0) — after revision B replaces A, reading A still
    returns A's pinned confirmed blanks unchanged, while reading B answers
    `indeterminate/no_recorded_evidence`. No path silently substitutes B for A.

    Red if a fact is looked up by submission alone, or if a replacement rewrites the old
    revision's facts.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, "i01-replaced", kinds=("mcq", "open"))
    try:
        world.register_form(_MCQ_OPEN_FORM)
        report = world.submit(world.put(page_png(), sheet_transcript(*_MCQ_OPEN_SHEET)))
        _admitted(report)
        pinned = world.facts(report.submission_id, report.document_id)
        assert {fact.state for fact in pinned} == {"confirmed_blank"}

        replacement = world.put(page_png(), sheet_transcript(*_MCQ_OPEN_SHEET))
        revision = world.ingestor.revise_document(
            report.document_id,
            [PageReplacement(page_no=1, blob_hash=replacement)],
        )
        assert revision != report.document_id, "a correction is a new immutable revision"

        after_b = world.facts(report.submission_id, revision)
        assert {fact.state for fact in after_b} == {"indeterminate"}, (
            "the replacement revision recorded a blank without a gate run: "
            f"{_reasons(after_b)!r}")
        assert {fact.reason for fact in after_b} == {"no_recorded_evidence"}

        unchanged = world.facts(report.submission_id, report.document_id)
        assert unchanged == pinned, (
            "replacing the paper changed revision A's already-pinned facts "
            "(NFR-INGEST-09)")
        stored = world.handle.query(
            "SELECT state FROM answer_fact WHERE document_id = :d", d=report.document_id)
        assert {row["state"] for row in stored} == {"confirmed_blank"}
    finally:
        world.close()


# --- TC-LIVE-INGEST-02 ------------------------------------------------------------------------


def test_tc_live_ingest_02_a_clean_empty_mcq_and_all_blank_form_are_admitted(
    tmp_data_dir, monkeypatch,
):
    """`TC-LIVE-INGEST-02` (rung 3, P0) — an all-blank identified form whose Q1 is a clean
    empty MCQ passes V2 (no chosen option) and is admitted through V3/V4; the named
    `blank_marks_admitted` finding is recorded, and missing answer prose alone is not an
    assessment mismatch (the semantic signal records `no_answer_prose`).

    Red if an empty MCQ is refused for lacking a selection, if the blank bypasses V3/V4, or
    if a blank paper is called a mismatch because it says nothing.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, "i02-clean", kinds=("mcq", "open"))
    try:
        world.register_form(_MCQ_OPEN_FORM)
        report = world.submit(world.put(page_png(), sheet_transcript(*_MCQ_OPEN_SHEET)))
        _admitted(report)
        assert report.detail.get("blank_marks_admitted") == 1, (
            "the V2 admission did not record the empty MCQ it admitted on the proof, "
            f"got {report.detail.get('blank_marks_admitted')!r}")
        assert {fact.state for fact in world.facts(report.submission_id,
                                                   report.document_id)} == {
            "confirmed_blank"}

        signals = json.loads(world.handle.query(
            "SELECT v4_signals FROM submission WHERE submission_id = :s",
            s=report.submission_id)[0]["v4_signals"] or "{}")
        semantic = signals.get("semantic", {})
        assert semantic.get("code") == "no_answer_prose", (
            "a blank paper's low lexical overlap was not recorded as missing answer "
            f"prose: {semantic!r}")
    finally:
        world.close()


@pytest.mark.parametrize("arm", ["ambiguous", "multiple", "absent"])
def test_tc_live_ingest_02_questionable_mcq_states_still_halt_at_v2(
    tmp_data_dir, monkeypatch, arm,
):
    """`TC-LIVE-INGEST-02` (rung 3, P0) — an ambiguous mark, a multiple mark and an absent
    question under a declared MCQ still halt at V2 with a named finding; none records a
    confirmed blank.

    Red if a questionable mark is admitted because the paper is otherwise blank, or if a
    declared-but-absent question passes silently.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, f"i02-{arm}", kinds=("mcq", "open"))
    try:
        world.register_form(_MCQ_OPEN_FORM)
        if arm == "ambiguous":
            regions = (
                blank_region("Q1", AREAS["Q1"], kind="selection_mark",
                             selection_state="ambiguous"),
                blank_region("Q2", AREAS["Q2"]),
            )
        elif arm == "multiple":
            regions = (
                blank_region("Q1", AREAS["Q1"], kind="selection_mark",
                             selection_state="multiple_marks"),
                blank_region("Q2", AREAS["Q2"]),
            )
        else:
            regions = (blank_region("Q2", AREAS["Q2"]),)  # Q1 absent from the transcript
        report = world.submit(world.put(page_png(), sheet_transcript(*regions)))

        expected_finding = {
            "ambiguous": "an unresolved selection where the package declares mcq",
            "multiple": "an unresolved selection where the package declares mcq",
            "absent": "no region for a question the assessment declares",
        }[arm]
        expected_status = {
            "ambiguous": "unmatched_assessment",
            "multiple": "unmatched_assessment",
            "absent": "incomplete",
        }[arm]
        assert report.gates["v2"] == "fail", (
            f"{arm}: the questionable MCQ state did not fail V2: {report.gates!r}")
        assert report.ingest_status == expected_status, (
            f"{arm}: the halt reads {report.ingest_status!r}, expected "
            f"{expected_status!r}")
        v2_findings = [finding for finding in report.detail["findings"]
                       if finding.get("gate") == "v2"]
        assert v2_findings, f"{arm}: V2 failed without a named finding"
        failures = v2_findings[0].get("failures") or []
        assert any(failure.get("question_id") == "Q1"
                   and expected_finding in failure.get("finding", "")
                   for failure in failures), (
            f"{arm}: the V2 finding does not name the expected failure "
            f"{expected_finding!r}: {failures!r}")
        rows = world.handle.query(
            "SELECT state FROM answer_fact WHERE submission_id = :s",
            s=report.submission_id)
        assert "confirmed_blank" not in {row["state"] for row in rows}, (
            f"{arm}: a halted paper left a confirmed-blank fact behind")
    finally:
        world.close()


@pytest.mark.parametrize("arm", ["resolved", "retracted"])
def test_tc_live_ingest_02_a_resolved_mcq_is_answered_and_a_retracted_mark_is_not_blank(
    tmp_data_dir, monkeypatch, arm,
):
    """`TC-LIVE-INGEST-02` (rung 3, P0) — the remaining MCQ variants: a resolved selection
    is an ordinary answered mark (never a blank), and a struck-through mark is
    `indeterminate/retracted_content` (never a blank).

    Red if a resolved answer is counted as empty, or if a retracted mark is still read as
    an answer to score.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, f"i02-{arm}", kinds=("mcq", "open"))
    try:
        world.register_form(_MCQ_OPEN_FORM)
        body = "<s>B</s>" if arm == "retracted" else "B"
        mark = (f"<!-- region: kind=selection_mark question_id=Q1 state=present "
                f"selection_state=resolved selection=B conf=0.97 -->\n{body}\n"
                "<!-- /region -->")
        source = world.put(page_png(),
                           sheet_transcript(mark, blank_region("Q2", AREAS["Q2"])))
        report = world.submit(source)

        facts = _reasons(world.facts(report.submission_id, report.document_id))
        assert facts["Q1"][0] != "confirmed_blank", (
            f"{arm}: an answered/retracted mark was recorded as a confirmed blank")

        from aeh.ingest.answer_facts import evaluate_answers

        evaluation = evaluate_answers(
            world.handle, world.blobs, report.document_id, world.version, world.catalog,
            intake_successful=True)
        by_question = {answer.question_id: (answer.state, answer.reason)
                       for answer in evaluation.answers}
        if arm == "resolved":
            assert by_question["Q1"] == ("answered", None), (
                f"a resolved selection reads {by_question['Q1']!r}; it is an answered "
                "mark")
        else:
            assert by_question["Q1"] == ("indeterminate", "retracted_content"), (
                f"a struck-through mark reads {by_question['Q1']!r}; it is retracted, "
                "not answered and not blank")
        assert by_question["Q2"] == ("confirmed_blank", None), (
            "the untouched open area lost its confirmed blank beside the answered MCQ")
    finally:
        world.close()


@pytest.mark.parametrize("arm", ["wrong-assessment", "missing-page", "unmatched-roster",
                                 "uncertain-version", "zero-page"])
def test_tc_live_ingest_02_genuine_gate_failures_still_halt(
    tmp_data_dir, monkeypatch, arm,
):
    """`TC-LIVE-INGEST-02` (rung 3, P0) — a wrong assessment halts at V4, a missing page at
    V1, an unmatched roster at V3, a paper naming no assessment at V4 (`uncertain`) and a
    zero-page source at V0; each halts with its *named* gate outcome and finding, and every
    halted paper leaves no confirmed-blank fact.

    Red if blankness is a master key past any of the gates, or if a halt is reported under
    the wrong gate/status — the weak `!= "pass"` check this replaces would accept
    `not_run`/`not_reached` and a wrong-gate halt.
    """
    monkeypatch.setenv(BLANK_RULE, "1")
    world = BlankWorld(tmp_data_dir, f"i02-{arm}", kinds=("open", "open"))
    try:
        world.register_form(_OPEN_FORM)
        if arm == "zero-page":
            source = world.put_pages([], [])
        elif arm == "missing-page":
            page_one = f"Page 1 of 3\n{sheet_transcript(*_OPEN_SHEET)}"
            page_two = "Page 3 of 3\nan unrelated continuation page"
            source = world.put_pages([page_png(), page_png()], [page_one, page_two])
        else:
            name = STUDENT
            printed = "pkg-live-blank"
            if arm == "wrong-assessment":
                printed = "a different examination"
            elif arm == "unmatched-roster":
                name = "unlisted-student"
            elif arm == "uncertain-version":
                # No `Assessment:` line: nothing the student wrote says which test this is.
                transcript = sheet_transcript(*_OPEN_SHEET, name=name)
                transcript = transcript.replace("Assessment: pkg-live-blank\n", "")
                source = world.put(page_png(), transcript)
            if arm != "uncertain-version":
                source = world.put(
                    page_png(), sheet_transcript(*_OPEN_SHEET, name=name, printed=printed))
        report = world.submit(source)

        gate, gate_value, status, finding_text = {
            "wrong-assessment": ("v4", "uncertain", "unmatched_assessment", "uncertain"),
            "missing-page": ("v1", "fail", "incomplete", "missing positions [2]"),
            "unmatched-roster": ("v3", "unmatched", "incomplete",
                                 "does not match the roster"),
            "uncertain-version": ("v4", "uncertain", "unmatched_assessment", "uncertain"),
            "zero-page": ("v0", "fail", "unreadable", "zero pages"),
        }[arm]
        assert report.gates[gate] == gate_value, (
            f"{arm}: the halt reads {gate}={report.gates[gate]!r}, expected "
            f"{gate_value!r} — {report.gates!r}")
        assert report.ingest_status == status, (
            f"{arm}: the halt status is {report.ingest_status!r}, expected {status!r}")
        findings = [finding for finding in report.detail["findings"]
                    if finding.get("gate") == gate]
        assert findings, f"{arm}: {gate} halted without a named finding"
        assert finding_text in str(findings[0]), (
            f"{arm}: the {gate} finding does not name the failure: {findings[0]!r}")
        rows = world.handle.query(
            "SELECT state FROM answer_fact WHERE submission_id = :s",
            s=report.submission_id)
        assert "confirmed_blank" not in {row["state"] for row in rows}, (
            f"{arm}: a paper that failed a gate left a confirmed-blank fact behind")
    finally:
        world.close()
