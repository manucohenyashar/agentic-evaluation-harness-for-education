"""TC-UI-88 — Results, the Students and Downloads tabs (`console_visual_test_plan.md` §3.5,
FR-UI-91; T14, #1093).

**Students.** The DataTable's columns are Student, Total, Grade, **Lowest confidence**, one
per question (Q1…Qn) and Flags (the trailing ⋯ Actions column is the row menu, not a data
column). Every sortable column, clicked, marks its header `aria-sort` and orders the rows by
that column's served value — both directions (the second click). The three filter controls
sit in one row (one `offsetTop`). Each question cell is coloured on the `lv*` scale of its
own share of the question's points, compared with the token table. A flag in the read is a
badge in the row (VI-211).

**Downloads.** The groups Marks (Excel, CSV), Confidence (CSV), Reports and Backup — "Test"
is the extra group the rebuild keeps for the on-screen test — and `#export-revision` is a
`select` whose option values are exactly the served `export_revisions`. The **Review
window** is reachable from the ⋯ "Grading settings" menu.

**Oracles.** The sort orders are computed from the read with the screen's own column
table (`_SORT_VALUES`), and the hand constants below pin the VIS world's four rows: totals
7 / 5 / 3 / 8, the flags Low confidence / Low confidence / Low confidence + Not final yet /
Not final yet, the lowest confidences 58% / 60% / 60% / 75%. Colours come from
`tokens.json`, the project's colour oracle. `export_revisions` is `[1, 2]` by hand.

**World.** `visual_world.serve_vis_world` (rA2 after the teacher's actions), unchanged.

**Written ahead: no** — the Results rebuild (#1074) is merged.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa, visual_census as vc, visual_screens as vs, visual_world as vw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1440, "height": 900}

#: The hand constants for rA2 after the teacher's actions (§2.4, `EXPECTED_TOTALS` and the
#: lines' flags): each student's total, lowest confidence and the flag labels on the row.
EXPECTED_ROWS = {
    vw.AMARA: (7, "58%", ("Low confidence",)),
    vw.INES: (5, "60%", ("Low confidence",)),
    vw.JONAS: (3, "60%", ("Low confidence", "Not final yet")),
    vw.KEIKO: (8, "75%", ("Not final yet",)),
}
EXPECTED_REVISIONS = [1, 2]
FLAG_LABELS = {"second_opinion": "Second opinion", "low_confidence": "Low confidence",
               "not_final": "Not final yet"}


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-students")) as world:
        yield world


def _names(page: Any) -> list[str]:
    return page.locator("tr.result-student .student-cell a").all_inner_texts()


def _lowest_confidence(student: dict[str, Any]) -> float | None:
    """The student's lowest visible final confidence (`lowestConfidence` in Results.tsx)."""
    values = [line["confidence"] for line in student["criteria"]
              if line.get("hidden_until_blind") is not True and line.get("confidence") is not None]
    return min(values) if values else None


def _sort_value(student: dict[str, Any], column: str) -> Any:
    """The screen's own `sortValue` for one column (`Results.tsx`'s column table)."""
    if column == "Student":
        return student["full_name"].lower()
    if column == "Total":
        return -1 if student.get("total_points") is None else student["total_points"]
    if column == "Grade":
        return "" if student.get("hidden_until_blind") is True else student.get("grade") or ""
    if column == "Lowest confidence":
        lowest = _lowest_confidence(student)
        return 2 if lowest is None else lowest
    question = next(q for q in student["questions"] if q["label"] == column)
    if question.get("hidden_until_blind") is True:
        return -1
    return -1 if question.get("points_awarded") is None else question["points_awarded"]


def _expected_order(doc: dict[str, Any], column: str, direction: int) -> list[str]:
    rows = list(doc["students"])
    # A stable sort, as JS's Array.prototype.sort is.
    rows.sort(key=lambda student: _sort_value(student, column), reverse=direction < 0)
    return [student["full_name"] for student in rows]


def _rgb(name: str) -> str:
    r, g, b = vc.colour_tokens()[name]
    return f"rgb({r}, {g}, {b})"


