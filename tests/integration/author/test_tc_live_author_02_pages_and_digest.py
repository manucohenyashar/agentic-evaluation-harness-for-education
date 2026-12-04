"""`TC-LIVE-AUTHOR-02` — fixture D's PDF pages and the digest-bound page read.

Test plan §4.8.1.3 (`TC-LIVE-AUTHOR-02`, `FR-AUTHOR-37/38`, rung 2, P1). Issue #977 (TS-179).

**What is asserted.** The PDF's inventory is two pages and only page 1 carries text. A page
request for 0, 1, 2, 3 answers a picture for the two real pages and a named `invalid_page`
for the two that do not exist — never another page's picture. A wrong digest is a
`digest_mismatch` with a next step and no picture. The DOCX arm compares the unavailable
renderer (a named reason and the original-file next step) with a configured renderer (a
`converted_page` label and the font/structure limitations), and checks that the rendition's
digest is still the original bytes' digest and that those bytes are unchanged.

**The landmark oracle.** The raster is decoded and its black pixels counted by quadrant: the
authored page 1 draws its landmark upper-left, page 2 lower-right, so a cached or
substituted page shows ink in the wrong quadrant. This is the plan's *"decoded raster
landmark comparison"*, not a screenshot comparison across engines.

**Isolation (rung 2).** The real local rasterizer (`pypdf` + `pdfium` in the worker process)
draws the pages. The DOCX available-renderer arm uses the §4.8.2 injected-renderer seam,
because no supported Word renderer is installed on the test box; the unavailable arm is the
shipped default. There is no model and no socket.

**Not written ahead.** `render_source_page` is on `main` (#1011/#1020), so the case is
expected green and carries no `writtenahead` marker.
"""

from __future__ import annotations

import hashlib
import json

import pytest

from aeh.author import inspect_source, render_source_page
from aeh.author.settings import SourceLimits
from tests.support.live_amendment_fixtures import (
    PDF_PAGE_ONE_TEXT,
    black_quadrants,
    build_docx,
    build_two_page_pdf,
    docx_renderer_double,
)

pytestmark = pytest.mark.integration

CASE = "TC-LIVE-AUTHOR-02"
DOCX_RENDERER_ENV = "HARNESS_AUTHOR_DOCX_RENDERER"


def test_tc_live_author_02_pdf_inventory_and_page_requests():
    """`TC-LIVE-AUTHOR-02` (P1): two pages, text only on page 1, and pages 1/2 answer their
    own picture while 0/3 answer a named `invalid_page`."""
    data = build_two_page_pdf()
    digest = hashlib.sha256(data).hexdigest()
    preview = inspect_source(data, "pdf", SourceLimits())
    assert preview.disposition == "readable", (
        f"{CASE}: the authored PDF is readable, and the preview said {preview.disposition!r} "
        f"({preview.reason_code})")
    assert preview.page_count == 2 and [(page.page, page.has_text) for page in preview.pages] \
        == [(1, True), (2, False)], (
        f"{CASE}: the inventory is not two pages with text on page 1 only: "
        f"page_count={preview.page_count!r}, pages={preview.pages!r}")
    assert {block.page for block in preview.blocks} == {1}, (
        f"{CASE}: the only text block must come from page 1; blocks were "
        f"{[(b.kind, b.page, b.text) for b in preview.blocks]!r}")
    assert any(block.text == PDF_PAGE_ONE_TEXT for block in preview.blocks), (
        f"{CASE}: page 1's authored text {PDF_PAGE_ONE_TEXT!r} is missing from the preview")

    pages = {number: render_source_page(data, digest, number, SourceLimits())
             for number in (0, 1, 2, 3)}
    assert (pages[0].error, pages[3].error) == ("invalid_page", "invalid_page"), (
        f"{CASE}: pages 0 and 3 do not exist; the read answered "
        f"{[(n, pages[n].error, pages[n].cause) for n in (0, 3)]!r} — an out-of-range request "
        f"must never return another page's picture")
    for number in (0, 3):
        page = pages[number]
        assert page.image is None and page.reason and page.next_step, (
            f"{CASE}: page {number} is a named failure with a next step and no picture; got "
            f"image={page.image is not None}, reason={page.reason!r}, "
            f"next_step={page.next_step!r}")

    quadrants = {}
    for number in (1, 2):
        page = pages[number]
        assert page.error is None and page.image is not None, (
            f"{CASE}: page {number} exists and must be drawn; got error={page.error!r}, "
            f"cause={page.cause!r}, reason={page.reason!r}")
        assert (page.digest, page.page, page.page_count) == (digest, number, 2), (
            f"{CASE}: page {number}'s picture is not bound to the requested digest/page: "
            f"digest={page.digest!r}, page={page.page!r}, page_count={page.page_count!r}")
        assert page.representation == "source_page" and page.media_type == "image/png", (
            f"{CASE}: a PDF page is the source page itself, drawn as a PNG; got "
            f"representation={page.representation!r}, media_type={page.media_type!r}")
        assert page.width and page.height, (
            f"{CASE}: page {number}'s picture has no size")
        quadrants[number] = black_quadrants(page.image)

    assert quadrants[1]["top-left"] > 0 and quadrants[1]["bottom-right"] == 0, (
        f"{CASE}: page 1's authored landmark is upper-left, and its ink is "
        f"{quadrants[1]!r} — the picture is not page 1")
    assert quadrants[2]["bottom-right"] > 0 and quadrants[2]["top-left"] == 0, (
        f"{CASE}: page 2's authored landmark is lower-right, and its ink is "
        f"{quadrants[2]!r} — the picture is not page 2 (a cached page 1 would show here)")


