"""The live ENG7 teacher walk (TC-E2E-14): real OpenRouter, real console, real browser.

Explicitly opt-in. It starts the checkout-anchored launcher, drives the shipped walkthrough
(class, Route-A draft, intake, run, Results, download), and fails on a stale build, replay,
wrong package, stalled run, or missing outcome. It is the local acceptance gate for large
authoring, intake, grading, or console changes; it is not part of the fast or browser tiers.

    AEH_LIVE_ACCEPTANCE=1 .venv/Scripts/python -m pytest -q \
        tests/browser/spa/test_live_teacher_walk.py -m live -s

A missing credential or browser is reported as not run. Never paste the key anywhere.
"""

from __future__ import annotations

import csv
import io
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.live, pytest.mark.slow]

REPO = Path(__file__).resolve().parents[3]
SAMPLES = REPO / "docs" / "live-tests" / "sample-materials" / "pdf" / "ENG7-READ-01"
CONFIG = REPO / "docs" / "live-tests" / "config" / "live-test.dev-ci.toml"
LAUNCHER = REPO / "tools" / "start_live_console.py"
ENV_FILE = REPO / ".env-dev"
STUDENTS = ("Ines Moreau", "Jonas Berg", "Keiko Tanaka", "Luis Ortega")
ANSWER_SHEETS = ("E7-001-strong", "E7-002-middle", "E7-003-weak", "E7-004-mostly-blank")
# The printed question text, which a scoped request must not carry for another question.
Q_PROMPTS = {
    "Q1": "Who is the main character",
    "Q2": "Why does Tomas keep the lamp burning",
    "Q3": "Write two or three sentences",
}
_CRITERION_QUESTION = {"C_Q1_aspect1": "Q1", "C_Q1_aspect2": "Q1", "C_Q2": "Q2", "C_Q3": "Q3"}
_BROWSER_TIMEOUT_MS = 5000


def _skip_unless_configured() -> None:
    if os.environ.get("AEH_LIVE_ACCEPTANCE") != "1":
        pytest.skip("Live acceptance is opt-in; set AEH_LIVE_ACCEPTANCE=1 to run it.")
    if not ENV_FILE.is_file() and not os.environ.get("OPENROUTER_API_KEY"):
        pytest.skip("Live acceptance needs .env-dev or OPENROUTER_API_KEY.")
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError:  # pragma: no cover - environment-dependent
        pytest.skip("Live acceptance needs Playwright.")
    if shutil.which("msedge") is None and shutil.which("chrome") is None:
        pass  # spa.spa_page raises a skip if no browser exists; let it decide.


