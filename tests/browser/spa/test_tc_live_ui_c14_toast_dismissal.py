"""`TC-LIVE-UI-C-14` / CT-UI-14 — Dismiss and Clear remove transient toasts only
(FR-UI-57, NFR-UI-07).

Test plan §4.8.1.4's clause row: *"Clear toast stack while warning and job/confirmation state
exist, then poll original and new IDs. Red if dismissal changes durable UI state or repeats
same event."* Rung 3 (the packaged SPA over a real loopback console and store), P1.

The world is the reading job paused at its cost limit (`HARNESS_READ_COST_CEILING`), which
is the one polled transition that raises a **stable-id** toast (`read-job:<id>:paused`). The
case then:

1. dismisses that toast by keyboard and asserts focus lands on the page heading while the
   inline paused status and the job view stay;
2. raises a second, different notification (a refused upload, which also leaves its inline
   `role=alert` warning), then **Clear notifications** with a confirmation dialog open —
   asserting the dialog, the warning, the paused status and the job view all survive;
3. asserts Clear made no server request and no store write; and
4. raises the ceiling, presses **Resume**, and asserts the *new* event id appears (the
   success toast) while the dismissed paused event does not come back.

**Written ahead of implementation: no, despite the issue's stale flag.** #1004 (dismiss
notifications without hiding authoritative outcomes) merged as `6deed651`; the toast host
on main already carries `Dismiss notification` / `Clear notifications`, the stable-id
suppression and the focus restore. The case is expected green and unmarked; a blocker entry
for landed code would fail `tests/unit/harness/test_harness.py`.

Isolation: `tests/support/reading_world.py` — the sample physics class, the real console,
the in-process priced page reader. Zero egress (the browser's request log is the oracle).
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from tests.support import spa
from tests.support.reading_world import make_class, reading_world

pytestmark = [pytest.mark.browser, pytest.mark.integration]

DISMISS = "Dismiss notification"
CLEAR = "Clear notifications"
PAUSED = "Reading paused at the reading cost limit"
RESUME = "Resume"


def _wait(page, predicate, what: str, timeout: float = 45.0) -> None:
    """Poll a page fact, pumping Playwright's event loop (the request listener's callbacks
    run only inside a Playwright call, so a bare `time.sleep` would miss them)."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(f"TC-LIVE-UI-C-14: gave up waiting for {what}")
        page.wait_for_timeout(100)


def _toasts(page: Any) -> Any:
    return page.locator(".toast")


def _toast_texts(page: Any) -> list[str]:
    return [text.strip() for text in _toasts(page).all_inner_texts()]


def _paused_status(page: Any) -> str:
    """The inline paused status's text, or "" while the job is running (the element is
    conditionally rendered, so a bare `inner_text` would raise instead of retrying)."""
    status = page.locator("[aria-label='Reading paused']")
    return status.inner_text() if status.count() else ""


def _active_element_text(page: Any) -> str:
    return str(page.evaluate(
        "() => (document.activeElement && (document.activeElement.innerText || "
        "document.activeElement.getAttribute('aria-label') || document.activeElement.tagName)) "
        "|| ''")).strip()


@pytest.fixture
def world(tmp_data_dir, monkeypatch, capsys, network_guard):
    """The sample physics reading world, served over a real loopback console."""
    yield from reading_world(tmp_data_dir, monkeypatch, capsys, network_guard)


