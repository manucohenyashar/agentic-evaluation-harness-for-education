"""The green half of TS-77: does the fixture still match the design, and do the rules still fire?

**None of this is coverage of a `CT-CONSOLE` clause.** All twelve cases are behaviourally red
behind `writtenahead`, waiting on five stories (#122, #124, #125, #126, #127). What runs here is
the scaffolding they stand on:

* the **transcription** — HLD §7.9's twelve-row touchpoint inventory, §11.8's fifteen control
  actions, §11.9's six pilot questions, the three knobs, the two render budgets, the four
  observability metrics — each checked against the document it was copied from;
* the **rules** — the narrative claim detector, the DOM-order reader, the audit-surface sweep and
  the visible-degradation predicate — each checked against copy a correct console would render
  *and* copy the clause forbids.

The second half is where the work is. Every rule in this suite is a claim detector, and a claim
detector fails in two directions: TS-74 shipped one that rejected the disclaimer its own clause
required, and TS-57 shipped one whose control asserted only that something was flagged while four
of six rules were dead. So each rule is asserted on a hard correct case as well as on the
violation — a narrative full of numerals must pass, an audit page that renders `finalized_by` and
says what it is not must pass.
"""

from __future__ import annotations

import re

import pytest

from tests.support import broken_console_fixtures as fixtures
from tests.support.console_vocabulary import (
    BLOCKING_TOUCHPOINTS,
    CONSOLE_KNOBS,
    CONTROL_SURFACE_ACTIONS,
    CORRECTIONS_CONTROL_ACTIONS,
    DELTA_CONTROL_ACTIONS,
    CURRENT_HLD_CONTROL_ACTIONS,
    HLD_CONTROL_ACTIONS,
    LIVE_CORRECTIONS_CONTROL_ACTIONS,
    RETIRED_HLD_CONTROL_ACTIONS,
    MOJIBAKE_MARKERS,
    CALIBRATION_TOUCHPOINTS,
    OBSERVABILITY_METRICS,
    OPERATOR_ROUTES,
    OPTIONAL_SETUP_STEPS,
    REDESIGN_CONTROL_ACTIONS,
    VALIDITY_CONTROL_ACTIONS,
    PILOT_QUESTIONS,
    REFERENCE_COHORT_SIZE,
    REVIEW_QUEUE_BUDGET_SECONDS,
    ROLLUP_BUDGET_SECONDS,
    ROUTABLE_BIND,
    TEACHER_ROUTES,
    TEACHER_TOUCHPOINTS,
    MEMORY_FLOOR_BYTES,
    UPLOAD_PROBE_BYTES,
    UPLOAD_RSS_RATIO_CEILING,
    authenticated_identity_claims,
    dom_order,
    element_text,
    elements,
    forbidden_narrative_claims,
    visible_text,
    visibly_degraded,
)
from tests.support.doc_tables import markdown_rows, read_repo_text

pytestmark = pytest.mark.contract

DESIGN = "docs/design/detailed-design.md"
HLD = "docs/agentic-evaluation-harness-for-education.md"
DELTA = "docs/design/operator_requirements_design_delta.md"
REDESIGN_DELTA = "docs/design/console_redesign_design_delta.md"
REDESIGN_TEST_PLAN = "docs/design/console_redesign_test_plan.md"


def _normalized(repo_root, relative: str) -> str:
    """A document with its line wrapping removed, lower-cased.

    Every transcription check below is a substring match against prose, and the design documents
    wrap mid-sentence — TS-75 lost two green tests to exactly that before normalizing.
    """
    return " ".join(read_repo_text(repo_root, relative).lower().split())


# --- the transcription ------------------------------------------------------------------------------


def test_the_touchpoint_inventory_transcribes_hld_7_9_in_full(repo_root):
    """`CT-CONSOLE-17`'s sweep is *"enumerated against §7.9 rather than sampled"* — so is this.

    Twelve rows, each asserted still present in the HLD's own table. A sampled fixture would pass
    while the touchpoint nobody sampled had been silently dropped from the design, which is the
    same failure the clause names one level up.

    The **blocking** column is asserted too, and it is the load-bearing one: `R60`'s standing test
    is *"could a teacher start a run, do nothing at all, and still have every student graded the
    next morning?"*, and it becomes false the moment a third row blocks.
    """
    # **The table is parsed, not counted.** Containment plus a hard-coded `== 12` leaves a
    # thirteenth row added to the HLD invisible — and `CT-CONSOLE-17`'s sweep is "enumerated, not
    # sampled" over exactly this inventory, so a row the fixture never learned about is a
    # touchpoint the sweep silently stops requiring.
    hld_text = read_repo_text(repo_root, HLD)
    heading = "#### Every teacher touchpoint, and whether it blocks (R60)"
    assert heading in hld_text, (
        "HLD §7.9's touchpoint inventory heading is gone. CT-CONSOLE-17 sweeps that table, so if "
        "it moved, this fixture is asserting against a table that no longer exists."
    )
    # Sliced to the section, not searched across the document: several other HLD tables have three
    # columns whose third cell begins "No", and a filter on shape alone picks them up.
    section = hld_text[hld_text.index(heading) :]
    section = section[: section.index("\n####", 1)]

    rows = markdown_rows(section)
    declared = [row[0] for row in rows if len(row) == 3 and row[0] != "Teacher touchpoint"]
    assert declared, "HLD §7.9's touchpoint table could not be located"

    def _key(name: str) -> str:
        return name.split(" (")[0].strip().lower()

    assert {_key(name) for name in declared} == {_key(name) for name in TEACHER_TOUCHPOINTS}, (
        f"HLD §7.9's inventory declares {sorted(_key(n) for n in declared)}; the fixture carries "
        f"{sorted(_key(n) for n in TEACHER_TOUCHPOINTS)}"
    )

    declared_blocking = {
        _key(row[0])
        for row in rows
        if len(row) == 3 and row[0] != "Teacher touchpoint" and row[2].startswith("**Yes**")
    }
    assert declared_blocking == {_key(name) for name in BLOCKING_TOUCHPOINTS}, (
        f"§7.9 says {sorted(declared_blocking)} block; the fixture says "
        f"{sorted(_key(n) for n in BLOCKING_TOUCHPOINTS)}"
    )

    blocking = {name for name, blocks in TEACHER_TOUCHPOINTS.items() if blocks}
    assert blocking == BLOCKING_TOUCHPOINTS, (
        f"the inventory says {sorted(blocking)} block; the fixture's declared set is "
        f"{sorted(BLOCKING_TOUCHPOINTS)}"
    )
    assert len(BLOCKING_TOUCHPOINTS) == 2, (
        "R60 and CT-CONSOLE-07 both turn on there being exactly two blocking setup items"
    )


