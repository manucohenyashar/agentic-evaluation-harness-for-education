"""TC-E2E-23 — the recorded walk on the rebuilt console (`console_visual_test_plan.md`
§3.15; delta §8; FR-UI-98, FR-UI-99, FR-UI-76…92, FR-UI-93).

The delta's live teacher walk, driven with **no network** and the fixture seam as the only
model boundary. The walk is one teacher's day in delta §8's order: a fresh console (row 0),
a class (row 1), the test (row 2A and its review 2A′, or the import variant 2B), Test &
rubrics (row 3), the papers (row 4), the run (row 5), the blind sample (row 6), Results
(row 7), one student (7a), the review queue (7b), Grades by question (7c), AI decisions
(7d), "How was this graded?" (7e) and the downloads (row 8).

**The worlds.** Two, because no single store can be both "nothing set up yet" and "a run
finished":
* a **fresh console** (an empty store behind a real ``serve_console`` on a loopback port)
  carries row 0 and, on the author route, rows 2A/2A′/3 (on the import route, rows 2B/3) —
  so row 0 really is "None yet", the review really publishes version 1, and the import
  really writes the card it asserts;
* the **pipeline world** (`tests/support/eng7_console.py`) carries the rest. It builds the
  shipped ENG7 test from its spec, enrols the four sample students, reads the four sheets
  through the real intake and drives the real run to completion — the plan's "produced by
  the pipeline itself". Row 1 makes a second class through the SPA on that console, so the
  class screen and the context header are exercised too.

**The walk's one order adaptation**, forced by the screen's own hold-back rule: the review
action (7b) runs before the blind view (6), and the settled cell is read after the sample is
finished. While the draw is open the student pages hold the drawn cells back, so the actions
must be taken first and the "Confirmed by you" read once `blind-sample finish` closes the
draw and opens the You / The system comparison.

**Zero egress.** The pipeline world's provider seam is the deterministic stand-in
(`eng7_sample.FakeOpenRouter`: the shipped page transcripts and low-confidence judges); the
fresh console's is the same stand-in. Nothing resolves a real endpoint, and every browser
session asserts its request log carries no foreign origin (`spa.SpaLog.foreign_requests`).

**Disclosed plan-versus-fixture gaps**, stated rather than hidden:

* The plan names "the existing ENG7 recordings". The corpus holds **no** committed recording
  for the ENG7 sample PDFs — `clarity_world.eng7_assembly`'s own docstring says the
  AF-22/AF-23 drafts "are not captured yet". The review draft in 2A′ is therefore the
  design's stand-in for that capture: `clarity_world.write_eng7_draft`, the shipped
  assembler over the shipped spec. The upload, preview and stepper in 2A are real; only
  the model's draft is the stand-in. The paid walk TC-E2E-24 covers the real path.
* The delta's literal wording is asserted where the rebuilt screen keeps it; where the
  screen's own wording differs, the screen's word is asserted and the difference is named.
  Row 0's "Set up a class" is the `/class` screen's title (the home's hero carries
  "Next: Create the class.", as TC-UI-71/72 records); row 3's bar reads "pass · at least
  6 of 8" and the draft's lower grade is "not yet" (the shipped spec's later "fail" is
  TC-UI-76's); row 4's "4 papers ready to grade, 0 parked" is the screen's "4 of 4
  students have a paper read. Every student on the list has a paper."; row 7a's evidence
  quote is rendered only when the graders cited a span, and this world's stand-in judges
  cite none (the paid walk's do; TC-UI-89 pins the quote on the VIS world).
* The author route's row 2A starts a real draft job for its stepper and then cancels it:
  the stand-in provider answers no authoring prompt, so the job would otherwise fail and
  leave a half-draft for the first document. Its half-draft is removed before the shipped
  assembly is written, so the review reads one draft.
* The pipeline world's run is one judge (the shipped dev-ci profile), so row 7d's
  "Graders disagreed" lens holds no rows and its equality with Grades by question's
  Disputed rows is 0 = 0. The non-empty disagreement is TC-UI-95/TC-UI-96's case on the
  VIS world; this walk's arm proves the lens, its chips and its map exist and agree.
* Row 7b accepts one decision; the queue this run leaves is one item, so the "Change one"
  source action is TC-UI-86's case (its decision table drives Change both ways).
* The console is the same `serve_console` the launcher (`tools/start_live_console.py`)
  starts, on a loopback port. The launcher subprocess is not used because the
  deterministic provider seam is in-process, which is what keeps the walk egress-free.
* The blind sample's 15 marks and its Finish are driven through the console's own
  `blind-sample draft` / `blind-sample finish` actions — the requests its buttons post.
  The screen's own blind view and footer controls are asserted; marking 15 seats by hand
  through the UI is not the walk's subject.
* "Inside 1280×720 without scrolling" is checked as the row's principal element being
  inside the viewport. Several routes are taller than 720 px by design (Results 957 px —
  reported by TC-UI-87); the later must-sees are asserted *rendered* and any that sit
  outside the 1280×720 fold are printed at the end as `RECORDED WALK OVERFLOWS` (`-s`),
  never silently treated as a fold pass.

**Written ahead of implementation: no** — every dependency (#1079's harness, #1097, #1098)
is merged, so the case carries neither ``writtenahead`` nor a ``WRITTEN_AHEAD_BLOCKERS``
entry.
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import pytest

from tests.support import clarity_world
from tests.support import console_redesign_world as crw
from tests.support import eng7_console as ec
from tests.support import eng7_sample as es
from tests.support import spa
from tests.support import visual_screens as vs

pytestmark = [pytest.mark.browser, pytest.mark.integration]

FOLD = {"width": 1280, "height": 720}
#: Must-see texts that render correctly but sit outside the 1280×720 fold. Printed at the end
#: as `RECORDED WALK OVERFLOWS` — the routes are taller than the fold by design (Results is
#: 957 px, TC-UI-87), so the walk reports the overflow instead of pretending the text is on
#: the first screen.
FOLD_OVERFLOWS: list[dict[str, Any]] = []
REPO = Path(__file__).resolve().parents[3]
SAMPLES = REPO / "docs" / "live-tests" / "sample-materials" / "pdf" / "ENG7-READ-01"
BACKUP = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.aehpkg"
STUDENTS = ("Ines Moreau", "Jonas Berg", "Keiko Tanaka", "Luis Ortega")
THREE_PDFS = ("01-test-paper.pdf", "02-model-answer.pdf", "03-rubric.pdf")
CLASS_NAME = "eng7-class"
PACKAGE_ID = "ENG7-READ-01"


# --- the fresh console the setup rows run against ---------------------------------------------


@contextmanager
def _fresh_console(root: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """An empty store behind a real console. The provider seam is the deterministic
    stand-in; nothing in this world can leave the machine."""
    from aeh.conf import parse_config_document
    from aeh.console import serve_console
    from aeh.store import open_store

    for key in ("HARNESS_FIXTURE_DIR", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("HARNESS_PROFILE", "dev-ci")
    monkeypatch.setenv("HARNESS_DECISION_ENGINE", "off")
    monkeypatch.setenv("HARNESS_ORCH_RANDOM_ARM_RATE", "0")
    es.install_fake_openrouter(monkeypatch)
    root.mkdir(parents=True, exist_ok=True)
    store = open_store(root / "data")
    cfg = parse_config_document(es.DEV_CI_CONFIG.read_text(encoding="utf-8"), "toml")
    server = None
    try:
        server = serve_console(store=store, cfg=cfg, config_path=str(es.DEV_CI_CONFIG))
        port = server.socket.getsockname()[1]
        yield {"origin": f"http://127.0.0.1:{port}", "port": port, "store": store,
               "data_dir": root / "data"}
    finally:
        if server is not None:
            server.terminate()
        crw._close_console_store(store)
        es.forget_sample_modules()


# --- small oracles ----------------------------------------------------------------------------


def _inside(box: dict[str, Any] | None, viewport: dict[str, int] = FOLD) -> bool:
    return box is not None and box["x"] >= 0 and box["y"] >= 0 and \
        box["x"] + box["width"] <= viewport["width"] and \
        box["y"] + box["height"] <= viewport["height"]


def _must_see(page: Any, text: str, *, fold: bool = False) -> None:
    """The row's text is visible; with `fold`, the one principal element is inside 1280×720."""
    locator = page.get_by_text(re.compile(re.escape(text))).first
    locator.wait_for(state="visible", timeout=15_000)
    box = locator.bounding_box()
    assert box is not None, f"the must-see text {text!r} rendered with no box"
    if fold:
        assert _inside(box), f"the must-see {text!r} is outside 1280×720: {box}"
    elif not _inside(box):
        FOLD_OVERFLOWS.append({"text": text, "box": {key: round(value, 1)
                                                     for key, value in box.items()}})


