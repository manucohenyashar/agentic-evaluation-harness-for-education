"""`TC-AUTHOR-62` — a mixed question follows the mark split the paper states (FR-AUTHOR-06, FR-AUTHOR-07).

A teacher's choose-and-explain question states how its marks split ("1 mark for the choice,
3 for the explanation", "(2 + 4)"). The inventory step types the question `mixed` and reads
the choice's share as `key_points`. The draft gives the key line exactly that share and the
written part the rest. When the paper states no split, the choice counts 1 mark
(`key_share`'s default, as TC-AUTHOR-61 pins) and the draft names the optional `split <qid>`
gap. The rubric generator follows the same rule: a stated key share never takes the whole
question.

Four halves:
- the inventory parser: it accepts mixed and key_points, and refuses an impossible share;
- the rubric step: it validates the written part against the stated share;
- the assembled draft, planned through the real `plan_package`;
- the generator's composition check.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from aeh.author.inventory import parse_inventory
from aeh.author.rubric import key_share, parse_rubric, written_points
from aeh.author.rubric_generation import parse_rubric_generation
from aeh.author.service import _derive_keys
from aeh.author.spec import assemble, render_draft
from aeh.pipeline.packages import plan_package

OPTIONS = {"A": "metal", "B": "glass", "C": "polystyrene", "D": "thin plastic"}


def _bands(top: float) -> list[dict[str, Any]]:
    """A four-band ladder from 0 to `top`, worst first, every band described."""
    step = top / 3
    points = [0, round(step, 4), round(2 * step, 4), top]
    names = ("None", "Partial", "Clear", "Full")
    return [{"name": name, "points": value,
             "descriptor": f"the answer shows the {name.lower()} level of the skill"}
            for name, value in zip(names, points)]


def _mixed(qid: str, points: int, key_points: float | None) -> dict[str, Any]:
    return {"id": qid, "type": "mixed", "points": points, "key_points": key_points,
            "text": f"{qid}: which cup keeps a drink hot? Explain.", "options": dict(OPTIONS),
            "model_answer": "C. Trapped air is a poor conductor."}


def _inventory_reply(**question: Any) -> str:
    base: dict[str, Any] = {"id": "Q1", "type": "mixed", "points": 4, "key_points": 1,
                            "text": "Which cup keeps a drink hot? Explain.",
                            "options": dict(OPTIONS), "model_answer": None}
    base.update(question)
    return json.dumps({"package": "SCI8-HEAT-01", "questions": [base]})


# --- the inventory step reads the split ---------------------------------------------------------


@pytest.mark.parametrize("key_points", [1, 2, 1.5, None])
def test_tc_author_62_the_inventory_keeps_a_mixed_question_s_stated_split(
        key_points: float | None) -> None:
    value, complaints = parse_inventory(_inventory_reply(key_points=key_points))
    assert complaints == []
    [question] = value["questions"]
    assert question["type"] == "mixed"
    assert question["options"] == OPTIONS
    assert question["key_points"] == key_points


@pytest.mark.parametrize("key_points, needle", [
    (4, "leaves nothing for the written part"),
    (6, "leaves nothing for the written part"),
    (0, "positive number"),
    (-1, "positive number"),
    ("one", "positive number"),
    (True, "positive number"),
])
def test_tc_author_62_the_inventory_refuses_an_impossible_split(key_points: Any,
                                                                needle: str) -> None:
    value, complaints = parse_inventory(_inventory_reply(key_points=key_points))
    assert value == {}
    assert any(needle in complaint for complaint in complaints), complaints


def test_tc_author_62_a_mixed_question_without_options_is_repaired() -> None:
    value, complaints = parse_inventory(_inventory_reply(options=None))
    assert value == {}
    assert any('is "mixed" but lists no "options"' in c for c in complaints), complaints


@pytest.mark.parametrize("qtype, options", [("mcq", OPTIONS), ("open", None)])
def test_tc_author_62_only_a_mixed_question_carries_key_points(qtype: str,
                                                               options: Any) -> None:
    """An mcq or open question has no split: a stray key_points is ignored, and the
    question's block keeps its shape (so its rubric request is unchanged)."""
    value, complaints = parse_inventory(
        _inventory_reply(type=qtype, options=options, key_points=2))
    assert complaints == []
    [question] = value["questions"]
    assert "key_points" not in question


