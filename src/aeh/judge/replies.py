"""Verifying that every cited span of a judge reply is really in the document."""

from __future__ import annotations

import dataclasses
from typing import Any

from aeh.integ import answer_regions, clear_of_region_markup, relocate_span, verify_span
from aeh.prov import MalformedResponseError

from .errors import UnverifiableDocumentError
from .request import ScoringRequest
from .assembly import UNRESOLVED_QUESTION, _canonical_document_bytes, _pseudonymize


# --- the citation-grounding gate (FR-JUDGE-17's third defence; FR-INTEG-01 composed) --------------


def _verifies_as_pseudonymized(raw: bytes, span: Any, name: Any, ref: Any) -> bool:
    """Whether a cited span's text equals the document's bytes at its offsets with the student's
    roster name replaced by their pseudonym (#593). Assembly rewrites span text but keeps offsets,
    so judges cite the pseudonymized text at the stored offsets.

    Exact: the stored slice at those offsets, with THIS unit's name replaced by the ref, must
    equal the cited text byte for byte. With no name known (a request this worker did not
    assemble) nothing is accepted here, and the citation is `verify_span`'s alone."""
    if not (isinstance(name, str) and name and isinstance(ref, str) and ref):
        return False
    if isinstance(span, dict):
        start, end, text = span.get("start"), span.get("end"), span.get("text")
    else:
        start, end, text = (getattr(span, k, None) for k in ("start", "end", "text"))
    if not (isinstance(start, int) and isinstance(end, int) and isinstance(text, str)):
        return False
    if not 0 <= start <= end <= len(raw):
        return False
    try:
        stored = raw[start:end].decode("utf-8")
    except UnicodeDecodeError:
        return False
    return name in stored and _pseudonymize(stored, name, ref) == text


def _span_field(span: Any, key: str) -> Any:
    """One field of a span given as a mapping or as an object; None when it has none."""
    return span.get(key) if isinstance(span, dict) else getattr(span, key, None)


def _with_fields(span: Any, **fields: Any) -> Any:
    """A copy of the span with the given fields replaced, in the span's own form. Every other key
    (`region_kind` among them) is kept as it was."""
    if isinstance(span, dict):
        return {**span, **fields}
    if dataclasses.is_dataclass(span) and not isinstance(span, type):
        return dataclasses.replace(span, **fields)
    return {"start": _span_field(span, "start"), "end": _span_field(span, "end"),
            "text": _span_field(span, "text"), **fields}


def _offered_spans(request: Any) -> tuple:
    """Every extracted span this unit's request offered the judge: its own evidence and its
    dependency parents' (FR-JUDGE-41's "offered in that unit's request")."""
    offered = list(getattr(request, "evidence", ()) or ())
    for entry in getattr(request, "dependency_evidence", ()) or ():
        offered.extend(getattr(entry, "spans", ()) or ())
    return tuple(offered)


def _with_offered_text(span: Any, request: Any) -> Any:
    """FR-JUDGE-41: a citation with no `text` whose `(start, end)` equals an offered extracted
    span's offsets takes that span's text (as offered, so pseudonymized when assembly rewrote
    it). A text-less citation matching no offered span is returned as it is, and fails
    verification. A citation that carries text is returned as it is."""
    if isinstance(_span_field(span, "text"), str):
        return span
    start, end = _span_field(span, "start"), _span_field(span, "end")
    for offered in _offered_spans(request):
        text = _span_field(offered, "text")
        if (_span_field(offered, "start") == start and _span_field(offered, "end") == end
                and isinstance(text, str)):
            return _with_fields(span, text=text)
    return span


def _relocated(raw: bytes, span: Any, region: Any, name: Any, ref: Any) -> Any:
    """The citation re-anchored to the unique occurrence of its quoted words in the unit's region
    (FR-JUDGE-40 composing `relocate_span`, FR-INTEG-13), or None.

    The quote is tried as the document's own bytes first. A quote of pseudonymized evidence
    carries the ref where the document holds the roster name (#593), so with this unit's name
    known it is tried again with the name restored, and accepted only if the found bytes,
    pseudonymized, are exactly the quote."""
    found = relocate_span(raw, span, region)
    if found is not None:
        return _with_fields(span, start=found.start, end=found.end)
    text = _span_field(span, "text")
    if not (isinstance(name, str) and name and isinstance(ref, str) and ref
            and isinstance(text, str) and ref in text):
        return None
    found = relocate_span(raw, {"text": text.replace(ref, name)}, region)
    if found is None or _pseudonymize(found.text, name, ref) != text:
        return None
    return _with_fields(span, start=found.start, end=found.end)


#: `question_id` default for a caller that names no unit question: relocation searches the whole
#: document (FR-INTEG-13's `region=None`). The worker always names it.
_NO_QUESTION_GIVEN = None


