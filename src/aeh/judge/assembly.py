"""Assembling a scoring request from one work unit, with student names pseudonymized."""

from __future__ import annotations

import hashlib
import json
import os
import random
from typing import Any

from aeh.extract import document_bytes
from aeh.ingest import INGEST_STATEMENTS
from aeh.ingest.identity import pseudonymize_name, redact_identity_head
from aeh.orch import STAGE_EXTRACT, _cohort_keys_on_filesystem
from aeh.pkg import PackageCatalog, is_composite
from aeh.prov import PromptPayload

from .errors import CompositeUnitError
from .schema import JUDGE_STATEMENTS
from .settings import _EXEMPLAR_SEED_DEFAULT, EXEMPLAR_SEED_ENV
from .request import (
    BandView,
    CriterionView,
    DependencyEvidence,
    ExemplarView,
    QuestionView,
    ScoringRequest,
    SubmissionView,
)


# --- the fresh context: assembly from one unit (FR-JUDGE-02/05) ----------------------------------


def _field_of(unit: Any, key: str) -> Any:
    """Read one identity field of a work unit or an arm row: attribute access for a `WorkUnit`, key
    access for a mapping such as a `sqlite3.Row`. A missing field is None, not an error."""
    if hasattr(unit, key):
        value = getattr(unit, key)
        if not callable(value):
            return value
    try:
        return unit[key]
    except (KeyError, IndexError, TypeError):
        return None


def _current_document(store: Any, submission_id: str) -> Any:
    """The submission's current document row, found the same way `aeh.extract` finds it: the head
    of `select_document_head` over the cohort files (FR-ORCH-02)."""
    for key in _cohort_keys_on_filesystem(store):
        rows = store.cohort(key).query(
            INGEST_STATEMENTS["select_document_head"], submission_id=submission_id
        )
        if rows:
            return rows[-1]
    raise ValueError(
        f"submission {submission_id!r} has no document row in any cohort ledger — "
        f"the scorer cannot resolve the words for a submission that was never ingested"
    )


def _canonical_document_bytes(store: Any, submission_id: str, *,
                              work_id: str | None = None) -> "bytes | None":
    """The bytes of the submission's canonical document: the head document row's Markdown, or its
    blob when the column is empty, checked against its hash (the same rule as
    `aeh.extract.document_bytes`).

    Returns `None` on EVERY unresolvable shape — no store bound, no document row, a
    pairing that satisfies neither source, a read that raises — because the citation gate's
    reading of `None` is fail-closed (`FR-INTEG-01`): an unverifiable citation is
    indistinguishable from a forged one and both are refused. This resolves the
    CANONICAL document, never `request.submission_text` (§3.2's assembly pseudonymizes
    the transported copy; the extracted spans' offsets are the canonical document's —
    verifying against the transported copy could shift every offset and refuse a
    legal citation)."""
    if store is None:
        return None
    try:
        if work_id is None:
            head = _current_document(store, submission_id)
        else:
            from aeh.extract.assembly import pinned_document

            from aeh.ingest.layout_text import OcrLayoutError, REGION_OPEN

            cohort = _find_cohort(store, work_id)
            run_id = cohort.query(JUDGE_STATEMENTS["select_work_unit"], work_id=work_id)[0]["run_id"]
            try:
                head = pinned_document(cohort, run_id, submission_id)
            except OcrLayoutError:
                # The worker's own rule (`ScoringWorker.assemble`): a plain (text-layer or
                # synthetic) document has no pinned scope to lose, so the judge read it whole
                # and its citations verify against it. A region-marked one stays unresolved.
                raw = document_bytes(store, _current_document(store, submission_id))
                return None if REGION_OPEN.encode("utf-8") in raw else raw
        return document_bytes(store, head)
    except Exception:
        return None


def _find_cohort(store: Any, work_id: str) -> Any:
    """The cohort handle that holds this `work_id`, found by walking the cohort files (FR-ORCH-02).
    """
    for key in _cohort_keys_on_filesystem(store):
        cohort = store.cohort(key)
        rows = cohort.query(
            JUDGE_STATEMENTS["select_work_unit"], work_id=work_id
        )
        if rows:
            return cohort
    raise ValueError(
        f"work unit {work_id[:12]} does not exist in any cohort ledger — scoring a "
        f"unit the ledger does not hold would write a verdict with no work-unit row "
        f"beneath it"
    )


