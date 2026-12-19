"""The rubric step: per question, the grading description mapped onto one supported shape
(FR-AUTHOR-07), validated through `validate_draft` before it enters the draft (FR-AUTHOR-10).

The supported shapes are `M-PKG`'s vocabulary, and only it: an mcq **answer key** (letters
from that question's own options), a **bands** set (even 2–6, worst first, non-decreasing
points), a **general** criterion (the teacher's prose kept verbatim in
`derivation_description`, bands derived from it), or an **evidence_sum** composite with
binary aspect criteria — two bands each (absent/present), one per evidence condition the
grading description states. Two compositions of those shapes are supported as well: an
**analytic** question (two or three named `bands` criteria, the name in `construct_tag`,
top bands summing to the question's points) and a **capped** evidence condition
(`max_count`: "N points for each different point, up to max_count"), which
`expand_aspects` turns into cumulative two-band aspects ("at least one", "at least two",
...) so the cap holds by construction. A shape the engine does not support is never proposed —
the validator rejects it with the same words the build would refuse it with, because the
validation here *is* the build's check: `validate_draft` over a one-question mini-spec runs
`plan_package` and `M-PKG`'s band rules.

The step module owns its prompt constant, its parser and its validator (NFR-AUTHOR-06); the
service owns the fallback-and-repair loop around them.
"""

from __future__ import annotations

import json
from typing import Any

from aeh.prompt_docs import load_prompt
from aeh.prov import PromptPayload, json_from_reply

from .prompts import STEP_REPAIR_TEMPLATE
from .rubric_types import COUNTED_CHECK_OPENING
from .validation import validate_draft

#: The versioned rubric prompt (FR-AUTHOR-20). A bump invalidates the affected recordings
#: on purpose: the request key covers the payload, so a changed prompt misses loudly instead
#: of replaying. The wording lives in `docs/prompts/author-prompts.md`.
AUTHOR_RUBRIC_TEMPLATE_V = "aeh-author/rubric/10"

AUTHOR_RUBRIC_TEMPLATE = load_prompt("author-prompts.md", heading="Rubric")
_RUBRIC_ODD_BAND_REMINDER = load_prompt(
    "author-prompts.md", heading="Rubric repair — odd bands")
_RUBRIC_BAND_ORDER_REMINDER = load_prompt(
    "author-prompts.md", heading="Rubric repair — band order")

#: The stand-in fields the one-question mini-spec carries so `plan_package`'s question checks
#: pass while the *criterion* proposal is what is under test. A question field that is itself
#: a gap is validated in its own right by the assembled draft, not here.
_MINI_QUESTION_DEFAULTS = {"points": 1, "text": "Q"}

#: An analytic question scores two or three named criteria (the tutorial's ceiling).
ANALYTIC_COUNTS = (2, 3)

#: Number words for the cumulative aspects of a capped condition: a digit in a descriptor
#: would read as a marks scale (the tutorial's wording rule), so counts are spelled out.
_COUNT_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve")


def rubric_payload(question: dict[str, Any], documents_text: str,
                   complaint: str | None = None) -> PromptPayload:
    """The step's request for one question: the versioned instruction, the quoted document
    text, and the question's own extracted block — and, on a repair attempt, the validator's
    rejection reason (FR-AUTHOR-05b's repair prompt)."""
    fields = [
        ("instruction", AUTHOR_RUBRIC_TEMPLATE),
        ("prompt_template_version", AUTHOR_RUBRIC_TEMPLATE_V),
        ("documents", documents_text),
        ("question", json.dumps(question, ensure_ascii=False, sort_keys=True)),
    ]
    if complaint:
        fields.append(("repair_complaint",
                       STEP_REPAIR_TEMPLATE.replace("{complaint}", complaint)))
        if "outside 2..6 or odd" in complaint:
            # The odd-band conversion is the one rule the model reliably repeats verbatim
            # instead of applying (temp-0 reruns its own reply), so a rejected odd set is
            # re-asked with the recipe spelled out again, mechanically (FR-AUTHOR-05b).
            fields.append(("repair_reminder", _RUBRIC_ODD_BAND_REMINDER))
        if "not non-decreasing" in complaint:
            # The other temp-0 repeat: a best-first list re-sent as-is. The reminder makes
            # the ordering mechanical — reverse the list, each name staying with its own
            # points and descriptor (FR-AUTHOR-05b).
            fields.append(("repair_reminder", _RUBRIC_BAND_ORDER_REMINDER))
    return PromptPayload(fields=tuple(fields))


