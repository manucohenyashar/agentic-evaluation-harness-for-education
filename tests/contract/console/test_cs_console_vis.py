"""Clause suite CS-CONSOLE-VIS (issue #1082, console visual test plan §3 and §6 story T3):
the Daymark rebuild's new console reads and the confidence fields on every grade read.

| Case | Clause / requirement | What fails it |
|---|---|---|
| TC-CONSOLE-126 | CT-CONSOLE-67, FR-CONSOLE-106 | `GET /api/v1/ai-decisions`: `total` is not the scope's answer count (run, test, term); a lens badge differs from the rows that lens returns; `map` misses or invents a (criterion, student) cell; a row lacks an FR-CONSOLE-106 field or shows a grader confidence that is not the stored one; cursor pages overlap or miss rows; an empty run errors |
| TC-CONSOLE-129 | CT-CONSOLE-68, FR-CONSOLE-107 | over 300 cells aggregated by the real `aggregate()`, a `confidence_basis` that is not the aggregate's own inputs, or a stored confidence the read changed |
| TC-CONSOLE-130 | CT-CONSOLE-68, FR-CONSOLE-108 | an accepted or changed cell without `teacher_action`, the teacher, the time and `confidence_before_review`; the stored confidence overwritten (or 1.0); a second change replacing the original AI confidence |
| TC-CONSOLE-131 | CT-CONSOLE-69, FR-CONSOLE-109 | `GET /api/v1/results/questions` rows that disagree with the results read's cells (level, confidence, band, state); a distribution that does not sum to the answers; a filter count that is not its rows |
| TC-CONSOLE-132 | CT-AGG-25, FR-CONSOLE-110, FR-CONF-42 | a cell with `confidence` but no `confidence_band` in any of the five reads; one cell banded two ways; a read with its own copy of the band rule (monkeypatching `aeh.agg.confidence_band` leaves it unchanged) |

**Written ahead** (`writtenahead`) of #1054 (S2, the reads and the confidence fields), which
itself depends on #1053 (S1, `confidence_band`). Today the two new routes are not served (404)
and the existing reads carry no `confidence_band`, `confidence_basis` or `teacher_action`, so
every case fails on an assertion naming the missing route or field, never on an import.

**World.** The ENG7 Jev-final seed (`tests/support/clarity_world.py`): two students, four
lines, one per cell kind, with grades computed by M-GRADE. The seed writes no `verdict` rows,
so `_seed_graders` adds one `work_unit` + `verdict` per LLM seat with a known
`self_confidence` (the decision seats keep their stored pre-screen gate, 0.91). That gives the
band decision table its four exact cases on real stored cells:

| line | scoring | stored confidence | auto threshold | band (FR-CONF-42) |
|---|---|---|---|---|
| C_Q1_aspect1 | atomic, Jev-final | 0.91 | 0.80 | high |
| C_Q1_aspect2 | atomic, one LLM judge | 0.75 | 0.80 | medium |
| C_Q2 | holistic, unanimous panel | 0.85 | 0.90 | **medium** (a fixed 85% cut-off says high) |
| C_Q3 | atomic, breaker-tripped | 0.4958 | 0.80 | low (< 0.60) |

TC-CONSOLE-129 builds its own 75-student cohort (300 cells) with seeded random panels, signals
and confidences, each aggregated by the shipped `aggregate` and stored by `write_score`.

Rung 2–3: a real store, the shipped aggregator and grading service, served by a real
`serve_console()` on a loopback port.

**The key names this suite assumes.** The design names the fields of the new reads in words
(FR-CONSOLE-106/109) but not their JSON keys. Where an existing read already has a key for the
same thing it is reused (`submission_id`, `criterion_id`, `full_name`, `criterion_band` for
the level, `graders[].confidence` as in the student detail's grader trail, `quotes`, `state`).
The new ones are spelled in the constants below, so an implementation that picks other names
changes one line here, through review, rather than the assertions.

**A gap, reported (TC-CONSOLE-129).** The plan's oracle is "recompute M-AGG's confidence from
`confidence_basis` with the configured weights". FR-CONSOLE-107's basis fields
(`graders_agreed`, `graders_total`, the min/max grader confidence, `evidence_quoted`,
`reading_confidence`, `caps_fired`, `override_history`) do not carry the panel's ordinal
agreement (`confidence_base`), so no function of them alone reproduces a three-judge cell's
figure. #1054 therefore adds `confidence_base` to the basis (the issue's carried note), and the
case pins the basis to the aggregate's actual inputs field by field *and* recomputes the stored
confidence from it: the base, lowered by each cap that fired (M-AGG's cap table).

Markers. `contract`.
"""

