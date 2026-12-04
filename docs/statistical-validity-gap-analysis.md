# Statistical Validity Gap Analysis

**Question.** The system's premise is that a teacher can trust the evaluation (HLD §0.5 "Honest statistics", R8). Does a live run actually measure and show whether the grades agree with the teacher, chance-corrected, as HLD §2.5, §3, §6.8, §7.1, §7.3 and §11.5 S12 require? And what changed when the Jev decision engine became a grader?

**Baseline.** `main` @ `b90a1f8` (2026-11-12).

**Design sources.** `docs/agentic-evaluation-harness-for-education.md` (HLD), `docs/design/detailed-design.md` (DD), `docs/design/jev_decision_engine_design_delta.md` (JEV delta), `docs/design/console_clarity_design_delta.md` (clarity delta), `docs/design/closeout_design_delta.md`.

**How gaps were found.**
1. Every HLD statement about agreement, κ/α, blind labels, the MVVP, routing validity, compression and surface proxies, traced to the DD/JEV rows that implement it.
2. A call-graph trace: for every public `aeh.stats` function, its callers outside `aeh/stats/` and `tests/`.
3. Two live runs against real OpenRouter on 2026-11-13, a blind sample driven through the served console's HTTP API exactly as the SPA calls it, and a direct `aeh.stats` probe on the same store (§3).
4. The open/closed issue list and `docs/design-gap-analysis.md`, to tell known and deferred from silently dropped.

**Bar for listing a gap.** The design claim is cited; the code evidence is a `file:line` or a probe I ran; the gap holds at the baseline. Plausible-but-unprobed items are in §5.

**Severity.**
- **Critical:** the system cannot do the thing the design exists for: here, give the teacher any evidence that the grades are right.
- **High:** a designed validity mechanism is absent or inert on real data.
- **Medium:** a guarantee is partial, or a validity safeguard was weakened without the measurement that was supposed to justify it.
- **Low:** local defect, or a Phase ≥ 2 requirement not yet due.

**Out of scope.** No fixes and no issues. Per `CLAUDE.md` the remedy goes design delta → `/create-test-plan` → `/plan-to-issues`.

---

## 1. The finding

