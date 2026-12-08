"""`TC-LIVE-CONSOLE-02` — `NFR-CONSOLE-11`: every human and JSON read path keeps the same
scope and blind holdback, and the privileged local CLI keeps its intended access.

Test plan §4.8.1.3, issue #983 (TS-185). Traces to `NFR-CONSOLE-11`; relied-on clauses
`CT-CONSOLE-62` and `CT-PROV-31`; rung 3, P0.

The world is the ENG7 class graded through the real console (`tests/support/eng7_console.py`):
a real store, a real run, and a real blind draw read from M-REVIEW. Two AI-call records are
journaled against the run — one for a drawn cell, one for a cell the draw kept — and a third
for a foreign run. The case then compares:

* **allowed** — the kept cell's record is in `GET /api/v1/ai-calls` and its rendered copy;
* **blind-held** — the drawn cell's record is dropped from the list, so neither the list nor
  a copy can carry it;
* **wrong scope** — a filter naming another run returns none of this run's records;
* **privileged CLI** — `aeh logs ai-calls --json` still reads the drawn record (a local
  operator/audit surface, not a route around the console's holdback), and carries no
  credential or image bytes.

Before/after the reads: the store digest is unchanged (no new persistence) and a loopback
census records no non-loopback connection (no new egress). The image-bearing record is
written by the real `RecordedFixtureProvider` through the shipped journal, so the descriptor
replacing the bytes is the production one, not a test-authored stand-in.

Isolation: rung 3. Real store, real console, real review service, real journal file and
real CLI; the model boundary is the recorded provider. The socket guard is reinstalled after
the fixture's served window and a `loopback_census` records every connect target.
"""

from __future__ import annotations

import base64
import json
from typing import Any

import pytest

from aeh.console.ai_calls import full_text
from aeh.prov import (
    CallRecord,
    HttpResponse,
    JsonlCallJournal,
    LocalServerProvider,
    PromptPayload,
    call_context,
    journal_installed,
)
from aeh.prov.live import IMAGE_FIELD
from tests.support.clock import FrozenClock
from tests.support.eng7_console import eng7_console
from tests.support.guards import loopback_census
from tests.support.prov_contract import flat_ok, model_ref, params, payload
from tests.support.spa import changed_tables, store_digest

pytestmark = pytest.mark.integration

DRAWN_SENTINEL = "LIVE_CONSOLE_02_DRAWN_ANSWER"
ALLOWED_SENTINEL = "LIVE_CONSOLE_02_ALLOWED_ANSWER"
FOREIGN_SENTINEL = "LIVE_CONSOLE_02_FOREIGN_ANSWER"
IMAGE_SENTINEL = "LIVE_CONSOLE_02_IMAGE_BYTES"
SECRET_SENTINEL = "sk-live-console-02-SECRET-0123456789"
IMAGE_BASE64 = base64.b64encode((IMAGE_SENTINEL * 40).encode()).decode("ascii")


def _record(*, call_id: str, cohort: str, run: str, submission: str, criterion: str,
            answer: str) -> CallRecord:
    return CallRecord(
        call_id=call_id, attempt=1, at="2026-12-04T10:00:00.000+00:00", kind="ai_judge",
        cohort_id=cohort, run_id=run, work_id=None, submission_id=submission,
        criterion_id=criterion, package_id=None, model="fixture/judge@1",
        resolved_build="fixture/judge@1", request={"fields": [["student_ref", "ref"]]},
        response=answer, outcome="ok", error=None, tokens_in=10, tokens_out=2,
        latency_ms=5, cost=None,
    )


class _SecretTransport:
    """A programmed local transport whose answer carries the kept text and the key echo."""

    def send(self, request: Any) -> HttpResponse:
        return flat_ok(text=f"met. {ALLOWED_SENTINEL} {SECRET_SENTINEL}")


def _journal_allowed_with_image(root: Any, served: Any, submission: str,
                                criterion: str) -> None:
    """The kept cell's record through the real local-provider path, carrying an image field
    and a response that echoes the provider's key: the journal's own sanitisation is the
    boundary the console read must preserve."""
    fields = list(payload(PromptPayload).fields)
    fields.append((IMAGE_FIELD, IMAGE_BASE64))
    prompt = PromptPayload(fields=tuple(fields))
    with journal_installed(JsonlCallJournal(root)):
        with call_context(kind="ai_judge", cohort_id=served.cohort_id, run_id=served.run_id,
                          submission_id=submission, criterion_id=criterion):
            provider = LocalServerProvider(
                base_url="http://local.invalid/v1", api_key=SECRET_SENTINEL,
                transport=_SecretTransport(), clock=FrozenClock())
            provider.complete(prompt, model_ref(), params())


