"""`run_to_completion` and `recover`: drive a run pass by pass until it completes or stalls."""

from __future__ import annotations

import time
from contextlib import nullcontext
from dataclasses import replace
from typing import Any, Sequence

from aeh.conf import effective_config
from aeh.det import DeterministicEvaluator
from aeh.grade import open_grade
from aeh.integ import IntegrityGate, StoreExtractionView
from aeh.orch import Orchestrator
from aeh.pkg import PackageCatalog
from aeh.prov import BuildChangedError, ProviderUnavailableError

from .settings import _int_knob, MAX_PASSES_ENV, PASS_SLEEP_MS_ENV, STALL_PASSES
from .results import RecoveryReport, RunResult, StageTrace
from .executor import ProductionStageExecutor, monotonic_of
from .decision_engine import (
    _decision_provider_for_run,
    _decision_run_start_checks,
    _decision_summary,
)
from .aggregation_report import aggregation_report
from .hooks import _aggregate_hook, _CellFault, _drain, _FAULT_PREFIX, _integrity_pre_hook
from .finishing import _grade, _grades_all_final, _synthesize
from .validity import promote_administration, validity_stage


def _over_escalation_budget(orch: Any, run_id: str) -> bool:
    """Whether the run's escalation rate is over budget, which makes dispatch hold back its
    escalation pairs.

    That is the one no-progress condition retrying cannot clear: the deferred units stay
    pending until growth returns headroom, and on a cohort too small to grow it never does.
    Every other stall — a rate-limited pass, a peer holding a lease — is worth another pass.
    """
    try:
        return bool(getattr(orch.escalation_budget_state(run_id), "over_budget", False))
    except Exception:  # noqa: BLE001 - a stall decision must not raise
        return False


def _stall_reason(orch: Any, run_id: str) -> str:
    """Why a pass stopped making progress, in M-ORCH's own words.

    The escalation budget is the expected cause and it already explains itself: the budget
    state carries a `gates` mapping whose `rate` entry says whether dispatch is deferring
    widened pairs and why. Reported verbatim rather than re-worded, so the operator reads the
    same sentence the orchestrator would print.
    """
    try:
        state = orch.escalation_budget_state(run_id)
    except Exception as error:  # noqa: BLE001 - a stall report must not raise
        return f"escalation budget state unavailable: {type(error).__name__}: {error}"
    if getattr(state, "over_budget", False):
        gates = dict(getattr(state, "gates", {}) or {})
        return gates.get(
            "rate",
            f"escalation rate {getattr(state, 'escalation_rate', '?')} over budget "
            f"{getattr(state, 'budget', '?')}",
        )
    return (
        "the escalation budget is within range, so the pending units are blocked by "
        "something else - inspect the ledger"
    )


# --- stage timings (FR-CONSOLE-75) ---------------------------------------------------------

#: The `run_metrics` name prefix for a stage's elapsed seconds, and the trace stage each
#: timed metric is read from. The judge metric is the score stage: Jev and the LLM together.
STAGE_SECONDS_PREFIX = "stage_seconds."
_TIMED_STAGES = {
    "extract": "extract",
    "score": "judge",
    "aggregate": "aggregate",
    "synthesize": "synth",
}


def _record_stage_seconds_safely(
    orch: Any, run_id: str, traces: Sequence[StageTrace],
) -> StageTrace | None:
    """Add the timed traces' seconds to the run's `stage_seconds.<stage>` rows.

    Additive (`add_run_metrics`), so the figure sums across passes and resumes. A trace with
    no `seconds` — a stage that did not run — writes no row, so it stays absent rather than
    reading as 0. A failed write is returned as a `timings` trace naming it, never raised:
    timing is observability, and it must not cost the run its result — nor vanish silently.
    """
    increments: dict[str, float] = {}
    for trace in traces:
        metric = _TIMED_STAGES.get(trace.stage)
        if metric is None or trace.seconds is None:
            continue
        name = STAGE_SECONDS_PREFIX + metric
        increments[name] = increments.get(name, 0.0) + float(trace.seconds)
    if not increments:
        return None
    try:
        orch.add_run_metrics(run_id, increments)
    except Exception as error:  # noqa: BLE001 - reported on the trace, never raised
        return StageTrace("timings", detail=(
            f"stage seconds not recorded: {type(error).__name__}: {error}",))
    return None


