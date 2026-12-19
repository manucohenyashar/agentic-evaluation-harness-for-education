"""`TC-AUTHOR-55..59` — analytic rubrics and capped point lists (FR-AUTHOR-07 amendment).

Two compositions of the existing rubric shapes, added after the rubric-literature review:

* **Analytic** — one open question scored on two or three named criteria, each its own
  band set; the names ride in `construct_tag` and the top bands sum to the question's points.
* **Capped list** — "N marks for each different point, up to M" from a longer accepted list:
  one evidence condition with `max_count`, expanded into M cumulative two-band aspects ("at
  least one", "at least two", ...) so the cap holds by construction.

Covered here at rung 1–2: the rubric-generation parser and its marking guide (55, 56), the
authoring rubric step and its mini-spec validation (57), the expansion helper (58), and the
assembled draft, its open descriptor questions and its plan (59). TC-AUTHOR-60 (build and
grade composition) lives in `tests/integration/author/`.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

from aeh.author.descriptors import open_descriptors
from aeh.author.rubric import (
    ANALYTIC_COUNTS,
    capped_check_text,
    expand_aspects,
    parse_rubric,
)
from aeh.author.rubric_generation import parse_rubric_generation, render_rubric_document
from aeh.author.spec import assemble, render_draft
from aeh.author.validation import validate_draft


# --- shared builders ----------------------------------------------------------------------------


def _bands(top: float, *, names: tuple[str, ...] = ("None", "Partial", "Clear", "Full"),
           descriptors: bool = True) -> list[dict[str, Any]]:
    """A four-band ladder from 0 to `top`, worst first."""
    step = top / 3
    points = [0, round(step, 4), round(2 * step, 4), top]
    out = []
    for name, value in zip(names, points):
        band: dict[str, Any] = {"name": name, "points": value}
        if descriptors:
            band["descriptor"] = f"the answer shows the {name.lower()} level of the skill"
        out.append(band)
    return out


def _gen_question(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "Q2", "type": "open", "points": 6,
        "text": "Why does Tomas keep the lamp burning? Use evidence from the passage.",
        "options": None, "expected_answer": "Someone might still need it: the small boat.",
        "scheme_reason": "a longer answer showing a reason and evidence, so two criteria",
        "rubrics": [
            {"type": "levels", "criterion": "Reason", "points": 3, "bands": _bands(3)},
            {"type": "levels", "criterion": "Evidence", "points": 3, "bands": _bands(3)},
        ],
    }
    base.update(overrides)
    return base


def _gen_reply(*questions: dict[str, Any]) -> str:
    return json.dumps({"package": "ENG7", "questions": list(questions),
                       "grades": {"pass": 7}, "gaps": []})


def _step_reply(**fields: Any) -> str:
    base: dict[str, Any] = {"key": None, "bands": None, "aspects": None, "criteria": None,
                            "derivation_description": None}
    base.update(fields)
    return json.dumps(base)


OPEN6 = {"id": "Q2", "type": "open", "points": 6, "text": "Why does Tomas keep the lamp?"}
OPEN3 = {"id": "Q1", "type": "open", "points": 3, "text": "Name three adaptations."}
CAP = {"description": "names an adaptation that saves or stores water (accept: spines, waxy "
                      "skin, a water-storing stem, shallow roots)", "points": 1, "max_count": 3}


# --- TC-AUTHOR-55: generation, analytic -----------------------------------------------------------


@pytest.mark.parametrize("count", ANALYTIC_COUNTS)
def test_tc_author_55_named_criteria_parse_and_render(count: int) -> None:
    names = ["Reason", "Evidence", "Organisation"][:count]
    share = 6 / count
    question = _gen_question(rubrics=[
        {"type": "levels", "criterion": name, "points": share, "bands": _bands(share)}
        for name in names])
    value, complaints = parse_rubric_generation(_gen_reply(question))
    assert complaints == [], complaints
    rubrics = value["questions"][0]["rubrics"]
    assert [r["criterion"] for r in rubrics] == names
    guide = render_rubric_document(value)
    for name in names:
        assert f"#### {name} — up to {share:g} mark" in guide, guide
    assert "### Why it is marked this way\n\na longer answer" in guide


@pytest.mark.parametrize("rubrics, needle", [
    ([{"type": "levels", "criterion": None, "points": 3, "bands": _bands(3)},
      {"type": "levels", "criterion": "Evidence", "points": 3, "bands": _bands(3)}],
     "names its \"criterion\""),
    ([{"type": "levels", "criterion": "Reason", "points": 3, "bands": _bands(3)},
      {"type": "levels", "criterion": "reason", "points": 3, "bands": _bands(3)}],
     "share a name"),
    ([{"type": "levels", "criterion": n, "points": 1.5, "bands": _bands(1.5)}
      for n in ("A", "B", "C", "D")], "never more than three"),
    ([{"type": "levels", "criterion": "Reason", "points": 3, "bands": _bands(3)},
      {"type": "checklist", "points": 3,
       "aspects": [{"condition": "names a detail", "points": 3}]}], "never a mix"),
    ([{"type": "levels", "criterion": "Reason", "points": 2, "bands": _bands(2)},
      {"type": "levels", "criterion": "Evidence", "points": 3, "bands": _bands(3)}],
     "add up to 5"),
    ([{"type": "levels", "criterion": "Reason", "points": 6, "bands": _bands(6)}],
     "a single levels rubric names no"),
])
def test_tc_author_55_invalid_analytic_shapes_are_repair_complaints(rubrics, needle) -> None:
    value, complaints = parse_rubric_generation(_gen_reply(_gen_question(rubrics=rubrics)))
    assert value is None
    assert any(needle in complaint and "'Q2'" in complaint for complaint in complaints), \
        complaints


def test_tc_author_55_levels_from_prose_takes_no_criterion_name() -> None:
    rubric = {"type": "levels_from_prose", "criterion": "Reason", "points": 6,
              "derivation_description": "Full marks for a reason with evidence.",
              "bands": _bands(6)}
    value, complaints = parse_rubric_generation(_gen_reply(_gen_question(rubrics=[rubric])))
    assert value is None and any("\"criterion\"" in c for c in complaints), complaints


def test_tc_author_55_a_criterion_top_is_its_share_not_the_question_total() -> None:
    """Each criterion's top band is checked against its own share, never the full marks."""
    value, complaints = parse_rubric_generation(_gen_reply(_gen_question()))
    assert complaints == [] and value is not None


