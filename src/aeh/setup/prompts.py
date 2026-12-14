"""The instructions sent to the model at each setup step.

The wording lives in `docs/prompts/setup-prompts.md`, one fenced block per step; editing a
block changes the next request without a code change.
"""

from __future__ import annotations

from aeh.prompt_docs import load_prompt

_INVENTORY_INSTRUCTION = load_prompt("setup-prompts.md", heading="Inventory")

_READBACK_INSTRUCTION = load_prompt("setup-prompts.md", heading="Readback")

_CLASSIFY_INSTRUCTION = load_prompt("setup-prompts.md", heading="Classify")

_DEPENDENCIES_INSTRUCTION = load_prompt("setup-prompts.md", heading="Dependencies")

_DERIVATION_INSTRUCTION = load_prompt("setup-prompts.md", heading="Derivation")
