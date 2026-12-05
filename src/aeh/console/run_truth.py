"""The one truthful run read every run surface shares (FR-CONSOLE-102, CT-CONSOLE-64).

Jobs, Monitor and past tests used to render the ledger's mirrored `run.status`, which says
`complete` the moment scoring drained and says `running` after its owner expired. §4.8.7 (#1001)
pins the read to M-PIPE's projection instead — `results_ready` only once a results revision is
durable, `interrupted` once a claim lapsed — and exposes the revision a command must name
beside the enumerated operations the screen may offer.

A run no command manages has no lifecycle row to project; its ledger status is the only truth
there is, and it is served as-is at revision 0.
"""

from __future__ import annotations

from typing import Any

#: §4.8.7's five enumerated operations, spelled as their API slugs. Rendered in this order on
#: every run read so Jobs and Monitor cannot disagree about the catalogue.
RUN_COMMAND_SLUGS: tuple[str, ...] = (
    "pause-run", "resume-run", "stop-run", "cancel-run", "delete-run",
)

#: The M-ORCH action code a slug names, for the projection's permitted set.
_SLUG_ACTION = {
    "pause-run": "pause", "resume-run": "resume", "stop-run": "stop",
    "cancel-run": "cancel", "delete-run": "delete",
}

#: A ledger status as the lifecycle state it stands for when no command manages the run.
#: A complete-but-unmanaged run is read as interrupted (its grades may not be prepared),
#: never as ready.
_LEDGER_STATE = {
    "pending": "not_started", "running": "running", "paused": "paused",
    "failed": "failed", "complete": "interrupted",
}


def _permitted(state: str, actions: Any = None) -> tuple[str, ...]:
    """The enumerated slugs the lifecycle state permits, in the catalogue's order."""
    from aeh.orch.run_control_types import DELETABLE_STATES, TRANSITIONS

    allowed = set(actions or ())
    if actions is None:
        allowed |= set(TRANSITIONS.get(state, {}))
        if state in DELETABLE_STATES:
            allowed.add("delete")
    return tuple(slug for slug in RUN_COMMAND_SLUGS if _SLUG_ACTION[slug] in allowed)


def run_truth(app: Any, cohort_id: str, run_id: str, ledger_status: Any) -> dict[str, Any]:
    """The run's truthful state, revision and enumerated controls for one read.

    The projection wins for a managed run; `ledger_status` answers only when no command has
    ever managed the run (there is nothing to project) or the lifecycle cannot be read (the
    screen still renders, on the ledger's own word, counted nowhere as success).
    """
    status, revision = str(ledger_status or ""), 0
    permitted = _permitted(_LEDGER_STATE.get(status, "interrupted"))
    try:
        from aeh.orch import Orchestrator

        orchestrator = Orchestrator(app._store)
        if orchestrator.is_managed_run(run_id):
            projected = orchestrator.status((cohort_id, run_id))
            status = projected.state
            revision = projected.revision
            permitted = _permitted(status, projected.available_actions)
    except Exception:  # noqa: BLE001 — an unreadable lifecycle leaves the ledger's own status
        pass
    payload: dict[str, Any] = {
        "status": status,
        "revision": revision,
        "actions": RUN_COMMAND_SLUGS,
        "available_actions": permitted,
    }
    if "delete-run" in permitted:
        # FR-ORCH-50 (§4.8.7): the confirmation the Delete commands carries for THIS
        # revision, so the screen can ask for it without re-deriving the server's token.
        from aeh.orch import RunKey, delete_confirmation

        payload["confirm_delete"] = delete_confirmation(RunKey(cohort_id, run_id), revision)
    return payload


__all__ = ["RUN_COMMAND_SLUGS", "run_truth"]
