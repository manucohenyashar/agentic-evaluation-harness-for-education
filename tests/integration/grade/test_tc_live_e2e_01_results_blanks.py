"""`TC-LIVE-E2E-01` (#985, TS-187) — the results journey over a real store: blanks, ordinary
work and a parked paper, read and exported.

Test plan §4.8.1.6: *"Upload B with a blank MCQ, a blank open question, a continuation drawing
and one parked paper. Run with a real store and recorded transport, view named student results
and export. The independently authored mark sheet has `No answer — 0`, ordinary scored work and
a separate named incomplete paper. Fail if either blank is parked/judged, parked paper gets a
zero, or workbook/download disagrees."* Rung 3, P0.

**The world.** A real store and package: `C1/Q1` is a deterministic MCQ, `C2/Q2` an open
question and `C3/Q3` the continuation drawing. `S-blank` has a blank Q1 region plus recorded
`confirmed_blank` facts for all three questions; `S-ordinary` answers Q1 (the ordinary scored
work) and carries the same recorded blanks for the open questions; `S-parked` is not admitted.
The manifest is frozen by Start, so the open-question blanks are planned as nonresponse work —
never judged — and the deterministic MCQ is scored by the shipped `score_nonresponse` path
(#990). Both paths are exercised.

**Why #996 is load-bearing.** `M-DET`'s pure `score_nonresponse` and the deterministic typed
zero landed with #990, but the *run-scoped* execution of a nonresponse unit is #996's
`NonresponseWorker`: without it, the open-question blanks never commit and the run cannot reach
`results_ready`. A blank MCQ alone would be a deterministic unit and would not prove this; the
open-question and continuation blanks are the units that make the worker necessary.

**Written-ahead state.** The issue says "yes"; this case is genuinely ahead of **#996**
("Execute run-scoped nonresponse scoring without inference", PR #1029). The test `require()`s
`aeh.det:NonresponseWorker` and carries a `WRITTEN_AHEAD_BLOCKERS` entry keyed on that symbol:
it fails with `NotImplementedYet ... (blocked on #996)`, never an import or setup error, and
turns green when the worker lands.
"""

from __future__ import annotations

import csv
import io

import pytest

from aeh.conf import CohortRef, resolve_run_config
from aeh.grade.exports import export_grade_artifacts
from aeh.grade.results import run_grade_records
from aeh.grade.results_revision import (
    CRITERION_NO_ANSWER,
    NO_ANSWER_TEXT,
    RESULT_INCOMPLETE,
    prepare_results,
)
from aeh.grade.service import GradingService
from aeh.grade.workbook import grade_workbook_bytes
from aeh.orch import Orchestrator
from aeh.orch.run_manifest import load_manifest
from aeh.pkg import PackageCatalog
from aeh.pipeline import (
    DriveSpec,
    RunSupervisor,
    run_command,
    run_status,
    thread_launcher,
)
from aeh.store import open_store
from tests.support.conf_builders import edge_cfg
from tests.support.console_world import STAMP
from tests.support.det_vocabulary import (
    seed_answer_region,
    seed_confirmed_blank,
    seed_head_document,
)
from tests.support.impl import require
from tests.support.live_release_journeys import REFUSING_PROVIDER, wait_until

pytestmark = [pytest.mark.integration, pytest.mark.writtenahead]

BLANK = "S-blank"
ORDINARY = "S-ordinary"
PARKED = "S-parked"
COHORT = "c-ts187-e2e01"
RUN = "r-ts187-e2e01"
PACKAGE = "pkg-ts187-e2e01"
MCQ = ("C1", "Q1")
OPEN = (("C2", "Q2"), ("C3", "Q3"))


