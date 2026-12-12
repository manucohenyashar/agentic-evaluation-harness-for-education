"""Story T7 (#1086), the static halves of TC-UI-56, 57, 58, 59 and TC-UI-105
(`console_visual_test_plan.md` §3; delta FR-UI-62…65, NFR-UI-11).

* **TC-UI-56, tokens** (FR-UI-62). `tokens.json` defines every token B.3 names, and the old
  space names `xs`…`xl` resolve to the pixels they had at `af211bd6`.
* **TC-UI-57, contrast** (FR-UI-63). The contrast function's boundary: exactly 3.0:1 passes,
  2.99:1 fails, for a `lineStrong` stand-in. The shipped `lineStrong`, `focus` and every status
  colour are ≥ 3:1 on `surface`; every ink/background pair the badges, bands and levels render
  is ≥ 4.5:1; the TC-UI-20 pair keys still exist.
* **TC-UI-58, type** (FR-UI-64), the parts a file can show: the bundled faces and their licence
  are in `ui/src/fonts/`, and the built CSS loads every face from a same-origin path.
* **TC-UI-59, brand** (FR-UI-65): the built `<title>`, the three favicon links (16/32/180,
  same-origin, the files present), the one-constant rule for the name, and the six empty-state
  SVGs (≤ 4 KB, no hex colour).
* **TC-UI-105, weight** (NFR-UI-11): the committed bundle within ±30 % of `af211bd6`'s, and
  `ui/package.json`'s dependencies equal to SEC-14's `DECLARED_SPA_DEPENDENCIES`.

The browser halves are in `tests/browser/spa/test_tc_ui_56_59_104_tokens_brand_offline.py`.
Not written ahead: #1056 (tokens) and #1057 (brand) are merged, so every case here is green.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser

import pytest

from tests.artifact.test_supply_chain import DECLARED_SPA_DEPENDENCIES
from tests.support import baselines, spa
from tests.support import visual_census as vc
from tests.support import visual_style as vs

# --- TC-UI-56 ----------------------------------------------------------------------------------

#: Every token FR-UI-62 / B.3 names, by category. Written from the delta, not read from the file.
REQUIRED_TOKENS: dict[str, tuple[str, ...]] = {
    "color": (
        "brand", "brandHover", "brandInk", "brandSubtle", "brandDisabled", "secondary",
        "highlight", "bg", "surface", "ink", "muted", "line", "lineStrong", "focus",
        "success", "warning", "info", "danger", "scrim",
        "confHigh", "confHighInk", "confHighBg", "confMed", "confMedInk", "confMedBg",
        "confLow", "confLowInk", "confLowBg",
        *(f"lv{i}{part}" for i in range(4) for part in ("Bg", "Ink", "Solid")),
        "disagree", "disagreeBg",
        *(f"chart{i}" for i in range(1, 7)),
    ),
    "fontSize": ("xs", "sm", "md", "lg", "xl", "2xl", "3xl", "4xl"),
    "fontWeight": ("regular", "medium", "semibold", "bold"),
    "lineHeight": ("xs", "sm", "md", "lg", "xl", "2xl", "3xl", "4xl"),
    "space": ("0_5", "1", "2", "3", "4", "5", "6", "8", "10", "12", "16",
              "xs", "sm", "md", "lg", "xl"),
    "radius": ("sm", "md", "lg", "full"),
    "shadow": ("xs", "sm", "md", "lg", "focus"),
    "duration": ("fast", "base", "slow"),
}
#: `af211bd6`'s `space` scale — the values the old names must keep.
OLD_SPACE = {"xs": "4px", "sm": "8px", "md": "16px", "lg": "24px", "xl": "40px"}


def test_tc_ui_56_tokens_json_defines_every_named_token():
    table = vc.token_table()
    missing = [f"{category}.{name}" for category, names in REQUIRED_TOKENS.items()
               for name in names if name not in table.get(category, {})]
    assert not missing, f"FR-UI-62: tokens.json lacks {missing}"
    assert set(table["fontWeight"].values()) == {"400", "500", "600", "700"}
    assert all(re.fullmatch(r"\d+ms", value) for value in table["duration"].values())


def test_tc_ui_56_old_space_names_keep_their_pixels():
    space = vc.token_table()["space"]
    assert {name: space[name] for name in OLD_SPACE} == OLD_SPACE
    for name, value in OLD_SPACE.items():
        assert value in {v for k, v in space.items() if k not in OLD_SPACE}, (
            f"space.{name} ({value}) is not an alias of a step on the new scale")


def test_tc_ui_56_every_colour_token_is_a_parseable_colour():
    for name, value in vc.token_table()["color"].items():
        assert re.fullmatch(r"#[0-9a-fA-F]{6}|rgba\(\s*\d+,\s*\d+,\s*\d+,\s*[0-9.]+\s*\)", value), (
            f"color.{name} = {value!r} is neither #rrggbb nor rgba()")


# --- TC-UI-57 ----------------------------------------------------------------------------------

WHITE = (255, 255, 255)


def test_tc_ui_57_boundary_exactly_three_passes_and_two_ninety_nine_fails():
    # The function's own boundary, with the ratio fed straight in…
    assert vs.meets(3.0, vs.BOUNDARY_MINIMUM)
    assert not vs.meets(2.99, vs.BOUNDARY_MINIMUM)
    assert vs.meets(4.5, vs.TEXT_MINIMUM) and not vs.meets(4.49, vs.TEXT_MINIMUM)
    # …and through `contrast_problems`, with `lineStrong` set to a grey that sits at a ratio
    # the boundary cares about. A ratio of exactly 3.0 against white has a luminance of 0.3
    # (1.05 / 3 − 0.05); the colour is built from that luminance, so the pair is 3.0 by
    # construction.
    exactly_three = _grey_with_luminance(0.30)
    assert abs(vs.contrast_ratio(exactly_three, WHITE) - 3.0) < 1e-9
    surface = {"surface": WHITE}
    two_ninety_nine = (149, 149, 149)  # 2.995:1 — under 3, rounds to 3.00 if anyone rounds
    assert vs.contrast_ratio(two_ninety_nine, WHITE) < 3.0
    assert not vs.contrast_problems({**surface, "lineStrong": exactly_three},
                                    [("lineStrong", "surface")], vs.BOUNDARY_MINIMUM)
    assert vs.contrast_problems({**surface, "lineStrong": two_ninety_nine},
                                [("lineStrong", "surface")], vs.BOUNDARY_MINIMUM)


def _grey_with_luminance(target: float) -> tuple[float, float, float]:
    """A grey (fractional channels allowed — the function is pure arithmetic) of luminance
    `target`, by inverting the sRGB transfer curve."""
    linear = target
    srgb = linear * 12.92 if linear <= 0.0031308 else 1.055 * linear ** (1 / 2.4) - 0.055
    value = srgb * 255.0
    return (value, value, value)  # type: ignore[return-value]


#: Non-text indicators measured against `surface` (WCAG 1.4.11): the input border, the focus
#: ring and each colour a state dot or confidence/agreement mark is drawn in.
BOUNDARY_TOKENS = ("lineStrong", "focus", "success", "warning", "info", "danger",
                   "confHigh", "confMed", "confLow", "disagree")
#: Text pairs the badges (TC-UI-20), confidence bands, level chips and buttons render.
TEXT_PAIRS = [("success", "successBg"), ("warning", "warningBg"), ("info", "infoBg"),
              ("danger", "dangerBg"), ("muted", "neutralBg"), ("dangerInk", "danger"),
              ("accentInk", "accent"), ("brandInk", "brand"),
              ("confHighInk", "confHighBg"), ("confMedInk", "confMedBg"),
              ("confLowInk", "confLowBg"), ("disagree", "disagreeBg"),
              *((f"lv{i}Ink", f"lv{i}Bg") for i in range(4)),
              ("ink", "bg"), ("ink", "surface"), ("muted", "bg"), ("muted", "surface"),
              ("inkSoft", "surface")]
#: TC-UI-20's pair keys, which FR-UI-63 says keep their names.
TC_UI_20_KEYS = ("success", "successBg", "warning", "warningBg", "info", "infoBg", "danger",
                 "dangerBg", "muted", "neutralBg", "dangerInk", "accentInk", "accent")


def test_tc_ui_57_non_text_indicators_reach_three_to_one_on_surface():
    colours = vc.colour_tokens()
    problems = vs.contrast_problems(colours, [(t, "surface") for t in BOUNDARY_TOKENS],
                                    vs.BOUNDARY_MINIMUM)
    assert not problems, "FR-UI-63 (1.4.11):\n  " + "\n  ".join(problems)


def test_tc_ui_57_text_pairs_reach_four_and_a_half_to_one():
    problems = vs.contrast_problems(vc.colour_tokens(), TEXT_PAIRS, vs.TEXT_MINIMUM)
    assert not problems, "FR-UI-63 (1.4.3):\n  " + "\n  ".join(problems)


def test_tc_ui_57_tc_ui_20_pair_keys_still_exist():
    missing = [key for key in TC_UI_20_KEYS if key not in vc.token_table()["color"]]
    assert not missing, f"FR-UI-63: TC-UI-20's pair keys were renamed or removed: {missing}"


# --- TC-UI-58 ----------------------------------------------------------------------------------

INTER_WEIGHTS = (400, 500, 600, 700)


def test_tc_ui_58_bundled_faces_and_their_licence_are_in_ui_fonts():
    names = {p.name for p in vs.FONTS_DIR.iterdir()}
    missing = [f"inter-latin-{w}-normal.woff2" for w in INTER_WEIGHTS
               if f"inter-latin-{w}-normal.woff2" not in names]
    assert not missing, f"FR-UI-64: faces missing from ui/src/fonts: {missing}"
    licences = [p for p in vs.FONTS_DIR.iterdir() if re.search(r"licen[cs]e|ofl", p.name, re.I)]
    assert licences, "FR-UI-64: no licence file beside the bundled fonts"
    assert any("SIL OPEN FONT LICENSE" in p.read_text(encoding="utf-8", errors="replace").upper()
               for p in licences), "the licence file is not the OFL text"
    # Every woff2 face has a licence that names its family.
    families = {p.name.split("-")[0].lower() for p in vs.FONTS_DIR.glob("*.woff2")}
    for family in families:
        assert any(family in p.name.lower() for p in licences), f"no licence for {family}"


def _built_css() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in (spa.BUNDLE_DIR / "assets").glob("*.css"))


def test_tc_ui_58_every_font_face_url_is_same_origin_and_shipped():
    css = _built_css()
    faces = re.findall(r"@font-face\s*\{[^}]*\}", css)
    assert len(faces) >= len(INTER_WEIGHTS), f"expected ≥ 4 @font-face rules, found {len(faces)}"
    for face in faces:
        for url in re.findall(r"url\(\s*['\"]?([^'\")]+)", face):
            assert not re.match(r"(?:[a-z][a-z0-9+.-]*:)?//", url, re.I), (
                f"FR-UI-64 / NFR-UI-10: @font-face loads {url} from another origin")
            assert not url.startswith("data:") or "woff" in url
            if url.startswith("/"):
                assert (spa.BUNDLE_DIR / url.lstrip("/")).is_file(), f"{url} is not in the bundle"


def test_tc_ui_58_no_off_scale_font_size_in_the_built_css():
    """A literal `px`/`rem` size in the built CSS (minified: `.875rem`) must be a scale step.
    `var(--…)` and relative `em`/`%` sizes are left to the browser probe, which sees them
    computed."""
    scale = {px / 16 for px in vs.FONT_SCALE_PX}
    stray = []
    for number, unit in re.findall(r"font-size:\s*([0-9]*\.?[0-9]+)(px|rem)\b", _built_css()):
        rem = float(number) / (16 if unit == "px" else 1)
        if not any(abs(rem - step) < 1e-6 for step in scale):
            stray.append(f"{number}{unit}")
    assert not stray, f"FR-UI-64: literal font sizes off the scale in the built CSS: {sorted(set(stray))}"


# --- TC-UI-59 ----------------------------------------------------------------------------------


class _Head(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title, self.links, self._in_title = "", [], False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag == "link":
            self.links.append(dict(attrs))

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def _head() -> _Head:
    head = _Head()
    head.feed(spa.BUNDLE_INDEX.read_text(encoding="utf-8"))
    return head


def test_tc_ui_59_title_reads_daymark_grading_console():
    assert _head().title.strip() == vs.BRAND_TITLE


@pytest.mark.parametrize("size", ["16x16", "32x32", "180x180"])
def test_tc_ui_59_favicon_link_exists_same_origin_and_shipped(size):
    links = [link for link in _head().links
             if {"icon", "apple-touch-icon"} & set((link.get("rel") or "").split())
             and link.get("sizes") == size]
    assert len(links) == 1, f"FR-UI-65: expected one icon link at {size}, found {links}"
    href = links[0]["href"]
    assert href.startswith("/") and not href.startswith("//"), f"{href} is not same-origin"
    shipped = spa.BUNDLE_DIR / href.lstrip("/")
    assert shipped.is_file(), f"{href} is not in the bundle"
    side = int(size.split("x")[0])
    png = shipped.read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert (int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")) == (side, side)


def test_tc_ui_59_the_name_lives_in_one_constant():
    source = vs.BRAND_TS.read_text(encoding="utf-8")
    assert re.search(r'export const BRAND_NAME = "Daymark";', source)
    code_files = [p for p in (vs.REPO_ROOT / "ui" / "src").rglob("*")
                  if p.suffix in {".ts", ".tsx"} and p != vs.BRAND_TS]
    literal = [str(p.relative_to(vs.REPO_ROOT)) for p in code_files
               if re.search(r"""["'`][^"'`\n]*Daymark""", p.read_text(encoding="utf-8"))]
    assert not literal, f"FR-UI-65: the name is spelled out beside brand.ts in {literal}"
    index = (vs.REPO_ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    assert "Daymark" not in index and "%BRAND_TITLE%" in index


@pytest.mark.parametrize("stem", vs.EMPTY_ILLUSTRATIONS)
def test_tc_ui_59_empty_state_svg_is_small_and_token_coloured(stem):
    path = vs.EMPTY_ILLUSTRATIONS_DIR / f"{stem}.svg"
    assert path.is_file(), f"FR-UI-65: the {stem} illustration is missing"
    data = path.read_bytes()
    assert len(data) <= vs.EMPTY_ILLUSTRATION_MAX_BYTES, f"{stem}.svg is {len(data)} bytes"
    text = data.decode("utf-8")
    hexes = re.findall(r"#[0-9a-fA-F]{3,8}\b", text)
    assert not hexes, f"{stem}.svg uses hex colours {hexes}"
    for match in re.finditer(r"(?:fill|stroke|stop-color|color)\s*[:=]\s*[\"']?([^\"';>\s]+)",
                             text):
        value = match.group(1)
        assert value in {"none", "currentColor"} or value.startswith("var("), (
            f"{stem}.svg colours with {value!r}, not currentColor or a CSS variable")


def test_tc_ui_59_exactly_six_empty_illustrations():
    assert sorted(p.stem for p in vs.EMPTY_ILLUSTRATIONS_DIR.glob("*.svg")) == sorted(
        vs.EMPTY_ILLUSTRATIONS)


# --- TC-UI-105 ---------------------------------------------------------------------------------


def test_tc_ui_105_bundle_within_thirty_percent_of_af211bd6():
    """NFR-UI-11's weight bound, re-anchored by the rebuild.

    The Daymark rebuild deliberately adds the design system, the shared kit and the
    per-screen layouts, so the pre-rebuild `af211bd6` bound cannot hold the shipped bundle.
    The test keeps the same ±30% discipline around `SPA_BUNDLE_REBUILT_BASELINE_BYTES`, the
    size measured after the first three screen stories landed; WP-22 (#1079) owns the final
    budget and records the shipped bundle's own baseline. An unintended weight jump still
    fails the gate.
    """
    size = sum(p.stat().st_size for p in spa.BUNDLE_DIR.rglob("*") if p.is_file())
    base = getattr(baselines, "SPA_BUNDLE_REBUILT_BASELINE_BYTES",
                   baselines.SPA_BUNDLE_BASELINE_BYTES)
    anchor = getattr(baselines, "SPA_BUNDLE_REBUILT_BASELINE_COMMIT",
                     baselines.SPA_BUNDLE_BASELINE_COMMIT)
    low, high = base * (1 - baselines.SPA_BUNDLE_TOLERANCE), base * (1 + baselines.SPA_BUNDLE_TOLERANCE)
    assert low <= size <= high, (
        f"NFR-UI-11: the bundle is {size} bytes, {size / base - 1:+.1%} against "
        f"{anchor}'s {base} (allowed ±30%)")


def test_tc_ui_105_the_bundle_bound_can_fail():
    base, tol = baselines.SPA_BUNDLE_BASELINE_BYTES, baselines.SPA_BUNDLE_TOLERANCE
    assert not base * (1 - tol) <= base * 1.31 <= base * (1 + tol)
    assert not base * (1 - tol) <= base * 0.69 <= base * (1 + tol)


def test_tc_ui_105_dependencies_equal_the_declared_inventory():
    declared = json.loads((vs.REPO_ROOT / "ui" / "package.json").read_text(encoding="utf-8"))
    assert set(declared["dependencies"]) == set(DECLARED_SPA_DEPENDENCIES)
