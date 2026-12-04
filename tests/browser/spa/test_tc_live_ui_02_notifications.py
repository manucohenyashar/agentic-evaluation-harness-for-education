"""`TC-LIVE-UI-02` / FR-UI-57, NFR-UI-07 — clearable notifications leave authoritative state
alone (test plan §4.8.1.3, issue #984).

The plan's row: *"Raise two notifications, keep a separate inline warning and job view,
Dismiss then Clear, keyboard/pointer, move clock around five seconds while focused and
unfocused; reopen separate tab; poll repeat ID then new ID."* Oracle: *"Exactly visible
stack changes, other surfaces/storage/network unchanged; known focus target survives/remaps,
live region polite, no overlay intercept at either width. No resurrection for repeated
event; valid later event appears; timers stop on unmount."* Rung 3 (the packaged SPA over a
real loopback console and store), priority P1.

**Written ahead of implementation: no, despite the issue's blanket flag.** #1004 (dismiss
notifications without hiding authoritative outcomes) merged as `6deed651`; the toast host on
main carries **Dismiss notification** / **Clear notifications**, the stable-id suppression,
the five-second pause while focus is inside and the focus restore. The case is expected
green and unmarked; a blocker entry for landed code would fail
`tests/unit/harness/test_harness.py`.

The world is the reading job paused at its cost limit (`HARNESS_READ_COST_CEILING`), the one
polled transition that raises a **stable-id** toast (`read-job:<id>:paused`). The case then:

1. raises two notifications (the send's own outcome and the paused transition) over an
   inline paused status and the reading job view;
2. lets both auto-dismiss while focus is outside the stack, then re-raises the paused event
   with a Resume and keeps it while the clock passes five seconds **with focus inside**;
3. dismisses a fresh notification by keyboard and checks the focus lands on the page heading;
4. clears a two-toast stack with a confirmation dialog, the inline warning and the job view
   open, and checks the stack alone changed (no request, no durable write);
5. polls the *same* stable id again after a Resume (no resurrection), then a *new* id on the
   successful transition (valid later event appears);
6. reopens a separate tab (the queue is per tab) and checks the job view there;
7. checks the toast surface does not cover the primary action at 375px and 1280px; and
8. leaves a running job's screen and checks the follow's timer stops on unmount.

**A production defect found by this case is kept as its own red regression**, never folded
into a weakened assertion: after a toast is dismissed from the keyboard, the next toast
never auto-dismisses (`test_tc_live_ui_02_auto_dismiss_after_a_dismissal`). The host's
`focusWithin` state is not reset when the focused dismiss control is removed, so every later
toast is treated as "focus is inside" and its five-second timer is dropped. That is #1004's
surface, not a missing story, so the regression carries `writtenahead` under a defect-named
`WRITTEN_AHEAD_BLOCKERS` entry rather than an issue key: the probe fires when the host's
removal path clears `focusWithin`, and the test then rejoins the fast tier. The dispatcher
surfaces the fix issue; this worker does not create one.

Isolation: `tests/support/reading_world.py` — the sample physics class, the real console,
the in-process priced page reader. Zero egress: the browser's request log is the oracle.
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
READ = "Read the papers"
CONFIRM = "Read them"


def _wait(page, predicate, what: str, timeout: float = 45.0) -> None:
    """Poll a page fact, pumping Playwright's event loop."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(f"TC-LIVE-UI-02: gave up waiting for {what}")
        page.wait_for_timeout(100)


def _toasts(page: Any) -> Any:
    return page.locator(".toast")


def _toast_texts(page: Any) -> list[str]:
    return [text.strip() for text in _toasts(page).all_inner_texts()]


def _paused_status(page: Any) -> str:
    status = page.locator("[aria-label='Reading paused']")
    return status.inner_text() if status.count() else ""


def _active_element_text(page: Any) -> str:
    return str(page.evaluate(
        "() => (document.activeElement && (document.activeElement.innerText || "
        "document.activeElement.getAttribute('aria-label') || document.activeElement.tagName)) "
        "|| ''")).strip()


def _blur(page: Any) -> None:
    """Move focus out of the toast stack: the host's own blur handler is the timer's gate."""
    page.evaluate("() => document.activeElement && document.activeElement.blur()")


