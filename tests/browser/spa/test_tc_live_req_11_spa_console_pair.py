"""`TC-LIVE-REQ-11` — `M-UI -> M-CONSOLE`: the built SPA and the real loopback console agree
on the journal copy, the upload receipt, the scan preview and a refused run command.

Test plan §4.8.1.5 (real `Requires` pairs), issue #983 (TS-185). Traces to `FR-UI-59`/
`FR-UI-60`/`FR-CONSOLE-102`/`FR-CONSOLE-103`; relied-on clauses `CT-CONSOLE-60`…`CT-CONSOLE-65`;
rung 3, P0.

The case is one family with named arms, run independently:

* **Copy** (`CT-CONSOLE-60`/`-61`/`-62`, shipped in #999/#1005): the kept call's human
  panel and Copy the full record are on screen; the drawn call is absent from the unfiltered run list,
  so neither the DOM nor the clipboard can carry it. Green, unmarked.
* **Upload** (`CT-CONSOLE-65`, shipped in #1002): the visible receipt and the server's one
  queue entry agree. The keyed replay (the same operation/file key and digest read once) is
  asserted one layer down in `TC-LIVE-CONSOLE-04`, because the SPA mints a fresh operation
  key per confirmation — a second confirmation is a new operation, not the replay the clause
  names. Green, unmarked.
* **Refused run command** (`CT-CONSOLE-64`, #1007): Monitor/Jobs must show the run's revision
  and enumerated controls and display a refusal as a refusal. The arm carries
  `writtenahead`; its blocker is #1007 (with #1001 as its dependency).
* **Scan and source layout** (`CT-CONSOLE-63`, `FR-UI-59`, #1006): the committed SPA does
  not yet render the typed `source_preview`, `needs_reading`/`eligible_for_drafting` or the
  separate source-layout page. The arm carries `writtenahead`; its blocker is #1006 and
  resolves when the bundle carries the source-layout view.

Isolation: rung 3. Built SPA bundle, real loopback console, real store; the model boundary
is the recorded/stand-in provider inside the ENG7 world. The browser's own request log is the
no-egress oracle (`spa.SpaLog.foreign_requests`). Clipboard read-back is best-effort — the
page's own status is the primary oracle, as in `TC-UI-34`.
"""

from __future__ import annotations

import io
import re
from typing import Any

import pytest
from PIL import Image, ImageDraw

from aeh.prov import CallRecord, JsonlCallJournal
from tests.support import spa
from tests.support.eng7_browser import VIEWPORT, assert_clean, eng7_browser, open_draw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

KEPT_SENTINEL = "LIVE_REQ_11_KEPT_ANSWER"
DRAWN_SENTINEL = "LIVE_REQ_11_DRAWN_ANSWER"
SCAN_SENTINEL = "LIVE_REQ_11_SCAN"


def _record(*, call_id: str, cohort: str, run: str, submission: str, criterion: str,
            answer: str) -> CallRecord:
    return CallRecord(
        call_id=call_id, attempt=1, at="2026-12-04T10:00:00.000+00:00", kind="ai_judge",
        cohort_id=cohort, run_id=run, work_id=None, submission_id=submission,
        criterion_id=criterion, package_id=None, model="fixture/judge@1",
        resolved_build="fixture/judge@1", request={"fields": [["student_ref", "ref"]]},
        response=answer, outcome="ok", error=None, tokens_in=10, tokens_out=2,
        latency_ms=5, cost=None,
    )


