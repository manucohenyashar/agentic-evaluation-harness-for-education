"""Whether the pictures a page draws are whole, and how big they are (NFR-AUTHOR-09)."""

from __future__ import annotations

import io
import zlib
from typing import Any

from .preview_budget import Budget
from .preview_pdf import _filters, _resolved, _spend_stream
from .render_errors import LayoutUnavailable, RenderOverLimit

#: Filters whose decoded size can be measured without a picture decoder.
_PLAIN = frozenset((
    "/ASCII85Decode", "/A85", "/ASCIIHexDecode", "/AHx", "/FlateDecode", "/Fl",
    "/LZWDecode", "/LZW", "/RunLengthDecode", "/RL"))
_FLATE = ("/FlateDecode", "/Fl")
_JPEG = ("/DCTDecode", "/DCT")
_JPX = "/JPXDecode"
_COMPONENTS = {"/DeviceRGB": 3, "/RGB": 3, "/DeviceCMYK": 4, "/CMYK": 4, "/CalRGB": 3,
               "/Lab": 3}
#: Two different endings for a JPEG. A whole one never reads them; a cut one shows them.
_ENDINGS = (b"\x00" * 4096, b"\x5a\xa5" * 2048)
_INLINE_KEYS = {"/W": "/Width", "/H": "/Height", "/BPC": "/BitsPerComponent",
                "/CS": "/ColorSpace", "/F": "/Filter", "/IM": "/ImageMask",
                "/DP": "/DecodeParms", "/D": "/Decode", "/I": "/Interpolate"}
_INLINE_FILTERS = {"/AHx": "/ASCIIHexDecode", "/A85": "/ASCII85Decode", "/LZW": "/LZWDecode",
                   "/Fl": "/FlateDecode", "/RL": "/RunLengthDecode",
                   "/CCF": "/CCITTFaxDecode", "/DCT": "/DCTDecode"}
#: Deeper than colour spaces are ever built from one another.
_MAX_SPACE_DEPTH = 8