def _pseudonymize(text: str, name: Any, ref: Any) -> str:
    """Replace every occurrence of the student's roster name in submission text with the student's
    pseudonym (design §3.2). The replacement itself is the ingest module's `pseudonymize_name`
    (#593) — the same rule `M-EXTRACT`'s assembler applies, one definition for one boundary —
    because a name the student wrote on the paper reaches this stage inside the stored
    transcript, not only the roster. A unit with no name, which includes every unit the roster
    does not name, passes through unchanged."""
    return pseudonymize_name(text, name, ref)


def _pseudonymized_spans(spans: tuple, name: Any, ref: Any) -> tuple:
    """The same name replacement over evidence spans (NFR-PROV-08). A span is an exact slice of the
    submission, so a name the student wrote appears in its `text`. Only `text` changes: the offsets
    still point into the stored document, and the citation check accepts a span of this form
    through `_verifies_as_pseudonymized`. A span without the name is passed on as the same object.
    """
    out = []
    for span in spans:
        text = span.get("text") if isinstance(span, dict) else None
        if isinstance(text, str):
            clean = _pseudonymize(text, name, ref)
            if clean is not text:
                span = {**span, "text": clean}
        out.append(span)
    return tuple(out)


def _ordered_exemplars(
    exemplars: tuple[ExemplarView, ...], *, question_id: str, criterion_id: str
) -> tuple[ExemplarView, ...]:
    """The worked examples in presentation order: a permutation seeded by (question, criterion) and
    the `HARNESS_JUDGE_EXEMPLAR_SEED` salt (FR-JUDGE-08).

    Fixed WITHIN a (judge, question, criterion) batch — every submission in the batch
    renders the same exemplar bytes, which is what keeps the invariant prefix one
    value across the batch (`FR-JUDGE-06`) — and differing ACROSS batches, so no
    position bias survives from one criterion's rubric to the next. The salt is read
    at call time (the third seam) and the catalog's exemplar-id order is the
    permutation's base, so an unset salt is still deterministic and a fixture
    recording reproduces exactly."""
    if len(exemplars) < 2:
        return exemplars
    salt = os.environ.get(EXEMPLAR_SEED_ENV) or _EXEMPLAR_SEED_DEFAULT
    digest = hashlib.sha256(
        f"{salt}|{question_id}|{criterion_id}".encode("utf-8")
    ).digest()
    ordered = list(exemplars)
    random.Random(digest).shuffle(ordered)
    return tuple(ordered)


def _refuse_composite(row: Any, criterion_id: str) -> None:
    """FR-JUDGE-38's last line: a composite criterion never reaches a judge. Enumeration emits
    no composite unit, so this fires only on a corrupted ledger — before any transport call."""
    if is_composite(row):
        raise CompositeUnitError(
            f"work unit names composite (evidence_sum) criterion {criterion_id!r}: a "
            "composite is never a score unit, only its aspect criteria are (FR-JUDGE-38)"
        )


def _rubric_of(
    store: Any, run_row: Any, criterion_id: str
) -> tuple[CriterionView, QuestionView]:
    """The criterion's rubric as the request carries it, read through `PackageCatalog`: its wording
    (the question's prompt text), its declared bands as names, ordinals and descriptors, and its
    worked examples in presentation order (FR-JUDGE-08). A band's score value never leaves the package
    tier."""
    package_id = run_row["package_id"]
    version = run_row["package_version_id"]
    catalog = PackageCatalog(
        store.package(package_id), package_id=package_id, blobs=store.blobs()
    )
    question_id = ""
    for row in catalog.criteria(version):
        if row.get("criterion_id") == criterion_id:
            _refuse_composite(row, criterion_id)
            question_id = str(row.get("question_id") or "")
            break
    bands = tuple(
        BandView(
            band=str(row["band"]),
            ordinal=int(row["ordinal"]),
            descriptor=str(row.get("descriptor") or ""),
        )
        for row in catalog.bands(criterion_id)
    )
    exemplars = _ordered_exemplars(
        tuple(
            ExemplarView(
                exemplar_id=str(row.get("exemplar_id") or ""),
                band=str(row.get("band") or ""),
                text=catalog.blob_text(row.get("blob_hash")),
            )
            for row in catalog.exemplars(version)
            if str(row.get("criterion_id") or "") == criterion_id
        ),
        question_id=question_id,
        criterion_id=criterion_id,
    )
    prompt_text = ""
    reference_solution = ""
    if question_id:
        for row in catalog.questions(version):
            if str(row.get("question_id") or "") == question_id:
                prompt_text = str(row.get("prompt_text") or "")
                reference_solution = str(row.get("reference_solution") or "")
                break
    return CriterionView(
        criterion_id=criterion_id,
        text=prompt_text,
        bands=bands,
        exemplars=exemplars,
    ), QuestionView(
        prompt_text=prompt_text,
        reference_solution=reference_solution,
    )


