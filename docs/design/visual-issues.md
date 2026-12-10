# Console visual issues — audit of 2026-12-09

Catalogue of visual and UI-design issues found on a live walk of `docs/live-tests/05-console-teacher-walk.md`, checked by an independent graphic-review pass. The rebuild plan that fixes these issues (work packages `WP-01`…`WP-22`) is [console-visual-rebuild-plan.md](console-visual-rebuild-plan.md). Screenshots cited by number are in [visual-audit/2026-12-09/](visual-audit/2026-12-09/).

## Context

The teacher console (React 19 SPA in `ui/src`, served from `src/aeh/console_assets/spa/`)
works end to end, but it is not presentable to customers:

- The palette is stone-grey with one blue accent.
- There is no brand or logo.
- Most controls are native and unstyled.
- Spacing is uneven.
- Pages run 3–7 screens long and are text-heavy.
- The nine-stage workflow is shown as a plain list.

This plan turns the audit of a real live walk into an explicit, test-safe rebuild that coding
agents can execute through this repo's own pipeline.

**Evidence.** Live walk of `docs/live-tests/05-console-teacher-walk.md` on 2026-12-09:

- Launched with `tools/start_live_console.py`, real OpenRouter key from `.env-dev`.
- Steps covered: class → Route A authoring → review → approve → read 4 papers → grading run
  (succeeded) → blind sample → review → results → downloads panel, plus every sidebar
  screen. A PS9 class with a Route-B import was added for the Parked drill.
- Captured with Playwright at 1440×900, plus 390×844 for mobile.
- Screenshots and metrics: `docs/design/visual-audit/2026-12-09\`.
  File names are cited per issue, e.g. `30-results.png`.
- Spent about $0.42 of OpenRouter credit (Jobs screen).

**Product context.** Read from `docs/agentic-evaluation-harness-for-education.md` §0. It drives the brand (B.2) and the product rules R62–R67 (B.1-10): overloaded teachers with 150–350 students, offline and solar-powered schools in Nigeria and India, an overnight batch on one staff-room machine, evidence-grounded feedback by morning, the teacher keeps authority, and the system shows its own doubt honestly.

**User decisions (2026-12-09).**

1. **Brand name:** **Daymark** (chosen by the user on 2026-12-10, from the options in B.2).
   It still needs a trademark and domain check in education software before public use.
2. **Visual character:** *calm, trustworthy edtech*:
   - deep indigo primary with a teal secondary
   - warm neutrals
   - soft cards and generous whitespace

**Measured baseline** (from the walk metrics):

| Screen | Height at 1440×900 | Other |
|---|---|---|
| Draft editor | 6154 px (6.8 screens) | 32 buttons, 1037 words |
| Review draft | 3512 px (3.9) | — |
| Results | 2741 px (3.0) | 19 buttons, 589 words |
| Results, mobile | 4686 px | page is 432 px wide on a 390 px viewport, so it scrolls sideways |
| Authoring preview | 2363 px | — |
| Home | ~1520 px | — |

Across the whole app:

- **Text colours:** 2 neutrals plus the status colours.
- **Fills:** white, pale green and pale stone.
- **Font weights:** 400 and 700 only.
- **Font sizes:** 14/16/20/26 px plus an off-scale 13.6 px.
- **Spacing:** almost all 4 px and 8 px.
- **Buttons:** every button is the same white outline except one blue primary.
- **Images:** 0.

---

# Issues catalogue

## A.1 Principle codes used below

| Code | Principle |
|---|---|
| **N1…N10** | Nielsen's heuristics: N1 visibility of system status · N2 match with the real world · N3 user control & freedom · N4 consistency & standards · N5 error prevention · N6 recognition over recall · N7 flexibility & efficiency · N8 aesthetic & minimalist design · N9 help users recover from errors · N10 help & documentation |
| **G-PROX / G-SIM / G-REG / G-CONT / G-FIG** | Gestalt laws: proximity · similarity · common region · continuity · figure–ground |
| **VH** | Visual hierarchy: one dominant element per view, size/weight/colour ranked by importance |
| **VR** | Von Restorff (isolation): the primary action must look different from the rest |
| **HICK** | Hick's law: more equal choices make decisions slower |
| **FITTS** | Fitts's law: target size and distance |
| **PD** | Progressive disclosure: show the essential first, details on demand |
| **CHUNK** | Chunking / Miller: group information into scannable units |
| **SCAN** | F/Z-pattern scanning: key info top-left, labels close to values |
| **TYPO** | Typographic scale, measure (45–75 characters per line), weights for hierarchy |
| **GRID** | Alignment to a column grid; a consistent content width |
| **RHYTHM** | Spacing rhythm on a 4/8-pt scale; related things closer than unrelated |
| **COLOR** | Colour roles (brand / neutral / semantic, the 60-30-10 rule); colour never the only signal |
| **DATA** | Data-ink ratio and choosing the right chart or table for the data (Tufte) |
| **JAKOB** | Jakob's law: users expect the patterns other apps use |
| **AEU** | Aesthetic–usability effect and brand trust |
| **A11Y-x** | WCAG 2.2 criteria: 1.3.1 info & relationships · 1.4.3 contrast · 1.4.10 reflow · 1.4.11 non-text contrast · 2.4.6 headings · 2.4.7 focus visible · 2.5.8 target size |
| **CLR-x** | This repo's console clarity rules: CLR-ID (no internal IDs in teacher text) · CLR-OUT (outcome visible without scrolling) · CLR-FMT (every input shows its format) |

**Severity:**

- **S1** blocks a customer demo.
- **S2** major: hurts comprehension or trust.
- **S3** minor polish.

The *WP* column names the Part B work package that fixes the issue.

## A.2 Global — brand, colour, type, components

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-001 | All | No product identity. The header says "Console" in plain bold text, the tab title is "Assessment console", and there is no logo, mark or brand colour. The app looks like an internal tool. | AEU, JAKOB, N2 | S1 | 02 |
| VI-002 | All | The palette is effectively monochrome: warm stone greys plus one stock blue (`#1d4ed8`). There is no brand primary, no secondary and no tinted surfaces, so nothing guides the eye. | COLOR, VH, AEU | S1 | 01 |
| VI-003 | All | Only two font weights (400 and 700) are bundled. Hierarchy is carried only by size and bold, so it reads "heavy or plain". There are no 500/600 weights for labels and subheads. | TYPO, VH | S2 | 01 |
| VI-004 | All | The type scale has only 4 steps (14/16/20/26 px) plus a stray 13.6 px. h1 (26 px) is barely larger than h2 (20 px) and card titles. There is no display size for page titles or KPI numbers. | TYPO, VH | S2 | 01 |
| VI-005 | All | The spacing scale is 4/8/16/24/40 with no 12, 20, 32 or 48 steps. Measured spacing is almost all 4 px and 8 px, so elements feel cramped inside cards and sections have no breathing room between them. | RHYTHM, G-PROX | S2 | 01 |
| VI-006 | All | All buttons look the same: white fill, grey 1 px border, 16 px text. Destructive (Delete, Remove, Take off list), secondary, tertiary and navigation actions are visually identical. Only one style of blue primary exists. | VR, G-SIM, N4, N5 | S1 | 03 |
| VI-007 | All | Native, unstyled controls throughout. "Choose File / No file chosen" boxes, OS radio buttons, browser selects and default textareas clash with the card styling and look dated. | AEU, N4, JAKOB | S1 | 03 |
| VI-008 | Package, Results, Blind, Help (14, 30, 28) | Links styled as buttons and buttons styled as links. Underlined link text sits inside a bordered button box ("See the questions and rubrics", "Mark examples", "View the page", every download). The affordance is ambiguous. | N4, G-SIM | S2 | 03 |
| VI-009 | All | Over-use of the bordered card. Every list row, form row, download and status line is its own white box with a border and shadow, often nested 2–3 levels deep (card in card in panel). This creates visual noise and leaves no figure–ground contrast. | G-FIG, N8, G-REG | S2 | 03 |
| VI-010 | All | The content column width changes from screen to screen and even within one screen. For example the column starts at x≈355, 381, 485, 526 or 546 px on Results, Settings, Authoring, Monitor-running and Help. Pages jump horizontally as you navigate. | GRID, N4 | S2 | 04 |
| VI-011 | All | The content is centred in a ~60 rem column, leaving a 150–250 px empty gutter between the sidebar and the content at 1440 px. The layout feels unanchored and wastes desktop width that tables and side panels could use. | GRID, AEU | S3 | 04 |
| VI-012 | All | There are no images, illustrations or icons beyond small lucide status glyphs. Empty states, hero areas and success states are plain text. | AEU, N8 *(reviewer: N1→N8)* | S3 *(reviewer: S2→S3)* | 02, 03 |
| VI-013 | All | No dark mode, and no `prefers-color-scheme` handling. Not required, but expected by modern SaaS buyers. | JAKOB, AEU | S3 | 01 |
| VI-014 | All | Status badges are pale tinted pills with icon and text ("Students listed", "Published", "Done"). Different entities use different words for similar states. In the header each pill is *detached* from its own select: the helper sentence sits between them, so the pill ends up against the next switcher's label (see VI-203). *(Corrected by reviewer.)* | G-SIM, G-PROX, N4 | S3 | 03 |
| VI-015 | All | Three different date formats: "Dec 9, 2026, 20:38:57" (Jobs), "10 Dec 2026" (package, past tests) and "2026-12-10" (status). The day also disagrees (9 vs 10) for the same event, because of timezone handling. | N4, N2 | S1 *(reviewer: S2→S1, a correctness and trust failure)* | 03 |
| VI-016 | All | Pluralisation shortcuts: "point(s)", "page(s)", "file(s)", "answer sheet(s)", "1 points". They read as machine output. | N2, AEU | S3 | 03 |
| VI-017 | Papers dialog, Run dialog (18, 23) | Money shown two ways: "0.020000 USD" (six decimals, code after the number) versus "$0.35". | N4, N2 | S2 | 03 |
| VI-018 | All | The favicon is a hard-coded blue square outside the token pipeline. It doesn't match any brand. | AEU | S3 | 02 |

