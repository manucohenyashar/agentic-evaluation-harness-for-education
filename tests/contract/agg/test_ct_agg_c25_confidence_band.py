"""Clause suite CS-AGG-BAND — `TC-AGG-38` and `TC-AGG-39` (issue #1081, T2).

`CT-AGG-25` (console visual design delta §6): `confidence_band(c, cell)` is `high` iff `c` is at
or above the auto-accept threshold `aggregate` applied to that cell. So every `routing=auto` cell
is `high`, and every `high` cell met its auto threshold. `FR-CONF-42` (ADR-69, decided by the
user 2026-12-10): `low` iff `c < ui_confidence_low_below` (default 0.60), `medium` otherwise,
`None` when there is no confidence.

The risk this suite holds (test plan RK-1, Critical, silent): a band computed from a threshold
of its own (the mockups' fixed 85%) shows "High 88%" on a holistic cell that routing sent to
review at 0.90, and the teacher skips a grade that needed them.

**Interface pinned here (written ahead of #1053).** The design names only
`confidence_band(confidence, cell)` in `M-AGG`. These cases call it as::

    confidence_band(confidence, cell, *, config=None, low_below=0.60) -> "high" | "medium" | "low" | None

- `config` is the same injected configuration `aggregate` takes (`auto_threshold_atomic`,
  `auto_threshold_holistic`, read with the module constants as defaults; `None` means the
  constants). CT-AGG-01's purity: the function reads no configuration beyond what is passed, so
  the M-CONF knob's resolved value reaches it as `low_below`.
- `cell` is the aggregated cell. The fields read are `scoring_model` (`"atomic"` or
  `"holistic"`, the criterion's), `settled_by` (`"jev"` for a decision-engine-final cell, as
  `CriterionScore.settled_by` records it), and, for a Jev-final cell, `gate_confidence` (the
  gate that made it final). The property cases pass every `CriterionScore` field plus the
  criterion's `scoring_model`.
- A confidence above 1 raises `ValueError`: `aggregate` can never produce one, so it is never
  silently banded. A **negative** confidence bands `low`, it does not raise. The test plan's
  first draft of TC-AGG-38 said -0.1 raises, but `aggregate` stores Krippendorff's alpha, which
  goes below zero when judges disagree more than chance: an ordinary 2-to-1 split such as
  ordinals [3, 3, 0] on five bands stores -0.2 (19 of this suite's 500 generated sets). A raise
  would crash the five grade reads on real cells; FR-CONF-42 says `low` iff confidence < the
  cut-off, and -0.2 is below it. The plan's line is corrected in the same PR.

If #1053 lands a different spelling, reconcile it in that PR by changing the one adapter
`_band` below, not the cases.

Isolation: TC-AGG-38 is rung 0 (a pure function over values). TC-AGG-39 is rung 2: the real
`aggregate()` over 500 generated verdict sets under three threshold configurations, then the
real `confidence_band`.
"""

from __future__ import annotations

import dataclasses
import random
from types import SimpleNamespace
from typing import Any

import pytest

from tests.support.agg_vocabulary import agg_config, band, criterion, signals
from tests.support.impl import AGG_MODULE, require

pytestmark = [pytest.mark.contract, pytest.mark.writtenahead]

_ISSUE = "#1053"

#: FR-CONF-42's default low-band cut-off, as fixture data (the knob's default).
_LOW_BELOW = 0.60


def _confidence_band():
    return require(AGG_MODULE, "confidence_band", issue=_ISSUE)


def _band(confidence: Any, cell: Any, *, config: Any = None,
          low_below: float = _LOW_BELOW) -> Any:
    """The one call site of the pinned interface (see the module docstring)."""
    return _confidence_band()(confidence, cell, config=config, low_below=low_below)


def _cell(scoring_model: str = "atomic", *, settled_by: str | None = None,
          gate_confidence: float | None = None) -> SimpleNamespace:
    return SimpleNamespace(scoring_model=scoring_model, settled_by=settled_by,
                           gate_confidence=gate_confidence)


_ATOMIC = _cell("atomic")
_HOLISTIC = _cell("holistic")


