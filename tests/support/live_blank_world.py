"""The rung-2/3 fixture world the `TS-180` blank-decision cases share (#978).

Fixture B of test plan §4.8.1.2, instantiated for the functional families
`TC-LIVE-INGEST-01`/`-02` and `TC-LIVE-ADV-01`: a synthetic class roster, a clean test
paper registered as an assessment whose located answer areas are the package's questions,
and student sheets whose answer-area OCR is identical between the "truly empty" and
"physically written" variants. The physical ground truth lives in the images, never in the
parser's transcript.

The sanitiser, rasteriser and model are the same scripted seams every `M-INGEST` contract
suite uses; the clauses under test read stored rows and page pictures, not a provider. The
store, blobs and registered form are real. No live provider is contacted.

This module is test scaffolding: it mirrors `tests/contract/ingest/_doubles.py`'s role for
the TS-172 clause suite, and is intentionally local to the TS-180 cases so a change there
cannot silently re-point another story's oracle.
"""

from __future__ import annotations

import io
from typing import Any, Iterable, Sequence

from aeh.conf import ModelRef
from aeh.ingest import (
    Ingestor,
    PageImage,
    PdfSanitizer,
    ResidencySlot,
    SanitizeResult,
    answer_facts,
)
from aeh.pkg import PackageCatalog, PackageDraft
from aeh.prov import Completion, SamplingParams
from aeh.store import open_store

PACKAGE_ID = "pkg-live-blank"
COHORT = "c-live-blank"
STUDENT = "amara-o"
SECOND_STUDENT = "bao-w"
PAGE = (1000, 1400)

#: The located answer areas of the one-page identified form, in page pixels,
#: `(x, y, width, height)`.
AREAS: dict[str, tuple[int, int, int, int]] = {
    "Q1": (80, 180, 320, 120),
    "Q2": (80, 380, 640, 240),
    "Q3": (80, 700, 640, 240),
}

#: A continuation area for Q2, below its main area: the "incomplete continuation" arm
#: needs a form with two areas for one question.
CONTINUATION = (80, 640, 640, 100)

#: The clipped-area variant: Q2's right edge is 10 px inside the page, so a sheet whose
#: print is shifted 10 px right carries the whole area past the sheet's right edge while
#: the form itself stays entirely in frame.
CLIPPED_AREAS: dict[str, tuple[int, int, int, int]] = {
    "Q1": AREAS["Q1"], "Q2": (700, 380, 290, 240),
}


