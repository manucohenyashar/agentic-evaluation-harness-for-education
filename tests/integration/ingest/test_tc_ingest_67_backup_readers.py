"""TC-INGEST-67: a paper the page reader fails on is read again by the next reader.

`FR-INGEST-48`. The store, blobs and gates are real; the page reader, sanitizer and rasterizer are
the scripted doubles of the transcription-resilience suite. Each model answers from its own
script, and every call is recorded with the model it went to.
"""

from __future__ import annotations

import json

import pytest

from aeh.conf import ModelRef
from aeh.ingest import Ingestor, PageReplacement, ResidencySlot
from aeh.prov import Completion, SamplingParams
from aeh.store import open_store
from tests.integration.ingest.test_ingest_transcription_resilience import (
    ScriptedRasterizer, ThroughSanitizer)

pytestmark = pytest.mark.integration

COHORT = "c-tc67"
READERS = [ModelRef(role="transcriber", provider="openrouter", build_id=f"openrouter/v/{name}@2026-12-18",
                    quantization=None) for name in ("first", "second", "third")]
FIRST, SECOND, THIRD = (reader.build_id for reader in READERS)


def region(words, conf=0.95, kind="transcribed_text", question="Q1", state=""):
    return (f"<!-- region: kind={kind} question_id={question} conf={conf}{state} -->\n{words}\n"
            "<!-- /region -->")


CLEAR = [region("The war began in 1861."), region("It ended in 1865.")]
UNSURE = [region("The war began in 1861."), region("It endcd in l8?5.", conf=0.3)]


class ByModel:
    """Answers each page from the asked model's script; a missing script is a dead model."""

    def __init__(self, scripts):
        self.scripts, self.calls = scripts, []

    def complete(self, prompt, model_ref, params):
        page = int(dict(prompt.fields)["page_no"])
        self.calls.append((model_ref.build_id, page))
        script = self.scripts.get(model_ref.build_id)
        if script is None:
            raise ConnectionError(f"{model_ref.build_id} is down")
        return Completion(text=script[(page - 1) % len(script)], tokens_in=1, tokens_out=1,
                          latency_ms=1, resolved_build=model_ref.build_id,
                          cached_prefix_tokens=0, cost=None)


@pytest.fixture
def paper(tmp_data_dir, monkeypatch):
    monkeypatch.setenv("HARNESS_INGEST_TRANSCRIPTION_ATTEMPTS", "2")
    store = open_store(tmp_data_dir)
    blob = store.blobs().put(b"%PDF two pages")
    plan = {b"%PDF two pages": [(1, b"one", 1000, 1400), (2, b"two", 1000, 1400)]}

    def read(scripts, backups=2, kind="submission"):
        provider = ByModel(scripts)
        ingestor = Ingestor(
            store.cohort(COHORT), store.blobs(), provider, READERS[0],
            SamplingParams(temperature=0.0), ScriptedRasterizer(plan),
            sanitizer=ThroughSanitizer(), residency=ResidencySlot.for_policy(("transcriber",)),
            backup_model_refs=READERS[1:1 + backups])
        detail: dict = {}
        document = ingestor.ingest_document([blob], kind=kind, order_hint=[blob],
                                            report_detail=detail)
        return provider, detail, row(document), ingestor

    def row(document):
        return dict(store.cohort(COHORT).query(
            "SELECT * FROM document WHERE document_id = :d", d=document)[0])

    read.store, read.row, read.blob = store, row, blob
    yield read
    store.close()


def test_tc_ingest_67_a_good_first_reading_asks_no_other_model(paper):
    provider, detail, row, _ = paper({FIRST: CLEAR})
    assert provider.calls == [(FIRST, 1), (FIRST, 2)]
    assert row["transcriber_ref"] == FIRST
    assert detail["page_readers"]["used"] == FIRST
    assert "page_readers" not in json.loads(row["source_blobs"])


