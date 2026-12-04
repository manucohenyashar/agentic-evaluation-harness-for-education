"""The seam between a written-ahead test and an implementation that does not exist yet.

Test-plan §8.2: this repository has no implementation at all, so every test story is written
**ahead** of the code it tests and `/write-tests` should expect a red suite. But there is a
right way and a wrong way to be red. A module-level `from aeh.prov import ...` produces a
*collection* error: pytest reports "1 error", the test never runs, and nothing about the
requirement was asserted. That failure looks identical whether the implementation is missing,
the import path is wrong, or the test file has a syntax error — and it is the kind of thing a
later reader "fixes" by deleting the import.

So the import happens **inside the test body**, through `require()`, and a missing
implementation raises `NotImplementedYet` — an `AssertionError` naming the module and the
issue that will provide it. The test runs, fails for a stated reason, and turns green the
moment the implementation lands, with no edit to the test.

One constant below is the only place the implementation package is named.
"""

from __future__ import annotations

import importlib
import importlib.util
from typing import Any

from tests.support.author_vocabulary import (
    AF01_VARIANT_RECORDINGS as _AUTHOR_VARIANT_RECORDINGS,
    AUTHOR_MODULE as _AUTHOR_MODULE,
    AUTHOR_SURFACE as _AUTHOR_SURFACE,
)
from tests.support.extract_vocabulary import (
    ASSEMBLE as _EXTRACT_ASSEMBLE,
    PROMPT_FIELDS as _EXTRACT_PROMPT_FIELDS,
    TS26_EXTRACT_SYMBOLS,
    TS65_EXTRACT_SYMBOLS,
)

# --- the implementation under test -------------------------------------------------------
# The design and the test plan fix the *test* layout (`tests/unit/...`) and the tooling
# package (`harness.*`, §4.7) but never name the source package. Chosen here, isolated to
# these three constants: issue #18 (S-PROV-01) owns the implementation and may rename it with
# a one-line change.
IMPLEMENTATION_PACKAGE = "aeh"
PROVIDER_MODULE = f"{IMPLEMENTATION_PACKAGE}.prov"
CONF_MODULE = f"{IMPLEMENTATION_PACKAGE}.conf"
STORE_MODULE = f"{IMPLEMENTATION_PACKAGE}.store"
ORCH_MODULE = f"{IMPLEMENTATION_PACKAGE}.orch"
CONSOLE_MODULE = f"{IMPLEMENTATION_PACKAGE}.console"
JUDGE_MODULE = f"{IMPLEMENTATION_PACKAGE}.judge"
PKG_MODULE = f"{IMPLEMENTATION_PACKAGE}.pkg"
CALIB_MODULE = f"{IMPLEMENTATION_PACKAGE}.calib"
GRADE_MODULE = f"{IMPLEMENTATION_PACKAGE}.grade"
STATS_MODULE = f"{IMPLEMENTATION_PACKAGE}.stats"
CONFORM_MODULE = f"{IMPLEMENTATION_PACKAGE}.conform"
REVIEW_MODULE = f"{IMPLEMENTATION_PACKAGE}.review"
AGG_MODULE = f"{IMPLEMENTATION_PACKAGE}.agg"
EXTRACT_MODULE = f"{IMPLEMENTATION_PACKAGE}.extract"
INGEST_MODULE = f"{IMPLEMENTATION_PACKAGE}.ingest"
SETUP_MODULE = f"{IMPLEMENTATION_PACKAGE}.setup"
SYNTH_MODULE = f"{IMPLEMENTATION_PACKAGE}.synth"
INTEG_MODULE = f"{IMPLEMENTATION_PACKAGE}.integ"
#: `M-PIPE`, run composition and process entry (design delta §3.1, ADR-15). The module
#: does not exist yet — #364 builds it and #365 adds `recover` — so every TS-83/TS-84 case
#: probes it by name.
PIPE_MODULE = f"{IMPLEMENTATION_PACKAGE}.pipeline"
#: `M-PIPE`'s spec-to-package module (`pipeline/packages.py`), where #688's build-gate
#: sentinel refusal lands. The module itself exists (#364); only the gate's refusal type is
#: awaited, so the registry keys on a symbol inside it, not on the module.
PIPE_PACKAGES_MODULE = f"{IMPLEMENTATION_PACKAGE}.pipeline.packages"
#: `M-AUTHOR`, package authoring (package-authoring design delta §3.1). The module does not
#: exist yet — #690 builds the headless draft, #691 the chain resolution, #692 the reasoning
#: steps, #696 the review walk — so the TS-166 pairwise cases probe it by name.
AUTHOR_MODULE = f"{IMPLEMENTATION_PACKAGE}.author"

# §4.2: "RecordedFixtureProvider (FR-PROV-10) is a *shipped implementation*, not a test fake."
# The fast tier binds this class by name; the harness self-test asserts the binding.
FIXTURE_PROVIDER_CLASS = "RecordedFixtureProvider"


# --- what the written-ahead tests are waiting on -----------------------------------------
# Every test carrying `@pytest.mark.writtenahead` is excluded from TEST_CMD (see
# scripts/test.sh), which is what lets the Stop-hook gate be green while those tests are
# correctly red. The risk in that scheme is silence: when the blocking issue closes, nothing
# says so, and a P0 case can sit outside the gate indefinitely.
#
# This registry closes it. `tests/unit/harness/test_harness.py` asserts every blocker is
# still unresolved, so the moment one lands the gate fails and names the tests to unmark.
# Three kinds of target, because a blocker is not always a whole module:
#   "module"  importable module path            -- the module does not exist yet
#   "path"    repo-relative file or directory   -- a data artifact does not exist yet
#   "symbol"  "module:dotted.attr"              -- the module exists; this name in it does not
#   "symbols" "mod:a,mod:b" (comma-separated)   -- a test with more than one blocker; resolved
#                                                  only when every one of them is
#
# `symbol` is what a module split across several stories needs. `aeh.conf` landed with #4, so
# `find_spec` has said "resolved" since then — but `RunConfig.profile_summary` arrives with #5
# and `rehydrate_run_config` with #6, and until they do their cases are correctly red.

# --- TS-165 (#689), the CS-AUTHOR clause suite: the probe limbs ------------------------------
# Built from `tests/support/author_vocabulary.py` — the TS26 construction, so the probes
# cannot name a symbol the tests stopped using. `AuthoringInputError` is added: it is not in
# the §3.1 dataclass surface but every clause file resolves it (FR-AUTHOR-13 names it).
_AUTHOR_CLAUSE_NAMES = (*_AUTHOR_SURFACE, "AuthoringInputError")
#: The corpus limbs the rung-1 guards `require_path` (issue #686's), unioned over the files.
_AUTHOR_CORPUS_LIMBS = (
    "AF-01", "AF-06", "AF-07", "AF-09", "AF-10", "AF-11", "AF-13",
    "recordings", _AUTHOR_VARIANT_RECORDINGS.name,
)
_AUTHOR_RUNG1_PROBE = (
    "python -c \"import importlib, pathlib;"
    f"m = importlib.import_module('{_AUTHOR_MODULE}');"
    f"ok = all(hasattr(m, n) for n in {_AUTHOR_CLAUSE_NAMES!r});"
    "root = pathlib.Path('fixtures') / 'F-AUTHOR';"
    f"ok = ok and all((root / d).is_dir() for d in {_AUTHOR_CORPUS_LIMBS!r});"
    "raise SystemExit(0 if ok else 1)\""
)
# `_AUTHOR_CLI_PROBE` — the #689 rung-3 command probe (clause file + registration) — was
# removed with its entry at the #695 landing; the registry's `command` probes are dropped
# once the behaviour they probe is the shipped state.

# --- TS-155 (#707), the draft front door: TC-AUTHOR-01/02/03/16/19/30 — the probe limbs ------
# Built from the same `author_vocabulary` constants as the #689/#713 probes above (the TS26
# construction): `_AUTHOR_CLAUSE_NAMES` is exactly the surface the files' `require()` gates
# resolve (`AUTHOR_SURFACE` + `AuthoringInputError`), so the registry cannot name a symbol
# the tests stopped using. The corpus limbs are each entry's own (AF-01/AF-10/AF-12 plus the
# recordings where a case replays them) rather than `_AUTHOR_CORPUS_LIMBS`'s union — a
# narrower limb set keeps one file's blocker from depending on a fixture only another file's
# case reads (the `_AUTHOR_23_CORPUS_LIMBS` precedent).
_AUTHOR_DRAFT_RECORDED_FILES = (
    "tests/unit/author/test_tc_author_01_headless_draft.py",
    "tests/unit/author/test_tc_author_02_transcriber_ride.py",
)
_AUTHOR_DRAFT_SCRIPTED_FILES = (
    "tests/unit/author/test_tc_author_03_transcribe_off_refusal.py",
    "tests/unit/author/test_tc_author_19_knob_contract.py",
    "tests/unit/author/test_tc_author_30_resilience_sweep.py",
)
_AUTHOR_DRAFT_RECORDED_LIMBS = ("AF-01", "AF-10", "AF-12", "recordings")
_AUTHOR_DRAFT_SCRIPTED_LIMBS = ("AF-01", "AF-10")
_AUTHOR_DRAFT_HEAD = (
    "python -c \"import importlib, pathlib;"
    f"m = importlib.import_module('{_AUTHOR_MODULE}');"
    f"ok = all(hasattr(m, n) for n in {_AUTHOR_CLAUSE_NAMES!r});"
    "root = pathlib.Path('fixtures') / 'F-AUTHOR';"
)
_AUTHOR_DRAFT_RECORDED_PROBE = (
    _AUTHOR_DRAFT_HEAD
    + f"ok = ok and all((root / d).is_dir() for d in {_AUTHOR_DRAFT_RECORDED_LIMBS!r});"
    # The capture signal, the same limb the `#686 authoring corpus recordings` entry keys on:
    # `recordings/` exists as a directory today (a README, no captures), so a directory
    # check alone would resolve at #690's landing while the corpus is still empty and the
    # recorded pair would red inside TEST_CMD on `FixtureMissingError`.
    "ok = ok and (root / 'recordings' / 'coverage.json').is_file();"
    "raise SystemExit(0 if ok else 1)\""
)
_AUTHOR_DRAFT_SCRIPTED_PROBE = (
    _AUTHOR_DRAFT_HEAD
    + f"ok = ok and all((root / d).is_dir() for d in {_AUTHOR_DRAFT_SCRIPTED_LIMBS!r});"
    "raise SystemExit(0 if ok else 1)\""
)
# `_AUTHOR_DRAFT_CLI_PROBE` — the #707 fail-fast matrix's registration limb — was removed
# with its entry at the #695 landing (`_AUTHOR_DRAFT_HEAD` and the limb tuples above stay:
# the front-door probes' definitions are kept as landed documentation, like the rung-1
# probes the #690 landing left in place).

# --- TS-159 (#711), TC-AUTHOR-15/20/21/22: the report, summary, logger and prompt pins --------
# #694's four deliverables share no design-mandated Python name that separates them from
# what earlier authoring stories ship, so the probe is the behaviour itself — one real
# `draft()` over AF-01's documents against `RecordedFixtureProvider` pointed at an EMPTY
# fixture directory (the total-failure variant, zero recordings, no egress), exiting 0 only
# when the three pin constants exist, the report carries all five sections, the printed
# summary carries both next commands, and a record comes from the `aeh.author` logger
# family. See the registry entry below for the early-fire analysis and the rename path.
_AUTHOR_REPORT_PROBE = (
    "python -c \"import sys; sys.path.insert(0, 'src');"
    " import importlib, io, logging, pathlib, tempfile;"
    f" m = importlib.import_module('{_AUTHOR_MODULE}');"
    " ok = all(hasattr(m, n) for n in ('AUTHOR_INVENTORY_TEMPLATE_V',"
    " 'AUTHOR_RUBRIC_TEMPLATE_V', 'AUTHOR_GRADES_TEMPLATE_V'));"
    " records = [];"
    " logging.getLogger('aeh.author').addHandler("
    " type('H', (logging.Handler,), {'emit': lambda s, r: records.append(r)})());"
    " logging.getLogger('aeh.author').setLevel(logging.DEBUG);"
    " scratch = pathlib.Path(tempfile.mkdtemp());"
    " (scratch / 'out').mkdir();"
    " (scratch / 'recordings').mkdir();"
    " from aeh.prov import RecordedFixtureProvider;"
    " from tests.support.author_vocabulary import chain_from_config, transcriber_from_config;"
    " buf = io.StringIO(); real = sys.stdout; sys.stdout = buf;"
    " res = m.AuthoringService(chain=chain_from_config(),"
    " provider=RecordedFixtureProvider(fixture_dir=scratch / 'recordings'),"
    " transcriber=transcriber_from_config(), settings=m.AuthoringSettings())"
    ".draft(documents=sorted(pathlib.Path('fixtures', 'F-AUTHOR', 'AF-01').glob('*.pdf')),"
    " output_dir=scratch / 'out');"
    " sys.stdout = real;"
    " report = res.report_path.read_text(encoding='utf-8');"
    " ok = ok and all(s in report for s in"
    " ('Documents', 'Steps', 'Items', 'Unresolved', 'Next command'));"
    " printed = buf.getvalue();"
    " ok = ok and 'aeh author review' in printed and 'aeh package build' in printed;"
    f" ok = ok and any(getattr(x, 'name', '').startswith({_AUTHOR_MODULE!r})"
    " for x in records);"
    " raise SystemExit(0 if ok else 1)\""
)
# --- TS-169 (#702), the live fixture tier and the recorded performance ceilings --------------
# The limbs TS-169's two files drive: the `aeh.author` draft surface #690 ships (`AuthoringService`
# with `draft`, `DraftResult`, `AuthoringSettings` — the names both files construct through),
# `validate_draft` (#693's deterministic gate), `panel_for_profile` (#687's chain resolution,
# landed — the live file resolves the chain through the production path), and the corpus with
# its `expected.toml` files (committed by #686). The perf file adds the captured-recordings
# limb: the recorded tier has nothing to replay until #690's capture pass writes
# `recordings/coverage.json`, the same signal the #686 path entry keys on.
#
# Keyed `command`, not `symbol`, for the same reason the #689 entries are: the red spans
# several stories (#690 the surface, #692 the steps, #693 the gate), and a `symbol` key on any
# one story's name — `aeh.author:AuthoringService` — fires while the later stories are still
# stubs, the #118 early-fire direction. The probe demands the whole surface the tests
# construct through plus #693's mandated name, so it resolves only when the draft pipeline
# they exercise exists; each test file's own guards re-check the same limbs at unmarking
# time, each naming its issue there (the #635 re-check rule). The residual early-fire risk —
# #692's step internals landing after the probe's limbs — is the #689 rung-1 entry's accepted
# posture: the reader the gate names re-checks the case green before unmarking.
_AUTHOR_AF_IDS = tuple(f"AF-{i:02d}" for i in range(1, 14))
_AUTHOR_TS169_SURFACE = ("AuthoringService", "DraftResult", "AuthoringSettings", "validate_draft")
_AUTHOR_TS169_PROBE_HEAD = (
    "python -c \"import importlib, pathlib;"
    f"m = importlib.import_module('{_AUTHOR_MODULE}');"
    f"ok = all(hasattr(m, n) for n in {_AUTHOR_TS169_SURFACE!r});"
    "ok = ok and callable(getattr(m.AuthoringService, 'draft', None));"
    "import aeh.conf; ok = ok and hasattr(aeh.conf, 'panel_for_profile');"
    "root = pathlib.Path('fixtures') / 'F-AUTHOR';"
    f"ok = ok and all((root / d / 'expected.toml').is_file() for d in {_AUTHOR_AF_IDS!r});"
)
_AUTHOR_TS169_LIVE_PROBE = _AUTHOR_TS169_PROBE_HEAD + "raise SystemExit(0 if ok else 1)\""
_AUTHOR_TS169_PERF_PROBE = (
    _AUTHOR_TS169_PROBE_HEAD
    + "ok = ok and (root / 'recordings' / 'coverage.json').is_file();"
    "raise SystemExit(0 if ok else 1)\""
)


# --- TS-168 (#701), SEC-26 + ADV-18: the credential sweep and the injection fail-safe --------
# The limbs the two security files drive: the §3.1 surface with `AuthoringInputError`
# (the sweep's fail-fast arm) and `validate_draft` (ADV-18's second layer, #693's gate),
# `panel_for_profile` (#687, landed — the chain both files resolve through), the WHOLE
# thirteen-fixture corpus (the sweep's precondition is "all 13 fixtures", not a subset)
# and the recordings' `coverage.json` (#686's capture signal — the sweep replays the
# recorded tier, and a replay sweep without the manifest is vacuous).
_AUTHOR_TS168_AF_IDS = tuple(f"AF-{i:02d}" for i in range(1, 14))
_AUTHOR_TS168_SURFACE = (
    "AuthoringService", "DraftResult", "AuthoringSettings", "AuthoringInputError",
    "validate_draft",
)
_AUTHOR_TS168_PROBE = (
    "python -c \"import importlib, pathlib;"
    f"m = importlib.import_module('{_AUTHOR_MODULE}');"
    f"ok = all(hasattr(m, n) for n in {_AUTHOR_TS168_SURFACE!r});"
    "import aeh.conf; ok = ok and hasattr(aeh.conf, 'panel_for_profile');"
    "root = pathlib.Path('fixtures') / 'F-AUTHOR';"
    f"ok = ok and all((root / d).is_dir() for d in {_AUTHOR_TS168_AF_IDS!r});"
    "ok = ok and (root / 'recordings' / 'coverage.json').is_file();"
    "raise SystemExit(0 if ok else 1)\""
)

# --- TS-157 (#709), TC-AUTHOR-09..12: the three reasoning steps and approved_by ---------------
# The limbs the four cases construct through: the §3.1 surface (`AUTHOR_SURFACE`), the three
# step prompt constants (FR-AUTHOR-20's names; NFR-AUTHOR-06 lands each reasoning step file
# with its own prompt constant, so these are #692's limbs — TC-AUTHOR-09's call-count oracle
# discriminates the inventory step by the constant's value in the assembled payload, the
# TC-AUTHOR-20 ride precedent), `AuthoringService.draft` (every case runs a recorded replay
# draft), all thirteen corpus fixtures (TC-AUTHOR-12 sweeps every fixture's draft for the
# approved_by placeholder), and the recordings' `coverage.json` (#686's capture signal — a
# replay draft without it is vacuous).
_AUTHOR_STEPS_PINS = (
    "AUTHOR_INVENTORY_TEMPLATE_V",
    "AUTHOR_RUBRIC_TEMPLATE_V",
    "AUTHOR_GRADES_TEMPLATE_V",
)
#: All thirteen corpus fixtures — TC-AUTHOR-12 sweeps every fixture's draft. Defined here
#: (not `_AUTHOR_AF_IDS`, which the TS-169 block owns) so this block is self-contained.
_AUTHOR_TS157_AF_IDS = tuple(f"AF-{index:02d}" for index in range(1, 14))
_AUTHOR_TS157_PROBE = (
    "python -c \"import importlib, pathlib;"
    f"m = importlib.import_module('{_AUTHOR_MODULE}');"
    f"ok = all(hasattr(m, n) for n in {_AUTHOR_SURFACE!r});"
    f"ok = ok and all(hasattr(m, n) for n in {_AUTHOR_STEPS_PINS!r});"
    "ok = ok and callable(getattr(m.AuthoringService, 'draft', None));"
    "root = pathlib.Path('fixtures') / 'F-AUTHOR';"
    f"ok = ok and all((root / d).is_dir() for d in {_AUTHOR_TS157_AF_IDS!r});"
    "ok = ok and (root / 'recordings' / 'coverage.json').is_file();"
    "raise SystemExit(0 if ok else 1)\""
)


# --- TS-163 (#697), TC-AUTHOR-25/26/27: retry, recreate, overwrite protection, carry-over ----
# `_AUTHOR_RETRY_PROBE` — the retry/recreate entry's behavioural limb (the overwrite
# refusal driven as a fresh subprocess) — was removed with its entry at the #695 landing,
# the last limb it waited on. The static limbs the integration files construct through
# stay in `tests/support/author_vocabulary.py`.

# --- TS-162 (#713), TC-AUTHOR-23/24: the review walk and the ready gate — the probe limbs ----
# Built from the same `author_vocabulary` constants as the #689 probes above (the TS26
# construction), plus the one limb that is genuinely #696's: the `review` method on
# `AuthoringService`. AF-08 joins the rung-1 corpus limbs for the Q-O9 rejected-answer
# variant — see the registry entry's comment block for why it is there.
_AUTHOR_REVIEW_METHOD_LIMB = "ok = ok and hasattr(m.AuthoringService, 'review');"
_AUTHOR_23_CORPUS_LIMBS = ("AF-07", "AF-08", "recordings")
_AUTHOR_23_PROBE = (
    "python -c \"import importlib, pathlib;"
    f"m = importlib.import_module('{_AUTHOR_MODULE}');"
    f"ok = all(hasattr(m, n) for n in {_AUTHOR_SURFACE!r});"
    + _AUTHOR_REVIEW_METHOD_LIMB +
    "root = pathlib.Path('fixtures') / 'F-AUTHOR';"
    f"ok = ok and all((root / d).is_dir() for d in {_AUTHOR_23_CORPUS_LIMBS!r});"
    # the capture signal, not just the tree (the TS-168 precedent): a `recordings/` holding
    # only its README must not resolve the blocker.
    "ok = ok and (root / 'recordings' / 'coverage.json').is_file();"
    "raise SystemExit(0 if ok else 1)\""
)
# `_AUTHOR_24_PROBE` — the ready gate's exit-code-matrix probe — was removed with its
# entry at the #695 landing (`_AUTHOR_23_PROBE` above stays as landed documentation,
# like the rung-1 probes the #690 landing left in place).


