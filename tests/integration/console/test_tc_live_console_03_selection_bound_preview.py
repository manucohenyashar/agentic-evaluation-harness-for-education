"""`TC-LIVE-CONSOLE-03` — selection-bound structured previews and source pages.

Test plan §4.8.1.3 (`TC-LIVE-CONSOLE-03`, `FR-CONSOLE-101`, `NFR-CONSOLE-12`, rung 3, P1).
Issue #977 (TS-179).

**What is asserted.** A POST carrying mixed files with duplicate names and distinct
`selection_id`s answers one named status per selection, correlated by that id: the valid scan
is included (`needs_reading`, still eligible for drafting), the refused file is excluded, and
two same-named files never substitute for one another. The semantic preview transfers no
raster pages and writes nothing. The separate page read echoes the selection, is bound to the
bytes' digest, never returns a stale or mismatched page, and answers a named failure for an
out-of-range page or an unconfigured Word renderer.

**Isolation (rung 3).** A real console on a loopback port over the real `M-AUTHOR` preview
and the real page reader. The socket guard is uninstalled only for the served window.

**Not written ahead.** The selection-bound preview and page read are on `main`
(#1020), so the case is expected green and carries no `writtenahead` marker.
"""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

import pytest

import aeh.agg  # noqa: F401 — the full migration chain before the first store open (CLAUDE.md)
import aeh.det  # noqa: F401
import aeh.extract  # noqa: F401
import aeh.grade  # noqa: F401
import aeh.ingest  # noqa: F401
import aeh.integ  # noqa: F401
import aeh.judge  # noqa: F401
import aeh.orch  # noqa: F401
import aeh.pkg  # noqa: F401
import aeh.review  # noqa: F401
import aeh.synth  # noqa: F401
from aeh.console import serve_console
from aeh.store import open_store
from tests.support.console_redesign_world import _close_console_store, _request
from tests.support.live_amendment_fixtures import (
    build_docx,
    build_image_only_pdf,
    build_two_page_pdf,
    build_txt,
    docx_renderer_double,
)

pytestmark = pytest.mark.integration

CASE = "TC-LIVE-CONSOLE-03"
DOCX_RENDERER_ENV = "HARNESS_AUTHOR_DOCX_RENDERER"


