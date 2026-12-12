"""TC-UI-92 (static half) and TC-UI-93: the confidence colour rule checked where it is written
(`docs/design/console_visual_test_plan.md` §3.6, story T15 / #1094; delta FR-UI-94/95,
CT-UI-20/21).

* **TC-UI-92, static half.** No file in `ui/src` holds a band threshold next to `conf`: the
  band is read from the cell's served `confidence_band`, never computed from the percentage.
  A planted `const CONF_HIGH = 0.85` must be reported, so the checker is shown to fail.
* **TC-UI-93, colour rule, static.** In the built CSS, every rule whose declarations read a
  `conf*` colour token is scoped to one of the four confidence components — `ConfidenceMeter`
  (`.conf`), `ConfidenceText` (`.conf-t`), `ConfidenceSwatch` (`.conf-sw`) or
  `ConfidenceDistribution` (`.conf-dist`). No screen stylesheet references a `conf*` token.
  Every selector for a level chip, vote dot, Q cell or score bar reads only `lv*` or neutral
  (non-colour) tokens. `disagree` is referenced only by disagreement selectors.

**Oracle.** The built stylesheet is the committed bundle the console serves (the same file
`tests/support/spa.py` names), parsed rule by rule. Token references are read by their CSS
custom-property names (`--color-conf-high`, `--color-lv2-bg`, …), the form `tokens.json`
produces through `ui/src/design/tokens.ts`. A component's own sub-parts (`.conf-fill-high`,
`.conf-t-word`, `.conf-dist-seg`, …) belong to it; a differently named confidence-looking
class (`.conf-chip`, `.conf-meter`) does not — that is exactly the drift FR-UI-95 forbids.

**Expected state (written-ahead: no).** The dependencies are merged, so these cases assert the
shipped stylesheets. Where the shipped bundle still carries a confidence colour in a screen
stylesheet or outside the four components, the case is red and names the offending selector
and token — a real FR-UI-95 defect, never a reason to loosen the check.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.support import spa

REPO_ROOT = Path(__file__).resolve().parents[2]
UI_SOURCE = REPO_ROOT / "ui" / "src"
SCREENS_DIR = UI_SOURCE / "styles" / "screens"
CONFIDENCE_CSS = UI_SOURCE / "styles" / "confidence.css"


# --- a CSS rule walker -------------------------------------------------------------------------


def css_rules(text: str) -> list[tuple[str, str]]:
    """Every style rule in `text` as `(selector list, declaration block)`.

    Comments are dropped; `@media` / `@supports` / `@layer` blocks are entered so the rules
    inside them are seen (the bundle wraps some screen rules in media queries). At-rules with
    no inner selector of their own (`@font-face`, `@keyframes`) are skipped."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    rules: list[tuple[str, str]] = []

    def walk(block: str) -> None:
        index = 0
        while index < len(block):
            opened = block.find("{", index)
            if opened < 0:
                return
            selector = block[index:opened].strip()
            depth, cursor = 1, opened + 1
            while cursor < len(block) and depth:
                if block[cursor] == "{":
                    depth += 1
                elif block[cursor] == "}":
                    depth -= 1
                cursor += 1
            body = block[opened + 1:cursor - 1]
            if selector.startswith(("@media", "@supports", "@layer")):
                walk(body)
            elif not selector.startswith("@"):
                rules.append((selector, body))
            index = cursor

    walk(text)
    return rules


#: The classes that make up the four confidence components. `ConfidenceMeter` (`.conf`) and
#: `ConfidenceText` (`.conf-t`) are defined in `confidence.css`; the distribution (`.conf-dist`)
#: in `results.css`. Their own sub-parts are read from the meter/text stylesheet so a component
#: may grow a part without the census going stale, while a differently named class does not
#: borrow the family name.
METER_PARTS = frozenset({
    "conf", "conf-track", "conf-fill", "conf-fill-high", "conf-fill-medium",
    "conf-fill-low", "conf-fill-none", "conf-figure", "conf-word", "conf-none",
    "conf-high", "conf-medium", "conf-low",
})


def component_classes() -> frozenset[str]:
    """The class names that count as one of the four confidence components (and their parts)."""
    parts = set(METER_PARTS)
    for selector, _ in css_rules(CONFIDENCE_CSS.read_text(encoding="utf-8")):
        for name in re.findall(r"\.([A-Za-z_][-\w]*)", selector):
            if name == "conf" or name.startswith("conf-"):
                if not name.startswith(("conf-t", "conf-sw", "conf-dist")):
                    parts.add(name)
    # The text component's own parts and the two aggregate components, by family prefix.
    parts.add("conf-t")
    parts.add("conf-sw")
    parts.add("conf-dist")
    return frozenset(parts)


