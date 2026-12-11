"""M-AGG: combines a panel of judge verdicts into one criterion score (design §3.12).

The score's band is the median of the judges' bands, and points come from the band through the
package's one band-to-points mapping. Each score also carries a confidence figure: the panel's
agreement (Krippendorff's ordinal alpha) or, for a single judge, a prior for the band's
position, reduced by caps for uncited verdicts, holistic criteria and adverse integrity
signals. The confidence is a ranking figure, not a probability. M-AGG also decides whether a
cell should be escalated to more judges, and ranks criteria by how urgently they need review.

Files:
    errors.py         the errors this package raises
    settings.py       confidence thresholds, caps and escalation weights
    rows.py           tolerant reads of stored score rows and their integrity signals
    records.py        `CriterionScore`, the aggregated score
    agreement.py      Krippendorff's ordinal alpha and how an agreement figure is described
    aggregate.py      `aggregate`: a panel of verdicts in, one score out
    recompute.py      recomputing a stored score's confidence from the stored row alone
    schema.py         migrations and the SQL statements
    persistence.py    writing a score and recording a teacher's review
    metrics.py        per-criterion aggregation signals for a run
    escalation.py     `should_escalate` and the escalation ranking of criteria

Detailed design notes (the full original module description): `docs/code-notes/agg.md`.
"""

from __future__ import annotations

from aeh.pkg import points_for_band

from .errors import AggregateError, EmptyVerdictsError, EvenPanelError, PanelCorrelationError
from .settings import (
    AGG_AUTO_THRESHOLD_ATOMIC,
    AGG_AUTO_THRESHOLD_HOLISTIC,
    AGG_CAP_TABLE,
    AGG_CONFIDENT_MAJORITY_FINAL,
    AGG_ESCALATION_ANOMALY_SIGMA,
    AGG_ESCALATION_NO_DATA_WEIGHT,
    AGG_ESCALATION_OVERRIDE_RATE,
    AGG_ESCALATION_SELF_CONFIDENCE_WEIGHT,
    AGG_ESCALATION_SIGNAL_WEIGHT,
    AGG_ESCALATION_THRESHOLD,
    AGG_HOLISTIC_MULTIPLIER,
    AGG_JEV_FINAL_ON_ACCEPT,
    AGG_UNCITED_MULTIPLIER,
)
from .rows import adverse_signal_count
from .records import (
    CriterionScore,
    EVIDENCE_NOT_FOUND,
    GRADERS_DISAGREE,
    GRADERS_REFUSED,
    is_settled,
    MORE_GRADERS_UNAVAILABLE,
    not_final_reason_for,
    NOT_FINAL_REASONS,
    ONE_GRADER_UNSURE,
    QUOTE_NOT_VERIFIED,
    stored_not_final_reason,
)
from .agreement import describe_agreement, ordinal_alpha
from .aggregate import (
    aggregate,
    aggregate_even_panel_after_quarantine,
    CONFIDENT_MAJORITY_NOTE,
    EVEN_PANEL_AFTER_QUARANTINE,
    JEV_FINAL_NOTE,
    escalation_cannot_settle,
    is_confident_majority_final,
    is_jev_final,
)
from .recompute import recompute_confidence
from .schema import AGG_SIGNAL_STATEMENTS, AGG_STATEMENTS
from .persistence import record_review, write_score
from .metrics import (
    aggregation_signals,
    aggregation_stage_figures,
    AggregationSignals,
    AggregationStageFigures,
    NO_CONFIDENCE_REASON,
)
from .bands import (
    BAND_HIGH,
    BAND_LOW,
    BAND_MEDIUM,
    CONFIDENCE_BANDS,
    auto_threshold_for,
    confidence_band,
    criterion_thresholds,
)
from .settings import UI_CONFIDENCE_LOW_BELOW
from .escalation import (
    CriterionEscalationRank,
    EscalationDecision,
    rank_criteria_for_escalation,
    should_escalate,
)


__all__ = [
    # FR-CONF-42 / FR-CONSOLE-110 / CT-AGG-25: the one confidence band
    "BAND_HIGH",
    "BAND_LOW",
    "BAND_MEDIUM",
    "CONFIDENCE_BANDS",
    "UI_CONFIDENCE_LOW_BELOW",
    "auto_threshold_for",
    "confidence_band",
    "criterion_thresholds",
    "AGG_AUTO_THRESHOLD_ATOMIC",
    "AGG_AUTO_THRESHOLD_HOLISTIC",
    "AGG_CAP_TABLE",
    "AGG_ESCALATION_ANOMALY_SIGMA",
    "AGG_ESCALATION_OVERRIDE_RATE",
    "AGG_ESCALATION_NO_DATA_WEIGHT",
    "AGG_ESCALATION_SELF_CONFIDENCE_WEIGHT",
    "AGG_ESCALATION_SIGNAL_WEIGHT",
    "AGG_ESCALATION_THRESHOLD",
    "AGG_HOLISTIC_MULTIPLIER",
    "AGG_UNCITED_MULTIPLIER",
    "AggregateError",
    "CriterionEscalationRank",
    "CriterionScore",
    "EmptyVerdictsError",
    "EscalationDecision",
    "EVEN_PANEL_AFTER_QUARANTINE",
    "EvenPanelError",
    "aggregate_even_panel_after_quarantine",
    "PanelCorrelationError",
    "aggregate",
    "AGG_STATEMENTS",
    "AggregationSignals",
    "aggregation_signals",
    "aggregation_stage_figures",
    "AggregationStageFigures",
    "NO_CONFIDENCE_REASON",
    "describe_agreement",
    "ordinal_alpha",
    "rank_criteria_for_escalation",
    "adverse_signal_count",
    "recompute_confidence",
    "write_score",
    "should_escalate",
    # FR-AGG-20
    "AGG_JEV_FINAL_ON_ACCEPT",
    # FR-AGG-23
    "AGG_CONFIDENT_MAJORITY_FINAL",
    "CONFIDENT_MAJORITY_NOTE",
    "is_confident_majority_final",
    "escalation_cannot_settle",
    "EVIDENCE_NOT_FOUND",
    "GRADERS_DISAGREE",
    "GRADERS_REFUSED",
    "is_jev_final",
    "is_settled",
    "JEV_FINAL_NOTE",
    "MORE_GRADERS_UNAVAILABLE",
    "NOT_FINAL_REASONS",
    "not_final_reason_for",
    "ONE_GRADER_UNSURE",
    "QUOTE_NOT_VERIFIED",
    "stored_not_final_reason",
]
