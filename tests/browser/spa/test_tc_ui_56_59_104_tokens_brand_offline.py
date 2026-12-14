"""Story T7 (#1086), the browser halves of TC-UI-56, 57, 58, 59 and TC-UI-104
(`console_visual_test_plan.md` §3; delta FR-UI-62…65, NFR-UI-10).

Every route of the 24-route census (`visual_census.ROUTES`) on the VIS world at 1280 px:

* **TC-UI-56** — every visible element's colour, background, border colours, padding, gap, font
  size, font weight, line height, radius and shadow equal a `tokens.json` value
  (`visual_style.STYLE_PROBE_JS`, TC-UI-04's probe extended). **Negative:** a fixture style
  injecting `padding: 13px` on one element is reported, naming that element.
* **TC-UI-57** — every text node ≥ 4.5:1 on its composited background; every enabled input's
  border and the keyboard focus ring ≥ 3:1 against `surface`.
* **TC-UI-58** — every `@font-face` URL same-origin; every text size on 12…36 px; numeric table
  cells use tabular figures; no paragraph wider than 72ch.
* **TC-UI-59** — `<title>`, the favicon links (resolved same-origin), the top-bar link to `#/`
  with the mark and the name. **Metamorphic:** the SPA rebuilt with `BRAND_NAME = "Testmark"`
  shows "Testmark" wherever "Daymark" was, and "Daymark" nowhere (needs node/npm; skips naming
  them otherwise, as `test_spa_rebuild.py` does).
* **TC-UI-104** — TC-UI-56/58/59 again with the context refusing every host but 127.0.0.1:
  zero refused requests, every face loaded (`document.fonts.check`), TC-UI-01b's sweep clean.

Not written ahead: #1056 and #1057 are merged. Markers `browser` + `integration` (outside the
fast tier). Isolation: the VIS world on a real store behind one loopback console, zero egress.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlsplit

import pytest

from tests.support import spa, visual_census as vc, visual_style as vs, visual_world as vw
from tests.support.impl import require_path

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": vc.VIEWPORT_HEIGHT}
#: Containers the 72ch measure check skips. `.grade-footer` (R66) is a one-line record, user
#: decision 2026-12-11: it stays on one line, so its width is not a paragraph measure.
MEASURE_EXEMPT = [".grade-footer"]
#: The metamorphic rebuild's budget, env-gated like `test_spa_rebuild.py`'s.
REBUILD_TIMEOUT_S = int(os.environ.get("HARNESS_UI_REBUILD_TIMEOUT_S", "600"))


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-style")) as world:
        yield world


def _open(page: Any, origin: str, route: str, world: Any) -> None:
    path = vc.concrete(route, world.submissions[vw.AMARA])
    page.goto(f"{origin}/#{path}", wait_until="networkidle")
    spa.wait_for_screen(page)
    _settle(page)


#: How long `main`'s text must hold still before a probe reads the page (seam 3).
SETTLE_MS = int(os.environ.get("HARNESS_UI_SETTLE_MS", "400"))


def _settle(page: Any) -> None:
    """The level-1 heading lands before a screen's later reads do (the student page's question
    cards, the grade footer), and a probe that reads between the two passes on a half-drawn
    page. Wait until `main`'s text and element count are unchanged for `SETTLE_MS`."""
    page.wait_for_function(
        """(ms) => { const m = document.querySelector('main'); if (!m) return false;
            const sig = m.innerText.length + ':' + m.querySelectorAll('*').length;
            const now = performance.now();
            if (window.__t7sig !== sig) { window.__t7sig = sig; window.__t7at = now; return false; }
            return now - window.__t7at >= ms; }""", arg=SETTLE_MS, polling=100)


