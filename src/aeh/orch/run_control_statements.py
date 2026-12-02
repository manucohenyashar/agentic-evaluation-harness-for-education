"""The SQL of run control: the lifecycle row, command receipts, attempts and transitions."""

from __future__ import annotations

from aeh.store import Statement

RUN_CONTROL_STATEMENTS: dict[str, Statement] = {
    # The whole lifecycle in one statement, so a read never mixes two commits. One run row by
    # primary key, its lifecycle row by primary key, and its ACTIVE attempts through the partial
    # index: a poll does not scan the run's units.
    "select_lifecycle": Statement(
        "SELECT r.run_id, r.cohort_id, r.status AS run_status, "
        "r.started_at AS run_started_at, r.completed_at AS run_completed_at, "
        "r.package_version_id, r.backend_profile, r.provider_config, r.run_config, "
        "l.revision, l.state, l.phase, l.reason, l.config_digest, l.generation, l.owner_id, "
        "l.owner_token, l.lease_expires_at, l.last_heartbeat_at, l.last_progress_at, l.idle_since, "
        "l.active_step, l.step_deadline_at, l.wait_condition, l.wait_deadline_at, "
        "l.pickup_deadline_at, l.drain_deadline_at, l.checkpoint, l.result_revision, "
        "l.state_entered_at, l.started_at, l.ended_at, "
        "(SELECT COUNT(*) FROM run_attempt a WHERE a.run_id = r.run_id "
        "AND a.state = 'active') AS active_attempts, "
        "(SELECT MIN(a.step_deadline_at) FROM run_attempt a WHERE a.run_id = r.run_id "
        "AND a.state = 'active') AS first_step_deadline_at, "
        "(SELECT MAX(a.step_deadline_at) FROM run_attempt a WHERE a.run_id = r.run_id "
        "AND a.state = 'active') AS last_step_deadline_at "
        "FROM run r LEFT JOIN run_lifecycle l ON l.run_id = r.run_id "
        "WHERE r.run_id = :run_id"
    ),
    # Whether a command manages the run, and whether it was deleted: one statement, so the guard
    # every run-output write passes through reads no more than it did before deletion existed.
    "select_managed": Statement(
        "SELECT (SELECT 1 FROM run_lifecycle WHERE run_id = :run_id) AS managed, "
        "(SELECT 1 FROM run_tombstone WHERE run_id = :run_id) AS deleted"
    ),
    "select_unit_run": Statement("SELECT run_id FROM work_unit WHERE work_id = :work_id"),
    # A run no command manages, with a current grade for every submission it holds work for.
    # Read only to project such a run's status; never on a managed run's poll.
    "select_ungraded_submission": Statement(
        "SELECT w.submission_id FROM work_unit w LEFT JOIN submission_grade g "
        "ON g.run_id = w.run_id AND g.submission_id = w.submission_id AND g.is_current = 1 "
        "WHERE w.run_id = :run_id AND g.submission_id IS NULL LIMIT 1"
    ),
    "select_any_grade": Statement(
        "SELECT 1 FROM submission_grade WHERE run_id = :run_id AND is_current = 1 LIMIT 1"
    ),
    "upsert_lifecycle": Statement(
        "INSERT INTO run_lifecycle (run_id, revision, state, phase, reason, config_digest, "
        "generation, owner_id, owner_token, lease_expires_at, last_heartbeat_at, "
        "last_progress_at, idle_since, active_step, step_deadline_at, wait_condition, wait_deadline_at, "
        "pickup_deadline_at, drain_deadline_at, checkpoint, result_revision, "
        "state_entered_at, started_at, ended_at) "
        "VALUES (:run_id, :revision, :state, :phase, :reason, :config_digest, :generation, "
        ":owner_id, :owner_token, :lease_expires_at, :last_heartbeat_at, :last_progress_at, :idle_since, "
        ":active_step, :step_deadline_at, :wait_condition, :wait_deadline_at, "
        ":pickup_deadline_at, :drain_deadline_at, :checkpoint, :result_revision, "
        ":state_entered_at, :started_at, :ended_at) "
        "ON CONFLICT (run_id) DO UPDATE SET revision = excluded.revision, "
        "state = excluded.state, phase = excluded.phase, reason = excluded.reason, "
        "generation = excluded.generation, owner_id = excluded.owner_id, "
        "owner_token = excluded.owner_token, lease_expires_at = excluded.lease_expires_at, "
        "last_heartbeat_at = excluded.last_heartbeat_at, "
        "last_progress_at = excluded.last_progress_at, idle_since = excluded.idle_since, "
        "active_step = excluded.active_step, "
        "step_deadline_at = excluded.step_deadline_at, "
        "wait_condition = excluded.wait_condition, "
        "wait_deadline_at = excluded.wait_deadline_at, "
        "pickup_deadline_at = excluded.pickup_deadline_at, "
        "drain_deadline_at = excluded.drain_deadline_at, checkpoint = excluded.checkpoint, "
        "result_revision = excluded.result_revision, "
        "state_entered_at = excluded.state_entered_at, started_at = excluded.started_at, "
        "ended_at = excluded.ended_at"
    ),
    "insert_transition": Statement(
        "INSERT INTO run_transition (run_id, revision, from_state, to_state, phase, reason, "
        "recorded_at) VALUES (:run_id, :revision, :from_state, :to_state, :phase, :reason, "
        ":recorded_at)"
    ),
    "select_receipt": Statement(
        "SELECT command_id, run_id, action, payload_digest, outcome, reason, state, revision, "
        "recorded_at FROM run_command WHERE command_id = :command_id"
    ),
    "insert_receipt": Statement(
        "INSERT INTO run_command (command_id, run_id, action, payload_digest, "
        "expected_revision, outcome, reason, state, revision, recorded_at) "
        "VALUES (:command_id, :run_id, :action, :payload_digest, :expected_revision, "
        ":outcome, :reason, :state, :revision, :recorded_at)"
    ),
    "insert_attempt": Statement(
        "INSERT INTO run_attempt (attempt_token, run_id, work_id, generation, stage, state, "
        "claimed_at, step_deadline_at) VALUES (:attempt_token, :run_id, :work_id, "
        ":generation, :stage, 'active', :claimed_at, :step_deadline_at)"
    ),
    "select_attempt": Statement(
        "SELECT run_id, work_id, generation, state, step_deadline_at FROM run_attempt "
        "WHERE attempt_token = :attempt_token"
    ),
    "close_attempt": Statement(
        "UPDATE run_attempt SET state = :state, ended_at = :ended_at "
        "WHERE attempt_token = :attempt_token AND state = 'active'"
    ),
    "requeue_active_units": Statement(
        "UPDATE work_unit SET status = 'pending', lease_owner = NULL, "
        "lease_expires_ticks = NULL, lease_expires_at = NULL "
        "WHERE status = 'leased' AND work_id IN (SELECT work_id FROM run_attempt "
        "WHERE run_id = :run_id AND state = 'active')"
    ),
    # Adoption only: the unscoped leases a run held before its first command.
    "requeue_leased_units": Statement(
        "UPDATE work_unit SET status = 'pending', lease_owner = NULL, "
        "lease_expires_ticks = NULL, lease_expires_at = NULL "
        "WHERE run_id = :run_id AND status = 'leased'"
    ),
    "revoke_active_attempts": Statement(
        "UPDATE run_attempt SET state = 'revoked', ended_at = :ended_at "
        "WHERE run_id = :run_id AND state = 'active'"
    ),
    # A worker's own retry of a unit it still holds: counted, and quarantined at the ceiling.
    "record_strike": Statement(
        "UPDATE work_unit SET "
        "status = CASE WHEN attempts + 1 >= :max_attempts THEN 'quarantined' "
        "ELSE status END, attempts = attempts + 1, last_error = :last_error "
        "WHERE work_id = :work_id AND status = 'leased'"
    ),
    "mirror_run_status": Statement(
        "UPDATE run SET status = :status, pause_reason = :pause_reason, "
        "completed_at = :completed_at WHERE run_id = :run_id"
    ),
    "mirror_run_acquired": Statement(
        "UPDATE run SET status = 'running', pause_reason = NULL, completed_at = NULL, "
        "started_at = COALESCE(started_at, :started_at) "
        "WHERE run_id = :run_id AND status IN ('pending', 'running', 'paused')"
    ),
    "mirror_run_pause_reason": Statement(
        "UPDATE run SET pause_reason = :pause_reason WHERE run_id = :run_id"
    ),
    "mirror_control": Statement(
        "INSERT INTO run_control (control_id, run_id, action, reason, requested_at, "
        "applied_at) VALUES (:control_id, :run_id, :action, :reason, :at, :at)"
    ),
    "apply_open_controls": Statement(
        "UPDATE run_control SET applied_at = :applied_at "
        "WHERE run_id = :run_id AND applied_at IS NULL"
    ),
}


