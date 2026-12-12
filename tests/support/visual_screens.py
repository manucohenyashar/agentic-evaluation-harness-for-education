"""What the Daymark screen cases share.

Two groups of helpers, kept together because the browser cases import one module:

* The VIS-world helpers for T14 (#1093: TC-UI-86…90, TC-REG-34…36). They read the VIS world
  (`visual_world`) through the console's own reads: the results screen, one student's detail,
  the review queue, the configuration, the status and past tests. `open_route` opens a
  fragment route; `mint_provisional_grade` mints the missing "provisional total with a range"
  row through the ledger's append-only rule (FR-GRADE-12); `seed_narrative` writes the one
  narrative row the seeded world lacks for TC-UI-89's 72 ch measure; the rest are the small
  read and formatting helpers the oracles compare against.
* The PS9 served world for T12 (#1091: TC-UI-80…84, TC-E2E-25). `served_ps9` is the PS9
  parking drill's world: the six shipped physics sheets read through the real intake, three
  parked (a doubled tick, a wrong test, a missing name), behind a loopback console. `card`
  and `open_parked` are the two DOM conventions those cases read.

Nothing here stubs the console's API: the reads and the actions are the shipped ones, and the
oracle is the console's own answer. The PS9 intake's page transport is
`verify_sample_materials.ScriptedReader` — the existing PS9 world's deterministic reader, used
because the repo holds no `RecordedFixtureProvider` recording for the PS9 sample PDFs; the
plan's isolation rule names the recorded provider as the only double, so this choice is
disclosed as a plan-versus-fixture gap rather than presented as a recording.

Everything is **test data and pure formatting**. No case here changes the console.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from tests.support import spa, visual_world as vw

REPO_ROOT = Path(__file__).resolve().parents[2]
PS9_CLASS = "class-ps9"
SAMPLE_SPEC = REPO_ROOT / "docs" / "live-tests" / "config" / "ps9-forces-01.package.toml"
SAMPLES = REPO_ROOT / "docs" / "live-tests" / "sample-materials"


def open_route(page: Any, origin: str, route: str, **query: str) -> str:
    """Open one fragment route (with its query, when given) and wait for its heading."""
    url = f"{origin}/#{route}" + (f"?{urlencode(query)}" if query else "")
    page.goto(url, wait_until="networkidle")
    return spa.wait_for_screen(page)


def read(port: int, path: str, **query: Any) -> dict[str, Any]:
    """One console read as its JSON document, through the console's own API."""
    from tests.support.console_redesign_world import _get_json

    suffix = f"?{urlencode({key: str(value) for key, value in query.items()})}" if query else ""
    return _get_json(port, path + suffix)


# --- the reads the cases compare with ---------------------------------------------------------


def results(port: int, world: vw.VisWorld, run: str | None = None) -> dict[str, Any]:
    return read(port, "/api/v1/results/screen", run_id=run or world.run_new)


def student_detail(port: int, world: vw.VisWorld, name: str,
                   run: str | None = None) -> dict[str, Any]:
    return read(port, "/api/v1/results/student-detail", run_id=run or world.run_new,
                submission_id=world.submissions[name])


def review_queue(port: int) -> dict[str, Any]:
    return read(port, "/api/v1/review-queue")