def _jev(gate: float) -> SimpleNamespace:
    return _cell("atomic", settled_by="jev", gate_confidence=gate)


# --- TC-AGG-38: band boundaries (FR-CONF-42, CT-AGG-25), rung 0 ------------------------------

#: The test plan's decision table (low_below = 0.60), row for row. "any" rows are run on
#: both an atomic and a holistic cell.
_DECISION_TABLE = [
    ("atomic at its threshold", _ATOMIC, 0.80, "high"),
    ("atomic just below", _ATOMIC, 0.7999, "medium"),
    ("holistic at its threshold", _HOLISTIC, 0.90, "high"),
    ("holistic just below", _HOLISTIC, 0.8999, "medium"),
    # The case a fixed 85% cut-off gets wrong: routing sends this cell to review.
    ("holistic 0.85", _HOLISTIC, 0.85, "medium"),
    ("Jev-final at its gate 0.91", _jev(0.91), 0.91, "high"),
    ("any (atomic) at the low cut-off", _ATOMIC, 0.60, "medium"),
    ("any (holistic) at the low cut-off", _HOLISTIC, 0.60, "medium"),
    ("any (atomic) just below the cut-off", _ATOMIC, 0.5999, "low"),
    ("any (holistic) just below the cut-off", _HOLISTIC, 0.5999, "low"),
    ("any (atomic) zero", _ATOMIC, 0.0, "low"),
    ("any (holistic) zero", _HOLISTIC, 0.0, "low"),
    ("any (atomic) null", _ATOMIC, None, None),
    ("any (holistic) null", _HOLISTIC, None, None),
    ("any (Jev) null", _jev(0.91), None, None),
    ("any (atomic) one", _ATOMIC, 1.0, "high"),
    ("any (holistic) one", _HOLISTIC, 1.0, "high"),
    # Derived from FR-CONF-42's "the Jev gate for a Jev-final cell": a lone decision verdict
    # settled at a gate below the atomic threshold is still auto, so it is high. An
    # implementation applying 0.80 to every atomic-model cell would call it medium.
    ("Jev-final at a gate below the atomic threshold", _jev(0.75), 0.75, "high"),
]


@pytest.mark.parametrize(
    ("cell", "confidence", "expected"),
    [pytest.param(cell, conf, exp, id=name) for name, cell, conf, exp in _DECISION_TABLE],
)
def test_tc_agg_38_band_boundaries(cell, confidence, expected):
    assert _band(confidence, cell) == expected, (
        f"confidence {confidence} on a {cell.scoring_model} cell "
        f"(settled_by={cell.settled_by}) must band {expected!r} (FR-CONF-42, CT-AGG-25)"
    )


@pytest.mark.parametrize(
    ("cell", "confidence", "config", "low_below", "expected"),
    [
        # The thresholds are the configured ones aggregate would apply, not literals.
        pytest.param(_ATOMIC, 0.85, agg_config(auto_threshold_atomic=0.90), _LOW_BELOW,
                     "medium", id="raised-atomic-threshold"),
        pytest.param(_ATOMIC, 0.72, agg_config(auto_threshold_atomic=0.70), _LOW_BELOW,
                     "high", id="lowered-atomic-threshold"),
        pytest.param(_HOLISTIC, 0.92, agg_config(auto_threshold_holistic=0.95), _LOW_BELOW,
                     "medium", id="raised-holistic-threshold"),
        # The low cut-off is the knob's value, not a literal 0.60.
        pytest.param(_ATOMIC, 0.65, None, 0.70, "low", id="raised-low-cut-off"),
        pytest.param(_ATOMIC, 0.55, None, 0.50, "medium", id="lowered-low-cut-off"),
    ],
)
def test_tc_agg_38_thresholds_come_from_the_injected_configuration(
        cell, confidence, config, low_below, expected):
    assert _band(confidence, cell, config=config, low_below=low_below) == expected


@pytest.mark.parametrize("confidence", [1.1, 1.0001])
@pytest.mark.parametrize("cell", [_ATOMIC, _HOLISTIC], ids=["atomic", "holistic"])
def test_tc_agg_38_confidence_above_one_is_refused(cell, confidence):
    with pytest.raises(ValueError):
        _band(confidence, cell)


