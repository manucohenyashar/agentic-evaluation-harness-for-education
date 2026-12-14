"""`TC-HELP-09` (issue #917, FR-HELP-09) — the rung-4 half: the in-app help routes really serve
the r2 help, and every screen the help promises is a screen the SPA renders.

Statistical validity test plan §3.24, story T24 (§6: "Help r2", browser + docs census, S31).
The rung-0 half — the same topics and the same address census over the Markdown files — is
`tests/artifact/test_tc_help_09_help_r2_census.py`; both share
`tests/support/help_r2_census.py`, so the two cannot drift into checking different things.

**What the browser adds over the file census.** The file census proves the repository's
Markdown says the right things. This case proves the console actually *serves* that text where
the teacher meets it: the help centre (`#/help`) lists the manuals; each manual link opens the
server-rendered `/manuals/{manual_id}` page and that page carries the r2 explanations (the
teacher guide all six, the operating tutorial the five it owns; local mode and `served_as` are
the guide's and the deployment tutorial's); and every `#/…` address the help names loads a real
screen — never the "Not found" screen. That last arm is the phrase "no sentence promises a
screen that does not exist", read at the surface the sentence is about.

**Isolation: rung 4 (E6).** A real `serve_console()` over a real (empty) store on a loopback
port, Chromium through Playwright. The help reads are pure functions of the packaged manuals,
so no seed and no model are needed; the ask endpoint is never called. The browser's own request
log is the no-egress oracle (TS-49; the `browser` marker stands the socket guard down).

**Markers.** `browser` and `integration`: the fast tier excludes `integration`, which keeps E6
off a machine without a browser (TS-49's rule).

**Written ahead: no** — S31 (#893) landed the docs and packaged manuals, so the case is
expected green.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import pytest

from tests.support import help_r2_census as census
from tests.support import spa
from tests.support.impl import require_path

pytestmark = [pytest.mark.browser, pytest.mark.integration]

HELP_TITLE = "Manuals & help"
NOT_FOUND_TITLE = "Not found"
NOT_FOUND_SENTENCE = "That address is not one of the console's screens."

#: The two manuals the r2 explanations must appear in when served, and the title each is
#: listed under (`aeh.help.manuals.MANIFEST`).
R2_MANUALS: tuple[tuple[str, str], ...] = (
    ("teacher-guide", "Teacher guide: how grading works"),
    ("console-operating-tutorial", "Console operating tutorial"),
)


@contextmanager
def _console(tmp_data_dir) -> Iterator[str]:
    """A real console over a real store; the manuals reads need no profile and no assistant.
    The `browser` marker leaves the socket guard uninstalled, so nothing has to be stood down."""
    from aeh.console import serve_console
    from aeh.store import open_store

    store = open_store(tmp_data_dir)
    server = serve_console(store=store)
    host, port = server.socket.getsockname()[:2]
    try:
        yield f"http://{host}:{port}"
    finally:
        server.terminate()
        store.close()


def _health(page, log: spa.SpaLog, where: str) -> list[str]:
    """CT-UI-04's floor: no uncaught error, no unhandled rejection, no raw error on the page."""
    problems = [f"{where}: uncaught page error {error!r}" for error in log.page_errors]
    problems += [f"{where}: unhandled Promise rejection {rejection!r}"
                 for rejection in spa.rejections(page)]
    try:
        text = page.locator("body").inner_text()
    except Exception as error:  # a page with no body is itself the finding
        return problems + [f"{where}: no body to read ({error})"]
    problems += [f"{where}: a raw error reached the page ({pattern})"
                 for pattern in spa.raw_errors_in(text)]
    log.page_errors.clear()
    return problems


def _egress_problems(log: spa.SpaLog, where: str) -> list[str]:
    return [f"{where}: a request left the console's origin: {url}"
            for url in log.foreign_requests()]


def _open_help_centre(page, origin: str) -> list[str]:
    """`#/help` renders the help centre and lists both r2 manuals by title."""
    page.goto(origin + "/#/help", wait_until="domcontentloaded")
    problems: list[str] = []
    heading = spa.wait_for_screen(page)
    if heading != HELP_TITLE:
        problems.append(f"the help centre's heading is {heading!r}, not {HELP_TITLE!r}")
    listed = page.locator("section.manuals-index a").all_inner_texts()
    if not listed:
        return problems + ["the help centre lists no manual"]
    for _manual_id, title in R2_MANUALS:
        if not any(title in entry for entry in listed):
            problems.append(f"the help centre does not list {title!r} (listed: {listed!r})")
    return problems


