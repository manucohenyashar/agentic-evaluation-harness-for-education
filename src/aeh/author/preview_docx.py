"""A Word document's structure as typed blocks, in document order (FR-AUTHOR-35).

Paragraphs, heading levels, list nesting, table cells with their spans, and the positions of
pictures come out as fields. Whatever the preview does not show (a text box's placement, an
equation, a chart) becomes an `unsupported` block where it stands, with a warning.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from .intake import _anchor, _bounded, _clip
from .preview_budget import Budget, SourceCorrupt
from .preview_numbering import Numbering, Styles, number_of, outline_level
from .preview_ooxml import DOCUMENT_PART, Node, open_package, parse_part
from .preview_types import PreviewBlock, PreviewCell, PreviewWarning

#: The most grid columns a cell may span. Word itself stops at 63.
MAX_COLUMN_SPAN = 63

#: The longest alternative text carried for a picture.
_ALT_CHARS = 200

#: How much of a paragraph a warning's location clause is taken out of.
_NEAR_CHARS = 200

#: Wrappers whose content is the document's own.
_TRANSPARENT = frozenset((
    "w:sdt", "w:sdtContent", "w:customXml", "w:smartTag", "w:ins", "w:moveTo",
    "w:hyperlink", "w:fldSimple", "w:bdo", "w:dir", "w:r"))
_DELETED = frozenset(("w:del", "w:moveFrom"))
#: Elements with nothing to show: properties, markers, and machinery behind shown content.
_SILENT = frozenset((
    "w:pPr", "w:rPr", "w:sdtPr", "w:sdtEndPr", "w:tblPr", "w:tblGrid", "w:tblPrEx",
    "w:trPr", "w:tcPr", "w:customXmlPr", "w:smartTagPr", "w:fldData", "w:proofErr",
    "w:permStart", "w:permEnd", "w:bookmarkStart", "w:bookmarkEnd", "w:commentRangeStart",
    "w:commentRangeEnd", "w:moveFromRangeStart", "w:moveFromRangeEnd",
    "w:moveToRangeStart", "w:moveToRangeEnd", "w:customXmlInsRangeStart",
    "w:customXmlInsRangeEnd", "w:customXmlDelRangeStart", "w:customXmlDelRangeEnd",
    "w:lastRenderedPageBreak", "w:fldChar", "w:instrText", "w:delText",
    "w:delInstrText", "w:annotationRef", "w:footnoteRef", "w:endnoteRef", "w:separator",
    "w:continuationSeparator"))
_LITERAL = {"w:tab": "\t", "w:ptab": "\t", "w:cr": "\n", "w:noBreakHyphen": chr(0x2011),
            "w:softHyphen": chr(0x00AD)}
_MARKED = {"m:oMath": "equation", "m:oMathPara": "equation",
           "w:footnoteReference": "footnote", "w:endnoteReference": "endnote",
           "w:commentReference": "comment", "w:sym": "symbol",
           "w:altChunk": "embedded_document", "w:object": "embedded_object"}

#: Drawn shapes, in both drawing vocabularies. (`?` is a namespace the parser does not name.)
_SHAPES = frozenset(("?:wsp", "?:sp", "?:cxnSp", "a:sp", "a:cxnSp", "v:shape", "v:rect", "v:roundrect",
                     "v:oval", "v:line", "v:polyline", "v:curve", "v:arc"))

#: The `Requires` prefixes, as Word writes them, of alternatives the preview can read.
_UNDERSTOOD = frozenset(("wps", "wpg", "wpc", "wp14", "w14", "w15", "a14", "v"))

#: Constructs that say something about the layout but hold nothing to read.
_NO_CONTENT = frozenset(("page_break", "section_break", "tracked_deletion", "comment",
                         "cell_span"))

_NOT_SHOWN = "isn't shown in this preview. Check it in your file."
_MESSAGES = {
    "text_box": "A text box{near}: its text is shown, but its placement isn't.",
    "equation": "An equation{near} " + _NOT_SHOWN,
    "chart": "A chart{near} " + _NOT_SHOWN,
    "diagram": "A diagram{near} " + _NOT_SHOWN,
    "shape": "A drawn shape{near} " + _NOT_SHOWN,
    "embedded_object": "An object from another program{near} " + _NOT_SHOWN,
    "embedded_document": "An embedded document{near} " + _NOT_SHOWN,
    "tracked_deletion": "Text deleted with tracked changes{near} isn't shown.",
    "footnote": "A footnote{near} " + _NOT_SHOWN,
    "endnote": "An endnote{near} " + _NOT_SHOWN,
    "comment": "A comment{near} " + _NOT_SHOWN,
    "symbol": "A special symbol{near} " + _NOT_SHOWN,
    "ruby": "A pronunciation guide{near} " + _NOT_SHOWN,
    "page_break": "A page break{near} isn't shown.",
    "section_break": "A section break{near} isn't shown.",
    "merged_cell_content": "Content hidden inside a merged cell{near} isn't shown.",
    "cell_span": "A cell's width{near} could not be read, so the table may look different.",
    "other": "Something{near} " + _NOT_SHOWN,
}

#: The (block, row, column) a warning points at.
Place = tuple[int, int | None, int | None]


@dataclass(frozen=True)
class DocxContent:
    """What a document holds. `has_content` is false only when there is nothing to read."""

    blocks: tuple[PreviewBlock, ...]
    warnings: tuple[PreviewWarning, ...]
    has_text: bool
    has_content: bool


def docx_content(data: bytes, budget: Budget) -> DocxContent | None:
    """The document's blocks and warnings, or None when the package is not a Word document.
    Raises what `preview_ooxml` raises for one that is damaged, locked or over a limit."""
    parts = open_package(data, budget)
    if DOCUMENT_PART not in parts:
        return None
    root = parse_part(parts.pop(DOCUMENT_PART), budget)
    body = root.child("w:body")
    if root.tag != "w:document" or body is None:
        raise SourceCorrupt
    trees = {name: parse_part(raw, budget) for name, raw in parts.items()}
    walk = _Walk(budget, Styles(trees.get("word/styles.xml")),
                 Numbering(trees.get("word/numbering.xml")),
                 _external_targets(trees.get("word/_rels/document.xml.rels")))
    sink = _Sink()
    walk.flow(body.children, sink)
    for tree in trees.values():
        walk.outside_body(tree)
    # A picture's alternative text describes the picture; it is not text of the document.
    has_text = any(block.text.strip() for block in sink.blocks if block.kind != "image_ref")
    return DocxContent(tuple(sink.blocks), tuple(walk.warnings), has_text,
                       has_content=has_text or walk.saw_content)


def _external_targets(tree: Node | None) -> frozenset[str]:
    """The relationship ids that lead outside the file. Only their existence is used."""
    if tree is None:
        return frozenset()
    return frozenset(node.get("Id") for node in tree.children
                     if node.get("TargetMode").lower() == "external")


class _Sink:
    """Where a run of blocks goes: the document itself, a table cell, or a text box. `place`
    is where its warnings point, None for the document's own flow."""

    def __init__(self, place: Place | None = None) -> None:
        self.blocks: list[PreviewBlock] = []
        self.place = place

    @property
    def next_ordinal(self) -> int:
        return len(self.blocks)

    def where(self, ordinal: int) -> Place:
        return self.place if self.place is not None else (ordinal, None, None)

    def text(self) -> str:
        """The readable text; a mark that carries none adds no line."""
        return "\n".join(block.text for block in self.blocks
                         if block.kind != "image_ref" and (block.text or not block.construct))


