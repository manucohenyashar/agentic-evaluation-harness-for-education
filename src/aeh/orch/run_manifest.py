"""The frozen run manifest: what a pinned run grades, on which source, under which blank policy
(design §4.8.5, FR-ORCH-52, CT-ORCH-39).

A run is **pinned** when its first command is accepted (`run_commands.py`), and its manifest is
written in that same transaction, once. From then on its work is planned from the manifest, never
from the cohort as it stands now:

* **Expected** membership is every paper the class held at the pin. **Admitted** membership is
  the expected papers intake admitted (`FR-ORCH-22`'s statuses) and identity did not hold.
  A paper parked at the pin stays expected and not admitted, with a content-free reason, even if
  it is re-read later; a paper added after the pin is not in the run at all. The answer sheets
  keep their admit-all rule (`deterministic`): every expected paper identity did not hold.
* Each paper's **source revision** is the document revision it was admitted on, and its digest.
  Replacing or re-reading the paper later makes another revision, which this run never reads
  facts from. While such a paper still has unfinished work in the run, Start and Resume are
  refused (`pinned_source_changed`): that work would read the new revision, and a resume may
  not substitute the source. The teacher can cancel and start a fresh run.
* The **blank policy** is `off`, or the blank-evidence rule version in force at the pin
  (`aeh.ingest.answer_facts.blank_rule_version`). Under a rule version, an admitted paper's
  recorded `confirmed_blank` facts on its pinned revision, decided under that same rule version,
  are pinned with it (`blank_facts`). Nothing else ever qualifies a leaf for nonresponse work:
  no live re-read, no other revision's facts, no fact of a paper that is not admitted.

**Legacy runs.** A run whose work was already planned when it was pinned (it was started the old
way, or before manifests existed) is pinned as `legacy`: same membership rule, but the blank
policy is `legacy`, so it keeps the grading policy it was planned under and gets no nonresponse
work. When its finished work read a revision that is no longer its paper's current one, no
revision can honestly be pinned for it, and the manifest records why
(`legacy_source_unpinned`): the run may still be paused, stopped or cancelled, but Start and
Resume are refused with that reason. The teacher can start a fresh run.

Nothing here logs or stores text from a paper: ids, digests and reason codes only.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Callable

from aeh.ingest.answer_facts import (
    CONFIRMED_BLANK,
    answer_facts,
    blank_rule_version,
    source_digest,
)
from aeh.ingest.schema import INGEST_STATEMENTS
from aeh.store import Statement

from .constants import IDENTITY_TRIAGE_V3_OUTCOMES, SWEEP1_ADMITTED_INGEST_STATUSES

LOGGER = logging.getLogger("aeh.orch.run_manifest")

#: Reads one declared statement: a transaction's `execute` or a handle's `query`.
Reader = Callable[..., Any]

#: The manifest of a run pinned before any of its work was planned.
MANIFEST_FROZEN = "frozen"
#: The manifest of a run whose work was planned before it was pinned.
MANIFEST_LEGACY = "legacy"

#: The blank policy of a run pinned while the blank-evidence rule was off: no nonresponse work.
BLANK_POLICY_OFF = "off"
#: The blank policy of a legacy run: the policy its work was planned under, which had none.
BLANK_POLICY_LEGACY = "legacy"

#: Why an expected paper is not admitted: identity triage holds it, or intake refused it
#: (`ingest_<status>`).
HOLD_IDENTITY_TRIAGE = "identity_triage"
#: Why a legacy run cannot be replayed safely: its finished work read a revision that is no
#: longer the paper's current one, so no revision can be pinned for it.
LEGACY_SOURCE_UNPINNED = "legacy_source_unpinned"
#: Why a pinned run cannot be started or resumed: an admitted paper was replaced or re-read after
#: the pin while work for it is unfinished, and that work would read the new revision instead of
#: the pinned one ("Resume cannot substitute source", §4.8.5).
PINNED_SOURCE_CHANGED = "pinned_source_changed"


MANIFEST_STATEMENTS: dict[str, Statement] = {
    "select_run_manifest": Statement(
        "SELECT run_id, kind, package_version_id, blank_policy, hold_reason, frozen_at "
        "FROM run_manifest WHERE run_id = :run_id"
    ),
    "select_run_manifest_members": Statement(
        "SELECT submission_id, admitted, deterministic, hold_reason, source_revision, "
        "source_digest, blank_facts FROM run_manifest_member WHERE run_id = :run_id "
        "ORDER BY submission_id"
    ),
    "select_manifest_run": Statement(
        "SELECT run_id, cohort_id, package_version_id FROM run WHERE run_id = :run_id"
    ),
    # Every paper of the class with its current revision: the head of its document lineage, in
    # the order `M-INGEST` and the unit provenance read it (created_at, then id).
    "select_manifest_submissions": Statement(
        "SELECT s.submission_id, s.ingest_status, s.v3_identity, "
        "(SELECT d.document_id FROM document d WHERE d.submission_id = s.submission_id "
        "ORDER BY d.created_at DESC, d.document_id DESC LIMIT 1) AS head_document_id "
        "FROM submission s WHERE s.cohort_id = :cohort_id ORDER BY s.submission_id"
    ),
    "select_any_run_unit": Statement(
        "SELECT 1 FROM work_unit WHERE run_id = :run_id LIMIT 1"
    ),
    # A finished unit of the run whose evidence names a revision that is not its paper's
    # current one: the work read a source the run can no longer be pinned to.
    "select_unpinned_evidence": Statement(
        "SELECT 1 FROM evidence e JOIN work_unit w ON w.work_id = e.work_id "
        "WHERE w.run_id = :run_id AND e.document_id IS NOT NULL "
        "AND e.document_id IS NOT (SELECT d.document_id FROM document d "
        "WHERE d.submission_id = w.submission_id "
        "ORDER BY d.created_at DESC, d.document_id DESC LIMIT 1) LIMIT 1"
    ),
    # An admitted paper whose current revision is no longer the one the run pinned, while the
    # run still has unfinished work for it: that work would read the other revision.
    "select_moved_source": Statement(
        "SELECT 1 FROM run_manifest_member m WHERE m.run_id = :run_id AND m.admitted = 1 "
        "AND m.source_revision IS NOT NULL "
        "AND m.source_revision IS NOT (SELECT d.document_id FROM document d "
        "WHERE d.submission_id = m.submission_id "
        "ORDER BY d.created_at DESC, d.document_id DESC LIMIT 1) "
        "AND (NOT EXISTS (SELECT 1 FROM work_unit w WHERE w.run_id = m.run_id "
        "AND w.submission_id = m.submission_id) "
        "OR EXISTS (SELECT 1 FROM work_unit w WHERE w.run_id = m.run_id "
        "AND w.submission_id = m.submission_id AND w.status <> 'done')) LIMIT 1"
    ),
    "insert_run_manifest": Statement(
        "INSERT INTO run_manifest (run_id, kind, package_version_id, blank_policy, hold_reason, "
        "frozen_at) VALUES (:run_id, :kind, :package_version_id, :blank_policy, :hold_reason, "
        ":frozen_at)"
    ),
    "insert_run_manifest_member": Statement(
        "INSERT INTO run_manifest_member (run_id, submission_id, admitted, deterministic, "
        "hold_reason, source_revision, source_digest, blank_facts) VALUES (:run_id, "
        ":submission_id, :admitted, :deterministic, :hold_reason, :source_revision, "
        ":source_digest, :blank_facts)"
    ),
}


@dataclass(frozen=True)
class ManifestMember:
    """One expected paper of a pinned run (CT-ORCH-39).

    `admitted` is whether its judged work may run; `deterministic` whether its answer sheet is
    marked (every paper identity did not hold). `hold_reason` says why an expected paper is not
    admitted, as a code. `source_revision` is the document revision it was pinned on (None when
    it had none) and `source_digest` that revision's source digest. `blank_facts` are the
    `(question_id, fact_id)` pairs of the recorded `confirmed_blank` facts that qualify its leaves
    for nonresponse work; empty unless the run's blank policy is a rule version."""

    submission_id: str
    admitted: bool
    deterministic: bool
    hold_reason: str | None
    source_revision: str | None
    source_digest: str | None
    blank_facts: tuple[tuple[str, str], ...] = ()

    @property
    def expected(self) -> bool:
        """Every member is expected: an unexpected paper has no member row."""
        return True

    @property
    def nonresponse_questions(self) -> frozenset[str]:
        """The questions whose leaves are planned as nonresponse work for this paper."""
        if not self.admitted:
            return frozenset()
        return frozenset(question for question, _ in self.blank_facts)