from __future__ import annotations

import json
import math
import random
import sys
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import pytest

from tests.support.clarity_world import (
    CELL_KINDS,
    JEV_GATE,
    SEED_AGG_CONFIG,
    SEED_BANDS,
    STUDENT_A,
    STUDENT_B,
    _cell_verdicts,
    _criterion,
    seed_jev_final,
    seed_jev_final_world,
)
from tests.support.guards import loopback_census
from tests.support.label_identity_world import ServedRun
from tests.support.teacher_text_census import CENSUS_PATTERNS

pytestmark = [pytest.mark.contract]

# --- the reads ------------------------------------------------------------------------------
AI_DECISIONS = "/api/v1/ai-decisions"
QUESTIONS = "/api/v1/results/questions"
RESULTS = "/api/v1/results/screen"
STUDENT = "/api/v1/results/student-detail"
REVIEW = "/api/v1/review-queue"
#: The env knob the new reads page by (S2 technical notes; seam 3).
PAGE_SIZE_ENV = "HARNESS_UI_PAGE_SIZE"

# --- the keys this suite assumes (see the module docstring) ----------------------------------
ROWS = "rows"
NEXT_CURSOR = "next_cursor"
CURSOR = "cursor"
BAND = "confidence_band"
BASIS = "confidence_basis"
ACTION = "teacher_action"
ACTION_BY = "teacher_name"
ACTION_AT = "teacher_action_at"
BEFORE = "confidence_before_review"
#: FR-CONSOLE-106's row fields, by key.
AI_ROW_KEYS = ("submission_id", "criterion_id", "full_name", "question_label", "criterion_label",
               "quotes", "criterion_band", "graders", "confidence", BAND, BASIS, "state", ACTION)
#: FR-CONSOLE-109's row fields, by key.
QUESTION_ROW_KEYS = ("submission_id", "criterion_id", "full_name", "quotes", "criterion_band",
                     "votes", "graders", "confidence", BAND, "state", "flags")
#: FR-CONSOLE-107's basis, exactly.
BASIS_KEYS = frozenset({"graders_agreed", "graders_total", "grader_confidence_min",
                        "grader_confidence_max", "evidence_quoted", "reading_confidence",
                        "caps_fired", "override_history", "confidence_base"})
BANDS = frozenset({"high", "medium", "low"})

#: The band decision table over the seed (the module docstring's table).
EXPECTED_BANDS = {"C_Q1_aspect1": "high", "C_Q1_aspect2": "medium", "C_Q2": "medium",
                  "C_Q3": "low"}

#: The self-confidence each LLM seat reports, by seat (offset per student so every grader
#: confidence in the seed is distinct and a swapped pair is visible).
SEAT_CONFIDENCE = {0: 0.62, 1: 0.71, 2: 0.88}
STUDENT_OFFSET = {STUDENT_A: 0.0, STUDENT_B: 0.05}

QUESTION_IDS = ("Q1", "Q2", "Q3")


# --- seeding ---------------------------------------------------------------------------------


def _seed_graders(store: Any, seed: Any) -> dict[tuple[str, str], list[float]]:
    """One `work_unit` per seat and one `verdict` per LLM seat, with a known `self_confidence`.

    Returns, per (submission, criterion), the grader confidences the reads must show: each LLM
    seat's stored `self_confidence` and each decision seat's stored gate."""
    from aeh.pkg import PackageCatalog

    catalog = PackageCatalog(store.package(seed.package_id), package_id=seed.package_id)
    expected: dict[tuple[str, str], list[float]] = {}
    handle = store.cohort(seed.cohort_id)
    with handle.transaction() as tx:
        for name, submission_id in seed.submissions.items():
            for criterion_id, kind in CELL_KINDS.items():
                criterion = _criterion(catalog, seed.package_version_id, criterion_id)
                verdicts = _cell_verdicts(kind, submission_id, criterion,
                                          SEED_BANDS[name][criterion_id])
                shown: list[float] = []
                for seat, verdict in enumerate(verdicts):
                    tx.execute(
                        "INSERT INTO work_unit (work_id, run_id, submission_id, criterion_id, "
                        "stage, status, judge_id, origin) VALUES (:w, :r, :s, :c, 'score', "
                        "'done', :j, 'base')",
                        w=verdict.work_id, r=seed.run_id, s=submission_id, c=criterion_id,
                        j=verdict.judge_id)
                    if verdict.scoring_engine == "decision":
                        shown.append(JEV_GATE)
                        continue
                    confidence = round(SEAT_CONFIDENCE[seat] + STUDENT_OFFSET[name], 4)
                    tx.execute(
                        "INSERT INTO verdict (verdict_id, work_id, judge_id, band, "
                        "self_confidence, scoring_engine) VALUES (:v, :w, :j, :b, :c, 'llm')",
                        v=verdict.work_id, w=verdict.work_id, j=verdict.judge_id,
                        b=verdict.band, c=confidence)
                    shown.append(confidence)
                expected[(submission_id, criterion_id)] = sorted(shown)
    return expected


