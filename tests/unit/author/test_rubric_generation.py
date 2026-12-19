"""Rubric generation from a blank test paper and a perfect answer sheet.

The prompt lives in `docs/prompts/rubric-generation-prompt.md`. These cases pin the
payload shape, the parser's repair complaints, the teacher-readable marking guide, and the
authoring service's generated-rubric path: the accepted reply becomes a document the rest
of the draft reads, and the same text is saved beside the draft for download.
"""

from __future__ import annotations

import json
from pathlib import Path

import aeh.author as author
from aeh.author import AuthoringSettings, generated_rubric_filename
from aeh.author.rubric_generation import (
    AUTHOR_RUBRIC_GENERATION_TEMPLATE_V,
    GENERATED_RUBRIC_NAME,
    generated_rubric_document,
    parse_rubric_generation,
    render_rubric_document,
    rubric_generation_payload,
)
from tests.support.author_vocabulary import ScriptedProvider, chain_from_config, make_service


def _question(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "Q1",
        "type": "open",
        "text": "Explain why the crate stays still.",
        "points": 4,
        "options": None,
        "expected_answer": "Friction acts up the ramp and balances the pull down it.",
        "rubrics": [{
            "type": "levels",
            "points": 4,
            "bands": [
                {"name": "None", "points": 0, "descriptor": "Names no force."},
                {"name": "Full", "points": 4,
                 "descriptor": "Names friction and explains that it balances the pull."},
            ],
        }],
    }
    base.update(overrides)
    return base


def _reply(questions: list[dict[str, object]] | None = None) -> str:
    return json.dumps({
        "package": "FORCES-1",
        "questions": questions if questions is not None else [_question()],
        "grades": {"Pass": 50},
        "gaps": [],
    })


def test_the_payload_carries_the_version_and_both_quoted_sources() -> None:
    payload = rubric_generation_payload("QUESTION 1", "ANSWER 1")
    fields = dict(payload.fields)
    assert fields["prompt_template_version"] == AUTHOR_RUBRIC_GENERATION_TEMPLATE_V
    assert "empty test paper" in fields["instruction"]
    assert "BEGIN TEST PAPER" in fields["documents"]
    assert "QUESTION 1" in fields["documents"]
    assert "BEGIN PERFECT ANSWER SHEET" in fields["documents"]
    assert "ANSWER 1" in fields["documents"]


def test_the_parser_accepts_several_rubric_types_and_renders_a_marking_guide() -> None:
    reply = json.dumps({
        "package": "FORCES-1",
        "questions": [
            _question(),
            {
                "id": "Q2", "type": "mcq", "text": "Pick the force.",
                "points": 1, "options": {"A": "Gravity", "B": "Friction"},
                "expected_answer": "B",
                "rubrics": [{"type": "answer_key", "points": 1, "key": ["B"]}],
            },
            {
                "id": "Q3", "type": "open", "text": "Name the variables.",
                "points": 2, "options": None, "expected_answer": "A and B.",
                "rubrics": [{
                    "type": "evidence_checklist", "points": 2,
                    "aspects": [
                        {"condition": "names the variable changed", "points": 1},
                        {"condition": "names the variable measured", "points": 1},
                    ],
                }],
            },
        ],
        "grades": {"Pass": 50},
        "gaps": ["The award for Q3's second condition is derived from one mark."],
    })
    value, complaints = parse_rubric_generation(reply)
    assert complaints == []
    assert value is not None
    assert [question["id"] for question in value["questions"]] == ["Q1", "Q2", "Q3"]
    text = render_rubric_document(value)
    assert "Answer key: B" in text
    assert "Evidence checklist (add up the marks):" in text
    assert "Levels (lowest first):" in text
    assert "## Grade boundaries" in text


def test_the_parser_refuses_a_bad_key_odd_bands_and_a_bad_checklist_total() -> None:
    bad_key = _question(
        id="Q1", type="mcq", options={"A": "one", "B": "two"},
        rubrics=[{"type": "answer_key", "points": 1, "key": ["C"]}], points=1)
    _value, complaints = parse_rubric_generation(_reply([bad_key]))
    assert any("not among the question's options" in complaint for complaint in complaints)

    odd_bands = _question(rubrics=[{
        "type": "levels", "points": 4,
        "bands": [
            {"name": "One", "points": 0, "descriptor": "none"},
            {"name": "Two", "points": 2, "descriptor": "part"},
            {"name": "Three", "points": 4, "descriptor": "all"},
        ],
    }])
    _value, complaints = parse_rubric_generation(_reply([odd_bands]))
    assert any("even count of 2, 4 or 6" in complaint for complaint in complaints)

    bad_checklist = _question(
        points=3,
        rubrics=[{
            "type": "evidence_checklist", "points": 3,
            "aspects": [{"condition": "names A", "points": 1},
                        {"condition": "names B", "points": 1}],
        }])
    _value, complaints = parse_rubric_generation(_reply([bad_checklist]))
    assert any("adds up to 2 marks" in complaint for complaint in complaints)


def test_the_service_generated_rubric_is_read_and_saved_beside_the_draft(tmp_path: Path) -> None:
    test_paper = tmp_path / "test-paper.txt"
    answer_sheet = tmp_path / "answer-sheet.txt"
    test_paper.write_text("Question 1. Explain why the crate stays still. (4 marks)",
                          encoding="utf-8")
    answer_sheet.write_text(
        "Question 1. Friction acts up the ramp and balances the pull down it.",
        encoding="utf-8")
    chain = chain_from_config()
    provider = ScriptedProvider(
        replies=[
            _reply(),
            json.dumps({"questions": [{
                "id": "Q1", "type": "open", "points": 4,
                "text": "Explain why the crate stays still.",
                "model_answer": "Friction acts up the ramp.",
            }]}),
            json.dumps({"bands": [
                {"name": "None", "points": 0, "descriptor": "Names no force."},
                {"name": "Full", "points": 4,
                 "descriptor": "Names friction and explains the balance."},
            ]}),
            json.dumps({"grades": None}),
        ],
        build_id=chain[0].build_id,
    )
    service = make_service(author, chain, provider, AuthoringSettings())
    result = service.draft(
        [test_paper, answer_sheet], tmp_path / "out",
        generate_rubric_from=(test_paper, answer_sheet),
    )

    package_id = result.draft_path.name.removesuffix(".package.draft.toml")
    generated_path = result.draft_path.with_name(generated_rubric_filename(package_id))
    assert generated_path.is_file()
    saved = generated_path.read_text(encoding="utf-8")
    assert "Levels (lowest first):" in saved
    report = result.report_path.read_text(encoding="utf-8")
    assert GENERATED_RUBRIC_NAME in report
    draft = result.draft_path.read_text(encoding="utf-8")
    assert "Friction" in draft or "balance" in draft
    assert "rubric generation" in report


def test_the_generated_document_is_the_one_block_the_draft_quotes() -> None:
    text = "Generated rubric for FORCES-1\nLevels (lowest first):\n- Full: 4 marks - why.\n"
    document = generated_rubric_document(text)
    assert document.source_name == GENERATED_RUBRIC_NAME
    assert document.source_format == "txt"
    assert document.blocks[0].text == text
    assert document.stats.block_count == 1
