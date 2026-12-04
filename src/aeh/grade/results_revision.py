"""Results with blank zeros kept apart from missing marks (FR-GRADE-23/24/25, CT-GRADE-23/24; #991).

Three things can stand where a criterion's mark goes, and a teacher must never confuse them:

* a **scored** mark — including an earned zero for a wrong answer;
* **No answer — 0** — a confirmed blank's typed zero (`score_kind='confirmed_blank'`, band NULL,
  FR-DET-12). It is an actual zero input with complete coverage: the locked policy's gate,
  weights, selection, scale and rounding apply to it unchanged (FR-GRADE-23);
* **Mark not yet available** — no score row, or a `triage` row: the input is missing.

A missing required input leaves the paper incomplete, so it has **no school-facing total or
grade** (FR-GRADE-24): the figure the ledger holds for it is a partial subtotal and is only ever
shown labelled as one. An evidence checklist's children are each counted once (a composite has no
row of its own, FR-PKG-25); a missing child leaves it incomplete and an all-blank checklist totals
zero (FR-GRADE-25).

`prepare_results` is the pure computation M-PIPE calls (CT-GRADE-23/24). `school_facing` is the one
projection every presentation reads — the console's Results screens, the marks CSV, the workbook
and the per-student PDF — so the formats cannot disagree about what is missing. It reads a stored
grade row as stored: a historical grade is never recomputed or relabelled here (NFR-GRADE-06); a
historical blank zero stored as an ordinary band (before #990) stays an ordinary scored zero.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from .constants import ROUTING_TRIAGE
from .policy import Coverage, coverage_for
from .stored_rows import _row_value

#: The score kind a confirmed blank's typed zero carries (`criterion_score.score_kind`, #990).
SCORE_KIND_CONFIRMED_BLANK = "confirmed_blank"

#: A criterion's result status: a mark, a confirmed nonresponse, or no mark yet.
CRITERION_SCORED = "scored"
CRITERION_NO_ANSWER = "no_answer"
CRITERION_NOT_AVAILABLE = "not_available"

#: A paper's result status. `complete` is the only one with a school-facing total and grade.
RESULT_COMPLETE = "complete"
RESULT_INCOMPLETE = "incomplete"
RESULT_WITHHELD_BY_POLICY = "withheld_by_policy"
RESULT_NOT_MARKED = "not_marked"

#: The teacher's words (FR-GRADE-24). The per-student PDF prints the dash as a hyphen
#: (its core font has no em dash); every other surface shows it as written.
NO_ANSWER_TEXT = "No answer — 0"
NOT_AVAILABLE_TEXT = "Mark not yet available"


@dataclass(frozen=True)
class CriterionResult:
    """One criterion of one paper: its status, the points it counts (0 for a confirmed blank,
    None when not available), and the teacher's text for the line."""

    criterion_id: str
    label: str
    status: str
    points: float | None
    text: str


@dataclass(frozen=True)
class StudentResult:
    """One paper's results. `total` and `grade` are the school-facing figures and are None unless
    `status` is `complete`. `subtotal` is the partial sum of the inputs that did arrive, set only
    for an incomplete paper, and always presented labelled as partial. `reason` is a code
    (`missing_input`, `gate_not_met`, or the run's hold reason for a paper not marked); `note`
    is the teacher sentence, with names, never internal ids."""

    submission_id: str
    status: str
    total: float | None
    grade: str | None
    subtotal: float | None
    reason: str | None
    note: str
    coverage: Coverage | None = None
    criteria: tuple[CriterionResult, ...] = ()
    missing: tuple[str, ...] = ()
    no_answer: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResultsRevision:
    """What `prepare_results` returns: every expected paper's result under the pinned policy, the
    complete ones beside the incomplete, withheld and unmarked ones, which keep their named
    reason rather than vanishing from expected coverage."""

    run_id: str
    policy_version: str | None
    students: tuple[StudentResult, ...]

    def counts(self) -> dict[str, int]:
        """How many papers have each status (all four present, including zeros) — the coverage
        counts the stage logs instead of any student content."""
        counts = {status: 0 for status in (RESULT_COMPLETE, RESULT_INCOMPLETE,
                                           RESULT_WITHHELD_BY_POLICY, RESULT_NOT_MARKED)}
        for student in self.students:
            counts[student.status] = counts.get(student.status, 0) + 1
        return counts


