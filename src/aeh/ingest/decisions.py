"""The operator's decision on a parked paper, recorded (live-test blocker B8).

Releasing or closing a parked paper used to write only the paper's two status columns, so the
system kept no trace of *what the operator decided*: whose a nameless paper is, which tick of a
doubled mark is meant, which test a wrong-test paper belongs to. And a paper whose student the
identity check (V3) could not match could only be closed — the student then had no grade
unless the sheet was rescanned with the name written more clearly.

This module is the record and the one new decision:

* **every resolution is recorded** — one append-only `quarantine_decision` row: the paper, the
  resolution, the operator's name as the console supplied it, when, the student it was
  assigned to (if any), the identity check's verdict before the decision, and the operator's
  own note (the tick they read, the test it belongs to);
* **`assigned`** — the operator names the student on the class list the paper belongs to. The
  submission's `student_ref` is set to that student and its identity check is recorded as
  passed *by the operator* (the decision row keeps the check's own verdict), so the paper is
  graded under that student. Refused for a student not on the class list, or one who already
  has a paper in the class: the operator's choice may never give one student two papers.

Nothing here decides anything itself: the console calls it with the operator's choice. The
module issues only the declared statements below, keyword-parameterized (FR-STORE-08).
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from aeh.store import STATEMENTS, TIER_MIGRATIONS, Migration, Statement, Tier

from .schema import INGEST_STATEMENTS

#: The resolutions a decision row may carry: the two the console always offered, plus the
#: operator's assignment of a nameless or unmatched paper to a student on the list.
QUARANTINE_DECISIONS: tuple[str, ...] = ("matched", "unresolvable", "assigned")


# --- Tier C, migration 35 (B8): the operator's decision, recorded -----------------------------
_INGEST_QUARANTINE_DECISION = Migration(
    version=35,
    name="ingest_quarantine_decision",
    statements=(
        Statement(
            """
            CREATE TABLE quarantine_decision (
                decision_id   TEXT NOT NULL PRIMARY KEY,
                submission_id TEXT NOT NULL REFERENCES submission(submission_id),
                resolution    TEXT NOT NULL
                              CHECK (resolution IN ('matched', 'unresolvable', 'assigned')),
                actor         TEXT NOT NULL,
                student_ref   TEXT,
                prior_identity TEXT,
                note          TEXT,
                decided_at    TEXT NOT NULL
            )
            """
        ),
    ),
)

TIER_MIGRATIONS[Tier.COHORT] = TIER_MIGRATIONS[Tier.COHORT] + (_INGEST_QUARANTINE_DECISION,)


_DECISION_STATEMENTS = {
    "insert_quarantine_decision": Statement(
        "INSERT INTO quarantine_decision (decision_id, submission_id, resolution, actor, "
        "student_ref, prior_identity, note, decided_at) VALUES (:decision_id, "
        ":submission_id, :resolution, :actor, :student_ref, :prior_identity, :note, "
        ":decided_at)"
    ),
    "select_quarantine_decisions": Statement(
        "SELECT decision_id, submission_id, resolution, actor, student_ref, prior_identity, "
        "note, decided_at FROM quarantine_decision ORDER BY decided_at, decision_id"
    ),
    "select_submission_for_decision": Statement(
        "SELECT submission_id, student_ref, v3_identity, quarantined FROM submission "
        "WHERE submission_id = :submission_id"
    ),
    "select_roster_ref": Statement(
        "SELECT student_ref FROM roster WHERE student_ref = :student_ref"
    ),
    # The student's listed name, for a refusal that names them the way the teacher does.
    "select_roster_name": Statement(
        "SELECT full_name FROM roster WHERE student_ref = :student_ref"
    ),
    # A student "has a paper" unless theirs was CLOSED as unresolvable (status `incomplete`,
    # the parked flag cleared): a closed paper is never graded, so it does not block the real
    # one being given to them; a matched paper still parked could yet be released, so it does.
    "select_other_paper_of_student": Statement(
        "SELECT submission_id FROM submission WHERE student_ref = :student_ref "
        "AND submission_id != :submission_id "
        "AND NOT (ingest_status = 'incomplete' AND quarantined = 0)"
    ),
    "update_submission_assignment": Statement(
        "UPDATE submission SET student_ref = :student_ref, v3_identity = 'pass' "
        "WHERE submission_id = :submission_id"
    ),
    # `assign_identity_parked_paper` (FR-CALIB-17): the gates a release reads, and the release.
    "select_submission_gates": Statement(
        "SELECT v0_integrity, v1_pages, v2_structure, v3_identity, v4_match, quarantined, "
        "v4_signals FROM submission WHERE submission_id = :submission_id"
    ),
    "release_assigned_submission": Statement(
        "UPDATE submission SET ingest_status = 'ok', quarantined = 0 "
        "WHERE submission_id = :submission_id"
    ),
}
INGEST_STATEMENTS.update(_DECISION_STATEMENTS)
STATEMENTS.update(_DECISION_STATEMENTS)


class QuarantineDecisionError(ValueError):
    """A decision the record refuses, in the operator's words; nothing was written."""


