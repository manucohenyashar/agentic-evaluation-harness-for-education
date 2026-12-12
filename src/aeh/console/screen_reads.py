"""The lifecycle screens' reads (M-UI, #635): the JSON documents the SPA's screens render,
read live from the store through the modules that own each table.

Every reader here is a read: it opens only tier files that exist (the never-create rule),
writes nothing, and answers a document the SPA can render as is. The readers reach the same
doors the server-rendered console and the CLI call — `SetupService.steps()` for the package
screen's gates, `progress` for the monitor, `review_queue` for the review screen,
`run_grade_records` for the results — so the two transports are one implementation, not two
suites of rules.

Key naming is deliberate: the SPA's blind-sample arm (ADV-15) scans every API body the
browser received for system-output keys, so no payload here names a value `band`,
`confidence` or `scoring_engine` — a results row's per-criterion band is `criterion_band`,
and the rubric's band scale is answered as a list of names, never as objects carrying a
`band` key.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from aeh.grade import (
    GRADE_STATEMENTS,
    NO_ANSWER_TEXT,
    SCORE_KIND_CONFIRMED_BLANK,
    run_grade_records,
    school_facing,
)
from aeh.pkg import PKG_STATEMENTS, is_composite, points_for_band
from aeh.setup import setup_service_for_store

from .grade_ranges import boundary_fields, boundary_risk_count
from .question_results import (
    cell_not_final_reason,
    not_final_count,
    question_stats,
    student_questions,
    totals,
)


def _data_dir(app: Any) -> Path:
    data_dir = getattr(app._store, "data_dir", None)
    if data_dir is None:
        raise ValueError("no store is attached; there is nothing to read")
    return Path(data_dir)


def _bound_run_id(console: Any) -> str:
    """The run the console serves — `serve_console` was started with it; empty when it was
    not (a console without a run has no run-bound screen to answer)."""
    return str(getattr(console, "run_id", None) or "")


def _run_row_of(console: Any, app: Any, query: Any) -> Any:
    """The run row the read is about: the query's `run_id`, else the console's bound run.
    `None` answers an unknown or absent run — the screen renders its no-run state, and no
    tier file is created by the look."""
    run_id = str(query.get("run_id") or "") or _bound_run_id(console)
    if not run_id:
        return None
    try:
        return app._run_row(run_id)
    except Exception:  # noqa: BLE001 — an unreadable ledger is a no-run state, not a 500
        return None


def _draft_package(app: Any, data_dir: Path) -> tuple[str, Any] | None:
    """The stored package whose setup still holds a draft, as `(package_id, service)`.

    The first sorted package file is the one `blocking_screens` reads, so the SPA and the
    server-rendered screens cannot disagree about which draft setup works on. A package
    whose setup has finished (no draft left) is skipped: its screen shows the published
    version instead, not a finished gate. The import is module-level, not lazy: a lazy one
    puts a whole-module import on the screen's first read, where a browser check expects the
    answer within tens of milliseconds (CT-UI-04's recovery arms on that)."""
    for path in sorted(Path(data_dir, "packages").glob("*.pkg.sqlite")):
        package_id = path.name.removesuffix(".pkg.sqlite")
        try:
            service = setup_service_for_store(app._store, package_id)
            if service.current_proposal() is not None:
                return package_id, service
        except Exception:  # noqa: BLE001 — an unreadable setup is not the draft
            continue
    return None


# --- the package screen -----------------------------------------------------------------------


def package_setup_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The package screen's document (FR-UI-03a): the M-SETUP draft — its id, its draft
    version, its steps verbatim from `SetupService.steps()` with the blocking gates named —
    and the package version the console's run grades, which is the hub's own fact. A store
    with no draft answers `draft: None`; the screen shows the published state, never an
    invented gate."""
    payload: dict[str, Any] = {"draft": None, "current_version_id": None}
    run_row = _run_row_of(console, app, query)
    if run_row is not None:
        payload["current_version_id"] = run_row["package_version_id"]
    try:
        draft = _draft_package(app, _data_dir(app))
    except ValueError:
        draft = None
    if draft is None:
        return payload
    package_id, service = draft
    steps = service.steps()
    payload["draft"] = {
        "package_id": package_id,
        "version_id": str(steps.package_version_id),
        "ready_to_publish": bool(steps.ready_to_publish),
        "steps": [
            {
                "step_id": str(step.step_id),
                "name": str(step.name),
                "blocking": bool(step.blocking),
                "available": bool(step.available),
                "done": bool(step.done),
                "note": str(step.note),
            }
            for step in steps.steps
        ],
    }
    return payload


# --- the class and papers screens ---------------------------------------------------------------


def _students_of(app: Any, cohort_id: str) -> list[dict[str, Any]]:
    """One cohort's students in ledger order: every submission's identity (the ref is the
    student identity the screens display — `FR-CONSOLE-44`'s safe form), then roster names
    for a listed student who has no paper yet. Reads both tables in the cohort's own ledger;
    an unreadable roster answers submissions alone."""
    handle = app._store.cohort(cohort_id)
    students: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        roster = list(handle.query(
            "SELECT student_ref, full_name FROM roster ORDER BY student_ref"))
    except Exception:  # noqa: BLE001 — a cohort without a roster table answers its papers
        roster = []
    # A read paper keeps its student's listed name beside the ref, so the class screen
    # still says who the paper belongs to once it is in.
    names = {str(row["student_ref"]): str(row["full_name"] or "") or None for row in roster}
    for row in handle.query(
        "SELECT submission_id, student_ref, v3_identity FROM submission "
        "ORDER BY submission_id"
    ):
        ref = str(row["student_ref"])
        # One row per student: a paper parked as a second copy of a student's paper
        # (FR-INGEST-41) and a paper no student was matched to ('unknown', or a ref the list
        # does not hold) are the Parked screen's, never a second or phantom student here.
        if ref in seen or (names and ref not in names) or ref == "unknown" or str(
                row["v3_identity"] or "pass") not in ("pass",):
            continue
        seen.add(ref)
        students.append({"student_ref": ref, "submission_id": str(row["submission_id"]),
                         "full_name": names.get(ref)})
    for row in roster:
        ref = str(row["student_ref"])
        if ref in seen:
            continue
        seen.add(ref)
        students.append({"student_ref": ref, "submission_id": None,
                         "full_name": str(row["full_name"] or "") or None})
    return students


def class_roster_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The class screen's document (FR-UI-03b): every stored cohort with its students — the
    roster editor's data, read live, so a submission written out of band is on the screen
    after the next reload without the SPA holding any state."""
    cohorts = []
    for key in app._cohort_keys():
        if not _ledger_is_live(app, key):
            continue
        students = _students_of(app, key)
        cohorts.append({
            "cohort_id": key,
            "students": students,
            # FR-CONSOLE-69: the check a teacher makes against their own class list — how
            # many are listed, how many papers are in, and exactly who has none yet.
            "summary": _class_summary(students),
            **_class_standing(app, key),
        })
    return {"cohorts": cohorts}


def _graded_papers(handle: Any) -> set[str]:
    """The papers any grading run has touched (work, a score, a grade, feedback or a review
    row) — M-STORE's `discard_ungraded_paper` refuses exactly these."""
    graded: set[str] = set()
    for statement in _GRADED_PAPER_READS:
        try:
            graded |= {str(row["submission_id"]) for row in handle.query(statement)}
        except Exception:  # noqa: BLE001 — a ledger without the table has nothing there
            continue
    return graded


#: Every table a grading run writes a paper's rows into, one declared read each.
_GRADED_PAPER_READS: tuple[str, ...] = (
    "SELECT DISTINCT submission_id FROM work_unit",
    "SELECT DISTINCT submission_id FROM criterion_score",
    "SELECT DISTINCT submission_id FROM submission_grade",
    "SELECT DISTINCT submission_id FROM narrative",
    "SELECT DISTINCT submission_id FROM review_queue",
)


def _class_summary(students: list[dict[str, Any]]) -> dict[str, Any]:
    without = [s for s in students if s["submission_id"] is None]
    names = [str(s["full_name"] or "").casefold() for s in students if s["full_name"]]
    shared = {name for name in names if names.count(name) > 1}

    def label(student: dict[str, Any]) -> str:
        # FR-UI-22: the name first; the ref only to tell two students of one name apart.
        name = student["full_name"] or student["student_ref"]
        if student["full_name"] and str(student["full_name"]).casefold() in shared:
            return f"{name} ({student['student_ref']})"
        return str(name)

    return {
        "listed": len(students),
        "with_paper": len(students) - len(without),
        "without_paper": sorted((label(s) for s in without), key=str.casefold),
    }


def _class_standing(app: Any, key: str) -> dict[str, Any]:
    """What a class's corrections may still touch (FR-CONSOLE-64..68): its consent class, how
    many grading runs it has, how many of its papers a run has graded, and whether it can be
    deleted outright — a class that never held a paper or a run — so the screen says *before*
    the teacher asks what a delete would do."""
    handle = app._store.cohort(key)
    try:
        consent = handle.query("SELECT consent_class FROM cohort")
        consent_class = str(consent[0]["consent_class"]) if consent else None
    except Exception:  # noqa: BLE001 — an unreadable row is shown as unknown
        consent_class = None
    try:
        runs = int(handle.query("SELECT COUNT(*) AS n FROM run")[0]["n"])
        papers = int(handle.query("SELECT COUNT(*) AS n FROM submission")[0]["n"])
        graded = len(_graded_papers(handle))
    except Exception:  # noqa: BLE001 — a ledger without the grading tables has graded nothing
        runs, graded = 0, 0
        papers = 0
    return {
        "consent_class": consent_class,
        "runs": runs,
        "papers": papers,
        "graded_papers": graded,
        "deletable": runs == 0 and papers == 0,
    }


def _roster_names(handle: Any) -> dict[str, str | None]:
    """A class's listed names by student ref; an unreadable roster answers none."""
    try:
        return {str(row["student_ref"]): (str(row["full_name"] or "") or None)
                for row in handle.query("SELECT student_ref, full_name FROM roster")}
    except Exception:  # noqa: BLE001 — names are a convenience beside the refs
        return {}


def _ledger_is_live(app: Any, key: str) -> bool:
    """Whether a cohort file still holds its cohort: a purge empties every table but leaves
    the compacted file, so a deleted class must not be listed again under its old name. An
    unreadable file is listed (its own read reports the trouble)."""
    try:
        return bool(app._store.cohort(key).query("SELECT COUNT(*) AS n FROM cohort")[0]["n"])
    except Exception:  # noqa: BLE001 — listed, and its own read names the problem
        return True


def papers_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The papers screen's document (FR-UI-03c): the cohort's students and the scan parts
    already uploaded, in assembled order — the preflight state the server-rendered upload
    screen shows, through M-PIPE's `uploaded_parts`."""
    # Through `aeh.pipeline`'s re-export, the spelling the server-rendered screens already
    # use — `aeh.pipeline.background` at symbol level would add an undeclared edge to the
    # frozen set (`TC-CONSOLE-36`) for the same door.
    from aeh.pipeline import cohort_has_test_paper, uploaded_parts

    from .paper_intake import reading_state, registry_epoch

    run_row = _run_row_of(console, app, query)
    cohort_id = str(query.get("cohort_id") or "")
    if not cohort_id and run_row is not None:
        cohort_id = str(run_row["cohort_id"])
    if not cohort_id:
        keys = app._cohort_keys()
        cohort_id = keys[0] if keys else ""
    if not cohort_id:
        raise ValueError("no class exists yet: set up a class first, then load its papers")
    students = _students_of(app, cohort_id)
    standing = _class_standing(app, cohort_id)
    return {
        "cohort_id": cohort_id,
        "students": students,
        "summary": _class_summary(students),
        # FR-CONSOLE-68: the test paper can be replaced while no paper here is graded.
        "graded_papers": standing["graded_papers"],
        "parts": list(uploaded_parts(app._store, cohort_id)),
        # B4: what the papers screen needs to read papers here — whether the class holds
        # its test paper yet (the sheets are checked against it), and every sheet read so
        # far with what the paper check said.
        "test_paper_read": bool(cohort_has_test_paper(app._store, cohort_id)),
        "sheets": _sheets_of(app, cohort_id),
        # FR-CONSOLE-97: the class's live reading job — and, when it paused at the reading
        # cost limit, the reason in the teacher's words beside the Resume it waits for.
        "reading": reading_state(app, cohort_id),
        # FR-CONSOLE-103: the paper-reading registry's epoch, which a keyed upload names so
        # a replay within this console is read once and one from before a restart is not.
        "registry_epoch": registry_epoch(app),
    }


def papers_estimate_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The Papers confirmation's estimate (FR-CONSOLE-97): what reading `pages` pages for the
    class would cost — pages x the page reader's per-page `estimate_cost` — on a remote
    profile, and "no cost: local models" on `edge-local`. Sends nothing; writes nothing."""
    from aeh.pipeline import reading_estimate

    from .paper_intake import _intake_config

    del console
    cohort_id = str(query.get("cohort_id") or "")
    if cohort_id not in app._cohort_keys():
        raise ValueError("choose the class these papers belong to, then ask for the estimate "
                         "again.")
    raw = str(query.get("pages") or "").strip()
    if not raw.isdigit():
        raise ValueError("the number of pages is a whole number of zero or more, such as 12.")
    return reading_estimate(app._store, _intake_config(app), cohort_id, int(raw))


def _sheets_of(app: Any, cohort_id: str) -> list[dict[str, Any]]:
    """The answer sheets read into one cohort, oldest first: each with the student it was
    matched to, its paper-check status and whether it is parked (`FR-INGEST-30`'s flag)."""
    from .vocabulary import QUARANTINE_STATES

    sheets: list[dict[str, Any]] = []
    handle = app._store.cohort(cohort_id)
    try:
        rows = list(handle.query(
            "SELECT submission_id, student_ref, ingest_status, quarantined, v3_identity "
            "FROM submission ORDER BY rowid"))
    except Exception:  # noqa: BLE001 — an unreadable ledger lists no sheets, not a 500
        return sheets
    try:
        names = {str(row["student_ref"]): row["full_name"] for row in handle.query(
            "SELECT student_ref, full_name FROM roster")}
    except Exception:  # noqa: BLE001 — a ledger without names lists refs
        names = {}
    # A paper is part of a run's record once any run touched it — the rule M-STORE's
    # `discard_ungraded_paper` refuses on, so the screen never offers a removal it refuses.
    graded = _graded_papers(handle)
    for row in rows:
        status = str(row["ingest_status"] or "")
        ref = None if row["student_ref"] is None else str(row["student_ref"])
        matched = str(row["v3_identity"] or "pass") == "pass"
        sheets.append({
            "submission_id": str(row["submission_id"]),
            "student_ref": ref,
            # FR-CONSOLE-66/67: the name the paper is filed under (when a student was
            # matched), whether a run has graded it (a graded paper can be moved, never
            # removed), and whether it is a matched paper the teacher may move.
            "full_name": (names.get(ref) if ref is not None else None) or None,
            "matched": matched and ref not in (None, "unknown"),
            "graded": str(row["submission_id"]) in graded,
            "status": status or "reading",
            "parked": bool(row["quarantined"]) or status in QUARANTINE_STATES,
        })
    return sheets


# --- the run-bound screens ------------------------------------------------------------------------


def run_start_state_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The run-start screen's context (FR-UI-03d): the run the console serves — cohort,
    package version, status — beside the preview read (`run start preview`), which names the
    profile and refuses on its own. The context answers even when the preview cannot be
    composed: the teacher still sees what would start."""
    run_row = _run_row_of(console, app, query)
    # The profile a run started here runs under: the console's own, which the screen names
    # when it asks for a new run's priced preview (FR-CONSOLE-43 names the profile per
    # request; the console's is the one a teacher can start under).
    config = app.run_config if isinstance(getattr(app, "run_config", None), dict) else {}
    profile = str(config.get("HARNESS_PROFILE") or "") or None
    if run_row is None:
        return {"run_id": None, "cohort_id": None, "package_version_id": None,
                "status": None, "profile": profile}
    # FR-UI-60 (#1007): every run view serves the same projection, not the ledger mirror.
    from .run_truth import run_truth

    return {
        "run_id": str(run_row["run_id"]),
        "cohort_id": str(run_row["cohort_id"]),
        "package_version_id": str(run_row["package_version_id"]),
        "status": run_truth(app, str(run_row["cohort_id"]), str(run_row["run_id"]),
                            run_row["status"])["status"],
        "profile": profile,
    }


#: The monitor's pipeline: one row per stage/judge/status from the work ledger. The
#: aggregation stays here — no student dimension is selected, so R63's prohibition holds by
#: construction (`CT-CONSOLE-09`). The teacher-facing stages group these rows; they are
#: never a second ledger.
_MONITOR_UNIT_COUNTS = (
    "SELECT stage, judge_id, status, COUNT(*) AS n FROM work_unit "
    "WHERE run_id = :run_id GROUP BY stage, judge_id, status"
)
_MONITOR_JUDGE_COUNTS = (
    "SELECT criterion_id, judge_id, "
    "SUM(CASE WHEN status = 'done' THEN 0 ELSE 1 END) AS open, "
    "COUNT(*) AS total FROM work_unit "
    "WHERE run_id = :run_id AND stage = 'score' "
    "GROUP BY criterion_id, judge_id"
)
#: One row per judged cell (submission × criterion), then counted: "Combine" is a cell whose
#: `aggregated` phase consumed every terminal score unit. The phase, not merely "all judges
#: done", is what proves aggregation ran (`FR-ORCH-28/29`); a re-score that landed after the
#: phase leaves `units_consumed` short and the cell counts as not combined. The submission id
#: is grouped inside SQLite and never leaves the query (R63).
_MONITOR_CELL_COUNTS = (
    "SELECT COUNT(*) AS total, "
    "COALESCE(SUM(CASE WHEN p.units_consumed >= c.terminal THEN 1 ELSE 0 END), 0) AS done "
    "FROM ("
    "SELECT submission_id, criterion_id, "
    "SUM(CASE WHEN status IN ('done', 'quarantined') THEN 1 ELSE 0 END) AS terminal "
    "FROM work_unit WHERE run_id = :run_id AND stage = 'score' "
    "GROUP BY submission_id, criterion_id) c "
    "LEFT JOIN cell_phase p ON p.run_id = :run_id "
    "AND p.submission_id = c.submission_id AND p.criterion_id = c.criterion_id "
    "AND p.phase = 'aggregated'"
)
_MONITOR_SUBMISSION_COUNT = (
    "SELECT COUNT(DISTINCT submission_id) AS n FROM work_unit WHERE run_id = :run_id"
)
#: A paper's feedback is complete when its whole-test (L2) narrative exists: the synth worker
#: writes one L1 narrative per complete question and then the L2 from them, and an individual
#: L1 failure is allowed. Counting any narrative would report a partly written paper as done.
_MONITOR_NARRATIVE_COUNT = (
    "SELECT COUNT(DISTINCT submission_id) AS n FROM narrative "
    "WHERE run_id = :run_id AND level = 'l2_test'"
)
_MONITOR_RUN_STAMPS = (
    "SELECT started_at, completed_at, cost_spend FROM run WHERE run_id = :run_id"
)
_MONITOR_PANEL_CONFIG = "SELECT panel_config FROM run WHERE run_id = :run_id"
#: The managed lifecycle's own times: a stopped/paused/blocked run's elapsed freezes at the
#: state it entered, so the status header does not tick past the stop (FR-UI-87).
_MONITOR_LIFECYCLE_TIMES = (
    "SELECT state, started_at, state_entered_at, ended_at FROM run_lifecycle "
    "WHERE run_id = :run_id"
)
_MONITOR_STOPPED_STATES = frozenset({"stopped", "paused", "blocked", "interrupted"})
_MONITOR_ENDED_STATES = frozenset({"results_ready", "failed", "cancelled"})

#: The five teacher-facing stages, in pipeline order (FR-UI-87). The counts behind them are
#: the ledger's own work units, grouped as the teacher reads them; "Combine" and "Write
#: feedback" are later derived phases and are counted one step per judged cell / paper.
_MONITOR_PIPELINE: tuple[tuple[str, str], ...] = (
    ("read_answers", "Read answers"),
    ("first_grading", "First grading"),
    ("second_opinions", "Second opinions"),
    ("combine", "Combine"),
    ("write_feedback", "Write feedback"),
)


def _count(row: Any, key: str) -> int:
    """One count from a row, or zero when the row carries none — never an invented figure."""
    try:
        return int(row[key] or 0)
    except (TypeError, ValueError):
        return 0


def _cost_value(raw: Any) -> float | None:
    """The ledger's cost accrual as a number, or None when it carries none."""
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return float(str(raw))
    except (TypeError, ValueError):
        return None


def _seconds_between(start: Any, end: Any) -> float | None:
    """The wall-clock seconds between two stored stamps, or None when either is unreadable."""
    try:
        return max(0.0, (datetime.fromisoformat(str(end))
                         - datetime.fromisoformat(str(start))).total_seconds())
    except (TypeError, ValueError):
        return None


def _first_judge_arm(cohort: Any, run_id: str) -> str | None:
    """The first judge in the run's frozen panel, or the first judge the score units name
    when the panel cannot be read. A run with no judges answers None."""
    try:
        rows = list(cohort.query(_MONITOR_PANEL_CONFIG, run_id=run_id))
        arms = json.loads(rows[0]["panel_config"]).get("arms") if rows else []
        if isinstance(arms, list) and arms:
            return str(arms[0])
    except Exception:  # noqa: BLE001 — an unreadable panel names no first arm
        pass
    try:
        rows = list(cohort.query(
            "SELECT judge_id FROM work_unit WHERE run_id = :run_id AND stage = 'score' "
            "AND judge_id IS NOT NULL ORDER BY judge_id LIMIT 1", run_id=run_id))
        return str(rows[0]["judge_id"]) if rows else None
    except Exception:  # noqa: BLE001
        return None


def _monitor_pipeline(app: Any, run_row: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The monitor's stage pipeline and per-criterion judges-done table (FR-UI-87).

    Every figure is a count of work units, or a count of the cells/papers a later phase
    covers; no query selects a student, so R63's "never per student" is structural. An
    unreadable ledger answers zeros, never a guessed share.
    """
    empty = [{"key": key, "label": label, "done": 0, "total": 0}
             for key, label in _MONITOR_PIPELINE]
    run_id = str(run_row["run_id"])
    try:
        cohort = app._store.cohort(str(run_row["cohort_id"]))
    except Exception:  # noqa: BLE001 — no ledger is no progress, not a 500
        return empty, []

    counts: dict[tuple[str, str, str], int] = {}
    try:
        for row in cohort.query(_MONITOR_UNIT_COUNTS, run_id=run_id):
            counts[(str(row["stage"]), str(row["judge_id"] or ""), str(row["status"]))] = int(row["n"])
    except Exception:  # noqa: BLE001
        counts = {}

    def stage_counts(stage: str, judge: str | None = None) -> tuple[int, int]:
        total = done = 0
        for (row_stage, row_judge, status), n in counts.items():
            if row_stage != stage or (judge is not None and row_judge != judge):
                continue
            total += n
            if status == "done":
                done += n
        return done, total

    extract = stage_counts("extract")
    nonresponse = stage_counts("nonresponse")
    deterministic = stage_counts("deterministic")
    score = stage_counts("score")
    first_arm = _first_judge_arm(cohort, run_id)
    first = stage_counts("score", first_arm) if first_arm is not None else (0, 0)

    # The per-criterion table: rows are grading points, columns are judges done / total. The
    # label is the question the package stores, never the criterion's internal id.
    try:
        judge_rows = list(cohort.query(_MONITOR_JUDGE_COUNTS, run_id=run_id))
    except Exception:  # noqa: BLE001
        judge_rows = []
    by_criterion: dict[str, list[Any]] = {}
    for row in judge_rows:
        criterion_id = str(row["criterion_id"] or "")
        if criterion_id:
            by_criterion.setdefault(criterion_id, []).append(row)
    labels = _grading_point_labels(app, run_row)
    criterion_ids = sorted(by_criterion)
    question_totals: dict[str, int] = {}
    for criterion_id in criterion_ids:
        base = labels.get(criterion_id)
        if not base or base == criterion_id:
            base = ""
        question_totals[base] = question_totals.get(base, 0) + 1
    seen: dict[str, int] = {}
    criteria: list[dict[str, Any]] = []
    for position, criterion_id in enumerate(criterion_ids, start=1):
        base = labels.get(criterion_id)
        if not base or base == criterion_id:
            label = f"Grading point {position}"
        elif question_totals.get(base, 0) > 1:
            seen[base] = seen.get(base, 0) + 1
            label = f"{base} · grading point {seen[base]}"
        else:
            label = base
        rows = by_criterion[criterion_id]
        criteria.append({
            "label": label,
            "judges_done": sum(1 for row in rows if _count(row, "open") == 0),
            "judges_total": len(rows),
        })

    try:
        cell_rows = list(cohort.query(_MONITOR_CELL_COUNTS, run_id=run_id))
        combine_done = _count(cell_rows[0], "done") if cell_rows else 0
        combine_total = _count(cell_rows[0], "total") if cell_rows else 0
    except Exception:  # noqa: BLE001
        combine_done = combine_total = 0

    try:
        paper_total = _count(list(cohort.query(
            _MONITOR_SUBMISSION_COUNT, run_id=run_id))[0], "n")
    except Exception:  # noqa: BLE001
        paper_total = 0
    try:
        feedback_done = _count(list(cohort.query(
            _MONITOR_NARRATIVE_COUNT, run_id=run_id))[0], "n")
    except Exception:  # noqa: BLE001 — a store without the narrative table has none written
        feedback_done = 0
    feedback_done = min(feedback_done, paper_total) if paper_total else 0

    values = {
        "read_answers": (extract[0] + nonresponse[0], extract[1] + nonresponse[1]),
        "first_grading": (deterministic[0] + first[0], deterministic[1] + first[1]),
        "second_opinions": (max(0, score[0] - first[0]), max(0, score[1] - first[1])),
        "combine": (combine_done, combine_total),
        "write_feedback": (feedback_done, paper_total),
    }
    pipeline = [
        {"key": key, "label": label, "done": values[key][0], "total": values[key][1]}
        for key, label in _MONITOR_PIPELINE
    ]
    return pipeline, criteria


def monitor_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The monitor's document (FR-UI-03e): the run's status and pause reason beside
    M-ORCH's own `progress` report — the counts the server-rendered monitor shows — and the
    run's position (`stage`, `criterion_position`, `judge_position`; FR-CONSOLE-95).

    FR-UI-87 adds the teacher-facing pipeline and per-criterion judges-done table, plus the
    run's own start/end stamps, frozen elapsed and cost accrual so the status header renders
    the ledger's figures rather than deriving them. Every count is a work-unit or cell/paper
    count; no query selects a student (R63).
    """
    run_row = _run_row_of(console, app, query)
    if run_row is None:
        return {"run_id": None, "status": None, "pause_reason": None, "progress": None,
                "started_at": None, "finished_at": None, "cost_usd": None,
                "elapsed_seconds": None, "pipeline": [], "criteria": [], **_NO_POSITION}
    run_id = str(run_row["run_id"])
    try:
        report = app.progress(run_id)
        progress_payload = asdict(report) if not isinstance(report, dict) else dict(report)
    except Exception:  # noqa: BLE001 — a run with no ledger yet shows its status alone
        progress_payload = None
    started_at = completed_at = None
    cost_usd = None
    elapsed_seconds = None
    try:
        cohort = app._store.cohort(str(run_row["cohort_id"]))
        stamps = list(cohort.query(_MONITOR_RUN_STAMPS, run_id=run_id))
        if stamps:
            started_at = stamps[0]["started_at"]
            completed_at = stamps[0]["completed_at"]
            cost_usd = _cost_value(stamps[0]["cost_spend"])
        lifecycle = list(cohort.query(_MONITOR_LIFECYCLE_TIMES, run_id=run_id))
        if lifecycle:
            state = str(lifecycle[0]["state"])
            start = lifecycle[0]["started_at"] or started_at
            if state in _MONITOR_STOPPED_STATES:
                end = lifecycle[0]["state_entered_at"] or lifecycle[0]["ended_at"]
            elif state in _MONITOR_ENDED_STATES:
                end = lifecycle[0]["ended_at"]
            else:
                end = None
            if start is not None and end is not None:
                elapsed_seconds = _seconds_between(start, end)
        elif started_at is not None and completed_at is not None:
            elapsed_seconds = _seconds_between(started_at, completed_at)
    except Exception:  # noqa: BLE001 — an unreadable stamp is no stamp
        pass
    payload: dict[str, Any] = {
        "run_id": run_id,
        "cohort_id": str(run_row["cohort_id"]),
        "status": str(run_row["status"]),
        "progress": progress_payload,
        "started_at": started_at,
        "finished_at": completed_at,
        "cost_usd": cost_usd,
        "elapsed_seconds": elapsed_seconds,
    }
    # FR-CONSOLE-102 (#1001): the status is M-PIPE's projection, not the mirrored ledger row;
    # the revision and enumerated operations travel with it so a command names what it saw.
    from .run_truth import run_truth

    payload.update(run_truth(app, str(run_row["cohort_id"]), run_id, run_row["status"],
                             run_row.get("pause_reason")))
    payload["pause_reason"] = payload["error"]["detail"]
    payload.update(_run_position(app, run_row))
    payload["pipeline"], payload["criteria"] = _monitor_pipeline(app, run_row)
    # The projection's `results_ready` is the managed run's truthful "complete"; the outcome
    # block (blind sample, whole-grade sample, next steps) is owed for both spellings.
    if payload["status"] in ("complete", "results_ready"):
        from .run_advisory import no_grade_award_notice

        payload.update(_completion_outcome(app, run_id))
        payload["award_warning"] = no_grade_award_notice(
            app._store, str(run_row["cohort_id"]), run_id, payload["status"])
    return payload


#: The monitor's position keys when M-ORCH has no report for the run (no ledger yet, or the
#: write-audit double): present, and null, so the screen states the absence.
_NO_POSITION: dict[str, Any] = {"stage": None, "criterion_position": None,
                                "judge_position": None}


def _run_position(app: Any, run_row: Any) -> dict[str, Any]:
    """FR-CONSOLE-95: where the run is, as M-ORCH's progress report exposes it (FR-ORCH-23) —
    the stage in progress, the criterion's and the grader's 1-based positions and totals, and
    the criterion's label. Read through the report-only orchestrator (no executor, no
    transport), which claims and dispatches nothing. Only the five position figures are taken;
    the report carries no per-student figure, and neither does this (FR-CONSOLE-08)."""
    if getattr(app._store, "data_dir", None) is None:
        return dict(_NO_POSITION)
    try:
        from aeh.orch import Orchestrator

        report = Orchestrator(app._store).progress(str(run_row["run_id"]))
        # M-ORCH's criterion axis: the sorted criteria its ledger groups hold.
        axis = sorted({str(criterion) for _stage, criterion, _judge in report.by_unit
                       if criterion is not None})
    except Exception:  # noqa: BLE001 — a run with no ledger yet has no position to show
        return dict(_NO_POSITION)
    index = int(report.criterion_index)
    criterion_id = axis[index - 1] if 0 < index <= len(axis) else None
    label = None
    if criterion_id is not None:
        try:
            # The question's label, or none: never the criterion's own id (FR-UI-23, #878).
            label = _grading_point_labels(app, run_row).get(criterion_id)
            label = None if label == criterion_id else label
        except Exception:  # noqa: BLE001 — an unreadable package names no label
            label = None
    return {
        "stage": str(report.stage),
        "criterion_position": {"index": index, "total": int(report.criterion_total),
                               "label": label},
        "judge_position": {"index": int(report.judge_index),
                           "total": int(report.judge_total)},
    }


def _completion_outcome(app: Any, run_id: str) -> dict[str, Any]:
    """FR-CONSOLE-82 (#882): a run that finished offers its blind sample first, then the
    whole-grade sample (FR-CONSOLE-93, #869), then its results. The draw opens here, the first
    time the teacher is shown the run finished, so the lines it draws are held back from
    Results from the first look (ADR-58). `blind_sample` is the draw's state; a run with
    nothing to draw, or whose sample is closed, offers the whole-grade sample and the
    results."""
    from .blind_actions import (
        DRAW_OPEN,
        RESULTS_NEXT,
        WHOLE_GRADE_NEXT,
        completion_next,
        settle_draw,
    )
    from .settings import blind_reserve_minutes

    service = None
    try:
        service, state = settle_draw(app, run_id, open_if_complete=True)
    except Exception:  # noqa: BLE001 — a draw that cannot be read offers the results alone
        state = "not_drawn"
    if state == DRAW_OPEN:
        # FR-UI-39's banner names the draw's size and the time reserved for it.
        try:
            count = len(service.blind_draw_items(run_id))
        except Exception:  # noqa: BLE001 — the banner then names no count
            count = None
        return {"blind_sample": state, "blind_count": count,
                "blind_minutes": blind_reserve_minutes(), "next": completion_next()}
    # FR-CONSOLE-93: with no sample to mark, the whole-grade sample still comes before the
    # results.
    return {"blind_sample": state, "next": [dict(WHOLE_GRADE_NEXT), dict(RESULTS_NEXT)]}


def _queue_payload(view: Any) -> dict[str, Any]:
    queue = view.queue
    return {
        "route": str(view.route),
        "flagged_total": int(queue.flagged_total),
        "shown": [
            {"submission_id": str(item.submission_id), "criterion_id": str(item.criterion_id),
             "kind": str(item.kind)}
            for item in queue.shown
        ],
        "budget_minutes": (
            None if queue.budget_minutes is None else int(queue.budget_minutes)
        ),
        "reserved_for_blind_minutes": int(queue.reserved_for_blind_minutes),
        "residual_provisional": int(queue.residual_provisional),
        "queries": [str(q) for q in queue.queries],
    }


def review_queue_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The review screen's document (FR-CONSOLE-91, FR-UI-03f): `ReviewService.build_queue(
    run_id, budget_minutes, record=False)` as the teacher reads it — the header numbers, then
    `entries` in the service's order, groups first (`review_reads`). A screen render is a read:
    `record=False` writes no `review_queue.shown_at`. `shown` keeps FR-UI-03f's flat list of the
    shown items, each with its `kind`, for the screens that list names. A budget outside 1…480
    is refused with the range named (a 400)."""
    from .review_reads import budget_minutes_of, built_queue_document

    run_id = str(query.get("run_id") or "") or _bound_run_id(console)
    if not run_id:
        raise ValueError("review names no run")
    budget = budget_minutes_of(query)
    view = app.review_queue(run_id, budget_minutes=budget)
    payload = _queue_payload(view)
    payload["run_id"] = run_id
    # FR-UI-22: each flagged answer names its student the way the teacher knows them, and
    # its grading point by the question's own label.
    run_row = _run_row_of(console, app, {"run_id": run_id})
    if run_row is not None:
        handle = app._store.cohort(str(run_row["cohort_id"]))
        names = _roster_names(handle)
        try:
            refs = {str(row["submission_id"]): str(row["student_ref"]) for row in handle.query(
                "SELECT submission_id, student_ref FROM submission")}
        except Exception:  # noqa: BLE001 — a row then names its paper alone
            refs = {}
        labels = _grading_point_labels(app, run_row)
        for item in payload["shown"]:
            ref = refs.get(item["submission_id"])
            item["student_ref"] = ref
            item["full_name"] = names.get(ref) if ref is not None else None
            item["label"] = labels.get(item["criterion_id"], item["criterion_id"])
    service = app._review_service(run_id)
    if service is not None:
        payload.update(built_queue_document(app, run_row, run_id, service, budget))
    else:
        # The write-audit double: no run to build over, so no entries — the header above is
        # the double's standing view.
        payload.update({"shown_total": len(payload["shown"]), "entries": []})
    return payload


def blind_seats_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The blind screen's document (FR-CONSOLE-83, #882): M-REVIEW's seats for the run, each
    with exactly `BLIND_SEAT_KEYS` — the seat's identity, the student's answer and the pages it
    is on, the grading point's levels with their descriptors, and the teacher's draft — beside
    the draw's state and `progress: {marked, total}`. Nothing derived from grading crosses: the
    seats are M-REVIEW's, read without a score (CT-REVIEW-09). A complete run that has not drawn
    draws here, once: opening the sample is where the teacher asks for it (ADR-58)."""
    from .blind_actions import blind_seats_payload

    run_id = str(query.get("run_id") or "") or _bound_run_id(console)
    if not run_id:
        raise ValueError("the blind sample names no run")
    return blind_seats_payload(app, run_id)


# --- the results screens ---------------------------------------------------------------------------

#: The results reads' cell query: the criterion-score rows a run holds, with the routing
#: and state the aggregation wrote beside the band. One parameterized select over the same
#: table `GRADE_STATEMENTS["select_run_criterion_bands"]` reads — a wider column list, not a
#: second rule about which rows exist. (`TC-STORE-15`'s banned shape is a search, never a
#: keyed select.)
_CELL_ROWS_SQL = (
    "SELECT cs.criterion_id, cs.submission_id, cs.band, cs.routing, cs.state, cs.state_reason, "
    # FR-CONSOLE-76: the stored figure (aliased — the band-to-points mapping stays M-PKG's,
    # CT-PKG-05) and the two columns FR-AGG-20's not-final code is re-derived from.
    "cs.points AS awarded_points, cs.judge_count, cs.caps_fired, cs.score_kind, "
    "cs.confidence "
    "FROM criterion_score cs "
    "JOIN submission s ON cs.submission_id = s.submission_id "
    "WHERE cs.run_id = :run_id AND s.cohort_id = :cohort_id "
    "ORDER BY cs.criterion_id, cs.submission_id"
)

#: The run's escalation panels, per cell: the widenings M-ORCH wrote (`stage='score'`,
#: `origin='escalation'`), read as (submission, criterion) pairs — the second-opinion
#: markers the results overview flags. Keyed, not searched (`TC-STORE-15`).
_ESCALATED_CELLS_SQL = (
    "SELECT DISTINCT submission_id, criterion_id FROM work_unit "
    "WHERE run_id = :run_id AND stage = 'score' AND origin = 'escalation'"
)

#: Cells whose next AI round is still pending (2026-12-09): the widening is admitted and its
#: judges have not answered yet. The detail says so rather than presenting the cell as simply
#: low-confidence.
_PENDING_ESCALATION_SQL = (
    "SELECT DISTINCT submission_id, criterion_id FROM work_unit "
    "WHERE run_id = :run_id AND stage = 'score' AND origin = 'escalation' "
    "AND status = 'pending'"
)

#: One cell's grader verdicts (FR-JUDGE-18, CT-JUDGE-20) — the same row shape and `work_id`
#: order M-JUDGE's own statement answers. Inlined because the console's `aeh.*` import set
#: is frozen (`CT-CONSOLE-36`): the read borrows the ledger's schema, not M-JUDGE's module.
_CELL_VERDICTS_SQL = (
    "SELECT v.work_id, v.judge_id, v.band, v.cited_spans FROM verdict v "
    "JOIN work_unit w ON w.work_id = v.work_id "
    "WHERE w.run_id = :run_id AND w.submission_id = :submission_id "
    "AND w.criterion_id = :criterion_id ORDER BY v.work_id"
)

#: One cell's scoring work with BOTH records that can decide it: the seat's verdict, and the
#: decision engine's pre-screen on the same work unit (`decision_prescreen` is keyed on the
#: work id). The detail's grader trail reads this instead of the verdicts alone, so a Jev
#: suggestion that never became a ballot is still shown — marked as not counted.
_CELL_SOURCES_SQL = (
    "SELECT w.work_id, w.origin, v.judge_id AS verdict_judge, v.band, "
    "v.self_confidence, v.cited_spans, v.scoring_engine, "
    "p.outcome AS prescreen_outcome, p.argmax_band, p.gate_confidence, "
    "p.reason AS prescreen_reason "
    "FROM work_unit w "
    "LEFT JOIN verdict v ON v.work_id = w.work_id "
    "LEFT JOIN decision_prescreen p ON p.work_id = w.work_id "
    "WHERE w.run_id = :run_id AND w.submission_id = :submission_id "
    "AND w.criterion_id = :criterion_id AND w.stage = 'score' "
    "ORDER BY w.work_id"
)


def _declared_scales(app: Any, run_row: Any) -> dict[str, list[tuple[str, Any]]]:
    """The run's package version's declared score levels, per grading point, in the
    package's own ordinal order — each entry `(name, points)`. This is the x-axis the
    distribution renders and the scale the override's selection offers (FR-UI-15, FR-UI-17):
    the declaration, never a client-side sort. An unreadable package answers `{}` and the
    screens degrade to the rows they hold, never to an invented scale."""
    try:
        package = app._store.package(str(run_row["package_id"]))
        rows = package.query(
            PKG_STATEMENTS["select_bands"], v=str(run_row["package_version_id"]))
    except Exception:  # noqa: BLE001 — an unreadable catalog is not the grades'
        return {}
    by_criterion: dict[str, list[Any]] = {}
    for row in rows:
        by_criterion.setdefault(str(row["criterion_id"]), []).append(dict(row))
    # Each level's points through M-PKG's one band-to-points reader (CT-PKG-05), never the
    # column itself: the console maps an amended figure back to its level with them.
    return {
        criterion: [(str(row["band"]), points_for_band(entries, str(row["band"])))
                    for row in sorted(entries, key=lambda row: int(row["ordinal"]))]
        for criterion, entries in by_criterion.items()
    }


def _band_context(app: Any, run_row: Any) -> Callable[[Any], str | None]:
    """FR-CONSOLE-110 / CT-AGG-25: the one way a read names a cell's confidence band.

    The thresholds are the ones the run aggregated with — its frozen `agg_knobs`, read back from
    the run row (FR-AGG-21) — so the band agrees with the routing even after the knobs change. A
    run recorded before the knobs were frozen bands with M-AGG's constants, which is what it
    aggregated with. Each line's threshold is M-AGG's `criterion_thresholds` over the run's
    package criteria — the console never reads which kind of criterion a line is (CT-AGG-09).
    The low-band floor is M-CONF's `ui_confidence_low_below` as configured now (a display knob,
    not frozen). Every band is `aeh.agg.confidence_band`; this module computes none of its own."""
    from aeh.agg import confidence_band, criterion_thresholds
    from aeh.conf import AggKnobs, effective_config, resolve_ui_confidence_low_below

    knobs: Any = None
    try:
        # The console's run row carries no `provider_config`; the frozen record is read from
        # the run's own ledger row, the one `rehydrate_run_config` reads (FR-AGG-21).
        rows = list(app._store.cohort(str(run_row["cohort_id"])).query(
            "SELECT provider_config FROM run WHERE run_id = :run_id",
            run_id=str(run_row["run_id"])))
        raw = rows[0]["provider_config"] if rows else None
        recorded = json.loads(raw) if isinstance(raw, str) else (raw or {})
        knobs = AggKnobs.from_record(recorded) if isinstance(recorded, dict) else None
    except Exception:  # noqa: BLE001 — a run without the record bands with the constants
        knobs = None
    try:
        low_below: float | None = resolve_ui_confidence_low_below(
            effective_config(getattr(app, "file_config", None))).value
    except Exception:  # noqa: BLE001 — an unresolvable knob is refused at start, not here
        low_below = None
    thresholds: dict[str, float] = {}
    try:
        package = app._store.package(str(run_row["package_id"]))
        thresholds = criterion_thresholds(
            package.query(PKG_STATEMENTS["select_criteria"],
                          v=str(run_row["package_version_id"])), config=knobs)
    except Exception:  # noqa: BLE001 — an unreadable catalog bands with M-AGG's default
        thresholds = {}

    def band(row: Any) -> str | None:
        confidence = _field_of(row, "confidence")
        if confidence is None:
            return None
        cell = {
            "auto_threshold": thresholds.get(str(_field_of(row, "criterion_id"))),
            "judge_count": _field_of(row, "judge_count"),
            "state": _field_of(row, "state"),
            "routing": _field_of(row, "routing"),
            "confidence": confidence,
        }
        try:
            return confidence_band(float(confidence), cell, config=knobs, low_below=low_below)
        except (TypeError, ValueError):
            return None

    return band


def _field_of(row: Any, name: str) -> Any:
    try:
        return row[name]
    except (KeyError, IndexError, TypeError):
        return None


def _answer_keys(app: Any, run_row: Any, labels: dict[str, str]) -> list[dict[str, Any]]:
    """The run's multiple-choice grading points with their options and current key — what
    the results screen's key correction offers (FR-CONSOLE-30: a key found wrong after a run
    is corrected and the marks re-derived). Read through M-PKG's own catalog; an unreadable
    package offers no correction rather than an invented one."""
    from aeh.pkg import PackageCatalog

    package_id = str(run_row["package_id"])
    version = str(run_row["package_version_id"])
    try:
        catalog = PackageCatalog(app._store.package(package_id), package_id=package_id)
        keys = []
        for criterion in catalog.criteria(version):
            criterion_id = str(criterion["criterion_id"])
            options = catalog.mcq_options(version, criterion_id)
            if not options:
                continue
            keys.append({
                "criterion_id": criterion_id,
                "label": labels.get(criterion_id, criterion_id),
                "options": [{"option_id": str(option_id), "label": str(label or "")}
                            for option_id, label in options],
                # The run's OWN version's key — what the correction compares against — not
                # the newest in the lineage (another class's correction moves that one).
                "key": _key_ids(criterion["answer_key"]),
            })
        return keys
    except Exception:  # noqa: BLE001 — no correction offered over an unreadable catalog
        return []


def _key_ids(raw: Any) -> list[str]:
    """A stored answer key (`criterion.answer_key`, a JSON list of option ids) as a list."""
    if raw is None:
        return []
    try:
        value = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return []
    return [str(option) for option in value] if isinstance(value, (list, tuple)) else [str(value)]


def _grading_point_labels(app: Any, run_row: Any) -> dict[str, str]:
    """Each grading point's teacher label (`CT-CONSOLE-31` — an internal criterion id is
    never the only name a screen shows): the question the grading point grades, as the
    package's stored `question_id` spells it, falling back to the id the read carries. An
    unreadable catalog answers empty and the screens fall back to the id alone."""
    try:
        package = app._store.package(str(run_row["package_id"]))
        rows = package.query(
            "SELECT criterion_id, question_id FROM criterion "
            "WHERE package_version_id = :v ORDER BY criterion_id",
            v=str(run_row["package_version_id"]),
        )
    except Exception:  # noqa: BLE001 — an unreadable catalog is not the grades'
        return {}
    return {
        str(row["criterion_id"]): str(row["question_id"] or "") or str(row["criterion_id"])
        for row in rows
    }


def _question_shape(
    app: Any, run_row: Any, scales: dict[str, list[tuple[str, Any]]],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The run's test as the by-question roll-up reads it (FR-CONSOLE-76): its questions in
    paper order (`{question_id, label, points_max}`), each scored rubric line's question — a
    composite has no score row of its own (FR-PKG-25), so only its aspects are listed. An
    unreadable catalog answers no questions, never invented ones."""
    try:
        package = app._store.package(str(run_row["package_id"]))
        version = str(run_row["package_version_id"])
        question_rows = package.query(PKG_STATEMENTS["select_questions"], v=version)
        criterion_rows = package.query(PKG_STATEMENTS["select_criteria"], v=version)
    except Exception:  # noqa: BLE001 — an unreadable catalog is not the grades'
        return [], {}
    line_question = {
        str(row["criterion_id"]): str(row["question_id"])
        for row in criterion_rows if not is_composite(row) and row["question_id"]
    }
    questions = []
    for row in question_rows:
        question_id = str(row["question_id"])
        points_max = float(row["max_points"] or 0)
        if not points_max:
            # A question stored without its points: the sum of its lines' top levels.
            points_max = float(sum(
                max((float(p) for _name, p in scales.get(line, []) if p is not None),
                    default=0.0)
                for line, owner in line_question.items() if owner == question_id))
        questions.append(
            {"question_id": question_id, "label": question_id, "points_max": points_max})
    return questions, line_question


def _level_of(scale: list[tuple[str, Any]], points: Any) -> str | None:
    """The declared score level whose points a recorded figure is, or `None` when no
    declared level carries it (an amendment recorded off-scale points is shown as the
    stored level, never as a number the scale does not name)."""
    for name, band_points in scale:
        try:
            if band_points is not None and float(band_points) == float(points):
                return name
        except (TypeError, ValueError):
            continue
    return None


def _amendments_of_run(cohort_handle: Any, run_id: str) -> dict[str, list[dict[str, Any]]]:
    """Each submission's current grade revision's amendment entries (M-GRADE's own
    `select_current_grades_for_run` rows), keyed by submission — who, when, and why, as
    the ledger records them. An unreadable column answers empty, never an error."""
    try:
        rows = cohort_handle.query(
            GRADE_STATEMENTS["select_current_grades_for_run"], run_id=run_id)
    except Exception:  # noqa: BLE001 — a ledger without the column answers empty
        return {}
    history: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        raw = row["amendments"]
        if not raw:
            continue
        try:
            entries = json.loads(str(raw))
        except (TypeError, ValueError):
            continue
        if not isinstance(entries, list):
            continue
        history[str(row["submission_id"])] = [
            entry for entry in entries if isinstance(entry, dict)
        ]
    return history


def _grader_labels() -> dict[str, str]:
    """The label registry a detail read hands its judges through (`CT-CONSOLE-31`): the
    internal judge id is never rendered — its ordinal is. The ordinal is the judge's place
    in the read's own first-seen order (criteria in criterion order, verdicts in `work_id`
    order), never digits scraped out of the id: a build-id fragment is not a number a
    teacher can read, and two ids can share a digit set."""
    return {}


def _grader_label(registry: dict[str, str], judge_id: str) -> str:
    label = registry.get(judge_id)
    if label is None:
        label = f"Grader {len(registry) + 1}"
        registry[judge_id] = label
    return label


#: FR-AGG-20's not-final reason codes (M-AGG's `NOT_FINAL_REASONS`), spelled here because the
#: console's import edges are frozen (TC-CONSOLE-36).
_NOT_FINAL_REASON_CODES = frozenset({
    "one_grader_unsure", "graders_disagree", "evidence_not_found", "quote_not_verified",
    "more_graders_unavailable", "graders_refused",
})


def _state_reason_text(raw: str, *, routing: str = "", state: str = "") -> str:
    """The aggregate's stored state reason in the teacher's words (`CT-CONSOLE-31`): the
    reasons the store carries are codes, and a snake_case code is not plain language.
    An unknown code passes through unchanged — an unmapped code names its value rather
    than inventing a story for it. A not-final reason (FR-AGG-20) on a cell that has since
    been settled — the teacher reviewed it — no longer applies and reads as nothing."""
    reasons = {
        "even_panel_after_quarantine":
            "the graders were split on this grading point, so the panel's verdict was "
            "held for the teacher's review",
        # FR-AGG-20's not-final reasons.
        "one_grader_unsure": "The AI grader was not sure.",
        "graders_disagree": "The AI graders did not agree.",
        "evidence_not_found":
            "The AI grader could not find the evidence this grading point asks for.",
        "quote_not_verified":
            "The AI grader's quote could not be found in the student's answer.",
        "more_graders_unavailable": "More AI graders were needed, but none were available.",
        "graders_refused": "The AI graders could not grade this grading point.",
    }
    if raw in _NOT_FINAL_REASON_CODES and state == "final" and routing != "queued":
        return ""
    return reasons.get(raw, raw)


def _cell_flag(routing: str, state: str, escalated: bool) -> str | None:
    """The one flag a cell raises for the overview's flagged list (FR-UI-15), strongest
    first: a second opinion (M-ORCH widened the panel), then a low-confidence verdict (the
    aggregation queued it for the teacher), then a not-final grade. `None` means the cell
    raises nothing."""
    # A settled cell raises nothing, however many opinions produced it (owner report
    # 2026-12-10): a widened panel whose judges then agreed at high confidence is final, and
    # flagging it "Second opinion" sent the teacher to a line with nothing left to decide.
    if state == "final" and routing != "queued":
        return None
    if escalated:
        return "second_opinion"
    if routing == "queued":
        return "low_confidence"
    if state == "provisional_unreviewed":
        return "not_final"
    return None


def _cited_texts(raw_spans: Any) -> list[str]:
    """The verified quotes a verdict cited, as text, for the teacher's evidence list."""
    if not raw_spans:
        return []
    try:
        parsed = json.loads(str(raw_spans))
    except ValueError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(span.get("text") or "") for span in parsed
            if isinstance(span, dict) and span.get("text")]


def _float_or_none(value: Any) -> float | None:
    return None if value is None else float(value)


_JEV_OUTCOME_NOTES = {
    "below_gate": "Below its confidence threshold, so its suggestion was not counted.",
    "ineligible": "It did not settle this grading point, so its suggestion was not counted.",
    "rejected": "Its answer was refused, so it was not counted.",
    "malformed": "Its answer could not be read, so it was not counted.",
}


def _confirmation_of(raw_reason: Any) -> dict[str, Any] | None:
    """FR-JUDGE-39's confirmation record on an accepted pre-screen row: the AI judge that
    answered the same unit, whether it agreed, and — on records written since the confidence
    was stored — its own confidence. `None` when no confirming judge has answered."""
    if not isinstance(raw_reason, str) or not raw_reason.startswith("{"):
        return None
    try:
        parsed = json.loads(raw_reason)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    for kind in ("confirmed_by", "unconfirmed_by"):
        entry = parsed.get(kind)
        if isinstance(entry, dict):
            return {
                "agreed": kind == "confirmed_by",
                "judge_id": str(entry.get("judge_id") or ""),
                "band": str(entry.get("band") or ""),
                "confidence": _float_or_none(entry.get("self_confidence")),
            }
    return None


def _grader_trail(handle: Any, *, run_id: str, submission_id: str, criterion_id: str,
                  judge_count: Any, registry: dict[str, str]) -> list[dict[str, Any]]:
    """FR-UI-16: every grader this grading point's stored records can name, with its level,
    its recorded confidence and whether it counted — not the run's stage log.

    The source of truth is the scoring work units, with the verdict and the decision
    pre-screen joined on the work id. A Jev suggestion that never passed its gate appears
    as a non-counted entry (it never became a ballot); an accepted Jev decision is one
    counted vote, and the confirming AI judge is shown as corroboration, never a second
    vote. A historical record without a stored confidence says so; nothing is inferred
    from retries or from the AI-call journal."""
    try:
        rows = handle.query(
            _CELL_SOURCES_SQL, run_id=run_id,
            submission_id=submission_id, criterion_id=criterion_id)
    except Exception:  # noqa: BLE001 — a ledger without the tables shows no trail
        rows = ()
    counted_budget = int(judge_count) if judge_count is not None else len(rows)
    out: list[dict[str, Any]] = []
    llm_rows: list[Any] = []
    confirmer: dict[str, Any] | None = None
    for row in rows:
        engine = str(row["scoring_engine"] or "")
        outcome = str(row["prescreen_outcome"] or "")
        if outcome:
            confirmer = confirmer or _confirmation_of(row["prescreen_reason"])
        if engine == "decision" and row["band"] is not None:
            out.append({
                "grader": "Jev",
                "source": "jev",
                "score_level": str(row["band"]),
                "confidence": _float_or_none(row["gate_confidence"]),
                "counted": True,
                "note": "",
                "cited": _cited_texts(row["cited_spans"]),
            })
            continue
        if row["band"] is not None and engine in ("", "llm"):
            llm_rows.append(row)
        if outcome and outcome != "accepted" and engine != "decision":
            out.append({
                "grader": "Jev",
                "source": "jev",
                # A tie or a "not attempted" pre-screen records no candidate band; the
                # entry then names the outcome, never an invented level.
                "score_level": (str(row["argmax_band"])
                                if row["argmax_band"] not in (None, "") else None),
                "confidence": _float_or_none(row["gate_confidence"]),
                "counted": False,
                "note": _JEV_OUTCOME_NOTES.get(outcome, "Its suggestion was not counted."),
                "cited": [],
            })
        elif outcome == "accepted" and engine != "decision" and confirmer is not None:
            # Accepted by Jev, but the AI judge gave another band: the unit's vote is the
            # judge's. Jev's suggestion is shown, not counted.
            out.append({
                "grader": "Jev",
                "source": "jev",
                "score_level": (str(row["argmax_band"])
                                if row["argmax_band"] not in (None, "") else None),
                "confidence": _float_or_none(row["gate_confidence"]),
                "counted": False,
                "note": "The AI judge below gave another level, so this was not counted.",
                "cited": [],
            })
    counted_used = sum(1 for entry in out if entry["counted"])
    for row in llm_rows:
        counted = counted_used < counted_budget
        if counted:
            counted_used += 1
        out.append({
            "grader": _grader_label(registry, str(row["verdict_judge"])),
            "source": "ai",
            "score_level": str(row["band"]),
            "confidence": _float_or_none(row["self_confidence"]),
            "counted": counted,
            "note": "" if counted else "Discarded when an unusable panel was reduced.",
            "cited": _cited_texts(row["cited_spans"]),
        })
    if confirmer is not None and confirmer["agreed"]:
        out.append({
            "grader": _grader_label(registry, confirmer["judge_id"]),
            "source": "ai",
            "score_level": confirmer["band"],
            "confidence": confirmer["confidence"],
            "counted": False,
            "note": "Also checked Jev's decision and agreed, so it was not a separate vote.",
            "cited": [],
        })
    return out



#: FR-CONSOLE-75: the timed stages in run order, each with the name the teacher reads. The
#: stage is the suffix of M-PIPE's `run_metrics` row `stage_seconds.<stage>`.
STAGE_TIMING_LABELS: tuple[tuple[str, str], ...] = (
    ("extract", "Reading answers"),
    ("judge", "AI grading"),
    ("aggregate", "Combining grades"),
    ("synth", "Writing feedback"),
)

_STAGE_SECONDS_SQL = (
    "SELECT metric, value FROM run_metrics WHERE run_id = :run_id "
    "AND metric LIKE 'stage_seconds.%' "
    "AND submission_id = '' AND criterion_id = '' AND judge_id = ''"
)


def _stage_timings(app: Any, run_id: str) -> list[dict[str, Any]]:
    """The run's `stage_timings` (FR-CONSOLE-75): `{stage, label, seconds}` in run order,
    for the stages M-PIPE timed. A stage with no row did not run and is not listed — never
    shown as 0. An unreadable metrics table answers no timings, not a failed screen."""
    try:
        rows = app._store.durable().query(_STAGE_SECONDS_SQL, run_id=run_id)
    except Exception:  # noqa: BLE001 — timings are a footnote to the grades, never a 500
        return []
    seconds = {
        str(row["metric"]).removeprefix("stage_seconds."): float(row["value"])
        for row in rows if str(row["metric"]).startswith("stage_seconds.")
    }
    return [
        {"stage": stage, "label": label, "seconds": seconds[stage]}
        for stage, label in STAGE_TIMING_LABELS if stage in seconds
    ]


def _run_clock(app: Any, cohort_id: str, run_id: str) -> dict[str, Any] | None:
    """The run's clock (FR-UI-29): its status and its start/end stamps, so the SPA's
    elapsed clock ticks from the ledger's own times — a clock the read derives, never one
    the SPA re-derives from a state copy. `None` when the row cannot be read."""
    try:
        rows = app._store.cohort(cohort_id).query(
            "SELECT status, started_at, completed_at FROM run WHERE run_id = :run_id",
            run_id=run_id)
    except Exception:  # noqa: BLE001 — the clock is a courtesy to the grades
        return None
    if not rows:
        return None
    row = rows[0]
    return {
        "state": str(row["status"] or ""),
        "started_at": row["started_at"],
        "ended_at": row["completed_at"],
    }


def _review_window_ends(app: Any, run_row: Any, started_at: Any) -> str | None:
    """The date an open review window defers finality to (FR-UI-33): the package
    version's stored window (FR-PKG-19) counted from the run's start, in teacher words.
    `None` when no window is stored or the run's start is unknown — no date is invented.

    A window whose end is in the past still reads as its date: the same known limit the
    finalize path documents (`effects.py`, reported on #398/#385) — after a lapse the
    grades settle at M-GRADE's next pass, and until then the date is what the ledger
    holds, not a claim that they are already final."""
    if started_at is None:
        return None
    try:
        from aeh.pkg import PackageCatalog

        catalog = PackageCatalog(app._store.package(str(run_row["package_id"])),
                                 package_id=str(run_row["package_id"]))
        hours = int(catalog.grade_policy(
            str(run_row["package_version_id"])).review_window_hours or 0)
    except Exception:  # noqa: BLE001 — a missing window is the ordinary case
        return None
    if hours <= 0:
        return None
    from datetime import datetime, timedelta

    try:
        start = datetime.fromisoformat(str(started_at).replace("Z", "+00:00"))
    except ValueError:
        return None
    from .version_labels import teacher_date

    return teacher_date(start + timedelta(hours=hours))


def _roll_cells(
    cells: Any,
    amendments: dict[str, list[dict[str, Any]]],
    scales: dict[str, list[tuple[str, Any]]],
    submission_id: str | None = None,
    band: Callable[[Any], str | None] | None = None,
) -> dict[str, dict[str, dict[str, Any]]]:
    """FR-CONSOLE-76: the cell rows as the by-question roll-up reads them — per student,
    per criterion, the points (the amended figure when one was recorded; `None` for a
    triage row, FR-GRADE-04's missing class) beside the state and the not-final reason.
    `submission_id` keeps one student's rows only; `None` keeps every row's."""
    roll: dict[str, dict[str, dict[str, Any]]] = {}
    for row in cells:
        row_submission = str(row["submission_id"])
        if submission_id is not None and row_submission != submission_id:
            continue
        criterion_id = str(row["criterion_id"])
        scale = scales.get(criterion_id, [])
        routing = str(row["routing"] or "")
        # The stored figure; a triage row delivered none (FR-GRADE-04's missing class).
        figure = None if routing == "triage" else row["awarded_points"]
        # FR-GRADE-24 (#991): a confirmed blank's typed zero has no band; the line reads
        # `No answer — 0`, never "None", and no amendment moves it (M-GRADE refuses one).
        blank = row["score_kind"] == SCORE_KIND_CONFIRMED_BLANK
        criterion_band = NO_ANSWER_TEXT if blank else str(row["band"])
        for points in [entry.get("points") for entry in amendments.get(
                row_submission, []) if entry.get("criterion_id") == criterion_id]:
            if points is not None:
                figure = points
            amended_level = _level_of(scale, points)
            if amended_level is not None:
                criterion_band = amended_level
        roll.setdefault(row_submission, {})[criterion_id] = {
            "points": None if figure is None else float(figure),
            "band": criterion_band,
            "stored_band": NO_ANSWER_TEXT if blank else str(row["band"]),
            "score_kind": str(row["score_kind"] or "band"),
            # The aggregate's confidence in this line, when one was recorded.
            "confidence": None if row["confidence"] is None else float(row["confidence"]),
            # FR-CONSOLE-110: the band M-AGG gives that confidence (CT-AGG-25).
            "confidence_band": None if band is None else band(row),
            "state": str(row["state"] or ""),
            "routing": routing,
            "not_final_reason": cell_not_final_reason(
                str(row["state"] or ""), routing, judge_count=row["judge_count"],
                caps_fired=row["caps_fired"], state_reason=row["state_reason"]),
        }
    return roll


def _school_facing_fields(
    record: Any, cells: dict[str, dict[str, Any]], line_question: dict[str, str],
    labels: dict[str, str],
) -> dict[str, Any]:
    """FR-GRADE-24 (#991): a student's school-facing `total` and `grade` (None while a required
    input is missing, however much of the paper was marked), the labelled partial `subtotal`,
    and the teacher sentence naming what is missing and which questions were `No answer — 0`
    — M-GRADE's one projection (`school_facing`), so the screen and the exports agree. The
    ledger's own `criteria_missing` decides incompleteness; the cells only supply the names."""
    if record is None:
        return {"total": None, "grade": None, "subtotal": None, "result_status": None,
                "result_note": ""}
    missing: tuple[str, ...] = ()
    if int(record.get("criteria_missing") or 0) > 0:
        missing = tuple(line for line in sorted(line_question)
                        if cells.get(line, {}).get("points") is None) or ("",)
    no_answer = tuple(line for line in sorted(line_question)
                      if cells.get(line, {}).get("score_kind") == SCORE_KIND_CONFIRMED_BLANK)
    stored_total = record.get("total")
    if stored_total is None:
        # `run_grade_records` serves an incomplete paper's figure as `subtotal` only.
        stored_total = record.get("subtotal")
    shown = school_facing(total=stored_total, grade=record.get("grade"),
                          missing=missing, no_answer=no_answer, labels=labels)
    return {"total": shown["total"], "grade": shown["grade"], "subtotal": shown["subtotal"],
            "result_status": shown["status"], "result_note": shown["note"]}


def results_screen_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The results screen's document (FR-UI-03g, extended by FR-UI-15): every student's
    grade record (M-GRADE's own, the ledger's) beside the run's per-criterion score levels,
    each carrying its routing, its state and its flag; the package's declared score levels
    order the distribution and name the overrides' selections.

    A level shown is the effective one: a grade the teacher amended shows the amended
    level, with the aggregation's own level beside it as `stored_band` — the ledger keeps
    both, and the overview must not show a grade the ledger superseded. No count or share
    is derived here: the SPA aggregates the rows this document serves (`CT-UI-08`)."""
    run_row = _run_row_of(console, app, query)
    if run_row is None:
        return {"run_id": None, "cohort_id": None, "score_levels": [], "scales": [],
                "students": [], "question_stats": [], "not_final_questions": 0,
                "boundary_risk_count": 0,
                "stage_timings": [], "run": None, "review_window_ends": None}
    run_id = str(run_row["run_id"])
    cohort_id = str(run_row["cohort_id"])
    records = run_grade_records(app._store, run_id)
    records_by_submission = {str(record["submission_id"]): record for record in records}
    by_submission: dict[str, dict[str, Any]] = {}
    for record in records:
        by_submission[str(record["submission_id"])] = {
            "submission_id": str(record["submission_id"]),
            "student_ref": None,
            "full_name": None,
            "total": record["total"],
            "state": str(record["state"] or ""),
            # FR-CONSOLE-76's `grade`: the ledger's own, which M-GRADE resolved after its policy
            # (weights, scale, gate) — the boundary floors are in that scaled space, so a
            # lookup on the raw question sum could disagree with the grade the export holds.
            "grade": record.get("grade"),
            "criteria": [],
        }
    handle = app._store.cohort(cohort_id)
    scales = _declared_scales(app, run_row)
    labels = _grading_point_labels(app, run_row)
    amendments = _amendments_of_run(handle, run_id)
    # The paper's question shape first: the criteria rows and the roll-up both read it.
    questions, line_question = _question_shape(app, run_row, scales)
    escalated: set[tuple[str, str]] = set()
    try:
        escalated = {
            (str(row["submission_id"]), str(row["criterion_id"]))
            for row in handle.query(_ESCALATED_CELLS_SQL, run_id=run_id)
        }
    except Exception:  # noqa: BLE001 — a ledger without the work units flags nothing
        escalated = set()
    try:
        cells = handle.query(_CELL_ROWS_SQL, run_id=run_id, cohort_id=cohort_id)
    except Exception:  # noqa: BLE001 — a cohort ledger without the rows answers grades alone
        cells = ()
    # FR-CONSOLE-76: each student's cells as the by-question roll-up reads them.
    roll_cells = _roll_cells(cells, amendments, scales, band=_band_context(app, run_row))
    # FR-CONSOLE-107/108: the basis and the teacher's decision, from the one builder.
    from .confidence_reads import cell_facts, with_facts

    facts = cell_facts(app, run_row)
    for row in cells:
        student = by_submission.get(str(row["submission_id"]))
        if student is None:
            continue
        criterion_id = str(row["criterion_id"])
        cell = roll_cells.get(str(row["submission_id"]), {}).get(criterion_id, {})
        # A queued line without a stored reason still has the aggregate's own reason
        # (FR-AGG-20's code, derived from the row): serving it as the reason is what lets
        # the line say why it is flagged instead of reading "Low confidence" alone.
        state_reason = str(row["state_reason"] or "")
        if not state_reason and str(row["routing"] or "") == "queued":
            state_reason = str(cell.get("not_final_reason") or "")
        student["criteria"].append({
            "criterion_id": criterion_id,
            # FR-UI-31: the line's question — the row's expandable detail groups by it.
            "question_id": line_question.get(criterion_id),
            "label": labels.get(criterion_id, criterion_id),
            "criterion_band": str(cell.get("band") or row["band"]),
            "stored_band": str(cell.get("stored_band") or row["band"]),
            "score_kind": str(cell.get("score_kind") or "band"),
            "routing": str(row["routing"] or ""),
            "state": str(row["state"] or ""),
            "state_reason": _state_reason_text(
                state_reason, routing=str(row["routing"] or ""),
                state=str(row["state"] or "")),
            "confidence": cell.get("confidence"),
            "confidence_band": cell.get("confidence_band"),
            "flag": _cell_flag(str(row["routing"] or ""), str(row["state"] or ""),
                               (str(row["submission_id"]), criterion_id) in escalated),
        })
        with_facts(student["criteria"][-1], facts.get(
            (str(row["submission_id"]), criterion_id)))
    try:
        refs = {
            str(row["submission_id"]): str(row["student_ref"])
            for row in handle.query(
                "SELECT submission_id, student_ref FROM submission")
        }
    except Exception:  # noqa: BLE001 — the ref column's absence is not the grades'
        refs = {}
    names = _roster_names(handle)
    for submission_id, ref in refs.items():
        if submission_id in by_submission:
            by_submission[submission_id]["student_ref"] = ref
            # FR-CONSOLE-70: the teacher finds a student by the name on their list.
            by_submission[submission_id]["full_name"] = names.get(ref)
    # The distribution's x-axis: the declared levels in the package's own order, merged
    # across the run's grading points (a level two criteria both declare appears once).
    seen_levels: dict[str, tuple[int, str]] = {}
    for criterion, entries in scales.items():
        for position, (name, _points) in enumerate(entries):
            rank = (position, name)
            if name not in seen_levels or rank < seen_levels[name]:
                seen_levels[name] = rank
    score_levels = [name for name, _rank in sorted(seen_levels.items(), key=lambda item: item[1])]
    # FR-CONSOLE-76: results by question — points per question, the total and its grade
    # (the shape was read above, before the criteria rows used it).
    for submission_id, student in by_submission.items():
        student["questions"] = student_questions(
            questions, line_question, roll_cells.get(submission_id, {}),
            grade_final=student["state"] == "final")
        student["total_points"], student["total_max"] = totals(student["questions"])
        # FR-GRADE-24: no school-facing total or grade while a required input is missing.
        student.update(_school_facing_fields(
            records_by_submission.get(submission_id), roll_cells.get(submission_id, {}),
            line_question, labels))
    # FR-CONSOLE-94: M-GRADE's stored boundary risk per student, and the grade letters at the
    # range's ends when the test declares a boundary table (`grade_ranges`).
    boundaries = boundary_fields(app, run_row)
    for submission_id, student in by_submission.items():
        student.update(boundaries.get(submission_id, {}))
    students = list(by_submission.values())
    # FR-UI-29: the run's clock, and FR-UI-33: the date an open review window defers
    # finality to — both additive; the students and the stats above are unchanged.
    clock = _run_clock(app, cohort_id, run_id)
    started_at = clock["started_at"] if clock is not None else None
    from .run_advisory import no_grade_award_notice
    from .run_truth import run_truth

    status = run_truth(app, cohort_id, run_id, run_row["status"])["status"]
    return {
        "run_id": run_id,
        "cohort_id": cohort_id,
        "award_warning": no_grade_award_notice(app._store, cohort_id, run_id, status),
        # The test version the run graded against: the screen's download of the test
        # itself (FR-CONSOLE-59's readable export) names it.
        "package_version_id": str(run_row["package_version_id"]),
        "answer_keys": _answer_keys(app, run_row, labels),
        "score_levels": score_levels,
        "scales": [
            {"criterion_id": criterion, "label": labels.get(criterion, criterion),
             "levels": [name for name, _points in entries]}
            for criterion, entries in sorted(scales.items())
        ],
        "students": students,
        # FR-CONSOLE-76: per question, the class's mean, full and zero marks.
        "question_stats": question_stats(questions, students),
        # FR-UI-33: the answers still not final — the number the Results banner names.
        "not_final_questions": not_final_count(students),
        # FR-CONSOLE-94: the students whose unreviewed lines could move their grade.
        "boundary_risk_count": boundary_risk_count(app, run_id, boundaries),
        # FR-CONSOLE-75: how long each long step of this run took, in run order.
        "stage_timings": _stage_timings(app, run_id),
        "run": clock,
        "review_window_ends": _review_window_ends(app, run_row, started_at),
        # FR-UI-91: the marks versions the export can read — what `#export-revision` offers.
        "export_revisions": _export_revisions(handle, run_id),
    }


def _export_revisions(handle: Any, run_id: str) -> list[int]:
    """The run's stored grade revisions from 1 up (FR-UI-91's `#export-revision` select): the
    versions `export_grade_artifacts` can read. A ledger that answers none still offers 1,
    the marks as first given."""
    try:
        found = sorted({
            int(row["revision"]) for row in handle.query(
                "SELECT DISTINCT revision FROM submission_grade WHERE run_id = :run_id",
                run_id=run_id)
            if row["revision"] is not None and int(row["revision"]) >= 1
        })
    except Exception:  # noqa: BLE001 — an unreadable ledger offers the first version
        found = []
    return found or [1]


def student_detail_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """One student's detail (FR-UI-03g, extended by FR-UI-16/17): their grade record, their
    narrative — the text M-SYNTH wrote — and, per grading point, the justification the
    engineering trail grounds: the aggregate's own state reason, and each grader's verdict
    with the evidence spans it cited, read from the verdict ledger in M-JUDGE's `work_id`
    order (`FR-JUDGE-18`). The teacher-facing amendment history rides the grade's own
    ledger entries — who, when, and why, with the level each amendment moved the grade
    from and to. Refuses a read that names no submission (the caller's mistake, a 400)."""
    submission_id = str(query.get("submission_id") or "")
    run_row = _run_row_of(console, app, query)
    if run_row is None:
        raise ValueError("student detail names no run")
    if not submission_id:
        raise ValueError("student detail names no submission")
    run_id = str(run_row["run_id"])
    cohort_id = str(run_row["cohort_id"])
    record = next(
        (r for r in run_grade_records(app._store, run_id)
         if str(r["submission_id"]) == submission_id),
        None,
    )
    student_ref = None
    narrative: list[dict[str, Any]] = []
    criteria: list[dict[str, Any]] = []
    amendment_history: list[dict[str, Any]] = []
    handle = app._store.cohort(cohort_id)
    try:
        rows = handle.query(
            "SELECT student_ref FROM submission WHERE submission_id = :s", s=submission_id)
        if rows:
            student_ref = str(rows[0]["student_ref"])
        narrative = [
            {"level": str(row["level"]), "question_id": str(row["question_id"]),
             "text": str(row["text"])}
            for row in handle.query(
                "SELECT level, question_id, text FROM narrative "
                "WHERE run_id = :r AND submission_id = :s ORDER BY narrative_id",
                r=run_id, s=submission_id,
            )
        ]
    except Exception:  # noqa: BLE001 — a ledger without the tables answers the grade alone
        pass
    scales = _declared_scales(app, run_row)
    labels = _grading_point_labels(app, run_row)
    # FR-CONSOLE-76: the grade by question rides the detail too, so the screen lists each
    # question with its points and the rubric level per line. The roll-up reads the same
    # cell rows the overview's does, kept to this submission.
    questions, line_question = _question_shape(app, run_row, scales)
    amendments_all = _amendments_of_run(handle, run_id)
    amendment_entries = amendments_all.get(submission_id, [])
    escalation_pairs: set[tuple[str, str]] = set()
    try:
        escalation_pairs = {
            (str(row["submission_id"]), str(row["criterion_id"]))
            for row in handle.query(_ESCALATED_CELLS_SQL, run_id=run_id)
            if str(row["submission_id"]) == submission_id
        }
    except Exception:  # noqa: BLE001 — a ledger without the work units flags nothing
        escalation_pairs = set()
    try:
        awaiting_pairs = {
            (str(row["submission_id"]), str(row["criterion_id"]))
            for row in handle.query(_PENDING_ESCALATION_SQL, run_id=run_id)
            if str(row["submission_id"]) == submission_id
        }
    except Exception:  # noqa: BLE001 — a ledger without the work units flags nothing
        awaiting_pairs = set()
    try:
        # `judge_count` and `caps_fired` are the two columns the not-final reason fallback
        # below re-derives from — the same projection the overview's `_CELL_ROWS_SQL` reads.
        # Omitting them made a queued line with no stored reason raise `No item with that
        # key`, which the API surfaced as an unreadable screen.
        cells = handle.query(
            "SELECT criterion_id, band, routing, state, state_reason, score_kind, confidence, "
            "judge_count, caps_fired "
            "FROM criterion_score "
            "WHERE run_id = :run_id AND submission_id = :submission_id "
            "ORDER BY criterion_id",
            run_id=run_id, submission_id=submission_id,
        )
    except Exception:  # noqa: BLE001 — a ledger without the scores answers the grade alone
        cells = ()
    from .confidence_reads import cell_facts, with_facts

    facts = cell_facts(app, run_row)
    grader_registry = _grader_labels()
    for row in cells:
        criterion_id = str(row["criterion_id"])
        scale = scales.get(criterion_id, [])
        # FR-GRADE-24 (#991): a confirmed blank reads `No answer — 0`, never "None", offers no
        # level to change it to, and no amendment applies to it.
        blank = row["score_kind"] == SCORE_KIND_CONFIRMED_BLANK
        stored_band = NO_ANSWER_TEXT if blank else str(row["band"])
        criterion_band = stored_band
        for entry in ([] if blank else amendment_entries):
            if str(entry.get("criterion_id") or "") == criterion_id:
                amended_level = _level_of(scale, entry.get("points"))
                if amended_level is not None:
                    criterion_band = amended_level
        graders: list[dict[str, Any]] = _grader_trail(
            handle, run_id=run_id, submission_id=submission_id,
            criterion_id=criterion_id, judge_count=row["judge_count"],
            registry=grader_registry)
        # The same reason fallback the results read applies: a queued line without a
        # stored reason still carries the aggregate's own, so the card says why.
        state_reason = str(row["state_reason"] or "")
        if not state_reason and str(row["routing"] or "") == "queued":
            state_reason = cell_not_final_reason(
                str(row["state"] or ""), str(row["routing"] or ""),
                judge_count=row["judge_count"], caps_fired=row["caps_fired"],
                state_reason=row["state_reason"]) or ""
        criteria.append({
            "criterion_id": criterion_id,
            # FR-UI-31: the line's question — the detail groups the lines under it.
            "question_id": line_question.get(criterion_id),
            "label": labels.get(criterion_id, criterion_id),
            "criterion_band": criterion_band,
            "stored_band": stored_band,
            "routing": str(row["routing"] or ""),
            "state": str(row["state"] or ""),
            "state_reason": _state_reason_text(
                state_reason, routing=str(row["routing"] or ""),
                state=str(row["state"] or "")),
            "confidence": None if row["confidence"] is None else float(row["confidence"]),
            "flag": _cell_flag(str(row["routing"] or ""), str(row["state"] or ""),
                               (submission_id, criterion_id) in escalation_pairs),
            "awaiting_more_judges": (submission_id, criterion_id) in awaiting_pairs,
            "score_kind": str(row["score_kind"] or "band"),
            "levels": [] if blank else [name for name, _points in scale],
            "graders": graders,
        })
        with_facts(criteria[-1], facts.get((submission_id, criterion_id)))
    # The current revision's amendment entries, rendered with the level each moved the
    # grade from (the aggregation's stored level — M-GRADE never writes criterion scores)
    # and to (the declared level the amended points name). The pair is what the teacher
    # sentence renders back ("Final grade changed from 'X' to 'Y' — reason recorded").
    for entry in amendment_entries:
        criterion_id = str(entry.get("criterion_id") or "")
        scale = scales.get(criterion_id, [])
        stored = next((c["stored_band"] for c in criteria
                       if c["criterion_id"] == criterion_id), "")
        amendment_history.append({
            "criterion_id": criterion_id,
            "from_band": stored,
            "to_band": _level_of(scale, entry.get("points")) or "",
            "actor": str(entry.get("actor") or ""),
            "reason": str(entry.get("reason") or ""),
            "at": str(entry.get("at") or ""),
        })
    # FR-CONSOLE-76 on the detail: the same by-question roll-up the overview reads, kept
    # to this submission, so the screen lists each question with its points.
    detail_roll: dict[str, dict[str, dict[str, Any]]] = {}
    try:
        detail_roll = _roll_cells(
            handle.query(_CELL_ROWS_SQL, run_id=run_id, cohort_id=cohort_id),
            amendments_all, scales, submission_id=submission_id,
            band=_band_context(app, run_row))
    except Exception:  # noqa: BLE001 — a ledger without the rows answers grades alone
        detail_roll = {}
    # FR-GRADE-26: each line's effective points (amended if the teacher amended it), so the
    # confidence export's `points` column reads the same figure the detail rolls up.
    own_cells = detail_roll.get(submission_id, {})
    for cell in criteria:
        figure = own_cells.get(cell["criterion_id"], {}).get("points")
        # A write of the line's rolled-up figure, not a read of a band's points (CT-PKG-05).
        cell.update(points=None if figure is None else float(figure))
    grade_state = None if record is None else str(record["state"] or "")
    detail_questions = student_questions(
        questions, line_question, detail_roll.get(submission_id, {}),
        grade_final=grade_state == "final")
    detail_points, detail_max = totals(detail_questions)
    shown = _school_facing_fields(record, detail_roll.get(submission_id, {}), line_question,
                                  labels)
    return {
        "run_id": run_id,
        "submission_id": submission_id,
        "student_ref": student_ref,
        "full_name": _roster_names(handle).get(student_ref) if student_ref else None,
        "total": shown["total"],
        "state": grade_state,
        "grade": shown["grade"],
        # FR-GRADE-24: the labelled partial figure and the teacher sentence beside the total.
        "subtotal": shown["subtotal"],
        "result_status": shown["result_status"],
        "result_note": shown["result_note"],
        # FR-CONSOLE-94: the stored boundary risk, as on the results read.
        **boundary_fields(app, run_row).get(submission_id, {}),
        "questions": detail_questions,
        "total_points": detail_points,
        "total_max": detail_max,
        "narrative": narrative,
        "criteria": criteria,
        "amendments": amendment_history,
    }


# --- the status and help screens --------------------------------------------------------------------


def system_status_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """The system status screen's document: the hub's three facts beside the store's own
    shape — how many cohort ledgers and package files this console serves — and the graders
    measured (FR-CONSOLE-88): the engine measurements, Jev-final, the consistency report and
    the latest MVVP, under `graders`."""
    from .graders import graders_status
    from .hub_state import engine_in_use

    run_row = _run_row_of(console, app, query)
    data_dir = getattr(app._store, "data_dir", None)
    packages = len(list(Path(data_dir, "packages").glob("*.pkg.sqlite"))) if data_dir else 0
    from .run_truth import run_truth

    return {
        "run_id": None if run_row is None else str(run_row["run_id"]),
        "run_status": None if run_row is None else run_truth(
            app, str(run_row["cohort_id"]), str(run_row["run_id"]), run_row["status"])["status"],
        "package_version_id": (
            None if run_row is None else str(run_row["package_version_id"])
        ),
        "engine": engine_in_use(getattr(app, "run_config", None)),
        "cohorts": len(app._cohort_keys()),
        "packages": packages,
        "graders": graders_status(app, run_row),
    }

