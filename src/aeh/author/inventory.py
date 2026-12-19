"""The inventory step: one call per document set, proposing the question inventory (FR-AUTHOR-06).

The model sees the extracted document text, wrapped as quoted data, and replies with a JSON
object: a proposed package id and the questions in paper order. Every field it cannot
determine it leaves `null` — the validator accepts a `null` as a *gap* (it becomes a
placeholder downstream, FR-AUTHOR-11) but rejects a structurally unusable proposal, which is
what the repair prompt then carries back to the same model (FR-AUTHOR-05b) before the chain
falls to the next model (FR-AUTHOR-05a).

The step module owns its prompt constant, its parser and its validator (NFR-AUTHOR-06); the
service owns the fallback-and-repair loop around them.
"""

from __future__ import annotations

import re
from typing import Any

from aeh.prompt_docs import load_prompt
from aeh.prov import PromptPayload, json_from_reply

from .prompts import STEP_REPAIR_TEMPLATE

#: The versioned inventory prompt (FR-AUTHOR-20). A bump invalidates the affected recordings
#: on purpose: the request key covers the payload, so a changed prompt misses loudly instead
#: of replaying. The wording lives in `docs/prompts/author-prompts.md`.
AUTHOR_INVENTORY_TEMPLATE_V = "aeh-author/inventory/5"

AUTHOR_INVENTORY_TEMPLATE = load_prompt("author-prompts.md", heading="Inventory")

#: The package id's shape, `plan_package`'s own rule — mirrored so an unusable proposal is
#: repaired by the same words the build would refuse it with. Disclosed residual (#693's
#: landing audit): `plan_package` additionally refuses Windows-reserved device names
#: (`_WINDOWS_RESERVED`), which this mirror does not — such an id passes the proposal gate
#: and surfaces when the draft's filename is written, on Windows only.
PACKAGE_ID_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")

_QUESTION_TYPES = ("mcq", "open", "mixed")


def inventory_payload(documents_text: str, complaint: str | None = None) -> PromptPayload:
    """The step's request: the versioned instruction and the quoted document text — and,
    on a repair attempt, the validator's rejection reason (FR-AUTHOR-05b's repair prompt)."""
    fields = [
        ("instruction", AUTHOR_INVENTORY_TEMPLATE),
        ("prompt_template_version", AUTHOR_INVENTORY_TEMPLATE_V),
        ("documents", documents_text),
    ]
    if complaint:
        fields.append(("repair_complaint",
                       STEP_REPAIR_TEMPLATE.replace("{complaint}", complaint)))
    return PromptPayload(fields=tuple(fields))


