"""Shared builders for TS-187 (#985): the local release journeys and diagnostic evidence.

Test plan §4.8.1.2 fixes the fixture recipes and §4.8.1.6 the six cross-cutting cases this
module serves. Everything here is a *builder*, never an oracle: a case reads the world it
builds and asserts the plan's own observable outcome. The model boundary is the shipped
`RecordedFixtureProvider` (or a provider that refuses a call the case says must never happen);
the store, the package catalog, the orchestrator and the lifecycle are the shipped modules.

**Disclosed shapes.** `seed_queued_run` re-uses `tests.support.console_world`'s declared
`MCQ_CRITERIA` package shape (two-option bands, the stored key per question) and its
document/region rows, then stops *before* the deterministic pass: a queued run is one whose
units are planned and whose work is not yet done, which is what the queued→running→ready
observation needs. `serve` is `aeh.console.serve_console` over the packaged bundle; the
caller owns termination (the `served_console` fixture does the same).

**No live call.** Nothing here imports a live provider. `REFUSING_PROVIDER` raises
`ProviderUnavailableError` if a model boundary is reached, which is how a case asserts that a
deterministic or nonresponse path makes no call.
"""

from __future__ import annotations

import base64
import threading
from pathlib import Path
from typing import Any, Sequence

# The eleven-module import chain FIRST (CLAUDE.md): every contributor's migrations must be
# registered before the first store open in any process.
import aeh.agg  # noqa: F401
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

from aeh.conf import CohortRef, resolve_run_config
from aeh.orch import Orchestrator, RunKey
from aeh.pkg import PackageCatalog
from aeh.prov import ProviderUnavailableError
from aeh.store import open_store
from tests.support.author_vocabulary import af
from tests.support.conf_builders import edge_cfg
from tests.support.console_world import MCQ_CRITERIA, OPTIONS, STAMP

#: The plan's one-line TXT (§4.8.1.6 SMOKE-01): real prose, a tab and a non-ASCII word, so a
#: preview that returns "some text" without the bytes fails the content oracle.
ONE_LINE_TXT = "Résumé\tA<TAB>B and a one-line answer.\n"

#: The D recipe's three formats, read from the committed F-AUTHOR corpus (the design's own
#: fixtures): a DOCX with a typed tree, a TXT with indentation, and a PDF whose page 2 is
#: image-only. Reading the corpus rather than generating keeps the oracle independent of the
#: parser under test.
D_DOCUMENTS: tuple[tuple[str, Path], ...] = (
    ("AF-14", af("AF-14") / "hist7-rome-01-test-and-grading.docx"),
    ("AF-17", af("AF-17") / "hist6-great-fire-01-prose-test.txt"),
    ("AF-01", af("AF-01") / "hist7-rome-01-test-and-grading.pdf"),
)


class RefusingProvider:
    """A model boundary that refuses every call: the no-model-call arm's witness.

    `estimate_cost` is the one non-model seam M-ORCH's start estimate needs; it reports
    nothing billed, which is honest for a deterministic run.
    """

    def estimate_cost(self, *args: Any, **kwargs: Any) -> Any:
        from aeh.prov import CostEstimate

        return CostEstimate(calls=0, tokens_in=0, tokens_out=0, cost=None)

    def complete(self, *args: Any, **kwargs: Any) -> Any:
        raise ProviderUnavailableError(
            "TS-187: this journey must not reach the model boundary")


REFUSING_PROVIDER = RefusingProvider()


def base64_document(name: str, data: bytes, selection_id: str) -> dict[str, str]:
    """One selected file as the preview/page request bodies carry it (`CT-CONSOLE-34`)."""
    return {
        "name": name,
        "content_base64": base64.b64encode(data).decode("ascii"),
        "selection_id": selection_id,
    }


