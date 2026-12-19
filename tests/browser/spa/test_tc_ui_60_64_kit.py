"""T8 (#1087) — the Daymark kit on the live console: TC-UI-60's render half, TC-UI-61,
TC-UI-62, TC-UI-63 and TC-UI-64's text census (`console_visual_test_plan.md` §3.2).

* **TC-UI-60** — the semantic classes the suites read each still render on some route, with
  the Help drawer open and a toast raised (the two that need an interaction).
* **TC-UI-61** — one visible primary per region (the nearest of `main`/`section`/`article`/
  `aside`/`dialog`/`form`/`li`/`tr`, so a review card or table row is its own region); every
  disabled primary in `brandDisabled` with an `aria-describedby` whose text is directly beneath
  it; button heights 32/40/48, and ≥ 44 px at 390 px. **Negative:** the Review draft's Approve
  is disabled with its reason.
* **TC-UI-62** — every confirmation is modal: `dialog[open]`, `:modal`, the `scrim` backdrop,
  focus inside, Tab wrapping, Esc returning focus, the action-named confirm, the danger
  variant naming its consequence, and no inline card. **Adversarial (RK-7):** Enter on the page
  behind the Delete-class dialog deletes nothing.
* **TC-UI-63** — overflow menus: `aria-expanded`, arrow keys, Esc, every item a `button.button`,
  destructive items last after a divider, and row triggers sharing one right edge.
* **TC-UI-64** — the text census: no route shows `(s)`, six-decimal money or an ISO date.

World: the VIS world (`tests/support/visual_world.py`) on a real loopback console, zero egress.
TC-UI-62's danger variant runs on the clarity world's AF-09 draft, because the VIS world's
Delete-class is disabled (its class is graded) and a draft's Remove is the danger confirm that
world can open.

**Written-ahead status.** The issue says `no`. Measured on `console-visual-audit` the screen
rebuild is incomplete, so several cases are red against the shipped bundle, each for a named
reason: /review carries five visible primaries, most buttons are 38/42 px rather than the
kit's 32/40/48, some disabled primaries have no `aria-describedby`, the dialog kit opens with
`show()` (not `showModal()`) so `:modal` is false and Tab escapes the dialog, and a menu whose
items are all disabled cannot be closed with Esc. The case names carry no `writtenahead`
marker: these are defects the case exists to catch, not tests waiting on a story, and a red
browser case is outside `TEST_CMD` on its `integration` marker. Fixing the kit is a code
story's work; this file is the measurement.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import clarity_browser, reading_world as rw, spa
from tests.support import visual_census as vc, visual_world as vw
from tests.support.impl import require_path

pytestmark = [pytest.mark.browser, pytest.mark.integration]

DESKTOP = {"width": 1280, "height": 900}
BUDGET_VIEWPORT = {"width": 1280, "height": 720}
PHONE = {"width": 390, "height": 844}
SETTLE_MS = int(os.environ.get("HARNESS_UI_SETTLE_MS", "400"))


def _rgb(value: str) -> str:
    return "rgb({}, {}, {})".format(*vc.hex_to_rgb(value))


#: The token table is the oracle: the disabled primary's fill and the backdrop's colour.
BRAND_DISABLED = _rgb(spa.load_tokens()["color"]["brandDisabled"])
SCRIM = spa.load_tokens()["color"]["scrim"]


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-kit")) as world:
        yield world


@pytest.fixture(scope="module")
def draft_served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with clarity_browser.serve_eng7_world(
            tmp_path_factory.mktemp("vis-kit-draft"), None, None) as world:
        yield world


def _settle(page: Any) -> None:
    page.wait_for_function(
        """(ms) => { const m = document.querySelector('main'); if (!m) return false;
            const sig = m.innerText.length + ':' + m.querySelectorAll('*').length;
            const now = performance.now();
            if (window.__t8sig !== sig) { window.__t8sig = sig; window.__t8at = now; return false; }
            return now - window.__t8at >= ms; }""", arg=SETTLE_MS, polling=100)


def _open(page: Any, origin: str, route: str, world: Any) -> None:
    path = vc.concrete(route, world.submissions[vw.AMARA])
    # Pin the subject through the address (CT-UI-07): a later test in the file may have made
    # another class, and the class screen must not default to it.
    query = "" if "?" in path else f"?class={world.cohort_id}&run={world.run_new}"
    page.goto(f"{origin}/#{path}{query}", wait_until="networkidle")
    spa.wait_for_screen(page)
    _settle(page)


def _fail(case: str, problems: list[str]) -> None:
    assert not problems, f"{case}: {len(problems)} problem(s)\n  " + "\n  ".join(
        dict.fromkeys(problems))


# --- TC-UI-60, the render half -------------------------------------------------------------------

_CLASS_PROBE = """() => {
  const visible = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const has = (sel) => [...document.querySelectorAll(sel)].some(visible);
  return {button: has('button.button'), primary: has('button.button-primary'),
          badge: has('span.badge'), toast: has('.toast'), toastHost: has('.toast-host'),
          resultRow: has('tr.result-student'), jobRow: has('tr.job-row'),
          helpPanel: has('aside.help-panel'), gradeFooter: has('.grade-footer')};
}"""

REQUIRED_CLASSES = ("button", "primary", "badge", "toast", "toastHost", "resultRow", "jobRow",
                    "helpPanel", "gradeFooter")


def test_tc_ui_60_each_semantic_class_still_renders_on_a_route(served):
    seen: dict[str, str] = {}
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            for name, present in page.evaluate(_CLASS_PROBE).items():
                if present and name not in seen:
                    seen[name] = route
        # `aside.help-panel` only exists with the Help drawer open.
        _open(page, served["origin"], "/results", served["world"])
        # The students' rows are the Students tab's; Results opens on the Overview.
        page.get_by_role("tab", name="Students").click()
        if page.evaluate(_CLASS_PROBE)["resultRow"]:
            seen.setdefault("resultRow", "/results (Students)")
        page.locator("button.help-button").click()
        page.locator("aside.help-panel").wait_for(state="visible")
        if page.evaluate(_CLASS_PROBE)["helpPanel"]:
            seen.setdefault("helpPanel", "/results (Help open)")
        page.keyboard.press("Escape")
        # A toast exists only after an action raises one.
        _open(page, served["origin"], "/review", served["world"])
        page.get_by_role("button", name="Accept").first.click()
        page.locator(".toast").first.wait_for(state="visible")
        after_toast = page.evaluate(_CLASS_PROBE)
        for name in ("toast", "toastHost"):
            if after_toast[name]:
                seen.setdefault(name, "/review (after Accept)")
    missing = [name for name in REQUIRED_CLASSES if name not in seen]
    _fail("TC-UI-60 / FR-UI-66", [
        f"the semantic class {name!r} renders on no route" for name in missing])


# --- TC-UI-61, one primary per region ------------------------------------------------------------

_PRIMARY_PROBE = """() => {
  const visible = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const primaries = [...document.querySelectorAll('.button-primary')].filter(visible)
    .map((el) => {
      const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
      const id = el.getAttribute('aria-describedby');
      const d = id ? document.getElementById(id) : null;
      const dr = d ? d.getBoundingClientRect() : null;
      return {text: el.innerText.trim(), disabled: el.disabled === true,
              bg: cs.backgroundColor, h: r.height, bottom: r.bottom, left: r.left,
              describedby: id, descText: d ? d.innerText.trim() : null,
              descVisible: !!(dr && dr.width > 0 && dr.height > 0 &&
                              getComputedStyle(d).visibility !== 'hidden'),
              descBelow: !!(dr && dr.top >= r.bottom - 1 && dr.top - r.bottom <= 24 &&
                            dr.left < r.right && dr.right > r.left)};
    });
  const regions = (() => {
    // The nearest enclosing region, so a review card or a table row is its own region and the
    // per-row primaries (FR-UI-90, FR-UI-97) are one each. TC-UI-61 defines the boundary set.
    const counts = new Map();
    for (const el of document.querySelectorAll('.button-primary')) {
      if (!visible(el)) continue;
      const region = el.closest('main, section, article, aside, dialog, form, li, tr');
      counts.set(region, (counts.get(region) || 0) + 1);
    }
    return [...counts.entries()].map(([el, n]) => ({
      tag: el ? el.tagName.toLowerCase() : 'document',
      label: el ? (el.getAttribute('aria-label') || '') : '', n}));
  })();
  const buttons = [...document.querySelectorAll('button, a.button, .button-primary')]
    .filter(visible).map((el) => ({text: el.innerText.trim().slice(0, 40),
      h: el.getBoundingClientRect().height,
      // FR-UI-67's 32/40/48 scale is the kit Button's three sizes; every `.button` is one.
      kit: el.classList.contains('button')}));
  return {primaries, regions, buttons};
}"""


def _primary_problems(facts: dict[str, Any], where: str) -> list[str]:
    problems = []
    for region in facts["regions"]:
        if region["n"] > 1:
            problems.append(f"{where}: {region['tag']}"
                            f"{'[' + region['label'] + ']' if region['label'] else ''} holds "
                            f"{region['n']} visible primaries")
    for primary in facts["primaries"]:
        if not primary["disabled"]:
            continue
        if primary["bg"] != BRAND_DISABLED:
            problems.append(f"{where}: the disabled primary {primary['text']!r} is "
                            f"{primary['bg']}, not brandDisabled")
        if not primary["describedby"]:
            problems.append(f"{where}: the disabled primary {primary['text']!r} has no "
                            f"aria-describedby")
        elif not primary["descText"]:
            problems.append(f"{where}: {primary['text']!r}'s describedby target is empty")
        elif not primary["descVisible"]:
            problems.append(f"{where}: {primary['text']!r}'s reason is not visible")
        elif not primary["descBelow"]:
            problems.append(f"{where}: {primary['text']!r}'s reason is not directly below it")
    for button in facts["buttons"]:
        # The three kit sizes are the Button component's (every one carries `.button`); a
        # table's sort control or a sidebar group label is not a Button and is held only by
        # the phone touch-target rule.
        if not button.get("kit", True):
            continue
        if not any(abs(button["h"] - allowed) <= 0.5 for allowed in (32, 40, 48)):
            problems.append(f"{where}: a button {button['text']!r} is {button['h']:.0f}px tall, "
                            f"not 32/40/48")
    return problems


def test_tc_ui_61_the_primary_census_can_fail():
    """The census above is a loop over `_primary_problems`; a planted page proves each of
    its four rules reports."""
    planted = {
        "regions": [{"tag": "main", "label": "", "n": 2}],
        "primaries": [{"text": "Go", "disabled": True, "bg": "rgb(0, 0, 0)", "h": 40,
                       "bottom": 10, "left": 0, "describedby": None, "descText": None,
                       "descVisible": False, "descBelow": False}],
        "buttons": [{"text": "Tiny", "h": 20}],
    }
    problems = _primary_problems(planted, "/x")
    assert any("2 visible primaries" in p for p in problems), problems
    assert any("not brandDisabled" in p for p in problems), problems
    assert any("no aria-describedby" in p for p in problems), problems
    assert any("20px tall" in p for p in problems), problems


def test_tc_ui_61_one_visible_primary_per_region_and_kit_button_heights(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            problems += _primary_problems(page.evaluate(_PRIMARY_PROBE), route)
    _fail("TC-UI-61 / FR-UI-67", problems)


def test_tc_ui_61_at_390px_every_button_is_a_44px_touch_target(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=PHONE) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            for button in page.evaluate(_PRIMARY_PROBE)["buttons"]:
                if button["h"] < 44:
                    problems.append(f"{route}: {button['text']!r} is {button['h']:.0f}px tall "
                                    f"at 390px, under 44")
    _fail("TC-UI-61 / FR-UI-67 touch targets", problems)


def test_tc_ui_61_the_review_drafts_approve_names_its_reason(draft_served):
    """The plan's negative: with a question open, Approve is disabled and its reason says
    why, linked by `aria-describedby`. The plan's example wording "Answer 1 more question
    first" is required only when the screen reports exactly one open question — the AF-09
    world carries several, and the screen states that count instead."""
    draft = draft_served["draft"]["package_id"]
    with spa.spa_page(draft_served["origin"], viewport=DESKTOP) as (page, _log):
        page.goto(f"{draft_served['origin']}/#/package/review?package={draft}",
                  wait_until="networkidle")
        spa.wait_for_screen(page)
        _settle(page)
        # While a question is open the page's primary is that question's Send, so Approve is a
        # plain disabled button; its reason is what this case is about.
        button = page.get_by_role("button", name="Approve the package")
        approve = button.first.evaluate("""(el) => {
          const d = document.getElementById(el.getAttribute('aria-describedby') || '-');
          return {disabled: el.disabled, describedby: el.getAttribute('aria-describedby'),
                  descText: d ? d.innerText.trim() : null,
                  descVisible: !!d && d.getClientRects().length > 0};
        }""") if button.count() else None
        body = page.locator("main").inner_text()
    open_questions = re.search(r"(\d+) open questions?", body)
    count = int(open_questions.group(1)) if open_questions else None
    problems = []
    if approve is None:
        problems.append("the Review draft has no visible Approve")
    else:
        if not approve["disabled"]:
            problems.append("Approve is enabled while a question is still open")
        if approve["describedby"] is None or not approve["descVisible"]:
            problems.append("Approve's reason is not linked by a visible aria-describedby")
        else:
            reason = approve["descText"] or ""
            if count == 1 and "Answer 1 more question first" not in reason:
                problems.append(f"with one question open, Approve's reason reads {reason!r}, "
                                f"not 'Answer 1 more question first'")
            if count is not None and (str(count) not in reason
                                      or not re.search(r"question|missing piece", reason)):
                problems.append(f"Approve's reason {reason!r} does not name the {count} open "
                                f"question(s)")
    _fail("TC-UI-61 negative", problems)


# --- TC-UI-62, every confirmation is modal -------------------------------------------------------

_DIALOG_PROBE = """() => {
  const d = document.querySelector('dialog[open]');
  if (d === null) return null;
  const r = d.getBoundingClientRect();
  // Modal: nothing behind it can take focus or a click, except the notification stack.
  const behind = [...document.querySelectorAll('button, a[href], input, select, textarea')]
    .filter((el) => !d.contains(el) && !el.closest('.toast-host') && !el.closest('[inert]'));
  return {open: d.open, modal: behind.length === 0, role: d.getAttribute('role'),
          ariaModal: d.getAttribute('aria-modal'), label: d.getAttribute('aria-label'),
          backdrop: getComputedStyle(d, '::backdrop').backgroundColor,
          fixed: getComputedStyle(d).position === 'fixed',
          inViewport: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
          activeInside: !!(document.activeElement && d.contains(document.activeElement)),
          text: d.innerText, classes: d.className,
          buttons: [...d.querySelectorAll('button')].map((b) => b.innerText.trim()),
          enabled: [...d.querySelectorAll('button:not([disabled])')].map((b) => b.innerText.trim())};
}"""


def _open_confirm(page: Any, opener: Any) -> dict[str, Any]:
    opener()
    page.locator("dialog[open]").wait_for(state="visible")
    facts = page.evaluate(_DIALOG_PROBE)
    assert facts is not None, "the confirmation did not open"
    return facts


def _dialog_problems(facts: dict[str, Any], where: str, *, confirm: str,
                     danger: bool = False, confirm_enabled: bool = True) -> list[str]:
    problems = []
    if not facts["modal"]:
        problems.append(f"{where}: controls behind the dialog are still live")
    if facts["role"] != "dialog" or facts["ariaModal"] != "true":
        problems.append(f"{where}: role={facts['role']!r}, aria-modal={facts['ariaModal']!r}")
    if facts["backdrop"] != SCRIM:
        problems.append(f"{where}: the backdrop is {facts['backdrop']!r}, not the scrim token")
    if not facts["activeInside"]:
        problems.append(f"{where}: focus is not inside the dialog")
    if facts["fixed"] is not True:
        problems.append(f"{where}: the confirmation is not a fixed overlay")
    if not facts["inViewport"]:
        problems.append(f"{where}: the confirmation is outside the viewport")
    if confirm not in facts["buttons"]:
        problems.append(f"{where}: the confirm button {confirm!r} is missing "
                        f"({facts['buttons']!r})")
    elif confirm_enabled and confirm not in facts["enabled"]:
        problems.append(f"{where}: the confirm button {confirm!r} is disabled")
    if danger and "dialog-danger" not in facts["classes"]:
        problems.append(f"{where}: the danger confirm is not the danger variant")
    return problems


def test_tc_ui_62_the_vis_dialogs_are_modal_and_return_focus(served):
    """The confirmation triggers the VIS world can open without another world's state. The
    plan's D→A list is ~20 across every state; the PS9, stopped-run and published-draft
    triggers need the worlds their stories own, so this case covers the set this world shows.
    """
    triggers = (
        ("/class", "correct the name",
         lambda page: (page.locator(
             '[aria-haspopup=menu][aria-label="More actions for Amara Okafor"]').click(),
             page.locator("[role=menuitem]").filter(has_text="Correct name").first.click()),
         "Save", "More actions for Amara Okafor"),
        ("/run", "start a new grading run",
         lambda page: page.get_by_role("button", name="Start a new grading run").click(),
         "Start", "Start a new grading run"),
    )
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=BUDGET_VIEWPORT) as (page, _log):
        for route, what, opener, confirm, focus_back in triggers:
            _open(page, served["origin"], route, served["world"])
            facts = _open_confirm(page, lambda: opener(page))
            problems += _dialog_problems(facts, f"{route} {what}", confirm=confirm)
            # Tab from the last focusable control wraps to the first. A marker attribute
            # identifies the expected landing control, so an input (whose accessible name is
            # not its innerText) cannot make a correct wrap look like a failure.
            wrapped = page.evaluate("""() => {
              const d = document.querySelector('dialog[open]');
              const all = [...d.querySelectorAll(
                'button:not([disabled]), a[href], input:not([disabled]), select, textarea')];
              for (const el of all) el.removeAttribute('data-t8-first');
              if (!all.length) return {found: false};
              all[0].setAttribute('data-t8-first', '1');
              all[all.length - 1].focus();
              return {found: true, first: all[0].outerHTML.slice(0, 80)};
            }""")
            page.keyboard.press("Tab")
            landed = page.evaluate("""() => {
              const a = document.activeElement;
              const d = document.querySelector('dialog[open]');
              return {inside: !!(a && d && d.contains(a)),
                      first: !!(a && a.hasAttribute && a.hasAttribute('data-t8-first'))};
            }""")
            if not landed["inside"] or not landed["first"]:
                problems.append(f"{route}: Tab from the last control did not wrap to the first "
                                f"({wrapped.get('first')!r}; landed inside={landed['inside']}, "
                                f"first={landed['first']})")
            page.keyboard.press("Escape")
            page.locator("dialog[open]").wait_for(state="detached")
            focus = page.evaluate("""() => { const a = document.activeElement;
              if (!a) return null;
              return {name: (a.getAttribute('aria-label') || a.innerText || '')
                .replace(/\\s+/g, ' ').trim() || a.getAttribute('title')}; }""")
            if focus is None or focus["name"] != focus_back:
                problems.append(f"{route}: Esc did not return focus to {focus_back!r} "
                                f"(focus {focus!r})")
            # No confirmation card is left in the content flow (a static `main` dialog is
            # the inline card VI-170 named).
            inline = page.evaluate("""() => [...document.querySelectorAll(
                'main [role=dialog], main dialog')]
              .filter((el) => getComputedStyle(el).position === 'static').length""")
            if inline:
                problems.append(f"{route}: {inline} confirmation card(s) render inline in main")
    _fail("TC-UI-62 / FR-UI-68", problems)


def test_tc_ui_62_the_drafts_remove_is_a_danger_confirm(draft_served):
    draft = draft_served["draft"]["package_id"]
    with spa.spa_page(draft_served["origin"], viewport=BUDGET_VIEWPORT) as (page, _log):
        page.goto(f"{draft_served['origin']}/#/package/edit?package={draft}",
                  wait_until="networkidle")
        spa.wait_for_screen(page)
        _settle(page)
        page.locator('[aria-haspopup=menu][aria-label^="More actions for Question"]').first.click()
        facts = _open_confirm(
            page, lambda: page.locator("[role=menuitem]")
            .filter(has_text="Remove this question").first.click())
        problems = _dialog_problems(facts, "the draft's Remove", confirm="Remove", danger=True)
        if "keep" not in facts["text"].lower() and "cannot be undone" not in facts["text"].lower():
            problems.append(f"the danger text does not name the consequence: {facts['text']!r}")
    _fail("TC-UI-62 danger / FR-UI-68", problems)


def test_tc_ui_62_enter_behind_the_delete_class_dialog_deletes_nothing(served):
    """RK-7: a danger confirm opened without modality is confirmed by an Enter from the page
    behind it. The VIS world's graded class cannot be deleted, so the case makes an empty
    class, opens *its* Delete-class dialog, presses Enter on a page control behind it, and
    re-reads `/api/v1/context` for the class."""
    port, origin = served["port"], served["origin"]
    class_id = "t8-empty-class"
    rw.make_class(port, "Pat Lee\nSam Roy\n", class_id=class_id)
    status, context = rw.request(port, "GET", "/api/v1/context")
    assert status == 200 and class_id in {c["cohort_id"] for c in context["classes"]}, context

    with spa.spa_page(origin, viewport=BUDGET_VIEWPORT) as (page, _log):
        page.goto(f"{origin}/#/class", wait_until="networkidle")
        spa.wait_for_screen(page)
        _settle(page)
        page.locator(f'[aria-haspopup=menu][aria-label="More actions for class {class_id}"]') \
            .click()
        facts = _open_confirm(
            page, lambda: page.locator("[role=menuitem]").filter(has_text="Delete class")
            .first.click())
        problems = _dialog_problems(facts, "the Delete-class dialog", confirm="Delete the class",
                                    danger=True, confirm_enabled=False)
        # Arm the confirmation: typing the class name enables its delete button, so an Enter
        # on the page behind it would delete the class if the dialog were not modal.
        page.locator("dialog[open] input").first.fill(class_id)
        armed = page.locator("dialog[open]").get_by_role("button", name="Delete the class")
        if not (armed.count() and armed.is_enabled()):
            problems.append("the Delete-class confirmation never armed after the typed name")
        page.evaluate("""() => { const d = document.querySelector('dialog[open]');
            const controls = [...d.querySelectorAll('button:not([disabled])')];
            controls[controls.length - 1].focus(); }""")
        page.keyboard.press("Tab")
        if not page.evaluate(
                "() => { const d = document.querySelector('dialog[open]');"
                " return !!(document.activeElement && d && d.contains(document.activeElement)); }"):
            problems.append("the Delete-class dialog: Tab escapes the dialog")
        # An Enter aimed at the page behind: focus cannot leave the dialog, and `/api/v1/
        # context` still lists the class afterwards.
        behind = page.evaluate("""() => {
          const target = [...document.querySelectorAll('main button')]
            .find((b) => b.innerText.trim() === 'Add students');
          if (!target) return false;
          target.focus();
          return document.activeElement === target;
        }""")
        page.keyboard.press("Enter")
        page.wait_for_timeout(400)
        status, after = rw.request(port, "GET", "/api/v1/context")
        if class_id not in {c["cohort_id"] for c in after["classes"]}:
            problems.append(f"Enter behind the dialog deleted {class_id!r}")
        if behind:
            problems.append("a control behind the dialog took focus")
        _fail("TC-UI-62 adversarial / RK-7", problems)


# --- TC-UI-63, overflow menus --------------------------------------------------------------------

def danger_order_problems(classes: list[str], divider_before_danger: bool) -> list[str]:
    """FR-UI-69: destructive items come last, after a divider. A menu of only danger items
    needs no divider; a mixed menu needs one before the first danger item."""
    first = next((index for index, cls in enumerate(classes) if "menu-item-danger" in cls), None)
    if first is None:
        return []
    problems = []
    if any("menu-item-danger" not in cls for cls in classes[first:]):
        problems.append("a non-danger item follows a danger item")
    if first > 0 and not divider_before_danger:
        problems.append("no divider before the first danger item")
    return problems


def _menu_group(trigger: Any) -> tuple[str, float]:
    return trigger.evaluate("""(el) => {
      const table = el.closest('table');
      const list = el.closest('ul, ol');
      const row = el.closest('li, tr');
      const group = table ? 'table:' + (table.getAttribute('aria-label') || '')
        : list ? 'list:' + (list.className || list.tagName) + ':' + (row ? 'row' : '')
        : 'other';
      return [group, el.getBoundingClientRect().right];
    }""")


def test_tc_ui_63_menus_are_buttons_with_keys_and_a_trailing_danger_item(served):
    problems: list[str] = []
    rights: dict[str, list[tuple[str, float]]] = {}
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            triggers = page.locator("[aria-haspopup=menu]")
            for index in range(triggers.count()):
                trigger = triggers.nth(index)
                if not trigger.is_visible():
                    continue
                label = trigger.get_attribute("aria-label")
                in_main = trigger.evaluate("(el) => !!el.closest('main')")
                if trigger.get_attribute("aria-expanded") is None:
                    problems.append(f"{route}: {label!r} has no aria-expanded")
                elif trigger.get_attribute("aria-expanded") != "false":
                    problems.append(f"{route}: {label!r} is aria-expanded "
                                    f"{trigger.get_attribute('aria-expanded')!r} before opening")
                group, right = _menu_group(trigger)
                group = group if group == "other" else f"{route} {group}"
                rights.setdefault(group, []).append((f"{route}:{label}", right))
                # A scroll closes an open menu, so the trigger is brought into view before the
                # click rather than by it.
                trigger.scroll_into_view_if_needed()
                page.wait_for_timeout(120)
                trigger.click()
                page.wait_for_timeout(120)
                if trigger.get_attribute("aria-expanded") != "true":
                    problems.append(f"{route}: {label!r} did not set aria-expanded=true when open")
                items = page.locator("[role=menuitem]")
                names = [items.nth(i).inner_text().strip() for i in range(items.count())]
                classes = [(items.nth(i).get_attribute("class") or "") for i in range(items.count())]
                for name in names:
                    item = items.filter(has_text=name).first
                    if item.evaluate("el => el.tagName.toLowerCase()") != "button":
                        problems.append(f"{route}: the menu item {name!r} is not a <button>")
                    if "button" not in (item.get_attribute("class") or "").split():
                        problems.append(f"{route}: the menu item {name!r} is not a .button")
                    counted = page.evaluate(
                        """(name) => [...document.querySelectorAll(
                             'main button.button, main button.button-primary, [role=menu] button.button')]
                           .some((b) => b.innerText.trim() === name)""", name)
                    if in_main and not counted:
                        problems.append(f"{route}: the menu item {name!r} is not counted by "
                                        f"TC-UI-25's selector")
                    if not any(entry.matches(route, "button", name)
                               for entry in vc.ACTIONS):
                        problems.append(f"{route}: the menu item {name!r} is not in the "
                                        f"delta §5.1 inventory")
                divider_before = True
                first_danger = next(
                    (i for i, cls in enumerate(classes) if "menu-item-danger" in cls), None)
                if first_danger is not None and first_danger > 0:
                    divider_before = items.nth(first_danger).evaluate("""(el) => {
                      const entry = el.closest('.menu-entry');
                      if (!entry) return false;
                      const marker = entry.querySelector('hr.menu-divider');
                      return !!(marker &&
                        (marker.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING));
                    }""")
                problems += [f"{route}: {label!r} — {problem}" for problem in
                             danger_order_problems(classes, divider_before)]
                enabled = [i for i in range(items.count()) if items.nth(i).is_enabled()]
                if len(enabled) > 1:
                    items.nth(enabled[0]).focus()
                    page.keyboard.press("ArrowDown")
                    if not page.evaluate("(n) => document.activeElement.innerText.trim() === n",
                                         names[enabled[1]]):
                        problems.append(f"{route}: ↓ did not move to {names[enabled[1]]!r}")
                    page.keyboard.press("ArrowUp")
                    if not page.evaluate("(n) => document.activeElement.innerText.trim() === n",
                                         names[enabled[0]]):
                        problems.append(f"{route}: ↑ did not move back to {names[enabled[0]]!r}")
                page.keyboard.press("Escape")
                page.wait_for_timeout(120)
                if trigger.get_attribute("aria-expanded") != "false":
                    problems.append(f"{route}: Esc did not close {label!r} "
                                    f"(aria-expanded {trigger.get_attribute('aria-expanded')!r})")
                if not page.evaluate("""(label) => {
                      const a = document.activeElement;
                      return !!(a && a.getAttribute('aria-label') === label); }""", label):
                    problems.append(f"{route}: Esc did not return focus to {label!r}")
    for group, entries in rights.items():
        if group == "other" or len(entries) < 2:
            continue
        values = [right for _, right in entries]
        if max(values) - min(values) > 1:
            problems.append(f"{group}: row action triggers do not share one right edge "
                            f"({sorted(entries)})")
    _fail("TC-UI-63 / FR-UI-69", problems)


def test_tc_ui_63_the_danger_ordering_rule_can_fail():
    assert danger_order_problems(["button", "button menu-item-danger"],
                                 divider_before_danger=True) == []
    assert danger_order_problems(["button menu-item-danger", "button"],
                                 divider_before_danger=False) == [
        "a non-danger item follows a danger item"]
    assert danger_order_problems(["button", "button menu-item-danger"],
                                 divider_before_danger=False) == [
        "no divider before the first danger item"]
    assert danger_order_problems(["button menu-item-danger"],
                                 divider_before_danger=False) == []


# --- TC-UI-64, the text census -------------------------------------------------------------------

FORBIDDEN_TEXT = (
    re.compile(r"\(s\)"),
    re.compile(r"\d\.\d{6} USD"),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
)


def test_tc_ui_64_the_text_patterns_can_fail():
    """VI-015/016/017 in the positive: each pattern finds the defect it is for, and a clean
    sentence passes."""
    assert FORBIDDEN_TEXT[0].search("2 grading run(s)")
    assert FORBIDDEN_TEXT[1].search("cost 0.020000 USD")
    assert FORBIDDEN_TEXT[2].search("started 2026-12-09 at noon")
    for pattern in FORBIDDEN_TEXT:
        assert not pattern.search("2 grading runs, $0.02, 9 Dec 2026, 20:38")


def test_tc_ui_64_no_route_shows_pluralising_money_or_an_iso_date(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            text = page.locator("body").inner_text()
            for pattern in FORBIDDEN_TEXT:
                for match in pattern.finditer(text):
                    context = text[max(0, match.start() - 40):match.end() + 40].replace("\n", " ")
                    problems.append(f"{route}: shows {match.group(0)!r} … {context!r}")
    _fail("TC-UI-64 / FR-UI-70", problems)
