"""Prompt documents shared by the authoring reasoning steps."""

from __future__ import annotations

from aeh.prompt_docs import load_prompt

#: The repair wrapper every step uses on a re-ask; `{complaint}` is the validator's reason.
STEP_REPAIR_TEMPLATE = load_prompt("author-prompts.md", heading="Step repair")

__all__ = ["STEP_REPAIR_TEMPLATE"]