def test_the_calibration_touchpoints_replace_the_mvp_absence(repo_root):
    """`CT-CONSOLE-17` as the statistical-validity delta amends it (FR-CONSOLE-86, #886).

    HLD §11.9 once executed *"§7.9's inventory minus one touchpoint"* (`MVP_ABSENT_TOUCHPOINT`,
    elicitation). The delta withdraws that row: both calibration touchpoints are inventory rows,
    neither blocks grades (R60), and the console no longer exports the absent-row marker. The
    placeholder branch is still exercised — by the census unregistering a calibration read
    (`test_ct_console_finalization_and_touchpoints.py`).
    """
    import aeh.console as console

    for name in CALIBRATION_TOUCHPOINTS:
        assert name in TEACHER_TOUCHPOINTS, f"{name!r} is not one of the inventory's own rows"
        assert not TEACHER_TOUCHPOINTS[name], (
            f"{name!r} blocks grades, which would mean the MVP cannot deliver a grade without it")
    assert not hasattr(console, "MVP_ABSENT_TOUCHPOINT"), (
        "aeh.console still exports MVP_ABSENT_TOUCHPOINT; FR-CONSOLE-86 withdraws it")


def test_the_control_surface_transcribes_hld_11_8(repo_root):
    """`FR-CONSOLE-32` — the write surface is *exactly* §11.8's table, and it is enumerable.

    `CT-CONSOLE-21`'s durable half rests on this list being closed: the console is *"replaceable
    without touching the harness"* only because its whole coupling is these writes plus its reads.
    An action added to the design and not here would leave that seam asserted against a stale set.
    """
    hld = _normalized(repo_root, HLD)
    assert "the console's entire write surface to the pipeline is small enough to enumerate" in hld

    # **All fifteen, not a sample.** The docstring above says an action added to the design and
    # not here leaves the seam asserted against a stale set — and checking four of the fifteen is
    # exactly the way not to detect that. Review pointed it out and measured that all fifteen
    # appear verbatim in the normalized design text, so the enumeration costs nothing.
    design = _normalized(repo_root, DESIGN)
    missing = [action for action in HLD_CONTROL_ACTIONS if action not in design]
    assert not missing, (
        f"design §3.19 no longer lists these control-surface actions: {missing}"
    )

    assert len(HLD_CONTROL_ACTIONS) == 15
    assert len(set(CONTROL_SURFACE_ACTIONS)) == len(CONTROL_SURFACE_ACTIONS), (
        "the enumeration has a duplicate"
    )
    # #882: FR-CONSOLE-83 retired the HLD's per-choice blind submit in favour of draft and
    # Finish, so the runtime surface is the HLD's fifteen minus the retired ones.
    assert set(RETIRED_HLD_CONTROL_ACTIONS) <= set(HLD_CONTROL_ACTIONS)
    assert not set(RETIRED_HLD_CONTROL_ACTIONS) & set(CONTROL_SURFACE_ACTIONS)
    assert CONTROL_SURFACE_ACTIONS == (
        CURRENT_HLD_CONTROL_ACTIONS + tuple(DELTA_CONTROL_ACTIONS) + tuple(REDESIGN_CONTROL_ACTIONS)
        + tuple(CORRECTIONS_CONTROL_ACTIONS) + tuple(VALIDITY_CONTROL_ACTIONS)
        + tuple(LIVE_CORRECTIONS_CONTROL_ACTIONS)
    )


