"""`SEC-15` — the store-interface boundary. Test plan §6.5, TS-57 (issue #150).

*"Attempt free-text and similarity queries against every tier reachable from the scoring path.
No such interface exists; parameterized declared statements only."* — `FR-STORE-08`, Injection /
OWASP A03.

**Two halves, and only one of them is the plan's stated probe.**

The probe §6.5 names is *behavioural*: call into a real `Store` and assert the method is not
there. That needs `M-STORE`, which does not exist, so it lands behind `writtenahead` at the bottom
of this file.

The other half is an **addition**, not a substitute: a source-level scan asserting no module
assembles SQL from anything but a declared statement. It is worth having because it catches the
defect the behavioural probe structurally cannot see — a store with a perfectly clean surface can
still build a `WHERE` clause with an f-string *inside* a declared statement, and every
absence-assertion over the public interface passes while it does.

Design §3.3 is what makes the source half assertable rather than a matter of taste:

    class TierHandle(Protocol):
        def query(self, stmt: Statement, **params) -> Sequence[Row]: ...

A `Statement`, not a `str`; parameters as keywords, not interpolated text. There is no place to
put an injection because there is no place to put free text — a *shape* defence, and a shape is
something a parser can check.

**Why the positive control below is not decoration.** `src/` holds `aeh.conf` and `aeh.prov`, and
neither issues a single SQL statement. "Zero assembled-SQL sites in the source tree" is therefore
true of the tree, true of a scanner that returns `[]` unconditionally, and true of a scanner with
a typo in every pattern — three claims a green result cannot tell apart. The control makes them
distinguishable, and it has already earned its keep: it caught a chain assembled across three
lines that every text-shape rule in the walker walked straight past, which is why `sql_scan` now
asserts on what reaches `execute()` rather than only on what looks like SQL.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support.impl import STORE_MODULE, require
from tests.support.sql_scan import (
    EXECUTE_METHODS,
    execute_call_sites,
    is_search_name,
    scan_module,
    scan_tree,
)

pytestmark = pytest.mark.contract

REPO_ROOT = Path(__file__).resolve().parents[2]

#: The deliberately-bad module the walker is proved against. Outside `src/`, so `scan_tree` does
#: not walk it — a control that failed the assertion it supports would be useless.
BROKEN_SQL_FIXTURE = REPO_ROOT / "tests" / "support" / "broken_sql_fixture.py"


# --- the source-level half (an addition to the plan's probe) ----------------------------------


def test_sec_15_no_module_assembles_a_sql_statement():
    """No module under `src/` or `harness/` builds SQL from anything but a declared statement.

    The oracle is an **artifact assertion over the source tree**: zero sites, each violation
    naming module, file, line and the form it took, so the failure is actionable without opening
    the walker.

    Green today because no module issues SQL at all. That is a real state of the system, not a
    vacuous pass — the control below is what proves the scanner would speak up — and this case
    is the one that fires on the first `M-STORE` commit that reaches for an f-string.
    """
    violations = scan_tree(REPO_ROOT)

    assert not violations, (
        "SEC-15: SQL is being assembled rather than declared. `FR-STORE-08` offers keyed lookup "
        "and declared statements only, and design §3.3 types the argument as `Statement` "
        "precisely so free text has nowhere to go:\n  "
        + "\n  ".join(str(v) for v in violations)
    )


@pytest.mark.parametrize(
    "function, form, kind",
    [
        ("by_name", "f-string", "fstring"),
        ("by_cohort", "concatenation", "concat"),
        ("by_status", "percent formatting", "percent"),
        ("ordered_by", ".format()", "format-call"),
        ("migrate", "executescript", "executescript"),
        ("split_across_lines", "a chain assembled across statements", "computed-statement"),
    ],
)
def test_sec_15_the_walker_catches_every_form_of_assembly(function, form, kind):
    """The positive control, one row per **rule** the walker claims to enforce.

    The `kind` column is the whole assertion, and its absence was a blocker. The first draft
    checked only that *some* violation fell inside the function's line range — and every one of
    these functions is caught twice, once by the rule it is named after and once by the
    execute-argument rule. So disabling four of the six rules outright (review did it, by
    stubbing `_looks_like_sql` to return `False`) left all six rows green. Six assertions
    collapsed to two.

    Asserting the kind pins each rule to the row that exists for it, so a regression names the
    form that stopped being caught rather than reporting nothing at all.
    """
    import ast

    source = BROKEN_SQL_FIXTURE.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(BROKEN_SQL_FIXTURE))
    target = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == function
    )

    within = {
        v.kind for v in scan_module("broken_sql_fixture", BROKEN_SQL_FIXTURE, REPO_ROOT)
        if target.lineno <= v.line <= (target.end_lineno or target.lineno)
    }

    assert kind in within, (
        f"SEC-15: the walker no longer catches {function}() ({form}) by its own rule. It "
        f"reported {sorted(within) or 'nothing'}, and {kind!r} is missing. The control exists "
        "because the real tree issues no SQL, so a silent rule and a clean tree look identical."
    )


#: The legitimate ways a store names a statement. Every one of these must scan clean.
#:
#: One negative control was not enough, and review proved it with measurement: four of these five
#: were flagged by the first draft, including the shape the single control itself wrote. `sql`,
#: `stmt` and `query` are the commonest identifiers in a store module, so a walker that
#: false-positives here reds the build on the first ordinary `M-STORE` commit — a *false* finding,
#: which against this issue's Goal ("fail the build on a finding") is worse than a miss.
DECLARED_FORMS: dict[str, str] = {
    "a module constant, used directly": '''
SELECT_BY_ID = "SELECT id, status FROM work_unit WHERE id = ?"

def fetch(connection, unit_id):
    return connection.execute(SELECT_BY_ID, (unit_id,))
''',
    "a local literal, while an unrelated helper binds the same name": '''
def unrelated_helper(raw):
    stmt = raw.strip()
    return stmt

def fetch(connection, unit_id):
    stmt = "SELECT id, status FROM work_unit WHERE id = ?"
    return connection.execute(stmt, (unit_id,))
''',
    "textwrap.dedent over a multi-line literal": '''
import textwrap

SELECT_BY_ID = textwrap.dedent("""
    SELECT id, status
    FROM work_unit
    WHERE id = ?
