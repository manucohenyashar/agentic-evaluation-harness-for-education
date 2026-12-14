"""T1 (#1080), the artifact half of TC-UI-98, TC-UI-113 and TC-UI-114
(`console_visual_test_plan.md` §3.7, §3.11; delta §4, §5.1, §5.3, §5.4).

The browser cases (`tests/browser/spa/test_tc_ui_98_113_114_vis_censuses.py`) are written
ahead of the screen stories and stay red until the rebuilt screens land. What can be proven
today, and is proven here, is that their **inputs are right**:

* **The VIS world** (`tests/support/visual_world.py`, plan §2.4) seeds every case the plan
  lists, with the stored values equal to the hand-written constants the browser oracle uses
  (TC-UI-113's fixture half). Each band constant is checked against ADR-69's rule written out
  here, independently of the world module, so a mistyped constant cannot agree with itself.
* **The inventories** (`tests/support/visual_census.py`) transcribe the delta: every §4 row has
  exactly one hook, every §5.1 route and kept name has an entry, §5.3's not-built controls
  are refused (TC-UI-98's inventory data, TC-UI-114's hook list).
* **Each census can fail.** Hand-made inputs with one control unlisted, one entry missing, one
  not-built control shown, one hook doubled or a width undeclared are each reported; a clean
  input is not.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from tests.support import visual_census as vc
from tests.support import visual_world as vw

# --- the VIS world -----------------------------------------------------------------------------


def _adr69(confidence: float | None, model: str, *, jev_gate: float | None = None) -> str | None:
    """ADR-69, written out independently of the world module (the oracle for its constants)."""
    if confidence is None:
        return None
    threshold = jev_gate if jev_gate is not None else (0.90 if model == "holistic" else 0.80)
    if confidence >= threshold:
        return "high"
    if confidence < 0.60:
        return "low"
    return "medium"


@pytest.fixture(scope="module")
def seeded(tmp_path_factory: Any) -> Any:
    from aeh.store import open_store

    store = open_store(tmp_path_factory.mktemp("vis-world") / "data")
    world = vw.seed_vis_world(store)
    yield store, world
    store.close()


def test_vis_world_has_five_students_and_one_without_a_paper(seeded):
    store, world = seeded
    roster = store.cohort(vw.COHORT_ID).query(
        "SELECT full_name FROM roster ORDER BY full_name")
    assert sorted(r["full_name"] for r in roster) == sorted(vw.ROSTER)
    papered = {str(r["student_ref"]) for r in store.cohort(vw.COHORT_ID).query(
        "SELECT student_ref FROM submission")}
    assert papered == {vw.ref_of(name) for name in vw.PAPERED}
    assert vw.ref_of(vw.NO_PAPER) not in papered


def test_vis_world_stores_every_planned_cell_exactly(seeded):
    """Every rA2 cell's level, confidence and routing equal the hand constants."""
    store, _world = seeded
    rows = vw.score_rows(store, vw.RUN_NEW)
    assert set(rows) == set(vw.CELLS), "the world seeds one cell per student × line"
    problems = []
    for key, row in rows.items():
        if row["band"] != vw.EXPECTED_LEVELS[key]:
            problems.append(f"{key}: level {row['band']!r} != {vw.EXPECTED_LEVELS[key]!r}")
        if row["routing"] != vw.EXPECTED_ROUTING[key]:
            problems.append(f"{key}: routing {row['routing']!r} != {vw.EXPECTED_ROUTING[key]!r}")
        if key in vw.EXPECTED_CONFIDENCE:
            expected = vw.EXPECTED_CONFIDENCE[key]
            stored = row["confidence"]
            if (expected is None) != (stored is None) or (
                    expected is not None and abs(float(stored) - expected) > 1e-12):
                problems.append(f"{key}: confidence {stored!r} != {expected!r}")
    assert not problems, "\n".join(problems)