def _scan_pdf() -> bytes:
    image = Image.new("RGB", (400, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 80, 60), fill="black")
    draw.text((100, 100), SCAN_SENTINEL, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PDF")
    return buffer.getvalue()


def _journal(world: Any) -> None:
    kept_submission, kept_criterion = world.kept
    drawn_submission, drawn_criterion = sorted(world.drawn())[0]
    sink = JsonlCallJournal(world.served.root)
    sink(_record(call_id="call-kept", cohort=world.served.cohort_id, run=world.run_id,
                 submission=kept_submission, criterion=kept_criterion,
                 answer=KEPT_SENTINEL))
    sink(_record(call_id="call-drawn", cohort=world.served.cohort_id, run=world.run_id,
                 submission=drawn_submission, criterion=drawn_criterion,
                 answer=DRAWN_SENTINEL))


def _open_logs(page: Any, world: Any) -> None:
    """The run's AI-calls tab, unfiltered: both the kept and the drawn call are candidates,
    so the drawn row's absence is the holdback's doing and not a filter's."""
    page.goto(world.route("/logs?tab=ai-calls"))
    spa.wait_for_screen(page)
    page.locator(".logs-pages").first.wait_for()


def test_tc_live_req_11_the_spa_copies_the_kept_call_and_cannot_copy_the_drawn_one(
    tmp_path, monkeypatch,
) -> None:
    """`TC-LIVE-REQ-11` / `CT-CONSOLE-62` (rung 3): the built SPA lists and copies the kept
    call; the drawn call is absent from the list, the DOM and the copy."""
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        open_draw(world)
        _journal(world)
        _open_logs(page, world)

        rows = page.locator("li.ai-call-row")
        assert rows.count() >= 1, "the AI-calls tab renders no rows"
        for index in range(rows.count()):
            rows.nth(index).locator("summary").click()
        page.wait_for_timeout(400)

        text = page.locator("main").inner_text()
        assert KEPT_SENTINEL in text, (
            "the kept cell's call is not in the authorized AI-calls list")
        assert DRAWN_SENTINEL not in text, (
            "the drawn cell's call reached the AI-calls list")

        # The copy is the kept record's own; the drawn record has no row to copy.
        copy = page.get_by_role("button", name="Copy the full record").first
        if not copy.count():
            copy = page.get_by_role("button", name="Copy").first
        assert copy.count(), "the kept call has no Copy control"
        copy.click()
        status = page.locator(".ai-call-panel span[role='status'], "
                              "main span[role='status']").first
        status.wait_for(timeout=5000)
        assert status.count(), "the copy produced no status"
        assert status.inner_text().strip() in (
            "Copied.",
            "The browser refused the copy — select the text by hand.",
        ), status.inner_text()
        try:
            read_back = page.evaluate("navigator.clipboard.readText()")
        except Exception:
            read_back = None
        if read_back:
            assert KEPT_SENTINEL in read_back, (
                "the copied text is not the kept record's own")
            assert DRAWN_SENTINEL not in read_back, (
                "the copy carried the drawn cell's answer")

        assert_clean(page, log)


def test_tc_live_req_11_an_upload_receipt_agrees_with_the_server(
    tmp_path, monkeypatch,
) -> None:
    """`TC-LIVE-REQ-11` / `CT-CONSOLE-65` (rung 3): the upload's visible receipt and the
    server's one queue entry agree.

    The keyed replay half of `FR-CONSOLE-103` is the same consumer boundary one layer down:
    `TC-LIVE-CONSOLE-04`'s upload arm sends the same operation/file key and digest twice and
    asserts one queue entry. The SPA mints a fresh operation key for each confirmation, so a
    second *confirmation* is a new operation, not the replay the clause is about; asserting it
    here would test the browser's key minting, not the console's replay guard.
    """
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        open_draw(world)
        sheet = tmp_path / "sheet.pdf"
        sheet.write_bytes(_scan_pdf())

        page.goto(world.route("/papers"))
        spa.wait_for_screen(page)
        page.locator("#papers-sheets").set_input_files(str(sheet))
        page.get_by_role("button", name="Read the papers").click()
        page.get_by_role("dialog").get_by_role("button", name="Read them").click()
        # FR-UI-24 (amended by #1058): an action's outcome is the toast, not a `main` line.
        toast = page.locator(".toast").first
        toast.wait_for(state="visible")
        page.wait_for_function(
            "() => (document.querySelector('.toast')?.innerText || '')"
            ".includes('sent and queued for reading')", timeout=10000)
        papers_text = toast.inner_text()
        assert "sent and queued for reading" in papers_text, (
            f"the upload's receipt is not shown in the toast: {papers_text!r}")
        status, jobs = world.served.get("/api/v1/jobs")
        assert status == 200, jobs
        intake = [job for job in jobs["jobs"] if job.get("kind") == "paper_intake"]
        assert intake and all(int(job["progress"]["total"]) == 1 for job in intake), jobs

        assert_clean(page, log)


def test_tc_live_req_11_a_refused_run_command_is_shown_as_a_refusal(
    tmp_path, monkeypatch,
) -> None:
    """`TC-LIVE-REQ-11` / `CT-CONSOLE-64` (written ahead of #1007): Monitor and Jobs show the
    same actionable run revision and enumerated controls, and a command the server refuses is
    displayed as a refusal, never a success."""
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        open_draw(world)
        # Monitor offers only what the run's state permits, so a refusal needs a state that
        # moves under the open page: it shows a paused run, and the run is over by the click.
        world.served.execute("UPDATE run_lifecycle SET state = 'paused' WHERE run_id = ?",
                             world.run_id)

        page.goto(world.route("/monitor"))
        spa.wait_for_screen(page)
        monitor_text = page.locator("main").inner_text()
        controls = page.get_by_role(
            "button", name=re.compile(r"pause|resume|stop|cancel|delete", re.I))
        assert controls.count(), (
            "Monitor exposes no enumerated run control for the run it shows: "
            f"{monitor_text[-800:]!r}")
        controls.first.click()
        dialog = page.get_by_role("dialog")
        dialog.wait_for(state="visible")
        world.served.execute("UPDATE run_lifecycle SET state = 'results_ready', "
                             "revision = revision + 1 WHERE run_id = ?", world.run_id)
        before = world.served.run_row()
        dialog.get_by_role("button", name="Resume the run").click()
        page.wait_for_timeout(1000)
        outcome = page.locator(".toast p.action-outcome")
        assert outcome.count(), "a refused run command produced no outcome toast"
        said = outcome.first.inner_text()
        assert "refused" in said.lower() or "could not" in said.lower(), said
        after = world.served.run_row()
        assert after["status"] == before["status"], (before, after)

        assert_clean(page, log)


def test_tc_live_req_11_the_spa_shows_the_scan_and_its_source_layout(
    tmp_path, monkeypatch,
) -> None:
    """`TC-LIVE-REQ-11` / `CT-CONSOLE-63` (written ahead of #1006): the built SPA renders the
    typed preview's `needs_reading` scan as kept for drafting and offers the file's own pages
    as a separate layout reference."""
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        scan = tmp_path / "scan.pdf"
        scan.write_bytes(_scan_pdf())
        page.goto(world.origin + "/#/package/author")
        spa.wait_for_screen(page)
        page.locator('input[aria-label="Choose files to upload"]').set_input_files(str(scan))
        page.get_by_role("button", name="Show what we understood").click()
        page.wait_for_timeout(1500)
        text = page.locator("main").inner_text()
        assert "kept for drafting" in text, (
            "the scan is not shown as kept for drafting (needs_reading): "
            f"{text[-800:]!r}")
        assert "The file's own pages (its layout)" in text, (
            "the separate source-layout reference is missing: " f"{text[-800:]!r}")
        # The layout view is opened on demand (FR-UI-59): open it and wait for the page.
        page.get_by_text("The file's own pages (its layout)").click()
        page.wait_for_selector(".preview-page-picture", timeout=15000)
        assert page.locator(".preview-page-picture").count() >= 1, (
            "the source-layout view drew no page")
        assert_clean(page, log)
