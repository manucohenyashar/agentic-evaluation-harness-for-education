# fixtures/F-AUTHOR/recordings -- captured, not generated

The model replies a complete authoring run asks for, in the single-tree shape the other
recording corpora use (`F-DEV-PIPE/recordings/`): one JSON document per `request_key`, named
`sha256-<hex>.json`, schema `aeh.prov/fixture/1`, written by `RecordedFixtureProvider`'s
`record()` half during a real run with `HARNESS_FIXTURE_DIR` pointing at this directory.
Coverage.json indexes the same keys in the `sha256:...` form; the files are written with a
dash (`sha256-<hex>.json`) because a colon is not legal in a filename on Windows.

The keys are sha256 over the assembled request, **including the prompt templates -- so they
do not exist until M-AUTHOR's prompts exist**. A recording captured before its prompt is a
key that no request will ever ask for. They are captured by the implementing stories
(#690 onward), once, from a live run.

Alongside the recordings sits `coverage.json`, written by the same capture pass:

    {"fallback_exercises": ["sha256:...", ...], "placeholder_exercises": ["sha256:...", ...]}

It names the recordings that exercise the two paths the double-honesty rule (test-plan §4.2)
demands: a **failing head-of-chain reply** (the fallback path must not need a live flake to
be exercised) and the **placeholder path** (an unresolved item). TC-AUTHOR-28's honesty
census refuses a corpus whose recordings replay successes only.

## The console-redesign capture pass (AF-14, AF-17, AF-21; issue #773)

The intake fixtures' recordings were captured on 2026-10-14 by the committed script
`scripts/capture_authoring_recordings.py`, one invocation per fixture, from a live
`dev-ci` run (the key comes from the operator's `Code/.env-dev`; no `HARNESS_FIXTURE_DIR`
is set — the boundary records every reply the live backend answers and nulls its cost,
CT-PROV-03). The commands, from the repository root:

    python scripts/capture_authoring_recordings.py         --docs fixtures/F-AUTHOR/AF-14/hist7-rome-01-test-and-grading.docx         --out %TEMP%f14-capture      # TC-E2E-08's journey: 6 recording(s)
    python scripts/capture_authoring_recordings.py         --docs fixtures/F-AUTHOR/AF-17/hist6-great-fire-01-prose-test.txt         --out %TEMP%f17-capture      # TC-E2E-09's journey: 5 recording(s)
    python scripts/capture_authoring_recordings.py         --docs fixtures/F-AUTHOR/AF-21/mus8-instruments-01-test.docx                fixtures/F-AUTHOR/AF-21/mus8-instruments-01-marking-memo.txt                fixtures/F-AUTHOR/AF-21/hist7-rome-01-test-and-grading.txt         --out %TEMP%f21-capture      # TC-E2E-11's journey: 9 recording(s)

**The build pin.** These recordings key on `openai/gpt-6-luna@2026-06-01`
(`tests.support.console_journeys.JOURNEY_AUTHORING_BUILD`), minus the `openrouter/`
transport prefix the dev-ci chain carries inside its build ids. TC-AUTHOR-38's capture guard
(`tests/support/impl.py`'s `_INTAKE_CAPTURE_PROBE`) fires if they are ever captured through
the corpus chain instead, so they stay on the journey configuration.

**A disclosed capture divergence (finding, not a fix).** The captured chain for AF-21
leaves grade-boundary placeholders its `expected.toml` contract does not declare
(`placeholders = []`): the capture model read AF-21's merged grade tables as boundaries
not numerically stated, and the extraction never invents one (FR-AUTHOR-08). AF-14's and
AF-17's captures satisfy their contracts exactly (AF-17's "a D is less" left a boundary
open before the 2026-12-17 re-capture). The AF-21 journey fills those boundaries at the
review walk — the teacher action that walk exists for — and discloses the divergence in its
docstring; the corpus's generated `expected.toml` was left untouched
for the corpus owner to decide on.

## The rubric-forms re-capture (2026-12-17)

Adding analytic rubrics (several named criteria on one question) and capped point lists
("1 mark each, max 3") changed the Rubric prompt (`aeh-author/rubric/7`) and the Inventory
prompt (`aeh-author/inventory/2`), and every key hashes its prompt, so the whole tree was
captured again, live, in one pass. The qwen builds are blocked for this account, so the
corpus configuration (`tests/support/author-corpus.dev-ci.toml`) now names
`openrouter/openai/gpt-6-luna@2026-06-01` for the panel and
`openrouter/openai/gpt-6.2-sol@2026-12-07` for the transcriber (a different build, so
TC-AUTHOR-02 and TC-AUTHOR-30 can tell a transcription call from a reasoning call; only
AF-10's scanned pages call it), and so do `tests/support/console_redesign_world.py`'s
recorded-build constants.

* AF-01..AF-13 and AF-24..AF-26: one invocation each through the corpus configuration,
  documents in sorted order (the order TC-REQ-136 hands them in):

      python scripts/capture_authoring_recordings.py           --config tests/support/author-corpus.dev-ci.toml           --docs <the fixture's documents, sorted> --out <scratch> --fixture-dir <scratch>

* AF-14, AF-17 and AF-21: the same command without `--config` (the journey configuration).
* The same pass tightened two Rubric rules the first captures showed luna misreading, both
  settled by the documents themselves: an even scale ("a 4-band scale" with four band lines)
  is quoted as it stands, never merged as if it were odd (AF-01's Q3 had come back
  unresolved); and a sentence that only states the scale is part of the band lines, not the
  teacher's grading prose (it had closed AF-07's model-answer gap). The Inventory step now
  says a model answer is never the mark scheme (AF-24's analytic question had its criteria
  copied in as the answer).

**The fallback arm, captured, not staged.** `coverage.json`'s `fallback_exercises` are
Rubric-step replies of a real failing head: the same capture with
`openrouter/mistralai/ministral-3b-2512@2025-12-01` placed ahead of luna in the panel, over
AF-24's and AF-06's documents. Only the replies the step's own rules refused are listed (for
example criteria whose top bands do not add up to the question's points, or named criteria
with quoted prose beside them), after which luna answered the question; a question the small
model got through on its repair attempt is left out. The authoring report names each
refusal. Those keys carry the small model's build, so no replay asks for them: they are
there for the honesty census, as the qwen-era fallback recordings were.

