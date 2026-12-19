"""Setting a marking guide as a PDF a teacher can read at a glance (FR-CONSOLE-50, FR-AUTHOR-42).

`guide_pdf_bytes` takes the generated rubric's plain Markdown
(`aeh.author.rubric_generation.render_rubric_document`) and sets it: a title, a line across
the page before each question, the question as a heading with its type and marks, each part
under its own smaller heading, and the levels and conditions as a hanging list. It reads only
the markup that renderer writes: `#` to `####`, `---`, `- ` and plain lines.

Like `aeh.grade.pdf`, whose object layout this follows, it writes no volatile field (no date,
no producer, no file id): the same guide gives the same bytes on every machine.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PAGE_W, PAGE_H = 612, 792
LEFT, RIGHT, TOP, BOTTOM = 60, 552, 732, 64

#: Helvetica's advance widths for the characters from space to `~`, in thousandths of the
#: type size (the font's published metrics; every PDF reader carries the same font).
_WIDTHS = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
)
#: Wide enough for any accented letter or dash outside that range.
_OTHER_WIDTH = 1000
#: Helvetica-Bold runs a little wider than Helvetica; this bounds it for every letter pair
#: a heading is likely to hold.
_BOLD_FACTOR = 1.08


@dataclass(frozen=True)
class _Style:
    font: str          # F1 regular, F2 bold
    size: float
    lead: float        # one line's height
    before: float      # space above the first line
    grey: float = 0.0  # 0 black, 1 white
    indent: float = 0.0


_STYLES = {
    "title": _Style("F2", 18, 24, 0),
    "question": _Style("F2", 13.5, 18, 6),
    "part": _Style("F2", 10, 14, 8, 0.35),
    "criterion": _Style("F2", 11, 15, 6),
    "text": _Style("F1", 11, 15, 1),
    "bullet": _Style("F1", 11, 15, 2, 0.0, 14),
}
#: A heading never stands alone at a page's foot: it moves on unless this much follows.
_KEEP_WITH = 46
_RULE_SPACE = 16

_HEADINGS = (("#### ", "criterion"), ("### ", "part"), ("## ", "question"), ("# ", "title"))
#: "Answer key: B", "Levels (lowest first):", and a level's own name are set in bold. The
#: names are the rubric types' own (`aeh.author.rubric_types`), each with its short note.
_LEAD_IN = re.compile(
    r"\A((?:Answer key|Simple evidence|Evidence checklist|Points up to a maximum|Levels|"
    r"Separate skills|Teacher's own words)(?: \([^)]*\))?|Marks):")


def _width(text: str, style: _Style, *, bold: bool = False) -> float:
    total = sum(_WIDTHS[ord(c) - 32] if 32 <= ord(c) < 127 else _OTHER_WIDTH for c in text)
    factor = _BOLD_FACTOR if bold or style.font == "F2" else 1.0
    return total * style.size / 1000 * factor


def _wrap(text: str, style: _Style, room: float, bold_chars: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}" if current else word
        bold = not lines and bold_chars > 0
        if current and _width(trial, style, bold=bold) > room:
            lines.append(current)
            current = word
        else:
            current = trial
        while _width(current, style) > room:  # one word longer than the line
            cut = max(1, int(len(current) * room / _width(current, style)) - 1)
            lines.append(current[:cut])
            current = current[cut:]
    return [*lines, current] if current else lines


def _escape(text: str) -> str:
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


class _Setter:
    """Places the guide's lines down the page and starts a new page when one is full."""

    def __init__(self) -> None:
        self.pages: list[list[str]] = [[]]
        self.y = float(TOP)

    def _new_page(self) -> None:
        self.pages.append([])
        self.y = float(TOP)

    def rule(self, following: float) -> None:
        """A line across the page, moved to the next page with what it introduces; none is
        drawn at a page's head, where the page's own edge already separates."""
        if self.y - _RULE_SPACE - following < BOTTOM:
            self._new_page()
        if self.pages[-1]:
            self.y -= _RULE_SPACE
            self.pages[-1].append(
                f"q 0.75 w 0.6 G {LEFT} {self.y:.2f} m {RIGHT} {self.y:.2f} l S Q")
            self.y -= 6

    def put(self, name: str, text: str) -> None:
        style = _STYLES[name]
        lead_in = _LEAD_IN.match(text)
        bold_chars = lead_in.end() if lead_in and name == "text" else 0
        if name == "bullet" and ": " in text[:40]:
            bold_chars = text.index(": ") + 1
        lines = _wrap(text, style, RIGHT - LEFT - style.indent, bold_chars)
        heading = name not in ("text", "bullet")
        needed = style.before + style.lead * (len(lines) if heading else min(2, len(lines)))
        if self.y - needed - (_KEEP_WITH if heading else 0) < BOTTOM and self.pages[-1]:
            self._new_page()
        self.y -= style.before
        for index, line in enumerate(lines):
            if self.y - style.lead < BOTTOM:
                self._new_page()
            self.y -= style.lead
            if name == "bullet" and index == 0:
                self._show("F1", style, LEFT + 3, "\u2022")
            x = LEFT + style.indent
            if index == 0 and 0 < bold_chars <= len(line):
                self._show_lead(style, x, line[:bold_chars], line[bold_chars:])
            else:
                self._show(style.font, style, x, line)

    def _show(self, font: str, style: _Style, x: float, text: str) -> None:
        self.pages[-1].append(
            f"BT {style.grey:g} g /{font} {style.size:g} Tf {x:.2f} {self.y:.2f} Td "
            f"({_escape(text)}) Tj ET")

    def _show_lead(self, style: _Style, x: float, bold: str, rest: str) -> None:
        """The bold words, then the rest of the line in the same text object, so the reader
        itself advances past the bold run and no gap or overlap can appear."""
        self.pages[-1].append(
            f"BT {style.grey:g} g /F2 {style.size:g} Tf {x:.2f} {self.y:.2f} Td "
            f"({_escape(bold)}) Tj /F1 {style.size:g} Tf ({_escape(rest)}) Tj ET")