#: What `_unit_question_id` answers when a bound store cannot say which question the unit's
#: criterion belongs to (no ledger row, no run row, the criterion missing from the package
#: version, a read that raised). The citation gate reads it as an EMPTY region: nothing
#: relocates, so an unresolved scope narrows the search and never widens it to the document
#: (D7, ADR-63). It contains a space, so it can never be a real question id (a region header's
#: `question_id=` value is one whitespace-free token).
UNRESOLVED_QUESTION = "<unresolved question>"


def _unit_question_id(store: Any, work_id: str, criterion_id: str) -> "str | None":
    """The question the unit's criterion belongs to, read the way `_rubric_of` reads it: `""` for
    a criterion the package declares with no question (it grades the submission directly), None
    with no store bound, and `UNRESOLVED_QUESTION` when a bound store cannot resolve it. The
    citation gate scopes relocation to that question's answer region (ADR-63); the request
    itself never carries it (the whitelist is closed)."""
    if store is None:
        return None
    try:
        cohort = _find_cohort(store, work_id)
        run_id = cohort.query(JUDGE_STATEMENTS["select_work_unit"], work_id=work_id)[0]["run_id"]
        run_rows = cohort.query(JUDGE_STATEMENTS["select_judge_run"], run_id=run_id)
        if not run_rows:
            return UNRESOLVED_QUESTION
        package_id = run_rows[0]["package_id"]
        catalog = PackageCatalog(store.package(package_id), package_id=package_id)
        for row in catalog.criteria(run_rows[0]["package_version_id"]):
            if row.get("criterion_id") == criterion_id:
                return str(row.get("question_id") or "")
        return UNRESOLVED_QUESTION
    except Exception:
        return UNRESOLVED_QUESTION


def _evidence_spans(cohort: Any, run_id: str, submission_id: str, criterion_id: str,
                    *, document_id: str | None = None) -> tuple:
    """The spans extracted for one (run, submission, criterion). Extraction has no judge dimension
    (FR-EXTRACT-02), so every judge on the panel reads exactly the same evidence (CT-EXTRACT-03).
    Identical spans are collapsed to one (same offsets and text): the two extraction families
    routinely return the same excerpt, and the decision request would otherwise offer it as
    `[span a]` and `[span b]` — a split that only muddied the engine's evidence answers (owner
    observation, 2026-12-07). Order is preserved; the first occurrence wins."""
    rows = cohort.query(
        JUDGE_STATEMENTS["select_judge_run_evidence"],
        run_id=run_id,
        submission_id=submission_id,
        criterion_id=criterion_id,
        stage=STAGE_EXTRACT,
    )
    spans: list[Any] = []
    for row in rows:
        if row["payload"] is None or (document_id is not None and row["document_id"] != document_id):
            continue
        payload = json.loads(bytes(row["payload"]).decode("utf-8"))
        spans.extend(payload.get("spans", ()))
    unique: list[Any] = []
    seen: set[tuple] = set()
    for span in spans:
        if not isinstance(span, dict):
            unique.append(span)
            continue
        key = (span.get("start"), span.get("end"), span.get("text"))
        if key in seen:
            continue
        seen.add(key)
        unique.append(span)
    return tuple(unique)


