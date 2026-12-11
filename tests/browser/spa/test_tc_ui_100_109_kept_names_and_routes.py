"""`TC-UI-100` (browser half) and `TC-UI-109` — the Daymark rebuild's guards that land before
any screen moves (issue #1084, story T5 of `docs/design/console_visual_test_plan.md`).

| Case | What is asserted |
|---|---|
| `TC-UI-100` (FR-UI-99, CT-UI-17), P0 | On a real console over a real store, every locator the live teacher walk uses (extracted by AST, `tests/support/kept_names.py`) resolves on the screen state the walk uses it in — exactly one visible element, or exactly one attached native control where the rebuild may visually hide it (file inputs, the consent radio), or at least one option of a select. Every rebuild-plan B.10 name the census reaches resolves to exactly one element by its exact name. No interactive element on any of the walk's routes carries one of delta §5.2's replaced mockup labels as its accessible name. |
| `TC-UI-109` (CT-UI-16, FR-HELP-10), P0 | `SPA_WALK_ROUTES` is exactly the 24 routes of ADR-68 (today's 22, `/results/questions`, `/past`), each renders a `main h1`, and the manuals' screen map lists all 24. |

**The world.** Two consoles, in the walk's own order. The first starts empty and gains the
ENG7 draft (the shipped assembler's, as TC-UI-28/29 use it) after the authoring steps, where
the walk's draft job would write it: no published package stands in the selection, so the
review screen reads that draft, and the author screen still offers "Make the draft" rather
than "Make the draft again". The second holds a graded, finalized, published run (Papers,
Start a run, Results), served under the dev-ci settings profile as TC-UI-22 serves it. The
uploads are the AF-02 corpus PDFs (the preview read is local) and the live-test sample PDFs.
No draft job, reading job or run is started: every confirmation the census opens is
cancelled, and the action log proves it. The only actions posted are the two review answers
that make the draft approvable, the same two TC-UI-29 sends.

**Resolution rules** (`kept_names.Expect`): the walk's `dialog(page)` scope is
`get_by_role("dialog").first`, exactly as `eng7_browser.dialog` builds it. Native file inputs
and the consent radio are counted as attached rather than visible because B.4's FileDropzone
and ChoiceCards keep them under a styled control (rebuild plan B.1-5).

**Written ahead.** `TC-UI-100` is green today and is the guard the screen stories run
against. `TC-UI-109` is `writtenahead` until the app shell story (#1059, WP-04) adds
`/results/questions` to the router and the manuals; when it lands, that story also adds both
routes to `SPA_WALK_ROUTES` and moves TC-CONSOLE-74's count from 22 to 24 (the amendment the
test plan assigns to this pair), then removes the marker and the blocker entry.

Markers: `browser` and `integration` (the fast tier excludes both, TS-49's rule).
"""

from __future__ import annotations

import ast
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from aeh.conf import effective_config
from aeh.pipeline import cli
from aeh.pkg import PackageCatalog
from tests.support import console_redesign_world as crw
from tests.support import help_r2_census as help_census
from tests.support import kept_names as kn
from tests.support import redesign_vocabulary as rv
from tests.support import spa
from tests.support.clarity_world import write_eng7_draft
from tests.support.console_world import seed_scored_run
from tests.support.impl import require_path
from tests.unit.pipe.test_ingest_command import DEV_CI_CONFIG

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": 720}
REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLES = REPO_ROOT / "docs" / "live-tests" / "sample-materials" / "pdf" / "ENG7-READ-01"
ACTION_URL_MARK = "/api/v1/actions/"
#: The two review answers TC-UI-29 sends to make the ENG7 draft approvable.
REVIEW_ANSWERS = ("Sample-materials teacher", "6")
WAIT_S = 15.0


@dataclass
class World:
    origin: str
    port: int
    cohort_id: str
    run_id: str
    version_id: str
    submission_id: str
    student_ref: str


def _require_bundle() -> None:
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")