def parse_rubric(question: dict[str, Any], reply: str) -> tuple[dict[str, Any], list[str]]:
    """The reply, parsed and checked against `M-PIPE`'s and `M-PKG`'s rules over a one-question
    mini-spec: `(value, complaints)`. An empty `complaints` accepts the proposal; each
    complaint is one rejection reason the repair prompt carries.

    A well-formed reply whose fields are all `null` is a *clean gap* — the documents state no
    grading description — accepted as a placeholder, never a complaint. A malformed or
    unsupported proposal is a complaint, and the same budget repairs it against the same
    model (FR-AUTHOR-05b/c) before the chain falls to the next model (FR-AUTHOR-05a).
    """
    try:
        data = json_from_reply(reply)
    except ValueError as error:
        return {}, [f"the reply is not readable as a JSON object ({error})."]
    if not isinstance(data, dict):
        return {}, ["the reply's JSON is not an object."]
    complaints: list[str] = []

    key = _check_key(question, data, complaints)
    bands = _check_bands(data, complaints)
    aspects = _check_aspects(question, data, complaints)
    criteria = _check_criteria(question, data, complaints)
    _check_mixed_bands(question, bands, complaints)
    derivation = data.get("derivation_description")
    if derivation is not None and (not isinstance(derivation, str)
                                   or not derivation.strip()):
        complaints.append('"derivation_description" is empty; quote the teacher\'s grading '
                          "words verbatim, or null.")
        derivation = None
    if complaints:
        return {}, complaints

    qtype = question.get("type")
    if qtype == "mcq" and bands is not None:
        return {}, [f"question {question['id']!r} is multiple choice: it takes an answer "
                    'key ("key"), not a judged band set. Give the key, or null if the '
                    "documents do not state it."]
    if qtype == "mcq" and aspects is not None:
        return {}, [f"question {question['id']!r} is multiple choice: it takes an answer "
                    'key, not an evidence-sum checklist.']
    if qtype == "mcq" and criteria is not None:
        return {}, [f"question {question['id']!r} is multiple choice: it takes an answer "
                    'key, not several judged criteria.']
    if sum(shape is not None for shape in (bands, aspects, criteria)) > 1:
        return {}, ["the reply gives more than one of \"bands\", \"aspects\" and "
                    "\"criteria\": one bands set, one evidence checklist, or two or three "
                    "named criteria — never two shapes."]
    if criteria is not None and derivation is not None:
        return {}, ["\"derivation_description\" with \"criteria\": named criteria carry "
                    "their own band lines; quote no prose with them."]
    if bands is None and aspects is None and criteria is None:
        if derivation is not None:
            return {}, ["\"derivation_description\" without \"bands\": quote the bands the "
                        "teacher's grading description states — or reply with all fields "
                        "null ONLY when the documents state no grading description for this "
                        "question at all."]
        if key is not None:
            # A stated key with no written-part scheme: the key stands (an mcq is complete;
            # a mixed question's written part stays a named placeholder) — never dropped.
            return {"key": key, "bands": None, "aspects": None, "criteria": None,
                    "derivation_description": None}, []
        return {}, []  # the clean gap: no grading description stated (and no stated key)

    mini_spec = _mini_spec(question, key=key, bands=bands, aspects=aspects,
                           derivation=derivation, analytic=criteria)
    issues = validate_draft(mini_spec)
    if issues:
        return {}, [f"{issue.field}: {issue.message}" for issue in issues]
    return {"key": key, "bands": bands, "aspects": aspects, "criteria": criteria,
            "derivation_description": derivation}, []


