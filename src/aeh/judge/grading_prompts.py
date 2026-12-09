"""The grading prompts, read from `docs/grading/*.md` — the one place they are written.

`docs/grading/llm-judge-prompt.md`, `escalation-judge-prompt.md` and `jev-prompt.md` own the
wording of every grading prompt a `judge-prompt/7` run sends: the panel judges' system prompt
and per-criterion message, the escalation judges' system prompt, and Jev's preamble, state
template and question texts. Tuning a prompt is an edit to those files and nothing else.

The files are parsed, never `str.format`-ted: the braces in them hold descriptions of what goes
there ("{the one thing being judged}"), not field names. Each piece is the first fenced block
under its `##` heading. The per-criterion and state templates are read as a list of sections
(a header line followed by its placeholder lines), and the code fills each section it knows by
its header and omits a section whose value is empty, as the docs ask. A header the code does
not know is refused when the files are loaded — at run start, never mid-run — so a template
edit that the code cannot honour fails loudly instead of being sent half-filled.

Location: `HARNESS_GRADING_PROMPTS_DIR` when set, else the repository's `docs/grading` (found
from this file). The prompts are read once per process and cached, so one run never mixes two
versions of a prompt; restart the console to pick up an edit. `GradingPrompts.digest` names the
exact text a process used.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aeh.ingest import UNTRUSTED_CLOSE, UNTRUSTED_OPEN

#: The environment knob naming the directory that holds the three prompt files (seam 3).
GRADING_PROMPTS_DIR_ENV = "HARNESS_GRADING_PROMPTS_DIR"

LLM_JUDGE_FILE = "llm-judge-prompt.md"
ESCALATION_JUDGE_FILE = "escalation-judge-prompt.md"
JEV_FILE = "jev-prompt.md"


class GradingPromptsError(ValueError):
    """The grading prompt files are missing, or a piece the code needs cannot be read from them."""


# --- the template grammar --------------------------------------------------------------------------

#: The section headers the code knows how to fill, by the key the renderer supplies. A header
#: matches when the template's header line starts with the key's text (so "Reference solution
#: (one full-mark answer)" is the reference-solution section, whatever its parenthesis says).
KNOWN_SECTIONS: tuple[tuple[str, str], ...] = (
    ("Criterion", "criterion"),
    ("Question", "question"),
    ("Source material", "source_material"),
    ("Reference solution", "reference_solution"),
    ("Conditions", "conditions"),
    ("Bands", "bands"),
    ("Worked examples", "worked_examples"),
    ("Extracted evidence", "evidence"),
    ("Submission", "submission"),
)

#: Slot lines (a whole line in braces outside any section) the code fills.
KNOWN_SLOTS: dict[str, str] = {"{preamble}": "preamble"}


@dataclass(frozen=True)
class TemplateItem:
    """One piece of a parsed template: a fence tag line, a slot line, or a section."""

    kind: str  # "tag" | "slot" | "section"
    key: str  # the tag text, the slot key or the section key
    header: str = ""  # a section's header line, as written in the doc


@dataclass(frozen=True)
class Template:
    """A parsed message template: its pieces in order."""

    items: tuple[TemplateItem, ...]

    def render_parts(self, values: dict[str, str | None]) -> tuple[str, str]:
        """`(trusted, untrusted)`: the message before the opening fence tag, and the fenced block
        from the opening tag to the closing tag inclusive. A section or slot whose value is
        missing or blank is omitted (the docs: "Omit fields that are empty"). Sections are
        separated by a blank line, and each fence tag sits on its own line against the fenced
        content, as the docs lay it out."""
        trusted: list[str] = []
        fenced: list[str] = []
        target = trusted
        for item in self.items:
            if item.kind == "tag":
                target = fenced
                continue
            value = values.get(item.key)
            if value is None or not str(value).strip():
                continue
            target.append(str(value) if item.kind == "slot" else f"{item.header}\n{value}")
        block = UNTRUSTED_OPEN + "\n" + "\n\n".join(fenced) + "\n" + UNTRUSTED_CLOSE
        return "\n\n".join(trusted), block

    def render(self, values: dict[str, str | None]) -> str:
        """The whole message: the trusted part, a blank line, then the fenced block."""
        trusted, block = self.render_parts(values)
        return f"{trusted}\n\n{block}" if trusted else block

    @property
    def section_keys(self) -> tuple[str, ...]:
        return tuple(item.key for item in self.items if item.kind == "section")


def _section_key(header: str, *, where: str) -> str:
    for text, key in KNOWN_SECTIONS:
        if header == text or header.startswith(text + " ") or header.startswith(text + "("):
            return key
    raise GradingPromptsError(
        f"{where}: the template section {header!r} is not one the grading code can fill "
        f"(known: {', '.join(text for text, _ in KNOWN_SECTIONS)}). Rename it to a known "
        f"section, or add it to the code before using it.")


def parse_template(text: str, *, where: str) -> Template:
    """Parse a message template into sections, slots and fence tags (see the module docstring)."""
    items: list[TemplateItem] = []
    in_section = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            in_section = False
            continue
        if line in (UNTRUSTED_OPEN, UNTRUSTED_CLOSE):
            items.append(TemplateItem("tag", line))
            in_section = False
            continue
        if not in_section and line.startswith("{") and line.endswith("}"):
            if line not in KNOWN_SLOTS:
                raise GradingPromptsError(f"{where}: the template slot {line!r} is not one the "
                                          f"grading code can fill (known: {sorted(KNOWN_SLOTS)}).")
            items.append(TemplateItem("slot", KNOWN_SLOTS[line]))
            continue
        if not in_section:
            items.append(TemplateItem("section", _section_key(line, where=where), header=line))
            in_section = True
        # Lines after a header are its placeholders: the code supplies the value instead.
    template = Template(tuple(items))
    tags = [item.key for item in template.items if item.kind == "tag"]
    if tags != [UNTRUSTED_OPEN, UNTRUSTED_CLOSE]:
        raise GradingPromptsError(
            f"{where}: the template must fence the student's work in exactly one "
            f"{UNTRUSTED_OPEN} ... {UNTRUSTED_CLOSE} block; found tags {tags}.")
    if template.items[-1].key != UNTRUSTED_CLOSE:
        raise GradingPromptsError(
            f"{where}: nothing may follow {UNTRUSTED_CLOSE}: the student's work is the last "
            f"thing in the message, so nothing after it can be reframed by it.")
    keys = template.section_keys
    if "submission" not in keys:
        raise GradingPromptsError(f"{where}: the template has no Submission section.")
    # Everything from the opening tag on is untrusted, and nothing trusted may follow it.
    opened = False
    for item in template.items:
        if item.kind == "tag":
            opened = item.key == UNTRUSTED_OPEN
            continue
        if item.kind == "section" and item.key in ("evidence", "submission") and not opened:
            raise GradingPromptsError(
                f"{where}: the {item.header!r} section must sit inside the untrusted block.")
        if item.kind == "section" and item.key not in ("evidence", "submission") and opened:
            raise GradingPromptsError(
                f"{where}: the trusted section {item.header!r} sits inside the untrusted block.")
    return template


# --- reading the markdown --------------------------------------------------------------------------

_FENCE = re.compile(r"^```([A-Za-z0-9_-]*)[ \t]*\r?\n(.*?)^```[ \t]*$", re.DOTALL | re.MULTILINE)


def fenced_block(markdown: str, heading: str, *, where: str, language: str | None = None) -> str:
    """The first fenced block under the `## {heading}` heading, before the next `## ` heading."""
    pattern = re.compile(r"^##[ \t]+" + re.escape(heading) + r"[ \t]*$", re.MULTILINE)
    match = pattern.search(markdown)
    if match is None:
        raise GradingPromptsError(f"{where}: no '## {heading}' heading.")
    rest = markdown[match.end():]
    following = re.search(r"^##[ \t]+\S", rest, re.MULTILINE)
    body = rest[: following.start()] if following else rest
    fence = _FENCE.search(body)
    if fence is None:
        raise GradingPromptsError(f"{where}: no fenced block under '## {heading}'.")
    if language is not None and fence.group(1) != language:
        raise GradingPromptsError(
            f"{where}: the block under '## {heading}' is fenced as {fence.group(1)!r}, "
            f"expected {language!r}.")
    return fence.group(2).rstrip("\n").replace("\r\n", "\n")


# --- the Jev question texts ------------------------------------------------------------------------


@dataclass(frozen=True)
class NoulText:
    """A yes/no question's wording: the statement and what counts as true and as false."""

    instructions: str
    when_true: str | None
    when_false: str | None