def _seed_world(store):
    """The package, cohort, documents, answers and facts the journey reads."""
    from aeh.ingest.answer_facts import blank_rule_version

    handle = store.package(PACKAGE)
    with handle.transaction() as tx:
        tx.execute("INSERT INTO package (package_id, created_at) VALUES (:p, :t)",
                   p=PACKAGE, t=STAMP)
    catalog = PackageCatalog(handle, package_id=PACKAGE)
    version = catalog.create_version(None)
    criterion_id, question_id = MCQ
    catalog.add_criterion(version, criterion_id, question_id=question_id, kind="mcq",
                          band_count=2)
    catalog.add_band(version, criterion_id, 0, "incorrect", 0.0)
    catalog.add_band(version, criterion_id, 1, "correct", 1.0)
    catalog.set_mcq_options(version, criterion_id, [("A", "Option A"), ("B", "Option B")])
    catalog.set_answer_key(version, criterion_id, ("A",))
    for criterion_id, question_id in OPEN:
        catalog.add_criterion(version, criterion_id, question_id=question_id, kind="open",
                              max_points=4.0, scoring_model="holistic")

    cohort = store.cohort(COHORT)
    with cohort.transaction() as tx:
        tx.execute("INSERT INTO cohort (cohort_id, consent_class, created_at) "
                   "VALUES (:c, 'synthetic', :t)", c=COHORT, t=STAMP)
        for submission_id in (BLANK, ORDINARY, PARKED):
            tx.execute("INSERT INTO submission (submission_id, cohort_id, student_ref) "
                       "VALUES (:s, :c, :r)", s=submission_id, c=COHORT,
                       r=f"ref-{submission_id}")

    rule_version = blank_rule_version()
    assert rule_version, "fixture: the blank rule is off; enable it before seeding"
    # S-blank: the MCQ read is blank (so det consults the fact) and every question has a fact.
    blank_document = seed_head_document(store, COHORT, BLANK)
    seed_answer_region(store, COHORT, blank_document, "Q1", content_state="blank")
    for _, question_id in (MCQ, *OPEN):
        seed_confirmed_blank(store, COHORT, BLANK, question_id, version,
                             document_id=blank_document, rule_version=rule_version)
    # S-ordinary: the MCQ is answered (the ordinary scored work); the open questions are blanks.
    ordinary_document = seed_head_document(store, COHORT, ORDINARY)
    seed_answer_region(store, COHORT, ordinary_document, "Q1", selection="A")
    for _, question_id in OPEN:
        seed_confirmed_blank(store, COHORT, ORDINARY, question_id, version,
                             document_id=ordinary_document, rule_version=rule_version)
    # S-parked: not admitted; it has a document but no answers and no facts.
    seed_head_document(store, COHORT, PARKED)
    with cohort.transaction() as tx:
        tx.execute("UPDATE submission SET ingest_status = 'unreadable', quarantined = 1 "
                   "WHERE submission_id = :s", s=PARKED)

    resolved = resolve_run_config(
        edge_cfg(), CohortRef(cohort_id=COHORT, consent_class="synthetic"))
    run_id = Orchestrator(store, clock=lambda: STAMP).create_run(
        COHORT, version, resolved, run_id=RUN)
    return {"cohort_id": COHORT, "run_id": run_id, "package_version_id": version,
            "run_config": resolved}


def _stages(units, submission_id):
    return sorted(unit["stage"] for unit in units if unit["submission_id"] == submission_id)


