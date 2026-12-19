"""TC-UI-80…84 — Papers, Parked, Start a run, Monitor and Jobs/Logs/Issues on the rebuilt
console (T12 of `console_visual_test_plan.md` §3.5, issue #1091).

The oracle for every view is the source read fetched in the same test from the same server
(§2.3), with the seeded world's hand-computed constants beside it:

| Case | What is asserted |
|---|---|
| TC-UI-80 | The three paper steps in order; the test paper never in the answer-sheet list; the reading progress bar equal to the job read with a total of 5; the student pills equal the papers read; the row menu's Give/Remove; **Read the papers** exactly once; the already-in step shows "already in" plus Replace. |
| TC-UI-81 | Three PS9 cards, each with its severity stripe (the warning token) and reason icon; the scanned page's lightbox changes the image scale and Esc closes it; each card's one recommended primary action; **Close as unresolvable** is a danger-ghost trigger opening a danger confirm; the Parked badge is the parked read's own count; no text matches ``recorded as '``. |
| TC-UI-82 | Four tiles; the cost tile's font is the page's largest and at least `3xl`; its value equals the run-start preview's own figure; no `dev-ci`; the start dialog repeats the cost and the "keeps going" sentence with **Start** its one primary; `#run-version` survives. |
| TC-UI-83 | A run in each of running/paused/finished/stopped: five pipeline segments and a per-criterion judges table equal to the run read; no per-student element; Pause/Resume primary from the read's own actions; Stop/Cancel in ⋯ and Delete only stopped; no `Revision \\d`; the container's x/width constant; the finished sample buttons inside 1280×720. |
| TC-UI-84 | Jobs: a progress column, right-aligned tabular numbers, no wrapping, no vertical rules, a "Cost" header, Details/Grade again in ⋯. Logs: tab order with AI decisions selected, a timed and iconed timeline, Copy the full record on a call. Issues: severity-striped rows and filter chips. Monitor/Jobs/Logs agree on the "grading steps" count. |

Isolation (§2.2): a real console on a seeded fixture world behind one loopback port, with the
recorded fixture provider at the seam; no browser case stubs the console's API. Every wait is on
an explicit condition.

**Written ahead: no.** The dependencies (#1067, #1069, #1070, #1071, #1080) are merged, so a
failure here is a behaviour defect, not an expectation to soften.

**Disclosed.** (1) TC-UI-82 compares the cost tile with `/api/v1/run-start-preview`, the read the
screen actually renders; the plan's `papers/estimate` prices page *reading*, not a grading run,
and is reported as a plan wording conflict rather than enforced. (2) TC-UI-80's fixture PDFs have
no recorded page transcript, so the reading job ends `failed`; the bar's total and its value are
still the job read's, and the already-in state is seeded with a real `document` row of kind
`assessment` (the intake's own record), not by a screen stub. (3) The PS9 world offers no grading
run, so TC-E2E-25 proves Farah's paper is assigned and released as hers, not a computed grade.
(4) The sidebar has no Review count badge in this build (FR-UI-73's delta does not specify one),
so the Parked badge is held to the parked read's own count and its 3 → 0 fall; the plan's
"Review badge" wording is reported as a plan/design conflict. (5) The parked lightbox has no
zoom controls inside it; the case measures the card → lightbox scale change and Esc's return,
and reports the absence of an explicit zoom control as the plan's wording versus the built
screen.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfWriter

from tests.support import spa, visual_census as vc, visual_world as vw
from tests.support.console_redesign_world import _close_console_store, _get_json, wait_for_job
from tests.support.visual_screens import card as _card, open_parked as _open_parked
from tests.support.visual_screens import served_ps9 as _served_ps9

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": 720}
WIDTH, HEIGHT = VIEWPORT["width"], VIEWPORT["height"]

#: Fixed ids for the extra runs TC-UI-83 drives to a state. Distinct from VIS's own two.
RUN_STATES = {
    "running": "run-vis-state-running",
    "paused": "run-vis-state-paused",
    "stopped": "run-vis-state-stopped",
}

#: Run-control intervals pinned high so a managed "running" run stays running across the whole
#: browser case: the console projects with the real clock, and the driver lease must not expire
#: while the page is open (seam 3's knob).
_ORCH_KNOBS = {
    "HARNESS_ORCH_DRIVER_TTL_S": "3600",
    "HARNESS_ORCH_PICKUP_DEADLINE_S": "3600",
    "HARNESS_ORCH_NO_HEADWAY_S": "3600",
    "HARNESS_ORCH_MAX_WAIT_S": "3600",
    "HARNESS_ORCH_STEP_DEADLINE_S": "3600",
}


# --- served VIS world ---------------------------------------------------------------------------


@contextmanager
def _served_vis(root: Path, *, teacher_actions: bool = True,
                prepare: Any = None) -> Iterator[dict[str, Any]]:
    """The VIS world behind a real console served with the shipped dev-ci configuration.

    `serve_vis_world` serves the *authoring* composition, whose raw panel tables cannot price a
    run start (TC-UI-82 needs the preview read); the shipped dev-ci file can. `prepare(store,
    world)` mutates the seed before the console starts. `teacher_actions=False` leaves the blind
    sample open, which is TC-UI-83's finished state.
    """
    from aeh.conf import parse_config_document
    from aeh.console import serve_console
    from aeh.store import open_store
    from tests.support.author_vocabulary import RECORDINGS
    from tests.support.eng7_sample import DEV_CI_CONFIG
    from tests.support.env_hygiene import restore_world_env, set_world_env

    for name, value in _ORCH_KNOBS.items():
        set_world_env(name, value)
    set_world_env("HARNESS_PROFILE", "dev-ci")
    set_world_env("HARNESS_FIXTURE_DIR", str(RECORDINGS))
    store = open_store(root / "data")
    world = vw.seed_vis_world(store)
    if prepare is not None:
        prepare(store, world)
    cfg = parse_config_document(DEV_CI_CONFIG.read_text(encoding="utf-8"), "toml")
    try:
        server = serve_console(store=store, run_id=world.run_new, cfg=cfg,
                               config_path=str(DEV_CI_CONFIG))
    except BaseException:
        restore_world_env()
        _close_console_store(store)
        raise
    host, port = server.socket.getsockname()[:2]
    try:
        if teacher_actions:
            vw.apply_teacher_actions(port, world)
        yield {"origin": f"http://{host}:{port}", "port": port, "store": store,
               "world": world, "data_dir": root / "data"}
    finally:
        server.terminate()
        restore_world_env()
        _close_console_store(store)


def _route_url(origin: str, route: str, world: Any, run: str | None = None) -> str:
    query = f"?class={world.cohort_id}" + (f"&run={run}" if run else "")
    return f"{origin}/#{route}{query}"


def _open(page: Any, origin: str, route: str, world: Any, run: str | None = None) -> None:
    """Open a screen fresh. The reload matters: a hash-to-hash `goto` is a same-document
    navigation, so a menu or tab left open on the previous run's screen would carry over."""
    page.goto(_route_url(origin, route, world, run), wait_until="networkidle")
    spa.wait_for_screen(page)
    page.reload(wait_until="networkidle")
    spa.wait_for_screen(page)


