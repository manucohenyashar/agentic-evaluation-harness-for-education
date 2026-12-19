# Detailed Design Delta: Daymark — the console rebuilt for trust

**Source:**
- `docs/design/console-visual-rebuild-plan.md` Part B. This delta turns B.2–B.7b and B.10 into
  numbered requirements. It cites work packages (`WP-nn`) and visual issues (`VI-nnn`) rather
  than copying them.
- `docs/design/visual-issues.md`: the audit of the live walk on 2026-12-09, 110 issues.
- `docs/design/mockups/`: 22 screen mockups plus brand boards. **The mockups illustrate layout
  and information. They are not the copy source.** Exact strings come from `vocabulary.ts` and
  the package (§3.10, ADR-71).
- User directions (2026-12-10):
  - *"The brand should express trust"*; Daymark was adopted.
  - *"the system grades on the rubrics that the teacher developed … These ideas should be
    reflected and emphasized"*.
  - *"The confidence score should be presented for every grader and for the final grade … in
    every grade, and every result that we present"*.
  - The confidence colour code is enforced across all views.
  - The AI logs view is the log view most teachers use, over a very large dataset.
- This delta is the basis for a test plan that checks every button, every view's information
  and the complete live teacher walk (§8).

**Code baseline validated against:** `console-visual-audit` @ `af211bd6`, which merges `main` @ `cc24ecc2`.
**Version:** 1.17-delta r2  **Date:** 2026-12-10  **Status:** Draft — design only. Nothing here is
implemented.

## Revision history

| Version | Date | Change | Author |
|---|---|---|---|
| 1.17-delta r2 | 2026-12-10 | User decision on Q1: High confidence means the grade met the auto-accept threshold that made it final (ADR-69 confirmed). The mockups and the rebuild plan no longer show a fixed 85%. | user |
| 1.17-delta r1 | 2026-12-10 | Gaps found while writing the test plan: §5.3 names the action each button posts and the state it changes; mockup-only controls with no backend are dropped; FR-UI-101 / CT-UI-23 make the test hooks a requirement. | `/create-test-plan` findings |
| 1.17-delta | 2026-12-10 | **Daymark visual rebuild.** Design tokens, brand and component kit (FR-UI-62…70). App shell (71…75). Home flow graph (76/77). One layout requirement per screen (78…92). Confidence on every grade, with the colour rule (93…97). Action inventory and kept names (98/99). Reflow (100). Test hooks (101). New reads: per-answer AI decisions, confidence explanation, teacher-confirmed state, grades by question (FR-CONSOLE-106…110). Confidence in the exports (FR-GRADE-26). Confidence bands tied to routing (FR-CONF-42). Two new routes. Amends FR-UI-02, 09, 10, 14, 24 and 36. ADR-68…74. **No store migration.** | `/detailed-design-generator`, from the rebuild plan |

---

## 1. What this delta changes, and why

The console works end to end, but a customer cannot be shown it (VI-001…238). The rebuild keeps
every behaviour, route, accessible name and API the tests rely on (rebuild plan B.1). It changes
three things:

1. **The look** — tokens, brand, components, shell, layouts.
2. **The structure of some screens** — tabs, tables, menus and dialogs instead of long single columns.
3. **What a grade shows**:
   - the teacher's own rubric level, in their words
   - each grader's confidence
   - the final confidence with its reasons
   - whether the teacher confirmed it

The last item needs data that some reads do not carry yet (§4). Those gaps are the only server
changes in this delta.

## 2. Module inventory delta

No new module. The dependency graph is unchanged.

| Module | Gains |
|---|---|
| `M-UI` | FR-UI-62…100, NFR-UI-09…14. Amends FR-UI-02, 09, 10, 14, 24, 36. Two new routes (ADR-68). |
| `M-CONSOLE` | Answer-level AI decisions read (FR-CONSOLE-106), confidence explanation (107), confirmed-by-you state (108), grades-by-question read (109), confidence band on every graded cell (110). |
| `M-GRADE` | A per-line confidence export beside the unchanged marks file (FR-GRADE-26, ADR-70). |
| `M-CONF` | The confidence band knob (FR-CONF-42, ADR-69). |
| `M-AGG` | The one `confidence_band()` function, tied to its own thresholds (FR-CONSOLE-110, CT-AGG-25). |
| `M-HELP` | The manuals' screen map lists the two new routes (FR-HELP-10). |

## 3. Requirements

Every screen requirement below also inherits the rebuild plan's **B.1 hard constraints**. In
short:

- values come from tokens only, and contrast pairs pass
- no external origin, and no new npm dependency
- pinned DOM, ids and accessible names are kept
- fold checks pass at 1280×720
- teacher-copy rules apply (FR-UI-23/25/36)
- product rules R62–R70 hold
- the bundle is built from an LF copy

A requirement that conflicts with B.1 loses to B.1.

### 3.1 Design system and brand (WP-01, WP-02)

