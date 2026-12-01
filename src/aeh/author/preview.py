"""`inspect_source`: what a teacher document holds, without drafting from it
(FR-AUTHOR-35/36/39, NFR-AUTHOR-08, CT-AUTHOR-29…31).

The inspection is a read. It takes bytes, writes nothing, calls no model and opens no
connection; links and external parts in the source are reported, never followed. It decides
the source's disposition and returns its structure as typed blocks. The draft's own
normalization (`intake.py`) is separate and unchanged by it.
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import NamedTuple

from .errors import DocumentRefusedError
from .intake import (
    LEGACY_DOC_SENTENCE, MISMATCH_SENTENCE, NO_TEXT_SENTENCE, PASSWORD_SENTENCE,
    UNSUPPORTED_SENTENCE, check_bytes)
from .preview_budget import Budget, PasswordProtected, SourceCorrupt, SourceOverLimit
from .preview_docx import docx_content
from .preview_pdf import pdf_blocks
from .preview_text import text_blocks
from .preview_types import (
    PreviewStats, SourceDisposition, SourceLimitClass, SourcePreview, SourceReasonCode)
from .settings import SourceLimits

LOGGER = logging.getLogger("aeh.author")

MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
    "pdf": "application/pdf",
}
_FORMATS = {**{name: name for name in MEDIA_TYPES},
            **{media_type: name for name, media_type in MEDIA_TYPES.items()},
            "doc": "doc", "application/msword": "doc"}


class _Finding(NamedTuple):
    """Why a source is not simply readable, in the teacher's words."""

    code: SourceReasonCode
    reason: str
    next_step: str


def _finding(code: SourceReasonCode, sentence: str, next_step: str = "") -> _Finding:
    """A refusal sentence in its two halves: what is wrong, then what to do about it."""
    reason, _, rest = sentence.partition(". ")
    return _Finding(code, reason.rstrip(".") + ".", rest or next_step)


_EMPTY = _finding("empty", NO_TEXT_SENTENCE,
                  "Check that the file isn't blank, then choose it again.")
_MISMATCH = _finding("type_mismatch", MISMATCH_SENTENCE)
_PASSWORD = _finding("password_protected", PASSWORD_SENTENCE)
_INTAKE_REFUSALS = {
    NO_TEXT_SENTENCE: _EMPTY,
    MISMATCH_SENTENCE: _MISMATCH,
    PASSWORD_SENTENCE: _PASSWORD,
    LEGACY_DOC_SENTENCE: _finding("legacy_word", LEGACY_DOC_SENTENCE),
    UNSUPPORTED_SENTENCE: _finding("unsupported_type", UNSUPPORTED_SENTENCE),
}
_CORRUPT = _Finding(
    "corrupt", "This file is damaged or incomplete.",
    "Open it on your computer, save a fresh copy, and choose that one.")
_TOO_MUCH = _Finding(
    "limit_exceeded", "This file holds more than we can preview.",
    "Split it into smaller files, or remove what isn't part of the test.")
_TOO_MANY_PAGES = _Finding(
    "limit_exceeded", "This file has too many pages.",
    "Split it into smaller files.")
_TOO_SLOW = _Finding(
    "limit_exceeded", "This file took too long to preview.",
    "Split it into smaller files, or save a simpler copy.")
_LIMITS = {"decompressed_bytes": _TOO_MUCH, "elements": _TOO_MUCH,
           "pages": _TOO_MANY_PAGES, "time": _TOO_SLOW}
_SCANNED_PDF = _Finding(
    "no_text_layer", "The pages of this file have no text we can read directly.",
    "You can still use it: the page reader is needed when the draft is made.")
_PICTURES_ONLY_DOCX = _Finding(
    "no_text_layer", "This document has no text we can read directly.",
    "Save it as a PDF and choose that, so the page reader can read its pages.")


