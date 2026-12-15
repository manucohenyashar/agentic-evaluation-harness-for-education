"""The human projection of one AI-call journal record (FR-CONSOLE-98…100, CT-CONSOLE-60…62).

The journal (FR-CONSOLE-77) keeps each attempt exactly as it was sent and answered; this module
never changes it. It derives, beside the record, an optional typed `display`: ordered, labeled
sections a teacher can read, and — for a Jev decision — the logical request and reply as
separately inspectable pretty JSON. One projection serves both surfaces: `GET /api/v1/ai-calls`
attaches it to each item of the page it answers, and `aeh logs ai-calls --full` prints it.

What the projection does, and all it does:

* **Labels come only from a known grammar.** A Jev decision's `state` is read by the decision
  request's pinned layout (`### <name>` headings in `JEV_STATE_FIELDS` order, the fenced
  submission last); an AI-judge or answer-finding prompt by its recorded field names. A record
  whose shape is not recognized is shown as recorded, under the field names it carries, with
  `parsed: false` — no label is guessed and nothing is dropped.
* **Only recognized system metadata leaves the human transcript** (FR-CONSOLE-99): a complete
  `<!-- region: … -->` … `<!-- /region -->` pair loses its markers and keeps its body byte for
  byte, and the page marker between pages becomes a page boundary. A transcript with any
  marker the grammar does not account for (an unterminated region, an attribute that is not
  `name=value`) is shown untouched. Struck text, unresolved tokens and correction notes are the
  student's answer as read, and stay.
* **Serialized boundaries are parsed once, where their producer says they are serialized.** An
  evidence line is `json.dumps` output, so it is decoded with `json.loads`; nothing else is
  unescaped, and no literal backslash-n is replaced anywhere.
* **No claim the journal cannot support.** "Passed the confidence check" is said only when the
  run recorded its threshold, compared the way the gate compares; whether an answer was used
  for a grade is never said, because the journal holds no verdict link.

Scope and holdback are not this module's: the projection is built from the one record it is
given, inside the same read that already applies the scope filters and the blind holdback to
that record (NFR-CONSOLE-11), and it reads nothing else. Its keys avoid the names the holdback
pass blanks or treats as identifiers (`text`, `confidence`, `band`, `*_id`, `items`, …), so a
retained record's display is never altered by a draw held over another of the student's lines.

The grammar constants below mirror their producers (`aeh.ingest.markup`, `aeh.judge`'s and
`aeh.extract`'s prompt renderers). They are copied rather than imported: the console must not
reach the prompt-assembly modules (TC-CONSOLE-03). A producer change that alters them is a
grammar version change, and an unrecognized record falls back to the as-recorded view.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from .teacher_text import teacher_text

#: The display's own format tag; a consumer checks it before reading the sections.
DISPLAY_FORMAT = "aeh.console/call-display/1"

#: Which grammar produced the request sections.
GRAMMAR_JEV_STATE = "jev_state"
GRAMMAR_PROMPT_FIELDS = "prompt_fields"
GRAMMAR_AS_RECORDED = "as_recorded"
GRAMMAR_UNAVAILABLE = "unavailable"

#: A section's state: shown, or explicitly not there.
SHOWN = "shown"
NOT_RECORDED = "not_recorded"
UNAVAILABLE = "unavailable"

#: Which part of the attempt a section belongs to.
PART_CALL = "call"
PART_REQUEST = "request"
PART_RESPONSE = "response"
PART_OUTCOME = "outcome"

# --- the producers' grammar (mirrored; see the module docstring) ----------------------------------

#: `aeh.judge.decision_engine.DECISION_FIELD_NAMES`: the decision request's state headings.
JEV_STATE_FIELDS: tuple[str, ...] = (
    "jev_directive", "criterion", "question", "exemplars", "submission")

#: `aeh.ingest.markup`.
UNTRUSTED_OPEN = "<untrusted_student_content>"
UNTRUSTED_CLOSE = "</untrusted_student_content>"

#: The prompt renderers' fixed lines (`_render_question`, `_render_submission`, …).
_NO_QUESTION = "(no question: the criterion grades the submission directly)"
_NO_EVIDENCE = "(no extracted evidence)"
_NO_DEPENDENCY = "(no dependency evidence)"
_OWN_EVIDENCE = ("extracted evidence for this criterion (byte offsets into the canonical "
                 "document):")
_PARENT_EVIDENCE_PREFIX = "extracted evidence for parent criterion "
_SUBMISSION_FOLLOWS = "the submission follows:"
_BANDS_HEADER = "bands (the declared set, in ordinal order; no scores attached):"
_EXEMPLARS_HEADER = "exemplars (worked examples for this criterion, in a fixed order):"
_NO_EXEMPLARS = "exemplars: (none supplied)"

#: The kinds whose prompt fields follow the scoring/extraction renderers' grammar.
_PROMPT_GRAMMAR_KINDS: frozenset[str] = frozenset({"ai_judge", "answer_extraction"})

_JEV_SPAN_LINE = re.compile(r"\[span (?P<label>[a-z])\] (?P<json>\{.*\})")

# --- teacher words --------------------------------------------------------------------------------

#: An attempt's outcome, said plainly.
OUTCOME_WORDS: dict[str, str] = {
    "ok": "Answered",
    "retried": "Did not answer; it was asked again",
    "malformed": "Answered, but the answer could not be read",
    "rejected": "The request was refused",
    "failed": "Did not answer",
}

#: Section headings, by section key.
HEADINGS: dict[str, str] = {
    "call": "Call details",
    "assessment": "Assessment",
    "criterion": "Criterion",
    "question": "Question",
    "reference_solution": "Reference solution",
    "bands": "Bands",
    "exemplars": "Worked examples",
    "evidence": "Extracted evidence",
    "dependency_evidence": "Evidence from earlier grading points",
    "submission": "Submission",
    "evidence_rules": "Evidence rules",
    "instructions": "Instructions to the AI",
    "jev_questions": "Questions the decision engine was asked",
    "request": "Request",
    "jev_answers": "Decision engine answers",
    "confidence_check": "Confidence check",
    "answer": "Answer",
    "outcome": "Attempt outcome",
}

_JEV_KEY_LABELS: dict[str, str] = {
    "band": "Band",
    "evidence_sufficient": "Evidence sufficient",
    # `judge-prompt/7` (docs/prompts/jev-prompt.md).
    "attempted": "Readable attempt",
    "addressed_to_marker": "Text addressed to the marker",
}

#: The recorded prompt field names the scoring/extraction grammar maps to a section.
_PROMPT_FIELD_SECTIONS: dict[str, str] = {
    "directive": "instructions",
    "bands": "bands",
    "exemplars": "exemplars",
    "evidence_rules": "evidence_rules",
    "dependency_evidence": "dependency_evidence",
}

#: The request sections in reading order; anything else follows in recorded order.
_REQUEST_ORDER: tuple[str, ...] = (
    "criterion", "question", "reference_solution", "bands", "exemplars", "evidence",
    "dependency_evidence", "submission", "evidence_rules", "instructions", "jev_questions",
)

USED_NOT_RECORDED = "This log does not record whether this answer was used for the grade."


# --- building blocks ------------------------------------------------------------------------------


def _field(label: str, value: Any) -> dict[str, Any]:
    return {"kind": "field", "label": label, "value": str(value)}


def _body(body: str, label: str | None = None) -> dict[str, Any]:
    return {"kind": "body", "label": label, "body": body}


def _json_block(value: Any, label: str | None = None) -> dict[str, Any]:
    return {"kind": "json", "label": label, "json": pretty_json(value)}


def _section(key: str, part: str, blocks: list[dict[str, Any]] | None = None, *,
             state: str = SHOWN, parsed: bool = True, heading: str | None = None,
             ) -> dict[str, Any]:
    return {
        "key": key,
        "heading": heading if heading is not None else HEADINGS.get(key, key),
        "part": part,
        "state": state,
        "parsed": parsed,
        "blocks": list(blocks or []),
    }


def pretty_json(value: Any) -> str:
    """`value` as valid, indented JSON that decodes back to the same value (`null` for None)."""
    return json.dumps(value, indent=2, ensure_ascii=False)


def transcript_pages(transcript: str) -> list[str] | None:
    """A known transcript projected as text per page; None for unreadable layout."""
    import aeh.ingest

    separator = "\x00"
    while separator in transcript:
        separator += "\x00"
    try:
        layout = aeh.ingest.project_ocr(transcript, page_separator=separator, selections=True)
    except ValueError:
        return None
    return layout.text.split(separator)


def _submission_blocks(transcript: str) -> tuple[list[dict[str, Any]], bool]:
    pages = transcript_pages(transcript)
    if pages is None:
        return [_body("The recorded page layout could not be read.")], False
    if len(pages) == 1:
        return [_body(pages[0])], True
    return [_body(page, f"Page {number}") for number, page in enumerate(pages, start=1)], True


def _unfence(value: str) -> str | None:
    """The interior of the one untrusted block a submission field is, or None."""
    head, tail = UNTRUSTED_OPEN + "\n", "\n" + UNTRUSTED_CLOSE
    if not (value.startswith(head) and value.endswith(tail)) or len(value) < len(head + tail):
        return None
    interior = value[len(head):len(value) - len(tail)]
    if UNTRUSTED_OPEN in interior or UNTRUSTED_CLOSE in interior:
        return None
    return interior


def _span_blocks(span: Any, label: str | None) -> list[dict[str, Any]]:
    """One evidence span: its quoted words with real line breaks, then every other field it
    carries under its recorded name — nothing of the span is left out (NFR-CONSOLE-12)."""
    quoted = span.get("text") if isinstance(span, Mapping) else None
    if not isinstance(quoted, str):
        return [_json_block(span, label)]
    import aeh.ingest

    blocks = [_body(aeh.ingest.clean_ocr_body(quoted), label)]
    blocks.extend(_field(str(key), value if isinstance(value, str) else json.dumps(value))
                  for key, value in span.items() if key != "text")
    return blocks


def _evidence_and_transcript(interior: str, *, jev: bool,
                             ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str] | None:
    """Split a scoring submission block into (own evidence, parent evidence, transcript), or
    None when a line is not the renderer's."""
    lines = interior.split("\n")
    own: list[dict[str, Any]] = []
    parent: list[dict[str, Any]] = []
    group: list[dict[str, Any]] | None = None
    for index, line in enumerate(lines):
        if line == _SUBMISSION_FOLLOWS:
            return own, parent, "\n".join(lines[index + 1:])
        if line == _NO_EVIDENCE:
            group = None
            continue
        if line == _OWN_EVIDENCE:
            group = own
            continue
        if line.startswith(_PARENT_EVIDENCE_PREFIX) and line.endswith(":"):
            group = parent
            continue
        if group is None:
            return None
        label = None if group is own else "For an earlier grading point"
        payload = line
        if jev and group is own:
            match = _JEV_SPAN_LINE.fullmatch(line)
            if match is None:
                return None
            label, payload = f"Span [{match.group('label')}]", match.group("json")
        try:
            span = json.loads(payload)
        except ValueError:
            return None
        if not isinstance(span, dict):
            return None
        group.extend(_span_blocks(span, label))
    return None


