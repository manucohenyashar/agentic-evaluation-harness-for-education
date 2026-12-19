"""The Daymark censuses' shared data and checks (`console_visual_test_plan.md` §2.7, story T1 /
#1080): the route × width loop, the token table, the field inventory (design delta §4) with the
`data-field` hook each row renders into (FR-UI-101), the action inventory (delta §5.1, §5.3)
the action census holds the live DOM to (FR-UI-98), and the blind sample's absence census
(TC-UI-85, FR-UI-89, ADR-74).

Everything here is **data plus pure functions**. The browser cases collect what the page shows
(`COLLECT_CONTROLS_JS`, `COLLECT_HOOKS_JS`) and hand it to `action_census` / `hook_census`,
which decide; the artifact tier feeds the same functions hand-made inputs to prove each census
can fail (`tests/artifact/ui/test_tc_ui_98_113_114_vis_inventories.py`).

The inventories are **transcriptions** of the delta, and the artifact tier parses the delta to
hold them to it: a §4 row or a §5.1 kept name with no entry here fails there, so the census can
never silently cover less than the design names.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
DELTA = REPO_ROOT / "docs" / "design" / "console_visual_design_delta.md"
TOKENS_FILE = REPO_ROOT / "ui" / "src" / "design" / "tokens.json"

# --- routes × widths ---------------------------------------------------------------------------

#: The 24 SPA routes after ADR-68 (CT-UI-16): today's 22-route walk plus the two new views.
ROUTES: tuple[str, ...] = (
    "/", "/class", "/package", "/package/view", "/package/author", "/package/review",
    "/package/edit", "/papers", "/run", "/monitor", "/review", "/results",
    "/results/students/{submission_id}", "/issues", "/logs", "/parked", "/jobs", "/settings",
    "/help", "/status", "/review/blind", "/package/examples",
    # ADR-68: grades by question and past tests become routes of their own.
    "/results/questions", "/past",
)
#: The widths every responsive census walks (FR-UI-100's own list: 320, 390, 768, 1024,
#: 1280 and 1440; NFR-UI-09's header budget is measured at 1280).
WIDTHS: tuple[int, ...] = (320, 390, 768, 1024, 1280, 1440)
VIEWPORT_HEIGHT = 900

#: NFR-UI-09, the measurable budgets (WP-22's census). Header at 1280 px, the page heights at
#: 1440×900. The state each named row needs is noted: Home, Results Overview and the two draft
#: screens read the VIS world; Class needs its second class; Author its three files.
HEADER_MAX_PX = 64
PAGE_HEIGHT_BUDGETS: dict[str, float] = {
    "/": 1.3,                 # Home
    "/results": 1.2,          # Results · Overview
    "/package/edit": 1.5,     # Editor (a draft)
    "/package/review": 2.0,   # Review draft (a draft)
    "/class": 1.2,            # Class (two classes)
    "/package/author": 1.5,   # Author (three files)
}


def route_widths() -> list[tuple[str, int]]:
    """Every (route, width) pair, routes outermost — the loop the censuses share."""
    return [(route, width) for route in ROUTES for width in WIDTHS]


def concrete(route: str, submission_id: str) -> str:
    """A walk route with its one parameter filled."""
    return route.format(submission_id=submission_id)


# --- the token table ---------------------------------------------------------------------------

def token_table(path: Path = TOKENS_FILE) -> dict[str, dict[str, str]]:
    """`tokens.json` as category -> name -> value (the colour oracle's reference)."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {category: {str(k): str(v) for k, v in values.items()}
            for category, values in raw.items() if isinstance(values, dict)}


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    """`#rrggbb` (or `#rgb`) as an RGB triple, the form `getComputedStyle` reports."""
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", text):
        raise ValueError(f"not a hex colour: {value!r}")
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def colour_tokens(table: dict[str, dict[str, str]] | None = None) -> dict[str, tuple[int, int, int]]:
    """Every hex colour token as RGB, keyed by its token name."""
    table = token_table() if table is None else table
    out: dict[str, tuple[int, int, int]] = {}
    for name, value in table.get("color", {}).items():
        try:
            out[name] = hex_to_rgb(value)
        except ValueError:
            continue  # an rgba() scrim or similar: not a solid colour
    return out


# --- NFR-UI-09 / FR-UI-67: the measurable budgets ----------------------------------------------

#: NFR-UI-02's probe (TC-UI-04), shared so WP-22's census and the hub suite cannot drift into
#: two definitions of "on-token". Every visible element's colour, background, border colour,
#: padding, gap, font size, radius and shadow must equal a token value. Values are normalised by
#: the browser, so `#1a1a1a` and `rgb(26, 26, 26)` compare equal; `0px`/`none`/transparent are
#: allowed where a property is legitimately absent.
STYLE_PROBE_JS = """(tokens) => {
  const probe = document.createElement('div');
  document.body.appendChild(probe);
  const norm = (prop, value) => { probe.style.cssText = ''; probe.style[prop] = value;
                                   return getComputedStyle(probe)[prop]; };
  const allowed = {
    color: new Set(Object.values(tokens.color).map(v => norm('color', v))),
    fontSize: new Set(Object.values(tokens.fontSize).map(v => norm('fontSize', v))),
    space: new Set(Object.values(tokens.space).map(v => norm('paddingTop', v))),
    radius: new Set(Object.values(tokens.radius).map(v => norm('borderTopLeftRadius', v))),
    shadow: new Set(Object.values(tokens.shadow).map(v => norm('boxShadow', v))),
  };
  probe.remove();
  const clear = new Set(['rgba(0, 0, 0, 0)', 'transparent']);
  const out = [];
  const visible = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
                            return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden'; };
  for (const el of document.body.querySelectorAll('*')) {
    if (!visible(el) || ['SCRIPT', 'STYLE', 'svg', 'path'].includes(el.tagName)) continue;
    const cs = getComputedStyle(el);
    const where = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
                  (el.className && el.className.baseVal === undefined ? '.' + String(el.className).split(' ').join('.') : '');
    const check = (cat, prop, value, extra) => {
      if (!allowed[cat].has(value) && !(extra || []).includes(value) && !clear.has(value))
        out.push(`${where} ${prop}: ${value} is not a ${cat} token`);
    };
    check('color', 'color', cs.color);
    check('color', 'background-color', cs.backgroundColor);
    for (const side of ['Top', 'Right', 'Bottom', 'Left']) {
      if (parseFloat(cs['border' + side + 'Width']) > 0)
        check('color', 'border-' + side.toLowerCase() + '-color', cs['border' + side + 'Color']);
      check('space', 'padding-' + side.toLowerCase(), cs['padding' + side], ['0px']);
    }
    for (const gap of ['rowGap', 'columnGap']) check('space', gap, cs[gap], ['0px', 'normal']);
    check('fontSize', 'font-size', cs.fontSize);
    for (const corner of ['TopLeft', 'TopRight', 'BottomLeft', 'BottomRight'])
      check('radius', 'border-radius', cs['border' + corner + 'Radius'], ['0px']);
    check('shadow', 'box-shadow', cs.boxShadow, ['none']);
  }
  return out;
}"""

#: FR-UI-67's region boundaries. The nearest enclosing one is a control's region, so a table
#: row or a card is its own region rather than sharing `main` with every other row: the review
#: queue renders one primary per `<article>`, the questions table one per `<li>`.
PRIMARY_REGION_SELECTOR = "main, section, article, aside, dialog, form, li, tr"

