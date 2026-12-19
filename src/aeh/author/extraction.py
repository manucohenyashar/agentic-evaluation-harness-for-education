"""Document extraction: the text layer first, scanned pages through the transcriber.

`M-AUTHOR` owns extraction itself (ADR-44) — `M-INGEST`'s validation ladder is built for
student submissions and must not be dragged along — but it reuses the same two libraries the
submission path uses: `pypdf` for the text layer and `pypdfium2` for rasterizing a page that
has none. A transcribed page rides the profile's transcriber build through `M-PROV` with an
authoring-specific prompt (this module's own template version; the protocol must not drift
into submission vocabulary), gated by `HARNESS_AUTHOR_TRANSCRIBE`.

The fail-fast rule (FR-AUTHOR-13, `CT-AUTHOR-09`) is enforced here: when no document is
readable, or no text could be extracted from any document, `AuthoringInputError` is raised
naming the failing documents — before any reasoning call and before anything is written.
Once at least one document has yielded text, extraction never raises again: a corrupt file
or a failed transcription is recorded per page and the run continues (`CT-AUTHOR-10`).
"""

from __future__ import annotations

import base64
import io
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from aeh.conf import ModelRef
from aeh.ocr_prompts import OcrPrompt, load_authoring_prompt
from aeh.prov import Completion, PromptPayload, SamplingParams

from .errors import AuthoringInputError

LOGGER = logging.getLogger("aeh.author")

#: The versioned transcription prompt (FR-AUTHOR-20's discipline, applied to the fourth
#: prompt this module carries). A bump invalidates the affected recordings on purpose: the
#: request key covers the payload, so a changed prompt misses loudly instead of replaying.
AUTHOR_TRANSCRIBE_TEMPLATE_V = "aeh-author/transcribe/2"

#: The transcription instruction now lives in `docs/prompts/ocr-authoring-prompt.md`
#: (`FR-AUTHOR-40`). `AUTHOR_TRANSCRIBE_TEMPLATE_V` remains the unchanged baseline's
#: identity; an edited instruction gets a digest-derived version from `aeh.ocr_prompts`.

#: The rasterization resolution for a page with no text layer. Deliberately **not** an
#: environment knob (CT-AUTHOR-14 keeps the authoring surface at exactly its declared
#: knobs — three until the intake delta added the size ceiling), and
#: deliberately fixed: the transcription request's key covers the payload, and the image
#: bytes are in the payload — a per-environment DPI would make every recording tree
#: environment-bound. 200 DPI is the submission path's working resolution.
TRANSCRIBE_RASTER_DPI = 200

#: The smallest text layer that counts as one. A photocopied sheet's text layer carries
#: only the copier's stamp — the scan corpus's pages read exactly this way ("Page 1 of 2 -
#: photocopy, no text layer", ~70 characters over an ink-only body) — so a layer this short
#: is a stamp, not content: the page counts as textless and the transcriber reads it.
#: Deliberately **not** an environment knob, for the same reason as the DPI: the decision
#: chooses which pages are transcribed, so a per-environment floor would make every
#: recording tree environment-bound. A real question page is far above it; a typed page
#: that sits below it is transcribed and reads back identically, so the floor can only
#: spend a call, never change what the workflow sees.
TRANSCRIBE_MIN_TEXT_LAYER_CHARS = 100


@dataclass(frozen=True)
class PageText:
    """One page's extracted text, and how it was obtained — the report's provenance record."""

    page_no: int                     # 1-based, as printed on the paper
    text: str
    source: str                      # "text layer" | "transcriber" | "missing"
    failure: str | None = None       # why the page has no text (missing or transcriber)


@dataclass(frozen=True)
class AuthoringDocument:
    """One teacher document as the workflow sees it: its pages, their text, its provenance."""

    path: Path
    name: str
    page_count: int
    pages: tuple[PageText, ...]

    @property
    def text(self) -> str:
        """The document's extracted text: the pages that yielded any, in page order."""
        return "\n\n".join(page.text for page in self.pages if page.text)

    @property
    def has_text(self) -> bool:
        return bool(self.text.strip())

    @property
    def textless_pages(self) -> tuple[int, ...]:
        """The 1-based page numbers that yielded no text — the fail-fast message names them."""
        return tuple(page.page_no for page in self.pages if not page.text)