def test_tc_ui_88_results_students_and_downloads(served):
    world, port = served["world"], served["port"]
    doc = vs.results(port, world)
    question_labels = [question["label"] for question in doc["students"][0]["questions"]]
    assert all([question["label"] for question in student["questions"]] == question_labels
               for student in doc["students"])

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        assert vs.open_route(page, served["origin"], "/results") == "Results"
        page.get_by_role("tab", name="Students").click()
        page.locator("tr.result-student").first.wait_for()

        # 1. The columns.
        headers = page.locator("table.data-table thead th[scope=col]").all_inner_texts()
        assert headers == ["Student", "Total", "Grade", "Lowest confidence",
                           *question_labels, "Flags", "Actions"], headers
        assert question_labels == ["Q1", "Q2", "Q3"], question_labels

        # 2. Each sortable column: aria-sort, then the rows in that column's order, twice.
        sortable = ["Student", "Total", "Grade", "Lowest confidence", *question_labels]
        page_students = vs.students_by_name(doc)
        for column in sortable:
            header = page.locator("table.data-table thead th[scope=col]").filter(
                has_text=column).first
            button = header.get_by_role("button")
            if not button.count():
                pytest.fail(f"{column} is not sortable (no sort button in its header)")
            button.click()
            assert header.get_attribute("aria-sort") == "ascending", column
            assert _names(page) == _expected_order(doc, column, 1), f"{column}, ascending"
            others = page.locator(
                "table.data-table thead th[scope=col][aria-sort]").all_inner_texts()
            assert others == [column], f"{others} carry aria-sort with {column} sorted"
            button.click()
            assert header.get_attribute("aria-sort") == "descending", column
            assert _names(page) == _expected_order(doc, column, -1), f"{column}, descending"
        assert set(page_students) == set(vw.PAPERED)

        # 3. The filters sit in one row: every control has the same offsetTop.
        tops = page.locator(".results-filters input, .results-filters select").evaluate_all(
            "els => els.map(e => e.offsetTop)")
        assert len(tops) == 3, tops
        assert len(set(tops)) == 1, f"the filter controls are on different rows: {tops}"

        # 4. Q cells on the lv* scale of their own share; flags as badges (VI-211).
        cells = page.locator("tr.result-student .question-cell")
        assert cells.count() == len(doc["students"]) * len(question_labels)
        for student in doc["students"]:
            row = page.locator("tr.result-student").filter(has_text=student["full_name"]).first
            assert row.count() == 1, student["full_name"]
            for question in student["questions"]:
                cell = row.locator(f'td[data-label="{question["label"]}"] .question-cell')
                assert cell.count() == 1, (student["full_name"], question["label"])
                awarded = question["points_awarded"]
                share = 0 if awarded is None or not question["points_max"] \
                    else awarded / question["points_max"]
                level = 0 if awarded is None else max(0, min(3, math.floor(share * 3 + 0.5)))
                classes = (cell.get_attribute("class") or "").split()
                assert f"lv-cell-{level}" in classes, (
                    f"{student['full_name']} {question['label']}: {classes}, "
                    f"expected lv-cell-{level}")
                background = cell.evaluate("e => getComputedStyle(e).backgroundColor")
                assert background == _rgb(f"lv{level}Bg"), (
                    f"{student['full_name']} {question['label']}: {background} is not the "
                    f"lv{level} token")
                colour = cell.evaluate("e => getComputedStyle(e).color")
                assert colour == _rgb(f"lv{level}Ink"), (
                    f"{student['full_name']} {question['label']}: {colour} is not the "
                    f"lv{level} ink token")
            # Flags: exactly the read's flags, as badges.
            served_flags = sorted({FLAG_LABELS.get(line["flag"], "Flagged")
                                   for line in student["criteria"]
                                   if line.get("hidden_until_blind") is not True
                                   and line.get("flag") is not None})
            badges = sorted(row.locator(".flag-cell .pill").all_inner_texts())
            assert badges == served_flags, (student["full_name"], badges, served_flags)

        # 5. The hand constants for this world's four rows.
        for name, (total, lowest, flags) in EXPECTED_ROWS.items():
            row = page.locator("tr.result-student").filter(has_text=name).first
            assert row.locator(".total-grade").inner_text().split()[0] == str(total), name
            assert row.locator(".lowest-confidence .conf-t").first.inner_text().startswith(lowest), name
            assert tuple(sorted(badge.strip() for badge in
                                row.locator(".flag-cell .pill").all_inner_texts())) == flags, name

        # 6. Downloads: the groups, the versions select, the Review window menu.
        page.get_by_role("tab", name="Downloads").click()
        downloads = page.locator(".downloads")
        downloads.wait_for()
        groups = {title: downloads.locator(".kit-card").filter(
            has=page.get_by_role("heading", name=title, exact=True)) for title in
            ("Marks", "Confidence", "Reports", "Backup")}
        for title, group in groups.items():
            assert group.count() == 1, f"no {title!r} group in Downloads"
        marks = groups["Marks"]
        assert marks.get_by_role("link", name="Marks spreadsheet (Excel)").count() == 1
        csv_link = marks.get_by_role("link", name="Marks file (CSV)")
        assert csv_link.count() == 1
        assert groups["Confidence"].get_by_role(
            "link", name="Grades with confidence (CSV)").count() == 1
        assert groups["Backup"].get_by_role("link", name="Backup of the test").count() == 1
        assert doc["export_revisions"] == EXPECTED_REVISIONS
        revision = page.locator("#export-revision")
        assert revision.count() == 1
        assert revision.evaluate("e => e.tagName") == "SELECT", (
            "#export-revision is not a select")
        options = revision.evaluate("e => Array.from(e.options).map(o => Number(o.value))")
        assert options == EXPECTED_REVISIONS, options
        # The CSV link follows the chosen version (the read's own revisions).
        revision.select_option("2")
        assert "revision=2" in (csv_link.get_attribute("href") or ""), (
            csv_link.get_attribute("href"))

        # The Review window, reachable from the ⋯ "Grading settings" menu.
        settings_menu = page.get_by_role("button", name="Grading settings")
        assert settings_menu.count() == 1, "no ⋯ Grading settings menu on Results"
        settings_menu.click()
        window = page.get_by_role("menuitem", name="Review window")
        assert window.count() == 1, "the Grading settings menu holds no Review window item"
        window.click()
        panel = page.locator("section.results-settings")
        panel.wait_for()
        assert panel.get_by_role("heading", name="Grading settings").count() == 1
        assert panel.get_by_role("heading", name="Review window").count() == 1
        assert panel.locator("#review-hours").count() == 1
        assert not log.foreign_requests(), log.foreign_requests()
