"""`TC-UI-100` (static half) and `TC-HELP-10` — the Daymark rebuild's kept-names registry and
the manuals' screen map for the new routes (issue #1084, story T5 of
`docs/design/console_visual_test_plan.md`).

| Case | What is asserted here |
|---|---|
| `TC-UI-100` (FR-UI-99, CT-UI-17), static half | The census's registry is the live walk's truth: the locator calls extracted by AST from `test_live_teacher_walk.py` equal `WALK_LOCATOR_STEPS` exactly, every B.10 name is either checked in the browser half or delegated to a case file that really carries the exact name, and the mockup-label detector catches §5.2's labels. The browser half (`tests/browser/spa/test_tc_ui_100_109_kept_names_and_routes.py`) resolves each entry on its screen. |
| `TC-HELP-10` (FR-HELP-10) | The operating tutorial's screen map holds `/results/questions` and `/past`, each with a teacher-facing title, covers all 24 routes of the rebuilt walk, and still passes TC-HELP-09's own map census. |

**Why the static half matters.** The browser half can only check the names it knows about. If
the live walk gained a locator (or a screen story renamed one and edited the walk to match),
a registry copied by hand would silently stop covering it. Extracting the walk's calls by AST
and requiring equality makes the census fail on either drift.

**Written ahead.** The `TC-UI-100` half is green today and stays green. `TC-HELP-10` is
`writtenahead`: `/results/questions` is ADR-68's new route, added with the app shell story
(#1059, WP-04, which owns FR-HELP-10's manual rows); `WRITTEN_AHEAD_BLOCKERS` keys it on the
router naming that route.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support import help_r2_census as help_census
from tests.support import kept_names as kn

REPO_ROOT = Path(__file__).resolve().parents[2]


# --- TC-UI-100, static half -------------------------------------------------------------------


def test_tc_ui_100_the_registry_is_exactly_the_live_walks_locators():
    """Every locator the live walk calls has a census entry, and every entry is still a call
    the walk makes — drift either way fails here before any browser starts."""
    walk = kn.walk_locators()
    registry = set(kn.WALK_LOCATOR_STEPS)
    assert walk, "the AST extraction found no locator calls in the live walk (vacuous census)"
    missing = sorted(walk - registry)
    stale = sorted(registry - walk)
    assert not missing and not stale, (
        f"the live walk's locators and the kept-names registry disagree:\n"
        f"  in the walk, not in the registry: {missing}\n"
        f"  in the registry, no longer in the walk: {stale}\n"
        "Add the locator to WALK_LOCATOR_STEPS with the screen state it must resolve on — "
        "or, if a screen renamed a kept name, restore the name (ADR-71) instead.")
    for key, expects in kn.WALK_LOCATOR_STEPS.items():
        assert expects, f"{key}: no screen state named"
        for expect in expects:
            assert expect.step in kn.STEPS, f"{key}: unknown step {expect.step!r}"
            assert expect.scope in ("page", "dialog"), f"{key}: unknown scope {expect.scope!r}"
            assert expect.how in (kn.ONE_VISIBLE, kn.ONE_ATTACHED, kn.SOME_ATTACHED), (
                f"{key}: unknown resolution {expect.how!r}")


def test_tc_ui_100_the_extraction_sees_a_renamed_locator(tmp_path):
    """The negative fixture: the walk with one kept name swapped for its §5.2 mockup label is
    no longer the registry — the AST extraction is what notices, not a string search."""
    source = kn.LIVE_WALK_SOURCE.read_text(encoding="utf-8")
    assert "name=\"Approve the package\"" in source or "name='Approve the package'" in source \
        or "Approve the package" in source
    renamed = tmp_path / "walk.py"
    renamed.write_text(source.replace("Approve the package", "Approve and publish"),
                       encoding="utf-8")
    drifted = kn.walk_locators(renamed)
    assert drifted != set(kn.WALK_LOCATOR_STEPS)
    assert ("get_by_role", ("'button'", "name='Approve and publish'")) in drifted


def test_tc_ui_100_every_b10_name_is_checked_or_delegated_to_a_case_that_carries_it():
    """B.10's names are partitioned exactly between the browser half and named existing cases;
    each delegated case file really contains the exact name (a delegation is evidence, not a
    claim)."""
    b10 = set(kn.B10_NAMES)
    here = set(kn.B10_CHECKED_HERE)
    elsewhere = set(kn.B10_COVERED_ELSEWHERE)
    assert len(kn.B10_NAMES) == len(b10), "B10_NAMES lists a name twice"
    assert not here & elsewhere, f"named both here and elsewhere: {sorted(here & elsewhere)}"
    assert b10 == here | elsewhere, (
        f"B.10 names not accounted for: {sorted(b10 - here - elsewhere)}; "
        f"accounted names not in B.10: {sorted((here | elsewhere) - b10)}")
    for name, step in kn.B10_CHECKED_HERE.items():
        assert step in kn.STEPS, f"{name}: unknown step {step!r}"
    problems = []
    for name, relative in kn.B10_COVERED_ELSEWHERE.items():
        path = REPO_ROOT / relative
        if not path.is_file():
            problems.append(f"{name}: the delegated case file {relative} does not exist")
        elif name.name not in path.read_text(encoding="utf-8"):
            problems.append(f"{name}: {relative} never mentions {name.name!r}")
    assert not problems, "\n".join(problems)


def test_tc_ui_100_the_mockup_label_detector_catches_section_5_2():
    """The detector the browser half runs over every route's accessible names: each §5.2 label
    is a hit (whitespace-normalised, truncated labels by prefix); the kept names are not."""
    assert kn.mockup_label_hits(["Approve and publish", "  Start   grading "]) == [
        "Approve and publish", "Start grading"]
    assert kn.mockup_label_hits(["Skip this sample and see results"]) == [
        "Skip this sample and see results"]
    assert kn.mockup_label_hits(["Leave out of this run…"]) == ["Leave out of this run…"]
    assert kn.mockup_label_hits(["Not yet a pass", "Not yet"]) == ["Not yet a pass", "Not yet"]
    kept = ["Approve the package", "Start a new grading run", "Start", "Skip and see results",
            "Accept", "Release to scoring", "Give it to this student", "Close as unresolvable",
            "Marks file (CSV)", "pass", "fail", "Not yet graded"]
    assert kn.mockup_label_hits(kept) == []


def test_tc_ui_100_the_vis_route_list_is_24_distinct_routes_including_the_new_two():
    """The census's own route constant: 24 distinct routes, the two ADR-68 adds among them —
    held here so TC-UI-109's equality check compares against a sound list."""
    assert len(kn.VIS_SPA_ROUTES) == 24
    assert len(set(kn.VIS_SPA_ROUTES)) == 24
    for route in kn.NEW_VIS_ROUTES:
        assert route in kn.VIS_SPA_ROUTES


