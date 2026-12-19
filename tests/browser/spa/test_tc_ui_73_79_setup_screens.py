"""TC-UI-73…79: the Daymark setup screens — class, package hub, marked examples,
Test & rubrics, author, review draft and the draft editor (`console_visual_test_plan.md`
§3.5, story T11 / #1090).

Each case reads the VIS world (`tests/support/visual_world.py`) through a real console on a
loopback socket and the committed bundle, and holds the screen to the oracle the plan names:

* **TC-UI-73** — the class master–detail, the students table with its per-row ⋯, the New
  class dialog's consent ChoiceCards, the class ⋯ menu's danger Delete, and the ≤ 1.2-screen
  budget with two classes.
* **TC-UI-74** — the hub: New test's three items, the published card's values against
  `/api/v1/packages/test` and `/api/v1/packages/record`, the import dialog's dropzone and
  kept names, and no "no draft" announcement.
* **TC-UI-75** — marked examples: the four-step stepper, Skip this step with the
  `vocabulary.ts` cost sentence in the step footer, and the same ChoiceCards DOM as Class.
* **TC-UI-76** — Test & rubrics: the subtitle, each criterion's matrix with levels in
  ascending point order and point chips, position names with no `C_Q` text, and the
  threshold bar's boundary at the package's pass total.
* **TC-UI-77** — author: two route cards, per-file summaries equal to the preview read,
  raw text in a closed Disclosure, Make the draft disabled with its reason while a file is
  reading and enabled once every file says Understood, the four drafting steps with elapsed
  time, no `authoring-<hash>`, and the ≤ 1.5-screen budget with three files.
* **TC-UI-78** — review the draft: the rail's open questions then Approved by then Passing
  score, Approve disabled until both gaps are answered through the real review action, a
  single-line `#answer-value` input, the whole package once, a sticky rail inside 1280×720,
  ≤ 2 screens, and no `. ;` in the summary (VI-082).
* **TC-UI-79** — the editor: selecting an item loads its pane, ≤ 8 visible buttons, ↑
  reorders `/api/v1/authoring/draft`, Remove in ⋯ opens a danger confirm, "Save change" and
  no "Stage", "Your changes (n)" increments, stored point values, ≤ 1.5 screens.

**Written ahead: no** (#1061–#1066 and #1080 merged). Every case is expected green; a red
one is a bug, never a reason to weaken the assertion. One red is a product defect, reported
rather than marked written ahead: TC-UI-78's ≤ 2-screen budget, explained below.

**Disclosed departures from the plan, and one product defect.**
- TC-UI-73's plan says "with 6 students"; the plan's own VIS world holds five (four papered
  plus one with no paper), so the row-actions census counts the world's five. The extra
  class the budget names is seeded by `serve_vis_world(extra_classes=…)`.
- TC-UI-76's plan says every matrix cell shows its descriptor. The shipped ENG7 package's
  `absent` levels carry an empty descriptor by design (a zero-point level has nothing to
  describe), so each cell is held to its *served* descriptor: the text where one exists,
  and no empty descriptor element where the package serves none.
- TC-UI-77's plan lists *questions found* among each file's summary values. The shipped
  `/api/v1/authoring/preview` serves and the screen renders pages, words and warnings; it
  detects no questions at preview time, so no such value is asserted. This is a plan gap,
  named here rather than papered over with a weaker check.
- TC-UI-77's reading state is made observable with a large text file uploaded first; the
  three files the summary and budget arms use are the walk's three PDFs. The budget is
  measured in NFR-UI-09's own state — the upload screen with the three files chosen —
  before the on-demand read-back is expanded.
- TC-UI-78's ≤ 2-screen budget is **red on the shipped bundle, a product defect**: with the
  ENG7 draft the screen is 3122 px at 1440×900 as it opens (2670 px after the gaps are
  answered; the budget is 1800), because `DraftOutline`'s `waiting` opens *every* group that
  asks a scoring confirmation, so three RubricMatrix groups stack open at once. The design's
  own review mockup (`docs/design/mockups/draft.png`) shows one group open; FR-UI-83 calls
  the questions an accordion and NFR-UI-09 caps the page at two screens. The case reports the
  figure rather than closing the groups itself to make it pass. No `writtenahead` marker: the
  implementation exists, so the marker would claim a red-by-design that this is not.
- TC-UI-78's approve-summary fold check is measured on first load (the disabled gate), the
  state the plan describes; the armed state's rail geometry is not asserted.

Markers: `browser` and `integration`. Isolation: the VIS world on a real store behind one
loopback console, zero egress. TC-UI-77 gets its own console (it runs a draft job).
"""

from __future__ import annotations

import re
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.support import console_redesign_world as crw
from tests.support import spa, visual_world as vw
from tests.support.console_redesign_world import _get_json, _post_json
from tests.support.validity_browser import assert_clean

pytestmark = [pytest.mark.browser, pytest.mark.integration]

REPO = Path(__file__).resolve().parents[3]
SAMPLES = REPO / "docs" / "live-tests" / "sample-materials" / "pdf" / "ENG7-READ-01"
THREE_PDFS = ("01-test-paper.pdf", "02-model-answer.pdf", "03-rubric.pdf")
#: The draft the review and editor cases address: a draft-only package, so the
#: editor shows no published-impact banner (TC-UI-12's arm) over its layout.
DRAFT_PACKAGE = "VIS-ENG7-DRAFT"
VIEWPORT = {"width": 1440, "height": 900}
FOLD_VIEWPORT = {"width": 1280, "height": 720}
SCREEN_HEIGHT = 900

#: `ui/src/wizard/vocabulary.ts`'s R62 sentence, verbatim (the Skip footer's cost).
SKIP_EXAMPLES_COST = (
    "Skipping costs a check: the AI graders mark with your rubric as written, without "
    "first checking that they read it the way you do."
)