def _upload_and_confirm(page: Any, log: spa.SpaLog, paper, sheets: list) -> None:
    """Choose the files, open the confirmation and confirm it; wait for the upload posts."""
    opener = page.get_by_role("button", name=READ)
    opener.wait_for(state="visible")
    _wait(page, lambda: page.locator("#papers-test").count() > 0,
          "the Papers form's file inputs")
    page.locator("#papers-test").set_input_files(str(paper))
    page.locator("#papers-sheets").set_input_files([str(path) for path in sheets])
    _wait(page, opener.is_enabled, "the read action to enable")
    opener.click()
    dialog = page.get_by_role("dialog")
    dialog.wait_for(state="visible")
    dialog.get_by_role("button", name=CONFIRM).click()
    _wait(page, lambda: any("/api/v1/uploads" in url for url in log.api_requests()),
          "the upload to be posted")


@pytest.fixture
def world(tmp_data_dir, monkeypatch, capsys, network_guard):
    """The sample physics reading world, served over a real loopback console."""
    yield from reading_world(tmp_data_dir, monkeypatch, capsys, network_guard)


def test_tc_live_ui_02_dismiss_and_clear_change_only_the_transient_stack(
        world, tmp_path, tmp_data_dir, monkeypatch):
    make_class(world["port"], world["roster"])
    paper = tmp_path / "01-test-paper.pdf"
    paper.write_bytes(world["paper"])
    sheets = list(world["sheets"].items())
    sheet_paths = []
    for stem, data in sheets[:4]:
        path = tmp_path / f"{stem}.pdf"
        path.write_bytes(data)
        sheet_paths.append(path)
    later = tmp_path / "S9-003-weak.pdf"
    later.write_bytes(sheets[4][1])
    refused = tmp_path / "notes.txt"
    refused.write_bytes(b"not a scan")
    origin = f"http://127.0.0.1:{world['port']}"

    # The job stops at each file's spend; the queue keeps the rest for Resume.
    monkeypatch.setenv("HARNESS_READ_COST_CEILING", "0.01")
    world["fake"].hold()
    try:
        with spa.spa_page(origin) as (page, log):
            page.goto(origin + "/#/papers?class=ps9-class")
            spa.wait_for_screen(page)
            _upload_and_confirm(page, log, paper, sheet_paths)
            world["fake"].release()

            # 1. Two notifications over an inline paused status and the job view.
            _wait(page, lambda: any(PAUSED in text for text in _toast_texts(page)),
                  "the paused reading's toast")
            assert len(_toast_texts(page)) >= 2, (
                "TC-LIVE-UI-02: the plan's two notifications are not both visible: "
                f"{_toast_texts(page)!r}")
            assert page.locator("[aria-label='Reading paused']").count() == 1, (
                "TC-LIVE-UI-02: the paused inline status is missing")
            assert page.locator("[aria-label='Reading progress']").count() == 1, (
                "TC-LIVE-UI-02: the reading job view is missing")
            assert page.locator(".toast-host").get_attribute("aria-live") == "polite", (
                "TC-LIVE-UI-02: the toast host is not a polite live region")

            # 2a. Focus outside the stack: the five-second clock runs down and both toasts
            # leave on their own, while the inline paused status and the job view stay.
            _blur(page)
            _wait(page, lambda: _toasts(page).count() == 0,
                  "the unfocused toasts to auto-dismiss", timeout=10)
            assert page.locator("[aria-label='Reading paused']").count() == 1, (
                "TC-LIVE-UI-02: auto-dismiss removed the inline paused status")
            assert page.locator("[aria-label='Reading progress']").count() == 1, (
                "TC-LIVE-UI-02: auto-dismiss removed the job view")

            # 2b. The same paused event is raised again by a Resume; focus inside the stack
            # pauses its five-second clock, so after more than five seconds it is still there.
            page.get_by_role("button", name=RESUME).click()
            _wait(page, lambda: any(PAUSED in text for text in _toast_texts(page)),
                  "the same job's second pause")
            paused_toast = _toasts(page).filter(has_text=PAUSED).first
            paused_toast.get_by_role("button", name=DISMISS).focus()
            page.wait_for_timeout(6000)
            assert any(PAUSED in text for text in _toast_texts(page)), (
                "TC-LIVE-UI-02: a focused toast auto-dismissed while focus was inside the "
                f"stack: {_toast_texts(page)!r}")
            # Explicit dismissal records the stable event id (an auto-dismiss does not —
            # that is the design's distinction, and the no-resurrection arm depends on it).
            # It is a client-side removal: no mutation request and no durable write.
            after_dismiss: list[tuple[str, str]] = []
            page.on("request", lambda request: after_dismiss.append(
                (request.method, request.url)))
            before_dismiss_store = spa.store_digest(tmp_data_dir)
            page.keyboard.press("Enter")
            _wait(page, lambda: not any(PAUSED in text for text in _toast_texts(page)),
                  "the explicitly dismissed paused toast to leave")
            dismiss_mutations = [(method, url) for method, url in after_dismiss
                                 if method != "GET" or "/api/v1/actions/" in url
                                 or "/api/v1/uploads" in url]
            assert dismiss_mutations == [], (
                f"TC-LIVE-UI-02: Dismiss made a server request: {dismiss_mutations!r}")
            assert spa.store_digest(tmp_data_dir) == before_dismiss_store, (
                "TC-LIVE-UI-02: Dismiss wrote durable state: "
                f"{spa.changed_tables(before_dismiss_store, spa.store_digest(tmp_data_dir))!r}")
            assert _active_element_text(page) in (DISMISS, "Load papers"), (
                "TC-LIVE-UI-02: dismissing a toast left focus on "
                f"{_active_element_text(page)!r}, not a dismiss control or the page heading")
            assert page.locator("[aria-label='Reading paused']").count() == 1, (
                "TC-LIVE-UI-02: Dismiss removed the inline paused status")
            assert page.locator("[aria-label='Reading progress']").count() == 1, (
                "TC-LIVE-UI-02: Dismiss removed the job view")
            if _toasts(page).count() > 0:
                page.get_by_role("button", name=CLEAR).click()
                _wait(page, lambda: _toasts(page).count() == 0, "the send toast to clear")

            # 3. A fresh notification dismissed by keyboard: exactly one leaves the stack,
            # and focus lands on the page heading when no dismiss control remains.
            page.locator("#papers-sheets").set_input_files(str(refused))
            opener = page.get_by_role("button", name=READ)
            _wait(page, opener.is_enabled, "the read action to enable for the refused file")
            opener.click()
            page.get_by_role("dialog").get_by_role("button", name=CONFIRM).click()
            _wait(page, lambda: any("Nothing was changed." in text
                                    for text in _toast_texts(page)),
                  "the refusal's failure toast")
            before = _toast_texts(page)
            assert len(before) == 1, (
                f"TC-LIVE-UI-02: the refused upload raised {len(before)} toasts, not one")
            _toasts(page).first.get_by_role("button", name=DISMISS).focus()
            page.keyboard.press("Enter")
            _wait(page, lambda: _toasts(page).count() == 0, "the dismissed toast to leave")
            assert _active_element_text(page) in (DISMISS, "Load papers"), (
                "TC-LIVE-UI-02: dismissing the last toast left focus on "
                f"{_active_element_text(page)!r}, not a dismiss control or the page heading")
            assert "was not accepted" in spa.main_text(page), (
                "TC-LIVE-UI-02: Dismiss removed the inline warning")

            # 4. Clear with two toasts, a confirmation dialog, the inline warning and the
            # job view open: the stack alone changes. No request, no durable write.
            for _ in range(2):
                page.locator("#papers-sheets").set_input_files(str(refused))
                _wait(page, opener.is_enabled, "the read action to enable")
                opener.click()
                page.get_by_role("dialog").get_by_role("button", name=CONFIRM).click()
            # Two refusals land inside one auto-dismiss window, so both toasts are visible.
            _wait(page, lambda: _toasts(page).count() >= 2,
                  "two refusal toasts to be stacked")
            page.locator("#papers-sheets").set_input_files(str(later))
            _wait(page, opener.is_enabled, "the read action to enable for the later sheet")
            opener.click()
            dialog = page.get_by_role("dialog")
            dialog.wait_for(state="visible")
            after_clear: list[tuple[str, str]] = []
            page.on("request", lambda request: after_clear.append(
                (request.method, request.url)))
            before_store = spa.store_digest(tmp_data_dir)
            page.get_by_role("button", name=CLEAR).click()
            _wait(page, lambda: _toasts(page).count() == 0, "Clear to empty the toast stack")
            page.wait_for_timeout(400)
            assert page.get_by_role("dialog").count() == 1, (
                "TC-LIVE-UI-02: Clear closed the confirmation dialog")
            assert "was not accepted" in spa.main_text(page), (
                "TC-LIVE-UI-02: Clear removed the inline warning")
            assert page.locator("[aria-label='Reading paused']").count() == 1, (
                "TC-LIVE-UI-02: Clear removed the paused status")
            assert page.locator("[aria-label='Reading progress']").count() == 1, (
                "TC-LIVE-UI-02: Clear removed the job view")
            mutations = [(method, url) for method, url in after_clear
                         if method != "GET" or "/api/v1/actions/" in url
                         or "/api/v1/uploads" in url]
            assert mutations == [], (
                f"TC-LIVE-UI-02: Clear made a server request: {mutations!r}")
            assert spa.store_digest(tmp_data_dir) == before_store, (
                "TC-LIVE-UI-02: Clear wrote durable state: "
                f"{spa.changed_tables(before_store, spa.store_digest(tmp_data_dir))!r}")

            # 5. No resurrection for the repeated stable id: the same job pauses again after
            # a Resume, and the explicitly dismissed paused toast does not return. The new
            # success transition (a new id) still appears once the ceiling is raised.
            page.keyboard.press("Escape")
            dialog.wait_for(state="hidden")
            page.get_by_role("button", name=RESUME).click()
            _wait(page, lambda: "3 file(s) read so far" in _paused_status(page),
                  "the same job's third pause")
            page.wait_for_timeout(300)
            assert not any(PAUSED in text for text in _toast_texts(page)), (
                "TC-LIVE-UI-02: the dismissed paused event was raised again by a later "
                f"poll: {_toast_texts(page)!r}")

            # 6. A separate tab has its own transient queue but the same served job view.
            other = page.context.new_page()
            try:
                other.goto(origin + "/#/papers?class=ps9-class")
                spa.wait_for_screen(other)
                _wait(other, lambda: other.locator("[aria-label='Reading paused']").count() == 1,
                      "the paused status in the second tab")
                assert other.locator(".toast").count() == 0, (
                    "TC-LIVE-UI-02: a second tab inherited the first tab's toast stack")
            finally:
                other.close()

            # 7. No overlay intercept at either width: the primary action's own point is
            # still the action, not the toast surface.
            monkeypatch.setenv("HARNESS_READ_COST_CEILING", "10")
            page.get_by_role("button", name=RESUME).click()
            _wait(page, lambda: any("file(s) done" in text for text in _toast_texts(page)),
                  "the resumed job's success toast")
            assert not any(PAUSED in text for text in _toast_texts(page)), (
                "TC-LIVE-UI-02: the cleared paused event reappeared after Resume")
            for width in (375, 1280):
                page.set_viewport_size({"width": width, "height": 720})
                page.wait_for_timeout(100)
                target = page.get_by_role("button", name=READ)
                target.wait_for(state="visible")
                box = target.bounding_box()
                assert box is not None, (
                    f"TC-LIVE-UI-02: the primary action has no box at {width}px")
                covered = page.evaluate(
                    """([x, y]) => {
                      const el = document.elementFromPoint(x, y);
                      return !!(el && el.closest('.toast-host'));
                    }""",
                    [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
                assert not covered, (
                    f"TC-LIVE-UI-02: the toast surface covers the primary action at {width}px")

            # 8. Timers stop on unmount: a running job's follow does not toast after the
            # screen it belonged to is gone.
            page.set_viewport_size({"width": 1280, "height": 720})
            page.get_by_role("button", name=CLEAR).click()
            _wait(page, lambda: _toasts(page).count() == 0, "Clear before the unmount arm")
            world["fake"].hold()
            before_uploads = len([url for url in log.api_requests()
                                  if "/api/v1/uploads" in url])
            page.locator("#papers-sheets").set_input_files(str(later))
            _wait(page, opener.is_enabled, "the read action to enable for the unmount arm")
            opener.click()
            page.get_by_role("dialog").get_by_role("button", name=CONFIRM).click()
            _wait(page, lambda: len([url for url in log.api_requests()
                                     if "/api/v1/uploads" in url]) > before_uploads,
                  "the unmount arm's upload")
            _wait(page, lambda: page.locator("[aria-label='Reading progress']").count() == 1
                  or "sent and queued for reading" in spa.main_text(page),
                  "the unmount arm's upload to be accepted")
            page.goto(origin + "/#/jobs")
            spa.wait_for_screen(page)
            world["fake"].release()
            page.wait_for_timeout(6000)
            assert not any("file(s) done" in text for text in _toast_texts(page)), (
                "TC-LIVE-UI-02: the unmounted screen's follow kept polling and toasted: "
                f"{_toast_texts(page)!r}")
            assert log.foreign_requests() == [], (
                f"TC-LIVE-UI-02: a request left the console's origin: "
                f"{log.foreign_requests()!r}")
    finally:
        world["fake"].release()


@pytest.mark.writtenahead
def test_tc_live_ui_02_auto_dismiss_after_a_dismissal(world, tmp_path):
    """The plan's unfocused-clock arm in its strict sequence: after a toast is dismissed from
    the keyboard, the next notification still auto-dismisses while focus is outside the stack.

    **This is a production defect in #1004's landed surface, kept as a red regression.** The
    host's `focusWithin` state is set by its `onFocus` handler (`ui/src/state/
    StateDisplay.tsx:118`) and cleared only by its `onBlur` handler (`:119-123`); when the
    dismissal removes the focused control, no `focusout` reaches the host, and the restore
    effect (`:93-109`) focuses `main h1` — a focusin outside the host, which never fires its
    `onBlur` either. `focusWithin` therefore stays true forever, every later toast receives
    `paused={focusWithin}` (`:129`), and its five-second timer is dropped (`ToastItem`'s
    effect, `:154-158`). The case fails on the second toast's auto-dismiss, not on a missing
    story.

    The assertion is deliberately not weakened. Because the surface exists but is wrong, the
    red-by-design marker is keyed on the **defect** rather than a providing issue:
    `WRITTEN_AHEAD_BLOCKERS["ToastHost focusWithin reset after keyboard dismissal"]` probes
    the host's removal path for the reset and fires the gate when the fix lands, so the test
    rejoins the fast tier instead of sitting red outside it. The dispatcher surfaces the fix
    issue; this worker does not create one.
    """
    make_class(world["port"], world["roster"])
    origin = f"http://127.0.0.1:{world['port']}"
    refused = tmp_path / "notes.txt"
    refused.write_bytes(b"not a scan")
    with spa.spa_page(origin) as (page, log):
        page.goto(origin + "/#/papers?class=ps9-class")
        spa.wait_for_screen(page)
        opener = page.get_by_role("button", name=READ)
        page.locator("#papers-test").set_input_files(str(refused))
        page.locator("#papers-sheets").set_input_files(str(refused))
        _wait(page, opener.is_enabled, "the read action to enable")

        opener.click()
        page.get_by_role("dialog").get_by_role("button", name=CONFIRM).click()
        _wait(page, lambda: _toasts(page).count() == 1, "the first refusal's toast")
        _toasts(page).first.get_by_role("button", name=DISMISS).focus()
        page.keyboard.press("Enter")
        _wait(page, lambda: _toasts(page).count() == 0, "the first toast to be dismissed")
        assert _active_element_text(page) in (DISMISS, "Load papers"), (
            "TC-LIVE-UI-02: dismissing the first toast left focus on "
            f"{_active_element_text(page)!r}")

        page.locator("#papers-sheets").set_input_files(str(refused))
        _wait(page, opener.is_enabled, "the read action to enable for the second refusal")
        opener.click()
        page.get_by_role("dialog").get_by_role("button", name=CONFIRM).click()
        _wait(page, lambda: _toasts(page).count() == 1, "the second refusal's toast")
        _blur(page)
        _wait(page, lambda: _toasts(page).count() == 0,
              "the second toast to auto-dismiss while focus is outside the stack",
              timeout=10)
        assert log.foreign_requests() == [], (
            f"TC-LIVE-UI-02: a request left the console's origin: "
            f"{log.foreign_requests()!r}")
