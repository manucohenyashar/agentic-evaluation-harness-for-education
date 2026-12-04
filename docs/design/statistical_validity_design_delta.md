# Detailed Design Delta: Statistical Validity — marks the teacher can trust, and the evidence shown

**Source:**
- `docs/statistical-validity-gap-analysis.md` (SV-01 … SV-22), including two live OpenRouter runs on
  2026-11-13 (Run A: one judge + Jev; Run B: three-family panel), evidence in
  `scratchpad/stat-validity-2026-11-13/`.
- `docs/statistical-validity-roadmap.md` (Phases 0–4, workstreams W0.1 … W4.3, the teacher-journey
  check in its §7.0).
- The user's decisions D1–D5 of 2026-11-13 (§9), recorded here as decided, not proposed.
- `docs/design/console_clarity_design_delta.md` v1.15-delta r6, on top of which this applies.
- **r2:** the 2026-11-14 re-audit of the problem statement and HLD
  (`docs/agentic-evaluation-harness-for-education.md` §0–§13, R1–R74) against `detailed-design.md`,
  the SPA (`ui/src`) and `src/aeh` at `b90a1f8`, asked for after SV-01…22 showed that parts had been
  built and the composition the teacher depends on had not. It found twelve further gaps (SV-23…34,
  §1 and §3.7): the HLD's review queue, whole-grade sample, grade ranges, provenance footer and
  operator crops exist in the modules and on the legacy pages but not in the console the teacher
  uses; drafted rubrics may carry bands with no descriptor and no recorded scoring-model
  confirmation; and the offline profile has never called a local model and sends a model name no
  local server accepts.

**Code baseline validated against:** `main` @ `b90a1f8`.
**Version:** 1.16-delta r2  **Date:** 2026-11-14  **Status:** Draft — design only; nothing here is
implemented yet.

## Revision history

| Version | Date | Change | Author |
|---|---|---|---|
| 1.16-delta | 2026-11-13 | **Statistical validity.** Quote-anchored judge citations and aligned extraction spans, so citing verdicts survive (FR-JUDGE-40…42, FR-INTEG-13/14, FR-EXTRACT-14); checklist parts default to atomic (FR-PKG-29, FR-UI-37); holistic auto-accept harder, not never, with the aggregation constants as frozen knobs (FR-AGG-21…23, FR-CONF-38); a panel live profile (FR-CONF-39); blind labels with their real identity and scope, and the blind marked from the answer, drafts until Finish, blind first (FR-REVIEW-25…30); routing arms aligned and promotion composed into the administration, on draw close only (FR-STATS-30…36, FR-PIPE-20/21); purge of a graded class (FR-STORE-22); the validity read, the results agreement block, the comparison and the package record (FR-CONSOLE-80…90, FR-UI-38…46); the teacher's marked examples as a setup step through M-CALIB (FR-SETUP-20/21, FR-CALIB-16…19); chance-corrected conformance and the live validity check (FR-CONFORM-19/20); the help (FR-HELP-08). ADR-54…59. **Five migrations** (§7). | `/detailed-design-generator`, from the gap analysis and roadmap |
| 1.16-delta r2 | 2026-11-14 | **The rest of the teacher's day, and the offline profile** (HLD re-audit, SV-23…34, §3.7). The SPA review queue becomes the HLD's budgeted, ranked queue with group actions (FR-CONSOLE-91/92, FR-UI-47); feedback before the mark on the student page (FR-UI-48); the whole-grade sample offered (FR-CONSOLE-93, FR-UI-49); grades as ranges where provisional lines could cross a boundary, and finalization names that count (FR-CONSOLE-94, FR-UI-50); every grade view names its test version and grader (FR-UI-51); the monitor's criterion/judge position (FR-CONSOLE-95, FR-UI-52); crops on Parked (FR-CONSOLE-96, FR-UI-53); every judged band carries a descriptor and the scoring model is confirmed and recorded (FR-AUTHOR-33/34, FR-PKG-30, FR-UI-54); the local server is addressed by the name it serves, and the offline path is exercised on the dev box and air-gapped on recordings (FR-CONF-40, FR-PROV-47, FR-CONFORM-21, FR-PIPE-22); page reading priced and capped, retention checked before dispatch (FR-CONSOLE-97, FR-PROV-48); help (FR-HELP-09). OQ-1 and OQ-2 of the test plan resolved as D6/D7 (ADR-62/63), pending the user's confirmation. ADR-60…63. **One migration** added (P3). | `/detailed-design-generator`, from the HLD re-audit |

---

## 1. What is wrong, and where

Every row was reproduced at `b90a1f8` or observed live on 2026-11-13. "Cause" names where it
happens so the fix lands there.

| # | Gap | Cause | Fixed by |
|---|---|---|---|
| SV-11 | Every judge reply that cites evidence is refused at verification: 94 of 100 replies in Run A, 365 of 409 in Run B. All 48 surviving verdicts are uncited. The strong paper is never graded, and every Jev-accepted cell dies at the confirming judge | The prompt declares `cited_spans` as `[{"start", "end"}]` (`judge/prompt.py:91`, since `a56e74c`, 2026-10-10). The verifier needs `text` (`verify_span`: `raw[start:end] == text.encode()`), and `_span_item` returns `None` without it. The recorded fixtures carry `text`, so the offline suite stayed green. Separately, the first extracted span for E7-002/C1a starts inside the region comment (`untrusted_content=1 -->Tomas lights`) | FR-JUDGE-40…42, FR-INTEG-13/14, FR-EXTRACT-14 |
| SV-16 | Confidence is effectively constant (0.25 on 10 of 11 cells); a holistic cell can never auto-accept | `sufficiency_flag` cap on every cell (judges set `evidence_sufficient=false` on 33 of 42 verdicts, all uncited); holistic max = α × 0.85 < 0.90 | FR-JUDGE-40 (then re-measure, FR-AGG-23), FR-AGG-22 |
| SV-14 | Every CLI- or console-built line is holistic | `pipeline/packages.py:442` `or "holistic"`; `author/spec.py` writes no `scoring` | FR-PKG-29 |
| SV-05 | The shipped live profile (one judge) cannot produce agreement | `live-test.dev-ci.toml` | FR-CONF-39 |
| SV-01 | Nothing computes or records system-vs-teacher agreement | `ValidationStats.promote` (`stats/promotion.py:117`) has no production caller | FR-PIPE-21, FR-REVIEW-30, FR-STATS-32/33 |
| SV-12 | Blind labels are mis-keyed: `run_id` holds the cohort, `student_ref` the submission id; `origin` falls back to `"escalation"` (`review/blind.py:350`); scope columns are NULL | the console blind effect (`console/effects.py:412-445`) and the label writer | FR-REVIEW-25 |
| SV-17 | Routing-policy validity is empty by construction | `ROUTING_POLICY_ARM_SOURCES` (`stats/settings.py:72-75`) expects `reviewed`/`auto`; labels carry `provisional`/`queued` | FR-STATS-30 |
| SV-13 | A graded class cannot be purged | purge precondition never satisfiable (no promotion); written-ahead entry keyed on non-existent `aeh.stats:promote_cohort` (`tests/support/impl.py:1332-1336`) | FR-STORE-22 |
| SV-07 | The anomaly baseline is never written | follows SV-01 | FR-STATS-34 |
| SV-15 | `n = 1` reports `no_blind_labels`; the blind action reports `rows_written: 0`; the legacy rollup names a population by run id | `stats/agreement.py:332-339`; `console/effects.py` | FR-STATS-31, FR-CONSOLE-89 |
| SV-02 | The SPA has no agreement read or block | only the legacy `/runs/{id}/rollup` renders FR-CONSOLE-10/24 | FR-CONSOLE-80, FR-UI-38 |
| SV-06, SV-19 | The blind sample is a link inside Review, reached after the results | `Review.tsx:44`; nothing at run start or completion | FR-CONSOLE-82, FR-UI-39 |
| SV-18 | The blind seat shows no answer and no level descriptions; the answer is readable only on the student page, beside the system's mark. Each choice submits at once; `actor: "operator"` | `BlindSample.tsx`; `console/screen_reads.py:444-499` | FR-REVIEW-26…28, FR-CONSOLE-83, FR-UI-40/41 |
| SV-10 | A hard-coded κ = 0.63 ships in production code | `STANDING_AGREEMENT_FIGURE` (`console/vocabulary.py:447`) | FR-CONSOLE-85 |
| SV-21 | No screen shows a test's cumulative record | — | FR-STATS-35, FR-CONSOLE-84, FR-UI-43 |
| SV-20 | "Mark 10 to 15 calibration papers" has no SPA surface; the census reports it implemented; M-CALIB has no caller; the setup seam stores document ids only | FR-SETUP-15 ("store … without using them"); `console/surfaces.py:380`; `setup/keys_and_policy.py:314` | FR-SETUP-20/21, FR-CALIB-16…19, FR-CONSOLE-86/87, FR-UI-44/45 |
| SV-03 | Jev-final is unmeasured | FR-STATS-26/27/29 have no caller (SV-01) and no screen | FR-STATS-32, FR-CONSOLE-88, FR-UI-46 |
| SV-08 | Conformance reports raw agreement | `conform/decision.py:130-182`, `conform/live_acceptance.py:400-448` | FR-CONFORM-19 |
| SV-09 | The MVVP is never scheduled | `run_mvvp` has no trigger | FR-STATS-36 |
| SV-22 | The teacher guide promises a figure never shown; stale B1–B5 warning | `docs/teacher-guide-how-grading-works.md:203,260` | FR-HELP-08 |
| SV-23 | **The teacher's review queue is a read-only list.** The SPA screen (`ui/src/screens/Review.tsx`) shows flagged count, residual and a list of names; no minute budget (R12, FR-REVIEW-01), no ranking shown, no "why flagged", no accept / change / skip, no group action (FR-REVIEW-05, FR-CONSOLE-14). The budgeted, ranked, grouped queue exists in M-REVIEW (`review/service.py: build_queue`, `_group_identical`) and on the legacy S9 page the teacher never opens. The only edit path is the student page's override form, one answer at a time (UAT-13 step 9 records the same) | `review_queue_read` (`console/screen_reads.py:414`) serves `shown` without rank, reason, group or budget; the SPA posts no `review action` from the queue | FR-CONSOLE-91/92, FR-UI-47, NFR-UI-06 |
| SV-24 | The whole-grade sample (§7.9, FR-REVIEW-14) has no SPA screen and is never offered | `ReviewService.whole_grade_sample` (`review/blind.py:161`) has no console read; the legacy S10 is fixed text | FR-CONSOLE-93, FR-UI-49 |
| SV-25 | A grade that provisional lines could move across a boundary is shown as a point, not a range (R58), and "Approve all grades" names the unchecked count but not how many could move a grade | `FR-GRADE-05` computes `boundary_at_risk`, `score_low/high`; the results read (`screen_reads.py:1014`) serves only `not_final_questions`; `Results.tsx:187-215` | FR-CONSOLE-94, FR-UI-50 |
| SV-26 | No SPA grade view names the test version, rubric version or grader that produced the grade (R66, inv. 4); FR-CONSOLE-09 is met only on the legacy pages | `StudentDetail.tsx` shows the graders' trail behind an expander and no version or profile; `Results.tsx` names the version only inside the finalize dialog | FR-UI-51 |
| SV-27 | The student page shows the band first, then the justification, the quotes, and the feedback last (inv. 10, §5.9: narrative first, mark secondary) | `StudentDetail.tsx:24-70, 281` | FR-UI-48 |
| SV-28 | The monitor shows totals and an estimate, never "criterion 8 of 12, judge 2 of 3" (R63) | `Monitor.tsx` fields: done, pending, escalation rate, estimated completion | FR-CONSOLE-95, FR-UI-52 |
| SV-29 | The operator resolves a doubled tick or an unreadable mark from a note, without the crop (R46, R54; FR-CONSOLE-29 is met on legacy S8 only) | `parked_read` (`console/spa_reads.py:902`) and `Parked.tsx` carry no crop; live walk 05 step 3 says "write which tick you read in the note" | FR-CONSOLE-96, FR-UI-53 |
| SV-30 | A drafted judged band may carry **no descriptor**, so the judge is asked to pick among bare names (R40: every band states what a response in it does); nothing checks a descriptor for evaluative vocabulary (§5.10, §7.7 "state what it does, not how good it is") | `author/rubric.py:52` ("Omit descriptor when the teacher gives none"); `judge/prompt.py:132` renders the bare name; no `evaluative` check in `author`, `setup` or `pkg` | FR-AUTHOR-33/34, CT-AUTHOR-28 |
| SV-31 | On the authoring path the scoring model is taken by default (FR-PKG-29) and shown (FR-UI-37) but never **confirmed by the teacher nor recorded as confirmed** (R49: an explicit, recorded determination confirmed by the teacher). M-SETUP's classifier and `criterion_derivation.confirmed_by` apply only to the legacy setup path and the `general` method | `author/spec.py` writes no determination; `pkg/schema.py:817-824` | FR-PKG-30, FR-UI-54 |
| SV-32 | **The offline profile has never graded anything.** `LocalServerProvider` sends the whole weights-path `build_id` as the request's `model`, which Ollama, llama.cpp and vLLM do not accept; the deployment tutorial says so (§6.5–6.6: "not tried against a real server"); TC-PROV-19 has never executed; the air-gapped journey (#392) is parked. R1 and R28/R29 make both profiles first-class, and §0.7 warns that the local path is the under-exercised one deployed where there is no IT support | `prov/live.py:161` (`wire_model` exists only for OpenRouter); no `served_as` in `ModelRef` (`conf/model_ref.py:76`) | FR-CONF-40, FR-PROV-47, FR-CONFORM-21, FR-PIPE-22, NFR-PROV-12 |
| SV-33 | Page reading runs before a run exists and is counted against no ceiling (R5); zero retention is verified only for the decision engine before dispatch and for the panel at the first call (R4, §9.14, FR-PROV-14) | `docs/live-tests/02:35, :89`; `pipeline/decision_engine.py:49` is the only `verify_retention` caller | FR-CONSOLE-97, FR-PROV-48 |
| SV-34 | The teacher guide and in-app help describe none of the above (R72) | — | FR-HELP-09 |

