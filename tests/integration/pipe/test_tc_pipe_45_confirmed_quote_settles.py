"""TC-PIPE-45: a confident Jev decision confirmed by its judge settles when the judge's quote is real.

Owner observation (2026-12-08): "both the Jev and AI judge were confident but still the question
was marked for further review". The cause was FR-PIPE-28's hold-back. A Jev-final cell on a
citation-required criterion was held for review whenever the extractor found nothing, or Jev
marked no offered span relevant, even when the confirming judge quoted the answer and its quote
was byte-verified. The confirming judge's citations were dropped, and the extractor's signals
outranked the graders' verified quotations.

Now a confirmed decision carries the judge's verified quotes, and the hold-back asks only
whether the accepted verdict cites verified bytes. The control (`EmptyEvidenceWorld`: nobody
quotes anything) is still held, which is CT-PIPE-20's own arm.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.support.jev_final_pipe import EmptyEvidenceWorld, NO_CREDIT_CELL, cells, drive
from tests.support.pipe_world import CaptureProvider


class QuotedByJudgeWorld(EmptyEvidenceWorld):
    """The credit-band cell with no extracted evidence, whose judges still quote the answer: the
    spans the extractor would have returned are kept for the judge's reply only."""

    def _after_stage(self) -> None:
        key = (self.sid_of(1), self.cell[1])
        self.judge_spans_by_cell = {key: list(self.spans_by_cell[key])}
        self.spans_by_cell[key] = []


def _world(root: Path) -> QuotedByJudgeWorld:
    for sub in ("packages", "cohorts", "blobs"):
        (root / "data" / sub).mkdir(parents=True, exist_ok=True)
    (root / "recordings").mkdir(parents=True, exist_ok=True)
    return QuotedByJudgeWorld(root / "data", root / "recordings", engine=True, panel_size=1,
                              knob=True, agreeing=True)


@pytest.mark.integration
def test_tc_pipe_45_a_confirmed_decision_with_a_verified_judge_quote_is_final(
        tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.delenv("HARNESS_PROFILE", raising=False)
    real_verdict = CaptureProvider._verdict

    def verdict(self: Any, fields: dict, model_ref: Any) -> Any:
        sid, cid = self._cell(fields)
        quoted = getattr(self._world, "judge_spans_by_cell", {}).get((sid, cid))
        if not quoted:
            return real_verdict(self, fields, model_ref)
        from tests.support.pipe_world import verdict_completion

        band = self._world._judge_band(sid, cid, judge=model_ref.build_id)
        return verdict_completion(band, 0.9, build_id=model_ref.build_id, cited_spans=quoted)

    monkeypatch.setattr(CaptureProvider, "_verdict", verdict)
    # The merge runs on the question-scoped prompt versions only (the live `judge-prompt/7`),
    # where a quote can verify only inside the unit's answer. This world runs an unscoped test
    # template whose judge quotes the cell's own answer spans, so the merge is switched on here;
    # the hold-back itself runs unpatched.
    from aeh.judge.worker import ScoringWorker

    monkeypatch.setattr(ScoringWorker, "_merges_confirming_quotes", lambda self: True)
    world = _world(tmp_path / "quoted")
    try:
        result, _observed = drive(world)
        assert result.status == "complete", result.pause_reason
        seen = cells(world)[NO_CREDIT_CELL]
        assert seen["prescreen"] is not None and seen["prescreen"][0] == "accepted", (
            "the precondition failed: the decision was not accepted")
        band, points, state, routing, judge_count, _confidence, reason = seen["score"]
        assert float(points) > 0.0, "the precondition failed: the band awards no credit"
        assert (state, routing) == ("final", "auto"), (
            "a confident decision confirmed by a judge whose quote verified was held for "
            f"review (state={state!r}, routing={routing!r}, reason={reason!r})")
        assert int(judge_count) == 1, judge_count
    finally:
        world.store.close()
