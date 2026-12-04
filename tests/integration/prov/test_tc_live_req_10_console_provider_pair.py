"""`TC-LIVE-REQ-10` — `M-CONSOLE -> M-PROV`: the console and CLI read the journal the
provider wrote, attempt for attempt, with the same logical values and none of the forbidden
bytes.

Test plan §4.8.1.5 (real `Requires` pairs), issue #983 (TS-185). Traces to
`FR-CONSOLE-78`/`NFR-CONSOLE-11`; relied-on clauses `CT-PROV-14` as amended, `CT-PROV-31`,
`CT-PROV-32`; rung 2–3, P0.

The provider half is the shipped one: a real `RecordedFixtureProvider` replay and a real
`LocalServerProvider` over a programmed local transport (no socket, no provider call). Both
write through the shipped `JsonlCallJournal`; the local call's first attempt is a retryable
503, so the journal holds two records for one logical call. The consumer half is a real
`serve_console()` on a loopback port over the same data folder, plus the privileged
`aeh logs ai-calls --json` path.

What breaks this case: the console or CLI inventing a different logical request/response,
losing or reordering an attempt, failing to label a retried attempt, or carrying a
credential/header/image byte the journal contract forbids. The image is sent in the prompt
as a base64 field, so a console that reads the wire body instead of the journaled logical
payload shows the bytes and fails.

Isolation: rung 2–3. Real journal file, real loopback console, real CLI; the model boundary
is the recorded provider and a programmed local transport, and the socket guard is
uninstalled only for the served window and reinstalled afterwards. No model call is made.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pytest

from aeh.conf import ModelRef
from aeh.console import serve_console
from aeh.prov import (
    HttpResponse,
    JsonlCallJournal,
    LocalServerProvider,
    PromptPayload,
    RecordedFixtureProvider,
    RetryPolicy,
    SamplingParams,
    call_context,
    iter_call_records,
    journal_installed,
)
from aeh.prov.live import IMAGE_FIELD
from tests.support.clock import FrozenClock
from tests.support.console_redesign_world import _close_console_store, _request
from tests.support.prov_contract import completion, flat_ok, model_ref, params, payload

pytestmark = pytest.mark.integration

COHORT = "class-live-req-10"
RUN = "run-live-req-10"
SUBMISSION = "sub-live-req-10"
CRITERION = "C1"
#: A distinct requested build so the two provider paths' records are told apart in the read.
LOCAL_REF = ModelRef(role="judge", provider="ollama", build_id="served-local-live-req-10",
                     quantization="q4", served_as="served-local-live-req-10")
API_KEY = "sk-live-req-10-SECRET-0123456789"
#: A recognizable image payload: long enough to be binary, with a sentinel the console must
#: never carry.
IMAGE_SENTINEL = "LIVE_REQ_10_IMAGE_SENTINEL"
IMAGE_BASE64 = base64.b64encode((IMAGE_SENTINEL * 40).encode()).decode("ascii")
SECRET_IN_ANSWER = "sk-live-req-10-ANSWER-SECRET-9876543210"


def _prompt() -> PromptPayload:
    fields = list(payload(PromptPayload).fields)
    fields.append((IMAGE_FIELD, IMAGE_BASE64))
    return PromptPayload(fields=tuple(fields))


def _http(status: int, body: dict[str, Any]) -> HttpResponse:
    return HttpResponse(status, {}, json.dumps(body).encode("utf-8"))


class _LocalTransport:
    """A programmed local transport: a retryable 503, then the module's flat success."""

    def __init__(self) -> None:
        self.requests: list[Any] = []

    def send(self, request: Any) -> HttpResponse:
        self.requests.append(request)
        if len(self.requests) == 1:
            return _http(503, {"error": "temporarily unavailable"})
        return flat_ok(text=f"met. {SECRET_IN_ANSWER}")


def _journal_calls(data_dir: Path) -> None:
    """One recorded-provider call and one local-provider call (two attempts), journaled."""
    sink = JsonlCallJournal(data_dir)
    with journal_installed(sink):
        context = dict(kind="ai_judge", cohort_id=COHORT, run_id=RUN,
                       submission_id=SUBMISSION, criterion_id=CRITERION)
        with call_context(**context):
            fixture = RecordedFixtureProvider(fixture_dir=data_dir / "fixtures")
            prompt = _prompt()
            fixture.record(prompt, model_ref(), params(), completion(text="met"))
            fixture.complete(prompt, model_ref(), params())

        with call_context(**context):
            local = LocalServerProvider(
                base_url="http://local.invalid/v1", api_key=API_KEY,
                transport=_LocalTransport(), clock=FrozenClock(),
                policy=RetryPolicy(max_attempts=2, backoff_base_ms=0))
            local.complete(_prompt(), LOCAL_REF, params())


def _read(port: int) -> dict[str, Any]:
    status, _headers, raw = _request(
        port, "GET", f"/api/v1/ai-calls?run_id={RUN}&kind=all&page_size=50")
    assert status == 200, f"GET /api/v1/ai-calls answered {status}: {raw[:400]!r}"
    return json.loads(raw)


