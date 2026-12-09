"""The `judge-prompt/7` request contract: prompts from `docs/grading`, and their replies.

A run whose frozen `prompt_template_v` is `GRADING_PROMPT_VERSION` sends the prompts written in
`docs/grading/*.md` (read by `grading_prompts`). Every earlier version renders exactly as
before, byte for byte, so recorded fixtures keyed on those prompts keep replaying.

Panel and escalation judges get three messages: the doc's system prompt (as a `system` message),
the trusted half of the doc's per-criterion message, and the fenced student block last. Their
reply is the doc's JSON (`conditions`, `band`, `runner_up_band`, `review_reasons`,
`self_confidence`, and `boundary_note` from an escalation judge). It maps onto the verdict the
rest of the pipeline already stores, with no schema change:

- the quotes of met conditions become the cited spans, located in the answer by their words
  (the doc: "Do not give offsets. Software locates each quote in the answer");
- `evidence_assessment` is a deterministic inventory of the conditions, the runner-up band, the
  review reasons and the boundary note, so it is never free prose;
- `evidence_sufficient` is true when the reply quotes evidence, or chose the lowest band (which
  needs none).

The criteria carry no separate yes/no conditions today, so the Conditions field is omitted and,
as both judge prompts say, each band is one condition named by the band.

Jev's request is the doc's preamble and state template with these questions: `attempted`,
`addressed_to_marker`, the band question (wire key `band`, the doc's `band_check`) and one span
question per extracted span (wire key `cite_<letter>`). The doc's no-conditions rule would send
no span questions; they are kept, with the criterion as the condition, because without them
every Jev verdict is uncited and a confident, confirmed Jev cell would be held for review. The
wire keys are kept from the earlier contract (the doc allows mapping its field names) because
the pre-screen row, its replay and the console read them.

Deviation from the docs, on purpose: the fence tag carries no per-request random suffix. A
random tag would change every request's fixture key and break the shared prefix of a batch.
Any fence tag inside the student's text is escaped instead, which is the defence the doc's
suffix exists for.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from aeh.ingest import UNTRUSTED_CLOSE, UNTRUSTED_OPEN
from aeh.prov import (
    DecisionRequest,
    MalformedResponseError,
    NoulQuestion,
    PromptPayload,
    ScoreQuestion,
    json_from_reply,
)

from .grading_prompts import GradingPrompts, grading_prompts
from .request import ScoringRequest

#: The frozen `prompt_template_v` that selects this contract (declared beside the earlier
#: versions in `aeh.ingest.layout_text`).
from aeh.ingest.layout_text import GRADING_PROMPT_VERSION  # noqa: E402

#: The payload field names. The system prompt rides in a field named `system`, which the live
#: provider sends as a `system`-role message. The student block is last (FR-JUDGE-07).
SYSTEM_FIELD = "system"
REQUEST_FIELD = "grading_request"
ANSWER_FIELD = "student_answer"
DOCS_PROMPT_FIELD_NAMES: tuple[str, ...] = (SYSTEM_FIELD, REQUEST_FIELD, ANSWER_FIELD)

_SPAN_LETTERS = "abcdefghijklmnopqrstuvwxyz"

#: The review reasons a judge may give (both judge prompts list the same four).
REVIEW_REASONS: tuple[str, ...] = (
    "injection_suspected", "contradictory_answer", "unclear_text_decisive", "rubric_gap")

#: An injection the judge reported is a safety case: the verdict's confidence is held at or below
#: this, so it can never count toward a confident majority or settle a cell alone. The other
#: three reasons are recorded and left to the judge's own confidence, which both prompts tell it
#: to lower for exactly those cases.
INJECTION_CONFIDENCE_CEILING = 0.5

_VERDICTS = ("met", "not_met", "unclear")


# --- escaping the fence ----------------------------------------------------------------------------

_FENCE_TAG = re.compile(r"<\s*(/?)\s*untrusted_student_content\s*>", re.IGNORECASE)


def escape_student_text(text: str) -> str:
    """Neutralise anything in the student's words that would open or close the fence: every
    `<untrusted_student_content>`-like tag, in any case or spacing, becomes `<\\/...>`-escaped
    text that no reader takes for the harness's own tag."""
    return _FENCE_TAG.sub(lambda m: "<\\/untrusted_student_content>" if m.group(1)
                          else "<\\untrusted_student_content>", text)


# --- the shared field values ----------------------------------------------------------------------


