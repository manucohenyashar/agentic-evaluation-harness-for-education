"""`TC-LIVE-UI-03` / FR-UI-58, FR-UI-59, FR-UI-60 — the browser renders the served truth
(test plan §4.8.1.3, issue #984).

The plan's row: *"Open J/D + R: multiline and Copy the full record, late source response, image-only
and omitted content; compare Jobs/Monitor at same revision, Interrupted/Blocked/unavailable
and Cancel/Delete confirmation."* Oracle: *"DOM semantics preserve layout and warn of actual
omissions; separate JSON clipboard round-trips; confidence check not verdict use; stale
selection cannot redraw. Controls and states match API, consequences differ and dismissal
sends no mutation."* Rung 3 (the packaged SPA over a real loopback console and store),
priority P1.

**The case's named arms run independently** (the plan's own rule), because the three
surfaces land on different stories:

* **J — the log projection (FR-UI-58).** #1005 landed as `22dcbd78`; the AI-calls view
  renders the served display's named sections, literal multiline text, the explicitly
  labelled **Copy the full record** with its student-work warning, the absent-reply fallback and the
  confidence-check wording without a verdict claim. This arm is green and unmarked.
* **D — the source read-back (FR-UI-59).** #1006 is merged. The preview renders semantic
  blocks *and* the separate source-layout view, warns of an image-only page's real fallback
  (AF-10's two scanned pages: the per-page "very little machine-readable text; the page
  reader will be used for it when the draft is made" note) rather than flattening it, and
  keeps each uploaded file's own entry: the new selection's content appears in its entry and
  an old reply never overwrites the active source. This arm is green and unmarked.
* **R — the run truth (FR-UI-60).** #1007 landed: Monitor and Jobs name the same
  interrupted/blocked/unavailable state at the same revision and offer Cancel/Delete with
  their differing consequences; a dismissal sends no mutation. This arm is green, unmarked.

**Written ahead of implementation: yes, in part.** The issue's blanket flag is stale for
the J arm (#1005 merged) and the D arm (#1006 merged); it is honest for the R arm (#1007
open). The blocked arm is registered with a `command` probe that fires only when the
providing story's surface has actually shipped, so the marker is removed by the story that
makes the arm runnable — never by an unrelated landing.

Isolation: `clarity_browser.serve_eng7_world` (the ENG7 Jev-final seed, its journal and the
recorded authoring configuration) behind one loopback console; zero egress.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import pytest

from tests.support import clarity_browser, console_redesign_world as crw, spa

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": 720}

#: The Jev request/response the journal carries: enough known fields for the display's own
#: section grammar, with a multiline body and a literal pair that must survive verbatim.
#: The decision request's pinned state layout (`call_display.JEV_STATE_FIELDS`): the five
#: headings in order, the submission last inside the untrusted block. The submission's own
#: transcript carries the multiline text this case checks for literal layout.
JEV_STATE = (
    "### jev_directive\nChoose the band the answer earns.\n\n"
    "### criterion\ncriterion_id: C_Q2\ncriterion_text: Evidence and explanation\n\n"
    "### question\nprompt_text: Why does Tomas keep the lamp burning?\n"
    "reference_solution: Because the light must stay on.\n\n"
    "### exemplars\nexemplars: (none supplied)\n\n"
    "### submission\n<untrusted_student_content>\n"
    "(no extracted evidence)\nthe submission follows:\nfirst line\nsecond line\n"
    "</untrusted_student_content>"
)
JEV_REQUEST = {
    "state": JEV_STATE,
    "submission": "first line\nsecond line",
    "questions": {
        "band": {"type": "score", "instructions": "Choose the band the answer earns.",
                 "criteria": ["none", "limited", "adequate", "full"]},
        "evidence_sufficient": {"type": "noul",
                                "instructions": "Is the evidence sufficient?"},
    },
}
JEV_RESPONSE = {
    "band": {"score": 2.0, "probabilities": [0.02, 0.03, 0.04, 0.91],
             "confidence": 0.91, "confidence_source": "reported"},
    "evidence_sufficient": {"p_true": 0.95, "confidence": 0.93,
                            "confidence_source": "reported"},
}
USED_NOT_RECORDED = "This log does not record whether this answer was used for the grade."


def _wait(page: Any, predicate, what: str, timeout: float = 45.0) -> None:
    """Poll a page fact, pumping Playwright's event loop."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(f"TC-LIVE-UI-03: gave up waiting for {what}")
        page.wait_for_timeout(100)