@dataclass
class _Mark:
    """A picture or unsupported construct met inside a paragraph, at a text offset."""

    construct: str | None  # None for a picture
    text: str = ""
    external: bool = False
    content: Node | None = None
    offset: int = 0


class _Line:
    """A paragraph's text and marks as they are met."""

    def __init__(self) -> None:
        self._pieces: list[str] = []
        self._length = 0
        self.marks: list[_Mark] = []

    def write(self, text: str) -> None:
        self._pieces.append(text)
        self._length += len(text)

    def mark(self, mark: _Mark) -> None:
        mark.offset = self._length
        self.marks.append(mark)

    @property
    def text(self) -> str:
        return "".join(self._pieces)


@dataclass
class _Cell:
    row: int
    column: int
    col_span: int
    sink: _Sink
    row_span: int = 1

    def freeze(self, budget: Budget) -> PreviewCell:
        return PreviewCell(row=self.row, column=self.column,
                           text=budget.spend_text(self.sink.text()), row_span=self.row_span,
                           col_span=self.col_span, blocks=tuple(self.sink.blocks))


class _Table:
    """One table's state while its rows are read. `open_cells` holds, by starting column,
    the cells a vertical merge may still extend; `notes` what to report after the table."""

    def __init__(self, ordinal: int) -> None:
        self.ordinal = ordinal
        self.rows: list[list[_Cell]] = []
        self.open_cells: dict[int, _Cell] = {}
        self.notes: list[tuple[str, Place]] = []


