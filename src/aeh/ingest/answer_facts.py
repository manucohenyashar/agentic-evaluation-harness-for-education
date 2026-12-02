"""What one paper says about each answer: work, confirmed empty, or not known (FR-INGEST-42).

`confirmed_blank` is what later lets a paper be given a zero nobody judged, so it is never inferred
from an empty reading. For one declared question it needs all of these, on one stored document
revision:

* the paper passed every intake gate, under the same package version;
* the class holds one clean test paper whose located empty answer areas are exactly the package's
  declared questions. That paper is the form: it says how many areas an answer has and where,
  continuation areas included, and its page pictures are what the sheet is compared with;
* the sheet has the form's pages, and the reader located every one of the question's areas where
  the form has them, read each with a stated confidence at or above the floor, and called each
  empty without writing down any content;
* the paper carries nothing the reader left unattributed: no untagged drawing or mark, and no
  untagged words the form's page does not print (a listed student's name or id on
  the name line excepted);
* the local image check found the form on every page, no mark inside the areas, and no mark on
  any page outside the answer areas and the name field (`area_check.py`).

Anything else is `answered` (the reader wrote down content for the question) or `indeterminate`
with a named reason. An area's location is the reader's `crop=x,y,w,h` on an answer region, kept in
the document's provenance (`answer_area_entries`); the form's name field is a located region
holding the `Student:` line.

Facts are written once, with the intake that established them, and the database refuses any change
to them. A re-read or a replaced page is another document revision with facts of its own or none:
`revise_document` runs no gates, so a revision it writes has none and reads `indeterminate`.

Reasons are codes: nothing here stores or logs text from a paper.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence

from aeh.store import STATEMENTS, TIER_MIGRATIONS, Migration, Statement, Tier

from .area_check import Box, PageCheck, check_page
from .markup import REGION_CLOSE, REGION_OPEN, STRUCK_OPEN, SUPERSEDED_PREFIX
from .regions import _parse_region_attributes
from .schema import INGEST_STATEMENTS
from .settings import (
    BlankEvidenceThresholds,
    LOGGER,
    _blank_evidence_thresholds,
    _blank_rule_enabled,
)

ANSWERED = "answered"
CONFIRMED_BLANK = "confirmed_blank"
INDETERMINATE = "indeterminate"

#: The three states of an answer (CT-INGEST-24). `answered` means there is content, not that it
#: is correct.
ANSWER_STATES: tuple[str, ...] = (ANSWERED, CONFIRMED_BLANK, INDETERMINATE)

#: The rule's own version. A fact's `evidence_rule_version` is this plus a digest of the
#: thresholds it was decided under, so two runs of different thresholds never read as one rule.
BLANK_EVIDENCE_RULE = "blank-evidence/1"

# Why an answer is indeterminate. The local check adds its own (`area_check.py`).
INTAKE_NOT_SUCCESSFUL = "intake_not_successful"
RULE_NOT_ENABLED = "blank_rule_not_enabled"
EVALUATION_FAILED = "evaluation_failed"
AREA_CHECK_FAILED = "area_check_failed"
FORM_NOT_REGISTERED = "form_not_registered"
PAGE_SET_MISMATCH = "page_set_mismatch"
PAGE_IMAGE_NOT_RETAINED = "page_image_not_retained"
AREA_NOT_LOCATED = "area_not_located"
AREA_UNEXPECTED = "area_unexpected"
AREA_ABSENT = "area_absent"
AREA_UNREADABLE = "area_unreadable"
RETRACTED_CONTENT = "retracted_content"
SELECTION_UNRESOLVED = "selection_unresolved"
CONTRADICTORY_READING = "contradictory_reading"
UNATTRIBUTED_CONTENT = "unattributed_content"
# ... and why a read of stored facts cannot answer.
NO_RECORDED_EVIDENCE = "no_recorded_evidence"
REVISION_MISMATCH = "revision_mismatch"
PACKAGE_VERSION_MISMATCH = "package_version_mismatch"
SOURCE_MISMATCH = "source_mismatch"

#: Readings that contradict themselves: not even content beside them settles the answer.
_UNSETTLED_READINGS = (SELECTION_UNRESOLVED, CONTRADICTORY_READING)

_STUDENT_LINE = re.compile(r"^\s*Student:", re.MULTILINE)

#: The line a student writes their name on: the label, then what was written.
_NAME_LINE = re.compile(r"^[ \t]*Student(?: ID| ref)?[ \t]*:(?P<written>[^\n]*)$", re.MULTILINE)

_REGION = re.compile(re.escape(REGION_OPEN) + r"(?P<header>[^>]*?)-->(?P<body>.*?)"
                     + re.escape(REGION_CLOSE), re.DOTALL)


@dataclass(frozen=True)
class AnswerArea:
    """Where one answer area is: the reader's region, the page's place in the paper (1-based) and
    in its source file, the box in that page's pixels, and the page picture compared."""

    region_id: str
    position: int
    page_no: int
    source_hash: str
    raster_hash: str | None
    box: Box