class Console:
    """The launcher subprocess and its loopback port, owned by this test."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.port: int | None = None
        self.proc: subprocess.Popen[str] | None = None
        self._lines: queue.Queue[str] = queue.Queue()

    def start(self) -> str:
        env = dict(os.environ)
        for name in ("HARNESS_FIXTURE_DIR", "HARNESS_PROFILE", "HARNESS_ALLOW_REMOTE_REAL_WORK",
                     "HARNESS_ORCH_RANDOM_ARM_RATE"):
            env.pop(name, None)
        env.update({"CONSOLE_PORT": "0", "CONSOLE_BIND": "127.0.0.1",
                    "PYTHONPATH": str(REPO / "src")})
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(
            [sys.executable, "-I", "-u", str(LAUNCHER), "--data-dir", str(self.data_dir),
             "--config", str(CONFIG), "--env-file", str(ENV_FILE), "--no-open"],
            cwd=str(REPO), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1)

        def pump() -> None:
            assert self.proc is not None and self.proc.stdout is not None
            for line in self.proc.stdout:
                self._lines.put(line)

        threading.Thread(target=pump, daemon=True).start()
        deadline = time.monotonic() + 120
        tail: list[str] = []
        while time.monotonic() < deadline:
            try:
                line = self._lines.get(timeout=1)
            except queue.Empty:
                if self.proc.poll() is not None:
                    raise AssertionError("The live console exited before serving: "
                                         + "".join(tail[-12:]))
                continue
            tail.append(line)
            match = re.search(r"console listening on port (\d+)", line)
            if match:
                self.port = int(match.group(1))
                return f"http://127.0.0.1:{self.port}"
        raise AssertionError("The live console never printed its port: " + "".join(tail[-12:]))

    def stop(self) -> list[str]:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        return []


def _get(port: int, path: str) -> dict:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as answer:
        return json.loads(answer.read().decode("utf-8"))


def _action(port: int, slug: str, body: dict) -> dict:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/v1/actions/{slug}",
        data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"},
        method="POST")
    with urllib.request.urlopen(request, timeout=60) as answer:
        return json.loads(answer.read().decode("utf-8"))


def _wait(predicate, what: str, *, timeout: float = 120.0) -> None:
    deadline = time.monotonic() + timeout
    last: BaseException | None = None
    while time.monotonic() < deadline:
        try:
            if predicate():
                return
        except (OSError, json.JSONDecodeError) as error:
            # A poll may race the console's own writes (the shell polls `/api/v1/context`
            # while an action commits): a transient socket/HTTP/JSON error is retried, and a
            # persistent one still fails the case when the deadline passes. An `AssertionError`
            # from a predicate is a real failure and is not caught.
            last = error
        time.sleep(1.0)
    naming = f" (last transient error: {last!r})" if last is not None else ""
    raise AssertionError(f"Timed out after {timeout:.0f}s waiting for {what}{naming}")


def _draft(port: int) -> dict:
    return _get(port, "/api/v1/authoring/draft").get("draft") or {}


def _answer_for(gap: dict) -> str | None:
    """A source-backed answer for a known draft gap; None means the gap is unanswerable here."""
    text = " ".join(str(gap.get(key) or "") for key in ("item_id", "prompt", "question"))
    kind = str(gap.get("answer_kind") or "")
    if "approv" in text.lower() or "your name" in text.lower():
        return "Acceptance Teacher"
    if "floor" in text.lower() or "pass" in text.lower():
        return "6"
    choices = gap.get("options") or gap.get("choices") or []
    if isinstance(choices, list) and choices:
        first = choices[0]
        return str(first.get("value") if isinstance(first, dict) else first)
    if kind in ("number", "integer", "decimal"):
        lower = gap.get("answer_min")
        return str(int(lower)) if lower not in (None, "") else "1"
    if kind in ("text", "string"):
        return "As the rubric says."
    return None


def _drive(page, origin: str, console: Console, log) -> dict:
    from tests.support import spa
    from tests.support.eng7_browser import assert_clean, dialog

    assert console.port is not None
    evidence: dict[str, object] = {}
    page.goto(origin + "/")
    home = spa.wait_for_screen(page)
    assert home == "Your grading day", home
    assert "OPENROUTER" not in page.content()

    # Class.
    page.goto(origin + "/#/class")
    spa.wait_for_screen(page)
    page.get_by_label("Class name").fill("eng7-class")
    page.locator('input[name="consent"][value="synthetic"]').check()
    page.get_by_label("One student per line").fill("\n".join(STUDENTS))
    page.get_by_role("button", name="Make the class").click()
    # The rebuilt console announces success in a toast outside `main` (FR-UI-14's one message
    # tier), so the console's own context read is the authoritative "the class exists" signal —
    # and a stronger one than the sentence was.
    _wait(lambda: any(item.get("cohort_id") == "eng7-class"
                      for item in _get(console.port, "/api/v1/context").get("classes", [])),
          "the class to be ready")

    # Route A: the test's own documents.
    page.goto(origin + "/#/package/author")
    spa.wait_for_screen(page)
    page.locator('input[aria-label="Choose files to upload"]').set_input_files(
        [str(SAMPLES / name) for name in
         ("01-test-paper.pdf", "02-model-answer.pdf", "03-rubric.pdf")])
    preview = page.get_by_role("button", name="Show what we understood")
    preview.click()
    _wait(lambda: page.locator("section[aria-label='What we understood']").count() > 0,
          "the document preview")
    page.get_by_role("button", name="Make the draft").click()
    confirm = dialog(page)
    confirm.get_by_role("button", name="Make the draft").click()
    _wait(lambda: any(job.get("kind") == "authoring_draft" and job.get("state") in
                      ("succeeded", "failed") for job in _get(console.port, "/api/v1/jobs")["jobs"]),
          "the draft job to settle", timeout=600)
    draft = _draft(console.port)
    assert draft.get("package_id") == "ENG7-READ-01", draft.get("package_id")
    page.goto(origin + "/#/package/review")
    spa.wait_for_screen(page)
    for _ in range(30):
        served = _draft(console.port)
        gaps = [g for g in list(served.get("placeholders") or [])
                + list(served.get("points_questions") or []) if not g.get("waiting_on")]
        if not gaps:
            break
        answer = _answer_for(gaps[0])
        assert answer is not None, f"unanswerable draft gap: {gaps[0]!r}"
        page.reload(wait_until="networkidle")
        spa.wait_for_screen(page)
        page.locator("#answer-value").fill(answer)
        page.get_by_role("button", name="Send the answer").click()
        _wait(lambda: _draft(console.port).get("placeholders") != served.get("placeholders")
              or not (_draft(console.port).get("placeholders")), "the answer to be accepted")
    page.get_by_role("button", name="Approve the package").click()
    approve = dialog(page)
    approve.get_by_role("button", name="Approve the package").click()
    _wait(lambda: "Published" in spa.main_text(page), "the package to publish", timeout=300)
    context = _get(console.port, "/api/v1/context")
    published = next((item.get("published_version_id") for item in context.get("packages", [])
                      if item.get("package_id") == "ENG7-READ-01"), None)
    assert published, context
    evidence["version"] = published

    # Papers.
    page.goto(origin + "/#/papers?class=eng7-class")
    spa.wait_for_screen(page)
    _wait(lambda: page.locator("#papers-version option").count() > 0,
          "the published test to appear on Papers")
    page.locator("#papers-version").select_option(value=str(evidence["version"]))
    page.locator("#papers-test").set_input_files(str(SAMPLES / "01-test-paper.pdf"))
    page.locator("#papers-sheets").set_input_files(
        [str(SAMPLES / "answer-sheets" / f"{stem}.pdf") for stem in ANSWER_SHEETS])
    page.get_by_role("button", name="Read the papers").click()
    dialog(page).get_by_role("button", name="Read them").click()
    _wait(lambda: any(job.get("kind") == "paper_intake" and job.get("state") in
                      ("succeeded", "failed") for job in _get(console.port, "/api/v1/jobs")["jobs"]),
          "the reading job to settle", timeout=600)
    papers = _get(console.port, f"/api/v1/papers?cohort_id=eng7-class")
    sheets = papers.get("sheets", [])
    assert len(sheets) == 4 and not any(sheet.get("parked") for sheet in sheets), sheets
    assert all(sheet.get("matched") for sheet in sheets), sheets

    # Run.
    page.goto(origin + "/#/run?class=eng7-class")
    spa.wait_for_screen(page)
    _wait(lambda: page.locator("#run-version option").count() > 0,
          "the published test to appear on Start a run")
    page.locator("#run-version").select_option(value=str(evidence["version"]))
    page.get_by_role("button", name="Start a new grading run").click()
    dialog(page).get_by_role("button", name="Start", exact=True).click()
    _wait(lambda: any(job.get("kind") == "run" for job in _get(console.port, "/api/v1/jobs")["jobs"]),
          "the grading run to register")
    runs = [job for job in _get(console.port, "/api/v1/jobs")["jobs"] if job.get("kind") == "run"]
    run_id = runs[0]["job_id"]
    evidence["run_id"] = run_id

    def settled() -> bool:
        job = next(row for row in _get(console.port, "/api/v1/jobs")["jobs"]
                   if row.get("job_id") == run_id)
        state = job.get("state")
        if state in ("failed", "blocked", "paused", "interrupted", "stopped", "cancelled"):
            raise AssertionError(f"the grading run did not finish: {state} {job.get('error')!r}")
        return state == "succeeded"

    _wait(settled, "the grading run to finish", timeout=1500)
    detail = _get(console.port, f"/api/v1/jobs/{run_id}")
    # Results-ready is the end of grading. An unmarked paper stays incomplete, never zero;
    # the strong paper must carry a real award.
    assert detail["statistics"]["items_graded"] >= 1, detail["statistics"]

    # Blind sample: the walkthrough's skip, so Results serves every total.
    monitor = _get(console.port, f"/api/v1/monitor?run_id={run_id}")
    if monitor.get("blind_sample") == "open":
        skipped = _action(console.port, "blind-sample-skip", {"run_id": run_id})
        assert skipped.get("dispatched"), skipped

    # Results.
    page.goto(origin + f"/#/results?class=eng7-class&run={run_id}")
    spa.wait_for_screen(page)
    results = _get(console.port, f"/api/v1/results/screen?run_id={run_id}")
    students = results["students"]
    assert len(students) == 4, len(students)
    strong = next(student for student in students if student.get("full_name") == "Ines Moreau")
    assert strong.get("total") is not None, strong
    for student in students:
        if student.get("total") is None:
            assert (student.get("result_status") or student.get("state")) == "incomplete", student

    # Download and reconcile four rows.
    revision = page.locator("#export-revision")
    if revision.count() and revision.first.evaluate("el => el.tagName") == "SELECT":
        revision.first.select_option("1")
    with page.expect_download(timeout=30000) as captured:
        page.get_by_role("link", name="Marks file (CSV)").click()
    csv_path = captured.value.path()
    rows = [line for line in Path(csv_path).read_text(encoding="utf-8-sig").splitlines()
            if line.strip()]
    assert len(rows) >= 5, rows[:3]

    # TC-E2E-24: confidence on every grader and final grade, on one student page and on the
    # review queue, and the confidence CSV equal to that page.
    submission_id = str(strong["submission_id"])
    page.goto(origin + f"/#/results/students/{submission_id}?run={run_id}")
    spa.wait_for_screen(page)
    detail = _get(console.port, f"/api/v1/results/student-detail?run_id={run_id}"
                                f"&submission_id={submission_id}")
    criteria = detail["criteria"]
    assert criteria, detail
    for criterion in criteria:
        assert criterion.get("confidence") is not None, criterion
        for grader in criterion["graders"]:
            assert grader.get("confidence") is not None, grader
    assert "<unresolved>" not in page.content()
    graders = page.locator('[data-field="student.criteria"] [data-grader-level]')
    assert graders.count() == sum(len(c["graders"]) for c in criteria), (
        graders.count(), sum(len(c["graders"]) for c in criteria))
    for index in range(graders.count()):
        assert "%" in graders.nth(index).inner_text(), graders.nth(index).inner_text()
    finals = page.locator("[data-final-level]")
    assert finals.count() == len(criteria), (finals.count(), len(criteria))
    for index in range(finals.count()):
        assert "%" in finals.nth(index).inner_text(), finals.nth(index).inner_text()
    evidence["student_confidence"] = "checked"

    # The review queue, when the run left anything for the teacher.
    page.goto(origin + f"/#/review?run={run_id}")
    spa.wait_for_screen(page)
    review_items = page.locator(".review-item")
    if review_items.count() > 0:
        queue_graders = page.locator(".review-item [data-grader-level]")
        for index in range(queue_graders.count()):
            assert "%" in queue_graders.nth(index).inner_text(), queue_graders.nth(index).inner_text()
        queue_finals = page.locator(".review-item [data-final-level]")
        assert queue_finals.count() >= review_items.count()
        for index in range(queue_finals.count()):
            assert "%" in queue_finals.nth(index).inner_text(), queue_finals.nth(index).inner_text()
        evidence["review_queue"] = "checked"
    else:
        evidence["review_queue"] = "not run (the run left no queued answers)"

    # The confidence CSV equals the student page's served figures.
    page.goto(origin + f"/#/results?tab=downloads&class=eng7-class&run={run_id}")
    spa.wait_for_screen(page)
    with page.expect_download(timeout=30000) as captured_confidence:
        page.get_by_role("link", name="Grades with confidence (CSV)").click()
    confidence_rows = list(csv.DictReader(
        io.StringIO(Path(captured_confidence.value.path()).read_text(encoding="utf-8-sig"))))
    assert confidence_rows, "the confidence CSV is empty"
    ref = str(detail.get("student_ref") or "")
    mine = [row for row in confidence_rows if row["student_ref"] == ref]
    assert len(mine) == len(criteria), (ref, len(mine), len(criteria))
    # The CSV and the page are the same served figures; compare them as figures, not by a
    # label the two surfaces name differently.
    assert sorted(float(row["final_confidence"]) for row in mine) == pytest.approx(
        sorted(float(criterion["confidence"]) for criterion in criteria))
    csv_confidences = sorted(
        float(row[f"grader_{slot}_confidence"])
        for row in mine for slot in range(1, 6) if row.get(f"grader_{slot}_confidence"))
    served = sorted(float(grader["confidence"])
                    for criterion in criteria for grader in criterion["graders"])
    assert csv_confidences == pytest.approx(served), (csv_confidences, served)
    evidence["confidence_csv"] = "checked"

    assert_clean(page, log)
    return evidence


def _journal_violations(data_dir: Path, run_id: str) -> list[str]:
    problems: list[str] = []
    journal = data_dir / "logs" / "ai-calls"
    records = [json.loads(line) for path in journal.glob("*/*.jsonl")
               for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    mine = [record for record in records if record.get("run_id") == run_id]
    judges = [r for r in mine if r.get("kind") == "ai_judge"]
    extracts = [r for r in mine if r.get("kind") == "answer_extraction"]
    if not judges or not extracts:
        problems.append("the run recorded no grading extraction and judge calls")
    for record in judges:
        fields = dict(record.get("request") or [])
        text = str(fields.get("submission") or "")
        criterion = str(record.get("criterion_id") or "")
        if "<!-- region" in text or "<unresolved>" in text:
            problems.append(f"judge {criterion}: reader tags reached the model")
        own = _CRITERION_QUESTION.get(criterion)
        for question, prompt in Q_PROMPTS.items():
            if question != own and prompt in text:
                problems.append(f"judge {criterion}: {question}'s printed question was sent")
    return problems


def test_live_english_teacher_walk_completes(tmp_path):
    _skip_unless_configured()
    from tests.support import spa

    console = Console(tmp_path / "data")
    origin = console.start()
    try:
        with spa.spa_page(origin, viewport={"width": 1280, "height": 720}) as (page, log):
            page.set_default_timeout(_BROWSER_TIMEOUT_MS)
            evidence = _drive(page, origin, console, log)
        problems = _journal_violations(tmp_path / "data", str(evidence["run_id"]))
        assert not problems, problems
        print("LIVE ACCEPTANCE PASSED " + json.dumps(evidence, sort_keys=True))
    finally:
        console.stop()
