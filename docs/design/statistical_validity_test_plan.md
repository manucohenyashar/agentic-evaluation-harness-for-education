# Test Plan: Statistical Validity — marks the teacher can trust, and the evidence shown

**Design input:** `docs/design/statistical_validity_design_delta.md` v1.16-delta. It applies on
top of `detailed-design.md` v1.4 and every earlier delta, the last being console clarity
v1.15-delta r6. Code baseline: `main` @ `b90a1f8`. **Status:** Draft, for review before
`/plan-to-issues`.
**Version:** 1.16-plan-delta r2  **Date:** 2026-11-14  **Author:** `/create-test-plan`.
**r2** adds the cases for the delta's r2 (§3.7: SV-23…34, the HLD re-audit), resolves OQ-1 and
OQ-2 as the delta's D6/D7 (pending confirmation), and adds the **air-gapped journey** as the third
named journey.

This plan claims: **if every test in here passes, then the following hold.**

- A judge reply built exactly as the prompt describes is accepted, and its citations survive
  verification. A quote the judge mis-counted is relocated only to its single exact occurrence,
  and is never guessed.
- Every blind label records the run, student, scope and origin it came from. The agreement
  figures are computed **once**, when the teacher finishes or skips the sample, and never
  before.
- While the sample is open, no teacher-facing read shows the system's mark for a drawn
  answer. The blind screen carries nothing derived from grading.
- The teacher sees per-question agreement with its n and a "too few" warning, and never an
  accuracy percentage. Marked examples produce differences and questions, never a rate. A
  clarified rubric goes live only from the next class, after both gates pass.
- Against real OpenRouter on the panel profile, the 2026-11-13 failures are gone, measured
  against the delta's §8 targets.
- (r2) The teacher's Review screen is the budgeted, ranked queue M-REVIEW builds, with group
  decisions and a stated residual; the whole-grade sample is offered; a grade that unreviewed
  lines could move is shown as a range, and finalizing names how many; every grade view names
  the test version and graders; the student page shows feedback before the mark.
- (r2) No published judged band lacks a descriptor, and every published line records who chose
  its scoring model.
- (r2) The local provider addresses the server by the name it serves, an `edge-local` run on
  recordings makes zero network calls, and the same run has been driven once against a real local
  server on the developer box.

**New requirement surface:**
- FR-JUDGE-40…42, FR-INTEG-13/14, FR-EXTRACT-14
- FR-PKG-29, FR-AGG-21…23, FR-CONF-38/39
- FR-REVIEW-25…30, FR-STATS-30…36, FR-PIPE-20/21, FR-STORE-22
- FR-CONSOLE-80…90, FR-UI-37…46
- FR-SETUP-20/21 (amends FR-SETUP-15), FR-CALIB-16…19
- FR-CONFORM-19/20, FR-HELP-08
- NFR-UI-05, NFR-STATS-07, NFR-CALIB-05
- **r2:** FR-CONSOLE-91…97, FR-UI-47…54, FR-AUTHOR-33/34, FR-PKG-30, FR-CONF-40, FR-PROV-47/48,
  FR-CONFORM-21, FR-PIPE-22, FR-HELP-09, NFR-UI-06, NFR-PROV-12; amended FR-CONSOLE-89 (D6) and
  FR-INTEG-13 (D7)

**Contract surface (§4 of the delta):**
- **New:** CT-JUDGE-31/32, CT-INTEG-19/20, CT-EXTRACT-18, CT-PKG-24, CT-AGG-25, CT-CONF-26,
  CT-REVIEW-26/27, CT-PIPE-15/16, CT-STATS-27/28/29, CT-STORE-20, CT-CONSOLE-55/56/57,
  CT-CALIB-18, CT-CONFORM-18. **r2:** CT-CONSOLE-58/59, CT-UI-12, CT-CONF-27, CT-PROV-33,
  CT-PKG-25, CT-AUTHOR-28, CT-PIPE-17.
- **Amended:** CT-AGG-14, CT-REVIEW-09, CT-CONSOLE-17, CT-SETUP-11, CT-CALIB-15, CT-PIPE-01
  (Consumers only). **r2, additive:** CT-CONSOLE-56 (D6, a stronger promise), CT-INTEG-19 (D7,
  region scope), CT-PROV-09 (Consumers only).
- **Seven clauses are breaking:** CT-AGG-14, CT-REVIEW-09, CT-REVIEW-26, CT-STATS-27,
  CT-CONSOLE-17, CT-SETUP-11 and CT-CALIB-15. The delta's §11 handoff lists six and leaves out
  CT-REVIEW-09, which its own §4 marks breaking. This plan treats all seven as breaking.

Everything else the delta cites is consumed through the existing suites (§4.2, §7a) and is
not re-specified here.

---

## 1. Risk register

Severity combines blast radius, reversibility and detectability. Contract clauses are scored
low-detectability by default, because a broken clause shows up in a neighbour.

| Risk | Module / clause | Failure imagined concretely | Blast radius | Reversible? | Detectability | Severity | Depth |
|---|---|---|---|---|---|---|---|
| RSV-01 | M-JUDGE / CT-JUDGE-31 | The prompt and parser drift apart again, as with `{start,end}` in `a56e74c`. Every citing live reply is refused while the recorded fixtures, which carry `text`, keep the suite green. | Every grade; the strong paper never graded | Re-run | **Silent** offline | **Critical** | round trip from the rendered prompt + mutation + live |
| RSV-02 | M-INTEG / CT-INTEG-19 | Relocation matches loosely: curly quotes, NFC/NFD forms, whitespace, case, or a phrase found in **another question's region**. A judge then cites words the student wrote elsewhere, and the verdict counts as cited. | Confidence and auto-accept; forgery protection | Re-run | Silent | **Critical** | partition table + adversarial + property |
| RSV-03 | M-INTEG / CT-INTEG-20 | An accepted span includes `untrusted_content=1 -->` bytes, the live E7-002/C1a case. A marker fragment becomes "evidence". | Judge input, citations | Re-run | Silent | High | boundary bytes at the marker edge |
| RSV-04 | M-PKG / CT-PKG-24 | The CLI path and the console authoring path still default differently, so ENG7 built in the console stays all-holistic. | Panel depth, routing, R51 | Republish (published versions never change) | Silent | High | parity case + mutation |
| RSV-05 | M-AGG / CT-AGG-14 | The holistic multiplier is read live. A resumed run aggregates half the class at 0.85 and half at 0.95. | One run's routing | Re-run | Silent | High | pause/resume integration |
| RSV-06 | M-REVIEW / CT-REVIEW-26 | The console effect still writes the cohort id as `run_id` and the submission id as `student_ref` (SV-12). A `ReviewService`-level test stays green over it, because the bug lives in `console/effects.py`. | Every agreement figure | Labels re-keyable only by hand | **Silent** | **Critical** | through the console API + mutation |
| RSV-07 | M-PIPE / CT-PIPE-16 | Promotion fires at finalization, which happens at run completion, before any mark. The idempotency rule (FR-STATS-33) then discards the teacher's later blind marks. | The whole validity record | **No** (labels claimed once) | **Silent** | **Critical** | spy over every trigger + mutation |
| RSV-08 | M-REVIEW / CT-REVIEW-27 | "Approve all grades" or `finalize_batch` closes the draw. | The sample | Re-draw impossible after close | Silent | **Critical** | state-machine table |
| RSV-09 | M-CONSOLE / CT-CONSOLE-56 | A drawn line's band leaks through a read the FR does not name: the AI-calls view ("How was this graded?"), the review queue, or the per-question row. On ENG7's single-line Q2/Q3, the question's points **are** the line's points. | Blindness, so every κ is contaminated | **No** (the teacher has seen it) | Silent | **Critical** | route-table census + inference arm (OQ-1) |
| RSV-10 | M-REVIEW / CT-REVIEW-09 | A blind-seat field such as an extracted span or cited quote, added "to help", carries a judge's choice into the blind screen. | Blindness | **No** | Silent | **Critical** | exact-key allowlist + query trace |
| RSV-11 | M-STATS / FR-STATS-32 | κ computed wrongly on a two-band line, or atomic and holistic pooled into one figure. | The teacher's trust figure | Recompute | **Silent** (plausible numbers) | **Critical** | hand-computed references |
| RSV-12 | M-STATS / CT-STATS-29 | The validity read uses `agreement_kappa`, which is NULL for every multi-criterion test, so the block always says "no figure". | The block's purpose | Yes | Silent (looks like "too few") | High | consumer census + mutation |
| RSV-13 | M-STATS / CT-STATS-27 | The arm mapping is wrong, so `routing_policy_validity` stays `no_data` for ever (SV-17). | The routing verdict | Yes | Silent | High | seeded arms |
| RSV-14 | M-CALIB / CT-CALIB-18 | A marked example's system score reaches a class list, an export, the label table or `aeh.stats`, and a teacher-chosen paper inflates agreement. | Validity record; exports | Hard | Silent | **Critical** | census over every sink |
| RSV-15 | M-CONSOLE / CT-CONSOLE-57 | A clarified rubric R₁ is swapped onto an already delivered class, or ships with a warning after a failed gate. | Delivered grades | **No** | Silent | **Critical** | decision table + export pin |
| RSV-16 | M-CONSOLE / FR-CONSOLE-87 | An examples read returns a match rate, which the teacher reads as accuracy (CT-CALIB-03). | The teacher's mental model | Yes | Loud to a reader | High | key and value census |
| RSV-17 | M-STORE / CT-STORE-20 | A promoted class still cannot be purged. Or purge leaves `blind_draft` rows, the teacher's marks per named student. | Privacy | **No** | Silent | **Critical** | integration + checklist |
| RSV-18 | Migrations J1/R1/S1/P1/P2 | A pin isn't bumped, so a store opens short. Or S1 is missing when `aeh.calib` isn't imported. | Every open | Yes | Loud (distant `no such column`) | High | upgrade + defaults + CHECK |
| RSV-19 | Recordings | The re-keyed recordings change a reply's bytes, or are hand-written for the new prompt. Replay then tests a fiction. | Every replay test | Yes | Silent | High | reply-byte manifest |
| RSV-20 | M-CONSOLE / FR-CONSOLE-85 | The fabricated κ = 0.63 survives on a legacy path. | Trust | Yes | Silent | High | symbol + value census |
| RSV-21 | M-UI / FR-UI-38 | The agreement block is below the fold, or says "accuracy 87 %". | Teacher decisions | Yes | Loud to a reader | High | viewport + text census |
| RSV-22 | System, live | Against real OpenRouter, refusals stay above 5 % (for example, judges quote paraphrases). | The release | Yes | Loud | **Critical** | live acceptance against §8 targets |
| RSV-23 | M-REVIEW / FR-REVIEW-30 | The window lapse never closes the draw, so a class with a window and no teacher action never has a record. | One class's evidence | Re-close by hand | Silent | Medium | clock-injected case (OQ-3) |
| RSV-24 | M-CONF / FR-CONF-39 | The panel profile pins a model that no longer exists. | The live check | Yes | Loud | Low | parse case only, deliberately |
| RSV-25 (r2) | M-CONSOLE / CT-CONSOLE-58 | The SPA read computes its own order or counts instead of serving `build_queue`'s, so the header's numbers and the service's disagree, or a blind-sample or deterministic item is listed. The legacy S9 tests stay green over it. | The teacher's main screen; the budget's meaning (R12) | Yes | Silent (plausible list) | **Critical** | header equality against the service + item-set census + mutation |
| RSV-26 (r2) | M-UI / CT-UI-12 | A numeric score input, a mark rendered above its feedback, or a band shown read-only returns to the SPA (inv. 2, 10, 16). Each is a reasonable-looking UI change. | Central-tendency bias in every label; the teacher's authority | Labels contaminated: **no** | Silent | **Critical** | DOM census over every route + mutation |
| RSV-27 (r2) | M-CONSOLE / CT-CONSOLE-59 | A grade at boundary risk is served as a point because the read drops `score_low/high`, or the console recomputes them. | A student's grade shown as certain when it is not (R58) | Yes | Silent | High | field equality against M-GRADE's stored row + mutation |
| RSV-28 (r2) | M-UI / FR-UI-51 | One grade-showing route has no footer, so a grade cannot be traced to its test version and grader (R66). | Defensibility of every grade on that route | Yes | Silent | High | route-table census |
| RSV-29 (r2) | M-AUTHOR, M-PKG / CT-PKG-25, CT-AUTHOR-28 | A judged band with no descriptor is published; the judge picks among bare names ("Band 2"), a magnitude judgement with no checkable condition (R40). | Every verdict on that line; compression | Republish | **Silent** (κ looks fine: compression is shared) | **Critical** | publish refusal + prompt census + mutation |
| RSV-30 (r2) | M-PROV, M-CONF / CT-PROV-33, CT-CONF-27 | The local provider still sends the weights path as `model`; or `served_as` is hashed into `panel_build_ref` so a rename invalidates the validation record. The offline school's first run fails at the first call. | The whole `edge-local` profile (R1) | Yes | Loud at the school, **silent** in CI | **Critical** | programmed-transport wire assertion + hash equality + the live smoke |
| RSV-31 (r2) | M-PIPE / CT-PIPE-17 | An `edge-local` run on recordings reaches the network: a retention probe, a model listing, a help call. | R4 at a school with no consent for egress | **No** (bytes left) | Silent | **Critical** | socket guard over the whole journey |
| RSV-32 (r2) | M-CONSOLE / FR-CONSOLE-97 | A 300-sheet class is read with no estimate and no ceiling; the spend is discovered on the provider's dashboard (R5). | The school's budget | Money spent: **no** | Loud, late | High | estimate + ceiling pause/resume |
| RSV-33 (r2) | M-PROV / FR-PROV-48 | The retention pre-check passes on configuration alone and a student's page reaches a retaining host at the first call. | R4 | **No** | Silent | High | probe census + refusal case |

Depth rule:
- **Critical/High** risks get cases at two or more rungs and a regression entry (§3.17).
- **Medium** (RSV-23) gets a unit case and one integration path.
- **Low** (RSV-24) gets one parse case. The model pins are a manual pre-merge check (§7a).
- (r2) RSV-30 and RSV-31 are the two risks whose live half runs only on the developer box with a
  local server (§2.5, E3-dev). The recorded half runs in E1 on every push.

## 2. Test strategy

### 2.1 Levels and shape

The delta has three kinds of work:
- **Pure logic:** spans, defaults, aggregation and κ.
- **A composition change:** labels, the draw state and promotion.
- **Screens:** the screens that show the result.

The shape follows from that:

- **E1 unit (rung 0–1).** `relocate_span`, the marker boundary, the citation decision table,
  FR-PKG-29's table, FR-AGG-22's table, knob precedence, arm mapping, κ/QWK against
  hand-computed references, origin derivation, and the draw state machine. Many small cases.
- **E1 integration (rung 3).** A real seeded store, driven through `serve_console()` wherever
  a console path exists. **The label, draw and promotion cases go through the console API,
  never `ReviewService` directly**, because SV-12 lived in `console/effects.py`. A
  service-level case would stay green over the very defect this delta fixes (RSV-06).
- **E1 journeys (rung 3).** The **validity journey** (TC-E2E-16) and the **skip journey**
  (TC-E2E-17), both on `RecordedFixtureProvider` through the console API.
- **E6 browser (rung 4).** Every FR-UI case, the blindness screen census, and the recorded
  console walk. Playwright per `tests/support/spa.py`, with zero egress.
- **Live (marker `live`).** The §8 acceptance (TC-E2E-18), on the panel profile, synthetic
  data only.

### 2.2 Mock-vs-real policy

- **Provider:** `RecordedFixtureProvider` in E1/E6, real OpenRouter in TC-E2E-18 and the capture run TC-E2E-21 only.
  - Recordings are keyed by a SHA-256 over the whole request (`prov/request_key.py`). So the
    FR-JUDGE-40 prompt change (judge-prompt/3 → /4) moves every judge key.
  - FR-PKG-29 also changes ENG7's call set: C1a/C1b become atomic, with base depth 1 instead
    of 3.
  - **S1 re-keys the existing recordings in the same PR, with every reply byte-identical**,
    following the `a56e74c` precedent (446 keys moved, replies unchanged). TC-JUDGE-51 is the
    check.
  - Calls that FR-PKG-29 removes are dropped. Calls it adds are never hand-written: they come
    from TC-E2E-21's `record=True` capture run (the recording-honesty rule).
  - The live-shape judge replies FR-JUDGE-42 asks for are likewise **captured**, not
    authored.
- **The reply-shape round trip (TC-JUDGE-48) uses no provider at all.** It builds the reply
  from the **rendered prompt text**, not from a recording. That is what makes it fail when
  prompt and parser drift (RSV-01).
- **Store:** always real (rung 3 minimum) for labels, draw state, promotion, purge and
  migrations.
- **Clock:** injected for the window lapse (TC-REVIEW-105).
- **Statistics:** never mocked in a case that asserts a figure. κ references are computed by
  hand and written into the test as literals.
- **Spies** (wrapping, not replacing) on `ValidationStats.promote` and the agreement
  functions. They prove *when* promotion runs and that a read never recomputes (NFR-STATS-07).

### 2.3 Oracles

