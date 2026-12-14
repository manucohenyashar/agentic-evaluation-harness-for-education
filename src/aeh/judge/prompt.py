"""Shared judge prompt shapes: the declared citation keys and the span renderers.

The prompt wording itself lives in `docs/prompts` and is assembled by `docs_prompts`
(`judge-prompt/7`). This module keeps only the shapes the parser and the `/7` renderer
share, so a reply and the renderer cannot drift apart.
"""

from __future__ import annotations

import dataclasses
from typing import Any

#: The judge reply's five fields, in the pinned order (`FR-JUDGE-09`). A reply whose
#: fields arrive in another order is refused — reordering is not a format variation,
#: it is a different contract.
REPLY_FIELDS: tuple[str, ...] = (
    "cited_spans",
    "evidence_assessment",
    "evidence_sufficient",
    "band",
    "self_confidence",
)


#: One cited span's fields, in order, with what each holds: the ONE definition of the citation
#: shape (FR-JUDGE-40/42, CT-JUDGE-31). The parser's accepted keys are derived from it
#: (`CITED_SPAN_KEYS`), so the two cannot drift apart again. They did once: `a56e74c` declared
#: `{start, end}` while the verifier needs the quoted words, and every citing live reply was
#: refused (SV-11). `text` is the quote that `relocate_span` re-anchors a mis-counted offset to
#: (ADR-54).
CITED_SPAN_FIELDS: tuple[tuple[str, str], ...] = (
    ("start", "<byte offset>"),
    ("end", "<byte offset>"),
    ("text", '"<the exact words quoted from the student\'s answer>"'),
)


#: The keys a reply's cited span may carry: the declared fields, plus `region_kind`, the
#: evidence-span schema's one extra key. Every recorded judge reply carries `region_kind` beside
#: the declared fields, so it is tolerated, never declared. `start` and `end` are required;
#: `text` may be absent only for offsets copied from an offered extracted span (FR-JUDGE-41).
CITED_SPAN_KEYS: frozenset[str] = frozenset(name for name, _ in CITED_SPAN_FIELDS) | {"region_kind"}


def _span_document(span: Any) -> dict:
    """One span as a JSON-ready mapping: a mapping is kept as it is, and an object from the
    extractor is converted with `dataclasses.asdict`."""
    if isinstance(span, dict):
        return span
    if dataclasses.is_dataclass(span) and not isinstance(span, type):
        return dataclasses.asdict(span)
    return {"span": str(span)}


def _offered_span(span: Any, layout: bool) -> dict:
    record = dict(_span_document(span))
    if layout:
        record.pop("region_kind", None)
        if isinstance(record.get("text"), str):
            from aeh.ingest.layout_text import clean_ocr_body

            record["text"] = clean_ocr_body(record["text"], framed=True)
    return record
