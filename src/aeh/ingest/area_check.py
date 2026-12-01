"""The local image check of an answer area (FR-INGEST-42): is a scanned page the registered clean
form, and does it carry any mark the clean form does not?

The check compares two rendered pages: the class's clean test paper and the student's sheet. It
works in the sheet's pixels: the clean page is moved onto the sheet (a shift only; a page that
needs scaling or turning does not match well enough and is refused). A pixel lighter or darker
than anything the clean page has within a small margin of it is a possible mark, on shading and
ruling as on bare paper; and no tile of the page may gain or lose more ink than a small allowance
(`max_altered_px`), which is where writing that hugs the print shows. Writing smaller than that
allowance and lying on the print itself cannot be seen: the pilot (design §4.8.9) sizes it.

The check answers with a named reason whenever it cannot tell, never with a guess. Pillow is
imported on first use, as the rasterizer does, so the fast tier needs no image library.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from .settings import BlankEvidenceThresholds

#: `(x, y, width, height)` in page pixels.
Box = tuple[int, int, int, int]

# Why a page or an area could not be shown to be empty. Codes, never text from the paper.
PAGE_SIZE_MISMATCH = "page_size_mismatch"
PAGE_UNREADABLE = "page_unreadable"
FORM_NOT_REGISTRABLE = "form_not_registrable"
FORM_NOT_MATCHED = "form_not_matched"
STRAY_MARKS = "marks_outside_answer_areas"
AREA_CLIPPED = "area_clipped"
AREA_UNBOUNDED = "area_unbounded"
AREA_NOT_MATCHED = "area_not_matched"
FURNITURE_NOT_SEPARABLE = "furniture_not_separable"
FURNITURE_ALTERED = "furniture_altered"
AREA_MARKED = "area_marked"


@dataclass(frozen=True)
class PageCheck:
    """One sheet page against its clean form page. `reason` says why the page as a whole proves
    nothing (None when it matched and carries no mark outside its answer areas); `areas` holds
    one reason per area asked about, None for a verified empty one."""

    reason: str | None
    areas: tuple[str | None, ...] = ()


def _gray(png: bytes) -> Any:
    from PIL import ImageFile  # noqa: PLC0415 -- lazy, like the rasterizer

    parser = ImageFile.Parser()
    parser.feed(png)
    return parser.close().convert("L")


def _background(gray: Any) -> int:
    """The paper's own gray level: the commonest one."""
    histogram = gray.histogram()
    return max(range(256), key=lambda level: histogram[level])


def _differs(gray: Any, background: int, delta: int) -> Any:
    """White where the page differs from its paper by more than `delta`, lighter or darker: an
    erasure or correction fluid is a difference too."""
    return gray.point([255 if abs(level - background) > delta else 0 for level in range(256)])


def _darker(gray: Any, background: int, delta: int) -> Any:
    """White where the page is darker than its paper by more than `delta`: the print."""
    return gray.point([255 if background - level > delta else 0 for level in range(256)])


def _grown(mask: Any, pixels: int) -> Any:
    from PIL import ImageFilter

    return mask.filter(ImageFilter.MaxFilter(2 * pixels + 1)) if pixels else mask


def _count(mask: Any) -> int:
    return mask.histogram()[255]


def _shrunk(gray: Any, pixels: int) -> Any:
    from PIL import ImageFilter

    return gray.filter(ImageFilter.MinFilter(2 * pixels + 1)) if pixels else gray


def _levels_moved(gray: Any, by: int) -> Any:
    return gray.point([min(255, max(0, level + by)) for level in range(256)])


def _departs(sheet: Any, expected: Any, margin: int, delta: int) -> Any:
    """White where the sheet is lighter or darker than everything the form has within `margin`
    pixels, by more than `delta`."""
    from PIL import ImageChops

    darker = ImageChops.subtract(_shrunk(expected, margin), sheet)
    lighter = ImageChops.subtract(sheet, _grown(expected, margin))
    return ImageChops.lighter(darker, lighter).point(
        [255 if level > delta else 0 for level in range(256)])


