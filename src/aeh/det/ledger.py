"""Small reads of the run ledger and the package that the evaluator's parts share."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .constants import BAND_INCORRECT, REASON_BLANK_UNCONFIRMED, STATE_FINAL
from .errors import DeterministicError
from .nonresponse import SCORE_KIND_BAND, SCORE_KIND_CONFIRMED_BLANK


def _declared_mode(criterion: Any) -> str:
    """The evaluation mode a criterion row declares (FR-PKG-22, FR-ORCH-35).

    A row read through this module's own statements always carries the column; the shape
    fallback covers only the in-memory doubles that predate it. `kind` is not a test any
    consumer may make — the equivalence it stood for was retired when the column shipped.
    """
    try:
        declared = criterion["evaluation_mode"]
    except (KeyError, IndexError, TypeError):
        declared = getattr(criterion, "evaluation_mode", None)
    if declared:
        return str(declared)
    try:
        kind = criterion["kind"]
    except (KeyError, IndexError, TypeError):
        kind = getattr(criterion, "kind", None)
    return "deterministic" if kind == "mcq" else "judged"


def _score_row(
    run_id: str, submission_id: str, criterion_id: str, outcome: Any, points: float | None,
) -> dict[str, Any]:
    """The parameters of one deterministic score row from a `DetOutcome`. Every write names the
    score kind and its facts, so a row that stops being a confirmed blank on a later pass loses
    both (CT-DET-16)."""
    confirmed = outcome.kind == SCORE_KIND_CONFIRMED_BLANK
    return {
        "run_id": run_id,
        "submission_id": submission_id,
        "criterion_id": criterion_id,
        "band": outcome.band,
        "points": points,
        "judge_count": 0,
        "agreement": None,
        "state": outcome.state,
        "routing": outcome.routing,
        "score_kind": outcome.kind,
        "source_fact_ids": json.dumps(list(outcome.source_fact_ids)) if confirmed else None,
    }


def _keeps_legacy_blank_zero(stored: Any, outcome: Any) -> bool:
    """Whether a stored row is a blank zero written before #990 that a re-evaluation must leave
    alone (§4.8.3 Operations, NFR-GRADE-06: unknown facts on old documents stay unknown; never
    reroute or relabel historical grades).

    Before #990 a bare blank scored band `incorrect`, final, with no recorded fact. Its paper has
    no facts, so a re-evaluation now reads it as an unconfirmed blank and would route it to
    triage, erasing a mark the run already gave. Since #990 no bare blank is ever written as a
    banded zero, so only such historical rows match."""
    return (
        stored is not None
        and outcome.reason == REASON_BLANK_UNCONFIRMED
        and stored["score_kind"] == SCORE_KIND_BAND
        and stored["band"] == BAND_INCORRECT
        and stored["state"] == STATE_FINAL
    )


def _now() -> str:
    """The current time in UTC, ISO-8601: the one clock read the audit trail writes, in the same
    format M-INGEST and M-ORCH use."""
    return datetime.now(timezone.utc).isoformat()


def _newest_run(runs: list[Any]) -> Any:
    """The cohort's newest run (latest `started_at`, then `run_id`). A re-derivation attributes its
    audit rows to this run, whose grades the correction replaces."""
    return max(runs, key=lambda row: (row["started_at"] or "", row["run_id"]))


def _cohort_keys_on_filesystem(store: Any) -> tuple[str, ...]:
    """The cohort ids found on disk, one `cohorts/<cohort_id>.sqlite` file per administration
    (design §3.3). A store with a different layout passes its own function."""
    data_dir = getattr(store, "data_dir", None)
    if data_dir is None:
        raise DeterministicError(
            "finding a run by id walks the store's cohort ledger files, which "
            "needs the store's data directory; this store exposes no `data_dir`. "
            "Inject a cohort_keys_for function."
        )
    return tuple(path.stem for path in Path(data_dir, "cohorts").glob("*.sqlite"))
