"""TC-UI-87 — Results, the Overview tab (`console_visual_test_plan.md` §3.5, FR-UI-91; T14,
#1093).

The four tabs with Overview chosen; five tiles; the **Confidence in the grades** tile's
median over every visible final confidence and a ConfidenceDistribution whose segment widths
are the served `confidence_band` counts; **What to reteach** bars sorted by share missed,
descending; the grade distribution in the package's own grade names ("pass" / "fail") with
their counts; the agreement block inside 1280×720; and, at NFR-UI-09's stated 1440×900, a
page no taller than 1.2 screens.

Its regression, VI-123: a final grade never shows a range and a provisional one reads
"Provisional (range a–b)"; no grade anywhere shows "confidence 0%".

**World.** `visual_world.serve_vis_world` (rA2 after the teacher's actions). The seed's four
grades come back final, so the fixture mints **Keiko's** grade a provisional revision with
the stored range 7–8 (the plan §2.4's "one provisional total with a range") through the
ledger's append-only rule; **Amara** stays final *and* at risk, the negative control that
proves the final arm of VI-123 is not vacuous.

**Oracles.** Exact read values fetched in the same test, and the hand constants below — the
median 89%, the counts High 9 / Medium 4 / Low 2, the reteach rows, Keiko's "7–8" — so a read
and a screen wrong together still fail. The confidence median's 15 values: Amara 0.58, 0.80,
0.7999, 0.90; Ines 0.5999, 0.89, 0.91, 0.92; Jonas 0.60, 0.93, 0.95 (no figure on Q1 aspect 2);
Keiko 0.75, 0.85, 0.94, 0.95 — the middle one, 0.89.

**Disclosed.** NFR-UI-09 measures budgets "at 1440×900 unless stated"; TC-UI-87 states no
viewport for its height, so the height is measured at 1440×900. At 1280×720 the same page is
957 px (1.33 screens), which no assertion here covers — reported in the PR.

**Written ahead: no** — the Results rebuild (#1074) is merged.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa, visual_screens as vs, visual_world as vw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

FOLD = {"width": 1280, "height": 720}
BUDGET = {"width": 1440, "height": 900}
BUDGET_SCREENS = 1.2
TABS = ("Overview", "Students", "Questions", "Downloads")
TILE_LABELS = ("Class average", "Pass rate", "Flagged", "Time", "Confidence in the grades")

#: The hand constants (§2.4), for the world rA2 after the teacher's actions: 15 visible final
#: confidences with 0.89 the middle one, and their bands 9 / 4 / 2.
EXPECTED_MEDIAN = "89%"
EXPECTED_BANDS = {"high": 9, "medium": 4, "low": 2}
EXPECTED_DISTRIBUTION_LEGEND = "High 9 · Medium 4 · Low 2"
#: What to reteach: (criterion, label, missed of graded), highest share first — Q1 aspect 2
#: (absent for Jonas; Ines's was changed to present) then the three nothing missed, in the
#: package's scale order.
EXPECTED_RETEACH = (("C_Q1_aspect2", "Q1", 1, 4), ("C_Q1_aspect1", "Q1", 0, 4),
                    ("C_Q2", "Q2", 0, 4), ("C_Q3", "Q3", 0, 4))
#: The package's grade names and their counts (KEIKO's grade is unchanged by the mint).
EXPECTED_GRADES = {"pass": 2, "fail": 2}
EXPECTED_GRADE_SUMMARY = "Students per grade. pass: 2, fail: 2"
#: VI-123's two rows, by hand: Keiko is provisional with the stored 7–8; Amara is final and
#: at risk, so she shows her grade and no range.
PROVISIONAL_RANGE = "Provisional (range 7–8)"


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-overview")) as world:
        vs.mint_provisional_grade(world["store"], world["world"], vw.KEIKO, 7.0, 8.0)
        yield world


def _inside(box: dict[str, Any] | None, viewport: dict[str, int]) -> bool:
    return box is not None and box["x"] >= 0 and box["y"] >= 0 and \
        box["x"] + box["width"] <= viewport["width"] and \
        box["y"] + box["height"] <= viewport["height"]


def _reteach_rows(doc: dict[str, Any]) -> list[tuple[str, str, int, int]]:
    """The screen's own reteach recipe (Results.tsx `ReteachBars`): per scale, the visible
    students at the scale's lowest level over those with a visible line, sorted by that
    share, highest first, ties in scale order (a stable sort, as JS's is)."""
    lines = vs.visible_lines(doc)
    rows = []
    for scale in doc["scales"]:
        lowest = scale["levels"][0]
        graded = missed = 0
        for line in lines:
            if line["criterion_id"] != scale["criterion_id"]:
                continue
            graded += 1
            if line["criterion_band"] == lowest:
                missed += 1
        if graded > 0:
            rows.append((scale["criterion_id"], scale["label"], missed, graded))
    return sorted(rows, key=lambda row: -row[2] / row[3])


def test_tc_ui_87_results_overview(served):
    world, port = served["world"], served["port"]
    doc = vs.results(port, world)
    lines = vs.visible_lines(doc)
    mid = vs.confidence_pct(vs.median(vs.line_confidences(lines)))
    assert mid == EXPECTED_MEDIAN
    assert vs.band_counts(lines) == EXPECTED_BANDS
    grades = {student["full_name"]: student for student in doc["students"]}
    assert grades[vw.KEIKO]["state"] == "provisional", "fixture: Keiko is not provisional"
    assert grades[vw.AMARA]["state"] == "final" and grades[vw.AMARA]["boundary_at_risk"], (
        "fixture: no final-and-at-risk control for VI-123")

    with spa.spa_page(served["origin"], viewport=FOLD) as (page, log):
        assert vs.open_route(page, served["origin"], "/results") == "Results"

        # 1. The four tabs, Overview selected.
        tabs = page.get_by_role("tab")
        assert tabs.count() == 4, tabs.all_inner_texts()
        tab_texts = tabs.all_inner_texts()
        assert all(text.startswith(label) for text, label in zip(tab_texts, TABS)), tab_texts
        # The counts beside Students and Questions are the read's own.
        assert tab_texts[1].endswith(str(len(doc["students"]))), tab_texts[1]
        assert page.get_by_role("tab", name="Overview").get_attribute("aria-selected") == "true"
        for other in TABS[1:]:
            assert page.get_by_role("tab", name=other).get_attribute("aria-selected") == "false"

        # 2. Five tiles, the confidence tile's median and distribution.
        tiles = page.locator(".results-tiles .stat-tile")
        assert tiles.count() == 5, tiles.count()
        assert page.locator(".results-tiles .stat-label").all_inner_texts() == list(TILE_LABELS)
        value = page.locator('[data-field="results.confidence_median"]')
        assert value.count() == 1
        assert value.inner_text().strip() == mid, value.inner_text()
        assert len(vs.line_confidences(lines)) == 15
        segments = page.locator(".conf-dist-seg")
        assert segments.evaluate_all(
            "els => els.map(e => [e.dataset.band, Number(e.dataset.count)])") == \
            [[band, count] for band, count in EXPECTED_BANDS.items()]
        track = page.locator(".conf-dist-track").bounding_box()
        assert track is not None and track["width"] > 0
        total = sum(EXPECTED_BANDS.values())
        for band, count in EXPECTED_BANDS.items():
            box = page.locator(f'.conf-dist-seg[data-band="{band}"]').bounding_box()
            assert box is not None
            share = box["width"] / track["width"]
            assert abs(share - count / total) < 0.005, (
                f"{band}: segment {share:.3f} of the track, {count}/{total} expected")
        assert page.locator(".conf-dist-legend").inner_text() == EXPECTED_DISTRIBUTION_LEGEND

        # 3. What to reteach, highest share missed first.
        bars = page.locator(".reteach-bars li")
        assert bars.count() == len(EXPECTED_RETEACH)
        captions = bars.locator(".stat-bar-caption").all_inner_texts()
        labels = bars.locator(".stat-bar-label").all_inner_texts()
        assert list(zip(captions, labels)) == [
            (label, f"{missed} of {graded} missed")
            for _criterion, label, missed, graded in EXPECTED_RETEACH]
        assert _reteach_rows(doc) == list(EXPECTED_RETEACH)
        shares = [missed / graded for _c, _l, missed, graded in EXPECTED_RETEACH]
        assert shares == sorted(shares, reverse=True), "the fixture's order is not descending"
        shown_fills = bars.locator(".stat-bar-fill").evaluate_all(
            "els => els.map(e => parseFloat(e.style.width))")
        assert all(left >= right for left, right in zip(shown_fills, shown_fills[1:])), (
            shown_fills)

        # 4. The grade distribution in the package's own names, with counts.
        assert tuple(sorted({student["grade"] for student in doc["students"]})) == \
            tuple(sorted(vw.GRADE_NAMES))
        distribution = page.locator(".grade-dist")
        assert distribution.count() == 1
        assert distribution.locator("figcaption").inner_text() == EXPECTED_GRADE_SUMMARY
        segments = distribution.locator(".grade-dist-seg").evaluate_all(
            "els => els.map(e => e.dataset.grade)")
        assert sorted(segments) == sorted(EXPECTED_GRADES), segments
        served_counts = {name: sum(1 for student in doc["students"]
                                   if student.get("grade") == name) for name in EXPECTED_GRADES}
        assert served_counts == EXPECTED_GRADES

        # 5. The agreement block inside the fold (TC-UI-36).
        agreement = page.locator(".agreement-block")
        assert agreement.count() == 1, "no agreement block on the Overview"
        assert _inside(agreement.first.bounding_box(), FOLD), agreement.first.bounding_box()

        # VI-123: a final grade never shows a range; a provisional one reads its range.
        page.get_by_role("tab", name="Students").click()
        rows = page.locator("tr.result-student")
        rows.first.wait_for()
        for student in doc["students"]:
            row = rows.filter(has_text=student["full_name"]).first
            assert row.count() == 1, student["full_name"]
            ranges = row.locator(".grade-range")
            if student["state"] == "final":
                assert ranges.count() == 0, (
                    f"{student['full_name']} (final) shows a range: {ranges.all_inner_texts()}")
                # …and not as ordinary text under another class either: a span "4–7", or
                # the word "range", in a final student's row is the VI-123 sentence back.
                text = row.inner_text()
                assert not re.search(r"\d\s*[–-]\s*\d", text), (student["full_name"], text)
                assert "range" not in text.lower(), (student["full_name"], text)
            else:
                assert ranges.count() == 1, f"{student['full_name']} is provisional, no range"
                assert ranges.inner_text() == PROVISIONAL_RANGE, ranges.inner_text()
        keiko = rows.filter(has_text=vw.KEIKO).inner_text()
        assert "Total grade: " not in keiko, (
            "the rebuilt total reads its points; a legacy 'Total grade' sentence is back")
        main = page.locator("main").inner_text()
        zero = re.search(r"(?<![\d.])0(?:\.0+)?\s*%", main)
        context = "" if zero is None else main[max(0, zero.start() - 60):zero.end() + 10]
        assert zero is None, (
            f"a grade shows 0% where no confidence is exactly 0: {context!r}")
        assert "confidence 0%" not in main

        # 6. The *Overview's* height at NFR-UI-09's viewport: no more than 1.2 screens. Back
        # on the Overview first, so the Students tab's own height cannot stand in for it.
        page.set_viewport_size(BUDGET)
        page.wait_for_function("() => window.innerHeight === 900")
        page.get_by_role("tab", name="Overview").click()
        page.locator(".results-overview").wait_for()
        height, screen = page.evaluate(
            "() => [document.documentElement.scrollHeight, window.innerHeight]")
        assert screen == BUDGET["height"]
        assert height <= BUDGET_SCREENS * BUDGET["height"], (
            f"Overview is {height}px tall at 1440×900 (§ NFR-UI-09: "
            f"{BUDGET_SCREENS} × 900 = {BUDGET_SCREENS * BUDGET['height']:.0f}px)")
        assert not log.foreign_requests(), log.foreign_requests()
