# Sample tests and answer sheets for the first live test

*Four tests, ready to use, with student answer sheets that behave like a real class: strong papers, middle papers, weak papers, and the awkward ones every teacher knows (the paper with no name, the wrong test, the doubled tick).*

Everything here is **made up**. The students do not exist, so these papers are marked `synthetic`, which is what lets them go to OpenRouter without anyone's consent (see [01, section 7](01-hosting-and-configuration.md)).

The printable materials use Portable Document Format (PDF) and are in [`sample-materials/pdf/`](sample-materials/pdf/). They are produced by one script, and every claim below about what the intake does with them was checked by running them through the real intake rules.

---

## 1. What is in the box

```
sample-materials/pdf/
├── PS9-FORCES-01/                  Grade 9 Physical Science: Forces and Motion (10 marks)
│   ├── 01-test-paper.pdf           what the students sat
│   ├── 02-model-answer.pdf         the teacher's worked answers
│   ├── 03-rubric.pdf               the marking scheme, in statement form
│   ├── 04-blank-answer-sheet.pdf   a form to print and fill in BY HAND
│   └── answer-sheets/              six finished sheets (S9-001 Aisha Bello … S9-006 Farah Nasser)
├── ENG7-READ-01/                   Grade 7 English: Reading Response (8 marks; every rubric method)
│   ├── 01-test-paper.pdf
│   ├── 02-model-answer.pdf
│   ├── 03-rubric.pdf
│   ├── 04-blank-answer-sheet.pdf
│   └── answer-sheets/              four finished sheets (E7-001 Ines Moreau … E7-004 Luis Ortega)
├── SCI8-PLANTS-01/                 Grade 8 Science: Plants and Water (13 marks; the three evidence
│   │                               rubric types, and a question marked on two separate skills)
│   ├── 01-test-paper.pdf
│   ├── 02-model-answer.pdf
│   ├── 03-rubric.pdf
│   ├── 04-blank-answer-sheet.pdf
│   └── answer-sheets/              four sheets in simulated handwriting (S8-001 Noa Peretz … S8-004 Jonah Ellis)
└── HIS8-CIVIL-WAR-01/              Grade 8 History: The American Civil War (24 marks; a three-page essay
    │                               marked on facts, structure and language)
    ├── 01-test-paper.pdf
    ├── 02-model-answer.pdf
    ├── 03-rubric.pdf
    ├── 04-blank-answer-sheet.pdf
    └── answer-sheets/              four essays, three handwritten pages each (H8-001 Maya Lindqvist … H8-004 Caleb Whitfield)
```

Beside them, [`config/`](config/) holds what the system is given for each test: the package spec it publishes (`ps9-forces-01.package.toml`, `eng7-read-01.package.toml`, `sci8-plants-01.package.toml`, `his8-civil-war-01.package.toml`), the ready-made backups the console imports (`ps9-forces-01.aehpkg`, `eng7-read-01.aehpkg`, `sci8-plants-01.aehpkg`, `his8-civil-war-01.aehpkg`), and the class list (`ps9-roster.txt`, `eng7-roster.txt`, `sci8-roster.txt`, `his8-roster.txt`: a comma-separated values (CSV) file with a `full_name,student_ref` header). Between them, the three tests use every way the system can score a rubric line, and every rubric type an open question can use (the table in section 3b).

The four setup files per test are the ones the design says a teacher uploads: **test paper, model answer, rubric** (and, optionally, marked papers). The `answer-sheets/` are the "students" for the run.

**Honest limit:** the physics and English sheets are *typed*, not handwritten. A typed page is the easy case for a page-reading model. These sheets rehearse the paper trail (names, ticks, wrong tests, blanks), not handwriting. The science and history sheets are a step closer: a printed booklet with the name, the tick and every answer in **simulated** handwriting (a handwriting font in blue ink with a small wobble, as images with no text layer underneath). That exercises the image path, but a font is far tidier than a real student's hand. To test handwriting, print the `04-blank-answer-sheet.pdf`, have two or three people fill it in by pen, scan to PDF, and add those files next to these. Keep the printed `Assessment: …` and `Student: …` lines legible; the student identifier (ID) line, labelled `Student ID:`, is optional.

## 2. Test 1: Grade 9 Physical Science, "Forces and Motion" (`PS9-FORCES-01`)

