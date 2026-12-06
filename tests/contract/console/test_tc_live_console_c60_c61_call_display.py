"""`TC-LIVE-CONSOLE-C-60` and `-C-61` (issue #975, TS-177) — the human call display and the
Jev JSON detail, over a real journal and the real loopback API.

Test plan §4.8.1.4 (`CT-CONSOLE-60`, `CT-CONSOLE-61`), consumed by `M-UI`; rung 2–3. The
journal is the provider's own `JsonlCallJournal` (the file format is the boundary), and the
read is served by a real `serve_console()` on a loopback port. No model is called.

| Case | Clause | What is asserted |
|---|---|---|
| `TC-LIVE-CONSOLE-C-60` | `CT-CONSOLE-60` | The Jev display's submission section carries the student's text with **real** line breaks, removes only the grammar's recognized region markers, keeps a literal backslash-n and a literal `conf=0.99`, keeps an unrecognized comment, and the item's raw `request`/`response` and the journal file bytes are unchanged. A state that is not the pinned layout is shown `as_recorded`, never guessed at. |
| `TC-LIVE-CONSOLE-C-61` | `CT-CONSOLE-61` | `display.jev_json.request` and `.response` parse back to the journaled logical objects **exactly**, including probabilities, confidence and evidence fields; an absent reply is JSON `null` and the answer section says `not_recorded`. |

**Written ahead?** The issue says `yes`, but that flag is stale for these two cases: the
implementation landed in #999 (PR #1018, `aeh/console/call_display.py`). The cases are green
and carry no `writtenahead` marker; the stale flag is reported in the PR.

**Departure from the plan's fixture J.** The plan asks for a torn final JSONL line and a
provider-boundary sentinel. Those are TC-CONSOLE-94's crash-safety case and TC-LIVE-SEC-01's
credential sweep; this clause is the projection, so the fixture carries the grammar's own
line-break/literal/marker pairs and leaves the torn-line/credential arms to their cases.
"""

from __future__ import annotations

import json

import pytest

from aeh.console import serve_console
from aeh.prov import CallRecord, JsonlCallJournal
from tests.support.console_redesign_world import _close_console_store, _request

pytestmark = pytest.mark.contract

#: A Jev state in the pinned layout (`aeh.judge.decision_engine.DECISION_FIELD_NAMES`), with
#: the student's own text carrying the pairs the clause distinguishes. The region markers are
#: the recognized grammar; `<!-- keep me: ... -->` is not, so it must survive.
STUDENT_LINE_1 = "first"
STUDENT_LINE_2 = "second"
LITERAL_BACKSLASH_N = "\\n"
LITERAL_CONFIDENCE = "conf=0.99"
UNRECOGNIZED_MARKER = "<!-- keep me: an unrecognized comment -->"
STATE = (
    "### jev_directive\nDecide the band.\n\n"
    "### criterion\ncriterion_id: C1\ncriterion_text: Explains the water cycle.\n\n"
    "### question\nprompt_text: Explain the water cycle.\n"
    "reference_solution: Evaporation, condensation, rainfall.\n\n"
    "### exemplars\nexemplars (worked examples for this criterion, in a fixed order):\n"
    "- good: names all three stages\n\n"
    "### submission\n<untrusted_student_content>\n"
    "(no extracted evidence)\n"
    "the submission follows:\n"
    "<!-- region: kind=transcribed_text question_id=Q1 -->\n"
    f"{STUDENT_LINE_1}\n{STUDENT_LINE_2}\n"
    "<!-- /region -->\n"
    f"The literal backslash-n stays: {LITERAL_BACKSLASH_N}. Literal {LITERAL_CONFIDENCE} "
    "stays.\n"
    f"{UNRECOGNIZED_MARKER}\n"
    "</untrusted_student_content>"
)

#: Not the pinned layout: a version the console has no grammar for.
UNKNOWN_STATE = "### unknown_version\nThis is not the pinned layout, and nothing may be guessed."