def _fail(case: str, problems: list[str]) -> None:
    """Fail listing each distinct problem once, with the routes it was seen on, so one CSS rule
    repeated on 24 routes reads as one line rather than drowning the others."""
    if not problems:
        return
    seen: dict[str, list[str]] = {}
    for problem in problems:
        where, _, what = problem.partition(": ")
        seen.setdefault(what or problem, []).append(where)
    lines = [f"{what}  [{len(wheres)}x: {', '.join(sorted(set(wheres))[:4])}]"
             for what, wheres in sorted(seen.items(), key=lambda kv: -len(kv[1]))]
    raise AssertionError(f"{case}: {len(problems)} problem(s), {len(lines)} distinct\n  "
                         + "\n  ".join(lines[:80]))


def _style_problems(page: Any, where: str) -> list[str]:
    return [f"{where}: {p}" for p in page.evaluate(vs.STYLE_PROBE_JS, spa.load_tokens())]


def _type_problems(page: Any, where: str) -> list[str]:
    return [f"{where}: {p}" for p in
            page.evaluate(vs.TYPE_PROBE_JS, [list(vs.FONT_SCALE_PX), vs.MEASURE_CH, MEASURE_EXEMPT])]


def _font_problems(page: Any, origin: str, where: str) -> list[str]:
    facts = page.evaluate(vs.FONT_FACES_JS)
    own = urlsplit(origin)
    problems = [f"{where}: @font-face {url} is not same-origin" for url in facts["urls"]
                if (urlsplit(url).hostname, urlsplit(url).port) != (own.hostname, own.port)]
    if not facts["urls"]:
        problems.append(f"{where}: no @font-face rule at all")
    for weight in (400, 500, 600, 700):
        # Faces load on first use; ask for each, then check it — offline, a face that cannot
        # be fetched from the origin stays unloaded and `check` says so.
        if not page.evaluate(f"""async () => {{ await document.fonts.load('{weight} 16px Inter');
                                  return document.fonts.check('{weight} 16px Inter'); }}"""):
            problems.append(f"{where}: Inter {weight} is not loaded")
    return problems


def _brand_problems(page: Any, origin: str, where: str, name: str = vs.BRAND_NAME) -> list[str]:
    facts = page.evaluate(vs.BRAND_PROBE_JS)
    problems = []
    if facts["title"] != f"{name} — grading console":
        problems.append(f"{where}: title is {facts['title']!r}")
    sizes = {icon["sizes"] for icon in facts["icons"]}
    for size in ("16x16", "32x32", "180x180"):
        if size not in sizes:
            problems.append(f"{where}: no favicon link at {size}")
    problems += [f"{where}: favicon {icon['href']} is not same-origin" for icon in facts["icons"]
                 if not icon["href"].startswith(origin + "/")]
    home = facts["home"]
    if home is None:
        problems.append(f"{where}: no top-bar brand link")
    else:
        if home["href"] != "#/":
            problems.append(f"{where}: the brand link goes to {home['href']!r}, not '#/'")
        if home["text"] != name or not home["mark"]:
            problems.append(f"{where}: the brand link shows {home!r}, not mark + {name}")
    return problems


# --- TC-UI-56 ----------------------------------------------------------------------------------


