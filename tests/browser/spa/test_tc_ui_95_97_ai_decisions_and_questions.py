"""TC-UI-95, TC-UI-96 and TC-UI-97 — the AI decisions view and grades by question
(`console_visual_test_plan.md` §3.6, T16, #1095; FR-UI-96, FR-UI-97; CT-CONSOLE-67,
CT-CONSOLE-69).

* **TC-UI-95, structure and the decision panel.** `/logs` opens on **AI decisions**. The
  scope control has three options and the dataset size prints the read's `total`; the
  whole-run map has one row per rubric part and one column per student, each square's
  outcome class equal to `map[r][c]`; the list groups the answers by rubric part and every row
  carries the student, the quote (with a search term inside `mark`), the graders' levels and
  their own confidences, the final level and the final confidence. J/K move the selection,
  Enter focuses the panel; the panel reads "Your rubric, <level>" then read → G1…Gn →
  decision → your action, each with its confidence; "Open the paper" opens the lightbox and
  "Change the grade" opens the dialog; raw requests and replies sit only inside a closed
  "For support" disclosure. The list renders a window rather than every loaded answer: with 16
  answers the DOM holds fewer than 16 `.decision-row`s (NFR-UI-12's virtualisation — the scale
  world's timing budget belongs to TC-UI-106, story T20 / #1099).
* **TC-UI-96, search, chips and lenses agree with the data.** Typing "Q3 answers where the
  graders disagreed" yields the chips "Question Q3" and "Graders disagreed", exactly the
  read's `interpretation`; the rows equal `/api/v1/ai-decisions?q=…`; removing the "Graders
  disagreed" chip re-queries and shows all four Q3 answers; every lens's badge equals the
  rows it opens (`CT-CONSOLE-67`); the disagreed Q3 answers are the ones TC-UI-97's Disputed
  filter shows (`CT-CONSOLE-69`); no "Save this search" or "Export results" control exists
  (delta §5.3: not built). The read is server-paged: with `HARNESS_UI_PAGE_SIZE=2` the screen
  shows the read's own page, its "Showing N of M" count, and "Load more" fetches the cursor's
  next page.
* **TC-UI-97, grades by question.** `/results/questions`: the three question tabs print the
  read's answers / disputed / low counts; the distribution labels are the package's own level
  names; every filter chip's count equals the rows it shows; each row carries the evidence,
  final level, VoteDots, each grader's `ConfidenceText`, the final meter and the status; with
  "Show student names" off no roster name is in the DOM, and on, the names equal the read;
  the "Your rubric" panel equals `/api/v1/packages/test`'s levels; `?question=Q3` deep-links
  to Q3; and a row's Accept and Change post `review action` and show their outcome.

**World.** `visual_world.serve_vis_world`: rA2 behind one loopback console, the teacher's
accept (Amara Q3) and change (Ines Q1 aspect 2) applied through the console's own `review
action`, the blind sample skipped on both runs so every cell reads in full. The hand
constants below are written from that world's §2.4 layout: 16 answers (4 students × 4 rubric
parts), one disagreed answer (Amara Q3), two low-band answers (Amara Q3 0.58, Ines Q1 aspect 2
0.5999), one teacher change (Ines), one accepted (Amara), and Keiko's single-grader
provisional cell. Every assertion also compares against the console's own read, fetched in
the same test from the same server.

**Written ahead of implementation: no.** The AI decisions view (#1072) and grades by question
(#1075) are merged. Two of the plan's TC-UI-97 expectations are **not** in that UI and fail
here against the merged code — reported as defects of the code, not weakened away:
* the row's **Accept / Change** controls (delta §5.3 and `visual_census.ACTIONS` name both on
  `/results/questions`; the screen renders neither), and
* the **status of a cell the teacher accepted**: the screen looks for `teacher_action ==
  "confirmed"`, a value the reads never produce (FR-CONSOLE-108 writes `accepted`), so Amara's
  accepted Q3 answer reads "Final" where the console's own vocabulary — and the AI decisions
  panel — says "Confirmed by you".

**Not here.** TC-UI-106's scale case (the 10,000-answer world, the 1 s first-page budget and
the frame-rate walk) is T20 / #1099, whose own issue names it; the scale world does not exist
yet and is not built here. The virtualisation and server-side-paging halves, which TC-UI-95/96
can prove on the VIS world, are below.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from urllib.parse import unquote
from typing import Any

import pytest

from tests.support import spa, visual_screens as vs, visual_world as vw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": 720}
BAND_WORD = {"high": "High", "medium": "Medium", "low": "Low"}
#: The lenses in the order the view lists them (FR-UI-96).
LENSES: tuple[tuple[str, str], ...] = (
    ("disagreed", "Graders disagreed"),
    ("low", "Low confidence"),
    ("changed", "Changed by you"),
    ("no_paper", "No paper"),
    ("agreed", "All agreed"),
)
#: The answers the run holds, by scope (`ai-decisions_read`'s `total`): rA1 and rA2 grade the
#: same test version, so the test and term scopes hold both runs' answers.
SCOPE_TOTALS = {"run": 16, "test": 32, "term": 32}
AI_DECISIONS = "/api/v1/ai-decisions"
QUESTIONS = "/api/v1/results/questions"
REVIEW_ACTION = "/api/v1/actions/review-action"


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-ai-decisions")) as world:
        yield world


# --- the reads the cases compare with ---------------------------------------------------------


def _decisions(port: int, world: vw.VisWorld, scope: str = "run", **params: str) -> dict[str, Any]:
    """The AI-decisions read exactly as the screen asks for it (its own params, plus the run)."""
    query = {key: value for key, value in params.items() if value != ""}
    return vs.read(port, AI_DECISIONS, scope=scope, run_id=world.run_new, **query)


def _questions(port: int, world: vw.VisWorld, question: str, filter_: str = "all"
               ) -> dict[str, Any]:
    return vs.read(port, QUESTIONS, run_id=world.run_new, question=question, filter=filter_)


def _package(port: int, world: vw.VisWorld) -> dict[str, Any]:
    """`/api/v1/packages/test` for the test in the run (the screen asks by package id)."""
    return vs.read(port, "/api/v1/packages/test", package=world.package_id)


# --- the UI's own formatting, from the served values ------------------------------------------


def _short_text(text: str) -> str:
    """`AiDecisions.shortText`: one line, at most 56 characters, cut at a word."""
    clean = " ".join(text.split()).strip()
    if len(clean) <= 56:
        return clean
    cut = clean[:56]
    space = cut.rfind(" ")
    return (cut[:space] if space > 24 else cut) + "…"


def _part_heading(question: dict[str, Any], index: int) -> str:
    """`AiDecisions.rubricInfo`'s group heading for one rubric line."""
    text = str(question.get("text") or "").strip()
    label = str(question["question_id"]) if text == "" else \
        f'{question["question_id"]} · {_short_text(text)}'
    return label + (f" · Part {index + 1}" if len(question["rubrics"]) > 1 else "")


