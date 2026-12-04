"""`TC-LIVE-CONSOLE-04` — `FR-CONSOLE-102`/`FR-CONSOLE-103`: run reads and lifecycle actions
never fabricate success, and a keyed paper upload is read once per registry epoch.

Test plan §4.8.1.3, issue #983 (TS-185). Traces to `FR-CONSOLE-102`/`FR-CONSOLE-103`;
relied-on clauses `CT-CONSOLE-64`/`CT-CONSOLE-65`; rung 3, P0.

Two arms, each a named part of the same case family:

* **Upload** (`FR-CONSOLE-103`) — shipped today (#1002): a real console over a real store,
  the shipped upload handler, and the console's own paper-reading registry. A replay of the
  same class/operation/file key and digest is acknowledged without a second queue entry; a
  different class, digest or declared bytes is refused; an epoch from before a restart is
  unavailable and queues nothing. Green, unmarked.
* **Run controls** (`FR-CONSOLE-102`) — #1001's surface is not in the tree yet: the
  enumerated `pause-run`/`resume-run`/`stop-run`/`cancel-run`/`delete-run` routes and the
  revision/actions projection do not exist. The arm is written against detailed design
  §4.8.7's matrix (`202/400/404/409/503`, legacy `dispatched:false`) and carries
  `writtenahead`; its `WRITTEN_AHEAD_BLOCKERS` entry is keyed on #1001 and resolves when all
  five routes exist. Remove the marker, never the test, when #1001 closes.

Isolation: rung 3. Real store, real loopback console, shipped upload handler; the reading
worker's model boundary is the recorded provider (the uploaded blank page has no recording,
so the worker fails closed without a network call — irrelevant to the queue-entry oracle).
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import sqlite3
import urllib.parse
from dataclasses import dataclass
from typing import Any

import pytest
from pypdf import PdfWriter

from aeh.conf import parse_config_document
from aeh.console import serve_console
from aeh.store import open_store
from tests.support.author_vocabulary import RECORDINGS
from tests.support.console_redesign_world import (
    _close_console_store,
    _get_json,
    _request,
    served_authoring,
    wait_for_job,
)
from tests.support.console_world import seed_scored_run
from tests.support.eng7_sample import DEV_CI_CONFIG

pytestmark = pytest.mark.integration

ENUMERATED = ("pause-run", "resume-run", "stop-run", "cancel-run", "delete-run")
ACTION_KEYS = ("actions", "available_actions", "controls")
REVISION_KEYS = ("revision", "run_revision")



@dataclass
class _ServedUpload:
    """A real console and the seams to restart it over the same store."""

    server: Any
    port: int
    store: Any
    data_dir: Any
    cfg: Any
    config_path: str

    def restart(self) -> None:
        """Serve a fresh console over the same store. Its paper registry is new, so every
        key prepared before the restart names an epoch this console has never held."""
        self.server.terminate()
        self.server = serve_console(store=self.store, cfg=self.cfg,
                                    config_path=self.config_path)
        self.port = self.server.port


@pytest.fixture
def upload_console(tmp_data_dir, network_guard, monkeypatch):
    """A real console whose composed intake config is the recorded dev-ci chain, so the
    upload's consent/config preflight resolves (the `served_authoring` fixture's raw dict
    panel is the authoring service's shape, not the run-start composer's)."""
    for name in ("CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HARNESS_PROFILE", "dev-ci")
    monkeypatch.setenv("HARNESS_FIXTURE_DIR", str(RECORDINGS))
    store = open_store(tmp_data_dir)
    cfg = parse_config_document(DEV_CI_CONFIG.read_text(encoding="utf-8"), "toml")
    network_guard.uninstall()
    try:
        server = serve_console(store=store, cfg=cfg, config_path=str(DEV_CI_CONFIG))
    except BaseException:
        network_guard.install()
        _close_console_store(store)
        raise
    console = _ServedUpload(server=server, port=server.port, store=store,
                            data_dir=tmp_data_dir, cfg=cfg,
                            config_path=str(DEV_CI_CONFIG))
    try:
        yield console
    finally:
        try:
            console.server.terminate()
        finally:
            network_guard.install()
            _close_console_store(store)


# --- shared HTTP helpers -----------------------------------------------------------------------


def _pdf() -> bytes:
    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(buffer)
    return buffer.getvalue()


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _upload(port: int, query: dict[str, str], data: bytes) -> tuple[int, dict[str, Any]]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        connection.request(
            "POST", "/api/v1/uploads?" + urllib.parse.urlencode(query), body=data,
            headers={"Content-Length": str(len(data))})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def _papers(port: int, cohort_id: str) -> dict[str, Any]:
    status, _headers, raw = _request(
        port, "GET", f"/api/v1/papers?cohort_id={urllib.parse.quote(cohort_id)}")
    assert status == 200, f"GET /api/v1/papers answered {status}: {raw[:400]!r}"
    return json.loads(raw)


def _query(port: int, world: Any, data: bytes, **overrides: str) -> dict[str, str]:
    query = {
        "read": "1",
        "cohort_id": world.cohort_id,
        "package_version": world.package_version_id,
        "kind": "sheet",
        "filename": "sheet.pdf",
        "operation_key": "op-console-04",
        "file_key": "file-console-04",
        "registry_epoch": _papers(port, world.cohort_id)["registry_epoch"],
        "digest": _digest(data),
    }
    query.update(overrides)
    return query


# --- TC-LIVE-CONSOLE-04, the upload arm (green) -----------------------------------------------


def test_tc_live_console_04_a_keyed_replay_queues_one_read_and_refusals_queue_none(
    upload_console,
) -> None:
    """`TC-LIVE-CONSOLE-04` / `FR-CONSOLE-103` (rung 3): the same key and digest is read once;
    a different class/digest/bytes and a stale epoch queue nothing."""
    store = upload_console.store
    world = seed_scored_run(store, submissions=1)
    other = seed_scored_run(
        store, cohort_id="c-console-04-other", run_id="r-console-04-other",
        package_id="pkg-console-04-other", submissions=1)
    port = upload_console.port
    data = _pdf()
    query = _query(port, world, data)
    epoch = query["registry_epoch"]

    status, first = _upload(port, query, data)
    assert (status, first.get("receipt")) == (200, "accepted"), first
    job_id = first["job_id"]

    status, replay = _upload(port, query, data)
    assert (status, replay["receipt"]) == (200, "replayed"), replay
    assert replay["job_id"] == job_id, (
        "the replay was acknowledged under another job, so a second read queued")

    # The same operation key for another class is a conflict, even with a fresh file key.
    status, other_class = _upload(
        port, dict(query, cohort_id=other.cohort_id, file_key="file-other"), data)
    assert status == 409 and other_class["receipt"] == "conflict", other_class
    assert other_class.get("dispatched") is False and "job_id" not in other_class, other_class

    # Same slot, different declared digest: conflict before anything is queued.
    other_bytes = _pdf() + b"\n%different"
    status, conflict = _upload(
        port, dict(query, digest=_digest(other_bytes)), other_bytes)
    assert status == 409 and conflict["receipt"] == "conflict", conflict
    assert conflict.get("dispatched") is False and "job_id" not in conflict, conflict

    # A fresh key whose declared digest is not the bytes that arrived: refused, nothing queued.
    status, mismatch = _upload(
        port, _query(port, world, data, operation_key="op-mismatch",
                     file_key="file-mismatch", digest=_digest(other_bytes)), data)
    assert status == 400 and mismatch["receipt"] == "refused", mismatch
    assert mismatch.get("dispatched") is False and "job_id" not in mismatch, mismatch

    job = wait_for_job(port, job_id)
    assert job["progress"]["total"] == 1, (
        f"the class's queue holds {job['progress']['total']} entries after one accepted "
        "upload and one replay; a replay or a refusal queued a read")

    # Restart the console: the epoch captured before it is now unknown, and resending it is
    # unavailable rather than a blind fresh read.
    upload_console.restart()
    status, stale = _upload(upload_console.port, dict(query, registry_epoch=epoch), data)
    assert status == 409 and stale["receipt"] == "unavailable", stale
    assert stale.get("dispatched") is False and "job_id" not in stale, stale
    jobs = _get_json(upload_console.port, "/api/v1/jobs")
    assert not [job for job in jobs["jobs"] if job.get("kind") == "paper_intake"], (
        "a stale-epoch resend queued a read on the restarted console")


# --- TC-LIVE-CONSOLE-04, the run-control arm (written ahead of #1001) --------------------------


def _actions_of(view: dict[str, Any]) -> list[str] | None:
    for key in ACTION_KEYS:
        value = view.get(key)
        if isinstance(value, list):
            return [entry.get("action", entry.get("slug", entry)) if isinstance(entry, dict)
                    else str(entry) for entry in value]
    return None


def _revision_of(view: dict[str, Any]) -> object:
    for key in REVISION_KEYS:
        if view.get(key) is not None:
            return view[key]
    return None


def _success(payload: dict[str, Any]) -> bool:
    return (payload.get("dispatched") is True or payload.get("accepted") is True
            or payload.get("receipt") == "accepted")


def _post(port: int, slug: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    status, _headers, raw = _request(port, "POST", f"/api/v1/actions/{slug}", body)
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, {"raw": raw.decode("utf-8", "replace")[:400]}


class _UnavailableStore:
    """The console's store with its cohort authority refusing: the design's `503` stimulus."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    @property
    def data_dir(self) -> Any:
        return self._inner.data_dir

    def cohort(self, *_args: Any, **_kwargs: Any) -> Any:
        raise sqlite3.OperationalError("database is locked")

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