def test_tc_ui_100_teacher_title_check_refuses_addresses_and_ids():
    """The negative fixture for TC-HELP-10's title oracle."""
    assert kn.teacher_title_problems("/past", "Past tests") == []
    assert kn.teacher_title_problems("/results/questions", "Grades by question") == []
    assert kn.teacher_title_problems("/past", "")
    assert kn.teacher_title_problems("/past", "/past")
    assert kn.teacher_title_problems("/past", "past")
    assert kn.teacher_title_problems("/results/questions", "results_questions")
    assert kn.teacher_title_problems("/results/questions", "`GradesByQuestion`")


# --- TC-HELP-10 --------------------------------------------------------------------------------


@pytest.mark.writtenahead
def test_tc_help_10_the_screen_map_lists_the_new_routes_with_teacher_titles():
    """`TC-HELP-10` (FR-HELP-10) — the operating tutorial's screen map holds `/results/questions`
    and `/past`, each under a teacher-facing title, lists every one of the rebuilt walk's 24
    routes, and still passes TC-HELP-09's map census."""
    text = help_census.OPERATING_TUTORIAL.read_text(encoding="utf-8")
    rows = help_census.screen_map_rows(text)
    by_route: dict[str, list[str]] = {}
    for title, route in rows:
        by_route.setdefault(route, []).append(title)
    problems: list[str] = []
    for route in kn.NEW_VIS_ROUTES:
        titles = by_route.get(help_census.canonical_route(route), [])
        if not titles:
            problems.append(f"the screen map has no row for {route}")
        for title in titles:
            problems += kn.teacher_title_problems(route, title)
    for route in kn.VIS_SPA_ROUTES:
        if help_census.canonical_route(route) not in by_route:
            problems.append(f"the screen map does not list {route} (one of the 24 walk routes)")
    problems += help_census.problems_with_screen_map(text)
    assert not problems, "\n".join(problems)
