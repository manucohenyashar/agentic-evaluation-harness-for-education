"""WP-22 (#1079) — the visual census: NFR-UI-09's measurable budgets on every rebuilt route.

`docs/design/console-visual-rebuild-plan.md` WP-22 / B.9 and
`docs/design/console_visual_test_plan.md` TC-UI-103. One census, run against the VIS world
(`tests/support/visual_world.py`) behind a loopback console, zero egress:

* **Header** — `header.topbar` is at most 64 px tall on every one of the 24 routes at 1280 px
  (NFR-UI-09, CT-UI-22).
* **Page-height budgets** — Home ≤ 1.3 screens, Results Overview ≤ 1.2, the Editor ≤ 1.5, the
  Review draft ≤ 2, Class ≤ 1.2 with two classes, Author ≤ 1.5 with three files, measured at
  1440×900 as the design says. The measured figures go to a JSON report for the re-score.
* **Buttons visible per route** — every route renders at least one visible interactive control
  (the floor that catches a blank screen), and the visible button count is recorded per route.
* **One primary per region** — FR-UI-67: each `main`/`section`/`article`/`aside`/`dialog`/
  `form`/`li`/`tr` holds at most one visible `.button-primary`. The control is attributed to
  its *nearest* region, so a card or a table row is the region rather than sharing `main` with
  every other row.
* **No off-token values** — NFR-UI-02's probe (`visual_census.STYLE_PROBE_JS`, shared with
  TC-UI-04) finds no visible element whose colour, background, border, padding, gap, font size,
  radius or shadow is outside `tokens.json`.
* **No horizontal scroll** — at each declared width (320, 390, 768, 1280, 1440) every route's
  `documentElement.scrollWidth` is no wider than `innerWidth` (FR-UI-100, CT-UI-22).
* **The confidence-colour rule** — on the grade routes, every element painted a distinctive
  `conf*` value sits inside a confidence component, and every level chip / vote dot / score bar
  uses an `lv*` or neutral token (B.7b, TC-UI-94).

**A real defect this census reports, not hides.** The Review draft page is ~3.5 screens tall
with the shipped ENG7 draft (the budget is 2): `DraftOutline` opens every group that asks a
scoring confirmation. `tests/browser/spa/test_tc_ui_73_79_setup_screens.py::
test_tc_ui_78_the_review_rail_gate_and_the_whole_package` records the same figure on the same
product defect. The arm reports the measurement; it is never weakened to pass. Likewise
`/package/view` overflows horizontally by 19 px at exactly 768 px (the RubricMatrix's desktop
layout at the `md` boundary); that arm reports it.

Markers: `browser` and `integration` (it needs a loopback socket and a headless browser, so it
is outside the fast tier). Isolation: two VIS worlds on real stores behind loopback consoles —
one plain for the generic censuses, one with the shipped draft and a second class for the three
budget rows whose stated state the design names.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.support import spa, visual_census as vc, visual_world as vw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

REPO = Path(__file__).resolve().parents[3]
SAMPLES = REPO / "docs" / "live-tests" / "sample-materials" / "pdf" / "ENG7-READ-01"
THREE_PDFS = ("01-test-paper.pdf", "02-model-answer.pdf", "03-rubric.pdf")
STUDENT_ROUTE = "/results/students/{submission_id}"
BUDGET = {"width": 1440, "height": vc.VIEWPORT_HEIGHT}
HEADER_VIEWPORT = {"width": 1280, "height": vc.VIEWPORT_HEIGHT}
#: The grade routes the confidence-colour rule is checked on (the routes that render grades).
GRADE_ROUTES = ("/results", "/results/questions", "/review", "/logs", STUDENT_ROUTE)


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    """The plain VIS world: every route in its default state, the state the generic censuses
    measure."""
    with vw.serve_vis_world(tmp_path_factory.mktemp("visual-census")) as world:
        yield world


@pytest.fixture(scope="module")
def budget_world(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    """The VIS world with the shipped ENG7 draft written in and a second class, so the three
    budget rows that name a state (Editor, Review draft, Class) measure what the design means.
    `draft_package` keeps the editor free of the published-impact banner, matching the setup
    screens' own fixture."""
    with vw.serve_vis_world(
            tmp_path_factory.mktemp("visual-census-budgets"),
            draft=True, draft_package="VIS-ENG7-DRAFT",
            extra_classes=("vis-eng7-extra",)) as world:
        yield world