@dataclass(frozen=True)
class AnswerFact:
    """What one document revision says about one answer (CT-INGEST-24).

    `source_revision` is the document id; `source_digest` covers its text and its pages' sources
    and pictures. `subpart` is set only for an explicitly mapped subpart; the package declares
    none today, so a fact covers the whole question. `reason` is set exactly when `state` is
    `indeterminate`. `fact_id` is None for a fact that is not recorded: what a read answers when
    the store holds no evidence for what was asked."""

    fact_id: str | None
    submission_id: str
    source_revision: str
    package_version_id: str
    question_id: str
    subpart: str | None
    state: str
    reason: str | None
    source_digest: str | None
    region_ids: tuple[str, ...]
    areas: tuple[AnswerArea, ...]
    evidence_rule_version: str


# --- Tier C: the recorded facts ------------------------------------------------------------------

#: This migration's place in the cohort chain. Whoever merges second renumbers it here and in
#: `COMPLETE_SCHEMA_VERSIONS`.
ANSWER_FACT_MIGRATION_VERSION = 39

_INGEST_ANSWER_FACT = Migration(
    version=ANSWER_FACT_MIGRATION_VERSION,
    name="ingest_answer_fact",
    statements=(
        Statement(
            """
            CREATE TABLE answer_fact (
                fact_id               TEXT    NOT NULL PRIMARY KEY,
                document_id           TEXT    NOT NULL REFERENCES document(document_id),
                submission_id         TEXT    NOT NULL REFERENCES submission(submission_id),
                package_version_id    TEXT    NOT NULL,
                question_id           TEXT    NOT NULL,
                subpart               TEXT,
                position              INTEGER NOT NULL,
                state                 TEXT    NOT NULL
                    CHECK (state IN ('answered', 'confirmed_blank', 'indeterminate')),
                reason                TEXT,
                source_digest         TEXT    NOT NULL,
                region_ids            TEXT    NOT NULL,
                areas                 TEXT    NOT NULL,
                form_document_id      TEXT,
                evidence_rule_version TEXT    NOT NULL,
                thresholds            TEXT    NOT NULL,
                recorded_at           TEXT    NOT NULL,
                CHECK ((state = 'indeterminate') = (reason IS NOT NULL))
            )
            """
        ),
        Statement("CREATE INDEX answer_fact_by_document ON answer_fact (document_id)"),
        # NFR-INGEST-09: a pinned fact never changes in place. The insert trigger closes the
        # other door, an INSERT OR REPLACE over a recorded one. Deletion stays open: a removed
        # paper and a purged class take their facts with them.
        Statement(
            "CREATE TRIGGER answer_fact_no_update BEFORE UPDATE ON answer_fact "
            "BEGIN SELECT RAISE(ABORT, 'a recorded answer fact is never changed "
            "(NFR-INGEST-09)'); END"
        ),
        Statement(
            "CREATE TRIGGER answer_fact_once BEFORE INSERT ON answer_fact "
            "WHEN EXISTS (SELECT 1 FROM answer_fact f WHERE f.fact_id = NEW.fact_id "
            "OR (f.document_id = NEW.document_id "
            "AND f.package_version_id = NEW.package_version_id "
            "AND f.question_id = NEW.question_id AND f.subpart IS NEW.subpart)) "
            "BEGIN SELECT RAISE(ABORT, 'an answer fact is recorded once per document "
            "revision (NFR-INGEST-09)'); END"
        ),
    ),
)

TIER_MIGRATIONS[Tier.COHORT] = TIER_MIGRATIONS[Tier.COHORT] + (_INGEST_ANSWER_FACT,)


_FACT_STATEMENTS = {
    "insert_answer_fact": Statement(
        "INSERT INTO answer_fact (fact_id, document_id, submission_id, package_version_id, "
        "question_id, subpart, position, state, reason, source_digest, region_ids, areas, "
        "form_document_id, evidence_rule_version, thresholds, recorded_at) VALUES (:fact_id, "
        ":document_id, :submission_id, :package_version_id, :question_id, :subpart, :position, "
        ":state, :reason, :source_digest, :region_ids, :areas, :form_document_id, "
        ":evidence_rule_version, :thresholds, :recorded_at)"
    ),
    "select_roster_words": Statement("SELECT student_ref, full_name FROM roster"),
    "select_answer_facts": Statement(
        "SELECT fact_id, document_id, submission_id, package_version_id, question_id, subpart, "
        "state, reason, source_digest, region_ids, areas, evidence_rule_version "
        "FROM answer_fact WHERE submission_id = :submission_id "
        "ORDER BY recorded_at, document_id, position"
    ),
}
INGEST_STATEMENTS.update(_FACT_STATEMENTS)
STATEMENTS.update(_FACT_STATEMENTS)