| Oracle | Used by |
|---|---|
| Exact `Span` / `None` from `relocate_span`; `verify_span` on stored offsets | INTEG, JUDGE |
| The parsed declaration from the **rendered prompt** (reply built field-for-field) | TC-JUDGE-48 |
| Mutation check per clause (§4.1): a named plausible change turns the case red | every clause |
| Hand-computed κ / QWK / α literals, worked in the test docstring | STATS-41, CONFORM-19 |
| Store row inspection (`label`, `blind_draft`, `package_validation`, `validation_record`, `verdict.reanchored`, `cohort.purpose`) | REVIEW, STATS, STORE |
| Call counts on a spy (promote called 0 or 1 times per trigger) | PIPE-40, STATS-47 |
| Exact-key allowlist on a payload (the key set equals the allowlist) | REVIEW-106, CONSOLE-107 |
| Deny-list value scan: a drawn line's band name, reason, quotes or feedback appear in no response | CONSOLE-108, UI-45 |
| Exact teacher sentence (string equality on the delta's quoted text) | every FR-UI and outcome |
| Element bounding box inside 1280×720 | UI-36, UI-37 |
| Import-graph census | PIPE-42 |
| Live measurements against the delta's §8 table | E2E-18 |

Screenshots are never oracles.

### 2.4 Test data

- **ENG7 and PS9 worlds:** the shipped packages, sample sheets and rosters.
  - After S3, ENG7 publishes C1a/C1b `atomic` and C2/C3 `holistic`.
  - The samples' **intended bands** play the teacher in the journeys and the live check, and
    are labelled as such.
  - They are never accuracy evidence: the sample author wrote both the sheets and the bands.
- **Citation corpus** (built in T1, in-tree):
  - the canonical documents of ENG7 E7-001…004 and PS9 S9-003 from the existing ingest
    fixtures;
  - per document, quotes occurring 0, 1 and 2 times, one occurring once but in another
    question's region, and multi-byte UTF-8 text (`é`, `—`, a Hebrew word);
  - curly/straight quote pairs, NFC/NFD pairs, and a quote ending at a region marker.
- **Validity seed** (built in T4/T6): a cohort store with one administration and 2 judged
  criteria:
  - an atomic two-band line with 12 blind labels, confusion `[[5,1],[2,4]]`;
  - a holistic four-band line with 12 blind labels, a known confusion matrix;
  - a deterministic line, which must never appear in a figure;
  - routing spread across `queued`, `reviewed`, `provisional`, `auto` and `triage`, and
    origin across `base`, `escalation` and `random_arm`.

  The hand-computed κ and QWK go in the test's docstring. For the atomic line,
  p_o = 9/12 = 0.75 and p_e = (6·7 + 6·5)/144 = 0.5, so κ = 0.5.
- **Record seed:** three administrations of one package version (12 marked, skipped, 20
  marked), giving n = 32 ≥ 30. A variant at 29 sits on the boundary.
- **Annotated-scan fixture** for FR-SETUP-21. Its form depends on OQ-4 (how marks are
  detected), so TC-SETUP-27 is written ahead and its input is fixed when S15 answers OQ-4.
- **Synthetic only.** Every remote call uses `synthetic` consent. A `real` class is refused
  before any call (R31; TC-CALIB-21).

### 2.5 Environments

- **E1 and E6** run on the developer box. Windows only (memory: Windows-only suite seams).
- **Live** needs `OPENROUTER_API_KEY` from `.env-dev` and a fresh data folder.
  - Profile: `live-test.panel.toml` (FR-CONF-39).
  - Assumption: run cost ceiling 15 USD, and whole-walk spend ≤ 25 USD. The panel profile
    makes about 4× the calls of the 5 USD smoke walk. These figures are tightened from the
    first recorded run.
- **NFR-STATS-07** is measured on the developer box, because there is no reference hardware
  (memory: release checklist & hardware). The result is reported as "dev box", not "reference
  machine".
- **(r2) E3-dev — a local model server on the developer box.** `LOCAL_INFERENCE_BASE_URL` points
  at a local OpenAI-compatible server (llama.cpp or Ollama) serving one small instruct model and
  one small vision model, both with `served_as` set (FR-CONF-40). Assumption (NFR-PROV-12): ≤ 4B
  parameters, ENG7's four sheets in ≤ 30 minutes. Cases run under the `live` marker and are
  selected with `-k local`; there is no `live_local` marker (the registered markers are
  `integration`, `live`, `slow`, `browser`, `property`, `fuzz`, `e2e`, `contract`,
  `writtenahead`). They skip without the URL. The recordings they capture land in
  `fixtures/F-LOCAL/` and feed the air-gapped journey (TC-PIPE-44). This is **not** E4/E7, the
  target hardware of HLD §8.5 (#157), and the plan says so wherever E3-dev is used.

### 2.6 Determinism and flake policy

- **Blind draw:** the draw is seeded (`BlindSamplingMixin._rng`). Cases pin the seed and
  assert the drawn set.
- **Clock:** injected for the window lapse and the run-start minutes. E6 asserts formats, not
  wall times.
- **Live variance:** TC-E2E-18 asserts §8's rates as one-run acceptance thresholds and records
  every figure. It never asserts a specific band (the base M-PROV reproducibility non-promise).
  - A failure below threshold is reported with the figures, not retried until green.
- **κ:** deterministic from the seeds; no statistical tolerance is needed, except
  `pytest.approx(abs=1e-9)` on floats.

### 2.7 Tooling

- Pytest with the repo's markers (`browser`, `integration`, `live`, `writtenahead`), the
  `scripts/test.sh` fast tier, Hypothesis for the property arms, and the Playwright sync API.
- File naming: `test_tc_<area>_<nn>_<slug>.py`. Docstrings carry TC/FR/CT traces and a
  "Markers." paragraph.
- No new framework. `tools/live_validity_check.py` is product code (FR-CONFORM-20), tested by
  TC-CONFORM-20.

### 2.8 Contract-verification policy

**The provider side owns each clause suite**, which runs on every change to that module:

| Clauses | Suite |
|---|---|
| CT-JUDGE-31/32 | `tests/contract/judge/` |
| CT-INTEG-19/20 | `tests/contract/integ/` |
| CT-EXTRACT-18 | `tests/contract/extract/` |
| CT-PKG-24 | `tests/contract/pkg/` |
| CT-AGG-14/25 | `tests/contract/agg/` |
| CT-CONF-26 | `tests/contract/conf/` |
| CT-REVIEW-09/26/27 | `tests/contract/review/` |
| CT-PIPE-01/15/16 | `tests/contract/pipe/` |
| CT-STATS-27/28/29 | `tests/contract/stats/` |
| CT-STORE-20 | `tests/contract/store/` |
| CT-CONSOLE-17/55/56/57 | `tests/contract/console/` |
| CT-SETUP-11 | `tests/contract/setup/` |
| CT-CALIB-15/18 | `tests/contract/calib/` |
| CT-CONFORM-18 | `tests/contract/conform/` |

**Doubles:** `RecordedFixtureProvider` is the only double that stands in for a contract-bearing
module here. It is held to CT-JUDGE-31 by TC-JUDGE-51: every re-keyed judge reply carries
`text`, and the replies are byte-identical to the previous ones. No new double is introduced.
In particular, no fake `ValidationStats`: promotion is always real and only spied on.

**`Requires` rows → pair cases (rung 2+):**

| Pair | Case |
|---|---|
| M-JUDGE → CT-INTEG-19/20 | TC-JUDGE-49 (real `relocate_span`) |
| M-EXTRACT → CT-INTEG-19 | TC-EXTRACT-20 |
| M-AGG → CT-JUDGE-32 (`reanchored` counted, relocated span counts as cited) | TC-AGG-34 |
| M-AGG, M-ORCH, M-STATS → CT-PKG-24 | TC-PKG-40, TC-AGG-35 |
| M-STATS, M-REVIEW, M-ORCH → CT-AGG-14 amended | TC-AGG-35 |
| M-CONSOLE → CT-CONF-26 | TC-CONF-46 |
| M-STATS → CT-REVIEW-26/27 | TC-STATS-39, TC-PIPE-40 |
| M-CONSOLE → CT-REVIEW-09 amended | TC-CONSOLE-107 |
| M-CONSOLE, M-STORE → CT-PIPE-16 | TC-PIPE-40, TC-STORE-31 |
| M-CONSOLE → CT-STATS-27/28/29 | TC-CONSOLE-104 |
| M-UI → CT-CONSOLE-55/56 | TC-UI-36, TC-UI-45 |
| M-CALIB → CT-PIPE-01 (the new edge) | TC-PIPE-43 |
| M-CALIB, M-UI → CT-CONSOLE-57 | TC-CONSOLE-115 |
| M-STATS, M-CONSOLE, M-REVIEW → CT-CALIB-18 | TC-CALIB-22 |

**Blast-radius rule for CI:**

| Changed module | Re-run |
|---|---|
| M-JUDGE / M-INTEG / M-EXTRACT | their clause suites, the agg and stats suites, TC-E2E-16, and the replay family (any `F-*` recording consumer) |
| M-PKG | the pkg clause suite, plus agg, orch, stats, console, and the authoring suites |
| M-AGG / M-CONF | the agg and conf clause suites, plus review, stats, orch, TC-CONF-46 |
| M-REVIEW | the review clause suite, plus stats, console, `tests/browser/spa`, TC-E2E-16/17 |
| M-STATS / M-PIPE | their clause suites, plus console, store (purge), TC-E2E-16/17, TC-REQ-90 |
| M-CONSOLE | the console clause suite, plus the E6 family |
| M-SETUP / M-CALIB | their clause suites, plus TC-CALIB-22, TC-CONSOLE-111/112/115, TC-E2E-20 |

**Compatibility:** the seven breaking clauses (listed at the top of this plan) re-verify every consumer named in the
delta's §4 in the same PR as the change. §4.3 lists the existing tests each one turns red; they
are re-based in the implementing PR, never deleted. A red clause suite is a design
conversation, never a test edit.

### 2.9 Entry / exit criteria

**Entry:**
- The delta has been reviewed, and OQ-1 (held-back inference) and OQ-2 (relocation scope) are
  answered. Their cases are written against the stricter reading until then.

**Exit:**
- 100 % of P0 cases green: every Critical risk's cases, TC-JUDGE-48, TC-E2E-16/17, and the
  censuses TC-CONSOLE-108, TC-CALIB-22 and TC-UI-45.
- No open Critical or High defect.
- Every clause suite green.
- §4.3's red-by-design list fully re-based.
- `WRITTEN_AHEAD_BLOCKERS` holds no entry for a closed story.
- The fast tier green on top of `main`'s known baseline reds (diffed).
- **TC-E2E-18 meets the §8 targets against real OpenRouter.** Its figures are recorded in
  `docs/live-tests/02-live-readiness-and-blockers.md`.

---

## 3. Test cases

Format: ID (traces) — *title*. Setup / input. **Oracle.** Expected. Level.

### 3.1 Citations that survive (M-JUDGE) — E1

- **TC-JUDGE-48** (FR-JUDGE-42, CT-JUDGE-31; RSV-01) — *the reply-shape round trip* (named
  journey 1).
  1. Render the judge prompt for ENG7 E7-001 / C2 with the real invariant prefix.
  2. **Parse the reply format out of the rendered prompt text.** Do not import
     `_REPLY_FIELD_SHAPES`: the test reads what a model reads.
  3. Build a reply field-for-field from that declaration. Each `cited_spans` item gets real
     `start`/`end` and, if declared, `text` set to the canonical document's own bytes at those
     offsets. **The cited offsets must match no extracted span offered in the request.**
     Otherwise FR-JUDGE-41 would fill in the missing `text`, and the mutation below would stay
     green.
  4. Feed it through the real parser and `_refuse_unverified_citations` against the real
     canonical document from ingesting E7-001.

  **Oracle:** the verdict is stored, cited, with `reanchored = 0`. Arm (b) builds the reply with
  `start`/`end` each shifted by +3 (the model mis-counted) and the same `text`. Expected:
  stored cited, offsets equal the true occurrence, `reanchored = 1`.

  **Mutation:** set the declared shape back to `[{"start", "end"}]`. Arm (a) goes red, because
  a reply built from that declaration has no `text` and is refused. This is the defect that
  shipped in `a56e74c`. Rung 1, no provider.
- **TC-JUDGE-49** (FR-JUDGE-40, CT-JUDGE-32; pair M-JUDGE→CT-INTEG-19/20) — *the citation
  decision table*, on the LLM seat, the decision seat, and `_verifies_as_pseudonymized`
  (#593). The table is run once per seat:

  | # | Span | Expected |
  |---|---|---|
  | (a) | verifies | cited, offsets unchanged, `reanchored = 0` |
  | (b) | offsets off by 3, `text` occurs once in the unit's region | cited, relocated offsets stored, `reanchored = 1` |
  | (c) | offsets off, `text` occurs twice | span refused; verdict outcome as today's FR-JUDGE-30 for a refused span (pinned from the current behaviour, OQ-5) |
  | (d) | `text` absent from the document | refused, as (c) |
  | (e) | two spans, one verifies and one relocates | cited, both stored, `reanchored = 1` |
  | (f) | `text` correct, offsets point at a different sentence that is also in the document | relocates to `text`'s occurrence. The offsets never win over the words |

  **Oracle:** the stored verdict row and its spans. Rung 1 with a real `M-INTEG`.
- **TC-JUDGE-50** (FR-JUDGE-41) — *offsets copied from offered evidence.* A unit's request
  offers extracted span X at (120, 168).
  - A reply span `{start:120, end:168}` with no `text` takes X's text and verifies.
  - `(121, 168)` with no text is refused (boundary).
  - Offsets equal to an extracted span offered to a **different** unit are refused.

  Rung 1.
- **TC-JUDGE-51** (CT-JUDGE-31, CT-JUDGE-32; RSV-19) — *recordings re-keyed honestly.* For
  every `F-*` recording consumed by a judge test:
  - each judge reply's `cited_spans` items carry `text`;
  - the set of reply bodies after the judge-prompt/4 re-key equals the set before, byte for
    byte (a sha256 manifest committed with S1);
  - no reply exists without a matching captured request.

  A property arm, CT-JUDGE-32's stored invariant, runs over the F-DEV pipeline replay: for every
  stored verdict, `verify_span(doc, span)` is true on every stored span, and `reanchored = 1`
  iff the parser relocated one. Rung 0 + rung 3.

### 3.2 Relocation and the marker boundary (M-INTEG) — E1

- **TC-INTEG-20** (FR-INTEG-13, CT-INTEG-19; RSV-02) — *`relocate_span` partitions.* Expected
  return values, for spans where `verify_span` is false:

  | Text | Expected |
  |---|---|
  | `""` | `None` |
  | 0 occurrences | `None` |
  | 1 occurrence | `Span(start, end)` at its byte offsets, with `doc[start:end] == text.encode()` |
  | 2 occurrences | `None` |
  | 1 occurrence at byte 0 | span at 0 |
  | 1 occurrence ending at the last byte | span ending at `len(doc)` |
  | multi-byte `"café — שלום"`, 1 occurrence | **byte** offsets, not character offsets |
  | curly `“so”` vs straight `"so"` in the doc | `None` |
  | NFD `é` vs NFC in the doc | `None` |
  | double space vs single | `None` |
  | different case | `None` |

  **Oracle:** exact values. Rung 0.
- **TC-INTEG-21** (CT-INTEG-19) — *pure, model-free, zero-cost.*
  - Under an egress spy and with no store open, 1,000 calls make no provider call and no
    store access, and return identical results.
  - Hypothesis property: for any document and any text, if the result is not `None` then
    `verify_span(doc, result)` is true and `result.text == text`.

  Rung 0.
- **TC-INTEG-22** (FR-INTEG-14, CT-INTEG-20; RSV-03) — *no span crosses region markup.* On the
  ENG7 canonical document:

  | Span | Expected |
  |---|---|
  | ends at the byte before `<!--` | accepted |
  | ends one byte into `<!--` | refused |
  | starts at the byte after `-->` | accepted |
  | starts one byte before `-->` | refused |
  | the live E7-002/C1a span starting at `untrusted_content=1 -->Tomas lights` | refused |
  | a relocation whose unique occurrence includes marker bytes | `None` |
  | a span covering the end of Q1's region and the start of Q2's | refused |

  The rule applies on both the `verify_span`-acceptance path and the relocation path. Rung 0.
- **TC-INTEG-23** (FR-INTEG-13, CT-INTEG-19; RSV-02, OQ-2) — *cross-region relocation
  (adversarial).* A judge scoring Q2 quotes a phrase that occurs exactly once in the document,
  inside **Q3's** answer region.
  - **(r2, D7, ADR-63)** `relocate_span(doc, span, region=q2_region)` returns `None` and the span
    is refused; the verdict is stored uncited. The same call with `region=None` returns the Q3
    span (whole-document scope for callers without a region, CT-INTEG-19 as amended).
  - The judge worker and the extractor pass the unit's region: a spy on `relocate_span` sees
    `region is not None` on every call from either.
  - Mutation: the region argument dropped in the judge worker → the Q3 quote is credited; the
    case goes red.

  OQ-2 is resolved by D7, pending the user's confirmation; the case is written ahead in T1, keyed
  on `aeh.integ:relocate_span`.

  Rung 1.

### 3.3 Extraction spans (M-EXTRACT) — E1

- **TC-EXTRACT-19** (FR-EXTRACT-14, CT-EXTRACT-18) — *spans on answer text.* Replay extraction
  on ENG7 E7-001…004 and PS9 S9-001…006. For every extracted span:
  - `verify_span` is true;
  - its bytes contain no `<!--` and no `-->`;
  - `region.answer_start ≤ start` and `end ≤ region.answer_end`, where the answer text runs
    from just after the opening marker's `-->` to just before the closing marker.

  Rung 3.
- **TC-EXTRACT-20** (FR-EXTRACT-14; pair M-EXTRACT→CT-INTEG-19) — *offset sources.*
  - **Model-offset path:** a recorded extraction reply with offsets 5 bytes early (inside the
    opening marker) and correct text → the span is relocated onto the answer text. With the
    text occurring twice → refused, never stored inside the marker.
  - **Rendered-view path:** property — for every span mapped from a rendered view,
    `canonical[start:end] == text.encode()`.
  - Which path is live is fixed by S2 (design Q2). The case covers both, and the arm for the
    absent path is deleted only by S2's PR, with a line in §7a.

  Rung 1.

### 3.4 Default scoring model (M-PKG) — E1

- **TC-PKG-39** (FR-PKG-29, CT-PKG-24) — *the default decision table.* Publish criteria with
  no `scoring`:

  | Criterion | Expected model | Default flag |
  |---|---|---|
  | aspect of an `evidence_sum` composite | `atomic` | true |
  | exactly two bands | `atomic` | true |
  | three bands | `holistic` | true |
  | four bands | `holistic` | true |
  | `general` | `holistic` | true |
  | two bands, declared `holistic` | `holistic` | false |
  | four bands, declared `atomic` | `atomic` | false |

  **Oracle:** the published spec and the recorded default flag (FR-SETUP-14). Rung 1.
- **TC-PKG-40** (CT-PKG-24; RSV-04; pair M-AGG/M-ORCH/M-STATS→CT-PKG-24) — *both build paths
  agree.* Build ENG7 through `pipeline/packages.py` (CLI) and through `author/spec.py` (console
  authoring, F-AUTHOR recordings).
  - Expected: identical `scoring_model` per criterion — C1a/C1b `atomic`, C2/C3 `holistic`.
  - `aggregate` then reads `atomic` for C1a (atomic threshold 0.80 applies).
  - The orchestrator's base depth for C1a is 1.

  **Mutation:** restore `or "holistic"` at `pipeline/packages.py:442` → the CLI arm goes red.
  Rung 3.
- **TC-PKG-41** (migrations P1, P2 for FR-SETUP-20 and FR-STATS-33; RSV-18) — *Tier P upgrades.* Open a durable store at the
  previous pin and upgrade. Expected:
  - `calibration_example_mark` exists with its primary key, and a duplicate
    `(version, document, criterion)` insert is refused;
  - `package_validation.absence_reason` is NULL on old rows, and `'other'` is refused by the
    CHECK;
  - `unmarked_count` defaults to 0;
  - the durable pin in `COMPLETE_SCHEMA_VERSIONS` is bumped, so its gate test is green.

  Rung 3.

### 3.5 Aggregation and its knobs (M-AGG, M-CONF) — E1

- **TC-AGG-32** (FR-AGG-22, CT-AGG-14) — *holistic harder, not never.* Defaults: atomic 0.80,
  holistic threshold 0.90, holistic multiplier 0.95.

  | # | Cell | Expected routing |
  |---|---|---|
  | (a) | holistic, 3 judges unanimous, all cited, no cap | `auto` |
  | (b) | holistic, 2 of 3 agree | not `auto` |
  | (c) | holistic, unanimous, one adverse cap fires | not `auto` |
  | (d) | holistic, unanimous, uncited | not `auto` |
  | (e) | holistic, confidence 0.8999 / 0.9000 | the existing CT-AGG-14 comparison rule, both sides asserted |
  | (f) | atomic, unchanged rows from the existing reachability table | as before |

  **Oracle:** routing and confidence. Rung 0.
- **TC-AGG-33** (FR-AGG-21, CT-AGG-14, CT-AGG-01; RSV-05) — *frozen per run.*
  1. Start a fixture run with `HARNESS_AGG_HOLISTIC_MULTIPLIER=0.85`.
  2. Pause after half the cells and set the variable to `0.95`.
  3. Resume.

  Expected:
  - every holistic cell's confidence uses 0.85;
  - the run row's frozen `run_config` records all four `agg_*` values;
  - a separate unit arm: with the env var changed **during** a direct `aggregate(...)` call,
    the result is unchanged (it reads only its `config` argument).

  Rung 3.
- **TC-AGG-34** (FR-AGG-23, CT-AGG-25; pair M-AGG→CT-JUDGE-32) — *the stage report.* On the
  F-DEV replay with one relocated citation seeded:
  - the aggregate stage reports confidence min, median and max, per-cap fire counts, counts by
    routing, the uncited count, and `reanchored = 1`;
  - `run_metrics` holds the same figures as `agg.<name>` rows;
  - a relocated span counts as cited, not uncited;
  - an empty run (0 cells) reports counts of 0 and min/median/max as absent with a reason,
    never 0.0.

  Rung 3.
- **TC-AGG-35** (CT-AGG-14 amended, CT-PKG-24; pairs M-STATS/M-REVIEW/M-ORCH→M-AGG) — *routing
  volume moves where intended.* Run the F-DEV replay under the old defaults (frozen 0.85, and
  everything holistic) and under the new ones. **Oracle: differential.**
  - The only cells whose routing changes are the atomic-by-default and unanimous-holistic ones.
  - The review queue equals the cells with `routing ≠ auto` in both runs.
  - M-STATS low-confidence counts follow the routing.
  - Escalation enqueues use the frozen thresholds.

  Rung 3.
- **TC-CONF-45** (FR-CONF-38, CT-CONF-26) — *precedence and domain* for each of the four keys:
  - env `0.7` with file `0.9` → 0.7, "environment";
  - file only → 0.9, "config file";
  - neither → the default, "default";
  - `1.0` accepted, `0` refused, `1.0001` refused, `-0.1` refused, `"abc"` refused — each
    refusal names the key and its domain "(0, 1]";
  - Settings lists each value with its source.

  Rung 0/3.
- **TC-CONF-46** (CT-CONF-26; pair M-CONSOLE→M-CONF) — *both run paths freeze the same values.*
  One config file with `agg_holistic_multiplier = 0.9`, and no env. Start runs via `aeh run` and
  via the console's start-run. Expected: both run rows record 0.9. Rung 3.
- **TC-CONF-47** (FR-CONF-39) — *shipped profiles.* Parse `live-test.panel.toml`. Expected:
  - three judges from three distinct families;
  - three escalation judges;
  - `orch_random_arm_rate == 0.07`, with the ~40-cell comment above it;
  - `live-test.dev-ci.toml`'s header contains "smoke" and "cannot show agreement";
  - `docs/live-tests/README.md` and the deployment tutorial name both files.

  Rung 0.

### 3.6 Labels, origin and actor (M-REVIEW) — E1

- **TC-REVIEW-100** (FR-REVIEW-25, CT-REVIEW-26; RSV-06) — *label identity, through the
  console API.* `serve_console()` on the console world.
  1. Run, then `blind-sample draft` ×3 and `blind-sample finish`.
  2. Then one accept, one edit and one override through their console actions.

  For every label row:
  - `run_id` is the run's id, and **differs from the cohort id**;
  - `student_ref` is the roster ref, and **differs from the submission id**;
  - `cohort_id`, `score_id`, `package_version_id`, `backend_profile` and `panel_config` are
    non-null and equal the run's frozen values;
  - `origin` ∈ {base, escalation, random_arm};
  - `agreement()` over the blind labels returns a figure the console's scope rule accepts.

  **Mutation:** restore `console/effects.py:412-445`'s cohort-as-run and submission-as-student
  values → red. Rung 3.
- **TC-REVIEW-101** (FR-REVIEW-25) — *origin derivation.* Three cells, whose work units are:
  base only; base + escalation; base + random arm. Expected origin: `base`, `escalation`,
  `random_arm`.
  - A cell with no derivable provenance is refused, naming the cell. No label is written, and
    no `"escalation"` default exists (code census at `review/blind.py`).

  Rung 1.
- **TC-REVIEW-102** (FR-REVIEW-29) — *routing at draw time.* A cell is `queued` at draw; an
  accept makes it `reviewed` before Finish. Expected:
  - the blind label's `routing` is `queued`;
  - the accept's operational label carries `reviewed`;
  - no review action rewrites a stored label's `routing`.

  Rung 3.
- **TC-REVIEW-106** (FR-REVIEW-27, CT-REVIEW-09 amended; RSV-10) — *what a seat carries.*
  - **Exact-key allowlist:** the seat object's key set equals
    `{seat_id, student_name, question, criterion_id, answer_text, page_refs, bands, draft_band}`.
  - `answer_text` equals the canonical region's text.
  - `bands` are `[{name, descriptor}]` in the package's order.
  - Query trace (SQLite trace callback) during `blind_sample` and seat reads: the tables
    touched are a subset of {submission, criterion, the band set, the canonical artifact,
    blind_draft}, never `criterion_score`, `verdict` or `extraction`.

  **Mutation:** add `system_band` or `extracted_spans` to the seat → red. Rung 3.
- **TC-REVIEW-107** (FR-REVIEW-28) — *actor.* A label written by the console's blind finish has
  actor `teacher`. A label written by the CLI or live-check path has actor `operator`. Rung 3.

### 3.7 Drafts, the draw state and the window (M-REVIEW) — E1

- **TC-REVIEW-103** (FR-REVIEW-26, CT-REVIEW-27) — *drafts until Finish.* 15 seats.
  1. Draft seat 1 three times (L1 → L2 → L3).
  2. Restart the console process and read: the draft is L3.
  3. Draft 12 seats in all and Finish.

  Expected:
  - 12 blind labels;
  - `unmarked_count = 3` on the record;
  - a `blind-sample draft` after Finish is refused;
  - a draw route after Finish is refused;
  - a second Finish writes no label.

  Boundary: Finish with **0** marked → 0 labels, `absence_reason = 'none_marked'`. Rung 3.
- **TC-REVIEW-104** (FR-REVIEW-30, CT-REVIEW-27; RSV-08) — *the draw state machine.* Legal
  transitions:
  - not_drawn → open (draw);
  - open → finished;
  - open → skipped;
  - open → closed_by_window;
  - not_drawn → skipped (the existing skip).

  Illegal transitions, each refused with the state unchanged:
  - finished → open;
  - skipped → open (unchanged);
  - finished → skipped;
  - closed_by_window → finished.

  **Non-transitions:**
  - `finalize_batch(run_id)` while open leaves `open`;
  - the console's "Approve all grades" while open leaves `open`;
  - run completion leaves `open`.

  **Oracle:** `draw_state(run_id)` after each step. Rung 3.
- **TC-REVIEW-105** (FR-REVIEW-30; RSV-23, OQ-3) — *window lapse, injected clock.* A review
  window of 24 h; 5 seats drafted; the clock advanced to +24 h 1 s.
  - **Assumption (OQ-3):** the lapse is noticed lazily at the next read or action on the run,
    as grade settlement is (`grade/service.py:271-308`).
  - The next validity read finds `closed_by_window`, 5 blind labels written,
    `unmarked_count = n − 5`, and `promote` called exactly once.
  - At +23 h 59 m: still `open`.

  Rung 3.
- **TC-REVIEW-108** (migration R1; RSV-17/18) — *`blind_draft` in the cohort chain.*
  - Upgrade from the previous cohort pin; `blind_draft` exists with its primary key.
  - The cohort pin is bumped, and the F-SCHEMA golden is regenerated and diffed.
  - `blind_draft` is in `store/purge.py`'s purge lists, the ingest owned-table lists, and the
    SEC-15 census (the cohort-migration checklist).
  - Purging a class removes its drafts.

  Rung 3.

### 3.8 Arms and small n (M-STATS) — E1

- **TC-STATS-39** (FR-STATS-30, CT-STATS-27; RSV-13; pair M-STATS→CT-REVIEW-26) — *arms.*
  Using the validity seed:
  - the escalated arm = labels with routing in {queued, reviewed, provisional};
  - auto = {auto};
  - `triage` is in neither;
  - with both arms admissible, `routing_policy_validity` is `discriminating` or `failing`,
    never `no_data`;
  - the random-arm estimate counts only `origin = 'random_arm'`.

  **Mutation:** restore `ROUTING_POLICY_ARM_SOURCES` to `reviewed`/`auto` → `no_data` → red.
  Rung 1.
- **TC-STATS-40** (FR-STATS-31) — *small-n reasons.*
  - n = 0 → `no_blind_labels`;
  - n = 1 → `too_few_labels`, n = 1;
  - n = 2 → as today;
  - n = 29 → `too_few` for the headline;
  - n = 30 → not `too_few` (`STATS_MIN_N_FOR_HEADLINE`).

  Rung 0.

### 3.9 Promotion and its owner (M-PIPE, M-STATS) — E1

- **TC-PIPE-40** (FR-PIPE-21, CT-PIPE-16; RSV-07) — *promotion fires once, on draw close
  only.* Spy on `ValidationStats.promote`.

  | Trigger | promote calls |
  |---|---|
  | run completion (finalization at `console/driver.py:212`) | 0 |
  | `finalize_batch` while open | 0 |
  | "Approve all grades" while open | 0 |
  | Finish | 1 |
  | Skip | 1 |
  | window lapse (TC-REVIEW-105's clock) | 1 |
  | a second Finish or Skip after close | 0 more |
  | a run whose draw never closes | 0, and no `package_validation` row |

  **Mutation:** call `promote_administration` from finalization → the first row goes red, and
  TC-E2E-16's labels-claimed count is 0. Rung 3.
- **TC-PIPE-41** (FR-PIPE-20, CT-PIPE-15) — *the validity stage in the trace.*
  - Before any draw: `not_offered_yet`.
  - Drawn: `in_progress`.
  - After Finish: labels claimed (= marked count), figures computed (per criterion), and
    absent figures with reasons from {skipped, none_marked, too_few_labels, insufficient_data}.
  - After Skip: reason `skipped`.
  - The stage follows finalization in trace order.

  Rung 3.
- **TC-PIPE-42** (ADR-57, CT-CALIB-01, CT-PIPE-01 amended) — *dependency census.* Import graph:
  - `aeh.review` imports nothing from `aeh.stats`;
  - `aeh.pipeline` imports nothing from `aeh.calib`;
  - `aeh.calib` → `aeh.pipeline` is allowed;
  - `aeh.console` calls no agreement function, which a spy confirms during TC-E2E-16;
  - the existing (cross-cutting) TC-REQ-90's `COMPOSITION_SURFACE` lists `promote_administration` (memory: integration-tier
    guards).

  Rung 0.
- **TC-PIPE-43** (CT-PIPE-01; pair M-CALIB→M-PIPE) — *examples graded by the same driver.*
  M-CALIB grades 4 ENG7 examples through `run_to_completion`. Expected: the result carries the
  same stage set as a class run, and the cohort row's `purpose = 'calibration'`. Rung 3.
- **TC-STATS-41** (FR-STATS-32, CT-STATS-29; RSV-11) — *what promotion computes, against hand
  references.* Promote the validity seed. Expected:
  - atomic line κ = 0.5 (worked in the docstring);
  - holistic line κ and QWK equal their docstring literals, within `abs=1e-9`;
  - no QWK on the two-band line;
  - atomic and holistic stored separately;
  - the deterministic line absent;
  - `agreement_kappa IS NULL` (multi-criterion);
  - the weakest criterion equals the lower κ;
  - surface-proxy flags present;
  - per-engine agreement and gate bins `insufficient_data` (12 < 60; bins < 20);
  - non-inferiority `insufficient_data`.

  Rung 3.
- **TC-STATS-42** (FR-STATS-33, CT-STATS-28) — *one record per administration.*
  - `promote` twice → one `package_validation` row, each label claimed once.
  - Skip → `blind_count = 0`, `absence_reason = 'skipped'`.
  - Finish with none marked → `'none_marked'`.
  - Finish with 3 of 15 unmarked → `unmarked_count = 3`.
  - The in-memory path (`_record_in_memory`) gives the same results as the durable one.

  Rung 3.
- **TC-STATS-43** (FR-STATS-34; pair M-ORCH) — *the baseline is written and used.*
  - After promotion, `validation_record` holds `expected_mean`, `expected_sd` and
    `expected_histogram` per criterion, equal to the final scores' statistics (hand-computed).
  - A second administration of the same version, with a cell 3 sd from the mean, gets
    `should_escalate`'s anomaly reason. Without the baseline (first administration) it does
    not.

  Rung 3.
- **TC-STATS-44** (FR-STATS-35) — *the package record.* Record seed:
  - total 32 → per-criterion agreement with n;
  - the 29 variant → `too_few`, n = 29;
  - each administration listed with date, class, backend, panel build, and `blind_count` or
    `absence_reason`;
  - a new package version → an empty record.

  Rung 3.
- **TC-STATS-46** (CT-STATS-29) — *non-promise: no consumer reads `agreement_kappa` as the
  figure.*
  - AST census over `aeh.console`, `aeh.pkg` and `ui/src`: no read of `agreement_kappa` for
    display.
  - The validity read on the multi-criterion seed shows per-criterion figures.

  **Mutation:** make the validity read use `agreement_kappa` → "no figure" → red. Rung 0 + 3.
- **TC-STATS-47** (NFR-STATS-07) — *reads never recompute.* A package with 1,000 labels across
  10 administrations, promoted. Run the validity read and the package record ×20 each.
  Expected:
  - p95 ≤ 500 ms on the dev box (reported as such);
  - the spy on the κ/QWK/agreement functions records **0** calls during reads.

  Rung 3, marker `slow`. No `perf` marker is registered (`--strict-markers`), and the fast tier
  must not gate on a wall-clock threshold.

### 3.10 Purge and the migrations (M-STORE) — E1

- **TC-STORE-31** (FR-STORE-22, CT-STORE-20; RSV-17) — *purge a graded class.*
  - Promoted (Finish) → `purge_cohort` succeeds, and drafts, labels and the cohort file are
    gone.
  - Skipped → succeeds.
  - Draw open → refused with exactly *"Finish or skip the blind sample for <class name>, then
    delete the class."* (the class name, not its id).
  - TC-EXTRACT-14's `WRITTEN_AHEAD_BLOCKERS` entry is re-keyed from
    `aeh.stats:promote_cohort` to `aeh.pipeline:promote_administration`. TC-EXTRACT-14 then goes
    green, and its marker is removed.

  Rung 3.
- **TC-STORE-32** (migration S1 for FR-CALIB-17; RSV-18) — *`cohort.purpose`.*
  - Upgrade from the previous cohort pin: existing rows read `'class'`, and `'other'` is
    refused.
  - In a fresh process that imports the eleven contributors **but not `aeh.calib`**, a
    newly created cohort file has the column.
  - The cohort pin is bumped, F-SCHEMA is regenerated, and the checklist items are done (purge
    lists, owned-table lists, SEC-15).

  Rung 3.
- **TC-STORE-33** (migration J1 for FR-JUDGE-40) — *`verdict.reanchored`.*
  - Upgrade: old verdicts read 0, and `2` is refused by the CHECK.
  - It shares the cohort pin bump with R1/S1. One bump per landing PR; the gate test is
    re-pinned in each.

  Rung 3.

### 3.11 Console reads and actions (M-CONSOLE) — E1 rung 3

- **TC-CONSOLE-104** (FR-CONSOLE-80, CT-CONSOLE-55; pair M-CONSOLE→CT-STATS-27/28/29) — *the
  validity read.* `GET /api/v1/results/validity?run_id=…`.

  `state` across the lifecycle: `not_offered_yet`, then `in_progress`, then `recorded` (Finish),
  or `skipped` (on a second run).

  On `recorded`, per judged criterion:
  - `label`, `scoring_model`, `matched`, `n`, `kappa`, and `qwk` only for a ≥3-band ordinal
    line;
  - `min_n_for_headline = 30`;
  - `too_few` true at n = 29 and false at 30, using the record seed;
  - the deterministic criterion is absent;
  - no figure pools atomic and holistic.

  `disagreements`:
  - entries name the student by full name (not ref);
  - `direction` is `less_credit` when the system's band is lower than the teacher's.

  `prior_record` is a separate key, and its values never appear under the current criteria.
  Rung 3.
- **TC-CONSOLE-105** (FR-CONSOLE-81) — *skip.* `blind-sample skip` returns exactly the delta's
  sentence. Then:
  - `promote` has been called once;
  - a draw is refused;
  - after the configured number of consecutive skipped runs, `BLIND_SAMPLE_SKIPPED_ALERT` is
    raised, one run before it is not.

  Rung 3.
- **TC-CONSOLE-106** (FR-CONSOLE-82; RSV, SV-19) — *blind first.*
  - The run-start outcome contains the delta's sentence, with n = the draw size and m =
    `reserved_for_blind_minutes`.
  - The completion outcome's `next[0]` is the blind sample and `next[1]` is the results.
  - With the draw open, the export succeeds and grades read final (R60).

  Rung 3.
- **TC-CONSOLE-107** (FR-CONSOLE-83; pair M-CONSOLE→CT-REVIEW-09) — *the blind-seats read and
  actions.*
  - `GET /api/v1/blind-seats` keys per seat equal TC-REVIEW-106's allowlist (as
    `answer_text`, `page_refs`, `bands`, `draft_band`), plus `progress: {marked, total}`.
  - `blind-sample draft` updates `progress.marked`; `blind-sample finish` closes the draw.
  - The old per-choice submit (`blind-sample submission`) is gone: the action is unknown and
    refused.

  Rung 3.
- **TC-CONSOLE-108** (CT-CONSOLE-56, FR-CONSOLE-89; RSV-09, OQ-1) — *nothing a drawn line
  says, on any teacher-facing read.* With the draw open, **walk every GET in the console's
  route table**, not only Results and student detail. That includes:
  - results-by-question;
  - the review queue;
  - the AI-calls read ("How was this graded?");
  - logs;
  - the legacy rollup;
  - the student list.

  For each drawn (submission, criterion), no response contains:
  - the drawn band's name in that line's context;
  - its reason text, cited quotes or feedback text;
  - any journal record for that cell.

  Exports are excluded by design (FR-CONSOLE-89).

  **Inference arm (stricter oracle, OQ-1).** For a question whose only line is drawn (ENG7
  Q2/Q3), the per-question points are hidden too. The student total stays, as FR-CONSOLE-89
  requires. Total − visible lines then reveals one hidden line's points; this is logged as
  OQ-1 and stated in §7. **Mutation:** re-add drawn cells to the AI-calls read → red.
  **Mutation:** show per-question points for a fully drawn question → the inference arm red.
  Rung 3.
- **TC-CONSOLE-109** (FR-CONSOLE-85; RSV-20) — *no fabricated figure.*
  - `STANDING_AGREEMENT_FIGURE` is absent from `src/` (AST).
  - No served response or rendered legacy page contains `0.63` or `"n": 15` as a figure.
  - The legacy rollup with no record shows the absence sentence.

  Rung 0 + 3.
- **TC-CONSOLE-110** (FR-CONSOLE-84) — *the package record read.* On the record seed, the
  labels are FR-CONSOLE-74 version labels and class names, and the response passes the
  teacher-text census (no ids). Rung 3.
- **TC-CONSOLE-111** (FR-CONSOLE-86, CT-CONSOLE-17) — *touchpoint census.*
  - "Mark 10 to 15 calibration papers" and "Answer ambiguity-elicitation questions" report
    implemented.
  - `MVP_ABSENT_TOUCHPOINT` is absent.
  - The legacy upload page's copy makes no claim the SPA lacks.

  **Mutation:** unregister `GET /api/v1/calibration/differences` → the census reports "not
  implemented" → red. Rung 3.
- **TC-CONSOLE-112** (FR-CONSOLE-87, CT-CALIB-03; RSV-16) — *the examples reads and actions.*
  - Each action and read works end to end on 4 ENG7 examples.
  - **No-rate census:** no key in any response matches
    `rate|percent|agreement|kappa|matched|accuracy|share`, and no string value contains `%`.
  - `examples skip` at each step leaves R₀ delivered.

  Rung 3.
- **TC-CONSOLE-113** (FR-CONSOLE-88) — *System status, the graders.*
  - Per-engine agreement is `insufficient_data` at 59 per partition and present at 60.
  - Gate bins are `insufficient_data` at 19 and present at 20.
  - Non-inferiority status is shown.
  - Jev-final on/off follows `HARNESS_JEV_FINAL_ON_ACCEPT`.
  - The latest FR-CALIB-19 consistency report is present.

  Rung 3.
- **TC-CONSOLE-114** (FR-CONSOLE-89 outcome; SV-15) — *honest outcome.* Finish with 12 marked:
  the outcome's `rows_written == 12`, which equals the label rows counted in the store. Rung 3.
- **TC-CONSOLE-115** (FR-CONSOLE-90, CT-CONSOLE-57, FR-CALIB-18; RSV-15; pairs
  M-CALIB/M-UI→CT-CONSOLE-57) — *dual-score owner.* A package with R₁ pending.
  - Console start-run: an R₁ pass is planned beside the run, and the run-start outcome contains
    *"Your clarified rubric is being checked on this class; this class is graded with your
    original rubric."*
  - Every delivered grade and every export row cites R₀.
  - **Gates pass:** the package's delivered version becomes R₁; the **same** class's grades are
    unchanged (byte-compare the export before and after); the next class runs under R₁.
  - **Non-inferiority fails:** R₁ is set aside with a reason, and the next class runs R₀.
  - **Back-translation fails:** as above.
  - Headless `aeh run`: R₀ only, R₁ still pending, no R₁ pass.

  Rung 3.
- **TC-CONSOLE-116** (FR-CONSOLE-89) — *held-back reads.*
  - While open, results and student detail carry `hidden_until_blind = true` on each drawn
    line, the totals include the drawn points, and the export carries the drawn bands.
  - After Finish or Skip, every line is visible.

  Rung 3.

### 3.12 Marked examples and calibration (M-SETUP, M-CALIB) — E1

- **TC-SETUP-26** (FR-SETUP-20, amends FR-SETUP-15; FR-SETUP-14) — *accepting examples.*
  - 1 PDF and 25 PDFs are accepted; 26 are refused, naming the limit.
  - A band is required for every **judged** criterion; deterministic ones are not asked.
  - Stored in `calibration_example_mark` with the version and time.
  - Skipping records the default taken and never blocks approval.

  Rung 3.
- **TC-SETUP-27** (FR-SETUP-21; OQ-4) — *clean copies only.*
  - An example whose page 2 carries marking annotations is refused with exactly *"Page 2 of
    <file> has marks on it. Please upload an unmarked copy, and enter your marks in the
    form."*
  - The clean twin is accepted.
  - Written in T10, after S15 answers OQ-4. The fixture's form follows the detection mechanism
    chosen; an open question cannot resolve as a written-ahead blocker.

  Rung 3.
- **TC-SETUP-28** (CT-SETUP-11 amended; pairs M-SETUP→M-PKG, M-CALIB) — *examples are stored
  with bands and graded.* After upload and marking, M-PKG holds the bands, and `examples grade`
  produces system bands for the same documents. The old "not used" behaviour is gone. Rung 3.
- **TC-CALIB-21** (FR-CALIB-17; R31) — *graded under R₀ in a calibration cohort.*
  - The cohort row reads `purpose = 'calibration'`, the version graded is R₀, and the cost
    counts against the run ceiling.
  - On a remote provider with consent `real`: refused before any call, with an egress log of 0.

  Rung 3.
- **TC-CALIB-22** (CT-CALIB-18; RSV-14; pairs M-STATS/M-CONSOLE/M-REVIEW→CT-CALIB-18) —
  *examples reach no sink.* Grade 4 examples, then a class run, Finish and promote. Scan for any
  example document id, its system scores, or a teacher example band:
  - class lists, results and student reads;
  - exports;
  - the review queue;
  - the label table;
  - `package_validation` and `validation_record`;
  - the package record read.

  Expected: absent everywhere. A query trace confirms that `aeh.stats` touched no calibration
  cohort file. Rung 3.
- **TC-CALIB-23** (FR-CALIB-16, CT-CALIB-15 amended, FR-CALIB-13, CT-CALIB-10) — *the
  composition.* 4 examples with 3 disagreements. Expected:
  - `discover` → `triage` → `elicit` runs;
  - questions ≤ `CALIB_MAX_QUESTIONS`. Boundary: with max + 2 disagreements, exactly max
    questions are asked;
  - `examples answer` → `apply_answers` under the §6.2 lock → R₁ pending;
  - skip at discovery, at triage or at questions → R₀, with the ambiguous criteria marked
    lower-confidence;
  - for a package published in advance, the default is R₀ and the outcome says clarifications
    apply to the next class.

  Rung 3.
- **TC-CALIB-24** (FR-CALIB-18, CT-CALIB-02, CT-CALIB-13) — *the gates.*
  - Back-translation runs at R₁ creation.
  - Assumption threshold 0.10: 10 % of marks moving passes, 11 % fails.
  - No path ships R₁ with a warning: a decision table over {BT pass/fail} × {NI pass/fail}
    gives R₁ only on pass/pass.

  Rung 1.
- **TC-CALIB-25** (FR-CALIB-19) — *the reference set.*
  - Each FR-STATS-19 trigger (panel, model build, quantization, prompt template) causes a
    re-grade, and the report gives per-criterion moved counts.
  - It is labelled a consistency check, with no "accuracy" in its text.
  - With no trigger, there is no re-grade.

  Rung 3.
- **TC-CALIB-26** (NFR-CALIB-05) — *cost.*
  - On TC-E2E-21's recordings, grading the 4 ENG7 sheets as examples costs no more than the
    recorded cost of the 4-student class run (same size, as NFR-CALIB-05 states it).
  - The cost counts against the ceiling, and the setup read carries it.
  - The 15-paper figure in the NFR is checked by scaling; no 15-sheet corpus exists.

  Rung 3.

### 3.13 Conformance, schedule and help — E1

- **TC-CONFORM-19** (FR-CONFORM-19, CT-CONFORM-18) — *chance-corrected conformance.*
  - The decision and live-acceptance reports carry κ and ordinal α beside exact and adjacent
    agreement, equal to hand-computed literals on a 10-pair fixture.
  - The sentence "agreement between graders is consistency, not agreement with teachers" is
    present.

  Rung 1.
- **TC-CONFORM-20** (FR-CONFORM-20) — *the live check tool on the recorded twin.* Run
  `tools/live_validity_check.py --profile smoke` with a fixture-provider override. The output
  contains each listed section:
  - cells per sheet, refusal rate, cited share, confidence distribution;
  - labels, the record, the routing verdict and the purge outcome;
  - the "intended bands" disclaimer.

  A `real` cohort is refused. Rung 3.
- **TC-STATS-45** (FR-STATS-36) — *MVVP schedule.*
  - Package approval triggers `run_mvvp` once (spy).
  - Each FR-STATS-19 trigger, including a decision-engine swap, triggers it.
  - Over the cost ceiling → refused and recorded.
  - The compression check and surface proxies run inside `promote` (spy).
  - Results appear on System status.

  Rung 3.
- **TC-HELP-08** (FR-HELP-08) — *help that matches the screens.*
  - `teacher-guide-how-grading-works.md` no longer promises a figure on a screen that doesn't
    show one (:203) and has no B1–B5 warning (:260).
  - The help census: every claim in the blind-sample, Results and examples help names a route
    that exists.
  - The five explanations are present (blind, too few, beyond chance, skipping cost, why no
    percentage).

  Rung 0.

### 3.14 SPA screens (M-UI) — E6 browser

- **TC-UI-35** (FR-UI-37) — package review shows *"Marked as a simple check (chosen
  automatically)"* for C1a and *"Marked as an overall judgement (chosen automatically)"* for
  C2. A declared model shows no "(chosen automatically)".
- **TC-UI-36** (FR-UI-38, CT-CONSOLE-55; RSV-21) — *the agreement block.* After Finish on the
  validity seed, the block headed "How closely the marking matched yours" is inside 1280×720
  and shows:
  - the matched sentence with numbers;
  - per-question lines with "agreement beyond chance";
  - "Too few answers to rely on yet (12 of the 30 needed).";
  - the differences sentence with student names, and **Review these**.

  Page census: no "accuracy", no `%`. The skipped and not-offered states show their sentence or
  link. The prior record sits on a separate labelled line.
- **TC-UI-37** (FR-UI-39, amends FR-UI-33) — on completion, the banner text with n and m and
  the two buttons is inside the viewport. "Approve all grades" while the draw is open shows
  the added sentence.
- **TC-UI-38** (FR-UI-40) — *the blind screen.* Per seat:
  - name, question, and answer text;
  - **View the page** opens the scan;
  - levels with descriptors.

  Behaviour:
  - choosing a level shows "1 of 15 marked" and survives a reload;
  - Finish is disabled at 0 and enabled at 1;
  - with 3 unmarked, the confirmation text is exact;
  - **DOM census: no anchor to a student page.**
- **TC-UI-39** (FR-UI-41) — *the comparison.* Differences first, each with "You: …" / "The
  system: …" and more/less credit, then **See the results**.
- **TC-UI-40** (FR-UI-42) — a drawn line reads "Hidden until you mark your sample or skip it",
  with the link, on Results and the student page. The shown total includes it.
- **TC-UI-41** (FR-UI-43) — the test's page shows "12 of 30 blind answers collected; too few
  to rely on yet". On the 32-label seed it shows per-question agreement with n and each class
  with its date.
- **TC-UI-42** (FR-UI-44, FR-UI-29) — *the examples step.*
  - Heading and sentence; the format line *"Unmarked PDF copies, one per student, 10 to 15
    recommended"*.
  - The marking form uses the seat component (the same `data-component` as TC-UI-38).
  - **Check my examples** shows the elapsed clock.
  - **Skip this step** is present on every sub-step.
- **TC-UI-43** (FR-UI-45, CT-CALIB-03) — *the differences screen.*
  - Three cause groups with their exact sentences.
  - "Question 1 of 3", with options and two examples each.
  - The fixed "a percentage would not tell you" sentence.
  - Census: no `%`, and no "rate".
- **TC-UI-44** (FR-UI-46) — the Jev block reads "Evidence so far: 12 of 60 blind answers
  needed." On a seed with failing non-inferiority, the warning names it.
- **TC-UI-45** (CT-CONSOLE-56; RSV-09) — *blindness on screen.* With the draw open, visit every
  route in the SPA route table, including Logs → AI calls → "How was this graded?" for a drawn
  cell. No drawn line's band name, reason or quote appears in visible text.

### 3.15 Acceptance journeys

- **TC-E2E-16** (named journey 2: *the validity journey*; FR-REVIEW-25/26/30, FR-PIPE-20/21,
  FR-STATS-32/33, FR-CONSOLE-80/83/89, CT-REVIEW-26/27, CT-PIPE-16) — rung 3 through
  `serve_console()`, `RecordedFixtureProvider`, and the ENG7 world on the panel profile.
  1. Start the run; the outcome states the sample.
  2. Complete; `next[0]` is the blind sample.
  3. While open, Results hides the drawn lines.
  4. `GET /api/v1/blind-seats`, then draft every seat from the samples' intended bands
     (changing one draft once), then Finish.
  5. The store holds one `package_validation` row, labels with real identity, and claimed =
     marked.
  6. The validity read is `recorded`, with per-criterion κ, n, `too_few = true`, and
     disagreements.
  7. Results shows every line.
  8. The trace's `validity` stage matches.

  Replays TC-E2E-21's captured recordings.

  **Mutations, each must turn it red:**
  - the effect's `run_id`/`student_ref` reverted;
  - `promote_administration` called from finalization, giving claimed = 0.

  The reply-shape revert is deliberately **not** a mutation here. It changes the prompt bytes,
  so the replay would fail on a fixture-key miss, which any harmless wording change also
  causes. TC-JUDGE-48 is that guard.
- **TC-E2E-17** (*the skip journey*; FR-CONSOLE-81, FR-STATS-33/35, FR-STORE-22) — continue
  TC-E2E-16's store.
  1. A second class with the same package skips.
  2. Its validity read is `skipped` with the absence sentence key.
  3. The package record lists both, with `absence_reason = 'skipped'` on the second.
  4. Purge the first class: it succeeds.
  5. Before Finish, the same purge on a fresh third class is refused with the teacher
     sentence.

  Rung 3.
- **TC-E2E-18** (live §8 acceptance; FR-CONF-39, FR-CONFORM-20, NFR-UI-05, and the whole delta;
  RSV-22) — marker `live`; skips without `OPENROUTER_API_KEY`. Panel profile, fresh data
  folder, `synthetic` consent.
  - (a) `tools/live_validity_check.py --profile panel` on ENG7 and PS9.
  - (b) The §8 console walk through the SPA: each step's expected text inside 1280×720, and the
    blind draw marked from the intended bands with the time recorded (NFR-UI-05).

  **Thresholds** (§8):

  | Measure | Target |
  |---|---|
  | refused at verification | ≤ 5 % |
  | cited share | ≥ 70 % |
  | E7-001 lines scored | 4 / 4 |
  | distinct confidence values | ≥ 3 |
  | atomic auto-accepted cells | ≥ 1 |
  | Jev-accepted cells reaching a score | all |
  | `routing_policy_validity` | a verdict, or an explicit min-n absence |

  Also asserted: run cost < 15 USD, and walk spend < 25 USD (assumptions, §2.5). Every figure is
  written to the live-readiness record; with `record=True` it writes the recordings TC-E2E-19/20
  replay. The record states that the "teacher" bands are the sample author's.
- **TC-E2E-21** (live capture; FR-JUDGE-40, FR-EXTRACT-14, FR-PKG-29, FR-AGG-22, FR-CONF-39) —
  *the headless capture run.*
  - Marker `live`; it skips without the key.
  - `aeh run` on the panel profile with `record=True`: ENG7 E7-001…004 and PS9 S9-001…006,
    `synthetic` consent, fresh data folder.
  - Asserts §8's pipeline rows (refusal rate, cited share, E7-001 4/4, distinct confidence
    values, ≥ 1 atomic auto-accept, Jev-accepted cells reaching a score), with the same
    thresholds as TC-E2E-18.
  - Writes the recordings TC-E2E-16/17 and TC-CALIB-26 replay.
  - **No ENG7 grading recordings exist today, and the journeys must not use hand-made ones**
    (the recording-honesty rule), so this case is the source.