_SPAN_LETTER = "{letter}"
_SPAN_CONDITION = "{the condition}"
_BAND_CHECK_SHAPE = re.compile(r"^\{the criterion, as a question: (?P<question>.+)\}$")
#: How the band question asks about the criterion when the doc's placeholder only shows its
#: shape ("How fully does the answer ...?"): the "..." is filled with this phrase. The criterion
#: itself is not repeated in the question, because it is already the state's Criterion field
#: and its numerals would trip the decision request's rubric scan.
BAND_CHECK_FILL = "meet the criterion stated above"


def _noul_text(questions: dict[str, Any], key: str, *, where: str) -> NoulText:
    entry = questions.get(key)
    if not isinstance(entry, dict) or entry.get("type") != "noul":
        raise GradingPromptsError(f"{where}: the question template has no noul {key!r} question.")
    instructions = entry.get("instructions")
    if not isinstance(instructions, str) or not instructions.strip():
        raise GradingPromptsError(f"{where}: {key!r} has no instructions.")
    criteria = entry.get("criteria") or {}
    if not isinstance(criteria, dict):
        raise GradingPromptsError(f"{where}: {key!r} criteria must be an object.")
    return NoulText(instructions, criteria.get("true"), criteria.get("false"))


@dataclass(frozen=True)
class JevTexts:
    """The decision request's wording, from `jev-prompt.md`."""

    preamble: str
    state: Template
    attempted: NoulText
    addressed_to_marker: NoulText
    band_check: str
    span: str  # with `{letter}` and `{the condition}` still in it

    def span_instructions(self, letter: str, condition: str) -> str:
        return self.span.replace(_SPAN_LETTER, letter).replace(_SPAN_CONDITION, condition)


