"""Clean views of the OCR protocol; stored transcripts and citation bytes never change."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .markup import PAGE_BREAK, REGION_CLOSE, REGION_OPEN, UNTRUSTED_CLOSE, UNTRUSTED_OPEN

# Frozen grading runs opt in to a new request contract. The reader’s v5 transport is unchanged.
LAYOUT_PROMPT_VERSION = "judge-prompt/5"
_BLOCK = re.compile(re.escape(REGION_OPEN) + r"(?P<header>[^>]*?)-->(?P<body>.*?)"
                    + re.escape(REGION_CLOSE), re.DOTALL)
_INLINE = re.compile(r"(?P<strike><s>)(?P<crossed>[^<>]*)</s>|"
                     r"(?P<uncertain><unresolved>)(?P<word>[^<>]*)</unresolved>")
_CODE = re.compile(r"```[^\n]*\r?\n.*?```|`[^`\n]*`", re.DOTALL)


class OcrLayoutError(ValueError):
    """A recorded OCR envelope cannot safely be projected as page text."""


@dataclass(frozen=True)
class _Piece:
    text: str
    start: int | None
    end: int | None
    exact: bool = True

    def cut(self, lo: int, hi: int) -> _Piece:
        if lo == 0 and hi == len(self.text):
            return self
        text = self.text[lo:hi]
        if self.start is None or not self.exact:
            return _Piece(text, None, None)
        start = self.start + len(self.text[:lo].encode("utf-8"))
        return _Piece(text, start, start + len(text.encode("utf-8")))


@dataclass(frozen=True)
class LayoutText:
    """Rendered text paired with the canonical byte ranges it came from."""

    _pieces: tuple[_Piece, ...]

    @classmethod
    def original(cls, text: str) -> LayoutText:
        return cls((_Piece(text, 0, len(text.encode("utf-8"))),))

    @property
    def text(self) -> str:
        return "".join(piece.text for piece in self._pieces)

    def canonical_span(self, start: int, end: int) -> tuple[int, int] | None:
        """Translate a visible UTF-8 range, only if it is contiguous and real."""
        if not 0 <= start < end:
            return None
        base = 0
        anchor = last = None
        for piece in self._pieces:
            data = piece.text.encode("utf-8")
            limit = base + len(data)
            lo, hi = max(start, base), min(end, limit)
            if lo < hi:
                if piece.start is None or piece.end is None:
                    return None
                if piece.exact:
                    try:
                        data[lo - base:hi - base].decode("utf-8")
                    except UnicodeDecodeError:
                        return None
                    left, right = piece.start + lo - base, piece.start + hi - base
                elif lo == base and hi == limit:
                    left, right = piece.start, piece.end
                else:
                    return None  # never cite the inside of a replacement token
                if last is not None and left != last:
                    return None  # the range crosses removed or inserted markup
                anchor = left if anchor is None else anchor
                last = right
            if limit >= end:
                return (anchor, last) if anchor is not None and last is not None else None
            base = limit
        return None

    def edited(self, edits: Iterable[tuple[int, int, str]], *, mapped: bool = False) -> LayoutText:
        """Apply sorted character-range edits; replacement layout has no evidence address."""
        result: list[_Piece] = []
        pieces = iter(self._pieces)
        item = next(pieces, None)
        cursor = offset = 0

        def take(until: int, dest: list[_Piece]) -> None:
            nonlocal item, cursor, offset
            while cursor < until and item is not None:
                amount = min(until - cursor, len(item.text) - offset)
                if amount:
                    dest.append(item.cut(offset, offset + amount))
                    cursor += amount
                    offset += amount
                if offset == len(item.text):
                    item, offset = next(pieces, None), 0

        for lo, hi, replacement in edits:
            if cursor > lo or hi < lo:
                raise ValueError("OCR layout edits overlap")
            take(lo, result)
            removed: list[_Piece] = []
            take(hi, removed)
            if replacement:
                span = (LayoutText(tuple(removed)).canonical_span(
                    0, sum(len(piece.text.encode("utf-8")) for piece in removed)) if mapped else None)
                result.append(_Piece(replacement, *(span or (None, None)), exact=False))
        if item is not None:
            if offset < len(item.text):
                result.append(item.cut(offset, len(item.text)))
            result.extend(pieces)
        return LayoutText(tuple(result))

    def replaced(self, before: str, after: str) -> LayoutText:
        edits = ((m.start(), m.end(), after) for m in re.finditer(re.escape(before), self.text))
        return self.edited(edits, mapped=True)


def _inline_layout(body: str, start: int) -> Iterable[tuple[int, int, str]]:
    """Keep the OCR annotation’s meaning in ordinary text layout, not OCR syntax."""
    code = tuple((m.start(), m.end()) for m in _CODE.finditer(body))
    inline = []
    for match in _INLINE.finditer(body):
        if any(low <= match.start() < high for low, high in code):
            continue
        inline.append((match.start(), match.end()))
        group = "crossed" if match.group("strike") else "word"
        opening, closing = ("~~", "~~") if group == "crossed" else ("[unclear: ", "]")
        yield start + match.start(), start + match.start(group), opening
        yield start + match.end(group), start + match.end(), closing
    # The correction-reference line is a generated link between regions, not answer text.
    for match in re.finditer(r"(?m)^[ \t]*~~superseded-by[ \t]+[A-Za-z0-9_.:-]+[ \t]*(?=\r?$)", body):
        if not any(low < match.end() and match.start() < high for low, high in (*code, *inline)):
            yield start + match.start(), start + match.end(), ""


def clean_ocr_body(body: str, *, framed: bool = False) -> str:
    """Layout for an already scoped body read from a known OCR region."""
    if framed:
        # The region wrapper owns one framing newline at each edge, not indentation
        # or additional blank lines in the answer.
        body = body.removeprefix("\r\n" if body.startswith("\r\n") else "\n")
        body = body.removesuffix("\r\n" if body.endswith("\r\n") else "\n")
    return LayoutText.original(body).edited(sorted(_inline_layout(body, 0))).text


def project_ocr(text: str, *, page_separator: str = "", selections: bool = False) -> LayoutText:
    """Read a known OCR envelope. Plain text passes unchanged; malformed wrappers fail.

    The grammar owns region wrappers and page delimiters only at OCR boundaries. Other
    comments and markup are copied, not interpreted or stripped. Callers must know the
    text originates in the OCR protocol, not a pasted answer or arbitrary audit field.
    """
    from .regions import _parse_region_attributes

    edits = []
    cursor = 0

    def outside(end: int) -> None:
        fragment = text[cursor:end]
        if REGION_OPEN in fragment or REGION_CLOSE in fragment:
            raise OcrLayoutError("The recorded OCR layout could not be read.")
        for marker in re.finditer(re.escape(PAGE_BREAK), fragment):
            edits.append((cursor + marker.start(), cursor + marker.end(), page_separator))

    for block in _BLOCK.finditer(text):
        outside(block.start())
        header, body = block.group("header"), block.group("body")
        if REGION_OPEN in body:
            raise OcrLayoutError("The recorded OCR layout could not be read.")
        attrs = _parse_region_attributes(header)
        if not attrs:
            raise OcrLayoutError("The recorded OCR layout could not be read.")
        if (selections and not body.strip() and attrs.get("kind") == "selection_mark"
                and attrs.get("state") != "blank" and attrs.get("selection_state") == "resolved"
                and (choice := attrs.get("selection"))):
            edits.append((block.start(), block.end(), choice))
        else:
            lead = 2 if body.startswith("\r\n") else int(body.startswith("\n"))
            rest = body[lead:]
            tail = 2 if rest.endswith("\r\n") else int(rest.endswith("\n"))
            low, high = block.start("body") + lead, block.end("body") - tail
            edits.append((block.start(), low, ""))
            edits.extend(_inline_layout(text[low:high], low))
            edits.append((high, block.end(), ""))
        cursor = block.end()
    outside(len(text))
    return LayoutText.original(text).edited(sorted(edits))


def clean_ocr_text(text: str) -> str:
    """Plain layout for a known OCR-derived model input without citation coordinates."""
    return project_ocr(text).text


def extraction_layout(text: str, name: object, ref: str | None) -> LayoutText:
    """Exactly the fenced interior on which the new extraction prompt counts bytes."""
    from .identity import identity_head_edits

    view = project_ocr(text)
    if isinstance(name, str) and name and ref:
        view = view.replaced(name, ref)
    view = view.edited(identity_head_edits(view.text, ref), mapped=True)
    return (view.replaced(UNTRUSTED_CLOSE, "<\\/" + UNTRUSTED_CLOSE[2:])
                .replaced(UNTRUSTED_OPEN, "<\\/" + UNTRUSTED_OPEN[1:]))
