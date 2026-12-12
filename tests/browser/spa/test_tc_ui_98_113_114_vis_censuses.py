"""TC-UI-114, TC-UI-113 and TC-UI-98: the Daymark censuses on the VIS world, story T1 (#1080)
of `console_visual_test_plan.md` (§3.7, §3.11).

* **TC-UI-114, the test hooks exist** (FR-UI-101, CT-UI-23). Every delta §4 row resolves to
  exactly one `data-field` element on its view. Every grader level carries `data-grader-level`
  and `data-grader`, and every final level carries `data-final-level`. Their counts equal the
  student read's verdicts and cells. Every route's container declares `data-width`.
  Stripping every hook changes no text in `main`.
* **TC-UI-113, the field inventory, value by value** (CT-CONSOLE-68). Every §4 hook holds a
  value. The Results students table and Amara's page equal both the source read and the hand
  constants of `visual_world`: the Amara case's 88/64/81, the final 58% Low with its basis,
  and "Confirmed by you" after the accept. The **stale-run check** switches to rA1: every
  Results total becomes rA1's, and none of rA2's stays.
* **TC-UI-98, the action census** (FR-UI-98). On every route, with collapsible regions and
  ⋯ menus opened, every control matches a `visual_census.ACTIONS` entry. Every always-shown
  entry is found on its route, and no delta §5.3 not-built control appears.

**No longer written ahead.** The AI decisions route and the confidence hooks landed with
#1072, which resolved the bundle probe; the marker and its `WRITTEN_AHEAD_BLOCKERS` entry are
gone. The cases are still red on the screens whose hook inventory #1077 completes, which is
why they are `browser` + `integration` and outside the fast tier.

Not covered here: the stopped-run, paused-run and PS9 legs of TC-UI-98. `action_census`
takes the states that were shown, but this VIS world shows none of them. The plan's leg for
them comes with the screen story that builds those controls. That story adds a world and a
`states=` argument; the census and inventory need no change.

Markers: `browser` and `integration`. Isolation: the VIS world on a real store behind one
loopback console, with zero egress. The teacher's two actions are applied through the
console's own `review action` before any page opens.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa, visual_census as vc, visual_world as vw
from tests.support.console_redesign_world import _get_json

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": vc.VIEWPORT_HEIGHT}
STUDENT_ROUTE = "/results/students/{submission_id}"


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-census")) as world:
        yield world


def _route_url(origin: str, route: str, world: Any, run: str | None = None) -> str:
    path = vc.concrete(route, world.submissions[vw.AMARA])
    return f"{origin}/#{path}" + (f"?run={run}" if run else "")


def _open(page: Any, origin: str, route: str, world: Any, run: str | None = None) -> None:
    page.goto(_route_url(origin, route, world, run), wait_until="networkidle")
    spa.wait_for_screen(page)


def _student_read(port: int, world: Any, name: str) -> dict[str, Any]:
    return _get_json(port, f"/api/v1/results/student-detail?run_id={world.run_new}"
                           f"&submission_id={world.submissions[name]}")


# --- TC-UI-114 ---------------------------------------------------------------------------------


def test_tc_ui_114_every_hook_exists_once_and_counts_match_the_reads(served):
    world, port = served["world"], served["port"]
    amara = _student_read(port, world, vw.AMARA)
    expected_graders = {STUDENT_ROUTE: sum(len(c["graders"]) for c in amara["criteria"])}
    expected_finals = {STUDENT_ROUTE: len(amara["criteria"])}
    snapshots = []
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, world)
            snapshots.append(vc.snapshot_from(route, page.evaluate(vc.COLLECT_HOOKS_JS)))
    problems = vc.hook_census(snapshots, expected_graders=expected_graders,
                              expected_finals=expected_finals)
    assert not problems, "TC-UI-114:\n  " + "\n  ".join(problems)


@pytest.mark.parametrize("route", ["/results", STUDENT_ROUTE, "/review", "/logs"])
def test_tc_ui_114_stripping_the_hooks_changes_no_text(served, route):
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open(page, served["origin"], route, served["world"])
        hooked = page.evaluate(vc.COLLECT_HOOKS_JS)
        assert hooked["fields"], f"{route}: no data-field hook to strip"
        before = page.locator("main").inner_text()
        page.evaluate(vc.STRIP_HOOKS_JS)
        assert not page.evaluate(vc.COLLECT_HOOKS_JS)["fields"]
        assert page.locator("main").inner_text() == before


# --- TC-UI-113 ---------------------------------------------------------------------------------


def _hook_text(page: Any, hook: str) -> str:
    return page.locator(f'[data-field="{hook}"]').first.inner_text()


def test_tc_ui_113_every_field_hook_holds_a_value(served):
    empty = []
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        for row in vc.FIELDS:
            _open(page, served["origin"], row.route, served["world"])
            locator = page.locator(f'[data-field="{row.hook}"]')
            if locator.count() != 1 or not locator.first.inner_text().strip():
                empty.append(f"{row.route} {row.hook} ({row.view}: {row.value})")
    assert not empty, "§4 rows with no rendered value:\n  " + "\n  ".join(empty)


def _student_row_text(page: Any, name: str) -> str:
    table = page.locator('[data-field="results.students"]')
    row = table.locator("tr, [role=row]").filter(has_text=name)
    assert row.count() == 1, f"one Results row for {name}, found {row.count()}"
    return row.first.inner_text()


def _total_in(text: str) -> int:
    match = re.search(r"\b(\d+)\s*(?:/|of)\s*8\b", text)
    assert match, f"no total out of 8 in {text!r}"
    return int(match.group(1))


def test_tc_ui_113_results_students_equal_the_read_and_the_constants(served):
    world, port = served["world"], served["port"]
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open(page, served["origin"], "/results", world)
        page.get_by_role("tab", name=re.compile(r"^Students")).click()
        for name in vw.PAPERED:
            read = _student_read(port, world, name)
            text = _student_row_text(page, name)
            assert _total_in(text) == int(read["total_points"]) == vw.EXPECTED_TOTALS[name]
            assert read["grade"] == vw.EXPECTED_GRADES[name]
            assert re.search(rf"\b{vw.EXPECTED_GRADES[name]}\b", text, re.IGNORECASE), name
        main = page.locator("main").inner_text()
        for name in vw.ROSTER:
            assert vw.ref_of(name) not in main, f"{name}'s ref is shown instead of the name"


def test_tc_ui_113_amara_confidence_rows_are_the_hand_constants(served):
    case = vw.AMARA_CASE
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open(page, served["origin"], STUDENT_ROUTE, served["world"])
        graders = page.evaluate(
            "() => Array.from(document.querySelectorAll('[data-grader-level]'))"
            ".map(el => [el.getAttribute('data-grader-level'), el.innerText])")
        trio = [(level, int(re.search(r"(\d+)%", text).group(1)))
                for level, text in graders if re.search(r"\d+%", text)]
        expected = list(zip(case["grader_levels"], case["grader_confidence_pct"]))
        assert any(trio[i:i + 3] == expected for i in range(len(trio))), trio
        finals = page.locator("[data-final-level]").filter(
            has_text=f"{case['final_confidence_pct']}%")
        assert finals.count() == 1
        final_text = finals.first.inner_text()
        assert case["final_band_word"] in final_text
        criterion = page.locator('[data-field="student.criteria"]').inner_text()
        assert case["basis"] in criterion
        assert case["after_accept"] in criterion


def test_tc_ui_113_stale_run_switch_shows_only_ra1_values(served):
    world = served["world"]
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open(page, served["origin"], "/results", world, run=world.run_old)
        page.get_by_role("tab", name=re.compile(r"^Students")).click()
        for name in vw.PAPERED:
            text = _student_row_text(page, name)
            total = _total_in(text)
            assert total == vw.EXPECTED_OLD_TOTALS[name], f"{name}: {total} after the switch"
            assert total != vw.EXPECTED_TOTALS[name]
        main = page.locator("main").inner_text()
        assert vw.AMARA_CASE["basis"] not in main


# --- TC-UI-98 ----------------------------------------------------------------------------------


def _collect(page: Any, route: str) -> list[vc.Control]:
    page.evaluate(vc.EXPAND_ALL_JS)
    raw = list(page.evaluate(vc.COLLECT_CONTROLS_JS, vc.CONTROL_SELECTOR))
    menus = page.locator("main [aria-haspopup]:visible, header [aria-haspopup]:visible")
    for index in range(menus.count()):
        menus.nth(index).click()
        raw += page.evaluate(vc.COLLECT_CONTROLS_JS, "[role=menu] [role=menuitem]")
        page.keyboard.press("Escape")
    seen = {(c["role"], c["name"]) for c in raw}
    return [vc.Control(route, role, name) for role, name in sorted(seen)]


def test_tc_ui_98_every_control_is_listed_and_every_entry_is_found(served):
    found: list[vc.Control] = []
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            found += _collect(page, route)
    report = vc.action_census(found, walked=vc.ROUTES, states=("vis",))
    assert report.clean, "TC-UI-98:\n" + report.describe()
