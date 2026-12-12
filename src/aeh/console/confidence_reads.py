"""Confidence on every graded cell, and the two answer-level reads (FR-CONSOLE-106…109, #1054).

`cell_facts` is the one place a run's graded cells get their confidence explanation
(`confidence_basis`, FR-CONSOLE-107), their confirmed-by-you state (`teacher_action`, the
teacher's name and time, and `confidence_before_review`, FR-CONSOLE-108), their graders with each
grader's own confidence, and their band. The results, student, review-queue, grades-by-question
and AI-decisions reads all take these fields from here, so they cannot disagree.

Everything is read from stored rows (ADR-73): the aggregate's row, the scoring work units with
their verdicts and decision pre-screens, the review labels and the grade ledger's amendments. The
band is `aeh.agg.confidence_band` through `screen_reads._band_context` (FR-CONSOLE-110). The
stored confidence is never rewritten: a teacher's decision is shown beside it.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .settings import ui_page_size

#: The AI-decisions lenses (FR-UI-96), in the order the view lists them.
LENSES: tuple[str, ...] = ("disagreed", "low", "changed", "no_paper", "agreed")

#: The grades-by-question filters (FR-UI-97) besides `level:<name>`.
QUESTION_FILTERS: tuple[str, ...] = ("all", "disputed", "low", "hard_to_read", "changed")

#: What each cap that bound a confidence means, in the teacher's words (never the code).
CAP_TEXT: dict[str, str] = {
    "spans_verified": "The quoted words could not be found in the answer.",
    "evidence_present": "No evidence for this part was found in the answer.",
    "sufficiency_flag": "The evidence may not be enough to judge.",
    "ocr_overlap_risk": "The handwriting reading is uncertain.",
    "described_evidence": "The grader described the evidence instead of quoting it.",
    "extractor_disagreement": "Two readings of the answer did not match.",
}
CAP_TEXT_OTHER = "A safety limit lowered this confidence."

#: The lens words a search may use (ADR-73's deterministic parser).
LENS_WORDS: dict[str, str] = {
    "disagreed": "disagreed", "disagree": "disagreed", "disagreement": "disagreed",
    "disputed": "disagreed", "split": "disagreed",
    "low": "low", "unsure": "low",
    "changed": "changed", "change": "changed", "overridden": "changed",
    "agreed": "agreed", "unanimous": "agreed",
}
_STOPWORDS = frozenset({
    "a", "an", "and", "answer", "answers", "are", "by", "confidence", "for", "from", "graders",
    "grader", "in", "is", "of", "on", "show", "the", "to", "were", "where", "which", "with",
    "who", "all",
})

_RUN_SOURCES_SQL = (
    "SELECT w.work_id, w.submission_id, w.criterion_id, v.judge_id AS verdict_judge, v.band, "
    "v.self_confidence, v.cited_spans, v.scoring_engine, v.uncited, "
    "p.outcome AS prescreen_outcome, p.argmax_band, p.gate_confidence "
    "FROM work_unit w "
    "LEFT JOIN verdict v ON v.work_id = w.work_id "
    "LEFT JOIN decision_prescreen p ON p.work_id = w.work_id "
    "WHERE w.run_id = :run_id AND w.stage = 'score' ORDER BY w.work_id"
)

_RUN_SCORES_SQL = (
    "SELECT * FROM criterion_score WHERE run_id = :run_id "
    "ORDER BY criterion_id, submission_id"
)

_READING_SQL = (
    "SELECT d.submission_id, MIN(r.ocr_conf) AS reading FROM document_region r "
    "JOIN document d ON d.document_id = r.document_id "
    "WHERE r.ocr_conf IS NOT NULL GROUP BY d.submission_id"
)

_PAPERS_SQL = "SELECT DISTINCT submission_id FROM document"

_LABELS_SQL = (
    "SELECT score_id, label_type, actor, timestamp, system_band FROM label "
    "WHERE run_id = :run_id AND label_type != 'blind' ORDER BY rowid"
)


def _get(row: Any, name: str) -> Any:
    try:
        return row[name]
    except (KeyError, IndexError, TypeError):
        return None


def _float(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _quotes(raw: Any) -> list[str]:
    try:
        spans = json.loads(str(raw)) if raw else []
    except ValueError:
        return []
    out: list[str] = []
    for span in spans if isinstance(spans, list) else []:
        text = str(span.get("text") or "") if isinstance(span, dict) else str(span or "")
        text = text.strip()
        if text and text not in out:
            out.append(text)
    return out


def _caps(raw: Any) -> list[str]:
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("utf-8")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    return [str(code) for code in raw] if isinstance(raw, (list, tuple)) else []


def _query(handle: Any, sql: str, **params: Any) -> list[Any]:
    try:
        return list(handle.query(sql, **params))
    except Exception:  # noqa: BLE001 — a ledger without the table answers nothing
        return []


def _graders_of(rows: list[Any]) -> tuple[list[dict[str, Any]], list[bool], list[str]]:
    """Each grader that decided the cell — an AI judge's verdict with its `self_confidence`, or
    the decision engine's accepted decision with its gate — plus the verdicts' uncited marks and
    the quotes they cited."""
    registry: dict[str, str] = {}
    graders: list[dict[str, Any]] = []
    uncited: list[bool] = []
    quotes: list[str] = []
    for row in rows:
        engine = str(_get(row, "scoring_engine") or "")
        if _get(row, "band") is not None:
            jev = engine == "decision"
            confidence = _float(_get(row, "self_confidence"))
            if confidence is None and jev:
                confidence = _float(_get(row, "gate_confidence"))
            if jev:
                name = "Jev"
            else:
                judge = str(_get(row, "verdict_judge") or "")
                name = registry.setdefault(judge, f"Grader {len(registry) + 1}")
            graders.append({"grader": name, "source": "jev" if jev else "ai",
                            "band": str(row["band"]), "confidence": confidence})
            uncited.append(bool(_get(row, "uncited")))
            for text in _quotes(_get(row, "cited_spans")):
                if text not in quotes:
                    quotes.append(text)
        elif str(_get(row, "prescreen_outcome") or "") == "accepted":
            band = _get(row, "argmax_band")
            graders.append({"grader": "Jev", "source": "jev",
                            "band": None if band in (None, "") else str(band),
                            "confidence": _float(_get(row, "gate_confidence"))})
    return graders, uncited, quotes


def cell_facts(app: Any, run_row: Any) -> dict[tuple[str, str], dict[str, Any]]:
    """Per (submission, criterion) of one run: the fields FR-CONSOLE-106…110 add to a graded
    cell. An unreadable ledger answers `{}`; a read then serves its cells without them."""
    from .screen_reads import _amendments_of_run, _band_context

    if run_row is None:
        return {}
    run_id = str(run_row["run_id"])
    try:
        handle = app._store.cohort(str(run_row["cohort_id"]))
    except Exception:  # noqa: BLE001 — no ledger, no cells
        return {}
    scores = _query(handle, _RUN_SCORES_SQL, run_id=run_id)
    if not scores:
        return {}
    band_of = _band_context(app, run_row)
    sources: dict[tuple[str, str], list[Any]] = {}
    for row in _query(handle, _RUN_SOURCES_SQL, run_id=run_id):
        sources.setdefault((str(row["submission_id"]), str(row["criterion_id"])), []).append(row)
    reading = {str(row["submission_id"]): _float(row["reading"])
               for row in _query(handle, _READING_SQL)}
    labels: dict[str, list[Any]] = {}
    try:
        for row in app._store.durable().query(_LABELS_SQL, run_id=run_id):
            labels.setdefault(str(row["score_id"]), []).append(row)
    except Exception:  # noqa: BLE001 — no labels stored yet: nothing was reviewed
        labels = {}
    amendments = _amendments_of_run(handle, run_id)

    facts: dict[tuple[str, str], dict[str, Any]] = {}
    for row in scores:
        submission_id, criterion_id = str(row["submission_id"]), str(row["criterion_id"])
        key = (submission_id, criterion_id)
        graders, uncited, quotes = _graders_of(sources.get(key, []))
        stored_confidence = _float(_get(row, "confidence"))
        cell_labels = labels.get(f"{submission_id}:{criterion_id}", [])
        # The AI's own level: a review rewrites the row's band, the label keeps the system's.
        ai_band = str((_get(cell_labels[0], "system_band") if cell_labels else None)
                      or _get(row, "band") or "")
        judge_count = _get(row, "judge_count")
        confidences = [g["confidence"] for g in graders if g["confidence"] is not None]
        caps = _caps(_get(row, "caps_fired"))
        events: list[tuple[str, str, str]] = []  # (action, teacher, at), oldest first
        for label in cell_labels:
            action = "accepted" if str(label["label_type"]) == "accept" else "changed"
            events.append((action, str(label["actor"] or ""), str(label["timestamp"] or "")))
        for entry in amendments.get(submission_id, []):
            if str(entry.get("criterion_id") or "") == criterion_id:
                events.append(("changed", str(entry.get("actor") or ""),
                               str(entry.get("at") or "")))
        changes = sum(1 for event in events if event[0] == "changed")
        if events:
            action = "changed" if changes else "accepted"
            _kind, teacher, at = events[-1]
        else:
            action, teacher, at = None, None, None
        facts[key] = {
            "graders": graders,
            "quotes": quotes,
            "confidence": stored_confidence,
            "confidence_band": band_of(row),
            "confidence_basis": {
                "graders_agreed": sum(1 for g in graders if g["band"] == ai_band),
                "graders_total": int(judge_count) if judge_count is not None else len(graders),
                "grader_confidence_min": min(confidences) if confidences else None,
                "grader_confidence_max": max(confidences) if confidences else None,
                "evidence_quoted": bool(uncited) and not any(uncited),
                "reading_confidence": reading.get(submission_id),
                "caps_fired": [CAP_TEXT.get(code, CAP_TEXT_OTHER) for code in caps],
                "override_history": changes,
                # The panel's agreement before any cap: with the caps above it reproduces the
                # stored confidence (the cell's figure is the lowest of the two, NFR-AGG-04).
                "confidence_base": _float(_get(row, "confidence_base")),
            },
            "teacher_action": action,
            "teacher_name": teacher,
            "teacher_action_at": at,
            # FR-CONSOLE-108: the AI's figure, which the decision never overwrites.
            "confidence_before_review": stored_confidence if action else None,
            "hard_to_read": bool(_get(row, "ocr_overlap_risk"))
            or bool(_get(row, "extractor_disagreement")),
        }
    return facts


#: The fields a grade read takes from `cell_facts` onto each of its cells.
CELL_FIELDS: tuple[str, ...] = (
    "confidence_band", "confidence_basis", "teacher_action", "teacher_name",
    "teacher_action_at", "confidence_before_review",
)


def with_facts(cell: dict[str, Any], fact: dict[str, Any] | None) -> dict[str, Any]:
    """Add FR-CONSOLE-107/108/110's fields to one cell of a grade read, in place."""
    for name in CELL_FIELDS:
        cell[name] = None if fact is None else fact[name]
    return cell