@contextmanager
def _console(data_dir: Path, network_guard: Any, monkeypatch: Any, *,
             with_run: bool = True) -> Iterator[World]:
    """A real console over a real store. `with_run`: the graded, published run world (Papers,
    Start a run, Results); without it, an empty store — the state the live walk is in while
    it authors and reviews (a published package in the selection would otherwise be the one
    the review screen reads). The caller writes the ENG7 draft once the authoring steps are
    done, as the walk's draft job would: with a draft already standing, the author screen
    offers "Make the draft again" instead of the kept name."""
    from aeh.console import serve_console
    from aeh.store import open_store

    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    store = open_store(data_dir)
    if not with_run:
        with _served(store, network_guard, None) as (origin, port):
            yield World(origin, port, "", "", "", "", "")
        return
    ids = rv.WALK_IDS
    try:
        finished = seed_scored_run(store, cohort_id=ids["cohort_id"], run_id=ids["run_id"],
                                   package_id=ids["package_id"], submissions=3, finalize=True)
        with store.cohort(finished.cohort_id).transaction() as tx:
            tx.execute("UPDATE run SET status = 'complete' WHERE run_id = :r", r=finished.run_id)
            ref_row = tx.execute(
                "SELECT student_ref FROM submission WHERE submission_id = :s",
                s=finished.submissions[0])
            student_ref = str(list(ref_row)[0]["student_ref"])
        PackageCatalog(store.package(finished.package_id),
                       package_id=finished.package_id).publish(
            finished.package_version_id, approved_by="teacher-1")
    except BaseException:
        crw._close_console_store(store)
        raise
    with _served(store, network_guard, finished.run_id) as (origin, port):
        yield World(origin, port, finished.cohort_id, finished.run_id,
                    finished.package_version_id, finished.submissions[0], student_ref)


@contextmanager
def _served(store: Any, network_guard: Any, run_id: str | None) -> Iterator[tuple[str, int]]:
    from aeh.console import serve_console

    if network_guard is not None:
        network_guard.uninstall()
    try:
        # The dev-ci settings profile, as TC-UI-22 serves it: without a profile the Start a
        # run screen refuses to offer the run (and its confirmation) at all.
        config = effective_config(cli._load_config_file(str(DEV_CI_CONFIG)))
        server = serve_console(store=store, run_id=run_id, cfg=config,
                               config_path=str(DEV_CI_CONFIG))
    except BaseException:
        if network_guard is not None:
            network_guard.install()
        crw._close_console_store(store)
        raise
    host, port = server.socket.getsockname()[:2]
    try:
        yield f"http://{host}:{port}", port
    finally:
        try:
            server.terminate()
        finally:
            if network_guard is not None:
                network_guard.install()
            crw._close_console_store(store)


# --- resolution -------------------------------------------------------------------------------


def _scope(page: Any, scope: str) -> Any:
    return page.get_by_role("dialog").first if scope == "dialog" else page


def _build(scope: Any, key: kn.WalkLocator) -> Any:
    """Rebuild the walk's own locator call from its source text."""
    args: list[Any] = []
    kwargs: dict[str, Any] = {}
    for text in key.args:
        name, sep, value = text.partition("=")
        if sep and name.isidentifier() and not text.startswith(("'", '"')):
            kwargs[name] = ast.literal_eval(value)
        else:
            args.append(ast.literal_eval(text))
    return getattr(scope, key.method)(*args, **kwargs)


def _visible_count(locator: Any) -> int:
    return sum(1 for i in range(locator.count()) if locator.nth(i).is_visible())


def _resolution_problem(locator: Any, how: str, what: str) -> str | None:
    if how == kn.ONE_VISIBLE:
        seen = _visible_count(locator)
        return None if seen == 1 else f"{what}: {seen} visible elements, expected exactly 1"
    count = locator.count()
    if how == kn.ONE_ATTACHED:
        return None if count == 1 else f"{what}: {count} elements, expected exactly 1"
    return None if count >= 1 else f"{what}: no element, expected at least 1"


