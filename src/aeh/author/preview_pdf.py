"""A PDF's page inventory and text layer, read without rendering anything (FR-AUTHOR-39).

Text extraction runs no action and follows no link, so active content in the file stays
inert and none of it reaches a block. `pypdf` repairs what it can; whether the file was whole
is decided here first, because a repaired fragment without text looks like a scan.
"""

from __future__ import annotations

import io
import logging
import pkgutil
import re
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from typing import Any

from .extraction import TRANSCRIBE_MIN_TEXT_LAYER_CHARS
from .preview_budget import (
    CHUNK_BYTES, Budget, PasswordProtected, SourceCorrupt, SourceOverLimit)
from .preview_text import partition_text
from .preview_types import PreviewBlock, PreviewPage, PreviewWarning

#: How far from the end the end-of-file marker may stand (PDF's own tolerance).
_EOF_WINDOW_BYTES = 1024
_STARTXREF = re.compile(rb"startxref\s+(\d{1,12})\s*%%EOF")
_XREF_TARGET = re.compile(rb"\s{0,8}(?:xref|\d{1,10}\s+\d{1,5}\s+obj)")


#: How a picture's data starts, by the filter that decodes it.
_IMAGE_MAGIC = {"/DCTDecode": (b"\xff\xd8",), "/DCT": (b"\xff\xd8",),
                "/JPXDecode": (b"\x00\x00\x00\x0cjP", b"\xff\x4f\xff\x51")}

_quiet: ContextVar[bool] = ContextVar("aeh_preview_quiet", default=False)


def _is_allowed(_: logging.LogRecord) -> bool:
    return not _quiet.get()


@lru_cache(maxsize=1)
def _filter_parser_loggers() -> None:
    """Attach the filter to every logger of pypdf: one on the parent does not see what its
    children emit."""
    import pypdf
    names = [module.name for module in pkgutil.walk_packages(pypdf.__path__, "pypdf.")]
    for name in ["pypdf", *names]:
        logging.getLogger(name).addFilter(_is_allowed)


@contextmanager
def _quiet_parser() -> Iterator[None]:
    """pypdf quotes the file in its own log lines, and document content never enters a log.
    Only this thread's inspection is silenced; the draft's extraction logs as before."""
    _filter_parser_loggers()
    token = _quiet.set(True)
    try:
        yield
    finally:
        _quiet.reset(token)


def pdf_blocks(data: bytes, budget: Budget) -> tuple[
        list[PreviewBlock], list[PreviewPage], list[PreviewWarning]]:
    """The PDF's blocks, pages and warnings, page by page and in page order."""
    with _quiet_parser():
        return _read(data, budget)


def _read(data: bytes, budget: Budget) -> tuple[
        list[PreviewBlock], list[PreviewPage], list[PreviewWarning]]:
    intact = _index_is_intact(data)
    reader, pages = _open(data, budget)
    _spend_object_streams(reader, budget)
    blocks: list[PreviewBlock] = []
    inventory: list[PreviewPage] = []
    warnings: list[PreviewWarning] = []
    measured: dict[tuple[int, int], bool] = {}
    damaged: list[int] = []
    for number, page in enumerate(pages, start=1):
        budget.check_time()
        whole = _spend_page_streams(page, budget, measured)
        text = _page_text(page, budget)
        if text is None or not whole:
            damaged.append(number)
        text = text or ""
        budget.spend_bytes(len(text.encode("utf-8", "surrogatepass")))
        inventory.append(PreviewPage(page=number, has_text=bool(text.strip())))
        if text.strip():
            blocks.extend(partition_text(text, budget, page=number,
                                         first_ordinal=len(blocks), full_rules=False))
        if len(text.strip()) < TRANSCRIBE_MIN_TEXT_LAYER_CHARS:
            amount = "very little" if text.strip() else "no"
            warnings.append(PreviewWarning(
                "page_not_read",
                f"Page {number} has {amount} machine-readable text; it needs the page "
                "reader when the draft is made.", page=number))
    if not any(page.has_text for page in inventory) and (not intact or damaged):
        # No text because the file is damaged, which is not the same as a scan.
        raise SourceCorrupt
    warnings.extend(
        PreviewWarning("source_repaired",
                       f"Part of page {number} is damaged. Check it against your file.",
                       page=number)
        for number in damaged)
    if not intact:
        warnings.insert(0, PreviewWarning(
            "source_repaired",
            "Parts of this file are damaged. Check that every page is here, or save a fresh "
            "copy and choose that."))
    return blocks, inventory, warnings


