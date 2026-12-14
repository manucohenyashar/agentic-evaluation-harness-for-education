"""The VIS world (`console_visual_test_plan.md` §2.4, story T1 / #1080): the seeded world every
Daymark browser case reads, with **every case of the design delta present at least once** and its
expected values written down by hand.

**What it holds.** The shipped ENG7 test (`clarity_world.build_eng7_package`: Q1 = two atomic
1-point aspects, Q2 and Q3 holistic 0–3, out of 8; grade names "pass" ≥ 6 / "fail") administered
to one `synthetic` class of five students. Four have a paper; the fifth (Luis Ortega) has none.
Two runs grade the four papers:

* **rA1** (`RUN_OLD`, 8 Dec) — every cell an ordinary agreeing panel on a low band, so each
  student's total is 2 of 8. It exists only so that a stale-run leak is visible (TC-UI-113).
* **rA2** (`RUN_NEW`, 9 Dec) — the run the console serves. Its sixteen cells are laid out in
  `CELLS` so that each §2.4 case lands exactly once:

  | student | C_Q1_aspect1 (atomic) | C_Q1_aspect2 (atomic) | C_Q2 (holistic) | C_Q3 (holistic) |
  |---|---|---|---|---|
  | Amara Okafor | 0.80 → high | 0.7999 → medium | 0.90 → high | the 2-of-3 disagreement, 0.58 → low, **accepted by the teacher** |
  | Ines Moreau | Jev-final, gate 0.91 → high | 0.5999 → low, **changed by the teacher** | 0.89 → medium | panel 0.92 → high |
  | Jonas Berg | 0.60 → medium | no confidence recorded → "—" | panel 0.95 → high | panel 0.93 → high |
  | Keiko Tanaka | one grader only → provisional (the range) | panel 0.85 → high | panel 0.95 → high | panel 0.94 → high, quote with `<unresolved>` |

  The plan's §2.4 asks for "Q3 atomic"; the shipped ENG7 Q3 is holistic, so the atomic
  boundary cells sit on the two Q1 aspects, which are the package's only atomic lines.

**Bands follow routing** (ADR-69, user decision 2026-12-10): `high` ⇔ confidence ≥ the cell's
auto-accept threshold (0.80 atomic, 0.90 holistic, the gate for a Jev-final cell); `low` ⇔
confidence < 0.60 (`ui_confidence_low_below`'s default); `medium` otherwise; `None` ⇔ no
confidence. `EXPECTED_BANDS` holds each cell's band worked out by hand from that rule — never
computed by the code under test.

**Disclosed stand-ins.** The judge stage is not run. Each cell's verdicts are written as the
real `work_unit` + `verdict` rows the console's grader trail joins (`_CELL_SOURCES_SQL`), the
cell is aggregated by the shipped `aeh.agg.aggregate`, and stored by the shipped
`aeh.agg.write_score`. For the cells whose confidence is a boundary value the plan names, the
aggregated score's `confidence` (and `confidence_base`) is replaced by that value and its
`routing` re-derived with aggregation's own rule (`auto` iff confidence ≥ the cell's threshold) —
aggregate cannot be steered to 0.7999 through its inputs. The Jev-final cell and the provisional
cell are the shipped aggregator's own result, untouched. The teacher's accept and change are
applied by `apply_teacher_actions` through the console's real `review action`.

Every id and timestamp is derived from constants, so two seeds are identical.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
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
from tests.support import clarity_world

COHORT_ID = "vis-eng7"
CLASS_NAME = COHORT_ID
CONSENT_CLASS = "synthetic"
RUN_OLD = "run-vis-ra1"
RUN_NEW = "run-vis-ra2"
RUN_STAMPS = {RUN_OLD: "2026-12-08T18:00:00+00:00", RUN_NEW: "2026-12-09T18:00:00+00:00"}
TEST_NAME = "ENG7-READ-01"
TOTAL_MAX = 8
#: The package's own grade names (`eng7-read-01.package.toml` [grades]) — never the mockups'.
GRADE_NAMES = ("pass", "fail")
PASS_AT = 6

#: The thresholds aggregation applies (`agg/settings.py`) and the low-band knob's default.
ATOMIC_THRESHOLD = 0.80
HOLISTIC_THRESHOLD = 0.90
LOW_BELOW = 0.60
JEV_GATE = 0.91
JEV_THRESHOLD = 0.80
JEV_BUILD = clarity_world.JEV_BUILD

AMARA, INES, JONAS, KEIKO, LUIS = (
    "Amara Okafor", "Ines Moreau", "Jonas Berg", "Keiko Tanaka", "Luis Ortega")
#: Roster order; Luis Ortega is on the list with no paper.
ROSTER = (AMARA, INES, JONAS, KEIKO, LUIS)
PAPERED = (AMARA, INES, JONAS, KEIKO)
NO_PAPER = LUIS

CRITERIA = ("C_Q1_aspect1", "C_Q1_aspect2", "C_Q2", "C_Q3")
SCORING_MODEL = {"C_Q1_aspect1": "atomic", "C_Q1_aspect2": "atomic",
                 "C_Q2": "holistic", "C_Q3": "holistic"}
#: Band -> points, per line, as the shipped spec declares them.
POINTS = {
    "C_Q1_aspect1": {"absent": 0, "present": 1},
    "C_Q1_aspect2": {"absent": 0, "present": 1},
    "C_Q2": {"None": 0, "Limited": 1, "Adequate": 2, "Full": 3},
    "C_Q3": {"None": 0, "Retell": 1, "Change": 2, "Evidenced": 3},
}
#: The quote that carries the reader's unresolved-word markup (VI-131).
UNRESOLVED_QUOTE = "At first Tomas <unresolved>wo...</unresolved> if the lamp mattered."


@dataclass(frozen=True)
class Vote:
    """One grader's ballot: its level, its own confidence, the words it quoted."""

    band: str
    self_confidence: float | None
    quote: str = "quoted words"
    engine: str = "llm"


