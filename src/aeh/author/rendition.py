"""`render_source_page`: one page of a teacher document as a picture, or why there is none
(FR-AUTHOR-37/38, NFR-AUTHOR-09, CT-AUTHOR-31/32).

A read. It changes no bytes, keeps nothing, calls no model and opens no connection. What it
returns is a PNG with pixels in it and nothing else. The decoding happens in a worker process
(`render_process.py`); everything that comes back from it is checked here before it counts.
"""

from __future__ import annotations

import hashlib
import logging
import struct
import threading
import time
import zlib
from collections.abc import Callable

from .intake import _oversize_sentence
from .preview_types import RasterCause, RasterError, RasterLimitClass, RasterPage
from .render_process import RenderRequest, WorkerReply, run_render_worker
from .settings import RenditionSettings, SourceLimits

LOGGER = logging.getLogger("aeh.author")

#: The seam for a deterministic double of the local renderer (§4.8.2).
RenderWorker = Callable[[RenderRequest], WorkerReply]

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
#: More pages than any file the size ceiling admits can have.
_MOST_PAGES = 2**31

_USE_THE_ORIGINAL = "Open your file on your computer to see the page."
_AS_PDF = "Open it in your word processor, or save it as a PDF and choose that."
_FRESH_COPY = "Open it on your computer, save a fresh copy, and choose that one."

_NO_SUCH_PAGE = ("There is no such page in this file.", "Choose another page.")
_UNAVAILABLE: dict[RasterCause, tuple[str, str]] = {
    "digest_mismatch": ("This file isn't the one the preview was made from.",
                        "Choose the file again to preview it."),
    "no_page_layout": ("This kind of file has no pages to show.", _USE_THE_ORIGINAL),
    "renderer_not_configured": ("Page pictures of Word files aren't available here.", _AS_PDF),
    "active_content": ("This document uses content we don't open, such as linked pictures, "
                       "macros or embedded objects, so its pages can't be shown.", _AS_PDF),
    "password_protected": ("This file is password-protected.",
                           "Save a copy without the password and choose that one."),
    "corrupt": ("This file is damaged or incomplete.", _FRESH_COPY),
    "page_damaged": ("Part of this page is damaged or missing, so it can't be shown.",
                     _FRESH_COPY),
    "renderer_failed": ("This page couldn't be drawn.", _USE_THE_ORIGINAL),
    "worker_unavailable": ("Page pictures aren't available right now.",
                           "Try again in a moment."),
}
_TOO_MUCH = ("This page holds more than we can draw.", _USE_THE_ORIGINAL)
_LIMITS: dict[RasterLimitClass, tuple[str, str]] = {
    "decompressed_bytes": _TOO_MUCH,
    "elements": _TOO_MUCH,
    "image_pixels": _TOO_MUCH,
    "memory": _TOO_MUCH,
    "pages": ("This file has too many pages.", "Split it into smaller files."),
    "time": ("This page took too long to draw.", _USE_THE_ORIGINAL),
    "raster_pixels": ("This page is too large to draw.", _USE_THE_ORIGINAL),
    "concurrency": ("Other pages are being drawn.", "Try again in a moment."),
}
_CONVERTED_LIMITATIONS = (
    "This is a converted copy of your Word file, not the original. Fonts, spacing and page "
    "breaks can differ, and some drawings or equations may look different or be missing.",
    "To see the exact pages, open your file in Word, or save it as a PDF and choose that.")
_NOTES = {
    "unchecked_pictures": "This page has a scan in a format we can't fully check. Compare it "
                          "with your file.",
    "unshown_fields": "Some filled-in form fields on this page may not be shown. Check them in "
                      "your file.",
    "repaired": "Parts of this file are damaged. Check that every page is here, or save a "
                "fresh copy and choose that.",
}


class _Slots:
    """How many pages are being drawn in this process."""

    def __init__(self) -> None:
        self._busy = 0
        self._changed = threading.Condition()

    def take(self, most: int, seconds: float) -> bool:
        with self._changed:
            free = self._changed.wait_for(
                lambda: self._busy < most, min(seconds, threading.TIMEOUT_MAX))
            self._busy += free
            return free

    def give_back(self) -> None:
        with self._changed:
            self._busy -= 1
            self._changed.notify_all()


_SLOTS = _Slots()


def render_source_page(bytes: bytes, digest: str, page: int,  # noqa: A002 - the design's names
                       limits: SourceLimits | None = None, *,
                       worker: RenderWorker = run_render_worker) -> RasterPage:
    """Page `page` (1-based) of the source, if its SHA-256 is `digest`.

    A request that cannot be met is a `RasterPage` with an `error`, never an exception and
    never another page. Only an invalid setting raises (`ConfigurationError`), before the
    bytes are looked at.
    """
    started = time.monotonic()
    rendition = _Rendition(
        bytes, page, (limits if limits is not None else SourceLimits()).effective(),
        RenditionSettings.from_environment(), worker)
    result = rendition.run(digest)
    LOGGER.info("rendition: format=%s error=%s cause=%s limit=%s shows=%s width=%s height=%s "
                "bytes=%d duration_ms=%d", rendition.format, result.error or "-",
                result.cause or "-", result.limit or "-", result.representation or "-",
                result.width or "-", result.height or "-", len(result.image or b""),
                round((time.monotonic() - started) * 1000))
    return result


