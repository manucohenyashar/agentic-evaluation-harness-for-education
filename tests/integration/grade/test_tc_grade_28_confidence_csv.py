"""Daymark T4 (issue #1083): TC-GRADE-28 (FR-GRADE-26, CT-GRADE-25) — the confidence CSV.

Clause suite CS-GRADE-CONF, the `data` clause of CT-GRADE-25: "Grades with confidence (CSV)"
has FR-GRADE-26's columns in order, one row per student x criterion, and every confidence
figure in it equals the student read the console serves for the same cell. Rung 3, over
HTTP: `GET /api/v1/results/export?run_id=…&format=confidence_csv` (delta §5.3) on a real
`serve_console()` (test plan §2.2).

**Written ahead of implementation** (S3, #1055, which also needs S2's fields, #1054). Today
the export answers 400 ("format 'confidence_csv' is neither 'csv' nor 'pdf'"), so the case
is red for that stated reason and is excluded from TEST_CMD by `writtenahead`.

**World.** The test plan names the VIS world (T1, #1080), which does not exist yet. This case
runs on the ENG7 console world (`tests/support/eng7_console.py`) and builds the plan's three
needed shapes on it, so it does not wait for T1:
- a fifth roster student with **no paper** (copied roster row, new ref) — must get no row;
- one queue cell **accepted** and one **changed** by the teacher through `review action`, so
  `teacher_action` / `confidence_before_review` are not vacuously blank everywhere;
- four students renamed to start with `=`, `+`, `-` and `@`, the formula-injection probes.
ENG7 has 4 papered students x 4 criteria, so 16 rows (the plan's "20" is VIS's 4 x 5). The
expected count is also derived from the store, so the constant cannot drift silently.

**Oracle.** Exact values from the source read, fetched in the same test from the same server
(test plan §2.3): `/api/v1/results/student-detail`'s `criteria[]` cells — `criterion_band`,
`confidence`, `confidence_band` (FR-CONSOLE-110), `graders[k]` (`score_level`,
`confidence`), `teacher_action` and `confidence_before_review` (FR-CONSOLE-108).
`grader_k_*` is the k-th entry of that cell's `graders` list, in read order; entries past the
list are empty strings, never 0.
"""

from __future__ import annotations

import csv
import io
import math

import pytest

from tests.support.console_r2_world import shape_queue
from tests.support.eng7_console import Eng7Console, eng7_console

pytestmark = [pytest.mark.integration, pytest.mark.writtenahead]

#: FR-GRADE-26's column list, spelled out here (never imported from the code under test).
GRADER_SLOTS = 5
COLUMNS = (
    ("student_ref", "full_name", "question", "criterion", "level", "points",
     "final_confidence", "confidence_band")
    + tuple(f"grader_{k}_{field}" for k in range(1, GRADER_SLOTS + 1)
            for field in ("level", "confidence"))
    + ("teacher_action", "confidence_before_review")
)

#: ENG7: four papered students, four criteria (C_Q1_aspect1, C_Q1_aspect2, C_Q2, C_Q3).
ENG7_PAPERED_STUDENTS = 4
ENG7_CRITERIA = 4

#: The four formula-injection lead characters (FR-GRADE-26's security note in the plan).
INJECTION_NAMES = ("=HYPERLINK(\"x\")", "+1 Ines", "-2 Keiko", "@SUM(A1) Luis")

NO_PAPER_REF = "E7-099"
NO_PAPER_NAME = "Nadia Okafor"


def _export(served: Eng7Console, fmt: str) -> tuple[int, bytes]:
    return served.raw_get(f"/api/v1/results/export?run_id={served.run_id}&format={fmt}")


def _add_unpapered_student(served: Eng7Console) -> None:
    """A roster row with no submission: the student the plan says gets no row."""
    template = served.rows("SELECT * FROM roster LIMIT 1")[0]
    row = dict(template, student_ref=NO_PAPER_REF, full_name=NO_PAPER_NAME)
    columns = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    served.execute(f"INSERT INTO roster ({columns}) VALUES ({marks})", *row.values())


def _rename_for_injection(served: Eng7Console) -> dict[str, str]:
    refs = sorted(r["student_ref"] for r in served.rows(
        "SELECT DISTINCT student_ref FROM submission"))
    renamed = dict(zip(refs, INJECTION_NAMES, strict=True))
    for ref, name in renamed.items():
        served.execute("UPDATE roster SET full_name = ? WHERE student_ref = ?", name, ref)
    return renamed


