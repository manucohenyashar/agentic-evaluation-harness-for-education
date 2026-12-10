"""The one-vote escalation trigger (owner decision 2026-12-09; FR-AGG-08).

A grading point with one counted verdict is provisional by construction: the live run showed
such a cell going straight to the teacher while three base judges sat unused. The predicate
reads only the aggregate's own state, route and vote count — never a judge's self-confidence.
"""

from __future__ import annotations

from types import SimpleNamespace

from aeh.pipeline.hooks import _needs_more_voices


def _score(**fields):
    base = {"state": "provisional_unreviewed", "routing": "provisional", "judge_count": 1,
            "points": 1.0}
    base.update(fields)
    return SimpleNamespace(**base)


def test_a_lone_counted_vote_is_not_yet_the_teachers_work() -> None:
    assert _needs_more_voices(_score()) is True


def test_a_settled_cell_needs_no_more_voices() -> None:
    assert _needs_more_voices(_score(state="final", routing="auto")) is False
    # A queued one-vote row is stored final but still waits for the teacher: another voice
    # can settle it, so it is a candidate.
    assert _needs_more_voices(_score(state="final", routing="queued")) is True


def test_a_panel_whose_failure_is_not_its_vote_count_is_left_alone() -> None:
    assert _needs_more_voices(_score(state="ungradeable_by_panel")) is False
    assert _needs_more_voices(_score(state="unresolved_selection")) is False
    # Wider rungs stay with the observable concern rule.
    assert _needs_more_voices(_score(judge_count=3)) is False
    assert _needs_more_voices(_score(judge_count=0)) is False