def _submission_sections(value: str, kind: str, *, layout: bool = False) -> list[dict[str, Any]]:
    interior = _unfence(value)
    if interior is None:
        return [_section("submission", PART_REQUEST, [_body(value)], parsed=False)]
    sections: list[dict[str, Any]] = []
    transcript = interior
    if kind != "answer_extraction":
        split = _evidence_and_transcript(interior, jev=kind == "jev_decision")
        if split is None:
            return [_section("submission", PART_REQUEST, [_body(interior)], parsed=False)]
        own, parent, transcript = split
        if own or parent:
            sections.append(_section("evidence", PART_REQUEST, own + parent))
        else:
            # The renderer recorded that there was none: a shown fact, not a gap in the log.
            sections.append(_section("evidence", PART_REQUEST, [_body(_NO_EVIDENCE)]))
    blocks, recognized = ([_body(transcript)], True) if layout else _submission_blocks(transcript)
    historical_page = bool(re.search(r"(?m)^Assessment:", transcript)
                           and re.search(r"(?m)^Student(?: ID)?:", transcript))
    sections.append(_section("submission", PART_REQUEST, blocks, parsed=recognized,
                             heading="Submission (recorded full page)" if historical_page else None))
    return sections


# --- request fields shared by both grammars ---------------------------------------------------------