def _compute_grades(store: Any, run_id: str) -> None:
    from aeh.grade import open_grade

    open_grade(store).compute_all(run_id)


@contextmanager
def _serve(store: Any, seed: Any, root: Path, guard: Any) -> Iterator[ServedRun]:
    """A real console on loopback, inside the network guard's loopback census: every
    connection the case makes must be to 127.0.0.1 / ::1."""
    from aeh.console import serve_console

    server = serve_console(store=store)
    try:
        with loopback_census(guard) as census:
            yield ServedRun(world=seed, server=server, port=int(server.port), root=root)
        hosts = {a.address[0] if isinstance(a.address, tuple) else a.address for a in census}
        assert hosts <= {"127.0.0.1", "::1", "localhost"}, f"egress beyond loopback: {hosts}"
    finally:
        server.terminate()


@contextmanager
def _jev_world(tmp_path: Path, guard: Any) -> Iterator[tuple[ServedRun, dict]]:
    """The Jev-final seed with its graders, grades computed, behind a live console."""
    from aeh.store import open_store

    root = tmp_path / "data"
    store = open_store(root)
    try:
        seed = seed_jev_final(store)
        graders = _seed_graders(store, seed)
        _compute_grades(store, seed.run_id)
        with _serve(store, seed, root, guard) as served:
            yield served, graders
    finally:
        store.close()


@pytest.fixture
def world(tmp_path: Path, network_guard: Any) -> Iterator[tuple[ServedRun, dict]]:
    with _jev_world(tmp_path, network_guard) as built:
        yield built


# --- reading ---------------------------------------------------------------------------------


def _get(served: ServedRun, path: str, **query: Any) -> dict[str, Any]:
    status, body = served.get(path, **query)
    assert status == 200, f"GET {path} {query} answered {status}: {body!r}"
    assert isinstance(body, dict), f"GET {path} answered no JSON document: {body!r}"
    return body


def _pages(served: ServedRun, path: str, **query: Any) -> list[list[dict[str, Any]]]:
    """Every page of a paged read, following `next_cursor` until it is empty."""
    pages: list[list[dict[str, Any]]] = []
    cursor: Any = None
    for _ in range(10_000):
        document = _get(served, path, **query, **({CURSOR: cursor} if cursor else {}))
        assert ROWS in document, f"{path} answered no {ROWS!r}: {sorted(document)}"
        pages.append(list(document[ROWS]))
        cursor = document.get(NEXT_CURSOR)
        if not cursor:
            return pages
    raise AssertionError(f"{path} never stopped paging")


def _all_rows(served: ServedRun, path: str, **query: Any) -> list[dict[str, Any]]:
    return [row for page in _pages(served, path, **query) for row in page]


def _cell(row: dict[str, Any], submission_id: str | None = None) -> tuple[str, str]:
    return (str(submission_id or row["submission_id"]), str(row["criterion_id"]))


def _results_cells(served: ServedRun) -> dict[tuple[str, str], dict[str, Any]]:
    document = _get(served, RESULTS, run_id=served.run_id)
    cells = {_cell(c, s["submission_id"]): c for s in document["students"] for c in s["criteria"]}
    assert cells, "fixture: the results read shows no graded cell"
    return cells


def _student_cells(served: ServedRun) -> dict[tuple[str, str], dict[str, Any]]:
    cells: dict[tuple[str, str], dict[str, Any]] = {}
    for submission_id in served.world.submissions.values():
        document = _get(served, STUDENT, run_id=served.run_id, submission_id=submission_id)
        cells.update({_cell(c, submission_id): c for c in document["criteria"]})
    return cells


def _review_cells(served: ServedRun) -> dict[tuple[str, str], dict[str, Any]]:
    document = _get(served, REVIEW, run_id=served.run_id, budget_minutes=480)
    return {_cell(e): e for e in document["entries"] if e.get("kind") == "item"}