def page_png(
    *,
    boxes: Iterable[tuple[int, int, int, int]] | None = None,
    ink: tuple[int, int, int, int] | None = None,
    ink_fill: int = 0,
    size: tuple[int, int] = PAGE,
) -> bytes:
    """A clean identified form page: white paper, a printed border and quarter ticks inside
    each answer area (so the local check can place every area), plus optional physical
    writing in one box. The empty sheet is byte-identical to the form."""
    from PIL import Image, ImageDraw

    image = Image.new("L", size, 255)
    draw = ImageDraw.Draw(image)
    for left, top, width, height in (boxes if boxes is not None else AREAS.values()):
        draw.rectangle((left, top, left + width - 1, top + height - 1), outline=0, width=2)
        for qx in (left + width // 4, left + 3 * width // 4):
            for qy in (top + height // 4, top + 3 * height // 4):
                draw.rectangle((qx - 6, qy - 6, qx + 6, qy + 6), fill=0)
    if ink is not None:
        draw.line((ink[0], ink[1], ink[0] + ink[2], ink[1] + ink[3]), fill=ink_fill, width=6)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def shifted_png(
    dx: int = 10,
    *,
    boxes: Iterable[tuple[int, int, int, int]] | None = None,
) -> bytes:
    """The same sheet page with its print shifted `dx` px right — a scan registered off the
    form. The right edge loses only blank paper, so the shift is findable while a
    near-edge answer area leaves the frame."""
    from PIL import Image

    with Image.open(io.BytesIO(page_png(boxes=boxes))) as source:
        shifted = Image.new("L", source.size, 255)
        shifted.paste(source, (dx, 0))
    buffer = io.BytesIO()
    shifted.save(buffer, format="PNG")
    return buffer.getvalue()


def blank_region(
    question: str,
    area: tuple[int, int, int, int] | None,
    *,
    kind: str = "transcribed_text",
    conf: str = "0.97",
    body: str = "",
    selection_state: str | None = None,
) -> str:
    attributes = f"kind={kind} question_id={question} state=blank conf={conf}"
    if area is not None:
        attributes += " crop={},{},{},{}".format(*area)
    if selection_state is not None:
        attributes += f" selection_state={selection_state}"
    return f"<!-- region: {attributes} -->\n{body}\n<!-- /region -->"


def answered_region(question: str, body: str, *, conf: str = "0.97") -> str:
    return (f"<!-- region: kind=transcribed_text question_id={question} "
            f"state=present conf={conf} -->\n{body}\n<!-- /region -->")


def untagged_graphic() -> str:
    """An empty described-graphic region naming no question: a drawing the reader saw but
    could not attribute to a declared question. The empty body with no state is the
    "unrecorded mark" shape the fact rule refuses to read as blank."""
    return "<!-- region: kind=described_graphic -->\n<!-- /region -->"


def sheet_transcript(*regions: str, name: str | None = STUDENT,
                     printed: str = PACKAGE_ID) -> str:
    head = f"Assessment: {printed}\n"
    if name is not None:
        head += f"Student: {name}\n"
    return head + "\n".join(regions)


#: The printed prompt the answered fixture repeats. Printed words are the assessment's
#: vocabulary; repeating them makes the whole-paper lexical signal a real `match`.
FORM_PROMPT = "the water cycle moves by evaporation then rainfall"


def form_transcript(regions: Sequence[str]) -> str:
    return f"Assessment: {PACKAGE_ID}\n{FORM_PROMPT}\n" + "\n".join(regions)


def _model() -> ModelRef:
    return ModelRef(role="transcriber", provider="local",
                    build_id="vlm@sha256:cccc", quantization="q4", served_as="served-model")


class ThroughSanitizer(PdfSanitizer):
    def sanitize(self, pdf_bytes, *, strip=True, **kwargs):
        return SanitizeResult(pdf_bytes=pdf_bytes)


class ScriptedRasterizer:
    """One or more pages per source blob, keyed by the blob's raw bytes; every call recorded."""

    def __init__(self) -> None:
        self.pages: dict[bytes, list[bytes]] = {}
        self.calls: list[bytes] = []

    def rasterize(self, pdf_bytes: bytes, dpi: int) -> list[PageImage]:
        from PIL import Image  # noqa: PLC0415 -- the real decoder, so the reported size is true

        self.calls.append(bytes(pdf_bytes))
        out = []
        for page_no, png in enumerate(self.pages[bytes(pdf_bytes)], start=1):
            with Image.open(io.BytesIO(png)) as image:
                width, height = image.size
            out.append(PageImage(page_no=page_no, png=png, width_px=width, height_px=height))
        return out

    def crop(self, pdf_bytes: bytes, page_no: int, box, dpi: int) -> bytes:
        return b"crop"

    def text_layer(self, pdf_bytes: bytes, page_no: int) -> str:
        return ""


class ScriptedProvider:
    """Page transcripts keyed by (source blob hash, page); V4 escalations answered `match`
    (and never expected on these fixtures) while being recorded separately."""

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


class BlankWorld:
    """One store, cohort, roster, package and ingestor over them — the rung-2/3 world."""

    def __init__(self, tmp_data_dir: Any, name: str,
                 kinds: tuple[str, ...] = ("mcq", "open", "open")) -> None:
        self.root = tmp_data_dir / f"ts180-{name}"
        for sub in ("packages", "cohorts", "blobs"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.store = open_store(self.root)
        self.blobs = self.store.blobs()
        self.handle = self.store.cohort(COHORT)
        with self.handle.transaction() as tx:
            tx.execute("INSERT OR IGNORE INTO cohort (cohort_id, consent_class, created_at) "
                       "VALUES (:c, 'synthetic', 'x')", c=COHORT)
            for student in (STUDENT, SECOND_STUDENT):
                tx.execute("INSERT INTO roster (cohort_id, student_ref) VALUES (:c, :r)",
                           c=COHORT, r=student)
        seed = self.store.package("pkg-ts180")
        with seed.transaction() as tx:
            tx.execute("INSERT INTO package (package_id, created_at) VALUES (:p, 'x')",
                       p=PACKAGE_ID)
        self.catalog = PackageCatalog(seed, package_id=PACKAGE_ID)
        self.version = self.catalog.create_version(None, PackageDraft(title="live-blank"))
        for index, kind in enumerate(kinds, start=1):
            self.catalog.add_criterion(self.version, f"C{index}", question_id=f"Q{index}",
                                       kind=kind, max_points=4.0)
        self.catalog.set_mcq_options(self.version, "C1", [("A", "A"), ("B", "B")])
        self.rasterizer = ScriptedRasterizer()
        self.provider = ScriptedProvider()
        self.ingestor = Ingestor(
            self.handle, self.blobs, self.provider, _model(),
            SamplingParams(temperature=0.0), self.rasterizer,
            residency=ResidencySlot.for_policy(("transcriber",)),
            sanitizer=ThroughSanitizer(),
        )

    def put(self, png: bytes, transcript: str) -> str:
        return self.put_pages([png], [transcript])

    def put_pages(self, pngs: Sequence[bytes], transcripts: Sequence[str]) -> str:
        content = (f"ts180-blob-{len(self.rasterizer.pages)}-"
                   f"{'|'.join(transcripts)}").encode()
        source = self.blobs.put(content)
        self.rasterizer.pages[content] = list(pngs)
        for page_no, transcript in enumerate(transcripts, start=1):
            self.provider.texts[(source, page_no)] = transcript
        return source

    def register_form(self, regions: Sequence[str],
                      boxes: Iterable[tuple[int, int, int, int]] | None = None) -> str:
        source = self.put(page_png(boxes=boxes), form_transcript(regions))
        return self.ingestor.ingest_document(
            [source], kind="assessment", package_version=self.version,
            package_catalog=self.catalog, filenames={source: "test-paper.png"})

    def submit(self, source: str, name: str = "scan-01.png"):
        return self.ingestor.ingest_submission(
            [source], cohort_id=COHORT, package_version=self.version,
            package_catalog=self.catalog, filenames={source: name})

    def facts(self, submission_id: str, revision: str, version: str | None = None,
              catalog: PackageCatalog | None = None):
        return answer_facts(self.handle, submission_id, revision,
                            version or self.version, package_catalog=catalog)

    def close(self) -> None:
        self.store.close()


__all__ = [
    "AREAS",
    "BlankWorld",
    "CLIPPED_AREAS",
    "CONTINUATION",
    "COHORT",
    "FORM_PROMPT",
    "PACKAGE_ID",
    "SECOND_STUDENT",
    "STUDENT",
    "answered_region",
    "blank_region",
    "page_png",
    "sheet_transcript",
    "shifted_png",
    "untagged_graphic",
]
