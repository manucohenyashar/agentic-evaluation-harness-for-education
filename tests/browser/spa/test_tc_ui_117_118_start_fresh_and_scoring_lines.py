"""`TC-UI-117` — a teacher with an unfinished draft can continue it or start fresh, from the
New test menu, the drafting result and the review screen. `TC-UI-118` — before approving, a
question marked on several rubrics shows each one's levels on a line of its own.

Real console, real store, the ENG7 draft (its Q1 is marked on two aspects); no model call.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.browser.spa.test_tc_ui_28_30_authoring_approve_switcher import (
    VIEWPORT,
    _review_console,
)
from tests.support import spa
from tests.support.clarity_world import write_eng7_draft

pytestmark = [pytest.mark.browser, pytest.mark.integration]


def _choose_from_documents(page: Any, origin: str) -> None:
    page.goto(origin + "/#/package")
    while page.locator(".toast button").count():  # a notification can lie over the menu
        page.locator(".toast button").first.click()
    page.get_by_role("button", name="New test").click()
    page.get_by_role("menuitem", name="From documents").click()


def _expect_clean_chooser(page: Any) -> None:
    page.get_by_role("button", name="Make Draft").wait_for()
    assert page.url.split("?")[0].endswith("#/package/author")
    assert page.locator("section[aria-label='An existing draft']").count() == 0
    assert page.locator("section.report-view").count() == 0
    assert page.locator(".upload-file").count() == 0


def test_tc_ui_117_an_unfinished_draft_is_continued_or_discarded(
        tmp_path, network_guard, monkeypatch):
    folder = tmp_path / "data" / "authoring"
    with _review_console(tmp_path, network_guard, monkeypatch) as box:
        draft = folder / "ENG7-READ-01.package.draft.toml"
        # The job that made the draft has succeeded: the state the drafting result shows in.
        jobs = box["server"].app._jobs
        jobs.register(job_id="authoring-ui117", kind="authoring_draft",
                      started_at="2026-12-19T10:00:00Z")
        jobs.finish("authoring-ui117", state="succeeded", finished_at="2026-12-19T10:01:00Z")
        with spa.spa_page(box["origin"], viewport=VIEWPORT) as (page, log):
            dialog = page.locator("[role='dialog']")

            # New test: the unfinished draft is named; Cancel and Continue keep it.
            _choose_from_documents(page, box["origin"])
            dialog.wait_for()
            text = dialog.inner_text()
            assert "You have an unfinished draft" in text and "ENG7-READ-01" in text
            assert "cannot be undone" in text
            dialog.get_by_role("button", name="Cancel").click()
            _choose_from_documents(page, box["origin"])
            dialog.get_by_role("button", name="Continue ENG7-READ-01").click()
            page.get_by_role("heading", name="Before you approve", exact=True).wait_for()
            assert draft.is_file()

            # Start fresh from the menu.
            _choose_from_documents(page, box["origin"])
            dialog.get_by_role("button", name="Start fresh").click()
            _expect_clean_chooser(page)
            assert not draft.exists()

            # ... from the drafting result, which the bare address opens on.
            write_eng7_draft(folder, {})
            page.goto(box["origin"] + "/#/package")
            page.goto(box["origin"] + "/#/package/author")
            page.locator("section.report-view").wait_for()
            page.get_by_role("button", name="Start fresh").click()
            dialog.get_by_role("button", name="Start fresh").click()
            _expect_clean_chooser(page)
            assert not draft.exists()

            # ... and from the review screen, where re-drafting opens the file chooser.
            write_eng7_draft(folder, {})
            page.goto(box["origin"] + "/#/package/review")
            page.get_by_role("button", name="Re-draft from my documents").click()
            page.get_by_role("button", name="Make Draft").wait_for()
            page.goto(box["origin"] + "/#/package/review")
            page.get_by_role("button", name="Start fresh").click()
            dialog.get_by_role("button", name="Start fresh").click()
            _expect_clean_chooser(page)
            assert not draft.exists()

            # Nothing unfinished: no question is asked.
            _choose_from_documents(page, box["origin"])
            _expect_clean_chooser(page)
            assert log.foreign_requests() == []


def test_tc_ui_118_each_rubric_of_a_question_has_its_own_line(
        tmp_path, network_guard, monkeypatch):
    with _review_console(tmp_path, network_guard, monkeypatch) as box:
        with spa.spa_page(box["origin"], viewport=VIEWPORT) as (page, _log):
            page.goto(box["origin"] + "/#/package/review")
            page.locator(".summary-scoring li").first.wait_for()
            shown = page.locator(".summary-scoring li").all_inner_texts()
            lines = [line.strip() for line in shown[0].splitlines() if line.strip()]
            assert lines[0] == "Q1." and len(lines) == 3, shown[0]
            assert lines[1].endswith(";") and not lines[2].endswith(";"), shown[0]
            assert all("(" in line for line in lines[1:]), shown[0]
            single = [text for text in shown[1:] if len(text.strip().splitlines()) == 1]
            assert single, f"no single-rubric question stayed on one line: {shown[1:]}"
