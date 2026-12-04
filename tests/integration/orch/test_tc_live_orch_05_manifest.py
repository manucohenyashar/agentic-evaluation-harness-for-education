"""`TC-LIVE-ORCH-05` — the frozen manifest: expected vs admitted, nonresponse planning, and
the source/package/blank-policy pin a Resume cannot substitute.

Test plan §4.8.1.3 (`TC-LIVE-ORCH-05`, `FR-ORCH-52`, rung 2–3, P0). Issue #979.

**What is asserted.**

* **Expected and admitted are distinct.** The manifest pins every paper the class held at the
  pin; only intake-admitted papers are executed. A parked paper stays expected with a
  content-free hold reason and its pinned source revision; an unrelated paper added after the
  pin is not in the run at all.
* **Only the eligible scoped leaf gets nonresponse work.** The confirmed blank's question is
  planned as a `nonresponse` unit and nothing else; the ordinary judged paper gets
  extract/score work; no parked or unrelated paper gets any unit.
* **Resume cannot substitute the source, package or blank-rule version.** A *successful*
  Resume, made with the blank rule turned off, leaves the manifest and the planned work
  untouched. Replacing the blank paper's source after the pin then makes Resume refuse
  `pinned_source_changed`; the frozen manifest is byte-for-byte the one pinned before the
  attempt, still naming the original package version, source revision/digest and blank-policy
  version, and the planned nonresponse unit is unchanged.

**Not written ahead.** The manifest and its planner landed with #992 (`freeze_manifest`,
`replay_hold`, `run_manifest`, the nonresponse unit), so these arms are expected green and
carry no `writtenahead` marker. Rung 2: the real `Orchestrator` over real cohort SQLite; the
blank fact is seeded in the shipped `answer_fact` shape (the `det_vocabulary` precedent).
"""

from __future__ import annotations

import pytest

from aeh.ingest.answer_facts import blank_rule_version
from tests.support.clock import FrozenClock
from tests.support.det_vocabulary import seed_confirmed_blank
from tests.support.live_orch_world import ORCH_COHORT_ID, build_world, issue, rows
from tests.support.orch_run import seed_documents

pytestmark = pytest.mark.integration

_BLANK = "S-blank"
_JUDGED = "S-judged"
_PARKED = "S-parked"
_LATE = "S-late"

_CRITERIA = (
    {"criterion_id": "C1", "question_id": "Q1", "kind": "open", "scoring_model": "atomic"},
)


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


def _replace_source(store, submission_id: str, text: str) -> None:
    """Replace revision A with revision B: a new head document, later than the pinned one."""
    content_hash = store.blobs().put(text.encode("utf-8"))
    with store.cohort(ORCH_COHORT_ID).transaction() as tx:
        tx.execute(
            "INSERT INTO document (document_id, submission_id, content_hash, created_at) "
            "VALUES (:d, :s, :h, :at)",
            d=f"doc-{submission_id}-B", s=submission_id, h=content_hash,
            at="2026-02-01T00:00:00+00:00")


def _planned(store, run_id: str) -> set[tuple[str, str, str]]:
    return {
        (row["submission_id"], row["stage"], row["criterion_id"])
        for row in rows(
            store,
            "SELECT submission_id, stage, criterion_id FROM work_unit WHERE run_id = :r",
            r=run_id)
    }


def test_tc_live_orch_05_manifest_freezes_coverage_and_plans_nonresponse_only(
    tmp_data_dir, monkeypatch,
) -> None:
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    rule = blank_rule_version()
    assert rule, "fixture: the blank rule did not resolve to a pinned version"

    clock = FrozenClock()
    store, orch, key, version = build_world(
        tmp_data_dir, clock=clock, submissions=(_BLANK, _JUDGED, _PARKED),
        criteria=_CRITERIA, run_id="run-live-05")
    try:
        seed_documents(store, (_BLANK, _JUDGED, _PARKED))
        fact_id = seed_confirmed_blank(
            store, ORCH_COHORT_ID, _BLANK, "Q1", version, rule_version=rule)
        _set_status(store, _PARKED, "unreadable")

        # The first command pins the manifest (FR-ORCH-52) in the same transaction.
        assert issue(orch, key, "start", "manifest-start", 0).accepted
        manifest = orch.run_manifest(key.run_id)
        assert manifest is not None, "the pinned run has no frozen manifest"
        assert (manifest.kind, manifest.blank_policy) == ("frozen", rule), manifest
        assert manifest.package_version_id == version, (
            "the manifest did not pin the run's package version")
        assert manifest.expected == (_BLANK, _JUDGED, _PARKED), manifest.expected
        assert manifest.admitted == (_BLANK, _JUDGED), manifest.admitted
        assert manifest.expected != manifest.admitted

        parked = manifest.member(_PARKED)
        assert parked is not None and parked.admitted is False
        assert parked.hold_reason == "ingest_unreadable"
        assert parked.source_revision == f"doc-{_PARKED}", (
            "the parked paper's pinned source revision was not recorded")
        blank = manifest.member(_BLANK)
        assert blank is not None and blank.blank_facts == (("Q1", fact_id),), blank
        assert blank.source_revision == f"doc-{_BLANK}"
        assert manifest.member(_JUDGED).source_revision == f"doc-{_JUDGED}"

        # An unrelated paper added after the pin is not in the run at all.
        _add_submission(store, _LATE)
        assert manifest.member(_LATE) is None

        lease = orch.acquire_driver(key, "driver-manifest")
        with orch.driving(lease):
            report = orch.enumerate_units(key.run_id)
        planned = _planned(store, key.run_id)
        blank_units = {(stage, criterion) for sid, stage, criterion in planned if sid == _BLANK}
        judged_units = {(stage, criterion) for sid, stage, criterion in planned
                        if sid == _JUDGED}
        assert blank_units == {("nonresponse", "C1")}, (
            f"the confirmed blank leaf was planned as {sorted(blank_units)}: only its "
            "nonresponse unit may compete for it")
        assert "extract" in {stage for stage, _ in judged_units}
        assert "score" in {stage for stage, _ in judged_units}
        assert "nonresponse" not in {stage for stage, _ in judged_units}
        assert not any(sid in {_PARKED, _LATE} for sid, _, _ in planned), (
            "a parked or post-pin paper was planned into the run")
        assert report.gates["nonresponse"].startswith("1 nonresponse unit"), report.gates

        # Re-reading the parked paper as admitted after the pin changes nothing: the planner
        # reads the frozen manifest, never the cohort as it stands now.
        _set_status(store, _PARKED, "ok")
        with orch.driving(lease):
            orch.enumerate_units(key.run_id)
        assert _planned(store, key.run_id) == planned, (
            "re-reading a parked paper after the pin changed the run's planned work")
        assert not any(sid == _LATE for sid, _, _ in _planned(store, key.run_id)), (
            "a paper added after the pin was enumerated into the run")
    finally:
        store.close()