## 2. Module inventory delta

No new module. The dependency graph gains one edge, `M-CALIB → M-PIPE` (FR-CALIB-17 grades the
examples through the composition root's scorer). All other interactions use existing edges
(`M-CONSOLE → M-REVIEW/M-STATS/M-CALIB`, `M-REVIEW → M-STATS`).

| Module | Gains |
|---|---|
| `M-JUDGE` | Quote-anchored citation shape; offset-only spans resolved from offered evidence; one shape definition for prompt and parser; `reanchored` per verdict (FR-JUDGE-40…42) |
| `M-INTEG` | `relocate_span`, the quote-anchored relocation; no verified span crosses region markup (FR-INTEG-13/14) |
| `M-EXTRACT` | Extracted spans land on answer text only (FR-EXTRACT-14) |
| `M-PKG` | Structural default scoring model when a line declares none (FR-PKG-29); marked-example storage (schema for FR-SETUP-20) |
| `M-AGG` | Constants as frozen-per-run knobs; holistic pair re-set; aggregation stage report (FR-AGG-21…23) |
| `M-CONF` | `HARNESS_AGG_*` keys; the panel live profile (FR-CONF-38/39) |
| `M-REVIEW` | Blind label identity and scope; the blind seat's answer and descriptors; drafts until Finish; actor; the draw state, closed only by Finish, Skip or window lapse (FR-REVIEW-25…30) |
| `M-STATS` | Arm mapping; small-n reason; composed promotion; idempotency and skip record; baseline; package record read; MVVP schedule (FR-STATS-30…36) |
| `M-PIPE` | The run trace's `validity` stage; `promote_administration`, the owner of promotion (FR-PIPE-20/21) |
| `M-STORE` | Purge of a graded class; the cohort `purpose` column (FR-STORE-22, §7) |
| `M-CONSOLE` | Validity read, skip action, blind-first next step, blind payload, package record, fabricated figure removed, touchpoint census, examples reads and actions, Jev on System status, honest blind outcome (FR-CONSOLE-80…89) |
| `M-UI` | Scoring model label, agreement block, blind first, blind screen, comparison, hidden drawn marks, package record, examples step, differences and questions, Jev block (FR-UI-37…46) |
| `M-SETUP` | Marked examples with the teacher's levels; marked-scan check (FR-SETUP-20/21; amends FR-SETUP-15) |
| `M-CALIB` | Console composition of discovery → triage → elicitation → gates; examples graded under R₀; dual-score on the first class; reference-set re-grade (FR-CALIB-16…19) |
| `M-CONFORM` | κ and ordinal α in conformance reports; the live validity check (FR-CONFORM-19/20) |
| `M-HELP` | Teacher guide and in-app help for the blind sample, the agreement block and the examples step (FR-HELP-08); the review queue, the whole-grade sample, ranges and the offline mode (FR-HELP-09) |

**r2 additions (§3.7):**

| Module | Gains |
|---|---|
| `M-CONSOLE` | The built review queue served (budget, header numbers, ranked items with reasons, groups), the group action, the whole-grade sample read and actions, boundary fields on results, the monitor's positions, crops on the parked read, the reading job's estimate and ceiling (FR-CONSOLE-91…97) |
| `M-UI` | The review queue as the HLD's S9, feedback before the mark, the whole-grade screen, ranges and the finalize count, the provenance footer, the monitor line, the crop, the scoring-model confirmation (FR-UI-47…54) |
| `M-AUTHOR` | A judged band needs a descriptor: open question, then refusal at approval; a descriptor lint (FR-AUTHOR-33/34) |
| `M-PKG` | `scoring_model_source` and its confirmation (FR-PKG-30, migration P3) |
| `M-CONF` | `served_as` on local model blocks, required when `provider` is local (FR-CONF-40) |
| `M-PROV` | The local server addressed by `served_as`; identity kept as `build_id`; retention pre-check on every remote profile (FR-PROV-47/48) |
| `M-CONFORM` | The local leg: a smoke against a real local server on the developer box (FR-CONFORM-21) |
| `M-PIPE` | The air-gapped recorded journey with zero egress asserted (FR-PIPE-22) |

No new dependency edge: `M-CONFORM → M-PROV` and `M-CONSOLE → M-REVIEW/M-GRADE/M-ORCH` already exist.

## 3. Requirements

### 3.1 Phase 0 — grading complete: citations that survive (SV-11)

| ID | Requirement | Module |
|---|---|---|
| FR-JUDGE-40 | **Quote-anchored citation shape.** The judge prompt shall declare `cited_spans` as `[{"start": <byte offset>, "end": <byte offset>, "text": "<the exact words quoted from the student's answer>"}]`, and the parser shall accept exactly that shape. Before refusing a span that fails `verify_span`, `_refuse_unverified_citations` shall try `relocate_span` (FR-INTEG-13). A relocated span is stored with its relocated offsets and the verdict is stored cited, with `reanchored = 1` (§7, migration J1). A span that neither verifies nor relocates is refused exactly as today (FR-JUDGE-30 and the LLM path unchanged in consequence). The same rule applies on the decision seat and in `_verifies_as_pseudonymized` (#593). | `M-JUDGE` |
| FR-JUDGE-41 | **Offsets copied from offered evidence.** A cited span with no `text` whose `(start, end)` equals the offsets of an extracted span offered in that unit's request shall take that extracted span's text before verification. A text-less span matching no offered span is refused. | `M-JUDGE` |
| FR-JUDGE-42 | **One shape definition.** The reply shapes the prompt declares (`_REPLY_FIELD_SHAPES`) and the shapes the parser accepts shall be generated from one definition, so that a reply built field-for-field from the prompt's declaration parses, and every declared citation shape passes `_refuse_unverified_citations` against a real canonical document when its text is the document's own bytes. The recorded fixture set gains judge replies in the live prompt's shape. | `M-JUDGE` |
| FR-INTEG-13 | **Quote-anchored relocation.** `relocate_span(doc, span, region=None) -> Span \| None` shall return a span over the **unique** occurrence of `span.text`'s bytes in the canonical document when `verify_span(doc, span)` is false, and `None` when the text is empty, absent, or occurs more than once. **(r2, D7, ADR-63)** When the caller supplies the unit's region (the judge and the extractor always do), the search is confined to that region's answer text: a quote found only in another question's answer is `None`, never evidence for this criterion. It is pure, model-free and zero-cost like `verify_span` (CT-INTEG-01). `verify_span` itself is unchanged and stays the strict predicate (FR-INTEG-01). | `M-INTEG` |
| FR-INTEG-14 | No span that `verify_span` or `relocate_span` accepts shall include bytes of an ingest region marker (`<!-- region … -->` and its attributes). A span that would cross a marker is refused. | `M-INTEG` |
| FR-EXTRACT-14 | **Extraction spans on answer text.** Every extracted span shall lie wholly inside the answer text of its region: never starting inside or before the region's opening marker, never crossing a region boundary. Where extraction obtains offsets from a model, FR-INTEG-13's relocation applies to them; where offsets are mapped from a rendered view, the mapping is to canonical bytes. Measurable: on the ENG7 and PS9 samples, no extracted span's text contains region markup and every extracted span verifies. (Where the offsets come from is to be located by the implementing story, §10 Q2.) | `M-EXTRACT` |

### 3.2 Phase 1 — confidence and routing that respond to evidence

| ID | Requirement | Module |
|---|---|---|
| FR-PKG-29 | **Default scoring model (D3, ADR-55).** When a criterion declares no `scoring`/`scoring_model`, publication shall set: `atomic` for an aspect of an `evidence_sum` composite (FR-PKG-24) and for any criterion whose band set has exactly two bands; `holistic` for every other `bands` or `general` criterion. An explicit declaration always wins. The default is applied once, in M-PKG's publish path, so the CLI build (`pipeline/packages.py`) and the console authoring path (`author/spec.py`) yield the same model for the same spec; the package records that the default was taken (FR-SETUP-14). ENG7 publishes C1a/C1b `atomic`, C2/C3 `holistic`. | `M-PKG` |
| FR-UI-37 | The package review screen shall show each rubric line's scoring model in teacher words: `atomic` → *"Marked as a simple check"*, `holistic` → *"Marked as an overall judgement"*, with *"(chosen automatically)"* when FR-PKG-29's default was taken. | `M-UI` |
| FR-AGG-21 | **Aggregation constants as frozen knobs.** `AGG_AUTO_THRESHOLD_ATOMIC`, `AGG_AUTO_THRESHOLD_HOLISTIC`, `AGG_UNCITED_MULTIPLIER`, `AGG_HOLISTIC_MULTIPLIER` and the integrity cap values shall be resolved once per run (FR-CONF-38), frozen into `RunConfig`, recorded on the run row, and read back on resume. `aggregate` keeps receiving them only through its `config` argument (CT-AGG-01 unchanged). A resumed run aggregates every cell with the values frozen at its start. | `M-AGG` |
| FR-AGG-22 | **Holistic: harder, not never (D4, ADR-56).** Defaults: `AGG_HOLISTIC_MULTIPLIER` = 0.95 (was 0.85), `AGG_AUTO_THRESHOLD_HOLISTIC` = 0.90 (unchanged), atomic 0.80 (unchanged). Assumption: 0.95 is chosen so that only a holistic panel with ordinal α ≥ ≈0.95, fully cited and with no cap, auto-accepts; it is a declared constant, not a tuned one (CT-AGG-14). Measurable, table-driven: unanimous, cited, uncapped holistic → `auto`; one dissent among three → not `auto`; any adverse cap → not `auto`. FR-AGG-06's "lower ceiling" holds (0.90 > 0.80). | `M-AGG` |
| FR-AGG-23 | **Aggregation stage report.** The run result's aggregate stage shall report: confidence min / median / max; per cap, the number of cells where it fired; counts by `routing`; the number of uncited verdicts; the number of `reanchored` verdicts (FR-JUDGE-40). The same figures are written to `run_metrics` as `agg.<name>` rows. | `M-AGG`, `M-PIPE` |
| FR-CONF-38 | The config profile section shall accept `agg_auto_threshold_atomic`, `agg_auto_threshold_holistic` (each in (0, 1]), `agg_uncited_multiplier`, `agg_holistic_multiplier` (each in (0, 1]), resolved environment (`HARNESS_AGG_AUTO_THRESHOLD_ATOMIC`, `HARNESS_AGG_AUTO_THRESHOLD_HOLISTIC`, `HARNESS_AGG_UNCITED_MULTIPLIER`, `HARNESS_AGG_HOLISTIC_MULTIPLIER`) > file > code default. A value outside its domain is refused at start with the key named. Settings shows each value with its source. The cap table stays code-declared (§10 Q3). | `M-CONF` |
| FR-CONF-39 | **A live profile that can show agreement.** `docs/live-tests/config/live-test.panel.toml` shall ship: three judge families, three escalation judges, `orch_random_arm_rate` = 0.07, with a comment that a class under ~40 judged cells draws almost nothing at 0.07 and how to raise it for a test. Model pins are checked on openrouter.ai before merge. `live-test.dev-ci.toml`'s header shall say it is a smoke profile that cannot show agreement. `docs/live-tests/README.md` and the deployment tutorial name both. | `M-CONF`, docs |

### 3.3 Phase 2 — validity evidence recorded, scoped and complete

| ID | Requirement | Module |
|---|---|---|
| FR-REVIEW-25 | **Blind label identity and scope.** Every label written through any path (blind, accept, edit, override) shall carry: `run_id` = the run's id (never the cohort's); `cohort_id`; `student_ref` = the student's ref (never the submission id); `score_id`; `package_version_id`; `backend_profile` and `panel_config` from the run's frozen config; `assignment_type` where the package declares one; and `origin` ∈ {`base`, `escalation`, `random_arm`} derived from the cell's work units. There is no default `origin`: a cell whose provenance cannot be derived is refused with the cell named (replaces the `"escalation"` fallback at `review/blind.py:350`). Measurable: a blind label written through the console API on a real store has every field non-null where the run has the value, and `agreement()` over those labels returns a figure the console's scope rule accepts. | `M-REVIEW` |
| FR-REVIEW-29 | A label's `routing` shall be the cell's routing **at draw time** for a blind label, and at action time for an operational label; review never rewrites it. | `M-REVIEW` |
| FR-STATS-30 | **Routing arms.** `routing_policy_validity` shall form the escalated arm from labels with `routing` ∈ {`queued`, `reviewed`, `provisional`} and the auto arm from `routing = 'auto'`; `triage` is in neither arm. The random-arm estimate (§7.1) reads `origin = 'random_arm'`. Measurable: seeded admissible labels in both arms give `discriminating` or `failing`, never `no_data`. | `M-STATS` |
| FR-STATS-31 | Agreement over a population with exactly one admissible label shall report `reason = 'too_few_labels'` with `n = 1`; `no_blind_labels` is reserved for `n = 0`. | `M-STATS` |
| FR-REVIEW-30 | **Draw state.** M-REVIEW shall expose `draw_state(run_id)` ∈ {`not_drawn`, `open`, `finished`, `skipped`, `closed_by_window`}. A draw closes only by Finish (FR-REVIEW-26), Skip, or the lapse of a configured review window (FR-GRADE-10); at window lapse the drafted seats are written as blind labels (they were formed blind) and the unmarked count recorded. **Batch finalization does not close the draw**: grades finalize on completion (FR-GRADE-10) while the draw stays open for marking. | `M-REVIEW` |
| FR-PIPE-21 | **Promotion owner (ADR-57).** `promote_administration(store, run_id, trigger)` in M-PIPE shall call `ValidationStats.promote(cohort_id, package_version=…)` when the run's draw closes: from the console's Finish and Skip effects (after M-REVIEW returns), and from the review-window lapse. It is **never** called by batch finalization or by "Approve all grades" while the draw is `open`. A run whose draw never closes has no administration record, and the validity read reports `not_offered_yet` or `in_progress` (FR-CONSOLE-80). M-REVIEW never calls M-STATS (M-STATS already depends on M-REVIEW). | `M-PIPE` |
| FR-STATS-32 | **What promotion computes.** In the same call `promote` shall compute and store, scoped by population, backend and panel build: per-criterion agreement (κ; and QWK for ordinal lines with ≥ 3 bands), atomic and holistic separately (FR-STATS-03); the weakest criterion; the surface-proxy flags; the decision-engine non-inferiority verdict (FR-STATS-29); per-engine agreement (FR-STATS-26) and the gate-calibration bins (FR-STATS-27), each `insufficient_data` below its minimum. A multi-criterion administration sets `agreement_kappa = NULL` and carries its figures per criterion; consumers read the per-criterion figures (CT-STATS-29). | `M-STATS` |
| FR-STATS-33 | **One record per administration.** `promote` is idempotent per (package version, cohort), the existing `package_validation` key: a second call adds no row and claims no label twice. A skip writes the record with `blind_count = 0` and `absence_reason = 'skipped'`; a close with no marked seat writes `absence_reason = 'none_marked'`; a close with some seats unmarked writes `unmarked_count` (§7, migration P2). | `M-STATS` |
| FR-STATS-34 | `promote` shall write the package version's anomaly baseline (`expected_mean`, `expected_sd`, `expected_histogram`) per criterion from the administration's final scores, so that a second administration of the same package evaluates `should_escalate`'s anomaly limb against it. | `M-STATS` |
| FR-PIPE-20 | The run result's trace shall carry a `validity` stage: the draw state (FR-REVIEW-30) and, once `promote_administration` has run, labels claimed, figures computed, and for each absent figure its reason (`skipped`, `none_marked`, `too_few_labels`, `insufficient_data`). A run read before its draw closes reports `in_progress` or `not_offered_yet`. | `M-PIPE` |
| FR-STORE-22 | **Purge of a graded class.** `purge_cohort` shall succeed for a class whose administration has been promoted (FR-PIPE-21): its precondition is satisfied by the `audit_record` and `criterion_stats` rows promotion writes. A refusal shall name in teacher words what to do (*"Finish or skip the blind sample for <class>, then delete the class."*), never only what is missing. The written-ahead entry for TC-EXTRACT-14 is re-keyed from `aeh.stats:promote_cohort` to the real surface. | `M-STORE`, `M-CONSOLE` |

### 3.4 Phase 3 — the teacher marks a sample blind, then sees the comparison

#### 3.4.1 Blind first

| ID | Requirement | Module |
|---|---|---|
| FR-CONSOLE-82 | **Blind first (ADR-58).** The run-start outcome shall state the coming sample: *"When marking finishes you'll be asked to mark about <n> answers yourself, without seeing the system's marks (about <m> minutes). It's optional; your class is graded either way."* (`n` from the draw size, `m` from `reserved_for_blind_minutes`). When a run completes, its outcome's `next` shall be the blind sample, with the results as the second, equally available choice. Grades are final, exported and delivered regardless (R60, FR-REVIEW-13). | `M-CONSOLE` |
| FR-CONSOLE-89 | **Drawn marks held back from the teacher's view.** While a run's blind draw is open (neither finished nor skipped), the results and student-detail reads shall replace, for each drawn (submission, criterion), the band, points, reason, quotes and feedback for that line with `hidden_until_blind = true`. **(r2, D6, ADR-62)** For a student with any drawn line, the same reads shall also replace the student's total, grade letter and range with `hidden_until_blind = true`, because *total − visible lines* would otherwise reveal the drawn line's points; the class-level figures (per-criterion distribution, counts) exclude nothing and are shown. Exports and delivery are unaffected: the exported marks carry every total (R60). The blind action's outcome reports the number of rows it wrote. | `M-CONSOLE` |
| FR-UI-39 | On run completion the Monitor shall show, in FR-UI-24's banner: *"Marking finished. Mark <n> answers yourself first, without seeing the system's marks (about <m> min), or skip and see the results."* with two buttons, **Mark the sample** and **Skip and see results**. FR-UI-33's "Approve all grades" confirmation gains, while the draw is open: *"This does not finish your blind sample; you can still mark it."* | `M-UI` |
| FR-UI-42 | A line held back by FR-CONSOLE-89 shall read, on Results and on the student page, *"Hidden until you mark your sample or skip it"*, with a link to the sample; the question's points are still counted in the total shown. | `M-UI` |
| FR-CONSOLE-81 | **Skip action.** A console action `blind-sample skip` shall call `ReviewService.skip_blind_sample(run_id)`, then `promote_administration` (FR-PIPE-21), and return *"Skipped. Every mark stays as it is; the only cost is no new evidence about how accurate the marking is."* The repeated-skip alert (`BLIND_SAMPLE_SKIPPED_ALERT`) is reachable through it. A run that has skipped refuses a draw (unchanged). | `M-CONSOLE` |

#### 3.4.2 A blind screen marked from the answer

| ID | Requirement | Module |
|---|---|---|
| FR-REVIEW-27 | **What a blind seat carries.** A blind seat shall carry, besides its identity: the student's answer to that criterion's question as the transcribed text of the question's region from the canonical document; a reference to the scanned page(s) of that region; and the criterion's bands each with its descriptor (R40). It shall carry **nothing derived from grading**: no band, points, confidence, routing, reason, narrative, flag, cited quote or extracted span. The session reads `submission`, `criterion`, the package's band set and the canonical artifact's region; it still cannot join to `criterion_score`, `verdict` or `extraction` (amends CT-REVIEW-09, §4). | `M-REVIEW` |
| FR-REVIEW-26 | **Drafts until Finish.** A blind seat's chosen band shall be stored as a draft (§7, migration R1) that the teacher may change any number of times; drafts survive leaving and returning. **Finish** writes one blind label per drafted seat and closes the draw; the console then calls `promote_administration` (FR-PIPE-21). Finishing with seats unmarked writes the marked ones and records the unmarked count on the administration's record. After Finish, no draft is editable and no route leads back into the draw. | `M-REVIEW` |
| FR-REVIEW-28 | A blind label's `actor` shall be `teacher` when written through the console's blind flow (today `"operator"`), and `operator` only through an operator-tagged path (CLI, live check). | `M-REVIEW` |
| FR-CONSOLE-83 | `GET /api/v1/blind-seats` shall serve FR-REVIEW-27's fields per seat (`answer_text`, `page_refs`, `bands: [{name, descriptor}]`), the draft band if any, and `progress: {marked, total}`. Console actions `blind-sample draft` (seat, band) and `blind-sample finish` (run) replace the per-choice submit. A payload census asserts no field derived from grading is present. | `M-CONSOLE` |
| FR-UI-40 | The Blind sample screen shall show, per seat: the student's name, the question, the answer text (with **View the page** opening the scan), and the levels as choices each with its descriptor. Choosing saves a draft. A progress line reads *"7 of 15 marked"*. **Finish** is enabled from the first mark; with seats unmarked its confirmation reads *"Finish with 3 answers unmarked? Only the ones you marked will count."* There is no link to a student page from this screen. | `M-UI` |
| FR-UI-41 | **The comparison.** After Finish the screen shall show each marked answer with *"You: <level>"* and *"The system: <level>"*, differences first, each difference saying whether the system gave more or less credit; then a **See the results** button. | `M-UI` |

#### 3.4.3 The agreement shown

| ID | Requirement | Module |
|---|---|---|
| FR-CONSOLE-80 | **The validity read.** `GET /api/v1/results/validity?run_id=…` shall return: `state` ∈ {`not_offered_yet`, `in_progress`, `skipped`, `recorded`}; per judged criterion (never deterministic, R53): `label`, `scoring_model`, `matched`, `n`, `kappa` (and `qwk` where FR-STATS-32 computes it), `min_n_for_headline` (`STATS_MIN_N_FOR_HEADLINE`, 30), `too_few` (n < min); `disagreements`: `[{student (name), question, teacher_band, system_band, direction: more_credit\|less_credit}]`; and `prior_record` from FR-STATS-35, labelled with its classes, population and backend and never in the current-administration position (FR-CONSOLE-24). Atomic and holistic are never merged (FR-CONSOLE-10). | `M-CONSOLE` |
| FR-UI-38 | **The results agreement block (S12).** Results shall show, visible without scrolling at 1280×720, a block headed **"How closely the marking matched yours"**: *"On the <n> answers you marked without seeing the system's marks, it gave the same level on <matched>."*; then per question *"Q1 (simple checks): agreement beyond chance 0.00 — 2 answers"*; when any `too_few`, **"Too few answers to rely on yet (<n> of the 30 needed)."**; then the differences in teacher words (*"Where it differed, it gave less credit than you on all 3: Ana, Q1 · Ben, Q1 · Chloe, Q3."*) with **Review these**. No "accuracy %" anywhere. `skipped` → *"You skipped the blind sample for this class, so there is no new evidence about accuracy."*; `not_offered_yet`/`in_progress` → a link to the sample. The prior record, when present, is a separate labelled line. | `M-UI` |
| FR-CONSOLE-85 | `STANDING_AGREEMENT_FIGURE` (`console/vocabulary.py:447`) and its render branch shall be removed from production code; tests that need a figure build it in their doubles. | `M-CONSOLE` |
| FR-STATS-35 | **The package record.** `package_record(package_version_id) -> PackageRecord` shall return, across administrations of that version: blind labels collected, per-criterion agreement once n ≥ `STATS_MIN_N_FOR_HEADLINE` (else `too_few` with n), and per administration its date, class, backend, panel build, `blind_count` or `absence_reason`. A new package version starts its own record (§6.7). | `M-STATS` |
| FR-CONSOLE-84 | `GET /api/v1/packages/record?package_version_id=…` shall serve FR-STATS-35 with teacher labels (FR-CONSOLE-74 version labels, class names). | `M-CONSOLE` |
| FR-UI-43 | The test's page (package catalog and Past tests) shall show **"How well this test has been marked so far"**: *"<k> of 30 blind answers collected; too few to rely on yet"* or, at n ≥ 30, per-question agreement with n; then each class's contribution with its date. | `M-UI` |

#### 3.4.4 The teacher's marked examples (D5, ADR-59)

| ID | Requirement | Module |
|---|---|---|
| FR-SETUP-20 | **Marked examples.** Amends FR-SETUP-15. The setup flow shall accept, per package version, 1–25 answer-sheet PDFs as *marked examples* (recommended 10–15), and for each the teacher's band for every judged criterion, entered on a form (not read from the scan). Stored through M-PKG in Tier P (§7, migration P1): document id, criterion, band, the package version marked under, the time. The step is recommended and never blocks (FR-SETUP-14); skipping records the default taken. | `M-SETUP`, `M-PKG` |
| FR-SETUP-21 | **Clean copies only.** The step shall ask for unmarked copies, and a marked-example page whose transcription shows marking annotations (a score or tick beside an answer, a margin comment in a second hand) shall be refused with the page named. **Assumption:** the transcriber does not emit annotation markers today (none found in `aeh.ingest`'s region vocabulary); how detection is done — a transcriber instruction that tags annotations, or a check over the transcript — is §10 Q7. The refusal reads: *"Page 2 of <file> has marks on it. Please upload an unmarked copy, and enter your marks in the form."* | `M-SETUP` |
| FR-CALIB-17 | **Examples graded under R₀.** The examples shall be ingested and graded under the package's current delivered version through the composition root's scorer (`M-PIPE`), in a cohort with `purpose = 'calibration'` (§7, migration S1). Such a cohort never appears in class lists, results, exports or review; its scores never become labels; `aeh.stats` never reads it (CT-CALIB-18). The run is capped by the run cost ceiling and, on remote providers, refused for a non-synthetic consent class (R31). | `M-CALIB` |
| FR-CALIB-16 | **Console composition.** After FR-CALIB-17 completes, M-CALIB shall run `discover` (teacher bands vs system bands), `triage` on each disagreement, and `elicit` (≤ `CALIB_MAX_QUESTIONS`), and the console shall apply the teacher's answers through `apply_answers` (M-PKG's §6.2 lock). Skip at any point grades with R₀ and marks the ambiguous criteria lower-confidence (FR-CALIB-13). A rubric published in advance defaults to R₀ and says clarifications apply to the next class (CT-CALIB-10). | `M-CALIB`, `M-CONSOLE` |
| FR-CALIB-18 | **Gates on the first class.** A revised version R₁ from FR-CALIB-16 shall run back-translation at once. The non-inferiority dual-score runs on the first class graded with the test (owner: FR-CONSOLE-90): that class is graded **and delivered under R₀** as normal (R60), and a second scoring pass under R₁ runs alongside. If both gates pass against the declared threshold (CT-CALIB-13), R₁ becomes the delivered version **from the next class on**; otherwise R₁ is set aside and the teacher is told why. No path ships R₁ with a warning (CT-CALIB-02), and no delivered grade is swapped after the fact. | `M-CALIB` |
| FR-CONSOLE-90 | **Dual-score owner.** The console's start-run (`console/run_start.py`) shall, when the package has an R₁ pending its non-inferiority gate, ask M-CALIB to plan and authorize the R₁ pass (`dual_scoring`) for this class beside the normal run, and record the gate outcome on the package when both finish. A headless `aeh run` grades under R₀ and leaves R₁ pending (CT-CALIB-01: M-PIPE never imports M-CALIB). The run-start outcome says *"Your clarified rubric is being checked on this class; this class is graded with your original rubric."* | `M-CONSOLE` |
| FR-CALIB-19 | **Reference set.** On a panel, model build, quantization or prompt-template change (FR-STATS-19's triggers), the marked examples shall be re-graded and a consistency report written: per criterion, how many examples' system band moved. It is labelled a consistency check, never accuracy, and shown on System status. | `M-CALIB` |
| FR-CONSOLE-87 | Console reads and actions for the examples: `examples upload`, `examples mark` (document, criterion, band), `examples grade` (dispatches FR-CALIB-17 as a job), `GET /api/v1/calibration/differences` (per criterion: answer text, teacher band, system band and reason, triage category), `GET /api/v1/calibration/questions`, `examples answer`, `examples skip`. No read in this group returns a match count, rate or agreement figure (CT-CALIB-03). | `M-CONSOLE` |
| FR-CONSOLE-86 | The touchpoint census (`TEACHER_TOUCHPOINT_ROUTES`, `touchpoint_surface`) shall report "Mark 10 to 15 calibration papers" and "Answer ambiguity-elicitation questions" as implemented only when FR-CONSOLE-87 serves them, and `MVP_ABSENT_TOUCHPOINT` is removed in the same change. The legacy upload page's copy follows the same rule. | `M-CONSOLE` |
| FR-UI-44 | Package setup shall have a step **"Your marked examples"**: *"Mark a few papers yourself so the system can check it reads your rubric the way you do."* Upload (format line: *"Unmarked PDF copies, one per student, 10 to 15 recommended"*), then a marking form per paper using FR-UI-40's seat component (answer text, levels with descriptors), then **Check my examples**, with FR-UI-29's elapsed clock. **Skip this step** is always present. | `M-UI` |
| FR-UI-45 | **"Where the system read your rubric differently."** Per line, each difference side by side (answer, *"You: …"*, *"The system: …"* and its reason), grouped by cause: *"The rubric may be unclear"* (leads to a question), *"The system misread a clear rule"* (*"We've reported this; your rubric is not changed."*), *"Two similar answers were marked differently"* (both shown, gently, nothing changed). The questions follow (*"Question 1 of 3"*), each with its options and two examples. A fixed sentence: *"With a dozen papers you chose, a percentage would not tell you how accurate the marking is. That's what the blind sample is for."* No rate or percentage appears. | `M-UI` |

### 3.5 Phase 4 — the graders themselves measured

| ID | Requirement | Module |
|---|---|---|
| FR-CONSOLE-88 | The System status read shall serve, from the latest promotion records: per-engine agreement (FR-STATS-26), gate-calibration bins with counts (FR-STATS-27) and the non-inferiority status (NFR-STATS-06), each `insufficient_data` below its minimum (60 per partition, 20 per bin); whether Jev-final is on (`HARNESS_JEV_FINAL_ON_ACCEPT`); and FR-CALIB-19's latest consistency report. | `M-CONSOLE` |
| FR-UI-46 | System status shall show a **Jev** block: *"Jev's answers are final when it is confident and one judge agrees (on). Evidence so far: <k> of 60 blind answers needed."* — or the figures when present; when the data exists and fails non-inferiority, a warning naming it. | `M-UI` |
| FR-CONFORM-19 | Conformance reports (`conform/decision.py`, `conform/live_acceptance.py`) shall report Cohen's κ and ordinal Krippendorff's α beside exact and adjacent agreement, and state that agreement between graders is consistency, not agreement with teachers. | `M-CONFORM` |
| FR-STATS-36 | **MVVP schedule.** `run_mvvp` shall run at package approval and on any FR-STATS-19 trigger (swapping in a decision engine counts), on the live tier behind the run cost ceiling with a recorded twin; the compression check (R44) and surface proxies run inside promotion (FR-STATS-32). Results go to System status. | `M-STATS` |
| FR-CONFORM-20 | **The live validity check.** `tools/live_validity_check.py` shall, for a named profile (smoke or panel), build the ENG7 and PS9 packages, ingest, run, play the blind sample from the samples' intended bands through the console API, and print: cells scored per sheet, verification-refusal rate, cited share, confidence distribution, labels, the administration record, the routing verdict and purge outcome. It uses synthetic samples only and states that its "teacher" bands are the sample author's intended bands. | `M-CONFORM` |
| FR-HELP-08 | `docs/teacher-guide-how-grading-works.md` (fixing :203 and :260) and the in-app help for the blind sample, Results and the examples step shall explain in teacher words: why marking without seeing the system's marks matters; why one class is "too few"; "agreement beyond chance"; what skipping costs; what the marked examples are for and why they give no percentage. Every claim names a screen that exists (the help census). | `M-HELP`, docs |

### 3.6 Non-functional

| ID | Requirement | Module |
|---|---|---|
| NFR-UI-05 | Assumption: a teacher marks a 15-seat blind draw in ≤ 20 minutes (HLD §6.8's 10–20). The live walk (§8) records the real time; the run-start estimate (FR-CONSOLE-82) uses `reserved_for_blind_minutes`. | `M-UI` |
| NFR-STATS-07 | The validity read (FR-CONSOLE-80) and package record (FR-CONSOLE-84) shall answer in ≤ 500 ms for a package with 1,000 labels on the reference machine (Assumption). They read stored figures; they never recompute κ on read. | `M-STATS`, `M-CONSOLE` |
| NFR-CALIB-05 | Grading 15 marked examples costs at most one class-run of the same size and is counted against the run cost ceiling; the setup screen shows the cost. | `M-CALIB` |
| NFR-UI-06 | (r2) The review queue's header (budget, reserved minutes, shown of flagged, residual) and its first group or item are visible without scrolling at 1280×720 (console-clarity rule: outcomes visible without scrolling). | `M-UI` |
| NFR-PROV-12 | (r2) Assumption: the local smoke (FR-CONFORM-21) completes ENG7's four sheets on the developer box against a local OpenAI-compatible server with a ≤ 4B-parameter instruct model and a small vision model in ≤ 30 minutes. This is a smoke of the wire path and the pipeline, **not** HLD §8.5's hardware acceptance, which stays with #157 and needs the target hardware. | `M-CONFORM` |

### 3.7 Phase 5 — the rest of the teacher's day, and the offline profile (r2, SV-23…34)

What the HLD specifies for the teacher's morning (§7.9, §10, §11.5 S7–S13) and for the school
with no network (§0.7, §8.1) is built in the modules and verified on the legacy server-rendered
pages. The console the teacher actually uses, the SPA, re-implemented the life cycle
(`console_redesign_design_delta.md`) and carried over the reads, not the HLD's screens. These
requirements put the HLD's screens on the SPA from the existing module surfaces, and make the
offline profile run. Nothing here adds ranking, sampling or grading logic: M-REVIEW, M-GRADE and
M-ORCH already compute everything the screens show.

#### 3.7.1 The review queue (R12, §10, S9)

| ID | Requirement | Module |
|---|---|---|
| FR-CONSOLE-91 | **The built queue, served.** `GET /api/v1/review-queue?run_id=…&budget_minutes=…` shall return `ReviewService.build_queue(run_id, budget_minutes, record=False)` as the teacher reads it: `budget_minutes` (default `REVIEW_DEFAULT_BUDGET_MINUTES`), `reserved_for_blind_minutes`, `flagged_total`, `shown_total`, `residual_provisional` (FR-REVIEW-02/04); then `entries` in presentation order, groups first (FR-REVIEW-05, FR-CONSOLE-14), each group with its size, pattern sentence, three sample members and the shared proposed band; each item with student name, question label, criterion label, `proposed_band`, `panel` (bands per judge, as names), `why_flagged` as teacher words from the ranking inputs (FR-REVIEW-03: *panel disagreement*, *near a grade boundary*, *reading uncertain*, *this line is often changed*) and never a bare confidence number (§10), the narrative sentence for the line, the cited quotes, `est_seconds` (FR-REVIEW-16's estimate, as stored), `levels`, and `revision` for the stale check (CT-REVIEW-15). No deterministic, blind-sample or random-arm item appears (FR-CONSOLE-12/19). A `budget_minutes` outside 1…480 is refused with the range named. | `M-CONSOLE` |
| FR-CONSOLE-92 | **Group action.** A console action `review group action` (`run_id`, `group_signature`, `band` or `decision`) shall call M-REVIEW's group action (`act_on_group`), which writes one label per member (CT-REVIEW-13), and return *"<n> answers marked <band> as one decision; each is recorded on its own."* A member changed since the group was shown is refused by M-REVIEW's stale check and named; the rest proceed. `review action` with `decision = 'skip'` records the item as skipped for this session (no label, it stays provisional and in the queue — FR-REVIEW-08). | `M-CONSOLE` |
| FR-UI-47 | **The Review screen is the HLD's S9.** *"I have [ 30 ] minutes"* with **Go** rebuilds the queue for that budget. The header reads, in order: *"<r> of those <b> minutes are reserved for the blind sample and spent there. These are the <s> highest-value answers of <f> flagged, in the other <b−r>. The remaining <p> stay provisional and in your queue."* Groups render above items: *"<n> students · <question> · <criterion> — all show the same pattern"*, three sample papers side by side, the level choices with the current one marked, **Apply to all <n>** and **Review one by one**. Each item renders feedback first, then *"What the paper shows"* quotes, then the level choices (the package's own levels, the panel's choices beside them), then **Accept**, **Change**, **Skip**, then *"Flagged because: <why>"*. There is no numeric input anywhere on the screen (FR-CONSOLE-07, CT-UI-12). The blind sample is a separate screen and is never listed here (inv. 15). | `M-UI` |
| FR-UI-48 | **Feedback before the mark (inv. 10).** On the student page each grading point renders, in order: the feedback sentence for the line, *"What the paper shows"*, then the level control with its band; the whole-paper narrative (M-SYNTH L2) renders above the per-line cards, not below them. The same order holds in the Review items (FR-UI-47). Narrative text carries no numeral and no overall-quality claim (FR-CONSOLE-15; M-SYNTH already refuses them). | `M-UI` |

#### 3.7.2 The whole-grade sample (§7.9, S10)

| ID | Requirement | Module |
|---|---|---|
| FR-CONSOLE-93 | `GET /api/v1/results/whole-grade-sample?run_id=…` shall serve `ReviewService.whole_grade_sample(run_id)` as the student would receive it: per drawn student, name, total, grade letter (if a boundary table exists), per-question points and levels, and the narrative; the population note *"drawn from the answers the system accepted on its own, not the ones you reviewed"* (CT-REVIEW-11); a sample of fewer than the range because too few grades were auto-accepted says so. Actions `whole-grade confirm` (*"These look like grades I would have given"*) and `whole-grade skip` each write one `audit_record` row (no label: this sample is a check, not evidence — FR-REVIEW-14), and the completion outcome's `next` lists the whole-grade sample after the blind sample (FR-CONSOLE-82). | `M-CONSOLE` |
| FR-UI-49 | A **Whole-grade sample** screen, reached from the completion banner and from Results, shows the drawn grades end to end and asks one question: *"Do these look like grades you would have given?"* with **Yes, they do**, **Open a student**, and **Skip** stating the cost in the same view (R62, FR-CONSOLE-06): *"Skipping means nobody has read a whole paper's result end to end; the grades are delivered either way."* | `M-UI` |

#### 3.7.3 Ranges, the finalize count, provenance (R58, R66)

| ID | Requirement | Module |
|---|---|---|
| FR-CONSOLE-94 | **Boundary fields served.** The results read and the student read shall carry, per student, M-GRADE's `boundary_at_risk`, `score_low`, `score_high`, and the grade letters at each end (`grade_low`, `grade_high`) when a boundary table exists (FR-GRADE-05); and, per run, `boundary_risk_count` (students whose unreviewed lines could move their grade) and `not_final_questions`. Values are read from the stored grade row, never recomputed in the console. | `M-CONSOLE` |
| FR-UI-50 | **Ranges and the finalize sentence.** A student whose provisional lines could move their grade shows *"<low>–<high> (<grade_low>–<grade_high>) until <k> answers are checked"* instead of a point; a student whose lines cannot shows the grade (R58). The "Approve all grades" confirmation reads *"Approve all grades for <class> — <test>? <n> answers you have not checked will be accepted as the AI graded them; <k> of them could move a student's grade. You can still change a grade afterward; the change is recorded."* The Results list offers *"Could move a grade"* as a filter. | `M-UI` |
| FR-UI-51 | **Every grade view names what produced it (inv. 4).** Results, the student page, the whole-grade sample and the review items carry a footer line: *"Marked with <test name> version <version label> · settings <profile in teacher words> · graders <panel in teacher words>"*, from the run's frozen config through the existing context read (FR-CONSOLE-43's wording). It is one line, below the content, and present on every route that shows a band or a total. | `M-UI` |

#### 3.7.4 Monitor and Parked (R63, R46, R54)

| ID | Requirement | Module |
|---|---|---|
| FR-CONSOLE-95 | The monitor read shall carry the run's position as M-ORCH exposes it (FR-ORCH-23): `stage`, `criterion_position: {index, total, label}` and `judge_position: {index, total}` for the stage in progress, beside the existing totals. It carries no per-student figure (FR-CONSOLE-08). | `M-CONSOLE` |
| FR-UI-52 | The Monitor shows *"Marking · question <q> line <c> of <n> · grader <j> of <m>"* under the stage, and nothing per student. | `M-UI` |
| FR-CONSOLE-96 | The parked read shall carry, for a paper parked on an unreadable or doubled mark and for any described region named in its reason, the crop reference the ingest stored (`document_region.crop_ref`, FR-INGEST-13; blobs per FR-STORE-06) as a same-origin image URL; absent crops are stated, not invented. | `M-CONSOLE` |
| FR-UI-53 | Parked shows the crop beside the reason (*"The mark as scanned"*) for every item that has one, before the note field; the note stays. | `M-UI` |

#### 3.7.5 Bands the judge can apply, and the scoring model the teacher confirmed (R40, R49)

| ID | Requirement | Module |
|---|---|---|
| FR-AUTHOR-33 | **Every judged band carries a descriptor.** When a drafted judged line's band has no descriptor, the draft shall carry an open question for that band: *"What earns '<band>' on <question>? Say what the answer does, not how good it is."* with the teacher's sentence becoming the descriptor. A draft with any judged band still lacking a descriptor is not approvable, and the refusal names the question and band. Deterministic bands (`correct`/`incorrect`) are exempt. The rubric prompt's "Omit descriptor when the teacher gives none" stays (the model never invents one); the question is how the teacher supplies it. | `M-AUTHOR` |
| FR-AUTHOR-34 | **Descriptor lint.** A descriptor containing evaluative or magnitude vocabulary with no behavioural statement (`AUTHOR_EVALUATIVE_TERMS`: *good, excellent, poor, weak, strong, adequate, correct, appropriate, properly, well, clearly*, as whole words, extended by configuration) shall be shown on the review screen as a note: *"'<descriptor>' says how good the answer is; the grader does better with what the answer does, for example 'names the law and applies it to the case'."* It is a note, never a refusal (a teacher's wording is theirs). | `M-AUTHOR` |
| FR-PKG-30 | **The scoring model's source, recorded.** Each published criterion shall record `scoring_model_source` ∈ {`declared`, `default`, `teacher`} and `scoring_model_confirmed_at` (migration P3). `default` is written when FR-PKG-29's rule applied; `teacher` when the teacher confirmed or changed the model on the review screen (FR-UI-54); `declared` when the spec named it. Changing the model after publication is a new version (§6.2 lock, R49). | `M-PKG` |
| FR-UI-54 | **Confirm or change the model (amends FR-UI-37).** Beside each line's *"Marked as a simple check / as an overall judgement (chosen automatically)"*, the review screen offers **Change** with the two choices in teacher words and one sentence each (*"A simple check: present or not; one grader decides unless graders disagree."* / *"An overall judgement: three graders from the start; harder to accept without you."*). Approving the draft records every line's model as `teacher` when the teacher touched it and `default` otherwise (FR-PKG-30). At most the lines FR-PKG-29 defaulted are shown for confirmation (NFR-SETUP-01's cap of six confirmations applies: beyond six, the rest are listed, not asked). | `M-UI` |

#### 3.7.6 The offline profile runs (R1, R27, R28, §0.7)

| ID | Requirement | Module |
|---|---|---|
| FR-CONF-40 | **`served_as`.** A model block with `provider` ∈ {`local`, `local-server`, `ollama`, `vllm-mlx`} shall carry `served_as`: the name the local server serves the model under (for example `qwen3:30b-a3b-q4_K_M`). It is required on `edge-local`: a local block without it is refused at start with the block named and the fix stated (*"panel[0] names a local model but not the name the server serves it under; add served_as = \"…\""*). `ModelRef` gains `served_as: str \| None`; it is **not** part of the build identity (`panel_build_ref` hashes `provider` and `build_id` only, CT-CONF-07 unchanged), exactly as a base URL is not. The deployment tutorial's worked example gains the line. | `M-CONF` |
| FR-PROV-47 | **The local server addressed by name.** `LocalServerProvider` shall send `served_as` as the request's `model` (the local `wire_model`), never the weights path; and shall record `resolved_build` as the pinned `build_id` with the server's reported `model` beside it in the call journal, so the audit record names the exact weights (R30) and the journal shows what the server said it served. `capabilities(model_ref).max_concurrency` shall be the hardware profile's concurrency (FR-CONF-06) rather than the constant 1. A page image is sent as an image part, unchanged. | `M-PROV` |
| FR-CONFORM-21 | **The local leg, on the developer box.** `tools/live_local_check.py` shall run ENG7's four sheets end to end on `edge-local` against a local OpenAI-compatible server (`LOCAL_INFERENCE_BASE_URL`), with the decision engine off, and print: that the server accepted the `served_as` names (one probe per model before the run); pages read with the local vision model; cells scored, refusal rate and cited share (the §8 rows); and the band agreement with the recorded panel run's bands as **consistency between graders, not accuracy** (FR-CONFORM-19's sentence). It records the wall clock and peak memory it can read. It is a smoke of the path, labelled so; the hardware gate (#157) is unchanged. | `M-CONFORM` |
| FR-PIPE-22 | **Air-gapped on recordings.** The composed pipeline shall grade ENG7 under `edge-local` with `RecordedFixtureProvider` and the hardware profile set, with **zero network calls**: a socket guard installed for the test refuses any connect, and the run completes with grades. This is the recorded twin of FR-CONFORM-21 and the home of the parked air-gapped journey (#392, the gap-fix plan's TC-E2E-04). The local provider's own live replies are captured by FR-CONFORM-21 into `fixtures/F-LOCAL/` under the recording-honesty rule, never hand-written. | `M-PIPE` |

#### 3.7.7 Cost and retention before dispatch (R4, R5, §9.14)

| ID | Requirement | Module |
|---|---|---|
| FR-CONSOLE-97 | **Page reading, priced and capped.** The Papers confirmation shall state the estimated cost of reading the selected files (pages × the transcriber's per-page estimate from `estimate_cost`, FR-PROV-09) on a remote profile, and *"no cost: local models"* on `edge-local`. A reading job shall stop dispatching when its spend reaches `HARNESS_READ_COST_CEILING` (default: the run cost ceiling), pause with the reason named on Papers and Jobs, and resume from the next unread file (sheets already read are kept). Spend is recorded on the job. | `M-CONSOLE` |
| FR-PROV-48 | **Retention checked before anything is sent.** On every remote profile (`cloud-hosted` **and** `dev-ci`, widening FR-PROV-14), run start and the reading job shall call `verify_retention` for every build they will dispatch to (panel, escalation judges, transcriber, decision engine) and refuse before the first student byte leaves, naming the model with no zero-retention host. `HARNESS_RETENTION_PRECHECK` (default on) turns the probe off for the recorded tier only. **Assumption:** the probe is the provider's cheapest call per build (a models listing where the API has one, else a one-token completion with no student text) and its cost is recorded on the run. | `M-PROV` |

#### 3.7.8 Help

| ID | Requirement | Module |
|---|---|---|
| FR-HELP-09 | The teacher guide and the in-app help shall explain, in teacher words: the minute budget and why the queue is not "everything above a risk level"; group decisions; why a grade may show as a range and what finalizing does to it; the whole-grade sample; the footer that names the test version and graders; and local-computer mode, including that `served_as` is the name the model server lists. Every claim names a screen that exists (the help census). | `M-HELP`, docs |

## 4. Contract changes

Classified under base §4.7.

| Clause | Change | Class | Consumers to re-verify |
|---|---|---|---|
| CT-JUDGE-31 (new) | `data` · A judge reply's `cited_spans` items are `{start, end, text}`; the prompt's declared shape and the parser's accepted shape come from one definition (FR-JUDGE-40/42). | New | `M-INTEG`, `M-CONFORM` |
| CT-JUDGE-32 (new) | `behaviour` · A cited span either verifies, relocates to the unique occurrence of its text, or is refused; a stored verdict's spans all verify against the canonical document, and `reanchored` says whether any was relocated (FR-JUDGE-40). | New | `M-AGG`, `M-STATS`, `M-CONSOLE` |
| CT-INTEG-19 (new) | `surface` · `relocate_span` is pure, model-free and zero-cost; it returns a span only for a non-empty text with exactly one occurrence (FR-INTEG-13). | New | `M-JUDGE`, `M-EXTRACT` |
| CT-INTEG-20 (new) | `behaviour` · No accepted span includes region-marker bytes (FR-INTEG-14). | New | `M-JUDGE`, `M-EXTRACT`, `M-CONSOLE` |
| CT-EXTRACT-18 (new) | `data` · Every extracted span lies inside its region's answer text and verifies (FR-EXTRACT-14). | New | `M-JUDGE`, `M-INTEG` |
| CT-PKG-24 (new) | `behaviour` · A published criterion always has a scoring model; FR-PKG-29's default applies when undeclared, identically on every build path, and the package records the default taken. | New | `M-AGG`, `M-ORCH`, `M-STATS`, `M-CONSOLE` |
| CT-AGG-14 | Amend: "… declared constants, not tuned ones … **They are resolved once per run (FR-CONF-38), frozen into `RunConfig` and recorded on the run row (FR-AGG-21); the holistic multiplier default is 0.95 (FR-AGG-22).**" | **Breaking** (defaults change routing volume): CT-AGG v+1 | operator, `M-STATS`, `M-REVIEW`, `M-ORCH` |
| CT-AGG-25 (new) | `observe` · The aggregate stage reports confidence min/median/max, per-cap fire counts, counts by routing, uncited and reanchored counts (FR-AGG-23). | New | ops, `M-CONFORM` |
| CT-CONF-26 (new) | `config` · `agg_*` keys resolve environment > file > default, refused outside domain, and are frozen per run (FR-CONF-38). | New | `M-AGG`, `M-CONSOLE` |
| CT-REVIEW-09 | Amend: "The blind flow renders no system band, points, narrative, confidence, routing reason, **cited quote or extracted span** before submission … the session reads `submission`, `criterion`, **the package's band set and the canonical artifact's region text and page refs** only and cannot join to `criterion_score`, **`verdict` or `extraction`** (FR-REVIEW-27)." | **Breaking** (widens an "only" in a blindness promise; the CT-REVIEW-09 census re-verifies) | `M-CONSOLE`, `M-STATS` |
| CT-REVIEW-26 (new) | `data` · Every label carries real `run_id`, `cohort_id`, `student_ref`, `score_id`, `package_version_id`, `backend_profile`, `panel_config`, `origin` ∈ {base, escalation, random_arm}, and draw-time `routing` (FR-REVIEW-25/29). | **Breaking for readers of the old mis-keyed values** | `M-STATS`, `M-CONSOLE` |
| CT-REVIEW-27 (new) | `behaviour` · A draw closes only by Finish, Skip or review-window lapse, never by finalization; blind marks are drafts until it closes (FR-REVIEW-26/30). | New | `M-STATS`, `M-CONSOLE`, `M-PIPE` |
| CT-PIPE-16 (new) | `behaviour` · `promote_administration` promotes a run's administration exactly once, when its draw closes, and never while the draw is open (FR-PIPE-21). | New | `M-CONSOLE`, `M-STORE` |
| CT-CONSOLE-57 (new) | `behaviour` · With an R₁ pending, the console's start-run plans the R₁ pass beside the normal run; the class is delivered under R₀ and R₁ goes live only from the next class, after both gates pass (FR-CONSOLE-90, FR-CALIB-18). | New | `M-CALIB`, `M-UI` |
| CT-STATS-27 (new) | `behaviour` · Routing arms: escalated = {queued, reviewed, provisional}, auto = {auto}; triage in neither (FR-STATS-30). | **Breaking** (arm membership) | `M-CONSOLE` |
| CT-STATS-28 (new) | `behaviour` · `promote` is idempotent per administration and writes an explicit absence reason for a skip or an empty finish (FR-STATS-33). | New | `M-REVIEW`, `M-CONSOLE`, `M-PKG` |
| CT-STATS-29 (new) | `data` · A multi-criterion administration's `agreement_kappa` is NULL and its figures are per criterion; a consumer reading only `agreement_kappa` reads "no figure" for every real test (FR-STATS-32). | New (a non-promise made explicit) | `M-CONSOLE`, `M-PKG` |
| CT-STORE-20 (new) | `behaviour` · `purge_cohort` succeeds for a promoted administration and its refusal names what to do (FR-STORE-22). | New | `M-CONSOLE` |
| CT-CONSOLE-55 (new) | `data` · The validity read never merges atomic and holistic, never places a prior record in the current position, and every figure carries its n and `too_few` (FR-CONSOLE-80). | New | `M-UI` |
| CT-CONSOLE-56 (new) | `security` · While a blind draw is open, no teacher-facing read returns a drawn line's band, points, reason, quotes or feedback (FR-CONSOLE-89); the blind-seats read carries no field derived from grading (FR-CONSOLE-83). | New | `M-UI` |
| CT-CONSOLE-17 | Amend: the calibration rows are implemented (FR-CONSOLE-86); `MVP_ABSENT_TOUCHPOINT` is withdrawn. | Breaking (census expectation) | `M-CALIB`, teacher |
| CT-SETUP-11 | Amend: "Calibration papers are stored with the package **with the teacher's bands, and are graded by `M-CALIB` (FR-SETUP-20, FR-CALIB-17)**." Withdraws "not used". | **Breaking** | `M-PKG`, `M-CALIB` |
| CT-CALIB-15 | Amend: "Triage, dual-scoring, back-translation **and elicitation** ship with this delta (ADR-59)." | **Breaking** (phasing) | `M-CONSOLE` |
| CT-CALIB-18 (new) | `security` · No marked example, its system score or a teacher example band reaches results, exports, review, labels or `aeh.stats` (FR-CALIB-17). | New | `M-STATS`, `M-CONSOLE`, `M-REVIEW` |
| CT-CONFORM-18 (new) | `data` · Every conformance agreement report carries κ and ordinal α beside exact/adjacent agreement (FR-CONFORM-19). | New | ops |
| CT-CONSOLE-56 | **Amend (r2, D6):** "… no teacher-facing read returns a drawn line's band, points, reason, quotes or feedback, **nor the total, grade or range of a student with a drawn line** (FR-CONSOLE-89) …" | Additive (a stronger promise; the census widens) | `M-UI` |
| CT-INTEG-19 | **Amend (r2, D7):** "… returns a span only for a non-empty text with exactly one occurrence **within the unit's region when one is supplied, else within the document** (FR-INTEG-13)." | Additive (callers that pass no region see the old behaviour) | `M-JUDGE`, `M-EXTRACT` |
| CT-CONSOLE-58 (new, r2) | `data` · The review-queue read is `build_queue`'s result: its header numbers equal the service's, groups precede items, every item carries `why_flagged` in words and never a confidence number, and no deterministic, blind-sample or random-arm item is present (FR-CONSOLE-91). | New | `M-UI` |
| CT-CONSOLE-59 (new, r2) | `data` · The results and student reads carry M-GRADE's boundary fields unchanged; a grade with `boundary_at_risk` is served with `score_low`/`score_high`, never as a point alone (FR-CONSOLE-94). | New | `M-UI` |
| CT-UI-12 (new, r2) | `behaviour` · The SPA's invariants 2, 10 and 16: no numeric score input exists on any route; feedback renders before the band on every view that shows both; every band shown is an editable band control (FR-UI-47/48; FR-CONSOLE-07/15/20 carried to the SPA). | New | teacher, `M-CONSOLE` |
| CT-CONF-27 (new, r2) | `config` · A local model block carries `served_as`; `edge-local` start refuses a local block without it, naming the block; `served_as` is not hashed into `panel_build_ref` (FR-CONF-40). | New | `M-PROV`, `M-CONSOLE` |
| CT-PROV-33 (new, r2) | `behaviour` · `LocalServerProvider` sends `served_as` as the wire `model` and never the weights path; `resolved_build` is the pinned `build_id` (FR-PROV-47). | New | `M-ORCH`, `M-CONFORM` |
| CT-PKG-25 (new, r2) | `data` · Every published criterion has `scoring_model_source` ∈ {declared, default, teacher}; every judged band of a published version has a non-empty descriptor (FR-PKG-30, FR-AUTHOR-33). | New | `M-AUTHOR`, `M-JUDGE`, `M-CONSOLE` |
| CT-AUTHOR-28 (new, r2) | `behaviour` · A draft with a descriptor-less judged band carries an open question for it and is not approvable until answered (FR-AUTHOR-33). | New | `M-CONSOLE`, `M-UI` |
| CT-PIPE-17 (new, r2) | `security` · Under `edge-local` with the recorded provider, a complete run makes zero network calls (FR-PIPE-22). | New | `M-CONFORM`, operator |
| CT-PROV-09 | Amend Consumers (r2): the run start and the reading job on `dev-ci` now call `verify_retention` (FR-PROV-48). | Additive | `M-ORCH`, `M-CONSOLE` |

| CT-PIPE-01 | Amend Consumers: add `M-CALIB` (FR-CALIB-17 grades the examples through `run_to_completion`). | Additive | `M-CALIB` |
| CT-PIPE-15 (new) | `observe` · The run trace carries a `validity` stage after finalization with labels claimed, figures computed and each absent figure's reason (FR-PIPE-20). | New | `M-CONSOLE`, `M-CONFORM` |

The new dependency edge `M-CALIB → M-PIPE` is backed by CT-PIPE-01 (amended above); M-CALIB's
Requires gains `M-PIPE | CT-PIPE-01 | the examples are graded by the same headless driver as a class`.

## 5. Design decisions (ADRs)

**ADR-50 (unchanged, D2).** A confident Jev decision confirmed by one LLM judge stays final. This
delta adds measurement only (FR-STATS-32, FR-CONSOLE-88, FR-UI-46). Changing the default remains a
separate decision once the measurements have data.

**ADR-54 — Quote-anchored relocation, not offset tolerance.** *Context:* live judges cannot count
bytes, and the prompt never asked for the quoted text (SV-11). *Options:* (a) require exact
offsets; (b) accept offsets within ±k bytes; (c) require the quote and relocate to its unique
occurrence. *Decision:* (c). *Consequences:* forgery protection is unchanged, because the words must
be the document's own bytes; a quote occurring twice is refused, so relocation is never a guess;
`reanchored` is stored and counted, so a judge that relies on it is visible.

**ADR-55 — Structural atomic default (D3).** *Context:* NFR-SETUP-02 / CT-SETUP-04 make the
classifier default `holistic` on unclear cases, but the CLI and console build paths never run the
classifier and default everything to holistic. *Decision:* where no model is declared, an
evidence-checklist aspect or a two-band line is `atomic` (FR-PKG-29); these are not "unclear
cases" but presence checks by construction. The classifier's own default (NFR-SETUP-02) is
unchanged where it runs. *Consequences:* R51's atomic side is populated; base panel depth falls to
one for those lines; the teacher sees and can override the choice (FR-UI-37).

**ADR-56 — Holistic harder, not never (D4).** *Context:* α × 0.85 can never reach 0.90. *Decision:*
multiplier 0.95 with threshold 0.90 (FR-AGG-22), as frozen-per-run knobs (FR-AGG-21).
*Consequences:* a near-unanimous, cited, uncapped holistic panel auto-accepts; the numbers are
declared assumptions that Phase 3/4's data will tune, by teacher decision.

**ADR-57 — M-PIPE owns promotion, on draw close only.** *Context:* `promote` has no caller.
M-REVIEW cannot call it: M-STATS already depends on M-REVIEW, so that edge would be a cycle.
Finalization cannot be the trigger: it runs on run completion (FR-GRADE-10; `console/driver.py:212`),
before any teacher marks, and FR-STATS-33's idempotency would then discard the later blind marks.
*Decision:* `promote_administration` in M-PIPE, the composition root that already sits above every
stage, called when the draw closes: Finish, Skip, or review-window lapse (FR-PIPE-21,
FR-REVIEW-30). *Consequences:* grades still finalize at once (R60); a run whose sample is never
closed has no record and says so; the console computes no statistics; purge of such a class asks
the teacher to finish or skip first (FR-STORE-22).

**ADR-58 — Blind first, drawn marks held back.** *Context:* the blind sample is reached after the
results, so the teacher has seen the system's marks (SV-19). *Options:* (a) offer on Results;
(b) put the whole results screen behind the offer; (c) offer first and hold back only the drawn
lines. *Decision:* (c). *Consequences:* blindness holds for the drawn answers without withholding
any grade (R60); everything else on Results is visible at once.

**ADR-59 — The teacher's marked examples ship now (D5).** *Context:* HLD §11.2 placed elicitation
in a later phase, and FR-SETUP-15 stores papers unused; the user decided the teacher's graded
examples must be part of the UI. *Decision:* build the setup step on the existing `aeh.calib`
(FR-SETUP-20/21, FR-CALIB-16…19); the per-run blind sample remains the only accuracy evidence.
*Consequences:* FR-SETUP-15, CT-SETUP-11 and CT-CALIB-15 are amended; example grading costs one
small run (NFR-CALIB-05); the examples become a reference set for model changes (FR-CALIB-19).

**ADR-60 (r2) — The SPA review queue is M-REVIEW's queue, rendered.** *Context:* the HLD's S9
(budget, ranking, groups, why-flagged) exists in `ReviewService` and on the legacy page; the SPA
shows a list (SV-23). *Options:* (a) a new SPA-side ranking; (b) serve `build_queue`'s result and
render it; (c) leave the legacy page as the queue. *Decision:* (b). *Consequences:* no second
ranking to drift; the legacy S9 stays an audit read; `record=False` keeps a screen render a read,
and **Go** with a budget is the one write-free rebuild; group decisions reuse `act_on_group`, so a
click on 210 papers is 210 labels (CT-REVIEW-13).

**ADR-61 (r2) — `served_as` is an address, `build_id` is the identity.** *Context:* the local
provider sends the weights path as `model` and no server accepts it (SV-32). *Options:* (a) derive
the served name from the file name; (b) make the served name the identity; (c) add `served_as`
beside `build_id`. *Decision:* (c). *Consequences:* the audit record keeps naming the exact
weights and hash (R30, §6.7), the validation record's key is unchanged (CT-CONF-07), and renaming
a model in the server is a config edit, not a new grader. (a) was rejected because Ollama names
carry tags the file name does not; (b) because a name is not a build.

**ADR-62 (r2, D6) — Drawn students' totals are held back while the draw is open.** *Context:* the
test plan's OQ-1: FR-CONSOLE-89 kept drawn points in the total, so *total − visible lines* revealed
a drawn line's mark on a single-line question. *Options:* (a) hide the total for the whole class;
(b) draw at most one line per student and accept the channel; (c) hide the total, grade and range
of the drawn students only. *Decision:* (c). *Consequences:* blindness holds in the strict sense
(inv. 11: unreachable, not discouraged) for about fifteen students; every other student's total is
visible at once; exports carry every total, so nothing is withheld (R60). **Pending the user's
confirmation**; the test plan's TC-CONSOLE-124 asserts it.

**ADR-63 (r2, D7) — Relocation is scoped to the unit's region.** *Context:* OQ-2: a quote unique in
the document but outside the question's answer would count as evidence for that criterion.
*Decision:* `relocate_span` takes the region and searches its answer text only; whole-document
search remains for callers without a region. *Consequences:* a judge that quotes another answer is
refused, not credited; TC-INTEG-23 becomes a written-ahead case keyed on `relocate_span`.
**Pending the user's confirmation.**

## 6. Data flow — one administration, end to end

```mermaid
sequenceDiagram
    participant T as Teacher (SPA)
    participant C as M-CONSOLE
    participant K as M-CALIB
    participant P as M-PIPE
    participant R as M-REVIEW
    participant S as M-STATS
    T->>C: Setup: upload + mark examples (FR-UI-44)
    C->>K: grade examples (purpose=calibration cohort)
    K->>P: score under R0 (FR-CALIB-17)
    K-->>T: differences by cause + ≤6 questions (FR-UI-45)
    T->>C: answer / skip → R1 or R0 (gates on first class)
    T->>C: Start run (states coming sample, FR-CONSOLE-82)
    C->>P: run (citations verify or relocate, FR-JUDGE-40)
    P-->>T: "Mark n answers first, or skip" (FR-UI-39)
    Note over P: grades finalize now (R60); the draw stays open
    T->>R: drafts per seat (answer + descriptors shown) → Finish (draw closes)
    C->>P: promote_administration (FR-PIPE-21)
    P->>S: promote (once per administration)
    S-->>C: per-criterion κ, n, too_few, disagreements, package record
    C-->>T: comparison (FR-UI-41) → Results block (FR-UI-38)
```

## 7. Migrations

Each lands in its owner's chain with the tier pin in `COMPLETE_SCHEMA_VERSIONS` bumped in the same
change (CLAUDE.md).

| ID | Tier | Owner | Change |
|---|---|---|---|
| J1 | cohort | `M-JUDGE` | `verdict.reanchored INTEGER NOT NULL DEFAULT 0 CHECK (reanchored IN (0,1))` |
| R1 | cohort | `M-REVIEW` | `blind_draft (run_id, submission_id, criterion_id, band, updated_at, PRIMARY KEY (run_id, submission_id, criterion_id))` |
| S1 | cohort | `M-STORE` | `cohort.purpose TEXT NOT NULL DEFAULT 'class' CHECK (purpose IN ('class', 'calibration'))` (the `cohort` row lives in each cohort file, `store/migrations.py:137`). Declared in M-STORE, not M-CALIB, because M-CALIB may be absent or disabled (the precedent at `store/migrations.py:389`). |
| P1 | durable (Tier P) | `M-PKG` | `calibration_example_mark (package_version_id, document_id, criterion_id, band, marked_at, PRIMARY KEY (package_version_id, document_id, criterion_id))` |
| P2 | durable | `M-PKG` | `package_validation.absence_reason TEXT CHECK (absence_reason IN ('skipped', 'none_marked'))`, `package_validation.unmarked_count INTEGER NOT NULL DEFAULT 0` |
| P3 (r2) | durable (Tier P) | `M-PKG` | `criterion.scoring_model_source TEXT NOT NULL DEFAULT 'declared' CHECK (scoring_model_source IN ('declared', 'default', 'teacher'))`, `criterion.scoring_model_confirmed_at TEXT` (FR-PKG-30). Pre-P3 rows read as `declared`, which is what they were. |

No migration needed for r2's other changes: `served_as` lives in the frozen run config JSON (`orch/schema.py:270`) like the other `ModelRef` fields; the reading job's spend and the retention probe's cost are job and run metrics rows; the whole-grade confirm/skip are `audit_record` rows.

No migration needed for:
- The label table: it already has every column FR-REVIEW-25 needs, and `origin`/`routing` carry no CHECK constraint (`review/schema.py:35-38`), so `random_arm` is accepted.
- The anomaly baseline: `validation_record` already has `expected_mean`/`expected_sd`/`expected_histogram` (`pkg/schema.py:749-751`).
- The aggregation knobs: they go into the run row's frozen `run_config` JSON (`orch/schema.py:270`).

## 8. Live acceptance (real OpenRouter, panel profile)

Run after implementation with `tools/live_validity_check.py` (FR-CONFORM-20) and a console walk.
The baseline to beat (2026-11-13):

| Measure | Run A (smoke) | Run B (panel) | Target |
|---|---|---|---|
| Judge replies refused at verification | 94 / 100 | 365 / 409 | ≤ 5 % |
| Cited share of surviving verdicts | 0 / 6 | 0 / 42 | ≥ 70 % |
| Strong paper (E7-001) lines scored | 0 / 4 | 0 / 4 | 4 / 4 |
| Distinct confidence values | 1 | 2 | ≥ 3 |
| Auto-accepted cells | 0 | 0 | ≥ 1 atomic |
| Jev-accepted cells reaching a score | 0 / 2 | 0 / 3 | all |
| `routing_policy_validity` | no_data | no_data | a verdict or an explicit min-n absence |

Console walk, each step visible without scrolling at 1280×720: build ENG7; mark the four sample
sheets as examples; see differences with no rate; answer or skip; ingest; run (start states the
sample); on completion the blind offer; mark from the answer text, finish, see the comparison;
Results shows the agreement block with n and "too few"; the test's page shows the record; a second
class that skips shows the absence sentence; purge of the first class succeeds.

**r2 additions to the walk:** on Review, type 30 minutes and **Go**; the header's four numbers; a
group above the items with **Apply to all**; one item accepted, one changed, one skipped; the
whole-grade sample offered after the blind sample and confirmed; a student whose grade shows as a
range, and the finalize sentence naming how many could move a grade; the footer on every grade
view; the monitor's "line c of n · grader j of m" during the run; the physics class's doubled tick
shown as a crop on Parked.

**The local leg (r2, FR-CONFORM-21), on the developer box:** a local OpenAI-compatible server with
a small instruct model and a small vision model, `served_as` set, `edge-local`, decision engine
off. Baseline: nothing (the path has never run). Targets: every `served_as` probe accepted; 4 of 4
sheets read; the §8 pipeline rows; zero network calls on the recorded twin (FR-PIPE-22). The
result is reported as a smoke of the wire path and the pipeline. It is not the §8.5 hardware gate.

## 9. Decisions (user, 2026-11-13)

| # | Question | Decision |
|---|---|---|
| D1 | Plan format | Roadmap first, then this delta |
| D2 | ADR-50 Jev-final | Keep as is; add measurements |
| D3 | Default scoring model | Checklist parts (and two-band lines) atomic |
| D4 | Holistic auto-accept | Harder, not never |
| D5 | The teacher's graded examples | The blind sample is the accuracy evidence; the teacher's marked examples are a required UI setup step, for rubric clarity and as a reference set, never an accuracy figure |
| D6 (r2, **made here, pending confirmation**) | Test plan OQ-1: *total − visible lines* reveals a drawn line's points | Hide the drawn students' total, grade and range from teacher-facing reads while the draw is open; exports unaffected (ADR-62, FR-CONSOLE-89, CT-CONSOLE-56) |
| D7 (r2, **made here, pending confirmation**) | Test plan OQ-2: relocation scope | A quote relocates only within the unit's region (ADR-63, FR-INTEG-13, CT-INTEG-19) |

## 10. Open questions

1. FR-JUDGE-40: `reanchored` is stored per verdict (migration J1). Confirm, or count only in the stage report.
2. FR-EXTRACT-14: where extraction offsets come from (model or mapping) — located by the implementing story.
11. (r2) FR-CONF-40: `served_as` as the field name, and whether the deployment tutorial should list the names Ollama, llama.cpp and vLLM each expect.
12. (r2) FR-PROV-48: the retention probe's shape per provider and its cost per run start; whether `dev-ci` test days accept one extra call per build.
13. (r2) FR-CONFORM-21: which small local models the developer-box smoke uses (Assumption in NFR-PROV-12: a ≤ 4B instruct model and a small vision model, served by llama.cpp or Ollama).
14. (r2) FR-UI-50: the exact range wording once a boundary table is absent (points only: *"<low>–<high> points until …"*).
3. FR-CONF-38: the cap values stay code-declared; confirm they need not be knobs.
4. FR-AGG-22: 0.95 / 0.90 as starting values.
5. FR-CONSOLE-89 / ADR-58: hold back only the drawn lines (decided here, ADR-58); revisit if teachers find it confusing.
6. FR-REVIEW-27: answer as transcribed text with a page link (decided here); confirm.
7. FR-SETUP-21: refuse a marked scan rather than strip annotations (decided here); and how marks are detected, since the transcriber emits no annotation markers today.
8. FR-CALIB-18: dual-score on the first class graded with the test; confirm the declared threshold value per institution (CT-CALIB-13, Assumption 0.10).
9. FR-STATS-36: the live-tier cost budget for MVVP runs.
10. FR-UI-38 / FR-UI-45: final teacher copy, after a console-clarity review.

## 11. Handoff

This delta is stage 1. Next:

```bash
/create-test-plan docs/design/statistical_validity_design_delta.md
```

The `CT-*` changes in §4 are the contract and regression layer. Breaking: CT-AGG-14 (defaults),
CT-REVIEW-09 (the blind seat's reads widened), CT-REVIEW-26 (label keys), CT-STATS-27 (arms),
CT-CONSOLE-17, CT-SETUP-11, CT-CALIB-15 — so `M-STATS`, `M-REVIEW`, `M-ORCH`, `M-CONSOLE`,
`M-PKG` and `M-CALIB` re-verify. r2's clauses (CT-CONSOLE-58/59, CT-UI-12, CT-CONF-27, CT-PROV-33,
CT-PKG-25, CT-AUTHOR-28, CT-PIPE-17) are new, and its two amendments (CT-CONSOLE-56, CT-INTEG-19)
are additive. The plan must carry three journey tests by name: the **reply-shape round trip**
(FR-JUDGE-42), the **validity journey** (run → blind through the console API → recorded
per-criterion figures → results read; and the skip path), and the **air-gapped journey**
(FR-PIPE-22: `edge-local`, recordings, zero network calls), plus the payload censuses CT-CONSOLE-56
and CT-CALIB-18, the SPA invariant census CT-UI-12, §8's live walk and the local leg.
Order: Phase 0 (FR-JUDGE-40…42, FR-INTEG-13/14, FR-EXTRACT-14) first; FR-PKG-29, FR-AGG-21…23,
FR-CONF-38/39, FR-REVIEW-25/29 and FR-STATS-30/31 alongside; then promotion (FR-REVIEW-30,
FR-PIPE-20/21, FR-STATS-32…34, FR-STORE-22); then the screens, with §3.7's review queue, ranges,
footer and whole-grade sample beside the blind screens (they share the results reads); the
examples (§3.4.4) after Phase 0 and FR-PKG-29; the offline profile (FR-CONF-40, FR-PROV-47,
FR-PIPE-22, FR-CONFORM-21) in parallel with Phase 0, since it touches only M-CONF, M-PROV and the
tools; Phase 4 last.