# --- the shared row builder ------------------------------------------------------------------


def _answer_rows(app: Any, run_row: Any) -> list[dict[str, Any]]:
    """One row per graded answer of the run, as both answer-level reads serve it."""
    from .screen_reads import (
        _CELL_ROWS_SQL,
        _amendments_of_run,
        _declared_scales,
        _grading_point_labels,
        _question_shape,
        _roll_cells,
        _roster_names,
        run_grade_records,
    )

    facts = cell_facts(app, run_row)
    if not facts:
        return []
    run_id = str(run_row["run_id"])
    handle = app._store.cohort(str(run_row["cohort_id"]))
    scales = _declared_scales(app, run_row)
    labels = _grading_point_labels(app, run_row)
    _questions, line_question = _question_shape(app, run_row, scales)
    scores = _query(handle, _RUN_SCORES_SQL, run_id=run_id)
    roll = _roll_cells(
        _query(handle, _CELL_ROWS_SQL, run_id=run_id, cohort_id=str(run_row["cohort_id"])),
        _amendments_of_run(handle, run_id), scales)
    names = _roster_names(handle)
    refs = {str(r["submission_id"]): str(r["student_ref"])
            for r in _query(handle, "SELECT submission_id, student_ref FROM submission")}
    papers = {str(r["submission_id"]) for r in _query(handle, _PAPERS_SQL)}
    # FR-CONSOLE-89: while the blind draw is open, a drawn answer stays in the rows (the counts
    # stay whole) but matches no lens or filter — membership would give its level away — and
    # its line fields are held back by the read's held-back pass.
    from .held_back import drawn_lines

    drawn = drawn_lines(app, run_id)
    drawn_cells = drawn.cells if drawn is not None else frozenset()
    # The submission's grade state (what "finalized" means for the Change-the-grade control);
    # a cell's own `state` is only its criterion's. An unreadable ledger answers none.
    try:
        grade_states = {str(r["submission_id"]): str(r["state"] or "")
                        for r in run_grade_records(app._store, run_id)}
    except Exception:  # noqa: BLE001 — an unreadable grade ledger is not the cells'
        grade_states = {}
    rows: list[dict[str, Any]] = []
    for score in scores:
        key = (str(score["submission_id"]), str(score["criterion_id"]))
        fact = facts.get(key)
        if fact is None:
            continue
        cell = roll.get(key[0], {}).get(key[1], {})
        ref = refs.get(key[0])
        graders = fact["graders"]
        bands = {g["band"] for g in graders if g["band"] is not None}
        row = {
            "run_id": run_id,
            "package_version_id": str(run_row["package_version_id"]),
            "submission_id": key[0],
            "criterion_id": key[1],
            "grade_state": grade_states.get(key[0]),
            "student_ref": ref,
            "full_name": names.get(ref) if ref is not None else None,
            "question_id": line_question.get(key[1]),
            "question_label": labels.get(key[1], key[1]),
            "criterion_label": key[1],
            "quotes": list(fact["quotes"]),
            "criterion_band": str(cell.get("band") or score["band"]),
            "graders": graders,
            "votes": [g["band"] for g in graders],
            "confidence": fact["confidence"],
            "state": str(score["state"] or ""),
            "routing": str(score["routing"] or ""),
            **{name: fact[name] for name in CELL_FIELDS},
        }
        disagreed = len(bands) > 1
        row["_lenses"] = {
            "disagreed": disagreed,
            "low": fact["confidence_band"] == "low",
            "changed": fact["teacher_action"] == "changed",
            "no_paper": key[0] not in papers,
            "agreed": len(graders) >= 2 and not disagreed,
        }
        row["_hard_to_read"] = fact["hard_to_read"] or (
            fact["confidence_basis"]["reading_confidence"] is not None
            and fact["confidence_basis"]["reading_confidence"] < 0.6)
        row["_drawn"] = key in drawn_cells
        if row["_drawn"]:
            row["_lenses"] = {name: False for name in row["_lenses"]}
            row["_hard_to_read"] = False
        rows.append(row)
    return rows


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if not k.startswith("_")}


