# Test Plan: Daymark — the rebuilt console, every button, every view, the whole walk

**Design input:** `docs/design/console_visual_design_delta.md` v1.17-delta r2. It applies on top of
`detailed-design.md` and every earlier delta, the console clarity delta (v1.15) above all.
Code baseline: `console-visual-audit` @ `af211bd6`. **Status:** Draft, for review before
`/plan-to-issues`.
**Version:** 1.17-plan-delta  **Date:** 2026-12-10  **Author:** `/create-test-plan`.

This plan claims: **if every test in here passes, then the following hold.**

1. **Every button works.**
   - Every control on every one of the 24 routes is in the delta's action inventory (§5).
   - Each control has one declared effect, and that effect is observed when it is used.
   - No control is dead, no control is unlisted, and every kept accessible name exists with
     its exact text.
2. **Every view shows the correct information, with all its details.** Every value the delta's
   field inventory (§4) lists is rendered, and it equals its source read for a seeded world
   whose correct values are known in advance. On every grade surface this includes:
   - the teacher's rubric level in their own words
   - each grader's confidence
   - the final confidence and what it is based on
   - whether the teacher confirmed the grade

   The blind sample shows none of the AI's judgement.
3. **The complete teacher walk still works.** Both the recorded (no-network) walk and the paid
   live walk pass on the rebuilt screens. That covers class → test → papers → run → blind
   sample → review → results → downloads, plus the PS9 parking drill, at 1280×720 and, for the
   steps marked in delta §8, at 390×844.
4. **The rebuild breaks no promise the existing suites hold.** Every B.1 constraint and every
   clause in delta §6 has a case that goes red if it is broken.

**New requirement surface:**
- FR-UI-62…101
- NFR-UI-09…14
- FR-CONSOLE-106…110
- FR-CONF-42
- FR-GRADE-26
- FR-HELP-10

**Amended requirements:** FR-UI-02, FR-UI-09, FR-UI-10, FR-UI-14, FR-UI-24, FR-UI-36.

**Contract surface:**
- CT-UI-16…23
- CT-CONSOLE-67…69
- CT-AGG-25
- CT-CONF-28
- CT-GRADE-25

Everything else the delta cites is consumed through the existing suites (§4.2, §7a).

---

## 1. Risk register

Severity reflects what a teacher or a school loses. Grades are student records: a wrong value
on screen is acted on, so silent wrongness ranks highest.

| Risk | Where | Failure imagined concretely | Blast radius | Reversible | Detectable | Sev | Depth | Clause |
|---|---|---|---|---|---|---|---|---|
| RK-1 | FR-UI-93/94, FR-CONSOLE-110 | The meter shows "High 88%" on a cell that went to review, because the UI computed its own band at 85% while routing used 0.90 (holistic). The teacher skips a grade that needed them. | every grade view, exports | yes, after the fact | **silent** | Critical | unit + contract + browser + property | CT-AGG-25, CT-UI-21 |
| RK-2 | FR-UI-89, ADR-74 | A shared `GradeRow` component used on the blind screen leaks the AI's level, a vote dot or a red confidence bar. The blind labels are biased, so the calibration figures (R22) are wrong for the term. | validity statistics | **no**: labels already written | **silent** | Critical | browser census + adversarial | — |
| RK-3 | FR-UI-98/99, CT-UI-17/18 | An action moved into a ⋯ menu as an `<a>`, or renamed to the mockup's "Approve and publish", drops out of TC-UI-25's census and breaks the live walk's locator. A broken button ships unseen. | the live walk, ~25 suites | yes | low until a teacher clicks | Critical | census + kept-name census + live walk | CT-UI-17, CT-UI-18 |
| RK-4 | §4 field inventory | The Students table shows the Q3 cell from the *previous* run after a class switch (VI-023/156 recurring), or "Lowest confidence" reads the max. | results, class, home | yes | **silent** | High | value-by-value browser oracle | CT-CONSOLE-68/69 |
| RK-5 | FR-CONSOLE-107/108 | "Confirmed by you" overwrites the stored confidence with 1.0. The term's calibration ("of grades marked High, 96% matched") is computed on rewritten numbers. | statistics, exports | **no** once exported | silent | High | integration + property | CT-CONSOLE-68 |
| RK-6 | FR-GRADE-26, ADR-70 | Adding the confidence columns reorders or extends the marks CSV, and a school's import script misfiles marks. | schools' systems | **no** | detected late, by the school | High | byte-identical baseline | CT-GRADE-25 |
| RK-7 | FR-UI-68, CT-UI-19 | A danger confirm (Delete class, Close as unresolvable) opens without a modal backdrop. An Enter keypress from the page confirms it. | class data, parked papers | **no** | visible | High | browser per dialog | CT-UI-19 |
| RK-8 | FR-UI-95, CT-UI-20 | A later screen paints a low *score* red. The teacher reads it as low *confidence* and checks the wrong answers, or trusts the wrong ones. | trust in every grade view | yes | visible but misleading | High | static + runtime probe | CT-UI-20 |
| RK-9 | FR-CONSOLE-106, FR-UI-96 | The AI decisions lens says "Graders disagreed 17", but the list it opens has 14 rows (counts computed with a different filter). The teacher stops trusting the log. | logs | yes | visible on inspection | High | contract (count = rows) | CT-CONSOLE-67 |
| RK-10 | FR-UI-72 | Switching class keeps the other class's run, so the teacher grades or exports the wrong class. | runs, exports | partly | visible if read | High | unit decision table + browser | — |
| RK-11 | FR-UI-100, NFR-UI-09 | Results scrolls sideways at 390 px, or the header wraps at 1280 px and pushes a fold-checked block below the fold. | every route | yes | visible | Medium | census at six widths | CT-UI-22 |
| RK-12 | NFR-UI-12 | AI decisions freezes at the whole-term scope (10,000 answers). | logs | yes | visible | Medium | perf scenario | — |
| RK-13 | NFR-UI-10 | A bundled font or illustration is fetched from a CDN, and the console renders broken in an offline school. | every route | yes | visible offline only | Medium | offline run | — |
| RK-14 | FR-UI-62…67 | Style drift: an off-token value, a second primary, a sub-3:1 input border. | look and accessibility | yes | visible | Medium | existing probe, extended | — |
| RK-15 | FR-UI-65 | The brand constant is changed but a hard-coded "Daymark" stays in one manual or title. | copy | yes | visible | Low | single census | — |

**Depth rule.**
- **Critical** risks get cases at three rungs plus an adversarial or regression entry.
- **High** risks get a contract or integration case plus a browser case.
- **Medium** risks get one census.
- **RK-15 is Low** on purpose: one text census covers it.

---

## 2. Test strategy

### 2.1 Levels and shape

The change is mostly UI over existing reads, plus five server reads and one export. The shape is
therefore browser-heavy, with a thin, sharp server layer under it:

| Level | What runs there | Count |
|---|---|---|
| Unit (rung 1) | `confidence_band`, `resolveSelection`, the query parser, the formatting helpers, the static stylesheet and kit checks | ~12 |
| Contract (rung 1–2) | Clause suites CS-AGG-BAND, CS-CONSOLE-VIS, CS-GRADE-CONF, CS-UI-VIS | 13 clauses |
| Integration (rung 2) | Reads over a real store seeded by real `aggregate()`; the export over real reads | ~10 |
| Browser (E6, rung 3) | A real console server on a fixture world, driven by Playwright (Edge channel). Censuses per route and width. | ~50 |
| E2E (rung 4) | The recorded walk (RecordedFixtureProvider, no network) and the paid live walk (OpenRouter) | 4 |

### 2.2 Mock-vs-real policy

- **The browser tier runs against a real console process** started from this checkout on a
  seeded fixture world. Its only double is `RecordedFixtureProvider` at the provider seam
  (CT-PROV-10/15), which CT-PROV-02's existing conformance suite holds to the real providers.
  **No browser case stubs the console's API**, because the field-inventory oracle (§4 of the
  delta) is "equals the real read".
- **One named exception: TC-UI-92.** It intercepts one read and serves a deliberately
  inconsistent `confidence_band`, to prove that the UI holds no threshold of its own (CT-UI-21).
  A real server would never send such data, so only a double can test this non-promise.
- **Real counterpart for every double:**
  - The fixture provider is paired with **TC-E2E-24**, the live OpenRouter walk.
  - The seeded worlds are paired with **TC-E2E-23**, where the world is produced by the
    pipeline itself, not by seeding.

### 2.3 Oracles

