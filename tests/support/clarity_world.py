"""The console-clarity test world (#812, `console_clarity_test_plan.md` §2.4): the ENG7 world
helpers and the **Jev-final seed** the clarity cases read.

**The ENG7 world.** The shipped `docs/live-tests/config/eng7-read-01.package.toml` (Q1 2, Q2 3,
Q3 3, out of 8; C_Q1 = C_Q1_aspect1 + C_Q1_aspect2, an evidence checklist; grades pass = 6, not yet = 0), built
through the real `aeh package build` path (`build_package`), and the sample-materials roster
refs (`E7-001`..`E7-004`; the full names are Ines Moreau, Jonas Berg, Keiko Tanaka and Luis
Ortega; no real student data anywhere). The authoring variants of the same
test are `fixtures/F-AUTHOR/AF-22` (no grade table) and `AF-23` (pass named, no boundary).

**The Jev-final seed.** Two students, each with four cells — one per §2.4 kind, on the four
judged ENG7 lines:

| line | kind | student A (E7-001) | student B (E7-002) |
|---|---|---|---|
| C_Q1_aspect1 | an accepted decision verdict, gate 0.91 | present (1) | present (1) |
| C_Q1_aspect2 | an LLM-only single verdict | present (1) | absent (0) |
| C_Q2 | a three-judge agreeing panel (decision + 2 LLM) | adequate (2) | limited (1) |
| C_Q3 | a breaker-tripped criterion (one LLM verdict) | change (2) | retell (1) |

So student A is Q1 2/2, Q2 2/3, Q3 2/3 — 6 of 8, *pass* (TC-CONSOLE-97's roll-up) — and
student B is Q1 1/2 (C_Q1_aspect1 1 + C_Q1_aspect2 0), Q2 1/3, Q3 1/3 — 3 of 8, *not yet*. One cohort is
seeded `synthetic` and one `real` (RC-18); both administer the same package version.

**The disclosed stand-ins.** The judge stage is not run: the verdicts are the shipped
`StoredVerdict` record (`aeh.judge.results`, the type `verdicts_for` returns), built here, and
each cell is aggregated by the shipped `aeh.agg.aggregate` and stored by the shipped
`aeh.agg.write_score` — the same two calls the pipeline's aggregate hook makes
(`aeh.pipeline.hooks`), with `breaker_tripped=True` on C_Q3 as the hook passes it for a latched
criterion. What the store keeps of each cell's inputs: the accepted decision's
`decision_prescreen` row (outcome `accepted`, `gate_confidence` 0.91, `threshold` 0.80) and C_Q3's
`circuit_breaker` latch. No `verdict` / `work_unit` rows are written (a verdict row joins the
ledger, which this seed does not enumerate).

**Written ahead.** The *states* the seed stores are whatever the shipped aggregator decides, so
the seed tightens by itself as the clarity stories land: today a single decision verdict is
`provisional_unreviewed` (FR-AGG-07); after #806 (FR-AGG-20) it is `final` / `auto` with the gate
as its confidence. If #806 reads the gate from somewhere a `StoredVerdict` does not carry,
`_cell_verdicts` is the one place to pass it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

# The full migration chain before the first store open (CLAUDE.md).
import aeh.agg  # noqa: F401
import aeh.det  # noqa: F401
import aeh.extract  # noqa: F401
import aeh.grade  # noqa: F401
import aeh.ingest  # noqa: F401
import aeh.integ  # noqa: F401
import aeh.judge  # noqa: F401
import aeh.orch  # noqa: F401
import aeh.pkg  # noqa: F401
import aeh.review  # noqa: F401
import aeh.synth  # noqa: F401

REPO_ROOT = Path(__file__).resolve().parents[2]
ENG7_SPEC = REPO_ROOT / "docs" / "live-tests" / "config" / "eng7-read-01.package.toml"
ENG7_ROSTER = REPO_ROOT / "docs" / "live-tests" / "config" / "eng7-roster.txt"
AUTHOR_CORPUS = REPO_ROOT / "fixtures" / "F-AUTHOR"
#: The clarity authoring variants: the four ENG7 PDFs, rubric without / with a nameless pass.
AF22_DIR = AUTHOR_CORPUS / "AF-22"
AF23_DIR = AUTHOR_CORPUS / "AF-23"

STAMP = "2026-10-20T09:00:00+00:00"

#: The ENG7 test in paper order: question -> (its top-level lines, its points).
ENG7_QUESTIONS: dict[str, tuple[tuple[str, ...], int]] = {
    "Q1": (("C_Q1",), 2), "Q2": (("C_Q2",), 3), "Q3": (("C_Q3",), 3)}
ENG7_TOTAL_MAX = 8
ENG7_PASS = 6

#: The decision engine's gate on the accepted cell, and the threshold it cleared (FR-JUDGE-27).
JEV_GATE = 0.91
JEV_THRESHOLD = 0.80
JEV_BUILD = "openjev/jev-small@2026-06-01"

#: The sample-materials roster refs (`eng7-roster.txt`), used as this seed's display keys.
STUDENT_A = "E7-001"
STUDENT_B = "E7-002"
STUDENTS = (STUDENT_A, STUDENT_B)

#: §2.4's four kinds, one per judged ENG7 line (the module docstring's table).
CELL_KINDS: dict[str, str] = {
    "C_Q1_aspect1": "decision_accepted",
    "C_Q1_aspect2": "llm_single",
    "C_Q2": "panel_agreeing",
    "C_Q3": "breaker_tripped",
}

#: The band each student's cell lands on (every judge of a panel agrees on it).
SEED_BANDS: dict[str, dict[str, str]] = {
    STUDENT_A: {"C_Q1_aspect1": "present", "C_Q1_aspect2": "present", "C_Q2": "Adequate", "C_Q3": "Change"},
    STUDENT_B: {"C_Q1_aspect1": "present", "C_Q1_aspect2": "absent", "C_Q2": "Limited", "C_Q3": "Retell"},
}

#: What the roll-up of the seed must read (FR-CONSOLE-76; TC-CONSOLE-97's expected values):
#: student -> ([(question, points_awarded, points_max)], total_points, grade).
EXPECTED_ROLLUP: dict[str, tuple[tuple[tuple[str, int, int], ...], int, str]] = {
    STUDENT_A: ((("Q1", 2, 2), ("Q2", 2, 3), ("Q3", 2, 3)), 6, "pass"),
    STUDENT_B: ((("Q1", 1, 2), ("Q2", 1, 3), ("Q3", 1, 3)), 3, "not yet a pass"),
}

#: The not-final reason each kind must carry once FR-AGG-20 lands (None: final, no code).
EXPECTED_REASONS: dict[str, str | None] = {
    "decision_accepted": None,
    "llm_single": "one_grader_unsure",
    # #806: C_Q2 is holistic, so even a unanimous panel scores 1.0 x 0.85 = 0.85, below the 0.90
    # holistic bar, and is routed `queued` (unchanged by FR-AGG-20). FR-AGG-20 gives a queued
    # cell a code, and the closed set's code for a panel is `graders_disagree`. #865 (FR-AGG-22)
    # moved the default holistic multiplier to 0.95, so the seed's run freezes the pre-delta
    # 0.85 (`SEED_AGG_CONFIG`) — the value a run started before FR-AGG-22 aggregates with.
    "panel_agreeing": "graders_disagree",
    "breaker_tripped": "graders_refused",
}

#: The aggregation constants the seed's runs froze (FR-AGG-21): the pre-FR-AGG-22 holistic
#: multiplier, so C_Q2's unanimous holistic panel stays below the 0.90 bar the cell kinds assume.
SEED_AGG_CONFIG = SimpleNamespace(auto_threshold_atomic=0.80, auto_threshold_holistic=0.90,
                                  uncited_multiplier=0.80, holistic_multiplier=0.85)

COHORTS: dict[str, str] = {"synthetic": "eng7-clarity-synthetic", "real": "eng7-clarity-real"}


@dataclass(frozen=True)
class JevFinalSeed:
    """One seeded cohort: the ids a case addresses, and nothing it computed."""

    cohort_id: str
    consent_class: str
    run_id: str
    package_id: str
    package_version_id: str
    #: student name -> submission id
    submissions: dict[str, str]


@dataclass(frozen=True)
class JevFinalWorld:
    """Both cohorts of the seed over one ENG7 package version."""

    synthetic: JevFinalSeed
    real: JevFinalSeed


def _clock() -> str:
    return STAMP


def roster_refs() -> tuple[str, ...]:
    """The ENG7 sample-materials class list's internal refs, in file order (CSV)."""
    from aeh.pipeline.rosters import read_roster_file
    return tuple(entry.student_ref for entry in read_roster_file(ENG7_ROSTER))


