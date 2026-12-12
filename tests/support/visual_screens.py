"""What the T14 screen cases share (`console_visual_test_plan.md` §3.5, §3.6 and §6's T14,
issue #1093: TC-UI-86…90, TC-REG-34…36).

The cases read the VIS world (`visual_world`) through the console's own reads: the results
screen, one student's detail, the review queue, the configuration, the status and past
tests. This module holds the four things they have in common and nothing else:

* `open_route` — a fragment route with its query, waited for by its level-1 heading.
* `mint_provisional_grade` — the §2.4 case the seeded world does not hold: "one provisional
  total with a range". The seed's four grades come back final, so a case that needs the
  provisional row (TC-UI-87's VI-123 table, TC-REG-34) mints a new revision through the
  ledger's own append-only rule (FR-GRADE-12) rather than editing the delivered one.
* `seed_narrative` — one narrative row, because the seeded world runs no M-SYNTH pass and
  every student's detail therefore has no feedback paragraph for TC-UI-89's 72 ch measure.
* the small read and formatting helpers the oracles compare against.

Everything is **test data and pure formatting**. No case here changes the console.
"""

from __future__ import annotations

import math
from typing import Any
from urllib.parse import urlencode

from tests.support import spa, visual_world as vw


def open_route(page: Any, origin: str, route: str, **query: str) -> str:
    """Open one fragment route (with its query, when given) and wait for its heading."""
    url = f"{origin}/#{route}" + (f"?{urlencode(query)}" if query else "")
    page.goto(url, wait_until="networkidle")
    return spa.wait_for_screen(page)


def read(port: int, path: str, **query: Any) -> dict[str, Any]:
    """One console read as its JSON document, through the console's own API."""
    from tests.support.console_redesign_world import _get_json

    suffix = f"?{urlencode({key: str(value) for key, value in query.items()})}" if query else ""
    return _get_json(port, path + suffix)


# --- the reads the cases compare with ---------------------------------------------------------


def results(port: int, world: vw.VisWorld, run: str | None = None) -> dict[str, Any]:
    return read(port, "/api/v1/results/screen", run_id=run or world.run_new)


def student_detail(port: int, world: vw.VisWorld, name: str,
                   run: str | None = None) -> dict[str, Any]:
    return read(port, "/api/v1/results/student-detail", run_id=run or world.run_new,
                submission_id=world.submissions[name])


def review_queue(port: int) -> dict[str, Any]:
    return read(port, "/api/v1/review-queue")


def students_by_name(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {student["full_name"]: student for student in doc["students"]}


# --- TC-UI-87's and TC-REG-34's missing §2.4 row: a provisional total with a range -----------

def mint_provisional_grade(store: Any, world: vw.VisWorld, name: str, low: float,
                           high: float) -> None:
    """Give one student a provisional total with a stored range, by minting a new current
    `submission_grade` revision (the ledger is append-only, FR-GRADE-12): the delivered
    revision is superseded, never edited, and the new one carries `score_low`/`score_high`
    with `boundary_at_risk = 1` and state `provisional` — the shape M-GRADE stores when a
    range reaches the pass line. Nothing about the lines or their confidences changes."""
    cohort = store.cohort(vw.COHORT_ID)
    (row,) = cohort.query(
        "SELECT * FROM submission_grade WHERE run_id = :r AND submission_id = :s "
        "AND is_current = 1", r=world.run_new, s=world.submissions[name])
    fresh = dict(row)
    fresh.update(revision=int(row["revision"]) + 1, is_current=1, superseded_at=None,
                 score_low=low, score_high=high, boundary_at_risk=1, state="provisional")
    with cohort.transaction() as tx:
        tx.execute(
            "UPDATE submission_grade SET is_current = 0, superseded_at = :at "
            "WHERE run_id = :r AND submission_id = :s AND revision = :v",
            at="2026-12-10T00:00:00+00:00", r=world.run_new, s=world.submissions[name],
            v=row["revision"])
        tx.execute(f"INSERT INTO submission_grade ({', '.join(fresh)}) "
                   f"VALUES ({', '.join(':' + column for column in fresh)})", **fresh)


# --- TC-UI-89's feedback paragraph -----------------------------------------------------------

def seed_narrative(store: Any, world: vw.VisWorld, name: str, text: str) -> None:
    """One whole-paper (l2_test) narrative row for a student, through the narrative table's
    own columns — the row M-SYNTH writes and the detail read renders as the feedback."""
    cohort = store.cohort(vw.COHORT_ID)
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT INTO narrative (narrative_id, submission_id, criterion_id, run_id, level, "
            "question_id, text, citations, score_claim_flag) VALUES (:id, :s, NULL, :r, "
            "'l2_test', '', :text, '[]', 0)",
            id=f"n-vis-{name.split()[0].lower()}", s=world.submissions[name],
            r=world.run_new, text=text)


# --- formatting the oracles compare with ------------------------------------------------------


def confidence_pct(value: float | None) -> str | None:
    """A confidence as the screens print it: `round(value × 100)` with its sign (JS
    `Math.round` rounds .5 up, Python's `round` is banker's; `floor(x + 0.5)` is the same
    rule for the non-negative values a confidence takes)."""
    if value is None:
        return None
    return f"{math.floor(value * 100 + 0.5)}%"


def line_confidences(lines: list[dict[str, Any]]) -> list[float]:
    """Every visible line's recorded confidence, ascending — the list TC-UI-87's median
    oracle sorts (a line without one contributes nothing)."""
    return sorted(float(line["confidence"]) for line in lines if line.get("confidence") is not None)


def median(values: list[float]) -> float | None:
    """The middle value (the mean of the two middles for an even count), as Results.tsx's
    own `median` computes it."""
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    return (ordered[middle] if len(ordered) % 2 == 1
            else (ordered[middle - 1] + ordered[middle]) / 2)


def visible_lines(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Every line the Results overview may show: not held back by the blind sample."""
    return [line for student in doc["students"] if student.get("hidden_until_blind") is not True
            for line in student["criteria"] if line.get("hidden_until_blind") is not True]


def band_counts(lines: list[dict[str, Any]]) -> dict[str, int]:
    """The served `confidence_band` counts the ConfidenceDistribution draws (unknown bands
    and no band contribute nothing)."""
    counts = {"high": 0, "medium": 0, "low": 0}
    for line in lines:
        band = line.get("confidence_band")
        if band in counts:
            counts[band] += 1
    return counts


def ch_count(page: Any, handle: Any) -> float:
    """A box's content width in `ch` units of its own font: the width of a "0" span in the
    element's computed font is one `ch` (the same measure the type probe uses)."""
    return float(handle.evaluate(
        """(el) => {
          const cs = getComputedStyle(el);
          const zero = document.createElement('span');
          zero.textContent = '0';
          zero.style.cssText = 'position:absolute;visibility:hidden;white-space:nowrap';
          zero.style.font = cs.font;
          document.body.appendChild(zero);
          const ch = zero.getBoundingClientRect().width;
          zero.remove();
          const r = el.getBoundingClientRect();
          return ch > 0 ? (r.width - parseFloat(cs.paddingLeft)
            - parseFloat(cs.paddingRight)) / ch : 0;
        }"""))


__all__ = [
    "band_counts", "ch_count", "confidence_pct", "median", "mint_provisional_grade",
    "open_route", "read", "results", "review_queue", "seed_narrative",
    "line_confidences", "student_detail", "students_by_name", "visible_lines",
]
