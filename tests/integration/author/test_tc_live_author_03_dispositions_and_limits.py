"""`TC-LIVE-AUTHOR-03` — fixture D's dispositions, configured-limit edges and inert reads.

Test plan §4.8.1.3 (`TC-LIVE-AUTHOR-03`, `FR-AUTHOR-39`, `NFR-AUTHOR-08/09`, rung 2–3, P0).
Issue #977 (TS-179).

**What is asserted.** A structurally valid source without machine-readable text is
`needs_reading`, not `refused`; a corrupt, password-protected, legacy or unsupported input is
`refused` with a reason and a next step and no blocks. The configured byte/page/raster limits
answer exactly at `L−1`, `L` and `L+1`. A benign external reference is reported and never
followed — the socket guard is the disconnected sink, and it records zero attempts. A page
request is the whole valid page or a named failure, never a partial picture; the renderer's
time and raster bounds are named; and the worker's scratch folder is gone on both the
success and failure exits.

**Isolation (rung 2–3).** Real local parsers, the real rasterizer in its worker process, and
the real socket guard. The failing-renderer and available-renderer arms use the §4.8.2
injected-renderer seam, because no supported Word renderer is installed here.

**Not written ahead.** `inspect_source`, `render_source_page` and the limit knobs are on
`main` (#1009/#1011/#1020), so the case is expected green and carries no `writtenahead`
marker.
"""

from __future__ import annotations

import hashlib
import json

import pytest

from aeh.author import inspect_source, render_source_page
from aeh.author.settings import SourceLimits
from tests.support.live_amendment_fixtures import (
    LEGACY_DOC_BYTES,
    build_docx,
    build_docx_with_external_image,
    build_encrypted_pdf,
    build_failing_docx_renderer,
    build_image_only_pdf,
    build_two_page_pdf,
    build_txt,
    docx_renderer_double,
    rendition_scratch_dirs,
)

pytestmark = pytest.mark.integration

CASE = "TC-LIVE-AUTHOR-03"
DOCX_RENDERER_ENV = "HARNESS_AUTHOR_DOCX_RENDERER"


def _assert_refused(preview, code: str) -> None:
    assert preview.disposition == "refused" and preview.reason_code == code, (
        f"{CASE}: expected a refused source with reason_code {code!r}, got "
        f"disposition={preview.disposition!r}, reason_code={preview.reason_code!r}, "
        f"reason={preview.reason!r}")
    assert preview.reason and preview.next_step, (
        f"{CASE}: a refusal must carry what is wrong and what to do; got "
        f"reason={preview.reason!r}, next_step={preview.next_step!r}")
    assert preview.blocks == () and preview.pages == () and preview.page_count is None, (
        f"{CASE}: a refused source must return no authoritative blocks or pages; got "
        f"{len(preview.blocks)} block(s), {len(preview.pages)} page(s), "
        f"page_count={preview.page_count!r}")


def test_tc_live_author_03_dispositions_are_truthful():
    """`TC-LIVE-AUTHOR-03` (P0): `needs_reading` for a valid image-only source, `refused` for
    every unusable one, each with a truthful next action and no partial content."""
    clean = inspect_source(build_txt(), "txt", SourceLimits())
    assert clean.disposition == "readable" and clean.reason_code is None, (
        f"{CASE}: clean text is readable with no reason, not {clean.disposition!r}/"
        f"{clean.reason_code!r}")
    scanned = inspect_source(build_image_only_pdf(), "pdf", SourceLimits())
    assert scanned.disposition == "needs_reading", (
        f"{CASE}: a valid image-only PDF is `needs_reading` (FR-AUTHOR-39), not "
        f"{scanned.disposition!r} — no text is not the same as a bad upload")
    assert scanned.reason_code == "no_text_layer" and scanned.next_step, (
        f"{CASE}: the scan's reason and next step are missing: "
        f"{scanned.reason_code!r}, {scanned.next_step!r}")
    assert "page reader" in scanned.next_step, (
        f"{CASE}: the next action must name the page reader the draft uses: "
        f"{scanned.next_step!r}")
    assert scanned.blocks == () and [(p.page, p.has_text) for p in scanned.pages] == [(1, False)], (
        f"{CASE}: the image-only inventory is one page with no text and no authoritative "
        f"blocks; got blocks={scanned.blocks!r}, pages={scanned.pages!r}")

    _assert_refused(inspect_source(build_encrypted_pdf(), "pdf", SourceLimits()),
                    "password_protected")
    from harness.corpora.adv_pdf import build_construct
    _assert_refused(inspect_source(build_construct("ADV-PDF-14"), "pdf", SourceLimits()),
                    "corrupt")
    _assert_refused(inspect_source(LEGACY_DOC_BYTES, "doc", SourceLimits()), "legacy_word")
    _assert_refused(inspect_source(b"plain words", "xyz", SourceLimits()), "unsupported_type")