def _page(rows: list[dict[str, Any]], query: Any) -> tuple[list[dict[str, Any]], str | None]:
    raw = str(query.get("cursor") or "")
    try:
        start = int(raw) if raw else 0
    except ValueError as error:
        raise ValueError("the cursor is not one this read gave") from error
    if start < 0:
        raise ValueError("the cursor is not one this read gave")
    size = ui_page_size()
    page = rows[start:start + size]
    return page, (str(start + size) if start + size < len(rows) else None)


# --- the deterministic query parser (ADR-73) ---------------------------------------------------


def parse_query(q: str, *, questions: list[str], students: list[str], levels: list[str],
                criteria: list[str]) -> list[dict[str, str]]:
    """The chips a free-text search is read as: questions, lenses, students, levels and
    criteria named in the teacher's own words, anything else as one plain text filter. Rule-based
    and offline: no model is asked."""
    text = str(q or "")[:1000].strip()
    if not text:
        return []
    chips: list[dict[str, str]] = []
    # Keep the teacher's own casing: a query the parser cannot read is shown back as plain
    # text exactly as it was typed (TC-CONSOLE-127's "Q9" chip).
    rest = text

    def take(kind: str, value: str, pattern: str) -> None:
        nonlocal rest
        found = re.search(pattern, rest, re.IGNORECASE)
        if found and not any(c["kind"] == kind and c["value"] == value for c in chips):
            chips.append({"kind": kind, "value": value})
            rest = rest[:found.start()] + " " + rest[found.end():]

    for phrase, lens in (("no paper", "no_paper"), ("low confidence", "low"),
                         ("all agreed", "agreed")):
        take("lens", lens, re.escape(phrase))
    for question in questions:
        take("question", question, rf"\b{re.escape(question)}\b")
    for student in students:
        parts = [student] + student.split()
        for part in parts:
            if len(part) > 1 and re.search(rf"\b{re.escape(part)}\b", rest,
                                           re.IGNORECASE):
                take("student", student, rf"\b{re.escape(part)}\b")
                break
    for level in sorted(levels, key=len, reverse=True):
        take("level", level, rf"\b{re.escape(level)}\b")
    # A teacher names a criterion by its distinctive opening words, not its whole label:
    # "Partial on uses evidence" finds "Uses evidence from the text". Match the full name
    # first, then the longest prefix of at least two words; the chip always carries the
    # criterion's full label.
    for name in sorted(criteria, key=len, reverse=True):
        if not name:
            continue
        words = name.split()
        prefixes = [name] + [" ".join(words[:count]) for count in range(len(words) - 1, 1, -1)]
        for prefix in prefixes:
            found = re.search(rf"\b{re.escape(prefix)}\b", rest, re.IGNORECASE)
            if found is None:
                continue
            rest = rest[:found.start()] + " " + rest[found.end():]
            if not any(c["kind"] == "criterion" and c["value"] == name for c in chips):
                chips.append({"kind": "criterion", "value": name})
            break
    for word, lens in LENS_WORDS.items():
        take("lens", lens, rf"\b{re.escape(word)}\b")
    left = [word for word in re.findall(r"[\w'-]+", rest)
            if word.lower() not in _STOPWORDS]
    if left:
        chips.append({"kind": "text", "value": " ".join(left)})
    return chips