# --- the driver -----------------------------------------------------------------------------


def _refuse_pin_mismatch(orch: Any, given: dict[str, Any]) -> None:
    """Refuse `aeh recover --extractor/--synthesizer` when a run froze a different pin
    (FR-PIPE-19, TC-PIPE-36).

    The identity compared is the full one the run froze — provider, build and
    quantization, the same triple `aeh run`'s continuation check compares — so a flag
    naming the same build under another provider or quantization is a mismatch too, not
    a near miss recovery waves through. The refusal names BOTH builds — the run's frozen
    one and the flag's — because an operator typing the flag to "set" a pin needs to see
    which build the run actually recorded. Runs that recorded no pin never conflict
    (`recover`'s docstring).
    """
    if not given:
        return
    for handle in orch.runs():
        frozen = {pin[0]: pin for pin in handle.model_pins}
        for role, ref in sorted(given.items()):
            record = frozen.get(role)
            if record is not None and (record[1], record[2], record[3]) != (
                    ref.provider, ref.build_id, ref.quantization):
                raise ValueError(
                    f"run {handle.run_id} froze {role} pin build {record[2]!r} and this "
                    f"command names {ref.build_id!r}: a run keeps the pin it froze "
                    f"(FR-PIPE-19), so recovery is refused before it writes anything."
                )


