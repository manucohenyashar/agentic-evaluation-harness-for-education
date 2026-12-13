"""`TC-E2E-22` — the local smoke on the developer box, and the capture it leaves behind.

Statistical-validity test plan r2 §3.22, story T22 (issue #915). `tools/live_local_check.py`
drives ENG7's four sheets end to end on `edge-local` against a real local OpenAI-compatible
server (`LOCAL_INFERENCE_BASE_URL`), with the decision engine off, and `record=True` writes
what the server said to `fixtures/F-LOCAL/` for the air-gapped journey (TC-PIPE-44).

Two arms, and the difference between them is stated rather than hidden:

* **rung 4, `live`, selected with `-k local`, and the only arm in this file:** the real
  server. It **skips** without `LOCAL_INFERENCE_BASE_URL` (the plan's own rule), so a machine
  with no model server — this repository's CI and every developer without one installed —
  does not report a live pass it never made. It asserts every `served_as` probe accepted, 4 of
  4 sheets read, the §8 rows with E7-001 at 4/4, the consistency sentence and the
  hardware-gate disclaimer, the wall clock recorded (gated at 30 minutes from the second
  capture, reported on the first), and that `record=True` writes `capture.json`, the config and
  the recordings.
* **rung 1, the capture's default target:** `tests/unit/conform/test_tc_e2e_22_capture_default.py`
  drives the same tool over the stand-in world and asserts that `record=True` with no
  `--record-dir` targets `fixtures/F-LOCAL/`. It is unit-level and in the fast tier, so the
  capture mechanism stays gated without hardware.

**The committed capture is not in this branch.** `fixtures/F-LOCAL/` is written by
`python tools/live_local_check.py --record` on a machine with a model server; none exists on
the branch that wrote these tests, which is why issue #915 was parked. The live arm is the
operator's path to it; until it runs, TC-PIPE-44 (T23) stays blocked on the recordings.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from aeh.conform.agreement import GRADER_CONSISTENCY_NOTE
from aeh.conform.local_check import SMOKE_DISCLAIMER
from tests.support import local_smoke

REPO = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = REPO / "docs" / "live-tests" / "config" / "live-test.edge-local.toml"
#: A recorded panel run's bands, when one exists: student (full name or ref) -> {line: band}.
PANEL_BANDS_ENV = "HARNESS_LOCAL_CHECK_PANEL_BANDS"
WALL_CLOCK_CEILING_S = 30 * 60


def _configured_served_names() -> list[str]:
    """The distinct `served_as` names the shipped config names — what the probes must cover."""
    import tomllib

    section = tomllib.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))["profiles"]["edge-local"]
    blocks = [section["transcriber"], *section.get("panel", ())]
    return [str(block["served_as"]) for block in blocks]


def _panel_bands() -> dict | None:
    path = os.environ.get(PANEL_BANDS_ENV, "").strip()
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.mark.live
@pytest.mark.slow
@pytest.mark.integration
def test_tc_e2e_22_the_local_smoke_grades_the_four_sheets_and_captures(
        tmp_path, monkeypatch) -> None:
    """TC-E2E-22 — the smoke against the developer box's server, and the capture it writes."""
    base_url = os.environ.get("LOCAL_INFERENCE_BASE_URL", "").strip()
    if not base_url:
        pytest.skip(
            "TC-E2E-22 is the developer-box local smoke: it needs a real OpenAI-compatible "
            "server. Set LOCAL_INFERENCE_BASE_URL and fill in the model blocks of "
            "docs/live-tests/config/live-test.edge-local.toml. The report's offline census "
            "runs as TC-CONFORM-21; the capture folder's default is checked below.")

    from aeh.conform.local_check import F_LOCAL_DIR, LocalCheckRefused, format_report, run_local_check

    local_smoke.environment(monkeypatch)
    # The plan reports the wall clock on the first capture and gates it from the second:
    # an existing committed capture is what makes this a later run.
    first_capture = not (Path(F_LOCAL_DIR) / "capture.json").exists()
    record_dir = tmp_path / "F-LOCAL"
    try:
        result = run_local_check(
            data_dir=tmp_path / "check", config_path=DEFAULT_CONFIG, base_url=base_url,
            record=True, record_dir=record_dir, panel_bands=_panel_bands())
    except LocalCheckRefused as refusal:
        pytest.fail(f"the local smoke refused before sending anything: {refusal}")
    report = format_report(result)

    assert result.ok, report
    # Every served_as name probed once, before the run, and accepted.
    served = _configured_served_names()
    assert [probe["served_as"] for probe in result.probes] == list(dict.fromkeys(served))
    assert all(probe["accepted"] for probe in result.probes), result.probes
    # 4 of 4 sheets read by the local vision model.
    assert result.sheets["read"] == result.sheets["total"] == 4, result.sheets
    assert "Pages read by the local vision model: 4 of 4 sheets" in report, report

    # The §8 rows: refusal rate and cited share printed (never gated on a small model), and
    # E7-001 — the strong paper — scored on all four of its lines.
    assert re.search(r"^Refusal rate: \d+ of \d+ judge replies refused \([\d.]+ %\)$",
                     report, re.M), report
    assert re.search(r"^Cited share: \d+ of \d+ surviving verdicts cited \([\d.]+ %\)$",
                     report, re.M), report
    strong = result.figures.cells_per_sheet[local_smoke.roster_name("E7-001")]
    assert (strong["scored"], strong["lines"]) == (4, 4), strong
    assert re.search(rf"^  {re.escape(local_smoke.roster_name('E7-001'))}: 4 of 4 lines scored$",
                     report, re.M), report

    # The band agreement is printed as consistency between graders, never as accuracy; the
    # figures are measured when a recorded panel run's bands were supplied, and the report
    # says so when none were.
    assert ("Band agreement with the recorded panel run (consistency between graders, not "
            "accuracy):") in report
    assert GRADER_CONSISTENCY_NOTE in report
    if _panel_bands() is None:
        assert result.agreement["measured"] is False
        assert "not measured: no recorded panel run's bands were given" in report
    else:
        assert result.agreement["measured"] is True
        assert result.agreement["cells"] > 0, result.agreement

    # Wall clock recorded always; the 30-minute ceiling is gated from the second capture on.
    assert result.wall_clock_s is not None and result.wall_clock_s > 0
    assert "Wall clock: n/a" not in report
    if not first_capture:
        assert result.wall_clock_s <= WALL_CLOCK_CEILING_S, (
            f"the local smoke took {result.wall_clock_s} s, past NFR-PROV-12's 30 minutes")

    # The report says what it is: a smoke of the wire path, not HLD §8.5's hardware gate.
    assert report.rstrip().endswith(SMOKE_DISCLAIMER), report[-900:]
    assert "not the hardware acceptance gate" in report and "HLD section 8.5" in report

    # `record=True` writes the capture: `capture.json`, the configuration it ran under, and
    # the recordings the air-gapped journey replays. Written to a temp folder here so a live
    # run is repeatable; the operator's `--record` writes the committed `fixtures/F-LOCAL/`.
    assert result.recorded["dir"] == str(record_dir), result.recorded
    capture = json.loads((record_dir / "capture.json").read_text(encoding="utf-8"))
    assert capture["tool"] == "tools/live_local_check.py"
    assert capture["profile"] == "edge-local"
    assert capture["decision_engine"] == "off"
    assert capture["run_status"] == "complete"
    assert capture["wall_clock_s"] == result.wall_clock_s
    assert (record_dir / "edge-local.toml").exists()
    recordings = list((record_dir / "recordings").glob("*.json"))
    assert recordings and capture["recordings"] == result.recorded["recordings"] == len(recordings)

