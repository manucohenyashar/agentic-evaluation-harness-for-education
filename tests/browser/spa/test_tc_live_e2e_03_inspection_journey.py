"""`TC-LIVE-E2E-03` (#985, TS-187) — the inspection/interaction journey: preview D, inspect
an image-only page, and see the source layout the teacher compares the reading against.

Test plan §4.8.1.6: *"Teacher previews D, inspects image-only page, drafts from original, opens
J human/JSON details, works through Papers confirm, clears transient stack and performs next
action. Missing renderer or a stale response gives a named fallback, no silent content loss.
Assert source digests, copy contents, one real queue receipt and durable warning still
visible."* Rung 3, P1.

**What this file asserts, and where.** The loopback half drives the real console server's
authoring preview and page reads over D (the committed F-AUTHOR corpus): the typed dispositions
and digests, the semantic blocks, the image-only page's separate picture read, and the named
fallback for a stale digest — the evidence the case's "source digests" and "named fallback"
oracles name. The browser half then loads the packaged SPA and asserts the teacher can *see*
the separate source layout (`<summary>The file's own pages (its layout)</summary>`) beside the
semantic read-back; that surface is #1006's, and on main the bundle has neither the page read
nor the layout view.

**Written-ahead state.** The issue says "yes"; the console API half is shipped (#1000's
selection-bound preview and page reads), but the packaged SPA does not render the separate
source layout until **#1006** ("Render semantic read-back and source layout separately", PR
#1026). The browser arm runs today and fails on the missing `<summary>`; the
`WRITTEN_AHEAD_BLOCKERS` entry is a bundle probe for that story's own heading, so it fires
only when the rebuilt bundle ships the view. No assertion is weakened: the API half stays
exactly as it runs, and the UI half names the missing surface.

**Deferred, disclosed.** The J human/JSON limb and the Papers-confirm receipt are the console
reads/actions `TC-LIVE-CONSOLE-01` (the journal projection) and `TC-LIVE-CONSOLE-03` (the
selection-bound preview and its `eligible_for_drafting`) drive end-to-end; the "copy contents"
oracle is `TC-LIVE-CONSOLE-01`'s exact round-trip; the "durable warning still visible" oracle is
the Papers read's warning, which those cases and `TC-LIVE-UI-C-14` (the toast host, #1004)
carry. This case's distinct cross-cutting oracle is the inspection journey's source evidence,
which the two halves below assert.
"""

from __future__ import annotations

import base64

import pytest

from aeh.console import serve_console
from aeh.store import open_store
from tests.support.author_vocabulary import af
from tests.support.console_api_vocabulary import post_json
from tests.support.live_release_journeys import base64_document, image_only_pdf
from tests.support import spa

pytestmark = [pytest.mark.integration, pytest.mark.browser, pytest.mark.writtenahead]

AF14 = af("AF-14") / "hist7-rome-01-test-and-grading.docx"
AF17 = af("AF-17") / "hist6-great-fire-01-prose-test.txt"


@pytest.fixture
def served_console(tmp_data_dir, network_guard, monkeypatch):
    """A real console on a loopback port. The `browser` marker stands the socket guard down
    (the browser's own request log is the network oracle), so this fixture does not touch it."""
    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    store = open_store(tmp_data_dir)
    server = serve_console(store=store)
    _host, port = server.socket.getsockname()[:2]
    try:
        yield server, port, store, tmp_data_dir
    finally:
        server.terminate()
        store.close()


