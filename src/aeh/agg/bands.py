"""The confidence band of a graded cell (FR-CONF-42, FR-CONSOLE-110, CT-AGG-25, ADR-69).

One function names a cell's confidence `high`, `medium` or `low`, and every console read that
serves a confidence serves the band this function gives it. The band follows routing: `high`
means the cell met the auto-accept threshold that `aggregate` applied to it, so the meter and the
route can never disagree. The UI holds no threshold of its own (CT-UI-21).

- `high` ⇔ confidence ≥ the cell's auto-accept threshold: `auto_threshold_atomic` for an atomic
  criterion, `auto_threshold_holistic` for a holistic one, and the decision engine's own gate for
  a cell the engine decided alone (FR-AGG-20 records that gate as the cell's confidence).
- `low` ⇔ confidence < `low_below` (M-CONF's `ui_confidence_low_below`, default 0.60).
- `medium` otherwise; `None` when the cell has no confidence.

Pure: thresholds come from the `config` passed in (the run's frozen `AggKnobs`, or anything with
the same attribute names), read exactly as `aggregate` reads them, never from the environment
(CT-AGG-01).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from .settings import (
    AGG_AUTO_THRESHOLD_ATOMIC,
    AGG_AUTO_THRESHOLD_HOLISTIC,
    UI_CONFIDENCE_LOW_BELOW,
)

#: The four answers, in the order a teacher reads them.
BAND_HIGH = "high"
BAND_MEDIUM = "medium"
BAND_LOW = "low"
CONFIDENCE_BANDS: tuple[str, ...] = (BAND_HIGH, BAND_MEDIUM, BAND_LOW)


def _field(cell: Any, name: str, default: Any = None) -> Any:
    if cell is None:
        return default
    if isinstance(cell, Mapping):
        return cell.get(name, default)
    try:
        return cell[name]  # a sqlite3.Row or any keyed row
    except (KeyError, IndexError, TypeError):
        return getattr(cell, name, default)


def _unit_interval(value: Any, what: str, *, lowest: float = 0.0) -> float:
    """A number in [lowest, 1], or `ValueError`: an out-of-range figure is never silently
    banded."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what} must be a number in [{lowest:g}, 1], got {value!r}.")
    number = float(value)
    if math.isnan(number) or number < lowest or number > 1.0:
        raise ValueError(f"{what} must be a number in [{lowest:g}, 1], got {value!r}.")
    return number


#: The lowest confidence `aggregate` can store. The base is Krippendorff's ordinal alpha, which
#: is negative when a panel disagrees more than chance (ordinals [3, 3, 0] on five bands store
#: -0.2); a negative figure is a real, very low confidence and bands `low`, never an error.
LOWEST_CONFIDENCE = -1.0


def is_decision_final(cell: Any) -> bool:
    """Whether the decision engine settled the cell alone (FR-AGG-20). A score carries
    `settled_by="jev"`; a stored row is recognised by its shape — one verdict, `final`/`auto`,
    which no other path produces (FR-AGG-07, `is_jev_final`)."""
    settled_by = _field(cell, "settled_by")
    if settled_by is not None:
        return settled_by == "jev"
    judge_count = _field(cell, "judge_count")
    try:
        judges = int(judge_count) if judge_count is not None else None
    except (TypeError, ValueError):
        judges = None
    return (judges == 1 and _field(cell, "state") == "final"
            and _field(cell, "routing") == "auto")


def auto_threshold_for(cell: Any, config: Any = None) -> float:
    """The auto-accept threshold `aggregate` applied to this cell.

    For a decision-final cell that is the engine's gate: the cell's `gate_confidence` when it
    carries one, else its confidence, which FR-AGG-20 sets to the gate. Otherwise the run's
    atomic or holistic threshold by the criterion's `scoring_model` (atomic when undeclared, as
    `aggregate` reads it). A cell that already carries its `auto_threshold` (from
    `criterion_thresholds`) uses that figure."""
    if is_decision_final(cell):
        gate = _field(cell, "gate_confidence")
        if gate is None:
            gate = _field(cell, "confidence")
        if gate is not None:
            return _unit_interval(gate, "the decision gate", lowest=LOWEST_CONFIDENCE)
    given = _field(cell, "auto_threshold")
    if given is not None:
        return _unit_interval(given, "auto_threshold")
    if config is not None:
        atomic = getattr(config, "auto_threshold_atomic", AGG_AUTO_THRESHOLD_ATOMIC)
        holistic = getattr(config, "auto_threshold_holistic", AGG_AUTO_THRESHOLD_HOLISTIC)
    else:
        atomic, holistic = AGG_AUTO_THRESHOLD_ATOMIC, AGG_AUTO_THRESHOLD_HOLISTIC
    scoring_model = _field(cell, "scoring_model", "atomic") or "atomic"
    return float(holistic if scoring_model == "holistic" else atomic)


def confidence_band(
    confidence: Any, cell: Any = None, *, config: Any = None, low_below: float | None = None,
) -> str | None:
    """The cell's band: `high`, `medium`, `low`, or `None` when there is no confidence.

    `cell` supplies what decides the threshold (`scoring_model`, and the decision-final shape or
    `settled_by`); `config` the run's thresholds; `low_below` the resolved low-band knob (default
    `UI_CONFIDENCE_LOW_BELOW`). A confidence above 1, below -1 or not a number raises
    `ValueError`; a negative one (panel disagreement beyond chance) bands `low`."""
    if confidence is None:
        return None
    value = _unit_interval(confidence, "confidence", lowest=LOWEST_CONFIDENCE)
    floor = UI_CONFIDENCE_LOW_BELOW if low_below is None else _unit_interval(
        low_below, "low_below")
    if value >= auto_threshold_for(cell, config):
        return BAND_HIGH
    if value < floor:
        return BAND_LOW
    return BAND_MEDIUM


def criterion_thresholds(criteria: Any, config: Any = None) -> dict[str, float]:
    """Each criterion's auto-accept threshold under `config`, keyed by `criterion_id`.

    The scoring model stays M-AGG's to read (CT-AGG-09: a consumer never branches on it): a read
    that bands many cells takes this map once, from the run's package criteria, and hands each
    cell its figure as `auto_threshold`. `criteria` is any iterable of rows carrying
    `criterion_id` and the criterion's scoring model."""
    thresholds: dict[str, float] = {}
    for row in criteria or ():
        criterion_id = _field(row, "criterion_id")
        if criterion_id is None:
            continue
        thresholds[str(criterion_id)] = auto_threshold_for(
            {"scoring_model": _field(row, "scoring_model") or "atomic"}, config)
    return thresholds
