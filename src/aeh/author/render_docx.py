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
    r"^\s*(INCLUDE\w*|IMPORT|DDE\w*|LINK|DATABASE|RD|MACROBUTTON)\b",
    re.IGNORECASE | re.MULTILINE)
#: Parts that hold code, other programs' objects, or documents to be merged in.
_ACTIVE_PARTS = re.compile(
    r"vbaproject|vbadata|activex|embeddings/|afchunk|\.(ocx|exe|html?|mht|rtf)$",
    re.IGNORECASE)
#: What may be in the package without being XML that is read here.
_MEDIA_PARTS = re.compile(
    r"\.(png|jpe?g|jfif|gif|bmp|tiff?|emf|wmf|wdp|odttf|ttf)$|/$", re.IGNORECASE)
_MEDIA_RELATIONSHIPS = ("/image", "/font", "/hdphoto", "/thumbnail")
_LINK_ELEMENTS = ("hyperlink", "hlinkClick", "hlinkHover", "hlinkMouseOver")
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
    links: dict[str, set[str]] = {}
    trees: list[tuple[str, Node]] = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for entry in archive.infolist():
            budget.check_time()
            name = entry.filename
            if _ACTIVE_PARTS.search(name):
                raise LayoutUnavailable("active_content")
            if _MEDIA_PARTS.search(name):
                continue
            if not name.lower().endswith((".xml", ".rels")):
                raise LayoutUnavailable("active_content")
            tree = parse_part(_read(archive, entry, budget), budget)
            if name.lower().endswith(".rels"):
                owner = name.lower().removesuffix(".rels").replace("_rels/", "")
                links.setdefault(owner, set()).update(_link_ids(tree))
            else:
                trees.append((name.lower(), tree))
    for name, tree in trees:
        _refuse_active_part(tree, links.get(name, set()))


def _link_ids(rels: Node) -> set[str]:
    """The relationships that are links for a reader to click. Any other that leads outside,
    or that would have something read as part of the document unseen, is refused."""
    ids = set()
    for node in rels.children:
        kind, target = node.get("Type"), node.get("Target").lower()
        if node.get("TargetMode").lower() == "external":
            if not kind.endswith("/hyperlink"):
                raise LayoutUnavailable("active_content")
            ids.add(node.get("Id"))
        elif (kind.endswith("/officeDocument") and target.lstrip("/") != DOCUMENT_PART
              or not target.endswith(".xml") and not kind.endswith(
                  (*_MEDIA_RELATIONSHIPS, "/hyperlink"))):
            raise LayoutUnavailable("active_content")
    return ids


def _read(archive: zipfile.ZipFile, entry: zipfile.ZipInfo, budget: Budget) -> bytes:
    chunks = []
    with archive.open(entry) as stream:
        while chunk := stream.read(CHUNK_BYTES):
            budget.spend_bytes(len(chunk))
            chunks.append(chunk)
    return b"".join(chunks)


def _refuse_active_part(root: Node, links: set[str]) -> None:
    # A field code may be spread over several runs; a field character ends one.
    field_codes: list[str] = []
    pending = [root]
    while pending:
        node = pending.pop()
        local = node.tag.rpartition(":")[2]
        if local in ("instrText", "delInstrText"):
            field_codes.append(node.text)
        elif local == "fldSimple":
            field_codes.append(f"\n{node.get('w:instr')}\n")
        elif local == "fldChar":
            field_codes.append("\n")
        elif _reaches_outside(local, node, links):
            raise LayoutUnavailable("active_content")
        pending.extend(reversed(node.children))
    if _ACTIVE_FIELDS.search("".join(field_codes)):
        raise LayoutUnavailable("active_content")


def _reaches_outside(local: str, node: Node, links: set[str]) -> bool:
    if local in ("altChunk", "object", "OLEObject", "control"):
        return True
    if local in _LINK_ELEMENTS:
        return False
    return bool(node.get("src") or node.get("r:link")) or (
        bool(links) and any(value in links for value in node.attributes.values()))
