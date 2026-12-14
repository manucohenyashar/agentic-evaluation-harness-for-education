"""The decision-engine (Jev) path: which units qualify, the request, and the confidence gate."""

from __future__ import annotations

import json
import math
from decimal import Decimal
import re
from dataclasses import dataclass
from typing import Any

from aeh.prov import Decision, DecisionCapabilities, DecisionRequest

from .errors import IsolationViolation
from .request import assert_isolated, BandView, ScoringRequest
from .results import ScoringResult
from .assembly import _field_of
from aeh.orch import _env_float


# --- the driver (§3.10 Interfaces, the three methods verbatim) -----------------------------------


# --- the decision engine's pure half (Jev design delta §3.3, FR-JUDGE-23…29) --------------------
#
# Five pure functions turn one whitelisted `ScoringRequest` into a Jev request, decide whether
# the engine may answer it, and turn an answer into a verdict. No store, no provider, no clock:
# every property the design pins is asserted against values (NFR-JUDGE-08). Dispatch
# integration (pre-screen persistence, fallback, outage) is `ScoringWorker.dispatch`'s (#448).

#: `judge-prompt/7`: the `attempted` answer below this sends the unit to the LLM path (a
#: production default; the env knob lets a test box or a tuning pass move it).
JEV_ATTEMPTED_THRESHOLD = 0.5
JEV_ATTEMPTED_THRESHOLD_ENV = "HARNESS_JEV_ATTEMPTED_THRESHOLD"
#: `judge-prompt/7`: the `addressed_to_marker` answer at or above this sends the unit to the LLM
#: path, where the judges see the injection and mark it (`docs/prompts/jev-prompt.md`).
JEV_ADDRESSED_THRESHOLD = 0.5
JEV_ADDRESSED_THRESHOLD_ENV = "HARNESS_JEV_ADDRESSED_THRESHOLD"


#: FR-JUDGE-28's integrity flag on a decision-engine verdict: its `evidence_assessment` is the
#: engine-generated inventory, never judge reasoning (FR-JUDGE-29, CT-JUDGE-23).
DECISION_ENGINE_INVENTORY = "decision_engine_inventory"


_SPAN_LABELS = "abcdefghijklmnopqrstuvwxyz"


def _span_label(index: int) -> str:
    return _SPAN_LABELS[index]


def _max_span_relevance(decision: Decision) -> float:
    """The evidence confidence the owner asked for: the strongest own-evidence span's own
    P(relevant), or 0.0 when the request offered no spans.

    There is no separate "is the evidence sufficient" question (owner decision, 2026-12-07).
    It asked the engine to summarise the extraction — a second opinion about the inventory
    that disagreed with its own span answers (0.61 overall beside a 0.98 span) and made a
    decisive band answer look unsure. Sufficiency is now derived from the span answers the
    engine already gives: one confidently relevant span means the evidence is sufficient.
    """
    values = [float(answer.p_true) for key, answer in decision.answers.items()
              if key.startswith("cite_")]
    return max(values, default=0.0)


def is_decision_seat(unit: Any, run_config: Any) -> bool:
    """Whether this unit is the decision seat: the unit judged by the first member of the run's
    frozen panel, `RunConfig.panel[0]` (FR-JUDGE-23). The run row's `panel_config` is not used,
    because dropping a judge after an out-of-memory error can rewrite it and would turn an LLM arm
    into a second seat."""
    panel = getattr(run_config, "panel", ()) or ()
    if not panel:
        return False
    judge = _field_of(unit, "judge") or _field_of(unit, "judge_id")
    return bool(judge) and judge == panel[0].build_id


def _ordered_bands(request: ScoringRequest) -> tuple[BandView, ...]:
    return tuple(sorted(request.criterion.bands, key=lambda view: view.ordinal))


