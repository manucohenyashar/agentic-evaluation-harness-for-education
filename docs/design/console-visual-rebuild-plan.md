# Console visual redesign — issue catalogue + rebuild plan

> **For the executing agent.** This file has two parts. **Part A** is the visual-issues catalogue
> (each issue has an ID, `VI-###`). **Part B** is the rebuild plan. Its work packages
> (`WP-##`) cite the VI-IDs they close, and each one lists acceptance criteria that can be
> checked. **Step 0:** before anything else, write Part A verbatim to
> `docs/design/visual-issues.md` (plan mode allowed only this file to be written).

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
- Screenshots and metrics: `docs/design/visual-audit/2026-12-09/`.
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

# PART A — Visual issues catalogue (`docs/design/visual-issues.md`)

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
| VI-106 | Jobs (09, 34) | The table has inconsistent cell styling (bold first column, the rest regular) and no zebra or hover. Values wrap badly ("58 of / 58", "2 min 1 / s", "Reading the / papers"). Numbers are left-aligned and not tabular. Progress is text, not a bar. "Grade again" and "Details" are stacked buttons that grow the row. | DATA, GRID, TYPO | S2 | 19 |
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

---

# PART B — Rebuild plan

## B.0 How to execute this plan (pipeline: CLAUDE.md "Pipeline ownership")

Do not hand-make the downstream artifacts. Go through the repo's own chain:

| Step | Who | Output |
|---|---|---|
| 0 | executing agent | `docs/design/visual-issues.md` = Part A verbatim. Copy the cited screenshots, down-scaled to ≤1440 px wide as PNG, into `docs/design/visual-audit/2026-12-09/`, so the audit survives the scratchpad being cleared. |
| 1 | `/detailed-design-generator` | `docs/design/console_visual_design_delta.md`, which turns B.2–B.6 into requirements: new `FR-UI-7x` (design system, brand, shell, flow graph, per-screen layouts), `NFR-UI-08..` (responsive, motion, density) and the `CT-UI-12..` contracts. It must also state each existing requirement this delta *amends* (FR-UI-02 hub cards → dashboard; FR-UI-09 stepper → flow graph; FR-UI-10 header; FR-UI-14 message tiers; FR-UI-36 format-line placement for the header switchers). |
| 2 | `/create-test-plan` | Test cases for the delta, plus updates to the existing browser tests whose class names, DOM or fold positions change (B.1 lists them). |
| 3 | `/plan-to-issues` | One `type:story` + `type:test` pair per work package in B.7. Each carries `Goal:`, `Traces to:` and `Depends on:` lines. |
| 4 | `/work-backlog` → `/fix-issue`, `/write-tests` | Implementation. Stories never edit tests (CLAUDE.md "Test authorship"). |
| 5 | B.9 verification | Includes the paid live acceptance check, because this is a large change to the console. |

## B.1 Hard constraints (repeat these in every work package's acceptance criteria)

These come from the existing tests and requirements. Breaking one turns the gate red.

1. **Tokens are the only source of values (NFR-UI-02, TC-UI-04).** At runtime, `test_spa_hub_screens.py::_STYLE_PROBE` checks every visible element. Its color, background, border colours, padding, gaps, font-size, border-radius and box-shadow must each equal a `ui/src/design/tokens.json` value.
   - New values are therefore added **as tokens first** (B.3).
   - Keep the five categories `color`, `fontSize`, `space`, `radius`, `shadow`; new categories may be added (TC-UI-C06).
   - `background-image` isn't probed, but don't rely on gradients for meaning.
2. **Contrast.** Every text node needs ≥4.5:1 against its composited background (no large-text exemption in the probe). Keep the TC-UI-20 pair keys: `success/successBg`, `warning/warningBg`, `info/infoBg`, `danger/dangerBg`, `muted/neutralBg`, `dangerInk/danger`, `accentInk/accent`.
   - Add **≥3:1 for component boundaries** (input borders, focus ring) — WCAG 1.4.11.
   - Every state pairs colour + icon + text (CT-UI-10).
3. **No external origin (R67, FR-UI-01, NFR-UI-03, TC-UI-01b).**
   - Fonts are vendored woff2 files with their OFL licence in `ui/src/fonts/`.
   - The logo, illustrations and icons are inline SVG or bundled assets.
   - No CDN, no Google Fonts and no remote images.
   - Remember the target schools are offline; the console must render identically with the cable unplugged.
4. **Dependencies (SEC-14).** `ui/package.json` must equal `DECLARED_SPA_DEPENDENCIES` (react, react-dom, lucide-react). **Default: add no npm dependency.**
   - Build the stepper/flow graph, charts, dialog, menu and tabs in-house: native `<dialog>`, CSS grid and inline SVG.
   - If a work package truly needs a library, it must add the SEC-14 inventory entry in the same change and justify it in the design delta.
   - No screen imports a vendor primitive directly (NFR-UI-02). Wrap everything in `ui/src/components/ui/`.
5. **Pinned DOM.** Each work package keeps these, or changes them together with a paired `type:test` that updates the tests:
   - `main h1` on every screen. The wizard home is the exception: tests wait for `ol[aria-label="The eight stages"] li.stage` ×8, `a.stage-row` with `aria-label="Stage N: …"`, `span.badge`, `span.stage-detail`, `span.stage-action`, `p.wizard-next` and `p.wizard-impact`.
   - The "Destinations" navigation (TC-UI-02) and `nav[aria-label="Console navigation"]` with its "Screens" and "More" lists.
   - Confirmations as `role=dialog` / `alertdialog`, with the confirm button named after the action and a cancel control matching cancel|back|keep|close or Escape.
   - Element ids such as `#papers-version`, `#papers-test`, `#papers-sheets`, `#run-version`, `#answer-value`, `#switcher-*`, `#export-revision`, `#import-backup`, and the editor ids.
   - Accessible names used by `get_by_role` / `get_by_label` (B.10 lists the high-traffic ones).
   - Roughly 357 CSS-class locators in 25 test files (`.toast`, `.toast-host`, `.outcome-banner`, `span.badge`, `li.result-row`, `li.criterion-card`, `.grade-footer`, `tr.job-row`, `.review-group`, `aside.help-panel`, `section.panel`, …). **Rule: new visual classes are added alongside existing semantic classes. Never rename or remove a class a test reads without the paired test issue.**
6. **The action census (TC-UI-25) keys on `main button.button, button.button-primary`.** Collapsing actions into an overflow menu or icon buttons can silently drop them from the census. Menu items must therefore:
   - be `button.button` elements (styled as menu items), or
   - be added to the census in the paired test issue.
   - Every icon-only button has `aria-label` and an explicit `type` (TC-LIVE-UI-01).
7. **Fold checks at 1280×720.** These must stay inside the first viewport:
   - the outcome banner (TC-UI-25)
   - the approve summary and banner (TC-UI-28/29)
   - the agreement block (TC-UI-36)
   - the marking-finished banner (TC-UI-37)
   - the review-queue header and first group (TC-UI-46)
   - **The new header must be ≤ 64 px tall at 1280 px.** Today it is ~140 px, so the redesign *gains* room.
   - Toasts must not cover the primary action at 375 px or 1280 px (TC-LIVE-UI-02).
8. **Routes.** `SPA_WALK_ROUTES` is exactly 22 (TC-CONSOLE-74), and the manuals' screen map must list every route (TC-HELP-09). Prefer keeping every hash route. Renaming one means updating the manuals and the census in the same pair.
9. **Teacher-copy rules** (FR-UI-23/25/36, TC-UI-24, `vocabulary.ts` is the single source):
   - No internal IDs, hashes, paths or codenames in visible text.
   - Every input keeps a visible label + format line linked by `aria-describedby`.
   - Refusals read what / why / next.
10. **Product rules from the problem statement** (`docs/agentic-evaluation-harness-for-education.md` §0.4):
    - **R62:** every optional step shows a first-class *Skip* control and states the cost of skipping *in the same view*.
    - **R63:** run progress is shown per stage / criterion / judge. **No per-student progress bar.**
    - **R64:** Parked (operator quarantine) and Review (teacher queue) stay separate surfaces with separate counts.
    - **R65:** no numeric score entry; edits are band selections.
    - **R66:** every grade view shows package version, rubric version and backend profile. This is the `.grade-footer`: restyle it, never remove it.
    - **R69/R70:** amendments stay available after finalization.
11. **Bundle.** Rebuild from an **LF copy** of `ui/` with an absolute `--outDir src/aeh/console_assets/spa --emptyOutDir`, and commit it together with the source (memory: SPA bundle LF build). `test_spa_rebuild.py` byte-compares the two.

## B.2 Brand — who it is for, names, logo, voice

**Who the brand serves** (problem statement §0.1–0.6): an overloaded teacher with 150–350 students, often in Nigeria or India. The school may be offline and solar-powered, with one shared machine in the staff room. Papers are scanned in the evening, the batch runs overnight, and the next morning the teacher has evidence-grounded feedback for every student, a review queue sized to the 30 minutes they have, and a class view of what to reteach. The promise: *work that could not be graded becomes assignable*; the teacher keeps final authority; the system is honest about its own doubt.

**The brand must carry five things at once** (user direction, 2026-12-10): *education*, *trust*, *time given back*, *AI* and *modern tech*. Trust leads. The system saves the teacher time, but only matters if its grades can be relied on.

**The foundation of trust: it is the teacher's test and the teacher's grading logic** (user direction, 2026-12-10). The system grades only on the rubric the teacher wrote and approved. It automates that logic, with evidence; it never brings a standard of its own. The brand and the console must say this everywhere it applies:

- **The trust chain** is the brand's core story, shown on the brand board and on About/onboarding:
  1. *You* write the test and rubric, from your own marking notes. Nothing is graded until you approve it.
  2. *Daymark* applies it to every paper overnight, the same way for every student. Each mark quotes the student's words and the rubric level it matches.
  3. *You* review and sign off. Doubts come to you first, and your choice is final.
- **Every grade names its rubric level in the teacher's words.** Student detail shows "Your rubric, Partial: <descriptor>" above the evidence quote. The review screen labels the choices "Levels from your rubric · v1". The grades-by-question side panel is titled "Your rubric".
- **The R66 grade footer leads with ownership:** "Graded on **your rubric**: Reading check 1 v1, approved by you on 9 Dec · every grade quotes the paper · three AI graders + a decision model". It is restyled, never removed.
- **Authoring copy says whose rubric it is.** "We turn your own marking notes into a rubric for you to check, change and approve." "Papers are graded only on the rubric you approve." The test page subtitle: "Your test and your rubric: the only rules the AI graders apply."
- **Voice:** say "Partial, by your rubric: one detail, not explained." Never "Our AI scored this answer 1/2."
- **Naming rule:** the name must not credit the system with the judgement (this lowers Markwise).

**Confidence on every grade** (user direction, 2026-12-10). Confidence is a key element of trust, so it is shown for **every grader and for the final grade**, on every question and every rubric part, wherever a grade or result appears. This holds on student detail, grades by question, the review queue, AI logs, results, the phone views and the exports. The blind sample is the one exception: it hides every AI judgement by design (TC-UI-45).

- **Two different numbers, labelled for what they are:**
  - **Grader confidence** is how sure each AI grader said it was: the judge's `self_confidence`. It is shown next to that grader's level, e.g. "G1 Partial 88%".
  - **Final confidence** is how sure Daymark is of the final grade. It is the aggregation module's confidence (`M-AGG`), computed from observable signals: grader agreement, quoted evidence, the handwriting read, integrity signals and the override history. Grader self-confidence is only one weighted input (FR-AGG-08). The final confidence carries a one-line "Based on: …" explanation, so a teacher can see why it is low ("graders agreed 2 of 3 (lowers it) · their own confidence 64–88% · evidence quoted ✓ · handwriting read 97%").
- **Display:** the `ConfidenceMeter` (B.4) always shows a bar, a percentage and a word (High / Medium / Low), never colour alone. **High means the grade met the auto-accept threshold that made it final** (user decision, 2026-12-10): 80% for a part graded point by point, 90% for a part graded as a whole, or the decision model's own gate for a grade it decided alone. Low is below 60% (a setting). Medium is in between. The meter and the routing therefore never disagree (design delta ADR-69, FR-CONF-42).
- **Colour rule (enforced).** On every surface that shows a grade, teal, amber and red mean **confidence only**:
  - **Confidence** draws only from the `conf*` tokens. It is drawn only by `ConfidenceMeter`, its text-only form `ConfidenceText` (for dense tables) and its aggregate forms `ConfidenceDistribution` and `ConfidenceSwatch` (legends, map squares). No screen sets a confidence colour itself, and the band thresholds live in one function shared with routing.
  - **Levels and scores** use the indigo `lv*` scale, always with the level's name. The lowest level is neutral stone, not red, and the top level is darkest indigo, not teal. A score is never coloured by how good it is in confidence hues.
  - **Grader disagreement** uses the `disagree` plum, never amber.
  - **Other uses of these hues** keep a different shape so they can't be mistaken for a confidence reading. Status pills (Pass, Final, Parked) are pill + icon + word. Run progress stays teal because it is the brand ring, but it never appears inside a grade row. Teacher feedback and evidence quotes use indigo, not teal.
- **Aggregates show the spread, not just an average:**
  - Results shows a "Confidence in the grades" tile (the median plus a high/medium/low bar) and a "Lowest confidence" column per student.
  - A question header shows the final confidence for that question.
  - The student header shows the student's lowest confidence.
- **After the teacher decides,** the grade is marked "Confirmed by you". The AI's confidence from before the review stays on record next to it; it is never overwritten by 100%.
- **Low confidence is an action, not just a number.** Low items link to the review queue, and lists can sort by lowest confidence.
- **Calibration is shown honestly (R22).** Where the blind sample supports it, Results and Help say how often grades at each band turned out right ("of grades marked High, 96% matched your marking"). Until then the bands carry a "not yet checked against your marking" note.

Attributes that follow:

- trustworthy and honest: no hype, and doubt is shown openly
- teacher-first, not AI-first: the AI is a helper inside the teacher's process, never the hero
- time handed back, not speed. Speed words ("fast", "instant") make grading sound careless, so they work against trust.
- calm and precise, like a reliable instrument
- globally legible: short, easy to pronounce in English, Hausa, Yoruba and Hindi contexts, with no idioms

**Naming rules:**

- no speed words (Swiftmark, GradeFast)
- no AI-first names (AutoMark, GradeGPT)
- no acronyms or codenames (AEH, Jev)
- two syllables of plain English

**Name options considered** (the user chose **Daymark** on 2026-12-10; it needs a trademark and domain check in education software before public use). Scores are a design judgement, 1–3 per column, across the teacher's ownership, education, trust, time, AI, modern and easy to say:

| Name | Story | Logo concept | Score /21 |
|---|---|---|---|
| **Daymark** *(chosen)* | A daymark is the beacon sailors check their course against by day. "Day" is the evening and morning handed back; "mark" is the teacher's craft and a reference point to trust. Promise: **"Your test. Your rubric. Every paper marked by morning."** Like the beacon, the teacher's rubric is the fixed point every grade is checked against. | An open teal clock ring (the overnight run) holding an indigo check whose two strokes are the clock hands (the teacher's verdict, time handed back). An amber node where the hand meets the ring stands for morning light and the AI's insight: small, in service. | 16 |
| **Markwise** | Wise marks: judgement plus the AI's insight. Risk: "wise" credits the system with the judgement. | An open book with a check on one page and an amber spark on the other. | 15 |
| **Fairmark** | Fairness first: every grade can be questioned and answered with evidence. | A shield holding a check. | 14 |
| **Lantern** | The earlier placeholder: a light that works offline, through the night. | A lantern whose flame is a check mark. | 12 |

**Chosen name:** "Daymark", built as a swappable `<BrandMark/>` + `<Wordmark/>` pair. Changing the name is a single constant (`ui/src/brand.ts`) plus one SVG file. The mockups use it (`docs/design/mockups/brand.png`, `brand-names.png`).

**Brand motif in the product:** the run-progress ring *is* the logo's ring filling up, with the amber node at the leading edge, so the brand shows where the product is working for the teacher. Evidence quotes carry a teal check ("Quoted from the student's paper"), which makes trust visible on every grade.

**Logo deliverables** (WP-02):

- `ui/src/brand/mark.svg`: a 32×32 grid with round caps, three colours (`secondary` ring, `brand` check, `highlight` node). Readable at 16 px.
- Variants:
  - on paper
  - on indigo/dark (ring teal-300, white check, amber-400 node)
  - one colour (`currentColor`, for photocopied reports)
  - app icon (an indigo tile)
- A wordmark in the display face, 700 weight, tight tracking.
- A favicon (16, 32, and 180 for apple-touch) generated from the app-icon variant. It replaces the hard-coded blue `ui/src/assets/favicon.svg`.
- `<title>` = "<Name> — grading console".
- **Promise line** (splash, About, onboarding): "Your test. Your rubric. Every paper marked by morning." Short tagline: "Marked overnight. Trusted by morning."

**Voice:** calm, plain, honest about doubt ("We weren't sure about this answer — here's why", never "AI-powered lightning-fast grading!"). Short labels, verbs on buttons, one-line subtitles under page titles, and explanations in the Help drawer. Repo rules still apply: no internal IDs or codenames — "Jev" becomes "the decision model", and "dev-ci" becomes "Test setup".

## B.3 Design system — tokens (WP-01)

Extend `ui/src/design/tokens.json` (it stays the single source; `tokens.ts` maps it to CSS variables). Exact hex values are a starting point. WP-01 must verify every text/background pair at ≥4.5:1 and every boundary at ≥3:1 with the existing TC-UI-20 static check, extended.

**Colour.** Follow the 60-30-10 rule: warm neutral surfaces ~60%, indigo ~30% (navigation, structure, primary), amber/teal ~10% (highlights, success, data accents).

| Role | Token(s) | Light value (start) | Use |
|---|---|---|---|
| Brand primary | `brand`, `brandHover`, `brandInk`, `brandSubtle` | indigo-700 `#3730a3`, `#312e81`, `#ffffff`, `#eef2ff` | primary buttons, active nav, links, focus ring base |
| Brand secondary | `secondary`, `secondarySubtle` | teal-700 `#0f766e`, `#f0fdfa` | data accents, progress, "read" states |
| Highlight | `highlight`, `highlightSubtle` | amber-500 `#f59e0b` (non-text only), `#fffbeb` | the lantern flame, "next step" marker, current node glow. **Never text on white.** |
| Neutrals | `bg`, `surface`, `surfaceRaised`, `surfaceSunken`, `ink`, `inkSoft`, `muted`, `line`, `lineStrong` | warm paper `#faf9f7`, `#ffffff`, `#ffffff`, `#f4f2ee`, `#1c1917`, `#44403c`, `#57534e`, `#e7e5e4`, `#a8a29e` (≥3:1 for input borders) | 60% surfaces |
| Semantic | keep `success/successBg`, `warning/warningBg`, `danger/dangerBg`, `info/infoBg`, `neutralBg` and the TC-UI-20 pairs; add `dangerHover` | as today, re-tuned for contrast | status only |
| Data viz | `chart1..chart6`, `chartGrid` | an ordered, colour-blind-safe sequence starting indigo, teal, amber, plum, sky, slate | charts. On grade surfaces, charts skip teal and amber, which are reserved for confidence there |
| Confidence (reserved) | `confHigh/confHighInk/confHighBg`, `confMed/…`, `confLow/…`, `confTrack` | teal-700 `#0f766e` / `#115e59` / `#ccfbf1`; amber-600 `#d97706` / `#92400e` / `#fef3c7`; red-600 `#dc2626` / `#b91c1c` / `#fee2e2`; `#e7e5e4` | **confidence only** (see the colour rule below) |
| Rubric levels and scores | `lv0..lv3` × `Bg/Ink/Solid` | an indigo scale, light to dark: `#f4f2ee`/`#a8a29e` (lowest) → `#eef2ff`/`#a5b4fc` → `#e0e7ff`/`#6366f1` → `#c7d2fe`/`#312e81` (top) | level chips, grader-vote dots, score bars, per-question score cells, the grade distribution, the rubric matrix |
| Disagreement | `disagree`, `disagreeBg` | plum `#a21caf`, `#fdf4ff` | "graders split" markers: disputed rows, map squares, the "Graders disagreed" view |
| Keep | `accent`, `accentInk` | alias them to `brand` / `brandInk` | backward compatibility for tests and pairs |

**Dark mode** (NFR, optional in phase 2): a second token set under `[data-theme=dark]` and `prefers-color-scheme`. The probe already compares against token values, so add the dark values as tokens.

**Typography:**

- Body/UI: **Inter**, adding the vendored weights **500 and 600** (today only 400/700).
- Display (page titles, KPI numbers, wordmark): one OFL face, vendored (for example *Plus Jakarta Sans* or *Manrope*, 600/700). Self-hosted only.
- Numbers in tables use `font-variant-numeric: tabular-nums`.

| Token | Size / line height | Use |
|---|---|---|
| `fontSize.xs` | 12 / 16 | captions, table meta |
| `sm` | 14 / 20 | helper text, table body |
| `md` | 16 / 24 | body |
| `lg` | 18 / 28 | card titles |
| `xl` | 20 / 28 | section titles (h2) |
| `2xl` | 24 / 32 | page title (h1) on dense screens |
| `3xl` | 30 / 36 | page title (h1) and KPI numbers |
| `4xl` | 36 / 40 | hero numbers (home, results summary) |

- Remove the stray 13.6 px (find the `em`-relative rule).
- Add `fontWeight` (400/500/600/700) and `lineHeight` categories.
- Body measure: max 72 ch.

**Spacing (4-pt):** `space.0_5`=2, `1`=4, `2`=8, `3`=12, `4`=16, `5`=20, `6`=24, `8`=32, `10`=40, `12`=48, `16`=64. Keep the old `xs/sm/md/lg/xl` names as aliases so the probe and old CSS still pass.

Rhythm rules:

- inside a control: 8–12
- between fields: 16–20
- between cards: 24
- between page sections: 32–48
- page gutters: 24 (desktop) / 16 (mobile)

**Radius:** `sm` 6 (inputs, chips), `md` 10 (buttons, cards), `lg` 16 (dialogs, hero cards), `full` 9999 (pills, avatars).

**Elevation:** `shadow.xs` (borders and hairlines), `sm` (cards), `md` (menus, popovers), `lg` (dialogs, drawers), `focus` (a 3 px brand ring at 3:1 or more).

**Motion** (new category, not probed): `duration.fast` 120 ms, `base` 200 ms, `slow` 320 ms; easing `standard`. Respect `prefers-reduced-motion`. Stays within NFR-UI-01's 300 ms transition budget.

**Layout grid:**

- Content uses a fluid 12-column grid with a max width of 1280 px.
- The page container is **left-aligned next to the sidebar** with 32 px padding, not centred.
- Each screen declares one of three widths, used consistently:
  - `narrow` (720 px — forms, wizards, dialogs)
  - `default` (1040 px — most screens)
  - `wide` (full grid — Results, Jobs, editor, tables)

  This fixes VI-010/011/104.
- Breakpoints: `sm` 640, `md` 768 (tablet), `lg` 1024, `xl` 1280.

## B.4 Component library (WP-03) — `ui/src/components/ui/`

Every screen uses these. None imports a vendor primitive directly. Each component has a short `README` comment, a token-only stylesheet section, a11y notes, and the class names it keeps for tests.

| Component | Spec (pattern / principle) | Closes |
|---|---|---|
| `Button` | Variants: `primary` (brand fill), `secondary` (brand-subtle fill + brand text), `tertiary` (ghost), `danger` (danger fill, only after confirm), `danger-ghost` (red text, for the trigger). Sizes sm/md/lg (32/40/48 px height; ≥44 px touch target on mobile). Optional leading icon. Loading state with an inline spinner and `aria-busy`. **One primary per view region** (Von Restorff). Keeps the `button` / `button-primary` classes. | VI-006, 088, 103, 152 |
| `IconButton` | Square, `aria-label` required, tooltip on hover/focus. | VI-050 |
| `Menu` (overflow "⋯ More actions") | Disclosure pattern: `button[aria-haspopup=menu][aria-expanded]` + `role=menu` / `menuitem`. Keyboard arrows, Esc, focus return. Items render as `button.button` so the census still sees them (B.1-6). Destructive items sit last, under a divider, in red. | VI-050, 095, 103, 106 |
| `SplitButton` | The primary action plus a menu of alternatives (e.g. **Download ▾**). | VI-125 |
| `Dialog` | A **native `<dialog>` opened with `showModal()`**: centred, with a dimmed backdrop (`ink` at 50%, done via a token colour with alpha — add a `scrim` token), focus trap, Esc to close, focus return. Variants: `confirm`, `danger` (red confirm button, names the consequence), `form`. Keeps `role=dialog`, the action-named confirm button and Cancel. **Replaces every inline confirmation card.** | VI-170 |
| `Drawer` / `Sheet` | Right side panel (help, details) and left panel (mobile nav), with scrim and slide-in at `duration.base`. | VI-033, 180 |
| `PageHeader` | h1 + a one-line subtitle + up to two header actions (right-aligned) + optional breadcrumbs. Fixed spacing (32 above, 24 below). | VI-046, 190 |
| `Card` / `Section` | `Card` (surface, `radius.md`, `shadow.sm`, 20–24 padding) with optional header/footer. `Section` is an unboxed group with a heading. **Rule: at most one level of box.** Lists inside a card are rows with hairline dividers, not boxes in boxes. | VI-009 |
| `DataTable` | Sticky header, zebra or hover rows, right-aligned tabular numbers, sortable columns (`aria-sort`), row overflow menu, empty and loading (skeleton) states, and responsive collapse to stacked rows under `md`. | VI-106, 121, 144 |
| `StatTile` | Label (xs, muted), value (3xl, display face), delta or sub-line, optional sparkline or progress. | VI-045, 101, 120 |
| `ProgressBar` / `ProgressRing` / `SegmentedProgress` | Determinate with a text label ("14 of 58 grading steps"). Segmented: one segment per pipeline stage. **Never per student** (R63). | VI-074, 092, 102 |
| `FlowGraph` (stepper DAG) | B.6. | VI-025, 040 |
| `StatusPill` | Icon + label + colour, from a single map in `vocabulary.ts`. Sizes sm/md. Keeps `span.badge` with `svg[aria-hidden]` + inner `span` (TC-UI-20). | VI-014 |
| `ConfidenceMeter` | Bar + percentage + word (High/Medium/Low), sizes sm/md, optional leading label ("Final", "G1 Partial"). Bands come from the same knob as routing. Used for every grader and every final grade; an aggregate variant shows the median plus a high/medium/low distribution bar. A tooltip states what the number is: grader self-confidence or final confidence, and what it is based on. | Trust: confidence on every grade |
| `FileDropzone` | Large dashed zone with an upload icon, title, accepted types as chips, and a "Browse files" secondary button. The visually hidden native `<input type=file>` keeps its id and `aria-label` (`#papers-test`, `#papers-sheets`, "Choose files to upload", `#import-backup`). States: drag-over, uploading (per-file progress), done, error. File list rows show a type icon, name, size, status pill, and a remove `IconButton`. | VI-007, 070, 071, 091 |
| `ChoiceCards` | Large radio cards (icon, title, one-line description) for consequential single choices, e.g. the consent class. A native radio stays underneath for tests (`input[name="consent"][value=…]`). A lock icon plus "Can't be changed later" for irreversible choices. | VI-054, 155 |
| `SegmentedControl` / `Tabs` | `role=tablist`; tabs are used for sections of one screen (Results, Settings, Logs). | VI-120, 141 |
| `Field` | Label (sm/600) above the control, format line directly under the control (xs, muted, linked by `aria-describedby`), error under that in danger colour with an icon. Inputs are 40 px tall, with a 1 px border in `lineStrong` (≥3:1) and a 3 px focus ring. Replaces the "label left / helper far right" layout. | VI-053, 086, 090, 124, 174 |
| `Banner` / `Toast` / `InlineMessage` | **One message tier per event:** an action outcome → toast (top-right, 5 s, dismissable); a persistent condition → banner at the top of the content (non-sticky, never overlapping); a field-level issue → inline. The sticky banner becomes a **toast + a status change in place**. B.1-7 still requires the outcome to be visible without scrolling: the toast is in the viewport by construction, and the button shows a success state for 2 s. The paired test issue updates TC-UI-25 if it reads `.outcome-banner`. | VI-030, 031, 032, 171 |
| `EmptyState` | Small inline-SVG illustration (brand line art), a title, one sentence, and a primary action. | VI-012, 061, 173 |
| `Skeleton` | Shimmer blocks matching the target layout (FR-UI-14). | VI-173 |
| `Disclosure` / `Accordion` | For "Details", "How each line was scored" and the raw extracted text. | VI-072, 133 |
| `KeyValueList` | Two-column definition list for settings and summaries, with optional copy button. | VI-141, 142 |
| `Avatar` | Initials avatar coloured deterministically from the name (teacher-facing names, never ids). | VI-055, 130 |
| `Tooltip` / `InfoTip` | `(i)` button with a popover for long explanations. | VI-190 |
| `RubricMatrix` | Rows = criteria; columns = levels ordered low → high; cells = descriptor + points chip. Selectable mode for marking and review: the cell is a radio, R65-safe. | VI-064, 111, 113 |
| `VoteDots` | Per level, one dot per grader that chose it. Majority highlighted. | VI-113 |
| `Timeline` | A vertical rail with an icon per event type, timestamp and message. | VI-107 |
| `MoneyText`, `DateText`, `Plural` | Formatting helpers: `$0.02` (2 decimals, or "< $0.01"); dates as "9 Dec 2026, 20:38" in the browser's locale and timezone, one format everywhere; `Plural(n, "point")`. | VI-015, 016, 017 |

## B.5 App shell (WP-04)

**Top bar** (56 px, `surface`, bottom hairline):

- **Left:** `<BrandMark/>` + wordmark (links to home).
- **Centre-left:** a **context breadcrumb**: `Class ▸ Test ▸ Grading run`. Each segment is a compact pill button showing the current value and a status dot. It opens a popover listbox with search, the status of each option, and its format line at the top of the popover (FR-UI-36). The native `<select id="switcher-*">` stays in the popover so ids, labels and `aria-describedby` survive.
  - **Selection rule** (fixes VI-023/156): choosing a class re-resolves the package and run to that class's newest; a run never shows for another class.
  - The run label is short ("9 Dec · ENG7-READ-01"), with the full detail in the popover.
- **Right:** a global **job indicator** (spinner + "1 job running" → links to Jobs), the Help `(?)` icon button that opens the Help drawer, and an overflow (⋯) holding Settings, System status, Logs and About.

**Sidebar** (240 px; collapsible to a 64 px icon rail; state kept per viewer in `localStorage`, wrapped in try/catch):

- **Group "Grading day":** the 8 stages as a **vertical mini-stepper** with labels, a status icon, and a connecting line (G-CONT). It replaces the unlabeled number strip. The current screen's stage shows an indicator bar and a `brandSubtle` fill. Keeps `ol[aria-label="The eight stages"]` and `aria-label="Stage N: …"`.
- **Group "Records":** Results, Past tests, Test & rubrics.
- **Group "Operations"** (collapsed by default, with a count badge when non-zero): Parked (count), Issues (count), Jobs, Logs.
- **Footer:** Settings, System status, Manuals & help.
- Every item has a lucide icon, a 40 px row, a hover background, and an active state (brand-subtle background, a left bar, 600 weight). Keeps the "Screens" and "More" `aria-label`s on the lists (re-group them visually inside), or the paired test issue updates them.

**Mobile (<768 px):**

- The top bar collapses to: hamburger + mark + context pill (class only) + help.
- The sidebar becomes a left `Drawer`.
- Content starts at y ≤ 72 px.
- Tables collapse to stacked rows.
- No horizontal scroll at 320 px (WCAG 1.4.10).

**Page container:** left-aligned, 32 px padding, one of the three widths (B.3).

**Footer:** the `.grade-footer` (R66) restyled as a single muted line with an info icon. In plain words: "Marked with ENG7-READ-01 v1 · Online AI service · Three AI graders + decision model". Remove the garbled "settings an online AI service".

**Help drawer:** a right `Drawer` (400 px) with scrim, header, "This screen" section, manuals list with icons, and the Q&A form. Keeps `aside.help-panel`, `button.help-button` and the assistant disclaimer (FR-UI-06).

## B.6 The workflow as a directed graph (WP-05, home)

The eight stages have real structure. Prepare has two **parallel tracks**: Class (1) and Test package (2 → 3 → 4). They **merge** at Upload papers (5, which needs both a class and a published test). Then Read (6) → Grade (7) → Review (8). Export is the Results screen's button, not a node.

Render it as a left-to-right **DAG**:

- **Columns = phases:** Prepare · Read · Grade · Deliver.
- **Two lanes in Prepare:** "Class" and "Test". Their edges join at node 5 (G-CONT, DATA).
- **Built from** CSS grid for the nodes and one inline `<svg>` for the edges (cubic paths). No library.
- **Each node:** a 168×72 card with a stage icon, label, status pill and a one-line detail ("4 students", "Published v1").
- **Edges:** solid `secondary` when satisfied, dashed `line` when pending, `highlight` (amber) glow on the edge into the current node.
- **The current node** is raised (`shadow.md`) with a 2 px brand ring and a small amber "You are here" flag.
- **Done nodes:** teal check. **Blocked:** warning icon with a reason tooltip. **Running:** animated ring (reduced-motion aware).
- **A11y:** the `ol[aria-label="The eight stages"]` **is** the graph. Every node is an `li.stage > a.stage-row`, placed by CSS grid (`grid-row` / `grid-column` per stage), so screen readers and tests read an ordinary eight-item list. **Only the edges `<svg>` is `aria-hidden`** (decorative).
- **Dependencies** (checked against `wizard/derivation.ts`): stage 5 gates on a class with a roster (stage 1). The Papers screen also needs a published test version (stage 4, via `#papers-version`). Stages 6–9 follow the run. If the design delta finds another gate, correct the lanes there.
- **Responsive:** at < 1024 px the graph turns 90° (top-to-bottom, lanes stack); at < 640 px it becomes the vertical stepper.

**Home layout** (dashboard, `default` width):

1. `PageHeader`: "Good morning, Walk Teacher"-style greeting if a name is known, else "Your grading day", plus the class and test in a subtitle.
2. **Next-step hero card** (full width): an amber-flag icon, "Next: Export the results", one sentence of why, **one primary button** ("Export the results") and a secondary link. It keeps `p.wizard-next` (Von Restorff, Fitts).
3. **Impact callout:** a warning `InlineMessage` with an icon, only when non-empty (keeps `p.wizard-impact`).
4. **FlowGraph.**
5. **Stat tiles row** (4): Students on the list · Papers read · Graded (with the provisional count) · Needs you (review items + parked, linked). In the cloud profile, add Spend this run.
6. **Recent activity:** the last 5 events from the logs as a `Timeline`, with "See all".
7. **Remove the "Go to" card** (navigation lives in the sidebar). *But* TC-UI-02 requires a "Destinations" nav with eight links and specific text. Either keep a compact "Quick links" row of 8 `IconButton`s labelled for screen readers, or move the "Destinations" landmark to the sidebar group in the paired test issue. The design delta (step 1) decides.

Fix the stale-data bugs while doing this: stage 4 offers no action when Done; "last run: none yet" reads the context; a Queued glyph is not a pause icon (VI-042).

## B.7 Work packages

Format for each work package:

- **Goal** — one checkable sentence (becomes the issue's `Goal:`).
- **Closes** — the VI-IDs it fixes.
- **Files** — what it touches.
- **Spec** — what to build.
- **Accept** — the acceptance criteria (each WP also inherits all of B.1).
- **Test pair** — what the paired `type:test` updates.

- **Principles** — the A.1 codes and pattern names the WP applies (the user asked that every suggestion be grounded in a principle).

**File ownership** (this keeps parallel worktrees from conflicting):

- **WP-03 splits the stylesheet.** `app.css` keeps only the shell, the tokens import and shared components. Each screen's rules move to `ui/src/styles/screens/<screen>.css`, imported by that screen. After WP-03, a screen WP edits **only** its own screen `.tsx` and `.css`.
- **`wizard/vocabulary.ts`:** WP-01 owns the status map and WP-03 owns the shared formatting/plural helpers. A screen WP may only *add* keys inside its own clearly marked section, and never edits shared entries.
- **`wizard/derivation.ts`:** WP-04 (`resolveSelection`) and WP-05 (stage fixes) run in sequence, never in parallel.
- **WP-20 is not a separate pass.** Its rules (h1 + one-line subtitle, labels of 4 words or fewer, sentence case, no internal IDs) are an acceptance criterion of every screen WP 05–19. WP-20 itself only adds the cross-route census tests and the forbidden-terms list, and runs after 06–19.

**Dependency graph** (becomes each issue's `Depends on:` line):

| WP | Depends on |
|---|---|
| 01 | — |
| 02 | 01 |
| 03 | 01 |
| 04 | 02, 03 |
| 05 | 04 |
| 06–19 | 04; WP-05 for 12 and 15 (stage-state wording) |
| 20 | 06–19 |
| 21 | 04, 18 |
| 22 | 20, 21 |

06–19 may run in parallel once 04 is merged.

**WP-01 Design tokens & typography**
- **Goal:** `tokens.json` holds the B.3 palette, type, spacing, radius, elevation and motion scales; Inter 500/600 and the display face are vendored; `app.css` uses only the new tokens; all contrast pairs pass.
- **Closes:** VI-002, 003, 004, 005, 013 (scaffold), 174, 204, 207, 234.
- **Principles:** COLOR (60-30-10, semantic roles), TYPO (modular scale, measure), RHYTHM (4-pt), VH, A11Y-1.4.3/1.4.11, AEU. Pattern: design tokens / theming.
- **Files:** `ui/src/design/tokens.json`, `tokens.ts` (it also maps the new categories), `ui/src/fonts/*`, `ui/src/styles/app.css` (head), `index.html`.
- **Accept:**
  - TC-UI-04 and TC-UI-20 pass.
  - A new static test asserts brand/ink pairs ≥4.5:1 and `lineStrong` / `focus` ≥3:1 against `surface`.
  - No value appears in CSS that isn't a token.
  - The fonts load same-origin.
- **Test pair:** extend the TC-UI-20 pairs; add the boundary-contrast case.

**WP-02 Brand: Daymark name, logo, favicon, illustrations**
- **Goal:** the console shows a brand mark and wordmark in the top bar, a matching favicon and title, and 6 inline-SVG empty-state illustrations, all coloured by tokens and swappable from `ui/src/brand.ts`.
- **Closes:** VI-001, 012, 018.
- **Principles:** AEU (brand trust), JAKOB (recognisable identity in the top-left), N2 (a name and imagery from the teacher's world), N8 (empty-state quality). Pattern: brand mark + wordmark, illustrated empty states.
- **Files:** `ui/src/brand/*`, `ui/src/brand.ts`, `ui/index.html`, `ui/src/assets/favicon.svg`.
- **Spec (B.2):**
  - Illustrations are monoline in `ink` + `brand` + `highlight`, each ≤ 4 KB. Topics: no class yet, no test yet, no papers yet, nothing parked, review queue empty, all done.
  - No people's faces; culturally neutral objects (desk, papers, lantern, sunrise).
- **Accept:**
  - The mark is readable at 16 px.
  - The bundle has no external URL (TC-UI-01b).
  - The SVGs use `currentColor` or CSS variables only.
- **Test pair:** a favicon/title presence check; TC-UI-01b still passes.

**WP-03 Component library**
- **Goal:** every component in B.4 exists in `ui/src/components/ui/` and is token-only, keyboard-accessible and documented. No screen is changed yet, apart from swapping `Confirm.tsx` onto `Dialog` and `StateDisplay.tsx` (toasts/banners) onto the new tiers.
- **Closes:** VI-006, 007, 008, 009, 012 (EmptyState), 014–017, 030–032, 170–174, 204–208, 212, 213, 216, 217, 236, 237.
- **Principles:** N4 + G-SIM (one style per role), VR (one primary), N5 (danger variant + confirm), G-FIG (true modal, elevation), N1 (skeletons, progress, one message tier), FITTS (control heights), A11Y-1.4.11/2.5.8, JAKOB. Patterns: component library, modal dialog, overflow menu, split button, toast/banner/inline tiers, dropzone, choice cards, data table, empty state, skeleton.
- **Also owns:** the stylesheet split into `ui/src/styles/screens/*.css` (see File ownership).
- **Files:** `ui/src/components/ui/*`, `components/Confirm.tsx`, `state/StateDisplay.tsx`, `components/Outcome.tsx`, `components/Field.tsx`.
- **Accept:**
  - All confirmations open as modal `<dialog>`s, centred, with a backdrop and the focus trapped.
  - Esc cancels.
  - The TC-UI-05 and ~20 dialog tests pass unchanged (role, names).
  - No sticky banner overlaps content.
  - One message tier per event.
  - FR-UI-24 outcome is visible at 1280×720 (TC-UI-25 updated if its locator changes).
  - `MoneyText` / `DateText` / `Plural` are used for every money, date and plural in the app — grep that no `(s)` pluralisation and no `toFixed(6)` remain.
- **Test pair:** update TC-UI-25 / TC-LIVE-UI-02 locators if the banner changes; add a dialog-modality case (the backdrop is present, `document.activeElement` is inside the dialog).

**WP-04 App shell: top bar, context breadcrumb, sidebar, help drawer, layout widths, mobile nav**
- **Goal:** the shell matches B.5:
  - the header is ≤64 px at 1280 px and never wraps
  - the sidebar is grouped with icons and a labelled mini-stepper
  - a mobile drawer exists
  - every screen uses one of three declared widths, left-aligned
  - context switching keeps class, package and run consistent
- **Closes:** VI-010, 011, 020–028, 033, 104, 156, 200–203, 221, 222, 226, 234, 235. It lays the groundwork for VI-180/181 (mobile drawer); WP-21 verifies them.
- **Principles:** N1 (visible, consistent context; count badges; you-are-here), N3 (Home + breadcrumbs), N4 (fixed layout x, one close affordance), GRID (three page widths), G-PROX/G-CONT (Class ▸ Test ▸ Run), HICK/CHUNK/PD (grouped, collapsible nav), JAKOB. Patterns: app shell, context switcher/breadcrumb, collapsible sidebar, drawer, sticky top bar.
- **Files:** `ui/src/App.tsx`, `wizard/ContextHeader.tsx`, `wizard/Sidebar.tsx`, `components/HelpPanel.tsx`, `components/Screen.tsx` (adds a `width` prop), `wizard/derivation.ts` (`resolveSelection`).
- **Accept:**
  - At 1440, 1280, 768, 390 and 320 px: no horizontal scroll, and the header height is within budget.
  - The h1 starts at the same x on every route.
  - Switching class re-resolves package and run (unit test on `resolveSelection`).
  - All `aria-label`s from B.1-5 are present.
  - The help drawer has a scrim and Esc closes it.
- **Test pair:**
  - update the sidebar and strip locators
  - the TC-UI-27 header-switcher format-line placement (popover)
  - TC-UI-24 sidebar text scan
  - a new layout-x consistency census across the 22 routes

**WP-05 Home dashboard + FlowGraph**
- **Goal:** the home renders B.6:
  - next-step hero with one primary
  - DAG of eight stages in four phases with parallel Prepare lanes
  - stat tiles and recent activity
  - stale-state bugs fixed
- **Closes:** VI-025 (with 04), 029, 040–046, 209.
- **Principles:** DATA + G-CONT (the DAG shows real dependencies), N1 (status per node, KPIs), VH + VR + FITTS (one next-step hero CTA), CHUNK (phases), G-FIG (the current node is most prominent). Patterns: dashboard with a next-best-action hero, stepper/DAG, stat tiles, activity timeline.
- **Files:** `wizard/WizardHome.tsx`, new `wizard/FlowGraph.tsx`, `wizard/derivation.ts`, `wizard/vocabulary.ts`, `wizard/StateBadge.tsx`.
- **Accept:**
  - TC-REQ-137 derivation and the stage-row locators pass.
  - The graph turns at 1024 px and collapses at 640 px.
  - The next action is the only primary button above the fold.
  - The page is ≤ 1.3 screens at 1440×900.
- **Test pair:** the TC-UI-02 Destinations decision (B.6-7); a FlowGraph structure case (5 depends on 1 and 4).

**WP-06 Set up a class**
- **Goal:**
  - Classes show as a list with a master–detail panel. The detail is a student `DataTable` (Avatar, name, paper status pill, row ⋯ menu with Correct name / Take off list).
  - "New class" opens a form `Dialog`.
  - Consent uses `ChoiceCards` with a lock.
  - "Delete class" is a `danger-ghost` in the class ⋯ menu.
- **Closes:** VI-050–056, 205, 223.
- **Principles:** PD + HICK (row menus, dialog for New class), N5 + VR (danger-ghost delete, irreversible choice cards), DATA + SCAN (student table), GRID (trailing action column). Patterns: master–detail, data table with row actions, form dialog, choice cards.
- **Files:** `screens/ClassSetup.tsx`.
- **Accept:**
  - The labels "Class name", "One student per line" and "made-up practice work" and `input[name=consent]` survive.
  - Six students produce 0 visible per-row buttons; the actions are in menus that are `button.button` items.
  - The page is ≤ 1.2 screens with 2 classes.
- **Test pair:** the class-screen locators; census entries for the menu items.

**WP-07 Test package hub, import, marked examples**
- **Goal:**
  - `/package` becomes a hub: a header action "New test ▾" (From documents / Empty / Import file); published tests as cards with question count, points, date and quality badge, plus actions (See questions, Mark examples, ⋯ Export backup).
  - Import uses a `FileDropzone` in a `Dialog`.
  - "How well this test has been marked" becomes a compact stat with a progress-to-30 ring.
  - Marked examples get a horizontal 4-step stepper, with the Skip control and its stated cost (R62) at the step footer.
- **Closes:** VI-060, 061, 062, 154, 155 (VI-063 is closed by WP-03's Dialog).
- **Principles:** VH + VR (one "New test" primary), CHUNK (hub cards), N8 (no non-event cards), DATA (test summary), JAKOB + SCAN (horizontal stepper), N4 (one consent component). Patterns: hub with cards, split button, stepper, dropzone-in-dialog.
- **Files:** `screens/PackageSetup.tsx`, `screens/MarkedExamples.tsx`.
- **Accept:** `#import-backup`, "Import the test", "See the questions and rubrics" and "Mark examples" remain reachable by role and name.
- **Test pair:** TC-UI-55 and the package-screen locators.

**WP-08 Test & rubrics**
- **Goal:** each question is a section showing the question text, a type chip and points; its criteria render as a `RubricMatrix` with teacher names ("Part 1: names the main character", not `C_Q1_aspect1`); the grade policy is a threshold bar.
- **Closes:** VI-064, 065 (this screen), 066.
- **Principles:** DATA + CHUNK (rubric matrix, threshold bar), N2 + CLR-ID (teacher names, not criterion IDs). Patterns: matrix table, threshold/bullet bar.
- **Files:** `screens/TestRubrics.tsx`, `wizard/vocabulary.ts` (criterion display names).
- **Accept:**
  - TC-UI-24 finds no `C_Q` pattern on this route.
  - TC-UI-54 passes.
- **Test pair:** add the `C_Q\d` pattern to the TC-UI-24 forbidden list for all routes.

**WP-09 Authoring from documents**
- **Goal:**
  - Two-route chooser cards (From your documents — recommended · Start empty).
  - `FileDropzone` with per-file status.
  - "What we understood" as a summary per file (pages, words, questions found, warnings) with the raw text in a `Disclosure` with a fade.
  - Drafting shows a `SegmentedProgress` (Read files → Find questions → Draft rubric → Check) with elapsed time and the Stop button; no job ids.
- **Closes:** VI-065 (this screen), 070–074, 229, 238.
- **Principles:** PD + CHUNK (summary per file, raw text on demand), N1 (per-file status, segmented progress), N5 (disabled-with-reason until ready), SCAN (sticky action next to its content), CLR-ID + N2 (no job IDs), JAKOB + AEU (modern dropzone). Patterns: choice cards, dropzone, disclosure, segmented progress, sticky action bar.
- **Files:** `screens/PackageAuthor.tsx`.
- **Accept:** "Choose files to upload", "Show what we understood", "Make the draft", the "What we understood" region and the "Drafting progress" label survive; the page is ≤ 1.5 screens with 3 files previewed.
- **Test pair:** the authoring locators.

**WP-10 Review the draft**
- **Goal:**
  - A two-column layout: left, a **checklist rail** ("Before you approve": open questions n, approved-by, passing score) with a sticky **Approve** primary that stays disabled with its reason until the checklist is complete; right, the content.
  - Open questions come **first**, one per card, with the answer field.
  - Then the draft as a collapsible list per question with its `RubricMatrix`.
  - "The whole package" summary is merged into the rail.
  - Fix the "Q1. ;" summary bug.
- **Closes:** VI-080–084, 215.
- **Principles:** VH + SCAN (the teacher's task first), N1 (a checklist of what's left), FITTS (sticky approve), N8 + CHUNK (no triple repetition), N4 (single-line input for a short value). Patterns: checklist rail, sticky action bar, accordion.
- **Files:** `screens/ReviewDraft.tsx`.
- **Accept:**
  - `#answer-value`, "Send the answer" and "Approve the package" survive.
  - The approve summary sits within 1280×720 (TC-UI-28/29).
  - The page is ≤ 2 screens.
- **Test pair:** TC-UI-28/29 locators.

**WP-11 Draft editor**
- **Goal:**
  - A list–detail editor: a left list of questions and grading points (drag handle, number, title, points, status); the right pane edits **one** item.
  - Reorder by drag or by ↑/↓ `IconButton`s.
  - Remove is in the ⋯ menu with a danger confirm.
  - "Stage" wording becomes "Save change"; a sticky "Your changes (n)" bar at the bottom offers "Review changes".
  - Helper paragraphs move into `InfoTip`s.
- **Closes:** VI-085–088, 227.
- **Principles:** PD + HICK (edit one item at a time), N8 + RHYTHM (helpers move into info tips), N2 (no Git jargon), N5 + VR (danger remove), N1 (point fields show their values). Patterns: list–detail editor, drag reorder, sticky changes bar, overflow menu.
- **Files:** `screens/DraftEditor.tsx`.
- **Accept:**
  - The editor ids (`#add-q-*`, `#q-text-0`, `#q-points-0`) are reachable — the list selects the item first.
  - The page is ≤ 1.5 screens.
  - There are 32 → ≤ 8 visible buttons.
- **Test pair:** editor test flows (select the item before filling).

**WP-12 Load papers + Parked**
- **Goal:**
  - Papers is a 3-step vertical form: test version → test paper (dropzone, or an "Already in ✓" state with Replace) → answer sheets (multi-file dropzone).
  - Below that, a student `DataTable` with paper status pills (Read ✓ teal / Parked ⚠ amber / No paper —) and a row ⋯ menu (Give to another student, Remove paper).
  - The reading progress is a `ProgressBar` per file batch.
  - Parked is a list of cards with a severity stripe and reason icon; the scanned page opens in a **lightbox** (zoom and pan); one recommended primary action per reason; "Close as unresolvable" as `danger-ghost`; the shared advice moves into an `InfoTip`.
- **Closes:** VI-090–095, 150–153, 205, 228.
- **Principles:** G-PROX (helper under its field), COLOR + N1 (status pills with icon), HICK + PD (row menus instead of repeated controls), DATA + FITTS (lightbox evidence), VR + N5 (one recommended action, danger-ghost close), G-REG (separate dropzones). Patterns: stepped form, dropzone, data table with row actions, lightbox, cards with severity stripe.
- **Files:** `screens/Papers.tsx`, `screens/Parked.tsx`.
- **Accept:**
  - `#papers-version`, `#papers-test`, `#papers-sheets`, "Read the papers" (exactly once), "Read them", "This paper belongs to", "Your note (optional)", "Give it to this student", "Release to scoring" and "Close as unresolvable" survive.
  - The Parked and Review counts stay separate (R64).
- **Test pair:** Papers and Parked locators; TC-CONSOLE-77.

**WP-13 Student detail**
- **Goal:**
  - A header with Avatar, name, a big total (3xl), pass/not-pass pill and final/provisional pill, plus actions (Download report, ⋯ Change grade).
  - A two-pane layout: left, per-question cards with a score bar, level chip, evidence quotes (single-marker blockquote) and "How was this graded?"; right (≥1280 px), the scanned page viewer synced to the selected question.
  - Feedback fills the full card width up to 72 ch.
  - `<unresolved>` markup renders as a visible "unclear word" token (e.g. a dotted underline + tooltip), never as raw tags.
- **Closes:** VI-065 (this screen), 130–134, 202 (with 04), 220.
- **Principles:** VH (student header, big total; the score outranks the secondary link), N2 + N9 + AEU (no raw markup), GRID (full-width feedback, 72 ch), DATA + N6 (score bars, side-by-side scan), N3 (breadcrumb, prev/next). Patterns: profile header, two-pane detail, breadcrumb.
- **Files:** `screens/StudentDetail.tsx`, `components/Override.tsx`, `components/GradersBlock.tsx`.
- **Accept:**
  - No `C_Q` or `<unresolved>` text visible.
  - "How was this graded?" survives.
  - The `.grade-footer` is the last child.
- **Test pair:** TC-UI-50 footer, the student locators, and the new forbidden-markup scan.

**WP-14 Start a run**
- **Goal:**
  - A summary page: tiles for papers to grade, questions, graders and **estimated cost (big number)**; settings shown in plain words.
  - The confirm `Dialog` repeats the cost as a prominent figure, with "The run keeps going if you close the browser."
- **Closes:** VI-100, 101, 214, 231.
- **Principles:** VH (cost as the hero figure), DATA + N1 (summary tiles), CLR-ID + N2 (no profile IDs), VR + N4 (one action name end to end, one primary), GRID (key–value grid). Patterns: summary-before-commit, confirm dialog.
- **Files:** `screens/RunStart.tsx`.
- **Accept:**
  - `#run-version`, "Start a new grading run" and the dialog "Start" survive.
  - No "dev-ci" in visible text.
- **Test pair:** run-start locators; TC-UI-24 adds profile ids.

**WP-15 Monitor run**
- **Goal:**
  - A status header (state pill, elapsed clock, cost so far).
  - A **pipeline progress** showing the stages Read answers → Grade (by criterion) → Second opinions → Combine → Feedback, each segment with counts and a per-criterion breakdown table: rows = criteria, columns = judges done / total — R63, never per student.
  - Run controls: the primary contextual action (Pause or Resume); Stop and Cancel in the ⋯ menu; Delete as a danger item, hidden while running and shown only when the run is stopped.
  - "Revision n" is removed from view.
  - Fixed `default` width in every state.
- **Closes:** VI-102–105, 224, 230.
- **Principles:** N1 + DATA (pipeline progress, per criterion — R63), N5 + VR + HICK (one contextual primary, destructive actions in a menu), N2 (no "quarantined"/"Revision n"), N4 (one progress unit, fixed width), G-SIM (spaced, separate commands). Patterns: status header, segmented progress, overflow menu.
- **Files:** `screens/Monitor.tsx`, `components/RunCommands.ts`, `components/Elapsed.tsx`.
- **Accept:**
  - "Mark the sample" and "Skip and see results" stay in the marking-finished banner within 1280×720 (TC-UI-37).
  - The control placements stay consistent with Jobs (TC-LIVE-UI-03).
  - `test_tc_req_139_progress_honesty.py` (R63) passes.
- **Test pair:** Monitor locators and the TC-LIVE-UI-C13 placements.

**WP-16 Jobs, Logs, Issues**
- **Goal:**
  - Jobs is a `DataTable` with a progress-bar column, tabular numbers, no wrapping, and a row ⋯ menu (Details, Grade again).
  - Logs is a `Timeline` with type icons, a filter as a search field, and "Copy for support" as an icon button with a tooltip.
  - **AI logs** (the teacher's main log view; mockup `ai-logs.png`), designed for a very large dataset:
    - **The unit is the answer** (student × rubric part), not the raw AI call. Raw requests and replies sit behind a "for support" disclosure.
    - **Search in your own words, with transparent interpretation.** The query is shown back as removable filter chips ("We searched for: Question Q3 · Graders disagreed"), with add-filter chips for the rest.
    - **Scope:** this run / this test / whole term, with the dataset size always visible.
    - **One-click views with counts:** Graders disagreed, Low confidence, Changed by you, No paper, All agreed, plus saved searches.
    - **A whole-run overview map** (rubric parts × students) coloured by outcome, with search matches outlined, so the teacher sees where the problems cluster before reading any row.
    - **Results grouped by rubric part**, each row showing the student, a highlighted evidence quote, the final level and the grader votes. Keyboard J/K moves through them, and the list is virtualised.
    - **A decision panel** showing the teacher's rubric level on top, then the steps: read → each grader's level and reason → decision (and why it went to review) → the teacher's action. Actions: open the paper, change the grade.
  - Issues is a severity-striped list with filter chips.
- **Closes:** VI-106, 107, 145, 224, 232.
- **Principles:** DATA (tabular numbers, progress column, horizontal rules only), GRID + TYPO (no wrapping), N4 (consistent counts and timestamps). Patterns: data table with row actions, timeline, filter chips.
- **Files:** `screens/Jobs.tsx`, `screens/Logs.tsx`, `screens/Issues.tsx`.
- **Accept:** `tr.job-row` and the "Run steps" / "AI calls" tabs survive; "Copy the full record" survives (FR-UI-58).
- **Test pair:** Jobs and Logs locators.

**WP-17 Blind sample + Review queue**
- **Goal:**
  - **Blind:** a focused marking view (`narrow` width) with a "1 of N" progress bar, the answer on a paper-styled surface, a "View page" thumbnail that opens the lightbox, levels as a selectable `RubricMatrix` row of large cards, and the footer actions in order: Skip (with its cost stated, R62) on the left, Finish primary on the right.
  - **Review queue:** a header with a time-budget `SegmentedControl` (15/30/60 min, plus custom); each item card shows the student, the question (teacher name), a `VoteDots` disagreement visual, the evidence, the level picker, and actions Accept (primary) · Change (secondary, enabled on selection) · Skip (tertiary).
- **Closes:** VI-110–115, 218, 219.
- **Principles:** SCAN + VR + N5 (task first, exit last, correct primary), FITTS (large level cards), DATA + N6 (vote dots), VH (one primary per screen), N2 + CLR-ID (no criterion IDs or codename), RHYTHM. Patterns: focused task view, selectable matrix, segmented control, lightbox.
- **Files:** `screens/BlindSample.tsx`, `screens/Review.tsx`, `screens/WholeGradeSample.tsx`.
- **Accept:**
  - "Finish", "Skip and see results" and the review buttons survive.
  - The review header and first group fit within 1280×720 (TC-UI-46).
  - The blindness rules hold: no system level is shown on the blind screen (TC-UI-45).
- **Test pair:** TC-UI-37/40/45/46 locators.

**WP-18 Results**
- **Goal:** Results is reorganised into **tabs**: *Overview · Students · Questions · Downloads* (the Review window moves into a ⋯ menu under "Grading settings").
  - **Overview:**
    - Status banner ("All grades final" / "3 provisional").
    - Stat tiles (class average, pass rate, flagged, time).
    - **"Success metrics"** — a per-rubric distribution: the count and percentage at each declared level, highest first, and the share reaching the top level. This is the product's headline value (problem statement §0.1, "210 of 300 had not yet reached step 3").
    - Grade distribution as a coloured stacked bar (pass = teal, not yet = amber) with counts.
    - The agreement block (TC-UI-36, within the fold).
  - **Students:** a sortable `DataTable`: Avatar + name (link), Total (bar + number), Grade pill, Q1…Qn mini-cells coloured by level, Flags. Filters in a single toolbar row. Row ⋯ menu: Change a final grade, Download report.
  - **Questions:** a per-question breakdown with criterion bars.
  - **Downloads:** a grouped list (Marks: Excel, CSV · Reports: student report, test & guide PDF · Backup: test backup), each with a file icon and description. "Marks version" becomes a `select` of the existing versions (keep `#export-revision`).
  - Fix the contradictory range/"Final" line: show a range only for provisional grades, labelled "Provisional (range 4–7)".
- **Closes:** VI-065 (this screen), 120–127, 210, 211, 213.
- **Principles:** PD + CHUNK (tabs), DATA + JAKOB + SCAN (sortable student table, bars for comparison, stacked distribution bar), COLOR + VR (semantic pass/not-yet colours, flag badges), N1 + N2 (no contradictory status), G-REG + GRID (no floating headings), A11Y-1.4.10. Patterns: summary tiles, tabs, data table, split-button downloads, grouped download list.
- **Files:** `screens/Results.tsx`, `components/Agreement.tsx`, `gradeRange.ts`.
- **Accept:**
  - "Marks file (CSV)" stays a link by role and name.
  - `li.result-row`, or the replacement row class, is updated in the pair.
  - Overview ≤ 1.2 screens.
  - No horizontal scroll at 390 px.
  - The `.grade-footer` is present.
- **Test pair:** the large Results locator set (`test_spa_screens_suite.py`, `test_tc_ui_31_34…`, `test_tc_ui_36_41…`); the tab navigation.

**WP-19 Settings, System status, Help, Past tests**
- **Goal:**
  - **Settings:** tabs (Models · Grading thresholds · Budget · Advanced). Each model field shows a friendly name plus a monospace secondary line and a copy button. A sticky Save/Discard bar appears only when the form is dirty.
  - **System status:** health tiles with coloured dots, plus validation checks as a checklist table.
  - **Help:** a `default`-width page with manual cards (icon, title, one line) and the assistant.
  - **Past tests:** a `DataTable` (class, test, dates, state, students) with search.
- **Closes:** VI-140–144, 213, 214, 223, 225, 235.
- **Principles:** PD + CHUNK (tabs, Advanced section), N2 + CLR-ID (friendly names), N1 (health dots, dirty-only save bar, consistent status), DATA + JAKOB (tables), GRID (key–value grid, widths sized to content), N4 (one class picker, one close). Patterns: settings tabs, sticky save bar, health tiles, data table.
- **Files:** `screens/Settings.tsx`, `screens/SystemStatus.tsx`, `screens/Help.tsx`, `screens/PastTests.tsx`.
- **Accept:** the `#setting-<key>` ids survive; TC-HELP-09 and TC-UI-18 pass.
- **Test pair:** the corresponding locators.

**WP-20 Copy pass (visual density)**
- **Goal:** every screen opens with h1 + a one-line subtitle; explanatory paragraphs move into `InfoTip`s or the Help drawer; labels become ≤ 4 words with a format line; all strings stay in `vocabulary.ts`.
- **Closes:** VI-190, 191, 233, and residual CLR-ID leaks (`jev`, "quarantined", "escalation rate", "(recorded as 'unmatched')", "Revision n"). The copy rules are applied inside WP-05–19 (see File ownership); this WP adds the census and the forbidden-terms tests and fixes whatever remains.
- **Principles:** N8 + PD + SCAN (subtitle + info tips), TYPO (short labels, sentence case), N2 + CLR-ID. Pattern: content design / UX-writing guidelines.
- **Accept:** TC-UI-24 and TC-CONSOLE-74 pass; words above the first control are ≤ 25 on every screen (new census).
- **Test pair:** the word-budget census; extended forbidden terms.

**WP-21 Responsive & mobile pass**
- **Goal:** every route works at 390×844 and 768×1024 with no horizontal scroll, the drawer nav, stacked tables and ≥44 px touch targets.
- **Closes:** VI-127 (with 18), 180–182.
- **Principles:** A11Y-1.4.10 (reflow), A11Y-2.5.8 + FITTS (touch targets), JAKOB (hamburger/drawer), PD, N8. Patterns: responsive layout, off-canvas drawer, stacked tables.
- **Accept:** a census of the 22 routes at 320, 390 and 768 px: `scrollWidth ≤ innerWidth`.
- **Test pair:** the reflow census.

**WP-22 Visual regression harness + live acceptance**
- **Goal:** `tools/ui_visual_walk.py` reproduces this audit's walk (built from `docs/design/visual-audit/2026-12-09/capture/walk_shots.py` + `walk_extra.py`, parameterised by origin and output directory) and writes full-page screenshots + metrics.
  - A `tests/browser/spa/test_visual_census.py` asserts the measurable budgets:
    - header height
    - page-height budgets per route
    - buttons visible per route
    - a single primary per region
    - no off-token values (re-uses the probe)
    - no horizontal scroll
  - Then run the paid acceptance check.
- **Closes:** guards everything (re-scores every VI-ID).
- **Principles:** N4 (consistency enforced by tests), the harness rule "every capability ships with its case" (CLAUDE.md co-evolution). Pattern: visual regression / budget census.
- **Accept:** B.9.

### B.7b Confidence on every grade (user direction, 2026-12-10)

Applies to WP-13 (student), WP-16 (AI logs), WP-17 (review queue; *not* the blind sample), WP-18 (results and exports) and WP-21 (phone). Each lists in its Accept:

- every grader's level shows that grader's confidence, and every final grade shows the final confidence with its "Based on" line
- question and student headers show the lowest or per-question final confidence
- lists can sort and filter by confidence
- teacher-confirmed grades keep the AI's confidence beside "Confirmed by you"
- CSV/Excel exports carry the final-confidence column and the per-grader confidence columns

The paired test issue adds a census: no grade on these routes renders without a `ConfidenceMeter`.
It also adds a **confidence-colour check**, so the colour rule cannot drift:

1. **Static check.** The `conf*` token values appear in the stylesheet only inside the `ConfidenceMeter` / `ConfidenceText` / `ConfidenceDistribution` / `ConfidenceSwatch` rules, and no screen file references `conf*` tokens directly.
2. **Runtime probe** on the grade routes: every element whose computed colour or background equals a `conf*` value must sit inside one of those components. Any element inside a level chip, vote dot or score bar must use an `lv*` value.
3. **Unit test.** The band function returns the same band that routing uses for a sample of values at the thresholds (59/60, 84/85).

### B.7a Additions from the independent review (part of each WP's spec and its Closes list)

- **WP-01:**
  - A written **status-colour map**: success = done/published/ready; info = running/in progress; warning = needs attention/parked/provisional; danger = failed/refused; neutral = not started/queued. Each state has one icon. The map lives in `vocabulary.ts` (VI-204).
  - One radius per component class (VI-207).
  - Body measure ≤ 72 ch, enforced by the page widths (VI-234).
- **WP-03:**
  - **Row actions** always sit in a right-aligned trailing column (VI-205).
  - **One control height scale:** 32 / 40 / 48 px. No chip buttons under 32 px, no mini-selects (VI-206).
  - No fieldset/legend containers (VI-207).
  - Cards are always `surface` white; sunken grey is only for read-only quoted student text (VI-208).
  - **One label style:** label above, 14 px/600 (VI-212).
  - **Input width matches the expected value:** sizes `xs` 80 px (numbers), `sm` 160, `md` 320, `full` (VI-213).
  - Hanging indent for wrapped choice labels (VI-216).
  - `RubricMatrix` is the *only* level-choice pattern (VI-217).
  - **One link style:** brand colour, underline on hover/focus; student names follow the same rule everywhere (VI-236).
  - **A disabled primary stays primary-shaped** (brand at 40% via a `brandDisabled` token) with its reason under the button (VI-237).
- **WP-04:**
  - A sticky top bar (VI-221).
  - A "Home" item first in the sidebar, and the brand mark links home (VI-201).
  - The sidebar keeps the same structure on every page, Home included, so items never jump (VI-200).
  - **Breadcrumbs** under the top bar on nested screens (Results › Ines Moreau; Test package › Review draft) (VI-202).
  - Status pill *inside* its context pill (VI-203).
  - The header package shows the open draft ("ENG7-READ-01 · Draft") (VI-222).
  - **Count badges** on Parked, Issues and Review (VI-226).
  - One close affordance: an ✕ icon button labelled "Close" (VI-235).
- **WP-05:** Done nodes get a teal check on white with a teal edge; the *current* node is the most prominent (VI-209).
- **WP-06 / WP-19:** remove duplicate class pickers: Past tests filters from the header context with an "All classes" toggle. "Work with this class" becomes the row's primary click (VI-223).
- **WP-09:** "Make the draft" stays disabled until every file is understood, with its reason. A sticky action bar keeps the action next to the preview (VI-229). Render extracted lines in one weight (VI-238).
- **WP-10:** the approver name is a single-line input (VI-215).
- **WP-11:** remove single-field subheads. Rename "The grade table" or render it as a table. Point fields show their current value, never a placeholder that looks empty (VI-227).
- **WP-12:** the test paper and the answer sheets are separate dropzones with separate file lists. Helper text sits under each field (VI-228).
- **WP-13:** "How was this graded?" becomes a tertiary link at 14 px, below the score (VI-220). Add a "← Results" breadcrumb and prev/next student (VI-202).
- **WP-14:** keep the action's name the same on the trigger, the dialog title and the confirm button ("Start grading"). Only one primary is visible while the dialog is open, because the backdrop covers the page (VI-231). Key–value pairs on a grid (VI-214).
- **WP-15 / WP-16:** use one unit for progress everywhere: "grading steps", with the stage named ("Grading: 34 of 48 steps"). Monitor, Jobs and Logs use the same numbers (VI-224). Controls get 8 px gaps and the menu split (VI-230). Jobs table: horizontal rules only, header "Cost" (VI-232).
- **WP-17:** the blind item hides the student's name if the design delta confirms it (VI-218). "Page 1 of 1" moves outside the quote. The subhead spacing follows the rhythm rule (VI-219).
- **WP-18:** section headings are inside cards or tabs, never floating (VI-210). Flag badges appear on student rows, and low confidence shows a warning chip (VI-211).
- **WP-19:** the System status subtitle derives from the same context as the header (VI-225). Settings key–value pairs sit on a grid (VI-214).
- **WP-20:** sentence case everywhere, and grade labels capitalised as names ("Pass", "Not yet a pass") (VI-233).

**Coverage check:** checked by script, in both directions. Every WP named in a VI row lists that VI in its `Closes:` line, and every `Closes:` entry is backed by the VI row. VI-063 is merged into VI-170. WP-22 re-scores all IDs at the end. Carry the `Closes:` lines into each issue's `Traces to:` line alongside the FR/TC IDs.

## B.8 Principles and patterns this plan applies (cite them in the design delta)

**Principles** (each Part A code maps to a work package):

- **Nielsen's 10 heuristics** — status (FlowGraph, progress, job indicator), match (plain words, no ids), control (Esc, Undo-able menus, confirm dialogs), consistency (one component library, one date/money format), error prevention (danger styling + confirm, irreversible choice cards), recognition (labelled stepper, visible context), efficiency (tables, filters, menus), minimalism (density budgets), recovery (what/why/next), help (Help drawer, InfoTips).
- **Gestalt** — proximity (label above its field, helper under it), similarity (one style per action role), common region (one box level), continuity (graph edges, timeline rail), figure–ground (modal backdrop, elevation scale).
- **Visual hierarchy and Von Restorff** — one primary per region; display type for titles and KPIs.
- **Hick's law and progressive disclosure** — overflow menus, tabs, disclosures, collapsed Operations group, list–detail editor.
- **Fitts's law** — 40/48 px targets, actions next to their objects, sticky action bars.
- **F-pattern and SCAN** — left-aligned layout, key numbers top-left, short labels.
- **Typographic scale and measure** — 8-step scale, 72 ch measure, tabular numbers.
- **8-pt (4-pt) spacing rhythm and a 12-column grid** with three page widths.
- **Colour roles, 60-30-10, and redundant encoding** (colour + icon + text).
- **Tufte's data-ink ratio** — the right chart for the job: bars for comparisons, stacked bar for distribution, matrix for rubrics, timeline for logs, tables for records.
- **WCAG 2.2 AA** — 1.3.1, 1.4.3, 1.4.10, 1.4.11, 2.4.6, 2.4.7, 2.5.8; NFR-UI-04 keyboard and landmarks.
- **Aesthetic–usability effect, and Jakob's law** — familiar SaaS patterns.

**Patterns:**

- App shell with collapsible sidebar
- Context switcher / breadcrumb
- Dashboard with a next-best-action hero
- Stepper / DAG
- Master–detail
- List–detail editor
- Data table with row actions
- Overflow menu
- Split button
- Modal confirmation with danger variant
- Drawer
- Toasts for outcomes, banners for conditions
- Empty states with a call to action
- Skeletons
- Dropzone
- Choice cards
- Tabs
- Lightbox
- Sticky action bar
- Tooltips / info tips
- Design tokens / theming

**Platform constraints honoured:** offline-first (self-hosted assets), low-end hardware (no heavy libraries; SVG and CSS only; the bundle-size budget stays as today ± 30%), readable in bright staff rooms (contrast at or above AA), text expansion for future localisation (no fixed-width labels; layouts tolerate +40% string length).

## B.9 Verification (for each work package, and at the end)

1. **Fast tier:** run `./scripts/test.sh` bare (memory: arguments drop the marker filter) and show the output.
2. **Browser tier and the honest full picture:** run `.venv/Scripts/python -m pytest -q tests/browser/spa` and then `pytest -q`. Report the reds, not just the passes.
3. **Bundle:**
   - LF-copy build into `src/aeh/console_assets/spa`.
   - `test_spa_rebuild.py`; it may skip on the Windows CRLF checkout. Say so if it does.
   - TC-UI-01b external-URL sweep.
4. **Visual walk:**
   - Run `tools/ui_visual_walk.py` against a fresh `tools/start_live_console.py` data dir.
   - Compare against `docs/design/visual-audit/2026-12-09/`.
   - Re-score every VI-ID as fixed / not fixed in a table appended to `docs/design/visual-issues.md`.
   - Check the budgets:

     | Budget | Limit |
     |---|---|
     | Header height at 1280 px | ≤ 64 px |
     | Home page height | ≤ 1.3 screens |
     | Results Overview | ≤ 1.2 screens |
     | Editor page height | ≤ 1.5 screens |
     | Horizontal scroll at 320/390/768 px | none |
     | Primary buttons per region | 1 |
     | Off-token values | 0 |
5. **Reviewer:** run the `reviewer` subagent on each PR against its issue Goal.
6. **Final acceptance:**
   - Run the paid live check from `docs/live-tests/05-console-teacher-walk.md`: `$env:AEH_LIVE_ACCEPTANCE="1"; .venv\Scripts\python.exe -m pytest -q tests/browser/spa/test_live_teacher_walk.py -m live -s`. Report its real result.
   - Repeat the manual walk at 1440 and 390 px for a final design review by an independent graphic-review agent, using the same brief as this audit.

## B.10 High-traffic accessible names and ids the redesign must keep

- **Buttons:** Make the class · Show what we understood · Make the draft · Send the answer · Approve the package · Read the papers / Read them · Start a new grading run / Start · Mark the sample · Skip and see results · Finish · Resume · Import the test / Import · Ask the assistant · Dismiss notification · Clear notifications · Give it to this student · Release to scoring · Close as unresolvable.
- **Links:** Marks file (CSV) · How was this graded? · See the questions and rubrics.
- **Labels:** Class name · One student per line · made-up practice work · This paper belongs to · Your note (optional) · Test version · Answer sheets · Test paper.
- **Regions:** What we understood · Drafting progress · Your changes · Estimated cost · Reading progress · Marking finished · Every grading run, newest first.
- **IDs:** listed in B.1-5.
- **Rule:** any change to these names goes through the paired `type:test`.
