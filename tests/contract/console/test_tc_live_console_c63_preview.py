"""`TC-LIVE-CONSOLE-C-63` (issue #975, TS-177) — selection-bound structured previews.

Test plan §4.8.1.4 (`CT-CONSOLE-63`, `FR-CONSOLE-101`), consumed by `M-UI`; rung 3. The
preview and page reads run over a real loopback `serve_console()` and the real M-AUTHOR
normalizer/rasterizer. No model is called.

| Case | Clause | What is asserted |
|---|---|---|
| `TC-LIVE-CONSOLE-C-63` | `CT-CONSOLE-63` | Two files with the **same name** but different bytes and different `selection_id`s come back correlated to their own selection, with different typed digests, dispositions and blocks — no name/order substitution. A structurally valid page with no text layer is `needs_reading` and remains eligible for drafting (a valid scan is not refused); a damaged PDF is `refused` and not eligible. The separate page read echoes the selection, verifies the digest, draws only the requested page, and refuses a wrong digest or an out-of-range page with a named reason. |

**Written ahead?** The issue says `yes`, but the implementation landed in #1000 (PR #1020,
`aeh/console/source_preview.py`). The case is green and unmarked; the stale flag is reported
in the PR.

**Fixture note.** The plan's fixture D asks for a single image-only page. A structurally valid
PDF with a page that carries no text layer is the property `M-AUTHOR` reports as
`needs_reading`; the bytes are generated with the runtime `pypdf` dependency (no image content
is needed to exercise the disposition/eligibility oracle), and the page read renders that same
page through the real rasterizer.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json

import pytest
from pypdf import PdfWriter

from tests.support.console_redesign_world import _request, served_console

pytestmark = pytest.mark.contract


def _blank_pdf() -> bytes:
    """A structurally valid one-page PDF with no text layer."""
    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(buffer)
    return buffer.getvalue()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _document(name: str, selection_id: str, data: bytes) -> dict[str, str]:
    return {
        "name": name,
        "selection_id": selection_id,
        "content_base64": base64.b64encode(data).decode("ascii"),
    }


def _post(port: int, path: str, body: dict) -> tuple[int, dict]:
    status, _headers, raw = _request(port, "POST", path, body)
    return status, json.loads(raw)


@pytest.fixture
def preview_world(served_console):
    _server, port, _store, _data_dir = served_console
    text_a = b"Alpha text\nline two\n"
    text_b = b"Beta text\n"
    scan = _blank_pdf()
    broken = b"%PDF-1.4 not really a pdf"
    documents = [
        _document("same.txt", "sel-a", text_a),
        _document("same.txt", "sel-b", text_b),
        _document("scan.pdf", "scan", scan),
        _document("broken.pdf", "broken", broken),
    ]
    return port, documents, {"a": text_a, "b": text_b, "scan": scan, "broken": broken}


def test_tc_live_console_c63_preview_correlates_by_selection_and_binds_pages(preview_world):
    """`TC-LIVE-CONSOLE-C-63` / `CT-CONSOLE-63`: same names do not substitute sources, the
    dispositions are typed, and the page read is bound to the selection's digest."""
    port, documents, raw = preview_world

    status, answer = _post(port, "/api/v1/authoring/preview", {"documents": documents})
    assert status == 200, answer
    answers = answer["documents"]
    assert [item["selection_id"] for item in answers] == ["sel-a", "sel-b", "scan", "broken"], (
        "the preview answers are not correlated to the selections in request order")

    a, b, scan, broken = answers
    assert a["name"] == b["name"] == "same.txt", "precondition: the two names are equal"
    assert a["source_preview"]["digest"] == _digest(raw["a"])
    assert b["source_preview"]["digest"] == _digest(raw["b"])
    assert a["source_preview"]["digest"] != b["source_preview"]["digest"], (
        "two different files under one name came back with one digest — the name/order "
        "substituted the source")
    a_text = " ".join(block.get("text", "") for block in a["blocks"])
    b_text = " ".join(block.get("text", "") for block in b["blocks"])
    assert "Alpha" in a_text and "Beta" not in a_text, a_text
    assert "Beta" in b_text and "Alpha" not in b_text, b_text

    assert [item["source_preview"]["disposition"] for item in answers] == [
        "readable", "readable", "needs_reading", "refused"]
    assert [item["eligible_for_drafting"] for item in answers] == [
        True, True, True, False], (
        "a structurally valid page with no text layer was refused for drafting, or a damaged "
        "file was offered for it")
    assert answer["projected"]["dispositions"] == {
        "readable": 2, "needs_reading": 1, "refused": 1}, answer["projected"]

    # The page read is a separate, selection-bound read: the digest is the bytes sent, and only
    # the requested page is drawn.
    scan_digest = _digest(raw["scan"])
    page_body = {
        "selection_id": "scan",
        "content_base64": base64.b64encode(raw["scan"]).decode("ascii"),
        "digest": scan_digest,
        "page": 1,
    }
    status, page = _post(port, "/api/v1/authoring/preview/page", page_body)
    assert status == 200, page
    assert page["selection_id"] == "scan", page
    assert page["raster_page"]["digest"] == scan_digest, page["raster_page"]
    assert page["raster_page"]["error"] is None, page["raster_page"]
    assert page["raster_page"]["image_base64"], "the requested page was not drawn"

    wrong = dict(page_body, digest="0" * 64)
    status, refused = _post(port, "/api/v1/authoring/preview/page", wrong)
    assert status == 200, refused
    assert refused["selection_id"] == "scan", (
        "the refusal lost the selection it answered")
    assert refused["raster_page"]["error"] == "layout_unavailable", refused["raster_page"]
    assert refused["raster_page"]["image_base64"] is None, (
        "a page was returned for bytes that are not the preview's source")

    out_of_range = dict(page_body, page=2)
    status, missing = _post(port, "/api/v1/authoring/preview/page", out_of_range)
    assert status == 200, missing
    assert missing["raster_page"]["error"] == "invalid_page", missing["raster_page"]
    assert missing["raster_page"]["image_base64"] is None
