"""`TC-CONSOLE-128` (issue #1085) — no consent filter on the AI-decisions read.

Daymark visual test plan §3.13, story T6. FR-CONSOLE-106: a `real` class's answers appear in
the read on equal terms with `synthetic` ones — the same fields and the same counts. The read
serves both cohorts of `clarity_world.seed_jev_final_world` over one ENG7 package version;
`scope=test` gathers both runs (same package version), so a consent filter would drop half the
rows and fail the counts.

**World (rung 3).** A real store; the shipped ENG7 package built through `build_package`; one
`synthetic` and one `real` cohort with the same students and cells; a real loopback console.
No provider is called by this read.

**Markers.** `integration` (the fast tier excludes it).
"""

from __future__ import annotations

import http.client
import json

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

from tests.support.clarity_world import CELL_KINDS, STUDENTS, seed_jev_final_world

pytestmark = pytest.mark.integration


def _get(port: int, path: str) -> dict:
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
def served(tmp_path, network_guard):
    from aeh.console import serve_console
    from aeh.store import open_store

    store = open_store(tmp_path / "data")
    world = seed_jev_final_world(store)
    network_guard.uninstall()
    try:
        server = serve_console(store=store, run_id=world.synthetic.run_id)
        host, port = server.socket.getsockname()[:2]
        try:
            yield port, world
        finally:
            server.terminate()
    finally:
        network_guard.install()
        store.close()


def test_tc_console_128_real_and_synthetic_answers_appear_on_equal_terms(served):
    port, world = served
    answer = _get(port, f"/api/v1/ai-decisions?run_id={world.synthetic.run_id}&scope=test")
    rows = answer["rows"]
    per_run = {run_id: [row for row in rows if row["run_id"] == run_id]
               for run_id in (world.synthetic.run_id, world.real.run_id)}

    expected_per_cohort = len(STUDENTS) * len(CELL_KINDS)
    assert {run_id: len(group) for run_id, group in per_run.items()} == {
        world.synthetic.run_id: expected_per_cohort,
        world.real.run_id: expected_per_cohort,
    }, "the real cohort's answers are missing from, or unequal in, the read"
    assert answer["scope_total"] == 2 * expected_per_cohort
    assert answer["total"] == 2 * expected_per_cohort

    synthetic_fields = set(per_run[world.synthetic.run_id][0])
    real_fields = set(per_run[world.real.run_id][0])
    assert real_fields == synthetic_fields, (
        "the real cohort's rows are served with a different shape")
    # Equal terms: every field a synthetic row carries is populated on a real row too, and
    # the real class's roster names and rubric labels are served, not blanked.
    for row in per_run[world.real.run_id]:
        assert row["full_name"], row
        assert row["criterion_label"], row
        assert row["question_label"], row
        assert row["confidence_band"] in (None, "high", "medium", "low"), row