def run_to_completion(
    store: Any,
    run_id: str,
    *,
    provider: Any,
    run_config: Any,
    clock: Any = None,
    max_passes: int | None = None,
    extractor: Any = None,
    second_family: Any = None,
    judge_refs: Any = None,
    synthesizer: Any = None,
    high_risk_criteria: Sequence[str] = (),
    decision_provider: Any = None,
    retention_checked: bool = False,
    finishing_step: Any = None,
) -> RunResult:
    """Drive the run pass by pass until M-ORCH says it is complete, or it pauses.

    `FR-PIPE-01`. The returned `status` is the STORED `run.status`, read back through `M-ORCH`
    after the last pass, never this module's own idea of where the run got to.

    The four keyword refs are the design gaps `docs/code-notes/pipeline.md` names: `RunConfig` has no
    field for an extractor or a synthesizer, and extension arms are not panel members. A caller
    needing exact identities (a replay against a recorded corpus) supplies them; everything
    else takes the declared default.

    `clock` is the run's clock seam for stage timings (FR-CONSOLE-75): its `monotonic()`
    times extract, judge, aggregate and synthesis, defaulting to `time.monotonic`. Nothing
    here reads a wall clock: every deadline belongs to `M-ORCH`'s lease clock.

    `retention_checked` says the caller created this run in the same start, so `create_run`'s
    gate already verified every build's retention (FR-PROV-48) and the decision model is not
    probed again here.

    `finishing_step` (FR-PIPE-23) is a pinned run's driver seam: called with a step code, it
    returns the context manager synthesis and grading run inside, so preparing results is one
    bounded step of the run's owner rather than idle time. None for a run no command manages.
    """
    monotonic = monotonic_of(clock)
    passes_cap = (
        max_passes if max_passes is not None
        else _int_knob(MAX_PASSES_ENV, None, minimum=1)
    )
    pass_sleep_ms = _int_knob(PASS_SLEEP_MS_ENV, 0, minimum=0) or 0

    # FR-PIPE-11/12: the frozen decision engine's provider, and its run-start checks before
    # anything is leased. Both are no-ops with the engine off.
    decision_provider = _decision_provider_for_run(run_config, provider, decision_provider)
    _decision_run_start_checks(run_config, decision_provider,
                               retention_checked=retention_checked)
    executor = ProductionStageExecutor(
        store, provider, run_config,
        high_risk_criteria=high_risk_criteria,
        extractor=extractor, second_family=second_family, judge_refs=judge_refs,
        decision_provider=decision_provider, clock=clock,
    )
    # The provider is bound alongside the executor: `M-ORCH` wraps it in the `GovernedProvider`
    # the stage workers actually call, so the run's counters see every call a worker makes
    # inside its own retry budget (`FR-ORCH-27`, `CT-PROV-11`).
    orch = Orchestrator(store, executor=executor, provider=provider,
                        decision_provider=decision_provider)
    executor.orchestrator = orch
    handle = orch.run_handle(run_id)
    catalog = PackageCatalog(store.package(handle.package_id), package_id=handle.package_id)
    view = StoreExtractionView(handle.cohort, catalog, handle.package_version_id, run_id)
    gate = IntegrityGate(handle.cohort, store.blobs(), view)

    stages: list[StageTrace] = []

    # `FR-PIPE-02`: the deterministic score rows must exist before the dispatch walk closes
    # their units, and that walk closes them directly without calling the evaluator.
    #
    # Inside the same fault discipline as every hook (#594): an exception here pauses the run
    # as a composition fault and returns a `RunResult` (FR-PIPE-01, seam 1), never a traceback.
    try:
        det = DeterministicEvaluator(store).evaluate_cohort(run_id)
    except Exception as error:  # noqa: BLE001 - recorded and paused, never swallowed
        fault = f"{_FAULT_PREFIX}{type(error).__name__}: {error}"
        stages.append(StageTrace("deterministic", detail=(fault,)))
        try:
            orch.pause(run_id, fault)
        except Exception:  # noqa: BLE001 - a terminal run refuses a pause; the status stands
            pass
        handle = orch.run_handle(run_id)
        if decision_provider is not None:
            # CT-PIPE-08: with an engine configured, every result carries its summary.
            stages.append(_decision_summary(handle, run_id))
        return RunResult(
            run_id=run_id,
            status=handle.status,
            pause_reason=fault,
            stages=tuple(stages),
            grades_computed=0,
            grades_final=0,
        )
    evaluations = int(getattr(det, "evaluations", 0) or 0)
    stages.append(StageTrace(
        "deterministic", units=evaluations, done=evaluations,
        detail=(
            f"evaluate_cohort: {evaluations} evaluations over "
            f"{getattr(det, 'submissions', 0)} submissions",
        ),
    ))

    passes = 0
    stalled = 0
    fault: str | None = None
    last_seen: tuple[int, int, int] | None = None
    while True:
        passes += 1
        try:
            report = orch.progress(run_id)
            pre = _integrity_pre_hook(orch, handle, gate)
            # Integrity has had its chance to schedule a supported re-read. An
            # exhausted prerequisite must not strand a judge as if it could still run.
            settled = (orch.settle_blocked_scores(run_id)
                       if report["quarantined"] and report["pending"] else 0)
            if settled:
                stages.append(StageTrace("score", quarantined=settled, detail=(
                    "Judging skipped where the answer evidence could not be verified.",)))
            agg_started = monotonic()
            agg = _aggregate_hook(orch, handle, gate, catalog, view, store,
                                  seats=executor.seat_count())
            if agg.units:
                agg = replace(agg, seconds=max(monotonic() - agg_started, 0.0))
        except (ProviderUnavailableError, BuildChangedError):
            # Defensive only. `FR-ORCH-30` absorbs both per future inside `_run_model_batch`
            # and pauses the run there, so neither normally reaches this frame; if one ever
            # does, the stored status read below is the authority and this adds nothing to it.
            handle = orch.run_handle(run_id)
            break
        except Exception as error:  # noqa: BLE001 - recorded and paused, never swallowed
            cell = None
            if isinstance(error, _CellFault):
                cell = f"cell {error.submission_id}/{error.criterion_id}"
                error = error.error
            fault = f"{_FAULT_PREFIX}{type(error).__name__}: {error}"
            # Drain first: the pass that faulted may still have extracted and scored, and a
            # trace that dropped that work would under-report what the run actually did.
            drained = _drain(executor)
            stages.extend(drained)
            timing_fault = _record_stage_seconds_safely(orch, run_id, drained)
            if timing_fault is not None:
                stages.append(timing_fault)
            stages.append(StageTrace(
                "aggregate", detail=(fault,) if cell is None else (fault, f"{fault} at {cell}")))
            break

        drained = _drain(executor)
        stages.extend(drained)
        if pre.units:
            stages.append(pre)
        if agg.units:
            stages.append(agg)
        timing_fault = _record_stage_seconds_safely(
            orch, run_id, [*drained, agg] if agg.units else drained)
        if timing_fault is not None:
            stages.append(timing_fault)

        handle = orch.run_handle(run_id)
        if handle.status in ("paused", "failed"):
            break

        seen = (int(report["done"]), int(report["pending"]), int(report["in_flight"]))
        moved = bool(settled or pre.units or agg.units) or seen != last_seen
        last_seen = seen
        stalled = 0 if moved else stalled + 1

        if report["complete"] and not (pre.units or agg.units):
            # Nothing pending, nothing in flight, no hook fired: let M-ORCH apply its own
            # completion predicate. `resume` is the sanctioned closer, and this module never
            # writes a run status itself.
            orch.resume(run_id)
            handle = orch.run_handle(run_id)
            if handle.status in ("complete", "failed", "paused"):
                break
        if passes_cap is not None and passes >= passes_cap:
            break
        if not moved:
            over_budget = _over_escalation_budget(orch, run_id)
            if not over_budget and stalled < STALL_PASSES:
                # No headway, but nothing says the run is stuck. The ordinary cause is a pass
                # whose units all came back rate-limited and were requeued: counts unchanged,
                # nothing in flight, and the back-off is simply the next pass. Retry a bounded
                # number of times before concluding otherwise.
                if pass_sleep_ms:
                    time.sleep(pass_sleep_ms / 1000.0)
                continue
            if report["in_flight"] and pass_sleep_ms:
                time.sleep(pass_sleep_ms / 1000.0)
                continue
            # No progress, and nothing another worker is holding. Spinning changes nothing —
            # but returning a bare `running` would be the silent-failure shape seam 4 exists
            # to refuse, so the reason is named.
            #
            # The ordinary cause is the escalation budget (`FR-ORCH-11`): a run whose
            # escalation rate is over budget has dispatch DEFER its widened pairs and mark
            # them provisional, and those units stay pending until growth returns headroom.
            # On a small cohort that headroom never arrives, so the run genuinely cannot reach
            # a pending count of zero. That is M-ORCH policy working, not a composition fault,
            # and it is reported rather than paused over.
            stages.append(StageTrace(
                "aggregate",
                units=int(report["pending"]),
                detail=(
                    f"no progress after {passes} pass(es): {report['pending']} unit(s) "
                    f"pending, none in flight, and no cell became ready",
                    _stall_reason(orch, run_id),
                ),
            ))
            break

    if decision_provider is not None:
        stages.append(_decision_summary(handle, run_id))

    # FR-AGG-23 / CT-AGG-25: what aggregation decided over the whole run, from the stored rows,
    # recorded into `run_metrics` as `agg.<name>` rows. Once per call, after the last pass, and
    # after the score stage's decision summary, which stays the first trace carrying metrics.
    stages.append(aggregation_report(orch, handle, run_id))

    if fault is not None:
        try:
            orch.pause(run_id, fault)
        except Exception:  # noqa: BLE001 - a terminal run refuses a pause; the status stands
            pass
        handle = orch.run_handle(run_id)

    grades_computed = grades_final = 0
    if handle.status == "complete":
        # Inside the same discipline as the loop's hooks: the design's error-handling
        # paragraph says any exception out of a hook is recorded in that stage's `detail` and
        # pauses the run, never swallowed and never raised past this function. Synthesis and
        # grading are hooks too, and an exception here used to propagate out of
        # `run_to_completion` instead.
        try:
            with (finishing_step("preparing_results") if finishing_step is not None
                  else nullcontext()):
                synth_started = monotonic()
                synth = _synthesize(store, provider, run_config, orch, handle, synthesizer)
                if synth.units:
                    synth = replace(synth, seconds=max(monotonic() - synth_started, 0.0))
                stages.append(synth)
                timing_fault = _record_stage_seconds_safely(orch, run_id, [synth])
                if timing_fault is not None:
                    stages.append(timing_fault)
                # Synthesis ran after the last dispatch pass: persist what it accrued (#596).
                orch.flush_metrics(run_id)
                grade_trace, grades_computed, grades_final = _grade(store, handle)
                stages.append(grade_trace)
        except Exception as error:  # noqa: BLE001 - recorded and paused, never swallowed
            fault = f"{_FAULT_PREFIX}{type(error).__name__}: {error}"
            stages.append(StageTrace("grade", detail=(fault,)))
            try:
                orch.pause(run_id, fault)
            except Exception:  # noqa: BLE001 - a terminal run refuses a pause
                pass
            handle = orch.run_handle(run_id)
        else:
            stages.append(_validity_stage_safely(store, run_id, handle))

    return RunResult(
        run_id=run_id,
        status=handle.status,
        pause_reason=fault or handle.pause_reason,
        stages=tuple(stages),
        grades_computed=grades_computed,
        grades_final=grades_final,
    )