class _Rendition:
    """One page request on its way to a result."""

    def __init__(self, data: bytes, page: int, limits: SourceLimits,
                 settings: RenditionSettings, worker: RenderWorker) -> None:
        self.data = data
        self.page = page
        self.limits = limits
        self.settings = settings
        self.worker = worker
        self.deadline = time.monotonic() + limits.max_seconds
        self.digest = hashlib.sha256(data).hexdigest()
        self.format = _format_of(data)

    def run(self, digest: str) -> RasterPage:
        if not isinstance(digest, str) or digest.lower() != self.digest:
            return self._unavailable("digest_mismatch")
        if (not isinstance(self.page, int) or isinstance(self.page, bool)
                or not 1 <= self.page < _MOST_PAGES):
            return self._invalid_page()
        if len(self.data) > self.limits.max_bytes:
            return self._over_limit("bytes")
        if self.format == "other":
            return self._unavailable("no_page_layout")
        if self.format == "docx" and not self.settings.docx_renderer:
            return self._unavailable("renderer_not_configured")
        if not _SLOTS.take(self.limits.max_concurrent, self._seconds_left()):
            return self._over_limit("concurrency")
        try:
            # Waiting for a turn and drawing share one time limit.
            seconds = self._seconds_left()
            if seconds <= 0:
                return self._over_limit("time")
            reply = self.worker(RenderRequest(
                self.data, self.page, self.limits, self.settings,
                is_docx=self.format == "docx", seconds=seconds))
        finally:
            _SLOTS.give_back()
        return self._checked(reply)

    def _seconds_left(self) -> float:
        return self.deadline - time.monotonic()

    def _checked(self, reply: WorkerReply) -> RasterPage:
        """The reply as a result. It comes from a process that read an untrusted file, so a
        value outside the vocabulary, or a picture that is not whole, is a failure."""
        status = reply.status
        error, cause, limit = (status.get("error", ""), str(status.get("cause")),
                               str(status.get("limit")))
        if error == "invalid_page":
            return self._invalid_page()
        if error == "limit_exceeded" and limit in _LIMITS:
            return self._over_limit(limit)
        if error == "layout_unavailable" and cause in _UNAVAILABLE:
            return self._unavailable(cause)
        size, count = _png_size(reply.image), status.get("page_count")
        if (error is not None or size is None or not isinstance(count, int)
                or status.get("page") != self.page or self.page > count
                or size != (status.get("width"), status.get("height"))
                or size[0] * size[1] > self.limits.max_raster_pixels):
            return self._unavailable("renderer_failed")
        converted = self.format == "docx"
        notes = (*(_CONVERTED_LIMITATIONS if converted else ()),
                 *(note for flag, note in _NOTES.items() if status.get(flag)
                   and not (converted and flag == "repaired")))
        return RasterPage(
            digest=self.digest, page=self.page, image=reply.image, media_type="image/png",
            width=size[0], height=size[1], page_count=count, limitations=notes,
            representation="converted_page" if converted else "source_page",
            label=(f"Page {self.page} of a converted copy of your Word file" if converted
                   else f"Page {self.page} of your file"))

    def _invalid_page(self) -> RasterPage:
        return self._failed("invalid_page", _NO_SUCH_PAGE)

    def _unavailable(self, cause: RasterCause) -> RasterPage:
        return self._failed("layout_unavailable", _UNAVAILABLE[cause], cause=cause)

    def _over_limit(self, limit: RasterLimitClass) -> RasterPage:
        if limit == "bytes":
            reason, _, next_step = _oversize_sentence(self.limits.max_bytes).partition(". ")
            return self._failed("limit_exceeded", (reason + ".", next_step), limit=limit)
        return self._failed("limit_exceeded", _LIMITS[limit], limit=limit)

    def _failed(self, error: RasterError, words: tuple[str, str], *,
                cause: RasterCause | None = None,
                limit: RasterLimitClass | None = None) -> RasterPage:
        return RasterPage(digest=self.digest, page=self.page, error=error, cause=cause,
                          limit=limit, reason=words[0], next_step=words[1])


def _format_of(data: bytes) -> str:
    if data.startswith(b"%PDF"):
        return "pdf"
    # A zip names its entries in clear, so this needs no unpacking.
    if data.startswith(b"PK\x03\x04") and b"word/document.xml" in data:
        return "docx"
    return "other"


def _png_size(image: bytes) -> tuple[int, int] | None:
    """The picture's size, when it is a whole PNG that holds pixels and nothing else."""
    if not image.startswith(_PNG_SIGNATURE):
        return None
    size = None
    kinds: list[bytes] = []
    offset = len(_PNG_SIGNATURE)
    while offset + 12 <= len(image):
        length, kind = struct.unpack_from(">I4s", image, offset)
        end = offset + 12 + length
        if end > len(image):
            return None
        checksum, = struct.unpack_from(">I", image, end - 4)
        if zlib.crc32(memoryview(image)[offset + 4:end - 4]) != checksum:
            return None
        if kind == b"IHDR" and length == 13:
            size = struct.unpack_from(">II", image, offset + 8)
        if kinds[-1:] != [kind]:
            kinds.append(kind)
        offset = end
    whole = offset == len(image) and kinds == [b"IHDR", b"IDAT", b"IEND"]
    return size if whole else None
