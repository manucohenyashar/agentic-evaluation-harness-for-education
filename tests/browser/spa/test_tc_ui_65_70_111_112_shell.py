"""T9 (#1088) — the Daymark app shell: top bar, selection, sidebar, widths, drawers, popovers,
Destinations. Test plan `docs/design/console_visual_test_plan.md` §6 (T9).

- **TC-UI-65** the top bar (FR-UI-71, FR-UI-10, CT-UI-22): ≤ 64 px and one line at 1024/1280/
  1440 on every route; status pills inside their segment; no job indicator when no job runs;
  the More menu holds Settings, System status, Logs and About; each `#switcher-*` sits in its
  segment's popover with its label.
- **TC-UI-67** switching class keeps the context consistent (FR-UI-72; VI-023/VI-156).
- **TC-UI-68** the sidebar (FR-UI-73): the same items, order and y on all 24 routes, one active
  item at weight 600, Operations collapsed on first load, count badges equal to their reads.
- **TC-UI-69** page widths and alignment (FR-UI-74): `data-width` and its max width, one h1 x,
  breadcrumbs on nested screens.
- **TC-UI-70** Help drawer and mobile navigation (FR-UI-75).
- **TC-UI-111** switcher format lines in the popover (FR-UI-36).
- **TC-UI-112** Destinations moves to the sidebar (FR-UI-02, ADR-72).

TC-UI-66 (the `resolveSelection` decision table) is a unit case on the shipped TypeScript:
`tests/unit/ui/test_tc_ui_66_resolve_selection.py`.

World: the VIS world (`tests/support/visual_world.py`) on a real loopback console, zero egress.
TC-UI-67's second class is made through the console's own roster import, so it owns no test
and no run: the PS9 parking world's package is not seeded beside VIS here, and the case asserts
the FR-UI-72 property that world exists to break — the other class's run and test never stay.
Oracle: `/api/v1/context` and the address's own refs.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.support import reading_world as rw, spa, visual_census as vc, visual_world as vw
from tests.support.impl import require_path

pytestmark = [pytest.mark.browser, pytest.mark.integration]

DESKTOP = {"width": 1280, "height": vc.VIEWPORT_HEIGHT}
PHONE = {"width": 390, "height": 844}
#: The top bar's budget (NFR-UI-09) and the drawer width (FR-UI-75).
TOPBAR_MAX_PX = 64
HELP_WIDTH_PX = 400
PHONE_H1_TOP_PX = 72
#: How long `main`'s text must hold still before a probe reads the page (seam 3).
SETTLE_MS = int(os.environ.get("HARNESS_UI_SETTLE_MS", "400"))
#: How long a roster import may take to land in the context read (seam 3).
ROSTER_WAIT_S = float(os.environ.get("HARNESS_UI_ROSTER_WAIT_S", "30"))
#: FR-UI-74's three widths, by name.
WIDTH_PX = {"narrow": 720, "default": 1040, "wide": 1280}

VOCABULARY = Path(__file__).resolve().parents[3] / "ui" / "src" / "wizard" / "vocabulary.ts"
#: FR-UI-73's item order, the stages filled from the shipped vocabulary.
SIDEBAR_HEAD = ["Home"]
RECORDS = ["Results", "Past tests", "Test & rubrics"]
OPERATIONS = ["Parked", "Issues", "Jobs", "Logs"]
FOOTER = ["Settings", "System status", "Manuals & help"]


def stage_labels() -> list[str]:
    """The nine stage labels, read from `STAGE_LABELS` in `ui/src/wizard/vocabulary.ts`."""
    text = VOCABULARY.read_text(encoding="utf-8")
    block = re.search(r"STAGE_LABELS[^=]*=\s*\[(.*?)\]", text, re.S)
    assert block, "STAGE_LABELS not found in vocabulary.ts"
    return re.findall(r'"([^"]+)"', block.group(1))


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-shell")) as world:
        yield world


def _settle(page: Any) -> None:
    page.wait_for_function(
        """(ms) => { const m = document.querySelector('main'); if (!m) return false;
            const sig = m.innerText.length + ':' + m.querySelectorAll('*').length;
            const now = performance.now();
            if (window.__t9sig !== sig) { window.__t9sig = sig; window.__t9at = now; return false; }
            return now - window.__t9at >= ms; }""", arg=SETTLE_MS, polling=100)


def _open(page: Any, origin: str, route: str, world: Any) -> None:
    path = vc.concrete(route, world.submissions[vw.AMARA])
    page.goto(f"{origin}/#{path}", wait_until="networkidle")
    spa.wait_for_screen(page)
    _settle(page)


def _fail(problems: list[str]) -> None:
    assert not problems, "\n".join(dict.fromkeys(problems))


# --- pure checks (each has a negative case below) ------------------------------------------------

def one_line(rects: list[dict[str, float]]) -> bool:
    """True when every box shares one horizontal band: the lowest top is above the highest
    bottom. Boxes of different heights, centred on one line, pass; a wrapped child does not."""
    if not rects:
        return True
    return max(r["top"] for r in rects) < min(r["bottom"] for r in rects)


def same_x(xs: dict[str, float], tolerance: float = 1.0) -> list[str]:
    """The routes whose x differs from the first route's by more than `tolerance`."""
    if not xs:
        return []
    first = next(iter(xs.values()))
    return [route for route, x in xs.items() if abs(x - first) > tolerance]


