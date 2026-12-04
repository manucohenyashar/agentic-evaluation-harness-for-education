"""`TC-LIVE-REQ-08` — `M-CONSOLE -> M-AUTHOR`: the real preview API over real normalization
and rasterization keeps the source's structure, disposition, digest and page, and refuses
what it cannot read without inferring or reaching out.

Test plan §4.8.1.5 (real `Requires` pairs), issue #983 (TS-185). Traces to
`FR-AUTHOR-35`/`FR-AUTHOR-37`/`FR-AUTHOR-39`/`NFR-AUTHOR-08`; relied-on clauses
`CT-AUTHOR-29`, `CT-AUTHOR-30`, `CT-AUTHOR-31`, `CT-AUTHOR-32`; rung 2–3, P0.

The consumer is a real `serve_console()` on a loopback port; the provider is the shipped
`aeh.author` preview and page renderer. The documents are the corpus's own AF-14 (a DOCX
with a real table) and AF-15 (a DOCX with an inline picture and an OMML equation), AF-01 (a
text PDF), a synthetic TXT carrying Unicode/tabs/indentation/CRLF, a real image-only PDF
built with Pillow (no text layer, so `needs_reading`), and malformed bytes.

What breaks this case: flattening the typed blocks, inventing a physical page for a DOCX/TXT,
calling a text-less page `refused` instead of `needs_reading`, returning a page for a
different digest or page, or making a model call / outbound request / new stored byte while
previewing. The page read's digest echo is the binding the consumer relies on.

Isolation: rung 2–3. Real store and loopback server, real DOCX/TXT/PDF parsers and PDF
rasterizer. No model call: the preview's call seam raises if reached, the socket guard is
reinstalled after the served window and a `loopback_census` records every connect target.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

from tests.support.console_redesign_world import _request, served_console
from tests.support.guards import loopback_census
from tests.support.spa import changed_tables, store_digest

pytestmark = pytest.mark.integration

AF = Path(__file__).resolve().parents[3] / "fixtures" / "F-AUTHOR"
DOCX_TABLE = AF / "AF-14" / "hist7-rome-01-test-and-grading.docx"
DOCX_FIGURE = AF / "AF-15" / "sci7-forces-01-figure-test.docx"
PDF_TEXT = AF / "AF-01" / "hist7-rome-01-test-and-grading.pdf"

TXT = "Résumé\r\nA\tB\r\n  second\r\n\r\nlast"
IMAGE_SENTINEL = "PDF-ONE"


def _image_only_pdf() -> bytes:
    """A real one-page PDF whose only content is an image: no text layer at all."""
    image = Image.new("RGB", (400, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 80, 60), fill="black")  # the upper-left landmark
    draw.text((100, 100), IMAGE_SENTINEL, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PDF")
    return buffer.getvalue()


def _entry(name: str, data: bytes, selection_id: str) -> dict[str, str]:
    return {"name": name, "content_base64": base64.b64encode(data).decode("ascii"),
            "selection_id": selection_id}


def _preview(port: int, documents: list[dict[str, str]]) -> dict[str, Any]:
    status, _headers, raw = _request(
        port, "POST", "/api/v1/authoring/preview", {"documents": documents})
    assert status == 200, f"POST /api/v1/authoring/preview answered {status}: {raw[:400]!r}"
    return json.loads(raw)


def _page(port: int, *, selection_id: str, data: bytes, digest: str, page: int,
          ) -> tuple[int, dict[str, Any]]:
    status, _headers, raw = _request(
        port, "POST", "/api/v1/authoring/preview/page",
        {"selection_id": selection_id, "content_base64": base64.b64encode(data).decode("ascii"),
         "digest": digest, "page": page})
    return status, json.loads(raw)


def _block_kinds(answer: dict[str, Any]) -> list[str]:
    return [block["kind"] for block in answer["source_preview"]["blocks"]]


def _loopback(guard: Any, call: Any, *args: Any, **kwargs: Any) -> Any:
    """Run one loopback request with the socket guard censusing every connect target."""
    with loopback_census(guard) as census:
        result = call(*args, **kwargs)
    assert census, "the request made no connection at all"
    assert all(str(attempt.address).find("127.0.0.1") >= 0
               or str(attempt.address).find("::1") >= 0 for attempt in census), census
    assert guard.attempts == [], [attempt.address for attempt in guard.attempts]
    return result


def test_tc_live_req_08_the_console_author_pair_keeps_structure_and_binds_pages(
    served_console, network_guard, monkeypatch,
) -> None:
    """`TC-LIVE-REQ-08` (CT-AUTHOR-29/30/31/32, rung 2–3): typed structure, truthful
    disposition, digest-bound pages, a refusal with a next step, and no inference/egress."""
    _server, port, _store, data_dir = served_console
    scan = _image_only_pdf()
    malformed = b"%PDF-1.4 this is not a PDF"
    before = store_digest(data_dir)
    before_files = {path.relative_to(data_dir).as_posix()
                    for path in data_dir.rglob("*") if path.is_file()}

    documents = [
        _entry("table.docx", DOCX_TABLE.read_bytes(), "sel-docx-table"),
        _entry("figure.docx", DOCX_FIGURE.read_bytes(), "sel-docx-figure"),
        _entry("notes.txt", TXT.encode("utf-8"), "sel-txt"),
        _entry("text.pdf", PDF_TEXT.read_bytes(), "sel-pdf-text"),
        _entry("scan.pdf", scan, "sel-pdf-scan"),
        _entry("broken.pdf", malformed, "sel-pdf-broken"),
    ]
    network_guard.install()
    answer = _loopback(network_guard, _preview, port, documents)

    by_selection = {entry["selection_id"]: entry for entry in answer["documents"]}
    assert set(by_selection) == {entry["selection_id"] for entry in documents}
    assert answer["projected"]["received"] == 6

    # DOCX with a real table: typed blocks, no fabricated physical page, table cells kept.
    table_doc = by_selection["sel-docx-table"]
    table_preview = table_doc["source_preview"]
    assert table_preview["disposition"] == "readable", table_preview
    assert table_preview["media_type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert table_preview["page_count"] is None and table_preview["pages"] == []
    assert "table" in _block_kinds(table_doc), _block_kinds(table_doc)
    table = next(block for block in table_preview["blocks"] if block["kind"] == "table")
    assert table["page"] is None, "a DOCX table was given a physical page it does not have"
    assert len(table["rows"]) >= 2, table["rows"]
    for row_index, row in enumerate(table["rows"]):
        assert row, (row_index, table["rows"])
        for cell in row:
            assert cell["row"] == row_index, cell
            assert isinstance(cell["column"], int) and cell["column"] >= 0, cell
            assert isinstance(cell["text"], str), cell

    # DOCX with a picture and an equation: the picture's location and the unsupported
    # construct are typed data, never active markup.
    figure_preview = by_selection["sel-docx-figure"]["source_preview"]
    kinds = _block_kinds(by_selection["sel-docx-figure"])
    assert "image_ref" in kinds, kinds
    assert "unsupported" in kinds, kinds
    unsupported = next(block for block in figure_preview["blocks"]
                       if block["kind"] == "unsupported")
    assert unsupported["construct"] == "equation", unsupported
    for document in answer["documents"]:
        rendered = json.dumps(document)
        assert "<script" not in rendered.lower() and "onerror=" not in rendered.lower(), (
            "the preview returned active markup instead of typed data")

    # TXT: decoded characters, tabs, indentation and the exact line breaks survive; the
    # inferred list structure is marked inferred, and no page is invented.
    txt_preview = by_selection["sel-txt"]["source_preview"]
    assert txt_preview["disposition"] == "readable" and txt_preview["media_type"] == "text/plain"
    assert txt_preview["page_count"] is None
    texts = [block["text"] for block in txt_preview["blocks"]]
    assert "Résumé" in texts and "A\tB" in texts and "  second" in texts, texts
    joined = "".join(block["text"] + block.get("break_after", "")
                     for block in txt_preview["blocks"])
    assert joined == TXT, (joined, TXT)
    inferred = [block for block in txt_preview["blocks"] if block["text"] in ("A\tB", "  second")]
    assert inferred and all(block["inferred"] for block in inferred), inferred

    # PDF with a text layer: page count and per-page availability are the source's own.
    pdf_preview = by_selection["sel-pdf-text"]["source_preview"]
    assert pdf_preview["disposition"] == "readable"
    assert pdf_preview["page_count"] == 1
    assert pdf_preview["pages"] == [{"page": 1, "has_text": True}], pdf_preview["pages"]
    assert all(block["page"] == 1 for block in pdf_preview["blocks"]), pdf_preview["blocks"]

    # A real image-only page is `needs_reading`, not `refused`, and stays eligible to draft.
    scan_doc = by_selection["sel-pdf-scan"]
    scan_preview = scan_doc["source_preview"]
    assert scan_preview["disposition"] == "needs_reading", scan_preview
    assert scan_preview["page_count"] == 1
    assert scan_preview["pages"] == [{"page": 1, "has_text": False}], scan_preview["pages"]
    assert scan_preview["blocks"] == []
    assert scan_doc["eligible_for_drafting"] is True, scan_doc

    # A structurally bad source is refused with a reason and a next step, never a draft.
    broken_doc = by_selection["sel-pdf-broken"]
    broken_preview = broken_doc["source_preview"]
    assert broken_preview["disposition"] == "refused", broken_preview
    assert broken_preview["reason"] and broken_preview["next_step"], broken_preview
    assert broken_preview["blocks"] == [] and broken_preview["pages"] == []
    assert broken_doc["eligible_for_drafting"] is False

    # The page read is bound to the selection, the bytes' digest and the one-based page.
    scan_digest = scan_preview["digest"]
    assert scan_digest == hashlib.sha256(scan).hexdigest()
    status, shown = _loopback(network_guard, _page, port, selection_id="sel-pdf-scan",
                              data=scan, digest=scan_digest, page=1)
    assert status == 200, (status, shown)
    raster = shown["raster_page"]
    assert shown["selection_id"] == "sel-pdf-scan"
    assert raster["digest"] == scan_digest and raster["page"] == 1
    assert raster["error"] is None and raster["image_base64"], raster
    picture = base64.b64decode(raster["image_base64"])
    assert picture.startswith(b"\x89PNG"), "the page read did not return a PNG picture"
    # The upper-left landmark the fixture drew is in the returned page, not another page.
    rendered_page = Image.open(io.BytesIO(picture)).convert("L")
    width, height = rendered_page.size
    landmark = rendered_page.crop((int(width * 0.02), int(height * 0.02),
                                   int(width * 0.22), int(height * 0.22)))
    centre = rendered_page.crop((int(width * 0.4), int(height * 0.4),
                                 int(width * 0.6), int(height * 0.6)))
    assert sum(landmark.tobytes()) / len(landmark.tobytes()) < \
        sum(centre.tobytes()) / len(centre.tobytes()), (
            "the requested page's upper-left landmark is not in the returned picture")

    # A mismatched digest and an out-of-range page are explicit refusals, never another page.
    status, wrong_digest = _loopback(
        network_guard, _page, port, selection_id="sel-pdf-scan", data=scan,
        digest="0" * 64, page=1)
    assert status == 200
    assert wrong_digest["raster_page"]["error"] and not wrong_digest["raster_page"]["image_base64"], (
        wrong_digest)
    status, out_of_range = _loopback(
        network_guard, _page, port, selection_id="sel-pdf-scan", data=scan,
        digest=scan_digest, page=2)
    assert status == 200
    assert out_of_range["raster_page"]["error"], out_of_range

    # The preview and page reads write no durable study material.
    after = store_digest(data_dir)
    assert changed_tables(before, after) == [], changed_tables(before, after)
    after_files = {path.relative_to(data_dir).as_posix()
                   for path in data_dir.rglob("*") if path.is_file()}
    assert after_files == before_files, sorted(after_files - before_files)