def students_by_name(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {student["full_name"]: student for student in doc["students"]}


# --- TC-UI-87's and TC-REG-34's missing §2.4 row: a provisional total with a range -----------

def mint_provisional_grade(store: Any, world: vw.VisWorld, name: str, low: float,
                           high: float) -> None:
    """Give one student a provisional total with a stored range, by minting a new current
    `submission_grade` revision (the ledger is append-only, FR-GRADE-12): the delivered
    revision is superseded, never edited, and the new one carries `score_low`/`score_high`
    with `boundary_at_risk = 1` and state `provisional` — the shape M-GRADE stores when a
    range reaches the pass line. Nothing about the lines or their confidences changes."""
    cohort = store.cohort(vw.COHORT_ID)
    (row,) = cohort.query(
        "SELECT * FROM submission_grade WHERE run_id = :r AND submission_id = :s "
        "AND is_current = 1", r=world.run_new, s=world.submissions[name])
    fresh = dict(row)
    fresh.update(revision=int(row["revision"]) + 1, is_current=1, superseded_at=None,
                 score_low=low, score_high=high, boundary_at_risk=1, state="provisional")
    with cohort.transaction() as tx:
        tx.execute(
            "UPDATE submission_grade SET is_current = 0, superseded_at = :at "
            "WHERE run_id = :r AND submission_id = :s AND revision = :v",
            at="2026-12-10T00:00:00+00:00", r=world.run_new, s=world.submissions[name],
            v=row["revision"])
        tx.execute(f"INSERT INTO submission_grade ({', '.join(fresh)}) "
                   f"VALUES ({', '.join(':' + column for column in fresh)})", **fresh)


# --- TC-UI-89's feedback paragraph -----------------------------------------------------------

def seed_narrative(store: Any, world: vw.VisWorld, name: str, text: str) -> None:
    """One whole-paper (l2_test) narrative row for a student, through the narrative table's
    own columns — the row M-SYNTH writes and the detail read renders as the feedback."""
    cohort = store.cohort(vw.COHORT_ID)
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT INTO narrative (narrative_id, submission_id, criterion_id, run_id, level, "
            "question_id, text, citations, score_claim_flag) VALUES (:id, :s, NULL, :r, "
            "'l2_test', '', :text, '[]', 0)",
            id=f"n-vis-{name.split()[0].lower()}", s=world.submissions[name],
            r=world.run_new, text=text)


# --- formatting the oracles compare with ------------------------------------------------------


def confidence_pct(value: float | None) -> str | None:
    """A confidence as the screens print it: `round(value × 100)` with its sign (JS
    `Math.round` rounds .5 up, Python's `round` is banker's; `floor(x + 0.5)` is the same
    rule for the non-negative values a confidence takes)."""
    if value is None:
        return None
    return f"{math.floor(value * 100 + 0.5)}%"


def line_confidences(lines: list[dict[str, Any]]) -> list[float]:
    """Every visible line's recorded confidence, ascending — the list TC-UI-87's median
    oracle sorts (a line without one contributes nothing)."""
    return sorted(float(line["confidence"]) for line in lines if line.get("confidence") is not None)


def median(values: list[float]) -> float | None:
    """The middle value (the mean of the two middles for an even count), as Results.tsx's
    own `median` computes it."""
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    return (ordered[middle] if len(ordered) % 2 == 1
            else (ordered[middle - 1] + ordered[middle]) / 2)


def visible_lines(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Every line the Results overview may show: not held back by the blind sample."""
    return [line for student in doc["students"] if student.get("hidden_until_blind") is not True
            for line in student["criteria"] if line.get("hidden_until_blind") is not True]


def band_counts(lines: list[dict[str, Any]]) -> dict[str, int]:
    """The served `confidence_band` counts the ConfidenceDistribution draws (unknown bands
    and no band contribute nothing)."""
    counts = {"high": 0, "medium": 0, "low": 0}
    for line in lines:
        band = line.get("confidence_band")
        if band in counts:
            counts[band] += 1
    return counts


def ch_count(page: Any, handle: Any) -> float:
    """A box's content width in `ch` units of its own font: the width of a "0" span in the
    element's computed font is one `ch` (the same measure the type probe uses)."""
    return float(handle.evaluate(
        """(el) => {
          const cs = getComputedStyle(el);
          const zero = document.createElement('span');
          zero.textContent = '0';
          zero.style.cssText = 'position:absolute;visibility:hidden;white-space:nowrap';
          zero.style.font = cs.font;
          document.body.appendChild(zero);
          const ch = zero.getBoundingClientRect().width;
          zero.remove();
          const r = el.getBoundingClientRect();
          return ch > 0 ? (r.width - parseFloat(cs.paddingLeft)
            - parseFloat(cs.paddingRight)) / ch : 0;
        }"""))


# --- the PS9 parking world (T12, #1091) -------------------------------------------------------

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
    page.goto(f"{origin}/#/parked?class={PS9_CLASS}", wait_until="networkidle")
    spa.wait_for_screen(page)


__all__ = [
    "band_counts", "card", "ch_count", "confidence_pct", "line_confidences", "median",
    "mint_provisional_grade", "open_parked", "open_route", "PS9_CLASS", "read", "results",
    "review_queue", "SAMPLES", "SAMPLE_SPEC", "seed_narrative", "served_ps9",
    "student_detail", "students_by_name", "visible_lines",
]
