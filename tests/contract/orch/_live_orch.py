"""Shared world for the TS-175 live provider-clause cases (`TC-LIVE-ORCH-C-35..C-39`).

These cases sit at **rung 2**: the real `Orchestrator`, the real cohort SQLite file, and
the real injected clock. Nothing here stands in for the store (§4.2 forbids it); the
fixture seeds only what `M-INGEST`/`M-PKG` would have written (the `tests/support/orch_run`
precedent), and every behavioural assertion is made through the shipped M-ORCH doors.

`build` is the four-part chain every case stands on — a real cohort, a real Tier P
package, a resolved `RunConfig`, and a created run — with the injected clock the
ownership cases need. `typed_state` is the differential `CT-ORCH-37` compares: the run's
own rows, read back as stored tuples, so a refused mutation is visible as an unchanged
snapshot rather than an unchanged `status` field.
"""

from __future__ import annotations

from typing import Any, Sequence

from aeh.conf import CohortRef, resolve_run_config
from aeh.orch import Orchestrator, RunKey
from tests.support.conf_builders import EDGE_PANEL_3, edge_cfg
from tests.support.orch_run import ORCH_COHORT_ID, seed_cohort, seed_package

#: One admitted paper and one atomic criterion unless a case says otherwise.
DEFAULT_SUBMISSIONS = ("SYN-001",)
DEFAULT_CRITERIA = ({"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"},)

#: The run-scoped tables `CT-ORCH-37` protects. `run_manifest*` is here because a stale
#: writer must not re-pin or move the frozen scope either; the lifecycle row and the
#: attempt/command/transition audit make "the reply landed" and "the write landed" separable.
SNAPSHOT_TABLES = (
    "work_unit",
    "run_attempt",
    "run_lifecycle",
    "criterion_score",
    "submission_grade",
    "run_transition",
    "run_command",
    "run_manifest",
    "run_manifest_member",
)


def cfg_for(cohort_id: str, *, profile: str = "edge-local", panel: Any = None) -> Any:
    """A resolved `RunConfig` naming `cohort_id` over the given profile/panel."""
    return resolve_run_config(
        edge_cfg(HARNESS_PROFILE=profile, panel=panel or EDGE_PANEL_3),
        CohortRef(cohort_id=cohort_id, consent_class="synthetic"),
    )


def build(
    store: Any,
    *,
    clock: Any = None,
    submissions: Sequence[str] = DEFAULT_SUBMISSIONS,
    criteria: Sequence[dict[str, Any]] = DEFAULT_CRITERIA,
    cohort_id: str = ORCH_COHORT_ID,
    run_id: str | None = None,
    cfg: Any = None,
    package_id: str = "pkg-orch",
) -> tuple[Orchestrator, RunKey, str]:
    """Seed the cohort/package and create one run; return `(orchestrator, key, version)`.

    The run is born `pending` and unmanaged. A case makes it managed with its first
    `command` (Start/Resume), which is also where `FR-ORCH-52`'s manifest is pinned.
    """
    seed_cohort(store, submissions, cohort_id=cohort_id)
    version = seed_package(store, criteria, package_id=package_id)
    orchestrator = Orchestrator(store, clock=clock)
    resolved = cfg if cfg is not None else cfg_for(cohort_id)
    run_id = orchestrator.create_run(cohort_id, version, resolved, run_id=run_id)
    return orchestrator, RunKey(cohort_id, run_id), version


def rows(store: Any, sql: str, **params: Any) -> list[Any]:
    """One query on the default cohort file, for assertions the Orchestrator has no read for."""
    return store.cohort(ORCH_COHORT_ID).query(sql, **params)


def typed_state(store: Any, cohort_id: str, run_id: str) -> dict[str, list[tuple]]:
    """The run's stored typed state, table by table, in row order.

    The snapshot is the `CT-ORCH-37` differential: a refused stale/foreign write must leave
    every tuple exactly as it was. `SELECT *` keeps the projection tied to the schema the
    real writers produced rather than a hand-listed subset that could miss a column.
    """
    handle = store.cohort(cohort_id)
    return {
        table: [tuple(row) for row in handle.query(
            f"SELECT * FROM {table} WHERE run_id = :r ORDER BY rowid", r=run_id)]
        for table in SNAPSHOT_TABLES
    }


__all__ = ["SNAPSHOT_TABLES", "build", "cfg_for", "rows", "typed_state"]