def selector_is_inside_a_component(selector: str, components: frozenset[str]) -> bool:
    """Whether **every** selector in a comma-separated list names one of the four components.

    A rule with one component branch and one non-component branch (`.conf-dist-track,
    .grade-dist-track`) still paints the non-component element with a confidence colour, so it
    is drift: the whole selector list must be scoped to the components."""
    singles = [single for single in selector.split(",") if single.strip()]
    if not singles:
        return False
    for single in singles:
        names = re.findall(r"\.([A-Za-z_][-\w]*)", single)
        if not any(name in components or name.startswith(("conf-t-", "conf-sw-", "conf-dist-"))
                   for name in names):
            return False
    return True


#: A declaration that reads one of the confidence colour tokens, by custom-property name.
CONF_TOKEN_REF = re.compile(r"--[a-z0-9-]*conf[a-z0-9-]*")
#: A declaration that reads one of the level colours.
LV_TOKEN_REF = re.compile(r"--color-lv[0-3]-(?:bg|ink|solid)")
#: A declaration that reads a `disagree` colour.
DISAGREE_REF = re.compile(r"--[a-z0-9-]*disagree[a-z0-9-]*")
#: The selectors FR-UI-95 confines to `lv*`: level chips/cells, vote dots, Q cells, score bars.
LEVEL_SELECTOR = re.compile(r"lvl|\.lv|\.vd|\.cell|score", re.IGNORECASE)
#: Non-colour tokens: they carry no hue, so a level/score selector may use them freely.
NON_COLOUR_TOKEN = re.compile(
    r"--(?:radius|space|font-size|font-weight|font-family|line-height|shadow|duration|"
    r"easing|layout)-")
#: Neutral colour tokens: greys, whites and the ink ramp carry no confidence hue either.
NEUTRAL_COLOUR_TOKEN = re.compile(
    r"--color-(?:bg|surface(?:-raised|-sunken)?|ink(?:-soft)?|muted|line(?:-strong)?|brand-ink)")


def conf_colour_problems(css_text: str, components: frozenset[str]) -> list[str]:
    """Rules reading a conf token whose selector is not one of the four components."""
    problems = []
    for selector, body in css_rules(css_text):
        tokens = sorted(set(CONF_TOKEN_REF.findall(body)))
        if tokens and not selector_is_inside_a_component(selector, components):
            problems.append(f"{' '.join(selector.split())} reads {', '.join(tokens)}")
    return problems


def level_colour_problems(css_text: str) -> list[str]:
    """Level/score selectors that read a non-`lv*`, non-neutral token."""
    problems = []
    for selector, body in css_rules(css_text):
        if not LEVEL_SELECTOR.search(selector):
            continue
        for token in sorted(set(re.findall(r"var\((--[a-z0-9-]+)\)", body))):
            if (LV_TOKEN_REF.fullmatch(token) or NON_COLOUR_TOKEN.match(token)
                    or NEUTRAL_COLOUR_TOKEN.fullmatch(token)):
                continue
            problems.append(f"{' '.join(selector.split())} reads {token}")
    return problems


def disagree_problems(css_text: str) -> list[str]:
    """Rules reading a disagreement token that are not disagreement selectors."""
    problems = []
    for selector, body in css_rules(css_text):
        tokens = sorted(set(DISAGREE_REF.findall(body)))
        if tokens and "disagree" not in selector.lower():
            problems.append(f"{' '.join(selector.split())} reads {', '.join(tokens)}")
    return problems


def built_css() -> tuple[Path, str]:
    """The one stylesheet the committed SPA bundle serves, with its text."""
    candidates = sorted((spa.BUNDLE_DIR / "assets").glob("*.css"))
    assert len(candidates) == 1, (
        f"the committed bundle should serve exactly one stylesheet, found {[p.name for p in candidates]}")
    return candidates[0], candidates[0].read_text(encoding="utf-8")


# --- TC-UI-92, static half ---------------------------------------------------------------------

#: The literals the UI must never hold next to a confidence (FR-UI-94): 0.85 is the old fixed
#: high cut-off, 0.6 the old low one, and the bare integers the same thresholds in percent.
#: `0.60` is the same constant as `0.6`, so the zero padding is consumed too.
THRESHOLD_LITERAL = re.compile(r"(?<![\d.])(0\.85|0\.6(?:0+)?|85|60)(?![\d.%])")
#: A mention of confidence on the same line as the literal — the pairing the rule forbids.
#: Deliberately not a bare `conf` prefix, which would match `config` and `confirm`.
CONF_MENTION = re.compile(
    r"confidence|conf(?:high|low|med|word|track|fill|dist|_|-)", re.IGNORECASE)


def threshold_literals_near_conf(source: str) -> list[str]:
    """Lines holding a band threshold literal next to a mention of `conf`."""
    out = []
    for number, line in enumerate(source.splitlines(), 1):
        if not CONF_MENTION.search(line) or not THRESHOLD_LITERAL.search(line):
            continue
        if _inside_a_comment(line):
            continue
        out.append(f"line {number}: {line.strip()}")
    return out