Time 25 minutes, 10 marks. Units in the question table: kg means kilograms, m/s² means metres per second squared, and N means newtons. Three multiple-choice questions (MCQs), one written explanation, and one question that is half multiple choice, half explanation (the design's "circle the answer and explain" case).

| Question | What is asked | Answer key / best answer |
|---|---|---|
| **Q1** (MCQ) | A moving object has zero net force. What does it do next? | **C**: keeps moving at a steady speed |
| **Q2** (MCQ) | Which unit measures force? | **B**: newton |
| **Q3** (MCQ) | A 2 kg trolley accelerates at 3 m/s². What is the net force? | **C**: 6 N |
| **Q4** (written) | A book rests on a table. Using forces, explain why it is not accelerating. | Weight down and normal force up, equal, so net force zero |
| **Q5a** (MCQ) | A cyclist rides at steady speed. The forward force is ... the resistive force. | **B**: equal to |
| **Q5b** (written) | Explain your choice in (a). | Net force zero, linked to steady speed (Newton's first law) |

**Rubric lines** (the system calls them criteria). The written lines use four statement bands, best first, so the marker picks "which is true", not "how many out of 3":

| Line | Question | Kind | Points |
|---|---|---|---|
| C1, C2, C3, C5 | Q1, Q2, Q3, Q5a | Multiple choice: marked by key lookup, no judge involved | 1 each (0 or 1) |
| **C4** | Q4 | Written, four bands | Full 3 · Adequate 2 · Limited 1 · None 0 |
| **C6** | Q5b | Written, four bands | Full 3 · Adequate 2 · Limited 1 · None 0 |

The exact band wording (what *Full*, *Adequate*, *Limited*, *None* each require) is in `03-rubric.pdf`.

**Grade policy** (said in plain language, as the setup step asks): *the test total is out of 10; 8 or more is an A, 6 or more a B, 4 or more a C, 2 or more a D, below 2 an F.*

### The six answer sheets

"Expected" is the sample author's reference mark, **not** system output or an independent teacher's mark. The scripted live check uses those bands; in the teacher walk, mark from the answer and rubric before consulting this table. The "intake" column was **checked**: it is what the real intake rules do with the sheet when the page is read well.

| Sheet | Student | Story | Q1 | Q2 | Q3 | Q4 | Q5a | Q5b | Expected total / grade | Intake (checked) |
|---|---|---|---|---|---|---|---|---|---|---|
| `S9-001-strong` | Aisha Bello | Everything right, full explanations | C ✓ | B ✓ | C ✓ | Full | B ✓ | Full | **10 / A** | admitted (`ok`) |
| `S9-002-middle` | Daniel Kim | One slip, two half answers | C ✓ | B ✓ | **B ✗** | Adequate (both forces, no "equal") | B ✓ | Adequate ("balanced", no link to steady speed) | **7 / B** | admitted |
| `S9-003-weak` | Mateo Rossi | Thinks a moving object needs a constant push | **D ✗** | **A ✗** | C ✓ | Limited (gravity named, table "is strong") | **A ✗** | Limited (friction, no balance) | **3 / D** | admitted |
| `S9-004-doubled-mark-and-blank` | Dalia Haddad | Two ticks on Q1; Q4 left empty | **A and C** | B ✓ | C ✓ | **none (blank)** | B ✓ | Full | **6 or 7 / B** once Q1 is decided | **parked**: `incomplete`, structure check (V2) fails |
| `S9-005-wrong-test` | Elif Demir | Handed in the English answers against this test | n/a | n/a | n/a | n/a | n/a | n/a | n/a | **parked**: `unmatched_assessment`, right-test check (V4) mismatch: the page names `ENG7-READ-01` |
| `S9-006-no-name` | Farah Nasser *(forgot to write it)* | A good paper with no name on it | C ✓ | B ✓ | C ✓ | Full | B ✓ | Full | **10 / A** once the operator gives it to Farah Nasser | **parked**: `incomplete`, identity check (V3) unmatched |

What each parked sheet is there to prove:

* **Dalia Haddad's sheet (`S9-004`)**: the system must not guess which tick the student meant, and must not treat a **blank answer** as a scanning error. The operator looks at the image crop on S8, if one was stored, and decides (B8 applies here too).
* **Elif Demir's sheet (`S9-005`)**: the "confident zero" trap. A paper for the wrong test would otherwise be scored 0 by every judge in agreement. The system must stop it before any judge sees it.
* **Farah Nasser's sheet (`S9-006`)**: nobody is silently assigned a grade they did not earn. Because V3 did not match an identity, `matched` release is refused. Give it to Farah Nasser on the Parked screen (`assigned`; B8 in [02](02-live-readiness-and-blockers.md)), or have their full name written on the `Student:` line, rescan and read it again with `aeh ingest`. An identifier alone would not resolve it.

**What you should see in the class view** after the three parked sheets are handled: the three admitted sheets have grades (A, B, D). Dalia Haddad's S9-004 may be released after an operator checks the mark, or closed as unresolvable; Elif Demir's S9-005 should be closed or re-ingested under the correct package; Farah Nasser's S9-006 is assigned to Farah Nasser and graded (10 / A), or closed. Q3 shows two of the three initially admitted students correct; Q1 shows one wrong option chosen (D), the "needs a constant push" misconception.

## 3. Test 2: Grade 7 English, "The Lighthouse Keeper" (`ENG7-READ-01`): every rubric method

Time 20 minutes, 8 marks. A 150-word original passage and three constructed-response questions. No multiple choice, so the key-lookup path is not used here: the physics test covers it.

This test is the one that exercises **every way the system can compute a rubric line's score** (its *scoring method*, `score_method` in the package). Each question uses a different one:

| Line | Question | Scoring method | How the line's mark is computed | What a judge sees |
|---|---|---|---|---|
| **C_Q1** | Q1: who and what each evening | **Points up to a maximum** (`evidence_sum`) | The **sum** of its two items, out of 2. C_Q1 itself is never judged | Nothing: C_Q1 is a grouping record |
| ↳ **C_Q1_aspect1** | Q1 | an item of C_Q1 (two bands: *absent* 0 / *present* 1) | 1 if the answer gives **at least one** point from the list | the two bands of C_Q1_aspect1 |
| ↳ **C_Q1_aspect2** | Q1 | an item of C_Q1 (two bands: *absent* 0 / *present* 1) | 1 if it gives **at least two different** points from the list | the two bands of C_Q1_aspect2 |
| **C_Q2** | Q2: why keep the lamp burning | **Levels** (`bands`, the default) | The points of the band awarded: *None* 0 · *Limited* 1 · *Adequate* 2 · *Full* 3 | the four bands |
| **C_Q3** | Q3: how Tomas changes | **Teacher's own words** (`general`) | The teacher wrote, in prose, how to arrive at a mark; the system derived four bands from it and the teacher confirmed them: *None* 0 · *Retell* 1 · *Change* 2 · *Evidenced* 3. From then on it grades exactly like a bands line | the four derived bands (never the teacher's prose) |

Q1 is written the way exam boards write points up to a maximum: *"1 mark for each different point from the list, up to 2"*, from a list of six (names Tomas; the lighthouse keeper; climbs the steps; wipes the lens; lights the lamp; keeps it burning until dawn). The system turns that into the two cumulative items above, so the cap holds by construction: no answer can earn more than 2, and a point said twice in other words counts once. The rubric's own words say what the answer does ("names", "gives a point from the list"), never "correct": the review screen flags evaluative words like that one, since they tell the grader how good the answer is, not what to look for.

The rubric PDF (`03-rubric.pdf`) shows each line the way the teacher would write it, under the rubric type's name: the accepted points for Q1, the levels for Q2, and for Q3 the teacher's own paragraph followed by the bands derived from it. The package spec, [`config/eng7-read-01.package.toml`](config/eng7-read-01.package.toml), carries the same lines in the system's vocabulary (`score_method`, `component_of`, `derivation_description`) and is what `aeh package build` publishes.

Grade policy: *total out of 8; 6 or more is a "pass", below 6 is a "fail".*

| Sheet | Student | Story | C_Q1_aspect1 | C_Q1_aspect2 | **C_Q1** (sum) | C_Q2 | C_Q3 | Expected total | Intake (checked) |
|---|---|---|---|---|---|---|---|---|---|
| `E7-001-strong` | Ines Moreau | Names him, gives a reason with evidence (the small boat), clear change | present | present | **2** | Full | Evidenced | **8, pass** | admitted |
| `E7-002-middle` | Jonas Berg | Right idea, no evidence | present | present | **2** | Adequate | Change | **6, pass** | admitted |
| `E7-003-weak` | Keiko Tanaka | Retells, no reason, no change | absent | absent | **0** | Limited | Retell | **2, fail** | admitted |
| `E7-004-mostly-blank` | Luis Ortega | Writes only "Tomas." and leaves Q2 and Q3 empty | present | absent | **1** | None | None | **1, fail** | admitted |

Luis Ortega's sheet (`E7-004`) matters twice. A blank answer is **a real non-answer, scored as one**: never a scanning problem, never a reason to park the paper. And its C_Q1 is a **partial score** (one point from the list, of the two it could earn), the case that shows the evidence sum adding up item by item rather than picking one band for the whole question.

What each method is there to prove in the live run:

* **C_Q1 (points up to a maximum).** The run grades C_Q1_aspect1 and C_Q1_aspect2, never C_Q1 itself (the run's work list says *"1 composite criterion withheld from enumeration: ['C_Q1']"*), and C_Q1's mark is exactly its two aspects' sum. If either item is still unscored, C1 has no mark yet; it is never filled in as a partial sum.
* **C_Q2 (levels).** The classic case, the same as the physics written lines.
* **C_Q3 (teacher's own words).** Grades exactly as a bands line would. The teacher's paragraph is stored with the package as a record of where the bands came from, and no model ever reads it.

## 3b. Test 3: Grade 8 Science, "Plants and Water" (`SCI8-PLANTS-01`): three evidence rubrics and separate skills

Time 25 minutes, 13 marks. This test shows the three evidence rubric types side by side, and separate skills ([the rubric tutorial](../tutorials/rubric-design-tutorial.md), sections 2.1, 2.3 and 2.4), on handwritten-looking sheets.

Together the four sample tests mark an open question with **every rubric type**:

| Rubric type | Where to see it |
|---|---|
| Simple evidence | Science Q5 |
| Evidence checklist | Science Q4 |
| Points up to a maximum | Science Q2, English Q1 |
| Levels | English Q2, physics Q4 and Q5b |
| Separate skills | Science Q3, history Q1 |
| Teacher's own words | English Q3 |

| Question | What is asked | Rubric type | Lines in the package |
|---|---|---|---|
| **Q1** (MCQ, 1) | Which part of a plant takes in most of its water? | **Answer key**: B (the roots) | `C_Q1_key` |
| **Q2** (3) | Give three ways a cactus is adapted to save or store water. | **Points up to a maximum**: 1 mark for each different adaptation, up to 3, from a list of six | `C_Q2` (the sum) of three cumulative items: at least one, at least two different, at least three different adaptations |
| **Q3** (6) | Plan a fair test: does the amount of light change how tall a bean plant grows? | **Separate skills**, added up: *Variables* 0–3 and *Fair test* 0–3 | `C_Q3_1` *Variables* and `C_Q3_2` *Fair test*: two four-band lines, each named in its `construct_tag`; results show them as "Q3 — Variables" and "Q3 — Fair test" |
| **Q4** (2) | A plant left in a dark cupboard dies. Explain why. | **Evidence checklist**: no photosynthesis (1), so no food (1) | `C_Q4` (the sum) of two items |
| **Q5** (1) | Which gas does a plant take in from the air to make its food? | **Simple evidence**: names carbon dioxide (1) | `C_Q5` (the sum) of one item |

Grade policy: *total out of 13; 8 or more is a "pass", below 8 is a "fail".*

| Sheet | Student | Story | Q1 | Q2 | Q3 (Variables + Fair test) | Q4 | Q5 | Expected total | Intake (checked) |
|---|---|---|---|---|---|---|---|---|
| `S8-001-strong` | Noa Peretz | Three different adaptations, a full plan | B ✓ | 3 | 3 + 3 | 2 | 1 | **13, pass** | admitted |
| `S8-002-middle` | Ravi Menon | Two adaptations; names what changes and what is measured, keeps one thing the same; writes "oxygen" for Q5 | B ✓ | 2 | 2 + 1 | 0 | 0 | **6, fail** | admitted |
| `S8-003-long-list` | Lena Brandt | Lists six things for Q2: spines, spikes and prickles are one point, "it is green" is wrong, so the cap and the different-points rule both matter | B ✓ | 3 | 2 + 0 | 1 | 1 | **8, pass** | admitted |
| `S8-004-weak` | Jonah Ellis | Wrong letter; "spikes so animals don't eat it" (protection, not water); no variable; Q4 empty | **A ✗** | 0 | 0 + 0 | 0 | 0 | **0, fail** | admitted |

What the test is there to prove in a live run:

* **The cap.** Lena Brandt lists six things but earns 3, never more, and her three words for spines count once.
* **Two papers may be parked.** The offline check, whose stand-in page reader keeps each printed question together with its answer, admits all four. The real page reader can return them apart, and then Lena Brandt's and Jonah Ellis's very short answers share too few words with the questions: both were parked as possibly the wrong test on 2026-12-19. Check the paper and release it ([05](05-console-teacher-walk.md)).
* **Simple evidence is all or nothing.** Q5 asks for one fact. Noa Peretz and Lena Brandt name it and get the mark; Ravi Menon names the gas a plant gives out and gets none.
* **Separate skills on one answer.** Q3's two lines are graded separately, so a plan that names the variables but keeps nothing the same (Lena Brandt: 2 + 0) is told so, rather than averaged into one level.
* **Handwriting, simulated.** The sheets carry no text layer under the student's writing, so the page reader has to read the ink. See the honest limit in section 1.

## 3c. Test 4: Grade 8 History, "The American Civil War" (`HIS8-CIVIL-WAR-01`): a three-page essay

One question, 24 marks: an essay of about three pages on what caused the war, how different groups saw it, and how it changed the United States. Every answer sheet is three pages of simulated handwriting on ruled lines. The text of the four essays is in [`sample-materials/essays/`](sample-materials/essays/).

The one answer is marked on three **separate skills**, added up:

| Line | Name | Points | Levels, lowest first |
|---|---|---|---|
| `C_Q1_1` | Historical facts and perspectives | 0 / 4 / 8 / 12 | no correct fact … the causes, several groups' views and the results, all correct |
| `C_Q1_2` | Essay structure | 0 / 2 / 4 / 6 | no order … introduction, several body paragraphs, each with its own point, and a conclusion |
| `C_Q1_3` | Language | 0 / 2 / 4 / 6 | cannot be followed … clear, varied and almost free of errors |

The exact wording is in `03-rubric.pdf`. Grade policy: *total out of 24; 14 or more is a "pass", below 14 is a "fail".*

| Sheet | Student | Facts | Structure | Language | Expected total | Intake (checked) |
|---|---|---|---|---|---|---|
| `H8-001-strong` | Maya Lindqvist | 12 | 6 | 6 | **24, pass** | admitted |
| `H8-002-facts-without-structure` | Owen Castellano | 12 | 2 | 4 | **18, pass** | admitted |
| `H8-003-well-written-wrong-facts` | Priya Raman | 4 | 6 | 6 | **16, pass** | admitted |
| `H8-004-weak` | Caleb Whitfield | 4 | 2 | 2 | **8, fail** | admitted |

What the test is there to prove in a live run:

* **Separate marks for separate qualities.** Owen Castellano's and Priya Raman's essays are opposites. A grader that gives one overall impression gets both wrong.
* **Long handwritten papers.** Three pages per student have to be read, kept in order, and graded as one answer.
* **The right-test check on an essay.** A three-page answer uses far more words than its question, so the check compares long answers by the printed test code instead of by shared words.

## Rubric clarity examples: keep separate

The three made-up papers are already filled in. They contain answers but **no teacher marks**. You do not need to copy, print, or scan anything.

| Use this file | Where it goes |
|---|---|
| [The Lighthouse Keeper test paper](sample-materials/pdf/ENG7-READ-01/01-test-paper.pdf) | **Test paper**, the first time you use **Mark examples** for this test |
| [Practice Example One](sample-materials/pdf/ENG7-READ-01/rubric-clarity-examples/upload/practice-example-one.pdf), [Practice Example Two](sample-materials/pdf/ENG7-READ-01/rubric-clarity-examples/upload/practice-example-two.pdf), [Practice Example Three](sample-materials/pdf/ENG7-READ-01/rubric-clarity-examples/upload/practice-example-three.pdf) | **Answer sheets** in **Mark examples** |
| [Simulated teacher marks — do not upload](sample-materials/pdf/ENG7-READ-01/rubric-clarity-examples/teacher-marked-reference-do-not-upload.pdf) | Open beside the console. Page 1 gives the four levels for each paper; the following pages explain the marks. |

If you are playing the teacher in the rehearsal, use the marks in the reference file. If you want to try marking the examples yourself, choose your levels before opening the reference.

Use these papers only in **Mark examples**, not in **Load papers** or the blind sample. They help you check the wording of the marking guide. The [teacher walkthrough](05-console-teacher-walk.md#rubric-clarity-rehearsal-optional) tells you what to click.

## Paired grades for the offline rehearsal

[`agreement-pairs.csv`](sample-materials/agreement-pairs.csv) contains 32 fictional answers,
each with a stable answer identifier, a simulated teacher band and a scripted machine band. The question is:
**Why does a book resting on a table not accelerate?** For this rehearsal's one holistic line
(`C-11`), the ordered rubric is:

| Band | What the answer does |
|---|---|
| B1 | Does not identify a relevant force on the book. |
| B2 | Identifies at least one relevant force but does not correctly explain the balance. |
| B3 | Explains how upward support and downward weight balance, leaving no net force or acceleration. |
| B4 | Explains that balance and predicts that the book will accelerate downward if the support is removed. |

The scripted machine column deliberately over- and under-marks some answers. None of the
responses tries the B4 extension. These are grades to feed the **agreement workflow**, not model
recordings or teacher evidence. The text is for inspection in the CSV; the script seeds only
machine bands, then drafts the teacher bands on the matching test-store cells. A skipped class
contributes zero, and the other two contribute 12 and 20 pairs at full size. See the
[rehearsal commands and expected figures](README.md#rehearse-and-check-rubric-agreement).

## 4. The class list

The identity check (V3) matches the **full name** written after `Student:` to the roster, so the roster must hold exactly these names before intake. Both lists ship as small CSVs with a `full_name,student_ref` header, ready for `aeh cohort create --roster`:

```
full_name,student_ref
Aisha Bello,S9-001
…
```

* `PS9-FORCES-01` cohort: Aisha Bello … Farah Nasser (refs `S9-001` … `S9-006`), in [`config/ps9-roster.txt`](config/ps9-roster.txt)
* `ENG7-READ-01` cohort: Ines Moreau … Luis Ortega (refs `E7-001` … `E7-004`), in [`config/eng7-roster.txt`](config/eng7-roster.txt)
* `SCI8-PLANTS-01` cohort: Noa Peretz, Ravi Menon, Lena Brandt, Jonah Ellis (refs `S8-001` … `S8-004`), in [`config/sci8-roster.txt`](config/sci8-roster.txt)
* `HIS8-CIVIL-WAR-01` cohort: Maya Lindqvist, Owen Castellano, Priya Raman, Caleb Whitfield (refs `H8-001` … `H8-004`), in [`config/his8-roster.txt`](config/his8-roster.txt)

The `student_ref` is the internal handle the tools and traces use; the screens, reports and these guides show the name. Cohort identifiers used by the check script are `coh-ps9-forces-01` and `coh-eng7-read-01`; the deployment tutorial's walkthrough uses `ps9-class` and `eng7-class`. Mark both `synthetic`. Note that Farah Nasser is on the roster even though their page carries no name; that is the point.

## 4a. The package specs

Each test has a package spec in [`config/`](config/), built and published with `aeh package build --spec`:

| Spec | Lines | Scoring methods it exercises |
|---|---|---|
| [`ps9-forces-01.package.toml`](config/ps9-forces-01.package.toml) | 4 multiple-choice keys, 2 four-band lines | key lookup, `bands` |
| [`eng7-read-01.package.toml`](config/eng7-read-01.package.toml) | Points up to a maximum (2 cumulative items), levels (one four-band line), teacher's own words | `evidence_sum`, `bands`, `general` |
| [`sci8-plants-01.package.toml`](config/sci8-plants-01.package.toml) | Answer key, points up to a maximum (3 cumulative items), separate skills (two four-band lines), evidence checklist (2 items), simple evidence (1 item) | key lookup, `evidence_sum`, `bands` with `construct_tag` |
| [`his8-civil-war-01.package.toml`](config/his8-civil-war-01.package.toml) | Separate skills: 1 essay question, three four-band lines | `bands` with `construct_tag` |
| [`eng7-read-01.aehpkg`](config/eng7-read-01.aehpkg), [`ps9-forces-01.aehpkg`](config/ps9-forces-01.aehpkg), [`sci8-plants-01.aehpkg`](config/sci8-plants-01.aehpkg), [`his8-civil-war-01.aehpkg`](config/his8-civil-war-01.aehpkg) | The same packages as console-importable `.aehpkg` backups (Route B in [05](05-console-teacher-walk.md)) | Console **Set up a test package → Import a test** |
| [`eng7-read-01.package.toml`](config/eng7-read-01.package.toml), [`ps9-forces-01.package.toml`](config/ps9-forces-01.package.toml) | The same two packages as the exchangeable `.package.toml` test file (the questions and rubrics, no student work) | Console **Set up a test package → Import a test** |

**The physics and English tests together grade every kind of rubric line the system supports.** Science and history add handwriting, simple evidence, the evidence checklist, and separate skills. The comments in each file say what every field means.

## 5. The rules these sheets follow (and yours must too)

Each rule is there because a check in the code depends on it:

1. **Two header lines, each on its own line, at the top:** `Assessment: <the test's ID>` and `Student: <the student's full name>`. The page-reading prompt tells the model to copy exactly these lines first. The first must equal the package's ID (case and extra spaces ignored); the second must match a roster `full_name` (case, accents, spacing and name order are forgiven). A `Student ID: <ref>` line may follow; it is optional, and it can only choose between two students whose names match equally — it never resolves a paper on its own.
2. **One test ID, used everywhere.** `PS9-FORCES-01` is the printed test name, the package ID and the cohort's test. Change one and the right-test check reads a mismatch.
3. **The package's ID is the test ID.** In the check script the package is created under that exact name.
4. **Reprint each question above its answer space.** The right-test check compares the answer's words with the question's words (floor 0.10). With the question reprinted and transcribed, the admitted sheets scored 0.24 to 0.93. With only the handwriting transcribed, six of the seven good sheets scored 0.00 to 0.04 and were parked (`verify_sample_materials.py --answers-only` reproduces it). See the risk in [02](02-live-readiness-and-blockers.md).
5. **Tick boxes for multiple choice, one per option, one tick per question.** Two ticks make the mark unreadable and the paper is parked, by design.
6. **Paper intake accepts PDF only**, starting with the `%PDF-` marker; this applies to the scanned test and answer sheets sent through `aeh ingest` (checked). It does not constrain package authoring: the browser console's package-authoring screen accepts PDF files, Word documents (`.docx`) and plain-text files (`.txt`).
7. **Do not put instructions after `Student:` or `Student ID:`.** Whatever follows either label on its line is read as the value.

## 6. Rebuilding and checking the files

Both scripts use only the Python standard library to build, and the system's own code to check. Run from the project folder.

**Rebuild the PDFs** (identical bytes every time):

```bash
python docs/live-tests/sample-materials/build_sample_materials.py
```

**Check the sheets and the packages against the real system code** (no network, no model, no key, no cost; writes into a temporary private folder under your home directory and deletes it). It builds both packages from the two spec files and both classes from the two roster files, exactly as the live run will, reads every sheet through the intake rules, and then creates (but never starts) a `dev-ci` run from `config/live-test.dev-ci.toml` over each class to list what would be graded:

```bash
python docs/live-tests/sample-materials/verify_sample_materials.py
```

Real output, trimmed:

```
== PS9-FORCES-01: 6 answer sheets
  S9-001-strong                      status=ok           v0=pass v1=pass v2=pass v3=pass v4=match
  S9-002-middle                      status=ok           v0=pass v1=pass v2=pass v3=pass v4=match
  S9-003-weak                        status=ok           v0=pass v1=pass v2=pass v3=pass v4=match
  S9-004-doubled-mark-and-blank      status=incomplete   v0=pass v1=pass v2=fail v3=pass v4=match
  S9-005-wrong-test                  status=unmatched_assessment v0=pass v1=pass v2=fail v3=pass v4=mismatch
  S9-006-no-name                     status=incomplete   v0=pass v1=pass v2=pass v3=unmatched v4=match
  rubric methods:  C1=key, C2=key, C3=key, C4=bands, C5=key, C6=bands
  dev-ci run work: C1(deterministic), C2(deterministic), C3(deterministic), C4(extract+score), C5(deterministic), C6(extract+score)
  composites:      none declared
== ENG7-READ-01: 4 answer sheets
  E7-001-strong … E7-004-mostly-blank   status=ok  (all four)
  rubric methods:  C_Q1=evidence_sum, C_Q1_aspect1=aspect of C_Q1, C_Q1_aspect2=aspect of C_Q1, C_Q2=bands, C_Q3=general
  dev-ci run work: C_Q1_aspect1(extract+score), C_Q1_aspect2(extract+score), C_Q2(extract+score), C_Q3(extract+score)
  composites:      1 composite criterion(a) withheld from enumeration (FR-JUDGE-38): ['C1']

OK: every sample sheet behaved at intake as the live-test guide says it will.
OK: the two packages carry every rubric method (key, bands, evidence_sum, general), and a run grades every line but the evidence-sum composite, which is its aspects' sum.
```

Add `-v` to also print the right-test signals for each sheet.

**Check the intended-bands table** (the source of the blind sample's "teacher" marks in `tools/live_validity_check.py`) against the sheets' reference points:

```bash
python docs/live-tests/sample-materials/intended_bands.py
```

It ends `every sheet's intended bands earn its reference points`, or exits 1 naming the sheet whose bands no longer add up.

**What that check proves, and does not.** It proves the *files* fit the *rules*: the PDFs are sound and readable, the headers parse, the identity and right-test logic do what the table says, the three awkward sheets are parked for the right reasons, both package specs build and publish, and a run over them would grade every rubric line of every method (the multiple-choice keys by lookup, `deterministic`; every judged line by extraction and a judge, `extract+score`; the checklist C1 through its two items only). It does **not** prove a live model reads these pages correctly or picks the right band: a scripted stand-in plays the page reader and returns the text an ideal reader would, and the run is never started. Reading the pages and grading them is what the live test is for.

## 7. What the live test should show for these sheets

If the live run works, the **deterministic** parts are exact and you can check them to the mark:

* **Multiple-choice lines (C1, C2, C3, C5)** are marked by key lookup: no model decides them. Aisha Bello (S9-001) and Farah Nasser (S9-006) get 4 of 4; Daniel Kim (S9-002) gets 3 (missed Q3); Mateo Rossi (S9-003) gets 1 (only Q3 right); Dalia Haddad (S9-004) gets 3 so far (Q1 awaits the operator).
* **The three parked sheets** are parked, for the reasons in the table, with no grade invented.

The **judged** parts (the written lines C4, C6 on the physics test; the checklist items C_Q1_aspect1, C_Q1_aspect2 and the lines C_Q2, C_Q3 on the English test) are what the system is being tested on. Compare them to the reference marks. The teacher guide's own warning applies: the middle bands are the hard ones, so treat a miss of one band as normal and a miss of two or more as a finding. The full scoring plan is in [04](04-test-day-plan.md).

That one-band check is a reference-mark comparison for the readiness decision, not a chance-corrected statistic. The statistical evaluation — Cohen's kappa, quadratic weighted kappa, ordinal Krippendorff's alpha, the 30-answer minimum and what to record — is in [04's statistical evaluation section](04-test-day-plan.md#statistical-evaluation-what-the-figures-mean).

One part of the English test is **deterministic once its items are judged**, and can be checked to the mark: **C_Q1 must equal C_Q1_aspect1 + C_Q1_aspect2** for every student, whatever the judges decided about each item. `aeh results show` prints only each student's total and grade, so the line-by-line view comes from a read-only helper, which also does this check and exits 1 if a sum is wrong:

```bash
python docs/live-tests/sample-materials/show_criterion_marks.py --data-dir <folder> --cohort eng7-class --run <run id>
```

```
Luis Ortega  (sub-…)   total 1   grade not yet   state provisional
    C_Q1              1 / 2    evidence sum of C_Q1_aspect1 + C_Q1_aspect2
      C_Q1_aspect1    1        present (final)
      C_Q1_aspect2    0        absent (final)
    C2                0 / 3    none (final)
    C3                0 / 3    none (final)
```

(The shape of the output, with the expected marks for Luis Ortega (E7-004); checked against a graded run with a composite built by the repository's test fixtures, not yet against a live run.) A C1 that differs from the sum, or a C1 sent to a judge on its own, is a defect, not a judgment call.
