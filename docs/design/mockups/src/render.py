"""Render the mockup HTML files to PNG (1440 px wide, full page).

Usage: .venv/Scripts/python docs/design/mockups/src/render.py [name | name#variant ...]
A variant (e.g. class#new) loads the page with that URL hash and writes class-new.png.
With no arguments, renders every page plus the variants listed in VARIANTS.
"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

SRC = Path(__file__).resolve().parent
OUT = SRC.parent
VARIANTS = ['class#new', 'runstart#confirm']
names = sys.argv[1:] or sorted(p.stem for p in SRC.glob('*.html')) + VARIANTS
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge')
    page = browser.new_page(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    for name in names:
        stem, _, variant = name.partition('#')
        url = (SRC / f'{stem}.html').as_uri() + (f'#{variant}' if variant else '')
        page.goto('about:blank')
        page.goto(url)
        page.wait_for_load_state('networkidle')
        page.evaluate('document.fonts.ready')
        page.wait_for_timeout(300)
        out = OUT / (f'{stem}-{variant}.png' if variant else f'{stem}.png')
        full = not variant  # dialogs are shown in the first viewport only
        page.screenshot(path=str(out), full_page=full)
        h = page.evaluate('document.documentElement.scrollHeight')
        print(f'{out.name}: 1440x{h if full else 900}')
    browser.close()
