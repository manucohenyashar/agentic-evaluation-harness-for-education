"""The two editable OCR instructions, read from the grading prompt documents.

`docs/prompts/ocr-grading-prompt.md` owns the examination/submission page reader's instruction and
`docs/prompts/ocr-authoring-prompt.md` owns the teacher-document scan reader's instruction.
Each file carries the instruction in one fenced ``text`` block under ``## System prompt``;
editing that block changes what the next operation sends, without a code change.

Resolution order is deliberate. An explicit ``HARNESS_GRADING_PROMPTS_DIR`` selects a
directory and fails rather than falling back when the file is unusable. Otherwise a source
checkout's ``docs/prompts`` wins over the copy packaged in the wheel, so editing the checkout
takes effect without reinstalling. The packaged copy is for installed deployments with no
checkout beside them. All three are offline reads.

The instruction is **snapshotted** by the caller at the start of one logical operation — one
document ingestion, one revision, or one authoring extraction — and carried through retries
and re-requests. The version identifies the exact instruction text: an unchanged baseline
keeps its historical identity, while an edited instruction gets a digest-derived identity so
different text can never be recorded under the old name.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from importlib.resources import files as package_files
from pathlib import Path

#: The same directory knob the grading prompts use; declared here so this loader has no
#: dependency on the judge package (the judge package imports `aeh.ingest`, which imports
#: this module).
GRADING_PROMPTS_DIR_ENV = "HARNESS_GRADING_PROMPTS_DIR"

INGEST_PROMPT_FILE = "ocr-grading-prompt.md"
AUTHORING_PROMPT_FILE = "ocr-authoring-prompt.md"

#: The identities that name the instructions as shipped. An unchanged prompt keeps its
#: identity, so existing recordings replay; the caller passes the live constant so a test
#: that changes it still observes the change. The 2026-12-14 revision added handwriting,
#: table, layout and continuation rules, so it takes a new baseline instead of the old name.
INGEST_BASELINE_VERSION = "ingest-transcribe-v6"
AUTHORING_BASELINE_VERSION = "aeh-author/transcribe/2"

#: The SHA-256 of each baseline instruction, byte for byte (line endings normalized to LF).
#: These are identifiers, not prompt copies: the text itself lives only in the documents.
INGEST_BASELINE_SHA256 = (
    "71732c873465a7ffc83074f1e256c8a2e21d1ede6cdc9f06539d40c1a7662f21"
)
AUTHORING_BASELINE_SHA256 = (
    "27454abca40c98b5247757e7c326c14809540ef7aa16b7595b3789a85179ca80"
)

_SYSTEM_PROMPT_HEADING = re.compile(r"^##[ \t]+System prompt[ \t]*$", re.MULTILINE)
_NEXT_HEADING = re.compile(r"^##[ \t]+\S", re.MULTILINE)
_FENCE = re.compile(
    r"^```([A-Za-z0-9_-]*)[ \t]*\r?\n(.*?)^```[ \t]*$",
    re.DOTALL | re.MULTILINE,
)


class OcrPromptError(ValueError):
    """A selected OCR prompt file is missing or cannot supply exactly one instruction."""


@dataclass(frozen=True)
class OcrPrompt:
    """One OCR instruction as one operation will send it, with its provenance."""

    instruction: str
    version: str
    source: str


def _configured_directory() -> Path | None:
    configured = os.environ.get(GRADING_PROMPTS_DIR_ENV, "").strip()
    return Path(configured) if configured else None


def _checkout_directory(filename: str) -> Path | None:
    """The checkout's ``docs/prompts`` when it is the current tree or the working directory."""
    beside = Path(__file__).resolve().parents[2] / "docs" / "prompts"
    if (beside / filename).is_file():
        return beside
    working = Path.cwd()
    if (working / "pyproject.toml").is_file():
        candidate = working / "docs" / "prompts"
        if (candidate / filename).is_file():
            return candidate
    return None