@dataclass(frozen=True)
class CellPlan:
    """How one cell is seeded. `confidence` set: the aggregated figure is replaced by it
    (`missing` stores no confidence at all); `None`: aggregate's own figure is kept."""

    kind: str
    votes: tuple[Vote, ...]
    confidence: float | None = None
    missing_confidence: bool = False


def _panel(band: str, *, quote: str = "quoted words") -> tuple[Vote, ...]:
    return tuple(Vote(band, c, quote) for c in (0.74, 0.71, 0.77))


#: rA2's sixteen cells (the module docstring's table).
CELLS: dict[tuple[str, str], CellPlan] = {
    (AMARA, "C_Q1_aspect1"): CellPlan("boundary_atomic_high", _panel("present"), 0.80),
    (AMARA, "C_Q1_aspect2"): CellPlan("boundary_atomic_medium", _panel("present"), 0.7999),
    (AMARA, "C_Q2"): CellPlan("boundary_holistic_high", _panel("Full"), 0.90),
    (AMARA, "C_Q3"): CellPlan("disagreement", (
        Vote("Change", 0.88, "He was not sure the light mattered."),
        Vote("Evidenced", 0.64, "In the end he climbed taller than before."),
        Vote("Change", 0.81, "He was proud of the lamp.")), 0.58),
    (INES, "C_Q1_aspect1"): CellPlan("jev_final", (
        Vote("present", None, "Tomas keeps the lamp.", engine="decision"),)),
    (INES, "C_Q1_aspect2"): CellPlan("boundary_low", _panel("absent"), 0.5999),
    (INES, "C_Q2"): CellPlan("boundary_holistic_medium", _panel("Adequate"), 0.89),
    (INES, "C_Q3"): CellPlan("panel", _panel("Retell"), 0.92),
    (JONAS, "C_Q1_aspect1"): CellPlan("boundary_medium_floor", _panel("present"), 0.60),
    (JONAS, "C_Q1_aspect2"): CellPlan("null_confidence", _panel("absent"),
                                      missing_confidence=True),
    (JONAS, "C_Q2"): CellPlan("panel", _panel("Limited"), 0.95),
    (JONAS, "C_Q3"): CellPlan("panel", _panel("Retell"), 0.93),
    (KEIKO, "C_Q1_aspect1"): CellPlan("provisional", (Vote("present", 0.72),)),
    (KEIKO, "C_Q1_aspect2"): CellPlan("panel", _panel("present"), 0.85),
    (KEIKO, "C_Q2"): CellPlan("panel", _panel("Full"), 0.95),
    (KEIKO, "C_Q3"): CellPlan("panel_unresolved", _panel("Evidenced", quote=UNRESOLVED_QUOTE),
                              0.94),
}

