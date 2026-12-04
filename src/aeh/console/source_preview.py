"""Selection-bound source previews and source pages (FR-CONSOLE-101, NFR-CONSOLE-12,
CT-CONSOLE-63, #1000).

The authoring preview answers each selected file with M-AUTHOR's typed `SourcePreview`
(`inspect_source`, CT-AUTHOR-29/30) beside the legacy summary, correlated by the
`selection_id` the request gave that file. A page picture is a separate read
(`POST /api/v1/authoring/preview/page`): the body carries the selection id, the original
bytes, the digest the preview reported and a one-based page, and `render_source_page`
draws that page only when the bytes still match the digest (CT-AUTHOR-32). Neither read
stages a copy, writes a row or log line with document content, calls a model or opens a
connection; both are POST reads because document bytes never travel in a URL
(`CT-CONSOLE-34`).

Three facts are reported separately, because they can disagree:

* `source_preview.disposition` — what the preview could read (`readable`,
  `needs_reading`, `refused`; FR-AUTHOR-39).
* `accepted` (legacy) — whether the draft's own intake takes the file. A scanned PDF is
  taken when the page reader is on (`HARNESS_AUTHOR_TRANSCRIBE`), so it is accepted; a
  Word file holding only pictures is refused by the draft's intake (FR-AUTHOR-28), so it is
  not, even though the preview calls it `needs_reading`.
* `eligible_for_drafting` — FR-CONSOLE-101's rule: the draft takes it and the preview did
  not refuse it.
"""

from __future__ import annotations

import base64
import binascii
import dataclasses
from pathlib import Path
from typing import Any

from aeh.author import (
    AuthoringSettings, ConfigurationError, RasterPage, SourcePreview, inspect_source,
    render_source_page)

from .settings import author_doc_max_bytes

#: The longest selection id a request may carry. It is the client's own correlation token
#: for one selected file, echoed back unchanged; it is never a file name or content.
SELECTION_ID_MAX_CHARS = 200

#: The page read's one required body, as its refusals name it.
PAGE_BODY_SHAPE = ('{"selection_id": ..., "content_base64": ..., "digest": ..., '
                   '"page": <1-based page>}')


def selection_id_of(entry: Any, *, required: bool = False) -> str | None:
    """The `selection_id` a request entry carries, validated; `None` when it carries none
    and none is required. A malformed id is the caller's mistake (a 400)."""
    raw = entry.get("selection_id") if isinstance(entry, dict) else None
    if raw is None:
        if required:
            raise ValueError(f"the page read takes {PAGE_BODY_SHAPE} in its body; "
                             "selection_id is missing")
        return None
    if not isinstance(raw, str) or not raw.strip() or len(raw) > SELECTION_ID_MAX_CHARS:
        raise ValueError(
            f"selection_id must be a non-empty string of at most {SELECTION_ID_MAX_CHARS} "
            "characters")
    return raw


def check_distinct(selection_ids: list[str | None]) -> None:
    """Two files under one selection id cannot be told apart, so the request is refused."""
    given = [sid for sid in selection_ids if sid is not None]
    if len(set(given)) != len(given):
        raise ValueError("two documents carry the same selection_id; each selected file "
                         "needs its own")


def source_preview_of(name: str, data: bytes) -> SourcePreview:
    """M-AUTHOR's typed preview of one file, its claimed type taken from the name's suffix.
    A preview limit set out of its domain is the caller's 400, naming the knob."""
    try:
        return inspect_source(data, Path(name).suffix)
    except ConfigurationError as error:
        raise ValueError(str(error)) from None


