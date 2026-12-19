"""TC-REG-34, TC-REG-35 and TC-REG-36 — the three visual issues the rebuild's screens close
(`console_visual_test_plan.md` §6's T14, #1093): VI-123, VI-131 and VI-115.

* **TC-REG-34 (VI-123).** "4–7 of 8 … Final" and "confidence 0%" on a final grade: **a final
  grade shows no range, and no grade shows "0%" unless its confidence is exactly 0.** The
  Results table is the final/provisional gate the issue names: Amara, Ines and Jonas are
  final in the read and show no `Provisional (range …)`; Keiko, minted provisional with the
  stored 7–8, shows exactly that. On a student's page the header's own pill is the state
  (the page counts a queued line as "in review", so Amara's page reads provisional): a page
  whose pill is **Final** shows no range; a provisional page shows the read's range, and the
  range text names the served low and high. Every percentage a confidence element draws is
  the rounding of a served confidence, and "0%" appears only where a served figure is 0.
* **TC-REG-35 (VI-131).** Raw `<unresolved>` in evidence: **no route's text contains
  `<unresolved` or `</unresolved`** — every route in the census's table, on the VIS world,
  including Keiko's page whose Q3 quote carries the markup.
* **TC-REG-36 (VI-115).** "settings an online AI service", "Jev", "line C_Q3": **no route's
  text matches `settings an `, `\\bJev\\b` or `\\bC_Q\\d`.**

The censuses read `document.body.innerText` (the shell included), one route at a time, and
name the route and the surrounding text when they fail.

**World.** `visual_world.serve_vis_world` with `projectable_config()` (so `/settings` renders
its settings rather than a recovery banner), and Keiko's provisional revision minted for
TC-REG-34.

**Red report.** `/status` renders a "Jev" row in its graders block, so TC-REG-36 fails as
written; it is reported in the PR rather than weakened (TC-UI-89's footer gap is the second
finding, recorded there). Each census also runs its detector over planted text first, so a
clean pass is evidence the loop looks, not that the detector cannot see a leak — and
TC-REG-36's own failure is that sensitivity in the wild.

**Disclosed.** TC-REG-35 visits every route with **Keiko's** submission id (her Q3 quote is
the world's `<unresolved>` one) and asserts the scanned student page holds an `.unclear`
span, so the census is not vacuous. TC-REG-34's world holds no confidence that is exactly 0,
so the permitted "0%" arm is exercised on the rule itself (the `_zero_allowed` table) rather
than on a seeded cell; the world's arm forbids 0% throughout.

**Written ahead: no** — all the screens this census walks are merged.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa, visual_census as vc, visual_screens as vs, visual_world as vw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1440, "height": 900}
ZERO_PERCENT = re.compile(r"(?<![\d.])0(?:\.0+)?\s*%")
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
#: TC-REG-36's three patterns, exactly as the plan writes them.
CODENAMES = (re.compile(r"settings an "), re.compile(r"\bJev\b"), re.compile(r"\bC_Q\d"))
RAW_UNRESOLVED = ("<unresolved", "</unresolved")
#: Keiko's stored range, by hand (TC-REG-34's provisional row).
PROVISIONAL_RANGE = "Provisional (range 7–8)"


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-reg"),
                            cfg=vw.projectable_config()) as world:
        vs.mint_provisional_grade(world["store"], world["world"], vw.KEIKO, 7.0, 8.0)
        yield world


def _route(page: Any, origin: str, route: str, world: vw.VisWorld,
           name: str = vw.AMARA) -> None:
    vs.open_route(page, origin, vc.concrete(route, world.submissions[name]))


def _leaks(text: str, patterns: tuple[re.Pattern[str], ...]) -> list[str]:
    """TC-REG-35/36's detector: every pattern's match, with the text around it. Pure, so the
    negative control below can hand it a planted leak and see it caught."""
    found = []
    for pattern in patterns:
        match = pattern.search(text)
        if match is not None:
            found.append(f"/{pattern.pattern}/ at "
                         f"{text[max(0, match.start() - 50):match.end() + 50]!r}")
    return found


def _zero_allowed(confidences: list[float]) -> bool:
    """TC-REG-34's zero-percent rule: "0%" is allowed only where a served confidence is
    *exactly* 0 — not merely one that rounds to 0% (0.004 must still be a forbidden 0%)."""
    return any(value == 0 for value in confidences)


def _served_percentages(doc: dict[str, Any], port: int, world: vw.VisWorld) -> set[float]:
    """Every percentage the grade surfaces may draw: each visible line's confidence, each
    grader's own figure and each final confidence on every student's detail."""
    values = vs.line_confidences(vs.visible_lines(doc))
    for name in vw.PAPERED:
        detail = vs.student_detail(port, world, name)
        for question in detail["questions"]:
            if question.get("hidden_until_blind") is not True \
                    and question.get("confidence") is not None:
                values.append(question["confidence"])
        for criterion in detail["criteria"]:
            if criterion.get("hidden_until_blind") is True:
                continue
            if criterion.get("confidence") is not None:
                values.append(criterion["confidence"])
            values.extend(grader["confidence"] for grader in criterion["graders"]
                          if grader.get("confidence") is not None)
    return {math.floor(value * 100 + 0.5) for value in values}


def test_tc_reg_34_final_grades_show_no_range_and_no_grade_shows_zero_percent(served):
    world, port = served["world"], served["port"]
    doc = vs.results(port, world)
    served_pct = _served_percentages(doc, port, world)
    confidences = vs.line_confidences(vs.visible_lines(doc))
    # The rule's table, exercised both ways before the page is judged.
    assert _zero_allowed([0.0]) is True
    assert _zero_allowed([0.004]) is False, "a figure that rounds to 0% is not an exact 0"
    assert _zero_allowed(confidences) is False, (
        "fixture: a served confidence is exactly 0, so 0% would be allowed")

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        # 1. The Results table: final → no range; provisional → the stored range.
        vs.open_route(page, served["origin"], "/results")
        page.get_by_role("tab", name="Students").click()
        rows = page.locator("tr.result-student")
        rows.first.wait_for()
        for student in doc["students"]:
            row = rows.filter(has_text=student["full_name"]).first
            ranges = row.locator(".grade-range")
            if student["state"] == "final":
                assert ranges.count() == 0, (
                    f"{student['full_name']} is final but shows {ranges.all_inner_texts()}")
                text = row.inner_text()
                assert not re.search(r"\d\s*[–-]\s*\d", text), (student["full_name"], text)
                assert "range" not in text.lower(), (student["full_name"], text)
            else:
                assert ranges.count() == 1 and ranges.inner_text() == PROVISIONAL_RANGE, (
                    student["full_name"], ranges.all_inner_texts())
        for tab in ("Overview", "Students"):
            page.get_by_role("tab", name=tab).click()
            text = page.locator("main").inner_text()
            # A level no student reached reads "absent 0 (0%)": a counted share of the class,
            # not a grade or a confidence.
            text = re.sub(r"\b0 \(0%\)", "", text)
            zero = ZERO_PERCENT.search(text)
            assert zero is None, f"{tab} shows 0%: {text[max(0, zero.start() - 40):][:90]!r}"

        # 2. Each student's page: the pill decides; the range and the percentages follow.
        for name in vw.PAPERED:
            vs.open_route(page, served["origin"], f"/results/students/{world.submissions[name]}")
            header = page.locator(".student-header")
            pills = header.locator(".student-badges .pill").all_inner_texts()
            final = any(pill.strip() == "Final" for pill in pills)
            assert any(pill.strip().startswith(("Final", "Provisional")) for pill in pills), (
                name, pills)
            ranges = page.locator("[data-grade-range]")
            detail = vs.student_detail(port, world, name)
            if final:
                assert ranges.count() == 0, (
                    f"{name} reads Final but shows {ranges.all_inner_texts()}")
            elif detail.get("boundary_at_risk") and detail.get("score_low") is not None:
                assert ranges.count() == 1, f"{name} is provisional but shows no range"
                said = ranges.inner_text()
                expected_span = f"{detail['score_low']:g}–{detail['score_high']:g}"
                assert expected_span in said, (name, said)
            # Every confidence figure is a served figure's rounding; 0% has no source.
            figures = page.locator(
                ".conf, .conf-t, .conf-chip, .conf-meter").all_inner_texts()
            for figure in figures:
                for percent in PERCENT.findall(figure):
                    assert float(percent) in served_pct, (
                        f"{name}: a confidence shows {percent}%, no served figure rounds to it")
            text = page.locator("main").inner_text()
            zero = ZERO_PERCENT.search(text)
            assert zero is None, f"{name} shows 0%: {text[max(0, zero.start() - 40):][:90]!r}"
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_reg_35_no_raw_unresolved_markup_on_any_route(served):
    # The negative control: the detector sees a planted raw tag, and not a clean sentence.
    raw = tuple(re.compile(re.escape(markup)) for markup in RAW_UNRESOLVED)
    assert _leaks("At first Tomas <unresolved>wo…</unresolved> if", raw)
    assert not _leaks("At first Tomas wo… if", raw)
    # The markup is in the world, and Keiko's page is the one that carries it: every route
    # is visited with Keiko's submission id, so the quote is on the page that is scanned.
    assert "<unresolved>" in vw.UNRESOLVED_QUOTE
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        problems = []
        for route in vc.ROUTES:
            _route(page, served["origin"], route, served["world"], vw.KEIKO)
            text = page.evaluate("() => document.body.innerText")
            problems += [f"{route}: {hit}" for hit in _leaks(text, raw)]
            if route.endswith("/results/students/{submission_id}"):
                assert page.locator(".criterion-card .unclear").count() >= 1, (
                    "the scanned student page holds no unresolved word, so the census is "
                    "vacuous")
        assert not problems, "raw reader markup reached a teacher:\n  " + "\n  ".join(problems)
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_reg_36_no_codenames_on_any_route(served):
    # The negative control: each planted codename is caught, and teacher words are not.
    planted = dict(zip(("settings an ", "Jev", "line C_Q3"),
                       ("Change settings an online AI service", "Jev suggested this level",
                        "the rubric line C_Q3")))
    for phrase, sample in planted.items():
        assert _leaks(sample, CODENAMES), f"the census cannot see {phrase!r}"
    assert not _leaks("Marked with ENG7-READ-01 version 1 · graders one AI grader",
                      CODENAMES)
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        problems = []
        for route in vc.ROUTES:
            _route(page, served["origin"], route, served["world"])
            text = page.evaluate("() => document.body.innerText")
            problems += [f"{route}: {hit}" for hit in _leaks(text, CODENAMES)]
        assert not problems, "a codename reached a teacher:\n  " + "\n  ".join(problems)
        assert not log.foreign_requests(), log.foreign_requests()