def _span_text(span: Any, layout: bool) -> str:
    from .prompt import _offered_span

    record = _offered_span(span, layout)
    text = record.get("text") if isinstance(record, dict) else None
    return text if isinstance(text, str) else json.dumps(record, sort_keys=True)


def _evidence_lines(request: ScoringRequest, layout: bool) -> str:
    lines = [f"[{_SPAN_LETTERS[i]}] {_span_text(span, layout)}"
             for i, span in enumerate(request.evidence[: len(_SPAN_LETTERS)])]
    for entry in request.dependency_evidence:
        lines.extend(f"[parent criterion {entry.criterion_id}] {_span_text(span, layout)}"
                     for span in entry.spans)
    return escape_student_text("\n".join(lines))


def _bands_lines(request: ScoringRequest) -> str:
    bands = sorted(request.criterion.bands, key=lambda view: view.ordinal)
    return "\n".join(f"{view.band}: {view.descriptor}" if view.descriptor else view.band
                     for view in bands)


def _worked_examples(request: ScoringRequest) -> str:
    return "\n".join(f'"{view.text}" -> {view.band}'
                     for view in request.criterion.exemplars if view.text)


def _common_values(request: ScoringRequest, layout: bool) -> dict[str, str | None]:
    return {
        "criterion": request.criterion.text,
        "question": request.question.prompt_text,
        "source_material": None,
        "reference_solution": request.question.reference_solution,
        "conditions": None,
        "evidence": _evidence_lines(request, layout),
        "submission": escape_student_text(request.submission_text),
    }


# --- the panel and escalation judges ---------------------------------------------------------------


def judge_payload(request: ScoringRequest, *, escalation: bool = False, layout: bool = True,
                  prompts: GradingPrompts | None = None) -> PromptPayload:
    """The prompt for one panel judge (or, with `escalation`, one escalation judge)."""
    if not isinstance(request, ScoringRequest):
        raise TypeError(f"judge_payload renders a ScoringRequest, got {type(request).__name__}")
    prompts = prompts or grading_prompts()
    values = _common_values(request, layout)
    values["bands"] = _bands_lines(request)
    values["worked_examples"] = _worked_examples(request)
    trusted, block = prompts.judge_message.render_parts(values)
    system = prompts.escalation_system if escalation else prompts.judge_system
    return PromptPayload(fields=((SYSTEM_FIELD, system), (REQUEST_FIELD, trusted),
                                 (ANSWER_FIELD, block)))


@dataclass(frozen=True)
class DocsVerdict:
    """One parsed `judge-prompt/7` reply, before its quotes are located in the document."""

    band: str
    band_ordinal: int
    self_confidence: float
    quotes: tuple[str, ...]
    conditions: tuple[dict, ...]
    runner_up_band: str | None
    review_reasons: tuple[str, ...]
    boundary_note: str | None
    lowest_band: bool


_REQUIRED_KEYS = ("conditions", "band", "runner_up_band", "review_reasons", "self_confidence")
_OPTIONAL_KEYS = ("boundary_note",)


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MalformedResponseError(f"judge reply {where} must be a number, got {value!r}")
    number = float(value)
    if not 0.0 <= number <= 1.0:
        raise MalformedResponseError(f"judge reply {where} must be between 0 and 1, got {number}")
    return number


def _declared_band(request: ScoringRequest, value: Any, where: str) -> Any:
    """The declared band a reply names, matched after trimming and ignoring case (the escalation
    doc's band-name rule, applied to every judge). None is refused."""
    if not isinstance(value, str) or not value.strip():
        raise MalformedResponseError(f"judge reply {where} must be a declared band name, got {value!r}")
    wanted = value.strip().casefold()
    matches = [view for view in request.criterion.bands if view.band.strip().casefold() == wanted]
    if len(matches) != 1:
        raise MalformedResponseError(
            f"judge reply {where} {value!r} is outside the criterion's declared set "
            f"{sorted(view.band for view in request.criterion.bands)} (CT-JUDGE-11)")
    return matches[0]