#: rA1: every cell an agreeing panel on a low band (each student 2 of 8).
OLD_BANDS = {"C_Q1_aspect1": "present", "C_Q1_aspect2": "absent", "C_Q2": "Limited",
             "C_Q3": "None"}
OLD_CONFIDENCE = {"atomic": 0.85, "holistic": 0.95}

# --- the hand-computed expectations ---------------------------------------------------------

#: The band each rA2 cell must read under ADR-69, worked out by hand from the rule above.
EXPECTED_BANDS: dict[tuple[str, str], str | None] = {
    (AMARA, "C_Q1_aspect1"): "high",     # 0.80 ≥ 0.80 atomic
    (AMARA, "C_Q1_aspect2"): "medium",   # 0.7999 < 0.80, ≥ 0.60
    (AMARA, "C_Q2"): "high",             # 0.90 ≥ 0.90 holistic
    (AMARA, "C_Q3"): "low",              # 0.58 < 0.60
    (INES, "C_Q1_aspect1"): "high",      # Jev-final: 0.91 is the gate it met
    (INES, "C_Q1_aspect2"): "low",       # 0.5999 < 0.60
    (INES, "C_Q2"): "medium",            # 0.89 < 0.90 holistic, ≥ 0.60
    (INES, "C_Q3"): "high",              # 0.92 ≥ 0.90
    (JONAS, "C_Q1_aspect1"): "medium",   # 0.60 is not < 0.60, and < 0.80
    (JONAS, "C_Q1_aspect2"): None,       # no confidence → "—"
    (JONAS, "C_Q2"): "high",
    (JONAS, "C_Q3"): "high",
    (KEIKO, "C_Q1_aspect1"): None,       # see EXPECTED_PROVISIONAL: its figure is aggregate's
    (KEIKO, "C_Q1_aspect2"): "high",     # 0.85 ≥ 0.80
    (KEIKO, "C_Q2"): "high",
    (KEIKO, "C_Q3"): "high",
}
#: Keiko's Q1 aspect 1 is one grader's word: provisional whatever its figure (FR-AGG-07), so its
#: band is checked against the read, not hand-fixed. It is the world's provisional total.
PROVISIONAL_CELL = (KEIKO, "C_Q1_aspect1")

#: The stored confidence of each overridden cell, exactly (the boundary values).
EXPECTED_CONFIDENCE: dict[tuple[str, str], float | None] = {
    key: (None if plan.missing_confidence else plan.confidence)
    for key, plan in CELLS.items() if plan.confidence is not None or plan.missing_confidence
}
EXPECTED_CONFIDENCE[(INES, "C_Q1_aspect1")] = JEV_GATE

#: The routing each cell's figure implies under aggregation's own rule.
EXPECTED_ROUTING: dict[tuple[str, str], str] = {
    (AMARA, "C_Q1_aspect1"): "auto", (AMARA, "C_Q1_aspect2"): "queued",
    (AMARA, "C_Q2"): "auto", (AMARA, "C_Q3"): "queued",
    (INES, "C_Q1_aspect1"): "auto", (INES, "C_Q1_aspect2"): "queued",
    (INES, "C_Q2"): "queued", (INES, "C_Q3"): "auto",
    (JONAS, "C_Q1_aspect1"): "queued", (JONAS, "C_Q1_aspect2"): "provisional",
    (JONAS, "C_Q2"): "auto", (JONAS, "C_Q3"): "auto",
    (KEIKO, "C_Q1_aspect1"): "provisional", (KEIKO, "C_Q1_aspect2"): "auto",
    (KEIKO, "C_Q2"): "auto", (KEIKO, "C_Q3"): "auto",
}

