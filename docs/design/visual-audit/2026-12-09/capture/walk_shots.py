"""Drive the live console walk (doc 05) and capture full-page screenshots + layout metrics.

Usage: python walk_shots.py <origin> <outdir>
Continues after the class step (already done by hand).
"""
from __future__ import annotations

import json
import sys
import time
import traceback
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(r"C:\Users\manuc\Documents\projects\AgenticTestsEvaluator")
SAMPLES = REPO / "docs" / "live-tests" / "sample-materials" / "pdf" / "ENG7-READ-01"
PKG = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.aehpkg"
SHEETS = ("E7-001-strong", "E7-002-middle", "E7-003-weak", "E7-004-mostly-blank")

ORIGIN = sys.argv[1]
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
PORT = int(ORIGIN.rsplit(":", 1)[1])
METRICS: dict[str, dict] = {}
LOG = open(OUT / "walk.log", "a", encoding="utf-8")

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
    buttons: btns.length, buttonLabels: btns.map(b => b.innerText.trim()).slice(0, 80),
    links: m.querySelectorAll('a').length, inputs: m.querySelectorAll('input,select,textarea').length,
    words: m.innerText.split(/\s+/).filter(Boolean).length,
    images: document.querySelectorAll('img').length, svgs: document.querySelectorAll('svg').length,
    tables: m.querySelectorAll('table').length, details: m.querySelectorAll('details').length,
    fieldsets: m.querySelectorAll('fieldset').length,
    headings: [...m.querySelectorAll('h1,h2,h3,h4')].map(h => h.tagName + ': ' + h.innerText.trim().slice(0, 80)),
    textColors: colors, backgrounds: bgs, fontSizes: sizes, fontWeights: weights, fonts, spacing, radii, borders, btnStyles,
  };
}
"""


def log(msg: str) -> None:
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    LOG.write(line + "\n")
    LOG.flush()


def get(path: str) -> dict:
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def action(slug: str, body: dict) -> dict:
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/v1/actions/{slug}",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def wait(pred, what: str, timeout: float = 120) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            if pred():
                return True
        except Exception as e:  # noqa: BLE001
            log(f"  wait {what}: {e}")
        time.sleep(2)
    log(f"TIMEOUT waiting for {what}")
    return False


def jobs() -> list[dict]:
    return get("/api/v1/jobs")["jobs"]


def settle(page) -> None:
    try:
        page.locator("main h1").first.wait_for(state="visible", timeout=15000)
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:  # noqa: BLE001
        pass
    time.sleep(0.8)


def shot(page, name: str, full: bool = True) -> None:
    try:
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
        METRICS[name] = page.evaluate(METRIC_JS)
        (OUT / "metrics.json").write_text(json.dumps(METRICS, indent=1), encoding="utf-8")
        log(f"shot {name} h={METRICS[name]['pageHeight']} btn={METRICS[name]['buttons']} words={METRICS[name]['words']}")
    except Exception as e:  # noqa: BLE001
        log(f"shot {name} failed: {e}")


def go(page, hash_: str, name: str) -> None:
    page.goto(ORIGIN + "/" + hash_)
    settle(page)
    shot(page, name)


def step(fn):
    def run(*a, **k):
        try:
            return fn(*a, **k)
        except Exception:  # noqa: BLE001
            log(f"STEP {fn.__name__} FAILED\n{traceback.format_exc()}")
            return None
    return run


def dialog(page):
    return page.get_by_role("dialog").last


def answer_for(gap: dict) -> str | None:
    text = " ".join(str(gap.get(k) or "") for k in ("item_id", "prompt", "question"))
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
        lo = gap.get("answer_min")
        return str(int(lo)) if lo not in (None, "") else "1"
    if kind in ("text", "string"):
        return "As the rubric says."
    return None


def draft() -> dict:
    return get("/api/v1/authoring/draft").get("draft") or {}


@step
def authoring(page) -> bool:
    go(page, "#/package/author", "04-author-empty")
    page.locator('input[aria-label="Choose files to upload"]').set_input_files(
        [str(SAMPLES / n) for n in ("01-test-paper.pdf", "02-model-answer.pdf", "03-rubric.pdf")])
    time.sleep(2)
    shot(page, "05-author-files-chosen")
    page.get_by_role("button", name="Show what we understood").click()
    wait(lambda: page.locator("section[aria-label='What we understood']").count() > 0, "preview", 300)
    time.sleep(2)
    shot(page, "06-author-preview")
    page.get_by_role("button", name="Make the draft").click()
    time.sleep(1)
    shot(page, "07-draft-confirm-dialog", full=False)
    dialog(page).get_by_role("button", name="Make the draft").click()
    time.sleep(6)
    shot(page, "08-draft-running")
    go(page, "#/jobs", "09-jobs-while-drafting")
    wait(lambda: any(j.get("kind") == "authoring_draft" and j.get("state") in ("succeeded", "failed")
                     for j in jobs()), "draft job", 900)
    go(page, "#/package/author", "09b-author-after-draft")
    d = draft()
    log(f"draft package_id={d.get('package_id')}")
    go(page, "#/package/review", "10-review-draft")
    first = True
    for _ in range(30):
        served = draft()
        gaps = [g for g in list(served.get("placeholders") or []) + list(served.get("points_questions") or [])
                if not g.get("waiting_on")]
        if not gaps:
            break
        ans = answer_for(gaps[0])
        if ans is None:
            log(f"unanswerable gap {gaps[0]!r}")
            break
        page.reload(wait_until="networkidle")
        settle(page)
        if first:
            shot(page, "10b-review-draft-question")
            first = False
        page.locator("#answer-value").fill(ans)
        page.get_by_role("button", name="Send the answer").click()
        wait(lambda: draft().get("placeholders") != served.get("placeholders")
             or not draft().get("placeholders"), "answer accepted", 120)
    page.reload(wait_until="networkidle")
    settle(page)
    shot(page, "10c-review-draft-answered")
    go(page, "#/package/edit", "11-draft-editor")
    go(page, "#/package/review", "11b-review-again")
    page.get_by_role("button", name="Approve the package").click()
    time.sleep(1)
    shot(page, "12-approve-dialog", full=False)
    dialog(page).get_by_role("button", name="Approve the package").click()
    ok = wait(lambda: "Published" in page.locator("main").inner_text(), "publish", 300)
    shot(page, "13-after-approve")
    return ok and d.get("package_id") == "ENG7-READ-01"


@step
def import_route_b(page) -> None:
    go(page, "#/package", "13r-package-before-import")
    page.locator("main input[type=file]").first.set_input_files(str(PKG))
    page.get_by_role("button", name="Import the test").click()
    time.sleep(1)
    shot(page, "13r-import-dialog", full=False)
    dialog(page).get_by_role("button", name="Import").click()
    time.sleep(4)
    shot(page, "13r-after-import")


def published_version() -> str | None:
    ctx = get("/api/v1/context")
    for p in ctx.get("packages", []):
        if p.get("package_id") == "ENG7-READ-01" and p.get("published_version_id"):
            return p["published_version_id"]
    return None


@step
def package_views(page) -> None:
    go(page, "#/package", "14-package-published")
    page.goto(ORIGIN + "/")
    settle(page)
    page.get_by_role("link", name="Test & rubrics").first.click()
    settle(page)
    shot(page, "15-test-and-rubrics")


@step
def papers(page, version: str) -> None:
    go(page, "#/papers?class=eng7-class", "16-papers-empty")
    wait(lambda: page.locator("#papers-version option").count() > 0, "papers version", 60)
    page.locator("#papers-version").select_option(value=version)
    page.locator("#papers-test").set_input_files(str(SAMPLES / "01-test-paper.pdf"))
    page.locator("#papers-sheets").set_input_files([str(SAMPLES / "answer-sheets" / f"{s}.pdf") for s in SHEETS])
    time.sleep(1)
    shot(page, "17-papers-filled")
    page.get_by_role("button", name="Read the papers").click()
    time.sleep(1)
    shot(page, "18-papers-confirm-dialog", full=False)
    dialog(page).get_by_role("button", name="Read them").click()
    time.sleep(8)
    shot(page, "19-papers-reading")
    wait(lambda: any(j.get("kind") == "paper_intake" and j.get("state") in ("succeeded", "failed") for j in jobs()),
         "reading", 900)
    time.sleep(3)
    page.reload()
    settle(page)
    shot(page, "20-papers-done")
    go(page, "#/class?class=eng7-class", "21-class-after-papers")


@step
def run(page, version: str) -> str | None:
    go(page, "#/run?class=eng7-class", "22-run-start")
    wait(lambda: page.locator("#run-version option").count() > 0, "run version", 60)
    page.locator("#run-version").select_option(value=version)
    time.sleep(1)
    shot(page, "22b-run-start-chosen")
    page.get_by_role("button", name="Start a new grading run").click()
    time.sleep(2)
    shot(page, "23-run-confirm-dialog", full=False)
    dialog(page).get_by_role("button", name="Start", exact=True).click()
    wait(lambda: any(j.get("kind") == "run" for j in jobs()), "run registered", 120)
    run_id = [j for j in jobs() if j.get("kind") == "run"][0]["job_id"]
    log(f"run_id={run_id}")
    time.sleep(10)
    settle(page)
    shot(page, "24-monitor-running")
    go(page, "#/jobs", "25-jobs-running")
    go(page, "#/", "25b-home-running")
    n = 0

    def done() -> bool:
        nonlocal n
        job = next(r for r in jobs() if r.get("job_id") == run_id)
        st = job.get("state")
        if st in ("failed", "blocked", "paused", "interrupted", "stopped", "cancelled", "succeeded"):
            log(f"run state {st} {job.get('error')!r}")
            return True
        return False

    deadline = time.monotonic() + 1800
    while time.monotonic() < deadline and not done():
        time.sleep(60)
        n += 1
        if n in (2, 6):
            go(page, f"#/monitor?class=eng7-class&run={run_id}", f"26-monitor-progress-{n}")
    go(page, f"#/monitor?class=eng7-class&run={run_id}", "27-monitor-done")
    return run_id


@step
def after_run(page, run_id: str) -> None:
    q = f"?class=eng7-class&run={run_id}"
    go(page, "#/review/blind" + q, "28-blind-sample")
    try:
        mon = get(f"/api/v1/monitor?run_id={run_id}")
        if mon.get("blind_sample") == "open":
            log(f"skip blind: {action('blind-sample-skip', {'run_id': run_id})}")
    except Exception as e:  # noqa: BLE001
        log(f"blind skip failed {e}")
    time.sleep(2)
    go(page, "#/review" + q, "29-review")
    go(page, "#/results" + q, "30-results")
    try:
        page.get_by_role("link", name="Ines Moreau").first.click()
        settle(page)
        shot(page, "31-student-detail")
    except Exception as e:  # noqa: BLE001
        log(f"student detail: {e}")
    for h, n in (("#/issues", "32-issues"), ("#/parked", "33-parked"), ("#/jobs", "34-jobs-done"),
                 ("#/logs", "35-logs"), ("#/settings", "36-settings"), ("#/status", "37-system-status"),
                 ("#/help", "38-help"), ("#/past", "39-past-tests"), ("#/", "40-home-done")):
        go(page, h + q, n)
    # Sidebar-named screens whose routes we did not guess.
    for label, n in (("System status", "37b-system-status"), ("Manuals & help", "38b-help"),
                     ("Past tests", "39b-past-tests"), ("Logs", "35b-logs"), ("Parked", "33b-parked")):
        try:
            page.goto(ORIGIN + "/" + q and ORIGIN + "/#/" + q)
            settle(page)
            page.locator("nav").get_by_role("link", name=label, exact=True).first.click()
            settle(page)
            shot(page, n)
        except Exception as e:  # noqa: BLE001
            log(f"{label}: {e}")
    try:
        page.goto(ORIGIN + "/#/" + q)
        settle(page)
        page.get_by_role("button", name="Help").first.click()
        time.sleep(1)
        shot(page, "41-help-panel", full=False)
    except Exception as e:  # noqa: BLE001
        log(f"help panel: {e}")
    try:
        go(page, "#/package" + q, "42-package-after-run")
        page.get_by_role("button", name="Mark examples").first.click()
        settle(page)
        shot(page, "43-mark-examples")
    except Exception as e:  # noqa: BLE001
        log(f"mark examples: {e}")


@step
def mobile(browser, run_id: str | None) -> None:
    ctx = browser.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    q = f"?class=eng7-class&run={run_id}" if run_id else "?class=eng7-class"
    for h, n in (("#/", "50-mobile-home"), ("#/results" + q, "51-mobile-results"), ("#/class" + q, "52-mobile-class")):
        page.goto(ORIGIN + "/" + h + ("" if "?" in h else q))
        settle(page)
        shot(page, n)
    ctx.close()


def main() -> None:
    stage = sys.argv[3] if len(sys.argv) > 3 else "all"
    with sync_playwright() as pw:
        browser = None
        for ch in ("msedge", "chrome"):
            try:
                browser = pw.chromium.launch(channel=ch, headless=True)
                break
            except Exception as e:  # noqa: BLE001
                log(f"{ch}: {e}")
        assert browser
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        page = ctx.new_page()
        page.set_default_timeout(15000)
        go(page, "#/?class=eng7-class", "03-home-after-class")
        version = published_version()
        if not version and stage in ("all", "author"):
            ok = authoring(page)
            log(f"authoring ok={ok}")
            version = published_version()
            if not version:
                import_route_b(page)
                version = published_version()
        log(f"version={version}")
        if not version:
            log("NO VERSION; stopping")
            return
        package_views(page)
        run_id = None
        sheets = get("/api/v1/papers?cohort_id=eng7-class").get("sheets", [])
        if len(sheets) < 4:
            papers(page, version)
        rj = [j for j in jobs() if j.get("kind") == "run"]
        run_id = rj[0]["job_id"] if rj else run(page, version)
        if run_id:
            after_run(page, run_id)
        mobile(browser, run_id)
        log("WALK DONE")


if __name__ == "__main__":
    main()