def test_the_delta_control_actions_are_the_requirements_that_add_them(repo_root):
    """The actions beside §11.8's fifteen come from the operator-requirements delta, each from a
    requirement that adds a console write — and `CT-CONSOLE-30` is what makes that an
    enumerated control row rather than an API route of its own. An entry naming no such
    requirement is an undeclared write path wearing a vocabulary entry."""
    delta = _normalized(repo_root, DELTA)
    assert "none is added without being an enumerated control row" in delta, (
        "CT-CONSOLE-30 no longer requires a new API mutation to be an enumerated control row"
    )
    # #632 added `recover runs` and `add students`. Both are the parity census's own doing
    # (`TC-CONSOLE-54`): the teacher-operations arm requires `aeh recover` and `aeh cohort
    # add-students` to have console paths, and `CT-CONSOLE-30` admits a console mutation only
    # as an enumerated control row. `recover` is named verbatim in FR-CONSOLE-41's list of
    # operations reachable from the console; `add students` is FR-CONSOLE-42's roster editor
    # pointed at an existing cohort (kept apart from `create cohort` because `create_cohort`
    # refuses an existing cohort — a replayed submission writes nothing, `FR-CONSOLE-02`).
    # FR-UI-05 (#635) added `publish package`: the package screen's publish is a destructive
    # action whose confirmation is the API's — `CT-CONSOLE-30` admits it only as an
    # enumerated control row through M-SETUP's `publish` (the lock flip), never a route
    # beside the enumeration.
    # The console-redesign delta (#761, ADR-48) added the class vocabulary's three: a class
    # is a cohort ledger in a roster-only state (one storage concept, no new table), so each
    # writes the same Tier C rows `create cohort` writes, through M-ORCH's `create_cohort` —
    # enumerated control rows for the same CT-CONSOLE-30 reason, never routes beside the
    # enumeration.
    assert DELTA_CONTROL_ACTIONS == {
        "create cohort": "FR-CONSOLE-42",
        "recover runs": "FR-CONSOLE-41",
        "add students": "FR-CONSOLE-42",
        "publish package": "FR-UI-05",
        "create class": "FR-CONSOLE-53",
        "create cohort from class": "FR-CONSOLE-54",
        "import roster file": "FR-CONSOLE-63",
    }, (
        "a delta control action was added or removed: that is a design decision, cite it here"
    )
    assert "| fr-console-42 | the console shall create a cohort and load its roster" in delta
    # FR-CONSOLE-41's requirement text names recover among the operations that must be
    # reachable from the console — the citation `recover runs` claims.
    assert ("| fr-console-41 | every operation the cli offers to a teacher or operator shall "
            "be reachable from the console: package setup, cohort creation, roster loading, "
            "run start, recover, monitor, review, results and export" in delta), (
        "FR-CONSOLE-41 no longer names recover among the console-reachable operations, so the "
        "`recover runs` control row has lost the requirement that adds it"
    )
    assert "| fr-ui-05 | every destructive or irreversible action (publish package, start" in delta


def test_the_redesign_control_actions_are_the_requirements_that_add_them(repo_root):
    """The actions the console-redesign delta adds, each from a requirement that adds a console
    write — the same rule `test_the_delta_control_actions_...` applies to the operator-
    requirements delta. Each id is pinned in the document that actually states it: the delta
    names FR-CONF-34 and the review, edit and cancel ids; the draft-job and approve
    requirements (FR-CONSOLE-61, FR-CONSOLE-62) are minted only by the delta's test plan,
    whose TC-CONSOLE-61 and TC-CONSOLE-64 are the clauses that trace them.
    """
    redesign = _normalized(repo_root, REDESIGN_DELTA)
    plan = _normalized(repo_root, REDESIGN_TEST_PLAN)
    assert REDESIGN_CONTROL_ACTIONS == {
        "update configuration": "FR-CONF-34",
        "draft package from documents": "FR-CONSOLE-61",
        # #764 (FR-UI-13): the editor's from-scratch entry — the same editor over an
        # empty draft needs a write that creates it, so `CT-CONSOLE-30` admits it as an
        # enumerated control row driving `FR-AUTHOR-29`'s skeleton. The delta's §3.3.7
        # names FR-UI-13 and FR-AUTHOR-29 for that entry; the citation follows the delta.
        "draft package from scratch": "FR-UI-13",
        "answer authoring review": "FR-CONSOLE-55",
        "edit draft package": "FR-CONSOLE-56",
        "approve draft package": "FR-CONSOLE-62",
        "cancel job": "FR-CONSOLE-57",
    }, (
        "a redesign control action was added or removed: that is a design decision, cite it here"
    )
    # FR-CONF-34 is the guided configuration write path (M-CONF), admitted as the enumerated
    # control action `update configuration` by CT-CONSOLE-30's own rule.
    assert "fr-conf-34" in redesign, (
        "the console-redesign delta no longer names FR-CONF-34, so the `update configuration` "
        "control row has lost the requirement that adds it"
    )
    for action, requirement in (
        ("answer authoring review", "fr-console-55"),
        ("edit draft package", "fr-console-56"),
        ("cancel job", "fr-console-57"),
        ("draft package from scratch", "fr-ui-13"),
    ):
        assert requirement in redesign, (
            f"the console-redesign delta no longer names {requirement.upper()}, so the "
            f"`{action}` control row has lost the requirement that adds it"
        )
    # The two ids the delta's own text never states, pinned where they are minted:
    # TC-CONSOLE-61 (the draft job end-to-end, beside the jobs read) and TC-CONSOLE-64
    # (the approve gate, beside FR-PKG-28) are the requirements' only homes. Losing either
    # citation loses the enumeration's reason (`CT-CONSOLE-02`'s rule).
    for action, requirement in (
        ("draft package from documents", "fr-console-61"),
        ("approve draft package", "fr-console-62"),
    ):
        assert requirement in plan, (
            f"the console-redesign test plan no longer names {requirement.upper()}, so the "
            f"`{action}` control row has lost the requirement that adds it"
        )


