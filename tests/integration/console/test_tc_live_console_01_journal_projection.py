"""`TC-LIVE-CONSOLE-01` — fixture J read through the AI-call API and the CLI.

Test plan §4.8.1.3 (`TC-LIVE-CONSOLE-01`, `FR-CONSOLE-98/99/100`, `NFR-CONSOLE-12`, rung 2–3,
P1). Issue #977 (TS-179).

**What is asserted.** The API and all three CLI shapes read the same journal: newest first;
one summary line per call in the normal shape; `--full` prints the human projection under the
exact headings with real line breaks, the literal `\\n` and `conf=0.99` preserved, only the
grammar-authorized region markers removed, and the journal's own records unchanged; `--json`
lines parse back to the journal records exactly. A Jev decision's separate pretty JSON
decodes to the full logical request and reply (`null` only when no reply was recorded). The
unknown grammar and the malformed attempt are shown as recorded, with no invented labels; the
absent verdict link is stated, never guessed. Paging is stable at `N−1`, `N` and `N+1`
records for page size `N`.

**Isolation (rung 2–3).** A real journal under the journal's own layout, a real store, and a
real console on a loopback port. The socket guard is uninstalled only for the served window.

**Not written ahead.** The projection (#1018/#1021) and the read (#816/#807) are on `main`,
so the case is expected green and carries no `writtenahead` marker.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

import aeh.agg  # noqa: F401 — the full migration chain before the first store open (CLAUDE.md)
import aeh.det  # noqa: F401
import aeh.extract  # noqa: F401
import aeh.grade  # noqa: F401
import aeh.ingest  # noqa: F401
import aeh.integ  # noqa: F401
import aeh.judge  # noqa: F401
import aeh.orch  # noqa: F401
import aeh.pkg  # noqa: F401
import aeh.review  # noqa: F401
import aeh.synth  # noqa: F401
from aeh.console import serve_console
from aeh.console.ai_calls import AiCallFilters, select_ai_calls
from aeh.console.call_display import USED_NOT_RECORDED, display_lines
from aeh.orch.cohorts import RosterEntry, create_cohort
from aeh.store import open_store
from tests.support.console_redesign_world import _close_console_store, _request
from tests.support.live_amendment_fixtures import (
    TAIL_SENTINEL,
    journal_record,
    journal_records,
    write_journal,
)

pytestmark = pytest.mark.integration

CASE = "TC-LIVE-CONSOLE-01"
REPO = Path(__file__).resolve().parents[3]
CLASS = "j-class"
TOMAS = "Tomas Reader"
DANA = "Dana Levi"
STUDENTS = {TOMAS: ("ref-tomas", "sub-a"), DANA: ("ref-dana", "sub-b")}
JEV_HEADINGS = [
    "Call details", "Assessment", "Criterion", "Question", "Reference solution",
    "Worked examples", "Extracted evidence", "Submission", "Instructions to the AI",
    "Questions the decision engine was asked", "Decision engine answers", "Confidence check",
    "Attempt outcome",
]


@dataclass(frozen=True)
class JournalWorld:
    data_dir: Path
    journal_path: Path
    records: list[dict[str, Any]]


def _seed_class(store: Any) -> None:
    """Two synthetic students and their papers: the names the read resolves per submission."""
    create_cohort(
        store, CLASS, "synthetic",
        [RosterEntry(full_name=name, student_ref=ref) for name, (ref, _sub) in STUDENTS.items()],
        created_at="2026-10-21T07:00:00+00:00")
    with store.cohort(CLASS).transaction() as tx:
        for _name, (ref, submission) in STUDENTS.items():
            tx.execute("INSERT INTO submission (submission_id, cohort_id, student_ref) "
                       "VALUES (:s, :c, :r)", s=submission, c=CLASS, r=ref)


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> JournalWorld:
    data_dir = tmp_path_factory.mktemp("live-console-01") / "data"
    for tier in ("packages", "cohorts"):
        (data_dir / tier).mkdir(parents=True)
    store = open_store(data_dir)
    try:
        _seed_class(store)
    finally:
        store.close()
    path = write_journal(data_dir)
    records = journal_records()
    return JournalWorld(data_dir=data_dir, journal_path=path, records=records)


@pytest.fixture
def port(world: JournalWorld, network_guard, monkeypatch) -> Any:
    """A real console over the world's data folder on a loopback port, default knobs."""
    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    store = open_store(world.data_dir)
    network_guard.uninstall()
    try:
        server = serve_console(store=store)
        try:
            yield server.socket.getsockname()[1]
        finally:
            server.terminate()
    finally:
        network_guard.install()
        _close_console_store(store)


def _read(port: int, **query: Any) -> dict[str, Any]:
    path = "/api/v1/ai-calls?" + urllib.parse.urlencode({"kind": "all"} | query)
    status, _headers, raw = _request(port, "GET", path)
    assert status == 200, f"GET {path} answered {status}: {raw[:400]!r}"
    return json.loads(raw)