def test_tc_live_ui_c14_dismiss_and_clear_leave_authoritative_state(
        world, tmp_path, tmp_data_dir, monkeypatch):
    make_class(world["port"], world["roster"])
    paper = tmp_path / "01-test-paper.pdf"
    paper.write_bytes(world["paper"])
    sheets = list(world["sheets"].items())
    paths = []
    for stem, data in sheets[:2]:
        path = tmp_path / f"{stem}.pdf"
        path.write_bytes(data)
        paths.append(path)
    later = tmp_path / "S9-003-weak.pdf"
    later.write_bytes(sheets[2][1])
    refused = tmp_path / "notes.txt"
    refused.write_bytes(b"not a scan")

    origin = f"http://127.0.0.1:{world['port']}"
    # The job stops at the first file's spend; the queue keeps the rest for Resume.
    monkeypatch.setenv("HARNESS_READ_COST_CEILING", "0.01")
    world["fake"].hold()
    try:
        with spa.spa_page(origin) as (page, log):
            page.goto(origin + "/#/papers?class=ps9-class")
            spa.wait_for_screen(page)
            opener = page.get_by_role("button", name="Read the papers")
            opener.wait_for(state="visible")
            _wait(page, lambda: page.locator("#papers-test").count() > 0,
                  "the Papers form's file inputs")
            page.locator("#papers-test").set_input_files(str(paper))
            page.locator("#papers-sheets").set_input_files([str(p) for p in paths])
            _wait(page, opener.is_enabled, "the read action to enable")
            opener.click()
            dialog = page.get_by_role("dialog")
            dialog.wait_for(state="visible")
            dialog.get_by_role("button", name="Read them").click()

            # The gate is released only once every file is queued into the one job.
            world["fake"].release()
            _wait(page, lambda: any(PAUSED in text for text in _toast_texts(page)),
                  "the paused reading's toast")
            assert page.locator("[aria-label='Reading paused']").count() == 1, (
                "TC-LIVE-UI-C-14: the paused inline status is missing")
            assert page.locator("[aria-label='Reading progress']").count() == 1, (
                "TC-LIVE-UI-C-14: the reading job view is missing")

            # 1. Dismiss by keyboard: only the paused toast goes; the send's own toast may
            # remain, and focus lands on the next dismiss control or, with none left, on the
            # heading. The inline paused status and the job view stay either way.
            paused_toast = _toasts(page).filter(has_text=PAUSED).first
            paused_toast.get_by_role("button", name=DISMISS).focus()
            page.keyboard.press("Enter")
            _wait(page, lambda: not any(PAUSED in text for text in _toast_texts(page)),
                  "the paused toast to be dismissed")
            assert page.locator("[aria-label='Reading paused']").count() == 1, (
                "TC-LIVE-UI-C-14: Dismiss removed the inline paused status")
            assert page.locator("[aria-label='Reading progress']").count() == 1, (
                "TC-LIVE-UI-C-14: Dismiss removed the job view")
            assert _active_element_text(page) in (DISMISS, "Load papers"), (
                "TC-LIVE-UI-C-14: dismissing the toast left focus on "
                f"{_active_element_text(page)!r}, not a dismiss control or the page heading")

            # 2. The dismissed event is polled again, not just superseded: Resume under the
            # same ceiling, so the same job pauses a second time (file 2) under the SAME
            # stable id `read-job:<id>:paused`. With the host's dismissed-id suppression the
            # toast does not return; without it, this pause raises it again. The inline
            # status does return, proving the job really paused a second time.
            page.get_by_role("button", name=RESUME).click()
            _wait(page, lambda: "2 file(s) read so far" in _paused_status(page),
                  "the same job's second pause")
            page.wait_for_timeout(300)
            assert not any(PAUSED in text for text in _toast_texts(page)), (
                "TC-LIVE-UI-C-14: the dismissed paused event was raised again by a later "
                f"poll: {_toast_texts(page)!r}")

            # 3. A second, different notification: a refused upload leaves its inline warning
            # and a failure toast. The paused job is untouched (the file never queues).
            page.locator("#papers-sheets").set_input_files(str(refused))
            _wait(page, opener.is_enabled, "the read action to enable for the refused file")
            opener.click()
            dialog.wait_for(state="visible")
            dialog.get_by_role("button", name="Read them").click()
            _wait(page, lambda: any("Nothing was changed." in text
                                    for text in _toast_texts(page)),
                  "the refusal's failure toast")
            _wait(page, lambda: "was not accepted" in spa.main_text(page),
                  "the refusal's inline warning")
            assert page.locator("[aria-label='Reading paused']").count() == 1, (
                "TC-LIVE-UI-C-14: the refused upload cleared the paused status")
            assert page.locator("[aria-label='Reading progress']").count() == 1, (
                "TC-LIVE-UI-C-14: the refused upload cleared the job view")

            # 4. Clear with a confirmation dialog, the inline warning and the job view open.
            page.locator("#papers-sheets").set_input_files(str(later))
            _wait(page, opener.is_enabled, "the read action to enable for the later sheet")
            opener.click()
            dialog.wait_for(state="visible")
            # Let the confirmation's estimate read settle; Clear must add no request of its own.
            _wait(page, lambda: "page(s)" in page.locator(
                "[aria-label='Estimated cost']").inner_text(),
                "the confirmation's priced estimate")
            _wait(page, lambda: any("Nothing was changed." in text
                                    for text in _toast_texts(page)),
                  "the refusal toast still shown at Clear")
            after_clear: list[tuple[str, str]] = []
            page.on("request", lambda request: after_clear.append(
                (request.method, request.url)))
            before_store = spa.store_digest(tmp_data_dir)
            page.get_by_role("button", name=CLEAR).click()
            _wait(page, lambda: _toasts(page).count() == 0, "Clear to empty the toast stack")
            page.wait_for_timeout(400)
            assert page.get_by_role("dialog").count() == 1, (
                "TC-LIVE-UI-C-14: Clear closed the confirmation dialog")
            assert "was not accepted" in spa.main_text(page), (
                "TC-LIVE-UI-C-14: Clear removed the inline warning")
            assert page.locator("[aria-label='Reading paused']").count() == 1, (
                "TC-LIVE-UI-C-14: Clear removed the paused status")
            assert page.locator("[aria-label='Reading progress']").count() == 1, (
                "TC-LIVE-UI-C-14: Clear removed the job view")
            # Clear is a client-side dismissal: no mutation request and no durable write. The
            # shell's own background reads (GET) are independent of the click.
            mutations = [(method, url) for method, url in after_clear
                         if method != "GET"
                         or "/api/v1/actions/" in url or "/api/v1/uploads" in url]
            assert mutations == [], (
                f"TC-LIVE-UI-C-14: Clear made a server request: {mutations!r}")
            assert spa.store_digest(tmp_data_dir) == before_store, (
                "TC-LIVE-UI-C-14: Clear wrote durable state: "
                f"{spa.changed_tables(before_store, spa.store_digest(tmp_data_dir))!r}")

            # 4. The dismissed event does not return, a later one still appears: raise the
            # ceiling, close the confirmation and press Resume; the same job succeeds under
            # a *new* stable id while the paused text never reappears.
            page.keyboard.press("Escape")
            dialog.wait_for(state="hidden")
            monkeypatch.setenv("HARNESS_READ_COST_CEILING", "10")
            page.get_by_role("button", name=RESUME).click()
            _wait(page, lambda: any("file(s) done" in text for text in _toast_texts(page)),
                  "the resumed job's success toast")
            assert not any(PAUSED in text for text in _toast_texts(page)), (
                "TC-LIVE-UI-C-14: the cleared paused event reappeared after Resume")
            assert log.foreign_requests() == [], (
                f"TC-LIVE-UI-C-14: a request left the console's origin: "
                f"{log.foreign_requests()!r}")
    finally:
        world["fake"].release()