# --- what intake keeps about located areas --------------------------------------------------------


def answer_area_entries(regions: Sequence[Mapping[str, Any]],
                        positions: Mapping[tuple[str, int], int]) -> list[dict[str, Any]]:
    """The located answer areas of a freshly parsed document, for its provenance: every region
    that names a question and carries the reader's box, and the located name field. `positions`
    gives each page's place in the paper. The reader's own confidence and selection state are kept
    here because the stored region row holds a filled-in one."""
    entries: list[dict[str, Any]] = []
    for region in regions:
        box = region.get("area_box")
        if box is None:
            continue
        tagged = region["element_kind"] not in ("text", "graphic") and (
            region["element_kind"] == region.get("question_id"))
        identity = (not tagged and region["region_kind"] == "transcribed_text"
                    and _STUDENT_LINE.search(region["content"] or "") is not None)
        if not tagged and not identity:
            continue
        entries.append({
            "role": "answer" if tagged else "identity",
            "region_id": region["region_id"],
            "question_id": region["element_kind"] if tagged else None,
            "position": positions[(region["source_hash"], region["page_index"])],
            "page_no": region["page_index"],
            "source_hash": region["source_hash"],
            "box": list(box),
            "conf": region["ocr_conf"] if region.get("conf_declared") else None,
            "selection_declared": region.get("selection_declared"),
        })
    return entries


def _provenance(document: Any) -> dict[str, Any]:
    parsed = json.loads(document["source_blobs"] or "{}")
    return parsed if isinstance(parsed, dict) else {}


def _pages(document: Any) -> dict[int, dict[str, Any]]:
    return {int(page["position"]): page for page in _provenance(document).get("pages", ())}


def _entries(document: Any, role: str) -> list[dict[str, Any]]:
    return [entry for entry in _provenance(document).get("answer_areas", ())
            if entry.get("role") == role]


def source_digest(document: Any) -> str:
    """The digest of a document revision's source: its text and its pages' files and pictures."""
    pages = _provenance(document).get("pages", ())
    source = {
        "content": hashlib.sha256((document["markdown"] or "").encode("utf-8")).hexdigest(),
        "pages": sorted(([page.get("position"), page.get("blob_hash"), page.get("page_no"),
                          page.get("raster_hash")] for page in pages), key=str),
        "areas": _provenance(document).get("answer_areas", []),
    }
    return hashlib.sha256(json.dumps(source, sort_keys=True).encode("utf-8")).hexdigest()


def evidence_rule_version(thresholds: BlankEvidenceThresholds) -> str:
    """The rule and the thresholds it ran under, as one pinned version string."""
    pinned = json.dumps(asdict(thresholds), sort_keys=True).encode("utf-8")
    return f"{BLANK_EVIDENCE_RULE}+{hashlib.sha256(pinned).hexdigest()[:12]}"


def blank_rule_version() -> str | None:
    """The rule version a fact recorded now would carry, when the rule may confirm a blank; None
    while it is off (the production default). Read from the knobs at call time, for a run that
    pins the blank policy it applies. Raises `IngestError` for a malformed knob."""
    if not _blank_rule_enabled():
        return None
    return evidence_rule_version(_blank_evidence_thresholds())


# --- the registered form ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Form:
    """The class's clean test paper as an answer form: each question's areas as (page position,
    box), every page's stored picture, and the name field's boxes by page."""

    document_id: str
    areas: Mapping[str, tuple[tuple[int, Box], ...]]
    rasters: Mapping[int, str]
    identity: Mapping[int, tuple[Box, ...]]
    words: Mapping[int, Counter[str]]


def _box(entry: Mapping[str, Any]) -> Box | None:
    values = entry.get("box")
    if (not isinstance(values, list) or len(values) != 4
            or not all(isinstance(value, int) for value in values)
            or min(values[:2]) < 0 or min(values[2:]) <= 0):
        return None
    return (values[0], values[1], values[2], values[3])


def _confident(entry: Mapping[str, Any], thresholds: BlankEvidenceThresholds) -> bool:
    conf = entry.get("conf")
    return (isinstance(conf, (int, float)) and not isinstance(conf, bool)
            and thresholds.ocr_conf_floor <= conf <= 1.0)


