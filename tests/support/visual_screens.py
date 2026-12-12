"""Shared served worlds for the Daymark screen cases (#1091, T12 of
`console_visual_test_plan.md`).

The browser tier runs against a **real console over a real store** (§2.2); only the provider
seam is the recorded fixture. Two worlds are served here:

* `served_ps9` — the PS9 parking drill's world: the six shipped physics sheets read through the
  real intake, three parked (a doubled tick, a wrong test, a missing name), behind a loopback
  console. It is the `test_quarantine_resolution_b8.py` / `test_tc_console_122_parked_crops.py`
  world, centralised so TC-UI-81, TC-E2E-25 and any later S8 case share one seed.
* `card` / `open_parked` — the two DOM conventions those cases read: a parked card named by the
  text the read puts in it, and the route that opens the page for `class-ps9`.

Nothing here stubs the console's API: the reads and the actions are the shipped ones, and the
oracle is the console's own answer. The intake's page transport is
`verify_sample_materials.ScriptedReader` — the existing PS9 world's deterministic reader, used
because the repo holds no `RecordedFixtureProvider` recording for the PS9 sample PDFs; the plan's
isolation rule names the recorded provider as the only double, so this choice is disclosed as a
plan-versus-fixture gap rather than presented as a recording.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PS9_CLASS = "class-ps9"
SAMPLE_SPEC = REPO_ROOT / "docs" / "live-tests" / "config" / "ps9-forces-01.package.toml"
SAMPLES = REPO_ROOT / "docs" / "live-tests" / "sample-materials"


@contextmanager
def served_ps9(root: Path, monkeypatch: Any) -> Iterator[dict[str, Any]]:
    """The PS9 parking world behind a loopback console.

    Yields `{"origin", "port", "store", "data_dir", "ids"}`; `ids` maps each sheet's stem
    (`S9-001-strong`, …) to its submission id. The three parked sheets are `S9-004` (doubled
    tick), `S9-005` (another test's answers) and `S9-006` (no name).
    """
    import pytest

    pytest.importorskip("pypdfium2")
    from aeh.console import serve_console
    from aeh.ingest import Ingestor, PdfiumRasterizer, PypdfSanitizer, ResidencySlot
    from aeh.orch.cohorts import RosterEntry, create_cohort
    from aeh.pipeline.packages import build_package, read_package_spec
    from aeh.pkg import PackageCatalog
    from aeh.prov import SamplingParams
    from aeh.store import open_store

    for name in ("HARNESS_PROFILE", "HARNESS_FIXTURE_DIR", "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.syspath_prepend(str(SAMPLES))
    import build_sample_materials as sm
    import verify_sample_materials as v

    store = open_store(root / "data")
    server = None
    try:
        built = build_package(store, read_package_spec(SAMPLE_SPEC))
        catalog = PackageCatalog(store.package(built.package_id), package_id=built.package_id,
                                 blobs=store.blobs())
        create_cohort(store, PS9_CLASS, "synthetic",
                      [RosterEntry(full_name=sheet["name"], student_ref=sheet["student"])
                       for sheet in sm.PHYSICS_SHEETS])
        files, reader, blobs = sm.build_all(), v.ScriptedReader(), store.blobs()
        ingestor = Ingestor(store.cohort(PS9_CLASS), blobs, reader, v.TRANSCRIBER,
                            SamplingParams(temperature=0.0), PdfiumRasterizer(),
                            residency=ResidencySlot.for_policy(("transcriber",)),
                            sanitizer=PypdfSanitizer())
        paper = blobs.put(files[f"{sm.PHYSICS_ID}/01-test-paper.pdf"])
        reader.stage(paper, [v.assessment_transcript(sm.PHYSICS_ID)])
        ingestor.ingest_document([paper], kind="assessment", order_hint=[paper])
        ids = {}
        for sheet in sm.PHYSICS_SHEETS:
            blob = blobs.put(files[f"{sm.PHYSICS_ID}/answer-sheets/{sheet['stem']}.pdf"])
            reader.stage(blob, [v.sheet_transcript(sheet)])
            ids[sheet["stem"]] = ingestor.ingest_submission(
                [blob], PS9_CLASS, built.package_version, order_hint=[blob],
                filenames={blob: sheet["stem"] + ".pdf"},
                package_catalog=catalog).submission_id
        server = serve_console(store=store)
        host, port = server.socket.getsockname()[:2]
        yield {"origin": f"http://{host}:{port}", "port": port, "store": store,
               "data_dir": root / "data", "ids": ids}
    finally:
        if server is not None:
            server.terminate()
        try:
            store.close()
        except Exception as error:  # noqa: BLE001 — teardown after the assertions
            if "can only be used in that same thread" not in str(error):
                raise
        for name in ("build_sample_materials", "verify_sample_materials"):
            sys.modules.pop(name, None)


def card(page: Any, marker: str) -> Any:
    """The one parked card whose own text names `marker` (a student's name, or the unmatched
    sentence the read words for a paper with no name)."""
    return page.locator("li.parked-card").filter(has_text=marker).first


def open_parked(page: Any, origin: str) -> None:
    """Open Parked for the PS9 class and wait for its heading."""
    from tests.support import spa

    page.goto(f"{origin}/#/parked?class={PS9_CLASS}", wait_until="networkidle")
    spa.wait_for_screen(page)


__all__ = ["PS9_CLASS", "SAMPLES", "SAMPLE_SPEC", "card", "open_parked", "served_ps9"]