## A.3 App shell — header, switchers, sidebar, notifications

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-020 | Header, all (03, 30) | The header wraps to 2–3 lines at 1440 px. Each of the three switchers has a permanent grey helper sentence beside it ("Choose the class to work with"…), so the run switcher drops to a second line and "Help" to a third. The header takes 100–150 px. | N8, VH, RHYTHM | S1 | 04 |
| VI-021 | Header | The "Help" button sits alone at the far right on its own row, disconnected from the bar. | G-PROX, GRID | S2 | 04 |
| VI-022 | Header | The context switchers are bare `<select>`s with bold labels and a status pill. Nothing tells you they form a hierarchy (Class → Test → Run). | G-CONT, N6 | S2 | 04 |
| VI-023 | Header (62) | The context is inconsistent. After switching the class to `ps9-class`, the run switcher still shows "eng7-class · ENG7-READ-01 · Dec 9" and the package still shows ENG7. The teacher can't trust what the screen reads. | N1, N4 | S1 | 04 |
| VI-024 | Header | Run labels are long concatenations ("eng7-class · ENG7-READ-01 · Dec 9, 2026") inside a select, which makes the bar wider and causes the wrap. | G-PROX, N8 | S3 | 04 |
| VI-025 | Sidebar, inner pages (05…) | The "stage strip" is nine boxes holding only a number and a tiny icon. The stage names appear only in a hover tooltip, so the strip can't be read without hovering. It takes about 350 px of prime vertical space for almost no information. | N6, N1, DATA | S2 *(reviewer: S1→S2)* | 04, 05 |
| VI-026 | Sidebar | The strip doesn't mark the current screen. On Papers or Test & rubrics, stage 2 shows a blue focus outline (leftover focus), not a "you are here" state. | N1, WCAG 2.4.8 Location *(reviewer)* | S2 | 04 |
| VI-027 | Sidebar | 16 flat text links in two unlabeled groups, with no icons, no section headers and no collapse. Operator pages (Jobs, Logs, Settings, System status) get the same weight as the teacher's daily path. | HICK, CHUNK, PD | S2 *(reviewer: S1→S2)* | 04 |
| VI-028 | Sidebar | The only active state is blue bold text. There is no active-row background or indicator bar. Hover is a colour change only (code-verified: `app.css` `.side-links a:hover`). The hit target is just the text. | N1, FITTS | S2 | 04 |
| VI-029 | Sidebar + Home (03) | Navigation is duplicated. The home's "Go to" card repeats 9 of the sidebar links as full-width bordered boxes. | N8, N4 | S2 | 05 |
| VI-030 | Toasts (14, 62) | The toast stack overlaps content. "Published ENG7-READ-01…" covers the "Your marked examples" paragraph. A free-floating "Clear notifications" button hangs under a single toast. | G-FIG, N8 | S2 | 03 |
| VI-031 | Class (62) | The sticky outcome banner sits on top of the class list mid-scroll, cutting a student row in half ("Jonas Berg" clipped). It repeats the same text as the toast shown at the same moment ("Class ps9-class is ready" twice). | G-FIG, N8, CLR-OUT | S1 | 03 |
| VI-032 | Papers reading (19) | The outcome banner renders inside a panel. It breaks the panel's border and pushes the whole form down, leaving an empty band under the h1 (layout shift). | G-REG, N1 | S2 | 03 |
| VI-033 | Help panel (41) | The help drawer has no scrim or backdrop. It clips the page content behind it (the Impact sentence and the stage action links are cut off: "re-grad…", "Revie…", "Exp…"), and there is no slide-in, no title bar treatment and no width rule. | G-FIG, JAKOB | S2 | 04 |