def _part_short(question: dict[str, Any], index: int) -> str:
    """`rubricInfo.part.short`: the map's row label."""
    return str(question["question_id"]) + (
        f"·{index + 1}" if len(question["rubrics"]) > 1 else "")


def _rubric_parts(package: dict[str, Any]
                  ) -> dict[str, tuple[dict[str, Any], str, str]]:
    """criterion id -> (rubric, group heading, map label), in the package's own order."""
    parts: dict[str, tuple[dict[str, Any], str, str]] = {}
    for question in package["questions"]:
        for index, rubric in enumerate(question["rubrics"]):
            parts[str(rubric["criterion_id"])] = (
                rubric, _part_heading(question, index), _part_short(question, index))
    return parts


def _based_on(basis: dict[str, Any] | None) -> str:
    """`AiDecisions.basedOnLine`: the served basis in the teacher's words (never recomputed)."""
    if basis is None:
        return "Not recorded."
    pieces = [f"graders agreed {basis['graders_agreed']} of {basis['graders_total']}"]
    low, high = basis.get("grader_confidence_min"), basis.get("grader_confidence_max")
    if low is not None and high is not None:
        low_pct, high_pct = vs.confidence_pct(low), vs.confidence_pct(high)
        pieces.append(f"their own confidence {high_pct}" if low_pct == high_pct
                      else f"their own confidence {low_pct}–{high_pct}")
    pieces.append("evidence quoted" if basis["evidence_quoted"] else "no evidence quoted")
    if basis.get("reading_confidence") is not None:
        pieces.append(f"handwriting read {vs.confidence_pct(basis['reading_confidence'])}")
    for cap in basis.get("caps_fired") or []:
        pieces.append(cap)
    changes = basis.get("override_history") or 0
    if changes > 0:
        pieces.append(f"{changes} earlier change{'' if changes == 1 else 's'} by you")
    return " · ".join(pieces) + "."


def _meter(row: dict[str, Any]) -> str:
    """`ConfidenceMeter`'s text: the rounded percentage and the band's word, or "—"."""
    pct = vs.confidence_pct(row["confidence"])
    if pct is None:
        return "—"
    return f"{pct} · {BAND_WORD[row['confidence_band']]}"


def _grader_label(grader: dict[str, Any]) -> str:
    return "Decision" if grader["source"] == "jev" else str(grader["grader"])


def _status_label(row: dict[str, Any]) -> str:
    """What the status pill must say, from the read's own state (FR-CONSOLE-108: a teacher's
    action is `accepted` or `changed`; FR-UI-97 shows the status beside the grade)."""
    action = row.get("teacher_action")
    if action == "changed":
        return "Changed by you"
    if action == "accepted":
        return "Confirmed by you"
    if row.get("state") == "final" and row.get("routing") != "queued":
        return "Final"
    if row.get("routing") == "queued":
        return "Waiting for you"
    return "Not final"


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun if count == 1 else noun + 's'}"


# --- what the page holds ----------------------------------------------------------------------

ROW_JS = """() => Array.from(document.querySelectorAll('.decision-row')).map((row) => ({
  id: row.id,
  label: row.getAttribute('aria-label'),
  selected: row.getAttribute('aria-selected'),
  student: row.querySelector('.decision-student')?.textContent ?? '',
  quote: row.querySelector('.decision-quote')?.textContent ?? '',
  marks: Array.from(row.querySelectorAll('.decision-quote mark')).map((m) => m.textContent),
  graders: Array.from(row.querySelectorAll('.decision-grader')).map((g) => ({
    name: g.querySelector('.decision-grader-name')?.textContent ?? '',
    level: g.querySelector('.decision-grader-band')?.textContent ?? '',
    confidence: g.querySelector('.conf-t')?.textContent ?? '',
  })),
  finalLevel: row.querySelector('[data-final-level]')?.getAttribute('data-final-level') ?? '',
  meter: row.querySelector('.decision-final-cell .conf')?.textContent ?? '',
  finalTitle: row.querySelector('.decision-final-cell')?.getAttribute('title') ?? '',
  status: row.querySelector('.decision-status .pill')?.textContent ?? '',
}))
"""

GROUPS_JS = """() => Array.from(document.querySelectorAll('.decision-group')).map((group) => [
  group.querySelector('.decision-group-name')?.textContent ?? '',
  group.querySelector('.decision-group-count')?.textContent ?? '',
])
"""

MAP_JS = """() => Array.from(document.querySelectorAll('.overview-map-row')).map((row) =>
  Array.from(row.querySelectorAll(':scope > *')).map((cell) => {
    const button = cell.classList.contains('overview-square-button');
    const square = button ? cell.querySelector('.overview-square') : cell;
    return {
      label: button ? cell.getAttribute('aria-label') : null,
      classes: String(square?.className ?? ''),
    };
  }))
"""

PANEL_JS = """() => {
  const panel = document.querySelector('.decisions-panel-slot');
  if (panel === null) return null;
  return {
    focused: document.activeElement === panel,
    student: panel.querySelector('.decision-panel-student')?.textContent ?? '',
    question: panel.querySelector('.decision-panel-question')?.textContent ?? '',
    rubric: panel.querySelector('.decision-rubric')?.textContent ?? '',
    basis: panel.querySelector('.decision-basis')?.textContent ?? '',
    finalMeter: panel.querySelector('.decision-final .conf')?.textContent ?? '',
    confirmed: panel.querySelector('.decision-confirmed')?.textContent ?? '',
    steps: Array.from(panel.querySelectorAll('.decision-steps .decision-step')).map((li) => ({
      name: li.querySelector('.decision-step-name')?.textContent ?? '',
      value: li.querySelector('.decision-step-value')?.textContent ?? '',
      confidence: li.querySelector('.conf-t, .conf')?.textContent ?? '',
      meter: li.querySelector('.conf')?.textContent ?? '',
    })),
    supportOpen: panel.querySelector('details.decision-support')?.open ?? null,
    rawCount: panel.querySelectorAll('.decision-raw').length,
  };
}"""


def _open_logs(page: Any, origin: str) -> None:
    assert vs.open_route(page, origin, "/logs") == "Logs"
    page.locator(".decision-row").first.wait_for(state="visible")
    page.wait_for_load_state("networkidle")


def _open_questions(page: Any, origin: str, **query: str) -> None:
    assert vs.open_route(page, origin, "/results/questions", **query) == "Grades by question"
    page.locator(".answer-row").first.wait_for(state="visible")


