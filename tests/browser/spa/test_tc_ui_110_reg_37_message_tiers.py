"""T8 (#1087) — TC-UI-110, one message tier per event, and TC-REG-37 (VI-031),
`console_visual_test_plan.md` §3.10 and §3.16.

* **TC-UI-110** (FR-UI-14, FR-UI-24):
  - every A-type action's outcome is one tier: a toast (`.toast`), or for a refusal on a field
    an inline error — never a toast plus a `.outcome-banner` carrying the same sentence;
  - the toast is inside 1280×720 and inside 375 px wide;
  - the toast never covers the next visible primary;
  - `.outcome-banner` is a persistent condition's tier, not an action's, and its box
    intersects no other element;
  - a loading region shows a skeleton (`.skeleton`);
  - an empty state shows an illustration and an action (`.empty-state`).
* **TC-REG-37** (VI-031): no `.outcome-banner` and no toast box intersects a table row's, at
  the top and at the bottom of every route that has either.

World: the VIS world on a real loopback console, zero egress. The action walk presses the
visible A-type controls (top-level and the ones inside an opened ⋯ menu) the same way TC-UI-25
does; menu-hosted entries the VIS world's states do not show are that census's, not this one's.

**Written-ahead status.** The issue says `no`. On `console-visual-audit` the toast, its
viewport rule and the banner rule pass; the empty-state rule is red because no screen has
migrated to `EmptyState` yet (the kit component exists but nothing renders it). The case names
carry no marker — this is a defect measurement, and browser cases are outside `TEST_CMD` on
their `integration` marker.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa
from tests.support import visual_census as vc, visual_world as vw
from tests.support.impl import require_path

pytestmark = [pytest.mark.browser, pytest.mark.integration]

DESKTOP = {"width": 1280, "height": 900}
BUDGET = {"width": 1280, "height": 720}
PHONE = {"width": 375, "height": 812}


@pytest.fixture
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-tiers")) as world:
        yield world


def _open(page: Any, origin: str, route: str, world: Any) -> None:
    page.goto(f"{origin}/#{vc.concrete(route, world.submissions[vw.AMARA])}",
              wait_until="networkidle")
    spa.wait_for_screen(page)
    page.wait_for_timeout(40)


def _fail(case: str, problems: list[str]) -> None:
    assert not problems, f"{case}: {len(problems)} problem(s)\n  " + "\n  ".join(
        dict.fromkeys(problems))


_TOAST_PROBE = """() => ({
  toasts: [...document.querySelectorAll('.toast')].map((t) => {
    const r = t.getBoundingClientRect();
    return {text: t.innerText.trim(), box: [r.left, r.top, r.right, r.bottom]};
  }),
  banners: [...document.querySelectorAll('.outcome-banner')].map((b) => {
    const r = b.getBoundingClientRect();
    return {text: b.innerText.trim(), role: b.getAttribute('role'),
            inToastHost: !!b.closest('.toast-host'),
            box: [r.left, r.top, r.right, r.bottom]};
  }),
  inline: [...document.querySelectorAll('main [role=alert], main .inline-note')]
    .filter((el) => el.getBoundingClientRect().height > 0)
    .map((el) => ({text: el.innerText.trim(),
                   field: !!el.closest('.field, .class-field, .settings-row, form')})),
  primaries: [...document.querySelectorAll('.button-primary')]
    .filter((el) => el.getBoundingClientRect().height > 0)
    .map((el) => { const r = el.getBoundingClientRect(); return {text: el.innerText.trim(),
      box: [r.left, r.top, r.right, r.bottom]}; }),
})"""


def _overlaps(a: list[float], b: list[float]) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _clear_toasts(page: Any) -> None:
    """An action's toast is transient; the next event must be measured against an empty
    stack, not a predecessor's toast."""
    if page.locator(".toast-clear").count():
        page.locator(".toast-clear").click()
    for _ in range(20):
        if page.locator(".toast").count() == 0:
            return
        page.wait_for_timeout(250)