#: The level each rA2 cell holds before review (a panel's median; the disagreement's
#: Change/Evidenced/Change is Change).
EXPECTED_LEVELS: dict[tuple[str, str], str] = {
    (AMARA, "C_Q1_aspect1"): "present", (AMARA, "C_Q1_aspect2"): "present",
    (AMARA, "C_Q2"): "Full", (AMARA, "C_Q3"): "Change",
    (INES, "C_Q1_aspect1"): "present", (INES, "C_Q1_aspect2"): "absent",
    (INES, "C_Q2"): "Adequate", (INES, "C_Q3"): "Retell",
    (JONAS, "C_Q1_aspect1"): "present", (JONAS, "C_Q1_aspect2"): "absent",
    (JONAS, "C_Q2"): "Limited", (JONAS, "C_Q3"): "Retell",
    (KEIKO, "C_Q1_aspect1"): "present", (KEIKO, "C_Q1_aspect2"): "present",
    (KEIKO, "C_Q2"): "Full", (KEIKO, "C_Q3"): "Evidenced",
}

#: The teacher's actions `apply_teacher_actions` posts: (student, line) -> (decision, band).
TEACHER_ACTIONS: dict[tuple[str, str], tuple[str, str | None]] = {
    (AMARA, "C_Q3"): ("accept", None),
    (INES, "C_Q1_aspect2"): ("edit", "present"),
}
#: The AI's confidence before each review, which the screen keeps beside "Confirmed by you".
CONFIDENCE_BEFORE_REVIEW = {(AMARA, "C_Q3"): 0.58, (INES, "C_Q1_aspect2"): 0.5999}

#: rA2's points per student before review (EXPECTED_LEVELS through POINTS) and after it.
EXPECTED_TOTALS_BEFORE_REVIEW = {AMARA: 7, INES: 4, JONAS: 3, KEIKO: 8}
EXPECTED_TOTALS = {AMARA: 7, INES: 5, JONAS: 3, KEIKO: 8}
#: The provisional ranges before review, worked by hand: a queued or provisional cell may land
#: on any of its line's points, the settled cells are fixed. Amara: 1 + 3 settled, + [0..1]
#: (aspect 2) + [0..3] (Q3) = 4–8. Ines: 1 + 1 settled, + [0..1] + [0..3] = 2–6. Both ranges
#: reach the pass line, so M-GRADE records them; Keiko's 7–8 and Jonas's 3–5 never cross it, so
#: no range is stored for them (a range is shown only when the grade is at risk).
EXPECTED_PROVISIONAL_RANGE = {AMARA: (4, 8), INES: (2, 6)}
NO_RANGE = (JONAS, KEIKO)
EXPECTED_GRADES = {AMARA: "pass", INES: "fail", JONAS: "fail", KEIKO: "pass"}
#: rA1's totals: every student 1 + 0 + 1 + 0 = 2 of 8, "fail".
EXPECTED_OLD_TOTALS = {name: 2 for name in PAPERED}

#: TC-UI-113's hand constants for the mockups' Amara case (Amara, Q3).
AMARA_CASE = {
    "student": AMARA,
    "criterion": "C_Q3",
    "grader_confidence_pct": (88, 64, 81),
    "grader_levels": ("Change", "Evidenced", "Change"),
    "final_confidence_pct": 58,
    "final_band_word": "Low",
    "basis": ("graders agreed 2 of 3 · their own confidence 64–88% · evidence quoted · "
              "handwriting read 97%"),
    "after_accept": "Confirmed by you",
}


# --- the seed --------------------------------------------------------------------------------

@dataclass(frozen=True)
class VisWorld:
    """The ids a case addresses."""

    cohort_id: str
    package_id: str
    package_version_id: str
    run_old: str
    run_new: str
    #: student full name -> student ref
    refs: dict[str, str]
    #: student full name -> submission id (papered students only)
    submissions: dict[str, str]


def ref_of(name: str) -> str:
    return "vis-" + name.split()[0].lower()


def submission_of(name: str) -> str:
    return f"sub-{COHORT_ID}-{name.split()[0].lower()}"


