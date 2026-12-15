"""The editable examination-page OCR prompt (`TC-INGEST-60`...`TC-INGEST-65`).

These cases pin the two dangerous boundaries of moving a prompt out of code: the selected
text is actually the text sent, and an edited prompt never masquerades under the old
identity. The fixtures are synthetic pages and temporary prompt directories; the provider
and rasterizer are the contract suite's scripted seams, with a real SQLite store.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from aeh.ocr_prompts import (
    INGEST_BASELINE_SHA256,
    OcrPromptError,
    load_ingest_prompt,
)
from aeh.ingest import PageReplacement, TRANSCRIPTION_PROMPT_VERSION
from aeh.prov import FixtureMissingError, PromptPayload, RecordedFixtureProvider, SamplingParams
from tests.contract.ingest._doubles import Contract, ScriptedProvider


pytestmark = pytest.mark.contract

CASE = "TC-INGEST-60"


class RecordingProvider(ScriptedProvider):
    """A scripted provider that also keeps every assembled payload."""

    def __init__(self, texts=None, *, fail_first: bool = False, on_call=None) -> None:
        super().__init__(texts)
        self.fields: list[dict] = []
        self.fail_first = fail_first
        self.on_call = on_call

    def complete(self, prompt: PromptPayload, model_ref, params):
        self.fields.append(dict(prompt.fields))
        if self.on_call is not None:
            self.on_call(len(self.fields))
        if self.fail_first and len(self.fields) == 1:
            raise RuntimeError("transport failed before the retry")
        return super().complete(prompt, model_ref, params)


def _prompt_file(directory: Path, instruction: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "ocr-grading-prompt.md"
    path.write_text(
        "# OCR page prompt\n\n## System prompt\n\n```text\n"
        + instruction
        + "\n```\n",
        encoding="utf-8",
    )
    return path


def test_tc_ingest_60_the_checkout_prompt_is_what_is_sent(monkeypatch, tmp_path):
    """The source checkout's editable prompt wins when no override is set; the request
    carries the edited text and the same page fields, without a rebuild."""
    checkout = tmp_path / "checkout"
    target = checkout / "docs" / "prompts"
    _prompt_file(target, "A instruction for the page reader")
    monkeypatch.setattr("aeh.ocr_prompts._checkout_directory",
                        lambda filename: target if (target / filename).is_file() else None)

    provider = RecordingProvider()
    world = Contract(tmp_path / "world", "prompt-edit", provider=provider)
    source = world.put(b"page source")
    world.script(source, {1: "transcribed body"})
    world.ingestor.ingest_document([source], kind="assessment",
                                   filenames={source: "scan.md"})
    assert provider.fields, f"{CASE}: no page request was made"
    assert provider.fields[0]["instruction"] == "A instruction for the page reader"
    assert provider.fields[0]["prompt_template_version"] != TRANSCRIPTION_PROMPT_VERSION
    world.close()


def test_tc_ingest_60b_the_baseline_prompt_keeps_its_version(monkeypatch):
    """With the checkout's original text, the historical identity and recording key stay
    unchanged."""
    monkeypatch.delenv("HARNESS_GRADING_PROMPTS_DIR", raising=False)
    prompt = load_ingest_prompt()
    assert prompt.version == TRANSCRIPTION_PROMPT_VERSION
    assert hashlib.sha256(prompt.instruction.encode("utf-8")).hexdigest() == (
        INGEST_BASELINE_SHA256)


@pytest.mark.parametrize("content", [
    "no fenced block here",
    "```text\nempty heading wins\n```",
    "## System prompt\n\n```text\n\n```",
    "## System prompt\n\n```json\n{}\n```",
    "## System prompt\n\n```text\none\n```\n\n## System prompt\n\n```text\ntwo\n```",
])
def test_tc_ingest_61_invalid_selected_files_fail_before_dispatch(
        content, monkeypatch, tmp_path):
    """Every malformed selected prompt is named and produces no page request."""
    directory = tmp_path / "prompts"
    directory.mkdir()
    (directory / "ocr-grading-prompt.md").write_text(content, encoding="utf-8")
    monkeypatch.setenv("HARNESS_GRADING_PROMPTS_DIR", str(directory))
    provider = RecordingProvider()
    world = Contract(tmp_path / "bad-prompt", "invalid", provider=provider)
    source = world.put(b"source")
    with pytest.raises(OcrPromptError):
        world.ingestor.ingest_document([source], kind="submission",
                                       filenames={source: "scan.md"})
    assert provider.fields == [], "a malformed selected prompt reached the provider"
    world.close()


def test_tc_ingest_62_an_edit_between_pages_cannot_split_one_document(
        monkeypatch, tmp_path):
    """The prompt is snapshotted at the operation's start: editing the file during page one
    leaves page two on the same instruction, while the next document uses the edit."""
    directory = tmp_path / "prompts"
    _prompt_file(directory, "A instruction")
    monkeypatch.setenv("HARNESS_GRADING_PROMPTS_DIR", str(directory))

    def edit_after_first(call_number: int) -> None:
        if call_number == 1:
            _prompt_file(directory, "B instruction")

    provider = RecordingProvider({}, on_call=edit_after_first)
    world = Contract(tmp_path / "snapshot", "snapshot", provider=provider)
    source = world.put(b"two page source")
    world.rasterizer.plan[b"two page source"] = [
        (1, b"first-page", 1000, 1400), (2, b"second-page", 1000, 1400)]
    world.script(source, {1: "first page body", 2: "second page body"})
    world.ingestor.ingest_document([source], kind="assessment",
                                   filenames={source: "scan.md"})
    first_doc = [row for row in world.documents()][0]
    assert len(provider.fields) == 2
    assert {field["instruction"] for field in provider.fields} == {"A instruction"}
    assert first_doc["prompt_template_version"] != TRANSCRIPTION_PROMPT_VERSION
    assert first_doc["prompt_template_version"] == provider.fields[0][
        "prompt_template_version"]

    second_source = world.put(b"second source")
    world.script(second_source, {1: "later page body"})
    world.ingestor.ingest_document([second_source], kind="assessment",
                                   filenames={second_source: "scan2.md"})
    assert provider.fields[-1]["instruction"] == "B instruction"
    assert provider.fields[-1]["prompt_template_version"] != first_doc[
        "prompt_template_version"]
    world.close()


def test_tc_ingest_63_a_revision_records_the_instruction_it_actually_used(
        monkeypatch, tmp_path):
    """A revision re-reads every page under the snapshot loaded for the revision; the saved
    row's identity is that snapshot's, not a stale parent identity."""
    directory = tmp_path / "prompts"
    _prompt_file(directory, "A instruction")
    monkeypatch.setenv("HARNESS_GRADING_PROMPTS_DIR", str(directory))
    provider = RecordingProvider()
    world = Contract(tmp_path / "revision", "revision", provider=provider)
    source = world.put(b"revision source")
    world.rasterizer.plan[b"revision source"] = [
        (1, b"first-page", 1000, 1400), (2, b"second-page", 1000, 1400)]
    world.script(source, {1: "first page body", 2: "second page body"})
    original = world.ingestor.ingest_document(
        [source], kind="assessment", filenames={source: "scan.md"})
    _prompt_file(directory, "B instruction")
    rescan = world.put(b"rescan")
    world.rasterizer.plan[b"rescan"] = [(1, b"rescan-page", 1000, 1400)]
    revised = world.ingestor.revise_document(
        original, [PageReplacement(blob_hash=rescan, page_no=1)])
    revision_requests = provider.fields[2:]
    assert len(revision_requests) == 2
    assert {field["instruction"] for field in revision_requests} == {"B instruction"}
    row = next(row for row in world.documents() if row["document_id"] == revised)
    assert row["prompt_template_version"] == revision_requests[0][
        "prompt_template_version"]
    world.close()


def test_tc_ingest_64_an_edited_instruction_misses_the_old_recording(
        monkeypatch, tmp_path):
    """The recorded provider keys on the assembled payload: changing one instruction
    character cannot replay the prior recording."""
    directory = tmp_path / "prompts"
    _prompt_file(directory, "A instruction")
    monkeypatch.setenv("HARNESS_GRADING_PROMPTS_DIR", str(directory))
    provider = RecordingProvider()
    world = Contract(tmp_path / "recordings", "recordings", provider=provider)
    source = world.put(b"recording source")
    world.script(source, {1: "body"})
    world.ingestor.ingest_document([source], kind="assessment",
                                   filenames={source: "scan.md"})
    fixture = RecordedFixtureProvider(tmp_path / "fixtures")
    model = world.model
    params = SamplingParams(temperature=0.0)
    record = PromptPayload(fields=tuple(provider.fields[0].items()))
    from aeh.prov import Completion
    fixture.record(record, model, params, Completion(
        text="recorded", tokens_in=1, tokens_out=1, latency_ms=1,
        resolved_build=model.build_id, cached_prefix_tokens=0, cost=None))
    assert fixture.complete(record, model, params).text == "recorded"
    _prompt_file(directory, "B instruction")
    changed = load_ingest_prompt()
    changed_request = PromptPayload(fields=tuple(
        (key, changed.instruction if key == "instruction" else value)
        for key, value in provider.fields[0].items()))
    with pytest.raises(FixtureMissingError):
        fixture.complete(changed_request, model, params)
    world.close()


def test_tc_ingest_65_a_retry_keeps_the_pinned_instruction(monkeypatch, tmp_path):
    """A retry after a transport failure uses the same snapshot even when the file changes
    between the failed attempt and the retry."""
    directory = tmp_path / "prompts"
    _prompt_file(directory, "A instruction")
    monkeypatch.setenv("HARNESS_GRADING_PROMPTS_DIR", str(directory))

    def edit_after_failure(call_number: int) -> None:
        if call_number == 1:
            _prompt_file(directory, "B instruction")

    provider = RecordingProvider({}, fail_first=True, on_call=edit_after_failure)
    world = Contract(tmp_path / "retry", "retry", provider=provider)
    source = world.put(b"retry source")
    world.script(source, {1: "body"})
    world.ingestor.ingest_document([source], kind="assessment",
                                   filenames={source: "scan.md"})
    assert [field["instruction"] for field in provider.fields] == [
        "A instruction", "A instruction"]
    row = world.documents()[0]
    assert row["prompt_template_version"] == provider.fields[1][
        "prompt_template_version"]
    world.close()
