# Optical character recognition prompt evaluation corpus

These 13 synthetic pages are a controlled comparison set for the exam and teacher-document readers. All pages are raster images embedded in one-page Portable Document Format (PDF) files with no hidden text layer. The backing images are also available as Portable Network Graphics (PNG) files. The handwriting is simulated with two lettering styles and drawn pen marks; there are no scans of human handwriting or real student records. Do not use this set to claim that the readers handle real handwriting reliably.

| Reader | Tuning pages | Holdout pages | Things to check |
| --- | --- | --- | --- |
| Exam | `exam-01`–`exam-04` | `exam-05`–`exam-07` | Printed and separately written work, question and subpart ownership, unresolved tokens, misspellings and incorrect sums, layout order, notes connected by arrows, caret insertions, ambiguous and changed multiple-choice marks, explicit blanks, crossed-out work, ruled and unruled tables, and a rotated diagram page |
| Teacher documents | `teacher-01`–`teacher-03` | `teacher-04`–`teacher-06` | Clean test descriptions, exact point values and option labels, an annotated answer key, a merged rubric cell, genuine empty cells, two-column reading order, and a handwritten-style rubric |

`pages.json` contains the drawing instructions and the independently stated expectations. Only page pixels and the exam's declared question inventory belong in a model request; **never send the labels or drawing instructions**. Use the `tune` pages for choosing and refining prompts. Set the finalists before scoring `holdout`. In the merged-cell test, the expected table repeats the shared label in both rows; a separate unmerged blank must stay blank. In the exam selection test the tick between the options is intentionally ambiguous; a crossed-out option beside another marked option should not silently become a resolved selection.

## Generate the pages locally

From the repository root, with the development environment installed:

```powershell
.venv\Scripts\python.exe -I tools\ocr_eval_pages.py build/ocr-prompt-eval/corpus-v1
```

Use a new or empty output directory. The default fonts are Windows Arial, Segoe Print and Comic Sans. On another system, supply `--font-dir`, `--regular`, `--pen` and `--pencil`; a different font produces a different set of images. Generated files go under the ignored `build/` directory. The manifest pins the page bytes, label bytes, source resolution, Pillow version and font hashes. Freeze that directory for a comparison. Production page readers can rasterize those PDFs at a different resolution; within each reader, use the same transmitted image bytes across all prompt variants and repeats.

## Run the comparison

`tools/ocr_prompt_eval.py` builds the same requests production sends, compares the current prompts with the downloaded variations, and scores replies against these labels. It never prints the credential and never sends these labels to a model.

```powershell
# No network: build every request, prove the candidates differ only in the instruction and version
.venv\Scripts\python.exe tools\ocr_prompt_eval.py --variants <variation-directory> dry-run

# No network: prove the scorer on generated perfect and deliberately broken replies
.venv\Scripts\python.exe tools\ocr_prompt_eval.py --variants <variation-directory> selftest

# Live calls: tuning pages, three repeats, resumable journal
.venv\Scripts\python.exe tools\ocr_prompt_eval.py --variants <variation-directory> run --split tune

# Offline: score the journal
.venv\Scripts\python.exe tools\ocr_prompt_eval.py --variants <variation-directory> score
```

The journal, raw replies, scores and refined candidate files stay under the ignored `build/ocr-prompt-eval/` directory. The run is sequential and stops at its call cap. A failure is recorded as a row, not retried by the tool.

The scorer counts critical errors separately from warnings. Critical means wrong-question evidence, invented, changed or omitted grade-bearing content, a resolved mark where the page is unresolved or blank, a filled blank table cell, a lost retraction, a missing table, or malformed output. Warnings cover printed-text leakage, reading order, heading form and missing annotative markers.

## Comparison results (2026-12-14)

Model: `openrouter/openai/gpt-6-luna@2026-06-01`, temperature 0, 200 dots per inch, three repeats per page. The comparison used 177 fresh page-transcription requests and cost about 0.08 United States dollars. Raw replies and the journal stay in the ignored `build/ocr-prompt-eval/` directory.

Critical-error counts (each count is one violating page-repeat; lower is better):

| Reader | Split | Baseline | Structure | By question | Full rules | Refined finalist |
| --- | --- | --- | --- | --- | --- | --- |
| Exam | Tuning | 4 | — | 4 | 3 | 3 (`exam-refine-3`) |
| Exam | Holdout | 24 | — | — | — | 10 (`exam-refine-3`, six runs on `exam-06`/`exam-07`) |
| Teacher | Tuning | 6 | 3 | — | 0 | 0 (`teacher-doc-2`) |
| Teacher | Holdout | 6 | — | — | 0 | 0 (`teacher-doc-2`) |

The exam finalist is the full-rules variant plus three targeted rules: an unresolved mark is a complete region with a body and `state=present`; a mark in the gap between options is ambiguous and a cross is not a cancellation; caret text goes between the words, unanswered top-of-page writing is kept untagged, and every part of one answer carries its `question_id`. The teacher finalist is the full-rules variant unchanged: it kept headings, point values, merged rubric cells, handwritten answer-key marks and crossed-out corrections, and it produced a Markdown table for the handwritten rubric where the baseline lost the table entirely.

Known residuals, not hidden by the aggregate:

- `exam-04` Q2 has a complete tick in the blank space after `A. up`. The reader resolves A in every run. A person may read the same page as A or as ambiguous; the case is reported rather than counted as a clean pass.
- `exam-06` is rotated. The reader recognizes the upside-down text and table, but reads the rotated `W` label on the free-body diagram as `M` in all three runs. The unruled table also misreads the empty `Paper` cell in one of three runs.
- `exam-07` keeps the continuation line and the caret insertion, but in two of three runs it leaves `17 + 8 =` in an untagged region and tags only the unresolved token, so the question-scoped projection loses the equation.
- The third exam revision was chosen after the holdout failures were visible. That is targeted improvement, not a fully untouched holdout. Treat the holdout counts for `exam-refine-3` as validation-after-change, not as an unbiased estimate.

The fast fixture tier still proves deterministic regressions; it does not prove these accuracy figures. This corpus does not test child handwriting, attribution across unnumbered continuation pages, student identity inference, confidence calibration, or a model other than the one above. Generating the pages does not validate a prompt.