@dataclass(frozen=True)
class RunManifest:
    """A pinned run's frozen manifest (FR-ORCH-52). Written once; never updated."""

    run_id: str
    kind: str
    package_version_id: str
    blank_policy: str
    hold_reason: str | None
    frozen_at: str | None
    members: tuple[ManifestMember, ...]

    @property
    def expected(self) -> tuple[str, ...]:
        """The papers the run expects to cover, in submission order."""
        return tuple(member.submission_id for member in self.members)

    @property
    def admitted(self) -> tuple[str, ...]:
        """The expected papers whose judged work the run executes, in submission order."""
        return tuple(member.submission_id for member in self.members if member.admitted)

    def member(self, submission_id: str) -> ManifestMember | None:
        """The paper's member row; None for a paper the run does not expect."""
        return next((m for m in self.members if m.submission_id == submission_id), None)


def load_manifest(read: Reader, run_id: str) -> RunManifest | None:
    """The run's manifest, or None when the run has not been pinned."""
    rows = read(MANIFEST_STATEMENTS["select_run_manifest"], run_id=run_id)
    if not rows:
        return None
    row = rows[0]
    members = tuple(
        ManifestMember(
            submission_id=str(m["submission_id"]),
            admitted=bool(m["admitted"]),
            deterministic=bool(m["deterministic"]),
            hold_reason=m["hold_reason"],
            source_revision=m["source_revision"],
            source_digest=m["source_digest"],
            blank_facts=tuple((str(q), str(f)) for q, f in json.loads(m["blank_facts"] or "[]")),
        )
        for m in read(MANIFEST_STATEMENTS["select_run_manifest_members"], run_id=run_id)
    )
    return RunManifest(
        run_id=str(row["run_id"]), kind=str(row["kind"]),
        package_version_id=str(row["package_version_id"]),
        blank_policy=str(row["blank_policy"]), hold_reason=row["hold_reason"],
        frozen_at=row["frozen_at"], members=members)