def test_tc_live_author_02_wrong_digest_never_returns_a_page():
    """`TC-LIVE-AUTHOR-02` (P1): a mismatched digest is a named `layout_unavailable` with a
    next step and no picture — never the requested page."""
    data = build_two_page_pdf()
    result = render_source_page(data, "0" * 64, 1, SourceLimits())
    assert (result.error, result.cause) == ("layout_unavailable", "digest_mismatch"), (
        f"{CASE}: a wrong digest answered error={result.error!r}, cause={result.cause!r}; it "
        f"must be the named digest mismatch")
    assert result.image is None, (
        f"{CASE}: a mismatched digest returned a picture — another source's page")
    assert result.reason and result.next_step, (
        f"{CASE}: a digest mismatch must say what is wrong and what to do; got "
        f"reason={result.reason!r}, next_step={result.next_step!r}")


def test_tc_live_author_02_docx_unavailable_and_available_renderer(monkeypatch, tmp_path):
    """`TC-LIVE-AUTHOR-02` (P1), DOCX arm: the unavailable renderer is a named failure with a
    next step; the configured renderer is a `converted_page` with the font/structure
    limitations, the original digest, and the original bytes unchanged."""
    data = build_docx()
    digest = hashlib.sha256(data).hexdigest()
    before = bytes(data)

    monkeypatch.delenv(DOCX_RENDERER_ENV, raising=False)
    unavailable = render_source_page(data, digest, 1, SourceLimits())
    assert (unavailable.error, unavailable.cause) == (
        "layout_unavailable", "renderer_not_configured"), (
        f"{CASE}: with no configured Word renderer the answer is a named "
        f"renderer_not_configured; got error={unavailable.error!r}, "
        f"cause={unavailable.cause!r}")
    assert unavailable.image is None and unavailable.next_step, (
        f"{CASE}: the unavailable arm must supply the next step (open it in Word or save a "
        f"PDF) and no picture; got next_step={unavailable.next_step!r}, "
        f"image={unavailable.image is not None}")
    assert "PDF" in unavailable.next_step or "Word" in unavailable.next_step, (
        f"{CASE}: the next step does not name a way to see the page: "
        f"{unavailable.next_step!r}")

    monkeypatch.setenv(DOCX_RENDERER_ENV, json.dumps(docx_renderer_double(tmp_path)))
    available = render_source_page(data, digest, 1, SourceLimits())
    assert available.error is None and available.image is not None, (
        f"{CASE}: a configured renderer produced no picture: error={available.error!r}, "
        f"cause={available.cause!r}, reason={available.reason!r}")
    assert available.representation == "converted_page", (
        f"{CASE}: a Word rendition is a converted copy, never the original; got "
        f"representation={available.representation!r}")
    assert "converted" in (available.label or "").lower(), (
        f"{CASE}: the rendition's label must say it is a converted copy: "
        f"{available.label!r}")
    limitations = " ".join(available.limitations).lower()
    assert "fonts" in limitations and "page breaks" in limitations, (
        f"{CASE}: the known layout limitations must name fonts and page breaks: "
        f"{available.limitations!r}")
    assert available.digest == digest and available.page == 1, (
        f"{CASE}: the rendition is bound to the requested source digest/page; got "
        f"digest={available.digest!r}, page={available.page!r}")
    assert bytes(data) == before and hashlib.sha256(data).hexdigest() == digest, (
        f"{CASE}: the rendition replaced or altered the original bytes; the original digest "
        f"must stay identical")