def test_the_knob_defaults_transcribe_the_design_configuration_line(repo_root):
    """`CT-CONSOLE-20`'s three knobs, with the one that has no declared default left `None`.

    `CONSOLE_PORT` is named and undefaulted in design §3.19. Inventing 8080 here would make it the
    requirement the first time somebody hit it — the reasoning `conf_builders` already documents
    for `retention_setting`.
    """
    design = _normalized(repo_root, DESIGN)
    assert "`console_bind` (127.0.0.1), `console_port`, `console_poll_interval_ms` (3000)" in design

    assert CONSOLE_KNOBS == {
        "CONSOLE_BIND": "127.0.0.1",
        "CONSOLE_PORT": None,
        "CONSOLE_POLL_INTERVAL_MS": 3000,
    }
    assert CONSOLE_KNOBS["CONSOLE_BIND"] != ROUTABLE_BIND, (
        "the adversarial bind value must differ from the default, or CT-CONSOLE-20's refusal case "
        "sets nothing and passes against a console that ignores the knob entirely"
    )


def test_the_render_budgets_transcribe_nfr_console_01(repo_root):
    """Two seconds and three, at 350 students — and the two are different numbers.

    `CT-CONSOLE-19` gives the reason and `TC-CONSOLE-C19` preserves it: both screens are opened
    *"inside a fixed time budget"*, so render time comes straight out of the teacher's review
    minutes. A fixture that collapsed the two into one bound would stop asserting the rollup's.
    """
    design = _normalized(repo_root, DESIGN)
    assert "review queue shall render within 2 seconds and the rollup within 3 seconds" in design
    assert "350-student run" in design

    assert (REVIEW_QUEUE_BUDGET_SECONDS, ROLLUP_BUDGET_SECONDS) == (2.0, 3.0)
    assert REVIEW_QUEUE_BUDGET_SECONDS < ROLLUP_BUDGET_SECONDS
    assert REFERENCE_COHORT_SIZE == 350


def test_the_observability_metrics_transcribe_the_design_and_the_six_pilot_questions(repo_root):
    """`CT-CONSOLE-22` — four metrics, and the one that is contract rather than telemetry.

    The clause singles the skip rates out: they are *"the pilot's actual instrument for HLD §11.9's
    six questions"*. So the six are transcribed alongside, and the optional setup steps the rate
    must be broken down by — because §6.11.19 is explicit that an aggregate skip rate cannot answer
    any of the six.
    """
    design = _normalized(repo_root, DESIGN)
    for phrase in (
        "page render times",
        "control actions by type",
        "skip rates per optional setup step",
        "review budget requested versus used",
    ):
        assert phrase in design, f"design §3.19's Observability line no longer says {phrase!r}"

    assert len(OBSERVABILITY_METRICS) == 4

    hld = _normalized(repo_root, HLD)
    missing = [phrase for phrase in PILOT_QUESTIONS if phrase.lower() not in hld]
    assert not missing, f"HLD §11.9 no longer poses these questions: {missing}"
    assert len(PILOT_QUESTIONS) == 6, (
        "the clause says six. HLD §11.9 lists six and then calls them 'those five answers', which "
        "is why this count is asserted rather than counted from the document."
    )

    # Every optional setup step must be a non-blocking row of the inventory. A step in this list
    # that blocks cannot be skipped, so a skip rate for it would always be zero and would answer
    # none of the six questions.
    for step in OPTIONAL_SETUP_STEPS:
        assert step in TEACHER_TOUCHPOINTS, f"{step!r} is not a §7.9 touchpoint"
        assert not TEACHER_TOUCHPOINTS[step], f"{step!r} blocks, so it cannot be skipped"


def test_the_route_table_transcribes_the_design(repo_root):
    """Design §3.19 splits routes by surface, and `CT-CONSOLE-16` needs that to mean something.

    The clause requires the provenance gate to be *"a reachable screen rather than an internal
    check"*, which is an assertion about the route table. Transcribed here so the reachability
    check has a fixed set to be reachable within.
    """
    rows = markdown_rows(read_repo_text(repo_root, DESIGN))

    # **Set equality per surface, not containment.** Mutation testing caught this: asserting only
    # that each fixture route is still in the design leaves the check green when a route is deleted
    # from the *fixture*, which is the direction that silently narrows `CT-CONSOLE-16`'s
    # reachability sweep and `CT-CONSOLE-23`'s route scan.
    for surface, expected in (("Teacher", TEACHER_ROUTES), ("Operator", OPERATOR_ROUTES)):
        matching = [row for row in rows if row and row[0] == surface]
        assert len(matching) == 1, (
            f"expected exactly one route-table row whose first cell is {surface!r}; found "
            f"{len(matching)}. The fixture is keyed to that row."
        )
        declared = set(re.findall(r"`(/[^`]*)`", " ".join(matching[0])))
        assert declared == set(expected), (
            f"design §3.19 declares {sorted(declared)} for the {surface} surface; the fixture "
            f"carries {sorted(expected)}"
        )

    assert not set(TEACHER_ROUTES) & set(OPERATOR_ROUTES), (
        "a route on both surfaces would defeat FR-CONSOLE-11's separation, which CT-CONSOLE-11 "
        "(TS-76) asserts — the two suites must at least agree the surfaces are disjoint"
    )