#: The SQL of release protection and run deletion (#993, FR-ORCH-50/51).
RUN_DELETION_STATEMENTS: dict[str, Statement] = {
    "select_tombstone": Statement(
        "SELECT run_id, command_id, payload_digest, revision, actor_context, deleted_at "
        "FROM run_tombstone WHERE run_id = :run_id"
    ),
    "insert_tombstone": Statement(
        "INSERT INTO run_tombstone (run_id, command_id, payload_digest, revision, "
        "actor_context, deleted_at) VALUES (:run_id, :command_id, :payload_digest, :revision, "
        ":actor_context, :deleted_at)"
    ),
    "select_release_marker": Statement(
        "SELECT 1 FROM run_release WHERE run_id = :run_id AND artifact = :artifact "
        "AND result_revision = :result_revision"
    ),
    "insert_release_marker": Statement(
        "INSERT OR IGNORE INTO run_release (run_id, artifact, result_revision, kind, "
        "recorded_at) VALUES (:run_id, :artifact, :result_revision, :kind, :recorded_at)"
    ),
    # Every way a run's results are protected from its deletion, read at once and each by an
    # index on the run: a recorded release, a finalized or amended grade, a blind sample (the
    # teacher's validation marks and their promotion), and any grade at all, which protects a
    # run no command manages (its delivery history is unknown).
    "select_protection": Statement(
        "SELECT (SELECT kind FROM run_release WHERE run_id = :run_id LIMIT 1) AS released, "
        "(SELECT 1 FROM submission_grade WHERE run_id = :run_id "
        "AND (state = 'final' OR finalized_at IS NOT NULL) LIMIT 1) AS finalized, "
        "(SELECT 1 FROM submission_grade WHERE run_id = :run_id "
        "AND amendments <> '[]' LIMIT 1) AS amended, "
        "(SELECT 1 FROM blind_draw WHERE run_id = :run_id LIMIT 1) AS blind_sample, "
        "(SELECT 1 FROM submission_grade WHERE run_id = :run_id LIMIT 1) AS graded"
    ),
    # Adoption: a run's grades from before its first command have no delivery record.
    "mark_legacy_release": Statement(
        "INSERT OR IGNORE INTO run_release (run_id, artifact, result_revision, kind, "
        "recorded_at) SELECT :run_id, 'grades', '', 'legacy', :recorded_at "
        "WHERE EXISTS (SELECT 1 FROM submission_grade WHERE run_id = :run_id)"
    ),
    # The rows the statement just before it changed, for the deletion's content-free counts.
    "select_changes": Statement("SELECT changes() AS n"),
    # A run no command manages may still be leased out by an unscoped worker.
    "select_leased_unit": Statement(
        "SELECT 1 FROM work_unit WHERE run_id = :run_id AND status = 'leased' LIMIT 1"
    ),
    # Every cohort table that holds run-scoped rows, by its run or unit column. A deletion
    # refuses to run when this names a table it does not know (a later migration's), rather
    # than leave that table's rows behind or abort on a foreign key.
    "select_run_scoped_tables": Statement(
        "SELECT DISTINCT m.name AS name FROM sqlite_master m, pragma_table_info(m.name) p "
        "WHERE m.type = 'table' AND p.name IN ('run_id', 'work_id')"
    ),
    # The disposable run-owned rows, children before parents. Nothing here is keyed by a paper,
    # a document, a roster entry or a package: those outlive every run.
    "delete_run_evidence": Statement(
        "DELETE FROM evidence WHERE work_id IN "
        "(SELECT work_id FROM work_unit WHERE run_id = :run_id)"
    ),
    "delete_run_verdict": Statement(
        "DELETE FROM verdict WHERE work_id IN "
        "(SELECT work_id FROM work_unit WHERE run_id = :run_id)"
    ),
    "delete_run_decision_prescreen": Statement(
        "DELETE FROM decision_prescreen WHERE run_id = :run_id"),
    "delete_run_criterion_score": Statement(
        "DELETE FROM criterion_score WHERE run_id = :run_id"),
    "delete_run_submission_grade": Statement(
        "DELETE FROM submission_grade WHERE run_id = :run_id"),
    "delete_run_narrative": Statement("DELETE FROM narrative WHERE run_id = :run_id"),
    "delete_run_review_queue": Statement("DELETE FROM review_queue WHERE run_id = :run_id"),
    "delete_run_cell_phase": Statement("DELETE FROM cell_phase WHERE run_id = :run_id"),
    "delete_run_escalation_request": Statement(
        "DELETE FROM escalation_request WHERE run_id = :run_id"),
    "delete_run_circuit_breaker": Statement(
        "DELETE FROM circuit_breaker WHERE run_id = :run_id"),
    "delete_run_run_control": Statement("DELETE FROM run_control WHERE run_id = :run_id"),
    "delete_run_blind_draft": Statement("DELETE FROM blind_draft WHERE run_id = :run_id"),
    "delete_run_blind_draw_seat": Statement(
        "DELETE FROM blind_draw_seat WHERE run_id = :run_id"),
    "delete_run_blind_draw": Statement("DELETE FROM blind_draw WHERE run_id = :run_id"),
    "delete_run_run_attempt": Statement("DELETE FROM run_attempt WHERE run_id = :run_id"),
    "delete_run_run_command": Statement("DELETE FROM run_command WHERE run_id = :run_id"),
    "delete_run_run_transition": Statement(
        "DELETE FROM run_transition WHERE run_id = :run_id"),
    "delete_run_run_lifecycle": Statement(
        "DELETE FROM run_lifecycle WHERE run_id = :run_id"),
    "delete_run_run_release": Statement("DELETE FROM run_release WHERE run_id = :run_id"),
    "delete_run_work_unit": Statement("DELETE FROM work_unit WHERE run_id = :run_id"),
    "delete_run_run": Statement("DELETE FROM run WHERE run_id = :run_id"),
}
