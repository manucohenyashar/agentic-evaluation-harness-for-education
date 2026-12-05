# Live-test readiness: what is still open, and the proof

*Read this before you schedule the first live teacher test. This page lists only what is still unresolved. Blockers that were closed survive as one-line entries in the register below, so the documents and tests that cite their reference codes still resolve; the detail lives in the repository's history and the cases named.*

## The verdict

**A supervised OpenRouter test can be run with the shipped commands, with an engineer beside the operator.** The code paths exist for `aeh cohort create`, package publication, `aeh ingest` (the V0–V4 intake checks), `aeh run`, and `aeh results show` / `export`. Real OpenRouter calls have verified the request formats, and the 2026-10-12 authoring walk drafted and published a teacher's package, ingested a generated sheet, and completed a one-student run. That is not an end-to-end live pass of both sample classes: the run exposed citation refusals that left grades provisional and a decision-engine failure before dispatch (the citation refusals' cause was fixed afterwards by quote-anchored citations, #918, but no fresh live pass has been recorded). Record those outcomes; do not describe the live test as passed.

The console is now the teacher-facing single-page application (SPA), the part you use in the browser, for the whole day: class setup, package authoring, reading the papers, run control, review, blind sampling, finalization, amendments and the results downloads ([05](05-console-teacher-walk.md)). The one remaining operator-facing step is starting the console from a terminal with the key and settings. The browser path was checked offline on 2026-10-18, not yet against real OpenRouter. The older S1–S14 pages remain separate operator/audit reads, with their own limitations.

What is still open falls into three groups:

* **Teacher-independent operation:** the console's start needs the operator's terminal once; everything after it is in the browser.
* **What further live runs can settle:** handwriting, class-scale cost and speed, the Jev decision engine, judge citation reliability, and the observed behavior of pause/resume during a live run.
* **Other recorded gaps:** the creator of a cohort, and whether the model uses each field's `name`.

## Closed blockers, kept for the citations

`B` labels identify blockers. `TC` prefixes a test case and `FR` prefixes a functional requirement; the rest of each code identifies the component and the specific case or requirement.

* **B1 — no shipped path both called OpenRouter and allowed the console. Closed 2026-10-03.** `aeh run` and the console's start-run grade through OpenRouter under `dev-ci` (`HARNESS_FIXTURE_DIR` set selects recordings, the test tier), the command prints a `provider:` line naming what will answer, and the console still refuses `cloud-hosted` on purpose. Cases `TC-PIPE-24` to `TC-PIPE-26` (`tests/unit/pipe/test_openrouter_launch.py`).
* **B2 — the request was not the usual chat format. Closed 2026-10-03.** The provider sends the standard chat shape, the plain slug, names refusals in OpenRouter's own words, and explains an empty answer from a reasoning model; checked with the real calls above. Cases `TC-PROV-60` to `TC-PROV-63`. Its leftovers are open gaps below.
* **B3 — nothing created a cohort, its consent class or its roster. Closed 2026-10-03.** `aeh cohort create`, `add-students` and `show`; cases `TC-ORCH-59`, `TC-ORCH-60`. Since 2026-10-18 the SPA's Classes screen creates a class (typed or from a class list file, previewed before it is written) and adds late students, through the same door.
* **B5 — the teacher's package-setup path did not exist. Closed by the console authoring flow.** The SPA now accepts Portable Document Format (PDF) files, Word documents (`.docx`) and plain-text (`.txt`) source files, drafts a package, presents unresolved items for review/editing, and publishes through the package build gate. `aeh package build --spec` remains the developer or system-generated package-specification route using the `.toml` configuration format; the legacy S3/S4 read-back limitations below apply only to those older pages, not to the SPA's authoring flow.
* **B6 — the privacy check had no known answer format. Closed 2026-10-03.** Every request carried `"provider": {"zdr": true, "data_collection": "deny"}`. **Superseded 2026-11-22** (owner decision: "All models should not ask for zero retention as this policy is managed by my OpenRouter account outside the system"): no request asks for zero retention and no model is checked for it; retention is governed by the OpenRouter account's privacy settings, which the operator sets. If those settings leave no host, OpenRouter refuses the call with a Hypertext Transfer Protocol (HTTP) error (`HTTP 404 ... No endpoints found matching your data policy`) and the run pauses. Case `TC-PROV-64` (re-based).

