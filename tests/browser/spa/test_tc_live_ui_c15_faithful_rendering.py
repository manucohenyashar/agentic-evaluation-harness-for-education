"""`TC-LIVE-UI-C-15` / CT-UI-15 — the UI renders the served read model, not a guess
(FR-UI-58/59/60).

Test plan §4.8.1.4's clause row: *"J/D/R browser consumes exact known sections, fallback, and
status/revision; wrong or late data visibly refused. Red if presentation guesses absent
structure or reports ready/running from stale state."* Rung 3 (the packaged SPA over a real
loopback console and store), P1.

Three arms, one served ENG7 world:

* **J — the log projection (FR-UI-58).** The AI-calls tab renders the served display's
  named sections ("Question sent to Jev" / "Jev's answer"), the explicitly labelled
  **Copy JSON** with its student-work warning, and "(not recorded)" for an absent reply.
* **D — the authoring preview (FR-UI-59).** A previewed PDF renders its semantic blocks
  *and* the separate source-layout view; the view's absence on main is the failure #1006
  fixes (its unavailable-page fallback belongs to the same surface).
* **R — the run truth (FR-UI-60).** A run the store holds as `running` with no live
  owner is named "Interrupted" on Monitor and Jobs — never a stale Running badge — and
  offers the shared Cancel/Delete controls with their differing consequences. #1007 ships
  this.

**Written ahead of implementation: yes, in part.** FR-UI-58 (#1005) landed as `22dcbd78`,
but FR-UI-59 (#1006, unmerged PR #1026) and FR-UI-60 (#1007, open) are not on main. The J
arm passes today; the D and R arms fail for their missing surfaces, which is the expected
red. The `writtenahead` marker keeps the case outside the fast tier and its
`WRITTEN_AHEAD_BLOCKERS` entry (keyed on both stories' bundle surfaces) fires only when
both have landed — never weakening the oracle to manufacture green.

Isolation: `clarity_browser.serve_eng7_world` (the ENG7 Jev-final seed, its journal, and
the recorded authoring configuration) behind one loopback console; zero egress.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from tests.support import clarity_browser, console_redesign_world as crw, spa

pytestmark = [pytest.mark.browser, pytest.mark.integration, pytest.mark.writtenahead]

VIEWPORT = {"width": 1280, "height": 720}

#: The Jev request/response the journal carries: enough known fields for the display's own
#: section grammar, with a multiline body and a literal pair that must survive verbatim.
JEV_REQUEST = {
    "state": "grading",
    "submission": "first line\nsecond line",
    "questions": {
        "band": {"type": "score", "instructions": "Choose the band the answer earns.",
                 "criteria": ["none", "limited", "adequate", "full"]},
        "evidence_sufficient": {"type": "noul",
                                "instructions": "Is the evidence sufficient?"},
    },
}
JEV_RESPONSE = {
    "band": {"score": 2.0, "probabilities": [0.02, 0.03, 0.04, 0.91],
             "confidence": 0.91, "confidence_source": "reported"},
    "evidence_sufficient": {"p_true": 0.95, "confidence": 0.93,
                            "confidence_source": "reported"},
}


def _wait(page: Any, predicate, what: str, timeout: float = 45.0) -> None:
    """Poll a page fact, pumping Playwright's event loop."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(f"TC-LIVE-UI-C-15: gave up waiting for {what}")
        page.wait_for_timeout(100)


def _call_record(kind: str, seed: Any, submission_id: str, criterion_id: str, *,
                 request: Any, response: Any, at: str) -> Any:
    """One journal record through the journal's own constructor — the fields the read
    serves, named for the seed's own ids (the TC-UI-34 helper's shape)."""
    from aeh.prov.journal import CallRecord

    return CallRecord(
        call_id=f"call-c15-{seed.run_id}-{criterion_id}-{kind}".replace(" ", "-"),
        attempt=1, at=at, kind=kind, cohort_id=seed.cohort_id, run_id=seed.run_id,
        work_id=f"wu-c15-{criterion_id}-{kind}", submission_id=submission_id,
        criterion_id=criterion_id, package_id=seed.package_id,
        model="jev-wire-model@recorded", resolved_build="jev-wire-model@recorded",
        request=request, response=response, outcome="ok", error=None,
        tokens_in=120, tokens_out=40, latency_ms=900, cost="0.0007")


def _write_journal(data_dir: Path, seed: Any) -> None:
    """One Jev decision and one judge call with no recorded reply (the fallback arm)."""
    from aeh.prov.journal import JsonlCallJournal

    submission_id = seed.submissions[tuple(seed.submissions)[0]]
    sink = JsonlCallJournal(data_dir)
    sink.append(_call_record(
        "jev_decision", seed, submission_id, "C2", request=JEV_REQUEST,
        response=JEV_RESPONSE, at="2026-10-22T10:00:00+00:00"))
    sink.append(_call_record(
        "ai_judge", seed, submission_id, "C2",
        request=[["instructions", "Mark this answer's band."],
                 ["question", "Why does Tomas keep the lamp burning?"]],
        response=None, at="2026-10-22T10:00:02+00:00"))


def _expanded_logs_text(page: Any) -> str:
    rows = page.locator("li.ai-call-row")
    for index in range(rows.count()):
        rows.nth(index).locator("summary").click()
    page.wait_for_timeout(500)
    return page.locator("main").inner_text()


