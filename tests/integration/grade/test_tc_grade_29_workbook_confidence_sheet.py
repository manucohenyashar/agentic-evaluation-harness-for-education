"""Daymark T17 (issue #1096): TC-GRADE-29 (FR-GRADE-26) — the workbook's Confidence sheet.

Plan §3.14, verbatim expected: *the sheet's rows equal TC-GRADE-28's rows, and the workbook's
existing sheets are unchanged.* ADR-70 ships confidence as an additive sheet beside the marks
sheet, so the workbook's "Results" sheet must not move, gain a column, lose a row, or lose its
place as the first sheet.

| Arm | What is asserted |
|---|---|
| (a) rows | the "Confidence" sheet's header and every row equal the `confidence_csv` download's, cell for cell; the VIS hand constants anchor the content so equality is not vacuous |
| (b) existing sheets | the served workbook still carries "Results" first, unchanged cell for cell against the same producer without the confidence sheet, and against the marks CSV at the same revision |

**World.** The VIS world (`tests/support/visual_world.py`, plan §2.4): four papered students x
four criteria, the fifth student has no paper, and the teacher's accept/change are applied
through the console's own `review action`. Every confidence figure the sheet carries is
anchored to `visual_world`'s hand-computed constants (the boundary table, `AMARA_CASE`, the
teacher decisions, the totals), so a sheet and a CSV that are wrong together are still caught.

**Oracle.** Plan §2.3, exports row: "a column list plus values equal to the read for the
confidence CSV"; this case takes the read's CSV from the same served console in the same test
(the API is the reference), and hand constants for the VIS cells. Plan §2.2: rung 3 — a real
store, a real console on a loopback socket, files taken over the console's own HTTP surface.

**Markers.** `integration` (the fast tier excludes it); not `writtenahead` — S3 (#1055) is
merged and this case is expected green.
"""

from __future__ import annotations

import csv
import http.client
import io
import json

import openpyxl
import pytest
from openpyxl.utils import get_column_letter

# The full migration chain before the first store open (CLAUDE.md).
import aeh.agg  # noqa: F401
import aeh.det  # noqa: F401
import aeh.extract  # noqa: F401
import aeh.grade  # noqa: F401
import aeh.ingest  # noqa: F401
import aeh.integ  # noqa: F401
import aeh.judge  # noqa: F401
import aeh.orch  # noqa: F401
import aeh.pkg  # noqa: F401
import aeh.review  # noqa: F401
import aeh.synth  # noqa: F401

from tests.support import visual_world as vw

pytestmark = pytest.mark.integration

WORKBOOK_PATH = "/api/v1/results/workbook"
EXPORT_PATH = "/api/v1/results/export"
REVISION = 1

#: FR-GRADE-26's columns, spelled out here (never imported from the code under test).
GRADER_SLOTS = 5
COLUMNS = (
    ("student_ref", "full_name", "question", "criterion", "level", "points",
     "final_confidence", "confidence_band")
    + tuple(f"grader_{k}_{field}" for k in range(1, GRADER_SLOTS + 1)
            for field in ("level", "confidence"))
    + ("teacher_action", "confidence_before_review")
)
NUMBER_COLUMNS = frozenset(
    {"points", "final_confidence", "confidence_before_review"}
    | {f"grader_{k}_confidence" for k in range(1, GRADER_SLOTS + 1)}
)

#: The marks mapping the existing sheet must still carry, pinned here (TC-REG-32's list) so
#: the oracle cannot silently move with `_MARKS_COLUMNS`.
MARKS_COLUMNS = (
    "run_id", "revision", "student_ref", "submission_id", "mark", "grade", "state",
    "full_name", "partial_subtotal", "result_note",
)
MARKS_NUMBER_COLUMNS = frozenset({"revision", "mark", "partial_subtotal"})

#: The hand-computed VIS review details the sheet must carry: the teacher's two decisions,
#: each with its pre-review confidence, and the plan's Amara case's three graders. The
#: confidence figures and bands of every cell come from `visual_world`'s full tables below.
DECISION_HAND_CELLS: dict[tuple[str, str], dict[str, object]] = {
    (vw.AMARA, "C_Q3"): {"teacher_action": "accepted",
                         "confidence_before_review": 0.58,
                         "graders": (("Change", 0.88), ("Evidenced", 0.64),
                                     ("Change", 0.81))},
    (vw.INES, "C_Q1_aspect2"): {"teacher_action": "changed",
                                "confidence_before_review": 0.5999},
}


