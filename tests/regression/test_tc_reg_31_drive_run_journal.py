"""TC-REG-31: an in-process drive journals its AI calls like `aeh run` and the console.

Traces: FR-PROV-44, FR-PROV-45, FR-CONSOLE-77. Source: the 2026-12-06 saved-folder re-grade,
where `drive_run` (the headless fresh-run path) made real model calls that appeared in no
journal: no cost, no per-call audit trail.

The console and `aeh run` install one sink process-wide. `drive_run` now installs one under
the store's data folder when none is in force, and never replaces an outer caller's.

Isolation: rung 0–1. A real store on a temp data folder; no model call.
"""

from __future__ import annotations

import pytest

from aeh.pipeline.background import _journal_for
from aeh.prov import install_call_journal, installed_call_journal
from aeh.store import open_store


@pytest.fixture
def store(tmp_path):
    opened = open_store(tmp_path)
    try:
        yield opened
    finally:
        opened.close()


def test_tc_reg_31_drive_run_installs_a_journal_under_the_data_folder(store) -> None:
    assert installed_call_journal() is None, "the fixture starts with a sink in force"
    with _journal_for(store):
        assert installed_call_journal() is not None, (
            "an in-process drive wrote no journal: its calls would report no cost and leave "
            "no per-call audit trail")
    assert installed_call_journal() is None, "the installed sink outlived the drive"


def test_tc_reg_31_drive_run_keeps_an_outer_callers_journal(store) -> None:
    outer = object()
    previous = install_call_journal(outer)
    try:
        with _journal_for(store):
            assert installed_call_journal() is outer, (
                "an in-process drive replaced the caller's journal with its own")
        assert installed_call_journal() is outer
    finally:
        install_call_journal(previous)