## A.4 Home — "Your grading day"

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-040 | Home (03, 40) | The workflow is a vertical list of nine identical cards, about 1000 px tall. It doesn't show the real structure: class and package are independent tracks that join at "Upload the papers". It doesn't group the phases (Prepare → Read → Grade → Deliver), and you can't see the whole flow at a glance. | DATA, G-CONT, CHUNK, N1 | S1 | 05 |
| VI-041 | Home | No single dominant next step. "Next: …" is a plain sentence in body text, and next actions are blue text links tucked at the bottom-right of each card. There is no primary button. | VH, VR, FITTS | S1 | 05 |
| VI-042 | Home (40) | Wrong or stale information. Stage 4 shows "Done" but still offers "Review and approve". The "Go to" card says "test: no test yet" and "last run: none yet" after everything is done. Stage 9 shows a *pause* glyph for "Queued". | N1, N4 | S1 | 05 |
| VI-043 | Home | The Done rows are pale-green filled cards. Eight near-identical green bars plus one white "Queued" row give no sense of progress (no % complete, no progress line). *(Corrected by reviewer.)* | DATA, N1 | S2 | 05 |
| VI-044 | Home | "Impact: Editing the grading guide means 4 already-graded papers need re-grading." is shown as a body line with the same weight as "Next". It is a warning, but it isn't styled as one. | COLOR, VH | S2 | 05 |
| VI-045 | Home | No overview metrics (students, papers read, graded, flagged, cost so far) and no recent activity. The home is not a dashboard. | N1, DATA, JAKOB | S2 | 05 |
| VI-046 | Home | The "Go to" card's links are underlined text inside bordered boxes (see VI-008). No page has a subtitle line under its h1, so purpose and context aren't stated anywhere. *(Restated after review.)* | N4, G-SIM | S3 | 05 |

## A.5 Set up a class

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-050 | Class (62) | Every student row has 2 inline buttons (Correct name, Take off list). Six students produce 12 identical chip buttons, a wall of repeated controls. These should be a row overflow menu or hover actions. | HICK, N8, PD | S2 | 06 |
| VI-051 | Class | "Delete this class…" sits flush beside "Add students" and has the same neutral style. A destructive action has no visual distinction or separation. | N5, VR, G-PROX | S1 | 06 |
| VI-052 | Class | The "Make a new class" form is always shown in full under the existing classes, so the page grows to 1700 px. It should be a dialog or a collapsed "New class" action. | PD, N8 | S2 | 06 |
| VI-053 | Class | The form layout is broken. The labels column, the radio column and a right-floating helper sentence ("Choose one. This cannot be changed…") don't align. The third radio label wraps to two lines and the radio dot sits on the wrong baseline. | GRID, G-PROX | S2 | 06 |
| VI-054 | Class | The consent choice, an irreversible and legally important decision, is shown as three small OS radios with a grey footnote. It should be large choice cards with an explanation and a lock icon. | N5, VH | S1 | 06 |
| VI-055 | Class | Students are a plain bordered list. There are no avatars or initials, no count summary chip, and no table with paper-status columns. "no paper yet" is grey micro-text. | DATA, SCAN | S3 | 06 |
| VI-056 | Class | Each class is a huge card listing every student. With several classes the page grows without limit. There is no class list, master–detail layout or search. | CHUNK, PD | S2 | 06 |

