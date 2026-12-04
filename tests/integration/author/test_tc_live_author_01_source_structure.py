"""`TC-LIVE-AUTHOR-01` — fixture D's Word and plain-text documents as typed structure.

Test plan §4.8.1.3 (`TC-LIVE-AUTHOR-01`, `FR-AUTHOR-35/36`, rung 2, P1). Issue #977 (TS-179).

**What is asserted.** The ordered block types, heading levels, list nesting, table cells and
their spans, and the picture's and equation's locations are compared to a tree this file
authors by hand — never to a tree the parser produced. A parser that flattens the table into
one block, drops a merge, reports a fabricated physical page for a format that has none, or
lets the picture's alternative text become document text fails here. The TXT arm checks that
tabs, leading indentation, the accented character and the line breaks survive exactly, that
inferred headings are marked `inferred`, and that joining `text + break_after` gives back the
decoded source.

**Isolation (rung 2).** The real local normalizer and parser read the bytes; there is no
model and no socket. The fixture is generated (test plan §4.8: fixtures are not committed as
binaries), so the case can assert the tree it authored.

**Not written ahead.** `inspect_source` and its typed `SourcePreview` are on `main`
(#1009/#1011/#1020), so the case is expected green and carries no `writtenahead` marker.
"""

from __future__ import annotations

import pytest

from aeh.author import inspect_source
from aeh.author.preview_types import PreviewBlock
from aeh.author.settings import SourceLimits
from tests.support.live_amendment_fixtures import (
    DOCX_EQUATION_OFFSET,
    DOCX_IMAGE_OFFSET,
    DOCX_PARAGRAPH_WITH_EQUATION,
    DOCX_PARAGRAPH_WITH_IMAGE,
    TXT_TEXT,
    build_docx,
    build_txt,
)

pytestmark = pytest.mark.integration

CASE = "TC-LIVE-AUTHOR-01"


def _blocks(preview) -> tuple[PreviewBlock, ...]:
    return tuple(preview.blocks)


#: The independently authored DOCX tree: `(kind, level, ordered, text)` per top-level block.
#: The table's rows and cells are asserted separately below; the picture and the equation are
#: blocks of their own, following the paragraph they stand within.
_DOCX_TOP_LEVEL = (
    ("heading", None, None, "Teacher Test"),
    ("paragraph", None, None, "first\nsecond"),
    ("heading", 2, None, "Section Two"),
    ("list_item", 1, False, "top bullet"),
    ("list_item", 2, False, "nested bullet"),
    ("table", None, None, "merged down\t\tacross\n\t\tright"),
    ("paragraph", None, None, "before image  after image"),
    ("image_ref", None, None, "a square"),
    ("paragraph", None, None, "math before  math after"),
    ("unsupported", None, None, ""),
)

#: The table's authored grid: `(row, column, row_span, col_span, text)` per present cell. The
#: first row's first cell spans two rows and the first row's third cell spans two columns;
#: the covered grid positions have no cell of their own.
_DOCX_TABLE_CELLS = (
    (0, 0, 2, 1, "merged down"),
    (0, 1, 1, 1, ""),
    (0, 2, 1, 2, "across"),
    (1, 1, 1, 1, ""),
    (1, 2, 1, 1, ""),
    (1, 3, 1, 1, "right"),
)


def test_tc_live_author_01_docx_structure_is_the_authored_tree():
    """`TC-LIVE-AUTHOR-01` (P1): DOCX block order, levels, spans and marks match the authored
    tree; the picture and the equation stand where the document puts them; no page number is
    invented for a format with no physical pages."""
    preview = inspect_source(build_docx(), "docx", SourceLimits())
    assert preview.disposition == "readable", (
        f"{CASE}: the authored Word document is a sound readable source, and the preview said "
        f"{preview.disposition!r} ({preview.reason_code}: {preview.reason})")
    assert preview.page_count is None and preview.pages == (), (
        f"{CASE}: a DOCX has no physical pages; the preview reported page_count "
        f"{preview.page_count!r} and {len(preview.pages)} page(s) — a fabricated page number "
        f"is exactly the silent claim this case refuses")
    blocks = _blocks(preview)
    observed = [(block.kind, block.level, block.ordered, block.text) for block in blocks]
    assert observed == list(_DOCX_TOP_LEVEL), (
        f"{CASE}: the DOCX tree is not the authored one.\nobserved: {observed!r}\n"
        f"authored: {list(_DOCX_TOP_LEVEL)!r}")
    assert all(block.page is None for block in blocks), (
        f"{CASE}: a DOCX block carries a physical page: "
        f"{[(b.kind, b.page) for b in blocks if b.page is not None]}")
    assert all(block.inferred is False for block in blocks), (
        f"{CASE}: Word structure is declared, not guessed; a DOCX block is marked inferred")

    table = blocks[5]
    assert table.rows is not None, f"{CASE}: the table carries no cells"
    cells = tuple((cell.row, cell.column, cell.row_span, cell.col_span, cell.text)
                  for row in table.rows for cell in row)
    assert cells == _DOCX_TABLE_CELLS, (
        f"{CASE}: the table's cells/spans are not the authored grid.\nobserved: {cells!r}\n"
        f"authored: {_DOCX_TABLE_CELLS!r}")

    picture = blocks[7]
    assert picture.within == DOCX_PARAGRAPH_WITH_IMAGE and picture.offset == DOCX_IMAGE_OFFSET, (
        f"{CASE}: the inline picture is at within={picture.within!r}, offset={picture.offset!r}; "
        f"the document places it inside paragraph {DOCX_PARAGRAPH_WITH_IMAGE} at offset "
        f"{DOCX_IMAGE_OFFSET}")
    assert picture.text == "a square", (
        f"{CASE}: the picture's alternative text is its description, and it is {picture.text!r}")

    equation = blocks[9]
    assert (equation.construct, equation.within, equation.offset) == (
        "equation", DOCX_PARAGRAPH_WITH_EQUATION, DOCX_EQUATION_OFFSET), (
        f"{CASE}: the unsupported construct is at {equation.construct!r}, within "
        f"{equation.within!r}, offset {equation.offset!r}; the document places an equation "
        f"inside paragraph {DOCX_PARAGRAPH_WITH_EQUATION} at offset {DOCX_EQUATION_OFFSET}")

    warnings = {(warning.code, warning.block) for warning in preview.warnings}
    assert ("image_not_carried", 7) in warnings and ("equation_not_carried", 9) in warnings, (
        f"{CASE}: the picture and the equation must each be named where they stand; the "
        f"warnings were {warnings!r}")