## The open gaps

### B4. SPA scan upload reaches intake — closed 2026-10-18, live use unverified

`aeh ingest` remains the operator's paper-reading path: the test paper once per class, and answer sheets through the intake checks, parking every paper that fails (`src/aeh/pipeline/intake.py`). Under `dev-ci`, page-reading requests go to OpenRouter under the account's privacy settings (the system does not request zero retention), and the consent gate refuses a `real` cohort before sending work. Re-running skips scans already read into the cohort. A read cut off by Ctrl-C is handled by the next `aeh ingest` (`TC-PIPE-32`). The 2026-10-12 live authoring pass cleared a generated typed sheet through intake; real handwritten pages and class-scale reading remain unverified.

Browser intake now exists. The SPA's Papers inbox uploads the test paper and the answer sheets; each upload asks to be read (`POST /api/v1/uploads?read=1`), is refused before a byte is stored when the class, the test version or the class's consent does not allow it, and is otherwise queued for a per-class reading job on the console's own worker. The job reassembles the staged chunks (so an upload over four mebibytes (MiB) is read whole) and calls `ingest_files` — the `aeh ingest` door — so the page reader, the five checks, the skip of a sheet already read and the parking are the command's own. Progress is on the Papers inbox and the Jobs screen. Case `TC-CONSOLE-77` (`tests/unit/console/test_tc_console_77_papers_upload_reads.py`) drives it over the sample physics sheets through the real `OpenRouterProvider` to a stand-in OpenRouter.

Still true:

* Page-reading calls happen before a run exists, so they are not counted against a run's cost ceiling. OpenRouter's own spending limit remains the spending stop.
* The browser path has not been used against real OpenRouter yet; the first live use is a finding to record.

### Package setup: teacher flow shipped; legacy S3/S4 remain limited

The teacher's package path is the SPA authoring flow: upload the source documents as PDF, Word (`.docx`) or plain text (`.txt`), preview the extracted content, start the draft job, resolve or edit open items, then approve and publish. Authoring requires a configured profile. The console's package screens do not use the old S3/S4 confirmation route. The terminal `aeh author draft` / `aeh author review` and `aeh package build --spec` paths remain available for operator, developer and system-emitted use.

The older server-rendered pages are a separate operator/audit surface. S3 can render a package's question inventory when addressed to that package; S4 is count-only for answer keys. Those limitations do not imply the teacher's SPA authoring path is missing. Class creation and browser intake, the gaps once listed here, shipped on 2026-10-18.

### B7. Distinguish the teacher SPA from the legacy S1–S14 pages

The console now has two different surfaces. The SPA is the teacher workflow, with controls for package authoring/approval, run start and monitoring, review, blind sampling, finalization, grade amendment, and parked-paper resolution. The server-rendered S1–S14 pages remain separate operator/audit reads; do not infer SPA limitations from them or describe all console pages as read-only.

Known limitations of the legacy pages include:

* **S1** needs a package-version address and shows a limited package card, not a teacher authoring flow. **S3** can list questions when addressed to the package. **S4** remains count-only for answer keys.
* **S10 and S11** are fixed explanatory text and do not show drawn submissions. The blind sample screen exists in the SPA at `/#/review/blind`, shows the drawn seats and offers each seat's own declared levels from the package; submissions outside the draw are refused.
* **S8** shows the identifiers (IDs) of parked papers and stored crops but not the reason; the SPA Parked screen shows the reason, match note and available release/close choices. The SPA records every decision with its note and can give a nameless paper to its student (B8, closed 2026-10-18).
* **S13** remains limited compared with the SPA student-results view, which shows narrative feedback and band information.
* **S12 and S7** are not the cost view; the SPA Jobs screen displays each draft/run job's progress and cost so far. The SPA finalize and amend flows write through the enumerated controls; they are not the legacy pages' audit rendering.
* Legacy band selectors remain generic/inert; the SPA grade-amendment form and the SPA blind-sample screen both use the package's rubric levels.

