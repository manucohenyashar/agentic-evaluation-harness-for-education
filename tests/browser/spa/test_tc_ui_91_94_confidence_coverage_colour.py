"""TC-UI-91, TC-UI-92 (browser half) and TC-UI-94: confidence on every grade — coverage,
band-as-served and the colour rule (`docs/design/console_visual_test_plan.md` §3.6, story
T15 / #1094; delta FR-UI-93/94/95, CT-UI-20/21).

* **TC-UI-91, coverage census.** On `/results`, `/results/questions`, every
  `/results/students/{id}`, `/review` and `/logs` (AI decisions), at 1440 and 390 px: every
  rendered grader level (`[data-grader-level]`) and final grade (`[data-final-level]`) carries
  exactly one `ConfidenceMeter`/`ConfidenceText`; the rendered counts equal the source reads'
  verdicts and cells; the VIS world's null-confidence cell renders "—" with title "Not
  recorded", and no grade route shows "0%" for it or the words "No confidence recorded".
  A vote dot also carries `data-grader-level`, but it is a per-grader *level encoding*, not the
  grader group that names the level; the census pairs the confidence with the group (the
  element that renders "G1 present"), and TC-UI-94 holds the dots to the `lv*` rule.
* **TC-UI-92, the band shown is the band served.** Against the real server, each final meter's
  word, colour class and percentage equal the cell's served `confidence_band` and
  `round(confidence × 100)`, and the "Based on" line lists `confidence_basis`'s fields. Then
  one intercepted `student-detail` read serves a cell at `confidence: 0.95, confidence_band:
  "low"`: the meter must show **95% · Low** in the Low colour. A UI that derived the band from
  the percentage would show High here, so this half goes red if CT-UI-21 is broken.
* **TC-UI-94, colour rule, runtime probe.** Every element whose computed colour, background or
  border equals a `conf*` token value sits inside one of the four confidence components
  (`.conf`, `.conf-t`, `.conf-sw`, `.conf-dist`); every element inside a level chip, vote dot,
  score bar or Q cell uses `lv*` or neutral token colours only. Negative control: a score bar
  painted `#dc2626` is reported by both probes.

**Oracles.** The reports are the same server the page was served from, fetched in the same
case (`/api/v1/results/student-detail`, `/api/v1/review-queue`, `/api/v1/results/questions`,
`/api/v1/ai-decisions`); the colour half compares against `tokens.json`'s values, normalised by
the browser. The token table has aliases (`confHigh` = `secondary` = `chart2`, `confTrack` =
`line`, `confMed` = `chart3`, `confLowInk` = `danger`), so the conf probe compares against the
**distinctive** conf values only — the ones no neutral or level token shares. Without that, a
neutral `--color-line` border would be read as a confidence colour. The level probe is an
allowed-set check and needs no such exclusion.

**Two plan details read against the shipped build, named.**
1. `/results` renders no per-grader or per-final cells (the overview's distribution and the
   Students table's lowest-confidence chip are aggregates). Its count is 0/0 by design; its
   confidence display is held by TC-UI-92/TC-UI-94 and TC-UI-113.
2. The `/logs` AI-decisions answer view is T16's (#1072) and is not built yet: the tab shows
   "The answer view is not available yet". The census still visits `/logs` and applies the
   read-count oracle once that view renders; until then it asserts the placeholder and records
   the gap here rather than claiming coverage it does not have.

**Expected state (written-ahead: no).** The dependencies are merged, so a failure is a defect.
At this commit the questions route's local confidence components (`.conf-chip` / `.conf-meter`
in `ui/src/screens/GradesByQuestion.tsx`) still fall outside the four components and render a
null confidence as "No confidence recorded", which TC-UI-91 and TC-UI-94 report rather than
weaken.

**Isolation.** A real console on a seeded real store behind one loopback port; the teacher's
accept and change are applied through the console's own `review action`. The only double is
TC-UI-92's one intercepted read, the plan's named exception (§2.2). No sleeps: every wait is
on the screen's own marker or a named condition.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa, visual_census as vc, visual_world as vw
from tests.support.console_redesign_world import _get_json

pytestmark = [pytest.mark.browser, pytest.mark.integration]

WIDTHS = ((1440, 900), (390, 844))
STUDENT_ROUTE = "/results/students/{submission_id}"
GRADE_ROUTES = ("/results", "/results/questions", "/review", "/logs", STUDENT_ROUTE)
#: The screen each grade route shows: its `main h1` and an element that only appears once its
#: read has rendered (the census waits on that, never on a clock).
SCREENS: dict[str, tuple[str, str]] = {
    "/results": ("Results", '[data-field="results.class_average"]'),
    "/results/questions": ("Grades by question", '[data-field="questions.rows"]'),
    "/review": ("Review queue", '[data-field="review.item"]'),
    "/logs": ("Logs", '[data-field="logs.ai_decisions"]'),
    STUDENT_ROUTE: ("Student", '[data-field="student.criteria"]'),
}
#: Every class the four components render with, for the coverage census. The screen-local
#: confidence classes are included here so a mis-named component is caught by the *colour*
#: case (TC-UI-94) rather than hidden as an absent component; the coverage rule's job is that
#: a confidence is present at all.
CONF_COMPONENT_SELECTOR = ".conf, .conf-t, .conf-sw, .conf-dist, .conf-chip, .conf-meter"
#: Where the final confidence component sits inside a `[data-final-level]` cell. The questions
#: row is the whole cell and also holds the graders' text components, so its final confidence
#: is addressed by its own field hook; elsewhere the cell holds exactly the final meter.
FINAL_METER_SELECTOR = {
    "/results/questions": '[data-field="questions.final_confidence"]',
    "default": ".conf",
}

#: The words the shared `confidenceWord` renders (FR-UI-94).
BAND_WORD = {"high": "High", "medium": "Medium", "low": "Low"}


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-confidence")) as world:
        yield world


# --- navigation ---------------------------------------------------------------------------------


def _route_path(route: str, world: Any, name: str = vw.AMARA) -> str:
    return vc.concrete(route, world.submissions[name]) if "{" in route else route


def _open(page: Any, origin: str, route: str, world: Any, name: str = vw.AMARA) -> None:
    """Go to `route` and wait for its own screen and read, not for elapsed time.

    A hash-only change does not reload the document, so the previous screen's `main h1` can
    still be showing when `goto` returns. Waiting on the route's own read marker (and, for a
    student page, that student's name) is the explicit condition the plan asks for."""
    page.goto(f"{origin}/#{_route_path(route, world, name)}", wait_until="networkidle")
    heading, marker = SCREENS[route]
    if route is STUDENT_ROUTE:
        page.wait_for_function(
            "(name) => { const main = document.querySelector('main');"
            " return !!main && main.innerText.includes(name); }", arg=name)
    page.locator(marker).first.wait_for(state="visible")
    page.wait_for_load_state("networkidle")
    assert page.locator("main h1").first.inner_text().strip() == heading


