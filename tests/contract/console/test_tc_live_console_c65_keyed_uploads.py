"""`TC-LIVE-CONSOLE-C-65` (issue #975, TS-177) — keyed paper uploads are read once per epoch.

Test plan §4.8.1.4 (`CT-CONSOLE-65`, `FR-CONSOLE-103`), consumed by `M-UI`; rung 3. A real
store, a real `serve_console()` on a loopback port, the shipped upload handler (real chunked
staging into the blob store), and the console's own paper-reading registry. The provider is the
recorded one; the uploaded bytes carry no recording, so the reader fails closed without a
network call, which is irrelevant to the queue-entry oracle.

| Case | Clause | What is asserted |
|---|---|---|
| `TC-LIVE-CONSOLE-C-65` | `CT-CONSOLE-65` | Within one registry epoch, a replay of the same operation/file key and digest is acknowledged as `replayed` and queues no second read; two concurrent equal-key uploads yield exactly one `accepted` and one `replayed` entry under one job. The same key with a different digest is a `conflict`; a declared digest that does not match the bytes is `refused`; an epoch from before a restart is `unavailable` — each queues nothing. |

**Written ahead?** The issue says `yes`, but the implementation landed in #1002 (PR #1014,
`aeh/console/paper_intake.py`). The case is green and unmarked; the stale flag is reported in
the PR.

**Epoch source.** The client learns the epoch from the Papers read (`GET /api/v1/papers`,
`registry_epoch`), which is the shipped client path; the test does not reach into the app for
it.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import threading
import urllib.parse

import pytest
from pypdf import PdfWriter

from aeh.conf import parse_config_document
from aeh.console import serve_console
from aeh.store import open_store
from tests.support.author_vocabulary import RECORDINGS
from tests.support.console_redesign_world import (
    _close_console_store,
    _request,
    wait_for_job,
)
from tests.support.console_world import seed_scored_run
from tests.support.eng7_sample import DEV_CI_CONFIG

pytestmark = pytest.mark.contract


def _pdf() -> bytes:
    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(buffer)
    return buffer.getvalue()


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _upload(port: int, query: dict[str, str], data: bytes) -> tuple[int, dict]:
    """One raw upload: the body is the file, the query carries its key."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        connection.request(
            "POST", "/api/v1/uploads?" + urllib.parse.urlencode(query), body=data,
            headers={"Content-Length": str(len(data))})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def _papers(port: int, cohort_id: str) -> dict:
    status, _headers, raw = _request(
        port, "GET", f"/api/v1/papers?cohort_id={urllib.parse.quote(cohort_id)}")
    assert status == 200, f"GET /api/v1/papers answered {status}: {raw[:400]!r}"
    return json.loads(raw)


@pytest.fixture
def upload_world(tmp_data_dir, network_guard, monkeypatch):
    """A real console over a real store, under the recorded dev-ci chain, with a class and a
    published test version the upload's preflight accepts."""
    for name in ("CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HARNESS_PROFILE", "dev-ci")
    monkeypatch.setenv("HARNESS_FIXTURE_DIR", str(RECORDINGS))
    store = open_store(tmp_data_dir)
    world = seed_scored_run(store, submissions=1)
    cfg = parse_config_document(DEV_CI_CONFIG.read_text(encoding="utf-8"), "toml")
    network_guard.uninstall()
    try:
        server = serve_console(store=store, cfg=cfg, config_path=str(DEV_CI_CONFIG))
    except BaseException:
        network_guard.install()
        _close_console_store(store)
        raise
    try:
        yield server, server.port, world
    finally:
        try:
            server.terminate()
        finally:
            network_guard.install()
            _close_console_store(store)


