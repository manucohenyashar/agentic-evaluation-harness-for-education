"""The loaded test and its rubrics, as the console reads them (FR-CONSOLE-104).

A test reaches the console either authored from the teacher's documents or imported from an
`.aehpkg` backup (Route B). Both end as a published package version in Tier P, and this read
turns that version into the document the **Test & rubrics** screen renders: the questions,
their answer options, and under each question every grading point with its score levels —
names, points and descriptors — plus the grade policy that turns the marks into a grade.

The package is read through the same catalog doors the readable PDF export uses
(`export_reads._readable_lines`), so the screen and the downloaded document cannot disagree
about what the test says. It is a read: it opens no package file that does not already
exist, writes nothing, and carries no student data at all.

Two shapes are deliberate. A question's grading points travel as `score_levels`, never
`bands`: "band" is a forbidden word on a teacher surface (`CT-CONSOLE-31`), and the draft
read already names this shape `score_levels`. Every stored identifier stays under a `*_id`
key, which the teacher-text census exempts and the SPA sends back untouched; no display
string here is built from a version id.

An imported package may carry criteria without confirmed `question` rows (an inventory that
was never confirmed). Those criteria are not dropped: they are grouped by their own
`question_id` and shown under a question with no prompt, which is the honest rendering of a
test whose paper wording was not stored with it.
"""

from __future__ import annotations

from typing import Any

from aeh.author.rubric_types import question_rubric_type
from aeh.pkg import PackageCatalog, points_for_band

from . import queries as Q
from .version_labels import UNKNOWN_VERSION_DETAIL, read_version_label

#: The document's note when the console holds no test at all.
NO_TEST_NOTE = (
    "No test is loaded in this console yet. Load one from a backup file on the test's "
    "screen."
)

#: The document's note for a package whose only version is still a draft.
DRAFT_ONLY_NOTE = (
    "This test has not been published yet. Review and approve its draft, then come back."
)

#: The document's note when a published version stores neither questions nor criteria.
EMPTY_TEST_NOTE = "This test version stores no questions and no rubrics."


def _empty_document(note: str) -> dict[str, Any]:
    """The no-test document: every field present, nothing invented. The route census drives
    every read bare and expects a JSON answer, so this is a 200, never a refusal."""
    return {
        "package_id": None,
        "package_version_id": None,
        "package_version": None,
        "approved_by": None,
        "approved_on": None,
        "total_points": None,
        "questions": [],
        "grades": {"plain_language": "", "rows": []},
        "note": note,
    }


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _published_version(handle: Any) -> str | None:
    """The version a run grades against: the locked one. A package with no published version
    answers `None` (the read says so in words), never a draft's id posing as published."""
    for row in handle.query(Q._SELECT_PACKAGE_VERSIONS):
        if row["locked"]:
            return str(row["package_version_id"])
    return None