def test_tc_live_e2e_01_blank_zero_ordinary_mark_and_parked_paper(
        tmp_data_dir, monkeypatch) -> None:
    """`TC-LIVE-E2E-01`: a confirmed blank is `No answer — 0`, ordinary work scores, the parked
    paper is a separate named incomplete paper, and the CSV and workbook agree."""
    require("aeh.det", "NonresponseWorker", issue="#996")
    # The blank-evidence rule is off in production (§4.8.9 pilots it); the case enables it as a
    # test input so the manifest pins a rule version and can plan nonresponse work.
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "on")
    store = open_store(tmp_data_dir)
    try:
        world = _seed_world(store)
        key = (world["cohort_id"], world["run_id"])
        receipt = run_command(store, key, "start",
                              expected_revision=run_status(store, key).revision,
                              wake=False)
        assert receipt.accepted, f"TC-LIVE-E2E-01: Start was refused: {receipt!r}"

        manifest = load_manifest(store.cohort(world["cohort_id"]).query, world["run_id"])
        assert manifest is not None, "TC-LIVE-E2E-01: the run pinned no manifest"
        blank = manifest.member(BLANK)
        assert blank is not None and blank.admitted, blank
        assert len(blank.blank_facts) == 3, (
            f"TC-LIVE-E2E-01: the blank paper pinned {blank.blank_facts!r}, not three facts")
        ordinary = manifest.member(ORDINARY)
        assert ordinary is not None and ordinary.admitted, ordinary
        assert len(ordinary.blank_facts) == 2, ordinary.blank_facts
        parked = manifest.member(PARKED)
        assert parked is not None and not parked.admitted, parked

        # The run-scoped enumeration happens under the driver's claim (no explicit call here:
        # a pre-Start enumeration would pin the run as legacy and lose the blank policy).
        spec = DriveSpec(run_config=world["run_config"], provider=REFUSING_PROVIDER)
        supervisor = RunSupervisor(store.data_dir, launcher=thread_launcher,
                                   spec_for=lambda *_a, **_k: spec)
        supervisor.reconcile_once()
        wait_until(lambda: run_status(store, key).state == "results_ready",
                   "the run to become results_ready", timeout_s=120.0)

        # --- the planner's work: blanks are nonresponse only; the parked paper no judged work --
        units = [dict(row) for row in store.cohort(world["cohort_id"]).query(
            "SELECT stage, submission_id FROM work_unit WHERE run_id = :r",
            r=world["run_id"])]
        assert _stages(units, BLANK) == ["deterministic", "nonresponse", "nonresponse"], (
            _stages(units, BLANK))
        assert _stages(units, ORDINARY) == ["deterministic", "nonresponse", "nonresponse"], (
            _stages(units, ORDINARY))
        # FR-ORCH-08's deterministic admit-all exception plans the parked paper's MCQ unit;
        # it gets no judged or nonresponse work, and no zero.
        assert _stages(units, PARKED) == ["deterministic"], _stages(units, PARKED)

        # --- the results revision: exact per-criterion text --------------------------------
        cohort, row = GradingService(store)._find_run(world["run_id"])
        policy = GradingService(store)._policy_surface(
            store.package(row["package_id"]), row["package_id"],
            row["package_version_id"])
        typed = [dict(r) for r in cohort.query(
            "SELECT submission_id, criterion_id, points, routing, state, score_kind, band "
            "FROM criterion_score WHERE run_id = :r", r=world["run_id"])]
        revision = prepare_results(world["run_id"], manifest, typed, policy)
        by_submission = {student.submission_id: student for student in revision.students}
        blank_result = by_submission[BLANK]
        assert blank_result.status == "complete", blank_result
        assert blank_result.total == 0.0, blank_result
        assert blank_result.no_answer == ("C1", "C2", "C3"), blank_result
        assert all(c.status == CRITERION_NO_ANSWER and c.text == NO_ANSWER_TEXT
                   for c in blank_result.criteria), blank_result.criteria
        ordinary_result = by_submission[ORDINARY]
        assert ordinary_result.status == "complete" and ordinary_result.total == 1.0, (
            ordinary_result)
        parked_result = by_submission[PARKED]
        assert parked_result.status == RESULT_INCOMPLETE and parked_result.total is None, (
            parked_result)

        # --- the two exports agree with the revision --------------------------------------
        records = {record["submission_id"]: record for record in
                   run_grade_records(store, world["run_id"])}
        assert records[PARKED]["criteria_missing"], records[PARKED]
        (grade_revision,) = [int(r["revision"]) for r in cohort.query(
            "SELECT revision FROM submission_grade WHERE run_id = :r AND is_current = 1 "
            "LIMIT 1", r=world["run_id"])]
        dest = tmp_data_dir / "export"
        artifacts = export_grade_artifacts(world["run_id"], grade_revision, dest, store=store)
        with artifacts.csv_path.open(newline="", encoding="utf-8") as handle:
            marks = {entry["submission_id"]: entry for entry in csv.DictReader(handle)}
        assert marks[BLANK]["mark"] == "0.00", marks[BLANK]
        assert NO_ANSWER_TEXT in marks[BLANK]["result_note"], marks[BLANK]
        assert marks[ORDINARY]["mark"] == "1.00", marks[ORDINARY]
        assert marks[PARKED]["mark"] == "", marks[PARKED]
        assert marks[PARKED]["result_note"].startswith("Incomplete"), marks[PARKED]

        from openpyxl import load_workbook

        workbook = grade_workbook_bytes(world["run_id"], grade_revision, store=store)
        sheet = load_workbook(io.BytesIO(workbook.body)).active
        rows = list(sheet.iter_rows(values_only=True))
        header = rows[0]
        cells = {entry[header.index("submission_id")]: dict(zip(header, entry))
                 for entry in rows[1:]}
        assert float(cells[BLANK]["mark"]) == 0.0, cells[BLANK]
        assert NO_ANSWER_TEXT in cells[BLANK]["result_note"], cells[BLANK]
        assert float(cells[ORDINARY]["mark"]) == 1.0, cells[ORDINARY]
        assert cells[PARKED]["mark"] in (None, ""), cells[PARKED]
        assert float(cells[BLANK]["mark"]) == float(marks[BLANK]["mark"])
        assert cells[PARKED]["mark"] in (None, "") and marks[PARKED]["mark"] == ""
    finally:
        store.close()