- **TC-E2E-19** (recorded twin of TC-E2E-18 (b); FR-UI-37…43, FR-UI-45) — the same walk on
  TC-E2E-18's recordings, in E6, with zero egress. It runs on every SPA change.
- **TC-E2E-20** (*the examples journey*, recorded; FR-SETUP-20, FR-CALIB-16/17/18, FR-UI-44/45,
  FR-CONSOLE-90) — in E6:
  1. Upload the 4 ENG7 sheets as examples and mark them.
  2. **Check my examples**; the differences show no rate.
  3. Answer the questions, giving R₁ pending.
  4. Start a class run; the outcome says the class is graded with the original rubric.
  5. The export cites R₀.
  6. The gate outcome is recorded.
  7. A second class run uses R₁ only if the gates passed.

### 3.16 Help

TC-HELP-08 (§3.13).

### 3.17 Regression entries (the 2026-11-13 findings, pinned)

- **TC-REG-22** — SV-11: a live-shape judge reply with a mis-counted offset and a correct quote
  is stored cited. The verbatim live reply from Run B in `scratchpad/stat-validity-2026-11-13/`
  is copied into the test as data. (→ TC-JUDGE-48, TC-JUDGE-49)
- **TC-REG-23** — SV-11 second cause: E7-002/C1a's extracted span never starts inside the
  region comment. (→ TC-EXTRACT-19, TC-INTEG-22)