def repeated_decision(handle: Any, submission_id: str, *, resolution: str,
                      student_ref: str | None, note: str | None) -> bool:
    """Whether this exact decision is already the paper's last recorded one — a double-click,
    a retried request or a back navigation, which must change nothing (FR-CONSOLE-02)."""
    clean_note = (str(note).strip() or None) if note is not None else None
    recorded = [d for d in quarantine_decisions(handle) if d["submission_id"] == submission_id]
    return bool(recorded) and (
        recorded[-1]["resolution"], recorded[-1]["student_ref"], recorded[-1]["note"]
    ) == (resolution, student_ref, clean_note)


def check_assignment(handle: Any, submission_id: str, student_ref: str) -> None:
    """Refuse an assignment that would grade a paper under nobody, give a student two papers,
    or move a paper that is not waiting for one: only a parked paper whose student the
    identity check could not match (and whose pages were read) is assignable. A look only:
    nothing is written."""
    rows = list(handle.query(INGEST_STATEMENTS["select_submission_for_decision"],
                             submission_id=submission_id))
    if not rows:
        raise QuarantineDecisionError(
            f"no paper {submission_id!r} is in this class. Nothing was written.")
    identity = str(rows[0]["v3_identity"] or "")
    if not rows[0]["quarantined"] or identity == "pass":
        raise QuarantineDecisionError(
            "only a parked paper whose student was not matched can be given to a student; "
            "this one is not. Nothing was written.")
    if identity == "not_reached":
        raise QuarantineDecisionError(
            "this paper's pages were never read, so there is nothing to grade: close it, or "
            "rescan it and upload it again. Nothing was written.")
    if not student_ref:
        raise QuarantineDecisionError(
            "choose the student this paper belongs to. Nothing was written.")
    if not list(handle.query(INGEST_STATEMENTS["select_roster_ref"], student_ref=student_ref)):
        raise QuarantineDecisionError(
            "that student is not on this class's list. Add the student to the class "
            "first, then assign the paper. Nothing was written.")
    others = list(handle.query(INGEST_STATEMENTS["select_other_paper_of_student"],
                               student_ref=student_ref, submission_id=submission_id))
    if others:
        named = list(handle.query(INGEST_STATEMENTS["select_roster_name"],
                                  student_ref=student_ref))
        who = (str(named[0]["full_name"] or "") if named else "") or student_ref
        raise QuarantineDecisionError(
            f"{who} already has a paper in this class; one student cannot be graded on two "
            "papers. Remove or move that paper first. Nothing was written.")


