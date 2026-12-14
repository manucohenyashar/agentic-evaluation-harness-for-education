"""The environment knobs that tune judging."""

from __future__ import annotations


# --- vocabulary ----------------------------------------------------------------------------------

#: The strike budget's env knob (`FR-JUDGE-10`): production default three, adjustable
#: per environment without a code change — the third seam. Read at call time, like
#: every knob here.
MAX_ATTEMPTS_ENV = "HARNESS_JUDGE_MAX_ATTEMPTS"


#: The sampling temperature's knob (§3.10 Configuration: `JUDGE_TEMPERATURE`,
#: Assumption 0). Judgment is a temperature-zero task; the knob exists so an
#: environment can move it without a code change — and because the fixture key is the
#: render plus the parameters, a moved knob moves the key (a recorded fixture misses
#: rather than mis-replays). Read at call time. NOT a determinism guarantee
#: (CT-JUDGE-15's wording).
TEMPERATURE_ENV = "HARNESS_JUDGE_TEMPERATURE"


JUDGE_TEMPERATURE = 0.0


#: The output cap's knob (§3.10 Configuration: `JUDGE_MAX_OUTPUT_TOKENS`, Assumption
#: 400). SHIPPED DEFAULT: unset — no explicit cap is sent, and the backend's own
#: default governs. Disclosed reason: the provider fixture key is the fully-assembled
#: request (CT-PROV-05), so an always-on cap would move every recorded key away from
#: the render the tests record; the knob carries the design's assumed value where an
#: environment wants it. Set to a positive integer to cap; there is no unset-and-zero
#: conflation (a zero override refuses, the `_env_int` posture).
MAX_OUTPUT_TOKENS_ENV = "HARNESS_JUDGE_MAX_OUTPUT_TOKENS"


#: The exemplar-order salt's knob (`FR-JUDGE-08`): the permutation of a criterion's
#: exemplars is keyed on (question, criterion) plus this salt, so the order is fixed
#: within a batch and differs across batches while staying reproducible for fixture
#: recording. Read at call time.
EXEMPLAR_SEED_ENV = "HARNESS_JUDGE_EXEMPLAR_SEED"


_EXEMPLAR_SEED_DEFAULT = "judge-prompt/4"  # frozen salt; do not change with the prompt version


