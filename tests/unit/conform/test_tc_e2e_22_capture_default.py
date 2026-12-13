"""`TC-E2E-22` — `record=True` writes `fixtures/F-LOCAL/` by default.

Statistical-validity test plan r2 §3.22, story T22 (issue #915). The live smoke itself (rung 4,
`@pytest.mark.live`) is `tests/integration/conform/test_tc_e2e_22_local_smoke_capture.py` and
skips without `LOCAL_INFERENCE_BASE_URL`.

This is the capture half that does not need a model server: rung 1 over the stand-in world,
asserting that `run_local_check(record=True)` with no `--record-dir` targets the shipped
`fixtures/F-LOCAL/` constant and writes `capture.json`, the configuration it ran under, and the
recordings. The constant is redirected to a temp folder, so the committed tree is never touched
— the recording-honesty rule says a capture is captured, never hand-written, and this case
checks the mechanism only.
"""

from __future__ import annotations

import json
from pathlib import Path

from tests.support import local_smoke

REPO = Path(__file__).resolve().parents[3]


def test_tc_e2e_22_record_dash_writes_fixtures_flocal_by_default(tmp_path, monkeypatch) -> None:
    import aeh.conform.local_check as local_check

    # The shipped default, read before redirecting it: `fixtures/F-LOCAL/`.
    shipped = Path(local_check.F_LOCAL_DIR)
    assert shipped.name == "F-LOCAL" and shipped.parent == REPO / "fixtures"
    destination = tmp_path / "F-LOCAL"
    monkeypatch.setattr(local_check, "F_LOCAL_DIR", destination)

    result, report, _stub = local_smoke.run(tmp_path, monkeypatch, record=True, record_dir=None)

    assert result.ok, report
    assert result.recorded["dir"] == str(destination)
    assert result.recorded["recordings"] > 0
    capture = json.loads((destination / "capture.json").read_text(encoding="utf-8"))
    assert capture["tool"] == "tools/live_local_check.py"
    assert capture["profile"] == "edge-local"
    assert capture["decision_engine"] == "off"
    assert capture["run_status"] == "complete"
    assert capture["recordings"] == result.recorded["recordings"]
    assert (destination / "edge-local.toml").exists()
    recordings = sorted((destination / "recordings").glob("*.json"))
    assert len(recordings) == result.recorded["recordings"]
    assert "Recordings:" in report and str(destination) in report

    # OQ-6: every recording names the build that answered it, so the capture a later run
    # replays says which weights produced it — and the judge leg is in there, not just the
    # page reads.
    roles: set[str] = set()
    for path in recordings:
        model_ref = json.loads(path.read_text(encoding="utf-8"))["request"]["model_ref"]
        assert model_ref["build_id"] and "@sha256:" in model_ref["build_id"], path
        assert model_ref["quantization"] and model_ref["provider"] == "local", path
        roles.add(model_ref["role"])
    assert {"transcriber", "judge"} <= roles, roles