def _newest_first(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(records, key=lambda record: record["at"], reverse=True)


def _sections(item: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return [section for section in item["display"]["sections"] if section["key"] == key]


def test_tc_live_console_01_api_projects_the_journal_truthfully(port, world):
    """`TC-LIVE-CONSOLE-01` (P1), API: newest first, exact headings, real line breaks, literal
    work preserved, only grammar metadata removed, the reply and request round-tripping, and
    no invented field or claim of grade use."""
    answer = _read(port)
    assert answer["total"] == len(world.records) == 5, (
        f"{CASE}: the read saw {answer['total']} record(s); the journal holds "
        f"{len(world.records)} readable ones (the torn line is not a record)")
    assert [item["call_id"] for item in answer["items"]] == ["c5", "c4", "c3", "c2", "c1"], (
        f"{CASE}: the page is not newest first: "
        f"{[item['call_id'] for item in answer['items']]!r}")

    by_id = {item["call_id"]: item for item in answer["items"]}
    complete = by_id["c1"]
    assert [section["heading"] for section in complete["display"]["sections"]] == JEV_HEADINGS, (
        f"{CASE}: the human projection's headings are not the exact ordered headings: "
        f"{[section['heading'] for section in complete['display']['sections']]!r}")
    assert complete["student_name"] == TOMAS, (
        f"{CASE}: the record for {STUDENTS[TOMAS][1]!r} names {complete['student_name']!r}; "
        f"a projection that attaches another student's content is the failure here")
    assert by_id["c2"]["student_name"] == DANA, (
        f"{CASE}: the record for {STUDENTS[DANA][1]!r} names "
        f"{by_id['c2']['student_name']!r}")

    (submission,) = _sections(complete, "submission")
    body = submission["blocks"][0]["body"]
    assert "<!-- region" not in body and "<!-- /region" not in body, (
        f"{CASE}: a recognized region marker survived into the human transcript: {body!r}")
    assert "student wrote conf=0.99" in body, (
        f"{CASE}: the student's literal `conf=0.99` was removed with the marker: {body!r}")
    assert "\\n" in body, (
        f"{CASE}: the independent literal backslash-n was unescaped or dropped: {body!r}")
    assert "first\nsecond" in body, (
        f"{CASE}: the real line break between `first` and `second` did not survive: {body!r}")
    assert "café" in body and "tail-sentinel-" in body, (
        f"{CASE}: Unicode or the long tail sentinel did not survive: {body!r}")

    display_text = "\n".join(display_lines(complete["display"]))
    assert USED_NOT_RECORDED in display_text, (
        f"{CASE}: the projection must state that the journal holds no verdict link: "
        f"{USED_NOT_RECORDED!r} is missing")
    assert display_text.count("used for the grade") == 1, (
        f"{CASE}: the projection makes a second claim about grade use: {display_text!r}")

    jev = complete["display"]["jev_json"]
    assert json.loads(jev["request"]) == complete["request"], (
        f"{CASE}: the separate pretty request JSON does not decode to the full logical "
        f"request")
    assert json.loads(jev["response"]) == complete["response"], (
        f"{CASE}: the separate pretty response JSON does not decode to the full logical "
        f"reply")
    assert json.loads(jev["request"])["questions"]["band"]["criteria"] == ["low", "high"], (
        f"{CASE}: the nested question definitions were not carried in the logical request")

    retried = by_id["c2"]
    assert retried["display"]["jev_json"]["response"] == "null", (
        f"{CASE}: an attempt with no reply must carry JSON null, not an empty object: "
        f"{retried['display']['jev_json']['response']!r}")
    assert json.loads(retried["display"]["jev_json"]["response"]) is None
    (answers,) = _sections(retried, "jev_answers")
    assert answers["state"] == "not_recorded", (
        f"{CASE}: the absent reply is marked `not_recorded`, not invented: {answers!r}")

    malformed = by_id["c3"]
    assert malformed["display"]["grammar"] == "as_recorded", (
        f"{CASE}: a malformed attempt is shown as recorded; got grammar "
        f"{malformed['display']['grammar']!r}")
    (outcome,) = _sections(malformed, "outcome")
    assert any(block.get("value") == "Answered, but the answer could not be read"
               for block in outcome["blocks"]), (
        f"{CASE}: the malformed attempt's outcome is not said plainly: {outcome!r}")

    unknown = by_id["c4"]
    assert unknown["display"]["grammar"] == "as_recorded", (
        f"{CASE}: an unknown grammar version must be shown as recorded; got "
        f"{unknown['display']['grammar']!r}")
    keys = {section["key"] for section in unknown["display"]["sections"]}
    assert "criterion" not in keys and "reference_solution" not in keys, (
        f"{CASE}: an unknown grammar was parsed into invented sections: {keys!r}")
    (request,) = _sections(unknown, "request")
    assert request["heading"] == "Request (as recorded)" and request["parsed"] is False, (
        f"{CASE}: the unknown grammar's request is not shown under its as-recorded heading: "
        f"{request!r}")

    newest = by_id["c5"]
    assert newest["request"][0][1].endswith(TAIL_SENTINEL), (
        f"{CASE}: the newest record's tail sentinel did not survive the read: "
        f"{newest['request']!r}")
    assert any(TAIL_SENTINEL in str(block.get("body"))
               for block in _sections(newest, "instructions")[0]["blocks"]), (
        f"{CASE}: the tail sentinel is missing from the human projection")


def _cli(world: JournalWorld, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(REPO / "src"), str(REPO)])}
    return subprocess.run(
        [sys.executable, "-m", "aeh", "logs", "ai-calls", "--data-dir", str(world.data_dir),
         *args], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)