def build_eng7_package(store: Any) -> tuple[str, str]:
    """The shipped ENG7 spec, built and published through `aeh package build`'s own path.
    Returns `(package_id, package_version_id)`."""
    from aeh.pipeline.packages import build_package, read_package_spec

    built = build_package(store, read_package_spec(ENG7_SPEC))
    return built.package_id, built.package_version


def _criterion(catalog: Any, version: str, criterion_id: str) -> Any:
    """The criterion value `aggregate` reads, shaped as the aggregate hook builds it (catalog
    row + bands). One deviation: `evidence_required` is fixed False here, where the hook reads
    `criterion_requires_citation` (fail-closed True for ENG7); the seed's verdicts are cited
    and its signals favourable, so the `evidence_present` cap never binds either way."""
    from types import SimpleNamespace

    row = next(r for r in catalog.criteria(version) if str(r["criterion_id"]) == criterion_id)
    fields = {str(k): row[k] for k in row.keys()}
    bands = tuple(catalog.bands(criterion_id))
    fields.update(criterion_id=criterion_id, bands=bands, band_count=len(bands),
                  evidence_required=False)
    return SimpleNamespace(**fields)


def _ordinal(criterion: Any, band: str) -> int:
    for row in criterion.bands:
        if str(row["band"]) == band:
            return int(row["ordinal"])
    raise KeyError(f"{criterion.criterion_id} declares no band {band!r}")


