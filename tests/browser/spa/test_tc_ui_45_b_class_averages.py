"""Validity T12 (issue #909): TC-UI-45 (b), CT-CONSOLE-56 r2.

While a draw is open no teacher-facing read returns a drawn line's points, and a class figure
must not give them away either: on the ENG7 world every student's C_Q2 (Q2's only line) is
drawn, so "Q2: 4 of 4 full" would name each drawn cell's level.

The oracle: the Results overview's success metrics show no row for a grading line whose every
cell is drawn, and where a line keeps one undrawn cell its counts cover that cell alone.
"""

from __future__ import annotations

import pytest

from tests.support import spa
from tests.support.eng7_browser import VIEWPORT, assert_clean, eng7_browser, open_draw

pytestmark = [pytest.mark.browser, pytest.mark.integration]


def test_tc_ui_45_b_question_averages_reveal_no_drawn_points(tmp_path, monkeypatch):
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        open_draw(world)
        drawn = world.drawn()
        cells = world.cells()
        undrawn: dict[str, int] = {}
        for cell in cells:
            undrawn[cell[1]] = undrawn.get(cell[1], 0) + (cell not in drawn)
        assert sorted(undrawn.values()) == [0] * (len(undrawn) - 1) + [1], (
            f"fixture: undrawn cells per line {undrawn}")
        world.open(page, "/results")
        rows = page.locator("li.success-row")
        rows.first.wait_for()
        shown = {rows.nth(index).get_attribute("data-criterion"): sum(
            int(count) for count in rows.nth(index).locator("[data-count]").evaluate_all(
                "nodes => nodes.map(node => node.dataset.count)"))
            for index in range(rows.count())}
        assert shown == {line: count for line, count in undrawn.items() if count}, (
            "Results' success metrics count drawn lines while the draw is open "
            f"(CT-CONSOLE-56 r2): shown {shown}, undrawn {undrawn}")
        assert_clean(page, log)
