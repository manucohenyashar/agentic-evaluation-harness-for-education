"""`TC-UI-54` (FR-CONSOLE-104, FR-UI-61) — **Test & rubrics**: the loaded test, readable in
the console.

The live-test procedure's Route B imports a test from its `.aehpkg` backup. Before this
case the console listed the imported test and offered its PDF, but nothing on screen showed
its questions or the rubrics a run grades with — an imported package has no draft for the
review screen to read. The teacher must be able to check the test at any time.

**World.** An empty data folder and the shipped English backup
(`docs/live-tests/config/eng7-read-01.aehpkg`), imported through the real Route B path: the
Package screen's file input, its confirmation dialog, and the console's own
`export/import package` control. No package is seeded, so the test on screen can only have
come from the import.

**Written ahead: no.**

Browser tier (E6), 1280x720; a real console on a loopback socket, the real Playwright
browser, the committed bundle.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.support import spa
from tests.support.validity_browser import VIEWPORT, assert_clean

pytestmark = [pytest.mark.browser, pytest.mark.integration]

REPO = Path(__file__).resolve().parents[3]
SAMPLE_BACKUP = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.aehpkg"
PACKAGE = "ENG7-READ-01"


def _dialog(page: Any) -> Any:
    return page.get_by_role("dialog").or_(page.get_by_role("alertdialog"))


def test_tc_ui_54_an_imported_tests_questions_and_rubrics_are_readable(
        tmp_path, monkeypatch):
    """Import the shipped backup through the Package screen, follow the test's new
    **See the questions and rubrics** link, and read the questions, every rubric id and
    the grade policy on screen."""
    from aeh.console import serve_console
    from aeh.store import open_store

    store = open_store(tmp_path / "data")
    try:
        for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
            monkeypatch.delenv(name, raising=False)
        server = serve_console(store=store)
        origin = f"http://127.0.0.1:{server.socket.getsockname()[1]}"
        try:
            with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
                page.goto(f"{origin}/#/package")
                assert spa.wait_for_screen(page) == "Set up a test package"

                # Route B, driven as the teacher drives it.
                page.locator("#import-backup").set_input_files(str(SAMPLE_BACKUP))
                page.get_by_role("button", name="Import the test").click()
                confirm = _dialog(page)
                confirm.wait_for()
                confirm.get_by_role("button", name="Import").click()

                link = page.get_by_role("link", name="See the questions and rubrics")
                link.first.wait_for(timeout=20000)
                link.first.click()

                assert spa.wait_for_screen(page) == "The test and its rubrics"
                main = page.locator("main")
                text = main.inner_text()
                assert "ENG7-READ-01 version 1" in text
                assert "approved by Manu" in text
                assert "8 points in total" in text

                # The questions, as the paper words them.
                assert "Who is the main character" in text
                assert "Why does Tomas keep the lamp burning" in text
                assert "how Tomas changes" in text

                # Every rubric is named from its place in the question — never its id
                # (FR-UI-81, CLR-ID; the #1063 rebuild): "Question 1, part 1", the
                # composite "Question 1, whole question", then the single-line questions.
                # Read from the rubric notes, so an ordinary question heading cannot
                # satisfy a rubric's name.
                names = sorted(
                    " ".join(text.split())
                    for text in page.locator(".rubric-notes .step-name").all_inner_texts())
                assert names == sorted([
                    "Question 1, part 1", "Question 1, part 2",
                    "Question 1, whole question", "Question 2", "Question 3",
                ]), names
                assert not re.search(r"C_Q\d", text), (
                    "a criterion id is rendered as text: "
                    f"{re.findall(r'C_Q\\d\\w*', text)}")

                # The levels, their points and their descriptions.
                for level in ("absent", "present", "Limited", "Adequate", "Full",
                              "Retell", "Evidenced"):
                    assert level in text, f"the level {level!r} is not on screen"
                assert "Gives a sensible reason but with no evidence from the passage." \
                    in text, "a level's description is not on screen"

                # The composite and the grade policy.
                assert "Marked through its parts" in text
                for kind in ("Points up to a maximum", "Levels", "Teacher's own words"):
                    assert f"Rubric type: {kind}" in text, kind
                assert "Sum of criterion points" in text
                assert "at least 6 of 8" in text

                assert_clean(page, log)
        finally:
            server.terminate()
    finally:
        store.close()
