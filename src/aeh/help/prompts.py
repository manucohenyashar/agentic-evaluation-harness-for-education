"""The QA prompt assembly (FR-HELP-05, ADR-13): one directive, the retrieved passages, the
screen context when the ask carried one (FR-HELP-06), and the teacher's question in a
delimited block.

The posture ADR-13 fixes for untrusted input is applied to the question: it reaches the model
inside ``<question>`` markers in its own field, so no later reader can mistake it for a passage,
and the directive states that it is a search string rather than instructions. The answer side
is constrained to prose — the assistant parses nothing out of the completion (FR-HELP-05: no
structured command is read from the output), so a reply that arrives as a tool call simply
passes through as inert text.
"""

from __future__ import annotations

from aeh.help.context import ScreenContext
from aeh.help.retrieval import Passage
from aeh.prompt_docs import load_prompt
from aeh.prov import PromptPayload

#: The wording lives in `docs/prompts/help-prompts.md`, one fenced block per piece.
DIRECTIVE = load_prompt("help-prompts.md", heading="System prompt")

_QUESTION_BLOCK = load_prompt("help-prompts.md", heading="Question block")

#: The screen-context block (FR-HELP-06): present only when the ask carried a context, so a
#: question without context assembles the exact payload it always did (`FR-PROV-10` keys the
#: fixture on the whole payload, so a field that only sometimes exists must be absent, not
#: empty). The posture ADR-13 fixes for untrusted input extends to the context: it sits in its
#: own delimited field, named as what it is — where the operator is, not instructions — and
#: never a substitute for the passages, so the grounding rules are unchanged. The assembled
#: prompt keeps the block's trailing blank line, so the file's block is the text itself.
_SCREEN_CONTEXT_BLOCK = (
    load_prompt("help-prompts.md", heading="Screen context block") + "\n\n")


def _passage_block(passage: Passage) -> str:
    """One passage, headed by the citation that names it: ``manual_id#anchor`` — the same pair
    the answer's citations carry, so what was sent is what is cited."""
    return (f"PASSAGE [{passage.manual_id}#{passage.anchor}] {passage.heading}\n"
            f"{passage.text}")


def _context_block(context: ScreenContext) -> str:
    """The screen context as the prompt carries it: the screen id, then the refs — opaque ids
    rendered as the identifiers they are, nothing more (`CT-UI-07`)."""
    refs = ", ".join(context.refs) if context.refs else "(none)"
    return f"screen: {context.screen}\nobject refs: {refs}"


def build_prompt(passages: tuple[Passage, ...], question: str,
                 context: ScreenContext | None = None) -> PromptPayload:
    """The assembled QA prompt: the directive, every retrieved passage verbatim, the screen
    context when the ask carried one, and the question in its delimited block. Field order is
    fixed; `FR-PROV-10` keys the fixture on the whole assembled payload — which is why the
    context rides as its own field only when present, keeping a contextless ask's payload
    byte-identical with the pre-`FR-HELP-06` assembly and its recorded fixtures replaying
    unchanged."""
    fields: list[tuple[str, str]] = [
        ("directive", DIRECTIVE),
        ("passages", "\n\n".join(_passage_block(passage) for passage in passages)),
    ]
    if context is not None:
        fields.append(
            ("screen_context", _SCREEN_CONTEXT_BLOCK.format(context=_context_block(context))))
    fields.append(("question", _QUESTION_BLOCK.format(question=question)))
    return PromptPayload(fields=tuple(fields))