def has_expected_papers(read: Reader, run_id: str) -> bool:
    """Check Start against the existing pin, or the papers it would pin in this transaction."""
    rows = read(MANIFEST_STATEMENTS["select_run_manifest"], run_id=run_id)
    if rows:
        return bool(read(MANIFEST_STATEMENTS["select_run_manifest_members"], run_id=run_id))
    run = read(MANIFEST_STATEMENTS["select_manifest_run"], run_id=run_id)[0]
    return bool(read(MANIFEST_STATEMENTS["select_manifest_submissions"], cohort_id=run["cohort_id"]))


def replay_hold(read: Reader, run_id: str) -> str | None:
    """Why the run may not be started or resumed under its pin, or None. A pinned run answers from
    its manifest; a run not yet pinned answers what pinning it now would record."""
    rows = read(MANIFEST_STATEMENTS["select_run_manifest"], run_id=run_id)
    if rows:
        if rows[0]["hold_reason"] is not None:
            return rows[0]["hold_reason"]
        if read(MANIFEST_STATEMENTS["select_moved_source"], run_id=run_id):
            return PINNED_SOURCE_CHANGED
        return None
    return _legacy_hold(read, run_id) if _has_units(read, run_id) else None


def _has_units(read: Reader, run_id: str) -> bool:
    return bool(read(MANIFEST_STATEMENTS["select_any_run_unit"], run_id=run_id))


def _legacy_hold(read: Reader, run_id: str) -> str | None:
    if read(MANIFEST_STATEMENTS["select_unpinned_evidence"], run_id=run_id):
        return LEGACY_SOURCE_UNPINNED
    return None


def _pinned_blank_policy() -> str:
    """The blank policy a run pinned now applies. A knob that cannot be read pins `off`: an
    unknown policy never authorizes a nonresponse."""
    try:
        version = blank_rule_version()
    except Exception as error:  # noqa: BLE001 -- unreadable is off, never a blank
        LOGGER.warning("blank policy could not be read; pinning it off: %s",
                       type(error).__name__)
        return BLANK_POLICY_OFF
    return version or BLANK_POLICY_OFF


class _Reads:
    """A transaction's reader as the `query` door `answer_facts` reads through."""

    def __init__(self, read: Reader) -> None:
        self.query = read


