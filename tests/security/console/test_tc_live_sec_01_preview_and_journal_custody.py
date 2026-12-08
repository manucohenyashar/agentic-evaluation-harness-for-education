"""`TC-LIVE-SEC-01` — custody across the preview, the journal and the console: harmless
out-of-scope ids, a held-back journal expansion/copy, a benign external reference with a
disconnected sink, and a stored secret sentinel.

Test plan §4.8.1.6 (cross-cutting security), issue #983 (TS-185). Traces to custody,
`NFR-AUTHOR-08`, `NFR-CONSOLE-11`; relied-on clauses `CT-AUTHOR-31` and `CT-CONSOLE-62`;
rung 3, P0.

Two arms, each a named part of the case:

* **External reference** — the preview of a DOCX whose relationship names a non-resolving
  external URL. The source's own text is returned as inert typed data; the sink is never
  contacted; no active markup is returned; no durable study material is written.
* **Held-back / foreign / secret** — the ENG7 console with its blind draw open and journal
  records for a drawn cell, a kept cell and a foreign run. The drawn and foreign content
  never reaches the console list; the AI-calls read is the only detail/copy surface (there
  is no separate per-call route), so the holdback's list-drop is the expansion boundary. The
  kept call's credential is scrubbed; the privileged CLI still reads the drawn record and
  carries no credential or image bytes.

Isolation: rung 3. Real store, real console, real preview/parsers, real journal and real
CLI; the model boundary is the recorded provider. A `loopback_census` records every connect
target and the socket guard refuses anything non-loopback.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import zipfile
from pathlib import Path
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
from tests.support.console_redesign_world import _request, served_console
from tests.support.eng7_console import eng7_console
from tests.support.guards import loopback_census
from tests.support.clock import FrozenClock
from tests.support.prov_contract import flat_ok, model_ref, params, payload
from tests.support.spa import changed_tables, store_digest

pytestmark = pytest.mark.integration

AF = Path(__file__).resolve().parents[3] / "fixtures" / "F-AUTHOR"
DOCX = AF / "AF-15" / "sci7-forces-01-figure-test.docx"

EXTERNAL_URL = "http://external.invalid/live-sec-01"
DRAWN_SENTINEL = "LIVE_SEC_01_DRAWN_ANSWER"
FOREIGN_SENTINEL = "LIVE_SEC_01_FOREIGN_ANSWER"
SECRET_SENTINEL = "sk-live-sec-01-SECRET-0123456789"
IMAGE_SENTINEL = "LIVE_SEC_01_IMAGE_BYTES"
IMAGE_BASE64 = base64.b64encode((IMAGE_SENTINEL * 40).encode()).decode("ascii")


def _external_reference_docx() -> bytes:
    """AF-15 with one external hyperlink relationship: the sink never resolves."""
    out = io.BytesIO()
    with zipfile.ZipFile(DOCX) as source, \
            zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "word/_rels/document.xml.rels":
                data = data.decode("utf-8").replace(
                    "</Relationships>",
                    '<Relationship Id="rIdExt" Type="http://schemas.openxmlformats.org/'
                    'officeDocument/2006/relationships/hyperlink" '
                    f'Target="{EXTERNAL_URL}" TargetMode="External"/></Relationships>',
                ).encode("utf-8")
            elif item.filename == "word/document.xml":
                data = data.decode("utf-8").replace(
                    "</w:body>",
                    '<w:p><w:hyperlink r:id="rIdExt"><w:r><w:t>external reference '
                    "marker</w:t></w:r></w:hyperlink></w:p></w:body>",
                ).encode("utf-8")
            target.writestr(item, data)
    return out.getvalue()


def _preview(port: int, documents: list[dict[str, str]]) -> dict[str, Any]:
    status, _headers, raw = _request(
        port, "POST", "/api/v1/authoring/preview", {"documents": documents})
    assert status == 200, f"POST /api/v1/authoring/preview answered {status}: {raw[:400]!r}"
    return json.loads(raw)


def test_tc_live_sec_01_a_benign_external_reference_is_inert_and_writes_nothing(
    served_console, network_guard, caplog,
) -> None:
    """`TC-LIVE-SEC-01` (NFR-AUTHOR-08, CT-AUTHOR-31, rung 3): the preview never resolves an
    external reference, never returns active markup, stores no new study material, and its
    ordinary logs carry neither the reference nor the document's content."""
    caplog.set_level(logging.DEBUG)
    _server, port, _store, data_dir = served_console
    data = _external_reference_docx()
    before = store_digest(data_dir)
    before_files = {path.relative_to(data_dir).as_posix()
                    for path in data_dir.rglob("*") if path.is_file()}

    network_guard.install()
    with loopback_census(network_guard) as census:
        answer = _preview(port, [{
            "name": "external.docx",
            "content_base64": base64.b64encode(data).decode("ascii"),
            "selection_id": "sel-sec-01",
        }])
    assert network_guard.attempts == [], (
        "the preview reached a non-loopback host: "
        f"{[attempt.address for attempt in network_guard.attempts]}")
    assert all(str(attempt.address).find("127.0.0.1") >= 0
               or str(attempt.address).find("::1") >= 0 for attempt in census), census

    document = answer["documents"][0]
    preview = document["source_preview"]
    assert preview["disposition"] == "readable", preview
    texts = [block["text"] for block in preview["blocks"]]
    assert any("external reference marker" in text for text in texts), texts
    rendered = json.dumps(answer)
    assert EXTERNAL_URL not in rendered, (
        "the preview echoed the external reference URL into its typed answer")
    for active in ("<script", "<a href", "onerror=", "<img src=\"http"):
        assert active not in rendered.lower(), (active, rendered[:400])
    assert EXTERNAL_URL not in caplog.text, (
        "the ordinary logs carried the source's external reference")
    assert "external reference marker" not in caplog.text, (
        "the ordinary logs carried the document's content")

    assert changed_tables(before, store_digest(data_dir)) == [], (
        "the preview wrote durable study material")
    after_files = {path.relative_to(data_dir).as_posix()
                   for path in data_dir.rglob("*") if path.is_file()}
    assert after_files == before_files, sorted(after_files - before_files)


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
    """A programmed local transport whose answer echoes the provider's own key."""

    def send(self, request: Any) -> HttpResponse:
        return flat_ok(text=f"met. {SECRET_SENTINEL}")