@pytest.fixture(scope="module")
def vis(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    """One VIS world with a second class and the shipped ENG7 draft written in, for the
    cases that only read. TC-UI-79 mutates the draft last, in source order."""
    root = tmp_path_factory.mktemp("setup-screens")
    with vw.serve_vis_world(root, draft=True, draft_package=DRAFT_PACKAGE,
                            extra_classes=("vis-eng7-extra",)) as served:
        yield served


def _open(page: Any, origin: str, route: str, query: str = "") -> str:
    page.goto(f"{origin}/#{route}{('?' + query) if query else ''}",
              wait_until="networkidle")
    return spa.wait_for_screen(page)


def _scroll_height(page: Any) -> int:
    return int(page.evaluate("document.documentElement.scrollHeight"))


def _visible_buttons(page: Any, scope: str = "main") -> int:
    return page.locator(f"{scope} button:visible").count()


def _time(doc: str) -> str:
    return re.sub(r"\s+", " ", doc).strip()


# --- TC-UI-73 ----------------------------------------------------------------------------------


def test_tc_ui_73_the_class_master_detail_and_its_dialogs(vis):
    world, origin = vis["world"], vis["origin"]
    with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
        assert _open(page, origin, "/class") == "Set up a class"

        # The class list and the detail panel are side by side.
        listing = page.locator("nav.class-list")
        detail = page.locator("section.class-detail")
        assert listing.count() == 1 and detail.count() == 1
        box_list, box_detail = listing.bounding_box(), detail.bounding_box()
        assert box_list is not None and box_detail is not None
        assert box_list["x"] + box_list["width"] <= box_detail["x"] + 1, (
            f"the class list is not left of the detail: {box_list} / {box_detail}")
        assert abs(box_list["y"] - box_detail["y"]) < 40, (
            f"the class list and the detail are stacked: {box_list} / {box_detail}")
        assert listing.locator("li").count() == 2, (
            "the seeded world has two classes")

        # The detail is a table: Student, Paper, Lowest confidence and the ⋯ column.
        headers = detail.locator("thead th")
        assert [_time(text) for text in headers.all_inner_texts()] == [
            "Student", "Paper", "Lowest confidence", "Actions"], headers.all_inner_texts()

        # With the world's students there is no per-row button other than the ⋯ menu.
        rows = detail.locator("tbody tr")
        assert rows.count() == len(vw.ROSTER)
        for index in range(rows.count()):
            row = rows.nth(index)
            buttons = row.locator("button:visible")
            assert buttons.count() == 1, (
                f"row {index} holds {buttons.count()} visible buttons, not only its ⋯")
            assert buttons.first.get_attribute("aria-haspopup") == "menu"
        luis = rows.filter(has_text=vw.LUIS)
        assert luis.count() == 1
        luis.get_by_role("button", name=f"More actions for {vw.LUIS}").click()
        menu = page.get_by_role("menu")
        menu.wait_for()
        assert menu.get_by_role("menuitem").all_inner_texts() == [
            "Correct name", "Take off list"], menu.get_by_role("menuitem").all_inner_texts()
        page.keyboard.press("Escape")

        # The budget: with two classes — and the populated class in detail — the page is
        # at most 1.2 screens tall. Measured here, before the smaller second class is
        # chosen, so a too-tall populated table cannot pass on a one-student class.
        assert _scroll_height(page) <= 1.2 * SCREEN_HEIGHT, (
            f"the class screen is {_scroll_height(page)} px, over 1.2 screens")

        # New class opens a dialog[open] with the name, the paste field and the consent
        # ChoiceCards; synthetic is the locked "made-up practice work" card.
        page.get_by_role("button", name="New class").click()
        dialog = page.get_by_role("dialog")
        dialog.wait_for()
        assert dialog.get_attribute("open") is not None, "the New class dialog is not open"
        assert dialog.get_by_label("Class name").count() == 1
        assert dialog.get_by_label("One student per line").count() == 1
        cards = dialog.locator('div.choice-cards[role="radiogroup"]')
        assert cards.count() == 1, "the consent ChoiceCards are missing"
        synthetic = cards.locator('input[name="consent"][value="synthetic"]')
        assert synthetic.count() == 1
        card = synthetic.locator("xpath=ancestor::label")
        assert _time(card.locator(".choice-title").inner_text()) == "made-up practice work"
        assert card.locator("svg").count() >= 1, "the consent card shows no lock"
        assert "Can't be changed later" in _time(cards.inner_text())
        assert cards.locator(".choice-locked svg").count() == 1, (
            "the locked consent group shows no lock")
        dialog.get_by_role("button", name="Cancel").click()
        dialog.wait_for(state="hidden")

        # Delete class is the last item of the class ⋯ menu, danger-styled. The graded
        # class's item is disabled (FR-CONSOLE-69); the second, ungraded class arms it,
        # and its confirmation is the danger variant that needs the class name typed.
        page.get_by_role("button", name=f"More actions for class {world.cohort_id}").click()
        items = page.get_by_role("menu").get_by_role("menuitem")
        items.first.wait_for()
        assert items.last.inner_text().strip() == "Delete class"
        assert "menu-item-danger" in (items.last.get_attribute("class") or "")
        assert items.last.is_disabled(), (
            "the graded class's Delete is armed; FR-CONSOLE-69 refuses it")
        page.keyboard.press("Escape")

        page.get_by_role("button", name="Work with class vis-eng7-extra").click()
        page.get_by_role("heading", level=2,
                         name="Class vis-eng7-extra").wait_for()
        page.get_by_role("button", name="More actions for class vis-eng7-extra").click()
        delete_item = page.get_by_role("menu").get_by_role("menuitem").last
        delete_item.wait_for()
        assert delete_item.inner_text().strip() == "Delete class"
        assert "menu-item-danger" in (delete_item.get_attribute("class") or "")
        delete_item.click()
        confirm = page.get_by_role("dialog")
        confirm.wait_for()
        assert confirm.get_attribute("open") is not None
        delete = confirm.get_by_role("button", name="Delete the class")
        assert "button-danger" in (delete.get_attribute("class") or "")
        assert delete.is_disabled(), "Delete the class is armed before the name is typed"
        confirm.get_by_label("Type the class name to confirm").fill("vis-eng7-extra")
        assert delete.is_enabled(), "the typed class name did not arm the delete"
        confirm.get_by_role("button", name="Cancel").click()
        confirm.wait_for(state="hidden")
        assert_clean(page, log)


# --- TC-UI-74 ----------------------------------------------------------------------------------


def _plural(count: int | float, noun: str) -> str:
    shown = _figure(count)
    return f"{shown} {noun if shown == 1 else noun + 's'}"


def _figure(count: int | float) -> int | float:
    """An integral float as the integer the screen shows ("8", never "8.0")."""
    return int(count) if isinstance(count, float) and count.is_integer() else count


def test_tc_ui_74_the_package_hub_card_and_the_import_dialog(vis):
    world, origin, port = vis["world"], vis["origin"], vis["port"]
    package = _get_json(port, f"/api/v1/packages/test?package={vw.TEST_NAME}")
    record = _get_json(
        port, f"/api/v1/packages/record?package_version_id={world.package_version_id}")
    with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
        assert _open(page, origin, "/package") == "Set up a test package"

        # New test ▾ holds exactly the three routes.
        page.get_by_role("button", name="New test").click()
        items = page.get_by_role("menu").get_by_role("menuitem")
        items.first.wait_for()
        assert items.all_inner_texts() == ["From documents", "Empty", "Import file"], (
            items.all_inner_texts())
        page.keyboard.press("Escape")

        # The published card's values are its reads' — and the VIS world's hand constants
        # (three questions, eight points), so a read and screen wrong together still fail.
        assert _plural(len(package["questions"]), "question") == "3 questions"
        assert _plural(package["total_points"], "point") == "8 points"
        card = page.locator("article.package-card").filter(has_text=vw.TEST_NAME)
        assert card.count() == 1, "the published card is missing"
        assert _time(card.locator('[data-field="package.name"]').inner_text()) == vw.TEST_NAME
        assert _time(card.locator('[data-field="package.version"]').inner_text()) == "v1"
        assert _time(card.locator('[data-field="package.questions"]').inner_text()) == (
            _plural(len(package["questions"]), "question"))
        assert _time(card.locator('[data-field="package.points"]').inner_text()) == (
            _plural(package["total_points"], "point"))
        published = card.locator('[data-field="package.published"] time')
        assert published.count() == 1, "the published date is not a DateText time element"
        assert published.get_attribute("datetime") == package["approved_on"], (
            f"{published.get_attribute('datetime')!r} != {package['approved_on']!r}")
        # The visible date is the DateText of the read, never a blank.
        visible_date = _time(published.inner_text())
        assert visible_date not in ("", "—"), "the published date renders blank"
        assert package["approved_on"][:4] in visible_date, (
            f"the visible date {visible_date!r} does not carry the read's year")
        if record["blind_labels"] == 0:
            badge = "Not marked yet"
        elif record["too_few"]:
            badge = "Too few marks yet"
        else:
            badge = "Enough marking to rely on"
        assert badge in _time(card.locator('[data-field="package.quality"]').inner_text()), (
            f"the quality badge does not read {badge!r}")

        # Import opens a dialog with a dropzone; #import-backup and "Import the test" stay.
        page.get_by_role("button", name="Import the test").click()
        dialog = page.get_by_role("dialog")
        dialog.wait_for()
        assert dialog.get_attribute("open") is not None
        assert dialog.locator(".kit-dropzone").count() >= 1, "the import dialog has no dropzone"
        assert dialog.locator("input#import-backup").count() == 1
        assert dialog.get_by_role("button", name="Import").count() == 1
        assert page.get_by_role("button", name="Import the test").count() == 1
        assert "No package's setup holds a draft" not in _time(
            page.locator("main").inner_text())
        assert_clean(page, log)


# --- TC-UI-75 ----------------------------------------------------------------------------------


def _choice_cards_skeleton(page: Any) -> list[str]:
    """The depth-qualified tag + class path of every element under the first consent
    ChoiceCards — the structural oracle for "the same component, the same DOM". The depth
    prefix keeps parent relationships: two trees with the same preorder but different
    nesting serialise differently."""
    return list(page.evaluate(
        """() => {
          const group = document.querySelector('div.choice-cards[role="radiogroup"]');
          if (!group) return [];
          const out = [];
          const walk = (el, depth) => {
            const classes = typeof el.className === 'string' && el.className.trim() !== ''
              ? '.' + el.className.trim().split(/\\s+/).join('.') : '';
            out.push(depth + ':' + el.tagName.toLowerCase() + classes);
            for (const child of el.children) walk(child, depth + 1);
          };
          walk(group, 0);
          return out;
        }"""))


def test_tc_ui_75_marked_examples_stepper_skip_and_the_shared_consent(vis):
    origin = vis["origin"]
    with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
        # The Class screen's consent control, for the structural comparison.
        assert _open(page, origin, "/class") == "Set up a class"
        page.get_by_role("button", name="New class").click()
        page.get_by_role("dialog").wait_for()
        class_cards = _choice_cards_skeleton(page)
        assert class_cards, "the Class dialog renders no consent ChoiceCards"
        page.get_by_role("dialog").get_by_role("button", name="Cancel").click()

        assert _open(page, origin, "/package/examples",
                     f"package={vw.TEST_NAME}") == "Your marked examples"

        # A horizontal stepper with four steps, the current one marked.
        stepper = page.locator("ol.examples-stepper")
        assert stepper.count() == 1
        steps = stepper.locator("li")
        assert steps.count() == 4, f"the stepper has {steps.count()} steps"
        current = stepper.locator('[aria-current="step"]')
        assert current.count() == 1, "exactly one step must be current"
        assert "examples-step-current" in (current.get_attribute("class") or ""), (
            f"the marked step is not styled current: {current.get_attribute('class')!r}")
        layout = stepper.evaluate(
            """(el) => {
              const style = getComputedStyle(el);
              return {display: style.display, direction: style.flexDirection,
                      columns: style.gridTemplateColumns};
            }""")
        horizontal = (
            (layout["display"] == "flex" and layout["direction"] in ("row", "row-reverse"))
            or (layout["display"] == "grid"
                and len(layout["columns"].split()) > 1))
        assert horizontal, f"the stepper is not laid out horizontally: {layout!r}"

        # Skip this step is in the step footer, with its cost sentence in the same view.
        footer = page.locator("footer.examples-skip.step-footer")
        assert footer.count() == 1, "Skip this step is not in the step footer"
        assert footer.get_by_role("button", name="Skip this step").count() == 1
        assert SKIP_EXAMPLES_COST in _time(footer.inner_text()), (
            "the step footer does not state the skip's cost")

        # The consent control is the Class screen's ChoiceCards: same classes, same DOM.
        example_cards = _choice_cards_skeleton(page)
        assert example_cards, "the examples upload form renders no consent ChoiceCards"
        assert example_cards == class_cards, (
            "the examples consent is not the same ChoiceCards DOM as the Class screen:\n"
            f"  examples: {example_cards}\n  class:    {class_cards}")
        assert_clean(page, log)


# --- TC-UI-76 ----------------------------------------------------------------------------------


def test_tc_ui_76_test_and_rubrics_matrices_and_threshold_bar(vis):
    origin, port = vis["origin"], vis["port"]
    doc = _get_json(port, f"/api/v1/packages/test?package={vw.TEST_NAME}")
    with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
        assert _open(page, origin, "/package/view",
                     f"package={vw.TEST_NAME}") == "The test and its rubrics"
        assert _time(page.locator("p.page-subtitle").first.inner_text()) == (
            "Your test and your rubric: the only rules the AI graders apply.")

        # Criterion names are the package's teacher names; no criterion id is text.
        text = _time(page.locator("main").inner_text())
        assert not re.search(r"C_Q\d", text), (
            "a criterion id is rendered as text: "
            f"{re.findall(r'C_Q\\d\\w*', text)}")

        # Each criterion with levels is a matrix: one row per criterion, cells low→high,
        # each showing its descriptor and its points chip.
        for question in doc["questions"]:
            section = page.locator("section.panel").filter(
                has=page.get_by_role("heading", level=2,
                                     name=f"Question {question['number']}",
                                     exact=True))
            assert section.count() == 1, f"Question {question['number']} is not on screen"
            rows = section.locator("fieldset.rubric-row")
            entitled = [r for r in question["rubrics"] if r["score_levels"]]
            assert rows.count() == len(entitled), (
                f"Question {question['number']}: {rows.count()} matrix rows for "
                f"{len(entitled)} criterion(s) with levels")
            for rubric, index in zip(entitled, range(rows.count())):
                row = rows.nth(index)
                expected_name = _position_name(
                    f"Question {question['number']}",
                    [(r["criterion_id"], r.get("component_of") or "")
                     for r in question["rubrics"]],
                    rubric["criterion_id"],
                )
                assert row.get_attribute("aria-label") == expected_name, (
                    f"matrix row names {row.get_attribute('aria-label')!r}, "
                    f"not {expected_name!r}")
                # The name is visible on the row, not only its accessible label.
                assert _time(row.locator(".rubric-criterion").inner_text()) == expected_name, (
                    f"the visible criterion name is not {expected_name!r}")
                levels = sorted(rubric["score_levels"], key=lambda level: level["points"])
                cells = row.locator(".rubric-cell")
                assert cells.count() == len(levels)
                # Levels are columns: every cell on one row line, left to right, in the
                # package's ascending point order.
                boxes = [cell.bounding_box() for cell in cells.all()]
                assert all(box is not None for box in boxes)
                assert max(box["y"] for box in boxes) - min(box["y"] for box in boxes) < 2, (
                    f"{expected_name}: the levels are not one row of columns: {boxes!r}")
                assert [box["x"] for box in boxes] == sorted(box["x"] for box in boxes), (
                    f"{expected_name}: the level columns run right to left: {boxes!r}")
                chips = [cell.locator(".rubric-points").inner_text()
                         for cell in cells.all()]
                assert [int(re.match(r"\d+", chip).group(0)) for chip in chips] == [
                    level["points"] for level in levels], (
                    f"{expected_name}: points run {chips!r}, not ascending")
                descriptors = cells.locator(".rubric-descriptor")
                expected_descriptors = [level["descriptor"] for level in levels
                                        if level["descriptor"] != ""]
                assert [_time(text) for text in descriptors.all_inner_texts()] == [
                    _time(text) for text in expected_descriptors], (
                    f"{expected_name}: the cell descriptors are not the rubric's")
                # A cell with no served descriptor renders none, rather than a blank box.
                for cell, level in zip(cells.all(), levels):
                    assert cell.locator(".rubric-descriptor").count() == (
                        1 if level["descriptor"] != "" else 0), (
                        f"{expected_name}/{level['name']}: descriptor presence does not "
                        f"follow the served value")
            # Every grading point — including a composite with no levels of its own — is
            # named by its teacher name in the question's rubric notes.
            notes = sorted(_time(text) for text in
                           section.locator(".rubric-notes .step-name").all_inner_texts())
            expected_all = sorted(
                _position_name(
                    f"Question {question['number']}",
                    [(r["criterion_id"], r.get("component_of") or "")
                     for r in question["rubrics"]],
                    rubric["criterion_id"],
                )
                for rubric in question["rubrics"])
            assert notes == expected_all, (
                f"Question {question['number']}: rubric names {notes!r}, not "
                f"{expected_all!r}")

        # The grade policy is a threshold bar 0 → total with its boundary at the pass row.
        rows = sorted(doc["grades"]["rows"], key=lambda row: row["lowest_total"])
        total = doc["total_points"]
        bar = page.locator(".threshold-bar")
        assert bar.count() == 1, "the grade policy is not a threshold bar"
        segments = bar.locator(".threshold-segment")
        assert segments.count() == len(rows), (
            f"{segments.count()} segments for {len(rows)} grades")
        shares = [float(segment.evaluate("el => getComputedStyle(el).flexGrow"))
                  for segment in segments.all()]
        expected_shares = [
            ((rows[index + 1]["lowest_total"] if index + 1 < len(rows) else total)
             - row["lowest_total"]) / total
            for index, row in enumerate(rows)
        ]
        assert shares == pytest.approx(expected_shares, abs=1e-6), (
            f"the bar's shares {shares!r} do not run 0 → {total} at {expected_shares!r}")
        pass_row = next(row for row in rows if row["grade"] == "pass")
        fail_row = next(row for row in rows if row["grade"] == "fail")
        boundary = sum(shares[:rows.index(pass_row)])
        assert boundary == pytest.approx(pass_row["lowest_total"] / total, abs=1e-6), (
            f"the pass boundary is at {boundary:.3f}, not "
            f"{pass_row['lowest_total']}/{total}")
        # The rendered bar runs 0 → total, and the visible pass marker sits at the pass
        # total's share of its width.
        bar_box = bar.bounding_box()
        segment_boxes = [segment.bounding_box() for segment in segments.all()]
        assert bar_box is not None and all(box is not None for box in segment_boxes)
        assert abs(segment_boxes[0]["x"] - bar_box["x"]) < 1, (
            f"the bar does not start at 0: {segment_boxes[0]} vs {bar_box}")
        last = segment_boxes[-1]
        assert abs((last["x"] + last["width"]) - (bar_box["x"] + bar_box["width"])) < 1, (
            f"the bar does not reach the total: {last} vs {bar_box}")
        marker_x = segment_boxes[rows.index(pass_row)]["x"]
        marker_share = (marker_x - bar_box["x"]) / bar_box["width"]
        assert marker_share == pytest.approx(pass_row["lowest_total"] / total, abs=0.01), (
            f"the pass marker sits at {marker_share:.3f} of the bar, not "
            f"{pass_row['lowest_total']}/{total}")
        legend = [_time(li) for li in page.locator(".threshold-legend li").all_inner_texts()]
        assert any(pass_row["grade"] in text for text in legend), (
            f"the legend does not name the package's pass grade: {legend!r}")
        assert any(fail_row["grade"] in text for text in legend), (
            f"the legend does not name the package's fail grade: {legend!r}")
        assert any(f"at least {_figure(fail_row['lowest_total'])} of {_figure(total)}"
                   in text for text in legend), (
            f"the legend does not state the 0 end of the bar: {legend!r}")
        assert any(f"at least {_figure(pass_row['lowest_total'])} of {_figure(total)}"
                   in text for text in legend), (
            f"the legend does not state the pass threshold: {legend!r}")
        assert_clean(page, log)


def _position_name(title: str, points: list[tuple[str, str]], criterion_id: str) -> str:
    """`TestRubrics.tsx`'s position rule, transcribed: a part, a whole question, or the
    question itself."""
    parent = next((entry_parent for entry_id, entry_parent in points
                   if entry_id == criterion_id), "")
    if parent != "":
        siblings = [entry_id for entry_id, entry_parent in points
                    if entry_parent == parent]
        return f"{title}, part {siblings.index(criterion_id) + 1}"
    if any(entry_parent == criterion_id for _entry_id, entry_parent in points):
        return f"{title}, whole question"
    tops = [entry_id for entry_id, entry_parent in points if entry_parent == ""]
    return f"{title}, part {tops.index(criterion_id) + 1}" if len(tops) > 1 else title


# --- TC-UI-77 ----------------------------------------------------------------------------------


def _write_large_text(path: Path, size: int = 8 * 1024 * 1024) -> Path:
    """A text file large enough that its FileReader is observably in flight (TC-UI-77's
    "while any file is still reading" state), under the console's 10 MB ceiling."""
    line = "The lamp burned all night. Tomas watched it from the stair. " * 40 + "\n"
    with path.open("w", encoding="utf-8") as handle:
        written = 0
        while written < size:
            handle.write(line)
            written += len(line.encode("utf-8"))
    return path


def test_tc_ui_77_author_from_documents_preview_progress_and_budget(
        tmp_path, monkeypatch):
    gate, release = threading.Event(), threading.Event()
    from aeh.console import authoring_actions

    real_provider_for = authoring_actions._provider_for

    def paced_provider_for(environ: Any) -> Any:
        return crw.PacedRecordedProvider(real_provider_for(environ), gate, release)

    monkeypatch.setattr(authoring_actions, "_provider_for", paced_provider_for)

    large = _write_large_text(tmp_path / "long-prose.txt")
    pdfs = [SAMPLES / name for name in THREE_PDFS]
    assert all(path.is_file() for path in pdfs), "the walk's three PDFs are missing"

    # The drafting job resolves its model chain from the served configuration, so this case
    # names the recorded hosted builds; the world's default names local weights.
    with vw.serve_vis_world(tmp_path / "world", cfg=crw.recorded_authoring_config()) as served:
        origin, port = served["origin"], served["port"]
        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            assert _open(page, origin, "/package/author") == "Author the package"
            assert page.locator("section.route-card").count() == 2, (
                "the author screen does not show its two route cards")
            upload_section = page.locator("section[aria-label='Upload documents']")
            expected_files = upload_section.inner_text()
            for phrase in ("blank test paper", "perfect answer sheet",
                           "rubrics or marking guide"):
                assert phrase in expected_files, (
                    f"the upload instructions do not name {phrase!r}: {expected_files!r}")
            generate = page.get_by_label(
                "Generate a rubric from the test paper and answer sheet")
            assert generate.count() == 1, "the rubric-generation choice is missing"
            generate.check()
            assert page.get_by_label("Blank test paper").count() == 1
            assert page.get_by_label("Perfect answer sheet").count() == 1
            generate.uncheck()

            upload = page.locator('input[aria-label="Choose files to upload"]')
            # While a file is reading the primary is disabled and says why. A
            # MutationObserver records the transient state, so the assertion cannot miss a
            # fast FileReader (it does not poll for a state that may have already gone).
            upload.evaluate(
                """(el) => {
                  window.__readingSeen = false;
                  const check = () => {
                    const make = Array.from(document.querySelectorAll('button'))
                      .find((b) => b.textContent.trim() === 'Make the draft');
                    if (make && make.disabled
                        && document.querySelector('.upload-state-reading')
                        && document.body.innerText.includes(
                             'Wait until every file says Understood.')) {
                      window.__readingSeen = true;
                    }
                  };
                  new MutationObserver(check).observe(document.body,
                    {subtree: true, childList: true, attributes: true,
                     characterData: true});
                  check();
                }""")
            upload.set_input_files(str(large))
            make = page.get_by_role("button", name="Make the draft")
            page.wait_for_function("() => window.__readingSeen === true", timeout=60000)
            page.locator("li.upload-file", has_text=large.name) \
                .get_by_role("button", name="Remove").click()
            page.get_by_text("Reading…").wait_for(state="hidden", timeout=120000)

            # The three walk PDFs: each summary card equals the preview read.
            upload.set_input_files([str(path) for path in pdfs])
            for path in pdfs:
                page.get_by_text(path.name, exact=True).wait_for(timeout=120000)
            understood = page.locator("span.upload-state-ok")
            understood.first.wait_for(timeout=120000)
            page.wait_for_function(
                "() => document.querySelectorAll('span.upload-state-ok').length === 3",
                timeout=120000)
            # NFR-UI-09's "Author ≤ 1.5 screens (three files)": the upload screen with
            # the three files chosen, before the on-demand read-back is expanded.
            assert _scroll_height(page) <= 1.5 * SCREEN_HEIGHT, (
                f"the author screen is {_scroll_height(page)} px, over 1.5 screens")
            page.get_by_role("button", name="Show what we understood").click()
            preview = page.locator("section[aria-label='What we understood']")
            preview.wait_for(timeout=120000)
            preview.locator(".preview-file").first.wait_for(timeout=120000)
            assert make.is_enabled(), (
                "Make the draft stayed disabled once every file said Understood")

            answer = _preview_read(port, pdfs)
            accepted = [document for document in answer["documents"] if document["accepted"]]
            assert len(accepted) == 3, f"the preview read accepted {len(accepted)} files"
            cards = preview.locator(".preview-file")
            assert cards.count() == 3
            for document in accepted:
                card = cards.filter(
                    has=page.get_by_role("heading", level=3, name=document["name"],
                                         exact=True))
                assert card.count() == 1, f"no one summary card for {document['name']}"
                counts = _time(card.locator(".preview-counts").inner_text())
                assert _plural(document["stats"]["page_count"], "page") in counts, counts
                assert _plural(document["stats"]["word_count"], "word") in counts, counts
                assert _plural(len(document["warnings"]), "warning") in counts, counts
                for warning in document["warnings"]:
                    assert warning["message"] in _time(card.inner_text())
                if document["stats"]["block_count"] > 3:
                    raw = card.locator("details.disclosure")
                    assert raw.count() == 1, (
                        f"{document['name']}: the raw text is not in a Disclosure")
                    assert raw.get_attribute("open") is None, (
                        f"{document['name']}: the raw text Disclosure is open")
                    # The read-back's later blocks are inside the closed Disclosure, not
                    # in the visible excerpt: an empty Disclosure with the text outside it
                    # fails.
                    blocks = ((document.get("source_preview") or {}).get("blocks")
                              or document.get("blocks") or [])
                    assert len(blocks) == document["stats"]["block_count"]
                    beyond = " ".join(str(block.get("text", "")) for block in blocks[3:])
                    probe = " ".join(beyond.split())[:60]
                    assert probe, f"{document['name']}: no block beyond the excerpt"
                    assert probe in " ".join(raw.inner_text().split()), (
                        f"{document['name']}: the later blocks are not inside the Disclosure")
                    excerpt = card.locator(".preview-excerpt")
                    assert probe not in " ".join(excerpt.inner_text().split()), (
                        f"{document['name']}: the raw text is outside the closed Disclosure")
                    assert excerpt.locator("xpath=./li").count() <= 3

            # No job id is visible.
            text = _time(page.locator("main").inner_text())
            assert not re.search(r"authoring-[0-9a-f]{6,}", text), (
                f"a job id is visible: {re.findall(r'authoring-[0-9a-f]{6,}', text)}")

            # Make the draft: four steps with elapsed time, the current one marked.
            make.click()
            dialog = page.get_by_role("dialog")
            dialog.wait_for()
            dialog.get_by_role("button", name="Make the draft").click()
            progress = page.locator("section[aria-label='Drafting progress']")
            progress.wait_for(timeout=120000)
            assert gate.wait(timeout=60), (
                "the draft job never reached its first step: "
                f"{_get_json(port, '/api/v1/jobs')['jobs'][0]!r}")
            stepper = progress.locator("ol.segmented-progress[aria-label='Drafting steps']")
            assert stepper.count() == 1
            assert stepper.locator("li.segment").count() == 4, (
                f"the drafting stepper has {stepper.locator('li.segment').count()} steps")
            assert stepper.locator('[aria-current="step"]').count() == 1, (
                "no single drafting step is marked current")
            line = _time(progress.locator(".drafting-line").inner_text())
            assert re.search(r"\d+ \S+ so far\.$", line), (
                f"the drafting line carries no elapsed time: {line!r}")
            assert not re.search(r"authoring-[0-9a-f]{6,}",
                                 _time(page.locator("main").inner_text()))

            jobs = _get_json(port, "/api/v1/jobs")["jobs"]
            job = next(entry for entry in jobs
                       if entry.get("kind", "").startswith("authoring")
                       and entry.get("state") in ("queued", "running"))
            release.set()
            crw.wait_for_job(port, job["job_id"], timeout=180)
            assert_clean(page, log)


def _preview_read(port: int, paths: list[Path]) -> dict[str, Any]:
    import base64

    status, answer = _post_json(port, "/api/v1/authoring/preview", {
        "documents": [{"name": path.name,
                       "content_base64": base64.b64encode(path.read_bytes()).decode()}
                      for path in paths],
    })
    assert status == 200, answer
    return answer


# --- TC-UI-78 ----------------------------------------------------------------------------------


def _draft_read(port: int) -> dict[str, Any]:
    return _get_json(port, f"/api/v1/authoring/draft?package_id={DRAFT_PACKAGE}")


def test_tc_ui_78_the_review_rail_gate_and_the_whole_package(vis):
    world, origin, port = vis["world"], vis["origin"], vis["port"]
    with spa.spa_page(origin, viewport=FOLD_VIEWPORT) as (page, log):
        assert _open(page, origin, "/package/review",
                     f"package={DRAFT_PACKAGE}") == "Review the draft"

        rail = page.locator("aside.review-rail")
        assert rail.count() == 1, "the checklist rail is missing"
        rail_text = _time(rail.inner_text())
        # Open questions come first, then Approved by, then Passing score.
        open_match = re.search(r"(\d+) open questions?", rail_text)
        assert open_match, f"the rail does not state its open questions: {rail_text!r}"
        # The rail's number is the draft read's own count, not a constant.
        assert int(open_match.group(1)) == len(_askable_gaps(port)), (
            f"the rail says {open_match.group(0)!r}; the read serves "
            f"{len(_askable_gaps(port))} askable gaps")
        # Open questions come first; the unanswered grade table reads "The grades" until
        # the passing score is supplied, then the rail reads "Passing score".
        assert rail_text.index(open_match.group(0)) < rail_text.index("Approved by"), rail_text
        assert rail_text.index("Approved by") < rail_text.index("The grades"), rail_text

        approve = page.get_by_role("button", name="Approve the package")
        assert approve.count() == 1
        assert approve.is_disabled(), "Approve the package is armed with open questions"

        # The approver's question is a single-line input, never a textarea.
        field = page.locator("#answer-value")
        assert field.count() == 1, "no open question is served"
        assert field.evaluate("el => el.tagName") == "INPUT", (
            "the approver's answer is not a single-line input")
        assert field.get_attribute("type") == "text"

        # The whole package appears once, and its summary never reads ". ;" (VI-082).
        summary = page.locator("section[aria-label='The whole package']")
        assert summary.count() == 1, "the whole package does not appear exactly once"
        assert page.get_by_text("The whole package", exact=True).count() == 1, (
            "the whole-package heading appears more than once")
        assert _time(summary.locator('[data-field="test-name"]').inner_text()) == DRAFT_PACKAGE, (
            "the summary does not name the draft's test")
        assert _time(summary.locator('[data-field="approver"]').inner_text()) != "", (
            "the summary's approver line is empty")
        summary_text = _time(summary.inner_text())
        assert not re.search(r"\.\s*;", summary_text), (
            f"the summary carries the VI-082 ';' after a full stop: {summary_text!r}")

        # The approve summary sits inside 1280×720: the rail's overflow box may run past
        # the fold (it scrolls internally), but the control the rail exists for, and the
        # summary above it, are in view.
        rail_box = rail.bounding_box()
        summary_box = summary.bounding_box()
        button_box = approve.bounding_box()
        assert rail_box is not None and summary_box is not None and button_box is not None
        assert 0 <= rail_box["x"] and rail_box["x"] + rail_box["width"] <= \
            FOLD_VIEWPORT["width"]
        assert 0 <= summary_box["y"] < FOLD_VIEWPORT["height"], summary_box
        assert 0 <= button_box["y"] and button_box["y"] + button_box["height"] <= \
            FOLD_VIEWPORT["height"], (
                f"the approve control leaves 1280×720: {button_box}")

        # The rail stays fixed while the content scrolls.
        assert int(page.evaluate("document.documentElement.scrollHeight")) > \
            FOLD_VIEWPORT["height"], "the review page does not scroll; the sticky check is moot"
        page.evaluate("window.scrollTo(0, 600)")
        page.wait_for_function("() => window.scrollY >= 600")
        first = rail.bounding_box()["y"]
        content_first = page.locator(".review-content").bounding_box()["y"]
        page.evaluate("window.scrollTo(0, 1000)")
        page.wait_for_function("() => window.scrollY >= 1000")
        second = rail.bounding_box()["y"]
        content_second = page.locator(".review-content").bounding_box()["y"]
        assert abs(second - first) < 2, (
            f"the rail moved {first} → {second} while the content scrolled")
        assert content_second < content_first - 300, "the content did not scroll under it"
        assert 0 <= second < FOLD_VIEWPORT["height"], (
            f"the sticky rail left the viewport at y={second}")

        # The gate holds after one answer too: one gap still stands.
        remaining = len(_askable_gaps(port))
        assert remaining >= 2, "the fixture must ask at least two questions"
        _answer_one_gap(port)
        page.reload(wait_until="networkidle")
        spa.wait_for_screen(page)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_function("() => window.scrollY === 0")
        assert approve.is_disabled(), (
            "Approve the package armed while a gap still stands")
        mid_text = _time(rail.inner_text())
        mid_open = re.search(r"(\d+) open questions?", mid_text)
        assert mid_open and int(mid_open.group(1)) == remaining - 1, (
            f"the rail says {(mid_open.group(0) if mid_open else None)!r}; the read "
            f"serves {len(_askable_gaps(port))} askable gaps")

        # Answer the rest through the console's real review action: the gate opens.
        _answer_every_gap(port)
        page.reload(wait_until="networkidle")
        spa.wait_for_screen(page)
        # The fold check is the screen's first view: a browser that restores the earlier
        # scroll position must not move the rail's sticky origin under the measurement.
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_function("() => window.scrollY === 0")
        assert approve.is_enabled(), "Approve the package stayed disabled after both answers"
        rail_text = _time(rail.inner_text())
        assert "No open questions" in rail_text, rail_text
        assert "Approved by" in rail_text and "Passing score" in rail_text, rail_text
        assert "Sample-materials teacher" in rail_text, (
            f"the rail does not carry the approver's answer: {rail_text!r}")
        assert "6 of 8" in rail_text, f"the rail does not carry the passing score: {rail_text!r}"
        summary = page.locator("section[aria-label='The whole package']")
        approver = _time(summary.locator('[data-field="approver"]').inner_text())
        assert "Sample-materials teacher" in approver and "your answer" in approver, (
            f"the summary's approver line reads {approver!r}")
        assert _time(summary.locator('[data-field="passing-score"]').inner_text()) == "6 of 8"

        # NFR-UI-09 measures the budget at 1440x900; the fold checks above are 1280x720.
        page.set_viewport_size(VIEWPORT)
        page.wait_for_function("() => document.documentElement.clientWidth === 1440")
        assert _scroll_height(page) <= 2 * SCREEN_HEIGHT, (
            f"the review screen is {_scroll_height(page)} px, over 2 screens")
        assert_clean(page, log)


def _askable_gaps(port: int) -> list[dict[str, Any]]:
    draft = _draft_read(port)["draft"]
    return [gap for gap in list(draft["placeholders"])
            + list(draft.get("points_questions") or [])
            if not gap.get("waiting_on")]


def _answer_one_gap(port: int) -> None:
    """Answer the first askable gap through `answer authoring review`."""
    draft = _draft_read(port)["draft"]
    gaps = _askable_gaps(port)
    assert gaps, "no askable gap remains"
    gap = gaps[0]
    value = "6" if gap.get("answer_kind") == "whole_number" else "Sample-materials teacher"
    answer = crw._action(port, "answer authoring review", {
        "package_id": draft["package_id"], "item_id": gap["item_id"], "value": value})
    assert answer.get("refused") is not True, answer


def _answer_every_gap(port: int) -> None:
    """Answer the draft's standing gaps, in the order the read serves them, until none is
    askable."""
    for _ in range(6):
        if not _askable_gaps(port):
            return
        _answer_one_gap(port)
    raise AssertionError("the draft's gaps never cleared")


# --- TC-UI-79 ----------------------------------------------------------------------------------


def test_tc_ui_79_the_editor_list_pane_reorder_and_changes(tmp_path):
    # Its own world: TC-UI-78 answers the shared draft's gaps, and the editor's layout and
    # budgets must be measured in the same (unanswered) state however the file is run.
    with vw.serve_vis_world(tmp_path / "editor-world", draft=True,
                            draft_package=DRAFT_PACKAGE) as served:
        origin, port = served["origin"], served["port"]
        draft = _draft_read(port)["draft"]
        items = draft["items"]
        assert len(items) >= 3, "the ENG7 draft must hold the three questions"
        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            assert _open(page, origin, "/package/edit",
                         f"package={DRAFT_PACKAGE}") == "Edit the package"
            main_text = _time(page.locator("main").inner_text())
            assert "Save change" in main_text
            assert not re.search(r"\bStage\b", main_text, re.IGNORECASE), (
                "the retired 'Stage' wording is still on the editor")

            # Selecting an item in the list loads it into the right pane: switch away from
            # the default first question and back, reading each pane's own field.
            questions = page.locator('ul[role="listbox"][aria-label="Questions"]')
            assert questions.count() == 1, "the questions list is missing"
            options = questions.locator('[role="option"]')
            options.nth(1).click()
            assert page.locator("#q-text-1").input_value() == items[1]["text"], (
                "selecting the second question did not load its pane")
            options.first.click()
            assert page.locator("#q-text-0").input_value() == items[0]["text"], (
                "selecting the first question did not load its pane")
            assert page.locator("#q-text-0").is_visible()
            assert page.locator("#q-points-0").is_visible()

            # The point fields show their stored value, not a placeholder.
            stored = items[0].get("points")
            assert stored is not None
            points_field = page.locator("#q-points-0")
            assert points_field.input_value() == str(_figure(stored)), (
                f"#q-points-0 reads {points_field.input_value()!r}, not the stored {stored!r}")
            assert points_field.get_attribute("placeholder") is None

            # Eight or fewer visible buttons in the editor's own content, and the screen's
            # layout budget: at most 1.5 screens tall as the editor opens.
            assert _visible_buttons(page) <= 8, (
                f"{_visible_buttons(page)} buttons are visible on the editor")
            assert _scroll_height(page) <= 1.5 * SCREEN_HEIGHT, (
                f"the editor is {_scroll_height(page)} px, over 1.5 screens")

            # Remove lives in the ⋯ menu and opens a danger confirmation.
            page.get_by_role("button", name="More actions for Question 1").click()
            page.get_by_role("menu").get_by_role("menuitem",
                                                 name="Remove this question").click()
            confirm = page.get_by_role("dialog")
            confirm.wait_for()
            assert confirm.get_attribute("open") is not None
            assert "Remove it from the draft" in confirm.inner_text()
            assert "button-danger" in (
                confirm.get_by_role("button", name="Remove").get_attribute("class") or "")
            confirm.get_by_role("button", name="Cancel").click()
            confirm.wait_for(state="hidden")

            # "Your changes (n)" increments as fields are staged.
            page.locator("#q-text-0").fill(items[0]["text"] + " (revised)")
            page.get_by_role("button", name="Save change").click()
            page.get_by_role("heading", name="Your changes (1)").wait_for()
            page.locator("#q-answer-0").fill("A new expected answer.")
            page.get_by_role("button", name="Save change").click()
            page.get_by_role("heading", name="Your changes (2)").wait_for()
            assert page.locator("section[aria-label='Your changes'] ul.change-list li").count() == 2

            # A grading point's points field also shows its stored value.
            criteria = page.locator('ul[role="listbox"][aria-label="Grading points"]')
            assert criteria.count() == 1
            criteria.locator('[role="option"]').first.click()
            first_criterion = draft["criteria"][0]
            expected_points = first_criterion.get("points")
            if expected_points is None:
                expected_points = max(band["points"] for band in first_criterion["score_levels"])
            assert page.locator("#c-points-0").input_value() == str(_figure(expected_points)), (
                f"#c-points-0 reads {page.locator('#c-points-0').input_value()!r}, "
                f"not the stored {expected_points!r}")

            # Moving Q2 up with ↑ reorders the draft on the server. The wait is on the
            # screen's own re-read, not the draft file: polling the file while the
            # immediate op writes it can hit the Windows rename's sharing violation
            # (the TC-UI-12 precedent).
            second_id = items[1]["id"]
            questions.locator('[role="option"]').nth(1).click()
            page.get_by_role("button", name="Move up").click()
            for _ in range(300):
                first_row = questions.locator('[role="option"]').first.inner_text()
                if items[1]["text"] in first_row:
                    break
                page.wait_for_timeout(100)
            else:
                raise AssertionError(
                    "the moved order never rendered in the outline")
            order = [item["id"] for item in _draft_read(port)["draft"]["items"]]
            assert order[0] == second_id, (
                f"moving Q2 up left the draft as {order!r}; expected {second_id!r} first")

            assert_clean(page, log)