# --- TS-156 (#708), TC-AUTHOR-04..08: the fallback/repair probe limbs -------------------------
# Built like the other author probes but keyed on BEHAVIOUR, not names: TWO limbs, both
# #691's. (1) The repair attempt's payload shape — FR-AUTHOR-05's "the same prompt plus the
# validator's rejection reason": some later same-model call's prompt extends the one before
# it (new fields, or one value appended to — the two encodings that wording admits) with the
# added text non-empty. (2) The exhausted run's mark — the same run, every reply unparseable,
# must leave the item unresolved/placeholder rather than credited (FR-AUTHOR-05's mark,
# NFR-AUTHOR-01), so a repair-capable attempt loop that still credits the item does not
# resolve the probe. See the registry entry below for the full early-fire/late-fire analysis.
# The detector is `tests/support.author_vocabulary.repair_pairs` reduced inline, so the gate
# and the tests resolve together.
_AUTHOR_REPAIR_PROBE = (
    "python -c \"import sys; sys.path.insert(0, 'src');"
    "import pathlib, tempfile"
    "\n"
    "import aeh.author as author\n"
    "import aeh.conf, aeh.prov\n"
    "class _D:\n"
    "    def __init__(self):\n"
    "        self.calls = []\n"
    "    def complete(self, prompt, model_ref, params):\n"
    "        self.calls.append((prompt, model_ref))\n"
    "        return aeh.prov.Completion(text=': : not-a-proposal', tokens_in=1,"
    " tokens_out=1, latency_ms=1, resolved_build=model_ref.build_id,"
    " cached_prefix_tokens=0, cost=None)\n"
    "    def capabilities(self, model_ref):\n"
    "        return aeh.prov.Capabilities(supports_seed=False,"
    " supports_prefix_cache=False, max_concurrency=1,"
    " deterministic_at_temperature_zero=False, cost_per_token=None)\n"
    "    def estimate_cost(self, plan):\n"
    "        return aeh.prov.CostEstimate(calls=0, tokens_in=0, tokens_out=0, cost=None)\n"
    "    def verify_retention(self, model_refs):\n"
    "        return aeh.prov.RetentionReport(confirmed=tuple(model_refs), unconfirmed=())\n"
    "d = _D()\n"
    "ref = aeh.conf.ModelRef(role='judge', provider='openrouter',"
    " build_id='openrouter/authoring-probe@2026-10-01', quantization=None)\n"
    "svc = author.AuthoringService(chain=[ref], provider=d, transcriber=None,"
    " settings=author.AuthoringSettings())\n"
    "out = pathlib.Path(tempfile.mkdtemp())\n"
    "res = svc.draft(documents=sorted(pathlib.Path('fixtures', 'F-AUTHOR', 'AF-01').glob('*.pdf')),"
    " output_dir=out)\n"
    "pairs = 0\n"
    "for i in range(len(d.calls) - 1):\n"
    "    p1, r1 = d.calls[i]\n"
    "    p2, r2 = d.calls[i + 1]\n"
    "    if r1.build_id != r2.build_id:\n"
    "        continue\n"
    "    f1 = list(p1.fields)\n"
    "    f2 = list(p2.fields)\n"
    "    s1 = set(f1)\n"
    "    hit = s1 <= set(f2) and f1 != f2 and any(str(v).strip() for x, v in f2"
    " if (x, v) not in s1)\n"
    "    if not hit and [x for x, v in f1] == [x for x, v in f2]:\n"
    "        ext = [(a, b) for (x, a), (y, b) in zip(f1, f2) if b != a and b.startswith(a)]\n"
    "        unch = all(a == b for (x, a), (y, b) in zip(f1, f2)"
    " if not (b != a and b.startswith(a)))\n"
    "        hit = len(ext) == 1 and unch and bool(str(ext[0][1]).strip())\n"
    "    pairs += 1 if hit else 0\n"
    "u = getattr(res, 'unresolved', 0)\n"
    "marked = len(u) if isinstance(u, (list, tuple, set, frozenset)) else"
    " (u if isinstance(u, int) and u else 0)\n"
    "raise SystemExit(0 if pairs and marked else 1)\""
)
# --- TS-170 (#703), TC-E2E-07 + UAT-14: the three journeys and the teacher walkthrough -------
# The limbs the two rung-4 files drove, in the family shape the #689/#697/#701 probes set:
# the §3.1 surface with `AuthoringInputError`, `draft` and `review` on the service,
# `panel_for_profile` (#687), the build-gate sentinel the journeys' refusals read (#688),
# the corpus limbs (#686), and #695's CLI registration — the E2E probe adding the one
# BEHAVIOURAL limb keyed to #697 (the overwrite refusal re-drafted in a scratch directory)
# and the UAT probe carrying none (the walkthrough drafts once and never re-drafts).
# Both probes — `_AUTHOR_E2E_PROBE`, `_AUTHOR_UAT_PROBE` — were removed with their
# entries at the #695 landing, the last limb each waited on.

# --- TS-157 (#709), TC-AUTHOR-09..12: the three reasoning steps and approved_by ---------------
# The limbs the four cases construct through: the §3.1 surface (`AUTHOR_SURFACE`), the three
# step prompt constants (FR-AUTHOR-20's names; NFR-AUTHOR-06 lands each reasoning step file
# with its own prompt constant, so these are #692's limbs — TC-AUTHOR-09's call-count oracle
# discriminates the inventory step by the constant's value in the assembled payload, the
# TC-AUTHOR-20 ride precedent), `AuthoringService.draft` (every case runs a recorded replay
# draft), all thirteen corpus fixtures (TC-AUTHOR-12 sweeps every fixture's draft for the
# approved_by placeholder), and the recordings' `coverage.json` (#686's capture signal — a
# replay draft without it is vacuous).
_AUTHOR_STEPS_PINS = (
    "AUTHOR_INVENTORY_TEMPLATE_V",
    "AUTHOR_RUBRIC_TEMPLATE_V",
    "AUTHOR_GRADES_TEMPLATE_V",
)
#: All thirteen corpus fixtures — TC-AUTHOR-12 sweeps every fixture's draft. Defined here
#: (not `_AUTHOR_AF_IDS`, which the TS-169 block owns) so this block is self-contained.
_AUTHOR_TS157_AF_IDS = tuple(f"AF-{index:02d}" for index in range(1, 14))
_AUTHOR_TS157_PROBE = (
    "python -c \"import importlib, pathlib;"
    f"m = importlib.import_module('{_AUTHOR_MODULE}');"
    f"ok = all(hasattr(m, n) for n in {_AUTHOR_SURFACE!r});"
    f"ok = ok and all(hasattr(m, n) for n in {_AUTHOR_STEPS_PINS!r});"
    "ok = ok and callable(getattr(m.AuthoringService, 'draft', None));"
    "root = pathlib.Path('fixtures') / 'F-AUTHOR';"
    f"ok = ok and all((root / d).is_dir() for d in {_AUTHOR_TS157_AF_IDS!r});"
    "ok = ok and (root / 'recordings' / 'coverage.json').is_file();"
    "raise SystemExit(0 if ok else 1)\""
)

# --- TS-156 (#708), TC-AUTHOR-04..08: the fallback/repair probe limb --------------------------
# Built like the other author probes but keyed on BEHAVIOUR, not names: the discriminator is
# the repair attempt's payload shape — FR-AUTHOR-05's "the same prompt plus the validator's
# rejection reason" — which only #691 ships. See the registry entry below for the full
# early-fire/late-fire analysis. The payload is one draft of AF-01 against a double whose
# every reply is unparseable; it exits 0 exactly when some later same-model call's prompt
# extends the one before it (new fields, or one value appended to — the two encodings
# "the same prompt plus the reason" admits) with the added text non-empty. The detector is
# `tests/support.author_vocabulary.repair_pairs` reduced inline, so the gate and the tests
# resolve together.
_AUTHOR_REPAIR_PROBE = (
    "python -c \"import sys; sys.path.insert(0, 'src');"
    "import pathlib, tempfile"
    "\n"
    "import aeh.author as author\n"
    "import aeh.conf, aeh.prov\n"
    "class _D:\n"
    "    def __init__(self):\n"
    "        self.calls = []\n"
    "    def complete(self, prompt, model_ref, params):\n"
    "        self.calls.append((prompt, model_ref))\n"
    "        return aeh.prov.Completion(text=': : not-a-proposal', tokens_in=1,"
    " tokens_out=1, latency_ms=1, resolved_build=model_ref.build_id,"
    " cached_prefix_tokens=0, cost=None)\n"
    "    def capabilities(self, model_ref):\n"
    "        return aeh.prov.Capabilities(supports_seed=False,"
    " supports_prefix_cache=False, max_concurrency=1,"
    " deterministic_at_temperature_zero=False, cost_per_token=None)\n"
    "    def estimate_cost(self, plan):\n"
    "        return aeh.prov.CostEstimate(calls=0, tokens_in=0, tokens_out=0, cost=None)\n"
    "    def verify_retention(self, model_refs):\n"
    "        return aeh.prov.RetentionReport(confirmed=tuple(model_refs), unconfirmed=())\n"
    "d = _D()\n"
    "ref = aeh.conf.ModelRef(role='judge', provider='openrouter',"
    " build_id='openrouter/authoring-probe@2026-10-01', quantization=None)\n"
    "svc = author.AuthoringService(chain=[ref], provider=d, transcriber=None,"
    " settings=author.AuthoringSettings())\n"
    "out = pathlib.Path(tempfile.mkdtemp())\n"
    "svc.draft(documents=sorted(pathlib.Path('fixtures', 'F-AUTHOR', 'AF-01').glob('*.pdf')),"
    " output_dir=out)\n"
    "pairs = 0\n"
    "for i in range(len(d.calls) - 1):\n"
    "    p1, r1 = d.calls[i]\n"
    "    p2, r2 = d.calls[i + 1]\n"
    "    if r1.build_id != r2.build_id:\n"
    "        continue\n"
    "    f1 = list(p1.fields)\n"
    "    f2 = list(p2.fields)\n"
    "    s1 = set(f1)\n"
    "    hit = s1 <= set(f2) and f1 != f2 and any(str(v).strip() for x, v in f2"
    " if (x, v) not in s1)\n"
    "    if not hit and [x for x, v in f1] == [x for x, v in f2]:\n"
    "        ext = [(a, b) for (x, a), (y, b) in zip(f1, f2) if b != a and b.startswith(a)]\n"
    "        unch = all(a == b for (x, a), (y, b) in zip(f1, f2)"
    " if not (b != a and b.startswith(a)))\n"
    "        hit = len(ext) == 1 and unch and bool(str(ext[0][1]).strip())\n"
    "    pairs += 1 if hit else 0\n"
    "raise SystemExit(0 if pairs else 1)\""
)

# --- #768, the intake suite's held capture pass ----------------------------------------------
# One `command` probe for the TC-AUTHOR-32..42 suite, where a name key cannot discriminate
# (the names have already landed — #754 shipped the whole §3.1.1 surface — so only the
# behaviour itself tells the blocker from the resolved state).
#
# A second probe here, `_INTAKE_DIVERGENCE_PROBE`, guarded TC-AUTHOR-34/36's fixture halves
# while the shipped intake diverged from the corpus on two §5.1-declared warnings (AF-15's
# `image_not_carried` — the picture was carried as an `image_ref` block but silently, where
# §5.1 and FR-AUTHOR-25 declare "a warning plus a placeholder" — and AF-17's
# `structure_guessed`, the heading-less prose `.txt` emitting zero warnings). The intake
# emits both now, the probe resolved, the two cases ran green and unmarked, and the probe
# went with its entry — the #689 rung-3 precedent: a registry's `command` probes are dropped
# once the behaviour they probe is the shipped state.

# `_INTAKE_CAPTURE_PROBE` guards TC-AUTHOR-38's cross-format carry-over journey (#768): the
# plan's rung-2 journey replays a `.docx` draft and re-drafts from its `.txt` twin, which
# needs recordings quoting BOTH twin names — and the corpus held none (all 80 recordings
# quote only the PDF fixtures AF-01..13; a capture pass never ran for the intake fixtures).
#
# Marker presence turned out to be necessary but NOT sufficient: a capture pass whose
# requests do not key-match the dev-ci chain's own requests — e.g. one recorded under a
# different build id — carries every `BEGIN DOCUMENT:` marker yet still replays as "every
# model in the chain exhausted" (#773's console-journey recordings quote both twins and
# still miss, because their keys pin the journeys' own build string). The probe therefore
# runs the journey's first leg for real: it exits 0 exactly when the AF-14 draft replays
# with every model call answered under the dev-ci chain — the capture pass that actually
# makes the journey replayable. (The later legs — review, the `.txt` re-draft, the
# carry-over — are the unmarked case's own oracles once this fires.)
_INTAKE_CAPTURE_PROBE = (
    "python -c \"import pathlib, tempfile\n"
    "import aeh.author as author\n"
    "from aeh.prov import RecordedFixtureProvider\n"
    "from tests.support.author_vocabulary import RECORDINGS, chain_from_config, "
    "make_service\n"
    "hits = misses = 0\n"
    "class Counting:\n"
    "    def __init__(self, inner): self.inner = inner\n"
    "    def complete(self, *args):\n"
    "        global hits, misses\n"
    "        try:\n"
    "            out = self.inner.complete(*args); hits += 1; return out\n"
    "        except Exception:\n"
    "            misses += 1; raise\n"
    "    def __getattr__(self, name): return getattr(self.inner, name)\n"
    "service = make_service(author, chain_from_config(), "
    "Counting(RecordedFixtureProvider(RECORDINGS)))\n"
    "document = RECORDINGS.parent / 'AF-14' / 'hist7-rome-01-test-and-grading.docx'\n"
    "with tempfile.TemporaryDirectory() as scratch:\n"
    "    service.draft([document], pathlib.Path(scratch))\n"
    "raise SystemExit(0 if hits and not misses else 1)\""
)


WRITTEN_AHEAD_BLOCKERS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    # issue: (kind, target, tests to unmark)
    #
    # `SEC-15`'s stated probe is behavioural — call into a real `Store` and assert the search
    # method is not there — so it needs `M-STORE`. Keyed on **#10** although `FR-STORE-08` is
    # #13's: the discriminating question is *which single blocker, resolved, makes this test
    # runnable and non-vacuous*, and that is #10, which creates `aeh.store` and the
    # `Store`/`TierHandle` protocols. An absence assertion over a class is real the moment the
    # class exists; keying on #13 (which depends on #10) would hold it outside the gate for two
    # further stories. `symbol` rather than `module` for the same precision — `aeh.store` could
    # exist as an empty module.
    # The `"#10"` and `"#10 tier_d"` entries that stood here are gone because #10 landed:
    # `aeh.store` exists, `SEC-15`'s reflective probe and `TC-STATS-C18`'s Tier D column sweep
    # both run in the gate, and a resolved blocker left in this dict fails the gate test by
    # design.
    # --- TS-56 (#149), the two cross-module fuzz cases -------------------------------------
    #
    # Each of the four is keyed on the story that makes *it* runnable, rather than all four on the
    # last one: `FUZZ-06`'s halves target M-PKG and M-ORCH, `FUZZ-07`'s target the blob store and
    # the write queue, and the four land at four different moments.
    #
    # **Keyed on symbols no Interfaces block declares.** `symbol` checks that a name exists, and
    # design §3.3 declares `Store`, `TierHandle` and `BlobStore` in one block that #10 creates
    # (§3.6 does the same for `PackageCatalog` at #26) -- so a key on any of those classes, *or on
    # any of their members*, resolves against a Protocol-only module with no implementation behind
    # it. An earlier draft keyed on `BlobStore.put` and `TierHandle.transaction` believing that
    # narrowed the window; review measured all four candidates firing at once and the narrowing was
    # zero.
    #
    # `in_memory_catalog`, `open_store` and `compute_work_id` are the constructors these tests
    # actually call and appear in no Interfaces block, so none can exist before an implementation
    # does. That closes the window without needing a fourth registry kind.
    # `"#28"` is gone because #31 landed: `aeh.pkg:in_memory_catalog()` exists — a catalog
    # lifetime over one shared scratch Tier P store, delegating to the real
    # `PackageCatalog` (whose `create_version` now writes the draft's criteria and whose
    # `set_dependencies` is the real dependency write, cycle-refusing inside the
    # transaction so the refusal is a no-op, `CT-PKG-11`). Both FUZZ-06 graph-half cases
    # run unmarked; the work-ID half stays keyed on #57 below.
    # **Re-keyed off `open_store` by #10.** Both entries stood on `open_store` because, when they
    # were written, `M-STORE` was one unbuilt module and any name in it was as good as any other.
    # #10 has now landed `open_store` while the blob store and the write queue are still #12's and
    # #11's -- so the old keys fired the gate telling a reader to unmark two tests that then fail
    # on `NotImplementedError`, which is the precise trap this registry exists to avoid. The
    # discriminating question is unchanged: *which single blocker, resolved, makes this test
    # runnable*.
    #
    # Both new targets are **implementation** names, not the Protocols design §3.3 declares:
    # `BlobStore` and `TierHandle.transaction` both exist today (as a Protocol and as a method
    # that raises), so either would resolve immediately -- the same Protocol trap TS-56 measured.
    # Checked: neither `ContentAddressedBlobStore` nor `WriteQueue` appears anywhere in
    # `detailed-design.md`, `test-plan.md` or `src/`.
    # The `"#12"` entry that stood here -- `symbol`, `aeh.store:ContentAddressedBlobStore` --
    # is gone because #12 landed it, and `FUZZ-07`'s blob property is unmarked and in the gate.
    # The `"#11"` entry that stood here -- `symbol`, `aeh.store:WriteQueue` -- is gone because
    # #11 landed it. Its case is unmarked and inside `TEST_CMD`, and a resolved blocker left in
    # this dict fails the gate test by design.
    # --- TS-74 (#142), the sixteen CT-CALIB clause cases ------------------------------------
    #
    # `M-CALIB` is Phase 3/4 and both of its stories have landed: #138 (elicitation, lock,
    # history) then #139 (the two gates); #137 (triage) landed `discover` and
    # `triage` and deliberately nothing else. The `Calibration` protocol declares
    # six members and a story may stub several at once, so keying a later story
    # on a protocol member fires at the first story that touches the module —
    # #137's forecast ("will very likely stub all six") resolved to two, which
    # is why #138 and #139 were keyed on the non-protocol names below instead.
    #
    # An earlier draft concluded the only alternative was an invented name that might never appear
    # — leaving a P0 case outside the gate forever, which is strictly worse — and keyed #138 and
    # #139 on the whole module. That dichotomy was false. Each story's tests already call several
    # **non-protocol** names that story must supply, and none appears in any Interfaces block, so
    # none can exist before an implementation does. They are invented, but the tests invent and use
    # them together, which is what makes them self-consistent — the same reasoning as `open_store`
    # and `compute_work_id` in TS-56, and `record_run_start` in #164.
    # The `"#137"` entry that stood here — `symbol`, `aeh.calib:TriageCategoryRequired` — is gone
    # because #137 landed it: `TriageCategoryRequired` is the module's own refusal type, and the
    # three cases it keyed (C03's type half and both C04 halves) are unmarked and inside TEST_CMD.
    # The `"#138"` entry that stood here — `symbol`, `aeh.calib:PhaseDependencyError` — is gone
    # because #138 landed it: `PhaseDependencyError` is the module's own refusal type for the
    # pre-lock vintage (`CT-CALIB-15`), and the fifteen cases it keyed (C05's two, C06's two
    # clauses, C10, C11's two, C12's teacher-time clause, C15's refusal) are unmarked and inside
    # TEST_CMD.
    # `#139`'s tuple included the discovery file even though most of that file landed with
    # #137/#138: its last writtenahead case, C12's dual-scoring cost disclosure, was #139's.
    # The `"#139"` entry that stood here — `symbol`, `aeh.calib:ThresholdNotDeclared` — is gone
    # because #139 landed it: `ThresholdNotDeclared` is the module's own refusal for the
    # undeclared non-inferiority threshold (`CT-CALIB-13`), and the eleven cases it keyed (C02's
    # sweep, C07's three, C08's two, C09's pin, C12's cost disclosure, C13's two, C14's two,
    # C16) are unmarked and inside TEST_CMD.
    # `TC-CALIB-C09`'s rollup half is `M-GRADE`'s behaviour, not `M-CALIB`'s: R0- and R1-scored
    # results must not share an unannotated rollup. Keyed on the consumer that implements it.
    # (`#101` landed: `aeh.grade` ships `class_rollup` and `cohort_with_mixed_revisions`,
    # so the entry is gone and the case runs unmarked.)
    # §6.11.17 names `M-STATS` as a second consumer for both `CT-CALIB-09` (it scopes its figures
    # across the revision boundary) and `CT-CALIB-16` (it presents the gate as non-inferiority).
    # Both were missing from the first draft, one of them under a docstring claiming otherwise.
    # Split from one `module` key into two `symbol` keys by TS-73. `find_spec("aeh.stats")`
    # resolves against the module's **first** commit, which is #115's -- so the entry fired three
    # stories early and named two tests that still could not run. Both tests say `issue="#118"`
    # themselves, and each drives a different invented name, so each gets the symbol it actually
    # resolves. The calib assertions are untouched. (`#118` landed: `aeh.stats` ships
    # both symbols, so both entries are gone and the two consumer cases run unmarked.)
    # --- TS-35 (#94), the M-AGG median-band aggregation cases ---------------------------------
    #
    # `"#91"` is gone because #91 landed: `aeh.agg` ships the median-band aggregate,
    # the ordinal α and `EvenPanelError` under exactly the vocabulary's declared
    # names (`tests/support/agg_vocabulary.py`'s table — no rename was needed, and
    # the module-level-function reading of §3.12's Protocol is the one that landed).
    # Every TS-35 file runs unmarked. The TS-36 files keep their markers: their
    # conjunctions name #92's/#93's members and did not resolve here.

    # FUZZ-05 carries a second, independent blocker: its policy half pins the #101
    # applicator — the design **does** declare it (`apply_policy(scores, policy) ->
    # GradeComputation`, detailed-design.md §3.14, CT-GRADE-02), so the entry keyed on the
    # declared name; only `GradeComputation`'s field set is unpinned and assumed (`.total`,
    # declared in the test's docstring). Split from the `#101` module entry above, which
    # resolves against `aeh.grade`'s **first** commit and so names a test the module's
    # existence does not make runnable — the `#118` split precedent. The fuzz file's
    # marker is per-test with node-ID paths (the `#118`/`#138`/`#139` form): a
    # module-level marker on a two-blocker file would let an early unmark move the
    # still-red half inside `TEST_CMD`.
    # (`#101 apply_policy` landed: `aeh.grade` ships `apply_policy` with `.total`, so the
    # entry is gone and the policy half runs unmarked.)
    # --- TS-36 (#95), the M-AGG confidence-inversion, routing and escalation cases -----------
    #
    # Thirteen cases across seven files, written ahead of THREE stories — #91 lands the
    # `aggregate` core, #92 the caps and the stored integrity inputs, #93 the routing,
    # the escalation policy and the score states — so the entries key per BLOCKER SET
    # rather than per story, and every conjunction is what the file's `require()` calls
    # actually resolve. `TC-AGG-16` is deliberately absent: its write-set guard is
    # structural and green today (the `TC-AGG-03` precedent), so it carries no marker.
    #
    # **Keyed on the same proxy #76 chose, for the same recorded reason.** No
    # §3.12-declared name isolates "the cap table landed" — the caps are
    # Assumption-numbered, not named — so the confidence entries rode on
    # `AGG_AUTO_THRESHOLD_ATOMIC` (unmarked at #92's landing: the inversion, the
    # recorded inputs and the recompute seam all landed there).
    #
    # **The three entries the #93 landing dropped** (unmarked 2026-09, that story):
    # "routing, escalation and thresholds" (`should_escalate` conjunction),
    # "score states" (`should_escalate` re-keyed at #91's landing as the states' gate)
    # and "policy purity" (the three-member conjunction) — all resolved when #93
    # shipped `should_escalate` beside the routing/state assignment. The round-trip
