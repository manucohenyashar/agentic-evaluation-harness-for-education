"""Daymark T4 (issue #1083): TC-REG-32 (CT-GRADE-25, ADR-70) — the marks CSV is byte-identical.

RK-6: adding the confidence columns reorders or extends the marks CSV, and a school's import
script misfiles marks — detected late, by the school. ADR-70 ships confidence as a separate
file, so the marks CSV of the TC-REG-03 baseline run must still equal its committed golden
file byte for byte, with `_MARKS_COLUMNS` in their pinned order.

**Not written ahead, deliberately.** The issue flags T4 as written ahead, but this case is a
guard on code that already exists: it is green today and must *stay* green through S3
(#1055). Marked `writtenahead` it would sit outside TEST_CMD exactly while S3 lands — the
window it exists to watch. So it runs in the gate now. Its sibling TC-GRADE-28 is the
written-ahead half.

**Overlap.** TC-REG-03 (`test_reg_03_grade_exports.py`) compares the same golden. This case
adds the column pin (spelled out here, not imported) and the absence of every FR-GRADE-26
confidence column, so a failure names RK-6 rather than a generic layout diff.
"""

from __future__ import annotations

import csv
import io

from tests.support.baselines import golden_bytes
from tests.support.impl import GRADE_MODULE, require

CASE = "TC-REG-03"  # the baseline this case reuses
CSV_GOLDEN = "TC-REG-03/marks.csv"
RUN_ID = "RUN-0001"
REVISION = 1

#: The school-facing marks mapping, pinned here so a change to the code's tuple cannot move
#: the oracle with it.
MARKS_COLUMNS = (
    "run_id", "revision", "student_ref", "submission_id", "mark", "grade", "state",
    "full_name", "partial_subtotal", "result_note",
)

#: FR-GRADE-26's confidence-only columns: none may appear in the marks file.
CONFIDENCE_COLUMNS = (
    ("final_confidence", "confidence_band")
    + tuple(f"grader_{k}_{f}" for k in range(1, 6) for f in ("level", "confidence"))
    + ("teacher_action", "confidence_before_review")
)


def test_tc_reg_32_the_marks_csv_is_byte_identical_to_its_baseline(tmp_path):
    """TC-REG-32 — the marks CSV bytes equal the TC-REG-03 golden file."""
    export = require(GRADE_MODULE, "export_grade_artifacts", issue="#104")
    exports = require(f"{GRADE_MODULE}.exports", "_MARKS_COLUMNS", issue="#104")

    artifacts = export(run_id=RUN_ID, revision=REVISION, dest=tmp_path)
    produced = artifacts.csv_path.read_bytes()
    header = next(csv.reader(io.StringIO(produced.decode("utf-8"))))

    leaked = [c for c in header if c in CONFIDENCE_COLUMNS]
    assert not leaked, (
        f"confidence columns {leaked} appeared in the marks CSV. ADR-70 / CT-GRADE-25: "
        f"confidence ships as its own file; schools import the marks file by position.")
    assert tuple(header) == MARKS_COLUMNS, (
        f"the marks CSV columns moved:\n  got  {header}\n  want {list(MARKS_COLUMNS)}")
    assert tuple(exports) == MARKS_COLUMNS, (
        f"_MARKS_COLUMNS is now {exports}; the school-facing mapping is pinned (TC-REG-03)")

    expected = golden_bytes(CASE, CSV_GOLDEN)
    assert produced == expected, (
        "the marks CSV of the TC-REG-03 baseline run is no longer byte-identical to its "
        "golden file (CT-GRADE-25). A confidence export must not touch this file.")
