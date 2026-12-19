"""Simulated handwriting for the SCI8-PLANTS-01 and HIS8-CIVIL-WAR-01 answer sheets.

The page is a printed booklet (typed text: the assessment line, the field labels and the
questions) with the student's writing on it: the name and every answer are drawn in a
handwriting font (Windows' Ink Free, `C:/Windows/Fonts/Inkfree.ttf`) in blue ink, with a small
seeded wobble per word, rasterised at 200 dpi and placed on the page as images. So the text
layer carries only what was printed, and what the student wrote is ink, as on a scanned sheet.

What this is, honestly: SIMULATED handwriting. A font with jitter is far tidier than a real
12-year-old's hand: no crossings-out, no letters run together, no slant drift. It exercises
the image path (a written answer with no text layer under it), not the hard cases of real
handwriting. Real scans remain the test for those.

Needs Pillow (in `requirements-dev.txt`) and the Windows font; it refuses with the reason on a
machine without the font. Byte-for-byte reproducible on one machine: the wobble is seeded by
the sheet's stem, and zlib and the PDF writer are deterministic. A different Pillow or
FreeType build may anti-alias differently, so rebuild on Windows with the pinned dev
environment.
"""

from __future__ import annotations

import random
import zlib
from pathlib import Path

FONT_PATH = Path("C:/Windows/Fonts/Inkfree.ttf")
DPI = 200
PX_PER_PT = DPI / 72
INK = (28, 46, 150)

PAGE_W, PAGE_H = 612, 792
LEFT, TOP, BOTTOM = 54, 738, 60
HAND_PT = 15          # the writing's size, in points
HAND_LEAD = 20        # one written line's height, in points
PRINT_WRAP = 92       # characters per printed line at 10.5 pt


def _font(size_pt: float):
    from PIL import ImageFont

    if not FONT_PATH.exists():
        raise SystemExit(f"{FONT_PATH} is not here: the simulated handwriting needs Windows' "
                         "Ink Free font. Build the sample materials on Windows.")
    return ImageFont.truetype(str(FONT_PATH), round(size_pt * PX_PER_PT))


def _wrap_px(words: list[str], font, width_px: int) -> list[list[str]]:
    lines: list[list[str]] = [[]]
    for word in words:
        trial = " ".join(lines[-1] + [word])
        if lines[-1] and font.getlength(trial) > width_px:
            lines.append([word])
        else:
            lines[-1].append(word)
    return lines


def _paragraph_lines(text: str, font, width_px: int,
                     indent_px: int = 0) -> list[tuple[list[str], int]]:
    """`text` as written lines, each with how far its first word sits in from the margin:
    `indent_px` on a paragraph's first line, nothing on the others."""
    lines: list[tuple[list[str], int]] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not indent_px:
            lines += [(line, 0) for line in _wrap_px(words, font, width_px)]
            continue
        first = _wrap_px(words, font, width_px - indent_px)[0]
        lines.append((first, indent_px))
        if words[len(first):]:
            lines += [(line, 0) for line in _wrap_px(words[len(first):], font, width_px)]
    return lines


def hand_image(text: str, width_pt: float, seed: str) -> dict:
    """`text` written by hand into a box `width_pt` wide.

    Returns the ink as a coverage mask (`alpha`, one byte a pixel: how much ink covers it),
    the box's size in pixels, the number of written lines, and where the first line's
    baseline sits below the box's top, in points. The ink is a mask over a flat ink colour,
    so the writing lies on the printed page without blanking what is under it. Each word sits
    a little above or below the line and is spaced a little unevenly, which is what makes a
    font read as writing rather than type."""
    room = round(width_pt * PX_PER_PT) - round(12 * PX_PER_PT)
    return _ink(_paragraph_lines(text, _font(HAND_PT), room), width_pt, seed,
                HAND_PT, HAND_LEAD)


