# Statistical Validity Roadmap

**Purpose.** Close the gaps in `docs/statistical-validity-gap-analysis.md` (SV-01 … SV-17), so that a teacher who finishes a run sees, on the results screen, how far the system's marks agree with their own blind marks, chance-corrected, with the sample size and an honest qualifier. Along the way the marks themselves have to be complete and unbiased enough for that figure to mean something.

**Status.** Approved; turned into `docs/design/statistical_validity_design_delta.md` (1.16-delta, 2026-11-13), which supersedes this roadmap where they differ (notably: promotion is owned by M-PIPE and fires on draw close, not at finalization). This is **not** the design delta: it mints no `FR-*`/`CT-*` IDs. Once it is approved, `/detailed-design-generator` (delta mode) turns it into requirements, then `/create-test-plan` and `/plan-to-issues` follow (§8).

**Evidence base.** The gap analysis, two live OpenRouter runs on 2026-11-13, and the artefacts in `scratchpad/stat-validity-2026-11-13/` (untracked).

---

## 1. Decisions already taken (user, 2026-11-13)

| # | Question | Decision | Effect on this plan |
|---|---|---|---|
| D1 | Plan format | Roadmap first, design delta after approval | This document |
| D2 | ADR-50: a confident Jev answer + one confirming judge is final | **Keep as is**; add the measurements | Phase 4 builds per-engine κ, the gate calibration and the non-inferiority status and shows them; it does not change the default. Revisit when the measurements have data. |
| D3 | Default scoring model when the author does not say | **Checklist parts atomic**; `bands` / `general` lines stay holistic | Phase 1, W1.1 |
| D4 | R50's holistic "lower auto-acceptance ceiling" | **Harder, not never** | Phase 1, W1.2 |
| D5 | What the teacher's own graded examples are for (§7.0) | **Decided (2026-11-13).** The per-run blind sample is the accuracy evidence. The teacher's own marked examples are **a required part of the UI** (a setup step, recommended, never blocking): the system grades them, shows where it read the rubric differently, and asks the teacher's capped questions. They are never pooled into, or presented as, the accuracy figure | Phase 3, W3.3 / W3.5; W3.8 (the marked-examples feature, which supersedes FR-SETUP-15's "stored, not used") |

## 2. Principles

1. **Fix grading before measuring it.** Today every judge reply that cites evidence is refused (SV-11), so only uncited verdicts survive and the strong paper is never graded. A κ over that population describes the wrong class. Phase 0 comes first and blocks everything after it that needs a live figure.
2. **Compose, don't rebuild.** The statistics library is correct and tested. The work is wiring (who calls `promote`, when), data quality (what a label carries) and display. Re-implementing any `aeh.stats` function is out of scope.
3. **Every phase ends on a live check, not just a green suite.** The defects here were invisible offline because the recorded fixtures do not behave like live models. Each phase's exit criterion includes a live re-run of the two configurations from the gap analysis (§7).
4. **The test that would have caught it ships with the fix.** Two are named explicitly: the *reply-shape round trip* (W0.3) and the *validity journey* (W2.7).
5. **The four seams** (CLAUDE.md): every constant touched here that is environment-sensitive becomes a knob (W1.2), and every stage reports what it did (W1.4, W2.3).
6. **Teacher-facing language** (console clarity rules): no ids in teacher text, the outcome visible without scrolling, every figure with its size and limits.

## 3. Phase overview

| Phase | Goal | Gaps | Depends on | Exit (one line) | Size |
|---|---|---|---|---|---|
| **0** | Grading is complete: citing verdicts are accepted, the strong paper is graded | SV-11; SV-16 (diagnosis part) | none | Live: verification refusals ≤ 5 % of judge replies; every sheet scored on every line | M |
| **1** | Confidence and routing respond to evidence | SV-14, SV-16, SV-05 | 0 | Live: confidence varies with α; some cells auto-accept; stage trace shows cap counts | M |
| **2** | Validity evidence is recorded, scoped and complete | SV-01, SV-12, SV-17, SV-13, SV-07, SV-15 | 0 (live exit), 1 (routing arms) | Recorded journey: run → blind → record with per-criterion scoped figures; routing verdict computable; purge works | L |
| **3** | The teacher marks a sample blind, then sees how the system compared | SV-02, SV-06, SV-10, SV-18 … SV-22 | 2 | Live console walk: the finished run offers the blind sample first; the teacher marks it reading the answers, with no system mark on screen; the results show per-question agreement with n and qualifier; the package shows its cumulative record | L |
| **4** | The graders themselves are measured (incl. Jev) | SV-03, SV-08, SV-09 | 2 | Operator sees per-engine agreement, Jev gate calibration, conformance with κ; protocol runs on panel change | M |

Phases 0 and 1 change grading behaviour; 2 and 3 add measurement and display; 4 adds grader-level measurement. Phase 2's recorded-tier work can start in parallel with Phase 0 (it does not need live models); only its live exit waits.

---

## 4. Phase 0: make grading complete and unbiased

**Why first.** The live runs accepted 48 verdicts and every one was uncited. The design's citation discipline (R42, §7.3 item 3, FR-JUDGE-12) is inverted: citing is punished, silence is rewarded. Strong answers, which a judge cites in order to credit, are refused; blank answers, which need no quote, are accepted.