#: The side of the tiles in which the sheet's ink is weighed against the form's.
_TILE_PX = 64


def _ink_altered(form_ink: Any, sheet_ink: Any, bounds: tuple[int, int, int, int],
                 thresholds: BlankEvidenceThresholds) -> bool:
    """Whether some tile of `bounds` gained or lost ink against the form. Gains and losses are
    weighed apart, so print that scanned lighter cannot hide a stroke beside it. The allowance is
    the smaller of a share of the tile's print and a fixed number of fully dark pixels."""
    from PIL import ImageChops, ImageStat

    changes = (ImageChops.subtract(sheet_ink, form_ink), ImageChops.subtract(form_ink, sheet_ink))
    left, top, right, bottom = bounds
    for y in range(top, bottom, _TILE_PX):
        for x in range(left, right, _TILE_PX):
            tile = (x, y, min(x + _TILE_PX, right), min(y + _TILE_PX, bottom))
            printed = ImageStat.Stat(form_ink.crop(tile)).sum[0]
            # At least half a dark pixel: less is the rounding of a clean copy.
            allowed = max(128.0, min((1.0 - thresholds.min_match) * printed,
                                     255.0 * thresholds.max_altered_px))
            if any(ImageStat.Stat(change.crop(tile)).sum[0] > allowed for change in changes):
                return True
    return False


def _moved(mask: Any, size: tuple[int, int], shift: tuple[int, int], fill: int = 0) -> Any:
    from PIL import Image

    canvas = Image.new("L", size, fill)
    canvas.paste(mask, shift)
    return canvas


def _overlap(left: Any, right: Any) -> Any:
    from PIL import ImageChops

    return ImageChops.darker(left, right)