## A.6 Set up a test package / import / test & rubrics

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-060 | Package (14) | The page stacks six unrelated cards (published tests, a "no draft" notice, marked examples, quality stats, a new-package link, import) in one column with no hierarchy. The main action, "Make a new package", is a blue text link inside a sentence, far down the page. | VH, VR, CHUNK | S1 | 07 |
| VI-061 | Package (14) | A notice card ("No package's setup holds a draft right now…") takes a full card for a negative non-event. | N8 | S3 | 07 |
| VI-062 | Package (14) | The published test row reads "ENG7-READ-01  ENG7-READ-01 version 1": the name is repeated, the version is a grey suffix and there is no thumbnail or summary (questions, points, date). | N8, DATA | S2 | 07 |
| VI-063 | Import (64) | *Merged into VI-170 by the reviewer (same root cause).* Shot 64 is kept as evidence. | — | — | 03 |
| VI-064 | Test & rubrics (15) | Rubric levels are bullet lists ("absent (0 point(s))", "present (1 point(s)) — …"). A rubric is naturally a matrix (levels × descriptors with points), and lists hide that structure. | DATA, CHUNK | S2 | 08 |
| VI-065 | Test & rubrics, Review draft, Student (15, 10, 31) | Internal criterion IDs shown to teachers: "C_Q1", "C_Q1_aspect1", "C_Q2", "line C_Q3". | CLR-ID, N2 | S1 | 08, 09, 13, 18 |
| VI-066 | Test & rubrics (15) | The grade policy "not yet a pass at least 0 of 8 / pass at least 6 of 8" is shown as two boxed rows. A threshold bar (0 to 8 with a pass marker at 6) would explain it at a glance. The policy sentence "Sum of criterion points, summed into…" is engineering prose. | DATA, N2 | S2 | 08 |

## A.7 Authoring — upload, preview, drafting

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-070 | Author (04, 05) | The drop zone is a dashed box with a native "Choose Files" button inside it. There is no icon, no hover or drag-over state, and no file-type chips. The two routes (from documents / empty draft) are stacked with the same weight. | JAKOB, AEU, VR | S2 | 09 |
| VI-071 | Author (05) | The uploaded-file rows are bare text plus a "Remove" button, with no file-type icon, size or progress indicator. "Reading..." is plain text with no spinner or skeleton. The rows use bottom hairlines while every other list in the app uses cards (inconsistent). | N1, N4 | S2 | 09 |
| VI-072 | Author preview (06) | "What we understood" dumps the full raw extracted text of three PDFs (952 words, page grows to 2363 px), with odd numbering ("1. Page 1Assessment:…" — no space after "Page 1") and an amber/brown-bar warning repeated three times. It should be a summary per file (pages, words, detected questions) with an expandable text preview. | PD, N8, CHUNK | S1 | 09 |
| VI-073 | Author preview (06) | The extracted text is cut off mid-line by a fixed-height box with no fade or "show more", so it looks broken. | N1, AEU | S2 | 09 |
| VI-074 | Author running (08) | The drafting progress is the sentence "Drafting — 3 of 3 — attempt 1 of 2 — 3 s so far" in a card. There is no progress bar, no step list and no illustration. A green "staged" banner shows the job ID "authoring-f9c0734b2372" and says the draft is "written under the authoring folder". | N1, CLR-ID, N2 | S1 | 09 |

## A.8 Review the draft / edit the package

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-080 | Review draft (10) | The one thing the teacher must do — answer "A few questions before you approve" — is at about y=2200 of a 3512 px page, below every question and criterion card. The "Missing piece" note is a small yellow strip. | VH, N1, SCAN | S1 | 10 |
| VI-081 | Review draft (10) | The page repeats the same content three times: question cards, criterion cards, then "The whole package" summary listing the questions and levels again. | N8, CHUNK | S2 | 10 |
| VI-082 | Review draft (10) | A formatting bug in the summary: "Q1. ; absent (0), present (1); absent (0), present (1)". | N2, AEU | S2 | 10 |
| VI-083 | Review draft (10) | The "Approve the package" button is a disabled grey outline near the bottom, followed by yet another card ("Not what you meant?"), with its blocking reason in grey micro-text beside it. There is no sticky action bar and no checklist showing what is left. | VH, N1, FITTS | S1 | 10 |
| VI-084 | Review draft (10) | Each criterion card has a lone "Change" button above its level list, so the control sits before the content it changes. | G-CONT, SCAN | S3 | 10 |
| VI-085 | Draft editor (11) | 6154 px long: 32 buttons and 1037 words. Every question and grading point is fully expanded as a form, each with "Move up / Move down / Remove". There is no list–detail pattern, no drag handles and no collapsed rows. | PD, HICK, N8 | S1 | 11 |
| VI-086 | Draft editor (11) | Each field has a label above, a format line below and an input in between, with uneven gaps. Long grey helper paragraphs ("The score levels are chosen, never typed…") repeat on every grading-point card. | RHYTHM, N8 | S2 | 11 |
| VI-087 | Draft editor (11) | "Stage the change", "Stage the new question" and "Stage the grading point" — Git jargon. The page ends with a "Back to the review · Back to the wizard" mixed link/button pair. | N2, N4 | S2 | 11 |
| VI-088 | Draft editor (11) | Removing is the same visual weight as moving. "Remove this question" has no danger styling. | N5, VR | S2 | 11 |

## A.9 Load papers / Parked

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-090 | Papers (17) | A two-column form with labels left, controls middle and helper text floating at the right edge. The helper text sits far from its field, so the eye zig-zags. | G-PROX, SCAN | S2 | 12 |
| VI-091 | Papers (17, 20) | Native file inputs for the test paper and the answer sheets. There is no drop zone and no per-file status icons. The chosen-file list repeats "answer sheet, 2 KB" on every row. | JAKOB, AEU | S2 | 12 |
| VI-092 | Papers reading (19) | The progress bar is 190 px wide, thin and grey, inside a card with "1 of 5 done / reading E7-001-strong.pdf". There are no per-file states (queued / reading / read / parked) on the student list. A "Papers not filed under a student (1)" disclosure appears mid-read. | N1, DATA | S2 | 12 |
| VI-093 | Papers (20) | The student list shows "read" as grey micro-text plus an outlined "Remove paper" chip per row. The success state isn't green or ticked. "Uploaded files: …" is a long comma-joined line. | COLOR, N1, N8 | S2 | 12 |
| VI-094 | Papers (17) | "Wrong test paper? Replace it" is a chip button inside a sentence. The disabled "Read the papers" carries its reason ("Choose the answer sheets first") floating to the right. | G-PROX, N4 | S3 | 12 |
| VI-095 | Papers with parked papers (67) | Every student row repeats a full re-assignment control: "Not theirs? Give the paper to [select] Choose the student this paper belongs to [Move] [Remove paper]". Five of the six rows carry it: 5 selects and 10 row buttons, 13 buttons on the page *(corrected by reviewer)*. The parked rows are only grey text "parked (incomplete)", with no warning colour or icon. | HICK, PD, COLOR | S1 | 12 |