def is_confirmed_blank(row: Any) -> bool:
    """Whether a stored criterion score is a confirmed blank's typed zero (FR-DET-12)."""
    return row is not None and _row_value(row, "score_kind") == SCORE_KIND_CONFIRMED_BLANK


def criterion_status(row: Any) -> str:
    """The status of one criterion from its score row (or None when it has no row): a row that
    carries no figure, or sits in `triage`, is not available — never a zero."""
    if row is None:
        return CRITERION_NOT_AVAILABLE
    if _row_value(row, "points") is None or _row_value(row, "routing") == ROUTING_TRIAGE:
        return CRITERION_NOT_AVAILABLE
    if is_confirmed_blank(row):
        return CRITERION_NO_ANSWER
    return CRITERION_SCORED


def criterion_text(status: str, points: float | None) -> str:
    """The teacher's text for one criterion line."""
    if status == CRITERION_NO_ANSWER:
        return NO_ANSWER_TEXT
    if status == CRITERION_NOT_AVAILABLE or points is None:
        return NOT_AVAILABLE_TEXT
    return f"{float(points):g}"


def _names(ids: Iterable[str], labels: Mapping[str, str]) -> str:
    """The criteria's teacher names, de-duplicated in first-seen order (two lines of one question
    share its name)."""
    seen: list[str] = []
    for criterion_id in ids:
        name = labels.get(criterion_id) or "a question"
        if name not in seen:
            seen.append(name)
    return ", ".join(seen)


def school_facing(
    *,
    total: float | None,
    grade: str | None,
    missing: Sequence[str],
    no_answer: Sequence[str] = (),
    labels: Mapping[str, str] | None = None,
    not_marked_reason: str | None = None,
) -> dict[str, Any]:
    """The one school-facing projection of a paper's figures (FR-GRADE-24): `status`, the
    `total` and `grade` a school may see (None unless complete), the labelled partial
    `subtotal`, the `reason` code and the teacher `note`.

    `total`/`grade` are what the grade computation produced (or the ledger stored); `missing` the
    criteria with no mark; `no_answer` the criteria scored as a confirmed blank."""
    labels = labels or {}
    blank_note = (f"{NO_ANSWER_TEXT} for {_names(no_answer, labels)}." if no_answer else "")
    if not_marked_reason is not None:
        return {
            "status": RESULT_NOT_MARKED, "total": None, "grade": None, "subtotal": None,
            "reason": not_marked_reason,
            "note": "Not marked: this paper is held back from the run, so it has no mark yet.",
        }
    if missing:
        note = (f"Incomplete — {NOT_AVAILABLE_TEXT.lower()} for {_names(missing, labels)}, "
                "so there is no total or grade yet.")
        if total is not None:
            note += f" The partial subtotal {float(total):.2f} is not the total."
        return {
            "status": RESULT_INCOMPLETE, "total": None, "grade": None,
            "subtotal": None if total is None else float(total),
            "reason": "missing_input", "note": (note + " " + blank_note).strip(),
        }
    if total is None:
        return {
            "status": RESULT_WITHHELD_BY_POLICY, "total": None, "grade": None, "subtotal": None,
            "reason": "gate_not_met",
            "note": ("No grade: the test's grading rule withholds it because a required part "
                     "did not reach its minimum. " + blank_note).strip(),
        }
    return {
        "status": RESULT_COMPLETE, "total": float(total), "grade": grade, "subtotal": None,
        "reason": None, "note": blank_note,
    }


