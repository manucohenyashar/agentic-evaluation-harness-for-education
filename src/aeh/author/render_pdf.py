"""One PDF page as a PNG (FR-AUTHOR-37, NFR-AUTHOR-09). Runs in the render worker only.

`pypdf` finds the page, the same parser the page inventory comes from, and writes it alone
into a new file that holds what the page draws and nothing that acts: no actions, scripts,
attachments, form or links. That file is measured against the limits, and only then given to
`pdfium`. So the picture can only be of the page asked for, and an oversized one is refused
before it is decoded.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import Any

from .preview_budget import Budget, PasswordProtected, SourceCorrupt, SourceOverLimit
from .preview_pdf import (
    _classified, _filters, _index_is_intact, _is_picture, _is_whole, _open, _quiet_parser,
    _resolved, _Sound, _spend_object_streams, _spend_stream)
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
#: Filters whose decoded size can be measured without a picture decoder.
_PLAIN_FILTERS = frozenset((
    "/ASCII85Decode", "/A85", "/ASCIIHexDecode", "/AHx", "/FlateDecode", "/Fl",
    "/LZWDecode", "/LZW", "/RunLengthDecode", "/RL"))
_JPEG_FILTERS = (["/DCTDecode"], ["/DCT"])
_COMPONENTS = {"/DeviceRGB": 3, "/DeviceCMYK": 4}


@dataclass(frozen=True)
class DrawnPage:
    png: bytes
    width: int
    height: int
    page_count: int
    repaired: bool


def render_pdf_page(data: bytes, page_no: int, dpi: int, budget: Budget) -> DrawnPage:
    """Page `page_no` of the PDF. Raises instead of returning part of a page."""
    with _quiet_parser():
        intact = _index_is_intact(data)
        reader, pages = _open(data, budget)
        if page_no > len(pages):
            raise InvalidPage
        try:
            _spend_object_streams(reader, budget)
            single = _single_page_file(reader, pages[page_no - 1], budget)
        except (LayoutUnavailable, RenderOverLimit, PasswordProtected, SourceCorrupt,
                SourceOverLimit, MemoryError):
            raise
        except Exception as error:  # noqa: BLE001 - a parser failure is a damaged file
            raise _classified(error) from error
    budget.check_time()
    png, width, height = _rasterize(single, dpi, budget)
    budget.check_time()
    return DrawnPage(png, width, height, len(pages), repaired=not intact)


# -- the page on its own, without anything active ------------------------------------------------


def _single_page_file(reader: Any, page: Any, budget: Budget) -> bytes:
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
    _require_whole_page(writer, alone, budget)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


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


def _require_whole_page(writer: Any, page: Any, budget: Budget) -> None:
    """Every stream in the file is measured, and everything the page draws is there."""
    sound: _Sound = {}
    pixels = 0
    for number, value in enumerate(writer._objects, start=1):  # noqa: SLF001
        budget.spend_elements()
        if not hasattr(value, "get_data"):
            continue
        if "/F" in value:
            raise LayoutUnavailable("page_damaged")  # its data is in another file
        if value.get("/Subtype") == "/Image":
            pixels += _image_pixels(value)
            if pixels > budget.limits.max_image_pixels:
                raise RenderOverLimit("image_pixels")
            whole = _is_whole_picture(value, budget)
            if not whole:
                raise LayoutUnavailable("page_damaged")
        else:
            whole = _spend_stream(value, budget)
        sound[number, 0] = whole
    if not _is_whole(page, budget, sound):
        raise LayoutUnavailable("page_damaged")


def _image_pixels(image: Any) -> int:
    """The picture's size: what it declares, or what its data says when that is more."""
    declared = int(image.get("/Width", 0)) * int(image.get("/Height", 0))
    if _filters(image) not in (*_JPEG_FILTERS, ["/JPXDecode"]):
        return declared
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None  # the limit decides, and only the header is read here
    try:
        with Image.open(io.BytesIO(image._data),  # noqa: SLF001
                        formats=("JPEG", "JPEG2000")) as found:
            return max(declared, found.width * found.height)
    except Exception as error:  # noqa: BLE001 - not a picture after all
        raise LayoutUnavailable("page_damaged") from error


def _is_whole_picture(image: Any, budget: Budget) -> bool:
    """Whether the picture's data is all there, as far as that shows without drawing it."""
    filters = _filters(image)
    raw = image._data  # noqa: SLF001 - the undecoded bytes have no public accessor
    if not set(filters) <= _PLAIN_FILTERS:
        if filters in _JPEG_FILTERS and b"\xff\xd9" not in raw:
            return False
        if filters[:1] in (["/FlateDecode"], ["/Fl"]):
            return budget.spend_deflated(raw)  # the picture format inside it stays closed
        return _is_picture(image)
    before = budget.decompressed_bytes
    if not _spend_stream(image, budget):
        return False
    bits = 1 if image.get("/ImageMask") else int(image.get("/BitsPerComponent", 1))
    components = _COMPONENTS.get(str(image.get("/ColorSpace")), 1)
    row = (int(image.get("/Width", 0)) * bits * components + 7) // 8
    return budget.decompressed_bytes - before >= row * int(image.get("/Height", 0))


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