**Teacher-independent operation:** the SPA supports the grading day end to end; the operator starts the console once.

### B8. Resolving a parked paper records the decision — closed 2026-10-18

`resolve-quarantine-item` now refuses any word other than `matched`, `unresolvable` or `assigned` (a typo no longer closes a paper by accident), and `matched` is refused for a paper whose student the identity check (V3) did not match — such a paper is given to a student (`assigned`), closed, or rescanned with the student's full name written on the `Student:` line and read in again with `aeh ingest` (`TC-CONSOLE-51`, `TC-CONSOLE-52`, over the sample sheets parked by the real intake checks).

The record now exists. Cohort migration 35 (`ingest_quarantine_decision`, owned by M-INGEST) adds an append-only `quarantine_decision` trail: every release, close and assignment is one row with the operator's name as the console supplied it, the time, the student (for an assignment), the identity check's own verdict before the decision, and the operator's note — the tick they read on a doubled mark, the test a wrong-test paper belongs to. A repeated identical decision records nothing new (FR-CONSOLE-02), and a purge removes the trail with the class.

A third resolution, **`assigned`**, gives a nameless or unmatched paper to the student on the class list it belongs to: the paper's `student_ref` becomes that student and its identity check is recorded as passed by the operator, so it is graded instead of only closed. It is refused for a student not on the list, one who already has a paper in the class, or no student — never grading a paper under nobody or a student twice. A doubled mark is still scored on the page reader's reading (the document is immutable); the note records the operator's reading, and the mark is corrected on the student's result if needed. Cases `TC-CONSOLE-78` (`tests/integration/console/test_quarantine_resolution_b8.py`).

Design note for `/detailed-design-generator`: this widens `resolve quarantine item`'s declared write fields (FR-CONSOLE-32) to the submission's `student_ref`/`v3_identity` and the decision trail; fold that into the next design delta.

### B9. The teacher can fix every class and paper mistake in the browser — closed 2026-10-19

A walk of the console from the teacher's side, looking for the mistakes a teacher or operator will make and the questions they will be asked, found ten places where the only way out was a terminal or an engineer (`docs/design/console_teacher_corrections_delta.md`, §1). All are closed in the browser:

* **A rescan graded the student twice.** Intake skipped only a byte-identical scan, so a sharper rescan was read as a second paper for the same student. It is now parked as a second copy (FR-INGEST-41); the Parked screen keeps one of the two. `TC-PIPE-38`, `TC-INGEST-59`.
* **The class list could not be corrected.** A misspelt name is corrected in place, a student listed by mistake is taken off (FR-CONSOLE-64/65). `TC-CONSOLE-81`.
* **A paper under the wrong student, the wrong file, the wrong test paper.** A matched paper moves to the right student with its marks, recorded; an ungraded paper is removed so the right scan can be read; the wrong test paper is replaced, with its sheets, while nothing is graded (FR-CONSOLE-66…68). `TC-CONSOLE-82…84`.
* **Who is missing?** The class, papers and run-start screens name the students with no paper yet (FR-CONSOLE-69); a delete that cannot happen says why before it is offered. `TC-CONSOLE-85`.
* **Past results.** **Past tests** lists every graded test by class, test and date and finds a student by name across them; the run switcher names runs the same way (FR-CONSOLE-70). `TC-CONSOLE-86`.
* **Students were shown by ID.** Every screen and message now names students by their full name; the ID follows the name only when two students share it (FR-UI-22).

Still open, by design: a late paper after a run is graded by a new run of the whole class; a run started by mistake is paused, not deleted (operating tutorial, section 6).

## The small gaps, and what only a live run can settle