def _check_key(question: dict[str, Any], data: dict[str, Any],
               complaints: list[str]) -> list[str] | None:
    """The reply's `key`, checked against the question's own options — `plan_package`'s rule
    (`key ∈ options`), applied with the option letters in hand."""
    key = data.get("key")
    if key is None:
        return None
    options = question.get("options") or {}
    option_ids = [str(o) for o in options]
    if not option_ids:
        # A key criterion only ever marks printed option letters (`plan_package` refuses a key
        # on an optionless question), so reject here with the repair-shaped words instead of
        # deferring to the validator's plan-level message (FR-AUTHOR-05b): the repair budget
        # then re-asks with a complaint the model can act on (drop the key, give bands).
        complaints.append(f'question {question.get("id")!r} has no printed options: a key '
                          "marks option letters, and a stated model answer is not a key. "
                          'Reply "key": null.')
        return None
    if not isinstance(key, list) or not key or not all(
            isinstance(k, str) and k.strip() for k in key):
        complaints.append('"key" is a list of the question\'s option letters, or null when '
                          "the documents do not state it.")
        return None
    key = [k.strip() for k in key]
    stray = [k for k in key if option_ids and k not in option_ids]
    if option_ids and stray:
        complaints.append(f'"key" {stray} is not among the question\'s options {option_ids}; '
                          "a key outside the printed options marks every student wrong.")
        return None
    return key


def _check_bands(data: dict[str, Any], complaints: list[str],
                 where: str = "") -> list[dict[str, Any]] | None:
    """The reply's `bands`, shape-checked here; the count and points ladder are `validate_draft`'s
    band rules, run over the mini-spec."""
    bands = data.get("bands")
    if bands is None:
        return None
    if where:
        before = len(complaints)
        checked = _check_bands({"bands": bands}, complaints)
        complaints[before:] = [f"{where}: {complaint}" for complaint in complaints[before:]]
        return checked
    if not isinstance(bands, list) or not bands or not all(
            isinstance(b, dict) for b in bands):
        complaints.append('"bands" is a list of band objects, worst first.')
        return None
    checked: list[dict[str, Any]] = []
    for index, band in enumerate(bands):
        name = band.get("name")
        points = band.get("points")
        descriptor = band.get("descriptor")
        if not isinstance(name, str) or not name.strip():
            complaints.append(f"band {index + 1} has no readable \"name\".")
            continue
        if isinstance(points, bool) or not isinstance(points, (int, float)) or points < 0:
            complaints.append(f"band {name!r}: \"points\" is {points!r}; every band declares "
                              "the number it awards.")
            continue
        entry: dict[str, Any] = {"name": name.strip(), "points": points}
        if descriptor is not None:
            if not isinstance(descriptor, str) or not descriptor.strip():
                complaints.append(f"band {name!r}: \"descriptor\" is empty; say what earns "
                                  "the band, or null.")
                continue
            entry["descriptor"] = descriptor.strip()
        checked.append(entry)
    if complaints:
        return None
    if not checked:
        complaints.append('"bands" lists no usable band.')
        return None
    return checked


