"""`TS-180` (#978) — the results and export regression, `TC-LIVE-GRADE-02`.

Source: `docs/design/test-plan.md` §4.8.1.3 (design v1.5 §4.8.4). Rung 3: a real Tier C
store, a real Tier P package, the real grading service and the real CSV/XLSX/PDF writers.
The oracle is the plan's: every format distinguishes a literal confirmed zero from a
missing input; a required missing input yields no overall total or grade and a subtotal
only when labelled; a parked paper keeps its named hold; and a historical revision, its
grade values and the package's band declarations are unchanged when a new run is made and
both revisions are reloaded.

**Written-ahead status.** The issue says "Written ahead of implementation: yes", but #991
landed the projection and export surfaces, so the case runs green and unmarked. A
`writtenahead` marker keyed on a landed symbol fails the harness registry gate.

**Isolation.** Rung 3. The model boundary is never reached: the score rows are the disclosed
`M-AGG`/`M-DET` stand-ins (`tests/support/grade_vocabulary.py` and the confirmed-blank
insert below), and no provider is constructed. The expected manifest is the run's real
frozen `RunManifest` (`freeze_manifest`), with the parked paper held by its refused intake;
it is not a hand-built stand-in. Exports go to the test's own directory.

**Disclosed stand-in.** The run is created directly (`Orchestrator.create_run`) rather than
through a command, so it is unmanaged: `release_run_output` treats its results as history
of unknown delivery and records no `run_release` row. Release protection and the
Delete-versus-release race are `TC-LIVE-ORCH-*`/`TC-LIVE-PIPE-*` surfaces; this case checks
that the historical revision reloads unchanged, not that the release marker exists.

**Determinism.** The PDFs are compared by decoded text landmarks and SHA-256 hashes of the
bytes, never by re-rendering a picture; the CSV and workbook are compared by their normalized
rows. The run's clock is not read for content.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
from typing import Any, Sequence

import pytest

from aeh.grade import (
    CRITERION_NO_ANSWER,
    NO_ANSWER_TEXT,
    RESULT_COMPLETE,
    RESULT_INCOMPLETE,
    RESULT_NOT_MARKED,
    open_grade,
    run_grade_records,
)
from aeh.grade.exports import export_grade_artifacts
from aeh.grade.workbook import grade_workbook_bytes
from aeh.orch import Orchestrator
from aeh.pkg import PKG_STATEMENTS, GradePolicy, PackageCatalog
from aeh.store import open_store
from tests.support.orch_run import ORCH_COHORT_ID, orch_cfg, seed_run

pytestmark = pytest.mark.integration

_CRITERIA = (
    {"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"},
    {"criterion_id": "C2", "kind": "open", "scoring_model": "atomic"},
)

#: A boundary table so the confirmed zero resolves a grade (`0` is B) and the incomplete
#: paper's subtotal would wrongly resolve one if the export promoted it.
_BOUNDARIES = (("A", 3.0), ("B", 0.0))


def _data_dir(root: Path) -> Path:
    for name in ("packages", "cohorts", "blobs"):
        (root / name).mkdir(parents=True, exist_ok=True)
    return root


def _write_blank(cohort: Any, run_id: str, submission_id: str, criterion_id: str) -> None:
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT OR REPLACE INTO criterion_score "
            "(run_id, submission_id, criterion_id, band, points, routing, state, "
            "score_kind, source_fact_ids) "
            "VALUES (:r, :s, :c, NULL, 0, 'auto', 'final', 'confirmed_blank', :f)",
            r=run_id, s=submission_id, c=criterion_id,
            f=json.dumps([f"fact-{submission_id}-{criterion_id}"]),
        )


def _write_scored(cohort: Any, run_id: str, rows: Sequence[tuple[str, str, str, float, str]]
                  ) -> None:
    """The ordinary scored rows, written run-scoped (the vocabulary helper resolves the
    latest run, which is ambiguous once this case holds two)."""
    from tests.support.grade_vocabulary import ROUTING_TO_STATE

    with cohort.transaction() as tx:
        for submission_id, criterion_id, band_name, points, routing in rows:
            tx.execute(
                "INSERT OR REPLACE INTO criterion_score "
                "(run_id, submission_id, criterion_id, band, points, routing, state) "
                "VALUES (:r, :s, :c, :b, :p, :rt, :st)",
                r=run_id, s=submission_id, c=criterion_id, b=band_name, p=points,
                rt=routing, st=ROUTING_TO_STATE[routing])


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _workbook_rows(body: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    from openpyxl import load_workbook

    sheet = load_workbook(io.BytesIO(body)).active
    rows = list(sheet.iter_rows(values_only=True))
    headers = [str(value) for value in rows[0]]
    return headers, [dict(zip(headers, row, strict=True)) for row in rows[1:]]


def _pdf_text(path: Path) -> bytes:
    return path.read_bytes()


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_tc_live_grade_02_all_formats_keep_a_literal_zero_apart_from_a_missing_mark(
    tmp_path: Path,
):
    """`TC-LIVE-GRADE-02` (rung 3, P0) — a confirmed-blank paper (literal `0`, grade B), an
    incomplete paper with subtotal `3`, an all-parked expected paper (named hold, no
    figures), and a released revision, then a new run and a reload of both revisions.

    Red if any format turns the missing mark into a `0`, promotes the subtotal to a total or
    grade, drops the parked paper's named hold, or lets the new run change the old revision's
    grades, bytes or the package's band declarations.
    """
    data = _data_dir(tmp_path / "data")
    store = open_store(data)
    try:
        orchestrator, run_id, version = seed_run(
            store,
            submissions=("S-ZERO", "S-MISS", "S-PARKED"),
            criteria=_CRITERIA,
            run_id="r-180-old",
        )
        catalog = PackageCatalog(store.package("pkg-orch"), package_id="pkg-orch")
        catalog.set_grade_policy(version, GradePolicy(combination="weighted_sum"))
        catalog.set_boundaries(version, _BOUNDARIES)
        cohort = store.cohort(ORCH_COHORT_ID)

        # S-ZERO: every criterion is a confirmed blank, so the literal total is 0 (B).
        _write_blank(cohort, run_id, "S-ZERO", "C1")
        _write_blank(cohort, run_id, "S-ZERO", "C2")
        # S-MISS: C1 arrived (3), C2 is missing — the subtotal is 3, never the total.
        _write_scored(cohort, run_id, [("S-MISS", "C1", "B1", 3.0, "auto")])
        # S-PARKED has no score rows and is not admitted in the expected manifest.

        service = open_grade(store)
        service.compute_all(run_id)

        # --- Results: the school-facing records --------------------------------
        records = {record["submission_id"]: record
                   for record in run_grade_records(store, run_id)}
        assert records["S-ZERO"]["total"] == 0.0, (
            f"the confirmed-blank paper's Results total is {records['S-ZERO']['total']!r}; "
            "a literal zero is a figure, not a missing mark (FR-GRADE-24)")
        assert records["S-ZERO"]["grade"] == "B"
        assert records["S-ZERO"]["subtotal"] is None
        assert records["S-MISS"]["total"] is None, (
            f"the incomplete paper's Results total is {records['S-MISS']['total']!r}; a "
            "missing required input yields no school-facing total (FR-GRADE-24)")
        assert records["S-MISS"]["grade"] is None
        assert records["S-MISS"]["subtotal"] == 3.0

        # The run's real pinned manifest holds S-PARKED without any figure. A held
        # paper with an already-awarded deterministic figure must still count as an award.
        from aeh.orch.run_manifest import freeze_manifest

        with cohort.transaction() as tx:
            tx.execute(
                "UPDATE submission SET ingest_status = 'incomplete', quarantined = 1 "
                "WHERE submission_id IN ('S-PARKED', 'S-ZERO')")
        with cohort.transaction() as tx:
            manifest = freeze_manifest(tx.execute, run_id, "2026-12-04T00:00:00Z")
        parked_member = manifest.member("S-PARKED")
        assert parked_member is not None and parked_member.admitted is False, (
            f"the frozen manifest did not hold the parked paper: {parked_member!r}")
        assert parked_member.hold_reason == "ingest_incomplete", parked_member.hold_reason

        revision = service.results_revision(run_id, expected_manifest=manifest)
        by_id = {student.submission_id: student for student in revision.students}
        assert by_id["S-PARKED"].status == RESULT_NOT_MARKED, (
            f"the all-parked expected paper reads {by_id['S-PARKED'].status!r}; an "
            "expected but unadmitted paper keeps its named hold (FR-GRADE-24)")
        assert by_id["S-PARKED"].reason == "ingest_incomplete"
        assert by_id["S-PARKED"].total is None and by_id["S-PARKED"].grade is None
        assert by_id["S-ZERO"].status == RESULT_COMPLETE
        assert by_id["S-MISS"].status == RESULT_INCOMPLETE
        from aeh.console.run_advisory import grade_award_count, no_grade_award_notice

        assert grade_award_count(store, ORCH_COHORT_ID, run_id) == 1
        assert no_grade_award_notice(store, ORCH_COHORT_ID, run_id, "results_ready") is None
        assert by_id["S-ZERO"].criteria[0].status == CRITERION_NO_ANSWER
        assert by_id["S-ZERO"].criteria[0].text == NO_ANSWER_TEXT

        # --- CSV and PDF ------------------------------------------------------
        first = export_grade_artifacts(run_id, 1, tmp_path / "export-1", store=store)
        rows = {row["submission_id"]: row for row in _read_csv(first.csv_path)}
        assert rows["S-ZERO"]["mark"] == "0.00", (
            f"the CSV's mark for the confirmed zero is {rows['S-ZERO']['mark']!r}; the "
            "literal zero must be written, not blanked (FR-GRADE-24)")
        assert rows["S-ZERO"]["grade"] == "B"
        assert rows["S-ZERO"]["partial_subtotal"] == ""
        assert NO_ANSWER_TEXT in rows["S-ZERO"]["result_note"]
        assert rows["S-MISS"]["mark"] == "", (
            f"the CSV wrote {rows['S-MISS']['mark']!r} as the incomplete paper's mark; a "
            "missing required input has no mark (FR-GRADE-24)")
        assert rows["S-MISS"]["grade"] == ""
        assert rows["S-MISS"]["partial_subtotal"] == "3.00"
        assert "not the total" in rows["S-MISS"]["result_note"]

        pdfs = {path.stem: path for path in first.pdf_paths}
        zero_pdf = _pdf_text(pdfs["ref-S-ZERO"])
        missing_pdf = _pdf_text(pdfs["ref-S-MISS"])
        assert b"Mark: 0.00" in zero_pdf, (
            "the confirmed-zero PDF does not print the literal 0.00 mark")
        assert b"no figure recorded" in missing_pdf, (
            "the incomplete PDF prints a figure where the mark is missing")
        assert b"Partial subtotal \\(not the total\\): 3.00" in missing_pdf, (
            "the incomplete PDF does not label its partial subtotal as not the total")

        # --- Workbook ---------------------------------------------------------
        workbook = grade_workbook_bytes(run_id, 1, store=store)
        headers, workbook_rows = _workbook_rows(workbook.body)
        by_submission = {row["submission_id"]: row for row in workbook_rows}
        assert by_submission["S-ZERO"]["mark"] == 0, (
            f"the workbook's mark for the confirmed zero is "
            f"{by_submission['S-ZERO']['mark']!r}; it must be a literal 0")
        assert by_submission["S-MISS"]["mark"] is None, (
            f"the workbook wrote {by_submission['S-MISS']['mark']!r} as the incomplete "
            "paper's mark; a missing input stays empty")
        assert by_submission["S-MISS"]["partial_subtotal"] == 3.0
        assert "not the total" in str(by_submission["S-MISS"]["result_note"])

        # --- A new run, then reload both revisions ----------------------------
        bands_before = [dict(row) for row in store.package("pkg-orch").query(
            PKG_STATEMENTS["select_bands"], v=version)]
        grades_before = {submission_id: dict(record)
                         for submission_id, record in records.items()}

        new_run = Orchestrator(store).create_run(
            ORCH_COHORT_ID, version, orch_cfg(), run_id="r-180-new")
        _write_blank(cohort, new_run, "S-ZERO", "C1")
        _write_blank(cohort, new_run, "S-ZERO", "C2")
        _write_scored(cohort, new_run, [("S-MISS", "C1", "B1", 3.0, "auto")])
        service.compute_all(new_run)

        # Both revisions reload: the old one is unchanged, and the new one carries the
        # same distinctions (a new run never rewrites history, NFR-GRADE-06).
        old_again = {record["submission_id"]: dict(record)
                     for record in run_grade_records(store, run_id)}
        assert old_again == grades_before, (
            "a new run changed the previous run's stored grade values "
            "(NFR-GRADE-06)")
        new_records = {record["submission_id"]: record
                       for record in run_grade_records(store, new_run)}
        assert new_records["S-ZERO"]["total"] == 0.0
        assert new_records["S-MISS"]["total"] is None
        assert new_records["S-MISS"]["subtotal"] == 3.0

        # Re-exporting revision 1 reproduces the same bytes; the reload is not a re-render
        # that could quietly pick up the new run.
        second = export_grade_artifacts(run_id, 1, tmp_path / "export-2", store=store)
        assert _read_csv(second.csv_path) == _read_csv(first.csv_path), (
            "reloading revision 1 produced different CSV rows")
        first_pdfs = {path.name: _digest(path) for path in first.pdf_paths}
        second_pdfs = {path.name: _digest(path) for path in second.pdf_paths}
        assert second_pdfs == first_pdfs, (
            "reloading revision 1 produced different PDF bytes")

        bands_after = [dict(row) for row in store.package("pkg-orch").query(
            PKG_STATEMENTS["select_bands"], v=version)]
        assert bands_after == bands_before, (
            "making a new run changed the package version's band declarations "
            "(NFR-GRADE-06)")
    finally:
        store.close()