def _teacher_decisions(served: Eng7Console) -> dict[tuple[str, str], str]:
    """Accept one queued cell and change another, as the teacher does on /review."""
    status, queue = served.get("/api/v1/review-queue", run_id=served.run_id, budget_minutes=30)
    assert status == 200, queue
    items = [e for e in queue["entries"] if e.get("kind") == "item"]
    assert len(items) >= 2, f"fixture: the queue holds {len(items)} single items, need 2"
    accepted, changed = items[0], items[1]
    served.dispatched("review action", run_id=served.run_id,
                      submission_id=accepted["submission_id"],
                      criterion_id=accepted["criterion_id"], decision="accept",
                      revision=accepted["revision"])
    other = next(level for level in changed["levels"] if level != changed["proposed_band"])
    served.dispatched("review action", run_id=served.run_id,
                      submission_id=changed["submission_id"],
                      criterion_id=changed["criterion_id"], decision="edit", band=other,
                      revision=changed["revision"])
    return {(accepted["submission_id"], accepted["criterion_id"]): "accepted",
            (changed["submission_id"], changed["criterion_id"]): "changed"}


def _student_reads(served: Eng7Console) -> dict[str, dict]:
    """student_ref -> the student-detail read, for every papered student."""
    reads = {}
    for sub in sorted(served.names()):
        status, detail = served.get("/api/v1/results/student-detail", run_id=served.run_id,
                                    submission_id=sub)
        assert status == 200, detail
        reads[str(detail["student_ref"])] = detail
    return reads


def _number_or_blank(text: str, expected, what: str) -> None:
    if expected is None:
        assert text == "", f"{what}: the read has no value, the CSV says {text!r} (want empty)"
        return
    assert text != "", f"{what}: the read has {expected!r}, the CSV cell is empty"
    assert math.isclose(float(text), float(expected), abs_tol=1e-9), (
        f"{what}: CSV {text!r} != read {expected!r}")


def _neutralised(value: str) -> str:
    """What a safe exporter writes for a cell (the plan: prefix `=`/`+`/`-`/`@` with `'`)."""
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def _cell_for(detail: dict, criterion: str) -> dict:
    """The read cell a CSV `criterion` value names: its id, or a teacher label that is
    unique within the student (an ambiguous label cannot be one row per criterion)."""
    by_id = [c for c in detail["criteria"] if c["criterion_id"] == criterion]
    if by_id:
        return by_id[0]
    by_label = [c for c in detail["criteria"] if c.get("label") == criterion]
    assert len(by_label) == 1, (
        f"CSV criterion {criterion!r} names {len(by_label)} cells of {detail['student_ref']} "
        f"(ids {[c['criterion_id'] for c in detail['criteria']]}); one row per student x "
        f"criterion needs a criterion value that identifies exactly one cell")
    return by_label[0]


