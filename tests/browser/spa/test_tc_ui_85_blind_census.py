"""TC-UI-85 — the blind sample stays blind (`console_visual_test_plan.md` §3, T13; FR-UI-89,
ADR-74; P0, RK-2).

**Input.** `/review/blind` on the VIS world (`tests/support/visual_world.py`), at 1440×900 (the
plan's default width), with the draw open: the screen lists every seat the draw holds.

**The census, and what each arm proves.**
- **Classes and hooks:** no `conf*`, `vd`, `lv-vote` or confidence/vote/grade-row class, and no
  `data-grader`/`data-grader-level`/`data-final-level`/`data-band-control` hook — any
  `ConfidenceMeter` is caught by its `conf` class and by its confidence `role=meter`.
- **Colour:** no element's computed colour, background, border or outline is a `conf*` or
  `disagree` token value (`visual_census.blind_colour_values` is the oracle). `confTrack` is
  excluded: it is the same value as `line`, which the blind cards border in.
- **Words:** neither the visible text nor the accessible names carry "Grader", "confidence"
  or "AI" as a whole word. Accessible names count because a screen reader reads an
  `aria-label` a text census cannot see.
- **Selection:** the screen marks no level as selected or suggested — no checked radio, no
  `[aria-checked=true]`, no proposed-band marker.
- **The read:** `/api/v1/blind-seats` carries exactly its four top-level keys, every seat
  exactly TC-REVIEW-106's eight (`seat_id`, `student_name`, `question`, `criterion_id`,
  `answer_text`, `page_refs`, `bands`, `draft_band`), and no AI field anywhere — TC-UI-45
  extended to `confidence`, `confidence_band`, `confidence_basis` and `votes` (and to a
  camelCase spelling). Its own negative fixture, `test_tc_ui_85_api_field_census_negative_…`,
  proves the pure helper reports a field at every depth.
- **Layout:** the level cards are all unselected on first load; Skip is on the left with its
  cost stated (R62) and Finish is the one primary on the right; "Page 1 of 1" sits outside
  the answer's `blockquote`.

**The adversarial case.** The cumulative census is only worth its green if it can see a leak.
It is run first on the clean screen, then again with the review queue's shared grade row
(`GradesBlock` + `LevelChoices`: VoteDots, per-grader levels and `ConfidenceMeter`s, the final
meter and its "Based on" line, the proposed level checked) mounted into the first blind seat.
The census must fail on that page and name each arm — class, hook, colour, word, selection.
The plan calls this a test-only fixture route; the committed bundle is prebuilt and carries no
fixture route, so — exactly as TC-UI-56's negative does with its injected `padding: 13px` —
the fixture is applied test-side, using the shared component's own DOM. That proves the
census can see the leak, which is what the case is for.

**The world's answers.** `seed_vis_world` seeds the graded cells but no canonical documents, and
the page note the plan names comes from a seat's `page_refs`. This file seeds one document per
paper with one region per question on page 1, so every drawn seat shows its answer and
"Page 1 of 1"; the texts are hand-written and carry none of the census's words.

**Written ahead: no.** #1073 (the blind and review rebuild) and #1080 (the VIS world) are
merged. The two browser cases carry `browser` + `integration`; the read's negative fixture is a
plain unit case. Isolation: the VIS world on a real store behind one loopback console, zero
egress.

**Known red (2026-12-12), reported not weakened.** The footer arm fails on the merged #1073
build: `.blind-skip`'s 72ch max-width (636 px) plus `.blind-finish` (235 px) exceed the `narrow`
page's 720 px footer, so the finish block wraps to a second row at x = 272 instead of the right
edge. Every other arm of the case — the absence census, the read's fields, the unselected
cards and "Page 1 of 1" — passes. The assertion is the plan's "Finish ... on the right", so it
stays as it is until the screen's footer is fixed.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import spa, visual_census as vc, visual_world as vw
from tests.support.console_redesign_world import _get_json
from tests.support.impl import require_path

VIEWPORT = {"width": 1440, "height": vc.VIEWPORT_HEIGHT}

#: TC-REVIEW-106's seat allowlist, written by hand (the read's contract, not the store's).
SEAT_KEYS = ("seat_id", "student_name", "question", "criterion_id", "answer_text",
             "page_refs", "bands", "draft_band")

#: R62 / FR-UI-89's cost sentence, verbatim (`BLIND_SKIP_COST` in the screen source).
SKIP_COST = ("Skipping means the marks are not checked against yours, so there is no new "
             "evidence about how accurate the marking is. Grades are delivered either way.")

#: The answer text each question's region holds. No forbidden word appears in any of them.
ANSWERS = {
    "Q1": "Tomas lights the lamp every evening, the way his grandmother taught him.",
    "Q2": "He stays because the village is where he belongs, and the harvest is not done.",
    "Q3": "At first Tomas was unsure of the road; by the end he was proud of the work.",
}

#: A clean `/api/v1/blind-seats` answer, for the field census's own negative fixture.
CLEAN_READ = {
    "run_id": "run-1",
    "state": "open",
    "seats": [{
        "seat_id": "seat-1",
        "student_name": "Amara Okafor",
        "question": "Q1",
        "criterion_id": "C_Q1_aspect1",
        "answer_text": "Tomas lights the lamp.",
        "page_refs": [1],
        "bands": [{"name": "present", "descriptor": "Names the main character."}],
        "draft_band": None,
    }],
    "progress": {"marked": 0, "total": 1},
}


def test_tc_ui_85_api_field_census_negative_an_ai_field_is_reported():
    """The read's negative fixture (test plan §2.3): a blind-seats answer carrying an AI
    field — at the top level, on a seat, or nested under a legitimate key — must be
    reported. Without this the browser case's clean read would pass even if the helper
    silently returned nothing."""
    assert vc.blind_response_problems(CLEAN_READ, seat_keys=SEAT_KEYS) == [], (
        "the clean read is already reported as leaky")
    leaky = {
        "top-level confidence": {**CLEAN_READ, "confidence": 0.9},
        "seat votes": {**CLEAN_READ, "seats": [
            dict(CLEAN_READ["seats"][0], votes=["present"])]},
        "nested snake_case": {**CLEAN_READ, "seats": [
            dict(CLEAN_READ["seats"][0],
                 bands=[{"name": "present", "descriptor": "", "confidence_band": "high"}])]},
        "nested camelCase": {**CLEAN_READ, "seats": [
            dict(CLEAN_READ["seats"][0],
                 bands=[{"name": "present", "descriptor": "", "confidenceBand": "high"}])]},
    }
    for where, read in leaky.items():
        problems = vc.blind_response_problems(read, seat_keys=SEAT_KEYS)
        assert problems, f"the field census did not report {where}: {read!r}"
        assert any(key in problem for problem in problems
                   for key in ("confidence", "votes")), (where, problems)


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    # The teacher's accept/change and the blind skip are not applied: this file needs the draw
    # open, and `blind-seats` opens it on a complete run.
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-blind"),
                            teacher_actions=False) as world:
        _seed_answer_documents(world["store"], world["world"])
        yield world


def _seed_answer_documents(store: Any, world: Any) -> None:
    """One canonical document per paper, one region per question on page 1: what makes a
    seat's `answer_text` and `page_refs` real (see the module docstring)."""
    cohort = store.cohort(vw.COHORT_ID)
    with cohort.transaction() as tx:
        for name, submission_id in world.submissions.items():
            document_id = f"doc-{vw.COHORT_ID}-{name.split()[0].lower()}"
            tx.execute(
                "INSERT INTO document (document_id, submission_id, content_hash, markdown, "
                "kind) VALUES (:d, :s, :h, '', 'submission')",
                d=document_id, s=submission_id, h=f"hash-{submission_id}")
            for position, (question, text) in enumerate(ANSWERS.items()):
                tx.execute(
                    "INSERT INTO document_region (region_id, document_id, page_no, "
                    "element_kind, question_id, content, position) "
                    "VALUES (:r, :d, 1, 'text', :q, :c, :p)",
                    r=f"reg-{document_id}-{question}", d=document_id, q=question, c=text,
                    p=position)