# entry (TC-AGG-15) went at #92's. The review-queue rank limb (TC-AGG-07) was
    # the last: its blocker was M-REVIEW's, not M-AGG's, and it unmarked at #108's
    # landing (`aeh.review:rank_queue_items`, whose `items` form orders
    # holistic-first at equal expected value and expected-value dominant
    # otherwise — FR-AGG-06's tie-break, taken as given).
    # --- TS-69 (#96), the M-AGG contract suite -------------------------------------------------
    #
    # Nine rows, keyed per owning story because the consumers land at different
    # moments (#101 M-GRADE, #108 M-REVIEW, #123 M-CONSOLE) and a single #96 key
    # would hold every writtenahead limb outside the gate until the last of them
    # shipped. Each names the symbol the OWNING story introduces — the same rule
    # the TS-73 entries below record — never a constructor: `build_review` and
    # `rank_queue_items` are #108's, `apply_policy` #101's, and the two console
    # renderers #123's. The executable core of every case (rungs 0-3, unmarked)
    # is in the same files; only the limbs whose consumer does not exist yet sit
    # behind these rows.
    #
    # **Three of the four M-REVIEW rows the #108 landing dropped** (unmarked
    # 2026-09, that story): the c05 rung-4 consequence, and the c07 and c16
    # M-REVIEW presentation limbs — keyed on `REVIEW_MODULE:build_review` /
    # `rank_queue_items`, which #108 shipped; each runs unmarked inside the
    # gate against the landed queue. The c05 unmark reconciled the
    # written-ahead draft's missing bridge (the limb asked the store-form queue
    # for a row it never persisted; it now performs the insert its own file's
    # rung-3 limb declares, per the queue's §3.15 data flow). The c09 ranking
    # limb STAYS marked, but #368 changed WHY, so the row below is re-keyed.
    # (The two M-GRADE rows went at #101's landing: `aeh.grade` ships `apply_policy`,
    # so the c07 and c16 `[m_grade]` params run unmarked.)
    #
    # **#368 re-key.** The old key was `REVIEW_MODULE:ReviewService.queue,
    # ...:ReviewService.scoring_model_for` — "cohort rows carry no package linkage, so
    # the store cannot know a criterion is holistic". #368 landed both symbols: the run
    # row carries `package_id`/`package_version_id`, `_run_row_context` resolves the
    # package, and `scoring_model_for` reads the declaration. The stated blocker is gone
    # and the case is still red, for a reason that is not a missing name:
    #
    #   `FR-REVIEW-18` maps `est_seconds` to 45 s atomic / 90 s holistic, and
    #   `FR-REVIEW-03` divides by it. The case's fixture builds its pair with IDENTICAL
    #   stored figures and calls that "equal expected value" — which it no longer is:
    #   identical figures now differ in expected value by exactly 2x, so the holistic
    #   row ranks below and the tie-break (`0 if holistic else 1`) never fires.
    #
    # The premise is still CONSTRUCTIBLE — expected value is
    # `p_error x criterion_weight x proximity / est_seconds`, so a holistic criterion
    # weighted 2x its atomic twin in `grade_policy` reaches exactly equal expected value
    # at 90 s against 45 s, and #368 made both of those inputs real store reads. What is
    # stale is the FIXTURE, which equalises the figures instead of the expected value.
    # (An earlier draft of this comment claimed the premise was unconstructible; that was
    # wrong — the arithmetic above is the correction, found in review.)
    #
    # Re-basing that fixture is test authorship, which `/write-tests` owns and this
    # implementation PR does not do — so the case stays marked and is keyed `command`,
    # the kind this registry reserves for "a defect in existing tooling rather than a
    # missing name". The command exits 0 — blocker resolved — once the case declares the
    # criterion weights that make its two rows genuinely equal in expected value.
    # Disclosed on #368 and belongs to TS-89 (#383), the M-REVIEW delta test story.
    "#96 c09 holistic ranks higher at rung 3 (M-REVIEW)": (
        "command",
        (
            "python -c \"import pathlib,sys; sys.exit(0 if 'weights' in "
            "pathlib.Path('tests/contract/agg/"
            "test_ct_agg_c09_no_runtime_special_casing.py')"
            ".read_text(encoding='utf-8') else 1)\""
        ),
        (
            "tests/contract/agg/test_ct_agg_c09_no_runtime_special_casing.py"
            "::test_tc_agg_c09_a_holistic_criterion_ranks_higher_in_the_review_queue",
        ),
    ),
    # The `"#96 c07 M-CONSOLE presents ungradeable_by_panel"` entry that stood here is
    # gone because #126 landed: `aeh.console:build_console` exists, the c07
    # `[m_console]` param runs unmarked inside the gate (its `require` now resolves),
    # and the entry would only re-mark a running case.
    # The `"#96 c14 the knobs' honesty text (M-CONSOLE)"` entry that stood here is
    # gone because #123 landed: `aeh.console:render_setup_step` exists (the step's
    # declared-constants copy is rendered verbatim, with no accuracy framing), the
    # c14 consumer case runs unmarked inside the gate (its `require` now resolves),
    # and the entry would only re-mark a running case.
    # The `"#96 c16 M-CONSOLE renders no probability"` entry that stood here is gone
    # because #124 landed `aeh.console:render_review_queue`, which the registry had
    # keyed on: the c16 `[m_console]` param ran against an invented
    # `render_review_queue(store).render_scores(...)` shape, and its reconciliation at
    # the unmark rekeyed the param to the landed `build_console` (#122) whose
    # `render_scores` actually presents the queued row. The entry would only re-mark
    # a running case.
    # --- TS-08 (#14), the nine M-STORE integration cases -------------------------------------
    #
    # Four keys because TS-08's nine cases are implemented by four different stories — #10 opens
    # the tiers, #11 builds the write queue, #12 the blob store, #13 the no-search and Tier D
    # guarantees — and a single key would hold six cases outside the gate until the last of the
    # four landed.
    #
    # **Keyed on names that appear in no Interfaces block**, for the reason TS-74 records at
    # length above: design §3.3 declares `Store`, `TierHandle`, `BlobStore` and every one of
    # their members in one block that #10 creates, so a key on any of them — or on any member —
    # resolves against a Protocol-only module and fires the gate up to three stories early.
    # `open_store`, `store_metrics`, `blob_store_stats` and `StudentNameInTierDError` are the
    # constructors and accessors these tests actually call (see `tests/support/store_api.py`,
    # which is also where the design gaps they represent are written down), and none can exist
    # before an implementation of the story that owns it does.
    #
    # File paths, not `::nodeid`s: `test_every_registered_blocker_names_a_file_that_exists`
    # checks only `path.split("::")[0]`, so a typo'd nodeid names nothing and nothing says so.
    # Each file here has exactly one blocker, so the file path loses no precision.
    # **The `"#10 open_store"` entry that stood here was mis-keyed, and #10 landing proved it.**
    # It keyed `test_tier_handles.py` and `test_tc_store_15_no_search_surface.py` on
    # `aeh.store:open_store`, on the reasoning that a *constructible* store is what makes them
    # runnable. #10 landed `open_store` (PR #175), the gate fired on schedule -- and all four
    # cases it told a reader to unmark fail, because `open_store` is not what they need:
    #
    #   `TC-STORE-01`, `-02`, `-16` (`test_tier_handles.py`) call `TierHandle.transaction`,
    #     which #10 ships as `raise NotImplementedError("... is issue #11 (FR-STORE-04)")`.
    #   `TC-STORE-15` (`test_tc_store_15_no_search_surface.py`) calls `Store.blobs()`, which
    #     #10 ships as `raise NotImplementedError("... is issue #12 (FR-STORE-06)")`.
    #
    # So both files move to the entries for the stories that actually unblock them. The right
    # question was never "does a store exist" but "does every symbol this file calls exist",
    # and a constructor is the weakest available proxy for that when the constructor's own
    # story deliberately stubs its siblings. Measured, not argued: those four failures are what
    # `pytest tests/integration/store/test_tier_handles.py
    # tests/artifact/test_tc_store_15_no_search_surface.py` prints against `main` @ `576157b`.
    #
    # The collision that entry existed to report is gone -- #10's PR re-keyed TS-56's `"#11"`
    # and `"#12"` off `open_store` onto `WriteQueue` and `ContentAddressedBlobStore` -- which is
    # why this was the only entry that fired.
    #
    # A residual weakness this move does not close, recorded rather than papered over: `symbol`
    # cannot tell a name that is absent from one that is present and raises. `transaction` and
    # `blobs` both *exist* today; only their bodies are #11's and #12's. The keys below are
    # therefore proxies -- names that stand in for "the story landed" -- and neither is called by
    # the file it now guards. That cuts both ways, and the second direction is the worse one:
    #
    #   late  -- if #11 spells its metrics accessor something other than `store_metrics`,
    #            `test_tier_handles.py` sits outside the gate silently, forever.
    #   early -- if #11 lands `store_metrics` while `transaction` is still a stub, the gate fires,
    #            a reader unmarks, and three cases fail *inside* `TEST_CMD`. That is the failure
    #            this commit is repairing, one story further on.
    #
    # A fourth kind -- `"implemented"`: resolves *and* does not raise `NotImplementedError` --
    # narrows it but does not close it for these two targets, because `TierHandle.transaction`
    # and `Store.blobs` cannot be called without a constructed store over a real data directory,
    # and `blocker_is_resolved` is handed only `repo_root`. Sizing that probe is a change to the
    # harness rather than to TS-08, so it is a finding in the PR, not a change here.
    #
    # `TC-STORE-15` has **two** blockers, which is why it gets its own entry rather than riding
    # along with the blob store. Limb 1 sweeps every tier and `Store.blobs()` is one of them
    # (#12); limb 2 reads the declared statement registry `aeh.store:STATEMENTS`, which is a
    # fifth invented name and, unlike the other four, **belongs to no story at all** --
    # `tests/support/store_api.py` attributed it to #10, and #10 closed without it. One entry
    # takes one target, so the key must be whichever lands *last*, or the gate fires early and
    # a reader unmarks a test that then reds inside `TEST_CMD`.
    #
    # An earlier draft of this commit keyed it on `STATEMENTS` alone, reasoning that #13 lands
    # after #12 "either way". Checked against the graph rather than the issue numbers, that is
    # false: **#12 and #13 both carry `Depends on: #10` and nothing else**, so nothing orders
    # them and both are in the ready set today. Picking either symbol is a coin flip between the
    # two failure directions, which is how this whole branch started. Hence the `symbols` kind:
    # the entry names both and resolves only when both do.
    #
    # `STATEMENTS` is attributed to **#13** because `FR-STORE-08` ("no search") is #13's
    # requirement and a declared-statement registry is how a store keeps that promise checkable.
    # That is a presumption, not a resolution -- no issue's acceptance criteria mention
    # `STATEMENTS`, and `store_api.py` guessed #10 before #10 closed without it. If #13 closes
    # without it too, the conjunction never resolves and this P0 case sits outside the gate with
    # nothing saying so. Reported in the PR for whoever owns the design and the issue graph; it
    # cannot be fixed from a test file.
    # The `"#11 store_metrics"` entry that stood here is gone for the same reason: #11 landed
    # `store_metrics`, so `TC-STORE-01`, `-02`, `-03`, `-07`, `-16` and `-24` lost the marker and
    # now run. Not in `TEST_CMD`, and the distinction is worth keeping straight: they carry
    # `pytest.mark.integration`, which `scripts/test.sh` deselects on its own account (test plan
    # §4.7). Losing `writtenahead` puts a test back in `pytest -q`, which is the honest full
    # picture and what a PR reports; the fast tier is a separate filter. Of the six only
    # `FUZZ-07`'s property rejoined the gate, which is why it moved 758 -> 759 rather than by six.
    # …and `"#12 blob_store_stats"` with it: `TC-STORE-09` is unmarked and runs. It carries
    # `pytest.mark.integration`, so it rejoined `pytest -q` rather than the fast tier -- the
    # distinction the `"#11 store_metrics"` note above spells out.
    #
    # …and the `"#12 and #13"` conjunction with them: both halves have landed --
    # `blob_store_stats` with the blob store (#12), and `STATEMENTS` with #13, whose guard and
    # purge statements joined the registry #12's own write had already opened -- so
    # `TC-STORE-15` is unmarked and back in the gate. The `symbols` kind was added for this one
    # case; it held the marker on through #11, which either single-symbol key would not have.
    #
    # The `"#13 StudentNameInTierDError"` entry that stood here is gone too: #13 landed the
    # error, the Tier D write guard (`FR-STORE-12`) and the `STATEMENTS` registry
    # (`FR-STORE-08`), so `TC-STORE-12` lost the marker and runs in the integration tier again
    # -- out of `TEST_CMD` on its own `integration` marker, back in `pytest -q`, the honest
    # full picture. Two fixture adaptations came with it (the #177 situation: the landing
    # disproved the fixture, not the assertions) -- limb 2 now inserts into the landed `label`
    # table rather than creating an `audit_record` that collided with migration 001, and
    # `schema_version` is excluded from the sweep as bookkeeping. See the case's docstring.
    # --- TS-01 (#2), the six §6.9 baselines --------------------------------------------------
    #
    # The `#2` entry that stood here -- `path`, `fixtures/F-FROZEN/manifest.json` -- is gone
    # because #2 landed: the corpora exist, `tests/artifact/test_heldout_disjoint.py` runs in
    # the gate, and a resolved blocker left in this dict fails the gate test by design.
    #
    # The six entries below replace it, and they are keyed on **producers, not on corpora**.
    # That is the whole shape of TS-01: the corpora are inputs and they are here now, but every
    # `TC-REG-*` case compares an artifact against a frozen baseline, and an artifact is the
    # output of a module. So each case waits on the story that emits it, and each key names a
    # symbol that story must supply rather than the module -- `aeh.ingest` existing says
    # nothing about whether it can assemble a document yet.
    #
    # None of the six golden files exist either, and that is deliberate rather than an omission:
    # `tests/support/baselines.py` explains why a baseline committed before its producer freezes
    # a guess. `golden_bytes()` raises `NotImplementedYet` naming the same issue as the key here,
    # so the two cannot drift.
    # `"#37"` is gone because #37 landed: `aeh.ingest:assemble_canonical_markdown`
    # exists — the pure assembly seam over the declared preference ladder (operator >
    # printed page number > fiducial > filename > refuse, never directory order) — and
    # both TC-REG-01 baselines were recorded in #37's PR.
    # `"#31 baselines"` is gone because #31 landed: `aeh.pkg:export_package` exists (the
    # module-level seam the written-ahead suites anticipated), `TC-REG-02` runs in the gate
    # and its baseline `TC-REG-02/PKG-REF.archive.json` was recorded in #31's PR.
    # `"#104"` is gone because #104 landed: `aeh.grade:export_grade_artifacts` exists — the
    # school-facing export whose shape the doctrine anticipated (the CSV of marks and the
    # per-student PDF set returned together, `FR-GRADE-17`) — `TC-REG-03` runs in the gate
    # and both its baselines were recorded in #104's PR.
    # `TC-PROV-18`'s six counters (`FR-PROV-12`). Keyed on **#20** rather than #19, although
    # both must have landed: `transport_retries` cannot be implemented before there is a retry
    # to count, so #19 lands first by construction and keying on it would fire while the
    # counters were still absent. The `symbol` target is the accessor rather than the module --
    # `aeh.prov` arrives with #18, months before `FR-PROV-12`.
    # The `"#20"` and `"#21"` entries that stood here are gone: #19 (the retry loop and the
    # Transport/Clock seam), #20 (the counters and BuildWatch) and #21 (the two live
    # providers and the fail-closed retention gate) landed together, so both TS-07 unit
    # files lost the marker and rejoined the fast tier. The anticipated seam held: the
    # tests' `retention_answers` dict keyed by build_id, the `transport=`/`clock=`
    # constructor arguments and the `counters` accessor all resolved against the shipped
    # surface without a test edit. #22 (TS-05) owns the fuller retry-taxonomy cases and the
    # live-API retention shapes.
    # The `"#78"` entry stood here: #78 landed `aeh.judge` (`ScoringWorker` and the
    # whitelist `ScoringRequest`), so the two `TC-PROV-21`/`SEC-04` case tests lost
    # their markers and rejoined the fast tier — the scanner controls in that file
    # never carried one. The rung-0 bet held: `worker_cls()` constructed with no
    # arguments, and both scans ran over the assembled requests unchanged.
    # `TC-CONF-C14` step 3 is a **consumer sweep at rung 3**: with `M-ORCH` *and* `M-CONSOLE`
    # real, assert neither exposes a path that reaches a rebinding. Steps 1 and 2 are rung 0 and
    # run in the gate today; only the sweep is blocked.
    #
    # Keyed on `M-CONSOLE` although it needs both, because the gate fires when **any** registered
    # blocker resolves. Registering it against `M-ORCH` too would fire the moment #57 lands with
    # `M-CONSOLE` still months away -- and whoever acted on that would unmark a test that then
    # fails for a reason nobody expects, which is how a gate stops being believed. The
    # discriminating question is *which single blocker, resolved, means this test can run*:
    # #122 depends on #10 and #61, so `M-CONSOLE` lands strictly after `M-ORCH` and resolving it
    # means both halves are present.
    # --- TS-75 (#136), the fourteen CT-CONFORM clause cases ---------------------------------
    #
    # `M-CONFORM` has two implementing stories and they land in order: #133 builds the frozen
    # corpus (size, span, media, consent, the adversarial tier) and #134 runs it (full pipeline
    # per backend, the divergence report, the gates, the records, the tiers). Keyed separately,
    # because seven of the cases became runnable at #133 -- released when its fixture surface
    # (`load_fixture_set`, `build_conformance_suite`, `ConsentRefused`) landed -- and the rest
    # still need a run.
    #
    # **Keyed on symbols no Interfaces block declares.** Design §3.18 declares a two-member
    # Protocol -- `ConformanceSuite.run` and `.compare` -- plus the type names in their
    # signatures: `ConformanceReport`, `DivergenceReport`, `BackendResult`. A key on any of those,
    # or on either member, resolves against a Protocol-only `aeh.conform` with nothing behind it,
    # which is the measurement review made in TS-56: the narrowing is zero.
    #
    # `load_fixture_set` and `detect_build_substitution` are names these tests actually call and
    # neither appears anywhere in either design document (checked: zero occurrences), so neither
    # can exist before an implementation does. They are invented -- as most of this suite's
    # surface is, because fourteen clauses cannot be written against two names -- and the tests
    # invent and use them together, which is what makes them self-consistent.
    #
    # The `"#134"` entry that stood here is gone because #134 landed: `aeh.conform` ships
    # `detect_build_substitution` and the full run/compare divergence machinery (`run`, the
    # five dimensions, the gates, the backend-scoped records, `MergeRefused`, the seams
    # `evaluate_conformance_alerts`/`induced_divergence`/`silent_build_substitution`), so the
    # fourteen TS-75 clause cases it gated, `TC-REG-05`, and `TC-JUDGE-C17`'s limb 4 rejoin
    # TEST_CMD unmarked. The TC-REG-05 baseline it owed (`TC-REG-05/score-distributions.json`)
    # is recorded in the same PR the registry's `blocked_on` named.
    # The `"#134 adversarial"` entry that stood here is gone because #134 landed:
    # `aeh.conform:run_adversarial_tier` ships (`F-ADV-INJ` derives the differential
    # outcomes from the declared references; `F-ADV-PDF` drives the real ingest ladder,
    # quarantining at V0 with zero model calls), so `TC-CONFORM-09`'s behavioural half
    # rejoins TEST_CMD unmarked. Its keying story stands in the entry's place: the tier
    # name is `FR-CONFORM-09`'s own phrase invented and used together by the one suite
    # that drives it, registered apart from `#134` so `require()` reported the blocker
    # the test's first door actually resolved.
    # --- #148's OBS-07, the judge signals' emitter (`#85`'s `TC-JUDGE-C16`) -------------------
    #
    # `CT-JUDGE-16`'s six observability signals are not emitted by anything yet, and
    # no Interfaces block names the emitting operation — `judge_signals` is the
    # disclosure (`TC-JUDGE-C16`'s docstring records the same
    # invented-and-used-together reasoning the `#134 adversarial` entry does, with the
    # six field names centralised in `tests/support/judge_vocabulary.py` so a future
    # emitter cannot guess a different spelling). Keyed `symbol` on the emitter so the
    # marker comes off exactly when the name lands, whichever story carries it.
    #
    # Keyed `#148`, not `#85`: the Requires tables (design's `CT-JUDGE-16` row, the
    # plan's `TS-67` row) name `M-STATS` as the emitter's owner, and the
    # per-(criterion, judge) signals plus the concentrated-violation alert are
    # `OBS-07`'s acceptance — TS-55, issue #148. #85 is a TEST issue that closes with
    # its own PR; keying the marker on it would strand a red test naming a closed
    # issue — the registry's own rule, the one the `#134 adversarial` note records.
    # The stats module is
    # the Requires tables' own word; a symbol key releases on the name's landing
    # regardless of which story carries it.
    # `"#29"` is gone because #31 landed: `aeh.pkg:record_validation` now exists as the
    # write side the design never named (catalog-backed for the in-memory catalog,
    # registry-backed for the export summary), so the `M-PKG` half of `TC-CONFORM-C14`'s
    # consumer sweep runs unmarked. The `M-CONSOLE` half is #122's and stays with the
    # console sweeps below.
    # --- TS-77 (#132), the twelve CT-CONSOLE rendering and honesty clause cases ---------------
    #
    # `M-CONSOLE` is six stories, and these twelve cases were keyed across four of them: #122 builds the
    # process (control rows, uploads, the monitor, the knobs, observability, the audit surface),
    # #124 the review queue and blind flow (invariants 8-14), #125 amendment, export and the
    # touchpoint sweep (invariants 15-21), #127 `NFR-CONSOLE-07`. Keyed per story, because a
    # single key would hold two thirds of the suite outside the gate for three stories.
    #
    # **Every name is invented, and here that is not a shortcut.** Design §3.19 declares *no Python
    # Interfaces block at all* -- only prose, a route table and §11.8's control-surface table. So
    # unlike `M-CALIB` or `M-CONFORM`, there is not even a Protocol to key against, and the
    # question of whether a symbol key narrows the window does not arise: nothing the design
    # declares could exist first. The whole invented surface is settled in one place
    # (`tests/support/console_vocabulary.py`), so twelve cases cannot each guess a different shape.
    # Checked: none of the four symbols below appears in either design document or the HLD.
    # The `"#122 console_app"` entry that stood here is gone because #122 landed:
    # `aeh.console:build_console` exists and drives all eighteen of its cases -- the
    # `build_console`-keyed eleven (knobs, uploads, monitor, coupling, observability, the
    # audit surface) and TS-76's `TC-CONSOLE-C01`/`-C02`/`-C03` seven. The `"#124"` entry
    # is gone the same way: `aeh.console:render_review_queue` and `aeh.console:blind_flow`
    # exist and drive TS-77's CT-CONSOLE-13/-14 file plus TS-76's `TC-CONSOLE-C04`/`-C06`
    # five. `#125`'s and `#127`'s symbols have landed since (`amend_finalized_grade`
    # with #125, `render_submission_text` with #127), and the node-ID discipline
    # above is what kept those symbols out of #122's sweep while they were absent.
    # #125 owns invariants 15-21, which is `FR-CONSOLE-21` (amendment), `-22` (review window),
    # `-23` (the export gate) and `-25` (the touchpoint sweep).
    #
    # The `"#125"` entry that stood here is gone because #125 landed (merged with #124's
    # registry rewrite): `aeh.console` now ships `amend_finalized_grade`,
    # `export_package`, `ProvenanceRefused`, `touchpoint_surface` and
    # `render_agreement_block`, so the finalization/touchpoints file, `-C08`'s
    # editable-band sweep, `-C11`(b)'s honest absence, `-C12`'s reservation-ordering
    # half, the stats `-C05` console message and `TC-REG-04` -- the golden whose
    # producer surfaces are #125's, recorded at this landing -- all run in the gate.
    # `TC-CONSOLE-C19`'s measurement half had been keyed here too, and that was a
    # judgment call worth stating: `NFR-CONSOLE-01` is traced to **#126**, which builds
    # S1, S2, S6 and S8 -- none of the two screens the NFR names. The case needed the
    # review queue (#124) and the rollup (#125), siblings with no dependency between
    # them, so no single key was certainly last. The mis-trace was a finding for
    # `/plan-to-issues`, reported rather than fixed here. Reconciled at #124's landing:
    # the registry's premise -- "the rollup is #125's" -- was outdated, because
    # `render_rollup` had already landed with the console process, so the case's last
    # unmet `require` was the queue and it unmarked with #124. The node ID that stood
    # here is gone.
    # The `"#127"` entry that stood here is gone because #127 landed: `aeh.console`
    # ships `render_submission_text`, and the page shell carries the English-and-
    # left-to-right statement on every route (`NFR-CONSOLE-07`/`CT-CONSOLE-24`) — the
    # student-text render degrades visibly by naming the limitation, never by refusing
    # a read of student work, and the shell's statement is what makes the non-promise
    # honest console-wide rather than per-render.
    # --- TS-76 (#131), the twelve CT-CONSOLE security, isolation and prohibition cases ----------
    #
    # Keyed per **rendering**, not per case. `TC-CONSOLE-C11` carries three separate renderings
    # (§6.11.19: *"the clause carries three separate renderings and the case asserts each"*) and
    # they belong to three different stories -- (a) to #123, (b) to #125, (c) to #126, which is
    # `FR-CONSOLE-26`'s S1 Packages. `-C12` splits the same way. A single key would hold two
    # renderings outside the gate waiting on a story neither of them needs.
    #
    # So these entries are **node IDs throughout**, never a bare filename: every one of the four
    # files below mixes blockers. That is the trap TS-77 hit with `TC-CONSOLE-C24`, where a
    # file-level entry would have told whoever closed #122 to unmark another story's test.
    #
    # `serve_console` gets its own key rather than riding on `build_console`. The three tests under
    # it bind a real socket or spawn a process, and `require()` reports whichever blocker resolves
    # first -- so a test whose first call is `serve_console` must be registered against
    # `serve_console`, or the gate unmarks it while the thing it actually needs is still missing.
    # The `"#122 serve_console"` entry that stood here is gone because #122 landed:
    # `aeh.console:serve_console` exists, so the kill test and both `-C05` binding cases run
    # in the gate.
    # The `"#123"` entry that stood here is gone because #123 landed: `aeh.console`
    # carries the two blocking screens (S3 inventory, S4 answer keys), every other
    # prompt renders a skip control beside its cost, no route takes a numeric score
    # entry, progress renders at (stage, criterion, judge) with no per-student figure,
    # every grade view carries its provenance footer, the agreement block renders
    # chance-corrected and scoped, and the two queues hold separate routes and counts
    # (the standing shapes answer on the write-audit double, where reads return
    # nothing). All ten `-C07`..`-C12` rows run unmarked inside the gate.
    # #126 builds S1 Packages, S2 Upload, S6 Preflight and S8 Quarantine, and it depends only on
    # #122 -- so it is a **sibling** of #123 and #125 rather than downstream of them. That is
    # exactly why `TC-CONSOLE-C11`(c) has its own key: `FR-CONSOLE-26` is S1's rule and no amount
    # of #123 or #125 landing makes it renderable.
    # Both `"#126"` and the `"#122"` **module** entry that stood here are gone because #122 and
    # #126 landed: `aeh.console` exists with `render_package_catalog` and `render_preflight`, so
    # `TC-CONSOLE-C11`(c) runs in the gate, and the eight module-keyed consumer rows -- the
    # conf step-3 rebinding check, the four TS-74 calibration consumer cases, TS-75's conform
    # C14 console half -- all run too. `render_setup_step` landed at #123, so the rows
    # keyed on it (the `-C07`..`-C12` group and the CT-STATS `m_console` sweeps) run too;
    # `amend_finalized_grade` landed at #125 and `render_submission_text` at #127, so the
    # rows keyed on those landings run too. (`render_review_queue` was
    # #124's and landed, so the row that keyed on it -- the c16 `[m_console]` sweep -- runs
    # too.)
    # --- TS-73 (#121), the twenty-one CT-STATS clause cases -----------------------------------
    #
    # `M-STATS` is four stories -- #115 (the admissible-label filter, the figure, the scoped
    # result), #116 (the MVVP), #117 (compression, surface proxies, routing policy, drift) and
    # #118 (the validation record, the weakest criterion, narrative metrics) -- and the twenty-one
    # cases land across all four plus nine consumer stories. Keyed per story: a single key would
    # hold four fifths of the suite outside the gate until the last of them shipped.
    #
    # **Every symbol below is one the story that owns it introduces, never a constructor.**
    # `build_stats` and `open_stats` are #115's, so a #117 case probing `build_stats` would resolve
    # the moment the filter landed -- and then run against a `compression_check` that did not exist
    # yet and fail with `AttributeError`, which is precisely the failure this registry exists to
    # prevent. So each case probes the member *its* story delivers first and constructs through
    # #115 afterwards; attribution is measured per test, and the thirteen groups below are what the
    # run reports rather than what the plan predicted.
    #
    # The consumer-side rows reuse the per-story console symbols the TS-77 entries above already
    # settled (`render_setup_step` for #123, `amend_finalized_grade` for #125) rather than
    # `render_agreement_block`, which #123 and #125 both touch: `FR-CONSOLE-10`'s scoped rendering
    # and `FR-CONSOLE-24`'s honest absence are two invariants on one renderer, and a shared target
    # would fire #125's rows at #123.
    # The `"#115"` entry that stood here is gone because #115 landed: `aeh.stats` ships
    # `build_stats` -- with `agreement`, `AgreementFigure`, `NoValidationData` and the single
    # admissibility filter (NFR-STATS-04) -- so its registered cases run in the gate unmarked.
    # The `"#116"` entry is gone too: `aeh.stats` ships `run_mvvp` (the MVVP as six
    # separately-reported steps, CT-STATS-07/-08), so its ten registered cases -- the five
    # CT-STATS-07/-08 cases, the c16 sweep's [run_mvvp] row and the C17 M-STATS limb --
    # run in the gate unmarked. The `"#117"` entry is gone too: `aeh.stats` ships the four
    # comparisons -- `compression_check`, `surface_proxies`, `routing_policy_validity` and
    # `drift_check` -- plus the `alerts` surface and the subgroup knob, so its thirteen
    # registered cases run in the gate unmarked. The `"#118"` entry is gone too: `aeh.stats`
    # ships `promote` -- the validation record's writer, with the three separate counters,
    # the weakest criterion per population and the first-class absence message -- plus the
    # figure surface it delivers (`aggregate`, `criterion_override_history`,
    # `narrative_quality`, `operational_signal`, `observability_counters`, and the calib
    # consumers' `criterion_figures`/`describe_revision_gate`), so all sixteen of its
    # registered rows -- the c15 promotion write, the c04 aggregate refusals, the c13
    # weakest, the c14 pair, the c16 sweep's promote row, the c17 export, the c19 counters
    # and blind-sample alert, the c05/c06/c09 records cases -- and the synth c10 promotion
    # consumer run in the gate unmarked. The `open_stats` rung-2
    # cases needed `record_label`'s durable collection route (`data_dir=, label=,
    # cohort_id=`), which landed with #115 in `aeh.review`. The `"#29 stats"`
    # entry is gone too: `aeh.pkg` ships the module-level `validation_for` #29's
    # clause declared (`FR-PKG-09`) and #118's record read needed -- with the
    # administration-keyed `record_validation` shape the consumer calls -- so its
    # one registered case runs in the gate unmarked.
    # `"#31 stats"` is gone because #31 landed: `export_package` answers the validation
    # payload (`weakest_per_population` beside the per-population headline, never an
    # aggregate), and the `m_pkg_export` param of the CT-STATS-20 sweep runs unmarked.
    #
    # `"#91 stats"` is gone because #91 landed: `aeh.agg:describe_agreement` is the
    # module's own disclosure of the figure it produces (CT-STATS-21's M-AGG limb),
    # and the sweep's `m_agg` param runs unmarked.
    #
    # `"#93 stats"` is gone because #93 landed: `aeh.agg:rank_criteria_for_escalation`
    # ranks no-data first and a measured zero by its rate (CT-STATS-09's consumer
    # differential, c09), and the sweep's `m_agg` param runs unmarked.
    #
    # `"#108 stats"` is gone because #108 landed: `aeh.review:rank_queue_items`
    # carries the same `criteria=` form (`CriterionOverrideRank`, no data first,
    # then override rate descending — the mirror of `aeh.agg`), so the sweep's
    # `m_review` param runs unmarked too and both consumers answer c09 the same
    # way.
    # `"#123 stats"` is gone because #123 landed: `render_agreement_block` renders one
    # scoped figure — population and backend named on the line, the band count beside
    # the statistic, the degenerate two-band shape disclosed — so the sweep's
    # `m_console` params run unmarked beside `m_pkg_export` and `m_agg`.
    #
    # The `"#125 stats"` entry that stood here split when #125 landed, and the `-C03`
    # half that rode the conjunction of `render_agreement_block` and `NoValidationData`
    # is gone too because #115 landed the second symbol: the absence-rendering case
    # runs in the gate unmarked.
    # The `"#126 stats"` entry that stood here is gone because #126 landed: `aeh.console`
    # ships `render_preflight`, so `TC-STATS-C12`'s drift consumer runs in the gate reading
    # the real S6 ladder rather than a stand-in.
    # --- TS-70 (#100), the fourteen CT-SYNTH contract cases --------------------------------
    #
    # Four consumer sweeps are written ahead of their consumers, keyed on the symbols
    # those tests actually call -- with the same two keying rules the registry's earlier
    # entries settled:
    #
    # * a *member* of an unlanded story's class is gated through the story's **last**
    #   module-level symbol, because `require()` reports the first blocker it resolves
    #   and a key on the first would unmark a test whose member is still missing (the
    #   `#118` defect, fixed in the TS-72 shape). So C13's stats half rides
    #   `{STATS_MODULE}:promote` (#118's alone) exactly as the shipped `"#118 stats"`
    #   entry does, and C14's conform half rides
    #   `{CONFORM_MODULE}:detect_build_substitution` (#134's alone) exactly as the
    #   shipped `"#134"` entry does -- `build_conformance_suite` is the constructor
    #   *both* conform stories need, so keying on it would fire while #134 was
    #   unstarted.
    # * where one test needs two stories, the kind is `symbols` -- the conjunction: all
    #   of them must resolve before the test may rejoin TEST_CMD (C03 needs a console
    #   AND a grade service; C13 a console AND the narrative-quality story; C14 the
    #   rung-2 stats constructor AND the conform run).
    # (The grade-only rows went at #101's landing: `aeh.grade` ships `open_grade`, so
    # the C05/C08/C09 consumer legs run unmarked; C03 and C13 still wait on the
    # console conjunction.)
    # The `"#100 suppression consumers (C03)"` entry that stood here is gone because
    # #126 landed: `aeh.console:build_console` exists alongside `aeh.grade:open_grade`,
    # so C03's suppression consumer sweep runs in the gate. The `"#100 language consumers
    # (C13)"` and `"#100 promotion consumer (C10)"` entries are gone too because #118
    # landed: `aeh.stats:promote` now resolves, so both halves of C13's conjunction and
    # C10's promotion consumer run in the gate unmarked.
    # The `"#100 comparison consumers (C14)"` entry that stood here is gone because
    # #134 landed: `aeh.conform:detect_build_substitution` exists alongside
    # `aeh.stats:open_stats`, so C14's consumer sweep runs in the gate unmarked. Its
    # M-STATS half needed the scoring surface populated to assert anything, and the
    # seeded stores now collect identical blind labels through the declared #115
    # collection route in the test's own seeding — disclosed in the test docstring.
    # --- TS-72 (#114), the twenty CT-REVIEW clause cases -----------------------------------
    #
    # `M-REVIEW` is four stories: #108 builds the queue, #109 the admission prohibitions and the
    # residual, #110 the label store, #111 the two samples. Attribution below was **measured**,
    # not read off the stories' `Evaluation strategy` lines: a plugin recorded which `require()`
    # fired per test, and the first pass reported #108 for 68 of the 81 -- because every case has
    # to construct a service before it can probe anything.
    #
    # That is exactly the shape of the `#118` defect this registry already carries a fix for. A
    # key on `build_review` resolves the day #108 lands and drops #109/#110/#111's cases out of
    # the gate while they are still failing, now with an `AttributeError` instead of a stated
    # reason. So each case gained a `require_attr` for the member **its own story delivers**, and
    # the key below is the *last* blocker rather than the first.
    #
    # Every target is a name that appears in **no** Interfaces block. §3.15 declares
    # `ReviewService`'s six members, so a key on `blind_sample` or `submit_blind` resolves
    # against a Protocol-only module -- and a key on a *member of the concrete class* never
    # resolves at all if the implementation puts it somewhere else, which leaves a P0 case
    # outside the gate permanently. `build_review`, `write_fields`, `record_label` and
    # `blind_sample_skipped` are this suite's own inventions (declared in
    # `tests/support/review_vocabulary.py`'s docstring) and cannot exist before an implementation
    # does.
    #
    # Four keys are the reviewer's corrections rather than the plugin's: three cases reach the
    # blind flow (#111) or the label store (#110) through a *call* rather than a `require`, which
    # a scan of `require(issue=...)` arguments cannot see. `CT-REVIEW-14` was one test needing two
    # independent stories -- #78 and #68, either of which could land first -- so it is
    # parametrized per consumer and each half carries its own key. And `CT-REVIEW-09`'s
    # transport-layer step reaches a different console symbol from the other three console cases,
    # so it gets its own entry rather than riding on `render_review_queue`.
    #
    # `"#108 review"` is gone because #108 landed (unmarked 2026-09, that story):
    # `aeh.review:build_review` constructs the service and its queue carries the
    # residual triple, the build trace, the groups and the greedy rank-order fill —
    # so the entry's fifteen cases unmark, and with them two orphans whose
    # substance landed with the same story: the CT-REVIEW-02 event-order case
    # (`build_trace` is #108's to provide; its marker came off and its line left
    # the "#111" list below) and the CT-REVIEW-14 rerun case (its binding blocker
    # was `build_review`). Every case below that reaches the samples (#111), the
    # label store (#110) or the write surface (#109) through a `require_attr` that
    # is still absent stays red for its own story, exactly as the keying above
    # intended.
    # `"#109 review"` stood here (`aeh.review:write_fields`, for the eleven cases it gated).
    # #109 landed: `write_fields` is the module-level write set, `admission_query` the
    # reachability plan, `write_audit` the per-write records, and `scores`/`end_session`/
    # `close_run` the residual's read path and its two audited moments — with `labels_for` as
    # the in-memory read the backfill and refusal assertions check. Unmarked 2026-09, that
    # story; the `[judge]`/`[extract]` write-set params unmarked with it (the marker was
    # function-level and shared). One reconciliation at the unmark: the c05 reachability
    # draft's single-routing pin became the landed two-routing admission — the provisional
    # family routes `provisional` and `CT-AGG-07`'s consumer differential makes admitting it
    # load-bearing — recorded in the test's docstring and in `review_vocabulary`.
    # The `#110 review` entry also stood here (`aeh.review:record_label`, ten cases);
    # #110 landed the module-level `record_label`/`labels_for` pair and the service's
    # label store, so its ten cases unmarked and rejoined the gate with this story.
    # The CT-REVIEW-02 event-order case (`c02_blind_minutes_are_subtracted...`)
    # unmarked at #108's landing: `build_trace` is #108's and the reservation step
    # sits in its trace, so the case's binding blocker resolved there. Only the
    # survival case below still waits on #111's sample surface. The `#110 review`
    # entry was removed at #110's landing: `record_label`/`labels_for` and the
    # service's label store are in, and its ten cases rejoined the gate.
    # `"#111 review"` is gone because #111 landed (unmarked 2026-09, that story):
    # `aeh.review:blind_sample_skipped` reports the skip, and with it the whole
    # blind surface is in — `blind_sample`/`submit_blind` (the 15-25 draw over
    # judged criteria), `whole_grade_sample` (the 10-15 auto-accepted grades),
    # `skip_blind_sample` with its one-consequence report, and the `BlindSession`
    # whose `readable_tables()`/`available_data()` are CT-REVIEW-09's probe
    # surface. Its fifteen cases unmarked and rejoined the gate. One
    # reconciliation at the unmark: the CT-REVIEW-08 sweep's fixture was
    # `flagged_population(12)`, which groups nothing by construction — `groups[0]`
    # was an IndexError for any implementation — so the fixture now appends a
    # two-row identical-signature population and the per-item paths select the
    # entries that carry no `members` attribute (a group ranks above items).
    # Recorded in the sweep's docstring. The CT-REVIEW-10 absence case stays red
    # for #115, as the keying above intended; the CT-REVIEW-09 transport step was
    # #124's and unmarked with it.
    # The `"#115 review"` entry that stood here is gone because #115 landed: the four
    # review cases that read M-STATS' figures (c07's bands-not-points, c17's achievable
    # precision, c10's absence reporting, c08's exclusion-with-a-count) run in the gate
    # unmarked.
    # The `"#124 review"` and `"#124 transport review"` entries stood here (`aeh.console:
    # render_review_queue` and `aeh.console:blind_flow_requests` for CT-REVIEW-04's rendering
    # half, CT-REVIEW-19/-20's consumer-language sweeps and CT-REVIEW-09 step 3). #124 landed
    # both symbols, so the five cases unmarked with it -- their clauses are M-REVIEW's but the
    # surfaces are the console's, which is a finding reported on #124's PR.
    # CT-REVIEW-14 intersects M-REVIEW's write set with what each scoring consumer assembles
    # into a prompt. #78 (M-JUDGE) and #68 (M-EXTRACT) are independent, so the case is
    # parametrized and each half was keyed on the story it actually needs -- rather than one
    # test keyed on whichever of the two somebody guessed would land last.
    #
    # The `"#78 review"` entry stood here (`aeh.judge:prompt_fields` for the `[judge]`
    # param). #78 landed it, but the param's BINDING blocker is #109's `write_fields`
    # -- the test resolves it before it reads either consumer -- and the writtenahead
    # marker is function-level, shared with the `[extract]` param. So the `[judge]`
    # half stayed marked with the file and unmarked with #109, below; keying this entry
    # on a symbol that is no longer what blocks it would have fired the gate and sent
    # someone to unmark a test that then fails on `write_fields`.
    #
    # The `"#78 rerun review"` entry stood here too (`aeh.judge:assemble_prompt` for
    # the c14 rerun case): #79 landed the id-keyed door, but the test's BINDING
    # blocker was always #108's `build_review` -- its first require resolves it before
    # `assemble_prompt` is read. #108 landed, and the c14 rerun case unmarked with
    # that story (verified green against the landed queue); the `[judge]` write-set
    # param below stayed marked for #109's `write_fields` and unmarked with it.
    # The "#68 review" entry stood here: `aeh.extract:prompt_fields` landed with #68,
    # so its blocker no longer holds. The `[extract]` param it named stayed marked for
    # #109's `write_fields` (its first require resolves it before it reads either
    # consumer), and the marker was function-level, shared with the `[judge]` param —
    # so both unmarked with the `#109 review` entry, which landed with that story.
    # --- TS-26 (#70), the M-EXTRACT suite ---------------------------------------------------
    #
    # The fourteen TC-EXTRACT cases. Design §3.8 pins the ExtractionRequest /
    # ExtractionResult SHAPES but **no Python names at all** — no Interfaces block, no
    # Protocol — so every name the suite resolves is an invented-and-used-together name
    # declared once in `tests/support/extract_vocabulary.py` (the record_run_start
    # precedent), and the conjunction below is BUILT from that file's
    # `TS26_EXTRACT_SYMBOLS`, so the registry cannot name a symbol the tests stopped
    # using (or vice versa). Keying on any single symbol would resolve early — the
    # Protocol-only trap TS-56/TS-74 documented does not apply here (no Protocol
    # declares these), but the full conjunction is still the honest blocker set: the
    # suite's files use most of the names together.
    #
    # `TC-EXTRACT-06` (deterministic criteria) and TC-EXTRACT-11's enumeration half,
    # TC-EXTRACT-13's cross-check half run GREEN against shipped M-ORCH and carry no
    # marker; they sit inside the marked files whose other cases wait on #68. The
    # second-family case was keyed separately below: #69 owns `FR-EXTRACT-07`'s
    # mechanism (Phase 2) and landed independently of #68.
    # The "#68 extraction suite (TS-26)" entry stood here: its conjunction over
    # `TS26_EXTRACT_SYMBOLS` (built from `tests/support/extract_vocabulary.py`)
    # resolved when #68 landed `aeh.extract`, and the seven suite files it named lost
    # their markers in the same change. What remains keyed of this suite is the one
    # case whose blocker #68 did NOT land — TC-EXTRACT-14 — and the #69
    # second-family entry left with #69.
    # The "#68 TC-EXTRACT-14 purge" entry stood here, keyed on the never-shipped
    # `aeh.stats:promote_cohort`. #880 (FR-STORE-22) re-keyed it to the real surface,
    # `aeh.pipeline:promote_administration` — which ships — so the entry resolved and left
    # with the file's marker; the case now promotes on Skip before it purges.
    # The "#69 second family (TS-26)" entry stood here: its conjunction over the
    # driver plus `second_family_model` resolved when #69 landed the different-family
    # model and the `ExtractionWorker` seam, and the file runs in TEST_CMD again.
    # --- TS-27 (#71), the M-EXTRACT injection-resistance cases ------------------------------
    #
    # Both entries stood here for TS-27. The injection-differential entry
    # (TC-EXTRACT-10, `test_extract_injection_resistance.py`) left with #68: its
    # conjunction over `TS27_EXTRACT_SYMBOLS` resolved when the extract module landed,
    # and the file runs in TEST_CMD again. The band-forcing entry left when #78 landed
    # `aeh.judge`: the conjunction over the judge symbols (`ScoringWorker`,
    # `prompt_fields`) and the extract symbols resolved, `test_judge_band_forcing.py`
    # lost its marker and rejoins the integration tier. Its latent `b.band` band read
    # (the catalog's bands are dict rows) was reconciled in the same change.
    # --- TS-65 (#72), the M-EXTRACT contract cases, C01-C15 ---------------------------------
    #
    # Written ahead of #68 like the TS-26 suite above, but keyed per BLOCKER rather than
    # per story: the contract cases are rung-split, and the rung-3 halves wait on their
    # consumers (#73 verification, #74 signals, #78 assembly, #97 rendering), not on #68.
    # A file that mixes blockers lists its rung-2 nodes under the #68 entry and its
    # rung-3 nodes under the consumer entry (node IDs, the calibration precedent), so
    # every entry names exactly the symbols the tests it covers resolve. Each contract
    # case resolves the full surface first (`require_extract_surface` = the
    # `TS26_EXTRACT_SYMBOLS` conjunction), so every conjunction below is that base plus
    # the consumer symbols — built from the vocabulary and the module constants, like
    # the entries above, so the registry cannot name a symbol the tests stopped using.
    # The "#68 extraction contract suite (TS-65)" entry left when #68 landed
    # `aeh.extract`: the rung-2 contract cases (C01-C09, C11-C13, C08) resolved only
    # the `TS26_EXTRACT_SYMBOLS` conjunction, so their markers came off and they
    # rejoin TEST_CMD. The three consumer-keyed entries below left at the #73/#74
    # landing (`aeh.integ`): their markers came off in the same change, and nothing
    # rung-3 remains keyed in this section.
    # The "#69 extraction contract second family (TS-65)" entry stood here: its
    # conjunction resolved with the same landing, and C10 lost its marker in the
    # same change.
    # The "#73 extraction contract sweep (TS-65)", "#74 extraction contract sweep
    # (TS-65)" and "#73+#74+#78+#97 extraction contract sweep (TS-65)" entries stood
    # here: #73 landed `aeh.integ:verify_span` and #74 the gate (`IntegrityGate`,
    # `IntegritySignals`), completing every conjunction the rung-3 nodes resolved —
    # C07's re-derivation, C09's marker routing, C08's blank routing and the whole
    # C15 sweep — so their markers came off and they rejoin TEST_CMD in the same
    # change.
    # --- TS-20 (#54), the M-SETUP Stage A cases that wait on #51/#52/#53 --------------------
    #
    # `aeh.setup` itself landed with #50 (propose, confirm, the two gates, publish), so
    # nothing here is keyed on the module — the files below run against shipped code
    # up to the member each case actually drives. (The #51 readback entry left with
    # #51: the read back, its two constants and the marker went together.) Every entry
    # is keyed on the §3.6
    # Interface members (`read_back_rubric`, `classify_decomposability`,
    # `propose_dependencies`, `set_grade_policy`) and §3.6 Configuration constants
    # (`SETUP_DEFAULT_BAND_COUNT`, `SETUP_MAGNITUDE_PHRASES`, `SETUP_MAX_CONFIRMATIONS`).
    #
    # **Each entry is a `symbols` conjunction covering its file's FULL blocker set**, so no
    # entry can fire while a sibling symbol the same file needs is still missing — the
    # TC-STORE-15 lesson (a conjunction, never a coin flip), applied at file granularity.
    # Per-test granularity was considered and rejected: each file's cases share one story
    # and one blocker set, so a file-level conjunction is both exact and readable.
    #
    # TC-SETUP-09 and -21 are not this issue's cases (a repetition invariant and a UAT
    # measurement). TC-SETUP-11, -12, -14, -16, -17 and -18 are **deferred, not written
    # ahead**: their oracles turn on storage or surfaces the design does not pin — the
    # panel-depth/auto-acceptance columns (11), an `evidence_type` column that does not
    # exist and no interface member carries (12), the prefix token-counting seam (14), an
    # `evaluation_mode` column that did not exist (16 — **#369 shipped it**: Package
    # migration 11 `pkg_criterion_evaluation_mode`, so that stated ground is spent and
    # TC-SETUP-16 is now writable; it was a deferral rather than a written-ahead entry,
    # so there is no marker to remove, and authoring the case belongs to /write-tests),
    # the cross-story skip sweep whose
    # recorded-default storage is unpinned (17), and calibration-paper intake no surface
    # accepts (18). That is the TC-INGEST-38 precedent; disclosed on the #54 PR.
    # The TC-SETUP-12 deferral left with #232: migration 8 added the column, #51 (PR
    # #216) shipped the write half, and #232 the publish refusal — the case runs in
    # `tests/integration/setup/test_tc_setup_12_evidence_type.py`. It was never a
    # `WRITTEN_AHEAD_BLOCKERS` entry (deferred, not written ahead), so nothing was
    # unmarked; the case is listed here only because this note is where the deferral
    # was recorded.
    # "#52 decomposition" and "#52 dependencies" left with #52: the classifier, the cap
    # constant and the proposal surface landed, and #51's read back (PR #216) supplies
    # the criteria half of the dependencies conjunction — both pending files run green,
    # so their markers and these entries are gone.
    # "#53 policy", "#55 setup time budget", and the #56 C01/C07/C09/C10 entries left
    # with #53 (this issue): set_grade_policy/check_prefix_budget and the staging of the
    # deterministic criteria landed — the policy-pending, UAT and contract files run
    # green, so their markers and these entries are gone.
    # "#56 C04 classification" and "#56 C05 panel depth" left with #52: the
    # classifier landed and the file runs green against it (C05's read-back half
    # was already green with #51) — markers and entries gone.
    # "#56 C06 bands" left with #51 (PR #216): the read back and its two constants
    # landed, and the file's descriptor half runs green against them — the rebase
    # check the suite's issue names.
    # "#56 C08 dependencies" left with #52: the proposal surface landed and #51's read
    # back supplies the criteria it attaches to — the file runs green, marker and
    # entry gone.
    # "#56 C13 confirmation cap" left with #52: the classifier and the cap constant
    # landed and the file runs green against them — marker and entry gone.
    # "#56 C15 consumer sweep" left with #137: the last of its conjunction landed (aeh.calib
    # completed `read_back_rubric` + the three consumer modules), and the sweep runs green
    # against all of them — marker and entry gone. Note the entry also exposed a gate defect,
    # fixed here: a bare module path as a `symbols` limb (no `:`) never resolved, because
    # `"".split(".")` is `[""]` and `getattr(module, "")` is None — the conjunction could
    # not have fired its own gate even once every limb landed.
    # --- TS-22 (issue #63), the M-ORCH cases written ahead of their stories ---------------
    #
    # #57 shipped the ledger slice (work units, `compute_work_id`, enumeration), so these
    # are keyed on the *symbols* the later stories owe, not on the module.
    # The #59 entries (TC-ORCH-25, TC-ORCH-06/07/08) were dropped when #59 landed:
    # `SWEEP1_ADMITTED_INGEST_STATUSES` and the two-sweep dispatch order are in.
    # The three #62 entries (TC-ORCH-22, TC-ORCH-23/RES-11/13, TC-ORCH-31) were
    # dropped when #62 landed: `Orchestrator.progress` and `record_run_metrics`
    # shipped as declared.
    # --- TS-24 (issue #65), the resume/lease-expiry/taxonomy cases written ahead -------
    #
    # #57 (argument-free resume) and #58 (lease, sweeper, fail/complete taxonomy) shipped,
    # so the GREEN cases (TC-ORCH-04/18, RES-04/05/12/15) run unmarked. These four entries
    # key the cases the later stories owe, on the §3.7 Protocol members those stories must
    # add to the concrete class.
    # `#97 TS-24 synthesis boundary (RES-07)` — DROPPED at #97's landing: the invented
    # `aeh.synth:synthesize` entry point landed as `synthesize(store, provider,
    # model_ref, run_id, *, submission_id)` and the case is unmarked (the reconciliation
    # is disclosed in the test module's docstring).
    # --- TS-28 (#75), the M-INTEG span-verification and integrity-signal cases ------------
    #
    # M-INTEG is two implementation stories: #73 (`verify_span`, fail-closed) and #74
    # (signals, routing, the restricted write set), and the cases split on that seam.
    #
    # All four entries this section once carried left at the #73/#74 landing:
    # `verify_span` shipped as the invented module-level function (the `#65`
    # `aeh.synth:synthesize` precedent — the rung-0 cases need no construction),
    # `IntegrityGate` landed with the retry ladder, `IntegritySignals` with the
    # routing and the write set, and `ALERT_SPAN_VERIFICATION_FAILURES` as declared —
    # so every TS-28 file is unmarked and nothing is keyed here.
    # --- TS-66 (#77), the fifteen CT-INTEG clause cases ------------------------------------
    #
    # One entry per blocker shape, not per case: the clause cases share the #75-reconciled
    # M-INTEG seam (`verify_span`, `IntegrityGate`, `IntegritySignals`, the alert and rate
    # constants) and the #76-reconciled M-AGG surface (`aggregate`, `AGG_AUTO_THRESHOLD_
    # ATOMIC`), so the conjunctions group by what makes a file runnable. No new M-INTEG
    # name is minted for TS-66 — the two knobs CT-INTEG-13 names (INTEG_OCR_CONF_FLOOR,
    # INTEG_DESCRIBED_EVIDENCE_ROUTES) ride env like the #75 disable switch, and the
    # disclosure tables in the files carry the details. The #73/#74-only entries
    # (C01, C04, C05, C06, C10-C14) left when M-INTEG landed; the entries that remain
    # are exactly the ones whose conjunctions still name the M-AGG surface (#92).
    # The "#92 IntegritySignals+aggregate+threshold (TS-66 C02 None-is-not-False)",
    # "#92 IntegrityGate+IntegritySignals+aggregate (TS-66 C03 fail-closed)", "#74
    # ... (TS-66 C04 write surface)", "#74+#68 both module files (TS-66 C05
    # structural independence)", "#74 IntegrityGate (TS-66 C06 byte-exact
    # rejection, nothing scores)", "#92 gate+signals+aggregate+threshold (TS-66 C07
    # empty evidence routes)", "(TS-66 C08 sufficiency is an extraction problem)"
    # and "(TS-66 C09 OCR intersection and cap)" entries stood here: M-INTEG landed
    # the gate and the signals, #92's landing (merged alongside) supplied
    # `aeh.agg:aggregate` and `AGG_AUTO_THRESHOLD_ATOMIC`, so C02-C09's conjunctions
    # resolved and their files rejoined TEST_CMD in the same change.
    # --- TS-23 (issue #64), the escalation / breaker / random-arm / cost-ceiling cases -----
    #
    # #60's six entries (the breaker, the budget, the plan, the sampler, the enqueue's
    # atomicity and the arm's enumeration mechanism) resolved at that landing — the
    # declared interface names shipped as declared. The estimator is #62's, the policy
    # function itself is M-AGG's (#95), and the cost-ceiling pause is #61's. Every
    # remaining invented name is declared in its test module's docstring with its
    # reconciling story — the `record_run_metrics` precedent: the design pins the
    # semantics and the constants but no function names, so the tests invent and use
    # them together. The #62 entry (TC-ORCH-27) was dropped when #62 landed:
    # `estimated_completion_seconds` shipped as declared. The policy-purity entry
    # (TC-ORCH-32, keyed on `aeh.agg:should_escalate` — the member, not the module)
    # was dropped when #93 landed the function.
    # --- TS-29 (#76), the M-INTEG adversarial forgery cases --------------------------------
    #
    # The "#76 forged evidence (TC-INTEG-13, ADV-01, ADV-03)" entry stood here: a
    # `symbols` conjunction over the file's full blocker set — `verify_span`,
    # `IntegrityGate`, `IntegritySignals` (all M-INTEG's), plus M-AGG's `aggregate`
    # and `AGG_AUTO_THRESHOLD_ATOMIC` (#92). M-INTEG landed the first three, #92's
    # landing (merged alongside) supplied the last two, the conjunction resolved, and
    # the file rejoined TEST_CMD in the same change — its consumer doubles reconciled
    # to the landed M-AGG shape (a verdict carries `.ordinal`, a criterion carries
    # band rows, and the score rows read from the cohort tier where
    # `criterion_score` ships).
    # --- TS-25 (issue #66), dispatch isolation, progress granularity, run metrics ---
    #
    # Two of the eight cases run GREEN against shipped code and carry no marker:
    # TC-ORCH-30 (tests/integration/orch/test_perf_scheduling_overhead.py — the
    # scheduling path #59 shipped holds the budget) and TC-ORCH-33's lease/
    # complete half (tests/integration/orch/test_ledger_capacity.py). Five
    # entries have dropped as their surfaces landed: TC-ORCH-26/24/35 and
    # TC-ORCH-33's progress half at #62 (`Orchestrator.progress`,
    # `ProgressReport` and `record_run_metrics` shipped as declared), and
    # TC-ORCH-19/ADV-04 below. `record_run_metrics` is #65's
    # invented-and-reserved name, claimed by TS-25's own file; the #65 entry
    # above keeps its conjunction for ITS file untouched.
    #
    # The "#66 TS-25 one-submission isolation (TC-ORCH-19, ADV-04)" entry stood
    # here: its conjunction over `Orchestrator.progress` + the M-JUDGE
    # assembler/validator resolved when #62 landed the dispatch's
    # assembled-request seam (`FR-ORCH-20` — what crosses the call seam is the
    # stage's closed request, never the ledger row, so the corpus half captures
    # `ScoringRequest`/`ExtractionRequest`) and #80/#81 landed
    # `ScoringWorker.assemble` and `assert_isolated`;
    # `test_one_submission_per_request.py` lost its marker and rejoined the
    # integration tier.
    # "#66 TS-25 alert rules (TC-ORCH-36)" left with #370: `evaluate_alerts` landed
    # (`FR-ORCH-32`), so the invented-and-disclosed name is a real surface and the file
    # runs unmarked. The reconciliation the entry anticipated ("if the observability story
    # ships another name, the rename here and in the test module is one line") came due on
    # the SIGNATURE rather than the name: the file assumed flat per-condition scalars,
    # `FR-ORCH-32` ships structured run state, and the file's own header names that as the
    # owning story's to settle. Its `_fired` adapter does the mapping; all eight oracles
    # are untouched.
    # --- TS-30 (#82), the M-JUDGE judgment-isolation suite -----------------------------------
    #
    # Two files, one per owning story of the surface they resolve. The isolation
    # file is pure rung 0 and waited on #78's worker/request pair; the numeral file
    # renders through #78's worker AND #79's version-pinned template, so its key is
    # a conjunction over both stories' symbols (the "#71" precedent: the render
    # alone does not make the case runnable). The symbol tuples live in
    # `tests/support/judge_vocabulary.py` — the single bet the two suites share;
    # that module imports nothing from here, so the key import is acyclic.
    #
    # The "#78 scoring isolation (TS-30)" entry stood here: its conjunction over
    # `TS30_JUDGE_SYMBOLS` resolved when #78 landed `aeh.judge`, and
    # `test_scoring_isolation.py` lost its marker and rejoined the fast tier. The
    # vocabulary's `TS30_JUDGE_SYMBOLS` tuple stays in `judge_vocabulary.py` — the
    # "#79" entry's conjunction below was built from the sibling tuple, and the
    # shared bet is the two suites'.
    #
    # The "#79 judge prompt (TS-30)" entry stood here: its conjunction over
    # `TS30_PROMPT_SYMBOLS` (plus the extract leg the numeral file's world runs)
    # resolved when #79 landed `JUDGE_PROMPT_TEMPLATE_V` and the template it pins,
    # and `test_no_numerals_in_judge_prompt.py` lost its marker and rejoined the
    # fast tier. The vocabulary's `TS30_PROMPT_SYMBOLS` tuple stays in
    # `judge_vocabulary.py` — the settled bet is the suites' record of what they
    # resolve, even with no registry entry left to build from it.
    # --- TS-37 (issue #99), the M-SYNTH two-level synthesis and score-claim cases -----
    #
    # The design declares no M-SYNTH Protocol (grep of detailed-design.md for an
    # Interfaces block returns nothing), so every key was an
    # invented-and-disclosed name — settled in `tests/support/synth_vocabulary.py`
    # (the extract_vocabulary precedent), one rename there per reconciled symbol.
    # Ownership followed the stories' acceptance criteria: #97 shipped the two-level
    # boundary, the request types, the completeness gate, the narrative schema and
    # the report; #98 shipped the score-claim prohibition (the check and the
    # configured pattern list) and the evidence anchoring. The "#97" entries were
    # DROPPED at #97's landing; the "#98 score-claim check (TC-SYNTH-04)",
    # "#97+#98 stored narratives (TC-SYNTH-05/06)" and "#98 ADV-11 attack (ADV-11)"
    # entries stood here until #98 landed `has_score_claim` and
    # `SYNTH_SCORE_CLAIM_PATTERNS` — their three files unmarked and rejoined the
    # gate green on the landed surface (the TC-SYNTH-11 purge case never carried a
    # marker: its worker-half resolved at #97).
    # --- TS-39 (#106), the M-GRADE revisions/amendment/rollup/export suite -------------------
    #
    # Five files, five entries (the observability pair below is one conjunction entry, not
    # two, for the reason its comment gives). Every key is an **invented-and-disclosed**
    # name — the `aeh.orch:evaluate_alerts` / `export_grade_artifacts` precedent: a name
    # neither design document declares (checked: zero occurrences in both), that the test
    # calls and the landing reconciles; a different name at the landing is one rename here
    # and in the test module.
    #
    # Why not the obvious names: `ClassRollup`, `rollup`, `criterion_stats` and
    # `GradingService.export` are §3.14-declared Protocol surface, and `class_rollup` /
    # `export` already SHIPPED with #101 — keying on a landed name fires this gate
    # immediately (the resolved-`"#2"`/`"#37"` doctrine), and keying on a Protocol name
    # resolves the gate against exactly the un-separated, findings-less, figures-less
    # shapes the cases exist to refuse. Why not `criterion_figures`: #118/M-STATS already
    # reserves that name for its analytical read (its entry above); M-GRADE's producer is
    # a different surface from M-STATS's analytical export (`CT-GRADE-13` names the
    # consumer obligation the other way), so `criterion_band_figures` is the producer's
    # own bet. The #101 carry-forwards this suite owns are keyed nowhere on purpose —
    # amendment-replay idempotence is GREEN against shipped code
    # (`tests/integration/grade/test_recompute_idempotence.py`), and scaled-interval
    # composition is disclosed in the PR, not a case in the table.
    # The three `"#104 ..."` entries that stood here (TC-GRADE-14/15/16) are gone:
    # #104 landed `criterion_band_figures`, `separated_rollup` and `rollup_findings`
    # in the same PR that unmarked their cases. #103's two entries (TC-GRADE-23,
    # TC-GRADE-24) are gone the same way: #103 landed `enforce_ledger_append_only`
    # and the `record_grade_signals`/`evaluate_grade_alerts` conjunction, and both
    # files unmarked and rejoined the gate green.
    # --- TS-71 (#107), the M-GRADE contract suite's unlanded consumer surfaces ---------------
    #
    # The nineteen CT-GRADE clauses are nearly all green against the landed M-GRADE;
    # the limbs below wait on consumer surfaces the clause NAMES but no module yet
    # ships. Each key is an **invented-and-disclosed** name (the
    # `aeh.orch:evaluate_alerts` precedent above): a name neither design document
    # declares, that the test calls and the landing reconciles; a different name at
    # the landing is one rename here and in the test module.
    #
    # C04/C05/C13/C19's console limbs: `CT-GRADE-04` requires consumers to render coverage
    # alongside the grade, `CT-GRADE-05` requires no consumer to render a null
    # grade as a blank that reads as "fine", `CT-GRADE-13` requires the rendered
    # criterion figures to present a null as not-applicable rather than a zero
    # reading as perfect agreement, and `CT-GRADE-19` requires the rendered
    # boundary-risk language to read as "could cross", never "likely to cross".
    # Landed at #127: `aeh.console:render_grade_coverage` ships the single-submission
    # render — grade line, the five coverage counters, the boundary flag's "could
    # cross" sentence, and per-criterion figures with a deterministic criterion's
    # null figure presented as not-applicable — and the rollup screen's grade rows
    # render through the same presentation helpers, so all four limbs run unmarked
    # and this entry is gone. C15's run-start limb remains (M-ORCH's refusal).
    # C15's run-start limb left with #354: `create_run` now calls
    # `aeh.orch:validate_grade_policy` (FR-ORCH-31) before the run insert, so the
    # ghost-criterion policy dies at run start and the case runs unmarked.
    # --- TS-42 (#119), the TC-STATS admissible-label and hand-reference suite ---------------
    #
    # #119 is a TEST issue over the landed M-STATS surface, and most of its cases run
    # green against the shipped module. Two probe surfaces the module has not got, and
    # those are plan-literal red tests carrying the marker:
    #
    # * `TC-STATS-04` row 7's console half: below `STATS_MIN_N_FOR_HEADLINE` the rendered
    #   headline carries "too few to draw conclusions from" — HLD §11.5's S12 mock renders
    #   exactly that at n = 15. `render_agreement_block` renders the number, the size, the
    #   scope and the degeneracy disclosure today and no qualifier: the knob is declared
    #   (`aeh.stats:STATS_MIN_N_FOR_HEADLINE`, pinned by `TC-STATS-C20`), the vocabulary
    #   declares the exact string (`TOO_FEW_QUALIFIER`), and the rendering itself is the
    #   unlanded half. Keyed on the constant the rendering must carry, because the gap is a
    #   behaviour, not a missing symbol: the landing either imports that name into the
    #   console's own namespace or re-keys this entry — the `#148 judge_signals`
    #   invented-and-used-together pattern, with the invention recorded here rather than
    #   left for whoever closes the behaviour to rediscover.
    # --- The seven cases red after landing TS-49/TS-53/TS-54 (#130, #146, #147) --------------
    #
    # Merging the stacked PRs #336, #338 and #339 onto main surfaced seven cases whose code
    # gaps the design gap analysis recorded (GAP-05, GAP-22, GAP-23, GAP-24) and
    # `docs/design/fix_gaps_detailed_design_plan.md` designs away. None needs a
    # specification change (gap_fix_test_plan.md §5.0); each waits on one implementing story.
    #
    # #366 builds the real `ThreadingHTTPServer` and resolves profile and bind from the
    # environment. Keyed on the deletion of `_CHILD_SCRIPT` — FR-CONSOLE-33 names it in those
    # words ("`_CHILD_SCRIPT` is deleted"), and it is the child-process console the real
    # server replaces, so the probe passes exactly when the in-process server has landed.
    # (It was keyed on `src/aeh/console_assets/console.css` until #358 packaged that file;
    # the stylesheet is now present and no longer discriminates.)
    # #367 moves the screens onto their services and stops swallowing schema errors; keyed on
    # the error FR-CONSOLE-37 names.
    # PERF-06 stays written-ahead, RE-KEYED. #363 shipped `StoreExtractionView`, the symbol
    # this entry used to name — but PERF-06 drives the gate through `LedgerEvidenceView`, the
    # test double (`test_perf_06_...:35-38`), so the view #363 published is not in this case's
    # path at all and landing it could not have moved the measurement. The original key was
    # simply wrong.
    #
    # Measured on #363's branch rather than assumed, at cohort 60: main 3.27% of run wall clock,
    # branch 3.67% — both against a 1% budget, a ~3.7x gap. The profile says why, and it is not
    # an index: ~27.5 `execute`s per `verify` at ~0.1 ms each, of which `_emit_metrics` is 0.694 s
    # of the gate's 2.127 s. #363's `verdict.work_id` index is a real improvement (the double's
    # verdict reads went 5.61 s -> 2.08 s) and still leaves the gap.
    #
    # So the blocker is the module's write surface — batching `verify`'s statements so a cell
    # costs a few transactions rather than eight. That is a redesign touching `CT-INTEG-04`'s
    # pinned write set, the SEC-15 census and `_record_routed`'s after-the-routing ordering, so
    # it is its own story, and this entry is keyed on the symbol that work would introduce.
    # Disclosed on #363.
    # #363's PERF-06 entry is gone: the case PASSES at its own scale. The blocker was keyed
    # on `aeh.integ:CellWriteBatch` after a cohort-60 drive read 3.27-3.67% against the 1%
    # budget. Measured where NFR-INTEG-01's acceptance form lives — PERF-06's full-scale run —
    # the gate is 27.258 s of 3626.70 s over 8184 verify calls: 0.7516%. The share is a ratio
    # over the whole run, so the small-cohort reading was the denominator, not the gate.
    # Batching remains worth doing (#432, unscheduled), but it does not gate this case.
    # --- TS-103 (#397), switching harness profiles by environment variable -----------------
    #
    # #352 landed the `M-CONF` helpers (`effective_config`, `select_profile_config`,
    # `resume_profile_conflict`, the banner), so TC-CONF-20/21's rung-0 cases run in the gate
    # unmarked. What stays red is every entry point that must call them: `recover` and
    # `python -m aeh` (#365, which creates `aeh.pipeline`'s `recover`/`main`) and the served
    # console (#366). Keyed on those stories, not on #352 — #352's symbols already resolve.
    # A conjunction, since the run arms need `main` and the recover arms `recover`, both #365's.
    # The "#365 TS-103 recover and python -m aeh honour a profile switch" entry left with
    # #365: `recover` and `main` both landed, so the six run/recover arms rejoined the
    # gate. The `serve_console` arm stays keyed to #366, which is still open.
    # Same target as the #366 entry above, and re-keyed with it: nothing before the
    # in-process server can make a served console answer.
    # --- TS-100 (#394), the MVVP measurement drivers (Phase 2) ------------------------------
    #
    # The "#374 TS-100" conjunction over both drivers is gone because #374 landed:
    # `aeh.stats:measure_position_bias` and `aeh.stats:measure_self_agreement` both exist,
    # and TC-STATS-28's two cases run unmarked against them. A resolved blocker left in
    # this dict fails the gate test by design.
    # --- TS-87 (#381), workers: taxonomy, verdicts_for, persisted latency and assessment ----
    #
    # "#353 TS-87 provider taxonomy errors are not strikes" left with #353: both workers
    # re-raise the three taxonomy classes before the strike path — TC-EXTRACT-16's and
    # TC-JUDGE-26's taxonomy arms and TC-EXTRACT-08's variant run green, markers gone.
    # "#361 TS-87 ..." (four pieces: verdicts_for, the verdict assessment/latency columns, the
    # evidence latency column, the violation rows) left with #361 — TC-JUDGE-25/27/28 and
    # TC-EXTRACT-18 run green, markers gone.
    # --- TS-101 (#395), the persisted dual-scored roster ------------------------------------
    #
    # #375 adds `register_dual_scored_roster` (Phase 3): the roster is built from the R0 run's
    # run-scoped score rows, persisted to `calib_roster`, and read back after a restart. One
    # new name, so the probe is the symbol; both cases fail at it until #375 lands.
    # #375 landed `register_dual_scored_roster`: the roster is built from the R0 run's
    # run-scoped score rows, persisted to `calib_roster` (Tier D migration 11) and read back
    # after a restart. TC-CALIB-20 and TC-CALIB-C17 run unmarked against it, markers gone.
    # --- TS-88 (#382), run-scoped scores: writer, migration, deterministic and grade reads ---
    #
    # --- TS-84 (#378), M-PIPE recovery ------------------------------------------------------
    #
    # Keyed to #365, which builds `recover`, by SYMBOL rather than by module: `aeh.pipeline`
    # itself arrives with #364, and a module-kind probe would fire the gate for these cases on
    # the day the module lands rather than on the day `recover` does.
    #
    # TC-PIPE-08/11/12 and TC-SMOKE-12 are blocked on F-DEV-PIPE. The
    # "#365 TS-84 M-PIPE recover (TC-PIPE-07 arms a, b, d)" entry left with #365:
    # `aeh.pipeline:recover` landed, so its three arms lost the marker and rejoined
    # the gate. Arm (c), the review-window regrade, was never in the entry; it has now
    # landed green with #378's decided rule (recovery does not touch the window).
    # --- TS-151 (#640), the delta's Requires pairwise cases (the SPA side) -------------------
    #
    # The "#640 TC-REQ-128" entry left here when its case's premise was reworked: the
    # run-start screen is resume-only by design, so the case now drives the confirmed
    # resume against `aeh run` continuing the same stored run (see the test file's
    # docstring) and runs unmarked — #635/#638's wording it waited on has shipped.
    # --- TS-82 (#155), the blast-radius rule ------------------------------------------------
    #
    # `harness.blast_radius` is the command test plan 4.7 and 6.12 name, and no story in the
    # backlog builds it yet. TC-BLAST-01 calls it and TC-BLAST-02 reads its exemption list.
    "#155 harness.blast_radius (TS-82, no implementing story yet)": (
        "module",
        "harness.blast_radius",
        (
            "tests/contract/blast/test_tc_blast_rule.py::test_tc_blast_01_the_selection_for_each_module_equals_its_section_6_12_row",
            "tests/contract/blast/test_tc_blast_rule.py::test_tc_blast_02_every_double_for_a_contracted_module_runs_its_clause_suite",
        ),
    ),
    # TC-BLAST-03 waits on no module: it is red on the gate script itself. Keyed on the script's
    # own behaviour, so the notice fires when `--contracts-only` passes the real pair, the first
    # of its three halves to need a script change. The other two halves (a removed case row
    # still reading as traced, and CI wiring) are re-checked at that moment, not proven then.
    # "#497 Jev confidence is the engine's own (TS-123)" left with #497: the fixture double gives
    # a Noul its own value and refuses a confidence-less Jev Score, the probe
    # that keyed this entry was deleted with it, and TS-123's arms run green.
    # "#498 JevOpenRouterProvider through the TypeSafe SDK (TS-124)" left with #498: the provider
    # sends through the SDK, the probe that keyed the entry was deleted with it, and the TS-124
    # (#500) and TS-125 (#501) arms run green.
    # --- TS-134 (#545), M-PIPE close-out ---------------------------------------------------
    #
    # Keyed `command` on the written-ahead tests themselves: each blocker is a behaviour of
    # code that already exists, so the only honest signal is the case going green.
    # "#525 TS-134 TC-PIPE-20(a') the baseline writer reaches the run's version" left with
    # #525's fix: decision (a) makes a baseline append the one admitted write on a published
    # version, and the arm runs green against the live triggers.
    # "#523 TS-134 TC-PIPE-22 an MCQ-only paper is narrated" left with #523's fix: the
    # worker's MC-only branch narrates a multiple-choice-only submission from its scored
    # deterministic results by template, with no model call, so the case rejoined the gate.
    # "#524 TS-134 TC-PIPE-23 even panel after quarantine" left with #524's fix: the run no
    # longer completes around a cell awaiting aggregation, the refused row stands on the odd
    # panel, and the quarantine count is the ledger's, so the three arms rejoined the gate.
    # "#454 TS-139 TC-REQ-126 promote's verdict under the run's key" left with #454's fix:
    # the verdict is filed under the run's key and validation_for returns it.
    # "unowned: a unit's roster name reaches no request (TS-129 SEC-19)" left with #593's
    # fix: assembly now replaces the name in every evidence span, not only the transcript.
    # "unowned: synthesis calls pass the governor (TS-93 TC-PIPE-C06)" left with #596's fix.
    # "unowned: a deterministic fault pauses the run (TS-83 TC-PIPE-02)" left with #594's fix.
    # "unowned: the aggregate fault detail names the cell (TS-83 TC-PIPE-13)" left with #595's fix.
    # "unowned: S7 shows the pause reason (TS-97 TC-REQ-99)" left with #602's fix.
    # "unowned: S2 and S3 say they cannot read, never an absence (TS-96 TC-CONSOLE-C28)" left with #599/#600's fix.
    # "unowned: S3 shows the proposed inventory as editable rows (TS-91 TC-CONSOLE-45)" left with #599's fix.
    # "unowned: the blind-flow plan names no removed table (TS-91 TC-CONSOLE-45)" left with #601's fix.
    # "unowned: a console review accept records a label (TS-91 TC-CONSOLE-44 row 8)" left with #598's fix.
    # "#597 TS-99 PERF-11 composition adds at most 0.25 ms per unit" left with #597's fix:
    # the readiness decision runs in SQL, the aggregate hook's per-pass run-wide count reads
    # are folded into one ready read, the gate's evidence read is indexed (Cohort 34), and
    # PERF-11 runs as the budget + no-growth guard with its `writtenahead` marker off.
    # "#620 TS-143 name-primary V3 matching, roster names, Cohort 33" left with #620's fix.
    # A keep-both merge re-added the entry (the same artifact #626's entry hit); with #620
    # merged and its two cases running unmarked, the re-added entry only fires the gate.
    # "#636 TS-150 M-HELP manuals and grounded Q&A" left with #636's fix: the assistant, the
    # manuals library and the route reads exist, so the TC-HELP cases dropped their markers.
    "#155 check_traceability --contracts-only passes the real pair (TS-82)": (
        "command",
        "python .claude/skills/create-test-plan/scripts/check_traceability.py "
        "--design docs/design/detailed-design.md --plan docs/design/test-plan.md "
        "--contracts-only --quiet",
        ("tests/contract/blast/test_tc_blast_rule.py::test_tc_blast_03_the_contracts_only_gate_fails_a_lost_clause_case_and_ci_runs_it",),
    ),
    # --- TS-142 (#617/#618), the live OpenRouter acceptance ------------------------------------
    #
    # The "#618 TS-142 TC-CONFORM-17/18/C17 + TC-CONFORM-04 OpenRouter arm (live acceptance)"
    # entry left with #618: `aeh.conform:run_live_acceptance` landed, and the TS-142 cases
    # lost the marker and rejoined the gate (they stay `live`/nightly, so TEST_CMD still
    # never selects them).
    # --- TS-145 (#623), M-SETUP rubric-method flows and the general derivation gate --------
    #
    # #624 builds them; the design names no Python surface, so the key is on all six members
    # INVENTED in `tests/support/setup_rubric_methods.py` (the one file naming the
    # assumed surface). If #624 lands other names this key never fires: re-point that file
    # and this key together.
    "#624 TS-145 general derivation read-back and evidence-sum builder (TC-SETUP-24/25, C17)": (
        "symbols",
        "aeh.setup:SetupService.derive_general_bands,aeh.setup:SetupService.derivation_card,"
        "aeh.setup:SetupService.confirm_general_derivation,"
        "aeh.setup:SetupService.build_evidence_sum,aeh.setup:SetupService.edit_aspect_descriptor,"
        "aeh.setup:SetupService.confirm_evidence_sum",
        (
            "tests/integration/setup/test_tc_setup_24_25_rubric_methods.py",
            "tests/contract/setup/test_ct_setup_c17_general_derivation_gate.py",
        ),
    ),
    # --- #639, the SPA cases (TC-UI-01..07, TC-UI-C01..C06, PERF-19, TC-CONSOLE-40/41 re-pointed) --
    #
    # The layout is invented in `tests/support/spa.py` (the design declares no M-UI interface).
    # #634's entry (the committed bundle, keyed `path` on its index.html) was dropped when #634
    # landed and the bundle was committed; its cases were re-checked green unmarked at the drop.
    #
    # #635 and #638 delivered no Python name and no new file whose path the design fixes, and a
    # `command` running their browser cases would launch a browser on every fast-tier run and read
    # an E6 *skip* (exit 0) as "resolved". So the entry was keyed on a millisecond static probe
    # over the bundle for the wording the story is the first to ship, quoted from the design.
    # The tradeoff, stated: if
    # an earlier story ships the phrase, the entry fires before the story lands — re-check the
    # cases green before unmarking, never unmark on the notice alone.
    #
    # #635's entry (the recovery text) was dropped when #635 landed; its cases were re-checked
    # green unmarked at the drop. #638's entry (the bundle probe for FR-UI-06's answers-only
    # affordance) was dropped when #638 landed and the bundle carried the wording; its case
    # was re-checked green unmarked at the drop.
    # --- TS-140 (#613), packaging flips + the operator-doc sweep ----------------------------
    #
    # #614's entry (the four standard dependencies, extras retired, operator docs reduced) was
    # dropped when #614 landed. #634's entry (the SPA-bundle arms: the package-data glob must
    # reach the bundle and the clean venv must carry it; TC-PIPE-12's clean-venv case rode on
    # the fast static arm because it is `slow` — a real venv and a real `pip install`) was
    # dropped when #634 landed and the bundle was committed; its cases were re-checked green
    # unmarked at the drop.
    # --- TS-147 (#628), M-CONSOLE's JSON API and same-origin SPA (FR-CONSOLE-45) ------------
    #
    # The names are `tests/support/console_api_vocabulary.py`'s. #629 landed the route table,
    # the bundle path and the `spa_dir=` seam, and its entry was dropped with its markers.
    # #634's entry (the shipped-bundle arm, keyed on the built SPA's existence at the
    # package-data path — #629's own criterion: "the bundle itself arrives with #634") was
    # dropped when #634 landed and the bundle was committed; the arm was re-checked green
    # unmarked at the drop.
    # --- TS-144 (#621), M-PKG rubric methods ----------------------------------------------
    #
    # The "#627 aeh package export" entry left with #627: the export command landed, and the
    # two round-trip arms of `test_tc_pkg_37_export_round_trip.py` run green unmarked — the
    # fixture differential, the shipped-sample round trip and the build guard all pass.
    # --- TS-148 (#633), console coverage: parity census, roster editor, run start, exports --
    #
    # The names are invented in `tests/support/console_api_vocabulary.py` (TS-148 section): each
    # key probes the route-table label or inventory name its story is asked to add, so a rename
    # there moves the key with it. The `_control_` cases in these files are not marked (green).
    #
    # The "#632 TS-148 TC-CONSOLE-54 the CLI/console parity census" entry left with #632: the
    # inventory landed (`aeh.console.parity`, plus the `recover runs` and `add students` control
    # rows its teacher-operations arm required), and the two census cases run green unmarked.
    # The census's failure path is live in the fast tier: a future `aeh` subcommand without a
    # console path or a debugging-only reason fails `TEST_CMD` until someone decides.
    # --- TS-152 (#641), TC-E2E-06 + UAT-13 ------------------------------------------------
    #
    # The journey needs seven blockers, none of which is alone sufficient: the committed
    # bundle (#634), the bundle's lifecycle-screen wording (#635), the Q&A wording (#638),
    # the help module (#636), the live-acceptance entry point (#618), the rubric-method
    # read-backs (#624) and the console reads (#631). A single key on any one of them
    # would fire while the journey is still blocked on the rest, so this is one `command`
    # probe that resolves only when EVERY limb does — the same limbs the test's own
    # `_gates()` re-checks at unmarking time, each naming its issue there.
    # #641 does NOT depend on all seven: they are its disclosed prerequisites (PR body).
    "#641 TS-152 TC-E2E-06 the teacher's-day journey + UAT-13 walkthrough": (
        "command",
        "python -c \"import sys, pathlib; sys.path.insert(0, 'src');"
        "import aeh.console as c; from aeh.console import SPA_BUNDLE_DIR;"
        "ok = (SPA_BUNDLE_DIR / 'index.html').is_file();"
        "text = (SPA_BUNDLE_DIR / 'index.html').read_text(encoding='utf-8') if ok else '';"
        "ok = ok and 'check that the console service is running' in text"
        " and 'does not operate the system' in text;"
        "import aeh.conform; ok = ok and hasattr(aeh.conform, 'run_live_acceptance');"
        "import aeh.help; ok = ok and hasattr(aeh.help, 'HelpAssistant');"
        "import aeh.setup;"
        "ok = ok and all(hasattr(aeh.setup.SetupService, m) for m in"
        " ('derive_general_bands', 'derivation_card', 'confirm_general_derivation',"
        "  'build_evidence_sum', 'set_aspect_descriptor', 'confirm_evidence_sum'));"
        "reads = {getattr(r, 'read', None) for r in c.API_ROUTES};"
        "ok = ok and {'run start preview', 'results export'} <= reads;"
        "raise SystemExit(0 if ok else 1)\"",
        (
            "tests/browser/spa/test_tc_e2e_06_teachers_day.py::test_tc_e2e_06_teachers_day_journey",
        ),
    ),