def _check_aspects(question: dict[str, Any], data: dict[str, Any],
                   complaints: list[str]) -> list[dict[str, Any]] | None:
    """The reply's `aspects`: the evidence conditions of an `evidence_sum` composite
    (`FR-PKG-24`), one per stated condition, each a description and the points it awards —
    which must sum to the question's points when every aspect declares them (`FR-PKG-25`'s
    rule, stated to the model in its own terms). The composite itself has no aspect-count
    ceiling in the build; the floor here is the build's own (`rubric_methods`: at least one
    aspect naming the composite)."""
    aspects = data.get("aspects")
    if aspects is None:
        return None
    if not isinstance(aspects, list) or not aspects or not all(
            isinstance(a, dict) for a in aspects):
        complaints.append('"aspects" is a list of evidence conditions — one per "award ... '
                          "point if ...\" rule the description states.")
        return None
    checked: list[dict[str, Any]] = []
    for index, aspect in enumerate(aspects):
        description = aspect.get("description")
        if not isinstance(description, str) or not description.strip():
            complaints.append(f"aspect {index + 1} has no readable \"description\".")
            continue
        points = aspect.get("points")
        if points is not None and (isinstance(points, bool)
                                   or not isinstance(points, (int, float)) or points <= 0):
            complaints.append(f"aspect {index + 1}: \"points\" is {points!r}; the points an "
                              "evidence condition awards are a positive number.")
            continue
        max_count = aspect.get("max_count")
        if max_count is not None and (isinstance(max_count, bool)
                                      or not isinstance(max_count, int)
                                      or not 2 <= max_count <= len(_COUNT_WORDS)):
            complaints.append(f"aspect {index + 1}: \"max_count\" is {max_count!r}; a list "
                              "with a maximum counts a whole number of points, two to "
                              f"{len(_COUNT_WORDS)}, or omit it.")
            continue
        entry: dict[str, Any] = {"description": description.strip(), "points": points}
        if max_count is not None:
            entry["max_count"] = max_count
        checked.append(entry)
    if complaints:
        return None
    # get(), not a subscript: the drafted aspects' own field (TC-PKG-C05's scan; see edit.py).
    stated = [a.get("points") for a in checked if a.get("points") is not None]
    if stated and len(stated) < len(checked):
        complaints.append("every aspect declares the points it awards, or none does; a "
                          "partly declared checklist cannot be scored.")
        return None
    if len(stated) == len(checked):
        total = sum(float(a.get("points")) * a.get("max_count", 1) for a in checked)
        share, whose = written_points(question), _written_whose(question)
        if total != share:
            complaints.append(f"the aspects' points {stated} (a capped aspect counting "
                              f"points x max_count: {total:g} in all) do not sum to the "
                              f"{whose} {share:g}.")
            return None
    return checked


#: A key line's points when the draft states none: `plan_package` reads a missing
#: `points` on a key line as 1 (`pipeline/packages.py`). A mixed question's selected part is
#: worth this when the paper does not split the question's marks (`key_share`); its written
#: part takes the rest (`written_points`), so the question's maximum is its points.
_KEY_LINE_POINTS = 1.0


def key_share(question: dict[str, Any]) -> float:
    """The marks a mixed question's choice is worth: the split the paper states
    (`key_points`, read by the inventory step), or `_KEY_LINE_POINTS` when it states none —
    the draft then names the assumption as the optional `split <qid>` gap."""
    stated = question.get("key_points")
    if isinstance(stated, (int, float)) and not isinstance(stated, bool) and stated > 0:
        return float(stated)
    return _KEY_LINE_POINTS


def _check_criteria(question: dict[str, Any], data: dict[str, Any],
                    complaints: list[str]) -> list[dict[str, Any]] | None:
    """The reply's `criteria`: an analytic question's two or three named band sets. Each
    set is shape-checked like `bands` (its count and ladder are `validate_draft`'s rules over
    the mini-spec); here the names must be distinct and the top bands must sum to the
    question's points when the question states them."""
    criteria = data.get("criteria")
    if criteria is None:
        return None
    if not isinstance(criteria, list) or len(criteria) not in ANALYTIC_COUNTS or not all(
            isinstance(c, dict) for c in criteria):
        complaints.append('"criteria" is a list of two or three named criteria, each '
                          '{"name": ..., "bands": [...]}, or null.')
        return None
    checked: list[dict[str, Any]] = []
    for index, criterion in enumerate(criteria, start=1):
        name = criterion.get("name")
        if not isinstance(name, str) or not name.strip():
            complaints.append(f"criterion {index} has no readable \"name\".")
            return None
        if criterion.get("bands") is None:
            complaints.append(f"criterion {name.strip()!r} has no \"bands\".")
            return None
        bands = _check_bands(criterion, complaints, where=f"criterion {name.strip()!r}")
        if bands is None:
            return None
        checked.append({"name": name.strip(), "bands": bands})
    names = [c["name"].casefold() for c in checked]
    if len(set(names)) != len(names):
        complaints.append("two criteria share a name; each criterion scores a different "
                          "skill.")
        return None
    points = question.get("points")
    if not all(_is_ladder(c["bands"]) for c in checked):
        # A malformed ladder is the band rules' finding (`validate_draft` over the
        # mini-spec), named in their words.
        return checked
    if not (isinstance(points, (int, float)) and not isinstance(points, bool) and points > 0):
        return checked
    share, whose = written_points(question), _written_whose(question)
    tops = [float(c["bands"][-1].get("points")) for c in checked]
    if sum(tops) != share:
        complaints.append(f"the criteria's top bands {tops} sum to {sum(tops):g}, not the "
                          f"{whose} {share:g}; each criterion's top band is its share of "
                          "the marks.")
        return None
    return checked