@pytest.mark.writtenahead
def test_tc_live_console_04_run_reads_and_controls_never_fabricate_success(
    served_authoring,
) -> None:
    """`TC-LIVE-CONSOLE-04` / `FR-CONSOLE-102` (written ahead of #1001): Jobs, Monitor and
    the target run agree on one revision and one enumerated action set, and the control
    matrix answers `202/400/404/409/503` with the legacy `dispatched:false` never success."""
    server, port, store, _data_dir = served_authoring
    world = seed_scored_run(store, submissions=1)
    with store.cohort(world.cohort_id).transaction() as tx:
        tx.execute("UPDATE run SET status='running' WHERE run_id=:r", r=world.run_id)

    problems: list[str] = []
    monitor = _get_json(port, f"/api/v1/monitor?run_id={world.run_id}")
    past = _get_json(port, "/api/v1/past-tests")
    past_run = next((run for run in past.get("runs", [])
                     if run.get("run_id") == world.run_id), None)
    if past_run is None:
        problems.append("past-tests does not list the run, so its revision cannot agree")
        past_run = {}
    if monitor.get("status") != "running":
        problems.append(f"monitor status is {monitor.get('status')!r}, not 'running'")
    if past_run.get("status") != "running":
        problems.append(f"past-tests status is {past_run.get('status')!r}, not 'running'")

    revision = _revision_of(monitor)
    if revision is None:
        problems.append("the run read exposes no revision; a command cannot name the one it saw")
    actions = _actions_of(monitor)
    if actions is None:
        problems.append(
            "the run read exposes no enumerated actions; Jobs/Monitor cannot show the "
            "same controls")
    else:
        missing = sorted(set(ENUMERATED) - set(actions))
        if missing:
            problems.append(f"the run read omits the enumerated operations {missing}")
    if past_run:
        if _revision_of(past_run) != revision:
            problems.append(
                f"Monitor and past-tests disagree on the revision "
                f"({_revision_of(past_run)!r} vs {revision!r})")
        if _actions_of(past_run) is not None and _actions_of(past_run) != actions:
            problems.append("Monitor and past-tests disagree on the operations")

    expected_revision = revision if revision is not None else 1
    valid = {"cohort_id": world.cohort_id, "run_id": world.run_id,
             "command_id": "cmd-console-04", "expected_revision": expected_revision}
    status, accepted = _post(port, "pause-run", valid)
    if status != 202:
        problems.append(f"pause-run on a valid command answered {status}, not 202: {accepted!r}")
    elif not _success(accepted):
        problems.append(f"the 202 answer is not a durable acceptance: {accepted!r}")

    status, malformed = _post(port, "pause-run", {"run_id": world.run_id})
    if status != 400:
        problems.append(f"a malformed command answered {status}, not 400: {malformed!r}")

    status, out_of_scope = _post(port, "resume-run", dict(valid, run_id="no-such-run-04"))
    if status != 404:
        problems.append(f"an unknown run answered {status}, not 404: {out_of_scope!r}")

    stale_revision = expected_revision - 1 if isinstance(expected_revision, int) else 0
    status, refused = _post(port, "stop-run", dict(valid, expected_revision=stale_revision))
    if status != 409:
        problems.append(f"a stale revision answered {status}, not 409: {refused!r}")

    original = server.app._store
    server.app._store = _UnavailableStore(original)
    try:
        status, unavailable = _post(port, "cancel-run", valid)
    finally:
        server.app._store = original
    if status != 503:
        problems.append(f"an unavailable authority answered {status}, not 503: {unavailable!r}")

    status, legacy = _post(port, "cancel-job", {"job_id": "no-such-job-04"})
    if status != 200:
        problems.append(f"the legacy cancel-job alias answered {status}, not 200: {legacy!r}")
    elif legacy.get("dispatched") is not False:
        problems.append(f"the legacy refusal is not marked unsuccessful: {legacy!r}")
    elif _success(legacy):
        problems.append(f"the legacy refusal is represented as success: {legacy!r}")

    assert not problems, (
        "TC-LIVE-CONSOLE-04 (written ahead of #1001): the run-control surface does not yet "
        "satisfy the clause:\n  " + "\n  ".join(problems))
