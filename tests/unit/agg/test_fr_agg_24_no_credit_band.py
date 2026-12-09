"""TC-AGG-37 — a no-credit band makes no evidence claim, so the evidence penalties do not
apply to it (FR-AGG-24, owner decision 2026-12-08).

The defect this pins: a class's empty answers (Q2 and Q3 for Luis Ortega in the 2026-12-08
live test) were marked **Low confidence** although all three graders agreed the answer was
empty and each reported `self_confidence` of 1.0. Every integrity signal was adverse —
there was no quote to verify, no evidence to find, nothing to extract — and each cap
(0.25) plus the uncited multiplier (0.80) and the holistic multiplier (0.95) pulled a
unanimous 1.0 down to 0.25–0.76, below the threshold, routing the cell to the teacher with
nothing to decide: the band was the 0-point band.

The rule: when the settled band awards no credit (`points == 0`), the cell claims the
answer is not there. An empty answer legitimately has no evidence, no quotation and no
extraction, so those signals are not adverse observations about the decision and neither
the caps nor the uncited multiplier apply. A band that **does** claim the answer is there
is capped exactly as before — RISK-01's guard is untouched.

Rung 0: `aggregate` is pure.
"""

from __future__ import annotations

import pytest

from tests.support.agg_vocabulary import (
    agg_config,
    band,
    criterion,
    signals,
    verdict,
)
from tests.support.impl import AGG_MODULE, require

_NO_CREDIT = criterion([band("None", 0, 0.0), band("Limited", 1, 1.0),
                        band("Adequate", 2, 2.0), band("Full", 3, 3.0)],
                       scoring_model="holistic")

#: Every signal adverse, exactly as an empty answer's row reads: no span verified, no
#: evidence present, sufficiency flagged, and the unmeasured extraction signals `None`.
_EMPTY_ANSWER_SIGNALS = signals(
    spans_verified=False,
    evidence_present=False,
    sufficiency_flag=True,
    ocr_overlap_risk=None,
    described_evidence=True,
    extractor_disagreement=None,
)


def _aggregate(verdicts, sig=None, crit=None):
    aggregate = require(AGG_MODULE, "aggregate", issue="#92")
    return aggregate(verdicts, crit or _NO_CREDIT, sig or _EMPTY_ANSWER_SIGNALS,
                     config=agg_config())


def _unanimous_none(*, self_confidence: float = 1.0, cited: bool = False):
    return [verdict("None", 0, cited=cited, self_confidence=self_confidence)
            for _ in range(3)]


def test_tc_agg_37_an_empty_answer_settles_final_and_is_not_queued():
    """Three graders unanimous on the 0-point band, every integrity signal adverse: the
    cell is final and routed auto, no cap fires, and the teacher is not sent a decision
    with nothing in it."""
    score = _aggregate(_unanimous_none())

    assert (score.state, score.routing) == ("final", "auto"), score
    assert score.band == "None" and score.points == 0.0, score
    assert score.caps_fired == (), score.caps_fired
    assert score.not_final_reason is None, score.not_final_reason
    assert score.confidence >= 0.90, score.confidence


def test_tc_agg_37_the_uncited_multiplier_does_not_penalise_an_empty_answer():
    """No citation exists for an empty answer, so the uncited multiplier cannot describe
    it. Without a confident majority (self-confidence below the threshold) the ordinary
    agreement path still settles the cell at a high figure."""
    score = _aggregate(_unanimous_none(self_confidence=0.60, cited=False))

    assert (score.state, score.routing) == ("final", "auto"), score
    assert score.caps_fired == (), score.caps_fired
    # The holistic multiplier still applies (the model's own conservatism); the evidence
    # penalties do not.
    assert score.confidence == pytest.approx(0.95), score.confidence


def test_tc_agg_37_a_no_credit_band_recomputes_from_its_stored_row():
    """The stored figure is reconstructible: `caps_fired` is empty and the base carries no
    evidence penalty, so the replay agrees with the aggregate (NFR-AGG-04)."""
    score = _aggregate(_unanimous_none())
    replay = require(AGG_MODULE, "recompute_confidence", issue="#92")
    row = {
        "judge_count": score.judge_count,
        "confidence_base": score.confidence_base,
        "caps_fired": "[]",
        "spans_verified": 0,
        "evidence_present": 0,
        "sufficiency_flag": 1,
        "ocr_overlap_risk": None,
        "described_evidence": 1,
        "extractor_disagreement": None,
    }

    assert replay(row, _NO_CREDIT) == pytest.approx(score.confidence)


def test_tc_agg_37_a_credit_band_is_still_capped_on_unverified_evidence():
    """RISK-01's guard is unchanged: the same panel on a band that awards credit, with the
    same adverse signals, is capped and routed — the no-credit scope is not a general
    exemption."""
    credit = [verdict("Full", 3, cited=False, self_confidence=1.0) for _ in range(3)]
    score = _aggregate(credit)

    assert score.points == 3.0, score
    assert score.routing == "queued", score
    assert score.confidence == pytest.approx(0.25), score.confidence
    assert "spans_verified" in score.caps_fired, score.caps_fired