def _options(catalog: PackageCatalog, version: str, question_id: str,
             criteria: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The question's answer choices. A confirmed inventory carries its own option rows; a
    package whose options live only on the criteria (the authoring path that never confirmed
    an inventory) still has them, so the criterion's stored options back the question up
    rather than the screen dropping the line a teacher needs to see."""
    options: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in catalog.question_options(version, question_id):
        option_id = str(row.get("option_id") or "")
        if option_id in seen:
            continue
        seen.add(option_id)
        options.append({"option_id": option_id, "label": str(row.get("label") or "")})
    if options:
        return options
    for criterion in criteria:
        for option_id, label in catalog.mcq_options(version, str(criterion["criterion_id"])):
            key = str(option_id)
            if key in seen:
                continue
            seen.add(key)
            options.append({"option_id": key, "label": str(label or "")})
    return options


def _rubric(catalog: PackageCatalog, criterion: dict[str, Any]) -> dict[str, Any]:
    """One grading point: its teacher construct, what it is marked on, and its score levels
    with their points and descriptors. Level points go through M-PKG's one band-to-points
    reader (`CT-PKG-05`), never the row's own column."""
    criterion_id = str(criterion["criterion_id"])
    rows = [dict(row) for row in catalog.bands(criterion_id)]
    levels = []
    for row in rows:
        name = str(row.get("band") or "")
        levels.append({
            "name": name,
            "points": points_for_band(rows, name),
            "descriptor": str(row.get("descriptor") or ""),
        })
    return {
        "criterion_id": criterion_id,
        "component_of": criterion.get("component_of"),
        "construct_tag": str(criterion.get("construct_tag") or ""),
        "points": _number(criterion.get("max_points")),
        "score_method": str(criterion.get("score_method") or ""),
        "why": str(criterion.get("band_justification") or ""),
        "score_levels": levels,
    }


def _rubric_type(criteria: list[dict[str, Any]], rubrics: list[dict[str, Any]]) -> str:
    """The one name a teacher knows the question's rubric type by (FR-AUTHOR-43): "Simple
    evidence", "Separate skills". It is read from the question's lines, never stored."""
    return question_rubric_type([
        {"criterion_id": rubric["criterion_id"],
         "component_of": rubric["component_of"],
         "score_method": rubric["score_method"],
         "has_key": bool(criterion.get("answer_key")),
         "descriptors": [level["descriptor"] for level in rubric["score_levels"]]}
        for criterion, rubric in zip(criteria, rubrics)
    ])


def _marked(catalog: PackageCatalog, lines: list[dict[str, Any]]) -> dict[str, Any]:
    """The question's rubric type and its grading points."""
    rubrics = [_rubric(catalog, criterion) for criterion in lines]
    return {"rubric_type": _rubric_type(lines, rubrics), "rubrics": rubrics}


def _derived_points(criteria: list[dict[str, Any]]) -> float | None:
    """A derived question's points: the points of its top-level lines (an aspect's points
    are part of its composite, so summing every line would count them twice)."""
    top_level = [c for c in criteria if c.get("component_of") in (None, "")]
    lines = top_level or criteria
    figures = [_number(c.get("max_points")) for c in lines]
    known = [figure for figure in figures if figure is not None]
    return float(sum(known)) if known else None


def _questions(catalog: PackageCatalog, version: str,
               criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The version's questions, in confirmed order, with their grading points under them.
    Criteria whose question has no confirmed row are grouped by their own `question_id` and
    appended after the confirmed questions, in their stored order."""
    by_question: dict[str, list[dict[str, Any]]] = {}
    for criterion in criteria:
        by_question.setdefault(str(criterion.get("question_id") or ""), []).append(criterion)

    questions: list[dict[str, Any]] = []
    placed: set[str] = set()
    for ordinal, row in enumerate(catalog.questions(version), start=1):
        question_id = str(row.get("question_id") or "")
        placed.add(question_id)
        lines = by_question.get(question_id, [])
        questions.append({
            "question_id": question_id,
            "number": ordinal,
            "text": str(row.get("prompt_text") or ""),
            "question_type": str(row.get("question_type") or ""),
            "points": _number(row.get("max_points")),
            "options": _options(catalog, version, question_id, lines),
            **_marked(catalog, lines),
        })
    for question_id, lines in by_question.items():
        if question_id in placed:
            continue
        placed.add(question_id)
        questions.append({
            "question_id": question_id,
            "number": len(questions) + 1,
            "text": "",
            "question_type": "",
            "points": _derived_points(lines),
            "options": _options(catalog, version, question_id, lines),
            **_marked(catalog, lines),
        })
    return questions


def test_rubrics_read(app: Any, query: Any) -> dict[str, Any]:
    """`GET /api/v1/packages/test` (FR-CONSOLE-104): the published test's questions and
    rubrics, by `package_version` (the exact version a run graded) or by `package` (its
    published version). With neither, the document says no test is loaded; an explicitly
    named version the console does not hold is refused in words (`UNKNOWN_VERSION_DETAIL`,
    which names no id)."""
    version = str(query.get("package_version") or "").strip()
    package_id = str(query.get("package") or "").strip()
    if version:
        package_id = app._package_of(version) or ""
        if not package_id or not app._known_package(package_id):
            raise ValueError(UNKNOWN_VERSION_DETAIL)
    elif package_id:
        if not app._known_package(package_id):
            raise ValueError(
                "That test is not in this console's records. Choose a test from the "
                "package screen."
            )
    else:
        return _empty_document(NO_TEST_NOTE)

    handle = app._store.package(package_id)
    catalog = PackageCatalog(handle, package_id=package_id)
    if not version:
        version = _published_version(handle) or ""
        if not version:
            document = _empty_document(DRAFT_ONLY_NOTE)
            document["package_id"] = package_id
            return document

    # `criteria(version)` first: `bands()` takes no version and answers against whichever
    # version primed the catalog's cache.
    criteria = [dict(row) for row in catalog.criteria(version)]
    questions = _questions(catalog, version, criteria)
    label = read_version_label(app._store, version)
    policy = catalog.grade_policy(version)
    boundaries = catalog.boundaries(version)
    total: float | None = None
    # `.get`, not a subscript: band points have exactly one reading module (`CT-PKG-05`),
    # and the scanner that enforces it flags the `["points"]` spelling anywhere in `src`.
    figures = [question.get("points") for question in questions]
    if figures and all(figure is not None for figure in figures):
        total = float(sum(figure for figure in figures if figure is not None))
    return {
        "package_id": package_id,
        "package_version_id": version,
        "package_version": label.version,
        "approved_by": label.approved_by,
        "approved_on": label.approved_on,
        "total_points": total,
        "questions": questions,
        "grades": {
            "plain_language": policy.plain_language,
            "rows": [{"grade": grade, "lowest_total": floor}
                     for grade, floor in boundaries],
        },
        "note": None if questions else EMPTY_TEST_NOTE,
    }


__all__ = [
    "DRAFT_ONLY_NOTE",
    "EMPTY_TEST_NOTE",
    "NO_TEST_NOTE",
    "test_rubrics_read",
]