def test_t9_negative_the_pure_checks_can_fail():
    """Each census below rests on one of these; a check that cannot go red proves nothing."""
    assert one_line([{"top": 0, "bottom": 40}, {"top": 8, "bottom": 32}])
    assert not one_line([{"top": 0, "bottom": 40}, {"top": 44, "bottom": 80}])
    assert same_x({"/": 300.0, "/class": 300.5}) == []
    assert same_x({"/": 300.0, "/class": 355.0}) == ["/class"]


# --- TC-UI-65 — the top bar ----------------------------------------------------------------------

_BAR_PROBE = """() => {
  const bar = document.querySelector('header.topbar');
  if (!bar) return null;
  const kids = [...bar.children].filter(el => {
    const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  }).map(el => { const r = el.getBoundingClientRect();
    return {top: r.top, bottom: r.bottom, cls: el.className}; });
  const loosePills = [...bar.querySelectorAll('span.badge')]
    .filter(b => !b.closest('.crumb')).length;
  return {height: bar.getBoundingClientRect().height, kids, loosePills,
          jobs: bar.querySelectorAll('a.job-indicator').length};
}"""


@pytest.mark.parametrize("width", [1024, 1280, 1440])
def test_tc_ui_65_the_top_bar_is_one_line_within_budget_on_every_route(served, width):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport={"width": width, "height": 900}) as (page, _):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            bar = page.evaluate(_BAR_PROBE)
            if bar is None:
                problems.append(f"{route}: no header.topbar")
                continue
            if bar["height"] > TOPBAR_MAX_PX:
                problems.append(f"{route}: the top bar is {bar['height']:.0f}px > {TOPBAR_MAX_PX}")
            if not one_line(bar["kids"]):
                problems.append(f"{route}: the top bar's children wrap onto more than one line")
            if bar["loosePills"]:
                problems.append(f"{route}: {bar['loosePills']} status pill(s) outside a segment")
            # The VIS world runs no job: the indicator must be absent, not "0 jobs running".
            if bar["jobs"]:
                problems.append(f"{route}: a job indicator shows while no job runs")
    _fail([f"@{width}px {p}" for p in problems])