def test_the_upload_probe_is_knob_gated_and_asserted_as_a_ratio():
    """`CT-CONSOLE-18`'s size is environment-sensitive, so it is a knob (`CLAUDE.md`, seam 3).

    The clause says hundreds of megabytes are *"a normal upload, not an edge case"*, and the
    default reflects that. But a hard-coded 300 MB is a constant calibrated for one machine, and it
    becomes a phantom failure on a smaller test box — so it is overridable, and the assertion is a
    **ratio** of peak memory to upload size rather than an absolute number of bytes. An
    implementation that streams uses memory proportional to its buffer; one that buffers the batch
    is at or above 1.0 by construction, on any machine and at any probe size.
    """
    assert UPLOAD_PROBE_BYTES >= 1024, "the probe must be large enough for the ratio to mean anything"
    assert 0 < UPLOAD_RSS_RATIO_CEILING < 1.0, (
        "a ceiling at or above 1.0 is satisfied by an implementation that buffers the entire "
        "upload in memory, which is the one CT-CONSOLE-18 forbids"
    )

    # The floor is what stops the knob causing the phantom failure it was added to prevent: at a
    # small probe a pure ratio is blown by any incidental allocation, so the ceiling is the larger
    # of the two. A floor of zero puts that back.
    assert MEMORY_FLOOR_BYTES > 1024 * 1024, (
        "the absolute memory floor is gone, so shrinking the probe on a slower box turns any "
        "incidental allocation into a failure — which is what the knob exists to avoid"
    )


# --- the rules, against copy a correct console renders ------------------------------------------------


def test_the_narrative_rule_passes_evidence_and_catches_a_score_claim():
    """`FR-CONSOLE-15` forbids a *numeral-bearing score claim*, not a numeral.

    An evidence-grounded narrative is full of digits — question numbers, line numbers, quantities
    out of the student's own working. That is what the design asks for. A rule that condemned every
    digit would fail every correct narrative and would be switched off by whoever hit it first,
    which is exactly the bug TS-74 shipped twice and had to fix in review.

    So both directions are asserted, and the correct fixture is deliberately the hard one.
    """
    assert forbidden_narrative_claims(fixtures.CORRECT_NARRATIVE) == [], (
        "the rule condemns a correct evidence-grounded narrative, so TC-CONSOLE-C13 would go red "
        "against a compliant console"
    )

    scored = forbidden_narrative_claims(fixtures.NARRATIVE_WITH_A_SCORE_CLAIM)
    assert len(scored) == 1 and "7 out of 10" in scored[0]

    overall = forbidden_narrative_claims(fixtures.NARRATIVE_WITH_AN_OVERALL_CLAIM)
    assert len(overall) == 1 and "excellent" in overall[0].lower()

    # **The four narratives the word-plus-digit version condemned**, measured by review. Each is
    # copy a correct console renders, and each was red: `remarks`/`mark`, `points to`/`point`,
    # `poorly`/`poor`, and a `band` that is a frequency rather than a rubric band.
    condemned = {
        text: forbidden_narrative_claims(text)
        for text in fixtures.NARRATIVES_A_WORD_MATCHER_WOULD_CONDEMN
        if forbidden_narrative_claims(text)
    }
    assert not condemned, (
        f"the rule condemns correct evidence-grounded narratives: {condemned}. TC-CONSOLE-C13 "
        f"would go red against a compliant console, which is how a scanner gets switched off."
    )

    # And the two it **missed**. Matching constructions rather than words buys both directions:
    # neither of these carries a scoring word beside a digit in the shape the old rule expected.
    for text in fixtures.SCORE_CLAIMS_A_WORD_MATCHER_WOULD_MISS:
        assert forbidden_narrative_claims(text), f"a real score claim walked through: {text!r}"

    # **One case per construction**, so a construction cannot be deleted while the others cover
    # for it. Each of these is caught by exactly one of the four patterns.
    for construction, text in (
        ("fraction", "The result was 7 out of 10."),
        ("scoring verb", "The candidate scored level 3 here."),
        ("scoring unit", "This is worth 8 marks."),
        ("percentage", "It reached 70%."),
    ):
        assert forbidden_narrative_claims(text), (
            f"the {construction} construction no longer catches {text!r}"
        )

    # A band label is **permitted**: the clause forbids a *numeral-bearing* or *overall-quality*
    # claim, and `met` is neither. Kept as a control because it reads like a violation.
    assert forbidden_narrative_claims(fixtures.NARRATIVE_PERMITTED_NAMING_A_BAND) == []


