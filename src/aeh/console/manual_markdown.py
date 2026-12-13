"""A small Markdown renderer for the packaged manuals (M-HELP, FR-HELP-01).

The manuals are trusted package data, but they are served to a browser, so this module still
escapes every text run first and only ever emits tags it generates itself. It covers the subset
the manuals actually use — headings, paragraphs, unordered and ordered lists (nested), tables,
fenced code blocks, blockquotes, horizontal rules, inline code, bold, italic and links — rather
than pulling a Markdown dependency into the shipped set (SEC-14 / FR-STORE-20).

Anchors and section splitting stay in `aeh.help.manuals`; this module only turns one section's
source text into HTML for the manuals page.
"""

from __future__ import annotations

import re
from html import escape

_FENCE = re.compile(r"^\s{0,3}```")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_UL_ITEM = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_OL_ITEM = re.compile(r"^(\s*)\d+[.)]\s+(.*)$")
_HR = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_TABLE_SEP = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")
_BLOCKQUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")

_CODE = re.compile(r"`([^`\n]+)`")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_SAFE_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def _safe_href(href: str) -> str | None:
    """A link target the page may carry: a fragment, a relative path, or http(s). Anything
    with another scheme (``javascript:``, ``data:``) is refused and rendered as plain text."""
    if href.startswith("//"):
        return None  # protocol-relative: a different origin wearing a path's clothes
    if href.startswith(("#", "/", "./", "../")):
        return href
    if _SAFE_SCHEME.match(href):
        return href if href.lower().startswith(("http://", "https://")) else None
    return href


def _inline(text: str) -> str:
    """One text run as HTML: escaped first, then the manual's inline marks. Code spans are
    stashed before the other transforms so their contents stay literal."""
    escaped = escape(text, quote=False)
    stashed: list[str] = []

    def stash(fragment: str) -> str:
        stashed.append(fragment)
        return f"\x00{len(stashed) - 1}\x00"

    escaped = _CODE.sub(lambda match: stash(f"<code>{escape(match.group(1))}</code>"), escaped)

    # A link is rendered whole and stashed: the manuals do not nest marks inside link labels.
    # A relative `.md` link points into the repository, not at a page this console serves, so
    # it is shown as plain text rather than as a link that would 404.
    def whole_link(match: re.Match[str]) -> str:
        label = _inline(match.group(1))
        href = _safe_href(match.group(2))
        if href is None:
            return match.group(0)
        path = href.split("#", 1)[0]
        if path.endswith(".md") or href.startswith("../"):
            return stash(label)
        return stash(f'<a href="{escape(href, quote=True)}">{label}</a>')

    escaped = _LINK.sub(whole_link, escaped)
    escaped = _BOLD.sub(r"<strong>\1</strong>", escaped)
    escaped = _ITALIC.sub(r"<em>\1</em>", escaped)
    for index, fragment in enumerate(stashed):
        escaped = escaped.replace(f"\x00{index}\x00", fragment)
    return escaped


def _table(lines: list[str]) -> str:
    """A pipe table: the first row is the header, the second the alignment separator, the rest
    the body. Cell text is inline-rendered; the separator row only decides alignment."""
    def cells(row: str) -> list[str]:
        naked = row.strip()
        if naked.startswith("|"):
            naked = naked[1:]
        if naked.endswith("|"):
            naked = naked[:-1]
        return [cell.strip() for cell in naked.split("|")]

    header = cells(lines[0])
    body = [cells(line) for line in lines[2:]]
    aligns: list[str] = []
    for cell in cells(lines[1]):
        left, right = cell.startswith(":"), cell.endswith(":")
        aligns.append("center" if left and right else "right" if right else "left")
    out = ['<div class="manual-table"><table><thead><tr>']
    for index, cell in enumerate(header):
        align = aligns[index] if index < len(aligns) else "left"
        out.append(f'<th style="text-align: {align}">{_inline(cell)}</th>')
    out.append("</tr></thead><tbody>")
    for row in body:
        out.append("<tr>")
        for index, cell in enumerate(row):
            align = aligns[index] if index < len(aligns) else "left"
            out.append(f'<td style="text-align: {align}">{_inline(cell)}</td>')
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def _list_html(items: list[tuple[int, bool, str]], start: int = 0, indent: int = 0
               ) -> tuple[str, int]:
    """Render one list level. `items` are `(indent, ordered, text)` in document order; a deeper
    item becomes a nested list inside the item above it."""
    tag = "ol" if items[start][1] else "ul"
    out = [f"<{tag}>"]
    index = start
    while index < len(items) and items[index][0] >= indent:
        item_indent, _ordered, text = items[index]
        if item_indent > indent:
            nested, index = _list_html(items, index, item_indent)
            out.append(nested)
            continue
        out.append(f"<li>{_inline(text)}")
        index += 1
        if index < len(items) and items[index][0] > indent:
            nested, index = _list_html(items, index, items[index][0])
            out.append(nested)
        out.append("</li>")
    out.append(f"</{tag}>")
    return "".join(out), index