| Class | Oracle |
|---|---|
| Field inventory (TC-UI-113 and the per-screen cases) | **Exact value from the source read**, fetched in the same test from the same server: the API is the reference and the screen must equal it. For the seeded VIS world (§2.4), the expected values are also **hand-written constants**, so a read and screen that are wrong together are still caught. |
| Action effects (TC-UI-99) | The effect type of delta §5: route = `location.hash`; dialog = `dialog[open]` focused; API = the recorded request **and** the FR-UI-24 toast inside the viewport **and** the named state change, re-read from the API; download = the response's file type and non-empty body; view state = URL or visible-set change. |
| Bands | A decision table at the thresholds (TC-AGG-38), plus a property over every aggregated cell (TC-AGG-39). |
| Colour | The token table: computed RGB compared with the token values. |
| Budgets | The delta's numbers (NFR-UI-09), measured with `getBoundingClientRect` and `scrollHeight`. |
| Exports | A byte-identical golden file for the marks CSV (TC-REG-03's baseline); a column list plus values equal to the read for the confidence CSV. |
| Live walk | Delta §8's "Must see" texts, as exact strings or patterns, plus the downloaded files compared with the screen. |

### 2.4 Test data

- **VIS world** (`tests/support/visual_world.py`, new in story T1). It extends the ENG7 clarity
  world. **Every case of the delta happens in it at least once**, with hand-computed expected
  values:
  - four students, plus a fifth with no paper
  - Q1 (atomic, 2 aspects), Q2 (holistic), Q3 (atomic)
  - one cell at each band boundary: confidence 0.80 atomic → High; 0.7999 atomic → Medium;
    0.89 holistic → Medium; 0.90 holistic → High; 0.5999 → Low; 0.60 → Medium; null → "—"
  - one Jev-final cell (gate 0.91)
  - one 2-of-3 disagreement (votes Partial/Clear/Partial, confidences 0.88/0.64/0.81, final 0.58,
    the mockups' Amara case)
  - one cell the teacher accepted and one they changed, each with a pre-review confidence
  - one `<unresolved>` reading in a quote
  - one provisional total with a range
  - two runs, so a stale-run leak is visible
  - the package's grade names "pass" / "fail"
- **PS9 parking world.** The existing world (`eng7_console.py` / PS9 helpers): 3 ready and
  3 parked, one per reason.
- **Scale world** (story T9). 10,000 answers: 250 students × 40 criteria, synthetic, generated
  by a seeded factory. It is used only by TC-UI-106.
- **Consent.** Every world is `synthetic`. TC-CONSOLE-128 adds one `real` class to prove the
  AI decisions read applies no consent filter.
- **The live walk** uses the shipped sample PDFs and `.env-dev`'s key. The key is never echoed,
  logged or committed.

### 2.5 Environments

- **Laptop, every push** (`./scripts/test.sh`): units, contract suites, integration, and the
  static colour and kit checks.
- **Laptop, browser tier** (`pytest -q tests/browser/spa`): needs Playwright with the Edge
  channel. Windows only (memory: Windows-only suite seams).
- **Offline run** (TC-UI-104): the browser tier re-run with the network adapter disabled, or
  with every request outside `127.0.0.1` blocked by the browser context.
- **Paid** (TC-E2E-24): the one local command in `05-console-teacher-walk.md`, run before any
  release and before this work is called accepted (CLAUDE.md "A large change earns live
  acceptance").

### 2.6 Determinism and flake policy

- **Clock.** The clock is frozen through the console's injectable clock (`tests/support/clock.py`).
  `DateText` is tested with a fixed time zone (`Europe/London`) and locale (`en-GB`) set on the
  browser context.
- **Motion.** Animations are disabled with `prefers-reduced-motion` in every browser case
  except TC-UI-107.
- **Waits.** Every wait is on an explicit condition (a request finished, an element visible).
  There are no sleeps.
- **The live walk is non-deterministic in grades.** Its assertions are therefore structural:
  each "Must see" text is present, totals equal the downloaded CSV, and the confidence CSV
  equals the screen. Exact marks are never asserted (CT-PROV's reproducibility non-promise).
- **A flaky browser case is quarantined only with an issue.** It is never retried silently.

### 2.7 Tooling

- **Frameworks:** pytest and Playwright, as in the existing `tests/browser/spa` suites. No new
  framework.
- **Shared driver:** the censuses reuse `tests/support/console_browser.py` and
  `clarity_browser.py`.
- **New helpers:**
  - `tests/support/visual_census.py` holds the route × width loop, the action inventory as data
    (transcribed from delta §5) and the token table.
  - `tools/ui_visual_walk.py` (WP-22) records screenshots and metrics for the human review.
    It is an artefact, not an assertion.
- **Marks and markers:**
  - `-m "not live"` is the default.
  - The paid walk is `AEH_LIVE_ACCEPTANCE=1 … -m live`.
  - Red-by-design cases carry `@pytest.mark.writtenahead` plus a `WRITTEN_AHEAD_BLOCKERS` entry
    (CLAUDE.md).

### 2.8 Contract-verification policy

1. **The provider side runs the clause suite** on every change:
   - CS-AGG-BAND in `tests/contract/agg/`
   - CS-CONSOLE-VIS in `tests/contract/console/`
   - CS-GRADE-CONF in `tests/contract/grade/`
   - CS-UI-VIS in `tests/browser/spa/contract/`
2. **Doubles meet the same clauses.** The fixture provider is already bound by CT-PROV-02. The
   one API double (TC-UI-92) is not a stand-in for the console; it is an adversarial input, and
   it says so.
3. **Every `Requires` edge becomes one pairwise case at rung 2 or higher:**

   | Edge | Clause relied on | Case |
   |---|---|---|
   | M-UI → M-CONSOLE | CT-CONSOLE-67 | TC-UI-96 |
   | M-UI → M-CONSOLE | CT-CONSOLE-68 | TC-UI-113 |
   | M-UI → M-CONSOLE | CT-CONSOLE-69 | TC-UI-97 |
   | M-CONSOLE → M-AGG | CT-AGG-25 | TC-CONSOLE-132 |
   | M-GRADE → M-CONSOLE | CT-CONSOLE-68 | TC-GRADE-28 |
   | M-CONSOLE, M-UI → M-CONF | CT-CONF-28 | TC-CONF-50 |

4. **Blast-radius rule:** a change to a module re-runs its clause suite plus every suite named
   for its consumers (§4.2).
5. **A red clause suite is a design conversation, not a test to update.** That applies above
   all to CT-AGG-25 (RK-1) and CT-GRADE-25 (RK-6).

### 2.9 Entry and exit criteria

**Entry, per story:**
- Its WP code story is merged, or its test story is written ahead (§6).
- The VIS world exists (T1).

**Exit, for the rebuild:**
1. `./scripts/test.sh` is green, shown bare.
2. `pytest -q` (no marker filter) is reported in full, with every red listed.
3. 100% of P0 cases pass.
4. Every clause in §5 has a passing case.
5. No Critical or High defect is open.
6. TC-E2E-24 has passed once, with its actual result reported. A missing key or browser counts
   as *not run*, never as a pass.
7. The WP-22 walk is re-scored against `visual-issues.md`.

**Priorities:**
- **P0:** every case on a Critical or High risk, the action and kept-name censuses, and both E2E
  walks.
- **P1:** the screen-layout cases.
- **P2:** budgets, motion and perf.

---

## 3. Test cases

The format follows the clarity plan. Each case gives:
- the claim it verifies (in the title)
- the requirements and clauses it covers (in brackets)
- its level and priority
- its input
- the expected result
- its oracle

The routes are the 24 routes of CT-UI-16. Widths are 1440×900 unless stated otherwise.

### 3.1 Design system and brand (M-UI)

- **TC-UI-56: every rendered value is a token** (FR-UI-62).
  - **Level / priority:** browser, P1.
  - **Input:** every route on the VIS world.
  - **Expected:**
    - Extend TC-UI-04's `_STYLE_PROBE` to the new categories: `fontWeight`, `lineHeight` and
      the new `space`, `radius` and `shadow` steps.
    - Every visible element's colour, background, border colours, padding, gap, font size,
      font weight, radius and box shadow equals a value in `tokens.json`.
    - Static half: `tokens.json` defines every token B.3 names, including `conf*`, `lv0…lv3`
      (each with Bg/Ink/Solid), `disagree`, `scrim`, `brandDisabled`, `chart1…6` and the
      `duration` tokens.
    - The old space names `xs`…`xl` resolve to the same pixel values as before.
  - **Oracle:** the token table.
  - **Negative:** a fixture route injects `padding: 13px`; the probe must report that element.
    This proves the probe can fail.
- **TC-UI-57: contrast** (FR-UI-63).
  - **Level / priority:** static and browser, P0.
  - **Expected:**
    - Text: every text node is at least 4.5:1 against its composited background on every
      route.
    - Non-text: input borders, the focus ring and status-dot boundaries are at least 3:1
      against `surface`.
    - The TC-UI-20 pair keys still exist.
  - **Boundary:** a `lineStrong` value at exactly 3.0:1 passes; 2.99:1 fails (unit test on the
    contrast function).
- **TC-UI-58: type** (FR-UI-64).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - Every `@font-face` URL is same-origin, and the licence files are present in
      `ui/src/fonts/`.
    - Every computed font size is on the scale (12, 14, 16, 18, 20, 24, 30 or 36 px). There is
      no 13.6 px.
    - Table cells holding numbers use `font-variant-numeric: tabular-nums`.
    - No paragraph is wider than 72ch, measured as width ÷ the width of "0".
      `.grade-footer` (R66) is exempt: a one-line record, user decision 2026-12-11.
- **TC-UI-59: brand** (FR-UI-65).
  - **Level / priority:** static and browser, P2.
  - **Expected:**
    - `<title>` is "Daymark — grading console".
    - The favicon links exist at 16, 32 and 180 px and are same-origin.
    - The top-bar brand link goes to `#/`.
    - The six empty-state SVGs are each 4 KB or less and contain no hex colours (only
      `currentColor` or `var(`).
  - **Metamorphic:** build with the `brand.ts` name set to `Testmark`. The visible text then
    contains "Testmark" wherever "Daymark" was, and "Daymark" appears nowhere.

### 3.2 Component kit (M-UI)

- **TC-UI-60: one kit** (FR-UI-66).
  - **Level / priority:** static, P2.
  - **Expected:**
    - No file under `ui/src/screens/` imports from outside `components/ui/`, `components/` or
      React.
    - No screen stylesheet contains a literal colour, px value or shadow.
    - The semantic classes the tests read (`button`, `button-primary`, `span.badge`, `.toast`,
      `.toast-host`, `li.result-row`, `tr.job-row`, `aside.help-panel`, `.grade-footer`) each
      still render on at least one route.
- **TC-UI-61: one primary per region, and a disabled primary shows its reason** (FR-UI-67).
  - **Level / priority:** browser census, P0.
  - **Expected:**
    - On every route, every region has at most one visible `.button-primary`. A **region** is
      the nearest of `main`, `section`, `article`, `aside`, `dialog`, `form`, `li` or `tr`
      enclosing the control — so a review card or a table row is its own region. That is what
      makes the review queue's per-item Accept (FR-UI-90) and the questions table's per-row
      Accept (FR-UI-97) one primary each, rather than eight in `main`.
    - Every disabled primary has the primary shape (background `brandDisabled`).
    - Every disabled primary has an `aria-describedby` that points to non-empty visible text
      directly below it.
    - Button heights are 32, 40 or 48 px. At 390 px wide every button is at least 44 px tall.
  - **Negative:** on the Review draft screen with one question open, Approve is disabled and
    its reason reads "Answer 1 more question first" (the text comes from `vocabulary.ts`).
- **TC-UI-62: every confirmation is modal** (FR-UI-68, CT-UI-19).
  - **Level / priority:** browser, P0.
  - **Input:** every confirmation trigger in delta §5 marked "D→A" — about 20, the same list as
    the existing dialog tests.
  - **Expected:**
    - `dialog[open]` exists, and `matches(':modal')` is true.
    - The backdrop's computed colour is the `scrim` token.
    - `document.activeElement` is inside the dialog.
    - Tab from the last control wraps to the first.
    - Esc closes the dialog, and focus returns to the trigger.
    - The confirm button's name equals the action name.
    - The danger variant's text names the consequence.
    - No confirmation card renders inside `main` after the content.
  - **Adversarial (RK-7):** with the Delete-class dialog open, pressing Enter on the page behind
    deletes nothing. Re-read `/api/v1/context` to confirm.
- **TC-UI-63: overflow menus** (FR-UI-69, CT-UI-18).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - Every `[aria-haspopup=menu]` sets `aria-expanded`.
    - ↓/↑ move through the items, Esc closes the menu and focus returns to the trigger.
    - Every `[role=menuitem]` is a `button.button`.
    - Destructive items come last, after a divider.
    - TC-UI-25's census, re-run, counts the menu items: the number of actions found equals
      `controls_payload()` for the route.
    - Row actions are in the last column, right-aligned: on every row, the trigger's right
      edge is within 1 px of the same value.
- **TC-UI-64: formatting helpers and the text census** (FR-UI-70).
  - **Level / priority:** unit and browser, P1.
  - **Unit cases, with boundaries:**

    | Call | Expected |
    |---|---|
    | `MoneyText(0)` | "$0.00" |
    | `MoneyText(0.004)` | "< $0.01" |
    | `MoneyText(0.005)` | "$0.01" |
    | `MoneyText(0.35)` | "$0.35" |
    | `MoneyText(1234.5)` | "$1,234.50" |
    | `DateText("2026-12-09T20:38:57Z")` in `Europe/London` | "9 Dec 2026, 20:38" |
    | the same date in `Asia/Kolkata` | "10 Dec 2026, 02:08" |
    | `Plural(0,"point")` | "0 points" |
    | `Plural(1,"point")` | "1 point" |
    | `Plural(2,"point")` | "2 points" |

  - **Census:** no route's visible text matches `\(s\)`, `\d\.\d{6} USD` or
    `\b\d{4}-\d{2}-\d{2}\b`.
  - **Regression:** this census covers VI-015, VI-016 and VI-017.

### 3.3 App shell (M-UI)

- **TC-UI-65: the top bar** (FR-UI-71, FR-UI-10, CT-UI-22).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - At 1024, 1280 and 1440 px, on every route, the top bar is 64 px tall or less and its
      children sit on one line (every child has the same `offsetTop`).
    - The status pill of each segment is a descendant of that segment.
    - The job indicator shows "1 job running" while a job runs, links to `#/jobs`, and is
      absent when no job runs.
    - The overflow menu holds Settings, System status, Logs and About.
    - Each `#switcher-*` select exists inside its segment's popover and keeps its label.
- **TC-UI-66: `resolveSelection` decision table** (FR-UI-72).
  - **Level / priority:** unit, P0.
  - **Cases** (classes A and B; packages pA (class A) and pB (class B); runs rA1 < rA2 for A,
    rB1 for B):

    | Choice | Expected |
    |---|---|
    | class B | test pB, run rB1 |
    | class A | test pA, run rA2 (the newest) |
    | class A while run rB1 is selected | rB1 is never returned |
    | a class with no package | test null, run null |
    | a package with an open draft | test label "pA · Draft" |
    | an unknown class id | the previous selection is unchanged |

  - **Property:** the function is pure. The same input gives deep-equal output, and the input
    is not mutated.
- **TC-UI-67: switching class keeps the context consistent** (FR-UI-72).
  - **Level / priority:** browser, P0.
  - **Regression:** VI-023 and VI-156.
  - **Input:** the VIS world plus the PS9 world. Choose `ps9-class` in the Class segment.
  - **Expected:**
    - The Test segment shows PS9-FORCES-01 and the Run segment a PS9 run.
    - On `/papers`, `#papers-version` lists only PS9 versions.
    - On `/results`, every student name is from the PS9 roster.
    - Switching back restores ENG7.
  - **Oracle:** `/api/v1/context` plus the roster.
- **TC-UI-68: the sidebar** (FR-UI-73).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - The sidebar's item list (text and order) is identical on all 24 routes.
    - The order is: Home; Grading day (8 stages); Records (Results, Past tests, Test &
      rubrics); Operations (Parked, Issues, Jobs, Logs); footer (Settings, System status,
      Manuals & help).
    - Every item's y position is the same on every route, within 1 px.
    - The current route's item has the active fill, the left bar and weight 600. Exactly one
      item is active.
    - Operations is collapsed on first load.
    - Count badges match the source: Parked equals `/api/v1/parked` length (3 on PS9), Issues
      equals the open issues, Review equals the review-queue length. A count of 0 shows no
      badge.
    - `nav[aria-label="Console navigation"]`, the "Screens"/"More" lists and
      `ol[aria-label="The eight stages"]` all exist.
- **TC-UI-69: page widths and alignment** (FR-UI-74).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - Every route declares `data-width` as `narrow`, `default` or `wide`, and its container's
      max width is 720, 1040 or 1280 px to match.
    - The `main h1` left edge is the same x on all 24 routes, within 1 px.
    - Breadcrumbs appear on `/results/students/{id}` ("Results › Amara Okafor") and on
      `/package/review` and `/package/edit` ("Test package › …"). Each breadcrumb link
      navigates.
  - **Regression:** VI-010, VI-104 (the Monitor screen keeps the same x while running and
    after it finishes).
- **TC-UI-70: Help drawer and mobile navigation** (FR-UI-75).
  - **Level / priority:** browser, P1.
  - **Help drawer:**
    - Help opens a drawer 400 px wide with a backdrop, and focus moves into it.
    - Esc closes it, and so does ✕ (accessible name "Close"). Focus returns to the Help
      button.
    - `aside.help-panel` and `button.help-button` are kept.
  - **At 390 px:**
    - A hamburger (an `aria-label`ed button) opens a left drawer holding the sidebar's items.
    - The top bar shows the mark, the class segment and Help only.
    - The `main h1` top is 72 px or less.

### 3.4 Home (M-UI)

- **TC-UI-71: the home dashboard** (FR-UI-76, FR-UI-02).
  - **Level / priority:** browser, P0.
  - **Input:** the VIS world in four states: empty data folder; class only; test published; run
    finished.
  - **Expected, per state:**
    - The order is PageHeader → hero → impact (only when `/api/v1/impact` is non-empty) →
      FlowGraph → tiles → activity.
    - `p.wizard-next` names the next stage from `derivation.ts`.
    - The hero holds exactly one `.button-primary`, whose name is the stage's action (e.g.
      empty folder → "Set up a class"). It is the only primary above the fold.
    - The tiles equal the sources: Students = roster length; Papers read = read count;
      Graded = graded count, with the provisional count in brackets; Needs you = review-queue
      length + parked count.
    - Activity lists the newest 5 `/api/v1/logs` events, in order.
    - Page height ≤ 1.3 × 900 px.
    - The "Go to" card is gone.
- **TC-UI-72: the flow graph** (FR-UI-77, FR-UI-09).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - **Structure:** `ol[aria-label="The eight stages"] > li.stage` occurs 8 times. Each `li`
      holds `a.stage-row[aria-label^="Stage N:"]`, `span.badge`, `span.stage-detail` and
      `span.stage-action`, as before.
    - **Placement:** stages 1 and 2–4 sit in different grid rows of the Prepare column, and
      stage 5's column is after both. Only the edges `svg` is `aria-hidden`.
    - **State table** (one VIS-world state per row):
      - Not started → dashed edge.
      - Done → teal check, and the stage offers **no action** (regression VI-042: a Done
        stage 4 has no "Review and approve").
      - Queued → clock glyph, not pause.
      - Blocked → warning icon plus a reason tooltip.
      - Running → animated ring, still while reduced motion is on.
      - Current → raised, with the "You are here" flag. Exactly one stage is current.
    - **Responsive:** at 1023 px the graph runs top to bottom (stage 5's y is greater than
      stage 4's); at 639 px it is a single vertical list.
    - **Derivation:** TC-REQ-137 is unchanged and green.

### 3.5 Screens (M-UI)

Each case checks the screen's layout contract on the VIS world. Its information is checked
value by value in TC-UI-113, and its controls in TC-UI-98/99.

- **TC-UI-73: Set up a class** (FR-UI-78).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - The class list and the detail panel are side by side.
    - The detail is a table with the columns Student, Paper, Lowest confidence and ⋯.
    - With 6 students there are 0 visible per-row buttons; the ⋯ menu holds Correct name and
      Take off list.
    - New class opens a `dialog[open]` holding **Class name**, **One student per line** and
      the consent ChoiceCards. `input[name=consent][value=synthetic]` exists inside the
      "made-up practice work" card, which shows a lock and "Can't be changed later".
    - Delete class is the last item of the class ⋯ menu and is styled danger.
    - Page height ≤ 1.2 screens with 2 classes.
- **TC-UI-74: package hub and import** (FR-UI-79).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - The New test ▾ menu has three items.
    - The published card shows "ENG7-READ-01", "v1", "3 questions", "8 points", the published
      date via `DateText`, and the quality badge.
    - Import opens a dialog with a dropzone; `#import-backup` and "Import the test" are kept.
    - No card says "No package's setup holds a draft".
- **TC-UI-75: marked examples** (FR-UI-80).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - A horizontal stepper with 4 steps, the current one marked.
    - **Skip this step** sits in the step footer, with its cost stated in the same view, as a
      sentence from `vocabulary.ts` (R62).
    - The consent control is the same ChoiceCards component as on Class: same class names,
      same DOM structure.
- **TC-UI-76: Test & rubrics** (FR-UI-81).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - The subtitle is "Your test and your rubric: the only rules the AI graders apply."
    - Each criterion is a matrix with levels as columns in ascending point order. Each cell
      shows its descriptor and a points chip.
    - The criterion names are the package's teacher names; no text matches `C_Q\d`.
    - The grade policy is a threshold bar running 0 → 8, with a marker at 6 and the labels
      "pass" and "fail" taken from the package.
- **TC-UI-77: author from documents** (FR-UI-82).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - There are two route cards.
    - After the three files are uploaded, each has a summary card (pages, words, questions
      found, warnings) equal to `/api/v1/authoring/preview`.
    - The raw text is inside a closed `details`/Disclosure.
    - **Make the draft** is disabled, with a reason, while any file is still reading, and
      enabled once all are "Understood".
    - During drafting there are four steps with elapsed time, and the current step is marked.
    - No visible text matches `authoring-[0-9a-f]{6,}`.
    - Page height ≤ 1.5 screens.
- **TC-UI-78: review the draft** (FR-UI-83).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - The checklist rail lists the open questions (n), Approved by and Passing score.
      **Approve the package** is disabled until all three are satisfied, and the rail stays
      fixed while the content scrolls.
    - Open questions come first. `#answer-value` is a single-line `input` (not a
      `textarea`) for the approver name.
    - The whole package appears once.
    - The approve summary is inside 1280×720 (TC-UI-28/29 still pass).
    - Page height ≤ 2 screens.
  - **Regression:** the summary text never matches `\. ;` (VI-082).
- **TC-UI-79: draft editor** (FR-UI-84).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - Selecting an item in the list loads it into the right pane. `#q-text-0` and
      `#q-points-0` are reachable after selecting Q1.
    - There are 8 or fewer visible buttons.
    - Moving Q2 up with the ↑ button reorders `/api/v1/authoring/draft`.
    - Remove is in ⋯ and opens a danger confirm.
    - "Save change" is present; the word "Stage" appears nowhere.
    - "Your changes (n)" increments.
    - Point fields show their stored value, not a placeholder.
    - Page height ≤ 1.5 screens.
- **TC-UI-80: load papers** (FR-UI-85).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - The three steps are in this order: `#papers-version`, `#papers-test` (once present,
      shows "Already in ✓" plus Replace), `#papers-sheets` (multiple).
    - The test paper never appears in the answer-sheet list.
    - While reading, a progress bar shows "N of 5", with values equal to the job read.
    - The student table's status pills equal the papers read: "Read", "Parked" or "No paper".
    - The row ⋯ menu holds Give to another student and Remove paper.
    - **Read the papers** occurs exactly once.
- **TC-UI-81: parked papers** (FR-UI-85, R64).
  - **Level / priority:** browser, P0.
  - **Input:** the PS9 world.
  - **Expected:**
    - There are 3 cards, each with a severity stripe and the reason's icon.
    - The scanned page opens in a lightbox; zoom in and zoom out change the image scale; Esc
      closes it.
    - Each card has exactly one primary, its reason's recommended action.
    - **Close as unresolvable** is danger-ghost and opens a danger confirm.
    - The sidebar Parked badge reads 3 and the Review badge reads the review count. The two
      never add together (R64).
    - No text matches `recorded as '`.
- **TC-UI-82: start a run** (FR-UI-86).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - There are four tiles, and the estimated-cost tile has the largest font on the page
      (`3xl` or larger). Its value equals `MoneyText(/api/v1/papers/estimate)`.
    - No visible text contains `dev-ci`.
    - **Start a new grading run** opens a modal dialog. The dialog repeats the same cost
      string and contains "The run keeps going if you close the browser."
    - **Start** is the only primary in view while the dialog is open.
    - `#run-version` is kept.
- **TC-UI-83: monitor a run** (FR-UI-87, R63).
  - **Level / priority:** browser, P0.
  - **Input:** a run in each state: running, paused, finished, stopped.
  - **Expected:**
    - The stage pipeline has 5 segments, each with a count in "grading steps" that equals the
      run read. There is a per-criterion table of judges done / total.
    - **There is no element per student.** No progress bar or row is labelled with a student
      name (R63; `test_tc_req_139_progress_honesty.py` stays green).
    - The primary is Pause while running and **Resume** while paused.
    - Stop and Cancel are in ⋯. Delete is present **only** in the stopped state.
    - No text matches `Revision \d`.
    - The container's x and width are the same in all four states.
    - In the finished state, **Mark the sample** and **Skip and see results** are inside the
      fold (TC-UI-37).
- **TC-UI-84: Jobs, Logs and Issues** (FR-UI-88).
  - **Level / priority:** browser, P1.
  - **Jobs:**
    - `tr.job-row` rows have a progress column, numbers right-aligned in tabular figures, no
      cell wrapping (each cell's height equals one line height) and no vertical rules.
    - The cost header reads "Cost".
    - The row ⋯ menu holds Details and Grade again.
  - **Logs:**
    - The tab order is AI decisions (selected by default), Run log, AI calls.
    - The Run log is a timeline. Every event has a time and an icon.
    - AI calls keeps "Copy the full record".
  - **Issues:** severity-striped rows and filter chips.
  - **Consistency (VI-224):** for one run, the "grading steps" numbers on Monitor, Jobs and
    Logs are equal.
- **TC-UI-85: the blind sample stays blind** (FR-UI-89, ADR-74).
  - **Level / priority:** browser census plus adversarial, **P0 (RK-2)**.
  - **Input:** `/review/blind` on the VIS world, for every seat drawn.
  - **Expected:**
    - **The DOM contains none** of the following:
      - an element of class `conf*`, `vd` or `lv-vote`, or any `ConfidenceMeter`
      - the text of any AI level as a *selected* or *suggested* value
      - the words "Grader", "confidence" or "AI"
      - any element whose computed colour is a `conf*` or `disagree` token value
    - The level cards are all unselected on first load.
    - The `/api/v1/blind-seats` response carries no AI field (TC-UI-45, extended to
      `confidence`, `confidence_band`, `confidence_basis` and `votes`).
    - Skip is on the left and states its cost (R62); **Finish** is the primary, on the right.
    - "Page 1 of 1" is outside the `blockquote`.
  - **Adversarial:** a test-only fixture route (as for TC-UI-56's negative case) mounts the
    shared grade-row component on the blind page with one seat. The census above must fail
    there. This proves the census can see a leak.
- **TC-UI-86: the review queue** (FR-UI-90).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - The time budget is a segmented control (15/30/60/custom).
    - Each item shows:
      - the student's full name
      - the question by its teacher name
      - "Levels from your rubric · v1"
      - VoteDots, with one dot per grader at its level
      - per grader, the level and a meter
      - the final meter with its "Based on" line
      - the evidence quote
    - **Accept** is the only primary. Change is disabled until another level is chosen.
    - The header and the first group are inside 1280×720 (TC-UI-46).
    - No text matches `C_Q`, `Jev` or `settings an`.
  - **Regression:** VI-115.
- **TC-UI-87: Results overview** (FR-UI-91).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - The four tabs are present, and Overview is selected.
    - There are five tiles. The "Confidence in the grades" tile shows the median of every
      final confidence and a distribution whose segment widths are proportional to the
      high/medium/low counts from `confidence_band`.
    - "Success metrics" shows each rubric line in scale order, its declared levels highest first, with a count and percentage per level, a stacked share bar, and how many reached the top level (a two-level line reads as its pass/fail words).
    - The grade distribution uses the labels "pass" and "fail" from the package, with counts.
    - The agreement block is in the fold (TC-UI-36).
    - Page height ≤ 1.2 screens.
  - **Regression (VI-123):** a final grade never shows a range; a provisional one shows
    "Provisional (range a–b)". Neither ever shows "confidence 0%".
- **TC-UI-88: Results students and downloads** (FR-UI-91).
  - **Level / priority:** browser, P0.
  - **Students:**
    - The columns are Student, Total, Grade, Lowest confidence, Q1…Qn and Flags.
    - Sorting by each sortable column sets `aria-sort` and orders the rows by that value.
    - Filters sit in one row (every filter control has the same `offsetTop`).
    - Q cells use `lv*` colours.
    - Flags show a badge whenever the read has a flag (regression VI-211).
  - **Downloads:**
    - Groups: Marks (Excel, CSV), Confidence (CSV), Reports, Backup.
    - `#export-revision` is a `select` whose options equal the existing versions.
    - The Review window is reachable from the ⋯ "Grading settings" menu.
- **TC-UI-89: student detail** (FR-UI-92, R66).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - The header shows the avatar, the full name, the total (font `3xl`), the grade pill, the
      final/provisional pill and "Lowest confidence" = the minimum of the student's final
      confidences.
    - ← and → move to the previous and next student in the Results sort order; the first
      student has ← disabled.
    - Per criterion, the order is:
      1. "Your rubric, <level>: <descriptor>"
      2. the quote, with one marker only (no list bullet)
      3. G1…Gn level + confidence
      4. Final meter + Based on
    - "How was this graded?" is 14 px, a tertiary link, below the score.
    - The feedback width is ≤ 72ch.
    - The VIS world's `<unresolved>` quote renders as a `.unclear` span with a tooltip; the
      text `<unresolved` never appears.
    - The `.grade-footer` is the last child of `main` and reads "Graded on your rubric: …".
  - **Regression:** VI-131.
- **TC-UI-90: Settings, Status, Help and Past tests** (FR-UI-92).
  - **Level / priority:** browser, P1.
  - **Settings:**
    - Four section tabs.
    - Each model field shows a friendly name plus an id line with a Copy button.
    - The Save/Discard bar is absent until a field changes, then present. Discard restores
      the value and hides the bar.
    - Every `#setting-<key>` is kept.
  - **Status:**
    - The health tiles' dot colours match each check's state.
    - The subtitle names the context's class and run, and never says "serves no run" while
      one is shown (regression VI-225).
  - **Help:** manual cards, width `default`.
  - **Past tests:**
    - The table rows equal the past read for the header class.
    - "All classes" widens the rows to every class.
    - There is no second class `select` on the page (VI-223).

### 3.6 Confidence on every grade (M-UI, M-CONSOLE, M-AGG, M-CONF)

- **TC-UI-91: confidence coverage census** (FR-UI-93).
  - **Level / priority:** browser census, **P0 (RK-1)**.
  - **Input:** `/results`, `/results/questions`, every `/results/students/{id}`, `/review` and
    `/logs` (AI decisions), at 1440 and 390 px.
  - **Expected:**
    - Every element that renders a grader's level (`[data-grader-level]`) has a sibling
      `ConfidenceMeter` or `ConfidenceText` in the same grader group.
    - Every final grade (`[data-final-level]`) has one too.
    - The count of meters equals the count of grader verdicts plus final cells in the source
      reads.
    - The VIS world's null-confidence cell renders "—" with title "Not recorded". The string
      "0%" appears for it nowhere.
- **TC-UI-92: the band shown is the band served; the UI has no threshold** (FR-UI-94,
  CT-UI-21).
  - **Level / priority:** browser with one intercepted read (the named exception, §2.2), P0.
  - **Expected, part 1 (real server):**
    - Each meter's word and colour class equal the cell's `confidence_band`.
    - The percentage equals `round(confidence × 100)`.
    - The "Based on" text lists the fields of `confidence_basis`.
  - **Expected, part 2 (intercepted):** serve one cell with `confidence: 0.95,
    confidence_band: "low"`. The meter shows "95%" with the word **Low** and the Low colour.
    *If the UI derives the band itself, this goes red.*
  - **Static half:** no file in `ui/src` contains the literals `0.85`, `85`, `0.6` or `60`
    next to `conf`. The band is read, never computed.
- **TC-UI-93: colour rule, static** (FR-UI-95, CT-UI-20).
  - **Level / priority:** static, P0.
  - **Expected:**
    - In the built CSS, every rule whose declarations reference a `--conf-*` variable has a
      selector inside `.conf`, `.conf-t`, `.conf-sw` or `.conf-dist` (the four components).
    - No file under `ui/src/styles/screens/` references `--conf-`.
    - Every selector containing `lvl`, `.lv`, `.vd`, `.cell` or `score` uses only `--lv*` or
      neutral tokens.
    - `--disagree` is used only by disagreement selectors.
- **TC-UI-94: colour rule, runtime probe** (FR-UI-95, CT-UI-20).
  - **Level / priority:** browser census, P0 (RK-8).
  - **Input:** the grade routes on the VIS world.
  - **Expected:**
    - For every element whose computed `color`, `background-color` or `border-color` equals a
      `conf*` token value, an ancestor is one of the four confidence components.
    - Every element inside a level chip, vote dot, score bar or Q cell has colours from `lv*`
      or neutral tokens only.
  - **Negative:** the fixture route paints a score bar `#dc2626`; the probe reports it.
- **TC-UI-95: AI decisions — structure and the decision panel** (FR-UI-96).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - The scope control has three options, and the dataset size equals `total`.
    - The map has rows = rubric parts and columns = students. Each square's outcome class
      equals `map[r][c]`.
    - Rows are grouped by rubric part. Each row shows the student, the quote (with the search
      term inside `mark`), the final level, each grader's level + confidence and the final
      confidence.
    - J/K move the selection (`aria-selected`) down and up. Enter opens the panel.
    - The panel shows "Your rubric, <level>" on top, then the steps read → G1…Gn → decision
      → your action, each step with its confidence.
    - "Open the paper" opens the lightbox, and "Change the grade" opens the dialog.
    - Raw request and reply are only inside a closed "For support" disclosure.
- **TC-UI-96: AI decisions — search, chips and lenses agree with the data** (FR-UI-96,
  CT-CONSOLE-67).
  - **Level / priority:** browser + integration, **P0 (RK-9)**.
  - **Input:** type "Q3 answers where the graders disagreed".
  - **Expected:**
    - The chips read "Question Q3" and "Graders disagreed", from `interpretation`.
    - The rows equal `/api/v1/ai-decisions?q=…`.
    - Removing the "Graders disagreed" chip re-queries and shows every Q3 answer.
    - For every lens, the badge number equals the row count the lens shows when clicked.
    - The disagreed rows for Q3 equal TC-UI-97's Disputed rows.
    - No "Save this search" or "Export results" control exists (delta §5.3: not built).
- **TC-UI-97: Grades by question** (FR-UI-97, CT-CONSOLE-69).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - The question tabs show answers, disputed and low counts equal to `/api/v1/results/questions`.
    - The distribution labels are the package's level names.
    - Each filter chip's count equals the rows shown when it is clicked.
    - Each row shows the evidence, final level, VoteDots, per-grader `ConfidenceText`, the
      final meter and the status.
    - With "Show student names" off, no roster name is in the DOM. With it on, the names
      equal the read.
    - "Your rubric" side panel equals `/api/v1/packages/test`'s levels.
    - Accept and Change on a row post `review action` and show their outcome (FR-UI-24).
    - `#/results/questions?question=Q3` deep-links to Q3.

### 3.7 Every button, every kept name (M-UI)

- **TC-UI-98: action inventory census — nothing missing, nothing unlisted** (FR-UI-98).
  - **Level / priority:** browser census, **P0 (RK-3)**.
  - **Input:**
    - Every route, with every collapsible region expanded and every ⋯ menu, tab and drawer
      opened once.
    - The VIS world, plus a stopped run (for Delete) and the PS9 world (for Parked).
  - **Expected:**
    - Collect every element matching `button, a[href], [role=button], [role=menuitem],
      [role=tab], [role=option], input, select, textarea, summary`.
    - Each control's (route, accessible name, role) matches an entry in
      `visual_census.ACTIONS` (transcribed from delta §5.1, with patterns for data-dependent
      names such as student names and "Review \d+ answers").
    - An unlisted control fails. An inventory entry not found on its route fails.
    - The report lists both.
- **TC-UI-99: every action has its declared effect** (FR-UI-98).
  - **Level / priority:** browser, data-driven over `ACTIONS`, **P0 (RK-3)**.
  - **Expected, per entry, by effect type:**

    | Type | Pass condition |
    |---|---|
    | **N** | After the click, `location.hash` equals the target route, and the target's `main h1` is visible. |
    | **D** | `dialog[open]`, `[role=menu]`, a drawer or a popover becomes visible and holds focus. Esc closes it. |
    | **A** | The action delta §5.3 names for the control is posted (checked on the network log, by action path); a toast is inside the viewport (FR-UI-24); §5.3's state re-read shows its named change; the control shows its 2 s success state. |
    | **F** | A download event fires from the export read §5.3 names, with the named suffix (`.csv`, `.xlsx`, `.pdf`, `.aehpkg`) and a body longer than 0 bytes. |
    | **V** | The URL query or the visible row/tab set changes as named, and the change reverts when the control is used again (for toggles). |
    | Clipboard | The clipboard text equals the expected payload. |

  - **Negative:**
    - Every *disabled* control in the inventory exposes a reason via `aria-describedby`.
    - Clicking a disabled control sends no request.
  - **Isolation:** each destructive entry (Delete class, Take off list, Remove paper, Close as
    unresolvable, Delete run) runs on its own fresh world copy.
- **TC-UI-100: kept names census** (FR-UI-99, CT-UI-17).
  - **Level / priority:** browser, **P0 (RK-3)**. Written first; green today and kept green.
  - **Expected:**
    - Every B.10 name and every locator string extracted from
      `tests/browser/spa/test_live_teacher_walk.py` (by AST: the `get_by_role`, `get_by_label`
      and `locator` arguments) resolves to exactly one visible element on its route.
    - None of delta §5.2's mockup labels appears as an accessible name.
- **TC-UI-109: the route census** (CT-UI-16, FR-HELP-10).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - `SPA_WALK_ROUTES` has exactly 24 entries: today's 22 plus `/results/questions` and
      `/past`.
    - Each renders a `main h1`.
    - The manuals' screen map lists all 24.
  - **Amends:** TC-CONSOLE-74's count (22 → 24) and TC-HELP-09, in the same story.

- **TC-UI-114: the test hooks exist** (FR-UI-101, CT-UI-23).
  - **Level / priority:** browser census, P0 (written ahead; T1).
  - **Expected:**
    - On the VIS world, every row of delta §4 resolves to exactly one element with its
      `data-field` on its view.
    - Every rendered grader level carries `data-grader-level` and `data-grader`, and every
      final level `data-final-level`. Their counts equal the source reads' verdicts and cells.
    - Every route's container carries `data-width`.
    - Removing the attributes (a build with hooks stripped) changes no rendered text: the
      text of `main` is identical.

### 3.8 Responsive (M-UI)

- **TC-UI-101: reflow census** (FR-UI-100, CT-UI-22).
  - **Level / priority:** browser, P0 (RK-11).
  - **Input:** 24 routes × widths 320, 390, 768, 1024, 1280 and 1440.
  - **Expected:**
    - `documentElement.scrollWidth ≤ innerWidth` everywhere.
    - Below 768 px every interactive element is at least 44 × 44 px.
    - DataTables render as stacked rows below 768 px (no `table` wider than the viewport).
  - **Regression:** VI-127.
- **TC-UI-102: phone layouts show confidence** (FR-UI-100, FR-UI-93).
  - **Level / priority:** browser at 390×844, P1.
  - **Expected:** the review-queue item and the student page match `mobile.png`'s structure:
    - the final meter
    - G1–G3 confidence, each grader on its own non-wrapping line
    - Accept as a full-width primary

    The values equal the reads.

### 3.9 Non-functional (M-UI)

- **TC-UI-103: budgets** (NFR-UI-09, CT-UI-22).
  - **Level / priority:** browser census, P2.
  - **Expected:** each NFR-UI-09 figure is measured, recorded and asserted:
    - header ≤ 64 px at 1280 px
    - Home ≤ 1.3 screens
    - Results Overview ≤ 1.2
    - Editor ≤ 1.5
    - Review draft ≤ 2
    - Class ≤ 1.2
    - Author ≤ 1.5
    - primaries per region ≤ 1
    - off-token values = 0

    The numbers go to a JSON report for WP-22's re-score.
- **TC-UI-104: offline** (NFR-UI-10).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - Re-run TC-UI-56/58/59 with the browser context blocking every host except
      `127.0.0.1`.
    - The number of blocked requests is 0, and every font is loaded
      (`document.fonts.check`).
    - The TC-UI-01b sweep is green.
- **TC-UI-105: weight and dependencies** (NFR-UI-11).
  - **Level / priority:** static, P2.
  - **Expected:**
    - The built bundle's total size is within ±30% of the weight anchor recorded in
      `tests/support/baselines.py`. The pre-rebuild anchor is `af211bd6`; the Daymark
      rebuild deliberately adds the design system, the shared kit and the per-screen
      layouts, so the budget is re-anchored to `SPA_BUNDLE_REBUILT_BASELINE_BYTES`, which
      WP-22 records from the final shipped bundle at `afa0fe04` and holds under the same
      ±30% discipline.
    - `ui/package.json` dependencies equal `DECLARED_SPA_DEPENDENCIES` (SEC-14).
- **TC-UI-106: scale** (NFR-UI-12).
  - **Level / priority:** performance, P2.
  - **Input:** the scale world.
  - **Expected, on the AI decisions view (term scope) and on grades by question:**
    - The first page renders within 1 s of the response.
    - The DOM row count stays under 3 × the page size (proof of virtualisation).
    - Scrolling 2,000 rows keeps ≥ 50 fps, measured by `requestAnimationFrame` frame gaps over
      the scroll.
  - **Boundary:** `HARNESS_UI_PAGE_SIZE=1` still works.
- **TC-UI-107: motion** (NFR-UI-13).
  - **Level / priority:** browser, P2.
  - **Expected:**
    - Every computed `transition-duration` is a `duration` token of at most 320 ms.
    - With `reducedMotion: 'reduce'`, `document.getAnimations()` is empty after the run ring
      and drawer open.
- **TC-UI-108: keyboard-only walk** (NFR-UI-14).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - Re-run TC-UI-99's A and D entries using only Tab, Shift+Tab, Enter, Space, Esc and the
      arrow keys (no mouse). Every one reaches its effect.
    - The focus ring is visible on every focused element, at 3:1 or better.
    - J/K/Enter work on both lists.

### 3.10 Amended requirements (M-UI)

- **TC-UI-110: one message tier per event** (FR-UI-14, FR-UI-24).
  - **Level / priority:** browser, P0.
  - **Expected:**
    - For each A-type entry in `ACTIONS`, exactly one of these appears: a toast, or an inline
      field error for a refusal on a field. Never a toast plus a banner carrying the same text.
    - The toast is inside the viewport at 1280×720 and at 375 px.
    - The toast never covers the next primary action (TC-LIVE-UI-02).
    - `.outcome-banner` appears only for persistent conditions, and never overlaps another
      element (no two bounding boxes intersect).
    - Loading regions show a skeleton.
    - Empty states show an illustration and an action button.
  - **Amends:** TC-UI-25's locator, from `.outcome-banner` to the toast.
- **TC-UI-111: switcher format lines in the popover** (FR-UI-36).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - Each `#switcher-*` has a non-empty `aria-describedby` target inside its popover.
    - The TC-UI-27 input census passes with the popover open.
  - **Amends:** TC-UI-27's placement check.
- **TC-UI-112: Destinations moves to the sidebar** (FR-UI-02, ADR-72).
  - **Level / priority:** browser, P1.
  - **Expected:**
    - `nav[aria-label="Destinations"]` (or the labelled group) is inside the sidebar and holds
      eight links, whose text equals TC-UI-02's expected list.
    - Home has no "Go to" card.
  - **Amends:** TC-UI-02.

### 3.11 Field inventory — every view shows the right values (M-UI ↔ M-CONSOLE)

- **TC-UI-113: the field inventory, value by value** (FR-UI-71, FR-UI-73, FR-UI-76…92,
  FR-UI-93, CT-CONSOLE-68).
  - **Level / priority:** browser + API, **P0 (RK-4)**.
  - **Input:** the VIS world. For each row of delta §4, the test reads the source API and the
    rendered element (each view's values carry `data-field="<name>"` hooks, added by the screen
    stories).
  - **Expected:**
    - Every row's rendered value equals its source after formatting: `MoneyText`, `DateText`,
      `Plural`, a percentage rounded to an integer, and student full names, never refs.
    - The VIS world's hand-computed constants match too.
    - **Stale-run check:** after switching to the older run rA1, every Results value changes to
      rA1's values. None of rA2's values remains in the DOM.
  - **Hand-computed constants for the confidence rows** (the mockups' Amara case):
    - G1 88%, G2 64%, G3 81%
    - Final 58% Low
    - Based on: "graders agreed 2 of 3 · their own confidence 64–88% · evidence quoted ·
      handwriting read 97%"
    - After Accept: "Confirmed by you" next to "58%"
  - **Data dependency:** the cases in this section take the grade words from the package
    ("pass", "fail"), never from the mockups.

### 3.12 Server reads (M-CONSOLE)

- **TC-CONSOLE-126: the AI decisions read shape and counts** (FR-CONSOLE-106, CT-CONSOLE-67).
  - **Level / priority:** contract, rung 2, P0 (written ahead).
  - **Expected:**
    - For scope ∈ {run, test, term}: `total` equals the number of graded answers in the
      scope.
    - For every lens, `lens_counts[lens]` equals the number of rows returned with `lens=` set.
    - `map` has one entry per (criterion, student) in the scope.
    - Each row has every field FR-CONSOLE-106 names, with grader confidences equal to the
      stored `self_confidence` values.
    - `cursor` paging returns disjoint pages whose union is the whole set.
  - **Boundaries:** an empty run gives `total` 0 and empty rows (no error); page size 1 works.
- **TC-CONSOLE-127: the query parser** (FR-CONSOLE-106, ADR-73).
  - **Level / priority:** unit, P1 (written ahead).
  - **Decision table:**

    | Query | `interpretation` |
    |---|---|
    | "Q3 answers where the graders disagreed" | `[question:Q3, lens:disagreed]` |
    | "low confidence Amara" | `[lens:low, student:Amara Okafor]` |
    | "Partial on uses evidence" | `[level:Partial, criterion:Uses evidence from the text]` |
    | "" | `[]` |
    | "zzz" | `[text:"zzz"]`, the plain text filter |
    | "Q9" when there is no Q9 | `[text:"Q9"]` |
    | a 1,000-character string | parsed, no error |

  - **Property:** for 200 random queries, the provider journal records 0 model calls (no
    egress, CT-PROV-15).
- **TC-CONSOLE-128: no consent filter** (FR-CONSOLE-106).
  - **Level / priority:** integration, P2.
  - **Expected:** a `real` class's answers appear in the read on equal terms with `synthetic`
    ones (the same fields and the same counts).
- **TC-CONSOLE-129: the confidence basis reproduces the stored confidence** (FR-CONSOLE-107,
  CT-CONSOLE-68).
  - **Level / priority:** property, rung 2, P0 (written ahead).
  - **Expected:**
    - For every cell aggregated by the real `aggregate()` over 300 generated verdict sets:
      recomputing M-AGG's confidence from `confidence_basis` with the configured weights
      equals the stored `confidence` (±1e-9).
    - `graders_agreed ≤ graders_total`.
    - `grader_confidence_min ≤ grader_confidence_max`.
    - `caps_fired` contains teacher text only (TC-UI-24's patterns do not match).
  - **Note (#1054):** FR-CONSOLE-107's eight fields cannot reproduce a panel's figure, so the
    basis also carries `confidence_base` (the panel's agreement before caps); the recomputation
    is `min(confidence_base, cap for each cap that fired)` over M-AGG's cap table.
  - **Amends TC-CONSOLE-117 (#1054):** the review queue now serves each item's stored
    `confidence` with its band and basis (FR-CONSOLE-107/110); TC-CONSOLE-117 asserted no
    `confidence` key and now asserts the stored figure instead.
- **TC-CONSOLE-130: Confirmed by you keeps the AI's confidence** (FR-CONSOLE-108,
  CT-CONSOLE-68).
  - **Level / priority:** integration, P0 (RK-5).
  - **Expected:**
    - Accept one cell and change another.
    - Both read `teacher_action` (`accepted` or `changed`), the teacher's name and the time.
    - `confidence_before_review` equals the confidence stored before the action.
    - The stored confidence is unchanged and never 1.0.
    - An unreviewed cell has no `teacher_action`.
  - **Adversarial:** changing a level twice keeps the *original* AI confidence.
- **TC-CONSOLE-131: grades by question equal Results** (FR-CONSOLE-109, CT-CONSOLE-69).
  - **Level / priority:** contract, rung 2, P0 (written ahead).
  - **Expected:**
    - For each question: every row's level, confidence, band and state equal the results
      read's cell for the same student and criterion.
    - The distribution counts sum to the number of answers.
    - The filter counts equal the rows each filter returns.
- **TC-CONSOLE-132: a band on every cell, from one function** (FR-CONSOLE-110, CT-AGG-25).
  - **Level / priority:** integration, rung 2, P0 (written ahead).
  - **Expected:**
    - In all five reads (results, student, review queue, results/questions, ai-decisions),
      every cell with `confidence` has `confidence_band`.
    - The same (run, student, criterion) has the same band in every read.
    - Monkeypatching `confidence_band` changes all five reads (one function, not five copies).

### 3.13 Bands follow routing (M-AGG, M-CONF)

- **TC-AGG-38: band boundaries** (FR-CONF-42, CT-AGG-25).
  - **Level / priority:** unit, **P0 (RK-1)** (written ahead).
  - **Decision table** (`low_below` = 0.60):

    | Cell | Confidence | Band |
    |---|---|---|
    | atomic | 0.80 | high |
    | atomic | 0.7999 | medium |
    | holistic | 0.90 | high |
    | holistic | 0.8999 | medium |
    | holistic | 0.85 | **medium** (the case a fixed 85% cut-off would get wrong) |
    | Jev-final, gate 0.91 | 0.91 | high |
    | any | 0.60 | medium |
    | any | 0.5999 | low |
    | any | 0.0 | low |
    | any | null | null |
    | any | 1.0 | high |

  - **Negative:** a confidence of 1.1 raises `ValueError` (never silently banded).
  - **Boundary:** a confidence of −0.1 or −0.2 bands **low** and does not raise. `aggregate`
    stores Krippendorff's α, which goes below zero on an ordinary 2-to-1 split (ordinals
    [3, 3, 0] on five bands store −0.2). A raise would crash the reads on real cells, and
    FR-CONF-42's rule is "low ⇔ confidence < the cut-off". (Corrected while writing T2, #1081.)
- **TC-AGG-39: high ⇔ met the auto threshold, for every cell** (CT-AGG-25).
  - **Level / priority:** property, rung 2, **P0 (RK-1)** (written ahead).
  - **Expected:** over 500 verdict sets aggregated by the real `aggregate()` under three
    threshold configurations (default; atomic 0.70; holistic 0.95):
    - every cell with `routing=auto` decided on confidence has band `high`
    - every `high` cell has confidence ≥ the threshold that `aggregate` used for it
  - **Metamorphic:** raising `auto_threshold_atomic` never turns a `medium` cell into `high`.
- **TC-CONF-49: the low-band knob resolves** (FR-CONF-42, CT-CONF-28).
  - **Level / priority:** unit, P1 (written ahead).
  - **Expected:**
    - The environment `HARNESS_UI_CONFIDENCE_LOW_BELOW=0.5` beats the config file's 0.55,
      which beats the default 0.60.
    - The value must satisfy 0 < v < the lowest auto threshold. 0, 0.80 and "abc" are each
      refused, with the field and the range named.
- **TC-CONF-50: Settings reports the band knob and its source** (CT-CONF-28).
  - **Level / priority:** integration + browser, P2.
  - **Expected:**
    - `/api/v1/config` returns the resolved value and its source.
    - Settings › Grading thresholds shows "Low confidence below: 60% (from the config file)".
    - Changing the knob changes the band of a cell at 0.58 on the next read, in both the read
      and the UI.

### 3.14 Exports and Help (M-GRADE, M-HELP)

- **TC-GRADE-28: the confidence CSV** (FR-GRADE-26, CT-GRADE-25).
  - **Level / priority:** integration, P0 (RK-6).
  - **Expected:**
    - The header equals FR-GRADE-26's column list, in order.
    - There is one row per student × criterion. The VIS world has 4 papered students and
      5 criteria, so 20 rows; the student with no paper has none.
    - Each row's `final_confidence`, `confidence_band`, `grader_k_*`, `teacher_action` and
      `confidence_before_review` equal the student read.
    - Unused grader columns are empty, not 0.
    - The file is UTF-8, has no formula injection (a cell starting with `=`, `+`, `-` or `@`
      is prefixed with a single quote), and has a reproducible row order.
- **TC-GRADE-29: the workbook's Confidence sheet** (FR-GRADE-26).
  - **Level / priority:** integration, P1.
  - **Expected:** the sheet's rows equal TC-GRADE-28's rows, and the workbook's existing sheets
    are unchanged.
- **TC-REG-32: the marks CSV is byte-identical** (CT-GRADE-25).
  - **Level / priority:** regression, **P0 (RK-6)**.
  - **Expected:** for the TC-REG-03 baseline run, the marks CSV bytes equal the committed
    golden file. The columns are still `_MARKS_COLUMNS` in order.
- **TC-HELP-10: the screen map lists the new routes** (FR-HELP-10).
  - **Level / priority:** unit, P1.
  - **Expected:** the manuals' screen map holds `/results/questions` and `/past`, each with a
    teacher-facing title. TC-HELP-09 passes with 24 routes.

### 3.15 Acceptance journeys — the whole walk (all modules)

- **TC-E2E-23: the recorded walk on the rebuilt console** (delta §8, FR-UI-98, FR-UI-99,
  FR-UI-76…92, FR-UI-93).
  - **Level / priority:** E2E, browser, `RecordedFixtureProvider`, no network. **P0.**
  - **Input:** the shipped sample PDFs, the existing ENG7 recordings, a fresh data folder, and
    the launcher path.
  - **Expected:** every delta §8 row passes in order, with its "Must see" texts inside 1280×720
    without scrolling. This covers rows 0, 1, 2A, 2A′, 3, 4, 5, 6, 7, 7a–7e and 8.
  - **Totals oracle:** the downloaded marks CSV's totals equal the Results screen, and the
    confidence CSV's values equal the student pages.
  - **Variant:** route 2B (import) runs as a second parametrisation.
- **TC-E2E-24: the paid live walk** (delta §8, FR-UI-99).
  - **Level / priority:** live, OpenRouter, P0. Run once before acceptance.
  - **Command:** the one in `docs/live-tests/05-console-teacher-walk.md`:
    `$env:AEH_LIVE_ACCEPTANCE="1"; .venv\Scripts\python.exe -m pytest -q
    tests/browser/spa/test_live_teacher_walk.py -m live -s`
  - **Extended to assert, structurally** (§2.6):
    - Rows 0–5 and 7 of delta §8.
    - Confidence present for every grader and final grade on one student page and on the
      review queue.
    - The confidence CSV downloads and equals that student page.
    - Every locator the walk uses resolves (CT-UI-17 in production).
  - **Result:** reported as pass, fail or **not run**, never inferred.
- **TC-E2E-25: the PS9 parking drill** (delta §8 row 4P, FR-UI-85).
  - **Level / priority:** E2E, browser, fixture world, P0.
  - **Expected:**
    - The result is 3 ready, 3 parked.
    - The sidebar badges read Parked 3, with Review kept separate.
    - Each card's lightbox works.
    - Farah Nasser → **Give it to this student** → she is graded as hers.
    - Dalia Haddad → note + **Release to scoring** → the note is recorded with the teacher's
      name and time.
    - Elif Demir → **Close as unresolvable** → danger confirm → closed.
    - The Parked badge goes 3 → 0.
- **TC-LIVE-UI-04: the phone walk** (delta §8 📱 rows, FR-UI-100).
  - **Level / priority:** browser at 390×844, fixture world, P1.
  - **Expected:** rows 1, 7 and 7b of delta §8 pass at 390 px (each "Must see" visible after at
    most one scroll), with no horizontal scroll and Accept reachable.

### 3.16 Regression entries — the audit's trust defects, pinned

Each of these is a separate permanent case, so the defect cannot return unseen.

| Case | Audit defect | Assertion | Covers |
|---|---|---|---|
| TC-REG-33 | VI-042: a Done stage still offered "Review and approve" | No `span.stage-action` text on a stage whose badge is Done | FR-UI-77 |
| TC-REG-34 | VI-123: "4–7 of 8 … Final" and "confidence 0%" on a final grade | A final grade shows no range, and no grade shows "0%" unless its confidence is exactly 0 | FR-UI-91 |
| TC-REG-35 | VI-131: raw `<unresolved>` in evidence | No route's text contains `<unresolved` or `</unresolved` | FR-UI-92 |
| TC-REG-36 | VI-115: "settings an online AI service", "Jev", "line C_Q3" | No route's text matches `settings an `, `\bJev\b` or `\bC_Q\d` | FR-UI-90 |
| TC-REG-37 | VI-031: a sticky banner cut a student row in half | No `.outcome-banner` or toast bounding box intersects a table row's | FR-UI-14 |

---

## 4. Cross-cutting suites

### 4.1 Contract clause walk (each clause → the case that fails if it is violated)

| Clause | Kind | Verifying case(s) | Would go red if… |
|---|---|---|---|
| CT-UI-16 | surface | TC-UI-109 | a route were dropped or added without the census and manuals |
| CT-UI-17 | surface | TC-UI-100, TC-E2E-24 | a kept name were renamed to the mockup's label |
| CT-UI-18 | behaviour | TC-UI-63, TC-UI-98 | a menu item were an `<a>` or `div` |
| CT-UI-19 | behaviour | TC-UI-62 | a confirm rendered inline or without focus trapping |
| CT-UI-20 | data | TC-UI-93, TC-UI-94 | any non-confidence element used a `conf*` colour |
| CT-UI-21 | behaviour | TC-UI-92 | the UI computed a band (the intercepted mismatch exposes it) |
| CT-UI-22 | perf | TC-UI-65, TC-UI-101, TC-UI-103 | the header wrapped or any route scrolled sideways |
| CT-UI-23 | surface | TC-UI-114 | a §4 value or a grader/final level lost its hook |
| CT-CONSOLE-67 | data | TC-CONSOLE-126, TC-UI-96 | a lens count diverged from its rows |
| CT-CONSOLE-68 | data | TC-CONSOLE-129, TC-CONSOLE-130, TC-UI-113 | basis, band or pre-review confidence were missing or rewritten |
| CT-CONSOLE-69 | data | TC-CONSOLE-131, TC-UI-97 | the questions read disagreed with Results |
| CT-AGG-25 | behaviour | TC-AGG-38, TC-AGG-39, TC-CONSOLE-132 | a band threshold were decoupled from routing |
| CT-CONF-28 | config | TC-CONF-49, TC-CONF-50 | the knob's precedence or reporting changed |
| CT-GRADE-25 | data | TC-GRADE-28, TC-REG-32 | the confidence CSV changed shape, or the marks CSV changed at all |

**Clause suites** (the 14 clauses run in these suites):
- CS-AGG-BAND = TC-AGG-38, TC-AGG-39
- CS-CONSOLE-VIS = TC-CONSOLE-126, TC-CONSOLE-129, TC-CONSOLE-130, TC-CONSOLE-131,
  TC-CONSOLE-132
- CS-GRADE-CONF = TC-GRADE-28, TC-REG-32
- CS-UI-VIS = TC-UI-62, TC-UI-63, TC-UI-92, TC-UI-93, TC-UI-94, TC-UI-100, TC-UI-109, TC-UI-114

**Non-promise:** CT-UI-21 ("the UI holds no threshold") is tested by TC-UI-92's intercepted
mismatch. That case proves no screen depends on a band it computes itself.

### 4.2 Cross-cutting regression sets (blast radius) and existing suites referenced

| Change to | Re-run |
|---|---|
| `M-AGG` (`confidence_band`, thresholds) | CS-AGG-BAND, CS-CONSOLE-VIS, TC-UI-91, TC-UI-92, TC-GRADE-28, plus the existing CT-AGG suites |
| `M-CONSOLE` reads | CS-CONSOLE-VIS, TC-UI-95, TC-UI-96, TC-UI-97, TC-UI-113, TC-GRADE-28, plus the clarity plan's TC-UI-24/25/27 |
| `M-GRADE` exports | CS-GRADE-CONF, TC-REG-03 |
| `M-CONF` | TC-CONF-49, TC-CONF-50, TC-AGG-39 |
| `M-UI` any screen | TC-UI-56, TC-UI-98, TC-UI-99, TC-UI-100, TC-UI-101, TC-UI-110, TC-UI-113, the existing `tests/browser/spa` suites, TC-E2E-23 |
| `ui/src/design/tokens.json` or `app.css` | TC-UI-56, TC-UI-57, TC-UI-93, TC-UI-94, TC-UI-103 |
| Anything on the walk's path | TC-E2E-23 on every push to the branch; TC-E2E-24 before acceptance |

**Existing suites that must stay green unchanged:** TC-UI-04, TC-UI-05, TC-UI-20, TC-UI-28, TC-UI-29, TC-UI-36, TC-UI-37, TC-UI-45, TC-UI-46, TC-LIVE-UI-01, TC-LIVE-UI-02, TC-LIVE-UI-03, SEC-14 and
TC-REQ-137; TC-REQ-139 (`test_tc_req_139_progress_honesty.py`);
TC-CONSOLE-77; TC-UI-01b; `test_spa_rebuild.py`.

**Existing suites amended in the stories named in §6:** TC-UI-02, TC-UI-25, TC-UI-27,
TC-CONSOLE-74, TC-HELP-09.

### 4.3 Property suites

TC-UI-66 (purity), TC-CONSOLE-127 (no egress), TC-CONSOLE-129 (basis reproduces confidence)
and TC-AGG-39 (high ⇔ auto). Seeds are fixed, and a failing seed is printed and added as an
example.

### 4.4 Security

- TC-GRADE-28's formula-injection check.
- TC-CONSOLE-127's no-egress property.
- TC-UI-104 (no external origin).
- TC-UI-96: the search box input is rendered back as text, never as HTML. A query of
  `<img src=x onerror=…>` produces a chip with that literal text, and no `img` element appears.

The API key never appears in any screenshot or DOM. This is checked by scanning TC-E2E-24's
recorded DOM snapshots for the key's first 8 characters, without printing them.

### 4.5 Performance

TC-UI-106 is the only threshold case. TC-UI-103 records page heights. Start-up and request
latency are unchanged by this delta and are not re-tested.

### 4.6 Suites skipped, deliberately

- **Visual pixel diffing.** Screenshots differ legitimately as copy and data change. The
  budgets (TC-UI-103), the token probe (TC-UI-56) and WP-22's human re-score carry the "looks
  right" claim instead.
- **Cross-browser** (Firefox, Safari). The deployment target is Edge or Chrome on the
  staff-room machine (rebuild plan context). A Chromium-only suite is a decision, recorded here.
- **Dark mode.** Not shipped (delta Q4). TC-UI-56 only checks that its tokens exist.
- **Load and soak** on the console server. The reads are paged and local, and TC-UI-106 covers
  the scale that matters.

---

## 5. Requirements traceability matrix

| Requirement | Cases |
|---|---|
| FR-UI-62 | TC-UI-56 |
| FR-UI-63 | TC-UI-57 |
| FR-UI-64 | TC-UI-58 |
| FR-UI-65 | TC-UI-59 |
| FR-UI-66 | TC-UI-60 |
| FR-UI-67 | TC-UI-61 |
| FR-UI-68 | TC-UI-62 |
| FR-UI-69 | TC-UI-63 |
| FR-UI-70 | TC-UI-64 |
| FR-UI-71 | TC-UI-65, TC-UI-113 |
| FR-UI-72 | TC-UI-66, TC-UI-67, TC-UI-116 |
| FR-UI-73 | TC-UI-68, TC-UI-113 |
| FR-UI-74 | TC-UI-69 |
| FR-UI-75 | TC-UI-70 |
| FR-UI-76 | TC-UI-71, TC-UI-113 |
| FR-UI-77 | TC-UI-72, TC-REG-33 |
| FR-UI-78 | TC-UI-73, TC-UI-113 |
| FR-UI-79 | TC-UI-74, TC-UI-113 |
| FR-UI-80 | TC-UI-75 |
| FR-UI-81 | TC-UI-76, TC-UI-113 |
| FR-UI-82 | TC-UI-77, TC-UI-113 |
| FR-UI-83 | TC-UI-78, TC-UI-113 |
| FR-UI-84 | TC-UI-79 |
| FR-UI-85 | TC-UI-80, TC-UI-81, TC-E2E-25, TC-UI-113 |
| FR-UI-86 | TC-UI-82, TC-UI-113 |
| FR-UI-87 | TC-UI-83, TC-UI-113 |
| FR-UI-88 | TC-UI-84, TC-UI-113 |
| FR-UI-89 | TC-UI-85 |
| FR-UI-90 | TC-UI-86, TC-REG-36, TC-UI-113 |
| FR-UI-91 | TC-UI-87, TC-UI-88, TC-REG-34, TC-UI-113 |
| FR-UI-92 | TC-UI-89, TC-UI-90, TC-REG-35, TC-UI-113 |
| FR-UI-93 | TC-UI-91, TC-UI-102, TC-UI-113, TC-E2E-23 |
| FR-UI-94 | TC-UI-92 |
| FR-UI-95 | TC-UI-93, TC-UI-94 |
| FR-UI-96 | TC-UI-95, TC-UI-96 |
| FR-UI-97 | TC-UI-97 |
| FR-UI-98 | TC-UI-98, TC-UI-99, TC-E2E-23 |
| FR-UI-99 | TC-UI-100, TC-E2E-23, TC-E2E-24 |
| FR-UI-100 | TC-UI-101, TC-UI-102, TC-LIVE-UI-04 |
| FR-UI-101 | TC-UI-114 |
| NFR-UI-09 | TC-UI-103 |
| NFR-UI-10 | TC-UI-104 |
| NFR-UI-11 | TC-UI-105 |
| NFR-UI-12 | TC-UI-106 |
| NFR-UI-13 | TC-UI-107 |
| NFR-UI-14 | TC-UI-108 |
| FR-CONSOLE-106 | TC-CONSOLE-126, TC-CONSOLE-127, TC-CONSOLE-128 |
| FR-CONSOLE-107 | TC-CONSOLE-129 |
| FR-CONSOLE-108 | TC-CONSOLE-130 |
| FR-CONSOLE-109 | TC-CONSOLE-131 |
| FR-CONSOLE-110 | TC-CONSOLE-132 |
| FR-CONF-42 | TC-AGG-38, TC-CONF-49 |
| FR-GRADE-26 | TC-GRADE-28, TC-GRADE-29 |
| FR-HELP-10 | TC-HELP-10, TC-UI-109 |
| FR-UI-02 (amended) | TC-UI-71, TC-UI-112 |
| FR-UI-09 (amended) | TC-UI-72 |
| FR-UI-10 (amended) | TC-UI-65 |
| FR-UI-14 (amended) | TC-UI-110, TC-REG-37 |
| FR-UI-24 (amended) | TC-UI-110 |
| FR-UI-36 (amended) | TC-UI-111 |

The contract matrix is §4.1. **All 14 clauses have a verifying case, and every `Requires` edge
has a rung-2+ pair case (§2.8).**

---

## 6. §8.2 — test-story table

"Ahead" means written ahead of implementation: red by design, with
`@pytest.mark.writtenahead` and a `WRITTEN_AHEAD_BLOCKERS` entry. When the implementing story
closes, the marker is removed and the test kept. A `yes` story carries no dependency. The code
stories are the rebuild plan's WP-01…22, plus three server stories from the delta:
- **S1:** `confidence_band` and the knob (FR-CONSOLE-110, FR-CONF-42)
- **S2:** the reads (FR-CONSOLE-106…109)
- **S3:** the confidence export (FR-GRADE-26)

| Story | Title | Covers | Level | Depends on | Ahead |
|---|---|---|---|---|---|
| T1 | VIS world, visual census helpers (routes × widths, ACTIONS from delta §5.1/§5.3, token table) and the hook census | TC-UI-114, TC-UI-113 (fixture half), TC-UI-98 (inventory data) | artifact + browser | — | **yes** |
| T2 | Clause suite CS-AGG-BAND | TC-AGG-38, TC-AGG-39 | contract | — | **yes** |
| T3 | Clause suite CS-CONSOLE-VIS | TC-CONSOLE-126, TC-CONSOLE-129, TC-CONSOLE-130, TC-CONSOLE-131, TC-CONSOLE-132 | contract | — | **yes** |
| T4 | Clause suite CS-GRADE-CONF and the marks baseline | TC-GRADE-28, TC-REG-32 | contract + regression | — | **yes** |
| T5 | Kept-names and route census (guards land before any screen moves) | TC-UI-100, TC-UI-109, TC-HELP-10 | browser | — | no (green today, kept green) |
| T6 | Band knob and AI-decisions parser units | TC-CONF-49, TC-CONF-50, TC-CONSOLE-127, TC-CONSOLE-128 | unit + integration | S1, S2 | no |
| T7 | Tokens, contrast, type, brand, offline, weight | TC-UI-56, TC-UI-57, TC-UI-58, TC-UI-59, TC-UI-104, TC-UI-105 | static + browser | WP-01, WP-02 | no |
| T8 | Kit: kit rule, primaries, dialogs, menus, formatting, message tiers | TC-UI-60, TC-UI-61, TC-UI-62, TC-UI-63, TC-UI-64, TC-UI-110, TC-REG-37 | unit + browser | WP-03, T1 | no |
| T9 | Shell: top bar, selection, sidebar, widths, drawers, popovers, Destinations | TC-UI-65, TC-UI-66, TC-UI-67, TC-UI-68, TC-UI-69, TC-UI-70, TC-UI-111, TC-UI-112 | unit + browser | WP-04, T1 | no |
| T10 | Home and flow graph | TC-UI-71, TC-UI-72, TC-REG-33 | browser | WP-05, T1 | no |
| T11 | Setup screens: class, package hub, examples, test & rubrics, author, review draft, editor | TC-UI-73, TC-UI-74, TC-UI-75, TC-UI-76, TC-UI-77, TC-UI-78, TC-UI-79 | browser | WP-06, WP-07, WP-08, WP-09, WP-10, WP-11, T1 | no |
| T12 | Papers, parked, run, monitor, jobs/logs/issues | TC-UI-80, TC-UI-81, TC-UI-82, TC-UI-83, TC-UI-84, TC-E2E-25 | browser + E2E | WP-12, WP-14, WP-15, WP-16, T1 | no |
| T13 | Blind sample stays blind (census + adversarial) | TC-UI-85 | browser | WP-17, T1 | no |
| T14 | Review queue, results, student, settings/status/help/past | TC-UI-86, TC-UI-87, TC-UI-88, TC-UI-89, TC-UI-90, TC-REG-34, TC-REG-35, TC-REG-36 | browser | WP-13, WP-17, WP-18, WP-19, T1 | no |
| T15 | Confidence on every grade: coverage, band-as-served, colour rule | TC-UI-91, TC-UI-92, TC-UI-93, TC-UI-94 | static + browser | S1, S2, WP-13, WP-17, WP-18, T1 | no |
| T16 | AI decisions view and grades by question | TC-UI-95, TC-UI-96, TC-UI-97 | browser | S2, WP-16, WP-18, T1 | no |
| T17 | Workbook confidence sheet | TC-GRADE-29 | integration | S3 | no |
| T18 | Every button: inventory census and effect walk, keyboard-only | TC-UI-98, TC-UI-99, TC-UI-108 | browser | T8, T9, T10, T11, T12, T14, T16 | no |
| T19 | Field inventory, value by value | TC-UI-113 | browser + API | T3, T14, T15, T16 | no |
| T20 | Reflow, phone layouts, budgets, motion, scale | TC-UI-101, TC-UI-102, TC-UI-103, TC-UI-106, TC-UI-107, TC-LIVE-UI-04 | browser + perf | WP-21, WP-22, T1 | no |
| T21 | Recorded walk on the rebuilt console | TC-E2E-23 | E2E | T18, T19 | no |
| T22 | Paid live walk, extended | TC-E2E-24 | live | T21 | no |

**The code stories' order** (from the rebuild plan's dependency graph):
1. WP-01
2. WP-02, WP-03
3. WP-04
4. WP-05
5. WP-06…19 in parallel (12 and 15 after 05)
6. WP-20
7. WP-21
8. WP-22

S1–S3 have no UI dependency and can start at once. S2 needs S1.

---

## 7. What passing this plan does and does not prove

**It proves:**
- **Every button.** Every control on all 24 routes is known (TC-UI-98), does its declared thing
  (TC-UI-99), keeps its tested name (TC-UI-100), and is reachable by keyboard (TC-UI-108).
- **Every view's information.** It equals its source read and a hand-computed world
  (TC-UI-113), at every width a teacher uses (TC-UI-101/102).
- **Confidence on every grade.** It is present for every grader and every final grade, banded
  by the same rule that routes the grade, and coloured so it cannot be confused with a score
  (TC-UI-91…94, TC-AGG-38/39).
- **The blind sample stays blind.** It shows no AI judgement, and the check has been shown to
  catch a leak (TC-UI-85).
- **The whole teacher walk.** It works with no network (TC-E2E-23) and once against real
  OpenRouter (TC-E2E-24).

**Contract half:** all 14 new clauses have a verifying case. Every `Requires` edge has a
rung-2+ pair. CT-UI-21's non-promise is proved by an adversarial double. The marks CSV is
pinned byte for byte (TC-REG-32).

**It does not prove:**
- **That the inventory is the right inventory.** TC-UI-98 proves the DOM and delta §5 agree.
  If both lack a control a teacher needs, both are wrong together. The WP-22 human design
  review and a teacher try-out (memory: the try-out after gaps close) compensate.
- **That a teacher understands the confidence.** The censuses prove it is shown, banded and
  explained. They do not prove it is read correctly. The calibration note (R22) and the try-out
  compensate.
- **Calibration of the bands.** ADR-69 ties "High" to routing. Whether High grades are in fact
  right is the blind sample's job, measured over time, not this suite's.
- **Live stability.** TC-E2E-24 is one run. A new reply shape from a live model may render
  differently. Re-run it before the test day.
- **Browsers other than Chromium, and dark mode** (§4.6).
- **Open questions Q2–Q4** of the delta. Q1 is decided (ADR-69, 2026-12-10), so TC-AGG-38 is
  final. TC-GRADE-28 is written to ADR-70; a different answer to Q2 changes it, through the design.

**The most likely way this ships broken despite a green suite** is a field the seeded VIS world
never exercises. For example, a five-grader escalated cell: its fourth and fifth grader columns
render but are never compared with a real value. Mitigation: T1's world includes one five-grader
cell, and TC-E2E-24's live run is checked for any grader count the world lacks.

**Residual risk, and what compensates:**
- The rebuild is screen-by-screen behind the same routes, so a bad screen can be reverted alone.
- The marks CSV cannot change (TC-REG-32).
- The first real class's grades are reviewed by the teacher in full before export, a test-day
  plan step.

---

## 7a. Known gaps — IDs the delta cites but does not change

The delta names these IDs as context. It adds no new surface for them, and this plan adds no
case for them. Their coverage lives in `docs/design/test-plan.md` and the earlier delta plans,
and §4.2 re-runs those suites:

- FR-UI-23, FR-UI-25: teacher-copy rules
- FR-CONSOLE-78: the AI-calls read, which FR-CONSOLE-106 mirrors for consent
- FR-AGG-08: the confidence inputs
- R21, R22, R62–R70: the product rules, held by their existing cases
- CT-PROV-02, CT-PROV-10, CT-PROV-15: the fixture provider and egress
- TC-REG-03: the marks baseline, pinned again by TC-REG-32
- SEC-14: the dependency inventory, checked by TC-UI-105

---

## 8. Handoff

```bash
/plan-to-issues docs/design/
```

Schedule T1–T5 first: the yes-stories plus the kept-names guard. T5 must merge before any WP
screen story, so a renamed button fails on the branch that renames it. TC-E2E-24 (T22) is the
paid acceptance check. Run it, and report its actual result, before calling the rebuild
accepted.

## 9. Revision history

| Version | Date | Change | Author |
|---|---|---|---|
| 1.17-plan-delta | 2026-12-10 | First plan for the Daymark visual rebuild: 83 new cases (TC-UI-56…114, TC-CONSOLE-126…132, TC-AGG-38/39, TC-CONF-49/50, TC-GRADE-28/29, TC-REG-32…37, TC-HELP-10, TC-E2E-23…25, TC-LIVE-UI-04), 5 amended suites, 22 test stories. Button effects trace to delta §5.3; hooks to FR-UI-101. | `/create-test-plan` |
