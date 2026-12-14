"""The low-confidence band knob (FR-CONF-42, CT-CONF-28, ADR-69).

`ui_confidence_low_below` is a plain profile key, overridden by `HARNESS_UI_CONFIDENCE_LOW_BELOW`.
The value in force is, in order: the environment variable, then the config file key, then M-AGG's
declared default (`aeh.agg.settings.UI_CONFIDENCE_LOW_BELOW`, 0.60). It must lie strictly between
0 and the lowest auto-accept threshold in force, so `low` can never overlap `high`; anything else
is refused naming the key that supplied it and the range — never clamped.

It is a display knob, not a run knob: it is not frozen into `RunConfig`, and changing it changes
the band a read serves on its next call (TC-CONF-50). Settings reports it with its source.

Pure: the environment enters only through `effective_config`'s snapshot (`NFR-CONF-01`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from .agg_knobs import _source_words, resolve_agg_knobs
from .errors import ConfigurationError
from .orch_knobs import KNOB_SOURCE_CONFIG_FILE, KNOB_SOURCE_DEFAULT, KNOB_SOURCE_ENVIRONMENT

#: The config file's plain key.
UI_CONFIDENCE_LOW_BELOW_FILE_KEY = "ui_confidence_low_below"

#: The environment name (`HARNESS_` + the key, upper-cased).
UI_CONFIDENCE_LOW_BELOW_KEY = "HARNESS_UI_CONFIDENCE_LOW_BELOW"

#: Every environment key this module reads, for `environment_snapshot`.
UI_KEYS: tuple[str, ...] = (UI_CONFIDENCE_LOW_BELOW_KEY,)

#: The teacher-facing name (Settings › Grading thresholds). No keys, no ids (FR-UI-23).
UI_CONFIDENCE_LOW_BELOW_LABEL = "Low confidence below"


@dataclass(frozen=True)
class ResolvedLowBelow:
    """The low-band knob's value and where it came from (CT-CONF-28)."""

    key: str
    label: str
    value: float
    source: str

    def text(self) -> str:
        """The value as a percentage and its source in teacher words, e.g.
        *"60% (from the config file)"*."""
        percent = Decimal(str(self.value)) * 100
        return f"{percent.normalize():f}% ({_source_words(self.source)})"


def _default() -> float:
    from aeh.agg.settings import UI_CONFIDENCE_LOW_BELOW

    return UI_CONFIDENCE_LOW_BELOW


def _in_range(raw: Any, key: str, ceiling: float) -> float:
    """A number in (0, ceiling), or a refusal naming the key and the range."""
    refusal = (f"{key} must be a number greater than 0 and below the lowest auto-accept "
               f"threshold ({ceiling:g}); it is refused, not clamped.")
    if isinstance(raw, bool):
        raise ConfigurationError(refusal)
    try:
        value = Decimal(str(raw).strip())
    except InvalidOperation:
        raise ConfigurationError(refusal) from None
    if not value.is_finite() or value <= 0 or value >= Decimal(str(ceiling)):
        raise ConfigurationError(refusal)
    return float(value)


def resolve_ui_confidence_low_below(cfg: Mapping[str, Any] | None) -> ResolvedLowBelow:
    """The knob with its source, environment > config file > default (CT-CONF-28). The ceiling
    is the lower of the two auto-accept thresholds in force (`resolve_agg_knobs`), so the bands
    stay ordered whatever the thresholds are tuned to."""
    composed: Mapping[str, Any] = cfg if isinstance(cfg, Mapping) else {}
    knobs = resolve_agg_knobs(composed)
    ceiling = min(knobs.auto_threshold_atomic, knobs.auto_threshold_holistic)
    for key, source in ((UI_CONFIDENCE_LOW_BELOW_KEY, KNOB_SOURCE_ENVIRONMENT),
                        (UI_CONFIDENCE_LOW_BELOW_FILE_KEY, KNOB_SOURCE_CONFIG_FILE)):
        raw = composed.get(key)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        return ResolvedLowBelow(UI_CONFIDENCE_LOW_BELOW_FILE_KEY, UI_CONFIDENCE_LOW_BELOW_LABEL,
                                _in_range(raw, key, ceiling), source)
    return ResolvedLowBelow(UI_CONFIDENCE_LOW_BELOW_FILE_KEY, UI_CONFIDENCE_LOW_BELOW_LABEL,
                            _in_range(_default(), "the default low_below", ceiling),
                            KNOB_SOURCE_DEFAULT)
