"""One PDF page as a PNG (FR-AUTHOR-37, NFR-AUTHOR-09). Runs in the render worker only.

`pypdf` finds the page, the same parser the page inventory comes from, and writes it alone
into a new file that holds what the page draws and nothing that acts: no actions, scripts,
attachments, form or links. What it draws is measured and checked (`render_drawn.py`), and
only then given to `pdfium`. So the picture can only be of the page asked for, and an oversized one is refused
before it is decoded.
"""

from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass
from typing import Any

from .preview_budget import Budget, PasswordProtected, SourceCorrupt, SourceOverLimit
from .preview_pdf import (
    _classified, _index_is_intact, _open, _quiet_parser, _resolved, _spend_object_streams)
from .render_drawn import check_drawn, is_damage
from .render_errors import InvalidPage, LayoutUnavailable, RenderOverLimit

#: What a page keeps in the file that is drawn: where it draws, and with what.
_PAGE_KEYS = frozenset((
    "/Type", "/MediaBox", "/CropBox", "/BleedBox", "/TrimBox", "/ArtBox", "/Rotate",
    "/UserUnit", "/Resources", "/Contents", "/Group"))
#: What an annotation keeps: its look and its place. Never an action, a target or a file.
_ANNOTATION_KEYS = frozenset((
    "/Type", "/Subtype", "/Rect", "/F", "/AP", "/AS", "/Border", "/BS", "/BE", "/C", "/IC",
    "/CA", "/ca", "/BM", "/OC", "/QuadPoints", "/InkList", "/L", "/LE", "/Vertices", "/RD"))
#: Annotations that only act, or that show nothing until somebody opens them.
_UNDRAWN_ANNOTATIONS = ("/Popup", "/Link", "/FileAttachment")
_MAX_FIELD_DEPTH = 32
_DRAWS_TEXT = re.compile(rb"\b(?:Tj|TJ|Do)\b|['\"]")


@dataclass(frozen=True)
class DrawnPage:
    png: bytes
    width: int
    height: int
    page_count: int
    repaired: bool
    unchecked_pictures: bool
    unshown_fields: bool


def render_pdf_page(data: bytes, page_no: int, dpi: int, budget: Budget) -> DrawnPage:
    """Page `page_no` of the PDF. Raises instead of returning part of a page."""
    with _quiet_parser():
        intact = _index_is_intact(data)
        reader, pages = _open(data, budget)
        if page_no > len(pages):
            raise InvalidPage
        try:
            _spend_object_streams(reader, budget)
            page = pages[page_no - 1]
            unshown = _has_unshown_fields(reader, page)
            single, checked = _single_page_file(reader, page, budget)
        except (LayoutUnavailable, RenderOverLimit, PasswordProtected, SourceCorrupt,
                SourceOverLimit, MemoryError):
            raise
        except Exception as error:  # noqa: BLE001 - a parser failure is a damaged file
            raise _classified(error) from error
    budget.check_time()
    png, width, height = _rasterize(single, dpi, budget)
    budget.check_time()
    return DrawnPage(png, width, height, len(pages), repaired=not intact,
                     unchecked_pictures=not checked, unshown_fields=unshown)


# -- the page on its own, without anything active ------------------------------------------------


def _single_page_file(reader: Any, page: Any, budget: Budget) -> tuple[bytes, bool]:
    from pypdf import PdfWriter
    from pypdf.generic import NameObject
    annotations = _inert_annotations(page, budget)
    for key in [key for key in page if key not in _PAGE_KEYS]:
        del page[key]
    if annotations:
        page[NameObject("/Annots")] = annotations
    writer = PdfWriter()
    alone = writer.add_page(page)
    layers = reader.trailer["/Root"].get("/OCProperties")
    if layers is not None:
        # Which layers show is part of how the page looks.
        writer._root_object[NameObject("/OCProperties")] = layers.clone(writer)  # noqa: SLF001
    try:
        checked = check_drawn(alone, budget)
    except Exception as error:  # noqa: BLE001 - narrowed by `is_damage`
        if is_damage(error):
            raise LayoutUnavailable("page_damaged") from error
        raise
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue(), checked


def _inert_annotations(page: Any, budget: Budget) -> Any:
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject
    kept = ArrayObject()
    listed = _resolved(dict.get(page, "/Annots"))
    for item in list.__iter__(listed) if isinstance(listed, list) else ():
        budget.spend_elements()
        annotation = _resolved(item)
        if not isinstance(annotation, dict) or (
                annotation.get("/Subtype") in _UNDRAWN_ANNOTATIONS):
            continue
        inert = DictionaryObject({
            NameObject(key): value for key, value in dict.items(annotation)
            if key in _ANNOTATION_KEYS})
        if inert.get("/Subtype") == "/Widget":
            # pdfium draws form fields only with its form engine running. As a stamp the
            # field shows the same appearance and is nothing more than a picture.
            inert[NameObject("/Subtype")] = NameObject("/Stamp")
        kept.append(inert)
    return kept


def _has_unshown_fields(reader: Any, page: Any) -> bool:
    """Whether the page has a filled-in field or a typed note whose text may not be drawn."""
    form = _resolved(reader.trailer["/Root"].get("/AcroForm"))
    stale = isinstance(form, dict) and "true" in str(form.get("/NeedAppearances", "")).lower()
    listed = _resolved(dict.get(page, "/Annots"))
    for item in list.__iter__(listed) if isinstance(listed, list) else ():
        annotation = _resolved(item)
        if not isinstance(annotation, dict):
            continue
        kind = annotation.get("/Subtype")
        written = _has_value(annotation) if kind == "/Widget" else (
            kind == "/FreeText" and bool(annotation.get("/Contents")))
        if written and (stale or not _shows_something(annotation)):
            return True
    return False


def _has_value(field: Any) -> bool:
    for _ in range(_MAX_FIELD_DEPTH):
        if "/V" in field:
            return bool(str(field.get("/V")).strip())
        field = _resolved(dict.get(field, "/Parent"))
        if not isinstance(field, dict):
            return False
    return False


def _shows_something(annotation: Any) -> bool:
    """Whether its appearance draws text or another form. A button's states always count."""
    looks = _resolved(dict.get(annotation, "/AP"))
    normal = _resolved(dict.get(looks, "/N")) if isinstance(looks, dict) else None
    if not hasattr(normal, "get_data"):
        return isinstance(normal, dict)
    return _DRAWS_TEXT.search(normal.get_data()) is not None


# -- drawing it --------------------------------------------------------------------------------


def _rasterize(single: bytes, dpi: int, budget: Budget) -> tuple[bytes, int, int]:
    import pypdfium2 as pdfium
    try:
        page = pdfium.PdfDocument(single)[0]
        scale = dpi / 72.0
        width, height = (side * scale for side in page.get_size())
        if not (0 < width < math.inf and 0 < height < math.inf):
            raise LayoutUnavailable("page_damaged")
        if math.ceil(width) * math.ceil(height) > budget.limits.max_raster_pixels:
            raise RenderOverLimit("raster_pixels")
        picture = page.render(scale=scale, may_draw_forms=False).to_pil().convert("RGB")
    except pdfium.PdfiumError as error:
        raise LayoutUnavailable("page_damaged") from error
    out = io.BytesIO()
    picture.save(out, format="PNG")
    return out.getvalue(), picture.width, picture.height
