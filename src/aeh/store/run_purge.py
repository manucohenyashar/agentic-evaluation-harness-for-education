"""The statements that remove one run's disposable rows from its cohort file (FR-ORCH-50).

M-ORCH decides whether a run may be deleted (release protection, quiescence, confirmation) and
runs these inside its own command transaction. They are declared here, beside the cohort purge,
because M-STORE owns every statement that irreversibly deletes rows other modules wrote — so the
write-set guards (TC-AGG-16 among them) see one sanctioned deleter, not a second one in M-ORCH.

Every statement is keyed by the run alone. Nothing here is keyed by a paper, a document, a
roster entry or a package: those outlive every run.
"""

from __future__ import annotations

from typing import Mapping

from .interfaces import Statement

#: The run's disposable tables, children before parents: the order a deletion visits them.
RUN_PURGE_ORDER: tuple[str, ...] = (
    "evidence", "verdict", "decision_prescreen", "criterion_score", "submission_grade",
    "narrative", "review_queue", "cell_phase", "escalation_request", "circuit_breaker",
    "run_control", "blind_draft", "blind_draw_seat", "blind_draw", "run_attempt", "run_command",
    "run_transition", "run_lifecycle", "run_release", "run_manifest_member", "run_manifest",
    "work_unit", "run",
)

#: One declared statement per table in `RUN_PURGE_ORDER`.
RUN_PURGE_DELETES: Mapping[str, Statement] = {
    "evidence": Statement(
        "DELETE FROM evidence WHERE work_id IN "
        "(SELECT work_id FROM work_unit WHERE run_id = :run_id)"
    ),
    "verdict": Statement(
        "DELETE FROM verdict WHERE work_id IN "
        "(SELECT work_id FROM work_unit WHERE run_id = :run_id)"
    ),
    "decision_prescreen": Statement("DELETE FROM decision_prescreen WHERE run_id = :run_id"),
    "criterion_score": Statement("DELETE FROM criterion_score WHERE run_id = :run_id"),
    "submission_grade": Statement("DELETE FROM submission_grade WHERE run_id = :run_id"),
    "narrative": Statement("DELETE FROM narrative WHERE run_id = :run_id"),
    "review_queue": Statement("DELETE FROM review_queue WHERE run_id = :run_id"),
    "cell_phase": Statement("DELETE FROM cell_phase WHERE run_id = :run_id"),
    "escalation_request": Statement("DELETE FROM escalation_request WHERE run_id = :run_id"),
    "circuit_breaker": Statement("DELETE FROM circuit_breaker WHERE run_id = :run_id"),
    "run_control": Statement("DELETE FROM run_control WHERE run_id = :run_id"),
    "blind_draft": Statement("DELETE FROM blind_draft WHERE run_id = :run_id"),
    "blind_draw_seat": Statement("DELETE FROM blind_draw_seat WHERE run_id = :run_id"),
    "blind_draw": Statement("DELETE FROM blind_draw WHERE run_id = :run_id"),
    "run_attempt": Statement("DELETE FROM run_attempt WHERE run_id = :run_id"),
    "run_command": Statement("DELETE FROM run_command WHERE run_id = :run_id"),
    "run_transition": Statement("DELETE FROM run_transition WHERE run_id = :run_id"),
    "run_lifecycle": Statement("DELETE FROM run_lifecycle WHERE run_id = :run_id"),
    "run_release": Statement("DELETE FROM run_release WHERE run_id = :run_id"),
    # #994 (FR-ORCH-52): the frozen manifest is the run's own; papers it names outlive it.
    "run_manifest_member": Statement("DELETE FROM run_manifest_member WHERE run_id = :run_id"),
    "run_manifest": Statement("DELETE FROM run_manifest WHERE run_id = :run_id"),
    "work_unit": Statement("DELETE FROM work_unit WHERE run_id = :run_id"),
    "run": Statement("DELETE FROM run WHERE run_id = :run_id"),
}

if set(RUN_PURGE_DELETES) != set(RUN_PURGE_ORDER):
    raise RuntimeError("RUN_PURGE_DELETES and RUN_PURGE_ORDER must name the same tables")
