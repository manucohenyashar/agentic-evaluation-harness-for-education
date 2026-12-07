"""TC-REG-30: a question-scoped projection reads only that question's answer.

Traces: FR-EXTRACT-14, FR-JUDGE-40. Source: the 2026-12-06 live acceptance
(`docs/live-tests/05-console-teacher-walk.md`), where the English walkthrough graded
nothing because the scoped projection raised on three shapes the live reader produces:

- an untagged outer region wrapping the page footer, whose inner close sat immediately
  before the outer close (`1<!-- /region-->` + newline + `<!-- /region -->`) — the two
  removals overlapped and `LayoutText.edited` refused them;
- a question the student left blank (`state=blank`, empty body) — a matched question with
  no words was reported as "could not be isolated", so its extraction quarantined;
- an untagged page footer (`Page 1 of 1`) that intake attributes to the question in force
  — it reached the extractor and the judge as if it were the answer.

The fix keeps the refusal for a question the transcript does not carry at all: an answer
that cannot be found is a layout fault, while an answer that is genuinely empty is not.

Isolation: rung 0. Text only, no store, no provider.
"""

from __future__ import annotations

import pytest

from aeh.ingest.layout_text import OcrLayoutError, project_ocr

_OPEN = "<!-- region: {header} -->{body}<!-- /region -->"


def _block(header: str, body: str) -> str:
    return _OPEN.format(header=header, body=body)


def _transcript(*blocks: str) -> str:
    return "\n".join(blocks) + "\n"


def test_tc_reg_30_nested_region_wrapping_a_footer_is_projected_once():
    """The live nested shape: an untagged outer region contains a tagged footer, and the
    inner and outer close markers overlap. Both markers go; the answer stays."""
    markdown = _transcript(
        _block("kind=transcribed_text is_untrusted_content=1", "\nStudent: Sample\n"),
        _block("kind=transcribed_text conf=0.99 is_untrusted_content=1",
               "Q1. Who is the main character?<!-- /region -->"),
        _block("kind=transcribed_text question_id=Q1 conf=0.89 state=present is_untrusted_content=1",
               "The keeper."),
        _block("kind=transcribed_text is_untrusted_content=1",
               "\n" + _block("kind=transcribed_text conf=0.99", "Page 1 of 1") + "\n"),
    )
    view = project_ocr(markdown, question_id="Q1")
    assert view.text == "The keeper."
    assert view.canonical_ranges()
    ranges = view.canonical_ranges()
    assert markdown.encode("utf-8")[ranges[0][0]:ranges[0][1]] == b"The keeper."


def test_tc_reg_30_a_blank_answer_projects_as_empty_text_not_a_layout_fault():
    """`state=blank` is the reader saying the question was left empty. The projection
    returns no text; it must not raise, or extraction quarantines a blank answer."""
    markdown = _transcript(
        _block("kind=transcribed_text conf=0.99 is_untrusted_content=1",
               "Q2. Why does the keeper keep the lamp burning?"),
        _block("kind=transcribed_text conf=0.99 is_untrusted_content=1", "(no answer written)"),
        _block("kind=transcribed_text question_id=Q2 conf=0.99 state=blank is_untrusted_content=1", ""),
    )
    view = project_ocr(markdown, question_id="Q2")
    assert view.text == ""
    assert view.canonical_ranges() == ()


def test_tc_reg_30_an_untagged_page_footer_is_not_answer_text():
    """The reader leaves `Page 1 of 1` untagged after the last answer; intake attributes
    it to the question in force, but the answer sent to a model excludes it."""
    markdown = _transcript(
        _block("kind=transcribed_text conf=0.99 is_untrusted_content=1",
               "Q3. How does the keeper change?"),
        _block("kind=transcribed_text question_id=Q3 conf=0.99 state=present is_untrusted_content=1",
               "He stands taller."),
        _block("kind=transcribed_text conf=0.99 is_untrusted_content=1", "Page 1 of 1"),
    )
    assert project_ocr(markdown, question_id="Q3").text == "He stands taller."


def test_tc_reg_30_a_question_the_transcript_does_not_carry_still_refuses():
    """The empty-answer allowance is only for a matched region: a question with no
    region at all is a layout the projection cannot read."""
    markdown = _transcript(
        _block("kind=transcribed_text conf=0.99 is_untrusted_content=1",
               "Q1. Who is the main character?"),
        _block("kind=transcribed_text question_id=Q1 conf=0.99 state=present is_untrusted_content=1",
               "The keeper."),
    )
    with pytest.raises(OcrLayoutError):
        project_ocr(markdown, question_id="Q2")


def test_tc_reg_30_an_unscoped_projection_still_carries_the_whole_page():
    """The plain projection (no question) is unchanged: the clean layout keeps every
    region's text, so recorded full pages stay readable in the audit view."""
    markdown = _transcript(
        _block("kind=transcribed_text conf=0.99 is_untrusted_content=1", "Intro"),
        _block("kind=transcribed_text question_id=Q1 conf=0.99 state=present is_untrusted_content=1",
               "The keeper."),
    )
    assert project_ocr(markdown).text == "Intro\nThe keeper.\n"