class _Walk:
    """One pass over the document's tree."""

    def __init__(self, budget: Budget, styles: Styles, numbering: Numbering,
                 external: frozenset[str]) -> None:
        self.budget = budget
        self.styles = styles
        self.numbering = numbering
        self.external = external
        self.warnings: list[PreviewWarning] = []
        self.saw_content = False

    # -- block level --------------------------------------------------------------------------

    def flow(self, nodes: list[Node], sink: _Sink) -> None:
        """Block-level content in order."""
        for node in nodes:
            tag = node.tag
            if tag == "w:p":
                self.paragraph(node, sink)
            elif tag == "w:tbl":
                self.table(node, sink)
            elif tag in _DELETED:
                self._unsupported("tracked_deletion", sink)
            elif tag in _MARKED:
                self._unsupported(_MARKED[tag], sink)
            elif tag == "w:sectPr":
                continue  # the document's own page setup, not a break
            elif (inner := _opened(node)) is not None:
                self.flow(inner, sink)
            elif tag not in _SILENT:
                self._unsupported("other", sink)

    def paragraph(self, node: Node, sink: _Sink) -> None:
        properties = node.child("w:pPr")
        kind, level, ordered = self._paragraph_kind(properties)
        line = _Line()
        self._inline(node.children, line)
        if properties is not None and properties.child("w:sectPr") is not None:
            line.mark(_Mark("section_break"))
        text = line.text
        within = None
        # A paragraph that only holds a picture is the picture; an empty one stays empty.
        if text or not line.marks or kind != "paragraph":
            within = sink.next_ordinal
            self._add(sink, PreviewBlock(kind=kind, text=text, ordinal=within, level=level,
                                         ordered=ordered))
        near = text[:_NEAR_CHARS]
        for mark in line.marks:
            offset = mark.offset if within is not None else None
            if mark.construct is None:
                self._picture(mark, sink, within, offset, near)
            else:
                self._unsupported(mark.construct, sink, within=within, offset=offset,
                                  near=near, content=mark.content)

    def _paragraph_kind(self, properties: Node | None,
                        ) -> tuple[str, int | None, bool | None]:
        """The paragraph's kind, level and, for a list item, whether it is numbered."""
        style = properties.value("w:pStyle") if properties is not None else None
        heading, level = self.styles.heading(style)
        outline = outline_level(properties)
        if outline is not None:
            # Stated on the paragraph itself, so it wins over the style's.
            heading, level = outline <= 9, outline if outline <= 9 else None
        if heading:
            return "heading", level, None
        direct = properties.child("w:numPr") if properties is not None else None
        number = direct.value("w:numId") if direct is not None else None
        depth = number_of(direct.value("w:ilvl")) if direct is not None else None
        if number is None:
            number, style_depth, carrier = self.styles.numbering(style)
            if depth is None and number is not None:
                linked = self.numbering.linked_level(number, carrier)
                depth = style_depth if linked is None else linked
        if number in (None, "", "0"):
            return "paragraph", None, None
        depth = min(depth or 0, 8)
        return "list_item", depth + 1, self.numbering.ordered(number, depth)

    def table(self, node: Node, sink: _Sink) -> None:
        table = _Table(sink.next_ordinal)
        for row in _unwrapped(node.children, "w:tr"):
            self.budget.spend_elements()
            self._row(row, table, sink)
        rows = tuple(tuple(cell.freeze(self.budget) for cell in row) for row in table.rows)
        self._add(sink, PreviewBlock(
            kind="table", ordinal=table.ordinal, rows=rows,
            text=self.budget.spend_text(
                "\n".join("\t".join(cell.text.replace("\n", " ") for cell in row)
                          for row in rows))))
        for construct, place in table.notes:
            self._unsupported(construct, sink, within=table.ordinal, place=place)

    def _row(self, node: Node, table: _Table, sink: _Sink) -> None:
        properties = node.child("w:trPr")
        row_index = len(table.rows)
        column = 0
        if properties is not None:
            column = min(number_of(properties.value("w:gridBefore")) or 0, MAX_COLUMN_SPAN)
            if properties.child("w:del") is not None:
                table.notes.append(
                    ("tracked_deletion", sink.place or (table.ordinal, row_index, None)))
                return
        cells: list[_Cell] = []
        still_open: dict[int, _Cell] = {}
        covered = False  # whether the previous cell belongs to a merge from above
        for cell_node in _unwrapped(node.children, "w:tc"):
            # Inside a cell or a text box, warnings keep pointing at the outermost place.
            place = sink.place or (table.ordinal, row_index, column)
            properties = cell_node.child("w:tcPr")
            span = _column_span(properties, place, table)
            merge_down = properties.child("w:vMerge") if properties is not None else None
            merge_across = properties.child("w:hMerge") if properties is not None else None
            above = table.open_cells.get(column)
            if properties is not None and properties.child("w:cellDel") is not None:
                table.notes.append(("tracked_deletion", place))
                covered = False
            elif _continues(merge_across) and (covered or cells):
                if not covered:
                    cells[-1].col_span += span
                _note_hidden(cell_node, place, table)
            elif above is not None and _continues(merge_down):
                above.row_span += 1
                still_open[column] = above
                covered = True
                _note_hidden(cell_node, place, table)
            else:
                covered = False
                cell = _Cell(row_index, column, span, _Sink(place))
                cells.append(cell)
                if merge_down is not None:
                    still_open[column] = cell
                self.flow(cell_node.children, cell.sink)
            column += span
        table.open_cells = still_open
        table.rows.append(cells)

    def outside_body(self, tree: Node) -> None:
        """Header and footer content has a place but no position in the body's order."""
        part = {"w:hdr": "header", "w:ftr": "footer"}.get(tree.tag)
        if part is not None and _holds_content(tree):
            self.saw_content = True
            self.warnings.append(PreviewWarning(
                "structure_not_shown",
                f"What the page {part} holds isn't shown in this preview. Check it in your "
                "file.", part=part))

    # -- inside a paragraph -------------------------------------------------------------------

    def _inline(self, nodes: list[Node], line: _Line) -> None:
        for node in nodes:
            tag = node.tag
            if tag == "w:t":
                line.write(node.text)
            elif tag in _LITERAL:
                line.write(_LITERAL[tag])
            elif tag == "w:br":
                if node.get("w:type") in ("page", "column"):
                    line.mark(_Mark("page_break"))
                else:
                    line.write("\n")
            elif tag in _DELETED:
                line.mark(_Mark("tracked_deletion"))
            elif tag in _MARKED:
                line.mark(_Mark(_MARKED[tag]))
            elif tag in ("w:drawing", "w:pict"):
                marks = list(self._visuals(node, _alternative_text(node)))
                for mark in marks or [_Mark("shape")]:
                    line.mark(mark)
            elif tag == "w:ruby":
                base = node.child("w:rubyBase")
                self._inline(base.children if base is not None else [], line)
                line.mark(_Mark("ruby"))
            elif (inner := _opened(node)) is not None:
                self._inline(inner, line)
            elif tag not in _SILENT:
                line.mark(_Mark("other"))

    def _visuals(self, node: Node, alternative: str) -> Iterator[_Mark]:
        """What a drawing holds, in order: pictures, text boxes, charts, diagrams."""
        for child in node.children:
            tag = child.tag
            if tag == "w:txbxContent":
                yield _Mark("text_box", content=child)
            elif tag in ("a:blip", "v:imagedata"):
                yield _Mark(None, alternative, external=self._is_external(child))
            elif tag == "c:chart":
                yield _Mark("chart")
            elif tag == "dgm:relIds":
                yield _Mark("diagram")
            elif tag.endswith(":txBody"):
                yield _Mark("shape")  # a drawing's own text, which is not document text
            elif tag in _SHAPES:
                inner = list(self._visuals(child, alternative))
                yield from inner or [_Mark("shape")]
            else:
                branch = _branch(child) if tag == "mc:AlternateContent" else child
                if branch is not None:
                    yield from self._visuals(branch, alternative)

    def _is_external(self, node: Node) -> bool:
        return bool(node.get("r:link") or node.get("r:href")) or any(
            node.get(name) in self.external for name in ("r:embed", "r:id"))

    # -- what comes out -----------------------------------------------------------------------

    def _add(self, sink: _Sink, block: PreviewBlock) -> None:
        self.budget.spend_elements()
        sink.blocks.append(block)

    def _picture(self, mark: _Mark, sink: _Sink, within: int | None, offset: int | None,
                 near: str) -> None:
        self.saw_content = True
        place = sink.where(sink.next_ordinal)
        self._add(sink, PreviewBlock(kind="image_ref", text=mark.text,
                                     ordinal=sink.next_ordinal, within=within,
                                     offset=offset))
        if mark.external:
            self._warn("external_content_not_loaded",
                       f"A picture{_anchor(near)} is stored outside this file, so it was "
                       "not loaded. Put the picture itself in the document.", place)
        else:
            self._warn("image_not_carried", f"A picture{_anchor(near)} {_NOT_SHOWN}", place)

    def _unsupported(self, construct: str, sink: _Sink, *, within: int | None = None,
                     offset: int | None = None, near: str = "",
                     content: Node | None = None, place: Place | None = None) -> None:
        if construct not in _NO_CONTENT and construct != "text_box":
            self.saw_content = True  # a text box's own content speaks for it
        ordinal = sink.next_ordinal
        place = place or sink.where(ordinal)
        self._add(sink, PreviewBlock(kind="unsupported", text="", ordinal=ordinal,
                                     construct=construct, within=within, offset=offset))
        code = ("equation_not_carried" if construct == "equation"
                else "structure_not_shown")
        self._warn(code, _MESSAGES[construct].format(near=_anchor(near)), place)
        if content is not None:
            inner = _Sink(place)
            self.flow(content.children, inner)
            sink.blocks[ordinal] = replace(
                sink.blocks[ordinal], text=self.budget.spend_text(inner.text()),
                blocks=tuple(inner.blocks))

    def _warn(self, code: str, message: str, place: Place) -> None:
        block, row, column = place
        self.warnings.append(PreviewWarning(code, _bounded(message), block=block, row=row,
                                            column=column))