def assemble(unit: Any, *, store: Any = None, layout: bool = False,
             question_only: bool = False) -> ScoringRequest:
    """Build the `ScoringRequest` for one work unit: exactly one criterion and one submission, in a
    context built from nothing else (FR-JUDGE-02, FR-JUDGE-05, design §3.10).

    This is BOTH the design's pure method and the contract door (`docs/code-notes/judge.md`'s
    first disclosed interpretation): a shipped `WorkUnit` in, a `ScoringRequest` out —
    no provider call, no store write, no clock read. The `store=` keyword is the
    `M-EXTRACT` disclosure verbatim: the lease resolves identities, the assembler the
    words and the rubric. With NO store the door still assembles — the pure door builds
    the request from what the unit carries, and the contract cases' arm rows (stripped
    to identity: `work_id`, `judge_id`, at most `submission_id`) assemble with the
    rubric views empty, which is exactly what makes the panel's payloads
    byte-identical: the ids are the only per-arm bytes, and the render carries
    none of them. An arm with no submission text assembles an EMPTY one — the honest
    rendering of "nothing was handed over", and the distinguishability CT-EXTRACT-08
    asserts is the ids'.

    Two disclosed readings, both test-pinned: the pseudonymous ref travels inside the
    pseudonymized submission text (§3.2's mechanism, and what the TC-JUDGE-20 scan
    verifies) rather than on the view's own slot at the pure door — the slot fills at
    the store door, where the lease's identity is resolved; and a unit that still
    carries `student_name` has it replaced with the ref before the request exists — in
    the transcript and in every evidence span's text, the dependency parents' included
    (#593).
    """
    work_id = _field_of(unit, "work_id")
    if not isinstance(work_id, str) or not work_id:
        raise TypeError(
            f"assemble needs a work unit carrying work_id (a work unit or an arm row "
            f"with an identity); got {type(unit).__name__}"
        )
    submission_id = _field_of(unit, "submission_id") or ""
    criterion_id = _field_of(unit, "criterion_id") or ""
    student_ref = _field_of(unit, "student_ref") or ""
    student_name = _field_of(unit, "student_name")
    transcript = _field_of(unit, "submission_text")
    run_id = _field_of(unit, "run_id")

    criterion: CriterionView = CriterionView(criterion_id=str(criterion_id), text="")
    question = QuestionView(prompt_text="", reference_solution="")
    evidence: tuple = ()
    dependency_evidence: tuple = ()
    # The view's ref slot starts empty — the pure door's arm rows must carry no
    # identity bytes beyond the ids (TC-JUDGE-05's leaf scan runs over exactly this
    # shape). It fills below, on the store door only.
    view_ref = ""
    document_id = None
    scope: tuple[tuple[int, int], ...] | None = None
    raw = b""

    if question_only and store is None:
        from aeh.ingest.layout_text import OcrLayoutError

        raise OcrLayoutError("Question-scoped grading needs a pinned paper and question.")
    if store is not None:
        # The lease resolved the identity (the claim select carries `student_ref`,
        # orch.py's work-unit claim) — the store door is where the view's slot fills.
        view_ref = str(student_ref)
        cohort = _find_cohort(store, work_id)
        if transcript is None and not question_only:
            head = _current_document(store, submission_id)
            transcript = document_bytes(store, head).decode("utf-8")
        if run_id is None:
            run_id = cohort.query(
                JUDGE_STATEMENTS["select_work_unit"], work_id=work_id
            )[0]["run_id"]
        if question_only:
            from aeh.extract.assembly import pinned_document
            from aeh.ingest.layout_text import project_ocr

            head = pinned_document(cohort, str(run_id), str(submission_id))
            document_id = str(head["document_id"])
            raw = document_bytes(store, head)
            question_id = _unit_question_id(store, work_id, str(criterion_id))
            from aeh.ingest.layout_text import REGION_OPEN

            if REGION_OPEN.encode("utf-8") in raw:
                view = project_ocr(raw.decode("utf-8"), question_id=question_id or "")
                transcript, scope = view.text, view.canonical_ranges()
            else:
                # A plain (text-layer or synthetic) pinned answer has no question regions to
                # project: the whole pinned document is the answer, as extraction reads it
                # (`extract/worker.py`). Projecting it would hand the judge an empty answer.
                transcript, scope = raw.decode("utf-8"), ((0, len(raw)),)
        run_rows = cohort.query(JUDGE_STATEMENTS["select_judge_run"], run_id=run_id)
        if run_rows:
            criterion, question = _rubric_of(store, run_rows[0], str(criterion_id))
            evidence = _evidence_spans(cohort, str(run_id), str(submission_id), str(criterion_id),
                                       document_id=document_id)
            # One evidence query per dependency parent: the spans are read once and
            # carried, or the parent is dropped when extraction wrote none for it (a
            # parent with no evidence contributes nothing — no entry, never a guess).
            parent_spans = (
                (str(parent), _evidence_spans(
                    cohort, str(run_id), str(submission_id), str(parent), document_id=document_id))
                for parent in _dependency_parents(store, run_rows[0], str(criterion_id))
            )
            dependency_evidence = tuple(
                DependencyEvidence(criterion_id=cid, spans=spans)
                for cid, spans in parent_spans
                if spans
            )
    if not isinstance(transcript, str):
        # The pure door's arm rows carry no words: an empty submission is what the
        # identity-only row honestly renders (the contract door's disclosed reading).
        transcript = ""

    if scope is not None:
        from aeh.integ import verify_span

        def allowed(span: Any) -> bool:
            return (verify_span(raw, span) and any(lo <= span["start"] < span["end"] <= hi
                                                  for lo, hi in scope))

        evidence = tuple(span for span in evidence if allowed(span))
        # A declared parent's evidence is approved on its own question; scoping it to the
        # child's answer would silently drop legitimate cross-question dependency evidence
        # and leave child scoring waiting on a parent it can never use. Keep only spans
        # that still resolve against this paper's bytes.
        dependency_evidence = tuple(
            DependencyEvidence(criterion_id=entry.criterion_id,
                               spans=tuple(span for span in entry.spans
                                           if verify_span(raw, span)))
            for entry in dependency_evidence
            if (spans := tuple(span for span in entry.spans if verify_span(raw, span)))
        )
    if layout and not question_only:
        from aeh.ingest.layout_text import clean_ocr_text

        transcript = clean_ocr_text(transcript)
    transcript = _pseudonymize(transcript, student_name, student_ref)
    # The paper's `Student:` head carries the written name (#620, ADR-38), which no roster
    # string match is guaranteed to catch (case, accents, order): the head's value becomes the
    # ref — what it held before names — or a placeholder (NFR-PROV-04, CT-INGEST-23).
    transcript = redact_identity_head(transcript, str(student_ref) or None)
    evidence = _pseudonymized_spans(evidence, student_name, student_ref)
    dependency_evidence = tuple(
        DependencyEvidence(
            criterion_id=entry.criterion_id,
            spans=_pseudonymized_spans(entry.spans, student_name, student_ref),
        )
        for entry in dependency_evidence
    )
    return ScoringRequest(
        work_id=work_id,
        criterion=criterion,
        question=question,
        evidence=evidence,
        dependency_evidence=dependency_evidence,
        submission=SubmissionView(
            submission_id=str(submission_id), student_ref=view_ref
        ),
        submission_text=transcript,
    )


