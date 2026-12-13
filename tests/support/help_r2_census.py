"""The vocabulary and census `TC-HELP-09` (issue #917, FR-HELP-09) is written against.

`docs/design/statistical_validity_test_plan.md` §3.24 words the case in one line:

    the teacher guide and the in-app help name the minute budget, group decisions, ranges
    and finalizing, the whole-grade sample, the footer and local-computer mode with
    `served_as`; the help census maps every claim to an existing screen; no sentence
    promises a screen that does not exist.

Two things are fixed here, once, so the rung-0 census and the rung-4 browser case cannot drift
apart:

* **The r2 topics.** Each entry is a list of *atoms*; an atom is one phrase or a tuple of
  alternatives, and a topic is named only when every atom is satisfied. Phrases are matched in
  `norm()`ed text, so Markdown punctuation, emphasis, line wrapping and table rendering drop
  out — the guide's ``**Review one by\none**`` satisfies the phrase ``Review one by one``.
* **The help census.** Its operationalization is the plan's own wording for the sibling case
  (`TC-HELP-08`, §3.13): "every claim ... names a route that exists". The teacher guide and
  every packaged manual are scanned for ``#/…`` console addresses (the SPA's hash routes, the
  only addresses the help writes for a screen); every one must be a route the console ships.
  The operating tutorial's screen-map table is the help's own name→address map, so the census
  also requires every row's address to resolve and the r2 screens to be in it — a named screen
  is a claim like any other, and the table is where the help says which address carries it.

The shipped screen list is `tests/support/redesign_vocabulary.py`'s `SPA_WALK_ROUTES`, the
enumeration `TC-CONSOLE-74` walks in a real browser. Importing it rather than copying it keeps
the "existing screen" set single-sourced; placeholders are canonicalized (``{submission-id}``
and ``{submission_id}`` are one route) because the manual and the router spell the parameter
differently and neither spelling is a screen.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Mapping

from tests.support.redesign_vocabulary import SPA_WALK_ROUTES

REPO_ROOT = Path(__file__).resolve().parents[2]

#: The teacher guide the FR names, and its packaged (in-app) copy.
GUIDE = REPO_ROOT / "docs" / "teacher-guide-how-grading-works.md"
MANUALS_DIR = REPO_ROOT / "src" / "aeh" / "help_assets" / "manuals"
PACKAGED_GUIDE = MANUALS_DIR / "teacher-guide.md"
OPERATING_TUTORIAL = MANUALS_DIR / "console-operating-tutorial.md"

#: The heading that opens the in-app help's own screen map.
SCREEN_MAP_HEADING = "### 4.1 The screen map"

#: The SPA's router, the shipped truth the route set is checked against.
ROUTER_SOURCE = REPO_ROOT / "ui" / "src" / "App.tsx"

#: Screens the SPA ships that the TS-150-era `SPA_WALK_ROUTES` predates. The validity programme
#: added them to `App.tsx` (`PastTests`, `WholeGradeSample`), and the help names both; they are
#: real screens, so the census must accept them. `TC-CONSOLE-74`'s walk is deliberately not
#: widened here — its world and its forbidden-term scan belong to that case's scope — but this
#: issue's rung-4 arm visits both, and `routes_missing_from_the_router()` holds the set to the
#: router source so a declared screen cannot be imaginary.
VALIDITY_SCREEN_ROUTES: tuple[str, ...] = ("/past", "/results/whole-grade")

#: How many screen-map rows the shipped table must carry. The table is the census's non-vacuity
#: anchor: a census that finds no claim proves nothing. It ships 23 rows; ten is a floor that
#: catches a table gutted to a sample without pinning every screen the redesign may add.
MIN_SCREEN_MAP_ROWS = 10

#: The r2 screens whose name→address mapping the help must carry (FR-HELP-09's claims).
#: Keyed by the titles the rebuilt console ships (`ui/src/screens/*.tsx`): the help's screen
#: map names the screen the teacher will see, not the pre-rebuild label.
EXPECTED_SCREEN_ROUTES: dict[str, str] = {
    "Review queue": "/review",
    "Whole-grade sample": "/results/whole-grade",
    "Results": "/results",
    "Monitor run": "/monitor",
    "Manuals & help": "/help",
}

#: Five of FR-HELP-09's six explanations. Each atom: a phrase tuple; one alternative must
#: appear. The sixth — the footer naming the test version and graders — is checked separately
#: by `problems_with_footer()`, because whole-text presence of its words proves nothing.
TOPIC_ATOMS: tuple[tuple[str, tuple[tuple[str, ...], ...]], ...] = (
    ("the minute budget", (
        ("1 to 480",),
        ("minute",),
    )),
    ("why the queue is not everything above a risk level", (
        ("risk level",),
        ("rank",),
    )),
    ("group decisions", (
        ("apply to all",),
        ("one decision", "review one by one"),
    )),
    ("grades as ranges and finalizing", (
        ("range",),
        # The *conditional* range, not the word "range" alone: the guide and the help both
        # explain it with the unchecked answers' condition ("until 3 answers are checked",
        # "Could move a grade"). A passing mention of "range" elsewhere cannot satisfy this.
        ("until", "could move", "could still move"),
        ("approve all grades",),
        ("settle", "finaliz", "approving"),
    )),
    ("the whole-grade sample", (
        ("whole-grade sample",),
        ("results/whole-grade",),
    )),
    ("local-computer mode naming served_as", (
        ("served_as",),
        ("model server",),
        ("on this computer", "local-computer mode", "local computer"),
    )),
)

#: The topics the console operating tutorial itself must carry. Local-computer mode and
#: `served_as` live in the deployment tutorial and the teacher guide (both in-app manuals), so
#: they are required of the corpus, not of the operating tutorial alone.
OPERATING_TUTORIAL_TOPIC_ATOMS = tuple(
    (name, atoms) for name, atoms in TOPIC_ATOMS
    if name != "local-computer mode naming served_as")

#: The footer's defining wording. It is checked by proximity, not by whole-text atoms: "version"
#: and "grader" appear in many unrelated sentences ("your test is marked with your rubric"),
#: so their mere presence cannot prove the footer is explained. A marker line must carry both
#: within a few lines of itself — the footer's own sentence and the quoted example shape.
FOOTER_MARKERS: tuple[str, ...] = (
    "line under every grade",
    "one line naming what produced",
    "footer",
)
FOOTER_WINDOW_LINES = 3


# --- text normalization and topic detection ------------------------------------------------


def norm(text: str) -> str:
    """Lowercase, every non-alphanumeric run to one space, underscores kept (`served_as` is a
    name)."""
    return " ".join(re.sub(r"[^0-9a-z_]+", " ", text.lower()).split())


def problems_with_topics(text: str, topics: Iterable[tuple[str, tuple[tuple[str, ...], ...]]]
                         = TOPIC_ATOMS) -> list[str]:
    """Every topic that `text` does not name, with the atom that was missing."""
    normalized = norm(text)
    problems: list[str] = []
    for name, atoms in topics:
        missing = [alts[0] for alts in atoms
                   if not any(norm(alternative) in normalized for alternative in alts)]
        if missing:
            problems.append(f"does not name {name} (missing {missing!r})")
    return problems


def problems_with_footer(text: str) -> list[str]:
    """The footer's own sentence must name the test version and the graders, near its marker.

    Proximity is the oracle, not whole-text presence: "version" and "grader" occur all over the
    manuals in unrelated sentences, so a text that has lost its footer would still contain
    both. `FOOTER_MARKERS` is the footer's distinctive wording ("the line under every grade",
    "one line naming what produced"); the version and the graders must sit within
    `FOOTER_WINDOW_LINES` of one such marker (the guide's quoted example is on the next lines,
    the tutorial's is the same line)."""
    lines = [norm(line) for line in text.splitlines()]
    markers = [index for index, line in enumerate(lines)
               if any(norm(marker) in line for marker in FOOTER_MARKERS)]
    if not markers:
        return ["does not name the footer's own line ('the line under every grade' / "
                "'one line naming what produced')"]

    def near(index: int, phrase: str) -> bool:
        lo = max(0, index - FOOTER_WINDOW_LINES)
        hi = min(len(lines), index + FOOTER_WINDOW_LINES + 1)
        return any(norm(phrase) in lines[other] for other in range(lo, hi))

    problems: list[str] = []
    if not any(near(index, "version") for index in markers):
        problems.append("the footer's line does not name the test version")
    if not any(near(index, "grader") for index in markers):
        problems.append("the footer's line does not name the graders")
    return problems


# --- the route census ----------------------------------------------------------------------

#: One console address: a hash fragment whose path starts with `/`. The class is the route-safe
#: alphabet (a path segment, a `-`, a `{placeholder}`), so Markdown's punctuation, a table's
#: pipe and prose's spacing end the match rather than leaking into the route.
_ROUTE_REF = re.compile(r"#(/[A-Za-z0-9/_{}~.-]*)")
_TRAILING_PUNCTUATION = ".,;:!?"
_PLACEHOLDER = re.compile(r"\{[^}]*\}")


def route_refs(text: str) -> list[str]:
    """Every ``#/…`` address in `text`, in order of appearance, trailing punctuation removed."""
    refs: list[str] = []
    for match in _ROUTE_REF.finditer(text):
        route = match.group(1).rstrip(_TRAILING_PUNCTUATION)
        if route:
            refs.append(route)
    return refs


def canonical_route(route: str) -> str:
    """A route with its query dropped and every path placeholder collapsed to ``{param}``."""
    route = route.split("?", 1)[0].split("#", 1)[0]
    return _PLACEHOLDER.sub("{param}", route)


#: Every address the console ships, canonicalized.
KNOWN_ROUTES: frozenset[str] = frozenset(
    canonical_route(route) for route in (*SPA_WALK_ROUTES, *VALIDITY_SCREEN_ROUTES))


def routes_missing_from_the_router() -> list[str]:
    """Every declared screen whose literal (or placeholder-bearing prefix) the SPA's router does
    not carry. `App.tsx` is the one place a route becomes a screen; a route the census accepts
    but the router never dispatches would be exactly the phantom screen FR-HELP-09 forbids."""
    source = ROUTER_SOURCE.read_text(encoding="utf-8")
    missing: list[str] = []
    for route in (*SPA_WALK_ROUTES, *VALIDITY_SCREEN_ROUTES):
        if "{" in route:
            # A parameterized route is a regex in the router (`STUDENT_ROUTE`); its fixed
            # prefix is the shipped evidence that the route is dispatched.
            if route.split("{", 1)[0] not in source:
                missing.append(route)
        elif f'"{route}"' not in source:
            missing.append(route)
    return missing


def fill_route(route: str, value: str = "help-census-1") -> str:
    """A concrete address for a template's placeholders (the browser needs one to visit)."""
    return _PLACEHOLDER.sub(value, route)


def unknown_routes(texts: Mapping[str, str]) -> list[str]:
    """Every ``#/…`` address in `texts` that names no screen the console ships."""
    problems: list[str] = []
    for name, text in texts.items():
        for route in sorted(set(route_refs(text))):
            if canonical_route(route) not in KNOWN_ROUTES:
                problems.append(f"{name}: names {route!r}, which is not a shipped console screen")
    return problems


def documented_route_refs() -> list[str]:
    """The distinct addresses the teacher guide and the packaged manuals name, canonicalized
    and sorted."""
    return sorted({canonical_route(route) for text in help_texts().values()
                   for route in route_refs(text)})


# --- the help's own name -> address map ----------------------------------------------------


def _section(text: str, heading: str) -> str:
    """The lines after `heading`, up to the next Markdown heading."""
    lines = text.splitlines()
    try:
        start = next(index for index, line in enumerate(lines) if line.strip() == heading)
    except StopIteration:
        return ""
    collected: list[str] = []
    for line in lines[start + 1:]:
        if re.match(r"^#{1,6}\s", line):
            break
        collected.append(line)
    return "\n".join(collected)


def screen_map_rows(text: str) -> list[tuple[str, str]]:
    """The screen map's ``(screen name, canonical route)`` rows, in table order."""
    rows: list[tuple[str, str]] = []
    for line in _section(text, SCREEN_MAP_HEADING).splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        refs = route_refs(cells[1])
        if len(refs) == 1:
            rows.append((cells[0], canonical_route(refs[0])))
    return rows


def problems_with_screen_map(text: str) -> list[str]:
    """The screen map's own census: it exists, is not a sample, every address resolves, and the
    r2 screens are named with the addresses the SPA ships."""
    problems: list[str] = []
    rows = screen_map_rows(text)
    if not rows:
        return [f"the operating tutorial's screen map ({SCREEN_MAP_HEADING!r}) is missing or "
                "carries no screen rows"]
    if len(rows) < MIN_SCREEN_MAP_ROWS:
        problems.append(f"the screen map carries {len(rows)} rows; at least "
                        f"{MIN_SCREEN_MAP_ROWS} are expected (a census, not a sample)")
    for name, route in rows:
        if route not in KNOWN_ROUTES:
            problems.append(f"screen map: {name!r} names {route!r}, which is not a shipped "
                            "console screen")
    by_name = dict(rows)
    for name, route in EXPECTED_SCREEN_ROUTES.items():
        if name not in by_name:
            problems.append(f"screen map: the r2 screen {name!r} is not listed")
        elif by_name[name] != route:
            problems.append(f"screen map: {name!r} names {by_name[name]!r}, not {route!r}")
    return problems


# --- the documents under census ------------------------------------------------------------


def in_app_manual_texts() -> dict[str, str]:
    """Every packaged manual, keyed by its file name — the in-app help corpus."""
    return {path.name: path.read_text(encoding="utf-8")
            for path in sorted(MANUALS_DIR.glob("*.md"))}


def help_texts() -> dict[str, str]:
    """The teacher guide and every packaged manual, keyed for a problem report."""
    texts = {"docs/teacher-guide-how-grading-works.md": GUIDE.read_text(encoding="utf-8")}
    texts.update({f"in-app manual {name}": text for name, text in in_app_manual_texts().items()})
    return texts


__all__ = [
    "FOOTER_MARKERS", "FOOTER_WINDOW_LINES", "GUIDE", "KNOWN_ROUTES", "MANUALS_DIR",
    "MIN_SCREEN_MAP_ROWS", "OPERATING_TUTORIAL", "OPERATING_TUTORIAL_TOPIC_ATOMS",
    "PACKAGED_GUIDE", "ROUTER_SOURCE", "SCREEN_MAP_HEADING", "TOPIC_ATOMS",
    "VALIDITY_SCREEN_ROUTES", "canonical_route", "documented_route_refs", "fill_route",
    "help_texts", "in_app_manual_texts", "norm", "problems_with_footer",
    "problems_with_screen_map", "problems_with_topics", "route_refs",
    "routes_missing_from_the_router", "screen_map_rows", "unknown_routes",
]
