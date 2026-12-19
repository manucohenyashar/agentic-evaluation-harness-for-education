"""`TC-AUTHOR-65`, `TC-AUTHOR-66` — the seven rubric types, each with its own name
(FR-AUTHOR-43).

* **TC-AUTHOR-65.** Simple evidence, evidence checklist and points up to a maximum are three
  types: each reply shape is accepted only under its own type, and the marking guide names it.
* **TC-AUTHOR-66.** One set of names. The tutorial, the generation prompt and the marking guide
  use exactly the names of `RUBRIC_TYPE_NAMES`, the superseded names are gone, and the four
  sample tests together mark an open question with every type.
"""

from __future__ import annotations

import json
import tomllib
from typing import Any

import pytest

from aeh.author.rubric_generation import parse_rubric_generation, render_rubric_document
from aeh.author.rubric_types import (
    OPEN_RUBRIC_TYPES,
    RUBRIC_TYPE_NAMES,
    question_rubric_type,
)
from aeh.grade.guide_pdf import _LEAD_IN
from tests.support.source_tree import REPO_ROOT

CONFIG = REPO_ROOT / "docs" / "live-tests" / "config"
SPECS = sorted(CONFIG.glob("*-01.package.toml"))

BANDS = [{"name": "None", "points": 0, "descriptor": "Gives no reason."},
         {"name": "Full", "points": 2, "descriptor": "Gives a reason."}]

#: One valid two-mark rubric of each open type, as the model replies with it.
VALID: dict[str, list[dict[str, Any]]] = {
    "simple_evidence": [{"type": "simple_evidence", "points": 2,
                         "condition": "names carbon dioxide"}],
    "evidence_checklist": [{"type": "evidence_checklist", "points": 2, "aspects": [
        {"condition": "says that the plant cannot photosynthesise", "points": 1},
        {"condition": "says that the plant cannot make its food", "points": 1}]}],
    "points_up_to_maximum": [{"type": "points_up_to_maximum", "points": 2,
                              "condition": "names a force (accept: friction, drag, braking)",
                              "points_each": 1, "max_count": 2}],
    "levels": [{"type": "levels", "points": 2, "bands": BANDS}],
    "separate_skills": [
        {"type": "separate_skills", "criterion": name, "points": 1,
         "bands": [BANDS[0], {**BANDS[1], "points": 1}]} for name in ("Reason", "Evidence")],
    "teachers_own_words": [{"type": "teachers_own_words", "points": 2,
                            "derivation_description": "Full marks for a reason.",
                            "bands": BANDS}],
}


def _parse(rubrics: list[dict[str, Any]], **question: Any):
    base = {"id": "Q1", "type": "open", "text": "Explain why.", "points": 2, "options": None,
            "expected_answer": "Because.", "scheme_reason": None, "rubrics": rubrics}
    return parse_rubric_generation(json.dumps(
        {"package": "T-1", "questions": [{**base, **question}], "grades": None, "gaps": []}))


@pytest.mark.parametrize("kind", OPEN_RUBRIC_TYPES)
def test_tc_author_65_each_type_is_accepted_and_the_guide_names_it(kind: str) -> None:
    value, complaints = _parse(VALID[kind])
    assert complaints == [], complaints
    guide = render_rubric_document(value)
    heading = next(line for line in guide.splitlines()
                   if line.startswith(RUBRIC_TYPE_NAMES[kind]))
    assert _LEAD_IN.match(heading), f"the download would not set {heading!r} in bold"
    assert kind not in guide or "_" not in kind, "a software code reached the teacher"


@pytest.mark.parametrize("rubric, needle", [
    ({**VALID["simple_evidence"][0], "max_count": 2}, "simple evidence has no"),
    ({"type": "simple_evidence", "points": 2,
      "aspects": VALID["evidence_checklist"][0]["aspects"]}, "\"evidence_checklist\""),
    ({"type": "simple_evidence", "points": 1, "condition": "names a gas"}, "worth 2"),
    ({"type": "evidence_checklist", "points": 2,
      "aspects": [{"condition": "names a gas", "points": 2}]}, "\"simple_evidence\""),
    ({"type": "evidence_checklist", "points": 2, "aspects": [
        {"condition": "names a gas", "points": 1, "max_count": 2},
        {"condition": "names a use", "points": 1}]}, "\"points_up_to_maximum\""),
    ({"type": "points_up_to_maximum", "points": 2, "condition": "names a force",
      "points_each": 1}, "max_count"),
    ({"type": "simple_evidence", "points": 2, "condition": " "}, "no readable \"condition\""),
    ({"type": "checklist", "points": 2, "aspects": []}, "\"type\" is not one of"),
    ({"type": "levels_from_prose", "points": 2, "bands": BANDS}, "\"type\" is not one of"),
])
def test_tc_author_65_a_shape_under_another_type_s_name_is_refused(rubric, needle) -> None:
    value, complaints = _parse([rubric])
    assert value is None
    assert any(needle in complaint for complaint in complaints), complaints


