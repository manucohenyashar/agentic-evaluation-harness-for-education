"""The editable teacher-document OCR prompt (`TC-AUTHOR-51`...`TC-AUTHOR-54`).

Synthetic blank pages have no text layer, so they exercise the scanned-page path without a
PDF fixture. The rasterizer is stubbed; the loader, extraction flow and provider payload are
real. The cases pin the exact instruction, the extraction-wide snapshot and the fail-closed
selected-directory behavior.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from aeh.author.extraction import (
    AUTHOR_TRANSCRIBE_TEMPLATE_V,
    extract_documents,
)
from aeh.conf import ModelRef
from aeh.ocr_prompts import (
    AUTHORING_BASELINE_SHA256,
    OcrPromptError,
    load_authoring_prompt,
)
from aeh.prov import Completion


CASE = "TC-AUTHOR-51"


def _model() -> ModelRef:
    return ModelRef(role="transcriber", provider="local", build_id="vlm",
                    quantization="q4", served_as="served-model")


def _blank_pdf(path: Path, pages: int = 1) -> Path:
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    with path.open("wb") as stream:
        writer.write(stream)
    return path


def _prompt_file(directory: Path, instruction: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "ocr-authoring-prompt.md"
    path.write_text(
        "# Teacher-document OCR prompt\n\n## System prompt\n\n```text\n"
        + instruction
        + "\n```\n",
        encoding="utf-8",
    )
    return path


def _extract(path: Path, monkeypatch, call, *, prompt_dir: Path | None = None):
    if prompt_dir is not None:
        monkeypatch.setenv("HARNESS_GRADING_PROMPTS_DIR", str(prompt_dir))
    monkeypatch.setattr("aeh.author.extraction._rasterize",
                        lambda reader, page_no: b"page-png")
    return extract_documents(
        [path], transcriber=_model(), call=call, transcribe_enabled=True)


def test_tc_author_51_the_checkout_prompt_reaches_the_scan_request(
        monkeypatch, tmp_path):
    """The editable prompt text is sent for a scanned page; the baseline text keeps its
    historical authoring identity."""
    baseline = load_authoring_prompt()
    assert baseline.version == AUTHOR_TRANSCRIBE_TEMPLATE_V
    assert hashlib.sha256(baseline.instruction.encode("utf-8")).hexdigest() == (
        AUTHORING_BASELINE_SHA256)

    directory = tmp_path / "prompts"
    _prompt_file(directory, "A authoring instruction")
    payloads: list[dict] = []

    def call(payload, model_ref):
        payloads.append(dict(payload.fields))
        return Completion(text="scanned page text", tokens_in=1, tokens_out=1,
                          latency_ms=1, resolved_build=model_ref.build_id,
                          cached_prefix_tokens=0, cost=None)

    _extract(_blank_pdf(tmp_path / "one.pdf"), monkeypatch, call,
             prompt_dir=directory)
    assert payloads
    assert payloads[0]["instruction"] == "A authoring instruction"
    assert payloads[0]["prompt_template_version"] != AUTHOR_TRANSCRIBE_TEMPLATE_V


def test_tc_author_52_an_invalid_selected_prompt_fails_before_any_scan(
        monkeypatch, tmp_path):
    """A malformed selected authoring prompt is named and produces no provider call."""
    directory = tmp_path / "prompts"
    directory.mkdir()
    (directory / "ocr-authoring-prompt.md").write_text(
        "## System prompt\n\n```text\n\n```\n", encoding="utf-8")
    calls: list[object] = []
    with pytest.raises(OcrPromptError):
        _extract(_blank_pdf(tmp_path / "one.pdf"), monkeypatch,
                 lambda payload, model_ref: calls.append(payload), prompt_dir=directory)
    assert calls == []


def test_tc_author_53_an_edit_between_pages_cannot_split_an_extraction(
        monkeypatch, tmp_path):
    """The snapshot is taken at extraction start; a later extraction uses the edit."""
    directory = tmp_path / "prompts"
    _prompt_file(directory, "A authoring instruction")
    path = _blank_pdf(tmp_path / "two.pdf", pages=2)
    first_payloads: list[dict] = []

    def first_call(payload, model_ref):
        first_payloads.append(dict(payload.fields))
        if len(first_payloads) == 1:
            _prompt_file(directory, "B authoring instruction")
        return Completion(text=f"page {len(first_payloads)}", tokens_in=1,
                          tokens_out=1, latency_ms=1,
                          resolved_build=model_ref.build_id,
                          cached_prefix_tokens=0, cost=None)

    _extract(path, monkeypatch, first_call, prompt_dir=directory)
    assert [fields["instruction"] for fields in first_payloads] == [
        "A authoring instruction", "A authoring instruction"]
    assert {fields["prompt_template_version"] for fields in first_payloads} == {
        first_payloads[0]["prompt_template_version"]}

    second_payloads: list[dict] = []
    _extract(path, monkeypatch, lambda payload, model_ref: second_payloads.append(
        dict(payload.fields)) or Completion(
            text="later", tokens_in=1, tokens_out=1, latency_ms=1,
            resolved_build=model_ref.build_id, cached_prefix_tokens=0, cost=None),
        prompt_dir=directory)
    assert second_payloads[0]["instruction"] == "B authoring instruction"
    assert second_payloads[0]["prompt_template_version"] != first_payloads[0][
        "prompt_template_version"]


def test_tc_author_64_a_scan_the_page_reader_fails_on_goes_to_the_backups(monkeypatch, tmp_path):
    """FR-CONF-43 on teacher documents: the dead first reader and the second's empty reply are
    both failures, so the third reads the page, with the same request. With no backup the page
    stays missing, as before."""
    monkeypatch.setattr("aeh.author.extraction._rasterize", lambda reader, page_no: b"page-png")
    second, third = (ModelRef(role="transcriber", provider="local", build_id=name,
                              quantization="q4", served_as=name) for name in ("two", "three"))
    asked = []

    def call(payload, model):
        asked.append((model.build_id, payload))
        if model.build_id == "vlm":
            raise ConnectionError("down")
        return Completion(text="" if model.build_id == "two" else "Question 1", tokens_in=1,
                          tokens_out=1, latency_ms=1, resolved_build=model.build_id,
                          cached_prefix_tokens=0, cost=None)

    path = _blank_pdf(tmp_path / "scan.pdf")
    [document] = extract_documents([path], transcriber=_model(), call=call,
                                   transcribe_enabled=True, backups=(second, third))
    assert [build for build, _ in asked] == ["vlm", "two", "three"]
    assert len({payload for _, payload in asked}) == 1
    assert document.pages[0].text == "Question 1" and document.pages[0].failure is None

    [document] = extract_documents([path], transcriber=_model(), call=call,
                                   transcribe_enabled=True)
    assert document.pages[0].source == "missing" and "down" in document.pages[0].failure
