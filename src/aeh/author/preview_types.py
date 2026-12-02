"""What `inspect_source` returns: typed data about one teacher document (CT-AUTHOR-29/30).

Nothing here is markup. Every `text` is plain text for a reader to display as text, and
list levels, spans and cells are fields, so no consumer has to split flattened text to get
the structure back.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

#: What the preview can say about a source (FR-AUTHOR-39). `needs_reading` is a sound file
#: without machine-readable text; `refused` is one that cannot be used as it is.
SourceDisposition = Literal["readable", "needs_reading", "refused"]

#: `image_ref` and `unsupported` mark where something stands that the preview does not show.
PreviewBlockKind = Literal[
    "heading", "paragraph", "list_item", "table", "image_ref", "unsupported"]

#: What an `unsupported` block stands for.
UnsupportedConstruct = Literal[
    "text_box", "equation", "chart", "diagram", "shape", "embedded_object",
    "embedded_document", "tracked_deletion", "footnote", "endnote", "comment", "symbol",
    "ruby", "page_break", "section_break", "merged_cell_content", "cell_span", "other"]

PreviewWarningCode = Literal[
    "image_not_carried",           # a picture is marked, not shown
    "equation_not_carried",        # an equation is marked, not shown
    "structure_not_shown",         # some other construct the preview cannot show
    "external_content_not_loaded",  # content outside the file, never fetched
    "structure_guessed",           # an inferred heading, list or table
    "encoding_fallback",           # a text file that is not UTF-8
    "characters_replaced",         # bytes the detected encoding has no character for
    "page_not_read",               # a page whose text layer is missing, thin or unreadable
    "source_repaired",             # a PDF whose object index had to be rebuilt
]

#: Why a source is not simply readable. The teacher sees `reason` and `next_step` instead.
SourceReasonCode = Literal[
    "no_text_layer", "empty", "unsupported_type", "type_mismatch", "legacy_word",
    "password_protected", "corrupt", "limit_exceeded"]

#: Which bound a `limit_exceeded` refusal hit.
SourceLimitClass = Literal["bytes", "decompressed_bytes", "pages", "elements", "time"]


#: Why a page request has no picture (CT-AUTHOR-32). A source that does not match its digest
#: is `layout_unavailable`, like any other whose layout cannot be shown.
RasterError = Literal["invalid_page", "layout_unavailable", "limit_exceeded"]

#: What is behind a `layout_unavailable`.
RasterCause = Literal[
    "digest_mismatch", "no_page_layout", "renderer_not_configured", "active_content",
    "password_protected", "corrupt", "page_damaged", "renderer_failed", "worker_unavailable"]

#: Which bound a `limit_exceeded` page request hit.
RasterLimitClass = Literal[
    "bytes", "decompressed_bytes", "pages", "elements", "time", "raster_pixels",
    "image_pixels", "memory", "concurrency"]

#: What a picture shows: a page of the source itself, or of a copy converted from it.
RasterRepresentation = Literal["source_page", "converted_page"]


@dataclass(frozen=True)
class PreviewWarning:
    """One thing the preview guessed or could not show, and where. `block` is the ordinal of
    the top-level block concerned; `row` and `column` narrow it to a table cell; `page` is a
    physical page (PDF only); `part` names a place outside the body."""

    code: PreviewWarningCode
    message: str
    block: int | None = None
    row: int | None = None
    column: int | None = None
    page: int | None = None
    part: Literal["header", "footer"] | None = None


@dataclass(frozen=True)
class PreviewCell:
    """One table cell at its 0-based grid position. An empty cell has `text == ""`; a grid
    position covered by another cell's span has no cell of its own. `blocks` is the cell's
    typed content, with ordinals that restart at 0."""

    row: int
    column: int
    text: str
    row_span: int = 1
    col_span: int = 1
    blocks: tuple["PreviewBlock", ...] = ()


@dataclass(frozen=True)
class PreviewBlock:
    """One block in document order.

    `ordinal` is the 0-based position in its sequence. `page` is a physical page, 1-based,
    and null where the format has none (DOCX, TXT). `level` is a heading's level (null for a
    document title) or a list item's 1-based nesting depth (null when it is inferred).
    `break_after` is the exact line break that follows in a TXT source, so joining
    `text + break_after` over the blocks gives back every decoded character. An image or
    unsupported construct inside a paragraph follows that paragraph's block, with `within`
    its ordinal and `offset` the character position. `blocks` is the typed content of a text
    box.
    """

    kind: PreviewBlockKind
    text: str
    ordinal: int
    page: int | None = None
    level: int | None = None
    ordered: bool | None = None
    inferred: bool = False
    rows: tuple[tuple[PreviewCell, ...], ...] | None = None
    construct: UnsupportedConstruct | None = None
    within: int | None = None
    offset: int | None = None
    break_after: str = ""
    blocks: tuple["PreviewBlock", ...] = ()


@dataclass(frozen=True)
class PreviewPage:
    """One physical page, 1-based, and whether it carries machine-readable text."""

    page: int
    has_text: bool


@dataclass(frozen=True)
class PreviewStats:
    """What the inspection measured, next to its disposition (seam 4)."""

    byte_size: int
    decompressed_bytes: int
    element_count: int


@dataclass(frozen=True)
class SourcePreview:
    """One source as inspected. `digest` is the SHA-256 of the bytes given, `media_type` the
    type those bytes were verified to be (null when they were not). `pages` is the page
    inventory; it is empty, and `page_count` null, for a format without physical pages.
    `reason_code`, `reason` and `next_step` are set unless the source is readable; `limit`
    only for an over-limit refusal. A refused source carries no blocks and no pages."""

    digest: str
    media_type: str | None
    disposition: SourceDisposition
    blocks: tuple[PreviewBlock, ...] = ()
    page_count: int | None = None
    pages: tuple[PreviewPage, ...] = ()
    warnings: tuple[PreviewWarning, ...] = ()
    reason_code: SourceReasonCode | None = None
    reason: str | None = None
    next_step: str | None = None
    limit: SourceLimitClass | None = None
    stats: PreviewStats = PreviewStats(0, 0, 0)


@dataclass(frozen=True)
class RasterPage:
    """One page as a picture, or why there is none: `image` is set exactly when `error` is not.

    `digest` is the SHA-256 of the bytes given, which no rendition replaces; `page` is the
    1-based page asked for. A picture carries what it shows (`representation`, and `label` and
    `limitations` in the teacher's words); a failure carries `reason` and `next_step`.
    """

    digest: str
    page: int
    error: RasterError | None = None
    cause: RasterCause | None = None
    limit: RasterLimitClass | None = None
    reason: str | None = None
    next_step: str | None = None
    image: bytes | None = None
    media_type: str | None = None
    width: int | None = None
    height: int | None = None
    page_count: int | None = None
    representation: RasterRepresentation | None = None
    label: str | None = None
    limitations: tuple[str, ...] = ()
