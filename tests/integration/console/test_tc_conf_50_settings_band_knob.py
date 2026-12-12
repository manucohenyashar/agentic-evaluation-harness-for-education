"""`TC-CONF-50` (issue #1085) — Settings reports the low-band knob, and a read follows it.

Daymark visual test plan §3.13, story T6. FR-CONF-42 / CT-CONF-28. The visual-world Amara case
holds a cell at confidence 0.58 (`visual_world.AMARA_CASE`, `CONFIDENCE_BEFORE_REVIEW`), which
is `low` under the default 0.60 and `medium` once `HARNESS_UI_CONFIDENCE_LOW_BELOW=0.5`.

| Case | What is asserted |
|---|---|
| TC-CONF-50 (read) | `GET /api/v1/config` carries `ui_confidence_low_below` at `60% (the default)`; its label is teacher words and contains no key |
| TC-CONF-50 (follows the knob) | Amara's C_Q3 cell reads `confidence_band: low` before the knob moves and `medium` on the next read after it, with `confidence` still 0.58 |

The served Settings *page* half is the browser file
`tests/browser/spa/test_tc_conf_50_settings_page_band_knob.py`.

**Markers.** `integration` (the fast tier excludes it).
"""

from __future__ import annotations

import http.client
import json
from typing import Any

import pytest

# The full migration chain before the first store open (CLAUDE.md).
import aeh.agg  # noqa: F401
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

from tests.support import visual_world as vw

pytestmark = pytest.mark.integration

KEY = "ui_confidence_low_below"
ENV = "HARNESS_UI_CONFIDENCE_LOW_BELOW"


def _get(port: int, path: str) -> dict[str, Any]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        payload = response.read()
        assert response.status == 200, f"{path}: {response.status} {payload[:400]!r}"
        return json.loads(payload)
    finally:
        connection.close()


@pytest.fixture
def served(tmp_path, monkeypatch, network_guard):
    """The VIS world on a loopback console. The guard stands down for the console's own
    loopback socket, exactly as the other served-console integration tests do; the world's
    provider seam is recorded, so no egress is possible."""
    monkeypatch.delenv(ENV, raising=False)
    network_guard.uninstall()
    try:
        with vw.serve_vis_world(tmp_path) as world:
            yield world
    finally:
        network_guard.install()


def _amara_cell(port: int, world: Any) -> dict[str, Any]:
    detail = _get(port, f"/api/v1/results/student-detail?run_id={world.run_new}"
                        f"&submission_id={world.submissions[vw.AMARA]}")
    return next(row for row in detail["criteria"] if row["criterion_id"] == "C_Q3")


def test_tc_conf_50_the_config_read_reports_the_knob_and_its_source(tmp_path, network_guard):
    """The served config read, over a resolvable profile. The row is the same one Settings
    renders; its source words are the knob's own (`CT-CONF-28`)."""
    from aeh.conf import effective_config
    from aeh.console import serve_console
    from aeh.store import open_store
    from tests.support.conf_builders import edge_cfg

    store = open_store(tmp_path / "config-data")
    network_guard.uninstall()
    try:
        server = serve_console(store=store, cfg=effective_config(edge_cfg()))
        port = server.socket.getsockname()[1]
        try:
            config = _get(port, "/api/v1/config")
        finally:
            server.terminate()
    finally:
        network_guard.install()
        store.close()
    (row,) = [entry for entry in config["settings"] if entry["field"] == KEY]
    assert row["label"] == "Low confidence below"
    assert row["value"] == "60% (the default)", row
    assert KEY not in row["label"]
    assert row["editable"] is False


def test_tc_conf_50_a_cell_at_58_follows_the_knob_on_the_next_read(served, monkeypatch):
    port, world = served["port"], served["world"]
    before = _amara_cell(port, world)
    assert before["confidence"] == pytest.approx(0.58)
    assert before["confidence_band"] == "low"

    monkeypatch.setenv(ENV, "0.5")
    after = _amara_cell(port, world)
    assert after["confidence"] == pytest.approx(0.58), (
        "the display knob changes the band, never the stored confidence")
    assert after["confidence_band"] == "medium"