@pytest.fixture
def served(tmp_path, monkeypatch, network_guard):
    """The VIS world on a loopback console, with the socket guard stood down for the served
    window only (the `TC-CONF-50` fixture shape; the world's provider seam is the recorded
    fixture provider).

    `CONSOLE_BIND`/`CONSOLE_PORT` are cleared before the server starts (the `eng7_console`
    rule): the console resolves both from the ambient environment, and a box with
    `CONSOLE_BIND=::1` or a fixed port would either put the server on a socket this case's
    IPv4 loopback client cannot reach or collide with another process."""
    monkeypatch.delenv("CONSOLE_BIND", raising=False)
    monkeypatch.delenv("CONSOLE_PORT", raising=False)
    network_guard.uninstall()
    try:
        with vw.serve_vis_world(tmp_path) as world:
            yield world
    finally:
        network_guard.install()


def _fetch_bytes(port: int, path: str) -> bytes:
    """One file read's body, asserting the 200 the console answers with."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        body = response.read()
        assert response.status == 200, f"GET {path} answered {response.status}: {body[:400]!r}"
        return body
    finally:
        connection.close()


def _get_json(port: int, path: str) -> dict:
    """One read's JSON answer — the source read the export figures must equal."""
    return json.loads(_fetch_bytes(port, path))


def _student_reads(port: int, run_id: str) -> dict[str, dict]:
    """student full name -> the student-detail read, for every papered student."""
    reads = {}
    for name in vw.PAPERED:
        detail = _get_json(
            port, f"/api/v1/results/student-detail?run_id={run_id}"
                  f"&submission_id={vw.submission_of(name)}")
        assert detail["full_name"] == name, (
            f"the read for {vw.submission_of(name)!r} names {detail['full_name']!r}")
        reads[name] = detail
    return reads


def _confidence_csv(port: int, run_id: str) -> list[dict[str, str]]:
    """The confidence download's rows, parsed: the oracle TC-GRADE-29 equates the sheet to."""
    body = _fetch_bytes(port, f"{EXPORT_PATH}?run_id={run_id}&format=confidence_csv")
    text = body.decode("utf-8")
    if text.startswith("﻿"):
        text = text[1:]
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader)
    assert tuple(header) == COLUMNS, (
        f"confidence CSV header differs from FR-GRADE-26:\n  got  {header}\n  "
        f"want {list(COLUMNS)}")
    rows = []
    for raw in reader:
        if not raw:
            continue
        assert len(raw) == len(COLUMNS), f"a CSV row has {len(raw)} cells, not {len(COLUMNS)}"
        rows.append(dict(zip(header, raw, strict=True)))
    return rows


def _sheet_rows(sheet) -> list[list[object]]:
    """Every data row of a sheet, padded to its heading's width."""
    width = len(COLUMNS) if sheet.title == "Confidence" else len(MARKS_COLUMNS)
    assert sheet.max_column == width, (
        f"sheet {sheet.title!r} has {sheet.max_column} columns, not {width}")
    return [[cell.value for cell in row]
            for row in sheet.iter_rows(min_row=2, max_row=sheet.max_row, max_col=width)]


def _criterion_id(row: dict[str, str]) -> str:
    """The cell a confidence row names. The CSV writes the line's id when its teacher label
    would not identify one cell of the student (both Q1 aspects share the label "Q1"), and
    the question label otherwise (Q2, Q3 are one line each in the VIS package)."""
    criterion = row["criterion"]
    if criterion in vw.CRITERIA:
        return criterion
    return f"C_{row['question']}"