The statistics engine is built and well tested: `src/aeh/stats/` (5,125 lines) implements chance-corrected agreement (Cohen's κ, QWK, ordinal Krippendorff's α) with the single admissibility filter, the six MVVP protocols, compression, surface proxies, routing-policy validity, per-engine agreement and Jev gate calibration, and 68 test files exercise it. **No production code path calls any of it.** Outside `aeh/stats/` the only imports are two operational histories (`pipeline/hooks.py:127`, `review/stored_rows.py:184`) and one constant (`console/surfaces.py:349`). The blind labels a teacher submits are stored correctly and then never turned into a figure, because `ValidationStats.promote` (FR-STATS-10, Phase 1) has no caller. And even if a figure existed, the SPA, the console the teacher uses, has no read and no screen that shows agreement. Every issue that built the pieces is closed (#115, #116, #118, #120, #454, #472, #529…); the composition step, *when does a run compute and record its validity evidence*, was never ticketed. This is the same pattern as the 2026-09-14 GAP-01/02 (parts built, composition missing), one layer up.

The live runs (§3) add things the code trace could not show:
- **The system disagreed with the teacher, and the teacher was not told.** Run B (three-family panel): **3 of 11 blind seats disagreed, all three under-crediting the student**. One had its band settled by a 3-judge panel at α = 0.60. Per criterion, κ is 0.0 (C1a, n = 2), 0.0 (C1b, n = 3), 1.0 (C2, n = 3) and 0.50 (C3, n = 3): every figure is far below the design's n = 30 and **too few to draw conclusions from**, which is exactly what S12 would have said. None of it reaches any screen.
- **Every judge reply that cites evidence is refused** (SV-11): the live prompt asks for offsets only, and the verifier needs the quoted text. Only uncited verdicts survive (48 of 48). The strong paper got no score in either run, so the grades and the validation sample are tilted toward weak papers.
- **The routing machinery cannot discriminate** (SV-16) **and cannot be measured** (SV-17): confidence was 0.25 on 10 of 11 cells, holistic cells can never auto-accept, and the routing-validity arms are empty by construction.
- **Wiring alone is not enough** (SV-12): the labels the console writes lack the scope a figure needs.
- **A graded class can never be purged** (SV-13), because nothing promotes.

Two different "agreements" must be kept apart:

| | Judge-vs-judge | System-vs-teacher |
|---|---|---|
| What | Ordinal Krippendorff's α across the panel's bands | κ / QWK / ordinal α between the final band and the teacher's **blind** band |
| Design | HLD §7.3 item 4: the live confidence signal for routing | HLD §3.1, §6.8, R8, R20, R21: *the* trust figure |
| Code | `agg/agreement.py:8`, computed in `aggregate` | `stats/agreement.py:246` |
| Runs live? | Yes, but only on cells with ≥ 2 verdicts | **No** |
| On screen? | No (it only drives routing) | **No** |

---

## 2. Summary

| ID | Sev | Phase | Module | Gap |
|---|---|---|---|---|
| SV-01 | Critical | 1 | M-STATS / M-PIPE / M-CONSOLE | Nothing computes or records the system-vs-teacher agreement: `promote` has no production caller, so blind labels never become a κ and `validation_record` / `package_validation` stay empty (FR-STATS-10, CT-STATS-06). |
| SV-02 | Critical | 1 | M-CONSOLE / SPA | The SPA has no agreement read and no agreement block. FR-CONSOLE-10/24 and S12's display rules are met only on the legacy server-rendered `/runs/{id}/rollup`, which the teacher never sees. |
| SV-03 | High | 1 | M-AGG / M-JUDGE (Jev) | A confident Jev verdict confirmed by one LLM judge is **final** with `judge_count = 1` and no α (FR-AGG-20 / ADR-50 / FR-JUDGE-39). Its own confidence is the authority for auto-finalising, the opposite of HLD §7.1, and the measurements the JEV delta made that reliance conditional on (FR-STATS-26/27, NFR-STATS-06) never run. |
| SV-04 | High | 1 | M-STATS / M-ORCH | Routing-policy validity (R22) is unfalsifiable in practice: the random arm is drawn (`orch/enumeration.py:288`) but `routing_policy_validity` has no caller, and the shipped live config sets `orch_random_arm_rate = 0`. |
| SV-05 | High | 1 / config | live config / M-ORCH | The shipped live-test profile is a one-judge panel with no escalation judges (`docs/live-tests/config/live-test.dev-ci.toml:40, 68-71`), so no cell can ever carry an α, the random arm must stay off, and §7.1's three-family panel is never exercised. |
| SV-06 | High | 1 | M-CONSOLE / SPA / M-REVIEW | The blind sample is reachable but not *offered* at run end; the SPA screen has no skip control and states no cost of skipping (R21, R62, S11), never shows the comparison afterwards (S11), and the review module's `skip_blind_sample` has no console action, so `BLIND_SAMPLE_SKIPPED_ALERT` can never fire. |
| SV-07 | Medium | 1 | M-STATS / M-PIPE | Downstream consumers of the never-written validation record are inert: `should_escalate`'s anomaly limb reads `PackageCatalog.baselines_for` (`pipeline/hooks.py:138`), whose baseline only `promote` writes (fix-gaps plan :532), so the §7.1 "anomalous against the package's expected distribution" trigger never fires. |
| SV-08 | Medium | 2 (Jev conformance: 1) | M-CONFORM | Jev conformance reports raw exact/adjacent agreement only (`conform/decision.py:181-182`), between two machines, with no chance correction beside it: R8's "never a raw percentage without the chance-corrected number". |
| SV-09 | Low (not yet due) | 2 | M-STATS | MVVP steps 2–6, compression (R44), surface proxies (§6.9), narrative quality, per-engine κ and gate calibration exist as library functions with no scheduled execution; steps 2–3 drivers are not wired to any live tier (extends GAP-14). |
| SV-10 | Low | 1 | M-CONSOLE | A hard-coded κ = 0.63, n = 15 (`console/vocabulary.py:447`) ships in production code and renders on a storeless build (`console/results_screens.py:74-79`). Not reachable from the served console (always has a store), but a fabricated figure has no place in shipped code under R8. |
| SV-11 | **Critical** (validity impact) | 1 | M-JUDGE / M-INTEG / M-EXTRACT | **Every judge reply that cites evidence is refused**: the prompt asks for `{start, end}` only (`judge/prompt.py:91`, since 2026-10-10) but the verifier requires `text` (`integ/verification.py:41-60`). All 48 surviving verdicts across both runs are uncited. Effects: 10 of 16 cells quarantined in Run A, 36 of 78 judge units in Run B, all 5 Jev-accepted cells lost, and **the strong paper received no score in either run**. Extraction spans are also misaligned. Offline fixtures carry `text`, so the suite is green. |
| SV-12 | High | 1 | M-REVIEW / M-CONSOLE | Blind labels written through the console are mis-keyed: `run_id` holds the cohort id, `student_ref` holds the submission id, `origin = 'escalation'` on unescalated cells, and `package_version_id`, `backend_profile`, `panel_config`, `assignment_type` are NULL. Any figure built from them is unscoped (R23/R30, CT-STATS-02), so the console must refuse to render it (`surfaces.py:317-321`). `origin` is a hard-coded fallback (`review/blind.py:350`), so no label can be traced to the random arm. |
| SV-13 | High | 1 | M-STORE / M-CONSOLE | Because nothing promotes, a graded class can never be purged: `purge_cohort` refuses (FR-STORE-07) and the console's fallback only removes empty classes (`console/effects.py:37-66`). Student work is retained indefinitely, against §9.14. |
| SV-14 | Medium (needs a design decision) | 1 | M-PKG / CLI | `aeh package build` defaults every line without `scoring` to `holistic` (`pipeline/packages.py:442`): in the shipped English package all five criteria, including the checklist aspects C1a/C1b, are holistic. R51's atomic figure can never exist, R50's full-depth start applies to every line, and the auto-accept ceiling is the holistic one everywhere. |
| SV-15 | Low | 1 | M-STATS / M-CONSOLE | Small honesty defects seen live: a one-label criterion reports `reason='no_blind_labels'` (`stats/agreement.py:332-339`); the blind action reports `rows_written: 0` for a row it wrote; the legacy rollup names the population by raw run id (against the teacher-facing-names rule). |
| SV-16 | High | 1 | M-AGG / M-JUDGE | The confidence that drives routing is effectively constant: in Run B judges reported `evidence_sufficient = 0` on 33 of 42 verdicts, so the `sufficiency_flag` cap (0.25) fired on every cell; and a holistic cell cannot reach the 0.90 holistic auto-accept threshold even uncapped (max 1.0 × 0.85). Panel α decided the confidence on 1 of 11 cells (§7.3 item 4), and no holistic line, which means every CLI- or console-built line, can ever auto-accept. |
| SV-17 | High | 1 | M-STATS / M-REVIEW | `routing_policy_validity` buckets labels by `routing ∈ {reviewed, auto}` (`stats/settings.py:72-75`), but blind labels copy the cell's routing (`provisional`, `queued`) and no cell is ever `auto`. Both arms are empty by construction: R22 returned `no_data` live with 18 random-arm units and 11 blind labels. |
| SV-18 | High | 1 | SPA / M-CONSOLE | The blind-sample screen shows no answer and no level descriptions. The answer is only readable on the student page, beside the system's mark, so blindness cannot hold. Choices submit at once; no progress, no Finish; actor recorded as `operator`. |
| SV-19 | High | 1 | SPA | The blind sample is reached after the results (a link inside Review), never offered first; run start and monitor do not mention it. |
| SV-20 | Medium | 1 | SPA / M-CALIB | "Mark 10 to 15 calibration papers" has no SPA surface (legacy page: "stored for a later version"), yet the touchpoint census reports it implemented. By design these papers find ambiguity; they are not accuracy evidence. |
| SV-21 | Medium | 1 | SPA / M-STATS | No screen shows a test's cumulative record across classes: the only figure that will reach n = 30 at classroom scale. |
| SV-22 | Low | 1 | Docs / SPA | The teacher guide promises an agreement figure that is never shown and carries a stale B1–B5 warning; the whole-grade sample has no SPA screen (adjacent). |

---

## 3. Live evidence (2026-11-13, real OpenRouter, zero retention)

Sample: `ENG7-READ-01` (4 synthetic sheets × 4 judged lines C1a, C1b, C2, C3 = 16 cells). Every OpenRouter call asked for zero data retention. Data folders were kept in the session scratchpad; the scripts that drove and probed them are listed at the end of this section.

### 3.1 Run A: the shipped live profile (one judge + Jev)

Config: `docs/live-tests/config/live-test.dev-ci.toml` unchanged: transcriber and judge `openai/gpt-6-luna`, Jev `typesafe/jev-1.13@2026-09-17` at threshold 0.80, random arm 0. Run `run-d03a03cb35c64deb93db41478e341d08`, `status: complete`, exit 0.

| Observation | Value |
|---|---|
| Sheets read by the live page reader | 4 / 4 `ok` |
| Cells with a score | **6 / 16**; 10 quarantined |
| Quarantine cause | All 10: "judge reply cites span … which fails byte-exact verification" after 3 attempts (FR-INTEG-01) |
| Cells with `judge_count ≥ 2` / with an α | **0 / 0** |
| Final grades (`grades_final`) | **0** (all `provisional_unreviewed`) |
| Jev pre-screen | 16 calls: **2 accepted** (gate 0.85, 0.91), 14 `below_gate` (gate 0.16 – 0.79) |
| What happened to the 2 Jev-accepted cells | Both **quarantined**: the confirming LLM judge's citation failed verification, so FR-JUDGE-39's confirmation was never recorded (`reason = NULL`). No Jev verdict survived. |
| Random-arm units | 0 (disabled by the profile) |

**Blind sample through the served console** (`aeh console`, then the SPA's own calls: `GET /api/v1/blind-seats`, `POST /api/v1/actions/blind-sample-submission`), with the teacher's bands taken from the sample's intended marks (`03-sample-tests-and-answer-sheets.md:101-104`, fixed before any run):

| Step | Result |
|---|---|
| Seats offered | **6**: exactly the 6 scored cells. The 10 quarantined cells cannot enter the validation sample (SV-11). |
| Submissions | 6 × HTTP 200, "blind label … recorded through M-REVIEW"; response says `rows_written: 0` for each (it did write) |
| Tier D `label` | 6 rows, `label_type = 'blind'`, `saw_system_output = 0`, `agreed = 1` on all 6 |
| `package_validation` / `validation_record` | **0 rows / 0 rows** after submission (SV-01) |
| SPA surfaces probed for `kappa|κ|agreement|alpha|chance|validation evidence|too few` (`results/screen`, `results/class`, `review-queue`, `monitor`, `system-status`, `logs`) | **No match, before or after** (SV-02) |
| Legacy `/runs/{id}/rollup` after submission | "Blind labels for this administration for population run-d03a…: **no new validation evidence for this administration**", false after a completed blind sample |
| `aeh.stats.open_stats(...).agreement()` on the same store | `AgreementFigure(kappa=1.0, qwk=1.0, ordinal_alpha=1.0, n=6, population_scope_id=None, backend_profile=None, panel_build_ref=None, scoring_model=None)`: 6 of 6 seats agree; n = 6 is too few to draw conclusions from, unscoped, and pooled across band scales |
| Per criterion | C2 κ = 1.0 (n = 2), C3 κ = 1.0 (n = 2), C1a and C1b `NoValidationData(reason='no_blind_labels')` though each holds one label (n = 1 → reason mislabelled) |
| `routing_policy_validity` | `verdict='no_data'`: both arms n = 0 |
| `purge_cohort('eng7-class')` on a copy | **Refused**: "no audit_record rows … no criterion_stats rows … Promotion is M-STATS/M-REVIEW's promote" (SV-13) |

So the system agreed with the teacher on 6 of 6 blind seats (too few to conclude anything), and the library computes the figure in milliseconds, **but nothing asks it to, and nowhere would show it**. The stored labels also could not support a scoped figure even if something did ask (SV-12).

### 3.2 Run B: the design's panel (three families, escalation judges, random arm on)

Config: panel `openai/gpt-6-luna`, `qwen/qwen3-30b-a3b`, `mistralai/mistral-small-3.2-24b-instruct`; escalation judges `meta-llama/llama-4-maverick`, `google/gemma-4-31b-it`, `deepseek/deepseek-v3.2`; Jev as in Run A; `orch_random_arm_rate = 0.5` (at the 0.07 default a 16-cell class draws nothing). Run `run-bae1288e070549698817ab8d2e957444`, `status: complete`, exit 0, about 35 minutes.

| Observation | Value |
|---|---|
| Score units | 80 base + 12 escalation + 18 random-arm = **110**; every line started at 3 judges because every line is `holistic` (SV-14) |
| Units refused on citation verification | **36 of 78** dispatched judge units (46 %), across five of the six models: gpt-6-luna 8, mistral-small 8, llama-4-maverick 8, gemma-4-31b 7, qwen3 5; deepseek-v3.2 (2 units) none. Escalation seats `escalation-arm-4/5/6` resolved to llama / gemma / deepseek (`verdict.engine_build`). Random-arm units: 11 of 18 refused. |
| Cells with a score | **11 / 16**; **the strong paper E7-001 has none**, in this run and in Run A (SV-11) |
| Cells with an α | 9: α = 1.0 on 7, 0.60 and 0.52 on two C3 cells |
| Confidence | **0.25 on 10 of 11 cells**, 0.227 on the eleventh: the `sufficiency_flag` cap (0.25) fired on **all 11**, `extractor_disagreement` on 9, `spans_verified`/`evidence_present` on 5. A five-judge unanimous cell (α = 1.0) ends at 0.25 (SV-16). |
| Base confidence of a unanimous holistic panel | 1.0 × 0.85 (holistic) × 0.80 (uncited) = **0.68**; uncapped and fully cited, still 0.85, **below the 0.90 holistic auto-accept threshold** (SV-16) |
| Final grades | `grades_final = 2`; 5 cells `final`/`queued`, 6 `provisional_unreviewed` (5 of them "more graders unavailable") |
| Jev | 3 accepted (gates 0.81, 0.88, 0.91), all on E7-001, all with **the bands the teacher key gives** (present, full, evidenced); **all 3 quarantined** when the confirming judge's citation was refused. No Jev verdict reached a score. |

**Blind sample** (same method as Run A): 11 seats (all scored cells), 11 × HTTP 200, 11 blind labels stored; SPA surfaces still match nothing; the legacy rollup still says "no new validation evidence"; `package_validation` 0 rows.

**What the library says when asked** (`stats_probe.py`, same store):

| Figure | Value |
|---|---|
| C1a | κ = 0.0 (n = 2), too few to draw conclusions from |
| C1b | κ = 0.0 (n = 3), too few |
| C2 | κ = 1.0 (n = 3), too few |
| C3 | κ = 0.50, QWK = 0.67 (n = 3), too few |
| Pooled across all four lines (as `agreement()` returns it with no criterion) | κ = 0.66, QWK = 0.44, ordinal α = 0.59, n = 11, too few; unscoped (population, backend, panel build all `None`), and it pools two-band with four-band lines (P-2), so it is not a reportable figure. It is listed only because it is what the library returns. |
| `routing_policy_validity` | `verdict='no_data'`, both arms n = 0, despite 18 random-arm units and 11 blind labels (SV-17) |

**The three disagreements**, all in one direction (the system under-credits):

| Paper | Line | Student wrote | Teacher | System | Cell |
|---|---|---|---|---|---|
| E7-004 mostly blank | C1a names the character | "Tomas." | present | absent | 1 judge, provisional |
| E7-002 middle | C1b states the evening task | "Tomas lights the lamp every evening." | present | absent | 1 judge, provisional |
| E7-003 weak | C3 how Tomas changes | "A boat came and the man shook his hand." | retell | none | 3 judges, α = 0.60, `state=final, routing=queued` |

**Reading `final` / `queued`.** `state=final` means the band is settled (the panel ran to completion); `routing=queued` means confidence fell below the threshold and the cell went to the **teacher's review queue** (`agg/aggregate.py:313`; CT-AGG-06). So the wrong C3 band *was* routed to the teacher, but every cell in this run was (SV-16), so this is not evidence that routing discriminates. Run B's `grades_final = 2` counts grades, which are per student.

This is the information the design says a teacher must see before trusting the run (HLD §10, S12: chance-corrected, with n, "too few to draw conclusions from"). The system holds it and shows none of it. Run A's figure is the same kind: κ = 1.0 over n = 6, too few to draw conclusions from. The C3 seat also shows §3.6's reliability-without-validity on a live run: a three-judge panel settled on "none" where the teacher saw a retelling.

**Caveats on this evidence.** The "teacher" bands are the sample author's intended marks (`03-sample-tests-and-answer-sheets.md:101-104`), fixed before any run; they are independent of the system but are not a real teacher marking blind. The model pin dates in `live-B.toml` other than gpt-6-luna and qwen3 were not checked against OpenRouter release dates; the harness accepted them and every model answered (§3.2 table, `engine_build` per verdict).

### 3.3 Evidence kept (untracked, `C:\Users\manuc\Documents\projects\AgenticTestsEvaluator\scratchpad\stat-validity-2026-11-13\`)

- `live-A\`, `live-B\`: the two data folders, as the runs and blind samples left them (synthetic students only).
- `raw\census-{A,B}.txt`, `raw\stats-probe-{A,B}.txt`, `raw\labels-{A,B}.txt`: the store census, the direct `aeh.stats` output and the label rows quoted above; re-check any number here without re-running.
- `raw\{A,B}-ingest.json`, `raw\{A,B}-run.json`, `raw\probe-*.txt`: CLI outputs and every probed console response, before and after the blind sample.
- Scripts: `census.py` (read-only store census), `blind_drive.py` (the SPA's blind-sample and results calls over HTTP), `teacher_key.py` (intended marks → blind bands), `stats_probe.py` (direct `aeh.stats` read; never calls `promote`), `live-B.toml` (Run B config).

The `cp -r` copies of the stores were taken after both consoles were stopped.

---

## 4. Gap details

### SV-01: Nothing computes or records system-vs-teacher agreement (Critical, Phase 1)

**Design.**
- HLD §6.8: blind labels are "the only unbiased signal the system will ever have"; "Labels accumulate against the assessment package"; R18 "the validation record compounds with use".
- DD FR-STATS-10 (`detailed-design.md:2473`, Phase 1): "update `package_validation` after each administration". CT-STATS-06 (`:2557`): "`promote` updates `package_validation` after each administration".
- DD FR-STATS-02 (`:2465`, Phase 1): every figure chance-corrected with its n.

**Code.**
- `ValidationStats.promote` is defined (`stats/promotion.py:117`) and writes through `aeh.pkg.record_promotion` (`stats/promotion.py:322`).
- Callers outside `aeh/stats/` and `tests/`: **none**. The only other `record_promotion` caller is `conform/backends.py:146`, the backend-conformance record, not teacher labels.
- `open_stats`, `agreement`, `run_mvvp`, `compression_check`, `routing_policy_validity`, `decision_gate_calibration`: no production caller.
- The console's blind submission (`console/effects.py:412-445`) calls `ReviewService.submit_blind` and stops.
- The rollup reads the record (`console/results_screens.py:101-127`), finds none, and renders the absence sentence. So the absence sentence is shown even when the teacher *did* the blind sample: the FR-CONSOLE-24 text is true in letter and false in fact.

**Consequences.** No κ is ever computed; the validation record never advances (R18); FR-STATS-11's "no new validation evidence" cannot distinguish *skipped* from *done but never computed*; NFR-STATS-06's Jev non-inferiority verdict (FR-STATS-29, written by `promote`) is never written; SV-07's baseline is never written; `purge_cohort` refuses until labels and statistics are promoted (FR-STORE-07, `store/sqlite_store.py:205-212`), so a graded class can never be purged (SV-13, confirmed live).

**Known?** No. #118 built `promote`, #529 made the rollup read its output; no issue makes a run call it, and no written-ahead test asserts that a run promotes or that a screen shows agreement (searched `tests/` for `writtenahead` cases touching `promote`, `package_validation`, `validation_record`, `agreement_kappa`). The one related registry entry is SV-13's.

### SV-02: The SPA has nowhere to show agreement (Critical, Phase 1)

**Design.** FR-CONSOLE-10 (`:2843`) "Any agreement statistic shall render chance-corrected, with its sample size adjacent…"; FR-CONSOLE-24 (`:2857`); FR-CONSOLE-38 (too-few qualifier); HLD §11.5 S12 mock: "Agreement with you, on the 15 papers you marked blind … κ = 0.63, n = 15 — too few to draw conclusions from · atomic κ · holistic κ".

**Code.** `grep -niE "kappa|agreement|validation evidence" ui/src` matches nothing on any results screen (one unrelated "Chance:" label in `Logs.tsx:95`). No route in `console/api.py:140-215` returns an agreement figure; `screen_reads.py` / `app_reads.py` contain no agreement or validation-record read. `render_agreement_block` (`console/surfaces.py:248`) is used only by the legacy HTML S12.

**Consequence.** A teacher using the shipped console never sees an agreement figure, an absence sentence, an atomic/holistic split, or a sample size: not even the honest "no new validation evidence". That breaks R8's positive half (show the chance-corrected figure) and FR-CONSOLE-24's (say plainly that there is none).

### SV-03: Jev's own confidence finalises grades, unmeasured (High, Phase 1)

**Design.**
- HLD §7.1: "Self-reported confidence is a feature, not the authority … weight it according to how well it has actually predicted teacher overrides."
- HLD R48 / §7.1: odd panels, escalation 1 → 3.
- JEV delta §3.5 (`:574`, original): "a Jev verdict alone never auto-accepts".
- JEV delta NFR-STATS-06 (`:628`): "A package version may rely on decision-engine verdicts in production only while FR-STATS-26's decision-engine α is ≥ the LLM base-verdict α − δ, over at least 60 blind labels".
- Clarity delta ADR-50 / FR-AGG-20 / FR-JUDGE-39 (r6, 2026-10-21): a confident Jev decision is final when one LLM judge confirms its band.
- Clarity test plan `:904` lists "That Jev is right when it is confident. ADR-50 accepts Jev's gate as sufficient." as an **unverified assumption**.

**Code.**
- `agg/aggregate.py:289-300`: one-verdict decision cell → `final`/`auto`, confidence = gate value. Default on (`agg/settings.py:34`, `conf/sources.py:342-347`).
- `pipeline/hooks.py:294-296`: a Jev-final cell is never an escalation candidate.
- `judge/worker.py:403-424`: the confirming LLM's band is written into the pre-screen row's `reason` JSON, **not as a verdict**. The cell therefore has `judge_count = 1` and `agreement = NULL`: the confirmation is invisible to every agreement figure, and the cell is indistinguishable from an unconfirmed single judge in `criterion_score`.
- `stats/engines.py:134` `decision_gate_calibration` and FR-STATS-26's per-engine agreement: no production caller (SV-01).

**Live.** No Jev-final cell occurred in either run. Jev accepted 5 cells (2 in A, 3 in B; gates 0.81–0.91), and every one was lost to a refused citation on the confirming call (SV-11). In Run B, Jev's three accepted bands matched the teacher key. So the ADR-50 risk below is structural and unobserved; what was observed is that Jev's correct answers never reach a grade.

**Why it matters.** The one grader whose confidence threshold (0.80/0.85) is a design parameter rather than a measurement is the one now allowed to settle grades with no panel, no α, no escalation, and no running check that its confident answers agree with the teacher. The F-ADV-INJ-DECISION finding that prompted FR-JUDGE-39 (Jev fooled at 0.99) shows the risk is real; a single same-band LLM is a much weaker guard than the 1 → 3 escalation it replaced, and "two graders agreed" is exactly the raw-agreement claim §3.1 warns about.

### SV-04: Routing-policy validity is never measured (High, Phase 1 mechanism / Phase 2 statistic)

**Design.** R22; HLD §7.1 "Validate the routing policy itself … This measurement is only possible because of the random arm, which is why the random arm is not optional"; FR-STATS-08 (Phase 2); FR-ORCH-11 (random arm, Phase 1).

**Code.** The arm is drawn at plan time, unsuppressible (`orch/enumeration.py:277-298`), default 0.07 (`orch/settings.py:68`). `routing_policy_validity` (`stats/comparisons.py:320`) has no caller. The shipped live config disables the arm (`live-test.dev-ci.toml:39-40`). At 7% and a 12-cell class the expected draw is under one cell, so even when on it rarely fires at test scale; and blind labels are needed on both arms for the comparison.

### SV-05: The shipped live profile cannot produce any agreement (High, config)

`docs/live-tests/config/live-test.dev-ci.toml` ships one judge (`:68-71`), no escalation judges (`:91-` commented out), random arm 0 (`:40`). Its own comment (`:64-65`) says "with one judge the system has nobody to disagree with, so it cannot show agreement figures." HLD §7.1 and §7.3 item 7 require a three-family panel and the MVVP before trusting a panel on a live class. Every live test so far (README "one-minute version") ran this profile, so no live run has ever exercised the panel α, escalation, or the random arm.

### SV-06: The blind sample is reachable, not offered (High, Phase 1)

**Design.** R21 "Every administration *offers* a small blind sample … skipping it … stops the validation record advancing, which the system says plainly"; R62 "Every other prompt renders a first-class skip control and states the cost of skipping in the same view"; S11 "both offered by default at the end of a run … sees the comparison only afterwards".

**Code.** `ui/src/screens/BlindSample.tsx` is reached only from a link on the Review screen (`Review.tsx:44`); Results does not offer it. The screen has no skip control and no cost sentence, and nothing renders after submission beyond the action banner. `ReviewService.skip_blind_sample` (`review/blind.py:197`) has no console action (`grep skip_blind src/aeh/console ui/src` is empty), so `stats.alerts()`'s `BLIND_SAMPLE_SKIPPED_ALERT` after `STATS_BLIND_SKIP_ALERT_AFTER` skips can never trigger.

### SV-07: Inert consumers of the empty validation record (Medium, Phase 1)

`pipeline/hooks.py:122-148` reads `PackageCatalog.baselines_for` for `should_escalate`'s anomaly limb; the baseline columns (`expected_mean/sd/histogram`) are written only by `promote` (`fix_gaps_detailed_design_plan.md:532`). With SV-01 the limb always sees `NoValidationData` and skips (CT-PIPE-10 permits this for a package "without one", but no package ever gets one). The §7.1 trigger "Score is anomalous against the package's expected distribution" is therefore dead in production.

### SV-08: Jev conformance reports raw agreement (Medium)

`conform/decision.py:130-182` and `conform/live_acceptance.py:400-448` report `decision_band_exact_agreement` and `decision_band_adjacent_agreement` (shares), Jev vs the LLM median. R8 / HLD §3.1: "never report a raw agreement percentage without the chance-corrected number beside it." It also measures machine-vs-machine consistency, which §3.6 calls reliability, not validity; the release gate (CT-CONFORM-15) therefore says nothing about whether Jev agrees with teachers.

### SV-09: MVVP and the bias checks have no execution schedule (Low, not yet due, Phase 2)

FR-STATS-05..09, 12, 15–19, 26, 27 are Phase 2. The functions exist (`stats/mvvp.py`, `stats/measurements.py`, `stats/comparisons.py`, `stats/engines.py`) but nothing runs them: not at run end, not at package approval, not when a panel member changes (FR-STATS-19), and not in the conformance suite. HLD §7.3 item 7 ("Run the MVVP per assignment type before trusting the panel on a live class, and re-run it whenever a panel member changes"): Jev became a panel member and no MVVP ran. Extends `design-gap-analysis.md` GAP-13/14.

### SV-10: A fabricated κ in shipped code (Low)

`console/vocabulary.py:447` `STANDING_AGREEMENT_FIGURE = {"kappa": 0.63, "n": 15}` is rendered by `results_screens.py:74-79` when the console has no store and `blind_labels_collected` is non-zero. `console/server.py:467` always builds with a real store, so the branch is unreachable for a teacher. It is a test double living in production code; move it under `tests/`.

### SV-11: Citation refusals decide what is graded and what can be validated (Critical, validity impact)

**Live.**
- Run A: 10 of 16 cells quarantined after three refused judge replies each; cited spans ranged from 6 to 104 bytes.
- Run B: 36 of 78 dispatched judge units refused, spread across five of the six judge models (OpenAI, Mistral, Meta, Google, Qwen), so not one model's quirk; 11 of the 18 random-arm units refused.
- **E7-001, the strong paper, received no score in either run.** Scored cells came only from the middle, weak and blank papers.
- All five Jev-accepted cells (2 in A, 3 in B) were lost: the FR-JUDGE-39 confirming call raises on a refused citation (`judge/worker.py:403-424`: "a decision is never final unconfirmed"). In Run B, Jev's three accepted bands on E7-001 were exactly the teacher key's.

**Why it is a validity gap and not only a reliability one.** The refusals correlate with answer quality by construction. A credit-giving verdict on a strong answer must quote the page, while "absent" or "none" on a blank answer needs no quote. The blind draw pools only admitted cells (`review/blind.py:72-88`), so the validation sample is "cells where the judge quoted correctly", which over-represents weak and blank papers. HLD §6.8 requires the opposite: "Draw 15 to 25 submissions at random". A κ over that population describes a different class from the one being graded, and here it hides the papers where a wrong grade costs a student the most. It also defeats R56: Run A delivered `grades_final = 0`, and Run B 2.

**Root cause (found while planning, 2026-11-13): every citing reply is refused.**
- The judge prompt asks for citations as offsets only: `"cited_spans": '[{"start": <byte offset>, "end": <byte offset>}]'` (`judge/prompt.py:91`, introduced in `a56e74c`, 2026-10-10, "state the extract and judge reply formats").
- The verifier needs the quoted text: `verify_span` requires `raw[start:end] == text.encode()`, and `_span_item` returns `None` for a span with no `text` (`integ/verification.py:41-60, 112-130`). So a reply carrying any span without `text` fails, **whatever its offsets**.
- Live proof: of the verdicts that survived, **6 / 6 (Run A) and 42 / 42 (Run B) are uncited** (`verdict.uncited = 1`, `cited_spans IS NULL`). Not one citing reply was accepted in either run. In the logged Run A reply for E7-002/C1a the judge copied the offered evidence offsets exactly, `(606, 641)` and `(635, 671)`, and was refused.
- Why the suite is green: the recorded fixtures' judge replies include `text` (for example `{"start": 245, "end": 369, "text": "The crate has weight down…"}` under `fixtures/`), so the offline path never exercises the live reply shape.
- A second, independent defect: the extraction step's spans are misaligned. The first evidence span offered for E7-002/C1a has the text `untrusted_content=1 -->Tomas lights`: it starts inside the region markup, about 23 bytes before the student's answer.

**Consequences, all observed.** The system accepts only judges who cite nothing. Credit-giving verdicts on strong answers naturally cite and are refused, so the strong paper is never graded. Every surviving verdict takes the ×0.80 uncited multiplier, and plausibly the "evidence insufficient" answers that fire SV-16's cap. And Jev's accepted decisions die on the confirming judge's citation. R42 (evidence-first), §7.3 item 3 (citation required) and FR-JUDGE-12 (uncited is a downgrade) are inverted in production: citing is punished and not citing is rewarded.

**Not a statistics fix.** It is a reply-contract defect plus an extraction-alignment defect, and both have to be fixed before any validity figure means anything. It is Phase 0 of the plan.

### SV-16: Routing confidence is constant, and holistic cells can never auto-accept (High, Phase 1)

**Design.** HLD §7.3 item 4: ordinal α is "the live confidence signal driving the C-to-D routing decision". R50: holistic criteria "carry a lower auto-acceptance ceiling". R12/R56: the review queue is budgeted, not proportional to class size.

**Code.** `agg/aggregate.py:86-103, 240-260`: base = α (≥ 3 judges) × holistic multiplier 0.85 × uncited multiplier 0.80, then hard caps (`agg/settings.py:46-53`: `sufficiency_flag` 0.25, `spans_verified` 0.25, `evidence_present` 0.25, `extractor_disagreement` 0.40). Thresholds: atomic 0.80, holistic **0.90** (`agg/settings.py:18-23`).

**Live (Run B).** `sufficiency_flag` adverse on 11 / 11 cells, `extractor_disagreement` on 9 / 11. Ten cells ended at exactly 0.25 whether α was 1.0 or 0.52. The eleventh (C3, 3 judges, α = 0.60, no caps) ended at 0.227 = α-derived: the only cell where α decided the figure. Max achievable holistic confidence is 1.0 × 0.85 = 0.85 < 0.90.

**Polarity checked, not inverted.** `_AGG_FAVOURABLE["sufficiency_flag"] = False` (`agg/rows.py:22-29`); the flag is "any panel member reported the evidence insufficient", computed once verdicts exist (`integ/gate.py:188-225`, CT-INTEG-11). The judges themselves wrote `evidence_sufficient = 0` on **33 of 42** verdicts in Run B, including verdicts on cells all five judges agreed on. So the cap is behaving as designed on what the judges say, and the open question is why judges call the evidence insufficient so often: the extraction stage supplied 0–1 spans per cell in Run A (`A-run.json` extract details), and/or the judge prompt contract invites the "insufficient" answer.

**Consequence.** Routing does not discriminate, so it cannot be validated (R22), and its α input almost never decides anything. With SV-14 every built line is holistic, so nothing ever auto-accepts and the queue is proportional to class size, the R12 failure. Two questions for the plan: (a) why judges report insufficient evidence on ~80 % of verdicts; (b) whether R50's "a lower auto-acceptance ceiling" was meant to mean "never".

### SV-17: Routing-policy validity is empty by construction (High, Phase 1)

`stats/comparisons.py:320-380` splits admissible labels by `routing` through `ROUTING_POLICY_ARM_SOURCES = {escalated_and_reviewed: (escalated_and_reviewed, reviewed), auto_accepted: (auto_accepted, auto)}` (`stats/settings.py:72-75`). Blind labels copy the cell's routing at draw time; live they carried `provisional` and `queued` (Run B: 6 and 5), neither of which maps to an arm. And no cell is ever `auto` (SV-16). Live result: `verdict='no_data'` with 18 random-arm units and 11 blind labels in the store. So even after SV-01 is wired, R22 cannot produce a verdict until the label's `routing` vocabulary and the arm mapping agree.

A second, separate break: HLD §7.1 and §9.6 make the random arm "statistically separable in the label store" by origin. The random-arm cells are marked on their work units (`origin='random_arm'`), but blind labels carry the fallback `origin='escalation'` (SV-12). So no label can be traced back to the random arm, and the unbiased single-judge-vs-panel estimate §7.1 calls mandatory is not computable from the label store either.

### SV-12: Blind labels cannot carry a scope (High, Phase 1)

**Design.** CT-STATS-02 / NFR-STATS-02: no figure without its scope; R23 population-scoped; R30 backend-scoped; #514 "labels record their backend". FR-STATS-17 needs `assignment_type`. R22's arms are separated by `origin`.

**Live.** All 17 labels across both runs: `run_id='eng7-class'` (the cohort), `student_ref='sub-…'` (a submission id), `origin='escalation'`, `package_version_id/backend_profile/panel_config/assignment_type = NULL`, `score_id = NULL`. The `origin` comes from a fallback, not from the cell: `review/blind.py:350` writes `origin=getattr(row, "origin", "escalation") or "escalation"`, and the `criterion_score` row it reads has no `origin` column. In Run A no cell was escalated (one-judge panel, no escalation seats), so all six "escalation" labels there are wrong. In Run B some cells were escalated, but the value is the fallback either way, so it says nothing about the cell. The library's figure therefore came back with `population_scope_id=None, backend_profile=None, panel_build_ref=None`, the exact shape `render_agreement_block` refuses ("this agreement figure names no population, backend or panel build, so it is not shown").

**Consequence.** Wiring `promote` (SV-01) alone would yield either a refused figure or one pooled across backends, the §3.6 error the scoping exists to prevent. The console's blind write path (`console/effects.py:412-445` → `ReviewService.submit_blind`) must carry the run's real identity and scope.

### SV-13: A graded class can never be purged (High, Phase 1)

**Design.** HLD §9.14 (purge of Tiers C and R is offered after acceptance); FR-STORE-07 (purge requires promotion first); S12 "purge of Tiers C and R is offered here".

**Live.** On a copy of Run A: `PurgePreconditionError: … no audit_record rows … no criterion_stats rows for cohort 'eng7-class' in Tier D`. The console's purge (`console/effects.py:37-66`) falls back to `discard_empty_cohort`, which refuses a class that held papers, and tells the teacher the class "is deleted only after its results are saved for validation". Nothing ever saves them (SV-01), so student work and narratives stay on disk with no way to remove them from the console.

**Known, but orphaned.** `WRITTEN_AHEAD_BLOCKERS` holds "#68 TC-EXTRACT-14 purge (waits on M-STATS/M-REVIEW promotion)" (`tests/support/impl.py:1332-1336`), keyed on the symbol `aeh.stats:promote_cohort`. No such symbol exists or is planned (the shipped method is `ValidationStats.promote`), so the PII-purge test stays red-by-design indefinitely and the gate that should force the fix never trips.

### SV-14: Every CLI-built criterion is holistic (Medium, needs a decision)

`pipeline/packages.py:442`: `scoring = _text(table, "scoring", …) or "holistic"`. The shipped `eng7-read-01.package.toml` declares no `scoring`, and its stored criteria are `C1, C1a, C1b, C2, C3 → holistic`. **The console path is affected too**: console authoring emits a package spec with no `scoring` key (`author/spec.py` never writes one) and builds through the same reader. The October live store (`Documents/temp/aeh_data/aeh-live-1`) shows the same all-holistic package. R49 says preservation is the null action, which may justify the default for free-text lines; but evidence-checklist aspects are atomic by construction. Effects: R51's atomic/holistic split always has an empty atomic side; R50 starts every line at full panel depth (Run B's 48 base units for 16 cells); the holistic auto-accept ceiling applies everywhere.

### SV-15: Small honesty defects (Low)

- `stats/agreement.py:332-339` returns `reason='no_blind_labels'` with `n=1`: the reason should say "too few to compute", not "none".
- The blind-sample action's response says `rows_written: 0` after writing a label row.
- The legacy rollup's absence sentence names the population by run id ("population run-d03a…"), against the teacher-facing-names rule.

### 4b. The teacher's journey (added 2026-11-13, after review)

Gaps SV-01 … SV-17 are about whether the figure is computed and shown. These five are about whether the console journey can produce honest blind marks at all. They were found by walking the SPA (`ui/src`) against HLD §6.8 and §7.9's touchpoint table. The step-by-step table is in the roadmap, §7.0.

### SV-18: The blind sample cannot be marked blind (High)

`ui/src/screens/BlindSample.tsx` and its read `console/screen_reads.py:444-499` give each seat the student's name, the question's label and a drop-down of level names. There is **no answer text and no level description**. The only screen that shows a student's answer is the student page (`StudentDetail.tsx`), which shows the system's level and the graders' quotes beside it. So a teacher who wants to read the answer must look at the system's mark, which is exactly the contamination §6.8 defines a gold label against. Each drop-down choice also submits at once (no draft, no progress count, no Finish), and the submitted label records `actor: "operator"`.

### SV-19: The blind sample comes after the results, not before (High)

The sample is a link inside Review (`Review.tsx:44`), reached after the teacher has seen the results. The run start and run monitor never mention it. HLD §6.8: "hide all system output, and have the teacher score those criteria independently **before seeing anything**." (The first draft of the roadmap repeated this mistake by putting the offer on the results screen; corrected there in W3.3.)

### SV-20: "Mark 10 to 15 calibration papers" is claimed but absent (Medium)

The SPA has no surface for the teacher's own pre-marked papers. The legacy upload page says they are "stored with the package for a later version; they are not scored in this administration" (`console/run_screens.py:75-81`). Yet `touchpoint_surface` reports the row as implemented at `/setup/optional` (`console/surfaces.py:380, 398-408`). M-CALIB (discovery, triage, elicitation, dual-score gates) exists in `aeh/calib/` but no console path reaches it. Note the design's position: these papers find ambiguous rubric lines and **are not a measure of accuracy** (§3.5, §6.9). An agreement figure from them would be both too small and selection-biased, since the teacher chooses them.

### SV-21: No screen shows a test's cumulative record (Medium)

Labels accumulate against the package across classes (R18, §6.8), and that cumulative figure is the only one that will ever pass n = 30 at classroom scale. No screen shows a package's validation record: not the package catalog, not Past tests.

### SV-22: The help promises what the screens do not do (Low)

`docs/teacher-guide-how-grading-works.md:260` promises "an agreement figure for the blind sample" on the results, which is never shown. `:203` still warns that the blind screen offers generic B1–B5 labels; it now serves the package's declared levels (`screen_reads.py:477-483`). Separately, the whole-grade sample (`/runs/{id}/sample`) has no SPA screen, though the touchpoint census lists it as implemented; it is adjacent to this analysis rather than part of it.

---

## 5. Plausible, still needs a probe

- **P-1. Atomic/holistic separation on screen (R51).** `agreement` separates them (FR-STATS-03), but the unscoped probe figure carried `scoring_model=None` over a population mixing two-band and four-band criteria. Whether a scoped call refuses to pool, and whether any renderer passes the split through, is moot until SV-02 and SV-14 are settled.
- **P-2. Pooled κ across criteria with different band scales.** The overall figure pooled C1a/C1b (2 bands) with C2/C3 (4 bands). κ over ordinals from different scales is not interpretable as one number; check whether the design intends a per-criterion headline with the weakest criterion beside it (FR-STATS-13).

---

## 6. What is implemented and does run

So the plan builds on, not around, these:
- The admissible-label filter, once (`stats/admissibility.py`, NFR-STATS-04), including `saw_system_output` (#356).
- Blind labels stored with `label_type = 'blind'` through the console (`console/effects.py:412-445`), with the blind screen showing no system output (CT-REVIEW-09).
- Judge-vs-judge ordinal α in aggregation (`agg/agreement.py`) on cells with ≥ 2 verdicts, driving routing.
- The random arm draw (`orch/enumeration.py:288`), unsuppressible.
- Override histories feeding escalation history (`pipeline/hooks.py:127`) and disagreement rates feeding review ranking (`review/stored_rows.py:184`).
- Deterministic (MCQ) results separated from judged ones (R53) in the filter.
- A minimum n for a headline (`STATS_MIN_N_FOR_HEADLINE = 30`, `stats/settings.py:21`) and the too-few qualifier (FR-CONSOLE-38).

## 7. Direction for the plan (not the plan)

The plan is the next step; these are the decisions it has to take, in dependency order:
0. **Make grading complete before measuring it** (SV-11, SV-16): fix the citation refusals that leave strong papers ungraded, and find why `sufficiency_flag` is adverse on every cell. Until then any κ describes a skewed subset of the class.
1. **Compose validity into the run** (SV-01, SV-12, SV-17): write blind labels with their real run, student, origin and scope; align the routing vocabulary with the arm mapping; call `promote` on blind submission and on finalization (one owner, idempotent per administration, recording skip vs computed separately). This also unblocks purge (SV-13).
2. **Show it in the SPA** (SV-02, SV-06): agreement read + Results block with n, scope, atomic/holistic, too-few qualifier, absence sentence; offer the blind sample at run end with skip + cost; show the comparison after submission.
3. **Decide the holistic defaults** (SV-14, SV-16): what `aeh package build` defaults to, and whether the holistic ceiling may sit above the holistic maximum.
3a. **Decide ADR-50's default** (SV-03): keep Jev-final on only behind NFR-STATS-06's evidence, or store the confirming judge as a real verdict so the cell carries an α; run FR-STATS-26/27 on every `promote`.
4. **Make routing falsifiable** (SV-04, SV-05): ship a three-family live profile with escalation judges and the random arm on; run `routing_policy_validity` in `promote`.
5. **Chance-correct conformance** (SV-08) and schedule the MVVP (SV-09) at package approval and on panel change.
6. **An end-to-end validity journey test**: run → blind sample → rollup shows κ with n. Its absence is why every module passed and the composition never existed.
