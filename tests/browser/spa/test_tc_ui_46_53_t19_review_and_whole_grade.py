"""Validity T19 (issue #914): the SPA's Review screen as the HLD's S9, feedback before the
mark and the invariant census, the whole-grade screen, ranges and the finalize sentence, the
footer census, the monitor line, the crop, and the scoring-model Change — TC-UI-46…53.
Browser tier (E6), 1280x720.

| Case | What is asserted |
|---|---|
| TC-UI-46 | **Type 30, Go**: the header's sentences carry the service's numbers and sit inside 1280x720 with the first group (NFR-UI-06). The group renders above every item with its pattern sentence, three papers side by side, the level choices with the current one marked, **Apply to all n** and **Review one by one**; **Apply to all n** posts one `review group action` and writes one label per member. Each item renders feedback -> quotes -> levels (panel choices marked) -> Accept/Change/Skip -> "Flagged because: …" in DOM order. Census: no `input[type=number]`, no `inputmode=numeric`, every `.band-value` inside a `[data-band-control]`; no blind seat and no "blind" item; the blind sample is a link to its own screen. |
| TC-UI-47 | For every route showing a narrative and a band (student page, Review, whole-grade sample): the first narrative precedes the first band. On the student page the whole-paper narrative section (the L2 sentence) precedes the per-line cards. Every narrative carries no numeral and no `SYNTH_SCORE_CLAIM_PATTERNS` match. |
| TC-UI-48 | The whole-grade screen is reachable from the completion banner and from Results; it shows the drawn grades end to end, the one question, **Yes, they do**, **Open a student**, and **Skip** with its cost sentence in the same view. |
| TC-UI-49 | The at-risk student reads "68–74 (C–B) until 2 answers are checked"; the other reads its grade; the **Approve all grades** dialog is the delta's sentence with n and k = 1; the "Could move a grade" filter shows one student; the no-boundary twin reads its range in points (OQ-8). |
| TC-UI-50 | Every route showing a band or a total (Results, student page, whole-grade sample, Review, Past tests' run view) carries one footer line below the content with the test name, version label, profile and grader names from the context read. |
| TC-UI-51 | The Monitor reads "Marking · question Q1 line 2 of 4 · grader 1 of 3" and carries no per-student element (`data-student` absent). |
| TC-UI-52 | Parked shows the crop image ("The mark as scanned") before the note field for S9-004, and no image element for S9-006. |
| TC-UI-53 | Beside Question 1, part 1's "(chosen automatically)", **Change** offers the two choices with their sentences; choosing the other and approving records `teacher` for C_Q1_aspect1 and `default` for C_Q2 (package read). With seven defaulted lines, six are asked and the seventh is listed. |

**Worlds.** ENG7 graded by the console's own start run (`tests/support/eng7_browser.py`), the
queue shaped by `console_r2_world.shape_queue` (TC-UI-46/47/50); the same world with its
`[grades]` table rewritten to A >= 80, B >= 70, C >= 60 and its stored `submission_grade`
rows re-minted for TC-UI-49's ranges; the PS9 sheets through the real intake for the crop
(TC-UI-52); an ENG7 draft (the shipped spec, C_Q3 declared `holistic`) and a seven-line
assembled draft for the scoring-model Change (TC-UI-53).

**Disclosed.**
- TC-UI-46's plan says "the four header sentences"; the design (FR-UI-47) and the screen
  state three sentences and five numbers. The test pins the design's three-sentence wording
  and every number; the plan's count is a miscount, reported in the PR.
- TC-UI-46's plan names **Apply to all 6**; ENG7 has four papers, so the group has four
  members. The test pins the screen's own `n` (4), the same departure TC-CONSOLE-117
  disclosed. The order arms compare `compareDocumentPosition` in both directions (the
  reverse must be false), so a band-first DOM flips them by construction; the end-to-end
  band-first mutation against a rebuilt bundle was not run here, and the reverse-direction
  assertion is the in-repo control.
- TC-UI-47's Review arm is scoped per item: FR-UI-47 puts groups above items, and the
  group's own level control carries the group's proposed level, not an individual answer's
  mark; the per-item feedback-before-band order is the invariant the case names. The group's
  own order (heading -> pattern -> papers -> levels -> actions) is TC-UI-46's arm.
- TC-UI-47's and TC-UI-50's route tables (`NARRATIVE_ROUTES`, `FOOTER_ROUTES`) are
  maintained in this file and mirror the SPA's routes; a new route showing a narrative/band
  or a band/total must be added there, where the case censuses it. The SPA's own route table
  is TypeScript (`ui/src/App.tsx`) and is not importable from Python.
- TC-UI-50's "Past tests' run view" is Results opened from Past tests; the ENG7 world holds
  one run, so the arm asserts the footer on that run's Results (the older-run distinction
  GradeFooter supports needs a second run and is not exercised here). The PastTests list
  itself shows no band and no total-per-answer.
- TC-UI-49's at-risk range uses the plan's A/B/C boundary table; the ENG7 fixture's own
  table is pass/not yet, so the spec is rewritten in the test. A second student carries a
  stored 82–84 span with `boundary_at_risk = 0`, so the boundary gate is exercised (it must
  read its grade, not a range). The no-boundary twin runs on the validity store, whose
  package declares no `[grades]`.

**Written ahead: no** (S24 #877, S25 #878 and S27 #876 merged).
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from tests.support import spa
from tests.support.console_r2_world import shape_queue
from tests.support.eng7_browser import VIEWPORT, assert_clean, eng7_browser

pytestmark = [pytest.mark.browser, pytest.mark.integration]

REPO = Path(__file__).resolve().parents[3]
ENG7_SPEC = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.package.toml"
SAMPLES = REPO / "docs" / "live-tests" / "sample-materials"
SAMPLE_SPEC = REPO / "docs" / "live-tests" / "config" / "ps9-forces-01.package.toml"
DOUBLED = "S9-004-doubled-mark-and-blank"
NO_NAME = "S9-006-no-name"

#: Every SPA route that shows both a narrative and a band (FR-UI-48). A new such route
#: belongs here; the case iterates this table so it is censused rather than remembered.
NARRATIVE_ROUTES: tuple[tuple[str, str], ...] = (
    ("/results/students/{submission}", "student"),
    ("/review", "review"),
    ("/results/whole-grade", "whole-grade"),
)

#: Every SPA route that shows a band or a total (FR-UI-51). A new such route belongs here;
#: the census iterates this table. The Past-tests run view is Results opened from `/past`,
#: checked separately below.
FOOTER_ROUTES: tuple[tuple[str, str], ...] = (
    # Re-anchored to the rebuilt Results (WP-18, #1074): the screen is the tabbed
    # `.results-tabs` now, not a `ul.result-list` of rows.
    ("/results", ".results-tabs"),
    ("/results/students/{submission}", "section.drilldown"),
    ("/results/whole-grade", "ul.whole-grade-list"),
    ("/review", "ul.review-items"),
)


# --- shared helpers ---------------------------------------------------------------------------


def _inside(box: dict | None) -> bool:
    return box is not None and box["x"] >= 0 and box["y"] >= 0 and \
        box["x"] + box["width"] <= 1280 and box["y"] + box["height"] <= 720


def _follows(first: Any, second: Any) -> bool:
    """Whether `first` precedes `second` in DOM order."""
    return bool(first.evaluate(
        "(a, b) => !!(a.compareDocumentPosition(b) & 4)", second.element_handle()))


def _fetch(url: str) -> tuple[int, bytes, str]:
    try:
        with urllib.request.urlopen(url) as answer:
            return answer.status, answer.read(), answer.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers.get("Content-Type", "")


def _fetch_json(url: str) -> tuple[int, Any]:
    status, body, _kind = _fetch(url)
    try:
        return status, json.loads(body)
    except ValueError:
        return status, body.decode("utf-8", errors="replace")


def _package_name(package_id: str | None) -> str:
    """`packageName` in the SPA (wizard/vocabulary.ts): the id, or "this test" for an
    anonymous `pkg-` id."""
    pid = (package_id or "").split("@")[0]
    return "this test" if pid == "" or pid.startswith("pkg-") else pid


def _footer_line(run: dict) -> str:
    """FR-UI-51's line, from the context read's provenance (the same words GradeFooter
    renders)."""
    provenance = run.get("provenance") or {}
    version = (f" version {provenance['version_label']}"
               if provenance.get("version_label") else "")
    return (f"Graded on your rubric: {_package_name(run.get('package_id'))}{version} · "
            f"every grade quotes the paper · settings {provenance['settings']} · "
            f"graders {provenance['graders']}")


def _context_run(world: Any) -> dict:
    status, context = world.served.get("/api/v1/context")
    assert status == 200, context
    (run,) = [entry for entry in context["runs"] if entry["run_id"] == world.run_id]
    return run


def _mint_grade(served: Any, submission_id: str, **fields: Any) -> None:
    """Mint a new current `submission_grade` revision carrying `fields` (the ledger is
    append-only: the old revision is superseded, never edited)."""
    (row,) = served.rows("SELECT * FROM submission_grade WHERE run_id = ? AND "
                         "submission_id = ? AND is_current = 1",
                         served.run_id, submission_id)
    served.execute("UPDATE submission_grade SET is_current = 0, superseded_at = ? WHERE "
                   "run_id = ? AND submission_id = ? AND revision = ?",
                   "2026-11-24T00:00:00+00:00", served.run_id, submission_id, row["revision"])
    row.update(revision=row["revision"] + 1, is_current=1, superseded_at=None, **fields)
    served.execute(f"INSERT INTO submission_grade ({', '.join(row)}) "
                   f"VALUES ({', '.join('?' for _ in row)})", *row.values())


def _abc_spec(tmp_path: Path, monkeypatch: Any) -> None:
    """Point the ENG7 world at a copy of the shipped spec whose boundary table is the plan's
    A >= 80, B >= 70, C >= 60 (TC-UI-49's seed)."""
    text = ENG7_SPEC.read_text(encoding="utf-8")
    old = '[grades]\n"fail" = 0.0\n"pass" = 6.0\n'
    assert old in text, "the ENG7 spec's boundary table moved; re-anchor the rewrite"
    path = tmp_path / "eng7-abc.package.toml"
    path.write_text(text.replace(old, "[grades]\nA = 80\nB = 70\nC = 60\n"), encoding="utf-8")
    import tests.support.eng7_sample as eng7_sample

    monkeypatch.setattr(eng7_sample, "ENG7_SPEC", path)


def _set_all_auto(world: Any, submissions: list[str]) -> None:
    for submission in submissions:
        world.served.execute("UPDATE criterion_score SET routing = 'auto' WHERE run_id = ? "
                             "AND submission_id = ?", world.run_id, submission)


def _narratives(page: Any) -> list[str]:
    return [text for text in page.locator(".narrative-text").all_inner_texts() if text.strip()]


def _assert_narratives_clean(page: Any) -> None:
    from aeh.synth import has_score_claim

    texts = _narratives(page)
    assert texts, "the route shows no narrative at all"
    for text in texts:
        assert not re.search(r"\d", text), f"a numeral in a narrative: {text!r}"
        assert not has_score_claim(text), f"a score claim in a narrative: {text!r}"


# --- TC-UI-46 ---------------------------------------------------------------------------------


def test_tc_ui_46_the_review_screen_is_s9(tmp_path, monkeypatch):
    """TC-UI-46: type 30 and Go, the header and first group inside 1280x720, the group above
    the items, the per-item order, the CT-UI-12 census and the one group action."""
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        shape_queue(world.served)
        status, queue = world.served.get("/api/v1/review-queue", run_id=world.run_id,
                                         budget_minutes=30)
        assert status == 200, queue
        (group,) = [entry for entry in queue["entries"] if entry["kind"] == "group"]
        items = [entry for entry in queue["entries"] if entry["kind"] == "item"]
        assert group["size"] == 4 and len(group["sample"]) == 3, "fixture: the group's shape"
        assert items, "fixture: no single items"

        world.open(page, "/review")
        budget = page.locator("form.review-budget input[name='budget-minutes']")
        budget.wait_for()
        assert budget.get_attribute("type") == "text"
        budget.fill("30")
        page.locator("form.review-budget button[type='submit']", has_text="Go").click()
        page.wait_for_function(
            "() => performance.getEntriesByType('resource').some("
            "(e) => e.name.includes('/api/v1/review-queue') && e.name.includes('budget_minutes=30'))")
        header = page.locator(".review-header")
        header.wait_for()

        # The header's sentences with the service's own numbers (FR-UI-47).
        reserved = queue["reserved_for_blind_minutes"]
        shown = queue["shown_total"]
        expected_header = (
            f"{reserved} of those 30 minutes are reserved for the blind sample and spent "
            f"there. These are the {shown} highest-value answers of "
            f"{queue['flagged_total']} flagged, in the other {max(0, 30 - reserved)}. The "
            f"remaining {queue['residual_provisional']} stay provisional and in your queue.")
        assert header.inner_text() == expected_header, header.inner_text()
        for number in (reserved, shown, queue["flagged_total"],
                       queue["residual_provisional"]):
            assert str(number) in header.inner_text()

        # The header and the first group sit inside 1280x720 together (NFR-UI-06).
        assert _inside(header.bounding_box()), header.bounding_box()
        first_group = page.locator(".review-group").first
        assert _inside(first_group.bounding_box()), first_group.bounding_box()

        # Groups above items; the group's own order and words.
        first_item = page.locator(".review-item").first
        assert _follows(first_group, first_item)
        assert not _follows(first_item, first_group)
        group_order = (".review-item-head", ".review-pattern", ".review-sample",
                       ".review-levels", ".review-actions")
        for before, after in zip(group_order, group_order[1:]):
            assert _follows(first_group.locator(before), first_group.locator(after)), (
                f"the group's {before} does not precede {after}")
            assert not _follows(first_group.locator(after), first_group.locator(before)), (
                f"the order arm is vacuous for {before} -> {after}")
        line = (f" · line {group['criterion_label']}"
                if group["criterion_label"] and
                group["criterion_label"] != group["question_label"] else "")
        assert first_group.locator(".review-item-head").inner_text() == (
            f"{group['size']} students · {group['question_label']}{line} — all show the same "
            "pattern")
        assert first_group.locator(".review-pattern").inner_text() == group["pattern"]

        # Three papers side by side.
        papers = first_group.locator(".review-paper")
        assert papers.count() == 3, papers.count()
        boxes = [papers.nth(index).bounding_box() for index in range(3)]
        assert all(box is not None for box in boxes)
        assert max(box["y"] for box in boxes) - min(box["y"] for box in boxes) <= 2, boxes
        assert boxes[0]["x"] < boxes[1]["x"] < boxes[2]["x"], boxes

        # The group's level choices: the package's levels, the current one marked.
        group_radios = first_group.locator("input[type=radio]")
        assert [radio.get_attribute("value") for radio in group_radios.all()] == \
            group["levels"]
        assert first_group.locator(
            f"input[type=radio][value='{group['proposed_band']}']").is_checked()
        apply = first_group.get_by_role(
            "button", name=re.compile(rf"^Apply to all {group['size']}$"))
        assert apply.count() == 1
        one_by_one = first_group.get_by_role("button", name="Review one by one")
        assert one_by_one.count() == 1
        one_by_one.click()
        members = first_group.locator(".review-members a")
        assert members.count() == group["size"], members.count()
        assert all("#/results/students/" in (link.get_attribute("href") or "")
                   for link in members.all())

        # Each item, in DOM order: feedback, quotes, levels, the actions, why flagged.
        order = (".review-feedback", ".evidence", ".review-levels", ".review-actions",
                 ".review-why")
        assert page.locator(".review-item").count() == len(items)
        assert all(item["panel"] for item in items), "fixture: an item carries no panel"
        for index, item in enumerate(items):
            card = page.locator(".review-item").nth(index)
            assert card.locator(".review-feedback").count() == 1
            assert card.locator(".evidence").count() == 1
            for before, after in zip(order, order[1:]):
                assert _follows(card.locator(before), card.locator(after)), (
                    f"item {index}: {before} does not precede {after}")
                assert not _follows(card.locator(after), card.locator(before)), (
                    f"item {index}: the order arm is vacuous for {before} -> {after}")
            assert _follows(card.locator("h2"), card.locator(".review-feedback"))
            assert not _follows(card.locator(".review-feedback"), card.locator("h2"))
            assert card.locator(".evidence h4").inner_text() == "What the paper shows"
            levels = card.locator("input[type=radio]")
            assert [radio.get_attribute("value") for radio in levels.all()] == item["levels"]
            assert card.locator(
                f"input[type=radio][value='{item['proposed_band']}']").is_checked()
            # The panel's choices sit beside the level each grader chose (FR-UI-47).
            for radio in levels.all():
                level = radio.get_attribute("value")
                graders = [choice["grader"] for choice in item["panel"]
                           if choice["band"] == level]
                label = card.locator(
                    f"label.review-level:has(input[value='{level}'])")
                assert label.count() == 1, (index, level)
                mark = label.locator(".review-panel")
                if graders:
                    assert mark.inner_text() == f" — chosen by {', '.join(graders)}", (
                        index, level, mark.inner_text())
                else:
                    assert mark.count() == 0, (index, level, mark.inner_text())
            why = item["why_flagged"]
            assert card.locator(".review-why").inner_text() == (
                "Flagged because: " + (", ".join(why) if why else
                                       "the system could not settle it on its own"))

        # CT-UI-12's census: no numeric input, every band inside a control.
        assert page.locator("input[type=number]").count() == 0
        assert page.locator("[inputmode='numeric']").count() == 0
        assert page.locator("[data-band-control]").count() > 0
        assert page.locator(".band-value").count() > 0
        outside = page.locator(".band-value").evaluate_all(
            "els => els.filter(e => !e.closest('[data-band-control]')).length")
        assert outside == 0, f"{outside} band value(s) outside a control"

        # No blind seat, no blind item; the sample is a link to its own screen.
        assert page.locator("[data-component='blind-seat']").count() == 0
        assert "blind" not in page.locator(".review-items").inner_text().lower()
        assert "blind" not in page.locator(".review-groups").inner_text().lower()
        assert page.locator("a[href='#/review/blind']").count() == 1

        # One group action: one post, one label per member.
        apply.click()
        page.wait_for_function(
            "() => performance.getEntriesByType('resource').some("
            "(e) => e.name.includes('/api/v1/actions/review-group-action'))")
        page.wait_for_timeout(300)
        posted = [url for url in log.requests
                  if re.search(r"/api/v1/actions/review-group-action\b", url)]
        assert len(posted) == 1, f"{len(posted)} group posts: {log.api_requests()}"
        labels = world.served.rows("SELECT * FROM label WHERE run_id = ?", world.run_id,
                                   tier="durable")
        assert len(labels) == group["size"], (
            f"the post wrote {len(labels)} labels, not one per member ({group['size']})")
        assert_clean(page, log)


# --- TC-UI-47 ---------------------------------------------------------------------------------


def test_tc_ui_47_feedback_before_the_mark_everywhere(tmp_path, monkeypatch):
    """TC-UI-47: on the student page, Review and the whole-grade sample, the first narrative
    precedes the first band; the whole-paper (L2) narrative precedes the per-line cards; the
    narratives carry no numeral and no score claim."""
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        shape_queue(world.served)
        submissions = sorted(world.names())
        _set_all_auto(world, submissions[:2])

        # The route table: every route showing a narrative and a band is censused.
        submission = submissions[0]
        for template, kind in NARRATIVE_ROUTES:
            world.open(page, template.format(submission=submission))
            page.locator(".narrative-text").first.wait_for()
            if kind == "student":
                # The whole-paper (L2) narrative section above the per-line cards.
                assert _follows(page.locator("section.narrative").first,
                                page.locator("li.criterion-card").first), (
                    "the whole-paper narrative does not precede the per-line cards")
                assert not _follows(page.locator("li.criterion-card").first,
                                    page.locator("section.narrative").first)
                assert _follows(page.locator(".narrative-text").first,
                                page.locator(".band-value").first), (
                    "the student page shows a band before the feedback")
                assert not _follows(page.locator(".band-value").first,
                                    page.locator(".narrative-text").first)
            elif kind == "review":
                # Every item's feedback precedes its own level control.
                cards = page.locator(".review-item")
                assert cards.count() > 0
                for index in range(cards.count()):
                    card = cards.nth(index)
                    assert _follows(card.locator(".review-feedback"),
                                    card.locator(".band-value").first), (
                        f"review item {index} shows its level before its feedback")
                    assert not _follows(card.locator(".band-value").first,
                                        card.locator(".review-feedback"))
            elif kind == "whole-grade":
                # Each student's narrative before its levels.
                students = page.locator(".whole-grade-student")
                assert students.count() == 2, students.count()
                for index in range(students.count()):
                    card = students.nth(index)
                    assert _follows(card.locator(".narrative-text").first,
                                    card.locator(".band-value").first), (
                        f"whole-grade student {index} shows a band before the feedback")
                    assert not _follows(card.locator(".band-value").first,
                                        card.locator(".narrative-text").first)
            else:
                raise AssertionError(f"uncensused narrative route: {template}")
            _assert_narratives_clean(page)
        assert_clean(page, log)


# --- TC-UI-48 ---------------------------------------------------------------------------------


def test_tc_ui_48_the_whole_grade_screen(tmp_path, monkeypatch):
    """TC-UI-48: reachable from the completion banner and from Results; the drawn grades end
    to end, the one question, the three answers and Skip's cost in the same view."""
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        submissions = sorted(world.names())
        _set_all_auto(world, submissions[:2])
        world.served.open_draw()
        world.served.dispatched("blind-sample skip", run_id=world.run_id)
        status, sample = world.served.get("/api/v1/results/whole-grade-sample",
                                          run_id=world.run_id)
        assert status == 200, sample
        assert sample["drawn_count"] == 2, sample

        # From the completion banner.
        world.open(page, "/monitor")
        banner = page.get_by_role("region", name="Marking finished")
        banner.wait_for()
        assert banner.get_by_role("button").all_inner_texts()[:2] == [
            "Check a few whole grades", "See the results"]
        banner.get_by_role("button", name="Check a few whole grades").click()
        assert spa.wait_for_screen(page) == "Whole-grade sample"
        assert spa.screen_route(page.url) == "/results/whole-grade"

        ask = page.locator(".whole-grade-ask")
        ask.wait_for()
        assert "Do these look like grades you would have given?" in ask.inner_text()
        for button in ("Yes, they do", "Open a student", "Skip"):
            assert ask.get_by_role("button", name=button).count() == 1, button
        assert page.locator(".whole-grade-skip-cost").inner_text() == (
            "Skipping means nobody has read a whole paper's result end to end; the grades "
            "are delivered either way.")

        # The drawn grades end to end.
        cards = page.locator(".whole-grade-student")
        assert cards.count() == sample["drawn_count"]
        for index, student in enumerate(sample["students"]):
            card = cards.nth(index)
            assert card.get_by_role("heading", level=2).inner_text() == student["full_name"]
            if student["total_points"] is not None:
                expected_total = (
                    f"Total grade: {student['total_points']:g} / {student['total_max']:g}"
                    + (f" — {student['grade']}" if student.get("grade") else ""))
                assert card.locator(".total-grade").inner_text() == expected_total, (
                    student["submission_id"], card.locator(".total-grade").inner_text())
            cells = card.locator("li.question-cell")
            assert cells.count() == len(student["questions"])
            levels: list[str] = []
            for cell_index, question in enumerate(student["questions"]):
                awarded = ("—" if question["points_awarded"] is None
                           else f"{question['points_awarded']:g}")
                cell = cells.nth(cell_index)
                assert cell.locator(":scope > span").first.inner_text() == (
                    f"{question['label']} · {awarded} / {question['points_max']:g}")
                levels.extend(line["level"] for line in question["lines"])
            assert card.locator(".band-value").all_inner_texts() == levels

        # From Results.
        world.open(page, "/results")
        page.get_by_role("button", name="Whole-grade sample").click()
        assert spa.wait_for_screen(page) == "Whole-grade sample"
        assert spa.screen_route(page.url) == "/results/whole-grade"
        assert_clean(page, log)


# --- TC-UI-49 ---------------------------------------------------------------------------------


def test_tc_ui_49_ranges_and_the_finalize_sentence(tmp_path, monkeypatch):
    """TC-UI-49: the at-risk range and the grade, the finalize dialog's n and k = 1, and the
    "Could move a grade" filter."""
    _abc_spec(tmp_path, monkeypatch)
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        submissions = sorted(world.names())
        at_risk = submissions[1]
        # The plan's not-at-risk twin: a stored span (82–84) that the boundary gate says
        # cannot move the grade, so it must read its grade and not a range.
        not_at_risk = submissions[0]
        # Two lines settled, two waiting: the range says "until 2 answers are checked".
        for criterion in ("C_Q1_aspect1", "C_Q1_aspect2"):
            world.served.execute("UPDATE criterion_score SET state = 'final' WHERE run_id = ? "
                                 "AND submission_id = ? AND criterion_id = ?",
                                 world.run_id, at_risk, criterion)
        for submission in submissions:
            if submission == at_risk:
                _mint_grade(world.served, submission, boundary_at_risk=1, score_low=68.0,
                            score_high=74.0, state="provisional")
            elif submission == not_at_risk:
                _mint_grade(world.served, submission, boundary_at_risk=0, score_low=82.0,
                            score_high=84.0)
            else:
                _mint_grade(world.served, submission, boundary_at_risk=0, score_low=None,
                            score_high=None)
        status, screen = world.served.get("/api/v1/results/screen", run_id=world.run_id)
        assert status == 200, screen
        assert screen["boundary_risk_count"] == 1, screen["boundary_risk_count"]
        assert screen["not_final_questions"] == 2, screen["not_final_questions"]
        names = world.names()
        other = next(s for s in screen["students"]
                     if s["submission_id"] == not_at_risk)

        world.open(page, "/results")
        page.get_by_role("tab", name="Students").click()
        page.locator("tr.result-student").first.wait_for()
        rows = {row.locator(".student-cell a").inner_text(): row
                for row in page.locator("tr.result-student").all()}
        assert rows[names[at_risk]].locator(".grade-range").inner_text() == (
            "Provisional (range 68–74)")
        # The not-at-risk twin has a stored span but the gate keeps it a grade, not a range.
        assert rows[names[not_at_risk]].locator(".grade-range").count() == 0, (
            "a student whose grade cannot move shows a range")
        assert rows[names[not_at_risk]].locator(".total-grade").inner_text() == (
            f"{other['total_points']:g} / {other['total_max']:g}")

        # The filter shows the one student whose grade could move.
        page.locator("select[name='flag-filter']").select_option("could_move_grade")
        page.wait_for_function(
            "() => document.querySelectorAll('tr.result-student').length === 1")
        (only,) = page.locator("tr.result-student").all()
        assert only.locator(".student-cell a").inner_text() == names[at_risk]
        # The student's own page says what the range waits for, with the letters at its ends.
        only.locator(".student-cell a").click()
        page.locator(".student-header").wait_for()
        sentence = page.locator("p.grade-range").inner_text()
        assert "68–74 of " in sentence and "(C–B) until 2 answers are checked" in sentence, sentence
        world.open(page, "/results")

        # The finalize dialog's sentence with n and k = 1.
        page.get_by_role("button", name="Approve all grades").click()
        dialog = page.get_by_role("dialog")
        dialog.wait_for()
        expected = (
            f"Approve all grades for {screen['cohort_id']} — "
            f"{screen['package_version_id'].split('@')[0]}? {screen['not_final_questions']} "
            "answers you have not checked will be accepted as the AI graded them; 1 of them "
            "could move a student's grade. You can still change a grade afterward; the change "
            "is recorded.")
        assert dialog.locator("p").first.inner_text() == expected, (
            dialog.locator("p").first.inner_text())
        dialog.get_by_role("button", name="Cancel").click()

        # The student page reads the same range.
        world.open(page, f"/results/students/{at_risk}")
        range_text = page.locator(".grade-range")
        range_text.wait_for()
        assert range_text.inner_text() == sentence
        assert_clean(page, log)


def test_tc_ui_49_b_the_no_boundary_twin_reads_in_points(tmp_path, monkeypatch):
    """TC-UI-49's no-boundary twin: without a `[grades]` table the at-risk range reads in
    points (OQ-8's wording), never letters."""
    from tests.support.console_r2_world import served_validity
    from tests.support import validity_seed as vs
    from tests.support.validity_browser import open_screen

    world = vs.ValidityStore(tmp_path / "v")
    try:
        administration = world.administer("c-twin", {vs.ATOMIC: ("pass",) * 2,
                                                     vs.HOLISTIC: ("B2",) * 2})
        at_risk = administration.submission(0)
        cohort = world.store.cohort(administration.cohort_id)
        with cohort.transaction() as tx:
            # Exactly two lines wait for the teacher: every other line is settled first.
            tx.execute("UPDATE criterion_score SET state = 'final' WHERE run_id = :run "
                       "AND submission_id = :s", run=administration.run_id, s=at_risk)
            for criterion in (vs.ATOMIC, vs.HOLISTIC):
                tx.execute("UPDATE criterion_score SET state = 'provisional_unreviewed' "
                           "WHERE run_id = :run AND submission_id = :s AND "
                           "criterion_id = :c", run=administration.run_id, s=at_risk,
                           c=criterion)
        (stored,) = cohort.query(
            "SELECT * FROM submission_grade WHERE run_id = :run AND "
            "submission_id = :s AND is_current = 1",
            run=administration.run_id, s=at_risk)
        row = dict(stored)
        with cohort.transaction() as tx:
            tx.execute("UPDATE submission_grade SET is_current = 0, superseded_at = :at "
                       "WHERE run_id = :run AND submission_id = :s AND revision = :rev",
                       at="2026-11-24T00:00:00+00:00", run=administration.run_id,
                       s=at_risk, rev=row["revision"])
            row.update(revision=row["revision"] + 1, is_current=1, superseded_at=None,
                       boundary_at_risk=1, score_low=68.0, score_high=74.0,
                       # Every line has a mark: a paper missing one shows no total, so no range.
                       criteria_missing=0, total=71.0, state="provisional")
            columns = ", ".join(row)
            values = ", ".join(f":{column}" for column in row)
            tx.execute(f"INSERT INTO submission_grade ({columns}) VALUES ({values})", **row)

        with served_validity(world, administration, monkeypatch, None) as _served:
            origin = f"http://127.0.0.1:{_served.port}"
            with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
                open_screen(page, origin, "/results", administration)
                page.get_by_role("tab", name="Students").click()
                row = page.locator("tr.result-student").filter(has=page.locator(".grade-range"))
                row.wait_for()
                assert row.locator(".grade-range").inner_text() == "Provisional (range 68–74)"
                row.locator(".student-cell a").click()
                page.locator(".student-header").wait_for()
                sentence = page.locator("p.grade-range").inner_text()
                assert "68–74" in sentence and (
                    "points until 2 answers are checked" in sentence), sentence
                assert_clean(page, log)
    finally:
        world.close()


# --- TC-UI-50 ---------------------------------------------------------------------------------


def _assert_footer(page: Any, run: dict, content: str) -> None:
    footer = page.locator(".grade-footer")
    assert footer.count() == 1, f"no single footer on the route (content {content})"
    text = footer.inner_text()
    assert text == _footer_line(run), f"{text!r}\n!= {_footer_line(run)!r}"
    assert "\n" not in text, f"the footer is not one line: {text!r}"
    assert footer.evaluate("(el) => el === el.parentElement.lastElementChild"), (
        "the footer is not below the content")
    box = footer.bounding_box()
    assert box is not None and box["height"] < 40, box
    node = page.locator(content).first
    assert node.count() == 1, f"the route has no {content}"
    assert _follows(node, footer), f"the footer does not follow {content}"
    assert node.bounding_box()["y"] < box["y"], (content, node.bounding_box(), box)


def test_tc_ui_50_the_footer_census(tmp_path, monkeypatch):
    """TC-UI-50: one footer line below the content on every route that shows a band or a
    total, from the context read's own run."""
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        shape_queue(world.served)
        submissions = sorted(world.names())
        _set_all_auto(world, submissions[:2])
        run = _context_run(world)
        assert run.get("provenance"), "fixture: the context read carries no provenance"

        for template, content in FOOTER_ROUTES:
            world.open(page, template.format(submission=submissions[0]))
            page.locator(content).first.wait_for()
            _assert_footer(page, run, content)

        # Past tests' run view: the link opens that run's Results, and the footer names it.
        # (The ENG7 world holds one run, so this asserts the footer on the run Past tests
        # opens; the older-run distinction needs a second run and is not exercised here.)
        world.open(page, "/past")
        # The rebuilt Past tests is a DataTable inside the labelled region (WP-19).
        page.get_by_role("region", name="Every grading run, newest first").get_by_role(
            "link", name="Open").first.click()
        assert spa.wait_for_screen(page) == "Results"
        page.locator(".results-tabs").first.wait_for()
        _assert_footer(page, run, ".results-tabs")
        assert_clean(page, log)


# --- TC-UI-51 ---------------------------------------------------------------------------------


def test_tc_ui_51_the_monitor_position_and_no_per_student_element(tmp_path, monkeypatch):
    """TC-UI-51: "Marking · question Q1 line 2 of 4 · grader 1 of 3" while scoring, and no
    `data-student` element."""
    with eng7_browser(tmp_path, monkeypatch) as world, \
            spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
        world.served.execute("UPDATE run SET status = 'running' WHERE run_id = ?",
                             world.run_id)
        world.served.execute(
            "UPDATE run_lifecycle SET state = 'running', phase = 'scoring', ended_at = NULL, "
            "lease_expires_at = '2099-01-01T00:00:00+00:00' WHERE run_id = ?", world.run_id)
        world.served.execute("UPDATE work_unit SET status = 'done' WHERE run_id = ? AND "
                             "criterion_id = 'C_Q1_aspect1' AND stage = 'score'", world.run_id)
        world.served.execute("UPDATE work_unit SET status = 'pending' WHERE run_id = ? AND "
                             "criterion_id IN ('C_Q1_aspect2', 'C_Q2', 'C_Q3') AND stage = 'score'",
                             world.run_id)
        (run,) = world.served.rows("SELECT panel_config FROM run WHERE run_id = ?",
                                   world.run_id)
        arms = json.loads(run["panel_config"])["arms"]
        world.served.execute("UPDATE run SET panel_config = ? WHERE run_id = ?",
                             json.dumps({"arms": [*arms, "second-grader", "third-grader"]}),
                             world.run_id)
        status, monitor = world.served.get("/api/v1/monitor", run_id=world.run_id)
        assert status == 200, monitor
        assert monitor["criterion_position"] == {"index": 2, "total": 4, "label": "Q1"}, (
            monitor["criterion_position"])
        assert monitor["judge_position"] == {"index": 1, "total": 3}, monitor

        world.open(page, "/monitor")
        position = page.locator(".monitor-position")
        position.wait_for()
        assert position.inner_text() == (
            "Marking · question Q1 line 2 of 4 · grader 1 of 3"), position.inner_text()
        assert page.locator("[data-student]").count() == 0, (
            "the monitor carries a per-student element")
        text = spa.main_text(page)
        for name in world.names().values():
            assert name not in text, f"the monitor names a student: {name}"
        assert_clean(page, log)


# --- TC-UI-52 ---------------------------------------------------------------------------------


def _ingest_ps9(store: Any, monkeypatch: Any) -> dict[str, str]:
    """The six PS9 sheets through the real intake; {stem: submission_id}."""
    monkeypatch.syspath_prepend(str(SAMPLES))
    import build_sample_materials as sm
    import verify_sample_materials as v

    from aeh.ingest import Ingestor, PdfiumRasterizer, PypdfSanitizer, ResidencySlot
    from aeh.orch.cohorts import RosterEntry, create_cohort
    from aeh.pipeline.packages import build_package, read_package_spec
    from aeh.pkg import PackageCatalog
    from aeh.prov import SamplingParams

    built = build_package(store, read_package_spec(SAMPLE_SPEC))
    catalog = PackageCatalog(store.package(built.package_id), package_id=built.package_id,
                             blobs=store.blobs())
    create_cohort(store, "class-ps9", "synthetic",
                  [RosterEntry(full_name=sheet["name"], student_ref=sheet["student"])
                   for sheet in sm.PHYSICS_SHEETS])
    files, reader, blobs = sm.build_all(), v.ScriptedReader(), store.blobs()
    ingestor = Ingestor(store.cohort("class-ps9"), blobs, reader, v.TRANSCRIBER,
                        SamplingParams(temperature=0.0), PdfiumRasterizer(),
                        residency=ResidencySlot.for_policy(("transcriber",)),
                        sanitizer=PypdfSanitizer())
    paper = blobs.put(files[f"{sm.PHYSICS_ID}/01-test-paper.pdf"])
    reader.stage(paper, [v.assessment_transcript(sm.PHYSICS_ID)])
    ingestor.ingest_document([paper], kind="assessment", order_hint=[paper])
    ids = {}
    for sheet in sm.PHYSICS_SHEETS:
        blob = blobs.put(files[f"{sm.PHYSICS_ID}/answer-sheets/{sheet['stem']}.pdf"])
        reader.stage(blob, [v.sheet_transcript(sheet)])
        ids[sheet["stem"]] = ingestor.ingest_submission(
            [blob], "class-ps9", built.package_version, order_hint=[blob],
            filenames={blob: sheet["stem"] + ".pdf"}, package_catalog=catalog).submission_id
    return ids


def test_tc_ui_52_parked_shows_the_crop_before_the_note(tmp_path, monkeypatch):
    """TC-UI-52: S9-004's crop image ("The mark as scanned") before the note field; S9-006
    has no image element."""
    pytest.importorskip("pypdfium2")
    from aeh.console import serve_console
    from aeh.store import open_store

    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    store = open_store(tmp_path / "data")
    server = None
    try:
        ids = _ingest_ps9(store, monkeypatch)
        server = serve_console(store=store)
        origin = f"http://127.0.0.1:{server.socket.getsockname()[1]}"
        status, document = _fetch_json(origin + "/api/v1/parked")
        assert status == 200, document
        parked = document["parked"]
        doubled_index = next(index for index, entry in enumerate(parked)
                             if entry["submission_id"] == ids[DOUBLED])
        nameless_index = next(index for index, entry in enumerate(parked)
                              if entry["submission_id"] == ids[NO_NAME])
        assert parked[doubled_index]["crop"], "fixture: S9-004 has no crop"
        assert parked[nameless_index]["crop"] is None, "fixture: S9-006 has a crop"

        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            page.goto(f"{origin}/#/parked")
            assert spa.wait_for_screen(page) == "Parked"
            cards = page.locator("li.parked-card")
            cards.first.wait_for()
            assert cards.count() == len(parked)

            doubled = cards.nth(doubled_index)
            figure = doubled.locator("figure.parked-crop")
            assert figure.count() == 1, "S9-004 shows no crop figure"
            assert figure.locator("figcaption").inner_text() == "The mark as scanned"
            image = figure.locator("img")
            assert image.count() == 1, "S9-004 shows no crop image"
            src = image.get_attribute("src") or ""
            assert src.startswith("/blobs/"), f"not a same-origin crop: {src}"
            status, body, kind = _fetch(origin + src)
            assert status == 200 and kind.startswith("image/") and len(body) > 1000, (
                status, kind, len(body))
            note = doubled.get_by_label("Your note (optional)")
            assert note.count() == 1
            assert _follows(figure, note), "the crop does not precede the note field"

            nameless = cards.nth(nameless_index)
            assert nameless.locator("img").count() == 0, "S9-006 shows an image"
            assert nameless.locator("figure.parked-crop").count() == 0
            assert_clean(page, log)
    finally:
        if server is not None:
            server.terminate()
        store.close()
        import sys

        for name in ("build_sample_materials", "verify_sample_materials"):
            sys.modules.pop(name, None)


# --- TC-UI-53 ---------------------------------------------------------------------------------


def _serve_draft(tmp_path: Path, monkeypatch: Any, package_id: str, text: str):
    """A console over a store whose authoring folder holds `package_id`'s draft."""
    from aeh.console import serve_console
    from aeh.store import open_store

    data = tmp_path / "data"
    store = open_store(data)
    folder = data / "authoring"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{package_id}.package.draft.toml").write_text(text, encoding="utf-8")
    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    server = serve_console(store=store)
    return store, server


def _eng7_draft_text(package_id: str) -> str:
    """The shipped ENG7 spec as a draft, C_Q3 declaring `holistic` so only C_Q1_aspect1/C_Q1_aspect2/C_Q2 are
    chosen automatically."""
    text = ENG7_SPEC.read_text(encoding="utf-8")
    assert 'package = "ENG7-READ-01"' in text
    text = text.replace('package = "ENG7-READ-01"', f'package = "{package_id}"')
    text = text.replace('score_method = "general"\n',
                        'score_method = "general"\nscoring = "holistic"\n')
    return text


def _entry(page: Any, heading: str) -> Any:
    # A criterion entry, not the question group that contains it: both carry
    # `.outline-entry`, so a position name ("Question 1, part 1") would match the
    # group as well.
    return page.locator(".review-point").filter(
        has=page.get_by_role("heading", level=3, name=heading, exact=True))


def test_tc_ui_53_a_the_scoring_model_change_is_recorded(tmp_path, monkeypatch):
    """TC-UI-53 (a): beside Question 1, part 1's "(chosen automatically)" Change offers the two
    choices with their sentences; choosing the other and approving records `teacher` for the line
    and `default` for Question 2."""
    from tests.support import rubric_methods as rm

    package = "eng7-draft"
    store, server = _serve_draft(tmp_path, monkeypatch, package, _eng7_draft_text(package))
    port = server.socket.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    try:
        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            page.goto(f"{origin}/#/package/review?package={package}")
            assert spa.wait_for_screen(page) == "Review the draft"
            page.locator(".scoring-model").first.wait_for()
            entry = _entry(page, "Question 1, part 1")
            assert entry.count() == 1, "no single outline entry headed Question 1, part 1"
            assert entry.locator(".scoring-model").inner_text() == (
                "Marked as a simple check (chosen automatically)")
            change = entry.locator(".scoring-change").get_by_role("button", name="Change")
            assert change.count() == 1, "no Change control beside Question 1, part 1"
            change.click()
            choices = entry.locator(".scoring-change label").all_inner_texts()
            assert choices == [
                "A simple check: present or not; one grader decides unless graders disagree.",
                "An overall judgement: three graders from the start; harder to accept "
                "without you.",
            ], choices
            entry.get_by_role("radio", name=re.compile("An overall judgement")).check()

            page.get_by_role("button", name="Approve the package").click()
            dialog = page.get_by_role("dialog")
            dialog.wait_for()
            assert dialog.get_by_role("heading", level=2).inner_text() == (
                "Approve and build the package")
            dialog.get_by_role("button", name="Approve the package").click()
            page.wait_for_function(
                "() => performance.getEntriesByType('resource').some("
                "(e) => e.name.includes('/api/v1/actions/approve-draft-package'))")
            page.wait_for_timeout(300)
            assert_clean(page, log)

        path = store.package_path(package)
        versions = rm.locked_versions(path)
        assert len(versions) == 1, versions
        sources = {criterion_id: row["scoring_model_source"]
                   for criterion_id, row in rm.criteria_rows(path, versions[0]).items()}
        assert sources["C_Q1_aspect1"] == "teacher", sources
        assert sources["C_Q2"] == "default", sources
        assert sources["C_Q1_aspect2"] == "default", sources
        assert sources["C_Q3"] == "declared", sources
    finally:
        server.terminate()
        store.close()


def test_tc_ui_53_b_the_seventh_defaulted_line_is_listed(tmp_path, monkeypatch):
    """TC-UI-53 (b): with seven defaulted lines, six are asked (Change controls) and the
    seventh is listed; approving the six records them `teacher` and leaves the seventh
    `default` (NFR-SETUP-01's cap)."""
    from aeh.author.report import draft_filename
    from aeh.author.spec import assemble, render_draft
    from tests.support.console_redesign_world import _action
    from tests.support import rubric_methods as rm

    package = "seven-line"
    questions = [{"id": f"Q{index}", "type": "open", "points": 3,
                  "text": f"Question {index}?", "model_answer": f"Answer {index}."}
                 for index in range(1, 8)]
    bands = [{"name": name, "points": points,
              "descriptor": f"Shows the {name} reasoning."}
             for name, points in (("none", 0), ("limited", 1), ("adequate", 2),
                                  ("full", 3))]
    rubric = {f"Q{index}": {"bands": [dict(band) for band in bands]}
              for index in range(1, 8)}
    assembly = assemble(package, questions, rubric, {}, {},
                        {"pass": 6, "not yet": 0})
    store, server = _serve_draft(tmp_path, monkeypatch, package, render_draft(assembly))
    port = server.socket.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    try:
        answered = _action(port, "answer authoring review", {
            "package_id": package,
            "answers": [{"item_id": "approved_by", "value": "Dana Teacher"}],
        })
        assert answered.get("refused") is not True, answered
        status, document = _fetch_json(
            origin + f"/api/v1/authoring/draft?package_id={package}")
        assert status == 200, document
        asked = [criterion["id"] for criterion in document["draft"]["criteria"]
                 if criterion.get("confirm") == "ask"]
        listed = [criterion["id"] for criterion in document["draft"]["criteria"]
                  if criterion.get("confirm") == "list"]
        assert asked == [f"C_Q{index}" for index in range(1, 7)], asked
        assert listed == ["C_Q7"], listed

        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            page.goto(f"{origin}/#/package/review?package={package}")
            assert spa.wait_for_screen(page) == "Review the draft"
            page.locator(".scoring-model").first.wait_for()
            assert page.locator(".scoring-change").count() == 6, (
                page.locator(".scoring-change").count())
            sentence = page.locator(".scoring-listed")
            assert sentence.count() == 1
            assert sentence.inner_text() == (
                "One more grading point's marking was chosen automatically and stays as "
                "shown: Question 7 (marked as an overall judgement)."), sentence.inner_text()
            assert_clean(page, log)

        approved = _action(port, "approve draft package", {
            "package_id": package,
            "scoring": {criterion_id: "atomic" for criterion_id in asked},
        })
        assert approved.get("refused") is False, approved
        path = store.package_path(package)
        versions = rm.locked_versions(path)
        assert len(versions) == 1, versions
        sources = {criterion_id: row["scoring_model_source"]
                   for criterion_id, row in rm.criteria_rows(path, versions[0]).items()}
        assert all(sources[criterion_id] == "teacher" for criterion_id in asked), sources
        assert sources["C_Q7"] == "default", sources
    finally:
        server.terminate()
        store.close()
