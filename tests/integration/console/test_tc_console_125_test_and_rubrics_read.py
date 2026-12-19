"""`TC-CONSOLE-125` (FR-CONSOLE-104) — the loaded test and its rubrics, as the console
reads them.

A test reaches the console either authored from the teacher's documents or imported from a
`.aehpkg` backup (Route B). Before this read, an imported test could be listed by name and
downloaded as a PDF, but its questions and rubrics had no screen at all: the draft reads
read a draft file an imported package does not have. This is the read behind the
**Test & rubrics** screen (FR-UI-61).

| Arm | Expected |
|---|---|
| a console with no test | a 200 document with a null version, no questions, and a teacher-worded note |
| the shipped backup imported | the test's version label, approver, three questions with their prompts, and all five rubrics with their score levels |
| a version with criteria but no confirmed question rows | the criteria are grouped by their own `question_id` and still shown, with the points they declare |
| an explicitly named version the console does not hold | a 400 refusal in words, no `@hash`, never a 500 |

**Isolation: rung 3 (E1)** — a real store, a real console on a real loopback socket; the
reads are taken over the console's own HTTP surface, and the import goes through the
console's own `export/import package` control (the Route B path).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

import aeh.agg  # noqa: F401 — the full migration chain before the first store open (CLAUDE.md)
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
from aeh.pkg import PackageCatalog
from tests.support.console_redesign_world import _get_json, _request, served_console

pytestmark = pytest.mark.integration

REPO = Path(__file__).resolve().parents[3]
SAMPLE_BACKUP = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.aehpkg"


def _import_backup(server) -> None:
    """The shipped English backup through the console's own import control — the Route B
    path the teacher takes, not a catalog call."""
    data = SAMPLE_BACKUP.read_bytes()
    outcome = server.app.perform(
        "export/import package",
        content_base64=base64.b64encode(data).decode("ascii"),
        name=SAMPLE_BACKUP.name,
    )
    assert outcome.dispatched, outcome.detail


def test_tc_console_125_a_console_with_no_test_answers_a_named_no_test_document(
        served_console):
    """The bare read answers a document, not a refusal: the route census drives every read
    bare, and a screen opened before a test exists says so in words."""
    _server, port, _store, _data_dir = served_console

    doc = _get_json(port, "/api/v1/packages/test")

    assert doc["package_version_id"] is None
    assert doc["questions"] == []
    assert doc["grades"] == {"plain_language": "", "rows": []}
    assert doc["note"] and "No test is loaded" in doc["note"]


def test_tc_console_125_an_imported_backup_reads_back_with_its_questions_and_rubrics(
        served_console):
    """The shipped backup, imported through the console, reads back as the test a teacher
    can check: its version in teacher words, its approver, the three questions, and every
    rubric with the levels its answers can reach."""
    server, port, _store, _data_dir = served_console
    _import_backup(server)

    doc = _get_json(port, "/api/v1/packages/test?package=ENG7-READ-01")

    assert doc["package_id"] == "ENG7-READ-01"
    assert doc["package_version"] == "version 1"
    assert "@" not in str(doc["package_version"])
    assert doc["approved_by"] == "Manu"
    assert doc["total_points"] == 8
    assert [question["number"] for question in doc["questions"]] == [1, 2, 3]
    assert "lamp" in doc["questions"][1]["text"].lower()
    # TC-AUTHOR-66: each question names its rubric type the way the tutorial does.
    assert [question["rubric_type"] for question in doc["questions"]] == [
        "Points up to a maximum", "Levels", "Teacher's own words",
    ]

    rubrics = {
        rubric["criterion_id"]: rubric
        for question in doc["questions"]
        for rubric in question["rubrics"]
    }
    assert set(rubrics) == {"C_Q1", "C_Q1_aspect1", "C_Q1_aspect2", "C_Q2", "C_Q3"}

    aspect = rubrics["C_Q1_aspect1"]
    assert aspect["score_method"] == "bands"
    assert [level["name"] for level in aspect["score_levels"]] == ["absent", "present"]
    assert [level["points"] for level in aspect["score_levels"]] == [0.0, 1.0]

    assert [level["name"] for level in rubrics["C_Q2"]["score_levels"]] == [
        "None", "Limited", "Adequate", "Full",
    ]
    assert rubrics["C_Q2"]["score_levels"][-1]["points"] == 3.0
    assert rubrics["C_Q3"]["score_levels"][-1]["descriptor"] != ""

    # The composite is marked through its aspects: it carries no levels of its own, and
    # its points are its aspects'. The screen says so rather than showing an empty list.
    assert rubrics["C_Q1"]["score_levels"] == []

    assert doc["grades"]["rows"] == [
        {"grade": "fail", "lowest_total": 0.0},
        {"grade": "pass", "lowest_total": 6.0},
    ]
    assert "Sum of criterion points" in doc["grades"]["plain_language"]


def test_tc_console_125_criteria_without_question_rows_are_still_shown(served_console):
    """An imported package whose inventory was never confirmed stores criteria and no
    question rows. The read groups those criteria by their own `question_id` and renders
    them — dropping them would show a test with no rubrics at all."""
    _server, port, store, _data_dir = served_console
    catalog = PackageCatalog(store.package("pkg-derived"), package_id="pkg-derived")
    catalog.ensure_package()
    version = catalog.create_version(None)
    catalog.add_criterion(version, "C1", question_id="Q1", kind="open", max_points=4.0)
    catalog.add_band(version, "C1", 0, "met", 4.0, "The answer is complete.")
    catalog.publish(version, approved_by="tester")

    doc = _get_json(port, "/api/v1/packages/test?package=pkg-derived")

    assert doc["package_version_id"] == version
    assert len(doc["questions"]) == 1
    question = doc["questions"][0]
    assert question["question_id"] == "Q1"
    assert question["text"] == ""
    assert question["points"] == 4.0
    assert [rubric["criterion_id"] for rubric in question["rubrics"]] == ["C1"]
    assert question["rubrics"][0]["score_levels"] == [
        {"name": "met", "points": 4.0, "descriptor": "The answer is complete."},
    ]


def test_tc_console_125_an_unknown_named_version_is_refused_in_words(served_console):
    """A version the console does not hold is the caller's mistake: a 400 whose sentence
    names no id. The `@hash` form is internal and never reaches a teacher."""
    _server, port, _store, _data_dir = served_console

    status, _headers, raw = _request(
        port, "GET",
        "/api/v1/packages/test?package_version=ENG7-READ-01@0123456789ab")

    assert status == 400
    body = json.loads(raw)
    assert "not in this console's records" in body["error"]
    assert "@" not in body["error"]