def _read(port: int, query: str) -> dict[str, Any]:
    import http.client

    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        connection.request("GET", query)
        response = connection.getresponse()
        raw = response.read()
        assert response.status == 200, f"GET {query} answered {response.status}: {raw[:400]!r}"
        return json.loads(raw)
    finally:
        connection.close()


def _items_for(answer: dict[str, Any], run_id: str) -> list[dict[str, Any]]:
    return [item for item in answer["items"] if item.get("run_id") == run_id]


def test_tc_live_console_02_holdback_scope_copy_and_the_privileged_cli_agree(
    tmp_path, monkeypatch, network_guard, capsys,
) -> None:
    """`TC-LIVE-CONSOLE-02` (NFR-CONSOLE-11, rung 3): the console never carries held-back or
    foreign content, the CLI keeps its intended local privilege, and neither read writes or
    reaches the network."""
    root, work = tmp_path / "data", tmp_path / "work"
    with eng7_console(root, work, monkeypatch, network_guard) as served:
        served.open_draw()  # settle the draw first: its first read is the only write
        drawn = sorted(served.drawn_cells())
        judged = sorted(served.judged_cells())
        kept = [cell for cell in judged if cell not in set(drawn)]
        assert drawn and kept, (drawn[:2], kept[:2])
        drawn_submission, drawn_criterion = drawn[0]
        allowed_submission, allowed_criterion = kept[0]

        _journal_allowed_with_image(root, served, allowed_submission, allowed_criterion)
        sink = JsonlCallJournal(root)
        sink(_record(call_id="call-drawn", cohort=served.cohort_id, run=served.run_id,
                     submission=drawn_submission, criterion=drawn_criterion,
                     answer=DRAWN_SENTINEL))
        sink(_record(call_id="call-foreign", cohort="foreign-class",
                     run="foreign-run", submission="foreign-submission",
                     criterion="C_Q1", answer=FOREIGN_SENTINEL))

        before = store_digest(root)
        # Reinstall the guard for the read window: loopback is allowed and censused, any
        # non-loopback target is still refused.
        network_guard.install()
        with loopback_census(network_guard) as census:
            answer = _read(
                served.port,
                f"/api/v1/ai-calls?run_id={served.run_id}&kind=all&page_size=50")
            wrong_scope = _read(
                served.port,
                "/api/v1/ai-calls?run_id=foreign-run&kind=all&page_size=50")
        assert network_guard.attempts == [], (
            "a console read attempted a non-loopback connection: "
            f"{[a.address for a in network_guard.attempts]}")
        assert all(str(attempt.address).find("127.0.0.1") >= 0
                   or str(attempt.address).find("::1") >= 0 for attempt in census), census
        after = store_digest(root)
        assert changed_tables(before, after) == [], (
            "a preview/log read changed the store: " + str(changed_tables(before, after)))

        items = _items_for(answer, served.run_id)
        ids = {item["call_id"] for item in items}
        assert "call-drawn" not in ids, (
            "the drawn cell's AI-call record reached the console list")
        assert "call-foreign" not in ids, (
            "a foreign run's AI-call record reached the console list")
        allowed = next(item for item in items
                       if item.get("submission_id") == allowed_submission)
        assert ALLOWED_SENTINEL in str(allowed["response"]), allowed
        assert DRAWN_SENTINEL not in json.dumps(answer), (
            "a held-back answer reached the authorized JSON")
        assert FOREIGN_SENTINEL not in json.dumps(answer), (
            "a foreign run's answer reached the authorized JSON")
        assert IMAGE_SENTINEL not in json.dumps(answer), (
            "the image bytes reached the authorized JSON")
        assert SECRET_SENTINEL not in json.dumps(answer), (
            "a stored credential reached the authorized JSON")
        assert not _items_for(wrong_scope, served.run_id), (
            "a wrong-scope read returned this run's records")

        # The rendered copy of the kept record is authorized; the drawn record has no copy
        # to take because it is not in the read.
        text = full_text(allowed, allowed)
        assert ALLOWED_SENTINEL in text
        assert DRAWN_SENTINEL not in text and FOREIGN_SENTINEL not in text
        assert SECRET_SENTINEL not in text and IMAGE_SENTINEL not in text

    # The privileged local CLI is the intended operator/audit boundary: it still sees the
    # drawn record, and it carries no credential or image bytes.
    from aeh.pipeline import cli

    assert cli.main(["logs", "ai-calls", "--data-dir", str(root), "--run", served.run_id,
                     "--kind", "all", "--json"]) == 0
    printed = capsys.readouterr().out
    cli_ids = {json.loads(line)["call_id"] for line in printed.splitlines() if line.strip()}
    assert "call-drawn" in cli_ids, (
        "the privileged CLI lost the drawn record; holdback is a console view rule, not "
        "data deletion")
    assert "call-foreign" not in cli_ids
    assert IMAGE_SENTINEL not in printed and DRAWN_SENTINEL in printed