def _menu_entries(page: Any, trigger: Any) -> list[str]:
    """Open a ⋯ menu and return its items' names. The portal list is measured after paint, so
    the read waits for the menu element and its items (visibility-independent); a click lost
    while the table re-renders is retried, because the menu's opening is not what is under test,
    its contents are."""
    for _attempt in range(3):
        if trigger.get_attribute("aria-expanded") == "true":
            page.keyboard.press("Escape")
            page.wait_for_function("() => document.querySelectorAll('[role=menu]').length === 0")
        trigger.click()
        try:
            page.locator("[role=menu]").wait_for(state="attached", timeout=4000)
            page.wait_for_function(
                "() => document.querySelectorAll('[role=menuitem]').length > 0", timeout=2000)
        except Exception:
            continue
        entries = [text.strip() for text in page.evaluate(
            "() => Array.from(document.querySelectorAll('[role=menuitem]'))"
            ".map((el) => el.textContent || '')")]
        if entries:
            return entries
    labels = page.evaluate("() => Array.from(document.querySelectorAll('[role=menu]'))"
                           ".map((menu) => menu.getAttribute('aria-label'))")
    return [f"(no menu items; open menus: {labels!r})"]


@contextmanager
def _page(origin: str, timeout: int = 15000) -> Iterator[tuple[Any, Any]]:
    """One browser context with a load-tolerant default timeout: this machine runs several
    workers at once, and every wait is still on an explicit condition."""
    with spa.spa_page(origin, viewport=VIEWPORT) as pair:
        page, log = pair
        page.set_default_timeout(timeout)
        yield page, log


# --- TC-UI-80's world ---------------------------------------------------------------------------


def _prepare_papers(store: Any, world: Any) -> None:
    """Ungraded papers with one parked sheet and one student with no paper.

    The Papers screen's row menu offers **Remove paper** only on an ungraded sheet and **Give to
    another student** only while a student on the list has no paper; the VIS seed grades all four
    and lists a fifth with no paper, so the grading rows are removed here (a fixture state, not a
    screen stub). The parked sheet is a world constant: Keiko's paper, reason `incomplete`.
    """
    # The grading rows are removed with foreign keys off: a work unit is referenced by evidence,
    # verdicts and attempts, and every table's rows go together (the seed's own rows, not a
    # caller's write). `store.data_dir` is the served data folder.
    import sqlite3

    path = Path(store.data_dir) / "cohorts" / f"{world.cohort_id}.sqlite"
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA foreign_keys = OFF")
        for table in ("review_queue", "narrative", "submission_grade", "criterion_score",
                      "decision_prescreen", "evidence", "verdict", "run_attempt",
                      "run_command", "run_transition", "run_lifecycle", "cell_phase",
                      "run_manifest_member", "run_manifest", "work_unit"):
            connection.execute(f"DELETE FROM {table}")
        connection.commit()
    finally:
        connection.close()
    handle = store.cohort(world.cohort_id)
    with handle.transaction() as tx:
        for name in (vw.AMARA, vw.INES, vw.JONAS):
            tx.execute("UPDATE submission SET ingest_status = 'ok', quarantined = 0 "
                       "WHERE submission_id = :s", s=world.submissions[name])
        tx.execute("UPDATE submission SET ingest_status = 'incomplete', quarantined = 1 "
                   "WHERE submission_id = :s", s=world.submissions[vw.KEIKO])


def _make_pdf(path: Path, index: int = 0) -> Path:
    """A blank one-page PDF whose bytes are unique per `index`: the console's keyed upload
    registry treats the same bytes under another file key as a conflict, so four identical
    sheets would stop the batch at the second file."""
    writer = PdfWriter()
    writer.add_blank_page(width=612 + index, height=792 + index)
    with path.open("wb") as stream:
        writer.write(stream)
    return path


def _add_assessment_document(store: Any, world: Any) -> None:
    """Make `cohort_has_test_paper` true the way the intake records one: a `document` row of kind
    `assessment`. The Papers screen must then show the already-in step with Replace."""
    with store.cohort(world.cohort_id).transaction() as tx:
        tx.execute(
            "INSERT INTO document (document_id, submission_id, content_hash, markdown, kind) "
            "VALUES (:d, :s, :h, :m, 'assessment')",
            d="doc-vis-test-paper", s=world.submissions[vw.AMARA], h="sha256:test-paper",
            m="Assessment: ENG7-READ-01")


def _pill(text: str) -> str:
    return text.strip().lower()