- **TC-REG-24** — SV-12: a console blind label's `run_id` is not the cohort id, and its
  `student_ref` is not a submission id. (→ TC-REVIEW-100)
- **TC-REG-25** — SV-10: no κ = 0.63 anywhere. (→ TC-CONSOLE-109)
- **TC-REG-26** — SV-19: on completion, the blind sample is offered before Results, and the
  drawn lines are hidden. (→ TC-CONSOLE-106, TC-UI-37)
- **TC-REG-27** — SV-13: a promoted class purges. (→ TC-STORE-31)

Each is a thin case asserting that the original symptom is gone. It is kept after the detailed
cases exist.

---

### 3.18 The review queue, served and shown (M-CONSOLE, M-UI) — r2, E1 rung 3 and E6

Seed: the ENG7 world on the panel profile with 12 students, so the queue holds one group (6
students sharing the same band and integrity signature on C1a) and 9 single items; one
deterministic criterion; a drawn blind seat; two random-arm cells. `REVIEW_DEFAULT_BUDGET_MINUTES`
and `reserved_for_blind_minutes` are read from the service, never hard-coded in the test.

- **TC-CONSOLE-117** (FR-CONSOLE-91, CT-CONSOLE-58; RSV-25) — *the built queue, served.*
  `GET /api/v1/review-queue?run_id=…&budget_minutes=30`.
  - **Header equality:** `budget_minutes`, `reserved_for_blind_minutes`, `flagged_total`,
    `shown_total`, `residual_provisional` each equal the same field of
    `ReviewService.build_queue(run_id, 30, record=False)` called directly on the same store.
  - **Order:** `entries[0]` is the group; its `size = 6`, three sample members, the shared
    `proposed_band`; items follow in the service's rank order (`rank_score` non-increasing).
  - **Per item:** student full name (not ref), question label, criterion label, `proposed_band`,
    `panel` as band names per judge, `why_flagged` ⊆ the four teacher phrases and non-empty,
    narrative sentence, quotes, `est_seconds`, `levels`, `revision`. Census: no key named
    `confidence` and no float in `why_flagged`.
  - **Absent:** the deterministic criterion, the drawn blind seat and the random-arm cells are in
    no entry (FR-CONSOLE-12/19).
  - **Budget bounds:** `budget_minutes=0` and `=481` → 400 with the range named; `=1` and `=480`
    accepted.
  - **A read is a read:** two consecutive GETs write no `review_queue.shown_at` row
    (`record=False`).
  - Mutation: the read sorts by submission id instead of serving the service's order → the order
    arm goes red. Rung 3.