def test_tc_live_orch_05_resume_cannot_substitute_source_package_or_blank_policy(
    tmp_data_dir, monkeypatch,
) -> None:
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    rule = blank_rule_version()
    assert rule

    clock = FrozenClock()
    store, orch, key, version = build_world(
        tmp_data_dir, clock=clock, submissions=(_BLANK, _JUDGED, _PARKED),
        criteria=_CRITERIA, run_id="run-live-05-resume")
    try:
        seed_documents(store, (_BLANK, _JUDGED, _PARKED))
        fact_id = seed_confirmed_blank(
            store, ORCH_COHORT_ID, _BLANK, "Q1", version, rule_version=rule)
        _set_status(store, _PARKED, "unreadable")

        assert issue(orch, key, "start", "resume-start", 0).accepted
        manifest_before = orch.run_manifest(key.run_id)
        assert manifest_before is not None
        lease = orch.acquire_driver(key, "driver-manifest-resume")
        with orch.driving(lease):
            orch.enumerate_units(key.run_id)
        planned_before = _planned(store, key.run_id)
        assert any(sid == _BLANK and stage == "nonresponse"
                   for sid, stage, _ in planned_before)

        # A successful Resume must leave the frozen manifest and the planned work untouched.
        # Turning the blank rule off before it proves the resume cannot re-pin the policy.
        revision = orch.status(key).revision
        assert issue(orch, key, "stop", "resume-stop", revision).accepted
        stopped_ok = orch.reconcile(key)
        assert stopped_ok.state == "stopped", stopped_ok
        monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "0")
        resumed = orch.command(key, "resume", "resume-ok", stopped_ok.revision)
        assert resumed.accepted and resumed.state == "queued", resumed
        assert orch.run_manifest(key.run_id) == manifest_before, (
            "a successful Resume re-pinned the frozen manifest")
        assert orch.run_manifest(key.run_id).blank_policy == rule
        assert _planned(store, key.run_id) == planned_before, (
            "a successful Resume re-planned the run under the current policy")

        # Stop again, replace the blank paper's source A with B, and Resume once more.
        replacement_lease = orch.acquire_driver(key, "driver-manifest-replace")
        revision = orch.status(key).revision
        assert issue(orch, key, "stop", "resume-stop-replace", revision).accepted
        stopped = orch.reconcile(key)
        assert stopped.state == "stopped", stopped
        _replace_source(store, _BLANK, "replacement revision B")

        # Resume is refused: the run may not read the replacement source under its pin.
        receipt = orch.command(key, "resume", "resume-after-replace", stopped.revision)
        assert (receipt.outcome, receipt.reason) == ("refused", "pinned_source_changed"), (
            f"Resume substituted a replaced source: {receipt}")
        assert receipt.state == "stopped"

        # The frozen manifest is unchanged in every field: package, source revisions/digests
        # and the blank-policy version all remain the ones pinned before the attempt.
        manifest_after = orch.run_manifest(key.run_id)
        assert manifest_after == manifest_before, (
            "the refused Resume re-pinned the manifest instead of leaving it frozen")
        assert manifest_after.package_version_id == version
        assert manifest_after.blank_policy == rule, (
            "turning the blank rule off after the pin substituted the run's blank policy")
        blank = manifest_after.member(_BLANK)
        assert blank.source_revision == f"doc-{_BLANK}", (
            "the manifest's pinned source revision moved to the replacement")
        assert blank.blank_facts == (("Q1", fact_id),)

        # No new unit was planned, and the original nonresponse unit is still there.
        assert _planned(store, key.run_id) == planned_before, (
            "the refused Resume re-planned the run under the replacement source or policy")
        assert rows(
            store, "SELECT COUNT(*) AS n FROM work_unit WHERE run_id = :r AND stage = 'nonresponse'",
            r=key.run_id)[0]["n"] == 1
        assert orch.status(key).state == "stopped"
    finally:
        store.close()