@pytest.mark.parametrize("first, problem", [
    (None, "no_reading"),
    (["", CLEAR[1]], "no_text"),
    ([CLEAR[0], "<!-- region: kind=transcribed_text question_id=Q1 -->\nnever closed"],
     "broken_reply"),
    (UNSURE, "low_confidence"),
    ([CLEAR[0], region("a or b", kind="selection_mark", question="Q2", state=" selection_state=ambiguous")],
     "unclear_mark"),
    ([CLEAR[0], region("The free-body diagram is correct.", kind="described_graphic")],
     "judging_words"),
], ids=["down", "no-text", "broken-reply", "unsure", "unclear-tick", "judging-words"])
def test_tc_ingest_67_each_kind_of_failure_sends_the_whole_paper_on(paper, first, problem):
    provider, detail, row, _ = paper({FIRST: first, SECOND: CLEAR})
    # The second reader reads both pages, so the stored paper is one model's reading.
    assert [page for model, page in provider.calls if model == SECOND] == [1, 2]
    assert THIRD not in {model for model, _ in provider.calls}
    assert row["transcriber_ref"] == SECOND
    tried = detail["page_readers"]["tried"]
    assert [entry["model"] for entry in tried] == [FIRST, SECOND]
    assert problem in {entry["problem"] for entry in tried[0]["problems"]}, tried
    assert json.loads(row["source_blobs"])["page_readers"] == detail["page_readers"]


def test_tc_ingest_67_the_third_reader_is_asked_after_two_failures(paper):
    provider, detail, row, _ = paper({SECOND: UNSURE, THIRD: CLEAR})
    assert row["transcriber_ref"] == THIRD
    assert [entry["outcome"] for entry in detail["page_readers"]["tried"]] == [
        "failed", "unsure", "read"]


def test_tc_ingest_67_the_best_reading_is_kept_when_none_is_clean(paper):
    """The last reader is not better for being last: an unusable one never replaces an unsure
    one, and on a tie the earliest stays."""
    _, detail, row, _ = paper({FIRST: UNSURE, SECOND: ["", ""], THIRD: UNSURE})
    assert row["transcriber_ref"] == FIRST
    assert "l8?5" in row["markdown"]
    assert len(detail["page_readers"]["tried"]) == 3


def test_tc_ingest_67_no_reader_means_the_paper_is_parked_naming_all_three(paper):
    from aeh.ingest import IngestError

    with pytest.raises(IngestError) as refused:
        paper({})
    assert all(model in str(refused.value) for model in (FIRST, SECOND, THIRD))
    assert [strike["model"] for strike in refused.value.attempts] == [
        FIRST, FIRST, SECOND, SECOND, THIRD, THIRD]


def test_tc_ingest_67_without_backups_nothing_is_read_twice(paper):
    provider, detail, row, _ = paper({FIRST: UNSURE}, backups=0)
    assert provider.calls == [(FIRST, 1), (FIRST, 2)]
    assert row["transcriber_ref"] == FIRST and "page_readers" not in detail


def test_tc_ingest_67_a_corrected_page_falls_back_the_same_way(paper):
    provider, _, first, ingestor = paper({FIRST: CLEAR, SECOND: CLEAR})
    provider.scripts = {SECOND: CLEAR}
    rescan = paper.store.blobs().put(b"%PDF rescan")
    revised = paper.row(ingestor.revise_document(
        first["document_id"], [PageReplacement(page_no=2, blob_hash=rescan)]))
    assert revised["transcriber_ref"] == SECOND
    assert revised["parent_doc_id"] == first["document_id"]
    assert [entry["model"] for entry in json.loads(
        revised["source_blobs"])["page_readers"]["tried"]] == [FIRST, SECOND]


def test_tc_ingest_67_a_question_left_out_is_a_failed_reading():
    from aeh.ingest.page_readers import Reading, reading_problems

    reading = Reading(pages=((CLEAR[0], "h", 1),), kept=None)
    assert reading_problems(reading, ["Q1"]) == []
    assert reading_problems(reading, ["Q1", "Q2"]) == [
        {"question": "Q2", "problem": "missing_question"}]