# --- TS-166 (#699), the pairwise Requires cases (M-CONF, M-PROV, M-PKG) ----------------
    #
    # Three cases, three keys, each on the surface whose landing makes that ONE case runnable
    # and non-vacuous — the doctrine: which single blocker, resolved, turns the red into a run.
    #
    # TC-REQ-134 asserts M-CONF's `panel_for_profile` clause itself (CT-CONF-23: ordered
    # panel-then-escalation chain, de-duplicated, empty panel raises before any provider call)
    # AND the consumer half of the pair (FR-AUTHOR-04: M-AUTHOR builds its chain FROM
    # `panel_for_profile` — an AST limb over `aeh.author`'s source, the TC-REQ-67 precedent, so a
    # hand-rolled chain cannot pass vacuously). Its green condition is therefore the symbol's
    # existence (#687) plus the authoring module's (#690) plus #691's chain wiring actually
    # naming the call — three limbs the `symbol` and `symbols` kinds cannot combine with a
    # source scan, so this is one `command` probe (the #641 precedent): it exits 0 exactly when
    # `panel_for_profile` is defined and `aeh.author`'s package source calls it, which is
    # precisely when the case runs and proves both halves.
    #
    # TC-REQ-135 asserts that every call M-AUTHOR makes rides `InferenceProvider` (CT-PROV-10/15)
    # by a record-then-replay construction: whatever the service asks of its provider is
    # recorded, and a second draft run must run entirely from the replay. Its drive builds the
    # declared authoring surface — `AuthoringService`, `DraftResult` and `AuthoringSettings`
    # (the `__init__` signature the design fixes) — so the key is a `symbols` conjunction on all
    # three: a single `symbol` on `AuthoringService` could fire while the constructor's settings
    # surface is still missing and the case cannot even be built. All three are #690's surface
    # by construction (the signature names them), so the conjunction resolves with #690 and
    # never earlier. The case also carries the consumer half of the M-CONF pair (every
    # dispatched request addresses a model of the declared chain, first the chain head), but
    # that limb rides the same #690 surface, so the key is unchanged.
    #
    # TC-REQ-136 needs the corpus (#686 — `fixtures/F-AUTHOR/AF-01..AF-13` with `expected.toml`
    # each, and `recordings/`), the authoring surface (#690), and the review walk (#696, whose
    # scripted form — `review()` with `ReviewAnswer` — is what re-completes each fixture draft
    # before the build). None alone is sufficient, and the `path` and `symbol(s)` kinds cannot
    # mix, so this is one `command` probe (the #641 precedent) that resolves only when EVERY
    # limb exists. #688's build-gate clause is deliberately NOT a limb: it has no name of its
    # own (a substring check at the top of the existing build path), and its red is the case's
    # own refusal oracle — a sentinel-carrying draft that builds is exactly the failure
    # TC-REQ-136 asserts, so keying on #688 would be a tautology. The probe also does NOT
    # include #693's `validate_draft`: the case drives the real `aeh package build` as its
    # oracle (test plan §4.5) and never calls the validator. Two corpus-shape bets are disclosed
    # in the test's docstring and fail legibly (naming the corpus clause) rather than crashing:
    # the per-fixture `[build] outcome` key and the scripted `[review] answers` table of each
    # fixture's `expected.toml`.
    # TC-REQ-134 LANDED (#690): `aeh.author.service.authoring_service` calls
    # `panel_for_profile` — the chain cited, never re-implemented — so the probe resolved
    # and the case ran green at the landing; the entry was dropped and the test unmarked.
    #
    # TC-REQ-135 LANDED (#690) too: the three §3.1 symbols resolved and the case ran green at
    # the landing — after its own written-ahead fixture bugs were fixed there (the document
    # page's non-ascii dash vs `typed_document`'s ascii streams, and the source sweep's
    # comprehension ordering), both disclosed reconciles; the entry was dropped and the
    # test unmarked.
    #
    # TC-REQ-136 LANDED (#696): its probe resolved the moment `AuthoringService.review`
    # existed, and the case ran green at that landing — after the landing reconciled its two
    # disclosed corpus-shape bets, never silently: the corpus's declared build outcome is the
    # scalar `build = "publishes" | "refused"` (the case had bet on a `[build] outcome`
    # table), and `[review] answers` tables were added to the publishing fixtures in the same
    # change (the case's expansion reads one value per placeholder occurrence, in document
    # order — AF-08's two `key` items take their letters in that order; the refused fixtures
    # AF-09/AF-11 carry no answers, their sentinels surviving to the build on purpose). The
    # entry was dropped and the test unmarked.
