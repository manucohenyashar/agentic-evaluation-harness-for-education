"""`TC-LIVE-REQ-07` — `M-PIPE → M-GRADE`: durable readiness supplies the correct revision.

Test plan §4.8.1.5 (real `Requires` pairs), issue #981 (TS-183). Traces to
`FR-GRADE-23`/`FR-GRADE-24`; relied-on clauses `CT-GRADE-23`, `CT-GRADE-24`; rung 2–3, P0.

The pair: the pipeline freezes while the grade revision is pending, finishes a run whose
expected records include one confirmed blank and one incomplete paper, and commits a durable
readiness revision. The revision a consumer reads after readiness must keep the blank's true
zero apart from the missing mark:

* the confirmed-blank paper is **complete** at an actual `0` (every criterion
  `No answer — 0`), never an incomplete paper with no figure;
* the paper with a missing required input is **incomplete** with no school-facing total or
  grade, its partial figure available only as a labelled subtotal;
* the readiness token is durable and identical on a second projection.

**Disclosed stand-in.** `criterion_score` is M-AGG's and M-DET's table to write. The blank
row is written in exactly the typed-zero shape `aeh.det.ledger._score_row` writes
(`score_kind='confirmed_blank'`, NULL band, 0 points, final/automatic); the ordinary row is
written through the same disclosed `M-AGG` stand-in the existing grade suites use. The run's
judged units are marked done directly so the pipeline starts from a drained ledger — this
case owns finishing, not scoring. The run itself, its manifest pin, the finishing
checkpoint, the readiness commit and the results revision are the real production modules.

**Written-ahead state.** The issue body says "Written ahead of implementation: yes", but the
surface this case needs — the managed finishing checkpoint and `commit_results_ready` — is
shipped on `main`, and the grade distinction landed with #991. The case is therefore green and
unmarked; a `writtenahead` marker keyed on a landed surface would sit a P0 case outside the
gate forever.

Isolation: rung 2–3 — real Tier C/P store, real package version, real supervisor and driver,
real grading service; the model boundary is never reached (no provider call is made by this
run).
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest

from aeh.conf import CohortRef, resolve_run_config
from aeh.grade import (
    CRITERION_NO_ANSWER,
    NO_ANSWER_TEXT,
    RESULT_COMPLETE,
    RESULT_INCOMPLETE,
    open_grade,
)
from aeh.orch import Orchestrator, RunKey
from aeh.prov import RecordedFixtureProvider
from aeh.pipeline import (
    DriveSpec,
    RunSupervisor,
    run_command,
    run_status,
    thread_launcher,
)
from aeh.pipeline.driver import run_to_completion
from aeh.store import open_store
from tests.support.conf_builders import EDGE_JUDGE, edge_cfg
from tests.support.orch_run import ORCH_COHORT_ID, seed_documents, seed_run

pytestmark = pytest.mark.integration

_WAIT_S = 60
_CRITERIA = (
    {"criterion_id": "C1", "kind": "open", "scoring_model": "atomic"},
    {"criterion_id": "C2", "kind": "open", "scoring_model": "atomic"},
)
_BLANK = "S-BLANK"
_MISSING = "S-MISSING"


def _write_confirmed_blank(cohort: Any, run_id: str, submission_id: str,
                           criterion_id: str) -> None:
    """One confirmed blank's typed zero (FR-DET-12, CT-DET-16): no band, 0 points, final,
    automatic, naming the fact that authorised it. The shape the nonresponse writer
    (`aeh.det.ledger`) writes; the table's CHECKs enforce it here too."""
    import json

    with cohort.transaction() as tx:
        tx.execute(
            "INSERT OR REPLACE INTO criterion_score "
            "(run_id, submission_id, criterion_id, band, points, routing, state, "
            "score_kind, source_fact_ids) "
            "VALUES (:r, :s, :c, NULL, 0, 'auto', 'final', 'confirmed_blank', :f)",
            r=run_id, s=submission_id, c=criterion_id,
            f=json.dumps([f"fact-{submission_id}-{criterion_id}"]),
        )


