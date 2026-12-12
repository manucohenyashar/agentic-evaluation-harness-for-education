"""Grades with confidence (FR-GRADE-26, ADR-70, CT-GRADE-25): one row per student x criterion
with the final confidence, its band, each grader's level and confidence, and what the teacher
did — the CSV download and the workbook's "Confidence" sheet carry the same rows.

The rows are projected from the student-detail read itself (`student_detail_read`, after the
blind-draw held-back pass), so every figure in the file equals what the console shows for the
same cell: the export cannot disagree with the screen because it has no numbers of its own.
The marks CSV (`_MARKS_COLUMNS`) is untouched: this is a second file, never extra columns.

It is a read: it writes nothing (CT-CONSOLE-30) and records no release — the marks exports
remain the school-facing release of the grades (FR-ORCH-51)."""

from __future__ import annotations

import csv
import io
from typing import Any

#: The grader slots FR-GRADE-26 names; graders past the cell's panel leave their pair empty.
GRADER_SLOTS = 5

#: FR-GRADE-26's columns, in order (CT-GRADE-25's `data` clause).
CONFIDENCE_COLUMNS: tuple[str, ...] = (
    ("student_ref", "full_name", "question", "criterion", "level", "points",
     "final_confidence", "confidence_band")
    + tuple(f"grader_{k}_{field}" for k in range(1, GRADER_SLOTS + 1)
            for field in ("level", "confidence"))
    + ("teacher_action", "confidence_before_review")
)

#: The columns that carry numbers (the workbook writes these as numbers, not text).
NUMBER_COLUMNS: frozenset[str] = frozenset(
    {"points", "final_confidence", "confidence_before_review"}
    | {f"grader_{k}_confidence" for k in range(1, GRADER_SLOTS + 1)})

#: A spreadsheet reads a cell starting with one of these as a formula.
_FORMULA_LEADS = ("=", "+", "-", "@")

_PAPERED_SQL = (
    "SELECT DISTINCT c.submission_id, s.student_ref FROM criterion_score c "
    "JOIN submission s ON s.submission_id = c.submission_id WHERE c.run_id = :run_id")


def _text(value: Any) -> str:
    """A text cell, neutralised: a leading `=`, `+`, `-` or `@` is prefixed with `'`."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_LEADS) else text


def _number(value: Any) -> str:
    """A number cell: empty when there is no figure (never 0), else the float's repr."""
    if value is None or value == "":
        return ""
    try:
        return repr(float(value))
    except (TypeError, ValueError):
        return _text(value)


def _criterion_names(criteria: list[dict[str, Any]]) -> dict[str, str]:
    """Each cell's `criterion` value: its teacher label when that label names exactly one
    line of the student, else the line's id (one row per student x criterion must stay
    unambiguous)."""
    labels = [str(c.get("label") or c["criterion_id"]) for c in criteria]
    return {
        str(c["criterion_id"]): label if labels.count(label) == 1 else str(c["criterion_id"])
        for c, label in zip(criteria, labels, strict=True)
    }


def confidence_rows(console: Any, app: Any, run_id: str) -> list[list[str]]:
    """The export's rows (header excluded), ordered by student ref, then criterion id —
    reproducible for an unchanged run. Raises `ValueError` for a run no ledger holds."""
    from .held_back import hold_back
    from .screen_reads import student_detail_read

    try:
        run_row = app._run_row(run_id)
    except Exception as exc:  # noqa: BLE001 — an unknown run is the caller's mistake
        raise ValueError(f"no ledger holds run {run_id!r}") from exc
    if run_row is None:
        raise ValueError(f"no ledger holds run {run_id!r}")
    handle = app._store.cohort(str(run_row["cohort_id"]))
    papered = sorted(
        ((str(r["student_ref"]), str(r["submission_id"]))
         for r in handle.query(_PAPERED_SQL, run_id=run_id)))
    rows: list[list[str]] = []
    for _ref, submission_id in papered:
        detail = student_detail_read(
            console, app, {"run_id": run_id, "submission_id": submission_id})
        detail = hold_back(app, detail, run_id=run_id)
        criteria = sorted(detail.get("criteria") or [], key=lambda c: str(c["criterion_id"]))
        names = _criterion_names(criteria)
        for cell in criteria:
            graders = list(cell.get("graders") or [])[:GRADER_SLOTS]
            grader_cells: list[str] = []
            for k in range(GRADER_SLOTS):
                if k < len(graders):
                    grader = graders[k] or {}
                    grader_cells += [_text(grader.get("score_level")),
                                     _number(grader.get("confidence"))]
                else:
                    grader_cells += ["", ""]
            rows.append([
                _text(detail.get("student_ref")),
                _text(detail.get("full_name")),
                _text(cell.get("question_id")),
                _text(names[str(cell["criterion_id"])]),
                _text(cell.get("criterion_band")),
                _number(cell.get("points")),
                _number(cell.get("confidence")),
                _text(cell.get("confidence_band")),
                *grader_cells,
                _text(cell.get("teacher_action")),
                _number(cell.get("confidence_before_review")),
            ])
    return rows


def confidence_csv_bytes(console: Any, app: Any, run_id: str) -> bytes:
    """The "Grades with confidence (CSV)" file: UTF-8, FR-GRADE-26's header, then the rows."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(CONFIDENCE_COLUMNS)
    writer.writerows(confidence_rows(console, app, run_id))
    return buffer.getvalue().encode("utf-8")


def workbook_cells(rows: list[list[str]]) -> list[list[Any]]:
    """The same rows for the workbook's Confidence sheet: number columns as numbers (empty
    stays empty), text columns exactly as the CSV writes them."""
    numeric = [name in NUMBER_COLUMNS for name in CONFIDENCE_COLUMNS]
    out: list[list[Any]] = []
    for row in rows:
        cells: list[Any] = []
        for is_number, value in zip(numeric, row, strict=True):
            if is_number and value != "":
                try:
                    cells.append(float(value))
                    continue
                except ValueError:
                    pass
            cells.append(value if value != "" else None)
        out.append(cells)
    return out