def test_vis_world_band_constants_follow_adr_69(seeded):
    """Each EXPECTED_BANDS constant is what ADR-69 gives the stored figure — checked with the
    rule written out above, so a constant and the code under test cannot be wrong together."""
    store, _world = seeded
    rows = vw.score_rows(store, vw.RUN_NEW)
    for key, expected in vw.EXPECTED_BANDS.items():
        if key == vw.PROVISIONAL_CELL:
            continue  # one grader's word: its figure is aggregate's own, checked by the read
        _name, line = key
        gate = vw.JEV_GATE if vw.CELLS[key].kind == "jev_final" else None
        stored = rows[key]["confidence"]
        assert _adr69(None if stored is None else float(stored), vw.SCORING_MODEL[line],
                      jev_gate=gate) == expected, key


def test_vis_world_covers_every_section_2_4_case(seeded):
    """Plan §2.4's checklist, item by item."""
    store, _world = seeded
    rows = vw.score_rows(store, vw.RUN_NEW)
    # The band boundaries, each exactly once, on the right kind of line.
    boundaries = {(round(float(r["confidence"]), 4), vw.SCORING_MODEL[k[1]])
                  for k, r in rows.items()
                  if r["confidence"] is not None and vw.CELLS[k].kind.startswith("boundary")}
    assert boundaries == {(0.80, "atomic"), (0.7999, "atomic"), (0.89, "holistic"),
                          (0.90, "holistic"), (0.5999, "atomic"), (0.60, "atomic")}
    assert [k for k, r in rows.items() if r["confidence"] is None] == [
        (vw.JONAS, "C_Q1_aspect2")], "exactly one cell with no confidence"
    # One Jev-final cell at gate 0.91, settled by the decision engine.
    jev = rows[(vw.INES, "C_Q1_aspect1")]
    assert (jev["state"], jev["routing"], float(jev["confidence"])) == ("final", "auto", 0.91)
    # The 2-of-3 disagreement: votes and confidences as the mockups' Amara case.
    votes = store.cohort(vw.COHORT_ID).query(
        "SELECT v.band, v.self_confidence FROM verdict v JOIN work_unit w ON w.work_id = "
        "v.work_id WHERE w.run_id = :r AND w.submission_id = :s AND w.criterion_id = 'C_Q3' "
        "ORDER BY v.judge_id", r=vw.RUN_NEW, s=vw.submission_of(vw.AMARA))
    assert [(v["band"], round(100 * v["self_confidence"])) for v in votes] == list(zip(
        vw.AMARA_CASE["grader_levels"], vw.AMARA_CASE["grader_confidence_pct"]))
    assert round(100 * rows[(vw.AMARA, "C_Q3")]["confidence"]) == \
        vw.AMARA_CASE["final_confidence_pct"]
    # One quote carrying the reader's unresolved-word markup.
    quotes = [str(r["cited_spans"]) for r in store.cohort(vw.COHORT_ID).query(
        "SELECT cited_spans FROM verdict")]
    assert sum("<unresolved>" in q for q in quotes) == 3, "one panel, three graders quoting it"
    # One provisional cell (one grader's word).
    assert rows[vw.PROVISIONAL_CELL]["state"] == "provisional_unreviewed"


def test_vis_world_totals_ranges_and_grade_names(seeded):
    """The roll-up M-GRADE stores equals the hand totals; the provisional ranges are the two
    that reach the pass line; the grade words are the package's own."""
    store, _world = seeded
    by_ref = {vw.submission_of(n): n for n in vw.PAPERED}
    grades = {(r["run_id"], by_ref[str(r["submission_id"])]): r
              for r in store.cohort(vw.COHORT_ID).query(
                  "SELECT * FROM submission_grade WHERE is_current = 1")}
    assert vw.expected_points(vw.EXPECTED_LEVELS) == vw.EXPECTED_TOTALS_BEFORE_REVIEW
    for name in vw.PAPERED:
        new = grades[(vw.RUN_NEW, name)]
        assert int(new["total"]) == vw.EXPECTED_TOTALS_BEFORE_REVIEW[name], name
        assert new["grade"] in vw.GRADE_NAMES
        assert int(grades[(vw.RUN_OLD, name)]["total"]) == vw.EXPECTED_OLD_TOTALS[name], name
        if name in vw.EXPECTED_PROVISIONAL_RANGE:
            assert (int(new["score_low"]), int(new["score_high"])) == \
                vw.EXPECTED_PROVISIONAL_RANGE[name], name
        else:
            assert new["score_low"] is None, f"{name}: a range that never reaches the pass line"
    # Two runs whose totals all differ, so a stale-run leak is visible.
    assert all(vw.EXPECTED_OLD_TOTALS[n] != vw.EXPECTED_TOTALS_BEFORE_REVIEW[n]
               for n in vw.PAPERED)