#: TC-UI-80's hand constants: the pills the fixture's four papers and one missing-paper
#: student must read (VIS has four papered students and Luis with none; Keiko's paper is parked).
EXPECTED_PILLS = {vw.AMARA: "read", vw.INES: "read", vw.JONAS: "read",
                  vw.KEIKO: "parked", vw.LUIS: "no paper"}

#: TC-UI-82's hand constants, from the seeded world and the shipped dev-ci fixture config: four
#: gradable papers, the ENG7 test's three questions, its one judge seat, and the preview's own
#: per-call price (0.001008 -> "< $0.01" under `formatMoney`).
EXPECTED_TILES = {"Papers to grade": "4", "Questions": "3", "Graders": "1"}
EXPECTED_COST_TEXT = "< $0.01"

#: TC-UI-83's hand constants for the VIS rA2 seed (44 score units; 16 cells; 4 papers), copied
#: unchanged onto the three driven runs.
EXPECTED_PIPELINE = ((0, 0), (0, 0), (44, 44), (0, 16), (0, 4))
EXPECTED_PIPELINE_LABELS = ("Read answers", "First grading", "Second opinions", "Combine",
                            "Write feedback")
EXPECTED_CRITERIA_COUNTS = ((4, 4), (3, 3), (3, 3), (3, 3))
#: The plan's state → primary decision table (running Pause, paused Resume); a stopped run is
#: resumable under the shipped lifecycle, and a finished run has no startable control.
EXPECTED_PRIMARY = {"finished": None, "running": "Pause", "paused": "Resume",
                    "stopped": "Resume"}

#: TC-UI-84's hand constant for the rA2 run's "grading steps" count on all three screens.
EXPECTED_RUN_STEPS = (44, 44)


def test_tc_ui_80_load_papers(tmp_path):
    """TC-UI-80 (FR-UI-85): the three steps, separate files, the reading progress and the
    corrected statuses, all against the papers read and the job read."""
    test_pdf = _make_pdf(tmp_path / "ENG7-test-paper.pdf", 0)
    sheet_pdfs = [_make_pdf(tmp_path / f"ENG7-sheet-{index}.pdf", index + 1)
                  for index in range(4)]
    problems: list[str] = []
    with _served_vis(tmp_path, prepare=_prepare_papers) as served:
        origin, port, store, world = (served["origin"], served["port"], served["store"],
                                      served["world"])
        with _page(origin) as (page, _log):
            _open(page, origin, "/papers", world)

            # The three steps, in document order.
            positions = page.evaluate(
                """() => ['papers-version', 'papers-test', 'papers-sheets'].map((id) => {
                       const el = document.getElementById(id);
                       return el === null ? null
                         : Array.prototype.indexOf.call(document.querySelectorAll('[id]'), el);
                   })""")
            if any(value is None for value in positions):
                problems.append(f"the three paper steps are not all present: {positions}")
            elif positions != sorted(positions):
                problems.append(f"the paper steps are out of order: {positions}")
            if page.get_by_role("button", name="Read the papers", exact=True).count() != 1:
                problems.append("Read the papers is not shown exactly once")
            if page.locator("#papers-sheets").get_attribute("multiple") is None:
                problems.append("the answer-sheet dropzone does not take several files")

            # The test paper and the answer sheets are separate lists.
            page.locator("#papers-test").set_input_files(str(test_pdf))
            page.locator("#papers-sheets").set_input_files([str(p) for p in sheet_pdfs])
            test_zone = page.locator("#papers-test").locator(
                "xpath=ancestor::div[contains(@class,'kit-dropzone-field')]")
            sheet_zone = page.locator("#papers-sheets").locator(
                "xpath=ancestor::div[contains(@class,'kit-dropzone-field')]")
            test_names = test_zone.locator(".file-name").all_inner_texts()
            sheet_names = sheet_zone.locator(".file-name").all_inner_texts()
            if test_pdf.name not in test_names:
                problems.append(f"the test paper is not in its own list: {test_names}")
            if test_pdf.name in sheet_names:
                problems.append(f"the test paper appears in the answer-sheet list: {sheet_names}")
            expected_sheets = [path.name for path in sheet_pdfs]
            if sorted(sheet_names) != sorted(expected_sheets):
                problems.append(f"answer-sheet list {sheet_names} != chosen {expected_sheets}")

            # The status pills are the papers read's own statuses.
            papers = _get_json(port, f"/api/v1/papers?cohort_id={world.cohort_id}")
            by_submission = {sheet["submission_id"]: sheet for sheet in papers["sheets"]}
            if sum(1 for sheet in papers["sheets"] if sheet["parked"]) != 1:
                problems.append(f"fixture: the papers read parks {papers['sheets']!r}")
            rows = page.locator("table.data-table tbody tr")
            if rows.count() != len(papers["students"]):
                problems.append(f"{rows.count()} student rows for {len(papers['students'])} students")
            for student in papers["students"]:
                row = rows.filter(has_text=student["full_name"]).first
                pill = _pill(row.locator(".badge.pill").first.inner_text())
                sheet = by_submission.get(student["submission_id"])
                if sheet is None:
                    expected = "no paper"
                elif sheet["parked"]:
                    expected = "parked"
                else:
                    expected = "read"
                if not pill.startswith(expected):
                    problems.append(
                        f"{student['full_name']}: pill {pill!r} does not read {expected!r} "
                        f"from the papers read")
            # The hand constants beside the read (plan §2.3): a read and screen wrong together
            # still fail.
            for name, expected in EXPECTED_PILLS.items():
                pill = _pill(rows.filter(has_text=name).first.locator(".badge.pill").first
                             .inner_text())
                if not pill.startswith(expected):
                    problems.append(f"{name}: the pill is {pill!r}, not the world's {expected!r}")

            # The row ⋯ menu: Give and Remove, both on an ungraded, matched paper.
            menu_row = rows.filter(has_text=vw.AMARA).first
            entries = _menu_entries(
                page, menu_row.get_by_role("button", name=re.compile("More actions")))
            if "Give to another student" not in entries:
                problems.append(f"the row menu has no Give to another student: {entries}")
            if "Remove paper" not in entries:
                problems.append(f"the row menu has no Remove paper: {entries}")
            page.keyboard.press("Escape")

            # Read the papers -> the confirmation -> Read them; the progress bar is the job read.
            page.get_by_role("button", name="Read the papers", exact=True).click()
            dialog = page.locator("dialog[open]")
            dialog.wait_for()
            dialog.get_by_role("button", name="Read them").click()
            bar = page.get_by_role("progressbar", name="Papers read")
            bar.wait_for()
            jobs = _get_json(port, "/api/v1/jobs")
            intake = [job for job in jobs["jobs"] if job["kind"] == "paper_intake"]
            if len(intake) != 1:
                problems.append(f"expected one paper-intake job, found {intake!r}")
            else:
                job = wait_for_job(port, intake[0]["job_id"])
                done, total = job["progress"]["done"], job["progress"]["total"]
                if total != 5:
                    problems.append(f"the reading job's total is {total!r}, not 5")
                expected_text = f"{done if done is not None else 0} of {total} done"
                page.wait_for_function(
                    "(text) => (document.querySelector('progress[aria-label=\"Papers read\"]')"
                    "?.parentElement?.innerText || '').includes(text)", arg=expected_text)
                shown = bar.locator("xpath=..").inner_text()
                if expected_text not in shown:
                    problems.append(f"the progress bar {shown!r} does not show {expected_text!r}")
                graphic = page.evaluate(
                    """() => { const el = document.querySelector(
                           'progress[aria-label="Papers read"]');
                       return el === null ? null : {value: el.value, max: el.max}; }""")
                if graphic != {"value": done if done is not None else 0, "max": total}:
                    problems.append(f"the progress element is {graphic!r}, the job read "
                                    f"{done!r} of {total!r}")

            # Once the test paper is in, the step shows "already in" plus Replace, still between
            # the version and the answer sheets.
            _add_assessment_document(store, world)
            page.reload(wait_until="networkidle")
            spa.wait_for_screen(page)
            already = page.locator(".papers-already-in")
            if already.count() != 1:
                problems.append("the test-paper step does not show an already-in state")
            else:
                text = already.inner_text().lower()
                if "already in" not in text:
                    problems.append(f"the already-in step says {text!r}")
                if not re.search(r"replace", text):
                    problems.append(f"the already-in step offers no Replace: {text!r}")
                positions = page.evaluate(
                    """() => {
                           const all = Array.prototype.slice.call(document.querySelectorAll('*'));
                           const at = (selector) => {
                             const el = document.querySelector(selector);
                             return el === null ? null : all.indexOf(el);
                           };
                           return [at('#papers-version'), at('.papers-already-in'),
                                   at('#papers-sheets')];
                       }""")
                if any(value is None for value in positions) or positions != sorted(positions):
                    problems.append(f"the already-in step is not between version and sheets: {positions}")

    assert not problems, "TC-UI-80:\n  " + "\n  ".join(problems)


