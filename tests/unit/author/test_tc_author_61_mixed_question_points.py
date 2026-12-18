"""`TC-AUTHOR-61` — a mixed question's maximum is its declared points (FR-AUTHOR-07, FR-AUTHOR-14).

A mixed question has a selected part (the answer-key line `C_<q>_key`) and a written part
(bands, two or three named criteria, or an evidence checklist). The key line is worth
`_KEY_LINE_POINTS`, the build's own default for a key with no stated points. The written part
takes the rest. A draft that gave the key line the whole question's points let a 4-mark
question score 7 (defect found during the rubric-forms work).

Two halves: the assembled draft, planned through the real `plan_package` (the question's
criterion maxima sum to its points), and the rubric step, which validates every written-part
shape against the same share the assembler renders.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from aeh.author.rubric import parse_rubric
from aeh.author.spec import assemble, render_draft
from aeh.pipeline.packages import plan_package


def _bands(top: float) -> list[dict[str, Any]]:
    """A four-band ladder from 0 to `top`, worst first, every band described."""
    step = top / 3
    points = [0, round(step, 4), round(2 * step, 4), top]
    names = ("None", "Partial", "Clear", "Full")
    return [{"name": name, "points": value,
             "descriptor": f"the answer shows the {name.lower()} level of the skill"}
            for name, value in zip(names, points)]


def _mixed(qid: str, points: int) -> dict[str, Any]:
    return {"id": qid, "type": "mixed", "points": points, "text": f"{qid}: yes or no? Why?",
            "options": {"A": "Yes", "B": "No"}, "model_answer": "Yes, because the text says so."}


def _proposal(**fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"key": ["A"], "bands": None, "aspects": None, "criteria": None,
                            "derivation_description": None}
    base.update(fields)
    return base


def _step_reply(**fields: Any) -> str:
    return json.dumps(_proposal(**fields))


#: One mixed question per written-part shape, each with a written part worth `points - 1`.
CASES: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "bands": (_mixed("Q1", 4), _proposal(bands=_bands(3))),
    "criteria": (_mixed("Q2", 5), _proposal(criteria=[
        {"name": "Reason", "bands": _bands(2)}, {"name": "Evidence", "bands": _bands(2)}])),
    "aspects stated": (_mixed("Q3", 3), _proposal(aspects=[
        {"description": "names the first reason", "points": 1},
        {"description": "names the second reason", "points": 1}])),
    "aspects unstated": (_mixed("Q4", 4), _proposal(aspects=[
        {"description": "names a reason", "points": None},
        {"description": "quotes the text", "points": None},
        {"description": "explains the quote", "points": None}])),
    "aspects capped": (_mixed("Q5", 4), _proposal(aspects=[
        {"description": "names a different reason", "points": 1, "max_count": 3}])),
}


def _planned_maxima(tmp_path: Path, questions: list[dict[str, Any]],
                    proposals: dict[str, dict[str, Any]],
                    derived: dict[str, list[str]] | None = None) -> dict[str, float]:
    """Assemble, render and plan the draft; each question's maximum is the sum of its
    top-level criterion maxima (a composite's aspects are already inside its points)."""
    assembly = assemble("MIXED-TEST", questions, proposals, {}, derived or {},
                        {"pass": 2, "fail": 0})
    text = render_draft(assembly).replace('"<<PLACEHOLDER: approved_by>>"', '"Ms Teacher"')
    plan = plan_package(tomllib.loads(text), tmp_path)
    maxima: dict[str, float] = {}
    for criterion in plan.criteria:
        if criterion.get("component_of"):
            continue
        maxima[criterion["question"]] = (maxima.get(criterion["question"], 0.0)
                                         + float(criterion["max_points"]))
    return maxima


@pytest.mark.parametrize("shape", list(CASES))
def test_tc_author_61_a_mixed_question_s_maximum_is_its_points(shape: str,
                                                               tmp_path: Path) -> None:
    question, proposal = CASES[shape]
    maxima = _planned_maxima(tmp_path, [question], {question["id"]: proposal})
    assert maxima == {question["id"]: float(question["points"])}


def test_tc_author_61_a_derived_key_on_a_mixed_question_is_worth_one(tmp_path: Path) -> None:
    question, proposal = CASES["bands"]
    maxima = _planned_maxima(tmp_path, [question], {question["id"]: {**proposal, "key": None}},
                             derived={question["id"]: ["A"]})
    assert maxima == {question["id"]: float(question["points"])}


def test_tc_author_61_an_mcq_key_line_still_carries_the_whole_question(tmp_path: Path) -> None:
    question = {"id": "Q9", "type": "mcq", "points": 2, "text": "Pick one.",
                "options": {"A": "a", "B": "b"}}
    maxima = _planned_maxima(tmp_path, [question], {"Q9": _proposal()})
    assert maxima == {"Q9": 2.0}


# --- the rubric step validates the written part against the same share --------------------------


def test_tc_author_61_the_step_accepts_a_written_part_worth_all_but_the_key() -> None:
    for question, proposal in CASES.values():
        reply = {k: v for k, v in proposal.items()}
        value, complaints = parse_rubric(question, json.dumps(reply))
        assert complaints == [], (question["id"], complaints)
        assert value != {}


@pytest.mark.parametrize("reply, needle", [
    (dict(key=["A"], bands=_bands(4)), "written part's points 3"),
    (dict(key=["A"], aspects=[{"description": "names a reason", "points": 2},
                              {"description": "quotes the text", "points": 2}]),
     "written part's points 3"),
])
def test_tc_author_61_the_step_refuses_a_written_part_worth_the_whole_question(
        reply: dict[str, Any], needle: str) -> None:
    value, complaints = parse_rubric(_mixed("Q1", 4), _step_reply(**reply))
    assert value == {}
    assert any(needle in c for c in complaints), complaints