def _inside_a_comment(line: str) -> bool:
    """A line whose whole content is a `//` or `*`-prefixed comment (prose, not a constant)."""
    stripped = line.strip()
    return stripped.startswith(("//", "*", "/*"))


def ui_source_files() -> list[Path]:
    return [path for path in UI_SOURCE.rglob("*")
            if path.suffix in (".ts", ".tsx") and path.is_file()]


def test_tc_ui_92_static_the_ui_holds_no_band_threshold():
    """FR-UI-94 / CT-UI-21: the band is read from the read, never computed from a threshold."""
    problems = []
    for path in ui_source_files():
        for problem in threshold_literals_near_conf(path.read_text(encoding="utf-8")):
            problems.append(f"{path.relative_to(REPO_ROOT).as_posix()}: {problem}")
    assert not problems, (
        "TC-UI-92 static: a confidence band threshold lives in the UI, so the band could be "
        "computed instead of read:\n  " + "\n  ".join(problems))


def test_tc_ui_92_static_checker_reports_a_planted_threshold():
    """The negative control: the checker must see the constants a computing UI would hold,
    in every spelling the plan names, and must not mistake `config` for a confidence."""
    planted = (
        "// prose that says 60% is typical is not a threshold\n"
        "export const CONFIDENCE_HIGH = 0.85;\n"
        "const lowBelow = 0.6; // confidence\n"
        "const alsoLow = 0.60; // confidence\n"
        "const percentCut = 85; // confidence\n"
        "const percentFloor = 60; // confidence\n"
        "const config = { retries: 60 };\n"
        "const unrelated = 60;\n"
    )
    found = threshold_literals_near_conf(planted)
    assert len(found) == 5, found
    assert "CONFIDENCE_HIGH = 0.85" in found[0]
    assert "lowBelow = 0.6" in found[1]
    assert "alsoLow = 0.60" in found[2]
    assert "percentCut = 85" in found[3]
    assert "percentFloor = 60" in found[4]
    assert not any("config" in problem for problem in found)


# --- TC-UI-93 ----------------------------------------------------------------------------------


def test_tc_ui_93_static_conf_colours_live_only_in_the_confidence_components():
    """FR-UI-95 / CT-UI-20: confidence hues cannot be borrowed by another component."""
    components = component_classes()
    _path, css = built_css()
    conf = conf_colour_problems(css, components)
    screens = []
    for path in sorted(SCREENS_DIR.glob("*.css")):
        for token in sorted(set(CONF_TOKEN_REF.findall(path.read_text(encoding="utf-8")))):
            screens.append(f"{path.name} reads {token}")
    levels = level_colour_problems(css)
    disagree = disagree_problems(css)
    problems = []
    if conf:
        problems.append("confidence colours outside the four components: " + "; ".join(conf))
    if screens:
        problems.append("screen stylesheets reading a confidence token: " + "; ".join(screens))
    if levels:
        problems.append("level/score selectors reading a non-lv token: " + "; ".join(levels))
    if disagree:
        problems.append("disagreement colours outside disagreement selectors: "
                        + "; ".join(disagree))
    assert not problems, "TC-UI-93:\n  " + "\n  ".join(problems)


def test_tc_ui_93_static_checker_reports_planted_drift():
    """The negative controls: each half of the colour rule must be able to fail."""
    components = component_classes()
    planted_conf = ".screen-panel { color: var(--color-conf-low); }\n"
    assert conf_colour_problems(planted_conf, components) == [
        ".screen-panel reads --color-conf-low"]
    # One component branch does not launder the other branch in a selector list.
    planted_list = (".conf-dist-track, .grade-dist-track "
                    "{ background-color: var(--color-conf-track); }\n")
    assert conf_colour_problems(planted_list, components) == [
        ".conf-dist-track, .grade-dist-track reads --color-conf-track"]
    planted_level = ".lv-chip-high { background-color: var(--color-conf-low); }\n"
    assert level_colour_problems(planted_level) == [
        ".lv-chip-high reads --color-conf-low"]
    # A level chip using a neutral colour is allowed.
    neutral_level = ".score-bar { background-color: var(--color-lv1-bg); border-color: var(--color-line); }\n"
    assert level_colour_problems(neutral_level) == []
    planted_disagree = ".some-banner { border-color: var(--color-disagree); }\n"
    assert disagree_problems(planted_disagree) == [
        ".some-banner reads --color-disagree"]
    # A confidence component's own rule is allowed, the control for the other direction.
    allowed = ".conf .conf-fill-high { background-color: var(--color-conf-high); }\n"
    assert conf_colour_problems(allowed, components) == []


if __name__ == "__main__":  # pragma: no cover - a hand-run diagnostic for the dispatcher
    _path, _css = built_css()
    print("built stylesheet:", _path.relative_to(REPO_ROOT).as_posix())
    print("\n".join(conf_colour_problems(_css, component_classes())) or "no conf drift")