class PictureCheck:
    """The pictures of one page. `all_checked` is false when one is in a format whose data
    cannot be checked here (fax and JBIG2 scans)."""

    def __init__(self, budget: Budget) -> None:
        self.budget = budget
        self.all_checked = True
        self._pixels = 0
        self._seen: set[int] = set()

    def check(self, image: Any) -> None:
        if id(image) in self._seen:
            return
        self._seen.add(id(image))
        if "/F" in image:
            raise LayoutUnavailable("page_damaged")  # its data is in another file
        if "/ColorSpace" in image:
            self.check_space(dict.get(image, "/ColorSpace"))
        self._check(image, _components(image.get("/ColorSpace")))
        for key in ("/SMask", "/Mask"):
            mask = _resolved(dict.get(image, key))
            if hasattr(mask, "get_data"):
                self.check(mask)
            elif mask is None and key in image:
                raise LayoutUnavailable("page_damaged")

    def check_space(self, space: Any, depth: int = 0) -> None:
        """The data a colour space is made of: a palette, a profile, its tint function."""
        value = _resolved(space)
        if space is not None and (value is None or type(value).__name__ == "NullObject"):
            raise LayoutUnavailable("page_damaged")
        if depth > _MAX_SPACE_DEPTH:
            raise LayoutUnavailable("page_damaged")
        if hasattr(value, "get_data"):
            if id(value) not in self._seen:
                self._seen.add(id(value))
                if "/F" in value or not _spend_stream(value, self.budget):
                    raise LayoutUnavailable("page_damaged")
        elif isinstance(value, list):
            for item in list.__iter__(value):
                self.check_space(item, depth + 1)
        elif isinstance(value, dict) and value.get("/FunctionType") == 3:
            self.check_space(dict.get(value, "/Functions"), depth + 1)

    def check_inline(self, settings: Any, data: bytes, resources: dict) -> None:
        from pypdf.generic import ArrayObject, EncodedStreamObject, NameObject
        image = EncodedStreamObject()
        for key, value in settings.items():
            image[NameObject(_INLINE_KEYS.get(key, key))] = value
        # pypdf does not know every short name when it stands alone.
        image[NameObject("/Filter")] = ArrayObject(
            NameObject(_INLINE_FILTERS.get(name, name)) for name in _filters(image))
        image._data = data  # noqa: SLF001 - as pypdf's own reader sets it
        space = image.get("/ColorSpace")
        named = _resolved(dict.get(resources, "/ColorSpace"))
        if isinstance(named, dict) and str(space) in named:
            space = dict.get(named, str(space))
        self.check_space(space)
        self._check(image, _components(space))

    def _check(self, image: Any, components: int) -> None:
        width, height = int(image.get("/Width", 0)), int(image.get("/Height", 0))
        self._spend_pixels(width * height)
        filters, data = _filters(image), image._data  # noqa: SLF001
        while len(filters) > 1 and filters[0] in _FLATE and not set(filters) <= _PLAIN:
            # A picture format inside a compressed stream.
            if not self.budget.spend_deflated(data):
                raise LayoutUnavailable("page_damaged")
            data = zlib.decompressobj().decompress(data)
            filters = filters[1:]
        if set(filters) <= _PLAIN:
            mask = image.get("/ImageMask")
            bits = 1 if getattr(mask, "value", mask) is True else int(image.get("/BitsPerComponent", 8))
            before = self.budget.decompressed_bytes
            whole = _spend_stream(image, self.budget)
            size = self.budget.decompressed_bytes - before
            whole = whole and size >= (width * bits * components + 7) // 8 * height
        elif len(filters) == 1 and (filters[0] in _JPEG or filters[0] == _JPX):
            whole = self._decodes(data, filters[0] in _JPEG, width * height)
        else:
            self.all_checked = False
            whole = bool(data)
        if not whole:
            raise LayoutUnavailable("page_damaged")

    def _spend_pixels(self, count: int) -> None:
        self._pixels += max(count, 0)
        if self._pixels > self.budget.limits.max_image_pixels:
            raise RenderOverLimit("image_pixels")

    def _decodes(self, data: bytes, jpeg: bool, declared: int) -> bool:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None  # the limit decides, from the header
        try:
            with Image.open(io.BytesIO(data), formats=("JPEG", "JPEG2000")) as found:
                self._spend_pixels(found.width * found.height - declared)
                if not jpeg:
                    found.load()
                    return True
            end = _jpeg_end(data)
            if end is None:
                return False
            checksums = set()
            for ending in _ENDINGS:
                self.budget.check_time()
                with Image.open(io.BytesIO(data[:end] + ending + b"\xff\xd9"),
                                formats=("JPEG",)) as found:
                    checksums.add(zlib.crc32(found.tobytes()))
            return len(checksums) == 1
        except (OSError, SyntaxError, ValueError, EOFError):
            return False


def _jpeg_end(data: bytes) -> int | None:
    """Where a JPEG's closing marker stands: after its picture data, not inside a thumbnail."""
    offset = data.find(b"\xff\xd8") + 2
    while 2 <= offset < len(data) - 3 and data[offset] == 0xFF:
        marker = data[offset + 1]
        if marker == 0xDA:
            end = data.rfind(b"\xff\xd9", offset)
            return end if end >= 0 else None
        if marker == 0xFF:
            offset += 1
            continue
        offset += 2 + int.from_bytes(data[offset + 2:offset + 4], "big")
    return None


def _components(space: Any) -> int:
    space = _resolved(space)
    if not isinstance(space, list) or not space:
        return _COMPONENTS.get(str(space), 1)
    kind = str(space[0])
    if kind == "/ICCBased":
        profile = _resolved(list.__getitem__(space, 1))
        return int(profile.get("/N", 1)) if isinstance(profile, dict) else 1
    if kind == "/DeviceN":
        return len(_resolved(list.__getitem__(space, 1)))
    return _COMPONENTS.get(kind, 1)
