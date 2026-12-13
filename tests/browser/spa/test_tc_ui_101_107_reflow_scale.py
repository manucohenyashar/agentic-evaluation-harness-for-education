"""T20 (#1099): reflow, phone layouts, budgets, motion and scale —
`console_visual_test_plan.md` §3.8, §3.9 and §3.15.

Each case reads the VIS world (`tests/support/visual_world.py`) through a real console on a
loopback socket and the committed bundle, except TC-UI-106, which reads the generated scale
world (`tests/support/scale_world.py`: 250 students × 40 rubric lines = 10,000 answers).

* **TC-UI-101, the reflow census** (FR-UI-100, CT-UI-22). All 24 routes at 320, 390, 768,
  1024, 1280 and 1440: `documentElement.scrollWidth ≤ innerWidth`; below 768 every pointer
  target is at least 44 × 44; every DataTable is stacked (`thead` hidden, cells block) and
  no table is wider than the viewport. **Negative:** an injected 900 px div and a 20 px
  button are reported, proving both probes can fail.
* **TC-UI-102, phone layouts show confidence** (FR-UI-100, FR-UI-93). At 390 × 844 the
  review-queue item and the student page match `mobile.png`'s structure — the final meter,
  each grader's level with its own confidence on its own non-wrapping line, Accept as a
  full-width primary — and every value equals the read.
* **TC-UI-103, budgets** (NFR-UI-09, CT-UI-22). Header ≤ 64 px at 1280; Home ≤ 1.3 screens,
  Results Overview ≤ 1.2, Editor ≤ 1.5, Review draft ≤ 2, Class ≤ 1.2 (two classes), Author
  ≤ 1.5 at 1440 × 900; at most one visible primary per region; zero off-token values. The
  measured figures are written to `HARNESS_UI_BUDGET_REPORT` (or a tmp file) for WP-22's
  re-score before anything is asserted. **Negative:** an injected 1,000 px spacer is
  reported by the same measurement.
* **TC-UI-106, scale** (NFR-UI-12). The AI decisions view in term scope and the grades-by-
  question view render their first page within `HARNESS_UI_FIRST_PAGE_BUDGET_MS` (1000) of
  the response; the DOM holds under three page sizes; scrolling 2,000 rows keeps
  `HARNESS_UI_SCROLL_FPS` (50) fps; `HARNESS_UI_PAGE_SIZE=1` still works. The scroll oracle
  is the **median** frame gap (the sustained frame interval) over the best of three passes,
  with every pass's median, p90, mean and longest gap reported on failure: this box is
  shared, and one 400 ms host-scheduling stall is not the app's frame budget. A genuinely
  janky list fails all three passes.
* **TC-UI-107, motion** (NFR-UI-13). Every non-zero `transition-duration` is a `duration`
  token of at most 320 ms; with `prefers-reduced-motion: reduce`,
  `document.getAnimations()` is empty after the run ring (the home and `/monitor`) and the
  Help drawer open. **Negative:** an injected CSS animation is seen by the same probe.
* **TC-LIVE-UI-04, the phone walk** (delta §8 rows 1, 7 and 7b, FR-UI-100). At 390 × 844:
  Class creation (toast, the four names each "No paper yet", flow-graph stage 1 Done
  "4 students", the class segment); Results (the confidence tile, the students' totals with
  the package grade name, the R66 footer); the review queue's VoteDots and per-grader
  confidence, then Accept and Change with "Confirmed by you" beside the pre-review figure.
  Each "Must see" is visible after at most one scroll, with no horizontal scroll.

**Fixture adaptations, disclosed.** The delta's row 1/7/7b texts are the live walk's; this
case runs them on the VIS world and its own created class, so the counts are the fixture
world's own (five VIS students; the four the walk creates). The home's flow graph follows
the console's selected graded class, so stage 1 "Done 5 students" is asserted before the
walk creates the second class; the created class's "4 students" is asserted on the class
screen's own summary, where the new class is selected. The review queue's "Confirmed by
you" is asserted on the accepted student's page after the action, because a settled answer
leaves the queue.

**Expected reds on this branch (reported, not softened).**
- TC-UI-101: `/package/view` scrolls sideways at 768 px (787 > 768); the AI-decisions
  overview map's 12 px squares and the grades-by-question level labels are under 44 px at
  320/390.
- TC-UI-103: the review draft is 3,146 px at 1440 × 900 (over its 1,800 budget) — the same
  product defect TC-UI-78 records — plus the primaries and off-token findings TC-UI-61/56
  also pin (`/review`, `/results/questions`, `/class`, `/package/review`, `/package/edit`).
- TC-UI-106: grades by question renders 100 of 2,500 answers and offers no control that
  loads the rest, so its 2,000-row scroll cannot be measured. The AI decisions view's own
  paging and virtual window are asserted and green.
- TC-UI-107: the `/monitor` run spinner keeps animating under `prefers-reduced-motion:
  reduce` (the universal reduced-motion rule loses the specificity tie to the `spin` class
  in the later sheet); the transition-token arm is green.

Markers `browser` + `integration` (outside the fast tier). Isolation: seeded worlds on a
real store behind one loopback console; zero egress.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.support import scale_world as sw
from tests.support import spa, visual_census as vc, visual_screens as vs
from tests.support import visual_style as vstyle, visual_world as vw
from tests.support.console_redesign_world import _get_json
from tests.support.impl import require_path

pytestmark = [pytest.mark.browser, pytest.mark.integration]

DESKTOP = {"width": 1280, "height": vc.VIEWPORT_HEIGHT}
BUDGET_VIEWPORT = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}
SCREEN_HEIGHT = 900
HEADER_BUDGET_PX = 64
DRAFT_PACKAGE = "VIS-ENG7-DRAFT"
#: NFR-UI-09's page-height budgets, in screens, keyed by the walk route. The two draft
#: screens are opened with the draft package selected, the state the requirement measures.
PAGE_BUDGETS: dict[str, float] = {
    "/": 1.3,
    "/results": 1.2,
    "/package/edit": 1.5,
    "/package/review": 2.0,
    "/class": 1.2,
    "/package/author": 1.5,
}
DRAFT_ROUTES = frozenset({"/package/edit", "/package/review"})
EXTRA_CLASS = "vis-eng7-extra"
BAND_WORD = {"high": "High", "medium": "Medium", "low": "Low"}

#: Seam 3: a slower box raises these without a code change; production values are the plan's.
FIRST_PAGE_BUDGET_MS = float(os.environ.get("HARNESS_UI_FIRST_PAGE_BUDGET_MS", "1000"))
SCROLL_FPS = float(os.environ.get("HARNESS_UI_SCROLL_FPS", "50"))
SETTLE_MS = int(os.environ.get("HARNESS_UI_SETTLE_MS", "400"))

#: The four students delta §8 row 1 creates.
WALK_STUDENTS = (vw.AMARA, vw.INES, vw.JONAS, vw.KEIKO)


# --- fixtures ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    """The VIS world, unmutated: TC-UI-101, TC-UI-102 and TC-UI-107 read it."""
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with vw.serve_vis_world(tmp_path_factory.mktemp("t20-vis")) as world:
        yield world


@pytest.fixture(scope="module")
def served_draft(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    """The VIS world with the draft the budget screens measure and a second class."""
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with vw.serve_vis_world(tmp_path_factory.mktemp("t20-budgets"), draft=True,
                            draft_package=DRAFT_PACKAGE,
                            extra_classes=(EXTRA_CLASS,)) as world:
        yield world


@pytest.fixture(scope="module")
def served_walk(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    """A VIS world of its own: TC-LIVE-UI-04 creates a class and accepts/changes grades."""
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with vw.serve_vis_world(tmp_path_factory.mktemp("t20-walk")) as world:
        yield world


@pytest.fixture(scope="module")
def served_scale(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    """The 10,000-answer world, one console for every TC-UI-106 arm."""
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with sw.serve_scale_world(tmp_path_factory.mktemp("t20-scale")) as world:
        assert sw.answer_rows(world["store"]) == sw.ANSWER_COUNT, sw.scale_report(world["world"])
        yield world


# --- shared helpers ---------------------------------------------------------------------------


def _settle(page: Any) -> None:
    """Wait until `main`'s text and element count hold still for `SETTLE_MS`."""
    page.wait_for_function(
        """(ms) => { const m = document.querySelector('main'); if (!m) return false;
            const sig = m.innerText.length + ':' + m.querySelectorAll('*').length;
            const now = performance.now();
            if (window.__t20sig !== sig) { window.__t20sig = sig; window.__t20at = now;
                                           return false; }
            return now - window.__t20at >= ms; }""", arg=SETTLE_MS, polling=100)