def _intersect(left: Box, right: Box) -> bool:
    return (left[0] < right[0] + right[2] and right[0] < left[0] + left[2]
            and left[1] < right[1] + right[3] and right[1] < left[1] + left[3])


def _form_of(document: Any, rows: Sequence[Any], declared: Sequence[str],
             thresholds: BlankEvidenceThresholds) -> _Form | None:
    """The document as a clean form for the declared questions, or None when it is not one: each
    question has at least one empty area, every empty area is located and confidently read, the
    areas and the name field do not overlap, and every page's picture is stored."""
    entries = {entry["region_id"]: entry for entry in _entries(document, "answer")}
    areas: dict[str, list[tuple[int, Box]]] = {}
    for row in rows:
        # Everything tagged with a question must be one of its empty areas: a drawing space the
        # reader called anything else would be an area nobody checks.
        if row["element_kind"] not in declared and row["question_id"] != row["element_kind"]:
            continue
        entry = entries.get(row["region_id"])
        box = _box(entry) if entry is not None else None
        if (box is None or not _confident(entry, thresholds)
                or _reading(row, entry) != _EMPTY):
            return None
        areas.setdefault(row["element_kind"], []).append((int(entry["position"]), box))
    if set(areas) != set(declared):
        return None
    identity: dict[int, list[Box]] = {}
    name_fields = _entries(document, "identity")
    if len(name_fields) > 1:
        return None
    for entry in name_fields:
        box = _box(entry)
        if box is None or not _confident(entry, thresholds):
            return None
        identity.setdefault(int(entry["position"]), []).append(box)
    taken = [placed for placements in areas.values() for placed in placements]
    taken += [(position, box) for position, boxes in identity.items() for box in boxes]
    for index, (position, box) in enumerate(taken):
        if any(position == other and _intersect(box, other_box)
               for other, other_box in taken[index + 1:]):
            return None
    pages = _pages(document)
    if not pages or any(not page.get("raster_hash") for page in pages.values()):
        return None
    return _Form(
        document_id=document["document_id"],
        areas={question: tuple(placements) for question, placements in areas.items()},
        rasters={position: page["raster_hash"] for position, page in pages.items()},
        identity={position: tuple(boxes) for position, boxes in identity.items()},
        words=_untagged_words(document, rows, declared))


def _untagged_words(document: Any, rows: Sequence[Any], declared: Sequence[str],
                    names: frozenset[str] = frozenset()) -> dict[int, Counter[str]]:
    """What the reader wrote down on each page outside every declared question's regions, split
    at spaces. A name line is left out only when it is exactly a listed name or id:
    anything else written there may be an answer."""
    positions = {(page["blob_hash"], page["page_no"]): position
                 for position, page in _pages(document).items()}

    def without_name(match: re.Match[str]) -> str:
        return " " if " ".join(match["written"].casefold().split()) in names else match[0]

    words: dict[int, Counter[str]] = {}
    for row in rows:
        if row["element_kind"] in declared:
            continue
        position = positions.get((row["source_hash"], row["page_index"]), 0)
        text = _NAME_LINE.sub(without_name, row["content"] or "")
        words.setdefault(position, Counter()).update(text.casefold().split())
    return words


def _registered_form(handle: Any, declared: Sequence[str],
                     thresholds: BlankEvidenceThresholds) -> _Form | None:
    """The class's one clean test paper for these questions, or None when there is none or the
    choice is not unique. Only a lineage's head counts: a corrected test paper replaces the one
    it corrects."""
    rows = handle.query(INGEST_STATEMENTS["select_assessment_documents"])
    parents = {row["parent_doc_id"] for row in rows if row["parent_doc_id"] is not None}
    forms = []
    for row in rows:
        if row["document_id"] in parents:
            continue
        document = handle.query(INGEST_STATEMENTS["select_document"],
                                document_id=row["document_id"])[0]
        regions = handle.query(INGEST_STATEMENTS["select_regions"],
                               document_id=row["document_id"])
        form = _form_of(document, regions, declared, thresholds)
        if form is not None:
            forms.append(form)
    return forms[0] if len(forms) == 1 else None


# --- what the reader reported ------------------------------------------------------------------------

_CONTENT = "content"
_EMPTY = "empty"