def plain(value: Any) -> Any:
    """A typed preview value as JSON-shaped data: dataclasses as objects, tuples as lists."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: plain(getattr(value, field.name))
                for field in dataclasses.fields(value)}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    return value


def transcription_on() -> bool:
    """Whether the draft reads pages that have no text layer (`HARNESS_AUTHOR_TRANSCRIBE`).
    A knob set to an illegal value refuses every draft, so it counts as off here."""
    try:
        return AuthoringSettings().effective().transcribe_enabled
    except ConfigurationError:
        return False


def scanned_document(name: str, preview: SourcePreview) -> dict[str, Any]:
    """The legacy summary of a PDF whose pages carry no text layer. The draft reads such
    pages with the page reader, so the file is accepted, with no text blocks and a warning
    per page; when the page reader is off the draft refuses it, and so does this. The
    extractor raises the same error for a PDF it cannot open at all (damaged, locked, not a
    PDF), which the draft refuses whatever the knob says — so only a source the preview
    found sound counts as a scan: `needs_reading`, or `readable` with pages whose text is
    too thin for the draft to use without the page reader."""
    if preview.disposition == "refused":
        return {
            "name": name,
            "accepted": False,
            "refusal": {
                "detail": preview.reason or "The pages of this file could not be read.",
                "next_action": preview.next_step
                or "Check the file opens on your computer, then upload it again.",
            },
        }
    if not transcription_on():
        return {
            "name": name,
            "accepted": False,
            "refusal": {
                "detail": "The pages of this file have no text we can read directly, and "
                          "the page reader is turned off here.",
                "next_action": "Save the test straight from your document as a PDF, and "
                               "choose that file instead.",
            },
        }
    page_count = preview.page_count or 0
    return {
        "name": name,
        "accepted": True,
        "pages": page_count,
        "blocks": [],
        "stats": {"page_count": page_count, "block_count": 0, "word_count": 0,
                  "table_count": 0, "image_count": 0},
        "warnings": [
            {"code": "page_not_read",
             "message": f"Page {page.page} has "
                        f"{'very little' if page.has_text else 'no'} machine-readable "
                        "text; the page reader will be used for it when the draft is made."}
            for page in preview.pages
        ],
    }


def with_source_preview(answer: dict[str, Any], preview: SourcePreview | None,
                        selection_id: str | None) -> dict[str, Any]:
    """The legacy answer with the selection id, the typed preview and FR-CONSOLE-101's
    eligibility beside it. A file that never reached the preview (no name, no content,
    undecodable) has no typed preview and is not eligible."""
    answer["selection_id"] = selection_id
    answer["source_preview"] = plain(preview) if preview is not None else None
    answer["eligible_for_drafting"] = bool(
        answer.get("accepted") and preview is not None and preview.disposition != "refused")
    return answer


def dispositions(answers: list[dict[str, Any]]) -> dict[str, int]:
    """How many files the preview found readable, needing the page reader, or refused."""
    counts = {"readable": 0, "needs_reading": 0, "refused": 0}
    for answer in answers:
        preview = answer.get("source_preview")
        counts[preview["disposition"] if preview else "refused"] += 1
    return counts


def with_verbatim_sources(shown: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    """`shown` (the preview after the teacher-text boundary) with document content put
    back as the file holds it: the boundary tidies system wording, never the teacher's own
    text (§4.8.7). The file name, the legacy blocks and the typed blocks and digest are
    content; reasons, next steps and warnings stay system wording."""
    for shown_doc, raw_doc in zip(shown.get("documents") or [], raw.get("documents") or []):
        for key in ("name", "blocks"):
            if key in raw_doc:
                shown_doc[key] = raw_doc[key]
        raw_preview, shown_preview = raw_doc.get("source_preview"), shown_doc.get(
            "source_preview")
        if raw_preview and shown_preview:
            shown_preview["blocks"] = raw_preview["blocks"]
            shown_preview["digest"] = raw_preview["digest"]
    return shown


def with_verbatim_page(shown: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    """`shown` with the page's digest and picture put back exactly as drawn."""
    shown_page, raw_page = shown.get("raster_page"), raw.get("raster_page")
    if shown_page and raw_page:
        for key in ("digest", "image_base64"):
            shown_page[key] = raw_page[key]
    return shown


def _raster(page: RasterPage) -> dict[str, Any]:
    """A `RasterPage` as JSON: the picture as base64 in `image_base64`, set exactly when
    `error` is null."""
    fields = plain(dataclasses.replace(page, image=None))
    del fields["image"]
    fields["image_base64"] = (base64.b64encode(page.image).decode("ascii")
                              if page.image is not None else None)
    return fields


def preview_page_read(console: Any, app: Any, body: Any) -> dict[str, Any]:
    """One page of one selected file as a picture, or the named reason there is none
    (FR-AUTHOR-37/38, CT-AUTHOR-32). The answer echoes the selection id, and its
    `raster_page.digest` is the digest of the bytes sent, so a reply can only ever be
    shown for the selection and source it was asked for. A malformed body is a 400; a
    page that cannot be drawn — a mismatched digest, a page out of range, a missing
    renderer, a limit — is a 200 carrying `error`, `reason` and `next_step`."""
    del console, app  # a pure read of the bytes in the body
    if not isinstance(body, dict):
        raise ValueError(f"the page read takes {PAGE_BODY_SHAPE} in its body")
    selection_id = selection_id_of(body, required=True)
    for key in ("content_base64", "digest", "page"):
        if key not in body:
            raise ValueError(f"the page read takes {PAGE_BODY_SHAPE} in its body; "
                             f"{key} is missing")
    raw, digest = body["content_base64"], body["digest"]
    if not isinstance(digest, str) or not digest.strip():
        raise ValueError("digest must be the source digest the preview reported")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("content_base64 must carry the selected file's bytes")
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("content_base64 is not base64-encoded file content") from None
    author_doc_max_bytes()  # an out-of-domain size knob is a 400 naming it
    try:
        page = render_source_page(data, digest, body["page"])
    except ConfigurationError as error:
        raise ValueError(str(error)) from None
    return {"selection_id": selection_id, "raster_page": _raster(page)}


__all__ = [
    "PAGE_BODY_SHAPE",
    "SELECTION_ID_MAX_CHARS",
    "check_distinct",
    "dispositions",
    "plain",
    "preview_page_read",
    "scanned_document",
    "selection_id_of",
    "source_preview_of",
    "transcription_on",
    "with_source_preview",
    "with_verbatim_page",
    "with_verbatim_sources",
]
