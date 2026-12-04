"""`TC-HELP-09` (issue #917, FR-HELP-09) — the rung-0 half: the teacher guide and the in-app
help name the r2 screens, and the help census finds no sentence that promises a screen the
console does not ship.

Statistical validity test plan §3.24, story T24 (§6: "Help r2", browser + docs census, S31,
not written ahead). The rung-4 half — the in-app help routes serving this same help in a real
browser — is `tests/browser/spa/test_tc_help_09_in_app_help.py`; the shared vocabulary and
census are `tests/support/help_r2_census.py`.

| Case | What is asserted |
|---|---|
| `TC-HELP-09` (FR-HELP-09) | The teacher guide (docs and its packaged in-app copy) and the in-app help corpus name the minute budget and its "not a risk level" reason, group decisions, ranges and finalizing, the whole-grade sample, the footer naming the test version and graders, and local-computer mode with `served_as`. Every `#/…` address the help names is a shipped console screen; the operating tutorial's screen map carries every screen name → address pair, including the r2 screens. |

**Why the census is address-based.** FR-HELP-09 says "Every claim names a screen that exists",
and the plan's sibling case (`TC-HELP-08`, §3.13) operationalizes the same census as "every
claim ... names a route that exists". A screen's address is the one part of a claim that is
exact: prose can say "Results" truthfully, but `/#/results-typo` is unambiguously a promise of
a screen. The address set is the SPA router's shipped routes, held to `ui/src/App.tsx` by
`routes_missing_from_the_router()`; the browser arm visits every address the help names.

**No marker.** This is a rung-0 static census (files in, exact strings out): it is fast and
always runnable, so it belongs in the fast tier rather than behind `integration`/`browser`.
The browser arm carries those markers because E6 is conditional (TS-49).

**Written ahead: no** — S31 (#893) landed the docs and the packaged manuals, so these cases are
expected green. A failure is a defect in the help, not in the test (the issue's evaluation
strategy).
"""

from __future__ import annotations

from tests.support import help_r2_census as census


def test_tc_help_09_the_guide_and_the_in_app_help_name_every_r2_topic() -> None:
    """Every FR-HELP-09 explanation is present in the teacher guide, in its packaged in-app
    copy, and somewhere in the in-app help corpus — each with the concrete words the plan
    names (the minute range and the risk-level contrast, Apply to all / one decision, range and
    Approve all grades and settling, the whole-grade sample's address, the line under every
    grade with version and graders, and local mode with `served_as`)."""
    guide = census.GUIDE.read_text(encoding="utf-8")
    packaged = census.PACKAGED_GUIDE.read_text(encoding="utf-8")
    manuals = census.in_app_manual_texts()

    problems: list[str] = []
    for where, text in (
        ("the teacher guide (docs/teacher-guide-how-grading-works.md)", guide),
        ("the packaged in-app copy of the teacher guide", packaged),
    ):
        problems += [f"{where} {problem}" for problem in census.problems_with_topics(text)]
        problems += [f"{where} {problem}" for problem in census.problems_with_footer(text)]

    # The in-app help corpus: each explanation must be carried by *one* packaged manual in
    # full, not smeared across the five. A manual a teacher has to open is the unit they read.
    for name, atoms in census.TOPIC_ATOMS:
        if not any(not census.problems_with_topics(text, ((name, atoms),))
                   for text in manuals.values()):
            problems.append(f"no single in-app manual names {name}")
    if not any(not census.problems_with_footer(text) for text in manuals.values()):
        problems.append("no single in-app manual explains the footer that names the test "
                        "version and graders")

    assert not problems, (
        "FR-HELP-09's r2 explanations are incomplete:\n  " + "\n  ".join(problems))


def test_tc_help_09_no_help_sentence_names_a_screen_that_does_not_exist() -> None:
    """The help census: every `#/…` address in the teacher guide and every packaged manual is a
    route the console ships; the operating tutorial's screen map is a census (not a sample),
    its every row resolves, and the r2 screens are listed with the addresses the SPA dispatches.
    """
    problems = census.unknown_routes(census.help_texts())
    problems += census.problems_with_screen_map(
        census.OPERATING_TUTORIAL.read_text(encoding="utf-8"))

    # The census must have claims to judge: the r2 addresses the guide leans on are present.
    refs = set(census.documented_route_refs())
    for route in ("/review", "/results", "/results/whole-grade", "/monitor", "/help"):
        if route not in refs:
            problems.append(f"the help never names {route!r}, though FR-HELP-09 requires it")
    if len(refs) < census.MIN_SCREEN_MAP_ROWS:
        problems.append(f"the help names only {len(refs)} distinct screens; the census would "
                        "be a sample")

    # And the declared screen set is not imaginary: the router dispatches each one.
    problems += [f"the census accepts {route!r}, but ui/src/App.tsx does not dispatch it"
                 for route in census.routes_missing_from_the_router()]

    assert not problems, "the help census failed:\n  " + "\n  ".join(problems)


def test_tc_help_09_the_census_flags_an_invented_screen_and_passes_the_shipped_ones() -> None:
    """Sensitivity self-check, so the census cannot go green by going blind: a valid r2 address
    passes, a phantom address is flagged, and the parameterized student route — spelled
    `{submission-id}` in the manual and `{submission_id}` in the router — is one screen."""
    assert census.unknown_routes(
        {"guide": "Open `/#/results/whole-grade` and `/#/review`."}) == []
    assert census.unknown_routes(
        {"guide": "Open `/#/results/students/{submission-id}`."}) == []

    phantom = census.unknown_routes({"guide": "See the summary at `/#/hall-of-mirrors`."})
    assert len(phantom) == 1 and "hall-of-mirrors" in phantom[0], (
        f"the census did not flag an invented screen: {phantom!r}")

    # The topic detector is sensitive too: a text with none of the r2 explanations names none.
    assert census.problems_with_topics("Nothing about grading here.")