def image_only_pdf() -> bytes:
    """The D recipe's PDF (§4.8.1.2): page 1 typed `PDF-ONE`, page 2 an image-only `PDF-TWO`.

    Built with the repo's byte-deterministic writer (`harness.corpora.pdf_writer`), so the
    case's fixture is reproducible and the image-only page really has no text layer for the
    preview to find. The image is a small bilevel XObject drawn to fill the page.
    """
    from harness.corpora.pdf_writer import (
        PdfObject, build_pdf, image_object, stream_object)

    page_one = stream_object(
        4, b"<< >>", b"BT /F1 10 Tf 36 752 Td (PDF-ONE) Tj ET\n")
    page_two = stream_object(6, b"<< >>", b"q 500 0 0 650 50 50 cm /Im1 Do Q\n")
    # 8x8, 1 bit per pixel: eight rows of eight paper-white bits (one byte per row).
    image = image_object(7, 8, 8, bytes([0xFF]) * 8)
    return build_pdf([
        PdfObject(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        PdfObject(2, b"<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>"),
        PdfObject(3, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    b"/Contents 4 0 R /Resources << /Font << /F1 8 0 R >> >> >>"),
        page_one,
        PdfObject(5, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    b"/Contents 6 0 R /Resources << /XObject << /Im1 7 0 R >> >> >>"),
        page_two,
        image,
        PdfObject(8, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
    ])


def corpus_documents(af_ids: Sequence[str] | None = None) -> list[dict[str, str]]:
    """The D documents as preview request entries, one selection id each."""
    wanted = set(af_ids) if af_ids is not None else {af_id for af_id, _ in D_DOCUMENTS}
    entries: list[dict[str, str]] = []
    for af_id, path in D_DOCUMENTS:
        if af_id not in wanted:
            continue
        entries.append(base64_document(path.name, path.read_bytes(), f"sel-{af_id}"))
    return entries


def seed_queued_run(
    store: Any,
    *,
    cohort_id: str = "c-ts187",
    run_id: str = "r-ts187",
    package_id: str = "pkg-ts187",
    submissions: int = 2,
    choices: Sequence[Sequence[str | None]] | None = None,
) -> dict[str, Any]:
    """A run whose package, cohort and regions exist and whose units are planned, still queued.

    Deliberately stops before the deterministic pass: the SMOKE-01 case observes the run move
    `queued` → `running` → `results_ready`, so the work must not already be done. The caller
    starts it through M-PIPE's shared command door and the supervisor.
    """
    ids = tuple(f"sub-{cohort_id}-{index + 1:02d}" for index in range(submissions))
    if choices is None:
        choices = [[key for _, _, key in MCQ_CRITERIA] for _ in ids]

    handle = store.package(package_id)
    with handle.transaction() as tx:
        tx.execute("INSERT INTO package (package_id, created_at) VALUES (:p, :t)",
                   p=package_id, t=STAMP)
    catalog = PackageCatalog(handle, package_id=package_id)
    version = catalog.create_version(None)
    for criterion_id, question_id, key in MCQ_CRITERIA:
        catalog.add_criterion(version, criterion_id, question_id=question_id, kind="mcq",
                              band_count=2)
        catalog.add_band(version, criterion_id, 0, "incorrect", 0.0)
        catalog.add_band(version, criterion_id, 1, "correct", 1.0)
        catalog.set_mcq_options(
            version, criterion_id, [(option, f"Option {option}") for option in OPTIONS])
        catalog.set_answer_key(version, criterion_id, key)

    cohort = store.cohort(cohort_id)
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT INTO cohort (cohort_id, consent_class, created_at) "
            "VALUES (:c, 'synthetic', :t)", c=cohort_id, t=STAMP)
        for index, submission_id in enumerate(ids):
            tx.execute(
                "INSERT INTO submission (submission_id, cohort_id, student_ref) "
                "VALUES (:s, :c, :r)", s=submission_id, c=cohort_id,
                r=f"ref-{submission_id}")
            document_id = f"doc-{submission_id}"
            tx.execute(
                "INSERT INTO document (document_id, submission_id, content_hash, created_at) "
                "VALUES (:d, :s, :h, :t)", d=document_id, s=submission_id,
                h=f"hash-{submission_id}", t=STAMP)
            for position, ((_, question_id, _), chosen) in enumerate(
                    zip(MCQ_CRITERIA, choices[index], strict=True)):
                tx.execute(
                    "INSERT INTO document_region (region_id, document_id, page_no, "
                    "element_kind, region_kind, content_state, selection_state, selection, "
                    "position) VALUES (:r, :d, 1, :q, 'selection_mark', 'present', :ss, "
                    ":sel, :pos)",
                    r=f"reg-{document_id}-{question_id}", d=document_id, q=question_id,
                    ss="ambiguous" if chosen is None else "resolved", sel=chosen,
                    pos=position + 1)

    resolved = resolve_run_config(
        edge_cfg(), CohortRef(cohort_id=cohort_id, consent_class="synthetic"))
    orchestrator = Orchestrator(store, clock=lambda: STAMP)
    created = orchestrator.create_run(cohort_id, version, resolved, run_id=run_id)
    orchestrator.enumerate_units(created)
    return {
        "cohort_id": cohort_id,
        "run_id": created,
        "package_id": package_id,
        "package_version_id": version,
        "submissions": ids,
        "run_config": resolved,
    }


def run_key(world: dict[str, Any]) -> RunKey:
    return RunKey(world["cohort_id"], world["run_id"])


class BlockingDrive:
    """A drive door that announces its claim and waits for the test to release it.

    The supervisor's own worker target acquires the claim before calling this, so `entered`
    is the moment the run is genuinely Running; `release` is the test's control of when the
    drive may finish. Barriers, never sleeps (test plan §4.8.1.2).
    """

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self, store: Any, run_id: str, **kwargs: Any) -> Any:
        from aeh.pipeline.driver import run_to_completion

        self.entered.set()
        if not self.release.wait(timeout=60.0):
            raise AssertionError("TS-187: the test never released the drive barrier")
        return run_to_completion(store, run_id, **kwargs)


def wait_until(predicate: Any, what: str, *, timeout_s: float = 30.0) -> Any:
    """Poll `predicate` on a condition with a bounded diagnostic timeout (never a bare sleep)."""
    deadline = threading.Event()
    for _ in range(int(timeout_s / 0.05)):
        value = predicate()
        if value:
            return value
        deadline.wait(0.05)
    raise AssertionError(f"TS-187: timed out waiting for {what}")


def open_world(data_dir: Path) -> Any:
    """A real store over a temporary data folder (the full migration chain is imported above)."""
    return open_store(data_dir)


__all__ = [
    "BlockingDrive",
    "D_DOCUMENTS",
    "ONE_LINE_TXT",
    "REFUSING_PROVIDER",
    "RefusingProvider",
    "base64_document",
    "corpus_documents",
    "image_only_pdf",
    "open_world",
    "run_key",
    "seed_queued_run",
    "wait_until",
]
