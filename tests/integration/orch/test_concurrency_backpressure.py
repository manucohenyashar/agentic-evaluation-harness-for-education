"""`TC-ORCH-24` (`FR-ORCH-21`; integration / rung 2, P1) — the concurrency
ceiling and the backpressure response: in-flight requests never exceed the
ceiling; dispatch reduces when `M-STORE` signals write backpressure and
recovers when it clears (**landed with #62**).

`FR-ORCH-21`: "cap in-flight requests at the configured concurrency ceiling and
reduce dispatch when M-STORE signals write backpressure." `CT-STORE-06` is the
consumer clause: a slow `enqueue_write` is a signal to reduce dispatch, NOT a
fault — a backpressure signal that looks like an error would fail a whole run
under load. `R10` traces this case beside the performance suite: the ceiling is
hypothesis until measured.

The backpressure half drives the REAL shipped signal: the store's write queue
(`HARNESS_WRITE_QUEUE_DEPTH`, `CT-STORE-06`/`TC-STORE-C06`) with its drain held
by the same `_next_batch` technique the store's own C06 case uses, so
`backpressure_active` turns on as a level, and clears when the drain releases.
What the dispatch does under that signal — reduce, and recover after — is
what the three legs below assert.

**Interface this file assumes of #62** — landed with #62 per the unmarking
procedure, and the names shipped exactly as assumed (the
`test_sweep_admission_and_ordering.py` precedent; the design reasoning stays):

| Name | Status |
|---|---|
| `Orchestrator.progress(run_id)` | design §3.7 Protocol member #62 ships; drives the dispatch passes |
| the model-call seam is injectable at the Orchestrator | `Orchestrator(store, transport=<seam>)`, shipped exactly as assumed |
| the seam call is observed in-flight | the seam double counts concurrent entries — the concurrency spy the plan names, and the instrument all three legs assert over |
| `report["concurrency"]` | the dispatch report carries the dispatch's current concurrency — the same field `RES-11` (429 back-off) already assumes; corroborating only, since the implementation under test also writes it |

**Mechanics of the backpressure window (disclosed).** The hold is the shipped
`TC-STORE-C06` technique: deterministic, but TOTAL — while the writer is held,
a dispatch that tries to complete units parks on its own writes. The reduce
leg therefore runs its dispatch passes on a side thread over a FRESH run's
work (starvation excluded), samples the spy's peak at the release moment, and
tolerates both shapes a correct implementation can take: passes that return
under the signal (reports collected, the report field corroborates) and a
dispatch that throttles itself to stillness (the spy carries the leg). A
dispatch that instead parks on completions mid-window is released with
everything else and judged by the peak it reached before the release. The
park-vs-reduce mechanics #62 shipped reduce the cap once per pass and
re-clamp it at report time, so both shapes stay tolerated here.
| the ceiling is configurable to 32 | `RunConfig.concurrency_ceiling` derives from the hardware profile (`FR-CONF-06`); the fixture supplies a profile whose ceiling is 32 — the shipped `HardwarePolicy` path, so the plan's "ceiling of 32" input is real, not monkey-patched |

Isolation: rung 2 — real store (its write queue driven to saturation), real
package, real cohort ledger; the model-call seam is the only double. No network.
"""

from __future__ import annotations

import threading
import time

import pytest

from aeh.prov import Completion
from aeh.store import open_store, store_metrics
from tests.support.impl import ORCH_MODULE, require, require_attr
from tests.support.orch_run import (
    ORCH_COHORT_ID,
    seed_cohort,
    seed_documents,
    seed_package,
    seed_run,
)
from tests.support.store_api import statement

pytestmark = [pytest.mark.integration]

ISSUE = "#62"

_SUBMISSIONS = tuple(f"SYN-{i:03d}" for i in range(1, 9))
_CRITERIA = (
    {"criterion_id": "C1", "kind": "open", "scoring_model": "holistic"},
    {"criterion_id": "C2", "kind": "open", "scoring_model": "holistic"},
)

#: The fresh run legs 2/3 dispatch against, on its own cohort — sized so even
#: a worst-case leg-2 consumption (4 passes at the full ceiling = 128 units)
#: leaves more than a ceiling-width of work for the recovery leg to saturate
#: on (48 subs x 2 criteria = 48 extract + 144 score = 192 units).
_BP_SUBMISSIONS = tuple(f"SYN-{i:03d}" for i in range(1, 49))

#: The plan's input: a concurrency ceiling of 32.
CEILING = 32