def _best_shift(form_print: Any, sheet_print: Any, limit: int) -> tuple[int, int]:
    """The shift, around `limit` pixels at most, under which the form's print best covers the
    sheet's: searched coarsely on a quarter-size page, then exactly around the best coarse one."""
    from PIL import ImageStat

    def search(form: Any, sheet: Any, around: tuple[int, int], reach: int) -> tuple[int, int]:
        offsets = sorted(
            ((dx, dy) for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)),
            key=lambda offset: (abs(offset[0]) + abs(offset[1]), offset))
        best, best_score = around, -1.0
        for dx, dy in offsets:
            shift = (around[0] + dx, around[1] + dy)
            score = ImageStat.Stat(_overlap(_moved(form, sheet.size, shift), sheet)).sum[0]
            if score > best_score:
                best, best_score = shift, score
        return best

    factor = 4
    coarse = search(form_print.reduce(factor), sheet_print.reduce(factor), (0, 0),
                    max(1, limit // factor))
    return search(form_print, sheet_print, (coarse[0] * factor, coarse[1] * factor), factor)


def _bounds(box: Box, shift: tuple[int, int], margin: int) -> tuple[int, int, int, int]:
    """The box moved onto the sheet and widened by `margin`, as `(left, top, right, bottom)`."""
    x, y, width, height = box
    return (x + shift[0] - margin, y + shift[1] - margin,
            x + shift[0] + width + margin, y + shift[1] + height + margin)


def _quarters(bounds: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    left, top, right, bottom = bounds
    middle_x, middle_y = (left + right) // 2, (top + bottom) // 2
    return [(left, top, middle_x, middle_y), (middle_x, top, right, middle_y),
            (left, middle_y, middle_x, bottom), (middle_x, middle_y, right, bottom)]


def check_page(form_png: bytes, sheet_png: bytes, areas: Sequence[Box],
               identity_zones: Sequence[Box], thresholds: BlankEvidenceThresholds) -> PageCheck:
    """Compare one sheet page with its clean form page. `areas` are all the form's answer areas
    on that page and `identity_zones` its name field: the only places where writing is expected.
    Any mark elsewhere on the page belongs to nobody the check can name, so the page proves
    nothing."""
    from PIL import ImageDraw

    form, sheet = _gray(form_png), _gray(sheet_png)
    if (sum(width * height for _, _, width, height in identity_zones)
            > thresholds.max_identity * form.width * form.height):
        return PageCheck(FORM_NOT_REGISTRABLE)  # a "name field" that could hide an answer
    limit, margin = thresholds.max_shift_px, thresholds.print_margin_px
    if abs(form.width - sheet.width) > limit or abs(form.height - sheet.height) > limit:
        return PageCheck(PAGE_SIZE_MISMATCH)
    form_paper, sheet_paper = _background(form), _background(sheet)
    if min(form_paper, sheet_paper) < thresholds.min_background:
        return PageCheck(PAGE_UNREADABLE)
    form_print = _darker(form, form_paper, thresholds.print_delta)
    sheet_print = _darker(sheet, sheet_paper, thresholds.print_delta)
    printed = _count(form_print)
    if not printed:
        return PageCheck(FORM_NOT_REGISTRABLE)
    shift = _best_shift(form_print, sheet_print, limit)
    if max(abs(shift[0]), abs(shift[1])) > limit:
        return PageCheck(FORM_NOT_MATCHED)
    form_print = _moved(form_print, sheet.size, shift)
    found = _overlap(form_print, _grown(sheet_print, margin))
    # Print pushed off the sheet counts as not found: a cropped page must not match.
    if _count(found) < thresholds.min_match * printed:
        return PageCheck(FORM_NOT_MATCHED)

    furniture = _grown(_moved(_differs(form, form_paper, thresholds.faint_delta),
                              sheet.size, shift), margin)
    expected = _moved(_levels_moved(form, sheet_paper - form_paper), sheet.size, shift,
                      fill=sheet_paper)
    marks = _departs(sheet, expected, margin, thresholds.faint_delta)
    form_ink, sheet_ink = (
        page.point([max(0, sheet_paper - level) for level in range(256)])
        for page in (expected, sheet))
    reasons = tuple(
        _area_reason(_bounds(box, shift, margin), form_print, found, form_ink, sheet_ink,
                     furniture, marks, thresholds)
        for box in areas)

    for layer in (marks, form_ink, sheet_ink):
        draw = ImageDraw.Draw(layer)
        for box in (*areas, *identity_zones):
            left, top, right, bottom = _bounds(box, shift, margin)
            draw.rectangle((left, top, right - 1, bottom - 1), fill=0)
    if (_count(marks) > thresholds.max_mark_px
            or _ink_altered(form_ink, sheet_ink, (0, 0, *sheet.size), thresholds)):
        return PageCheck(STRAY_MARKS, reasons)
    return PageCheck(None, reasons)


def _area_reason(bounds: tuple[int, int, int, int], form_print: Any, found: Any,
                 form_ink: Any, sheet_ink: Any, furniture: Any, marks: Any,
                 thresholds: BlankEvidenceThresholds) -> str | None:
    left, top, right, bottom = bounds
    if left < 1 or top < 1 or right > marks.width - 1 or bottom > marks.height - 1:
        return AREA_CLIPPED
    # Every quarter of the area must hold some of the form's print, all of it found on the sheet:
    # that is what places the area on this page, and what a cover or a fold would hide.
    for quarter in _quarters(bounds):
        expected = _count(form_print.crop(quarter))
        if not expected:
            return AREA_UNBOUNDED
        if _count(found.crop(quarter)) < thresholds.min_match * expected:
            return AREA_NOT_MATCHED
    if (_count(furniture.crop(bounds))
            > thresholds.max_furniture * (right - left) * (bottom - top)):
        return FURNITURE_NOT_SEPARABLE
    if _count(marks.crop(bounds)) > thresholds.max_mark_px:
        return AREA_MARKED
    if _ink_altered(form_ink, sheet_ink, bounds, thresholds):
        return FURNITURE_ALTERED
    return None