#: The handwriting reading each papered student's page carries (`document_region.ocr_conf`).
#: Amara's 0.97 is the AMARA_CASE constant the mockups name; the others are ordinary reads so
#: every papered student has a `reading_confidence` and Luis, with no paper, has none.
READING_CONFIDENCE: dict[str, float] = {
    AMARA: 0.97, INES: 0.96, JONAS: 0.94, KEIKO: 0.95,
}


def _seed_documents(tx: Any, submissions: dict[str, str]) -> None:
    """The papered students' documents and one transcribed region each.

    The confidence reads take a cell's `reading_confidence` from `document_region.ocr_conf`
    (`console/confidence_reads.py`), and the AI-decisions no-paper lens counts the students
    with no `document` row. Without these rows the served world disagreed with its own
    `AMARA_CASE` constant ("handwriting read 97%") and called every papered student paperless.
    """
    for name, submission_id in submissions.items():
        document_id = f"doc-{COHORT_ID}-{name.split()[0].lower()}"
        tx.execute(
            "INSERT INTO document (document_id, submission_id, content_hash) "
            "VALUES (:d, :s, :h)",
            d=document_id, s=submission_id, h=f"sha256:{document_id}")
        tx.execute(
            "INSERT INTO document_region (region_id, document_id, page_no, element_kind, "
            "ocr_conf) VALUES (:r, :d, 1, 'transcribed_text', :c)",
            r=f"reg-{document_id}", d=document_id, c=READING_CONFIDENCE[name])


def _work_id(run_id: str, submission_id: str, criterion_id: str, seat: int) -> str:
    return f"w-{run_id}-{submission_id}-{criterion_id}-{seat}"


def _threshold(criterion_id: str) -> float:
    return HOLISTIC_THRESHOLD if SCORING_MODEL[criterion_id] == "holistic" else ATOMIC_THRESHOLD


def _stored_verdicts(run_id: str, submission_id: str, criterion: Any,
                     votes: tuple[Vote, ...]) -> tuple[Any, ...]:
    from aeh.judge.results import StoredVerdict

    return tuple(
        StoredVerdict(
            work_id=_work_id(run_id, submission_id, criterion.criterion_id, seat),
            judge_id="jev-seat" if vote.engine == "decision" else f"judge-{seat + 1}",
            band=vote.band, band_ordinal=clarity_world._ordinal(criterion, vote.band),
            cited_spans=({"text": vote.quote},), evidence_sufficient=True, uncited=False,
            self_confidence=vote.self_confidence, scoring_engine=vote.engine,
            gate_confidence=JEV_GATE if vote.engine == "decision" else None)
        for seat, vote in enumerate(votes))


def _write_ledger(tx: Any, run_id: str, submission_id: str, criterion_id: str,
                  verdicts: tuple[Any, ...]) -> None:
    """The `work_unit` + `verdict` (+ accepted pre-screen) rows the grader trail joins."""
    for verdict in verdicts:
        tx.execute(
            "INSERT INTO work_unit (work_id, submission_id, stage, status, run_id, "
            "criterion_id, judge_id, origin, attempts) VALUES (:w, :s, 'score', 'done', :r, "
            ":c, :j, 'base', 1)",
            w=verdict.work_id, s=submission_id, r=run_id, c=criterion_id, j=verdict.judge_id)
        tx.execute(
            "INSERT INTO verdict (verdict_id, work_id, judge_id, band, band_ordinal, "
            "self_confidence, cited_spans, evidence_sufficient, uncited, scoring_engine, "
            "engine_build) VALUES (:v, :w, :j, :b, :o, :sc, :cs, 1, 0, :e, :eb)",
            v=f"v-{verdict.work_id}", w=verdict.work_id, j=verdict.judge_id, b=verdict.band,
            o=verdict.band_ordinal, sc=verdict.self_confidence,
            cs=json.dumps([dict(span) for span in verdict.cited_spans]),
            e=verdict.scoring_engine,
            eb=JEV_BUILD if verdict.scoring_engine == "decision" else None)
        if verdict.scoring_engine == "decision":
            tx.execute(
                "INSERT INTO decision_prescreen (work_id, run_id, submission_id, criterion_id, "
                "engine_build, outcome, gate_confidence, band_confidence, argmax_band, "
                "threshold) VALUES (:w, :r, :s, :c, :b, 'accepted', :g, :g, :band, :th)",
                w=verdict.work_id, r=run_id, s=submission_id, c=criterion_id, b=JEV_BUILD,
                g=JEV_GATE, band=verdict.band, th=JEV_THRESHOLD)


