"""A Word document as a PDF, by the program the deployment configured (FR-AUTHOR-38). Runs in
the render worker only, inside the job the parent ends at the deadline.

The program sees one copy of the file in a scratch folder the parent creates and removes, and
an empty profile there. A document that could make it fetch or run something is refused first.
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import zipfile
from pathlib import Path

from .preview_budget import CHUNK_BYTES, Budget
from .preview_ooxml import DOCUMENT_PART, Node, open_package, parse_part
from .render_errors import LayoutUnavailable, RenderOverLimit

#: Fields that bring in content from outside the document, or start something.
_ACTIVE_FIELDS = re.compile(
    r"\b(INCLUDE\w*|IMPORT|DDE\w*|LINK|DATABASE|RD|MACROBUTTON)\b", re.IGNORECASE)
#: Parts that hold code, other programs' objects, or documents to be merged in.
_ACTIVE_PARTS = re.compile(
    r"vbaproject|vbadata|activex|embeddings/|afchunk|\.(ocx|exe|html?|mht|rtf)$",
    re.IGNORECASE)
_PROFILE_VARIABLES = (
    "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR",
    "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")


def convert_docx(data: bytes, scratch: Path, command: list[str], budget: Budget) -> bytes:
    """The document's fixed-layout copy as PDF bytes."""
    if DOCUMENT_PART not in open_package(data, budget):
        raise LayoutUnavailable("no_page_layout")
    _refuse_active_content(data, budget)
    profile = scratch / "profile"
    source, output = scratch / "source.docx", scratch / "output.pdf"
    # The worker's own environment is bare already; the profile folders are replaced.
    environment = {**os.environ, **dict.fromkeys(_PROFILE_VARIABLES, str(profile))}
    try:
        profile.mkdir()
        source.write_bytes(data)
        finished = subprocess.run(
            [*command, str(source), str(output)], cwd=scratch, env=environment,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
        if finished.returncode != 0 or output.is_symlink() or not output.is_file():
            raise LayoutUnavailable("renderer_failed")
        if output.stat().st_size > budget.limits.max_decompressed_bytes:
            raise RenderOverLimit("decompressed_bytes")
        return output.read_bytes()
    except OSError as error:
        raise LayoutUnavailable("renderer_failed") from error


def _refuse_active_content(data: bytes, budget: Budget) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for entry in archive.infolist():
            budget.check_time()
            name = entry.filename.lower()
            if _ACTIVE_PARTS.search(name):
                raise LayoutUnavailable("active_content")
            if name.endswith((".xml", ".rels", ".vml")):
                _refuse_active_part(parse_part(_read(archive, entry, budget), budget))


def _read(archive: zipfile.ZipFile, entry: zipfile.ZipInfo, budget: Budget) -> bytes:
    chunks = []
    with archive.open(entry) as stream:
        while chunk := stream.read(CHUNK_BYTES):
            budget.spend_bytes(len(chunk))
            chunks.append(chunk)
    return b"".join(chunks)


def _refuse_active_part(root: Node) -> None:
    # A field code may be spread over several runs; a field character ends one.
    field_codes: list[str] = []
    pending = [root]
    while pending:
        node = pending.pop()
        local = node.tag.rpartition(":")[2]
        if local in ("instrText", "delInstrText"):
            field_codes.append(node.text)
        elif local == "fldSimple":
            field_codes.append(f" {node.get('w:instr')} ")
        elif local == "fldChar":
            field_codes.append(" ")
        elif _reaches_outside(local, node):
            raise LayoutUnavailable("active_content")
        pending.extend(reversed(node.children))
    if _ACTIVE_FIELDS.search("".join(field_codes)):
        raise LayoutUnavailable("active_content")


def _reaches_outside(local: str, node: Node) -> bool:
    if local == "Relationship":
        # A hyperlink is only followed when somebody clicks it.
        return (node.get("TargetMode").lower() == "external"
                and not node.get("Type").endswith("/hyperlink"))
    return local in ("altChunk", "object", "OLEObject", "control") or (
        local in ("imagedata", "fill", "stroke") and bool(node.get("src")))
