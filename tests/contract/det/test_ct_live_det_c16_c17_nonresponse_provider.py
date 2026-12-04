"""`CT-DET-16`/`CT-DET-17` — the nonresponse scorer's provider clause suite.

Cases of test plan §4.8.1.4 (`TC-LIVE-DET-C-16`, `TC-LIVE-DET-C-17`), issue #971
(TS-173). Deterministic provider contract, rung 1: the real `M-DET` provider,
`score_nonresponse`, over real `AnswerFact` inputs; no store, no clock, no model
and no socket.

`CT-DET-16` (data): an admitted confirmed blank maps to the typed zero — kind
`confirmed_blank`, `points == 0`, `band is None`, final and automatic, zero judges,
and the recorded facts' ids as provenance (FR-DET-12). The clause names no band
lookup at all, so the fixture is the alternate B rubric whose every band is
strictly positive (§4.8.1.2): an implementation that answered with the lowest band
or an ordinal would fail the exact-value assertions below.

`CT-DET-17` (behaviour): `score_nonresponse` returns no score on unconfirmed or
stale input and never invokes a model (FR-DET-14, NFR-DET-04). Empty evidence,
another revision's or another paper's fact, an unrecorded fact, a partly covered
leaf and an answered/indeterminate fact all answer `NotApplicable`; an authorised
input repeats equal; and the provider has no ingress through which a recorder or a
model could be reached.

**Written-ahead status.** The issue body says "Written ahead of implementation:
yes", but the provider it targets landed with #990 (`src/aeh/det/nonresponse.py`,
merged 2026-12-02) before this test story was picked up. The cases are therefore
written against the shipped interface and are green by design, like the other
`M-DET` clause suites: no `writtenahead` marker and no `WRITTEN_AHEAD_BLOCKERS`
entry. A failure here is a real contract break, not an expected red.
"""

from __future__ import annotations

import inspect

import pytest

import aeh.det.nonresponse as nonresponse_module
from aeh.det import (
    AdmittedLeaf,
    ConfirmedBlankScore,
    NOT_APPLICABLE_REASONS,
    NotApplicable,
    SCORE_KIND_CONFIRMED_BLANK,
    score_nonresponse,
)
from aeh.ingest import ANSWERED, AnswerFact, CONFIRMED_BLANK, INDETERMINATE

pytestmark = pytest.mark.contract


# --- fixture B, at the provider's own boundary ------------------------------------------------
#
# Recipe B (§4.8.1.2) is a versioned identified form; its provider-level representation is the
# leaf the run admitted (`(question, subpart)` bindings) and the facts recorded for it. Synthetic
# ids only — nothing here reads a file or the store.

RUN = "run-2026-9A-blank"
SUBMISSION = "S-173"
PACKAGE_VERSION = "pv-173-1"
REVISION = "doc-S-173-r1"

#: The alternate policy fixture's declared scales: every band strictly positive, so "the lowest
#: band" is a non-zero mark a wrong implementation could confuse with the typed zero.
POSITIVE_BANDS: dict[str, float] = {"partial": 2.0, "full": 4.0}


def _fact(
    question_id: str,
    *,
    recorded: bool = True,
    state: str = CONFIRMED_BLANK,
    reason: str | None = None,
    submission_id: str = SUBMISSION,
    source_revision: str = REVISION,
    package_version_id: str = PACKAGE_VERSION,
    subpart: str | None = None,
) -> AnswerFact:
    """One recorded `AnswerFact` for fixture B's question, with the non-relevant fields filled
    the way intake would fill them. `recorded=False` gives `fact_id=None`, the shape a read
    answers when the store holds no evidence — the unrecorded case."""
    return AnswerFact(
        fact_id=f"fact-{question_id}" if recorded else None,
        submission_id=submission_id,
        source_revision=source_revision,
        package_version_id=package_version_id,
        question_id=question_id,
        subpart=subpart,
        state=state,
        reason=reason,
        source_digest="sha256:fixture-b-digest",
        region_ids=(f"region-{question_id}",),
        areas=(),
        evidence_rule_version="blank-evidence/1",
    )