def extract_documents(
    documents: Sequence[Path],
    *,
    transcriber: ModelRef | None,
    call: Callable[[PromptPayload, ModelRef], Completion],
    transcribe_enabled: bool,
    allow_no_text: bool = False,
    backups: Sequence[ModelRef] = (),
) -> tuple[AuthoringDocument, ...]:
    """Extract every document's text, riding the transcriber where the knob allows.

    `call` is the service's single model-call seam: the same timeout-wrapped, provider-bound
    callable the reasoning steps use, so transcription respects `HARNESS_AUTHOR_TIMEOUT_S`
    and rides `RecordedFixtureProvider` identically (FR-AUTHOR-03: every model call through
    `M-PROV`, and no HTTP client of this module's own).

    Raises `AuthoringInputError` only under FR-AUTHOR-13's own conditions — no document
    readable at all, or no text extractable from any document **while the transcription
    knob is off** — and before any reasoning call. A corrupt file beside readable ones is
    recorded as that document's failure and the run continues, because a partial draft the
    teacher can complete beats no draft at all. With the knob on, a zero-text extraction
    means the transcription itself failed mid-run: the pages stand missing and recorded
    (FR-AUTHOR-02), and the run continues over the quoted empty text — the reasoning items
    land unresolved, both artifacts are still written (CT-AUTHOR-10, the resilience sweep).

    `backups` are the profile's backup page readers (FR-CONF-43): a page the transcriber fails
    on, or returns no text for, is sent to each in turn. Pages here are read one by one and
    quoted to the drafting steps, so one page may come from another reader than its neighbour.

    `allow_no_text` is the mixed-source amendment the intake tier brings (FR-AUTHOR-24):
    when other documents in the same draft have already yielded text through intake, a
    PDF set with no text of its own must not fail the run — its pages stand missing and
    recorded, exactly as a mid-run transcription failure would. The default (`False`)
    keeps the all-PDF behaviour, and every existing call site, unchanged.
    """
    # One snapshot for the whole extraction, taken at its first scanned page: every page in
    # this operation uses the same instruction and identity, even if the file is edited while
    # it runs. A text-only extraction never reads the OCR prompt at all.
    prompt = _PromptSnapshot()
    extracted: list[AuthoringDocument] = []
    failures: list[str] = []
    for path in documents:
        document = _extract_one(Path(path), transcriber=transcriber, call=call,
                                transcribe_enabled=transcribe_enabled, prompt=prompt,
                                backups=backups)
        if document is None:
            continue  # unreadable: _extract_one logged the reason
        extracted.append(document)
        if not document.has_text:
            failures.append(document.name)
    if not extracted or (all(not document.has_text for document in extracted)
                         and not transcribe_enabled and not allow_no_text):
        raise AuthoringInputError(_no_text_message(documents, extracted, failures,
                                                   transcribe_enabled))
    return tuple(extracted)


class _PromptSnapshot:
    """The extraction's OCR instruction, loaded once at its first scanned page."""

    def __init__(self) -> None:
        self._prompt: OcrPrompt | None = None

    def get(self) -> OcrPrompt:
        if self._prompt is None:
            self._prompt = load_authoring_prompt(
                baseline_version=AUTHOR_TRANSCRIBE_TEMPLATE_V)
        return self._prompt


def _extract_one(path: Path, *, transcriber: ModelRef | None,
                 call: Callable[[PromptPayload, ModelRef], Completion],
                 transcribe_enabled: bool,
                 prompt: _PromptSnapshot,
                 backups: Sequence[ModelRef] = ()) -> AuthoringDocument | None:
    """One document's pages, or `None` when it cannot be read at all (reason logged)."""
    try:
        from pypdf import PdfReader
    except ImportError as error:  # pragma: no cover - pypdf is a project dependency
        raise AuthoringInputError(
            f"pypdf is not available; the text layer cannot be read ({error})."
        ) from error
    try:
        reader = PdfReader(io.BytesIO(path.read_bytes()))
        page_count = len(reader.pages)
        if page_count == 0:
            raise ValueError("the PDF holds no pages")
    except Exception as error:  # noqa: BLE001 - any read failure is this document's failure
        LOGGER.warning("document %s is unreadable: %s: %s", path.name,
                       type(error).__name__, error)
        return None
    pages = tuple(
        _page_text(reader, path.name, page_no, transcriber=transcriber, call=call,
                   transcribe_enabled=transcribe_enabled, prompt=prompt, backups=backups)
        for page_no in range(1, page_count + 1)
    )
    return AuthoringDocument(path=path, name=path.name, page_count=page_count, pages=pages)


def _page_text(reader, name: str, page_no: int, *, transcriber: ModelRef | None,
               call: Callable[[PromptPayload, ModelRef], Completion],
               transcribe_enabled: bool, prompt: _PromptSnapshot,
               backups: Sequence[ModelRef] = ()) -> PageText:
    """One page's text: the `pypdf` layer when it has one, the transcriber when it may."""
    try:
        text = (reader.pages[page_no - 1].extract_text() or "").strip()
    except Exception as error:  # noqa: BLE001 - a single bad page never kills the document
        LOGGER.debug("text-layer extraction failed for %s page %d: %s: %s",
                     name, page_no, type(error).__name__, error)
        text = ""
    if len(text) >= TRANSCRIBE_MIN_TEXT_LAYER_CHARS:
        return PageText(page_no=page_no, text=text, source="text layer")
    if not transcribe_enabled:
        return PageText(page_no=page_no, text="", source="missing",
                        failure="no text layer and HARNESS_AUTHOR_TRANSCRIBE=off")
    if transcriber is None:
        return PageText(page_no=page_no, text="", source="missing",
                        failure="no text layer and the profile names no transcriber")
    page = _transcribe_page(reader, name, page_no, transcriber, call, prompt)
    for backup in backups:
        if page.text:
            break
        LOGGER.info("trying backup page reader %s for %s page %d", backup.build_id, name,
                    page_no)
        page = _transcribe_page(reader, name, page_no, backup, call, prompt)
    return page


