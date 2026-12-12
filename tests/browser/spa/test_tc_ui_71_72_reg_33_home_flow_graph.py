"""T10 (#1089) — the home dashboard and the nine-stage flow graph.
Test plan `docs/design/console_visual_test_plan.md` §3.4 and §3.16 (T10), delta FR-UI-76 /
FR-UI-77 (which amends FR-UI-02 and FR-UI-09).

- **TC-UI-71** the home dashboard (FR-UI-76, FR-UI-02) — in each of the VIS world's four
  states: the section order; `p.wizard-next` naming the stage `derivation.ts` derives; one
  hero primary, the next stage's action, the only primary above the fold; the four tiles
  equal to their source reads and to hand-computed constants; the newest five `/api/v1/logs`
  events in order; the page within 1.3 × 900 px; no "Go to" card.
- **TC-UI-72** the flow graph (FR-UI-77, FR-UI-09) — the list/row structure, the Prepare
  lanes and stage 5's column, the eight edges drawn between the right nodes and toned by
  their source's state, the six-row state table (the current stage is the one the hero
  names), the copy at 1023 px and 639 px, and the Done row's teal check (its own case, red
  against today's `success`-green glyph).
- **TC-REG-33** VI-042: no `span.stage-action` text on a stage whose badge is Done.

**The four states** (TC-UI-71's input) are four separate stores, each behind its own loopback
console, because one store's packages, runs and papers would otherwise leak into another's
derivation:

| state | store |
|---|---|
| empty data folder | nothing at all |
| class only | the VIS world's own class (id, consent class, five-student roster), nothing else |
| test published | that class, plus the shipped ENG7 package built and published |
| run finished | the VIS world (`tests/support/visual_world.py`) with its teacher's actions applied |

TC-UI-71 gains two arms the four states cannot prove: the run-finished world with Amara's
paper parked (the Needs-you tile's parked term, and Papers read without the parked sheet)
and the same world with four failed grading steps (seven log records, so the list must drop
two). TC-UI-72's state table adds three derivations of the VIS world — the focused run made
`pending` (Queued), one paper parked (Blocked) and the focused run made `running` (Running) —
so every row of the table is reached by a real stored state, never a styled fixture.

**The impact callout's "non-empty" rule.** TC-UI-71 shows the callout only when it has a
statement to show. With a published version that statement is the impact read's own
`regrading.detail` (the case fetches the read and compares). With none, the console makes no
impact request at all — asserted from the request log — and says, in the derivation's own
words (FR-CONSOLE-49's fallback), that nothing unpublished can have anything downstream; the
callout is never rendered empty.

**Oracles.** The reads are the same server the page was served from (`/api/v1/context`,
`papers`, `parked`, `review-queue`, `results/screen`, `logs`, `impact`), fetched in the same
case; and every figure also has a **hand-written constant** (the four states' tiles, next
lines, actions and activity texts), so a read and a screen wrong together are still caught.
Colour follows the token table (`visual_census.colour_tokens`): the Done node's teal is the
`secondary` token, the raised current node's shadow is the `md` token. TC-UI-72's derivation
arm — "TC-REQ-137 is unchanged and green" — is carried by
`tests/browser/spa/test_tc_req_137_wizard_derivation.py`, not duplicated here.

**One plan word the shipped build reads differently.** TC-UI-71's parenthetical example has
the empty folder's hero reading "Set up a class"; the hero's oracle is the *next stage's
action* from `derivation.ts`, whose stage 1 action is "Create the class" (delta §8 row 0's
"Set up a class" is the `/class` screen's own title). This case asserts the derivation's
action, hand-constant and cross-checked against the rendered stage row.

**One coverage gap, named rather than hidden.** The VIS world's run-finished state is fully
settled (every grade final), so its Graded tile carries no "(n provisional)" bracket; that
bracket's arithmetic is held by `graded_text`'s negative case, not by a rendered world. No
state of the four the plan names has a provisional grade, so no rendered case can exercise
it here.

**Isolation.** A real console process on a seeded real store; the only double is
`RecordedFixtureProvider` at the provider seam (§2.2). Motion is disabled everywhere except
TC-UI-72's Running row, which needs it on (and then asserts it is off under
`prefers-reduced-motion`). Markers `browser` + `integration`: outside the fast tier.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any

import pytest

from tests.support import clarity_world, spa, visual_census as vc, visual_world as vw
from tests.support.console_redesign_world import _close_console_store, _get_json
from tests.support.impl import require_path

pytestmark = [pytest.mark.browser, pytest.mark.integration]

#: TC-UI-71's height budget is stated at 1440 × 900 (FR-UI-76); the graph is read at 1280.
DESKTOP = {"width": 1440, "height": vc.VIEWPORT_HEIGHT}
GRAPH_DESKTOP = {"width": 1280, "height": vc.VIEWPORT_HEIGHT}
NARROW = {"width": 1023, "height": vc.VIEWPORT_HEIGHT}
PHONE_EDGE = {"width": 639, "height": 844}
PAGE_BUDGET_PX = 1.3 * vc.VIEWPORT_HEIGHT
HOME = "/"

#: How long `main`'s text must hold still before a probe reads the page (seam 3).
SETTLE_MS = int(os.environ.get("HARNESS_UI_SETTLE_MS", "400"))
#: How long the home's later reads may take to land (seam 3).
READY_WAIT_S = float(os.environ.get("HARNESS_UI_READ_WAIT_S", "20"))

# The class-only and published states are the VIS world's own class (`visual_world.COHORT_ID`,
# its five-student roster) at earlier stages; only the run's own data is absent.
STAMP = clarity_world.STAMP
#: The graph's edges (FR-UI-77): Prepare's two lanes join at 5, then the run runs in order.
EDGES = ((1, 5), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (7, 8), (8, 9))
#: The nine stages in the flow list's order (derivation.ts's `STAGE_LABELS`).
STAGES = (
    "Create the class", "Create the test package", "Review the draft", "Approve the package",
    "Upload the papers", "Reading the papers", "Start the grading run", "Review the results",
    "Export the results",
)
#: The legend's wording for each state (`stageStateLabel`).
BADGE = {"done": "Done", "in_progress": "In progress", "not_started": "Not started",
         "needs_attention": "Needs attention", "queued": "Queued", "failed": "Failed"}
DASH = "—"

# --- the four states' hand-computed constants -------------------------------------------------

#: `p.wizard-next`'s exact text, worked out by hand from `derivation.ts` (stationary stage,
#: its action, and `nextLine`'s "label — action" / "label." rule).
EXPECTED_NEXT = {
    "empty": "Next: Create the class.",
    "class_only": "Next: Create the test package — Create the package",
    "published": "Next: Upload the papers.",
    "run_finished": "Next: Upload the papers.",
    # The same run-finished home with one paper parked and with failed grading steps: the
    # next stage is still Upload the papers (the fifth student has none).
    "parked": "Next: Upload the papers.",
    "many_events": "Next: Upload the papers.",
}
#: The hero primary's accessible name: the next stage's action.
EXPECTED_ACTION = {
    "empty": "Create the class",
    "class_only": "Create the package",
    "published": "Upload the papers",
    "run_finished": "Upload the papers",
    "parked": "Upload the papers",
    "many_events": "Upload the papers",
}
#: The four tiles' values, worked out by hand from the state's own data: Students = roster
#: length (— until a class is read); Papers read = the papers read's non-parked papers;
#: Graded = the results read's graded students, provisional in brackets; Needs you = the
#: review queue's length + the park's count for the class.
EXPECTED_TILES = {
    "empty": {"Students": DASH, "Papers read": DASH, "Graded": "0", "Needs you": "0"},
    "class_only": {"Students": "5", "Papers read": "0", "Graded": "0", "Needs you": "0"},
    "published": {"Students": "5", "Papers read": "0", "Graded": "0", "Needs you": "0"},
    # VIS: 5 on the roster, 4 papers read (Luis Ortega has none), 4 graded and all final, 5
    # queued for review and nothing parked.
    "run_finished": {"Students": "5", "Papers read": "4", "Graded": "4", "Needs you": "5"},
    # The same, with Amara's paper parked: 3 papers read, 4 graded, 5 to review + 1 parked.
    "parked": {"Students": "5", "Papers read": "3", "Graded": "4", "Needs you": "6"},
    "many_events": {"Students": "5", "Papers read": "4", "Graded": "4", "Needs you": "5"},
}
#: The Needs-you tile's own sub-line: "<n> to review · <n> parked".
EXPECTED_NEEDS_SUB = {
    "empty": "0 to review · 0 parked",
    "class_only": "0 to review · 0 parked",
    "published": "0 to review · 0 parked",
    "run_finished": "5 to review · 0 parked",
    "parked": "5 to review · 1 parked",
    "many_events": "5 to review · 0 parked",
}
#: The activity list's texts, newest first — the run's records by their `at` stamps (the
#: summary and problem records carry none and follow the two milestones in the read's own
#: order); no run, no events. The many-events world holds seven records, so the last two (the
#: fourth and fifth failed steps' groups) must fall off the five.
EXPECTED_ACTIVITY = {
    "empty": (),
    "class_only": (),
    "published": (),
    "run_finished": ("The grading run finished.", "The grading run started.",
                     "Grading — 44 done."),
    "parked": ("The grading run finished.", "The grading run started.",
               "Grading — 44 done."),
    "many_events": ("The grading run finished.", "The grading run started.",
                    "Grading — 40 done, 4 failed.",
                    "1 step gave up at grading point C_Q1_aspect1.",
                    "1 step gave up at grading point C_Q1_aspect2."),
}
ACTIVITY_EMPTY_TEXT = "Nothing has happened in this run yet."


# --- pure checks (each has a negative case below) ---------------------------------------------

HOME_SECTIONS = ("header", "hero", "impact", "graph", "tiles", "activity")


def section_kinds(classes: list[str]) -> list[str]:
    """The home's top-level children as their section names: the order FR-UI-76 fixes. Each
    input is `<tag>.<classes>` as the probe collects them."""
    kinds: list[str] = []
    for raw in classes:
        names = raw.partition(".")[2].split()
        if "page-header" in names:
            kinds.append("header")
        elif "home-hero" in names:
            kinds.append("hero")
        elif "wizard-impact" in names:
            kinds.append("impact")
        elif "flow-graph" in names:
            kinds.append("graph")
        elif "home-tiles" in names:
            kinds.append("tiles")
        elif "home-activity" in names:
            kinds.append("activity")
        else:
            kinds.append("other:" + raw)
    return kinds


def order_problems(kinds: list[str]) -> list[str]:
    """The section order FR-UI-76 fixes: header, hero, [impact], graph, tiles, activity. The
    impact callout is optional (it shows only with something to say), every other section
    exactly once and in place."""
    problems = []
    required = list(HOME_SECTIONS[:2] + HOME_SECTIONS[3:])
    rest = [kind for kind in kinds if kind != "impact"]
    if rest != required:
        problems.append(f"the home's sections read {kinds}, not {list(HOME_SECTIONS)} with the "
                        f"impact optional")
    if "impact" in kinds:
        if "hero" in kinds and kinds.index("impact") < kinds.index("hero"):
            problems.append(f"the impact callout sits before the hero: {kinds}")
        if "graph" in kinds and kinds.index("impact") > kinds.index("graph"):
            problems.append(f"the impact callout sits after the flow graph: {kinds}")
    return problems


def newest_events(records: list[dict[str, Any]], limit: int = 5) -> list[str]:
    """The newest `limit` log events' texts, newest first: by `at` descending, a record
    carrying no stamp after every stamped one (the reads' records order is not the rule)."""
    ordered = sorted(records,
                     key=lambda record: (record.get("at") is not None, record.get("at") or ""),
                     reverse=True)
    return [str(record.get("text") or "") for record in ordered[:limit]]


def graded_text(students: list[dict[str, Any]]) -> str:
    """The Graded tile's value: the graded students' count, the provisional count in
    brackets when there is one."""
    graded = [student for student in students if student.get("total") is not None]
    provisional = [student for student in graded if student.get("state") != "final"]
    return f"{len(graded)}" + (f" ({len(provisional)} provisional)" if provisional else "")


def done_with_action(rows: list[dict[str, Any]]) -> list[int]:
    """The stages whose badge reads Done yet whose row carries action *text* — VI-042's
    shape. An empty `span.stage-action` offers nothing and is not the defect (TC-REG-33's
    own wording: no action text)."""
    return [int(row["index"]) for row in rows
            if str(row.get("badgeText") or "") == BADGE["done"]
            and (row.get("actionText") or "").strip()]


def computed_shadow(token: str) -> str:
    """A `shadow` token in `getComputedStyle`'s order (colour first, offsets in px)."""
    match = re.fullmatch(r"(.*?)\s*((?:rgba?|hsla?)\(.*\)|#[0-9a-fA-F]{3,8})", token.strip())
    assert match, f"not a shadow token: {token!r}"
    offsets = [part if part.endswith("px") else f"{part}px" for part in match.group(1).split()]
    offsets += ["0px"] * (4 - len(offsets))  # the computed form names x, y, blur and spread
    return " ".join([match.group(2), *offsets])


def _rgb(value: str) -> tuple[int, int, int]:
    numbers = [int(n) for n in re.findall(r"\d+", value)[:3]]
    assert len(numbers) == 3, f"not an rgb() colour: {value!r}"
    return numbers[0], numbers[1], numbers[2]


# --- the served worlds ------------------------------------------------------------------------

def _empty(store: Any) -> None:
    """The empty data folder: nothing seeded."""
    return None


def _class_only(store: Any) -> None:
    """The VIS world's class — the same id, consent class and five-student roster — with no
    test, no paper and no run: the plan's "class only" state."""
    from aeh.orch.cohorts import RosterEntry, create_cohort

    create_cohort(store, vw.COHORT_ID, vw.CONSENT_CLASS,
                  [RosterEntry(full_name=name, student_ref=vw.ref_of(name))
                   for name in vw.ROSTER],
                  created_at=STAMP)
    return None


def _published(store: Any) -> None:
    """The class plus the shipped ENG7 package, built and published through the shipped path."""
    _class_only(store)
    clarity_world.build_eng7_package(store)
    return None


def _vis_variant(mutate: Callable[[Any, Any], None]
                 ) -> tuple[Callable[[Any], str], Callable[[int, Any], None]]:
    """A VIS-world derivation: seed the world, then — after the console has served it and the
    teacher's own actions (the blind sample skipped on both runs, the accept and the change)
    have landed through the console's API — apply one stored change. The change comes last
    because a run made `pending` or `running` cannot take the blind-sample skip."""
    holder: dict[str, Any] = {}

    def seed(store: Any) -> str:
        holder["world"] = vw.seed_vis_world(store)
        return holder["world"].run_new

    def after(port: int, store: Any) -> None:
        world = holder["world"]
        vw.apply_teacher_actions(port, world)
        with store.cohort(world.cohort_id).transaction() as tx:
            mutate(tx, world)

    return seed, after


def _queue_run(tx: Any, world: Any) -> None:
    """The focused run waits its turn: `derivation.ts`'s stage-7 queued arm. Its start stamp
    stays put, so it is still the class's newest run and stays in focus."""
    tx.execute("UPDATE run SET status = 'pending', completed_at = NULL WHERE run_id = :r",
               r=world.run_new)


def _park_one_paper(tx: Any, world: Any) -> None:
    """Amara's paper parked, with the ingest status the park's reason reads: stage 6's
    needs-attention arm."""
    tx.execute("UPDATE submission SET quarantined = 1, ingest_status = 'unreadable', "
               "v3_identity = '' WHERE submission_id = :s", s=world.submissions[vw.AMARA])


def _run_grading(tx: Any, world: Any) -> None:
    """The focused run grading: stage 7's in-progress arm and its animated ring."""
    tx.execute("UPDATE run SET status = 'running', completed_at = NULL WHERE run_id = :r",
               r=world.run_new)


#: Four grading points whose steps gave up, one per (criterion, judge) group — the logs
#: read's four problem records, so the run carries seven records and the home may list five.
_FAILED_STEPS = (("C_Q1_aspect1", "judge-1"), ("C_Q1_aspect2", "judge-2"),
                 ("C_Q2", "judge-3"), ("C_Q3", "judge-1"))


def _fail_steps(tx: Any, world: Any) -> None:
    """Four worked grading points recorded as failed, with their error text: the run's log
    then holds more events than the home's five."""
    submission = world.submissions[vw.AMARA]
    for criterion, judge in _FAILED_STEPS:
        tx.execute(
            "UPDATE work_unit SET status = 'failed', last_error = 'the grader gave up' "
            "WHERE run_id = :r AND submission_id = :s AND criterion_id = :c AND judge_id = :j",
            r=world.run_new, s=submission, c=criterion, j=judge)


@contextmanager
def _console(root: Path, seed: Callable[[Any], Any],
             after: Callable[[int, Any], None] | None = None) -> Iterator[dict[str, Any]]:
    """A real console on a real loopback port over a real store seeded by `seed(store)`;
    whatever the seeder returns names the run in focus. `after(port, store)` runs once the
    console is serving (the teacher's own actions, then the state's stored change)."""
    from aeh.console import serve_console
    from aeh.store import open_store

    root.mkdir(parents=True, exist_ok=True)
    store = open_store(root)
    try:
        focused = seed(store)
        server = serve_console(store=store, run_id=focused, cfg=None, config_path=None)
        host, port = server.socket.getsockname()[:2]
        if after is not None:
            after(port, store)
    except BaseException:
        _close_console_store(store)
        raise
    try:
        yield {"origin": f"http://{host}:{port}", "port": port, "store": store,
               "world": None, "run_id": focused}
    finally:
        try:
            server.terminate()
        finally:
            _close_console_store(store)


@pytest.fixture(scope="module")
def worlds(tmp_path_factory: Any) -> Iterator[dict[str, dict[str, Any]]]:
    """TC-UI-71's four states, each on its own store and console."""
    require_path(spa.BUNDLE_INDEX, "the committed SPA bundle (FR-UI-01)", issue="#634")
    patcher = pytest.MonkeyPatch()
    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
        patcher.delenv(name, raising=False)
    try:
        with ExitStack() as stack:
            served = {
                "empty": stack.enter_context(
                    _console(tmp_path_factory.mktemp("tc711-empty"), _empty)),
                "class_only": stack.enter_context(
                    _console(tmp_path_factory.mktemp("tc711-class"), _class_only)),
                "published": stack.enter_context(
                    _console(tmp_path_factory.mktemp("tc711-published"), _published)),
                "run_finished": stack.enter_context(
                    vw.serve_vis_world(tmp_path_factory.mktemp("tc711-vis"))),
            }
            yield served
    finally:
        patcher.undo()


@pytest.fixture(scope="module")
def variants(tmp_path_factory: Any,
             worlds: dict[str, dict[str, Any]]) -> Iterator[dict[str, dict[str, Any]]]:
    """TC-UI-72's three extra derivations of the VIS world (Queued, Blocked, Running) and
    TC-UI-71's many-events arm (the Blocked world serves the parked-papers arm too)."""
    with ExitStack() as stack:
        yield {
            name: stack.enter_context(_console(tmp_path_factory.mktemp("tc712-" + name),
                                               *_vis_variant(mutate)))
            for name, mutate in (("queued", _queue_run), ("blocked", _park_one_paper),
                                 ("running", _run_grading), ("many_events", _fail_steps))
        }


# --- the browser plumbing ----------------------------------------------------------------------

_HOME_PROBE = r"""
() => {
  const home = document.querySelector('main .home');
  if (!home) return null;
  const text = (el) => (el ? (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim() : null);
  const hero = document.querySelector('.home-hero');
  const primary = [...document.querySelectorAll('.button-primary')].map((el) => {
    const r = el.getBoundingClientRect();
    return {name: text(el), top: r.top, bottom: r.bottom, inHero: !!(hero && hero.contains(el))};
  });
  const tiles = [...document.querySelectorAll('.home-tiles .stat-tile')].map((tile) => ({
    label: text(tile.querySelector('.stat-label')),
    value: text(tile.querySelector('.stat-value')),
    sub: text(tile.querySelector('.stat-sub')),
    links: [...tile.querySelectorAll('a')].map((a) => ({text: text(a), href: a.getAttribute('href')})),
  }));
  const activity = document.querySelector('.home-activity');
  const ol = document.querySelector('.flow-graph > ol[aria-label="The nine stages"]');
  const rows = ol ? [...ol.querySelectorAll(':scope > li.stage')].map((li, index) => {
    const r = li.getBoundingClientRect();
    const a = li.querySelector('a.stage-row');
    const badge = a ? a.querySelector('span.badge') : null;
    const glyph = badge ? badge.querySelector('svg') : null;
    const action = li.querySelector('span.stage-action');
    const flag = li.querySelector('.flow-flag');
    return {
      index: index + 1,
      classes: li.className.split(/\s+/).filter(Boolean),
      aria: a ? a.getAttribute('aria-label') : null,
      ariaHidden: a ? a.getAttribute('aria-hidden') : null,
      ariaCurrent: a ? a.getAttribute('aria-current') : null,
      href: a ? a.getAttribute('href') : null,
      label: text(li.querySelector('.stage-label')),
      badgeText: text(badge),
      badgeClass: badge ? badge.className : null,
      badgeHidden: badge ? badge.getAttribute('aria-hidden') : null,
      glyph: glyph ? glyph.getAttribute('class') : null,
      glyphColor: glyph ? getComputedStyle(glyph).color : null,
      glyphStroke: glyph ? getComputedStyle(glyph).stroke : null,
      glyphAnimation: glyph ? getComputedStyle(glyph).animationName : null,
      glyphDuration: glyph ? getComputedStyle(glyph).animationDuration : null,
      detail: text(li.querySelector('.stage-detail')),
      detailHidden: li.querySelector('.stage-detail') ? li.querySelector('.stage-detail').getAttribute('aria-hidden') : null,
      hasAction: !!action,
      actionText: action ? text(action).replace(/^Next action:\s*/, '') : null,
      actionCount: li.querySelectorAll('span.stage-action').length,
      title: li.getAttribute('title'),
      shadow: getComputedStyle(li).boxShadow,
      border: getComputedStyle(li).borderColor,
      flag: text(flag),
      text: text(li),
      x: r.x, y: r.y, bottom: r.bottom, width: r.width, height: r.height,
    };
  }) : [];
  const svg = document.querySelector('.flow-graph svg.flow-edges');
  const graph = document.querySelector('.flow-graph');
  return {
    sections: [...home.children].map((el) => el.tagName.toLowerCase() + '.' + el.className),
    next: text(document.querySelector('p.wizard-next')),
    impact: text(document.querySelector('.wizard-impact')),
    impactCount: document.querySelectorAll('.wizard-impact').length,
    heroPrimaries: hero ? hero.querySelectorAll('.button-primary').length : 0,
    primary,
    tiles,
    activity: {
      events: [...document.querySelectorAll('.home-activity ol.timeline > li.timeline-event')]
        .map((li) => text(li.querySelector('.timeline-text'))),
      empty: text(document.querySelector('.home-activity .home-activity-empty')),
      seeAll: (() => {
        const link = activity ? activity.querySelector('a[href*="#/logs"]') : null;
        return link ? link.getAttribute('href') : null;
      })(),
    },
    rows,
    graphListHidden: ol ? ol.getAttribute('aria-hidden') : null,
    graphRowsHidden: graph ? [...graph.querySelectorAll('[aria-hidden="true"]')]
      .map((el) => el.tagName.toLowerCase() + '.' + el.className) : [],
    svgHidden: svg ? svg.getAttribute('aria-hidden') : null,
    svgDisplay: svg ? getComputedStyle(svg).display : null,
    listDisplay: ol ? getComputedStyle(ol).display : null,
    listDirection: ol ? getComputedStyle(ol).flexDirection : null,
    edges: [...document.querySelectorAll('.flow-graph svg.flow-edges path')].map((path) => {
      const length = path.getTotalLength();
      const start = path.getPointAtLength(0);
      const end = path.getPointAtLength(length);
      return {dash: getComputedStyle(path).strokeDasharray,
              stroke: getComputedStyle(path).stroke,
              start: [start.x, start.y], end: [end.x, end.y]};
    }),
    graphBox: graph ? {left: graph.getBoundingClientRect().left,
                       top: graph.getBoundingClientRect().top} : null,
    width: getComputedStyle(document.querySelector('main')).width,
    height: document.documentElement.scrollHeight,
    mainText: text(document.querySelector('main')),
    destinations: document.querySelectorAll('main nav[aria-label="Destinations"]').length,
  };
}"""


_FOCUSABLE_STAGE_LINKS = re.compile(r"^Stage \d: ")


def _settle(page: Any) -> None:
    page.wait_for_function(
        """(ms) => { const m = document.querySelector('main'); if (!m) return false;
            const sig = m.innerText.length + ':' + m.querySelectorAll('*').length;
            const now = performance.now();
            if (window.__t10sig !== sig) { window.__t10sig = sig; window.__t10at = now; return false; }
            return now - window.__t10at >= ms; }""", arg=SETTLE_MS, polling=100)


def _open(page: Any, origin: str, motion: str = "reduce") -> dict[str, Any]:
    """Open the home and wait until the flow graph and the four tiles have rendered. The
    teacher's reduced-motion preference is on by default (§2.6: every browser case but
    TC-UI-107); the Running row asks for motion explicitly."""
    page.emulate_media(reduced_motion=motion)
    page.goto(f"{origin}/#{HOME}", wait_until="networkidle")
    page.locator('.flow-graph > ol[aria-label="The nine stages"] > li.stage').first.wait_for(
        state="visible", timeout=spa.STEP_TIMEOUT_MS)
    _settle(page)
    probe = page.evaluate(_HOME_PROBE)
    assert probe is not None, "the home did not render a section.home"
    return probe


def _await(page: Any, predicate: Callable[[dict[str, Any]], bool], what: str) -> dict[str, Any]:
    """Poll the probe until `predicate` holds, never past `READY_WAIT_S`; a home that never
    gets there fails naming what it was waiting for and what it showed."""
    deadline = time.monotonic() + READY_WAIT_S
    while True:
        probe = page.evaluate(_HOME_PROBE)
        if probe is not None and predicate(probe):
            return probe
        if time.monotonic() >= deadline:
            raise AssertionError(f"the home never reached {what}; it shows "
                                 f"{json.dumps(probe)[:1500]}")
        page.wait_for_timeout(100)


def _fail(problems: list[str]) -> None:
    assert not problems, "\n".join(dict.fromkeys(problems))


def _state_of(row: dict[str, Any]) -> str:
    """The stage state a row's class names (`stage-<state>`), "" when it carries none."""
    for name in row["classes"]:
        if name.startswith("stage-") and name != "stage":
            return name[len("stage-"):]
    return ""


def _row(probe: dict[str, Any], number: int) -> dict[str, Any]:
    return probe["rows"][number - 1]


# --- the reads the screen must equal ------------------------------------------------------------

def _selection(port: int) -> dict[str, Any]:
    """The home's own selection (FR-UI-72's resolution, in its single-entity form): the one
    class, its newest run, and the run's (or the store's only) package."""
    context = _get_json(port, "/api/v1/context")
    by_id: dict[str, Any] = {}
    for entry in [*context["classes"], *context["cohorts"]]:
        by_id.setdefault(entry["cohort_id"], entry)
    classes = list(by_id)
    cls = classes[0] if len(classes) == 1 else None
    runs = [run for run in context["runs"] if cls is None or run["cohort_id"] == cls]
    runs.sort(key=lambda run: (run.get("started_at") or "", run["run_id"]), reverse=True)
    run = runs[0] if runs else None
    package = None
    if run is not None:
        package = run["package_id"]
    elif len(context["packages"]) == 1:
        package = context["packages"][0]["package_id"]
    return {"class": cls, "run": None if run is None else run["run_id"], "package": package,
            "context_packages": context["packages"]}


def _tiles_from_reads(port: int, selection: dict[str, Any], parked: dict[str, Any]) -> dict[str, str]:
    """The four tiles' values from the reads the page renders them from (§2.3)."""
    cls, run = selection["class"], selection["run"]
    if cls is None:
        students = DASH
        read = DASH
    else:
        papers = _get_json(port, f"/api/v1/papers?cohort_id={cls}")
        students = str(papers["summary"]["listed"])
        sheets = papers.get("sheets")
        read = str(len([sheet for sheet in sheets if not sheet.get("parked")])
                   if sheets is not None else papers["summary"].get("with_paper", 0))
    graded = "0"
    to_review = 0
    if run is not None:
        graded = graded_text(_get_json(port, f"/api/v1/results/screen?run_id={run}")["students"])
        queue = _get_json(port, f"/api/v1/review-queue?run_id={run}")
        to_review = int(queue.get("shown_total") or queue.get("flagged_total") or 0)
    parked_count = len([paper for paper in parked.get("parked", [])
                        if cls is None or paper.get("cohort_id") == cls])
    return {"Students": students, "Papers read": read, "Graded": graded,
            "Needs you": str(parked_count + to_review)}


# --- TC-UI-71 — the home dashboard ---------------------------------------------------------------

def _home_problems(state: str, probe: dict[str, Any], served: dict[str, Any],
                   requests: list[str]) -> list[str]:
    problems: list[str] = []
    bugs = [f"{state}: {problem}" for problem in order_problems(
        section_kinds(probe["sections"]))]
    problems += bugs

    rows = probe["rows"]
    if len(rows) != 9:
        return problems + [f"{state}: the flow graph lists {len(rows)} stage(s), not 9"]
    open_rows = [row for row in rows if _state_of(row) != "done"]
    first = next((row for row in open_rows if row["hasAction"]), None) or (
        open_rows[0] if open_rows else None)
    if first is None:
        problems.append(f"{state}: every stage is done, though the world has an open stage")
        return problems

    # p.wizard-next names the next stage from derivation.ts: the hand constant, and the
    # derivation's own rule read off the rendered nine rows.
    action_equals_label = (first["actionText"] is not None
                           and first["actionText"].lower() == (first["label"] or "").lower())
    derived_next = ("Next: " + (first["label"] or "") + "."
                    if first["actionText"] is None or action_equals_label
                    else f"Next: {first['label']} — {first['actionText']}")
    if probe["next"] != EXPECTED_NEXT[state]:
        problems.append(f"{state}: p.wizard-next reads {probe['next']!r}, not the hand "
                        f"constant {EXPECTED_NEXT[state]!r}")
    if probe["next"] != derived_next:
        problems.append(f"{state}: p.wizard-next reads {probe['next']!r}, but the next stage "
                        f"it names ({first['label']!r}) derives {derived_next!r}")
    if first["label"] != STAGES[first["index"] - 1]:
        problems.append(f"{state}: the next stage reads {first['label']!r}, not "
                        f"{STAGES[first['index'] - 1]!r}")

    # The hero's one primary, named after the stage's action, the only primary above the fold
    # (a second primary is only wrong above the fold: FR-UI-76's own rule).
    expected_action = EXPECTED_ACTION[state]
    primary = [button for button in probe["primary"] if button["inHero"]]
    if probe["heroPrimaries"] != 1 or len(primary) != 1:
        problems.append(f"{state}: the hero holds {probe['heroPrimaries']} .button-primary, want 1")
    if primary:
        if primary[0]["name"] != expected_action:
            problems.append(f"{state}: the hero primary reads {primary[0]['name']!r}, not the "
                            f"stage's action {expected_action!r}")
    if first["actionText"] != expected_action:
        problems.append(f"{state}: the next stage's row offers {first['actionText']!r}, not "
                        f"{expected_action!r}")
    above = [button for button in probe["primary"] if button["top"] < vc.VIEWPORT_HEIGHT]
    if [button["name"] for button in above] != [expected_action]:
        problems.append(f"{state}: the primaries above the fold read "
                        f"{[button['name'] for button in above]}, want only {expected_action!r}")

    # The tiles equal the sources, and the hand-computed constants.
    parked = _get_json(served["port"], "/api/v1/parked")
    selection = _selection(served["port"])
    from_reads = _tiles_from_reads(served["port"], selection, parked)
    shown = {tile["label"]: tile["value"] for tile in probe["tiles"] if tile["label"]}
    if [tile["label"] for tile in probe["tiles"]] != ["Students", "Papers read", "Graded",
                                                      "Needs you"]:
        problems.append(f"{state}: the tiles read {[tile['label'] for tile in probe['tiles']]}, "
                        f"not Students, Papers read, Graded, Needs you")
    if shown != from_reads:
        problems.append(f"{state}: the tiles read {shown}, the sources read {from_reads}")
    if shown != EXPECTED_TILES[state]:
        problems.append(f"{state}: the tiles read {shown}, not the hand constants "
                        f"{EXPECTED_TILES[state]}")
    needs = next((tile for tile in probe["tiles"] if tile["label"] == "Needs you"), None)
    if needs is not None:
        if needs["sub"] != EXPECTED_NEEDS_SUB[state]:
            problems.append(f"{state}: the Needs-you tile reads {needs['sub']!r}, not "
                            f"{EXPECTED_NEEDS_SUB[state]!r}")
        hrefs = {link["href"] for link in needs["links"]}
        if not any(href and href.startswith("#/review") for href in hrefs) or \
                not any(href and href.startswith("#/parked") for href in hrefs):
            problems.append(f"{state}: the Needs-you tile does not link on to the review queue "
                            f"and the park: {sorted(str(h) for h in hrefs)}")

    # Activity: the newest five log events, in order.
    if selection["run"] is not None:
        logs = _get_json(served["port"], f"/api/v1/logs?run_id={selection['run']}")
        expected_events = newest_events(logs["records"])
    else:
        expected_events = []
    if probe["activity"]["events"] != expected_events:
        problems.append(f"{state}: the activity list reads {probe['activity']['events']}, "
                        f"the newest five log events are {expected_events}")
    if tuple(probe["activity"]["events"]) != EXPECTED_ACTIVITY[state]:
        problems.append(f"{state}: the activity list reads {probe['activity']['events']}, not "
                        f"the hand constants {list(EXPECTED_ACTIVITY[state])}")
    if len(probe["activity"]["events"]) > 5:
        problems.append(f"{state}: the activity list carries "
                        f"{len(probe['activity']['events'])} events, more than five")
    if not expected_events and probe["activity"]["empty"] != ACTIVITY_EMPTY_TEXT:
        problems.append(f"{state}: with no log events the activity says "
                        f"{probe['activity']['empty']!r}, not {ACTIVITY_EMPTY_TEXT!r}")
    if not (probe["activity"]["seeAll"] or "").startswith("#/logs"):
        problems.append(f"{state}: the activity offers no See all link to #/logs "
                        f"({probe['activity']['seeAll']!r})")

    # The impact callout: between hero and graph, its statement never empty, and equal to the
    # impact read's own words when that read answers. With no published version the console
    # makes no impact request at all and says so in the context's own words (the shipped
    # FR-CONSOLE-49 fallback: "nothing unpublished can have anything downstream"), so the
    # absence of a request is asserted beside the statement.
    if probe["impactCount"] != 1:
        problems.append(f"{state}: {probe['impactCount']} impact callout(s), want one between "
                        f"the hero and the flow graph")
    statement = re.sub(r"^Impact:\s*", "", probe["impact"] or "")
    if not statement:
        problems.append(f"{state}: the impact callout shows no statement")
    published = next((entry for entry in selection["context_packages"]
                      if entry["package_id"] == selection["package"]), None)
    version = None if published is None else published.get("published_version_id")
    impact_requests = [url for url in requests if "/api/v1/impact" in url]
    if version is None:
        if impact_requests:
            problems.append(f"{state}: the impact read was asked for without a published "
                            f"version: {impact_requests}")
    else:
        if not impact_requests:
            problems.append(f"{state}: the impact read was never asked for")
        impact = _get_json(served["port"], f"/api/v1/impact?package_version={version}")
        detail = impact["regrading"]["detail"]
        if statement != detail:
            problems.append(f"{state}: the impact callout reads {statement!r}, the impact read "
                            f"says {detail!r}")

    # The page within its budget, and the Go-to card gone.
    if probe["height"] > PAGE_BUDGET_PX:
        problems.append(f"{state}: the page is {probe['height']}px tall at 1440x900, over "
                        f"1.3 x 900 = {PAGE_BUDGET_PX:.0f}px")
    if re.search(r"\bGo to\b", probe["mainText"] or ""):
        problems.append(f"{state}: a 'Go to' card is still on the home")
    if probe["destinations"]:
        problems.append(f"{state}: a Destinations landmark still sits inside the home's main")
    return problems


def test_tc_ui_71_the_home_dashboard_in_each_of_the_four_states(worlds, variants):
    """`TC-UI-71` — the four VIS states' home dashboards: order, next line, one hero
    primary, tiles equal to their reads and to the hand constants, the newest five events,
    the height budget and the absent Go-to card. Two further arms of the same world exercise
    what the four cannot: one paper parked (the Needs-you tile's parked term and Papers read
    without it) and seven log records (the newest five, the rest dropped)."""
    problems: list[str] = []
    arms = [(state, worlds[state]) for state in
            ("empty", "class_only", "published", "run_finished")]
    arms += [("parked", variants["blocked"]), ("many_events", variants["many_events"])]
    for state, served in arms:
        with spa.spa_page(served["origin"], viewport=DESKTOP) as (page, log):
            _open(page, served["origin"])

            def settled(found: dict[str, Any], state: str = state) -> bool:
                tiles = {tile["label"]: tile["value"] for tile in found["tiles"]}
                expected = EXPECTED_TILES[state]
                return (len(found["rows"]) == 9 and set(tiles) == set(expected)
                        and all(tiles[label] != DASH for label in expected
                                if expected[label] != DASH)
                        and (not EXPECTED_ACTIVITY[state] or found["activity"]["events"])
                        and bool(found["impact"]))

            probe = _await(page, settled, f"the {state} state's reads")
            problems += _home_problems(state, probe, served, log.requests)
            problems += [f"{state}: a request left the console's origin: {url}"
                         for url in log.foreign_requests()]
            problems += [f"{state}: uncaught page error {error!r}" for error in log.page_errors]
            problems += [f"{state}: unhandled rejection {rejection!r}"
                         for rejection in spa.rejections(page)]
    _fail(problems)


# --- TC-UI-72 — the flow graph ------------------------------------------------------------------

def _structure_problems(probe: dict[str, Any], where: str) -> list[str]:
    problems: list[str] = []
    rows = probe["rows"]
    if len(rows) != 9:
        return [f"{where}: ol[aria-label='The nine stages'] > li.stage lists {len(rows)}, not 9"]
    for row in rows:
        number = row["index"]
        if not (row["aria"] or "").startswith(f"Stage {number}: "):
            problems.append(f"{where}: stage {number}'s a.stage-row names {row['aria']!r}, not "
                            f"'Stage {number}: …'")
        if row["ariaHidden"] is not None:
            problems.append(f"{where}: stage {number}'s a.stage-row is aria-hidden")
        for part in ("badgeHidden", "detailHidden"):
            if row.get(part) is not None:
                problems.append(f"{where}: stage {number}'s {part[:-6]} is aria-hidden")
        if not row["badgeClass"]:
            problems.append(f"{where}: stage {number} holds no span.badge")
        if row["detail"] is None:
            problems.append(f"{where}: stage {number} holds no span.stage-detail")
        if row["actionCount"] > 1:
            problems.append(f"{where}: stage {number} holds {row['actionCount']} "
                            f"span.stage-action elements")
    if probe["graphListHidden"] is not None:
        problems.append(f"{where}: the stage list itself is aria-hidden")
    if probe["svgHidden"] != "true":
        problems.append(f"{where}: the edges svg is not aria-hidden (only it may be)")
    return problems


def _placement_problems(probe: dict[str, Any], where: str) -> list[str]:
    problems: list[str] = []
    one, two, three, four, five = (_row(probe, n) for n in (1, 2, 3, 4, 5))
    if abs(one["y"] - two["y"]) <= 1:
        problems.append(f"{where}: stage 1 and stage 2 sit in one row (y {one['y']:.0f} / "
                        f"{two['y']:.0f}); Prepare's Class and Test lanes must be separate")
    if abs(one["x"] - two["x"]) > 1:
        problems.append(f"{where}: stage 1 (x {one['x']:.0f}) and stage 2 (x {two['x']:.0f}) "
                        f"do not start the same Prepare column")
    for other in (three, four):
        if abs(other["y"] - two["y"]) > 1:
            problems.append(f"{where}: stage {other['index']} (y {other['y']:.0f}) is not on "
                            f"stage 2's row (y {two['y']:.0f})")
    if not (five["x"] > four["x"] + 1 and five["x"] > one["x"] + 1):
        problems.append(f"{where}: stage 5's column (x {five['x']:.0f}) is not after Prepare "
                        f"(stages 1 at x {one['x']:.0f}, 4 at x {four['x']:.0f})")
    return problems


def _edge_problems(probe: dict[str, Any], where: str) -> list[str]:
    """The graph's eight edges: each path begins at its source node's right edge and ends at
    its target's left edge, so the drawn pairs are the dependency graph's own; and each
    edge's rule (highlighted into the current stage, solid out of a Done one, dashed out of
    one that is not) holds."""
    problems: list[str] = []
    box = probe["graphBox"]
    if len(probe["edges"]) != len(EDGES):
        problems.append(f"{where}: {len(probe['edges'])} edge(s) drawn, want {len(EDGES)}")
    expected: dict[tuple[int, int], tuple[tuple[float, float], tuple[float, float]]] = {}
    for source, target in EDGES:
        start_row, end_row = _row(probe, source), _row(probe, target)
        expected[(source, target)] = (
            (start_row["x"] + start_row["width"] - box["left"],
             start_row["y"] + start_row["height"] / 2 - box["top"]),
            (end_row["x"] - box["left"], end_row["y"] + end_row["height"] / 2 - box["top"]))
    matched: dict[tuple[int, int], dict[str, Any]] = {}
    for edge in probe["edges"]:
        hits = [pair for pair, (start, end) in expected.items()
                if abs(edge["start"][0] - start[0]) <= 2 and abs(edge["start"][1] - start[1]) <= 2
                and abs(edge["end"][0] - end[0]) <= 2 and abs(edge["end"][1] - end[1]) <= 2]
        if len(hits) != 1:
            problems.append(f"{where}: the edge from {edge['start']} to {edge['end']} matches "
                            f"{len(hits)} stage pair(s), not one: {hits}")
            continue
        matched[hits[0]] = edge
    missing = [pair for pair in EDGES if pair not in matched]
    if missing:
        problems.append(f"{where}: the edges {missing} are not drawn between their stages")
    current = next((row["index"] for row in probe["rows"] if "is-current" in row["classes"]), None)
    highlight = vc.colour_tokens()["highlight"]
    teal = vc.colour_tokens()["secondary"]
    for (source, target), edge in matched.items():
        if target == current:
            want, stroke = "none", highlight     # highlighted into the current node
        elif _state_of(_row(probe, source)) == "done":
            want, stroke = "none", teal          # solid: the step is satisfied
        else:
            want, stroke = None, None            # dashed: not reached yet
        if want is None:
            if edge["dash"] == "none":
                problems.append(f"{where}: the edge {source}->{target} is solid although stage "
                                f"{source} is not Done")
        else:
            if edge["dash"] != want:
                problems.append(f"{where}: the edge {source}->{target} is dashed "
                                f"({edge['dash']!r}), want solid")
            if _rgb(edge["stroke"]) != stroke:
                problems.append(f"{where}: the edge {source}->{target} paints "
                                f"{edge['stroke']!r}, not its tone's token rgb{stroke}")
    return problems


def _current_problems(probe: dict[str, Any], where: str) -> list[str]:
    problems: list[str] = []
    current = [row for row in probe["rows"] if "is-current" in row["classes"]]
    if len(current) != 1:
        return [f"{where}: {len(current)} stage(s) read as current, want exactly one"]
    row = current[0]
    # The current stage is the one the hero names (the derivation's next stage).
    next_line = str(probe.get("next") or "")
    named = next((label for index, label in enumerate(STAGES, start=1)
                  if next_line.startswith(f"Next: {label}")), "")
    if not named:
        problems.append(f"{where}: p.wizard-next names no stage ({next_line!r})")
    elif named != row["label"]:
        problems.append(f"{where}: the current stage is {row['label']!r}, but the hero names "
                        f"{named!r} as the next stage")
    if row["flag"] != "You are here":
        problems.append(f"{where}: the current stage carries no 'You are here' flag "
                        f"({row['flag']!r})")
    if row["ariaCurrent"] != "step":
        problems.append(f"{where}: the current stage's link reads aria-current="
                        f"{row['ariaCurrent']!r}, not 'step'")
    raised = computed_shadow(spa.load_tokens()["shadow"]["md"])
    if row["shadow"] != raised:
        problems.append(f"{where}: the current stage is not raised: box-shadow "
                        f"{row['shadow']!r}, the md token is {raised!r}")
    return problems


def _state_row_problems(name: str, probe: dict[str, Any]) -> list[str]:
    """One row of TC-UI-72's state table, against the world `name`."""
    problems: list[str] = []
    rows = probe["rows"]
    if name == "not_started":
        wrong = [row["index"] for row in rows if _state_of(row) != "not_started"]
        if wrong:
            problems.append(f"not started: stages {wrong} are not not_started in the empty world")
        if len(probe["edges"]) != len(EDGES):
            problems.append(f"not started: {len(probe['edges'])} edge(s) drawn, want "
                            f"{len(EDGES)}")
        solid = [edge["dash"] for edge in probe["edges"] if edge["dash"] == "none"]
        if solid:
            problems.append(f"not started: {len(solid)} edge(s) are solid although every stage "
                            f"is not started")
        for number, action in ((1, "Create the class"), (2, "Create the package")):
            if _row(probe, number)["actionText"] != action:
                problems.append(f"not started: stage {number} offers "
                                f"{_row(probe, number)['actionText']!r}, not its action "
                                f"{action!r}")
    elif name in ("done", "current"):
        done = [row for row in rows if _state_of(row) == "done"]
        if not done:
            problems.append(f"{name}: no Done stage in the world")
        teal = vc.colour_tokens()["secondary"]
        for row in done:
            if "circle-check" not in (row["glyph"] or ""):
                problems.append(f"{name}: Done stage {row['index']} shows {row['glyph']!r}, "
                                f"not the check glyph")
            if _rgb(row["border"]) != teal:
                problems.append(f"{name}: Done stage {row['index']}'s edge paints "
                                f"{row['border']!r}, not the token table's teal {teal}")
        problems += [f"{name}: {problem}" for problem in
                     [f"stage {number} is Done yet offers an action" for number in
                      done_with_action(rows)]]
        if name == "done":
            # VI-042's own stage: 4 (Approve the package) is Done here once published.
            stage_four = _row(probe, 4)
            if stage_four["badgeText"] != BADGE["done"]:
                problems.append(f"done: stage 4 reads {stage_four['badgeText']!r}, not Done in "
                                f"this world")
            elif "Review and approve" in (stage_four["text"] or ""):
                problems.append("done: Done stage 4 still offers 'Review and approve' (VI-042)")
    elif name == "queued":
        queued = [row for row in rows if _state_of(row) == "queued"]
        if len(queued) != 1 or queued[0]["index"] != 7:
            problems.append(f"queued: the queueing run derives {[r['index'] for r in queued]} "
                            f"queued stage(s), want stage 7 alone")
        for row in queued:
            if row["badgeText"] != BADGE["queued"]:
                problems.append(f"queued: stage {row['index']}'s badge reads "
                                f"{row['badgeText']!r}, not Queued")
            if "clock" not in (row["glyph"] or ""):
                problems.append(f"queued: stage {row['index']} shows {row['glyph']!r}, not the "
                                f"clock glyph")
            if "pause" in (row["glyph"] or ""):
                problems.append(f"queued: stage {row['index']} shows the pause glyph")
        if _row(probe, 6)["actionText"] != "Start the run":
            problems.append(f"queued: stage 6 offers {_row(probe, 6)['actionText']!r}, not "
                            f"'Start the run'")
    elif name == "blocked":
        blocked = [row for row in rows if _state_of(row) == "needs_attention"]
        if [row["index"] for row in blocked] != [6]:
            problems.append(f"blocked: the parked world derives needs-attention stage(s) "
                            f"{[r['index'] for r in blocked]}, want stage 6 alone")
        for row in blocked:
            if "triangle-alert" not in (row["glyph"] or ""):
                problems.append(f"blocked: stage {row['index']} shows {row['glyph']!r}, not the "
                                f"warning glyph")
            if not row["title"]:
                problems.append(f"blocked: stage {row['index']} carries no reason tooltip")
            elif row["title"] != row["detail"]:
                problems.append(f"blocked: stage {row['index']}'s tooltip reads "
                                f"{row['title']!r}, its reason {row['detail']!r}")
    elif name == "running":
        running = [row for row in rows if _state_of(row) == "in_progress"
                   and row["index"] == 7]
        if not running:
            problems.append("running: the running run derives no in-progress stage 7")
        for row in running:
            if row["glyphAnimation"] in (None, "none") or row["glyphDuration"] in (None, "0s"):
                problems.append(f"running: stage 7's ring is still (animation "
                                f"{row['glyphAnimation']!r} / {row['glyphDuration']!r}) with "
                                f"motion allowed")
    return problems


def test_tc_ui_72_the_flow_graph_structure_placement_and_state_table(worlds, variants):
    """`TC-UI-72` — the graph's structure, its Prepare lanes and stage-5 column, the
    six-row state table, and its turn below 1024 px and single list below 640 px."""
    problems: list[str] = []

    with spa.spa_page(worlds["run_finished"]["origin"], viewport=GRAPH_DESKTOP) as (page, log):
        probe = _open(page, worlds["run_finished"]["origin"])
        problems += _structure_problems(probe, "run finished @1280")
        problems += _placement_problems(probe, "run finished @1280")
        problems += _edge_problems(probe, "run finished @1280")
        problems += [f"run finished @1280: {problem}"
                     for problem in _current_problems(probe, "run finished")]
        problems += [f"run finished @1280: {problem}"
                     for problem in _state_row_problems("done", probe)]
        links = page.locator(".flow-graph").get_by_role("link", name=_FOCUSABLE_STAGE_LINKS)
        if links.count() != 9:
            problems.append(f"run finished @1280: the graph exposes {links.count()} stage "
                            f"link(s) to assistive technology, want 9")
        problems += [f"run finished @1280: uncaught page error {error!r}"
                     for error in log.page_errors]

    states = (("empty", "not_started"), ("run_finished", "current"),
              ("run_finished", "done"), ("queued", "queued"), ("blocked", "blocked"))
    for state, row_name in states:
        served = worlds[state] if state in worlds else variants[state]
        with spa.spa_page(served["origin"], viewport=GRAPH_DESKTOP) as (page, log):
            probe = _open(page, served["origin"])
            where = f"{state} -> {row_name}"
            problems += [f"{where}: {problem}"
                         for problem in _state_row_problems(row_name, probe)]
            problems += [f"{where}: {problem}" for problem in _current_problems(probe, where)]
            problems += [f"{where}: uncaught page error {error!r}" for error in log.page_errors]

    # Running: an animated ring with motion allowed, and still under reduced motion.
    with spa.spa_page(variants["running"]["origin"], viewport=GRAPH_DESKTOP) as (page, _):
        probe = _open(page, variants["running"]["origin"], motion="no-preference")
        problems += [f"running: {problem}" for problem in _state_row_problems("running", probe)]
        problems += [f"running: {problem}" for problem in _current_problems(probe, "running")]
        page.emulate_media(reduced_motion="reduce")
        probe = page.evaluate(_HOME_PROBE)
        animated = [row for row in probe["rows"]
                    if row["glyphAnimation"] not in (None, "none")]
        if animated:
            problems.append(f"reduced motion: stages "
                            f"{[row['index'] for row in animated]} still animate "
                            f"({animated[0]['glyphAnimation']!r})")

    # At 1023 px the graph turns top to bottom: stage 5 sits below stage 4.
    with spa.spa_page(worlds["run_finished"]["origin"], viewport=NARROW) as (page, _):
        probe = _open(page, worlds["run_finished"]["origin"])
        four, five = _row(probe, 4), _row(probe, 5)
        if not five["y"] > four["y"]:
            problems.append(f"1023px: stage 5 (y {five['y']:.0f}) is not below stage 4 "
                            f"(y {four['y']:.0f})")
        problems += [f"1023px: {problem}" for problem in _structure_problems(probe, "1023px")]

    # At 639 px it is a single vertical list, its edges hidden.
    with spa.spa_page(worlds["run_finished"]["origin"], viewport=PHONE_EDGE) as (page, _):
        probe = _open(page, worlds["run_finished"]["origin"])
        if probe["listDisplay"] != "flex" or probe["listDirection"] != "column":
            problems.append(f"639px: the stage list is {probe['listDisplay']}/"
                            f"{probe['listDirection']}, not a single flex column")
        ys = [row["y"] for row in probe["rows"]]
        if any(lower <= upper for upper, lower in zip(ys, ys[1:])):
            problems.append(f"639px: the stages are not one vertical list (y {ys})")
        if probe["svgDisplay"] != "none":
            problems.append(f"639px: the edges are still drawn ({probe['svgDisplay']})")
        problems += [f"639px: {problem}" for problem in _structure_problems(probe, "639px")]
    _fail(problems)


def test_tc_ui_72_a_done_node_carries_the_token_tables_teal_check(worlds):
    """`TC-UI-72`, the state table's Done row: a Done stage's check paints the token table's
    teal (§2.3's colour oracle: computed RGB against the token values; the plan's "teal" is
    the `secondary` token, `#0f766e`, the mockup's checked-circle colour)."""
    teal = vc.colour_tokens()["secondary"]
    problems: list[str] = []
    seen = 0
    for state in ("published", "run_finished"):
        served = worlds[state]
        with spa.spa_page(served["origin"], viewport=GRAPH_DESKTOP) as (page, _):
            probe = _open(page, served["origin"])
            for row in probe["rows"]:
                if row["badgeText"] != BADGE["done"]:
                    continue
                seen += 1
                if row["glyphColor"] is None or _rgb(row["glyphColor"]) != teal \
                        or row["glyphStroke"] is None or _rgb(row["glyphStroke"]) != teal:
                    problems.append(f"{state}: Done stage {row['index']}'s check paints "
                                    f"{row['glyphColor']!r} with stroke "
                                    f"{row['glyphStroke']!r}, not the token table's teal "
                                    f"rgb{teal} (`secondary`)")
    assert seen, "no Done stage was rendered: the colour check proves nothing"
    _fail(problems)


# --- TC-REG-33 — VI-042: a Done stage offers no action -------------------------------------------
def test_tc_reg_33_a_done_stage_offers_no_action(worlds, variants):
    """`TC-REG-33` — VI-042: no `span.stage-action` text sits on a stage whose badge reads
    Done, in any of the seven served derivations; and the audit's own stage — 4, Approve the
    package, Done once published — offers no "Review and approve"."""
    problems: list[str] = []
    done_seen = 0
    stage_four_checked = 0
    served_worlds = [(name, worlds[name]) for name in
                     ("empty", "class_only", "published", "run_finished")]
    served_worlds += [(name, variants[name]) for name in ("queued", "blocked", "running")]
    for name, served in served_worlds:
        with spa.spa_page(served["origin"], viewport=GRAPH_DESKTOP) as (page, log):
            probe = _open(page, served["origin"])
            done = [row for row in probe["rows"] if row["badgeText"] == BADGE["done"]]
            done_seen += len(done)
            for number in done_with_action(probe["rows"]):
                row = _row(probe, number)
                problems.append(f"{name}: Done stage {number} carries the action "
                                f"{row['actionText']!r} (VI-042)")
            for row in probe["rows"]:
                if row["badgeText"] == BADGE["done"] \
                        and "Review and approve" in (row["text"] or ""):
                    problems.append(f"{name}: Done stage {row['index']} still offers "
                                    f"'Review and approve' (VI-042)")
            stage_four = _row(probe, 4)
            if name in ("published", "run_finished"):
                stage_four_checked += 1
                if stage_four["badgeText"] != BADGE["done"]:
                    problems.append(f"{name}: stage 4 reads {stage_four['badgeText']!r}, not the "
                                    f"Done the world gives it")
                elif (stage_four["actionText"] or "").strip():
                    problems.append(f"{name}: Done stage 4 carries "
                                    f"{stage_four['actionText']!r}, not no action")
            problems += [f"{name}: uncaught page error {error!r}" for error in log.page_errors]
            problems += [f"{name}: unhandled rejection {rejection!r}"
                         for rejection in spa.rejections(page)]
    if done_seen == 0:
        problems.append("no Done stage was rendered in any world: the check proves nothing")
    if stage_four_checked != 2:
        problems.append(f"stage 4 was checked as Done in {stage_four_checked} world(s), want "
                        f"the published and the run-finished world")
    _fail(problems)


# --- the negative fixture: every check above can fail ---------------------------------------------

def test_t10_negative_each_home_and_graph_check_can_fail():
    """The pure decisions the four cases rest on, each shown to reject its own defect."""
    good = ["header.page-header", "div.home-hero", "p.wizard-line wizard-impact home-impact",
            "div.flow-graph", "div.home-tiles", "section.home-activity"]
    assert not order_problems(section_kinds(good))
    assert not order_problems(section_kinds([kind for kind in good if "impact" not in kind]))
    assert order_problems(section_kinds(["div.home-hero", *good[1:]]))
    assert order_problems(section_kinds(["header.page-header", "div.home-hero",
                                         "div.flow-graph", "p.wizard-impact", "div.home-tiles",
                                         "section.home-activity"]))

    records = [{"at": "2026-12-08T18:00:00+00:00", "text": "older"},
               {"at": "2026-12-09T19:00:00+00:00", "text": "newer"},
               {"at": None, "text": "untimed"}]
    assert newest_events(records) == ["newer", "older", "untimed"]
    assert newest_events(list(reversed(records))) == ["newer", "older", "untimed"]
    assert newest_events([{"at": None, "text": f"e{i}"} for i in range(7)]) == [f"e{i}" for i in
                                                                              range(7)][:5]

    assert graded_text([{"total": 8, "state": "final"}]) == "1"
    assert graded_text([{"total": 8, "state": "final"}, {"total": 3, "state": "provisional"},
                        {"total": None, "state": "incomplete"}]) == "2 (1 provisional)"

    done = {"index": 4, "badgeText": "Done", "hasAction": True, "actionText": "Review and approve"}
    assert done_with_action([done]) == [4]
    assert done_with_action([{**done, "hasAction": False, "actionText": None,
                              "badgeText": "Not started"}]) == []
    # An empty span offers no action, and a Done row with none is what the fix must show.
    assert done_with_action([{**done, "actionText": "  "}]) == []
    assert done_with_action([{**done, "actionText": None}]) == []

    assert computed_shadow("0 4px 12px rgba(28, 25, 23, 0.12)") == \
        "rgba(28, 25, 23, 0.12) 0px 4px 12px 0px"
    assert _rgb("rgb(15, 118, 110)") == vc.colour_tokens()["secondary"]

    # The edge census: a hand-built graph whose paths match the nodes and tones passes, and
    # two defects — a solid pending edge and a missing edge — are each reported.
    colours = vc.colour_tokens()

    def rgb(token: str) -> str:
        red, green, blue = colours[token]
        return f"rgb({red}, {green}, {blue})"

    def fake(*, solid: tuple[int, int] | None = None,
             drop: int | None = None) -> dict[str, Any]:
        states = {number: "done" for number in range(1, 10)}
        states[5], states[9] = "in_progress", "not_started"
        rows = [{"index": number, "classes": ["stage", f"stage-{states[number]}"]
                 + (["is-current"] if number == 5 else []), "x": 100.0 * (number - 1),
                 "y": 0.0, "width": 80.0, "height": 40.0} for number in range(1, 10)]
        edges = []
        for position, (source, target) in enumerate(EDGES):
            if position == drop:
                continue
            a, b = rows[source - 1], rows[target - 1]
            if target == 5:
                dash, stroke = "none", rgb("highlight")
            elif source == 5 and (source, target) != solid:
                dash, stroke = "4px, 4px", rgb("lineStrong")
            else:
                dash, stroke = "none", rgb("secondary")
            edges.append({"start": [a["x"] + a["width"], a["y"] + a["height"] / 2],
                          "end": [b["x"], b["y"] + b["height"] / 2], "dash": dash,
                          "stroke": stroke})
        return {"rows": rows, "edges": edges, "graphBox": {"left": 0.0, "top": 0.0}}

    assert _edge_problems(fake(), "fake") == []
    assert any("not drawn" in problem for problem in _edge_problems(fake(drop=0), "fake"))
    assert any("is solid although" in problem
               for problem in _edge_problems(fake(solid=(5, 6)), "fake"))