# --- the share every part reads -----------------------------------------------------------------


@pytest.mark.parametrize("points, key_points, choice, written", [
    (4, 1, 1.0, 3.0), (6, 2, 2.0, 4.0), (5, 1.5, 1.5, 3.5), (3, None, 1.0, 2.0)])
def test_tc_author_62_the_split_is_the_paper_s_or_one_mark(points: int,
                                                           key_points: float | None,
                                                           choice: float,
                                                           written: float) -> None:
    question = _mixed("Q1", points, key_points)
    assert key_share(question) == choice
    assert written_points(question) == written


# --- the rubric step sizes the written part to the stated share --------------------------------


def test_tc_author_62_the_step_accepts_a_written_part_sized_to_the_stated_share() -> None:
    question = _mixed("Q3", 6, 2)
    bands_reply = {"key": ["C"], "bands": _bands(4), "aspects": None, "criteria": None,
                   "derivation_description": None}
    value, complaints = parse_rubric(question, json.dumps(bands_reply))
    assert complaints == [] and value["key"] == ["C"]
    capped_reply = {**bands_reply, "bands": None, "aspects": [
        {"description": "gives a different reason the jacket keeps the hiker warm",
         "points": 1, "max_count": 4}]}
    value, complaints = parse_rubric(question, json.dumps(capped_reply))
    assert complaints == [] and value["aspects"]


@pytest.mark.parametrize("top", [5, 6])
def test_tc_author_62_the_step_refuses_a_written_part_that_ignores_the_split(top: int) -> None:
    """With key_points 2 of 6, a written part worth 5 (the one-mark default) or 6 (the whole
    question) is refused, and the complaint names the stated share."""
    reply = {"key": ["C"], "bands": _bands(top), "aspects": None, "criteria": None,
             "derivation_description": None}
    value, complaints = parse_rubric(_mixed("Q3", 6, 2), json.dumps(reply))
    assert value == {}
    assert any("written part's points 4" in c and "worth 2" in c for c in complaints), \
        complaints


def test_tc_author_62_a_stated_key_with_no_written_scheme_is_kept() -> None:
    """The key stands; the written part is left for the criterion placeholder."""
    reply = {"key": ["C"], "bands": None, "aspects": None, "criteria": None,
             "derivation_description": None}
    value, complaints = parse_rubric(_mixed("Q2", 4, 1), json.dumps(reply))
    assert complaints == []
    assert value["key"] == ["C"] and value["bands"] is None


# --- the drafted package ------------------------------------------------------------------------


def _draft(questions: list[dict[str, Any]], proposals: dict[str, dict[str, Any]],
           derived: dict[str, list[str]]):
    assembly = assemble("SCI8-HEAT-01", questions, proposals, {}, derived,
                        {"pass": 7, "not yet": 0})
    text = render_draft(assembly).replace('"<<PLACEHOLDER: approved_by>>"', '"Ms Teacher"')
    return assembly, tomllib.loads(text)