def _leaf(
    *,
    assesses: tuple[tuple[str, str | None], ...] = (("Q1", None),),
    admitted: bool = True,
    composite: bool = False,
    source_revision: str | None = REVISION,
    package_version_id: str | None = PACKAGE_VERSION,
    criterion_id: str = "C1",
) -> AdmittedLeaf:
    """The admitted atomic leaf those facts cover. `assesses` with two questions is the
    cross-question criterion FR-DET-12 also lets qualify, wholly supported by both areas."""
    return AdmittedLeaf(
        run_id=RUN,
        submission_id=SUBMISSION,
        criterion_id=criterion_id,
        package_version_id=package_version_id,
        source_revision=source_revision,
        assesses=assesses,
        admitted=admitted,
        composite=composite,
    )


# --- TC-LIVE-DET-C-16: the typed zero ---------------------------------------------------------


def test_tc_live_det_c16_positive_band_fixture_returns_the_typed_zero():
    """`TC-LIVE-DET-C-16` (CT-DET-16, rung 1): an admitted leaf fully covered by recorded
    `confirmed_blank` facts maps to the typed zero with a null band, the facts' provenance,
    zero judges, and final/automatic state — whatever the declared bands are worth.

    Would break if the provider answered with fixture B's lowest band (`partial`, 2 points) or
    an ordinal band, if it invented a judge or a review routing, or if it dropped/rewrote the
    fact provenance. The declared scale lives beside the assertion so the "all bands positive"
    premise is visible: neither value may appear on the score.
    """
    facts = [_fact("Q1"), _fact("Q2")]
    score = score_nonresponse(_leaf(assesses=(("Q1", None), ("Q2", None))), facts)

    assert isinstance(score, ConfirmedBlankScore), (
        "a fully confirmed, admitted leaf produced no typed zero: "
        f"{score!r} — empty or partial evidence must not reach this input"
    )
    # Typed zero, not a band: an ordinal, or the lowest declared band, is the named red signal.
    assert score.kind == SCORE_KIND_CONFIRMED_BLANK
    assert score.band is None, (
        f"the confirmed blank carries band {score.band!r}; FR-DET-12 excludes every band, "
        "including the declared scale's lowest"
    )
    assert score.band not in POSITIVE_BANDS
    assert score.points == 0.0
    assert score.points not in POSITIVE_BANDS.values(), (
        f"the confirmed blank carries {score.points!r} points; a positive declared band "
        "must not be substituted for the zero"
    )
    # Final and automatic, with no judge: this zero was decided, not scored.
    assert score.state == "final"
    assert score.routing == "auto"
    assert score.judge_count == 0
    # Actual atomic leaf provenance, in the order the leaf names its areas.
    assert score.source_fact_ids == ("fact-Q1", "fact-Q2")
    assert score.source_revision == REVISION
    assert score.package_version_id == PACKAGE_VERSION
    assert score.evidence_rule_versions == ("blank-evidence/1",)
    # What the score commits under (FR-DET-12's key), unchanged by the zero.
    assert score.key == (RUN, SUBMISSION, "C1")


# --- TC-LIVE-DET-C-17: refusal, determinism and no inference ----------------------------------