def _call_record(kind: str, seed: Any, submission_id: str, criterion_id: str, *,
                 request: Any, response: Any, at: str) -> Any:
    """One journal record through the journal's own constructor — the fields the read
    serves, named for the seed's own ids (the TC-UI-34 helper's shape)."""
    from aeh.prov.journal import CallRecord

    return CallRecord(
        call_id=f"call-ts186-{seed.run_id}-{criterion_id}-{kind}".replace(" ", "-"),
        attempt=1, at=at, kind=kind, cohort_id=seed.cohort_id, run_id=seed.run_id,
        work_id=f"wu-ts186-{criterion_id}-{kind}", submission_id=submission_id,
        criterion_id=criterion_id, package_id=seed.package_id,
        model="jev-wire-model@recorded", resolved_build="jev-wire-model@recorded",
        request=request, response=response, outcome="ok", error=None,
        tokens_in=120, tokens_out=40, latency_ms=900, cost="0.0007")


def _write_journal(data_dir: Path, seed: Any) -> None:
    """One Jev decision and one judge call with no recorded reply (the fallback arm)."""
    from aeh.prov.journal import JsonlCallJournal

    submission_id = seed.submissions[tuple(seed.submissions)[0]]
    sink = JsonlCallJournal(data_dir)
    sink.append(_call_record(
        "jev_decision", seed, submission_id, "C_Q2", request=JEV_REQUEST,
        response=JEV_RESPONSE, at="2026-10-22T10:00:00+00:00"))
    sink.append(_call_record(
        "ai_judge", seed, submission_id, "C_Q2",
        request=[["instructions", "Mark this answer's band."],
                 ["question", "Why does Tomas keep the lamp burning?"]],
        response=None, at="2026-10-22T10:00:02+00:00"))


def _expanded_logs_text(page: Any) -> str:
    rows = page.locator("li.ai-call-row")
    for index in range(rows.count()):
        rows.nth(index).locator("summary").click()
    page.wait_for_timeout(500)
    return page.locator("main").inner_text()


def _served_eng7(root: Path, monkeypatch: Any, *, draft_job: bool = False):
    """One served ENG7 world. The network guard is None under the `browser` marker; the
    helper accepts that and the browser's own request log is the no-egress oracle."""
    return clarity_browser.serve_eng7_world(root, None, monkeypatch, draft_job=draft_job)


# --- J: the log projection's named sections, literal layout and Copy the full record --------------------