def test_tc_author_55_a_mixed_question_can_carry_an_analytic_written_part() -> None:
    question = _gen_question(
        id="Q3", type="mixed", points=7, options={"A": "Yes", "B": "No"},
        rubrics=[{"type": "answer_key", "points": 1, "key": ["A"]},
                 {"type": "levels", "criterion": "Reason", "points": 3, "bands": _bands(3)},
                 {"type": "levels", "criterion": "Evidence", "points": 3,
                  "bands": _bands(3)}])
    value, complaints = parse_rubric_generation(_gen_reply(question))
    assert complaints == [], complaints


# --- TC-AUTHOR-56: generation, capped checklist ---------------------------------------------------


def _checklist(*aspects: dict[str, Any], points: float = 3) -> dict[str, Any]:
    return _gen_question(id="Q1", points=points, scheme_reason=None,
                         rubrics=[{"type": "checklist", "points": points,
                                   "aspects": list(aspects)}])


def test_tc_author_56_a_capped_condition_counts_points_times_max_count() -> None:
    value, complaints = parse_rubric_generation(_gen_reply(_checklist(
        {"condition": "names a different adaptation (accept: spines, waxy skin, roots)",
         "points": 1, "max_count": 3})))
    assert complaints == [], complaints
    aspect = value["questions"][0]["rubrics"][0]["aspects"][0]
    assert aspect["max_count"] == 3
    guide = render_rubric_document(value)
    assert "Award 1 mark for each different point that names a different adaptation" in guide
    assert "up to 3 marks." in guide


def test_tc_author_56_a_capped_condition_beside_plain_ones_sums_with_them() -> None:
    value, complaints = parse_rubric_generation(_gen_reply(_checklist(
        {"condition": "names the variable changed", "points": 1},
        {"condition": "names a different control variable", "points": 1, "max_count": 2},
        points=3)))
    assert complaints == [], complaints


def test_tc_author_56_an_uncounted_cap_does_not_add_up() -> None:
    _value, complaints = parse_rubric_generation(_gen_reply(_checklist(
        {"condition": "names a different adaptation", "points": 1, "max_count": 2})))
    assert any("do not add up" in c and "max_count" in c for c in complaints), complaints