#: The complete logical reply the fixture journaled, probability/confidence/evidence included.
RESPONSE = {
    "band": {
        "band": "high",
        "confidence": 0.83,
        "probabilities": [0.8, 0.2],
        "evidence": "names all three stages",
    },
    "evidence_sufficient": {"confidence": 0.91, "p": 0.91},
    "cite_a": {"text": f"{STUDENT_LINE_1}\n{STUDENT_LINE_2}", "start": 0, "end": 12},
}
QUESTIONS = {"band": {"type": "score", "criteria": ["low", "high"]}}
AT = "2026-12-01T10:00:00+00:00"


def _record(call_id: str, state: str, response: object) -> CallRecord:
    """One journaled Jev attempt, as the provider sink writes it."""
    return CallRecord(
        call_id=call_id, attempt=1, at=AT, kind="jev_decision", cohort_id=None, run_id=None,
        work_id=None, submission_id=None, criterion_id=None, package_id=None,
        model="fixture/jev@1", resolved_build=None,
        request={"state": state, "questions": QUESTIONS}, response=response, outcome="ok",
        error=None, tokens_in=12, tokens_out=7, latency_ms=3, cost=None,
    )


@pytest.fixture
def journal_world(tmp_data_dir, network_guard, monkeypatch):
    """A real journal with three attempts, served by a real console over the same folder."""
    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    sink = JsonlCallJournal(tmp_data_dir)
    sink(_record("call-full", STATE, RESPONSE))
    sink(_record("call-null", STATE, None))
    sink(_record("call-unknown", UNKNOWN_STATE, {"band": {"confidence": 0.5}}))
    path = sink.path_for(_record("probe", STATE, None))
    before = path.read_bytes()
    store = None
    server = None
    network_guard.uninstall()
    try:
        from aeh.store import open_store

        store = open_store(tmp_data_dir)
        server = serve_console(store=store)
        yield server.port, path, before
    finally:
        try:
            if server is not None:
                server.terminate()
        finally:
            network_guard.install()
            if store is not None:
                _close_console_store(store)


def _items(port: int) -> dict[str, dict]:
    status, _headers, raw = _request(port, "GET", "/api/v1/ai-calls?kind=jev_decision")
    assert status == 200, f"GET /api/v1/ai-calls answered {status}: {raw[:400]!r}"
    body = json.loads(raw)
    return {item["call_id"]: item for item in body["items"]}


def _submission_body(display: dict) -> str:
    section = next(s for s in display["sections"] if s["key"] == "submission")
    return "\n".join(block.get("body", "") for block in section["blocks"])


# --- TC-LIVE-CONSOLE-C-60 -----------------------------------------------------------------------


def test_tc_live_console_c60_display_keeps_real_breaks_and_only_removes_grammar(journal_world):
    """`TC-LIVE-CONSOLE-C-60` / `CT-CONSOLE-60`: real line breaks, recognized machinery removed,
    literal student text and the raw record preserved — and no guess at an unknown layout."""
    port, journal_path, before = journal_world
    items = _items(port)

    full = items["call-full"]
    display = full["display"]
    assert display["format"] == "aeh.console/call-display/1"
    assert display["grammar"] == "jev_state", (
        "the pinned Jev layout was not recognized; the display fell back to as-recorded")

    body = _submission_body(display)
    assert f"{STUDENT_LINE_1}\n{STUDENT_LINE_2}" in body, (
        "the student's two lines are not separated by a real line break — the display "
        f"flattened or escaped them: {body!r}")
    assert "<!-- region:" not in body and "<!-- /region -->" not in body, (
        "a recognized region marker survived the human transcript: "
        f"{body!r}")
    assert LITERAL_BACKSLASH_N in body, (
        "a literal backslash-n in the student's own text was rewritten; only the producer's "
        f"serialized boundaries may be decoded: {body!r}")
    assert LITERAL_CONFIDENCE in body, (
        f"the literal {LITERAL_CONFIDENCE!r} in the student's text was removed: {body!r}")
    assert UNRECOGNIZED_MARKER in body, (
        "an unrecognized comment was deleted; the grammar removes only the markers it knows: "
        f"{body!r}")
    for machinery in ("<untrusted_student_content>", "</untrusted_student_content>",
                      "(no extracted evidence)", "the submission follows:"):
        assert machinery not in body, (
            f"the renderer's own envelope line {machinery!r} leaked into the human "
            f"submission: {body!r}")

    # The raw record is unchanged at the existing boundary.
    assert full["request"] == {"state": STATE, "questions": QUESTIONS}
    assert full["response"] == RESPONSE
    assert journal_path.read_bytes() == before, (
        "the AI-call read rewrote the journal file; the projection is beside the record, "
        "never over it")

    # An unknown layout is shown as recorded, with no invented labels.
    unknown = items["call-unknown"]["display"]
    assert unknown["grammar"] == "as_recorded", (
        f"an unrecognized Jev state was presented as a known grammar: {unknown['grammar']!r}")
    request_section = next(s for s in unknown["sections"] if s["key"] == "request")
    assert request_section["parsed"] is False, request_section
    assert UNKNOWN_STATE in request_section["blocks"][0]["body"], request_section
    assert items["call-unknown"]["request"]["state"] == UNKNOWN_STATE