def _pinned(score: Any, criterion_id: str, plan: CellPlan) -> Any:
    """The disclosed stand-in: a boundary figure in place of the aggregated one, with the
    routing aggregation's own rule gives that figure."""
    if plan.missing_confidence:
        return dataclasses.replace(score, confidence=None, confidence_base=None,
                                   routing="provisional", state="provisional_unreviewed")
    if plan.confidence is None:
        return score
    routing = "auto" if plan.confidence >= _threshold(criterion_id) else "queued"
    return dataclasses.replace(score, confidence=plan.confidence,
                               confidence_base=plan.confidence, routing=routing,
                               state="final", caps_fired=())


def _create_run(store: Any, run_id: str, version: str) -> None:
    from aeh.conf import CohortRef, resolve_run_config
    from aeh.orch import Orchestrator
    from tests.support.conf_builders import edge_cfg

    resolved = resolve_run_config(edge_cfg(), CohortRef(cohort_id=COHORT_ID,
                                                       consent_class=CONSENT_CLASS))
    Orchestrator(store, clock=lambda: RUN_STAMPS[run_id]).create_run(
        COHORT_ID, version, resolved, run_id=run_id)


def seed_vis_world(store: Any, *, grades: bool = True) -> VisWorld:
    """Seed the VIS world into `store` (the module docstring). `grades` runs M-GRADE's own
    pass over both runs, so the results reads hold every papered student."""
    from aeh.agg import aggregate, write_score
    from aeh.orch.cohorts import RosterEntry, create_cohort
    from aeh.pkg import PackageCatalog

    package_id, version = clarity_world.build_eng7_package(store)
    refs = {name: ref_of(name) for name in ROSTER}
    create_cohort(store, COHORT_ID, CONSENT_CLASS,
                  [RosterEntry(full_name=name, student_ref=refs[name]) for name in ROSTER],
                  created_at=clarity_world.STAMP)
    submissions = {name: submission_of(name) for name in PAPERED}
    cohort = store.cohort(COHORT_ID)
    with cohort.transaction() as tx:
        for name, submission_id in submissions.items():
            tx.execute("INSERT INTO submission (submission_id, cohort_id, student_ref) "
                       "VALUES (:s, :c, :r)", s=submission_id, c=COHORT_ID, r=refs[name])
        _seed_documents(tx, submissions)
    for run_id in (RUN_OLD, RUN_NEW):
        _create_run(store, run_id, version)

    catalog = PackageCatalog(store.package(package_id), package_id=package_id)
    criteria = {cid: clarity_world._criterion(catalog, version, cid) for cid in CRITERIA}
    signals = clarity_world._favourable_signals()
    config = SimpleNamespace(auto_threshold_atomic=ATOMIC_THRESHOLD,
                             auto_threshold_holistic=HOLISTIC_THRESHOLD)
    with cohort.transaction() as tx:
        for name, submission_id in submissions.items():
            for criterion_id in CRITERIA:
                criterion = criteria[criterion_id]
                # rA1: an agreeing panel on the low band.
                model = SCORING_MODEL[criterion_id]
                old = _stored_verdicts(RUN_OLD, submission_id, criterion,
                                       _panel(OLD_BANDS[criterion_id]))
                _write_ledger(tx, RUN_OLD, submission_id, criterion_id, old)
                score = aggregate(old, criterion, signals, config=config)
                write_score(tx, RUN_OLD, submission_id, _pinned(
                    score, criterion_id, CellPlan("panel", (), OLD_CONFIDENCE[model])),
                    signals)
                # rA2: the planned cell.
                plan = CELLS[(name, criterion_id)]
                verdicts = _stored_verdicts(RUN_NEW, submission_id, criterion, plan.votes)
                _write_ledger(tx, RUN_NEW, submission_id, criterion_id, verdicts)
                score = aggregate(verdicts, criterion, signals, config=config,
                                  **({"confident_majority_final": False}
                                     if plan.kind == "disagreement" else {}))
                write_score(tx, RUN_NEW, submission_id, _pinned(score, criterion_id, plan),
                            signals)
        # Both runs finished grading: a stand-in for the orchestrator's own completion, which
        # this seed does not drive (the run row's status and its two timestamps).
        for run_id, stamp in RUN_STAMPS.items():
            tx.execute("UPDATE run SET status = 'complete', started_at = :s, completed_at = :c "
                       "WHERE run_id = :r", s=stamp, c=stamp.replace("T18", "T19"), r=run_id)
    if grades:
        from aeh.grade import open_grade

        for run_id in (RUN_OLD, RUN_NEW):
            open_grade(store).compute_all(run_id)
    return VisWorld(cohort_id=COHORT_ID, package_id=package_id, package_version_id=version,
                    run_old=RUN_OLD, run_new=RUN_NEW, refs=refs, submissions=submissions)