def test_tc_grade_28_the_confidence_csv_matches_the_student_read(
        tmp_path, monkeypatch, network_guard):
    """TC-GRADE-28 (see the module docstring)."""
    with eng7_console(tmp_path / "w", tmp_path / "work", monkeypatch, network_guard) as served:
        shape_queue(served)
        # The AI confidence each cell carried before the teacher acted (FR-CONSOLE-108).
        before_review = {key: row["confidence"] for key, row in served.judged_cells().items()}
        decisions = _teacher_decisions(served)
        _add_unpapered_student(served)
        renamed = _rename_for_injection(served)

        status_marks_before, marks_before = _export(served, "csv")
        assert status_marks_before == 200, marks_before[:300]

        status, body = _export(served, "confidence_csv")
        assert status == 200, (
            f"GET results/export?format=confidence_csv answered {status}: "
            f"{body[:300].decode('utf-8', 'replace')} — FR-GRADE-26's download is not served")

        # UTF-8, decodable as such (a BOM-less or BOM-led UTF-8 file both decode).
        text = body.decode("utf-8")
        if text.startswith("﻿"):
            text = text[1:]
        reader = csv.reader(io.StringIO(text, newline=""))
        header = next(reader)
        rows = [dict(zip(header, r, strict=True)) for r in reader if r]

        # 1. The header is FR-GRADE-26's list, in order.
        assert tuple(header) == COLUMNS, (
            f"confidence CSV header differs from FR-GRADE-26:\n  got  {header}\n  want "
            f"{list(COLUMNS)}")

        # 2. One row per papered student x criterion; the unpapered student has none.
        stored = served.rows("SELECT DISTINCT s.student_ref, c.criterion_id FROM "
                             "criterion_score c JOIN submission s ON s.submission_id = "
                             "c.submission_id WHERE c.run_id = ?", served.run_id)
        assert len(stored) == ENG7_PAPERED_STUDENTS * ENG7_CRITERIA, (
            f"fixture: ENG7 should hold {ENG7_PAPERED_STUDENTS * ENG7_CRITERIA} scored cells, "
            f"the store holds {len(stored)}")
        assert len(rows) == len(stored), (
            f"{len(rows)} rows for {len(stored)} student x criterion cells")
        assert not [r for r in rows if r["student_ref"] == NO_PAPER_REF], (
            f"the student with no paper ({NO_PAPER_REF}) has a row")

        reads = _student_reads(served)
        refs_of = {str(d["submission_id"]): ref for ref, d in reads.items()}
        seen: set[tuple[str, str]] = set()
        actions_seen: set[str] = set()
        points_by_student: dict[str, float] = {}

        # 3. Every row equals the student read, cell by cell.
        for row in rows:
            ref = row["student_ref"]
            assert ref in reads, f"row for unknown or unpapered student {ref!r}"
            detail = reads[ref]
            cell = _cell_for(detail, row["criterion"])
            key = (ref, cell["criterion_id"])
            assert key not in seen, f"two rows for {key}"
            seen.add(key)
            where = f"{ref} / {cell['criterion_id']}"

            # Formula injection: the read's raw name, neutralised in the file.
            assert row["full_name"] == _neutralised(detail["full_name"]), (
                f"{where}: full_name {row['full_name']!r}, read {detail['full_name']!r} "
                f"(a leading =, +, - or @ must be prefixed with ')")
            assert row["question"] in {cell.get("question_id"), cell.get("label")}, (
                f"{where}: question {row['question']!r} is neither the cell's question "
                f"{cell.get('question_id')!r} nor its label {cell.get('label')!r}")
            assert row["level"] == cell["criterion_band"], (
                f"{where}: level {row['level']!r} != read {cell['criterion_band']!r}")

            _number_or_blank(row["final_confidence"], cell.get("confidence"),
                             f"{where} final_confidence")
            assert "confidence_band" in cell, (
                f"{where}: the student read carries no confidence_band (FR-CONSOLE-110)")
            assert row["confidence_band"] == (cell["confidence_band"] or ""), (
                f"{where}: band {row['confidence_band']!r} != read {cell['confidence_band']!r}")

            graders = cell.get("graders") or []
            assert len(graders) <= GRADER_SLOTS, f"{where}: {len(graders)} graders > 5 slots"
            for k in range(1, GRADER_SLOTS + 1):
                level, conf = row[f"grader_{k}_level"], row[f"grader_{k}_confidence"]
                if k <= len(graders):
                    g = graders[k - 1]
                    assert level == (g.get("score_level") or ""), (
                        f"{where}: grader_{k}_level {level!r} != read {g.get('score_level')!r}")
                    _number_or_blank(conf, g.get("confidence"), f"{where} grader_{k}_confidence")
                else:
                    assert level == "" and conf == "", (
                        f"{where}: unused grader_{k} columns read {level!r}/{conf!r}; "
                        f"they must be empty, not 0")

            assert "teacher_action" in cell, (
                f"{where}: the student read carries no teacher_action (FR-CONSOLE-108)")
            assert row["teacher_action"] == (cell["teacher_action"] or ""), (
                f"{where}: teacher_action {row['teacher_action']!r} != read "
                f"{cell['teacher_action']!r}")
            _number_or_blank(row["confidence_before_review"],
                             cell.get("confidence_before_review"),
                             f"{where} confidence_before_review")
            if row["teacher_action"]:
                actions_seen.add(row["teacher_action"])
                assert row["confidence_before_review"] != "", (
                    f"{where}: a {row['teacher_action']} cell has no confidence_before_review")
                # Independent of the read: the AI confidence stored before the decision.
                ai_before = before_review[(str(detail["submission_id"]), cell["criterion_id"])]
                _number_or_blank(row["confidence_before_review"], ai_before,
                                 f"{where} confidence_before_review vs the pre-review store")
                _number_or_blank(row["final_confidence"], ai_before,
                                 f"{where} final_confidence after review (never set to 1.0)")

            points_by_student[ref] = points_by_student.get(ref, 0.0) + float(row["points"])

        # The teacher decisions this case made are carried, so the column is not vacuous.
        expected_actions = {refs_of[sub]: action for (sub, _c), action in decisions.items()}
        assert actions_seen == {"accepted", "changed"}, (
            f"teacher_action values in the file: {sorted(actions_seen)}; this case accepted "
            f"one cell and changed one ({expected_actions})")
        assert {r for r in renamed} <= {row["student_ref"] for row in rows}

        # `points`: each student's row points sum to the read's total.
        for ref, detail in reads.items():
            total = detail.get("total_points", detail.get("total"))
            if total is not None:
                assert math.isclose(points_by_student[ref], float(total), abs_tol=1e-6), (
                    f"{ref}: row points sum {points_by_student[ref]} != read total {total}")

        # 4. A reproducible row order: the same request twice gives the same bytes.
        status_again, body_again = _export(served, "confidence_csv")
        assert status_again == 200 and body_again == body, (
            "two exports of an unchanged run differ: the row order is not reproducible")

        # 5. CT-GRADE-25 is additive: serving the confidence file left the marks CSV alone.
        _status, marks_after = _export(served, "csv")
        assert marks_after == marks_before, (
            "the marks CSV changed after the confidence export was requested (ADR-70)")
        assert not set(COLUMNS[6:]) & set(marks_after.decode("utf-8").splitlines()[0]
                                          .split(",")), (
            "confidence columns appeared in the marks CSV (ADR-70: the marks file is unchanged)")