# -- the tree's own conventions ----------------------------------------------------------------


def _opened(node: Node) -> list[Node] | None:
    """The content of a wrapper that has none of its own, None for anything else."""
    if node.tag in _TRANSPARENT:
        return node.children
    if node.tag == "mc:AlternateContent":
        branch = _branch(node)
        return branch.children if branch is not None else []
    return None


def _branch(node: Node) -> Node | None:
    """One form of a construct stored more than once: the first the preview understands,
    else the fallback, else whatever there is."""
    for choice in node.children:
        if choice.tag == "mc:Choice" and _UNDERSTOOD.issuperset(
                choice.get("Requires").split()):
            return choice
    return node.child("mc:Fallback") or node.child("mc:Choice")


def _unwrapped(nodes: list[Node], tag: str) -> Iterator[Node]:
    """The rows of a table or the cells of a row, through content controls and the like."""
    for node in nodes:
        if node.tag == tag:
            yield node
        elif (inner := _opened(node)) is not None:
            yield from _unwrapped(inner, tag)


def _column_span(properties: Node | None, place: Place, table: _Table) -> int:
    declared = properties.value("w:gridSpan") if properties is not None else None
    if declared is None:
        return 1
    span = number_of(declared)
    if span is None or not 1 <= span <= MAX_COLUMN_SPAN:
        table.notes.append(("cell_span", place))
        return 1
    return span


def _note_hidden(cell: Node, place: Place, table: _Table) -> None:
    """Word hides what a covered cell holds. Say so when it holds anything."""
    if _holds_content(cell):
        table.notes.append(("merged_cell_content", place))


def _continues(merge: Node | None) -> bool:
    """A merge element without a value continues the merge above or before it."""
    return merge is not None and merge.get("w:val", "continue") != "restart"


def _holds_content(node: Node) -> bool:
    """Whether anything a reader would see stands under `node`."""
    pending = [node]
    while pending:
        current = pending.pop()
        if current.tag == "w:t" and current.text.strip():
            return True
        if current.tag in ("w:drawing", "w:pict") or current.tag in _MARKED:
            return True
        pending.extend(current.children)
    return False


def _alternative_text(node: Node) -> str:
    """The description the teacher gave the picture, if any."""
    pending = [node]
    while pending:
        current = pending.pop()
        if current.tag == "wp:docPr" and current.get("descr"):
            return _clip(current.get("descr"), _ALT_CHARS)
        if current.tag == "v:shape" and current.get("alt"):
            return _clip(current.get("alt"), _ALT_CHARS)
        pending.extend(reversed(current.children))
    return ""