@pytest.mark.parametrize("bad", [1, 0, -2, 2.5, True, "3"])
def test_tc_author_56_max_count_is_a_whole_number_two_or_more(bad: Any) -> None:
    _value, complaints = parse_rubric_generation(_gen_reply(_checklist(
        {"condition": "names a different adaptation", "points": 1, "max_count": bad})))
    assert any("max_count" in c for c in complaints), complaints


# --- TC-AUTHOR-57: the authoring rubric step, analytic ----------------------------------------------


def _criteria(*shares: float) -> list[dict[str, Any]]:
    names = ("Reason", "Evidence", "Organisation", "Spelling")
    return [{"name": names[i], "bands": _bands(share)} for i, share in enumerate(shares)]


@pytest.mark.parametrize("shares", [(3, 3), (2, 2, 2)])
def test_tc_author_57_named_criteria_validate_over_the_mini_spec(shares) -> None:
    value, complaints = parse_rubric(OPEN6, _step_reply(criteria=_criteria(*shares)))
    assert complaints == [], complaints
    assert [c["name"] for c in value["criteria"]] == [c["name"] for c in _criteria(*shares)]


@pytest.mark.parametrize("reply, needle", [
    (dict(criteria=_criteria(6)), "two or three named criteria"),
    (dict(criteria=_criteria(1.5, 1.5, 1.5, 1.5)), "two or three named criteria"),
    (dict(criteria=[{"name": "Reason", "bands": _bands(3)},
                    {"name": "reason", "bands": _bands(3)}]), "share a name"),
    (dict(criteria=_criteria(2, 3)), "not the question's points 6"),
    (dict(criteria=[{"name": "Reason", "bands": _bands(3)[:3]},
                    {"name": "Evidence", "bands": _bands(3)}]), "outside 2..6 or odd"),
    (dict(criteria=[{"name": "Reason", "bands": list(reversed(_bands(3)))},
                    {"name": "Evidence", "bands": _bands(3)}]), "not non-decreasing"),
    (dict(criteria=[{"name": "", "bands": _bands(3)},
                    {"name": "Evidence", "bands": _bands(3)}]), "no readable \"name\""),
    (dict(criteria=_criteria(3, 3), bands=_bands(6)), "never two shapes"),
    (dict(criteria=_criteria(3, 3),
          aspects=[{"description": "names a detail", "points": 6}]), "never two shapes"),
    (dict(criteria=_criteria(3, 3), derivation_description="Reason and evidence."),
     "quote no prose"),
])
def test_tc_author_57_invalid_criteria_are_refused(reply, needle) -> None:
    value, complaints = parse_rubric(OPEN6, _step_reply(**reply))
    assert value == {}
    assert any(needle in c for c in complaints), complaints


def test_tc_author_57_an_mcq_takes_no_criteria() -> None:
    question = {"id": "Q9", "type": "mcq", "points": 6, "text": "Pick",
                "options": {"A": "a", "B": "b"}}
    value, complaints = parse_rubric(question, _step_reply(criteria=_criteria(3, 3)))
    assert value == {} and any("multiple choice" in c for c in complaints), complaints


MIXED7 = {"id": "Q3", "type": "mixed", "points": 7, "text": "Yes or no? Then explain.",
          "options": {"A": "Yes", "B": "No"}}


def test_tc_author_57_a_mixed_question_s_criteria_share_all_but_the_key_point() -> None:
    value, complaints = parse_rubric(MIXED7, _step_reply(key=["A"], criteria=_criteria(3, 3)))
    assert complaints == [], complaints
    _v, complaints = parse_rubric(MIXED7, _step_reply(key=["A"], criteria=_criteria(3, 4)))
    assert any("written part's points 6" in c for c in complaints), complaints


def test_tc_author_57_an_all_null_reply_with_criteria_null_stays_the_clean_gap() -> None:
    value, complaints = parse_rubric(OPEN6, _step_reply())
    assert (value, complaints) == ({}, [])


# --- TC-AUTHOR-58: expand_aspects --------------------------------------------------------------------


