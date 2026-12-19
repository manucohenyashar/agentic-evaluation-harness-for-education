"""TC-UI-89 — one student's page (`console_visual_test_plan.md` §3.5, FR-UI-92, R66; T14,
#1093), with its regression VI-131 (TC-REG-35 owns the census; this case pins the page).

**The header.** The avatar, the full name, the total at the `3xl` size (30 px), the package's
grade pill, the final/provisional pill, and "Lowest confidence" = the lowest of the student's
served line confidences.

**The order.** ← and → walk the Results sort order (the label order the Students table opens
on): Amara Okafor (the first, so ← is disabled) → Ines Moreau → Jonas Berg → Keiko Tanaka
(the last, so → is disabled). Every link in the chain is asserted — Ines's and Jonas's both
neighbours — so a hard-wired alphabetical walk of the wrong length fails. Each criterion's
card reads, in DOM order: "Your rubric, <level>: <descriptor>", the evidence quote (one
marker, never a list bullet — and the grader's own cited span from the read, not just any
quoted text), each grader's level with its confidence (G1…Gn), then the final level with its
meter and its "Based on" line. "How was this graded?" is a 14 px tertiary link below the
question's score, and the feedback paragraph stays within the 72 ch measure.

**VI-131.** Keiko's Q3 quote carries the reader's `<unresolved>wo…</unresolved>` markup: the
page renders it as an `.unclear` span with its tooltip, and the raw `<unresolved` never
appears in the text.

**The footer.** The `.grade-footer` is `main`'s last child and reads "Graded on your
rubric: …" (delta §4's Footer row; the plan's TC-UI-89). This is the one limb the shipped
build does not meet as of the merge of #1068: `GradeFooter` still renders the pre-rebuild
"Marked with …" line (FR-UI-51), which the older TC-UI-50 pins. The case is written to the
plan and this failure is reported in the PR rather than weakened here.

**World.** `visual_world.serve_vis_world` (rA2 after the teacher's actions), with one
narrative row seeded for Amara: the seeded world runs no M-SYNTH pass, so no student has a
feedback paragraph for the 72 ch measure. Descriptors are read from the teacher's own test
(`/api/v1/packages/test`), the same read the page formats.

**Written ahead: no** — the student-detail rebuild (#1068) is merged.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa, visual_screens as vs, visual_world as vw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1440, "height": 900}
MEASURE_CH = 72
BAND_WORD = {"high": "High", "medium": "Medium", "low": "Low"}
#: The narrative row Amara's page renders; long enough to fill the measure so the 72 ch cap
#: is what bounds it.
FEEDBACK = (
    "Amara names Tomas as the main character from the first line and shows how he changes, "
    "quoting the lamp and the climb at the end of the story. The answer explains his motive "
    "with two pieces of evidence from the text, and both pieces are quoted rather than "
    "paraphrased. One aspect — the setting — is named later than a reader might expect, but "
    "it is answered by the second paragraph and does not change the overall judgement.")

#: TC-UI-89's hand constants for Amara's page (rA2 after the accept): the order and the
#: bands' words.
AMARA_HEADER_ORDER = (vw.AMARA, vw.INES, vw.JONAS, vw.KEIKO)


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-student")) as world:
        vs.seed_narrative(world["store"], world["world"], vw.AMARA, FEEDBACK)
        yield world


def _follows(first: Any, second: Any) -> bool:
    """Whether `first` precedes `second` in DOM order."""
    return bool(first.evaluate(
        "(a, b) => !!(a.compareDocumentPosition(b) & 4)", second.element_handle()))


def _basis_sentence(basis: dict[str, Any]) -> str:
    parts: list[str] = []
    if basis["graders_total"] > 0:
        parts.append(f"graders agreed {basis['graders_agreed']} of {basis['graders_total']}")
    low, high = basis.get("grader_confidence_min"), basis.get("grader_confidence_max")
    if low is not None and high is not None:
        lo, hi = (math.floor(value * 100 + 0.5) for value in (low, high))
        parts.append(f"their own confidence {hi}%" if lo == hi
                     else f"their own confidence {lo}–{hi}%")
    parts.append("evidence quoted" if basis["evidence_quoted"] else "no evidence quoted")
    if basis.get("reading_confidence") is not None:
        parts.append(f"handwriting read {math.floor(basis['reading_confidence'] * 100 + 0.5)}%")
    parts.extend(basis.get("caps_fired") or [])
    return " · ".join(parts)


def _descriptors(port: int, package_id: str) -> dict[tuple[str, str], str]:
    """The teacher's descriptor per (criterion, level) from the test-rubrics read."""
    rubrics = vs.read(port, "/api/v1/packages/test", package=package_id)
    return {(line["criterion_id"], level["name"]): level["descriptor"]
            for question in rubrics["questions"] for line in question["rubrics"]
            for level in line["score_levels"]}