def test_tc_ui_65_the_more_menu_and_the_switchers_live_in_the_bar(served):
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _):
        _open(page, served["origin"], "/", served["world"])
        problems: list[str] = []
        bar = page.locator("header.topbar")
        bar.get_by_role("button", name="More").click()
        items = [t.strip() for t in page.get_by_role("menuitem").all_inner_texts()]
        if items != ["Settings", "System status", "Logs", "About"]:
            problems.append(f"the More menu holds {items}, not Settings, System status, Logs, About")
        page.keyboard.press("Escape")
        for switcher in ("switcher-class", "switcher-package", "switcher-run"):
            select = page.locator(f"#{switcher}")
            if select.count() != 1:
                problems.append(f"#{switcher} is missing")
                continue
            inside = select.evaluate("el => !!el.closest('header.topbar .crumb .crumb-popover')")
            if not inside:
                problems.append(f"#{switcher} is not inside its segment's popover")
            label = page.locator(f'label[for="{switcher}"]')
            if label.count() != 1 or not label.inner_text().strip():
                problems.append(f"#{switcher} lost its label")
        _fail(problems)


# --- TC-UI-67 — switching class keeps the context consistent ------------------------------------

def _context(port: int) -> dict[str, Any]:
    status, doc = rw.request(port, "GET", "/api/v1/context")
    assert status == 200, doc
    return doc


def _refs(url: str) -> dict[str, str]:
    fragment = urlsplit(url).fragment
    query = fragment.split("?", 1)[1] if "?" in fragment else ""
    return {k: v[0] for k, v in parse_qs(query).items()}


def _choose(page: Any, segment: str, value: str) -> None:
    page.locator(f'.crumb[data-field="header.{segment}"] .crumb-button').click()
    page.locator(f"#switcher-{segment}").select_option(value)
    page.wait_for_load_state("networkidle")
    _settle(page)


def test_tc_ui_67_switching_class_never_keeps_the_other_class_run_or_test(served):
    world, port, origin = served["world"], served["port"], served["origin"]
    other = "t9-other-class"
    rw.make_class(port, "Pat Lee\nSam Roy\n", class_id=other)
    deadline = time.monotonic() + ROSTER_WAIT_S
    while other not in {c["cohort_id"] for c in _context(port)["classes"]}:
        assert time.monotonic() < deadline, f"{other} never reached the context read"
        time.sleep(0.25)
    context = _context(port)
    vis_runs = {r["run_id"] for r in context["runs"] if r["cohort_id"] == world.cohort_id}
    assert world.run_new in vis_runs, "the oracle's VIS run is not in the context read"

    with spa.spa_page(origin, viewport=DESKTOP) as (page, _):
        _open(page, origin, "/", world)
        problems: list[str] = []
        _choose(page, "class", world.cohort_id)
        if _refs(page.url).get("run") != world.run_new:
            problems.append(f"choosing {world.cohort_id} did not focus its newest run "
                            f"{world.run_new} (address refs {_refs(page.url)})")
        _choose(page, "class", other)
        refs = _refs(page.url)
        if refs.get("class") != other:
            problems.append(f"the address does not carry the chosen class ({refs})")
        if refs.get("run") in vis_runs:
            problems.append(f"the run {refs.get('run')} of {world.cohort_id} stayed after "
                            f"choosing {other} (VI-023)")
        if refs.get("package") == world.package_id:
            problems.append(f"the test {world.package_id} stayed after choosing {other} (VI-156)")
        run_text = page.locator('.crumb[data-field="header.run"] .crumb-value').inner_text()
        if world.run_new in run_text or "ENG7" in run_text.upper():
            problems.append(f"the Run segment still reads {run_text!r} on {other}")
        _open(page, origin, "/results", world)
        names = spa.main_text(page)
        leaked = [n for n in vw.ROSTER if n in names]
        if leaked and _refs(page.url).get("class") == other:
            problems.append(f"/results on {other} shows {world.cohort_id}'s students {leaked}")
        _open(page, origin, "/", world)
        _choose(page, "class", world.cohort_id)
        if _refs(page.url).get("run") != world.run_new:
            problems.append("switching back did not restore the VIS run")
        _fail(problems)