def _question_cells(served: ServedRun) -> dict[tuple[str, str], dict[str, Any]]:
    cells: dict[tuple[str, str], dict[str, Any]] = {}
    for question in QUESTION_IDS:
        cells.update({_cell(r): r for r in _all_rows(served, QUESTIONS, run_id=served.run_id,
                                                     question=question)})
    return cells


def _decision_cells(served: ServedRun) -> dict[tuple[str, str], dict[str, Any]]:
    return {_cell(r): r for r in _all_rows(served, AI_DECISIONS, run_id=served.run_id,
                                           scope="run")}


FIVE_READS = {"results": _results_cells, "student": _student_cells, "review": _review_cells,
              "questions": _question_cells, "ai-decisions": _decision_cells}


def _stored_cells(served: ServedRun) -> dict[tuple[str, str], dict[str, Any]]:
    return {(r["submission_id"], r["criterion_id"]): r for r in served.rows(
        "SELECT * FROM criterion_score WHERE run_id = ?", served.run_id)}


# --- TC-CONSOLE-126 ---------------------------------------------------------------------------


def test_tc_console_126_rows_carry_every_field_and_the_stored_grader_confidences(world) -> None:
    """Run scope: `total` = the run's graded answers; each row has FR-CONSOLE-106's fields;
    each row's grader confidences are exactly the stored `self_confidence` (and gate) values."""
    served, graders = world
    first = _get(served, AI_DECISIONS, run_id=served.run_id, scope="run")
    for key in (ROWS, "interpretation", "lens_counts", "map", "total"):
        assert key in first, f"the AI decisions read has no {key!r}: {sorted(first)}"
    stored = _stored_cells(served)
    assert first["total"] == len(stored) == 8, (first["total"], len(stored))

    rows = _all_rows(served, AI_DECISIONS, run_id=served.run_id, scope="run")
    assert {_cell(r) for r in rows} == set(stored), "rows are not the run's graded answers"
    names = {v: k for k, v in served.world.submissions.items()}
    for row in rows:
        missing = [k for k in AI_ROW_KEYS if k not in row]
        assert not missing, f"row {_cell(row)} lacks {missing}"
        cell = _cell(row)
        assert row["full_name"] == names[cell[0]], row["full_name"]
        assert row["criterion_band"] == stored[cell]["band"], (cell, row["criterion_band"])
        assert row["confidence"] == pytest.approx(stored[cell]["confidence"], abs=1e-9), cell
        shown = sorted(float(g["confidence"]) for g in row["graders"])
        assert shown == pytest.approx(graders[cell], abs=1e-9), (cell, shown, graders[cell])


def test_tc_console_126_every_lens_count_equals_the_rows_it_returns(world) -> None:
    served, _ = world
    lens_counts = _get(served, AI_DECISIONS, run_id=served.run_id, scope="run")["lens_counts"]
    assert lens_counts, "the AI decisions read offers no lens"
    for lens, count in lens_counts.items():
        rows = _all_rows(served, AI_DECISIONS, run_id=served.run_id, scope="run", lens=lens)
        assert len(rows) == count, f"lens {lens!r}: badge {count}, rows {len(rows)}"


def _map_cells(raw: Any) -> set[tuple[str, str]]:
    """The (submission, criterion) cells a `map` covers, whether it is a list of entries or a
    criterion -> student -> code mapping."""
    if isinstance(raw, dict):
        return {(str(s), str(c)) for c, row in raw.items() for s in row}
    return {(str(e["submission_id"]), str(e["criterion_id"])) for e in raw}


def test_tc_console_126_the_map_has_one_entry_per_cell(world) -> None:
    served, _ = world
    document = _get(served, AI_DECISIONS, run_id=served.run_id, scope="run")
    raw = document["map"]
    entries = len(raw) if isinstance(raw, list) else sum(len(row) for row in raw.values())
    cells = _map_cells(raw)
    assert entries == len(cells), "the map repeats a cell"
    assert cells == set(_stored_cells(served)), "the map misses or invents a cell"


def test_tc_console_126_scope_counts_one_run_one_test_and_the_term(tmp_path,
                                                                  network_guard) -> None:
    """Two cohorts administer one ENG7 version: run = 8, test = 16, term = 16."""
    from aeh.store import open_store

    root = tmp_path / "data"
    store = open_store(root)
    try:
        both = seed_jev_final_world(store)
        for seed in (both.synthetic, both.real):
            _compute_grades(store, seed.run_id)
        with _serve(store, both.synthetic, root, network_guard) as served:
            totals = {scope: _get(served, AI_DECISIONS, run_id=served.run_id,
                                  scope=scope)["total"] for scope in ("run", "test", "term")}
            for scope, total in totals.items():
                rows = _all_rows(served, AI_DECISIONS, run_id=served.run_id, scope=scope)
                assert len(rows) == total, f"scope {scope}: total {total}, rows {len(rows)}"
    finally:
        store.close()
    assert totals == {"run": 8, "test": 16, "term": 16}, totals