# --- TC-UI-81 -----------------------------------------------------------------------------------


def test_tc_ui_81_parked_papers(tmp_path, monkeypatch):
    """TC-UI-81 (FR-UI-85, R64): the card contract, the lightbox, the one recommended primary,
    the danger-ghost close, the separate Parked badge and no raw recorded state."""
    problems: list[str] = []
    warning = vc.colour_tokens()["warning"]
    with _served_ps9(tmp_path, monkeypatch) as served:
        origin, port = served["origin"], served["port"]
        parked = _get_json(port, "/api/v1/parked")
        with _page(origin) as (page, _log):
            _open_parked(page, origin)
            cards = page.locator("li.parked-card")
            if parked["counts"]["total"] != 3 or cards.count() != 3:
                problems.append(f"{cards.count()} cards for {parked['counts']['total']} parked")

            for index in range(cards.count()):
                card = cards.nth(index)
                styles = card.evaluate(
                    """el => { const s = getComputedStyle(el);
                        return [s.borderLeftStyle, s.borderLeftWidth, s.borderLeftColor]; }""")
                style, width, colour = styles
                rgb = tuple(int(part) for part in re.findall(r"\d+", colour)[:3])
                if style != "solid" or width != "4px" or rgb != warning:
                    problems.append(f"card {index} stripe is {styles!r}, not the warning token")
                if card.locator(".parked-reason svg.lucide-triangle-alert").count() != 1:
                    problems.append(f"card {index} does not carry the warning reason icon")

            # Every card with a scan opens it in a lightbox; the known crop must be in the
            # oracle, so losing it is a failure rather than an empty loop. The image scales up
            # in the lightbox, and Esc returns it to the card's scale.
            scanned = [entry for entry in parked["parked"] if entry["crops"]]
            if not scanned:
                problems.append("the parked read keeps no scan to open in the lightbox")
            for entry in scanned:
                marker = entry["matched_name"] or "No student could be matched"
                card = _card(page, marker)
                thumb = card.locator(".parked-crop img")
                before = thumb.bounding_box()
                if before is None:
                    problems.append(f"{marker}: no scanned-page thumbnail")
                    continue
                card.get_by_role("button", name="Open the scanned page larger").click()
                dialog = page.locator("dialog[open]")
                dialog.wait_for()
                big = dialog.locator("img.parked-lightbox").bounding_box()
                if big is None or big["height"] <= before["height"]:
                    problems.append(f"{marker}: the lightbox does not enlarge the scan")
                page.keyboard.press("Escape")
                dialog.wait_for(state="detached")
                after = thumb.bounding_box()
                if after is None or abs(after["height"] - before["height"]) > 1:
                    problems.append(f"{marker}: Esc did not return the scan to its card scale")

            # FR-UI-85: each card's reason has exactly one recommended primary action. The
            # served read does not name which action a reason recommends, so this case holds
            # the count (the plan's own number); the drill cases hold the resolutions.
            for entry in parked["parked"]:
                marker = entry["matched_name"] or "No student could be matched"
                primaries = _card(page, marker).locator("button.button-primary")
                if primaries.count() != 1:
                    problems.append(
                        f"{marker}: {primaries.count()} primary actions, not exactly one")

            # Close as unresolvable is a danger-ghost trigger opening a danger confirm.
            close = page.get_by_role("button", name="Close as unresolvable").first
            classes = close.get_attribute("class") or ""
            if "button-danger-ghost" not in classes:
                problems.append(f"Close as unresolvable is {classes!r}, not danger-ghost")
            close.click()
            dialog = page.locator("dialog[open]")
            dialog.wait_for()
            if "dialog-danger" not in (dialog.get_attribute("class") or ""):
                problems.append("Close as unresolvable opened a non-danger confirm")
            dialog.get_by_role("button", name="Cancel").click()

            # The sidebar's Parked badge is the parked read's own count.
            toggle = page.get_by_role("button", name=re.compile(r"^Operations"))
            if toggle.get_attribute("aria-expanded") != "true":
                toggle.click()
            badge = page.locator('[data-field="sidebar.counts.parked"]')
            if badge.count() != 1 or badge.inner_text().strip() != str(parked["counts"]["total"]):
                problems.append(f"the sidebar Parked badge does not read {parked['counts']['total']}")

            text = page.locator("main").inner_text()
            if "recorded as '" in text:
                problems.append("the page shows a raw `recorded as '...'` state")

    assert not problems, "TC-UI-81:\n  " + "\n  ".join(problems)


