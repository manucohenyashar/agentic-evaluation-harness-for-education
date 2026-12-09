"""`ProductionStageExecutor`: the real stage doors (extract, judge, score) that M-ORCH calls."""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from typing import Any, Callable, Sequence

from aeh.conf import ModelRef
from aeh.det import NotApplicable, NonresponseWorker
from aeh.extract import ExtractionWorker
from aeh.judge import JudgmentError, ScoringWorker
from aeh.orch import (
    ESCALATION_ARM_PREFIX,
    STAGE_EXTRACT,
    STAGE_NONRESPONSE,
    STAGE_SCORE,
    StageOutcome,
)

from .results import CompositionFault
from .decision_engine import _engine_tag


# --- the stage executor ---------------------------------------------------------------------


class ProductionStageExecutor:
    """The stage executor M-ORCH calls in production, wired to the real stage entry points
    (FR-ORCH-27, FR-PIPE-02).

    One leased unit in, one `StageOutcome` out. The orchestrator owns the ledger transition —
    this never completes or quarantines a unit — and it owns the pool and the counters. What
    this owns is what a unit *means*: which door runs it, and with which model identity.

    `governed` is the run's provider with the run's counters wrapped around it. Every worker
    built here is handed `governed` rather than the raw provider, so a call a worker makes
    inside its own retry budget still accrues to the run's bill (`CT-PROV-11`).
    """

    def __init__(
        self,
        store: Any,
        provider: Any,
        run_config: Any,
        *,
        catalog: Any = None,
        high_risk_criteria: Sequence[str] = (),
        extractor: Any = None,
        second_family: Any = None,
        judge_refs: Any = None,
        decision_provider: Any = None,
        clock: Any = None,
    ) -> None:
        self._store = store
        self._provider = provider
        #: FR-PIPE-11: handed to every `ScoringWorker` with the frozen run config, so the
        #: decision seat is pre-screened by the engine the run froze.
        self._decision_provider = decision_provider
        self._run_config = run_config
        self._catalog = catalog
        self._high_risk = tuple(high_risk_criteria)
        self._extractor = extractor or _default_extractor(run_config)
        self._second_family = second_family
        self._judge_refs = dict(judge_refs or {})
        self._panel = {ref.build_id: ref for ref in getattr(run_config, "panel", ())}
        from aeh.ingest.layout_text import GRADING_PROMPT_VERSION

        if getattr(run_config, "prompt_template_v", None) == GRADING_PROMPT_VERSION:
            # `judge-prompt/7` reads its prompts from `docs/grading`: an unreadable or
            # malformed prompt file refuses the run here, naming the file, before any unit runs.
            from aeh.judge.grading_prompts import grading_prompts

            grading_prompts()
        #: What each executed unit did, per stage, drained into the trace once a pass ends.
        #: `FR-PIPE-01` wants one entry per stage EXECUTED, and extract and score are executed
        #: here rather than in a hook, so without this they would be the two stages a run
        #: never reports having run (`#364`'s first acceptance criterion names both). The
        #: nonresponse stage executes here too: a confirmed blank's typed zero is its unit's
        #: whole work, and the trace says it happened (`CT-PIPE-19`).
        self.executed: dict[str, list[str]] = {
            STAGE_EXTRACT: [], STAGE_SCORE: [], STAGE_NONRESPONSE: [],
        }
        #: The nonresponse stage's worker, built on first use: it reads the run's pinned
        #: manifest and the facts pinned with it, makes no model call, and commits the typed
        #: zero and the unit's done in one transaction (`FR-PIPE-24`).
        self._nonresponse_worker: Any = None
        #: Bound by `run_to_completion`. The executor asks the ledger whether a worker has
        #: already terminalised a unit; it never writes one.
        self.orchestrator: Any = None
        #: FR-CONSOLE-75: each stage's `[first start, last end]` this pass, on the run's clock.
        #: A span, not a sum of unit times: units run concurrently in the pool, and a sum
        #: would report more seconds than the teacher waited. Drained with `executed`.
        self.spans: dict[str, list[float]] = {}
        self._spans_lock = threading.Lock()
        self._monotonic = monotonic_of(clock)

    # -- model identities ----------------------------------------------------------------

    def seat_count(self) -> int | None:
        """How many judge seats a cell can fill with a real model: the panel, then each
        `escalation-arm-<k>` the caller gave a model for, in order. None when every seat can be
        served, which is any provider but a live one (a recording derives its seats)."""
        from .runtime import _is_live

        if not _is_live(self._provider):
            return None
        seats = len(self._panel)
        while f"{ESCALATION_ARM_PREFIX}-{seats + 1}" in self._judge_refs:
            seats += 1
        return seats

    def judge_for(self, build_id: str) -> Any:
        """The `ModelRef` for one panel arm: a panel member, an override, or a derived escalation
        arm.

        The derivation is the panel's first arm with the build id swapped — a widened panel
        runs on the backend the run froze (`FR-CONF-07`), not on one this module invented. A
        caller replaying a recorded corpus passes `judge_refs=` instead, because the recording
        carries whatever identity the capture used and a derived ref would miss its key.
        """
        if build_id in self._judge_refs:
            return self._judge_refs[build_id]
        if build_id in self._panel:
            return self._panel[build_id]
        if not self._panel:
            raise CompositionFault(
                f"score unit names judge {build_id!r} and the run config declares no panel, "
                f"so no model identity can be resolved for it"
            )
        if not str(build_id).startswith(ESCALATION_ARM_PREFIX):
            raise CompositionFault(
                f"score unit names judge {build_id!r}, which is neither a panel arm "
                f"({sorted(self._panel)}) nor an {ESCALATION_ARM_PREFIX}-<k> extension arm"
            )
        from .runtime import ESCALATION_JUDGES_KEY, _is_live

        if _is_live(self._provider):
            # A derived name is a ledger seat, not a model: sent to OpenRouter or a local
            # server it is an unknown model and the call fails. `aeh run` refuses a live run
            # without enough real models before it starts, so reaching here is a defect.
            raise CompositionFault(
                f"score unit names judge {build_id!r}, an escalation seat with no real model "
                f"behind it; a live run needs one [[profiles.<name>.{ESCALATION_JUDGES_KEY}]] "
                f"table per seat past the panel"
            )
        first = self._panel[next(iter(self._panel))]
        return replace(first, build_id=str(build_id))

    # -- the seam ------------------------------------------------------------------------

    def execute(self, unit: Any, governed: Any) -> StageOutcome:
        """Run one leased unit through its stage's worker, timing it into the stage's span
        (FR-CONSOLE-75)."""
        started = self._monotonic()
        try:
            return self._execute(unit, governed)
        finally:
            self._widen_span(str(unit.stage), started, self._monotonic())

    def _widen_span(self, stage: str, started: float, ended: float) -> None:
        with self._spans_lock:
            span = self.spans.get(stage)
            if span is None:
                self.spans[stage] = [started, ended]
            else:
                span[0] = min(span[0], started)
                span[1] = max(span[1], ended)

    def drain_seconds(self, stage: str) -> float | None:
        """The stage's span this pass, in seconds, and clear it; `None` when no unit of the
        stage ran."""
        with self._spans_lock:
            span = self.spans.pop(stage, None)
        return None if span is None else max(span[1] - span[0], 0.0)

    def _execute(self, unit: Any, governed: Any) -> StageOutcome:
        """Run one leased unit through its stage's worker.

        Deterministic units never arrive here — the orchestrator's walk closes them directly
        and `run_to_completion` has already written their score rows (see the module
        docstring). Nonresponse units DO arrive here: their typed zero is not pre-written —
        the door below scores it from the run's pinned manifest and commits it with the
        unit's `done` in one transaction, so an abort between the two leaves neither
        (`FR-PIPE-24`). A unit of any other stage is a dispatch defect rather than something
        to improvise a door for, so it raises.
        """
        if unit.stage == STAGE_EXTRACT:
            from aeh.ingest.layout_text import LAYOUT_PROMPT_VERSION, SCOPED_PROMPT_VERSIONS

            version = getattr(self._run_config, "prompt_template_v", None)
            layout = ({"clean_layout": True} if version in
                      (LAYOUT_PROMPT_VERSION, *SCOPED_PROMPT_VERSIONS) else {})
            if version in SCOPED_PROMPT_VERSIONS:
                layout["question_only"] = True
            worker = ExtractionWorker(
                self._store, governed, self._extractor,
                second_family_model=self._second_family,
                high_risk_criteria=self._high_risk,
                **layout,
            )
            result = worker.process(unit)
            # `M-EXTRACT` quarantines at its strike ceiling and RETURNS the outcome rather
            # than raising (`extract.py`'s "returned rather than raised"). Reporting that unit
            # completed makes the orchestrator call `complete()`, which refuses an already
            # quarantined unit — and the refusal would pause the whole run over one
            # unparseable reply. `completed=False` is the honest answer: the requeue is
            # guarded by `status = 'leased'`, so it is a no-op on a quarantined row and the
            # unit stays quarantined, which is what `CT-PIPE-02` expects to find.
            spans = len(getattr(result, "spans", ()) or ())
            # The ledger read happens only on the strike-out SHAPE — an empty span set. A
            # successful extraction cannot have been quarantined, and `NFR-PIPE-02` budgets
            # composition overhead at under 5% of scheduling at 23,000 units, which a status
            # query per unit would spend on the answer "no" almost every time.
            if spans == 0 and self._quarantined(unit):
                detail = f"{unit.submission_id}/{unit.criterion_id}: quarantined by the worker"
                self.executed[STAGE_EXTRACT].append(detail)
                return StageOutcome(completed=False, detail=detail)
            detail = f"{unit.submission_id}/{unit.criterion_id}: {spans} spans"
            self.executed[STAGE_EXTRACT].append(detail)
            return StageOutcome(completed=True, detail=detail)
        if unit.stage == STAGE_SCORE:
            judge = self.judge_for(unit.judge)
            # A seat past the panel is an escalation judge: on `judge-prompt/7` it gets the
            # escalation prompt (`docs/grading/escalation-judge-prompt.md`).
            worker = ScoringWorker(self._store, governed, judge,
                                   decision_provider=self._decision_provider,
                                   run_config=self._run_config,
                                   escalation=str(unit.judge).startswith(ESCALATION_ARM_PREFIX))
            try:
                result = worker.dispatch(worker.assemble(unit), judge)
            except JudgmentError as error:
                # A judge that cannot produce a legal verdict is an expected condition, not a
                # composition fault: `NFR-JUDGE-05` says a broken judge fails visibly rather
                # than grading confidently. `M-JUDGE`'s worker does not report the strike
                # itself, so the strike is recorded here — the same `fail()` M-EXTRACT's
                # worker calls internally — and the unit requeues until the ledger quarantines
                # it at the ceiling. Letting it propagate instead would pause the run and
                # leave the unit leased, swept and retried forever with no attempt counted.
                detail = f"{unit.submission_id}/{unit.criterion_id} by {unit.judge}: {error}"
                self.executed[STAGE_SCORE].append(detail)
                if self.orchestrator is not None:
                    self.orchestrator.fail(unit.work_id, str(error))
                return StageOutcome(completed=False, detail=detail)
            worker.persist(unit, result)
            detail = (f"{unit.submission_id}/{unit.criterion_id} by {unit.judge}: "
                      f"{getattr(result, 'band', '?')}{_engine_tag(self._run_config, result)}")
            self.executed[STAGE_SCORE].append(detail)
            return StageOutcome(completed=True, detail=detail)
        if unit.stage == STAGE_NONRESPONSE:
            # No model call exists for this stage: the worker reads the run's pinned manifest
            # and the facts pinned with it and commits score and done together (`FR-PIPE-24`).
            # A leaf the pinned facts do not authorize returns `NotApplicable` and commits
            # nothing — it is reported as a strike, the same named-failure path a judge's
            # illegal verdict takes, so the unit quarantines under its own record instead of
            # ever being re-inferred as a zero (`FR-DET-14`).
            if self._nonresponse_worker is None:
                self._nonresponse_worker = NonresponseWorker(self._store)
            verdict = self._nonresponse_worker.score_unit(unit)
            if isinstance(verdict, NotApplicable):
                detail = (f"{unit.submission_id}/{unit.criterion_id}: not a confirmed "
                          f"blank ({verdict.reason})")
                self.executed[STAGE_NONRESPONSE].append(detail)
                if self.orchestrator is not None:
                    self.orchestrator.fail(unit.work_id, f"nonresponse: {verdict.reason}")
                return StageOutcome(completed=False, detail=detail)
            detail = (f"{unit.submission_id}/{unit.criterion_id}: confirmed blank, "
                      f"{len(verdict.source_fact_ids)} pinned fact(s)")
            self.executed[STAGE_NONRESPONSE].append(detail)
            return StageOutcome(completed=True, detail=detail)
        raise CompositionFault(
            f"unit {unit.work_id[:12]} carries stage {unit.stage!r}; the executor door "
            f"covers {STAGE_EXTRACT!r}, {STAGE_SCORE!r} and {STAGE_NONRESPONSE!r} only"
        )


    def _quarantined(self, unit: Any) -> bool:
        """Whether the worker quarantined this unit (the status `quarantined`, never `done`).

        `ExtractionWorker.process` marks a successful unit `done` in its own transaction
        before returning, so treating `done` as a strike-out misreads every successful
        extraction that legitimately found nothing — `{"spans": []}` is a valid answer meaning
        "no supporting evidence in this document". That misread is expensive and silent: the
        unit joins the requeue list, which halves the run's concurrency cap as though a
        transport condition had occurred, ends the extract walk early for that pass, and puts
        "quarantined by the worker" in the trace about a unit that is `done` with its evidence
        written. `complete()` early-returns on a `done` unit anyway, so `done` bought nothing.
        """
        if self.orchestrator is None:
            return False
        return self.orchestrator.unit_status(unit.work_id) == "quarantined"


