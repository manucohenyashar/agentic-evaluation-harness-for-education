"""Plain text to typed blocks without changing a character (FR-AUTHOR-36).

The structure rules are the intake tier's own (FR-AUTHOR-26), so the preview guesses what
the draft guesses. Unlike the draft's blocks, these keep indentation, tabs, bullets and line
breaks, and everything a rule recognized is marked `inferred`.
"""

from __future__ import annotations

import re

from .intake import _anchor, _bounded, _decode_text, _heading_candidate, _is_bullet
from .preview_budget import Budget, SourceCorrupt
from .preview_types import PreviewBlock, PreviewCell, PreviewWarning

_LINE_BREAK = re.compile(r"(\r\n|\r|\n)")
_GUESSED = {
    "heading": "We guessed that this line is a heading",
    "list_item": "We guessed that these lines are a list",
    "table": "We guessed that these lines are a table",
}

#: How common binary files start. Decoding one gives characters, but nobody's text.
_BINARY_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a", b"\x1f\x8b",
                 b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07", b"\x7fELF", b"II*\x00", b"MM\x00*")

Line = tuple[str, str]  # a line's characters, and the line break that ends it


def text_blocks(data: bytes, budget: Budget,
                ) -> tuple[list[PreviewBlock], list[PreviewWarning]]:
    """A TXT source's blocks and warnings. Joining `text + break_after` over the blocks gives
    the decoded text back exactly."""
    if data.startswith(_BINARY_MAGIC):
        raise SourceCorrupt
    budget.spend_bytes(len(data))
    text, fallback = _decode_text("", data)
    if fallback is not None and "\x00" in text:
        # Not UTF-8, and no encoding accounts for its NULs: these are not characters.
        raise SourceCorrupt
    blocks = partition_text(text, budget, page=None, first_ordinal=0, full_rules=True)
    warnings: list[PreviewWarning] = []
    if fallback is not None:
        warnings.append(PreviewWarning("encoding_fallback", fallback.message))
    # Only a fallback decoding replaces characters; U+FFFD in a UTF-8 file is the teacher's
    # own character. A NUL never is: it is how a misread encoding shows.
    unread = "\x00" if fallback is None else "\ufffd"
    if unread in text:
        warnings.extend(
            PreviewWarning(
                "characters_replaced",
                "Some characters here could not be read. Save the file as UTF-8 text and "
                "choose it again.", block=block.ordinal)
            for block in blocks if unread in block.text)
    previous = None
    for block in blocks:
        # One warning per run of list items, one per heading or table.
        if block.inferred and not (block.kind == previous == "list_item"):
            warnings.append(PreviewWarning(
                "structure_guessed",
                _bounded(f"{_GUESSED[block.kind]}{_anchor(_first_line(block.text))}. "
                         "Check it against your file."),
                block=block.ordinal))
        previous = block.kind
    return blocks, warnings


def _first_line(text: str) -> str:
    return _LINE_BREAK.split(text.strip(), maxsplit=1)[0]


def partition_text(text: str, budget: Budget, *, page: int | None, first_ordinal: int,
                   full_rules: bool) -> list[PreviewBlock]:
    """`text` as consecutive blocks. `full_rules` also looks for lists and tables; without it
    only headings are inferred, as the PDF path does (FR-AUTHOR-27)."""
    # Counted before the split, so a file of nothing but line breaks is never taken apart.
    budget.spend_elements(text.count("\n") + text.count("\r") - text.count("\r\n"))
    pieces = _LINE_BREAK.split(text)
    lines: list[Line] = list(zip(pieces[::2], pieces[1::2] + [""]))
    if lines[-1] == ("", ""):
        lines.pop()  # what follows the last line break is not a line
    blocks: list[PreviewBlock] = []

    def add(kind: str, run: list[Line], level: int | None = None) -> None:
        rows = None
        if kind == "table":
            budget.spend_elements(sum(line.count("\t") + 1 for line, _ in run))
            rows = tuple(
                tuple(PreviewCell(row=row, column=column, text=cell)
                      for column, cell in enumerate(line.split("\t")))
                for row, (line, _) in enumerate(run))
        budget.spend_elements()
        body = "".join(line + end for line, end in run[:-1]) + run[-1][0]
        blocks.append(PreviewBlock(
            kind=kind, text=body, ordinal=first_ordinal + len(blocks), page=page,
            level=level, inferred=kind != "paragraph", rows=rows,
            break_after=run[-1][1]))

    start = 0
    while start < len(lines):
        blank = not lines[start][0].strip()
        end = start + 1
        while end < len(lines) and (not lines[end][0].strip()) == blank:
            end += 1
        run = lines[start:end]
        followed_by_blank = end < len(lines) or bool(run[-1][1])
        start = end
        if blank:
            add("paragraph", run)
        elif full_rules and len(run) >= 2 and all("\t" in line.strip() for line, _ in run):
            add("table", run)
        elif full_rules and all(_is_bullet(line.strip()) for line, _ in run):
            for item in run:
                add("list_item", [item])
        else:
            _add_prose(run, followed_by_blank, add)
    return blocks


def _add_prose(run: list[Line], followed_by_blank: bool, add) -> None:  # noqa: ANN001
    """A run of lines as paragraphs, split at every line the heading rules recognize."""
    paragraph: list[Line] = []
    for index, line in enumerate(run):
        last = index == len(run) - 1
        level = _heading_candidate(line[0].strip(), followed_by_blank and last)
        if level is None:
            paragraph.append(line)
            continue
        if paragraph:
            add("paragraph", paragraph)
            paragraph = []
        add("heading", [line], level)
    if paragraph:
        add("paragraph", paragraph)