def _matches(row: dict[str, Any], chip: dict[str, str]) -> bool:
    # FR-CONSOLE-89: a drawn line matches no search. Its blanked fields are exactly what a
    # level or free-text chip would read (and what the map's match outline would reveal), so
    # it is excluded here even though it stays in the rows and the totals.
    if row.get("_drawn"):
        return False
    kind, value = chip["kind"], chip["value"]
    if kind == "question":
        return row["question_id"] == value or row["question_label"] == value
    if kind == "lens":
        return bool(row["_lenses"].get(value))
    if kind == "student":
        return row["full_name"] == value
    if kind == "level":
        return str(row["criterion_band"]).lower() == value.lower()
    if kind == "criterion":
        return row["criterion_id"] == value or row["criterion_label"] == value
    haystack = " ".join(str(part) for part in (
        row["full_name"], row["question_label"], row["criterion_label"], row["criterion_band"],
        *row["quotes"])).lower()
    return all(word in haystack for word in value.lower().split())


def _outcome(row: dict[str, Any]) -> str:
    if row["_drawn"]:
        return "hidden"
    if row["teacher_action"]:
        return str(row["teacher_action"])
    if row["_lenses"]["disagreed"]:
        return "disagreed"
    if row["confidence_band"] == "low":
        return "low"
    return "final" if row["state"] == "final" and row["routing"] != "queued" else "not_final"


