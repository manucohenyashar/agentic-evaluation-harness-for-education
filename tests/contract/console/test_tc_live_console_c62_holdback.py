"""`TC-LIVE-CONSOLE-C-62` (issue #975, TS-177) — blind holdback on every AI-call read path.

Test plan §4.8.1.4 (`CT-CONSOLE-62`, `NFR-CONSOLE-11`), consumed by `M-UI`; rung 3. A real
store, a real open blind draw (opened through the console's own `settle_draw`), a real
`JsonlCallJournal`, and a real `serve_console()` on a loopback port.

| Case | Clause | What is asserted |
|---|---|---|
| `TC-LIVE-CONSOLE-C-62` | `CT-CONSOLE-62` | While the draw is open, a drawn cell's journal record is absent from the AI-call **list**, from the expansion (`display`) and from the JSON-copy source (`jev_json`); the held sentinel appears nowhere in the answer. The same holds for a class-scoped read without a run id and for a student-filtered read. An undrawn cell's record is served (positive control). A foreign class's record is never served under this class's scope, and is served under its own (scope control). |

**Written ahead?** The issue says `yes`, but the implementation landed in #999 (PR #1018,
`held_back.py`'s `AI_CALLS_READ` drop list). The case is green and unmarked; the stale flag is
reported in the PR.

**Scope of the DOM/clipboard arm.** The clause names "list/expansion/download/copy" and "API/
DOM/clipboard". This provider case is the API source those M-UI paths render and copy; the
built-SPA DOM/clipboard arm is the consuming pair `TC-LIVE-REQ-11` (browser, `tests/browser/
spa/`), which this case does not duplicate. The API half is what makes that pair able to pass:
no sentinel reaches the document it renders.
"""

from __future__ import annotations

import json

import pytest

from aeh.console import serve_console
from aeh.console.blind_actions import settle_draw
from aeh.prov import CallRecord, JsonlCallJournal
from tests.support.console_redesign_world import _request, served_console
from tests.support.console_world import rows, seed_scored_run

pytestmark = pytest.mark.contract

HELD_SENTINEL = "HELD-SENTINEL-C62"
SHOWN_SENTINEL = "SHOWN-SENTINEL-C62"
FOREIGN_SENTINEL = "FOREIGN-SENTINEL-C62"
FOREIGN_COHORT = "c-foreign-c62"
AT = "2026-12-01T10:00:00+00:00"


def _state(sentinel: str) -> str:
    """A pinned-layout Jev state whose directive carries the sentinel, so the value is in the
    raw record, the human section and the JSON-copy source at once."""
    return (
        "### jev_directive\n"
        f"{sentinel}\n\n"
        "### criterion\ncriterion_id: C1\ncriterion_text: Explains the water cycle.\n\n"
        "### question\nprompt_text: Explain the water cycle.\n"
        "reference_solution: Evaporation, condensation, rainfall.\n\n"
        "### exemplars\nexemplars (worked examples for this criterion, in a fixed order):\n"
        "- good: names all three stages\n\n"
        "### submission\n<untrusted_student_content>\n"
        "(no extracted evidence)\nthe submission follows:\nthe student's answer\n"
        "</untrusted_student_content>"
    )


def _record(call_id: str, *, cohort_id: str | None, run_id: str | None,
            submission_id: str | None, criterion_id: str | None,
            sentinel: str) -> CallRecord:
    return CallRecord(
        call_id=call_id, attempt=1, at=AT, kind="jev_decision", cohort_id=cohort_id,
        run_id=run_id, work_id=None, submission_id=submission_id, criterion_id=criterion_id,
        package_id=None, model="fixture/jev@1", resolved_build=None,
        request={"state": _state(sentinel), "questions": {}},
        response={"band": {"band": "high", "confidence": 0.83}}, outcome="ok", error=None,
        tokens_in=12, tokens_out=7, latency_ms=3, cost=None,
    )