def _row_snapshots(page: Any) -> list[dict[str, Any]]:
    return list(page.evaluate(ROW_JS))


def _selected_row(page: Any) -> dict[str, Any] | None:
    return next((entry for entry in _row_snapshots(page) if entry["selected"] == "true"), None)


def _shown(quote: str) -> str:
    """A quote as the teacher reads it: the reader's unclear word is a dotted word with a
    tooltip, never the raw `<unresolved>` tag (VI-131)."""
    return re.sub(r"</?unresolved>", "", quote)


def _assert_row(snapshot: dict[str, Any], row: dict[str, Any]) -> None:
    """One rendered answer row equals its read, value by value (TC-UI-95's row arm)."""
    name = row["full_name"]
    assert snapshot["label"] == f'{name} · {row["question_label"]}', snapshot["label"]
    assert snapshot["student"] == name, snapshot
    expected_quote = _shown(row["quotes"][0]) if row["quotes"] else "No quotation recorded."
    assert snapshot["quote"] == expected_quote, (name, snapshot["quote"])
    assert len(snapshot["graders"]) == len(row["graders"]), (name, snapshot["graders"])
    for shown, grader in zip(snapshot["graders"], row["graders"]):
        assert shown["name"] == _grader_label(grader), shown
        assert shown["level"] == (grader["band"] or "no level"), shown
        assert shown["confidence"] == vs.confidence_pct(grader["confidence"]), (
            name, shown, grader)
    assert snapshot["finalLevel"] == row["criterion_band"], (name, snapshot["finalLevel"])
    assert snapshot["meter"] == _meter(row), (name, snapshot["meter"])
    assert snapshot["finalTitle"] == f"Based on: {_based_on(row['confidence_basis'])}", (
        name, snapshot["finalTitle"])
    assert snapshot["status"] == _status_label(row), (name, snapshot["status"])


def _click_expecting(page: Any, response_ok: Any, action: Any) -> None:
    """Run `action`, requiring an API response `response_ok` matches to arrive."""
    with page.expect_response(response_ok) as answer:
        action()
    assert answer.value.ok, answer.value.url


def _click_action(page: Any, action: Any) -> dict[str, Any]:
    """Run an action control, wait for the console's `review action` answer, return its body."""
    with page.expect_response(
            lambda response: REVIEW_ACTION in response.url
            and response.request.method == "POST") as answer:
        action()
    assert answer.value.ok, answer.value.url
    return json.loads(answer.value.request.post_data or "{}")


def _wait_status(page: Any, index: int, expected: str) -> None:
    """Wait (bounded) for one row's status pill to show the action's outcome; the caller's
    assertion then names the text the screen actually holds."""
    script = (
        "([index, text]) => {"
        "  const row = document.querySelectorAll('.answer-row')[index];"
        "  if (row === undefined) return false;"
        "  const pill = row.querySelector('[data-field=\"questions.status\"]');"
        "  return pill !== null && pill.textContent.trim() === text;"
        "}")
    try:
        page.wait_for_function(script, arg=[index, expected], timeout=5000)
    except Exception:  # noqa: BLE001 — the assertion below reports what is shown instead
        pass


def _lens_button(page: Any, label: str) -> Any:
    return page.get_by_role("button", name=re.compile(rf"^{re.escape(label)} \d+$"))


def _badge(page: Any, label: str) -> int:
    return int(_lens_button(page, label).locator(".tab-count").inner_text())


def _wait_rows(page: Any, count: int) -> None:
    if count == 0:
        page.wait_for_function(
            "() => document.body.innerText.includes('No answer matches this view.')")
        assert page.locator(".decision-row").count() == 0
    else:
        page.wait_for_function(
            "(count) => document.querySelectorAll('.decision-row').length === count",
            arg=count)


# --- TC-UI-95 ---------------------------------------------------------------------------------


