"""`ScoringWorker`: judges one leased score unit and stores the verdict."""

from __future__ import annotations

import dataclasses
import json
from typing import Any

from aeh.store import guard_run_write
from aeh.orch import ORCH_MAX_ATTEMPTS, ORCH_STATEMENTS, _env_float, _env_int, _judge_id_of
from aeh.prov import (
    BuildChangedError, call_context,
    MalformedResponseError,
    ProviderError,
    ProviderUnavailableError,
    RateLimitedError,
    SamplingParams,
)
from aeh.store import lease_clock

from .schema import JUDGE_STATEMENTS
from .settings import (
    ASSESSMENT_AMENDED,
    ASSESSMENT_RETRIES_DEFAULT,
    ASSESSMENT_RETRIES_ENV,
    JUDGE_TEMPERATURE,
    MAX_ATTEMPTS_ENV,
    MAX_OUTPUT_TOKENS_ENV,
    TEMPERATURE_ENV,
)
from .errors import JudgmentError, ProseAssessmentError
from .request import ScoringRequest
from .results import ScoringResult
from .prompt import prompt_fields, _span_document
from .assembly import UNRESOLVED_QUESTION, assemble, _field_of, _find_cohort, _unit_question_id
from .replies import _amended_payload, _refuse_unverified_citations, _verdict_of
from .docs_prompts import (
    evidence_inventory,
    is_docs_version,
    judge_payload,
    merged_citations,
    parse_judge_reply,
    quote_citation,
)
from .grading_prompts import grading_prompts
from .decision_engine import (
    IsolationViolation,
    Accepted,
    BelowGate,
    CONFIRMED_BY,
    prescreen_confirmation,
    UNCONFIRMED,
    UNCONFIRMED_BY,
    decision_eligibility,
    decision_request,
    gate_decision,
    _max_span_relevance,
    Ineligible,
    _ordered_bands,
    scan_decision_request,
)


def _confirmation_spans(reason: Any) -> tuple:
    """The confirming judge's verified quotes recorded with a `confirmed_by` confirmation, or ()
    when none were (an older row, or a judge that quoted nothing)."""
    try:
        parsed = json.loads(reason) if isinstance(reason, str) else None
    except ValueError:
        return ()
    entry = parsed.get(CONFIRMED_BY) if isinstance(parsed, dict) else None
    spans = entry.get("cited_spans") if isinstance(entry, dict) else None
    if not isinstance(spans, list):
        return ()
    return tuple(span for span in spans if isinstance(span, dict)
                 and isinstance(span.get("start"), int) and isinstance(span.get("end"), int))


