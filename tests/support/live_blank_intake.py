"""The real-intake world the TS-183 real `Requires` pairs drive (issue #981).

`TC-LIVE-REQ-01` and `TC-LIVE-REQ-03` are consuming-boundary cases: `M-DET` reads the
`answer_fact` rows `M-INGEST` recorded, and `M-ORCH` pins a manifest from the intake state.
A hand-built `AnswerFact` would satisfy neither, so this module stands up the smallest real
intake that produces those rows:

* a synthetic class roster, a clean test paper registered as the assessment whose located
  answer areas are the package's declared questions, and student sheets whose answer-area
  OCR is identical between the "truly empty" and "physically written" variants — the empty
  OCR is not the evidence, the located, pixel-checked area is;
* a real Tier C store, a real blob directory and the real local pixel check
  (`aeh.ingest.area_check`).

**Disclosed seams.** The sanitiser, rasteriser and model are the same scripted seams the
`M-INGEST` contract suites use; the clauses under test read stored rows and page pictures,
not a provider. The package is a draft version built through the shipped `PackageCatalog`.

**Fixture B, instantiated here** (test plan §4.8.1.2): a one-page identified form with a
declared MCQ and/or open answer areas. The multi-page, continuation, retracted-mark and
checklist variants belong to the functional families, not these consuming pairs.
"""

from __future__ import annotations

import io
from typing import Any, Sequence

from aeh.conf import ModelRef
from aeh.ingest import (
    Ingestor,
    PageImage,
    PageReplacement,
    PdfSanitizer,
    ResidencySlot,
    SanitizeResult,
    answer_facts,
)
from aeh.pkg import PackageCatalog, PackageDraft
from aeh.prov import Completion, SamplingParams
from aeh.store import open_store

PACKAGE_ID = "pkg-live-req"
COHORT = "c-live-req"
STUDENT = "amara-o"
SECOND_STUDENT = "bao-w"
PAGE = (1000, 1400)

#: The located answer areas of the one-page identified form, in page pixels,
#: `(x, y, width, height)`.
AREAS = {
    "Q1": (80, 180, 320, 120),
    "Q2": (80, 380, 640, 240),
}

#: The printed prompt the answered fixture repeats (printed words are the assessment's
#: vocabulary; repeating them in Q1 makes the whole-paper lexical signal a real match).
FORM_PROMPT = "the water cycle moves by evaporation then rainfall"