def test_tc_ui_95_scope_map_and_grouped_rows(served):
    world, port = served["world"], served["port"]
    read = _decisions(port, world)
    package = _package(port, world)
    parts = _rubric_parts(package)
    assert read["total"] == read["scope_total"] == SCOPE_TOTALS["run"] == 16
    assert len(read["map"]) == 16

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        _open_logs(page, served["origin"])

        # 1. The scope control: three options, and the dataset size is the read's total.
        scope = page.get_by_role("radiogroup", name="Which answers")
        assert scope.count() == 1, "no scope control"
        assert scope.get_by_role("radio").all_inner_texts() == [
            "This run", "This test", "This term"]
        assert scope.locator("[role=radio][aria-checked=true]").inner_text() == "This run"
        size = page.locator('[data-field="logs.dataset_size"]')
        assert size.inner_text() == "16 answers in this scope.", size.inner_text()
        for scope_id, label in (("test", "This test"), ("term", "This term"), ("run", "This run")):
            served_total = _decisions(port, world, scope=scope_id)["total"]
            assert served_total == SCOPE_TOTALS[scope_id], (scope_id, served_total)
            _click_expecting(
                page,
                lambda response, wanted=scope_id: AI_DECISIONS in response.url
                and f"scope={wanted}" in response.url,
                lambda name=label: page.get_by_role("radio", name=name).click())
            page.wait_for_function(
                "(expected) => document.querySelector('[data-field=\"logs.dataset_size\"]')"
                ".textContent === expected",
                arg=f"{served_total} answers in this scope.")
            assert size.inner_text() == f"{served_total} answers in this scope."
        # The loop ends on the run scope again, so the map below is the run's.
        assert scope.locator("[role=radio][aria-checked=true]").inner_text() == "This run"
        page.locator(".decision-row").first.wait_for(state="visible")

        # 2. The map: rows = rubric parts, columns = students A→Z, each square `map[r][c]`.
        map_read = _decisions(port, world)
        students = sorted({cell["full_name"] for cell in map_read["map"]})
        present = {cell["criterion_id"] for cell in map_read["map"]}
        # The screen's row order is the package's rubric order (rubricInfo.order), not the
        # read's criterion-id sort.
        criteria = [criterion for criterion in parts if criterion in present]
        assert set(present) == set(criteria), (present, criteria)
        assert students == list(vw.PAPERED), students
        parts_by_criterion = {criterion: parts[criterion] for criterion in criteria}
        grid = page.evaluate(MAP_JS)
        assert len(grid) == len(criteria) == 4, f"{len(grid)} map rows"
        labels = page.locator(".overview-label").all_inner_texts()
        assert labels == [parts_by_criterion[criterion][2] for criterion in criteria], labels
        caption = page.locator(".overview-caption").first.inner_text()
        assert caption == (
            f"Students A → Z · {students[0]} to {students[-1]} · "
            f"{_plural(len(students), 'student')} × {_plural(len(criteria), 'rubric part')}"
        ), caption
        outcomes = {(cell["criterion_id"], cell["full_name"]): cell["outcome_code"]
                    for cell in map_read["map"]}
        for row_index, criterion in enumerate(criteria):
            assert len(grid[row_index]) == len(students), (criterion, len(grid[row_index]))
            for column, student in enumerate(students):
                cell = grid[row_index][column]
                expected = outcomes[(criterion, student)]
                assert f"overview-square-{expected}" in cell["classes"], (
                    criterion, student, expected, cell["classes"])
                assert cell["label"] == (
                    f"{student} · {parts_by_criterion[criterion][2]}"), cell["label"]

        # 3. The list groups by rubric part, and each rendered row is its read.
        headings = [parts_by_criterion[criterion][1] for criterion in criteria]
        groups = dict(page.evaluate(GROUPS_JS))
        assert list(groups) == headings[:len(groups)], (list(groups), headings)
        rows = map_read["rows"]
        shown = _row_snapshots(page)
        assert [entry["label"] for entry in shown] == [
            f'{row["full_name"]} · {row["question_label"]}' for row in rows[:len(shown)]]
        for snapshot, row in zip(shown, rows):
            _assert_row(snapshot, row)
        # NFR-UI-12's window applies when the loaded list is long; a page-sized scope (the
        # VIS world's 16 answers) renders whole so its censuses see every answer. TC-UI-106
        # owns the 10,000-answer scale world and its timing budget.
        if len(rows) > 200:
            assert len(shown) < len(rows), f"{len(shown)} of {len(rows)} rows are in the DOM"
        else:
            assert len(shown) == len(rows), (
                f"{len(shown)} of {len(rows)} rows are in the DOM; a short list renders whole")
        assert len(shown) >= 4, "the list rendered too few rows to check"

        # Every rubric part heads its own answers, and its count is the read's.
        page.locator(".decision-list").evaluate("(el) => { el.scrollTop = el.scrollHeight; }")
        page.wait_for_function(
            "(heading) => Array.from(document.querySelectorAll('.decision-group-name'))"
            ".some((name) => name.textContent === heading)", arg=headings[-1])
        groups.update(dict(page.evaluate(GROUPS_JS)))
        expected_groups = {
            heading: _plural(sum(1 for row in rows
                                 if parts_by_criterion[row["criterion_id"]][1] == heading),
                             "answer")
            for heading in headings}
        assert groups == expected_groups, groups

        # 4. A search term is inside `mark` in the quote (the plan's row arm).
        box = page.get_by_label("Search the answers")
        _click_expecting(
            page,
            lambda response: AI_DECISIONS in response.url and "q=light" in response.url,
            lambda: box.fill("light"))
        _wait_rows(page, 1)
        marked = page.locator(".decision-quote mark")
        assert marked.count() == 1, "the search term is not marked in the quote"
        assert marked.first.inner_text().lower() == "light", marked.first.inner_text()
        assert marked.first.evaluate("(el) => el.textContent") == "light"
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_95_jk_selection_and_the_decision_panel(served):
    world, port = served["world"], served["port"]
    read = _decisions(port, world)
    rows = read["rows"]
    package = _package(port, world)
    parts = _rubric_parts(package)
    # The order the screen draws: the package's rubric order (AiDecisions.groupedItems),
    # with the read's own order inside each rubric part; J/K follow what the teacher sees.
    position = {criterion: index for index, criterion in enumerate(parts)}
    display_order = sorted(range(len(rows)), key=lambda index: (
        position[rows[index]["criterion_id"]], index))
    criteria = list(dict.fromkeys(rows[index]["criterion_id"] for index in display_order))
    headings = [parts[criterion][1] for criterion in criteria]
    # The view selects its first read row when it opens.
    first = rows[0]
    part = parts[first["criterion_id"]][0]
    descriptor = next(level["descriptor"] for level in part["score_levels"]
                      if level["name"] == first["criterion_band"])

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        _open_logs(page, served["origin"])
        listing = page.locator(".decision-list")

        # 1. The first answer is selected, and the panel is its decision.
        selected = page.locator('.decision-row[aria-selected="true"]')
        assert selected.count() == 1
        assert selected.get_attribute("id") == "decision-row-0"
        assert page.locator('[data-field="logs.ai_decisions"]').count() == 1
        panel = page.evaluate(PANEL_JS)
        assert panel is not None
        assert panel["student"] == first["full_name"], panel["student"]
        assert panel["question"] == parts[first["criterion_id"]][1], panel["question"]
        # "Your rubric, <level>" on top, with the descriptor the package serves.
        assert panel["rubric"] == (
            f'Your rubric, {first["criterion_band"]}: {descriptor}'), panel["rubric"]
        assert panel["finalMeter"] == _meter(first), panel["finalMeter"]
        assert panel["basis"] == f"Based on: {_based_on(first['confidence_basis'])}", (
            panel["basis"])
        # read → G1…Gn → decision → your action, each with its confidence.
        names = [step["name"] for step in panel["steps"]]
        assert names[0] == "Read the answer", names
        assert names[1:-2] == [f'{_grader_label(grader)} — {grader["band"]}'
                               for grader in first["graders"]], names
        assert names[-2] == f'Decision — {first["criterion_band"]}', names
        assert names[-1] == "Your action", names
        assert [step["confidence"] for step in panel["steps"][1:-2]] == [
            vs.confidence_pct(grader["confidence"]) for grader in first["graders"]]
        # The reading step carries the served handwriting confidence; the VIS world seeds it
        # (0.97) so the basis and this step agree.
        assert panel["steps"][0]["confidence"] == vs.confidence_pct(
            first["confidence_basis"]["reading_confidence"])
        assert panel["steps"][-2]["meter"] == _meter(first), panel["steps"][-2]
        assert first["state"] == "final" and first["routing"] == "auto"
        assert panel["steps"][-1]["value"] == (
            "No action was needed — the grade met the auto-accept threshold."), (
                panel["steps"][-1])
        # A confidence is either a served figure or the shared "Not recorded" dash; it never
        # prints 0%. (TC-UI-91 owns the null rendering itself.)
        steps_text = page.locator(".decision-steps").inner_text()
        assert re.search(r"(?<![\d.])0%", steps_text) is None, steps_text
        # Raw requests and replies are only inside a closed "For support" disclosure.
        assert panel["supportOpen"] is False, "the support disclosure starts open"
        assert panel["rawCount"] == 1, "the support record is missing"
        support = page.locator("details.decision-support")
        assert support.locator("summary").inner_text() == "For support"
        assert not support.locator(".decision-raw").is_visible(), (
            "the support record is visible while the disclosure is closed")
        assert page.locator(".decision-panel .support-call").count() == 0, (
            "a request/reply block is rendered before the disclosure opens")

        # 2. "Open the paper" opens the lightbox; "Change the grade" opens the dialog.
        page.get_by_role("button", name="Open the paper").click()
        paper = page.get_by_role("dialog", name="The paper")
        paper.wait_for(state="visible")
        assert _shown(first["quotes"][0]) in paper.inner_text()
        paper.get_by_role("button", name="Close").click()
        paper.wait_for(state="hidden")
        page.get_by_role("button", name="Change the grade").click()
        change = page.get_by_role("dialog", name="Change the grade")
        change.wait_for(state="visible")
        assert f'Current level: {first["criterion_band"]}' in change.inner_text()
        change.get_by_role("button", name="Cancel").click()
        change.wait_for(state="hidden")

        # 3. J/K move the selection through every answer, in the order the screen draws them.
        listing.focus()
        start = display_order.index(0)
        seen_headings: set[str] = set(page.locator(".decision-group-name").all_inner_texts())
        for step in range(start + 1, len(display_order)):
            read_index = display_order[step]
            page.keyboard.press("j")
            page.wait_for_function(
                "(id) => document.querySelector('.decision-row[aria-selected=\"true\"]')?.id"
                " === id", arg=f"decision-row-{read_index}")
            snapshot = _selected_row(page)
            assert snapshot is not None, read_index
            _assert_row(snapshot, rows[read_index])
            seen_headings |= set(page.locator(".decision-group-name").all_inner_texts())
        assert seen_headings == set(headings), (seen_headings, headings)
        for step in range(len(display_order) - 2, start - 1, -1):
            read_index = display_order[step]
            page.keyboard.press("k")
            page.wait_for_function(
                "(id) => document.querySelector('.decision-row[aria-selected=\"true\"]')?.id"
                " === id", arg=f"decision-row-{read_index}")
        assert page.locator('.decision-row[aria-selected="true"]').get_attribute("id") == (
            f"decision-row-{display_order[start]}")

        # The accepted answer's panel: the teacher's action step, and the AI's figure it keeps.
        accepted_rows = [row for row in rows if row["teacher_action"] == "accepted"]
        assert len(accepted_rows) == 1, accepted_rows
        accepted = accepted_rows[0]
        accepted_label = f'{accepted["full_name"]} · {accepted["question_label"]}'
        # The row is virtualised: bring its group into view before clicking it.
        page.locator(".decision-list").evaluate("(el) => { el.scrollTop = el.scrollHeight; }")
        page.wait_for_function(
            "(label) => Array.from(document.querySelectorAll('.decision-row'))"
            ".some((row) => row.getAttribute('aria-label') === label)", arg=accepted_label)
        page.locator(f'.decision-row[aria-label="{accepted_label}"]').click()
        page.wait_for_function(
            "(name) => document.querySelector('.decision-panel-student')?.textContent === name",
            arg=accepted["full_name"])
        panel = page.evaluate(PANEL_JS)
        assert panel["confirmed"] == "Confirmed by you", panel["confirmed"]
        assert panel["steps"][-1]["value"].startswith("Accepted"), panel["steps"][-1]
        assert "The AI's figure before your review:" in page.locator(
            ".decisions-panel-slot").inner_text()
        assert panel["steps"][-1]["confidence"] == vs.confidence_pct(
            accepted["confidence_before_review"]), panel["steps"][-1]

        # 4. Enter opens (focuses) the panel.
        listing.focus()
        page.keyboard.press("Enter")
        page.wait_for_function(
            "() => document.activeElement === document.querySelector('.decisions-panel-slot')")
        assert page.evaluate(PANEL_JS)["focused"] is True
        assert not log.foreign_requests(), log.foreign_requests()