def decision_request(request: ScoringRequest, engine: Any, *,
                     layout: bool = False) -> DecisionRequest:
    """The `judge-prompt/7` decision-engine request for one unit, built only from the whitelisted
    scoring request (FR-JUDGE-24).

    A Score `band` over the declared bands in ordinal-ascending order, and one Noul
    `cite_<label>` per own-evidence span; sufficiency is derived from the citation answers
    (`_max_span_relevance`), never asked separately. Callers check `decision_eligibility`
    first; a request with no band set or more spans than labels is a caller defect here."""
    if not isinstance(request, ScoringRequest):
        raise TypeError(f"decision_request derives from a ScoringRequest, got {type(request).__name__}")
    assert_isolated(request)  # FR-JUDGE-25: before derivation, whoever the caller is
    bands = _ordered_bands(request)
    if len(bands) < 2:
        raise ValueError("decision_request needs a declared band set (check decision_eligibility first)")
    if len(request.evidence) > len(_SPAN_LABELS):
        raise ValueError("decision_request has more spans than labels (check decision_eligibility first)")
    from .docs_prompts import decision_request_v7

    return decision_request_v7(request, layout=layout)


#: The decision path's numeral scan (FR-JUDGE-25). A numeral counts only in a token with no
#: letter in it. A token is a run of letters, digits and `_ . , -`. So identifiers and version
#: strings (`C1`, `C1-2`, `level-2`, `qwen3.5-4b`, `gpt-4-0613`) are never numerals. Letter-free
#: tokens (`4`, `1-4`, `.5`, `2.5`, `10/10`'s digits) are. In content a numeral counts only
#: beside mark vocabulary. This is stricter than TC-PKG-09's pattern on ranges (`1-4`) and
#: leading-point decimals (`.5`), which TC-JUDGE-32 row (d) requires.
_DECISION_TOKEN = re.compile(r"[A-Za-z0-9_.,\-]+")


_DECISION_NUMERAL = re.compile(r"\d+(?:[.,]\d+)?")


_DECISION_MARK_CONTEXT = re.compile(
    r"points?\b|marks?\b|score\b|scale\b|maximum\b|max\b|out\s+of|%|/", re.IGNORECASE)


_DECISION_MARK_WINDOW = 24


def _offending_numeral(text: str, *, rubric: bool) -> str | None:
    for token in _DECISION_TOKEN.finditer(text):
        if re.search(r"[A-Za-z_]", token.group()):
            continue
        match = _DECISION_NUMERAL.search(token.group())
        if match is None:
            continue
        if rubric:
            return match.group()
        start = token.start() + match.start()
        window = text[max(0, start - _DECISION_MARK_WINDOW): start + len(match.group()) + _DECISION_MARK_WINDOW]
        if _DECISION_MARK_CONTEXT.search(window):
            return match.group()
    return None


def scan_decision_request(request: ScoringRequest, decision: DecisionRequest) -> None:
    """Check a `judge-prompt/7` decision request before it is sent (FR-JUDGE-25, CT-JUDGE-27):
    `assert_isolated` on the source request, then the ban on numerals in the rubric's scoring
    language. The preamble and every question's fixed wording are checked strictly; the worked
    examples are checked as content, so a planted "worth 4 out of 4" is caught while a legitimate
    "12 kg" is not.

    Not scanned, on purpose: the criterion and question fields carry the question's own prompt
    text and reference solution ("travels 60 km in 2 hours"; "60/2 = 30 km/h"), which are
    content that the LLM path renders unscanned too. Refusing them would make the engine
    refuse whole maths questions (NFR-SYS-14). The fenced submission is the student's own work,
    and letting its numerals refuse the unit would hand a student a lever over their own
    grading. Raises `IsolationViolation`; nothing may be dispatched after a raise."""
    assert_isolated(request)
    from .docs_prompts import _worked_examples, scan_surfaces

    surfaces: list[tuple[str, str, bool]] = list(scan_surfaces(request, decision))
    if request.criterion.exemplars:
        surfaces.append(("exemplars", _worked_examples(request), False))
    for where, text, rubric in surfaces:
        numeral = _offending_numeral(text, rubric=rubric)
        if numeral is not None:
            raise IsolationViolation(
                f"the decision request's {where} carries a score-denoting numeral {numeral!r} "
                f"(FR-JUDGE-03/25); nothing is dispatched")


@dataclass(frozen=True)
class Eligible:
    """The decision engine may answer this unit (FR-JUDGE-26)."""