@pytest.mark.parametrize("confidence", [-0.1, -0.2])
@pytest.mark.parametrize("cell", [_ATOMIC, _HOLISTIC], ids=["atomic", "holistic"])
def test_tc_agg_38_negative_agreement_confidence_bands_low(cell, confidence):
    """alpha below zero is a real stored confidence (a 2-to-1 split), so it bands low and never
    raises: the reads band every stored cell (FR-CONSOLE-110)."""
    assert _band(confidence, cell) == "low"


# --- TC-AGG-39: high ⇔ met the auto threshold, for every cell (CT-AGG-25), rung 2 -----------

_SETS = 500
_SEED = 1081

#: The three threshold configurations the case names: default, atomic 0.70, holistic 0.95.
_CONFIGS = {
    "default": None,
    "atomic-0.70": agg_config(auto_threshold_atomic=0.70),
    "holistic-0.95": agg_config(auto_threshold_holistic=0.95),
}

_SIGNAL_NAMES = ("spans_verified", "evidence_present", "sufficiency_flag",
                 "ocr_overlap_risk", "described_evidence", "extractor_disagreement")
_ADVERSE = {"spans_verified": False, "evidence_present": False}


def _verdict_sets() -> list[tuple[Any, list[Any], Any]]:
    """500 deterministic `(criterion, verdicts, signals)` triples spanning the routes:
    odd panels of 3 and 5 (auto or queued, confident majorities included), lone LLM
    judges (provisional), lone decision verdicts (Jev-final), adverse and unmeasured
    signals, uncited verdicts, atomic and holistic criteria."""
    rng = random.Random(_SEED)
    out = []
    for i in range(_SETS):
        band_count = rng.choice((2, 3, 4, 5))
        bands = [band(f"B{o}", o, float(o)) for o in range(band_count)]
        crit = criterion(bands, scoring_model=rng.choice(("atomic", "atomic", "holistic")),
                         criterion_id=f"C-{i}")
        kind = rng.random()
        if kind < 0.12:
            gate = round(rng.uniform(0.55, 0.99), 4)
            o = rng.randrange(band_count)
            verdicts = [SimpleNamespace(band=f"B{o}", ordinal=o, cited=True,
                                        self_confidence=gate, scoring_engine="decision",
                                        gate_confidence=gate)]
        else:
            size = 1 if kind < 0.2 else rng.choice((3, 3, 3, 5))
            centre = rng.randrange(band_count)
            verdicts = []
            for _ in range(size):
                o = centre if rng.random() < 0.75 else rng.randrange(band_count)
                verdicts.append(SimpleNamespace(
                    band=f"B{o}", ordinal=o, cited=rng.random() < 0.85,
                    self_confidence=round(rng.uniform(0.4, 1.0), 4)))
        overrides = {}
        for name in _SIGNAL_NAMES:
            roll = rng.random()
            if roll < 0.06:
                overrides[name] = None
            elif roll < 0.14:
                overrides[name] = _ADVERSE.get(name, True)
        out.append((crit, verdicts, signals(**overrides)))
    return out


def _cell_of(score: Any, crit: Any) -> SimpleNamespace:
    """Every `CriterionScore` field plus the criterion's scoring model."""
    values = ({f.name: getattr(score, f.name) for f in dataclasses.fields(score)}
              if dataclasses.is_dataclass(score) else dict(vars(score)))
    values["scoring_model"] = crit.scoring_model
    if score.settled_by == "jev":
        values.setdefault("gate_confidence", score.confidence)
    return SimpleNamespace(**values)


def _threshold_applied(score: Any, crit: Any, config: Any, gate: float | None) -> float:
    """The auto-accept threshold `aggregate` applied to this cell (FR-CONF-42): the Jev gate
    for a Jev-final cell, else the configured threshold for the criterion's scoring model."""
    if score.settled_by == "jev" and gate is not None:
        return gate
    defaults = agg_config()
    if crit.scoring_model == "holistic":
        return getattr(config, "auto_threshold_holistic", defaults.auto_threshold_holistic)
    return getattr(config, "auto_threshold_atomic", defaults.auto_threshold_atomic)