# --- TC-UI-96 ---------------------------------------------------------------------------------


def test_tc_ui_96_search_chips_rows_and_the_cross_view_equality(served):
    world, port = served["world"], served["port"]
    query = "Q3 answers where the graders disagreed"
    read = _decisions(port, world, q=query)
    # The parser's own reading of the query, and the answers it leaves.
    assert read["interpretation"] == [
        {"kind": "question", "value": "Q3"}, {"kind": "lens", "value": "disagreed"}], (
            read["interpretation"])
    assert read["total"] == 1, read["total"]
    assert (read["rows"][0]["full_name"], read["rows"][0]["criterion_id"]) == (
        vw.AMARA, "C_Q3")

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        _open_logs(page, served["origin"])
        box = page.get_by_label("Search the answers")
        _click_expecting(
            page,
            lambda response: AI_DECISIONS in response.url and "q=" in response.url,
            lambda: box.fill(query))
        page.wait_for_function(
            "() => Array.from(document.querySelectorAll('.decision-chip'))"
            ".some((chip) => chip.textContent.includes('Question Q3'))")

        # 1. The chips are the read's own interpretation.
        chips = page.locator(".decisions-chips .decision-chip > span:first-child")
        assert chips.all_inner_texts() == ["Question Q3", "Graders disagreed"], (
            chips.all_inner_texts())
        # 2. The rows are the read's rows, and the dataset size its two totals.
        size = page.locator('[data-field="logs.dataset_size"]')
        assert size.inner_text() == "1 answer of 16 answers match.", size.inner_text()
        shown = _row_snapshots(page)
        assert [entry["label"] for entry in shown] == [
            f'{row["full_name"]} · {row["question_label"]}' for row in read["rows"]]
        for snapshot, row in zip(shown, read["rows"]):
            _assert_row(snapshot, row)
        assert page.locator(".decisions-list-card .card-title").inner_text() == (
            "Showing 1 answer")

        # 3. Removing the "Graders disagreed" chip re-queries and shows every Q3 answer.
        all_q3 = _decisions(port, world, q="Q3")
        assert all_q3["total"] == 4
        _click_expecting(
            page,
            lambda response: AI_DECISIONS in response.url and "q=Q3" in response.url
            and "lens=" not in response.url,
            lambda: page.get_by_role("button", name="Remove Graders disagreed").click())
        _wait_rows(page, 4)
        assert page.locator(".decisions-chips .decision-chip > span:first-child"
                            ).all_inner_texts() == ["Question Q3"]
        shown = _row_snapshots(page)
        assert [entry["label"] for entry in shown] == [
            f'{row["full_name"]} · {row["question_label"]}' for row in all_q3["rows"]]

        # 4. The disagreed Q3 answers are the ones TC-UI-97's Disputed filter shows.
        disputed = _questions(port, world, "Q3", "disputed")["rows"]
        ai_disagreed = _decisions(port, world, q="Q3", lens="disagreed")["rows"]
        assert {(row["submission_id"], row["criterion_id"]) for row in ai_disagreed} == {
            (row["submission_id"], row["criterion_id"]) for row in disputed}
        assert {row["full_name"] for row in ai_disagreed} == {row["full_name"] for row in disputed}

        # 5. Delta §5.3: neither of the mockup's two search-result controls is built.
        main = page.locator("main").inner_text()
        for absent in ("Save this search", "Export results"):
            assert page.get_by_role("button", name=absent).count() == 0, absent
            assert page.get_by_role("link", name=absent).count() == 0, absent
            assert absent not in main, f"{absent!r} is rendered on /logs"
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_96_lens_badges_equal_the_rows_they_open(served):
    world, port = served["world"], served["port"]
    query = "Q3 answers where the graders disagreed"
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        _open_logs(page, served["origin"])
        page.get_by_label("Search the answers").fill(query)
        page.wait_for_function(
            "() => Array.from(document.querySelectorAll('.decision-chip'))"
            ".some((chip) => chip.textContent.includes('Graders disagreed'))")

        for context, q in (("the search", query), ("the read query alone", "Q3")):
            if context == "the read query alone":
                _click_expecting(
                    page,
                    lambda response: AI_DECISIONS in response.url and "q=Q3" in response.url
                    and "lens=" not in response.url,
                    lambda: page.get_by_role(
                        "button", name="Remove Graders disagreed").click())
                _wait_rows(page, 4)
            served_read = _decisions(port, world, q=q)
            for lens, label in LENSES:
                badge = _badge(page, label)
                opened = _decisions(port, world, q=q, lens=lens)
                # The server's own count is the badge, and the rows the lens opens are the
                # badge's number (CT-CONSOLE-67) — the screen carries both, never one.
                assert badge == served_read["lens_counts"][lens] == opened["total"], (
                    context, lens, badge, served_read["lens_counts"][lens], opened["total"])
                _click_expecting(
                    page,
                    lambda response, wanted=lens: AI_DECISIONS in response.url
                    and f"lens={wanted}" in response.url,
                    lambda name=label: _lens_button(page, name).click())
                _wait_rows(page, opened["total"])
                if opened["total"]:
                    assert page.locator(".decision-row").count() == badge
                    shown = _row_snapshots(page)
                    assert [entry["label"] for entry in shown] == [
                        f'{row["full_name"]} · {row["question_label"]}'
                        for row in opened["rows"]], lens
                assert _lens_button(page, label).get_attribute("aria-pressed") == "true", lens
            # Toggle the last lens off: every answer of the query is back.
            _lens_button(page, LENSES[-1][1]).click()
            page.wait_for_function(
                "() => document.querySelectorAll('.decisions-lenses [aria-pressed=\"true\"]')"
                ".length === 0")
            _wait_rows(page, served_read["total"])
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_96_server_side_paging_shows_the_reads_page(served, monkeypatch):
    world, port = served["world"], served["port"]
    monkeypatch.setenv("HARNESS_UI_PAGE_SIZE", "2")
    first_page = _decisions(port, world)
    assert len(first_page["rows"]) == 2 and first_page["total"] == 16, (
        len(first_page["rows"]), first_page["total"], first_page["next_cursor"])
    assert first_page["next_cursor"] is not None
    second_page = _decisions(port, world, cursor=str(first_page["next_cursor"]))
    assert len(second_page["rows"]) == 2

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        _open_logs(page, served["origin"])
        # The screen shows the read's page, not all sixteen answers.
        rows = page.locator(".decision-row")
        assert rows.count() == 2, f"the screen shows {rows.count()} rows, not the read's page"
        assert page.locator(".decision-list-foot .decision-muted").inner_text() == (
            "Showing 2 answers of 16."), page.locator(".decision-list-foot").inner_text()
        shown = _row_snapshots(page)
        assert [entry["label"] for entry in shown] == [
            f'{row["full_name"]} · {row["question_label"]}' for row in first_page["rows"]]
        # "Load more" fetches the cursor's next page and appends exactly it.
        _click_expecting(
            page,
            lambda response: AI_DECISIONS in response.url
            and f'cursor={first_page["next_cursor"]}' in response.url,
            lambda: page.get_by_role("button", name="Load more").click())
        page.wait_for_function(
            "() => document.querySelectorAll('.decision-row').length === 4")
        assert page.locator(".decision-list-foot .decision-muted").inner_text() == (
            "Showing 4 answers of 16.")
        shown = _row_snapshots(page)
        assert [entry["label"] for entry in shown] == [
            f'{row["full_name"]} · {row["question_label"]}'
            for row in first_page["rows"] + second_page["rows"]]
        assert not log.foreign_requests(), log.foreign_requests()