# --- TS-165 (#689), the CS-AUTHOR clause suite and TC-AUTHOR-29's conformance case -----
    #
    # Keyed to the M-AUTHOR implementation stories as the DoD says — but as conjunctions,
    # not to one story. The suite's red has three layers (#689 `aeh.author`'s surface,
    # #686 the F-AUTHOR corpus and its recordings, #687 `panel_for_profile`) plus #695's CLI
    # registration, and a key on any single one would fire while the rest still blocked —
    # the #118 defect. So both entries are #641-style `command` probes that resolve only
    # when EVERY limb does; the limbs are built from `tests/support/author_vocabulary.py`
    # (the TS26 construction: the registry cannot name a symbol the tests stopped using),
    # and each test file's own guards re-check the same limbs at unmarking time, each
    # naming its issue there (the #635 re-check rule).
    #
    # CT-AUTHOR-02's console half (#700, FR-CONSOLE-46) gates NO clause of this suite: the
    # cases assert the CLI registration M-PIPE owns (#695), and the console's
    # present-and-unavailable parity rows for authoring are the parity census's own case
    # (TS-167, #716, TC-CONSOLE-58). Disclosed in the PR body.
    #
    # Corpus coupling (the vocabulary docstring's disclosure): the rung-1 cases inject the
    # dev-ci profile's reasoning chain via `chain_from_config()`, so #686 must record the
    # F-AUTHOR corpus through that chain — or reconcile that one helper.
    # The probe above resolved at the #690 landing (every limb exists), and the rung-1
    # files whose oracles need no review walk ran green — c04/c05, c06..c08, c09..c11,
    # c13/c14, c15/c16 — so those five were unmarked and dropped from this entry, the
    # tests kept. The four review-dependent files — C01's headless pair, C12's
    # mutates-only, C17/C19/C20's carry-over, C29's conformance flow — were re-keyed (the
    # `#368`/`#10` precedent) onto a `symbols` conjunction whose last limb was the review
    # walk; the conjunction resolved and all four re-ran green at the #696 landing, so
    # they were unmarked then and this entry dropped with them — the tests kept.
    # Rung 3 LANDED (#695): the `author` group carries both `draft` and `review`, and the
    # clause file (C02's CLI surface and C18's no-silent-overwrite gate) ran green at the
    # landing — the entry was dropped and the file unmarked (the `contract` marker stays),
    # the tests kept.
    # --- TS-158 (#693), the validation gate and the placeholder emission ---------------------
    #
    # #710's prescribed key, as its (whitespace-mangled) technical note decodes it: kind
    # `symbol`, `aeh.author:validate_draft`. The choice: `validate_draft` is the gate #693
    # is named for — §3.1's Interfaces block pins the exact signature and #693's own note
    # repeats it (`validate_draft(spec: Mapping[str, Any]) -> list[DraftIssue]`, pure) —
    # and `aeh.author` does not exist today, so the key cannot fire early. The other limbs
    # the two files need land strictly earlier: the recordings (#686) close with #690's
    # capture pass, and #693 depends on #691/#692, which depend on it. The residual
    # early-fire risk — #691's repair budget says "the repair prompt carries the
    # validator's issues", so that story could ship the public validator before #693's
    # emission half — is the accepted #689/#702 posture: re-check the cases green before
    # unmarking, never on the notice alone.
    #
    # Rename path: if #693 spells the name differently, one line here (the target, built
    # from `author_vocabulary`'s AUTHOR_MODULE — the TS26 construction) plus the `require`
    # calls in the two files.
    #
    # LANDED (#690): `validate_draft` shipped with the module, and both files' cases ran
    # green at the landing — the entry was dropped and the files unmarked, the tests kept.
