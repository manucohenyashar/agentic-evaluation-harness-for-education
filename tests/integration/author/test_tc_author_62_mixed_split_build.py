"""`TC-AUTHOR-62` (integration half) — AF-26's choose-and-explain paper, drafted from its
recorded replies and built for real, scores each mixed question out of its own points, split
the way the paper says (FR-AUTHOR-06, FR-AUTHOR-07).

AF-26 (`sci8-heat-01-test.pdf`) states:
- Q2 "1 mark for the choice, 3 marks for the explanation";
- Q3 "(6 MARKS: 2 + 4)";
- Q4 no split at all.
Its ANSWERS line gives every key. The draft runs through `AuthoringService.draft()` with the
recorded provider (no network). The test then supplies the sign-off and builds the package
with `aeh package build` into a real store. The built rows show:
- each key line's maximum is the share the paper states (2 for Q3), or 1 when it states none
  (Q4);
- each mixed question's criterion maxima add up to its points;
- the report names the unstated split as `split Q4`, and nothing else is a gap.

Isolation: rung 2 — real Tier P store under `tmp_path`, the recorded provider, the real build
CLI.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import aeh.agg  # noqa: F401 — the full migration chain (CLAUDE.md)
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
from aeh.grade.service import _criterion_max
from aeh.pipeline import cli
from tests.support import rubric_methods as rm
from tests.support.author_vocabulary import (
    AUTHOR_ISSUE,
    AUTHOR_MODULE,
    RECORDINGS,
    af,
    chain_from_config,
    make_service,
)
from tests.support.impl import require

pytestmark = pytest.mark.integration

#: The paper's points and the choice's share, as AF-26 prints them (Q1 is a plain mcq).
POINTS = {"Q1": 1, "Q2": 4, "Q3": 6, "Q4": 3}
KEY_SHARE = {"Q1": 1, "Q2": 1, "Q3": 2, "Q4": 1}


def test_tc_author_62_af26_builds_each_mixed_question_on_the_paper_s_split(
        tmp_path: Path, capsys, make_fixture_provider, network_guard) -> None:
    author = require(AUTHOR_MODULE, issue=AUTHOR_ISSUE)
    out = tmp_path / "draft"
    out.mkdir()
    result = make_service(author, chain_from_config(), make_fixture_provider(RECORDINGS)).draft(
        documents=sorted(af("AF-26").glob("*.pdf")), output_dir=out)
    assert not result.unresolved, result.unresolved

    report = result.report_path.read_text(encoding="utf-8")
    assert "split Q4" in report, "the unstated split must be named for the teacher"
    for qid in ("Q2", "Q3"):
        assert f"split {qid}" not in report, f"{qid}'s paper states its split"

    text = result.draft_path.read_text(encoding="utf-8")
    assert text.count("<<PLACEHOLDER") == 1 and "<<PLACEHOLDER: approved_by>>" in text, (
        "AF-26 drafts with only the sign-off left to fill")
    # The unstated split is a note, not a question: review asks only for the sign-off.
    review = make_service(author, chain_from_config(), make_fixture_provider(RECORDINGS)) \
        .review(draft_path=result.draft_path,
                answers=[author.ReviewAnswer(item_id="approved_by", value="Ms Okafor")])
    assert review.ready and review.remaining == (), review
    spec = result.draft_path
    data_dir = tmp_path / "data"
    capsys.readouterr()
    code = cli.main(["package", "build", "--data-dir", str(data_dir), "--spec", str(spec)])
    built = capsys.readouterr()
    assert code == 0, f"the build refused AF-26's draft: {built.err or built.out}"
    version = json.loads(built.out)["package_version"]

    [path] = list((data_dir / "packages").glob("*.pkg.sqlite"))
    criteria = {row["criterion_id"]: row for row in rm.rows(path, "criterion", version)}
    bands = rm.rows(path, "band", version)
    spans: dict[str, tuple[float, float]] = {}
    for criterion_id in criteria:
        points = [float(b["points"]) for b in bands if b["criterion_id"] == criterion_id]
        if points:
            spans[criterion_id] = (min(points), max(points))

    for qid, share in KEY_SHARE.items():
        assert _criterion_max(criteria[f"C_{qid}_key"], spans) == share, (
            f"{qid}'s choice is worth {share} on the paper")
    totals: dict[str, float] = {}
    for criterion in criteria.values():
        if not criterion["component_of"]:
            totals[criterion["question_id"]] = (totals.get(criterion["question_id"], 0.0)
                                                + _criterion_max(criterion, spans))
    assert totals == {qid: float(points) for qid, points in POINTS.items()}
