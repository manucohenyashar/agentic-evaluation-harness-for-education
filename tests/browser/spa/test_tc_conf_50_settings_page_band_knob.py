"""`TC-CONF-50` (issue #1085) — the served Settings page shows the low-band knob.

Daymark visual test plan §3.13, story T6. FR-CONF-42 / CT-CONF-28: Settings › Grading
thresholds shows *"Low confidence below: 60% (the default)"* — the teacher label, the resolved
percentage and its source in words, never the config key.

The read half and the band-change half are
`tests/integration/console/test_tc_conf_50_settings_band_knob.py`; this file drives the real
bundle against a real console so the rendered row is the one the teacher sees.

**Markers.** `browser` and `integration` (the fast tier excludes both).
"""

from __future__ import annotations

import re
from typing import Iterator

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

from tests.support import spa

pytestmark = [pytest.mark.browser, pytest.mark.integration]


@pytest.fixture(scope="module")
def origin(tmp_path_factory) -> Iterator[str]:
    from aeh.conf import effective_config
    from aeh.console import serve_console
    from aeh.store import open_store
    from tests.support.conf_builders import edge_cfg

    store = open_store(tmp_path_factory.mktemp("tc-conf-50") / "data")
    server = serve_console(store=store, cfg=effective_config(edge_cfg()))
    host, port = server.socket.getsockname()[:2]
    try:
        yield f"http://{host}:{port}"
    finally:
        server.terminate()
        store.close()


def test_tc_conf_50_settings_shows_the_knob_with_its_value_and_source(origin):
    with spa.spa_page(origin, viewport={"width": 1280, "height": 720}) as (page, _log):
        page.goto(f"{origin}/#/settings", wait_until="networkidle")
        assert "Settings" in spa.wait_for_screen(page)
        main = page.locator("main")
        # The rebuilt Settings screen groups the knob under Grading thresholds; the earlier
        # single-page Settings showed it directly. Open the tab when the screen has one.
        tab = main.get_by_role("tab", name=re.compile(r"Grading thresholds", re.IGNORECASE))
        if tab.count() > 0:
            tab.first.click()
            main.get_by_text("Low confidence below").first.wait_for(state="visible")
        row = main.locator(".settings-row").filter(has_text="Low confidence below")
        assert row.count() == 1, main.inner_text()[:1200]
        text = row.first.inner_text()
        assert "Low confidence below" in text
        assert "60%" in text
        assert "(the default)" in text
        assert "ui_confidence_low_below" not in main.inner_text(), (
            "the config key is internal; Settings shows the teacher label only")