def parse_judge_reply(text: str, request: ScoringRequest) -> DocsVerdict:
    """Parse and check one reply. A fenced or prefaced JSON object is read as its JSON (the
    escalation doc's "repair before discarding"). Every refusal is a `MalformedResponseError`,
    the strike the dispatch loop already counts; nothing is repaired into a different verdict."""
    try:
        reply = json_from_reply(text)
    except json.JSONDecodeError as error:
        raise MalformedResponseError(f"judge reply is not valid JSON: {error}") from error
    if not isinstance(reply, dict):
        raise MalformedResponseError(f"judge reply is not a JSON object: {type(reply).__name__}")
    missing = [key for key in _REQUIRED_KEYS if key not in reply]
    extra = sorted(set(reply) - set(_REQUIRED_KEYS) - set(_OPTIONAL_KEYS))
    if missing or extra:
        raise MalformedResponseError(
            f"judge reply keys {list(reply)} do not match the reply format "
            f"(missing {missing}, unexpected {extra})")
    view = _declared_band(request, reply["band"], "band")
    runner = reply["runner_up_band"]
    runner_name = None if runner is None else _declared_band(request, runner, "runner_up_band").band
    raw_conditions = reply["conditions"]
    if not isinstance(raw_conditions, list):
        raise MalformedResponseError("judge reply conditions must be a list")
    conditions: list[dict] = []
    quotes: list[str] = []
    for index, entry in enumerate(raw_conditions):
        where = f"conditions[{index}]"
        if not isinstance(entry, dict):
            raise MalformedResponseError(f"judge reply {where} must be an object")
        verdict = entry.get("verdict")
        if verdict not in _VERDICTS:
            raise MalformedResponseError(f"judge reply {where}.verdict must be one of {_VERDICTS}, got {verdict!r}")
        quote = entry.get("quote", "")
        if quote is None:
            quote = ""
        if not isinstance(quote, str):
            raise MalformedResponseError(f"judge reply {where}.quote must be a string")
        confidence = _number(entry.get("confidence"), f"{where}.confidence")
        condition_id = entry.get("id")
        if not isinstance(condition_id, str):
            raise MalformedResponseError(f"judge reply {where}.id must be a string")
        conditions.append({"id": condition_id, "verdict": verdict, "quote": quote,
                           "confidence": confidence})
        if verdict == "met" and quote.strip() and quote not in quotes:
            quotes.append(quote)
    reasons = reply["review_reasons"]
    if not isinstance(reasons, list) or not all(isinstance(r, str) for r in reasons):
        raise MalformedResponseError("judge reply review_reasons must be a list of strings")
    unknown = sorted(set(reasons) - set(REVIEW_REASONS))
    if unknown:
        raise MalformedResponseError(f"judge reply review_reasons {unknown} are not declared reasons")
    note = reply.get("boundary_note")
    if note is not None and not isinstance(note, str):
        raise MalformedResponseError("judge reply boundary_note must be a string")
    confidence = _number(reply["self_confidence"], "self_confidence")
    if "injection_suspected" in reasons:
        confidence = min(confidence, INJECTION_CONFIDENCE_CEILING)
    lowest = min(view_.ordinal for view_ in request.criterion.bands)
    return DocsVerdict(
        band=view.band, band_ordinal=view.ordinal, self_confidence=confidence,
        quotes=tuple(quotes), conditions=tuple(conditions), runner_up_band=runner_name,
        review_reasons=tuple(dict.fromkeys(reasons)), boundary_note=note,
        lowest_band=view.ordinal == lowest)


def quote_citation(quote: str) -> dict:
    """A quote as a citation the gate locates by its words: it carries no real offsets, so
    byte verification fails and the gate re-anchors it to the quote's unique occurrence in the
    answer (FR-JUDGE-40), or refuses it."""
    return {"start": 0, "end": 0, "text": quote}


def evidence_inventory(verdict: DocsVerdict, located: int, unlocated: int) -> str:
    """The verdict's `evidence_assessment`: a deterministic inventory, never prose."""
    parts = []
    for entry in verdict.conditions:
        quoted = f' quote "{entry["quote"]}"' if entry["quote"] else ""
        parts.append(f'{entry["id"]}={entry["verdict"]} ({entry["confidence"]:.2f}){quoted}')
    reasons = ", ".join(verdict.review_reasons) or "none"
    text = (f"conditions: {'; '.join(parts) or 'none'}; band: {verdict.band}; "
            f"runner-up: {verdict.runner_up_band or 'none'}; review reasons: {reasons}; "
            f"quotes located: {located}, not located: {unlocated}")
    if verdict.boundary_note:
        text += f"; boundary: {verdict.boundary_note}"
    return text


# --- the decision engine (Jev) ---------------------------------------------------------------------

#: Jev's extra yes/no questions. Wire keys: lowercase letters and underscores (FR-PROV-17).
ATTEMPTED_KEY = "attempted"
ADDRESSED_KEY = "addressed_to_marker"