def _attempts(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The read's items grouped by `call_id`, each group in attempt order."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        grouped.setdefault(str(item["call_id"]), []).append(item)
    for group in grouped.values():
        group.sort(key=lambda item: int(item["attempt"]))
    return grouped


def _forbidden(text: str) -> list[str]:
    found = []
    for label, needle in (("api key", API_KEY), ("image bytes", IMAGE_BASE64),
                          ("answer secret", SECRET_IN_ANSWER), ("authorization header",
                                                                 "Authorization")):
        if needle and needle in text:
            found.append(label)
    return found


@pytest.fixture
def journaled_console(tmp_data_dir, network_guard, monkeypatch):
    """A real console over a folder whose journal two real provider paths already wrote."""
    for name in ("HARNESS_PROFILE", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    _journal_calls(tmp_data_dir)

    from aeh.store import open_store

    store = open_store(tmp_data_dir)
    network_guard.uninstall()
    try:
        server = serve_console(store=store)
    except BaseException:
        network_guard.install()
        _close_console_store(store)
        raise
    _host, port = server.socket.getsockname()[:2]
    try:
        yield port, tmp_data_dir
    finally:
        try:
            server.terminate()
        finally:
            network_guard.install()
            _close_console_store(store)


def test_tc_live_req_10_console_and_cli_read_the_journaled_logical_attempts(
    journaled_console, capsys,
) -> None:
    """`TC-LIVE-REQ-10` (CT-PROV-14/31/32, rung 2–3): the journal is the one record the
    provider, the console and the CLI agree on — logical values, attempt labels, and no
    credential/header/image bytes."""
    port, data_dir = journaled_console

    # The journal itself: one recorded call (one attempt) and one local call (a retried 503
    # then success), all four context fields pinned.
    records = list(iter_call_records(data_dir, COHORT))
    assert len(records) == 3, records
    local = [record for record in records if record["model"] == LOCAL_REF.build_id]
    assert [record["attempt"] for record in local] == [1, 2], local
    assert [record["outcome"] for record in local] == ["retried", "ok"], local
    assert len({record["call_id"] for record in local}) == 1, (
        "the two attempts of one call must share one call_id")
    for record in records:
        assert (record["cohort_id"], record["run_id"], record["submission_id"],
                record["criterion_id"]) == (COHORT, RUN, SUBMISSION, CRITERION), record

    # The console read: the same attempts, grouped and labelled, with the logical request
    # and response as the journal holds them.
    answer = _read(port)
    items = answer["items"]
    assert answer["total"] == 3, (answer["total"], [item["call_id"] for item in items])
    grouped = _attempts(items)
    local_items = next(group for group in grouped.values()
                       if [item["attempt"] for item in group] == [1, 2])
    assert [item["outcome"] for item in local_items] == ["retried", "ok"], local_items
    for item, record in zip(local_items, local):
        assert item["request"] == record["request"], (
            "the console read invented a different logical request from the journal's")
        assert item["response"] == record["response"], (
            "the console read invented a different logical response from the journal's")
        assert item["attempt"] == record["attempt"] and item["outcome"] == record["outcome"]

    # The image field is a descriptor, never the bytes; the credential and header are absent.
    console_json = json.dumps(answer)
    assert _forbidden(console_json) == [], _forbidden(console_json)
    for item in items:
        request = item["request"]
        rendered = json.dumps(request)
        assert IMAGE_SENTINEL not in rendered, (
            "the authorized console JSON carried the image bytes the journal replaces")
        if isinstance(request, list):
            pairs = dict((str(name), str(value)) for name, value in request)
            if IMAGE_FIELD in pairs:
                assert pairs[IMAGE_FIELD].startswith("[page image:"), pairs[IMAGE_FIELD]

    # A JSON round-trip of each logical value is exact (CT-PROV-32's substitutability at the
    # consumer boundary).
    for item in items:
        for field in ("request", "response"):
            assert json.loads(json.dumps(item[field])) == item[field], (item["call_id"], field)

    # The privileged CLI path reads the same records, machine-readable, and carries none of
    # the forbidden bytes either.
    from aeh.pipeline import cli

    assert cli.main(["logs", "ai-calls", "--data-dir", str(data_dir), "--run", RUN,
                     "--kind", "all", "--json"]) == 0
    printed = capsys.readouterr().out
    cli_records = [json.loads(line) for line in printed.splitlines() if line.strip()]
    assert len(cli_records) == 3, printed
    cli_local = sorted(
        (record for record in cli_records if record["model"] == LOCAL_REF.build_id),
        key=lambda record: record["attempt"])
    assert [record["attempt"] for record in cli_local] == [1, 2], cli_local
    assert [record["outcome"] for record in cli_local] == ["retried", "ok"], cli_local
    for record, item in zip(cli_local, local_items):
        assert record["request"] == item["request"]
        assert record["response"] == item["response"]
    assert _forbidden(printed) == [], _forbidden(printed)
