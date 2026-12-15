"""The console's optional rubric generation from a blank test and perfect answer sheet.

The action stays `draft package from documents`: its body carries two optional document
roles and `generate_rubric`. These cases pin the teacher-facing validation, the generated
file beside the draft, and the PDF download the authoring report links to.
"""

from __future__ import annotations

import base64
import json

import pytest

from aeh.console import authoring_actions
from tests.support.author_vocabulary import ScriptedProvider, chain_from_config
from tests.support.console_redesign_world import (
    _action,
    _request,
    draft_read,
    served_authoring,
    wait_for_job,
)

pytestmark = pytest.mark.integration


def _document(name: str, text: str, role: str | None = None) -> dict[str, object]:
    document: dict[str, object] = {
        "name": name,
        "content_base64": base64.b64encode(text.encode("utf-8")).decode("ascii"),
    }
    if role is not None:
        document["role"] = role
    return document


def _generation_reply() -> str:
    return json.dumps({
        "package": "FORCES-1",
        "questions": [
            {
                "id": "Q1", "type": "open", "text": "Explain why the crate stays still.",
                "points": 4, "options": None,
                "expected_answer": "Friction acts up the ramp and balances the pull.",
                "rubrics": [{
                    "type": "levels", "points": 4,
                    "bands": [
                        {"name": "None", "points": 0, "descriptor": "Names no force."},
                        {"name": "Full", "points": 4,
                         "descriptor": "Names friction and explains the balance."},
                    ],
                }],
            },
        ],
        "grades": None,
        "gaps": [],
    })


def _script_provider(monkeypatch) -> None:
    chain = chain_from_config()
    provider = ScriptedProvider(
        replies=[
            _generation_reply(),
            json.dumps({"questions": [{
                "id": "Q1", "type": "open", "points": 4,
                "text": "Explain why the crate stays still.",
                "model_answer": "Friction acts up the ramp.",
            }]}),
            json.dumps({"bands": [
                {"name": "None", "points": 0, "descriptor": "Names no force."},
                {"name": "Full", "points": 4,
                 "descriptor": "Names friction and explains the balance."},
            ]}),
            json.dumps({"grades": None}),
        ],
        build_id=chain[0].build_id,
    )
    monkeypatch.setattr(authoring_actions, "_provider_for", lambda _environ: provider)


def test_the_action_refuses_a_generation_request_without_both_roles(served_authoring) -> None:
    _server, port, _store, _data_dir = served_authoring
    answer = _action(port, "draft package from documents", {
        "documents": [_document("test-paper.txt", "Question 1", "test_paper")],
        "generate_rubric": True,
    })
    assert answer["refused"] is True
    assert "exactly one" in answer["detail"]
    assert "blank test paper" in answer["detail"]
    assert "job_id" not in answer


def test_the_action_generates_a_rubric_and_the_read_serves_its_pdf(
        served_authoring, monkeypatch) -> None:
    _server, port, _store, _data_dir = served_authoring
    _script_provider(monkeypatch)
    answer = _action(port, "draft package from documents", {
        "documents": [
            _document("test-paper.txt", "Question 1. Explain why the crate stays still. "
                                         "(4 marks)", "test_paper"),
            _document("answer-sheet.txt", "Question 1. Friction acts up the ramp and "
                                          "balances the pull.", "answer_sheet"),
        ],
        "generate_rubric": True,
    })
    assert answer["dispatched"] is True
    record = wait_for_job(port, answer["job_id"], timeout=90)
    assert record["state"] == "succeeded", record
    assert "generated rubric" in record["progress"]["current"]

    draft = draft_read(port)["draft"]
    assert draft is not None
    assert draft["generated_rubric"] is not None
    package_id = draft["package_id"]
    status, headers, pdf = _request(
        port, "GET", f"/api/v1/authoring/rubric?package_id={package_id}")
    assert status == 200, pdf
    assert headers.get("Content-Type", "").startswith("application/pdf")
    assert pdf.startswith(b"%PDF")
