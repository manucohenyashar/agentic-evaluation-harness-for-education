"""`TC-AUTHOR-60` — an analytic question and a capped list survive the real build, and grade
as the teacher's scheme says (FR-AUTHOR-07 amendment, FR-PKG-25).

The draft is assembled from accepted rubric-step proposals (the same code path a live draft
takes), filled at review, written as TOML and built with `aeh package build` into a real
store. The assertions read the built rows and the grade path's own readers:

* the analytic question's criteria are standalone band lines named in `construct_tag`, and
  their maxima (the grade path's `_criterion_max`) add up to the question's points;
* the capped list is one `evidence_sum` composite whose cumulative aspects' maxima add up to
  the cap — so no combination of aspect outcomes can score above it;
* the grade labels name each analytic criterion distinctly ("Q2 — Reason"), and the export
  spec carries the names back.

Isolation: rung 2 — real Tier P store under `tmp_path`, the real build and export CLI; no
provider is reachable.
"""

from __future__ import annotations

import itertools
import json
import tomllib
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
from aeh.author.rubric import parse_rubric
from aeh.author.spec import assemble, render_draft
from aeh.grade.service import _criterion_max, criterion_labels
from aeh.pipeline import cli
from tests.support import rubric_methods as rm

pytestmark = pytest.mark.integration

PACKAGE = "TC-AUTHOR-60"
Q1 = {"id": "Q1", "type": "open", "points": 3, "text": "Name three ways a cactus saves water.",
      "model_answer": "Spines instead of leaves; a waxy skin; a stem that stores water."}
Q2 = {"id": "Q2", "type": "open", "points": 6,
      "text": "Why does Tomas keep the lamp burning? Use evidence from the passage.",
      "model_answer": "Someone might still need the light: the small fishing boat."}


def _ladder(top: int, skill: str) -> list[dict]:
    return [{"name": name, "points": points, "descriptor": f"{skill}: {name.lower()} level"}
            for name, points in zip(("None", "Partial", "Clear", "Full"),
                                    (0, 1, 2, top))]


def _proposals() -> dict[str, dict]:
    capped, complaints = parse_rubric(Q1, json.dumps({
        "key": None, "bands": None, "criteria": None, "derivation_description": None,
        "aspects": [{"description": "names an adaptation that saves or stores water "
                                    "(accept: spines, waxy skin, a water-storing stem, "
                                    "shallow roots, stomata open at night)",
                     "points": 1, "max_count": 3}]}))
    assert complaints == [], complaints
    analytic, complaints = parse_rubric(Q2, json.dumps({
        "key": None, "bands": None, "aspects": None, "derivation_description": None,
        "criteria": [{"name": "Reason", "bands": _ladder(3, "reason")},
                     {"name": "Evidence", "bands": _ladder(3, "evidence")}]}))
    assert complaints == [], complaints
    return {"Q1": capped, "Q2": analytic}


def _build(tmp_path: Path, capsys) -> tuple[Path, str]:
    assembly = assemble(PACKAGE, [Q1, Q2], _proposals(), {}, {}, {"pass": 5, "fail": 0})
    text = render_draft(assembly).replace('"<<PLACEHOLDER: approved_by>>"', '"Ms Okafor"')
    assert "<<PLACEHOLDER" not in text, text
    spec = tmp_path / "draft.toml"
    spec.write_text(text, encoding="utf-8")
    data_dir = tmp_path / "data"
    capsys.readouterr()
    code = cli.main(["package", "build", "--data-dir", str(data_dir), "--spec", str(spec)])
    out = capsys.readouterr()
    assert code == 0, f"the build refused the draft: {out.err or out.out}"
    return data_dir, json.loads(out.out)["package_version"]


def test_tc_author_60_analytic_and_capped_lines_build_and_sum(tmp_path, capsys):
    data_dir, version = _build(tmp_path, capsys)
    path = data_dir / "packages" / f"{PACKAGE}.pkg.sqlite"
    criteria = {row["criterion_id"]: row for row in rm.rows(path, "criterion", version)}
    bands = rm.rows(path, "band", version)
    spans: dict[str, tuple[float, float]] = {}
    for criterion_id in criteria:
        points = [float(b["points"]) for b in bands if b["criterion_id"] == criterion_id]
        if points:
            spans[criterion_id] = (min(points), max(points))

    # The analytic question: two standalone named lines whose maxima sum to its points.
    analytic = [c for c in criteria.values() if c["question_id"] == "Q2"]
    assert sorted(c["construct_tag"] for c in analytic) == ["Evidence", "Reason"]
    assert all(not c["component_of"] for c in analytic)
    assert sum(_criterion_max(c, spans) for c in analytic) == Q2["points"]

    # The capped list: one composite, three cumulative aspects, their maxima = the cap.
    aspects = [c for c in criteria.values() if c["component_of"] == "C_Q1"]
    assert criteria["C_Q1"]["score_method"] == "evidence_sum"
    assert len(aspects) == 3
    maxima = [_criterion_max(c, spans) for c in aspects]
    assert sum(maxima) == Q1["points"]
    # Every outcome combination the judges could return stays within the cap.
    for outcome in itertools.product((False, True), repeat=len(aspects)):
        assert sum(m for m, present in zip(maxima, outcome) if present) <= Q1["points"]

    # The grade path names the analytic criteria apart; the single-line question keeps its id.
    labels = criterion_labels(list(criteria.values()))
    assert labels["C_Q2_1"] == "Q2 — Reason" and labels["C_Q2_2"] == "Q2 — Evidence"
    assert labels["C_Q1_aspect1"] == "Q1"


def test_tc_author_60_the_export_carries_the_criterion_names_back(tmp_path, capsys):
    data_dir, version = _build(tmp_path, capsys)
    out_spec = tmp_path / "export.toml"
    capsys.readouterr()
    code = cli.main(["package", "export", "--data-dir", str(data_dir),
                     "--package-version", version, "--spec", str(out_spec)])
    assert code == 0, capsys.readouterr()
    exported = tomllib.loads(out_spec.read_text(encoding="utf-8"))
    tags = {c["id"]: c.get("construct_tag") for c in exported["criterion"]}
    assert tags["C_Q2_1"] == "Reason" and tags["C_Q2_2"] == "Evidence"
