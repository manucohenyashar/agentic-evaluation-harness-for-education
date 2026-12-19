"""`TC-CONSOLE-135` (FR-CONSOLE-111) — starting fresh: `discard draft package` clears an
unfinished draft with its report and generated rubric, its documents can be drafted again
with nothing carried over, and a published test's draft is never touched.

**Isolation: rung 3 (E1)** — real store, real console over HTTP, the recorded provider.
"""

from __future__ import annotations

import os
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
from aeh.author import content_digest, generated_rubric_filename, with_approval_marker
from aeh.author.report import draft_filename, report_filename
from tests.support.console_redesign_world import (
    _action,
    draft_path_in,
    draft_read,
    run_draft_job,
    served_authoring,  # noqa: F401 — the fixture
)

pytestmark = pytest.mark.integration


def _write_draft(folder: Path, package_id: str, *, published: bool = False) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / draft_filename(package_id)
    text = f'package = "{package_id}"\n'
    if published:
        text = with_approval_marker(text, package_id, f"{package_id}@v1",
                                    content_digest(text))
    path.write_text(text, encoding="utf-8")
    return path


def test_a_discarded_draft_is_gone_and_its_documents_can_be_drafted_again(served_authoring):
    _server, port, _store, data_dir = served_authoring
    run_draft_job(port, "AF-02")
    before = draft_read(port)
    package_id = before["draft"]["package_id"]
    assert before["unfinished"] == [package_id]
    path = draft_path_in(data_dir, package_id)
    report = path.with_name(report_filename(package_id))
    rubric = path.with_name(generated_rubric_filename(package_id))
    rubric.write_text("# A generated rubric\n", encoding="utf-8")
    clean_report = report.read_text(encoding="utf-8")
    gap = before["draft"]["placeholders"][0]
    _action(port, "answer authoring review", {
        "package_id": package_id, "item_id": gap["item_id"], "value": "Ms Rivera"})
    assert report.read_text(encoding="utf-8") != clean_report, "no answer was recorded"

    outcome = _action(port, "discard draft package", {"package_ids": [package_id]})

    assert outcome["refused"] is False, outcome["detail"]
    assert not any(file.exists() for file in (path, report, rubric))
    after = draft_read(port)
    assert after["draft"] is None and after["unfinished"] == []
    # The same files again, with no `replace`: nothing stands, so nothing is replaced.
    _answer, record = run_draft_job(port, "AF-02")
    assert record["state"] == "succeeded"
    assert report.read_text(encoding="utf-8") == clean_report, (
        "an answer from the discarded attempt came back")


def test_a_published_draft_is_refused_and_nothing_goes_with_it(served_authoring):
    _server, port, _store, data_dir = served_authoring
    folder = Path(data_dir, "authoring")
    unfinished = _write_draft(folder, "A-UNFINISHED")
    published = _write_draft(folder, "B-PUBLISHED", published=True)
    assert draft_read(port)["unfinished"] == ["A-UNFINISHED"]

    outcome = _action(port, "discard draft package",
                      {"package_ids": ["A-UNFINISHED", "B-PUBLISHED"]})

    assert outcome["refused"] is True
    assert "already published" in outcome["detail"]
    assert unfinished.is_file() and published.is_file()
    for named in ([], ["../A-UNFINISHED"], ["NO-SUCH-DRAFT"]):
        assert _action(port, "discard draft package", {"package_ids": named})["refused"]
    assert unfinished.is_file()


def test_the_unnamed_draft_read_opens_the_draft_last_written(served_authoring):
    """A second test's draft once stayed hidden behind the first's, by name order."""
    _server, port, _store, data_dir = served_authoring
    folder = Path(data_dir, "authoring")
    first = _write_draft(folder, "A-FIRST", published=True)
    second = _write_draft(folder, "B-SECOND")
    os.utime(first, ns=(1_000_000_000, 1_000_000_000))
    os.utime(second, ns=(2_000_000_000, 2_000_000_000))
    assert draft_read(port)["draft"]["package_id"] == "B-SECOND"