# --- TC-UI-82 -----------------------------------------------------------------------------------


def _format_money(amount: str | None) -> str:
    """`formatMoney` from `ui/src/components/ui/format.tsx`, the cost tile's own rendering."""
    if amount is None:
        return "—"
    value = float(amount)
    if value > 0 and value < 0.005:
        return "< $0.01"
    cents = math.floor(abs(value) * 100 + 0.5)
    return f"{'-' if value < 0 else ''}${cents / 100:.2f}"


def test_tc_ui_82_start_a_run(tmp_path):
    """TC-UI-82 (FR-UI-86): four tiles with the cost as the hero, its value the preview read's,
    no deployment id, and the confirmation's repeated figure and one primary."""
    problems: list[str] = []
    with _served_vis(tmp_path) as served:
        origin, port, world = served["origin"], served["port"], served["world"]
        state = _get_json(port, "/api/v1/run-start-state?run_id=" + world.run_new)
        preview = _get_json(
            port, f"/api/v1/run-start-preview?cohort_id={world.cohort_id}"
                  f"&package_version={world.package_version_id}&profile={state['profile']}")
        expected_cost = _format_money(preview["estimate"])
        with _page(origin) as (page, _log):
            _open(page, origin, "/run", world, run=world.run_new)

            tiles = page.locator(".run-tiles > *")
            if tiles.count() != 4:
                problems.append(f"{tiles.count()} tiles, not four")
            labels = [text.strip() for text in page.locator(".run-tile-label").all_inner_texts()]
            values = [text.strip() for text in page.locator(".run-tile-value").all_inner_texts()]
            if labels != list(EXPECTED_TILES):
                problems.append(f"the non-cost tiles are labelled {labels!r}, not "
                                f"{list(EXPECTED_TILES)!r}")
            if values != list(EXPECTED_TILES.values()):
                problems.append(f"the tile values are {values!r}, not "
                                f"{list(EXPECTED_TILES.values())!r}")
            font = page.evaluate(
                """() => {
                       const cost = document.querySelector('.run-cost-value');
                       if (cost === null) return null;
                       const main = document.querySelector('main');
                       let largest = 0;
                       for (const el of main.querySelectorAll('*')) {
                         const box = el.getBoundingClientRect();
                         if (box.width <= 0 || box.height <= 0) continue;
                         if ((el.textContent || '').trim() === '') continue;
                         largest = Math.max(largest, parseFloat(getComputedStyle(el).fontSize));
                       }
                       return {cost: parseFloat(getComputedStyle(cost).fontSize), largest};
                   }""")
            if font is None:
                problems.append("the estimated-cost tile has no value element")
            else:
                if font["cost"] < 30:  # `3xl` is 1.875rem
                    problems.append(f"the cost's font is {font['cost']}px, under 3xl (30px)")
                if abs(font["cost"] - font["largest"]) > 0.5:
                    problems.append(f"the cost's font {font['cost']} is not the page's largest "
                                    f"({font['largest']})")
            cost_text = page.locator(".run-cost-value").first.inner_text().strip()
            if cost_text != expected_cost:
                problems.append(f"the cost tile {cost_text!r} != the preview read {expected_cost!r}")
            if cost_text != EXPECTED_COST_TEXT:
                problems.append(f"the cost tile {cost_text!r} != the world's hand constant "
                                f"{EXPECTED_COST_TEXT!r}")
            if "dev-ci" in page.locator("main").inner_text().lower():
                problems.append("the screen shows the deployment profile id 'dev-ci'")
            if page.locator("#run-version").count() != 1:
                problems.append("#run-version is not kept")

            page.get_by_role("button", name="Start a new grading run").click()
            dialog = page.locator("dialog[open]")
            dialog.wait_for()
            dialog_text = dialog.inner_text()
            if expected_cost not in dialog_text:
                problems.append(f"the dialog does not repeat the cost {expected_cost!r}")
            if "The run keeps going if you close the browser." not in dialog_text:
                problems.append("the dialog omits the keeps-going sentence")
            primaries = dialog.locator("button.button-primary")
            if primaries.count() != 1 or primaries.first.inner_text().strip() != "Start":
                problems.append(f"the dialog's primaries are {primaries.all_inner_texts()!r}")
            inert = page.evaluate(
                "() => { const el = document.querySelector('main button.button-primary');"
                " return el === null ? null : el.closest('[inert]') !== null; }")
            if inert is not True:
                problems.append("the page behind the modal is not inert")
            dialog.get_by_role("button", name="Cancel").click()

    assert not problems, "TC-UI-82:\n  " + "\n  ".join(problems)


