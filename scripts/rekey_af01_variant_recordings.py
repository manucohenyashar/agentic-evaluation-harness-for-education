"""Re-key AF-01's second-wording recordings (`fixtures/F-AUTHOR/recordings-af01-variant/`).

TC-AUTHOR-29 / TC-AUTHOR-C29 draft AF-01 twice, once against the captured corpus and once
against this set, and assert every promise holds on both while the wording really differs
(question ids R1..R4, other band names, other band counts). The set is therefore SCRIPTED,
not captured: its replies are fixed text, chosen to differ. Every key hashes its prompt, so a
prompt bump leaves the set unreachable; this script re-keys it:

* the inventory reply is AF-01's captured one, replayed from `fixtures/F-AUTHOR/recordings/`,
  with every question id `Qn` renamed `Rn`;
* every other reply (rubric per question, grades) keeps the text the set already carries,
  matched by step and question id;
* the draft runs through the real `AuthoringService` on the corpus chain, and each request
  is recorded under the key the service actually asks for. Token counts are zero and cost
  is null: nothing was billed.

Run it after re-capturing the main corpus, from the repository root:

    python scripts/rekey_af01_variant_recordings.py

It replaces the set's files in place and prints the draft's outcome line.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import aeh.author as author  # noqa: E402
from aeh.prov.fixtures import RecordedFixtureProvider  # noqa: E402
from aeh.prov.records import Completion  # noqa: E402
from tests.support.author_vocabulary import (  # noqa: E402
    AF01_VARIANT_RECORDINGS, RECORDINGS, af, chain_from_config, make_service)


def _step(fields: dict) -> str:
    return fields["prompt_template_version"].split("/")[1]


def _existing_replies() -> dict[tuple[str, str], str]:
    """The set's current reply texts, by (step, question id)."""
    replies = {}
    for path in AF01_VARIANT_RECORDINGS.glob("sha256-*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        fields = dict(document["request"]["fields"])
        qid = json.loads(fields["question"])["id"] if "question" in fields else "-"
        replies[(_step(fields), qid)] = document["completion"]["text"]
    return replies


class _ScriptedVariant:
    """Answers each request with the variant's text and records it under its live key."""

    def __init__(self, replies: dict[tuple[str, str], str], recorder: RecordedFixtureProvider,
                 corpus: RecordedFixtureProvider) -> None:
        self._replies, self._recorder, self._corpus = replies, recorder, corpus

    def __getattr__(self, name):
        return getattr(self._recorder, name)

    def complete(self, prompt, model_ref, params):
        fields = dict(prompt.fields)
        step = _step(fields)
        if step == "inventory":
            captured = json.loads(self._corpus.complete(prompt, model_ref, params).text)
            for question in captured["questions"]:
                question["id"] = "R" + question["id"][1:]
            text = json.dumps(captured)
        else:
            qid = json.loads(fields["question"])["id"] if "question" in fields else "-"
            text = self._replies[(step, qid)]
        completion = Completion(text=text, tokens_in=0, tokens_out=0, latency_ms=0,
                                resolved_build=model_ref.build_id, cached_prefix_tokens=0,
                                cost=None)
        self._recorder.record(prompt, model_ref, params, completion)
        return completion


def main() -> int:
    replies = _existing_replies()
    with tempfile.TemporaryDirectory() as tmp:
        recorded = Path(tmp) / "rec"
        provider = _ScriptedVariant(replies, RecordedFixtureProvider(recorded),
                                    RecordedFixtureProvider(RECORDINGS))
        service = make_service(author, chain_from_config(), provider)
        result = service.draft(documents=sorted(af("AF-01").glob("*.pdf")),
                               output_dir=Path(tmp) / "out")
        for path in AF01_VARIANT_RECORDINGS.glob("sha256-*.json"):
            path.unlink()
        for path in recorded.glob("sha256-*.json"):
            shutil.copy(path, AF01_VARIANT_RECORDINGS / path.name)
    print(f"re-keyed {len(list(AF01_VARIANT_RECORDINGS.glob('sha256-*.json')))} recording(s); "
          f"draft: {result.resolved} resolved, {result.placeholders} placeholder(s), "
          f"{result.unresolved} unresolved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