# --- TS-153 (#686), the authoring corpus's recordings half ------------------------------
    #
    # The corpus's documents and `expected.toml` files are committed and pinned green by the
    # TC-AUTHOR-28 census (`tests/artifact/test_tc_author_28_authoring_fixture_corpus.py`).
    # The `recordings/` half is captured, not generated: a recording is keyed on the sha256 of
    # the assembled request *including M-AUTHOR's prompt templates*, so the keys do not exist
    # until #690's implementation runs the capture pass. The double-honesty census
    # (fallback path + placeholder paths declared in `coverage.json`, every declared key a
    # file) is what `path` holds outside the gate: an empty or happy-path-only recordings
    # tree must not satisfy it. #686's own landing PR ships the corpus with this marker red;
    # the PR that captures the recordings (#690's) closes #686, and this entry is dropped —
    # never the test — then.
    #
    # LANDED (#690's capture pass): the double-honesty census runs green over the captured
    # tree, so the entry was dropped and the honesty file unmarked, and #686 closes with
    # this PR.
    # --- TC-PIPE-37 (#712), the `aeh author` subcommand registration --------------------------
    #
    # #695 registers `aeh author draft` / `aeh author review` (FR-PIPE-10, design delta §3.3).
    # Keyed `command`, not `symbol`, and here is why the issue's own note (`symbol`,
    # `aeh.pipe:_build_parser`) does not survive contact with the tree: the module does not
    # exist (the registration site is `aeh.pipeline.cli`, landed with #364), and
    # `_build_parser` itself is a long-shipped name — a symbol key on it resolves
    # immediately, and a resolved blocker left in this dict fails the gate by design. Nor is
    # there a mandated new name to key instead: #695's acceptance criteria say only
    # "registered in `_build_parser`'s `author` subcommand group, following the existing
    # `package` group pattern", and the house group handlers admit several plausible names
    # (`_author_command`, `_author_draft_command`, ...) — an invented symbol bet has the
    # late direction, a P0 case outside the gate forever if #695 spells it differently.
    # That is the `#635`/`#638` situation exactly: the story ships a behaviour with no
    # mandated Python name, so the probe is the behaviour itself. This probe builds the
    # parser and exits 0 exactly when the `author` group carries BOTH `draft` and `review`
    # — the thing #695 is the first to ship; no other open story touches the `aeh`
    # subcommand table. At resolution, re-check the case green before unmarking — never on
    # the notice alone.
    #
    # LANDED (#695): the `author` group is registered with both subcommands, and both files
    # re-ran green at the landing — TC-PIPE-37 (the help texts and the exit-code matrix) and
    # the TC-CONSOLE-54 census (which joined this blocker from #700: the inventory's author
    # rows are exact once the parser has the group). Both files were unmarked and this
    # entry dropped — the tests kept.

    # --- TS-164 (#698), the determinism and write-ownership snapshot diffs -------------------
    #
    # #715 is the written-ahead test pair for TS-164 (#698: byte-identical re-runs,
    # TC-AUTHOR-18; write-ownership snapshot diffs, TC-AUTHOR-17 — ADR-43's no-store
    # clause, asserted over row counts, not over absence of error).
    #
    # Keyed `symbol` on `aeh.author:AuthoringService`, per the issue's technical note, and
    # that survives contact with the tree — the opposite of the `#700` case above. The
    # design delta §3.1 declares the class **by name** in its Interfaces block, and it
    # exists nowhere today (`aeh.author` itself is absent), so the key reads unresolved on
    # landing day one and cannot fire early against code that already exists.
    #
    # **Landing-timing disclosure — read before acting on the gate's notice.** The class
    # lands with #690, the first M-AUTHOR service story, which also captures the corpus
    # recordings (#686's capture pass rides #690's PR, per that entry) — the same landing
    # that resolves the two test files' own corpus gates (`require_path` on the recordings
    # and their `coverage.json`). So when this key fires, the files' replay guards resolve
    # with it and the unmark re-check ("case green before unmarking — never on the notice
    # alone") is meaningful. Two limbs may still be open at that landing. One: the scripted
    # review half of TC-AUTHOR-17 (#696's review walk). Two: TC-AUTHOR-18's force-overwrite
    # limb — the re-run's `**{FORCE_KWARG: True}` rides #697's overwrite-confirmation
    # behaviour (TS-163), which TS-164 does not depend on, and the design pins
    # `draft(self, documents, output_dir)` with no third parameter, so against a
    # design-conformant implementation the keyword is a `TypeError` until #697 spells the
    # library mechanism (the vocabulary's `FORCE_KWARG` row discloses the same). If the
    # cases run red on either limb, do NOT unmark red cases and do not drop the entry
    # either — re-key, the `#368`/`#10` re-key precedent, to a `symbols` conjunction adding
    # the last-landing limb. #698 itself introduces no new symbol (determinism is
    # behaviour, not a name), so no later key exists: this is the last design-named symbol
    # the pair can ride.
    #
    # One-line rename path: if the service ships under a different name (the design would
    # have to change with it), the rename is this target string plus `AUTHOR_SURFACE` in
    # `tests/support/author_vocabulary.py` — nowhere else.
    #
    # Re-keyed at the #690 landing, exactly as this note's disclosure instructs: the class
    # symbol resolved while the cases were still red on the two disclosed limbs — and one
    # of those limbs resolved with the same landing, because `draft()` ships its own
    # `force` keyword (TC-AUTHOR-18's byte-identical re-run ran green at the capture
