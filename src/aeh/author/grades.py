"""The grades step: the `[grades]` boundary table derived from the boundaries the documents
state — and a whole-table placeholder when they state none (FR-AUTHOR-08's never-invent rule,
fixture `AF-11`).

One call per document set: grade boundaries are a property of the whole test, not of one
question. The model is told to quote only boundaries the documents state; the validator
accepts a `null`/empty reply as the clean gap that becomes the whole-table placeholder, and
rejects a malformed table (which the repair budget then re-asks, FR-AUTHOR-05b, before the
chain falls to the next model, FR-AUTHOR-05a).

The step module owns its prompt constant, its parser and its validator (NFR-AUTHOR-06); the
service owns the fallback-and-repair loop around them.
"""

from __future__ import annotations

import math

from typing import Any

from aeh.prompt_docs import load_prompt
from aeh.prov import PromptPayload, json_from_reply

from .prompts import STEP_REPAIR_TEMPLATE

#: The versioned grades prompt (FR-AUTHOR-20). A bump invalidates the affected recordings
#: on purpose: the request key covers the payload, so a changed prompt misses loudly instead
#: of replaying. The wording lives in `docs/prompts/author-prompts.md`.
AUTHOR_GRADES_TEMPLATE_V = "aeh-author/grades/4"

AUTHOR_GRADES_TEMPLATE = load_prompt("author-prompts.md", heading="Grades")


def grades_payload(documents_text: str, complaint: str | None = None) -> PromptPayload:
    """The step's request: the versioned instruction and the quoted document text — and, on
    a repair attempt, the validator's rejection reason (FR-AUTHOR-05b's repair prompt)."""
    fields = [
        ("instruction", AUTHOR_GRADES_TEMPLATE),
        ("prompt_template_version", AUTHOR_GRADES_TEMPLATE_V),
        ("documents", documents_text),
    ]
    if complaint:
        fields.append(("repair_complaint",
                       STEP_REPAIR_TEMPLATE.replace("{complaint}", complaint)))
    return PromptPayload(fields=tuple(fields))


def parse_grades(reply: str) -> tuple[dict[str, float | None], list[str]]:
    """The reply, parsed and checked: `(value, complaints)`. The value is the boundary table
    (grade name → number, or `None` where the document names the grade but states no
    boundary), or `None` — the clean gap of a test with no stated boundaries at all, which
    becomes the whole-table placeholder (FR-AUTHOR-08); each complaint is one rejection
    reason the repair prompt carries."""
    try:
        data = json_from_reply(reply)
    except ValueError as error:
        return None, [f"the reply is not readable as a JSON object ({error})."]
    if not isinstance(data, dict):
        return None, ["the reply's JSON is not an object."]
    grades = data.get("grades")
    if grades is None or grades == {}:
        return None, []  # the clean gap: no boundaries stated
    if not isinstance(grades, dict):
        return None, ['"grades" is an object of grade names and their stated boundaries, '
                      "or null."]
    complaints: list[str] = []
    checked: dict[str, float | None] = {}
    for name, floor in grades.items():
        if not isinstance(name, str) or not name.strip():
            complaints.append(f"a grade name is not readable ({name!r}); use the grade name "
                              "exactly as the document prints it.")
            continue
        if floor is not None and (isinstance(floor, bool) or not isinstance(floor, (int, float))):
            complaints.append(f"grade {name!r}: the boundary {floor!r} is not a number; use "
                              "the boundary exactly as the document states it.")
            continue
        if floor is not None and not math.isfinite(floor):
            # `json.loads` parses the JSON `Infinity`/`NaN` literals, and the build refuses a
            # non-finite floor (`set_boundaries`, FR-PKG-16) — so the proposal gate refuses it
            # here, before it can enter the draft (FR-AUTHOR-10).
            complaints.append(f"grade {name!r}: the boundary {floor!r} is not a finite number; "
                              "boundary floors are finite scaled scores (FR-PKG-16).")
            continue
        checked[name.strip()] = None if floor is None else float(floor)
    if complaints:
        return None, complaints
    stated = [floor for floor in checked.values() if floor is not None]
    if len(set(stated)) != len(stated):
        return None, ["two grades share the same boundary; the build refuses duplicate "
                      "boundaries. Quote each grade's own boundary, or null."]
    return checked, []