def _write_scored(cohort: Any, run_id: str, submission_id: str, criterion_id: str,
                  points: float) -> None:
    """One ordinary scored row, through the disclosed M-AGG stand-in's exact shape."""
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT OR REPLACE INTO criterion_score "
            "(run_id, submission_id, criterion_id, band, points, routing, state) "
            "VALUES (:r, :s, :c, 'B1', :p, 'auto', 'final')",
            r=run_id, s=submission_id, c=criterion_id, p=points,
        )


def _student(revision: Any, submission_id: str) -> Any:
    matches = [s for s in revision.students if s.submission_id == submission_id]
    assert len(matches) == 1, (
        f"expected exactly one result for {submission_id!r}, got {len(matches)} — every "
        "expected paper must keep a result (CT-GRADE-24)")
    return matches[0]


@pytest.fixture
def store_at(tmp_path: Path):
    """A real store over a fresh data directory, closed even when an assertion fails."""
    data_dir = tmp_path / "data"
    for sub in ("packages", "cohorts", "blobs"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    store = open_store(data_dir)
    try:
        yield store, data_dir
    finally:
        store.close()


def test_tc_live_req_07_readiness_supplies_true_zero_and_null(
        tmp_path: Path, monkeypatch: Any, store_at: Any) -> None:
    """`TC-LIVE-REQ-07` (CT-GRADE-23/24, rung 2–3): freeze at `preparing_results`, then finish.

    Red if readiness is committed before the grade revision exists, if the confirmed blank
    is reported as missing (or its zero is lost), or if the incomplete paper exposes a
    school-facing total/grade.
    """
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    store, data_dir = store_at
    resolved = resolve_run_config(
        edge_cfg(panel=(EDGE_JUDGE,), **{"HARNESS_DECISION_ENGINE": "off"}),
        CohortRef(cohort_id=ORCH_COHORT_ID, consent_class="synthetic"),
    )
    orchestrator, run_id, _version = seed_run(
        store, submissions=(_BLANK, _MISSING), criteria=_CRITERIA, cfg=resolved)
    cohort = store.cohort(ORCH_COHORT_ID)
    _write_confirmed_blank(cohort, run_id, _BLANK, "C1")
    _write_confirmed_blank(cohort, run_id, _BLANK, "C2")
    _write_scored(cohort, run_id, _MISSING, "C1", 3.0)
    # C2 on the second paper is absent on purpose: a missing required input.
    #
    # The run's judged work is seeded as already done: this case is the finishing pair
    # (M-PIPE -> M-GRADE), so the pipeline must start from a drained ledger. The document
    # rows are what the assembly hooks resolve transcripts from; without them the aggregate
    # hook pauses the run for a reason that is not this case's subject.
    seed_documents(store, (_BLANK, _MISSING))
    # Pin the manifest before any unit exists, as a real Start does; the judged units are
    # then seeded as already done so the pipeline starts from a drained ledger.
    from aeh.orch.run_manifest import freeze_manifest

    with cohort.transaction() as tx:
        frozen_manifest = freeze_manifest(tx.execute, run_id,
                                          "2026-12-04T00:00:00+00:00")
    assert frozen_manifest.kind == "frozen", frozen_manifest.kind
    Orchestrator(store).enumerate_units(run_id)
    with cohort.transaction() as tx:
        tx.execute("UPDATE work_unit SET status = 'done' WHERE run_id = :r", r=run_id)
        # This case owns finishing, not scoring. Its score units stand in for a judge pass
        # that produced no verdict (the scores below are seeded through the disclosed
        # stand-in), so they are QUARANTINED, not done: a done score unit with no verdict is
        # the inconsistency the aggregate hook refuses rather than inventing a zero for.
        tx.execute(
            "UPDATE work_unit SET status = 'quarantined' "
            "WHERE run_id = :r AND stage = 'score'", r=run_id)

    key = RunKey(ORCH_COHORT_ID, run_id)
    status = run_status(store, key)
    receipt = run_command(store, key, "start", expected_revision=status.revision,
                          wake=False)
    assert receipt.accepted, receipt

    entered, release = threading.Event(), threading.Event()

    def drive(store_: Any, run_id_: str, *, provider: Any, run_config: Any,
              finishing_step: Any, **kwargs: Any) -> Any:
        def frozen_step(step: str) -> Any:
            if step == "preparing_results":
                entered.set()
                assert release.wait(_WAIT_S), "the finishing freeze was never released"
            return finishing_step(step)

        return run_to_completion(store_, run_id_, provider=provider,
                                 run_config=run_config, finishing_step=frozen_step,
                                 **kwargs)
    supervisor = RunSupervisor(data_dir, launcher=thread_launcher)
    recordings = tmp_path / "recordings"
    recordings.mkdir()
    provider = RecordedFixtureProvider(fixture_dir=recordings)
    supervisor.register(key, DriveSpec(run_config=resolved, provider=provider, drive=drive))
    report = supervisor.reconcile_once()
    assert run_id in report.launched, report
    worker = supervisor.worker(key)
    try:
        assert entered.wait(_WAIT_S), (f"the run never reached the finishing checkpoint: "
                                       f"{run_status(store, key)}")
        # The grade revision is pending: scoring has drained, but nothing is ready yet.
        frozen = run_status(store, key)
        assert frozen.state == "finishing", (frozen.state, frozen.reason_text)
        assert frozen.checkpoint == "scoring_drained", frozen.checkpoint
        assert frozen.result_revision is None, (
            "a results revision was readable before the grade revision was durable")
    finally:
        release.set()
        worker.join(_WAIT_S)

    ready = run_status(store, key)
    assert ready.state == "results_ready", (ready.state, ready.reason_text)
    assert ready.result_revision, "a ready run carries no readable results revision"
    assert run_status(store, key).result_revision == ready.result_revision, (
        "the readiness revision is not durable/readable on a second projection")

    manifest = Orchestrator(store).run_manifest(run_id)
    assert manifest is not None
    revision = open_grade(store).results_revision(run_id, manifest)

    blank = _student(revision, _BLANK)
    assert blank.status == RESULT_COMPLETE, (
        f"the confirmed-blank paper reads {blank.status!r}; a typed zero is complete "
        "coverage, so the paper must be complete (CT-GRADE-23)")
    assert blank.total == 0.0, (
        f"the confirmed-blank paper's total is {blank.total!r}, expected an actual 0.0 "
        "(FR-GRADE-23)")
    assert blank.subtotal is None and blank.missing == (), (
        "a complete paper has no partial subtotal and no missing input (CT-GRADE-24)")
    assert set(blank.no_answer) == {"C1", "C2"}, blank.no_answer
    for criterion in blank.criteria:
        assert criterion.status == CRITERION_NO_ANSWER, criterion
        assert criterion.points == 0.0, criterion
        assert criterion.text == NO_ANSWER_TEXT, criterion

    incomplete = _student(revision, _MISSING)
    assert incomplete.status == RESULT_INCOMPLETE, (
        f"the paper with a missing required input reads {incomplete.status!r}, expected "
        "incomplete (FR-GRADE-24)")
    assert incomplete.total is None and incomplete.grade is None, (
        f"an incomplete paper exposes total={incomplete.total!r} grade="
        f"{incomplete.grade!r}; a missing required input yields no school-facing total or "
        "grade (CT-GRADE-24)")
    assert incomplete.missing == ("C2",), incomplete.missing
    assert incomplete.subtotal == 3.0, (
        f"the partial subtotal is {incomplete.subtotal!r}, expected the arrived input's 3.0 "
        "labelled as partial")
    assert incomplete.reason == "missing_input", incomplete.reason