def test_tc_console_126_cursor_pages_are_disjoint_and_cover_the_set(
        tmp_path, network_guard, monkeypatch) -> None:
    """Page size 1 (the env knob, set before the console starts): eight one-row pages, no row
    twice, none missing."""
    monkeypatch.setenv(PAGE_SIZE_ENV, "1")
    with _jev_world(tmp_path, network_guard) as (served, _):
        pages = _pages(served, AI_DECISIONS, run_id=served.run_id, scope="run")
        stored = set(_stored_cells(served))
    assert all(len(page) <= 1 for page in pages), [len(p) for p in pages]
    keys = [_cell(row) for page in pages for row in page]
    assert len(keys) == len(set(keys)), "a row appears on two pages"
    assert set(keys) == stored, "the pages do not cover the run"


def test_tc_console_126_an_empty_run_is_total_zero_not_an_error(world) -> None:
    served, _ = world
    served.execute("DELETE FROM criterion_score WHERE run_id = ?", served.run_id)
    document = _get(served, AI_DECISIONS, run_id=served.run_id, scope="run")
    assert document["total"] == 0 and document[ROWS] == [], document


# --- TC-CONSOLE-129 ---------------------------------------------------------------------------

GENERATED_STUDENTS = 75  # x 4 lines = 300 cells
GENERATED_SEED = 1082


def _generated_signals(rng: random.Random) -> Any:
    from types import SimpleNamespace

    return SimpleNamespace(
        spans_verified=rng.random() > 0.1, evidence_present=True,
        sufficiency_flag=rng.random() < 0.1, ocr_overlap_risk=rng.random() < 0.05,
        described_evidence=False, extractor_disagreement=rng.random() < 0.05)


def _seed_generated(store: Any, rng: random.Random) -> tuple[Any, dict[tuple[str, str], Any]]:
    """A 75-student ENG7 cohort whose 300 cells are random panels aggregated by the shipped
    `aggregate` and stored by `write_score`, each verdict also stored with its confidence."""
    from types import SimpleNamespace

    from aeh.agg import aggregate, write_score
    from aeh.conf import CohortRef, resolve_run_config
    from aeh.judge.results import StoredVerdict
    from aeh.orch import Orchestrator
    from aeh.orch.cohorts import RosterEntry, create_cohort
    from aeh.pkg import PackageCatalog
    from tests.support.clarity_world import STAMP, build_eng7_package
    from tests.support.conf_builders import edge_cfg

    cohort_id = "cs-console-vis-generated"
    package_id, version = build_eng7_package(store)
    names = [f"Student {i:02d}" for i in range(GENERATED_STUDENTS)]
    refs = {name: f"ref-{i:02d}" for i, name in enumerate(names)}
    create_cohort(store, cohort_id, "synthetic",
                  [RosterEntry(full_name=n, student_ref=refs[n]) for n in names],
                  created_at=STAMP)
    submissions = {name: f"sub-gen-{i:02d}" for i, name in enumerate(names)}
    handle = store.cohort(cohort_id)
    with handle.transaction() as tx:
        for name, sub in submissions.items():
            tx.execute("INSERT INTO submission (submission_id, cohort_id, student_ref) "
                       "VALUES (:s, :c, :r)", s=sub, c=cohort_id, r=refs[name])
    resolved = resolve_run_config(edge_cfg(), CohortRef(cohort_id=cohort_id,
                                                         consent_class="synthetic"))
    run_id = Orchestrator(store, clock=lambda: STAMP).create_run(
        cohort_id, version, resolved, run_id=f"run-{cohort_id}")
    catalog = PackageCatalog(store.package(package_id), package_id=package_id)
    criteria = {cid: _criterion(catalog, version, cid) for cid in CELL_KINDS}

    generated: dict[tuple[str, str], Any] = {}
    with handle.transaction() as tx:
        for sub in submissions.values():
            for cid, criterion in criteria.items():
                bands = [(str(b["band"]), int(b["ordinal"])) for b in criterion.bands]
                favourite = rng.choice(bands)
                verdicts = []
                for seat in range(rng.choice((1, 3, 3, 5))):
                    band, ordinal = favourite if rng.random() < 0.7 else rng.choice(bands)
                    cited = rng.random() > 0.15
                    verdicts.append(StoredVerdict(
                        work_id=f"w-{sub}-{cid}-{seat}", judge_id=f"judge-{seat}", band=band,
                        band_ordinal=ordinal, cited_spans=("quoted words",) if cited else (),
                        evidence_sufficient=True, uncited=not cited,
                        self_confidence=round(rng.uniform(0.3, 0.99), 3)))
                signals = _generated_signals(rng)
                score = aggregate(tuple(verdicts), criterion, signals, config=SEED_AGG_CONFIG)
                write_score(tx, run_id, sub, score, signals)
                for verdict in verdicts:
                    tx.execute(
                        "INSERT INTO work_unit (work_id, run_id, submission_id, criterion_id, "
                        "stage, status, judge_id, origin) VALUES (:w, :r, :s, :c, 'score', "
                        "'done', :j, 'base')",
                        w=verdict.work_id, r=run_id, s=sub, c=cid, j=verdict.judge_id)
                    tx.execute(
                        "INSERT INTO verdict (verdict_id, work_id, judge_id, band, "
                        "self_confidence, scoring_engine, cited_spans, uncited) VALUES "
                        "(:v, :w, :j, :b, :c, 'llm', :spans, :u)",
                        v=verdict.work_id, w=verdict.work_id, j=verdict.judge_id,
                        b=verdict.band, c=verdict.self_confidence,
                        spans=json.dumps(list(verdict.cited_spans)), u=int(verdict.uncited))
                generated[(sub, cid)] = SimpleNamespace(verdicts=tuple(verdicts), score=score)
    seed = SimpleNamespace(cohort_id=cohort_id, run_id=run_id, submissions=submissions,
                           package_id=package_id, package_version_id=version)
    return seed, generated


