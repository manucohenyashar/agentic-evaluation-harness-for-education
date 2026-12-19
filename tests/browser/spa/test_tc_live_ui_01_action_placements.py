"""`TC-LIVE-UI-01` / FR-UI-55, FR-UI-56, NFR-UI-07 — the workflow actions work where they
are rendered (test plan §4.8.1.3, issue #984).

The plan's row: *"Playwright census of rendered workflow actions at 375px and 1280px;
keyboard and pointer each placement. In Papers open confirm, Esc, then confirm selected
files; delay/fail price, change class/selection and click twice under pending. Include
legacy failed action reply."* Oracle: *"Each enabled action reaches its declared
navigation/prompt/download/mutation; displayed disabled state and reason match validation.
Confirmation alone queues zero, successful confirm queues one per file, stale result
ignored, actionable failures not success. Record DOM placements actually present; no
invented duplicate."* Rung 3 (the packaged SPA over a real loopback console and store),
priority P1.

**Written ahead of implementation: no, despite the issue's blanket flag.** #1003 (equivalent
wizard actions to one operation) merged as `f7d7e5ec` and #1002 (keyed upload replay) as
`66e6d62a`; the Papers confirmation, the shared form owner, the stable operation key, the
price-failure next step and the legacy `dispatched:false` handling on the class form are all
on main. The case is expected green and unmarked; a blocker entry for landed code would fail
`tests/unit/harness/test_harness.py`.

**The census is a real one, not an invented inventory.** It reads every visible `button` and
`a[href]` inside `main` at each width and asserts the DOM's own declarations: a button
carries an explicit `type`; a submit button has a form owner; a dialog opener names its
popup; a link is an in-app route (or a download). The Papers read opener must appear exactly
once per screen, and the confirmation exactly once while open — "no invented duplicate" is
checked as the absence of a second rendered placement, not as a list written in this file.
The plan's "each enabled action reaches its declared operation" is read at this rung-3
scope: the structural census over every rendered action plus the two flows that exercise
the declared effects end to end (the Papers read and the class form's legacy reply), not a
click-every-button crawl that would need a fixture per action.

Isolation: `tests/support/reading_world.py` — the sample physics package built through
`aeh package build`, a class made through the console's own roster control, the real
console on loopback, and the in-process priced page reader. Zero egress: the browser's own
request log is the oracle.
"""

from __future__ import annotations

import json
import time
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.support import spa
from tests.support.reading_world import make_class, reading_world

pytestmark = [pytest.mark.browser, pytest.mark.integration]

OPENER = "Read the papers"
CONFIRM = "Read them"
DISABLED_REASON = "Choose the test paper first."

#: The two widths the plan names, as Playwright viewports.
VIEWPORTS = [
    pytest.param({"width": 375, "height": 720}, id="narrow-375"),
    pytest.param({"width": 1280, "height": 720}, id="wide-1280"),
]