def test_vis_world_seed_is_deterministic(tmp_path):
    """Two seeds store the same rows (ids and stamps are constants)."""
    from aeh.store import open_store

    snapshots = []
    for leg in ("a", "b"):
        store = open_store(tmp_path / leg)
        try:
            vw.seed_vis_world(store, grades=False)
            rows = vw.score_rows(store, vw.RUN_NEW)
            snapshots.append({k: (r["band"], r["confidence"], r["routing"])
                              for k, r in rows.items()})
        finally:
            store.close()
    assert snapshots[0] == snapshots[1]


# --- the inventories against the delta --------------------------------------------------------


def test_routes_are_the_24_of_adr_68():
    assert len(vc.ROUTES) == 24 and len(set(vc.ROUTES)) == 24
    from tests.support.redesign_vocabulary import SPA_WALK_ROUTES

    assert set(SPA_WALK_ROUTES) <= set(vc.ROUTES), "the new walk keeps every existing route"
    assert {"/results/questions", "/past"} <= set(vc.ROUTES)
    assert len(vc.route_widths()) == 24 * len(vc.WIDTHS)


def test_field_inventory_transcribes_delta_section_4():
    """Every §4 row has exactly one FIELDS entry, in order, with its own hook on a real route."""
    assert [(f.view, f.value) for f in vc.FIELDS] == vc.delta_field_rows()
    hooks = [f.hook for f in vc.FIELDS]
    assert len(hooks) == len(set(hooks)), "two §4 rows share a hook"
    for row in vc.FIELDS:
        assert re.fullmatch(r"[a-z]+\.[a-z_]+", row.hook), row.hook
        assert row.route in vc.ROUTES, f"{row.hook}: {row.route} is not a walk route"


def test_action_inventory_covers_every_route_and_kept_name_of_section_5_1():
    routes = set(vc.delta_routes())
    assert routes == {a.route for a in vc.ACTIONS}, (
        "the inventory and delta §5.1 list different routes")
    assert routes - {"*"} == set(vc.ROUTES), "§5.1 must name every walk route"
    missing = []
    for route, name in vc.kept_names():
        bare = re.sub(r"\s+", " ", name).strip()
        if not any(a.kept and a.route == route and re.fullmatch(a.name, bare, re.IGNORECASE)
                   for a in vc.ACTIONS):
            missing.append(f"{route}: {bare}")
    assert not missing, "kept names with no kept inventory entry:\n  " + "\n  ".join(missing)


def test_every_action_state_is_a_named_world_state():
    """An entry's `when` names a state the census knows how to show; a typo would make the
    entry required nowhere."""
    assert {a.when for a in vc.ACTIONS} - {None} <= vc.STATES


def test_action_inventory_refuses_the_not_built_controls():
    """§5.3's list: none may match an inventory entry, and the census refuses each shown."""
    shown = [vc.Control("/results/questions", "button", "Mark Q3 as checked"),
             vc.Control("/logs", "button", "+ Save this search"),
             vc.Control("/logs", "button", "Export results"),
             vc.Control("/past", "button", "Export summary (Excel)"),
             vc.Control("/package/view", "button", "Edit as version 2")]
    report = vc.action_census(shown, walked=[])
    assert [c.name for c in report.not_built] == [c.name for c in shown]


def test_token_table_reads_every_category():
    table = vc.token_table()
    assert {"color", "fontSize", "space", "radius", "shadow"} <= set(table)
    colours = vc.colour_tokens(table)
    assert colours and all(len(rgb) == 3 for rgb in colours.values())
    assert vc.hex_to_rgb("#0f766e") == (15, 118, 110)
    with pytest.raises(ValueError):
        vc.hex_to_rgb("teal")