**The AF-01 second-wording set** (`../recordings-af01-variant/`, TC-AUTHOR-29 and
TC-AUTHOR-C29) is scripted, not captured: question ids R1..R4 and other band names and
counts, so the conformance case can show nothing downstream depends on the wording. After
any re-capture of this tree, re-key it with `python scripts/rekey_af01_variant_recordings.py`
(it replays AF-01's inventory reply from this tree, renames the ids, keeps the set's other
replies, and records each under the key the service asks for).

**The placeholder arm** lists every recording captured for the fixtures whose contracts
declare placeholders (AF-06, AF-07, AF-08, AF-09, AF-11, AF-12), disjoint from the fallback
keys.

## The mixed-split re-capture (2026-12-18)

Choose-and-explain questions now come through authoring as `mixed`, with the mark split the
paper states (`key_points`). That bumped the Inventory prompt to `aeh-author/inventory/5` and
the Rubric prompt to `aeh-author/rubric/10`, so the whole tree, the journeys and the fallback
arm were captured again the same way as above, through the same builds. AF-26 joined the
corpus. The Rubric step was also told that a sentence stating how a mixed question's marks
split is part of the band lines, not the teacher's grading prose: AF-26's first capture had
quoted it as prose. The Inventory step now reads a question's marks from the mark scheme as
well as the paper: told "the marks the paper awards", luna had left every ENG7-READ-01 mark
null, because that paper prints none and its rubric states them. And a sentence saying what a
correct answer contains is that question's model answer (AF-01's Q4 had come back without
one, though Q1..Q3, worded the same way, had theirs). The Rubric step was told the other
half: such a sentence is a model answer, never a grading description, so it is not quoted as
the teacher's prose and gives no bands on its own (AF-06's Q4, which its memo leaves out, had
come back as an invented full-or-nothing scale). "I mark it on two separate criteria and add
them up" joined the scale sentences that are band lines, not prose (AF-24's analytic question
had come back unresolved with it quoted beside its criteria).