@pytest.mark.parametrize(
    "arm, leaf, facts",
    [
        pytest.param("empty_evidence", _leaf(), [], id="empty-evidence"),
        pytest.param(
            "stale_revision", _leaf(source_revision="doc-S-173-r0"),
            [_fact("Q1", source_revision="doc-S-173-r1")], id="stale-revision",
        ),
        pytest.param(
            "unrecorded_fact", _leaf(),
            [_fact("Q1", recorded=False)], id="unrecorded-fact",
        ),
        pytest.param(
            "foreign_paper", _leaf(),
            [_fact("Q1", submission_id="S-other")], id="foreign-paper",
        ),
        pytest.param(
            "package_version_mismatch", _leaf(),
            [_fact("Q1", package_version_id="pv-173-0")], id="package-version-mismatch",
        ),
        pytest.param(
            "partly_covered", _leaf(assesses=(("Q1", None), ("Q2", None))),
            [_fact("Q1")], id="partly-covered",
        ),
        pytest.param(
            "answered_sibling", _leaf(assesses=(("Q1", None), ("Q2", None))),
            [
                _fact("Q1"),
                _fact("Q2", state=ANSWERED),
            ],
            id="answered-sibling",
        ),
        pytest.param(
            "indeterminate", _leaf(),
            [_fact("Q1", state=INDETERMINATE, reason="area_unreadable")],
            id="indeterminate-fact",
        ),
        pytest.param(
            "not_admitted", _leaf(admitted=False), [_fact("Q1")], id="not-admitted",
        ),
        pytest.param(
            "composite_parent", _leaf(composite=True), [_fact("Q1")],
            id="composite-parent",
        ),
        pytest.param(
            "missing_metadata", _leaf(source_revision=None), [_fact("Q1")],
            id="missing-metadata",
        ),
    ],
)
def test_tc_live_det_c17_insufficient_or_stale_evidence_returns_not_applicable(
    arm, leaf, facts, network_guard,
):
    """`TC-LIVE-DET-C-17` (CT-DET-17, rung 1): empty, stale, partly-covered and unconfirmed
    evidence all answer `NotApplicable` — never a score, and never a checked-looking zero.

    Red if an empty evidence set falls back to a score, if a stale/revision-mismatched fact
    authorises the zero, if one covered area is enough for a multi-area leaf, or if an
    answered/indeterminate reading beside the blank is tolerated. The reason is a named code
    from the provider's own vocabulary, so the refusal is diagnosable rather than an empty
    value.
    """
    result = score_nonresponse(leaf, facts)

    assert isinstance(result, NotApplicable), (
        f"{arm}: insufficient evidence produced {result!r}; FR-DET-14 forbids a score here"
    )
    assert not isinstance(result, ConfirmedBlankScore)
    assert result.reason in NOT_APPLICABLE_REASONS
    assert result.reason, f"{arm}: the refusal carries no named reason"
    network_guard.assert_no_network()


def test_tc_live_det_c17_authorized_input_repeats_equal_and_never_reaches_a_model(
    network_guard,
):
    """`TC-LIVE-DET-C-17` (CT-DET-17, NFR-DET-04): an authorised input is deterministic — two
    calls over equal facts are equal — and the provider never invokes a model.

    Red if the score carries a timestamp/identity that drifts between calls (determinism is the
    clause, not "usually the same"), or if the provider grows a model/recorder ingress. The
    no-inference half is asserted three ways: equal outputs on a repeat, no outbound attempt
    recorded by the socket guard, and the module's own namespace holding no provider object.
    """
    facts = [_fact("Q1"), _fact("Q2")]
    leaf = _leaf(assesses=(("Q1", None), ("Q2", None)))

    first = score_nonresponse(leaf, facts)
    second = score_nonresponse(leaf, [_fact("Q1"), _fact("Q2")])

    assert isinstance(first, ConfirmedBlankScore)
    assert first == second, (
        "the same authorised input produced two different scores; NFR-DET-04 makes the "
        "confirmed-blank evaluation deterministic"
    )

    # No inference: the provider has no seam through which a model could be called, and the
    # socket guard recorded no attempt (an attempt that was made and swallowed still counts).
    parameters = inspect.signature(score_nonresponse).parameters
    assert len(parameters) == 2, (
        "score_nonresponse grew a third parameter; the design fixes the provider as "
        "`score_nonresponse(AdmittedLeaf, AnswerFact[])`, so nothing may be injected that "
        "could perform inference"
    )
    provider_objects = [
        value for value in vars(nonresponse_module).values()
        if getattr(value, "__name__", "").startswith("aeh.prov")
        or getattr(value, "__module__", "").startswith("aeh.prov")
    ]
    assert provider_objects == [], (
        "the nonresponse module imports the provider package; NFR-DET-04 says evaluating a "
        f"confirmed blank performs no inference: {provider_objects!r}"
    )
    network_guard.assert_no_network()