def _jev_texts(markdown: str, *, where: str) -> JevTexts:
    preamble = fenced_block(markdown, "Preamble", where=where, language="text")
    state = parse_template(fenced_block(markdown, "State template", where=where, language="text"),
                           where=f"{where} state template")
    if not any(item.kind == "slot" and item.key == "preamble" for item in state.items):
        raise GradingPromptsError(f"{where}: the state template has no {{preamble}} slot.")
    raw = fenced_block(markdown, "Question template", where=where, language="json")
    try:
        questions = json.loads(raw)
    except ValueError as error:
        raise GradingPromptsError(f"{where}: the question template is not valid JSON: {error}") from error
    if not isinstance(questions, dict):
        raise GradingPromptsError(f"{where}: the question template must be a JSON object.")
    band = questions.get("band_check")
    if not isinstance(band, dict) or not isinstance(band.get("instructions"), str):
        raise GradingPromptsError(f"{where}: the question template has no band_check question.")
    band_text = band["instructions"].strip()
    shape = _BAND_CHECK_SHAPE.match(band_text)
    if shape is not None:
        band_text = shape.group("question").replace("...", BAND_CHECK_FILL)
    if "{" in band_text or "}" in band_text:
        raise GradingPromptsError(f"{where}: band_check instructions still hold a placeholder: {band_text!r}.")
    span_entry = next((value for key, value in questions.items()
                       if key.startswith("span_") and isinstance(value, dict)), None)
    if span_entry is None or not isinstance(span_entry.get("instructions"), str):
        raise GradingPromptsError(f"{where}: the question template has no span question.")
    span = span_entry["instructions"]
    for token in (_SPAN_LETTER, _SPAN_CONDITION):
        if token not in span:
            raise GradingPromptsError(f"{where}: the span question's instructions lack {token}.")
    return JevTexts(
        preamble=preamble,
        state=state,
        attempted=_noul_text(questions, "attempted", where=where),
        addressed_to_marker=_noul_text(questions, "addressed_to_marker", where=where),
        band_check=band_text,
        span=span,
    )


# --- the loaded set --------------------------------------------------------------------------------