def parse_inventory(reply: str) -> tuple[dict[str, Any], list[str]]:
    """The reply, parsed and checked: `(value, complaints)`. An empty `complaints` means the
    proposal is accepted; each complaint is one rejection reason the repair prompt carries.

    A structurally unusable proposal is a complaint; a `null` field is a *gap*, recorded on
    the proposal and turned into a placeholder downstream — never a complaint, because no
    repair can extract from the text what the text does not state.
    """
    try:
        data = json_from_reply(reply)
    except ValueError as error:
        return {}, [f"the reply is not readable as a JSON object ({error})."]
    if not isinstance(data, dict):
        return {}, ["the reply's JSON is not an object."]
    complaints: list[str] = []
    package = data.get("package")
    if package is not None and (not isinstance(package, str)
                                or not PACKAGE_ID_RE.match(package)
                                or package.endswith(".")):
        complaints.append(f'"package" {package!r} is not a legal package id (1-64 letters, '
                          'digits, ".", "_" or "-", starting with a letter or digit); omit '
                          '"package" if the documents do not name the test.')
    raw_questions = data.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        return {}, ["the reply's \"questions\" is not a non-empty list."]
    questions: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_questions):
        where = f"question #{index + 1}"
        if not isinstance(raw, dict):
            complaints.append(f"{where} is not a JSON object.")
            continue
        qid = raw.get("id")
        if not isinstance(qid, str) or not qid.strip():
            complaints.append(f"{where} has no readable \"id\"; use \"Q{index + 1}\".")
            continue
        qid = qid.strip()
        if qid in seen:
            complaints.append(f"two questions share the id {qid!r}; ids are unique.")
            continue
        seen.add(qid)
        qtype = raw.get("type")
        if qtype not in _QUESTION_TYPES:
            complaints.append(f"question {qid!r}: \"type\" is \"mcq\", \"open\" or "
                              "\"mixed\".")
            continue
        points = raw.get("points")
        if points is not None and (isinstance(points, bool)
                                   or not isinstance(points, (int, float)) or points <= 0):
            complaints.append(f"question {qid!r}: \"points\" is {points!r}; use a positive "
                              "number, or null when the paper states no marks.")
            continue
        options = raw.get("options")
        if qtype in ("mcq", "mixed"):
            if options is None:
                # A gap the model may still close on repair: an mcq without its option list
                # is either a missed extraction or a misclassification, both repairable.
                complaints.append(f"question {qid!r} is \"{qtype}\" but lists no "
                                  "\"options\": extract the lettered options the paper "
                                  "prints, or make the question \"open\".")
            elif not (isinstance(options, dict) and options
                      and all(isinstance(k, str) and k.strip() and isinstance(v, str)
                              and v.strip() for k, v in options.items())):
                complaints.append(f"question {qid!r}: \"options\" is not an object of "
                                  "non-empty option letters and labels.")
                continue
        elif options not in (None, {}):
            complaints.append(f"question {qid!r} is \"open\" but lists options; an open "
                              "question carries none.")
            continue
        key_points = raw.get("key_points")
        reason = _key_points_complaint(qid, qtype, points, key_points)
        if reason:
            complaints.append(reason)
            continue
        text = raw.get("text")
        if text is not None and (not isinstance(text, str) or not text.strip()):
            complaints.append(f"question {qid!r}: \"text\" is empty; quote the question's "
                              "text from the paper, or null.")
            continue
        model_answer = raw.get("model_answer")
        if model_answer is not None and (not isinstance(model_answer, str)
                                         or not model_answer.strip()):
            complaints.append(f"question {qid!r}: \"model_answer\" is empty; give the "
                              "expected solution, or null.")
            continue
        question: dict[str, Any] = {
            "id": qid, "type": qtype,
            "points": points,
            "text": text.strip() if isinstance(text, str) else None,
            "options": dict(options) if isinstance(options, dict) and options else None,
            "model_answer": (model_answer.strip()
                             if isinstance(model_answer, str) else None),
        }
        if qtype == "mixed":
            # Only a mixed question carries the field, so an mcq or open question's
            # proposal (and every request built from it) keeps its shape.
            question["key_points"] = key_points
        questions.append(question)
    if complaints:
        return {}, complaints
    if not questions:
        return {}, ["the reply lists no usable question."]
    return {"package": package if isinstance(package, str) else None,
            "questions": questions}, []


def _key_points_complaint(qid: str, qtype: str, points: Any, key_points: Any) -> str | None:
    """`key_points`: the marks the paper gives a mixed question's choice. Null when the paper
    does not split the marks (a gap the draft names); otherwise a positive number below the
    question's points, so the written part keeps a share. Read only on a mixed question."""
    if key_points is None or qtype != "mixed":
        return None  # an mcq or open question has no split: the field is ignored there
    if isinstance(key_points, bool) or not isinstance(key_points, (int, float)) \
            or key_points <= 0:
        return (f"question {qid!r}: \"key_points\" is {key_points!r}; use the positive "
                "number of marks the paper gives the choice, or null when it does not say.")
    if isinstance(points, (int, float)) and not isinstance(points, bool) \
            and key_points >= points:
        return (f"question {qid!r}: \"key_points\" {key_points:g} leaves nothing for the "
                f"written part of a {points:g}-mark question; the choice takes only the "
                "marks the paper gives it.")
    return None


def fallback_package_id(documents: list[tuple[str, str]]) -> str:
    """The package id when the model proposes none the validator accepts: the first
    document's stem, slugified to `plan_package`'s rule. Deterministic, so a re-run over the
    same documents proposes the same id (FR-AUTHOR-15) even where the model stayed silent.

    The stem drops the document's format (`.pdf`, `.docx`, `.txt`): the same paper saved in
    another format is the same package, so its re-draft finds the earlier draft's answers
    (FR-AUTHOR-23). Any other dot in the name stays, as in `unit-1.2`."""
    name = documents[0][0] if documents else "package"
    return slugify_package_id(_DOCUMENT_SUFFIX.sub("", name))


#: The formats the intake reads (FR-AUTHOR-26), as a file name ends with them.
_DOCUMENT_SUFFIX = re.compile(r"\.(pdf|docx|txt)\Z", re.IGNORECASE)


def slugify_package_id(text: str) -> str:
    """The package-id slug rule, shared by the fallback above and the from-scratch start
    (`FR-AUTHOR-29`: the teacher's title names the package): slugified to `plan_package`'s
    rule. One spelling of the rule, cited by both callers — a hand-rolled copy in the
    from-scratch path would let the two drift apart."""
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-.") or "package"
    if not re.match(r"\A[A-Za-z0-9]", slug):
        slug = f"pkg-{slug}"
    return slug[:64].rstrip(".")