def test_tc_author_62_the_package_follows_the_paper_s_split(tmp_path: Path) -> None:
    questions = [_mixed("Q2", 4, 1), _mixed("Q3", 6, 2), _mixed("Q4", 3, None)]
    proposals = {
        "Q2": {"key": None, "bands": _bands(3)},
        "Q3": {"key": None, "aspects": [
            {"description": "gives a different reason the jacket keeps the hiker warm",
             "points": 1, "max_count": 4}]},
        "Q4": {"key": None, "aspects": [
            {"description": "says dark surfaces absorb more radiation", "points": 1},
            {"description": "says light surfaces reflect more of it", "points": 1}]},
    }
    derived = {"Q2": ["C"], "Q3": ["C"], "Q4": ["C"]}
    assembly, spec = _draft(questions, proposals, derived)

    keys = {c["question"]: c["points"] for c in spec["criterion"] if c["id"].endswith("_key")}
    assert keys == {"Q2": 1, "Q3": 2, "Q4": 1}
    assert all(isinstance(points, int) for points in keys.values())

    plan = plan_package(spec, tmp_path)
    maxima: dict[str, float] = {}
    for criterion in plan.criteria:
        if not criterion.get("component_of"):
            maxima[criterion["question"]] = (maxima.get(criterion["question"], 0.0)
                                             + float(criterion["max_points"]))
    assert maxima == {"Q2": 4.0, "Q3": 6.0, "Q4": 3.0}

    split_gaps = [gap for gap in assembly.gaps if gap.item_id.startswith("split ")]
    assert [gap.item_id for gap in split_gaps] == ["split Q4"]
    assert not split_gaps[0].in_draft, "an unstated split is a named omission, not a sentinel"
    assert "1 mark" in split_gaps[0].reason


def test_tc_author_62_an_unstated_key_keeps_the_stated_share(tmp_path: Path) -> None:
    """With no key in the documents the key line is a placeholder; it still carries the
    stated share, so once the teacher fills the letter the question scores out of its
    points (not 1 + the written part)."""
    question = _mixed("Q3", 6, 2)
    _assembly, spec = _draft([question], {"Q3": {"key": None, "bands": _bands(4)}}, {})
    [key_line] = [c for c in spec["criterion"] if c["id"] == "C_Q3_key"]
    assert "PLACEHOLDER" in str(key_line["key"])
    assert key_line["points"] == 2


def test_tc_author_62_the_answers_line_derives_a_mixed_question_s_key() -> None:
    questions = [{"id": "Q1", "type": "mcq", "options": {"A": "a", "B": "b"}},
                 _mixed("Q2", 4, 1)]
    assert _derive_keys("ANSWERS: 1-A, 2-C", questions) == {"Q1": ["A"], "Q2": ["C"]}


# --- the rubric generator -----------------------------------------------------------------------


def _generated(key_points: float | None, written_points_: float | None) -> str:
    return json.dumps({
        "package": "SCI8-HEAT-01", "grades": {"Pass": 50}, "gaps": [],
        "questions": [{
            "id": "Q1", "type": "mixed", "text": "Which cup keeps a drink hot? Explain.",
            "points": 4, "options": dict(OPTIONS),
            "expected_answer": "C. Trapped air is a poor conductor.",
            "rubrics": [
                {"type": "answer_key", "points": key_points, "key": ["C"]},
                {"type": "levels", "criterion": None, "points": written_points_,
                 "bands": [{"name": "None", "points": 0, "descriptor": "Names no reason."},
                           {"name": "Full", "points": written_points_,
                            "descriptor": "Links trapped air to slower heat loss."}]},
            ]}],
    })


@pytest.mark.parametrize("key_points, written", [(1, 3), (2, 2)])
def test_tc_author_62_the_generator_accepts_the_paper_s_split(key_points: int,
                                                              written: int) -> None:
    value, complaints = parse_rubric_generation(_generated(key_points, written))
    assert complaints == []
    assert value is not None


@pytest.mark.parametrize("key_points", [4, 5])
def test_tc_author_62_the_generator_refuses_a_key_that_takes_the_whole_question(
        key_points: int) -> None:
    value, complaints = parse_rubric_generation(_generated(key_points, 1))
    assert value is None
    assert any("leaving nothing for the written part" in c for c in complaints), complaints


def test_tc_author_62_the_generated_guide_states_the_split_authoring_reads() -> None:
    """A generated rubric reaches authoring as quoted text the inventory step reads again,
    so the guide states a mixed question's split in a teacher's words — or, unstated, the
    one-mark default authoring would apply."""
    from aeh.author.rubric_generation import render_rubric_document

    stated, _ = parse_rubric_generation(_generated(2, 2))
    assert "Marks: 2 marks for the choice, 2 marks for the written answer." in \
        render_rubric_document(stated)
    unstated, _ = parse_rubric_generation(_generated(None, 3))
    assert "the choice counts 1 mark" in render_rubric_document(unstated)
