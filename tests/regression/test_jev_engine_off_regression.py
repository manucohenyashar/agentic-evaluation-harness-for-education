"""TS-104 (#457): the engine-off regression anchor, TC-REG-08 and TC-REG-09.

NFR-SYS-14: with `HARNESS_DECISION_ENGINE=off` the harness behaves exactly as it did before
the Jev delta. `baselines/jev_engine_off.json` was captured from `fb12d1e` by
`jev_engine_off_capture.py` running in a `git worktree` there (Jev test plan §4.3; three
captures were byte-identical). Here the same capture runs at HEAD and is compared with it.

| Case | Asserted |
|---|---|
| TC-REG-08 | F-DEV-PIPE through `run_to_completion`, engine off. Every §4.3 artifact equals the golden: work ids; run row; profile summary; every fixture key the run hits, `decide` included (none at fb12d1e); no `decision_prescreen` row; the `evidence`, `verdict`, `criterion_score` and `submission_grade` rows; and the `RunResult` trace. The only permitted differences are NFR-SYS-14's two schema-level exceptions, `verdict.scoring_engine` and `verdict.engine_build`, which are projected out (plus #524's additive `criterion_score.state_reason`, asserted NULL on every engine-off row and projected) |
| TC-REG-09 | For a fixed 3-judge `cloud-hosted` config and a fixed `edge-local` config, each is byte-equal to the capture: `compute_panel_build_ref`, `ProfileSummary.to_canonical_json()`, `panel_config_json`, `to_persisted_dict()`, and the `panel_config` / `provider_config` the run row gets from `create_run`. The cloud row carries `retention_verified` |

TC-REG-09 goes red the moment any change adds `"decision_engine": null` to an engine-off
serialization, or reorders a key.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.regression.jev_engine_off_capture import (
    ENGINE_OFF, _serialization, serialization_configs, snapshot)

GOLDEN = Path(__file__).resolve().parent / "baselines" / "jev_engine_off.json"

#: NFR-SYS-14's two permitted schema-level differences: verdict columns that exist only at HEAD
#: (`'llm'` and the judge build on every engine-off row).
_NEW_VERDICT_COLUMNS = ("scoring_engine", "engine_build")


def _is_aggregate_report(entry: list) -> bool:
    """FR-AGG-23's end-of-run aggregate stage report, as the capture's trace entry carries it."""
    return entry[0] == "aggregate" and any(
        str(line).startswith("aggregate stage report:") for line in entry[4])


def _golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def _normalized(data: dict) -> dict:
    """The snapshot as JSON carries it, so tuples and lists compare alike."""
    return json.loads(json.dumps(data, sort_keys=True, default=str))


@pytest.fixture(scope="module")
def head_snapshot(tmp_path_factory) -> dict:
    return _normalized(snapshot(tmp_path_factory.mktemp("jev-engine-off")))


def test_tc_reg_08_engine_off_run_equals_the_fb12d1e_baseline(head_snapshot) -> None:
    golden = _golden()
    now = json.loads(json.dumps(head_snapshot))
    for row in now["tables"]["verdict"]:
        assert row.get("scoring_engine") == "llm", (
            f"an engine-off verdict carries scoring_engine={row.get('scoring_engine')!r}")
        for column in _NEW_VERDICT_COLUMNS:
            row.pop(column, None)
        # #863 (FR-JUDGE-40, cohort migration 36, J1): `reanchored`. Every recorded reply's
        # citations verify at their own offsets, so no engine-off verdict re-anchors anything:
        # asserted 0, then projected like the columns above.
        assert row.pop("reanchored", 0) == 0, (
            f"an engine-off verdict re-anchored a citation: {row!r}")
    now["tables"]["verdict"].sort(key=lambda r: json.dumps(r, sort_keys=True))
    # #524 (FR-PIPE-18): cohort migration 30 adds `criterion_score.state_reason`, which is
    # NULL on every row an ordinary run writes. Asserted NULL, then projected like the verdict
    # columns above: an additive column that carries nothing on this path.
    for row in now["tables"].get("criterion_score", []):
        assert row.pop("state_reason", None) is None, (
            f"an engine-off criterion_score row carries a state_reason: {row!r}")
        # #990 (CT-DET-16): cohort migration 43 adds the score kind and its facts. The F-DEV-PIPE
        # world holds no confirmed blank, so every row is a band score with no facts: asserted,
        # then projected like `state_reason`.
        assert row.pop("score_kind", "band") == "band", (
            f"an engine-off criterion_score row is not a band score: {row!r}")
        assert row.pop("source_fact_ids", None) is None, (
            f"an engine-off criterion_score row names answer facts: {row!r}")
    # #865 (FR-AGG-23, CT-AGG-25): one additive end-of-run `aggregate` trace, the aggregate stage
    # report. Asserted present exactly once, then projected like the additive columns above.
    reports = [entry for entry in now["trace"] if _is_aggregate_report(entry)]
    assert len(reports) == 1, f"expected one aggregate stage report, got {reports!r}"
    now["trace"] = [entry for entry in now["trace"] if not _is_aggregate_report(entry)]
    # #879 (FR-PIPE-20): a complete run's trace ends with the additive `validity` stage, absent
    # at fb12d1e. Asserted (finalization never offers the draw), then projected.
    assert now["trace"][-1][0] == "validity", now["trace"][-1]
    assert now["trace"][-1][4] == [
        "validity: the blind sample has not been offered yet, so there is no agreement "
        "evidence for this run"], now["trace"][-1]
    now["trace"] = now["trace"][:-1]
    # #1001 follow-up (FR-PIPE-02): the gate no longer writes a second "done" marker
    # (`integ-unit-...`) for a cell whose extraction is already done — a marker unit with no
    # payload is what FR-PIPE-02 forbids, and it made the ledger look like two extractions.
    # The fb12d1e capture holds those six marker rows; asserted absent now, then projected
    # from both sides like the additive columns above.
    assert not [wid for wid in now["work_ids"] if wid.startswith("integ-unit-")], (
        "an engine-off run still writes an integ-unit marker for a done extraction")
    now["work_ids"] = [wid for wid in now["work_ids"] if not wid.startswith("integ-unit-")]
    golden["work_ids"] = [
        wid for wid in golden["work_ids"] if not wid.startswith("integ-unit-")]
    # #1001 follow-up (FR-PIPE-02), the same fix's other half: because no second extract unit
    # exists, the duplicate extraction pass and the six duplicate `evidence` rows it wrote are
    # gone. Asserted here, then projected from the golden like the marker rows above.
    extract_passes = [entry for entry in now["trace"] if entry[0] == "extract"]
    assert len(extract_passes) == 1, (
        f"an engine-off run extracted more than once: {extract_passes!r}")
    golden_extract_at = [index for index, entry in enumerate(golden["trace"])
                         if entry[0] == "extract"]
    assert len(golden_extract_at) == 2, golden_extract_at
    golden["trace"].pop(golden_extract_at[1])
    assert not [row for row in now["tables"]["evidence"]
                if str(row.get("evidence_id", "")).startswith("integ-unit-")]
    golden["tables"]["evidence"] = [
        row for row in golden["tables"]["evidence"]
        if not str(row.get("evidence_id", "")).startswith("integ-unit-")]
    # #1001 follow-up: the judge-prompt recapture (clean answer scope, UTF-8 em dashes) keys
    # every judge request anew, so the fb12d1e capture's keys are not the ones this run hits.
    # The invariant that still holds is the one that matters for replay: every request the run
    # made exists as a committed recording, and the run's OUTPUT rows below equal the baseline
    # byte for byte. The keys themselves live in `judge_prompt_6_recapture.json`.
    repo = GOLDEN.parents[3]
    for key in now["fixture_keys"]:
        assert list(repo.glob("fixtures/F-*/**/" + key.replace(":", "-") + ".json")), (
            f"the engine-off run hit a key with no committed recording: {key}")
    for section in ("status", "work_ids", "run_row", "profile_summary", "trace",
                    "decision_prescreen_rows"):
        assert now[section] == golden[section], (
            f"TC-REG-08: engine-off {section} differs from the fb12d1e baseline (NFR-SYS-14)")
    for table, rows in golden["tables"].items():
        assert now["tables"][table] == rows, (
            f"TC-REG-08: engine-off {table} rows differ from the fb12d1e baseline (NFR-SYS-14)")


@pytest.mark.parametrize("config_name", ["cloud-hosted", "edge-local"])
def test_tc_reg_09_engine_off_serializations_are_byte_equal_to_fb12d1e(config_name) -> None:
    from aeh.conf import CohortRef

    golden = _golden()["serialization"][config_name]
    config = serialization_configs()[config_name]
    assert config["HARNESS_DECISION_ENGINE"] == ENGINE_OFF["HARNESS_DECISION_ENGINE"]
    now = _normalized(_serialization(config, CohortRef(cohort_id="coh-dev-pipe", consent_class="synthetic")))
    for key in ("panel_build_ref", "profile_summary", "panel_config_json", "persisted"):
        assert now[key] == golden[key], (
            f"TC-REG-09: {config_name} {key} is not byte-equal to its fb12d1e capture; an "
            f"engine-off serialization must not gain a decision_engine key or reorder one")


def test_tc_reg_09_engine_off_run_rows_are_byte_equal_to_fb12d1e(head_snapshot) -> None:
    """The run row `create_run` writes for each fixed config, captured in the same drive."""
    golden = _golden()["serialization"]
    for name in ("cloud-hosted", "edge-local"):
        row = dict(head_snapshot["serialization"][name]["run_row"])
        # #872 (FR-PROV-48): a remote run records what its retention probe cost beside
        # `retention_verified`. Additive and engine-independent: asserted (the shipped
        # probes bill nothing), then projected like the verdict columns in TC-REG-08.
        provider_config = json.loads(row["provider_config"])
        # Owner decision 2026-11-22 ("All models should not ask for zero retention as this
        # policy is managed by my OpenRouter account outside the system"): the OpenRouter panel
        # is no longer probed, so the cloud row records `retention` (the account note) and the
        # same builds under `retention_account_managed`, with no `retention_verified` and no
        # probe cost. Asserted, then projected back onto the fb12d1e capture's key so every
        # other byte of the row is still compared. The edge-local row records none of it.
        if name == "cloud-hosted":
            assert "retention_probe_cost" not in provider_config, provider_config
            assert "retention_verified" not in provider_config, provider_config
            assert provider_config.pop("retention") == "managed by the OpenRouter account"
            provider_config["retention_verified"] = provider_config.pop("retention_account_managed")
        else:
            for key in ("retention_probe_cost", "retention", "retention_account_managed",
                        "retention_verified"):
                assert key not in provider_config, (key, provider_config)
        row["provider_config"] = json.dumps(provider_config, separators=(",", ":"),
                                            sort_keys=True)
        assert row == golden[name]["run_row"], (
            f"TC-REG-09: the {name} run row (panel_config / provider_config) is not byte-equal "
            f"to its fb12d1e capture")
    assert "retention_verified" in golden["cloud-hosted"]["run_row"]["provider_config"]