def _open_blind(page: Any, origin: str) -> None:
    """Load `/review/blind` and wait for the seat list the read renders."""
    page.goto(origin + "/#/review/blind", wait_until="networkidle")
    spa.wait_for_screen(page)
    page.locator("article.blind-seat").first.wait_for(state="visible")
    page.wait_for_load_state("networkidle")


def _blind_read(served: dict[str, Any]) -> dict[str, Any]:
    return _get_json(served["port"], "/api/v1/blind-seats")


def _census(page: Any) -> dict[str, Any]:
    return page.evaluate(vc.BLIND_CENSUS_JS, vc.blind_census_args())


@pytest.mark.browser
@pytest.mark.integration
def test_tc_ui_85_the_blind_sample_stays_blind(served):
    """TC-UI-85: the absence census, the read's fields, the unselected cards and the footer
    (see the module docstring)."""
    problems: list[str] = []
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open_blind(page, served["origin"])
        body = _blind_read(served)

        # --- the read: no AI field ---------------------------------------------------------
        problems += vc.blind_response_problems(body, seat_keys=SEAT_KEYS)
        if body.get("state") != "open":
            problems.append(f"the draw is {body.get('state')!r}, not open")
        seats = body.get("seats") if isinstance(body.get("seats"), list) else []
        progress = body.get("progress") if isinstance(body.get("progress"), dict) else {}
        if progress.get("total") != len(seats):
            problems.append(f"progress.total {progress!r} != {len(seats)} seat(s)")
        if progress.get("marked") != 0:
            problems.append(f"progress.marked is {progress.get('marked')!r}, not 0 on first load")
        if any(seat.get("draft_band") is not None for seat in seats
               if isinstance(seat, dict)):
            problems.append("a seat carries a draft on first load")

        # --- every drawn seat is on the screen, and the screen is blind --------------------
        shown = page.locator("article.blind-seat")
        if shown.count() != len(seats):
            problems.append(f"{shown.count()} seat card(s) for {len(seats)} drawn seat(s)")
        raw = _census(page)
        if raw["seats"] != len(seats):
            problems.append(f"the census saw {raw['seats']} seat card(s) of {len(seats)}")
        problems += vc.blind_census_problems(raw)

        # --- level cards all unselected on first load --------------------------------------
        expected_radios = sum(len(seat.get("bands") or []) for seat in seats
                              if isinstance(seat, dict))
        fieldsets = page.locator("fieldset.blind-levels")
        if fieldsets.count() != len(seats):
            problems.append(f"{fieldsets.count()} level fieldset(s) for {len(seats)} seat(s)")
        radios = page.locator("main input[type=radio]")
        if radios.count() != expected_radios:
            problems.append(f"{radios.count()} level radio(s), the read has {expected_radios}")
        if page.locator("main input[type=radio]:checked").count() != 0:
            problems.append("a level card is selected on first load")
        if page.locator("main [aria-checked=true]").count() != 0:
            problems.append("a level card is aria-checked on first load")

        # --- "Page 1 of 1" outside the answer's blockquote ---------------------------------
        if shown.count() == 0:
            problems.append("no seat card rendered, so the page note cannot be checked")
        for index in range(shown.count()):
            seat = shown.nth(index)
            note = seat.locator(".blind-page-note")
            if note.count() != 1:
                problems.append(f"seat {index + 1}: {note.count()} page note(s), expected 1")
                continue
            if note.inner_text().strip() != "Page 1 of 1":
                problems.append(f"seat {index + 1}: page note {note.inner_text()!r}")
            if note.evaluate("el => el.closest('blockquote') !== null"):
                problems.append(f"seat {index + 1}: the page note is inside the blockquote")
            if "Page 1 of 1" in seat.locator("blockquote.blind-answer").inner_text():
                problems.append(f"seat {index + 1}: the page note is quoted as the answer")

        assert not problems, ("TC-UI-85 / FR-UI-89 — the blind screen is not blind:\n  "
                              + "\n  ".join(problems[:80]))

        # --- the footer: Skip left with its cost, Finish the primary on the right ----------
        footer = page.locator(".blind-footer")
        skip_block = page.locator(".blind-skip")
        finish_block = page.locator(".blind-finish")
        assert footer.count() == skip_block.count() == finish_block.count() == 1, (
            "the blind footer's three blocks are not on the page")
        footer_box = footer.bounding_box()
        skip_box, finish_box = skip_block.bounding_box(), finish_block.bounding_box()
        assert footer_box and skip_box and finish_box, "a footer block has no box"
        assert abs(skip_box["x"] - footer_box["x"]) <= 1, (
            f"Skip is not on the left: {skip_box} vs the footer {footer_box}")
        footer_right = footer_box["x"] + footer_box["width"]
        finish_right = finish_box["x"] + finish_box["width"]
        assert abs(finish_right - footer_right) <= 1, (
            f"Finish is not on the right: {finish_box} vs the footer {footer_box}")
        assert skip_box["y"] < finish_box["y"] + finish_box["height"] and \
            finish_box["y"] < skip_box["y"] + skip_box["height"], (
            f"Finish is not on the same row as Skip: {skip_box} vs {finish_box}")
        skip = page.get_by_role("button", name="Skip and see results")
        finish = page.get_by_role("button", name="Finish", exact=True)
        assert skip.count() == 1 and finish.count() == 1, "the footer's two controls"
        assert "button-primary" not in (skip.get_attribute("class") or "").split(), (
            "Skip must not be the primary")
        assert "button-primary" in (finish.get_attribute("class") or "").split(), (
            "Finish must be the primary")
        assert page.locator(".blind-footer .button-primary").count() == 1, (
            "the footer has a second primary")
        cost = page.locator(".blind-skip .blind-skip-cost")
        assert cost.count() == 1, "Skip does not state its cost in the same view (R62)"
        assert cost.inner_text().strip() == SKIP_COST, cost.inner_text()
        assert spa.rejections(page) == [], spa.rejections(page)