def _ink(lines: list[tuple[list[str], int]], width_pt: float, seed: str, size_pt: float,
         lead_pt: float) -> dict:
    """Written lines drawn as one image (`hand_image` says what it returns)."""
    from PIL import Image, ImageDraw

    rng = random.Random(seed)
    font = _font(size_pt)
    ascent, descent = font.getmetrics()
    width_px = round(width_pt * PX_PER_PT)
    lead_px = round(lead_pt * PX_PER_PT)
    pad = round(2 * PX_PER_PT)
    height_px = pad + ascent + lead_px * (len(lines) - 1) + descent + pad
    image = Image.new("L", (width_px, height_px), 0)
    draw = ImageDraw.Draw(image)
    space = font.getlength(" ")
    for row, (words, inset) in enumerate(lines):
        x = rng.uniform(2, 10) * PX_PER_PT / 3 + inset
        baseline = pad + ascent + row * lead_px
        for word in words:
            y = baseline + rng.uniform(-1.6, 1.6) * PX_PER_PT / 2
            draw.text((x, y), word, font=font, fill=255, anchor="ls")
            x += font.getlength(word) + space * rng.uniform(0.85, 1.35)
    return {"alpha": image.tobytes(), "w": width_px, "h": height_px, "lines": len(lines),
            "first_baseline_pt": (pad + ascent) / PX_PER_PT}


def _esc(text: str) -> bytes:
    text = text.encode("ascii", "replace").decode("ascii")
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)").encode("ascii")