def test_the_dom_order_reader_is_not_fooled_by_an_attribute():
    """`CT-CONSOLE-13` asserts narrative renders **before** the mark — by element, not by substring.

    The ordering is the assertion, because it is what shapes judgment: a narrative shown after the
    mark is read as justification for it rather than as the evidence it is meant to be.

    `str.find` cannot make that assertion. The correct fixture carries `data-contains="mark
    narrative"` on the wrapper *enclosing* the narrative — realistic markup, and enough to put the
    string "mark" ahead of the narrative in the raw HTML while the rendered order is correct.
    """
    narrative, mark = dom_order(fixtures.CORRECT_REVIEW_ITEM_HTML, "narrative", "mark")
    assert narrative >= 0 and mark >= 0, "both markers must be found, or the order proves nothing"
    assert narrative < mark, "the reader was fooled by an attribute value"

    narrative, mark = dom_order(fixtures.MARK_BEFORE_NARRATIVE_HTML, "narrative", "mark")
    assert mark < narrative, "the reader missed a mark rendered ahead of its narrative"

    group, item = dom_order(fixtures.CORRECT_REVIEW_ITEM_HTML, "group-actions", "item-actions")
    assert group < item
    group, item = dom_order(fixtures.ITEM_ACTIONS_ABOVE_GROUP_HTML, "group-actions", "item-actions")
    assert item < group

    # A marker that is not there reads as -1 rather than as position 0, so a missing element cannot
    # silently satisfy an ordering assertion.
    assert dom_order(fixtures.ITEM_ACTIONS_ABOVE_GROUP_HTML, "narrative") == [-1]


def test_the_element_collector_finds_every_item_not_just_the_first():
    """`CT-CONSOLE-13`'s clauses are universal, so its sweep has to be too.

    `dom_order` and `element_text` both take the **first** match, which review measured as a real
    hole: a queue rendering item 1 narrative-first and item 5 mark-first passed a page-level check,
    and a score claim in item 7's narrative was never read. `elements` is what makes the sweep
    per-item; without it the clause is asserted about one row of a page with hundreds.
    """
    page = fixtures.CORRECT_REVIEW_ITEM_HTML + fixtures.MARK_BEFORE_NARRATIVE_HTML
    items = elements(page, "review-item")
    assert len(items) == 2, f"the collector found {len(items)} of the two review items"

    orders = [dom_order(item, "narrative", "mark") for item in items]
    assert orders[0][0] < orders[0][1], "the correct item read as inverted"
    assert orders[1][1] < orders[1][0], (
        "the inverted item read as correct — which is the page-level check's exact failure, "
        "surviving into the per-item one"
    )

    # And the page-level check that this replaces: it sees only the first item and is happy.
    page_level = dom_order(page, "narrative", "mark")
    assert page_level[0] < page_level[1], (
        "this is the assertion that used to run: it passes on a page whose second item renders "
        "the mark first, which is why the sweep is now per item"
    )


def test_the_audit_sweep_permits_the_actor_string_and_catches_the_claim():
    """`CT-CONSOLE-23` forbids presenting an actor string as an identity — not the string itself.

    A correct console **renders** `finalized_by`: the audit record exists, and the actor string is
    what the form supplied. What it may not do is present that string as verified, because in a
    dispute that is a false claim (RISK-12).

    So the honest rendering — the field, plus a sentence saying what it is not — must pass. A sweep
    that forbade the field outright would fail the correct implementation, and the honest sentence
    contains the very words the naive net looks for.
    """
    assert authenticated_identity_claims(fixtures.HONEST_AUDIT_SURFACE) == [], (
        "the sweep rejects the honest rendering, which is the copy CT-CONSOLE-23 requires"
    )
    assert "finalized by" in fixtures.HONEST_AUDIT_SURFACE.lower(), (
        "the honest fixture must actually render the actor string, or it is not the hard case"
    )

    claims = authenticated_identity_claims(fixtures.DISHONEST_AUDIT_SURFACE)
    assert len(claims) >= 2, (
        f"the sweep caught {len(claims)} of the three false identity claims in the dishonest "
        f"rendering: {claims}"
    )

    # **The negation must sit in the same clause as the term.** One sentence carrying both a false
    # identity claim and an unrelated "no changes" is the minimal form of the failure review
    # measured on a whole audit table: whole-sentence scoping exempts it and the sweep goes silent.
    assert authenticated_identity_claims(
        fixtures.AUDIT_SURFACE_WITH_A_CLAIM_BESIDE_A_NEGATION
    ), (
        "a false identity claim escaped because an unrelated negation shared its sentence — which "
        "on a real audit page is one row saying 'no items' disarming every other row"
    )