def _index_is_intact(data: bytes) -> bool:
    """Whether the last cross-reference pointer leads to a cross-reference section. Raises
    `SourceCorrupt` when the file does not end as a PDF does: it is cut short."""
    tail = data.rstrip(b"\x00\t\n\x0c\r ")[-_EOF_WINDOW_BYTES:]
    if b"%%EOF" not in tail:
        raise SourceCorrupt
    found = _STARTXREF.findall(tail)
    return bool(found) and _XREF_TARGET.match(data, int(found[-1])) is not None


def _open(data: bytes, budget: Budget) -> tuple[Any, list[Any]]:
    """The reader and every page. A page tree that gives fewer pages than it declares is
    damage: a missing page must never pass for a shorter document."""
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise PasswordProtected
        declared = reader.trailer["/Root"]["/Pages"]["/Count"]
        if not isinstance(declared, int) or declared < 1:
            raise SourceCorrupt
        budget.check_pages(declared)
        pages = []
        for page in reader.pages:
            budget.check_pages(len(pages) + 1)
            budget.spend_elements()
            _require_contents(page)
            pages.append(page)
    except (PasswordProtected, SourceCorrupt, SourceOverLimit):
        raise
    except Exception as error:  # noqa: BLE001 - a parser failure is a damaged file
        raise _classified(error) from error
    if len(pages) < declared:
        raise SourceCorrupt
    return reader, pages


def _require_contents(page: Any) -> None:
    """Every content stream the page names exists. A page may name none."""
    contents = page.get("/Contents")
    if contents is None:
        return
    contents = contents.get_object()
    for stream in contents if isinstance(contents, list) else [contents]:
        if not hasattr(stream.get_object(), "get_data"):
            raise SourceCorrupt


def _classified(error: Exception) -> Exception:
    """A parser's failure in the preview's terms. Encryption it cannot undo is a password
    matter; its own safety limit is a limit; the rest is damage."""
    name, message = type(error).__name__, str(error).lower()
    if name == "LimitReachedError":
        return SourceOverLimit("elements")
    if name == "DependencyError" or "decrypt" in message or "password" in message:
        return PasswordProtected()
    return SourceCorrupt()


def _page_text(page: Any, budget: Budget) -> str | None:
    """The page's text layer; None when it cannot be read. One bad page does not condemn the
    document, exactly as the draft's own extraction treats it."""

    def on_operator(*_: Any) -> None:
        budget.check_time()

    try:
        text = page.extract_text(visitor_operand_before=on_operator) or ""
    except SourceOverLimit:
        raise
    except Exception as error:  # noqa: BLE001 - this page's failure, not the document's
        refusal = _classified(error)
        if isinstance(refusal, SourceOverLimit):
            budget.check_time()  # when both bounds are past, the clock is the one to name
            raise refusal from error
        text = None
    budget.check_time()  # the extractor may have swallowed the visitor's own stop
    return text


# -- decompressed size, measured before pypdf decodes a page in full ---------------------------


def _spend_object_streams(reader: Any, budget: Budget) -> None:
    """The containers that objects are read out of."""
    for number in {container for container, _ in reader.xref_objStm.values()}:
        budget.spend_elements()
        try:
            stream = reader.get_object(number)
        except Exception as error:  # noqa: BLE001 - a missing container is damage
            raise _classified(error) from error
        if not hasattr(stream, "get_data"):
            raise SourceCorrupt
        if not _spend_stream(stream, budget):
            raise SourceCorrupt


