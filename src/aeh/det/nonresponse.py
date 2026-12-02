"""A confirmed nonresponse is a scored zero, not a band (FR-DET-12..14, NFR-DET-04, CT-DET-16/17).

`score_nonresponse(leaf, facts)` decides whether one admitted rubric leaf of one paper earns the
typed zero. It is a pure calculation over its two arguments: no store, no clock, no settings, no
model. The zero is never inferred from an empty reading. It needs, for every answer area the leaf
assesses, a recorded `confirmed_blank` fact (`aeh.ingest.answer_facts`) on exactly the document
revision and package version the leaf was admitted under, and an admission that still stands.

Anything less answers `NotApplicable` with a named reason, and the caller keeps its ordinary path
(the deterministic triage, or judged scoring): a stale, missing, partly covering or indeterminate
fact never becomes a zero, and never a lowest band either.

The zero carries no band. Its points are 0 whatever the criterion's declared bands are worth, and
its provenance is the ids of the facts that authorised it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from aeh.ingest import CONFIRMED_BLANK

from .constants import ROUTING_AUTO, STATE_FINAL

#: The score kind of a confirmed nonresponse (`criterion_score.score_kind`).
SCORE_KIND_CONFIRMED_BLANK = "confirmed_blank"

#: The score kind of every other stored score: one with a band.
SCORE_KIND_BAND = "band"

SCORE_KINDS: tuple[str, ...] = (SCORE_KIND_BAND, SCORE_KIND_CONFIRMED_BLANK)

# Why a leaf does not earn the zero. Codes, not prose: nothing here carries text from a paper.
NA_NOT_ADMITTED = "not_admitted"
NA_COMPOSITE = "composite_leaf"
NA_NO_BINDING = "no_area_binding"
NA_MISSING_METADATA = "missing_metadata"
NA_UNRECORDED_FACT = "unrecorded_fact"
NA_FOREIGN_FACT = "foreign_fact"
NA_REVISION_MISMATCH = "revision_mismatch"
NA_PACKAGE_VERSION_MISMATCH = "package_version_mismatch"
NA_NO_FACT = "no_fact"
NA_DUPLICATE_FACT = "duplicate_fact"
NA_NOT_CONFIRMED = "not_confirmed_blank"

NOT_APPLICABLE_REASONS: tuple[str, ...] = (
    NA_NOT_ADMITTED, NA_COMPOSITE, NA_NO_BINDING, NA_MISSING_METADATA, NA_UNRECORDED_FACT,
    NA_FOREIGN_FACT, NA_REVISION_MISMATCH, NA_PACKAGE_VERSION_MISMATCH, NA_NO_FACT,
    NA_DUPLICATE_FACT, NA_NOT_CONFIRMED,
)


@dataclass(frozen=True)
class AdmittedLeaf:
    """One independently scored rubric leaf of one paper, as the run admitted it.

    `assesses` names every answer area the leaf's score rests on, as `(question_id, subpart)`
    pairs; `subpart` is None for the whole question. A leaf of one question is
    `((question_id, None),)`; a cross-question criterion lists each question; a holistic criterion
    with no known binding lists nothing, and so never earns the zero. `source_revision` is the
    document revision the paper was admitted on and `package_version_id` the version the run is
    pinned to. `admitted` is False when the paper is not (or is no longer) admitted to the run:
    parked, quarantined, held for identity, or never through intake. `composite` marks a grouping
    record (an evidence checklist's parent), which is not a work unit of its own."""

    run_id: str
    submission_id: str
    criterion_id: str
    package_version_id: str | None
    source_revision: str | None
    assesses: tuple[tuple[str, str | None], ...]
    admitted: bool
    composite: bool = False


@dataclass(frozen=True)
class ConfirmedBlankScore:
    """The typed zero for a confirmed nonresponse (FR-DET-12, CT-DET-16): no band, no judges, final
    and automatic. `source_fact_ids` are the recorded facts that authorised it, in the order the
    leaf names its areas; `source_revision` and `package_version_id` are the pins they were read
    on. Equal inputs give an equal score (NFR-DET-04)."""

    run_id: str
    submission_id: str
    criterion_id: str
    source_revision: str
    package_version_id: str
    source_fact_ids: tuple[str, ...]
    evidence_rule_versions: tuple[str, ...]
    kind: str = SCORE_KIND_CONFIRMED_BLANK
    points: float = 0.0
    band: None = None
    state: str = STATE_FINAL
    routing: str = ROUTING_AUTO
    judge_count: int = 0

    @property
    def key(self) -> tuple[str, str, str]:
        """What the score is committed under: `(run, submission, leaf)`."""
        return (self.run_id, self.submission_id, self.criterion_id)


@dataclass(frozen=True)
class NotApplicable:
    """No score: the leaf does not qualify as a confirmed nonresponse, for the named reason
    (`NOT_APPLICABLE_REASONS`). The caller keeps its ordinary scoring path."""

    reason: str


def score_nonresponse(leaf: AdmittedLeaf,
                      facts: Sequence[Any]) -> ConfirmedBlankScore | NotApplicable:
    """The typed zero when every area `leaf` assesses is a recorded `confirmed_blank` on the
    leaf's pinned revision and package version and the paper is admitted, else `NotApplicable`
    (FR-DET-12, FR-DET-14, CT-DET-17).

    Every fact passed must be a recorded fact of this paper, this revision and this package
    version: one that is not (another revision's, a placeholder a read returned for missing
    evidence) makes the whole input stale, and nothing is scored from it. Within the leaf's
    areas, a whole-question fact covers every subpart of that question; a subpart fact covers
    only that subpart, so a leaf of a whole question needs the whole-question fact. Every fact
    about an assessed area must be `confirmed_blank`: an answered or indeterminate one beside it
    is a contradiction, never a zero."""
    if not leaf.admitted:
        return NotApplicable(NA_NOT_ADMITTED)
    if leaf.composite:
        return NotApplicable(NA_COMPOSITE)
    if not leaf.assesses or any(not question for question, _ in leaf.assesses):
        return NotApplicable(NA_NO_BINDING)
    if not (leaf.run_id and leaf.submission_id and leaf.criterion_id
            and leaf.source_revision and leaf.package_version_id):
        return NotApplicable(NA_MISSING_METADATA)

    stale = _stale_reason(leaf, facts)
    if stale is not None:
        return NotApplicable(stale)

    by_area: dict[tuple[str, str | None], Any] = {}
    for fact in facts:
        area = (fact.question_id, fact.subpart)
        if area in by_area:
            return NotApplicable(NA_DUPLICATE_FACT)
        by_area[area] = fact

    authorising: list[Any] = []
    for question, subpart in dict.fromkeys(leaf.assesses):
        whole = by_area.get((question, None))
        if subpart is None:
            # The whole question: its own fact, and every subpart fact recorded beside it.
            covering = [whole] if whole is not None else []
            related = [fact for (q, s), fact in by_area.items() if q == question and s is not None]
        else:
            # An explicitly mapped subpart: its own fact decides, else the whole question's. An
            # answered whole question does not contradict a subpart proved blank on its own.
            part = by_area.get((question, subpart))
            covering = [fact for fact in (part if part is not None else whole,)
                        if fact is not None]
            related = []
        if not covering:
            return NotApplicable(NA_NO_FACT)
        if any(fact.state != CONFIRMED_BLANK for fact in covering + related):
            return NotApplicable(NA_NOT_CONFIRMED)
        authorising.extend(covering)

    ordered = tuple(dict.fromkeys(fact.fact_id for fact in authorising))
    return ConfirmedBlankScore(
        run_id=leaf.run_id,
        submission_id=leaf.submission_id,
        criterion_id=leaf.criterion_id,
        source_revision=str(leaf.source_revision),
        package_version_id=str(leaf.package_version_id),
        source_fact_ids=ordered,
        evidence_rule_versions=tuple(sorted({fact.evidence_rule_version
                                             for fact in authorising})),
    )


def _stale_reason(leaf: AdmittedLeaf, facts: Sequence[Any]) -> str | None:
    """Why the facts are not all recorded facts of the leaf's paper, revision and version."""
    for fact in facts:
        if fact.fact_id is None:
            return NA_UNRECORDED_FACT
        if fact.submission_id != leaf.submission_id:
            return NA_FOREIGN_FACT
        if fact.source_revision != leaf.source_revision:
            return NA_REVISION_MISMATCH
        if fact.package_version_id != leaf.package_version_id:
            return NA_PACKAGE_VERSION_MISMATCH
    return None


__all__ = [
    "AdmittedLeaf",
    "ConfirmedBlankScore",
    "NOT_APPLICABLE_REASONS",
    "NotApplicable",
    "SCORE_KINDS",
    "SCORE_KIND_BAND",
    "SCORE_KIND_CONFIRMED_BLANK",
    "score_nonresponse",
]
