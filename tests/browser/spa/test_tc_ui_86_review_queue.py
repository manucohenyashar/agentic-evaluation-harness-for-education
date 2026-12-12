"""TC-UI-86 — the review queue (`console_visual_test_plan.md` §3.5, FR-UI-90; T14, #1093).

The VIS world's queue on the rebuilt Review screen, driven against the queue the console
itself builds (`/api/v1/review-queue`): the time budget is a segmented control of
15 / 30 / 60 / custom; each item names its student and question in the teacher's words,
offers the package's levels as "Levels from your rubric · v<n>", draws the panel's votes as
VoteDots (one dot per grader at its level), each grader's level with its own meter, the
final level with its meter and its "Based on" line, and the evidence quote. **Accept** is
the item's only primary, and **Change** is disabled until another level is chosen (the
decision table below is exercised both ways). The header and the first group sit inside
1280×720 (TC-UI-46), and no text carries the codenames VI-115 names (`C_Q…`, `Jev`,
"settings an …").

**World.** `visual_world.serve_vis_world`: rA2 with the teacher's accept (Amara Q1 aspect 3)
and change (Ines Q1 aspect 2) applied through the console's own action, so the queue holds
one group (Q1 aspect 1, Keiko and Jonas) and three items — Amara and Jonas on Q1 aspect 2,
Ines on Q2. The hand constants in `_ITEMS` are that world's five queued cells, written down
from the read by hand; the test also compares every value with the read it fetched.

**Decision table (Change's disabled state).** Chosen level == proposed → Change disabled;
any other level chosen → Change enabled; back to the proposed level → disabled again.

**Disclosed.** The plan's "the header and the first group are inside 1280×720" is checked
on the group the world's queue actually builds (TC-UI-46 covers a group's discarding
layout); the items' order is the queue read's own (M-REVIEW ranks, the screen never
re-sorts), so the test walks the items in read order.

**Written ahead: no** — the review queue rebuild (#1073) is merged.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa, visual_screens as vs, visual_world as vw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": 720}
BAND_WORD = {"high": "High", "medium": "Medium", "low": "Low"}

#: The five queued cells of the VIS world after the teacher's own actions, as the queue
#: read serves them: (student, criterion, proposed level, final confidence, graders' votes).
#: Written down by hand from the world's §2.4 layout — the boundary figures, the 2-of-3
#: disagreement that was accepted away, and Ines's changed cell are why these five remain.
_ITEMS: tuple[tuple[str, str, str, float | None, tuple[tuple[str, str, float], ...]], ...] = (
    ("Amara Okafor", "C_Q1_aspect2", "present", 0.7999,
     (("Grader 1", "present", 0.74), ("Grader 2", "present", 0.71),
      ("Grader 3", "present", 0.77))),
    ("Jonas Berg", "C_Q1_aspect2", "absent", None,
     (("Grader 1", "absent", 0.74), ("Grader 2", "absent", 0.71),
      ("Grader 3", "absent", 0.77))),
    ("Ines Moreau", "C_Q2", "Adequate", 0.89,
     (("Grader 1", "Adequate", 0.74), ("Grader 2", "Adequate", 0.71),
      ("Grader 3", "Adequate", 0.77))),
)
#: The one group: Q1 aspect 1's two students, both marked present.
_GROUP_SIZE = 2
_GROUP_CRITERION = "C_Q1_aspect1"

#: VI-115's leaks (TC-REG-36 owns the census; this case pins the queue route's own text).
FORBIDDEN = (re.compile(r"\bC_Q\d"), re.compile(r"\bJev\b"), re.compile(r"settings an "))


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-review")) as world:
        yield world


def _inside(box: dict[str, Any] | None, viewport: dict[str, int]) -> bool:
    return box is not None and box["x"] >= 0 and box["y"] >= 0 and \
        box["x"] + box["width"] <= viewport["width"] and \
        box["y"] + box["height"] <= viewport["height"]


def _basis_sentence(basis: dict[str, Any]) -> str:
    """The console's own "Based on" wording (`confidenceBasisSentence`), from the served
    `confidence_basis` — the screen formats these fields, it never recomputes them."""
    parts: list[str] = []
    if basis["graders_total"] > 0:
        parts.append(f"graders agreed {basis['graders_agreed']} of {basis['graders_total']}")
    low, high = basis.get("grader_confidence_min"), basis.get("grader_confidence_max")
    if low is not None and high is not None:
        low_pct = math.floor(low * 100 + 0.5)
        high_pct = math.floor(high * 100 + 0.5)
        parts.append(f"their own confidence {high_pct}%" if low_pct == high_pct
                     else f"their own confidence {low_pct}–{high_pct}%")
    parts.append("evidence quoted" if basis["evidence_quoted"] else "no evidence quoted")
    if basis.get("reading_confidence") is not None:
        parts.append(f"handwriting read {math.floor(basis['reading_confidence'] * 100 + 0.5)}%")
    for cap in basis.get("caps_fired") or []:
        parts.append(cap)
    return " · ".join(parts)


def test_tc_ui_86_the_review_queue(served):
    world, port = served["world"], served["port"]
    queue = vs.review_queue(port)
    version = next(run for run in vs.read(port, "/api/v1/context")["runs"]
                   if run["run_id"] == world.run_new)["provenance"]["version_label"]
    items = [entry for entry in queue["entries"] if entry["kind"] == "item"]
    groups = [entry for entry in queue["entries"] if entry["kind"] == "group"]

    # Fixture: the world's queue is the five cells `_ITEMS` and the group name.
    assert [(item["full_name"], item["criterion_id"], item["proposed_band"])
            for item in items] == [(name, criterion, band)
                                   for name, criterion, band, _conf, _votes in _ITEMS]
    assert [(group["criterion_id"], group["size"]) for group in groups] == \
        [(_GROUP_CRITERION, _GROUP_SIZE)]

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        assert vs.open_route(page, served["origin"], "/review") == "Review queue"

        # 1. The time budget is a segmented control of 15 / 30 / 60 / custom (FR-UI-90).
        budget = page.get_by_role("radiogroup", name="Time you have")
        assert budget.count() == 1, "no segmented time-budget control"
        assert budget.get_by_role("radio").all_inner_texts() == [
            "15 min", "30 min", "60 min", "Custom"]
        chosen = budget.locator("[role=radio][aria-checked=true]")
        assert chosen.count() == 1, f"{chosen.count()} budget segments are chosen"
        assert chosen.first.inner_text() == f"{queue['budget_minutes']} min", (
            "the chosen segment is not the budget the queue was built for")
        assert page.locator("form.review-budget select").count() == 0, (
            "the budget is a dropdown, not a segmented control")

        # 2. The header and the first group are inside 1280×720 (TC-UI-46).
        header = page.locator(".review-header")
        assert header.count() == 1
        assert _inside(header.bounding_box(), VIEWPORT), header.bounding_box()
        first_group = page.locator(".review-group").first
        assert first_group.count() == 1, "fixture: the queue holds no group"
        assert _inside(first_group.bounding_box(), VIEWPORT), first_group.bounding_box()
        assert first_group.locator(".review-sample .review-paper").count() == _GROUP_SIZE

        # 3. Each item, value by value.
        cards = page.locator(".review-item")
        assert cards.count() == len(items)
        for index, (served_item, hand) in enumerate(zip(items, _ITEMS)):
            name, criterion, band, confidence, votes = hand
            card = cards.nth(index)

            # The student's full name and the question by its teacher name.
            head = card.locator(".review-item-head").inner_text()
            assert head.startswith(name), head
            assert served_item["question_label"] in head, head
            assert "C_Q" not in head, f"the head leaks the codename: {head!r}"

            # "Levels from your rubric · v<n>", from the run's own version label.
            legend = card.locator("fieldset.review-levels legend").inner_text()
            assert legend.startswith(f"Levels from your rubric · v{version}"), legend
            assert card.locator("fieldset.review-levels input[type=radio]").evaluate_all(
                "els => els.map(e => e.value)") == served_item["levels"]

            # VoteDots: one dot per grader, at that grader's level.
            dots = card.locator(".vote-dots")
            assert dots.count() == 1, "no VoteDots on the item"
            counts = [sum(1 for vote in votes if vote[1] == level)
                      for level in served_item["levels"]]
            assert dots.get_attribute("aria-label") == ", ".join(
                f"{level}: {count}" for level, count in zip(served_item["levels"], counts))
            assert card.locator(".vote-dot").count() == len(votes), (
                "the dots are not one per grader")
            for level, count in zip(served_item["levels"], counts):
                assert card.locator(
                    f".vote-level:has(.vote-level-name:text-is('{level}')) .vote-dot"
                ).count() == count, level

            # Per grader: the level and that grader's own meter.
            rows = card.locator(".review-grader")
            assert rows.count() == len(votes), f"{name}: {rows.count()} grader rows"
            for seat, (grader, level, own) in enumerate(votes):
                row = rows.nth(seat)
                assert row.locator(".review-grader-name").inner_text() == grader
                assert row.locator(".review-grader-level").inner_text() == level
                meter = row.locator(".conf, .conf-t").first
                assert meter.count() == 1, f"{grader}: no confidence meter"
                assert vs.confidence_pct(own) in meter.inner_text(), (
                    f"{grader}: meter reads {meter.inner_text()!r}")

            # The final meter and its "Based on" line — or, with no confidence recorded,
            # the "—" that never renders as 0% (TC-UI-91's rule; VI-123's).
            final = card.locator(".review-final")
            assert final.count() == 1
            assert final.get_attribute("data-final-level") == band
            if confidence is None:
                assert served_item["confidence"] is None
                final_meter = final.locator(".conf").first
                assert final_meter.inner_text().strip() == "—"
                assert final_meter.get_attribute("title") == "Not recorded"
                assert card.locator(".review-basis").count() == 0, (
                    "a line with no confidence shows a 'Based on' sentence")
            else:
                assert served_item["confidence"] == confidence, (name, served_item["confidence"])
                meter_text = final.locator(".conf").first.inner_text()
                assert vs.confidence_pct(confidence) in meter_text, meter_text
                assert BAND_WORD[served_item["confidence_band"]] in meter_text, meter_text
                basis = card.locator(".review-basis")
                assert basis.count() == 1, f"{name}: no 'Based on' line"
                assert basis.inner_text() == "Based on: " + \
                    _basis_sentence(served_item["confidence_basis"])
                assert basis.inner_text().count("Based on:") == 1

            # The evidence quote.
            assert served_item["quotes"], f"fixture: {name}'s item quotes nothing"
            evidence = card.locator(".evidence blockquote")
            assert evidence.count() >= 1
            assert served_item["quotes"][0] in evidence.first.inner_text()

            # Accept is the only primary; Change waits for another level (decision table).
            actions = card.locator(".review-actions")
            assert actions.get_by_role("button", name="Accept").count() == 1
            assert actions.get_by_role("button", name="Change").count() == 1
            primaries = actions.locator(".button-primary")
            assert primaries.count() == 1, (
                f"{name}: {primaries.count()} primaries in the item's actions")
            assert primaries.inner_text().strip() == "Accept"
            change = actions.get_by_role("button", name="Change")
            assert change.is_disabled(), f"{name}: Change is enabled before a level is chosen"
            radios = card.locator("fieldset.review-levels input[type=radio]")
            other = next(level for level in served_item["levels"] if level != band)
            card.locator(f"fieldset.review-levels input[type=radio][value='{other}']").check()
            assert change.is_enabled(), f"{name}: Change stays disabled after choosing {other}"
            card.locator(f"fieldset.review-levels input[type=radio][value='{band}']").check()
            assert change.is_disabled(), (
                f"{name}: Change is enabled again once the proposed level is re-chosen")

        # 4. No codename on the route (VI-115).
        main = page.locator("main").inner_text()
        for pattern in FORBIDDEN:
            assert not pattern.search(main), f"{pattern.pattern} on /review: {main[:400]!r}"
        assert not log.foreign_requests(), log.foreign_requests()