@pytest.fixture
def held_world(served_console, tmp_data_dir):
    """A completed run whose draw is open over 15 of its 18 cells, and two journal records: one
    for a drawn cell, one for an undrawn cell (plus a foreign class's record)."""
    server, port, store, _data_dir = served_console
    world = seed_scored_run(store, submissions=6)
    cohort = store.cohort(world.cohort_id)
    with cohort.transaction() as tx:
        tx.execute("UPDATE run SET status='complete' WHERE run_id=:r", r=world.run_id)
        tx.execute(
            "UPDATE criterion_score SET judge_count=1, routing='provisional', "
            "state='provisional_unreviewed' WHERE run_id=:r", r=world.run_id)
    service, state = settle_draw(server.app, world.run_id, open_if_complete=True)
    assert service is not None and state == "open", (
        f"fixture: the draw did not open (state {state!r}); the case needs an active holdback")
    drawn = {(str(item.submission_id), str(item.criterion_id))
             for item in service.blind_draw_items(world.run_id)}
    cells = {(row["submission_id"], row["criterion_id"])
             for row in rows(cohort,
                             "SELECT submission_id, criterion_id FROM criterion_score "
                             "WHERE run_id=:r", r=world.run_id)}
    undrawn = cells - drawn
    assert drawn and undrawn, (
        f"fixture: the draw holds {len(drawn)} of {len(cells)} cells; the case needs both a "
        "drawn and an undrawn cell")
    drawn_cell, undrawn_cell = sorted(drawn)[0], sorted(undrawn)[0]
    sink = JsonlCallJournal(tmp_data_dir)
    sink(_record("call-drawn", cohort_id=world.cohort_id, run_id=world.run_id,
                 submission_id=drawn_cell[0], criterion_id=drawn_cell[1],
                 sentinel=HELD_SENTINEL))
    sink(_record("call-undrawn", cohort_id=world.cohort_id, run_id=world.run_id,
                 submission_id=undrawn_cell[0], criterion_id=undrawn_cell[1],
                 sentinel=SHOWN_SENTINEL))
    sink(_record("call-foreign", cohort_id=FOREIGN_COHORT, run_id=None, submission_id=None,
                 criterion_id=None, sentinel=FOREIGN_SENTINEL))
    return port, world, drawn_cell, undrawn_cell


def _read(port: int, query: str) -> tuple[dict, str]:
    status, _headers, raw = _request(port, "GET", f"/api/v1/ai-calls?{query}")
    assert status == 200, f"GET /api/v1/ai-calls?{query} answered {status}: {raw[:400]!r}"
    return json.loads(raw), raw.decode("utf-8")


def test_tc_live_console_c62_drawn_records_are_absent_from_every_read_path(held_world):
    """`TC-LIVE-CONSOLE-C-62` / `CT-CONSOLE-62`: no list, expansion, JSON copy or alternate
    scope reconstructs a drawn cell's record, while an undrawn record and a foreign class's own
    record are served."""
    port, world, _drawn_cell, _undrawn_cell = held_world

    body, text = _read(port, f"run_id={world.run_id}&kind=all")
    assert [item["call_id"] for item in body["items"]] == ["call-undrawn"], (
        "the drawn cell's journal record is still listed: "
        f"{[item['call_id'] for item in body['items']]!r}")
    assert body["total"] == 1, body["total"]
    assert HELD_SENTINEL not in text, (
        "the held sentinel reached the AI-call answer — the alternative read reconstructed "
        "the withheld record")
    assert SHOWN_SENTINEL in text, "the undrawn positive control is missing"

    undrawn = body["items"][0]
    expanded = json.dumps(undrawn, ensure_ascii=False)
    assert HELD_SENTINEL not in expanded, (
        "the undrawn record's expansion carries the drawn record's held value")
    assert undrawn["display"]["jev_json"] is not None, "precondition: a Jev JSON copy"
    copy_source = undrawn["display"]["jev_json"]["request"] + \
        undrawn["display"]["jev_json"]["response"]
    assert HELD_SENTINEL not in copy_source, (
        "the JSON copy source carries the drawn record's held value")

    # A class-scoped read with no run id still knows the record's own run and holds it back.
    class_body, class_text = _read(port, f"cohort_id={world.cohort_id}&kind=all")
    assert [item["call_id"] for item in class_body["items"]] == ["call-undrawn"], (
        "a class-scoped read reconstructed the drawn cell's record")
    assert HELD_SENTINEL not in class_text

    # The student filter itself works: the undrawn student's read carries its undrawn record.
    undrawn_submission = _undrawn_cell[0]
    undrawn_body, _undrawn_text = _read(
        port, f"run_id={world.run_id}&kind=all&student=ref-{undrawn_submission}")
    assert "call-undrawn" in [item["call_id"] for item in undrawn_body["items"]], (
        "the student filter returned no undrawn record, so the holdback arm below cannot be "
        "distinguished from an empty filter")

    # A student-filtered read of the drawn student never serves the drawn cell's record.
    drawn_submission = _drawn_cell[0]
    student_body, student_text = _read(
        port, f"run_id={world.run_id}&kind=all&student=ref-{drawn_submission}")
    assert "call-drawn" not in [item["call_id"] for item in student_body["items"]], (
        f"the drawn student's record was served: {student_body['items']!r}")
    assert HELD_SENTINEL not in student_text

    # Foreign scope: this class's read never reaches another class's journal folder, and that
    # other class's own read does serve its record (the scope control, not a second holdback).
    assert FOREIGN_SENTINEL not in text, (
        "a record from another class was served under this class's run scope")
    foreign_body, foreign_text = _read(port, f"cohort_id={FOREIGN_COHORT}&kind=all")
    assert [item["call_id"] for item in foreign_body["items"]] == ["call-foreign"], (
        f"the foreign class's own read lost its record: {foreign_body['items']!r}")
    assert FOREIGN_SENTINEL in foreign_text
    assert HELD_SENTINEL not in foreign_text