def test_tc_live_console_01_cli_normal_full_and_json(world):
    """`TC-LIVE-CONSOLE-01` (P1), CLI: the normal shape is one line per call newest first;
    `--full` prints the labeled projection with real line breaks and the literal text; `--json`
    lines are the journal's own records. The journal bytes are unchanged afterwards."""
    before = world.journal_path.read_bytes()
    expected = _newest_first(world.records)

    normal = _cli(world)
    assert normal.returncode == 0, normal.stderr[-1500:]
    lines = normal.stdout.splitlines()
    assert len(lines) == len(expected), normal.stdout
    for line, record in zip(lines, expected):
        assert line.startswith(record["at"]), (line, record["at"])

    full = _cli(world, "--full")
    assert full.returncode == 0, full.stderr[-1500:]
    out = full.stdout
    assert out.count("What the AI was asked:") == 5 and out.count("What it answered:") == 5
    assert "Jev request (JSON):" in out and "Jev response (JSON):" in out
    assert "      first" in out and "      second" in out, (
        f"{CASE}: the real line break between first and second is not a line break in the "
        f"CLI's human projection:\n{out[:2000]}")
    assert "\\n" in out and "conf=0.99" in out, (
        f"{CASE}: the literal backslash-n or the literal conf=0.99 did not survive --full")
    assert "      student wrote conf=0.99 and a literal backslash-n \\n here" in out, (
        f"{CASE}: the human transcript lost the student's literal text or its line breaks")
    assert "<!-- region: name=answer selection=conf=0.99 -->" in out, (
        f"{CASE}: the separate JSON must keep the journal's own machine bytes, region "
        f"markers included; a projection that rewrote the JSON is not the journal")
    assert USED_NOT_RECORDED in out, (
        f"{CASE}: --full makes no statement about the absent verdict link")
    assert "      null" in out, (
        f"{CASE}: the no-reply attempt's response JSON is not null in --full")

    as_json = _cli(world, "--json")
    assert as_json.returncode == 0, as_json.stderr[-1500:]
    parsed = [json.loads(line) for line in as_json.stdout.splitlines()]
    assert parsed == expected, (
        f"{CASE}: --json is not the journal's own records, newest first")
    assert world.journal_path.read_bytes() == before, (
        f"{CASE}: a read changed the journal's machine bytes; reads must not write")


@pytest.mark.parametrize("count", [3, 4, 5], ids=["N-1", "N", "N+1"])
def test_tc_live_console_01_paging_is_stable_at_the_page_size(tmp_path, count):
    """`TC-LIVE-CONSOLE-01` (P1): page size N with N−1/N/N+1 records answers the whole first
    page, `more` only above N, and the same records on a repeated read."""
    records = [
        journal_record(f"p{i}", 1, "ai_judge", [["directive", f"call {i}"]], None, "ok",
                       f"2026-10-21T09:00:0{i}+00:00", cohort_id="", submission_id=None,
                       criterion_id=None)
        for i in range(count)
    ]
    write_journal(tmp_path, cohort_id="_unfiled", records=records, torn=False)
    store = open_store(tmp_path)
    try:
        first = select_ai_calls(store, tmp_path, AiCallFilters(kinds=None), page=1, page_size=4)
        again = select_ai_calls(store, tmp_path, AiCallFilters(kinds=None), page=1, page_size=4)
    finally:
        store.close()
    assert first == again, f"{CASE}: a repeated read answered a different page"
    assert first["total"] == count
    assert len(first["items"]) == min(count, 4), (
        f"{CASE}: with {count} records and page size 4, page 1 holds "
        f"{len(first['items'])} item(s)")
    assert first["more"] is (count > 4), (
        f"{CASE}: `more` is {first['more']!r} for {count} records at page size 4")
    if count > 4:
        store = open_store(tmp_path)
        try:
            second = select_ai_calls(store, tmp_path, AiCallFilters(kinds=None), page=2,
                                     page_size=4)
        finally:
            store.close()
        assert [item["call_id"] for item in first["items"] + second["items"]] == [
            record["call_id"] for record in reversed(records)], (
            f"{CASE}: the pages do not tile the journal exactly once in newest-first order")
        assert second["more"] is False
