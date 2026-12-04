"""`TC-LIVE-ORCH-C-39` — `CT-ORCH-39` (data): the frozen manifest distinguishes expected
coverage from admitted execution, and a confirmed blank leaf becomes nonresponse work only.

Oracle (§4.8.1.3, row C-39): pin a run over recipe B — one admitted paper with a confirmed
blank leaf, one parked paper, and an unrelated paper added *after* the pin. The manifest's
expected membership (both pinned papers) differs from its admitted membership (the blank
paper only); the exact planned unit types are a single `nonresponse` unit for the blank leaf
and nothing else. A parked paper re-read as admitted after the pin still gets no work: the
planner reads the frozen manifest, never the cohort as it stands.

**Red if the planner rereads the cohort** (the unrelated paper would be enumerated) **or
enqueues a judge for the blank** (extract/score units would compete with the nonresponse
unit). The blank fact is recorded under the *threshold-qualified* rule version the manifest
pins, so a planner matching the bare rule would not qualify it.

Rung 2: real `Orchestrator`, real cohort SQLite, real `M-INGEST` answer-fact evidence seeded
in the shipped table shape (the `tests/support/det_vocabulary` precedent). The blank rule is
a seam-3 knob, pinned on for this case.
"""

from __future__ import annotations

import pytest

from aeh.ingest.answer_facts import blank_rule_version
from aeh.store import open_store
from tests.contract.orch._live_orch import build, rows
from tests.support.det_vocabulary import seed_confirmed_blank
from tests.support.orch_run import ORCH_COHORT_ID, seed_documents

pytestmark = [pytest.mark.contract]

_BLANK = "S-blank"
_PARKED = "S-parked"
_LATE = "S-late"


def _add_submission(store, submission_id: str) -> None:
    with store.cohort(ORCH_COHORT_ID).transaction() as tx:
        tx.execute(
            "INSERT INTO submission (submission_id, cohort_id, student_ref) "
            "VALUES (:s, :c, :r)",
            s=submission_id, c=ORCH_COHORT_ID, r=f"ref-{submission_id}")


def _set_status(store, submission_id: str, status: str) -> None:
    with store.cohort(ORCH_COHORT_ID).transaction() as tx:
        tx.execute("UPDATE submission SET ingest_status = :st WHERE submission_id = :s",
                   st=status, s=submission_id)


def test_tc_live_orch_c39_manifest_separates_expected_from_admitted_and_plans_nonresponse(
    tmp_data_dir, monkeypatch,
):
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    rule = blank_rule_version()
    assert rule, "fixture: the blank rule did not resolve to a pinned version"

    store = open_store(tmp_data_dir)
    try:
        orch, key, version = build(
            store,
            submissions=(_BLANK, _PARKED),
            criteria=({"criterion_id": "C1", "question_id": "Q1", "kind": "open",
                       "scoring_model": "atomic"},),
            run_id="run-live-c39")
        seed_documents(store, (_BLANK, _PARKED))
        fact_id = seed_confirmed_blank(
            store, ORCH_COHORT_ID, _BLANK, "Q1", version, rule_version=rule)
        _set_status(store, _PARKED, "unreadable")

        # The first command pins the manifest (FR-ORCH-52) in the same transaction.
        assert orch.command(key, "start", "c39-start", 0).accepted
        manifest = orch.run_manifest(key.run_id)
        assert manifest is not None, "the pinned run has no frozen manifest"
        assert (manifest.kind, manifest.blank_policy) == ("frozen", rule), manifest
        assert manifest.expected == (_BLANK, _PARKED), manifest.expected
        assert manifest.admitted == (_BLANK,), manifest.admitted
        assert manifest.member(_PARKED).admitted is False
        assert manifest.member(_PARKED).hold_reason == "ingest_unreadable"
        assert manifest.member(_PARKED).source_revision == f"doc-{_PARKED}", (
            "the parked paper's pinned source revision was not recorded")
        blank = manifest.member(_BLANK)
        assert blank.blank_facts == (("Q1", fact_id),), blank.blank_facts
        assert blank.source_revision == f"doc-{_BLANK}", blank.source_revision

        # A paper added after the pin is not in the run at all.
        _add_submission(store, _LATE)
        assert manifest.member(_LATE) is None

        lease = orch.acquire_driver(key, "driver-c39")
        with orch.driving(lease):
            report = orch.enumerate_units(key.run_id)
        units = rows(store, "SELECT submission_id, stage, criterion_id FROM work_unit "
                            "WHERE run_id = :r", r=key.run_id)
        planned = {(u["submission_id"], u["stage"], u["criterion_id"]) for u in units}
        assert planned == {(_BLANK, "nonresponse", "C1")}, (
            f"planned units are {sorted(planned)}: the blank leaf must be nonresponse work only, "
            "the parked and late papers no work at all (CT-ORCH-39)")
        assert {u["stage"] for u in units} == {"nonresponse"}, (
            "an extract or judge unit was planned for the confirmed blank leaf")
        assert report.gates["nonresponse"].startswith("1 nonresponse unit"), report.gates

        # Re-read the parked paper as admitted after the pin: the frozen manifest still keeps
        # it out of judged work, and no competing unit appears.
        _set_status(store, _PARKED, "ok")
        with orch.driving(lease):
            orch.enumerate_units(key.run_id)
        after = rows(store, "SELECT submission_id, stage, criterion_id FROM work_unit "
                            "WHERE run_id = :r", r=key.run_id)
        assert {(u["submission_id"], u["stage"], u["criterion_id"]) for u in after} == planned, (
            "re-reading a parked paper after the pin changed the run's planned work: the "
            "planner reread the cohort instead of the frozen manifest (CT-ORCH-39)")
        assert not any(u["submission_id"] == _PARKED for u in after), (
            "a paper parked at the pin was enumerated after it was re-read")
        assert not any(u["submission_id"] == _LATE for u in after), (
            "a paper added after the pin was enumerated into the run")
    finally:
        store.close()
