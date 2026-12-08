# The live teacher test, in the console

*The same live test as the [README's step-by-step](README.md#run-the-live-test-step-by-step), driven from the browser instead of the terminal: the teacher makes the class, makes the test, reads the papers, starts the grading run, reviews, finalizes and downloads the results without typing a command. Read [02](02-live-readiness-and-blockers.md) first, and use the record sheet in [04](04-test-day-plan.md).*

## What is different from the terminal walk

| Step | Terminal walk (README) | Console walk (this page) |
|---|---|---|
| Start | (no console needed until step 4) | **One terminal step:** the operator starts the console with the key and the settings |
| Class | `aeh cohort create … --roster` | **Set up a class**: name, whose work, the class list typed or imported from a file |
| Test package | `aeh package build --spec …` | **Set up a test package → From your documents**: the test paper, model answer and rubric drafted, reviewed and approved |
| Reading the papers | `aeh ingest …` | **Load papers**: choose the test paper and the answer sheets, confirm, watch them read |
| Grading | `aeh run …` | **Start a run**: choose the test version, confirm the priced start, watch it on **Monitor run** / **Jobs** |
| Results | `aeh results show`, `aeh results export` | **Results**: marks, each student, change a grade, finalize, and download the spreadsheet, a comma-separated values (CSV) text file, a student's report or the test itself |

The reading and the grading go through exactly the same code as the terminal commands: the console's papers upload calls the same intake door `aeh ingest` uses (same page reader, same five checks, same parking), and its run start is the same run `aeh run` starts.

**Where this was checked, honestly.** The console path was driven end to end in a browser on 2026-10-18 against a stand-in for OpenRouter that answers each page with the sample script's transcript (the same stand-in `aeh ingest`'s own checks use): class from the typed list → the English sheets read (4 of 4 ready) → priced run start. The intake half is a permanent regression case (`TC-CONSOLE-77`). It has **not yet been run against real OpenRouter**; that is what this walk is for. Record it as a first run.

## Step 0: start the console (operator, the one terminal step)

Windows PowerShell, from the project folder:

```powershell
$D = "$HOME\aeh-console-1"                       # a NEW, empty data folder for this test
.venv\Scripts\python.exe tools\start_live_console.py --data-dir $D `
  --config docs\live-tests\config\live-test.dev-ci.toml --env-file .env-dev
```

The launcher refuses to start unless the process will serve this checkout's code and browser
files, and it reads the OpenRouter key only from `.env-dev` (never from a command line). That
prevents an older installed copy from silently grading with the wrong settings.

It prints `provider for runs started here: OpenRouter …` and the console's address, and opens the browser. Leave this window open: closing it stops the console (the work already done is kept).

> **Do not start the console with `python -m aeh console` from the project folder.** That runs
> whatever copy of the package is installed in `.venv`; after a pull it is often older than this
> checkout, and the console then grades with old code without saying so. The visible symptom is a
> run that keeps pausing with *"A judging step was waiting for an answer that could not be
> verified"* even though the fix is in the repository. Use the launcher above. If you must run
> `python -m aeh`, make the install current first, once:
> `.venv\Scripts\python.exe -m pip install -e .`

> **No orchestration settings to export.** The shipped config file sets the second-opinion budget to 100% (a small class) and turns the random extra-grader sample off. The default judge is Jev (gate 0.80); every cell Jev does not accept above that gate goes to the three-judge panel, and a disagreement may widen it to five. The run-start banner and **Settings** show both with *"from the config file"*. An environment variable still overrides the file if you set one.

**Check:** the browser shows the home page with nine stages, and the top bar says *Class: None yet*.

## Step 1: the class (teacher)

Open **Set up a class** in the left sidebar (`/#/class`).

1. **Class name:** `eng7-class` (lower-case letters, digits, `-`, `_` or `.`).
2. **Whose work is this?** choose **made-up practice work**. This is the consent class; it can never be changed afterwards, and only made-up work may go to OpenRouter without consent ([01, the consent rule](01-hosting-and-configuration.md)).
3. **Students:** either
   * **Type or paste them** — one full name per line: `Ines Moreau`, `Jonas Berg`, `Keiko Tanaka`, `Luis Ortega` (the paste also accepts first name, last name and an optional student identifier, separated by tabs); or
   * **Import a class list file** — choose `docs\live-tests\config\eng7-roster.txt`, a `full_name,student_ref` CSV. The screen lists the four students by name (and any problem line, with its line number) before anything is written.
