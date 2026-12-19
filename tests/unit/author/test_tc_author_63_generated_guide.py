"""`TC-AUTHOR-63`: the generated rubric a teacher reads, and the passing grade it uses.

The guide is written for a teacher: no software code ("mcq") and no acronym of its own, each
question set off by a line with its question, model answer and marking under their own
headings (FR-AUTHOR-42). A test whose documents settle no passing grade passes at 55% of its
marks, said on the guide and carried into the draft; a boundary the documents state stands.
"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest
from pypdf import PdfReader

import aeh.author as author
from aeh.author import AuthoringSettings
from aeh.author.rubric_generation import (
    default_pass_mark,
    parse_rubric_generation,
    render_rubric_document,
    total_marks,
    with_default_pass,
)
from aeh.grade.guide_pdf import BOTTOM, guide_pdf_bytes
from tests.support.author_vocabulary import ScriptedProvider, chain_from_config, make_service

_LEVELS = [{"name": "None", "points": 0, "descriptor": "Names no force."},
           {"name": "Full", "points": 4, "descriptor": "Names friction and the balance."}]


def _reply(grades: object = None, *, marks: int | None = 4) -> str:
    bands = [{**band, "points": band["points"] if marks else None} for band in _LEVELS]
    return json.dumps({"package": "FORCES-1", "grades": grades, "gaps": [], "questions": [
        {"id": "Q1", "type": "open", "text": "Explain why the crate stays still.",
         "points": marks, "options": None, "expected_answer": "Friction balances the pull.",
         "scheme_reason": "The marks depend on how well it is explained.",
         "rubrics": [{"type": "levels", "points": marks, "bands": bands}]},
        {"id": "Q2", "type": "mcq", "text": "Which is a force?", "points": 1,
         "options": {"A": "Friction", "B": "Colour"}, "expected_answer": "A",
         "rubrics": [{"type": "answer_key", "points": 1, "key": ["A"]}]},
        {"id": "Q3", "type": "mixed", "text": "Choose, then explain.", "points": 5,
         "options": {"A": "Up", "B": "Down"}, "expected_answer": "A",
         "rubrics": [{"type": "answer_key", "points": 1, "key": ["A"]},
                     {"type": "levels", "points": 4, "bands": _LEVELS}]},
    ]})


def _value(reply: str) -> dict:
    value, complaints = parse_rubric_generation(reply)
    assert complaints == [], complaints
    return value


def test_tc_author_63_a_the_guide_names_question_types_in_words() -> None:
    guide = render_rubric_document(_value(_reply()))
    assert "## Question Q1 — Written question — 4 marks" in guide
    assert "## Question Q2 — Multiple choice question — 1 mark" in guide
    assert "## Question Q3 — Multiple choice question with a written part — 5 marks" in guide
    assert not re.search(r"\bmcq\b|\bopen\b|\bmixed\b|answer_key|\bnull\b", guide, re.I), guide


def test_tc_author_63_b_every_question_is_set_off_and_headed() -> None:
    guide = render_rubric_document(_value(_reply()))
    sections = guide.split("\n---\n")
    assert len(sections) == 5  # the title, three questions, the grade boundaries
    for section in sections[1:4]:
        for heading in ("### Question", "### Model answer", "### How to mark it"):
            assert heading in section, section


def test_tc_author_63_c_text_that_looks_like_markup_stays_text() -> None:
    reply = json.loads(_reply())
    reply["questions"][0]["text"] = "Read this.\n# not a heading\n---\nThen answer."
    guide = render_rubric_document(_value(json.dumps(reply)))
    assert "\n # not a heading\n ---\n" in guide
    assert guide.count("\n---\n") == 4
    text = PdfReader(io.BytesIO(guide_pdf_bytes(guide))).pages[0].extract_text()
    assert "# not a heading" in text


@pytest.mark.parametrize(("total", "mark"), [(10, 6), (12, 7), (20, 11), (100, 55), (40, 22)])
def test_tc_author_63_d_the_pass_mark_is_55_percent_rounded_up(total: int, mark: int) -> None:
    assert default_pass_mark(total) == mark
    assert with_default_pass(None, total) == {"Fail": 0.0, "Pass": float(mark)}


def test_tc_author_63_e_a_stated_boundary_stands_and_a_missing_total_invents_none() -> None:
    assert with_default_pass({"Pass": 9.0, "Fail": 0.0}, 10) == {"Pass": 9.0, "Fail": 0.0}
    assert with_default_pass({"pass": None, "not yet": None}, 10) == {
        "pass": 6.0, "not yet": None}
    assert with_default_pass({"A": None, "B": 5.0}, 10) == {"A": None, "B": 5.0}
    assert with_default_pass(None, None) is None
    unmarked = _value(_reply(marks=None))
    assert total_marks(unmarked) is None
    assert "once every question has its marks" in render_rubric_document(unmarked)


def test_tc_author_63_f_the_guide_says_the_pass_mark_is_the_default() -> None:
    guide = render_rubric_document(_value(_reply()))
    assert "- Pass: 6 marks and above" in guide
    assert "this rubric uses 55% of the 10 marks, which is 5.5, rounded up" in guide
    stated = render_rubric_document(_value(_reply({"Pass": 9, "Fail": 0})))
    assert "- Pass: 9 marks and above" in stated
    assert "55%" not in stated


def test_tc_author_63_g_the_draft_carries_the_default_pass_mark(tmp_path: Path) -> None:
    test_paper, answers = tmp_path / "test-paper.txt", tmp_path / "answer-sheet.txt"
    test_paper.write_text("Question 1. Explain why the crate stays still. (4 marks)", "utf-8")
    answers.write_text("Question 1. Friction balances the pull.", "utf-8")
    reply = json.loads(_reply())
    reply["questions"] = reply["questions"][:1]
    chain = chain_from_config()
    provider = ScriptedProvider(replies=[
        json.dumps(reply),
        json.dumps({"questions": [{"id": "Q1", "type": "open", "points": 4,
                                   "text": "Explain why the crate stays still.",
                                   "model_answer": "Friction balances the pull."}]}),
        json.dumps({"bands": _LEVELS}),
        json.dumps({"grades": None}),
    ], build_id=chain[0].build_id)
    service = make_service(author, chain, provider, AuthoringSettings())
    result = service.draft([test_paper, answers], tmp_path / "out",
                           generate_rubric_from=(test_paper, answers))
    draft = Path(result.draft_path).read_text("utf-8")
    assert '"Pass" = 3' in draft, draft
    assert "PLACEHOLDER: grades" not in draft


def test_tc_author_63_h_the_pdf_fits_the_page_and_never_strands_a_heading() -> None:
    """A long guide: every line inside the margins, no page ending on a heading, the same
    bytes each time. The words are read back with an independent PDF reader."""
    reply = json.loads(_reply())
    reply["questions"] = [
        {**reply["questions"][0], "id": f"Q{n}",
         "text": "Explain in your own words, with reasons and an example from the lesson, "
                 * (1 + n % 4) + "x" * 130}
        for n in range(1, 16)]
    guide = render_rubric_document(_value(json.dumps(reply)))
    data = guide_pdf_bytes(guide)
    assert data == guide_pdf_bytes(guide)
    reader = PdfReader(io.BytesIO(data))
    assert len(reader.pages) > 3
    for number, page in enumerate(reader.pages, start=1):
        lines = [line for line in page.extract_text().splitlines() if line.strip()]
        assert f"Page {number} of {len(reader.pages)}" in lines[-1]
        assert lines[-2] not in ("Question", "Model answer", "How to mark it",
                                 "Why it is marked this way"), lines[-4:]
        assert not lines[-2].startswith("Question Q"), lines[-4:]
        stream = page.get_contents().get_data().decode("cp1252")
        heights = [float(y) for y in re.findall(r"Tf [\d.]+ ([\d.]+) Td", stream)]
        assert all(y >= BOTTOM for y in heights if y != 36), min(heights)
        assert " re " not in stream
    joined = " ".join(page.extract_text() for page in reader.pages)
    assert all(f"Question Q{n} — Written question — 4 marks" in joined for n in range(1, 16))