def _work_id(submission_id: str, criterion_id: str, seat: int) -> str:
    return f"w-{submission_id}-{criterion_id}-{seat}"


def _cell_verdicts(kind: str, submission_id: str, criterion: Any, band: str) -> tuple[Any, ...]:
    """The verdicts one cell of `kind` carries, as the shipped `StoredVerdict` record."""
    from aeh.judge.results import StoredVerdict

    ordinal = _ordinal(criterion, band)
    engines = {"decision_accepted": ("decision",), "llm_single": ("llm",),
               "panel_agreeing": ("decision", "llm", "llm"), "breaker_tripped": ("llm",)}[kind]
    return tuple(
        StoredVerdict(
            work_id=_work_id(submission_id, criterion.criterion_id, seat),
            judge_id="jev-seat" if engine == "decision" else f"judge-{seat}",
            band=band, band_ordinal=ordinal, cited_spans=("quoted words",),
            evidence_sufficient=True, uncited=False, scoring_engine=engine,
            # #806: the accepted decision's gate, as `verdicts_for` reads it from the
            # pre-screen row this seed writes beside it.
            gate_confidence=JEV_GATE if engine == "decision" else None)
        for seat, engine in enumerate(engines))


def _favourable_signals() -> Any:
    from types import SimpleNamespace

    return SimpleNamespace(spans_verified=True, evidence_present=True, sufficiency_flag=False,
                           ocr_overlap_risk=False, described_evidence=False,
                           extractor_disagreement=False)