def _wait(page, predicate, what: str, timeout: float = 45.0) -> None:
    """Poll a page fact, pumping Playwright's event loop (request callbacks run only inside
    a Playwright call, so a bare `time.sleep` would never see an upload)."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(f"TC-LIVE-UI-01: gave up waiting for {what}")
        page.wait_for_timeout(100)


def _priced(text: str) -> bool:
    """The confirmation's priced line, in the kit's words: "About 3 pages. $0.01" (the
    page count is `Plural`, so a one-page file reads "About 1 page.")."""
    return "About " in text and " page" in text and "$" in text


def _upload_posts(log: spa.SpaLog) -> list[str]:
    return [url for url in log.api_requests() if "/api/v1/uploads" in url]


def _operation_keys(posts: list[str]) -> set[str]:
    return {parse_qs(urlsplit(url).query).get("operation_key", [""])[0] for url in posts}


def _census(page) -> list[dict[str, object]]:
    """Every visible button/link in `main`, with the DOM declarations this case checks.
    Disabled actions are included: the plan's oracle also reads their displayed state and
    reason. Read from the rendered page, never from a list in this file."""
    return list(page.evaluate(
        """() => {
          const visible = (el) => !!(el.offsetWidth || el.offsetHeight ||
                                    el.getClientRects().length);
          return Array.from(document.querySelectorAll('main button, main a[href]'))
            .filter(visible)
            .map((el) => ({
              tag: el.tagName,
              name: (el.innerText || el.getAttribute('aria-label') || '').trim(),
              type: el.getAttribute('type'),
              href: el.getAttribute('href'),
              popup: el.getAttribute('aria-haspopup'),
              inForm: !!el.closest('form'),
              disabled: !!el.disabled,
            }));
        }"""
    ))


def _census_problems(rows: list[dict[str, object]]) -> list[str]:
    """The DOM's own declarations: an explicit button type, a form owner for every submit,
    a named dialog opener, and an in-app route (or a download) for every link."""
    problems: list[str] = []
    for row in rows:
        name = str(row["name"])
        if not name:
            problems.append(f"a visible enabled {row['tag']} has no accessible name")
        if row["tag"] == "BUTTON":
            if row["type"] not in ("button", "submit"):
                problems.append(
                    f"button {name!r} carries no explicit type (got {row['type']!r})")
            if row["type"] == "submit" and not row["inForm"]:
                problems.append(f"submit button {name!r} has no form owner")
            if row["popup"] is not None and row["popup"] not in (
                    "dialog", "menu", "listbox", "tree", "grid"):
                problems.append(
                    f"button {name!r} declares an unknown popup {row['popup']!r}")
        elif row["tag"] == "A":
            href = str(row["href"] or "")
            if not (href.startswith("#/") or href.startswith("/")
                    or href.startswith("http://127.0.0.1")
                    or href.startswith("http://localhost")):
                problems.append(f"link {name!r} does not name an in-app route (href {href!r})")
    return problems


@pytest.fixture
def world(tmp_data_dir, monkeypatch, capsys, network_guard):
    """The sample physics reading world, served over a real loopback console."""
    yield from reading_world(tmp_data_dir, monkeypatch, capsys, network_guard)


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_tc_live_ui_01_every_placement_reaches_its_declared_action(
        world, tmp_path, viewport):
    make_class(world["port"], world["roster"])
    paper = tmp_path / "01-test-paper.pdf"
    paper.write_bytes(world["paper"])
    sheets = list(world["sheets"].items())[:2]
    sheet_paths = []
    for stem, data in sheets:
        path = tmp_path / f"{stem}.pdf"
        path.write_bytes(data)
        sheet_paths.append(path)
    origin = f"http://127.0.0.1:{world['port']}"

    with spa.spa_page(origin, viewport=viewport) as (page, log):
        page.goto(origin + "/#/papers?class=ps9-class")
        spa.wait_for_screen(page)
        opener = page.get_by_role("button", name=OPENER)
        opener.wait_for(state="visible")
        _wait(page, lambda: page.locator("#papers-test").count() > 0,
              "the Papers form's file inputs")

        # The rendered census at this width. Every visible action declares how it acts (and
        # a disabled one names its reason below); the read opener is one rendered placement,
        # not a second hidden twin.
        rows = _census(page)
        assert rows, "TC-LIVE-UI-01: the census found no visible actions to check"
        problems = _census_problems(rows)
        assert not problems, "TC-LIVE-UI-01: the rendered actions do not declare their " \
                            "operation:\n" + "\n".join(problems)
        assert [row["name"] for row in rows].count(OPENER) == 1, (
            "TC-LIVE-UI-01: the Papers read opener is rendered more than once: "
            f"{[row['name'] for row in rows]!r}")

        # Validation: with nothing chosen the one form owner is disabled and names the first
        # missing thing; choosing the files enables that same owner.
        assert opener.is_disabled(), (
            "TC-LIVE-UI-01: the read action is enabled with no files chosen")
        assert DISABLED_REASON in spa.main_text(page), (
            "TC-LIVE-UI-01: the disabled read action names no reason")
        page.locator("#papers-test").set_input_files(str(paper))
        page.locator("#papers-sheets").set_input_files([str(p) for p in sheet_paths])
        _wait(page, opener.is_enabled, "the read action to enable once its files are chosen")

        # The same census with the action enabled: the DOM declarations hold in both states.
        enabled_rows = _census(page)
        assert _census_problems(enabled_rows) == [], (
            "TC-LIVE-UI-01: the enabled actions do not declare their operation:\n"
            + "\n".join(_census_problems(enabled_rows)))
        assert any(row["name"] == OPENER and not row["disabled"]
                   for row in enabled_rows), (
            "TC-LIVE-UI-01: the chosen files did not enable the one read action")

        # Pointer placement: exactly one confirmation opens, and opening it sends nothing.
        opener.click()
        dialog = page.get_by_role("dialog")
        dialog.wait_for(state="visible")
        assert page.get_by_role("dialog").count() == 1, (
            "TC-LIVE-UI-01: the pointer activation opened more than one confirmation")
        assert _upload_posts(log) == [], (
            "TC-LIVE-UI-01: opening the confirmation sent the files before confirmation")
        assert dialog.get_by_role("button", name=CONFIRM).count() == 1, (
            "TC-LIVE-UI-01: the confirmation carries more than one confirm control")

        # Esc closes the confirmation and sends nothing; focus returns to the opener.
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        assert _upload_posts(log) == [], (
            "TC-LIVE-UI-01: Esc closed the confirmation but sent the files")
        assert page.evaluate(
            "() => (document.activeElement && document.activeElement.innerText || '').trim()"
        ) == OPENER, "TC-LIVE-UI-01: Esc did not return focus to the read opener"

        # A failed price is actionable, not a dead end. The dialog names the failure and
        # offers the retry; the confirm control stays enabled (read without an estimate).
        page.route("**/api/v1/papers/estimate*", lambda route: route.fulfill(
            status=500, body=json.dumps({"detail": "the estimate service is unavailable"}),
            headers={"Content-Type": "application/json"}))
        opener.focus()
        page.keyboard.press("Enter")
        dialog.wait_for(state="visible")
        failed = dialog.locator("[aria-label='Estimated cost'][role=alert]")
        failed.wait_for(state="visible")
        assert "The cost could not be estimated" in failed.inner_text(), (
            "TC-LIVE-UI-01: a failed price is not named in the confirmation")
        retry = dialog.get_by_role("button", name="Try the estimate again")
        assert retry.count() == 1, (
            "TC-LIVE-UI-01: a failed price offers no actionable retry")
        assert dialog.get_by_role("button", name=CONFIRM).is_enabled(), (
            "TC-LIVE-UI-01: a failed price disabled the confirm control")
        page.unroute("**/api/v1/papers/estimate*")
        retry.click()
        _wait(page, lambda: _priced(dialog.locator(
            "[aria-label='Estimated cost']").inner_text()),
            "the retried estimate to be priced")

        # The pending price is explicit too: hold the estimate reply, assert the dialog
        # names what it is waiting for, then let the held reply land. A delayed quote is
        # never a dead button and never leaves the teacher without a stated next step.
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        held: list = []

        def _hold_estimate(route) -> None:
            held.append(route)

        page.route("**/api/v1/papers/estimate*", _hold_estimate)
        opener.focus()
        page.keyboard.press("Enter")
        dialog.wait_for(state="visible")
        pending = dialog.locator("[aria-label='Estimated cost']")
        _wait(page, lambda: "Estimating what reading these papers will cost"
              in pending.inner_text(), "the pending price message")
        _wait(page, lambda: bool(held), "the estimate request to be intercepted")
        for route in held:
            route.fulfill(
                status=200,
                body=json.dumps({"estimate": "0.0042", "currency": "USD", "pages": 3,
                                 "text": "$0.0042"}),
                headers={"Content-Type": "application/json"})
        _wait(page, lambda: _priced(pending.inner_text()),
              "the held estimate to be priced")
        page.unroute("**/api/v1/papers/estimate*")

        # A selection change while the confirmation is open closes it: what it priced is no
        # longer what would be sent, and the stale dialog does not stay to be confirmed.
        page.locator("#papers-test").set_input_files(str(sheet_paths[0]))
        _wait(page, lambda: page.get_by_role("dialog").count() == 0,
              "the confirmation to close when the selection changes")
        assert _upload_posts(log) == [], (
            "TC-LIVE-UI-01: changing the selection sent the files")
        page.locator("#papers-test").set_input_files(str(paper))
        _wait(page, opener.is_enabled, "the original test paper to be restored")

        # Keyboard placement: the same submit control opens the same one confirmation.
        opener.focus()
        page.keyboard.press("Enter")
        dialog.wait_for(state="visible")
        assert page.get_by_role("dialog").count() == 1, (
            "TC-LIVE-UI-01: the keyboard activation opened more than one confirmation")

        # Confirming queues one upload per file, under one operation key. Two synchronous
        # activations of the confirm control start one batch, not two.
        confirm = dialog.get_by_role("button", name=CONFIRM)
        confirm.dblclick()
        _wait(page, lambda: len(_upload_posts(log)) >= 3, "the confirmed files to be sent")
        page.wait_for_timeout(500)  # a second batch would land in this window
        posts = _upload_posts(log)
        assert len(posts) == 3, (
            "TC-LIVE-UI-01: confirming the selected files dispatched "
            f"{len(posts)} uploads; one per file (three) was expected:\n  "
            + "\n  ".join(posts))
        keys = _operation_keys(posts)
        assert len(keys) == 1 and "" not in keys, (
            "TC-LIVE-UI-01: the files of one confirmation carry different operation keys "
            f"{keys!r}; a second activation started a second batch")
        _wait(page, lambda: "file(s) done" in spa.main_text(page),
              "the reading job to settle")
        assert log.foreign_requests() == [], (
            f"TC-LIVE-UI-01: a request left the console's origin: "
            f"{log.foreign_requests()!r}")

        # The legacy failed action reply: a control answer carrying `dispatched: false` and
        # no `refused` flag is still a failure, never a success (FR-CONSOLE-102's
        # compatibility rule). The class form is the workflow action whose own `ok` predicate
        # reads the dispatch, so the reply is checked where it lands.
        page.route("**/api/v1/actions/create-class", lambda route: route.fulfill(
            status=200,
            body=json.dumps({
                "action": "create class",
                "dispatched": False,
                "detail": "Nothing was changed: the class was not made.",
            }),
            headers={"Content-Type": "application/json"}))
        page.goto(origin + "/#/class")
        spa.wait_for_screen(page)
        # The rebuilt class screen keeps the form in the New class dialog (FR-UI-78).
        page.get_by_role("button", name="New class").click()
        class_dialog = page.get_by_role("dialog")
        class_dialog.wait_for(state="visible")
        class_dialog.get_by_label("Class name").fill("legacy-class")
        class_dialog.get_by_label("made-up practice work").check()
        class_dialog.get_by_label("One student per line").fill("Ada Lovelace\tS9-101")
        class_dialog.get_by_role("button", name="Make the class").click()
        # The papers' own toast may still be fading, so wait for the one that names the class.
        banner = page.get_by_role("status").filter(has_text="class")
        _wait(page, lambda: banner.count() > 0, "the legacy reply's outcome")
        outcome = banner.first.inner_text()
        assert "Refused:" in outcome and "the class was not made" in outcome, (
            "TC-LIVE-UI-01: a legacy `dispatched:false` reply was not reported as a "
            f"failure; the banner said {outcome!r}")
        assert "Class legacy-class is ready." not in outcome, (
            "TC-LIVE-UI-01: a legacy `dispatched:false` reply was reported as success")