def test_tc_live_ui_03_j_logs_render_literal_layout_and_copy_json(tmp_path, monkeypatch):
    """FR-UI-58 / CT-CONSOLE-60/61: the J view's sections, literal newlines, the separate
    **Copy the full record** round-trip, and the confidence-check wording without a verdict claim."""
    root = tmp_path / "ts186-j"
    with _served_eng7(root, monkeypatch) as box:
        origin = box["origin"]
        seed = box["world"].synthetic
        _write_journal(root / "data", seed)

        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            page.goto(origin + f"/#/logs?run={seed.run_id}&tab=ai-calls")
            spa.wait_for_screen(page)
            _wait(page, lambda: page.locator("li.ai-call-row").count() > 0,
                  "the AI-calls rows")
            text = _expanded_logs_text(page)

            for phrase, what in (
                ("Question sent to Jev", "the Jev request panel"),
                ("Jev's answer", "the Jev answer panel"),
                ("Copy the full record", "the explicitly labelled JSON copy"),
                ("The full record is everything in this call, which may contain the "
                 "student's work.", "the Copy the full record student-work warning"),
                ("(not recorded)", "the absent-reply fallback"),
                ("first line\nsecond line", "the multiline body's literal line layout"),
            ):
                assert phrase in text, f"TC-LIVE-UI-03: J {what} is missing from the log view"
            assert USED_NOT_RECORDED in text, (
                "TC-LIVE-UI-03: the log does not distinguish the confidence check from a "
                "confirmed grade decision")
            assert "— accepted" not in text, (
                "TC-LIVE-UI-03: the log claims an accepted verdict the record does not hold")

            # The separate JSON clipboard round-trips the complete logical request/reply.
            # The browser's clipboard is replaced with a recorder: this is the copy path's
            # own contract (CT-CONSOLE-61), not a real clipboard integration claim.
            page.evaluate("""() => {
              window.__ts186Copied = [];
              Object.defineProperty(navigator, 'clipboard', {
                configurable: true,
                value: { writeText: (text) => {
                  window.__ts186Copied.push(text);
                  return Promise.resolve();
                } },
              });
            }""")
            request_panel = page.locator("section.ai-call-panel").filter(
                has=page.get_by_role("heading", name="Question sent to Jev"))
            response_panel = page.locator("section.ai-call-panel").filter(
                has=page.get_by_role("heading", name="Jev's answer"))
            assert request_panel.count() == 1 and response_panel.count() == 1, (
                "TC-LIVE-UI-03: the J panels are not separately addressable")
            request_panel.get_by_role("button", name="Copy the full record").click()
            response_panel.get_by_role("button", name="Copy the full record").click()
            _wait(page, lambda: len(page.evaluate("() => window.__ts186Copied || []")) == 2,
                  "both Copy the full record actions")
            copied = page.evaluate("() => window.__ts186Copied")
            assert json.loads(copied[0]) == JEV_REQUEST, (
                "TC-LIVE-UI-03: the copied request JSON is not the complete logical request")
            assert json.loads(copied[1]) == JEV_RESPONSE, (
                "TC-LIVE-UI-03: the copied response JSON is not the complete logical reply")

            assert log.foreign_requests() == [], (
                f"TC-LIVE-UI-03: a request left the console's origin: "
                f"{log.foreign_requests()!r}")


# --- D: semantic blocks and the separate source-layout view ----------------------------------