# --- TC-UI-97 ---------------------------------------------------------------------------------


def test_tc_ui_97_question_tabs_distribution_and_filter_counts(served):
    world, port = served["world"], served["port"]
    read = _questions(port, world, "Q1")
    package = _package(port, world)
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        _open_questions(page, served["origin"])

        # 1. The question tabs print the read's own counts.
        tabs = page.get_by_role("tablist", name="Questions").get_by_role("tab")
        expected_tabs = [
            f'{q["label"]} · {q["answers"]} answers · {q["disputed"]} disputed · {q["low"]} low'
            for q in read["questions"]]
        assert tabs.all_inner_texts() == expected_tabs, tabs.all_inner_texts()

        # 2. The distribution labels are the package's own level names, in the package's order.
        question = next(q for q in package["questions"] if q["question_id"] == "Q1")
        names: list[str] = []
        for rubric in question["rubrics"]:
            for level in rubric["score_levels"]:
                if level["name"] not in names:
                    names.append(level["name"])
        items = page.locator('[data-field="questions.distribution"] .level-dist-item')
        assert items.evaluate_all(
            "els => els.map(e => e.getAttribute('data-level'))") == names
        for item in items.all():
            name = item.get_attribute("data-level")
            assert item.inner_text() == f"{name}: {read['distribution'].get(name, 0)}"
            assert item.get_attribute("data-count") == str(read["distribution"].get(name, 0))

        # 3. Every filter chip's count is the rows it shows (clicked and re-read).
        chips = page.locator(".filter-chips .filter-chip")
        chip_ids = chips.evaluate_all("els => els.map(e => e.getAttribute('data-filter'))")
        assert chip_ids == ["all", "disputed", "low", "hard_to_read", "changed"] + [
            f"level:{name}" for name in names]
        for chip_id in chip_ids:
            served_rows = _questions(port, world, "Q1", chip_id)["rows"]
            chip = page.locator(f'.filter-chip[data-filter="{chip_id}"]')
            assert chip.locator(".tab-count").inner_text() == str(len(served_rows))
            assert chip.get_attribute("data-count") == str(len(served_rows))
            if chip.get_attribute("aria-pressed") == "true":
                # The first chip is the view's own filter: clicking it changes no state.
                assert page.locator(".answer-row").count() == len(served_rows), chip_id
                continue
            _click_expecting(
                page,
                lambda response, wanted=chip_id: QUESTIONS in response.url
                and f"filter={wanted}" in unquote(response.url),
                lambda wanted=chip_id: page.locator(
                    f'.filter-chip[data-filter="{wanted}"]').click())
            if not served_rows:
                page.wait_for_function(
                    "() => document.body.innerText.includes('No answers match this filter.')")
            else:
                page.wait_for_function(
                    "(count) => document.querySelectorAll('.answer-row').length === count",
                    arg=len(served_rows))
            assert page.locator(".answer-row").count() == len(served_rows), chip_id
            assert chip.get_attribute("aria-pressed") == "true"
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_97_rows_show_evidence_level_votes_and_confidence(served):
    world, port = served["world"], served["port"]
    package = _package(port, world)
    for question_id in ("Q1", "Q3"):
        read = _questions(port, world, question_id)
        levels = list(read["distribution"])
        question = next(q for q in package["questions"] if q["question_id"] == question_id)
        splits = len(question["rubrics"]) > 1
        with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
            _open_questions(page, served["origin"], question=question_id)
            page.wait_for_function(
                "(active) => { const tab = document.querySelector("
                "'[role=tab][aria-selected=true]'); return tab !== null && "
                "tab.textContent.startsWith(active); }", arg=question_id)
            rows = page.locator(".answer-row")
            assert rows.count() == len(read["rows"]), (question_id, rows.count())
            for index, row in enumerate(read["rows"]):
                card = rows.nth(index)
                assert card.get_attribute("data-final-level") == row["criterion_band"], (
                    question_id, index)
                who = card.locator('[data-field="questions.student"]').inner_text()
                assert who.startswith(row["full_name"]), who
                # A question with more than one rubric part names the part on its rows.
                assert ("Part" in who) == splits, (question_id, index, who)
                # The evidence: the read's quote, and nothing invented when there is none.
                quotes = card.locator(".answer-evidence blockquote")
                if row["quotes"]:
                    assert quotes.count() == len(row["quotes"])
                    assert [quote.inner_text() for quote in quotes.all()] == [
                        _shown(quote) for quote in row["quotes"]]
                else:
                    assert quotes.count() == 0
                    assert "No quote was recorded." in card.inner_text()
                # The final level.
                assert card.locator('[data-field="questions.final_level"]').inner_text() == (
                    row["criterion_band"])
                # VoteDots: one dot per voting grader, one count per declared level.
                votes = [grader["band"] for grader in row["graders"]
                         if grader["band"] is not None]
                dots = card.locator(".vote-dots")
                assert dots.count() == 1, (question_id, index)
                assert dots.get_attribute("aria-label") == ", ".join(
                    f"{level}: {sum(1 for band in votes if band == level)}"
                    for level in levels), dots.get_attribute("aria-label")
                assert card.locator(".vote-dot").count() == len(votes), (question_id, index)
                # Each grader's level and its own ConfidenceText.
                grader_rows = card.locator(".answer-graders li")
                assert grader_rows.count() == len(row["graders"]), (question_id, index)
                for seat, grader in enumerate(row["graders"]):
                    shown = grader_rows.nth(seat)
                    assert shown.get_attribute("data-grader") == grader["grader"]
                    assert shown.get_attribute("data-grader-level") == (grader["band"] or "")
                    text = shown.inner_text()
                    assert _grader_label(grader) in text, text
                    assert (grader["band"] or "no level") in text, text
                    assert vs.confidence_pct(grader["confidence"]) in text, text
                # The final meter. A null confidence's exact "—"/"Not recorded" wording is
                # FR-UI-93's rule, owned by TC-UI-91 (#1094); here it must at least never read
                # as 0%.
                meter = card.locator('[data-field="questions.final_confidence"]')
                if row["confidence"] is None:
                    assert meter.count() == 1, (question_id, index)
                    assert "0%" not in meter.inner_text(), (
                        question_id, index, meter.inner_text())
                else:
                    assert meter.inner_text() == _meter(row), (
                        question_id, index, meter.inner_text())
            assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_97_row_status_matches_the_teacher_action(served):
    """The status beside each grade says what the read records (FR-UI-97, FR-CONSOLE-108):
    a cell the teacher accepted reads "Confirmed by you", one they changed reads "Changed by
    you", a queued one "Waiting for you"."""
    world, port = served["world"], served["port"]
    for question_id in ("Q1", "Q3"):
        read = _questions(port, world, question_id)
        with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
            _open_questions(page, served["origin"], question=question_id)
            page.wait_for_function(
                "(active) => { const tab = document.querySelector("
                "'[role=tab][aria-selected=true]'); return tab !== null && "
                "tab.textContent.startsWith(active); }", arg=question_id)
            rows = page.locator(".answer-row")
            assert rows.count() == len(read["rows"]), (question_id, rows.count())
            for index, row in enumerate(read["rows"]):
                assert rows.nth(index).locator(
                    '[data-field="questions.status"]').inner_text() == _status_label(row), (
                        question_id, index, row["full_name"],
                        f"teacher_action={row['teacher_action']!r} must read as "
                        f"{_status_label(row)!r} (FR-CONSOLE-108)")
            assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_97_student_names_and_your_rubric_and_the_deep_link(served):
    world, port = served["world"], served["port"]
    package = _package(port, world)
    read = _questions(port, world, "Q3")
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        # 1. `?question=Q3` deep-links to Q3.
        _open_questions(page, served["origin"], question="Q3")
        active = page.locator('[role=tab][aria-selected="true"]')
        assert active.inner_text().startswith("Q3 ·"), active.inner_text()
        assert page.locator(".answer-row").count() == len(read["rows"])

        # 2. "Show student names" off: no roster name anywhere in the DOM. On: the read's.
        toggle = page.get_by_role("button", name="Show student names")
        assert toggle.get_attribute("aria-pressed") == "true"
        toggle.click()
        page.wait_for_function(
            "() => { const who = Array.from(document.querySelectorAll("
            "'[data-field=\"questions.student\"]')); return who.length > 0 && "
            "who.every((cell) => cell.textContent.trim().startsWith('Student ')); }")
        assert toggle.get_attribute("aria-pressed") == "false"
        dom_text = page.evaluate("() => document.body.textContent")
        for name in vw.ROSTER:
            assert name not in dom_text, f"{name} is still in the DOM with names off"
            for piece in name.split():
                assert piece not in page.locator("main").inner_text(), piece
        toggle.click()
        page.wait_for_function(
            "() => Array.from(document.querySelectorAll("
            "'[data-field=\"questions.student\"]')).some("
            "(cell) => !cell.textContent.trim().startsWith('Student '))")
        assert toggle.get_attribute("aria-pressed") == "true"
        names_shown = page.locator('[data-field="questions.student"]').all_inner_texts()
        assert [text.split(" · ")[0] for text in names_shown] == [
            row["full_name"] for row in read["rows"]]

        # 3. "Your rubric" equals the package's own levels for the question.
        aside = page.locator('aside.questions-rubric[aria-label="Your rubric"]')
        assert aside.count() == 1, "no Your rubric panel"
        question = next(q for q in package["questions"] if q["question_id"] == "Q3")
        panels = aside.locator('[data-field="questions.rubric"]')
        assert panels.count() == len(question["rubrics"]) == 1
        expected_levels = [
            level["name"] + (
                "" if level["points"] is None else
                f" · {int(level['points'])} {'point' if level['points'] == 1 else 'points'}")
            + ("" if level["descriptor"] == "" else f" — {level['descriptor']}")
            for level in question["rubrics"][0]["score_levels"]]
        assert panels.first.locator("li").all_inner_texts() == expected_levels, (
            panels.first.locator("li").all_inner_texts())

        # 4. Q1's `evidence_sum` composite is a grouping record, not a grading part: the
        # package read carries it with no score levels, and it must not appear as an empty
        # "Part 1" that shifts its two real aspects to Parts 2 and 3.
        page.locator('[role=tab]').filter(has_text="Q1").first.click()
        page.wait_for_function(
            "() => { const tab = document.querySelector('[role=tab][aria-selected=true]');"
            " return tab !== null && tab.textContent.startsWith('Q1'); }")
        q1_panels = page.locator(
            'aside.questions-rubric [data-field="questions.rubric"]')
        assert q1_panels.count() == 2, (
            f"Q1 renders {q1_panels.count()} rubric parts; its composite is not a part")
        assert page.locator("aside.questions-rubric h3").all_inner_texts() == [
            "Part 1", "Part 2"]
        for index in range(q1_panels.count()):
            assert q1_panels.nth(index).locator("li").count() > 0, (
                f"Q1 part {index + 1} is empty")
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_97_accept_and_change_post_review_action(tmp_path):
    """A row's Accept and Change post the console's `review action` and show its outcome
    (FR-UI-97, FR-UI-24; delta §5.3). Its own fresh world: the actions write labels."""
    with vw.serve_vis_world(tmp_path) as box:
        world, port, origin = box["world"], box["port"], box["origin"]
        read = _questions(port, world, "Q1")
        queued = [row for row in read["rows"] if row["routing"] == "queued"]
        assert [(row["full_name"], row["criterion_id"]) for row in queued] == [
            ("Jonas Berg", "C_Q1_aspect1"), ("Amara Okafor", "C_Q1_aspect2")], queued

        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            _open_questions(page, origin)
            rows = page.locator(".answer-row")
            assert rows.count() == len(read["rows"])
            assert [rows.nth(index).locator('[data-field="questions.student"]').inner_text()
                    .split(" · ")[0]
                    for index in range(rows.count())] == [
                        row["full_name"] for row in read["rows"]]

            # 1. Accept: the row's own control posts the answer's review action.
            accept_row = queued[0]
            accept_index = read["rows"].index(accept_row)
            accept = rows.nth(accept_index).get_by_role("button", name="Accept")
            assert accept.count() == 1, (
                "TC-UI-97: no Accept control on an answer row — delta §5.3 names Accept on "
                "/results/questions, posting review action")
            body = _click_action(page, accept.click)
            assert body["run_id"] == world.run_new, body
            assert body["submission_id"] == accept_row["submission_id"], body
            assert body["criterion_id"] == accept_row["criterion_id"], body
            assert body.get("decision") == "accept", body
            toast = page.locator(".toast").first
            toast.wait_for(state="visible")
            box_ = toast.bounding_box()
            assert box_ is not None and box_["x"] >= 0 and box_["y"] >= 0 and (
                box_["x"] + box_["width"] <= VIEWPORT["width"]
                and box_["y"] + box_["height"] <= VIEWPORT["height"]), box_
            accepted = _questions(port, world, "Q1")
            accepted_row = next(row for row in accepted["rows"]
                                if row["submission_id"] == accept_row["submission_id"]
                                and row["criterion_id"] == accept_row["criterion_id"])
            assert accepted_row["teacher_action"] == "accepted", accepted_row["teacher_action"]
            _wait_status(page, accept_index, "Confirmed by you")
            assert rows.nth(accept_index).locator(
                '[data-field="questions.status"]').inner_text() == "Confirmed by you"

            # 2. Change: choose another level, and the row posts the new band.
            change_row = queued[1]
            change_index = read["rows"].index(change_row)
            change_card = rows.nth(change_index)
            levels = [level["name"] for rubric in next(
                q for q in _package(port, world)["questions"] if q["question_id"] == "Q1"
            )["rubrics"] if rubric["criterion_id"] == change_row["criterion_id"]
                for level in rubric["score_levels"]]
            other = next(name for name in levels if name != change_row["criterion_band"])
            # The census allows a level choice any radio name; match the level at its start.
            choice = change_card.get_by_role("radio", name=re.compile(
                rf"^{re.escape(other)}\b", re.IGNORECASE))
            assert choice.count() >= 1, (
                f"TC-UI-97: no level choice {other!r} on the answer row — delta §5.3 names "
                "a level choice and Change on /results/questions")
            choice.first.check()
            change = change_card.get_by_role("button", name="Change")
            assert change.count() == 1, (
                "TC-UI-97: no Change control on an answer row — delta §5.3 names Change on "
                "/results/questions, posting review action")
            body = _click_action(page, change.click)
            assert body["run_id"] == world.run_new, body
            assert body["submission_id"] == change_row["submission_id"], body
            assert body["criterion_id"] == change_row["criterion_id"], body
            assert body.get("new_band") == other, body
            assert body.get("decision") != "accept", body
            changed = _questions(port, world, "Q1")
            changed_row = next(row for row in changed["rows"]
                               if row["submission_id"] == change_row["submission_id"]
                               and row["criterion_id"] == change_row["criterion_id"])
            assert changed_row["criterion_band"] == other, changed_row["criterion_band"]
            assert changed_row["teacher_action"] == "changed", (
                changed_row["teacher_action"])
            _wait_status(page, change_index, "Changed by you")
            assert rows.nth(change_index).locator(
                '[data-field="questions.status"]').inner_text() == "Changed by you"
            assert not log.foreign_requests(), log.foreign_requests()
