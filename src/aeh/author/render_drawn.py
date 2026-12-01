"""What one page draws: found by reading its content, measured, and checked to be there.

A renderer leaves out what it cannot decode and says nothing, so a page with a damaged part
looks complete. This walk follows the page's own instructions to every stream they use, and
refuses the page when one is damaged, missing or over a limit. What the page merely names and
never uses (pages often share one list of resources) is not looked at.
"""

from __future__ import annotations

from typing import Any

from .preview_budget import Budget, SourceCorrupt, SourceOverLimit
from .preview_pdf import _resolved, _spend_stream
from .render_errors import LayoutUnavailable
from .render_pictures import PictureCheck

#: Deeper nesting of forms, patterns and glyphs than any page needs, and well below where
#: pdfium silently stops drawing. A safety property, so it is not an environment knob.
MAX_DRAWING_DEPTH = 24


def check_drawn(page: Any, budget: Budget) -> bool:
    """Whether everything the page draws could be checked. Raises when something it draws is
    damaged, missing or over a limit."""
    walk = _Walk(budget)
    walk.page(page)
    return walk.pictures.all_checked


class _Walk:
    def __init__(self, budget: Budget) -> None:
        self.budget = budget
        self.pictures = PictureCheck(budget)
        # Streams read already, with the depth they were read at: the same form used deeper
        # is followed again, so that the depth limit holds on every path.
        self.depths: dict[int, int] = {}

    def page(self, page: Any) -> None:
        resources = _dictionary(page.get("/Resources"))
        contents = _resolved(dict.get(page, "/Contents"))
        if contents is not None:
            streams = list.__iter__(contents) if isinstance(contents, list) else [contents]
            for stream in streams:
                self.whole_stream(stream)
            self.content(contents, resources, 0)
        annotations = _resolved(dict.get(page, "/Annots"))
        for item in list.__iter__(annotations) if isinstance(annotations, list) else ():
            annotation = _dictionary(item)
            if "/AP" in annotation:
                self.appearance(annotation, resources)

    def appearance(self, annotation: dict, resources: dict) -> None:
        looks = _resolved(dict.get(annotation, "/AP"))
        if not isinstance(looks, dict):
            raise LayoutUnavailable("page_damaged")
        if "/N" not in looks:
            return
        normal = _resolved(dict.get(looks, "/N"))
        if not hasattr(normal, "get_data"):
            if not isinstance(normal, dict):
                raise LayoutUnavailable("page_damaged")
            # A field with several states shows the current one, which may have no look.
            state = annotation.get("/AS", "/Off")
            if state not in normal:
                return
            normal = dict.get(normal, state)
        self.form(normal, resources, 1)

    def whole_stream(self, value: Any) -> Any:
        stream = _resolved(value)
        # A stream whose data is in another file draws nothing here.
        if (not hasattr(stream, "get_data") or "/F" in stream
                or not _spend_stream(stream, self.budget)):
            raise LayoutUnavailable("page_damaged")
        return stream

    def form(self, value: Any, inherited: dict, depth: int) -> None:
        """A form, pattern or glyph: a stream with content of its own."""
        if depth > MAX_DRAWING_DEPTH:
            raise SourceOverLimit("elements")
        stream = _resolved(value)
        known = self.depths.get(id(stream))
        if known is not None and known >= depth:
            return
        if known is None:
            self.whole_stream(stream)
        self.depths[id(stream)] = depth
        own = stream.get("/Resources")
        self.content(stream, _dictionary(own) if own is not None else inherited, depth)

    def content(self, stream: Any, resources: dict, depth: int) -> None:
        from pypdf.generic import ContentStream
        used: set[tuple[str, str]] = set()
        for operands, operator in ContentStream(stream, None).operations:
            self.budget.spend_elements()
            if operator == b"INLINE IMAGE":
                self.pictures.check_inline(operands["settings"], operands["data"], resources)
                continue
            kind = _NAMING.get(operator)
            if kind is None or not operands:
                continue
            name = operands[0] if operator == b"Tf" else operands[-1]
            if isinstance(name, str) and name.startswith("/"):
                used.add((kind, str(name)))
        for kind, name in used:
            self.budget.spend_elements()
            named = _dictionary(dict.get(resources, kind))
            self._use[kind](self, named, name, resources, depth + 1)

    # -- what an operator can name --------------------------------------------------------------

    def _xobject(self, named: dict, name: str, resources: dict, depth: int) -> None:
        value = _resolved(dict.get(named, name))
        if not hasattr(value, "get_data"):
            raise LayoutUnavailable("page_damaged")
        if value.get("/Subtype") == "/Image":
            self.pictures.check(value)
        else:
            self.form(value, resources, depth)

    def _pattern(self, named: dict, name: str, resources: dict, depth: int) -> None:
        value = _resolved(dict.get(named, name))
        if hasattr(value, "get_data"):
            self.form(value, resources, depth)
        elif isinstance(value, dict):
            self._gradient(dict.get(value, "/Shading"))
            if "/ExtGState" in value:
                self._graphics_state({"/": dict.get(value, "/ExtGState")}, "/", resources, depth)
        else:
            raise LayoutUnavailable("page_damaged")

    def _shading(self, named: dict, name: str, resources: dict, depth: int) -> None:
        self._gradient(dict.get(named, name))

    def _gradient(self, value: Any) -> None:
        """A gradient: its own data, when it is a mesh, and the functions that colour it."""
        shading = _resolved(value)
        if not isinstance(shading, dict):
            raise LayoutUnavailable("page_damaged")
        self.pictures.check_space(dict.get(shading, "/ColorSpace"))
        pending = [shading, *([dict.get(shading, "/Function")] if "/Function" in shading
                              else [])]
        for _ in range(1000):
            if not pending:
                return
            item = _resolved(pending.pop())
            if isinstance(item, list):
                pending.extend(list.__iter__(item))
            elif hasattr(item, "get_data"):
                self.whole_stream(item)
            elif item is None or type(item).__name__ == "NullObject":
                raise LayoutUnavailable("page_damaged")
            elif isinstance(item, dict) and item.get("/FunctionType") == 3:
                pending.append(dict.get(item, "/Functions"))
        raise SourceOverLimit("elements")

    def _graphics_state(self, named: dict, name: str, resources: dict, depth: int) -> None:
        state = _dictionary(dict.get(named, name))
        mask = _resolved(dict.get(state, "/SMask"))
        if isinstance(mask, dict):
            self.form(dict.get(mask, "/G"), resources, depth)
        font = _resolved(dict.get(state, "/Font"))
        if isinstance(font, list) and font:
            self._font({"/": list.__getitem__(font, 0)}, "/", resources, depth)

    def _font(self, named: dict, name: str, resources: dict, depth: int) -> None:
        font = _dictionary(dict.get(named, name))
        if font.get("/Subtype") == "/Type3":
            own = _dictionary(dict.get(font, "/Resources")) or resources
            for glyph in dict.values(_dictionary(dict.get(font, "/CharProcs"))):
                self.form(glyph, own, depth)
            return
        descendants = _resolved(dict.get(font, "/DescendantFonts"))
        for item in [font, *(list.__iter__(descendants)
                             if isinstance(descendants, list) else ())]:
            descriptor = _dictionary(dict.get(_dictionary(item), "/FontDescriptor"))
            for key in ("/FontFile", "/FontFile2", "/FontFile3"):
                if key in descriptor:
                    self._once(dict.get(descriptor, key))
        encoding = _resolved(dict.get(font, "/Encoding"))
        if hasattr(encoding, "get_data"):
            self._once(encoding)

    def _space(self, named: dict, name: str, resources: dict, depth: int) -> None:
        if name in named:  # a device space has no entry
            self.pictures.check_space(dict.get(named, name))

    def _once(self, value: Any) -> None:
        stream = _resolved(value)
        if id(stream) not in self.depths:
            self.depths[id(stream)] = 0
            self.whole_stream(stream)

    _use = {"/XObject": _xobject, "/Pattern": _pattern, "/Shading": _shading,
            "/ExtGState": _graphics_state, "/Font": _font, "/ColorSpace": _space}


#: The operators that draw with something by name, and where the name is looked up.
_NAMING = {b"Do": "/XObject", b"scn": "/Pattern", b"SCN": "/Pattern", b"sh": "/Shading",
           b"gs": "/ExtGState", b"Tf": "/Font", b"cs": "/ColorSpace", b"CS": "/ColorSpace"}


def _dictionary(value: Any) -> dict:
    resolved = _resolved(value)
    return resolved if isinstance(resolved, dict) else {}


def is_damage(error: Exception) -> bool:
    """Whether the walk failed because the page is broken, and not over a limit."""
    return isinstance(error, (SourceCorrupt, ValueError, TypeError, KeyError, IndexError,
                              AttributeError))