def test_tc_live_ui_c15_the_browser_renders_the_served_truth(tmp_path, monkeypatch):
    root = tmp_path / "c15"
    with clarity_browser.serve_eng7_world(root, None, monkeypatch, draft_job=False) as box:
        origin = box["origin"]
        seed = box["world"].synthetic
        store = box["store"]
        _write_journal(root / "data", seed)
        # The store's run row still says `running` (a stale badge), while the durable
        # lifecycle says `interrupted` with no live owner: the state FR-UI-60 requires the
        # console to project as **Interrupted**, never as the row's stale Running.
        with store.cohort(seed.cohort_id).transaction() as tx:
            tx.execute("UPDATE run SET status = 'running' WHERE run_id = :r",
                       r=seed.run_id)
            tx.execute(
                "INSERT OR REPLACE INTO run_lifecycle "
                "(run_id, revision, state, phase, config_digest, generation, state_entered_at) "
                "VALUES (:r, 3, 'interrupted', 'scoring', 'c15-config', 1, "
                "'2026-10-22T10:00:00+00:00')",
                r=seed.run_id)

        with spa.spa_page(origin, viewport=VIEWPORT) as (page, log):
            problems: list[str] = []

            # --- J: the log projection's named sections, fallback and Copy JSON -------------
            page.goto(origin + f"/#/logs?run={seed.run_id}&tab=ai-calls")
            spa.wait_for_screen(page)
            _wait(page, lambda: page.locator("li.ai-call-row").count() > 0,
                  "the AI-calls rows")
            logs_text = _expanded_logs_text(page)
            for phrase, what in (
                ("Question sent to Jev", "the Jev request panel"),
                ("Jev's answer", "the Jev answer panel"),
                ("(not recorded)", "the absent-reply fallback"),
                ("Copy JSON", "the explicitly labelled JSON copy"),
                ("Copy JSON takes the complete recorded call, which may contain the "
                 "student's work.", "the Copy JSON student-work warning"),
            ):
                if phrase not in logs_text:
                    problems.append(f"J: {what} is missing from the log view")
            if "— accepted" in logs_text:
                problems.append("J: the log claims an accepted verdict the record does not hold")

            # --- D: semantic blocks and the separate source-layout view --------------------
            page.goto(origin + "/#/package/author")
            spa.wait_for_screen(page)
            pdfs = sorted(crw.af("AF-02").glob("*.pdf"))
            if not pdfs:
                raise AssertionError("TC-LIVE-UI-C-15: the AF-02 fixture has no PDF")
            page.locator('input[aria-label="Choose files to upload"]').set_input_files(
                str(pdfs[0]))
            page.get_by_role("button", name="Show what we understood").click()
            _wait(page, lambda: page.locator(
                "section[aria-label='What we understood'] .preview-file").count() > 0,
                "the authoring preview")
            preview_text = page.locator(
                "section[aria-label='What we understood']").inner_text()
            if "The file's own pages" not in preview_text:
                problems.append(
                    "D: the preview offers no separate source-layout view "
                    "(\"The file's own pages\"); the semantic read-back alone flattens the "
                    "source reference (FR-UI-59, #1006)")
            if not page.locator(".preview-blocks").count():
                problems.append("D: the preview renders no semantic blocks")
            elif "MARKING MEMO" not in preview_text:
                problems.append(
                    "D: the preview blocks do not carry the document's known content "
                    "(AF-02's marking memo), so the structure could be guessed")

            # --- R: the same actionable run truth on Monitor and Jobs ---------------------
            page.goto(origin + f"/#/monitor?run={seed.run_id}")
            spa.wait_for_screen(page)
            monitor_text = spa.main_text(page)
            if "Interrupted" not in monitor_text:
                problems.append(
                    "R: Monitor does not name the interrupted run state (FR-UI-60, #1007); "
                    "it reads: " + monitor_text[:300].replace("\n", " "))
            if "— Running" in monitor_text:
                problems.append(
                    "R: Monitor still shows the stale Running badge for the interrupted run")
            page.goto(origin + f"/#/jobs?run={seed.run_id}")
            spa.wait_for_screen(page)
            jobs_text = spa.main_text(page)
            if "Interrupted" not in jobs_text:
                problems.append(
                    "R: Jobs does not name the interrupted run state (FR-UI-60, #1007); "
                    "it reads: " + jobs_text[:300].replace("\n", " "))
            # Scope the state and its controls to the run's own row: the world has a second,
            # pending run, and a Cancel/Delete on that row must not satisfy the check.
            run_row = page.locator("tr.job-row").filter(has_text="Interrupted")
            if run_row.count() == 0:
                problems.append("R: no Jobs row names the interrupted run state")
            else:
                row_text = run_row.first.inner_text()
                if "Running" in row_text:
                    problems.append(
                        "R: the interrupted run's Jobs row still reads Running")
                row_buttons = run_row.first.get_by_role("button")
                names = [row_buttons.nth(i).inner_text().strip()
                         for i in range(row_buttons.count())]
                if "Cancel" not in names or "Delete" not in names:
                    problems.append(
                        "R: the interrupted run's row offers no Cancel and Delete controls "
                        f"with their differing consequences (FR-UI-60); its buttons are {names!r}")

            problems += [f"an uncaught page error: {error!r}" for error in log.page_errors]
            problems += [f"a request left the console's origin: {url}"
                         for url in log.foreign_requests()]
            assert not problems, "\n\n".join(problems)
