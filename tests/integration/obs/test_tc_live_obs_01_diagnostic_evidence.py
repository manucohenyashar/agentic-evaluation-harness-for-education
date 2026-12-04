"""`TC-LIVE-OBS-01` (#985, TS-187) — diagnostic evidence: blocked dispatch, expired owner, a
stale token, a rejected command and a layout fallback.

Test plan §4.8.1.6: *"Trigger blocked dispatch, expired owner, stale token, rejected command and
layout fallback. Status/reason/available actions match persisted run and preview; emitted
diagnostic events contain phase/age/failure category but no sentinel answer or credential;
terminal elapsed time does not tick."* Rung 2–3, P1.

**The boundary.** M-ORCH's own projection (`run_status`) is the authoritative state, reason and
available-actions surface; `Orchestrator.command` is the one command door the console and CLI
share, so a rejected command is asserted there. The layout fallback is M-AUTHOR's `inspect_source`
refusal (`reason_code` + `next_step`), the same typed preview the console serves. The emitted
diagnostics are the shipped logger records (`aeh.orch.run_control`, `aeh.pipeline.supervisor`):
the case captures them and asserts the failure category and phase are present while a sentinel
answer and a credential are not.

**Not here.** The console *rendering* of these states (Jobs/Monitor controls) is #1001/#1007's
subject, exercised by `TC-LIVE-E2E-02`'s Monitor arm; this case asserts the evidence the
surfaces project from, which is shipped and green. Terminal elapsed time is read from
`RunStatus.elapsed_seconds`, which freezes on `ended_at`.

**Markers.** `integration` (real store and real modules); not written ahead.
"""

from __future__ import annotations

import logging

import pytest

from aeh.author import inspect_source
from aeh.orch import Orchestrator, StaleAttemptError, run_control_intervals
from aeh.pipeline import (
    DriveSpec,
    RunSupervisor,
    WorkerBlocked,
    run_command,
    run_status,
    thread_launcher,
)
from aeh.store import open_store
from tests.support.clock import FrozenClock
from tests.support.live_release_journeys import (
    REFUSING_PROVIDER,
    run_key,
    seed_queued_run,
    wait_until,
)

pytestmark = [pytest.mark.integration]

SECRET = "sk-or-obs01-never-logged-4c1d"
SENTINEL = "SENTINEL-ANSWER-DO-NOT-LOG"


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def _text(records: list[logging.LogRecord]) -> str:
    return "\n".join(record.getMessage() for record in records)