def _criterion_section(value: str, kind: str) -> dict[str, Any]:
    head, sep, rest = value.partition("\n")
    if not head.startswith("criterion_id: ") or not sep \
            or not rest.startswith("criterion_text: "):
        return _section("criterion", PART_REQUEST, [_body(value)], parsed=False)
    wording = rest[len("criterion_text: "):]
    blocks = []
    if kind == "answer_extraction":
        wording, marker, evidence_type = wording.rpartition("\nevidence_type: ")
        if not marker or "\n" in evidence_type:
            return _section("criterion", PART_REQUEST, [_body(value)], parsed=False)
        blocks = [_body(wording), _field("Evidence type", evidence_type)]
    else:
        blocks = [_body(wording)]
    return _section("criterion", PART_REQUEST, blocks)


def _question_sections(value: str) -> list[dict[str, Any]]:
    if value == _NO_QUESTION:
        return [_section("question", PART_REQUEST, state=UNAVAILABLE),
                _section("reference_solution", PART_REQUEST, state=UNAVAILABLE)]
    marker = "\nreference_solution: "
    if not value.startswith("prompt_text: ") or value.count(marker) != 1:
        return [_section("question", PART_REQUEST, [_body(value)], parsed=False)]
    prompt, _sep, reference = value[len("prompt_text: "):].partition(marker)
    return [_section("question", PART_REQUEST, [_body(prompt)]),
            _section("reference_solution", PART_REQUEST, [_body(reference)])]