def _aggregate_all(config: Any):
    aggregate = require(AGG_MODULE, "aggregate", issue=_ISSUE)
    rows = []
    for crit, verdicts, sig in _verdict_sets():
        score = aggregate(verdicts, crit, sig, config=config)
        gate = getattr(verdicts[0], "gate_confidence", None) if len(verdicts) == 1 else None
        rows.append((crit, score, gate))
    return rows


def _violations(rows, config, band_of) -> list[str]:
    found = []
    for crit, score, gate in rows:
        if score.confidence is None:
            continue
        got = band_of(score.confidence, _cell_of(score, crit))
        threshold = _threshold_applied(score, crit, config, gate)
        if score.routing == "auto" and got != "high":
            found.append(f"{crit.criterion_id}: routing=auto at {score.confidence:.4f} "
                         f"(settled_by={score.settled_by}) banded {got!r}")
        if got == "high" and score.confidence < threshold:
            found.append(f"{crit.criterion_id}: high at {score.confidence:.4f} below the "
                         f"{threshold} threshold aggregate applied ({crit.scoring_model})")
    return found


@pytest.mark.parametrize("config_name", list(_CONFIGS))
def test_tc_agg_39_high_iff_met_the_auto_threshold(config_name):
    config = _CONFIGS[config_name]
    rows = _aggregate_all(config)

    # Non-vacuity: the generated sets reach every route the clause speaks about.
    routes = {score.routing for _, score, _ in rows}
    assert {"auto", "queued", "provisional"} <= routes, routes
    assert any(score.settled_by == "jev" for _, score, _ in rows)
    assert any(score.settled_by == "confident_majority" for _, score, _ in rows)

    violations = _violations(
        rows, config, lambda c, cell: _band(c, cell, config=config))
    assert not violations, (
        f"CT-AGG-25 broken under {config_name} ({len(violations)} cells):\n  "
        + "\n  ".join(violations[:20])
    )

    bands = {_band(score.confidence, _cell_of(score, crit), config=config)
             for crit, score, _ in rows if score.confidence is not None}
    assert {"high", "medium", "low"} <= bands, bands


def test_tc_agg_39_the_property_rejects_a_fixed_cut_off():
    """Negative control: the property must be able to fail. A band decoupled from routing —
    the mockups' fixed 85% — violates it on these same sets (a holistic cell at 0.85–0.90 is
    queued but would read high; an atomic cell at 0.80–0.85 is auto but would read medium)."""
    config = None
    rows = _aggregate_all(config)

    def fixed_85(c, cell):
        return "high" if c >= 0.85 else "medium" if c >= _LOW_BELOW else "low"

    assert _violations(rows, config, fixed_85), (
        "the generated sets cannot tell a fixed 85% band from the routing band, so the "
        "property above proves nothing"
    )


def test_tc_agg_39_raising_the_atomic_threshold_never_promotes_medium_to_high():
    """Metamorphic: aggregate and band each set at the default and at a raised
    `auto_threshold_atomic`; a cell that was medium never becomes high."""
    aggregate = require(AGG_MODULE, "aggregate", issue=_ISSUE)
    raised = agg_config(auto_threshold_atomic=0.90)
    promoted, demoted = [], 0
    for crit, verdicts, sig in _verdict_sets():
        before = aggregate(verdicts, crit, sig, config=None)
        after = aggregate(verdicts, crit, sig, config=raised)
        if before.confidence is None or after.confidence is None:
            continue
        band_before = _band(before.confidence, _cell_of(before, crit))
        band_after = _band(after.confidence, _cell_of(after, crit), config=raised)
        if band_before == "medium" and band_after == "high":
            promoted.append(f"{crit.criterion_id}: {before.confidence:.4f} -> "
                            f"{after.confidence:.4f}")
        if band_before == "high" and band_after != "high":
            demoted += 1
    assert not promoted, "raising the atomic threshold promoted medium to high:\n  " + \
        "\n  ".join(promoted[:20])
    # Non-vacuity: the raise does move some atomic cells out of high.
    assert demoted > 0