def test_tc_live_obs_01_diagnostic_evidence_and_no_secret(tmp_data_dir, monkeypatch) -> None:
    """`TC-LIVE-OBS-01`: every triggered state is named with its actions, diagnostics carry
    the failure category but no sentinel or credential, and a terminal run's clock is frozen."""
    monkeypatch.setenv("OPENROUTER_API_KEY", SECRET)
    monkeypatch.setenv("HARNESS_TS187_SENTINEL", SENTINEL)
    store = open_store(tmp_data_dir)
    try:
        # --- blocked dispatch: a queued run no worker can take ---------------------------
        blocked_world = seed_queued_run(store, cohort_id="c-obs-blocked",
                                        run_id="r-obs-blocked",
                                        package_id="pkg-obs-blocked")
        blocked_key = run_key(blocked_world)
        receipt = run_command(store, blocked_key, "start",
                              expected_revision=run_status(store, blocked_key).revision,
                              wake=False)
        assert receipt.accepted, receipt

        def cannot_drive(*_args, **_kwargs):
            raise WorkerBlocked("worker_unavailable")

        supervisor = RunSupervisor(tmp_data_dir, launcher=thread_launcher,
                                   spec_for=cannot_drive)
        supervisor.reconcile_once()
        blocked = run_status(store, blocked_key)
        assert (blocked.state, blocked.reason) == ("blocked", "worker_unavailable"), blocked
        assert blocked.reason_text, blocked
        assert {"resume", "stop", "cancel"} <= set(blocked.available_actions), blocked

        # --- expired owner: the projection names the expiry, the token is stale -----------
        clock = FrozenClock()
        expired_world = seed_queued_run(store, cohort_id="c-obs-expired",
                                        run_id="r-obs-expired",
                                        package_id="pkg-obs-expired")
        expired_key = run_key(expired_world)
        receipt = run_command(store, expired_key, "start",
                              expected_revision=run_status(store, expired_key,
                                                           clock=clock).revision,
                              wake=False, clock=clock)
        assert receipt.accepted, receipt
        orch = Orchestrator(store, clock=clock)
        lease = orch.acquire_driver(expired_key, "obs-owner")
        clock.advance(run_control_intervals().ttl_s + 1.0)
        expired = run_status(store, expired_key, clock=clock)
        assert (expired.state, expired.reason) == ("interrupted", "owner_expired"), expired
        assert {"resume", "stop", "cancel"} <= set(expired.available_actions), expired
        assert expired.phase and expired.elapsed_seconds is not None, expired
        with pytest.raises(StaleAttemptError):
            orch.heartbeat_driver(lease)
        assert run_status(store, expired_key, clock=clock).state == "interrupted"

        # --- rejected command: an illegal action changes nothing --------------------------
        queued_world = seed_queued_run(store, cohort_id="c-obs-rejected",
                                       run_id="r-obs-rejected",
                                       package_id="pkg-obs-rejected")
        queued_key = run_key(queued_world)
        before = run_status(store, queued_key)
        rejected = run_command(store, queued_key, "resume",
                               expected_revision=before.revision, wake=False)
        assert not rejected.accepted, rejected
        after = run_status(store, queued_key)
        assert (after.state, after.revision) == (before.state, before.revision), after

        # --- layout fallback: a refused preview names the reason and the next step --------
        refused = inspect_source(b"not a PDF at all", ".pdf")
        assert refused.disposition == "refused", refused
        assert refused.reason_code and refused.next_step, refused
        assert not refused.blocks, refused

        # --- diagnostics: phase + failure category, no sentinel and no credential --------
        capture = _Capture()
        for name in ("aeh.orch.run_control", "aeh.pipeline.supervisor"):
            logger = logging.getLogger(name)
            logger.addHandler(capture)
            logger.setLevel(logging.DEBUG)
        try:
            with pytest.raises(StaleAttemptError):
                orch.heartbeat_driver(lease)
        finally:
            for name in ("aeh.orch.run_control", "aeh.pipeline.supervisor"):
                logging.getLogger(name).removeHandler(capture)
        text = _text(capture.records)
        assert "reason=" in text and "phase=" in text, (
            f"TC-LIVE-OBS-01: the refusal emitted no phase/failure category: {text!r}")
        assert "run_is_" in text or "owner_expired" in text or "stale" in text, (
            f"TC-LIVE-OBS-01: the refusal named no failure category: {text!r}")
        assert SENTINEL not in text, "TC-LIVE-OBS-01: a sentinel answer reached the diagnostics"
        assert SECRET not in text, "TC-LIVE-OBS-01: a credential reached the diagnostics"

        # --- terminal elapsed time does not tick ------------------------------------------
        from datetime import datetime, timedelta, timezone

        done_world = seed_queued_run(store, cohort_id="c-obs-done", run_id="r-obs-done",
                                     package_id="pkg-obs-done")
        done_key = run_key(done_world)
        receipt = run_command(store, done_key, "start",
                              expected_revision=run_status(store, done_key).revision,
                              wake=False)
        assert receipt.accepted, receipt
        RunSupervisor(tmp_data_dir, launcher=thread_launcher,
                      spec_for=lambda *_a, **_k: DriveSpec(
                          run_config=done_world["run_config"],
                          provider=REFUSING_PROVIDER)).reconcile_once()
        wait_until(lambda: run_status(store, done_key).state == "results_ready",
                   "the run to finish", timeout_s=120.0)
        now = datetime.now(timezone.utc)
        first = run_status(store, done_key, now=now)
        later = run_status(store, done_key, now=now + timedelta(hours=1))
        assert first.state == later.state == "results_ready"
        assert first.elapsed_seconds == later.elapsed_seconds, (first, later)
    finally:
        store.close()