@dataclass(frozen=True)
class Ineligible:
    """The unit goes straight to the LLM path, and `reason` is recorded (FR-JUDGE-26, FR-JUDGE-34).
    """

    reason: str


ELIGIBILITY_REASONS: tuple[str, ...] = ("no_band_set", "band_count", "too_many_spans", "context", "question_count")


def decision_eligibility(request: ScoringRequest, engine: Any,
                         capabilities: DecisionCapabilities, *,
                         layout: bool = False) -> Eligible | Ineligible:
    """Whether the decision engine may answer this unit (FR-JUDGE-26). Checked in this order,
    reporting the first failure: no declared band set; a band count outside 2..10; more evidence
    spans than `max_citation_questions`; an estimated context over 90% of the engine's window
    (`ceil(bytes / token_bytes_ratio)`, never truncated); more questions than the engine accepts.
    """
    bands = request.criterion.bands
    if not bands:
        return Ineligible("no_band_set")
    if not 2 <= len(bands) <= 10:
        return Ineligible("band_count")
    spans = len(request.evidence)
    if spans > engine.max_citation_questions or spans > len(_SPAN_LABELS):
        return Ineligible("too_many_spans")
    from .docs_prompts import decision_request_v7

    built = decision_request_v7(request, layout=layout)
    state, questions = built.state, built.questions
    question_bytes = sum(
        len(text.encode("utf-8"))
        for question in questions
        for text in (question.instructions, *(getattr(question, "levels", ()) or ()),
                     getattr(question, "when_true", None) or "",
                     getattr(question, "when_false", None) or ""))
    count = len(questions)
    estimated = math.ceil((len(state.encode("utf-8")) + question_bytes) / engine.token_bytes_ratio)
    if estimated > 0.9 * capabilities.max_context_tokens:
        return Ineligible("context")
    if count > capabilities.max_questions:
        return Ineligible("question_count")
    return Eligible()


@dataclass(frozen=True)
class Accepted:
    """The confidence gate passed; `result` is the decision engine's verdict (FR-JUDGE-27,
    FR-JUDGE-28)."""

    result: ScoringResult
    gate: float


@dataclass(frozen=True)
class BelowGate:
    """The confidence gate did not pass; the unit falls back to the LLM path (FR-JUDGE-27,
    FR-JUDGE-31)."""

    gate: float | None
    reason: str


def _inventory(decision: Decision, bands: tuple[BandView, ...], cited_labels: list[str]) -> str:
    """The verdict's evidence assessment for a decision-engine answer: deterministic, not prose,
    four decimal places, and naming the cited spans so it passes the span-reference check on
    substance (FR-JUDGE-29, FR-JUDGE-10).

    `evidence` is the strongest span answer — the evidence confidence (owner decision,
    2026-12-07); the retired sufficiency Noul's reading is not invented back."""
    band_answer = decision.answers["band"]
    probabilities = ", ".join(f"{view.band}={p:.4f}" for view, p in zip(bands, band_answer.probabilities))
    cited = ", ".join(f"span {label}" for label in cited_labels) if cited_labels else "none"
    return (f"engine: {decision.resolved_build}; cited: {cited}; "
            f"band probabilities: {probabilities}; evidence: {_max_span_relevance(decision):.4f}")


# --- FR-JUDGE-39: the confirming judge, recorded on the accepted pre-screen row ----------------

#: The pre-screen `reason` key when the seat's LLM judge gave the decision's band.
CONFIRMED_BY = "confirmed_by"
#: The pre-screen `reason` key when it gave another band.
UNCONFIRMED_BY = "unconfirmed_by"
#: The verdict's `prescreen_outcome` when the judge's band differed, so its verdict is the unit's.
UNCONFIRMED = "unconfirmed"