def _parse(guide: str) -> list[tuple[str, str]]:
    """The guide's lines as (kind, text); `rule` for a line across the page."""
    items: list[tuple[str, str]] = []
    for line in guide.splitlines():
        if not line.strip():
            continue
        if line.strip() == "---" and not line.startswith(" "):
            items.append(("rule", ""))
            continue
        for mark, name in _HEADINGS:
            if line.startswith(mark):
                items.append((name, line[len(mark):].strip()))
                break
        else:
            if line.startswith("- "):
                items.append(("bullet", line[2:].strip()))
            else:
                items.append(("text", line.strip()))
    return items


def guide_pdf_bytes(guide: str) -> bytes:
    """The marking guide's Markdown as deterministic PDF bytes."""
    setter = _Setter()
    for name, text in _parse(guide):
        if name == "rule":
            setter.rule(_STYLES["question"].lead + _KEEP_WITH)
        else:
            setter.put(name, text)
    return _assemble(setter.pages)


def _assemble(pages: list[list[str]]) -> bytes:
    """The PDF's objects: 1 the catalog, 2 the page tree, 3 and 4 the two fonts, then each
    page's content and the page itself."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>", b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
        b"/Encoding /WinAnsiEncoding >>",
    ]
    kids = []
    for number, page in enumerate(pages, start=1):
        footer = (f"BT 0.35 g /F1 9 Tf {LEFT} 36 Td (Page {number} of {len(pages)}) Tj ET")
        stream = "\n".join([*page, footer]).encode("cp1252", errors="replace")
        objects.append(b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
                       + stream + b"\nendstream")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {len(objects)} 0 R >>".encode("ascii"))
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode("ascii") + body + b"\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii")
    out += b"".join(f"{offset:010d} 00000 n \n".encode("ascii") for offset in offsets)
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{start}\n%%EOF\n").encode("ascii")
    return bytes(out)


__all__ = ["guide_pdf_bytes"]