def _refuse_unverified_citations(
    cited: tuple, request: ScoringRequest, store: Any, roster_name: Any = None, *,
    question_id: "str | None" = _NO_QUESTION_GIVEN,
    require_scope: bool = False,
    question_only: bool = False,
) -> "tuple[tuple, bool]":
    """Accept every cited span against the canonical document, or refuse the reply (FR-JUDGE-17,
    FR-JUDGE-40). Returns the spans to store and whether any was relocated (`reanchored`).

    Per span, in order:

    1. A span with no `text` whose offsets equal an offered extracted span's takes that
       span's text (FR-JUDGE-41).
    2. It is accepted as cited when its text is the document's own bytes at its offsets
       (M-INTEG's `verify_span`, the one implementation of that check, FR-INTEG-01) or the
       pseudonymized form of them (#593), and it includes no region-marker byte
       (`clear_of_region_markup`, FR-INTEG-14).
    3. Otherwise it is re-anchored to the unique occurrence of its quoted words within the
       unit's answer region (`relocate_span`, FR-INTEG-13, ADR-54/63) and stored at those
       offsets: the offsets never win over the words.
    4. Otherwise the reply is refused, exactly as before this change.

    The region: with `question_id` naming the unit's question, the answer text of the
    document's regions attributed to it (`answer_regions`; a quote found only in another
    question's answer is not evidence for this criterion, D7). An empty `question_id` (a
    criterion the package declares with no question) or none given (a caller outside the
    worker) searches the whole document; `UNRESOLVED_QUESTION` (the worker could not resolve
    the unit's question) relocates nothing.

    A reply that cites NOTHING passes vacuously: an uncited verdict is `FR-JUDGE-12`'s marked
    downgrade, not a verification failure. An unresolvable document (no store bound, no
    document row, a missing blob) refuses every citing reply, fail-closed, because an
    unverifiable citation is indistinguishable from a forged one. Every refusal is a
    `MalformedResponseError`, the strike the dispatch loop already knows: the reply is routed
    out (refused, re-requested, quarantined at budget exhaustion), never persisted.
    """
    if not cited:
        return (), False
    pinned = {"work_id": request.work_id} if question_only else {}
    raw = _canonical_document_bytes(store, request.submission.submission_id, **pinned)
    if raw is None:
        raise UnverifiableDocumentError(
            f"judge reply cites {len(cited)} span(s) but the canonical document for "
            f"submission {request.submission.submission_id!r} cannot be resolved to "
            f"bytes — an unverifiable citation is refused, not accepted as evidence "
            f"(FR-INTEG-01 fail-closed, FR-JUDGE-17)"
        )
    ref = request.submission.student_ref
    if question_only:
        from aeh.ingest.layout_text import REGION_OPEN

        # A plain (text-layer or synthetic) pinned answer has no question regions: the judge
        # read the whole document (judge assembly's same rule), so its citations are checked
        # against the whole document, not against an empty projection.
        question_only = REGION_OPEN.encode("utf-8") in raw
    if question_only:
        from aeh.ingest.layout_text import OcrLayoutError, project_ocr
        from aeh.integ import Span

        try:
            layout = project_ocr(raw.decode("utf-8"), question_id=question_id or "")
        except OcrLayoutError as error:
            raise MalformedResponseError("The pinned answer cannot be isolated for citation.") from error
        region: Any = tuple(Span(lo, hi, "") for lo, hi in layout.canonical_ranges())
    elif question_id == UNRESOLVED_QUESTION:
        region = ()  # the scope is unknown: nothing relocates (narrow, never widen)
    else:
        region = answer_regions(raw, question_id) if question_id else None
    accepted: list[Any] = []
    reanchored = False
    for index, span in enumerate(cited):
        span = _with_offered_text(span, request)
        if question_only:
            # The judge read the scoped, projected text. Map its quote back to the
            # canonical bytes it was rendered from before scope and byte checks.
            quote = _span_field(span, "text")
            if isinstance(quote, str) and quote:
                visible = layout.text.encode("utf-8")
                needle = quote.encode("utf-8")
                hits = []
                at = visible.find(needle)
                while at >= 0 and len(hits) < 2:
                    hits.append(at)
                    at = visible.find(needle, at + 1)
                if len(hits) == 1:
                    pair = layout.canonical_span(hits[0], hits[0] + len(needle))
                    if pair is not None:
                        span = _with_fields(
                            span, start=pair[0], end=pair[1],
                            text=raw[pair[0]:pair[1]].decode("utf-8", errors="replace"))
        if not (require_scope or question_only) or region is None:
            in_scope = True
        else:
            start, end = _span_field(span, "start"), _span_field(span, "end")
            in_scope = (any(area.start <= start < end <= area.end for area in region)
                        or (not question_only and any(all(_span_field(span, field) == _span_field(offered, field)
                                   for field in ("start", "end", "text"))
                               for offered in _offered_spans(request))))
        if (in_scope and (verify_span(raw, span) or _verifies_as_pseudonymized(raw, span, roster_name, ref))
                and clear_of_region_markup(raw, span)):
            accepted.append(span)
            continue
        relocated = _relocated(raw, span, region, roster_name, ref)
        if relocated is not None:
            accepted.append(relocated)
            reanchored = True
            continue
        raise MalformedResponseError(
            f"judge reply cites span {index} {span!r} which fails byte-exact "
            f"verification against the canonical document, and its quoted text has no "
            f"unique occurrence in the unit's answer region to re-anchor to (FR-INTEG-01, "
            f"FR-INTEG-13, FR-JUDGE-17: a forged citation fails span verification and the "
            f"reply is refused, never accepted)"
        )
    return tuple(accepted), reanchored