def inspect_source(bytes: bytes, type: str,  # noqa: A002 - the design's parameter names
                   limits: SourceLimits | None = None) -> SourcePreview:
    """One source's structure and disposition. `type` is what the source claims to be: a
    file extension (with or without its dot) or a media type; the bytes must confirm it.

    An unusable source is a `refused` preview, never an exception. Only an invalid limit
    raises (`ConfigurationError`), before the bytes are looked at.
    """
    data = bytes
    started = time.perf_counter()
    budget = Budget((limits if limits is not None else SourceLimits()).effective())
    claimed = type.partition(";")[0].strip().lower().removeprefix(".")
    source_format = _FORMATS.get(claimed)
    preview = _Inspection(data, source_format, budget).run()
    LOGGER.info("preview: format=%s disposition=%s reason=%s limit=%s blocks=%d warnings=%d "
                "elements=%d duration_ms=%d", source_format or "unsupported",
                preview.disposition, preview.reason_code or "-", preview.limit or "-",
                len(preview.blocks), len(preview.warnings), preview.stats.element_count,
                round((time.perf_counter() - started) * 1000))
    return preview


class _Inspection:
    """One source on its way to a preview."""

    def __init__(self, data: bytes, source_format: str | None, budget: Budget) -> None:
        self.data = data
        self.format = source_format
        self.budget = budget
        self.media_type: str | None = None

    def run(self) -> SourcePreview:
        try:
            check_bytes("", self.data, self.format, self.budget.limits.max_bytes)
        except DocumentRefusedError as refused:
            # The size sentence names the configured limit, so it is the one not in the map.
            known = _INTAKE_REFUSALS.get(refused.sentence)
            if known is not None:
                return self._refused(known)
            return self._refused(_finding("limit_exceeded", refused.sentence), "bytes")
        try:
            return self._read()
        except SourceOverLimit as over:
            return self._refused(_LIMITS[over.limit], over.limit)
        except PasswordProtected:
            return self._refused(_PASSWORD)
        except SourceCorrupt:
            return self._refused(_CORRUPT)
        except Exception as error:  # noqa: BLE001 - an untrusted file must not raise
            # The error's class only: its message may quote the document.
            LOGGER.warning("preview: the %s reader failed with %s", self.format,
                           error.__class__.__name__)
            return self._refused(_CORRUPT)

    def _read(self) -> SourcePreview:
        if self.format == "docx":
            return self._read_docx()
        self.media_type = MEDIA_TYPES[self.format]
        if self.format == "pdf":
            blocks, pages, warnings = pdf_blocks(self.data, self.budget)
            scanned = not any(page.has_text for page in pages)
            return self._preview(
                "needs_reading" if scanned else "readable",
                finding=_SCANNED_PDF if scanned else None, blocks=tuple(blocks),
                page_count=len(pages), pages=tuple(pages), warnings=tuple(warnings))
        blocks, warnings = text_blocks(self.data, self.budget)
        if not any(char.isprintable() and not char.isspace()
                   for block in blocks for char in block.text):
            return self._refused(_EMPTY)
        return self._preview("readable", blocks=tuple(blocks), warnings=tuple(warnings))

    def _read_docx(self) -> SourcePreview:
        content = docx_content(self.data, self.budget)
        if content is None:
            return self._refused(_MISMATCH)
        self.media_type = MEDIA_TYPES["docx"]
        if not content.has_content:
            return self._refused(_EMPTY)
        return self._preview(
            "readable" if content.has_text else "needs_reading",
            finding=None if content.has_text else _PICTURES_ONLY_DOCX,
            blocks=content.blocks, warnings=content.warnings)

    def _refused(self, finding: _Finding,
                 limit: SourceLimitClass | None = None) -> SourcePreview:
        return self._preview("refused", finding=finding, limit=limit)

    def _preview(self, disposition: SourceDisposition, *, finding: _Finding | None = None,
                 **fields) -> SourcePreview:  # noqa: ANN003 - SourcePreview's own fields
        return SourcePreview(
            digest=hashlib.sha256(self.data).hexdigest(),
            media_type=self.media_type,
            disposition=disposition,
            reason_code=finding.code if finding else None,
            reason=finding.reason if finding else None,
            next_step=finding.next_step if finding else None,
            stats=PreviewStats(byte_size=len(self.data),
                               decompressed_bytes=self.budget.decompressed_bytes,
                               element_count=self.budget.elements),
            **fields)
