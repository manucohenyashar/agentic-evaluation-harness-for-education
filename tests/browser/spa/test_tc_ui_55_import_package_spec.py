"""`TC-UI-55` (FR-CONSOLE-105) — **import a test file from another teacher**.

Teachers exchange the package spec — the `.package.toml` `aeh package export` writes, e.g.
`docs/live-tests/config/eng7-read-01.package.toml`. Before this case the Package screen's
import accepted only `.aehpkg` backups and refused a spec with "build it with
`aeh package build`", sending the teacher to a terminal. The console now builds and publishes
the spec through M-PKG's own build door.

**World.** An empty data folder and the shipped English spec, imported through the real
Package screen: the file input, its confirmation dialog, and the console's own
`export/import package` control. Nothing is seeded, so the test on screen can only have come
from the upload.

**Written ahead: no.**

Browser tier (E6), 1280x720; a real console on a loopback socket, the real Playwright
browser, the committed bundle.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.support import spa
from tests.support.validity_browser import VIEWPORT, assert_clean

pytestmark = [pytest.mark.browser, pytest.mark.integration]

REPO = Path(__file__).resolve().parents[3]
SAMPLE_SPEC = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.package.toml"


def _dialog(page: Any) -> Any:
    return page.get_by_role("dialog").or_(page.get_by_role("alertdialog"))


def test_tc_ui_55_a_package_toml_imports_as_a_readable_published_test(tmp_path, monkeypatch):
    """Upload the shipped `.package.toml` from **Set up a test package**, confirm, and read the
    published test's questions and rubrics — the whole path a teacher takes with no terminal."""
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

                page.locator("#import-backup").set_input_files(str(SAMPLE_SPEC))
                page.get_by_role("button", name="Import the test").click()
                confirm = _dialog(page)
                confirm.wait_for()
                confirm.get_by_role("button", name="Import").click()

                # The confirmation's own promise, in the screen's words for a test file.
                link = page.get_by_role("link", name="See the questions and rubrics")
                link.first.wait_for(timeout=20000)
                link.first.click()

                assert spa.wait_for_screen(page) == "The test and its rubrics"
                text = page.locator("main").inner_text()
                assert "ENG7-READ-01 version 1" in text
                assert "approved by Manu" in text
                assert "8 points in total" in text
                # The rebuilt Test & rubrics names a question from its place and never shows
                # the criterion id (CLR-ID); its levels render name and points on separate
                # lines, not the old "Full (3 point(s))".
                assert "Why does Tomas keep the lamp burning" in text
                assert "C_Q2" not in text
                assert "Full\n3 points" in text
                assert "levels taken from the teacher's own words" in text
                assert "at least 6 of 8" in text

                assert_clean(page, log)
        finally:
            server.terminate()
    finally:
        store.close()