# --- TC-UI-83 -----------------------------------------------------------------------------------


def _copy_run_units(store: Any, cohort_id: str, source: str, target: str) -> None:
    """Give a driven run the same work-unit rows as the VIS run, so the pipeline and the
    per-criterion table have the counts a real run would show."""
    handle = store.cohort(cohort_id)
    columns = [row["name"] for row in handle.query("PRAGMA table_info(work_unit)")]
    with handle.transaction() as tx:
        rows = list(tx.execute("SELECT * FROM work_unit WHERE run_id = :r", r=source))
        for row in rows:
            data = dict(row)
            data["work_id"] = f"{target}-{data['work_id']}"
            data["run_id"] = target
            tx.execute(
                "INSERT INTO work_unit (" + ", ".join(columns) + ") VALUES ("
                + ", ".join(":" + column for column in columns) + ")", **data)


def _prepare_monitor_states(store: Any, world: Any) -> None:
    """One managed run in each of running, paused and stopped through M-ORCH's own commands,
    carrying the VIS run's units. The finished state is VIS's own completed run."""
    from aeh.orch import Orchestrator, RunKey
    from tests.support.live_orch_world import cfg_for

    orchestrator = Orchestrator(store)  # the real clock `run_truth` also projects with
    for state, run_id in RUN_STATES.items():
        orchestrator.create_run(world.cohort_id, world.package_version_id,
                                cfg_for(world.cohort_id), run_id=run_id)
        key = RunKey(world.cohort_id, run_id)
        assert orchestrator.command(key, "start", f"{run_id}-start", 0).accepted
        if state == "running":
            orchestrator.acquire_driver(key, f"driver-{run_id}")
        elif state == "paused":
            status = orchestrator.status(key)
            assert orchestrator.command(key, "pause", f"{run_id}-pause", status.revision).accepted
        else:
            status = orchestrator.status(key)
            assert orchestrator.command(key, "stop", f"{run_id}-stop", status.revision).accepted
        _copy_run_units(store, world.cohort_id, world.run_new, run_id)


def _inside(box: dict | None) -> bool:
    return box is not None and box["x"] >= 0 and box["y"] >= 0 and \
        box["x"] + box["width"] <= WIDTH and box["y"] + box["height"] <= HEIGHT


def test_tc_ui_83_monitor_a_run(tmp_path):
    """TC-UI-83 (FR-UI-87, R63): the pipeline and judges table from the run read, no
    per-student figure, the contextual controls, an unnumbered status header and the same
    container in all four states, with the finished sample inside the fold."""
    problems: list[str] = []
    with _served_vis(tmp_path, teacher_actions=False, prepare=_prepare_monitor_states) as served:
        origin, port, world = served["origin"], served["port"], served["world"]
        runs = {"finished": world.run_new, **RUN_STATES}
        boxes: dict[str, dict] = {}
        with _page(origin) as (page, _log):
            for state, run_id in runs.items():
                read = _get_json(port, f"/api/v1/monitor?run_id={run_id}")
                _open(page, origin, "/monitor", world, run=run_id)

                boxes[state] = page.locator("main").bounding_box() or {}

                stages = page.locator("ol.monitor-stages > li")
                if stages.count() != 5:
                    problems.append(f"{state}: {stages.count()} pipeline segments, not 5")
                stage_labels = [text.strip() for text in
                                page.locator(".monitor-stage-label").all_inner_texts()]
                if stage_labels != list(EXPECTED_PIPELINE_LABELS):
                    problems.append(f"{state}: the stage labels are {stage_labels!r}")
                for index, stage in enumerate(read["pipeline"]):
                    shown = stages.nth(index).locator(".monitor-stage-detail").inner_text().strip()
                    expected = f"{stage['done']} of {stage['total']} grading steps"
                    if shown != expected:
                        problems.append(f"{state}: segment {index} {shown!r} != {expected!r}")
                    hand = EXPECTED_PIPELINE[index] if index < len(EXPECTED_PIPELINE) else None
                    if hand is not None and (stage["done"], stage["total"]) != hand:
                        problems.append(f"{state}: segment {index} is "
                                        f"{stage['done']} of {stage['total']}, not the world's "
                                        f"{hand[0]} of {hand[1]}")

                rows = page.locator("section.monitor-criteria tbody tr")
                if rows.count() != len(read["criteria"]):
                    problems.append(f"{state}: {rows.count()} criterion rows for "
                                    f"{len(read['criteria'])} in the read")
                for index, criterion in enumerate(read["criteria"]):
                    cells = [text.strip() for text in
                             rows.nth(index).locator("th, td").all_inner_texts()]
                    if (cells[0] != criterion["label"]
                            or int(cells[1]) != criterion["judges_done"]
                            or int(cells[2]) != criterion["judges_total"]):
                        problems.append(f"{state}: criterion {index} {cells!r} != {criterion!r}")
                    hand = EXPECTED_CRITERIA_COUNTS[index] \
                        if index < len(EXPECTED_CRITERIA_COUNTS) else None
                    if hand is not None and (criterion["judges_done"],
                                             criterion["judges_total"]) != hand:
                        problems.append(f"{state}: criterion {index} is "
                                        f"{criterion['judges_done']} of "
                                        f"{criterion['judges_total']}, not the world's "
                                        f"{hand[0]} of {hand[1]}")

                # R63: no element is per student — not the page, not a bar, not a row.
                names = set(vw.ROSTER)
                main_text = page.locator("main").inner_text()
                for name in names:
                    if name in main_text:
                        problems.append(f"{state}: the page names {name!r}")
                labels = page.evaluate(
                    "() => Array.from(document.querySelectorAll('[role=progressbar]'))"
                    ".map((el) => el.getAttribute('aria-label') || '')")
                for label in labels:
                    if any(name in label for name in names):
                        problems.append(f"{state}: a progress bar is labelled {label!r}")
                for index in range(page.locator("main tbody tr").count()):
                    row_text = page.locator("main tbody tr").nth(index).inner_text()
                    if any(name in row_text for name in names):
                        problems.append(f"{state}: a table row names a student: {row_text!r}")

                # FR-UI-87: the contextual primary is Pause while the run works and Resume
                # when it waits — the plan's state table, not the read under test.
                expected_primary = EXPECTED_PRIMARY[state]
                primary = page.locator(".monitor-status-actions .button-primary")
                if expected_primary is None:
                    if primary.count() != 0:
                        problems.append(f"{state}: a primary is shown with no startable control")
                elif primary.count() != 1 or primary.first.inner_text().strip() != expected_primary:
                    problems.append(f"{state}: the primary is {primary.all_inner_texts()!r}, "
                                    f"not {expected_primary!r} for the state")

                trigger = page.locator(".monitor-status-actions").get_by_role(
                    "button", name="More options")
                entries: list[str] = []
                if trigger.count() > 0:
                    entries = _menu_entries(page, trigger.first)
                    page.keyboard.press("Escape")
                if state in ("running", "paused"):
                    for name in ("Stop", "Cancel"):
                        if name not in entries:
                            problems.append(f"{state}: the ⋯ menu has no {name}: {entries}")
                if ("Delete" in entries) != (state == "stopped"):
                    problems.append(f"{state}: Delete in ⋯ is {('Delete' in entries)}, "
                                    f"expected only in stopped; menu {entries}")

                if re.search(r"Revision \d", main_text):
                    problems.append(f"{state}: the page shows a Revision number")

                if state == "finished":
                    if read.get("blind_sample") != "open":
                        problems.append("the finished run's blind sample is not open")
                    for name in ("Mark the sample", "Skip and see results"):
                        button = page.get_by_role("button", name=name)
                        if button.count() != 1 or not _inside(button.first.bounding_box()):
                            problems.append(f"the finished sample's {name!r} is not inside the fold")

        reference = boxes.get("finished") or {}
        for state, box in boxes.items():
            if abs(box.get("x", 0) - reference.get("x", 0)) > 1 or \
                    abs(box.get("width", 0) - reference.get("width", 0)) > 1:
                problems.append(f"{state}: the container's x/width {box!r} move from "
                                f"{reference!r}")

    assert not problems, "TC-UI-83:\n  " + "\n  ".join(problems)