def _reading(row: Any, entry: Mapping[str, Any] | None) -> str:
    """What one answer region says: `content`, `empty`, or why it says neither."""
    content = (row["content"] or "").strip()
    if row["content_state"] == "absent":
        return AREA_ABSENT
    if (row["content_state"] == "blank" and row["region_kind"] != "selection_mark"
            and entry is not None and entry.get("selection_declared") is not None):
        return CONTRADICTORY_READING
    if row["retraction"] is not None or STRUCK_OPEN in content or SUPERSEDED_PREFIX in content:
        return RETRACTED_CONTENT
    if row["region_kind"] == "selection_mark":
        if row["selection_state"] == "resolved" and row["selection"]:
            return _CONTENT
        if row["content_state"] != "blank":
            return SELECTION_UNRESOLVED
        if content:
            return CONTRADICTORY_READING
        if entry is None:
            # An untouched option list and an unclear mark are stored alike; only a located
            # region keeps the reader's own words on which it was.
            return AREA_NOT_LOCATED
        return _EMPTY if entry.get("selection_declared") is None else SELECTION_UNRESOLVED
    if row["content_state"] == "blank":
        return CONTRADICTORY_READING if content else _EMPTY
    return _CONTENT if content else CONTRADICTORY_READING


def _is_unattributed(row: Any) -> bool:
    """Whether a region outside the declared questions may be some question's work: a drawing,
    a mark, or text the reader saw struck out or could not read. Plain untagged text is compared
    with the form's."""
    content = row["content"] or ""
    if (row["element_kind"] == row["question_id"]
            or row["element_kind"] not in ("text", "graphic")):
        return True  # tagged as something the package does not declare
    return (row["region_kind"] != "transcribed_text" or row["retraction"] is not None
            or STRUCK_OPEN in content or SUPERSEDED_PREFIX in content
            or "<unresolved>" in content)


def _unrecorded_marks(markdown: str) -> set[str | None]:
    """The questions of the regions the parser records no row for: an empty body and no stated
    content state. Such a region says the reader saw something there. None stands for one that
    names no question and is not plain text."""
    found: set[str | None] = set()
    for match in _REGION.finditer(markdown):
        attributes = _parse_region_attributes(match.group("header"))
        if match.group("body").strip() or "state" in attributes:
            continue
        question = attributes.get("question_id") or attributes.get("element_kind")
        if question or attributes.get("kind", "transcribed_text") != "transcribed_text":
            found.add(question or None)
    return found


@dataclass(frozen=True)
class _ReaderView:
    """One question as the reader saw it: a settled verdict (`answered`, or a reason), or None
    when every region it tagged is empty and the areas are still to be proved."""

    verdict: str | None
    region_ids: tuple[str, ...]


def _reader_view(question: str, rows: Sequence[Any],
                 entries: Mapping[str, Mapping[str, Any]],
                 unrecorded: set[str | None], declared: Sequence[str]) -> _ReaderView:
    tagged = [row for row in rows if row["element_kind"] == question]
    region_ids = tuple(row["region_id"] for row in tagged)
    readings = [_reading(row, entries.get(row["region_id"])) for row in tagged]
    if question in unrecorded:
        readings.append(CONTRADICTORY_READING)
    for unsettled in _UNSETTLED_READINGS:
        if unsettled in readings:
            return _ReaderView(unsettled, region_ids)
    if _CONTENT in readings:
        return _ReaderView(ANSWERED, region_ids)
    for reading in readings:
        if reading != _EMPTY:
            return _ReaderView(reading, region_ids)
    # Anywhere on the paper: which question an unattributed drawing answers is not known.
    if (unrecorded - set(declared)
            or any(_is_unattributed(row) for row in rows
                   if row["element_kind"] not in declared)):
        return _ReaderView(UNATTRIBUTED_CONTENT, region_ids)
    if not readings:
        return _ReaderView(AREA_NOT_LOCATED, region_ids)
    return _ReaderView(None, region_ids)


# --- evaluating one paper ----------------------------------------------------------------------------


@dataclass(frozen=True)
class EvaluatedAnswer:
    """One question's outcome before it is recorded."""

    question_id: str
    state: str
    reason: str | None
    region_ids: tuple[str, ...]
    areas: tuple[AnswerArea, ...]


@dataclass(frozen=True)
class AnswerEvaluation:
    """The outcome of every declared question on one document revision."""

    document_id: str
    package_version_id: str
    source_digest: str
    form_document_id: str | None
    thresholds: BlankEvidenceThresholds
    rule_enabled: bool
    answers: tuple[EvaluatedAnswer, ...]

    def confirmed_region_ids(self) -> frozenset[str]:
        """The answer regions of the questions proved empty."""
        return frozenset(region_id for answer in self.answers
                         if answer.state == CONFIRMED_BLANK for region_id in answer.region_ids)

    def is_complete_with_blanks(self) -> bool:
        """Whether some answer is proved empty and every other one has content: nothing about
        the paper is left unknown."""
        states = {answer.state for answer in self.answers}
        return CONFIRMED_BLANK in states and INDETERMINATE not in states

    def summary(self) -> dict[str, Any]:
        """Counts by state and reason, for the stage detail and the log: no ids, no text."""
        return {
            "rule_enabled": self.rule_enabled,
            "evidence_rule_version": evidence_rule_version(self.thresholds),
            "states": dict(sorted(Counter(a.state for a in self.answers).items())),
            "reasons": dict(sorted(Counter(
                a.reason for a in self.answers if a.reason is not None).items())),
        }


