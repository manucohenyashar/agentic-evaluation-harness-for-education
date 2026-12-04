"""`TS-182` (issue #980) — `TC-LIVE-RES-01`: a previous-schema cohort with historical results
and a legacy active run migrates and recovers without faking a running state, relabelling
history, or lifting legacy release protection.

Test plan §4.8.1.6 (`FR-ORCH-47`, `FR-ORCH-52`, `NFR-ORCH-08`, `NFR-GRADE-06`), rung 2–3: a real
SQLite cohort file standing at the previous supported schema version, migrated through the real
chain on open, with a real package tier for the fresh-run arm.

| Oracle | Assertion |
|---|---|
| complete chain, twice | the first open applies exactly the pending migrations; a second open applies none and reads the same rows |
| no fake Running | the legacy run with `run.status = 'running'` and no lifecycle row reads `interrupted`/`earlier_run_has_no_worker`, never Running |
| history unchanged | the historical criterion score and submission grade keep their band, points, state and total; the run's frozen config is byte-identical |
| legacy release protection | a Delete of the graded legacy run is refused `run_protected` (the `legacy` reason), not accepted |
| safe resume or named hold | a Resume of the legacy active run is either accepted (Queued) or refused with a named reason; never silently running |
| fresh run may use the new policy | a fresh run over the migrated cohort pins a `frozen` manifest with the current blank policy, not `legacy` |

**Written-ahead state.** The issue says "Written ahead of implementation: yes", but the migration
chain, the legacy-state projection and the release guard are all shipped, so this case runs green
and carries no `writtenahead` marker. The stale flag is noted in the PR.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

import aeh.agg  # noqa: F401 — the full migration chain (CLAUDE.md)
import aeh.det  # noqa: F401
import aeh.extract  # noqa: F401
import aeh.grade  # noqa: F401
import aeh.ingest  # noqa: F401
import aeh.integ  # noqa: F401
import aeh.judge  # noqa: F401
import aeh.orch  # noqa: F401
import aeh.pkg  # noqa: F401
import aeh.review  # noqa: F401
import aeh.synth  # noqa: F401
from aeh.conf import CohortRef, resolve_run_config
from aeh.orch import Orchestrator
from aeh.pipeline import run_command, run_status
from aeh.store import (
    _SCHEMA_VERSION_TABLE,
    TIER_MIGRATIONS,
    Tier,
    current_schema_version,
    open_store,
)
from tests.support.conf_builders import edge_cfg
from tests.support.orch_run import seed_package

pytestmark = pytest.mark.integration

COHORT = "c-legacy-res01"
PACKAGE = "pkg-legacy-res01"
ACTIVE_RUN = "run-legacy-active"
COMPLETE_RUN = "run-legacy-complete"
SUBMISSION = "SYN-LEGACY"
CRITERION = "C1"
STAMP = "2026-01-01T00:00:00Z"
PRIOR = current_schema_version(Tier.COHORT) - 1


def _build_prior_cohort(data_dir: Path, package_version: str) -> None:
    """Write a real cohort database standing at `PRIOR`, with history and two legacy runs.

    The migrations are applied through their own declared statements — the same SQL the store
    would run — into a raw connection, exactly as `tests/integration/store/test_migrations.py`'s
    builder does. The rows are the state a binary at `PRIOR` left behind.
    """
    db_path = data_dir / "cohorts" / f"{COHORT}.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    try:
        connection.execute(str(_SCHEMA_VERSION_TABLE))
        for migration in TIER_MIGRATIONS[Tier.COHORT]:
            if migration.version > PRIOR:
                continue
            for statement in migration.statements:
                connection.execute(str(statement))
            connection.execute(
                "INSERT INTO schema_version (version, name, applied_at) VALUES (?, ?, ?)",
                (migration.version, migration.name, STAMP))
        connection.execute(
            "INSERT INTO cohort (cohort_id, consent_class, created_at) VALUES (?, 'synthetic', ?)",
            (COHORT, STAMP))
        connection.execute(
            "INSERT INTO submission (submission_id, cohort_id, student_ref, v3_identity, "
            "ingest_status, quarantined) VALUES (?, ?, 'ref-legacy', 'pass', 'ok', 0)",
            (SUBMISSION, COHORT))
        run_config = json.dumps({"HARNESS_PROFILE": "edge-local", "panel": []}, sort_keys=True)
        for run_id, status in ((ACTIVE_RUN, "running"), (COMPLETE_RUN, "complete")):
            connection.execute(
                "INSERT INTO run (run_id, cohort_id, package_version_id, package_id, "
                "panel_config, backend_profile, provider_config, prompt_template_v, status, "
                "started_at, completed_at, cost_estimate, cost_spend, pause_reason, run_config) "
                "VALUES (?, ?, ?, ?, '[]', 'edge-local', '{}', 1, ?, ?, ?, NULL, 0, NULL, ?)",
                (run_id, COHORT, package_version, PACKAGE, status, STAMP,
                 STAMP if status == "complete" else None, run_config))
        connection.execute(
            "INSERT INTO work_unit (work_id, submission_id, stage, status, run_id, "
            "criterion_id, judge_id, origin, attempts) "
            "VALUES ('w-legacy-score', ?, 'score', 'done', ?, ?, 'judge-1', 'base', 1)",
            (SUBMISSION, ACTIVE_RUN, CRITERION))
        connection.execute(
            "INSERT INTO criterion_score (submission_id, criterion_id, band, points, "
            "judge_count, agreement, state, routing, confidence, run_id) "
            "VALUES (?, ?, 'B', 3.0, 1, 1.0, 'final', 'auto', 0.9, ?)",
            (SUBMISSION, CRITERION, COMPLETE_RUN))
        connection.execute(
            "INSERT INTO submission_grade (submission_id, revision, run_id, is_current, "
            "state, grade, total, policy_version, package_version_id, computed_at, "
            "criteria_total, criteria_auto, criteria_reviewed, criteria_provisional, "
            "criteria_missing) VALUES (?, 0, ?, 1, 'final', 'B', 3.0, 'policy-1', ?, ?, "
            "1, 1, 0, 0, 0)",
            (SUBMISSION, COMPLETE_RUN, package_version, STAMP))
        connection.commit()
    finally:
        connection.close()


def _seed_package_tier(data_dir: Path) -> str:
    """A real package version in the package tier, so a fresh run over the cohort can exist."""
    store = open_store(data_dir)
    try:
        return seed_package(
            store,
            [{"criterion_id": CRITERION, "kind": "open", "scoring_model": "atomic"}],
            package_id=PACKAGE)
    finally:
        store.close()


@pytest.fixture
def migrated(tmp_path: Path, monkeypatch: Any) -> Any:
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    data_dir = tmp_path / "data"
    version = _seed_package_tier(data_dir)
    _build_prior_cohort(data_dir, version)
    store = open_store(data_dir)
    handle = store.cohort(COHORT)
    report = handle._open_report  # noqa: SLF001 -- the open report, privately read
    assert report.schema_version_before == PRIOR, report.schema_version_before
    assert report.schema_version_after == current_schema_version(Tier.COHORT)
    return data_dir, store, version


def _close(store: Any) -> None:
    store.close()


# --- TC-LIVE-RES-01 -----------------------------------------------------------------------------


def test_tc_live_res_01_legacy_cohort_migrates_without_faking_history(
    migrated: Any,
) -> None:
    """The previous-schema cohort migrates to current; the legacy active run reads Interrupted
    (never Running), the historical score/grade/config are unchanged, and a second reopen
    applies nothing. Red if an unowned run reads Running, if a migration relabels history, or if
    the chain is incomplete.
    """
    data_dir, store, _version = migrated
    try:
        active = run_status(store, (COHORT, ACTIVE_RUN))
        assert active.state == "interrupted", (active.state, active.reason_text)
        assert active.reason == "earlier_run_has_no_worker", active.reason
        assert active.result_revision is None

        score = store.cohort(COHORT).query(
            "SELECT band, points, state, judge_count, run_id FROM criterion_score "
            "WHERE run_id = :r", r=COMPLETE_RUN)[0]
        assert (score["band"], float(score["points"]), score["state"],
                int(score["judge_count"]), score["run_id"]) == ("B", 3.0, "final", 1,
                                                               COMPLETE_RUN), dict(score)
        grade = store.cohort(COHORT).query(
            "SELECT grade, total, state, is_current FROM submission_grade "
            "WHERE run_id = :r", r=COMPLETE_RUN)[0]
        assert (grade["grade"], float(grade["total"]), grade["state"],
                int(grade["is_current"])) == ("B", 3.0, "final", 1), dict(grade)
        frozen = store.cohort(COHORT).query(
            "SELECT run_config, backend_profile FROM run WHERE run_id = :r", r=ACTIVE_RUN)[0]
        assert json.loads(frozen["run_config"]) == {
            "HARNESS_PROFILE": "edge-local", "panel": []}
        assert frozen["backend_profile"] == "edge-local"
    finally:
        _close(store)

    # A second process opens the same file: nothing is pending and the history is unchanged.
    store = open_store(data_dir)
    try:
        report = store.cohort(COHORT)._open_report  # noqa: SLF001
        assert report.schema_version_before == current_schema_version(Tier.COHORT)
        assert report.migrations_applied == ()
        assert store.cohort(COHORT).query(
            "SELECT band, points FROM criterion_score WHERE run_id = :r",
            r=COMPLETE_RUN)[0]["band"] == "B"
    finally:
        _close(store)


def test_tc_live_res_01_legacy_release_protection_survives_migration(
    migrated: Any,
) -> None:
    """A graded run no command manages stays protected after migration: a confirmed Delete is
    refused `run_protected` (the legacy reason), so the migration never lifts the guard. Red if
    the Delete is accepted or the refusal is unnamed.
    """
    _data_dir, store, _version = migrated
    try:
        status = run_status(store, (COHORT, COMPLETE_RUN))
        assert status.state == "results_ready", (status.state, status.reason_text)
        from aeh.orch import RunKey
        from aeh.orch.run_control_types import delete_confirmation

        key = RunKey(COHORT, COMPLETE_RUN)
        receipt = Orchestrator(store).command(
            key, "delete", "delete-legacy",
            expected_revision=status.revision,
            confirmation=delete_confirmation(key, status.revision))
        assert receipt.outcome == "refused", receipt
        assert receipt.reason == "run_protected", receipt.reason
        assert store.cohort(COHORT).query(
            "SELECT 1 FROM submission_grade WHERE run_id = :r", r=COMPLETE_RUN), (
            "a refused Delete removed the protected history")
    finally:
        _close(store)


def test_tc_live_res_01_resume_is_safe_or_named_and_a_fresh_run_uses_the_new_policy(
    migrated: Any,
) -> None:
    """A Resume of the legacy active run is accepted (Queued) or refused with a named reason,
    never silently Running; and a fresh run over the migrated cohort pins a `frozen` manifest
    with the current blank policy rather than inheriting `legacy`. Red if the legacy run is
    resumed as Running without a worker, or if the fresh run inherits the legacy policy.
    """
    _data_dir, store, version = migrated
    try:
        status = run_status(store, (COHORT, ACTIVE_RUN))
        receipt = run_command(store, (COHORT, ACTIVE_RUN), "resume",
                              expected_revision=status.revision, wake=False)
        if receipt.accepted:
            assert receipt.state == "queued", receipt.state
            assert run_status(store, (COHORT, ACTIVE_RUN)).state == "queued"
        else:
            assert receipt.reason, "a refused legacy Resume names no reason"
            assert run_status(store, (COHORT, ACTIVE_RUN)).state != "running"

        resolved = resolve_run_config(
            edge_cfg(),
            CohortRef(cohort_id=COHORT, consent_class="synthetic"))
        fresh_run = Orchestrator(store).create_run(COHORT, version, resolved)
        fresh_status = run_status(store, (COHORT, fresh_run))
        assert run_command(store, (COHORT, fresh_run), "start",
                           expected_revision=fresh_status.revision, wake=False).accepted
        manifest = Orchestrator(store).run_manifest(fresh_run)
        assert manifest is not None
        assert manifest.kind == "frozen", manifest.kind
        assert manifest.blank_policy.startswith("blank-evidence/"), manifest.blank_policy
    finally:
        _close(store)