def _b10_locator(scope: Any, name: kn.KeptName) -> tuple[Any, str]:
    if name.kind in ("button", "link"):
        return scope.get_by_role(name.kind, name=name.name, exact=True), kn.ONE_VISIBLE
    if name.kind == "label":
        return scope.get_by_label(name.name), kn.ONE_ATTACHED
    selector = (f'section[aria-label="{name.name}"], '
                f'[role="region"][aria-label="{name.name}"]')
    return scope.locator(selector), kn.ONE_VISIBLE


def _check_step(page: Any, step: str) -> list[str]:
    """Every walk locator and every B.10 name registered for `step`, resolved now."""
    problems: list[str] = []
    for key, expects in kn.WALK_LOCATOR_STEPS.items():
        for expect in expects:
            if expect.step != step:
                continue
            what = f"[{step}] walk locator {key.method}({', '.join(key.args)})"
            problem = _resolution_problem(_build(_scope(page, expect.scope), key), expect.how,
                                          what)
            if problem:
                problems.append(problem)
    scope = "dialog" if step.endswith("-confirm") else "page"
    for name, where in kn.B10_CHECKED_HERE.items():
        if where != step:
            continue
        locator, how = _b10_locator(_scope(page, scope), name)
        problem = _resolution_problem(locator, how, f"[{step}] B.10 {name.kind} {name.name!r}")
        if problem:
            problems.append(problem)
    return problems


def _wait(predicate: Any, what: str, problems: list[str], timeout: float = WAIT_S) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if predicate():
                return True
        except Exception:  # a locator mid-render; try again until the deadline
            pass
        time.sleep(0.25)
    problems.append(f"timed out waiting for {what}")
    return False


def _goto(page: Any, origin: str, path: str) -> None:
    page.goto(f"{origin}#{path}", wait_until="domcontentloaded")
    spa.wait_for_screen(page)
    page.wait_for_load_state("networkidle")


def _actions(log: spa.SpaLog) -> list[str]:
    return [u for u in log.requests if ACTION_URL_MARK in u]


def _open_and_check_confirm(page: Any, log: spa.SpaLog, trigger: Any, step: str,
                            problems: list[str]) -> None:
    """Open a confirmation through its trigger, resolve the step, cancel it, and prove the
    cancel posted nothing."""
    before = len(_actions(log))
    trigger.click()
    if _wait(lambda: page.get_by_role("dialog").first.is_visible(),
             f"the {step} confirmation to open", problems):
        problems += _check_step(page, step)
    page.keyboard.press("Escape")
    _wait(lambda: not page.get_by_role("dialog").count()
          or not page.get_by_role("dialog").first.is_visible(),
          f"the {step} confirmation to close on Escape", problems)
    page.wait_for_load_state("networkidle")
    if len(_actions(log)) != before:
        problems.append(f"[{step}] cancelling the confirmation posted an action: "
                        f"{_actions(log)[before:]}")


def _accessible_names(page: Any) -> list[str]:
    return page.evaluate(
        """() => Array.from(document.querySelectorAll(
              'button, a[href], [role=button], [role=link], [role=menuitem], [role=tab], '
              + 'input[type=submit], input[type=button]'))
            .map(el => {
              const by = el.getAttribute('aria-labelledby');
              const labelled = by ? by.split(/\\s+/).map(id =>
                  (document.getElementById(id) || {}).textContent || '').join(' ') : '';
              return el.getAttribute('aria-label') || labelled || el.innerText
                  || el.value || '';
            })""")


def _walk_values(world: World) -> dict[str, str]:
    return {"run_id": world.run_id, "submission_id": world.submission_id,
            "student_ref": world.student_ref, "package_version": world.version_id}


# --- TC-UI-100 ---------------------------------------------------------------------------------