def _listing_section(key: str, value: str, header: str, none: str | None = None,
                     ) -> dict[str, Any]:
    if none is not None and value == none:
        return _section(key, PART_REQUEST, [_body(value.partition(": ")[2])])
    if value.startswith(header + "\n"):
        return _section(key, PART_REQUEST, [_body(value[len(header) + 1:])])
    return _section(key, PART_REQUEST, [_body(value)], parsed=False)


# --- the Jev decision request -----------------------------------------------------------------------


def jev_state_fields(state: str) -> dict[str, str] | None:
    """The decision request's state split into its five fields, or None when it is not the
    pinned layout: the headings in order, each found once before the fenced submission, and
    the submission (taken whole, since student text may hold anything) one fenced block."""
    first = f"### {JEV_STATE_FIELDS[0]}\n"
    if not state.startswith(first):
        return None
    rest = state[len(first):]
    fields: dict[str, str] = {}
    current = JEV_STATE_FIELDS[0]
    for name in JEV_STATE_FIELDS[1:]:
        separator = f"\n\n### {name}\n"
        index = rest.find(separator)
        if index < 0:
            return None
        fields[current] = rest[:index]
        rest = rest[index + len(separator):]
        current = name
    fields[current] = rest
    separators = [f"\n\n### {name}\n" for name in JEV_STATE_FIELDS]
    for name in JEV_STATE_FIELDS[:-1]:
        if any(separator in fields[name] for separator in separators):
            return None
    if _unfence(fields["submission"]) is None:
        return None
    return fields


def _question_definition(definition: Any) -> str | None:
    if not isinstance(definition, Mapping):
        return None
    lines: list[str] = []
    instructions = definition.get("instructions")
    if isinstance(instructions, str):
        lines.append(instructions)
    criteria = definition.get("criteria")
    if isinstance(criteria, list):
        lines.extend(f"- {level}" for level in criteria)
    elif isinstance(criteria, Mapping):
        if definition.get("type") == "noul":
            for side, words in (("true", "If true"), ("false", "If false")):
                if criteria.get(side) is not None:
                    lines.append(f"{words}: {criteria[side]}")
        else:
            lines.extend(f"- {label}: {desc}" if desc else f"- {label}"
                         for label, desc in criteria.items())
    return "\n".join(lines) if lines else None


def _jev_key_label(key: str) -> str:
    if key in _JEV_KEY_LABELS:
        return _JEV_KEY_LABELS[key]
    if key.startswith("cite_") and len(key) == 6:
        return f"Span [{key[5:]}] is relevant evidence"
    return key


def _jev_questions_section(questions: Any) -> dict[str, Any]:
    if not isinstance(questions, Mapping) or not questions:
        return _section("jev_questions", PART_REQUEST, state=NOT_RECORDED)
    blocks: list[dict[str, Any]] = []
    parsed = True
    for key, definition in questions.items():
        shown = _question_definition(definition)
        if shown is None:
            parsed = False
            blocks.append(_json_block(definition, _jev_key_label(str(key))))
        else:
            blocks.append(_body(shown, _jev_key_label(str(key))))
    return _section("jev_questions", PART_REQUEST, blocks, parsed=parsed)


