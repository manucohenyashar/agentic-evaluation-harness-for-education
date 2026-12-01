"""What a Word document's styles and numbering say about its structure (FR-AUTHOR-35)."""

from __future__ import annotations

import re
from collections.abc import Iterator

from .preview_ooxml import Node

_HEADING_NAME = re.compile(r"heading ([1-9])", re.I)
_HEADING_ID = re.compile(r"Heading([1-9])")

#: How far a style's `basedOn` chain is followed. Real chains are a handful long.
_MAX_CHAIN = 64


def number_of(value: str | None) -> int | None:
    """A non-negative integer attribute; None when it is absent or is not one."""
    return int(value) if value is not None and re.fullmatch(r"[0-9]{1,6}", value) else None


def outline_level(properties: Node | None) -> int | None:
    """The 1-based outline level; 10 stands for Word's explicit "body text"."""
    level = number_of(properties.value("w:outlineLvl")) if properties is not None else None
    return None if level is None else min(level, 9) + 1


class Styles:
    """The paragraph styles, each seen through the styles it is based on. Answers are kept:
    a document asks about the same few styles once per paragraph."""

    def __init__(self, tree: Node | None) -> None:
        self._nodes = {node.get("w:styleId"): node
                       for node in (tree.children if tree is not None else ())
                       if node.tag == "w:style"
                       and node.get("w:type", "paragraph") == "paragraph"}
        self._default = next((key for key, node in self._nodes.items()
                              if node.get("w:default") in ("1", "true", "on")), None)
        self._headings: dict[str | None, tuple[bool, int | None]] = {}
        self._numberings: dict[str | None, tuple[str | None, int | None, str | None]] = {}

    def heading(self, style: str | None) -> tuple[bool, int | None]:
        """Whether the style is a heading, and its level (None for the document title)."""
        if style not in self._headings:
            self._headings[style] = self._find_heading(style)
        return self._headings[style]

    def numbering(self, style: str | None) -> tuple[str | None, int | None, str | None]:
        """The numbering the style carries: numId, ilvl, and the style that carries it."""
        if style not in self._numberings:
            self._numberings[style] = self._find_numbering(style)
        return self._numberings[style]

    def _chain(self, style: str | None) -> Iterator[Node]:
        current = style if style in self._nodes else self._default
        visited: set[str | None] = set()
        while (current in self._nodes and current not in visited
               and len(visited) < _MAX_CHAIN):
            visited.add(current)
            node = self._nodes[current]
            yield node
            current = node.value("w:basedOn")

    def _find_heading(self, style: str | None) -> tuple[bool, int | None]:
        undeclared = _HEADING_ID.fullmatch(style or "")
        if undeclared and style not in self._nodes:
            return True, int(undeclared.group(1))
        for node in self._chain(style):
            level = outline_level(node.child("w:pPr"))
            if level is not None:
                return level <= 9, level if level <= 9 else None
            name = (node.value("w:name") or "").strip()
            if match := _HEADING_NAME.fullmatch(name):
                return True, int(match.group(1))
            if name.lower() == "title":
                return True, None
        return False, None

    def _find_numbering(self, style: str | None,
                        ) -> tuple[str | None, int | None, str | None]:
        number = depth = carrier = None
        for node in self._chain(style):
            properties = node.child("w:pPr")
            declared = properties.child("w:numPr") if properties is not None else None
            if declared is None:
                continue
            if depth is None:
                depth = number_of(declared.value("w:ilvl"))
            if number is None and (number := declared.value("w:numId")) is not None:
                carrier = node.get("w:styleId")
        return number, depth, carrier


class Numbering:
    """Which list levels are numbered, which bulleted, and which a style is linked to."""

    def __init__(self, tree: Node | None) -> None:
        nodes = tree.children if tree is not None else []
        self._abstract = {node.get("w:abstractNumId"): _levels(node.children)
                          for node in nodes if node.tag == "w:abstractNum"}
        self._numbers: dict[str, tuple[str, dict[int, Node]]] = {
            node.get("w:numId"): (
                node.value("w:abstractNumId") or "",
                _levels(inner for override in node.children
                        if override.tag == "w:lvlOverride" for inner in override.children))
            for node in nodes if node.tag == "w:num"}

    def _level(self, number: str, depth: int) -> Node | None:
        base, overrides = self._numbers.get(number, ("", {}))
        return overrides.get(depth) or self._abstract.get(base, {}).get(depth)

    def linked_level(self, number: str, style: str | None) -> int | None:
        """The depth this numbering links to the style, if it links one."""
        if not style:
            return None
        for depth in range(9):
            level = self._level(number, depth)
            if level is not None and level.value("w:pStyle") == style:
                return depth
        return None

    def ordered(self, number: str, depth: int) -> bool | None:
        """True for a numbered level, False for a bulleted one, None when not declared."""
        level = self._level(number, depth)
        if level is None:
            return None
        return (level.value("w:numFmt") or "decimal") not in ("bullet", "none")


def _levels(nodes) -> dict[int, Node]:  # noqa: ANN001 - any iterable of nodes
    levels = {}
    for node in nodes:
        depth = number_of(node.get("w:ilvl")) if node.tag == "w:lvl" else None
        if depth is not None:
            levels[depth] = node
    return levels
