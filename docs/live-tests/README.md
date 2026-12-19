# Live teacher test: start here

Everything needed to host, configure and run a live grading test of the system through OpenRouter, written for operators and teachers who are not programmers.

## The one-minute version

* **You can run a live test today, from the terminal.** The shipped commands create the class, publish the test, read the scanned answer sheets with a real page-reading model, and grade them with real judge models on OpenRouter. Data retention is governed by your OpenRouter account's privacy settings, which you must set; the system does not ask for zero retention (owner decision 2026-11-22). The steps are [below](#run-the-live-test-step-by-step).
* **Run it with an engineer beside you the first time.** The physics sample was exercised against real OpenRouter on 2026-10-09 and 2026-10-10; the latest recorded run completed but Mateo Rossi's (S9-003) Q4 mark was missing after citation verification, so it was not a clean pass. The cause was fixed afterwards by quote-anchored citations (#918), but a fresh live pass has not been recorded. A clean end-to-end pass across both sample classes has not been demonstrated. A separate one-student authoring walk on 2026-10-12 had citation refusals that left grades provisional and a decision-engine call that faulted before dispatch. The next supervised run may still surface surprises (see [what to watch for](#what-to-watch-for-on-the-first-run)).
* **The console now covers the whole teacher day — [`05-console-teacher-walk.md`](05-console-teacher-walk.md) is this test without the terminal.** In the browser the teacher makes the class (typed or from a class list file), drafts the test from their own documents, reviews and approves it, uploads the test paper and answer sheets and has them read through the same intake checks as `aeh ingest`, starts and watches the grading run, reviews flagged marks, completes the blind sample on the package's own levels, finalizes and amends a grade, and downloads the marks as a spreadsheet or a comma-separated values (CSV) file, plus a student's report and the test itself. The operator starts the console once from a terminal with the key and settings. The console path was checked offline against a stand-in page reader on 2026-10-18; it has not yet run against real OpenRouter. Every parked-paper decision is recorded (who, when, the student, the operator's note), and a nameless or unmatched paper can be given to the student it belongs to. See [`02-live-readiness-and-blockers.md`](02-live-readiness-and-blockers.md) for the remaining gaps.
* **The first two sample tests cover every kind of rubric line.** The physics test has multiple-choice keys and band lines. The English test has one line of each scoring method: an evidence checklist (`evidence_sum`), a band line (`bands`) and a line the teacher described in their own words (`general`). Run both to grade every rubric type. A third test, [`SCI8-PLANTS-01`](03-sample-tests-and-answer-sheets.md#3b-test-3-grade-8-science-plants-and-water-sci8-plants-01-a-point-list-with-a-maximum-and-two-criteria-on-one-question), adds the two rubric forms teachers use most beyond a set of levels (a point list with a maximum; one answer marked on two named criteria), on sheets in simulated handwriting. A fourth, `HIS8-CIVIL-WAR-01`, is a three-page handwritten essay marked on facts, structure and language. [05](05-console-teacher-walk.md#the-four-sample-tests-at-a-glance) walks through all four.
* **Run the rubric-validity check in two parts.** The [offline rehearsal](#rehearse-and-check-rubric-agreement) has 32 inspectable simulated teacher–machine pairs with known values for Cohen's kappa (κ) and quadratic weighted kappa (QWK). Both measure agreement beyond chance; QWK gives larger disagreements more weight. The supervised live check compares grades from real model calls with the sample author's preassigned bands, through the real blind and package-record flow. These ten live sheets are enough to check that comparison works, not to estimate accuracy. The teacher-facing headline needs 30 blind answers per rubric line; the live classes will show *too few*.

## Run the live test, step by step

*This is the terminal walk. The same test in the browser, as a teacher runs it, is [`05-console-teacher-walk.md`](05-console-teacher-walk.md).*

Windows PowerShell, from the project folder (the one that contains `pyproject.toml`). macOS and Linux use the same commands with `/` in paths and `export NAME=value` instead of `$env:NAME = "value"`. Allow about an hour as a planning slot, not a measured duration. The 2026-10-12 one-student integration record reports $0.154447; no durable elapsed-time measure exists, and the two-sample-class cost and runtime remain unmeasured.

### Before you start (once)

1. **Install** ([deployment tutorial, section 4](../tutorials/deployment-tutorial.md)):
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   python -m pip install .
   python -m aeh --help
   ```
   The last line should list `run, recover, console, cohort, package, author, ingest, results, logs`.
2. **Get an OpenRouter key** at openrouter.ai, and **set a spending limit in OpenRouter's dashboard** (for example $5). That limit is the real stop: the system's own ceiling only checks an estimate.
3. **Look at the models** in [`config/live-test.dev-ci.toml`](config/live-test.dev-ci.toml). The default judge is **Jev**: it grades a cell when its confidence is above 0.80; every other cell goes to a **three-judge panel** (GPT-6 Luna, GPT-6.2 Sol, DeepSeek V4 Pro 0813), with three escalation judges for disagreements. The page reader is GPT-6 Luna. Retention is governed by your OpenRouter account's privacy settings, which you must set; the system no longer requests it. If you change a model, check the new one on openrouter.ai/models first. Every line of that file is explained in its comments. For the panel leg of statistical-validity acceptance, [`config/live-test.panel.toml`](config/live-test.panel.toml) adds the random extra-grader sample (`$CFG` in Step 0 is the line to change).

### Step 0: open a terminal and set it up (every new window)

```powershell
.venv\Scripts\Activate.ps1
$env:OPENROUTER_API_KEY = "sk-or-..."      # your key; never write it in a file
$D = "$HOME\aeh-live-1"                    # a NEW, empty data folder for this test
$CFG = "docs\live-tests\config\live-test.dev-ci.toml"
# The shipped config already sets a 100% second-opinion budget and no random extra-judge sample.
```

### Step 1: check everything offline (free, no network)

```powershell
python docs\live-tests\sample-materials\check_config.py $CFG
python docs\live-tests\sample-materials\verify_sample_materials.py
```

The first should print `ACCEPTED`, profile `dev-ci`, and `OPENROUTER_API_KEY . set`. The second should end with two `OK:` lines: every sample sheet behaves at intake as expected, and both packages build with every rubric method. If either one fails, stop here.

### Step 2: the physics test (multiple-choice keys and band lines)

```powershell
$P = "docs\live-tests\sample-materials\pdf\PS9-FORCES-01"

# 2a. The class: six made-up students, marked synthetic
python -m aeh cohort create --data-dir $D --cohort ps9-class --consent synthetic --roster docs\live-tests\config\ps9-roster.txt

# 2b. The test: questions, keys, rubric, grade boundaries. Keeps the printed version identifier in $V.
$V = (python -m aeh package build --data-dir $D --spec docs\live-tests\config\ps9-forces-01.package.toml | ConvertFrom-Json).package_version
$V                                          # should print PS9-FORCES-01@ and 12 characters

# 2c. Read the papers with the real page-reading model (this calls OpenRouter)
python -m aeh ingest --data-dir $D --cohort ps9-class --package-version $V --config $CFG `
  --assessment "$P\01-test-paper.pdf" "$P\answer-sheets"

# 2d. Grade them with the real judge (this calls OpenRouter)
python -m aeh run --data-dir $D --cohort ps9-class --package-version $V --config $CFG
```

**Expect at 2c:** three sheets `ok`, two `incomplete` (Dalia Haddad's S9-004 has two ticks on one question; Farah Nasser's S9-006 has no name) and one `unmatched_assessment` (Elif Demir's S9-005 is the wrong test). Those three are parked on purpose.
**Expect at 2d:** a line starting `provider: OpenRouter`, then a result in JavaScript Object Notation (JSON), a structured text format. Copy its `run_id`. `"status": "complete"` and exit code 0 mean the run finished — also read its `grades_final`: if some judge answers were refused, the marks are held provisional and `grades_final` is 0 even though the run finished (see the table below).

### Step 3: the English test (evidence checklist, bands, teacher's own words)

```powershell
$E = "docs\live-tests\sample-materials\pdf\ENG7-READ-01"
python -m aeh cohort create --data-dir $D --cohort eng7-class --consent synthetic --roster docs\live-tests\config\eng7-roster.txt
$VE = (python -m aeh package build --data-dir $D --spec docs\live-tests\config\eng7-read-01.package.toml | ConvertFrom-Json).package_version
$VE                                         # should print ENG7-READ-01@ and 12 characters
python -m aeh ingest --data-dir $D --cohort eng7-class --package-version $VE --config $CFG `
  --assessment "$E\01-test-paper.pdf" "$E\answer-sheets"
python -m aeh run --data-dir $D --cohort eng7-class --package-version $VE --config $CFG
```

**Expect:** all four sheets (`Ines Moreau`, `Jonas Berg`, `Keiko Tanaka`, `Luis Ortega`) `ok` at intake, and a `complete` run. Copy this run's `run_id` too.

### Step 3b: a test from the teacher's own documents (the authoring walk)

The two sample tests above use packages this repository already ships. For the teacher's own test, the **teacher's path is the browser console's authoring screen** (`/#/package/author`): upload the documents in Portable Document Format (PDF), as Word documents (`.docx`), or as plain text (`.txt`), preview what was understood, start the draft job, answer the draft's open questions at `/#/package/review` (edit at `/#/package/edit`), and approve — the operating tutorial's section 5.1 walks it screen by screen. Drafting needs a configured profile, so start the console with `--config $CFG` first. The commands below are the **terminal equivalent** of the same walk (checked end to end on 2026-10-12); use them when no browser is at hand or when scripting the day. Either way, the draft reads the documents with the real page-reading model and works out the questions, rubric and grade boundaries; the teacher fills what it leaves open; the build publishes exactly as in 2b; and the class, the reading and the grading then run exactly as in 2a–2d with the teacher's package in `$V`. Allow a few minutes of model time for one document.

```powershell
# The teacher's test paper (PDF) -> a draft spec and an authoring report (this calls OpenRouter)
python -m aeh author draft --config $CFG --docs "path\to\teachers-test.pdf" --out $D\authoring

# Read the report it names, then walk the open items: one prompt per item,
# one answer per line. Enter on a blank line skips an item; Ctrl-Z then Enter
# (Ctrl-D on macOS/Linux) ends the walk early, keeping what you already answered.
python -m aeh author review --draft $D\authoring\<package-id>.package.draft.toml

# Publish it, exactly like 2b
$V = (python -m aeh package build --data-dir $D --spec $D\authoring\<package-id>.package.draft.toml | ConvertFrom-Json).package_version

# The class, exactly like 2a: a roster file of students' full names
# (docs\live-tests\config\ps9-roster.txt shows the CSV shape:
# full_name,student_ref). synthetic is for made-up students only; real
# students need the consented path (see 01-hosting-and-configuration.md,
# the consent rule).
python -m aeh cohort create --data-dir $D --cohort teachers-class --consent synthetic --roster "path\to\roster.txt"

# Read the scanned sheets and grade them, exactly like 2c and 2d but with the
# teacher's package in $V and the teacher's class:
python -m aeh ingest --data-dir $D --cohort teachers-class --package-version $V --config $CFG `
  --assessment "path\to\teachers-test.pdf" "path\to\scanned-sheets"
python -m aeh run --data-dir $D --cohort teachers-class --package-version $V --config $CFG
```

**Expect at draft:** a summary line `Drafted <package-id>: N item(s) resolved, N placeholder(s) to fill, ...` naming the models used. The authoring report sits next to the draft (`<package-id>.authoring-report.md`) — read it before reviewing: it says what was resolved and what the draft left open.
**Expect at review:** one prompt per open item, ending with `The draft is ready` and the build command — that line is printed only when nothing is left open. The draft you reviewed is the same file the build takes.
**Expect at build:** the version identifier, exactly like 2b. A draft that still carries an open item is refused, naming the field and the reason (see the table below).

### Step 4: read the results

If a teacher will give independent marks, use the console's [blind flow](05-console-teacher-walk.md#step-5-blind-sample-then-review-and-results)
first. Do not show the teacher the commands' results, exports, or the author's reference marks
until they have finished the blind sample.

```powershell
# Totals and grades, per student and for the class
python -m aeh results show --data-dir $D --run <physics run_id>
python -m aeh results show --data-dir $D --run <english run_id>

# The English marks line by line, and the check that every C_Q1 equals its two aspects' sum
python docs\live-tests\sample-materials\show_criterion_marks.py --data-dir $D --cohort eng7-class --run <english run_id>

# The console: the browser surface for the rest of the day — review flagged
# marks, the blind sample, finalize and amend, and the downloads on the Results
# screen (or `aeh results export` from here).
python -m aeh console --data-dir $D --config $CFG
```

Compare the marks with the expected ones in [`03-sample-tests-and-answer-sheets.md`](03-sample-tests-and-answer-sheets.md): the physics table in section 2, the English table in section 3. Multiple-choice marks and the C_Q1 evidence-sum lines must be exact. A written line one band off is normal; two or more bands off is a finding. Record what you see on the record sheet in [`04-test-day-plan.md`](04-test-day-plan.md).

### If something goes wrong

| What you see | What it means, and what to do |
|---|---|
| `aeh ingest` ends with `no answer sheet could be read` (exit 1) | Almost always the model, not the scans: a wrong or missing key, no credit, or a model name OpenRouter doesn't know. The warnings above it say which. Fix it and run the same command again: sheets already read are skipped. |
| Good papers come out `unmatched_assessment` at intake | The page reader probably copied only the handwriting and dropped the printed questions. This is the most important finding the test can produce: write down each paper's status and keep the folder ([02, "A risk to plan around"](02-live-readiness-and-blockers.md)). |
| `aeh run` exits 3 | The run did not finish. Read `status` and `pause_reason` in its output (for example, the cost ceiling or an OpenRouter refusal such as `No endpoints found matching your data policy`), fix the cause, and record the pause. Resume through the console's Jobs screen or queue the appropriate Resume request. Rerunning `aeh run` does not resume a paused run; it starts pending runs. Startup recovery resumes a run that was running when interrupted, or a paused run only when an unapplied Resume request is queued. |
| Many judge answers quarantined with "not the pinned order" | The judge model returns its answer fields in a different order than the system requires. Record it; it is a design question, not something to fix on the day. |
| The run fails or pauses over the decision engine (Jev) | A Jev call was refused, or the drafted rubric tripped a check the decision path makes (band names carrying numerals did this on the 2026-10-12 live pass — the run stops before any grading). Record it. Setting `$env:HARNESS_DECISION_ENGINE = "off"` keeps later runs off Jev; a run already paused over it stays paused until resumed (the row above). |
| `aeh run` reports `"status": "complete"` but `grades_final` is 0 | Some judge answers were refused, and the students' marks are held provisional rather than settled over a refused answer. The refusal lines are in the run's `stages` output and name the rule each one broke (on the 2026-10-12 live pass, judge citations failed the byte-exact document check — `FR-JUDGE-17`; the prompt/verification shape that caused it was fixed by quote-anchored citations, #918). Copy those lines into the record; do not read the provisional totals as settled marks. |
| `already exists` from `cohort create` or `package build` | Classes and packages are never overwritten. Use a new data folder (`$D`), or carry on with the one you already made. |
| `aeh author draft` exits 1, nothing written | The document step failed before anything could be written: usually the key, credit, or a model name OpenRouter doesn't know — the warnings above it say which. A draft that finished but left items open does **not** exit 1: it prints its report's name and the report says what is still open. |
| The draft says `N unresolved`, or its report names items still open | The model could not settle those items. The report (`<package-id>.authoring-report.md`) lists which and why. Answer them at review if the teacher can, or re-draft with a clearer document. Never build a draft that is not ready — the build refuses it (next row). |
| `aeh package build` refuses with `still carries the placeholder sentinel` | The draft was never reviewed, or an item was skipped at review. Run `aeh author review --draft` on the file the refusal names, answer the field it names, and build again. Nothing was published by the refused build. |

### What to watch for on the first run

These have mostly been seen once now (2026-10-12, the authoring walk below), so the open questions are narrower: whether the page-reading model's markup clears intake on scan-quality sheets (it did on a typed generated sheet), what a full class really costs and takes (the one-student integration record reports a cost of
$0.154447 but has no durable elapsed-time measure; a six-student class is still unmeasured), whether a live judge now cites cleanly after the quote-anchored fix (#918; the 2026-10-12 pass
predates it, and on that pass most of the four judged units were refused, holding the marks
provisional), and whether the Jev decision engine answers (it has still never answered: the run
stopped before dispatching to it). The full list is in
[`02`](02-live-readiness-and-blockers.md).

## Rehearse and check rubric agreement

This is the operator flow for the blind comparison in the
[statistical-validity design delta](../design/statistical_validity_design_delta.md#8-live-acceptance-real-openrouter-panel-profile).

**1. Rehearse the numbers offline.** From a checkout with the developer install
(`python -m pip install -e . -r requirements-dev.txt`), run:

```powershell
python docs/live-tests/sample-materials/rehearse_agreement.py
python docs/live-tests/sample-materials/rehearse_agreement.py --pairs 29
python docs/live-tests/sample-materials/rehearse_agreement.py --pairs 30
```

The default run should report **25 exact matches out of 32, Cohen's κ 0.6049, QWK 0.6836**.
At 29 it must withhold the coefficients; at 30 it must report **23 exact, κ 0.5706, QWK 0.6535**.
This uses the real blind label and package-record code with [scripted grade pairs](sample-materials/agreement-pairs.csv),
not a model or a teacher. It needs no key and uses a disposable store.

**2. Exercise the live comparison on the small samples.** After the privacy and cost checks
above, use a fresh data folder (not the terminal or browser walk's folder), with no
`HARNESS_FIXTURE_DIR` or profile override if you mean to call real models:

```powershell
python tools/live_validity_check.py --profile panel --data-dir "$HOME/aeh-validity-panel"
```

Use `--profile smoke` and a different empty folder for a cheaper trial. The check reads and
grades the synthetic ENG7 and PS9 papers, marks real blind seats from the author's intended
bands, finishes the sample, checks the recorded comparisons, and attempts to purge the two
synthetic classes. Save the printed report; the purged classes are not available for a follow-up
teacher walk. Exit 0 means each
workflow stage ran and each class has a verified comparison; 1 means a required stage failed or
agreement was not exercised; 2 means the check refused to start. *Too few* is expected, not a
failing κ. All costs must be approved before running this step. An offline stand-in run is not a
new live result.

**3. For the teacher walk**, follow [05](05-console-teacher-walk.md#step-5-blind-sample-then-review-and-results)
for independent blind marks. Rehearse **Mark examples** separately with the
[ready-to-upload practice sheets and simulated teacher marks](03-sample-tests-and-answer-sheets.md#rubric-clarity-examples-keep-separate).
See [04](04-test-day-plan.md#statistical-evaluation-what-the-figures-mean) for what to record and
what differences can tell you about the rubric.

## Read in this order

| # | Document | Read it if you are | What it gives you |
|---|---|---|---|
| 1 | [`02-live-readiness-and-blockers.md`](02-live-readiness-and-blockers.md) | Everyone, first | What works, the gaps that are still open, and the risks to plan around |
| 2 | [`01-hosting-and-configuration.md`](01-hosting-and-configuration.md) | Setting up the machine | Profiles, install, data folder, OpenRouter key and limits, the consent rule, every setting, a security checklist |
| 3 | [`../tutorials/deployment-tutorial.md`](../tutorials/deployment-tutorial.md) | The engineer beside the operator | The full command-line path (section 8), with what each command prints and every refusal explained |
| 4 | [`../tutorials/operating-tutorial.md`](../tutorials/operating-tutorial.md) | The operator and the teacher | How the console works, all its pages and commands, and the phases of the grading life cycle |
| 5 | [`03-sample-tests-and-answer-sheets.md`](03-sample-tests-and-answer-sheets.md) | Preparing the test | Two sample tests covering every rubric scoring method, rubrics, keys, ten answer sheets (including three awkward ones), expected results |
| 6 | [`04-test-day-plan.md`](04-test-day-plan.md) | Running the day | Stages, roles, timeline, record sheet, pass criteria, teacher questions, and the statistical evaluation (Cohen's kappa, quadratic weighted kappa, ordinal Krippendorff's alpha, the 30-answer minimum, and what to record) |
| 7 | [`05-console-teacher-walk.md`](05-console-teacher-walk.md) | The teacher and the operator on the day | The same test driven entirely from the console: class, test, papers, run, review, downloads |

## What is in the other folders

| Path | What it is |
|---|---|
| [`config/live-test.dev-ci.toml`](config/live-test.dev-ci.toml) | The configuration for the test, with every line explained: the `dev-ci` profile, the page-reading model, the default Jev judge (gate 0.80), the three-judge fallback panel and its escalation judges, the cost ceiling. |
| [`config/live-test.panel.toml`](config/live-test.panel.toml) | The same `dev-ci` profile with a panel that can show agreement: three judges from three model families, three escalation judges, and the random extra-grader sample at 0.07 (its comment says how to raise it for a small class). |
| [`config/live-test.edge-local.toml`](config/live-test.edge-local.toml) | The local-mode template `tools/live_local_check.py` takes: the `edge-local` profile with the two model blocks (and `served_as`) to fill in. Nothing leaves the machine. |
| [`config/ps9-forces-01.package.toml`](config/ps9-forces-01.package.toml), [`config/eng7-read-01.package.toml`](config/eng7-read-01.package.toml), [`config/sci8-plants-01.package.toml`](config/sci8-plants-01.package.toml), [`config/his8-civil-war-01.package.toml`](config/his8-civil-war-01.package.toml) | The package specs `aeh package build` publishes. Physics: multiple-choice keys and band lines. English: one line of each scoring method — evidence checklist (`evidence_sum`), `bands`, and the teacher's own words (`general`). Build both to grade every rubric type. Science: a key, a point list with a maximum, a question on two named criteria, and a checklist. |
| [`config/ps9-forces-01.aehpkg`](config/ps9-forces-01.aehpkg), [`config/eng7-read-01.aehpkg`](config/eng7-read-01.aehpkg), [`config/sci8-plants-01.aehpkg`](config/sci8-plants-01.aehpkg), [`config/his8-civil-war-01.aehpkg`](config/his8-civil-war-01.aehpkg) | Ready-made backups of the same packages, importable in the console without a terminal (**Set up a test package → Import a test**). The `.package.toml` beside each imports the same way. |
| [`config/ps9-roster.txt`](config/ps9-roster.txt), [`config/eng7-roster.txt`](config/eng7-roster.txt), [`config/sci8-roster.txt`](config/sci8-roster.txt), [`config/his8-roster.txt`](config/his8-roster.txt) | The class lists for `aeh cohort create --roster`: a `full_name,student_ref` CSV. The screens and reports show the names; the refs are internal. |
| [`sample-materials/pdf/`](sample-materials/pdf/) | The sample PDFs (22 files): tests, model answers, rubrics, answer sheets, three practice sheets for Mark examples, and a teacher reference |
| [`sample-materials/build_sample_materials.py`](sample-materials/build_sample_materials.py) | Rebuilds those PDFs, identically every time (standard library only) |
| [`sample-materials/verify_sample_materials.py`](sample-materials/verify_sample_materials.py) | Builds both packages from their specs, runs every sample sheet through the system's real intake checks, and checks that a run would grade every rubric method, with no network and no cost |
| [`sample-materials/check_config.py`](sample-materials/check_config.py) | Tells you whether a configuration file will be accepted, before you start anything |
| [`sample-materials/show_criterion_marks.py`](sample-materials/show_criterion_marks.py) | After a run: each student's mark per rubric line (a checklist with its items beneath), and a check that every checklist mark is the sum of its items |
| [`sample-materials/intended_bands.py`](sample-materials/intended_bands.py) | The band each sample answer was written to earn, per judged line — the "teacher" marks `tools/live_validity_check.py` uses for its blind sample. Self-checks against each sheet's reference points. |
| [`sample-materials/build_rehearsal_data.py`](sample-materials/build_rehearsal_data.py) | Builds a practice data folder (a finished run over three demo students — Nadia Rahman, Oliver Grant, Sofia Mendes — no network) to rehearse the console on. Needs the developer install (`pip install -e . -r requirements-dev.txt`). |
| [`../../tools/live_validity_check.py`](../../tools/live_validity_check.py) | The live validity check: builds both sample classes, grades them through the console on a named profile, marks the blind sample from `intended_bands.py`, and prints the refusal rate, cited share, agreement figures and purge outcome. Refuses a non-synthetic class. |
| [`../../tools/live_local_check.py`](../../tools/live_local_check.py) | The local smoke: probes a local model server's `served_as` names, reads and grades the four English sheets on `edge-local`, and prints what happened. Nothing leaves the machine (deployment tutorial, section 6.7). |

## How this was checked

* **Against real OpenRouter (2026-10-12): the authoring walk (Step 3b), end to end.** `aeh author draft` read a one-page Year-7 fractions test paper and drafted `math7-fractions-01` with the config's models: the questions, the rubric and the grade boundaries it resolved itself, and the summary line and authoring report named what it left open. The review walk filled the rest (the teacher name and one model answer) and printed the build command only when the draft was ready; a premature build was refused naming the sentinel field. The build published, a generated answer sheet cleared every intake gate (`ok`, `v0`–`v4` match), and the run finished — recorded cost **about $0.15** for one student. Most of the four judge replies were refused by the byte-exact citation check (see the `grades_final` row above), so the marks stayed provisional; the verified verdict was applied. The prompt/verification shape that caused those refusals was fixed afterwards by quote-anchored citations (#918); this record describes the old run. The run record and its integration test disagree on the refusal count, so this guide does not state a precise count. Two findings from the same pass are recorded in the table above: a stored pause does not resume on rerun, and the decision engine faulted before dispatch because the drafted band names carry numerals the decision request may not carry.
* **Against real OpenRouter (2026-10-03):** a one-field call, a judge-style three-field call, and a page image to the vision model, each answered through a zero-retention host by the models the config ships with.
* **Against a stand-in for OpenRouter on the same machine:** the command-line path through `cohort create`, `package build`, `ingest` and `run`, and the request format (which, since 2026-11-22, carries no zero-retention fields).
* **Offline, with no model:** both package specs build and publish, all ten sample sheets go through the real intake checks as the guide says, and a `dev-ci` run over each class would grade every rubric line of every method (`verify_sample_materials.py`); the intended-band table adds up against every sheet (`intended_bands.py`). `show_criterion_marks.py` was checked against a graded run built by the repository's test fixtures. `tools/live_validity_check.py` runs both sample classes through the console on a stand-in transport and drafts the blind sample from `intended_bands.py` (`tests/integration/conform/test_tc_conform_20_live_check_tool.py`); `tools/live_local_check.py` is the operator's pre-class smoke against their own model server (deployment tutorial, section 6.7).
* **Not yet checked:** the two sample classes end to end against real OpenRouter (the 2026-10-12 pass covered the authoring walk and a one-student run), a live pass after the quote-anchored citation fix (#918), a real model reading these tutorial pages, the Jev decision engine answering a real call (it has only ever faulted before dispatch), and real cost and run time for a full class. Those are what the first live test shows.