def test_tc_ui_89_student_detail(served):
    world, port = served["world"], served["port"]
    detail = vs.student_detail(port, world, vw.AMARA)
    doc = vs.results(port, world)
    # Descriptors hang off the package the run graded; its id is on the context read.
    context = vs.read(port, "/api/v1/context")
    package_id = next(run["package_id"] for run in context["runs"]
                      if run["run_id"] == world.run_new)
    descriptors = _descriptors(port, package_id)

    # The Results sort order (label order), and the fixture's four students.
    ordered = sorted(student["full_name"] for student in doc["students"])
    assert tuple(ordered) == AMARA_HEADER_ORDER

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        assert vs.open_route(
            page, served["origin"],
            f"/results/students/{world.submissions[vw.AMARA]}") == "Student"

        # 1. The header.
        header = page.locator(".student-header")
        assert header.count() == 1
        assert header.locator(".avatar").count() == 1, "the header shows no avatar"
        assert header.locator(".student-name").inner_text() == vw.AMARA
        total = header.locator(".student-total-value")
        assert total.inner_text() == str(int(detail["total_points"])), total.inner_text()
        assert total.evaluate("e => getComputedStyle(e).fontSize") == "30px", (
            "the total is not at the 3xl size (30 px)")
        pills = header.locator(".student-badges .pill").all_inner_texts()
        assert detail["grade"] in [pill.strip() for pill in pills], pills
        in_review = sum(1 for criterion in detail["criteria"]
                        if criterion.get("hidden_until_blind") is not True
                        and (criterion["state"] != "final" or criterion["routing"] == "queued"))
        expected_state_pill = (f"Provisional · {in_review} in review" if in_review
                               else "Provisional" if detail["state"] != "final" else "Final")
        assert [pill.strip() for pill in pills].count(expected_state_pill) == 1, pills
        lowest = min(criterion["confidence"] for criterion in detail["criteria"]
                     if criterion.get("confidence") is not None)
        lowest_meter = header.locator(".student-confidence")
        assert lowest_meter.inner_text().startswith("Lowest confidence"), (
            lowest_meter.inner_text())
        assert vs.confidence_pct(lowest) in lowest_meter.inner_text(), lowest_meter.inner_text()

        # 2. ← and → walk the Results sort order; the first student's ← is disabled.
        nav = page.locator(".student-nav")
        back = nav.locator(".student-nav-button").first
        assert back.evaluate("e => e.tagName") == "SPAN" and \
            back.get_attribute("aria-disabled") == "true", "the first student's ← is enabled"
        forward = nav.get_by_role("link", name="Next student")
        assert forward.count() == 1
        assert forward.get_attribute("href") == f"#/results/students/{world.submissions[vw.INES]}"
        forward.click()
        page.locator(".student-name").filter(has_text=vw.INES).wait_for()
        assert world.submissions[vw.INES] in page.url
        # Ines is the middle student: both neighbours are hers, in the sort order.
        previous = page.get_by_role("link", name="Previous student")
        assert previous.get_attribute("href") == \
            f"#/results/students/{world.submissions[vw.AMARA]}"
        middle_forward = page.get_by_role("link", name="Next student")
        assert middle_forward.get_attribute("href") == \
            f"#/results/students/{world.submissions[vw.JONAS]}"
        previous.click()
        page.locator(".student-name").filter(has_text=vw.AMARA).wait_for()
        # Jonas's neighbours too, so the whole chain — not just its ends — is the order.
        vs.open_route(page, served["origin"], f"/results/students/{world.submissions[vw.JONAS]}")
        assert page.get_by_role("link", name="Previous student").get_attribute("href") == \
            f"#/results/students/{world.submissions[vw.INES]}"
        assert page.get_by_role("link", name="Next student").get_attribute("href") == \
            f"#/results/students/{world.submissions[vw.KEIKO]}"
        # The last student's → is disabled.
        assert vs.open_route(
            page, served["origin"],
            f"/results/students/{world.submissions[vw.KEIKO]}") == "Student"
        page.locator(".student-name").filter(has_text=vw.KEIKO).wait_for()
        keiko_nav = page.locator(".student-nav")
        assert keiko_nav.get_by_role("link", name="Next student").count() == 0, (
            "the last student's → is enabled")
        assert keiko_nav.locator(
            'span[aria-disabled="true"]', has_text="→").count() == 1

        # 3. Back on Amara: each criterion's card in the design's order.
        vs.open_route(page, served["origin"], f"/results/students/{world.submissions[vw.AMARA]}")
        cards = page.locator(".criterion-card")
        assert cards.count() == len(detail["criteria"]) == 4
        for index, criterion in enumerate(detail["criteria"]):
            card = cards.nth(index)
            band = criterion["criterion_band"]
            rubric = card.locator(".rubric-line")
            expected_rubric = f"Your rubric, {band}"
            descriptor = descriptors.get((criterion["criterion_id"], band), "")
            if descriptor:
                expected_rubric += f": {descriptor}"
            assert rubric.inner_text().strip() == expected_rubric, (index, rubric.inner_text())
            quote = card.locator(".evidence blockquote").first
            assert quote.count() == 1, f"{criterion['criterion_id']}: no evidence quote"
            said = quote.inner_text()
            assert said.count("“") == 1 and said.count("”") == 1, (
                f"the quote carries more than one marker: {said!r}")
            # The quote is the paper's own words: the first unique span the graders cited.
            cited = [span for grader in criterion["graders"] for span in grader["cited"]]
            first_quote = next(iter(dict.fromkeys(cited)))
            assert said == f"“{first_quote}”", (criterion["criterion_id"], said, first_quote)
            assert quote.evaluate("e => e.parentElement.classList.contains('evidence')"), (
                "the card's quote is nested in a list item (a bullet above the quote)")
            graders = card.locator(".grader-strip li")
            assert graders.count() == len(criterion["graders"])
            for seat, grader in enumerate(criterion["graders"]):
                row = graders.nth(seat)
                assert row.locator("strong").inner_text() == grader["grader"]
                assert via_level(row) == (grader["score_level"] or "no level")
                assert vs.confidence_pct(grader["confidence"]) in row.inner_text() or \
                    (grader["confidence"] is None and "—" in row.inner_text()), (
                    grader, row.inner_text())
            final = card.locator(".criterion-final")
            assert final.count() == 1
            assert final.get_attribute("data-final-level") == band
            meter = final.locator(".conf").first
            if criterion.get("confidence") is None:
                assert meter.inner_text().strip() == "—"
                assert card.locator(".conf-basis").count() == 0
            else:
                assert vs.confidence_pct(criterion["confidence"]) in meter.inner_text()
                assert BAND_WORD[criterion["confidence_band"]] in meter.inner_text()
                basis = card.locator(".conf-basis")
                assert basis.count() == 1, f"{criterion['criterion_id']}: no 'Based on' line"
                assert basis.inner_text() == "Based on: " + _basis_sentence(
                    criterion["confidence_basis"])
            # DOM order, with the reverse arm so a flipped order cannot pass.
            order = (".rubric-line", ".evidence", ".grader-strip", ".criterion-final")
            for before, after in zip(order, order[1:]):
                first, second = card.locator(before).first, card.locator(after).first
                assert _follows(first, second), (
                    f"{criterion['criterion_id']}: {before} does not precede {after}")
                assert not _follows(second, first), (before, after)

        # 4. "How was this graded?": 14 px, tertiary, below the question's score.
        links = page.get_by_role("link", name="How was this graded?")
        assert links.count() == len(detail["questions"]) == 3
        heads = page.locator(".question-head")
        assert heads.count() == 3
        for index in range(links.count()):
            link = links.nth(index)
            assert link.evaluate("e => getComputedStyle(e).fontSize") == "14px"
            assert "tertiary-link" in (link.get_attribute("class") or "")
            head = heads.nth(index).bounding_box()
            box = link.bounding_box()
            assert box is not None and head is not None and box["y"] > head["y"] + head["height"]

        # 5. The feedback stays within the 72 ch measure.
        feedback = page.locator(".narrative-text.student-feedback")
        assert feedback.count() == 1, "fixture: no feedback paragraph on the page"
        assert FEEDBACK.startswith(feedback.first.inner_text().strip()[:40]), (
            feedback.first.inner_text()[:80])
        width_ch = vs.ch_count(page, feedback.first)
        assert width_ch <= MEASURE_CH + 0.5, f"the feedback is {width_ch:.1f} ch wide"

        # 6. VI-131: the <unresolved> quote as an unclear-word span, never raw.
        vs.open_route(page, served["origin"], f"/results/students/{world.submissions[vw.KEIKO]}")
        page.locator(".student-name").filter(has_text=vw.KEIKO).wait_for()
        unclear = page.locator(".criterion-card .unclear:visible")
        assert unclear.count() >= 1, "the unresolved word renders no unclear span"
        assert unclear.first.inner_text().strip() == "wo..."
        assert unclear.first.get_attribute("title") == (
            "Unclear word — the reader was not sure of this word")
        keiko_text = page.locator("main").inner_text()
        assert "<unresolved" not in keiko_text and "</unresolved" not in keiko_text

        # 7. The footer: main's last child, reading "Graded on your rubric: …".
        footer = page.locator(".grade-footer")
        assert footer.count() == 1, "the page carries no .grade-footer"
        assert footer.evaluate(
            "e => e.parentElement.tagName === 'MAIN' "
            "&& e === e.parentElement.lastElementChild"), (
            "the grade footer is not the last child of main")
        line = footer.inner_text()
        assert line.startswith("Graded on your rubric: "), (
            f"the footer reads {line!r}, not 'Graded on your rubric: …'")
        assert not log.foreign_requests(), log.foreign_requests()


def via_level(row: Any) -> str:
    """The level a grader strip row shows: its second child (the level span)."""
    return row.evaluate("e => e.children[1].innerText")
