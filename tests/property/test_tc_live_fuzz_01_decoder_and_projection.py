"""`TC-LIVE-FUZZ-01` — properties over the source decoder and the journal projection.

Test plan §4.8.1.6 (`TC-LIVE-FUZZ-01`, `FR-AUTHOR-36/39`, `FR-CONSOLE-99/100`, rung 1–2, P1).
Issue #977 (TS-179).

**The properties, and why each would fail a wrong implementation.**

* **Decode round-trip.** For any bounded text, `inspect_source` either refuses it (no blocks)
  or its blocks join back to the exact decoded source. A decoder that normalizes line endings,
  drops a trailing blank line, or rewrites a character fails.
* **Literal work survives the transcript.** A text with no line break passes through
  `transcript_pages` unchanged, and a *recognized* region pair loses only its markers while
  its body survives byte for byte. A regex that rewrites arbitrary text, or that strips a
  body's own newlines, fails.
* **Only the grammar's markers are recognized.** A region header that is not `name=value`
  makes the projection return `None` (the caller shows the text untouched); it is never
  silently cleaned.
* **Structured JSON round-trips.** `pretty_json` decodes back to the same value, so the
  separate Jev request/reply JSON is the journal's object, not a summary.
* **Malformed input is never authoritative.** Arbitrary bytes claimed as any source type
  never raise and never return blocks/pages when refused, and the read writes nothing.

**At least 100 examples per run, failing seed reported.** Each property pins
`max_examples=100`; Hypothesis prints the falsifying example and its reproduction blob on a
failure, which is the plan's "report failing seed".

**Isolation (rung 1–2).** Pure functions and the real local parser; no model, no socket (the
socket guard asserts zero attempts across the malformed-input run).

**Not written ahead.** The decoder and the projection are on `main` (#1009/#1018), so the
case is expected green and carries no `writtenahead` marker.
"""

from __future__ import annotations

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aeh.author import inspect_source
from aeh.author.settings import SourceLimits
from aeh.console.call_display import pretty_json, transcript_pages

pytestmark = pytest.mark.property

CASE = "TC-LIVE-FUZZ-01"
EXAMPLES = 100


def _json_values() -> st.SearchStrategy:
    """A bounded JSON value: every scalar JSON can carry, nested a few levels deep."""
    scalars = (
        st.none() | st.booleans()
        | st.integers(min_value=-10**9, max_value=10**9)
        | st.floats(allow_nan=False, allow_infinity=False)
        | st.text(max_size=40)
    )
    return st.recursive(
        scalars,
        lambda children: (st.lists(children, max_size=5)
                          | st.dictionaries(st.text(max_size=20), children, max_size=5)),
        max_leaves=10)


@given(value=_json_values())
@settings(max_examples=EXAMPLES, deadline=None)
def test_tc_live_fuzz_01_pretty_json_round_trips(value):
    """`TC-LIVE-FUZZ-01` (P1): the separate pretty JSON decodes to the exact same value, so the
    logical request/reply is never summarized or truncated."""
    text = pretty_json(value)
    assert json.loads(text) == value, (
        f"{CASE}: pretty_json does not round-trip the value: {value!r} -> {text!r}")


@given(text=st.text(max_size=200))
@settings(max_examples=EXAMPLES, deadline=None)
def test_tc_live_fuzz_01_text_decode_preserves_every_character(text):
    """`TC-LIVE-FUZZ-01` (P1): a TXT preview either refuses the input with no blocks, or its
    blocks join back to the exact decoded source — Unicode, tabs, blank lines and all."""
    preview = inspect_source(text.encode("utf-8"), "txt", SourceLimits())
    assert preview.disposition in ("readable", "refused"), (
        f"{CASE}: a text file is readable or refused, not {preview.disposition!r}")
    if preview.disposition == "refused":
        assert preview.blocks == () and preview.pages == (), (
            f"{CASE}: a refused text file carries authoritative blocks/pages")
        return
    joined = "".join(block.text + block.break_after for block in preview.blocks)
    assert joined == text, (
        f"{CASE}: the decoded text is not the source text: {joined!r} != {text!r}")


@given(body=st.text(alphabet=st.characters(blacklist_characters="<>\r"), max_size=60))
@settings(max_examples=EXAMPLES, deadline=None)
def test_tc_live_fuzz_01_recognized_region_clears_only_its_markers(body):
    """`TC-LIVE-FUZZ-01` (P1): a recognized region pair loses its two markers and keeps its
    body exactly; text outside it is untouched."""
    text = ("before\n<!-- region: name=answer -->\n" + body
            + "\n<!-- /region -->\nafter")
    pages = transcript_pages(text)
    assert pages == ["before\n" + body + "\nafter"], (
        f"{CASE}: the recognized region did not keep its body byte for byte: {pages!r}")


@given(token=st.text(alphabet="abc_", min_size=1, max_size=12))
@settings(max_examples=EXAMPLES, deadline=None)
def test_tc_live_fuzz_01_unrecognized_region_is_shown_untouched(token):
    """`TC-LIVE-FUZZ-01` (P1): a header that is not `name=value` is not the grammar's, so the
    projection declines to clean it (`None`); no arbitrary text is rewritten."""
    text = "<!-- region: " + token + " -->body<!-- /region -->"
    assert transcript_pages(text) is None, (
        f"{CASE}: an unrecognized region header was cleaned anyway: {token!r}")


@pytest.mark.parametrize("kind", ["pdf", "docx", "txt", "doc", "xyz"])
@given(data=st.binary(max_size=300))
@settings(max_examples=EXAMPLES, deadline=None)
def test_tc_live_fuzz_01_malformed_input_is_never_authoritative(
        kind, data, tmp_path, monkeypatch, network_guard):
    """`TC-LIVE-FUZZ-01` (P1): arbitrary bytes never raise, never return blocks/pages when
    refused, write nothing, and make no connection."""
    monkeypatch.chdir(tmp_path)
    preview = inspect_source(data, kind, SourceLimits())
    assert preview.disposition in ("readable", "needs_reading", "refused"), (
        f"{CASE}: an out-of-vocabulary disposition {preview.disposition!r}")
    if preview.disposition == "refused":
        assert preview.blocks == () and preview.pages == () and preview.page_count is None, (
            f"{CASE}: a refused input returned authoritative content: "
            f"{preview.blocks!r}, {preview.pages!r}, {preview.page_count!r}")
    assert list(tmp_path.iterdir()) == [], (
        f"{CASE}: the read created a file: {[p.name for p in tmp_path.iterdir()]!r}")
    network_guard.assert_no_network()
