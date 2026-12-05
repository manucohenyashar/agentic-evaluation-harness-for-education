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
.venv\Scripts\Activate.ps1
$env:OPENROUTER_API_KEY = "sk-or-..."            # your key; never write it in a file
$D = "$HOME\aeh-console-1"                       # a NEW, empty data folder for this test
python -m aeh console --data-dir $D --config docs\live-tests\config\live-test.dev-ci.toml
```

It prints `provider for runs started here: OpenRouter …` and the console's address, and opens the browser. Leave this window open: closing it stops the console (the work already done is kept).

> **No orchestration settings to export.** The shipped config file sets the second-opinion budget to 100% (a small class) and turns the random extra-grader sample off (it has ONE judge). The run-start banner and **Settings** show both with *"from the config file"*. An environment variable still overrides the file if you set one.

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

### Route B — the exact sample package (operator, before the session)

When the session must reproduce [03](03-sample-tests-and-answer-sheets.md)'s expected marks exactly, the operator publishes the shipped package once, in the same terminal, **before** the teacher starts (stop the console with Ctrl-C, run this, start it again as in step 0):

```powershell
python -m aeh package build --data-dir $D --spec docs\live-tests\config\eng7-read-01.package.toml
```

Record it as an operator step. The teacher then sees the package as *Published* in the top bar and skips to step 3.

**Expect (either route):** the home page's stages 2–4 are *Done* and the top bar's package badge says *Published*.

### Rubric clarity rehearsal (optional)

1. In **Set up a test package**, choose **Mark examples** for the published ENG7 version.
2. Upload the three clean [calibration-only answer sheets](03-sample-tests-and-answer-sheets.md#rubric-clarity-examples-keep-separate)
   as made-up practice work. Mark each line in the form and save the marks. Do not send the
   calibration examples through the class inbox or use them for the blind check later.
3. Choose **Check my examples**. On **Where the system read your rubric differently**, compare
   *You* with *The system* and its reason. If both readings are defensible, identify the descriptor
   that needs a concrete distinction. If the rule is already clear, record a grading or reading
   error rather than rewrite the rubric to match the machine. Record what you see even if no
   disagreement appears. This screen should not show an agreement percentage or a statistical agreement score.
4. Answer a clarification question if offered, or skip. Record the resulting version or pending
   gate status. A clarified version is not an on-the-spot replacement for a delivered grade.
   To compare with the sample author's preassigned bands later, keep the exact original ENG7
   version for the scored class; if practising revisions, use a separate rehearsal folder.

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

Repeat steps 1–3 for physics: class `ps9-class` from `docs\live-tests\config\ps9-roster.txt`, package `PS9-FORCES-01` (route A from `…\PS9-FORCES-01\`'s three documents, or route B with `ps9-forces-01.package.toml`), and the test paper plus the six sheets in `…\PS9-FORCES-01\answer-sheets\`.

**Expect:** *3 paper(s) ready to grade, 3 parked* — Dalia Haddad (S9-004, `incomplete`, a doubled tick), Elif Demir (S9-005, `unmatched assessment`, the wrong test), Farah Nasser (S9-006, `incomplete`, no name). The screen links to **Parked**, where each paper is resolved with a note that is recorded with your name and the time:

* **Farah Nasser (no name):** *This paper belongs to* → choose them (only students with no paper yet are offered; with the shipped roster that is Farah Nasser) → **Give it to this student**. It is graded as theirs.
* **Dalia Haddad (doubled tick):** write which tick you read in the note (for example *Q1 is C — the second tick was crossed out*) and **Release to scoring**; correct that mark later on the student's result if it needs it.
* **Elif Demir (wrong test):** **Close as unresolvable**, note which test it is, and upload it on the right class's **Load papers**.

## Step 4: the grading run (teacher or operator)

Choose the class in the top bar if it is not already chosen, then open **Start a run** (`/#/run`).

1. **Test version:** the published version.
2. **Start a new grading run.** The confirmation says what will be graded, under which settings profile (`dev-ci`), and the **estimated cost**.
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

## What still needs a terminal or an engineer

| What | Why | Instead |
|---|---|---|
| Starting the console, with the key and the config file | Environment settings are read when the console starts | Step 0, once |
| The exact sample package (route B) | Building from a spec file is a developer route | Route A, or the one `aeh package build` line |
| `show_criterion_marks.py` (C1 = C1a + C1b) | It is an engineer's check script | Run it after the session, as the README's step 4 says |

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
