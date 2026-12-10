"""Render the mockup HTML files to PNG (1440 px wide, full page).

Usage: .venv/Scripts/python docs/design/mockups/src/render.py [name ...]
"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

SRC = Path(__file__).resolve().parent
OUT = SRC.parent
names = sys.argv[1:] or sorted(p.stem for p in SRC.glob('*.html'))
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge')
    page = browser.new_page(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    for name in names:
        page.goto((SRC / f'{name}.html').as_uri())
        page.wait_for_load_state('networkidle')
        page.evaluate('document.fonts.ready')
        page.wait_for_timeout(300)
        out = OUT / f'{name}.png'
        page.screenshot(path=str(out), full_page=True)
        h = page.evaluate('document.documentElement.scrollHeight')
        print(f'{out.name}: 1440x{h}')
    browser.close()