def _assert_cell(column: str, csv_text: str, sheet_value: object, where: str) -> None:
    """One CSV cell against its sheet cell: numbers as numbers, text verbatim, empty as
    empty — the workbook writes a number column as a number and leaves a blank blank."""
    if column in NUMBER_COLUMNS:
        if csv_text == "":
            assert sheet_value is None, (
                f"{where} / {column}: the CSV is empty, the sheet says {sheet_value!r} "
                f"(an empty figure must stay empty, never 0)")
            return
        assert (isinstance(sheet_value, (int, float))
                and not isinstance(sheet_value, bool)), (
            f"{where} / {column}: the sheet cell {sheet_value!r} is not a number "
            f"(the CSV says {csv_text!r})")
        assert float(sheet_value) == float(csv_text), (
            f"{where} / {column}: the sheet says {sheet_value!r}, the CSV {csv_text!r}")
        return
    seen = "" if sheet_value is None else str(sheet_value)
    assert seen == csv_text, (
        f"{where} / {column}: the sheet says {seen!r}, the CSV {csv_text!r}")


def _assert_read_number(sheet_value: object, read_value: object, where: str) -> None:
    """One sheet number against the source read's figure: empty stays empty, a figure is
    that figure exactly (never 0 for a blank, never a boolean for 1)."""
    if read_value is None:
        assert sheet_value is None, (
            f"{where}: the source records no figure, the sheet says {sheet_value!r} "
            f"(a blank must stay blank, never 0)")
        return
    assert (isinstance(sheet_value, (int, float))
            and not isinstance(sheet_value, bool)), (
        f"{where}: the sheet cell {sheet_value!r} is not a number (the source says "
        f"{read_value!r})")
    assert float(sheet_value) == float(read_value), (
        f"{where}: the sheet says {sheet_value!r}, the source {read_value!r}")


def _sheet_signature(sheet: openpyxl.worksheet.worksheet.Worksheet, width: int) -> dict:
    """The sheet-level shape a new tab must not disturb: its freeze pane, its filter, and
    each column's hidden flag and width (a hidden column or a moved freeze pane changes
    what the teacher sees without changing a single cell value)."""
    return {
        "freeze_panes": sheet.freeze_panes,
        "auto_filter": sheet.auto_filter.ref,
        "columns": tuple(
            (letter, sheet.column_dimensions[letter].hidden,
             sheet.column_dimensions[letter].width)
            for letter in (get_column_letter(index) for index in range(1, width + 1))
        ),
    }