def monotonic_of(clock: Any) -> Callable[[], float]:
    """The run's clock seam as a monotonic reader: an injected clock's `monotonic()`
    (the store's `Clock` protocol), else `time.monotonic`."""
    reader = getattr(clock, "monotonic", None)
    return reader if callable(reader) else time.monotonic


def _default_extractor(run_config: Any) -> Any:
    """The extractor's model: the transcriber's backend identity, given the extractor role (see
    docs/code-notes/pipeline.md, gap 2)."""
    transcriber = getattr(run_config, "transcriber", None)
    if transcriber is None:
        raise ValueError(
            "the run config declares no transcriber, so no extractor identity can be derived; "
            "pass extractor= explicitly"
        )
    return ModelRef(
        role="extractor",
        provider=transcriber.provider,
        build_id=transcriber.build_id,
        quantization=transcriber.quantization,
        served_as=getattr(transcriber, "served_as", None),
    )


def _default_synthesizer(run_config: Any) -> Any:
    """The synthesizer's model: the transcriber's backend identity, given the synthesizer role, for
    the same reason as the extractor's."""
    transcriber = getattr(run_config, "transcriber", None)
    if transcriber is None:
        raise ValueError(
            "the run config declares no transcriber, so no synthesizer identity can be "
            "derived; pass synthesizer= explicitly"
        )
    return ModelRef(
        role="synthesizer",
        provider=transcriber.provider,
        build_id=transcriber.build_id,
        quantization=transcriber.quantization,
        served_as=getattr(transcriber, "served_as", None),
    )