def _teacher_text_findings(texts: list[Any]) -> list[str]:
    return [f"{name}: {text!r}" for text in texts for name, pattern in CENSUS_PATTERNS.items()
            if pattern.search(str(text))]


def test_tc_console_129_the_basis_is_the_aggregates_own_inputs(tmp_path, network_guard) -> None:
    """300 cells from the real `aggregate()`: every served basis equals that cell's inputs, and
    the served confidence is the stored one, unchanged."""
    from aeh.agg.settings import AGG_CAP_TABLE
    from aeh.store import open_store

    root = tmp_path / "data"
    store = open_store(root)
    try:
        seed, generated = _seed_generated(store, random.Random(GENERATED_SEED))
        _compute_grades(store, seed.run_id)
        with _serve(store, seed, root, network_guard) as served:
            cells = _results_cells(served)
    finally:
        store.close()

    assert set(cells) == set(generated), "the results read does not serve every cell"
    for key, generated_cell in generated.items():
        cell, score, verdicts = cells[key], generated_cell.score, generated_cell.verdicts
        assert BASIS in cell, f"{key} has no {BASIS}"
        basis = cell[BASIS]
        assert set(basis) == BASIS_KEYS, (key, sorted(basis))
        confidences = [v.self_confidence for v in verdicts]
        assert cell["confidence"] == pytest.approx(score.confidence, abs=1e-9), key
        assert basis["graders_total"] == len(verdicts) == score.judge_count, key
        assert basis["graders_agreed"] == sum(v.band == score.band for v in verdicts), key
        assert basis["graders_agreed"] <= basis["graders_total"], key
        assert basis["grader_confidence_min"] == pytest.approx(min(confidences)), key
        assert basis["grader_confidence_max"] == pytest.approx(max(confidences)), key
        assert basis["grader_confidence_min"] <= basis["grader_confidence_max"], key
        assert basis["evidence_quoted"] is all(not v.uncited for v in verdicts), key
        assert basis["reading_confidence"] is None or 0.0 <= basis["reading_confidence"] <= 1.0
        assert basis["override_history"] == 0, key
        # The literal recomputation (TC-CONSOLE-129's oracle): base, capped by what fired.
        assert basis["confidence_base"] == pytest.approx(score.confidence_base, abs=1e-9), key
        recomputed = min([basis["confidence_base"]]
                         + [AGG_CAP_TABLE[code] for code in score.caps_fired])
        assert recomputed == pytest.approx(cell["confidence"], abs=1e-9), (key, basis)
        assert len(basis["caps_fired"]) == len(score.caps_fired), (key, basis["caps_fired"])
        assert not _teacher_text_findings(basis["caps_fired"]), (key, basis["caps_fired"])
        assert all(str(text) != str(code) for text, code in zip(basis["caps_fired"],
                                                                  score.caps_fired)), (
            f"{key}: caps_fired shows signal codes, not teacher text")
    assert sum(1 for g in generated.values() if g.score.caps_fired) > 0, (
        "fixture: no generated cell fired a cap, so the caps arm asserted nothing")
    assert len({g.score.judge_count for g in generated.values()}) >= 3, "fixture: one panel size"