""")

def fetch(connection, unit_id):
    return connection.execute(SELECT_BY_ID, (unit_id,))
''',
    "implicit concatenation across lines": '''
def fetch(connection, unit_id):
    return connection.execute(
        "SELECT id, status "
        "FROM work_unit "
        "WHERE id = ?",
        (unit_id,),
    )
''',
    "a table of declared statements": '''
STATEMENTS = {"by_id": "SELECT id, status FROM work_unit WHERE id = ?"}

def fetch(connection, unit_id):
    return connection.execute(STATEMENTS["by_id"], (unit_id,))
''',
}


@pytest.mark.parametrize("form", sorted(DECLARED_FORMS), ids=lambda f: f[:38])
def test_sec_15_the_walker_reports_nothing_against_a_declared_statement(form, tmp_path):
    """The negative controls — the walker must not flag the *correct* forms.

    A scanner that flags everything passes every positive control above and is worthless: the
    first `M-STORE` commit turns it off. So each shape `FR-STORE-08` sanctions gets its own row,
    and the row names the shape so a false positive says which one broke.

    Written into `tmp_path`, not the repository. The first draft wrote its probe into
    `tests/support/` and unlinked it in a `finally` — a killed process left an untracked file
    behind in the tree the sibling case scans.
    """
    probe = tmp_path / "declared_probe.py"
    probe.write_text(DECLARED_FORMS[form], encoding="utf-8")

    violations = scan_module("declared_probe", probe, tmp_path)

    assert not violations, (
        f"SEC-15: the walker flagged a correctly declared statement ({form}). A scanner with "
        "false positives on the sanctioned form is one somebody switches off:\n  "
        + "\n  ".join(str(v) for v in violations)
    )


#: Every place in `src/` or `harness/` that hands a statement to SQLite, as `module:line`.
#:
#: Transcribed rather than computed, for the reason `SEC-14` transcribes the dependency set — the
#: value of the constant is that changing it is a diff somebody reads.
#:
#: **Two entries, and one place SQL actually reaches SQLite.** `M-STORE` routes every statement
#: through a single `_run()` helper, so this list stays something a reviewer reads rather than
#: scrolls. #10 built that helper; #11 added the write queue, its batch `BEGIN`/`COMMIT`/
#: `ROLLBACK` and `Tx.execute`, all of them through `_run`; #12 added the blob store and the
#: lease clock; #13 added the Tier D guard, the purge machinery and the name vocabulary. The
#: line number has moved as each story declared constants above it (710 -> 778 -> 916 -> 1488
#: on this line), which is the re-read this constant exists to force.
#:
#: **The second entry is not a second place SQL reaches SQLite.**
#: `aeh.store:2248` is `LeaseClock._persist`, and the `aeh.pkg` entries are `PackageCatalog`'s writes, reads, guards, validators and the validation surface, each calling `tx.execute(PKG_STATEMENTS[...],
#: ...)` — `Tx.execute` is the module's own declared-statement API and delegates to `_run`, which
#: is still the only site that touches a `sqlite3` cursor. The walker cannot see that, and
#: shouldn't: it flags every `execute()` and asks a human whether the argument is a declared
#: statement with keyword parameters. It is — from the registry, which is the shape
#: `sql_scan._statement_problem` names as sanctioned. `aeh.store:1513` is `_run` itself, moved
#: again by #12's and #13's own declarations. What is passed there is `declared.sql` — an attribute of a declared
#: `Statement`, which is the shape `sql_scan._statement_problem` sanctions — never the parameter,
#: which would mean "whatever the caller passed reaches SQLite unchecked".
#:
#: The line number is part of the entry, so an edit above the site fails this case. That is
#: annoying and it is the point: the constant exists to be re-read, and a site that moved is a
#: site somebody should look at again.
KNOWN_EXECUTE_SITES: frozenset[str] = frozenset({
    # aeh.agg's one site (#360): `write_score`'s `tx.execute` of the declared
    # `AGG_STATEMENTS["upsert_criterion_score"]`, keyword-parameterized, in the
    # caller's transaction (FR-AGG-15, CT-AGG-19).
    "aeh.agg.persistence:51",
    "aeh.agg.persistence:23",
    # aeh.orch's sites: #57's four (the run-row insert, the ledger's batched
    # unit insert with the `SELECT changes()` read in that same
    # transaction — the insert is `OR IGNORE`, so the ledger's own count of what the
    # write did is the only honest one — and the audit-record insert), plus
    # #58's leasing and failure taxonomy (every one from ORCH_STATEMENTS,
    # keyword-parameterized): the guarded lease claim with its changes() read,
    # the heartbeat's lease extension with its changes() read, the sweeper's guarded
    # requeue with its changes() read, the completion with its changes() read, and
    # the failure record with its changes() read. Lines moved with #59's sweep-plan
    # additions, #60's random-arm block in enumerate_units, #60's escalation
    # restructure, #62's residency-gate rewrite (the batch boundary's
    # leased-only check) and #62's report-index migration (Cohort 13) with the
    # statement reshapes it carried (first_open's schedule-ordered probe, the
    # criteria axis folded into by_unit's aggregate), and #62's review fix for
    # the dropped-judges restart hole (the durable `_dropped_judges` read in the
    # claim walk); the sites are the same statements as #57/#58's.
    # #362 (FR-ORCH-28): `mark_cell_phase`'s upsert of the per-cell composition phase,
    # written through the caller's transaction so the phase and the work it stands for
    # commit together.
    # #664 (FR-PIPE-19): the model-pin recording in `create_run` and the pin-reader in
    # `run_records` shifted the file's line numbers; the sites are the same statements
    # as before, and the re-pin is line drift only. `run_lifecycle.py` is unchanged on
    # main, so #664's numbers hold; `enumeration.py` is #597's SQL-ready rewrite, whose
    # sites are main's re-pin.
    # Owner decision 2026-11-22 (retention managed by the OpenRouter account): the rewritten
    # retention recording and `_verify_retention_at_start` in `run_lifecycle.py` moved every
    # later line; same statements, line drift only (+15 before the gate, +31 after it).
    "aeh.orch.run_lifecycle:149",
    "aeh.orch.run_lifecycle:344",
    "aeh.orch.run_lifecycle:349",
    "aeh.orch.run_lifecycle:378",
    "aeh.orch.run_lifecycle:403",
    "aeh.orch.run_lifecycle:415",
    "aeh.orch.run_lifecycle:451",
    "aeh.orch.run_lifecycle:557",
    "aeh.orch.run_lifecycle:575",
    "aeh.orch.run_lifecycle:600",
    "aeh.orch.run_lifecycle:608",
    "aeh.orch.run_lifecycle:702",
    "aeh.orch.enumeration:117",
    "aeh.orch.enumeration:126",
    "aeh.orch.leasing:259",
    "aeh.orch.leasing:274",
    "aeh.orch.leasing:278",
    "aeh.orch.leasing:295",
    "aeh.orch.leasing:303",
    "aeh.orch.leasing:314",
    "aeh.orch.leasing:333",
    "aeh.orch.leasing:337",
    "aeh.orch.leasing:466",
    "aeh.orch.leasing:471",
    "aeh.orch.leasing:599",
    "aeh.orch.leasing:606",
    "aeh.orch.leasing:659",
    "aeh.orch.leasing:663",
    "aeh.orch.leasing:727",
    "aeh.orch.leasing:732",
    "aeh.orch.leasing:762",
    "aeh.orch.leasing:768",
    "aeh.orch.leasing:833",
    "aeh.orch.leasing:835",
    "aeh.orch.escalation:75",
    "aeh.orch.escalation:92",
    "aeh.orch.escalation:242",
    "aeh.orch.escalation:283",
    "aeh.orch.escalation:323",
    "aeh.orch.escalation:317",
    "aeh.orch.escalation:341",
    "aeh.orch.escalation:303",
    "aeh.orch.escalation:395",
    "aeh.orch.escalation:411",
    "aeh.orch.escalation:485",
    "aeh.orch.escalation:481",
    "aeh.orch.escalation:433",
    "aeh.orch.escalation:567",
    # #597's re-pin: the readiness redesign's docstring growth above `mark_cell_phase`'s
    # upsert moved the site 44 -> 49. `ready_cells_with_units` adds no execute site — its
    # read goes through `handle.query`, which is not an execute method — so the site is the
    # same statement, re-read from the walker rather than hand-shifted. The costs sites
    # follow #667's edits on main (240/241).
    # #889 regression-fix re-pin: the run_records import above grew by three lines (49 -> 52);
    # same statement.
    "aeh.orch.composition:55",
    "aeh.orch.costs:243",
    "aeh.orch.costs:244",

    # `record_pause_reason` (#365): the one write that annotates an already-paused run
    # without flipping its state. `pause()` deliberately changes nothing on a paused run,
    # so a run recovery REFUSED to resume - a profile switch, FR-CONF-15 - would keep a
    # stale reason that answers a different question. Declared statement,
    # keyword-parameterized, in the caller's transaction (FR-STORE-08).
    # #996: the judged batch's claim now shares the pass with the nonresponse claim (the
    # nonresponse units ride the same executor seam), and the per-run attempt map is merged
    # rather than replaced — the edit above this site moved its line (534 -> 553).
    "aeh.orch.dispatch:553",
    # #810 (FR-CONSOLE-75): `add_run_metrics` (368, the declared `add_run_metric` with
    # keyword parameters) lands above `record_run_metrics`, which moves 369 -> 389.
    "aeh.orch.reporting:381",
    "aeh.orch.reporting:402",
    # #889 regression-fix re-pin: `_persisted_config_of` lands above it (241 -> 252); same
    # statement.
    "aeh.orch.run_records:252",
    # #612 (live OpenRouter enablement): cohort creation and roster widening write the
    # roster through ORCH_STATEMENTS, and ingest marks interrupted submissions
    # not_reached through INGEST_STATEMENTS - declared statements, keyword parameters,
    # in the caller's transaction (FR-STORE-08). The rest of this re-pin is line drift.
    "aeh.orch.cohorts:141",
    "aeh.orch.cohorts:170",
    "aeh.ingest.sources:64",
    "aeh.orch.escalation:161",
    "aeh.orch.escalation:174",
    "aeh.orch.escalation:155",
    "aeh.orch.escalation:179",
    "aeh.orch.escalation:200",
    "aeh.orch.escalation:196",
    "aeh.orch.escalation:257",
    "aeh.orch.escalation:259",
    # aeh.det's eight sites (#86's six, #87's two): the single-row score upsert in
    # `evaluate`, the batched score upsert in `evaluate_cohort`'s one Tier C
    # transaction, #87's re-derivation upsert in `rederive_for_key_change` (only
    # the rows whose value moved under the corrected key), and #87's audit-record
    # insert in `_append_audit_records` — one site shared by all three grading
    # paths (`evaluate`, `evaluate_cohort`, `rederive_for_key_change`), so the
    # FR-DET-10 column set is written in exactly one place. The four Tier D
    # stat writes rewrite `mcq_item_stats`/`mcq_item_summary` per criterion
    # (delete + insert pairs, so a redelivery is idempotent — CT-DET-08).
    # Every one from DET_STATEMENTS, keyword-parameterized. Lines moved with #60's
    # sorted-merge comment on the cohort registry append; same statements.
    # #990: the audit append splits into the once-only confirmed-blank insert (a
    # derived id, ON CONFLICT DO NOTHING) and the ordinary insert; both declared.
    "aeh.det.evaluator:95",
    "aeh.det.evaluator:256",
    "aeh.det.rederive:159",
    "aeh.det.evaluator:411",
    "aeh.det.evaluator:414",
    # #996: `NonresponseWorker._commit` — the guarded done-marking, its changes() read and
    # the typed-zero upsert that commits together with it (FR-PIPE-24's atomic commit;
    # every statement a declared constant in `ORCH_STATEMENTS`/`DET_STATEMENTS`) — and
    # `_write_audit`'s once-only confirmed-blank insert, the same record the cohort pass
    # appends, idempotent on its fact-derived id. Line drift above moved the evaluator
    # sites (94 -> 95, 225 -> 256, 380/383 -> 411/414): the cohort pass is now the run's
    # manifest members read on their pinned revisions (FR-PIPE-24).
    "aeh.det.worker:145",
    "aeh.det.worker:150",
    "aeh.det.worker:152",
    "aeh.det.worker:195",
    "aeh.det.item_stats:90",
    "aeh.det.item_stats:98",
    "aeh.det.item_stats:106",
    "aeh.det.item_stats:112",
    # The extract sites are #68's line numbers (shifted by #69's second-family pass
    # above the transaction): the one write transaction in
    # `ExtractionWorker.process` — the guarded done-marking, its changes() read, and
    # the evidence row that commits together with it (CT-STORE-03's commit-together;
    # every statement a declared constant in `EXTRACT_STATEMENTS`/`ORCH_STATEMENTS`).
    # (#144's re-pin: the module-level `document_bytes` resolver — the canonical-
    # artifact read `M-EXTRACT` shares with `M-JUDGE`, ~48 lines — landed above the
    # sites; the statements are the same three. Re-read from the walker, never
    # hand-unioned.)
    "aeh.extract.worker:234",
    "aeh.extract.worker:239",
    "aeh.extract.worker:241",
    # The judge sites are #80's line numbers (moved from #79's 1453/1458/1460 by the
    # response-contract work above them: the v17 migration block, the prose-assessment
    # gate, the amendment payload, the extended dispatch loop — then re-pinned once
    # more when the review fix wrapped the reply span parsing in
    # `MalformedResponseError`, which added nine lines above `persist`), and now once
    # more by #81 (the FR-JUDGE-17 composition section in the module docstring, the
    # extended directive, the canonical-document resolver and the citation-grounding
    # gate above `persist`): the one write transaction in `ScoringWorker.persist` — the
    # guarded done-marking, its changes() read, and the verdict row that commits
    # together with it (the extract shape: every statement a declared constant in
    # `JUDGE_STATEMENTS`/`ORCH_STATEMENTS`, keyword-parameterized) — the verdict row's
    # VALUES list now carrying the #80 response columns (cited_spans JSON,
    # evidence_sufficient, uncited), still one declared statement. Re-pinned from the
    # walker's own output: the statements are verified unchanged against the prior
    # baseline, the tripwire diff being the line move alone.
    # (#144's re-pin: the `from aeh.extract import document_bytes` reuse of the
    # canonical-artifact resolver added the import line above the sites; the
    # statements are the same three. Re-read from the walker, never hand-unioned.)
    # #361's durable write: `_record_contract_violations`' `tx.execute` of the declared
    # `JUDGE_STATEMENTS["add_contract_violations"]` upsert (FR-JUDGE-21).
    "aeh.judge.worker:431",
    "aeh.judge.worker:686",
    "aeh.judge.worker:688",
    "aeh.judge.worker:710",
    "aeh.judge.worker:751",
    "aeh.judge.worker:756",
    "aeh.judge.worker:766",
    # #806 FR-JUDGE-39: the confirming judge recorded on the accepted pre-screen row
    # (`record_prescreen_confirmation`), and the changed-row count that tells it it won.
    # #448 (Jev design delta FR-JUDGE-34): the decision-seat pre-screen row, one declared
    # JUDGE_STATEMENTS["insert_prescreen"] with keyword parameters, INSERT OR IGNORE on the work id.
    # The ingest sites are #220's line numbers (the transcription strike loop
    # and the honest-quarantine catch shifted the module; every statement
    # verified unchanged against the prior baseline, the tripwire diff being
    # the line move alone).
    # (#144's re-pin: `select_document_head` gained its `markdown` column, one
    # statement line grown to two above every site; the statements are the same
    # fifteen. Re-read from the walker, never hand-unioned.)
    "aeh.ingest.documents:459",
    "aeh.ingest.documents:448",
    "aeh.ingest.documents:482",
    "aeh.ingest.revision:254",
    "aeh.ingest.revision:277",
    "aeh.ingest.revision:304",
    "aeh.ingest.submissions:55",
    # #355's per-kind split (FR-INGEST-36): `resolve_selection_region` writes a matched
    # option's selection and state together, and `update_region_text` (below) replaces the
    # content of a region that resolved to no declared option — both declared statements,
    # keyword-parameterized.
    "aeh.ingest.clusters:77",
    "aeh.ingest.clusters:78",
    "aeh.ingest.clusters:113",
    "aeh.ingest.clusters:131",
    "aeh.ingest.clusters:136",
    "aeh.ingest.submissions:231",
    "aeh.ingest.submissions:491",
    "aeh.ingest.submissions:503",
    "aeh.ingest.assessment_match:431",
    "aeh.ingest.assessment_match:454",
    "aeh.ingest.uploads:19",
    # #988: an answer's recorded evidence, one declared INSERT per question.
    "aeh.ingest.answer_facts:742",
    # B8: the operator's parked-paper decision (aeh.ingest.decisions) — the assignment of a
    # nameless paper to a roster student and the append-only decision row, both declared
    # INGEST_STATEMENTS with keyword parameters, in the caller's transaction.
    "aeh.ingest.decisions:201",
    "aeh.ingest.decisions:203",
    # #886 (FR-CALIB-17): `assign_identity_parked_paper`'s release of a paper parked only at
    # the identity check, the declared `release_assigned_submission`, keyword-parameterized,
    # in the same transaction as its `assigned` decision.
    "aeh.ingest.decisions:252",
    # The teacher-corrections delta (FR-CONSOLE-64..68, FR-INGEST-41): a matched paper moved to
    # its student and recorded (reassign_paper), a second paper for one student parked
    # (park_second_paper), a listed name corrected and a mistaken entry removed (M-ORCH), and
    # an ungraded paper or the wrong test paper removed (M-STORE's discard housekeeping). Every
    # site passes a declared statement with keyword parameters.
    "aeh.ingest.corrections:107",
    "aeh.ingest.corrections:109",
    "aeh.ingest.corrections:129",
    "aeh.orch.cohorts:241",
    "aeh.orch.cohorts:267",
    "aeh.store.discard:165",
    "aeh.store.discard:166",
    "aeh.store.discard:167",
    "aeh.store.discard:169",
    "aeh.store.discard:174",
    "aeh.store.discard:175",
    "aeh.store.discard:176",
    "aeh.store.discard:233",
    # The pkg sites are #230's line numbers (the verbatim revision copy and the
    # copied-counts statement shifted the module; the tripwire diff being the
    # line move plus one net-new site). Lines moved again with #91's module-level
    # `points_for_band` (the __all__ entry and the delegating method shifted the
    # module); the tripwire diff being the line move alone — the mapping itself
    # reads no SQL, it reads the catalog cache.
    # (#118's re-pin: `record_promotion` joined at the head — the one net-new
    # site, the record row's `INSERT OR REPLACE INTO package_validation` as a
    # declared literal with keyword parameters, the same shape the catalog's
    # own writes ride; #118's validation surface above the module's first site
    # moved every site, and the reference export's tail six moved again under
    # it. Re-read from the walker, never hand-unioned.)
    # (#138's re-pin: the guard-raise surface's HLD naming — the `raised_by`
    # class constant, the `_LOCKED_FIELD_HLD_NAMES` message map and the
    # enriched `_guard` message — landed above every site and moved all
    # seventy-five; the statements are the same ones. Re-read from the walker,
    # never hand-unioned.)
    # (#373's re-pin: `record_validation_baseline` adds FOUR sites to this module — the
    # version-presence check, the criterion's band ordinals, and the UPDATE/INSERT pair
    # that lands the baseline — and, sitting above the catalog class, moves every site
    # below them. Net +4 against the previous pin; every other entry here is the same
    # statement at a new line. Verified by diffing the walker's (module, source-line-text)
    # multiset against main's, not by reading the numbers. Re-read from the walker,
    # never hand-unioned.)
    # #622 re-pin: the score_method / component_of arguments shifted criteria.py,
    # versions.py and catalog.py (line moves only); `aeh.pkg.rubric_methods` is
    # net-new — the derivation upsert, confirm and reads, each a declared
    # PKG_STATEMENTS entry with keyword parameters.
    "aeh.pkg.catalog:194",
    "aeh.pkg.catalog:203",
    "aeh.pkg.catalog:70",
    "aeh.pkg.criteria:135",
    "aeh.pkg.criteria:153",
    "aeh.pkg.criteria:155",
    "aeh.pkg.criteria:157",
    "aeh.pkg.criteria:183",
    "aeh.pkg.criteria:196",
    "aeh.pkg.criteria:199",
    "aeh.pkg.criteria:239",
    "aeh.pkg.criteria:242",
    "aeh.pkg.criteria:264",
    "aeh.pkg.criteria:266",
    "aeh.pkg.criteria:279",
    "aeh.pkg.criteria:281",
    "aeh.pkg.criteria:397",
    "aeh.pkg.criteria:410",
    "aeh.pkg.criteria:44",
    "aeh.pkg.criteria:58",
    "aeh.pkg.criteria:60",
    "aeh.pkg.criteria:62",
    "aeh.pkg.rubric_methods:205",
    "aeh.pkg.rubric_methods:106",
    "aeh.pkg.rubric_methods:125",
    "aeh.pkg.rubric_methods:132",
    "aeh.pkg.versions:124",
    "aeh.pkg.versions:33",
    "aeh.pkg.versions:42",
    "aeh.pkg.versions:46",
    "aeh.pkg.versions:53",
    "aeh.pkg.versions:57",
    "aeh.pkg.versions:105",
    "aeh.pkg.validation:232",
    "aeh.pkg.validation:410",
    "aeh.pkg.validation:249",
    "aeh.pkg.validation:296",
    "aeh.pkg.validation:311",
    "aeh.pkg.validation:347",
    "aeh.pkg.validation:343",
    "aeh.pkg.validation:42",
    "aeh.pkg.validation:50",
    "aeh.pkg.validation:58",
    "aeh.pkg.validation:102",
    # #525's re-pin: the docstring extension over `record_validation_baseline`
    # (decision (a), the published append-only exception) moved the module's
    # seven sites; the statements are the same seven. Re-read from the walker,
    # never hand-unioned.
    "aeh.pkg.validation:246",
    "aeh.pkg.validation_reads:35",
    "aeh.pkg.validation_reads:27",
    "aeh.pkg.criteria:259",
    "aeh.pkg.criteria:274",
    "aeh.pkg.policy_and_keys:49",
    "aeh.pkg.policy_and_keys:50",
    "aeh.pkg.policy_and_keys:128",
    "aeh.pkg.policy_and_keys:126",
    "aeh.pkg.policy_and_keys:180",
    "aeh.pkg.policy_and_keys:218",
    "aeh.pkg.policy_and_keys:226",
    "aeh.pkg.policy_and_keys:185",
    "aeh.pkg.setup_records:29",
    "aeh.pkg.policy_and_keys:223",
    "aeh.pkg.exchange:143",
    "aeh.pkg.exchange:317",
    "aeh.pkg.exchange:331",
    "aeh.pkg.exchange:323",
    "aeh.pkg.exchange:338",
    "aeh.pkg.versions:41",
    "aeh.pkg.setup_records:64",
    "aeh.pkg.setup_records:119",
    "aeh.pkg.setup_records:67",
    "aeh.pkg.setup_records:127",
    "aeh.pkg.setup_records:131",
    "aeh.pkg.setup_records:194",
    "aeh.pkg.setup_records:257",
    "aeh.pkg.policy_and_keys:253",
    "aeh.pkg.setup_records:225",
    "aeh.pkg.policy_and_keys:254",
    "aeh.pkg.setup_records:277",
    "aeh.pkg.setup_records:371",
    "aeh.pkg.setup_records:363",
    "aeh.pkg.setup_records:347",
    "aeh.pkg.setup_records:367",
    "aeh.pkg.setup_records:331",
    "aeh.pkg.setup_records:339",
    # #885 (migration P1): the marked-example bands' upsert, a declared statement with
    # keyword parameters (`upsert_calibration_example_mark`).
    "aeh.pkg.setup_records:404",
    # #887 (migration 18): the clarified version's gate record — open, plan (and the
    # read-back of the claim in the same transaction), release, settle — each a declared
    # statement with keyword parameters.
    "aeh.pkg.setup_records:437",
    "aeh.pkg.setup_records:460",
    "aeh.pkg.setup_records:462",
    "aeh.pkg.setup_records:470",
    "aeh.pkg.setup_records:484",
    # #887: a class's read papers copied into the calibration cohort its R1 pass runs in
    # (`COPY_STATEMENTS`, every column named, keyword parameters).
    "aeh.ingest.copies:140",
    "aeh.ingest.copies:142",
    "aeh.ingest.copies:144",
    "aeh.ingest.copies:146",
    "aeh.ingest.copies:148",
    "aeh.pkg.in_memory:67",
    "aeh.pkg.in_memory:153",
    "aeh.pkg.in_memory:376",
    "aeh.pkg.in_memory:393",
    "aeh.pkg.in_memory:402",
    "aeh.pkg.in_memory:384",
    "aeh.pkg.in_memory:387",
    "aeh.pkg.in_memory:380",
    "aeh.pkg.exchange:52",
    "aeh.pkg.exchange:142",
    "aeh.pkg.exchange:140",
    # Lines moved with #234's chain-completeness guard (the IncompleteMigrationChainError
    # class and the COMPLETE_SCHEMA_VERSIONS pin, both above the first site), again with
    # #269's _VersionOrderedRegistry, again with #61's run-lifecycle statements landing
    # in store.py, and again with #97's and #78's contributions named in the refusal's
    # text, and again with #62's pin bump (Cohort 14→15 for the report-index
    # migration) adding a line above each; the sites are the same statements as before.
    # (#92's re-pin: the 15→16 pin bump and the refusal text's eighth contributor added
    # three lines above each site — re-read from the walker, never hand-unioned.)
    # (#101's re-pin: the 17→18 pin bump after #80 took Cohort 17 — the refusal text's
    # ninth and tenth contributors (`aeh.grade`, then `aeh.integ` at the merge) and the
    # class docstring's contributor list moved each site; re-read from the walker,
    # never hand-unioned.)
    # (#110's re-pin: Durable's pin bump to 6 and the refusal text's eleventh
    # contributor (`aeh.review`) moved each site two lines; the sites are the same
    # statements as before. Re-read from the walker, never hand-unioned.)
    # (#103's re-pin, twice: the pin table's history note grew two lines and each
    # site moved with it, then the purge's pure-refusal-trigger carve-out (the
    # helper and its comment above `_SELECT_COHORT_TRIGGERS_VIEWS`) moved them
    # again; the sites are the same statements as before. Re-read from the walker,
    # never hand-unioned.)
    # (#118's re-pin: the validation-record wording and the append-only-audit
    # note landed in the refusal's contributor text and the durable tier's
    # migration registration moved both sites; the statements are the same
    # two. Re-read from the walker, never hand-unioned.)
    "aeh.store.connection:125",
    "aeh.store.leases:168",
    # The #118 stats sites: `promote`'s Tier D record — the unclaimed-audits
    # sourcing read, the label claim (the record's own declared statement),
    # the two post-claim cohort reads — plus the per-criterion figures write
    # and `criterion_figures`' fixture seed in `cohort_with_mixed_revisions`.
    # Every one a declared `STATS_STATEMENTS` statement with keyword
    # parameters (FR-STORE-08); the module's other reads go through tier
    # handles, which are not census sites. Pinned from the walker.
    # (#881's re-pin: one import line moved every site down one, and the figures write
    # gained the earlier-administrations read beside it — `select_earlier_criterion_stats`,
    # a declared statement with keyword parameters, the cumulative figure's input.)
    "aeh.stats.promotion:226",
    "aeh.stats.promotion:237",
    "aeh.stats.promotion:243",
    "aeh.stats.promotion:254",
    "aeh.stats.promotion:263",
    "aeh.stats.promotion:259",
    "aeh.stats.promotion:327",
    "aeh.stats.promotion:335",
    "aeh.stats.revisions:41",
    # The synth site is #97's line number: the single narrative INSERT, declared in
    # SYNTH_STATEMENTS with keyword parameters — the write the ADR-8 primary key
    # conflicts a duplicate on. The module's reads go through `store.cohort(...).query()`,
    # which is not a census site (FR-STORE-08). (Line moved once with the reviewer's
    # isolation check on the payload-less document fallback, again with #98's
    # score-claim ladder and pattern list landing above the write, again with the
    # reviewer's pattern-tightening disclosures expanding the comments above it;
    # again with #523's MC-only helpers landing in the resolution section above the
    # write, again with #668's roster-identity read landing beside `_evidence` — same
    # statement, re-pinned from the walker each time.)
    "aeh.synth.worker:384",
    # The grade sites are #104's line numbers (the module's own write surface, every
    # one from GRADE_STATEMENTS or a raw fixture DDL string, keyword-parameterized):
    # `compute_all`'s five pass writes (demote/insert/settle/queue-row/queue-clear),
    # `_grade_one`'s five single-submission writes (the same statements on the
    # per-submission path), `finalize_batch`'s settlement write, `amend`'s
    # demote-and-reinsert pair, and the two cohort-fixture seams' three writes each —
    # a cohort INSERT, a submission INSERT and the module's own `insert_grade` — in
    # `cohort_with_mixed_revisions` and #104's `_reference_export_cohort` (the golden
    # export's reproducible reference cohort; the rows are the rows the service
    # writes). The v18 migration's rebuild statements are a `Migration(...)` object
    # the store's runner executes, not call sites here; the module's reads go through
    # `store.cohort(...).query()` / the package handle's `query()`, which are not
    # census sites (FR-STORE-08) — the #104 rollup and export accessors
    # (`criterion_band_figures`, `separated_rollup`, `rollup_findings`) are reads and
    # added none. (Moved once as a block,
    # +21: the `panel_refused` presentation field the CT-AGG-07 consumer
    # differential demanded — `GradeComputation`'s disclosure of the
    # breaker-refused criteria — landing above every site; moved again, the six
    # sites after the service's coverage helper, +45: the derived
    # `_grades_by_state` the CT-SYNTH-05 consumer differential demanded — the
    # class's states as they stand, not the stored rows alone; and once more, the
    # same six, +5: the `_row_value` idiom inside the derivation, which keeps the
    # CT-PKG-05 single-reader gate from reading `["points"]` outside `aeh.pkg`;
    # and once more as a block, +9: `_settlement_state`'s docstring and
    # `input_missing` parameter — the recovered-incomplete defect fix reads this
    # pass's verdict, not the prior revision's counters; and once more as a block,
    # +17: #102's degenerate-range fix (the pinned-reading bullet and the
    # `boundary_risk` docstring's positive-width disclosure above every site —
    # the sites are the same statements as #101's; re-pinned from the walker,
    # never hand-unioned.) TS-39's re-pin, once more as a block, +6: the
    # `select_current_grade` statement gained its `policy_version`/`answer_key_ref`
    # projection (the statement had omitted columns `_as_submission_grade` reads,
    # crashing every `compute_one` — TC-GRADE-13 step 7 is the regression case);
    # five disclosure lines above every site below the statements dict. #104's
    # re-pin, once more as a block: the rollup/export surfaces landed between the
    # statements dict and the service, and `_reference_export_cohort` added its
    # three fixture writes at the tail. Same statements plus three; re-read from
    # the walker, never hand-unioned. #103's re-pin: +4 sites (the no-op
    # amendment's in-place settlement, the amendment's durable `audit_record`
    # append, `finalize_batch`'s finalization-path metric, and
    # `record_grade_signals`' durable signal flush — every one a declared
    # GRADE_STATEMENTS statement with keyword parameters, the FR-STORE-08
    # discipline), the rest moved with the docstring and statement edits above
    # them. Re-read from the walker, never hand-unioned.
    "aeh.grade.service:444",
    "aeh.grade.service:453",
    "aeh.grade.service:461",
    "aeh.grade.service:472",
    "aeh.grade.service:451",
    "aeh.grade.service:546",
    "aeh.grade.service:572",
    "aeh.grade.service:578",
    "aeh.grade.service:609",
    "aeh.grade.service:618",
    "aeh.grade.finalization:169",
    "aeh.grade.finalization:187",
    "aeh.grade.amendments:130",
    "aeh.grade.amendments:157",
    "aeh.grade.amendments:163",
    "aeh.grade.amendments:236",
    "aeh.grade.rollups:91",
    "aeh.grade.rollups:75",
    "aeh.grade.rollups:86",
    "aeh.grade.exports:73",
    "aeh.grade.exports:79",  # #620: the reference roster's names (inline SQL, as its neighbours)
    "aeh.grade.exports:83",
    "aeh.grade.exports:88",
    "aeh.grade.signals:162",
    # The integ sites, **twelve until `#432` and four after it**. The module's write SET is
    # unchanged (`CT-INTEG-04` pins it); what changed is that one `verify` now issues its
    # cohort-tier routing writes from a single batched loop instead of from six separate
    # `tx.execute` call sites scattered through the routing ladder, and its six rate
    # emissions from one statement instead of six. All are still INTEG_STATEMENTS with
    # keyword parameters, and the module's reads still go through
    # `store.cohort(...).query()`, which is not a census site (FR-STORE-08).
    #
    #   1186  `upsert_six_metrics` — the six per-cell rates, one statement (was six)
    #   1188  `upsert_alert` — the span-verification alert, above threshold only
    #   1272  `_record_routed`'s `write_integrity_post` — #363 (FR-INTEG-10): the panel
    #         state this cell was routed on, as `cell_phase`'s `integrity_post` row, which
    #         is what makes a repeat `verify` route nothing across a process restart
    #   1442  the batched routing loop — every `insert_unit` route, the escalation pair,
    #         the review unit, `mark_extract_done`, `bump_retries` and `enqueue_review`,
    #         issued from one site inside one transaction
    #
    # The collapse is the point of #432 and not a loss of coverage: the loop's statements
    # are the same declared statements, chosen by key, and the write-set case
    # (`TC-INTEG-C16`/`CT-INTEG-04`) asserts what lands rather than where it was issued.
    "aeh.integ.gate:313",
    "aeh.integ.gate:315",
    "aeh.integ.gate:401",
    "aeh.integ.gate:584",
    # The conform site is #133's: the fixture cohort's INSERT OR IGNORE on the
    # ephemeral store `ingest_one` opens, keyword-parameterized -- the same
    # bootstrap insert the security suite's fixture surface makes before its
    # ingests (`tests/security/ingest/test_active_content.py`), now riding the
    # submission's declared consent class. (Re-pinned from the walker on any
    # line move.) (#134's re-pin: the conformance module's divergence-gate
    # machinery and the per-fixture ingest-ladder drive grew the module above
    # the ephemeral store open.) (#618's re-pin: the TS-142 live arm's branch grew
    # `_run_backend`'s opening above the ephemeral store open.)
    "aeh.conform.suite:348",
    # The review site is #110's: the label store's one durable write, a single
    # `tx.execute` inside `_persist_label`'s transaction body, passing
    # `REVIEW_STATEMENTS["insert_label"]` — a declared statement with keyword
    # parameters (FR-STORE-08, design §3.3) — the same label the service holds
    # in memory. (Re-pinned from the walker on any line move.)
    # (#111's re-pin: the blind-sample/whole-grade methods inserted before
    # `_persist_label` moved the site; the statement is the same one. Re-read
    # from the walker, never hand-unioned.)
    # (#115's re-pin: the `upsert_label` Statement added to REVIEW_STATEMENTS
    # moved the site again; the statement is the same one.)
    # #367 (FR-REVIEW-20): the queue row's own record — `ensure_queue_row` and
    # `record_shown` write what the BUILD decided (rank score, estimate, shown at) for the
    # items it showed, and `record_action` writes what the teacher then DID to one. Before
    # these the row said only that a cell had been flagged.
    # (#867 re-pin: the run scope and the draw-time routing bookkeeping moved these.)
    # (#875 re-pin: the stored draw's bookkeeping in `__init__` moved them again.)
    "aeh.review.service:364",
    "aeh.review.service:370",
    "aeh.review.service:395",
    "aeh.review.actions:420",
    # #115's collection route: the second durable write this module owns —
    # `_write_collected_label`'s single `tx.execute` in its transaction body,
    # passing `REVIEW_STATEMENTS["upsert_label"]`, a declared statement with
    # keyword parameters (FR-STORE-08, design §3.3). The same 19 columns
    # `insert_label` carries (27 since #368), upserted so a collected label can be re-keyed
    # into another cohort's administration. Pinned from the walker.
    "aeh.review.labels:206",
    # (#875 re-pin: the system-band join moved down; same statement.)
    "aeh.review.blind:1164",
    # #869: the whole-grade answer's one audit row (`record_whole_grade_check`), a declared
    # statement with keyword parameters; the review.blind and ingest.documents pins moved with it.
    "aeh.review.blind:408",
    "aeh.review.blind:551",
    "aeh.review.blind:557",
    "aeh.review.blind:576",
    "aeh.review.blind:588",
    "aeh.review.blind:609",
    "aeh.review.blind:615",
    "aeh.review.blind:636",
    # #875 (FR-REVIEW-26/30, cohort migration 37): the stored blind draw. Each a
    # `BLIND_DRAW_STATEMENTS` entry with keyword parameters — the draw and its seats opened in
    # one transaction (484, 490), a skip without a draw (509), a draft upsert (521), the
    # claimed close (542) with an open draw's drafts discarded on a skip (548), and the undo
    # of a close whose labels failed to land (569). Pinned from the walker.
    # The #122/#126 console sites: one — the control row `perform` writes into the
    # run's cohort ledger (`_INSERT_RUN_CONTROL`, keyword-parameterized, the row the
    # orchestrator reads on its own schedule per CT-ORCH-13; re-pinned when the
    # reviewer's real-store findings were fixed — the control row now writes in the
    # cohort tier's own transaction, never nested inside a durable one), the quarantine
    # resolution the S8 close writes (`_UPDATE_QUARANTINE_RESOLUTION`, the operator's
    # decision, never an automatic one) — and the headless driver's six fixture seed
    # inserts (the pinned rubric version's package and package_version rows, then the
    # cohort, submission, document and document_region seeds). All keyword-parameterized
    # literals; the driver's disclosure notes cover why it pins ids the catalog would
    # otherwise mint.
    # (#124's re-pin: the review-queue rendering, the blind-flow plan and the request
    # assembler were inserted above these sites and moved every one of them; the
    # statements are the same eight. Re-read from the walker, never hand-unioned.
    # Second re-pin, still #124's: the reviewer's fixes to the queue header's item
    # arithmetic and the app-path flagged count moved the driver's six again.
    # #125's re-pin: the invariants 15-21 work — the band-control helpers, the
    # amendment ledger, the export gate and the review-window state — was inserted
    # above the two quarantine-resolution sites and the driver's six again; the
    # statements are the same eight.
    # (#118's re-pin: the headless driver's idempotent package seed — the C17
    # world re-runs baseline and live against one data directory, so the seed
    # probes for the version row before inserting — and the per-cohort run ids
    # moved the driver's six again; the statements are the same eight. Re-read
    # from the walker, never hand-unioned.)
    # #123's re-pin: the invariants 1-7 work — the progress section in the
    # monitor, the skip controls and prompt sections, the standing queue shapes
    # and the agreement block's scoped rendering — was inserted above the two
    # quarantine-resolution sites and the driver's six again (re-shifted once by
    # the reviewer's standing-shape gating); the statements are the same eight.
    # Re-read from the walker, never hand-unioned.)
    # #127's re-pin: S12's answer-key correction landed as the console's ninth
    # site — the run re-point (`UPDATE run SET package_version_id`) inside the
    # correction's sequence, keyword-parameterized, the disclosed TC-GRADE-12
    # stand-in for M-ORCH's run-row ownership (retire it to M-ORCH's call when
    # that API lands). The correction block's insertion above the driver's six
    # moved them and the two write-path sites once more; the statements are the
    # same eight plus the re-point. Re-read from the walker, never hand-unioned.
    # (Second re-pin, still #127's: the audit-record and criterion-score reads'
    # column lists were split so no line names both "select" and "points" —
    # TC-PKG-C05's line-shaped scan — moving all nine again; same statements.)
    # (Third re-pin, still #127's: review fixes added the correction's grain
    # pre-checks and its completed-before-refusal progress disclosure above the
    # tail sites — moving the seven tail sites down again; same statements.)
    # (Fourth re-pin, #756's: the rowless-effect branch went in above the
    # controls tail site, moving it down nine lines; same statement.)
    # (Fifth re-pin, #761's: the class vocabulary's branch ahead of the generic
    # fallthrough moved the pause/resume site again — same declared
    # `_INSERT_RUN_CONTROL` statement, a mechanical shift.)
    # (Sixth re-pin, #760's: the authoring actions' early dispatch went in
    # above the pause/resume site, moving it down again; same statement.
    # Re-read from the walker, never hand-unioned.)
    # (Seventh re-pin, PR #794's follow-up: the widened `_write_rows` return
    # and its docstring reflow shifted the pause/resume site down again; same
    # statement. Re-read from the walker, never hand-unioned.)
    "aeh.console.controls:420",
    # (#875 re-pin: the blind effect's draft wording moved the quarantine site; same
    # statement. #882 re-pin: the blind effect moved to `blind_actions`, moving it up
    # again; same statement. #887 re-pin: the start-run effect's clarified-rubric check moved
    # it down; same statement. #889 regression-fix re-pin: the graders check left the
    # start-run effect for the worker, moving it up; same statement. 2026-12-09 re-pin: the
    # import effect's new test-file branch moved it down; same statement.)
    "aeh.console.effects:888",
    "aeh.console.key_correction:142",
    "aeh.console.driver:120",
    "aeh.console.driver:159",
    "aeh.console.driver:115",
    "aeh.console.driver:151",
    "aeh.console.driver:143",
    "aeh.console.driver:172",
    # aeh.calib's four sites are #138's, all keyword-parameterized inside a
    # `Tx.execute` transaction: the two test-fixture builders' one-time
    # package-row seed (`_build_published_package`'s INSERT and the
    # elicitation-history fixture's own INSERT — the same bootstrap insert
    # every module's fixture seam rides), the history fixture's UPDATE
    # against the module-level `_HISTORY_UPDATE_STATEMENTS` declared-statement
    # table (a Subscript, the shape `sql_scan._statement_problem` sanctions)
    # and its literal DELETE, the two mutation routes the append-only
    # trigger pair exists to abort (FR-PKG-20). The fixture's reads go
    # through `handle.query` and the catalog's `bands`, neither of which is a
    # census site. Pinned from the walker; re-pinned once more when the
    # reviewer's descriptor-composition fix grew the apply_answers flow above
    # the sites (the statements are the same four). #139's re-pin: the two
    # guardrail gates, the dual-scoring budget and the knob surface were
    # inserted above the fixture builders and moved all four again (the
    # statements are the same four).
    # #375 (FR-CALIB-15): `register_dual_scored_roster`'s two durable writes, both from
    # CALIB_STATEMENTS and keyword-parameterized, in one transaction — the comparison's
    # previous roster is deleted and the new cells inserted, so a re-registration replaces
    # rather than accumulates and a roster is never half-written.
    "aeh.calib.rosters:284",
    "aeh.calib.rosters:291",
    "aeh.calib.fixtures:85",
    "aeh.calib.fixtures:295",
    "aeh.calib.fixtures:326",
    "aeh.calib.fixtures:336",
    # #636's (FR-HELP-04): the Q&A log's one durable write — `record_exchange`'s
    # `tx.execute` of the declared HELP_STATEMENTS["insert_qa_exchange"],
    # keyword-parameterized, in the module's only write surface's synchronous
    # transaction (CT-HELP-04: nothing else in M-HELP writes a stored byte).
    # The read side goes through `handle.query` and is not a census site. Pinned
    # from the walker.
    "aeh.help.log:38",

    # #992's run control: the run-write fence (the guard's own reads run inside the
    # transaction about to write), command receipts, the lifecycle row and its transitions,
    # attempts and their outcomes. Every one passes a declared `RUN_CONTROL_STATEMENTS` or
    # `ORCH_STATEMENTS` entry with keyword parameters (FR-STORE-08).
    "aeh.orch.run_commands:191",
    "aeh.orch.run_commands:216",
    "aeh.orch.run_commands:327",
    "aeh.orch.run_commands:329",
    "aeh.orch.run_commands:331",
    "aeh.orch.run_commands:346",
    "aeh.orch.run_commands:359",
    "aeh.orch.run_commands:360",
    "aeh.orch.run_commands:372",
    "aeh.orch.run_commands:396",
    "aeh.orch.run_commands:401",
    "aeh.orch.run_commands:404",
    "aeh.orch.run_commands:570",
    "aeh.orch.run_commands:582",
    "aeh.orch.run_commands:585",
    "aeh.orch.run_commands:760",
    "aeh.orch.run_commands:784",
    "aeh.orch.run_commands:803",
    "aeh.orch.run_commands:811",
    "aeh.orch.run_commands:824",
    "aeh.orch.run_commands:829",
    "aeh.orch.run_commands:831",
    "aeh.orch.run_commands:875",
    "aeh.orch.run_commands:894",
    "aeh.orch.run_commands:904",
    "aeh.orch.run_fencing:377",
    "aeh.orch.run_deletion:128",
    "aeh.orch.run_deletion:136",
    "aeh.orch.run_deletion:137",
    "aeh.orch.run_deletion:161",
    "aeh.orch.run_deletion:169",
    "aeh.orch.run_deletion:197",
    "aeh.orch.run_deletion:199",
})

def test_sec_15_every_database_execute_site_is_one_somebody_has_looked_at():
    """The set of execute sites, asserted as an exact set rather than reported.

    This is what tells "clean tree" apart from "clean store". The scan above returns zero
    violations today because nothing in `src/` issues SQL at all — a true result that says
    nothing about `M-STORE`, and a reader has no way to know which of the two they are seeing.

    A `pytest.skip` here was the first draft and it was worse than nothing: a test that always
    skips is a line in the output nobody reads, and it would have gone on skipping after the
    store landed. As a **set equality** it is a tripwire instead — the first `execute()` in the
    source tree fails this case and puts the site in front of a reviewer, next to the walker that
    has to be right about it.
    """
    sites = set(execute_call_sites(REPO_ROOT))

    assert EXECUTE_METHODS, "the walker recognizes no execute method, so it inspects nothing"
    assert sites == KNOWN_EXECUTE_SITES, (
        "SEC-15: the set of database execute sites changed.\n"
        f"  new:     {sorted(sites - KNOWN_EXECUTE_SITES)}\n"
        f"  gone:    {sorted(KNOWN_EXECUTE_SITES - sites)}\n"
        "Each new site is a place a statement reaches SQLite. Confirm it passes a declared "
        "statement with keyword parameters (FR-STORE-08, design §3.3), then add it here."
    )


# --- the behavioural half: the plan's own probe, blocked on M-STORE ---------------------------


def test_sec_15_no_tier_exposes_a_free_text_or_similarity_query():
    """`SEC-15`'s stated probe — *"attempt free-text and similarity queries against every tier
    reachable from the scoring path"*.

    An **absence assertion over the real interface**, which is the only form that answers the
    threat. `FR-STORE-08`: *"no method that performs similarity, embedding, or free-text search
    over any tier reachable from the scoring path; the store interface offers keyed lookup and
    declared queries only."*

    **What this checks, precisely.** `Store` and `TierHandle` are `Protocol`s, so the assertion
    is reflective — every public member of both, plus the module surface — rather than a call
    against a live tier. §6.5's probe says *"every tier reachable from the scoring path"*, and
    `package()`, `cohort()` and `durable()` all return a `TierHandle`, so checking the protocol
    covers all three *as far as the protocol goes*. It does **not** reach a concrete class that
    implements `TierHandle` and adds an off-protocol `search()`. Closing that needs a real
    instance, which needs the tiers to be constructible; it belongs with `TS-08`/`TS-09` (#14,
    #15), and is recorded here rather than implied by a green tick.

    The second half is what makes it more than a name check: `TierHandle.query` must take a
    `Statement`, not a `str`. A store that grew `query(sql: str)` exposes no method *named*
    search and is an arbitrary-SQL passthrough, which is exactly A03.

    **Registered on #10, not #13.** `FR-STORE-08` belongs to #13, but the discriminating question
    is *which single blocker, resolved, makes this test runnable and non-vacuous* — and that is
    #10, which creates `aeh.store` and the `Store`/`TierHandle` protocols. An absence assertion
    over a class becomes real the moment the class exists; keying on #13 would leave it red for
    two stories after it could have been catching things. Same reasoning that moved `TC-CONF-17`
    to #57 and `TC-CONF-C14` step 3 to #122.
    """
    import inspect

    store_module = require(STORE_MODULE, issue="#10")
    Store = require(STORE_MODULE, "Store", issue="#10")
    TierHandle = require(STORE_MODULE, "TierHandle", issue="#10")

    offenders: list[str] = []

    for owner in (Store, TierHandle):
        for name in dir(owner):
            if name.startswith("_"):
                continue
            if is_search_name(name):
                offenders.append(f"{owner.__name__}.{name}() is a search surface")

    # `query` takes a declared `Statement`, never a raw string.
    #
    # The first draft read `parameters.get("stmt", "").annotation`, which had three faults review
    # found by simulating four candidate signatures: it raised `AttributeError` on a differently
    # named parameter (`sql`, `statement`) rather than reporting a finding, and — the real hole —
    # an **unannotated** `stmt` stringified to `<class 'inspect._empty'>`, containing neither
    # "str" nor "Statement", so a raw-SQL passthrough with no type hint passed silently. That is
    # the exact A03 shape this limb exists to catch.
    query = getattr(TierHandle, "query", None)
    assert query is not None, "TierHandle exposes no query() at all — design §3.3 declares one"

    parameters = [
        parameter for name, parameter in inspect.signature(query).parameters.items()
        if name != "self" and parameter.kind not in (
            inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD
        )
    ]
    assert parameters, "TierHandle.query takes no statement argument at all"
    statement_parameter = parameters[0]

    if statement_parameter.annotation is inspect.Parameter.empty:
        offenders.append(
            f"TierHandle.query({statement_parameter.name}) is unannotated, so nothing stops a "
            "raw SQL string being passed — design §3.3 types it `Statement` precisely to close "
            "that door"
        )
    else:
        annotation = str(statement_parameter.annotation)
        if "Statement" not in annotation:
            offenders.append(
                f"TierHandle.query({statement_parameter.name}: {annotation}) does not take a "
                "declared Statement — a raw-SQL passthrough is A03 whatever the method is called"
            )

    # And nothing at module level either: a free function taking a tier and a search string is
    # the same surface one indirection away.
    for name in dir(store_module):
        if not name.startswith("_") and is_search_name(name):
            offenders.append(f"{STORE_MODULE}.{name}() is a module-level search surface")

    assert not offenders, (
        "SEC-15: the store exposes a free-text or similarity surface. FR-STORE-08 offers keyed "
        "lookup and declared queries only:\n  " + "\n  ".join(offenders)
    )
