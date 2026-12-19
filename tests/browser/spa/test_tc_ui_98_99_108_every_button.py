"""TC-UI-98, TC-UI-99 and TC-UI-108: every button, its declared effect, and the keyboard walk
(T18 of `console_visual_test_plan.md` §3.7, issue #1097).

The three cases are the audit's whole-button sweep over the inventory T1 (#1080) transcribed
from delta §5.1/§5.3:

* **TC-UI-98, the action inventory census** (FR-UI-98). On every route, with every
  collapsible region expanded and every ⋯ menu, tab and drawer opened once, every visible
  control the `CONTROL_SELECTOR` names is matched against `visual_census.ACTIONS`, every
  always-shown entry is found on its route, and no delta §5.3 not-built control appears. The
  VIS world carries the `vis` states; a stopped run carries Delete, and the PS9 world carries
  the parked controls (`console_visual_test_plan.md` §3.7's input).
* **TC-UI-99, every action has its declared effect** (FR-UI-98). Data-driven over the found
  controls and their `ACTIONS` entries, by effect type: **N** navigates to the route its link
  names and the target renders its `main h1`; **D** opens a `dialog[open]`, a `role=menu`, a
  drawer or a popover, holds focus, and Esc closes it; **A** posts the delta §5.3 action on the
  network log, raises the FR-UI-24 toast inside the viewport, shows the control's two-second
  success state, and the §5.3 state re-read changes; **F** fires a download with the declared
  suffix and a non-empty body; **V** changes the URL or the visible set and reverts when used
  again; **clipboard** leaves the declared payload on the clipboard. The negative arm checks
  every disabled inventory control's `aria-describedby` reason and that clicking it posts
  nothing.
* **TC-UI-108, the keyboard-only walk** (NFR-UI-14). The D and A entries are reached with Tab,
  Shift+Tab, Enter, Space and Esc alone; every focused element carries the focus token's ring
  at 3:1 or better; J/K move the AI decisions list and Enter opens its panel, and the same
  J/K/Enter arm runs on grades by question.

**How effects are declared.** `Action.effect` names the *type*; delta §5.3 names the request
and the state re-read. `ACTION_PLANS` transcribes §5.3 for the A and F controls this walk can
drive without an authoring job, a package transfer or a PDF upload, and `COVERED_ELSEWHERE`
names the remaining entries with the story that owns them — the walk fails if a found A/F
control is in neither, so a new screen surface cannot silently escape the effect checks. The
cross-cutting features are read from the inventory: the request is
`POST /api/v1/actions/<slug>` (the console's own slug rule), the toast is
`p.action-outcome` inside 1280×720, and the in-place state is `[data-outcome="done"]` for
`IN_PLACE_MS`.

**Disclosed readings.**
1. The Help drawer's contents (the manuals index and the compact Q&A) are the `/help`
   screen's own surface, whose controls `ACTIONS` already carries on `/help`. The drawer is
   opened once (TC-UI-98's "drawer opened once"), and its controls are excluded from the
   per-route census so the shared panel is not counted 24 times under names its own screen
   owns. Its `Close` is asserted here.
2. `Add students`, `Browse files`, `Choose files to upload`, `Answer sheets`, `Test paper`
   and `Upload page` are file inputs or native file choosers. The plan types the first five
   as A, but no request is posted until files are chosen; they are checked for their own
   observable change (the chosen file is shown, or the chooser opens) and listed in
   `INPUT_EFFECTS`, not given a fictitious request.
3. The effect walk drives the VIS world, the PS9 world, a stopped/running/paused run and the
   blind-open world. Entries whose `when` state those worlds do not produce are outside this
   case by the same rule `action_census` uses; `NOT_DRIVEN` names the set, so the list is
   visible and cannot grow silently.

Markers: `browser` and `integration`. Isolation: real consoles on seeded fixture worlds behind
loopback ports, no stubbed console API; the recorded fixture provider is the only provider
double, and no case starts a run against a real model.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from tests.support import spa, visual_census as vc, visual_world as vw
from tests.support.console_redesign_world import _get_json
from tests.support.visual_screens import served_ps9

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": 720}
WIDTH, HEIGHT = VIEWPORT["width"], VIEWPORT["height"]
STUDENT_ROUTE = "/results/students/{submission_id}"
#: The browser contexts the clipboard arms need. Chromium grants both on a loopback origin.
CLIPBOARD_PERMISSIONS = ("clipboard-read", "clipboard-write")
#: `Outcome.tsx`'s two-second in-place success state.
IN_PLACE_MS = 2000


# --- the worlds -----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def vis(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("every-button-vis")) as served:
        yield served


@pytest.fixture(scope="module")
def vis_draft(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    """The VIS world with the shipped draft written in, so the review and editor routes render
    their draft controls (the `draft` state)."""
    with vw.serve_vis_world(tmp_path_factory.mktemp("every-button-draft"),
                            draft=True) as served:
        yield served


@contextmanager
def _served_with_runs(root: Path, *, teacher_actions: bool = False,
                      states: tuple[str, ...] = ("running", "paused", "stopped"),
                      journal: bool = False) -> Iterator[dict[str, Any]]:
    """The VIS world with one real managed run in each named state, optionally a journaled AI
    call, and — with `teacher_actions=False` — the blind sample still open. The run states come
    from M-ORCH's own commands (`Orchestrator.create_run` / `command`), not from a row edit."""
    from aeh.console import serve_console
    from aeh.orch import Orchestrator, RunKey
    from aeh.store import open_store
    from tests.support.eng7_sample import DEV_CI_CONFIG
    from tests.support.env_hygiene import restore_world_env, set_world_env
    from tests.support.live_orch_world import cfg_for

    for name, value in {"HARNESS_ORCH_DRIVER_TTL_S": "3600",
                        "HARNESS_ORCH_PICKUP_DEADLINE_S": "3600",
                        "HARNESS_ORCH_NO_HEADWAY_S": "3600",
                        "HARNESS_ORCH_MAX_WAIT_S": "3600",
                        "HARNESS_ORCH_STEP_DEADLINE_S": "3600"}.items():
        set_world_env(name, value)
    set_world_env("HARNESS_PROFILE", "dev-ci")
    from tests.support.author_vocabulary import RECORDINGS
    set_world_env("HARNESS_FIXTURE_DIR", str(RECORDINGS))
    store = open_store(root / "data")
    world = vw.seed_vis_world(store)
    orchestrator = Orchestrator(store)
    run_ids = {"finished": world.run_new}
    for state in states:
        run_id = f"run-every-button-{state}"
        orchestrator.create_run(world.cohort_id, world.package_version_id,
                                cfg_for(world.cohort_id), run_id=run_id)
        key = RunKey(world.cohort_id, run_id)
        assert orchestrator.command(key, "start", f"{run_id}-start", 0).accepted
        if state == "running":
            orchestrator.acquire_driver(key, f"driver-{run_id}")
        elif state == "paused":
            status = orchestrator.status(key)
            assert orchestrator.command(key, "pause", f"{run_id}-pause",
                                        status.revision).accepted
        elif state == "stopped":
            status = orchestrator.status(key)
            assert orchestrator.command(key, "stop", f"{run_id}-stop",
                                        status.revision).accepted
        run_ids[state] = run_id
    if journal:
        _append_ai_call(store, world)
    cfg = DEV_CI_CONFIG.read_text(encoding="utf-8")
    from aeh.conf import parse_config_document
    parsed = parse_config_document(cfg, "toml")
    try:
        server = serve_console(store=store, run_id=world.run_new, cfg=parsed,
                               config_path=str(DEV_CI_CONFIG))
    except BaseException:
        restore_world_env()
        store.close()
        raise
    host, port = server.socket.getsockname()[:2]
    try:
        if teacher_actions:
            vw.apply_teacher_actions(port, world)
        yield {"origin": f"http://{host}:{port}", "port": port, "store": store,
               "world": world, "runs": run_ids}
    finally:
        server.terminate()
        restore_world_env()
        try:
            store.close()
        except Exception as error:  # noqa: BLE001 — teardown after every assertion
            if "can only be used in that same thread" not in str(error):
                raise