# --- TC-UI-68 — the sidebar ----------------------------------------------------------------------

_SIDEBAR_PROBE = """() => {
  const nav = document.querySelector('.sidebar-rail nav[aria-label="Console navigation"]');
  if (!nav) return null;
  const rows = [...nav.querySelectorAll('a.side-link, a.strip-row')].map(a => {
    const r = a.getBoundingClientRect();
    const label = a.querySelector('.side-link-label, .strip-label');
    return {text: (label ? label.textContent : a.textContent).trim(), y: r.top,
            href: a.getAttribute('href'),
            visible: r.height > 0, active: a.getAttribute('aria-current') === 'page',
            weight: getComputedStyle(a).fontWeight,
            badge: (a.querySelector('.count-badge') || {}).textContent || null};
  });
  const opsOpen = !document.getElementById('side-operations').hidden;
  return {rows, opsOpen,
    lists: ['nav[aria-label="Console navigation"]', 'ul[aria-label="Screens"]',
            'ul[aria-label="More"]', 'ol[aria-label="The nine stages"]']
      .filter(sel => !nav.matches(sel) && !nav.querySelector(sel))};
}"""


def test_tc_ui_68_the_sidebar_is_the_same_on_every_route(served):
    expected = SIDEBAR_HEAD + stage_labels() + RECORDS + OPERATIONS + FOOTER
    status, parked = rw.request(served["port"], "GET", "/api/v1/parked")
    parked_n = len(parked if isinstance(parked, list) else parked.get("papers", [])) \
        if status == 200 else None
    problems: list[str] = []
    ys: dict[str, dict[str, float]] = {}
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _):
        page.add_init_script("try { localStorage.clear(); } catch (e) {}")
        for i, route in enumerate(vc.ROUTES):
            _open(page, served["origin"], route, served["world"])
            side = page.evaluate(_SIDEBAR_PROBE)
            if side is None:
                problems.append(f"{route}: no sidebar")
                continue
            texts = [r["text"] for r in side["rows"]]
            if texts != expected:
                problems.append(f"{route}: the sidebar reads {texts}, not {expected}")
            if side["lists"]:
                problems.append(f"{route}: missing {side['lists']}")
            active = [r for r in side["rows"] if r["active"]]
            if len(active) != 1:
                problems.append(f"{route}: {len(active)} active sidebar item(s), want exactly one")
            elif active[0]["weight"] != "600":
                problems.append(f"{route}: the active item weighs {active[0]['weight']}, not 600")
            if i == 0:
                if side["opsOpen"]:
                    problems.append("Operations is open on first load")
                # The three left-pane names are three destinations, not one (the review's
                # finding): stage 8 opens the review queue, stage 9 opens Results on
                # Downloads, and Records → Results opens Results on Overview.
                hrefs = {row["text"]: (row["href"] or "") for row in side["rows"]}
                if not hrefs.get("Review the results", "").startswith("#/review"):
                    problems.append(f"stage 8 links to {hrefs.get('Review the results')!r}, "
                                    "not the review queue")
                if "tab=downloads" not in hrefs.get("Export the results", ""):
                    problems.append(f"stage 9 links to "
                                    f"{hrefs.get('Export the results')!r}, not Downloads")
                results = hrefs.get("Results", "")
                if not results.startswith("#/results") or "tab=downloads" in results:
                    problems.append(f"Records → Results links to {results!r}, not the "
                                    "Results overview")
            for row in side["rows"]:
                if row["text"] == "Parked" and parked_n is not None:
                    shown = int(row["badge"]) if row["badge"] else 0
                    if shown != parked_n:
                        problems.append(f"{route}: Parked badge {row['badge']!r} != the read's "
                                        f"{parked_n}")
                if row["visible"]:
                    ys.setdefault(row["text"], {})[route] = row["y"]
    for text, by_route in ys.items():
        moved = same_x(by_route)
        if moved:
            problems.append(f"the sidebar item {text!r} moves on {moved}")
    _fail(problems)


