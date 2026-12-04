"""`TC-LIVE-PERF-01` (#985, TS-187) — bounded-resource and latency evidence, diagnostically.

Test plan §4.8.1.6: *"On supported Windows and a second supported local target, repeat 30
render+poll samples with two queued runs, one expiring owner and a multi-page D at configured
maximum. Record p50/p95/p99, response bytes and memory diagnostically. Pass against configured
time/page/decoded bounds; each already-scheduled successful poll at/after expiry must reflect it
(3 s nominal cadence), and semantic preview must not transfer raster pages. No broader SLA
claimed."* Rung 2–3, P1.

**What is a pass here.** The configured bounds are the product's own knobs (`SourceLimits`'s
`max_pages`/`max_seconds`), set to test inputs by the case: an 8-page typed PDF at the page
bound must preview within the seconds bound, every one of 30 samples. The lifecycle bound is
M-ORCH's own owner TTL: after the clock passes it, every poll taken at the nominal 3 s cadence
reads `interrupted`/`owner_expired`. The semantic preview is asserted not to carry raster
bytes; the page read is the only place a picture travels. p50/p95/p99, response bytes and
process RSS are **printed** as diagnostics and not asserted — the plan explicitly refuses to
invent a broader SLA.

**Isolation and the second target.** Rung 3 on this Windows host: the real console server, the
real store, the real preview/renderer, and the real lifecycle. The plan's "a second supported
local target" is a platform-matrix item this worktree cannot execute; it is disclosed here
rather than silently claimed. The clock is injected (`FrozenClock`); no sleeps decide an
outcome.

**Markers.** `integration` and `slow` (30 render samples take seconds, not milliseconds), so the
fast tier excludes it. Not written ahead: #1000's page read and #995's lifecycle are shipped,
and the case is green.
"""

from __future__ import annotations

import json
import statistics
import time

import pytest

from aeh.author import SourceLimits
from aeh.orch import Orchestrator, run_control_intervals
from aeh.pipeline import run_command, run_status
from aeh.store import open_store
from harness.corpora.pdf_writer import PdfObject, build_pdf, stream_object
from tests.support.clock import FrozenClock
from tests.support.console_api_vocabulary import post_json
from tests.support.console_redesign_world import served_console
from tests.support.live_release_journeys import (
    base64_document,
    run_key,
    seed_queued_run,
)

pytestmark = [pytest.mark.integration, pytest.mark.slow]

__all__ = ["served_console"]  # the fixture, imported for pytest

SAMPLES = 30
PAGES = 8
#: The nominal poll cadence the case names.
POLL_STEP_S = 3.0