| Still open | What it is | How to close it |
|---|---|---|
| Real handwriting | The sample sheets are typed; no page-reading model has read a real scanned page | Add two or three hand-written, scanned sheets to the first live run |
| Whether the model uses each field's `name` | Many open models' chat templates drop it, so the model may see each field's value without its field name; the judge's and extractor's values carry their own labels (`criterion_id: …`), but some setup and synthesis values do not | One recorded comparison per model family on the first run |
| A model with no host allowed by the account's privacy settings is found at its first call, not at run start | Nothing is checked at run start (retention is the account's policy); the run pauses at the first call, which OpenRouter refuses under those settings | Read the first live run's behaviour; consider a pre-run check |
| The cohort's creator is not recorded | Only the time is stored | A schema migration, with the next cohort work |
| Resuming a paused run from the console | The SPA Jobs screen offers Pause and Resume controls; each queues a request for the orchestrator. A live pause/resume round trip has not yet been measured during the real OpenRouter run. | Exercise both controls during the next supervised live run and record the time to resume |
| The Jev decision engine | The config names OpenRouter's alias (`openrouter/typesafe/jev-latest@2026-11-20`, owner decision 2026-11-20; it serves `typesafe/jev-1.14` that day, and one drive of a run stays on the build its first answer came from; a run resumed in a new process may continue on a newer build). It has not answered a real call from this system yet. Like every OpenRouter model, Jev is neither checked for nor asked for zero retention (owner decisions 2026-11-20 and 2026-11-22); whether a host allowed by the account's privacy settings serves the alias is not verified, and if none does OpenRouter can refuse the Jev call | The live acceptance (`TC-CONFORM-17/18`) exercises the Jev leg on the nightly; read the per-criterion accept/fallback rates and band agreement off its report |
| Real cost and real run time at class scale | One supervised one-student run happened on 2026-10-12; its integration record reports $0.154447, but the duration was not recorded in a durable run record. No class-scale run has happened. | Measure cost and elapsed time off the first supervised class run, using the cost ceiling as the guard |

## Found on the first live run (2026-10-09) and fixed: the page reader's markup parked every sheet

**What happened.** The first live physics intake (`gpt-6-luna` reading the six PS9 sheets) parked all six. The model read the pages correctly. Its markup, though, was not in the shape the intake checks read:
* it wrote one mark region per printed option (`[ ] A`, `[X] C`, …) with no `selection=`, so every tick was stored as unreadable;
* it left the written answers untagged;
* it called question 5's parts `Q5` instead of the package's `Q5a`/`Q5b`.

The prompt (v4) never asked for any of those, and the page request never named the package's question ids. Every stand-in for the model returned perfect markup whatever it was asked, so the offline check could not catch it.

**The fix** (`ingest-transcribe-v5`):
* The prompt states the rules: one mark region per multiple-choice question with `selection=<letter>`, and `question_id=` on every answer.
* Every page request names the package's questions and their option letters (`declared_questions`).
* The intake also reads a run of tick boxes written one per option as the single mark it describes: one ticked box is the answer, two or more is a double mark, none is blank. The stage detail records this as `folded_option_marks`.
* The stand-ins now check that each page request states the rules and names the questions.

**The second live run (v5)** confirmed the reader now writes exactly that markup. It also exposed a knock-on effect: the test paper's regions carry no question tags, so the right-test check fell back to comparing the whole test paper with only the sheet's *tagged answers*. Good sheets scored 0.02–0.07, under the 0.10 floor. That fallback now compares the whole sheet with the whole paper: good sheets score 0.28–0.35 and the wrong test 0.03.

On both runs the reader also **misread the printed test name on one sheet of six** (`S9-FORCES-01`, `PS9-FORCE-01`). The gate deliberately stays strict, so such a sheet parks as `uncertain` for the operator to confirm. Expect it, and record it as a reading error.

Regression cases: `TC-REG-15`, `TC-INGEST-56`, `TC-INGEST-57`. `TC-REG-15` includes a live case, run with a key set.

## Found on the third live run (2026-10-10) and fixed: inline headers, and reply formats nobody stated

* **Headers on the same line as their region marker.** On Elif Demir's sheet (S9-005) the reader wrote `<!-- region: … -->Assessment: ENG7-READ-01<!-- /region -->`. The header readers only looked at the start of a line, so the sheet seemed to name no test and no student. It was parked as `incomplete` ("no student identity found") instead of `unmatched_assessment`. The same parse decides what is redacted, so the written name also reached a model unredacted. Both are fixed; the readers accept a marker on either side (`TC-INGEST-58`).
* **The extractor and the judge were never told the reply format.** The extraction prompt said only "Reply with the byte offsets…", and the live model answered in prose, so every written answer failed to extract and the run stalled with no grades. The judge prompt said "the reply fields in their pinned order" but never named them. Both prompts now state the exact JavaScript Object Notation (JSON) fields (`extract-prompt/3`; the judge prompt is now `judge-prompt/4`, whose quote-anchored citation shape is described below). The extract, judge and synthesis parsers also accept JSON wrapped in a code fence or after a sentence. Prose is still refused. Regression case: `TC-REG-16`.