def _student_read(port: int, world: Any, name: str) -> dict[str, Any]:
    return _get_json(port, f"/api/v1/results/student-detail?run_id={world.run_new}"
                           f"&submission_id={world.submissions[name]}")


# --- the DOM snapshot --------------------------------------------------------------------------


SNAPSHOT_JS = r"""
([componentSelector, finalMeterSelector]) => {
  const clean = (el) => (el.innerText || '').replace(/\s+/g, ' ').trim();
  const isComponent = (el) => el !== null && Array.from(el.classList)
      .some((c) => c === 'conf' || c.startsWith('conf-'));
  const groups = Array.from(document.querySelectorAll('[data-grader-level]'))
    .filter((el) => !el.classList.contains('vote-dot'))
    .map((el) => ({
      grader: el.getAttribute('data-grader'),
      level: el.getAttribute('data-grader-level'),
      components: el.querySelectorAll(componentSelector).length,
      text: clean(el),
    }));
  const finals = Array.from(document.querySelectorAll('[data-final-level]')).map((el) => {
    const meter = el.querySelector(finalMeterSelector);
    return {
      level: el.getAttribute('data-final-level'),
      component: isComponent(meter),
      band: meter ? meter.getAttribute('data-band') : null,
      classes: meter ? Array.from(meter.classList) : [],
      partClasses: meter ? Array.from(meter.querySelectorAll('*'))
        .flatMap((part) => Array.from(part.classList)) : [],
      text: meter ? clean(meter) : '',
    };
  });
  const none = Array.from(document.querySelectorAll('.conf-none')).map((el) => ({
    text: clean(el), title: el.getAttribute('title'), aria: el.getAttribute('aria-label'),
  }));
  const main = document.querySelector('main');
  return {
    groups,
    finals,
    none,
    mainText: main ? main.innerText : '',
    hasAnswerView: document.querySelectorAll(
      '[data-field="logs.ai_decisions"] [data-grader-level], '
      + '[data-field="logs.ai_decisions"] [data-final-level]').length > 0,
  };
}
"""