# --- TC-UI-84 -----------------------------------------------------------------------------------


def _append_ai_call(data_dir: Path, world: Any) -> None:
    """One journaled grading call through the journal's own sink (`JsonlCallJournal.append`),
    so the AI-calls tab has a recorded call whose panels carry **Copy the full record**."""
    from aeh.prov.journal import CallRecord, JsonlCallJournal

    sink = JsonlCallJournal(data_dir)
    sink.append(CallRecord(
        call_id=f"call-{world.run_new}-C_Q2", attempt=1, at="2026-12-09T18:00:02+00:00",
        kind="ai_judge", cohort_id=world.cohort_id, run_id=world.run_new,
        work_id=f"wu-{world.run_new}-Q2", submission_id=world.submissions[vw.AMARA],
        criterion_id="C_Q2", package_id=world.package_id, model="gpt-6-luna@recorded",
        resolved_build="gpt-6-luna@recorded",
        request=[["instructions", "Mark this answer's band."],
                 ["question", "Why does Tomas keep the lamp burning?"]],
        response="limited — the answer repeats the passage without a reason.",
        outcome="ok", error=None, tokens_in=120, tokens_out=40, latency_ms=900,
        cost="0.0007"))


def _prepare_jobs_logs_issues(store: Any, world: Any) -> None:
    """One parked paper so the Issues screen has a severity-striped row, and one journaled call
    so the AI-calls tab has its Copy the full record control."""
    with store.cohort(world.cohort_id).transaction() as tx:
        tx.execute("UPDATE submission SET ingest_status = 'incomplete', quarantined = 1 "
                   "WHERE submission_id = :s", s=world.submissions[vw.KEIKO])
    _append_ai_call(store.data_dir, world)


def _run_progress(port: int, run_id: str) -> tuple[int, int]:
    jobs = _get_json(port, "/api/v1/jobs")
    job = next(job for job in jobs["jobs"] if job["job_id"] == run_id)
    return int(job["progress"]["done"] or 0), int(job["progress"]["total"])


def _grading_steps_in(text: str) -> tuple[int, int] | None:
    match = re.search(r"(\d+) of (\d+) grading steps", text)
    return (int(match.group(1)), int(match.group(2))) if match else None


