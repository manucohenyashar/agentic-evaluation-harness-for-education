"""Reproduce the Daymark visual audit's walk and record full-page screenshots + layout metrics.

This is an **artefact, not an assertion** (`console_visual_test_plan.md` §2.7). The assertions
live in `tests/browser/spa/test_visual_census.py`; this tool exists so a human design review has
the same screens and numbers the 2026-12-09 audit produced, against any origin and into any
directory.

It is the audit's two capture scripts folded into one, parameterised by origin and output
directory (`docs/design/visual-audit/2026-12-09/capture/walk_shots.py` + `walk_extra.py`):

* make the walk's class if it is not there yet (a fresh `tools/start_live_console.py` data dir);
* get a published `ENG7-READ-01` — import the shipped backup (deterministic, the default) or
  draft it from the three documents (`--package-route author`, which calls the provider);
* read the four answer sheets, start the run, and capture every screen the audit captured;
* optionally (`--ps9`) add `walk_extra.py`'s PS9 parking drill and the Parked screen;
* capture the phone layout (390×844).

Usage (against a console already started by `tools/start_live_console.py`)::

    python tools/ui_visual_walk.py <origin> <outdir> [--package-route import|author]
        [--skip-run] [--ps9]

Writes one PNG per screen plus `metrics.json` (page height in pixels and screens, viewport,
button count and labels, links, inputs, word count, and the computed colour/background/font/
spacing/radius/shadow histograms the audit used). `walk.log` carries progress.

No key is read here: the console owns the provider. `--package-route author` and the grading
run cost real credit on a live console; a fixture console answers from its recordings.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
import urllib.request
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
SAMPLES = REPO / "docs" / "live-tests" / "sample-materials" / "pdf" / "ENG7-READ-01"
BACKUP = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.aehpkg"
PS9_SAMPLES = REPO / "docs" / "live-tests" / "sample-materials" / "pdf" / "PS9-FORCES-01"
PS9_ROSTER = REPO / "docs" / "live-tests" / "config" / "ps9-roster.txt"
PS9_BACKUP = REPO / "docs" / "live-tests" / "config" / "ps9-forces-01.aehpkg"
STUDENTS = ("Ines Moreau", "Jonas Berg", "Keiko Tanaka", "Luis Ortega")
RANKS = ("E7-001-strong", "E7-002-middle", "E7-003-weak", "E7-004-mostly-blank")
THREE_PDFS = ("01-test-paper.pdf", "02-model-answer.pdf", "03-rubric.pdf")

#: The audit's metric probe, unchanged: what one screen shows, and in what values.
METRIC_JS = r"""
() => {
  const m = document.querySelector('main') || document.body;
  const els = [...document.querySelectorAll('body *')].filter(e => e.getClientRects().length);
  const colors = {}, bgs = {}, sizes = {}, weights = {}, fonts = {}, spacing = {}, radii = {}, borders = {};
  const inc = (o, k) => { o[k] = (o[k] || 0) + 1; };
  for (const e of els) {
    const s = getComputedStyle(e);
    if (e.childNodes.length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) {
      inc(colors, s.color); inc(sizes, s.fontSize); inc(weights, s.fontWeight); inc(fonts, s.fontFamily);
    }
    if (s.backgroundColor !== 'rgba(0, 0, 0, 0)') inc(bgs, s.backgroundColor);
    for (const k of ['marginTop', 'marginBottom', 'paddingTop', 'paddingBottom', 'rowGap']) {
      const v = s[k]; if (v && v !== '0px' && v !== 'normal') inc(spacing, v);
    }
    if (s.borderRadius !== '0px') inc(radii, s.borderRadius);
    if (s.borderTopWidth !== '0px' && s.borderTopStyle !== 'none') inc(borders, s.borderTopWidth + ' ' + s.borderTopColor);
  }
  const btns = [...m.querySelectorAll('button')].filter(b => b.getClientRects().length);
  const btnStyles = {};
  for (const b of btns) { const s = getComputedStyle(b); inc(btnStyles, s.backgroundColor + '|' + s.color + '|' + s.borderTopColor); }
  return {
    hash: location.hash, title: document.title,
    pageHeight: document.documentElement.scrollHeight, viewport: innerHeight,
    screensTall: +(document.documentElement.scrollHeight / innerHeight).toFixed(2),
    scrollWidth: document.documentElement.scrollWidth, innerWidth,
    buttons: btns.length, buttonLabels: btns.map(b => b.innerText.trim()).slice(0, 80),
    links: m.querySelectorAll('a').length, inputs: m.querySelectorAll('input,select,textarea').length,
    words: m.innerText.split(/\s+/).filter(Boolean).length,
    images: document.querySelectorAll('img').length, svgs: document.querySelectorAll('svg').length,
    tables: m.querySelectorAll('table').length, details: m.querySelectorAll('details').length,
    fieldsets: m.querySelectorAll('fieldset').length,
    headings: [...m.querySelectorAll('h1,h2,h3,h4')].map(h => h.tagName + ': ' + h.innerText.trim().slice(0, 80)),
    textColors: colors, backgrounds: bgs, fontSizes: sizes, fontWeights: weights, fonts,
    spacing, radii, borders, btnStyles,
  };
}
"""


class Walk:
    """One browser session against one origin, recording into one directory."""

    def __init__(self, origin: str, outdir: Path, viewport: dict[str, int],
                 class_name: str = "eng7-class") -> None:
        self.origin = origin.rstrip("/")
        self.out = outdir
        self.out.mkdir(parents=True, exist_ok=True)
        self.viewport = viewport
        self.class_name = class_name
        self.metrics: dict[str, dict[str, Any]] = {}
        #: The steps that failed. The walk is best-effort for the optional captures, but a
        #: failed class, package, papers or run is not a pass: the process exits non-zero.
        self.failures: list[str] = []
        self.log_file = (self.out / "walk.log").open("a", encoding="utf-8")

    def fail(self, what: str) -> None:
        if what not in self.failures:
            self.failures.append(what)

    # --- logging / the console's own HTTP reads ------------------------------------------------

    def log(self, message: str) -> None:
        line = time.strftime("%H:%M:%S ") + message
        print(line, flush=True)
        self.log_file.write(line + "\n")
        self.log_file.flush()

    def get(self, path: str) -> dict[str, Any]:
        with urllib.request.urlopen(f"{self.origin}{path}", timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))

    def action(self, slug: str, body: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            f"{self.origin}/api/v1/actions/{slug}", data=json.dumps(body).encode(),
            method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))

    def jobs(self) -> list[dict[str, Any]]:
        return self.get("/api/v1/jobs").get("jobs") or []

    def wait(self, predicate, what: str, timeout: float = 180.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if predicate():
                    return True
            except Exception as error:  # noqa: BLE001 - a transient read is retried
                self.log(f"  wait {what}: {error}")
            time.sleep(2)
        self.log(f"TIMEOUT waiting for {what}")
        return False

    # --- the browser ---------------------------------------------------------------------------

    def settle(self, page: Any) -> None:
        try:
            page.locator("main h1").first.wait_for(state="visible", timeout=15_000)
            page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:  # noqa: BLE001 - a screen with no h1 is captured as it is
            pass
        time.sleep(0.6)

    def shot(self, page: Any, name: str, full: bool = True) -> None:
        try:
            page.screenshot(path=str(self.out / f"{name}.png"), full_page=full)
            self.metrics[name] = page.evaluate(METRIC_JS)
            (self.out / "metrics.json").write_text(
                json.dumps(self.metrics, indent=1), encoding="utf-8")
            facts = self.metrics[name]
            self.log(f"shot {name} h={facts['pageHeight']} screens={facts['screensTall']} "
                     f"btn={facts['buttons']} words={facts['words']}")
        except Exception as error:  # noqa: BLE001 - one failed shot must not stop the walk
            self.log(f"shot {name} failed: {error}")

    def go(self, page: Any, fragment: str, name: str) -> None:
        page.goto(f"{self.origin}/{fragment}", wait_until="networkidle")
        self.settle(page)
        self.shot(page, name)

    # --- reaching a world the walk can capture -------------------------------------------------

    def has_class(self, name: str) -> bool:
        return any(item.get("cohort_id") == name
                   for item in self.get("/api/v1/context").get("classes", []))

    def _open_new_class_dialog(self, page: Any) -> Any:
        """Return the New-class dialog, opening it first only when it is not already open.

        A fresh console auto-opens the dialog (`ClassSetup`'s empty state); a console with
        classes shows the master/detail screen, where the form is behind "New class". Clicking
        the toolbar button while the modal is open times out because the modal makes it inert,
        so the open dialog is detected first.
        """
        dialog = page.get_by_role("dialog").filter(has_text="Class name")
        if dialog.count() == 0:
            new_class = page.get_by_role("button", name="New class")
            if new_class.count():
                new_class.first.click()
                time.sleep(0.5)
            dialog = page.get_by_role("dialog").filter(has_text="Class name")
        return dialog.last

    def ensure_class(self, page: Any, name: str) -> bool:
        if self.has_class(name):
            return True
        self.log(f"making the class {name}")
        self.go(page, "#/class", "01-class-empty")
        dialog = self._open_new_class_dialog(page)
        dialog.get_by_label("Class name").fill(name)
        dialog.locator('input[name="consent"][value="synthetic"]').check()
        dialog.get_by_label("One student per line").fill("\n".join(STUDENTS))
        dialog.get_by_role("button", name="Make the class").click()
        # The console's own context read is the authoritative signal: the "is ready" banner is
        # a toast outside `main` and may have gone before the next poll.
        return self.wait(lambda: self.has_class(name), "the class to be ready", 60)

    def published_version(self) -> str | None:
        for package in self.get("/api/v1/context").get("packages", []):
            if package.get("package_id") == "ENG7-READ-01" and package.get("published_version_id"):
                return package["published_version_id"]
        return None

    def import_package(self, page: Any) -> None:
        self.go(page, "#/package", "10-package-before-import")
        page.locator("#import-backup").set_input_files(str(BACKUP))
        page.get_by_role("button", name="Import the test").click()
        time.sleep(1)
        self.shot(page, "11-import-dialog", full=False)
        page.get_by_role("dialog").last.get_by_role("button", name="Import").click()
        time.sleep(4)
        self.shot(page, "12-after-import")

    def author_package(self, page: Any) -> bool:
        """Route A: the test's own three documents, the draft answered and approved (calls the
        provider). Returns whether the package published as ENG7-READ-01."""
        self.go(page, "#/package/author", "10-author-empty")
        page.locator('input[aria-label="Choose files to upload"]').set_input_files(
            [str(SAMPLES / name) for name in THREE_PDFS])
        page.get_by_role("button", name="Show what we understood").click()
        self.wait(lambda: page.locator("section[aria-label='What we understood']").count() > 0,
                  "the document preview", 300)
        self.shot(page, "11-author-preview")
        page.get_by_role("button", name="Make the draft").click()
        time.sleep(1)
        self.shot(page, "12-draft-confirm", full=False)
        page.get_by_role("dialog").last.get_by_role("button", name="Make the draft").click()
        self.wait(lambda: any(job.get("kind") == "authoring_draft"
                              and job.get("state") in ("succeeded", "failed")
                              for job in self.jobs()), "the draft job", 900)
        self.go(page, "#/package/review", "13-review-draft")
        for _ in range(30):
            draft = self.get("/api/v1/authoring/draft").get("draft") or {}
            gaps = [gap for gap in list(draft.get("placeholders") or [])
                    + list(draft.get("points_questions") or []) if not gap.get("waiting_on")]
            if not gaps:
                break
            answer = _answer_for(gaps[0])
            if answer is None:
                self.log(f"unanswerable gap {gaps[0]!r}")
                break
            page.reload(wait_until="networkidle")
            self.settle(page)
            page.locator("#answer-value").fill(answer)
            page.get_by_role("button", name="Send the answer").click()
            self.wait(lambda: len(self.get("/api/v1/authoring/draft")
                                  .get("draft", {}).get("placeholders") or []) < len(
                                      list(draft.get("placeholders") or [])), "the answer")
        self.go(page, "#/package/review", "13b-review-answered")
        page.get_by_role("button", name="Approve the package").click()
        time.sleep(1)
        page.get_by_role("dialog").last.get_by_role("button", name="Approve the package").click()
        ok = self.wait(lambda: "Published" in page.locator("main").inner_text(),
                       "the package to publish", 300)
        self.go(page, "#/package/review", "14-after-approve")
        draft = self.get("/api/v1/authoring/draft").get("draft") or {}
        return ok and draft.get("package_id") == "ENG7-READ-01"

    def read_papers(self, page: Any, version: str) -> None:
        self.go(page, f"#/papers?class={self.class_name}", "20-papers-empty")
        self.wait(lambda: page.locator("#papers-version option").count() > 0,
                  "the published test on Papers", 60)
        page.locator("#papers-version").select_option(value=version)
        page.locator("#papers-test").set_input_files(str(SAMPLES / "01-test-paper.pdf"))
        page.locator("#papers-sheets").set_input_files(
            [str(SAMPLES / "answer-sheets" / f"{rank}.pdf") for rank in RANKS])
        time.sleep(1)
        self.shot(page, "21-papers-filled")
        page.get_by_role("button", name="Read the papers").click()
        time.sleep(1)
        self.shot(page, "22-papers-confirm", full=False)
        page.get_by_role("dialog").last.get_by_role("button", name="Read them").click()
        self.wait(lambda: any(job.get("kind") == "paper_intake"
                              and job.get("state") in ("succeeded", "failed")
                              for job in self.jobs()), "the reading job", 900)
        time.sleep(3)
        page.reload()
        self.settle(page)
        self.shot(page, "23-papers-done")

    def start_run(self, page: Any, version: str) -> str | None:
        self.go(page, f"#/run?class={self.class_name}", "30-run-start")
        self.wait(lambda: page.locator("#run-version option").count() > 0, "the test version", 60)
        page.locator("#run-version").select_option(value=version)
        time.sleep(1)
        self.shot(page, "31-run-start-chosen")
        page.get_by_role("button", name="Start a new grading run").click()
        time.sleep(2)
        self.shot(page, "32-run-confirm", full=False)
        page.get_by_role("dialog").last.get_by_role("button", name="Start", exact=True).click()
        self.wait(lambda: any(job.get("kind") == "run" for job in self.jobs()),
                  "the run to register", 120)
        run_jobs = [job for job in self.jobs() if job.get("kind") == "run"]
        run_id = run_jobs[0]["job_id"] if run_jobs else None
        self.log(f"run_id={run_id}")
        return run_id

    def wait_for_run(self, page: Any, run_id: str, limit_s: float = 1800.0) -> None:
        def settled() -> bool:
            job = next((job for job in self.jobs() if job.get("job_id") == run_id), None)
            if job and job.get("state") in ("failed", "blocked", "paused", "interrupted",
                                            "stopped", "cancelled", "succeeded"):
                self.log(f"run state {job.get('state')} {job.get('error')!r}")
                return True
            return False

        deadline = time.monotonic() + limit_s
        tick = 0
        while time.monotonic() < deadline and not settled():
            time.sleep(60)
            tick += 1
            if tick in (2, 6):
                self.go(page, f"#/monitor?class={self.class_name}&run={run_id}",
                        f"33-monitor-progress-{tick}")
        self.go(page, f"#/monitor?class={self.class_name}&run={run_id}", "34-monitor-done")

    def ensure_class_from_file(self, page: Any, name: str, roster: Path) -> bool:
        """Create a class from a roster CSV (`walk_extra.py`'s PS9 class)."""
        if self.has_class(name):
            return True
        self.log(f"making the class {name} from {roster.name}")
        self.go(page, "#/class", f"70-class-{name}")
        dialog = self._open_new_class_dialog(page)
        dialog.get_by_label("Class name").fill(name)
        dialog.locator('input[name="consent"][value="synthetic"]').check()
        dialog.get_by_role("button", name="Import a class list").click()
        dialog.get_by_label("Class list file").set_input_files(str(roster))
        time.sleep(1)
        self.shot(page, f"71-class-{name}-import")
        dialog.get_by_role("button", name="Make the class").click()
        return self.wait(lambda: self.has_class(name), f"the class {name}", 60)

    def ps9_drill(self, page: Any) -> None:
        """`walk_extra.py`'s PS9 parking drill: import the exact sample package, read its six
        sheets (three park), and capture Parked. Opt-in because the reading calls the provider."""
        if not self.ensure_class_from_file(page, "ps9-class", PS9_ROSTER):
            return
        self.go(page, "#/package?class=ps9-class", "72-package-ps9")
        page.locator("#import-backup").set_input_files(str(PS9_BACKUP))
        page.get_by_role("button", name="Import the test").click()
        time.sleep(1.5)
        self.shot(page, "73-import-dialog-ps9", full=False)
        page.get_by_role("dialog").last.get_by_role("button", name="Import").click()
        time.sleep(4)
        self.shot(page, "74-after-import-ps9")
        version = next((item.get("published_version_id")
                        for item in self.get("/api/v1/context").get("packages", [])
                        if item.get("package_id") == "PS9-FORCES-01"), None)
        if not version:
            self.log("PS9-FORCES-01 did not publish; stopping the parking drill")
            return
        self.go(page, "#/papers?class=ps9-class", "75-papers-ps9")
        self.wait(lambda: page.locator("#papers-version option").count() > 0, "the PS9 version", 60)
        page.locator("#papers-version").select_option(value=version)
        page.locator("#papers-test").set_input_files(str(PS9_SAMPLES / "01-test-paper.pdf"))
        page.locator("#papers-sheets").set_input_files(
            [str(path) for path in sorted((PS9_SAMPLES / "answer-sheets").glob("*.pdf"))])
        page.get_by_role("button", name="Read the papers").click()
        page.get_by_role("dialog").last.get_by_role("button", name="Read them").click()
        self.wait(lambda: any(job.get("kind") == "paper_intake"
                              and job.get("state") in ("succeeded", "failed")
                              for job in self.jobs()), "the PS9 reading job", 900)
        time.sleep(5)
        page.reload()
        self.settle(page)
        self.shot(page, "76-papers-ps9-parked")
        self.go(page, "#/parked?class=ps9-class", "77-parked")

    def after_run(self, page: Any, run_id: str | None) -> None:
        query = f"?class={self.class_name}&run={run_id}" if run_id else ""
        self.go(page, "#/review/blind" + query, "40-blind-sample")
        if run_id:
            try:
                if self.get(f"/api/v1/monitor?run_id={run_id}").get("blind_sample") == "open":
                    self.log(f"skip blind: {self.action('blind-sample-skip', {'run_id': run_id})}")
            except Exception as error:  # noqa: BLE001
                self.log(f"blind skip failed: {error}")
        time.sleep(2)
        for fragment, name in (
                ("#/review" + query, "41-review"),
                ("#/results" + query, "42-results"),
                ("#/issues" + query, "43-issues"),
                ("#/parked" + query, "44-parked"),
                ("#/jobs" + query, "45-jobs"),
                ("#/logs" + query, "46-logs"),
                ("#/settings" + query, "47-settings"),
                ("#/status" + query, "48-status"),
                ("#/help" + query, "49-help"),
                (f"#/package/examples?class={self.class_name}&package=ENG7-READ-01",
                 "50-mark-examples"),
                ("#/past" + query, "50b-past"),
                ("#/" + query, "51-home-done")):
            self.go(page, fragment, name)
        try:
            self.go(page, "#/results" + query, "52-results-again")
            page.get_by_role("link", name=STUDENTS[0]).first.click()
            self.settle(page)
            self.shot(page, "53-student-detail")
        except Exception as error:  # noqa: BLE001
            self.log(f"student detail: {error}")
        try:
            self.go(page, "#/" + query, "53b-home-for-help")
            page.get_by_role("button", name="Help").first.click()
            time.sleep(1)
            self.shot(page, "54-help-panel", full=False)
        except Exception as error:  # noqa: BLE001
            self.log(f"help panel: {error}")

    def phone(self, browser: Any, run_id: str | None) -> None:
        query = (f"?class={self.class_name}&run={run_id}" if run_id
                 else f"?class={self.class_name}")
        context = browser.new_context(viewport={"width": 390, "height": 844})
        page = context.new_page()
        page.set_default_timeout(15_000)
        try:
            for fragment, name in (("#/", "60-phone-home"),
                                   ("#/results" + query, "61-phone-results"),
                                   ("#/class" + query, "62-phone-class")):
                self.go(page, fragment, name)
        finally:
            context.close()


def _answer_for(gap: dict[str, Any]) -> str | None:
    """The audit's answer chooser for an open draft question."""
    text = " ".join(str(gap.get(key) or "") for key in ("item_id", "prompt", "question"))
    kind = str(gap.get("answer_kind") or "")
    if "approv" in text.lower() or "your name" in text.lower():
        return "Walk Teacher"
    if "floor" in text.lower() or "pass" in text.lower():
        return "6"
    choices = gap.get("options") or gap.get("choices") or []
    if isinstance(choices, list) and choices:
        first = choices[0]
        return str(first.get("value") if isinstance(first, dict) else first)
    if kind in ("number", "integer", "decimal"):
        low = gap.get("answer_min")
        return str(int(low)) if low not in (None, "") else "1"
    if kind in ("text", "string"):
        return "As the rubric says."
    return None


def _step(walk: Walk, name: str):
    def decorate(function):
        def run(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except Exception:  # noqa: BLE001 - the walk continues and records the failure
                walk.fail(name)
                walk.log(f"STEP {name} FAILED\n{traceback.format_exc()}")
                return None
        return run
    return decorate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", help="the console origin, e.g. http://127.0.0.1:8765")
    parser.add_argument("outdir", type=Path, help="where the screenshots and metrics go")
    parser.add_argument("--package-route", choices=("import", "author"), default="import",
                        help="import the shipped backup (default) or draft from the documents")
    parser.add_argument("--skip-run", action="store_true",
                        help="capture the package screens and stop before reading papers "
                             "(no reading or grading spend)")
    parser.add_argument("--ps9", action="store_true",
                        help="also run walk_extra's PS9 parking drill (reads six sheets, calls "
                             "the provider)")
    parser.add_argument("--class-name", default="eng7-class")
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--headful", action="store_true")
    args = parser.parse_args(argv)

    walk = Walk(args.origin, args.outdir, {"width": args.width, "height": args.height},
                class_name=args.class_name)
    with sync_playwright() as driver:
        browser = None
        for channel in ("msedge", "chrome"):
            try:
                browser = driver.chromium.launch(channel=channel, headless=not args.headful)
                break
            except Exception as error:  # noqa: BLE001
                walk.log(f"{channel}: {error}")
        if browser is None:
            walk.log("NO BROWSER: install Edge or Chrome")
            return 2
        context = browser.new_context(viewport=walk.viewport, accept_downloads=True)
        page = context.new_page()
        page.set_default_timeout(15_000)
        try:
            walk.go(page, "#/", "00-home-empty")
            ok = _step(walk, "class")(walk.ensure_class)(page, args.class_name)
            walk.log(f"class ok={ok}")
            if ok is not True:
                walk.fail("class")
            walk.go(page, "#/", "02-home-after-class")
            version = walk.published_version()
            if not version:
                if args.package_route == "author":
                    _step(walk, "author")(walk.author_package)(page)
                else:
                    _step(walk, "import")(walk.import_package)(page)
                version = walk.published_version()
            walk.log(f"version={version}")
            if not version:
                walk.log("NO PUBLISHED VERSION; stopping")
                return 1
            for fragment, name in (("#/package", "15-package"),
                                   ("#/package/view", "16-test-and-rubrics"),
                                   (f"#/class?class={args.class_name}",
                                    "17-class-after-package")):
                walk.go(page, fragment, name)
            if args.skip_run:
                walk.log("SKIP RUN: stopping after the loaded-papers screens are reachable")
                return 1 if walk.failures else 0
            sheets = walk.get(f"/api/v1/papers?cohort_id={args.class_name}").get("sheets") or []
            if len(sheets) < len(STUDENTS):
                _step(walk, "papers")(walk.read_papers)(page, version)
                sheets = walk.get(f"/api/v1/papers?cohort_id={args.class_name}").get("sheets") or []
                if len(sheets) < len(STUDENTS):
                    walk.fail("papers")
            run_jobs = [job for job in walk.jobs() if job.get("kind") == "run"]
            run_id = run_jobs[0]["job_id"] if run_jobs else _step(walk, "run")(
                walk.start_run)(page, version)
            if not run_id:
                walk.fail("run")
            else:
                _step(walk, "monitor")(walk.wait_for_run)(page, run_id)
                _step(walk, "after-run")(walk.after_run)(page, run_id)
            if args.ps9:
                _step(walk, "ps9")(walk.ps9_drill)(page)
            _step(walk, "phone")(walk.phone)(browser, run_id)
            if walk.failures:
                walk.log("WALK FAILED: " + ", ".join(walk.failures))
                return 1
            walk.log("WALK DONE")
            return 0
        finally:
            context.close()
            browser.close()
            walk.log_file.close()


if __name__ == "__main__":
    sys.exit(main())