def _jev_request_sections(request: Any) -> tuple[list[dict[str, Any]], str]:
    if not isinstance(request, Mapping) or not isinstance(request.get("state"), str):
        return _as_recorded_request(request), GRAMMAR_AS_RECORDED
    questions = _jev_questions_section(request.get("questions"))
    fields = jev_state_fields(request["state"])
    if fields is None:
        state = _section("request", PART_REQUEST, [_body(request["state"])], parsed=False,
                         heading="Request (as recorded)")
        return [state, questions], GRAMMAR_AS_RECORDED
    sections = [
        _criterion_section(fields["criterion"], "jev_decision"),
        *_question_sections(fields["question"]),
        _listing_section("exemplars", fields["exemplars"], _EXEMPLARS_HEADER, _NO_EXEMPLARS),
        *_submission_sections(fields["submission"], "jev_decision",
                              layout="The submission is laid-out page text." in fields["jev_directive"]),
        _section("instructions", PART_REQUEST, [_body(fields["jev_directive"])]),
        questions,
    ]
    return sections, GRAMMAR_JEV_STATE


# --- prompt-field requests --------------------------------------------------------------------------


def _prompt_pairs(request: Any) -> list[tuple[str, str]] | None:
    if not isinstance(request, list):
        return None
    pairs: list[tuple[str, str]] = []
    for pair in request:
        if not (isinstance(pair, list) and len(pair) == 2
                and isinstance(pair[0], str) and isinstance(pair[1], str)):
            return None
        pairs.append((pair[0], pair[1]))
    return pairs


def _recorded_field_section(name: str, value: str, *, parsed: bool) -> dict[str, Any]:
    """A field shown under the name it was recorded with — never a guessed label."""
    return _section(f"field:{name}", PART_REQUEST, [_body(value)], parsed=parsed, heading=name)


def _prompt_request_sections(pairs: list[tuple[str, str]], kind: str,
                             ) -> tuple[list[dict[str, Any]], str]:
    if kind not in _PROMPT_GRAMMAR_KINDS:
        # No grammar is known for this kind: each field under its recorded name, verbatim.
        return ([_recorded_field_section(name, value, parsed=True) for name, value in pairs],
                GRAMMAR_AS_RECORDED)
    known: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []
    seen: set[str] = set()
    for name, value in pairs:
        if name in seen:  # a repeated name is not the renderer's: show it as recorded
            other.append(_recorded_field_section(name, value, parsed=False))
            continue
        seen.add(name)
        if name == "criterion":
            known.append(_criterion_section(value, kind))
        elif name == "question":
            known.extend(_question_sections(value))
        elif name == "submission":
            known.extend(_submission_sections(
                value, kind, layout="The submission is laid-out page text." in dict(pairs).get("directive", "")))
        elif name == "bands":
            known.append(_listing_section("bands", value, _BANDS_HEADER))
        elif name == "exemplars":
            known.append(_listing_section("exemplars", value, _EXEMPLARS_HEADER, _NO_EXEMPLARS))
        elif name == "dependency_evidence" and value == _NO_DEPENDENCY:
            known.append(_section("dependency_evidence", PART_REQUEST, [_body(value)]))
        elif name == "dependency_evidence":
            try:
                decoded = json.loads(value)
            except ValueError:
                known.append(_section("dependency_evidence", PART_REQUEST, [_body(value)],
                                      parsed=False))
            else:
                known.append(_section("dependency_evidence", PART_REQUEST,
                                      [_json_block(decoded)]))
        elif name in _PROMPT_FIELD_SECTIONS:
            known.append(_section(_PROMPT_FIELD_SECTIONS[name], PART_REQUEST, [_body(value)]))
        else:
            other.append(_recorded_field_section(name, value, parsed=True))
    order = {key: index for index, key in enumerate(_REQUEST_ORDER)}
    known.sort(key=lambda section: order.get(section["key"], len(order)))
    return known + other, GRAMMAR_PROMPT_FIELDS


def _as_recorded_request(request: Any) -> list[dict[str, Any]]:
    heading = "Request (as recorded)"
    if request is None:
        return [_section("request", PART_REQUEST, state=NOT_RECORDED, heading=heading)]
    if isinstance(request, str):
        return [_section("request", PART_REQUEST, [_body(request)], parsed=False,
                         heading=heading)]
    return [_section("request", PART_REQUEST, [_json_block(request)], parsed=False,
                     heading=heading)]


# --- the response -----------------------------------------------------------------------------------


def _number(value: Any) -> str:
    """A number as recorded: `str`, never rounded (NFR-CONSOLE-12: no silent truncation)."""
    return str(value)