def _validity_stage_safely(store: Any, run_id: str, handle: Any) -> StageTrace:
    """The run's `validity` stage after finalization (FR-PIPE-20, CT-PIPE-15). Finalization
    never closes the blind draw (FR-REVIEW-30), so this reads `not_offered_yet` on a fresh run
    and never promotes (FR-PIPE-21). A read that fails is named on the stage, never raised: the
    run's grades are final whatever the validity read can say."""
    try:
        return validity_stage(store, run_id, handle=handle)
    except Exception as error:  # noqa: BLE001 - reported on the trace, never raised
        return StageTrace("validity", detail=(
            f"validity stage unavailable: {type(error).__name__}: {error}",))


# --- recovery (issue #365, FR-PIPE-07) ------------------------------------------------------


def _recoverable(orchestrator: Any, handle: Any) -> bool:
    """Whether a complete run's grades are this pass's to settle: a managed run's are only once
    its results are ready. Until then its driver prepares them (FR-ORCH-49)."""
    if not orchestrator.is_managed_run(handle.run_id):
        return True
    return orchestrator.status((handle.cohort_id, handle.run_id)).state == "results_ready"


def recover(
    store: Any, *, clock: Any = None, extractor: Any = None, synthesizer: Any = None,
) -> RecoveryReport:
    """Reclaim expired leases, resume open runs, and settle grades whose review window lapsed while
    the process was down.

    `FR-PIPE-07`, in its stated order: `sweep_expired_leases()` then `resume()`, then
    `compute_all` for every run that is `complete` but whose grades are not all final.

    **Why the third step exists.** A run can complete while its grades are still
    `provisional` because a review window has not lapsed yet (`FR-GRADE-10`). Nothing wakes up
    to settle them when it does — the lapse is a fact about the clock, not an event — so the
    next process start is where it gets noticed. Without this, a run graded under a window
    would sit provisional until somebody re-ran it by hand, which is the defect PR #339 found.

    **The pins are validate-only here (`FR-PIPE-19`).** Recovery itself creates no run, and
    every re-enumeration reads each run's recorded pin from its own run row — so a pin given
    to `aeh recover` never substitutes for one; it is checked against what each run froze.
    A flag naming a build a run's recorded pin does not hold is refused BEFORE the sweep —
    the first write this pass can make (`TC-PIPE-36`). A run that recorded no pin does not
    conflict with any flag: its units keep their own identity, and a flag cannot change
    what the run already froze.

    Idempotent by construction: on a clean store the sweep reclaims nothing, `resume` is the
    documented no-op, and no complete run reports unsettled grades, so the report comes back
    empty and no row is written.
    """
    orchestrator = Orchestrator(store)
    _refuse_pin_mismatch(
        orchestrator, given={
            role: ref for role, ref in
            (("extractor", extractor), ("synthesizer", synthesizer)) if ref is not None
        },
    )
    sweep = orchestrator.sweep_expired_leases()

    # The profile this PROCESS is running, resolved the way every entry point resolves it
    # (`FR-CONF-14`): the environment wins. A run froze its own profile at creation
    # (`FR-CONF-07`), and the two can disagree after an operator switches `HARNESS_PROFILE`.
    current_profile = str(effective_config({}).get("HARNESS_PROFILE") or "")

    # **Resume the RUNNING runs, one at a time — not the no-argument form.** `FR-PIPE-07`
    # says `resume()`, and taken literally that is wrong: the no-argument form discovers every
    # open run, `pending` ones included, and resuming re-enumerates — so a run an operator
    # created but never started gets its work units written by a recovery pass nobody asked to
    # start anything. TC-PIPE-07 arm (d) asserts exactly that absence, by row counts rather
    # than by the report's own account of itself. Divergence reported on #365.
    #
    # A `running` run with work left is what a crashed process leaves behind (arm (b)) and is
    # the case recovery exists for; re-enumerating it is a no-op on units that already exist.
    #
    # A `paused` run comes back ONLY if it carries an unapplied resume request — the row a
    # process wrote before it died. `TC-CONF-22`'s variant asserts that it does; but an
    # explicit `resume(run_id)` supersedes the pauses before it, so resuming every paused run
    # would restart work an operator or the cost ceiling deliberately stopped. `M-ORCH`'s own
    # rule is that a stop an operator requested outranks a scheduler's restart, and recovery
    # is a scheduler. Hence the request check rather than the status alone.
    #
    # A `pending` run is never touched: it was created and never started, and re-enumerating
    # it writes work units for a run nobody started (TC-PIPE-07 arm (d), by row counts).
    resumed: list[str] = []
    for handle in orchestrator.runs(("running", "paused")):
        if orchestrator.is_managed_run(handle.run_id):
            continue  # resumed by a command and its driver, never by this pass (FR-ORCH-48)
        if current_profile and handle.backend_profile and (
            handle.backend_profile != current_profile
        ):
            # `FR-CONF-15`: a resumed run keeps its persisted profile, so a process running
            # under a different one must not pick it up — not even to honour a resume request
            # queued before the switch. It stays paused and the refusal is RECORDED, naming
            # both profiles: an operator who switched and then found a run stopped needs the
            # reason in the row, not in a log nobody kept.
            refusal = (
                f"profile switch: the run froze {handle.backend_profile!r} and this process "
                f"is running {current_profile!r}; recovery will not rebind a run to a backend "
                f"its operator never approved (FR-CONF-15)"
            )
            if handle.status == "paused":
                # Already stopped — annotate, never re-stop. `pause()` on a paused run
                # changes nothing by design, so the refusal would go unrecorded.
                orchestrator.record_pause_reason(handle.run_id, refusal)
            else:
                orchestrator.pause(handle.run_id, refusal)
            continue
        if handle.status == "paused" and not orchestrator.has_queued_resume(handle.run_id):
            continue
        orchestrator.resume(handle.run_id)
        resumed.append(handle.run_id)

    grading = open_grade(store, clock=clock) if clock is not None else open_grade(store)
    regraded: list[str] = []
    for handle in orchestrator.runs(("complete",)):
        # FR-PIPE-16 / CT-PIPE-11 (#526): a complete run holding criterion scores with no
        # current grade (killed between completion and grading) is graded here too. A run
        # with no scores at all is left alone; a second recover finds every grade current.
        if not grading.has_criterion_scores(handle.run_id):
            continue
        if not _recoverable(orchestrator, handle):
            continue
        if _grades_all_final(grading, handle.run_id) and not grading.has_ungraded_scores(
                handle.run_id):
            continue
        grading.compute_all(handle.run_id)
        regraded.append(handle.run_id)

    # FR-PIPE-21 (#879): a draw the review window closed while nobody was looking (or a Finish
    # or Skip whose promotion never ran) is promoted here, once — `promote_administration`
    # promotes nothing for an open draw or an administration already recorded.
    promoted: list[str] = []
    failed: list[str] = []
    for handle in orchestrator.runs(("complete",)):
        if not _recoverable(orchestrator, handle):
            continue
        try:
            outcome = promote_administration(store, handle.run_id, "recover", clock=clock)
        except Exception as error:  # noqa: BLE001 - one run's promotion never stops the sweep
            failed.append(f"{handle.run_id}: {type(error).__name__}: {error}")
            continue
        if outcome.promoted:
            promoted.append(handle.run_id)

    return RecoveryReport(
        leases_reclaimed=int(getattr(sweep, "requeued", 0) or 0),
        runs_resumed=tuple(resumed),
        runs_regraded=tuple(regraded),
        administrations_promoted=tuple(promoted),
        promotion_failures=tuple(failed),
    )