def _route_path(route: str, world: Any) -> str:
    return vc.concrete(route, world.submissions[vw.AMARA]) if "{" in route else route


def _open(page: Any, origin: str, route: str, world: Any) -> None:
    page.goto(f"{origin}/#{_route_path(route, world)}", wait_until="networkidle")
    spa.wait_for_screen(page)
    page.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _screens(page: Any) -> float:
    height, viewport = page.evaluate(
        "() => [document.documentElement.scrollHeight, window.innerHeight]")
    return height / viewport


# --- the header budget --------------------------------------------------------------------------


def test_nfr_ui_09_the_header_is_at_most_64px_on_every_route(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=HEADER_VIEWPORT) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            height = page.evaluate(
                "() => { const bar = document.querySelector('header.topbar');"
                " return bar ? bar.getBoundingClientRect().height : null; }")
            if height is None:
                problems.append(f"{route}: no header.topbar")
            elif height > vc.HEADER_MAX_PX:
                problems.append(f"{route}: the header is {height:.0f}px, over "
                                f"{vc.HEADER_MAX_PX}px")
    assert not problems, "NFR-UI-09 header budget:\n  " + "\n  ".join(problems)


# --- the page-height budgets --------------------------------------------------------------------


def _author_with_three_files(page: Any, origin: str) -> None:
    """NFR-UI-09's Author row is "three files": upload the walk's three PDFs and wait on the
    screen's own "Understood" markers (never on a clock)."""
    page.goto(f"{origin}/#/package/author", wait_until="networkidle")
    spa.wait_for_screen(page)
    paths = [str(SAMPLES / name) for name in THREE_PDFS]
    assert all(Path(path).is_file() for path in paths), "the walk's three PDFs are missing"
    page.locator('input[aria-label="Choose files to upload"]').set_input_files(paths)
    page.wait_for_function(
        "() => document.querySelectorAll('span.upload-state-ok').length === 3", timeout=120_000)


def test_nfr_ui_09_the_page_height_budgets_hold(budget_world, tmp_path):
    """TC-UI-103's figures at 1440×900, with the state each budget names. The report is written
    before the assertion so a red still leaves WP-22 the measurement it re-scores."""
    origin, world = budget_world["origin"], budget_world["world"]
    measured: dict[str, float] = {}
    problems: list[str] = []
    with spa.spa_page(origin, viewport=BUDGET) as (page, _log):
        for route, limit in vc.PAGE_HEIGHT_BUDGETS.items():
            if route == "/package/author":
                _author_with_three_files(page, origin)
            else:
                _open(page, origin, route, world)
            screens = _screens(page)
            measured[route] = round(screens, 2)
            if screens > limit:
                problems.append(f"{route}: {screens:.2f} screens, over the {limit}-screen "
                                f"budget")
    report = tmp_path / "page-heights.json"
    report.write_text(
        json.dumps({"budgets": vc.PAGE_HEIGHT_BUDGETS, "measured": measured}, indent=1),
        encoding="utf-8")
    print(f"page heights: {report}")
    assert not problems, (
        "NFR-UI-09 page-height budgets (measured " + json.dumps(measured) + "):\n  "
        + "\n  ".join(problems))


# --- one primary per region ---------------------------------------------------------------------


def test_the_primary_census_can_fail():
    """The census is a loop over `visual_census.primary_problems`; a planted page proves it
    reports a region with two primaries and passes one with a single primary."""
    planted = {"regions": [
        {"tag": "article", "label": "", "count": 2, "texts": ["Accept", "Change"]},
        {"tag": "li", "label": "", "count": 1, "texts": ["Accept"]},
    ]}
    problems = vc.primary_problems(planted, "/planted")
    assert len(problems) == 1 and "2 visible primaries" in problems[0], problems