def _transcribe_page(reader, name: str, page_no: int, transcriber: ModelRef,
                     call: Callable[[PromptPayload, ModelRef], Completion],
                     prompt: _PromptSnapshot) -> PageText:
    """One text-less page through the profile's transcriber build (FR-AUTHOR-02, ADR-44).

    A failed transcription leaves that page's text missing and is recorded — the Documents
    section of the report states it (the design's error table) — but the document's other
    pages carry on: one bad scan never aborts a run that has text to reason over.
    """
    png = _rasterize(reader, page_no)
    if png is None:
        return PageText(page_no=page_no, text="", source="missing",
                        failure="pypdfium2 could not rasterize the page")
    snapshot = prompt.get()
    payload = PromptPayload(fields=(
        ("instruction", snapshot.instruction),
        ("prompt_template_version", snapshot.version),
        ("document_name", name),
        ("page_no", str(page_no)),
        ("image_png_base64", base64.b64encode(png).decode("ascii")),
    ))
    params = SamplingParams(temperature=0.0, max_tokens=TRANSCRIBE_MAX_TOKENS)
    try:
        completion = call(payload, transcriber)
    except Exception as error:  # noqa: BLE001 - any model-channel failure is this page's strike
        # The message rides the recorded failure (truncated, like the step loop's
        # fallback reasons): the Documents section states *why* the page went missing,
        # which is what tells a transcription outage from a blank scan (FR-AUTHOR-12).
        reason = f"{type(error).__name__}: {str(error)[:200]}"
        LOGGER.warning("transcription failed for %s page %d: %s", name, page_no, reason)
        return PageText(page_no=page_no, text="", source="missing",
                        failure=f"transcription failed: {reason}")
    text = completion.text.strip()
    if not text:
        LOGGER.warning("transcription returned no text for %s page %d", name, page_no)
        return PageText(page_no=page_no, text="", source="missing",
                        failure="transcription returned no text")
    LOGGER.info("transcribed %s page %d via %s", name, page_no, transcriber.build_id)
    return PageText(page_no=page_no, text=text, source="transcriber")


#: The transcription reply's token budget. A page of a test description is far below it; the
#: cap exists so a runaway vision reply cannot spend unbounded tokens (the call budget of
#: NFR-AUTHOR-02 sits on top of this).
TRANSCRIBE_MAX_TOKENS = 2000


def _rasterize(reader, page_no: int) -> bytes | None:
    """The page as PNG bytes, via `pypdfium2` — the submission path's rasterizer, lazily
    imported the way `aeh.ingest.rasterizer` imports it. `None` when it cannot render."""
    try:
        import pypdfium2 as pdfium
    except ImportError as error:
        LOGGER.warning("pypdfium2 is unavailable; page %d cannot be rasterized (%s)",
                       page_no, error)
        return None
    try:
        pdf = pdfium.PdfDocument(reader.stream)
        try:
            bitmap = pdf[page_no - 1].render(scale=TRANSCRIBE_RASTER_DPI / 72.0)
            pil_image = bitmap.to_pil()
        finally:
            pdf.close()
        buffer = io.BytesIO()
        pil_image.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception as error:  # noqa: BLE001 - a render failure is this page's strike
        LOGGER.warning("rasterization failed for page %d: %s: %s",
                       page_no, type(error).__name__, error)
        return None


def _no_text_message(documents: Sequence[Path], extracted: Sequence[AuthoringDocument],
                     failures: Sequence[str], transcribe_enabled: bool) -> str:
    """The fail-fast message: it names every failing document, and the textless pages —
    `TC-AUTHOR-03`'s oracle reads the document and the page out of exactly this text."""
    parts: list[str] = []
    by_name = {document.name: document for document in extracted}
    for path in documents:
        name = Path(path).name
        document = by_name.get(name)
        if document is None:
            parts.append(f"{name} (unreadable)")
        elif document.has_text:
            continue
        else:
            missing = document.textless_pages
            pages = ", ".join(str(page) for page in missing)
            reason = (f"pages {pages} have no text layer"
                      + ("" if transcribe_enabled else " and HARNESS_AUTHOR_TRANSCRIBE=off"))
            parts.append(f"{name} ({reason})")
    if not parts:
        parts.extend(failures or [Path(path).name for path in documents])
    return (
        "no text could be extracted from any document; the authoring workflow cannot start "
        "(FR-AUTHOR-13): " + "; ".join(parts) + ". Nothing was written and no model was "
        "called."
    )