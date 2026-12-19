"""TC-PROV-72: a recording moved over one a concurrent worker holds open (regression).

A defect fix with no prior TC coverage (CLAUDE.md's defect exception; row in `test-plan.md`).
`RecordedFixtureProvider.record` writes a recording whole and moves it into place with
`os.replace`. On Windows that move is refused (`PermissionError`) while another thread holds
the target open, which happens when two composed-pipeline workers record, or one records and
one replays, the same content-addressed request at once. The capture paused with "composition
fault: PermissionError" (TC-E2E-04, the corpus capture). The fix accepts an identical
recording already in place and retries the move a bounded number of times
(`HARNESS_FIXTURE_REPLACE_RETRIES`). The other half of the same race is a replay that opens
the file in the instant it is replaced (found by TC-E2E-09); the read retries the same way.
"""

from __future__ import annotations

import os

import pytest

from aeh.conf import ModelRef
from aeh.prov import Completion, PromptPayload, SamplingParams

REF = ModelRef(role="judge", provider="ollama",
               build_id="/models/llama-3.3-70b.gguf@sha256:aaaa", quantization="q4")
PARAMS = SamplingParams(temperature=0.0)
PROMPT = PromptPayload(fields=(("system", "Score one criterion."), ("submission", "An answer.")))
REPLY = Completion(text='{"band": "met"}', tokens_in=10, tokens_out=2, latency_ms=1,
                   resolved_build="llama@q4", cached_prefix_tokens=0, cost=None)


def _refusing(times: int):
    """`os.replace` refused `times` times with Windows' error, then the real move."""
    real = os.replace
    calls = {"n": 0}

    def replace(src, dst):
        calls["n"] += 1
        if calls["n"] <= times:
            raise PermissionError(5, "Access is denied", str(dst))
        return real(src, dst)

    return replace, calls


def test_tc_prov_72_an_identical_recording_in_place_completes_the_write(
        make_fixture_provider, monkeypatch, tmp_path):
    provider = make_fixture_provider(tmp_path / "rec")
    provider.record(PROMPT, REF, PARAMS, REPLY)  # the concurrent writer's identical recording
    replace, calls = _refusing(times=10 ** 6)  # the target stays held open
    monkeypatch.setattr(os, "replace", replace)
    provider.record(PROMPT, REF, PARAMS, REPLY)
    assert calls["n"] == 1, "an identical recording already in place needs no retry"
    monkeypatch.undo()
    assert provider.complete(PROMPT, REF, PARAMS) == REPLY
    assert not list((tmp_path / "rec").rglob("*.partial")), "the temp file was left behind"


def test_tc_prov_72_a_held_target_is_retried_then_written(
        make_fixture_provider, monkeypatch, tmp_path):
    provider = make_fixture_provider(tmp_path / "rec")
    replace, calls = _refusing(times=3)
    monkeypatch.setattr(os, "replace", replace)
    provider.record(PROMPT, REF, PARAMS, REPLY)
    monkeypatch.undo()
    assert calls["n"] == 4
    assert provider.complete(PROMPT, REF, PARAMS) == REPLY


def test_tc_prov_72_the_retry_bound_is_a_knob_and_exhaustion_raises(
        make_fixture_provider, monkeypatch, tmp_path):
    # Read once, when the provider is built (CT-PROV-04): set it first.
    monkeypatch.setenv("HARNESS_FIXTURE_REPLACE_RETRIES", "2")
    provider = make_fixture_provider(tmp_path / "rec")
    replace, calls = _refusing(times=10 ** 6)
    monkeypatch.setattr(os, "replace", replace)
    with pytest.raises(PermissionError):
        provider.record(PROMPT, REF, PARAMS, REPLY)
    assert calls["n"] == 3, "one attempt plus the two retries the knob allows"
    monkeypatch.undo()
    assert not list((tmp_path / "rec").rglob("*.partial")), "the temp file was left behind"


def test_tc_prov_72_a_replay_that_meets_the_replace_retries_the_read(
        make_fixture_provider, monkeypatch, tmp_path):
    from pathlib import Path

    monkeypatch.setenv("HARNESS_FIXTURE_REPLACE_RETRIES", "2")
    provider = make_fixture_provider(tmp_path / "rec")
    provider.record(PROMPT, REF, PARAMS, REPLY)
    real = Path.read_text
    refusals = {"left": 2, "seen": 0}

    def read_text(self, *args, **kwargs):
        if self.suffix == ".json" and self.is_relative_to(tmp_path / "rec"):
            refusals["seen"] += 1
            if refusals["left"]:
                refusals["left"] -= 1
                raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    assert provider.complete(PROMPT, REF, PARAMS) == REPLY
    assert refusals["seen"] == 3

    refusals.update(left=10 ** 6, seen=0)
    with pytest.raises(PermissionError):
        provider.complete(PROMPT, REF, PARAMS)
    assert refusals["seen"] == 3, "one attempt plus the two retries the knob allows"