# --- the two reads -----------------------------------------------------------------------------


def _scope_runs(console: Any, app: Any, run_row: Any, scope: str) -> list[Any]:
    if scope == "run":
        return [run_row]
    from .queries import _SELECT_RUNS_ALL

    try:
        runs = list(app._read_cohort_files(_SELECT_RUNS_ALL, []))
    except Exception:  # noqa: BLE001 — the run alone, when the others cannot be listed
        return [run_row]
    if scope == "test":
        version = str(run_row["package_version_id"])
        runs = [r for r in runs if str(r["package_version_id"]) == version]
    return runs


def ai_decisions_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """FR-CONSOLE-106: the answer-level AI decisions for one run, its test, or the whole term.
    `total` counts what matches the search, the criterion and the lens; `lens_counts` count each
    lens over the search; `map` covers every answer in scope, marking the matches. No consent
    filter is applied (as FR-CONSOLE-78)."""
    from .screen_reads import _run_row_of

    scope = str(query.get("scope") or "run")
    if scope not in ("run", "test", "term"):
        raise ValueError("scope must be one of run, test or term")
    lens = str(query.get("lens") or "")
    if lens and lens not in LENSES:
        raise ValueError(f"lens must be one of {', '.join(LENSES)}")
    empty = {"scope": scope, "rows": [], "next_cursor": None, "total": 0, "scope_total": 0,
             "unreadable_runs": 0,
             "interpretation": [], "lens_counts": {name: 0 for name in LENSES}, "map": []}
    run_row = _run_row_of(console, app, query)
    if run_row is None:
        return {"run_id": None, **empty}
    rows: list[dict[str, Any]] = []
    unreadable = 0
    for run in _scope_runs(console, app, run_row, scope):
        try:
            rows.extend(_answer_rows(app, run))
        except Exception:  # noqa: BLE001 — an unreadable run is left out and counted
            unreadable += 1
    rows.sort(key=lambda r: (r["criterion_id"], str(r["full_name"] or ""), r["submission_id"],
                             r["run_id"]))
    chips = parse_query(
        str(query.get("q") or ""),
        questions=sorted({str(r["question_id"]) for r in rows if r["question_id"]}),
        students=sorted({str(r["full_name"]) for r in rows if r["full_name"]}),
        # FR-CONSOLE-89: a drawn line's level is not in the parser's vocabulary either. If it
        # were, naming that level would produce a level chip — revealing that some held-back
        # answer holds it, even though no row matches.
        levels=sorted({str(r["criterion_band"]) for r in rows if not r["_drawn"]}),
        criteria=[])
    criterion = str(query.get("criterion") or "")
    searched = [r for r in rows if all(_matches(r, chip) for chip in chips)
                and (not criterion or r["criterion_id"] == criterion)]
    lens_counts = {name: sum(1 for r in searched if r["_lenses"][name]) for name in LENSES}
    matching = [r for r in searched if not lens or r["_lenses"][lens]]
    matched = {(r["run_id"], r["submission_id"], r["criterion_id"]) for r in matching}
    page, next_cursor = _page(matching, query)
    return {
        "run_id": str(run_row["run_id"]),
        "package_version_id": str(run_row["package_version_id"]),
        "scope": scope,
        "rows": [_public(r) for r in page],
        "next_cursor": next_cursor,
        "total": len(matching),
        "scope_total": len(rows),
        # Stage-level observability: a run in scope whose rows could not be read is named
        # by count, never silently dropped from the totals.
        "unreadable_runs": unreadable,
        "interpretation": chips,
        "lens_counts": lens_counts,
        # The carrying labels travel with each cell so the whole-scope overview map can name
        # its columns and rows without a second read of the paged answer list (FR-UI-96).
        "map": [{"run_id": r["run_id"],
                 "package_version_id": r["package_version_id"],
                 "submission_id": r["submission_id"],
                 "criterion_id": r["criterion_id"],
                 "full_name": r["full_name"], "question_label": r["question_label"],
                 "outcome_code": _outcome(r),
                 "match": (r["run_id"], r["submission_id"], r["criterion_id"]) in matched}
                for r in rows],
    }