def seed_jev_final(store: Any, *, consent_class: str = "synthetic",
                   package: tuple[str, str] | None = None,
                   kinds: dict[str, str] | None = None,
                   jev_final_on_accept: bool | None = None,
                   bands: dict[str, dict[str, str]] | None = None) -> JevFinalSeed:
    """Seed one ENG7 cohort with the Jev-final cells (the module docstring's table).

    `package` reuses an ENG7 version an earlier call built (a second administration);
    otherwise the shipped spec is built. `kinds` replaces `CELL_KINDS` (line -> kind) for a
    variant seed, e.g. every line an accepted decision (TC-AGG-30's all-Jev-final student);
    `jev_final_on_accept` passes FR-AGG-20's knob to `aggregate` (default: its own default);
    `bands` replaces `SEED_BANDS` (student -> criterion -> band) and names the cohort's
    students by its own keys — the class size a stats world needs, without touching the
    seed's own roll-up expectations. Deterministic: every id is derived from the
    consent class and the student name, and every timestamp the seed writes is `STAMP`."""
    from aeh.agg import aggregate, write_score
    from aeh.conf import CohortRef, resolve_run_config
    from aeh.orch import Orchestrator
    from aeh.orch.cohorts import RosterEntry, create_cohort
    from aeh.pkg import PackageCatalog
    from tests.support.conf_builders import edge_cfg

    cohort_id = COHORTS[consent_class]
    package_id, version = package if package is not None else build_eng7_package(store)
    cell_bands = dict(SEED_BANDS if bands is None else bands)
    names = tuple(cell_bands)
    refs = {name: f"ref-{name.lower()}" for name in names}
    create_cohort(store, cohort_id, consent_class,
                  [RosterEntry(full_name=name, student_ref=refs[name]) for name in names],
                  created_at=STAMP)
    submissions = {name: f"sub-{cohort_id}-{name.lower()}" for name in names}
    cohort = store.cohort(cohort_id)
    with cohort.transaction() as tx:
        for name, submission_id in submissions.items():
            tx.execute("INSERT INTO submission (submission_id, cohort_id, student_ref) "
                       "VALUES (:s, :c, :r)", s=submission_id, c=cohort_id, r=refs[name])
    resolved = resolve_run_config(edge_cfg(), CohortRef(cohort_id=cohort_id,
                                                         consent_class=consent_class))
    run_id = Orchestrator(store, clock=_clock).create_run(
        cohort_id, version, resolved, run_id=f"run-{cohort_id}")

    catalog = PackageCatalog(store.package(package_id), package_id=package_id)
    cell_kinds = dict(CELL_KINDS if kinds is None else kinds)
    criteria = {cid: _criterion(catalog, version, cid) for cid in cell_kinds}
    knob = {} if jev_final_on_accept is None else {"jev_final_on_accept": jev_final_on_accept}
    signals = _favourable_signals()
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT INTO circuit_breaker (breaker_id, run_id, criterion_id, kind, tripped_at, "
            "detail) VALUES (:b, :r, 'C_Q3', 'criterion_escalation', :t, :d)",
            b=f"brk-{run_id}-C_Q3", r=run_id, t=STAMP,
            d=json.dumps({"seeded": "the clarity seed's breaker-tripped criterion"}))
        for name, submission_id in submissions.items():
            for criterion_id, kind in cell_kinds.items():
                criterion = criteria[criterion_id]
                band = cell_bands[name][criterion_id]
                verdicts = _cell_verdicts(kind, submission_id, criterion, band)
                for verdict in verdicts:
                    if verdict.scoring_engine == "decision":
                        tx.execute(
                            "INSERT INTO decision_prescreen (work_id, run_id, submission_id, "
                            "criterion_id, engine_build, outcome, gate_confidence, "
                            "band_confidence, argmax_band, threshold) VALUES (:w, :r, :s, :c, "
                            ":b, 'accepted', :g, :g, :band, :th)",
                            w=verdict.work_id, r=run_id, s=submission_id, c=criterion_id,
                            b=JEV_BUILD, g=JEV_GATE, band=band, th=JEV_THRESHOLD)
                score = aggregate(verdicts, criterion, signals,
                                  breaker_tripped=kind == "breaker_tripped",
                                  config=SEED_AGG_CONFIG, **knob)
                write_score(tx, run_id, submission_id, score, signals)
    return JevFinalSeed(cohort_id=cohort_id, consent_class=consent_class, run_id=run_id,
                        package_id=package_id, package_version_id=version,
                        submissions=submissions)