def declared_questions(package_catalog: Any, package_version: str) -> tuple[str, ...]:
    """The package's question ids, in the order the paper asks them (Q2 before Q10)."""
    ids = {row["question_id"] for row in package_catalog.criteria(package_version)
           if row["question_id"]}
    return tuple(sorted(ids, key=lambda question: [
        (0, int(part), "") if part.isdigit() else (1, 0, part)
        for part in re.split(r"(\d+)", question) if part]))


def evaluate_answers(handle: Any, blobs: Any, document_id: str, package_version: str,
                     package_catalog: Any, *, intake_successful: bool) -> AnswerEvaluation:
    """Decide every declared question's state on a stored document revision. It reads the stored
    rows and page pictures only, calls no model and writes nothing. A failed intake confirms no
    blank, and neither does a failure to check the evidence."""
    declared = declared_questions(package_catalog, package_version)
    document = handle.query(INGEST_STATEMENTS["select_document"], document_id=document_id)[0]
    rows = handle.query(INGEST_STATEMENTS["select_regions"], document_id=document_id)
    entries = {entry["region_id"]: entry for entry in _entries(document, "answer")}
    unrecorded = _unrecorded_marks(document["markdown"] or "")
    views = {question: _reader_view(question, rows, entries, unrecorded, declared)
             for question in declared}
    candidates = [question for question in declared if views[question].verdict is None]

    thresholds, enabled, form = BlankEvidenceThresholds(), False, None
    proofs: dict[str, str | None] = {}
    try:
        thresholds, enabled = _blank_evidence_thresholds(), _blank_rule_enabled()
        if not intake_successful:
            proofs = dict.fromkeys(candidates, INTAKE_NOT_SUCCESSFUL)
        elif not enabled:
            proofs = dict.fromkeys(candidates, RULE_NOT_ENABLED)
        elif candidates:
            form = _registered_form(handle, declared, thresholds)
            proofs = (dict.fromkeys(candidates, FORM_NOT_REGISTERED) if form is None else
                      dict.fromkeys(candidates, UNATTRIBUTED_CONTENT)
                      if _has_unprinted_words(handle, form, document, rows, declared) else
                      _prove_empty(candidates, form, document, entries, views, blobs,
                                   thresholds))
    except Exception as error:  # noqa: BLE001 -- any failure is "not known", never a blank
        LOGGER.warning("blank-answer evidence could not be evaluated: %s",
                       type(error).__name__)
        proofs = dict.fromkeys(candidates, EVALUATION_FAILED)

    pages = _pages(document)
    answers = []
    for question in declared:
        view = views[question]
        # A candidate without a proof entry is a failure to evaluate it, never a blank.
        verdict = (view.verdict if view.verdict is not None
                   else proofs.get(question, EVALUATION_FAILED) or CONFIRMED_BLANK)
        state = verdict if verdict in (ANSWERED, CONFIRMED_BLANK) else INDETERMINATE
        answers.append(EvaluatedAnswer(
            question_id=question, state=state,
            reason=verdict if state == INDETERMINATE else None,
            region_ids=view.region_ids,
            areas=_areas_of(view.region_ids, entries, pages)))
    return AnswerEvaluation(
        document_id=document_id, package_version_id=package_version,
        source_digest=source_digest(document),
        form_document_id=form.document_id if form is not None else None,
        thresholds=thresholds, rule_enabled=enabled, answers=tuple(answers))


def _areas_of(region_ids: Sequence[str], entries: Mapping[str, Mapping[str, Any]],
              pages: Mapping[int, Mapping[str, Any]]) -> tuple[AnswerArea, ...]:
    areas = []
    for region_id in region_ids:
        entry = entries.get(region_id)
        box = _box(entry) if entry is not None else None
        if entry is None or box is None:
            continue
        page = pages.get(int(entry["position"]), {})
        areas.append(AnswerArea(
            region_id=region_id, position=int(entry["position"]), page_no=int(entry["page_no"]),
            source_hash=entry["source_hash"], raster_hash=page.get("raster_hash"), box=box))
    return tuple(areas)