def test_tc_author_58_a_capped_condition_becomes_cumulative_checks() -> None:
    expanded = expand_aspects([CAP], 3.0)
    assert [a["points"] for a in expanded] == [1.0, 1.0, 1.0]
    assert [a["description"] for a in expanded] == [
        capped_check_text(CAP["description"], n) for n in (1, 2, 3)]
    assert "at least one point" in expanded[0]["description"]
    assert "at least two different points" in expanded[1]["description"]
    assert "at least three different points" in expanded[2]["description"]
    for aspect in expanded:
        # No digit is added by the expansion: a number in a descriptor reads as a scale.
        added = aspect["description"].replace(CAP["description"], "")
        assert not re.search(r"\d", added), aspect


def test_tc_author_58_plain_conditions_pass_through_beside_a_cap() -> None:
    plain = {"description": "names the variable changed", "points": 1}
    expanded = expand_aspects([plain, {**CAP, "max_count": 2}], 3.0)
    assert expanded[0] == {"description": plain["description"], "points": 1.0}
    assert len(expanded) == 3 and sum(a["points"] for a in expanded) == 3.0


def test_tc_author_58_unstated_points_split_over_the_checks_not_the_conditions() -> None:
    aspects = [{"description": "names the variable changed", "points": None},
               {"description": "names a different control", "points": None, "max_count": 3}]
    expanded = expand_aspects(aspects, 4.0)
    assert len(expanded) == 4
    assert sum(a["points"] for a in expanded) == pytest.approx(4.0)


def test_tc_author_58_the_step_accepts_a_cap_and_refuses_a_bad_total() -> None:
    value, complaints = parse_rubric(OPEN3, _step_reply(aspects=[CAP]))
    assert complaints == [] and value["aspects"][0]["max_count"] == 3
    _v, complaints = parse_rubric(OPEN3, _step_reply(aspects=[{**CAP, "max_count": 2}]))
    assert any("do not sum" in c for c in complaints), complaints
    _v, complaints = parse_rubric(OPEN3, _step_reply(aspects=[{**CAP, "max_count": 99}]))
    assert any("max_count" in c for c in complaints), complaints


# --- TC-AUTHOR-59: the assembled draft ---------------------------------------------------------------


def _analytic_with_open_band() -> dict[str, Any]:
    """Two criteria, each with a band named "None" that states no descriptor."""
    reason = _bands(3)
    evidence = _bands(3)
    reason[0].pop("descriptor")
    evidence[0].pop("descriptor")
    return {"key": None, "bands": None, "aspects": None, "derivation_description": None,
            "criteria": [{"name": "Reason", "bands": reason},
                         {"name": "Evidence", "bands": evidence}]}


def test_tc_author_59_the_draft_carries_the_analytic_and_capped_lines(tmp_path: Path) -> None:
    capped, complaints = parse_rubric(OPEN3, _step_reply(aspects=[CAP]))
    assert complaints == []
    questions = [{**OPEN3, "model_answer": "Spines, waxy skin, a stem that stores water."},
                 {**OPEN6, "model_answer": "Someone might need it; the small boat."}]
    assembly = assemble("ENG7-TEST", questions, {"Q1": capped, "Q2": _analytic_with_open_band()},
                        {}, {}, {"pass": 5, "fail": 0})
    text = render_draft(assembly)
    spec = tomllib.loads(text)
    lines = {c["id"]: c for c in spec["criterion"]}
    assert lines["C_Q2_1"]["construct_tag"] == "Reason"
    assert lines["C_Q2_2"]["construct_tag"] == "Evidence"
    assert [lines[f"C_Q1_aspect{n}"]["component_of"] for n in (1, 2, 3)] == ["C_Q1"] * 3
    assert lines["C_Q1"]["score_method"] == "evidence_sum"

    # The two same-named bands become two distinct open questions.
    assert sorted(open_descriptors(spec)) == [("Q2", "Evidence: None"), ("Q2", "Reason: None")]
    questions_asked = {gap.question for gap in assembly.gaps if gap.item_id.startswith("descr")}
    assert any("'Reason: None'" in q for q in questions_asked), questions_asked
    assert any("'Evidence: None'" in q for q in questions_asked), questions_asked

    # Filled in, the draft plans cleanly.
    filled = text.replace("<<PLACEHOLDER: descriptor Reason: None Q2>>", "gives no reason")
    filled = filled.replace("<<PLACEHOLDER: descriptor Evidence: None Q2>>", "uses no detail")
    filled = filled.replace('"<<PLACEHOLDER: approved_by>>"', '"Ms Teacher"')
    assert validate_draft(tomllib.loads(filled)) == []