- **TC-CONSOLE-118** (FR-CONSOLE-92; pair M-CONSOLE→CT-REVIEW-13/15) — *the group action and
  skip.* `review group action` with the group's signature and a band:
  - six labels, one per member, each `label_type` ∈ {accept, edit} by its own proposed band
    (CT-REVIEW-13), and the outcome sentence with `n = 6`;
  - with one member escalated between read and action, that member is refused by name
    (CT-REVIEW-15) and five labels are written;
  - `review action` with `decision = 'skip'`: no label, the item still `provisional_unreviewed`
    and present in the next build (FR-REVIEW-08).
  Rung 3.
- **TC-UI-46** (FR-UI-47, CT-UI-12, NFR-UI-06; RSV-26) — *the Review screen is S9.* E6, on
  TC-CONSOLE-117's seed:
  - type 30 and **Go**: the header's four sentences with the service's numbers, inside 1280×720
    together with the first group;
  - the group renders above every item: the pattern sentence, three papers side by side, the
    level choices with the current one marked, **Apply to all 6**, **Review one by one**;
    **Apply to all 6** posts one `review group action`;
  - each item, in DOM order: feedback, "What the paper shows", level choices (the package's own
    levels, the panel's choices marked), **Accept / Change / Skip**, "Flagged because: …";
  - **DOM census (CT-UI-12):** no `input[type=number]` and no `inputmode=numeric` anywhere on the
    route; every band shown is inside a control;
  - no blind seat and no "blind" item in the list; the blind sample is a link to its own screen;
  - mutation: the per-item order swapped to band first → the order arm goes red.
- **TC-UI-47** (FR-UI-48, CT-UI-12; FR-CONSOLE-15 carried to the SPA) — *feedback before the
  mark, everywhere.* For every SPA route that shows both a narrative and a band (student page,
  Review, whole-grade sample): the first narrative node precedes the first band node in DOM
  order; the L2 narrative precedes the per-line cards on the student page; the narrative text
  matches no numeral and none of M-SYNTH's `SYNTH_SCORE_CLAIM_PATTERNS`. Route-table driven,
  so a new route is censused by default.
- **TC-REG-28** (r2, SV-23) — the Review screen has a budget input and posts at least one
  `review action` or `review group action`. (→ TC-CONSOLE-117, TC-UI-46)

### 3.19 The whole-grade sample (M-CONSOLE, M-UI) — r2

- **TC-CONSOLE-119** (FR-CONSOLE-93; pair M-CONSOLE→CT-REVIEW-11) — `GET
  /api/v1/results/whole-grade-sample?run_id=…`:
  - every drawn student has **no** reviewed criterion (the auto-accepted population, asserted
    against `criterion_score.routing`), 10–15 drawn when enough exist, fewer with the sentence
    when not;
  - per student: name, total, grade letter (on the boundary seed; absent on the no-boundary
    seed), per-question points and levels, narrative; the population note verbatim;
  - `whole-grade confirm` and `whole-grade skip` each write exactly one `audit_record` and **no**
    `label` row; the completion outcome's `next` lists the whole-grade sample after the blind
    sample.
  Rung 3.
  A paper whose stored lines were all accepted but which is still missing a mark is never drawn
  (back-to-green, 2026-12-19).
- **TC-UI-48** (FR-UI-49, FR-CONSOLE-06) — the screen is reachable from the completion banner and
  from Results; it shows the drawn grades end to end, the one question, **Yes, they do**, **Open
  a student**, and **Skip** with its cost sentence in the same view (R62).

### 3.20 Ranges, the finalize sentence, the footer, the monitor, the crop — r2

Seed: a boundary table (A ≥ 80, B ≥ 70, C ≥ 60), one student whose two provisional lines span
68–74 (`boundary_at_risk = 1`), one whose provisional line spans 82–84 (not at risk), and a
no-boundary twin.

- **TC-CONSOLE-120** (FR-CONSOLE-94, CT-CONSOLE-59; RSV-27) — the results and student reads carry
  `boundary_at_risk`, `score_low`, `score_high`, `grade_low`, `grade_high` **equal to the stored
  `submission_grade` row** (never recomputed: a mutated stored row is served mutated), and
  `boundary_risk_count = 1` for the run. On the no-boundary twin the grade letters are absent and
  the points range present. Mutation: the read drops `score_low` → red.
- **TC-UI-49** (FR-UI-50, FR-UI-33 amended) — the at-risk student reads *"68–74 (C–B) until 2
  answers are checked"*; the other reads the grade; the **Approve all grades** dialog text is the
  delta's sentence with `n` and `k = 1`; the *"Could move a grade"* filter shows one student.
- **TC-UI-50** (FR-UI-51; RSV-28) — *the footer census.* For every SPA route that shows a band or
  a total (Results, student page, whole-grade sample, Review, Past tests' run view), the footer
  line is present with the test name, version label, profile and grader names from the context
  read, and it is one line below the content. Route-table driven.
- **TC-CONSOLE-121** (FR-CONSOLE-95; consumes FR-ORCH-23's progress counts) — the monitor read
  carries `stage`, `criterion_position {index, total, label}` and `judge_position {index, total}`
  for the stage in progress, equal to M-ORCH's progress counts; census: no key naming a student
  or submission (FR-CONSOLE-08).
- **TC-UI-51** (FR-UI-52) — the Monitor shows *"Marking · question Q1 line 2 of 4 · grader 1 of
  3"* and no per-student element (`data-student` absent).
- **TC-CONSOLE-122** (FR-CONSOLE-96; FR-INGEST-13) — on the PS9 world, S9-004 (doubled tick)
  carries a same-origin crop URL that resolves to the stored blob (200, `image/png`); a paper
  parked for V3 with no mark carries `crop: null` and the stated absence; the URL path is under
  the console's origin only.
- **TC-UI-52** (FR-UI-53) — Parked shows the crop image before the note field for S9-004 and no
  image element for S9-006.
- **TC-CONSOLE-124** (FR-CONSOLE-89 r2, CT-CONSOLE-56 amended; D6, ADR-62; RSV-09) — *the drawn
  students' totals are held back.* With the draw open, for every student with a drawn line:
  Results and the student read serve `hidden_until_blind = true` for total, grade and range; for
  every other student the total is present; the class-level per-criterion distribution is
  complete; the CSV and XLSX exports carry every total (R60). After Finish, every total is
  served. This closes TC-CONSOLE-108's OQ-1 arm: *total − visible lines* is no longer
  computable from any teacher-facing read. Mutation: the total served while the draw is open →
  red.

### 3.21 Bands the judge can apply, and the scoring model's source (M-AUTHOR, M-PKG, M-UI) — r2

- **TC-AUTHOR-49** (FR-AUTHOR-33, CT-AUTHOR-28; RSV-29) — on the AF-07 fixture (plain bands, no
  descriptors): the draft carries one open question per judged band with the delta's wording;
  `approve draft package` is refused naming the question and band; answering every question
  puts the sentences into `descriptor`; the deterministic `correct/incorrect` bands raise no
  question. Mutation: the approval gate skips the descriptor check → red.
- **TC-AUTHOR-50** (FR-AUTHOR-34) — a table of descriptors: *"a good answer"* → note; *"names the
  law and applies it"* → no note; *"clearly states the conclusion"* → note (whole word
  `clearly`); *"unclear"* → no note (not a whole-word match); the note is present on the review
  read and approval is **not** refused by it.
- **TC-PKG-42** (FR-PKG-30, CT-PKG-25; migration P3) — publication writes `scoring_model_source`
  `declared` for a spec with `scoring`, `default` for a line FR-PKG-29 defaulted, `teacher` with
  `scoring_model_confirmed_at` set when the approve action carries the teacher's choice; a
  published judged band with an empty descriptor is refused by M-PKG (the second half of
  CT-PKG-25, independent of the authoring gate); P3 upgrade: pre-P3 rows read `declared`; the
  Tier P pin gate and F-SCHEMA checksums are bumped.
- **TC-UI-53** (FR-UI-54; amends TC-UI-35) — beside C1a's *"(chosen automatically)"*, **Change**
  offers the two choices with their sentences; choosing the other and approving records `teacher`
  for C1a and `default` for C2 (read back through the package read); with seven defaulted lines,
  six are asked and the seventh is listed (NFR-SETUP-01's cap).

### 3.22 The offline profile (M-CONF, M-PROV, M-PIPE, M-CONFORM) — r2

- **TC-CONF-48** (FR-CONF-40, CT-CONF-27; RSV-30) — parse table over `edge-local` files: a local
  block with `served_as` → accepted; without → refused with the block name and the fix sentence;
  an OpenRouter block with `served_as` → accepted and ignored; **hash equality:** two configs
  differing only in `served_as` give equal `panel_build_ref` (CT-CONF-07); `ModelRef.served_as`
  round-trips through the frozen run config and rehydrates on resume.
- **TC-PROV-70** (FR-PROV-47, CT-PROV-33; RSV-30) — through TC-PROV-18's programmed transport:
  the request body's `model` equals `served_as` and never contains the weights path or `sha256`;
  `Completion.resolved_build` equals the pinned `build_id` while the journal row carries the
  server's reported `model`; a page image is still an `image_url` part;
  `capabilities(model_ref).max_concurrency` equals the hardware profile's ceiling (4 on
  `unified-large`, 2 on `unified-small`, 3 on `discrete-gpu`). Mutation: the wire field reverted
  to `build_id` → red.
- **TC-PIPE-44** (named journey 3: *the air-gapped journey*; FR-PIPE-22, CT-PIPE-17; RSV-31) —
  `edge-local`, `unified-large`, decision engine off, `RecordedFixtureProvider` over
  `fixtures/F-LOCAL/`, a socket guard that raises on any `connect`: `run_to_completion` on ENG7's
  four sheets reaches `complete` with four graded students, and the guard recorded zero connects.
  The guard is also installed around the console's run start and the reading job on the same
  profile. Mutation: FR-PROV-48's retention probe left on for `edge-local` → the guard fires →
  red. This is the home of the parked #392 air-gapped CLI journey; it is written in T23 after
  T22 captures F-LOCAL under the recording-honesty rule.
- **TC-E2E-22** (live, E3-dev; FR-CONFORM-21, NFR-PROV-12; RSV-30) — *the local smoke, captured.*
  `tools/live_local_check.py` on the developer box: every `served_as` probe accepted; 4 of 4
  sheets read by the local vision model; the §8 pipeline rows (refusal rate, cited share, E7-001
  4/4); the band agreement with the recorded panel run printed as consistency, never accuracy;
  wall clock ≤ 30 min recorded (NFR-PROV-12, reported not gated the first time); with
  `record=True` it writes `fixtures/F-LOCAL/`. Marker `live`, selected by `-k local`, skips
  without `LOCAL_INFERENCE_BASE_URL`. Its report states that it is a smoke of the wire path and
  not HLD §8.5's hardware gate.
- **TC-CONFORM-21** (FR-CONFORM-21, CT-CONFORM-18) — the tool's report has exactly the fields
  the FR names, carries κ and ordinal α beside exact agreement (CT-CONFORM-18) and the
  consistency sentence; a report missing the hardware-gate disclaimer fails. Runs on a stubbed
  server in E1 as the tool's unit test.
- **TC-REG-29** (r2, SV-32) — no request body built by `LocalServerProvider` contains `.gguf` or
  `sha256:`. (→ TC-PROV-70)

### 3.23 Cost and retention before dispatch (M-CONSOLE, M-PROV) — r2

- **TC-CONSOLE-123** (FR-CONSOLE-97; RSV-32) — the Papers confirmation on `dev-ci` carries an
  estimate equal to pages × the transcriber's per-page estimate from `estimate_cost`, and *"no
  cost: local models"* on `edge-local`; a reading job with `HARNESS_READ_COST_CEILING = 0.01`
  pauses after the first file with the reason on Papers and Jobs, resumes on **Resume** from the
  next unread file, and re-reads nothing; the job row records its spend.
- **TC-PROV-71** (FR-PROV-48, CT-PROV-09; RSV-33) — on `dev-ci` with a programmed transport: run
  start calls `verify_retention` once per distinct build in panel, escalation judges and decision
  engine before any scoring request; the reading job does the same for the transcriber; a build
  whose probe reports no zero-retention host refuses the start naming it, and the transport saw
  no request carrying a student field; `HARNESS_RETENTION_PRECHECK=0` → no probe, and the
  recorded tier runs unchanged; the probe's cost appears on the run.

### 3.24 Help — r2

- **TC-HELP-09** (FR-HELP-09) — the teacher guide and the in-app help name the minute budget,
  group decisions, ranges and finalizing, the whole-grade sample, the footer and local-computer
  mode with `served_as`; the help census maps every claim to an existing screen; no sentence
  promises a screen that does not exist.

### 3.25 Regression entries (r2)

TC-REG-28 and TC-REG-29 are in §3.18 and §3.22.

---

## 4. Cross-cutting suites

### 4.1 Contract clause walk (each clause → the case that fails if it is violated)

| Clause | Kind | Change | Verifying case(s) | Consumers | Suite |
|---|---|---|---|---|---|
| CT-JUDGE-31 | data | new | TC-JUDGE-48, TC-JUDGE-51 | M-INTEG, M-CONFORM | contract/judge |
| CT-JUDGE-32 | behaviour | new | TC-JUDGE-49, TC-JUDGE-51 (property), TC-AGG-34 | M-AGG, M-STATS, M-CONSOLE | contract/judge |
| CT-INTEG-19 | surface | new | TC-INTEG-20, TC-INTEG-21, TC-INTEG-23 | M-JUDGE, M-EXTRACT | contract/integ |
| CT-INTEG-20 | behaviour | new | TC-INTEG-22 | M-JUDGE, M-EXTRACT, M-CONSOLE | contract/integ |
| CT-EXTRACT-18 | data | new | TC-EXTRACT-19 | M-JUDGE, M-INTEG | contract/extract |
| CT-PKG-24 | behaviour | new | TC-PKG-39, TC-PKG-40 | M-AGG, M-ORCH, M-STATS, M-CONSOLE | contract/pkg |
| CT-AGG-14 | config | amended (**breaking**) | TC-AGG-32, TC-AGG-33, TC-AGG-35 | operator, M-STATS, M-REVIEW, M-ORCH | contract/agg |
| CT-AGG-25 | observe | new | TC-AGG-34 | ops, M-CONFORM | contract/agg |
| CT-CONF-26 | config | new | TC-CONF-45, TC-CONF-46 | M-AGG, M-CONSOLE | contract/conf |
| CT-REVIEW-09 | security | amended (**breaking**) | TC-REVIEW-106, TC-CONSOLE-107 | M-CONSOLE, M-STATS | contract/review |
| CT-REVIEW-26 | data | new (**breaking**) | TC-REVIEW-100, TC-REVIEW-101, TC-REVIEW-102 | M-STATS, M-CONSOLE | contract/review |
| CT-REVIEW-27 | behaviour | new | TC-REVIEW-103, TC-REVIEW-104, TC-REVIEW-105 | M-STATS, M-CONSOLE, M-PIPE | contract/review |
| CT-PIPE-01 | surface | amended (Consumers) | TC-PIPE-43 | M-CALIB (added) | contract/pipe |
| CT-PIPE-15 | observe | new | TC-PIPE-41 | M-CONSOLE, M-CONFORM | contract/pipe |
| CT-PIPE-16 | behaviour | new | TC-PIPE-40, TC-E2E-16 | M-CONSOLE, M-STORE | contract/pipe |
| CT-STATS-27 | behaviour | new (**breaking**) | TC-STATS-39 | M-CONSOLE | contract/stats |
| CT-STATS-28 | behaviour | new | TC-STATS-42 | M-REVIEW, M-CONSOLE, M-PKG | contract/stats |
| CT-STATS-29 | data | new (non-promise) | TC-STATS-41, TC-STATS-46 | M-CONSOLE, M-PKG | contract/stats |
| CT-STORE-20 | behaviour | new | TC-STORE-31 | M-CONSOLE | contract/store |
| CT-CONSOLE-17 | behaviour | amended (**breaking**) | TC-CONSOLE-111 | M-CALIB, teacher | contract/console |
| CT-CONSOLE-55 | data | new | TC-CONSOLE-104, TC-UI-36 | M-UI | contract/console |
| CT-CONSOLE-56 | security | new | TC-CONSOLE-108, TC-UI-45 | M-UI | contract/console |
| CT-CONSOLE-57 | behaviour | new | TC-CONSOLE-115 | M-CALIB, M-UI | contract/console |
| CT-SETUP-11 | behaviour | amended (**breaking**) | TC-SETUP-28 | M-PKG, M-CALIB | contract/setup |
| CT-CALIB-15 | behaviour | amended (**breaking**) | TC-CALIB-23 | M-CONSOLE | contract/calib |
| CT-CALIB-18 | security | new | TC-CALIB-22, TC-CALIB-21 | M-STATS, M-CONSOLE, M-REVIEW | contract/calib |
| CT-CONFORM-18 | data | new | TC-CONFORM-19 | ops | contract/conform |
| CT-CALIB-01 | behaviour | relied on (unchanged) | TC-PIPE-42 | — | contract/pipe |
| CT-CALIB-02 | behaviour | relied on (unchanged) | TC-CALIB-24 | — | contract/calib |
| CT-CALIB-03 | behaviour | relied on (non-promise) | TC-CONSOLE-112, TC-UI-43 | — | contract/console |
| CT-CALIB-10 | behaviour | relied on | TC-CALIB-23 | — | contract/calib |
| CT-CALIB-13 | config | relied on | TC-CALIB-24 | — | contract/calib |
| CT-AGG-01 | surface | relied on | TC-AGG-33 | — | contract/agg |
| CT-CONSOLE-56 | security | amended (r2, D6, additive) | TC-CONSOLE-124, TC-CONSOLE-108, TC-UI-45 | M-UI | contract/console |
| CT-INTEG-19 | surface | amended (r2, D7, additive) | TC-INTEG-23, TC-INTEG-20 | M-JUDGE, M-EXTRACT | contract/integ |
| CT-CONSOLE-58 | data | new (r2) | TC-CONSOLE-117, TC-UI-46 | M-UI | contract/console |
| CT-CONSOLE-59 | data | new (r2) | TC-CONSOLE-120, TC-UI-49 | M-UI | contract/console |
| CT-UI-12 | behaviour | new (r2) | TC-UI-46, TC-UI-47 | teacher, M-CONSOLE | browser/spa |
| CT-CONF-27 | config | new (r2) | TC-CONF-48 | M-PROV, M-CONSOLE | contract/conf |
| CT-PROV-33 | behaviour | new (r2) | TC-PROV-70, TC-E2E-22 | M-ORCH, M-CONFORM | contract/prov |
| CT-PKG-25 | data | new (r2) | TC-PKG-42, TC-AUTHOR-49 | M-AUTHOR, M-JUDGE, M-CONSOLE | contract/pkg |
| CT-AUTHOR-28 | behaviour | new (r2) | TC-AUTHOR-49 | M-CONSOLE, M-UI | contract/author |
| CT-PIPE-17 | security | new (r2) | TC-PIPE-44 | M-CONFORM, operator | contract/pipe |
| CT-PROV-09 | behaviour | amended Consumers (r2) | TC-PROV-71 | M-ORCH, M-CONSOLE (added) | contract/prov |
| CT-REVIEW-11 | data | relied on (r2) | TC-CONSOLE-119 | — | contract/review |
| CT-REVIEW-13, CT-REVIEW-15 | behaviour, error | relied on (r2) | TC-CONSOLE-118 | — | contract/review |
| CT-CONF-07 | data | relied on (r2, unchanged hash) | TC-CONF-48 | — | contract/conf |

**Mutation check per clause (each is the named plausible change, and the case that goes red):**
- **CT-JUDGE-31:** the declared shape reverted to `{start,end}` → TC-JUDGE-48(a).
- **CT-INTEG-19:** case-insensitive or `strip()` matching → TC-INTEG-20's case and whitespace
  rows.
- **CT-INTEG-20:** the marker check dropped → TC-INTEG-22's live row.
- **CT-PKG-24:** `or "holistic"` restored → TC-PKG-40.
- **CT-AGG-14:** the multiplier read from env in `aggregate` → TC-AGG-33's unit arm.
- **CT-REVIEW-26:** the effect's old keys restored → TC-REVIEW-100.
- **CT-REVIEW-09:** `system_band` added to the seat → TC-REVIEW-106.
- **CT-REVIEW-27 / CT-PIPE-16:** promote called from finalization → TC-PIPE-40, TC-E2E-16.
- **CT-STATS-27:** the old arm sources → TC-STATS-39.
- **CT-STATS-29:** the read uses `agreement_kappa` → TC-STATS-46.
- **CT-CONSOLE-56:** drawn cells re-added to the AI-calls read → TC-CONSOLE-108.
- **CT-CONSOLE-57:** the gate pass re-grades the current class → TC-CONSOLE-115's export
  byte-compare.
- **CT-CALIB-18:** the calibration cohort listed in class lists → TC-CALIB-22.
- **CT-STORE-20:** the precondition reverted → TC-STORE-31.
- **(r2) CT-CONSOLE-58:** the read sorts entries itself → TC-CONSOLE-117's order arm.
- **(r2) CT-CONSOLE-59:** `score_low` dropped from the read → TC-CONSOLE-120.
- **(r2) CT-UI-12:** a numeric input added to the override form → TC-UI-46's DOM census.
- **(r2) CT-CONF-27:** `served_as` added to the hash input → TC-CONF-48's hash equality.
- **(r2) CT-PROV-33:** the wire `model` reverted to `build_id` → TC-PROV-70, TC-REG-29.
- **(r2) CT-PKG-25:** the descriptor check moved to the authoring gate only → TC-PKG-42's M-PKG
  refusal arm.
- **(r2) CT-AUTHOR-28:** approval allowed with an open descriptor question → TC-AUTHOR-49.
- **(r2) CT-PIPE-17:** the retention probe left on for `edge-local` → TC-PIPE-44's guard.
- **(r2) CT-CONSOLE-56 (amended):** a drawn student's total served → TC-CONSOLE-124.
- **(r2) CT-INTEG-19 (amended):** the region argument dropped by the judge worker →
  TC-INTEG-23.

### 4.2 Regression sets (blast radius) and referenced requirements

The delta cites these requirements without changing them, and their existing suites re-run:
- FR-GRADE-10 (finalization on completion; TC-PIPE-40 relies on it);
- FR-JUDGE-30 and FR-INTEG-01 (`verify_span` unchanged; TC-INTEG-20 calls only on its false
  result);
- FR-PKG-24 (evidence_sum; TC-PKG-39's first row consumes it);
- FR-STATS-03, -19, -26, -27, -29 (the functions promotion now calls; their reference suites
  stay);
- FR-REVIEW-13 and R60 (grades are delivered regardless; TC-CONSOLE-106 re-asserts this);
- FR-CONSOLE-10 and -24 (TC-CONSOLE-104 re-asserts them);
- FR-CALIB-13 (TC-CALIB-23 relies on it);
- NFR-STATS-06 (TC-CONSOLE-113 shows it).

**CI blast-radius sets:** §2.8's table. It is implemented as the `-k` expressions below:

| Changed | Re-run |
|---|---|
| `M-JUDGE`, `M-INTEG`, `M-EXTRACT` | `pytest tests -k "judge or integ or extract or agg or stats or e2e_16"` + any test reading `fixtures/F-*` |
| `M-PKG` | `pytest tests -k "pkg or agg or orch or stats or console or author"` |
| `M-REVIEW`, `M-STATS`, `M-PIPE` | `pytest tests -k "review or stats or pipe or console or store or e2e_16 or e2e_17 or req_90"` + `tests/browser/spa` |
| `M-CONSOLE` | console suites + `tests/browser/spa` |
| `M-SETUP`, `M-CALIB` | `pytest tests -k "setup or calib or console_111 or console_112 or console_115"` + TC-E2E-20 |
| (r2) `M-CONF`, `M-PROV` | `pytest tests -k "conf or prov or pipe_44 or orch"` + TC-PROV-19 and TC-E2E-22 when E3-dev is up |
| (r2) `M-AUTHOR` | `pytest tests -k "author or pkg_42 or ui_53"` |
| (r2) `M-GRADE` (boundary fields) | `pytest tests -k "grade or console_120 or ui_49"` |

### 4.3 Existing tests this delta turns red by design (re-base, never delete)

Each is re-based **in the implementing story's PR** to the new expected behaviour, and the PR
names it.

| Test / support file | What it asserts today | Re-based by | Why |
|---|---|---|---|
| `tests/unit/stats/test_agreement_references.py` — `test_tc_stats_04_row2_…` | n = 1 → `no_blind_labels` | S7 | FR-STATS-31: n = 1 → `too_few_labels` |
| `tests/contract/agg/test_ct_agg_c14_declared_knobs.py` | holistic reads 1.0 × 0.85 | S4 | FR-AGG-22 default 0.95 |
| `tests/contract/agg/test_ct_agg_c06_routing_reachability.py` (holistic row) | holistic never reaches `auto` at defaults | S4 | now reachable (TC-AGG-32(a)) |
| `tests/contract/console/test_ct_console_finalization_and_touchpoints.py`, `test_ct_console_vocabulary.py`, `tests/support/console_vocabulary.py` | `MVP_ABSENT_TOUCHPOINT` and calibration rows absent | S16 | CT-CONSOLE-17 amended |
| `tests/contract/grade/test_ct_grade_c13_criterion_stats.py`, `tests/support/console_security_vocabulary.py`, `broken_console_security_fixtures.py` | reference 0.63 (verify whether as the standing figure or as an unrelated literal) | S11 | FR-CONSOLE-85 |
| `tests/contract/review/test_blind_unreachability.py`, `test_ct_review_vocabulary.py` | the blind session reads only `submission`, `criterion` | S8 | CT-REVIEW-09 widened (band set, region) |
| `tests/integration/console/test_ts91_action_sweep.py` (`blind-sample submission`), `test_ts91_console_screens.py` | per-choice blind submit | S12 | FR-CONSOLE-83: draft and finish |
| `tests/browser/spa/test_spa_hub_screens.py`, `test_spa_screens_suite.py` (blind screen) | dropdown, submit on change | S13 | FR-UI-40 |
| `tests/support/broken_stats_fixtures.py` | `ROUTING_POLICY_ARM_SOURCES` old values | S7 | CT-STATS-27 |
| the 11 files pinning `judge-prompt/3`, e.g. `tests/support/judge_vocabulary.py`, `test_ct_judge_c09_…`, `test_ct_judge_c15_…`, `tests/regression/jev_engine_off_capture.py`, `tests/support/author-corpus.dev-ci.toml` | template id | S1 | judge-prompt/4 |
| every `fixtures/F-*` judge recording, and the existing (cross-cutting) TC-REG-08 blessing | request keys | S1 | re-keyed, replies byte-identical (TC-JUDGE-51) |
| `tests/support/*` worlds that build packages with no `scoring` (`console_world.py`, `e2e_world.py`, `rubric_methods.py`, …) and `fixtures/baselines/TC-E2E-01/published-manifest.json` | everything holistic | S3 | FR-PKG-29 default. **Preferred re-base:** the worlds declare `scoring` explicitly, so their call sets and recordings stay valid. Only TC-PKG-39/40 and the ENG7 journeys exercise the default. A two-band world left undeclared would drop to depth 1 and miss its recorded calls |
| `fixtures/F-SCHEMA/post-migration-checksums.json`, the cohort and durable pin gates, the SEC-15 census | schema checksums | S1 (J1), S8 (R1), S10 (S1), S9/S15 (P1/P2) | migrations |
| `tests/support/impl.py` TC-EXTRACT-14 blocker (`promote_cohort`) | a non-existent surface | S10 | re-keyed (TC-STORE-31) |
| (r2) `tests/browser/spa/test_spa_screens_suite.py` (Review list), `test_tc_ui_24_27_clarity_censuses.py` where it pins Review's text | a list of names, no controls | S24 | FR-UI-47 |
| (r2) `review_queue_read` shape tests (FR-UI-03f, `shown` with `kind`) | the flat list payload | S22 | FR-CONSOLE-91 |
| (r2) `screen_reads` results/student read shape tests (`not_final_questions` only), the FR-UI-33 finalize-sentence pin | no boundary fields; the old sentence | S23, S25 | FR-CONSOLE-94, FR-UI-50 |
| (r2) `StudentDetail` order tests (band first) and TC-UI-31's results-by-question layout where it pins band-before-feedback | the current order | S24 | FR-UI-48 |
| (r2) `tests/unit/author/*` cases on AF-07 ("plain bands leave it standing", `author/spec.py:223`), the authoring approve tests on descriptor-less fixtures | a descriptor-less judged band approves | S26 | FR-AUTHOR-33 |
| (r2) every `tests/support/*` `ModelRef(provider="local", …)` and the `edge-local` config fixtures (`tests/unit/conf`, TC-CONF-* parse tables), TC-PROV-19's request assertion | no `served_as`; `model` = `build_id` | S28 | FR-CONF-40, FR-PROV-47 |
| (r2) `fixtures/F-SCHEMA/post-migration-checksums.json`, the Tier P pin gate | checksums | S27 (P3) | migration |
| (r2) `tests/unit/console/*papers*` confirmation-text pins; run-start tests that count transport requests on `dev-ci` | no estimate line; zero pre-run requests | S30 | FR-CONSOLE-97, FR-PROV-48 |
| (r2) TC-CONSOLE-108's per-question arm and TC-UI-40's "shown total includes it" | the total is shown while the draw is open | S12 | FR-CONSOLE-89 r2 (D6) |

### 4.4 Property suites

- TC-INTEG-21 (relocation soundness)
- TC-JUDGE-51 (stored spans always verify)
- TC-EXTRACT-20 (rendered-view mapping)
- A Hypothesis arm of TC-AGG-32: for any holistic cell with a dissent, routing ≠ auto at the
  defaults.
- (r2) A Hypothesis arm of TC-CONF-48: for any two configs equal except `served_as`,
  `panel_build_ref` is equal.

### 4.5 Security

- **Blindness** is a security property here (CT-REVIEW-09, CT-CONSOLE-56). Cases:
  TC-REVIEW-106, TC-CONSOLE-107, TC-CONSOLE-108, TC-CONSOLE-124 (r2, the totals) and TC-UI-45,
  each with a mutation.
- **(r2) Zero egress offline** (CT-PIPE-17): TC-PIPE-44's socket guard over the whole journey,
  including the console's run start and the reading job on `edge-local`.
- **(r2) Retention before the first byte** (FR-PROV-48): TC-PROV-71 asserts the transport saw no
  student field before the probe answered.
- **Forgery:** TC-INTEG-20's normalization rows and TC-INTEG-23 (adversarial cross-region).
  Words not in the document never become evidence.
- **Privacy:** TC-STORE-31 and TC-REVIEW-108 (drafts purged), TC-CALIB-21 (R31 refusal before
  egress), TC-CALIB-22 (examples reach no sink).
- No new network surface. The new reads sit behind the console's existing bind and access
  suite.

### 4.6 Performance

- TC-STATS-47 (NFR-STATS-07, dev box).
- TC-CALIB-26 (NFR-CALIB-05, as cost).
- NFR-UI-05 is **measured** by TC-E2E-18. The measured figure replaces the assumption, and no
  pass/fail is invented beyond the stated ≤ 20 min, which is recorded rather than gated (one
  marker, the sample author, is not a teacher).
- (r2) NFR-UI-06 (the queue header and first group inside 1280×720) is TC-UI-46's viewport arm.
- (r2) NFR-PROV-12 (the local smoke in ≤ 30 min on the dev box) is **recorded** by TC-E2E-22 the
  first time and gated from the second run on, once a real figure exists.

### 4.7 Suites skipped, deliberately

- **Load:** one teacher, one machine.
- **Fuzz:** the new parsed input is a judge reply, whose parser has its existing fuzz suite.
  The new logic (`relocate_span`) is covered by Hypothesis (TC-INTEG-21).

---

## 5. Requirements traceability matrix

| Requirement | Test cases |
|---|---|
| FR-JUDGE-40 | TC-JUDGE-48, TC-JUDGE-49, TC-REG-22 |
| FR-JUDGE-41 | TC-JUDGE-50 |
| FR-JUDGE-42 | TC-JUDGE-48, TC-JUDGE-51 |
| FR-INTEG-13 | TC-INTEG-20, TC-INTEG-21, TC-INTEG-23 |
| FR-INTEG-14 | TC-INTEG-22, TC-REG-23 |
| FR-EXTRACT-14 | TC-EXTRACT-19, TC-EXTRACT-20, TC-REG-23 |
| FR-PKG-29 | TC-PKG-39, TC-PKG-40 |
| FR-UI-37 | TC-UI-35 |
| FR-AGG-21 | TC-AGG-33 |
| FR-AGG-22 | TC-AGG-32, TC-AGG-35 |
| FR-AGG-23 | TC-AGG-34 |
| FR-CONF-38 | TC-CONF-45, TC-CONF-46 |
| FR-CONF-39 | TC-CONF-47, TC-E2E-18 |
| FR-REVIEW-25 | TC-REVIEW-100, TC-REVIEW-101, TC-REG-24 |
| FR-REVIEW-26 | TC-REVIEW-103, TC-E2E-16 |
| FR-REVIEW-27 | TC-REVIEW-106 |
| FR-REVIEW-28 | TC-REVIEW-107 |
| FR-REVIEW-29 | TC-REVIEW-102 |
| FR-REVIEW-30 | TC-REVIEW-104, TC-REVIEW-105, TC-E2E-16 |
| FR-STATS-30 | TC-STATS-39 |
| FR-STATS-31 | TC-STATS-40 |
| FR-STATS-32 | TC-STATS-41, TC-E2E-16 |
| FR-STATS-33 | TC-STATS-42, TC-E2E-17 |
| FR-STATS-34 | TC-STATS-43 |
| FR-STATS-35 | TC-STATS-44, TC-E2E-17 |
| FR-STATS-36 | TC-STATS-45 |
| FR-PIPE-20 | TC-PIPE-41 |
| FR-PIPE-21 | TC-PIPE-40, TC-E2E-16 |
| FR-STORE-22 | TC-STORE-31, TC-E2E-17, TC-REG-27 |
| FR-CONSOLE-80 | TC-CONSOLE-104, TC-E2E-16 |
| FR-CONSOLE-81 | TC-CONSOLE-105, TC-E2E-17 |
| FR-CONSOLE-82 | TC-CONSOLE-106, TC-REG-26 |
| FR-CONSOLE-83 | TC-CONSOLE-107, TC-E2E-16 |
| FR-CONSOLE-84 | TC-CONSOLE-110 |
| FR-CONSOLE-85 | TC-CONSOLE-109, TC-REG-25 |
| FR-CONSOLE-86 | TC-CONSOLE-111 |
| FR-CONSOLE-87 | TC-CONSOLE-112 |
| FR-CONSOLE-88 | TC-CONSOLE-113 |
| FR-CONSOLE-89 | TC-CONSOLE-108, TC-CONSOLE-114, TC-CONSOLE-116 |
| FR-CONSOLE-90 | TC-CONSOLE-115, TC-E2E-20 |
| FR-UI-38 | TC-UI-36 |
| FR-UI-39 | TC-UI-37, TC-REG-26 |
| FR-UI-40 | TC-UI-38 |
| FR-UI-41 | TC-UI-39 |
| FR-UI-42 | TC-UI-40 |
| FR-UI-43 | TC-UI-41 |
| FR-UI-44 | TC-UI-42, TC-E2E-20 |
| FR-UI-45 | TC-UI-43, TC-E2E-20 |
| FR-UI-46 | TC-UI-44 |
| FR-UI-33 (amended by FR-UI-39) | TC-UI-37 |
| FR-SETUP-20 | TC-SETUP-26, TC-E2E-20 |
| FR-SETUP-15 (amended) | TC-SETUP-26, TC-SETUP-28 |
| FR-SETUP-21 | TC-SETUP-27 |
| FR-CALIB-16 | TC-CALIB-23, TC-E2E-20 |
| FR-CALIB-17 | TC-CALIB-21, TC-PIPE-43 |
| FR-CALIB-18 | TC-CALIB-24, TC-CONSOLE-115 |
| FR-CALIB-19 | TC-CALIB-25 |
| FR-CONFORM-19 | TC-CONFORM-19 |
| FR-CONFORM-20 | TC-CONFORM-20, TC-E2E-18 |
| FR-HELP-08 | TC-HELP-08 |
| NFR-UI-05 | TC-E2E-18 |
| NFR-STATS-07 | TC-STATS-47 |
| NFR-CALIB-05 | TC-CALIB-26 |
| FR-CONSOLE-89 (r2, D6) | TC-CONSOLE-124, TC-CONSOLE-108 |
| FR-INTEG-13 (r2, D7) | TC-INTEG-23 |
| FR-CONSOLE-91 | TC-CONSOLE-117, TC-REG-28 |
| FR-CONSOLE-92 | TC-CONSOLE-118 |
| FR-CONSOLE-93 | TC-CONSOLE-119 |
| FR-CONSOLE-94 | TC-CONSOLE-120 |
| FR-CONSOLE-95 | TC-CONSOLE-121 |
| FR-CONSOLE-96 | TC-CONSOLE-122 |
| FR-CONSOLE-97 | TC-CONSOLE-123 |
| FR-UI-47 | TC-UI-46, TC-REG-28 |
| FR-UI-48 | TC-UI-47 |
| FR-UI-49 | TC-UI-48 |
| FR-UI-50 | TC-UI-49 |
| FR-UI-51 | TC-UI-50 |
| FR-UI-52 | TC-UI-51 |
| FR-UI-53 | TC-UI-52 |
| FR-UI-54 | TC-UI-53 |
| FR-AUTHOR-33 | TC-AUTHOR-49 |
| FR-AUTHOR-34 | TC-AUTHOR-50 |
| FR-PKG-30 | TC-PKG-42, TC-UI-53 |
| FR-CONF-40 | TC-CONF-48 |
| FR-PROV-47 | TC-PROV-70, TC-REG-29, TC-E2E-22 |
| FR-PROV-48 | TC-PROV-71 |
| FR-CONFORM-21 | TC-E2E-22, TC-CONFORM-21 |
| FR-PIPE-22 | TC-PIPE-44 |
| FR-HELP-09 | TC-HELP-09 |
| NFR-UI-06 | TC-UI-46 |
| NFR-PROV-12 | TC-E2E-22 |
| (whole delta, live) | TC-E2E-18, TC-E2E-19, TC-E2E-21, TC-E2E-22 |

The contract matrix is §4.1.

---

## 6. §8.2 — test-story table

"Ahead" means written ahead of implementation: red by design, with `@pytest.mark.writtenahead`
and a `WRITTEN_AHEAD_BLOCKERS` entry naming the concrete `module:function` the implementing
story adds (for example `aeh.pipeline:promote_administration`, `aeh.integ:relocate_span`). When
that story closes, the marker is removed and the test kept. A `yes` story carries no
dependency, and builds its own seed in-story.

**One blocker per case, keyed on the last story it needs.** A blocker entry names a single
target. A case that needs surfaces from several stories is therefore keyed on the surface of
the story that lands **last**. Keying it on an earlier story would force the marker off while
the case is still red. The multi-story cases:

| Case | Needs | Blocker keyed on |
|---|---|---|
| TC-REVIEW-100, TC-REVIEW-107 | S6 (label keys) and S12 (`blind-sample draft`/`finish` actions) | S12's console action |
| TC-REVIEW-103, TC-REVIEW-105 | S8 (drafts, draw state) and S9 (record, promote) | `aeh.pipeline:promote_administration` (S9) |
| TC-PIPE-40, TC-PIPE-41 | S9 and S12 (Finish/Skip effects) | S12's console action |
| TC-STATS-42 (`unmarked_count`) | S8 and S9 | S9 |
| TC-CONSOLE-104…116 | S11 or S12, plus S9 | the S11/S12 surface each reads |
| TC-STORE-31 | S9 and S10 | S10 |
| TC-CONSOLE-115 | S16 and S17 | S17 |
| TC-CALIB-21…24 | S15 and S16 (S17 for TC-CALIB-24) | the last of those |
| (r2) TC-CONSOLE-124 | S12 (hidden lines) and its r2 amendment (hidden totals), one story | S12's results read |
| (r2) TC-UI-53 | S3 (default), S27 (source + Change control) | S27 |
| (r2) TC-CONSOLE-123, TC-PROV-71 | S30 only | S30 |
| (r2) TC-PIPE-44 | S28, S29 and the F-LOCAL recordings (T22) | not written ahead: T23 after T22 |

TC-SETUP-27 depends on an open question (OQ-4). An open question cannot resolve as a blocker, so
it sits in T10 and is written after the answer. (r2: TC-INTEG-23's OQ-2 is resolved by D7, so it
moves to T1, written ahead and keyed on `aeh.integ:relocate_span`.)

| Story | Title | Covers | Level | Depends on | Ahead |
|---|---|---|---|---|---|
| T1 | Citation clause suite: reply-shape round trip, decision table, relocation (region-scoped, D7), marker boundary | TC-JUDGE-48, TC-JUDGE-49, TC-JUDGE-50, TC-INTEG-20, TC-INTEG-21, TC-INTEG-22, TC-INTEG-23, TC-REG-22 | contract + unit | — | **yes** |
| T2 | Extraction spans on answer text | TC-EXTRACT-19, TC-EXTRACT-20, TC-REG-23 | contract + integration | — | **yes** |
| T3 | Default scoring model and aggregation knobs | TC-PKG-39, TC-PKG-40, TC-AGG-32, TC-AGG-33, TC-AGG-34, TC-CONF-45, TC-CONF-47 | contract + unit + integration | — | **yes** |
| T4 | Label identity, origin, actor and arms (through the console API) | TC-REVIEW-100, TC-REVIEW-101, TC-REVIEW-102, TC-REVIEW-106, TC-REVIEW-107, TC-STATS-39, TC-STATS-40, TC-REG-24 | contract + integration | — | **yes** |
| T5 | Draw state, drafts, window lapse and the promotion owner | TC-REVIEW-103, TC-REVIEW-104, TC-REVIEW-105, TC-PIPE-40, TC-PIPE-41, TC-PIPE-42 | contract + integration | — | **yes** |
| T6 | Promotion figures, idempotency, baseline, package record, read cost | TC-STATS-41, TC-STATS-42, TC-STATS-43, TC-STATS-44, TC-STATS-46, TC-STATS-47 | contract + integration + perf | — | **yes** |
| T7 | Migrations and purge of a graded class | TC-PKG-41, TC-REVIEW-108, TC-STORE-31, TC-STORE-32, TC-STORE-33, TC-REG-27 | integration | — | **yes** |
| T8 | Console validity reads, blind flow and the blindness census | TC-CONSOLE-104, TC-CONSOLE-105, TC-CONSOLE-106, TC-CONSOLE-107, TC-CONSOLE-108, TC-CONSOLE-109, TC-CONSOLE-110, TC-CONSOLE-114, TC-CONSOLE-116, TC-REG-25 | contract + integration | — | **yes** |
| T9 | Marked examples, calibration composition, gates and the no-rate census | TC-SETUP-26, TC-SETUP-28, TC-CALIB-21, TC-CALIB-22, TC-CALIB-23, TC-CALIB-24, TC-CALIB-26, TC-CONSOLE-111, TC-CONSOLE-112, TC-CONSOLE-115 | contract + integration | — | **yes** |
| T10 | Integration pairs and the OQ-dependent case: recordings honesty, routing differential, run-path parity, the examples driver, clean copies | TC-JUDGE-51, TC-AGG-35, TC-CONF-46, TC-PIPE-43, TC-SETUP-27 | integration | S1, S3, S4, S15, S16 | no |
| T11 | The validity and skip journeys | TC-E2E-16, TC-E2E-17 | integration (journey) | S9, S10, S11, S12, T17 | no |
| T12 | SPA: scoring label, blind first, blind screen, comparison, hidden lines, agreement block, package record, blindness census | TC-UI-35, TC-UI-36, TC-UI-37, TC-UI-38, TC-UI-39, TC-UI-40, TC-UI-41, TC-UI-45, TC-REG-26 | browser | S13, S14 | no |
| T13 | SPA: examples step, differences and questions, the Jev block | TC-UI-42, TC-UI-43, TC-UI-44 | browser | S18, S19 | no |
| T14 | Graders measured: System status, MVVP schedule, reference set, conformance, the live-check tool | TC-CONSOLE-113, TC-STATS-45, TC-CALIB-25, TC-CONFORM-19, TC-CONFORM-20 | integration | S19, S20 | no |
| T15 | Live §8 acceptance on the panel profile (captures recordings) | TC-E2E-18 | live | S5, T11, T12, T13, T14 | no |
| T16 | Recorded console walk, examples journey and help | TC-E2E-19, TC-E2E-20, TC-HELP-08 | browser | T15, S21 | no |
| T17 | Live headless capture on the panel profile (ENG7 + PS9 recordings for the journeys) | TC-E2E-21 | live | S1, S2, S3, S4, S5 | no |
| T18 (r2) | Console r2 reads and actions: the built queue, the group action, the whole-grade sample, boundary fields, monitor positions, crops, the hidden totals | TC-CONSOLE-117, TC-CONSOLE-118, TC-CONSOLE-119, TC-CONSOLE-120, TC-CONSOLE-121, TC-CONSOLE-122, TC-CONSOLE-124, TC-REG-28 | contract + integration | — | **yes** |
| T19 (r2) | SPA r2: the Review screen as S9, feedback before the mark and the invariant census, the whole-grade screen, ranges and the finalize sentence, the footer census, the monitor line, the crop, the scoring-model Change | TC-UI-46, TC-UI-47, TC-UI-48, TC-UI-49, TC-UI-50, TC-UI-51, TC-UI-52, TC-UI-53 | browser | S24, S25, S27 | no |
| T20 (r2) | Descriptors required and linted; the scoring model's source and P3 | TC-AUTHOR-49, TC-AUTHOR-50, TC-PKG-42 | contract + unit + integration | — | **yes** |
| T21 (r2) | The offline wire and the pre-dispatch checks: `served_as`, the local provider's request, retention pre-check, the reading estimate and ceiling | TC-CONF-48, TC-PROV-70, TC-PROV-71, TC-CONSOLE-123, TC-REG-29 | contract + unit + integration | — | **yes** |
| T22 (r2) | The local smoke on the developer box (captures `fixtures/F-LOCAL/`) | TC-E2E-22, TC-CONFORM-21 | live (E3-dev) + unit | S1, S2, S3, S4, S5, S28, S29 | no |
| T23 (r2) | The air-gapped journey on recordings (named journey 3) | TC-PIPE-44 | integration (journey) | S29, T22 | no |
| T24 (r2) | Help r2 | TC-HELP-09 | browser + docs census | S31 | no |

Code stories (from the design delta, for the dependency graph):

| Story | Title | Traces to | Depends on |
|---|---|---|---|
| S1 | Quote-anchored judge citations: `{start,end,text}`, relocation to the unique occurrence **within the unit's region (D7)**, no span over region markup, `reanchored` (J1); judge-prompt/4 and recordings re-keyed with replies byte-identical | FR-JUDGE-40, FR-JUDGE-41, FR-JUDGE-42, FR-INTEG-13 (r2), FR-INTEG-14, CT-JUDGE-31, CT-JUDGE-32, CT-INTEG-19 (r2), CT-INTEG-20 | — |
| S2 | Extracted spans land on answer text only | FR-EXTRACT-14, CT-EXTRACT-18 | S1 |
| S3 | Default scoring model applied once in M-PKG's publish path | FR-PKG-29, CT-PKG-24 | — |
| S4 | Aggregation constants as frozen knobs, holistic 0.95, the aggregate stage report | FR-AGG-21, FR-AGG-22, FR-AGG-23, FR-CONF-38, CT-AGG-14, CT-AGG-25, CT-CONF-26 | — |
| S5 | Panel live profile and the smoke profile's header | FR-CONF-39 | — |
| S6 | Labels carry their real run, student, scope, origin and draw-time routing; teacher actor | FR-REVIEW-25, FR-REVIEW-28, FR-REVIEW-29, CT-REVIEW-26 | — |
| S7 | Routing arms aligned; n = 1 is "too few" | FR-STATS-30, FR-STATS-31, CT-STATS-27 | S6 |
| S8 | Draw state; drafts until Finish (R1); the blind seat carries the answer and descriptors only | FR-REVIEW-26, FR-REVIEW-27, FR-REVIEW-30, CT-REVIEW-09, CT-REVIEW-27 | S6 |
| S9 | `promote_administration` on draw close; what promote computes; one record per administration (P2); baseline; validity trace stage | FR-PIPE-20, FR-PIPE-21, FR-STATS-32, FR-STATS-33, FR-STATS-34, CT-PIPE-15, CT-PIPE-16, CT-STATS-28, CT-STATS-29 | S7, S8 |
| S10 | Purge of a graded class; the cohort `purpose` column (S1); TC-EXTRACT-14 blocker re-keyed | FR-STORE-22, CT-STORE-20 | S9 |
| S11 | Validity read, package record read, fabricated figure removed | FR-CONSOLE-80, FR-CONSOLE-84, FR-CONSOLE-85, FR-STATS-35, CT-CONSOLE-55 | S9 |
| S12 | Console blind flow: blind first, skip, seats read, draft and finish, drawn marks **and the drawn students' totals (D6)** held back | FR-CONSOLE-81, FR-CONSOLE-82, FR-CONSOLE-83, FR-CONSOLE-89 (r2), CT-CONSOLE-56 (r2) | S8, S9 |
| S13 | SPA blind first, blind screen, comparison, hidden lines | FR-UI-39, FR-UI-40, FR-UI-41, FR-UI-42 | S12 |
| S14 | SPA scoring-model label, results agreement block, package record | FR-UI-37, FR-UI-38, FR-UI-43 | S3, S11 |
| S15 | Marked examples in setup (P1) and the clean-copy check | FR-SETUP-20, FR-SETUP-21, CT-SETUP-11 | S3 |
| S16 | Examples graded under R₀ in a calibration cohort; discovery, triage, questions; examples reads; touchpoint census | FR-CALIB-16, FR-CALIB-17, FR-CONSOLE-86, FR-CONSOLE-87, NFR-CALIB-05, CT-CALIB-15, CT-CALIB-18, CT-CONSOLE-17, CT-PIPE-01 | S1, S10, S15 |
| S17 | Gates on the first class; console start-run owns the R₁ pass | FR-CALIB-18, FR-CONSOLE-90, CT-CONSOLE-57 | S16 |
| S18 | SPA examples step and the differences screen | FR-UI-44, FR-UI-45 | S13, S16 |
| S19 | Graders measured: System status, Jev block, reference set, MVVP schedule | FR-CONSOLE-88, FR-UI-46, FR-CALIB-19, FR-STATS-36 | S9, S16 |
| S20 | Chance-corrected conformance and the live validity check tool | FR-CONFORM-19, FR-CONFORM-20, CT-CONFORM-18 | S9, S12 |
| S21 | Teacher guide and in-app help | FR-HELP-08 | S13, S14, S18 |
| S22 (r2) | The built review queue served, with reasons and groups; the group action and skip | FR-CONSOLE-91, FR-CONSOLE-92, CT-CONSOLE-58 | — |
| S23 (r2) | Whole-grade sample read and actions; boundary fields on the results and student reads; monitor positions; crops on the parked read | FR-CONSOLE-93, FR-CONSOLE-94, FR-CONSOLE-95, FR-CONSOLE-96, CT-CONSOLE-59 | — |
| S24 (r2) | SPA: the Review screen as S9; feedback before the mark on every view; the SPA invariant census | FR-UI-47, FR-UI-48, CT-UI-12, NFR-UI-06 | S22 |
| S25 (r2) | SPA: the whole-grade screen, ranges and the finalize sentence, the footer on every grade view, the monitor line, the crop on Parked | FR-UI-49, FR-UI-50, FR-UI-51, FR-UI-52, FR-UI-53 | S23 |
| S26 (r2) | Every judged band has a descriptor: the open question and the approval gate; the descriptor lint | FR-AUTHOR-33, FR-AUTHOR-34, CT-AUTHOR-28 | — |
| S27 (r2) | `scoring_model_source` (P3), M-PKG's descriptor refusal, and the review screen's Change control | FR-PKG-30, FR-UI-54, CT-PKG-25 | S3, S26 |
| S28 (r2) | `served_as` on local model blocks; the local provider addresses the server by it, keeps `build_id` as identity, and declares the profile's concurrency | FR-CONF-40, FR-PROV-47, CT-CONF-27, CT-PROV-33 | — |
| S29 (r2) | `tools/live_local_check.py` and the air-gapped recorded journey with the socket guard | FR-CONFORM-21, FR-PIPE-22, CT-PIPE-17, NFR-PROV-12 | S28, S1, S3, S4 |
| S30 (r2) | The reading job priced and capped; retention verified before dispatch on every remote profile | FR-CONSOLE-97, FR-PROV-48, CT-PROV-09 | — |
| S31 (r2) | Help r2: the queue, groups, ranges, the whole-grade sample, the footer, local mode | FR-HELP-09 | S24, S25, S28 |

Suggested order, from the graph:
1. S1, S3, S4, S5 and S6 in parallel, with T1–T9 landed red first.
2. S2, S7, S8.
3. S9, then S10–S12.
4. The screens (S13, S14), with S15–S17 alongside.
5. S18–S20.
6. T17 (the live capture) as soon as S1–S5 land, which unblocks T11; then T15, the live acceptance.
7. S21 and T16.

r2, alongside the above (none of it waits on promotion):
- S22, S23, S26, S28 and S30 in parallel with step 1, with T18, T20 and T21 landed red first.
  S28 and S30 touch only M-CONF, M-PROV and the console's intake, so they can land before Phase 0.
- S27 after S3 and S26; S24 after S22; S25 after S23 (step 4, beside S13/S14).
- S29 after S28 and S1–S4; then T22 (the local smoke, which captures F-LOCAL) and T23 (the
  air-gapped journey). T19 after S24, S25, S27. S31 and T24 last, with S21/T16.

S17 (TC-CONSOLE-115) is covered by T9, written ahead.

---

## 7. What passing this plan does and does not prove

**It proves:**
- A reply built from the prompt's own words is accepted; this is checked from the rendered
  text, so the `a56e74c` drift cannot recur silently.
- Relocation only ever lands on the unique exact occurrence of the judge's words, and never
  inside region markup.
- Both build paths give the same scoring models.
- The aggregation constants are frozen per run.
- Blind labels are keyed to the real run and student, and promotion runs once, when the
  sample closes, never at finalization.
- Every figure the teacher sees is per-criterion, carries its n, and was computed on
  promotion, not on read.
- Marked examples reach no figure and no export.
- A clarified rubric never changes a delivered grade.

Through TC-E2E-18, it proves the live failure rates of 2026-11-13 are below the §8 targets
once, on real OpenRouter.

**Contract half:**
- All 27 new or amended clauses, and the 6 relied-on CALIB/AGG clauses, have a verifying case
  with a named mutation.
- The seven breaking clauses each have a re-base entry in §4.3 and a pair case with their
  consumers.
- No double stands in for a contract-bearing module except `RecordedFixtureProvider`, held to
  CT-JUDGE-31 by TC-JUDGE-51.

**It does not prove:**
- **That the marks are accurate.** The journeys and the live check play the teacher with the
  sample author's intended bands. That proves the pipeline records and shows agreement. It
  produces no agreement figure that means anything. The first real teacher's blind sample is
  the first evidence, and at n < 30 it is labelled "too few" by design.
- **Blindness beyond the teacher-facing reads (D6).** With D6, no teacher-facing read reveals a
  drawn line's mark, including by subtraction (TC-CONSOLE-124). The CSV and XLSX exports still
  carry every total, deliberately (R60): a teacher who opens the export during the sample has
  seen the marks, and no test can stop that. The help says so (FR-HELP-08/09).
- **Region-scoped relocation (D7)** is asserted; both D6 and D7 are the design's decisions
  **pending the user's confirmation**. If either is overturned, TC-CONSOLE-124 and TC-INTEG-23
  change, nothing else.
- **(r2) That the offline profile works on the target hardware.** TC-E2E-22 drives it once on the
  developer box with small models. That proves the wire path, the image part and the pipeline
  under `edge-local`. It proves nothing about a 30B panel on a 32 GB machine, thermal sustain,
  the overnight window or real handwriting: that is HLD §8.5, #157, and it needs the hardware.
- **(r2) That the teacher's review queue is well ranked.** TC-CONSOLE-117 proves the SPA serves
  what M-REVIEW builds; the ranking's quality (FR-REVIEW-03, FR-REVIEW-16's calibration of
  `est_seconds`) is the base plan's and Phase 2's concern.
- **(r2) That a descriptor is behavioural.** FR-AUTHOR-34's lint catches a word list; a vague
  descriptor without those words passes. The teacher's confirmation on the review screen is the
  real check.
- **The window-lapse trigger (OQ-3).** TC-REVIEW-105 assumes lazy settlement at the next read.
  A class nobody opens again never closes its draw, and so never gets a record.
- **Marked-scan detection (OQ-4).** TC-SETUP-27's input depends on a mechanism not yet chosen.
- **Live stability.** TC-E2E-18 is one run per profile. A model that paraphrases rather than
  quotes defeats relocation by design (refused, not guessed). The refusal rate is then a model
  property, re-measured before each test day.
- **Reference-machine performance.** NFR-STATS-07 is measured on the dev box only.
- **Local-model citation behaviour at scale.** (r2) TC-E2E-22 exercises it once with a small
  model on the developer box and records the refusal rate; a small model that cannot quote
  exactly will show a high rate there, which is information, not a pass. There is still no E4/E7
  hardware.

**The most likely way this ships broken despite a green suite:** a live judge or extractor
whose quotes differ from the document only by normalization (curly quotes from the OCR
transcript, NFD from a PDF). Relocation refuses them by design, so the refusal rate stays high
live while every offline case passes. TC-E2E-18's ≤ 5 % gate is what catches it. If it fails
for that reason, the fix is a design decision (normalizing both sides consistently), not a test
change.

**Residual risk, and what compensates:**
- The holistic and atomic thresholds are frozen knobs, so a bad default is rolled back per run
  from the config file.
- The validity stage in every trace makes a missing record visible.
- The skipped-sample alert flags a teacher who never marks.
- The first real class's results are reviewed in full by the teacher, as a test-day step.

---

## 7a. Known gaps — IDs the delta cites but does not change

These IDs are not new surface, and this plan adds no case for them. Their coverage lives in
`docs/design/test-plan.md` and the earlier delta plans, and §4.2's sets re-run those suites.

| ID | Why the delta cites it | Covered by |
|---|---|---|
| FR-AGG-06 | "Lower ceiling" for atomic, which FR-AGG-22 keeps (0.90 > 0.80) | Agg suite; TC-AGG-32(f) |
| FR-CALIB-13 | Skip marks ambiguous criteria lower-confidence; relied on | Calib suite; TC-CALIB-23 |
| FR-CONSOLE-10, FR-CONSOLE-24 | Never merge atomic and holistic; prior record never in the current position | Console suite; re-asserted by TC-CONSOLE-104 |
| FR-CONSOLE-74 | Version labels reused by FR-CONSOLE-84 | Clarity plan TC-CONSOLE-89 |
| FR-GRADE-10 | Finalization on completion, the reason for ADR-57 | Grade suite; TC-PIPE-40 relies on it |
| FR-INTEG-01, CT-INTEG-01 | `verify_span` unchanged, strict | Integ suite; TC-INTEG-20 |
| FR-JUDGE-30 | Refusal consequence unchanged | Judge suite; TC-JUDGE-49(c) pins it |
| FR-PKG-24 | `evidence_sum` composites | Pkg suite; TC-PKG-39 row 1 |
| FR-REVIEW-13, R60 | Grades delivered regardless of the sample | Review suite; TC-CONSOLE-106 |
| FR-SETUP-14 | Recommended steps never block; defaults recorded | Setup suite; TC-SETUP-26, TC-PKG-39 |
| FR-STATS-03, FR-STATS-19, FR-STATS-26, FR-STATS-27, FR-STATS-29, NFR-STATS-06 | Functions and triggers that promotion and System status now call | Stats reference suites; TC-STATS-41/45, TC-CONSOLE-113 consume them |
| FR-UI-24, FR-UI-29 | The outcome banner and elapsed clock reused by FR-UI-39/44 | Clarity plan TC-UI-25, TC-UI-33 |
| NFR-SETUP-02, CT-SETUP-04 | The classifier's own holistic default, unchanged where it runs (ADR-55) | Setup suite |
| R31, R40, R44, R51, R53 | HLD requirements cited as rationale (synthetic-only remote, descriptors, compression check, the atomic side, no deterministic figure) | Base plan; exercised here by TC-CALIB-21, TC-REVIEW-106, TC-STATS-45, TC-PKG-40, TC-CONSOLE-104 |
| (r2) FR-REVIEW-01, FR-REVIEW-02, FR-REVIEW-03, FR-REVIEW-05, FR-REVIEW-08, FR-REVIEW-16 | The queue M-REVIEW already builds (budget, reservation, ranking inputs, groups, residual, `est_seconds`), which FR-CONSOLE-91/92 serve unchanged | Base plan TC-REVIEW-01…08, TC-REVIEW-22; consumed here by TC-CONSOLE-117/118 (header equality against the service) |
| (r2) FR-REVIEW-14 | The whole-grade draw, served by FR-CONSOLE-93 | Base plan TC-REVIEW-14; consumed by TC-CONSOLE-119 |
| (r2) FR-CONSOLE-06, FR-CONSOLE-07, FR-CONSOLE-08, FR-CONSOLE-09, FR-CONSOLE-12, FR-CONSOLE-14, FR-CONSOLE-29 | The §11.6 invariants, verified on the legacy pages; the SPA counterparts are FR-UI-47…53 and CT-UI-12 here | Base plan TC-CONSOLE-06…29; the SPA arm is TC-UI-46…52 |
| (r2) FR-CONSOLE-43 | The run-start banner's profile wording, reused by the footer (FR-UI-51) | Operator plan; TC-UI-50 reads the same context |
| (r2) FR-GRADE-05 | `boundary_at_risk`, `score_low/high`, which FR-CONSOLE-94 serves as stored | Base grade suite; TC-CONSOLE-120 compares against the stored row |
| (r2) FR-PROV-09, FR-PROV-14 | `estimate_cost` and the `cloud-hosted` retention check, which FR-CONSOLE-97 and FR-PROV-48 reuse and widen | Base prov suite; TC-CONSOLE-123, TC-PROV-71 |
| (r2) FR-CONF-06 | The hardware profile's concurrency ceiling, which FR-PROV-47 declares | Base conf suite; TC-PROV-70's concurrency arm |
| (r2) FR-STORE-06, FR-INGEST-13 | The stored crop blob and `crop_ref`, which FR-CONSOLE-96 serves | Base store and ingest suites; TC-CONSOLE-122 resolves the URL |
| (r2) NFR-SETUP-01 | The six-confirmation cap FR-UI-54 honours | Base setup suite; TC-UI-53's seventh-line arm |
| (r2) R4, R5, R12, R27, R28, R29, R30, R46, R49, R54, R58, R62, R63, R66, R72, R74 | HLD requirements cited as rationale for §3.7 (retention, cost, the minute budget, the provider abstraction, both profiles first-class, backend-scoped identity, crops, the recorded decomposability confirmation, operator triage, ranges, skip with cost, progress granularity, provenance, no silent touchpoint, untrusted PDFs) | Base plan; exercised here by TC-PROV-71, TC-CONSOLE-123, TC-CONSOLE-117, TC-CONF-48, TC-E2E-22, TC-PIPE-44, TC-CONSOLE-122, TC-UI-53, TC-UI-52, TC-UI-49, TC-UI-48, TC-UI-51, TC-UI-50, TC-HELP-09 |
| R0, R1 | Not requirements: the checker reads the delta's "R₀/R₁" rubric versions and migration "R1" as HLD IDs | — |
| Model pins in `live-test.panel.toml` "checked on openrouter.ai before merge" (FR-CONF-39) | A manual pre-merge step, not automatable offline | The S5 PR checklist; TC-E2E-18 fails loudly on a dead pin |

### Open questions this plan raises (for the design owner)

1. **OQ-1. Held-back inference — resolved as D6 (delta r2, ADR-62), pending confirmation.** The
   drawn students' total, grade and range are held back from teacher-facing reads while the draw
   is open; exports are unaffected. TC-CONSOLE-124 asserts it. To overturn: restate FR-CONSOLE-89
   and drop TC-CONSOLE-124's totals arm.
2. **OQ-2. Relocation scope — resolved as D7 (delta r2, ADR-63), pending confirmation.** Region
   scope. TC-INTEG-23 asserts it, written ahead in T1. To overturn: drop the `region` argument
   and TC-INTEG-23's refusal arm becomes the visibility arm (`reanchored = 1` counted).
3. **OQ-3. Window-lapse trigger.** What notices the lapse: lazy at the next read (assumed, as
   grade settlement is), or a scheduled sweep?
4. **OQ-4. Marked-scan detection.** This is the delta's Q7. It fixes TC-SETUP-27's fixture.
5. **OQ-5. Refusal consequence.** What happens to a verdict with one unverifiable span among
   good ones? TC-JUDGE-49(c) pins today's behaviour, since the delta says "exactly as today";
   confirm that is intended.
6. **(r2) OQ-6. The local models for E3-dev.** TC-E2E-22 assumes a ≤ 4B instruct model and a
   small vision model served by llama.cpp or Ollama (NFR-PROV-12, delta Q13). Name them, so the
   recordings in `fixtures/F-LOCAL/` name a build.
7. **(r2) OQ-7. The retention probe's cost.** TC-PROV-71 asserts one probe per distinct build at
   run start on `dev-ci` (delta Q12). On a test day that is one extra call per model; confirm it
   is acceptable, or scope FR-PROV-48 to `cloud-hosted` and the reading job only.
8. **(r2) OQ-8. Range wording with no boundary table.** TC-UI-49's no-boundary twin asserts
   *"<low>–<high> points until …"* (delta Q14); confirm the wording.

## 8. Handoff

```bash
/plan-to-issues docs/design/statistical_validity_design_delta.md docs/design/statistical_validity_test_plan.md
```

Name the two files. Passing the folder would also read `test-plan.md` and every earlier delta
plan, and could re-issue stories that have already shipped.

`/plan-to-issues` transcribes §6's two tables verbatim:
- the 31 code stories (S1–S31) become `type:story` issues;
- the 24 test stories (T1–T24) become `type:test` issues;
- T1–T9, T18, T20 and T21 are written ahead, each with `WRITTEN_AHEAD_BLOCKERS` entries keyed to
  the concrete surface its implementing story adds (for example `aeh.conf:ModelRef.served_as`
  for TC-CONF-48, `aeh.console:review_group_action` for TC-CONSOLE-118).

D6 and D7 (the delta's §9) are decisions made in r2 and marked pending the user's confirmation;
confirm or overturn them before running the command, since S1 and S12 carry them.