def _clean(page: Any, log: spa.SpaLog) -> None:
    assert not log.foreign_requests(), (
        f"the walk left the machine's boundary: {log.foreign_requests()}")
    assert not spa.rejections(page), spa.rejections(page)


def _results(port: int, run: str) -> dict[str, Any]:
    return crw._get_json(port, f"/api/v1/results/screen?run_id={run}")


def _detail(port: int, run: str, submission_id: str) -> dict[str, Any]:
    return crw._get_json(
        port, f"/api/v1/results/student-detail?run_id={run}&submission_id={submission_id}")


def _attendance(port: int, run: str) -> dict[str, str]:
    """full name -> submission id, from the run's own results read."""
    return {student["full_name"]: student["submission_id"]
            for student in _results(port, run)["students"]}


# --- row 0: the fresh console ---------------------------------------------------------------


def _row_0_fresh_home(page: Any, origin: str) -> None:
    page.goto(origin + "/#/", wait_until="networkidle")
    spa.wait_for_screen(page)
    topbar = page.locator("header.topbar").inner_text()
    assert "Daymark" in topbar, topbar
    assert "None yet" in topbar, f"an empty console's class segment reads {topbar!r}"
    main = page.locator("main").inner_text()
    # Delta §8 row 0's "Set up a class" is the /class screen's own title; the home's hero
    # carries the derivation's next-stage action (TC-UI-71/72 records that reading).
    assert "Next: Create the class." in main, (
        f"the next-step hero is not offered: {main[:400]!r}")
    assert "Not started" in main, "the flow graph does not show its nodes Not started"
    _must_see(page, "Next: Create the class.", fold=True)
    page.goto(origin + "/#/class", wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Set up a class"
    _must_see(page, "Set up a class", fold=True)


# --- row 1: a class --------------------------------------------------------------------------


def _open_new_class(page: Any) -> Any:
    dialog = page.get_by_role("dialog").filter(has_text="Class name")
    if dialog.count() == 0:
        page.get_by_role("button", name="New class").first.click()
        page.wait_for_timeout(300)
        dialog = page.get_by_role("dialog").filter(has_text="Class name")
    return dialog.last


def _row_1_class(page: Any, origin: str, port: int) -> None:
    page.goto(origin + "/#/class", wait_until="networkidle")
    spa.wait_for_screen(page)
    dialog = _open_new_class(page)
    dialog.get_by_label("Class name").fill(CLASS_NAME)
    dialog.locator('input[name="consent"][value="synthetic"]').check()
    dialog.get_by_label("One student per line").fill("\n".join(STUDENTS))
    dialog.get_by_role("button", name="Make the class").click()
    page.get_by_text(f"Class {CLASS_NAME} is ready.").wait_for(state="visible", timeout=30_000)
    # The context feed is the top bar's source: wait for it to carry the class, then reload
    # (a hash-only navigation leaves the shell's context on the pre-creation snapshot).
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        context = crw._get_json(port, "/api/v1/context")
        if CLASS_NAME in {entry["cohort_id"] for entry in context["classes"] + context["cohorts"]}:
            break
        page.wait_for_timeout(250)
    else:
        raise AssertionError(f"the context feed never carried {CLASS_NAME!r}")
    page.goto(f"{origin}/#/class?class={CLASS_NAME}", wait_until="networkidle")
    page.reload(wait_until="networkidle")
    spa.wait_for_screen(page)
    main = page.locator("main").inner_text()
    for name in STUDENTS:
        assert name in main, f"the class screen omits {name!r}"
    assert main.count("No paper yet") >= len(STUDENTS), (
        f"the class screen does not mark every new student 'No paper yet': {main[:600]!r}")
    _must_see(page, STUDENTS[0])
    # The class segment names the class; the flow graph's stage 1 is Done with four students.
    page.goto(f"{origin}/#/?class={CLASS_NAME}", wait_until="networkidle")
    page.reload(wait_until="networkidle")
    spa.wait_for_screen(page)
    topbar = page.locator("header.topbar").inner_text()
    assert CLASS_NAME in topbar, f"the class segment does not name the class: {topbar!r}"
    home = page.locator("main").inner_text()
    assert "4 students" in home, f"the flow graph does not carry four students: {home[:600]!r}"
    _must_see(page, "4 students")


# --- row 2A: author from the documents -------------------------------------------------------


def _row_2a_author(page: Any, port: int, origin: str) -> None:
    page.goto(origin + "/#/package/author", wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Author the package"
    paths = [str(SAMPLES / name) for name in THREE_PDFS]
    assert all(Path(path).is_file() for path in paths), "the walk's three PDFs are missing"
    page.locator('input[aria-label="Choose files to upload"]').set_input_files(paths)
    page.wait_for_function(
        "() => document.querySelectorAll('span.upload-state-ok').length === 3", timeout=120_000)
    assert page.get_by_text("Understood", exact=True).count() >= 3, (
        "the per-file summary cards do not all read Understood")
    _must_see(page, "Understood")
    page.get_by_role("button", name="Show what we understood").click()
    preview = page.locator("section[aria-label='What we understood']")
    preview.wait_for(timeout=120_000)
    assert preview.locator(".preview-file").count() == 3, (
        "the preview shows fewer than the three documents")
    # Make the draft: the four-step stepper and its elapsed time, and no job id.
    page.get_by_role("button", name="Make the draft").click()
    dialog = page.get_by_role("dialog").last
    dialog.wait_for()
    dialog.get_by_role("button", name="Make the draft").click()
    progress = page.locator("section[aria-label='Drafting progress']")
    progress.wait_for(timeout=60_000)
    assert progress.locator("ol.segmented-progress li.segment").count() == 4, (
        "the drafting stepper does not carry its four steps")
    assert re.search(r"\d+ \S+ so far\.$", progress.locator(".drafting-line").inner_text()), (
        "the drafting line carries no elapsed time")
    assert not re.search(r"authoring-[0-9a-f]{6,}", page.locator("main").inner_text()), (
        "a job id is visible on the authoring screen")
    # Stop the job before it can answer a call: this row is the screen's states, not a draft.
    jobs = crw._get_json(port, "/api/v1/jobs")["jobs"]
    authoring = [job for job in jobs if str(job.get("kind", "")).startswith("authoring")]
    if authoring:
        job_id = authoring[-1]["job_id"]
        crw._action(port, "cancel job", {"job_id": job_id})
        crw.wait_for_job(port, job_id, timeout=60)


# --- row 2A′: review and publish -------------------------------------------------------------


def _draft_gaps(port: int) -> list[dict[str, Any]]:
    draft = crw._get_json(port, f"/api/v1/authoring/draft?package_id={PACKAGE_ID}")
    served = draft.get("draft") or {}
    return list(served.get("placeholders") or []) + list(served.get("points_questions") or [])


def _row_2a_prime_review(page: Any, port: int, data_dir: Path) -> None:
    """The review rail and the publish. The draft is the shipped assembler's output (module
    docstring); every gap is answered through the console's own review action."""
    # The row-2A job leaves a half-written draft for the first document; the design's
    # stand-in replaces it, and every other draft goes, so the review reads one draft.
    authoring = data_dir / "authoring"
    for stale in authoring.glob("*.package.draft.toml"):
        stale.unlink()
    clarity_world.write_eng7_draft(authoring, {})
    origin = page.url.split("/#", 1)[0]
    page.goto(f"{origin}/#/package/review?package={PACKAGE_ID}", wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Review the draft"
    rail = page.locator("aside.review-rail")
    assert rail.count() == 1, "the checklist rail is missing"
    approve = page.get_by_role("button", name="Approve the package")
    assert approve.count() == 1
    assert approve.is_disabled(), "Approve the package is armed while questions are open"

    # The walk's own form: one gap answered through `#answer-value` and Send the answer.
    gaps = [gap for gap in _draft_gaps(port) if not gap.get("waiting_on")]
    if gaps:
        gap = gaps[0]
        value = "6" if gap.get("answer_kind") in ("whole_number", "integer") else (
            "Sample-materials teacher")
        page.locator("#answer-value").fill(value)
        page.get_by_role("button", name="Send the answer").click()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            remaining = [item for item in _draft_gaps(port) if not item.get("waiting_on")]
            if not any(item.get("item_id") == gap.get("item_id") for item in remaining):
                break
            page.wait_for_timeout(250)
        else:
            raise AssertionError("the UI answer did not clear its gap")
    # The rest through the same action the form posts, so the walk reaches the gate.
    for _ in range(8):
        gaps = [gap for gap in _draft_gaps(port) if not gap.get("waiting_on")]
        if not gaps:
            break
        gap = gaps[0]
        value = "6" if gap.get("answer_kind") in ("whole_number", "integer") else (
            "Sample-materials teacher")
        answer = crw._action(port, "answer authoring review", {
            "package_id": PACKAGE_ID, "item_id": gap["item_id"], "value": value})
        assert answer.get("refused") is not True, answer
    page.reload(wait_until="networkidle")
    spa.wait_for_screen(page)
    rail_text = rail.inner_text()
    assert "No open questions" in rail_text, rail_text
    assert "Approved by" in rail_text and "Passing score" in rail_text, rail_text
    assert "6 of 8" in rail_text, rail_text
    assert approve.is_enabled(), "Approve the package stayed disabled once every gap closed"

    approve.click()
    confirm = page.get_by_role("dialog").last
    confirm.wait_for()
    confirm.get_by_role("button", name="Approve the package").click()
    published = re.compile(r"Published ENG7-READ-01, version 1")
    page.get_by_text(published).first.wait_for(timeout=60_000)
    _must_see(page, "Published ENG7-READ-01, version 1")
    # The Test segment names the published test, and the flow graph marks stages 2–4 Done.
    page.goto(origin + "/#/", wait_until="networkidle")
    page.reload(wait_until="networkidle")
    spa.wait_for_screen(page)
    topbar = page.locator("header.topbar").inner_text()
    assert PACKAGE_ID in topbar and "Published" in topbar, topbar
    home = page.locator("main").inner_text()
    for stage in ("Create the test package", "Review the draft", "Approve the package"):
        assert stage in home, f"the flow graph omits {stage!r}"
    assert home.count("Done") >= 3, f"stages 2–4 are not Done: {home[:800]!r}"


# --- row 3: Test & rubrics -------------------------------------------------------------------


def _row_3_test_and_rubrics(page: Any, origin: str, lower_grade: str) -> None:
    """The loaded test and its matrix. `lower_grade` is the draft's "not yet" on the author
    route or the shipped spec's "fail" on the import route."""
    page.goto(f"{origin}/#/package/view?package={PACKAGE_ID}", wait_until="networkidle")
    spa.wait_for_screen(page)
    main = page.locator("main").inner_text()
    assert re.search(r"pass\s+at least 6 of 8", main), (
        f"the threshold bar is missing: {main[:600]!r}")
    assert lower_grade in main.lower(), f"the lower grade {lower_grade!r} is not named"
    for question in ("Question 1", "Question 2", "Question 3"):
        assert question in main, f"the per-question rubric omits {question!r}"
    # The matrix itself, per question, with the teacher-facing rubric names on its rows.
    matrix = page.locator(".rubric-matrix")
    assert matrix.count() >= 1, "the RubricMatrix is missing"
    rows = page.locator(".rubric-row")
    assert rows.count() >= 3, f"the matrix holds {rows.count()} rows, not the rubric's parts"
    names = [name.strip() for name in
             page.locator(".rubric-criterion").all_inner_texts()]
    assert names and all(name for name in names), f"the matrix rows carry no teacher names: {names}"
    assert page.locator(".rubric-descriptor").count() >= 1, (
        "the matrix renders no level descriptor")
    assert not re.search(r"\bC_Q\d", main), (
        f"the teacher's screen leaks a criterion codename: {re.findall(r'C_Q\d', main)}")
    _must_see(page, "at least 6 of 8")


# --- row 2B: the import variant --------------------------------------------------------------


def _row_2b_import(page: Any, origin: str) -> None:
    """The import variant, for real: the shipped backup through the console's dropzone. The
    published card asserted below is the one the import wrote (a fresh store has none)."""
    assert BACKUP.is_file(), f"the import backup is missing: {BACKUP}"
    page.goto(origin + "/#/package", wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Set up a test package"
    page.get_by_role("button", name="Import the test").click()
    dialog = page.get_by_role("dialog")
    dialog.wait_for()
    assert dialog.get_attribute("open") is not None, "the import dialog is not open"
    assert dialog.locator(".kit-dropzone").count() >= 1, "the import dialog has no dropzone"
    drop = dialog.locator("input#import-backup")
    assert drop.count() == 1
    drop.set_input_files(str(BACKUP))
    dialog.get_by_role("button", name="Import").click()
    card = page.locator("article.package-card").filter(has_text=PACKAGE_ID)
    card.first.wait_for(state="visible", timeout=60_000)
    assert card.count() == 1, "the import did not publish one test card"
    assert card.locator('[data-field="package.version"]').inner_text().strip() == "v1", (
        "the imported card does not read v1")
    assert card.locator('[data-field="package.questions"]').inner_text().strip() == (
        "3 questions")
    assert card.locator('[data-field="package.points"]').inner_text().strip() == "8 points"
    _must_see(page, PACKAGE_ID)
    _must_see(page, "3 questions")


# --- row 4: the papers ------------------------------------------------------------------------


def _row_4_papers(page: Any, origin: str, cohort: str) -> None:
    page.goto(f"{origin}/#/papers?class={cohort}", wait_until="networkidle")
    spa.wait_for_screen(page)
    main = page.locator("main").inner_text()
    assert "4 of 4 students have a paper read" in main, (
        f"the papers summary does not read the read's own count: {main[:800]!r}")
    _must_see(page, "4 of 4 students have a paper read")
    table = page.locator("main table")
    assert table.count() == 1, "the papers screen has no student table"
    rows = table.locator("tbody tr")
    assert rows.count() == len(STUDENTS), f"the table holds {rows.count()} students"
    for name in STUDENTS:
        row = rows.filter(has_text=name).first
        assert row.count() == 1, f"the paper table omits {name!r}"
        status = row.locator(".pill").last.inner_text().strip()
        assert status == "read", f"{name}'s paper reads {status!r}, not 'read'"
    assert "Every student on the list has a paper" in main, (
        "the papers summary does not say every student has a paper (none is parked)")


# --- row 5: the run ---------------------------------------------------------------------------


def _row_5_run(page: Any, origin: str, port: int, cohort: str, run: str) -> None:
    page.goto(f"{origin}/#/run?class={cohort}", wait_until="networkidle")
    spa.wait_for_screen(page)
    tiles = page.locator(".run-tiles > *")
    assert tiles.count() == 4, f"the run screen has {tiles.count()} tiles, not four"
    cost = page.locator(".run-cost-value").first.inner_text().strip()
    assert cost, "the cost tile is empty"
    _must_see(page, cost, fold=True)
    page.get_by_role("button", name="Start a new grading run").click()
    dialog = page.locator("dialog[open]")
    dialog.wait_for()
    assert cost in dialog.inner_text(), "the start dialog does not repeat the estimated cost"
    _must_see(page, cost)
    dialog.get_by_role("button", name="Cancel").click()

    # Monitor: the stage pipeline, per-criterion counts and the cost so far.
    page.goto(f"{origin}/#/monitor?class={cohort}&run={run}", wait_until="networkidle")
    spa.wait_for_screen(page)
    read = crw._get_json(port, f"/api/v1/monitor?run_id={run}")
    stages = page.locator("ol.monitor-stages > li")
    assert stages.count() == len(read["pipeline"]) == 5, (
        f"the monitor shows {stages.count()} segments for {len(read['pipeline'])} in the read")
    rows = page.locator("section.monitor-criteria tbody tr")
    assert rows.count() == len(read["criteria"]), "the per-criterion table skipped a criterion"
    main = page.locator("main").inner_text()
    assert "Cost so far" in main, "the monitor carries no cost so far"
    for name in STUDENTS:
        assert name not in main, f"the monitor names a student ({name!r}); it is per criterion"
    _must_see(page, "Cost so far")


# --- row 6: the blind sample ------------------------------------------------------------------


def _row_6_blind(page: Any, origin: str, port: int, cohort: str, run: str) -> None:
    seats_read = crw._get_json(port, f"/api/v1/blind-seats?run_id={run}")
    page.goto(f"{origin}/#/review/blind?class={cohort}&run={run}", wait_until="networkidle")
    spa.wait_for_screen(page)
    seats = page.locator("article.blind-seat")
    assert seats.count() == len(seats_read["seats"]), (
        f"the blind screen shows {seats.count()} seats for {len(seats_read['seats'])} drawn")
    main = page.locator("main").inner_text()
    for forbidden in ("confidence", "Grader", "grader"):
        assert forbidden not in main, f"the blind view leaks {forbidden!r}: {main[:600]!r}"
    for hook in ("[data-grader]", ".conf", ".vote-dot", ".conf-t", ".lv-vote", "[data-grader-level]"):
        assert not page.locator(hook).count(), f"the blind view renders {hook}"
    # The screen's own controls, so the route is the blind sample and not an empty shell.
    assert page.locator(".blind-skip").count() == 1, "the blind footer has no Skip control"
    assert page.locator(".blind-finish").count() == 1, "the blind footer has no Finish control"


def _finish_blind(port: int, run: str) -> None:
    """Mark every drawn seat and finish the sample (the walk's row 6), which closes the draw
    and opens the comparison."""
    seats = crw._get_json(port, f"/api/v1/blind-seats?run_id={run}")["seats"]
    for seat in seats:
        bands = seat.get("bands") or []
        band = str(bands[0]["name"]) if bands else "None"
        answer = crw._action(port, "blind-sample draft", {
            "run_id": run, "seat_id": seat["seat_id"], "band": band})
        assert answer.get("refused") is not True, answer
    finished = crw._action(port, "blind-sample finish", {"run_id": run})
    assert finished.get("refused") is not True, finished


# --- row 7b: the review queue and a teacher action --------------------------------------------


def _row_7b_review(page: Any, origin: str, cohort: str, run: str) -> None:
    """The review queue: VoteDots, per-grader confidence, the final confidence; Accept one
    (the group flow is the fallback for a queue the run leaves grouped). The settled cell's
    "Confirmed by you" is read after the blind sample finishes, in `_must_confirm`."""
    page.goto(f"{origin}/#/review?class={cohort}&run={run}", wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Review queue"
    groups = page.locator(".review-group")
    if groups.count():
        first = groups.first
        assert first.locator(".vote-dots").count() >= 1, "the first group has no VoteDots"
        assert first.locator(".conf, .conf-t").count() >= 1, "no grader confidence on the group"
        assert first.locator(".review-final").count() >= 1, "no final confidence on the group"
        _must_see(page, first.locator("h2").first.inner_text())
        with page.expect_response(lambda response: "review-group-action" in response.url
                                  and response.request.method == "POST") as answer:
            first.get_by_role("button", name=re.compile(r"^Apply to all")).click()
        assert answer.value.ok, answer.value.url
        page.wait_for_function(
            "(count) => document.querySelectorAll('.review-group').length < count",
            arg=groups.count(), timeout=30_000)
    else:
        first = page.locator(".review-item").first
        first.wait_for(state="visible", timeout=30_000)
        assert first.locator(".vote-dots").count() == 1, "the first item has no VoteDots"
        assert first.locator(".conf, .conf-t").count() >= 1, "no grader confidence on the item"
        assert first.locator(".review-final").count() == 1, "no final confidence on the item"
        _must_see(page, first.locator(".review-item-head").inner_text())
        with page.expect_response(lambda response: "review-action" in response.url
                                  and response.request.method == "POST") as answer:
            first.get_by_role("button", name="Accept").click()
        assert answer.value.ok, answer.value.url


def _must_confirm(page: Any, origin: str, port: int, cohort: str, run: str) -> None:
    """The settled cell on the student's page: "Confirmed by you" beside the AI's figure."""
    accepted = next(iter(_accepted_cells(port, run)), None)
    assert accepted is not None, "no cell reads as confirmed after the accept"
    page.goto(f"{origin}/#/results/students/{accepted['submission_id']}"
              f"?class={cohort}&run={run}", wait_until="networkidle")
    spa.wait_for_screen(page)
    confirmed = page.locator(".criterion-confirmed")
    assert confirmed.count() >= 1, "the accepted grade carries no 'Confirmed by you'"
    assert "Confirmed by you" in confirmed.first.inner_text(), confirmed.first.inner_text()
    detail = _detail(port, run, accepted["submission_id"])
    cell = next((criterion for criterion in detail["criteria"]
                 if criterion["criterion_id"] == accepted["criterion_id"]), None)
    assert cell is not None, "the accepted cell is absent from the student's read"
    assert cell.get("confidence_before_review") is not None, (
        "the accepted cell has no pre-review confidence to show beside the confirmation")
    assert vs.confidence_pct(cell["confidence_before_review"]) in confirmed.first.inner_text(), (
        "the pre-review confidence is not beside 'Confirmed by you'")


def _accepted_cells(port: int, run: str) -> list[dict[str, Any]]:
    accepted = []
    for student in _results(port, run)["students"]:
        detail = _detail(port, run, student["submission_id"])
        for criterion in detail["criteria"]:
            if criterion.get("teacher_action") == "accepted":
                accepted.append({"submission_id": student["submission_id"],
                                 "criterion_id": criterion["criterion_id"]})
    return accepted


# --- row 7: Results ---------------------------------------------------------------------------


def _row_7_results(page: Any, origin: str, port: int, cohort: str, run: str) -> None:
    page.goto(f"{origin}/#/results?class={cohort}&run={run}", wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Results"
    doc = _results(port, run)
    tiles = page.locator(".results-tiles .stat-label").all_inner_texts()
    assert "Confidence in the grades" in tiles, tiles
    assert page.locator('[data-field="results.confidence_median"]').count() == 1, (
        "the Confidence in the grades tile carries no median")
    assert page.locator(".conf-dist-seg").count() >= 1, (
        "the confidence tile draws no distribution")
    _must_see(page, "Confidence in the grades")
    # The You / The system comparison the blind sample's finish opens: the settled
    # agreement sentence over the answers the teacher marked blind. It lives on the
    # Overview, so it is read before the Students tab is opened.
    agreement = page.locator(".agreement-block")
    assert agreement.count() == 1, "no agreement block on the Overview"
    matched = agreement.locator(".agreement-matched")
    matched.wait_for(state="visible", timeout=30_000)
    matched_text = matched.inner_text()
    assert "you marked without seeing the system's marks" in matched_text, matched_text
    assert "same level on" in matched_text, matched_text
    assert agreement.locator(".agreement-figures li").count() >= 1, (
        "the comparison carries no per-question figures")

    page.get_by_role("tab", name="Students").click()
    page.locator("tr.result-student").first.wait_for()
    headers = page.locator("table.data-table thead th[scope=col]").all_inner_texts()
    assert headers[:4] == ["Student", "Total", "Grade", "Lowest confidence"], headers
    question_labels = [question["label"] for question in doc["students"][0]["questions"]]
    assert headers[4:4 + len(question_labels)] == question_labels, headers
    assert {student["full_name"] for student in doc["students"]} == set(STUDENTS)
    for student in doc["students"]:
        row = page.locator("tr.result-student").filter(has_text=student["full_name"]).first
        text = row.inner_text()
        assert f'{int(student["total_points"])} / 8' in text, (student["full_name"], text)
        assert student["grade"] in text, (student["full_name"], text)
        cells = row.locator(".question-cell")
        assert cells.count() == len(question_labels), (
            student["full_name"], cells.count(), question_labels)
        for index, cell in enumerate(cells.all()):
            assert cell.get_attribute("data-level") is not None, (
                f'{student["full_name"]}: question cell {index} has no level hook')
    footer = page.locator(".grade-footer")
    assert footer.count() == 1, "the grade views carry no footer"
    assert footer.inner_text().startswith("Graded on your rubric"), footer.inner_text()
    _must_see(page, "Graded on your rubric")


# --- row 7a: one student ---------------------------------------------------------------------


def _row_7a_student(page: Any, origin: str, port: int, cohort: str, run: str) -> None:
    names = _attendance(port, run)
    name = STUDENTS[0]
    detail = _detail(port, run, names[name])
    package = crw._get_json(port, f"/api/v1/packages/test?package={PACKAGE_ID}")
    descriptors = {(line["criterion_id"], level["name"]): level["descriptor"]
                   for question in package["questions"] for line in question["rubrics"]
                   for level in line["score_levels"]}
    page.goto(f"{origin}/#/results/students/{names[name]}?class={cohort}&run={run}",
              wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Student"
    cards = page.locator(".criterion-card")
    assert cards.count() == len(detail["criteria"]) == 4, cards.count()
    for index, criterion in enumerate(detail["criteria"]):
        card = cards.nth(index)
        band = criterion["criterion_band"]
        descriptor = descriptors.get((criterion["criterion_id"], band), "")
        expected_rubric = f"Your rubric, {band}" + (f": {descriptor}" if descriptor else "")
        assert card.locator(".rubric-line").inner_text().strip() == expected_rubric, (
            index, card.locator(".rubric-line").inner_text(), expected_rubric)
        # The quote limb is rendered only when the graders cited a span. This world's
        # stand-in judges cite none (the paid walk's real ones do; TC-UI-89 pins the quote
        # on the VIS world), so the card's evidence area is asserted when the read has one.
        evidence = card.locator(".evidence")
        if any(grader.get("cited") for grader in criterion["graders"]):
            assert evidence.locator("blockquote").count() >= 1, (
                f"criterion {index}: the read's quote is not rendered")
        graders = card.locator(".grader-strip li")
        assert graders.count() == len(criterion["graders"]), (index, graders.count())
        for seat, grader in enumerate(criterion["graders"]):
            shown = graders.nth(seat)
            assert grader["grader"] in shown.inner_text(), (index, shown.inner_text())
            assert shown.get_attribute("data-grader-level") == (
                grader.get("score_level") or ""), (index, shown.get_attribute("data-grader-level"))
            if grader.get("confidence") is not None:
                assert vs.confidence_pct(grader["confidence"]) in shown.inner_text(), (
                    index, shown.inner_text())
        final = card.locator(".criterion-final")
        assert final.get_attribute("data-final-level") == criterion["criterion_band"]
        assert final.locator(".conf, .conf-t, [role=meter]").count() >= 1, (
            f"criterion {index}: no final confidence meter")
        if criterion.get("confidence") is not None:
            assert vs.confidence_pct(criterion["confidence"]) in final.inner_text(), (
                index, final.inner_text())
            basis = card.locator(".conf-basis")
            assert basis.count() == 1, f"criterion {index}: no 'Based on' line"
            assert basis.inner_text().startswith("Based on: "), basis.inner_text()
    nav = page.locator(".student-nav")
    assert nav.get_by_role("link", name="Next student").count() + \
        nav.locator('[aria-disabled="true"]').count() >= 1, "no ← / → on the student page"


# --- rows 7c, 7d, 7e --------------------------------------------------------------------------


QUESTIONS = "/api/v1/results/questions"
AI_DECISIONS = "/api/v1/ai-decisions"


def _row_7c_questions(page: Any, origin: str, port: int, cohort: str, run: str) -> int:
    read = crw._get_json(
        port, f"{QUESTIONS}?run_id={run}&question=Q3&filter=all")
    page.goto(f"{origin}/#/results/questions?class={cohort}&run={run}&question=Q3",
              wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Grades by question"
    page.wait_for_function(
        "() => { const tab = document.querySelector('[role=tab][aria-selected=true]');"
        " return tab !== null && tab.textContent.startsWith('Q3'); }")
    items = page.locator('[data-field="questions.distribution"] .level-dist-item')
    names = items.evaluate_all("els => els.map(e => e.getAttribute('data-level'))")
    assert names, "the Q3 distribution carries no level names"
    for item in items.all():
        name = item.get_attribute("data-level")
        assert item.inner_text() == f"{name}: {read['distribution'].get(name, 0)}", (
            item.inner_text())
    for filter_id in ("disputed", "low"):
        served = crw._get_json(
            port, f"{QUESTIONS}?run_id={run}&question=Q3&filter={filter_id}")
        chip = page.locator(f'.filter-chip[data-filter="{filter_id}"]')
        assert chip.count() == 1, f"no {filter_id} filter chip"
        assert chip.locator(".tab-count").inner_text() == str(len(served["rows"])), (
            filter_id, chip.inner_text())
        assert chip.get_attribute("data-count") == str(len(served["rows"]))
    disputed = crw._get_json(
        port, f"{QUESTIONS}?run_id={run}&question=Q3&filter=disputed")
    return len(disputed["rows"])


def _row_7d_ai_decisions(page: Any, origin: str, port: int, cohort: str, run: str,
                         disputed: int) -> None:
    query = "Q3 answers where the graders disagreed"
    read = crw._get_json(
        port, f"{AI_DECISIONS}?scope=run&run_id={run}&q={query.replace(' ', '%20')}")
    page.goto(f"{origin}/#/logs?class={cohort}&run={run}", wait_until="networkidle")
    assert spa.wait_for_screen(page) == "Logs"
    page.get_by_label("Search the answers").fill(query)
    page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.decision-chip'))"
        ".some((chip) => chip.textContent.includes('Graders disagreed'))")
    chips = page.locator(".decisions-chips .decision-chip > span:first-child").all_inner_texts()
    assert chips == ["Question Q3", "Graders disagreed"], chips
    assert page.locator(".decision-row").count() == len(read["rows"]) == disputed, (
        "the AI decisions rows are not the Disputed rows of Grades by question")
    assert page.locator(".overview-map-row .overview-square").count() >= 1, (
        "the decisions map draws no squares")
    _must_see(page, "Graders disagreed")


def _row_7e_how_was_this_graded(page: Any, origin: str, port: int, cohort: str,
                                run: str) -> None:
    names = _attendance(port, run)
    page.goto(f"{origin}/#/results/students/{names[STUDENTS[0]]}?class={cohort}&run={run}",
              wait_until="networkidle")
    spa.wait_for_screen(page)
    link = page.get_by_role("link", name="How was this graded?").first
    assert link.count() == 1, "the student page has no 'How was this graded?' link"
    link.click()
    page.wait_for_function("() => location.hash.includes('/logs')")
    page.wait_for_load_state("networkidle")
    spa.wait_for_screen(page)
    assert "tab=ai-calls" in page.url, page.url
    assert "student=" in page.url, f"the link did not filter to the student: {page.url}"
    assert "question=" in page.url, f"the link did not filter to the question: {page.url}"
    # The AI-calls tab is open on the filtered view, and its own note names the student and
    # the question the link arrived with (the read's filter, not just the address).
    note = page.locator(".logs-context-note")
    note.wait_for(state="visible", timeout=30_000)
    note_text = note.inner_text()
    assert "Showing the calls for" in note_text, note_text
    assert STUDENTS[0] in note_text, f"the filtered view does not name the student: {note_text!r}"
    assert "question" in note_text.lower(), note_text


# --- row 8: the downloads and the totals oracle -----------------------------------------------


def _row_8_downloads(page: Any, origin: str, port: int, cohort: str, run: str) -> None:
    page.goto(f"{origin}/#/results?class={cohort}&run={run}", wait_until="networkidle")
    spa.wait_for_screen(page)
    page.get_by_role("tab", name="Downloads").click()
    page.locator(".downloads").wait_for()

    marks_link = page.get_by_role("link", name="Marks file (CSV)")
    assert marks_link.count() == 1, "no marks CSV download"
    with page.expect_download(timeout=60_000) as captured:
        marks_link.click()
    marks = list(csv.DictReader(io.StringIO(
        Path(captured.value.path()).read_text(encoding="utf-8-sig"))))
    assert list(marks[0]) == ["run_id", "revision", "student_ref", "submission_id", "mark",
                              "grade", "state", "full_name", "partial_subtotal",
                              "result_note"], list(marks[0])
    results = _results(port, run)
    by_name = {student["full_name"]: student for student in results["students"]}
    assert len(marks) == len(by_name) == 4, (len(marks), len(by_name))
    for row in marks:
        student = by_name[row["full_name"]]
        assert float(row["mark"]) == float(student["total_points"]), (
            row["full_name"], row["mark"], student["total_points"])
        assert row["grade"] == student["grade"], (row["full_name"], row["grade"])

    confidence_link = page.get_by_role("link", name="Grades with confidence (CSV)")
    assert confidence_link.count() == 1, "no confidence CSV download"
    with page.expect_download(timeout=60_000) as captured:
        confidence_link.click()
    rows = list(csv.DictReader(io.StringIO(
        Path(captured.value.path()).read_text(encoding="utf-8-sig"))))
    assert len(rows) == 4 * 4, (
        f"the confidence CSV holds {len(rows)} rows, not one per student x criterion")
    attendance = _attendance(port, run)
    pages = {name: _detail(port, run, submission_id)
             for name, submission_id in attendance.items()}
    for row in rows:
        detail = pages[row["full_name"]]
        cell = next((criterion for criterion in detail["criteria"]
                     if criterion["criterion_id"] == row["criterion"]
                     or criterion.get("label") == row["criterion"]), None)
        assert cell is not None, (row["full_name"], row["criterion"])
        if cell.get("confidence") is None:
            assert row["final_confidence"] == "", (row["full_name"], row["criterion"])
        else:
            assert float(row["final_confidence"]) == float(cell["confidence"]), (
                row["full_name"], row["criterion"], row["final_confidence"],
                cell["confidence"])
    # Row 8's other groups: each saves a file (the two CSVs' values are the oracles above).
    for title in ("Marks", "Confidence", "Reports", "Test", "Backup"):
        group = page.locator(".downloads .kit-card").filter(
            has=page.get_by_role("heading", name=title, exact=True))
        assert group.count() == 1, f"no {title!r} group in Downloads"
    for link_name in ("Marks spreadsheet (Excel)", "The chosen student's report (PDF)",
                      "Backup of the test"):
        link = page.get_by_role("link", name=link_name)
        assert link.count() == 1, f"no {link_name!r} download"
        with page.expect_download(timeout=60_000) as captured:
            link.click()
        assert Path(captured.value.path()).stat().st_size > 0, (
            f"{link_name!r} saved an empty file")
    _must_see(page, "Marks file (CSV)")


# --- the walk ---------------------------------------------------------------------------------


@pytest.mark.parametrize("route", ["author", "import"])
def test_tc_e2e_23_the_recorded_walk(route: str, tmp_path: Path,
                                     monkeypatch: pytest.MonkeyPatch) -> None:
    """Delta §8's rows in order, with each row's "Must see" texts, at 1280×720, no egress."""
    FOLD_OVERFLOWS.clear()
    if route == "author":
        # Rows 0, 2A, 2A′ and 3 on a fresh console: nothing is published until 2A′.
        with _fresh_console(tmp_path / "author", monkeypatch) as author:
            with spa.spa_page(author["origin"], viewport=FOLD) as (page, log):
                _row_0_fresh_home(page, author["origin"])
                _row_2a_author(page, author["port"], author["origin"])
                _row_2a_prime_review(page, author["port"], author["data_dir"])
                _row_3_test_and_rubrics(page, author["origin"], "not yet")
                _clean(page, log)
    else:
        # Rows 0, 2B and 3 on their own fresh console: the import must write the card the
        # row asserts, which a console that already holds the test could not do.
        with _fresh_console(tmp_path / "import", monkeypatch) as imported:
            with spa.spa_page(imported["origin"], viewport=FOLD) as (page, log):
                _row_0_fresh_home(page, imported["origin"])
                _row_2b_import(page, imported["origin"])
                _row_3_test_and_rubrics(page, imported["origin"], "fail")
                _clean(page, log)

    # Rows 1 and 4–8 on the pipeline world: the ENG7 test, its four papers and the run the
    # console drove to completion (module docstring).
    with ec.eng7_console(tmp_path / "eng7-data", tmp_path / "eng7-work", monkeypatch,
                         None) as served:
        origin = f"http://127.0.0.1:{served.port}"
        port = served.port
        cohort = served.world.cohort_id
        run = served.world.run_id
        with spa.spa_page(origin, viewport=FOLD) as (page, log):
            _row_1_class(page, origin, port)
            _row_4_papers(page, origin, cohort)
            _row_5_run(page, origin, port, cohort, run)
            # The review action first, then the blind sample: while the draw is open the
            # student pages hold the drawn cells back, so the accepted cell is read after the
            # sample is finished.
            _row_7b_review(page, origin, cohort, run)
            _row_6_blind(page, origin, port, cohort, run)
            _finish_blind(port, run)
            _must_confirm(page, origin, port, cohort, run)
            _row_7_results(page, origin, port, cohort, run)
            _row_7a_student(page, origin, port, cohort, run)
            disputed = _row_7c_questions(page, origin, port, cohort, run)
            _row_7d_ai_decisions(page, origin, port, cohort, run, disputed)
            _row_7e_how_was_this_graded(page, origin, port, cohort, run)
            _row_8_downloads(page, origin, port, cohort, run)
            _clean(page, log)
    print("RECORDED WALK OVERFLOWS " + json.dumps(FOLD_OVERFLOWS, sort_keys=True))
