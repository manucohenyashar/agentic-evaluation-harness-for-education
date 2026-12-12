"""TC-UI-60, the one-kit rule (FR-UI-66), story T8 (#1087): the static half.

Test plan `docs/design/console_visual_test_plan.md` §3.2:

* **No file under `ui/src/screens/` imports from outside `components/ui/`, `components/` or
  React.** The delta's own wording (FR-UI-66) is *no screen imports a vendor primitive* — the
  app's own modules (`../api`, `../selection`, `../wizard/…`) are not primitives, and
  `lucide-react` is the one icon dependency SEC-14 lets the kit carry, so both are outside the
  claim. What the case forbids is a vendor **component** package (a second dialog, menu or
  button implementation) arriving in a screen.
* **No screen stylesheet contains a literal colour, px value or shadow.** The screen sheets
  moved out of `app.css` in #1058; this case holds them to the token-only rule.
* The rendered-classes half (each semantic class the tests read renders on some route) is
  the browser case in `tests/browser/spa/test_tc_ui_60_64_kit.py`.

**Written-ahead status.** The import rule passes today. The stylesheet rules do not: the moved
screen sheets still carry 68 literal px values and one literal shadow
(`inset 3px 0 0 var(--color-brand)`). Those two cases carry `writtenahead`; the registry's
`#1087 kit px` and `#1087 kit colour and shadow` probes are the cases themselves, so they
unmark exactly when they go green.
The issue's `Written ahead of implementation: no` predates that measurement; see the PR.

Oracle: the source files, scanned by the pure functions below (each has a planted negative).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.support import spa

SCREENS_DIR = spa.SPA_SOURCE_DIR / "src" / "screens"
SCREEN_STYLES_DIR = spa.SPA_SOURCE_DIR / "src" / "styles" / "screens"

#: Packages a screen may import. `react` is the framework; `lucide-react` is the icon set the
#: kit and the rebuild plan's icon rule already use (SEC-14 declares both dependencies).
ALLOWED_PACKAGES = frozenset({"react", "lucide-react"})
#: An import/export clause at the start of a line, up to the module specifier. Anchoring on
#: `^` and stopping at the statement's `;` keeps prose and template literals (which contain the
#: words "from '…'") out of the scan. Dynamic `import("pkg")` is scanned separately.
IMPORT_RE = re.compile(
    r"""^\s*(?:import|export)\b[^;]*?\bfrom\s*["']([^"']+)["']|^\s*import\s*["']([^"']+)["']""",
    re.M)
DYNAMIC_IMPORT_RE = re.compile(r"""\bimport\s*\(\s*["']([^"']+)["']\s*\)""")

COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
COLOUR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(")
#: CSS named colours, at a value position (a token name's `-strong` has a hyphen before it).
NAMED_COLOUR_RE = re.compile(
    r"(?<![-\w])(?:red|blue|green|black|white|gray|grey|orange|purple|yellow|pink|brown|cyan|"
    r"magenta|navy|teal|olive|maroon|lime|aqua|fuchsia|silver)(?![-\w])", re.I)
PX_RE = re.compile(r"(?<![\w.])(-?\d*\.?\d+)px\b")
SHADOW_RE = re.compile(r"(?:box|text)-shadow\s*:\s*([^;]+);")


def source_files(directory: Path = SCREENS_DIR) -> list[Path]:
    return sorted(p for p in directory.rglob("*") if p.suffix in {".ts", ".tsx"})


def stylesheets(directory: Path = SCREEN_STYLES_DIR) -> list[Path]:
    return sorted(directory.rglob("*.css"))


def import_problems(directory: Path = SCREENS_DIR) -> list[str]:
    """Every import in a screen whose package is neither React nor the icon set, and every
    vendor primitive (a bare package specifier) outside that set, static or dynamic."""
    problems = []
    for path in source_files(directory):
        text = path.read_text(encoding="utf-8")
        specifiers = [next((g for g in groups if g), "")
                      for groups in IMPORT_RE.findall(text)]
        specifiers += DYNAMIC_IMPORT_RE.findall(text)
        for specifier in specifiers:
            if not specifier or specifier.startswith(".") or specifier.startswith("/"):
                continue
            package = specifier.split("/")[0] if not specifier.startswith("@") else \
                "/".join(specifier.split("/")[:2])
            if package not in ALLOWED_PACKAGES:
                problems.append(f"{path.name}: imports {specifier!r}")
    return problems


def literal_colour_problems(directory: Path = SCREEN_STYLES_DIR) -> list[str]:
    problems = []
    for path in stylesheets(directory):
        text = COMMENT_RE.sub("", path.read_text(encoding="utf-8"))
        for match in COLOUR_RE.finditer(text):
            problems.append(f"{path.name}: literal colour {match.group(0)!r}")
        for match in NAMED_COLOUR_RE.finditer(text):
            problems.append(f"{path.name}: named colour {match.group(0)!r}")
    return problems


def literal_px_problems(directory: Path = SCREEN_STYLES_DIR) -> list[str]:
    problems = []
    for path in stylesheets(directory):
        text = COMMENT_RE.sub("", path.read_text(encoding="utf-8"))
        for match in PX_RE.finditer(text):
            problems.append(f"{path.name}: literal length {match.group(0)!r}")
    return problems


def literal_shadow_problems(directory: Path = SCREEN_STYLES_DIR) -> list[str]:
    """A shadow whose every part is not a `var(--shadow-…)` token. `none` is no shadow and
    is allowed; a composed value may use several tokens (and `inset`/`0` are structure, not a
    scale value — but a literal length inside a shadow is exactly what the rule forbids)."""
    problems = []
    for path in stylesheets(directory):
        text = COMMENT_RE.sub("", path.read_text(encoding="utf-8"))
        for match in SHADOW_RE.finditer(text):
            value = match.group(1).strip()
            if value == "none":
                continue
            parts = [part.strip() for part in re.split(r",(?![^(]*\))", value) if part.strip()]
            for part in parts:
                tokens = re.findall(r"var\(--shadow-[a-z-]+\)", part)
                rest = re.sub(r"var\(--shadow-[a-z-]+\)", "", part)
                structure = rest.replace("inset", "").replace("0", "").strip()
                if not tokens or PX_RE.search(structure) or COLOUR_RE.search(structure):
                    problems.append(f"{path.name}: literal shadow {value!r}")
                    break
    return problems


# --- the cases ---------------------------------------------------------------------------------


def test_tc_ui_60_no_screen_imports_a_vendor_primitive():
    problems = import_problems()
    assert not problems, (
        "FR-UI-66: a screen reaches a vendor primitive outside the kit:\n  "
        + "\n  ".join(problems))


@pytest.mark.writtenahead
def test_tc_ui_60_no_screen_stylesheet_has_a_literal_px():
    problems = literal_px_problems()
    assert not problems, (
        f"FR-UI-66: {len(problems)} literal px value(s) in the screen stylesheets; the first "
        f"few: {problems[:8]}")


@pytest.mark.writtenahead
def test_tc_ui_60_no_screen_stylesheet_has_a_literal_colour_or_shadow():
    problems = literal_colour_problems() + literal_shadow_problems()
    assert not problems, (
        f"FR-UI-66: {len(problems)} literal colour/shadow value(s) in the screen "
        f"stylesheets: {problems[:8]}")


def test_tc_ui_60_the_static_scanners_can_fail(tmp_path):
    """Each scanner above has a planted negative, so a green run is evidence the tree is clean
    rather than that the scanner sees nothing."""
    screens = tmp_path / "screens"
    style = tmp_path / "screens.css"
    screens.mkdir()
    (screens / "Bad.tsx").write_text(
        'import { Dialog } from "@radix-ui/react-dialog";\n'        'import { Button } from "../components/ui/Button";\n'
        'import { Lock } from "lucide-react";\n', encoding="utf-8")
    style.write_text(
        "/* #1058 is a comment, not a colour */\n"
        ".x { color: #ff0000; width: 13px; box-shadow: inset 3px 0 0 var(--color-brand); }\n"
        ".y { box-shadow: var(--shadow-card); }\n"
        ".z { color: purple; margin-left: -1px; }\n", encoding="utf-8")
    findings = {
        "import": import_problems(screens),
        "colour": literal_colour_problems(tmp_path),
        "px": literal_px_problems(tmp_path),
        "shadow": literal_shadow_problems(tmp_path),
    }
    assert findings["import"] == ["Bad.tsx: imports '@radix-ui/react-dialog'"]
    assert any("#ff0000" in p for p in findings["colour"]), findings
    assert any("named colour 'purple'" in p for p in findings["colour"]), findings
    assert any("13px" in p for p in findings["px"]), findings
    assert any("-1px" in p for p in findings["px"]), findings
    assert any("inset 3px" in p for p in findings["shadow"]), findings
    # A dynamic vendor import is the same rule.
    (screens / "Lazy.tsx").write_text(
        'const m = await import("@radix-ui/react-menu");\n', encoding="utf-8")
    assert any("Lazy.tsx" in p and "@radix-ui/react-menu" in p
               for p in import_problems(screens)), "a dynamic import was not scanned"