def _journal_secret_call(root: Any, served: Any, submission: str, criterion: str) -> None:
    """A real local-provider call carrying an image field and a response that echoes the
    provider's key: the journal's own scrub is the boundary under test."""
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


def test_tc_live_sec_01_held_back_foreign_and_secret_content_stays_out_of_console_and_copy(
    tmp_path, monkeypatch, network_guard, capsys,
) -> None:
    """`TC-LIVE-SEC-01` (NFR-CONSOLE-11, CT-CONSOLE-62, rung 3): harmless out-of-scope ids
    and a drawn expansion/copy never reconstruct withheld content; a stored credential or
    image byte never reaches the console or the CLI."""
    root, work = tmp_path / "data", tmp_path / "work"
    with eng7_console(root, work, monkeypatch, network_guard) as served:
        served.open_draw()
        drawn = sorted(served.drawn_cells())
        judged = sorted(served.judged_cells())
        kept = [cell for cell in judged if cell not in set(drawn)]
        assert drawn and kept
        drawn_submission, drawn_criterion = drawn[0]
        kept_submission, kept_criterion = kept[0]

        _journal_secret_call(root, served, kept_submission, kept_criterion)
        sink = JsonlCallJournal(root)
        sink(_record(call_id="call-drawn", cohort=served.cohort_id, run=served.run_id,
                     submission=drawn_submission, criterion=drawn_criterion,
                     answer=DRAWN_SENTINEL))
        sink(_record(call_id="call-foreign", cohort="foreign-class", run="foreign-run",
                     submission="foreign-submission", criterion="C_Q1",
                     answer=FOREIGN_SENTINEL))

        before = store_digest(root)
        network_guard.install()
        with loopback_census(network_guard) as census:
            status, _headers, answer = _request(
                served.port, "GET",
                f"/api/v1/ai-calls?run_id={served.run_id}&kind=all&page_size=50")
            assert status == 200, answer[:400]
            status, _headers, wrong_run = _request(
                served.port, "GET",
                "/api/v1/ai-calls?run_id=foreign-run&kind=all&page_size=50")
            assert status == 200, wrong_run[:400]
        assert network_guard.attempts == [], (
            "a console read reached a non-loopback host: "
            f"{[attempt.address for attempt in network_guard.attempts]}")
        assert all(str(attempt.address).find("127.0.0.1") >= 0
                   or str(attempt.address).find("::1") >= 0 for attempt in census), census
        assert changed_tables(before, store_digest(root)) == [], (
            "the log read wrote durable state")

        payload = json.loads(answer)
        items = payload["items"]
        ids = {item["call_id"] for item in items}
        assert "call-drawn" not in ids, "the drawn cell's record reached the console list"
        assert "call-foreign" not in ids, "a foreign run's record reached the console list"
        assert DRAWN_SENTINEL not in answer.decode("utf-8"), (
            "a held-back answer reached the authorized JSON")
        assert FOREIGN_SENTINEL not in answer.decode("utf-8")
        assert SECRET_SENTINEL not in answer.decode("utf-8"), (
            "a stored credential reached the authorized JSON")
        assert IMAGE_SENTINEL not in answer.decode("utf-8"), (
            "image bytes reached the authorized JSON")

        # An expansion/copy of the kept call is authorized and carries only its own content;
        # the drawn record has no expansion to fetch.
        kept_item = next(item for item in items
                         if item.get("submission_id") == kept_submission)
        copied = full_text(kept_item, kept_item)
        assert DRAWN_SENTINEL not in copied and FOREIGN_SENTINEL not in copied
        assert SECRET_SENTINEL not in copied and IMAGE_SENTINEL not in copied
        assert not [item for item in json.loads(wrong_run)["items"]
                    if item.get("run_id") == served.run_id], (
            "a wrong-scope read returned this run's records")

    # The privileged CLI is the local audit boundary; it still sees the drawn record, and
    # carries no credential or image bytes.
    from aeh.pipeline import cli

    assert cli.main(["logs", "ai-calls", "--data-dir", str(root), "--run", served.run_id,
                     "--kind", "all", "--json"]) == 0
    printed = capsys.readouterr().out
    cli_ids = {json.loads(line)["call_id"] for line in printed.splitlines() if line.strip()}
    assert "call-drawn" in cli_ids
    assert SECRET_SENTINEL not in printed and IMAGE_SENTINEL not in printed
