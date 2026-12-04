"""`TC-LIVE-SMOKE-01` (#985, TS-187) — the local release smoke: console, store, preview, jobs
and one tiny headless run.

Test plan §4.8.1.6: *"Start local console and fresh migrated store; load built wizard, inspect
a one-line TXT, get Jobs, then start a tiny recorded run headlessly. Expect semantic text and
actual queued→running→ready with a readable result, not merely HTTP success. Failing any step
blocks wider testing."* Rung 3, P0.

**What "not merely HTTP success" means here.** Every step is asserted on its content, not its
status code: the served wizard names the committed bundle and that bundle answers with bytes;
the preview answers the one-line TXT's own text (`Résumé`, the tab, the rest of the line) under
a typed `readable` disposition; Jobs answers a list; and the run's lifecycle is read from
M-ORCH's projection at three distinct moments — `queued` before any worker claims it,
`running` while the claimed drive is held at a barrier, and `results_ready` with a readable
grade record after release. The drive is held by a barrier, never a sleep, so "running" is a
witnessed state and not a race won by luck.

**Isolation.** Rung 3: the real console server on loopback, the real store on a fresh
temporary folder (the full migration chain opens it), the packaged SPA bundle, and M-PIPE's
real supervisor/driver. The model boundary is `REFUSING_PROVIDER`, which raises if reached:
this run is deterministic, so reaching it is a failure, not a double. No live provider, no
network.

**Written-ahead flag.** The issue says "yes", but every surface this case names is shipped
(`M-CONSOLE`, `M-AUTHOR`'s preview, `M-ORCH`'s lifecycle and `M-PIPE`'s supervisor all
landed; #995 is merged), so the case is green and unmarked. No `WRITTEN_AHEAD_BLOCKERS` entry.
"""

from __future__ import annotations

import re
import threading

import pytest

from aeh.orch import Orchestrator
from aeh.pipeline import (
    DriveSpec,
    RunSupervisor,
    run_command,
    run_status,
    thread_launcher,
)
from aeh.grade.results import run_grade_records
from tests.support.console_api_vocabulary import fetch, get_json, post_json
from tests.support.console_redesign_world import served_console
from tests.support.live_release_journeys import (
    BlockingDrive,
    REFUSING_PROVIDER,
    ONE_LINE_TXT,
    base64_document,
    run_key,
    seed_queued_run,
    wait_until,
)

pytestmark = [pytest.mark.integration]

__all__ = ["served_console"]  # the fixture, imported for pytest


def test_tc_live_smoke_01_local_release_smoke(served_console) -> None:
    """`TC-LIVE-SMOKE-01`: wizard, TXT preview, Jobs, then queued→running→ready with a result."""
    _server, port, store, data_dir = served_console

    # 1. The built wizard is served, and the bundle it names answers with real bytes.
    status, _headers, index = fetch(port, "GET", "/")
    assert status == 200, f"TC-LIVE-SMOKE-01: the wizard index answered {status}"
    html = index.decode("utf-8", errors="replace")
    assert '<div id="root">' in html, "TC-LIVE-SMOKE-01: the wizard shell is not the SPA's"
    scripts = re.findall(r'src="(/assets/[^"]+\.js)"', html)
    assert scripts, f"TC-LIVE-SMOKE-01: the wizard names no built bundle: {html[:400]!r}"
    asset_status, _asset_headers, asset = fetch(port, "GET", scripts[0])
    assert asset_status == 200 and len(asset) > 1000, (
        f"TC-LIVE-SMOKE-01: the bundle {scripts[0]!r} answered {asset_status} with "
        f"{len(asset)} bytes")

    # 2. A one-line TXT previews semantically: the typed disposition and the file's own text.
    status, answer = post_json(port, "/api/v1/authoring/preview", {
        "documents": [base64_document("one-line.txt", ONE_LINE_TXT.encode("utf-8"),
                                      "sel-one-line")],
    })
    assert status == 200, f"TC-LIVE-SMOKE-01: the preview answered {status}: {answer!r}"
    (document,) = answer["documents"]
    assert document["selection_id"] == "sel-one-line", document
    preview = document["source_preview"]
    assert preview["disposition"] == "readable", (
        f"TC-LIVE-SMOKE-01: the TXT's disposition is {preview['disposition']!r}, not readable")
    assert preview["digest"], "TC-LIVE-SMOKE-01: the preview reported no source digest"
    text = "".join(block.get("text") or "" for block in preview.get("blocks") or ())
    assert "Résumé" in text and "one-line answer" in text, (
        f"TC-LIVE-SMOKE-01: the preview's semantic text is {text!r}, not the TXT's content")
    assert "\t" in text and "A<TAB>B" in text, (
        f"TC-LIVE-SMOKE-01: the TXT's tab did not survive the preview: {text!r}")

    # 3. Jobs is a real read, not an empty 200.
    status, jobs = get_json(port, "/api/v1/jobs")
    assert status == 200, f"TC-LIVE-SMOKE-01: Jobs answered {status}: {jobs!r}"
    assert isinstance(jobs, dict) and isinstance(jobs.get("jobs"), list), (
        f"TC-LIVE-SMOKE-01: Jobs answered {jobs!r}, not a job list")

    # 4. A tiny deterministic run, started headlessly and witnessed at each lifecycle state.
    world = seed_queued_run(store)
    key = run_key(world)
    queued = run_status(store, key)
    assert queued.state == "not_started", (
        f"TC-LIVE-SMOKE-01: a fresh run reads {queued.state!r}, not not_started")
    receipt = run_command(store, key, "start", expected_revision=queued.revision,
                          wake=False)
    assert receipt.accepted, f"TC-LIVE-SMOKE-01: Start was refused: {receipt!r}"
    assert run_status(store, key).state == "queued", (
        "TC-LIVE-SMOKE-01: an accepted Start did not persist a queued intent")

    drive = BlockingDrive()
    spec = DriveSpec(run_config=world["run_config"], provider=REFUSING_PROVIDER,
                     drive=drive)
    supervisor = RunSupervisor(data_dir, launcher=thread_launcher,
                               spec_for=lambda *_a, **_k: spec)
    supervisor.reconcile_once()
    assert drive.entered.wait(timeout=30.0), (
        "TC-LIVE-SMOKE-01: the supervisor never claimed the queued run")
    running = run_status(store, key)
    assert running.state == "running", (
        f"TC-LIVE-SMOKE-01: the claimed run reads {running.state!r}, not running")
    drive.release.set()
    worker = supervisor.worker(key)
    assert worker is not None
    worker.join(timeout=60.0)
    assert not worker.is_alive(), "TC-LIVE-SMOKE-01: the worker never stopped"

    wait_until(lambda: run_status(store, key).state == "results_ready",
               "the run to become results_ready")
    ready = run_status(store, key)
    assert ready.state == "results_ready", ready
    records = run_grade_records(store, world["run_id"])
    assert records, "TC-LIVE-SMOKE-01: results_ready carries no readable grade record"
    assert all(record.get("submission_id") for record in records), (
        f"TC-LIVE-SMOKE-01: a result record is unnamed: {records!r}")
