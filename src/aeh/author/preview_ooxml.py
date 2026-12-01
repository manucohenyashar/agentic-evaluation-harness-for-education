"""A `.docx` package opened and parsed under bounds: zip entries, then XML parts.

The draft's normalizer hands the file to a converter that decompresses, parses and scans
without bounds and reports drops without positions. The preview needs both, so it reads the
package itself. Nothing is resolved outside the file: relationships are read only to say
that something external exists.
"""

from __future__ import annotations

import io
import struct
import zipfile
import zlib
from xml.parsers import expat

from .preview_budget import (
    CHUNK_BYTES, Budget, PasswordProtected, SourceCorrupt, SourceOverLimit)

DOCUMENT_PART = "word/document.xml"

#: Deeper nesting than any document needs; it keeps the recursive walk off Python's own
#: recursion limit. A safety property, so it is not an environment knob.
MAX_XML_DEPTH = 128

_OFFICE = "http://schemas.openxmlformats.org/"
_STRICT = "http://purl.oclc.org/ooxml/"
_NAMESPACES = {
    _OFFICE + "wordprocessingml/2006/main": "w",
    _STRICT + "wordprocessingml/main": "w",
    _OFFICE + "officeDocument/2006/relationships": "r",
    _STRICT + "officeDocument/relationships": "r",
    _OFFICE + "officeDocument/2006/math": "m",
    _STRICT + "officeDocument/math": "m",
    _OFFICE + "drawingml/2006/main": "a",
    _STRICT + "drawingml/main": "a",
    _OFFICE + "drawingml/2006/wordprocessingDrawing": "wp",
    _STRICT + "drawingml/wordprocessingDrawing": "wp",
    _OFFICE + "drawingml/2006/chart": "c",
    _STRICT + "drawingml/chart": "c",
    _OFFICE + "drawingml/2006/diagram": "dgm",
    _STRICT + "drawingml/diagram": "dgm",
    _OFFICE + "markup-compatibility/2006": "mc",
    "urn:schemas-microsoft-com:vml": "v",
}


class Node:
    """One XML element: `w:p`-style tag, attributes named the same way, children, text."""

    __slots__ = ("tag", "attributes", "children", "text")

    def __init__(self, tag: str, attributes: dict[str, str]) -> None:
        self.tag = tag
        self.attributes = attributes
        self.children: list[Node] = []
        self.text = ""

    def get(self, name: str, default: str = "") -> str:
        return self.attributes.get(name, default)

    def child(self, tag: str) -> "Node | None":
        return next((child for child in self.children if child.tag == tag), None)

    def value(self, tag: str) -> str | None:
        """The `w:val` of the child `tag`: None without the child, "" without a value."""
        found = self.child(tag)
        return None if found is None else found.get("w:val")


def open_package(data: bytes, budget: Budget) -> dict[str, bytes]:
    """The package's XML parts by name. Every entry is decompressed under the budget, so a
    damaged or oversized one is found whether or not the preview needs it; only the parts
    the preview reads are kept."""
    parts: dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            budget.spend_elements(len(entries))
            if any(entry.flag_bits & 0x1 for entry in entries):
                raise PasswordProtected
            for entry in entries:
                # Other methods cannot be decompressed a bounded piece at a time, and Word
                # writes neither of them.
                if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise SourceCorrupt
                keep = _is_wanted(entry.filename)
                if keep and entry.filename in parts:
                    raise SourceCorrupt  # two bodies: no way to say which is the document
                chunks = []
                with archive.open(entry) as stream:
                    while chunk := stream.read(CHUNK_BYTES):
                        budget.spend_bytes(len(chunk))
                        if keep:
                            chunks.append(chunk)
                if keep:
                    parts[entry.filename] = b"".join(chunks)
    except (SourceCorrupt, SourceOverLimit, PasswordProtected):
        raise
    except (zipfile.BadZipFile, zlib.error, struct.error, EOFError, OSError, RuntimeError,
            NotImplementedError, ValueError, OverflowError) as error:
        raise SourceCorrupt from error
    return parts


def _is_wanted(name: str) -> bool:
    folder, _, leaf = name.rpartition("/")
    return name in (DOCUMENT_PART, "word/_rels/document.xml.rels", "word/styles.xml",
                    "word/numbering.xml") or (
        folder == "word" and leaf.startswith(("header", "footer")) and leaf.endswith(".xml"))


def parse_part(raw: bytes, budget: Budget) -> Node:
    """One part as a tree. A document type declaration is refused outright: Office never
    writes one, and entities are the only thing it could be for."""
    root = Node("", {})
    stack = [root]
    texts: list[list[str]] = [[]]
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.buffer_text = True

    def on_start(name: str, attributes: dict[str, str]) -> None:
        budget.spend_elements()
        if len(stack) > MAX_XML_DEPTH:
            raise SourceOverLimit("elements")
        node = Node(_short(name),
                    {_short(key): value for key, value in attributes.items()})
        stack[-1].children.append(node)
        stack.append(node)
        texts.append([])

    def on_end(_: str) -> None:
        stack.pop().text = "".join(texts.pop())

    def on_doctype(*_: object) -> None:
        raise SourceCorrupt

    parser.StartElementHandler = on_start
    parser.EndElementHandler = on_end
    parser.CharacterDataHandler = lambda text: texts[-1].append(text)
    parser.StartDoctypeDeclHandler = on_doctype
    try:
        for start in range(0, len(raw), CHUNK_BYTES):
            parser.Parse(raw[start:start + CHUNK_BYTES], False)
            budget.check_time()
        parser.Parse(b"", True)
    except (expat.ExpatError, ValueError, LookupError) as error:
        raise SourceCorrupt from error
    return root.children[0]


def _short(name: str) -> str:
    namespace, space, local = name.rpartition(" ")
    if not space:
        return local
    return f"{_NAMESPACES.get(namespace, '?')}:{local}"