def test_tc_live_e2e_03_preview_image_only_page_and_source_layout(served_console) -> None:
    """`TC-LIVE-E2E-03`: D previews with digests and pages, the image-only page reads apart
    with a named stale-digest fallback, and the packaged SPA shows the separate source layout."""
    _server, port, _store, data_dir = served_console
    pdf_path = data_dir / "pdf-one-two.pdf"
    pdf_bytes = image_only_pdf()
    pdf_path.write_bytes(pdf_bytes)
    documents = [
        base64_document(AF14.name, AF14.read_bytes(), "sel-docx"),
        base64_document(AF17.name, AF17.read_bytes(), "sel-txt"),
        base64_document(pdf_path.name, pdf_bytes, "sel-pdf"),
    ]

    # --- the loopback half: the console's own evidence ------------------------------------
    status, answer = post_json(port, "/api/v1/authoring/preview", {"documents": documents})
    assert status == 200, f"TC-LIVE-E2E-03: the preview answered {status}: {answer!r}"
    by_selection = {document["selection_id"]: document for document in answer["documents"]}
    assert set(by_selection) == {"sel-docx", "sel-txt", "sel-pdf"}, sorted(by_selection)
    for selection_id, document in by_selection.items():
        preview = document["source_preview"]
        assert preview["digest"], f"TC-LIVE-E2E-03: {selection_id} reported no digest"
        assert preview["disposition"] == "readable", (selection_id, preview["disposition"])

    pdf = by_selection["sel-pdf"]["source_preview"]
    assert pdf["page_count"] == 2, pdf
    pages = {page["page"]: page for page in pdf["pages"]}
    assert pages[1]["has_text"] is True, pages
    assert pages[2]["has_text"] is False, (
        f"TC-LIVE-E2E-03: the image-only page is reported as {pages[2]!r}")
    text = "".join(block.get("text") or "" for block in pdf.get("blocks") or ())
    assert "PDF-ONE" in text, f"TC-LIVE-E2E-03: the PDF's semantic text is {text!r}"

    # The image-only page is a SEPARATE read, bound to the preview's digest.
    status, page_answer = post_json(port, "/api/v1/authoring/preview/page", {
        "selection_id": "sel-pdf",
        "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        "digest": pdf["digest"],
        "page": 2,
    })
    assert status == 200, f"TC-LIVE-E2E-03: the page read answered {status}: {page_answer!r}"
    raster = page_answer["raster_page"]
    assert raster["digest"] == pdf["digest"], raster
    assert raster["image_base64"], f"TC-LIVE-E2E-03: the image-only page drew nothing: {raster}"
    assert not raster.get("error"), raster

    # A stale digest is a NAMED fallback, never a blank frame or another source's page.
    status, stale = post_json(port, "/api/v1/authoring/preview/page", {
        "selection_id": "sel-pdf",
        "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        "digest": pdf["digest"] + "-stale",
        "page": 2,
    })
    assert status == 200, status
    stale_page = stale["raster_page"]
    assert stale_page.get("error") and stale_page.get("reason") and stale_page.get("next_step"), (
        f"TC-LIVE-E2E-03: a stale digest answered {stale_page!r}, not a named fallback")
    assert not stale_page.get("image_base64"), "TC-LIVE-E2E-03: a stale digest drew a picture"

    # --- the packaged SPA: the teacher can see and inspect the source layout --------------
    origin = f"http://127.0.0.1:{port}"
    with spa.spa_page(origin) as (page, log):
        page.goto(f"{origin}#/package/author", wait_until="domcontentloaded")
        spa.wait_for_screen(page)
        page.locator('input[aria-label="Choose files to upload"]').set_input_files(
            str(pdf_path))
        preview_button = page.get_by_role("button", name="Show what we understood")
        preview_button.wait_for(state="visible")
        for _ in range(200):
            if preview_button.is_enabled():
                break
            page.wait_for_timeout(100)
        assert preview_button.is_enabled(), (
            "TC-LIVE-E2E-03: the preview control never enabled after the upload")
        preview_button.click()
        preview = page.locator("section[aria-label='What we understood']")
        preview.locator(".preview-file").first.wait_for(state="visible")
        layout = preview.locator("details.preview-layout")
        assert layout.count() > 0, (
            "TC-LIVE-E2E-03: the packaged SPA offers no separate source-layout view for the "
            "image-only page (#1006, FR-UI-59); the semantic read-back must not be the only "
            "place the pages appear")
        # Expanding the view draws the page as a picture, bound to the source digest — and
        # the image-only page is reachable through the view's own page navigation.
        layout.locator("summary", has_text="The file's own pages").click()
        picture = layout.locator("img.preview-page-picture")
        picture.wait_for(state="visible")
        assert (picture.get_attribute("src") or "").startswith("data:image/png;base64,"), (
            "TC-LIVE-E2E-03: the source layout did not draw the page as a picture")
        layout.get_by_role("button", name="Next page").click()
        for _ in range(200):
            if "of 2" in layout.inner_text():
                break
            page.wait_for_timeout(100)
        assert "of 2" in layout.inner_text(), (
            f"TC-LIVE-E2E-03: the image-only page is not reachable in the layout view: "
            f"{layout.inner_text()!r}")
        assert not log.foreign_requests(), (
            f"TC-LIVE-E2E-03: the journey reached outside the console: {log.foreign_requests()}")