#: What a readable manual page carries: real document elements, and no leftover Markdown
#: markers in the visible text. The manuals are rewritten in Markdown and rendered by
#: `aeh.console.manual_markdown`; an escaped-blob regression loses every count below.
_MANUAL_MARKUP = """() => ({
  headings: document.querySelectorAll(
    '[data-role="manual-section"] h2, [data-role="manual-section"] h3,' +
    '[data-role="manual-section"] h4').length,
  lists: document.querySelectorAll(
    '[data-role="manual-text"] ul, [data-role="manual-text"] ol').length,
  tables: document.querySelectorAll('[data-role="manual-text"] table').length,
  code: document.querySelectorAll('[data-role="manual-text"] pre.manual-code').length,
  text: document.body.innerText,
})"""


def _manual_formatting_problems(page, where: str) -> list[str]:
    probe = page.evaluate(_MANUAL_MARKUP)
    problems: list[str] = []
    for key, what in (("headings", "no rendered heading"), ("lists", "no rendered list"),
                      ("tables", "no rendered table"), ("code", "no rendered code block")):
        if probe[key] == 0:
            problems.append(f"{where}: {what}")
    for marker in ("## ", "|---", "```"):
        if marker in probe["text"]:
            problems.append(f"{where}: leftover Markdown marker {marker!r} is visible")
    return problems


def _follow_manual_link(page, origin: str, title: str) -> tuple[str, str]:
    """The href the help centre carries for `title`, then the text that href serves.

    Following the listing's own link (rather than a hard-coded path) is the point: the case
    checks the route the help *promises*, not one this test happens to know."""
    page.goto(origin + "/#/help", wait_until="domcontentloaded")
    spa.wait_for_screen(page)
    link = page.locator("section.manuals-index a", has_text=title).first
    href = link.get_attribute("href")
    if not href:
        return "", ""
    page.goto(origin + href, wait_until="domcontentloaded")
    return href, page.locator("body").inner_text()


def _visit_every_documented_screen(page, origin: str) -> list[str]:
    """Every `#/…` address the help names loads a real screen; the wizard home has no level-1
    heading, so it is identified by its stepper instead."""
    problems: list[str] = []
    for route in census.documented_route_refs():
        target = census.fill_route(route)
        page.goto(f"{origin}#{target}", wait_until="domcontentloaded")
        if target == "/":
            try:
                page.locator('ol[aria-label="The eight stages"] li.stage').first.wait_for(
                    state="visible", timeout=spa.STEP_TIMEOUT_MS)
            except Exception:
                problems.append(f"{route}: the wizard home did not render")
            continue
        heading = spa.wait_for_screen(page)
        if heading == NOT_FOUND_TITLE:
            problems.append(f"{route}: the help names it, but the console renders "
                            f"{NOT_FOUND_TITLE!r} ({NOT_FOUND_SENTENCE!r})")
    return problems


def test_tc_help_09_the_in_app_help_routes_serve_the_r2_help_and_every_named_screen_renders(
        tmp_data_dir):
    """The help centre, both manuals' pages and every documented address, through a real
    browser: the r2 explanations are served where the teacher reads them, and no address the
    help names is a phantom screen."""
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")

    with _console(tmp_data_dir) as origin:
        with spa.spa_page(origin) as (page, log):
            problems: list[str] = []

            problems += _open_help_centre(page, origin)
            problems += _health(page, log, "the help centre")

            for manual_id, title in R2_MANUALS:
                href, text = _follow_manual_link(page, origin, title)
                where = href or f"/manuals/{manual_id}"
                if not href:
                    problems.append(f"the help centre carries no link for {title!r}")
                    continue
                if not text.strip():
                    problems.append(f"{where}: the manual page served no text")
                    continue
                if manual_id == "teacher-guide":
                    problems += [f"{where}: {problem}"
                                 for problem in census.problems_with_topics(text)]
                else:
                    problems += [f"{where}: {problem}" for problem in census.problems_with_topics(
                        text, census.OPERATING_TUTORIAL_TOPIC_ATOMS)]
                problems += [f"{where}: {problem}"
                             for problem in census.problems_with_footer(text)]
                problems += _manual_formatting_problems(page, where)
                problems += _health(page, log, where)

            problems += _visit_every_documented_screen(page, origin)
            problems += _health(page, log, "the documented screens")
            problems += _egress_problems(log, "the in-app help")

    assert not problems, "\n  " + "\n  ".join(problems)