def score_rows(store: Any, run_id: str = RUN_NEW) -> dict[tuple[str, str], dict[str, Any]]:
    """A run's stored `criterion_score` rows, keyed `(student full name, criterion_id)`."""
    names = {submission_of(name): name for name in PAPERED}
    rows = store.cohort(COHORT_ID).query(
        "SELECT * FROM criterion_score WHERE run_id = :r", r=run_id)
    return {(names[str(r["submission_id"])], str(r["criterion_id"])): dict(r) for r in rows}


def expected_points(levels: dict[tuple[str, str], str]) -> dict[str, int]:
    """Each student's total for a level map, through the spec's points table."""
    totals: dict[str, int] = {}
    for (name, criterion_id), band in levels.items():
        totals[name] = totals.get(name, 0) + POINTS[criterion_id][band]
    return totals


def apply_teacher_actions(port: int, world: VisWorld) -> list[dict[str, Any]]:
    """Post `TEACHER_ACTIONS` through the console's real `review action` (the same request
    the Review screen sends), returning the console's answers."""
    from tests.support.console_redesign_world import _action

    answers = []
    # The blind sample (FR-CONSOLE-89) would hold back whichever lines it draws on both runs,
    # hiding the cells and totals the censuses compare. The teacher skips it on each run first.
    # That uses the console's own `blind-sample skip`, so every value reads in full.
    for run_id in (world.run_old, world.run_new):
        answers.append(_action(port, "blind-sample skip", {"run_id": run_id}))
    for (name, criterion_id), (decision, band) in TEACHER_ACTIONS.items():
        params: dict[str, Any] = {"run_id": world.run_new,
                                  "submission_id": world.submissions[name],
                                  "criterion_id": criterion_id, "decision": decision}
        if band is not None:
            params["new_band"] = band
        answers.append(_action(port, "review action", params))
    return answers


__all__ = [
    "AMARA", "AMARA_CASE", "CELLS", "CONFIDENCE_BEFORE_REVIEW", "COHORT_ID", "CRITERIA",
    "EXPECTED_BANDS", "EXPECTED_CONFIDENCE", "EXPECTED_GRADES", "EXPECTED_LEVELS",
    "EXPECTED_OLD_TOTALS", "EXPECTED_PROVISIONAL_RANGE", "EXPECTED_ROUTING", "EXPECTED_TOTALS",
    "EXPECTED_TOTALS_BEFORE_REVIEW", "GRADE_NAMES", "INES", "JONAS", "KEIKO", "LUIS", "NO_PAPER",
    "PAPERED", "POINTS", "PROVISIONAL_CELL", "ROSTER", "RUN_NEW", "RUN_OLD", "SCORING_MODEL",
    "TEACHER_ACTIONS", "UNRESOLVED_QUOTE", "VisWorld", "apply_teacher_actions",
    "expected_points", "projectable_config", "score_rows", "seed_vis_world",
    "serve_vis_world", "NO_RANGE",
]


# --- the served world -------------------------------------------------------------------------

