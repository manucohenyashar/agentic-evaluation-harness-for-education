# Prompt documents

Every model-facing instruction the harness sends is read from this folder. A fenced
`text` block under a `##` heading is the instruction; editing that block changes the next
call with no code change. The code parses each block verbatim and never `str.format`s it,
except where the table below says a placeholder is filled.


## How a document is found

1. `HARNESS_PROMPT_DOCS_DIR`, when set — it must hold the document; there is no fallback.
2. The checkout's `docs/prompts` beside `src/`.
3. `docs/prompts` under a working directory that is a checkout.
4. The copy packaged in the install (`aeh/prompts`).

The grading and OCR documents keep their own loader knob, `HARNESS_GRADING_PROMPTS_DIR`;
the OCR loader reads the packaged copy from `aeh/ocr_prompts`. Both are offline reads.

## Where each document is used

| Document | Sections | Read by | Call path |
|---|---|---|---|
| `author-prompts.md` | Inventory, Rubric, Rubric repair — odd bands, Rubric repair — band order, Grades, Step repair | `aeh.author.prompts`, `aeh.author.inventory`, `aeh.author.rubric`, `aeh.author.grades` (`load_prompt`) | The authoring workflow's reasoning steps (`aeh.author.service`), one `instruction` field per step; `Step repair` fills `{complaint}` on a re-ask |
| `setup-prompts.md` | Inventory, Readback, Classify, Dependencies, Derivation | `aeh.setup.prompts` (`load_prompt`) | The setup steps (`aeh.setup.*`), one `instruction` field per step |
| `extract-prompts.md` | System prompt, Layout instructions | `aeh.extract.prompt` (`load_prompt`) | Evidence extraction (`aeh.extract.worker` → `prompt_fields`); the layout block is appended only for laid-out page text and carries its leading separating space |
| `synth-prompts.md` | L1 directive, L2 directive | `aeh.synth.prompts` (`load_prompt`) | Feedback synthesis (`aeh.synth.worker` → `prompt_for`), per-question (L1) and whole-test (L2) |
| `help-prompts.md` | System prompt, Question block, Screen context block | `aeh.help.prompts` (`load_prompt`) | The manuals assistant (`aeh.help.assistant` → `build_prompt`); `{question}` and `{context}` are filled at call time |
| `ingest-prompts.md` | Second description, Assessment match | `aeh.ingest.descriptions`, `aeh.ingest.assessment_match` (`load_prompt`) | The second factual graphic description (`aeh.ingest.documents`) and the V4 assessment-match escalation (`aeh.ingest.assessment_match`) |
| `calib-prompts.md` | Off-panel construction | `aeh.calib.gates` (`load_prompt`) | The back-translation gate's off-panel construction task |
| `conformance-prompts.md` | Probe | `aeh.conform.local_check` (`load_prompt`) | The one probe sent to each served model name before the local conformance smoke |
| `llm-judge-prompt.md` | System prompt, Per-criterion message template, Checks that belong in code | `aeh.judge.grading_prompts` (`load_grading_prompts`) | The live `judge-prompt/7` panel judge payload (`aeh.judge.docs_prompts.judge_payload`) |
| `escalation-judge-prompt.md` | System prompt, Per-criterion message template | `aeh.judge.grading_prompts` | The live `judge-prompt/7` escalation judge payload |
| `jev-prompt.md` | Preamble, State template, Question template | `aeh.judge.grading_prompts` | The live `judge-prompt/7` decision request (`aeh.judge.docs_prompts.decision_request_v7`) |
| `ocr-grading-prompt.md` | System prompt | `aeh.ocr_prompts.load_ingest_prompt` | Examination/submission page transcription (`aeh.ingest.ingestor`, `revision`, `documents`) |
| `ocr-authoring-prompt.md` | System prompt | `aeh.ocr_prompts.load_authoring_prompt` | Teacher-document scan transcription (`aeh.author.extraction`) |
| `rubric-generation-prompt.md` | System prompt | `aeh.author.rubric_generation` | The optional authoring path that generates a rubric from a blank test paper and perfect answer sheet (`aeh.author.service`) |

## Editing notes

- The prompt bytes are part of the provider request identity: changing a block changes the
  request key and invalidates recordings keyed to the old text. That is deliberate — a
  changed prompt misses loudly instead of replaying.
- JSON examples inside an instruction carry braces literally; they are read, not formatted.
  Only the documented placeholders are filled: `{complaint}` (authoring repair),
  `{letter}` (Jev citation question), `{question}` and `{context}` (help assistant).
- `extract-prompts.md`'s Layout instructions block starts with the space that joins it to
  the system prompt; keep that space inside the fence.
- `help-prompts.md`'s Screen context block is followed by one blank line in the assembled
  prompt.
- The shipped OCR identities are `ingest-transcribe-v6` (examination pages) and
  `aeh-author/transcribe/2` (teacher documents). The 2026-12-14 revision added handwriting,
  table, layout and continuation rules after comparison on the synthetic corpus in
  `tests/fixtures/ocr_prompt_eval/`; a later edit gets a digest-derived identity.
- The rubric-generation instruction is pinned as `aeh-author/rubric-generation/4` (2026-12: seven rubric types, each with its own name; simple evidence, evidence checklist and points up to a maximum are separate types); the authoring rubric step as `aeh-author/rubric/10` (2026-12: a mixed question's written part takes the question's points less the choice's stated share; "a correct answer says ..." is a model answer, never a grading description); the inventory step as `aeh-author/inventory/5` (2026-12: a model answer is never the mark scheme, but a stated "a correct answer contains ..." is one; mixed questions and their stated `key_points` split; marks are read from the mark scheme as well as the paper). Bump
  that constant when the block changes; the generated rubric is an input to the authoring
  prompts, so a stale replay would be a stale marking guide.