### W0.1 Judge citation contract: quote-anchored citations (SV-11)

**Change.**
- The judge reply's `cited_spans` asks for the **quoted text** with its offsets: `[{"start": <byte offset>, "end": <byte offset>, "text": "<the exact words quoted>"}]` (`judge/prompt.py:91`, `_REPLY_FIELD_SHAPES`). This is also what the recorded fixtures already contain.
- Verification stays byte-exact and model-free (FR-INTEG-01). Proposed rule for the delta, **quote-anchored re-location**:
  1. If `raw[start:end] == text`, it verifies as today.
  2. Otherwise, if `text` occurs **exactly once** in the canonical document, re-anchor the span to that occurrence and record that it was re-anchored.
  3. Otherwise (absent, or ambiguous with several occurrences), refuse as today.

  Forgery protection is unchanged: the quoted words must be the document's own bytes. Only a model's inability to count bytes stops being fatal.
- Keep `_verifies_as_pseudonymized` working with the same rule (#593).
- Offsets-only spans copied from the offered evidence (same start and end as an extracted span) resolve to that span's text before verification. That covers judges that copy offsets, as the logged gpt-6-luna reply did.

**Decision for the delta.** Whether re-anchoring (step 2) is allowed, or whether the judge must get the offsets right. Recommendation: allow it, record `reanchored = true` on the verdict, and count it in the stage trace. A judge whose citations are mostly re-anchored is a signal worth seeing, not a reason to drop a correct grade.

**Files.** `judge/prompt.py`, `judge/replies.py` (`_refuse_unverified_citations`), `integ/verification.py` (a re-anchor helper next to `verify_span`; `verify_span` itself stays the strict predicate), `judge/schema.py` (a `reanchored` column if adopted; that is a cohort migration, so the cohort tier pin moves in the same change, per CLAUDE.md "Store opens require the full migration chain").

**Acceptance.**
- A reply in the live shape (text present, offsets off by k bytes, quote unique) is accepted and stored as cited.
- A reply quoting words the document does not contain is refused (the forged-citation fixtures, F-ADV-*, still pass).
- An ambiguous quote is refused.
- An offsets-only reply matching an offered span is accepted.

### W0.2 Extraction span alignment (SV-11, second defect)

**Problem.** The first extracted span offered for E7-002/C1a has the text `untrusted_content=1 -->Tomas lights`: it starts inside the region comment, about 23 bytes before the answer.

**Change.** Find where extraction computes offsets: whether the extraction model returns them, or they are mapped from a rendered view that differs from the canonical bytes. Then:
- make extracted spans land on answer text only, never inside `<!-- region … -->` markup;
- refuse or trim a span that crosses a region boundary;
- apply W0.1's quote-anchored rule to extraction too, if extraction asks a model for offsets.

**Acceptance.** On the ENG7 and PS9 samples, no extracted span's text contains region markup; every extracted span verifies.

### W0.3 The reply-shape round trip (the test that was missing)

**Change.** A contract test that builds a judge reply **exactly in the shape the prompt declares** (generated from `_REPLY_FIELD_SHAPES` / `REPLY_FIELDS`, not hand-written), runs it through the parser and `_refuse_unverified_citations` against a real canonical document, and asserts it is accepted. The same for the extraction reply format (TC-REG-16's sibling). Add a recorded fixture set whose judge replies follow the live prompt's shape, so the recorded tier exercises the live contract.

**Why.** Recorded fixtures with `text` kept the suite green from 2026-10-10 while live judges were told to omit it.

### W0.4 Re-measure "evidence insufficient" (SV-16, diagnosis)

In Run B judges set `evidence_sufficient = false` on 33 of 42 surviving verdicts, all of them uncited. After W0.1/W0.2, re-run and re-measure.
- If the rate falls with citations restored, the cause was SV-11 and no further change is needed.
- If it stays high, inspect the prompt semantics of `evidence_sufficient` and the extraction depth (0–1 spans per cell in Run A), and fix in the delta.

The phase exit records the measured rate either way.

### Phase 0 exit (live, both configurations of §7)

- Verification refusals ≤ 5 % of judge replies (today 94 % in Run A and 89 % in Run B: every reply that cited anything).
- Every sheet that intake admits has a score on every judged line (today the strong paper has none).
- At least 70 % of surviving verdicts are cited (today 0 %).
- `evidence_sufficient = false` rate recorded and explained.
- A Jev-accepted cell reaches a score, confirmed or set aside by FR-JUDGE-39 (today all are quarantined).

---

## 5. Phase 1: make confidence and routing respond to evidence

### W1.1 Checklist parts default to atomic (SV-14, decision D3)

**Change.** When a spec line declares no `scoring`:
- a line with `component_of` (an evidence-checklist aspect) defaults to `atomic`;
- a line whose bands are exactly two (present/absent style) defaults to `atomic`;
- `bands` and `general` lines with more than two bands stay `holistic` (R49's preserve-as-written).

The same default applies on both build paths, `pipeline/packages.py:442` (CLI) and `author/spec.py` (console authoring, which writes no `scoring` key today). The authored draft's review screen shows the model per line in teacher words ("marked as a simple check" / "marked as an overall judgement") so the teacher can see what was decided (R49: the teacher confirms decomposability).

**Acceptance.** The ENG7 spec builds with C1a/C1b `atomic` and C2/C3 `holistic`; a console-authored checklist does the same; an explicit `scoring` always wins.

### W1.2 Holistic is harder, not never; constants become knobs (SV-16, decision D4, seam 3)

**Problem.** A holistic cell's best possible confidence is α × 0.85 ≤ 0.85, below its 0.90 threshold.

**Change.**
- Re-set the holistic pair so a **unanimous, fully cited, uncapped** holistic panel can auto-accept, but only with near-unanimity. Proposed: holistic multiplier 0.95 with threshold 0.90, which needs α ≥ ~0.95 (and atomic stays 0.80). The delta records the numbers as Assumption-class with this rationale.
- Turn the aggregation constants into frozen-per-run knobs: auto thresholds (atomic, holistic), uncited and holistic multipliers, cap table. Resolved in `conf` like the other knobs (`HARNESS_AGG_*`), frozen into `RunConfig`, recorded on the run row, read back on resume. `aggregate` keeps reading only its `config` argument (CT-AGG-01 holds).

**Acceptance.** A table-driven test: unanimous cited holistic → auto; one dissent → queued; any adverse cap → queued. A changed knob is frozen at run start and survives a resume.

### W1.3 A live profile that can show agreement (SV-05)

**Change.**
- Ship `docs/live-tests/config/live-test.panel.toml`: three families, three escalation judges, random arm at the default 0.07, with a comment that a class under ~40 cells draws almost nothing at 0.07 and how to raise it for a test.
- Relabel the existing one-judge file as a smoke profile whose header says it cannot show agreement.
- Update `docs/live-tests/README.md` and the deployment tutorial.
- Model pins checked on openrouter.ai before shipping. The gap analysis' Run B pins were not verified.

### W1.4 Stage-level observability for confidence (seam 4)

**Change.** The run result's aggregation stage reports:
- the confidence distribution (min / median / max);
- the count of cells where each cap fired;
- auto / queued / provisional counts;
- the count of uncited verdicts;
- the count of re-anchored citations (W0.1).

The "0.25 on every cell" and "48 of 48 uncited" conditions would then have been visible in the first live run's JSON.

### Phase 1 exit (live, panel configuration)

Confidence is not constant: at least three distinct values across cells. At least one atomic cell is auto-accepted. The stage trace shows cap counts, and no cap fires on more than half the cells without an explained cause.

---

## 6. Phase 2: record validity evidence correctly

The recorded-tier work in this phase can run in parallel with Phase 0.

### W2.1 Blind labels carry their real identity and scope (SV-12)

**Change.** The blind write path (`console/effects.py:412-445` → `ReviewService.submit_blind` → `review/blind.py`) writes:
- the run id (not the cohort);
- the student ref (not the submission id);
- `score_id`;
- `package_version_id`;
- `backend_profile` and `panel_config` (from the run's frozen config);
- `assignment_type` where the package declares one;
- `origin` from the cell's real provenance: `base`, `escalation` or `random_arm`, derived from its work units. This replaces the `"escalation"` fallback at `review/blind.py:350`.

The same audit covers the accept/edit/override label paths, since they share the writer.

**Acceptance.** A blind label written through the console API on a real store has every field above, non-null where the run has the value. `agreement()` over those labels returns a figure with population, backend and panel build set, which the console's scope rule accepts.

### W2.2 Routing-validity arms match the routing vocabulary (SV-17)

**Change.** Decide in the delta which CT-AGG-06 values form each arm. Proposed: escalated arm = `queued`, `reviewed`, `provisional` (routed to the teacher); auto arm = `auto`. Then align `ROUTING_POLICY_ARM_SOURCES` (`stats/settings.py:72-75`).

The label keeps the routing **at draw time**, not after review, so the arm reflects the policy's decision. The random-arm estimate (§7.1: single judge vs panel) reads `origin = 'random_arm'` from W2.1.

**Acceptance.** Seeded admissible labels in both arms give a `discriminating` / `failing` verdict, not `no_data`. Labels from random-arm cells are countable.

### W2.3 Compose `promote` into the administration (SV-01)

**Change.** One owner records each administration. Proposed: M-REVIEW calls `ValidationStats.promote(cohort_id, package_version=…)` (via `open_stats`):
1. after a blind-sample submission completes the draw or the teacher ends it;
2. when the teacher skips the blind sample (W3.3), recording the skip so the record says "no new validation evidence" for a reason;
3. at batch finalization, as a backstop if neither happened.

Idempotent per administration (the record is keyed by package version and cohort; `promote` already claims labels once).

Inside the same call, also compute and store:
- per-criterion figures, atomic and holistic separate (FR-STATS-03);
- the weakest criterion;
- the surface-proxy flags;
- the Jev non-inferiority verdict (FR-STATS-29);
- per-engine agreement (FR-STATS-26) and the gate calibration bins (FR-STATS-27), each `insufficient_data` below its minimum.

The run's stage trace gets a `validity` stage: labels claimed, figures computed, why any figure is absent.

**Display consequence (found while planning).** `promote` sets `agreement_kappa = None` whenever the blind population spans more than one criterion, which is every real test, and carries per-criterion figures in `weakest_per_population`. The display (Phase 3) must read the per-criterion figures. The current rollup's `agreement_kappa`-only read (`console/results_screens.py:118-120`) would keep saying "no evidence" after this wiring.

**Acceptance.**
- After a blind sample on a real store, `package_validation` / `validation_record` hold one row for the administration with `blind_count = n`, per-criterion scoped figures, and the Jev verdict or `insufficient_data`.
- A second call adds nothing.
- A skip writes the absence with its reason.

### W2.4 A graded class can be purged (SV-13)

**Change.**
- Once W2.3 lands, `purge_cohort`'s precondition (audit records, labels, criterion statistics in Tier D) is satisfiable. Confirm that `promote` (or M-REVIEW's promotion of audit records) writes the `audit_record` and `criterion_stats` rows the gate checks, and add whichever is missing.
- Re-key the orphaned written-ahead entry "#68 TC-EXTRACT-14 purge" from the non-existent `aeh.stats:promote_cohort` to the real surface, so its gate test unmarks when promotion lands (CLAUDE.md "writtenahead is load-bearing").
- The console's purge refusal text tells the teacher what to do instead of only what is missing.

**Acceptance.** Run → blind sample (or skip) → finalize → purge succeeds from the console; TC-EXTRACT-14 is unmarked and green.

### W2.5 The anomaly trigger gets its baseline (SV-07)

Verify that `promote` writes `expected_mean / expected_sd / expected_histogram` (fix-gaps plan :532) and that a second run on the same package evaluates `should_escalate`'s anomaly limb. Add a recorded test: two administrations; the second sees a baseline.

### W2.6 Small honesty fixes (SV-15)

- `stats/agreement.py:332-339`: n = 1 returns a "too few to compute" reason, not `no_blind_labels`.
- The blind action reports the rows it wrote.
- The legacy rollup names the population in teacher words.

### W2.7 The validity journey test (the second missing test)

An end-to-end recorded test (and its live twin under the live tier): build package → ingest → run → blind sample through the console API → assert the stored record and the results-screen read show per-criterion agreement with n and the qualifier. A second path skips the blind sample and asserts the absence sentence with its reason. Its absence is why every module passed while the composition never existed.

### Phase 2 exit

- W2.7 green on the recorded tier.
- Live, panel configuration: after a blind sample, the record holds scoped per-criterion figures and `routing_policy_validity` returns a verdict or an explicit minimum-n absence, not `no_data` from empty arms.
- Purge of a graded class succeeds.

---

## 7. Phase 3: the teacher marks a sample, then sees the comparison

### 7.0 The teacher's journey, checked step by step (added 2026-11-13 after review)

The statistics only mean something if the teacher's journey produces honest blind marks. This table walks the console flow (`ui/src`) against the design (HLD §6.8, §7.9's touchpoint table, R21/R40/R62) and names the workstream that closes each gap.

| # | Step | Design | Console today | Closed by |
|---|---|---|---|---|
| 1 | Set up the test | The teacher confirms how each line is scored (R49) | The console's authoring path writes no scoring model, so every line is holistic (SV-14) | W1.1 (shows the model per line in teacher words) |
| 2 | Optionally hand in papers they have already marked ("Mark 10 to 15 calibration papers", setup, once) | Used to find ambiguous rubric lines and ask the teacher about them. **Explicitly not a measure of accuracy:** too few, and chosen by the teacher rather than at random (§3.5, §6.9 "the calibration pass measures nothing") | No SPA screen. The legacy upload page says the papers are "stored with the package for a later version; they are not scored". The touchpoint census still lists the route as implemented (SV-20). The setup seam (`setup/keys_and_policy.py:314`) stores document ids only, with no teacher marks. M-CALIB has no production caller | D5; W3.8 (built now, as a setup step) |
| 3 | Start a run | The blind sample's minutes are reserved in the review budget (§6.8) | Run start says nothing about the sample | W3.3 (says up front: "when it finishes you will be asked to mark N answers, about X minutes") |
| 4 | Run finishes | The teacher marks a random draw **before seeing any system output** (§6.8); strongly recommended, never blocking (R21, R60) | Nothing is offered. The sample is a link inside Review, reached after the teacher has seen the results (SV-06, SV-19) | W3.3 (blind first) |
| 5 | Mark the sample | Mark each drawn answer independently against the line's level descriptions (R40) | The seat shows the student's name, the question and a level drop-down: **no answer and no level descriptions.** The only place the answer can be read is the student page, which shows the system's mark and the graders' quotes beside it, so blindness cannot hold (SV-18) | W3.5 |
| 6 | Finish or skip | One record per administration; skipping is first-class with its cost stated (R62) | Every drop-down choice submits at once. There is no progress count, no change before finishing, no Finish and no Skip control | W3.5, W3.3, W2.3 |
| 7 | See the comparison | Only afterwards, with no way back into the draw (S11, CT-REVIEW-09) | None | W3.3 |
| 8 | Read the results | Per-question chance-corrected agreement with its size and limits (S12, R8) | None. Only a fabricated figure in production code (SV-02, SV-10) | W3.1, W3.2, W3.4 |
| 9 | Next class on the same test | Labels accumulate against the package, so the record becomes reliable over classes (R18, §6.8) | No screen shows a package's record. Since one class rarely reaches 30 blind answers, this is the figure that will eventually say "reliable" (SV-21) | W3.6 |
| 10 | Read the help | The help matches the screens | The teacher guide promises an agreement figure that is never shown, and still warns about generic B1–B5 levels, which the screen no longer uses (SV-22) | W3.7 |

**Correction to the first draft of this roadmap.** W3.3 originally put the blind-sample offer on the results screen. That breaks the design's one condition for a gold label: the teacher would already have seen the system's marks. The offer now comes first.

### W3.1 One read for validity

**Change.** `GET /api/v1/results/validity?run_id=…` returns:
- per judged question: agreement count ("matched you on 8 of 11"), κ (and QWK for ordinal lines), n, the minimum n for a headline (`STATS_MIN_N_FOR_HEADLINE`, today 30), the too-few qualifier, atomic and holistic separate, never merged;
- the disagreements: which student, which question, the teacher's band, the system's band, and the direction (more or less credit than you);
- the absence state with its reason: `not offered yet` / `skipped` / `in progress` / `recorded`;
- the package's prior record, separately labelled with its class, population and backend (S12 display rule);
- per-engine agreement only when it has its minimum labels (Phase 4).

Deterministic (multiple-choice) items never appear in it (R53).

### W3.2 The results screen's agreement block (S12)

On `ui/src/screens/Results.tsx`, visible without scrolling, in the teacher's words. A sketch, not final copy:

> **How closely the marking matched yours**
> On the 11 answers you marked without seeing the system's marks, it gave the same level on 8.
> After allowing for agreement by chance: Q1 (simple checks) 0.0 · Q2 0.33 · Q3 0.50. **Too few answers to rely on yet** (11 of the 30 needed).
> Where it differed, it gave **less** credit than you on all 3: Ana, Q1 · Ben, Q1 · Chloe, Q3. [Review these]

Rules:
- every figure carries its size;
- simple checks and overall judgements are never one number;
- no "accuracy %";
- when there is no blind evidence, the block says why ("You skipped the blind sample for this class, so there is no new evidence about accuracy") and shows the prior record separately, if any.

The bundle is rebuilt by the project's LF procedure (memory: SPA bundle LF build).

### W3.3 Blind first: offer, skip and comparison (SV-06, SV-19)

**Change.**
- **At run start**, the run screen says what will be asked: "When marking finishes you'll be asked to mark about N answers yourself, without seeing the system's marks (about X minutes). It's optional; your class is graded either way."
- **When the run completes**, the teacher's next step is the blind sample, *before* the results: "Mark N answers yourself first, or skip and see the results." Both are one click, and the results stay reachable, so grades are never withheld (R60).
- **While the draw is open**, the drawn answers' system marks are not shown to the teacher on the results or student pages; each shows "hidden until you mark your sample or skip it". Grades are still final, exported and delivered; only the teacher's view is held back. (Open question Q9: hide only the drawn cells, or the whole results screen behind the offer.)
- A first-class **Skip** control with its cost in the same view (R62): "Skipping keeps every mark as it is; the only cost is no new evidence about how accurate the marking is." It calls `ReviewService.skip_blind_sample` through a new console action, which also makes the repeated-skip alert reachable (`BLIND_SAMPLE_SKIPPED_ALERT`).
- **After Finish**, the screen shows the comparison (S11 "sees the comparison only afterwards"): each answer with the teacher's level and the system's, the differences first. There is no route back into the draw (CT-REVIEW-09 holds). Then it leads to the results, where W3.2's block is filled.

### W3.4 Remove the fabricated figure (SV-10)

Move `STANDING_AGREEMENT_FIGURE` (`console/vocabulary.py:447`) and its render branch out of production code into the test doubles that use it.

### W3.5 A blind-marking screen a teacher can actually mark from (SV-18)

**Change.** `GET /api/v1/blind-seats` (`console/screen_reads.py:444`) and `ui/src/screens/BlindSample.tsx`:
- Each seat shows **the student's answer to that question**: the transcribed text of the question's region from the canonical document, with a link to view the page as scanned. The canonical artefact is the teacher's own paper, not system output, so showing it keeps the draw blind.
- Each seat shows **the line's level descriptions** (R40's behaviour anchors), not only the level names, so the teacher marks against the same rubric the judges used.
- **Nothing derived from grading** crosses: no level, no confidence, no cited quotes, no feedback, no flag, no extraction spans (the extracted evidence is system output; the raw answer region is not). This extends CT-REVIEW-09's census to the new fields, and a test asserts it.
- Choices are **drafts until Finish**: a progress count ("7 of 15 marked"), change any choice, then one **Finish** that submits the set. Leaving and returning keeps the drafts. Finish is W2.3's "teacher ends it" trigger. Ending with some unmarked submits the marked ones and says how many were left.
- The label records the actor as the teacher, not `"operator"` (today's hard-coded value), so a gold label is distinguishable from an operator's test entry (W2.1).
- No link from a seat to the student page while the draw is open.

**Acceptance.** A browser test marks a draw reading the answer text, changes one choice, finishes, and sees the comparison. A payload census finds no field derived from grading. A partial finish records n and the unmarked count.

### W3.6 The package's cumulative record (SV-21)

**Change.** On the test's page (the package catalog / Past tests), a "How well this test has been marked so far" line: blind answers collected across classes, per-question agreement once n ≥ 30, otherwise "N of 30 blind answers collected; too few to rely on yet". Each class's contribution is listed with its date, backend and panel. It reads the same record W2.3 writes, keyed by package version; a new rubric version starts its own record (§6.7). This is where the "too few" qualifier on a single class (§12) turns into something the teacher can watch improve.

### W3.7 Help that matches the screens (SV-22)

Update `docs/teacher-guide-how-grading-works.md` (the B1–B5 note at :203, the agreement-figure promise at :260) and the in-app help for `/review/blind` and Results. Explain in teacher words: why marking without seeing the system's marks matters, why one class is "too few", what κ means as "agreement beyond chance", and what skipping costs. A help test checks that every claim names a screen that exists (the help census pattern already in the suite).

### W3.8 The teacher's marked examples, in the UI (SV-20, D5)

**Purpose, in the teacher's words.** "Mark a few papers yourself so the system can check it reads your rubric the way you do." The output is clarifications to the rubric that the teacher writes, plus a fixed reference set. It is never an accuracy figure (CT-CALIB-03): that comes from the blind sample (W3.3/W3.5), and the screens say so.

This builds HLD §11.2's "Phase 4" calibration now, so the design delta must supersede FR-SETUP-15 ("store … without using them") and flip the touchpoint census rows "Mark 10 to 15 calibration papers" and "Answer ambiguity-elicitation questions" (`MVP_ABSENT_TOUCHPOINT`, `console/surfaces.py:383`) to implemented. It composes the existing `aeh.calib` (`discover`, `triage`, `elicit`, `apply_answers`, the gates); re-implementing any of it is out of scope (Principle 2).

**W3.8a Setup step: "Your marked examples"** (package setup, once per test; recommended, never blocking, R60).
- Upload 10–15 answer sheets for this test. The teacher may choose them, and should include a spread: strong, middling and weak.
- **Upload clean copies.** Teacher marks written on a scan would be transcribed into the canonical document and seen by the judges, which leaks the answer. The step asks for unmarked scans and, as a backstop, a check refuses a page whose transcription carries marking annotations (ticks, scores, margin comments), naming the page.
- Enter the teacher's level for each line of each paper on a marking form that shows the transcribed answer and the level descriptions (the same component as W3.5's blind seat).
- Stored with the package (Tier P via M-PKG, CT-SETUP-11): documents, the teacher's levels per line, the rubric version they were marked under, and when.

**W3.8b Grade the examples under the current rubric (R₀).** The examples go through intake and grading like a class, but as package-owned papers: they belong to no class, never reach results or exports, and never become blind labels. The run is cost-capped, synthetic-only on remote providers (R31), and shown on the setup screen's progress.

**W3.8c "Where the system read your rubric differently".**
- Per line, the papers where the teacher's level and the system's differ, side by side: the answer, the teacher's level, the system's level and its reason.
- **No match rate and no agreement figure** (CT-CALIB-03). A sentence explains why: "With a dozen papers you chose, a percentage would not tell you how accurate the marking is. That's what the blind sample is for."
- Each difference is sorted into one of three causes (`triage`): **rubric unclear** (leads to a question), **system misread a clear rule** (goes to the operator's System status as a grading defect, never a rubric edit) or **two similar answers marked differently** (shown to the teacher gently, side by side, never fitted to).
- Up to `CALIB_MAX_QUESTIONS` questions (§6.4), ranked by how many papers each affects, each with options and two examples. The teacher's answer becomes the clarification, through the schema lock: weights, levels, lines and dependencies are not editable (§6.2).
- Skip at any point: the test grades with the rubric as written, and the unclear lines are marked lower-confidence (FR-CALIB-13). If the rubric was published to students in advance, the screen says that clarifications apply to the next class (CT-CALIB-10).

**W3.8d The revised rubric goes live only through the gates** (§6.5–6.7).
- A new rubric version (R₁) is made from the answers. Back-translation by an off-panel model runs at once.
- The non-inferiority dual-score needs a class, so it runs on the first class graded with this test: both versions are scored and R₁ is used only if the shift stays under the declared threshold. Otherwise R₀ is used and the teacher is told why. A gate failure reverts; it never ships with a warning (CT-CALIB-02).
- Every grade carries the rubric version that produced it (§6.7).

**W3.8e The examples stay useful.** They become the test's fixed reference set. When a judge model, panel or prompt changes (W4.3), they are re-graded and the operator sees whether the system's levels moved. This is a consistency check, labelled as such, not an accuracy claim.

**Acceptance.**
- Browser test: upload examples, mark them, see the differences with no rate shown, answer one question, and see the clarification on the rubric review screen as a new version.
- Recorded test: the three triage paths, the skip path, and the published-in-advance path.
- A census asserts that no example paper or teacher example level reaches results, exports, blind labels or `aeh.stats`.
- A marked scan is refused, with the page named.

**Ordering.** W3.8 depends on Phase 0 (otherwise strong examples are never graded and every difference is a citation refusal) and on W1.1 (the scoring model per line). It is independent of the stats wiring (W2.x) and can run alongside W3.1–W3.7.

### Phase 3 exit (live console walk, panel configuration)

The operator starts the console. The "teacher" builds the package and, in setup, uploads and marks a handful of example papers (the sample's four sheets, clean copies), sees where the system read the rubric differently with no match rate shown, and answers or skips the questions. They then ingest and run; the run screen states the coming sample. On completion the blind sample is offered first. The teacher marks it reading each answer, with no system mark anywhere on screen, finishes, and sees the comparison. The results screen then shows per-question agreement with n, the qualifier and the disagreement list, with no ids in the text. The test's page shows the cumulative record. A second class that skips shows the absence sentence with its reason and adds nothing to the record. Browser tests cover both paths, plus the skip control, drafts-until-Finish and the payload census.

---

## 8. Phase 4: measure the graders themselves

### W4.1 Jev, measured and visible (SV-03, decision D2)

ADR-50 stays on. On the operator's System status (not the teacher's results), show from W2.3's record:
- Jev's per-engine agreement against blind labels (FR-STATS-26);
- the gate calibration bins with their counts (FR-STATS-27);
- the non-inferiority status (NFR-STATS-06), each `insufficient data` below its minimum (60 labels per partition; 20 per bin).

The status says plainly that Jev-final is on and is not yet backed by evidence when that is the case. When the data exists and fails, the operator sees it. Changing the default stays a separate decision (D2).

### W4.2 Chance-corrected conformance (SV-08)

`conform/decision.py:130-182` and `conform/live_acceptance.py:400-448` report κ and ordinal α beside exact and adjacent agreement, and say in the report that Jev-vs-LLM agreement is consistency between graders, not agreement with teachers.

### W4.3 Run the validation protocol when it is due (SV-09)

Schedule `run_mvvp` at package approval and whenever a panel member, model build, quantization or prompt template changes (FR-STATS-19). Swapping in Jev counts as a change. Wire the step 2–3 measurement drivers (`stats/measurements.py`) to the live tier behind the cost ceiling, with a recorded twin. Put the compression check (R44) and the surface proxies (§6.9) in `promote` (W2.3) once the label store carries what they need (GAP-13). Results go on the operator's System status.

### Phase 4 exit

Live, panel configuration with Jev on: System status shows per-engine agreement and calibration (`insufficient data` at this class size, honestly labelled), conformance reports carry κ, and a panel change triggers the protocol.

---

## 9. Live acceptance runs (used by every phase exit)

Make the gap analysis' two runs reproducible instead of ad hoc:
- A `tools/live_validity_check.py` (or a documented script set) that builds the ENG7 and PS9 packages, ingests, runs, plays the blind sample from the samples' intended marks through the console API, and prints the census: cells scored per sheet, refusal rate, cited share, confidence distribution, labels, the record, routing verdict, purge.
- Two configurations: the smoke profile (one judge + Jev) and the panel profile (W1.3).
- Synthetic sample only (R31). The cost ceiling stays the stop. Every report states that the "teacher" marks are the sample author's intended bands.

Baseline from 2026-11-13, to beat:

| Measure | Run A (smoke) | Run B (panel) | Phase-0/1 target |
|---|---|---|---|
| Judge replies refused at verification | 94 / 100 (every citing reply) | 365 / 409 (89 %; every citing reply) | ≤ 5 % |
| Judge units quarantined after 3 attempts | 10 / 16 | 36 / 78 | 0 from verification |
| Cited share of surviving verdicts | 0 / 6 | 0 / 42 | ≥ 70 % |
| Strong paper (E7-001) lines scored | 0 / 4 | 0 / 4 | 4 / 4 |
| Distinct confidence values | 1 | 2 | ≥ 3 |
| Auto-accepted cells | 0 | 0 | ≥ 1 atomic |
| Jev-accepted cells reaching a score | 0 / 2 | 0 / 3 | all |

---

## 10. Sequencing and dependencies

```
Phase 0 ── W0.1 citation contract ─┐
           W0.2 extraction align ──┼── W0.4 re-measure ── Phase 0 exit (live)
           W0.3 shape round trip ──┘                          │
                                                              ▼
Phase 1 ── W1.1 atomic default ─┐                     Phase 1 exit (live)
           W1.2 holistic + knobs ┼─────────────────────────────┤
           W1.3 panel profile ───┤                             │
           W1.4 observability ───┘                             │
                                                               ▼
Phase 2 ── W2.1 label identity ──┬── W2.3 promote ── W2.4 purge   (recorded tier can start
           W2.2 routing arms ────┘        │         W2.5 baseline   alongside Phase 0)
           W2.6 small fixes               └── W2.7 journey test ── Phase 2 exit
                                                               │
Phase 3 ── W3.5 blind screen ─┐
           W3.1 read ── W3.2 results block ──┼── W3.3 blind-first/skip/compare ── Phase 3 exit
           W3.6 package record · W3.4 · W3.7 help (parallel)
           W3.8 marked examples: a setup → b grade under R₀ → c differences + questions → d gates   (needs Phase 0 + W1.1)
                                                                                    └─ e reference set ── W4.3
                                                               │
Phase 4 ── W4.1 Jev visibility · W4.2 conformance κ · W4.3 protocol schedule ── Phase 4 exit
```

- Strictly sequential: W0.1 before any live exit; W2.1 before W2.3; W2.3 before W3.1; W1.2 before W2.2's live check (no cell is ever `auto` until then).
- Parallel: W0.3 with W0.1; W1.1, W1.3, W2.1, W2.2 and W2.6 with Phase 0; W4.2 any time.
- Story/test pairing (CLAUDE.md co-evolution): every workstream becomes a `type:story` and a `type:test` scheduled as a pair. Test stories land red with `@pytest.mark.writtenahead` and an entry in `WRITTEN_AHEAD_BLOCKERS`.

## 11. Sizes

S = one focused PR, M = a few, L = several with a migration or cross-module wiring.

| Workstream | Size | Notes |
|---|---|---|
| W0.1 | M | prompt + verifier + possible cohort migration (`reanchored`) |
| W0.2 | M | root cause in extraction offsets is not yet located |
| W0.3 | S | |
| W0.4 | S–M | M only if prompt semantics change |
| W1.1 | S | two build paths + review screen label |
| W1.2 | M | conf knobs, RunConfig, run row, rehydrate |
| W1.3 | S | docs + config, pins verified |
| W1.4 | S | |
| W2.1 | M | label writer + console effect, maybe durable migration |
| W2.2 | S | plus a delta decision |
| W2.3 | M | composition + stage trace |
| W2.4 | S–M | depends on what `promote` already writes |
| W2.5 | S | |
| W2.6 | S | |
| W2.7 | M | recorded + live twin |
| W3.1 | M | |
| W3.2 | M | SPA + bundle rebuild + copy review |
| W3.3 | M | new console action, two screens |
| W3.4 | S | |
| W3.5 | M | read payload + census, drafts-until-Finish, SPA |
| W3.6 | S–M | reads W2.3's record |
| W3.7 | S | |
| W3.8 | L | a S–M (form reuses W3.5), b M (package-owned papers through the pipeline), c M, d M (dual-score on first class), e S |
| W4.1 | M | |
| W4.2 | S | |
| W4.3 | L | live drivers, cost guard, scheduling |

## 12. Risks

| Risk | Mitigation |
|---|---|
| Quote re-anchoring is read as weakening forgery protection | Words must still be the document's own bytes, unique; forged-citation fixtures (F-ADV-*) stay in the gate; re-anchor count visible per judge |
| Fixing W0.1 changes many grades at once (cited verdicts now survive) | Expected and wanted; the live baseline table makes the change measurable. Existing live stores are test data only. |
| New holistic numbers (W1.2) are guesses | They become knobs; Phase 3's agreement data and Phase 4's protocol are what tune them, by teacher decision |
| Small classes never reach n = 30, so the block always says "too few" | That is the honest answer (§3.5). The block still shows the disagreements, which are actionable at any n, and the record accumulates across classes (R18). |
| Live models change under us | Pins dated; conformance (W4.2) and the protocol on change (W4.3) |
| A migration lands without its tier pin | CLAUDE.md rule: bump `COMPLETE_SCHEMA_VERSIONS` in the same change; the pin's gate test enforces it |

## 13. Open questions for the design delta

1. W0.1: is quote re-anchoring allowed, and is a `reanchored` mark stored on the verdict or only counted?
2. W0.2: where extraction offsets come from (model or mapping), so the fix lands in the right module.
3. W1.2: the holistic multiplier and threshold values, and whether caps also become knobs.
4. W2.2: the arm membership of `queued` and `provisional`.
5. W2.3: the owner of promotion (M-REVIEW proposed) and its three triggers.
6. W3.2: final teacher copy, after a console-clarity review.
7. W4.3: the cost budget for protocol runs on the live tier.
8. W3.8: the shape of the change: superseding FR-SETUP-15 and moving HLD §11.2's calibration phase forward; the dual-score timing (first class with the test); the marked-scan check (refuse, or strip annotations); and the cost cap for grading the examples. (D5 itself is decided.)
9. W3.3: while the blind draw is open, hide only the drawn answers' system marks (recommended), or put the whole results screen behind the offer?
10. W3.5: is the answer shown as transcribed text, the scanned page, or both? (Recommended: both, text first.)

## 14. What happens next

1. You review this roadmap.
2. `/detailed-design-generator` in delta mode, with the gap analysis and this roadmap as sources, mints the requirements and ADRs (including D2–D4 as recorded user decisions).
3. `/create-test-plan` adds the cases, including the reply-shape round trip and the validity journey.
4. `/plan-to-issues` creates the story/test pairs with `Goal:`, `Traces to:` and `Depends on:` lines.
5. `/work-backlog` works them in the order of §10.
