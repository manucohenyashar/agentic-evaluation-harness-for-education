"""Shared worlds and seams for the `TS-182` live-amendment recovery cases (#980).

`TC-LIVE-PIPE-01/02/03` all stand on the same composed F-DEV-PIPE world: a real store, the
recorded model boundary, the shipped supervisor, and a run pinned through the shared headless
command door. These helpers keep that setup in one place so the three cases differ only in the
behaviour they assert.

Nothing here writes a production row except where the case must stage a fixture the corpus does
not carry (a confirmed-blank fact), and each such write is disclosed at its call site.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aeh.ingest import INGEST_STATEMENTS
from aeh.ingest.answer_facts import blank_rule_version, source_digest
from aeh.orch import Orchestrator
from aeh.pipeline import (
    DriveSpec,
    RunSupervisor,
    frozen_drive_spec,
    inline_launcher,
    run_command,
    run_status,
)
from aeh.pipeline.runtime import _open_store
from tests.support.pipe_world import corpus_refs, recordings_dir, replay_world

WAIT_S = 120


# --- the world ----------------------------------------------------------------------------------


def replay_unbuilt_world(root: Path, monkeypatch: Any) -> Any:
    """A replay-only F-DEV-PIPE world, constructed but with no run yet.

    The process profile is cleared so a box that exports one does not turn a drive into a
    `backend_profile_changed` setup error; `HARNESS_FIXTURE_DIR` names the committed recordings,
    so a recovered driver's provider is the recorded one and opens no connection.
    """
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    monkeypatch.setenv("HARNESS_PIPE_MAX_PASSES", "300")
    monkeypatch.setenv("HARNESS_FIXTURE_DIR", str(recordings_dir()))
    return replay_world(root / "data", monkeypatch=monkeypatch)


def replay_run_world(root: Path, monkeypatch: Any) -> Any:
    """A replay-only F-DEV-PIPE world with its run built and units enumerated."""
    world = replay_unbuilt_world(root, monkeypatch)
    world.build_run()
    return world


def run_key(world: Any) -> tuple[str, str]:
    return world.cohort_id, world.run_id


def status_on_disk(data_dir: Path, key: tuple[str, str]) -> Any:
    store = _open_store(str(data_dir))
    try:
        return run_status(store, key)
    finally:
        store.close()


def start_without_wake(world: Any) -> Any:
    """Persist a Start through the shared door with the wake suppressed: the durable intent a
    process restart must recover, with no browser and no live supervisor answering."""
    status = run_status(world.store, run_key(world))
    receipt = run_command(world.store, run_key(world), "start",
                          expected_revision=status.revision, wake=False)
    assert receipt.accepted, receipt
    assert receipt.state == "queued", receipt.state
    return receipt


# --- the recovered driver -----------------------------------------------------------------------


def recovery_spec_for(store: Any, run_key_value: Any, config: Any) -> DriveSpec:
    """Rebuild a queued run's drive spec from its frozen row, then add the replay corpus's
    declared model identities.

    `frozen_drive_spec` is the production recovery door and is exercised as it ships. The
    corpus refs fill the design gap `run_to_completion` documents (`RunConfig` carries no
    extractor/second-family/synthesizer field), which a recording needs to key its replies; they
    are the test corpus's declaration, not a substitute for the frozen configuration.
    """
    spec = frozen_drive_spec(store, run_key_value, config)
    keywords = dict(spec.drive_keywords)
    for role, ref in corpus_refs().items():
        keywords.setdefault(role, ref)
    if not keywords.get("judge_refs"):
        keywords["judge_refs"] = corpus_refs()["judge_refs"]
    return DriveSpec(run_config=spec.run_config, provider=spec.provider,
                     drive_keywords=keywords, after=spec.after)


def fresh_supervisor(data_dir: Path, *, launcher: Any = inline_launcher,
                     seen: list[Any] | None = None) -> RunSupervisor:
    def spec_for(store: Any, run_key_value: Any, config: Any) -> DriveSpec:
        spec = recovery_spec_for(store, run_key_value, config)
        if seen is not None:
            seen.append(spec)
        return spec

    return RunSupervisor(data_dir, launcher=launcher, spec_for=spec_for)


# --- blank fixtures -----------------------------------------------------------------------------


def build_run_without_enumeration(world: Any) -> None:
    """Create the run and stage its extraction spans, but do not enumerate.

    A manifest pins on the first command, and a run whose units already exist pins as `legacy`
    (no blank policy), which would make the nonresponse path unreachable.
    """
    from aeh.conf import CohortRef, resolve_run_config

    from tests.support.conf_builders import edge_cfg

    world.orchestrator = Orchestrator(world.store, provider=world.provider)
    resolved = resolve_run_config(
        edge_cfg(panel=world.panel_refs, **world._run_cfg_overrides()),
        CohortRef(cohort_id=world.cohort_id, consent_class="synthetic"),
    )
    world.resolved = resolved
    world.run_id = world.orchestrator.create_run(
        world.cohort_id, world.version, resolved, run_id=world.run_id)
    world._stage_spans()


def seed_confirmed_blank(world: Any, submission_id: str, question_id: str = "Q1") -> str:
    """Record one confirmed-blank fact for `question_id` on the paper's head document, under
    the rule version the run will pin, and make the paper admitted.

    The F-DEV-PIPE corpus is a written paper, not the B-form blank fixture, so the case stages
    the fact the intake would have recorded. Deleting the real ingest's fact is permitted by the
    schema (NFR-INGEST-09 leaves deletion open); the inserted fact carries the pinned
    `blank_rule_version()` so the run's manifest can qualify it.
    """
    head = world.handle.query(
        "SELECT (SELECT d.document_id FROM document d "
        "WHERE d.submission_id = s.submission_id "
        "ORDER BY d.created_at DESC, d.document_id DESC LIMIT 1) AS head_document_id "
        "FROM submission s WHERE s.submission_id = :s", s=submission_id,
    )[0]["head_document_id"]
    document = world.handle.query(INGEST_STATEMENTS["select_document"],
                                  document_id=head)[0]
    fact_id = f"fact-{submission_id}-{question_id}"
    with world.handle.transaction() as tx:
        tx.execute(
            "UPDATE submission SET ingest_status = 'ok', quarantined = 0, "
            "v3_identity = 'pass' WHERE submission_id = :s", s=submission_id)
        tx.execute(
            "DELETE FROM answer_fact WHERE submission_id = :s AND document_id = :d "
            "AND package_version_id = :v AND question_id = :q",
            s=submission_id, d=head, v=world.version, q=question_id)
        tx.execute(
            "INSERT INTO answer_fact (fact_id, document_id, submission_id, "
            "package_version_id, question_id, subpart, position, state, reason, "
            "source_digest, region_ids, areas, form_document_id, evidence_rule_version, "
            "thresholds, recorded_at) VALUES (:f, :d, :s, :v, :q, NULL, 0, "
            "'confirmed_blank', NULL, :digest, '[]', '[]', NULL, :rule, '{}', "
            "'2026-01-01T00:00:00Z')",
            f=fact_id, d=head, s=submission_id, v=world.version, q=question_id,
            digest=source_digest(document), rule=blank_rule_version())
    return fact_id