def _has_unprinted_words(handle: Any, form: _Form, document: Any, rows: Sequence[Any],
                         declared: Sequence[str]) -> bool:
    """Whether the reader wrote down anything outside the questions' regions that the form does
    not print on that page."""
    names = frozenset(
        " ".join(str(value).casefold().split())
        for row in handle.query(INGEST_STATEMENTS["select_roster_words"])
        for value in (row["full_name"], row["student_ref"]) if value and str(value).strip())
    return any(words - form.words.get(position, Counter())
               for position, words in
               _untagged_words(document, rows, declared, names).items())


def _prove_empty(candidates: Sequence[str], form: _Form, document: Any,
                 entries: Mapping[str, Mapping[str, Any]], views: Mapping[str, _ReaderView],
                 blobs: Any, thresholds: BlankEvidenceThresholds) -> dict[str, str | None]:
    """For each question the reader found empty: None when every one of its areas is proved
    empty, else the reason it is not."""
    proofs: dict[str, str | None] = {
        question: _unmatched_area(form.areas[question],
                                  [entries.get(rid) for rid in views[question].region_ids],
                                  thresholds)
        for question in candidates}
    if all(reason is not None for reason in proofs.values()):
        return proofs  # nothing left for the picture check to decide
    page_reason, area_reasons = _check_pages(form, _pages(document), blobs, thresholds)
    for question in candidates:
        if proofs[question] is not None:
            continue
        if page_reason is not None:
            proofs[question] = page_reason
            continue
        reasons = [area_reasons[(position, box)] for position, box in form.areas[question]]
        proofs[question] = next((reason for reason in reasons if reason is not None), None)
    return proofs


def _unmatched_area(expected: Sequence[tuple[int, Box]],
                    located: Sequence[Mapping[str, Any] | None],
                    thresholds: BlankEvidenceThresholds) -> str | None:
    """Why the reader's located areas are not exactly the form's, or None when they are."""
    remaining = list(expected)
    for entry in located:
        box = _box(entry) if entry is not None else None
        if entry is None or box is None:
            return AREA_NOT_LOCATED
        if not _confident(entry, thresholds):
            return AREA_UNREADABLE
        match = next((placed for placed in remaining
                      if placed[0] == int(entry["position"])
                      and _near(placed[1], box, thresholds.box_tolerance_px)), None)
        if match is None:
            return AREA_UNEXPECTED
        remaining.remove(match)
    return AREA_NOT_LOCATED if remaining else None


def _near(left: Box, right: Box, tolerance: int) -> bool:
    edges = ((left[0], right[0]), (left[1], right[1]),
             (left[0] + left[2], right[0] + right[2]), (left[1] + left[3], right[1] + right[3]))
    return all(abs(one - other) <= tolerance for one, other in edges)


def _check_pages(form: _Form, pages: Mapping[int, Mapping[str, Any]], blobs: Any,
                 thresholds: BlankEvidenceThresholds,
                 ) -> tuple[str | None, dict[tuple[int, Box], str | None]]:
    """Run the local image check over the whole paper. A paper whose pages are not the form's, or
    any page of which cannot be vouched for, proves no area empty: an answer may be on it."""
    if set(pages) != set(form.rasters):
        return PAGE_SET_MISMATCH, {}
    if blobs is None or any(not page.get("raster_hash") for page in pages.values()):
        return PAGE_IMAGE_NOT_RETAINED, {}
    reasons: dict[tuple[int, Box], str | None] = {}
    for position, page in sorted(pages.items()):
        boxes = [box for placements in form.areas.values()
                 for placed, box in placements if placed == position]
        try:
            check: PageCheck = check_page(
                blobs.get(form.rasters[position]), blobs.get(page["raster_hash"]), boxes,
                form.identity.get(position, ()), thresholds)
        except Exception as error:  # noqa: BLE001 -- an unreadable picture proves nothing
            LOGGER.warning("the local answer-area check failed: %s", type(error).__name__)
            return AREA_CHECK_FAILED, {}
        if check.reason is not None:
            return check.reason, {}
        reasons.update({(position, box): reason
                        for box, reason in zip(boxes, check.areas, strict=True)})
    return None, reasons


# --- recording and reading ---------------------------------------------------------------------------


def _fact_id(evaluation: AnswerEvaluation, question_id: str) -> str:
    """A fact's id, fixed by what it is about: this revision, package version and question."""
    about = json.dumps([evaluation.document_id, evaluation.package_version_id, question_id, None])
    return f"fact-{hashlib.sha256(about.encode('utf-8')).hexdigest()[:24]}"