## A.10 Start a run / Monitor / Jobs / Logs

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-100 | Run start (22, 23) | The estimated cost, the key decision input, is buried mid-sentence in a dialog paragraph ("…Settings profile: dev-ci. Estimated cost: about $0.35."). It isn't a prominent figure. "Settings profile dev-ci" exposes an internal profile name. | VH, CLR-ID, N2 | S1 | 14 |
| VI-101 | Run start (22) | A sparse page: one card holding two key–value lines and a full-width select. There is no summary of what will be graded (4 papers, 3 questions, judges) and no preview tiles. | DATA, N1 | S3 | 14 |
| VI-102 | Monitor (24, 27) | Progress is the raw string "done: 14, in flight: 2, pending: 32, quarantined: 0, escalation rate so far: 0". There is no progress bar or ring, no stage pipeline and no ETA. "quarantined" and "escalation rate" are engineering terms. | N1, DATA, N2 | S1 | 15 |
| VI-103 | Monitor (24, 27) | Pause, Stop, Cancel and Delete are four equal outline buttons, side by side. Delete has no danger style and no separation. All four are still shown after the run is Done. "Revision 2." / "Revision 4." is meaningless to a teacher. | N5, VR, HICK, N2 | S1 | 15 |
| VI-104 | Monitor (24 vs 27) | The content column narrows while the run is running (x 526–1111) and widens when it is done (x 355–1283). The layout jumps. | GRID, N4 | S2 | 04, 15 |
| VI-105 | Monitor (24) | "The grading run — Running." and "Reading the papers" float as two loose lines between the banner and the cards, with no visual status component. | VH, G-REG | S2 | 15 |
| VI-106 | Jobs (09, 34) | The table has inconsistent cell styling (bold first column, the rest regular) and no zebra or hover. Values wrap badly ("58 of / 58", "2 min 1 / s", "Reading the / papers"). Numbers are left-aligned and not tabular. Progress is text, not a bar. "Grade again" and "Details" are stacked buttons that grow the row. | DATA, GRID, TYPO | S2 | 16 |
| VI-107 | Logs (35) | The run log is a list of bordered cards with no timeline (no time rail, icons or connectors). Some rows have timestamps and some don't. "Copy this page for support" is a large button next to the filter. | DATA, N4 | S3 | 16 |

## A.11 Blind sample / Review queue

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-110 | Blind (28) | "Finish" and "Skip and see results" sit *above* the answer to be marked, so the eye meets the exit before the task. "Finish" is a disabled outline and "Skip" an enabled outline, so the primary/secondary roles are inverted. | SCAN, VR, N5 | S1 *(reviewer: S2→S1, a core trust flow)* | 17 |
| VI-111 | Blind (28) | The rubric levels are small OS radios with long inline descriptions. The answer text is a grey-ruled blockquote with no paper-like presentation. "View the page" is a link in a button box. Marking progress is only the plain text "0 of 1 marked", with no visual progress indicator *(corrected by reviewer)*. | FITTS, DATA, N1 | S2 | 17 |
| VI-112 | Review queue (29) | "I have [30] minutes [Go]" — a time-budget control styled as a primary blue button, competing with the item's own primary "Accept". There are two primaries on one screen. | VR, VH, N4 | S2 | 17 |
| VI-113 | Review queue (29) | Grader disagreement is shown as text ("None — chosen by Grader 2 … Change (proposed) — chosen by Grader 1, Grader 3"). A small vote visual (dots per level) would show the split immediately. | DATA, N6 | S2 | 17 |
| VI-114 | Review queue (29) | "Accept / Change / Skip" have equal visual weight, except that Accept is blue. "Change" is enabled-looking but works only after choosing a level. A long paragraph "10 of those 30 minutes are reserved…" precedes the work. | VH, N8 | S3 | 17 |
| VI-115 | Review queue (29) | Internal IDs and machine text: "line C_Q3", "No student-work evidence was provided for C_Q3". The footer reads "settings an online AI service, test setup · graders three AI graders and Jev" (garbled grammar, product codename "Jev"). | CLR-ID, N2 | S1 | 17 |

## A.12 Results

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-120 | Results (30) | A 2741 px page, 19 buttons and 589 words, holding seven different jobs in one column: status, agreement, run stats, charts, flagged, student list, downloads, review window. There are no tabs or sections, and no summary at the top. | PD, CHUNK, N8 | S1 | 18 |
| VI-121 | Results (30) | Students are shown as stacked cards. A class result is a table: one row per student with columns Total, Grade, Q1, Q2, Q3 and Flags, sortable. The cards repeat "How each line was scored" three times per student (12 on the page). | DATA, JAKOB, SCAN | S1 | 18 |
| VI-122 | Results (30) | The charts are tiny 90 px bars placed ~500 px from their labels. The class-average bars all use one colour. The pass / not-yet-a-pass distribution uses the same blue for both bars and the same length for 2 and 2, so no semantic colour or count scale is visible. | DATA, G-PROX, COLOR | S2 | 18 |
| VI-123 | Results (30) | A contradictory status line: "Total grade: 4–7 of 8 (50%–87.5%) (not yet a pass–pass) until the answers are checked   Final". The range, the pending note and "Final" sit together. "confidence 0%" is shown on a final mark. | N1, N2 | S1 | 18 |
| VI-124 | Results (30) | The filter toolbar is misaligned. The labels ("Find a student", "Score level", "Flag", "Sort students") sit at different baselines. Three of them have a grey helper line under the select and "Find a student" has none, which is part of why the baselines differ. It spans two rows. | GRID, N8 | S2 | 18 |
| VI-125 | Results (30) | Six downloads, each a separate bordered card holding one underlined link. There are no file-type icons, no grouping (Spreadsheets / Reports / Test backup) and no split-button. "Marks version" is a free numeric input (1–99) with a two-line explanation instead of a select of the available versions. | HICK, N6, N8 | S2 | 18 |
| VI-126 | Results (30) | "Review window" (a setting) and "Whole-grade sample" (an action) sit inside the results flow. Settings and actions are mixed with reporting. | CHUNK, PD | S3 | 18 |
| VI-127 | Results, mobile (51) | The page is 432 px wide on a 390 px viewport, so it scrolls horizontally. The per-question chips overflow. | A11Y-1.4.10 | S1 | 18, 21 |