def record_quarantine_decision(
    handle: Any,
    submission_id: str,
    *,
    resolution: str,
    actor: str,
    student_ref: str | None = None,
    note: str | None = None,
    tx: Any = None,
) -> str:
    """Record one decision on a parked paper and, for `assigned`, give the paper to the named
    student. Runs inside the caller's transaction when `tx` is given (the console's status
    write and this record land together), else opens its own. Returns the decision id."""
    if resolution not in QUARANTINE_DECISIONS:
        raise QuarantineDecisionError(
            f"{resolution!r} is not one of {', '.join(QUARANTINE_DECISIONS)}. "
            "Nothing was written.")
    rows = list(handle.query(INGEST_STATEMENTS["select_submission_for_decision"],
                             submission_id=submission_id))
    if not rows:
        raise QuarantineDecisionError(
            f"no paper {submission_id!r} is in this class. Nothing was written.")
    prior_identity = rows[0]["v3_identity"]
    clean_note = (str(note).strip() or None) if note is not None else None
    if repeated_decision(handle, submission_id, resolution=resolution,
                         student_ref=student_ref, note=note):
        # The same decision posted again records nothing new: FR-CONSOLE-02.
        return str(quarantine_decisions(handle)[-1]["decision_id"])
    if resolution == "assigned":
        check_assignment(handle, submission_id, str(student_ref or ""))
    decision_id = f"qd-{uuid.uuid4().hex[:12]}"

    def write(target: Any) -> None:
        if resolution == "assigned":
            target.execute(INGEST_STATEMENTS["update_submission_assignment"],
                           student_ref=student_ref, submission_id=submission_id)
        target.execute(
            INGEST_STATEMENTS["insert_quarantine_decision"],
            decision_id=decision_id, submission_id=submission_id, resolution=resolution,
            actor=str(actor or "operator"), student_ref=student_ref,
            prior_identity=None if prior_identity is None else str(prior_identity),
            note=clean_note,
            decided_at=datetime.now(timezone.utc).isoformat())

    if tx is not None:
        write(tx)
    else:
        with handle.transaction() as own:
            write(own)
    return decision_id


def assign_identity_parked_paper(handle: Any, submission_id: str, student_ref: str, *,
                                 actor: str, note: str | None = None) -> str:
    """Give a paper parked only because its student was not matched to the named roster entry,
    and release it to grading, in one transaction: the `assigned` decision recorded, then the
    paper's status set to `ok`. Returns the decision id.

    The headless form of what the console's parked page does by hand. M-CALIB uses it for a
    test's marked examples (FR-CALIB-17): their calibration cohort lists one entry per example,
    and the name written on an example is never the entry's, so each one parks at V3 by design.
    Refused unless identity is the paper's ONLY failed check — its pages read and complete
    (V0..V2 `pass`) and the right test (V4 `match`) — so a paper parked for anything else stays
    parked. Every refusal writes nothing."""
    rows = list(handle.query(INGEST_STATEMENTS["select_submission_gates"],
                             submission_id=submission_id))
    if not rows:
        raise QuarantineDecisionError(
            f"no paper {submission_id!r} is in this class. Nothing was written.")
    gates = rows[0]
    if not (str(gates["v0_integrity"]) == str(gates["v1_pages"]) == str(gates["v2_structure"])
            == "pass" and str(gates["v4_match"]) == "match"):
        raise QuarantineDecisionError(
            "this paper was parked for a reason other than its student's name (its pages, its "
            "questions or its test), so it is not released. Nothing was written.")
    if "blank_proof" in json.loads(gates["v4_signals"] or "{}"):
        # Its questions passed only on proof of empty areas, which a failed intake withdraws.
        raise QuarantineDecisionError(
            "this paper has answers left empty that were never confirmed, because its student was "
            "not matched, so it is not released. Nothing was written.")
    check_assignment(handle, submission_id, student_ref)
    with handle.transaction() as tx:
        decision_id = record_quarantine_decision(
            handle, submission_id, resolution="assigned", actor=actor,
            student_ref=student_ref, note=note, tx=tx)
        tx.execute(INGEST_STATEMENTS["release_assigned_submission"],
                   submission_id=submission_id)
    return decision_id


def quarantine_decisions(handle: Any) -> list[dict[str, Any]]:
    """Every recorded decision in the cohort, oldest first — the audit trail the parked page
    shows beside each paper."""
    return [dict(row) for row in handle.query(INGEST_STATEMENTS["select_quarantine_decisions"])]


__all__ = [
    "QUARANTINE_DECISIONS",
    "assign_identity_parked_paper",
    "QuarantineDecisionError",
    "check_assignment",
    "quarantine_decisions",
    "record_quarantine_decision",
    "repeated_decision",
]