def freeze_manifest(read: Reader, run_id: str, frozen_at: str) -> RunManifest:
    """Write the run's manifest with `read` (the pinning transaction's `execute`), unless it is
    already pinned, and return it. Insert-once: a later call returns the stored manifest and
    writes nothing, so a resume can never re-pin the run."""
    existing = load_manifest(read, run_id)
    if existing is not None:
        return existing
    run = read(MANIFEST_STATEMENTS["select_manifest_run"], run_id=run_id)[0]
    package_version = str(run["package_version_id"])
    legacy = _has_units(read, run_id)
    policy = BLANK_POLICY_LEGACY if legacy else _pinned_blank_policy()
    hold = _legacy_hold(read, run_id) if legacy else None
    read(MANIFEST_STATEMENTS["insert_run_manifest"], run_id=run_id,
         kind=MANIFEST_LEGACY if legacy else MANIFEST_FROZEN,
         package_version_id=package_version, blank_policy=policy, hold_reason=hold,
         frozen_at=frozen_at)
    counts = {"expected": 0, "admitted": 0, "blank_facts": 0}
    for paper in read(MANIFEST_STATEMENTS["select_manifest_submissions"],
                      cohort_id=run["cohort_id"]):
        member = _member(read, paper, package_version, policy)
        read(MANIFEST_STATEMENTS["insert_run_manifest_member"], run_id=run_id,
             submission_id=member.submission_id, admitted=int(member.admitted),
             deterministic=int(member.deterministic), hold_reason=member.hold_reason,
             source_revision=member.source_revision, source_digest=member.source_digest,
             blank_facts=json.dumps([list(pair) for pair in member.blank_facts]))
        counts["expected"] += 1
        counts["admitted"] += int(member.admitted)
        counts["blank_facts"] += len(member.blank_facts)
    LOGGER.info("run manifest pinned: run=%s kind=%s blank_policy=%s hold=%s expected=%s "
                "admitted=%s blank_facts=%s", run_id, MANIFEST_LEGACY if legacy else
                MANIFEST_FROZEN, policy, hold, counts["expected"], counts["admitted"],
                counts["blank_facts"])
    manifest = load_manifest(read, run_id)
    assert manifest is not None
    return manifest


def _member(read: Reader, paper: Any, package_version: str, policy: str) -> ManifestMember:
    """One paper as the run pins it."""
    submission_id = str(paper["submission_id"])
    status = paper["ingest_status"]
    if paper["v3_identity"] in IDENTITY_TRIAGE_V3_OUTCOMES:
        hold: str | None = HOLD_IDENTITY_TRIAGE
    elif status is None or status in SWEEP1_ADMITTED_INGEST_STATUSES:
        hold = None
    else:
        hold = f"ingest_{status}"
    revision = paper["head_document_id"]
    digest = None
    if revision is not None:
        documents = read(INGEST_STATEMENTS["select_document"], document_id=revision)
        digest = source_digest(documents[0]) if documents else None
    blanks: tuple[tuple[str, str], ...] = ()
    if hold is None and revision is not None and policy not in (BLANK_POLICY_OFF,
                                                                BLANK_POLICY_LEGACY):
        blanks = _qualifying_blanks(read, submission_id, revision, package_version, policy)
    return ManifestMember(
        submission_id=submission_id, admitted=hold is None,
        deterministic=paper["v3_identity"] not in IDENTITY_TRIAGE_V3_OUTCOMES,
        hold_reason=hold, source_revision=revision, source_digest=digest, blank_facts=blanks)


def _qualifying_blanks(read: Reader, submission_id: str, revision: str, package_version: str,
                       policy: str) -> tuple[tuple[str, str], ...]:
    """The recorded `confirmed_blank` facts on exactly this paper, revision and package version,
    decided under the pinned rule version, that cover a whole question. A placeholder a read
    returns for missing or stale evidence has no fact id, and never qualifies."""
    found = []
    for fact in answer_facts(_Reads(read), submission_id, revision, package_version):
        if (fact.fact_id is not None and fact.state == CONFIRMED_BLANK and fact.subpart is None
                and fact.submission_id == submission_id and fact.source_revision == revision
                and fact.package_version_id == package_version
                and fact.evidence_rule_version == policy):
            found.append((fact.question_id, fact.fact_id))
    return tuple(found)


def pin_new_run(cohort: Any, run_id: str, now: Any = None) -> RunManifest:
    """Pin a run that is started directly with `Orchestrator.start()`, the way a Start
    command's `_adopt` pins it (FR-ORCH-52), and return the manifest.

    `judge-prompt/7` extraction and judging read each answer from the manifest's admitted
    revision (`pinned_document`), so a run started without one cannot grade a region-marked
    paper: every such unit quarantines. Call this after `create_run` and before `start`, while
    the run has no units, so the manifest is `frozen`, not `legacy`. Insert-once, like
    `freeze_manifest`: pinning an already pinned run writes nothing.
    """
    from datetime import datetime, timezone

    stamp = now or datetime.now(timezone.utc).isoformat(timespec="microseconds")
    with cohort.transaction() as tx:
        return freeze_manifest(tx.execute, run_id, stamp)


__all__ = [
    "BLANK_POLICY_LEGACY",
    "BLANK_POLICY_OFF",
    "HOLD_IDENTITY_TRIAGE",
    "LEGACY_SOURCE_UNPINNED",
    "MANIFEST_FROZEN",
    "MANIFEST_LEGACY",
    "MANIFEST_STATEMENTS",
    "ManifestMember",
    "PINNED_SOURCE_CHANGED",
    "RunManifest",
    "freeze_manifest",
    "load_manifest",
    "pin_new_run",
    "replay_hold",
]
