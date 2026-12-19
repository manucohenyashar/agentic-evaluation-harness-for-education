"""`TC-CONSOLE-133` (FR-CONSOLE-52, CT-CONSOLE-37; P1) — what a failed background job says.

Defect regression (back-to-green). A draft job whose settings could not be used told the teacher
it "hit an internal error" and to read the server log, and nothing was ever written there."""

from __future__ import annotations

import logging

from aeh.conf.errors import ConfigurationError, UnresolvedModelRefError
from aeh.console.jobs import job_failure_detail

SETTINGS = "The job’s settings could not be used."


def _raised(error: BaseException) -> BaseException:
    try:
        raise error
    except BaseException as caught:  # noqa: BLE001 - the traceback is the fixture
        return caught


def test_tc_console_133_every_settings_refusal_is_named_as_one():
    for error in (ConfigurationError("no panel"), UnresolvedModelRefError("edge weights")):
        assert job_failure_detail(_raised(error), "fallback") == SETTINGS, type(error)


def test_tc_console_133_the_log_says_what_failed_and_where_and_never_the_message(caplog):
    with caplog.at_level(logging.ERROR, logger="aeh.console"):
        detail = job_failure_detail(_raised(RuntimeError("Ada wrote: the crate slid")),
                                    "The draft job hit an internal error.")
    assert detail == "The draft job hit an internal error."
    assert "RuntimeError" in caplog.text and "_raised" in caplog.text, caplog.text
    assert "Ada wrote" not in caplog.text and "Ada wrote" not in detail