def test_tc_grade_29_the_workbook_confidence_sheet_equals_the_confidence_csv(served):
    """TC-GRADE-29 (a) — the Confidence sheet's rows are the confidence CSV's rows."""
    port, world, store = served["port"], served["world"], served["store"]
    csv_rows = _confidence_csv(port, world.run_new)
    book = openpyxl.load_workbook(
        io.BytesIO(_fetch_bytes(port, f"{WORKBOOK_PATH}?run_id={world.run_new}"
                                      f"&revision={REVISION}")),
        data_only=False)
    assert "Confidence" in book.sheetnames, (
        f"the workbook carries {book.sheetnames!r}; FR-GRADE-26's Confidence sheet is missing")
    sheet = book["Confidence"]

    header = [cell.value for cell in sheet[1]]
    assert header == list(COLUMNS), (
        f"Confidence sheet header differs from FR-GRADE-26:\n  got  {header}\n  "
        f"want {list(COLUMNS)}")

    # One row per papered student x criterion. The count is derived from the store, so the
    # constant cannot drift silently; the unpapered student gets none.
    stored = store.cohort(world.cohort_id).query(
        "SELECT DISTINCT c.submission_id, c.criterion_id FROM criterion_score c "
        "WHERE c.run_id = :run_id", run_id=world.run_new)
    assert len(stored) == len(vw.PAPERED) * len(vw.CRITERIA), (
        f"fixture: the VIS run holds {len(stored)} scored cells, not "
        f"{len(vw.PAPERED) * len(vw.CRITERIA)}")
    sheet_rows = _sheet_rows(sheet)
    assert len(csv_rows) == len(stored), (
        f"the confidence CSV has {len(csv_rows)} rows for {len(stored)} cells")
    assert len(sheet_rows) == len(csv_rows), (
        f"the Confidence sheet has {len(sheet_rows)} rows, the CSV {len(csv_rows)}: the "
        f"sheet must carry TC-GRADE-28's rows exactly")
    assert not [r for r in sheet_rows if r[1] == vw.NO_PAPER], (
        f"the student with no paper ({vw.NO_PAPER}) has a sheet row")

    # 1. Row for row and cell for cell, the sheet equals the CSV.
    for index, (csv_row, sheet_row) in enumerate(zip(csv_rows, sheet_rows, strict=True),
                                                  start=2):
        where = (f"sheet row {index} ({csv_row['full_name']} / {csv_row['criterion']})")
        for column, cell_value in zip(COLUMNS, sheet_row, strict=True):
            _assert_cell(column, csv_row[column], cell_value, where)

    # 2. The sheet covers one row per papered student x criterion, none duplicated, none
    # missing, and the unpapered student absent.
    by_cell = {(row[1], _criterion_id(dict(zip(COLUMNS, row, strict=True)))): row
               for row in sheet_rows}  # keyed (full_name, criterion id)
    assert len(by_cell) == len(sheet_rows), (
        f"the sheet carries {len(sheet_rows)} rows but only {len(by_cell)} distinct "
        f"student x criterion cells: a cell is duplicated, so another is missing")
    expected_cells = {(name, criterion_id) for name in vw.PAPERED
                      for criterion_id in vw.CRITERIA}
    assert set(by_cell) == expected_cells, (
        f"the sheet's cells are {sorted(set(by_cell))}; TC-GRADE-28's rows cover "
        f"{sorted(expected_cells)}")

    # 3. Every cell equals the console's own student read — the source the export projects
    # from (plan §2.3). The CSV and the sheet share one producer, so a regression inside it
    # leaves them equal; the read is a different producer and catches that.
    reads = _student_reads(port, world.run_new)
    for name in vw.PAPERED:
        detail = reads[name]
        for cell in detail["criteria"]:
            criterion_id = str(cell["criterion_id"])
            record = dict(zip(COLUMNS, by_cell[(name, criterion_id)], strict=True))
            where = f"{name} / {criterion_id}"
            assert record["student_ref"] == detail["student_ref"], (
                f"{where}: student_ref {record['student_ref']!r} != read "
                f"{detail['student_ref']!r}")
            assert record["full_name"] == detail["full_name"], (
                f"{where}: full_name {record['full_name']!r} != read "
                f"{detail['full_name']!r}")
            assert record["question"] == cell.get("question_id"), (
                f"{where}: question {record['question']!r} != read "
                f"{cell.get('question_id')!r}")
            assert record["criterion"] in {criterion_id, cell.get("label")}, (
                f"{where}: criterion {record['criterion']!r} is neither the cell's id nor "
                f"its label {cell.get('label')!r}")
            assert record["level"] == cell["criterion_band"], (
                f"{where}: level {record['level']!r} != read {cell['criterion_band']!r}")
            _assert_read_number(record["final_confidence"], cell.get("confidence"),
                                f"{where} final_confidence")
            assert (record["confidence_band"] or "") == (cell.get("confidence_band") or ""), (
                f"{where}: band {record['confidence_band']!r} != read "
                f"{cell.get('confidence_band')!r}")
            graders = cell.get("graders") or []
            assert len(graders) <= GRADER_SLOTS, f"{where}: {len(graders)} graders > 5 slots"
            for slot in range(1, GRADER_SLOTS + 1):
                level = record[f"grader_{slot}_level"]
                confidence = record[f"grader_{slot}_confidence"]
                if slot <= len(graders):
                    grader = graders[slot - 1]
                    assert level == (grader.get("score_level") or ""), (
                        f"{where}: grader_{slot}_level {level!r} != read "
                        f"{grader.get('score_level')!r}")
                    _assert_read_number(confidence, grader.get("confidence"),
                                        f"{where} grader_{slot}_confidence")
                else:
                    assert level is None and confidence is None, (
                        f"{where}: unused grader_{slot} columns read {level!r}/"
                        f"{confidence!r}; they must be empty, not 0")
            assert (record["teacher_action"] or "") == (cell.get("teacher_action") or ""), (
                f"{where}: teacher_action {record['teacher_action']!r} != read "
                f"{cell.get('teacher_action')!r}")
            _assert_read_number(record["confidence_before_review"],
                                cell.get("confidence_before_review"),
                                f"{where} confidence_before_review")

    # 4. Every figure and band is the hand-computed VIS constant (plan §2.4). The provisional
    # cell is the one the plan does not hand-fix (aggregate's own figure, asserted against
    # the read above), so it is the single skip.
    after_review_levels = dict(vw.EXPECTED_LEVELS)
    for (edited_student, edited_criterion), (decision, band) in vw.TEACHER_ACTIONS.items():
        if decision == "edit" and band is not None:
            after_review_levels[(edited_student, edited_criterion)] = band
    for name, criterion_id in by_cell:
        record = dict(zip(COLUMNS, by_cell[(name, criterion_id)], strict=True))
        where = f"{name} / {criterion_id}"
        assert record["level"] == after_review_levels[(name, criterion_id)], (
            f"{where}: level {record['level']!r} != hand "
            f"{after_review_levels[(name, criterion_id)]!r}")
        if (name, criterion_id) == vw.PROVISIONAL_CELL:
            continue
        _assert_read_number(record["final_confidence"],
                            vw.EXPECTED_CONFIDENCE[(name, criterion_id)],
                            f"{where} final_confidence (hand constant)")
        assert (record["confidence_band"] or None) == vw.EXPECTED_BANDS[
            (name, criterion_id)], (
            f"{where}: confidence_band {record['confidence_band']!r} != hand "
            f"{vw.EXPECTED_BANDS[(name, criterion_id)]!r}")

    # 5. The teacher's review details: the decisions, their pre-review confidence, and the
    # Amara case's three graders in panel order.
    for (name, criterion_id), expected in DECISION_HAND_CELLS.items():
        record = dict(zip(COLUMNS, by_cell[(name, criterion_id)], strict=True))
        where = f"{name} / {criterion_id}"
        assert record["teacher_action"] == expected["teacher_action"], (
            f"{where}: teacher_action {record['teacher_action']!r} != hand "
            f"{expected['teacher_action']!r}")
        _assert_read_number(record["confidence_before_review"],
                            expected["confidence_before_review"],
                            f"{where} confidence_before_review (hand constant)")
        if "graders" in expected:
            for slot, (level, confidence) in enumerate(expected["graders"], start=1):
                assert record[f"grader_{slot}_level"] == level, (
                    f"{where}: grader_{slot}_level {record[f'grader_{slot}_level']!r} "
                    f"!= hand {level!r}")
                _assert_read_number(record[f"grader_{slot}_confidence"], confidence,
                                    f"{where} grader_{slot}_confidence (hand constant)")
            for slot in range(len(expected["graders"]) + 1, GRADER_SLOTS + 1):
                assert record[f"grader_{slot}_level"] is None, (
                    f"{where}: unused grader_{slot}_level is "
                    f"{record[f'grader_{slot}_level']!r}; it must be empty, not 0")
                assert record[f"grader_{slot}_confidence"] is None, (
                    f"{where}: unused grader_{slot}_confidence is "
                    f"{record[f'grader_{slot}_confidence']!r}; it must be empty, not 0")

    # 6. The teacher's two decisions are the only ones carried, not vacuously blank
    # everywhere and not smeared across every row.
    actions = {row[1]: dict(zip(COLUMNS, row, strict=True))["teacher_action"]
               for row in sheet_rows if dict(zip(COLUMNS, row, strict=True))["teacher_action"]}
    assert actions == {vw.AMARA: "accepted", vw.INES: "changed"}, (
        f"teacher_action values on the sheet: {actions}; the VIS teacher accepted Amara's "
        f"C_Q3 and changed Ines's C_Q1_aspect2")

    # 7. Each student's points on the sheet sum to the hand-computed review total.
    totals: dict[str, float] = {}
    for row in sheet_rows:
        record = dict(zip(COLUMNS, row, strict=True))
        totals[record["full_name"]] = (totals.get(record["full_name"], 0.0)
                                       + float(record["points"]))
    assert totals == pytest.approx(vw.EXPECTED_TOTALS), (
        f"sheet points per student {totals} != hand totals {vw.EXPECTED_TOTALS}")