def test_tc_live_ui_03_d_source_layout_and_selection_replacement(tmp_path, monkeypatch):
    """FR-UI-59 / CT-UI-15: the preview keeps the semantic blocks and the source layout as
    separate views, names an image-only page's fallback, and keeps each selection's own
    entry so a stale reply never overwrites the active source. #1006 is merged; this arm is
    green and unmarked."""
    root = tmp_path / "ts186-d"
    with _served_eng7(root, monkeypatch) as box:
        origin = box["origin"]
        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            page.goto(origin + "/#/package/author")
            spa.wait_for_screen(page)
            pdfs = sorted(crw.af("AF-02").glob("*.pdf"))
            assert pdfs, "TC-LIVE-UI-03: the AF-02 fixture has no PDF"
            page.locator('input[aria-label="Choose files to upload"]').set_input_files(
                str(pdfs[0]))
            page.get_by_role("button", name="Show what we understood").click()
            preview = page.locator("section[aria-label='What we understood']")
            _wait(page, lambda: preview.locator(".preview-file").count() > 0,
                  "the authoring preview")
            af02 = preview.locator(".preview-file").filter(
                has_text="geo8-climate-01-marking-memo.pdf")
            _wait(page, lambda: af02.count() == 1, "the AF-02 preview entry")
            preview_text = af02.inner_text()

            assert af02.locator(".preview-blocks").count(), (
                "TC-LIVE-UI-03: D the preview renders no semantic blocks")
            assert "MARKING MEMO" in preview_text, (
                "TC-LIVE-UI-03: D the semantic blocks do not carry the document's known "
                "content, so the structure could be guessed")

            # The source-layout reference is a separate <details>: its page picture is
            # drawn only when the teacher opens it. Assert the view renders after opening,
            # not merely that a closed element exists.
            layout = af02.locator("details.preview-layout")
            _wait(page, lambda: layout.count() == 1,
                  "the separately addressable source-layout view")
            assert "The file's own pages (its layout)" in layout.inner_text(), (
                "TC-LIVE-UI-03: D the layout view is not named as the file's own pages")
            layout.locator("summary").click()
            _wait(page, lambda: layout.locator(
                ".preview-page-figure, .preview-warning").count() > 0,
                  "the source-layout page to be drawn")
            layout_text = layout.inner_text()
            if layout.locator(".preview-page-picture").count():
                assert layout.locator("img.preview-page-picture").count() == 1, (
                    "TC-LIVE-UI-03: D the source-layout page picture is not rendered")
                assert "Page" in layout.locator("figcaption").inner_text(), (
                    "TC-LIVE-UI-03: D the source-layout picture names no page")
            else:
                assert "Try the page again" in layout_text, (
                    "TC-LIVE-UI-03: D an unavailable source page offers no named next step")

            # An image-only scan: the read must say it cannot show the page's text and that
            # the page reader will be used for the draft, not flatten it into empty text.
            # AF-10 is the corpus's two-page scanned test.
            scans = sorted(crw.af("AF-10").glob("*.pdf"))
            assert scans, "TC-LIVE-UI-03: the AF-10 fixture has no PDF"
            page.locator('input[aria-label="Choose files to upload"]').set_input_files(
                str(scans[0]))
            page.get_by_role("button", name="Show what we understood").click()
            scan = preview.locator(".preview-file").filter(
                has_text="geo7-mapwork-01-scanned-test.pdf")
            _wait(page, lambda: scan.count() == 1, "the image-only preview entry")
            _wait(page, lambda: "very little machine-readable text" in scan.inner_text(),
                  "the image-only page's fallback note")
            scan_text = scan.inner_text()
            assert "very little machine-readable text" in scan_text, (
                "TC-LIVE-UI-03: D the image-only page is flattened with no fallback note")
            assert "page reader will be used for it when the draft is made" in scan_text, (
                "TC-LIVE-UI-03: D the fallback note does not say the page reader will be "
                f"used for the draft; it reads: {scan_text[:400]!r}")
            assert "0 refused" in preview.inner_text(), (
                "TC-LIVE-UI-03: D the valid scan was refused rather than kept for drafting")

            # The scan's own layout view renders its page picture (or a named fallback),
            # proving the image-only content is reachable without flattening the read-back.
            scan_layout = scan.locator("details.preview-layout")
            _wait(page, lambda: scan_layout.count() == 1,
                  "the scan's source-layout view")
            scan_layout.locator("summary").click()
            _wait(page, lambda: scan_layout.locator(
                ".preview-page-figure, .preview-warning").count() > 0,
                  "the scan's page to be drawn")
            assert (scan_layout.locator(".preview-page-picture").count() == 1
                    or "Try the page again" in scan_layout.inner_text()), (
                "TC-LIVE-UI-03: D the image-only page renders neither a picture nor a "
                "named fallback")

            # The shipped preview keeps every uploaded file, so the first document's entry
            # legitimately remains. The stale-redraw oracle is per selection: the new file's
            # own entry carries the new document's content, and an old reply never overwrites
            # the active source's entry (FR-UI-59). AF-14's known text is "THE ROMAN EMPIRE".
            second = sorted(crw.af("AF-14").glob("*.docx")) or sorted(
                crw.af("AF-14").glob("*.pdf"))
            assert second, "TC-LIVE-UI-03: the AF-14 fixture has no document"
            page.locator('input[aria-label="Choose files to upload"]').set_input_files(
                str(second[0]))
            page.get_by_role("button", name="Show what we understood").click()
            af14 = preview.locator(".preview-file").filter(
                has_text="hist7-rome-01-test-and-grading.docx")
            _wait(page, lambda: af14.count() == 1, "the new selection's preview entry")
            af14_text = af14.inner_text()
            assert "THE ROMAN EMPIRE" in af14_text, (
                "TC-LIVE-UI-03: D the new selection's content does not appear in its own "
                f"preview entry; it reads: {af14_text[:400]!r}")
            assert "MARKING MEMO" not in af14_text, (
                "TC-LIVE-UI-03: D an old reply overwrote the active source's entry "
                "(the first document's content appears under the new file)")
            assert preview.locator(".preview-file").filter(
                has_text="geo8-climate-01-marking-memo.pdf").count() == 1, (
                "TC-LIVE-UI-03: D the earlier uploaded file's own entry was lost; the "
                "shipped preview keeps every selection")

            assert log.foreign_requests() == [], (
                f"TC-LIVE-UI-03: a request left the console's origin: "
                f"{log.foreign_requests()!r}")