def projectable_config() -> dict[str, Any]:
    """The configuration the VIS world is served with when a case reads Settings (TC-UI-90).

    The recorded-authoring world's own configuration is a dev-ci profile of model tables only;
    the Settings read projects a *run* configuration (FR-CONF-35), and dev-ci requires the
    cost keys (`FR-CONF-07`), so `/api/v1/config` would refuse on it. This one is the edge
    configuration under the dev-ci profile the world's environment selects, with the cost
    ceiling and currency that profile demands — every setting row projects, so the Settings
    screen renders its four sections. Nothing here reaches a provider: the cases read and
    edit the form, they never start a run."""
    from tests.support.conf_builders import edge_cfg

    return edge_cfg(HARNESS_PROFILE="dev-ci", HARNESS_COST_CEILING="12.50",
                    HARNESS_COST_CURRENCY="USD")


@contextmanager
def serve_vis_world(root: Any, *, teacher_actions: bool = True,
                    spa_dir: Any = None, cfg: dict[str, Any] | None = None,
                    draft: bool = False, draft_package: str = TEST_NAME,
                    extra_classes: tuple[str, ...] = ()) -> Iterator[dict[str, Any]]:
    """The VIS world on a real store behind one loopback console serving rA2, with the
    teacher's accept and change applied through the console's own action. Yields
    `{"origin", "port", "store", "world"}`. Zero egress: the provider seam is the recorded
    fixture provider, as in every browser world here. `spa_dir` serves another built bundle
    (TC-UI-59's metamorphic build); the default is the committed one. `cfg` names the
    configuration the console projects (`projectable_config()` when a case reads Settings);
    the default is the projectable edge configuration, because the route census walks
    /settings and every screen must be readable on this one world.

    `draft` writes the shipped ENG7 draft into the console's authoring folder before the
    first request, so the setup-screen cases that read a draft (TC-UI-78/79) address one
    without running a draft job. `draft_package` names the package the draft stands for: the
    default is the world's own published ENG7 test, and a different id writes a draft-only
    package's ledger row too (the editor's impact banner arm is only for a published test,
    so the layout budgets address an unpublished draft). `extra_classes` seeds further
    classes (one placeholder student each, the store refuses a nameless roster), so a case
    can measure a screen that must stay short with two classes (TC-UI-73's budget)."""
    from aeh.console import serve_console
    from aeh.store import open_store
    from tests.support import console_redesign_world as crw
    from tests.support.env_hygiene import restore_world_env, set_world_env

    store = open_store(root / "data")
    world = seed_vis_world(store)
    if draft:
        path = clarity_world.write_eng7_draft(root / "data" / "authoring", {})
        if draft_package != TEST_NAME:
            from tests.support.clarity_browser import ensure_draft_ledger

            text = path.read_text(encoding="utf-8").replace(
                f'package = "{TEST_NAME}"', f'package = "{draft_package}"')
            path.unlink()
            (path.parent / f"{draft_package}.package.draft.toml").write_text(
                text, encoding="utf-8")
            ensure_draft_ledger(store, draft_package)
    if extra_classes:
        from aeh.orch.cohorts import RosterEntry, create_cohort

        for index, class_id in enumerate(extra_classes):
            create_cohort(
                store, class_id, CONSENT_CLASS,
                [RosterEntry(full_name=f"Extra Student {index + 1}",
                             student_ref=ref_of(f"Extra Student {index + 1}"))],
                created_at=clarity_world.STAMP,
            )
    set_world_env("HARNESS_PROFILE", "dev-ci")
    set_world_env("HARNESS_FIXTURE_DIR", str(crw.RECORDINGS))
    try:
        server = serve_console(store=store, run_id=world.run_new,
                               cfg=cfg if cfg is not None else projectable_config(),
                               spa_dir=spa_dir)
    except BaseException:
        restore_world_env()
        store.close()
        raise
    host, port = server.socket.getsockname()[:2]
    try:
        if teacher_actions:
            apply_teacher_actions(port, world)
        yield {"origin": f"http://{host}:{port}", "port": port, "store": store,
               "world": world}
    finally:
        server.terminate()
        restore_world_env()
        crw._close_console_store(store)
