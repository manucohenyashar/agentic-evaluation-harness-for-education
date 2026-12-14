"""Editable prompt documents: every model-facing instruction read from ``docs/prompts``.

The grading and OCR prompts have their own loaders (`aeh.judge.grading_prompts`,
`aeh.ocr_prompts`). This module is the shared reader for the rest of the model-facing
instructions: the authoring and setup steps, evidence extraction, synthesis, the manuals
assistant, the ingest analysis calls, the legacy judge contracts, calibration and the
conformance probe. Each instruction lives in one fenced ``text`` block under a ``##`` heading
in a Markdown document in ``docs/prompts``; editing that block changes what the next call
sends, with no code change.

The grammar is deliberately the same one the grading and OCR documents use: exactly one
fenced block under the named heading, before the next ``##`` heading. A missing document, a
missing/duplicate/empty section, a wrongly fenced block, or invalid UTF-8 raises
`PromptDocumentError` naming the file — never a silent fallback to an embedded copy.

Location, in order, all offline:

1. ``HARNESS_PROMPT_DOCS_DIR`` when set. It must name the directory holding the documents;
   a missing file there is an error, not a reason to fall back.
2. The source checkout's ``docs/prompts`` beside this module.
3. ``docs/prompts`` under the working directory when that directory is a checkout.
4. The copy packaged in the wheel (``aeh/prompts``), for an installed deployment with no
   checkout beside it.

The separate knob from `HARNESS_GRADING_PROMPTS_DIR` is intentional: that older knob may name
a directory holding only the grading or only the OCR documents, and importing a package that
needs the authoring or setup prompts must not fail in that configuration.
"""

from __future__ import annotations

import os
import re
from importlib.resources import files as package_files
from pathlib import Path

#: The environment knob naming the directory that holds the general prompt documents (seam 3).
PROMPT_DOCS_DIR_ENV = "HARNESS_PROMPT_DOCS_DIR"

_DEFAULT_HEADING = "System prompt"

_FENCE = re.compile(
    r"^```([A-Za-z0-9_-]*)[ \t]*\r?\n(.*?)^```[ \t]*$",
    re.DOTALL | re.MULTILINE,
)
_NEXT_HEADING = re.compile(r"^##[ \t]+\S", re.MULTILINE)


class PromptDocumentError(ValueError):
    """A prompt document is missing, or a section the code needs cannot be read from it."""


def _configured_directory() -> Path | None:
    configured = os.environ.get(PROMPT_DOCS_DIR_ENV, "").strip()
    return Path(configured) if configured else None


def _select_source(filename: str) -> tuple[object, str]:
    """The selected document and its printable path; never a silent fallback."""
    configured = _configured_directory()
    if configured is not None:
        path = configured / filename
        if not path.is_file():
            raise PromptDocumentError(
                f"the prompt document {path} does not exist. {PROMPT_DOCS_DIR_ENV} must name "
                f"the directory holding {filename}; no built-in fallback is used."
            )
        return path, str(path)

    beside = Path(__file__).resolve().parents[2] / "docs" / "prompts"
    if (beside / filename).is_file():
        return beside / filename, str(beside / filename)

    working = Path.cwd()
    if (working / "pyproject.toml").is_file():
        candidate = working / "docs" / "prompts"
        if (candidate / filename).is_file():
            return candidate / filename, str(candidate / filename)

    try:
        bundled = package_files("aeh").joinpath("prompts", filename)
        if bundled.is_file():
            return bundled, str(bundled)
    except (OSError, TypeError, ModuleNotFoundError):
        pass

    raise PromptDocumentError(
        f"the prompt document {filename} was not found in the source checkout, the "
        f"working-directory checkout, or the installed package. Set {PROMPT_DOCS_DIR_ENV} "
        "to the directory that holds it."
    )


def _read(source: object, printable: str) -> str:
    try:
        return source.read_text(encoding="utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as error:
        raise PromptDocumentError(
            f"the prompt document {printable} is not valid UTF-8 ({error})."
        ) from error
    except OSError as error:
        raise PromptDocumentError(
            f"the prompt document {printable} cannot be read ({error})."
        ) from error


def _block(markdown: str, heading: str, printable: str) -> str:
    pattern = re.compile(r"^##[ \t]+" + re.escape(heading) + r"[ \t]*$", re.MULTILINE)
    headings = list(pattern.finditer(markdown))
    if not headings:
        raise PromptDocumentError(
            f"the prompt document {printable} has no '## {heading}' section."
        )
    if len(headings) > 1:
        raise PromptDocumentError(
            f"the prompt document {printable} has {len(headings)} '## {heading}' sections; "
            "exactly one is required."
        )
    rest = markdown[headings[0].end():]
    following = _NEXT_HEADING.search(rest)
    body = rest[: following.start()] if following else rest
    fences = list(_FENCE.finditer(body))
    if not fences:
        raise PromptDocumentError(
            f"the prompt document {printable} has no fenced block under '## {heading}'."
        )
    if len(fences) > 1:
        raise PromptDocumentError(
            f"the prompt document {printable} has {len(fences)} fenced blocks under "
            f"'## {heading}'; exactly one is required."
        )
    fence = fences[0]
    if fence.group(1) != "text":
        raise PromptDocumentError(
            f"the block under '## {heading}' in {printable} is fenced as "
            f"{fence.group(1)!r}; expected 'text'."
        )
    text = fence.group(2).rstrip("\n")
    if not text.strip():
        raise PromptDocumentError(
            f"the '## {heading}' block in {printable} is empty."
        )
    return text


def load_prompt(filename: str, *, heading: str = _DEFAULT_HEADING) -> str:
    """Read and validate one instruction from a prompt document in ``docs/prompts``."""
    source, printable = _select_source(filename)
    return _block(_read(source, printable), heading, printable)


__all__ = [
    "PROMPT_DOCS_DIR_ENV",
    "PromptDocumentError",
    "load_prompt",
]