def _snapshot(page: Any, route: str) -> dict[str, Any]:
    selector = FINAL_METER_SELECTOR.get(route, FINAL_METER_SELECTOR["default"])
    return page.evaluate(SNAPSHOT_JS, [CONF_COMPONENT_SELECTOR, selector])


# --- the read-side counts ----------------------------------------------------------------------


def _review_counts(read: dict[str, Any]) -> tuple[int, int]:
    """The graders and the final cells the Review screen renders, from its own read.

    A `group` entry renders one final per sampled paper, with that paper's panel; an `item`
    entry renders one final with its panel (the same shape the screen's `GradesBlock` draws)."""
    graders = finals = 0
    for entry in read.get("entries") or []:
        for sample in entry.get("sample") or []:
            finals += 1
            graders += len(sample.get("panel") or [])
        if entry.get("kind") != "group":
            finals += 1
            graders += len(entry.get("panel") or [])
    return graders, finals


def _expected_counts(port: int, world: Any, route: str, name: str,
                     snapshot: dict[str, Any]) -> tuple[int, int] | None:
    """The source read's (grader verdicts, final cells) for a route, or None where the plan's
    count oracle does not apply (see the module docstring's two named details)."""
    if route == "/results":
        return (0, 0)
    if route == "/results/questions":
        read = _get_json(port, "/api/v1/results/questions")
        return (sum(len(row.get("graders") or []) for row in read["rows"]), len(read["rows"]))
    if route == "/review":
        return _review_counts(_get_json(port, "/api/v1/review-queue"))
    if route == STUDENT_ROUTE:
        read = _student_read(port, world, name)
        return (sum(len(criterion["graders"]) for criterion in read["criteria"]),
                len(read["criteria"]))
    # /logs: the AI-decisions answer view is #1072's; until it renders grade cells, the
    # placeholder is all there is and the count oracle would compare against a screen that
    # does not exist. `hasAnswerView` turns true the moment that view renders a grade hook.
    if not snapshot["hasAnswerView"]:
        return None
    read = _get_json(port, "/api/v1/ai-decisions")
    return (sum(len(row.get("graders") or []) for row in read["rows"]), len(read["rows"]))


# --- TC-UI-91 ----------------------------------------------------------------------------------


def _coverage_problems(snapshot: dict[str, Any], expected: tuple[int, int] | None,
                       label: str) -> list[str]:
    problems = []
    for group in snapshot["groups"]:
        if group["components"] != 1:
            problems.append(
                f"{label}: grader {group['grader']!r} at level {group['level']!r} has "
                f"{group['components']} confidence components, expected exactly 1")
    for final in snapshot["finals"]:
        if not final["component"]:
            problems.append(
                f"{label}: final level {final['level']!r} has no ConfidenceMeter or "
                f"ConfidenceText")
    if expected is not None:
        rendered = (len(snapshot["groups"]), len(snapshot["finals"]))
        if rendered != expected:
            problems.append(
                f"{label}: {len(snapshot['groups'])} grader groups and {len(snapshot['finals'])} "
                f"final cells rendered, the source read has {expected[0]} verdicts and "
                f"{expected[1]} cells")
    if "No confidence recorded" in snapshot["mainText"]:
        problems.append(f"{label}: a null confidence reads 'No confidence recorded', not "
                        f"'—' with 'Not recorded'")
    if re.search(r"(?<!\d)0%", snapshot["mainText"]):
        problems.append(f"{label}: the text '0%' appears where the VIS world has no zero "
                        f"confidence")
    return problems


def test_tc_ui_91_confidence_coverage_census(served):
    world, port = served["world"], served["port"]
    problems: list[str] = []
    for width, height in WIDTHS:
        with spa.spa_page(served["origin"], viewport={"width": width, "height": height}) as (page, _log):
            for route in GRADE_ROUTES:
                names = vw.PAPERED if route is STUDENT_ROUTE else (vw.AMARA,)
                for name in names:
                    _open(page, served["origin"], route, world, name)
                    snapshot = _snapshot(page, route)
                    label = f"{width}px {_route_path(route, world, name)}"
                    expected = _expected_counts(port, world, route, name, snapshot)
                    if expected is None:
                        # The AI-decisions answer view is unbuilt (#1072): say so, don't pass
                        # silently. When it renders, `hasAnswerView` is true and the counts run.
                        assert "The answer view is not available yet" in snapshot["mainText"], (
                            f"{label}: no answer view and no placeholder either")
                    problems += _coverage_problems(snapshot, expected, label)
    assert not problems, "TC-UI-91:\n  " + "\n  ".join(problems)


