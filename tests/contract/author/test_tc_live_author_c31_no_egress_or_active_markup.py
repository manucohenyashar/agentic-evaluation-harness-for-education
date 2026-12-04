"""TC-LIVE-AUTHOR-C-31 — `CT-AUTHOR-31`: preview and rendition issue no outbound request
and return no active markup (TS-171, #969; test plan §4.8.1.4, fixture recipe D).

| Case | Clause | Kind | Consumer | Rung / priority |
|---|---|---|---|---|
| TC-LIVE-AUTHOR-C-31 | CT-AUTHOR-31 | security | `M-CONSOLE` | 2 / P0 |

This is NFR-AUTHOR-08 checked at the provider. The D source contains a benign external
picture reference and a paragraph of literal markup. The oracle is not "the call returned":
the suite's autouse socket guard records every connection attempt, so zero attempts is a
positive assertion, and the external relationship must surface as a warning *about* the
picture rather than be resolved.

What each assertion breaks if wrong:

* A resolved remote resource: `network_guard.attempts` is non-empty (the guard both blocks
  and records, so a swallowed exception cannot hide the attempt).
* Active markup: every block is a typed `PreviewBlock`; the literal `<b>`/`<script>`
  paragraph comes back as the same plain string, and the JSON projection of the preview is
  plain data. A parser that returned HTML would not round-trip through `json.dumps` into
  the same string.
* A silently dropped reference: the preview must report `external_content_not_loaded` at
  the picture's block, so the teacher knows what was not shown.
"""

from __future__ import annotations

import json

import pytest

from aeh.author import RasterPage, inspect_source, render_source_page
from aeh.author.preview_types import PreviewBlock
from aeh.author.settings import DOCX_RENDERER_ENV
from tests.support.author_preview_documents import (
    EXTERNAL_TARGET,
    LITERAL_MARKUP,
    build_documents,
)

pytestmark = [pytest.mark.contract]


def test_tc_live_author_c31_external_reference_is_reported_and_never_fetched(
        network_guard, monkeypatch):
    # The rendition arm's outcome depends on a configured local Word renderer, which is a
    # deployment knob. Remove it so the case tests egress, not the machine's configuration.
    monkeypatch.delenv(DOCX_RENDERER_ENV, raising=False)
    documents = build_documents()
    preview = inspect_source(documents.docx_external, "docx")

    assert preview.disposition in ("readable", "refused"), (
        "a source with an external reference is either shown inertly or refused; it is "
        "never resolved")
    if preview.disposition == "refused":
        # Refusal is an allowed outcome; it must still be actionable rather than silent.
        assert preview.reason and preview.next_step
    else:
        warning_codes = [warning.code for warning in preview.warnings]
        assert "external_content_not_loaded" in warning_codes, (
            "the teacher must be told the picture was not loaded from outside the file")
        picture = next(block for block in preview.blocks if block.kind == "image_ref")
        external = next(warning for warning in preview.warnings
                        if warning.code == "external_content_not_loaded")
        assert external.block == picture.ordinal

    # A rendition of the same source must not reach out either. With no local renderer
    # configured the honest answer is the named unavailability — and still no request.
    rendered = render_source_page(documents.docx_external, preview.digest, 1)
    assert isinstance(rendered, RasterPage)
    assert rendered.error == "layout_unavailable"
    assert rendered.cause == "renderer_not_configured"
    assert rendered.image is None
    assert rendered.reason and rendered.next_step

    assert network_guard.attempts == [], (
        "the preview and the page rendition must make no outbound request, even when the "
        f"source names {EXTERNAL_TARGET!r}")


def test_tc_live_author_c31_markup_is_typed_inert_data(network_guard):
    documents = build_documents()
    preview = inspect_source(documents.docx, "docx")

    assert all(isinstance(block, PreviewBlock) for block in preview.blocks), (
        "blocks are typed data, never markup strings dressed as blocks")
    assert all(isinstance(block.text, str) for block in preview.blocks)
    assert all(not hasattr(block, "html") for block in preview.blocks), (
        "there is no field for active markup to travel in")
    assert LITERAL_MARKUP in [block.text for block in preview.blocks], (
        "literal markup is the teacher's own text: it comes back unchanged as text")

    # The console boundary consumes the preview as JSON-shaped plain data. The same literal
    # characters survive serialization; nothing is interpreted on the way.
    from aeh.console.source_preview import plain

    projected = plain(preview)
    assert isinstance(projected, dict)
    assert [block["text"] for block in projected["blocks"]].count(LITERAL_MARKUP) == 1
    replayed = json.loads(json.dumps(projected))
    assert replayed == projected
    assert [block["text"] for block in replayed["blocks"]].count(LITERAL_MARKUP) == 1

    assert network_guard.attempts == [], "inspecting markup makes no network request"