def _route_path(route: str, world: Any | None) -> str:
    return vc.concrete(route, world.submissions[vw.AMARA]) if (
        world is not None and "{submission_id}" in route) else route


def _open(page: Any, origin: str, route: str, world: Any | None = None, *,
          viewport: dict[str, int] | None = None, settle: bool = True) -> None:
    if viewport is not None:
        page.set_viewport_size(viewport)
    page.goto(f"{origin}/#{_route_path(route, world)}", wait_until="networkidle")
    spa.wait_for_screen(page)
    if settle:
        _settle(page)


def _text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _fail(case: str, problems: list[str]) -> None:
    """Fail listing each distinct problem once, with the routes it was seen on."""
    if not problems:
        return
    seen: dict[str, set[str]] = {}
    for problem in problems:
        where, _, what = problem.partition(": ")
        seen.setdefault(what or problem, set()).add(where)
    lines = [f"{what}  [{len(wheres)}x: {', '.join(sorted(wheres)[:4])}]"
             for what, wheres in sorted(seen.items(), key=lambda kv: -len(kv[1]))]
    raise AssertionError(f"{case}: {len(problems)} finding(s), {len(lines)} distinct\n  "
                         + "\n  ".join(lines[:80]))


def _scroll_fps_passes(page: Any, script: str, args: dict[str, Any], *,
                       passes: int = 3) -> dict[str, Any]:
    """Run one scroll script `passes` times and return the best sustained frame rate.

    Each pass covers `args["rows"]` rows. The oracle is the **median** frame gap — the
    sustained frame interval — and the best of three passes is the app's capability on a
    shared box: one pass can be bled by another worker's build or a 400 ms host-scheduling
    stall, which says nothing about the app's frame budget. A genuinely janky list fails
    every pass, and the failure message reports all three (median, p90, mean, longest) so a
    real regression stays visible."""
    distance = int(args["rows"]) * 64
    results = [page.evaluate(script, args) for _ in range(passes)]
    covered = [result for result in results
               if "error" not in result
               and result["end"] - result["start"] + result["viewport"] >= distance]
    assert covered, f"no scroll pass covered {args['rows']} rows: {results}"
    stats = []
    for result in covered:
        gaps = sorted(gap for gap in result["gaps"] if gap > 0)
        if len(gaps) < 50:
            continue
        stats.append({"fps": 1000.0 / gaps[len(gaps) // 2],
                      "median": gaps[len(gaps) // 2],
                      "p90": gaps[int(len(gaps) * 0.90)],
                      "mean": sum(gaps) / len(gaps), "longest": gaps[-1],
                      "frames": len(gaps)})
    assert stats, f"no pass measured 50 frames: {[len(r['gaps']) for r in covered]}"
    best = max(stats, key=lambda entry: entry["fps"])
    if best["fps"] < SCROLL_FPS:
        measured = "; ".join(
            f"{entry['fps']:.1f} fps (median {entry['median']:.1f} ms, "
            f"p90 {entry['p90']:.1f}, mean {entry['mean']:.1f}, longest "
            f"{entry['longest']:.1f}, {entry['frames']} frames)" for entry in stats)
        raise AssertionError(
            f"scrolling {args['rows']} rows ran at {best['fps']:.1f} fps in its best of "
            f"{len(stats)} pass(es), under {SCROLL_FPS:.0f} fps: {measured}")
    return covered[0]


# --- the reflow probe (TC-UI-101) -------------------------------------------------------------

#: The width census and the two target rules. A visually hidden control (a file input
#: clipped behind a dropzone) is skipped — it is not the pointer target its styled
#: replacement is; an anchor the browser lays inline inside running text keeps its natural
#: box (WCAG 2.5.8's inline exception, which app.css names). Everything else interactive is
#: a target at least 44 × 44 below 768 px.
REFLOW_PROBE_JS = r"""
() => {
  const W = innerWidth;
  const hidden = (el) => {
    const s = getComputedStyle(el); const r = el.getBoundingClientRect();
    if (s.display === 'none' || s.visibility === 'hidden') return true;
    if (el.classList && el.classList.contains('visually-hidden')) return true;
    return r.width <= 1 && r.height <= 1;
  };
  const desc = (el) => {
    const tag = el.tagName.toLowerCase();
    const id = el.id ? '#' + el.id : '';
    const cls = (typeof el.className === 'string' && el.className.trim())
      ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '';
    return tag + id + cls;
  };
  const selector = 'button, a[href], [role=button], [role=menuitem], [role=tab], ' +
    '[role=option], input, select, textarea, summary';
  const targets = [];
  for (const el of document.querySelectorAll(selector)) {
    if (hidden(el)) continue;
    if (el.tagName === 'INPUT' && el.type === 'hidden') continue;
    if (el.tagName === 'A' && getComputedStyle(el).display === 'inline') continue;
    let box = el;
    if (el.tagName === 'INPUT' && (el.type === 'radio' || el.type === 'checkbox')) {
      box = el.closest('label') || (el.labels && el.labels[0]) || el;
    }
    if (hidden(box)) continue;
    const r = box.getBoundingClientRect();
    if (r.width < 44 || r.height < 44) {
      targets.push({element: desc(box), width: Math.round(r.width),
                    height: Math.round(r.height)});
    }
  }
  const tables = [...document.querySelectorAll('table')].filter((t) => !hidden(t)).map((t) => ({
    width: Math.round(t.getBoundingClientRect().width),
    thead: t.querySelector('thead') ? getComputedStyle(t.querySelector('thead')).display : null,
    cell: t.querySelector('td') ? getComputedStyle(t.querySelector('td')).display : null,
    element: desc(t),
  }));
  let widest = null;
  for (const el of document.querySelectorAll('main *')) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && (r.right > W + 1 || r.left < -1)) {
      const over = Math.round(Math.max(r.right - W, -r.left));
      if (widest === null || over > widest.over) {
        widest = {element: desc(el), over: over, left: Math.round(r.left),
                  right: Math.round(r.right)};
      }
    }
  }
  return {innerWidth: W, scrollWidth: document.documentElement.scrollWidth,
          bodyScrollWidth: document.body.scrollWidth, targets, tables, widest};
}
"""


def test_tc_ui_101_reflow_census_across_six_widths(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        for route in vc.ROUTES:
            for width in vc.WIDTHS:
                _open(page, served["origin"], route, served["world"],
                      viewport={"width": width, "height": SCREEN_HEIGHT})
                where = f"{route}@{width}"
                facts = page.evaluate(REFLOW_PROBE_JS)
                if facts["scrollWidth"] > facts["innerWidth"]:
                    problems.append(
                        f"{where}: the page scrolls sideways: scrollWidth "
                        f"{facts['scrollWidth']} > {facts['innerWidth']}"
                        + (f" (widest: {facts['widest']['element']} by "
                           f"{facts['widest']['over']} px)" if facts["widest"] else ""))
                if width >= 768:
                    continue
                seen_targets: set[tuple[str, int, int]] = set()
                for target in facts["targets"]:
                    key = (target["element"], target["width"], target["height"])
                    if key in seen_targets:
                        continue  # one line per element, not one per instance
                    seen_targets.add(key)
                    problems.append(
                        f"{where}: {target['element']} is {target['width']}×"
                        f"{target['height']}, under 44×44")
                for table in facts["tables"]:
                    if table["width"] > facts["innerWidth"]:
                        problems.append(f"{where}: {table['element']} is {table['width']} px "
                                        f"wide, past the {facts['innerWidth']} px viewport")
                    if table["thead"] not in (None, "none") or table["cell"] not in (None, "block"):
                        problems.append(
                            f"{where}: {table['element']} is not stacked below 768 "
                            f"(thead {table['thead']}, cell {table['cell']})")
    _fail("TC-UI-101 / FR-UI-100", problems)


def test_tc_ui_101_negative_the_probes_report_overflow_and_a_small_target(served):
    with spa.spa_page(served["origin"], viewport={"width": 320, "height": SCREEN_HEIGHT}) as (
            page, _log):
        _open(page, served["origin"], "/", served["world"],
              viewport={"width": 320, "height": SCREEN_HEIGHT})
        page.evaluate("""() => {
            const wide = document.createElement('div');
            wide.id = 't20-wide'; wide.style.cssText = 'width: 900px; height: 4px';
            const small = document.createElement('button');
            small.id = 't20-small'; small.type = 'button'; small.textContent = 'x';
            small.style.cssText = 'min-width: 0; width: 20px; height: 20px; padding: 0';
            document.querySelector('main').append(wide, small);
        }""")
        facts = page.evaluate(REFLOW_PROBE_JS)
        page.evaluate("() => { for (const id of ['t20-wide', 't20-small']) "
                      "document.getElementById(id)?.remove(); }")
    assert facts["scrollWidth"] > facts["innerWidth"], (
        "the reflow probe did not see the 900 px element in a 320 px viewport")
    assert any(target["element"].startswith("button#t20-small") for target in facts["targets"]), (
        f"the target probe did not report the 20 px button: {facts['targets']}")


# --- TC-UI-102: the phone layouts -------------------------------------------------------------


def _lines(elements: Any) -> dict[str, Any]:
    return elements.evaluate_all("""els => els.map((el) => {
        const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
        return {text: el.innerText.replace(/\\s+/g, ' ').trim(), top: Math.round(r.top),
                left: Math.round(r.left), width: Math.round(r.width),
                height: Math.round(r.height), display: s.display, flexWrap: s.flexWrap,
                scrollWidth: el.scrollWidth, clientWidth: el.clientWidth};
    })""")


def test_tc_ui_102_the_review_item_shows_confidence_like_the_phone_mockup(served):
    world, port = served["world"], served["port"]
    queue = vs.review_queue(port)
    items = [entry for entry in queue["entries"] if entry["kind"] == "item"]
    assert items, "fixture: the VIS world's review queue holds no item"
    with spa.spa_page(served["origin"], viewport=PHONE) as (page, _log):
        vs.open_route(page, served["origin"], "/review")
        _settle(page)
        cards = page.locator(".review-item")
        assert cards.count() == len(items), f"{cards.count()} cards for {len(items)} items"
        first, card = items[0], cards.first
        final = card.locator(".review-final")
        assert final.count() == 1, "the phone item shows no final meter"
        assert final.locator("[role=meter]").count() == 1
        assert vs.confidence_pct(first["confidence"]) in _text(final.inner_text())
        assert BAND_WORD[first["confidence_band"]] in _text(final.inner_text())

        rows = _lines(card.locator(".review-grader"))
        assert len(rows) == len(first["panel"]), (
            f"{len(rows)} grader lines for {len(first['panel'])} graders")
        assert len({row["top"] for row in rows}) == len(rows), (
            f"two graders share a line: {[row['top'] for row in rows]}")
        card_width = card.bounding_box()["width"]
        for row, grader in zip(rows, first["panel"]):
            assert row["display"] == "flex" and row["flexWrap"] == "nowrap", row
            assert row["width"] >= 0.9 * card_width, (
                f"{row['text']!r} is {row['width']} of {card_width:.0f} px")
            assert grader["grader"] in row["text"]
            assert (grader["band"] or "no level") in row["text"]
            assert vs.confidence_pct(grader["confidence"]) in row["text"]

        actions = card.locator(".review-actions")
        accept = actions.get_by_role("button", name="Accept")
        assert "button-primary" in (accept.get_attribute("class") or "")
        actions_box, accept_box = actions.bounding_box(), accept.bounding_box()
        assert accept_box["width"] >= 0.9 * actions_box["width"], (
            f"Accept is {accept_box['width']} of {actions_box['width']} px")
        assert accept_box["height"] >= 44, f"Accept is {accept_box['height']} px tall"
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")


def test_tc_ui_102_the_student_page_shows_confidence_like_the_phone_mockup(served):
    world, port = served["world"], served["port"]
    read = vs.student_detail(port, world, vw.AMARA)
    graded = [criterion for criterion in read["criteria"] if criterion["graders"]]
    confidences = [criterion["confidence"] for criterion in read["criteria"]
                   if criterion["confidence"] is not None]
    assert confidences, "fixture: Amara's page has no confidence at all"
    lowest = min(confidences)
    lowest_band = next(criterion["confidence_band"] for criterion in read["criteria"]
                       if criterion["confidence"] == lowest)
    with spa.spa_page(served["origin"], viewport=PHONE) as (page, _log):
        vs.open_route(page, served["origin"],
                      f"/results/students/{world.submissions[vw.AMARA]}")
        _settle(page)
        header = _text(page.locator(".student-confidence").inner_text())
        assert vs.confidence_pct(lowest) in header, header
        assert BAND_WORD[lowest_band] in header, header

        strips = page.locator(".grader-strip")
        assert strips.count() == len(graded), f"{strips.count()} strips for {len(graded)} cells"
        expected = sorted(
            f"{grader['grader']} {grader['score_level'] or 'no level'} "
            f"{vs.confidence_pct(grader['confidence'])}"
            for criterion in graded for grader in criterion["graders"])
        seen = sorted(_text(row["text"]) for row in _lines(page.locator(".grader-strip > li")))
        assert seen == expected, f"the grader lines differ from the read:\n{seen}\n{expected}"
        for strip in strips.all():
            assert _text(strip.evaluate("el => getComputedStyle(el).flexDirection")) == "column"
            rows = _lines(strip.locator(":scope > li"))
            assert all(row["flexWrap"] == "nowrap" for row in rows), rows
            assert len({row["top"] for row in rows}) == len(rows), (
                "two graders share a phone line inside one criterion")

        finals = page.locator(".criterion-final")
        assert finals.count() == len(read["criteria"])
        facts = finals.evaluate_all("""els => els.map((el) => {
            const meter = el.querySelector('[role=meter]');
            return {level: el.querySelector('.criterion-final-level').innerText.trim(),
                    label: meter ? meter.getAttribute('aria-label') : null,
                    text: el.innerText.replace(/\\s+/g, ' ').trim()};
        })""")
        for criterion, fact in zip(read["criteria"], facts):
            assert fact["level"] == criterion["criterion_band"], (fact, criterion["criterion_band"])
            if criterion["confidence"] is None:
                assert fact["label"] is None and "—" in fact["text"], fact
                continue
            assert fact["label"] is not None, f"no final meter for {criterion['criterion_id']}"
            assert vs.confidence_pct(criterion["confidence"]) in fact["label"], fact
            assert BAND_WORD[criterion["confidence_band"]] in fact["label"], fact
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")


# --- TC-UI-103: the budgets -------------------------------------------------------------------

_PRIMARY_PROBE_JS = """() => {
  const visible = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  // "One primary per region": each primary is attributed to its **nearest** region, so a
  // card's or answer row's primary does not also count against the page or section that
  // contains it. The card/row regions are named because their one action is the card's.
  const regions = ('main, section, dialog, aside, li.answer-row, li.review-item, '
    + 'article.review-item, li.parked-card');
  return [...document.querySelectorAll(regions)].map((el) => ({
    tag: el.tagName.toLowerCase(), label: el.getAttribute('aria-label') || '',
    n: [...el.querySelectorAll('.button-primary')].filter(visible)
      .filter((button) => button.closest(regions) === el).length,
  }));
}"""


def _screens(page: Any) -> dict[str, Any]:
    height = int(page.evaluate("document.documentElement.scrollHeight"))
    return {"px": height, "screens": round(height / SCREEN_HEIGHT, 3)}


def test_tc_ui_103_budgets_are_recorded_and_asserted(served_draft, tmp_path, monkeypatch):
    world, origin = served_draft["world"], served_draft["origin"]
    report: dict[str, Any] = {"viewport": BUDGET_VIEWPORT, "screen_height": SCREEN_HEIGHT,
                             "header_budget_px": HEADER_BUDGET_PX, "header_px": None,
                             "screens": {}, "primary_violations": [], "off_token": []}
    problems: list[str] = []
    with spa.spa_page(origin, viewport=BUDGET_VIEWPORT) as (page, _log):
        _open(page, origin, "/", world, viewport={"width": 1280, "height": SCREEN_HEIGHT})
        report["header_px"] = page.locator(".context-header").evaluate(
            "el => Math.round(el.getBoundingClientRect().height)")
        page.set_viewport_size(BUDGET_VIEWPORT)
        for route in vc.ROUTES:
            # The two draft screens are measured in the state NFR-UI-09 names (the draft
            # open), so the walk opens them with the draft package selected.
            path = route + (f"?package={DRAFT_PACKAGE}" if route in DRAFT_ROUTES else "")
            page.goto(f"{origin}/#{path}", wait_until="networkidle")
            spa.wait_for_screen(page)
            _settle(page)
            measured = _screens(page)
            report["screens"][route] = measured
            for region in page.evaluate(_PRIMARY_PROBE_JS):
                if region["n"] > 1:
                    report["primary_violations"].append(
                        {"route": route, "region": region["tag"], "label": region["label"],
                         "primaries": region["n"]})
                    problems.append(f"{route}: {region['tag']}"
                                     f"{'[' + region['label'] + ']' if region['label'] else ''}"
                                     f" holds {region['n']} visible primaries")
            off = page.evaluate(vstyle.STYLE_PROBE_JS, spa.load_tokens())
            report["off_token"] += [f"{route}: {problem}" for problem in off]
            problems += [f"{route}: off-token: {problem}" for problem in off]

    assert report["header_px"] is not None
    if report["header_px"] > HEADER_BUDGET_PX:
        problems.append(f"/@1280: the header is {report['header_px']} px, over "
                        f"{HEADER_BUDGET_PX}")
    for route, budget in PAGE_BUDGETS.items():
        measured = report["screens"][route]
        if measured["screens"] > budget:
            problems.append(f"{route}: {measured['px']} px = {measured['screens']} screens, "
                            f"over the {budget} budget")

    report_path = Path(os.environ.get("HARNESS_UI_BUDGET_REPORT")
                       or tmp_path / "tc-ui-103-budgets.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(f"TC-UI-103 budget report: {report_path}")
    _fail("TC-UI-103 / NFR-UI-09", problems)


def test_tc_ui_103_negative_a_tall_page_is_reported(served_draft):
    with spa.spa_page(served_draft["origin"], viewport=BUDGET_VIEWPORT) as (page, _log):
        _open(page, served_draft["origin"], "/", served_draft["world"],
              viewport=BUDGET_VIEWPORT)
        before = _screens(page)
        page.evaluate("""() => { const spacer = document.createElement('div');
            spacer.id = 't20-spacer'; spacer.style.height = '1000px'; spacer.textContent = ' ';
            document.querySelector('main').append(spacer); }""")
        after = _screens(page)
        page.evaluate("() => document.getElementById('t20-spacer')?.remove()")
    assert after["screens"] > before["screens"], (before, after)
    assert after["screens"] > PAGE_BUDGETS["/"], (
        f"the budget check would not flag a 1,000 px spacer: {after}")


# --- TC-UI-106: scale -------------------------------------------------------------------------

#: Records when the screen's own read answers and when its first row reaches the DOM. The
#: difference is "the first page renders within 1 s of the response" (NFR-UI-12).
_TIMING_INIT_JS = r"""
(() => {
  const path = document.currentScript && document.currentScript.dataset
      ? document.currentScript.dataset.path : '/api/v1/ai-decisions';
  window.__t20Timing = {responseAt: null, rowsAt: null, url: null, rowSelector: null};
  const mark = () => {
    const t = window.__t20Timing;
    if (t.responseAt !== null && t.rowsAt === null && t.rowSelector !== null
        && document.querySelector(t.rowSelector)) {
      t.rowsAt = performance.now();
    }
  };
  const original = window.fetch;
  window.fetch = async (...args) => {
    const response = await original(...args);
    try {
      const url = String(args[0]);
      if (window.__t20Timing.responseAt === null && url.includes(path)) {
        window.__t20Timing.responseAt = performance.now();
        window.__t20Timing.url = url;
        window.__t20Timing.rowSelector = path.includes('questions')
            ? '.answer-row' : '.decision-row';
        mark();
      }
    } catch (error) { /* a probe must never break the page it measures */ }
    return response;
  };
  document.addEventListener('DOMContentLoaded', () => {
    new MutationObserver(mark).observe(document.documentElement,
        {childList: true, subtree: true});
    mark();
  });
})();
"""


def _timed_init(page: Any, path: str) -> None:
    page.add_init_script(_TIMING_INIT_JS.replace(
        "'/api/v1/ai-decisions'", json.dumps(path)))


def _first_page_ms(page: Any, expected_selector: str) -> float:
    page.wait_for_function(
        """(selector) => document.querySelector(selector) !== null""",
        arg=expected_selector, timeout=spa.STEP_TIMEOUT_MS)
    timing = page.evaluate("() => window.__t20Timing")
    assert timing["responseAt"] is not None, f"no read answered: {timing}"
    assert timing["rowsAt"] is not None, f"no row reached the DOM: {timing}"
    return float(timing["rowsAt"] - timing["responseAt"])


def _first_page_census(page: Any) -> tuple[int, str]:
    """The DOM rows and the list footer, as the page shows them right now."""
    return (page.locator(".decision-row").count(),
            _text(page.locator(".decision-list-foot .decision-muted").first.inner_text()))


def test_tc_ui_106_ai_decisions_first_page_budget_and_dom_window(served_scale, monkeypatch):
    monkeypatch.setenv("HARNESS_UI_PAGE_SIZE", str(sw.DEFAULT_PAGE_SIZE))
    origin, world = served_scale["origin"], served_scale["world"]
    with spa.spa_page(origin, viewport=DESKTOP) as (page, log):
        _timed_init(page, "/api/v1/ai-decisions")
        page.goto(f"{origin}/#/logs?scope=term", wait_until="domcontentloaded")
        elapsed = _first_page_ms(page, ".decision-row")
        rows, footer = _first_page_census(page)
        assert elapsed <= FIRST_PAGE_BUDGET_MS, (
            f"the AI decisions first page took {elapsed:.0f} ms after the response, over "
            f"{FIRST_PAGE_BUDGET_MS:.0f} ms ({sw.scale_report(world)})")
        assert rows == sw.DEFAULT_PAGE_SIZE, f"{rows} DOM rows, the read page is 100"
        assert rows < 3 * sw.DEFAULT_PAGE_SIZE
        assert footer == "Showing 100 answers of 10000.", footer
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_106_ai_decisions_scrolls_2000_rows_within_the_dom_bound(served_scale,
                                                                    monkeypatch):
    monkeypatch.setenv("HARNESS_UI_PAGE_SIZE", str(sw.DEFAULT_PAGE_SIZE))
    origin = served_scale["origin"]
    target_rows = 2_200
    with spa.spa_page(origin, viewport=DESKTOP) as (page, _log):
        page.goto(f"{origin}/#/logs?scope=term", wait_until="networkidle")
        page.locator(".decision-row").first.wait_for(state="visible")
        load_more = page.get_by_role("button", name="Load more")
        loaded = 100
        while loaded < target_rows:
            if load_more.is_disabled():
                break
            wanted = min(loaded + 100, target_rows)
            with page.expect_response(
                    lambda response: "/api/v1/ai-decisions" in response.url
                    and "cursor=" in response.url):
                load_more.click()
            page.wait_for_function(
                """(n) => { const el = document.querySelector(
                        '.decision-list-foot .decision-muted');
                    if (el === null) return false;
                    const match = el.innerText.match(/Showing (\\d+) answers/);
                    return match !== null && Number(match[1]) >= n; }""",
                arg=wanted, timeout=spa.STEP_TIMEOUT_MS * 3)
            loaded = wanted
        footer = _text(page.locator(".decision-list-foot .decision-muted").first.inner_text())
        assert loaded >= target_rows, f"only {loaded} answers loaded: {footer}"
        dom_rows = page.locator(".decision-row").count()
        assert dom_rows < 3 * sw.DEFAULT_PAGE_SIZE, (
            f"{dom_rows} DOM rows after loading {loaded} answers: the list is not windowed")
        result = _scroll_fps_passes(page, """async ({rows, step}) => {
            const list = document.querySelector('.decision-list');
            if (list === null) return {error: 'no list'};
            list.scrollTop = 0;
            await new Promise((resolve) => requestAnimationFrame(() => resolve(null)));
            const gaps = []; let last = performance.now(); const start = list.scrollTop;
            const distance = rows * 64; let travelled = 0;
            while (travelled < distance) {
                const delta = Math.min(step * 64, distance - travelled);
                list.scrollTop += delta; travelled += delta;
                await new Promise((resolve) => requestAnimationFrame((t) => {
                    gaps.push(t - last); last = t; resolve(null); }));
            }
            return {gaps, start, end: list.scrollTop, height: list.scrollHeight,
                    viewport: list.clientHeight, rows: document.querySelectorAll(
                        '.decision-row').length};
        }""", {"rows": 2_000, "step": 10})
        assert result["rows"] < 3 * sw.DEFAULT_PAGE_SIZE, result


def test_tc_ui_106_grades_by_question_first_page_budget_and_dom_window(served_scale,
                                                                      monkeypatch):
    monkeypatch.setenv("HARNESS_UI_PAGE_SIZE", str(sw.DEFAULT_PAGE_SIZE))
    origin, world = served_scale["origin"], served_scale["world"]
    read = _get_json(served_scale["port"],
                     f"/api/v1/results/questions?run_id={world.run_id}&question=S_Q1")
    assert read["filter_counts"]["all"] == sw.ANSWERS_PER_QUESTION, read["filter_counts"]
    with spa.spa_page(origin, viewport=DESKTOP) as (page, log):
        _timed_init(page, "/api/v1/results/questions")
        page.goto(f"{origin}/#/results/questions?question=S_Q1", wait_until="domcontentloaded")
        elapsed = _first_page_ms(page, ".answer-row")
        rows = page.locator(".answer-row").count()
        assert elapsed <= FIRST_PAGE_BUDGET_MS, (
            f"the grades-by-question first page took {elapsed:.0f} ms after the response, "
            f"over {FIRST_PAGE_BUDGET_MS:.0f} ms ({sw.scale_report(world)})")
        assert rows == sw.DEFAULT_PAGE_SIZE, f"{rows} DOM rows, the read page is 100"
        assert rows < 3 * sw.DEFAULT_PAGE_SIZE
        tabs = page.get_by_role("tablist", name="Questions").get_by_role("tab")
        assert tabs.count() == sw.QUESTIONS
        for text in tabs.all_inner_texts():
            assert f"{sw.ANSWERS_PER_QUESTION} answers" in text, text
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_106_grades_by_question_can_scroll_2000_rows(served_scale, monkeypatch):
    monkeypatch.setenv("HARNESS_UI_PAGE_SIZE", str(sw.DEFAULT_PAGE_SIZE))
    origin, world = served_scale["origin"], served_scale["world"]
    with spa.spa_page(origin, viewport=DESKTOP) as (page, _log):
        page.goto(f"{origin}/#/results/questions?question=S_Q1", wait_until="networkidle")
        page.locator(".answer-row").first.wait_for(state="visible")
        rows = page.locator(".answer-row").count()
        load_more = page.get_by_role("button", name=re.compile(r"^Load more$"))
        if load_more.count() == 0 and rows < sw.ANSWERS_PER_QUESTION:
            raise AssertionError(
                "NFR-UI-12: grades by question renders "
                f"{rows} of {sw.ANSWERS_PER_QUESTION} answers and offers no control that "
                "loads the rest, so 2,000 rows cannot be scrolled "
                f"({sw.scale_report(world)})")
        # The screen pages: load through 2,000 rows, then measure the scroll's frame rate.
        while rows < 2_100 and load_more.count() and not load_more.is_disabled():
            with page.expect_response(
                    lambda response: "/api/v1/results/questions" in response.url
                    and "cursor=" in response.url):
                load_more.click()
            page.wait_for_function(
                "(n) => document.querySelectorAll('.answer-row').length >= n",
                arg=min(rows + sw.DEFAULT_PAGE_SIZE, 2_100), timeout=spa.STEP_TIMEOUT_MS * 3)
            rows = page.locator(".answer-row").count()
        assert rows >= 2_100, f"only {rows} answers are reachable"
        _scroll_fps_passes(page, """async ({rows, step}) => {
            window.scrollTo(0, 0);
            await new Promise((resolve) => requestAnimationFrame(() => resolve(null)));
            const gaps = []; let last = performance.now(); const start = window.scrollY;
            const distance = rows * 64; let travelled = 0;
            while (travelled < distance) {
                const delta = Math.min(step * 64, distance - travelled);
                window.scrollBy(0, delta); travelled += delta;
                await new Promise((resolve) => requestAnimationFrame((t) => {
                    gaps.push(t - last); last = t; resolve(null); }));
            }
            return {gaps, start, end: window.scrollY,
                    viewport: innerHeight};
        }""", {"rows": 2_000, "step": 10})


def test_tc_ui_106_page_size_one_still_works(served_scale, monkeypatch):
    monkeypatch.setenv("HARNESS_UI_PAGE_SIZE", "1")
    origin, world = served_scale["origin"], served_scale["world"]
    with spa.spa_page(origin, viewport=DESKTOP) as (page, _log):
        page.goto(f"{origin}/#/logs?scope=term", wait_until="networkidle")
        page.locator(".decision-row").first.wait_for(state="visible")
        assert page.locator(".decision-row").count() == 1
        assert _text(page.locator(".decision-list-foot .decision-muted").first.inner_text()) \
            == "Showing 1 answer of 10000."
        with page.expect_response(
                lambda response: "/api/v1/ai-decisions" in response.url
                and "cursor=" in response.url):
            page.get_by_role("button", name="Load more").click()
        page.wait_for_function(
            "() => document.querySelectorAll('.decision-row').length === 2")
        assert _text(page.locator(".decision-list-foot .decision-muted").first.inner_text()) \
            == "Showing 2 answers of 10000."

        page.goto(f"{origin}/#/results/questions?question=S_Q1", wait_until="networkidle")
        page.locator(".answer-row").first.wait_for(state="visible")
        assert page.locator(".answer-row").count() == 1, (
            f"page size 1 renders {page.locator('.answer-row').count()} grade rows")
        read = _get_json(served_scale["port"],
                         f"/api/v1/results/questions?run_id={world.run_id}&question=S_Q1"
                         "&cursor=1")
        assert len(read["rows"]) == 1 and read["filter_counts"]["all"] == \
            sw.ANSWERS_PER_QUESTION


# --- TC-UI-107: motion ------------------------------------------------------------------------

#: Every non-zero `transition-duration` the sheets compute. A zero duration is "no
#: transition", not an off-token value; animation durations are not transitions and are held
#: by the reduced-motion arm instead.
DURATION_PROBE_JS = r"""
(tokens) => {
  const allowed = new Set(tokens);
  const seconds = (value) => {
    const parts = String(value).split(',').map((part) => part.trim()).filter(Boolean);
    return parts.map((part) => part.endsWith('ms')
        ? parseFloat(part) / 1000 : parseFloat(part));
  };
  const desc = (el) => el.tagName.toLowerCase()
      + (el.id ? '#' + el.id : '')
      + (typeof el.className === 'string' && el.className.trim()
          ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const problems = [];
  for (const el of document.querySelectorAll('*')) {
    for (const value of seconds(getComputedStyle(el).transitionDuration)) {
      if (value > 0 && !allowed.has(value)) {
        problems.push({element: desc(el), property: 'transitionDuration', value: value});
      }
    }
  }
  return problems;
}
"""


def test_tc_ui_107_every_duration_is_a_token_at_most_320ms(served):
    tokens = spa.load_tokens()["duration"]
    allowed = sorted(float(value.removesuffix("ms")) / 1000 for value in tokens.values())
    assert allowed and max(allowed) <= 0.320, tokens
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            for problem in page.evaluate(DURATION_PROBE_JS, allowed):
                problems.append(f"{route}: {problem['element']} {problem['property']} "
                                f"{problem['value']:.3f}s is not a duration token")
    _fail("TC-UI-107 / NFR-UI-13", problems)


def test_tc_ui_107_reduced_motion_leaves_no_animation(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        page.emulate_media(reduced_motion="reduce")
        for route in ("/", "/monitor"):
            _open(page, served["origin"], route, served["world"])
            running = page.evaluate("() => document.getAnimations().length")
            if running:
                problems.append(f"{route}: {running} animation(s) run under reduced motion "
                                f"(the run ring)")
        _open(page, served["origin"], "/", served["world"])
        page.get_by_role("button", name=re.compile(r"^Help$")).first.click()
        page.locator(".help-panel").wait_for(state="visible")
        drawer = page.evaluate("() => document.getAnimations().length")
        if drawer:
            problems.append(f"the Help drawer: {drawer} animation(s) run under reduced motion")

        # The probe can see an animation: a fixture that animates is reported.
        page.add_style_tag(content="""
            @keyframes t20-probe { from { opacity: 0.2; } to { opacity: 1; } }
            .t20-probe { animation: t20-probe 1s linear infinite; }
        """)
        page.evaluate("""() => { const el = document.createElement('div');
            el.className = 't20-probe'; el.textContent = 'probe';
            document.querySelector('main').append(el); }""")
        injected = page.evaluate("() => document.getAnimations().length")
        if injected == 0:
            problems.append("the animation probe did not see an injected CSS animation")
    _fail("TC-UI-107 / NFR-UI-13 reduced motion", problems)


# --- TC-LIVE-UI-04: the phone walk ------------------------------------------------------------


def _one_scroll_visible(page: Any, locator: Any) -> None:
    """The target is inside the phone's viewport after at most one scroll, and the page
    still does not scroll sideways once there."""
    locator.first.scroll_into_view_if_needed(timeout=spa.STEP_TIMEOUT_MS)
    box = locator.first.bounding_box()
    assert box is not None, f"{locator} has no box"
    width, height = page.evaluate("[innerWidth, innerHeight]")
    assert box["x"] >= 0 and box["x"] + box["width"] <= width + 1, (box, width)
    assert box["y"] >= -1 and box["y"] + box["height"] <= height + 1, (box, height)
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")


def test_tc_live_ui_04_the_phone_walk_rows_1_7_and_7b(served_walk):
    world, origin, port = served_walk["world"], served_walk["origin"], served_walk["port"]
    with spa.spa_page(origin, viewport=PHONE) as (page, log):
        # The phone flow graph, before the walk creates a second class: stage 1 Done with
        # the selected class's own student count. (The delta's "4 students" is the created
        # class's count; the class screen's summary below asserts that four.)
        vs.open_route(page, origin, "/")
        stage = _text(page.locator(".flow-graph li.stage").first.inner_text())
        assert "Create the class" in stage and "Done" in stage, stage
        assert "5 students" in stage, f"row 1: the flow graph reads {stage!r}"
        _one_scroll_visible(page, page.locator(".flow-graph li.stage").first)

        # Row 1: create the class, and see the toast, the four names, the summary and the
        # class segment.
        vs.open_route(page, origin, "/class")
        page.get_by_role("button", name="New class").click()
        dialog = page.get_by_role("dialog")
        dialog.wait_for()
        dialog.get_by_label("Class name").fill("eng7-class")
        dialog.locator('input[name="consent"][value="synthetic"]').check()
        dialog.get_by_label("One student per line").fill("\n".join(WALK_STUDENTS))
        dialog.get_by_role("button", name="Make the class").click()
        page.wait_for_function(
            "() => /Class eng7-class is ready/.test(document.body.innerText)")
        main = _text(page.locator("main").inner_text())
        assert "Class eng7-class" in main, main[:600]
        assert "eng7-class 4 students" in main, main[:600]
        assert "4 students on the list" in main, main[:600]
        for name in WALK_STUDENTS:
            assert name in main, f"row 1: {name} is not in the class"
        assert main.count("No paper yet") >= len(WALK_STUDENTS), main[:800]
        page.wait_for_function(
            "() => document.querySelector('header') !== null "
            "&& document.querySelector('header').innerText.includes('eng7-class')",
            timeout=spa.STEP_TIMEOUT_MS)
        _one_scroll_visible(page, page.get_by_text("4 students on the list", exact=False))

        # Back to the graded class for rows 7 and 7b.
        vs.open_route(page, origin, "/class")
        page.get_by_role("button", name=f"Work with class {vw.COHORT_ID}").click()
        page.get_by_role("heading", level=2, name=f"Class {vw.COHORT_ID}").wait_for()

        # Row 7: the Results overview's confidence tile, the students' totals and the R66
        # footer, each inside one scroll at 390.
        vs.open_route(page, origin, "/results")
        _one_scroll_visible(page, page.get_by_text("Confidence in the grades"))
        _one_scroll_visible(page, page.get_by_text("89%", exact=False))
        _one_scroll_visible(page, page.get_by_text("High 9 · Medium 4 · Low 2", exact=False))
        _one_scroll_visible(page, page.get_by_text("Graded on your rubric", exact=False))
        page.get_by_role("tab", name=re.compile(r"^Students")).click()
        page.wait_for_timeout(300)
        students_table = page.locator('table.data-table').first
        for name, total in ((vw.AMARA, "7 / 8"), (vw.INES, "5 / 8"),
                            (vw.JONAS, "3 / 8"), (vw.KEIKO, "8 / 8")):
            _one_scroll_visible(page, page.locator("main").get_by_text(name, exact=False))
            row = students_table.locator("tbody tr").filter(has_text=name).first
            row_text = _text(row.inner_text())
            assert total in row_text, f"row 7: {name}'s row reads {row_text!r}, not {total}"
            assert vw.EXPECTED_GRADES[name] in row_text, row_text
            labels = row.locator("[data-label]").evaluate_all(
                "els => els.map((el) => el.getAttribute('data-label'))")
            assert "Lowest confidence" in labels, labels
            assert {"Q1", "Q2", "Q3"} <= set(labels), labels

        # Row 7b: the review queue's votes and confidences, then Accept and Change.
        queue = vs.review_queue(port)
        items = [entry for entry in queue["entries"] if entry["kind"] == "item"]
        assert len(items) >= 2, "fixture: fewer than two review items to act on"
        vs.open_route(page, origin, "/review")
        first = page.locator(".review-item").first
        assert first.locator(".vote-dots").count() == 1
        assert first.locator(".review-grader").count() >= 1
        assert first.locator(".review-final [role=meter]").count() == 1
        accepted_name = items[0]["full_name"]
        with page.expect_response(
                lambda response: "/api/v1/actions/review-action" in response.url):
            first.get_by_role("button", name="Accept").click()
        page.wait_for_timeout(500)

        card = page.locator(".review-item").first
        assert card.count() == 1, "the queue emptied before the Change arm"
        changed_name = _text(card.locator(".review-item-head").inner_text()).split(" · ")[0]
        chosen = next(level for level in items[1]["levels"]
                      if level != items[1]["proposed_band"])
        card.locator(
            f"fieldset.review-levels input[type=radio][value='{chosen}']").check()
        with page.expect_response(
                lambda response: "/api/v1/actions/review-action" in response.url):
            card.get_by_role("button", name="Change").click()
        page.wait_for_timeout(500)

        # After the actions: "Confirmed by you" beside the pre-review confidence on the
        # accepted student's page, and "Changed by you" on the changed one.
        accepted = vs.student_detail(port, world, accepted_name)
        before = [cell["confidence_before_review"] for cell in accepted["criteria"]
                  if cell["teacher_action"] == "accepted"
                  and cell["confidence_before_review"] is not None]
        assert before, f"the accept left no pre-review confidence for {accepted_name}"
        page.goto(f"{origin}/#/results/students/{world.submissions[accepted_name]}",
                  wait_until="networkidle")
        spa.wait_for_screen(page)
        _settle(page)
        confirmed = page.locator(".criterion-confirmed")
        assert confirmed.count() >= 1, "no 'Confirmed by you' on the accepted student's page"
        texts = [_text(element.inner_text()) for element in confirmed.all()]
        assert any("Confirmed by you" in text for text in texts), texts
        assert any(vs.confidence_pct(value) in text for value in before for text in texts), (
            f"no 'Confirmed by you' line carries the AI's pre-review figure "
            f"{[vs.confidence_pct(value) for value in before]}: {texts}")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

        changed = vs.student_detail(port, world, changed_name)
        assert any(cell["teacher_action"] == "changed" for cell in changed["criteria"]), (
            f"the change did not land for {changed_name}")
        page.goto(f"{origin}/#/results/students/{world.submissions[changed_name]}",
                  wait_until="networkidle")
        spa.wait_for_screen(page)
        _settle(page)
        assert "Changed by you" in _text(page.locator("main").inner_text())
        assert not log.foreign_requests(), log.foreign_requests()