def _dependency_parents(store: Any, run_row: Any, criterion_id: str) -> tuple:
    """The criterion's declared parents, from the package's dependency graph. The orchestrator's
    topological order guarantees their evidence exists (CT-ORCH-05); this reads the graph, never a
    verdict."""
    package_id = run_row["package_id"]
    catalog = PackageCatalog(store.package(package_id), package_id=package_id)
    graph = catalog.dependency_graph(run_row["package_version_id"])
    return tuple(graph.get(criterion_id, ()))


def assemble_prompt(
    submission_id: str, criterion_id: str, *, rerun: bool = False
) -> PromptPayload:
    """The prompt that re-running one (submission, criterion) unit would build, looked up by ids
    alone. Used by review re-runs (CT-REVIEW-14).

    This is the second assembly door the rerun case's contract names — `assemble` is
    the unit-keyed door (the orchestrator's lease drives it); this one is id-keyed, so
    a reviewer-side caller can name the pair without holding the leased unit. It
    renders the live `judge-prompt/7` prompt (`docs_prompts.judge_payload`) over the pure
    door's shape: the rubric views empty and the submission text empty, because an id carries
    no words — the words join through the store-backed `assemble` when the review
    wiring (#108/#109) resolves the unit's run.

    The `rerun` flag changes NO bytes, and that is the point (`FR-REVIEW-17`, R15): a
    re-run assembles the same fresh context a first judgment got, because the
    whitelist schema has no field a teacher's label could ride and the render carries
    no ids. Nothing a teacher records here is merely filtered out — it is
    unrepresentable.
    """
    if not isinstance(submission_id, str) or not submission_id:
        raise TypeError(
            f"assemble_prompt needs a submission_id (a non-empty string), got "
            f"{submission_id!r}"
        )
    if not isinstance(criterion_id, str) or not criterion_id:
        raise TypeError(
            f"assemble_prompt needs a criterion_id (a non-empty string), got "
            f"{criterion_id!r}"
        )
    request = ScoringRequest(
        # A synthesized identity for the id-keyed door: the render carries no ids, so
        # the work_id's exact value never reaches the prompt — it only satisfies the
        # whitelist's attribution requirement.
        work_id=f"rerun:{submission_id}:{criterion_id}",
        criterion=CriterionView(criterion_id=criterion_id, text=""),
        question=QuestionView(prompt_text="", reference_solution=""),
        evidence=(),
        dependency_evidence=(),
        submission=SubmissionView(
            submission_id=submission_id, student_ref=""
        ),
        submission_text="",
    )
    from .docs_prompts import judge_payload

    return judge_payload(request)