# --- TC-CONSOLE-130 ---------------------------------------------------------------------------


def _review(served: ServedRun, cell: tuple[str, str], **params: Any) -> tuple[int, Any]:
    entry = _review_cells(served).get(cell)
    revision = entry["revision"] if entry else None
    return served.action("review action", run_id=served.run_id, submission_id=cell[0],
                         criterion_id=cell[1], **({"revision": revision} if revision else {}),
                         **params)


def test_tc_console_130_confirmed_by_you_keeps_the_ai_confidence(world) -> None:
    served, _ = world
    subs = served.world.submissions
    accepted = (subs[STUDENT_A], "C_Q1_aspect2")   # proposed `present`
    changed = (subs[STUDENT_B], "C_Q1_aspect2")    # proposed `absent`, changed to `present`
    untouched = (subs[STUDENT_A], "C_Q1_aspect1")  # final on the decision engine
    before = {k: float(v["confidence"]) for k, v in _stored_cells(served).items()}
    queued = _review_cells(served)
    assert accepted in queued and changed in queued, f"fixture: queue holds {sorted(queued)}"

    served.dispatched("review action", run_id=served.run_id, submission_id=accepted[0],
                      criterion_id=accepted[1], decision="accept",
                      revision=queued[accepted]["revision"])
    served.dispatched("review action", run_id=served.run_id, submission_id=changed[0],
                      criterion_id=changed[1], decision="edit", band="present",
                      revision=queued[changed]["revision"])

    stored = _stored_cells(served)
    detail = _student_cells(served)
    for cell, action in ((accepted, "accepted"), (changed, "changed")):
        line = detail[cell]
        assert line.get(ACTION) == action, (cell, line.get(ACTION))
        assert str(line.get(ACTION_BY) or "").strip(), f"{cell}: no teacher named"
        assert str(line.get(ACTION_AT) or "").strip(), f"{cell}: no time"
        assert line.get(BEFORE) == pytest.approx(before[cell], abs=1e-9), (cell, line.get(BEFORE))
        assert float(stored[cell]["confidence"]) == pytest.approx(before[cell], abs=1e-9), (
            f"{cell}: the stored AI confidence was overwritten")
        assert float(stored[cell]["confidence"]) != 1.0, cell
    assert detail[untouched].get(ACTION) is None, detail[untouched].get(ACTION)


def test_tc_console_130_a_second_change_keeps_the_original_ai_confidence(world) -> None:
    """Adversarial: change a level twice; `confidence_before_review` is the first AI figure."""
    served, _ = world
    cell = (served.world.submissions[STUDENT_B], "C_Q1_aspect2")
    original = float(_stored_cells(served)[cell]["confidence"])
    status, outcome = _review(served, cell, decision="edit", band="present")
    assert status == 200 and isinstance(outcome, dict) and outcome.get("dispatched"), outcome
    # The first change takes the cell out of the queue, so the teacher's second change is the
    # student page's "Change a final grade": approve all grades, then amend (FR-UI-17).
    served.dispatched("finalize batch", run_id=served.run_id, actor="Dana Teacher")
    served.dispatched("amend a finalized grade", run_id=served.run_id, actor="Dana Teacher",
                      submission_id=cell[0], criterion_id=cell[1], band="absent",
                      reason="second look")
    line = _student_cells(served)[cell]
    assert line.get(ACTION) == "changed", line.get(ACTION)
    assert line.get(BEFORE) == pytest.approx(original, abs=1e-9), (line.get(BEFORE), original)
    assert float(_stored_cells(served)[cell]["confidence"]) != 1.0


# --- TC-CONSOLE-131 ---------------------------------------------------------------------------