def _jev_answer_blocks(key: str, answer: Any, levels: list[str] | None) -> list[dict[str, Any]]:
    label = _jev_key_label(key)
    if not isinstance(answer, Mapping):
        return [_json_block(answer, label)]
    lines: list[str] = []
    probabilities = answer.get("probabilities")
    if isinstance(probabilities, list) and probabilities and all(
            isinstance(p, (int, float)) and not isinstance(p, bool) for p in probabilities):
        named = levels if levels is not None and len(levels) == len(probabilities) else None
        peak = max(probabilities)
        if named is not None and probabilities.count(peak) == 1:
            lines.append(f"Most likely: {named[probabilities.index(peak)]}")
        for index, probability in enumerate(probabilities):
            name = named[index] if named is not None else f"level {index + 1}"
            lines.append(f"Probability of {name}: {_number(probability)}")
    elif isinstance(probabilities, Mapping):
        if isinstance(answer.get("choice"), str):
            lines.append(f"Chosen: {answer['choice']}")
        lines.extend(f"Probability of {name}: {_number(p)}" for name, p in probabilities.items())
    if "p_true" in answer:
        lines.append(f"Probability true: {_number(answer['p_true'])}")
    if "score" in answer:
        lines.append(f"Weighted position: {_number(answer['score'])}")
    if "confidence" in answer:
        source = answer.get("confidence_source")
        suffix = f" ({source})" if isinstance(source, str) and source else ""
        lines.append(f"Confidence: {_number(answer['confidence'])}{suffix}")
    if not lines:
        return [_json_block(answer, label)]
    return [_body("\n".join(lines), label)]


def _confidence_check(response: Mapping[str, Any], threshold: Any) -> dict[str, Any] | None:
    """The gate's own statistic — the band answer's reported confidence — against the threshold
    the run recorded; the check is stated only when it is known.

    The evidence confidence is the strongest span answer (`cite_*`), which is how the gate
    derives sufficiency (owner decision, 2026-12-07); it is shown as a recorded observation,
    never as part of the gate."""
    band = response.get("band")
    if not (isinstance(band, Mapping)
            and isinstance(band.get("confidence"), (int, float))
            and not isinstance(band.get("confidence"), bool)):
        return None
    gate = float(band["confidence"])
    blocks = [_field("Band confidence", _number(gate))]
    relevance = [float(answer["p_true"]) for key, answer in response.items()
                 if key.startswith("cite_") and isinstance(answer, Mapping)
                 and isinstance(answer.get("p_true"), (int, float))
                 and not isinstance(answer.get("p_true"), bool)]
    if relevance:
        blocks.append(_field("Max evidence confidence (recorded, not gating)",
                             _number(max(relevance))))
    try:
        needed = Decimal(str(threshold)) if threshold is not None else None
    except InvalidOperation:
        needed = None
    if needed is None or not needed.is_finite():
        blocks.append(_body("The run did not record its confidence threshold, so whether this "
                            "answer passed the confidence check is not known."))
    else:
        passed = Decimal(repr(gate)) > needed
        blocks.append(_field("Needed above", str(threshold)))
        blocks.append(_body("Passed the confidence check." if passed
                            else "Did not pass the confidence check."))
    blocks.append(_body(USED_NOT_RECORDED))
    return _section("confidence_check", PART_RESPONSE, blocks)


def _jev_response_sections(request: Any, response: Any, threshold: Any) -> list[dict[str, Any]]:
    if response is None:
        return [_section("jev_answers", PART_RESPONSE, state=NOT_RECORDED)]
    if not isinstance(response, Mapping):
        return [_section("jev_answers", PART_RESPONSE, [_json_block(response)], parsed=False)]
    questions = request.get("questions") if isinstance(request, Mapping) else None
    blocks: list[dict[str, Any]] = []
    for key, answer in response.items():
        definition = questions.get(key) if isinstance(questions, Mapping) else None
        criteria = definition.get("criteria") if isinstance(definition, Mapping) else None
        levels = ([str(level) for level in criteria] if isinstance(criteria, list) else None)
        blocks.extend(_jev_answer_blocks(str(key), answer, levels))
    sections = [_section("jev_answers", PART_RESPONSE, blocks)]
    check = _confidence_check(response, threshold)
    if check is not None:
        sections.append(check)
    return sections


def _answer_sections(response: Any, *, grading_text: bool = False) -> list[dict[str, Any]]:
    if response is None:
        return [_section("answer", PART_RESPONSE, state=NOT_RECORDED)]
    if isinstance(response, str):
        if grading_text:
            import aeh.ingest

            response = aeh.ingest.clean_ocr_body(response)
        return [_section("answer", PART_RESPONSE, [_body(response)])]
    return [_section("answer", PART_RESPONSE, [_json_block(response)])]


# --- call details -----------------------------------------------------------------------------------