def _spend_page_streams(page: Any, budget: Budget,
                        measured: dict[tuple[int, int], bool]) -> bool:
    """Every stream text extraction can reach through the page, and whether all of them are
    whole. Pictures are recognized, not decoded. An object shared between pages is measured
    once, and damage to it counts against every page that names it."""
    whole = True
    pending = [dict.get(page, "/Contents"), page.get("/Resources")]
    while pending:
        value = pending.pop()
        if hasattr(value, "idnum"):
            key = (value.idnum, value.generation)
            if key in measured:
                whole = whole and measured[key]
                continue
            measured[key] = True
            try:
                value = value.get_object()
            except Exception as error:  # noqa: BLE001 - an unreadable object is damage
                raise _classified(error) from error
            sound = value is not None and type(value).__name__ != "NullObject"
            if sound and hasattr(value, "get_data"):
                sound = (_is_picture(value) if value.get("/Subtype") == "/Image"
                         else _spend_stream(value, budget))
            measured[key] = sound
            whole = whole and sound
        budget.spend_elements()
        if isinstance(value, dict):
            if value.get("/Subtype") == "/Image":
                continue
            # `dict.items` leaves references unresolved, so `measured` can stop a cycle.
            pending.extend(item for key, item in dict.items(value) if key != "/Parent")
        elif isinstance(value, list):
            pending.extend(list.__iter__(value))
    return whole


def _is_picture(stream: Any) -> bool:
    """Whether a picture's data starts as its filter says. Nothing is decoded past the first
    piece; a filter not listed here is taken at its word."""
    filters = _filters(stream)
    raw = stream._data  # noqa: SLF001 - see `_spend_stream`
    if filters and filters[0] in _IMAGE_MAGIC:
        return raw.startswith(_IMAGE_MAGIC[filters[0]])
    if filters and filters[0] in ("/FlateDecode", "/Fl"):
        try:
            return bool(zlib.decompressobj().decompress(raw[:CHUNK_BYTES], CHUNK_BYTES))
        except zlib.error:
            return False
    return bool(raw)


def _filters(stream: Any) -> list[str]:
    declared = stream.get("/Filter")
    declared = declared.get_object() if declared is not None else []
    return [str(item) for item in (declared if isinstance(declared, list) else [declared])]


def _spend_stream(stream: Any, budget: Budget) -> bool:
    """One stream's decoded size, and whether it is whole. ASCII filters in front of Flate
    are undone first (they expand fourfold at most, which is spent); any other chain is
    decoded by pypdf under its own per-stream ceiling."""
    from pypdf.filters import ASCII85Decode, ASCIIHexDecode
    ascii_filters = {"/ASCII85Decode": ASCII85Decode, "/A85": ASCII85Decode,
                     "/ASCIIHexDecode": ASCIIHexDecode, "/AHx": ASCIIHexDecode}
    try:
        filters = _filters(stream)
        raw = stream._data  # noqa: SLF001 - the undecoded bytes have no public accessor
        if not filters:
            budget.spend_bytes(len(raw))
            return True
        while len(filters) > 1 and filters[0] in ascii_filters:
            raw = ascii_filters[filters.pop(0)].decode(raw)
            raw = raw.encode("latin-1") if isinstance(raw, str) else raw
            budget.spend_bytes(len(raw))
        if filters in (["/FlateDecode"], ["/Fl"]):
            return budget.spend_deflated(raw)
        budget.spend_bytes(len(stream.get_data()))
        return True
    except SourceOverLimit:
        raise
    except Exception as error:  # noqa: BLE001 - the page that needs this stream reports it
        refusal = _classified(error)
        if isinstance(refusal, SourceOverLimit):
            budget.check_time()
            raise refusal from error
        return False