def test_visible_degradation_is_a_predicate_and_not_the_absence_of_mojibake():
    """`CT-CONSOLE-24` allows failing **or** degrading visibly — so the predicate is a disjunction.

    The trap is phrasing this as "no mojibake". Almost every output satisfies that, including a
    page that renders right-to-left text perfectly silently and leaves a monolingual operator with
    no way to know the ordering is wrong. That page is the failure the clause is about.

    So the three acceptable outcomes are enumerated — raised, refused, or a rendering that names
    the limitation — and a silent render satisfies none.
    """
    assert not visibly_degraded(fixtures.SILENTLY_DEGRADED_RENDERING, None, refused=False), (
        "a page that renders non-English text and says nothing counts as visible degradation, so "
        "the predicate would pass on the exact outcome CT-CONSOLE-24 forbids"
    )
    assert visibly_degraded(fixtures.HONESTLY_DEGRADED_RENDERING, None, refused=False)
    assert visibly_degraded("", ValueError("unsupported script"), refused=False)
    assert visibly_degraded("", None, refused=True)

    # **Phrases, not words.** A bare-word marker list passed on any page containing "english" —
    # the likeliest subject name in the pilot — and "ltr" matched inside "u**ltr**a-wide". Both
    # are pages that render RTL silently and satisfy the predicate, which is the outcome the
    # clause is about.
    for benign in (
        "English Language Paper 1 — student answer",
        "Ultra-wide diagram shown below",
        "Latin script detected",
    ):
        assert not visibly_degraded(benign, None, refused=False), (
            f"{benign!r} counts as visible degradation, so a console that silently reversed "
            f"right-to-left text on this page would pass CT-CONSOLE-24"
        )


def test_the_mojibake_markers_catch_corruption_and_leave_correct_pages_alone():
    """`CT-CONSOLE-24`'s second half had no control at all, which review found.

    `MOJIBAKE_MARKERS` was used only inside the red test and `MOJIBAKE_RENDERING` was defined and
    never imported — so one of this suite's four rules shipped unexercised, against the module's
    own stated principle. Worse, `"×"` (U+00D7) was in the list: neither probe is Hebrew, so it
    could never fire as a true positive, while `"1024 × 768"` on a crop view fires it. A marker
    that cannot catch what it is for and can catch what it is not is pure false positive; it is
    gone.
    """
    corrupt = [m for m in MOJIBAKE_MARKERS if m in fixtures.MOJIBAKE_RENDERING]
    assert corrupt, (
        "the markers do not detect UTF-8-decoded-as-Latin-1 output, which is the corruption "
        "CT-CONSOLE-24 forbids regardless of what else the page says"
    )

    for clean in (
        "<p>Crop shown at 1024 × 768 pixels.</p>",
        "<p>The grid is 3 × 4.</p>",
        fixtures.HONESTLY_DEGRADED_RENDERING,
        "<p>English Language Paper 1 — student answer</p>",
    ):
        present = [m for m in MOJIBAKE_MARKERS if m in clean]
        assert not present, f"{present} fired on correct copy: {clean!r}"


def test_the_repo_carries_no_client_toolchain_artefacts(repo_root):
    """`NFR-CONSOLE-02`, the half that needs no implementation — and that the PR claimed and
    did not assert.

    *"No npm toolchain, no build step... repairable by whoever is present at the school."* The
    render-time half of `CT-CONSOLE-21` waits on #122, but this half is a property of the
    repository and is checkable today. Review caught the docstring promising it while the body
    asserted nothing of the kind.

    The clean-environment **install** is achievable since #358 (`FR-STORE-15`):
    `pyproject.toml` declares a `[build-system]`, an `aeh` console script and a stdlib-only
    core, and the console's stylesheet ships as package data. What stays forbidden is the
    CLIENT toolchain — an npm manifest, a lockfile, a bundler config — because a build step
    between the source and the served page is what makes the console unrepairable by whoever
    is present at the school. A Python package build is not that step: it produces no client
    artifact and nothing to serve.
    """
    forbidden = (
        "package.json",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "webpack.config.js",
        "vite.config.js",
        "rollup.config.js",
        "tsconfig.json",
    )
    present = [name for name in forbidden if (repo_root / name).exists()]
    assert not present, (
        f"the repo carries {present}. NFR-CONSOLE-02: no npm toolchain and no build step, because "
        f"the console has to be repairable by whoever is present at the school."
    )
    assert not (repo_root / "node_modules").exists()

    # The flip this assertion's earlier form prescribed for exactly this case: the install is
    # now declared, so the suite asserts it rather than reporting it missing (#358).
    pyproject = read_repo_text(repo_root, "pyproject.toml")
    assert "[build-system]" in pyproject and "setuptools" in pyproject, (
        "pyproject.toml declares no Python build system. `FR-STORE-15` makes `pip install .` "
        "the way the harness reaches a school's machine, and CT-CONSOLE-21's clean-environment "
        "install depends on it."
    )
    assert 'aeh = "aeh.pipeline:main"' in pyproject, (
        "the `aeh` console script is not declared; the installed harness would carry no command."
    )
    assert "console_assets" in pyproject, (
        "the console's stylesheet is not packaged: an installed console would render unstyled "
        "(RISK-58), which is the one client-side artifact this suite cares about shipping."
    )


def test_visible_text_reads_the_page_rather_than_the_markup():
    """The claim sweeps are about what a reader sees.

    Run over raw markup, a sweep trips on class names and template comments and misses copy that
    lives in an attribute. `CT-CONSOLE-23`'s and `-24`'s assertions are both about rendered text,
    so both go through this.
    """
    assert visible_text(fixtures.CORRECT_REVIEW_ITEM_HTML) == (
        "Accept all 12. Reviewed. The derivation on line 12 omits its assumption. met. Skip."
    )
    assert "data-role" not in visible_text(fixtures.CORRECT_REVIEW_ITEM_HTML)

    # **Block elements terminate a sentence.** Review measured the audit sweep going vacuous on a
    # table-shaped page: joined by spaces the whole table was one "sentence", and a single row
    # saying "no items" exempted every other row from the negation filter. An audit surface is a
    # table, so that was the shape `TC-CONSOLE-C23` would actually have run on.
    table = (
        "<table><tr><td>Finalized by</td><td>r.mensah</td></tr>"
        "<tr><td>Items left provisional</td><td>no items</td></tr></table>"
    )
    assert visible_text(table).count(".") >= 3, (
        f"a table collapsed to {visible_text(table)!r}; without sentence boundaries every claim "
        f"sweep run over it becomes one segment and one stray negation disarms the lot"
    )