## A.13 Student detail

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-130 | Student (31) | There is no student header (no avatar or initials, no big score, no pass badge). "Ines Moreau — total 8, final." and "Total grade 8 / 8 (100%) — pass." are two grey sentences, saying the same thing twice. | VH, N8 | S1 | 13 |
| VI-131 | Student (31) | Raw reader markup reaches the teacher: `<unresolved>a...</unresolved>` appears inside quoted evidence. | N2, AEU, N9 | S1 | 13 |
| VI-132 | Student (31) | The feedback card text is limited to ~40 rem inside a wider card, leaving a large empty right half. The feedback itself is meta-commentary ("the available record identifies the criterion…"). The visual issue is the empty half; the content issue is out of scope and goes to grading. | GRID | S2 | 13 |
| VI-133 | Student (31) | Every criterion has two disclosures ("Change a final grade", "Details") and a "How was this graded?" link per question. The evidence is a bullet list of italic blockquotes with an empty circle bullet *and* a left rule (double marker). | N8, G-SIM | S2 | 13 |
| VI-134 | Student (31) | No visual score per question (no progress bar or level chips), and no way to see the scanned page next to the marks (no side-by-side view). | DATA, N6 | S2 | 13 |

## A.14 Settings / System status / Help / Past tests / Issues

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-140 | Settings (36) | Model inputs are truncated ("openrouter\|openrouter/openai/gpt-6-luna@2…"), with the format "provider\|build" shown to users. Engineering knobs ("Token bytes ratio", "Prefix token ceiling", "Citation question limit") sit beside teacher-level settings, with no grouping or "Advanced" section. | PD, N2, CLR-ID | S2 | 19 |
| VI-141 | Settings (36) | "Everything the console uses" is a 20-row key–value list mixing model IDs, budgets and "Configured ✓". It needs grouping into cards (Models, Grading thresholds, Budget, Security). "Save / Discard" are both disabled outlines (no sticky save bar). | CHUNK, N1 | S2 | 19 |
| VI-142 | System status (37) | Six "not measured yet" rows each in its own bordered card. The "Decision engine jev / Cohort ledgers 1 / Package files 1" names are internal terms. There are no health indicators (green/amber dots) or summary tiles. | DATA, CLR-ID, N8 | S2 | 19 |
| VI-143 | Help (38) | A narrow (~545 px) column centred on a wide page. The manuals are a plain link list, The disabled "Ask the assistant" button is white bold text on a pale-blue fill: it reads as half-enabled, with no reason shown. Disabled controls are exempt from WCAG contrast, so this is an affordance problem. | GRID, N1, AEU | S3 | 19 |
| VI-144 | Past tests (39) | The single result row is an underlined link sentence with loose values ("Dec 9, 2026 – Dec 9, 2026  Done  4 students graded"). It should be a table. A "How well this test has been marked" card is mixed in. | DATA, JAKOB | S2 | 19 |
| VI-145 | Issues (32) | A single card in a narrow column, centred differently from other pages. The tag line "Information · second opinion" is in lowercase jargon. There is no list or table pattern for many issues, and no severity colour stripe. | GRID, N4 | S3 | 16 |

## A.15 Dialogs, feedback, states

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-170 | All confirmations (07, 12, 18, 23, 64) | Confirmations are *not modal*. They render as a card at the end of the page content, so the teacher has to scroll to find them. There is no backdrop, no focus trap, no centring in the viewport, and no danger variant for destructive confirmations. | N1, G-FIG, JAKOB, N5 | S1 | 03 |
| VI-171 | All | Three message tiers (toast, sticky banner, inline) often fire together with the same text. They are visually similar green boxes, and sticky banners overlap content (VI-031). | N8, N4 | S2 | 03 |
| VI-172 | All | Disabled buttons carry their reason as grey text floating beside them, at mixed alignment ("Fill in "Class name" first.", "Change a setting first."). Consider tooltip plus helper below, aligned. | G-PROX, RHYTHM | S3 | 03 |
| VI-173 | All | Loading states are text ("Reading...") or nothing. There are no skeletons, although FR-UI-14 calls for skeletons. Empty states are a sentence in a card with no illustration or call to action. | N1, AEU | S2 | 03 |
| VI-174 | All forms | Inputs are 1 px stone borders on white, low-contrast (border `#d6d3d1` on `#ffffff` ≈ 1.4:1, under the 3:1 that WCAG 1.4.11 expects for component boundaries). Focus is a soft blue glow only. | A11Y-1.4.11, WCAG 2.4.13 Focus Appearance | S1 *(reviewer: S2→S1; procurement requires AA)* | 01, 03 |

## A.16 Mobile / tablet

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-180 | Mobile home (50) | No mobile navigation pattern. All 16 sidebar links render as a full list above the page content. The page title starts at y≈800, and there is no hamburger, drawer or bottom bar. | JAKOB, N8, PD | S2 *(reviewer: S1→S2; demos are on desktop)* | 21 |
| VI-181 | Mobile (50, 51) | The header stacks into seven lines (~280 px): labels, selects, helper sentences, pills, Help. | N8, JAKOB | S2 | 21 |
| VI-182 | Mobile results (51) | The stage strip becomes a 4-column grid of number boxes. The chart labels wrap ("Q1 — average 1.3 / 2 / (63%)"), and the cards scroll sideways (VI-127). *(Corrected by reviewer.)* | DATA, A11Y-1.4.10 | S2 | 21 |

## A.17 Copy density (visual consequence)