def record_answer_facts(tx: Any, submission_id: str, evaluation: AnswerEvaluation,
                        recorded_at: str) -> None:
    """Record an evaluation's facts in the caller's transaction, the one that records the paper's
    gates: a fact and the intake it rests on are stored together or not at all."""
    rule_version = evidence_rule_version(evaluation.thresholds)
    thresholds = json.dumps(asdict(evaluation.thresholds), sort_keys=True)
    for position, answer in enumerate(evaluation.answers):
        tx.execute(INGEST_STATEMENTS["insert_answer_fact"],
                   fact_id=_fact_id(evaluation, answer.question_id),
                   document_id=evaluation.document_id,
                   submission_id=submission_id,
                   package_version_id=evaluation.package_version_id,
                   question_id=answer.question_id,
                   subpart=None,
                   position=position,
                   state=answer.state,
                   reason=answer.reason,
                   source_digest=evaluation.source_digest,
                   region_ids=json.dumps(list(answer.region_ids)),
                   areas=json.dumps([asdict(area) for area in answer.areas], sort_keys=True),
                   form_document_id=evaluation.form_document_id,
                   evidence_rule_version=rule_version,
                   thresholds=thresholds,
                   recorded_at=recorded_at)


def _fact(row: Any) -> AnswerFact:
    return AnswerFact(
        fact_id=row["fact_id"], submission_id=row["submission_id"],
        source_revision=row["document_id"], package_version_id=row["package_version_id"],
        question_id=row["question_id"], subpart=row["subpart"], state=row["state"],
        reason=row["reason"], source_digest=row["source_digest"],
        region_ids=tuple(json.loads(row["region_ids"])),
        areas=tuple(AnswerArea(**{**area, "box": tuple(area["box"])})
                    for area in json.loads(row["areas"])),
        evidence_rule_version=row["evidence_rule_version"])


def answer_facts(handle: Any, submission_id: str, source_revision: str,
                 package_version_id: str, *,
                 package_catalog: Any | None = None) -> tuple[AnswerFact, ...]:
    """The recorded facts of one paper's document revision under one package version, in question
    order (CT-INGEST-24).

    Only what was recorded for exactly this paper, this revision and this package version, on a
    source that still has the digest it was recorded with, is returned as recorded. Everything
    else answers one `indeterminate` fact per question with a named reason (CT-INGEST-26): a
    revision with no facts, another paper's revision, another package version, a source that no
    longer matches. Another revision's facts are never substituted. The questions are the
    package's when `package_catalog` is given, else those the paper has facts for; with neither
    there is nothing to name and the answer is empty."""
    recorded = [_fact(row) for row in handle.query(INGEST_STATEMENTS["select_answer_facts"],
                                                   submission_id=submission_id)]
    documents = handle.query(INGEST_STATEMENTS["select_document"], document_id=source_revision)
    document = documents[0] if documents else None
    mine = [fact for fact in recorded if fact.source_revision == source_revision]
    exact = [fact for fact in mine if fact.package_version_id == package_version_id]
    digest = source_digest(document) if document is not None else None

    if document is None or document["submission_id"] != submission_id:
        reason, digest = REVISION_MISMATCH, None
    elif not mine:
        reason = NO_RECORDED_EVIDENCE
    elif not exact:
        reason = PACKAGE_VERSION_MISMATCH
    elif any(fact.source_digest != digest for fact in exact):
        reason = SOURCE_MISMATCH
    else:
        return tuple(exact)

    questions = (declared_questions(package_catalog, package_version_id)
                 if package_catalog is not None else ())
    questions = questions or tuple(dict.fromkeys(fact.question_id for fact in recorded))
    return tuple(AnswerFact(
        fact_id=None, submission_id=submission_id, source_revision=source_revision,
        package_version_id=package_version_id, question_id=question, subpart=None,
        state=INDETERMINATE, reason=reason, source_digest=digest, region_ids=(), areas=(),
        evidence_rule_version=BLANK_EVIDENCE_RULE) for question in questions)


class AnswerFactsMixin:
    """The gateway's door to the recorded facts."""

    def answer_facts(self, submission_id: str, source_revision: str,
                     package_version_id: str) -> tuple[AnswerFact, ...]:
        """`answer_facts` over this gateway's class; the package bound at construction, when
        there is one, names the questions."""
        return answer_facts(self._handle, submission_id, source_revision, package_version_id,
                            package_catalog=self._package_catalog)


__all__ = [
    "ANSWERED",
    "ANSWER_STATES",
    "AnswerArea",
    "AnswerEvaluation",
    "AnswerFact",
    "AnswerFactsMixin",
    "BLANK_EVIDENCE_RULE",
    "CONFIRMED_BLANK",
    "EvaluatedAnswer",
    "INDETERMINATE",
    "answer_area_entries",
    "answer_facts",
    "blank_rule_version",
    "declared_questions",
    "evaluate_answers",
    "evidence_rule_version",
    "record_answer_facts",
    "source_digest",
]
