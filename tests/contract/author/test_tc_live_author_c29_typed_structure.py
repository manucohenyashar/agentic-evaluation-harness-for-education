"""TC-LIVE-AUTHOR-C-29 — `CT-AUTHOR-29`: `inspect_source` returns typed, ordered blocks
(TS-171, #969; test plan §4.8.1.4, fixture recipe D from §4.8.1.2).

| Case | Clause | Kind | Consumer | Rung / priority |
|---|---|---|---|---|
| TC-LIVE-AUTHOR-C-29 | CT-AUTHOR-29 | data | `M-CONSOLE` | 2 / P1 |

The clause promises *typed ordered blocks and per-page availability* (FR-AUTHOR-35/36/37),
with an unknown physical page as null. The oracle is the independently authored D tree in
`tests/support/author_preview_documents.py` — never a value read back from the parser.

What each assertion breaks if wrong:

* DOCX block kinds and order, heading levels, list depths, the table's merged and empty
  cells, the image's position inside its paragraph, and the unsupported construct's
  location — the live finding this clause answers is a preview that flattens everything
  into one generic list item (the baseline read in §4.8.1 reports exactly that).
* Every DOCX/TXT block has `page is None`: a reflowed format must not invent physical pages.
* `text + break_after` over the TXT blocks gives the decoded source back exactly: tabs,
  indentation, the blank line and Unicode must survive, or the preview has rewritten the
  teacher's text.
* The PDF page inventory reports page 2 as carrying no text, and no block claims page 2:
  absence of semantic text is page availability, not a generic block.
"""

from __future__ import annotations

import pytest

from aeh.author import inspect_source
from tests.support.author_preview_documents import (
    EQUATION_PREFIX,
    PICTURE_PREFIX,
    TXT_UTF8,
    build_documents,
)

pytestmark = [pytest.mark.contract]

EXPECTED_DOCX_KINDS = [
    "heading", "paragraph", "heading", "list_item", "list_item", "table",
    "paragraph", "image_ref", "paragraph", "unsupported", "paragraph",
]


def test_tc_live_author_c29_docx_retains_its_typed_tree_and_has_no_physical_pages():
    documents = build_documents()
    preview = inspect_source(documents.docx, "docx")

    assert preview.disposition == "readable"
    assert preview.media_type == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    # a reflowed format has no physical pages: null, not a fabricated 1
    assert preview.page_count is None
    assert preview.pages == ()
    assert all(block.page is None for block in preview.blocks)

    kinds = [block.kind for block in preview.blocks]
    assert kinds == EXPECTED_DOCX_KINDS, (
        "the DOCX tree collapsed: expected the D recipe's ordered typed blocks, got "
        f"{kinds}")
    assert [block.ordinal for block in preview.blocks] == list(range(len(preview.blocks)))

    headings = [block for block in preview.blocks if block.kind == "heading"]
    assert [(block.text, block.level) for block in headings] == [
        ("Title", 1), ("Level two heading", 2)]

    lists = [block for block in preview.blocks if block.kind == "list_item"]
    assert [(block.text, block.level) for block in lists] == [
        ("top bullet", 1), ("nested bullet", 2)]
    assert [block.ordered for block in lists] == [False, False], (
        "bulleted list levels must not be reported as numbered")

    # the paragraph's in-paragraph break survives as a character, not as two paragraphs
    assert preview.blocks[1].text == "first part\nsecond part"

    # the table keeps rows, cells, the vertical merge and the empty cell as fields
    table = next(block for block in preview.blocks if block.kind == "table")
    assert table.rows is not None
    assert [[(cell.row, cell.column, cell.text) for cell in row] for row in table.rows] == [
        [(0, 0, "A1"), (0, 1, "B1")],
        [(1, 1, "")],
    ], "a merged cell must span the rows it covers, and the empty cell must have no text"
    assert table.rows[0][0].row_span == 2
    assert table.rows[1][0].text == "" and table.rows[1][0].column == 1

    # a mark inside a paragraph is positioned by the paragraph's ordinal and a character
    # offset — not promoted into a generic block
    picture = next(block for block in preview.blocks if block.kind == "image_ref")
    picture_paragraph = next(
        block for block in preview.blocks if block.text == PICTURE_PREFIX)
    assert picture.within == picture_paragraph.ordinal
    assert picture.offset == len(PICTURE_PREFIX)

    equation = next(
        block for block in preview.blocks if block.kind == "unsupported")
    equation_paragraph = next(
        block for block in preview.blocks if block.text == EQUATION_PREFIX)
    assert equation.construct == "equation"
    assert equation.within == equation_paragraph.ordinal
    assert equation.offset == len(EQUATION_PREFIX)

    warning_codes = [warning.code for warning in preview.warnings]
    assert "image_not_carried" in warning_codes
    assert "equation_not_carried" in warning_codes
    assert {warning.block for warning in preview.warnings} >= {
        picture.ordinal, equation.ordinal}, "warnings must point at the block they qualify"


def test_tc_live_author_c29_txt_retains_every_character_and_its_indentation():
    documents = build_documents()
    preview = inspect_source(documents.txt, "txt")

    assert preview.disposition == "readable"
    assert preview.media_type == "text/plain"
    assert preview.page_count is None and preview.pages == ()
    assert all(block.page is None for block in preview.blocks)

    rebuilt = "".join(block.text + block.break_after for block in preview.blocks)
    assert rebuilt == TXT_UTF8, (
        "joining text + break_after must give the decoded source back exactly; got "
        f"{rebuilt!r}")

    texts = [block.text for block in preview.blocks]
    assert "Résumé" in texts, "Unicode must survive decoding"
    assert "A\tB" in texts, "a tab is the teacher's content, not whitespace to collapse"
    assert "  second" in texts, "leading indentation must survive"
    assert any(block.kind == "paragraph" and block.text == "" and block.break_after == "\n"
               for block in preview.blocks), "the blank line must remain a block"

    # anything the preview inferred is marked as guessed rather than original formatting
    inferred = [block for block in preview.blocks if block.inferred]
    assert inferred, "the D TXT's heading/list shape is inferred, so it must be marked"
    guessed = {warning.block for warning in preview.warnings
               if warning.code == "structure_guessed"}
    assert {block.ordinal for block in inferred} <= guessed


def test_tc_live_author_c29_txt_legacy_encoding_is_decoded_and_marked_inferred():
    documents = build_documents()
    preview = inspect_source(documents.txt_legacy, "txt")

    assert preview.disposition == "readable"
    assert "Résumé" in [block.text for block in preview.blocks], (
        "a supported legacy encoding must decode its characters, not replace them")
    assert "encoding_fallback" in [warning.code for warning in preview.warnings]


def test_tc_live_author_c29_pdf_pages_report_their_own_text_availability():
    documents = build_documents()
    preview = inspect_source(documents.pdf, "pdf")

    assert preview.disposition == "readable"
    assert preview.media_type == "application/pdf"
    assert preview.page_count == 2
    assert [(page.page, page.has_text) for page in preview.pages] == [(1, True), (2, False)], (
        "page availability must be per page: page 1 has semantic text, the image-only "
        "page 2 does not")

    assert any("PDF-ONE" in block.text for block in preview.blocks)
    assert all(block.page == 1 for block in preview.blocks), (
        "no block may claim a physical page it does not come from; page 2 is image-only")
    assert not any("PDF-TWO" in block.text for block in preview.blocks), (
        "image-only page text is not semantic text")