class ScoringWorker:
    """Runs judging for one leased score unit: the unit in, a verdict row out.

    `ScoringWorker(store, provider, judge)` — the store the rubric and evidence read
    from and the verdict written through, the provider boundary (injected;
    `RecordedFixtureProvider` stands in for the model and stays the only egress), and
    the judge's own ref for when the unit carries none. Every argument has a default,
    because `assemble` is PURE (§3.10: "`# pure, testable`") — the rung-0 cases drive
    `ScoringWorker()` with nothing bound at all, and only `dispatch`/`persist` need the
    seams. `assemble(unit)` keeps the design's one-argument signature: no second
    criterion-shaped parameter can exist for a multi-criterion prompt to return through
    (`FR-JUDGE-16`).
    """

    _layout = False
    _question_only = False
    #: `judge-prompt/7`: prompts read from `docs/grading` (`docs_prompts`).
    _docs = False
    #: The arm is an escalation seat past the panel: it gets the escalation judge's prompt.
    _escalation = False

    def __init__(self, store: Any = None, provider: Any = None, judge: Any = None, *,
                 decision_provider: Any = None, run_config: Any = None,
                 escalation: bool = False) -> None:
        self._store = store
        self._provider = provider
        self._judge = judge
        #: Jev design delta FR-JUDGE-22: the decision provider and the frozen run config (its
        #: engine and panel). With either absent, `dispatch` is byte-identical to today's.
        self._decision_provider = decision_provider
        self._run_config = run_config
        from aeh.ingest.layout_text import LAYOUT_PROMPT_VERSION, SCOPED_PROMPT_VERSION

        version = getattr(run_config, "prompt_template_v", None)
        self._docs = is_docs_version(version)
        # `judge-prompt/7` keeps `/6`'s reading: laid-out text scoped to the unit's question.
        self._layout = self._docs or version in (LAYOUT_PROMPT_VERSION, SCOPED_PROMPT_VERSION)
        self._question_only = self._docs or version == SCOPED_PROMPT_VERSION
        self._escalation = bool(escalation)
        if self._docs:
            # Read (or reuse) the prompts now, so a missing or unreadable prompt file fails
            # the unit before any call is made, naming the file.
            from .grading_prompts import GradingPromptsError

            try:
                grading_prompts()
            except GradingPromptsError as error:
                raise JudgmentError(f"The grading prompts cannot be read: {error}") from error

    def assemble(self, unit: Any) -> ScoringRequest:
        """Build the whitelisted request for one unit. It takes exactly one parameter.

        The request itself stays pure. Beside it, the worker remembers the unit's roster name
        by `work_id` (#593): the request never carries the name, but the citation gate needs
        it to verify a span whose text assembly pseudonymized (`_verifies_as_pseudonymized`).
        """
        if self._layout:
            from aeh.ingest.layout_text import OcrLayoutError

            try:
                scope = {"question_only": True} if self._question_only else {}
                request = assemble(unit, store=self._store, layout=True, **scope)
            except OcrLayoutError as error:
                raise JudgmentError("The recorded page layout could not be read for this answer.") from error
        else:
            request = assemble(unit, store=self._store)
        if self._question_only:
            self.__dict__.setdefault("_verified_requests", {})[request.work_id] = request
        name = _field_of(unit, "student_name")
        if isinstance(name, str) and name:
            self.__dict__.setdefault("_roster_names", {})[request.work_id] = name
        return request

    def _roster_name_of(self, request: ScoringRequest) -> Any:
        """The roster name `assemble` saw for this request's unit, or None (#593)."""
        return self.__dict__.get("_roster_names", {}).get(request.work_id)

    def _question_id_of(self, request: ScoringRequest) -> "str | None":
        """The unit's question, which scopes citation relocation to its answer region (ADR-63).
        Read from the store and remembered by `work_id` once resolved (an unresolved answer is
        read again next time, so one failed read never sticks); None without a store."""
        cache = self.__dict__.setdefault("_question_ids", {})
        if request.work_id in cache:
            return cache[request.work_id]
        question_id = _unit_question_id(self._store, request.work_id,
                                        request.criterion.criterion_id)
        if question_id is not None and question_id != UNRESOLVED_QUESTION:
            cache[request.work_id] = question_id
        return question_id

    def _accept_citations(self, request: ScoringRequest, cited: tuple) -> "tuple[tuple, bool]":
        """The citation gate for this unit (FR-JUDGE-17/40): the spans to store and whether any
        was re-anchored, or a `MalformedResponseError` refusing the reply. Every seat calls it
        with the unit's roster name and question."""
        return _refuse_unverified_citations(cited, request, self._store,
                                            self._roster_name_of(request),
                                            question_id=self._question_id_of(request),
                                            **self._citation_scope())

    def _citation_scope(self) -> dict[str, bool]:
        if self._question_only:
            return {"question_only": True}
        return {"require_scope": True} if self._layout else {}

    def dispatch(self, request: ScoringRequest, judge: Any) -> ScoringResult:
        """Produce one verdict for one unit (FR-JUDGE-22, FR-JUDGE-31). On the decision seat, with
        an engine configured, the decision engine answers first and its answer is the verdict when
        the gate passes. Otherwise, and for every other unit, the LLM path runs unchanged, with
        exactly the request it would send with the engine off (CT-JUDGE-22)."""
        engine = getattr(self._run_config, "decision_engine", None)
        if (self._question_only and self.__dict__.get("_verified_requests", {}).get(
                request.work_id) is not request):
            raise JudgmentError("Question-scoped grading requires a verified, pinned answer.")
        prescreen_outcome: str | None = None
        if (engine is not None and self._decision_provider is not None
                and self._is_seat(judge)):
            outcome = self._prescreen(request, engine, judge)
            if isinstance(outcome, ScoringResult):
                return outcome
            prescreen_outcome = outcome
        result = self._dispatch_llm(request, judge)
        return dataclasses.replace(result, scoring_engine="llm",
                                   engine_build=result.resolved_build,
                                   prescreen_outcome=prescreen_outcome)

    def _is_seat(self, judge: Any) -> bool:
        """Whether the arm being dispatched is the decision seat, the frozen `RunConfig.panel[0]`
        (FR-JUDGE-23). Same answer as `is_decision_seat(unit, run_config)`."""
        panel = getattr(self._run_config, "panel", ()) or ()
        return bool(panel) and _judge_id_of(judge) == panel[0].build_id

    def _dispatch_llm(self, request: ScoringRequest, judge: Any) -> ScoringResult:
        """Send one assembled request to the model and parse the reply.

        Temperature zero by default — judgment is not a sampling task — with the knob
        (`HARNESS_JUDGE_TEMPERATURE`) and the output cap (`HARNESS_JUDGE_MAX_OUTPUT_
        TOKENS`) read at call time, and the retry budget is `HARNESS_JUDGE_MAX_
        ATTEMPTS` (production default `ORCH_MAX_ATTEMPTS`). Each refused reply (a
        transport failure, a malformed or re-ordered reply, a band outside the
        declared set, a citation that fails byte-exact verification against the
        canonical document — `FR-JUDGE-17`'s grounding gate) is a strike; when the
        budget runs out the refusal surfaces as `JudgmentError` — there is NO
        fallback verdict on any path (`NFR-JUDGE-05`), and nothing has been persisted.

        One refusal earns a MODIFIED prompt rather than a replay: a reply refused as
        `ProseAssessmentError` (magnitude-only `evidence_assessment`, `FR-JUDGE-10`)
        re-requests ONCE — the `HARNESS_JUDGE_ASSESSMENT_RETRIES` budget, default one —
        with the assessment ground-rules amendment inserted before the submission field
        (`_amended_payload`). The amended render is a different fully-assembled request,
        so the re-request is a new call, never a re-sampled verdict (`FR-PROV-06`); the
        re-request is logged in the strikes and accepted with the `ASSESSMENT_AMENDED`
        integrity flag. A prose-only reply that recurs after the amendment budget is
        spent strikes like any other refusal.
        """
        if not isinstance(request, ScoringRequest):
            raise TypeError(
                f"dispatch sends a ScoringRequest, got {type(request).__name__}"
            )
        if self._provider is None:
            raise JudgmentError(
                "no provider bound to this worker — the model boundary is injected "
                "(the third seam's knob is the strike budget, not the boundary itself)"
            )
        if self._docs:
            return self._dispatch_docs_llm(request, judge)
        payload = prompt_fields(request, layout=True) if self._layout else prompt_fields(request)
        params = SamplingParams(
            temperature=_env_float(
                TEMPERATURE_ENV, JUDGE_TEMPERATURE, low=0.0, high=2.0
            ),
            max_tokens=_env_int(MAX_OUTPUT_TOKENS_ENV, 0) or None,
        )
        budget = _env_int(MAX_ATTEMPTS_ENV, ORCH_MAX_ATTEMPTS)
        amendment_budget = _env_int(ASSESSMENT_RETRIES_ENV, ASSESSMENT_RETRIES_DEFAULT)
        strikes: list[str] = []
        integrity_flags: list[str] = []
        amendments_used = 0
        violations = 0
        last_error: Exception | None = None
        for attempt in range(1, budget + 1):
            try:
                with call_context(kind="ai_judge"):
                    completion = self._provider.complete(payload, judge, params)
                verdict = _verdict_of(completion.text, request)
                # FR-JUDGE-17's third defence, composed here: the reply's citations,
                # verified byte-exactly against the canonical document BEFORE the
                # verdict can exist. Inside the same try — a failed verification is a
                # MalformedResponseError like any other contract refusal, struck within
                # the budget and never persisted (an obeying reply is routed out, not
                # obeyed). Vacuous for an uncited reply.
                cited_spans, reanchored = self._accept_citations(request, verdict.cited_spans)
            except (RateLimitedError, ProviderUnavailableError, BuildChangedError):
                # `FR-JUDGE-19` / `CT-JUDGE-19`: the provider taxonomy is not a refusal of the
                # reply — no strike, no FR-JUDGE-10 amended re-request, nothing persisted. It
                # propagates for the dispatch pass to wait or pause on. Violations this
                # dispatch already counted are still the judge's, so they are recorded before
                # the error leaves: an outage after a malformed reply must not erase it.
                self._record_contract_violations(request, judge, violations)
                raise
            except (ProviderError, ValueError) as error:
                last_error = error
                strikes.append(f"attempt {attempt}/{budget}: {error}")
                if isinstance(error, (MalformedResponseError, ValueError)):
                    # A reply that broke the response contract (FR-JUDGE-21) — a transport
                    # failure answered nothing and is not the judge's violation.
                    violations += 1
                if isinstance(error, ProseAssessmentError) and amendments_used < amendment_budget:
                    amendments_used += 1
                    payload = _amended_payload(payload)
                    if ASSESSMENT_AMENDED not in integrity_flags:
                        integrity_flags.append(ASSESSMENT_AMENDED)
                    strikes.append(
                        f"attempt {attempt}/{budget}: evidence_assessment re-requested "
                        f"with an amended prompt "
                        f"({amendments_used}/{amendment_budget}, FR-JUDGE-10)"
                    )
                continue
            self._record_contract_violations(request, judge, violations)
            return ScoringResult(
                work_id=request.work_id,
                judge_id=_judge_id_of(judge),
                band=verdict.band,
                band_ordinal=verdict.band_ordinal,
                self_confidence=verdict.self_confidence,
                cited_spans=cited_spans,
                uncited=not cited_spans,
                reanchored=reanchored,
                evidence_assessment=verdict.evidence_assessment,
                evidence_sufficient=verdict.evidence_sufficient,
                resolved_build=completion.resolved_build,
                attempts=attempt,
                notes="; ".join(strikes) or None,
                prefix_bytes=sum(
                    len(value.encode("utf-8")) for _name, value in payload.fields[:-1]
                ),
                total_bytes=sum(
                    len(value.encode("utf-8")) for _name, value in payload.fields
                ),
                integrity_flags=tuple(integrity_flags),
                latency_ms=int(completion.latency_ms),
            )
        self._record_contract_violations(request, judge, violations)
        raise JudgmentError(
            f"judgment for {request.work_id[:12]} refused after {budget} attempt(s); "
            f"last refusal: {last_error}. No fallback verdict exists (NFR-JUDGE-05)."
        )


    def _locate_quotes(self, request: ScoringRequest, quotes: tuple) -> "tuple[tuple, bool, int]":
        """Locate each quoted passage in the unit's answer (`judge-prompt/7`: the judge gives
        quotes, never offsets). Each quote goes through the citation gate on its own, so one
        quote that cannot be found is dropped and counted instead of refusing the whole reply
        (the doc: a quote that is not found is a matter for review, not a lost verdict). Returns
        the located spans, whether any was re-anchored, and how many quotes were not found."""
        located: list[Any] = []
        reanchored = False
        missing = 0
        for quote in quotes:
            try:
                spans, moved = self._accept_citations(request, (quote_citation(quote),))
            except MalformedResponseError:
                missing += 1
                continue
            located.extend(spans)
            reanchored = reanchored or moved
        return merged_citations(tuple(located), ()), reanchored, missing

    def _dispatch_docs_llm(self, request: ScoringRequest, judge: Any) -> ScoringResult:
        """`_dispatch_llm` for a `judge-prompt/7` run: the docs' prompt (the escalation judge's
        on an escalation seat), the docs' reply format, and the quotes located by their words.
        The strike budget, the temperature and output knobs and the outage taxonomy are
        `_dispatch_llm`'s exactly; there is no fallback verdict on any path (NFR-JUDGE-05)."""
        payload = judge_payload(request, escalation=self._escalation, layout=self._layout)
        params = SamplingParams(
            temperature=_env_float(TEMPERATURE_ENV, JUDGE_TEMPERATURE, low=0.0, high=2.0),
            max_tokens=_env_int(MAX_OUTPUT_TOKENS_ENV, 0) or None,
        )
        budget = _env_int(MAX_ATTEMPTS_ENV, ORCH_MAX_ATTEMPTS)
        strikes: list[str] = []
        violations = 0
        last_error: Exception | None = None
        for attempt in range(1, budget + 1):
            try:
                with call_context(kind="ai_judge"):
                    completion = self._provider.complete(payload, judge, params)
                verdict = parse_judge_reply(completion.text, request)
            except (RateLimitedError, ProviderUnavailableError, BuildChangedError):
                self._record_contract_violations(request, judge, violations)
                raise
            except (ProviderError, ValueError) as error:
                last_error = error
                strikes.append(f"attempt {attempt}/{budget}: {error}")
                if isinstance(error, (MalformedResponseError, ValueError)):
                    violations += 1
                continue
            cited_spans, reanchored, missing = self._locate_quotes(request, verdict.quotes)
            self._record_contract_violations(request, judge, violations)
            flags = [f"review_reason:{reason}" for reason in verdict.review_reasons]
            if missing:
                flags.append("quote_not_located")
            return ScoringResult(
                work_id=request.work_id,
                judge_id=_judge_id_of(judge),
                band=verdict.band,
                band_ordinal=verdict.band_ordinal,
                self_confidence=verdict.self_confidence,
                cited_spans=cited_spans,
                uncited=not cited_spans,
                reanchored=reanchored,
                evidence_assessment=evidence_inventory(verdict, len(cited_spans), missing),
                # Evidence is sufficient when the reply's quotes were found in the answer, or
                # the band is the lowest, which needs no evidence.
                evidence_sufficient=bool(cited_spans) or verdict.lowest_band,
                resolved_build=completion.resolved_build,
                attempts=attempt,
                notes="; ".join(strikes) or None,
                prefix_bytes=sum(len(value.encode("utf-8")) for _name, value in payload.fields[:-1]),
                total_bytes=sum(len(value.encode("utf-8")) for _name, value in payload.fields),
                integrity_flags=tuple(flags),
                latency_ms=int(completion.latency_ms),
            )
        self._record_contract_violations(request, judge, violations)
        raise JudgmentError(
            f"judgment for {request.work_id[:12]} refused after {budget} attempt(s); "
            f"last refusal: {last_error}. No fallback verdict exists (NFR-JUDGE-05)."
        )

    # -- the decision-seat pre-screen (FR-JUDGE-30…34) -------------------------------------------

    def _unit_keys(self, work_id: str) -> dict[str, str]:
        cohort = _find_cohort(self._store, work_id)
        row = cohort.query(JUDGE_STATEMENTS["select_work_unit"], work_id=work_id)[0]
        return {"run_id": row["run_id"], "submission_id": row["submission_id"],
                "criterion_id": row["criterion_id"]}

    def _write_prescreen(self, request: ScoringRequest, engine: Any, outcome: str, *,
                         reason: str | None = None, decision: Any = None,
                         gate: float | None = None, argmax_band: str | None = None) -> None:
        """Record one pre-screen row per decision-seat unit (insert-or-ignore on the work id), in
        its own transaction before the LLM path or `persist` (FR-JUDGE-34). A worker without a
        store records nothing."""
        if self._store is None:
            return
        keys = self._unit_keys(request.work_id)
        answers = getattr(decision, "answers", None) or {}
        band = answers.get("band")
        sufficiency_p = (None if decision is None else _max_span_relevance(decision))
        cites = {key[len("cite_"):]: float(answer.p_true)
                 for key, answer in answers.items() if key.startswith("cite_")}
        cohort = _find_cohort(self._store, request.work_id)
        with cohort.transaction() as tx:
            guard_run_write(tx, work_id=request.work_id)
            tx.execute(
                JUDGE_STATEMENTS["insert_prescreen"],
                work_id=request.work_id,
                run_id=keys["run_id"], submission_id=keys["submission_id"],
                criterion_id=keys["criterion_id"],
                engine_build=(decision.resolved_build if decision is not None else engine.model.build_id),
                outcome=outcome, reason=reason,
                gate_confidence=gate,
                band_confidence=None if band is None else float(band.confidence),
                sufficiency_p=sufficiency_p,
                argmax_band=argmax_band,
                band_probabilities=None if band is None else json.dumps(list(band.probabilities)),
                band_score=None if band is None else float(band.score),
                cite_probabilities=None if band is None else json.dumps(cites, sort_keys=True),
                threshold=float(engine.confidence_threshold),
                tokens_in=None if decision is None else int(decision.tokens_in),
                latency_ms=None if decision is None else int(decision.latency_ms),
                cost=None if decision is None or decision.cost is None else str(decision.cost),
            )

    def _stored_prescreen(self, work_id: str) -> Any:
        if self._store is None:
            return None
        rows = _find_cohort(self._store, work_id).query(JUDGE_STATEMENTS["select_prescreen"], work_id=work_id)
        return rows[0] if rows else None

    @staticmethod
    def _decision_from_row(row: Any) -> Any:
        """Rebuild the accepted decision from its stored pre-screen row (FR-JUDGE-33), so a
        redelivered unit gives the same verdict without calling the engine again."""
        from types import MappingProxyType

        from aeh.prov import Decision as _Decision, NoulAnswer, ScoreAnswer

        probabilities = tuple(float(p) for p in json.loads(row["band_probabilities"]))
        answers: dict[str, Any] = {
            "band": ScoreAnswer(float(row["band_score"]), probabilities,
                                float(row["band_confidence"]), "reported"),
        }
        # Sufficiency is derived from the stored citation answers (owner decision,
        # 2026-12-07), so the rebuilt Decision carries the same `evidence_sufficient` the
        # first dispatch computed and the gate reaches the same verdict.
        for label, p in json.loads(row["cite_probabilities"] or "{}").items():
            answers[f"cite_{label}"] = NoulAnswer(float(p), float(p), "reported")
        return _Decision(MappingProxyType(answers), int(row["tokens_in"] or 0), 0,
                         int(row["latency_ms"] or 0), row["engine_build"], None)

    def _prescreen(self, request: ScoringRequest, engine: Any, judge: Any) -> "ScoringResult | str":
        """The decision seat's pre-screen. Returns the engine's verdict when the gate passes,
        otherwise the outcome name (`ineligible`, `below_gate`, `rejected` or `malformed`) for the
        LLM fallback to record. Engine outages (`RateLimitedError`, `ProviderUnavailableError`,
        `BuildChangedError`) are raised: an outage pauses the run and is never a fallback
        (FR-JUDGE-32, CT-JUDGE-25)."""
        from aeh.prov import DecisionRequestRejectedError

        judge_id = _judge_id_of(judge)
        stored = self._stored_prescreen(request.work_id)
        if stored is not None:  # FR-JUDGE-33: one engine sample per unit, ever
            if stored["outcome"] != "accepted":
                return stored["outcome"]
            outcome = gate_decision(self._decision_from_row(stored), request, engine, judge_id=judge_id)
            if not isinstance(outcome, Accepted):
                return "below_gate"
            try:
                # The same gate the first delivery passed (pure, so the same answer): the
                # redelivered verdict stores the same spans and the same `reanchored`.
                cited_spans, reanchored = self._accept_citations(request, outcome.result.cited_spans)
            except MalformedResponseError:
                return "below_gate"
            accepted = dataclasses.replace(outcome.result, cited_spans=cited_spans,
                                           reanchored=reanchored)
            confirmation = prescreen_confirmation(stored["reason"])
            if confirmation is not None:
                kind, _judge, _band = confirmation
                if kind != CONFIRMED_BY:
                    return UNCONFIRMED
                # The confirming judge's verified quotes were recorded with the confirmation,
                # so a redelivered unit stores the same citations the first delivery would.
                quoted = _confirmation_spans(stored["reason"])
                if quoted and self._merges_confirming_quotes():
                    return self._with_confirming_citations(
                        accepted, dataclasses.replace(accepted, cited_spans=quoted))
                return accepted
            return self._confirm(request, judge, accepted)
        capabilities = self._decision_provider.decision_capabilities(engine.model)
        layout = {"layout": True} if self._layout else {}
        if self._docs:
            layout["docs"] = True
        eligibility = decision_eligibility(request, engine, capabilities, **layout)
        if isinstance(eligibility, Ineligible):
            self._write_prescreen(request, engine, "ineligible", reason=eligibility.reason)
            return "ineligible"
        from aeh.prov import DecisionRequestError

        try:
            decision_req = decision_request(request, engine, **layout)
        except DecisionRequestError as error:
            # Design §3.3 error handling: a request that cannot be built is a harness defect,
            # a strike, surfaced as JudgmentError (the executor's strike path), never a fallback.
            raise JudgmentError(f"the decision request for {request.work_id[:12]} cannot be built: {error}") from error
        try:
            scan_decision_request(request, decision_req, docs=self._docs)
        except IsolationViolation:
            # The engine's request contract cannot carry this rubric (for example a band
            # named by a bare number). The LLM path is the designed fallback, not a pause.
            self._write_prescreen(request, engine, "ineligible", reason="isolation")
            return "ineligible"
        try:
            with call_context(kind="jev_decision"):
                decision = self._decision_provider.decide(decision_req, engine.model)
        except DecisionRequestError as error:
            raise JudgmentError(
                f"the decision request for {request.work_id[:12]} exceeds the engine's declared "
                f"limits: {error}") from error
        except DecisionRequestRejectedError:
            self._write_prescreen(request, engine, "rejected", reason="rejected")
            return "rejected"
        except MalformedResponseError:
            self._write_prescreen(request, engine, "malformed", reason="malformed")
            return "malformed"
        outcome = gate_decision(decision, request, engine, judge_id=judge_id)
        bands = _ordered_bands(request)
        top = max(range(len(bands)), key=lambda i: decision.answers["band"].probabilities[i])
        if isinstance(outcome, BelowGate):
            self._write_prescreen(request, engine, "below_gate", reason=outcome.reason,
                                  decision=decision, gate=outcome.gate, argmax_band=bands[top].band)
            return "below_gate"
        try:
            # FR-JUDGE-30/40: cited spans must be the document's own bytes (or re-anchor to
            # them) before the verdict exists.
            # Called here, in `_prescreen`, by name: the pre-screen's call is the one test seams
            # address by frame (`tests/support/jev_final_pipe.forge_citation_on`).
            cited_spans, reanchored = _refuse_unverified_citations(
                outcome.result.cited_spans, request, self._store, self._roster_name_of(request),
                question_id=self._question_id_of(request),
                **({"question_only": True} if self._question_only else {}))
        except MalformedResponseError:
            self._write_prescreen(request, engine, "below_gate", reason="citation_unverified",
                                  decision=decision, gate=outcome.gate, argmax_band=bands[top].band)
            return "below_gate"
        self._write_prescreen(request, engine, "accepted", decision=decision, gate=outcome.gate,
                              argmax_band=outcome.result.band)
        # FR-JUDGE-40 on the decision seat: re-anchored spans stored at their true offsets.
        accepted = dataclasses.replace(outcome.result, cited_spans=cited_spans,
                                       reanchored=reanchored)
        return self._confirm(request, judge, accepted)

    # -- FR-JUDGE-39: one LLM judge confirms a confident decision ---------------------------------

    def _jev_final_on_accept(self, request: ScoringRequest) -> bool:
        """The run's frozen FR-AGG-20 rule: read from the run row the unit belongs to (recorded at
        creation), so a resumed run confirms by the rule it started with. An engine-on row with
        no recorded value reads `True`, as M-ORCH's run handle does; the bound run config's value
        when there is no store, no row, or a row that froze no engine."""
        fallback = bool(getattr(self._run_config, "jev_final_on_accept", True))
        if self._store is None:
            return fallback
        try:
            keys = self._unit_keys(request.work_id)
            cohort = _find_cohort(self._store, request.work_id)
            rows = cohort.query(JUDGE_STATEMENTS["select_judge_run"], run_id=keys["run_id"])
        except (ValueError, IndexError, KeyError):
            return fallback
        if not rows:
            return fallback
        try:
            recorded = json.loads(rows[0]["provider_config"] or "{}")
        except (TypeError, ValueError):
            return fallback
        if not isinstance(recorded, dict) or "decision_engine" not in recorded:
            # The row froze no engine, so it froze no rule either: the bound config's.
            return fallback
        value = recorded.get("jev_final_on_accept")
        # An engine-on row with no recorded value (written before the rule) reads as the
        # default, exactly as the aggregate hook's run handle reads it
        # (`orch._jev_final_on_accept_of`), so the two never disagree.
        return value if isinstance(value, bool) else True

    def _confirm(self, request: ScoringRequest, judge: Any,
                 decision: ScoringResult) -> "ScoringResult | str":
        """FR-JUDGE-39. With the knob on, the seat's LLM judge answers the same unit with exactly
        the engine-off request (CT-JUDGE-22). Same band: the decision verdict stands, and the
        judge is recorded as `confirmed_by`. Different band: the judge's verdict is the unit's,
        marked `unconfirmed`, and takes the ordinary single-LLM path. A judge call that fails
        raises as any LLM-path unit does, so a decision is never final unconfirmed. Knob off:
        no confirmation call, and the decision verdict is provisional by FR-AGG-07."""
        if not self._jev_final_on_accept(request):
            return decision
        llm = self._dispatch_llm(request, judge)
        kind = CONFIRMED_BY if llm.band == decision.band else UNCONFIRMED_BY
        if kind == CONFIRMED_BY and "review_reason:injection_suspected" in llm.integrity_flags:
            # The judge saw text addressed to the marker. Agreement on the band does not make
            # that safe to settle unseen: the judge's own (capped) verdict takes the ordinary
            # single-LLM path, which widens the panel and keeps it out of auto-acceptance.
            kind = UNCONFIRMED_BY
        merge = kind == CONFIRMED_BY and self._merges_confirming_quotes()
        quoted = tuple(llm.cited_spans) if merge else ()
        if not self._record_confirmation(request, kind, _judge_id_of(judge), llm.band,
                                         confidence=getattr(llm, "self_confidence", None),
                                         quoted=quoted):
            # Another delivery of this unit recorded its confirmation first: that one decides.
            stored = self._stored_prescreen(request.work_id)
            recorded = prescreen_confirmation(stored["reason"]) if stored is not None else None
            if recorded is not None:
                kind = recorded[0]
                # The other delivery's judge decided; its quotes (not this judge's) are the
                # ones recorded, and only they may travel with the decision.
                quoted = (_confirmation_spans(stored["reason"]) if stored is not None else ())
                llm = dataclasses.replace(llm, cited_spans=quoted)
        if kind == CONFIRMED_BY:
            # The merge is limited to the question-scoped versions (`/5` on): there a quote
            # verifies only inside the unit's own answer. On an unscoped run a quote could
            # verify against the printed question text, so it is not carried over.
            return (self._with_confirming_citations(decision, llm)
                    if self._merges_confirming_quotes() else decision)
        return dataclasses.replace(llm, scoring_engine="llm", engine_build=llm.resolved_build,
                                   prescreen_outcome=UNCONFIRMED)

    def _merges_confirming_quotes(self) -> bool:
        """Whether a confirmed decision carries its judge's quotes: on the question-scoped
        versions (`/5` on), where a quote verifies only inside the unit's own answer."""
        return self._layout

    @staticmethod
    def _with_confirming_citations(decision: ScoringResult, llm: ScoringResult) -> ScoringResult:
        """The confirmed decision verdict carrying the confirming judge's verified citations as
        well as its own. Both graders gave this band; when the engine marked no span relevant,
        the judge's quotes — verified against the document at its own citation gate — are the
        evidence for it. Dropping them made every such cell look uncited, and FR-PIPE-28 then
        held a confident, agreed cell for review."""
        spans = merged_citations(tuple(decision.cited_spans), tuple(llm.cited_spans))
        if len(spans) == len(decision.cited_spans):
            return decision
        added = len(spans) - len(decision.cited_spans)
        return dataclasses.replace(
            decision, cited_spans=spans, uncited=not spans,
            evidence_assessment=(f"{decision.evidence_assessment}; confirming judge's verified "
                                 f"quotes added: {added}"),
            evidence_sufficient=bool(decision.evidence_sufficient or llm.evidence_sufficient),
            reanchored=bool(getattr(decision, "reanchored", False)
                            or getattr(llm, "reanchored", False)))

    def _record_confirmation(self, request: ScoringRequest, kind: str, judge_id: str,
                             band: str, *, confidence: float | None = None,
                             quoted: tuple = ()) -> bool:
        """Record the confirming judge and its band on the unit's accepted pre-screen row. False
        when another delivery recorded first (the row's `reason` was no longer NULL)."""
        if self._store is None:
            return True
        cohort = _find_cohort(self._store, request.work_id)
        entry: dict[str, Any] = {"judge_id": judge_id, "band": band}
        # The confirming judge's own confidence, when the result carries one (owner decision
        # 2026-12-09): the Student review explains a not-final cell by each grader's figure,
        # and this call is a grader. Optional in the record, so an older writer's shape and
        # every historical row stay valid — the screen says "not recorded" for those.
        if confidence is not None:
            entry["self_confidence"] = float(confidence)
        if quoted:
            # The judge's verified quotes, so a redelivered unit can carry them too.
            entry["cited_spans"] = [_span_document(span) for span in quoted]
        reason = json.dumps({kind: entry}, sort_keys=True)
        with cohort.transaction() as tx:
            guard_run_write(tx, work_id=request.work_id)
            tx.execute(JUDGE_STATEMENTS["record_prescreen_confirmation"],
                       work_id=request.work_id, reason=reason)
            return bool(int(tx.execute(ORCH_STATEMENTS["select_changes"])[0]["n"]))

    def _record_contract_violations(
        self, request: ScoringRequest, judge: Any, violations: int
    ) -> None:
        """Add this dispatch's response-contract violations to the run's count per (criterion,
        judge) (FR-JUDGE-21). Nothing is written when there are none, or when the worker has no
        store.

        The count is of violating **responses**, not of units: it accumulates on conflict, so
        a redelivered unit's fresh provider calls add their own refusals rather than replacing
        the earlier ones — the rate `judge_signals` reads is over what judges actually
        returned. A `ProseAssessmentError` amended under `FR-JUDGE-10` is a refused reply like
        any other and counts."""
        if not violations or self._store is None:
            return
        try:
            cohort = _find_cohort(self._store, request.work_id)
        except ValueError:
            return  # no ledger row to name the run by — nothing to attribute the count to
        rows = cohort.query(JUDGE_STATEMENTS["select_work_unit"], work_id=request.work_id)
        with self._store.durable().transaction() as tx:
            tx.execute(
                JUDGE_STATEMENTS["add_contract_violations"],
                run_id=rows[0]["run_id"],
                n=float(violations),
                criterion_id=request.criterion.criterion_id,
                judge_id=_judge_id_of(judge),
            )

    def persist(self, unit: Any, result: ScoringResult) -> None:
        """Write one verdict row and mark the unit done, in one guarded transaction.

        The verdict row is insert-or-ignore on `verdict_id = work_id`. It carries the band, the
        band's position in the declared set, the judge's own confidence, the cited spans, the
        sufficiency answer and the uncited mark, and never a score value (FR-JUDGE-11). Marking
        the unit done only applies to a leased or pending unit, in the same transaction, so running
        twice cannot write twice; if another completion landed first, its row stands."""
        if self._store is None:
            raise JudgmentError(
                "no store bound to this worker — persist writes through the store the "
                "constructor was given"
            )
        cohort = _find_cohort(self._store, result.work_id)
        # The identity dispatch actually used comes first (the result carries what the
        # provider call was addressed by); the unit's own naming next; the worker's
        # bound judge last — and a judge that names no build identity is a
        # `JudgmentError` here, not the orchestrator's escalation error: persist is
        # the judge boundary, and its failures are judgment failures.
        judge_id = (
            result.judge_id
            or _field_of(unit, "judge")
            or _field_of(unit, "judge_id")
        )
        if not judge_id:
            try:
                judge_id = _judge_id_of(self._judge)
            except Exception as error:
                raise JudgmentError(
                    f"persist cannot name the judge for {result.work_id[:12]}: {error}"
                ) from error
        with cohort.transaction() as tx:
            guard_run_write(tx, work_id=result.work_id)
            tx.execute(
                ORCH_STATEMENTS["mark_done"],
                work_id=result.work_id,
                done_ticks=lease_clock(self._store).ticks(),
            )
            won = int(tx.execute(ORCH_STATEMENTS["select_changes"])[0]["n"])
            if won:
                # The response contract, persisted (`CT-JUDGE-06`): the cited-span
                # inventory as a JSON array — `NULL` when the reply cited nothing, a
                # null being FR-JUDGE-12's uncited verdict, persisted and marked below,
                # never discarded (a discarded verdict would shrink a three-judge panel
                # to two, which FR-AGG-03 forbids) — plus the sufficiency answer and
                # the uncited mark. No points value is written anywhere: the verdict
                # carries a band and its ordinal, and the table has no points column
                # (FR-JUDGE-11).
                tx.execute(
                    JUDGE_STATEMENTS["insert_verdict"],
                    verdict_id=result.work_id,
                    work_id=result.work_id,
                    judge_id=judge_id,
                    band=result.band,
                    band_ordinal=int(result.band_ordinal),
                    self_confidence=float(result.self_confidence),
                    cited_spans=(
                        json.dumps(
                            [_span_document(span) for span in result.cited_spans],
                            sort_keys=True,
                        )
                        if result.cited_spans
                        else None
                    ),
                    evidence_sufficient=int(bool(result.evidence_sufficient)),
                    uncited=int(bool(result.uncited)),
                    # FR-JUDGE-40 (migration J1): whether any cited span was re-anchored.
                    reanchored=int(bool(getattr(result, "reanchored", False))),
                    evidence_assessment=result.evidence_assessment,
                    latency_ms=result.latency_ms,
                    # FR-JUDGE-35: provenance on every row this module writes.
                    scoring_engine=getattr(result, "scoring_engine", "llm") or "llm",
                    engine_build=getattr(result, "engine_build", None),
                )