def test_tc_live_author_01_txt_preserves_characters_and_marks_inference():
    """`TC-LIVE-AUTHOR-01` (P1), TXT arm: Unicode, the tab, the leading spaces and the line
    breaks survive exactly; inferred headings are marked; joining `text + break_after` gives
    the decoded source back."""
    preview = inspect_source(build_txt(), "txt", SourceLimits())
    assert preview.disposition == "readable", (
        f"{CASE}: the authored text file is readable, and the preview said "
        f"{preview.disposition!r} ({preview.reason_code})")
    assert preview.page_count is None and preview.pages == (), (
        f"{CASE}: a TXT has no physical pages; the preview invented "
        f"{preview.page_count!r}/{preview.pages!r}")
    blocks = _blocks(preview)
    observed = [(block.kind, block.level, block.inferred, block.text, block.break_after)
                for block in blocks]
    authored = [
        ("paragraph", None, False, "Résumé", "\n"),
        ("heading", 1, True, "A\tB", "\n"),
        ("heading", 2, True, "  second", "\n"),
        ("paragraph", None, False, "", "\n"),
        ("paragraph", None, False, "last line", ""),
    ]
    assert observed == authored, (
        f"{CASE}: the TXT tree is not the authored one.\nobserved: {observed!r}\n"
        f"authored: {authored!r}")
    joined = "".join(block.text + block.break_after for block in blocks)
    assert joined == TXT_TEXT, (
        f"{CASE}: joining text + break_after does not give the decoded source back: "
        f"{joined!r} != {TXT_TEXT!r} — a character was dropped or rewritten")
    assert "\t" in joined and joined.startswith("Résumé") and "  second" in joined, (
        f"{CASE}: the tab, the accented character or the leading indentation did not survive: "
        f"{joined!r}")
    assert {block.inferred for block in blocks if block.kind == "heading"} == {True}, (
        f"{CASE}: inferred headings must be marked `inferred`; the inferred flags were "
        f"{[(b.text, b.inferred) for b in blocks if b.kind == 'heading']!r}")
    assert all(block.page is None for block in blocks), (
        f"{CASE}: a TXT block carries a fabricated page number")


def test_tc_live_author_01_supported_legacy_text_decodes_with_a_named_fallback():
    """`TC-LIVE-AUTHOR-01` (P1), legacy arm: a supported non-UTF-8 encoding decodes to the
    same authored characters and carries the `encoding_fallback` warning."""
    preview = inspect_source(build_txt("cp1252"), "txt", SourceLimits())
    assert preview.disposition == "readable", (
        f"{CASE}: the cp1252 text is a supported legacy encoding, and the preview said "
        f"{preview.disposition!r} ({preview.reason_code})")
    joined = "".join(block.text + block.break_after for block in preview.blocks)
    assert joined == TXT_TEXT, (
        f"{CASE}: the decoded legacy text is not the authored text: {joined!r} != "
        f"{TXT_TEXT!r} — the accented character or the tab was lost")
    codes = {warning.code for warning in preview.warnings}
    assert "encoding_fallback" in codes, (
        f"{CASE}: a non-UTF-8 file must say it was read as a legacy encoding; the warnings "
        f"were {codes!r}")


@pytest.mark.parametrize(("source", "label"), [
    (TXT_TEXT.replace("\n", "\r\n") + "\r\n", "CRLF and a trailing blank line"),
    ("word\n\n", "a trailing blank line"),
    ("line\rline\r", "bare CR line endings"),
], ids=["crlf", "trailing-blank", "cr"])
def test_tc_live_author_01_line_endings_and_trailing_blank_lines_survive(source, label):
    """`TC-LIVE-AUTHOR-01` (P1), line-ending arm: CRLF, bare CR and a trailing blank line are
    preserved exactly by `text + break_after`, never normalized away."""
    preview = inspect_source(source.encode("utf-8"), "txt", SourceLimits())
    assert preview.disposition == "readable", (
        f"{CASE}: {label} is readable, and the preview said {preview.disposition!r}")
    joined = "".join(block.text + block.break_after for block in preview.blocks)
    assert joined == source, (
        f"{CASE}: {label} was normalized or dropped: {joined!r} != {source!r}")