def test_tc_console_131_grades_by_question_equal_results(world) -> None:
    served, _ = world
    results = _results_cells(served)
    for question in QUESTION_IDS:
        document = _get(served, QUESTIONS, run_id=served.run_id, question=question)
        for key in (ROWS, "distribution", "filter_counts"):
            assert key in document, f"{question}: no {key!r} in {sorted(document)}"
        rows = _all_rows(served, QUESTIONS, run_id=served.run_id, question=question)
        expected = {k for k, c in results.items() if c["question_id"] == question}
        assert {_cell(r) for r in rows} == expected, (question, sorted(_cell(r) for r in rows))
        for row in rows:
            missing = [k for k in QUESTION_ROW_KEYS if k not in row]
            assert not missing, f"{question} row {_cell(row)} lacks {missing}"
            cell = results[_cell(row)]
            # Not vacuous: a band missing from both reads would compare None == None.
            assert row[BAND] in BANDS, (question, _cell(row), row[BAND])
            for field in ("criterion_band", "state", BAND):
                assert row[field] == cell.get(field), (question, _cell(row), field,
                                                       row[field], cell.get(field))
            assert row["confidence"] == pytest.approx(cell["confidence"], abs=1e-9)
        distribution = document["distribution"]
        counts = distribution.values() if isinstance(distribution, dict) else [
            d["count"] for d in distribution]
        assert sum(counts) == len(rows), (question, distribution, len(rows))
        for name, count in document["filter_counts"].items():
            filtered = _all_rows(served, QUESTIONS, run_id=served.run_id, question=question,
                                 filter=name)
            assert len(filtered) == count, f"{question} filter {name!r}: {count} vs {len(filtered)}"


# --- TC-CONSOLE-132 ---------------------------------------------------------------------------


def _bands(served: ServedRun) -> dict[str, dict[tuple[str, str], Any]]:
    out: dict[str, dict[tuple[str, str], Any]] = {}
    for read, cells_of in FIVE_READS.items():
        cells = cells_of(served)
        assert cells, f"fixture: the {read} read shows no cell"
        for key, cell in cells.items():
            assert BAND in cell, f"{read} {key}: confidence {cell.get('confidence')} but no band"
            confidence = cell.get("confidence")
            if confidence is None:
                assert cell[BAND] is None, (read, key, cell[BAND])
            else:
                assert cell[BAND] in BANDS, (read, key, cell[BAND])
        out[read] = {key: cell[BAND] for key, cell in cells.items()}
    return out


def test_tc_console_132_a_band_on_every_cell_and_one_band_per_cell(world) -> None:
    served, _ = world
    bands = _bands(served)
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for read, cells in bands.items():
        for key, band in cells.items():
            seen.setdefault(key, {})[read] = band
    disagreeing = {k: v for k, v in seen.items() if len(set(v.values())) > 1}
    assert not disagreeing, f"one cell banded two ways: {disagreeing}"
    for (submission_id, criterion_id), by_read in seen.items():
        assert set(by_read.values()) == {EXPECTED_BANDS[criterion_id]}, (
            submission_id, criterion_id, by_read)


def test_tc_console_132_the_band_comes_from_one_function(world, monkeypatch) -> None:
    """Monkeypatch `aeh.agg.confidence_band` — and every module that bound the same function
    object — to answer `low`: all five reads change. A read with its own copy does not."""
    import aeh.agg

    served, _ = world
    assert callable(getattr(aeh.agg, "confidence_band", None)), (
        "aeh.agg has no confidence_band (FR-CONSOLE-110, #1053)")
    before = _bands(served)
    assert any(b != "low" for cells in before.values() for b in cells.values()), (
        "fixture: every band is already low, so the patch could not show")
    original = aeh.agg.confidence_band
    for module in list(sys.modules.values()):
        if getattr(module, "confidence_band", None) is original:
            monkeypatch.setattr(module, "confidence_band", lambda *_a, **_k: "low")
    after = _bands(served)
    unchanged = {read: [k for k, b in cells.items() if b != "low"] for read, cells in after.items()}
    assert not any(unchanged.values()), f"reads not using aeh.agg.confidence_band: {unchanged}"


def test_tc_console_132_fixture_bands_match_the_decision_table(world) -> None:
    """The seed's stored confidences put each line on the side of its threshold the table says
    (a guard on the fixture, not the read): 0.91 atomic, 0.75 atomic, 0.85 holistic, 0.496."""
    served, _ = world
    stored = _stored_cells(served)
    by_line = {cid: float(r["confidence"]) for (_s, cid), r in stored.items()
               if _s == served.world.submissions[STUDENT_A]}
    assert by_line["C_Q1_aspect1"] >= 0.80
    assert 0.60 <= by_line["C_Q1_aspect2"] < 0.80
    assert 0.60 <= by_line["C_Q2"] < 0.90 and math.isclose(by_line["C_Q2"], 0.85)
    assert by_line["C_Q3"] < 0.60
    assert Counter(EXPECTED_BANDS.values()) == Counter({"medium": 2, "high": 1, "low": 1})
