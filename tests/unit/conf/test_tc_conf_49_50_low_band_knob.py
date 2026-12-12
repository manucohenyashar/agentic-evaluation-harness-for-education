"""`TC-CONF-49` and `TC-CONF-50` (issue #1085) — the low-confidence band knob.

Daymark visual test plan §3.13, story T6. FR-CONF-42 / CT-CONF-28: the value in force is
environment > config file > M-AGG's default (0.60); it must satisfy 0 < v < the lowest
auto-accept threshold, and an out-of-range value is refused naming the field and the range,
never clamped. Settings reports the resolved value with its source in teacher words.

The configuration is composed the way every entry point composes it — `effective_config(file,
environ)` — and read through `resolve_ui_confidence_low_below` and the console's own `config`
read (`console.config_read`). The band itself is M-AGG's `confidence_band`, never a second
implementation in the console (TC-CONF-50's "changes the band of a cell at 0.58").

**Isolation: rung 0** (pure resolution) and **rung 1** for the Settings read (the console's read
function, no server). The served page and the read-after-change are the integration/browser
halves, `tests/integration/console/test_tc_conf_50_settings_band_knob.py` and
`tests/browser/spa/test_tc_conf_50_settings_band_knob.py`.

Markers. None (fast tier).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from aeh.agg import confidence_band
from aeh.conf import (
    ConfigurationError,
    effective_config,
    resolve_ui_confidence_low_below,
)
from aeh.console.config_read import config_read
from tests.support.conf_builders import edge_cfg

KEY = "ui_confidence_low_below"
ENV = "HARNESS_UI_CONFIDENCE_LOW_BELOW"


@pytest.fixture(autouse=True)
def _no_ambient_knob(monkeypatch):
    """The precedence case is only meaningful without the caller's shell in the middle."""
    monkeypatch.delenv(ENV, raising=False)


def _resolved(file_cfg: dict, environ: dict):
    return resolve_ui_confidence_low_below(effective_config(file_cfg, environ))


def test_tc_conf_49_environment_beats_file_beats_default():
    assert _resolved({KEY: 0.55}, {ENV: "0.5"}).value == 0.5
    assert _resolved({KEY: 0.55}, {ENV: "0.5"}).source == "environment"
    assert _resolved({KEY: 0.55}, {}).value == 0.55
    assert _resolved({KEY: 0.55}, {}).source == "config file"
    assert _resolved({}, {}).value == 0.60
    assert _resolved({}, {}).source == "default"


@pytest.mark.parametrize("bad", [0, 0.80, "abc"])
@pytest.mark.parametrize("via", ["environment", "config file"])
def test_tc_conf_49_out_of_range_is_refused_naming_field_and_range(bad, via):
    """0, 0.80 and "abc" are refused — the field that supplied them and the range named."""
    if via == "environment":
        file_cfg, environ, named = {}, {ENV: str(bad)}, ENV
    else:
        file_cfg, environ, named = {KEY: bad}, {}, KEY
    with pytest.raises(ConfigurationError) as refused:
        _resolved(file_cfg, environ)
    message = str(refused.value)
    assert named in message, f"the refusal does not name {named}: {message!r}"
    assert "greater than 0" in message, f"the refusal does not name the floor: {message!r}"
    assert "lowest auto-accept threshold" in message, (
        f"the refusal does not name the ceiling: {message!r}")


def test_tc_conf_50_settings_reports_the_value_and_its_source(monkeypatch):
    rows = {row["field"]: row for row in config_read(
        None, SimpleNamespace(run_config=None, file_config=edge_cfg(**{KEY: 0.55})), None,
    )["settings"]}
    assert rows[KEY]["label"] == "Low confidence below"
    assert rows[KEY]["value"] == "55% (from the config file)"
    assert rows[KEY]["editable"] is False

    monkeypatch.setenv(ENV, "0.5")
    rows = {row["field"]: row for row in config_read(
        None, SimpleNamespace(run_config=None, file_config=edge_cfg(**{KEY: 0.55})), None,
    )["settings"]}
    assert rows[KEY]["value"] == "50% (from the environment)"


def test_tc_conf_50_the_knob_moves_a_cell_at_58_on_the_next_read():
    """The band a read serves is `confidence_band` with the *resolved* knob: the cell at 0.58
    is `low` under the default 0.60 and `medium` once the knob is 0.5, with no change to the
    stored confidence. This is the same composition `_band_context` performs on every read."""
    assert _resolved({}, {}).value == 0.60
    assert confidence_band(0.58, low_below=_resolved({}, {}).value) == "low"
    assert confidence_band(0.58, low_below=_resolved({}, {ENV: "0.5"}).value) == "medium"
