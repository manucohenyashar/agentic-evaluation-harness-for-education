"""The rubric types, by the one name a teacher reads for each (FR-AUTHOR-43).

Seven types, each with its own name; no two names share their leading word. The tutorial, the
rubric-generation prompt, the marking guide and the console's test screen all use these
names. The engine's own vocabulary (`score_method`, FR-PKG-24) is coarser: the three evidence
types are all an `evidence_sum` composite, and levels and separate skills are both `bands`.
So a built test's type is read from its shape (`question_rubric_type`), never stored.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

ANSWER_KEY = "answer_key"
SIMPLE_EVIDENCE = "simple_evidence"
EVIDENCE_CHECKLIST = "evidence_checklist"
POINTS_UP_TO_MAXIMUM = "points_up_to_maximum"
LEVELS = "levels"
SEPARATE_SKILLS = "separate_skills"
TEACHERS_OWN_WORDS = "teachers_own_words"

#: Each type's code in the generation reply, and its name on every teacher surface.
RUBRIC_TYPE_NAMES: dict[str, str] = {
    ANSWER_KEY: "Answer key",
    SIMPLE_EVIDENCE: "Simple evidence",
    EVIDENCE_CHECKLIST: "Evidence checklist",
    POINTS_UP_TO_MAXIMUM: "Points up to a maximum",
    LEVELS: "Levels",
    SEPARATE_SKILLS: "Separate skills",
    TEACHERS_OWN_WORDS: "Teacher's own words",
}

#: The types an open question's answer can be marked with: every type but the answer key.
OPEN_RUBRIC_TYPES = tuple(code for code in RUBRIC_TYPE_NAMES if code != ANSWER_KEY)

#: The opening every check of a "points up to a maximum" rubric carries
#: (`rubric.capped_check_text` writes it; `question_rubric_type` reads it back).
COUNTED_CHECK_OPENING = "the answer gives at least "


def question_rubric_type(lines: Sequence[Mapping[str, Any]]) -> str:
    """The name of the rubric type one question is marked with, read from its rubric lines.

    Each line carries `criterion_id`, `component_of`, `score_method`, `has_key` and
    `descriptors` (its levels' descriptions). A question with a choice and a written part
    names both ("Answer key and Levels"); one with no line has no type ("")."""
    keyed = any(line.get("has_key") for line in lines)
    written = [line for line in lines
               if not line.get("has_key") and not line.get("component_of")]
    names = [RUBRIC_TYPE_NAMES[ANSWER_KEY]] if keyed else []
    if written:
        names.append(RUBRIC_TYPE_NAMES[_written_type(written, lines)])
    return " and ".join(names)


def _written_type(written: Sequence[Mapping[str, Any]],
                  lines: Sequence[Mapping[str, Any]]) -> str:
    composite = next((line for line in written
                      if line.get("score_method") == "evidence_sum"), None)
    if composite is not None:
        parts = [line for line in lines
                 if line.get("component_of") == composite.get("criterion_id")]
        counted = [any(str(text).startswith(COUNTED_CHECK_OPENING)
                       for text in part.get("descriptors") or ()) for part in parts]
        if counted and all(counted):
            return POINTS_UP_TO_MAXIMUM
        return SIMPLE_EVIDENCE if len(parts) == 1 else EVIDENCE_CHECKLIST
    if len(written) > 1:
        return SEPARATE_SKILLS
    if written[0].get("score_method") == "general":
        return TEACHERS_OWN_WORDS
    return LEVELS


__all__ = [
    "ANSWER_KEY",
    "COUNTED_CHECK_OPENING",
    "EVIDENCE_CHECKLIST",
    "LEVELS",
    "OPEN_RUBRIC_TYPES",
    "POINTS_UP_TO_MAXIMUM",
    "RUBRIC_TYPE_NAMES",
    "SEPARATE_SKILLS",
    "SIMPLE_EVIDENCE",
    "TEACHERS_OWN_WORDS",
    "question_rubric_type",
]