#: The review queue's shared grade row (`GradesBlock` + `LevelChoices`, Review.tsx), mounted
#: into a blind seat by the adversarial case. Its classes, hooks, confidence colours,
#: accessible names and checked proposed level are what the census must see.
GRADE_ROW_FIXTURE = """
<div class="review-grades">
  <span class="vote-dots" role="img" aria-label="present: 1, absent: 0">
    <span class="vote-level"><span class="vote-level-name">present</span>
      <span class="vote-dot"></span></span>
  </span>
  <ul class="review-grader-list" aria-label="Each grader">
    <li class="review-grader" data-grader="AI judge" data-grader-level="present">
      <strong class="review-grader-name">AI judge</strong>
      <span class="review-grader-level">present</span>
      <span class="conf conf-high" data-band="high">
        <span class="conf-track" role="meter" aria-label="AI judge confidence 88%, High">
          <span class="conf-fill conf-fill-high" style="width: 88%"></span>
        </span>
        <span class="conf-figure">88%<span class="conf-word"> · High</span></span>
      </span>
    </li>
  </ul>
  <div class="review-final" data-final-level="present">
    <span class="review-final-label">Final</span>
    <strong class="review-final-level">present</strong>
    <span class="conf conf-low" data-band="low">
      <span class="conf-track" role="meter" aria-label="Final confidence 58%, Low">
        <span class="conf-fill conf-fill-low" style="width: 58%"></span>
      </span>
      <span class="conf-figure">58%<span class="conf-word"> · Low</span></span>
    </span>
  </div>
  <p class="review-basis">Based on: graders agreed 2 of 3 · their own confidence 64–88%</p>
</div>
<fieldset class="review-levels" data-band-control>
  <legend>Levels from your rubric · v1</legend>
  <label class="review-level">
    <input type="radio" name="fixture-level" value="present" checked>
    <span class="band-value">present</span><span class="band-note"> (proposed)</span>
  </label>
</fieldset>
"""