def test_tc_ui_91_null_confidence_renders_a_dash_not_zero(served):
    """The VIS world's null cell (Jonas, C_Q1_aspect2) reads "—" / "Not recorded" on the
    detail page, in the queue and on the grades-by-question row, and no grade route shows it
    as 0%."""
    world = served["world"]
    with spa.spa_page(served["origin"], viewport={"width": 1440, "height": 900}) as (page, _log):
        for route, name in ((STUDENT_ROUTE, vw.JONAS), ("/review", vw.AMARA)):
            _open(page, served["origin"], route, world, name)
            snapshot = _snapshot(page, route)
            assert snapshot["none"], f"{route}: the null-confidence cell has no component"
            dashes = [entry for entry in snapshot["none"] if entry["text"] == "—"]
            assert dashes, f"{route}: the null confidence does not render an em dash: " \
                           f"{snapshot['none']}"
            assert all(entry["title"] == "Not recorded" for entry in dashes), (
                f"{route}: the null confidence's title is {[e['title'] for e in dashes]!r}")
            assert all("%" not in entry["text"] for entry in snapshot["none"]), (
                f"{route}: a null confidence renders a percentage")
            assert not re.search(r"(?<!\d)0%", snapshot["mainText"]), (
                f"{route}: a zero percentage is shown for a null confidence")
        # The same cell on the grades-by-question row: Jonas's part-3 answer is the VIS world's
        # one null confidence, and it too must read "—" / "Not recorded" (FR-UI-93).
        _open(page, served["origin"], "/results/questions", world)
        rows = (page.locator("[data-final-level]")
                .filter(has_text=vw.JONAS).filter(has_text="Part 3"))
        assert rows.count() == 1, f"grades by question: {rows.count()} Jonas part-3 rows"
        none = rows.first.locator(".conf-none")
        assert none.count() == 1, (
            "grades by question: the null-confidence row has no '—' component "
            f"({none.count()} found)")
        assert none.first.inner_text().strip() == "—"
        assert none.first.get_attribute("title") == "Not recorded"


# --- TC-UI-92, browser half --------------------------------------------------------------------


def _round_percent(value: float | None) -> int | None:
    """`Math.round(value * 100)`, as the meter renders it."""
    return None if value is None else math.floor(value * 100 + 0.5)


def _meter_has_band_class(final: dict[str, Any], band: str) -> bool:
    """The band's colour class, on the meter or one of its parts (the fill carries it in the
    screen-local meter; the shared meter carries it on the wrapper too)."""
    classes = set(final["classes"]) | set(final.get("partClasses") or [])
    return (f"conf-{band}" in classes or f"conf-meter-{band}" in classes
            or f"conf-fill-{band}" in classes)


def _expected_basis(basis: dict[str, Any]) -> str:
    """The shared `confidenceBasisSentence`, mirrored so the oracle is the read's fields."""
    parts: list[str] = []
    if int(basis.get("graders_total") or 0) > 0:
        parts.append(f"graders agreed {basis.get('graders_agreed')} of {basis.get('graders_total')}")
    low, high = basis.get("grader_confidence_min"), basis.get("grader_confidence_max")
    if low is not None and high is not None:
        low_percent, high_percent = _round_percent(low), _round_percent(high)
        parts.append(f"their own confidence {high_percent}%" if low_percent == high_percent
                     else f"their own confidence {low_percent}–{high_percent}%")
    parts.append("evidence quoted" if basis.get("evidence_quoted") else "no evidence quoted")
    if basis.get("reading_confidence") is not None:
        parts.append(f"handwriting read {_round_percent(basis['reading_confidence'])}%")
    parts.extend(basis.get("caps_fired") or [])
    return " · ".join(parts)