4. **Make the class.**

**Expect:** *Class eng7-class is ready.* The class appears above the form with its four students, each *no paper yet*, and the top bar's *Class* switcher names it. The home page's stage 1 is *Done — 4 students.*

Late student? **Add students** under the class takes the same one-per-line list.

## Step 2: the test package (teacher)

### Route A — the teacher's path: from the test's own documents (default)

Open **Set up a test package → From your documents** (`/#/package/author`).

1. Upload the three documents from `docs\live-tests\sample-materials\pdf\ENG7-READ-01\`: `01-test-paper.pdf`, `02-model-answer.pdf`, `03-rubric.pdf`. Each shows *Understood* once its preview is read.
2. Start the draft. It runs as a job (this calls OpenRouter; allow a few minutes) — its progress is on the page and on **Jobs**.
3. Answer the open questions at **Review the draft** (`/#/package/review`); fix anything else in the editor (`/#/package/edit`).
4. **Approve.**

**Check before going on — this matters:** the published package's name must be **`ENG7-READ-01`**, the test code printed on every answer sheet. The papers' right-test check compares the two; a drafted package named anything else parks every sheet as the *wrong test*. If it is not, stop and record it (it is a finding about the drafting), then use Route B.

A drafted package's rubric is the model's reading of `03-rubric.pdf`, so its marks can differ from the expected-marks tables in [03](03-sample-tests-and-answer-sheets.md), which were written for the spec package. That difference is itself something to record.

### Route B — the exact sample package (console import)

When the session must reproduce [03](03-sample-tests-and-answer-sheets.md)'s expected marks exactly, import the shipped backup of that package:

1. Open **Set up a test package** (`/#/package`).
2. Under **Import a test from its backup file**, choose
   `docs\live-tests\config\eng7-read-01.aehpkg` and press **Import the test**.
3. Confirm **Import**. The console adds it as a **published** test named `ENG7-READ-01`,
   with the rubric and answer keys the expected-marks tables were written for.
4. Open **Test & rubrics** (the sidebar, or **See the questions and rubrics** beside the
   published test) and check the questions and levels are the ones you meant to grade.
   An imported test has no draft to review, so this screen is the only way to read it.

The `.package.toml` beside the backup is the package **spec**, not a backup: it is text, and
the console's import accepts only `.aehpkg` archives. A developer who wants to build from the
spec can do so with the console stopped (or in a separate data folder):

```powershell
python -m aeh package build --data-dir $D --spec docs\live-tests\config\eng7-read-01.package.toml
```

That publishes the same package; the teacher then sees it as *Published* in the top bar and skips
to step 3.

**Expect (either route):** the home page's stages 2–4 are *Done* and the top bar's package badge says *Published*.

### Rubric clarity rehearsal (optional)

Try three made-up papers to see whether the system reads the marking guide the way you do. No printing, scanning, or calculations are needed.

**Before you start:** Import the sample version of **The Lighthouse Keeper (`ENG7-READ-01`)** using Route B above (or ask the operator to import it). The practice marks below match that version.

**Get the files:**

| File | What to do with it |
|---|---|
| [The Lighthouse Keeper test paper](sample-materials/pdf/ENG7-READ-01/01-test-paper.pdf) | Upload in **Test paper** if asked. It contains the questions, not the students’ answers. |
| [Practice Example One](sample-materials/pdf/ENG7-READ-01/rubric-clarity-examples/upload/practice-example-one.pdf), [Practice Example Two](sample-materials/pdf/ENG7-READ-01/rubric-clarity-examples/upload/practice-example-two.pdf), [Practice Example Three](sample-materials/pdf/ENG7-READ-01/rubric-clarity-examples/upload/practice-example-three.pdf) | Upload all three in **Answer sheets**. They are filled in but have no marks. |
| [Simulated teacher marks](sample-materials/pdf/ENG7-READ-01/rubric-clarity-examples/teacher-marked-reference-do-not-upload.pdf) | **Open this file; do not upload it.** Page 1 tells you which levels to choose. |