def seed_jev_final_world(store: Any) -> JevFinalWorld:
    """Both cohorts — `synthetic` then `real` — over one ENG7 package version (RC-18)."""
    synthetic = seed_jev_final(store, consent_class="synthetic")
    real = seed_jev_final(store, consent_class="real", package=(
        synthetic.package_id, synthetic.package_version_id))
    return JevFinalWorld(synthetic=synthetic, real=real)


def score_rows(store: Any, seed: JevFinalSeed) -> dict[tuple[str, str], dict[str, Any]]:
    """The seed's stored `criterion_score` rows, keyed `(student name, criterion_id)`."""
    by_submission = {sub: name for name, sub in seed.submissions.items()}
    rows = store.cohort(seed.cohort_id).query(
        "SELECT * FROM criterion_score WHERE run_id = :r", r=seed.run_id)
    return {(by_submission[str(r["submission_id"])], str(r["criterion_id"])): dict(r)
            for r in rows}


#: The columns a canonical snapshot drops: the package version id (built with a fresh
#: proposal id and timestamp by `build_package`) is compared through the seed's own fields.
def canonical_snapshot(store: Any, world: JevFinalWorld) -> dict[str, Any]:
    """Everything the seed wrote that a consumer reads, as plain sorted data."""
    snapshot: dict[str, Any] = {}
    for seed in (world.synthetic, world.real):
        cohort = store.cohort(seed.cohort_id)
        part: dict[str, Any] = {"consent_class": seed.consent_class}
        for table, sql in (
            ("cohort", "SELECT cohort_id, consent_class FROM cohort"),
            ("submission", "SELECT submission_id, cohort_id, student_ref FROM submission"),
            ("criterion_score", "SELECT * FROM criterion_score"),
            ("decision_prescreen", "SELECT * FROM decision_prescreen"),
            ("circuit_breaker", "SELECT * FROM circuit_breaker"),
        ):
            part[table] = sorted(
                json.dumps(dict(row), sort_keys=True, default=str) for row in cohort.query(sql))
        snapshot[seed.cohort_id] = part
    return snapshot


def eng7_draft_questions() -> list[dict[str, Any]]:
    """The ENG7 questions as the drafter's inventory states them (paper order, points)."""
    return [{"id": qid, "type": "open", "points": points, "text": qid}
            for qid, (_lines, points) in ENG7_QUESTIONS.items()]


def eng7_grade_gaps(grades: dict[str, float | None]) -> list[Any]:
    """The `grades*` gaps the shipped draft assembler asks for the ENG7 test, given the grade
    table the documents state (AF-22: `{}`; AF-23: pass named, no boundary)."""
    from aeh.author.spec import assemble

    questions = eng7_draft_questions()
    assembly = assemble("ENG7-READ-01", questions, {q["id"]: None for q in questions},
                        {}, {}, grades)
    return [gap for gap in assembly.gaps if gap.item_id.startswith("grades")]


def _eng7_spec() -> dict[str, Any]:
    import tomllib

    return tomllib.loads(ENG7_SPEC.read_text(encoding="utf-8"))


def eng7_inventory(*, points: dict[str, int | None] | None = None) -> list[dict[str, Any]]:
    """The ENG7 questions as the drafter's inventory states them, with text and model answer
    copied from the shipped spec; `points` overrides a question's points (`None`: the paper
    states none — TC-AUTHOR-47's missing-points draft)."""
    overrides = dict(points or {})
    return [{"id": q["id"], "type": q["type"],
             "points": overrides.get(q["id"], q["points"]),
             "text": q["text"], "model_answer": q["model_answer"]}
            for q in _eng7_spec()["question"]]