| ID | Where | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-190 | All | Every screen leads with explanatory paragraphs (Package import, Review queue, Results downloads, Settings). Teachers scan; paragraphs above controls push the work below the fold. Rule: one-line subtitle under the h1, helper text in tooltips or `(i)` popovers, long explanations in the Help drawer. | N8, PD, SCAN | S2 | all |
| VI-191 | All | Labels are long sentences ("Test these papers answer", "Answer sheets (one PDF per student)", "Student for the report"). Short labels plus a format line are easier to scan. | TYPO, SCAN | S3 | all |

## A.18 Parked, Mark examples, PS9 drill (filled from extra captures)

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-150 | Parked (68) | Each parked paper is a tall card. The reason headings ("Missing pages or answers" appears twice, for different causes) are plain bold text with no severity stripe or icon, and grey bullet advice is repeated per card. | G-SIM, COLOR, N8 | S2 | 12 |
| VI-151 | Parked (68) | The scanned-page evidence shows as three ~150 px thumbnails stacked vertically, each captioned "The mark as scanned". They are unreadable at that size, there is no zoom or lightbox, and they push the actions 700 px down. | DATA, FITTS, N6 | S1 | 12 |
| VI-152 | Parked (68) | Each card has 3–4 equal outline buttons (Upload a replacement / Give it to this student / Release to scoring / Close as unresolvable). The resolving action isn't primary, and the terminal action "Close as unresolvable" has no danger styling. | VR, N5, HICK | S2 | 12 |
| VI-153 | Parked (68) | "(recorded as 'unmatched')" exposes a system state in teacher copy. The "Your note (optional)" field and its helper line are repeated on every card. | CLR-ID, N8 | S3 | 12 |
| VI-154 | Mark examples (69) | The four-step process is laid out as inline text ("1. Upload unmarked copies (0 uploaded)  2. Mark each paper…  3. …  4. …") that wraps onto two lines. It should be a horizontal stepper. "Skip this step" sits above the task, beside a grey footnote. | DATA, SCAN, JAKOB | S2 | 07 |
| VI-155 | Mark examples (69) | A third copy of the consent radio group (also on Class and Papers), each styled slightly differently. Two more native file inputs. | N4, G-SIM | S2 | 07 |
| VI-156 | Package (63) and header (67) | The switcher's package doesn't follow the class: on ps9-class it stays ENG7-READ-01 and the run stays the eng7 run (same root cause as VI-023). The Papers screen then defaults to the wrong test. | N1, N5 | S1 | 04 |

## A.19 Reviewer additions

An independent graphic-reviewer agent checked about 75 catalogue items against the screenshots. It corrected 16 descriptions (marked *corrected by reviewer* above), re-cited 11 principles and changed 8 severities. It also found these issues, all marked [reviewer]:

| ID | Where (shot) | Issue | Principles | Sev | WP |
|---|---|---|---|---|---|
| VI-200 | Home vs inner pages (03/05) | The sidebar links jump about 354 px vertically between Home (no strip) and every other page (strip above). Nothing stays in a fixed place. | N4, JAKOB | S2 | 04 |
| VI-201 | All | No Home entry in the sidebar. "Console" doesn't look clickable, so there is no visible way back to the dashboard. | N3, JAKOB | S2 | 04 |
| VI-202 | Student, Mark examples, Review draft, Editor, Author (31, 69, 10, 11, 05) | No highlighted sidebar item, breadcrumb or back link. Student detail's h1 is just "Student", with no "← Results" and no prev/next student. | N1, N3 | S2 | 04, 13 |
| VI-203 | Header (03, 14, 50) | Status pills sit after the helper sentence and touch the *next* switcher's label. On mobile "Published" wraps onto the "Grading run" line, so the pill reads as belonging to the wrong field. | G-PROX | S2 | 04 |
| VI-204 | Header and stages (19, 24, 27, 40) | No status-colour map. "Ready" (a positive state) is info-blue like "Running". "Published", "Graded" and "Done" are green. "Queued" is grey with a pause glyph. | COLOR, G-SIM | S3 | 01, 03 |
| VI-205 | 05, 14, 20, 62 | Row actions follow text of varying length instead of sitting in a right-aligned column. "Remove" lands at x 707/741/677, and "Remove paper", "Correct name" and "Take off list" stagger per row. | GRID, G-SIM | S2 | 03, 06, 12 |
| VI-206 | 17, 20, 62, 67 | Three unrelated control sizes: 38 px buttons, ~24 px chip buttons and ~18 px mini-selects (below the 24 px minimum), plus the OS "Choose File". | N4, A11Y-2.5.8 | S2 | 03 |
| VI-207 | 07/23/64 vs cards; 36, 52, 62 | Radii vary: dialogs ~12 px, cards ~6 px, chips ~4 px. Settings and "Make a new class" use a fieldset with a legend breaking the border, a container style used nowhere else. | G-SIM, N4 | S3 | 01, 03 |
| VI-208 | Review draft, Blind (10, 28) | Question, criterion and answer cards have a stone-grey fill while every other card is white. The fill means nothing. | G-SIM, COLOR | S3 | 03 |
| VI-209 | Home (03, 40, 50) | The mint "Done" cards on the stone background have weak edges and blend into the page, while the white "Not started" cards stand out. Finished work gets more emphasis than open work: backwards. | G-FIG | S3 | 05 |
| VI-210 | Results (30) | "The run", "Average by question", "Grades", "Time taken" and "Flagged" float on the page background between carded sections. Chart captions are indented ~37 px from their headings for no reason. | G-REG, GRID | S2 | 18 |
| VI-211 | Results (30) | Flags aren't carried into the student list. Jonas Berg (low confidence) has no flag badge, and "confidence 0%" looks identical to "99%". | VR, COLOR, N1 | S2 | 18 |
| VI-212 | 17, 30, 35, 36, 62, 69 | Form labels have no single style: bold in a two-column grid in some places, regular inline in others, 14 px bold on Logs. The same consent question is bold on Class and regular on Mark examples. | N4, G-SIM, TYPO | S2 | 03 |
| VI-213 | 30, 36, 05 | Input width doesn't match the value. "Marks version" (1–99) is ~435 px wide and "Hours" ~415 px, while the package name is 233 px. Settings inputs have ragged right edges (x 917–1066). | GRID, N5 | S2 | 03, 18, 19 |
| VI-214 | Settings, Start run (36, 23) | Key–value columns break. Long labels push values off the value column. On Start run the "Class" and "Settings profile" values are inline while the select sits on a separate column. | GRID, SCAN | S2 | 14, 19 |
| VI-215 | Review draft, Help (10, 38) | A resizable multi-line textarea is used for a 1–80 character approver name. | N4 | S3 | 10 |
| VI-216 | Blind, Class (28, 62, 52) | Wrapped radio labels have no hanging indent: the second line starts under the dot. On mobile the label text starts above its radio. | TYPO, GRID | S3 | 03 |
| VI-217 | 15, 28, 29 | One rubric-level choice appears in three forms: vertical radios (Blind), horizontal inline radios (Review), bullets (Test & rubrics). | N4, G-SIM | S2 | 03 (RubricMatrix) |
| VI-218 | Blind (28) | The blind item shows the student's name ("Jonas Berg — Q3"), which invites bias. "Page 1 of 1" sits inside the answer's blockquote rule, so it reads as the student's text. *(Anonymising is a product decision for the design delta: check it against R21 and FR-UI-40..54 copy.)* | N2, G-REG | S2 | 17 |
| VI-219 | Review queue (29) | "What the paper shows" sits ~8 px below the paragraph above and ~24 px above its own content. The spacing is inverted. | G-PROX, RHYTHM | S3 | 17 |
| VI-220 | Student (31) | "How was this graded?" is a bold 20 px underlined link and outranks the score "Q1 — 2/2" beside it. | VH | S2 | 13 |
| VI-221 | Long pages (07, 41) | The header isn't sticky, so the class / test / run context scrolls away on 3–7-screen pages. | N1 | S2 | 04 |
| VI-222 | Review draft, Editor (10, 11) | The header says "Test package: None yet" while a draft package is open and being edited. | N1, N4 | S2 | 04 |
| VI-223 | Past tests, Class (39, 62) | Class can be chosen in more than one place. Past tests has its own "Class" select duplicating the header, and the two can disagree. "Work with this class" is styled exactly like "Add students". | N4, N6 | S2 | 06, 19 |
| VI-224 | 27, 34, 35 | Counts for the same job disagree, with no units: "done: 58" (Monitor), "5 of 5" / "58 of 58" (Jobs), "24 done" / "34 done" (Logs), all for 4 students. | N4, N2 | S2 | 15, 16 |
| VI-225 | System status (37) | "The console serves no run." contradicts the header, which shows a finished ("Done") run. | N1 | S2 | 19 |
| VI-226 | 67, 68 | The sidebar "Parked" link has no count badge although 3 papers are parked. The only signal is amber triangles on stages 5 and 6. | N1 | S2 | 04 |
| VI-227 | Editor (11) | "The points it carries" is a subhead over one field. The "The grade table" h2 has no table. The criterion point fields show the placeholder "e.g. 6" although review showed 1 point, so they look empty. | N8, N1 | S3 | 11 |
| VI-228 | Load papers (17) | The test paper is listed inside the answer-sheets file list. The test-paper helper sits on the left below its row; the other helpers sit in the right column. | G-REG, G-PROX | S2 | 12 |
| VI-229 | Author (05, 06) | "Make the draft" is an enabled primary while all three files still say "Reading…". After the preview opens, the only action sits ~1500 px above the content it depends on. | N5, SCAN | S2 | 09 |
| VI-230 | Monitor (24, 27) | Pause / Stop / Cancel / Delete are 2 px apart and read as a segmented toggle, not four separate commands. | G-SIM | S3 | 15 |
| VI-231 | Run start (23) | The button text changes at each step: "Start a new grading run" → dialog title "Grade class eng7-class" → confirm "Start". Two blue primaries are visible at once. | VR, N4 | S2 | 14 |
| VI-232 | Jobs (34) | Every table cell is boxed, including vertical rules (heavy data-ink). "Cost, US dollars" wraps to two lines although the values already show "$". | DATA | S3 | 16 |
| VI-233 | 08, 15, 30, 62, 69 | Capitalisation is inconsistent: lowercase grade labels used as headings ("pass"), consent options in lowercase on Class but sentence case on Mark examples, a sentence that continues lowercase after a full stop (08), "Choose Files" in Title Case. | N4, TYPO | S3 | 20 |
| VI-234 | 14, 15, 28, 29 | Lines run ~120–130 characters in the 928 px column (rubric descriptors, intro paragraphs). | TYPO (measure) | S2 | 01, 04 |
| VI-235 | Help (38 vs 41), toasts | The manuals list is styled differently in the drawer and on the page. Close is a "Close" text button in the drawer and an ✕ icon on toasts and banners. | N4 | S3 | 04, 19 |
| VI-236 | 03, 10, 30 | Links have four styles: bold underlined, bold plain, regular underlined, and blue underlined student names on Results vs bold black names elsewhere. | N4, G-SIM | S3 | 03 |
| VI-237 | 17 vs 19/20, 38 | The disabled style changes a button's role. "Read the papers" is blue primary when enabled but grey outline when disabled, so the page loses its primary. "Ask the assistant" is disabled as a pale-blue fill instead. | N4, VR | S3 | 03 |
| VI-238 | Author preview (06) | Extracted lines switch between bold and regular at random (model-answer Q-lines). It looks like rendering noise. | N8 | S3 | 09 |

**The reviewer's top-5 levers.** They match WP-01/03 (tokens + kit), WP-04 (shell), WP-03 (modals + feedback tiers), WP-10/11/13/18 (table- and summary-first pages) and WP-20 plus a trust clean-up (IDs, raw markup, contradictory statuses, dates). The trust clean-up items (VI-015, 042, 065, 115, 123, 131, 225) are scheduled **first** within their work packages, because customers notice them before anything else.