def _refuse_score_numerals(jev: JevTexts) -> None:
    """Refuse, at load, a Jev text that the decision request's rubric scan would refuse on every
    unit (FR-JUDGE-03/25): a numeral in the preamble or a question's fixed wording. Without this,
    a tuning edit such as "worth 2" would quietly make every unit ineligible and turn Jev off for
    the run, one unit at a time."""
    from .decision_engine import _offending_numeral

    texts = [("preamble", jev.preamble), ("band_check", jev.band_check),
             ("span question", jev.span.replace(_SPAN_LETTER, "").replace(_SPAN_CONDITION, ""))]
    for key, noul in (("attempted", jev.attempted), ("addressed_to_marker", jev.addressed_to_marker)):
        texts.extend((f"{key} {part}", text) for part, text in
                     (("instructions", noul.instructions), ("true", noul.when_true),
                      ("false", noul.when_false)) if text)
    for where, text in texts:
        numeral = _offending_numeral(text, rubric=True)
        if numeral is not None:
            raise GradingPromptsError(
                f"{JEV_FILE}: the {where} text carries the numeral {numeral!r}. Jev requests may "
                f"carry no numerals in their fixed wording (FR-JUDGE-03/25); write it in words.")


@dataclass(frozen=True)
class GradingPrompts:
    """Every grading prompt a `judge-prompt/7` run sends, as read from the docs."""

    judge_system: str
    judge_message: Template
    escalation_system: str
    jev: JevTexts
    digest: str
    directory: str


def default_directory() -> Path:
    """`HARNESS_GRADING_PROMPTS_DIR`, else the repository's `docs/grading` beside this source
    tree, else `docs/grading` under the working directory (an installed, non-editable copy of
    the package has no repository beside it; the console is launched from the checkout)."""
    configured = os.environ.get(GRADING_PROMPTS_DIR_ENV, "").strip()
    if configured:
        return Path(configured)
    beside = Path(__file__).resolve().parents[3] / "docs" / "grading"
    if (beside / LLM_JUDGE_FILE).is_file():
        return beside
    return Path.cwd() / "docs" / "grading"


def load_grading_prompts(directory: Path | str | None = None) -> GradingPrompts:
    """Read and check the three prompt files. Raises `GradingPromptsError` naming what is wrong."""
    root = Path(directory) if directory is not None else default_directory()
    texts: dict[str, str] = {}
    for name in (LLM_JUDGE_FILE, ESCALATION_JUDGE_FILE, JEV_FILE):
        path = root / name
        try:
            texts[name] = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        except OSError as error:
            raise GradingPromptsError(
                f"the grading prompt file {path} cannot be read ({error}). Set "
                f"{GRADING_PROMPTS_DIR_ENV} to the folder holding {LLM_JUDGE_FILE}, "
                f"{ESCALATION_JUDGE_FILE} and {JEV_FILE}.") from error
    judge_system = fenced_block(texts[LLM_JUDGE_FILE], "System prompt", where=LLM_JUDGE_FILE,
                                language="text")
    judge_message = parse_template(
        fenced_block(texts[LLM_JUDGE_FILE], "Per-criterion message template",
                     where=LLM_JUDGE_FILE, language="text"),
        where=f"{LLM_JUDGE_FILE} per-criterion message template")
    escalation_system = fenced_block(texts[ESCALATION_JUDGE_FILE], "System prompt",
                                     where=ESCALATION_JUDGE_FILE, language="text")
    jev = _jev_texts(texts[JEV_FILE], where=JEV_FILE)
    _refuse_score_numerals(jev)
    digest = hashlib.sha256(
        "\x00".join((judge_system, escalation_system, jev.preamble,
                     texts[LLM_JUDGE_FILE], texts[ESCALATION_JUDGE_FILE], texts[JEV_FILE])
                    ).encode("utf-8")).hexdigest()
    return GradingPrompts(judge_system, judge_message, escalation_system, jev, digest, str(root))


_CACHE: dict[str, GradingPrompts] = {}


def grading_prompts() -> GradingPrompts:
    """The process's grading prompts: loaded on first use from `default_directory()`, then kept,
    so every call in one process (one run) sends the same text."""
    key = str(default_directory())
    cached = _CACHE.get(key)
    if cached is None:
        cached = _CACHE[key] = load_grading_prompts(key)
    return cached