def test_tc_ui_100_kept_names_resolve_on_their_screens_and_no_mockup_label_ships(
        tmp_data_dir, tmp_path, network_guard, monkeypatch):
    """`TC-UI-100` (P0, RK-3) — the live walk's locators and B.10's names resolve on the
    screens the walk uses them on; no §5.2 mockup label is an accessible name anywhere."""
    _require_bundle()
    pdfs = []
    for index, source in enumerate(sorted(crw.af("AF-02").glob("*.pdf"))):
        target = tmp_path / f"{index:02d}-{source.name}"
        shutil.copyfile(source, target)
        pdfs.append(str(target))
    assert pdfs, "the AF-02 corpus carries no PDFs to preview"
    test_paper = SAMPLES / "01-test-paper.pdf"
    sheets = sorted((SAMPLES / "answer-sheets").glob("*.pdf"))
    assert test_paper.is_file() and sheets, "the live-test sample PDFs are missing"

    problems: list[str] = []
    authoring_world = tmp_path / "authoring-world"
    with _console(authoring_world, network_guard, monkeypatch, with_run=False) as world:
        with spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
            # Class: the new-class form.
            _goto(page, world.origin, "/class")
            problems += _check_step(page, "class")

            # Route A: upload, preview, then the draft's confirmation (cancelled).
            _goto(page, world.origin, "/package/author")
            problems += _check_step(page, "author")
            page.locator('input[aria-label="Choose files to upload"]').set_input_files(pdfs)
            preview = page.get_by_role("button", name="Show what we understood")
            if _wait(lambda: preview.first.is_enabled(), "the preview button to enable",
                     problems):
                preview.first.click()
                if _wait(lambda: page.locator(
                        "section[aria-label='What we understood']").count() > 0,
                        "the preview to render", problems):
                    problems += _check_step(page, "author-preview")
                    make = page.get_by_role("button", name="Make the draft")
                    if _wait(lambda: make.first.is_enabled(), "Make the draft to enable",
                             problems):
                        _open_and_check_confirm(page, log, make.first, "author-confirm",
                                                problems)

            # Review: the draft the walk's job would have written, its open question, then
            # approvable, then the approve confirmation.
            write_eng7_draft(authoring_world / "authoring", {})
            _goto(page, world.origin, "/package/review")
            _wait(lambda: page.locator("#answer-value").count() > 0,
                  "the review's open question", problems)
            problems += _check_step(page, "review")
            for answer in REVIEW_ANSWERS:
                field = page.locator("#answer-value")
                if not field.count():
                    problems.append(f"no open question left to answer {answer!r}")
                    break
                field.fill(answer)
                page.get_by_role("button", name="Send the answer").click()
                page.wait_for_timeout(1500)
                page.reload(wait_until="networkidle")
                spa.wait_for_screen(page)
                page.wait_for_timeout(1000)
            approve = page.get_by_role("button", name="Approve the package")
            if _wait(lambda: approve.first.is_enabled(), "Approve the package to enable",
                     problems):
                problems += _check_step(page, "review-approvable")
                _open_and_check_confirm(page, log, approve.first, "review-confirm", problems)

            # The only actions this console saw are the two review answers.
            if len(_actions(log)) != len(REVIEW_ANSWERS):
                problems.append(f"the census posted {_actions(log)} — expected exactly the "
                                f"{len(REVIEW_ANSWERS)} review answers")
            if log.foreign_requests():
                problems.append(f"egress: {log.foreign_requests()}")

    with _console(tmp_data_dir, network_guard, monkeypatch) as world:
        with spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
            # Papers: the form, then the reading confirmation (cancelled).
            _goto(page, world.origin, f"/papers?class={world.cohort_id}")
            _wait(lambda: page.locator("#papers-version option").count() > 0,
                  "the published test on Papers", problems)
            problems += _check_step(page, "papers")
            page.locator("#papers-version").select_option(value=world.version_id)
            page.locator("#papers-test").set_input_files(str(test_paper))
            page.locator("#papers-sheets").set_input_files([str(p) for p in sheets])
            read = page.get_by_role("button", name="Read the papers")
            if _wait(lambda: read.first.is_enabled(), "Read the papers to enable", problems):
                _open_and_check_confirm(page, log, read.first, "papers-confirm", problems)

            # Start a run: the form, then the start confirmation (cancelled).
            _goto(page, world.origin, f"/run?class={world.cohort_id}")
            _wait(lambda: page.locator("#run-version option").count() > 0,
                  "the published test on Start a run", problems)
            problems += _check_step(page, "run")
            page.locator("#run-version").select_option(value=world.version_id)
            start = page.get_by_role("button", name="Start a new grading run")
            if _wait(lambda: start.first.is_enabled(), "Start a new grading run to enable",
                     problems):
                _open_and_check_confirm(page, log, start.first, "run-confirm", problems)

            # Results: the downloads.
            _goto(page, world.origin, f"/results?class={world.cohort_id}&run={world.run_id}")
            _wait(lambda: page.get_by_role("link", name="Marks file (CSV)").count() > 0,
                  "the results' downloads", problems)
            problems += _check_step(page, "results")

            if _actions(log):
                problems.append(f"the run world's census posted {_actions(log)} — every "
                                "confirmation it opened must have been cancelled")

            # No replaced mockup label is an accessible name on any walk route.
            routes = rv.fill_screens(rv.SPA_WALK_ROUTES, _walk_values(world))
            assert len(routes) == len(rv.SPA_WALK_ROUTES), "a walk route went unfilled"
            for route in routes:
                _goto(page, world.origin, route)
                for hit in kn.mockup_label_hits(_accessible_names(page)):
                    problems.append(f"{route}: an element is named {hit!r}, a mockup label "
                                    "delta §5.2 replaced with a kept name")

            assert not log.foreign_requests(), f"egress: {log.foreign_requests()}"
            assert not problems, "TC-UI-100 found:\n  " + "\n  ".join(problems)