def test_tc_grade_29_the_workbooks_existing_sheets_are_unchanged(served):
    """TC-GRADE-29 (b) — adding the Confidence sheet leaves the marks sheet alone."""
    port, world, store = served["port"], served["world"], served["store"]
    served_book = openpyxl.load_workbook(
        io.BytesIO(_fetch_bytes(port, f"{WORKBOOK_PATH}?run_id={world.run_new}"
                                      f"&revision={REVISION}")),
        data_only=False)

    # The new sheet is additive: "Results" keeps its name, its place and its frame.
    assert served_book.sheetnames == ["Results", "Confidence"], (
        f"the workbook's sheets are {served_book.sheetnames!r}; the change must add "
        f"'Confidence' after the existing 'Results', never rename or replace it")
    assert served_book.active.title == "Results", (
        f"the workbook now opens on {served_book.active.title!r}; the existing sheet was "
        f"the active one")

    from aeh.grade.workbook import grade_workbook_bytes

    # The same producer with FR-GRADE-26's sheet switched off: the pre-change workbook.
    # Adding the Confidence sheet must not touch a single Results cell — its value, its
    # type, or the sheet's own shape.
    plain = openpyxl.load_workbook(
        io.BytesIO(grade_workbook_bytes(world.run_new, REVISION, store=store).body),
        data_only=False)
    assert plain.sheetnames == ["Results"], (
        f"the confidence-less workbook carries {plain.sheetnames!r}; the comparison "
        f"baseline must hold the marks sheet alone")
    served_sheet, plain_sheet = served_book["Results"], plain["Results"]
    assert _sheet_signature(served_sheet, len(MARKS_COLUMNS)) == _sheet_signature(
        plain_sheet, len(MARKS_COLUMNS)), (
        "the Results sheet's frame changed when the Confidence sheet was added (freeze "
        "pane, filter, or a column's hidden flag/width)")
    served_cells = [[(cell.value, cell.data_type) for cell in row]
                    for row in served_sheet.iter_rows()]
    plain_cells = [[(cell.value, cell.data_type) for cell in row]
                   for row in plain_sheet.iter_rows()]
    assert len(served_cells) == len(plain_cells), (
        f"the served Results sheet has {len(served_cells)} rows, the confidence-less "
        f"workbook {len(plain_cells)}")
    for index, (with_confidence, without) in enumerate(
            zip(served_cells, plain_cells, strict=True), start=1):
        assert with_confidence == without, (
            f"Results row {index} changed when the Confidence sheet was added:\n  "
            f"served {with_confidence}\n  before {without}")

    # The Results sheet still carries the marks CSV's content: the pinned columns, the same
    # rows in the same order, the same values (the independent writer's answer).
    marks_text = _fetch_bytes(
        port, f"{EXPORT_PATH}?run_id={world.run_new}&revision={REVISION}&format=csv"
    ).decode("utf-8")
    reader = csv.reader(io.StringIO(marks_text, newline=""))
    marks_header = next(reader)
    assert tuple(marks_header) == MARKS_COLUMNS, (
        f"the marks CSV header moved:\n  got  {marks_header}\n  want {list(MARKS_COLUMNS)}")
    marks_rows = [row for row in reader if row]
    results_heading = [cell.value for cell in served_book["Results"][1]]
    assert results_heading == list(MARKS_COLUMNS), (
        f"the Results sheet's heading is {results_heading!r}, not the marks columns")
    data_rows = _sheet_rows(served_book["Results"])
    assert len(data_rows) == len(marks_rows), (
        f"the Results sheet carries {len(data_rows)} data rows, the marks CSV "
        f"{len(marks_rows)}")
    for index, (sheet_row, csv_row) in enumerate(
            zip(data_rows, marks_rows, strict=True), start=2):
        where = f"Results row {index} ({csv_row[2]})"
        for column, csv_text, sheet_value in zip(
                MARKS_COLUMNS, csv_row, sheet_row, strict=True):
            if column in MARKS_NUMBER_COLUMNS:
                if csv_text == "":
                    assert sheet_value is None, (
                        f"{where} / {column}: the CSV is empty, the sheet says "
                        f"{sheet_value!r}")
                    continue
                assert (isinstance(sheet_value, (int, float))
                        and not isinstance(sheet_value, bool)), (
                    f"{where} / {column}: the sheet cell {sheet_value!r} is not a number")
                assert float(sheet_value) == float(csv_text), (
                    f"{where} / {column}: the sheet says {sheet_value!r}, the CSV "
                    f"{csv_text!r}")
            else:
                seen = "" if sheet_value is None else str(sheet_value)
                assert seen == csv_text, (
                    f"{where} / {column}: the sheet says {seen!r}, the CSV {csv_text!r}")