def decision_state(request: ScoringRequest, *, layout: bool = True,
                   prompts: GradingPrompts | None = None) -> str:
    """The decision request's state: the doc's preamble and state template, filled."""
    prompts = prompts or grading_prompts()
    values = _common_values(request, layout)
    values["preamble"] = prompts.jev.preamble
    return prompts.jev.state.render(values)


def _band_level(view: Any) -> str:
    return f"{view.band}: {view.descriptor}" if view.descriptor else view.band


def decision_questions(request: ScoringRequest, *, prompts: GradingPrompts | None = None
                       ) -> tuple[Any, ...]:
    """The questions, in the doc's order: attempted, addressed_to_marker, the band, the spans."""
    prompts = prompts or grading_prompts()
    jev = prompts.jev
    bands = tuple(sorted(request.criterion.bands, key=lambda view: view.ordinal))
    questions: list[Any] = [
        NoulQuestion(ATTEMPTED_KEY, jev.attempted.instructions,
                     jev.attempted.when_true, jev.attempted.when_false),
        NoulQuestion(ADDRESSED_KEY, jev.addressed_to_marker.instructions,
                     jev.addressed_to_marker.when_true, jev.addressed_to_marker.when_false),
        ScoreQuestion("band", jev.band_check, tuple(_band_level(view) for view in bands)),
    ]
    for index in range(len(request.evidence)):
        letter = _SPAN_LETTERS[index]
        questions.append(NoulQuestion(f"cite_{letter}",
                                      jev.span_instructions(letter, request.criterion.text)))
    return tuple(questions)


def decision_request_v7(request: ScoringRequest, *, layout: bool = True,
                        prompts: GradingPrompts | None = None) -> DecisionRequest:
    """The whole decision request for one unit."""
    prompts = prompts or grading_prompts()
    return DecisionRequest(decision_state(request, layout=layout, prompts=prompts),
                           decision_questions(request, prompts=prompts))


def scan_surfaces(request: ScoringRequest, decision: DecisionRequest,
                  prompts: GradingPrompts | None = None) -> list[tuple[str, str, bool]]:
    """What the numeral scan reads on a `judge-prompt/7` decision request, as
    `(where, text, rubric_strict)`. The preamble and every question's fixed wording are read
    strictly. A span question's criterion text is not: it is the criterion's own wording, which
    the state carries unscanned on every path (`scan_decision_request`'s docstring), so it is
    removed before the span question is scanned."""
    prompts = prompts or grading_prompts()
    surfaces: list[tuple[str, str, bool]] = [("preamble", prompts.jev.preamble, True)]
    criterion_text = request.criterion.text
    for question in decision.questions:
        instructions = question.instructions
        if question.key.startswith("cite_") and criterion_text:
            instructions = instructions.replace(criterion_text, "")
        surfaces.append((f"question {question.key}", instructions, True))
        for level in getattr(question, "levels", ()) or ():
            surfaces.append((f"question {question.key} level", level, True))
        for side in ("when_true", "when_false"):
            text = getattr(question, side, None)
            if text:
                surfaces.append((f"question {question.key} {side}", text, True))
    return surfaces


def merged_citations(decision_spans: tuple, judge_spans: tuple) -> tuple:
    """The decision's own cited spans followed by the confirming judge's, without repeats (by
    offsets). Both sets were verified against the document before they got here."""
    seen: set[tuple[Any, Any]] = set()
    merged: list[Any] = []
    for span in (*decision_spans, *judge_spans):
        start = span.get("start") if isinstance(span, dict) else getattr(span, "start", None)
        end = span.get("end") if isinstance(span, dict) else getattr(span, "end", None)
        if (start, end) in seen:
            continue
        seen.add((start, end))
        merged.append(span)
    return tuple(merged)


def is_docs_version(version: Any) -> bool:
    return version == GRADING_PROMPT_VERSION


__all__ = [
    "ADDRESSED_KEY", "ATTEMPTED_KEY", "DOCS_PROMPT_FIELD_NAMES", "DocsVerdict",
    "GRADING_PROMPT_VERSION", "INJECTION_CONFIDENCE_CEILING", "REVIEW_REASONS",
    "decision_questions", "decision_request_v7", "decision_state", "escape_student_text",
    "evidence_inventory", "is_docs_version", "judge_payload", "merged_citations",
    "parse_judge_reply", "quote_citation", "scan_surfaces",
]

