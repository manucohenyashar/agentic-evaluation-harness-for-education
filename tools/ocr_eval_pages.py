"""Render the OCR benchmark's declarative, synthetic pages as image-only PDFs."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, __version__ as pillow_version

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "tests/fixtures/ocr_prompt_eval/pages.json"
DPI = 300
SCALE = 2
SIZE = (1275, 1650)
INK = "#181c22"
PEN = "#17325a"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def page_specs() -> list[dict]:
    return json.loads(LABELS.read_text(encoding="utf-8"))


class Canvas:
    def __init__(self, spec: dict, fonts: dict[str, ImageFont.FreeTypeFont]):
        self.image = Image.new("RGB", self.coords(*SIZE), "#fefdf9")
        self.draw = ImageDraw.Draw(self.image)
        self.fonts = fonts
        self.rng = random.Random(spec["id"])
        if spec.get("lined"):
            for y in range(150, 1520, 75):
                self.line(65, y + 70, 1210, y + 70, fill="#e2e7ee", width=1)
            self.line(72, 95, 72, 1520, fill="#ebd6d6", width=1)

    @staticmethod
    def coords(*values: float) -> tuple[int, ...]:
        return tuple(round(value * SCALE) for value in values)

    def text(self, x: int, y: int, text: str, style: str) -> None:
        color = PEN if style.startswith("hand") else INK
        self.draw.text(self.coords(x, y), text, font=self.fonts[style], fill=color)

    def line(self, *points: float, fill: str = PEN, width: int = 3) -> None:
        self.draw.line(self.coords(*points), fill=fill, width=width * SCALE)

    def arrow(self, x0: int, y0: int, x1: int, y1: int) -> None:
        angle = math.atan2(y1 - y0, x1 - x0)
        self.line(x0, y0, x1, y1)
        for delta in (-0.48, 0.48):
            self.line(x1, y1, x1 - 19 * math.cos(angle + delta),
                      y1 - 19 * math.sin(angle + delta))

    def table(self, x: int, y: int, widths: list[int], row_height: int,
              rows: list[list[str]], style: str = "ruled") -> None:
        right = x + sum(widths)
        if style != "unruled":
            for i in range(len(rows) + 1):
                left = x + widths[0] if style == "merged" and i == 2 else x
                self.line(left, y + i * row_height, right, y + i * row_height, width=2)
            edge = x
            for width in [*widths, 0]:
                self.line(edge, y, edge, y + row_height * len(rows), width=2)
                edge += width
        for i, cells in enumerate(rows):
            if len(cells) != len(widths):
                raise ValueError("table row width does not match its headings")
            left = x
            for j, (cell, width) in enumerate(zip(cells, widths, strict=True)):
                offset = row_height // 2 if style == "merged" and i == 1 and j == 0 else 0
                font = "hand" if cell.startswith("~") else "text"
                self.text(left + 12, y + i * row_height + 13 + offset,
                          cell.removeprefix("~"), font)
                left += width

    def apply(self, operation: list) -> None:
        kind, *args = operation
        if kind in self.fonts:
            self.text(*args, kind)
        elif kind == "line":
            self.line(*args)
        elif kind == "arrow":
            self.arrow(*args)
        elif kind == "ellipse":
            self.draw.ellipse(self.coords(*args), outline=PEN, width=3 * SCALE)
        elif kind == "box":
            self.draw.rectangle(self.coords(*args), outline=PEN, width=3 * SCALE)
        elif kind == "table":
            self.table(*args)
        elif kind == "caret":
            x, y = args
            self.line(x, y, x + 7, y - 10, x + 14, y, width=2)
        elif kind == "obscure":
            x, y = args
            self.line(*(coord for i in range(15) for coord in
                        (x + 4 * i, y + self.rng.randrange(-12, 16))), width=4)
        else:
            raise ValueError(f"unknown drawing operation: {kind!r}")


def render(out: Path, font_dir: Path, *, regular: str, pen: str, pencil: str) -> None:
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"choose a new or empty output directory: {out}")
    choices = {"title": (regular, 38), "text": (regular, 27),
               "hand": (pen, 38), "hand2": (pencil, 34)}
    fonts = {role: ImageFont.truetype(str(font_dir / name), size * SCALE)
             for role, (name, size) in choices.items()}
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source_dpi": DPI, "pillow": pillow_version, "labels_sha256": digest(LABELS.read_bytes()),
        "fonts": {role: {"file": name, "sha256": digest((font_dir / name).read_bytes())}
                  for role, (name, _) in choices.items()},
        "pages": {},
    }
    stamp = datetime(2020, 1, 1, tzinfo=timezone.utc).timetuple()
    for spec in page_specs():
        name = spec["id"]
        canvas = Canvas(spec, fonts)
        for operation in spec["draw"]:
            canvas.apply(operation)
        image = canvas.image.rotate(spec.get("rotate", 0), expand=True)
        image.save(out / f"{name}.png", dpi=(DPI, DPI))
        image.save(out / f"{name}.pdf", resolution=DPI, quality=95,
                   creationDate=stamp, modDate=stamp, title=name)
        manifest["pages"][name] = {
            "png_sha256": digest((out / f"{name}.png").read_bytes()),
            "pdf_sha256": digest((out / f"{name}.pdf").read_bytes()),
            "pixels": list(image.size), "split": spec["split"], "role": spec["role"],
        }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Rendered {len(manifest['pages'])} labeled image-only PDFs and matching PNGs into {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new or empty directory")
    parser.add_argument("--font-dir", type=Path,
                        default=Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts")
    parser.add_argument("--regular", default="arial.ttf")
    parser.add_argument("--pen", default="segoepr.ttf")
    parser.add_argument("--pencil", default="comic.ttf")
    args = parser.parse_args()
    render(args.output, args.font_dir, regular=args.regular, pen=args.pen, pencil=args.pencil)


if __name__ == "__main__":
    main()