| ID | Requirement |
|---|---|
| FR-UI-62 | **Tokens.** `ui/src/design/tokens.json` holds the B.3 scales as named tokens. The scales are: colour roles (brand, secondary, highlight, neutrals, semantic, `scrim`, `brandDisabled`), `conf*`, `lv0…lv3` (Bg/Ink/Solid), `disagree`/`disagreeBg`, `chart1…6`; `fontSize` xs…4xl; `fontWeight` 400/500/600/700; `lineHeight`; `space` 0.5…16 with the old `xs…xl` names as aliases; `radius` sm/md/lg/full; `shadow` xs/sm/md/lg/focus; `duration` fast/base/slow. Every computed colour, background, border colour, padding, gap, font size, radius and shadow of a visible element equals a token value (extends TC-UI-04's probe to the new categories). |
| FR-UI-63 | **Contrast.** Every text node is ≥ 4.5:1 against its composited background. Every input border, focus ring and non-text state indicator is ≥ 3:1 against `surface` (WCAG 1.4.11). The TC-UI-20 pair keys keep their names. |
| FR-UI-64 | **Type.** Inter 400/500/600/700 and one OFL display face are bundled as same-origin woff2 files with their licence. No rendered font size is off the scale (the 13.6 px value is gone). Numbers in tables use tabular figures. Body text measure is ≤ 72 ch. |
| FR-UI-65 | **Brand.** The name comes from one constant (`ui/src/brand.ts`, value "Daymark") and the mark from one SVG. The top bar shows mark + wordmark, which links to Home. `<title>` reads "Daymark — grading console". The favicon (16/32/180) is generated from the app-icon variant. Six empty-state illustrations exist (no class, no test, no papers, nothing parked, review empty, all done): inline SVG, ≤ 4 KB each, coloured only by `currentColor` or CSS variables. Changing the constant changes every visible occurrence of the name. |

### 3.2 Component kit (WP-03)

| ID | Requirement |
|---|---|
| FR-UI-66 | **One kit.** The B.4 components exist in `ui/src/components/ui/`. No screen imports a vendor primitive or sets a value outside a token. Each component keeps the semantic classes the tests read (`button`, `button-primary`, `span.badge`, `.toast`, `.toast-host`, …). |
| FR-UI-67 | **Buttons.** There are five variants: primary, secondary, tertiary, danger, danger-ghost. There are three heights: 32/40/48 px, and ≥ 44 px touch targets below `md`. Each view region has **at most one visible primary**. A disabled primary keeps the primary shape (`brandDisabled`) and shows its reason directly beneath it, linked by `aria-describedby`. A destructive action is danger-ghost until confirmed. |
| FR-UI-68 | **Dialogs.** Every confirmation is a native `<dialog>`, modal: everything behind it is `inert` except the notification stack, which FR-UI-57 keeps usable (`showModal()` would make that inert too, so it is not used). It is centred, with a `scrim` backdrop. Focus is trapped inside (Tab wraps) and returns to the trigger on close. Esc cancels. The confirm button is named after the action, with a Cancel control. The danger variant names the consequence. No confirmation renders inline at the end of a page (VI-170). |
| FR-UI-69 | **Menus.** An overflow menu uses `button[aria-haspopup=menu][aria-expanded]` with `role=menu`/`menuitem`. It supports arrow keys and Esc, and returns focus to the trigger. Destructive items come last, after a divider. **Every menu item is a `button.button`**, so TC-UI-25's action census still counts it (B.1-6). Row actions sit in a right-aligned trailing column. |
| FR-UI-70 | **Formatting helpers.** Every money value goes through `MoneyText`: "$0.35", or "< $0.01" below a cent. Every date goes through `DateText`: "9 Dec 2026, 20:38", in the browser's locale and time zone, one format. Every count with a noun goes through `Plural` ("1 point", "2 points"). No rendered text contains "(s)", six-decimal money or an ISO date. |

### 3.3 App shell (WP-04)

| ID | Requirement |
|---|---|
| FR-UI-71 | **Top bar.** Fixed, ≤ 64 px tall at every width ≥ 1024 px, never wraps. Left: brand. Centre-left: context breadcrumb **Class ▸ Test ▸ Grading run**; each segment shows the current value and its status pill *inside* the segment. Right: the job indicator ("1 job running", which links to Jobs), Help, and an overflow holding Settings, System status, Logs and About. The native `<select id="switcher-*">` controls and their FR-UI-36 format lines live in each segment's popover. |
| FR-UI-72 | **Consistent context** (amends FR-UI-10). Choosing a class re-resolves the test and the run to that class's newest. A run of another class is never shown. While a draft is open, the Test segment reads "<name> · Draft". `resolveSelection` is a pure function of (classes, packages, runs, choice). Every in-app link keeps the class, test and run being read; a link to another screen keeps nothing else of the current screen's address (TC-UI-116). |
| FR-UI-73 | **Sidebar.** Order: Home, then "Grading day" (the eight stages as a labelled vertical mini-stepper with status icons and a connecting line), "Records" (Results, Past tests, Test & rubrics), "Operations" (Parked, Issues, Jobs, Logs; collapsed by default, each with a count badge when non-zero), and a footer (Settings, System status, Manuals & help). The current screen's item has an active fill, a left bar and weight 600. The structure is identical on every route, so no item moves between routes. It keeps `nav[aria-label="Console navigation"]`, the "Screens"/"More" list labels and `ol[aria-label="The eight stages"]`. |
| FR-UI-74 | **Page container.** Every route declares one width: `narrow` 720, `default` 1040 or `wide` 1280. The container is left-aligned beside the sidebar with 32 px padding. The h1 starts at the same x on every route. Nested screens show breadcrumbs (Results › <student>; Test package › Review draft). |
| FR-UI-75 | **Help drawer and mobile nav.** Help opens a 400 px right drawer with a scrim. Esc and an ✕ labelled "Close" both close it. It keeps `aside.help-panel` and `button.help-button`. Below 768 px the sidebar becomes a left drawer opened by a hamburger, the top bar shows mark + class segment + Help, and content starts at y ≤ 72 px. |

### 3.4 Home (WP-05)

| ID | Requirement |
|---|---|
| FR-UI-76 | **Home dashboard** (amends FR-UI-02 and FR-UI-09). Top to bottom: (1) PageHeader; (2) the next-step hero, keeping `p.wizard-next`, with **one** primary button whose name is the next stage's action; (3) the impact callout as a warning, keeping `p.wizard-impact`, only when non-empty; (4) the FlowGraph; (5) four stat tiles — Students, Papers read, Graded (provisional count), Needs you (review + parked, linked); (6) recent activity, the last five log events with "See all". The hero button is the only primary above the fold. The page is ≤ 1.3 viewport heights at 1440×900. The "Go to" card is replaced by the sidebar; TC-UI-02's "Destinations" landmark moves to the sidebar group (ADR-72). |
| FR-UI-77 | **FlowGraph.** `ol[aria-label="The eight stages"]` *is* the graph: eight `li.stage > a.stage-row[aria-label="Stage N: …"]`, placed by CSS grid in four phase columns (Prepare · Read · Grade · Deliver). Prepare has two lanes: Class (1) and Test (2→3→4). Their edges join at 5. Only the edges `<svg>` is `aria-hidden`. Edges are solid when satisfied, dashed when pending, highlighted into the current node. The current node is raised with a "You are here" flag. A Done stage offers no action. A Queued stage uses the clock glyph, not pause. The graph turns top-to-bottom below 1024 px and becomes a vertical stepper below 640 px. Stage states come from `wizard/derivation.ts` (TC-REQ-137 unchanged). |

### 3.5 Screens (WP-06 … WP-19)

Each requirement below is the screen's layout contract. Its information is listed in §4 and its
controls in §5. Fold, page-height and button budgets are measured at 1440×900 unless stated.

| ID | Screen (route) | Requirement |
|---|---|---|
| FR-UI-78 | Set up a class (`/class`) | Classes as a list with a master–detail panel. The detail is a student DataTable: avatar, full name, paper status pill, **Lowest confidence** once graded, and a row ⋯ menu (Correct name, Take off list). **New class** opens a form dialog. Consent is a ChoiceCards group with a lock and "Can't be changed later", keeping `input[name=consent]`. Delete class is danger-ghost in the class ⋯ menu. With six students, 0 per-row buttons are visible. ≤ 1.2 screens with two classes. |
| FR-UI-79 | Test package hub (`/package`) | Header action "New test ▾" (From documents / Empty / Import file). Published tests as cards: questions, points, date, quality badge, plus See the questions and rubrics, Mark examples, ⋯ Export backup. Import is a FileDropzone in a dialog, keeping `#import-backup` and "Import the test". No card for a non-event (VI-061). |
| FR-UI-80 | Marked examples (`/package/examples`) | A horizontal four-step stepper. The R62 Skip control states its cost in the same view, in the step footer. One consent component (FR-UI-78's). |
| FR-UI-81 | Test & rubrics (`/package/view`) | Subtitle "Your test and your rubric: the only rules the AI graders apply." Each question is a section with its criteria as a RubricMatrix (levels low → high, descriptor + points per cell), using teacher criterion names. The grade policy is a threshold bar with the package's own grade names. No `C_Q\d` text. |
| FR-UI-82 | Author from documents (`/package/author`) | Two route cards (From your documents — recommended · Start empty). A FileDropzone with per-file status. "What we understood" as a summary per file (pages, words, questions found, warnings), with raw text in a Disclosure. Drafting is a SegmentedProgress (Read files → Find questions → Draft rubric → Check) with elapsed time and Stop. **Make the draft** stays disabled, with its reason, until every file is understood. No job id is visible. ≤ 1.5 screens with three files. |
| FR-UI-83 | Review the draft (`/package/review`) | Two columns. A checklist rail ("Before you approve": open questions n, approved by, passing score) with a sticky **Approve the package** that is disabled with its reason until the checklist is complete. The content column shows open questions first, one card each, keeping `#answer-value` and "Send the answer", then the questions as an accordion of RubricMatrix. The whole-package summary appears once. The approver name is a single-line input. The approve summary sits inside 1280×720 (TC-UI-28/29). ≤ 2 screens. |
| FR-UI-84 | Draft editor (`/package/edit`) | List–detail: the left list holds questions and grading points; the right pane edits one item. Reorder by drag or ↑/↓ icon buttons. Remove is in ⋯ with a danger confirm. "Save change" replaces "Stage the change". A sticky "Your changes (n)" bar. Helpers sit in InfoTips. Point fields show their value. ≤ 8 visible buttons. ≤ 1.5 screens. Editor ids reachable after selecting the item. |
| FR-UI-85 | Load papers + Parked (`/papers`, `/parked`) | Papers is a three-step form: test version (`#papers-version`) → test paper (`#papers-test` dropzone, or "Already in ✓" + Replace) → answer sheets (`#papers-sheets` multi-file dropzone). Below that, a student DataTable with status pills (Read / Parked / No paper) and a row ⋯ menu (Give to another student, Remove paper). A ProgressBar while reading. Parked shows cards with a severity stripe and reason icon, the scanned page in a lightbox, one recommended primary per reason, "Close as unresolvable" as danger-ghost, and shared advice in an InfoTip. The Parked count and the Review count are separate (R64). |
| FR-UI-86 | Start a run (`/run`) | Summary tiles: papers, questions, graders, and **estimated cost** as the largest figure. Settings in plain words (no profile id). The trigger "Start a new grading run" opens a confirm dialog that repeats the cost and says "The run keeps going if you close the browser.", with a "Start" button. `#run-version` is kept. |
| FR-UI-87 | Monitor (`/monitor`) | Status header (state pill, elapsed, cost so far). A pipeline progress over the stages (Read answers → First grading → Second opinions → Combine → Write feedback), each with counts in "grading steps" and a per-criterion breakdown (judges done / total). **No per-student progress (R63).** One contextual primary (Pause or Resume). Stop and Cancel in ⋯. Delete only when the run is stopped, as a danger item. No "Revision n". Fixed `default` width in every state. The marking-finished banner keeps "Mark the sample" and "Skip and see results" within the fold (TC-UI-37). |
| FR-UI-88 | Jobs, Logs, Issues (`/jobs`, `/logs`, `/issues`) | Jobs is a DataTable (progress column, tabular numbers, no wrapping, horizontal rules only, header "Cost", row ⋯ with Details and Grade again), keeping `tr.job-row`. Logs opens on the **AI decisions** tab (FR-UI-96), then **Run log** (a Timeline with type icons, a search filter and "Copy for support"), then **AI calls** (the raw per-call view, kept with its "Copy the full record"). Issues is a severity-striped list with filter chips. One progress unit ("grading steps") is shared by Monitor, Jobs and Logs. |
| FR-UI-89 | Blind sample (`/review/blind`) | `narrow` width. A "1 of N" progress bar. The answer on a paper-styled surface, with "Page 1 of 1" outside the quote. View page opens the lightbox. Levels as large selectable RubricMatrix cards. Footer: Skip on the left (cost stated, R62), **Finish** primary on the right. **No AI level, vote, confidence or colour from `conf*`/`disagree` appears (TC-UI-45).** |
| FR-UI-90 | Review queue (`/review`) | Header with a time-budget SegmentedControl (15/30/60 min + custom). Each item shows the student, the question by teacher name, "Levels from your rubric · v1", VoteDots, each grader's level + ConfidenceMeter, the final ConfidenceMeter, the evidence, and actions **Accept** (primary) · Change (enabled on selection) · Skip. The header and first group sit inside 1280×720 (TC-UI-46). No criterion id or codename. |
| FR-UI-91 | Results (`/results`, `/results/questions`) | Tabs: Overview · Students · Questions · Downloads, with the Review window in ⋯ "Grading settings". **Overview:** status banner, five tiles (class average, pass rate, flagged, time, **Confidence in the grades**: median + ConfidenceDistribution), "Success metrics": per rubric, the count and percentage at each declared level, highest first, with the share reaching the top level; grade distribution with the package's grade names and counts, and the agreement block within the fold (TC-UI-36). **Students:** sortable DataTable (name link, Total bar + number, Grade pill, **Lowest confidence**, Q cells coloured by `lv*`, Flags), one toolbar row of filters, row ⋯. **Questions** is the route `/results/questions` (ADR-68): FR-UI-97. **Downloads:** a grouped list (Marks: Excel, CSV · Confidence: CSV · Reports · Backup) with `#export-revision` as a select of existing versions. A range appears only on provisional grades, as "Provisional (range 4–7)". Overview ≤ 1.2 screens. |
| FR-UI-92 | Student, Settings, Status, Help, Past tests (`/results/students/{id}`, `/settings`, `/status`, `/help`, `/past`) | **Student:** header with avatar, name, big total, grade pill, final/provisional pill and **Lowest confidence**; Results breadcrumb with ← / → for the previous and next student; per question, the score bar (`lv*`), the question's final ConfidenceMeter and, per criterion, "Your rubric, <level>: <descriptor>", the quote (single marker), each grader's level + confidence and the final confidence; "How was this graded?" as a 14 px tertiary link below the score; feedback full width ≤ 72 ch; `<unresolved>` rendered as a dotted "unclear word" token, never raw. **Settings:** section tabs (Models · Grading thresholds · Budget · Advanced); model fields show a friendly name plus a copyable id line; a sticky Save/Discard bar only when dirty; `#setting-<key>` ids kept. **Status:** health tiles with dots and a checks table; the subtitle comes from the header context. **Help:** a `default`-width page with manual cards and the assistant. **Past tests:** DataTable (class, test, dates, state, students), filtered by the header class with an "All classes" toggle; no second class picker. |

### 3.6 Confidence on every grade (B.7b)

| ID | Requirement |
|---|---|
| FR-UI-93 | **Coverage.** On `/results`, `/results/questions`, `/results/students/{id}`, `/review` and `/logs` (AI decisions), and in the phone layouts: every rendered grader level shows that grader's confidence, and every rendered final grade shows the final confidence through `ConfidenceMeter` or `ConfidenceText`. A null confidence renders "—" with "Not recorded". It is never 0%, and never omitted. `/review/blind` renders none (FR-UI-89). |
| FR-UI-94 | **The meter.** `ConfidenceMeter` shows a bar, an integer percentage and a word (High/Medium/Low). Its band comes from the cell's `confidence_band` (FR-CONSOLE-110); the UI never computes a band from thresholds of its own. A final confidence has a "Based on: …" line built from FR-CONSOLE-107's signals, shown inline in detail views and as a tooltip in tables. |
| FR-UI-95 | **Colour rule.** On grade routes, `conf*` colours are rendered only inside `ConfidenceMeter`, `ConfidenceText`, `ConfidenceDistribution` and `ConfidenceSwatch`. Level chips, vote dots, score bars and Q cells use `lv*` colours only. Grader disagreement uses `disagree` only. No screen stylesheet references a `conf*` token. |
| FR-UI-96 | **AI decisions view** (in `/logs`, the default tab, WP-16). The unit is the answer (student × rubric part), from FR-CONSOLE-106. Parts: **scope** (this run / this test / whole term) with the dataset size always shown; **search** whose interpretation comes back as removable chips; **lenses** with server counts (Graders disagreed, Low confidence, Changed by you, No paper, All agreed); an **overview map** (rubric parts × students) coloured by outcome, with matches outlined; **result rows** grouped by rubric part (student, highlighted quote, final level, each grader's level + confidence, final confidence), virtualised, with J/K moving through rows; a **decision panel** (your rubric level, then read → each grader → decision → your action, each with its confidence; Open the paper; Change the grade). Raw requests and replies sit behind "For support". The view stays responsive at 10,000 answers (NFR-UI-12). |
| FR-UI-97 | **Grades by question** (`/results/questions`). Question tabs showing answers and disputed/low counts; the level distribution with the package's level names; filter chips with counts (All, Disputed, Low confidence, Hard to read, Changed by you, Level); one row per answer (student — hidden behind "Show student names" when that setting is on — quoted evidence, final level, VoteDots, each grader's confidence via `ConfidenceText`, final ConfidenceMeter, status); a "Your rubric" side panel. Data from FR-CONSOLE-109. |

### 3.7 Actions and kept names

| ID | Requirement |
|---|---|
| FR-UI-98 | **Every action does what it says.** Every control in §5.1 has exactly one declared effect type: navigate, open dialog/drawer/menu/popover, call an API action, download, or change view state (tab, filter, sort, select). Its effect is observable: for navigate, the route; for dialog, an open `dialog[open]`; for an API action, the request §5.3 names, the FR-UI-24 outcome within the viewport and the state change it names; for download, a response with the named file type; for view state, the URL or the visible set. No control is a dead link or a no-op. A disabled control shows its reason. |
| FR-UI-99 | **Kept names win.** The accessible names and ids in rebuild plan B.10, plus every locator in `tests/browser/spa/test_live_teacher_walk.py`, keep their exact text. Where a mockup labels the same control differently, the kept name is used (ADR-71, §5.2). |

### 3.8 Responsive

| ID | Requirement |
|---|---|
| FR-UI-100 | **Reflow.** On every route in `SPA_WALK_ROUTES` at 320, 390, 768, 1024, 1280 and 1440 px: `document.documentElement.scrollWidth ≤ innerWidth`; touch targets ≥ 44 px below 768 px; DataTables collapse to stacked rows below `md`; the review queue and student detail have the phone layouts of `mobile.png`, with confidence shown (FR-UI-93). |

### 3.9 Non-functional

| ID | Requirement |
|---|---|
| NFR-UI-09 | **Budgets** (measured by WP-22's census at 1440×900 unless stated): header ≤ 64 px at 1280; Home ≤ 1.3 screens; Results Overview ≤ 1.2; Editor ≤ 1.5; Review draft ≤ 2; Class ≤ 1.2 (two classes); Author ≤ 1.5 (three files); ≤ 1 primary per region; 0 off-token values. |
| NFR-UI-10 | **Offline.** With the network cable unplugged, every route renders identically: fonts, logo, illustrations and icons are same-origin, and the TC-UI-01b external-URL sweep finds none. |
| NFR-UI-11 | **Weight.** The bundle stays within ±30% of `af211bd6`'s size. `ui/package.json` dependencies equal `DECLARED_SPA_DEPENDENCIES`. |
| NFR-UI-12 | **Scale.** The AI decisions view and grades-by-question view render their first page within 1 s and keep scroll at ≥ 50 fps on the reference machine (Assumption: a 4-core laptop, 8 GB) with 10,000 answers, through server-side paging (page size knob `HARNESS_UI_PAGE_SIZE`, default 100) and list virtualisation. |
| NFR-UI-13 | **Motion.** Transitions use `duration` tokens ≤ 320 ms. With `prefers-reduced-motion: reduce`, no animation runs. |
| NFR-UI-14 | **Keyboard.** Every action in §5 is reachable and operable by keyboard, with a visible ≥ 3:1 focus ring. Dialogs, menus and drawers trap and return focus. J/K and Enter work in the AI decisions and grades-by-question lists. |

### 3.10 Server-side additions

| ID | Requirement |
|---|---|
| FR-CONSOLE-106 | **AI decisions read** `GET /api/v1/ai-decisions?scope=run\|test\|term&q=&lens=&criterion=&cursor=`. It returns answer-level rows (student full name, question and criterion teacher names, quote spans, final level, each grader's level and `self_confidence`, final confidence, band, state, teacher action), plus `interpretation` (the chips a free-text `q` was read as), `lens_counts`, `map` (criterion × student outcome codes) and `total`. It applies no consent filter (as FR-CONSOLE-78). `q` is parsed by a deterministic rule-based parser over the teacher's own names and the lens words. No model call is made. |
| FR-CONSOLE-107 | **Confidence explanation.** Every graded cell in the results, student, review-queue, grades-by-question and AI-decisions reads carries `confidence_basis`: `{graders_agreed, graders_total, grader_confidence_min, grader_confidence_max, evidence_quoted: bool, reading_confidence: float\|null, caps_fired: [teacher-text], override_history: int}`. These are the M-AGG inputs that produced `confidence`, so recomputing confidence from them with M-AGG's weights gives the stored value. |
| FR-CONSOLE-108 | **Confirmed by you.** A cell the teacher accepted or changed carries `teacher_action: accepted\|changed`, the teacher's name and time, and `confidence_before_review`, which equals the stored AI confidence. The stored confidence is never overwritten with 1.0. |
| FR-CONSOLE-109 | **Grades by question read** `GET /api/v1/results/questions?question=&filter=&cursor=`. One row per answer to the question: student, quote, final level, votes, per-grader confidence, final confidence, band, state, flags. Also returns the level distribution and the filter counts. |
| FR-CONSOLE-110 | **Band on every cell.** Every cell carrying `confidence` also carries `confidence_band: high\|medium\|low\|null`, computed by one function `confidence_band(confidence, cell)` in `M-AGG`. That function is FR-CONF-42's rule, and the results, student, review, grades-by-question and AI-decisions reads all use it. |
| FR-CONF-42 | **Bands follow routing** (ADR-69). `high` ⇔ confidence ≥ the auto-accept threshold aggregation applied to that cell (`auto_threshold_atomic` 0.80, `auto_threshold_holistic` 0.90, or the Jev gate for a Jev-final cell). `low` ⇔ confidence < `ui_confidence_low_below` (config key, env `HARNESS_UI_CONFIDENCE_LOW_BELOW`, default 0.60). `medium` otherwise. `null` ⇔ no confidence. |
| FR-GRADE-26 | **Confidence export** (ADR-70). Downloads gain "Grades with confidence (CSV)": one row per student × criterion, with columns `student_ref, full_name, question, criterion, level, points, final_confidence, confidence_band, grader_1_level, grader_1_confidence, … grader_5_*, teacher_action, confidence_before_review`. The workbook gains a "Confidence" sheet with the same rows. **The marks CSV is unchanged** (TC-REG-03's mapping). |
| FR-HELP-10 | The manuals' screen map lists `/results/questions` and `/past` (TC-HELP-09). |

### 3.11 Amended requirements

| Requirement | Amendment |
|---|---|
| FR-UI-02 | The home is a dashboard (FR-UI-76), not a card per destination. The destinations live in the sidebar. |
| FR-UI-09 | The stage strip becomes the FlowGraph (home) and the sidebar mini-stepper (every route). Same eight stages, same derivation. Export is the Results screen's own button, not a stage. |
| FR-UI-10 | The header is the FR-UI-71 top bar with the FR-UI-72 selection rule. |
| FR-UI-14 | One message tier per event: an action outcome → toast; a persistent condition → banner at the top of content, never sticky over content; a field issue → inline. Loading uses Skeleton. Empty states use EmptyState with an illustration and an action. |
| FR-UI-24 | The outcome is visible without scrolling through the toast (always in the viewport) plus an in-place state change on the triggering control for 2 s. `.outcome-banner` remains for persistent conditions only. TC-UI-25's locator is updated in the paired test issue. |
| FR-UI-36 | The header switchers' format lines move into each segment's popover, still linked by `aria-describedby`. |

## 4. Field inventory — what each view must show, and where it comes from

"Correct information" means each value below equals its source for the seeded world. The tests
seed a known world (the ENG7 fixture world with four students, plus the PS9 parking world) and
compare. **Source** names the read and field; **new** marks a field added by §3.10.

| View | Visible value | Source |
|---|---|---|
| Top bar | Class, test (+ Draft), run label "9 Dec · ENG7-READ-01", status pills | `/api/v1/context` |
| Top bar | Running jobs count | `/api/v1/jobs` (state running) |
| Sidebar | Stage states; Parked, Issues and Review counts | `/api/v1/hub`, `/api/v1/parked`, `/api/v1/issues`, `/api/v1/review-queue` |
| Home | Next step and action; impact text | `/api/v1/hub` via `derivation.ts`; `/api/v1/impact` |
| Home | Students, papers read, graded (provisional), needs you | `/api/v1/hub`, `/api/v1/review-queue`, `/api/v1/parked` |
| Home | Recent activity (5) | `/api/v1/logs` newest 5 |
| Class | Students (full names), paper status, lowest confidence | class read; results read `min(cells.confidence)` per student |
| Package hub | Per test: name, version, questions, points, published date, quality | `/api/v1/packages/record`, validity read |
| Test & rubrics | Questions, criteria names, levels, descriptors, points, grade policy with package grade names | `/api/v1/packages/test` |
| Author | Per file: pages, words, questions found, warnings; drafting step + elapsed | `/api/v1/authoring/preview`, job read |
| Review draft | Open questions, answer kind/range, approver, passing score, questions + levels | `/api/v1/authoring/draft` |
| Papers | Test paper state, sheets, per-student status, reading progress "N of M" | papers read, job read |
| Parked | Reason, student, scanned pages, note history | `/api/v1/parked` |
| Start a run | Papers, questions, graders, estimated cost, settings in words | `/api/v1/papers/estimate`, `/api/v1/config` |
| Monitor | State, elapsed, cost so far, per-stage counts, per-criterion judges done/total | run read, `/api/v1/jobs` |
| Jobs | Kind, state, progress, duration, cost | `/api/v1/jobs` |
| Logs · AI decisions | Rows, chips, lens counts, map, total, decision timeline | **new** `/api/v1/ai-decisions` |
| Logs · Run log / AI calls | Events; per-call request/response | `/api/v1/logs`, `/api/v1/ai-calls` |
| Blind | "k of N", answer text, page, rubric levels — **no AI fields** | `/api/v1/blind-seats` |
| Review queue | Student, question, rubric levels v, votes, per-grader level + confidence, final confidence + basis, evidence | `/api/v1/review-queue` + **new** `confidence_basis`, `confidence_band` |
| Results · Overview | Average, pass rate, flagged, time, confidence median + distribution, success metrics (per-rubric level counts and percentages), grade counts, agreement | results read, `/api/v1/results/validity`; **new** `confidence_band` |
| Results · Students | Total, grade, lowest confidence, Q cells, flags | results read |
| Results · Questions | Distribution, filter counts, rows | **new** `/api/v1/results/questions` |
| Results · Downloads | Files, marks versions | export reads; **new** confidence CSV |
| Student | Total, grade, final/provisional, lowest confidence; per criterion: level, descriptor, quote, graders' levels + confidence, final confidence + basis, confirmed by you | student detail read (`_grader_trail`), **new** `confidence_basis`, `teacher_action`, `confidence_before_review` |
| Footer (grade views) | "Graded on your rubric: <test> v<n>, approved by <name> on <date> · every grade quotes the paper · <graders in words>" | package record + config (R66) |
| Settings | Each setting, its source ("from the config file") and format | `/api/v1/config` |
| Status | Health checks, subtitle from context | status read, `/api/v1/context` |
| Past tests | Runs per class/test: dates, state, students | past read |

## 5. Action inventory

### 5.1 Controls per route, with their effect type

`N` navigate · `D` dialog/drawer/menu/popover · `A` API action (outcome per FR-UI-24) ·
`F` file download · `V` view state. **Bold** = a kept name (B.10 or the live walk).
The list is drawn from the mockups plus B.10. The test plan's census enumerates the live DOM
and fails on any control missing from this table (FR-UI-98).

| Route | Controls |
|---|---|
| Shell | Brand → Home (N); Class / Test / Run segments (D, then V); job indicator (N /jobs); Help (D drawer; ✕ Close); ⋯ overflow (D: Settings, System status, Logs, About → N); sidebar items (N); Operations collapse (V); **Dismiss notification**, **Clear notifications** (V) |
| `/` | Hero primary = next stage's action (N); secondary link (N); "Open parked" (N); FlowGraph nodes `a.stage-row` (N); tiles (N); See all (N) |
| `/class` | New class (D); **Make the class** (A); Cancel (D close); Import a class list (D file); Add students (A); class row (V select); ⋯ More → Correct name (D→A), Take off list (D→A), Delete class (D danger→A); filter chips (V); **Class name**, **One student per line**, **made-up practice work** (inputs) |
| `/package` | New test ▾ (D menu → N author / A empty / D import); **Import the test** → Import (D→A); **See the questions and rubrics** (N); **Mark examples** (N); ⋯ Export backup (F) |
| `/package/examples` | Upload the examples (A); Save my marks for this paper (A); Check my examples (A); **Skip this step** (A, cost stated) |
| `/package/view` | Tabs Questions & rubrics / Grade policy / Marked examples / Versions (V); Export backup (F); Print teacher guide (F) |
| `/package/author` | Route cards (V); Browse files (input **Choose files to upload**); **Show what we understood** (A); Show all the text (V); **Make the draft** (A); Stop drafting (D→A) |
| `/package/review` | **Send the answer** (A); answer chips (V fill); Edit in detail (N /package/edit); **Approve the package** (D→A); Change the levels (N); Why this rubric? (D InfoTip) |
| `/package/edit` | List item (V select); ↑/↓ (A); drag handle (A); ⋯ Remove (D danger→A); Add question / Add grading point (A); Save change (A); Review changes (N /package/review) |
| `/papers` | **Test version** select (V); test paper dropzone / Replace (A); **Answer sheets** dropzone, Browse files (A); **Read the papers** → **Read them** (D→A); row ⋯ Give to another student (D→A), Remove paper (D danger→A); Assign it (N /parked); Go to grading (N /run) |
| `/parked` | Lightbox open/zoom/close (D); Upload page / Upload a replacement (A); **This paper belongs to** select + **Give it to this student** (A); **Your note (optional)**; **Release to scoring** (A); **Close as unresolvable** (D danger→A) |
| `/run` | **Test version** select (V); Change in Settings (N); **Start a new grading run** → **Start** (D→A, then N /monitor); Not now / Cancel (D close) |
| `/monitor` | Pause / **Resume** (A); ⋯ Stop, Cancel (D→A), Delete (D danger→A, stopped only); **Mark the sample** (N /review/blind); **Skip and see results** (N /results); Home (N) |
| `/jobs` | Row ⋯ Details (D), Grade again (N /run) |
| `/logs` | Tabs AI decisions / Run log / AI calls (V); scope (V); search box + chips ✕ (V, re-query); lenses (V); map square (V select); row (V select, J/K); Open the paper (D lightbox); Change the grade (D→A); Copy for support (A clipboard); **Copy the full record** (A clipboard); Load more (V) |
| `/issues` | Filter chips (V); issue link (N) |
| `/review/blind` | View the page (D lightbox); level cards (V select); Next answer (V); **Finish** (A, then N); **Skip and see results** (D→A, cost stated) |
| `/review` | Time budget 15/30/60/custom (V); level choice (V); **Accept** (A); Change to another level (A); Skip for now (V); Open paper (D) |
| `/results` | Tabs (V); Review n answers (N /review); filter chips, sort, search (V); student name (N student); row ⋯ Change a final grade (D→A), Download report (F); Grading settings ⋯ → Review window (D→A); Finalize this batch (D→A); Correct an answer key (D→A); **Marks file (CSV)** (F); Marks spreadsheet (Excel) (F); Grades with confidence (CSV) (F); student report (F); The test and its grading guide (PDF) (F); Backup of the test (F); `#export-revision` (V) |
| `/results/questions` | Question tabs (V); filter chips (V); Show student names (V); row (V select, J/K); level choice + Accept/Change (A); Open rubric (N /package/view) |
| `/results/students/{id}` | Results breadcrumb (N); ← / → (N); Report (F); **How was this graded?** (N /logs AI decisions, filtered); Change the grade (D→A) |
| `/settings` | Section tabs (V); fields; Copy id (A clipboard); Save changes (A); Discard (V) |
| `/status` | Check again (A); Copy for support (A clipboard) |
| `/help` | Manual cards (N/F); **Ask the assistant** (A); suggested questions (V fill) |
| `/past` | Filter chips (V); All classes (V); Open (N results of that run) |

### 5.2 Mockup labels replaced by kept names (ADR-71)

| Mockup label | Kept name | Why |
|---|---|---|
| Approve and publish | **Approve the package** | live walk, TC-UI-28/29 |
| Start grading | **Start a new grading run** (trigger), **Start** (confirm) | live walk |
| Skip this sample… | **Skip and see results** | TC-UI-37/40 |
| Accept "Partial" | **Accept**, with the level shown beside it | review tests |
| Grade anyway / Choose student / Leave out of this run… | **Release to scoring** / **Give it to this student** / **Close as unresolvable** | TC-CONSOLE-77 |
| Download (split button) | Each file keeps its own link name (**Marks file (CSV)** …) inside the menu | live walk |
| "Not yet" / "Not yet a pass" | The package's own grade names (ENG7: "pass", "fail") | `cc24ecc2` |

### 5.3 What each A and F control calls, and the state it changes

Every A control posts exactly one action from `controls_payload()`. Every F control fetches
one export read. "State re-read" is the read whose change proves the effect. A test sees the
request on the network log, then re-reads that source. Actions are named as
`controls_payload()` names them.

| Control (route) | Request | State re-read: what changes |
|---|---|---|
| **Make the class** (`/class`) | `create class` | `/api/v1/context`: class exists with n students |
| Import a class list (`/class`) | `roster preview`, then `import roster file` | class roster equals the file's rows |
| Add students (`/class`) | `add students` | roster length + n |
| Correct name (`/class` ⋯) | `rename student` | roster name changed |
| Take off list (`/class` ⋯) | `remove student` | roster length − 1 |
| Delete class (`/class` ⋯) | `purge cohort` | class absent from `/api/v1/context` |
| **Import the test** → Import (`/package`) | `export/import package` | `/api/v1/packages/record`: new published version |
| New test ▾ → Empty (`/package`) | `draft package from scratch` | `/api/v1/authoring/draft` exists |
| Export backup (`/package`, `/package/view`, Downloads) | GET `/api/v1/packages/readable?format=aehpkg` | — (F: `.aehpkg` file) |
| Print teacher guide / The test and its grading guide (PDF) | GET `/api/v1/packages/readable` | — (F: `.pdf`) |
| Upload the examples / Save my marks / Check my examples / **Skip this step** (`/package/examples`) | `examples upload` / `examples mark` / `examples grade` / `examples skip` | `/api/v1/calibration/examples`: uploaded, marked, differences, skipped |
| **Show what we understood** (`/package/author`) | `authoring preview` | preview read per file |
| **Make the draft** (`/package/author`) | `draft package from documents` | a job in `/api/v1/jobs`, then the draft |
| Stop drafting (`/package/author`) | `cancel job` | job state cancelled |
| **Send the answer** (`/package/review`) | `answer authoring review` | open-question count − 1 |
| **Approve the package** (`/package/review`) | `approve draft package` | published version in `/api/v1/packages/record` |
| ↑/↓, drag, Remove, Add, Save change (`/package/edit`) | `edit draft package` | draft questions/order changed |
| Test paper / Replace (`/papers`) | `upload scans` / `replace test paper` | "Already in" state |
| **Read the papers** → **Read them** (`/papers`) | `upload scans` | a reading job; then per-student status Read/Parked |
| Give to another student / Remove paper (`/papers` ⋯) | `move paper to student` / `remove paper` | per-student paper status |
| **Give it to this student** / **Release to scoring** / **Close as unresolvable** / Upload page (`/parked`) | `resolve quarantine item` (one per resolution kind) / `upload scans` | `/api/v1/parked` length − 1; the note recorded |
| **Start a new grading run** → **Start** (`/run`) | `start run` | a run in `/api/v1/context`, then N `/monitor` |
| Pause / **Resume** / Stop / Cancel / Delete (`/monitor`, Jobs) | `pause run` / `resume run` / `stop run` / `cancel run` / `delete run` | run state |
| Grade again (Jobs ⋯) | — (N `/run` for the same class) | — |
| **Finish** / **Skip and see results** (`/review/blind`) | `blind-sample finish` / `blind-sample skip` | blind labels written / skip recorded |
| Level card choice (`/review/blind`) | `blind-sample draft` | the draft saved |
| **Accept** / Change to another level (`/review`, `/results/questions`) | `review action` | `teacher_action` on the cell (FR-CONSOLE-108); queue length − 1 |
| Finalize this batch (`/results`) | `finalize batch` | grades final |
| Change a final grade / Change the grade (`/results`, student, `/logs`) | `amend a finalized grade` | amendment recorded; Marks version + 1 |
| Review window (`/results` ⋯) | `set review window` | the window's hours |
| Correct an answer key (`/results`) | `correct an answer key after a run` | that question's marks re-worked |
| **Marks file (CSV)** / Marks spreadsheet (Excel) / student report | GET `/api/v1/results/export?format=csv\|xlsx\|pdf` | — (F) |
| Grades with confidence (CSV) | GET `/api/v1/results/export?format=confidence_csv` (FR-GRADE-26) | — (F) |
| Save changes (`/settings`) | `update configuration` | `/api/v1/config` value + source |
| Check again (`/status`) | GET `/api/v1/system-status` (V, a re-read) | — |
| **Ask the assistant** (`/help`) | the existing help question action | an answer is shown |
| Copy for support / **Copy the full record** / Copy id | none (clipboard) | — |

**Mockup controls not built in this delta.** No requirement backs them, so the screens omit
them and the action census treats them as absent:

- "Mark Q<n> as checked"
- "+ Save this search" (saved searches)
- AI decisions "Export results"
- Past tests "Export summary (Excel)"
- "Edit as version 2"

"Show student names" is view state only: it is not persisted and resets on reload.

### 5.4 Test hooks

| ID | Requirement |
|---|---|
| FR-UI-101 | **Hooks for the field and confidence censuses.** Every value listed in §4 is rendered inside an element carrying `data-field="<view>.<field>"`. Every rendered grader level carries `data-grader-level` and `data-grader="<n>"`. Every final level carries `data-final-level`. Every page container carries `data-width`. The hooks are attributes only: they never change text or layout. |

## 6. Contract changes

| Clause | Change | Class | Consumers to re-verify |
|---|---|---|---|
| CT-UI-16 (new) | `surface` · `SPA_WALK_ROUTES` is the 22 current routes plus `/results/questions` and `/past` (24). Every route renders `main h1` and is listed in the manuals' screen map. | Breaking for TC-CONSOLE-74 / TC-HELP-09 (count) | tests, `M-HELP` |
| CT-UI-17 (new) | `surface` · The accessible names and ids of B.10 and of `test_live_teacher_walk.py` exist with exact text on their routes (FR-UI-99). | New | live walk, browser suites |
| CT-UI-18 (new) | `behaviour` · Every overflow-menu item is a `button.button`; TC-UI-25's census counts it. | New | TC-UI-25 |
| CT-UI-19 (new) | `behaviour` · Every confirmation is a modal `dialog[open]` with `role=dialog\|alertdialog`, a confirm button named after the action, and a Cancel or Esc path. | Amends the inline-card behaviour; names unchanged | ~20 dialog tests |
| CT-UI-20 (new) | `data` · `conf*` colours appear only inside the four confidence components; `lv*` only in level/score encodings; `disagree` only in disagreement markers (FR-UI-95). | New | design system tests |
| CT-UI-21 (new) | `behaviour` · The band shown equals the cell's `confidence_band` from the read; the UI holds no threshold. | New | `M-CONSOLE` |
| CT-UI-22 (new) | `perf` · Header ≤ 64 px at 1280 px; no horizontal scroll at 320–1440 px on any route; NFR-UI-09 budgets. | New | WP-22 census |
| CT-UI-23 (new) | `surface` · The FR-UI-101 hooks exist: every §4 value has its `data-field`, every grader and final level its attribute, every route container its `data-width`. | New | the field and confidence censuses |
| CT-CONSOLE-67 (new) | `data` · `/api/v1/ai-decisions` returns the FR-CONSOLE-106 shape; `lens_counts` equal the number of rows each lens returns; `total` equals the scope's answer count. | New | `M-UI` |
| CT-CONSOLE-68 (new) | `data` · Every graded cell in the five grade reads carries `confidence`, `confidence_band` and `confidence_basis`; a confirmed cell carries `teacher_action` and `confidence_before_review` equal to the stored AI confidence. | Additive | `M-UI`, exports |
| CT-CONSOLE-69 (new) | `data` · `/api/v1/results/questions` rows for a question equal the results read's cells for that question (same level, confidence, state). | New | `M-UI` |
| CT-AGG-25 (new) | `behaviour` · `confidence_band(c, cell)` = high iff `c ≥` the threshold `aggregate` applied to that cell; so every `routing=auto` cell decided on confidence is `high`, and every `high` cell met its auto threshold. | New | `M-CONSOLE`, `M-GRADE` |
| CT-CONF-28 (new) | `config` · `ui_confidence_low_below` resolves env > config file > default 0.60, and is reported in Settings with its source. | New | `M-CONSOLE`, `M-UI` |
| CT-GRADE-25 (new) | `data` · The confidence CSV has FR-GRADE-26's columns in order, one row per student × criterion; the marks CSV is byte-identical to before for the same run (TC-REG-03 baseline). | Additive (new file) | schools' import scripts |

## 7. Design decisions (ADRs)

- **ADR-68 — Two new routes, not hidden tabs.**
  - **Decision:** Grades by question becomes `/results/questions`. Past tests (`/past`, already served) joins `SPA_WALK_ROUTES`. The AI decisions view is a tab of `/logs`, not a route: it replaces nothing and shares the Logs data scope.
  - **Why:** every view must be a fixed member of the census denominator (FR-UI-100, CT-UI-16), and the review queue, home and student detail deep-link to a question.
  - **Cost:** TC-CONSOLE-74 and TC-HELP-09 change their counts in the paired test issue.
- **ADR-69 — Bands follow routing.**
  - **Decision:** the rebuild plan proposed High ≥ 85%. Aggregation already auto-accepts at 0.80 (atomic) and 0.90 (holistic), and a Jev-final cell is accepted at its gate. "High" is defined as "met the threshold that made it final", so the meter and the route can never disagree.
  - **Consequence:** a High grade on a holistic line reads ≥ 90%, and on an atomic line ≥ 80%. "Low" (< 60%) is a new display knob.
  - **Confirmed by the user on 2026-12-10** (§9 Q1).
- **ADR-70 — Confidence goes into a new export, not the marks file.**
  - **Decision:** the marks CSV is the school-facing mapping, pinned by TC-REG-03 including column order. Schools import it. Adding columns breaks importers, so confidence ships as a separate per-line CSV plus a workbook sheet.
  - **Open question Q2** (§9).
- **ADR-71 — Kept names beat mockup labels.**
  - **Decision:** the mockups were drawn for layout. The live walk and ~25 test files read B.10's names. Renaming them costs a paired test change for no teacher gain, and WCAG 2.5.3 rules out a visible label that differs from the accessible name.
  - **Effect:** §5.2 lists the replacements, and the mockups are corrected when the screens are built.
- **ADR-72 — "Destinations" moves to the sidebar.**
  - **Decision:** TC-UI-02 requires a "Destinations" navigation with eight links. The home's Go-to card duplicated the sidebar (VI-029), so the landmark label moves to the sidebar's "Grading day" group, whose eight stage links satisfy it.
- **ADR-73 — Answer-level AI decisions are built from stored rows.**
  - **Decision:** FR-CONSOLE-106 reads verdicts, aggregates and amendments, which already exist. The free-text search is a deterministic parser over the teacher's own names (question, criterion, student, level, lens words), so it works offline and costs nothing.
  - **Consequence:** a query it cannot parse is shown back as a plain text filter on quotes and names. It is never sent to a model.
- **ADR-74 — The blind sample stays blind.**
  - **Decision:** the confidence-everywhere rule (FR-UI-93) explicitly excludes `/review/blind`. A census asserts the absence of every AI field and of the `conf*` and `disagree` colours there (TC-UI-45 extended).

## 8. The live acceptance walk (real OpenRouter)

This is `docs/live-tests/05-console-teacher-walk.md`, re-stated for the rebuilt screens. It is
the acceptance journey for this delta. It runs after implementation with the key from `.env-dev`
(never echoed), a fresh data folder and the shipped `live-test.dev-ci.toml` (cost ceiling 5 USD).
Each "Must see" is checked at 1280×720 **without scrolling** (FR-UI-24) and again at 390×844 for
the steps marked 📱. The paid check (`test_live_teacher_walk.py -m live`) automates steps 0–4, 6
and 7. Steps 5 and 8 are the manual part.

| # | Teacher does | Must see |
|---|---|---|
| 0 | Start with `tools/start_live_console.py` | Daymark top bar; Home with FlowGraph, all nodes "Not started"; Class segment "None yet"; next-step hero "Set up a class" |
| 1 | Class: New class → **Class name** `eng7-class`, **made-up practice work**, four names → **Make the class** | Toast "Class eng7-class is ready"; master–detail lists four students by full name, each "No paper yet"; FlowGraph stage 1 Done "4 students"; Class segment names it 📱 |
| 2A | Author: upload three PDFs → **Show what we understood** → **Make the draft** | Per-file summary cards "Understood"; SegmentedProgress with elapsed time; no job id |
| 2A′ | Review draft: answer the open questions (`#answer-value`, **Send the answer**) → **Approve the package** → confirm | Checklist rail empty; modal confirm; toast "Published ENG7-READ-01, version 1 …"; Test segment "ENG7-READ-01 · Published"; stages 2–4 Done |
| 2B | Or import `eng7-read-01.aehpkg` → **Import the test** → Import | Dropzone dialog; published card "ENG7-READ-01 v1 · 3 questions · 8 points" |
| 3 | `/package/view` | RubricMatrix per question with teacher names; threshold bar "pass at 6 of 8" and "fail" below; no `C_Q` |
| 4 | Papers: `#papers-version`, `#papers-test`, `#papers-sheets` (4) → **Read the papers** → **Read them** | ProgressBar "N of 5"; then "4 papers ready to grade, 0 parked"; student table all "Read" |
| 4P | PS9 drill (class `ps9-class`, six sheets) | "3 ready, 3 parked"; Parked count 3 in sidebar, Review count separate; each parked card's lightbox opens; **Give it to this student** / **Release to scoring** / **Close as unresolvable** each work, with the note recorded |
| 5 | Run: **Start a new grading run** → **Start** | Tiles with estimated cost as main figure; modal repeats the cost; Monitor with stage pipeline, per-criterion counts, no per-student bar, cost so far |
| 6 | Monitor → **Mark the sample** → mark → **Finish** | Blind view: no AI level, confidence or vote anywhere; then You / The system comparison |
| 7 | Results | Overview tiles incl. "Confidence in the grades" (median + distribution); Students table with Lowest confidence and Q cells; each student's Total "y / 8" with the package grade name; R66 footer "Graded on your rubric …" 📱 |
| 7a | A student → per criterion | "Your rubric, <level>: <descriptor>"; quote; G1–G3 level + confidence; Final confidence + Based on; ← / → |
| 7b | Review queue → **Accept** one, Change one | VoteDots, per-grader confidence, final confidence; after the action "Confirmed by you" beside the pre-review confidence 📱 |
| 7c | Results › Questions, Q3 | Distribution with level names; Disputed and Low confidence counts equal the rows they filter to |
| 7d | Logs › AI decisions: type "Q3 answers where the graders disagreed" | Chips "Question Q3 · Graders disagreed"; rows = the Disputed rows of 7c; map squares outlined; decision panel timeline with confidence at each step |
| 7e | **How was this graded?** from a student | Opens AI decisions filtered to that student and question |
| 8 | Downloads: **Marks file (CSV)** (version 1), Excel, Grades with confidence (CSV), report, test PDF, backup | Each saves a file; the marks CSV has one row per student with the Results totals and its columns are unchanged; the confidence CSV has one row per student × criterion, with confidences equal to the screen's |

## 9. Open questions

| # | Question | Default used until answered |
|---|---|---|
| Q1 | Bands: should High mean "met the auto-accept threshold" (0.80/0.90, ADR-69), or a fixed 85%? | **Decided 2026-12-10: the auto-accept threshold** (ADR-69). |
| Q2 | Confidence in exports: a separate CSV + workbook sheet (ADR-70), or append columns to the marks CSV (breaks school importers)? | ADR-70 |
| Q3 | The blind sample hides the student's name (VI-218)? | Show it, as today; R21 copy unchanged |
| Q4 | Dark mode in this delta or later? | Tokens only (scaffold), no dark theme shipped |

## 9a. Consumed unchanged

This delta relies on the following without changing them. Their coverage stays in their own
plans:

- FR-UI-23 and FR-UI-25 (teacher copy)
- FR-CONSOLE-78 (the AI-calls read)
- FR-AGG-08 (the confidence inputs)
- R21 and R22 (blind sample and calibration)
- R62–R70 (product rules)
- CT-PROV-02, CT-PROV-10 and CT-PROV-15 (fixture provider and egress)
- SEC-14 (dependency inventory)

## 10. Handoff

This delta is stage 1. Next:

```bash
/create-test-plan docs/design/console_visual_design_delta.md
```

The test plan must:

- Carry §6's clauses as the contract and regression layer.
- Include §4's field inventory, checked value by value against a seeded world.
- Include §5's action inventory, with a census that enumerates the live DOM and fails on any control not in the table, or any control whose effect is not observed.
- Include the colour and blindness censuses.
- Include the reflow and budget census (WP-22).
- Use §8 as the paid acceptance journey.

Breaking changes to re-verify:

- TC-CONSOLE-74 and TC-HELP-09 (route count)
- TC-UI-02 (Destinations)
- TC-UI-25 (outcome locator)
- every dialog test (modality)