def _call_section(record: Mapping[str, Any], item: Mapping[str, Any]) -> dict[str, Any]:
    blocks = [_field("Kind", item.get("kind_label") or record.get("kind") or "")]
    for label, value in (("When", record.get("at")), ("Model", record.get("model")),
                         ("Build", record.get("resolved_build")),
                         ("Served as", record.get("served_model")),
                         ("Attempt", record.get("attempt"))):
        if value not in (None, ""):
            blocks.append(_field(label, value))
    if record.get("latency_ms") is not None:
        blocks.append(_field("Duration", f"{record['latency_ms']} ms"))
    for label, key in (("Tokens in", "tokens_in"), ("Tokens out", "tokens_out"),
                       ("Cost", "cost")):
        if record.get(key) not in (None, ""):
            blocks.append(_field(label, record[key]))
    return _section("call", PART_CALL, blocks)


def _assessment_section(record: Mapping[str, Any], item: Mapping[str, Any],
                        ) -> dict[str, Any] | None:
    if not record.get("submission_id") and not record.get("criterion_id"):
        return None
    blocks = []
    if item.get("student_name"):
        blocks.append(_field("Student", item["student_name"]))
    # The read falls back to the grading point's id when no question is found; an id is not
    # a question a teacher knows, so it is not shown under that label.
    question = item.get("question")
    if question and question != record.get("criterion_id"):
        blocks.append(_field("Question", question))
    if not blocks:
        return _section("assessment", PART_CALL, state=UNAVAILABLE)
    return _section("assessment", PART_CALL, blocks)


def _outcome_section(record: Mapping[str, Any]) -> dict[str, Any]:
    outcome = str(record.get("outcome") or "")
    blocks = [_field("Outcome", OUTCOME_WORDS.get(outcome, outcome or "not recorded"))]
    if record.get("error"):
        blocks.append(_body(teacher_text(str(record["error"])), "What went wrong"))
    return _section("outcome", PART_OUTCOME, blocks)


# --- the projection ---------------------------------------------------------------------------------


def call_display(record: Mapping[str, Any], item: Mapping[str, Any]) -> dict[str, Any]:
    """The `display` of one journal record: ordered sections (call details, assessment, the
    request's labeled fields, the answer, the attempt's outcome) and, for a Jev decision, the
    logical request and reply as pretty JSON (`null` when no reply was recorded). `item` is the
    read's own projection of the record (the kind's label, the student's name, the question,
    the run's confidence threshold); nothing else is read."""
    kind = str(record.get("kind") or "unlabelled")
    request = record.get("request")
    response = record.get("response")
    sections: list[dict[str, Any]] = [_call_section(record, item)]
    assessment = _assessment_section(record, item)
    if assessment is not None:
        sections.append(assessment)
    jev_json: dict[str, str] | None = None
    if kind == "jev_decision":
        requested, grammar = _jev_request_sections(request)
        confidence = item.get("confidence")
        threshold = confidence.get("threshold") if isinstance(confidence, Mapping) else None
        answered = _jev_response_sections(request, response, threshold)
        jev_json = {"request": pretty_json(request), "response": pretty_json(response)}
    else:
        pairs = _prompt_pairs(request)
        fields = dict(pairs or ())
        version = str(fields.get("prompt_template_version", ""))
        if (kind == "page_reading" and "page_no" in fields
                and re.fullmatch(r"ingest-transcribe-v[1-9]\d*", version)):
            # This is the page OCR protocol, not a semantic assessment-match call.
            # The protocol's instructions and the raw reply remain in the authorized record.
            requested = [_section("request", PART_REQUEST, [
                _body("Read the text and layout of the page."), _field("Page", fields["page_no"]),
            ])]
            grammar = "ocr_layout"
            if response is None:
                answered = [_section("answer", PART_RESPONSE, state=NOT_RECORDED)]
            elif isinstance(response, str):
                blocks, parsed = _submission_blocks(response)
                answered = [_section("answer", PART_RESPONSE, blocks)] if parsed else [
                    _section("answer", PART_RESPONSE, state=UNAVAILABLE)]
            else:
                answered = [_section("answer", PART_RESPONSE, state=UNAVAILABLE)]
        else:
            if pairs is not None:
                requested, grammar = _prompt_request_sections(pairs, kind)
            else:
                requested, grammar = _as_recorded_request(request), GRAMMAR_AS_RECORDED
            answered = _answer_sections(response, grading_text=kind in _PROMPT_GRAMMAR_KINDS)
    sections.extend(requested)
    sections.extend(answered)
    sections.append(_outcome_section(record))
    return {
        "format": DISPLAY_FORMAT,
        "grammar": grammar,
        "sections": sections,
        "jev_json": jev_json,
    }