def _query(port: int, world, data: bytes, **overrides: str) -> dict[str, str]:
    epoch = _papers(port, world.cohort_id)["registry_epoch"]
    query = {
        "read": "1",
        "cohort_id": world.cohort_id,
        "package_version": world.package_version_id,
        "kind": "sheet",
        "filename": "sheet.pdf",
        "operation_key": "op-c65",
        "file_key": "file-c65",
        "registry_epoch": epoch,
        "digest": _digest(data),
    }
    query.update(overrides)
    return query


def test_tc_live_console_c65_a_keyed_replay_queues_one_read_and_refusals_queue_none(upload_world):
    """`TC-LIVE-CONSOLE-C-65` / `CT-CONSOLE-65`: the replay and every refusal shape."""
    server, port, world = upload_world
    data = _pdf()
    query = _query(port, world, data)

    status, first = _upload(port, query, data)
    assert (status, first["receipt"]) == (200, "accepted"), first
    job_id = first["job_id"]
    status, replay = _upload(port, query, data)
    assert (status, replay["receipt"]) == (200, "replayed"), replay
    assert replay["job_id"] == job_id, (
        "the replay was acknowledged under another job, so a second read may have queued")
    job = wait_for_job(port, job_id)
    assert job["progress"]["total"] == 1, (
        f"the class's queue holds {job['progress']['total']} entries after one accepted upload "
        "and one replay; a replay queued a second read")

    # Same operation/file key, a different declared digest: a conflict before anything is
    # queued.
    other = _pdf() + b"\n%different"
    status, conflict = _upload(port, dict(query, digest=_digest(other)), other)
    assert (status, conflict["receipt"]) == (409, "conflict"), conflict
    assert "job_id" not in conflict and conflict["dispatched"] is False, conflict

    # A fresh key whose declared digest is not the bytes that arrived: refused, nothing queued.
    status, mismatch = _upload(
        port, _query(port, world, data, operation_key="op-mismatch",
                     file_key="file-mismatch", digest=_digest(other)), data)
    assert (status, mismatch["receipt"]) == (400, "refused"), mismatch
    assert "job_id" not in mismatch and mismatch["dispatched"] is False, mismatch

    # An epoch from before the console restarted: unavailable, nothing queued, and the client
    # must refresh rather than blindly resubmit.
    status, stale = _upload(port, dict(query, registry_epoch="stale-epoch-c65"), data)
    assert (status, stale["receipt"]) == (409, "unavailable"), stale
    assert "job_id" not in stale and stale["dispatched"] is False, stale

    job = wait_for_job(port, job_id)
    assert job["progress"]["total"] == 1, (
        "a refused upload grew the class's queue; only the accepted upload may add an entry")


def test_tc_live_console_c65_concurrent_equal_keys_queue_one_read(upload_world):
    """`TC-LIVE-CONSOLE-C-65` / `CT-CONSOLE-65`: two equal-key uploads at once, one entry."""
    _server, port, world = upload_world
    data = _pdf()
    query = _query(port, world, data, operation_key="op-concurrent",
                   file_key="file-concurrent")
    barrier = threading.Barrier(2)
    answers: list[tuple[int, dict]] = []
    lock = threading.Lock()

    def send() -> None:
        barrier.wait(timeout=30)
        result = _upload(port, query, data)
        with lock:
            answers.append(result)

    threads = [threading.Thread(target=send) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
        assert not thread.is_alive(), "an upload thread did not finish"

    assert len(answers) == 2, answers
    receipts = sorted(answer["receipt"] for _status, answer in answers)
    assert receipts == ["accepted", "replayed"], (
        f"two concurrent equal-key uploads earned {receipts!r}; exactly one may be accepted")
    job_ids = {answer["job_id"] for _status, answer in answers}
    assert len(job_ids) == 1, (
        f"the two answers name different jobs {job_ids!r}, so a second read queued")
    job = wait_for_job(port, job_ids.pop())
    assert job["progress"]["total"] == 1, (
        f"the concurrent pair queued {job['progress']['total']} reads; the guard must admit "
        "exactly one")
