"""The shared state, controls and safe diagnostic for a grading run (FR-CONSOLE-102)."""

from __future__ import annotations

from typing import Any, Mapping

RUN_COMMAND_SLUGS: tuple[str, ...] = (
    "pause-run", "resume-run", "stop-run", "cancel-run", "delete-run",
)
_SLUG_ACTION = {slug: slug.removesuffix("-run") for slug in RUN_COMMAND_SLUGS}
_ATTENTION_STATES = frozenset({
    "paused", "blocked", "interrupted", "failed", "stopped", "status_unavailable",
})

# The ledger can contain an exception type followed by untrusted text (provider response,
# document or local configuration). Recognize only known prefixes; never return the suffix.
_PAUSE_CATEGORIES = {
    "operator request": "pause_requested",
    "cost ceiling reached": "cost_ceiling",
    "ProviderUnavailableError": "provider_unavailable",
    "BuildChangedError": "provider_build_changed",
    "composition fault": "composition_fault",
    "ConfigurationError": "configuration_error",
}
_PAUSE_DETAILS = {
    "provider_unavailable": "The model service this run uses could not answer.",
    "provider_build_changed": "The model service answered with a different version than this run uses.",
    "composition_fault": "A grading step hit an internal error.",
    "configuration_error": "The grading configuration could not be used.",
}
_NEXT_STEPS = {
    "backend_profile_changed": "Start the console with the run’s original settings profile, then resume.",
    "run_config_unavailable": "Ask an operator to restore access to the run’s original settings before resuming.",
    "frozen_config_changed": "Ask an operator to check the original configuration. If it cannot be restored, a fresh run is required.",
    "cost_ceiling": "Ask an operator to review spending. Changing Settings does not raise the limit for this run.",
    "provider_unavailable": "Check access, credentials and credit for the original model service, or check that the local model server is running.",
    "provider_build_changed": "Restore the model version this run started with before resuming.",
    "composition_fault": "Ask an operator to inspect the run log and fix the grading step before resuming.",
    "configuration_error": "Ask an operator to check the run’s original grading configuration before resuming.",
    "start_refused": "Ask an operator to check the original grading settings and the run log before resuming.",
    "owner_clock_unverifiable": "Check the computer’s clock before resuming.",
    "results_not_committed": "Ask an operator to inspect the finishing steps in the run log and fix the problem before resuming.",
    "extract_dependency_quarantined": "Choose Resume the run to continue from the saved work. The affected answer stays unmarked. Open Grading issues to see what to check in Results.",
    "scoring_stalled": "Open Grading issues and the run log. If no answer or paper is listed, ask an operator to check the grading service before resuming.",
    "legacy_source_unpinned": "A fresh grading run is required. The previous run cannot resume safely.",
    "pinned_source_changed": "A fresh grading run is required. The previous run cannot resume on changed papers.",
}
_WORKER_BLOCKERS = frozenset({
    "no_worker_picked_up", "worker_unavailable", "earlier_run_has_no_worker", "owner_expired",
    "no_headway", "step_deadline_passed", "wait_deadline_passed",
})


def _diagnostic(status: str, reason: str | None, reason_text: str | None,
                hold: str | None, ledger_reason: Any, permitted: tuple[str, ...],
                reason_words: Mapping[str, str]) -> dict[str, str | None]:
    if status not in _ATTENTION_STATES and not hold:
        return {"detail": None, "next_action": None}
    if status == "status_unavailable":
        return {"detail": "The console could not read this run’s state.",
                "next_action": "Check that the data folder is accessible, then refresh Jobs."}
    if hold:
        # The lifecycle reason explains why the run stopped; the hold explains why it
        # cannot continue. Both are useful even when they describe different events.
        detail = " ".join(dict.fromkeys(filter(None, (reason_text, reason_words.get(hold)))))
        return {"detail": detail or "This run cannot resume on its original inputs.",
                "next_action": _NEXT_STEPS.get(hold, "Ask an operator to check the original inputs.")}
    if reason in (None, "policy_pause"):
        prefix = str(ledger_reason or "").partition(":")[0].strip()
        category = _PAUSE_CATEGORIES.get(prefix)
        if category:
            reason = category
            reason_text = _PAUSE_DETAILS.get(category) or reason_words.get(category)
    detail = reason_text or "No specific reason was recorded for this run."
    if status == "failed":
        advice = "This run cannot resume. Ask an operator to review the run log and correct the problem before grading again."
    elif reason in _WORKER_BLOCKERS:
        advice = "Check that the console is running with the original settings and the model service is available, then resume."
    elif reason in _NEXT_STEPS:
        advice = _NEXT_STEPS[reason]
    elif reason in ("pause_requested", "stop_requested") or status == "stopped":
        advice = "Resume when you are ready to continue this run."
    elif "resume-run" in permitted:
        advice = "Check the run log. Fix any reported problem before resuming this run."
    else:
        advice = "Check the run log or ask an operator to investigate."
    return {"detail": detail, "next_action": advice}


def run_truth(app: Any, cohort_id: str, run_id: str, ledger_status: Any,
              ledger_reason: Any = None) -> dict[str, Any]:
    """Use the managed lifecycle when it exists; old runs retain their legacy controls."""
    from aeh.orch import Orchestrator, RunKey, delete_confirmation
    from aeh.orch.run_control_types import REASON_TEXT

    status, revision = str(ledger_status or ""), 0
    catalogue = RUN_COMMAND_SLUGS
    permitted = {"running": ("pause-run",), "paused": ("resume-run",)}.get(status, ())
    reason = reason_text = hold = None
    try:
        if getattr(app._store, "data_dir", None) is not None:
            orchestrator = Orchestrator(app._store)
            if orchestrator.is_managed_run(run_id):
                projected = orchestrator.status((cohort_id, run_id))
                status, revision = projected.state, projected.revision
                reason, reason_text = projected.reason, projected.reason_text
                hold = projected.resume_hold
                permitted = tuple(slug for slug in catalogue
                                  if _SLUG_ACTION[slug] in projected.available_actions)
                if (status == "blocked" and projected.phase == "scoring"
                        and reason in ("results_not_committed", "scoring_stalled", "no_headway")):
                    if reason == "results_not_committed":
                        reason, reason_text = "scoring_stalled", "Grading stopped before it finished marking."
                    try:
                        terminal_dependency = orchestrator.blocked_score_dependencies(run_id)
                    except Exception:  # the more specific diagnostic is optional
                        terminal_dependency = 0
                    if terminal_dependency and "resume-run" in permitted:
                        reason = "extract_dependency_quarantined"
                        reason_text = "A judging step was waiting for an answer that could not be verified."
    except Exception:  # noqa: BLE001 — uncertain authority is never permission to act
        status, revision, permitted = "status_unavailable", 0, ()
    payload: dict[str, Any] = {
        "status": status,
        "revision": revision,
        "actions": catalogue,
        "available_actions": permitted,
        "error": _diagnostic(status, reason, reason_text, hold, ledger_reason, permitted, REASON_TEXT),
    }
    if "delete-run" in permitted:
        payload["confirm_delete"] = delete_confirmation(RunKey(cohort_id, run_id), revision)
    return payload


__all__ = ["RUN_COMMAND_SLUGS", "run_truth"]
