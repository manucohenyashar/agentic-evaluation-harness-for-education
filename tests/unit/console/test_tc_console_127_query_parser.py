"""`TC-CONSOLE-127` (issue #1085) — the deterministic AI-decisions query parser.

Daymark visual test plan §3.13, story T6. FR-CONSOLE-106 / ADR-73: a free-text teacher query is
read into chips by rules, offline — questions, lenses, students, levels, criteria — and anything
the rules cannot read is one plain text filter. The decision table is the plan's, verbatim.

The parser's own defects are fixed in this change (no `TC-*` coverage existed): a criterion
named by its distinctive opening words now resolves to its full label ("Partial on uses
evidence" → "Uses evidence from the text"), and an unreadable query's text chip keeps the
teacher's own casing ("Q9", not "q9").

**Markers.** None (fast tier).
"""

from __future__ import annotations

import random

import pytest

from aeh.console.confidence_reads import parse_query

QUESTIONS = ["Q1", "Q2", "Q3", "Q4"]
STUDENTS = ["Amara Okafor", "Tomas Reader"]
LEVELS = ["Pass", "Partial", "None", "Evidenced", "Limited"]
CRITERIA = ["Uses evidence from the text", "Quotes accurately"]


def _parse(query: str) -> list[dict[str, str]]:
    return parse_query(query, questions=QUESTIONS, students=STUDENTS, levels=LEVELS,
                       criteria=CRITERIA)


@pytest.mark.parametrize("query, expected", [
    ("Q3 answers where the graders disagreed",
     [{"kind": "question", "value": "Q3"}, {"kind": "lens", "value": "disagreed"}]),
    ("low confidence Amara",
     [{"kind": "lens", "value": "low"}, {"kind": "student", "value": "Amara Okafor"}]),
    ("Partial on uses evidence",
     [{"kind": "level", "value": "Partial"},
      {"kind": "criterion", "value": "Uses evidence from the text"}]),
    ("", []),
    ("zzz", [{"kind": "text", "value": "zzz"}]),
    ("Q9", [{"kind": "text", "value": "Q9"}]),
])
def test_tc_console_127_decision_table(query, expected):
    assert _parse(query) == expected


def test_tc_console_127_a_thousand_character_query_parses_without_error():
    chips = _parse("x" * 1000)
    assert chips == [{"kind": "text", "value": "x" * 1000}]


def test_tc_console_127_two_hundred_random_queries_make_no_model_call(network_guard):
    """The property: the parser is rule-based and offline. Any egress fails the guard; the
    provider journal therefore records zero calls (CT-PROV-15)."""
    rng = random.Random(1085)
    alphabet = "abcdefghijklmnopqrstuvwxyz Q1234567890-?'"
    for _ in range(200):
        query = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 80)))
        parse_query(query, questions=QUESTIONS, students=STUDENTS, levels=LEVELS,
                    criteria=CRITERIA)
    network_guard.assert_no_network()