# --- each census can fail ----------------------------------------------------------------------


def _every_entry_satisfied(route: str) -> list[vc.Control]:
    """One control per always-shown entry of `route` and the shell, named by an example the
    entry's pattern accepts — a clean page."""
    examples = {
        r"Daymark( home)?|Home": "Daymark", r"Class.*": "Class vis-eng7",
        r"Test.*": "Test ENG7-READ-01", r"(Grading )?run.*": "Grading run 9 Dec",
        r"Help": "Help", r"Close": "Close", r"More( options)?|⋯": "More",
        r"Settings|System status|Logs|About": "Settings", r"Operations": "Operations",
        r"Check again": "Check again", r"Copy for support": "Copy for support",
        r"Stage \d: .+": "Stage 1: Create the class",
    }
    out = []
    for entry in vc.ACTIONS:
        if entry.when is not None or entry.route not in ("*", route):
            continue
        name = examples.get(entry.name)
        if name is None and entry.name.startswith("Home|Set up a class"):
            name = "Results"
        if name is None:
            continue
        out.append(vc.Control(route, sorted(entry.roles)[0], name))
    return out


def test_action_census_passes_a_clean_page_and_reports_an_unlisted_control():
    clean = _every_entry_satisfied("/status")
    report = vc.action_census(clean, walked=["/status"])
    assert report.clean, report.describe()
    stray = vc.Control("/status", "button", "Reboot the server")
    report = vc.action_census([*clean, stray], walked=["/status"])
    assert report.unlisted == [stray] and not report.missing


def test_action_census_reports_an_entry_missing_from_its_route():
    clean = [c for c in _every_entry_satisfied("/status") if c.name != "Check again"]
    report = vc.action_census(clean, walked=["/status"])
    assert [a.name for a in report.missing] == ["Check again"]


def test_action_census_holds_a_state_entry_only_when_that_state_was_shown():
    clean = _every_entry_satisfied("/monitor")
    resume = next(a for a in vc.ACTIONS if a.route == "/monitor" and a.name == "Resume")
    assert resume not in vc.action_census(clean, walked=["/monitor"]).missing
    report = vc.action_census(clean, walked=["/monitor"], states=("vis", "paused_run"))
    assert resume in report.missing


def test_action_census_matches_role_as_well_as_name():
    """A link where the inventory names a button is unlisted (an F control as a bare button
    is fine, a navigation shown as a button is not)."""
    report = vc.action_census([vc.Control("/status", "link", "Check again")], walked=[])
    assert len(report.unlisted) == 1


def test_hook_census_passes_a_clean_route_and_reports_each_failure():
    row = next(f for f in vc.FIELDS if f.route == "/status")
    clean = vc.HookSnapshot("/status", {row.hook: 1}, "default")
    assert vc.hook_census([clean]) == []
    doubled = vc.HookSnapshot("/status", {row.hook: 2}, "default")
    absent = vc.HookSnapshot("/status", {}, "default")
    no_width = vc.HookSnapshot("/status", {row.hook: 1}, None)
    unnumbered = vc.HookSnapshot("/status", {row.hook: 1}, "default", grader_levels=3,
                                 graders_numbered=2)
    for snap, needle in ((doubled, "2 times"), (absent, "0 times"), (no_width, "data-width"),
                         (unnumbered, "carry data-grader")):
        problems = vc.hook_census([snap])
        assert len(problems) == 1 and needle in problems[0], (snap, problems)


def test_hook_census_compares_level_counts_with_the_source_reads():
    route = "/results/students/{submission_id}"
    row = next(f for f in vc.FIELDS if f.route == route)
    snap = vc.HookSnapshot(route, {row.hook: 1}, "wide", grader_levels=11, graders_numbered=11,
                           final_levels=4)
    assert vc.hook_census([snap], expected_graders={route: 10}, expected_finals={route: 4})
    assert not vc.hook_census([snap], expected_graders={route: 11},
                              expected_finals={route: 4})
