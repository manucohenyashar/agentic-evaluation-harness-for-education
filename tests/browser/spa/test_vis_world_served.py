"""The VIS world served (`tests/support/visual_world.py`, story T1 / #1080): the teacher's
accept and change go through the console's real `review action`.

Green today. It sits in the browser tier because it needs a loopback socket, and
`tests/conftest.py` stands the socket guard down only for `browser` and `live`. Its oracle is
the console's own reads, not a page. Both cells leave the review queue, and the changed cell
holds the teacher's level and moves Ines's total to the hand constant.
"""

from __future__ import annotations

import pytest

from tests.support import visual_world as vw
from tests.support.console_redesign_world import _get_json

pytestmark = [pytest.mark.browser, pytest.mark.integration]


def test_vis_world_teacher_actions_land_through_the_console(tmp_path):
    with vw.serve_vis_world(tmp_path) as served:
        port, world = served["port"], served["world"]
        queue = _get_json(port, "/api/v1/review-queue")["shown"]
        queued = {(item["full_name"], item["criterion_id"]) for item in queue}
        for key in vw.TEACHER_ACTIONS:
            assert key not in queued, f"{key} is still queued after the teacher's action"
        detail = _get_json(port, f"/api/v1/results/student-detail?run_id={world.run_new}"
                                 f"&submission_id={world.submissions[vw.INES]}")
        changed = next(c for c in detail["criteria"] if c["criterion_id"] == "C_Q1_aspect2")
        assert changed["criterion_band"] == vw.TEACHER_ACTIONS[(vw.INES, "C_Q1_aspect2")][1]
        assert int(detail["total_points"]) == vw.EXPECTED_TOTALS[vw.INES]
        amara = _get_json(port, f"/api/v1/results/student-detail?run_id={world.run_new}"
                                f"&submission_id={world.submissions[vw.AMARA]}")
        assert int(amara["total_points"]) == vw.EXPECTED_TOTALS[vw.AMARA]