def _band_problems(snapshot: dict[str, Any], expected_finals: list[tuple[str | None, int | None]],
                   label: str) -> list[str]:
    problems = []
    rendered: list[tuple[str | None, int | None]] = []
    for final in snapshot["finals"]:
        if not final["component"]:
            # A cell with no meter at all is TC-UI-91's defect; here it simply cannot be
            # compared, and the count mismatch below names it.
            continue
        text = final["text"]
        if final["band"] is None:
            # No served band: the null-confidence cell (TC-UI-91 owns that it renders "—").
            # TC-UI-92 compares the meters that carry a served band.
            continue
        match = re.match(r"(\d+)%", text)
        if match is None:
            problems.append(f"{label}: a final meter's text {text!r} has no percentage")
            continue
        percent = int(match.group(1))
        rendered.append((final["band"], percent))
        if not _meter_has_band_class(final, final["band"]):
            problems.append(f"{label}: the meter for {final['band']!r} carries classes "
                            f"{final['classes']} / parts {final.get('partClasses')}, no "
                            f"conf-{final['band']}")
        # The word beside the percentage must be the served band's word (FR-UI-94).
        word = BAND_WORD.get(final["band"] or "", "")
        expected_word = f"{percent}% · {word}" if word else f"{percent}%"
        if text != expected_word:
            problems.append(f"{label}: meter {text!r}, expected {expected_word!r} "
                            f"for band {final['band']!r}")
    if len(rendered) != len(expected_finals):
        problems.append(f"{label}: {len(rendered)} final meters rendered, the read has "
                        f"{len(expected_finals)} cells")
    elif sorted(rendered, key=_sort_key) != sorted(expected_finals, key=_sort_key):
        problems.append(f"{label}: final meters {sorted(rendered, key=_sort_key)} do not equal "
                        f"the read's cells {sorted(expected_finals, key=_sort_key)}")
    return problems


def _sort_key(pair: tuple[str | None, int | None]) -> tuple[str, int]:
    return (pair[0] or "", -1 if pair[1] is None else pair[1])


def test_tc_ui_92_band_shown_is_band_served(served):
    world, port = served["world"], served["port"]
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport={"width": 1440, "height": 900}) as (page, _log):
        # Student detail: every final meter, every grader's percentage, every "Based on" line.
        for name in vw.PAPERED:
            read = _student_read(port, world, name)
            _open(page, served["origin"], STUDENT_ROUTE, world, name)
            snapshot = _snapshot(page, STUDENT_ROUTE)
            expected_finals = [(c.get("confidence_band"), _round_percent(c["confidence"]))
                               for c in read["criteria"] if c["confidence"] is not None]
            problems += _band_problems(snapshot, expected_finals, f"student {name}")
            expected_graders = sorted(_round_percent(g["confidence"])
                                      for c in read["criteria"] for g in c["graders"])
            rendered_graders = sorted(
                int(re.search(r"(\d+)%", g["text"]).group(1))
                for g in snapshot["groups"] if re.search(r"\d+%", g["text"]))
            if rendered_graders != expected_graders:
                problems.append(f"student {name}: grader percentages {rendered_graders} do not "
                                f"equal the read's {expected_graders}")
            for criterion in read["criteria"]:
                basis = criterion.get("confidence_basis")
                if criterion.get("confidence") is None or not basis:
                    continue
                sentence = _expected_basis(basis)
                if sentence not in snapshot["mainText"]:
                    problems.append(f"student {name}: the 'Based on' line does not list the "
                                    f"basis fields; expected {sentence!r}")
        # Grades by question: its final meters read the same served band and figure.
        questions = _get_json(port, "/api/v1/results/questions")
        _open(page, served["origin"], "/results/questions", world)
        snapshot = _snapshot(page, "/results/questions")
        problems += _band_problems(
            snapshot,
            [(row.get("confidence_band"), _round_percent(row["confidence"]))
             for row in questions["rows"] if row["confidence"] is not None],
            "grades by question")
        # The review queue's final meters and its item "Based on" lines.
        queue = _get_json(port, "/api/v1/review-queue")
        _open(page, served["origin"], "/review", world)
        snapshot = _snapshot(page, "/review")
        expected = []
        for entry in queue["entries"]:
            if entry["kind"] == "group":
                expected += [(s.get("confidence_band"), _round_percent(s.get("confidence")))
                             for s in entry.get("sample") or [] if s.get("confidence") is not None]
            else:
                if entry.get("confidence") is not None:
                    expected.append((entry.get("confidence_band"), _round_percent(entry.get("confidence"))))
                basis = entry.get("confidence_basis")
                if entry.get("confidence") is not None and basis:
                    sentence = _expected_basis(basis)
                    if sentence not in snapshot["mainText"]:
                        problems.append("review: an item's 'Based on' line does not list its "
                                        f"basis fields; expected {sentence!r}")
        problems += _band_problems(snapshot, expected, "review")
    assert not problems, "TC-UI-92:\n  " + "\n  ".join(problems)


