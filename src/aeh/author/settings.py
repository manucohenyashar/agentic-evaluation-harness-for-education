"""The authoring knobs (seam 3), read and validated **per invocation** (CT-AUTHOR-14).

Authoring freezes nothing (ADR-43), so unlike the run path's `RetryPolicy` — read once and
fixed — these knobs are re-read at the start of every `draft()` call: a knob discovered
invalid before the first extraction never half-drives a run, and a long-lived
`AuthoringService` picks up an operator's correction without being rebuilt. An explicit
field beats nothing, the environment beats the default, and every refusal names the knob
and its legal range.

The console-redesign delta (§3.1.3) adds the fourth knob, `HARNESS_AUTHOR_DOC_MAX_BYTES`:
the per-file size ceiling intake enforces on teacher documents.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from aeh.conf import ConfigurationError

#: The repair budget: total model calls per item **per chain model** — the first attempt
#: plus repairs — so `HARNESS_AUTHOR_ATTEMPTS=1` means one call and no repair (TC-AUTHOR-07).
#: NFR-AUTHOR-02's ceiling (`ATTEMPTS × |chain|` calls per item) counts the same way.
ATTEMPTS_ENV = "HARNESS_AUTHOR_ATTEMPTS"
ATTEMPTS_MIN = 1
ATTEMPTS_MAX = 5
DEFAULT_ATTEMPTS = 2

#: The per-call timeout, in seconds, enforced around every `complete()` the module issues —
#: reasoning steps and transcriptions alike. The provider protocol carries no timeout slot
#: (`InferenceProvider.complete` takes payload, ref, params), so the service enforces it
#: itself and treats an expiry as a provider failure for that model: the next model in the
#: chain is tried, and the spent call is recorded among the item's failures.
TIMEOUT_ENV = "HARNESS_AUTHOR_TIMEOUT_S"
TIMEOUT_MIN_S = 30
DEFAULT_TIMEOUT_S = 240

#: Whether a page with no text layer may ride the profile's transcriber (FR-AUTHOR-02).
#: `auto` transcribes; `off` refuses — and with no text anywhere that refusal is the
#: fail-fast `AuthoringInputError` (FR-AUTHOR-13). Any other value is refused.
TRANSCRIBE_ENV = "HARNESS_AUTHOR_TRANSCRIBE"
TRANSCRIBE_AUTO = "auto"
TRANSCRIBE_OFF = "off"
DEFAULT_TRANSCRIBE = TRANSCRIBE_AUTO

#: The per-file size ceiling intake enforces on teacher documents (`FR-AUTHOR-28`'s
#: oversize row), in bytes — 10 MB by default. The bound is an *upload*-time refusal: the
#: console checks it at upload (`CT-CONSOLE-36`), and `normalize_document` enforces it
#: again before any content is parsed. Values above the ceiling (`DOC_MAX_BYTES_CEILING`)
#: or non-positive are refused with a message naming the knob, the value and the domain.
DOC_MAX_BYTES_ENV = "HARNESS_AUTHOR_DOC_MAX_BYTES"
DEFAULT_DOC_MAX_BYTES = 10 * 1024 * 1024
DOC_MAX_BYTES_CEILING = 100 * 1024 * 1024

#: The source preview's own bounds (§4.8.2), beside the size ceiling above. The size ceiling
#: says how big a file may be; these say what inspecting one may cost. All four are
#: provisional local defaults: the design leaves the numbers to be measured per platform.
PREVIEW_MAX_DECOMPRESSED_BYTES_ENV = "HARNESS_AUTHOR_PREVIEW_MAX_DECOMPRESSED_BYTES"
DEFAULT_PREVIEW_MAX_DECOMPRESSED_BYTES = 200 * 1024 * 1024
PREVIEW_MAX_PAGES_ENV = "HARNESS_AUTHOR_PREVIEW_MAX_PAGES"
DEFAULT_PREVIEW_MAX_PAGES = 200
PREVIEW_MAX_ELEMENTS_ENV = "HARNESS_AUTHOR_PREVIEW_MAX_ELEMENTS"
DEFAULT_PREVIEW_MAX_ELEMENTS = 1_000_000
PREVIEW_MAX_SECONDS_ENV = "HARNESS_AUTHOR_PREVIEW_MAX_SECONDS"
DEFAULT_PREVIEW_MAX_SECONDS = 60.0

#: What drawing one page may cost (NFR-AUTHOR-09), on top of the preview's bounds. The time
#: bound is the preview's own; here it is hard, because the drawing runs in a worker process
#: that is ended at the deadline. Provisional like the four above.
RENDITION_MAX_RASTER_PIXELS_ENV = "HARNESS_AUTHOR_RENDITION_MAX_RASTER_PIXELS"
DEFAULT_RENDITION_MAX_RASTER_PIXELS = 40_000_000
RENDITION_MAX_IMAGE_PIXELS_ENV = "HARNESS_AUTHOR_RENDITION_MAX_IMAGE_PIXELS"
DEFAULT_RENDITION_MAX_IMAGE_PIXELS = 64_000_000
RENDITION_MAX_MEMORY_BYTES_ENV = "HARNESS_AUTHOR_RENDITION_MAX_MEMORY_BYTES"
DEFAULT_RENDITION_MAX_MEMORY_BYTES = 1024 * 1024 * 1024
RENDITION_MAX_CONCURRENT_ENV = "HARNESS_AUTHOR_RENDITION_MAX_CONCURRENT"
DEFAULT_RENDITION_MAX_CONCURRENT = 2

#: The resolution a page is drawn at.
RENDITION_DPI_ENV = "HARNESS_AUTHOR_RENDITION_DPI"
DEFAULT_RENDITION_DPI = 150

#: How long the worker may take to start, apart from the time spent on the document: a busy
#: machine must not make a document look slow.
RENDITION_START_SECONDS_ENV = "HARNESS_AUTHOR_RENDITION_START_SECONDS"
DEFAULT_RENDITION_START_SECONDS = 30.0

#: The local program that turns a DOCX into a PDF, as a JSON array: the program and its fixed
#: arguments. It is run with the input path and the output path appended, and must be offline
#: and run no macros. Unset (the default) means a DOCX has no fixed-layout rendition.
DOCX_RENDERER_ENV = "HARNESS_AUTHOR_DOCX_RENDERER"


#: The descriptor lint's extra words (FR-AUTHOR-34: `AUTHOR_EVALUATIVE_TERMS` "extended by
#: configuration"): comma-separated, read at call time, case-insensitive. The built-in words
#: always stay; this knob only adds. It changes a review-screen note, never a draft.
EVALUATIVE_TERMS_ENV = "HARNESS_AUTHOR_EVALUATIVE_TERMS"


def extra_evaluative_terms() -> tuple[str, ...]:
    """The configured extra lint words, lower-cased, blanks dropped, in the order given."""
    words: list[str] = []
    for raw in (os.environ.get(EVALUATIVE_TERMS_ENV) or "").split(","):
        word = raw.strip().lower()
        if word and word not in words:
            words.append(word)
    return tuple(words)


@dataclass(frozen=True)
class AuthoringSettings:
    """The invocation's authoring settings, as the design's Configuration table declares them.

    A **zero-argument constructor is the normal form** (`AuthoringSettings()`): every field
    is `None`, and `effective()` — called once per `draft()` invocation — then reads the
    environment and falls back to the defaults. A field set explicitly (`attempts=1`) is the
    scripted form: it wins over the default, while a set environment variable still wins over
    it, because the knobs are per-invocation operator overrides by design (CT-AUTHOR-14).

    The reasoning chain is deliberately absent: it is the run configuration's panel and
    escalation judges (FR-AUTHOR-04, ADR-42), never a knob. A `HARNESS_AUTHOR_MODEL`-style
    override is not read by anything in this module, and the only environment variables
    that change authoring behaviour are this module's own knobs (CT-AUTHOR-14).
    """

    attempts: int | None = None
    timeout_s: int | None = None
    transcribe: str | None = None
    doc_max_bytes: int | None = None

    def effective(self) -> "AuthoringSettings":
        """Resolve the invocation's settings: environment first, then the explicit fields,
        then the defaults — validating every value it returns and refusing every value it
        cannot use, before anything is extracted or any model is called."""
        return AuthoringSettings(
            attempts=self._resolve_int(
                ATTEMPTS_ENV, self.attempts, DEFAULT_ATTEMPTS, ATTEMPTS_MIN, ATTEMPTS_MAX,
                f"the legal range is {ATTEMPTS_MIN} to {ATTEMPTS_MAX} (the repair budget of "
                f"FR-AUTHOR-05: total calls per item per chain model, first attempt included)",
            ),
            timeout_s=self._resolve_int(
                TIMEOUT_ENV, self.timeout_s, DEFAULT_TIMEOUT_S, TIMEOUT_MIN_S, None,
                f"the minimum is {TIMEOUT_MIN_S} seconds (a reasoning step on a hosted judge "
                f"is seconds, not minutes; NFR-AUTHOR-02's assumption)",
            ),
            transcribe=self._resolve_transcribe(),
            doc_max_bytes=resolve_doc_max_bytes(self.doc_max_bytes),
        )

    @property
    def transcribe_enabled(self) -> bool:
        """Whether no-text-layer pages ride the transcriber under these settings."""
        assert self.transcribe is not None  # guaranteed by effective()
        return self.transcribe == TRANSCRIBE_AUTO

    def _resolve_int(self, name: str, explicit: int | None, default: int,
                     minimum: int, maximum: int | None, range_text: str) -> int:
        raw = os.environ.get(name)
        if raw is None or not raw.strip():
            if explicit is None:
                return default
            value = explicit
        else:
            try:
                value = int(raw.strip())
            except ValueError:
                raise ConfigurationError(
                    f"{name}={raw!r} is not an integer. The knob is read at call time and "
                    f"validated before the first model call, so a malformed value never "
                    f"half-drives a run; {range_text}."
                ) from None
        if value < minimum or (maximum is not None and value > maximum):
            raise ConfigurationError(
                f"{name}={value} is outside its legal range: {range_text}."
            )
        return value

    def _resolve_transcribe(self) -> str:
        raw = os.environ.get(TRANSCRIBE_ENV)
        if raw is None or not raw.strip():
            return self.transcribe if self.transcribe is not None else DEFAULT_TRANSCRIBE
        value = raw.strip()
        if value not in (TRANSCRIBE_AUTO, TRANSCRIBE_OFF):
            raise ConfigurationError(
                f"{TRANSCRIBE_ENV}={raw!r} is not a legal value: use "
                f"'{TRANSCRIBE_AUTO}' (no-text-layer pages ride the profile transcriber) "
                f"or '{TRANSCRIBE_OFF}' (refuse them; FR-AUTHOR-02)."
            )
        return value


def resolve_doc_max_bytes(explicit: int | None = None) -> int:
    """The per-file size ceiling intake enforces (`FR-AUTHOR-28`'s oversize row): the
    environment's value when `HARNESS_AUTHOR_DOC_MAX_BYTES` is set, else the explicit
    value, else the 10 MB default — and a refusal, before any document is read, for a
    non-positive value or one above the 100 MB ceiling, naming the knob, the value and
    the domain (CT-CONF-04's rule, `CT-CONSOLE-36`)."""
    raw = os.environ.get(DOC_MAX_BYTES_ENV)
    if raw is None or not raw.strip():
        value = DEFAULT_DOC_MAX_BYTES if explicit is None else explicit
    else:
        try:
            value = int(raw.strip())
        except ValueError:
            raise ConfigurationError(
                f"{DOC_MAX_BYTES_ENV}={raw!r} is not an integer. The knob bounds the "
                "per-file size of teacher documents and is read at call time, so a "
                "malformed value never half-drives a run."
            ) from None
    if value <= 0 or value > DOC_MAX_BYTES_CEILING:
        raise ConfigurationError(
            f"{DOC_MAX_BYTES_ENV}={value} is outside its legal range: the ceiling is a "
            "positive number of bytes per teacher document, at most "
            f"{DOC_MAX_BYTES_CEILING} ({DOC_MAX_BYTES_CEILING // (1024 * 1024)} MB)."
        )
    return value


@dataclass(frozen=True)
class SourceLimits:
    """The bounds on inspecting one source or drawing its pages (§4.8.2). Like `AuthoringSettings`, every field
    left out falls back to its default, and a set environment variable wins over both.
    `max_elements` counts what a source expands into: package entries, XML elements, PDF
    objects, text lines, preview blocks and cells."""

    max_bytes: int | None = None
    max_decompressed_bytes: int | None = None
    max_pages: int | None = None
    max_elements: int | None = None
    max_seconds: float | None = None
    max_raster_pixels: int | None = None
    max_image_pixels: int | None = None
    max_memory_bytes: int | None = None
    max_concurrent: int | None = None

    def effective(self) -> "SourceLimits":
        """Every limit resolved and validated (CT-CONF-04)."""
        return SourceLimits(
            max_bytes=resolve_doc_max_bytes(self.max_bytes),
            max_decompressed_bytes=_resolve_limit(
                PREVIEW_MAX_DECOMPRESSED_BYTES_ENV, self.max_decompressed_bytes,
                DEFAULT_PREVIEW_MAX_DECOMPRESSED_BYTES, int),
            max_pages=_resolve_limit(
                PREVIEW_MAX_PAGES_ENV, self.max_pages, DEFAULT_PREVIEW_MAX_PAGES, int),
            max_elements=_resolve_limit(
                PREVIEW_MAX_ELEMENTS_ENV, self.max_elements,
                DEFAULT_PREVIEW_MAX_ELEMENTS, int),
            max_seconds=_resolve_limit(
                PREVIEW_MAX_SECONDS_ENV, self.max_seconds,
                DEFAULT_PREVIEW_MAX_SECONDS, float),
            max_raster_pixels=_resolve_limit(
                RENDITION_MAX_RASTER_PIXELS_ENV, self.max_raster_pixels,
                DEFAULT_RENDITION_MAX_RASTER_PIXELS, int),
            max_image_pixels=_resolve_limit(
                RENDITION_MAX_IMAGE_PIXELS_ENV, self.max_image_pixels,
                DEFAULT_RENDITION_MAX_IMAGE_PIXELS, int),
            max_memory_bytes=_resolve_limit(
                RENDITION_MAX_MEMORY_BYTES_ENV, self.max_memory_bytes,
                DEFAULT_RENDITION_MAX_MEMORY_BYTES, int),
            max_concurrent=_resolve_limit(
                RENDITION_MAX_CONCURRENT_ENV, self.max_concurrent,
                DEFAULT_RENDITION_MAX_CONCURRENT, int),
        )


@dataclass(frozen=True)
class RenditionSettings:
    """How a page is drawn, as the environment says: everything that is not a limit."""

    dpi: int
    start_seconds: float
    docx_renderer: tuple[str, ...]

    @classmethod
    def from_environment(cls) -> "RenditionSettings":
        return cls(
            dpi=_resolve_limit(RENDITION_DPI_ENV, None, DEFAULT_RENDITION_DPI, int),
            start_seconds=_resolve_limit(
                RENDITION_START_SECONDS_ENV, None, DEFAULT_RENDITION_START_SECONDS, float),
            docx_renderer=_resolve_docx_renderer())


def _resolve_docx_renderer() -> tuple[str, ...]:
    raw = (os.environ.get(DOCX_RENDERER_ENV) or "").strip()
    if not raw:
        return ()
    try:
        command = json.loads(raw)
    except ValueError:
        command = None
    if (not isinstance(command, list) or not command
            or not all(isinstance(part, str) and part for part in command)
            or not os.path.isabs(command[0])):
        raise ConfigurationError(
            f"{DOCX_RENDERER_ENV} must be a JSON array of strings: the program's absolute "
            "path, then its fixed arguments.")
    return tuple(command)


def _resolve_limit(name: str, explicit: float | None, default: float,
                   parse: type[int] | type[float]) -> float:
    raw = os.environ.get(name)
    try:
        if raw is not None and raw.strip():
            value = parse(raw.strip())
        else:
            value = default if explicit is None else explicit
    except ValueError:
        raise ConfigurationError(f"{name}={raw!r} is not a number.") from None
    if not 0 < value < float("inf"):
        raise ConfigurationError(
            f"{name}={value} is outside its legal range: it must be a positive number.")
    return value