def _press_event(page: Any, route: str, origin: str, world: Any,
                 act: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run one event from a fresh screen; return (facts before, facts after). The toast stack
    is cleared first, so any toast afterwards is this event's; an inline error counts only
    when its text is new (a screen can carry a standing field note)."""
    _open(page, origin, route, world)
    _clear_toasts(page)
    before = page.evaluate(_TOAST_PROBE)
    existing = {entry["text"] for entry in before["inline"]}
    act(page)
    for _ in range(24):
        facts = page.evaluate(_TOAST_PROBE)
        if facts["toasts"] or any(entry["text"] not in existing for entry in facts["inline"]):
            return before, facts
        page.wait_for_timeout(250)
    return before, page.evaluate(_TOAST_PROBE)


def _accept(page: Any) -> None:
    page.get_by_role("button", name="Accept").first.click()


def _skip_examples(page: Any) -> None:
    page.get_by_role("button", name="Skip this step").click()


def _start_run(page: Any) -> None:
    page.get_by_role("button", name="Start a new grading run").click()
    page.locator("dialog[open]").wait_for(state="visible")
    page.locator("dialog[open]").get_by_role("button", name="Start", exact=True).click()


def _add_students(page: Any) -> None:
    page.get_by_role("button", name="Add students").click()
    dialog = page.locator("dialog[open]")
    dialog.wait_for(state="visible")
    dialog.locator("textarea").fill("Zoe Adams\n")
    dialog.get_by_role("button", name="Add them").click()


def _set_review_window(page: Any) -> None:
    page.locator('[aria-haspopup=menu][aria-label="Grading settings"]').click()
    page.wait_for_timeout(100)
    page.locator("[role=menuitem]").filter(has_text="Review window").first.click()
    page.locator("#review-hours").fill("24")
    page.get_by_role("button", name="Set the review window").click()
    page.locator("dialog[open]").wait_for(state="visible")
    page.locator("dialog[open]").get_by_role("button", name="Set it").click()


#: The VIS world's reachable A-type events: one direct action per screen shape (a list action,
#: a costed skip, a run start, a form confirm and a settings confirm). The full action surface
#: is TC-UI-25's census; this case's oracle is the tier each event lands in.
EVENTS = (
    ("/review", _accept),
    ("/package/examples", _skip_examples),
    ("/run", _start_run),
    ("/class", _add_students),
    ("/results", _set_review_window),
)


def test_tc_ui_110_each_action_shows_exactly_one_message_tier(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=BUDGET) as (page, log):
        for route, act in EVENTS:
            before = len([url for url in log.api_requests() if "/api/v1/actions/" in url])
            before_facts, facts = _press_event(
                page, route, served["origin"], served["world"], act)
            after = len([url for url in log.api_requests() if "/api/v1/actions/" in url])
            existing = {entry["text"] for entry in before_facts["inline"]}
            inline = [entry for entry in facts["inline"] if entry["text"] not in existing]
            toasts, banners = facts["toasts"], facts["banners"]
            same_banner = [b for b in banners if any(t["text"] and t["text"] == b["text"]
                                                     for t in toasts)]
            if after == before:
                problems.append(f"{route}: the event posted no action")
            if toasts and inline:
                problems.append(f"{route}: the event showed a toast and an inline error")
            if not toasts and not inline:
                problems.append(f"{route}: the event showed neither a toast nor an inline error")
            if inline and not all(entry["field"] for entry in inline):
                problems.append(f"{route}: the inline error is not attached to a field: "
                                f"{inline}")
            if toasts and same_banner:
                problems.append(f"{route}: the event showed a toast and a banner with the "
                                f"same text")
            if any(b["role"] == "status" or b["inToastHost"] for b in banners):
                problems.append(f"{route}: the event left its outcome in a banner")
    _fail("TC-UI-110 / FR-UI-14, FR-UI-24", problems)


def test_tc_ui_110_the_toast_is_inside_the_viewport_at_1280_and_375(served):
    problems: list[str] = []
    for viewport in (BUDGET, PHONE):
        with spa.spa_page(served["origin"], viewport=viewport) as (page, _log):
            _open(page, served["origin"], "/review", served["world"])
            page.get_by_role("button", name="Accept").first.click()
            page.locator(".toast").first.wait_for(state="visible")
            facts = page.evaluate(_TOAST_PROBE)
            for toast in facts["toasts"]:
                left, top, right, bottom = toast["box"]
                if left < 0 or top < 0 or right > viewport["width"] or bottom > viewport["height"]:
                    problems.append(f"@{viewport['width']}px the toast {toast['text']!r} is "
                                    f"outside the viewport {toast['box']}")
    _fail("TC-UI-110 / FR-UI-24 toast viewport", problems)


def test_tc_ui_110_the_toast_never_covers_the_next_primary(served):
    problems: list[str] = []
    for viewport in (BUDGET, PHONE):
        with spa.spa_page(served["origin"], viewport=viewport) as (page, _log):
            _open(page, served["origin"], "/review", served["world"])
            page.get_by_role("button", name="Accept").first.click()
            page.locator(".toast").first.wait_for(state="visible")
            facts = page.evaluate(_TOAST_PROBE)
            for toast in facts["toasts"]:
                for primary in facts["primaries"]:
                    if _overlaps(toast["box"], primary["box"]):
                        problems.append(f"@{viewport['width']}px the toast {toast['text']!r} "
                                        f"covers the primary {primary['text']!r}")
    _fail("TC-UI-110 / FR-UI-24 toast placement", problems)


_BANNER_OVERLAP_PROBE = """() => {
  const visible = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  return [...document.querySelectorAll('.outcome-banner')].filter(visible).map((el) => {
    const r = el.getBoundingClientRect();
    const hits = [...document.querySelectorAll('body *')].filter((other) => {
      if (other === el || el.contains(other) || other.contains(el)) return false;
      if (!visible(other)) return false;
      const o = other.getBoundingClientRect();
      if (!(o.left < r.right && o.right > r.left && o.top < r.bottom && o.bottom > r.top)) return false;
      // A banner scrolled under the sticky top bar is covered by it, like any content; the
      // fault is a banner drawn over the bar.
      const bar = other.closest('.context-header');
      if (!bar) return true;
      const b = bar.getBoundingClientRect();
      const top = document.elementFromPoint((Math.max(r.left, b.left) + Math.min(r.right, b.right)) / 2,
        Math.max(0, (Math.max(r.top, b.top) + Math.min(r.bottom, b.bottom)) / 2));
      return !!top && el.contains(top);
    }).slice(0, 5).map((other) => other.tagName.toLowerCase() + '.' +
      String(other.className).trim().replace(/\\s+/g, '.'));
    return {text: el.innerText.trim(), role: el.getAttribute('role'),
            inToastHost: !!el.closest('.toast-host'), hits,
            box: [r.left, r.top, r.right, r.bottom]};
  });
}"""


def test_tc_ui_110_outcome_banners_are_persistent_and_overlap_nothing(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            top: list[str] = []
            for scroll in (0, 10000):
                page.mouse.wheel(0, scroll)
                page.wait_for_timeout(150)
                for banner in page.evaluate(_BANNER_OVERLAP_PROBE):
                    where = f"{route} (scroll {scroll})"
                    if banner["role"] == "status" or banner["inToastHost"]:
                        problems.append(f"{where}: the banner is an action's outcome")
                    if banner["hits"]:
                        problems.append(f"{where}: the banner {banner['text'][:40]!r} overlaps "
                                        f"{banner['hits']}")
                    if scroll == 0:
                        top.append(banner["text"])
            if top:
                # A persistent condition survives a reload; an action's outcome does not.
                page.reload(wait_until="networkidle")
                spa.wait_for_screen(page)
                page.wait_for_timeout(200)
                after = [b["text"] for b in page.evaluate(_BANNER_OVERLAP_PROBE)]
                if sorted(after) != sorted(top):
                    problems.append(f"{route}: the banner did not persist across a reload "
                                    f"({top!r} -> {after!r})")
    _fail("TC-UI-110 / FR-UI-14 banner tier", problems)


def test_tc_ui_110_a_loading_region_shows_a_skeleton(served, monkeypatch):
    """A read held open leaves the screen's content area a skeleton (`Skeleton`), never a
    spinner in mid-content. The delay is put on the *server's* class-roster read, so the
    browser needs no request interception and no route outlives the case."""
    import time

    from aeh.console import api_handler

    original = api_handler.class_roster_read

    def slow_roster(*args: Any, **kwargs: Any) -> Any:
        time.sleep(1.2)
        return original(*args, **kwargs)

    monkeypatch.setattr(api_handler, "class_roster_read", slow_roster)
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        page.goto(f"{served['origin']}/#/class", wait_until="domcontentloaded")
        page.locator("main .skeleton, main .skeleton-line").first.wait_for(
            state="visible", timeout=5000)
        spa.wait_for_screen(page)
        assert not page.locator("main .skeleton").count(), (
            "the skeleton stayed after the read landed")


def test_tc_ui_110_empty_states_show_an_illustration_and_an_action(served):
    """The VIS world has nothing parked and no issues: those screens' empty states are the
    delta's `EmptyState` — an illustration plus one action button."""
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        for route in ("/parked", "/issues"):
            _open(page, served["origin"], route, served["world"])
            facts = page.evaluate("""() => [...document.querySelectorAll('.empty-state')]
                .filter((el) => el.getBoundingClientRect().height > 0)
                .map((el) => ({art: !!el.querySelector('.empty-art svg, .empty-art img'),
                               action: !!el.querySelector('.empty-action button, '
                                                          + '.empty-action a')}))""")
            if not facts:
                problems.append(f"{route}: no .empty-state renders")
                continue
            if not any(f["art"] for f in facts):
                problems.append(f"{route}: the empty state has no illustration")
            if not any(f["action"] for f in facts):
                problems.append(f"{route}: the empty state has no action")
    _fail("TC-UI-110 / FR-UI-14 empty states", problems)


def test_tc_ui_110_the_overlap_predicate_can_fail():
    """Every toast/row and banner/row comparison rests on `_overlaps`. A predicate that
    cannot go red would make TC-REG-37 vacuous."""
    assert _overlaps([0, 0, 10, 10], [5, 5, 15, 15])
    assert _overlaps([5, 5, 15, 15], [0, 0, 10, 10])
    assert not _overlaps([0, 0, 10, 10], [10, 0, 20, 10])  # touching, not intersecting
    assert not _overlaps([0, 0, 10, 10], [0, 12, 10, 20])


# --- TC-REG-37, VI-031 ---------------------------------------------------------------------------

_ROWS_PROBE = """() => {
  const visible = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const box = (el) => { const r = el.getBoundingClientRect();
                        return [r.left, r.top, r.right, r.bottom]; };
  return {
    surfaces: [...document.querySelectorAll('.outcome-banner, .toast')].filter(visible)
      .map((el) => ({what: el.className, box: box(el)})),
    rows: [...document.querySelectorAll('li.result-row, tr.job-row, table tr')]
      .filter(visible).map(box),
  };
}"""


def test_tc_reg_37_no_banner_or_toast_box_intersects_a_table_row(served):
    """VI-031: a sticky banner cut a student row in half. The toast arm is armed on `/class`
    (rename a student, so the screen keeps its table and raises a toast); the banner arm
    walks every route at the top and the bottom."""
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=BUDGET) as (page, _log):
        _open(page, served["origin"], "/class", served["world"])
        page.locator('[aria-haspopup=menu][aria-label="More actions for Amara Okafor"]').click()
        page.wait_for_timeout(100)
        page.locator("[role=menuitem]").filter(has_text="Correct name").first.click()
        dialog = page.locator("dialog[open]")
        dialog.wait_for(state="visible")
        dialog.locator("input").first.fill("Amara Okafo")
        dialog.get_by_role("button", name="Save").click()
        page.locator(".toast").first.wait_for(state="visible")
        facts = page.evaluate(_ROWS_PROBE)
        if not facts["surfaces"] or not facts["rows"]:
            problems.append("the toast arm is vacuous: no toast or no rows on /class")
        for surface in facts["surfaces"]:
            for row in facts["rows"]:
                if _overlaps(surface["box"], row):
                    problems.append(f"/class: {surface['what'].split()[0]} intersects a row")
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            for scroll in (0, 10000):
                page.mouse.wheel(0, scroll)
                page.wait_for_timeout(150)
                facts = page.evaluate(_ROWS_PROBE)
                for surface in facts["surfaces"]:
                    for row in facts["rows"]:
                        if _overlaps(surface["box"], row):
                            problems.append(f"{route} (scroll {scroll}): "
                                            f"{surface['what'].split()[0]} intersects a row "
                                            f"{row}")
    _fail("TC-REG-37 / VI-031 / FR-UI-14", problems)