# --- TC-UI-69 — page widths and alignment --------------------------------------------------------

_MAIN_PROBE = """() => {
  const m = document.querySelector('main'); const h = m && m.querySelector('h1');
  if (!m || !h) return null;
  const s = getComputedStyle(m);
  return {width: m.dataset.width || null, max: parseFloat(s.maxWidth),
          pad: parseFloat(s.paddingLeft) + parseFloat(s.paddingRight),
          x: h.getBoundingClientRect().left,
          crumb: (m.querySelector('nav.breadcrumbs') || {}).innerText || null};
}"""


def test_tc_ui_69_every_route_declares_a_width_and_shares_the_h1_x(served):
    problems: list[str] = []
    xs: dict[str, float] = {}
    crumbs: dict[str, str | None] = {}
    with spa.spa_page(served["origin"], viewport={"width": 1440, "height": 900}) as (page, _):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            m = page.evaluate(_MAIN_PROBE)
            if m is None:
                problems.append(f"{route}: no main h1")
                continue
            if m["width"] not in WIDTH_PX:
                problems.append(f"{route}: data-width {m['width']!r} is not narrow/default/wide")
            elif abs(m["max"] - m["pad"] - WIDTH_PX[m["width"]]) > 1:
                problems.append(f"{route}: {m['width']} content max is {m['max'] - m['pad']:.0f}px,"
                                f" not {WIDTH_PX[m['width']]}")
            xs[route] = m["x"]
            crumbs[route] = m["crumb"]
        for route in same_x(xs):
            problems.append(f"{route}: the h1 starts at x={xs[route]:.0f}, not "
                            f"{next(iter(xs.values())):.0f}")
        nested = {"/results/students/{submission_id}": ("Results", "/results"),
                  "/package/review": ("Test package", "/package"),
                  "/package/edit": ("Test package", "/package")}
        for route, (label, parent) in nested.items():
            if not (crumbs.get(route) or "").startswith(label):
                problems.append(f"{route}: breadcrumb {crumbs.get(route)!r}, want '{label} › …'")
                continue
            _open(page, served["origin"], route, served["world"])
            page.locator("main nav.breadcrumbs a").first.click()
            spa.wait_for_screen(page)
            if spa.screen_route(page.url) != parent:
                problems.append(f"{route}: the breadcrumb link went to "
                                f"{spa.screen_route(page.url)}, not {parent}")
        _open(page, served["origin"], "/results/students/{submission_id}", served["world"])
        if vw.AMARA not in spa.main_text(page):
            problems.append("the student route does not name the student under its breadcrumb")
    _fail(problems)


# --- TC-UI-70 — Help drawer and mobile navigation ------------------------------------------------

def _focus_inside(page: Any, selector: str) -> bool:
    return page.evaluate(f"() => !!document.activeElement.closest({json.dumps(selector)})")


def test_tc_ui_70_the_help_drawer_traps_focus_and_closes_two_ways(served):
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _):
        _open(page, served["origin"], "/results", served["world"])
        problems: list[str] = []
        button = page.locator("button.help-button")
        for closer in ("Escape", "Close"):
            button.click()
            panel = page.locator("aside.help-panel")
            panel.wait_for(state="visible")
            width = panel.bounding_box()["width"]
            if abs(width - HELP_WIDTH_PX) > 1:
                problems.append(f"the Help drawer is {width:.0f}px wide, not {HELP_WIDTH_PX}")
            if not page.locator(".help-scrim").is_visible():
                problems.append("the Help drawer opens without a backdrop")
            if not _focus_inside(page, "aside.help-panel"):
                problems.append("focus did not move into the Help drawer")
            if closer == "Escape":
                page.keyboard.press("Escape")
            else:
                panel.get_by_role("button", name="Close", exact=True).click()
            panel.wait_for(state="detached")
            if not _focus_inside(page, "button.help-button"):
                problems.append(f"after {closer} focus did not return to the Help button")
        _fail(problems)