def unavailable_display(record: Mapping[str, Any], item: Mapping[str, Any]) -> dict[str, Any]:
    """The display when the projection itself failed: the call details and the outcome, the
    request and answer marked unavailable — the raw `request`/`response` remain beside it."""
    sections: list[dict[str, Any]] = []
    try:
        sections.append(_call_section(record, item))
    except Exception:  # noqa: BLE001 — the fallback must not fail too
        sections.append(_section("call", PART_CALL, state=UNAVAILABLE))
    sections.append(_section("request", PART_REQUEST, state=UNAVAILABLE))
    sections.append(_section("answer", PART_RESPONSE, state=UNAVAILABLE))
    try:
        sections.append(_outcome_section(record))
    except Exception:  # noqa: BLE001
        sections.append(_section("outcome", PART_OUTCOME, state=UNAVAILABLE))
    return {"format": DISPLAY_FORMAT, "grammar": GRAMMAR_UNAVAILABLE, "sections": sections,
            "jev_json": None}


# --- the CLI's text ---------------------------------------------------------------------------------

_STATE_WORDS = {NOT_RECORDED: "(not recorded)", UNAVAILABLE: "(not available)"}


def _indented(text: str, indent: str) -> list[str]:
    """Every line of `text` indented — blank lines too, so a blank line inside a call never
    reads as the blank line between calls."""
    return [indent + line for line in (text.split("\n") if text else [""])]


def _section_lines(section: Mapping[str, Any], indent: str) -> list[str]:
    heading = str(section["heading"])
    if section["state"] != SHOWN:
        return [f"{indent}{heading}: {_STATE_WORDS.get(section['state'], section['state'])}"]
    lines = [f"{indent}{heading}" + ("" if section["parsed"] else " (as recorded)")]
    inner = indent + "  "
    for block in section["blocks"]:
        if block["kind"] == "field":
            lines.extend(_indented(f"{block['label']}: {block['value']}", inner))
            continue
        content = block["body"] if block["kind"] == "body" else block["json"]
        if block.get("label"):
            lines.append(f"{inner}{block['label']}:")
            lines.extend(_indented(content, inner + "  "))
        else:
            lines.extend(_indented(content, inner))
    return lines


def display_lines(display: Mapping[str, Any]) -> list[str]:
    """The display as the CLI's `--full` prints it under a call's summary line: call details,
    then "What the AI was asked:" with the request's sections (and the Jev request as JSON),
    "What it answered:" with the answer's (and the Jev reply as JSON), then the outcome."""
    sections = list(display.get("sections") or [])
    by_part: dict[str, list[Mapping[str, Any]]] = {}
    for section in sections:
        by_part.setdefault(str(section["part"]), []).append(section)
    jev_json = display.get("jev_json")
    lines: list[str] = []
    for section in by_part.get(PART_CALL, []):
        lines.extend(_section_lines(section, "  "))
    lines.append("  What the AI was asked:")
    for section in by_part.get(PART_REQUEST, []):
        lines.extend(_section_lines(section, "    "))
    if isinstance(jev_json, Mapping):
        lines.append("    Jev request (JSON):")
        lines.extend(_indented(str(jev_json["request"]), "      "))
    lines.append("  What it answered:")
    for section in by_part.get(PART_RESPONSE, []):
        lines.extend(_section_lines(section, "    "))
    if isinstance(jev_json, Mapping):
        lines.append("    Jev response (JSON):")
        lines.extend(_indented(str(jev_json["response"]), "      "))
    for section in by_part.get(PART_OUTCOME, []):
        lines.extend(_section_lines(section, "  "))
    return lines


__all__ = [
    "DISPLAY_FORMAT",
    "GRAMMAR_AS_RECORDED",
    "GRAMMAR_JEV_STATE",
    "GRAMMAR_PROMPT_FIELDS",
    "GRAMMAR_UNAVAILABLE",
    "JEV_STATE_FIELDS",
    "NOT_RECORDED",
    "OUTCOME_WORDS",
    "SHOWN",
    "UNAVAILABLE",
    "USED_NOT_RECORDED",
    "call_display",
    "display_lines",
    "jev_state_fields",
    "pretty_json",
    "transcript_pages",
    "unavailable_display",
]