def _select_source(filename: str) -> tuple[object, str]:
    """The selected file and its printable path; never a silent fallback."""
    configured = _configured_directory()
    if configured is not None:
        path = configured / filename
        if not path.is_file():
            raise OcrPromptError(
                f"the selected OCR prompt file {path} does not exist. "
                f"{GRADING_PROMPTS_DIR_ENV} must name the directory holding {filename}; "
                "no built-in fallback is used."
            )
        return path, str(path)
    checkout = _checkout_directory(filename)
    if checkout is not None:
        return checkout / filename, str(checkout / filename)
    try:
        bundled = package_files("aeh").joinpath("ocr_prompts", filename)
        if bundled.is_file():
            return bundled, str(bundled)
    except (OSError, TypeError, ModuleNotFoundError):
        pass
    raise OcrPromptError(
        f"the OCR prompt file {filename} was not found in the source checkout, the "
        f"working-directory checkout, or the installed package. Set "
        f"{GRADING_PROMPTS_DIR_ENV} to the directory that holds it."
    )


def _read(source: object, printable: str) -> str:
    try:
        return source.read_text(encoding="utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as error:
        raise OcrPromptError(
            f"the OCR prompt file {printable} is not valid UTF-8 ({error})."
        ) from error
    except OSError as error:
        raise OcrPromptError(
            f"the OCR prompt file {printable} cannot be read ({error})."
        ) from error


def _instruction(markdown: str, printable: str) -> str:
    headings = list(_SYSTEM_PROMPT_HEADING.finditer(markdown))
    if not headings:
        raise OcrPromptError(
            f"the OCR prompt file {printable} has no '## System prompt' section."
        )
    if len(headings) > 1:
        raise OcrPromptError(
            f"the OCR prompt file {printable} has {len(headings)} '## System prompt' "
            "sections; exactly one is required."
        )
    rest = markdown[headings[0].end():]
    following = _NEXT_HEADING.search(rest)
    body = rest[: following.start()] if following else rest
    fences = list(_FENCE.finditer(body))
    if not fences:
        raise OcrPromptError(
            f"the OCR prompt file {printable} has no fenced block under "
            "'## System prompt'."
        )
    if len(fences) > 1:
        raise OcrPromptError(
            f"the OCR prompt file {printable} has {len(fences)} fenced blocks under "
            "'## System prompt'; exactly one is required."
        )
    fence = fences[0]
    if fence.group(1) != "text":
        raise OcrPromptError(
            f"the block under '## System prompt' in {printable} is fenced as "
            f"{fence.group(1)!r}; expected 'text'."
        )
    text = fence.group(2).rstrip("\n")
    if not text.strip():
        raise OcrPromptError(
            f"the '## System prompt' block in {printable} is empty."
        )
    return text


def _identity(instruction: str, baseline_version: str, baseline_sha256: str,
              edited_prefix: str) -> str:
    digest = hashlib.sha256(instruction.encode("utf-8")).hexdigest()
    if digest == baseline_sha256:
        return baseline_version
    return f"{edited_prefix}sha256-{digest[:16]}"


def load_ocr_prompt(
    filename: str, *, baseline_version: str, baseline_sha256: str, edited_prefix: str,
) -> OcrPrompt:
    """Read and validate one OCR instruction, with an identity derived from its text."""
    source, printable = _select_source(filename)
    instruction = _instruction(_read(source, printable), printable)
    return OcrPrompt(
        instruction=instruction,
        version=_identity(instruction, baseline_version, baseline_sha256, edited_prefix),
        source=printable,
    )


def load_ingest_prompt(*, baseline_version: str = INGEST_BASELINE_VERSION) -> OcrPrompt:
    """The examination/submission page instruction, snapshotted for one operation."""
    return load_ocr_prompt(
        INGEST_PROMPT_FILE,
        baseline_version=baseline_version,
        baseline_sha256=INGEST_BASELINE_SHA256,
        edited_prefix="ingest-transcribe-",
    )


def load_authoring_prompt(
    *, baseline_version: str = AUTHORING_BASELINE_VERSION,
) -> OcrPrompt:
    """The teacher-document scan instruction, snapshotted for one extraction."""
    return load_ocr_prompt(
        AUTHORING_PROMPT_FILE,
        baseline_version=baseline_version,
        baseline_sha256=AUTHORING_BASELINE_SHA256,
        edited_prefix="aeh-author/transcribe/",
    )


__all__ = [
    "AUTHORING_BASELINE_SHA256",
    "AUTHORING_BASELINE_VERSION",
    "AUTHORING_PROMPT_FILE",
    "INGEST_BASELINE_SHA256",
    "INGEST_BASELINE_VERSION",
    "INGEST_PROMPT_FILE",
    "OcrPrompt",
    "OcrPromptError",
    "load_authoring_prompt",
    "load_ingest_prompt",
    "load_ocr_prompt",
]