# landing). The remaining limb was #696's review walk (TC-AUTHOR-17's scripted
    # answers), so the conjunction added `AuthoringService.review` — the last-landing
    # limb. #698's own landing (the audit PR) found the determinism/write-ownership
    # machinery the story's Goal names already shipped with the #690-#694 series — no
    # delta on the draft surface — and held the markers on BOTH files until the
    # conjunction resolved, the unmark and the entry drop one step. That step was taken
    # at the #696 landing: both files re-ran green (the review arm included, TC-AUTHOR-18
    # across fresh interpreters under differing PYTHONHASHSEED), were unmarked then, and
    # the entry dropped with them — the tests kept.
    # --- Package-authoring delta, TS-167 (#716), TC-CONSOLE-58 -------------------------------
    #
    # FR-CONSOLE-46 lists `aeh author draft` / `aeh author review` present-and-unavailable —
    # the reason that the authoring screens are future console work — so the parity census
    # (#632's, TC-CONSOLE-54) passes with the author commands registered (#695) but no console
    # path invented. The amendment is DATA in `aeh/console/parity.py`'s census tables; it
    # creates no new symbol, so the issue's suggested `symbol` key
    # (`console.parity:CLI_CONSOLE_PATHS`) cannot work: that name exists today, the key would
    # read resolved on landing day one, and a resolved blocker left in this dict fails the
    # gate by design — the exact early-fire direction the `#118`/TS-56 entries document. A
    # `symbols` key on a name #700 might introduce fires in the opposite, never-resolves
    # direction (a P0 case outside the gate forever). So the key is `command`, this
    # registry's kind for "a blocker that is a change to existing code rather than a missing
    # name" (`#96 c09`), probing the generated inventory (`parity_inventory()`, the same
    # surface `GET /api/v1/cli-help` serves) for the two author rows: present, with a reason,
    # with a what-it-is-for line (`NFR-CONSOLE-09`'s other half, which the named cases
    # assert), and not a console path. If #700 renders the listing through a third table
    # instead, the inventory must be taught to read it for the census to pass anyway — the
    # probe's reconciliation is then one line here.
    # --- TS-155 (#707), the draft front door: TC-AUTHOR-01/02/03/16/19/30 ---------------------
    #
    # The issue's technical note keyed these cases `symbol` / `aeh.author:AuthoringService`,
    # and that name IS genuinely new (`aeh.author` does not exist; nothing else ships the
    # class) — but the note was written before the tree had the TS26 construction, and the
    # narrower key has the early-fire direction these files make real: a bare
    # `AuthoringService` symbol resolves the moment #690 lands the class, while the files'
    # `require()` gates resolve the whole §3.1 surface plus `AuthoringInputError` (the same
    # limbs the #689 clause suite resolves) — and TC-AUTHOR-01/02 additionally replay the
    # corpus, which does not exist until #686's capture pass. The day #690 lands its class,
    # a symbol key reads resolved, a reader unmarks six cases, and they red inside TEST_CMD
    # on the dataclass surface or the missing recordings. The probes therefore key on the
    # surface the tests actually resolve, built from `_AUTHOR_CLAUSE_NAMES` (the TS26
    # construction), split by what each file-set additionally waits on:
    #
    # - the recorded pair (TC-AUTHOR-01/02) replays the corpus through
    #   `RecordedFixtureProvider`, so its probe adds the recordings limb (#686's capture
    #   pass, the same limb the `#686 authoring corpus recordings` entry keys on);
    # - the scripted set (TC-AUTHOR-03/19/30) injects failures at the provider boundary
    #   (`tests/support/taxonomy.py`) and needs no recordings — only the committed
    #   AF-01/AF-10 limbs;
    # - the fail-fast matrix (TC-AUTHOR-16) drives its CLI limb through `aeh author draft`,
    #   whose registration is #695's deliverable — a surface-only key would fire at #690 and
    #   leave the case red inside TEST_CMD on #695, so the probe adds the registration limb
    #   (the `#695 cli registration` entry's own probe, narrowed to `draft`, which is all
    #   TC-AUTHOR-16's CLI arm drives).
    #
    # Disclosed residual: if an implementing story lands every limb while behaviour a case
    # still needs is spelled differently (the transcribe=off refusal's page wording, the
    # refusal type for an out-of-range knob), the probe resolves and the files may still be
    # red — the `#635` re-check rule is load-bearing: re-run all six files green before
    # unmarking, never on the notice alone.
    #
    # Rename path: the surface lives in `_AUTHOR_CLAUSE_NAMES` (built from
    # `AUTHOR_MODULE`/`AUTHOR_SURFACE` in `tests/support/author_vocabulary.py`); if #690
    # ships the draft path without the full §3.1 dataclass surface, the reconciliation is a
    # narrower tuple there plus this probe — nowhere else.
    # LANDED (#690): the two front-door entries above resolved (every limb shipped — the
    # surface, #686's captured recordings, the committed AF-01/AF-10 fixtures) and their
    # files ran green at the landing, so both were dropped and their files unmarked, the
    # tests kept. The fail-fast matrix entry stayed until #695: TC-AUTHOR-16's CLI arm
    # drives `aeh author draft`'s registration limb.
    # LANDED (#695): the registration limb resolved and TC-AUTHOR-16 re-ran green at the
    # landing (the fail-fast matrix, CLI arm included) — the entry was dropped and the file
    # unmarked, the tests kept.


    # --- TS-159 (#711), TC-AUTHOR-15/20/21/22 — the report, summary, logger and prompt pins ----
    #
    # Keyed `command`, not the issue's suggested `symbol` on `aeh.author:AuthoringService`,
    # and here is why the note does not survive contact with the tree: `AuthoringService` is
    # §3.1-declared surface that the FIRST M-AUTHOR service story ships — #690 builds the
    # module and its `draft()` (the `#118`/TS-56 early-fire direction: the day #690 lands, a
    # symbol key reads resolved, a reader unmarks these four cases, and they red inside
    # TEST_CMD on sections/summary/pins nobody has shipped yet). The three pin constants are
    # design-named, but #692's own technical note ("each reasoning step is its own module
    # file with its own prompt constant") makes them plausibly #692's to declare — a
    # `symbols` conjunction on them fires one story early for the same reason. What the
    # design mandates for #694 is BEHAVIOUR with no Python name: the report's five sections
    # written even on total step failure (FR-AUTHOR-12), the printed one-paragraph summary
    # with both next commands (FR-AUTHOR-18), the `aeh.author` logger (FR-AUTHOR-19) and the
    # pins carried into the assembled request text (FR-AUTHOR-20). That is the
    # `#635`/`#638`/`#695` situation exactly, so the probe (`_AUTHOR_REPORT_PROBE`, above)
    # is the behaviour itself: it runs one real `draft()` over AF-01's documents against
    # `RecordedFixtureProvider` pointed at an EMPTY fixture directory — the total-failure
    # variant, zero recordings needed, no egress — and exits 0 exactly when the three pin
    # constants exist, the report carries all five sections, the printed summary carries
    # both `aeh author review` and `aeh package build`, and a record comes from the
    # `aeh.author` logger family. Nothing earlier ships all four deliverables at once; if
    # #694 spells the summary or the logger differently the probe simply stays unresolved
    # (the conservative direction). Rename path: one line in
    # `tests/support/author_vocabulary.py` (`AUTHOR_MODULE` or the pin names) plus this
    # probe — nowhere else. At resolution, re-check the four cases green before unmarking —
    # never on the notice alone.
    #
    # LANDED (#690): the probe resolved and all four cases ran green at the landing — the
    # entry was dropped and the four files unmarked, the tests kept.

    # --- TC-AUTHOR-04..08 (#708), TS-156 (#691): chain resolution, fallback, the repair ------
    # --- budget --------------------------------------------------------------------------------
    #
    # #691 builds the fallback and repair behaviour ON TOP of the AuthoringService surface
    # #690 lands, so the issue's suggested `symbol` key (`aeh.author:AuthoringService`) has
    # the early-fire direction the `#713` entry documents from the other side: the class
    # exists from #690, a symbol key on it resolves the day THAT story lands, and a resolved
    # blocker left in this dict fails the gate by design — five red cases would sit inside
    # TEST_CMD blaming #690. Nor does #691 mandate any new Python name: every §3.1 name is
    # the shared surface, and `HARNESS_AUTHOR_ATTEMPTS` itself arrives with #690's knobs
    # (TC-AUTHOR-19). So the key is `command`, probing the behaviour only #691 ships: the
    # repair attempt is THE SAME PROMPT PLUS the rejection reason (FR-AUTHOR-05). The probe
    # drafts AF-01 against a double whose every reply is unparseable and exits 0 exactly when
    # some later same-model call's prompt extends the one before it — new fields, or one
    # value appended to, the two encodings "the same prompt plus the reason" admits — with
    # the added text non-empty — AND the same exhausted run must leave the item
    # unresolved/placeholder rather than credited (FR-AUTHOR-05's mark, NFR-AUTHOR-01), so a
    # repair-capable attempt loop that still credits the item fails the second limb. The
    # residual early-fire risk is that a skeleton may carry BOTH behaviours ahead of its own
    # story boundary; that is handled by the standing rule — re-check the five cases GREEN
    # before unmarking, never on the notice alone (and the recorded cases 05a/06/08 stay red
    # until #691's corpus recordings exist regardless). The residual late risks are the two
    # the `#635`/`#638` entries state verbatim: a
    # repair implemented by REWRITING the prompt rather than extending it never resolves this
    # probe (reconcile `repair_pairs` in `tests/support/author_vocabulary.py` and this probe
    # together, at the landing), and the probe bets `AuthoringSettings()` is zero-argument
    # and `transcriber=None` is legal — both the vocabulary's disclosed bets, so a
    # differently-spelled surface is the same one-line reconciliation here.
    #
    # LANDED (#690): the probe resolved and the file ran green at the landing — the entry
    # was dropped and the file unmarked, the test kept.

    # LANDED (#690): the two TS-169 probes below resolved — the live tier's cases SKIP by
    # design (the live gate stays closed outside a live run) and PERF-20's recorded
    # ceilings ran green — so both entries were dropped and the files unmarked
    # (`writtenahead` only; the live marker stays on TC-AUTHOR-31).

    # LANDED (#690): the TS-168 probe resolved (the module, the validation gate, #686's
    # captured corpus and recordings) and both files ran green at the landing after their
    # disclosed reconciles — the entry was dropped and the files unmarked, the tests kept.

    # LANDED (#690): the TS-157 probe resolved and the reasoning-steps file ran green at
    # the landing — the entry was dropped and the file unmarked, the test kept.

    # #697's library delta — the carry-over (`aeh.author.carryover`), the casefolded
    # fingerprint seed and the case-insensitive prior-artifact lookup — LANDED, and
    # `tests/unit/author/test_tc_author_27_carry_over_variants.py` ran green for the right
    # reason at the landing, so it was dropped from this entry and unmarked, the test kept.
    # The two integration files stayed here and stayed marked: their probes resolved only
    # the library surface, and the cases themselves still red inside `TEST_CMD` naming
    # #695 — `aeh author draft`'s registration was the limb they own that had not landed.
    # LANDED (#695): both integration files re-ran green from fresh processes at the
    # #695 landing (the fresh re-draft and the overwrite matrix, `--force` included) —
    # both were unmarked and this entry dropped with them, the tests kept.

    # TS-159's ready gate, rung 3 (#713's exit-code matrix through the CLI: #696's review
    # surface, #695's registration, #687's chain, #686's corpus and recordings) — LANDED
    # (#695): the matrix re-ran green at the landing (all four arms, the three exit-1
    # reasons pairwise distinguishable) — the entry was dropped and the file unmarked,
    # the tests kept.

    # TS-170 (#703), TC-E2E-07's three authoring journeys (the surface, #695's CLI, #697's
    # overwrite refusal, #686's corpus and recordings) — LANDED (#695): the journeys ran
    # green at the landing after the disclosed answer-grammar reconcile (the walk's
    # re-validation teaches its grammar; the answer key now states it) — the entry was
    # dropped and the file unmarked (the `e2e`/`slow` markers stay), the tests kept.

    # TS-170 (#703), UAT-14's teacher walkthrough (the surface, #695's CLI, #686's AF-07
    # corpus and recordings) — LANDED (#695): the walkthrough ran green at the landing
    # after the disclosed report-shape reconcile (the approval is named in the report's
    # Next command prose; the walkthrough reads it there and answers it first) — the
    # entry was dropped and the file unmarked, the tests kept.

    # --- TC-AUTHOR-32..38's fixture halves (#753), tests/unit/author/test_tc_author_32_38_intake_fixtures.py
    #
    # The original `symbol` entry on `aeh.author:NormalizedDocument` LANDED (#754): the
    # intake tier shipped the §3.1.1 surface (`normalize_document`, `normalize_documents`,
    # the three value types, and `DocumentRefusedError` — the vocabulary's `IntakeRefused`
    # bet renamed, the one-line path this block's disclosed-bets section described), and the
    # fixture-half file was re-checked GREEN at the unmarking per the original entry's own
    # rule. Ten of its twelve cases passed unmarked at that landing. The other two were NOT
    # test bugs — they were real implementation-vs-corpus divergences, held marked under a
    # `command` entry keyed on the divergent behaviour itself (a name key cannot
    # discriminate once every §3.1.1 name has landed): AF-15's `image_not_carried` (the
    # picture was carried as an `image_ref` block but silently, where §5.1 and FR-AUTHOR-25
    # declare "a warning plus a placeholder") and AF-17's `structure_guessed` (the
    # heading-less prose `.txt` emitted zero warnings, where §5.1's row declares one —
    # FR-AUTHOR-26's candidate-rule letter was consistent with zero candidates, a genuine
    # spec tension, but the corpus is census-pinned to §5.1). LANDED (the #754 divergence
    # fix): the intake now emits both warnings — the carried figure as a per-picture
    # `image_not_carried` naming its nearest heading (or by count when the pairing with the
    # scan is ambiguous), and one outline `structure_guessed` when a `.txt` produces blocks
    # with no heading/table/list rule having fired — the two cases re-ran GREEN and lost
    # their markers, and the entry went with its probe (the #689 rung-3 precedent: a
    # `command` probe is dropped once the behaviour it probes is the shipped state).

    # --- TC-AUTHOR-38's cross-format carry-over journey (#768), tests/unit/author/test_tc_author_32_42_intake_suite.py
    #
    # The plan's rung-2 journey replays a `.docx` draft and re-drafts from its `.txt` twin,
    # which needs recordings quoting BOTH twin names — and the corpus holds none: all 80
    # recordings quote only the PDF fixtures AF-01..13, because a capture pass never ran for
    # the intake fixtures. The probe (`_INTAKE_CAPTURE_PROBE`, built above) exits 0 exactly
    # when recordings carry each twin's `BEGIN DOCUMENT:` marker — the capture pass that
    # makes the journey replayable — so the case stays marked, its red naming the missing
    # capture, and the journey's two disclosed premise conflicts are documented on the test
    # itself (the package id embeds the source extension, so a cross-format re-draft of the
    # same stem computes a different package id and the carry-over cannot fire as written;
    # and AF-14's corpus outcome is `resolved`, not the plan's "two placeholders" walk).
    "#754 intake tier — TC-AUTHOR-38's cross-format carry-over capture pass": (
        "command",
        _INTAKE_CAPTURE_PROBE,
        ("tests/unit/author/test_tc_author_32_42_intake_suite.py",),
    ),

    # #806 landed: its three entries (#814 TC-AGG-27/28/31 and TC-JUDGE-46, #812 the Jev-final
    # seed) were dropped and their cases run unmarked. #808 landed too (PR #843).

    # T21 (#905): S30 (#872) landed — TC-PROV-71 and TC-CONSOLE-123 run unmarked.

    # Validity T4 (#897): S12 (#882) landed — TC-REVIEW-100 and TC-REVIEW-107 (a) run unmarked.

    # Validity T8 (#901): TC-CONSOLE-105's alert arm. Not a missing story but a defect found
    # by the case: FR-CONSOLE-81 makes `BLIND_SAMPLE_SKIPPED_ALERT` reachable through the
    # console's `blind-sample skip`, and today only M-STATS' in-memory `alerts()` (fed by
    # `build_stats(administrations=...)`) knows it — no console read carries it. The probe
    # resolves once any module outside M-STATS names the alert (its constant or its value),
    # wherever the fix routes it; the case's own oracle then decides.
    "#901 defect — FR-CONSOLE-81 repeated-skip alert unreachable": (
        "command",
        "python -c \"import pathlib, sys; "
        "text = ''.join(p.read_text(encoding='utf-8') "
        "for p in pathlib.Path('src/aeh').rglob('*.py') if 'stats' not in p.parts); "
        "sys.exit(0 if 'BLIND_SAMPLE_SKIPPED_ALERT' in text or "
        "'blind_sample_skipped_consecutive_administrations' in text else 1)\"",
        ("tests/integration/console/test_tc_console_105_b_repeated_skip_alert.py",),
    ),

    # Validity T9 (#902). Every other T9 case runs unmarked: S15 (#885), S16 (#886) and
    # S17 (#887) had merged. Three arms wait:
    #
    # TC-CALIB-26 on TC-E2E-21's recordings: no ENG7 grading recordings exist until T17's
    # capture run (#906) writes them, and they are never hand-written. Resolves when a
    # `test_tc_e2e_21*` case exists; the case's `RECORDINGS` path is then re-pointed if T17
    # chose another folder (its `require_path` names the folder it looked in).
    "#906 TC-E2E-21 capture — TC-CALIB-26's recorded cost": (
        "command",
        "python -c \"import pathlib, sys; "
        "sys.exit(0 if any(pathlib.Path('tests').rglob('test_tc_e2e_21*.py')) else 1)\"",
        ("tests/integration/calib/test_tc_calib_26_b_recorded_cost.py",),
    ),
    # TC-SETUP-28's "the old 'not used' behaviour is gone": S15 kept the legacy
    # `store_calibration_papers` (TC-REQ-69 and TC-E2E-01 call it), which still records
    # `stored_not_used`. A finding, not a missing story: resolves when no M-SETUP module
    # writes that status.
    "#902 defect — TC-SETUP-28 legacy store_calibration_papers 'not used'": (
        "command",
        "python -c \"import pathlib, sys; "
        "text = ''.join(p.read_text(encoding='utf-8') "
        "for p in pathlib.Path('src/aeh/setup').rglob('*.py')); "
        "sys.exit(1 if 'stored_not_used' in text else 0)\"",
        ("tests/integration/setup/test_tc_setup_28_b_not_used_retired.py",),
    ),
    # Validity T12 (#909): TC-UI-45 (b). Not a missing story but a defect the blindness
    # census found: Results' `question_stats` (the "Average by question" bars) is worked out
    # before `held_back.hold_back` blanks the drawn lines and names no submission, so a wholly
    # drawn question's average and full/no-marks counts give its drawn points away
    # (CT-CONSOLE-56 r2). The probe resolves once the stats stop being worked out from the
    # unheld students — `screen_reads.py` no longer calls `question_stats(questions, students)`
    # as it does today — or the hold-back / stats builder names the draw (`question_stats` in
    # `held_back.py`; `hidden_until_blind` or `HIDDEN_KEY` in `question_results.py`). The
    # case's own oracle then decides.
    "#909 defect — Results question averages reveal drawn points": (
        "command",
        "python -c \"import pathlib, sys; "
        "c = pathlib.Path('src/aeh/console'); "
        "r = lambda n: (c / n).read_text(encoding='utf-8'); "
        "q = r('question_results.py'); "
        "sys.exit(0 if 'question_stats(questions, students)' not in r('screen_reads.py') "
        "or 'question_stats' in r('held_back.py') "
        "or 'hidden_until_blind' in q or 'HIDDEN_KEY' in q else 1)\"",
        ("tests/browser/spa/test_tc_ui_45_b_class_averages.py",),
    ),
    # TS-176 (#974): its two written-ahead cases (TC-LIVE-PIPE-C-19/C-20) were unmarked when
    # #996 and #998 landed.
    # --- TS-178 (#976), the live UI provider clause suite ------------------------------------
    #
    # TC-LIVE-UI-C-13 (CT-UI-13) and TC-LIVE-UI-C-14 (CT-UI-14) test surfaces #1003 and #1004
    # already shipped: the equivalent-placement guard and the dismissable/clearable toast
    # stack. They run unmarked. TC-LIVE-UI-C-15 (CT-UI-15) is a conjunction of FR-UI-58
    # (#1005, landed), FR-UI-59 (#1006) and FR-UI-60 (#1007): the log projection is on main,
    # but the separate source-layout view and the named interrupted/blocked/unavailable run
    # truth are not. The blocker fires only when BOTH stories have rebuilt the committed
    # bundle, because either one alone leaves the clause red — the `symbols` conjunction's
    # rule, applied to the bundle the UI is served from. #1006 is in unmerged PR #1026 and
    # #1007 is open, so the marker is honest today; the probe is in `tests.support.spa`.
    "#1006+#1007 TS-178 TC-LIVE-UI-C-15 source layout and named run truth": (
        "command",
        "python -c \"import sys; from tests.support import spa; "
        "sys.exit(0 if spa.live_ui_c15_surface_present() else 1)\"",
        ("tests/browser/spa/test_tc_live_ui_c15_faithful_rendering.py",),
    ),
    # TS-177 (#975): TC-LIVE-CONSOLE-C-64's run-control matrix waits on #1001. The design names
    # the five enumerated operations as URL slugs, so the probe is the route table itself: the
    # blocker resolves when all five routes exist. A `symbol` key cannot name them (they are
    # strings, not Python names), and keying on `aeh.console` would read resolved today.
    "#1001 live run controls (TS-177 C-64)": (
        "command",
        "python -c \"from aeh.console.api import API_ROUTES; "
        "paths = {r.path for r in API_ROUTES}; "
        "assert {'/api/v1/actions/pause-run', '/api/v1/actions/resume-run', "
        "'/api/v1/actions/stop-run', '/api/v1/actions/cancel-run', "
        "'/api/v1/actions/delete-run'} <= paths\"",
        ("tests/contract/console/test_tc_live_console_c64_run_controls.py",),
    ),

    # TS-187 (#985): E2E-01's #996 blocker was unmarked when #996 landed.
    # TC-LIVE-E2E-02's Monitor arm waits on **#1001** ("Serve accurate run status and
    # lifecycle actions"). A `symbol` key cannot name the five enumerated operations (they
    # are URL slugs, not Python names), so the probe is the route table the story adds —
    # the same probe PR #1037's TS-177 C-64 uses (a separate registry key, same command).
    # The arm runs today and fails on the console read's own assertion (the required red
    # behavior), so this is the gate that tells a reader to unmark it, not a `require()`.
    "#1001 accurate run reads (TS-187 E2E-02)": (
        "command",
        "python -c \"from aeh.console.api import API_ROUTES; "
        "paths = {r.path for r in API_ROUTES}; "
        "assert {'/api/v1/actions/pause-run', '/api/v1/actions/resume-run', "
        "'/api/v1/actions/stop-run', '/api/v1/actions/cancel-run', "
        "'/api/v1/actions/delete-run'} <= paths\"",
        ("tests/integration/pipe/test_tc_live_e2e_02_run_journey.py",),
    ),
    # --- TS-185 (#983), the live amendments' preview/journal/browser pairs --------------------
    #
    # `TC-LIVE-CONSOLE-04`'s run-control arm waits on #1001. The design names the five
    # enumerated operations as URL slugs, so the probe is the route table itself: the blocker
    # resolves when all five routes exist. A `symbol` key cannot name them (they are strings,
    # not Python names), and keying on `aeh.console` would read resolved today. The same
    # probe is registered by TS-177's `TC-LIVE-CONSOLE-C-64`; two cases may share one probe.
    "#1001 live run controls (TS-185 CONSOLE-04)": (
        "command",
        "python -c \"from aeh.console.api import API_ROUTES; "
        "paths = {r.path for r in API_ROUTES}; "
        "assert {'/api/v1/actions/pause-run', '/api/v1/actions/resume-run', "
        "'/api/v1/actions/stop-run', '/api/v1/actions/cancel-run', "
        "'/api/v1/actions/delete-run'} <= paths\"",
        ("tests/integration/console/test_tc_live_console_04_run_and_upload_controls.py::"
         "test_tc_live_console_04_run_reads_and_controls_never_fabricate_success",),
    ),
    # `TC-LIVE-REQ-11`'s refused-run-command arm waits on #1007 (whose `Depends on: #1001`
    # makes the API land first). The probe is a conjunction: the five enumerated routes must
    # exist AND the shipped bundle must carry the enumerated slug, so the arm only re-enters
    # the gate when both the API and the packaged console have the control it drives.
    "#1007 packaged run controls (TS-185 REQ-11)": (
        "command",
        "python -c \"from aeh.console.api import API_ROUTES; "
        "from tests.support.spa import BUNDLE_DIR, text_in_bundle; "
        "paths = {r.path for r in API_ROUTES}; "
        "assert {'/api/v1/actions/pause-run', '/api/v1/actions/resume-run', "
        "'/api/v1/actions/stop-run', '/api/v1/actions/cancel-run', "
        "'/api/v1/actions/delete-run'} <= paths; "
        "assert text_in_bundle(BUNDLE_DIR, 'pause-run')\"",
        ("tests/browser/spa/test_tc_live_req_11_spa_console_pair.py::"
         "test_tc_live_req_11_a_refused_run_command_is_shown_as_a_refusal",),
    ),
    # --- TS-186 (#984), the live amendments' functional browser cases ---------------------
    #
    # TC-LIVE-UI-03's J arm (FR-UI-58) landed with #1005 and its D arm (FR-UI-59) with
    # #1006; both run unmarked. Its R arm (FR-UI-60) needs #1007's named run state and
    # run-control actions. The probe reads the *shipped* surfaces the case asserts, not a
    # name invented here: #1007's enumerated cancel/delete run actions beside the
    # "Interrupted" state the bundle must render. A renamed surface fails toward unresolved,
    # which keeps the arm outside the gate rather than unmarking it early.
    "#1007 TS-186 TC-LIVE-UI-03 run state and controls": (
        "command",
        "python -c \"from aeh.console.vocabulary import CONTROL_SURFACE_ACTIONS as A; "
        "from tests.support import spa; low = [a.lower() for a in A]; "
        "ok = any('cancel' in a and 'run' in a for a in low) "
        "and any('delete' in a and 'run' in a for a in low) "
        "and bool(spa.text_in_bundle(spa.BUNDLE_DIR, 'Interrupted')); "
        "raise SystemExit(0 if ok else 1)\"",
        ("tests/browser/spa/test_tc_live_ui_03_faithful_rendering.py::"
         "test_tc_live_ui_03_r_run_state_and_cancel_delete_controls",),
    ),
    # --- TS-186 (#984), a defect found while writing TC-LIVE-UI-02 --------------------------
    #
    # Not a missing story: #1004's ToastHost is on main, but its `focusWithin` state is set by
    # the host's `onFocus` and cleared only by its `onBlur`; a keyboard dismissal removes the
    # focused dismiss control and the restore effect focuses `main h1`, so no `focusout`
    # reaches the host and every later toast is treated as focused, dropping its five-second
    # timer. The red regression is `test_tc_live_ui_02_auto_dismiss_after_a_dismissal`. The
    # probe reads the host's removal path (from `const dismiss =` to the component's first
    # `return (`) for a `setFocusWithin(false)` reset, or accepts a second reset anywhere;
    # today the file has exactly one, in `onBlur`. The dispatcher surfaces the fix issue.
    "ToastHost focusWithin reset after keyboard dismissal": (
        "command",
        "python -c \"import pathlib, sys; "
        "t = pathlib.Path('ui/src/state/StateDisplay.tsx').read_text(encoding='utf-8'); "
        "body = t.split('const dismiss =', 1)[-1].split('return (', 1)[0]; "
        "sys.exit(0 if 'setFocusWithin(false)' in body "
        "or t.count('setFocusWithin(false)') >= 2 else 1)\"",
        ("tests/browser/spa/test_tc_live_ui_02_notifications.py::"
         "test_tc_live_ui_02_auto_dismiss_after_a_dismissal",),
    ),
    # --- TS-184 (#982), the M-CONSOLE -> M-PIPE real pair --------------------------------
    #
    # TC-LIVE-REQ-09's two console-read arms wait on #1001 (accurate run reads and lifecycle
    # actions). A `symbol` key cannot name the five enumerated operations (they are URL slugs,
    # not Python names) and keying on `aeh.console` reads resolved today, so the probe is the
    # route table itself — the same probe TS-177 C-64 uses. Both arms run today and fail on
    # the console read's own assertion (the required red behavior), so this is the gate that
    # tells a reader to unmark them, not a `require()`.
    "#1001 accurate run reads (TS-184 REQ-09)": (
        "command",
        "python -c \"from aeh.console.api import API_ROUTES; "
        "paths = {r.path for r in API_ROUTES}; "
        "assert {'/api/v1/actions/pause-run', '/api/v1/actions/resume-run', "
        "'/api/v1/actions/stop-run', '/api/v1/actions/cancel-run', "
        "'/api/v1/actions/delete-run'} <= paths\"",
        (
            "tests/integration/console/test_tc_live_req_09_run_supervision.py::"
            "test_tc_live_req_09_finishing_is_not_presented_as_ready",
            "tests/integration/console/test_tc_live_req_09_run_supervision.py::"
            "test_tc_live_req_09_worker_exit_is_not_presented_as_running",
        ),
    ),
}