def _wrap(text: str, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for word in words:
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines or [""]


class HandwrittenSheet:
    """A printed page flow with handwritten images placed on it, rendered as a PDF."""

    FONTS = {"n": ("F1", 10.5, 14), "b": ("F2", 10.5, 14), "h": ("F2", 14, 20),
             "m": ("F3", 10.5, 14)}

    def __init__(self, seed: str) -> None:
        self.seed = seed
        self.pages: list[list[tuple]] = [[]]
        self.y = TOP
        self._count = 0

    def _room(self, height: float) -> None:
        if self.y - height < BOTTOM:
            self.pages.append([])
            self.y = TOP

    def line(self, text: str = "", style: str = "n") -> None:
        lead = self.FONTS[style][2]
        self._room(lead)
        self.y -= lead
        if text:
            self.pages[-1].append(("text", style, LEFT, self.y, text))

    def para(self, text: str, style: str = "n") -> None:
        for chunk in _wrap(text, PRINT_WRAP):
            self.line(chunk, style)

    def blank(self, n: int = 1) -> None:
        for _ in range(n):
            self.line()

    def label_and_hand(self, label: str, written: str) -> None:
        """A printed field label with the student's writing after it on the same line."""
        lead = 22
        self._room(lead)
        self.y -= lead
        self.pages[-1].append(("text", "b", LEFT, self.y, label))
        if written:
            x = LEFT + 6.2 * len(label) + 8
            self._hand(written, x, self.y, PAGE_W - x - LEFT)

    def hand_block(self, written: str, indent: float = 14) -> None:
        """The student's answer, written below the printed question."""
        x = LEFT + indent
        ink = hand_image(written, PAGE_W - x - LEFT, f"{self.seed}:{self._count}")
        self._room(HAND_LEAD * ink["lines"] + 6)
        first = self.y - HAND_LEAD
        self._place(ink, x, first)
        self.y = first - HAND_LEAD * (ink["lines"] - 1) - 6

    def hand_essay(self, written: str, heading: list[str], size: float = 17,
                   lead: float = 24, indent: float = 8) -> None:
        """A long answer written on ruled lines, over as many pages as it takes. Each new page
        starts with the printed `heading`, as a school's answer booklet prints it."""
        x = LEFT + indent
        width = PAGE_W - x - LEFT
        room = round(width * PX_PER_PT) - round(12 * PX_PER_PT)
        lines = _paragraph_lines(written, _font(size), room, round(26 * PX_PER_PT))
        while lines:
            fits = int((self.y - BOTTOM) // lead)
            if fits < 2:
                self.pages.append([])
                self.y = TOP
                for line in heading:
                    self.line(line, "b")
                self.blank()
                continue
            for row in range(fits):
                self.pages[-1].append(("rule", self.y - lead * (row + 1) - 3))
            page, lines = lines[:fits], lines[fits:]
            ink = _ink(page, width, f"{self.seed}:{self._count}", size, lead)
            self._place(ink, x, self.y - lead)
            self.y -= lead * fits

    def mark_boxes(self, letters: str, chosen: list[str]) -> None:
        """A printed row of tick boxes, with the student's X written into the chosen ones."""
        row = "     " + "   ".join(f"[ ] {letter}" for letter in letters)
        self.line(row, "m")
        char = 0.6 * 10.5  # Courier's advance at 10.5 pt
        for index, letter in enumerate(letters):
            if letter in chosen:
                column = 5 + index * 8 + 1
                self._hand("X", LEFT + column * char - 1, self.y - 0.5, 16)

    def _hand(self, text: str, x: float, baseline: float, width: float) -> None:
        """`text` written with its first line's baseline at `baseline`."""
        self._place(hand_image(text, width, f"{self.seed}:{self._count}"), x, baseline)

    def _place(self, ink: dict, x: float, baseline: float) -> None:
        """Place `ink` so its first written line sits on `baseline` (points)."""
        self._count += 1
        bottom = baseline + ink["first_baseline_pt"] - ink["h"] / PX_PER_PT
        self.pages[-1].append(("image", ink["alpha"], ink["w"], ink["h"], x, bottom))

    def render(self) -> bytes:
        objs: dict[int, bytes] = {
            1: b"<< /Type /Catalog /Pages 2 0 R >>",
            3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
            5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
        }
        number = 6
        kids = []
        for page_index, page in enumerate(self.pages):
            body = bytearray()
            images: list[tuple[str, int]] = []
            for item in page:
                if item[0] == "text":
                    _kind, style, x, y, text = item
                    font, size, _lead = self.FONTS[style]
                    body += (f"BT /{font} {size} Tf {x:.2f} {y:.2f} Td (".encode("ascii")
                             + _esc(text) + b") Tj ET\n")
                elif item[0] == "rule":
                    body += (f"q 0.5 w 0.72 0.78 0.86 RG {LEFT} {item[1]:.2f} m "
                             f"{PAGE_W - LEFT} {item[1]:.2f} l S Q\n").encode("ascii")
                else:
                    _kind, alpha, w, h, x, y = item
                    mask = zlib.compress(alpha, 9)
                    objs[number] = (
                        f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
                        f"/ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /FlateDecode "
                        f"/Length {len(mask)} >>\nstream\n").encode("ascii") + mask + \
                        b"\nendstream"
                    colour = zlib.compress(bytes(INK) * (w * h), 9)
                    objs[number + 1] = (
                        f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
                        f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode "
                        f"/SMask {number} 0 R /Length {len(colour)} >>\nstream\n"
                    ).encode("ascii") + colour + b"\nendstream"
                    name = f"Im{len(images) + 1}"
                    images.append((name, number + 1))
                    number += 2
                    body += (f"q {w / PX_PER_PT:.2f} 0 0 {h / PX_PER_PT:.2f} {x:.2f} {y:.2f} "
                             f"cm /{name} Do Q\n").encode("ascii")
            footer = f"Page {page_index + 1} of {len(self.pages)}"
            body += f"BT /F1 8.5 Tf {PAGE_W // 2 - 24} 30 Td ({footer}) Tj ET\n".encode("ascii")
            content = bytes(body)
            content_no, page_no = number, number + 1
            number += 2
            objs[content_no] = (b"<< /Length " + str(len(content)).encode("ascii")
                                + b" >>\nstream\n" + content + b"\nendstream")
            xobjects = " ".join(f"/{name} {ref} 0 R" for name, ref in images)
            objs[page_no] = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                f"/Contents {content_no} 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R "
                f"/F3 5 0 R >> /XObject << {xobjects} >> >> >>").encode("ascii")
            kids.append(f"{page_no} 0 R")
        objs[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode(
            "ascii")
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: dict[int, int] = {}
        for key in sorted(objs):
            offsets[key] = len(out)
            out += f"{key} 0 obj\n".encode("ascii") + objs[key] + b"\nendobj\n"
        size = max(objs) + 1
        xref = len(out)
        out += f"xref\n0 {size}\n".encode("ascii") + b"0000000000 65535 f \n"
        for key in range(1, size):
            out += (f"{offsets[key]:010d} 00000 n \n".encode("ascii") if key in offsets
                    else b"0000000000 65535 f \n")
        out += (f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
                ).encode("ascii")
        return bytes(out)
