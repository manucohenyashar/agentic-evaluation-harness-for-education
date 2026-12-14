"""The Daymark rebuild's kept-names and route census (story T5, #1084).

Shared by `TC-UI-100` (kept names, FR-UI-99 / CT-UI-17), `TC-UI-109` (the route census,
CT-UI-16 / FR-HELP-10) and `TC-HELP-10` (the screen map names the new routes, FR-HELP-10) —
`docs/design/console_visual_test_plan.md` §3, `docs/design/console_visual_design_delta.md`
§5.2 and ADR-68 / ADR-71.

Three pinned facts live here, each with the source it is held to:

* **The live walk's locators** (`walk_locators()`), extracted from
  `tests/browser/spa/test_live_teacher_walk.py` by AST, not copied: the census must fail the
  moment the walk starts depending on a name this module does not hold. `WALK_LOCATOR_STEPS`
  says on which screen state each one must resolve, and how (`one-visible`, `one-attached`
  for a native control the rebuild may visually hide, `some-attached` for a select's options).
* **The rebuild plan's B.10 names** (`B10_NAMES`): each is checked in the browser on a state
  this census reaches, or names the existing case that already pins it on a state this census
  cannot reach cheaply (`B10_COVERED_ELSEWHERE`) — and the artifact half checks that case
  really carries the name, so "covered elsewhere" cannot rot into "covered nowhere".
* **The mockup labels the kept names replaced** (`MOCKUP_LABELS`, delta §5.2's left column):
  none may become an accessible name on any route.

And the route census: `VIS_SPA_ROUTES` is the 24-route walk the delta's ADR-68 fixes — today's
22 `SPA_WALK_ROUTES` plus `/results/questions` (new) and `/past` (already shipped, not yet in
the walk). It is spelled out in full rather than derived from `SPA_WALK_ROUTES`, so equality
between the two is a real check.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
LIVE_WALK_SOURCE = REPO_ROOT / "tests" / "browser" / "spa" / "test_live_teacher_walk.py"

#: The locator-building calls the walk's census reads (CT-UI-17: "every locator string").
LOCATOR_METHODS = ("get_by_role", "get_by_label", "get_by_text", "locator")


class WalkLocator(NamedTuple):
    """One locator call in the live walk: the method and its arguments as source text."""

    method: str
    args: tuple[str, ...]


def _key(method: str, *args: str) -> WalkLocator:
    return WalkLocator(method, tuple(args))


def walk_locators(source: Path = LIVE_WALK_SOURCE) -> set[WalkLocator]:
    """Every distinct locator call in the live walk, by AST: method name plus each positional
    and keyword argument unparsed (`"'button'"`, `"name='Start'"`, `"exact=True"`)."""
    tree = ast.parse(source.read_text(encoding="utf-8"))
    found: set[WalkLocator] = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in LOCATOR_METHODS):
            args = [ast.unparse(a) for a in node.args]
            args += [f"{k.arg}={ast.unparse(k.value)}" for k in node.keywords]
            found.add(WalkLocator(node.func.attr, tuple(args)))
    return found


class Expect(NamedTuple):
    """Where one walk locator must resolve, and how.

    `step`: a `STEPS` key — the screen state the walk is in when it uses the locator.
    `scope`: `"page"` or `"dialog"` (the walk's `dialog(page)` — the open confirmation).
    `how`: `"one-visible"` (exactly one visible element), `"one-attached"` (exactly one in the
    DOM: a native file input or radio the rebuild keeps under a styled control, B.4
    FileDropzone/ChoiceCards), `"some-attached"` (a select's options: at least one)."""

    step: str
    scope: str
    how: str


#: The screen states the census drives, in walk order, each with its route.
STEPS: dict[str, str] = {
    "class": "/class",
    "author": "/package/author",
    "author-preview": "/package/author",
    "author-confirm": "/package/author",
    "review": "/package/review",
    "review-approvable": "/package/review",
    "review-confirm": "/package/review",
    "papers": "/papers",
    "papers-confirm": "/papers",
    "run": "/run",
    "run-confirm": "/run",
    "results": "/results",
    "results-downloads": "/results",
    "queue": "/review",
    "student": "/results/students/{submission_id}",
}

ONE_VISIBLE = "one-visible"
ONE_ATTACHED = "one-attached"
SOME_ATTACHED = "some-attached"

#: Every locator the live walk uses, and every state it must resolve on. A key the walk drops
#: is reported as stale; a key the walk adds without an entry here fails the census.
WALK_LOCATOR_STEPS: dict[WalkLocator, tuple[Expect, ...]] = {
    _key("get_by_label", "'Class name'"): (Expect("class", "page", ONE_VISIBLE),),
    _key("get_by_label", "'One student per line'"): (Expect("class", "page", ONE_VISIBLE),),
    _key("locator", "'input[name=\"consent\"][value=\"synthetic\"]'"):
        (Expect("class", "page", ONE_ATTACHED),),
    _key("get_by_role", "'button'", "name='Make the class'"):
        (Expect("class", "page", ONE_VISIBLE),),
    _key("locator", "'input[aria-label=\"Choose files to upload\"]'"):
        (Expect("author", "page", ONE_ATTACHED),),
    _key("get_by_role", "'button'", "name='Show what we understood'"):
        (Expect("author", "page", ONE_VISIBLE),),
    _key("locator", "\"section[aria-label='What we understood']\""):
        (Expect("author-preview", "page", ONE_VISIBLE),),
    _key("get_by_role", "'button'", "name='Make the draft'"):
        (Expect("author-preview", "page", ONE_VISIBLE),
         Expect("author-confirm", "dialog", ONE_VISIBLE)),
    _key("locator", "'#answer-value'"): (Expect("review", "page", ONE_VISIBLE),),
    _key("get_by_role", "'button'", "name='Send the answer'"):
        (Expect("review", "page", ONE_VISIBLE),),
    _key("get_by_role", "'button'", "name='Approve the package'"):
        (Expect("review-approvable", "page", ONE_VISIBLE),
         Expect("review-confirm", "dialog", ONE_VISIBLE)),
    _key("locator", "'#papers-version option'"): (Expect("papers", "page", SOME_ATTACHED),),
    _key("locator", "'#papers-version'"): (Expect("papers", "page", ONE_VISIBLE),),
    _key("locator", "'#papers-test'"): (Expect("papers", "page", ONE_ATTACHED),),
    _key("locator", "'#papers-sheets'"): (Expect("papers", "page", ONE_ATTACHED),),
    _key("get_by_role", "'button'", "name='Read the papers'"):
        (Expect("papers", "page", ONE_VISIBLE),),
    _key("get_by_role", "'button'", "name='Read them'"):
        (Expect("papers-confirm", "dialog", ONE_VISIBLE),),
    _key("locator", "'#run-version option'"): (Expect("run", "page", SOME_ATTACHED),),
    _key("locator", "'#run-version'"): (Expect("run", "page", ONE_VISIBLE),),
    _key("get_by_role", "'button'", "name='Start a new grading run'"):
        (Expect("run", "page", ONE_VISIBLE),),
    _key("get_by_role", "'button'", "name='Start'", "exact=True"):
        (Expect("run-confirm", "dialog", ONE_VISIBLE),),
    _key("locator", "'#export-revision'"): (Expect("results", "page", ONE_VISIBLE),),
    _key("get_by_role", "'link'", "name='Marks file (CSV)'"):
        (Expect("results", "page", ONE_VISIBLE),),
    _key("get_by_role", "'link'", "name='Grades with confidence (CSV)'"):
        (Expect("results-downloads", "page", ONE_VISIBLE),),
    _key("locator", "'.review-item'"): (Expect("queue", "page", SOME_ATTACHED),),
    _key("locator", "'.review-item [data-grader-level]'"):
        (Expect("queue", "page", SOME_ATTACHED),),
    _key("locator", "'.review-item [data-final-level]'"):
        (Expect("queue", "page", SOME_ATTACHED),),
    _key("locator", "'[data-field=\"student.criteria\"] [data-grader-level]'"):
        (Expect("student", "page", SOME_ATTACHED),),
    _key("locator", "'[data-final-level]'"): (Expect("student", "page", SOME_ATTACHED),),
}


class KeptName(NamedTuple):
    """One rebuild-plan B.10 name: the role it is reached by (`button`, `link`, `label` for
    `get_by_label`, `region` for a `section[aria-label]`) and its exact text."""

    kind: str
    name: str


def _names(kind: str, *names: str) -> tuple[KeptName, ...]:
    return tuple(KeptName(kind, n) for n in names)


#: `docs/design/console-visual-rebuild-plan.md` B.10, verbatim ("Read the papers / Read them"
#: and "Start a new grading run / Start" and "Import the test / Import" are two names each).
B10_NAMES: tuple[KeptName, ...] = (
    *_names("button", "Make the class", "Show what we understood", "Make the draft",
            "Send the answer", "Approve the package", "Read the papers", "Read them",
            "Start a new grading run", "Start", "Mark the sample", "Skip and see results",
            "Finish", "Resume", "Import the test", "Import", "Ask the assistant",
            "Dismiss notification", "Clear notifications", "Give it to this student",
            "Release to scoring", "Close as unresolvable"),
    *_names("link", "Marks file (CSV)", "How was this graded?", "See the questions and rubrics"),
    *_names("label", "Class name", "One student per line", "made-up practice work",
            "This paper belongs to", "Your note (optional)", "Test version", "Answer sheets",
            "Test paper"),
    *_names("region", "What we understood", "Drafting progress", "Your changes",
            "Estimated cost", "Reading progress", "Marking finished",
            "Every grading run, newest first"),
)

#: B.10 names this census checks in the browser, on the state it reaches them in. A name is
#: matched by role and exact accessible name; a `region` is `section[aria-label="…"]` or
#: `[role=region][aria-label="…"]`; a `label` is matched the way the live walk matches labels,
#: `get_by_label(…)` (case-insensitive substring), and must resolve to exactly one control —
#: so "Answer sheets" holds today ("Answer sheets (one PDF per student)") and after WP-12's
#: short labels alike.
B10_CHECKED_HERE: dict[KeptName, str] = {
    KeptName("button", "Make the class"): "class",
    KeptName("label", "Class name"): "class",
    KeptName("label", "One student per line"): "class",
    KeptName("label", "made-up practice work"): "class",
    KeptName("button", "Show what we understood"): "author",
    KeptName("region", "What we understood"): "author-preview",
    KeptName("button", "Make the draft"): "author-preview",
    KeptName("button", "Send the answer"): "review",
    KeptName("button", "Approve the package"): "review-approvable",
    KeptName("label", "Test version"): "run",
    KeptName("label", "Test paper"): "papers",
    KeptName("label", "Answer sheets"): "papers",
    KeptName("button", "Read the papers"): "papers",
    KeptName("button", "Read them"): "papers-confirm",
    KeptName("button", "Start a new grading run"): "run",
    KeptName("button", "Start"): "run-confirm",
    KeptName("link", "Marks file (CSV)"): "results",
}

#: B.10 names reached only on states this census does not drive (a blind sample, a parked
#: paper, a toast, an import dialog, a running draft…). Each names the existing case file that
#: already resolves it there; the artifact half asserts the file carries the exact name, so the
#: delegation is checked rather than claimed.
B10_COVERED_ELSEWHERE: dict[KeptName, str] = {
    KeptName("button", "Mark the sample"): "tests/browser/spa/test_tc_ui_37_40_reg_26_blind_first.py",
    KeptName("button", "Skip and see results"):
        "tests/browser/spa/test_tc_ui_37_40_reg_26_blind_first.py",
    KeptName("button", "Finish"): "tests/browser/spa/test_tc_ui_37_40_reg_26_blind_first.py",
    KeptName("button", "Resume"): "tests/browser/spa/test_tc_live_ui_02_notifications.py",
    KeptName("button", "Import the test"): "tests/browser/spa/test_tc_ui_55_import_package_spec.py",
    KeptName("button", "Import"): "tests/browser/spa/test_tc_ui_55_import_package_spec.py",
    KeptName("button", "Ask the assistant"): "tests/browser/spa/test_spa_screens_suite.py",
    KeptName("button", "Dismiss notification"):
        "tests/browser/spa/test_tc_live_ui_02_notifications.py",
    KeptName("button", "Clear notifications"):
        "tests/browser/spa/test_tc_live_ui_02_notifications.py",
    KeptName("button", "Give it to this student"):
        "tests/browser/spa/test_tc_ui_22_teacher_lifecycle_controls.py",
    KeptName("button", "Release to scoring"): "tests/browser/spa/test_spa_screens_suite.py",
    KeptName("button", "Close as unresolvable"): "tests/browser/spa/test_spa_screens_suite.py",
    KeptName("link", "How was this graded?"): "tests/browser/spa/test_spa_screens_suite.py",
    KeptName("link", "See the questions and rubrics"):
        "tests/browser/spa/test_tc_ui_54_test_and_rubrics.py",
    KeptName("label", "This paper belongs to"):
        "tests/browser/spa/test_tc_ui_22_teacher_lifecycle_controls.py",
    KeptName("label", "Your note (optional)"):
        "tests/browser/spa/test_tc_ui_22_teacher_lifecycle_controls.py",
    KeptName("region", "Drafting progress"): "tests/browser/spa/test_spa_screens_suite.py",
    KeptName("region", "Your changes"): "tests/browser/spa/test_spa_screens_suite.py",
    KeptName("region", "Estimated cost"): "tests/browser/spa/test_tc_live_ui_01_action_placements.py",
    KeptName("region", "Reading progress"): "tests/browser/spa/test_tc_live_ui_02_notifications.py",
    KeptName("region", "Marking finished"):
        "tests/browser/spa/test_tc_ui_37_40_reg_26_blind_first.py",
    KeptName("region", "Every grading run, newest first"):
        "tests/browser/spa/test_tc_ui_46_53_t19_review_and_whole_grade.py",
}

#: Delta §5.2's left column: the mockup labels a kept name replaced (ADR-71). None may be an
#: interactive element's accessible name on any route. `exact` are whole names; `prefixes`
#: catch the mockup's truncated "…" labels.
MOCKUP_LABELS_EXACT: tuple[str, ...] = (
    "Approve and publish",
    "Start grading",
    'Accept "Partial"',
    "Accept “Partial”",
    "Grade anyway",
    "Choose student",
    "Not yet",
    "Not yet a pass",
)
MOCKUP_LABELS_PREFIXES: tuple[str, ...] = ("Skip this sample", "Leave out of this run")


def mockup_label_hits(names: list[str]) -> list[str]:
    """The accessible names that are one of delta §5.2's replaced mockup labels."""
    hits = []
    for raw in names:
        name = " ".join(raw.split())
        if name in MOCKUP_LABELS_EXACT or any(name.startswith(p) for p in MOCKUP_LABELS_PREFIXES):
            hits.append(name)
    return hits


#: CT-UI-16 / ADR-68: the 24 routes of the rebuilt console's walk, spelled out in full.
VIS_SPA_ROUTES: tuple[str, ...] = (
    "/",
    "/class",
    "/package",
    "/package/view",
    "/package/author",
    "/package/review",
    "/package/edit",
    "/package/examples",
    "/papers",
    "/run",
    "/monitor",
    "/review",
    "/review/blind",
    "/results",
    "/results/students/{submission_id}",
    "/results/questions",
    "/issues",
    "/logs",
    "/parked",
    "/jobs",
    "/settings",
    "/help",
    "/status",
    "/past",
)

#: The two routes ADR-68 adds to the walk; TC-HELP-10's subject.
NEW_VIS_ROUTES: tuple[str, ...] = ("/results/questions", "/past")


def teacher_title_problems(route: str, title: str) -> list[str]:
    """A screen-map title is teacher-facing (FR-HELP-10, CT-CONSOLE-31's spirit): words, not
    the address, no internal id spelling, no code formatting."""
    problems = []
    text = title.strip()
    if not text:
        problems.append(f"{route}: the screen map row has no title")
        return problems
    if "/" in text or "#" in text or "_" in text or "`" in text:
        problems.append(f"{route}: the title {text!r} reads like an address or an id")
    if not any(ch.isalpha() for ch in text) or text.lower() == route.strip("/").lower():
        problems.append(f"{route}: the title {text!r} is not a teacher-facing name")
    if not text[0].isupper():
        problems.append(f"{route}: the title {text!r} is not written as a screen name")
    return problems


__all__ = [
    "B10_CHECKED_HERE", "B10_COVERED_ELSEWHERE", "B10_NAMES", "Expect", "KeptName",
    "LIVE_WALK_SOURCE", "MOCKUP_LABELS_EXACT", "MOCKUP_LABELS_PREFIXES", "NEW_VIS_ROUTES",
    "ONE_ATTACHED", "ONE_VISIBLE", "SOME_ATTACHED", "STEPS", "VIS_SPA_ROUTES",
    "WALK_LOCATOR_STEPS", "WalkLocator", "mockup_label_hits", "teacher_title_problems",
    "walk_locators",
]
