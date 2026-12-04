"""The rung-2 drive the results-revision clause cases share (TS-174, issue #972).

`TC-LIVE-GRADE-C-23`/`-C-24` are provider cases for `M-GRADE`: they must run against the
real provider and the pinned policy a consumer gets, not against a hand-built mapping. This
drive therefore uses a real `Store`, a real Tier P package version and the real
`GradingService.results_revision` — the service method whose docstring names CT-GRADE-23/24
and which composes the pure `prepare_results` over the run's pinned surface.

**Disclosed stand-ins.** `criterion_score` is `M-AGG`'s and `M-DET`'s table to write. The
ordinary rows go through `grade_vocabulary.write_criterion_scores`, the disclosed `M-AGG`
stand-in the existing grade suites use. The confirmed-blank row has no vocabulary helper:
its `score_kind='confirmed_blank'`, NULL-band shape is the nonresponse writer's
(`aeh.det.ledger`), so `write_confirmed_blank` writes exactly that row — the database's
own CHECKs refuse a band on it or a nonresponse kind on a banded row.

Isolation: rung 2 — real store, real package, real grading service. The socket guard is
autouse; no provider is reachable.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Iterable, Sequence

from aeh.grade import open_grade
from aeh.pkg import GradePolicy, PackageCatalog
from aeh.store import open_store
from tests.support.grade_vocabulary import write_criterion_scores
from tests.support.orch_run import ORCH_COHORT_ID, seed_run


def open_grade_store(tmp_data_dir: Any) -> Any:
    """Open the case's real store over the per-test data directory."""
    return open_store(tmp_data_dir)


def seed_results_world(
    store: Any,
    *,
    submissions: Sequence[str],
    criteria: Sequence[dict[str, Any]],
    policy: GradePolicy | None = None,
    boundaries: Sequence[tuple[str, float]] | None = None,
    package_id: str = "pkg-orch",
) -> SimpleNamespace:
    """Seed a cohort, a package version and a real run; install the pinned policy and
    boundary table through the shipped catalog; return the world the case reads.

    The run is created by `M-ORCH`'s `create_run` (via `seed_run`), so the version the
    grading service resolves is the version the run pinned — not whatever a later write
    put on the package.
    """
    _orchestrator, run_id, version = seed_run(
        store, submissions=submissions, criteria=criteria, package_id=package_id
    )
    if policy is not None or boundaries is not None:
        catalog = PackageCatalog(store.package(package_id), package_id=package_id)
        if policy is not None:
            catalog.set_grade_policy(version, policy)
        if boundaries is not None:
            catalog.set_boundaries(version, boundaries)
    return SimpleNamespace(
        store=store,
        run_id=run_id,
        version=version,
        cohort=store.cohort(ORCH_COHORT_ID),
        service=open_grade(store),
    )


def write_scored(cohort: Any, rows: Iterable[tuple[str, str, str, float, str]]) -> None:
    """The ordinary scored rows, through the disclosed `M-AGG` stand-in."""
    write_criterion_scores(cohort, list(rows))


def write_confirmed_blank(
    cohort: Any,
    run_id: str,
    submission_id: str,
    criterion_id: str,
    *,
    fact_ids: Sequence[str] | None = None,
) -> None:
    """One confirmed blank's typed zero (FR-DET-12, CT-DET-16): no band, 0 points, final,
    automatic, naming the facts that authorised it. The shape the nonresponse writer
    (`aeh.det.ledger`) writes; the table's CHECKs enforce it here too."""
    facts = list(fact_ids or (f"fact-{submission_id}-{criterion_id}",))
    with cohort.transaction() as tx:
        tx.execute(
            "INSERT OR REPLACE INTO criterion_score "
            "(run_id, submission_id, criterion_id, band, points, routing, state, "
            "score_kind, source_fact_ids) "
            "VALUES (:r, :s, :c, NULL, 0, 'auto', 'final', 'confirmed_blank', :f)",
            r=run_id,
            s=submission_id,
            c=criterion_id,
            f=json.dumps(facts),
        )


def results(world: SimpleNamespace) -> Any:
    """The run's `ResultsRevision` through the shipped service."""
    return world.service.results_revision(world.run_id)


def student(revision: Any, submission_id: str) -> Any:
    """One named paper's `StudentResult`; a missing entry is a fixture/coverage failure."""
    matches = [s for s in revision.students if s.submission_id == submission_id]
    assert len(matches) == 1, (
        f"expected exactly one result for {submission_id!r}, got {len(matches)} — every "
        "expected paper must keep a result (CT-GRADE-24)"
    )
    return matches[0]


__all__ = [
    "open_grade_store",
    "results",
    "seed_results_world",
    "student",
    "write_confirmed_blank",
    "write_scored",
]
