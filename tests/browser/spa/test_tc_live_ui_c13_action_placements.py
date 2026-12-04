"""`TC-LIVE-UI-C-13` / CT-UI-13 — one action, one logical operation (FR-UI-55/56).

Test plan §4.8.1.4's clause row: *"For every equivalent rendered placement, invoke mouse and
keyboard, assert shared validation/confirmation and exactly one logical dispatch under
pending. Red if isolated handler submits or does nothing."* Rung 3 (the packaged SPA over a
real loopback console and store), priority P1.

The rendered placement under test is the Papers read action. Its one form owner is reached
two ways — the **Read the papers** button by pointer and the same submit control by keyboard
— and both must open the same single confirmation with the same validation gate. Confirming
dispatches the selected files as **one** upload batch: two synchronous activations of **Read
them** must not start a second batch, which the request log shows as more than one POST per
file or more than one `operation_key` across the batch.

**Written ahead of implementation: no, despite the issue's stale flag.** The issue says
"yes", but #1003 (equivalent wizard actions to one operation) merged on main as
`f7d7e5ec`; this case tests that shipped guard and is expected green and unmarked. The
written-ahead marker here would be a false blocker and would fail
`tests/unit/harness/test_harness.py`, which requires every blocker to still be unresolved.

Isolation: the sample physics package built through `aeh package build`, a class made
through the console's own roster control, and the pages answered by the in-process
stand-in provider (`tests/support/reading_world.py`). Zero egress: the browser's own
request log is the oracle.
"""

from __future__ import annotations

import time
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.support import spa
from tests.support.reading_world import make_class, reading_world

pytestmark = [pytest.mark.browser, pytest.mark.integration]

#: The read action's two labels: the opener on Papers and the confirmation's confirm.
OPENER = "Read the papers"
CONFIRM = "Read them"


def _wait(page, predicate, what: str, timeout: float = 30.0) -> None:
    """Poll a page fact, pumping Playwright's event loop: the request log's callbacks only
    run inside a Playwright call, so a bare `time.sleep` would never see an upload."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(f"TC-LIVE-UI-C-13: gave up waiting for {what}")
        page.wait_for_timeout(100)


def _upload_posts(log: spa.SpaLog) -> list[str]:
    return [url for url in log.api_requests() if "/api/v1/uploads" in url]


def _operation_keys(posts: list[str]) -> set[str]:
    return {parse_qs(urlsplit(url).query).get("operation_key", [""])[0] for url in posts}


@pytest.fixture
def world(tmp_data_dir, monkeypatch, capsys, network_guard):
    """The sample physics reading world, served over a real loopback console."""
    yield from reading_world(tmp_data_dir, monkeypatch, capsys, network_guard)


def test_tc_live_ui_c13_one_action_one_dispatch(world, tmp_path):
    make_class(world["port"], world["roster"])
    paper = tmp_path / "01-test-paper.pdf"
    paper.write_bytes(world["paper"])
    stem, data = next(iter(world["sheets"].items()))
    sheet = tmp_path / f"{stem}.pdf"
    sheet.write_bytes(data)

    origin = f"http://127.0.0.1:{world['port']}"
    with spa.spa_page(origin) as (page, log):
        page.goto(origin + "/#/papers?class=ps9-class")
        spa.wait_for_screen(page)
        opener = page.get_by_role("button", name=OPENER)
        opener.wait_for(state="visible")
        _wait(page, lambda: page.locator("#papers-test").count() > 0,
              "the Papers form's file inputs")

        # Shared validation: with nothing chosen the one form owner is disabled and says the
        # first thing missing; choosing the files enables that same owner.
        assert opener.is_disabled(), (
            "TC-LIVE-UI-C-13: the read action is enabled with no files chosen")
        assert "Choose the test paper first." in spa.main_text(page), (
            "TC-LIVE-UI-C-13: the disabled read action names no reason")
        page.locator("#papers-test").set_input_files(str(paper))
        page.locator("#papers-sheets").set_input_files(str(sheet))
        _wait(page, opener.is_enabled, "the read action to enable once its files are chosen")

        # Mouse placement: exactly one confirmation opens, and opening it sends nothing.
        opener.click()
        dialog = page.get_by_role("dialog")
        dialog.wait_for(state="visible")
        assert page.get_by_role("dialog").count() == 1, (
            "TC-LIVE-UI-C-13: the pointer activation opened more than one confirmation")
        assert _upload_posts(log) == [], (
            "TC-LIVE-UI-C-13: opening the confirmation sent the files before confirmation")

        # A second activation of the same opener while its confirmation is open does not
        # open another dialog and still sends nothing (the shared guard, FR-UI-55).
        handle = opener.element_handle()
        assert handle is not None
        page.evaluate("(b) => { b.click(); b.click(); }", handle)
        page.wait_for_timeout(200)
        assert page.get_by_role("dialog").count() == 1, (
            "TC-LIVE-UI-C-13: a second opener activation opened a second confirmation")
        assert _upload_posts(log) == [], (
            "TC-LIVE-UI-C-13: a second opener activation sent the files")

        # Esc closes the confirmation and sends nothing (the shared keyboard path).
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        assert _upload_posts(log) == [], (
            "TC-LIVE-UI-C-13: Esc closed the confirmation but sent the files")

        # Keyboard placement: the same submit control, activated by Enter, opens the same one
        # confirmation.
        opener.focus()
        page.keyboard.press("Enter")
        dialog.wait_for(state="visible")
        assert page.get_by_role("dialog").count() == 1, (
            "TC-LIVE-UI-C-13: the keyboard activation opened more than one confirmation")

        # Exactly one logical dispatch under pending: two synchronous activations of the
        # confirm start one batch. One POST per selected file, and every file carries the
        # same operation key — a second batch would double the POSTs or change the key.
        confirm = dialog.get_by_role("button", name=CONFIRM)
        confirm.wait_for(state="visible")
        confirm.dblclick()
        _wait(page, lambda: len(_upload_posts(log)) >= 2, "the confirmed files to be sent")
        page.wait_for_timeout(500)  # a second batch would land in this window

        posts = _upload_posts(log)
        assert len(posts) == 2, (
            "TC-LIVE-UI-C-13: two confirm activations dispatched "
            f"{len(posts)} uploads for two files; exactly one batch was expected:\n  "
            + "\n  ".join(posts))
        keys = _operation_keys(posts)
        assert keys == {next(iter(keys))} and "" not in keys, (
            "TC-LIVE-UI-C-13: the files of one confirmation carry different operation "
            f"keys {keys!r}; the second activation started a second batch")
        assert log.foreign_requests() == [], (
            f"TC-LIVE-UI-C-13: a request left the console's origin: "
            f"{log.foreign_requests()!r}")