def test_tc_ui_92_intercepted_band_proves_the_ui_holds_no_threshold(served):
    """Serve one cell at 0.95 with band `low`: the meter must show 95% · Low. A UI that
    derived the band from the percentage would render High, so this is CT-UI-21's proof."""
    world, port = served["world"], served["port"]
    read = _student_read(port, world, vw.AMARA)
    served_cell = next(c for c in read["criteria"] if c["criterion_id"] == "C_Q1_aspect1")
    # The real server sends this cell at 0.80 / High; the intercepted read below changes only
    # the figure and the band, the deliberate inconsistency a real server never sends.
    assert served_cell["confidence_band"] == "high", served_cell
    assert _round_percent(served_cell["confidence"]) == 80, served_cell
    with spa.spa_page(served["origin"], viewport={"width": 1440, "height": 900}) as (page, _log):
        def handler(route: Any) -> None:
            response = route.fetch()
            body = response.json()
            for criterion in body.get("criteria", []):
                if criterion.get("criterion_id") == "C_Q1_aspect1":
                    criterion["confidence"] = 0.95
                    criterion["confidence_band"] = "low"
            route.fulfill(response=response, json=body)

        page.route("**/api/v1/results/student-detail*", handler)
        _open(page, served["origin"], STUDENT_ROUTE, world, vw.AMARA)
        snapshot = _snapshot(page, STUDENT_ROUTE)
    mismatched = [final for final in snapshot["finals"]
                  if re.match(r"95%", final["text"])]
    assert len(mismatched) == 1, (
        f"the intercepted cell should render once; meters: {snapshot['finals']}")
    meter = mismatched[0]
    assert meter["band"] == "low", meter
    assert meter["text"] == "95% · Low", meter
    assert _meter_has_band_class(meter, "low"), meter


# --- TC-UI-94 ----------------------------------------------------------------------------------


def _distinct_conf_values() -> list[str]:
    """The conf colour values no other token shares.

    `tokens.json` aliases four conf values onto other roles (`confHigh` = `secondary`,
    `confTrack` = `line`, `confMed` = `chart3`, `confLowInk` = `danger`), so an RGB match on
    those cannot tell a confidence element from a neutral one. The distinctive values are the
    oracle: a `conf` colour on one of these outside a component is unambiguously drift."""
    table = vc.token_table()["color"]
    shared = {value for name, value in table.items() if not name.startswith("conf")}
    return [value for name, value in table.items()
            if name.startswith("conf") and value not in shared]


#: Elements whose computed colours equal a distinctive conf value and which sit outside the
#: four confidence components. Border colours are read only for sides with a real width.
CONF_PROBE_JS = r"""
(confValues) => {
  const norm = (value) => { const probe = document.createElement('div');
    document.body.appendChild(probe); probe.style.color = value;
    const computed = getComputedStyle(probe).color; probe.remove(); return computed; };
  const conf = new Set(confValues.map(norm));
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    const props = ['color', 'backgroundColor'];
    for (const side of ['Top', 'Right', 'Bottom', 'Left'])
      if (parseFloat(cs['border' + side + 'Width']) > 0) props.push('border' + side + 'Color');
    const hits = props.filter((prop) => conf.has(cs[prop]));
    if (!hits.length) continue;
    if (!el.closest('.conf, .conf-t, .conf-sw, .conf-dist'))
      out.push({tag: el.tagName.toLowerCase(), cls: String(el.className),
                props: hits, text: (el.innerText || '').trim().slice(0, 40)});
  }
  return out;
}
"""