def _ceiling_32_config(cohort_id: str = ORCH_COHORT_ID) -> object:
    """A resolved config whose hardware profile carries the plan's ceiling of 32
    (the shipped `FR-CONF-06` path: the ceiling derives from the profile),
    naming the given cohort so `create_run`'s FK accepts a run on it."""
    from aeh.conf import CohortRef, HardwarePolicy, resolve_run_config
    from tests.support.conf_builders import edge_cfg

    profile = HardwarePolicy(
        residency_policy=("judge", "transcriber"),
        concurrency_ceiling=CEILING,
        quantization_target="q4",
        prefix_token_ceiling=8192,
    )
    return resolve_run_config(
        edge_cfg(
            HARNESS_HARDWARE_PROFILE="capacity-test",
            hardware_profiles={"capacity-test": profile},
        ),
        CohortRef(cohort_id=cohort_id, consent_class="synthetic"),
    )


class _ConcurrencySpy:
    """The concurrency spy the plan names: counts simultaneous in-flight seam
    calls and records the peak. Every call stalls briefly so overlaps are
    observable."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._in_flight = 0
        self.peak = 0
        self.calls = 0

    def reset(self) -> None:
        """Zero the phase-local counters — each leg's peak is its own. Called
        only at quiescent points between legs."""
        with self._lock:
            self._in_flight = 0
            self.peak = 0
            self.calls = 0

    def call(self, req):
        with self._lock:
            self._in_flight += 1
            self.calls += 1
            self.peak = max(self.peak, self._in_flight)
        time.sleep(0.01)
        with self._lock:
            self._in_flight -= 1
        return Completion(
            text="synthetic band: B",
            tokens_in=10,
            tokens_out=5,
            latency_ms=10,
            resolved_build="fixture-build-2026-09-08",
            cached_prefix_tokens=0,
            cost=None,
        )


def _hold_drain_and_saturate(monkeypatch: pytest.MonkeyPatch, store: object) -> threading.Event:
    """Turn the store's real backpressure level ON, the `TC-STORE-C06` way:
    hold `WriteQueue._next_batch` on an Event (deterministic — holding the write
    lock from a side thread races), then park a side thread's enqueues past the
    configured depth so `backpressure_active` engages. Returns the release
    Event; the caller releases it in its own finally."""
    import aeh.store as store_module

    release = threading.Event()
    writer_blocked = threading.Event()
    original_next = store_module.WriteQueue._next_batch

    def held_next(self):
        writer_blocked.set()
        release.wait(timeout=60)
        return original_next(self)

    monkeypatch.setattr(store_module.WriteQueue, "_next_batch", held_next)

    handle = store.cohort(ORCH_COHORT_ID)
    with handle.transaction() as tx:
        tx.execute(statement("CREATE TABLE c66_saturate (n INTEGER)", issue="#66"))
    saturate = statement("INSERT INTO c66_saturate VALUES (:n)", issue="#66")
    saturate_done = threading.Event()

    def enqueue_past_depth():
        for index in range(12):  # well past the configured depth of 5
            handle.enqueue_write(saturate, n=index)
        saturate_done.set()

    threading.Thread(target=enqueue_past_depth, daemon=True).start()
    deadline = time.monotonic() + 30
    while not writer_blocked.is_set() and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.3)  # the side thread runs into the depth boundary and parks
    return release


def test_tc_orch_24_in_flight_never_exceeds_the_ceiling_and_backpressure_recovers(
    tmp_data_dir, monkeypatch
):
    """`TC-ORCH-24` — three legs, exactly the plan's expected result, all
    asserted over the named instrument (the spy) with the report field as
    corroboration:

    1. **Ceiling**: driving dispatch at a ceiling of 32, the seam's observed
       peak in-flight count never exceeds 32.
    2. **Reduce**: with the store's write queue saturated (the shipped
       `backpressure_active` level ON, `CT-STORE-06`) and a FRESH run's work
       enumerated so starvation cannot explain a low level, the dispatch's
       in-flight peak drops below its healthy level — reduction, not a fault.
    3. **Recover**: once the queue drains and the level clears, the peak
       returns above the reduced one — the reduction was a response to the
       signal, not damage.
    """
    Orchestrator = require(ORCH_MODULE, "Orchestrator", issue=ISSUE)
    require_attr(Orchestrator, "progress", issue=ISSUE)

    monkeypatch.setenv("HARNESS_WRITE_QUEUE_DEPTH", "5")
    spy = _ConcurrencySpy()
    store = open_store(tmp_data_dir)
    release = None
    try:
        orch, run_id, _version = seed_run(
            store,
            submissions=_SUBMISSIONS,
            criteria=_CRITERIA,
            cfg=_ceiling_32_config(),
            transport=spy,
        )
        # Since #62's assembled-request reconciliation the dispatch assembles the
        # stage's closed request and the assembler resolves the words from the
        # store's document path — the fixture seeds one document per submission
        # (the `test_judge_band_forcing.py` precedent, via the shared helper).
        seed_documents(store, _SUBMISSIONS)
        orch.enumerate_units(run_id)

        # Leg 1 — ceiling respected under load.
        leg1_reports = [orch.progress(run_id) for _ in range(8)]
        assert spy.calls > 0, (
            "the dispatch made no model calls — the ceiling leg asserted nothing"
        )
        peak_healthy = spy.peak
        assert peak_healthy <= CEILING, (
            f"the dispatch observed {peak_healthy} in-flight requests against a "
            f"ceiling of {CEILING} — FR-ORCH-21's cap is exact, and 'rarely "
            "exceeded' is how a provider bill becomes an incident"
        )
        for report in leg1_reports:
            assert report["concurrency"] <= CEILING, (
                f"the dispatch reported concurrency {report['concurrency']} "
                f"against a ceiling of {CEILING} — the field the operator "
                "reads must obey the same cap the spy observes"
            )

        # Legs 2/3 dispatch against a FRESH run — enumerated now, on its own
        # cohort, untouched by leg 1 — so a low level under the signal cannot
        # be "fewer units ready" (the confound that would make reduction
        # indistinguishable from starvation).
        bp_cohort = seed_cohort(
            store, _BP_SUBMISSIONS, cohort_id=f"{ORCH_COHORT_ID}-bp"
        )
        seed_documents(store, _BP_SUBMISSIONS, cohort_id=bp_cohort)
        bp_version = seed_package(store, _CRITERIA, package_id="pkg-orch-bp")
        bp_run = orch.create_run(
            bp_cohort, bp_version, _ceiling_32_config(bp_cohort)
        )
        orch.enumerate_units(bp_run)

        # Leg 2 — reduce under the real backpressure level, observed on the
        # spy from a side thread (the held writer parks a dispatch that tries
        # to complete; see the module disclosure).
        release = _hold_drain_and_saturate(monkeypatch, store)
        deadline = time.monotonic() + 30
        while not store_metrics(store)["backpressure_active"]:
            if time.monotonic() > deadline:
                break
            time.sleep(0.01)
        assert store_metrics(store)["backpressure_active"], (
            "fixture precondition: the store's write queue never signalled "
            "backpressure — CT-STORE-06's level is the signal FR-ORCH-21 "
            "responds to, and without it leg 2 asserts nothing"
        )

        spy.reset()
        reports: list = []
        errors: list = []

        def _passes() -> None:
            try:
                for _ in range(4):
                    reports.append(orch.progress(bp_run))
            except BaseException as exc:  # relayed to the main thread below
                errors.append(exc)

        worker = threading.Thread(target=_passes, daemon=True)
        worker.start()
        worker.join(timeout=8.0)  # the observation window
        peak_reduced = spy.peak
        release.set()
        worker.join(timeout=60.0)
        assert not errors, (
            f"the dispatch FAILED under the backpressure signal: {errors!r} — "
            "CT-STORE-06 requires a slow enqueue_write to be read as a "
            "signal to reduce dispatch, not as a fault"
        )
        assert peak_reduced < peak_healthy, (
            f"under an active backpressure level the dispatch's in-flight "
            f"peak was {peak_reduced} against its healthy {peak_healthy} — "
            "with a fresh run's work enumerated (starvation excluded), a "
            "level that does not drop is a dispatch ignoring CT-STORE-06's "
            "reduce signal"
        )
        if reports:
            assert any(r["concurrency"] < CEILING for r in reports), (
                f"with backpressure_active ON the dispatch never reported a "
                f"reduced concurrency (reports: "
                f"{[r['concurrency'] for r in reports]}) — CT-STORE-06 "
                "requires reduction, and the field the operator reads must "
                "show it"
            )

        # Leg 3 — recover once the level clears.
        deadline = time.monotonic() + 30
        while (
            store_metrics(store)["backpressure_active"]
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        spy.reset()
        recovered = [orch.progress(bp_run) for _ in range(4)]
        peak_recovered = spy.peak
        assert peak_recovered > peak_reduced, (
            f"after the backpressure cleared the dispatch stayed at its "
            f"reduced level (under signal: {peak_reduced}, after clear: "
            f"{peak_recovered}) — a reduction that never recovers is one "
            "slow store permanently throttling the run"
        )
        for report in recovered:
            assert report["concurrency"] <= CEILING, (
                f"recovered dispatch reported concurrency "
                f"{report['concurrency']} against the {CEILING} ceiling — "
                "recovery must not overshoot the cap"
            )
    finally:
        if release is not None:
            release.set()
        store.close()


def test_tc_orch_64_a_dispatch_pass_never_measures_the_data_directory(tmp_data_dir, monkeypatch):
    """`TC-ORCH-64` / NFR-ORCH-01 (P1) — a dispatch pass, and the report it returns, ask the
    write queues for their level and never walk the data directory to do it. The walk is as
    long as everything the class has stored, so a pass that takes it makes a run's time grow
    with the square of the class: a 350-paper run spent hours on it."""
    from aeh.store import sqlite_store

    spy = _ConcurrencySpy()
    store = open_store(tmp_data_dir)
    try:
        orch, run_id, _version = seed_run(store, submissions=_SUBMISSIONS[:2],
                                          criteria=_CRITERIA, cfg=_ceiling_32_config(),
                                          transport=spy)
        seed_documents(store, _SUBMISSIONS[:2])
        orch.enumerate_units(run_id)
        assert store_metrics(store)["data_dir_bytes"] > 0, "control: the full report walks"

        walks: list[str] = []
        real = type(store.blobs()).stats
        monkeypatch.setattr(type(store.blobs()), "stats",
                            lambda blobs: walks.append("walk") or real(blobs))
        monkeypatch.setattr(sqlite_store.shutil, "disk_usage",
                            lambda path: walks.append("disk") or pytest.fail("disk measured"))
        report = orch.progress(run_id)
    finally:
        store.close()
    assert spy.calls > 0, "control: the pass dispatched nothing"
    assert report["concurrency"] >= 1
    assert walks == [], "a dispatch pass measured the data directory"


def test_tc_orch_65_ranking_waiting_second_opinions_grows_with_the_class_not_its_square(
        tmp_data_dir):
    """`TC-ORCH-65` / NFR-ORCH-01 (P1) — every pass ranks the cells waiting for a widened panel.
    Four times the waiting cells cost about four times the database's work, not sixteen: the
    row-by-row join this replaced took four seconds a pass at 350 papers. Counted in SQLite's
    own steps, so a slow machine cannot fail it. The ranking itself stays one row per cell,
    valued at the cell's highest request, and 0.0 for a cell with none."""
    import sqlite3

    from aeh.orch import ORCH_STATEMENTS

    statement = ORCH_STATEMENTS["select_pending_escalation_pairs"].sql
    store = open_store(tmp_data_dir)
    store.cohort("coh-ranking").query("SELECT COUNT(*) AS n FROM work_unit")
    store.close()
    (path,) = (tmp_data_dir / "cohorts").glob("*ranking*.sqlite")

    def ranked(cells: int) -> tuple[int, dict]:
        connection = sqlite3.connect(path)
        try:
            connection.execute("DELETE FROM work_unit")
            connection.execute("DELETE FROM escalation_request")
            connection.executemany(
                "INSERT INTO work_unit (work_id, run_id, submission_id, criterion_id, stage, "
                "status, origin, judge_id) VALUES (?, 'r', ?, 'C1', 'score', 'pending', "
                "'escalation', 'arm-4')", [(f"w{i}", f"s{i:05d}") for i in range(cells)])
            # Cell 0 has no request; every other has two, the later one worth more.
            connection.executemany(
                "INSERT INTO escalation_request (request_id, run_id, submission_id, "
                "criterion_id, expected_value, admitted, requested_at) "
                "VALUES (?, 'r', ?, 'C1', ?, 0, 'now')",
                [(f"q{i}-{k}", f"s{i:05d}", i + k / 10) for i in range(1, cells) for k in (1, 2)])
            steps = [0]
            connection.set_progress_handler(
                lambda: steps.__setitem__(0, steps[0] + 1), 100)
            rows = connection.execute(statement, {"run_id": "r"}).fetchall()
            return steps[0], {row[0]: row[2] for row in rows}
        finally:
            connection.rollback()
            connection.close()

    small, _values = ranked(200)
    large, values = ranked(800)
    assert len(values) == 800, "a cell was ranked twice or dropped"
    assert values["s00000"] == 0.0 and values["s00007"] == pytest.approx(7.2), values["s00007"]
    assert small > 0, "control: the step counter never ran"
    assert large < small * 7, (
        f"four times the waiting cells cost {large / small:.1f} times the work")