def test_tc_author_65_unstated_marks_stay_open_for_the_teacher() -> None:
    for rubric in (
            {"type": "simple_evidence", "points": None, "condition": "names a gas"},
            {"type": "points_up_to_maximum", "points": None, "condition": "names a force",
             "points_each": None, "max_count": 2},
            {"type": "evidence_checklist", "points": None, "aspects": None}):
        value, complaints = _parse([rubric], points=None)
        assert complaints == [] and value is not None, complaints
        assert "stated" in render_rubric_document(value)


def test_tc_author_65_simple_evidence_takes_the_question_s_marks() -> None:
    value, complaints = _parse([{"type": "simple_evidence", "points": None,
                                 "condition": "names carbon dioxide"}])
    assert complaints == []
    assert "- Award 2 marks if the answer names carbon dioxide." in render_rubric_document(value)


def test_tc_author_65_the_drafting_copy_never_carries_the_model_s_reason() -> None:
    """The drafting steps quote a teacher's grading prose; the model's reason is not it."""
    reason = "The marks depend on how well the idea is explained."
    value, complaints = _parse(VALID["levels"], scheme_reason=reason)
    assert complaints == []
    assert reason in render_rubric_document(value)
    assert reason not in render_rubric_document(value, reasons=False)


def test_tc_author_65_a_condition_reads_on_as_one_sentence() -> None:
    def line(condition: str) -> str:
        value, _ = _parse([{"type": "simple_evidence", "points": 2, "condition": condition}])
        return next(x for x in render_rubric_document(value).splitlines()
                    if x.startswith("- Award"))

    assert line("Names the gas.") == "- Award 2 marks if the answer names the gas."
    unstated, _ = _parse([{"type": "simple_evidence", "condition": "names the gas"}],
                         points=None)
    assert "- The answer names the gas (marks not stated)." in render_rubric_document(unstated)
    assert line("Tomas climbs the steps") == "- Award 2 marks if Tomas climbs the steps."


def test_tc_author_66_no_two_names_start_alike() -> None:
    names = list(RUBRIC_TYPE_NAMES.values())
    assert len({name.split()[0].casefold() for name in names}) == len(names) == 7


def test_tc_author_66_the_tutorial_and_the_prompt_use_the_same_names() -> None:
    tutorial = (REPO_ROOT / "docs/tutorials/rubric-design-tutorial.md").read_text("utf-8")
    prompt = (REPO_ROOT / "docs/prompts/rubric-generation-prompt.md").read_text("utf-8")
    table = tutorial.split("### 2.1 ", 1)[1].split("#### ", 1)[0]
    listed = [line.split("**")[1] for line in table.splitlines() if line.startswith("| **")]
    assert listed == list(RUBRIC_TYPE_NAMES.values())
    for code, name in RUBRIC_TYPE_NAMES.items():
        assert f'- "{code}" ({name}):' in prompt, f"the prompt does not define {name}"
    for gone in ("from your prose", "levels_from_prose", '"checklist"', "**Checklist"):
        assert gone not in tutorial and gone not in prompt, f"the old name {gone!r} remains"


def _spec_types(path) -> set[str]:
    """The rubric type of each open question of a sample test, read from its spec."""
    spec = tomllib.loads(path.read_text(encoding="utf-8"))
    found = set()
    for question in spec["question"]:
        if question["type"] == "mcq":
            continue
        found.add(question_rubric_type([
            {"criterion_id": c["id"], "component_of": c.get("component_of"),
             "score_method": c.get("score_method"), "has_key": "key" in c,
             "descriptors": [b.get("descriptor", "") for b in c.get("bands", ())]}
            for c in spec["criterion"] if c["question"] == question["id"]]))
    return found


def test_tc_author_66_the_sample_tests_use_every_open_rubric_type() -> None:
    assert len(SPECS) == 4, SPECS
    used = {path.name: _spec_types(path) for path in SPECS}
    missing = {RUBRIC_TYPE_NAMES[code] for code in OPEN_RUBRIC_TYPES} - set().union(
        *used.values())
    assert not missing, f"no sample test marks an open question by {missing}: {used}"
    assert used["sci8-plants-01.package.toml"] == {
        "Simple evidence", "Evidence checklist", "Points up to a maximum", "Separate skills"}
    assert used["eng7-read-01.package.toml"] == {
        "Points up to a maximum", "Levels", "Teacher's own words"}


def test_tc_author_66_a_choice_with_a_written_part_names_both() -> None:
    lines = [{"criterion_id": "K", "has_key": True, "score_method": "bands"},
             {"criterion_id": "C", "score_method": "bands", "descriptors": ["x"]}]
    assert question_rubric_type(lines) == "Answer key and Levels"
    assert question_rubric_type(lines[:1]) == "Answer key"
    assert question_rubric_type([]) == ""