def stored_school_facing(
    grade_row: Any, *, no_answer: Sequence[str] = (), labels: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """`school_facing` over a stored `submission_grade` row, read as stored (NFR-GRADE-06): its
    `missing_criteria` decide incompleteness, its `total` is the partial subtotal when any is
    missing. Nothing is recomputed."""
    raw_missing = _row_value(grade_row, "missing_criteria")
    missing = tuple(json.loads(raw_missing or "[]")) if isinstance(raw_missing, str) else tuple(
        raw_missing or ())
    if not missing and int(_row_value(grade_row, "criteria_missing") or 0) > 0:
        # A counter without its list (an older row): still incomplete, named generically.
        missing = ("",)
    return school_facing(
        total=_row_value(grade_row, "total"), grade=_row_value(grade_row, "grade"),
        missing=missing, no_answer=no_answer, labels=labels,
    )


def _members(expected_manifest: Any) -> list[tuple[str, bool, str | None]]:
    """`(submission_id, admitted, hold_reason)` per expected paper, from a `RunManifest` (its
    `members`) or any iterable of members or submission ids."""
    raw = getattr(expected_manifest, "members", expected_manifest)
    out: list[tuple[str, bool, str | None]] = []
    for member in raw or ():
        if isinstance(member, str):
            out.append((member, True, None))
            continue
        out.append((
            str(_row_value(member, "submission_id")),
            bool(_row_value(member, "admitted") if _row_value(member, "admitted") is not None
                 else True),
            _row_value(member, "hold_reason"),
        ))
    return out


def prepare_results(
    run: Any,
    expected_manifest: Any,
    typed_scores: Iterable[Any],
    pinned_policy: Mapping[str, Any],
) -> ResultsRevision:
    """The run's results revision (CT-GRADE-23/24): every expected paper scored from its typed
    score rows under the pinned policy, blank zeros kept apart from missing inputs. Pure: no
    store, clock, settings or model.

    `run` is the run id (or a row carrying `run_id`); `expected_manifest` the pinned run's
    manifest (`RunManifest`, or its members, or submission ids); `typed_scores` the run's
    criterion score rows (`submission_id`, `criterion_id`, `points`, `routing`, `state`,
    `score_kind`, `band`); `pinned_policy` the policy surface `GradingService` resolves from the
    run's pinned package version (`policy`, `criteria_ids`, `boundaries`, `band_spans`,
    `labels`, `policy_version`). An expected paper the manifest did not admit and that has no
    score keeps its hold reason; it is not erased from the revision."""
    from .service import GradingService

    run_id = run if isinstance(run, str) else str(_row_value(run, "run_id"))
    by_submission: dict[str, list[Any]] = {}
    for row in typed_scores:
        by_submission.setdefault(str(_row_value(row, "submission_id")), []).append(row)
    criteria_ids: Sequence[str] = pinned_policy["criteria_ids"]
    labels: Mapping[str, str] = pinned_policy.get("labels") or {}
    students: list[StudentResult] = []
    for submission_id, admitted, hold_reason in _members(expected_manifest):
        rows = by_submission.get(submission_id, [])
        by_criterion = {str(_row_value(row, "criterion_id")): row for row in rows}
        criteria = tuple(
            CriterionResult(
                criterion_id=criterion_id,
                label=labels.get(criterion_id, criterion_id),
                status=(status := criterion_status(by_criterion.get(criterion_id))),
                points=(None if status == CRITERION_NOT_AVAILABLE
                        else float(_row_value(by_criterion[criterion_id], "points"))),
                text=criterion_text(status, None if status == CRITERION_NOT_AVAILABLE
                                    else _row_value(by_criterion[criterion_id], "points")),
            )
            for criterion_id in criteria_ids
        )
        no_answer = tuple(c.criterion_id for c in criteria if c.status == CRITERION_NO_ANSWER)
        if not admitted and not rows:
            projection = school_facing(total=None, grade=None, missing=(),
                                       not_marked_reason=hold_reason or "not_admitted")
            coverage = coverage_for((), criteria_ids)
            missing = tuple(criteria_ids)
        else:
            computed = GradingService._submission_computation(pinned_policy, rows)
            coverage = computed["coverage"]
            missing = tuple(computed["missing"])
            projection = school_facing(total=computed["total"], grade=computed["grade"],
                                       missing=missing, no_answer=no_answer, labels=labels)
        students.append(StudentResult(
            submission_id=submission_id, status=projection["status"],
            total=projection["total"], grade=projection["grade"],
            subtotal=projection["subtotal"], reason=projection["reason"],
            note=projection["note"], coverage=coverage, criteria=criteria,
            missing=missing, no_answer=no_answer,
        ))
    return ResultsRevision(
        run_id=run_id, policy_version=pinned_policy.get("policy_version"),
        students=tuple(students),
    )


__all__ = [
    "CRITERION_NOT_AVAILABLE", "CRITERION_NO_ANSWER", "CRITERION_SCORED", "CriterionResult",
    "NOT_AVAILABLE_TEXT", "NO_ANSWER_TEXT", "RESULT_COMPLETE", "RESULT_INCOMPLETE",
    "RESULT_NOT_MARKED", "RESULT_WITHHELD_BY_POLICY", "ResultsRevision",
    "SCORE_KIND_CONFIRMED_BLANK", "StudentResult", "criterion_status",
    "criterion_text", "is_confirmed_blank", "prepare_results", "school_facing",
    "stored_school_facing",
]