def _encoded(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _post(port: int, path: str, body: Any) -> tuple[int, Any, bytes]:
    status, _headers, raw = _request(port, "POST", path, body)
    return status, json.loads(raw), raw


@pytest.fixture
def served(tmp_path, network_guard, monkeypatch) -> Any:
    """A real console over a fresh data folder on a loopback port."""
    data_dir = tmp_path / "data"
    for tier in ("packages", "cohorts"):
        (data_dir / tier).mkdir(parents=True)
    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT", DOCX_RENDERER_ENV):
        monkeypatch.delenv(name, raising=False)
    store = open_store(data_dir)
    network_guard.uninstall()
    try:
        server = serve_console(store=store)
        try:
            yield data_dir, server.socket.getsockname()[1]
        finally:
            server.terminate()
    finally:
        network_guard.install()
        _close_console_store(store)


def _files() -> tuple[list[dict[str, Any]], dict[str, bytes]]:
    """The mixed request: duplicate names, distinct selections, one scan, one refusal."""
    pdf = build_two_page_pdf()
    scan = build_image_only_pdf()
    text = build_txt()
    docx = build_docx()
    bad = b"this is not a pdf at all"
    entries = [
        {"name": "paper.pdf", "content_base64": _encoded(pdf), "selection_id": "sel-pdf"},
        {"name": "paper.pdf", "content_base64": _encoded(scan), "selection_id": "sel-scan"},
        {"name": "notes.txt", "content_base64": _encoded(text), "selection_id": "sel-txt"},
        {"name": "same.docx", "content_base64": _encoded(docx), "selection_id": "sel-docx"},
        {"name": "paper.pdf", "content_base64": _encoded(bad), "selection_id": "sel-bad"},
    ]
    return entries, {"sel-pdf": pdf, "sel-scan": scan, "sel-txt": text,
                     "sel-docx": docx, "sel-bad": bad}


def test_tc_live_console_03_preview_is_per_selection(served):
    """`TC-LIVE-CONSOLE-03` (P1): one named status per selection, duplicate names never
    substitute, the valid scan is eligible and the refusal is excluded, and the semantic read
    transfers no raster and writes nothing."""
    data_dir, port = served
    entries, bytes_by_selection = _files()
    before = sorted(str(path.relative_to(data_dir)) for path in data_dir.rglob("*"))

    status, answer, raw = _post(port, "/api/v1/authoring/preview", {"documents": entries})
    assert status == 200, raw[:500]
    documents = answer["documents"]
    assert [document["selection_id"] for document in documents] == [
        "sel-pdf", "sel-scan", "sel-txt", "sel-docx", "sel-bad"], (
        f"{CASE}: the answers are not in request order and do not echo each selection: "
        f"{[document['selection_id'] for document in documents]!r}")

    by_selection = {document["selection_id"]: document for document in documents}
    expected_dispositions = {"sel-pdf": "readable", "sel-scan": "needs_reading",
                             "sel-txt": "readable", "sel-docx": "readable",
                             "sel-bad": "refused"}
    for selection, disposition in expected_dispositions.items():
        document = by_selection[selection]
        preview = document["source_preview"]
        assert preview["digest"] == hashlib.sha256(bytes_by_selection[selection]).hexdigest(), (
            f"{CASE}: {selection}'s answer is not bound to its own bytes; its digest is "
            f"{preview['digest']!r}")
        assert preview["disposition"] == disposition, (
            f"{CASE}: {selection} is {preview['disposition']!r}, not {disposition!r}")
    assert by_selection["sel-scan"]["eligible_for_drafting"] is True, (
        f"{CASE}: a valid `needs_reading` scan remains eligible for drafting (FR-CONSOLE-101)")
    assert by_selection["sel-scan"]["source_preview"]["reason_code"] == "no_text_layer"
    assert by_selection["sel-bad"]["eligible_for_drafting"] is False, (
        f"{CASE}: a refused file must not be eligible for drafting")
    refusal = by_selection["sel-bad"]["refusal"]
    assert refusal["detail"] and refusal["next_action"], (
        f"{CASE}: a refused selection carries a named status and a next action: {refusal!r}")
    assert answer["projected"]["eligible_for_drafting"] == 4, (
        f"{CASE}: the request's eligibility count is "
        f"{answer['projected']['eligible_for_drafting']!r}; four files are usable and one is "
        f"refused")

    assert by_selection["sel-pdf"]["name"] == by_selection["sel-scan"]["name"] == "paper.pdf"
    assert (by_selection["sel-pdf"]["source_preview"]["digest"]
            != by_selection["sel-scan"]["source_preview"]["digest"]), (
        f"{CASE}: two same-named files were given the same digest — one substituted for the "
        f"other")

    text = raw.decode("utf-8")
    assert "image_base64" not in text and "raster_page" not in text, (
        f"{CASE}: the semantic preview carried a raster page; page pictures are fetched one "
        f"at a time from the page read (NFR-CONSOLE-12)")
    assert len(raw) < 100_000, (
        f"{CASE}: the semantic preview transferred {len(raw)} bytes — it is not a raster read")
    after = sorted(str(path.relative_to(data_dir)) for path in data_dir.rglob("*"))
    assert after == before, (
        f"{CASE}: the preview wrote into the data folder: {sorted(set(after) - set(before))!r}")


def test_tc_live_console_03_page_read_is_bound_to_selection_and_digest(served):
    """`TC-LIVE-CONSOLE-03` (P1): the page read echoes the selection and is bound to the
    bytes' digest; wrong bytes, wrong digest and out-of-range pages never return a picture."""
    _data_dir, port = served
    pdf = build_two_page_pdf()
    digest = hashlib.sha256(pdf).hexdigest()

    def page(body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        status, answer, _raw = _post(port, "/api/v1/authoring/preview/page", body)
        return status, answer

    status, answer = page({"selection_id": "sel-pdf", "content_base64": _encoded(pdf),
                           "digest": digest, "page": 2})
    assert status == 200, answer
    assert answer["selection_id"] == "sel-pdf", (
        f"{CASE}: the page read did not echo the selection: {answer!r}")
    raster = answer["raster_page"]
    assert raster["error"] is None and raster["image_base64"], (
        f"{CASE}: a matching digest/page returned no picture: {raster!r}")
    assert (raster["digest"], raster["page"], raster["page_count"]) == (digest, 2, 2), (
        f"{CASE}: the picture is not bound to the requested selection's digest and page: "
        f"{raster!r}")
    assert base64.b64decode(raster["image_base64"]).startswith(b"\x89PNG"), (
        f"{CASE}: the page picture is not a PNG")

    # The page read is a no-store read: a teacher document's picture must not sit in a cache.
    status, headers, _raw = _request(
        port, "POST", "/api/v1/authoring/preview/page",
        {"selection_id": "sel-pdf", "content_base64": _encoded(pdf), "digest": digest,
         "page": 2})
    assert status == 200, headers
    assert headers.get("Cache-Control") == "no-store", (
        f"{CASE}: the page read is cacheable; a source page must be no-store: {headers!r}")

    # The same selection id asked again with different bytes answers *those* bytes: a delayed
    # reply for the earlier source can never be accepted for the new one, because the digest
    # travels with the request and the reply echoes the bytes it was drawn from.
    other = build_image_only_pdf()
    other_digest = hashlib.sha256(other).hexdigest()
    status, other_answer = page({"selection_id": "sel-pdf", "content_base64": _encoded(other),
                                 "digest": other_digest, "page": 1})
    assert status == 200 and other_answer["raster_page"]["digest"] == other_digest, (
        f"{CASE}: the same selection with different bytes answered another source's page: "
        f"{other_answer!r}")
    assert other_answer["raster_page"]["image_base64"], (
        f"{CASE}: the second source's page was not drawn")

    for label, body in {
        "wrong digest": {"selection_id": "sel-pdf", "content_base64": _encoded(pdf),
                         "digest": "0" * 64, "page": 2},
        "old digest, new bytes": {"selection_id": "sel-pdf",
                                  "content_base64": _encoded(build_image_only_pdf()),
                                  "digest": digest, "page": 2},
        "page zero": {"selection_id": "sel-pdf", "content_base64": _encoded(pdf),
                      "digest": digest, "page": 0},
        "page past the end": {"selection_id": "sel-pdf", "content_base64": _encoded(pdf),
                              "digest": digest, "page": 3},
    }.items():
        status, answer = page(body)
        assert status == 200, (label, answer)
        failed = answer["raster_page"]
        assert failed["image_base64"] is None, (
            f"{CASE}: {label} returned a picture — never return a stale or mismatched page")
        assert failed["error"] and failed["reason"] and failed["next_step"], (
            f"{CASE}: {label} is not a named failure with a next step: {failed!r}")
    assert page({"selection_id": "sel-pdf", "content_base64": _encoded(pdf),
                 "digest": digest, "page": 0})[1]["raster_page"]["error"] == "invalid_page"
    assert page({"selection_id": "sel-pdf", "content_base64": _encoded(pdf),
                 "digest": digest, "page": 3})[1]["raster_page"]["error"] == "invalid_page"
    assert page({"selection_id": "sel-pdf", "content_base64": _encoded(pdf),
                 "digest": "0" * 64, "page": 2})[1]["raster_page"]["cause"] == "digest_mismatch"


def test_tc_live_console_03_unsupported_renderer_is_a_named_failure(served, monkeypatch,
                                                                     tmp_path):
    """`TC-LIVE-CONSOLE-03` (P1): a Word page with no configured renderer is a named failure,
    and a configured renderer returns a labeled converted page."""
    _data_dir, port = served
    docx = build_docx()
    digest = hashlib.sha256(docx).hexdigest()

    def page() -> dict[str, Any]:
        _status, answer, _raw = _post(port, "/api/v1/authoring/preview/page", {
            "selection_id": "sel-docx", "content_base64": _encoded(docx),
            "digest": digest, "page": 1})
        return answer["raster_page"]

    unavailable = page()
    assert (unavailable["error"], unavailable["cause"]) == (
        "layout_unavailable", "renderer_not_configured"), (
        f"{CASE}: an unconfigured Word renderer is a named failure: {unavailable!r}")
    assert unavailable["image_base64"] is None and unavailable["next_step"]

    monkeypatch.setenv(DOCX_RENDERER_ENV, json.dumps(docx_renderer_double(tmp_path)))
    available = page()
    assert available["error"] is None and available["image_base64"], (
        f"{CASE}: a configured renderer returned no page: {available!r}")
    assert available["representation"] == "converted_page", (
        f"{CASE}: a Word rendition is a converted copy: {available!r}")
    assert available["digest"] == digest and available["page"] == 1