# --- TC-UI-109 ---------------------------------------------------------------------------------


@pytest.mark.writtenahead
def test_tc_ui_109_the_walk_is_the_24_routes_each_renders_and_the_manuals_list_them(
        tmp_data_dir, network_guard, monkeypatch):
    """`TC-UI-109` (P0) — `SPA_WALK_ROUTES` is exactly ADR-68's 24 routes, each renders a
    `main h1` on a real console, and the operating tutorial's screen map lists every one."""
    _require_bundle()
    problems: list[str] = []
    walk = list(rv.SPA_WALK_ROUTES)
    if len(walk) != 24 or sorted(walk) != sorted(kn.VIS_SPA_ROUTES):
        problems.append(
            f"SPA_WALK_ROUTES has {len(walk)} routes; missing "
            f"{sorted(set(kn.VIS_SPA_ROUTES) - set(walk))}, unexpected "
            f"{sorted(set(walk) - set(kn.VIS_SPA_ROUTES))}")

    mapped = {route for _title, route in help_census.screen_map_rows(
        help_census.OPERATING_TUTORIAL.read_text(encoding="utf-8"))}
    for route in kn.VIS_SPA_ROUTES:
        if help_census.canonical_route(route) not in mapped:
            problems.append(f"the manuals' screen map does not list {route}")

    with _console(tmp_data_dir, network_guard, monkeypatch) as world:
        routes = rv.fill_screens(kn.VIS_SPA_ROUTES, _walk_values(world))
        if len(routes) != 24:
            problems.append(f"only {len(routes)} of the 24 routes could be filled")
        with spa.spa_page(world.origin, viewport=VIEWPORT) as (page, log):
            for route in routes:
                page.goto(f"{world.origin}#{route}", wait_until="domcontentloaded")
                try:
                    heading = spa.wait_for_screen(page)
                except Exception as error:  # no h1 within the step timeout
                    problems.append(f"{route}: no main h1 rendered ({error})")
                    continue
                if not heading.strip():
                    problems.append(f"{route}: the main h1 is empty")
            assert not log.foreign_requests(), f"egress: {log.foreign_requests()}"
    assert not problems, "TC-UI-109 found:\n  " + "\n  ".join(problems)
