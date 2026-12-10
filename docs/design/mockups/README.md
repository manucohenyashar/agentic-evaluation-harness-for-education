# Console redesign mockups

Static mockups of the proposed look from
[console-visual-rebuild-plan.md](../console-visual-rebuild-plan.md). They illustrate the
direction only: they are not the shipped UI and not a pixel spec. The plan's work packages
and acceptance criteria govern the implementation.

Every screen shares one shell:

- **Top bar:** brand, the Class › Test › Run context pills, global search (`Ctrl K`), help.
- **Sidebar:** Home; the nine "Grading day" stages as a labelled stepper; Records; Operations with count badges; Settings / System status / Help.

The sample class (English 7 · Room 4, 38 students, "Reading check 1") is the same on every
screen, so the images can be read as one evening's work.

**Confidence on every grade.** Every grader's level and every final grade carry a confidence meter: a bar, the percentage and High/Medium/Low. This holds on student detail, grades by question, the review queue (desktop and phone), AI logs and results, and the final confidence says what it is based on. The blind sample deliberately shows none. Teal, amber and red are reserved for confidence on grade screens. Levels and scores use an indigo scale, and grader disagreement uses plum (tokens in `src/mock.css`). Rule: plan B.2 "Confidence on every grade" and B.7b.

## Brand and home

| Image | Shows | Plan |
|---|---|---|
| [brand.png](brand.png) | The brand, Daymark (chosen), built on trust in the teacher's own test and rubric (the trust chain: you write it, Daymark applies it with evidence, you sign off): logo and its meaning (clock ring, check as clock hands, amber AI node), sizes and variants, the five brand themes, voice, colour, how the brand shows in the product | B.2–B.4 · WP-01/02 |
| [brand-names.png](brand-names.png) | Four name and logo options scored against the teacher's ownership, education, trust, time, AI and modern tech, plus the naming rules | B.2 · WP-02 |
| [home.png](home.png) | Dashboard: next-step hero, parked callout, the nine stages as a flow graph (class and test tracks meet at the upload), stat tiles, recent activity, what to reteach | B.5, B.6 · WP-04/05 |

## Prepare

| Image | Shows | Plan |
|---|---|---|
| [class.png](class.png) | Class list with master–detail. Student table with paper status, last grade and trend; the row menu holds the actions, with "Take off the list" in red | WP-06 |
| [class-new.png](class-new.png) | "New class" dialog. Every field shows its limits; consent is three choice cards marked "Can't be changed later" | WP-06 |
| [author.png](author.png) | Create a test from documents: route cards, dropzone, a "What we understood" summary per file with the text faded behind "Show all", a draft summary, segmented drafting progress | WP-09 |
| [draft.png](draft.png) | Check the draft: the open questions come first, a checklist rail with a sticky Approve (disabled with its reason), collapsible questions with the rubric | WP-10 |
| [rubrics.png](rubrics.png) | The test package: questions and model answers, a rubric matrix (levels × criteria), the grade policy as a threshold bar, versions | WP-08 |

## Read and grade

| Image | Shows | Plan |
|---|---|---|
| [papers.png](papers.png) | Upload papers as a 3-step form: version, test paper, answer sheets (dropzone, per-file progress). Per-student paper status on the right | WP-12 |
| [parked.png](parked.png) | Parked papers: queue list, scanned pages with the missing page flagged in place, one recommended action, danger action last | WP-12 |
| [runstart.png](runstart.png) | Start grading: summary tiles, what happens per stage, settings in plain words, the estimated cost as the main figure | WP-14 |
| [runstart-confirm.png](runstart-confirm.png) | Confirm dialog: same action name as the button, cost repeated large, spending limit | WP-14 |
| [monitor.png](monitor.png) | Running run: progress ring, stage pipeline, per-criterion grader progress (never per student, R63); the overflow menu puts the danger item last | WP-15 |

## Review

| Image | Shows | Plan |
|---|---|---|
| [blind.png](blind.png) | Blind sample: no AI grade, no name; the answer on paper, large level cards with keys 1–3; Skip states its cost | WP-17 |
| [review.png](review.png) | Review queue: time budget, one disputed answer, the graders' votes per level, the queue rail | WP-17 |
| [grading.png](grading.png) | **Grades by question:** every answer to a question, not only the disputed ones. Level distribution, filters (disputed, low confidence, changed by you), quoted evidence, vote dots, status, keyboard marking, level guide | WP-17/18 |
| [student.png](student.png) | One student: header with the total, score bar per question, criterion levels with evidence and feedback, the scanned page beside the marks with the quoted words highlighted | WP-13 |

## Deliver and records

| Image | Shows | Plan |
|---|---|---|
| [results.png](results.png) | Results Overview tab: status banner, KPI tiles, what to reteach, grade distribution, student table | WP-18 |
| [downloads.png](downloads.png) | Results Downloads tab: grouped files (Marks / Reports / Backup), one primary, a marks-version picker, a provisional warning | WP-18 |
| [past.png](past.png) | Past tests: class progress chart across the term, skills over time, a table of every graded test | WP-19 |

## Operations, settings and help

| Image | Shows | Plan |
|---|---|---|
| [ai-logs.png](ai-logs.png) | **AI logs**, the log view most teachers use, built for a very large dataset (thousands of AI decisions per run, tens of thousands per term). One unit, the *answer* (student × rubric part), not raw AI calls. Search in your own words, shown back as editable filter chips; scope switch (this run / test / term); one-click views with counts; a whole-run overview map, one square per answer, where search matches are outlined; results grouped by rubric part with evidence highlights and grader votes; a side panel telling how one grade was decided step by step, from reading the page to your sign-off, with the teacher's rubric level on top and the raw AI requests hidden behind a support disclosure | WP-16 |
| [logs.png](logs.png) | **Jobs & logs** with structured search: query tokens (`student:`, `stage:`) with autocomplete, saved searches, facets with counts (level, stage, question, who), a time histogram with a selected range, highlighted matches, an expandable record (votes, why, cost, raw record) | WP-16 |
| [status.png](status.png) | System status: readiness banner, health tiles, a checks list, console facts | WP-19 |
| [settings.png](settings.png) | Settings: section nav; AI graders shown by role, with the model id as a copyable support line; grading rules with format lines and a changed marker; budget; a save bar that appears only when there are unsaved changes | WP-19 |
| [help.png](help.png) | **Help with the agentic assistant:** a chat that shows what it checked (steps), answers with numbered sources, offers action buttons that only open the screen ("nothing happens until you confirm"), and says it can be wrong. Manuals beside it | WP-19 |
| [mobile.png](mobile.png) | Phone (390 px): home with the next step first, one review answer per screen, the navigation drawer | WP-21 |

The students, numbers and model names are invented. "Daymark" is the chosen
brand name (2026-12-10), pending a trademark and domain check.

## Regenerate

The sources are in `src/`:

- HTML for each page.
- `mock.css`: the B.3 token proposal.
- `shell.js`: the shared top bar, sidebar and inline icons.

The sources use only the vendored Inter fonts from `ui/src/fonts`, so they render offline.

```powershell
.venv\Scripts\python.exe docs\design\mockups\src\render.py
```

This writes 1440 px-wide full-page PNGs next to this README, using Playwright with the Edge channel. A variant such as `class#new` opens the page with that URL hash, which shows a dialog, and is saved as `class-new.png`.