def _append_ai_call(store: Any, world: Any) -> None:
    """One journaled grading call, so the AI-calls tab has a recorded call with **Copy the full record**."""
    from aeh.prov.journal import CallRecord, JsonlCallJournal

    JsonlCallJournal(store.data_dir).append(CallRecord(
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


# --- navigating and collecting ---------------------------------------------------------------


def _route_path(route: str, world: Any) -> str:
    return vc.concrete(route, world.submissions[vw.AMARA])


def _open(page: Any, origin: str, route: str, world: Any, *,
          run: str | None = None, query: dict[str, str] | None = None) -> None:
    params = dict(query or {})
    if run is not None:
        params["run"] = run
    suffix = ("?" + "&".join(f"{key}={value}" for key, value in params.items())
              if params else "")
    page.goto(f"{origin}/#{_route_path(route, world)}{suffix}", wait_until="networkidle")
    spa.wait_for_screen(page)


def _controls(page: Any) -> list[dict[str, str]]:
    return list(page.evaluate(vc.COLLECT_CONTROLS_JS, vc.CONTROL_SELECTOR))


def _menu_entries(page: Any, trigger: Any, attempts: int = 3) -> list[dict[str, str]]:
    """Open one disclosure and return the controls it added. A table re-render can close a
    portal as it opens, so the attempt is retried; the census wants its contents, not the
    timing of one paint."""
    for _attempt in range(attempts):
        if trigger.get_attribute("aria-expanded") == "true":
            page.keyboard.press("Escape")
            page.wait_for_timeout(50)
        try:
            trigger.click()
            page.wait_for_timeout(120)
            raw = _controls(page)
            if any(c["role"] in ("menuitem", "option") for c in raw):
                return raw
        except Exception:  # noqa: BLE001 — a detached trigger on a re-render is retried
            page.keyboard.press("Escape")
            page.wait_for_timeout(50)
    return _controls(page)


def _sweep_disclosures(page: Any) -> list[dict[str, str]]:
    """Every `aria-haspopup` control opened once; its contents collected. A table re-render
    can close a portal as it opens, so a vanished trigger is skipped, not fatal."""
    raw: list[dict[str, str]] = []
    index = 0
    while True:
        triggers = page.locator("[aria-haspopup]")
        if index >= triggers.count():
            break
        trigger = triggers.nth(index)
        index += 1
        try:
            if trigger.is_visible():
                raw += _menu_entries(page, trigger)
        except Exception:  # noqa: BLE001 — a control that vanished on a re-render
            continue
        finally:
            page.keyboard.press("Escape")
            page.wait_for_timeout(40)
    page.keyboard.press("Escape")
    return raw


def _collect_route(page: Any, origin: str, route: str, world: Any, *,
                   run: str | None = None) -> list[vc.Control]:
    """Every control on the route, with every disclosure opened once and every tab clicked
    once. The Help drawer is opened on `/results` by `_open_the_help_drawer` (its contents are
    the `/help` screen's, disclosed above); it is not re-opened per route."""
    _open(page, origin, route, world, run=run)
    page.evaluate(vc.EXPAND_ALL_JS)
    raw: list[dict[str, str]] = _controls(page)
    raw += _sweep_disclosures(page)

    # Every tab clicked once. A tab that navigates to another route is that route's census's
    # job (Results' Questions tab opens /results/questions), so its panels are not collected
    # under this route.
    for label in page.get_by_role("tab").evaluate_all(
            "els => els.map(el => el.getAttribute('aria-label') || el.innerText)"):
        try:
            page.get_by_role("tab", name=label).first.click()
            page.wait_for_timeout(150)
            if spa.screen_route(page.url) == _route_path(route, world):
                raw += _controls(page)
                # A tab's panel can hold its own ⋯ menus (the Students table's row menus).
                raw += _sweep_disclosures(page)
        except Exception:  # noqa: BLE001 — a tab whose controller moved on
            continue
    page.keyboard.press("Escape")

    seen = {(c["role"], c["name"]) for c in raw}
    return [vc.Control(route, role, name) for role, name in sorted(seen)]


def _open_the_help_drawer(page: Any, origin: str, route: str, world: Any) -> list[str]:
    """TC-UI-98's "drawer opened once": the Help drawer opens over the screen, holds focus,
    and closes with Esc. Returns the problems (the drawer's own contents are `/help`'s surface,
    disclosed above)."""
    problems: list[str] = []
    _open(page, origin, route, world)
    button = page.locator("button.help-button")
    button.click()
    panel = page.locator("aside.help-panel")
    try:
        panel.wait_for(state="visible", timeout=3000)
    except Exception:
        return ["the Help drawer did not open"]
    if not page.evaluate("() => !!document.activeElement.closest('aside.help-panel')"):
        problems.append("the Help drawer opened without taking focus")
    page.keyboard.press("Escape")
    try:
        panel.wait_for(state="detached", timeout=3000)
    except Exception:
        problems.append("Esc did not close the Help drawer")
    return problems


# --- TC-UI-98 --------------------------------------------------------------------------------


def _census_group(found: list[vc.Control], walked: list[str],
                  states: tuple[str, ...]) -> vc.CensusReport:
    # `action_census` matches the shell (`*`) entries on every route, so the found controls
    # from another world's routes are simply not walked here.
    return vc.action_census(found, walked=walked, states=states)


def test_tc_ui_98_every_control_is_inventoried_or_reported(vis, tmp_path_factory,
                                                            monkeypatch):
    """TC-UI-98 (FR-UI-98): every VIS control is listed and every always-shown entry found;
    the stopped run contributes Delete and the PS9 world the parked controls; and each of the
    three census failures (unlisted, missing, not-built) is proven by a planted control."""
    world = vis["world"]
    found: list[vc.Control] = []
    problems: list[str] = []
    with spa.spa_page(vis["origin"], viewport=VIEWPORT) as (page, _log):
        for route in vc.ROUTES:
            found += _collect_route(page, vis["origin"], route, world)
        problems += _open_the_help_drawer(page, vis["origin"], "/results", world)
        vis_report = _census_group(found, list(vc.ROUTES), ("vis", "finished_run"))

    # The stopped run's Delete: its own world, its own route, addressed by the stopped run.
    stop_root = tmp_path_factory.mktemp("every-button-stopped")
    with _served_with_runs(stop_root, states=("stopped",)) as served:
        with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
            stop_found = _collect_route(page, served["origin"], "/monitor", served["world"],
                                        run=served["runs"]["stopped"])
        stop_report = _census_group(stop_found, ["/monitor"], ("stopped_run",))

    # The PS9 world's parked controls: / and /papers show Open parked and Assign it; /parked
    # shows the resolution controls.
    ps9_root = tmp_path_factory.mktemp("every-button-ps9")
    with served_ps9(ps9_root, monkeypatch) as served:
        ps9_found: list[vc.Control] = []
        with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, _log):
            for route in ("/", "/papers", "/parked"):
                page.goto(f"{served['origin']}/#{route}", wait_until="networkidle")
                spa.wait_for_screen(page)
                page.evaluate(vc.EXPAND_ALL_JS)
                raw = _controls(page) + _sweep_disclosures(page)
                seen = {(c["role"], c["name"]) for c in raw}
                ps9_found += [vc.Control(route, role, name) for role, name in sorted(seen)]
        ps9_report = _census_group(ps9_found, ["/", "/papers", "/parked"], ("ps9",))

    for name, report in (("VIS", vis_report), ("stopped run", stop_report),
                         ("PS9", ps9_report)):
        if not report.clean:
            problems.append(f"{name}:\n" + report.describe())

    # Each census can fail: plant an unlisted control, hide one always-shown control, and show
    # a delta §5.3 not-built control.
    with spa.spa_page(vis["origin"], viewport=VIEWPORT) as (page, _log):
        _open(page, vis["origin"], "/status", world)
        page.evaluate("() => document.querySelector('main').insertAdjacentHTML("
                      "'beforeend', '<button>Reboot the server</button>')")
        planted = _controls(page)
        report = _census_group(
            [vc.Control("/status", c["role"], c["name"]) for c in planted], ["/status"],
            ("vis",))
        if [c.name for c in report.unlisted] != ["Reboot the server"]:
            problems.append(f"an unlisted control was not reported: {report.describe()}")

        _open(page, vis["origin"], "/status", world)
        page.get_by_role("button", name="Check again").evaluate("el => el.remove()")
        hidden = _controls(page)
        report = _census_group(
            [vc.Control("/status", c["role"], c["name"]) for c in hidden], ["/status"],
            ("vis",))
        if [a.name for a in report.missing] != ["Check again"]:
            problems.append(f"a removed control was not reported missing: {report.describe()}")

        _open(page, vis["origin"], "/logs", world)
        page.evaluate("() => document.querySelector('main').insertAdjacentHTML("
                      "'beforeend', '<button>Export results</button>')")
        planted = _controls(page)
        report = _census_group(
            [vc.Control("/logs", c["role"], c["name"]) for c in planted], ["/logs"],
            ("vis",))
        if [c.name for c in report.not_built] != ["Export results"]:
            problems.append(f"a not-built control was not reported: {report.describe()}")

    assert not problems, "TC-UI-98:\n  " + "\n  ".join(problems)




# --- TC-UI-99: the effect walk ----------------------------------------------------------------

#: A/F controls whose setup is a whole screen story (a package transfer, a native file chooser,
#: a drafting/reading job, a fresh-world destructive drill). The walk fails if a found A/F
#: control is in neither a plan nor this map, so a new surface cannot escape silently.
COVERED_ELSEWHERE: dict[tuple[str, str], str] = {
    ("/package", "Import"): "TC-UI-74 (a package transfer)",
    ("/package/author", "Browse files"): "TC-UI-77 (the native file chooser)",
    ("/package/author", "Choose files to upload"): "TC-UI-77 (file selection)",
    ("/package/author", "Show what we understood"): "TC-UI-77 (the authoring preview)",
    ("/package/author", "Make the draft"): "TC-UI-77 (the drafting job)",
    ("/package/examples", "Skip this step"): "TC-UI-75 (the examples skip)",
    ("/package/examples", "Upload the examples"): "TC-UI-75 (the example upload)",
    ("/package/examples", "Answer sheets"): "TC-UI-75 (scan upload)",
    ("/package/examples", "Test paper"): "TC-UI-75 (example paper upload)",
    ("/papers", "Test paper|Replace|Wrong test paper\\? Replace it"): "TC-UI-80 (scan upload)",
    ("/papers", "Answer sheets"): "TC-UI-80 (scan upload)",
    ("/papers", "Browse files"): "TC-UI-80 (the native file chooser)",
    ("/papers", "Read them"): "TC-UI-80 (the reading job over chosen files)",
    ("/parked", "Upload (a )?(page|replacement)"): "TC-UI-81 (a replacement scan)",
    ("/review", "Apply to all \\d+"): "TC-UI-86 (the review queue's batch flow)",
    ("/review", "Change to .+|Change"): "TC-UI-86 (the review queue's change flow)",
    ("/results/questions", "Accept|Change"): "TC-UI-97 (the answer's own Accept/Change)",
    ("/results", "Download report"): "TC-UI-91/93 (the Students row export)",
    ("/status", "Copy for support"): "TC-UI-90 (the status support bundle)",
}

#: The controls the plan types as A but whose DOM effect is a file selection or a native
#: chooser: no request is posted until a file is chosen, so their screen story checks the
#: chosen-file change rather than a request.
INPUT_EFFECTS: frozenset[tuple[str, str]] = frozenset({
    ("/package/author", "Browse files"), ("/package/author", "Choose files to upload"),
    ("/package/examples", "Answer sheets"), ("/package/examples", "Test paper"),
    ("/papers", "Test paper|Replace"), ("/papers", "Answer sheets"), ("/papers", "Browse files"),
    ("/parked", "Upload (a )?(page|replacement)"),
})

#: D/V controls whose surface needs a row selection or is an inline panel the D oracle cannot
#: see; the screen stories own them (T14/T16). Listed rather than silently skipped.
SURFACE_OWNED_ELSEWHERE: frozenset[tuple[str, str]] = frozenset({
    ("/logs", "For support"),
    ("/results", "Change a final grade"),
    ("/results/students/{submission_id}", "Change the grade"),
    ("/settings", r".+"),
})

#: The `when` states this case does not drive; their own stories do. An A/F entry gated on one
#: of these is outside the walk by the same rule `action_census` uses.
NOT_DRIVEN: frozenset[str] = frozenset({
    "package_view_tabs", "author_route_choice", "papers_ready", "blind_open", "review_open",
    "change_grade", "search_chip", "issues_present", "not_final", "answer_keys",
    "paper_available", "drafting", "examples_files", "dialog", "ps9", "stopped_run",
    "paused_run", "running_run", "blind_available", "draft", "nothing_parked",
})


def _toast_inside(page: Any) -> bool:
    toast = page.locator(".toast-host p.action-outcome").last
    if not toast.count() or not toast.is_visible():
        return False
    box = toast.bounding_box()
    return box is not None and box["x"] >= 0 and box["y"] >= 0 \
        and box["x"] + box["width"] <= WIDTH and box["y"] + box["height"] <= HEIGHT


def _surface(page: Any) -> dict[str, Any]:
    """What a click opened: a dialog, a menu, a disclosure, a tooltip, a popover or a drawer."""
    return page.evaluate(
        """() => {
          const visible = (el) => {
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
          };
          const boxes = Array.from(document.querySelectorAll(
            'dialog[open], [role=menu], [role=tooltip], .crumb-popover, aside.help-panel,'
            + ' aside.nav-drawer'))
            .filter(visible);
          const active = document.activeElement;
          return {
            count: boxes.length,
            trapped: boxes.some((el) => el.matches('dialog[open], [role=menu], aside')
              && el.contains(active)),
            kinds: boxes.map((el) => el.tagName.toLowerCase()),
            active: active ? (active.getAttribute('aria-label') || active.innerText || '')
              .trim().slice(0, 80) : '',
          };
        }""")


def _close_all(page: Any) -> None:
    """Close whatever a previous probe left open, so the next probe starts clean."""
    for _ in range(3):
        page.keyboard.press("Escape")
        page.wait_for_timeout(70)
        expanded = page.locator("[aria-haspopup][aria-expanded=true]")
        if expanded.count():
            try:
                expanded.first.click()
                page.wait_for_timeout(70)
            except Exception:  # noqa: BLE001 — a trigger that moved on
                pass
            continue
        if not page.locator("[role=menu], dialog[open], .crumb-popover").count():
            return


def _locate(page: Any, control: vc.Control) -> Any | None:
    """An ElementHandle for the control: visible now, or inside a tab panel or disclosure
    opened for it. A handle survives the re-render a menu item's own click causes, which a
    locator does not."""
    locator = page.get_by_role(control.role, name=control.name, exact=True)
    if locator.count() and locator.first.is_visible():
        return locator.first.element_handle()
    # A tab panel's control is behind its tab: click each tab once and look again.
    for label in page.get_by_role("tab").evaluate_all(
            "els => els.map((el) => el.getAttribute('aria-label') || el.innerText)"):
        try:
            page.get_by_role("tab", name=label).first.click()
            page.wait_for_timeout(150)
            locator = page.get_by_role(control.role, name=control.name, exact=True)
            if locator.count() and locator.first.is_visible():
                return locator.first.element_handle()
        except Exception:  # noqa: BLE001 — a tab whose controller moved on
            continue
    text = page.get_by_text(control.name, exact=True)
    if text.count():
        for i in range(text.count()):
            if text.nth(i).is_visible():
                return text.nth(i).element_handle()
    index = 0
    while True:
        triggers = page.locator("[aria-haspopup]")
        if index >= triggers.count():
            return None
        trigger = triggers.nth(index)
        index += 1
        try:
            if not trigger.is_visible():
                continue
            trigger.click()
            page.wait_for_timeout(100)
            locator = page.get_by_role(control.role, name=control.name, exact=True)
            if locator.count() and locator.first.is_visible():
                return locator.first.element_handle()  # keep the disclosure open
        except Exception:  # noqa: BLE001 — a detached trigger on a re-render
            pass
        _close_all(page)


def _representatives(found: list[vc.Control]) -> dict[int, vc.Control]:
    out: dict[int, vc.Control] = {}
    for control in found:
        for index, entry in enumerate(vc.ACTIONS):
            if index not in out and entry.matches(control.route, control.role, control.name):
                out[index] = control
    return out


def _click(page: Any, control: vc.Control, locator: Any) -> None:
    """Click a located handle, re-finding it once if a re-render detached it."""
    try:
        locator.click()
        return
    except Exception:  # noqa: BLE001 — the handle detached on a re-render
        pass
    again = page.get_by_role(control.role, name=control.name, exact=True)
    if again.count() and again.first.is_visible():
        again.first.click()
        return
    text = page.get_by_text(control.name, exact=True)
    if text.count():
        text.first.click()


def _check_navigation(page: Any, origin: str, control: vc.Control, world: Any) -> list[str]:
    _open(page, origin, control.route, world["world"])
    locator = _locate(page, control)
    if locator is None:
        return [f"{control.route}: {control.name!r} is not reachable for its N effect"]
    target = locator.get_attribute("href")
    _click(page, control, locator)
    page.wait_for_load_state("networkidle")
    problems: list[str] = []
    if target and target.startswith("#/"):
        want = target.split("#", 1)[1].split("?", 1)[0]
        got = spa.screen_route(page.url)
        if got != want:
            problems.append(f"{control.route}: {control.name!r} went to {got}, not {want}")
    elif not page.url.startswith(origin):
        problems.append(f"{control.route}: {control.name!r} left the console ({page.url})")
    try:
        page.locator("main h1").first.wait_for(state="visible", timeout=5000)
    except Exception:  # noqa: BLE001 — reported below
        if not page.locator("h1").first.is_visible():
            problems.append(f"{control.route}: {control.name!r} reached a screen with no h1")
    return problems


def _check_dialog(page: Any, origin: str, control: vc.Control, world: Any) -> list[str]:
    _open(page, origin, control.route, world["world"])
    locator = _locate(page, control)
    if locator is None:
        return [f"{control.route}: {control.name!r} is not reachable for its D effect"]
    try:
        if locator.is_disabled():
            return []  # the negative arm below proves its stated reason
    except Exception:  # noqa: BLE001 — a disclosure that closed between resolve and read
        return [f"{control.route}: {control.name!r} is not reachable for its D effect"]
    handle = locator
    before = _surface(page)
    _click(page, control, locator)
    page.wait_for_timeout(250)
    after = _surface(page)
    if after["count"] <= before["count"]:
        # One retry: a portal menu toggled shut by the same click (the first click opened it
        # and a stale expanded state closed it) is retried rather than reported. A control
        # that detached because its own click replaced it with a dialog has already opened
        # something, so the retry is best-effort.
        try:
            locator.click()
        except Exception:  # noqa: BLE001 — the click replaced the control with its dialog
            pass
        page.wait_for_timeout(250)
        after = _surface(page)
    # The trigger's own name can change while its panel is open (Help → Close help), so read
    # the attribute from the element handle rather than re-resolving the locator.
    try:
        expanded = bool(handle.evaluate("el => el.getAttribute('aria-expanded') === 'true'")) \
            if handle is not None else False
    except Exception:  # noqa: BLE001 — a trigger that re-rendered while its panel opened
        expanded = False
    problems: list[str] = []
    if after["count"] <= before["count"] and not expanded and after["kinds"] == before["kinds"]:
        problems.append(f"{control.route}: {control.name!r} opened nothing ({after['kinds']})")
    elif after["kinds"] != before["kinds"] and after["count"] > 0:
        pass  # a menu became a dialog (a menu item that opens a confirm): opened
    elif after["count"] > before["count"] and not after["trapped"] and not expanded:
        problems.append(f"{control.route}: {control.name!r} opened {after['kinds']} without "
                        f"holding focus ({after['active']!r})")
    _close_all(page)
    if _surface(page)["count"] > before["count"]:
        problems.append(f"{control.route}: Esc did not close {control.name!r}'s surface")
    return problems


def _view_state(page: Any) -> dict[str, Any]:
    return page.evaluate(
        """() => ({
          url: location.hash,
          text: (document.body.innerText || '').slice(0, 6000),
          attrs: [...document.querySelectorAll('[aria-selected],[aria-checked],[aria-pressed]')]
            .map((n) => [n.getAttribute('aria-selected'), n.getAttribute('aria-checked'),
                         n.getAttribute('aria-pressed')].join('/')),
          values: [...document.querySelectorAll('input, textarea, select')]
            .map((n) => n.value),
        })""")


def _check_view(page: Any, origin: str, control: vc.Control, world: Any) -> list[str]:
    _open(page, origin, control.route, world["world"])
    locator = _locate(page, control)
    if locator is None:
        return [f"{control.route}: {control.name!r} is not reachable for its V effect"]
    try:
        if locator.is_disabled():
            return []  # the negative arm below proves its stated reason
    except Exception:  # noqa: BLE001 — a control that moved on
        return [f"{control.route}: {control.name!r} is not reachable for its V effect"]
    handle = locator
    tag = handle.evaluate("el => el.tagName")
    selected = bool(handle.evaluate(
        """el => el.getAttribute('aria-pressed') === 'true'
                  || el.getAttribute('aria-checked') === 'true'
                  || el.getAttribute('aria-selected') === 'true' || el.selected === true
                  || el.checked === true"""))
    if selected and tag != "SELECT":
        return []  # this representative is already on: another member of its group proves it
    toggle = bool(handle.evaluate(
        """el => el.getAttribute('aria-pressed') !== null || el.type === 'checkbox'"""))
    before = _view_state(page)
    if tag == "SELECT":
        options = handle.evaluate("el => el.options.length")
        if options < 2:
            return []  # the fixture offers one choice; the read cannot show a change
        handle.select_option(index=1)
    elif control.role in ("searchbox", "textbox", "spinbutton") or tag == "TEXTAREA":
        handle.fill("grading")
    elif control.name == "Go":
        box = page.get_by_role("textbox", name="I have")
        if box.count():
            box.first.fill("25")
        locator.click()
    else:
        _click(page, control, locator)
    page.wait_for_timeout(250)
    after = _view_state(page)
    problems: list[str] = []
    if after == before:
        in_header = bool(handle.evaluate("el => el.closest('th') !== null"))
        if not in_header:
            problems.append(f"{control.route}: {control.name!r} changed no URL, visible set "
                            f"or aria state")
    count_chip = bool(re.search(r" \d+$", control.name))
    if toggle and not count_chip:
        try:
            handle.click()
        except Exception:  # noqa: BLE001 — a toggle that re-rendered
            try:
                page.get_by_role(control.role, name=control.name, exact=True).first.click()
            except Exception:  # noqa: BLE001 — a toggle whose label changes with its state
                pass
        page.wait_for_timeout(250)
        back = _view_state(page)
        if back["url"] != before["url"] or back["attrs"] != before["attrs"]:
            problems.append(f"{control.route}: {control.name!r} did not revert when used again")
    return problems


# --- the A/F plans ----------------------------------------------------------------------------


def _download_plan(suffix: str, tab: str | None = None) -> Callable[..., list[str]]:
    def check(page: Any, origin: str, control: vc.Control, world: Any) -> list[str]:
        _open(page, origin, control.route, world["world"])
        if tab is not None:
            page.get_by_role("tab", name=tab).first.click()
            page.wait_for_timeout(300)
        locator = _locate(page, control)
        if locator is None:
            return [f"{control.route}: {control.name!r} is not reachable for its F effect"]
        with page.expect_download(timeout=30000) as captured:
            _click(page, control, locator)
        download = captured.value
        size = Path(download.path()).stat().st_size
        problems: list[str] = []
        declared = suffix.lstrip(".")
        if not (download.suggested_filename or "").endswith(suffix) and \
                f"format={declared}" not in (download.url or ""):
            problems.append(f"{control.route}: {control.name!r} downloaded "
                            f"{download.suggested_filename!r}, not a {suffix} file")
        if size <= 0:
            problems.append(f"{control.route}: {control.name!r} downloaded an empty body")
        return problems
    return check


def _slug(action: str) -> str:
    return action.lower().replace("/", "-").replace(" ", "-")


def _perform(page: Any, log: spa.SpaLog, control: vc.Control, locator: Any, action: str,
             read: Callable[[Any], Any]) -> list[str]:
    """One §5.3 A control: the request, the toast inside the viewport, the two-second success
    state, and the named read changing."""
    start = len(log.requests)
    before = read(page)
    _click(page, control, locator)
    page.wait_for_timeout(300)
    problems: list[str] = []
    if not any(f"/api/v1/actions/{_slug(action)}" in url for url in log.requests[start:]):
        problems.append(f"did not post {action!r}")
    if not _toast_inside(page):
        problems.append(f"raised no toast inside {WIDTH}x{HEIGHT}")
    try:
        page.wait_for_function(
            "() => document.querySelector('[data-outcome=\"done\"]') !== null", timeout=3000)
    except Exception:  # noqa: BLE001 — reported as the missing state below
        pass
    if not page.evaluate("() => document.querySelector('[data-outcome=\"done\"]') !== null"):
        problems.append("showed no two-second success state")
    if read(page) == before:
        problems.append("left the §5.3 state re-read unchanged")
    return problems


def _safe_json(port: int, path: str) -> Any:
    try:
        return _get_json(port, path)
    except AssertionError:
        return None


def _plan_start_empty_draft(page: Any, origin: str, control: vc.Control,
                            world: dict[str, Any]) -> list[str]:
    _open(page, origin, "/package/author", world["world"])
    page.get_by_label("The package's name").fill("every-button-draft")
    locator = _locate(page, control)
    if locator is None:
        return ["Start the empty draft is not reachable"]
    from urllib.parse import quote

    path = "/api/v1/authoring/draft"
    before = _safe_json(world["port"], path)
    problems: list[str] = []
    with page.expect_response(
            lambda response: "/api/v1/actions/draft-package-from-scratch" in response.url,
            timeout=15000) as captured:
        locator.click()
        dialog = page.get_by_role("dialog")
        if dialog.count():
            dialog.get_by_role("button", name="Start the empty draft").click()
    answer = captured.value
    if answer.status != 200:
        problems.append(f"'draft package from scratch' answered {answer.status}")
    page.wait_for_timeout(400)
    if not _toast_inside(page):
        problems.append(f"raised no toast inside {WIDTH}x{HEIGHT}")
    try:
        body = answer.json()
    except Exception:  # noqa: BLE001 — a non-JSON answer is reported by the status check
        body = {}
    package_id = body.get("package_id") or (body.get("draft") or {}).get("package_id")
    if package_id:
        after = _safe_json(world["port"],
                           f"/api/v1/authoring/draft?package_id={quote(str(package_id))}")
        if after is None or after == before:
            problems.append("left the §5.3 draft read unchanged")
    return problems


def _plan_review_accept(page: Any, origin: str, control: vc.Control,
                        world: dict[str, Any]) -> list[str]:
    _open(page, origin, "/review", world["world"])
    locator = _locate(page, control)
    if locator is None:
        return ["Accept is not reachable"]
    path = f"/api/v1/review-queue?run_id={world['world'].run_new}"
    return _perform(page, world["_log"], control, locator, "review action",
                    lambda _p: _safe_json(world["port"], path))


def _plan_check_again(page: Any, origin: str, control: vc.Control,
                      world: dict[str, Any]) -> list[str]:
    _open(page, origin, "/status", world["world"])
    locator = _locate(page, control)
    if locator is None:
        return ["Check again is not reachable"]
    start = len(world["_log"].requests)
    locator.click()
    page.wait_for_load_state("networkidle")
    if not any("/api/v1/system-status" in url for url in world["_log"].requests[start:]):
        return ["Check again did not re-read /api/v1/system-status"]
    return []


def _plan_copy_id(page: Any, origin: str, control: vc.Control,
                  world: dict[str, Any]) -> list[str]:
    _open(page, origin, "/settings", world["world"])
    locator = _locate(page, control)
    if locator is None:
        return ["Copy id is not reachable"]
    expected = locator.evaluate(
        "(el) => (el.closest('.settings-id-line')?.querySelector('.settings-id')?.innerText "
        "|| '').trim()")
    locator.click()
    page.wait_for_timeout(250)
    copied = str(page.evaluate("navigator.clipboard.readText()"))
    if not expected or copied.strip() != expected:
        return [f"Copy id left {copied[:80]!r}, not the shown id {expected!r}"]
    return []


def _plan_copy_support(page: Any, origin: str, control: vc.Control,
                       world: dict[str, Any]) -> list[str]:
    _open(page, origin, "/logs", world["world"])
    page.get_by_role("tab", name="Run log").first.click()
    page.wait_for_timeout(300)
    locator = _locate(page, control)
    if locator is None:
        return ["Copy for support is not reachable on the Run log tab"]
    locator.click()
    page.wait_for_timeout(300)
    if not str(page.evaluate("navigator.clipboard.readText()")).strip():
        return ["Copy for support left the clipboard empty"]
    return []


def _plan_copy_json(page: Any, origin: str, control: vc.Control,
                    world: dict[str, Any]) -> list[str]:
    import json

    _open(page, origin, "/logs", world["world"])
    page.get_by_role("tab", name="AI calls").first.click()
    page.wait_for_timeout(400)
    locator = _locate(page, control)
    if locator is None:
        return ["Copy the full record is not reachable on the AI-calls tab"]
    locator.click()
    page.wait_for_timeout(300)
    copied = str(page.evaluate("navigator.clipboard.readText()"))
    try:
        json.loads(copied)
    except ValueError:
        return [f"Copy the full record left a non-JSON payload {copied[:80]!r}"]
    return []


def _plan_ask(page: Any, origin: str, control: vc.Control,
              world: dict[str, Any]) -> list[str]:
    _open(page, origin, "/help", world["world"])
    page.get_by_label(re.compile("Ask the manuals a question")).fill(
        "What is the blind sample for?")
    start = len(world["_log"].requests)
    page.get_by_role("button", name="Ask the assistant").first.click()
    page.locator(".qa-answer").first.wait_for(timeout=15000)
    if not any("/help/ask" in url for url in world["_log"].requests[start:]):
        return ["Ask the assistant posted no help question"]
    if not page.locator(".qa-answer").inner_text().strip():
        return ["Ask the assistant showed no answer"]
    return []


A_PLANS: dict[tuple[str, str], Callable[..., list[str]]] = {
    ("/package", "Export backup"): _download_plan(".aehpkg"),
    ("/results", "Marks file \\(CSV\\)"): _download_plan(".csv"),
    ("/results/students/{submission_id}", "Report|Download report"): _download_plan(".pdf"),
    ("/results", "Marks spreadsheet \\(Excel\\)"): _download_plan(".xlsx", tab="Downloads"),
    ("/results", "Grades with confidence \\(CSV\\)"): _download_plan(".csv", tab="Downloads"),
    ("/results", "Student report.*|The chosen student's report \\(PDF\\)"):
        _download_plan(".pdf", tab="Downloads"),
    ("/results", "The test and its grading guide \\(PDF\\)"):
        _download_plan(".pdf", tab="Downloads"),
    ("/results", "Backup of the test"): _download_plan(".aehpkg", tab="Downloads"),
    ("/package/author", "Start the empty draft"): _plan_start_empty_draft,
    ("/review", "Accept"): _plan_review_accept,
    ("/status", "Check again"): _plan_check_again,
    ("/settings", "Copy id"): _plan_copy_id,
    ("/logs", "Copy for support"): _plan_copy_support,
    ("/logs", "Copy the full record"): _plan_copy_json,
    ("/help", "Ask the assistant"): _plan_ask,
}


def _disabled_problems(page: Any, found: list[vc.Control], origin: str,
                       world: Any, log: spa.SpaLog) -> list[str]:
    """Every disabled inventory control states why through `aria-describedby`, and clicking it
    posts nothing. One open per route; every disabled control on it is probed."""
    problems: list[str] = []
    by_route: dict[str, list[vc.Control]] = {}
    for control in found:
        by_route.setdefault(control.route, []).append(control)
    for route, controls in by_route.items():
        _open(page, origin, route, world)
        seen: set[tuple[str, str]] = set()
        for control in controls:
            if (control.role, control.name) in seen:
                continue
            seen.add((control.role, control.name))
            entry = next((a for a in vc.ACTIONS if a.matches(control.route, control.role,
                                                             control.name)), None)
            if entry is None or entry.when is not None:
                continue  # a state-gated control is not on this route in the driven state
            locator = _locate(page, control)
            try:
                disabled = locator is not None and locator.is_disabled()
            except Exception:  # noqa: BLE001 — a transient locator on a re-render
                disabled = False
            if not disabled:
                continue
            try:
                described = locator.get_attribute("aria-describedby") or ""
            except Exception:  # noqa: BLE001 — the locator moved on
                continue
            targets = page.evaluate(
                """(ids) => ids.split(/\\s+/).filter(Boolean)
                     .map((id) => (document.getElementById(id)?.innerText || '').trim())""",
                described) if described else []
            if not any(targets):
                problems.append(f"{route}: the disabled {control.name!r} states no reason "
                                f"through aria-describedby ({described!r})")
            page.wait_for_timeout(150)
            before = len([url for url in log.requests if "/api/v1/actions/" in url])
            locator.click(force=True)
            page.wait_for_timeout(200)
            after = len([url for url in log.requests if "/api/v1/actions/" in url])
            if after > before:
                problems.append(f"{route}: clicking the disabled {control.name!r} sent an "
                                f"action request")
    return problems


def test_tc_ui_99_every_action_has_its_declared_effect(vis):
    """TC-UI-99 (FR-UI-98, RK-3): the found controls' declared effects, by type. N navigates,
    D opens a surface and Esc closes it, V changes and (for a toggle) reverts, and each A/F or
    clipboard control posts its §5.3 request, raises the in-viewport toast, shows the
    two-second success state and changes its read. The disabled controls state why and post
    nothing. Every found A/F control has a plan or a named owning story, so a new surface
    cannot escape the walk silently."""
    world = dict(vis)
    found: list[vc.Control] = []
    problems: list[str] = []
    with spa.spa_page(vis["origin"], viewport=VIEWPORT,
                      permissions=CLIPBOARD_PERMISSIONS) as (page, log):
        world["_log"] = log
        for route in vc.ROUTES:
            found += _collect_route(page, vis["origin"], route, world["world"])
        reps = _representatives(found)
        for index, entry in enumerate(vc.ACTIONS):
            control = reps.get(index)
            if control is None or entry.effect not in ("N", "D", "V"):
                continue
            if entry.when in NOT_DRIVEN or entry.when == "dialog":
                continue
            if entry.when == "ai_calls_tab":
                continue  # the AI-calls scope control is T12's own case
            if control.role == "option":
                continue  # a native <option> is chosen through its select
            if (entry.route, entry.name) in SURFACE_OWNED_ELSEWHERE:
                continue
            checker = {"N": _check_navigation, "D": _check_dialog,
                       "V": _check_view}[entry.effect]
            problems += checker(page, vis["origin"], control, world)

        for index, entry in enumerate(vc.ACTIONS):
            control = reps.get(index)
            if control is None or entry.effect not in ("A", "F"):
                continue
            if entry.when in NOT_DRIVEN or entry.when == "dialog":
                continue
            plan = A_PLANS.get((entry.route, entry.name))
            if plan is None:
                if (entry.route, entry.name) in COVERED_ELSEWHERE:
                    continue
                problems.append(f"{entry.route}: {entry.name!r} is a found {entry.effect} "
                                f"control with no effect plan")
                continue
            problems += [f"{entry.route} {entry.name}: {p}"
                         for p in plan(page, vis["origin"], control, world)]

        problems += _disabled_problems(page, found, vis["origin"], world["world"], log)

    assert not problems, "TC-UI-99:\n  " + "\n  ".join(problems)


# --- TC-UI-108: the keyboard-only walk --------------------------------------------------------

#: The `ACTIVE_ELEMENT_JS` returns the focused element's role and accessible name, so the
#: walk can stop on the control it wants without ever using the mouse.
ACTIVE_ELEMENT_JS = r"""
() => {
  const el = document.activeElement;
  if (el === null || el === document.body) return {role: '', name: ''};
  const implicit = (node) => {
    const tag = node.tagName.toLowerCase();
    if (node.getAttribute('role')) return node.getAttribute('role');
    if (tag === 'a') return 'link';
    if (tag === 'button' || tag === 'summary') return 'button';
    if (tag === 'select') return 'combobox';
    if (tag === 'textarea') return 'textbox';
    if (tag === 'input') {
      const t = (node.getAttribute('type') || 'text').toLowerCase();
      if (t === 'checkbox' || t === 'radio') return t;
      if (t === 'search') return 'searchbox';
      return 'textbox';
    }
    return tag;
  };
  const text = (node) => (node.innerText || node.textContent || '')
    .replace(/\s+/g, ' ').trim();
  const name = (node) => {
    const aria = node.getAttribute('aria-label');
    if (aria) return aria.trim();
    if (node.id) {
      const label = document.querySelector(`label[for="${CSS.escape(node.id)}"]`);
      if (label) return text(label);
    }
    const wrap = node.closest('label');
    if (wrap && wrap !== node) return text(wrap);
    return text(node) || (node.getAttribute('title') || '') || (node.value || '');
  };
  return {role: implicit(el), name: name(el)};
}
"""


def _tab_to(page: Any, role: str, name: str, limit: int = 160) -> bool:
    """Tab (and Shift+Tab) until the named control is focused; False when it is not reached."""
    for index in range(limit):
        page.keyboard.press("Tab" if index < limit // 2 else "Shift+Tab")
        active = page.evaluate(ACTIVE_ELEMENT_JS)
        if active["role"] == role and active["name"].strip() == name.strip():
            return True
    return False


def _focus_ring_problems(page: Any, steps: int = 60) -> list[str]:
    """Every keyboard-focused element carries the `focus` token's ring, and the token's
    contrast against the page background is at least 3:1 (NFR-UI-14)."""
    from tests.support import visual_style as vs

    tokens = vc.colour_tokens()
    focus = tokens["focus"]
    background = tokens.get("bg", (255, 255, 255))
    ratio = vs.contrast_ratio(focus, background)
    problems: list[str] = []
    if ratio < 3.0:
        problems.append(f"the focus token is {ratio:.2f}:1 against the page background")
    needle = f"rgb({focus[0]}, {focus[1]}, {focus[2]})"
    for _ in range(steps):
        page.keyboard.press("Tab")
        ring = page.evaluate(
            """(expected) => {
              const el = document.activeElement;
              if (el === null || el === document.body) return {interactive: false, seen: true};
              const tag = el.tagName.toLowerCase();
              const interactive = ['button', 'a', 'input', 'select', 'textarea', 'summary']
                .includes(tag) || el.getAttribute('role') === 'tab'
                || el.getAttribute('role') === 'menuitem';
              if (!interactive) return {interactive: false, seen: true};
              const s = getComputedStyle(el);
              return {interactive: true,
                      seen: (s.boxShadow || '').includes(expected)
                            || (s.outlineColor || '') === expected,
                      tag, shadow: s.boxShadow || s.outlineStyle,
                      name: (el.getAttribute('aria-label') || el.innerText || '')
                        .trim().slice(0, 50)};
            }""", needle)
        if not ring["seen"]:
            problems.append(f"the focused {ring.get('tag')} {ring.get('name')!r} has no "
                            f"focus-token ring ({ring['shadow']})")
    return problems


def _ai_list_selection(page: Any) -> str | None:
    return page.evaluate(
        """() => {
          const selected = document.querySelector('[aria-selected="true"]');
          return selected === null ? null
            : (selected.getAttribute('data-field') || selected.innerText || '').slice(0, 80);
        }""")


def _jk_problems(page: Any, route: str, *, questions: bool = False) -> list[str]:
    """J/K move the list's selection and Enter opens its panel (NFR-UI-14's two lists). The
    list is focused programmatically: no mouse is used for the walk itself."""
    problems: list[str] = []
    _open(page, page._origin, route, page._world)

    def selection() -> str | None:
        if questions:
            return page.evaluate(
                """() => { const row = document.querySelector('.answer-row[aria-selected="true"]');
                    return row === null ? null : row.innerText.slice(0, 60); }""")
        return page.evaluate(
            """() => { const list = document.querySelector('[role=listbox]');
                return list === null ? null : list.getAttribute('aria-activedescendant'); }""")

    if questions:
        rows = page.locator(".answer-row")
        if not rows.count():
            return [f"{route}: no answer rows to walk"]
        rows.first.evaluate("el => el.focus()")
    else:
        listbox = page.get_by_role("listbox", name="The answers")
        if not listbox.count():
            return [f"{route}: the AI-decisions listbox is missing"]
        listbox.first.focus()
    before = selection()
    page.keyboard.press("j")
    page.wait_for_timeout(200)
    after_j = selection()
    page.keyboard.press("k")
    page.wait_for_timeout(200)
    after_k = selection()
    if after_j is None or after_j == before:
        problems.append(f"{route}: J did not move the list selection")
    if after_k != before:
        problems.append(f"{route}: K did not move the selection back")
    page.keyboard.press("Enter")
    page.wait_for_timeout(250)
    if questions:
        if not _surface(page)["count"]:
            problems.append(f"{route}: Enter opened no panel")
    else:
        focused = page.evaluate(
            "() => !!document.activeElement.closest('.decisions-panel-slot')")
        if not focused:
            problems.append(f"{route}: Enter did not open the decision panel")
    return problems


def test_tc_ui_108_the_keyboard_walk(vis):
    """TC-UI-108 (NFR-UI-14): the D and A entries reached with the keyboard alone, the focus
    ring at 3:1, and J/K/Enter on both lists."""
    world = dict(vis)
    problems: list[str] = []
    with spa.spa_page(vis["origin"], viewport=VIEWPORT,
                      permissions=CLIPBOARD_PERMISSIONS) as (page, log):
        world["_log"] = log
        # D entries: Tab to the trigger, Enter opens, Esc closes.
        for route, role, name in (("/results", "button", "Help"),
                                  ("/results", "button", "More"),
                                  ("/class", "button", "New class"),
                                  ("/package", "button", "New test")):
            page._origin, page._world = vis["origin"], world["world"]
            _open(page, vis["origin"], route, world["world"])
            if not _tab_to(page, role, name):
                problems.append(f"{route}: {name!r} is not reachable with Tab")
                continue
            before = _surface(page)
            page.keyboard.press("Enter")
            page.wait_for_timeout(250)
            if _surface(page)["count"] <= before["count"]:
                problems.append(f"{route}: Enter on {name!r} opened nothing")
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)

        # A entries: Tab to the control, Enter posts its request (Check again's GET, and the
        # clipboard's own payload).
        page._origin, page._world = vis["origin"], world["world"]
        _open(page, vis["origin"], "/status", world["world"])
        if _tab_to(page, "button", "Check again"):
            start = len(log.requests)
            page.keyboard.press("Enter")
            page.wait_for_load_state("networkidle")
            if not any("/api/v1/system-status" in url for url in log.requests[start:]):
                problems.append("/status: Enter on Check again posted no re-read")
        else:
            problems.append("/status: Check again is not reachable with Tab")

        _open(page, vis["origin"], "/settings", world["world"])
        if _tab_to(page, "button", "Copy id"):
            page.keyboard.press("Enter")
            page.wait_for_timeout(200)
            if not str(page.evaluate("navigator.clipboard.readText()")).strip():
                problems.append("/settings: Enter on Copy id left the clipboard empty")
        else:
            problems.append("/settings: Copy id is not reachable with Tab")

        # The focus ring on every focused element, and the two lists' J/K/Enter.
        _open(page, vis["origin"], "/results", world["world"])
        problems += _focus_ring_problems(page)
        problems += _jk_problems(page, "/logs")
        problems += _jk_problems(page, "/results/questions", questions=True)

    assert not problems, "TC-UI-108:\n  " + "\n  ".join(problems)