def _filter_test(name: str, row: dict[str, Any]) -> bool:
    if name == "all":
        return True
    if row["_drawn"] and name in QUESTION_FILTERS or (row["_drawn"] and name.startswith("level:")):
        return False
    if name == "disputed":
        return row["_lenses"]["disagreed"]
    if name == "low":
        return row["_lenses"]["low"]
    if name == "hard_to_read":
        return row["_hard_to_read"]
    if name == "changed":
        return row["_lenses"]["changed"]
    if name.startswith("level:"):
        return str(row["criterion_band"]) == name[len("level:"):]
    raise ValueError(f"filter must be one of {', '.join(QUESTION_FILTERS)} or level:<level>")


def _flags(row: dict[str, Any]) -> list[str]:
    return [name for name in ("disputed", "low", "hard_to_read", "changed")
            if _filter_test(name, row)]


def question_results_read(console: Any, app: Any, query: Any) -> dict[str, Any]:
    """FR-CONSOLE-109: one row per answer to one question — the same level, confidence, band and
    state as the results read's cells — with the level distribution and the filter counts."""
    from .screen_reads import _declared_scales, _question_shape, _run_row_of

    run_row = _run_row_of(console, app, query)
    if run_row is None:
        return {"run_id": None, "question": None, "questions": [], "rows": [],
                "next_cursor": None, "distribution": {}, "filter_counts": {"all": 0}}
    scales = _declared_scales(app, run_row)
    questions, line_question = _question_shape(app, run_row, scales)
    every = _answer_rows(app, run_row)
    question = str(query.get("question") or "") or (
        str(questions[0]["question_id"]) if questions else "")
    rows = [r for r in every if r["question_id"] == question]
    levels: list[str] = []
    for line, owner in sorted(line_question.items()):
        if owner == question:
            for name, _points in scales.get(line, []):
                if name not in levels:
                    levels.append(name)
    distribution = {name: 0 for name in levels}
    for row in rows:
        distribution[str(row["criterion_band"])] = distribution.get(
            str(row["criterion_band"]), 0) + 1
    names = list(QUESTION_FILTERS) + [f"level:{name}" for name in distribution]
    filter_counts = {name: sum(1 for r in rows if _filter_test(name, r)) for name in names}
    wanted = str(query.get("filter") or "all")
    shown = [r for r in rows if _filter_test(wanted, r)]
    page, next_cursor = _page(shown, query)
    return {
        "run_id": str(run_row["run_id"]),
        "question": question,
        "questions": [
            {"question_id": str(q["question_id"]), "label": str(q["label"]),
             "answers": sum(1 for r in every if r["question_id"] == q["question_id"]),
             "disputed": sum(1 for r in every if r["question_id"] == q["question_id"]
                             and r["_lenses"]["disagreed"]),
             "low": sum(1 for r in every if r["question_id"] == q["question_id"]
                        and r["_lenses"]["low"])}
            for q in questions],
        "rows": [{**_public(r), "flags": _flags(r)} for r in page],
        "next_cursor": next_cursor,
        "distribution": distribution,
        "filter_counts": filter_counts,
    }
