"""TC-STORE-35 (a defect found while clearing the TC-UI-42 red): two stores opening the same new
cohort file at once.

| Case | Claim |
|---|---|
| TC-STORE-35 (FR-STORE-02, NFR-STORE-04) | The second store reads the file's schema version before the first has migrated it, then takes the write lock after the first has finished. It skips what already landed: no error, every version recorded once, and it reports none of them as its own. Before the fix it re-ran the first migration and the open failed with `UNIQUE constraint failed: schema_version.version`, which the console showed as a 500 |
"""

from __future__ import annotations

import pytest

import aeh.agg, aeh.det, aeh.extract, aeh.grade, aeh.ingest, aeh.integ  # noqa: E401, F401
import aeh.judge, aeh.orch, aeh.pkg, aeh.review, aeh.synth  # noqa: E401, F401
from aeh.store import Tier, connection, current_schema_version, open_store

pytestmark = [pytest.mark.integration]


def test_tc_store_35_a_second_open_racing_the_first_skips_what_landed(tmp_path, monkeypatch):
    real = connection._applied_versions
    raced: list[str] = []

    def stale_once(handle, retries):
        """The second opener's first read, overtaken by a complete open of the same file."""
        seen = real(handle, retries)
        if not raced and not seen:
            raced.append("overtaken")
            first = open_store(tmp_path)
            first.cohort("c-race").query("SELECT COUNT(*) AS n FROM submission")
            first.close()
        return seen

    second = open_store(tmp_path)
    monkeypatch.setattr(connection, "_applied_versions", stale_once)
    try:
        handle = second.cohort("c-race")
        versions = [row["version"] for row in handle.query(
            "SELECT version FROM schema_version ORDER BY version")]
    finally:
        second.close()

    assert raced, "the precondition failed: the second open was never overtaken"
    assert versions == sorted(set(versions)), versions
    assert versions[-1] == current_schema_version(Tier.COHORT), versions
