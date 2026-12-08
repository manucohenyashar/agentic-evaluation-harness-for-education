"""Recomputing a stored score's confidence from the stored row alone."""

from __future__ import annotations

import json
from typing import Any

from .settings import AGG_CAP_TABLE
from .rows import (
    _AGG_FAVOURABLE,
    _RECORDED_SIGNAL_FIELDS,
    _row_value,
    _signal_adverse,
    _WRITTEN_SIGNAL_FIELDS,
)
from .aggregate import _band_position_prior


def _recorded_caps(raw: Any) -> "set[str] | None":
    """The caps a row records as having bound it (`caps_fired`, a JSON list), or None when the
    column predates the row (NULL) — the legacy case, replayed the old way."""
    if raw is None:
        return None
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("utf-8")
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except ValueError:
            return None
        raw = parsed
    if isinstance(raw, (list, tuple)):
        return {str(name) for name in raw}
    return None


def recompute_confidence(row: Any, criterion: Any, *, config: Any = None) -> float | None:
    """Recompute a stored score's confidence from the stored row alone (NFR-AGG-04).

    More detail: `docs/code-notes/agg.md`, section `recompute.py: recompute_confidence`.
    """
    caps = getattr(config, "caps", None) if config is not None else None
    cap_table = dict(AGG_CAP_TABLE) if caps is None else dict(caps)

    judge_count = _row_value(row, "judge_count")
    if judge_count is None:
        return None
    judge_count = int(judge_count)
    # The HLD §9.6 constraint is also the re-derivation's: 0 or odd. A
    # deterministic row (judge_count 0) has no confidence to re-derive; an even
    # panel is a failed write, not a figure.
    if judge_count <= 0 or judge_count % 2 == 0:
        return None

    base = _row_value(row, "confidence_base")
    if base is None and judge_count >= 3:
        # Legacy rows predate the base column: the stored agreement is the
        # criterion-declared alpha reading, exact wherever the panel reached
        # the declared top band (the two readings coincide there — and for any
        # panel whose spread never leaves the declared scale's top band).
        base = _row_value(row, "agreement")
    if base is None and judge_count == 1:
        ordinal = _row_value(row, "ordinal")
        if ordinal is not None:
            base = _band_position_prior(int(ordinal), int(criterion.band_count))
    if base is None:
        return None

    confidence = float(base)
    recorded = _recorded_caps(_row_value(row, "caps_fired"))
    if recorded is not None:
        # A row `write_score` wrote names exactly the caps that bound its stored figure
        # (`FR-AGG-15`), and a figure a rule replaced (FR-AGG-20's Jev-final,
        # FR-AGG-23's confident majority) records no caps at all. Replaying only the
        # recorded ones is what makes the re-derivation exact — an unfired cap must not
        # be invented back into the figure (NFR-AGG-04).
        for field in _RECORDED_SIGNAL_FIELDS + _WRITTEN_SIGNAL_FIELDS:
            if field not in recorded:
                continue
            if field == "evidence_present" and not getattr(
                criterion, "evidence_required", True
            ):
                continue
            cap = cap_table.get(field)
            if cap is not None:
                confidence = min(confidence, float(cap))
        return confidence
    # A legacy row (caps_fired is NULL — the column did not exist when it was written):
    # re-apply the adverse signals the old reading applied.
    fields = _RECORDED_SIGNAL_FIELDS
    for field in fields:
        if not _signal_adverse(_row_value(row, field), _AGG_FAVOURABLE[field]):
            continue
        # The same conditional cap the aggregator applied (§3.12): the row's
        # `evidence_present` caps only where the criterion requires evidence,
        # read fail-closed when the criterion does not declare the flag.
        if field == "evidence_present" and not getattr(
            criterion, "evidence_required", True
        ):
            continue
        cap = cap_table.get(field)
        if cap is not None:
            confidence = min(confidence, float(cap))
    return confidence