#: Returns `{regions: [{tag, label, count, texts}], controls: n, main_buttons: n}` for the
#: visible primaries, grouped by their nearest region, plus the screen's own visible controls.
#: Attribute the control to the region, never to every ancestor. The control count is scoped to
#: `main` (the screen), not the document: the shell's sidebar links are always there, so a
#: document-wide count cannot notice a screen that rendered blank.
COLLECT_PRIMARIES_JS = """(regionSelector) => {
  const visible = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const main = document.querySelector('main') || document.body;
  let controls = 0;
  for (const el of main.querySelectorAll('button, a[href], input, select, textarea')) {
    if (visible(el)) controls += 1;
  }
  let mainButtons = 0;
  for (const el of main.querySelectorAll('button')) if (visible(el)) mainButtons += 1;
  const byRegion = new Map();
  for (const el of document.querySelectorAll('.button-primary')) {
    if (!visible(el)) continue;
    const region = el.closest(regionSelector);
    if (!byRegion.has(region)) byRegion.set(region, []);
    byRegion.get(region).push((el.innerText || el.getAttribute('aria-label') || '').trim());
  }
  const regions = [];
  for (const [el, texts] of byRegion) {
    regions.push({
      tag: el ? el.tagName.toLowerCase() : null,
      label: el ? (el.getAttribute('aria-label') || '') : '',
      count: texts.length,
      texts,
    });
  }
  return {regions, controls, main_buttons: mainButtons};
}"""


def primary_problems(facts: dict[str, Any], where: str) -> list[str]:
    """FR-UI-67: at most one visible `.button-primary` in each region (empty list = clean)."""
    return [
        f"{where}: {region['tag'] or 'the document'}"
        f"{'[' + region['label'] + ']' if region['label'] else ''} holds "
        f"{region['count']} visible primaries: {region['texts']!r}"
        for region in facts["regions"] if region["count"] > 1
    ]


# --- the confidence colour rule (B.7b, TC-UI-94) ------------------------------------------------


def distinct_conf_values(table: dict[str, dict[str, str]] | None = None) -> list[str]:
    """The `conf*` token values no other token shares.

    The token table aliases several names (`confHigh` = `secondary`, `confLowInk` = `danger`,
    `confMed` = `chart3`), so a probe over *every* `conf*` value would report neutral and level
    elements painted with the shared value. Comparing only the distinctive values is the
    unambiguous oracle: a `conf` colour on one of these outside a component is drift."""
    table = token_table() if table is None else table
    colours = table["color"]
    shared = {value for name, value in colours.items() if not name.startswith("conf")}
    return [value for name, value in colours.items()
            if name.startswith("conf") and value not in shared]


def neutral_colour_values(table: dict[str, dict[str, str]] | None = None) -> list[str]:
    """The neutral token values a level encoding may use besides its own `lv*` value."""
    table = token_table() if table is None else table
    neutral = ("bg", "surface", "surfaceRaised", "surfaceSunken", "ink", "inkSoft", "muted",
               "line", "lineStrong", "brandInk")
    return [table["color"][name] for name in neutral]


#: Elements whose computed colour/background/border equals a distinctive `conf` value and which
#: sit outside the four components. Border colours are read only for sides with a real width.
CONF_PROBE_JS = """
(confValues) => {
  const norm = (value) => { const probe = document.createElement('div');
    document.body.appendChild(probe); probe.style.color = value;
    const computed = getComputedStyle(probe).color; probe.remove(); return computed; };
  const conf = new Set(confValues.map(norm));
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    const props = ['color', 'backgroundColor'];
    for (const side of ['Top', 'Right', 'Bottom', 'Left'])
      if (parseFloat(cs['border' + side + 'Width']) > 0) props.push('border' + side + 'Color');
    const hits = props.filter((prop) => conf.has(cs[prop]));
    if (!hits.length) continue;
    if (!el.closest('.conf, .conf-t, .conf-sw, .conf-dist'))
      out.push({tag: el.tagName.toLowerCase(), cls: String(el.className),
                props: hits, text: (el.innerText || '').trim().slice(0, 40)});
  }
  return out;
}
"""

#: Elements inside a level chip, vote dot, score bar or Q cell whose computed colours are neither
#: an `lv*` value nor a neutral token's value.
LV_PROBE_JS = """
(allowedValues) => {
  const norm = (value) => { const probe = document.createElement('div');
    document.body.appendChild(probe); probe.style.color = value;
    const computed = getComputedStyle(probe).color; probe.remove(); return computed; };
  const allowed = new Set(allowedValues.map(norm));
  allowed.add('rgba(0, 0, 0, 0)');
  const out = [];
  for (const cell of document.querySelectorAll('.lv-chip, .lv-cell, .vote-dots, .score-bar')) {
    for (const el of [cell, ...cell.querySelectorAll('*')]) {
      const cs = getComputedStyle(el);
      const props = ['color', 'backgroundColor'];
      for (const side of ['Top', 'Right', 'Bottom', 'Left'])
        if (parseFloat(cs['border' + side + 'Width']) > 0) props.push('border' + side + 'Color');
      for (const prop of props) if (!allowed.has(cs[prop]))
        out.push({cls: String(el.className), prop, value: cs[prop],
                  text: (el.innerText || '').trim().slice(0, 40)});
    }
  }
  return out;
}
"""


# --- the field inventory (delta §4) ------------------------------------------------------------

@dataclass(frozen=True)
class FieldRow:
    """One row of delta §4: the view and value it names, the read it comes from, the hook
    (`data-field`) its element carries, and the route the hook is found on."""

    view: str
    value: str
    source: str
    hook: str
    route: str


#: Delta §4, transcribed in table order. `view` and `value` are the delta's own cells verbatim
#: (the artifact tier compares them with the parsed table); `hook` is `<view>.<field>`.
FIELDS: tuple[FieldRow, ...] = (
    FieldRow("Top bar", 'Class, test (+ Draft), run label "9 Dec · ENG7-READ-01", status pills',
             "/api/v1/context", "topbar.context", "/"),
    FieldRow("Top bar", "Running jobs count", "/api/v1/jobs (state running)",
             "topbar.running_jobs", "/"),
    FieldRow("Sidebar", "Stage states; Parked, Issues and Review counts",
             "/api/v1/hub, /api/v1/parked, /api/v1/issues, /api/v1/review-queue",
             "sidebar.counts", "/"),
    FieldRow("Home", "Next step and action; impact text", "/api/v1/hub, /api/v1/impact",
             "home.next_step", "/"),
    FieldRow("Home", "Students, papers read, graded (provisional), needs you",
             "/api/v1/hub, /api/v1/review-queue, /api/v1/parked", "home.tiles", "/"),
    FieldRow("Home", "Recent activity (5)", "/api/v1/logs", "home.activity", "/"),
    FieldRow("Class", "Students (full names), paper status, lowest confidence",
             "class read; results read", "class.students", "/class"),
    FieldRow("Package hub",
             "Per test: name, version, questions, points, published date, quality",
             "/api/v1/packages/record", "package.tests", "/package"),
    FieldRow("Test & rubrics",
             "Questions, criteria names, levels, descriptors, points, grade policy with "
             "package grade names", "/api/v1/packages/test", "rubrics.questions",
             "/package/view"),
    FieldRow("Author",
             "Per file: pages, words, questions found, warnings; drafting step + elapsed",
             "/api/v1/authoring/preview", "author.files", "/package/author"),
    FieldRow("Review draft",
             "Open questions, answer kind/range, approver, passing score, questions + levels",
             "/api/v1/authoring/draft", "draft.checklist", "/package/review"),
    FieldRow("Papers", 'Test paper state, sheets, per-student status, reading progress "N of M"',
             "papers read", "papers.students", "/papers"),
    FieldRow("Parked", "Reason, student, scanned pages, note history", "/api/v1/parked",
             "parked.items", "/parked"),
    FieldRow("Start a run",
             "Papers, questions, graders, estimated cost, settings in words",
             "/api/v1/papers/estimate, /api/v1/config", "run.summary", "/run"),
    FieldRow("Monitor",
             "State, elapsed, cost so far, per-stage counts, per-criterion judges done/total",
             "run read, /api/v1/jobs", "monitor.pipeline", "/monitor"),
    FieldRow("Jobs", "Kind, state, progress, duration, cost", "/api/v1/jobs", "jobs.rows",
             "/jobs"),
    FieldRow("Logs · AI decisions",
             "Rows, chips, lens counts, map, total, decision timeline",
             "/api/v1/ai-decisions", "logs.ai_decisions", "/logs"),
    FieldRow("Logs · Run log / AI calls", "Events; per-call request/response",
             "/api/v1/logs, /api/v1/ai-calls", "logs.events", "/logs"),
    FieldRow("Blind", '"k of N", answer text, page, rubric levels — **no AI fields**',
             "/api/v1/blind-seats", "blind.seat", "/review/blind"),
    FieldRow("Review queue",
             "Student, question, rubric levels v, votes, per-grader level + confidence, final "
             "confidence + basis, evidence", "/api/v1/review-queue", "review.item", "/review"),
    FieldRow("Results · Overview",
             "Average, pass rate, flagged, time, confidence median + distribution, success "
             "metrics (per-rubric level counts and percentages), grade counts, agreement",
             "results read, /api/v1/results/validity",
             "results.overview", "/results"),
    FieldRow("Results · Students", "Total, grade, lowest confidence, Q cells, flags",
             "results read", "results.students", "/results"),
    FieldRow("Results · Questions", "Distribution, filter counts, rows",
             "/api/v1/results/questions", "questions.rows", "/results/questions"),
    FieldRow("Results · Downloads", "Files, marks versions", "export reads",
             "results.downloads", "/results"),
    FieldRow("Student",
             "Total, grade, final/provisional, lowest confidence; per criterion: level, "
             "descriptor, quote, graders' levels + confidence, final confidence + basis, "
             "confirmed by you", "/api/v1/results/student-detail", "student.criteria",
             "/results/students/{submission_id}"),
    FieldRow("Footer (grade views)",
             '"Graded on your rubric: <test> v<n>, approved by <name> on <date> · every grade '
             'quotes the paper · <graders in words>"', "package record + config",
             "footer.provenance", "/results"),
    FieldRow("Settings", 'Each setting, its source ("from the config file") and format',
             "/api/v1/config", "settings.fields", "/settings"),
    FieldRow("Status", "Health checks, subtitle from context", "status read, /api/v1/context",
             "status.checks", "/status"),
    FieldRow("Past tests", "Runs per class/test: dates, state, students", "past read",
             "past.runs", "/past"),
)