def test_tc_ui_70_at_phone_width_the_sidebar_is_a_drawer(served):
    with spa.spa_page(served["origin"], viewport=PHONE) as (page, _):
        _open(page, served["origin"], "/results", served["world"])
        problems: list[str] = []
        top = page.locator("main h1").first.bounding_box()["y"]
        if top > PHONE_H1_TOP_PX:
            problems.append(f"the h1 starts at y={top:.0f} > {PHONE_H1_TOP_PX}")
        if page.locator(".sidebar-rail nav.sidebar").is_visible():
            problems.append("the sidebar rail still shows at 390px")
        for hidden in ('.crumb[data-field="header.package"]', '.crumb[data-field="header.run"]',
                       ".topbar-more"):
            if page.locator(hidden).is_visible():
                problems.append(f"{hidden} shows in the 390px top bar (mark, class, Help only)")
        for shown in (".context-home", '.crumb[data-field="header.class"]', "button.help-button"):
            if not page.locator(shown).is_visible():
                problems.append(f"{shown} is missing from the 390px top bar")
        page.get_by_role("button", name="Open navigation").click()
        drawer = page.locator(".nav-drawer")
        drawer.wait_for(state="visible")
        text = drawer.inner_text()
        for item in ("Home", *RECORDS, *FOOTER):
            if item not in text:
                problems.append(f"the navigation drawer lacks {item!r}")
        _fail(problems)


# --- TC-UI-111 — switcher format lines in the popover -------------------------------------------

def test_tc_ui_111_each_switcher_format_line_is_inside_its_popover(served):
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _):
        _open(page, served["origin"], "/", served["world"])
        problems: list[str] = []
        for segment in ("class", "package", "run"):
            page.locator(f'.crumb[data-field="header.{segment}"] .crumb-button').click()
            found = page.evaluate(
                """(id) => { const s = document.getElementById(id);
                   const ref = s && s.getAttribute('aria-describedby');
                   const line = ref && document.getElementById(ref);
                   return {ref, text: line ? line.innerText.trim() : null,
                           inside: !!(line && line.closest('.crumb-popover') &&
                                      line.closest('.crumb-popover') === s.closest('.crumb-popover')),
                           visible: !!(line && line.getBoundingClientRect().height > 0)}; }""",
                f"switcher-{segment}")
            if not found["ref"] or not found["text"]:
                problems.append(f"#switcher-{segment} has no non-empty aria-describedby line")
            elif not found["inside"]:
                problems.append(f"#switcher-{segment}'s format line is outside its popover")
            elif not found["visible"]:
                problems.append(f"#switcher-{segment}'s format line is hidden with the popover open")
            page.keyboard.press("Escape")
        _fail(problems)


# --- TC-UI-112 — Destinations moves to the sidebar ----------------------------------------------

def test_tc_ui_112_destinations_is_the_sidebar_grading_day_group(served):
    labels = stage_labels()
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _):
        _open(page, served["origin"], "/", served["world"])
        problems: list[str] = []
        group = page.locator('.sidebar-rail nav[aria-label="Console navigation"] '
                             'nav[aria-label="Destinations"]')
        if group.count() != 1:
            problems.append(f"{group.count()} Destinations group(s) inside the sidebar, want one")
        else:
            links = group.get_by_role("link")
            names = [n.strip() for n in group.locator("a .strip-label").all_inner_texts()]
            if links.count() != 9 or names != labels:
                problems.append(f"Destinations holds {links.count()} link(s) {names}, "
                                f"want the nine stages {labels}")
        if re.search(r"\bGo to\b", spa.main_text(page)):
            problems.append("the home still carries a 'Go to' card")
        if page.locator('main nav[aria-label="Destinations"]').count():
            problems.append("a Destinations landmark is still inside the home's main")
        _fail(problems)
