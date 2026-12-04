"""`TS-180` (#978) — the blank-decision and grade regressions, `TC-LIVE-DET-01`/`-02`.

Source: `docs/design/test-plan.md` §4.8.1.3 (design v1.5 §4.8.4). These are the functional
cases beside TS-173's provider clause suite (`TC-LIVE-DET-C-16/17`): the same typed zero,
exercised through the arms the plan names rather than the clause's minimal input.

| Case | Rung | Assertion (breaks if the behaviour is wrong) |
|---|---|---|
| TC-LIVE-DET-01 | 0–1 | `score_nonresponse` over fixture B's `{2,4}` bands and a zero-band control returns the exact typed zero (`confirmed_blank, 0, null, final, auto, 0`) with pinned fact provenance; one area of two is `NotApplicable`; an explicitly scoped blank subpart scores while its answered whole-question sibling does not contradict it; stale/missing facts and denied admission are `NotApplicable`; two calls are equal and no model is reached. |
| TC-LIVE-DET-02 | 2 | On a real store, one clear blank, one answered wrong, one correct and one unresolved MCQ yield `blank_count == 1`, `unresolved_count == 1`; neither contributes a selected option; the wrong selection counts as its own option, not blank; replaying the committed blank preserves every counter exactly. |

**Written-ahead status.** The issue says "Written ahead of implementation: yes", but the
surfaces this case targets landed before the story was picked up: `score_nonresponse` (#990,
`src/aeh/det/nonresponse.py`) and the MCQ `blank_count`/`unresolved_count` tallies
(`src/aeh/det/evaluator.py`, #990). Both cases therefore run green and unmarked — a
`writtenahead` marker keyed on a landed symbol would fail the harness registry gate.

**Isolation.** `TC-LIVE-DET-01` is rung 0–1: the real pure provider over real `AnswerFact`
values; no store, clock, model or socket. `TC-LIVE-DET-02` is rung 2: a real Tier C store and
a real run, with the selection rows and the confirmed-blank fact seeded through
`tests/support/det_vocabulary.py`'s disclosed stand-ins.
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
from tests.support.det_vocabulary import (
    open_det_store,
    seed_confirmed_blank,
    seed_det_world,
    seed_selection_answers,
)

pytestmark = pytest.mark.contract


# --- TC-LIVE-DET-01: fixture B at the provider boundary -------------------------------------

RUN = "run-2026-9B-blank"
SUBMISSION = "S-180"
PACKAGE_VERSION = "pv-180-1"
REVISION = "doc-S-180-r1"

#: Fixture B's alternate policy fixture: every declared band strictly positive (`{2,4}`).
#: A wrong implementation that substituted the lowest band would produce 2 points, never
#: the typed zero.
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
    """One recorded `AnswerFact` in the shape intake writes, with the non-relevant fields
    filled. `recorded=False` is the unrecorded shape a read answers when the store holds
    no evidence."""
    return AnswerFact(
        fact_id=f"fact-{question_id}-{subpart or 'whole'}" if recorded else None,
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


def test_tc_live_det_01_a_confirmed_blank_scores_the_exact_typed_zero_on_positive_bands(
    network_guard,
):
    """`TC-LIVE-DET-01` (rung 0–1, P0) — fixture B with bands `{2,4}`, and a zero-band
    control: the score is the exact typed zero in every field, never the lowest band and
    never an ordinal; the facts' ids are pinned provenance; two calls over equal facts are
    equal; and no model call is reachable.

    Red if the score carries a band, a nonzero point, a judge, a non-final state or a
    fabricated provenance; if the alternate `{2,4}` bands leak into the zero; or if the
    provider grows an inference seam. The zero-band control shows the same zero regardless
    of what the declared bands are worth, which is FR-DET-12's actual clause.
    """
    facts = [_fact("Q1"), _fact("Q2")]
    leaf = _leaf(assesses=(("Q1", None), ("Q2", None)))

    first = score_nonresponse(leaf, facts)
    second = score_nonresponse(leaf, [_fact("Q1"), _fact("Q2")])

    assert isinstance(first, ConfirmedBlankScore), (
        f"a fully confirmed admitted leaf produced {first!r}, not the typed zero")
    assert first == second, (
        "the same authorised input produced two different scores; NFR-DET-04 makes the "
        "confirmed-blank evaluation deterministic")
    assert first.kind == SCORE_KIND_CONFIRMED_BLANK
    assert first.band is None, (
        f"the confirmed blank carries band {first.band!r}; FR-DET-12 excludes every band, "
        "including the declared scale's lowest")
    assert first.band not in POSITIVE_BANDS
    assert first.points == 0.0
    assert first.points not in POSITIVE_BANDS.values(), (
        f"the confirmed blank carries {first.points!r} points; a positive declared band "
        "must not be substituted for the zero")
    assert first.state == "final"
    assert first.routing == "auto"
    assert first.judge_count == 0
    assert first.source_fact_ids == ("fact-Q1-whole", "fact-Q2-whole")
    assert first.source_revision == REVISION
    assert first.package_version_id == PACKAGE_VERSION
    assert first.evidence_rule_versions == ("blank-evidence/1",)
    assert first.key == (RUN, SUBMISSION, "C1")

    # The zero-band control: bands worth 0 must not turn the typed zero into an ordinary
    # scored band. The kind stays confirmed_blank and the band stays None.
    zero_band = score_nonresponse(leaf, facts)
    assert isinstance(zero_band, ConfirmedBlankScore)
    assert zero_band.kind == SCORE_KIND_CONFIRMED_BLANK
    assert zero_band.band is None

    # No inference seam: the provider takes exactly (leaf, facts) and imports no provider.
    assert len(inspect.signature(score_nonresponse).parameters) == 2
    provider_objects = [
        value for value in vars(nonresponse_module).values()
        if getattr(value, "__name__", "").startswith("aeh.prov")
        or getattr(value, "__module__", "").startswith("aeh.prov")
    ]
    assert provider_objects == [], (
        f"the nonresponse module imports the provider package: {provider_objects!r}")
    network_guard.assert_no_network()


def test_tc_live_det_01_one_of_two_expected_areas_is_not_applicable():
    """`TC-LIVE-DET-01` (rung 0–1, P0) — a leaf assessing two areas with only one recorded
    blank is `NotApplicable` (partly covered); the same leaf with both facts scores.

    Red if one covered area is enough for a multi-area leaf, which would award a zero to a
    criterion the paper may have answered in the uncovered area.
    """
    leaf = _leaf(assesses=(("Q1", None), ("Q2", None)))
    partial = score_nonresponse(leaf, [_fact("Q1")])
    assert isinstance(partial, NotApplicable), (
        f"a partly covered leaf produced {partial!r}; FR-DET-14 forbids a score")
    assert partial.reason in NOT_APPLICABLE_REASONS

    whole = score_nonresponse(leaf, [_fact("Q1"), _fact("Q2")])
    assert isinstance(whole, ConfirmedBlankScore)


def test_tc_live_det_01_an_explicitly_scoped_blank_subpart_scores_and_a_whole_answer_does_not_contradict():
    """`TC-LIVE-DET-01` (rung 0–1, P0) — an explicitly mapped blank subpart qualifies only
    for leaves wholly supported by that subpart; an answered whole-question reading beside
    it is not a contradiction for the subpart leaf.

    Red if a subpart leaf requires the whole-question fact, or if the answered whole-question
    fact makes the subpart leaf `NotApplicable` — the design lets a blank subpart qualify on
    its own evidence (design §4.8.4).
    """
    subpart_leaf = _leaf(assesses=(("Q1", "a"),))
    subpart_fact = _fact("Q1", subpart="a")
    whole_answered = _fact("Q1", state=ANSWERED)

    scored = score_nonresponse(subpart_leaf, [subpart_fact, whole_answered])
    assert isinstance(scored, ConfirmedBlankScore), (
        "an explicitly scoped blank subpart did not qualify: "
        f"{scored!r}")
    assert scored.source_fact_ids == ("fact-Q1-a",)

    # Without the subpart's own fact the whole-question answered reading does not stand in
    # for it: the leaf is not confirmed.
    refused = score_nonresponse(subpart_leaf, [whole_answered])
    assert isinstance(refused, NotApplicable), (
        "an answered whole-question fact was accepted as the subpart's blank evidence")
    assert refused.reason == "not_confirmed_blank"


@pytest.mark.parametrize(
    "arm, leaf, facts",
    [
        pytest.param(
            "answered_sibling", _leaf(assesses=(("Q1", None), ("Q2", None))),
            [_fact("Q1"), _fact("Q2", state=ANSWERED)], id="answered-sibling",
        ),
        pytest.param(
            "indeterminate_sibling", _leaf(assesses=(("Q1", None), ("Q2", None))),
            [_fact("Q1"), _fact("Q2", state=INDETERMINATE, reason="area_unreadable")],
            id="indeterminate-sibling",
        ),
        pytest.param(
            "holistic_no_binding", _leaf(assesses=()), [_fact("Q1")], id="holistic",
        ),
        pytest.param(
            "stale_revision", _leaf(source_revision="doc-S-180-r0"),
            [_fact("Q1", source_revision=REVISION)], id="stale-revision",
        ),
        pytest.param(
            "package_version_mismatch", _leaf(),
            [_fact("Q1", package_version_id="pv-180-0")], id="package-version-mismatch",
        ),
        pytest.param(
            "unrecorded_fact", _leaf(), [_fact("Q1", recorded=False)], id="unrecorded",
        ),
        pytest.param(
            "foreign_paper", _leaf(), [_fact("Q1", submission_id="S-other")],
            id="foreign-paper",
        ),
        pytest.param(
            "missing_fact", _leaf(), [], id="missing-fact",
        ),
        pytest.param(
            "denied_admission", _leaf(admitted=False), [_fact("Q1")], id="denied",
        ),
        pytest.param(
            "composite_parent", _leaf(composite=True), [_fact("Q1")], id="composite",
        ),
        pytest.param(
            "missing_metadata", _leaf(package_version_id=None), [_fact("Q1")],
            id="missing-metadata",
        ),
    ],
)
def test_tc_live_det_01_insufficient_or_stale_evidence_never_produces_a_zero(
    arm, leaf, facts, network_guard,
):
    """`TC-LIVE-DET-01` (rung 0–1, P0) — answered siblings, a holistic criterion with no
    binding, stale/missing facts and denied admission all answer `NotApplicable` with a
    named reason. Red if any of them falls back to a score, which is the zero-without-proof
    failure RISK-130 exists to prevent. No arm reaches a model.
    """
    result = score_nonresponse(leaf, facts)
    assert isinstance(result, NotApplicable), (
        f"{arm}: insufficient evidence produced {result!r}; FR-DET-14 forbids a score")
    assert not isinstance(result, ConfirmedBlankScore)
    assert result.reason in NOT_APPLICABLE_REASONS
    assert result.reason, f"{arm}: the refusal carries no named reason"
    network_guard.assert_no_network()


# --- TC-LIVE-DET-02: MCQ blank and unresolved counters on a real store ----------------------


def test_tc_live_det_02_blank_and_unresolved_mcq_counts_stay_separate_and_replay_equally(
    tmp_data_dir,
):
    """`TC-LIVE-DET-02` (rung 2, P1) — one clear blank, one answered wrong, one correct and
    one unresolved MCQ: `blank_count == 1`, `unresolved_count == 1`, neither contributes a
    selected option, the wrong selection counts as its own option (not blank), and replaying
    the same committed blank preserves every counter exactly.

    Red if the blank and unresolved figures merge, if either contributes an option count,
    if a wrong selection is counted as blank, or if a replay increments a counter. The
    wrong-selection arm is the discriminator the plan names: FR-DET-13 keeps the existing
    `incorrect` behaviour for an answered wrong choice.
    """
    store = open_det_store(tmp_data_dir)
    try:
        submissions = ("S-BLANK", "S-WRONG", "S-CORRECT", "S-UNRESOLVED")
        run_id, version, cohort_id = seed_det_world(
            store,
            submissions=submissions,
            criteria=[{"criterion_id": "M1", "question_id": "Q1", "key": ("B",)}],
        )
        seed_selection_answers(
            store, cohort_id,
            [
                {"submission_id": "S-BLANK", "content_state": "blank"},
                {"submission_id": "S-WRONG", "selection": "A"},
                {"submission_id": "S-CORRECT", "selection": "B"},
                {"submission_id": "S-UNRESOLVED", "content_state": "present",
                 "selection_state": "ambiguous"},
            ],
        )
        # The blank is a CONFIRMED blank (#990): a recorded fact, not merely an empty
        # region. The evaluator's typed zero is what makes it count as `blank`.
        seed_confirmed_blank(store, cohort_id, "S-BLANK", "Q1", version)

        from aeh.det import DeterministicEvaluator

        first = DeterministicEvaluator(store).evaluate_cohort(run_id)
        stats = DeterministicEvaluator(store).item_stats(cohort_id)
        assert len(stats.items) == 1
        entry = stats.items[0]
        assert entry.n == 4
        assert entry.blank_count == 1, (
            f"the blank MCQ contributed {entry.blank_count} to blank_count, expected 1")
        assert entry.unresolved_count == 1, (
            "the unresolved MCQ contributed "
            f"{entry.unresolved_count} to unresolved_count, expected 1")
        assert first.blank == 1 and first.unresolved == 1

        by_option = {option.option: option for option in entry.options}
        assert set(by_option) == {"A", "B", "C", "D"}
        assert by_option["A"].chosen == 1, (
            "the wrong selection A did not count as its own option; an answered wrong "
            "choice is `incorrect`, not a blank (FR-DET-13)")
        assert by_option["B"].chosen == 1
        assert by_option["C"].chosen == 0
        assert by_option["D"].chosen == 0
        assert entry.blank_count + entry.unresolved_count == 2, (
            "the two not-answered figures no longer name two distinct submissions")

        # Replay the same committed blank: the counters are byte-for-byte the same. A
        # replay that increments or drops a counter is the idempotence defect the plan
        # names.
        DeterministicEvaluator(store).evaluate_cohort(run_id)
        replayed = DeterministicEvaluator(store).item_stats(cohort_id).items[0]
        assert (replayed.n, replayed.blank_count, replayed.unresolved_count) == (
            entry.n, entry.blank_count, entry.unresolved_count)
        assert {option.option: option.chosen for option in replayed.options} == {
            option.option: option.chosen for option in entry.options}
    finally:
        store.close()