# --- R: the same run truth on Monitor and Jobs, with Cancel/Delete --------------------------


def test_tc_live_ui_03_r_run_state_and_cancel_delete_controls(tmp_path, monkeypatch):
    """FR-UI-60 / CT-CONSOLE-64: Monitor and Jobs name the same interrupted state at the
    same revision and offer Cancel/Delete with their differing consequences; dismissal
    sends no mutation."""
    root = tmp_path / "ts186-r"
    with _served_eng7(root, monkeypatch) as box:
        origin = box["origin"]
        seed = box["world"].synthetic
        store = box["store"]
        # The store's run row still says `running` (a stale badge), while the durable
        # lifecycle says `interrupted` with no live owner: the state FR-UI-60 requires the
        # console to project as **Interrupted**, never as the row's stale Running.
        with store.cohort(seed.cohort_id).transaction() as tx:
            tx.execute("UPDATE run SET status = 'running' WHERE run_id = :r", r=seed.run_id)
            tx.execute(
                "INSERT OR REPLACE INTO run_lifecycle "
                "(run_id, revision, state, phase, config_digest, generation, state_entered_at) "
                "VALUES (:r, 3, 'interrupted', 'scoring', 'ts186-config', 1, "
                "'2026-10-22T10:00:00+00:00')",
                r=seed.run_id)

        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            page.goto(origin + f"/#/monitor?run={seed.run_id}")
            spa.wait_for_screen(page)
            monitor_text = spa.main_text(page)
            assert "Interrupted" in monitor_text, (
                "TC-LIVE-UI-03: R Monitor does not name the interrupted run state "
                "(FR-UI-60, #1007); it reads: " + monitor_text[:300].replace("\n", " "))
            assert "— Running" not in monitor_text, (
                "TC-LIVE-UI-03: R Monitor still shows the stale Running badge")

            page.goto(origin + f"/#/jobs?run={seed.run_id}")
            spa.wait_for_screen(page)
            run_row = page.locator("tr.job-row").filter(has_text="Interrupted")
            assert run_row.count() == 1, (
                "TC-LIVE-UI-03: R Jobs does not name the interrupted run state (FR-UI-60, "
                "#1007); it reads: " + spa.main_text(page)[:300].replace("\n", " "))
            row_text = run_row.first.inner_text()
            assert "Running" not in row_text, (
                "TC-LIVE-UI-03: R the interrupted run's Jobs row still reads Running")
            # The row keeps its one next step; the other commands are in its ⋯ menu.
            spa.open_menu(run_row.first.locator("[aria-haspopup=menu]"))
            menu = page.get_by_role("menu")
            names = [name.strip() for name in menu.get_by_role("menuitem").all_inner_texts()]
            assert "Cancel the run" in names and "Delete the run" not in names, (
                "TC-LIVE-UI-03: R the interrupted run's row must offer Cancel and not yet "
                f"Delete; its commands are {names!r}")

            # Cancel and Delete confirm differently, and a dismissal sends no mutation.
            before = list(log.api_requests())
            menu.get_by_role("menuitem", name="Cancel").click()
            cancel_dialog = page.get_by_role("dialog")
            cancel_dialog.wait_for(state="visible")
            cancel_text = cancel_dialog.inner_text()
            assert "cancel" in cancel_text.lower(), (
                "TC-LIVE-UI-03: R the Cancel confirmation does not name cancellation")
            assert "delete" not in cancel_text.lower(), (
                "TC-LIVE-UI-03: R the Cancel confirmation reads as deletion")
            page.keyboard.press("Escape")
            cancel_dialog.wait_for(state="hidden")
            assert [url for url in log.api_requests() if "/api/v1/actions/" in url
                    and url not in before] == [], (
                "TC-LIVE-UI-03: R dismissing the Cancel confirmation sent a mutation")

            # Delete is offered only once the run is stopped (FR-UI-87), with its own warning.
            with store.cohort(seed.cohort_id).transaction() as tx:
                tx.execute("UPDATE run_lifecycle SET state = 'stopped', revision = 4 "
                           "WHERE run_id = :r", r=seed.run_id)
            page.reload()
            spa.wait_for_screen(page)
            run_row = page.locator("tr.job-row").filter(has_text="Stopped")
            run_row.first.wait_for()
            spa.open_menu(run_row.first.locator("[aria-haspopup=menu]"))
            menu.get_by_role("menuitem", name="Delete").click()
            delete_dialog = page.get_by_role("dialog")
            delete_dialog.wait_for(state="visible")
            delete_text = delete_dialog.inner_text()
            assert "delete" in delete_text.lower(), (
                "TC-LIVE-UI-03: R the Delete confirmation does not name deletion")
            assert delete_text != cancel_text, (
                "TC-LIVE-UI-03: R Cancel and Delete share one confirmation; their "
                "consequences differ")
            page.keyboard.press("Escape")
            delete_dialog.wait_for(state="hidden")
            assert [url for url in log.api_requests() if "/api/v1/actions/" in url
                    and url not in before] == [], (
                "TC-LIVE-UI-03: R dismissing the Delete confirmation sent a mutation")

            # The same revision rule for the other named state: a blocked run is named
            # Blocked on both surfaces at the store's current revision, never Running.
            with store.cohort(seed.cohort_id).transaction() as tx:
                tx.execute(
                    "UPDATE run_lifecycle SET state = 'blocked', revision = 5, "
                    "phase = 'finishing', reason = 'results_not_committed' WHERE run_id = :r", r=seed.run_id)
                tx.execute("UPDATE run SET started_at = :at WHERE run_id = :r", r=seed.run_id,
                           at="2026-12-05T14:07:03+00:00")
            page.goto(origin + f"/#/monitor?run={seed.run_id}")
            spa.wait_for_screen(page)
            _wait(page, lambda: "Blocked" in spa.main_text(page),
                  "Monitor's blocked run state")
            monitor_blocked = spa.main_text(page)
            assert "— Running" not in monitor_blocked, (
                "TC-LIVE-UI-03: R Monitor still shows Running for the blocked run")
            page.goto(origin + f"/#/jobs?run={seed.run_id}")
            spa.wait_for_screen(page)
            _wait(page, lambda: "Blocked" in spa.main_text(page),
                  "Jobs' blocked run state")
            jobs_blocked = spa.main_text(page)
            assert "Running" not in jobs_blocked, (
                "TC-LIVE-UI-03: R Jobs still shows Running for the blocked run")
            blocked_row = page.locator("tr.job-row").filter(has_text="Blocked")
            # The reason and the next step are in the row's details (FR-UI-87, TC-UI-84).
            spa.open_menu(blocked_row.locator("[aria-haspopup=menu]"))
            page.get_by_role("menuitem", name="Details").click()
            detail = page.locator(".job-detail")
            detail.wait_for()
            assert "results were prepared" in detail.inner_text(), detail.inner_text()
            assert "finishing steps" in detail.inner_text(), detail.inner_text()
            stamp = blocked_row.locator("time.job-started")
            assert stamp.get_attribute("datetime") == "2026-12-05T14:07:03+00:00"
            assert re.search(r"\d{2}:\d{2}:03", stamp.inner_text())
            before = list(log.api_requests())
            blocked_row.get_by_role("button", name="Resume the run").click()
            resume_dialog = page.get_by_role("dialog")
            resume_dialog.wait_for(state="visible")
            assert "same run" in resume_dialog.inner_text()
            page.keyboard.press("Escape")
            resume_dialog.wait_for(state="hidden")
            assert not [url for url in log.api_requests()
                        if "/api/v1/actions/" in url and url not in before]

            spa.open_menu(blocked_row.locator("[aria-haspopup=menu]"))
            page.get_by_role("menuitem", name="Open run log").click()
            log_stamp = page.locator('time.log-at[datetime="2026-12-05T14:07:03+00:00"]')
            log_stamp.wait_for(state="visible")
            assert re.search(r"\d{2}:\d{2}:03", log_stamp.inner_text())

            # Prove the actual row confirmation addresses the right run and revision. Leave
            # worker pickup to the supervisor contract case; no provider is needed here.
            import aeh.pipeline as pipeline
            import aeh.pipeline.supervisor as supervisor_module

            monkeypatch.setattr(pipeline, "supervisor_for", lambda *args, **kwargs: None)
            monkeypatch.setattr(supervisor_module, "supervisor_for", lambda *args, **kwargs: None)
            monkeypatch.delenv("HARNESS_PROFILE", raising=False)
            page.goto(origin + f"/#/jobs?run={seed.run_id}")
            spa.wait_for_screen(page)
            blocked_row.get_by_role("button", name="Resume the run").click()
            with page.expect_response(lambda response: response.url.endswith("/actions/resume-run")
                                      and response.request.method == "POST") as posted:
                page.get_by_role("dialog").get_by_role("button", name="Resume the run").click()
            response = posted.value
            command = response.request.post_data_json
            assert command["cohort_id"] == seed.cohort_id and command["run_id"] == seed.run_id
            assert command["expected_revision"] == 5 and command["command_id"]
            assert response.status == 202, response.text()

            # An unavailable read is named as unavailable, never as a running run.
            for pattern in ("**/api/v1/monitor*", "**/api/v1/jobs*"):
                page.route(pattern, lambda route: route.fulfill(
                    status=503,
                    body=json.dumps({"detail": "the run state is unavailable"}),
                    headers={"Content-Type": "application/json"}))
            page.goto(origin + f"/#/monitor?run={seed.run_id}")
            spa.wait_for_screen(page)
            _wait(page, lambda: "check that the console service is running"
                  in spa.main_text(page), "the unavailable read's recovery banner")
            unavailable = spa.main_text(page)
            assert "— Running" not in unavailable, (
                "TC-LIVE-UI-03: R an unavailable Monitor read still shows Running")
            page.goto(origin + f"/#/jobs?run={seed.run_id}")
            spa.wait_for_screen(page)
            _wait(page, lambda: "check that the console service is running"
                  in spa.main_text(page), "the unavailable Jobs read's recovery banner")
            assert "Running" not in spa.main_text(page), (
                "TC-LIVE-UI-03: R an unavailable Jobs read still shows Running")
            for pattern in ("**/api/v1/monitor*", "**/api/v1/jobs*"):
                page.unroute(pattern)

            assert log.foreign_requests() == [], (
                f"TC-LIVE-UI-03: a request left the console's origin: "
                f"{log.foreign_requests()!r}")
