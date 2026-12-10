"""TC-AGG-36 — a confident majority of the panel settles the cell (FR-AGG-23).

Owner decision (2026-12-07): "If Jev is over 80% confident we should trust Jev. … If the majority
of judges are confident above 80% we should trust them as well. If one judge is not confident
above 80% and the rest are above, we should use the majority vote and ignore the low-confidence
judge."

The rule: for an odd panel of three or more, when a strict majority reported `self_confidence`
above the cell's threshold **and** all of those judges named the same band, `aggregate` settles the
cell `final`/`auto` at the majority's weakest reported confidence. The adverse integrity signals
still record (`caps_fired` carries what bound), but they never veto a confident majority — this is
the declared exception to ADR-10's cap, alongside FR-AGG-20's Jev-final route. Everything else
falls through to the ordinary cap/agreement path unchanged.

Rung 0: `aggregate` is pure.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests.support.agg_vocabulary import (
    agg_config,
    band,
    criterion,
    panel,
    signals,
    verdict,
)
from tests.support.impl import AGG_MODULE, require

_FOUR_BAND = criterion([band("B0", 0, 0.0), band("B1", 1, 1.0), band("B2", 2, 3.0),
                        band("B3", 3, 6.0)])


def _aggregate(verdicts, sig=None):
    aggregate = require(AGG_MODULE, "aggregate", issue="#92")
    return aggregate(verdicts, _FOUR_BAND, sig or signals(), config=agg_config())


def test_tc_agg_36_a_confident_unanimous_panel_lifts_a_binding_extraction_quality_cap():
    """Row 1: three judges on one band, all above the threshold, with the extractor-disagreement
    cap that would otherwise hold the figure at 0.40. The majority is trusted, and the signal
    stays recorded on the row."""
    confident = [verdict("B3", 3, self_confidence=0.95) for _ in range(3)]
    score = _aggregate(confident, signals(extractor_disagreement=True))

    assert (score.state, score.routing) == ("final", "auto"), score
    assert score.settled_by == "confident_majority", score
    assert score.confidence == pytest.approx(0.95), score.confidence
    assert score.extractor_disagreement is True, "the outvoted signal is recorded, not erased"
    # No cap bound the STORED figure, so the row names none — and the figure replays alone.
    assert score.caps_fired == (), score.caps_fired
    replay = require(AGG_MODULE, "recompute_confidence", issue="#92")
    row = {
        "judge_count": score.judge_count,
        "confidence_base": score.confidence_base,
        "caps_fired": "[]",
        "spans_verified": 1,
        "evidence_present": 1,
        "sufficiency_flag": 0,
        "ocr_overlap_risk": 0,
        "described_evidence": 0,
        "extractor_disagreement": 1,
    }
    assert replay(row, _FOUR_BAND) == pytest.approx(0.95)


def test_tc_agg_36_a_fidelity_failure_is_never_outvoted():
    """RISK-01's guard: a unanimous, confident panel on UNVERIFIED evidence still caps and
    routes. The majority rule outvotes extraction-quality observations, never a failure of the
    evidence itself — forged span, absent evidence, OCR overlap or described evidence."""
    for field in ("spans_verified", "evidence_present", "ocr_overlap_risk", "described_evidence"):
        confident = [verdict("B3", 3, self_confidence=0.95) for _ in range(3)]
        score = _aggregate(confident, signals(**{field: True if field in
                                                ("ocr_overlap_risk", "described_evidence")
                                                else False}))
        assert score.settled_by is None, (field, score)
        assert score.routing != "auto", (field, score)
        assert score.confidence <= 0.5, (field, score.confidence)


def test_tc_agg_36_a_low_confidence_minority_is_outvoted():
    """Row 2: five judges, four on the top band above the threshold and one below it on the
    lowest band. The majority's band (already the median) is settled at the majority's weakest
    word; the low-confidence verdict is ignored for the vote."""
    confident = [verdict("B3", 3, self_confidence=0.90) for _ in range(4)]
    dissent = verdict("B0", 0, self_confidence=0.50)
    score = _aggregate(confident + [dissent], signals(extractor_disagreement=True))

    assert (score.state, score.routing) == ("final", "auto"), score
    assert score.settled_by == "confident_majority", score
    assert score.confidence == pytest.approx(0.90), score.confidence
    assert score.band == "B3" and score.judge_count == 5, score


def test_tc_agg_36_one_confident_judge_is_no_majority():
    """Row 3: three judges on one band, but only one above the threshold. The ordinary cap and
    agreement path governs — the extractor-disagreement cap holds and the cell routes."""
    verdicts = [verdict("B3", 3, self_confidence=0.90),
                verdict("B3", 3, self_confidence=0.50),
                verdict("B3", 3, self_confidence=0.50)]
    score = _aggregate(verdicts, signals(extractor_disagreement=True))

    assert score.settled_by is None, score
    assert score.confidence == pytest.approx(0.40), score.confidence
    assert score.routing == "queued", score


def test_tc_agg_36_confident_judges_on_different_bands_are_no_majority():
    """Row 4: two of three are above the threshold but name different bands — no band has a
    majority among the confident judges, so the ordinary path governs."""
    verdicts = [verdict("B3", 3, self_confidence=0.95),
                verdict("B0", 0, self_confidence=0.95),
                verdict("B3", 3, self_confidence=0.50)]
    score = _aggregate(verdicts, signals(extractor_disagreement=True))

    assert score.settled_by is None, score
    assert score.routing == "queued", score


def test_tc_agg_36_a_panel_without_reported_confidence_is_never_lifted():
    """Row 5: pre-delta verdicts carry no `self_confidence` at all. The rule cannot lift a cell
    whose judges never said how sure they were; the cap holds."""
    rows = [SimpleNamespace(band="B3", ordinal=3, cited=True) for _ in range(3)]
    score = _aggregate(rows, signals(extractor_disagreement=True))

    assert score.settled_by is None, score
    assert score.confidence == pytest.approx(0.40), score.confidence
    assert score.routing == "queued", score


def test_tc_agg_36_a_confident_dissenter_is_outvoted_by_the_confident_majority():
    """A five-judge cell like the live run's borderline one: three confident `change`, one
    confident `none`, one at exactly the threshold on `change` (not above it). The confident
    judges are a strict majority (4 of 5) and `change` holds 3 of those 4, so the majority vote
    settles the cell at the weakest confident `change` — the outvoted and the borderline judges
    are ignored."""
    verdicts = [verdict("B3", 3, self_confidence=0.90),
                verdict("B3", 3, self_confidence=0.85),
                verdict("B3", 3, self_confidence=0.80),
                verdict("B2", 2, self_confidence=0.88),
                verdict("B3", 3, self_confidence=0.84)]
    score = _aggregate(verdicts, signals(extractor_disagreement=True))

    assert (score.state, score.routing) == ("final", "auto"), score
    assert score.settled_by == "confident_majority", score
    assert score.band == "B3", score
    assert score.confidence == pytest.approx(0.84), score.confidence


def test_tc_agg_36_the_rule_never_lowers_the_ordinary_figure():
    """A fully favourable panel already reads α = 1.0; the rule's 0.90 majority confidence must
    not replace the higher ordinary figure."""
    verdicts = [verdict("B3", 3, self_confidence=0.90) for _ in range(3)]
    score = _aggregate(verdicts)

    assert score.confidence == pytest.approx(1.0), score.confidence
    assert score.settled_by == "confident_majority", score
    assert (score.state, score.routing) == ("final", "auto"), score


def test_tc_agg_36_a_minority_of_the_whole_panel_never_settles():
    """Amended 2026-12-09 (FR-AGG-23): the settling band needs a strict majority of the WHOLE
    panel. Two confident votes on one band out of five is a minority — the old reading counted
    a majority of the confident subset and let 2/5 settle a cell against three other verdicts.
    Three of five still settles."""
    two_of_five = [verdict("B3", 3, self_confidence=0.95) for _ in range(2)]
    two_of_five += [verdict("B1", 1, self_confidence=0.95),
                    verdict("B2", 2, self_confidence=0.40),
                    verdict("B2", 2, self_confidence=0.40)]
    score = _aggregate(two_of_five)
    assert score.settled_by != "confident_majority", score
    assert score.state != "final" or score.routing != "auto", score

    three_of_five = [verdict("B3", 3, self_confidence=0.95) for _ in range(3)]
    three_of_five += [verdict("B1", 1, self_confidence=0.95),
                      verdict("B1", 1, self_confidence=0.95)]
    settled = _aggregate(three_of_five)
    assert settled.settled_by == "confident_majority", settled
    assert (settled.state, settled.routing) == ("final", "auto"), settled