# --- TC-LIVE-CONSOLE-C-61 -----------------------------------------------------------------------


def test_tc_live_console_c60_page_reading_reply_shows_layout_not_ocr_tags():
    from aeh.console.call_display import call_display

    reply = ("<!-- region: kind=transcribed_text conf=0.9 state=present -->"
             "  café\n    next line\n`literal <s>`\n<s>old</s> new"
             "<!-- /region -->")
    record = {"kind": "page_reading", "response": reply, "request": [
        ["instruction", "example: <!-- region: kind=transcribed_text -->"],
        ["prompt_template_version", "ingest-transcribe-v5"], ["page_no", "1"],
    ]}
    view = call_display(record, {})
    bodies = "\n".join(block.get("body", "") for section in view["sections"]
                       for block in section["blocks"])
    assert "  café\n    next line\n`literal <s>`\n~~old~~ new" in bodies
    assert "<!--" not in bodies and "conf=0.9" not in bodies
    assert record["response"] == reply  # the exact audit reply is still available
    malformed = call_display({**record, "response": reply.removesuffix("<!-- /region -->")}, {})
    answer = next(section for section in malformed["sections"] if section["heading"] == "Answer")
    assert answer["state"] == "unavailable"


def test_tc_live_console_c61_jev_json_round_trips_the_complete_logical_objects(journal_world):
    """`TC-LIVE-CONSOLE-C-61` / `CT-CONSOLE-61`: the pretty JSON decodes to the journaled
    request and reply exactly — probabilities, confidence and evidence included — and an absent
    reply is JSON `null`, never a summary."""
    port, _data_dir, _before = journal_world
    items = _items(port)

    full = items["call-full"]
    jev_json = full["display"]["jev_json"]
    assert jev_json is not None, "a Jev decision carries no separately inspectable JSON"
    request = json.loads(jev_json["request"])
    response = json.loads(jev_json["response"])
    assert request == full["request"], (
        "the pretty request does not decode to the journaled logical request")
    assert response == full["response"], (
        "the pretty response does not decode to the journaled logical reply")

    # The fields the clause names are present, not summarized away.
    assert response["band"]["probabilities"] == [0.8, 0.2]
    assert response["band"]["confidence"] == 0.83
    assert response["band"]["evidence"] == "names all three stages"
    assert response["evidence_sufficient"]["confidence"] == 0.91
    assert response["cite_a"]["text"] == f"{STUDENT_LINE_1}\n{STUDENT_LINE_2}"

    # The human answer section carries the same probability/confidence figures.
    answer = next(s for s in full["display"]["sections"] if s["key"] == "jev_answers")
    answer_text = "\n".join(block.get("body", "") for block in answer["blocks"])
    for expected in ("Probability of low: 0.8", "Probability of high: 0.2",
                     "Confidence: 0.83", "Confidence: 0.91"):
        assert expected in answer_text, (expected, answer_text)

    absent = items["call-null"]
    assert absent["response"] is None
    assert absent["display"]["jev_json"]["response"] == "null", (
        "an absent logical reply is not JSON null: "
        f"{absent['display']['jev_json']['response']!r}")
    assert json.loads(absent["display"]["jev_json"]["response"]) is None
    answer = next(s for s in absent["display"]["sections"] if s["key"] == "jev_answers")
    assert answer["state"] == "not_recorded", answer
