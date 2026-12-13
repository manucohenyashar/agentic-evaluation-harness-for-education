"""`TC-CONFORM-21` — the local smoke's report: exactly the FR's fields, κ and ordinal α beside
exact agreement, the consistency sentence, and the hardware-gate disclaimer.

Statistical-validity test plan r2 §3.22, story T22 (issue #915); the tool is `tools/
live_local_check.py`, the driver `aeh.conform.local_check` (S29, #892).

The case is the tool's report census, rung 1: the real `run_local_check` drives the whole
composition on `edge-local` over `TC-PROV-18`'s transport seam — a programmed, OpenAI-compatible
local server (`tests/support/local_smoke.py`). Nothing leaves the machine and no socket is
opened.

Rung 1 is a disclosure, not a substitute for the rung-4 case: TC-E2E-22 is the real local
server on the developer box. This case keeps the report's *shape* under the gate without
hardware, and proves the census rejects a report that drops the hardware-gate disclaimer.

The oracle has two halves that pull apart on purpose:

* every field FR-CONFORM-21 names is present, in the report's order, with the consistency
  sentence beside the band agreement and the smoke disclaimer last;
* a report missing the hardware-gate disclaimer **fails** the same census, so a green first
  half cannot be a census that checks nothing.
"""

from __future__ import annotations

import re

from aeh.conform.agreement import GRADER_CONSISTENCY_NOTE
from aeh.conform.local_check import SMOKE_DISCLAIMER
from tests.support import local_smoke

#: Every report heading FR-CONFORM-21 names, in the order `format_report` prints them. The
#: census is what a report missing one of them fails; "exactly" is checked as presence plus
#: order, not as a ban on the stage trace the same report carries.
REQUIRED_FIELDS: tuple[tuple[str, str], ...] = (
    ("served names", "Served names (one probe each, before the run):"),
    ("pages read", "Pages read by the local vision model:"),
    ("cells scored", "Cells scored per sheet:"),
    ("refusal rate", "Refusal rate:"),
    ("cited share", "Cited share:"),
    ("band agreement", "Band agreement with the recorded panel run (consistency between "
                       "graders, not accuracy):"),
    ("wall clock", "Wall clock:"),
    ("peak memory", "Peak memory:"),
)
DISCLAIMER_MARKER = "not the hardware acceptance gate"


def _census(report: str) -> list[str]:
    """The FR-CONFORM-21 fields the report is missing, plus the disclaimer. Empty means the
    report says everything the requirement names; the order is asserted separately where the
    report is the tool's own."""
    missing = [name for name, heading in REQUIRED_FIELDS if heading not in report]
    if DISCLAIMER_MARKER not in report:
        missing.append("hardware-gate disclaimer")
    if GRADER_CONSISTENCY_NOTE not in report:
        missing.append("consistency sentence")
    return missing


def test_tc_conform_21_has_exactly_the_frs_fields_beside_kappa_and_ordinal_alpha(
        tmp_path, monkeypatch) -> None:
    result, report, stub = local_smoke.run(
        tmp_path, monkeypatch, panel_bands=local_smoke.panel_bands())

    assert result.ok, report
    # Every `served_as` name was probed once, before the run, and accepted.
    names = [local_smoke.READER_SERVED, local_smoke.JUDGE_SERVED]
    assert [probe["served_as"] for probe in result.probes] == names
    assert all(probe["accepted"] for probe in result.probes), result.probes
    assert [probe["model"] for probe in stub.probes] == names
    for role, name in zip(("transcriber", "judge"), names):
        assert re.search(rf"^  {role} {re.escape(name)}: accepted - ", report, re.M), name
    # "Before the run": every probe request precedes the first page or judge request.
    probe_count = len(result.probes)
    assert [kind for kind, _model in stub.calls[:probe_count]] == ["probe"] * probe_count
    assert all(kind == "run" for kind, _model in stub.calls[probe_count:]), stub.calls
    assert len(stub.calls) > probe_count, "the run made no request after the probes"

    # The census: every field FR-CONFORM-21 names, the consistency sentence, the disclaimer.
    assert _census(report) == [], _census(report)
    positions = [report.index(heading) for _name, heading in REQUIRED_FIELDS]
    assert positions == sorted(positions), "a field is out of the report's order"
    assert "consistency between graders, not accuracy" in report
    assert report.rstrip().endswith(SMOKE_DISCLAIMER), report[-900:]
    assert DISCLAIMER_MARKER in SMOKE_DISCLAIMER

    # Pages: 4 of 4 read by the local vision model; the §8 rows are present and measured.
    assert "Pages read by the local vision model: 4 of 4 sheets" in report, report
    assert result.sheets["read"] == 4 and result.sheets["total"] == 4
    for name, _ref in local_smoke.roster_rows():
        assert re.search(rf"^  {re.escape(name)}: 4 of 4 lines scored$", report, re.M), name
    assert re.search(r"^Refusal rate: \d+ of \d+ judge replies refused \([\d.]+ %\)$",
                     report, re.M), report
    assert re.search(r"^Cited share: \d+ of \d+ surviving verdicts cited \([\d.]+ %\)$",
                     report, re.M), report
    assert "Wall clock: " in report and "Wall clock: n/a" not in report
    # A figure when the platform lets it be read, and the stated reason when it does not —
    # never a bare "n/a" line standing in for the measurement.
    if result.peak_memory_bytes is not None:
        assert re.search(r"^Peak memory: \d+ MiB \(", report, re.M), report
    else:
        assert f"Peak memory: {result.memory_note}" in report, report

    # Band agreement: exact *and* adjacent, with κ and ordinal α beside them, per banded line
    # (CT-CONFORM-18), each measured on four pairs — not a "n/a" line standing in for a figure.
    assert result.agreement["measured"] is True
    assert result.agreement["cells"] == 16, result.agreement
    for criterion in ("C_Q1_aspect1", "C_Q1_aspect2", "C_Q2", "C_Q3"):
        cell = result.agreement["per_criterion"][criterion]
        assert cell["pairs"] == 4, (criterion, cell)
        assert cell["kappa"] is not None and cell["ordinal_alpha"] is not None, (criterion, cell)
        line = re.search(
            rf"^  {criterion}: 4 pair\(s\), exact [\d.]+ %, adjacent [\d.]+ %, "
            rf"kappa -?\d\.\d{{3}}, ordinal alpha -?\d\.\d{{3}}$", report, re.M)
        assert line, f"{criterion}: {report}"
    assert "kappa n/a" not in report and "ordinal alpha n/a" not in report


def test_tc_conform_21_a_report_without_the_hardware_gate_disclaimer_fails_the_census(
        tmp_path, monkeypatch) -> None:
    """The negative half: the census is not satisfied by a report that merely ran.

    The report is a real one, otherwise complete, so the disclaimer's absence is the *only*
    thing the census can be reporting: a hand-built half-empty result would fail the census
    for its missing fields too, and prove only that *some* check exists. Each field's own
    check is then discriminated the same way — drop its heading, and the census names it.
    """
    _result, report, _stub = local_smoke.run(
        tmp_path, monkeypatch, panel_bands=local_smoke.panel_bands())
    assert _census(report) == [], _census(report)

    damaged = report.replace(SMOKE_DISCLAIMER, "", 1)
    assert DISCLAIMER_MARKER not in damaged
    assert _census(damaged) == ["hardware-gate disclaimer"], _census(damaged)

    for name, heading in REQUIRED_FIELDS:
        assert _census(report.replace(heading, "", 1)) == [name], name