def _multi_page_pdf(pages: int) -> bytes:
    """A deterministic typed PDF of `pages` pages, each with one line of text."""
    contents = [
        stream_object(4 + index * 2, b"<< >>",
                      b"BT /F1 10 Tf 36 752 Td (PDF-PAGE-" + str(index + 1).encode()
                      + b") Tj ET\n")
        for index in range(pages)
    ]
    page_objects = [
        PdfObject(5 + index * 2,
                  b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents "
                  + str(4 + index * 2).encode() + b" 0 R"
                  b" /Resources << /Font << /F1 3 0 R >> >> >>")
        for index in range(pages)
    ]
    kids = b"[" + b" ".join(str(5 + i * 2).encode() + b" 0 R" for i in range(pages)) + b"]"
    return build_pdf([
        PdfObject(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        PdfObject(2, b"<< /Type /Pages /Kids " + kids + b" /Count "
                  + str(pages).encode() + b" >>"),
        PdfObject(3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        *contents,
        *page_objects,
    ])


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return ordered[index]


def test_tc_live_perf_01_bounded_resource_and_lifecycle(served_console, monkeypatch) -> None:
    """`TC-LIVE-PERF-01`: 30 render samples within the configured bounds, semantic preview
    without raster bytes, and every post-expiry poll reflecting the expiry."""
    monkeypatch.setenv("HARNESS_AUTHOR_PREVIEW_MAX_PAGES", str(PAGES))
    limits = SourceLimits().effective()
    assert limits.max_pages == PAGES, limits

    _server, port, store, _data_dir = served_console
    pdf_bytes = _multi_page_pdf(PAGES)
    document = base64_document("perf.pdf", pdf_bytes, "sel-perf")

    preview_seconds: list[float] = []
    preview_bytes: list[int] = []
    page_bytes: list[int] = []
    page_seconds: list[float] = []
    for _ in range(SAMPLES):
        started = time.perf_counter()
        status, answer = post_json(port, "/api/v1/authoring/preview",
                                   {"documents": [document]})
        preview_seconds.append(time.perf_counter() - started)
        assert status == 200, answer
        preview_bytes.append(len(json.dumps(answer)))
        assert "image_base64" not in json.dumps(answer), (
            "TC-LIVE-PERF-01: the semantic preview carried raster bytes")
        preview = answer["documents"][0]["source_preview"]
        assert preview["page_count"] == PAGES, preview

        started = time.perf_counter()
        status, page_answer = post_json(port, "/api/v1/authoring/preview/page", {
            "selection_id": "sel-perf",
            "content_base64": document["content_base64"],
            "digest": preview["digest"],
            "page": 1,
        })
        page_seconds.append(time.perf_counter() - started)
        assert status == 200, page_answer
        page_bytes.append(len(json.dumps(page_answer)))
        assert page_answer["raster_page"]["image_base64"], page_answer

    # The configured time bound is the only latency assertion; the rest is diagnostic.
    over = [round(sample, 3) for sample in preview_seconds if sample > limits.max_seconds]
    assert not over, (
        f"TC-LIVE-PERF-01: {len(over)} of {SAMPLES} previews exceeded the configured "
        f"{limits.max_seconds}s bound: {over}")
    # The semantic preview transfers no raster: no picture key, and smaller than the page read.
    assert statistics.median(preview_bytes) < statistics.median(page_bytes), (
        f"TC-LIVE-PERF-01: preview {statistics.median(preview_bytes)} B is not smaller than "
        f"page {statistics.median(page_bytes)} B")

    print(
        "TC-LIVE-PERF-01 diagnostics: "
        f"preview p50={_percentile(preview_seconds, 0.50):.3f}s "
        f"p95={_percentile(preview_seconds, 0.95):.3f}s "
        f"p99={_percentile(preview_seconds, 0.99):.3f}s "
        f"bytes={statistics.median(preview_bytes):.0f}; "
        f"page p50={_percentile(page_seconds, 0.50):.3f}s "
        f"p95={_percentile(page_seconds, 0.95):.3f}s "
        f"p99={_percentile(page_seconds, 0.99):.3f}s "
        f"bytes={statistics.median(page_bytes):.0f}; "
        f"rss={_rss_bytes()} B")

    # --- the lifecycle half: two queued runs, one expiring owner, 3 s cadence -----------
    clock = FrozenClock()
    worlds = [
        seed_queued_run(store, cohort_id=f"c-perf-{index}", run_id=f"r-perf-{index}",
                        package_id=f"pkg-perf-{index}")
        for index in range(2)
    ]
    for world in worlds:
        key = run_key(world)
        receipt = run_command(store, key, "start",
                              expected_revision=run_status(store, key, clock=clock).revision,
                              wake=False, clock=clock)
        assert receipt.accepted, receipt
    owned = run_key(worlds[0])
    Orchestrator(store, clock=clock).acquire_driver(owned, "perf-owner")

    ttl = run_control_intervals().ttl_s
    observed: list[tuple[float, str, str | None]] = []
    elapsed = 0.0
    while elapsed < ttl + 2 * POLL_STEP_S:
        status = run_status(store, owned, clock=clock)
        observed.append((elapsed, status.state, status.reason))
        clock.advance(POLL_STEP_S)
        elapsed += POLL_STEP_S
    at_or_after = [(age, state, reason) for age, state, reason in observed if age >= ttl]
    assert at_or_after, observed
    wrong = [entry for entry in at_or_after if entry[1] != "interrupted"
             or entry[2] != "owner_expired"]
    assert not wrong, (
        f"TC-LIVE-PERF-01: polls at/after the {ttl}s owner TTL read {wrong!r}, not "
        "interrupted/owner_expired")
    # The unowned run is still queued: the expiry is the owner's, not a global clock effect.
    assert run_status(store, run_key(worlds[1]), clock=clock).state == "queued"


def _rss_bytes() -> int:
    """The process's resident set, as a diagnostic (Windows via ctypes, POSIX via resource)."""
    try:
        import resource  # type: ignore[import-not-found]

        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    except ImportError:
        pass
    try:
        import ctypes
        from ctypes import wintypes

        class _Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]

        counters = _Counters()
        counters.cb = ctypes.sizeof(_Counters)
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        handle = kernel32.GetCurrentProcess()
        psapi = ctypes.windll.psapi
        psapi.GetProcessMemoryInfo.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(_Counters), ctypes.c_ulong]
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return int(counters.WorkingSetSize)
    except Exception:  # noqa: BLE001 - a diagnostic, never an assertion
        pass
    return 0