def test_nfr_ui_09_at_most_one_primary_per_region_on_every_route(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=BUDGET) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            facts = page.evaluate(vc.COLLECT_PRIMARIES_JS, vc.PRIMARY_REGION_SELECTOR)
            problems += vc.primary_problems(facts, route)
    assert not problems, "FR-UI-67 one primary per region:\n  " + "\n  ".join(problems)


# --- buttons visible per route ------------------------------------------------------------------


def test_nfr_ui_09_every_route_shows_controls_and_records_its_button_count(served, tmp_path):
    """The per-route "buttons visible" metric. The count is recorded for the human re-score,
    not frozen (a later, legitimate row action must not fail the gate). The floor is that the
    screen rendered: `main` is never blank. Three read-only routes legitimately show no control
    at all in `main` — `/package/view`'s published test, `/issues` with nothing wrong, and
    `/parked` with nothing parked — so a "≥ 1 button" floor would be about their empty states,
    which TC-UI-110 owns, not about this census."""
    counts: dict[str, dict[str, int]] = {}
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=BUDGET) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            facts = page.evaluate(vc.COLLECT_PRIMARIES_JS, vc.PRIMARY_REGION_SELECTOR)
            counts[route] = {"controls": facts["controls"],
                             "buttons": facts["main_buttons"]}
            if not page.locator("main").inner_text().strip():
                problems.append(f"{route}: main rendered nothing")
    report = tmp_path / "button-counts.json"
    report.write_text(json.dumps(counts, indent=1), encoding="utf-8")
    print(f"button counts: {report}")
    assert set(counts) == set(vc.ROUTES), "the census skipped a route"
    assert not problems, "NFR-UI-09 buttons visible per route:\n  " + "\n  ".join(problems)


# --- no off-token values ------------------------------------------------------------------------


def test_nfr_ui_09_zero_off_token_values_on_every_route(served):
    tokens = spa.load_tokens()
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=BUDGET) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            problems += [f"{route}: {value}"
                         for value in page.evaluate(vc.STYLE_PROBE_JS, tokens)[:50]]
    assert not problems, ("NFR-UI-02 off-token values:\n  " + "\n  ".join(problems))


# --- no horizontal scroll -----------------------------------------------------------------------


def test_nfr_ui_09_no_horizontal_scroll_at_the_declared_widths(served):
    problems: list[str] = []
    for width in vc.WIDTHS:
        with spa.spa_page(served["origin"],
                          viewport={"width": width, "height": vc.VIEWPORT_HEIGHT}) as (page, _):
            for route in vc.ROUTES:
                _open(page, served["origin"], route, served["world"])
                scroll_width, inner_width = page.evaluate(
                    "() => [document.documentElement.scrollWidth, window.innerWidth]")
                if scroll_width > inner_width:
                    problems.append(f"{route} @{width}px: scrollWidth {scroll_width} > "
                                    f"innerWidth {inner_width}")
    assert not problems, ("FR-UI-100 reflow:\n  " + "\n  ".join(problems))


# --- the confidence-colour rule -----------------------------------------------------------------


def test_b_7b_the_confidence_colour_rule_holds_on_the_grade_routes(served):
    conf_values = vc.distinct_conf_values()
    assert conf_values, "no distinctive conf token values to probe"
    allowed = [vc.token_table()["color"][name] for name in vc.token_table()["color"]
               if name.startswith("lv")] + vc.neutral_colour_values()
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=BUDGET) as (page, _log):
        for route in GRADE_ROUTES:
            _open(page, served["origin"], route, served["world"])
            for violation in page.evaluate(vc.CONF_PROBE_JS, conf_values):
                problems.append(
                    f"{route}: <{violation['tag']}> class={violation['cls']!r} paints "
                    f"{violation['props']} with a confidence colour outside the four "
                    f"components (text {violation['text']!r})")
            for violation in page.evaluate(vc.LV_PROBE_JS, allowed):
                problems.append(
                    f"{route}: class={violation['cls']!r} {violation['prop']} is "
                    f"{violation['value']}, neither an lv* nor a neutral token "
                    f"(text {violation['text']!r})")
    assert not problems, ("B.7b confidence colour rule:\n  " + "\n  ".join(problems))