def blocker_is_resolved(kind: str, target: str, repo_root: Any) -> bool:
    """Has the thing a written-ahead test waits on landed?

    Lives here rather than in the gate test so the registry and the rule that reads it stay in
    one file — a new `kind` added above without a branch here would otherwise fail silently as
    "not resolved", which is the direction that keeps a P0 case outside the gate forever.
    """
    if kind == "module":
        try:
            # find_spec raises rather than returning None when the *parent* package is absent.
            return importlib.util.find_spec(target) is not None
        except ModuleNotFoundError:
            return False
    if kind == "symbol":
        module_path, _, dotted = target.partition(":")
        try:
            obj: Any = importlib.import_module(module_path)
        except ModuleNotFoundError:
            return False
        # A bare module path (no `:`) is a legal limb inside a `symbols` conjunction —
        # the #56 C15 sweep conjoined three consumer MODULES with #51's read-back
        # symbol. An empty `dotted` must read as "the module landed": `"".split(".")`
        # is `[""]`, and `getattr(module, "")` is None, which made such a limb read
        # unresolved forever — the silent direction this registry exists to prevent.
        for attribute in (dotted.split(".") if dotted else ()):
            obj = getattr(obj, attribute, None)
            if obj is None:
                return False
        return True
    if kind == "symbols":
        # Conjunction: resolved only when **every** listed symbol is. A comma-separated list of
        # `module:dotted.attr`, since a target already contains `:`.
        #
        # `symbol` assumes one test file has one blocker, which is true of nearly every entry
        # above and false for `TC-STORE-15`: limb 1 sweeps `Store.blobs()` (#12) and limb 2
        # reads `aeh.store:STATEMENTS` (#13). Neither issue depends on the other -- both carry
        # `Depends on: #10` and nothing else -- so the graph does not say which lands first, and
        # a single-symbol key is a coin flip between the two failure directions this registry
        # exists to prevent. Keying on the earlier one fires the gate while the later blocker is
        # still a stub, and a reader who does as instructed puts a red P0 case inside `TEST_CMD`.
        #
        # Conjunction is the honest encoding: the case becomes runnable when its *last* blocker
        # lands, whichever that turns out to be. It is deliberately not disjunction -- an "any"
        # kind would fire early by construction.
        return all(
            blocker_is_resolved("symbol", one.strip(), repo_root)
            for one in target.split(",")
            if one.strip()
        )
    if kind == "path":
        return (repo_root / target).exists()
    if kind == "command":
        # Resolved when the command exits 0 from the repo root. For a blocker that is a defect
        # in existing tooling rather than a missing name: the tool's own behaviour is the only
        # honest signal. A leading `python` runs under this interpreter.
        import shlex
        import subprocess
        import sys

        argv = shlex.split(target)
        if argv and argv[0] == "python":
            argv[0] = sys.executable
        # Seam 3: the timeout is a knob, not a constant calibrated on one box. A command that
        # does not finish has not exited 0, so it reads as unresolved - a slow box must not
        # turn a still-open blocker into a crashed gate (PERF-11's run outlasts 300 s under load).
        import os

        timeout_s = float(os.environ.get("HARNESS_BLOCKER_COMMAND_TIMEOUT_S", "300"))
        try:
            completed = subprocess.run(argv, cwd=repo_root, capture_output=True,
                                       timeout=timeout_s)
        except subprocess.TimeoutExpired:
            return False
        return completed.returncode == 0
    raise ValueError(
        f"unknown written-ahead blocker kind {kind!r}. Add a branch here when adding a kind, "
        f"or the gate reads it as unresolved and never fires."
    )


class NotImplementedYet(AssertionError):
    """The thing under test has not been built yet.

    `AssertionError` so pytest reports a failure rather than an error, and so the message
    lands in the failure summary where a reader will actually see which issue is blocking.
    """


def require(module_path: str, *names: str, issue: str | None = None) -> Any:
    """Import `module_path` and return the named symbols, or fail with a stated reason.

    Call this inside a test body, never at module scope::

        Provider, FixtureMissingError = require(
            PROVIDER_MODULE, "RecordedFixtureProvider", "FixtureMissingError", issue="#18"
        )

    Returns a single symbol when one name is given, a tuple otherwise; the module itself when
    no names are given.
    """
    blocked_by = f" (blocked on {issue})" if issue else ""
    try:
        module = importlib.import_module(module_path)
    except ModuleNotFoundError as exc:
        # Only swallow the absence of the target itself. A ModuleNotFoundError raised from
        # *inside* a module that does exist is a real defect and must not be reported as
        # "not implemented yet".
        if exc.name is not None and (
            exc.name == module_path or module_path.startswith(exc.name + ".")
        ):
            raise NotImplementedYet(
                f"{module_path} does not exist yet{blocked_by}. This test is written ahead "
                f"of its implementation (test plan §8.2) and is expected to fail until it "
                f"lands."
            ) from None
        raise

    if not names:
        return module

    missing = [n for n in names if not hasattr(module, n)]
    if missing:
        raise NotImplementedYet(
            f"{module_path} exists but does not define "
            f"{', '.join(repr(n) for n in missing)}{blocked_by}."
        )

    resolved = tuple(getattr(module, n) for n in names)
    return resolved[0] if len(resolved) == 1 else resolved


def require_attr(owner: Any, name: str, issue: str | None = None) -> Any:
    """The same idea for a method arriving later on a class that already exists.

    `require()` cannot express this: `aeh.conf` is importable and `RunConfig` is defined, so a
    module-level check says "resolved" while `profile_summary` is still months away.
    """
    attr = getattr(owner, name, None)
    if attr is None:
        blocked_by = f" (blocked on {issue})" if issue else ""
        raise NotImplementedYet(
            f"{getattr(owner, '__name__', owner)!s} exists but has no {name!r} yet{blocked_by}. "
            f"This test is written ahead of its implementation (test plan §8.2)."
        )
    return attr


def require_path(path: Any, what: str, issue: str | None = None) -> Any:
    """The same idea for a data artifact — a corpus, a manifest, a fixture set."""
    if not path.exists():
        blocked_by = f" (blocked on {issue})" if issue else ""
        raise NotImplementedYet(
            f"{what} not found at {path}{blocked_by}. This test is written ahead of the "
            f"artifact it asserts on (test plan §8.2)."
        )
    return path