def written_points(question: dict[str, Any]) -> float:
    """The points the question's judged part is worth: the question's own — less
    `key_share` on a mixed question, whose option part is a key line — or 2 (two
    one-point aspects) when the question's marks are themselves unstated, a gap the draft
    already names. The one share the rubric step checks every written-part shape against
    and the draft assembler renders, so a mixed question's maximum is its points."""
    points = question.get("points")
    if isinstance(points, (int, float)) and not isinstance(points, bool) and points > 0:
        if question.get("type") == "mixed":
            return float(points) - key_share(question)
        return float(points)
    return 2.0


def _written_whose(question: dict[str, Any]) -> str:
    """Whose points `written_points` is, in the complaint's words."""
    return ("written part's points" if question.get("type") == "mixed"
            else "question's points")


def _check_mixed_bands(question: dict[str, Any], bands: list[dict[str, Any]] | None,
                       complaints: list[str]) -> None:
    """A mixed question's band set: its top band is the written part's points, so the key
    line and the bands together score exactly the question's points. Open questions are not
    held to this here (their band tops are the teacher's own scale); a malformed ladder is
    the band rules' finding, named in their words."""
    if question.get("type") != "mixed" or not bands or not _is_ladder(bands):
        return
    points = question.get("points")
    if not (isinstance(points, (int, float)) and not isinstance(points, bool) and points > 0):
        return
    top, share = float(bands[-1].get("points")), written_points(question)
    if top != share:
        complaints.append(f"the top band is worth {top:g}, not the written part's points "
                          f"{share:g}; the answer key is worth {key_share(question):g} of the "
                          f"question's {float(points):g}.")


def expand_aspects(aspects: list[dict[str, Any]],
                   composite_points: float) -> list[dict[str, Any]]:
    """The aspect criteria an evidence checklist becomes: one `{"description", "points"}`
    per plain condition, and `max_count` cumulative ones per capped condition — "at least
    one different ...", "at least two different ...", each worth the condition's points —
    so the capped total can never exceed points x max_count (the judges still make only
    binary checks). Shared by the mini-spec and the draft assembler, so validation and the
    draft carry the same lines."""
    present = aspect_present_points(aspects, composite_points)
    expanded: list[dict[str, Any]] = []
    for aspect, points in zip(aspects, present):
        count = aspect.get("max_count")
        if not count:
            expanded.append({"description": aspect["description"], "points": points})
            continue
        for n in range(1, count + 1):
            expanded.append({"description": capped_check_text(aspect["description"], n),
                             "points": points})
    return expanded


def _is_ladder(bands: list[dict[str, Any]]) -> bool:
    """Whether a band set already satisfies the build's ladder rules (even count 2..6,
    non-decreasing points), so its top band is that criterion's share."""
    points = [float(band.get("points")) for band in bands]
    return len(points) in (2, 4, 6) and points == sorted(points)


