"""The test plan's **D (documents)** recipe, built in code for the live-amendment
source-preview clause suite (§4.8.1.2, §4.8.1.4 — TS-171, #969).

The recipe is deliberately independent of the parser under test: the expected structure is
authored here, in the builders, not read back from `inspect_source`. The values come from
the plan, not from the implementation's current output:

* **DOCX** — a title (outline level 0), a paragraph with an in-paragraph line break, a
  level-2 heading, a top-level and a nested bullet, a two-row table with a vertically
  merged cell and an empty cell, an inline picture, an unsupported construct (an equation),
  and a literal-markup paragraph. `external=True` turns the inline picture into a picture
  stored behind an external relationship, which is the benign external reference CT-AUTHOR-31
  is about.
* **TXT** — `Résumé`, `A<TAB>B`, `  second`, a blank line, in UTF-8 and in a supported
  legacy encoding (Windows-1252).
* **PDF** — page 1 carries the text `PDF-ONE` and an upper-left black landmark; page 2 is
  image-only with the raster text `PDF-TWO` and a lower-right black landmark. A separate
  single-page image-only PDF is the valid `needs_reading` source, and a truncated `%PDF`
  file is the structurally bad one.

Only the standard library plus the project's own runtime dependencies (`pypdf`, `Pillow`)
are used, so the builders add nothing to `requirements-dev.txt`. Parsers are imported inside
the builders: collection of the suite stays cheap, and a machine without the runtime
libraries fails in the test that needs them rather than at import time.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

#: The TXT source exactly as §4.8.1.2's D recipe gives it.
TXT_UTF8 = "Résumé\nA\tB\n  second\n\nthird"

#: The same lead characters in a supported legacy encoding (Windows-1252); `é` is byte
#: 0xE9 there, which is not valid UTF-8 and so exercises the fallback decoder.
TXT_LEGACY = "Résumé\r\nlegacy line\r\n"

#: A structurally bad source: `%PDF` in the first bytes (so the intake's envelope passes it
#: as a PDF) and then bytes no PDF parser can read.
CORRUPT_PDF = b"%PDF-1.7\nnot really a pdf \x00\xff\n"

#: The literal markup paragraph. It must come back as data — the same characters, not an
#: element some consumer will render.
LITERAL_MARKUP = "Benign <b>markup</b> & <script>not code</script>"

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
_PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

#: The external target the preview must report and never fetch. The port is the discard
#: port, so an accidental connection attempt fails quickly instead of hanging.
EXTERNAL_TARGET = "http://127.0.0.1:9/never-loaded.png"

#: Where the inline picture's text starts in its paragraph, and where the equation sits.
PICTURE_PREFIX = "Picture: "
EQUATION_PREFIX = "Equation: "


def build_docx(*, external: bool = False) -> bytes:
    """The D DOCX package. `external` puts the inline picture behind an external
    relationship (`r:link`), with the target present in `document.xml.rels`."""
    blip = (f'<a:blip r:link="rId9"/>' if external
            else '<a:blip r:embed="rId5"/>')
    escaped_markup = (LITERAL_MARKUP.replace("&", "&amp;")
                      .replace("<", "&lt;").replace(">", "&gt;"))
    document = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="{_W}" xmlns:r="{_R}" xmlns:m="{_M}" xmlns:a="{_A}"
            xmlns:wp="{_WP}" xmlns:pic="{_PIC}">
<w:body>
<w:p><w:pPr><w:outlineLvl w:val="0"/></w:pPr><w:r><w:t>Title</w:t></w:r></w:p>
<w:p><w:r><w:t>first part</w:t><w:br/><w:t>second part</w:t></w:r></w:p>
<w:p><w:pPr><w:outlineLvl w:val="1"/></w:pPr><w:r><w:t>Level two heading</w:t></w:r></w:p>
<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>
  <w:r><w:t>top bullet</w:t></w:r></w:p>
<w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr></w:pPr>
  <w:r><w:t>nested bullet</w:t></w:r></w:p>
<w:tbl>
<w:tr><w:tc><w:tcPr><w:vMerge w:val="restart"/></w:tcPr>
  <w:p><w:r><w:t>A1</w:t></w:r></w:p></w:tc>
  <w:tc><w:p><w:r><w:t>B1</w:t></w:r></w:p></w:tc></w:tr>
<w:tr><w:tc><w:tcPr><w:vMerge w:val="continue"/></w:tcPr><w:p/></w:tc>
  <w:tc><w:p/></w:tc></w:tr>
</w:tbl>
<w:p><w:r><w:t>{PICTURE_PREFIX}</w:t></w:r>
  <w:r><w:drawing><wp:inline><a:graphic><a:graphicData>
    <pic:pic><pic:blipFill>{blip}</pic:blipFill></pic:pic>
  </a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>
<w:p><w:r><w:t>{EQUATION_PREFIX}</w:t></w:r>
  <m:oMath><m:r><m:t>x</m:t></m:r></m:oMath></w:p>
<w:p><w:r><w:t>{escaped_markup}</w:t></w:r></w:p>
<w:sectPr/></w:body></w:document>'''
    numbering = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering xmlns:w="{_W}"><w:abstractNum w:abstractNumId="0">
<w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/></w:lvl>
<w:lvl w:ilvl="1"><w:numFmt w:val="bullet"/></w:lvl>
</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>'''
    relationships = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{_REL_NS}">
<Relationship Id="rId5" Type="{_R}/image" Target="media/image1.png"/>
<Relationship Id="rId9" Type="{_R}/image" Target="{EXTERNAL_TARGET}"
              TargetMode="External"/>
</Relationships>'''
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?><Types xmlns='
            '"http://schemas.openxmlformats.org/package/2006/content-types"/>')
        archive.writestr("word/document.xml", document)
        archive.writestr("word/numbering.xml", numbering)
        archive.writestr("word/_rels/document.xml.rels", relationships)
        archive.writestr("word/media/image1.png", b"\x89PNG\r\n\x1a\n")
    return buffer.getvalue()


def build_pdf() -> bytes:
    """The two-page D PDF: text plus an upper-left landmark on page 1, an image with a
    lower-right landmark on page 2. The image page is written by Pillow, so it carries no
    text layer; the text page is a hand-built content stream, so it does."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
    })
    content = DecodedStreamObject()
    # upper-left black landmark, and the text the page inventory must find
    content.set_data(
        b"0 0 0 rg 40 740 60 20 re f BT /F1 14 Tf 72 700 Td (PDF-ONE) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)

    image_page = _image_only_pdf("PDF-TWO")
    writer.add_page(PdfReader(io.BytesIO(image_page)).pages[0])
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def build_scanned_pdf() -> bytes:
    """A structurally valid single-page PDF whose only content is a picture: no text layer,
    so the preview must say `needs_reading` rather than refuse it (FR-AUTHOR-39)."""
    return _image_only_pdf("")


def _image_only_pdf(text: str) -> bytes:
    from PIL import Image, ImageDraw

    image = Image.new("L", (300, 400), 255)
    draw = ImageDraw.Draw(image)
    if text:
        draw.text((20, 20), text, fill=0)
    # the lower-right landmark the rendition case reads back
    draw.rectangle([220, 340, 280, 370], fill=0)
    output = io.BytesIO()
    image.save(output, "PDF")
    return output.getvalue()


def build_txt(*, encoding: str = "utf-8") -> bytes:
    """The D TXT source in `encoding` (UTF-8 by default, `cp1252` for the legacy arm)."""
    source = TXT_UTF8 if encoding.lower().replace("-", "") == "utf8" else TXT_LEGACY
    return source.encode(encoding)


@dataclass(frozen=True)
class DDocuments:
    """Every D source the four clause cases need, as bytes."""

    docx: bytes
    docx_external: bytes
    txt: bytes
    txt_legacy: bytes
    pdf: bytes
    scanned_pdf: bytes
    corrupt_pdf: bytes

    def written(self, directory: Path) -> dict[str, Path]:
        """The sources on disk under `directory` — for cases whose oracle is about the
        original file (CT-AUTHOR-32's "never replaces the original bytes")."""
        paths = {
            "pdf": directory / "d-documents.pdf",
            "docx": directory / "d-documents.docx",
            "docx_external": directory / "d-external-reference.docx",
            "txt": directory / "d-documents.txt",
            "txt_legacy": directory / "d-legacy.txt",
            "scanned_pdf": directory / "d-scanned.pdf",
            "corrupt_pdf": directory / "d-corrupt.pdf",
        }
        values = {
            "pdf": self.pdf, "docx": self.docx, "docx_external": self.docx_external,
            "txt": self.txt, "txt_legacy": self.txt_legacy,
            "scanned_pdf": self.scanned_pdf, "corrupt_pdf": self.corrupt_pdf,
        }
        for key, path in paths.items():
            path.write_bytes(values[key])
        return paths


def build_documents() -> DDocuments:
    return DDocuments(
        docx=build_docx(),
        docx_external=build_docx(external=True),
        txt=build_txt(),
        txt_legacy=build_txt(encoding="cp1252"),
        pdf=build_pdf(),
        scanned_pdf=build_scanned_pdf(),
        corrupt_pdf=CORRUPT_PDF,
    )