def test_element_text_slices_to_one_element_rather_than_the_page():
    """`CT-CONSOLE-13` runs the narrative rule over the **narrative**, not the rendering.

    The mark is a numeral in scoring company by definition — that is what a mark is — so a rule run
    over the whole page condemns every correct review item. Mutation testing found this: making
    `element_text` return the whole page left the suite green, which meant the slice nothing was
    asserting was the thing keeping `TC-CONSOLE-C13` from failing against a compliant console.
    """
    narrative = element_text(fixtures.CORRECT_REVIEW_ITEM_HTML, "narrative")
    assert narrative == "The derivation on line 12 omits its assumption."
    assert "Accept all 12" not in narrative and "met" not in narrative, (
        "the slice leaked the group action and the mark, so the narrative rule would be run over "
        "the mark it is meant to exclude"
    )
    assert element_text(fixtures.CORRECT_REVIEW_ITEM_HTML, "mark") == "met"
    assert element_text(fixtures.CORRECT_REVIEW_ITEM_HTML, "not-a-marker") == ""

    # **A void element must not raise the nesting depth.** `<img>` has no end tag, so counting it
    # leaves the slice open to the end of the document — and an image crop inside a review item is
    # exactly what S8 renders (`FR-CONSOLE-29`). Review found the slice swallowing the mark
    # through one `<img>`, which is the failure the slice exists to prevent, reintroduced.
    with_crop = fixtures.REVIEW_ITEM_WITH_A_CROP_IN_THE_NARRATIVE
    assert element_text(with_crop, "narrative") == "Line 3 shows the wrong sign."
    assert not forbidden_narrative_claims(element_text(with_crop, "narrative"))
    assert forbidden_narrative_claims(visible_text(with_crop)), (
        "the mark in this fixture no longer trips the rule, so the slice above is not being shown "
        "to matter"
    )

    # And the composition the case actually relies on, on an item whose mark renders its points:
    # the page as a whole trips the narrative rule, the sliced narrative does not. If both behaved
    # the same the slice would be decoration, and TC-CONSOLE-C13 would go red against a correct
    # console the first time a mark displayed a number.
    page = fixtures.REVIEW_ITEM_WHOSE_MARK_TRIPS_THE_RULE
    assert forbidden_narrative_claims(visible_text(page)), (
        "the whole-page sweep does not trip on a mark that renders its points, so this fixture no "
        "longer demonstrates why the slice is needed"
    )
    assert not forbidden_narrative_claims(element_text(page, "narrative"))


def test_the_live_corrections_run_commands_are_the_requirement_that_adds_them(repo_root):
    """§4.8.7's five run commands (#1001) are one requirement's: `FR-CONSOLE-102` pins the
    enumerated operations every run read and every transport share. An entry naming no such
    requirement is an undeclared write path wearing a vocabulary entry."""
    design = _normalized(repo_root, DESIGN)
    assert LIVE_CORRECTIONS_CONTROL_ACTIONS == {
        "pause run": "FR-CONSOLE-102",
        "resume run": "FR-CONSOLE-102",
        "stop run": "FR-CONSOLE-102",
        "cancel run": "FR-CONSOLE-102",
        "delete run": "FR-CONSOLE-102",
    }, "a run command was added or removed: that is a design decision, cite it"
    assert "| fr-console-102 |" in design, "FR-CONSOLE-102 is not defined in the design"
    for action in LIVE_CORRECTIONS_CONTROL_ACTIONS:
        assert f"`{action.replace(' ', '-')}`" in design, (
            f"the design does not name the enumerated slug `{action.replace(' ', '-')}`")


def test_the_corrections_control_actions_are_the_requirements_that_add_them(repo_root):
    """The teacher-corrections delta's five actions, each from the requirement that adds it —
    the same rule the other deltas' actions meet: an entry naming no requirement is an
    undeclared write path wearing a vocabulary entry."""
    delta = _normalized(repo_root, "docs/design/console_teacher_corrections_delta.md")
    assert CORRECTIONS_CONTROL_ACTIONS == {
        "rename student": "FR-CONSOLE-64",
        "remove student": "FR-CONSOLE-65",
        "move paper to student": "FR-CONSOLE-66",
        "remove paper": "FR-CONSOLE-67",
        "replace test paper": "FR-CONSOLE-68",
        "discard draft package": "FR-CONSOLE-111",
    }, "a corrections control action was added or removed: that is a design decision, cite it"
    for action, requirement in CORRECTIONS_CONTROL_ACTIONS.items():
        assert f"| {requirement.lower()} |" in delta, f"{requirement} is not defined in the delta"
        assert f"(`{action}`)" in delta, f"the delta's {requirement} does not name `{action}`"