def capped_check_text(condition: str, n: int) -> str:
    """The `n`-th cumulative check of a capped condition, in words (no digits)."""
    if n == 1:
        return f"{COUNTED_CHECK_OPENING}one point that meets this condition: {condition}"
    return (f"{COUNTED_CHECK_OPENING}{_COUNT_WORDS[n - 1]} different points that each "
            f"meet this condition: {condition}")


def aspect_present_points(aspects: list[dict[str, Any]],
                          composite_points: float) -> list[float]:
    """Each aspect's present-band points: the points the aspect itself declares, or an even
    split of the composite's points when none declare any (`FR-PKG-25`: the composite's max
    is the sum of its aspects' maxima). The parser refuses a partly declared checklist, so
    a mixed list never reaches here; shared with the draft assembler, which renders the
    same split."""
    stated = [a.get("points") for a in aspects]
    if stated and all(p is not None for p in stated):
        return [float(p) for p in stated]
    # An even split over the checks the conditions become (a capped condition is
    # max_count of them), so the expanded aspects still sum to the composite's points.
    even = composite_points / sum(a.get("max_count", 1) for a in aspects)
    return [even] * len(aspects)


def _mini_spec(question: dict[str, Any], *, key: list[str] | None,
               bands: list[dict[str, Any]] | None, aspects: list[dict[str, Any]] | None,
               derivation: str | None,
               analytic: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The one-question spec the proposal is validated over (`FR-AUTHOR-10`): `validate_draft`
    runs `plan_package` and the band rules on it, so a proposal is refused here with exactly
    the words the build would refuse the assembled draft with."""
    qid = str(question.get("id") or "Q")
    cid = f"C_{qid}"
    spec_question = {
        "id": qid, "type": question.get("type") or "open",
        "points": question.get("points") or _MINI_QUESTION_DEFAULTS.get("points"),
        "text": question.get("text") or _MINI_QUESTION_DEFAULTS["text"],
    }
    if question.get("options"):
        spec_question["options"] = dict(question["options"])
    lines: list[dict[str, Any]] = []
    if key is not None:
        lines.append({"id": f"{cid}_key", "question": qid, "key": list(key)})
    if bands is not None:
        line: dict[str, Any] = {"id": cid, "question": qid,
                                "bands": [dict(band) for band in bands]}
        if derivation is not None:
            line["score_method"] = "general"
            line["derivation_description"] = derivation
        lines.append(line)
    if analytic is not None:
        lines.extend(analytic_lines(qid, analytic))
    if aspects is not None:
        lines.extend(composite_lines(qid, aspects, written_points(question)))
    return {"package": "authoring-mini-spec", "approved_by": "authoring-validator",
            "question": [spec_question], "criterion": lines}


def analytic_lines(qid: str, criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """An analytic question's criterion lines: `C_<q>_1`, `C_<q>_2`, ... — standalone bands
    lines named in `construct_tag` (the heading exports and extraction already read)."""
    return [{"id": f"C_{qid}_{index}", "question": qid, "construct_tag": criterion["name"],
             "bands": [dict(band) for band in criterion["bands"]]}
            for index, criterion in enumerate(criteria, start=1)]


def composite_lines(qid: str, aspects: list[dict[str, Any]],
                    composite_points: float) -> list[dict[str, Any]]:
    """An evidence checklist's lines: the `evidence_sum` composite `C_<q>` and one two-band
    aspect per expanded condition (`expand_aspects`)."""
    cid = f"C_{qid}"
    lines: list[dict[str, Any]] = [{"id": cid, "question": qid,
                                    "score_method": "evidence_sum",
                                    "points": composite_points}]
    for index, aspect in enumerate(expand_aspects(aspects, composite_points), start=1):
        lines.append({
            "id": f"{cid}_aspect{index}", "question": qid, "component_of": cid,
            "bands": [
                {"name": "absent", "points": 0},
                # The evidence condition itself is the present band's descriptor — what
                # the judge reads to decide absent/present at grading time.
                {"name": "present", "points": aspect.get("points"),
                 "descriptor": aspect["description"]},
            ],
        })
    return lines