#: Elements inside a level chip, vote dot, score bar or Q cell whose computed colours are
#: neither an `lv*` value nor a neutral token's value.
LV_PROBE_JS = r"""
(allowedValues) => {
  const norm = (value) => { const probe = document.createElement('div');
    document.body.appendChild(probe); probe.style.color = value;
    const computed = getComputedStyle(probe).color; probe.remove(); return computed; };
  const allowed = new Set(allowedValues.map(norm));
  allowed.add('rgba(0, 0, 0, 0)');
  const out = [];
  for (const cell of document.querySelectorAll('.lv-chip, .lv-cell, .vote-dots, .score-bar')) {
    for (const el of [cell, ...cell.querySelectorAll('*')]) {
      const cs = getComputedStyle(el);
      const props = ['color', 'backgroundColor'];
      for (const side of ['Top', 'Right', 'Bottom', 'Left'])
        if (parseFloat(cs['border' + side + 'Width']) > 0) props.push('border' + side + 'Color');
      for (const prop of props) if (!allowed.has(cs[prop]))
        out.push({cls: String(el.className), prop, value: cs[prop],
                  text: (el.innerText || '').trim().slice(0, 40)});
    }
  }
  return out;
}
"""


def _neutral_colour_values() -> list[str]:
    table = vc.token_table()["color"]
    neutral = ("bg", "surface", "surfaceRaised", "surfaceSunken", "ink", "inkSoft", "muted",
               "line", "lineStrong", "brandInk")
    return [table[name] for name in neutral]


def test_tc_ui_94_conf_colours_only_inside_the_confidence_components(served):
    world = served["world"]
    conf_values = _distinct_conf_values()
    assert conf_values, "no distinctive conf token values to probe"
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport={"width": 1440, "height": 900}) as (page, _log):
        for route in GRADE_ROUTES:
            names = vw.PAPERED if route is STUDENT_ROUTE else (vw.AMARA,)
            for name in names:
                _open(page, served["origin"], route, world, name)
                violations = page.evaluate(CONF_PROBE_JS, conf_values)
                for violation in violations:
                    problems.append(
                        f"{_route_path(route, world, name)}: <{violation['tag']}> "
                        f"class={violation['cls']!r} paints {violation['props']} with a "
                        f"confidence colour outside the four components "
                        f"(text {violation['text']!r})")
    assert not problems, "TC-UI-94 conf rule:\n  " + "\n  ".join(problems)


def test_tc_ui_94_level_encodings_use_lv_colours(served):
    world = served["world"]
    allowed = [vc.token_table()["color"][name] for name in vc.token_table()["color"]
               if name.startswith("lv")] + _neutral_colour_values()
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport={"width": 1440, "height": 900}) as (page, _log):
        # The Q cells live on the Students tab; the others are reachable on the default views.
        _open(page, served["origin"], "/results", world)
        page.get_by_role("tab", name=re.compile(r"^Students")).click()
        page.locator(".lv-cell").first.wait_for(state="visible")
        for route, name in (("/results", vw.AMARA), ("/results/questions", vw.AMARA),
                            ("/review", vw.AMARA), (STUDENT_ROUTE, vw.KEIKO)):
            if route != "/results":
                _open(page, served["origin"], route, world, name)
            for violation in page.evaluate(LV_PROBE_JS, allowed):
                problems.append(
                    f"{_route_path(route, world, name)}: <{violation['cls']!r}> "
                    f"{violation['prop']} is {violation['value']}, neither an lv* nor a "
                    f"neutral token (text {violation['text']!r})")
    assert not problems, "TC-UI-94 lv rule:\n  " + "\n  ".join(problems)


def test_tc_ui_94_negative_score_bar_red_is_reported(served):
    """The plan's negative: a score bar painted #dc2626 (`confLow`) must be reported by the
    probe. There is no dedicated fixture route today, so the case plants the colour on the
    real score bar — the same adversarial input, and it proves the probe can fail."""
    world = served["world"]
    red = "#dc2626"
    assert red in _distinct_conf_values()
    with spa.spa_page(served["origin"], viewport={"width": 1440, "height": 900}) as (page, _log):
        _open(page, served["origin"], STUDENT_ROUTE, world, vw.KEIKO)
        page.add_style_tag(content=f".score-bar {{ background-color: {red} !important; }}")
        allowed = [vc.token_table()["color"][name] for name in vc.token_table()["color"]
                   if name.startswith("lv")] + _neutral_colour_values()
        conf = page.evaluate(CONF_PROBE_JS, _distinct_conf_values())
        lv = page.evaluate(LV_PROBE_JS, allowed)
    assert any("score-bar" in violation["cls"] for violation in conf), (
        f"the conf probe did not report the red score bar: {conf}")
    assert any("score-bar" in violation["cls"] for violation in lv), (
        f"the lv probe did not report the red score bar: {lv}")