def test_tc_live_author_03_configured_limits_answer_at_the_edge():
    """`TC-LIVE-AUTHOR-03` (P0): byte and page quotas refuse at `L−1` and pass at `L`/`L+1`;
    the raster quota refuses at `L−1` and draws at `L`/`L+1`."""
    data = build_two_page_pdf()
    size, pages = len(data), 2
    for limit, expected in ((size - 1, "refused"), (size, "readable"), (size + 1, "readable")):
        preview = inspect_source(data, "pdf", SourceLimits(max_bytes=limit))
        assert preview.disposition == expected, (
            f"{CASE}: with max_bytes={limit} ({limit - size:+d} from L={size}) the disposition "
            f"is {preview.disposition!r}, not {expected!r}")
        if expected == "refused":
            assert preview.limit == "bytes" and preview.reason and preview.next_step
    for limit, expected in ((pages - 1, "refused"), (pages, "readable"), (pages + 1, "readable")):
        preview = inspect_source(data, "pdf", SourceLimits(max_pages=limit))
        assert preview.disposition == expected, (
            f"{CASE}: with max_pages={limit} ({limit - pages:+d} from L={pages}) the "
            f"disposition is {preview.disposition!r}, not {expected!r}")
        if expected == "refused":
            assert preview.limit == "pages"

    digest = hashlib.sha256(data).hexdigest()
    drawn = render_source_page(data, digest, 1, SourceLimits())
    assert drawn.error is None and drawn.image is not None, (
        f"{CASE}: precondition — the page draws at the default raster bound")
    raster = drawn.width * drawn.height
    over = render_source_page(data, digest, 1, SourceLimits(max_raster_pixels=raster - 1))
    assert (over.error, over.limit) == ("limit_exceeded", "raster_pixels"), (
        f"{CASE}: a raster quota one pixel under the page's size must refuse by name; got "
        f"error={over.error!r}, limit={over.limit!r}")
    assert over.image is None and over.reason and over.next_step, (
        f"{CASE}: an over-limit page is a named failure, never a partial picture")
    for limit in (raster, raster + 1):
        within = render_source_page(data, digest, 1, SourceLimits(max_raster_pixels=limit))
        assert within.error is None and within.image is not None, (
            f"{CASE}: a raster quota at {limit} ({limit - raster:+d} from L={raster}) must "
            f"draw; got error={within.error!r}, limit={within.limit!r}")


def test_tc_live_author_03_external_reference_is_inert(network_guard):
    """`TC-LIVE-AUTHOR-03` (P0): a benign external reference is reported where it stands,
    never followed; no picture bytes and no active markup come back; the sink records zero
    attempts."""
    preview = inspect_source(build_docx_with_external_image(), "docx", SourceLimits())
    assert preview.disposition == "readable", (
        f"{CASE}: the document's own text is readable even though its picture is external; "
        f"got {preview.disposition!r}")
    codes = {(warning.code, warning.block) for warning in preview.warnings}
    assert ("external_content_not_loaded", 7) in codes, (
        f"{CASE}: the external picture must be named where it stands; the warnings were "
        f"{codes!r}")
    picture = preview.blocks[7]
    assert picture.kind == "image_ref" and picture.text == "a square", (
        f"{CASE}: the external picture is a typed reference with its description, not "
        f"content; got kind={picture.kind!r}, text={picture.text!r}")
    for block in preview.blocks:
        assert not any(marker in block.text for marker in
                       ("<script", "<img", "<a ", "&lt;", "&amp;")), (
            f"{CASE}: a block carries active markup rather than plain typed text: "
            f"{block.text!r}")
    network_guard.assert_no_network()


def test_tc_live_author_03_time_limit_whole_page_and_scratch_cleanup(monkeypatch, tmp_path):
    """`TC-LIVE-AUTHOR-03` (P0): the renderer's time bound is named; a drawn page is whole; and
    the worker's scratch folder is gone on both the success and failure exits."""
    data = build_two_page_pdf()
    digest = hashlib.sha256(data).hexdigest()
    timed_out = render_source_page(data, digest, 1, SourceLimits(max_seconds=0.05))
    assert (timed_out.error, timed_out.limit) == ("limit_exceeded", "time"), (
        f"{CASE}: a page past the configured deadline is a named time limit; got "
        f"error={timed_out.error!r}, limit={timed_out.limit!r}, cause={timed_out.cause!r}")
    assert timed_out.image is None and timed_out.reason and timed_out.next_step, (
        f"{CASE}: a timed-out page is a named failure with a next step, never a partial "
        f"picture")

    before = rendition_scratch_dirs()
    monkeypatch.setenv(DOCX_RENDERER_ENV, json.dumps(docx_renderer_double(tmp_path)))
    docx = build_docx()
    success = render_source_page(docx, hashlib.sha256(docx).hexdigest(), 1, SourceLimits())
    assert success.error is None and success.image is not None, (
        f"{CASE}: a configured renderer's page is whole; got error={success.error!r}, "
        f"cause={success.cause!r}")
    assert rendition_scratch_dirs() <= before, (
        f"{CASE}: the successful rendition left its scratch folder behind: "
        f"{rendition_scratch_dirs() - before!r}")

    monkeypatch.setenv(DOCX_RENDERER_ENV, json.dumps(build_failing_docx_renderer(tmp_path)))
    failed = render_source_page(docx, hashlib.sha256(docx).hexdigest(), 1, SourceLimits())
    assert failed.error is not None and failed.image is None, (
        f"{CASE}: a failing renderer is a named failure, never a partial picture; got "
        f"error={failed.error!r}, image={failed.image is not None}")
    assert rendition_scratch_dirs() <= before, (
        f"{CASE}: the failed rendition left its scratch folder behind: "
        f"{rendition_scratch_dirs() - before!r}")