def eng7_rubric_values() -> dict[str, dict[str, Any]]:
    """The accepted rubric proposals for ENG7, from the shipped spec: Q1 an evidence
    checklist (two 1-point aspects), Q2 four bands, Q3 bands derived from the teacher's
    words (`general`)."""
    criteria = {c["id"]: c for c in _eng7_spec()["criterion"]}
    return {
        "Q1": {"aspects": [{"description": criteria[cid]["bands"][1]["descriptor"],
                            "points": 1} for cid in ("C_Q1_aspect1", "C_Q1_aspect2")]},
        "Q2": {"bands": [dict(band) for band in criteria["C_Q2"]["bands"]]},
        "Q3": {"bands": [dict(band) for band in criteria["C_Q3"]["bands"]],
               "derivation_description": criteria["C_Q3"]["derivation_description"]},
    }


def eng7_assembly(grades: dict[str, float | None], *,
                  points: dict[str, int | None] | None = None) -> Any:
    """The ENG7 draft as the shipped assembler (`aeh.author.spec.assemble`) builds it from
    the ENG7 inventory and rubric, with the grade table the documents state — AF-22 `{}`,
    AF-23 `{"pass": None, "not yet": None}`. No model call: this is the drafter's last,
    deterministic step over the steps' outputs. A disclosed stand-in for the recorded
    AF-22/AF-23 drafts, whose replies are not captured yet (`F-AUTHOR/README.md`)."""
    from aeh.author.spec import assemble

    return assemble("ENG7-READ-01", eng7_inventory(points=points), eng7_rubric_values(),
                    {}, {}, grades)


def write_eng7_draft(directory: Path, grades: dict[str, float | None], *,
                     points: dict[str, int | None] | None = None) -> Path:
    """Render `eng7_assembly(...)` with the shipped `render_draft` into
    `<directory>/ENG7-READ-01.package.draft.toml` (the console's authoring folder layout)."""
    from aeh.author.report import draft_filename
    from aeh.author.spec import render_draft

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / draft_filename("ENG7-READ-01")
    path.write_text(render_draft(eng7_assembly(grades, points=points)), encoding="utf-8")
    return path


# --- the written-ahead probes (`WRITTEN_AHEAD_BLOCKERS`, `command` kind) --------------------
# Behavioural, not name-based: each exits 0 exactly when the behaviour its marked cases
# assert has shipped, so the gate fires the moment they can be unmarked.

def author_questions_landed() -> bool:
    """#809 (FR-AUTHOR-31/32): a grade gap carries its typed, ranged answer."""
    (gap,) = eng7_grade_gaps({})
    return bool(getattr(gap, "answer_kind", ""))


def jev_final_on_accept_landed() -> bool:
    """#806 (FR-AGG-20): the seed's accepted-decision cell is stored `final`."""
    import tempfile

    from aeh.store import open_store

    with tempfile.TemporaryDirectory() as scratch:
        store = open_store(Path(scratch))
        try:
            seed = seed_jev_final(store)
            return score_rows(store, seed)[(STUDENT_A, "C_Q1_aspect1")]["state"] == "final"
        finally:
            store.close()


__all__ = [
    "author_questions_landed", "eng7_draft_questions", "eng7_grade_gaps",
    "jev_final_on_accept_landed",
    "AF22_DIR", "AF23_DIR", "CELL_KINDS", "COHORTS", "ENG7_PASS", "ENG7_QUESTIONS",
    "ENG7_SPEC", "ENG7_TOTAL_MAX", "EXPECTED_REASONS", "EXPECTED_ROLLUP", "JEV_GATE",
    "JEV_THRESHOLD", "JevFinalSeed", "JevFinalWorld", "SEED_BANDS", "STUDENTS", "STUDENT_A",
    "STUDENT_B", "build_eng7_package", "canonical_snapshot", "roster_refs", "score_rows",
    "seed_jev_final", "seed_jev_final_world",
    "eng7_assembly", "eng7_inventory", "eng7_rubric_values", "write_eng7_draft",
]