1. Open **Set up a test package**. Under **Your marked examples**, click **Mark examples** next to **ENG7-READ-01**.
2. Choose the test paper in **Test paper** if that field is shown. Choose the three practice papers in **Answer sheets**. If asked **Whose papers are these?**, choose **Made-up practice papers**. Click **Upload the examples** and wait for all three papers to appear.
3. Open **Mark this paper** if the form is not already open. Use page 1 of the reference file to pick four levels: two for Q1, one for Q2, and one for Q3. Click **Save my marks for this paper**. Repeat until all three say **Marked**.
4. Click **Check my examples** and wait for **Where the system read your rubric differently**. For each difference, read **You**, **The system**, and **Its reason**. If both marks seem reasonable, the rule may need clearer wording. If the rule is clear, note what the system missed; you do not need to change the rule. If no differences appear, the rehearsal is complete.
5. If **Questions about your rubric** appears, choose **Skip this step** for this rehearsal. That keeps the original marking guide for the rest of the walk.

Use these three papers only in **Mark examples**. Do not put them in **Load papers** or use them in the later blind sample. This rehearsal checks whether the marking guide is understood, not how often the system gets marks right.

## Step 3: reading the papers (teacher or operator)

Open **Load papers** (`/#/papers`).

1. **Test these papers answer:** the published version (`ENG7-READ-01@…`).
2. **The test paper in Portable Document Format (PDF):** `docs\live-tests\sample-materials\pdf\ENG7-READ-01\01-test-paper.pdf`. Needed once per class: every sheet is checked against it. (Afterwards the screen says *Already in for this class.*)
3. **Answer sheets:** select all four files in `…\ENG7-READ-01\answer-sheets\`. The list of files to read appears under the button.
4. **Read the papers**, then **Read them** in the confirmation (it says the files go to the page reader in the console's settings).

The files are sent one by one, then read on the console's own worker, so you can leave the page. A progress bar shows *N of 5 done* and the last file's outcome; the same job is on **Jobs** as *Reading the papers*. This calls OpenRouter once per page.

**Expect:** *5 file(s) done: 4 paper(s) ready to grade, 0 parked, 0 already read, 0 not read.* Every student says *paper read*. Home stages 5 and 6 are *Done*.

Sending a sheet again is harmless: it is reported *already read* and never graded twice.

### The physics class (the parking drill)

Repeat steps 1–3 for physics: class `ps9-class` from `docs\live-tests\config\ps9-roster.txt`, package `PS9-FORCES-01` (route A from `…\PS9-FORCES-01\`'s three documents, or route B: import `ps9-forces-01.aehpkg`), and the test paper plus the six sheets in `…\PS9-FORCES-01\answer-sheets\`.

**Expect:** *3 paper(s) ready to grade, 3 parked* — Dalia Haddad (S9-004, `incomplete`, a doubled tick), Elif Demir (S9-005, `unmatched assessment`, the wrong test), Farah Nasser (S9-006, `incomplete`, no name). The screen links to **Parked**, where each paper is resolved with a note that is recorded with your name and the time:

* **Farah Nasser (no name):** *This paper belongs to* → choose them (only students with no paper yet are offered; with the shipped roster that is Farah Nasser) → **Give it to this student**. It is graded as theirs.
* **Dalia Haddad (doubled tick):** write which tick you read in the note (for example *Q1 is C — the second tick was crossed out*) and **Release to scoring**; correct that mark later on the student's result if it needs it.
* **Elif Demir (wrong test):** **Close as unresolvable**, note which test it is, and upload it on the right class's **Load papers**.

## Step 4: the grading run (teacher or operator)

Choose the class in the top bar if it is not already chosen, then open **Start a run** (`/#/run`).

1. **Test version:** the published version.
2. **Start a new grading run.** The confirmation says what will be graded, under which settings profile (`dev-ci`), and the **estimated cost**.
   A class can be graded again after a run ends: **Jobs → Grade again** opens this screen for the
   same class, and starting creates a **new run beside the old one** — the earlier run, its
   Issues and its Results stay available. A run still being driven must be resumed or cancelled
   first, so two workers never grade the same class at once.
3. **Start.** The console opens **Monitor run**, which refreshes itself; **Jobs** shows the run's progress and cost so far.

