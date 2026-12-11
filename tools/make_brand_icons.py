"""Generate the console's favicons from the one brand mark (FR-UI-65).

`ui/src/brand/mark.svg` is the only drawing of the mark. A favicon cannot read the page's CSS
variables, so this tool writes the *app-icon* variant (the mark on an indigo tile, in fixed
colours) to `ui/src/assets/favicon.svg` and renders it to PNG at 16, 32 and 180 px with the
headless Chromium the browser tests already use. Re-run it after changing the mark:

    .venv/Scripts/python.exe tools/make_brand_icons.py

Nothing here touches the network: the SVG is rendered from a data URL.
"""

from __future__ import annotations

import base64
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MARK = REPO / "ui" / "src" / "brand" / "mark.svg"
ASSETS = REPO / "ui" / "src" / "assets"

# The app-icon palette, from tokens.json: brand (#3730a3) tile; on it the ring and check need
# lighter tints to stay visible, so the ring is teal-300, the check white, the node amber-400.
TILE = "#3730a3"
APP_COLOURS = {
    "--color-secondary": "#5eead4",
    "--color-brand": "#ffffff",
    "--color-highlight": "#fbbf24",
}
SIZES = {"favicon-16.png": 16, "favicon-32.png": 32, "apple-touch-icon.png": 180}


def brand_name() -> str:
    """The product name, read from `ui/src/brand.ts` so it is never spelled a second time."""
    text = (REPO / "ui" / "src" / "brand.ts").read_text(encoding="utf-8")
    found = re.search(r'export const BRAND_NAME = "([^"]+)"', text)
    if found is None:
        raise SystemExit("ui/src/brand.ts has no BRAND_NAME constant")
    return found.group(1)


def app_icon_svg(mark: str) -> str:
    """The mark's paths, recoloured with fixed colours and scaled onto a rounded tile."""
    inner = re.search(r"<svg[^>]*>(.*)</svg>", mark, re.S)
    if inner is None:
        raise SystemExit(f"{MARK} is not an <svg> document")
    body = inner.group(1).strip()
    for variable, colour in APP_COLOURS.items():
        body = re.sub(r"var\(" + re.escape(variable) + r"(,[^)]*)?\)", colour, body)
    if "var(" in body:
        raise SystemExit("mark.svg uses a CSS variable the app icon has no colour for")
    # The heavier strokes keep the mark legible at 16 px.
    body = body.replace('stroke-width="2.6"', 'stroke-width="3"').replace('stroke-width="3.4"', 'stroke-width="3.9"')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" role="img" aria-label="{brand_name()}">'
        f'<rect width="32" height="32" rx="8" fill="{TILE}"/>'
        f'<g transform="translate(4.2 4.2) scale(.74)">{body}</g></svg>\n'
    )


def main() -> int:
    svg = app_icon_svg(MARK.read_text(encoding="utf-8"))
    (ASSETS / "favicon.svg").write_text(svg, encoding="utf-8", newline="\n")
    from playwright.sync_api import sync_playwright

    url = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    with sync_playwright() as p:
        # Fall back to any installed Chromium when this Playwright's own build is not downloaded.
        try:
            browser = p.chromium.launch()
        except Exception:
            installed = sorted(Path(p.chromium.executable_path).parents[2].glob("chromium-*/chrome-*/chrome.exe"))
            if not installed:
                raise
            browser = p.chromium.launch(executable_path=str(installed[-1]))
        for name, size in SIZES.items():
            page = browser.new_page(viewport={"width": size, "height": size})
            page.set_content(
                f'<html><body style="margin:0;background:transparent">'
                f'<img src="{url}" width="{size}" height="{size}" style="display:block"></body></html>'
            )
            page.wait_for_function("document.images[0].complete")
            page.screenshot(path=str(ASSETS / name), omit_background=True)
            page.close()
        browser.close()
    for name in ["favicon.svg", *SIZES]:
        print(name, (ASSETS / name).stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
