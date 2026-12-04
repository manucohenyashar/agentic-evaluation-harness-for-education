"""TC-LIVE-AUTHOR-C-30 — `CT-AUTHOR-30`: the preview distinguishes `needs_reading` from
`refused` (TS-171, #969; test plan §4.8.1.4, fixture recipe D).

| Case | Clause | Kind | Consumer | Rung / priority |
|---|---|---|---|---|
| TC-LIVE-AUTHOR-C-30 | CT-AUTHOR-30 | error | `M-CONSOLE` | 2 / P1 |

The clause (FR-AUTHOR-39) separates two different kinds of "no text": a *sound* source with
no machine-readable text needs the page reader and is not a mistake, while a corrupt or
structurally bad source is refused with a reason and a next step. The red condition the
plan names is "no text equals bad upload" — the live defect §4.8.1 records, where the
console conflated a scan with a refusal.

What each assertion breaks if wrong:

* `needs_reading` (not `refused`) for a structurally valid image-only PDF; its page
  inventory says the page carries no text; its next step tells the teacher how the draft
  can still read it.
* `refused` for a truncated `%PDF` and for a zip that is not a Word document, each with a
  distinct reason code, a reason and a next step. A refusal carries no blocks and no page
  inventory: there is nothing authoritative to show.
* Neither disposition leaves a durable draft: the console's own preview read stages each
  file in a temporary directory, and nothing survives the answer.
"""

from __future__ import annotations

import tempfile

import pytest

from aeh.author import SourcePreview, inspect_source
from aeh.console.authoring_reads import authoring_preview_read
from tests.support.author_preview_documents import build_documents

pytestmark = [pytest.mark.contract]


def _scan(documents) -> SourcePreview:  # noqa: ANN001 - the fixture dataclass
    return inspect_source(documents.scanned_pdf, "pdf")


def _bad(documents) -> SourcePreview:  # noqa: ANN001 - the fixture dataclass
    return inspect_source(documents.corrupt_pdf, "pdf")


def test_tc_live_author_c30_a_valid_image_only_source_needs_reading_not_refusal():
    documents = build_documents()
    preview = _scan(documents)

    assert preview.disposition == "needs_reading", (
        "a structurally valid PDF whose only content is a picture is readable-with-the-"
        "page-reader, not corrupt")
    assert preview.reason_code == "no_text_layer"
    assert preview.page_count == 1
    assert [(page.page, page.has_text) for page in preview.pages] == [(1, False)]
    assert preview.reason and preview.next_step, (
        "the teacher is told why the pages read as pictures, and what happens next")
    assert preview.blocks == (), "no machine-readable text is no semantic block"
    assert preview.limit is None


def test_tc_live_author_c30_a_structurally_bad_source_is_refused_with_reason():
    documents = build_documents()
    preview = _bad(documents)

    assert preview.disposition == "refused", (
        "a truncated PDF must be refused, not treated like a scan")
    assert preview.reason_code == "corrupt"
    assert preview.reason and preview.next_step, (
        "a refusal names what is wrong and the next action; the teacher cannot act on a "
        "bare status")
    assert preview.blocks == () and preview.pages == () and preview.page_count is None
    assert preview.disposition != _scan(documents).disposition, (
        "'no text' and 'bad upload' are different answers")


def test_tc_live_author_c30_a_zip_that_is_not_word_is_refused_as_a_type_mismatch():
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("notes.txt", "not a word document")
    preview = inspect_source(buffer.getvalue(), "docx")

    assert preview.disposition == "refused"
    assert preview.reason_code == "type_mismatch", (
        "a zip with no Word document part is the wrong kind of file, not a corrupt one")
    assert preview.reason and preview.next_step
    assert preview.blocks == () and preview.pages == ()


def test_tc_live_author_c30_neither_answer_leaves_a_durable_draft(tmp_path, monkeypatch):
    from types import SimpleNamespace

    documents = build_documents()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    # The console's preview stages a file in the system temp directory; point that at a
    # directory the case can watch, so "writes nothing durable" is observable.
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))

    import base64

    response = authoring_preview_read(
        SimpleNamespace(data_dir=data_dir), None, {"documents": [
            {"name": "scan.pdf", "content_base64": base64.b64encode(
                documents.scanned_pdf).decode("ascii"), "selection_id": "scan"},
            {"name": "bad.pdf", "content_base64": base64.b64encode(
                documents.corrupt_pdf).decode("ascii"), "selection_id": "bad"},
        ]})

    answers = {answer["selection_id"]: answer for answer in response["documents"]}
    assert answers["scan"]["source_preview"]["disposition"] == "needs_reading"
    assert answers["bad"]["source_preview"]["disposition"] == "refused"

    assert list(scratch.iterdir()) == [], (
        "the preview stages each file only for the read and removes it; nothing may "
        "survive as a draft")
    after = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    assert after == before, (
        "a preview writes nothing durable — no draft, staged copy or row anywhere it can "
        f"reach; it added {sorted(set(after) - set(before))}")
    for answer in answers.values():
        assert "draft" not in answer, "a preview answer is not a draft"