def _table_rows(section: str) -> list[list[str]]:
    rows = []
    for line in section.splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*-", line):
            continue
        cells = [c.strip().replace("\\|", "|")
                 for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        rows.append(cells)
    return rows[1:]  # drop the header row


def _section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    return text[begin:text.index(end, begin + len(start))]


def delta_field_rows(path: Path = DELTA) -> list[tuple[str, str]]:
    """Delta §4's (view, visible value) pairs, in table order."""
    section = _section(path.read_text(encoding="utf-8"), "## 4. Field inventory", "## 5.")
    return [(cells[0], cells[1]) for cells in _table_rows(section)]


# --- the action inventory (delta §5.1 / §5.3) --------------------------------------------------

#: Roles a control may be collected under, by effect type: navigation is a link; dialogs and
#: API actions are buttons (a menu item counts too); view state may be any of the toggles.
LINK = frozenset({"link"})
BUTTON = frozenset({"button", "menuitem"})
VIEW = frozenset({"button", "tab", "option", "menuitem", "link", "checkbox", "radio",
                  "combobox"})
INPUT = frozenset({"textbox", "combobox", "searchbox", "spinbutton", "checkbox", "radio"})
FILE = frozenset({"link", "button", "menuitem"})
#: A level choice (RubricMatrix's selectable cells, FR-UI-89/90) and a listbox entry.
LEVEL = frozenset({"radio"})
OPTION = frozenset({"option"})
#: A row or map square names its answer: "<student full name> · Q<n> …".
ANSWER_NAME = r"[A-Z][a-z]+ [A-Z][a-z]+ · Q\d+.*"
#: The home hero's primary names the next stage's action (a verb phrase).
HERO_ACTION = (r"(Set up|Make|Load|Read|Start|Mark|Review|Export|See|Open|Approve|"
               r"Check|Upload|Go to) .+")


@dataclass(frozen=True)
class Action:
    """One inventory entry. `route` is a walk route or `*` (the shell, on every route);
    `name` is a case-insensitive full-match pattern over the accessible name; `when` names the
    world state that shows it (`None`: always shown on its route)."""

    route: str
    name: str
    roles: frozenset[str]
    effect: str
    kept: bool = False
    when: str | None = None

    def matches(self, route: str, role: str, name: str) -> bool:
        return (self.route in (route, "*") and role in self.roles
                and re.fullmatch(self.name, name.strip(), re.IGNORECASE) is not None)


def _a(route: str, name: str, roles: frozenset[str], effect: str, *, kept: bool = False,
       when: str | None = None) -> Action:
    return Action(route, name, roles, effect, kept, when)


#: The world states an entry's `when` may name: the plain VIS world, a stopped / paused /
#: running run, the PS9 parking world, an open draft, an authoring session with files chosen
#: or drafting, an open dialog, a toast on screen, a running job, unsaved settings.
STATES = frozenset({"vis", "stopped_run", "paused_run", "running_run", "ps9", "draft",
                    "authoring_files", "drafting", "dialog", "toast", "running_job", "dirty",
                    # States this VIS world does not drive; their screen stories own them.
                    "package_view_tabs", "author_route_choice", "papers_ready",
                    "blind_open", "blind_available", "review_open", "change_grade",
                    "support_open", "ai_calls_tab", "search_chip", "issues_present",
                    "examples_files",
                    "students_tab", "downloads_tab", "answer_keys", "paper_available",
                    "question_selected", "not_final", "finished_run", "nothing_parked"})

#: Delta §5.1, transcribed route by route (data-dependent names as patterns).
ACTIONS: tuple[Action, ...] = (
    # Shell
    _a("*", r"Daymark( home)?|Home", LINK, "N"),
    _a("*", r"Class.*", VIEW | BUTTON, "D"),
    _a("*", r"Test.*", VIEW | BUTTON, "D"),
    _a("*", r"(Grading )?run.*", VIEW | BUTTON, "D"),
    _a("*", r"\d+ jobs? running|Jobs running", LINK, "N", when="running_job"),
    _a("*", r"Help", BUTTON, "D"),
    _a("*", r"Close", BUTTON, "D", when="dialog"),  # shown only while a panel is open
    _a("*", r"More( options)?|⋯", BUTTON, "D"),
    _a("*", r"Settings|System status|Logs|About", LINK | BUTTON, "N"),
    _a("*", r"Home|Set up a class|Set up a test package|Test & rubrics|Load (the )?papers|"
            r"Start a run|Monitor|Review|Results|Past tests|Parked|Issues|Jobs|Logs|"
            r"Manuals & help|Help|Settings|System status|Mark examples|Blind sample"
            r"( \d+)?", LINK, "N"),
    _a("*", r"Operations", VIEW | BUTTON, "V"),
    _a("*", r"Dismiss notification", BUTTON, "V", kept=True, when="toast"),
    _a("*", r"Clear notifications", BUTTON, "V", kept=True, when="toast"),
    # /
    _a("/", HERO_ACTION, LINK | BUTTON, "N"),  # the hero's primary: the next stage's action
    _a("*", r"Stage \d: .+", LINK, "N"),
    _a("/", r"Open (the )?parked( page)?", LINK, "N", when="ps9"),
    _a("/", r"See all", LINK, "N"),
    _a("/", r"\d+ (to review|parked)", LINK, "N"),
    # /class
    _a("/class", r"New class", BUTTON, "D"),
    _a("/class", r"Make the class", BUTTON, "A", kept=True, when="dialog"),
    _a("/class", r"Cancel", BUTTON, "D", when="dialog"),
    _a("/class", r"Import a class list", BUTTON, "D", when="dialog"),
    # "Add students" opens its form; **Add them** posts `add students` (delta §5.1 writes the
    # pair as one A control; the T18 walk found the confirm as the control that acts).
    _a("/class", r"Add students", BUTTON, "D"),
    _a("/class", r"Add them", BUTTON, "A", when="dialog"),
    _a("/class", r"Students to add, one per line", INPUT, "input", when="dialog"),
    _a("/class", r"Correct name|Take off list|Delete class", BUTTON, "D"),
    _a("/class", r"More actions for .+", BUTTON, "D"),
    _a("/class", r"Work with class .+", BUTTON, "N"),
    _a("/class", r"Student|Paper|Lowest confidence", BUTTON, "V"),
    _a("/class", r"Class name", INPUT, "input", kept=True, when="dialog"),
    _a("/class", r"One student per line", INPUT, "input", kept=True, when="dialog"),
    # The three consent ChoiceCards (the plans' "made-up practice work" card is the locked one).
    _a("/class", r".*(made-up practice work|their guardians agreed|without that agreement).*",
       INPUT, "input", kept=True, when="dialog"),
    _a("/class", r"(All|With paper|No paper|Low confidence)( \d+)?", VIEW, "V"),
    # /package
    _a("/package", r"New test", BUTTON, "D"),
    _a("/package", r"From (your )?documents|Empty|Import (a )?file", BUTTON, "D"),
    _a("/package", r"More actions for .+", BUTTON, "D"),
    _a("/package", r"Import the test", BUTTON, "D", kept=True),
    _a("/package", r"Test file", INPUT | BUTTON, "input"),
    _a("/package", r"Import", BUTTON, "A", when="dialog"),
    _a("/package", r"See the questions and rubrics", LINK, "N", kept=True),
    _a("/package", r"Mark examples", LINK, "N", kept=True),
    _a("/package", r"Export backup", FILE, "F"),
    # /package/examples
    _a("/package/examples", r"Upload the examples", BUTTON, "A"),
    _a("/package/examples", r"Save my marks for this paper", BUTTON, "A",
       when="examples_files"),
    _a("/package/examples", r"Check my examples", BUTTON, "A", when="examples_files"),
    _a("/package/examples", r"Skip this step", BUTTON, "A", kept=True),
    _a("/package/examples", r"Answer sheets", INPUT | BUTTON, "A"),
    _a("/package/examples", r"Test paper", INPUT | BUTTON, "A"),
    _a("/package/examples", r"(Made-up practice papers|My students' real work.*)", INPUT,
       "input"),
    # /package/view
    _a("/package/view", r"Questions & rubrics|Grade policy|Marked examples|Versions", VIEW,
       "V", when="package_view_tabs"),
    _a("/package/view", r"Export backup", FILE, "F", when="package_view_tabs"),
    _a("/package/view", r"Print teacher guide", FILE, "F", when="package_view_tabs"),
    # /package/author
    _a("/package/author", r"From your documents.*|Start empty.*", VIEW, "V",
       when="author_route_choice"),
    _a("/package/author", r"The package's name", INPUT, "input"),
    _a("/package/author", r"Start the empty draft", BUTTON, "A"),
    _a("/package/author", r"Choose files to upload", INPUT | BUTTON, "A", kept=True),
    _a("/package/author", r"Browse files", BUTTON, "A"),
    _a("/package/author", r"Show what we understood", BUTTON, "A", kept=True,
       when="authoring_files"),
    _a("/package/author", r"Show all the text", VIEW, "V", when="authoring_files"),
    _a("/package/author", r"Make the draft", BUTTON, "A", kept=True, when="authoring_files"),
    _a("/package/author", r"Generate a rubric from the test paper and answer sheet", INPUT,
       "input"),
    _a("/package/author", r"Stop drafting", BUTTON, "D", when="drafting"),
    # /package/review
    _a("/package/review", r"Send the answer", BUTTON, "A", kept=True, when="draft"),
    _a("/package/review", r".+", OPTION, "V", when="draft"),  # answer chips fill the field
    _a("/package/review", r"Edit in detail", LINK, "N", when="draft"),
    _a("/package/review", r"Approve the package", BUTTON, "D", kept=True, when="draft"),
    _a("/package/review", r"Change the levels", LINK, "N", when="draft"),
    _a("/package/review", r"Why this rubric\?", BUTTON, "D", when="draft"),
    _a("/package/review", r"authoring screen", LINK, "N"),
    # /package/edit
    _a("/package/edit", r".+", OPTION, "V", when="draft"),  # the item list (a listbox)
    _a("/package/edit", r"Move (up|down)|↑|↓", BUTTON, "A", when="draft"),
    _a("/package/edit", r"Drag to reorder.*", BUTTON, "A", when="draft"),
    _a("/package/edit", r"Remove", BUTTON, "D", when="draft"),
    _a("/package/edit", r"Add question|Add grading point", BUTTON, "A", when="draft"),
    _a("/package/edit", r"Save change", BUTTON, "A", when="draft"),
    _a("/package/edit", r"Review changes", LINK, "N", when="draft"),
    _a("/package/edit", r"authoring screen", LINK, "N"),
    # /papers
    _a("/papers", r"Test version", INPUT, "V", kept=True),
    _a("/papers", r"Test paper|Replace|Wrong test paper\? Replace it", INPUT | BUTTON, "A",
       kept=True),
    _a("/papers", r"Answer sheets", INPUT | BUTTON, "A", kept=True),
    _a("/papers", r"Browse files", BUTTON, "A"),
    _a("/papers", r"Read the papers", BUTTON, "D", kept=True),
    _a("/papers", r"Read them", BUTTON, "A", kept=True, when="dialog"),
    _a("/papers", r"Give to another student|Remove paper", BUTTON, "D"),
    _a("/papers", r"More actions for .+", BUTTON, "D"),
    _a("/papers", r"Student", BUTTON, "V"),
    _a("/papers", r"Papers not filed under a student( \(\d+\))?", BUTTON | LINK, "D",
       when="ps9"),
    _a("/papers", r"open the parked papers", LINK, "N", when="ps9"),
    _a("/papers", r"Go to grading", LINK, "N", when="papers_ready"),
    # /parked
    _a("/parked", r"(Open|Zoom|Close)( the)?( scanned)? page.*|Zoom (in|out)", BUTTON, "D",
       when="ps9"),
    _a("/parked", r"Open papers", BUTTON, "N", when="nothing_parked"),
    _a("/parked", r"Why a paper is parked|What to write in the note", BUTTON, "D",
       when="ps9"),
    _a("/parked", r"Upload (a )?(page|replacement)", BUTTON, "A", when="ps9"),
    _a("/parked", r"This paper belongs to", INPUT, "V", kept=True, when="ps9"),
    _a("/parked", r"Give it to this student", BUTTON, "A", kept=True, when="ps9"),
    _a("/parked", r"Your note \(optional\)", INPUT, "input", kept=True, when="ps9"),
    _a("/parked", r"Release to scoring", BUTTON, "A", kept=True, when="ps9"),
    _a("/parked", r"Close as unresolvable", BUTTON, "D", kept=True, when="ps9"),
    # /run
    _a("/run", r"Test version", INPUT, "V", kept=True),
    _a("/run", r"Change in Settings", LINK, "N"),
    _a("/run", r"Start a new grading run", BUTTON, "D", kept=True),
    _a("/run", r"Start", BUTTON, "A", kept=True, when="dialog"),
    _a("/run", r"Not now|Cancel", BUTTON, "D", when="dialog"),
    # /monitor
    _a("/monitor", r"Pause", BUTTON, "A", when="running_run"),
    _a("/monitor", r"Resume", BUTTON, "A", kept=True, when="paused_run"),
    _a("/monitor", r"Stop|Cancel", BUTTON, "D", when="running_run"),
    _a("/monitor", r"Delete", BUTTON, "D", when="stopped_run"),
    _a("/monitor", r"Mark the sample", LINK | BUTTON, "N", kept=True, when="blind_open"),
    _a("/monitor", r"Skip and see results", LINK | BUTTON, "N", kept=True,
       when="blind_open"),
    # The finished run's hand-over links (the stopped run shows its own controls instead).
    _a("/monitor", r"Check a few whole grades|See the results", LINK | BUTTON, "N",
       when="finished_run"),
    _a("/monitor", r"Home", LINK, "N"),
    # /jobs
    _a("/jobs", r"Details|Grade again", BUTTON | LINK, "D"),
    # /logs
    _a("/logs", r"AI decisions|Run log|AI calls", VIEW, "V"),
    _a("/logs", r"This run|This test|This term", VIEW, "V"),
    _a("/logs", r"Search.*|Filter the records", INPUT, "V"),
    _a("/logs", r"Which calls.*", VIEW | INPUT, "V", when="ai_calls_tab"),
    _a("/logs", r"Remove .+", BUTTON, "V", when="search_chip"),  # a search chip's ✕
    _a("/logs", r".+ \d+", VIEW, "V"),  # lenses carry their count
    _a("/logs", ANSWER_NAME, VIEW, "V"),  # map squares and rows name their answer
    _a("/logs", r"Open the paper", BUTTON, "D"),
    _a("/logs", r"Change the grade", BUTTON, "D"),
    _a("/logs", r"For support", BUTTON, "D"),
    # The Run log tab's own copy control is always on that tab (the AI decisions "For support"
    # disclosure carries the same name, so the entry is not state-gated).
    _a("/logs", r"Copy for support", BUTTON, "A"),
    _a("/logs", r"Copy the full record", BUTTON, "A", kept=True, when="ai_calls_tab"),
    _a("/logs", r"Load more", BUTTON, "V"),
    # /issues
    _a("/issues", r"(All|Critical|Warning|Information)( \d+)?", VIEW, "V",
       when="issues_present"),
    _a("/issues", r".+", LINK, "N"),
    # /review/blind
    _a("/review/blind", r"View the page", BUTTON, "D", when="blind_available"),
    _a("/review/blind", r".+", LEVEL, "V", when="blind_available"),  # the level cards
    _a("/review/blind", r"Next answer", BUTTON, "V", when="blind_available"),
    _a("/review/blind", r"Finish", BUTTON, "A", kept=True, when="blind_available"),
    _a("/review/blind", r"Skip and see results", BUTTON, "D", kept=True,
       when="blind_available"),
    _a("/review/blind", r"See the results", BUTTON | LINK, "N"),
    # /review
    _a("/review", r"15 min|30 min|60 min|Custom|\d+ minutes?", VIEW, "V"),
    _a("/review", r"Go", BUTTON, "V"),
    _a("/review", r"I have", INPUT, "input"),
    _a("/review", r"Apply to all \d+", BUTTON, "A"),
    _a("/review", r"Review one by one", BUTTON, "V"),
    _a("/review", r"Open the blind sample", LINK, "N"),
    _a("/review", r".+", LEVEL, "V"),  # level choice
    _a("/review", r"Accept", BUTTON, "A", kept=True),
    _a("/review", r"Change to .+|Change", BUTTON, "A"),
    _a("/review", r"Skip for now", BUTTON, "V"),
    _a("/review", r"Open (the )?paper", BUTTON, "D", when="paper_available"),
    # /results
    _a("/results", r"Overview|Students|Questions|Downloads", VIEW, "V"),
    _a("/results", r"Export the results", BUTTON, "V"),
    _a("/results", r"Review \d+ answers?", LINK, "N", when="review_open"),
    _a("/results", r"Show them", BUTTON, "V"),
    _a("/results", r"Whole-grade sample", BUTTON | LINK, "N"),
    # The filter controls the Students tab renders: the chips and the two scope selects, the
    # search box (its label wraps its format line), and the sortable column headers.
    _a("/results", r"(All|Pass|Fail|Flagged|Low confidence)( \d+)?|Sort.*|Find a student.*|"
                   r"Score level.*|Flag.*|Student|Total|Grade|Lowest confidence|Q\d+",
       VIEW | INPUT, "V", when="students_tab"),
    _a("/results", r"More actions for .+", BUTTON, "D", when="students_tab"),
    _a("/results", r"[A-Z][a-z]+ [A-Z][a-z]+", LINK, "N", when="students_tab"),  # a student's full name
    _a("/results", r"Change a final grade", BUTTON, "D", when="students_tab"),
    _a("/results", r"Download report", FILE, "F", when="students_tab"),
    _a("/results", r"Grading settings|Review window", BUTTON, "D"),
    _a("/results", r"Approve all grades", BUTTON, "D", when="not_final"),
    _a("/results", r"Correct an answer key", BUTTON, "D", when="answer_keys"),
    _a("/results", r"Marks file \(CSV\)", FILE, "F", kept=True),
    _a("/results", r"Marks spreadsheet \(Excel\)", FILE, "F", when="downloads_tab"),
    _a("/results", r"Grades with confidence \(CSV\)", FILE, "F", when="downloads_tab"),
    _a("/results", r"Student for the report.*", VIEW | INPUT, "V", when="downloads_tab"),
    _a("/results", r"Student report.*|The chosen student's report \(PDF\)", FILE, "F",
       when="downloads_tab"),
    _a("/results", r"The test and its rubrics", LINK, "N", when="downloads_tab"),
    _a("/results", r"The test and its grading guide \(PDF\)", FILE, "F", when="downloads_tab"),
    _a("/results", r"Backup of the test", FILE, "F", when="downloads_tab"),
    _a("/results", r"Marks version", INPUT, "V"),
    _a("/results/students/{submission_id}", r"Details|Save", BUTTON, "D", when="change_grade"),
    _a("/results/students/{submission_id}", r"Q\d+.*", INPUT, "V", when="change_grade"),
    _a("/results/students/{submission_id}", r"Reason \(required\).*", INPUT, "input",
       when="change_grade"),
    # /results/questions
    _a("/results/questions", r"Q\d+.*", VIEW, "V"),
    _a("/results/questions", r"(All|Disputed|Low confidence|Hard to read|Changed by you|"
                             r"Level)( \d+)?", VIEW, "V"),
    _a("/results/questions", r"Back to the results", BUTTON | LINK, "N"),
    _a("/results/questions", r"(absent|present|\w+) \d+", BUTTON | VIEW, "V"),
    _a("/results/questions", r"Show student names", VIEW, "V"),
    _a("/results/questions", ANSWER_NAME, VIEW, "V", when="question_selected"),  # rows name their answer
    _a("/results/questions", r".+", LEVEL, "V", when="question_selected"),  # level choices
    _a("/results/questions", r"Accept|Change", BUTTON, "A", when="question_selected"),
    _a("/results/questions", r"Open rubric", LINK, "N", when="question_selected"),
    # /results/students/{submission_id}
    _a("/results/students/{submission_id}", r"Results", LINK, "N"),
    _a("/results/students/{submission_id}", r"Previous student|Next student|←|→", LINK, "N"),
    _a("/results/students/{submission_id}", r"Report|Download report", FILE, "F"),
    _a("/results/students/{submission_id}", r"How was this graded\?", LINK, "N", kept=True),
    _a("/results/students/{submission_id}", r"Change the grade", BUTTON, "D"),
    # /settings
    _a("/settings", r"Models|Grading thresholds|Budget|Advanced", VIEW, "V"),
    _a("/settings", r".+", INPUT, "input"),  # each setting's field
    _a("/settings", r"Copy id", BUTTON, "A"),
    _a("/settings", r"Save changes", BUTTON, "A", when="dirty"),
    _a("/settings", r"Discard", BUTTON, "V", when="dirty"),
    # /status
    _a("/status", r"Check again", BUTTON, "A"),
    _a("/status", r"Copy for support", BUTTON, "A"),
    # /help
    _a("/help", r".+", LINK, "N"),  # manual cards
    _a("/help", r"Ask the assistant", BUTTON, "A", kept=True),
    _a("/help", r".+\?", BUTTON, "V"),  # suggested questions
    _a("/help", r"Your question|Ask.*", INPUT, "input"),
    # /past
    _a("/past", r"(All|Done|Running)( \d+)?", VIEW, "V"),
    _a("/past", r"All classes", VIEW, "V"),
    _a("/past", r"Open", LINK, "N"),
)

#: Delta §5.3: mockup controls no requirement backs. Present on screen = a failure.
NOT_BUILT: tuple[str, ...] = (
    r"Mark Q\d+ as checked",
    r"\+? ?Save this search",
    r"Export results",
    r"Export summary( \(Excel\))?",
    r"Edit as version 2",
)


@dataclass(frozen=True)
class Control:
    """One collected control: where it was, its role and its accessible name."""

    route: str
    role: str
    name: str


@dataclass
class CensusReport:
    unlisted: list[Control] = field(default_factory=list)
    missing: list[Action] = field(default_factory=list)
    not_built: list[Control] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not (self.unlisted or self.missing or self.not_built)

    def describe(self) -> str:
        lines = [f"unlisted: {c.route} {c.role} {c.name!r}" for c in self.unlisted]
        lines += [f"missing: {a.route} {sorted(a.roles)} /{a.name}/" for a in self.missing]
        lines += [f"not built but shown: {c.route} {c.name!r}" for c in self.not_built]
        return "\n".join(lines)


def action_census(found: Iterable[Control], walked: Iterable[str], *,
                  states: Iterable[str] = ("vis",),
                  inventory: tuple[Action, ...] = ACTIONS) -> CensusReport:
    """Hold the collected controls to the inventory (FR-UI-98): every control must match an
    entry for its route or the shell; every entry for a walked route whose `when` state was
    shown must match some control; nothing in `NOT_BUILT` may appear."""
    found = list(found)
    walked = set(walked)
    shown = set(states) | {None}
    report = CensusReport()
    hit: set[int] = set()
    for control in found:
        if any(re.fullmatch(p, control.name.strip(), re.IGNORECASE) for p in NOT_BUILT):
            report.not_built.append(control)
            continue
        matched = [i for i, entry in enumerate(inventory)
                   if entry.matches(control.route, control.role, control.name)]
        if not matched:
            report.unlisted.append(control)
        hit.update(matched)
    for i, entry in enumerate(inventory):
        if i in hit or entry.when not in shown:
            continue
        if entry.route == "*" or entry.route in walked:
            report.missing.append(entry)
    return report


def _route_cell(cell: str) -> str:
    """A §5.1 route cell as a walk route (the delta writes the student route `{id}`)."""
    route = cell.strip().strip("`")
    return "*" if route == "Shell" else route.replace("{id}", "{submission_id}")


def kept_names(path: Path = DELTA) -> list[tuple[str, str]]:
    """Every **bold** kept name in delta §5.1, as (route, name)."""
    section = _section(path.read_text(encoding="utf-8"), "### 5.1", "### 5.2")
    out = []
    for cells in _table_rows(section):
        route = _route_cell(cells[0])
        for name in re.findall(r"\*\*(.+?)\*\*", cells[1]):
            out.append((route, name))
    return out


def delta_routes(path: Path = DELTA) -> list[str]:
    """The routes delta §5.1 lists (the shell row as `*`)."""
    section = _section(path.read_text(encoding="utf-8"), "### 5.1", "### 5.2")
    return [_route_cell(c[0]) for c in _table_rows(section)]


# --- the hook census (FR-UI-101) ---------------------------------------------------------------

@dataclass(frozen=True)
class HookSnapshot:
    """What one route rendered: `data-field` names with their counts, the container's
    `data-width`, the counts of `data-grader-level` (each with a `data-grader`) and
    `data-final-level` elements."""

    route: str
    fields: dict[str, int]
    width: str | None
    grader_levels: int = 0
    graders_numbered: int = 0
    final_levels: int = 0


WIDTH_VALUES = frozenset({"narrow", "default", "wide"})


def hook_census(snapshots: Iterable[HookSnapshot], *,
                expected_graders: dict[str, int] | None = None,
                expected_finals: dict[str, int] | None = None,
                rows: tuple[FieldRow, ...] = FIELDS) -> list[str]:
    """FR-UI-101's census: every §4 row's hook resolves to exactly one element on its route,
    every route declares a page width, and the grader / final level hooks equal the source
    reads' counts. Returns the problems (empty = clean)."""
    problems: list[str] = []
    by_route = {snap.route: snap for snap in snapshots}
    for row in rows:
        snap = by_route.get(row.route)
        if snap is None:
            continue
        count = snap.fields.get(row.hook, 0)
        if count != 1:
            problems.append(f"{row.route}: data-field={row.hook!r} found {count} times, "
                            f"expected exactly 1 ({row.view} — {row.value})")
    for snap in by_route.values():
        if snap.width not in WIDTH_VALUES:
            problems.append(f"{snap.route}: page container data-width={snap.width!r}, "
                            f"expected one of {sorted(WIDTH_VALUES)}")
        if snap.grader_levels != snap.graders_numbered:
            problems.append(f"{snap.route}: {snap.grader_levels} grader levels but "
                            f"{snap.graders_numbered} carry data-grader")
        if expected_graders and snap.route in expected_graders \
                and snap.grader_levels != expected_graders[snap.route]:
            problems.append(f"{snap.route}: {snap.grader_levels} data-grader-level elements, "
                            f"the source read has {expected_graders[snap.route]} verdicts")
        if expected_finals and snap.route in expected_finals \
                and snap.final_levels != expected_finals[snap.route]:
            problems.append(f"{snap.route}: {snap.final_levels} data-final-level elements, "
                            f"the source read has {expected_finals[snap.route]} cells")
    return problems


# --- what the browser collects ------------------------------------------------------------------

#: The census selector (TC-UI-98's input).
CONTROL_SELECTOR = ("button, a[href], [role=button], [role=menuitem], [role=tab], "
                    "[role=option], input, select, textarea, summary")

#: Returns `[{role, name}]` for every visible control, with a small accessible-name rule:
#: aria-label, aria-labelledby, a <label for>, an enclosing label, the text, title, value.
COLLECT_CONTROLS_JS = r"""
(selector) => {
  const implicit = (el) => {
    const tag = el.tagName.toLowerCase();
    if (el.getAttribute('role')) return el.getAttribute('role');
    if (tag === 'a') return 'link';
    if (tag === 'button' || tag === 'summary') return 'button';
    if (tag === 'select') return 'combobox';
    if (tag === 'textarea') return 'textbox';
    if (tag === 'input') {
      const t = (el.getAttribute('type') || 'text').toLowerCase();
      if (t === 'checkbox' || t === 'radio') return t;
      if (t === 'search') return 'searchbox';
      if (t === 'number') return 'spinbutton';
      if (t === 'button' || t === 'submit' || t === 'reset' || t === 'file') return 'button';
      return 'textbox';
    }
    return tag;
  };
  const text = (el) => (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
  const name = (el) => {
    const aria = el.getAttribute('aria-label');
    if (aria) return aria.trim();
    const by = el.getAttribute('aria-labelledby');
    if (by) return by.split(/\s+/).map((id) => {
      const t = document.getElementById(id); return t ? text(t) : '';
    }).join(' ').trim();
    if (el.id) {
      const label = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (label) return text(label);
    }
    const wrap = el.closest('label');
    if (wrap && wrap !== el) return text(wrap);
    return text(el) || (el.getAttribute('title') || '') || (el.value || '');
  };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    const fileInput = el.tagName === 'INPUT' && el.type === 'file';
    return fileInput || (r.width > 0 && r.height > 0 && s.visibility !== 'hidden');
  };
  return Array.from(document.querySelectorAll(selector)).filter(visible)
    .map((el) => ({ role: implicit(el), name: name(el) }));
}
"""

#: Returns the hook snapshot of the current page (see `HookSnapshot`).
COLLECT_HOOKS_JS = r"""
() => {
  const fields = {};
  for (const el of document.querySelectorAll('[data-field]')) {
    const k = el.getAttribute('data-field');
    fields[k] = (fields[k] || 0) + 1;
  }
  const container = document.querySelector('main [data-width], [data-width]');
  const graders = document.querySelectorAll('[data-grader-level]');
  return {
    fields,
    width: container ? container.getAttribute('data-width') : null,
    grader_levels: graders.length,
    graders_numbered: Array.from(graders).filter((el) => el.hasAttribute('data-grader')).length,
    final_levels: document.querySelectorAll('[data-final-level]').length,
  };
}
"""

#: Opens every collapsible region, ⋯ menu, tab and drawer once on the current route, so the
#: action census sees what they hold. Returns how many it opened.
EXPAND_ALL_JS = r"""
() => {
  let opened = 0;
  for (const d of document.querySelectorAll('details:not([open])')) { d.open = true; opened++; }
  return opened;
}
"""

#: Strips every FR-UI-101 hook from the live DOM (TC-UI-114's "hooks are attributes only").
STRIP_HOOKS_JS = r"""
() => {
  for (const a of ['data-field', 'data-grader-level', 'data-grader', 'data-final-level',
                   'data-width']) {
    for (const el of document.querySelectorAll(`[${a}]`)) el.removeAttribute(a);
  }
}
"""


def snapshot_from(route: str, raw: dict[str, Any]) -> HookSnapshot:
    """`COLLECT_HOOKS_JS`'s answer as a `HookSnapshot`."""
    return HookSnapshot(route=route, fields={str(k): int(v) for k, v in raw["fields"].items()},
                        width=raw.get("width"), grader_levels=int(raw["grader_levels"]),
                        graders_numbered=int(raw["graders_numbered"]),
                        final_levels=int(raw["final_levels"]))


# --- the blind sample's absence census (TC-UI-85, FR-UI-89, ADR-74) ---------------------------
#
# The blind screen must show nothing the system decided. The live-screen arms read CSS
# classes and FR-UI-101 hooks (a `ConfidenceMeter` / `VoteDots` / grade row mounted where it
# must never be), the confidence and disagreement colours (a bar or chip painted with the
# tokens), and the words the AI's judgement is written in — visible text and accessible names
# alike, because a screen reader reads what a class census cannot see — plus any level marked
# selected or proposed. A separate pure function holds `/api/v1/blind-seats` to its allowlist.
#
# `confTrack` is deliberately absent from the colour names below: its value is `line`'s
# (#e7e5e4), and the blind cards border in `line`, so a colour-*value* census cannot tell a
# meter's track from an ordinary rule. The meter that would carry it also carries `conf`,
# which the class arm reads.

#: The confidence/disagreement token names, from `tokens.json`'s `color` category. Two
#: values also name another token (`confLowInk` = `danger`, `confHigh` = `secondary`); the
#: blind screen's `main` uses neither tone, and the class arm identifies the meter that would
#: carry one, so the collision costs the census no leak.
BLIND_CONF_TOKEN_NAMES: tuple[str, ...] = (
    "confHigh", "confHighInk", "confHighBg",
    "confMed", "confMedInk", "confMedBg",
    "confLow", "confLowInk", "confLowBg",
    "disagree", "disagreeBg",
)

#: The class names the shared confidence / vote / grade-row components emit. The design
#: names `conf*`, `vd` and `lv-vote`; `vote-*`, `review-*` and `band-*` are those components'
#: shipped names (`ConfidenceMeter`/`ConfidenceText`, `VoteDots`, the review queue's
#: `GradesBlock` and `LevelChoices`), so the census keeps seeing a leak after a rename.
BLIND_FORBIDDEN_CLASSES: tuple[str, ...] = (
    "vd", "lv-vote",
    "vote-dots", "vote-dot", "vote-level", "vote-level-name",
    "review-grades", "review-grader", "review-grader-list", "review-grader-name",
    "review-grader-level", "review-final", "review-final-label", "review-final-level",
    "review-basis", "review-levels", "review-level",
    "band-value", "band-note",
)

#: The words FR-UI-89 forbids on the blind screen, matched case-insensitively as whole words.
BLIND_FORBIDDEN_WORDS: tuple[str, ...] = ("Grader", "confidence", "AI")


def blind_colour_values(path: Path = TOKENS_FILE) -> dict[str, str]:
    """Every confidence/disagreement token as the `rgb(r, g, b)` string `getComputedStyle`
    reports, mapped to its token name (the colour arm's oracle)."""
    colours = colour_tokens(token_table(path))
    missing = [name for name in BLIND_CONF_TOKEN_NAMES if name not in colours]
    if missing:
        raise AssertionError(f"tokens.json no longer defines {missing}")
    return {f"rgb({colours[name][0]}, {colours[name][1]}, {colours[name][2]})": name
            for name in BLIND_CONF_TOKEN_NAMES}


#: The census over the current screen (`main`, where a seat's grade row would render). Returns
#: `{class_hits, hook_hits, colour_hits, word_hits, selected, seats}`; the caller hands it to
#: `blind_census_problems`. `suggested` values are reported through the class and hook arms
#: (`.band-value`, `.band-note`, `[data-band-control]`), and the words come from the screen's
#: visible text *and* its accessible names, so a leak behind `aria-label` is seen. It reads
#: `main`, not the whole document: the shell cannot render a seat's grade, and two token
#: values collide with ordinary ones (`confLowInk` = `danger`, `confTrack` = `line`), so a
#: document-wide *value* sweep would report the shell's own tones instead of a leak.
BLIND_CENSUS_JS = r"""
({classes, colours, words}) => {
  const describe = (el) => {
    const tag = el.tagName.toLowerCase();
    const id = el.id ? '#' + el.id : '';
    const cls = (typeof el.className === 'string' && el.className.trim())
      ? '.' + el.className.trim().split(/\s+/).join('.') : '';
    return tag + id + cls;
  };
  const main = document.querySelector('main') || document.body;
  const out = {class_hits: [], hook_hits: [], colour_hits: [], word_hits: [],
               selected: [], seats: 0};
  const classSet = new Set(classes);
  for (const el of main.querySelectorAll('*')) {
    for (const cls of Array.from(el.classList)) {
      if (classSet.has(cls) || /^conf/.test(cls)) {
        out.class_hits.push({element: describe(el), class: cls});
        break;
      }
    }
  }
  for (const [selector, hook] of [
    ['[data-grader-level]', 'data-grader-level'],
    ['[data-grader]', 'data-grader'],
    ['[data-final-level]', 'data-final-level'],
    ['[data-band-control]', 'data-band-control'],
  ]) {
    for (const el of main.querySelectorAll(selector)) {
      out.hook_hits.push({element: describe(el), hook: hook});
    }
  }
  for (const el of main.querySelectorAll('[role=meter]')) {
    if (/confidence/i.test(el.getAttribute('aria-label') || '')) {
      out.hook_hits.push({element: describe(el), hook: 'ConfidenceMeter'});
    }
  }
  for (const el of main.querySelectorAll('*')) {
    const s = getComputedStyle(el);
    for (const [property, value] of [
      ['color', s.color], ['background-color', s.backgroundColor],
      ['border-top-color', s.borderTopColor], ['border-right-color', s.borderRightColor],
      ['border-bottom-color', s.borderBottomColor], ['border-left-color', s.borderLeftColor],
      ['outline-color', s.outlineColor], ['fill', s.fill], ['stroke', s.stroke],
    ]) {
      const rgb = (value || '').replace(/\s+/g, ' ');
      if (colours[rgb]) {
        out.colour_hits.push({element: describe(el), property: property, rgb: rgb,
                              token: colours[rgb]});
      }
    }
  }
  // The page's own one-line purpose says the AI's marks are hidden; it shows none of them.
  const texts = [(main.innerText || '').replace("without seeing the AI's marks", '')];
  for (const el of main.querySelectorAll(
      '[aria-label], [aria-description], [title], [alt], [placeholder], [aria-valuetext]')) {
    for (const attr of ['aria-label', 'aria-description', 'title', 'alt', 'placeholder',
                        'aria-valuetext']) {
      const value = el.getAttribute(attr);
      if (value) texts.push(value);
    }
  }
  const haystack = texts.join('\n');
  for (const word of words) {
    const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const pattern = new RegExp('\\b' + escaped + '\\b', 'gi');
    let match;
    while ((match = pattern.exec(haystack)) !== null) {
      out.word_hits.push({
        word: match[0],
        context: haystack.slice(Math.max(0, match.index - 40),
                                match.index + match[0].length + 40)
          .replace(/\s+/g, ' ').trim(),
      });
    }
  }
  for (const el of main.querySelectorAll('input:checked, [aria-checked=true], option[selected]')) {
    out.selected.push({element: describe(el),
                       value: el.value || el.getAttribute('aria-label') || ''});
  }
  out.seats = main.querySelectorAll('article.blind-seat').length;
  return out;
}
"""


def blind_census_problems(raw: dict[str, Any]) -> list[str]:
    """`BLIND_CENSUS_JS`'s answer as one line per leak (empty = the screen is blind)."""
    problems = [f"a confidence/vote class: {hit['element']} has class {hit['class']!r}"
                for hit in raw["class_hits"]]
    problems += [f"an AI field hook: {hit['element']} carries {hit['hook']!r}"
                 for hit in raw["hook_hits"]]
    problems += [f"a {hit['token']} colour: {hit['element']} {hit['property']} is {hit['rgb']}"
                 for hit in raw["colour_hits"]]
    problems += [f"the forbidden word {hit['word']!r}: ...{hit['context']}..."
                 for hit in raw["word_hits"]]
    problems += [f"a selected AI value: {hit['element']} = {hit['value']!r}"
                 for hit in raw["selected"]]
    return problems


def blind_census_args() -> dict[str, Any]:
    """The argument `BLIND_CENSUS_JS` takes, built from the token table and the constants."""
    return {"classes": list(BLIND_FORBIDDEN_CLASSES), "colours": blind_colour_values(),
            "words": list(BLIND_FORBIDDEN_WORDS)}


#: The top-level keys `/api/v1/blind-seats` may carry (FR-CONSOLE-83). A seat carries exactly
#: TC-REVIEW-106's allowlist, which `blind_response_problems` is handed as `seat_keys`.
BLIND_SEATS_FIELDS: frozenset[str] = frozenset({"run_id", "state", "seats", "progress"})
#: Keys whose presence anywhere in the read would be an AI field on the blind screen. The
#: plan extends TC-UI-45's api arm to the four named ones and every other derived field.
BLIND_FORBIDDEN_FIELDS: frozenset[str] = frozenset({
    "confidence", "confidence_band", "confidence_basis", "votes", "vote",
    "system_band", "proposed_band", "final_band", "panel", "panel_choice", "graders",
    "grader", "scoring_engine", "routing", "agreement", "level", "band",
})
#: The same names with punctuation and case removed, so a camelCase key (`confidenceBand`)
#: is caught by the same rule as its snake_case spelling.
_BLIND_FORBIDDEN_SQUASHED: frozenset[str] = frozenset(
    re.sub(r"[^a-z0-9]", "", key.lower()) for key in BLIND_FORBIDDEN_FIELDS)
#: Fragments no blind-seats key may contain under any spelling.
_BLIND_FORBIDDEN_PARTS: tuple[str, ...] = (
    "confidence", "vote", "grader", "panel", "agreement", "routing")


def blind_response_problems(body: Any, *, seat_keys: tuple[str, ...]) -> list[str]:
    """The `/api/v1/blind-seats` field census (FR-UI-89, TC-UI-45 extended): exactly the
    allowed top-level keys and progress shape, every seat exactly `seat_keys`, and no
    forbidden AI key anywhere in the response."""
    problems: list[str] = []
    if not isinstance(body, dict):
        return [f"the blind-seats read is {type(body).__name__}, not an object"]
    extra = set(body) - BLIND_SEATS_FIELDS
    missing = BLIND_SEATS_FIELDS - set(body)
    problems += [f"top-level field {key!r} is not in {sorted(BLIND_SEATS_FIELDS)}"
                 for key in sorted(extra)]
    problems += [f"top-level field {key!r} is missing" for key in sorted(missing)]
    progress = body.get("progress")
    if not isinstance(progress, dict) or set(progress) != {"marked", "total"}:
        problems.append(f"progress is {progress!r}, not {{marked, total}}")
    seats = body.get("seats")
    if not isinstance(seats, list):
        return problems + [f"seats is {type(seats).__name__}, not a list"]
    for index, seat in enumerate(seats):
        if not isinstance(seat, dict):
            problems.append(f"seat {index} is {type(seat).__name__}, not an object")
            continue
        stray = set(seat) - set(seat_keys)
        absent = set(seat_keys) - set(seat)
        problems += [f"seat {index} carries {key!r}, not TC-REVIEW-106's allowlist"
                     for key in sorted(stray)]
        problems += [f"seat {index} is missing {key!r}" for key in sorted(absent)]

    def walk(value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                squashed = re.sub(r"[^a-z0-9]", "", str(key).lower())
                if squashed in _BLIND_FORBIDDEN_SQUASHED or any(
                        part in squashed for part in _BLIND_FORBIDDEN_PARTS):
                    problems.append(f"{path}.{key} is an AI field")
                walk(item, f"{path}.{key}")
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, f"{path}[{index}]")

    walk(body, "blind-seats")
    return problems


__all__ = [
    "ACTIONS", "Action", "BLIND_CENSUS_JS", "BLIND_CONF_TOKEN_NAMES", "BLIND_FORBIDDEN_CLASSES",
    "BLIND_FORBIDDEN_FIELDS", "BLIND_FORBIDDEN_WORDS", "BLIND_SEATS_FIELDS",
    "COLLECT_PRIMARIES_JS", "CONTROL_SELECTOR", "COLLECT_CONTROLS_JS", "COLLECT_HOOKS_JS",
    "CONF_PROBE_JS", "CensusReport", "Control",
    "DELTA", "EXPAND_ALL_JS", "FIELDS", "FieldRow", "HEADER_MAX_PX", "HookSnapshot",
    "LV_PROBE_JS", "NOT_BUILT", "PAGE_HEIGHT_BUDGETS", "PRIMARY_REGION_SELECTOR", "ROUTES",
    "STATES", "STRIP_HOOKS_JS", "STYLE_PROBE_JS", "TOKENS_FILE", "WIDTHS", "WIDTH_VALUES",
    "action_census", "blind_census_args", "blind_census_problems", "blind_colour_values",
    "blind_response_problems", "colour_tokens", "concrete", "delta_field_rows", "delta_routes",
    "distinct_conf_values", "hex_to_rgb", "hook_census", "kept_names", "neutral_colour_values",
    "primary_problems", "route_widths", "snapshot_from", "token_table",
]
