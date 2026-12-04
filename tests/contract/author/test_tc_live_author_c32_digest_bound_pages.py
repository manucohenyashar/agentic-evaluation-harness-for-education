"""TC-LIVE-AUTHOR-C-32 — `CT-AUTHOR-32`: layout output is bound to the requested source
digest and page, or explicitly unavailable; the original bytes are never replaced
(TS-171, #969; test plan §4.8.1.4, fixture recipe D).

| Case | Clause | Kind | Consumer | Rung / priority |
|---|---|---|---|---|
| TC-LIVE-AUTHOR-C-32 | CT-AUTHOR-32 | behaviour | `M-CONSOLE` | 2 / P1 |

Rung 2: the real `pypdfium2` renderer in the real bounded worker process. The D PDF has a
distinct landmark on each page — an upper-left mark on the text page, a lower-right mark on
the image-only page — so "page 2" is checkable from the returned raster, not just from its
label. The plan's red condition is a cached first page returned for another source or page.

What each assertion breaks if wrong:

* A rendition whose `digest` is not the SHA-256 of the bytes given, or whose `page` is not
  the one asked for: both are exact fields on `RasterPage`, and the two pages' pixels and
  sizes differ.
* A cached page: page 1 carries no dark pixels in its lower-right quadrant, page 2 does;
  equal PNG bytes for the two pages would also fail.
* A substituted page for a stale digest: a mismatch is `layout_unavailable` with cause
  `digest_mismatch`, never another page's picture.
* Partial success past a bound: an over-limit request is `limit_exceeded` with the bound
  named and no image.
* Mutating the source: the original file's SHA-256 is unchanged after preview and rendition.
"""

from __future__ import annotations

import hashlib
import io

import pytest
from PIL import Image

from aeh.author import SourceLimits, inspect_source, render_source_page
from aeh.author.settings import RENDITION_MAX_RASTER_PIXELS_ENV
from tests.support.author_preview_documents import build_documents

pytestmark = [pytest.mark.contract]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dark_pixels(png: bytes) -> tuple[list[tuple[int, int]], int, int]:
    """Every sampled pixel darker than near-black, with the picture's size."""
    image = Image.open(io.BytesIO(png)).convert("L")
    width, height = image.size
    pixels = image.load()
    points = [(x, y) for y in range(0, height, 2) for x in range(0, width, 2)
              if pixels[x, y] < 64]
    return points, width, height


def _by_quadrant(points: list[tuple[int, int]], width: int, height: int) -> dict[str, int]:
    counts = {"upper_left": 0, "upper_right": 0, "lower_left": 0, "lower_right": 0}
    for x, y in points:
        vertical = "upper" if y < height / 2 else "lower"
        horizontal = "left" if x < width / 2 else "right"
        counts[f"{vertical}_{horizontal}"] += 1
    return counts


def test_tc_live_author_c32_each_page_is_bound_to_its_digest_and_shows_its_own_landmark():
    documents = build_documents()
    digest = _sha256(documents.pdf)
    page_one = render_source_page(documents.pdf, digest, 1)
    page_two = render_source_page(documents.pdf, digest, 2)

    for rendered, page in ((page_one, 1), (page_two, 2)):
        assert rendered.error is None, rendered.reason
        assert rendered.digest == digest, "the answer names the digest it was bound to"
        assert rendered.page == page, "the answer names the one-based page asked for"
        assert rendered.page_count == 2
        assert rendered.media_type == "image/png"
        assert rendered.image and rendered.image.startswith(b"\x89PNG\r\n\x1a\n")
        assert rendered.representation == "source_page"
        assert rendered.width and rendered.height

    assert page_one.image != page_two.image, (
        "a cached first page returned for page 2 would be byte-identical")

    points, width, height = _dark_pixels(page_one.image)
    quadrants = _by_quadrant(points, width, height)
    assert quadrants["upper_left"] > 0, "page 1's upper-left landmark must be drawn"
    assert quadrants["lower_right"] == 0, "page 1 holds nothing in the lower right"

    points, width, height = _dark_pixels(page_two.image)
    quadrants = _by_quadrant(points, width, height)
    assert quadrants["lower_right"] > 0, (
        "page 2's lower-right landmark must be drawn — page 1's picture has none")


def test_tc_live_author_c32_a_mismatched_digest_or_absent_page_is_explicitly_unavailable():
    documents = build_documents()
    digest = _sha256(documents.pdf)
    other_digest = _sha256(documents.docx)

    stale = render_source_page(documents.pdf, other_digest, 1)
    assert stale.error == "layout_unavailable"
    assert stale.cause == "digest_mismatch"
    assert stale.image is None, (
        "a stale digest must never fall back to another source's or another page's picture")

    for absent in (0, 3):
        result = render_source_page(documents.pdf, digest, absent)
        assert result.error == "invalid_page", f"page {absent} does not exist"
        assert result.page == absent
        assert result.image is None


def test_tc_live_author_c32_an_over_limit_page_fails_closed(monkeypatch):
    # The knob's value wins over the explicit limit, and a slower box may have raised it;
    # remove it so the case exercises the bound it states.
    monkeypatch.delenv(RENDITION_MAX_RASTER_PIXELS_ENV, raising=False)
    documents = build_documents()
    rendered = render_source_page(
        documents.pdf, _sha256(documents.pdf), 1, SourceLimits(max_raster_pixels=64))

    assert rendered.error == "limit_exceeded"
    assert rendered.limit == "raster_pixels"
    assert rendered.image is None, "a page past its bound is never returned partially"
    assert rendered.reason and rendered.next_step


def test_tc_live_author_c32_rendition_never_changes_the_original_bytes(tmp_path):
    """Custody canary. The interface is bytes-in/bytes-out, so the original cannot be
    replaced *through* it — the property is structural. What this observes is that the
    call leaves the teacher's file and its directory exactly as they were: no rewrite, no
    staged copy left beside the source."""
    documents = build_documents()
    path = documents.written(tmp_path)["pdf"]
    before = path.read_bytes()
    before_digest = _sha256(before)
    before_files = sorted(item.name for item in tmp_path.iterdir())

    preview = inspect_source(before, "pdf")
    assert preview.digest == before_digest
    for page in (1, 2):
        rendered = render_source_page(before, preview.digest, page)
        assert rendered.error is None, rendered.reason

    assert _sha256(path.read_bytes()) == before_digest, (
        "reading a source and drawing its pages must never replace the original bytes")
    assert path.read_bytes() == before
    assert sorted(item.name for item in tmp_path.iterdir()) == before_files, (
        "no scratch file may be left beside the original")