**Result of a fresh live pass with both fixes (`Data\aeh-live-2`).** Intake gave exactly the guide's outcome (3 `ok`; Dalia Haddad's S9-004 and Farah Nasser's S9-006 `incomplete`; Elif Demir's S9-005 `unmatched_assessment`). The run reached `complete`. Aisha Bello (S9-001) scored **10 / A** and Daniel Kim (S9-002) **7 / B**, both exactly as expected. Mateo Rossi's (S9-003) Q4 mark is missing (2 so far, against the expected 3 / D).

**gpt-6-luna misreads identifiers often.** Over four live intakes it misread the printed test name on one or two sheets of six each time (`S9-FORCES-01`, `PS9-FORCE-01`, `P9-FORCES-01`), and once a student's written identifier. The gates park each one for the operator rather than guess, which is correct, but it means extra operator work on every class. On the latest run two sheets of six were misread, so the live check `TC-REG-15` failed its one-in-six limit. The sample sheets now carry the full name on the `Student:` line and the internal ref on an optional `Student ID:` line; a misread **name** is the identity failure to watch, while a misread ID is ignored when the name matches exactly one student. Consider comparing reader models on this before the teacher test.

**Fixed after the third live run: model-counted byte offsets.** The extractor quoted the right passage, but the offsets it gave pointed a little earlier in the transcript, and the system derived the evidence text from the offsets; Mateo Rossi's (S9-003) Q4 was not graded because the judge cited a range that failed the exact-match check. Validity S1 (#918, `judge-prompt/4`) fixed the cause: judge replies now quote the text with their offsets, and a span that fails verification is re-anchored to the unique byte-exact occurrence of its quote within the unit's answer region. A fresh live pass after that fix has not been recorded, so treat citation reliability as unverified in practice. Re-run the live test in a **new** data folder: one that was already read skips its sheets and keeps the old transcripts.

## A risk to plan around, not a blocker: right-test check can park good papers

The right-test gate (V4) compares the words in a student's answers with the words in the question. Its floor is `0.10` (`HARNESS_INGEST_V4_SEMANTIC_FLOOR`). If the page reader returns **only** the handwriting for each answer, most good papers score `0.00` to `0.04` and are **parked**. Reproduce it with `python docs/live-tests/sample-materials/verify_sample_materials.py --answers-only`: in that mode six of the seven good sheets are parked as `unmatched_assessment` (the seventh, Ines Moreau's E7-001, passes at `0.108`, just over the floor), and the two sheets that should have been `incomplete` also come out as `unmatched_assessment`. If the answer sheet reprints each question and the reader transcribes the page verbatim, the same papers score `0.24` to `0.93` and pass (the ten sample sheets, as an ideal reader would return them). So:

* print the question above each answer space, as the sample sheets do;
* expect good papers to land in quarantine on the first test if the reader drops the printed question, and treat that as information, not failure;
* the floor is a knob, but lowering it weakens the wrong-test check (the printed test name and the question layout still catch the wrong-test sheets).

## Remaining work, in order

These are checkable goals for future backlog planning; issues are created only through `/plan-to-issues`.

1. **Live use of the console path.** *Goal:* run [05](05-console-teacher-walk.md) against real OpenRouter and record each step's outcome; browser scan intake, class setup and the downloads shipped on 2026-10-18 and were checked offline only.
2. **Live-operation evidence.** *Goal:* record a supervised live pause/resume cycle, class-scale cost and duration, handwriting intake, and Jev behavior; investigate the citation-verification refusals before treating the authoring walk as a successful live grading demonstration.

No workflow gap remains for teacher-independent operation beyond starting the console; item 1 is what proves it live. Package authoring, run controls, review, blind sampling and finalization have shipped; do not re-list them as future console work.