@pytest.mark.browser
@pytest.mark.integration
def test_tc_ui_85_adversarial_the_census_sees_a_grade_row_leak(served):
    """TC-UI-85's negative control: the shared grade row on the blind page must make the
    census fail, arm by arm (see the module docstring)."""
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
        _open_blind(page, served["origin"])
        args = vc.blind_census_args()

        clean = page.evaluate(vc.BLIND_CENSUS_JS, args)
        problems = vc.blind_census_problems(clean)
        assert not problems, (
            "the census is not clean on the untouched blind screen, so the negative control "
            "would prove nothing:\n  " + "\n  ".join(problems[:40]))

        page.evaluate(
            "(html) => document.querySelector('article.blind-seat')"
            ".insertAdjacentHTML('beforeend', html)", GRADE_ROW_FIXTURE)
        leaked = page.evaluate(vc.BLIND_CENSUS_JS, args)
        problems = vc.blind_census_problems(leaked)
        assert problems, "the census did not see the shared grade row mounted on the blind page"

        # Each arm names its leak, not just "something changed".
        classes = {hit["class"] for hit in leaked["class_hits"]}
        assert any(name.startswith("conf") for name in classes), (
            f"the class arm missed the meter: {sorted(classes)}")
        assert {"vote-dots", "review-grader", "band-value"} <= classes, sorted(classes)
        hooks = {hit["hook"] for hit in leaked["hook_hits"]}
        assert {"data-grader-level", "data-final-level", "data-band-control",
                "ConfidenceMeter"} <= hooks, sorted(hooks)
        tokens = {hit["token"] for hit in leaked["colour_hits"]}
        assert {"confHigh", "confLow"} <= tokens, sorted(tokens)
        words = {hit["word"].lower() for hit in leaked["word_hits"]}
        assert {"grader", "confidence", "ai"} <= words, sorted(words)
        assert leaked["selected"], "the selected-proposed level was not seen"
        assert any("present" in hit["value"] for hit in leaked["selected"]), leaked["selected"]