def prescreen_confirmation(reason: Any) -> "tuple[str, str, str] | None":
    """Read an accepted pre-screen row's `reason` as FR-JUDGE-39's confirmation:
    `(CONFIRMED_BY or UNCONFIRMED_BY, judge_id, band)`, or `None` when no confirming judge has
    answered (the knob was off, or the row predates FR-JUDGE-39)."""
    if not isinstance(reason, str) or not reason.startswith("{"):
        return None
    try:
        parsed = json.loads(reason)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    for kind in (CONFIRMED_BY, UNCONFIRMED_BY):
        entry = parsed.get(kind)
        if isinstance(entry, dict):
            return kind, str(entry.get("judge_id") or ""), str(entry.get("band") or "")
    return None


def gate_decision(decision: Decision, request: ScoringRequest, engine: Any, *,
                  judge_id: str = "", attempts: int = 1) -> Accepted | BelowGate:
    """Apply the confidence gate to a decision-engine answer (FR-JUDGE-27, FR-JUDGE-28). Pure. The
    gate is `c_band`, the engine's own confidence in the band it chose; the answer is accepted
    only if that is strictly above the engine's threshold and one band clearly has the highest
    probability. The band is that argmax, never a rounded `score` (ADR-22).

    The sufficiency Noul no longer exists (owner decision, 2026-12-07). The pre-screen's
    `sufficiency_p` and the verdict's `evidence_sufficient` are derived from the span answers:
    the strongest own-evidence span's P(relevant), with `evidence_sufficient = that ≥ 0.5`.
    The band answer alone gates. This is the reading the owner asked for: the evidence
    confidence is the max evidence confidence, never a separately guessed 0.61 beside a 0.98
    span, and it never overrides the engine's confidence in its own decision. Checking
    citations against the document still happens at dispatch, because it needs the store
    (FR-JUDGE-30)."""
    bands = _ordered_bands(request)
    band_answer = decision.answers["band"]
    c_band = float(band_answer.confidence)
    gate = c_band
    sufficiency_p = _max_span_relevance(decision)
    probabilities = list(band_answer.probabilities)
    peak = max(probabilities)
    top = [index for index, p in enumerate(probabilities) if p == peak]
    if len(top) != 1:
        return BelowGate(gate, "argmax_tie")
    # `judge-prompt/7` (`docs/prompts/jev-prompt.md`): a unit with no readable attempt, or with
    # text addressed to the marker, is not Jev's to settle. Both go to the LLM path, which reads
    # the whole answer and records why. Earlier requests carry neither key, so nothing changes.
    attempted = decision.answers.get("attempted")
    if attempted is not None and float(attempted.p_true) < _env_float(
            JEV_ATTEMPTED_THRESHOLD_ENV, JEV_ATTEMPTED_THRESHOLD, low=0.0, high=1.0):
        return BelowGate(gate, "not_attempted")
    addressed = decision.answers.get("addressed_to_marker")
    if addressed is not None and float(addressed.p_true) >= _env_float(
            JEV_ADDRESSED_THRESHOLD_ENV, JEV_ADDRESSED_THRESHOLD, low=0.0, high=1.0):
        return BelowGate(gate, "addressed_to_marker")
    if not Decimal(repr(gate)) > Decimal(engine.confidence_threshold):
        return BelowGate(gate, "below_threshold")
    ordinal = top[0]
    cite_threshold = float(engine.cite_threshold)
    cited_spans: list[Any] = []
    cited_labels: list[str] = []
    for index, span in enumerate(request.evidence):
        label = _span_label(index)
        answer = decision.answers.get(f"cite_{label}")
        if answer is not None and float(answer.p_true) >= cite_threshold:
            cited_spans.append(span)
            cited_labels.append(label)
    result = ScoringResult(
        work_id=request.work_id,
        judge_id=judge_id,
        band=bands[ordinal].band,
        band_ordinal=bands[ordinal].ordinal,
        self_confidence=c_band,
        cited_spans=tuple(cited_spans),
        uncited=not cited_spans,
        evidence_assessment=_inventory(decision, bands, cited_labels),
        evidence_sufficient=sufficiency_p >= 0.5,
        resolved_build=decision.resolved_build,
        attempts=attempts,
        integrity_flags=(DECISION_ENGINE_INVENTORY,),
        latency_ms=int(decision.latency_ms),
        scoring_engine="decision",
        engine_build=decision.resolved_build,
        prescreen_outcome="accepted",
    )
    return Accepted(result, gate)