def page_png(*, ink: tuple[int, int, int, int] | None = None,
             size: tuple[int, int] = PAGE,
             areas: dict[str, tuple[int, int, int, int]] | None = None) -> bytes:
    """A clean identified form page: white paper, a printed border and quarter ticks inside
    each answer area (so the local check can place every area on the sheet), plus optional
    physical writing in one box."""
    from PIL import Image, ImageDraw

    image = Image.new("L", size, 255)
    draw = ImageDraw.Draw(image)
    for left, top, width, height in (areas or AREAS).values():
        draw.rectangle((left, top, left + width - 1, top + height - 1), outline=0, width=2)
        for qx in (left + width // 4, left + 3 * width // 4):
            for qy in (top + height // 4, top + 3 * height // 4):
                draw.rectangle((qx - 6, qy - 6, qx + 6, qy + 6), fill=0)
    if ink is not None:
        draw.line((ink[0], ink[1], ink[0] + ink[2], ink[1] + ink[3]), fill=0, width=6)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def blank_region(question: str, area: tuple[int, int, int, int] | None,
                 *, kind: str = "transcribed_text", conf: str = "0.97") -> str:
    attributes = f"kind={kind} question_id={question} state=blank conf={conf}"
    if area is not None:
        attributes += " crop={},{},{},{}".format(*area)
    return f"<!-- region: {attributes} -->\n<!-- /region -->"


def answered_region(question: str, body: str, *, conf: str = "0.97") -> str:
    return (f"<!-- region: kind=transcribed_text question_id={question} "
            f"state=present conf={conf} -->\n{body}\n<!-- /region -->")


def sheet_transcript(*regions: str, name: str | None = STUDENT,
                     printed: str = PACKAGE_ID) -> str:
    head = f"Assessment: {printed}\n"
    if name is not None:
        head += f"Student: {name}\n"
    return head + "\n".join(regions)


def form_transcript(questions: Sequence[str] = tuple(AREAS),
                    areas: dict[str, tuple[int, int, int, int]] | None = None) -> str:
    """The clean test paper's transcript: the identified assessment, its printed prompt and
    one located, empty area per declared question."""
    boxes = areas or AREAS
    regions = [blank_region(question, boxes[question]) for question in questions]
    return f"Assessment: {PACKAGE_ID}\n{FORM_PROMPT}\n" + "\n".join(regions)


def _model() -> ModelRef:
    return ModelRef(role="transcriber", provider="local",
                    build_id="vlm@sha256:cccc", quantization="q4", served_as="served-model")


class ThroughSanitizer(PdfSanitizer):
    def sanitize(self, pdf_bytes, *, strip=True, **kwargs):
        return SanitizeResult(pdf_bytes=pdf_bytes)


class ScriptedRasterizer:
    """One page per source blob, keyed by the blob's raw bytes; every call recorded."""

    def __init__(self) -> None:
        self.pages: dict[bytes, bytes] = {}
        self.calls: list[bytes] = []

    def rasterize(self, pdf_bytes: bytes, dpi: int) -> list[PageImage]:
        from PIL import Image

        self.calls.append(bytes(pdf_bytes))
        png = self.pages[bytes(pdf_bytes)]
        with Image.open(io.BytesIO(png)) as image:
            width, height = image.size
        return [PageImage(page_no=1, png=png, width_px=width, height_px=height)]

    def crop(self, pdf_bytes: bytes, page_no: int, box, dpi: int) -> bytes:
        return b"crop"

    def text_layer(self, pdf_bytes: bytes, page_no: int) -> str:
        return ""


class ScriptedProvider:
    """Page transcripts keyed by (source blob hash, page); V4 escalations answered `match`."""

    def __init__(self) -> None:
        self.texts: dict[tuple[str, int], str] = {}
        self.escalations: list[dict] = []

    def complete(self, prompt, model_ref, params) -> Completion:
        fields = dict(prompt.fields)
        if "page_no" in fields:
            key = (fields["source_blob_hash"], int(fields["page_no"]))
            text = self.texts[key]
        else:
            self.escalations.append(fields)
            text = "match"
        return Completion(text=text, tokens_in=1, tokens_out=1, latency_ms=1,
                          resolved_build=model_ref.build_id,
                          cached_prefix_tokens=0, cost=None)


class IntakeWorld:
    """One store, cohort, roster, package and ingestor over them — the rung-2 world.

    `kinds` names the declared questions in order: `"open"` for an explicit answer area,
    `"mcq"` for a two-choice area. `positive_mcq_bands` writes both keyed bands strictly
    positive, the "positive-minimum rubric" TC-LIVE-REQ-02 needs.
    """

    def __init__(self, tmp_data_dir: Any, name: str, *,
                 kinds: Sequence[str] = ("open", "open"),
                 positive_mcq_bands: bool = False) -> None:
        self.root = tmp_data_dir / f"ts183-{name}"
        self.store = open_store(self.root)
        self.blobs = self.store.blobs()
        self.handle = self.store.cohort(COHORT)
        with self.handle.transaction() as tx:
            tx.execute("INSERT OR IGNORE INTO cohort (cohort_id, consent_class, created_at) "
                       "VALUES (:c, 'synthetic', 'x')", c=COHORT)
            for student in (STUDENT, SECOND_STUDENT):
                tx.execute("INSERT INTO roster (cohort_id, student_ref) VALUES (:c, :r)",
                           c=COHORT, r=student)
        seed = self.store.package(PACKAGE_ID)
        with seed.transaction() as tx:
            tx.execute("INSERT INTO package (package_id, created_at) VALUES (:p, 'x')",
                       p=PACKAGE_ID)
        self.catalog = PackageCatalog(seed, package_id=PACKAGE_ID)
        self.version = self.catalog.create_version(None, PackageDraft(title="live-req"))
        for index, kind in enumerate(kinds, start=1):
            criterion_id = f"C{index}"
            question_id = f"Q{index}"
            if kind == "mcq":
                self.catalog.add_criterion(
                    self.version, criterion_id, question_id=question_id, kind="mcq",
                    max_points=4.0, band_count=2)
                low = 2.0 if positive_mcq_bands else 0.0
                self.catalog.add_band(self.version, criterion_id, 0, "incorrect", low)
                self.catalog.add_band(self.version, criterion_id, 1, "correct", 4.0)
                self.catalog.set_mcq_options(self.version, criterion_id,
                                             [("A", "A"), ("B", "B")])
                self.catalog.set_answer_key(self.version, criterion_id, ("A",))
            else:
                self.catalog.add_criterion(
                    self.version, criterion_id, question_id=question_id, kind="open",
                    max_points=4.0)
        self.rasterizer = ScriptedRasterizer()
        self.provider = ScriptedProvider()
        self.ingestor = Ingestor(
            self.handle, self.blobs, self.provider, _model(),
            SamplingParams(temperature=0.0), self.rasterizer,
            residency=ResidencySlot.for_policy(("transcriber",)),
            sanitizer=ThroughSanitizer(),
        )

    def put(self, png: bytes, transcript: str) -> str:
        content = f"ts183-blob-{len(self.rasterizer.pages)}-{transcript}".encode()
        source = self.blobs.put(content)
        self.rasterizer.pages[content] = png
        self.provider.texts[(source, 1)] = transcript
        return source

    def register_form(self, questions: Sequence[str] = tuple(AREAS),
                      areas: dict[str, tuple[int, int, int, int]] | None = None) -> str:
        source = self.put(page_png(areas=areas), form_transcript(questions, areas))
        return self.ingestor.ingest_document(
            [source], kind="assessment", package_version=self.version,
            package_catalog=self.catalog, filenames={source: "test-paper.png"})

    def submit(self, source: str, name: str = "scan-01.png"):
        return self.ingestor.ingest_submission(
            [source], cohort_id=COHORT, package_version=self.version,
            package_catalog=self.catalog, filenames={source: name})

    def facts(self, submission_id: str, revision: str, version: str | None = None):
        return answer_facts(self.handle, submission_id, revision,
                            version or self.version, package_catalog=self.catalog)

    def revise(self, document_id: str, png: bytes, transcript: str) -> str:
        """Write a replacement revision of the paper (FR-INGEST-05). The new revision runs
        no gate, so it records no facts of its own."""
        source = self.put(png, transcript)
        return self.ingestor.revise_document(
            document_id, [PageReplacement(page_no=1, blob_hash=source)])

    def close(self) -> None:
        self.store.close()


__all__ = [
    "AREAS",
    "COHORT",
    "FORM_PROMPT",
    "IntakeWorld",
    "PACKAGE_ID",
    "SECOND_STUDENT",
    "STUDENT",
    "answered_region",
    "blank_region",
    "form_transcript",
    "page_png",
    "sheet_transcript",
]