def test_tc_ui_56_every_rendered_value_is_a_token(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            problems += _style_problems(page, route)
    _fail("TC-UI-56 / FR-UI-62", problems)


def test_tc_ui_56_negative_an_injected_13px_padding_is_reported(served):
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open(page, served["origin"], "/", served["world"])
        page.evaluate("document.querySelector('main h1').id = 'tc-ui-56-fixture'")
        page.add_style_tag(content="#tc-ui-56-fixture { padding: 13px !important; }")
        problems = page.evaluate(vs.STYLE_PROBE_JS, spa.load_tokens())
    flagged = [p for p in problems if "h1#tc-ui-56-fixture" in p and "13px" in p]
    assert len(flagged) == 4, f"the 13px padding on four sides was not reported: {problems}"


# --- TC-UI-57 ----------------------------------------------------------------------------------


def test_tc_ui_57_every_text_node_reaches_four_and_a_half_to_one(served):
    problems: list[str] = []
    checked = 0
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            result = page.evaluate(vs.TEXT_CONTRAST_PROBE_JS, vs.TEXT_MINIMUM)
            checked += result["checked"]
            problems += [f"{route}: {p}" for p in result["out"]]
    assert checked > 100, f"the contrast walk checked only {checked} text elements"
    _fail("TC-UI-57 / FR-UI-63 text", problems)


def _rgb_string(hex_value: str) -> str:
    r, g, b = vc.hex_to_rgb(hex_value)
    return f"rgb({r}, {g}, {b})"


_FOCUS_COLOUR_JS = """() => {
  const el = document.activeElement; if (!el || el === document.body) return null;
  const cs = getComputedStyle(el);
  const where = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '');
  if (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) return {where, colour: cs.outlineColor};
  const colours = cs.boxShadow.match(/rgba?\\([^)]+\\)/g);
  return colours ? {where, colour: colours[colours.length - 1]} : {where, colour: null};
}"""


def test_tc_ui_57_input_borders_and_focus_ring_reach_three_to_one(served):
    surface = _rgb_string(spa.load_tokens()["color"]["surface"])
    problems: list[str] = []
    inputs = focus_seen = 0
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            result = page.evaluate(vs.BOUNDARY_PROBE_JS, [surface, vs.BOUNDARY_MINIMUM])
            inputs += result["checked"]
            problems += [f"{route}: {p}" for p in result["out"]]
            for _ in range(3):  # the first few stops of the keyboard path
                page.keyboard.press("Tab")
                ring = page.evaluate(_FOCUS_COLOUR_JS)
                if ring is None:
                    continue
                focus_seen += 1
                if ring["colour"] is None:
                    problems.append(f"{route}: {ring['where']} shows no focus ring")
                    continue
                values = [int(float(v)) for v in re.findall(r"[0-9.]+", ring["colour"])[:3]]
                ratio = vs.contrast_ratio(tuple(values), vc.hex_to_rgb(
                    spa.load_tokens()["color"]["surface"]))  # type: ignore[arg-type]
                if not vs.meets(ratio, vs.BOUNDARY_MINIMUM):
                    problems.append(f"{route}: focus ring on {ring['where']} {ratio:.2f}:1")
    assert inputs > 0, "no enabled input was found on any route: the border check saw nothing"
    assert focus_seen > 0, "the keyboard never focused anything: the focus check saw nothing"
    _fail("TC-UI-57 / FR-UI-63 non-text", problems)


# --- TC-UI-58 ----------------------------------------------------------------------------------


def test_tc_ui_58_type_scale_tabular_figures_measure_and_same_origin_faces(served):
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            problems += _type_problems(page, route)
        problems += _font_problems(page, served["origin"], "fonts")
    _fail("TC-UI-58 / FR-UI-64", problems)


def test_tc_ui_58_negative_a_wide_paragraph_and_a_13_6px_size_are_reported(served):
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open(page, served["origin"], "/", served["world"])
        page.evaluate("""() => { const p = document.createElement('p');
            p.textContent = 'x'.repeat(400); p.style.cssText = 'width: 1100px; max-width: none; font-size: 13.6px';
            document.querySelector('main').appendChild(p); }""")
        problems = page.evaluate(vs.TYPE_PROBE_JS, [list(vs.FONT_SCALE_PX), vs.MEASURE_CH, MEASURE_EXEMPT])
    assert any("13.6px" in p for p in problems), problems
    assert any("ch wide" in p for p in problems), problems


# --- TC-UI-59 ----------------------------------------------------------------------------------


def test_tc_ui_59_title_favicons_and_home_link(served):
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open(page, served["origin"], "/results", served["world"])
        problems = _brand_problems(page, served["origin"], "/results")
        page.locator("header a.context-home").click()
        page.wait_for_load_state("networkidle")
        if urlsplit(page.url).fragment != "/":
            problems.append(f"the brand link landed on {page.url}, not Home")
    _fail("TC-UI-59 / FR-UI-65", problems)


def _visible_text(page: Any) -> str:
    return page.evaluate("() => document.title + '\\n' + document.body.innerText")


def test_tc_ui_59_metamorphic_renaming_the_constant_renames_every_occurrence(served, tmp_path):
    npm = shutil.which("npm")
    if npm is None or shutil.which("node") is None:
        pytest.skip("E6 rebuild unavailable: node/npm are not on PATH (the pinned dev toolchain)")
    source = tmp_path / "ui"
    shutil.copytree(spa.SPA_SOURCE_DIR, source,
                    ignore=shutil.ignore_patterns("node_modules", "dist", ".vite"))
    brand = source / "src" / "brand.ts"
    text = brand.read_text(encoding="utf-8")
    assert 'export const BRAND_NAME = "Daymark";' in text
    brand.write_text(text.replace('export const BRAND_NAME = "Daymark";',
                                  'export const BRAND_NAME = "Testmark";'), encoding="utf-8")
    out = tmp_path / "testmark-bundle"
    for argv, what in ((spa.INSTALL_COMMAND, "npm ci"),
                       (tuple(p.replace("{out}", str(out)) for p in spa.BUILD_COMMAND), "build")):
        done = subprocess.run([npm, *argv[1:]], cwd=source, capture_output=True, text=True,
                              timeout=REBUILD_TIMEOUT_S)
        assert done.returncode == 0, f"{what} failed:\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}"

    routes = ("/", "/results", "/review", "/help", "/settings")
    original: dict[str, str] = {}
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        for route in routes:
            _open(page, served["origin"], route, served["world"])
            original[route] = _visible_text(page)
    assert any("Daymark" in t for t in original.values()), "the oracle saw no Daymark at all"

    problems: list[str] = []
    with vw.serve_vis_world(tmp_path / "renamed", spa_dir=out) as renamed:
        with spa.spa_page(renamed["origin"], viewport=VIEWPORT) as (page, _log):
            for route in routes:
                _open(page, renamed["origin"], route, renamed["world"])
                text = _visible_text(page)
                if "Daymark" in text:
                    problems.append(f"{route}: 'Daymark' still shows after the rename")
                if text.count("Testmark") != original[route].count("Daymark"):
                    problems.append(f"{route}: {original[route].count('Daymark')} Daymark "
                                    f"became {text.count('Testmark')} Testmark")
            problems += _brand_problems(page, renamed["origin"], "renamed", name="Testmark")
    _fail("TC-UI-59 metamorphic", problems)


# --- TC-UI-104 ---------------------------------------------------------------------------------


def test_tc_ui_104_offline_every_route_renders_from_loopback_alone(served):
    refused: list[str] = []

    def guard(route: Any) -> None:
        if urlsplit(route.request.url).hostname == "127.0.0.1" or route.request.url.startswith(
                ("data:", "blob:")):
            route.continue_()
        else:
            refused.append(route.request.url)
            route.abort("internetdisconnected")

    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        page.context.route("**/*", guard)
        for route in vc.ROUTES:
            _open(page, served["origin"], route, served["world"])
            problems += _style_problems(page, route)
            problems += _type_problems(page, route)
        problems += _font_problems(page, served["origin"], "offline fonts")
        problems += _brand_problems(page, served["origin"], "offline brand")
        problems += [f"foreign request: {u}" for u in log.foreign_requests()]
    problems += [f"refused: {u}" for u in refused]
    problems += [f"TC-UI-01b: {o} in {f}" for f, o in
                 spa.external_origins_in_bundle(spa.BUNDLE_DIR)]
    _fail("TC-UI-104 / NFR-UI-10", problems)