**Expect:** Monitor offers **Mark the sample** once results are ready (`results_ready`, or
`complete` on older runs). This is not a claim that every grade is final. Watch OpenRouter's
dashboard for spend. If the run pauses, see the [README's troubleshooting table](README.md#if-something-goes-wrong).

## Step 5: blind sample, then review and results

1. On Monitor choose **Mark the sample** (`/#/review/blind`). Do **not** open the review queue,
   Results, the sample answer key, or downloads before making your own marks. Exports are not
   held back by the blind screen. Use the answer text or scanned page and that line's rubric
   descriptions only; no system level should be preselected or revealed.
2. Choose a level for each drawn answer. Choices are saved as **drafts**; only **Finish** writes
   blind labels. If some seats are unmarked, record how many. If you deliberately skip, record
   that no comparison was collected, rather than treating the class as a passing comparison.
3. After Finish, inspect **You / The system** together. Record more/less credit by rubric line
   before amending anything. On **Results**, look for **How closely the marking matched yours**;
   on the test's package page, look for this class's contribution to **How well this test has been
   marked so far**. A recorded class with *too few* is expected; a finished draw with no recorded
   contribution is a finding. [04's record sheet](04-test-day-plan.md#statistical-evaluation-what-the-figures-mean)
   separates paired counts, Cohen's kappa (κ), quadratic weighted kappa (QWK), and exclusions. Both statistics adjust for chance; QWK gives larger differences between rubric levels more weight.
4. Now open **Review** (`/#/review`) and inspect the flagged marks, then open student results
   to see feedback and rubric levels. Finalize the batch, and try **Change a final grade** with
   a reason. The change is recorded but is not a new blind label.

## Step 6: download the results (teacher)

Still on **Results**, the **Download the results** panel:

| Button | What you get |
|---|---|
| Marks spreadsheet (Excel) | The marks as an `.xlsx` workbook |
| Marks file (CSV) | The same marks as a CSV file |
| The chosen student's report (PDF) | The report of the student picked in *Student for the report* |
| The test and its grading guide (PDF) | The test package as a readable document |
| Backup of the test | The package's `.aehpkg` backup file, which **Set up a test package → Import a test from its backup file** imports on another console |

The same screen also has **Correct an answer key** (a multiple-choice key found wrong after the run: choose the question and the right answer, and that question's marks are worked out again for the class) and **Review window** (how many hours grades stay open before finalizing settles them).

**Marks version** 1 is every student's marks as first given. Version 2 lists only the students whose final mark was changed (the change from step 5), with the changed mark.

**Expect:** each download opens or saves a file; the version-1 CSV has one row per student with the totals the Results screen first showed.

## The paid acceptance check (engineers, before a release)

The exact same browser path can be run by one local command, with the key in `.env-dev`:

```powershell
$env:AEH_LIVE_ACCEPTANCE = "1"
.venv\Scripts\python.exe -m pytest -q tests/browser/spa/test_live_teacher_walk.py -m live -s
```

It starts its own console from this checkout in a fresh folder, creates the class, drafts and
approves the test from its documents, reads the four papers, grades them with OpenRouter, and
checks Results and a downloaded marks file. It costs real credit. A missing key or browser is
*not run*, never a pass. Run it before accepting a large change to authoring, reading papers,
grading or the console. The fake-transport suites still cover the fast regressions, but they
cannot prove this live path.

## What still needs a terminal or an engineer

| What | Why | Instead |
|---|---|---|
| Starting the console, with the key and the config file | Environment settings are read when the console starts | Step 0, once |
| The exact sample package (route B) | The console imports only `.aehpkg` backups; building from a spec is a developer route | Import `eng7-read-01.aehpkg` (or `ps9-forces-01.aehpkg`) on **Set up a test package**, or use the one `aeh package build` line |
| `show_criterion_marks.py` (C_Q1 = its two aspects' sum) | It is an engineer's check script | Run it after the session, as the README's step 4 says |

## If something goes wrong in the console

| What you see | What it means |
|---|---|
| *… was not accepted: no class named …* / *choose the published test …* | The upload was refused before anything was stored: pick the class in the top bar, and a published test version |
| *these papers cannot be read under this console's settings: …* | The class's consent does not allow the configured page reader (a `real` class on OpenRouter). Nothing was sent |
| *… not read — this class has no test paper yet* | Upload the test paper first, then the sheets |
| The reading job fails: *no file could be read* | Almost always the page reader: the key, the account's credit, or the model name. Fix it, restart the console, and upload again — sheets already read are skipped |
| Good sheets come out parked as the *wrong test* | Check the package name equals the printed test code (step 2's check), or the page reader dropped the printed questions ([02, "A risk to plan around"](02-live-readiness-and-blockers.md)) |
| Starting the run is refused because the random extra-grader sample needs more judges | The config file's `orch_random_arm_rate` is not 0 (or the environment overrides it): set it to 0, restart the console, start again |
| A run pauses | **Monitor run** names the reason; the README's table explains it; resume from **Jobs** |