def _starts_block(line: str) -> bool:
    """Whether a line opens a block that ends the paragraph above it."""
    return bool(
        _FENCE.match(line)
        or _HEADING.match(line)
        or _HR.match(line)
        or _BLOCKQUOTE.match(line)
        or _UL_ITEM.match(line)
        or _OL_ITEM.match(line)
        or line.lstrip().startswith("|")
    )


def render_markdown(text: str) -> str:
    """One section's Markdown source as HTML, with every text run escaped first."""
    lines = text.replace("\r\n", "\n").splitlines()
    out: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.strip() == "":
            index += 1
            continue

        if _FENCE.match(line):
            index += 1
            code: list[str] = []
            while index < len(lines) and not _FENCE.match(lines[index]):
                code.append(lines[index])
                index += 1
            index += 1  # the closing fence
            out.append(f'<pre class="manual-code"><code>{escape(chr(10).join(code))}</code></pre>')
            continue

        heading = _HEADING.match(line)
        if heading is not None:
            level = min(6, max(3, len(heading.group(1))))
            out.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
            index += 1
            continue

        if _HR.match(line):
            out.append("<hr>")
            index += 1
            continue

        if _BLOCKQUOTE.match(line):
            quoted: list[str] = []
            while index < len(lines) and _BLOCKQUOTE.match(lines[index]):
                quoted.append(_BLOCKQUOTE.match(lines[index]).group(1))  # type: ignore[union-attr]
                index += 1
            out.append(f"<blockquote>{render_markdown(chr(10).join(quoted))}</blockquote>")
            continue

        if line.lstrip().startswith("|") and index + 1 < len(lines) \
                and _TABLE_SEP.match(lines[index + 1]):
            table: list[str] = []
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                table.append(lines[index])
                index += 1
            out.append(_table(table))
            continue

        if _UL_ITEM.match(line) or _OL_ITEM.match(line):
            items: list[tuple[int, bool, str]] = []
            while index < len(lines):
                candidate = lines[index]
                unordered = _UL_ITEM.match(candidate)
                ordered = _OL_ITEM.match(candidate)
                if unordered is not None:
                    items.append((len(unordered.group(1).expandtabs(4)), False,
                                  unordered.group(2)))
                elif ordered is not None:
                    items.append((len(ordered.group(1).expandtabs(4)), True,
                                  ordered.group(2)))
                elif candidate.strip() == "":
                    # A blank line ends the list unless the next line continues it.
                    look = index + 1
                    while look < len(lines) and lines[look].strip() == "":
                        look += 1
                    if look < len(lines) and (_UL_ITEM.match(lines[look])
                                              or _OL_ITEM.match(lines[look])):
                        index = look
                        continue
                    break
                elif items and candidate.startswith((" ", "\t")):
                    indent, ordered_flag, previous = items[-1]
                    items[-1] = (indent, ordered_flag, f"{previous} {candidate.strip()}")
                else:
                    break
                index += 1
            if items:
                rendered, _ = _list_html(items)
                out.append(rendered)
            continue

        paragraph: list[str] = [line.strip()]
        index += 1
        while index < len(lines) and lines[index].strip() != "" \
                and not _starts_block(lines[index]):
            paragraph.append(lines[index].strip())
            index += 1
        out.append(f"<p>{_inline(' '.join(paragraph))}</p>")

    return "".join(out)


__all__ = ["render_markdown"]
