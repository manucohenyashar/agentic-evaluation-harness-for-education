"""TC-UI-90 — Settings, Status, Help and Past tests (`console_visual_test_plan.md` §3.5,
FR-UI-92; T14, #1093).

* **Settings.** Four section tabs (Models, Grading thresholds, Budget, Advanced), each
  marking itself current and scrolling to its own section; every model field shows its
  friendly name with the id line and its Copy button; the Save/Discard bar is absent until a
  field changes, appears then, and Discard restores the served value and hides it; every
  `#setting-<key>` the page draws for an editable setting is kept.
* **Status.** The four health tiles' dots carry the colour of their check's state
  (`tokens.json`), and the subtitle names the context's class and run — never "serves no
  run" while the header shows one (VI-225).
* **Help.** One manual card per manual the manuals read serves, on the `default` width.
* **Past tests.** The table's rows are the past read's runs for the header class; **All
  classes** widens them to every class's runs; there is no second class `select` on the
  page (VI-223).

**Worlds.** `visual_world.serve_vis_world` with `visual_world.projectable_config()` — the
recorded-authoring configuration cannot be projected, so `/api/v1/config` refuses and the
Settings page would only ever show its recovery banner. Past tests needs a second class to
prove "All classes" widens anything, so its arm serves its own world with one more cohort
and its run created through the orchestrator's own `create_run`.

**Oracles.** Every value comes from the console's reads fetched in the same test: the config
projection (labels, values, editable ids), the status and context reads (tile states, class
and run labels), the manuals index, and the past-tests read. The tile states are also worked
out by hand from the state decision table below, and the dots are compared with the token
table. `#setting-grading_model` and its value are hand constants of the dev-ci edge world.

**Written ahead: no** — the Settings/Status/Help/Past-tests rebuild (#1076) is merged.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from urllib.parse import urlsplit

import pytest

from tests.support import spa, visual_census as vc, visual_screens as vs, visual_world as vw

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": 720}
SECTIONS = ("Models", "Grading thresholds", "Budget", "Advanced")
SECTION_IDS = {"Models": "models", "Grading thresholds": "thresholds", "Budget": "budget",
               "Advanced": "advanced"}
#: The model field the Save/Discard arm edits (a model row: friendly name + id line).
EDITED_SETTING = "grading_model"
EDITED_VALUE = "ollama|/models/llama-3.3-70b.gguf@sha256:aaaa|q4"
#: The health dot's colour token per state (`health-dot-<state>` in system-status.css).
STATE_TOKEN = {"success": "success", "warning": "warning", "danger": "danger",
               "info": "info", "neutral": "lineStrong"}
#: `runHealth` in SystemStatus.tsx, transcribed: the run's state → the tile's state.
RUN_HEALTH = {"complete": "success", "results_ready": "success",
              "failed": "danger", "blocked": "danger", "interrupted": "danger",
              "status_unavailable": "danger", "unavailable": "danger",
              "stopped": "warning", "cancelled": "warning", "paused": "warning",
              "pausing": "warning", "pending": "neutral", "queued": "neutral",
              "not_started": "neutral"}
#: Tiles → the checks row whose state each tile summarises.
TILE_TO_CHECK = {"Grading run": "The grading run's state",
                 "Decision model": "A decision model is chosen",
                 "Class records": "Class records are readable",
                 "Published tests": "Published tests are present"}
OTHER_CLASS = "vis-other"
OTHER_RUN = "run-vis-other"
#: The five data cells of a Past-tests row (`DataTable`: Class, Test, Dates, State, Students).
_CELLS_JS = ("els => els.map(e => Array.from(e.cells).slice(0, 5)"
             ".map(c => c.innerText.trim()))")
#: `entityStateLabel`'s run states the two worlds show (SystemStatus/PastTests vocabulary).
STATE_LABEL = {"complete": "Done", "pending": "Waiting", "running": "Running"}


def _short_date(stamp: str | None) -> str:
    """`shortDate` in PastTests.tsx: "9 Dec 2026", or an em dash for a run that never
    started (the console's en-GB `formatDate` with `dateOnly`)."""
    if not stamp:
        return "—"
    from datetime import datetime

    when = datetime.fromisoformat(stamp)
    return f"{when.day} {when.strftime('%b')} {when.year}"


def _expected_cells(run: dict[str, Any], labels: dict[str, str]) -> list[str]:
    """One Past-tests row's five data cells, from the read — the screen's own formatting."""
    dates = (_short_date(run["started_at"]) if run["completed_at"] is None
             else f"{_short_date(run['started_at'])} – {_short_date(run['completed_at'])}")
    return [labels[run["cohort_id"]], run["package_version_id"].split("@")[0], dates,
            STATE_LABEL[run["status"]], str(len(run["students"]))]


@pytest.fixture(scope="module")
def served(tmp_path_factory: Any) -> Iterator[dict[str, Any]]:
    with vw.serve_vis_world(tmp_path_factory.mktemp("vis-settings"),
                            cfg=vw.projectable_config()) as world:
        yield world


def _rgb(name: str) -> str:
    r, g, b = vc.colour_tokens()[name]
    return f"rgb({r}, {g}, {b})"


def test_tc_ui_90_settings(served):
    config = vs.read(served["port"], "/api/v1/config")
    editable = [row for row in config["settings"] if row["editable"]]
    models = [row for row in config["settings"]
              if row["field"].endswith("_model") or row["field"].startswith("judge_seat_")
              or row["field"].startswith("escalation_judge_seat_")]
    assert models and editable, "fixture: the projection serves no model or editable row"

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        assert vs.open_route(page, served["origin"], "/settings") == "Settings"

        # 1. Four section tabs, each current when chosen.
        tabs = page.locator('nav[aria-label="Settings sections"] button')
        assert tabs.all_inner_texts() == list(SECTIONS)
        for label in SECTIONS:
            page.get_by_role("button", name=label, exact=True).click()
            current = page.locator('[aria-current="true"]', has_text=label)
            assert current.count() == 1, f"{label} is not marked current"
            section = page.locator(f"#settings-{SECTION_IDS[label]}")
            assert section.count() == 1 and section.get_attribute("aria-label") == label
            assert section.get_by_role("heading", name=label).count() == 1

        # 2. Each model field: friendly name, its id line, its Copy button.
        for row in models:
            line = page.locator(".settings-row").filter(has_text=row["label"])
            assert line.count() == 1, f"no row for {row['label']!r}"
            shown = row["value"] if row["value"] != "" else "Not set"
            assert line.locator(".settings-id, .settings-read-value").first.inner_text() == \
                shown, (row["field"], line.inner_text())
            assert line.get_by_role("button", name="Copy id").count() == 1, row["field"]
        assert page.locator("#setting-grading_model").input_value() == EDITED_VALUE

        # 3. Save/Discard: absent, then present, then Discard restores and hides.
        assert page.locator(".settings-save-bar").count() == 0, (
            "the Save/Discard bar shows before anything changed")
        field = page.locator(f"#setting-{EDITED_SETTING}")
        field.fill(EDITED_VALUE + " ")
        bar = page.locator(".settings-save-bar")
        assert bar.count() == 1, "the Save/Discard bar did not appear after an edit"
        assert bar.get_by_role("button", name="Save the changes").count() == 1, (
            "the bar has no Save control")
        assert bar.get_by_role("button", name="Discard the changes").count() == 1
        bar.get_by_role("button", name="Discard the changes").click()
        assert field.input_value() == EDITED_VALUE, "Discard did not restore the value"
        assert page.locator(".settings-save-bar").count() == 0, "Discard left the bar up"

        # 4. Every `#setting-<key>` the projection marks editable is kept, once.
        for row in editable:
            assert page.locator(f"#setting-{row['field']}").count() == 1, row["field"]
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_90_status(served):
    world, port = served["world"], served["port"]
    status = vs.read(port, "/api/v1/system-status", run_id=world.run_new)
    context = vs.read(port, "/api/v1/context")
    run = next(entry for entry in context["runs"] if entry["run_id"] == world.run_new)
    class_label = next(cohort["label"] for cohort in context["cohorts"]
                       if cohort["cohort_id"] == run["cohort_id"])
    assert status["run_id"] == world.run_new, "fixture: the status read names no run"

    # The state decision table, by hand, from the read.
    expected = {
        "Grading run": RUN_HEALTH.get(status["run_status"], "info"),
        "Decision model": "success" if status["engine"] == "jev" else "neutral",
        "Class records": "success" if status["cohorts"] > 0 else "warning",
        "Published tests": "success" if status["packages"] > 0 else "warning",
    }
    assert expected == {"Grading run": "success", "Decision model": "neutral",
                        "Class records": "success", "Published tests": "success"}

    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        vs.open_route(page, served["origin"], "/status", run=world.run_new, **{
            "class": run["cohort_id"]})

        # 1. The subtitle names the class and run (VI-225).
        subtitle = page.locator(".page-subtitle").first.inner_text()
        version = run["package_version_id"].split("@")[0]
        assert class_label in subtitle, subtitle
        assert version in subtitle, subtitle
        assert "9 Dec 2026" in subtitle, subtitle
        assert "serves no run" not in subtitle, (
            f"the status says it serves no run while {world.run_new} is shown: {subtitle!r}")

        # 2. The tiles' dots are their check's state's colour (the token table).
        checks = {}
        for row in page.locator('[data-field="status.checks"] tbody tr').all():
            cells = row.locator("td").all()
            checks[cells[1].inner_text().strip()] = cells[0].locator(".health-dot").first
        for tile_label, state in expected.items():
            tile = page.locator(".health-tile").filter(
                has=page.locator(".health-tile-label", has_text=tile_label)).first
            assert tile.count() == 1, tile_label
            dot = tile.locator(".health-dot").first
            assert dot.get_attribute("data-check-state") == state, (tile_label, state)
            assert dot.evaluate("e => getComputedStyle(e).backgroundColor") == \
                _rgb(STATE_TOKEN[state]), (tile_label, state)
            check = checks[TILE_TO_CHECK[tile_label]]
            assert check.get_attribute("data-check-state") == state, (
                f"{tile_label}'s dot disagrees with {TILE_TO_CHECK[tile_label]!r}")
            assert check.evaluate("e => getComputedStyle(e).backgroundColor") == \
                dot.evaluate("e => getComputedStyle(e).backgroundColor")
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_90_help(served):
    manuals = vs.read(served["port"], "/api/v1/manuals")["manuals"]
    assert manuals, "fixture: the manuals read lists nothing"
    with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
        assert vs.open_route(page, served["origin"], "/help") == "Manuals & help"
        assert page.locator("main").get_attribute("data-width") == "default", (
            "Help is not on the default page width")
        cards = page.locator(".manual-card")
        assert cards.count() == len(manuals), cards.count()
        assert page.locator(".manual-title").all_inner_texts() == \
            [manual["title"] for manual in manuals]
        hrefs = [urlsplit(card.get_attribute("href") or "").path for card in cards.all()]
        assert hrefs == [f"/manuals/{manual['manual_id']}" for manual in manuals]
        assert not log.foreign_requests(), log.foreign_requests()


def test_tc_ui_90_past_tests(tmp_path):
    from aeh.conf import CohortRef, resolve_run_config
    from aeh.orch import Orchestrator
    from aeh.orch.cohorts import RosterEntry, create_cohort
    from tests.support.conf_builders import edge_cfg

    with vw.serve_vis_world(tmp_path / "past") as served:
        world, store = served["world"], served["store"]
        create_cohort(store, OTHER_CLASS, "synthetic",
                      [RosterEntry(full_name="Ruth Vance", student_ref="vis-ruth")],
                      created_at="2026-11-01T09:00:00+00:00")
        resolved = resolve_run_config(edge_cfg(), CohortRef(cohort_id=OTHER_CLASS,
                                                            consent_class="synthetic"))
        Orchestrator(store, clock=lambda: "2026-11-02T18:00:00+00:00").create_run(
            OTHER_CLASS, world.package_version_id, resolved, run_id=OTHER_RUN)

        past = vs.read(served["port"], "/api/v1/past-tests")
        context = vs.read(served["port"], "/api/v1/context")
        labels = {cohort["cohort_id"]: cohort["label"] for cohort in context["cohorts"]}
        mine = [run for run in past["runs"] if run["cohort_id"] == vw.COHORT_ID]
        every = past["runs"]
        assert len(mine) == 2 and len(every) == 3, "fixture: the past read's runs"

        with spa.spa_page(served["origin"], viewport=VIEWPORT) as (page, log):
            vs.open_route(page, served["origin"], "/past", **{"class": vw.COHORT_ID})

            # 1. No second class select anywhere on the page (VI-223).
            assert page.locator("main select").count() == 0, "Past tests carries a class select"

            # 2. The rows are the read's runs for the header class.
            rows = page.locator("table.data-table tbody tr")
            assert rows.count() == len(mine), page.locator("main").inner_text()[:400]
            shown = rows.evaluate_all(_CELLS_JS)
            for run, cells in zip(mine, shown):
                assert cells == _expected_cells(run, labels), (cells, run["run_id"])
            assert not any(cells[0] == labels[OTHER_CLASS] for cells in shown), (
                "the header class's table shows another class's run")

            # 3. "All classes" widens the rows to every class's runs.
            widen = page.get_by_role("button", name="All classes")
            assert widen.get_attribute("aria-pressed") == "false"
            widen.click()
            assert widen.get_attribute("aria-pressed") == "true"
            assert rows.count() == len(every), rows.count()
            widened = rows.evaluate_all(_CELLS_JS)
            assert widened == [_expected_cells(run, labels) for run in every], widened
            assert any(cells[0] == labels[OTHER_CLASS] for cells in widened)
            assert page.locator("main .past-scope").inner_text() == "Showing every class."
            assert not log.foreign_requests(), log.foreign_requests()