def test_tc_ui_84_jobs_logs_issues(tmp_path):
    """TC-UI-84 (FR-UI-88): the jobs table's record shape, the logs' tabs and timeline, the
    issues' severity rows and chips, and one grading-steps count across the three screens."""
    problems: list[str] = []
    with _served_vis(tmp_path, prepare=_prepare_jobs_logs_issues) as served:
        origin, port, world = served["origin"], served["port"], served["world"]
        done, total = _run_progress(port, world.run_new)
        if (done, total) != EXPECTED_RUN_STEPS:
            problems.append(f"the rA2 job reads {done} of {total}, not the world's "
                            f"{EXPECTED_RUN_STEPS[0]} of {EXPECTED_RUN_STEPS[1]}")
        with _page(origin) as (page, _log):
            # --- Jobs ---
            _open(page, origin, "/jobs", world)
            rows = page.locator("tr.job-row")
            if rows.count() < 2:
                problems.append(f"{rows.count()} job rows")
            for index in range(rows.count()):
                row = rows.nth(index)
                cells = row.locator("th, td")
                for cell_index in range(cells.count()):
                    cell = cells.nth(cell_index)
                    text = cell.inner_text().strip()
                    if "\n" in text:
                        problems.append(f"job row {index} cell {cell_index} wraps: {text!r}")
                    # The no-wrap rule is the table's own (`white-space: nowrap`); the cell's
                    # box is taller than a text line because the actions cell holds buttons.
                    white = cell.evaluate("el => getComputedStyle(el).whiteSpace")
                    if white != "nowrap":
                        problems.append(f"job row {index} cell {cell_index} can wrap: {white!r}")
                    styles = cell.evaluate(
                        """el => { const s = getComputedStyle(el);
                            return [s.borderLeftWidth, s.borderRightWidth]; }""")
                    if styles != ["0px", "0px"]:
                        problems.append(f"job row {index} cell {cell_index} has vertical "
                                        f"rules: {styles!r}")
                progress = row.locator('td[data-label="Progress"]')
                if progress.count() != 1 or progress.locator("[role=progressbar]").count() != 1:
                    problems.append(f"job row {index} has no single progress bar")
                numeric = row.locator("td.numeric")
                if numeric.count() < 3:
                    problems.append(f"job row {index} has {numeric.count()} numeric cells")
                for numeric_index in range(numeric.count()):
                    styles = numeric.nth(numeric_index).evaluate(
                        """el => { const s = getComputedStyle(el);
                            return [s.textAlign, s.fontVariantNumeric]; }""")
                    if styles[0] != "right" or "tabular-nums" not in styles[1]:
                        problems.append(f"job row {index} numeric cell is {styles!r}")
            headers = [text.strip() for text in page.locator("table.jobs-table thead th")
                       .all_inner_texts()]
            if "Cost" not in headers:
                problems.append(f"the cost header is not 'Cost': {headers}")

            run_row = rows.filter(has_text=f"{done} of {total} grading steps").first
            entries = _menu_entries(page, run_row.get_by_role("button", name="More options"))
            page.keyboard.press("Escape")
            for name in ("Details", "Grade again"):
                if name not in entries:
                    problems.append(f"the job row's ⋯ menu has no {name}: {entries}")

            jobs_steps = _grading_steps_in(run_row.inner_text())
            if jobs_steps != (done, total):
                problems.append(f"Jobs shows {jobs_steps}, the read {done, total}")

            # --- Logs ---
            _open(page, origin, "/logs", world, run=world.run_new)
            tabs = [text.strip() for text in page.get_by_role("tab").all_inner_texts()]
            if tabs != ["AI decisions", "Run log", "AI calls"]:
                problems.append(f"the tab order is {tabs!r}")
            selected = page.locator('[role=tab][aria-selected="true"]')
            if selected.count() != 1 or selected.first.inner_text().strip() != "AI decisions":
                problems.append("AI decisions is not the selected tab by default")

            page.get_by_role("tab", name="Run log").click()
            events = page.locator(".log-row")
            events.first.wait_for()
            if events.count() == 0:
                problems.append("the Run log shows no timeline events")
            for index in range(events.count()):
                event = events.nth(index)
                when = event.locator(".log-at").inner_text().strip()
                if when == "":
                    problems.append(f"run-log event {index} has no time")
                if event.locator(".timeline-dot svg").count() != 1:
                    problems.append(f"run-log event {index} has no icon")
            logs_steps = _grading_steps_in(page.locator(".logs-progress").inner_text())
            if logs_steps != (done, total):
                problems.append(f"Logs shows {logs_steps}, the read {done, total}")

            page.get_by_role("tab", name="AI calls").click()
            call = page.locator(".ai-call-row").first
            call.wait_for()
            call.locator("summary").click()
            if call.get_by_role("button", name="Copy the full record").count() < 1:
                problems.append("the AI-calls panel lost its Copy the full record control")

            # --- Issues ---
            _open(page, origin, "/issues", world, run=world.run_new)
            cards = page.locator("li.issue-card")
            issues = _get_json(port, f"/api/v1/issues?run_id={world.run_new}")["issues"]
            if cards.count() != len(issues) or cards.count() == 0:
                problems.append(f"{cards.count()} issue cards for {len(issues)} issues")
            for index in range(cards.count()):
                card = cards.nth(index)
                if "issue-card-warning" not in (card.get_attribute("class") or ""):
                    problems.append(f"issue card {index} is not severity-striped")
                width = card.evaluate("el => getComputedStyle(el).borderLeftWidth")
                if width in ("0px", ""):
                    problems.append(f"issue card {index} has no severity stripe")
            chips = page.locator(".issue-filter")
            chip_texts = [re.sub(r"\s+", " ", text).strip() for text in chips.all_inner_texts()]
            if chip_texts != ["All 1", "Warning 1", "Information 0"]:
                problems.append(f"the issue filter chips are {chip_texts!r}")
            chips.filter(has_text="Information").first.click()
            if "No issue matches that filter." not in page.locator("main").inner_text():
                problems.append("the Information chip does not narrow the list")
            chips.filter(has_text="All").first.click()
            if page.locator("li.issue-card").count() != len(issues):
                problems.append("the All chip does not restore the list")

            # --- Consistency (VI-224) ---
            _open(page, origin, "/monitor", world, run=world.run_new)
            ring = page.locator(".monitor-ring").get_attribute("aria-label") or ""
            monitor_steps = _grading_steps_in(ring)
            if monitor_steps != (done, total):
                problems.append(f"Monitor shows {monitor_steps}, the read {done, total}")
            if not (monitor_steps == jobs_steps == logs_steps == (done, total)):
                problems.append(f"the grading-steps counts disagree: Monitor {monitor_steps}, "
                                f"Jobs {jobs_steps}, Logs {logs_steps}")

    assert not problems, "TC-UI-84:\n  " + "\n  ".join(problems)
