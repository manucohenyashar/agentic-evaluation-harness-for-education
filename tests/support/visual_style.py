"""Story T7 (#1086) helpers: the token, contrast, type and brand probes the Daymark cases share
(`console_visual_test_plan.md` TC-UI-56/57/58/59/104/105; delta FR-UI-62…65, NFR-UI-10/11).

Two halves:

* **Python oracles** — WCAG relative luminance and contrast ratio, and the two thresholds
  (4.5:1 for text, 3:1 for component boundaries, WCAG 1.4.3 / 1.4.11). The thresholds are
  inclusive: a ratio of exactly 3.0 passes 3:1. They are kept apart from any probe so the
  boundary case (TC-UI-57) is a unit test of the function every other check uses.
* **Browser probes** — JavaScript evaluated on a served page. Each returns a list of problems
  naming the element, never a bare boolean, so a red run says where.

`STYLE_PROBE_JS` extends TC-UI-04's `_STYLE_PROBE` (`test_spa_hub_screens.py`) to the
categories FR-UI-62 adds: `fontWeight` and `lineHeight`. Token values are normalized by the
browser itself (a hidden probe element), so `#3730a3` and `rgb(55, 48, 163)` compare equal and
`1.5rem` compares equal to `24px`.
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FONTS_DIR = REPO_ROOT / "ui" / "src" / "fonts"
EMPTY_ILLUSTRATIONS_DIR = REPO_ROOT / "ui" / "src" / "brand" / "empty"
BRAND_TS = REPO_ROOT / "ui" / "src" / "brand.ts"
MARK_SVG = REPO_ROOT / "ui" / "src" / "brand" / "mark.svg"

TEXT_MINIMUM = 4.5
BOUNDARY_MINIMUM = 3.0

#: FR-UI-64's type scale in px — tokens.json `fontSize` xs…4xl at a 16 px root.
FONT_SCALE_PX = (12, 14, 16, 18, 20, 24, 30, 36)
#: FR-UI-64: body measure, in "0" widths (CSS `ch`).
MEASURE_CH = 72

BRAND_NAME = "Daymark"
BRAND_TITLE = "Daymark — grading console"
#: FR-UI-65's six empty states, by file stem.
EMPTY_ILLUSTRATIONS = ("no-class", "no-test", "no-papers", "nothing-parked", "review-empty",
                       "all-done")
EMPTY_ILLUSTRATION_MAX_BYTES = 4 * 1024


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    """WCAG 2.x relative luminance of an sRGB triple."""
    def channel(value: int) -> float:
        scaled = value / 255.0
        return scaled / 12.92 if scaled <= 0.04045 else ((scaled + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    lighter, darker = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def meets(ratio: float, minimum: float) -> bool:
    """Inclusive and unrounded: WCAG's "at least 3:1" admits 3.0 and nothing below it. The
    epsilon only absorbs float noise in a ratio computed to be exactly the minimum; it is far
    smaller than one RGB step (about 0.04 near 3:1), so no real colour slips through."""
    return ratio >= minimum - 1e-9


def contrast_problems(colours: dict[str, tuple[int, int, int]],
                      pairs: list[tuple[str, str]], minimum: float) -> list[str]:
    """Each (foreground, background) token pair below `minimum`, or naming a missing token."""
    problems = []
    for fg, bg in pairs:
        missing = [name for name in (fg, bg) if name not in colours]
        if missing:
            problems.append(f"{fg} on {bg}: no such colour token {missing}")
            continue
        ratio = contrast_ratio(colours[fg], colours[bg])
        if not meets(ratio, minimum):
            problems.append(f"{fg} on {bg}: {ratio:.2f}:1, below {minimum}:1")
    return problems


# --- browser probes ---------------------------------------------------------------------------

STYLE_PROBE_JS = """(tokens) => {
  const probe = document.createElement('div');
  document.body.appendChild(probe);
  const norm = (prop, value) => { probe.style.cssText = ''; probe.style[prop] = value;
                                   return getComputedStyle(probe)[prop]; };
  const set = (cat, prop) => new Set(Object.values(tokens[cat] || {}).map(v => norm(prop, v)));
  const allowed = {
    color: set('color', 'color'),
    fontSize: set('fontSize', 'fontSize'),
    fontWeight: set('fontWeight', 'fontWeight'),
    lineHeight: set('lineHeight', 'lineHeight'),
    space: set('space', 'paddingTop'),
    radius: set('radius', 'borderTopLeftRadius'),
    shadow: set('shadow', 'boxShadow'),
  };
  probe.remove();
  const clear = new Set(['rgba(0, 0, 0, 0)', 'transparent']);
  const out = [];
  const visible = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
                            return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden'; };
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest('svg') || ['SCRIPT', 'STYLE'].includes(el.tagName) || !visible(el)) continue;
    const cs = getComputedStyle(el);
    const where = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
                  (typeof el.className === 'string' && el.className ? '.' + el.className.trim().split(/\\s+/).join('.') : '');
    const check = (cat, prop, value, extra) => {
      if (!allowed[cat].has(value) && !(extra || []).includes(value) && !clear.has(value))
        out.push(`${where} ${prop}: ${value} is not a ${cat} token`);
    };
    check('color', 'color', cs.color);
    check('color', 'background-color', cs.backgroundColor);
    for (const side of ['Top', 'Right', 'Bottom', 'Left']) {
      if (parseFloat(cs['border' + side + 'Width']) > 0)
        check('color', 'border-' + side.toLowerCase() + '-color', cs['border' + side + 'Color']);
      check('space', 'padding-' + side.toLowerCase(), cs['padding' + side], ['0px']);
    }
    for (const gap of ['rowGap', 'columnGap']) check('space', gap, cs[gap], ['0px', 'normal']);
    check('fontSize', 'font-size', cs.fontSize);
    check('fontWeight', 'font-weight', cs.fontWeight);
    check('lineHeight', 'line-height', cs.lineHeight, ['normal']);
    for (const corner of ['TopLeft', 'TopRight', 'BottomLeft', 'BottomRight'])
      check('radius', 'border-radius', cs['border' + corner + 'Radius'], ['0px']);
    check('shadow', 'box-shadow', cs.boxShadow, ['none']);
  }
  return out;
}"""

#: TC-UI-04's composited-background contrast walk, unchanged in method: every element owning a
#: text node, its colour blended over the stack of backgrounds beneath it.
TEXT_CONTRAST_PROBE_JS = """(minimum) => {
  const parse = (c) => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return [255,255,255,1];
                         const p = m[1].split(',').map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const blend = (top, bottom) => { const a = top[3];
    return [0,1,2].map(i => top[i] * a + bottom[i] * (1 - a)).concat([1]); };
  const background = (el) => { const layers = [];
    for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor);
      if (c[3] > 0) { layers.push(c); if (c[3] >= 1) break; } }
    let bg = [255,255,255,1]; for (const layer of layers.reverse()) bg = blend(layer, bg); return bg; };
  const lum = (c) => { const ch = c.slice(0,3).map(v => { v /= 255;
    return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]; };
  const out = []; let checked = 0;
  for (const el of document.body.querySelectorAll('*')) {
    const own = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
    const r = el.getBoundingClientRect();
    if (!own || r.width === 0 || r.height === 0 || getComputedStyle(el).visibility === 'hidden') continue;
    if (el.closest('[disabled], [aria-disabled="true"]')) continue;  // WCAG 1.4.3 exempts inactive controls
    const bg = background(el); const fg = blend(parse(getComputedStyle(el).color), bg);
    const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x);
    const ratio = (a + 0.05) / (b + 0.05); checked++;
    if (ratio < minimum - 1e-9)
      out.push(`${el.tagName.toLowerCase()} "${el.textContent.trim().slice(0, 40)}": ${ratio.toFixed(2)}:1`);
  }
  return {out, checked};
}"""

#: FR-UI-63's non-text half on the page: every enabled, visible form control's border, against
#: `surface` (the delta states the reference). `surface` is passed in as an `rgb(...)` string.
BOUNDARY_PROBE_JS = """([surface, minimum]) => {
  const parse = (c) => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return null;
                         const p = m[1].split(',').map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lum = (c) => { const ch = c.slice(0,3).map(v => { v /= 255;
    return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]; };
  const base = parse(surface);
  const ratio = (c) => { const [a, b] = [lum(c), lum(base)].sort((x, y) => y - x); return (a + 0.05) / (b + 0.05); };
  const out = []; let checked = 0;
  const sel = 'input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=file]):not([disabled]), select:not([disabled]), textarea:not([disabled])';
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    // A field drawn by its wrapper (the search box: an icon and a bare input in one bordered
    // `*-field`) is bounded by the wrapper's border.
    const wrapper = el.parentElement && /-field\\b/.test(String(el.parentElement.className))
      ? el.parentElement : el;
    const cs = getComputedStyle(parseFloat(getComputedStyle(el).borderTopWidth) > 0 ? el : wrapper);
    const sides = ['Top', 'Right', 'Bottom', 'Left'].filter(s => parseFloat(cs['border' + s + 'Width']) > 0);
    const where = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '');
    checked++;
    if (!sides.length) { out.push(`${where}: no visible border at all`); continue; }
    for (const side of sides) {
      const c = parse(cs['border' + side + 'Color']);
      if (!c || c[3] < 1) { out.push(`${where} border-${side.toLowerCase()}: translucent ${cs['border' + side + 'Color']}`); continue; }
      const v = ratio(c);
      if (v < minimum - 1e-9)
        out.push(`${where} border-${side.toLowerCase()}: ${v.toFixed(2)}:1 against surface`);
    }
  }
  return {out, checked};
}"""

#: FR-UI-64 on the page: sizes on the scale, tabular figures in numeric cells, measure.
TYPE_PROBE_JS = """([scale, measureCh, measureExempt]) => {
  const out = [];
  const visible = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
                            return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden'; };
  const allowed = new Set(scale.map(v => v + 'px'));
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest('svg') || !visible(el)) continue;
    const own = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own) continue;
    const size = getComputedStyle(el).fontSize;
    if (!allowed.has(size))
      out.push(`${el.tagName.toLowerCase()} "${el.textContent.trim().slice(0, 30)}": font-size ${size} is off the scale`);
  }
  for (const cell of document.querySelectorAll('td, th[scope=row]')) {
    if (!visible(cell)) continue;
    const text = cell.innerText.trim();
    if (!/^[\\s$€£₦₹%+\\-–.,:/\\d]+$/.test(text) || !/\\d/.test(text)) continue;
    const variant = getComputedStyle(cell).fontVariantNumeric;
    if (!variant.includes('tabular-nums'))
      out.push(`numeric cell "${text.slice(0, 20)}": font-variant-numeric is ${variant}, not tabular-nums`);
  }
  for (const p of document.querySelectorAll('main p')) {
    if (!visible(p) || !p.textContent.trim()) continue;
    if ((measureExempt || []).some(sel => p.closest(sel))) continue;
    const cs = getComputedStyle(p);
    const zero = document.createElement('span');
    zero.textContent = '0'; zero.style.cssText = 'position:absolute;visibility:hidden;white-space:nowrap';
    zero.style.font = cs.font;
    document.body.appendChild(zero);
    const ch = zero.getBoundingClientRect().width; zero.remove();
    const width = p.getBoundingClientRect().width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    if (ch > 0 && width / ch > measureCh + 0.5)
      out.push(`p "${p.textContent.trim().slice(0, 30)}": ${(width / ch).toFixed(1)}ch wide, over ${measureCh}ch`);
  }
  return out;
}"""

#: Every `@font-face` `src` URL in the document's stylesheets, resolved, plus each face's status.
FONT_FACES_JS = """async () => {
  await document.fonts.ready;
  const urls = [];
  const walk = (rules) => { for (const rule of rules) {
    if (rule.type === CSSRule.FONT_FACE_RULE) {
      const src = rule.style.getPropertyValue('src');
      for (const m of src.matchAll(/url\\(\\s*["']?([^"')]+)["']?\\s*\\)/g))
        urls.push(new URL(m[1], rule.parentStyleSheet.href || document.baseURI).href);
    } else if (rule.cssRules) { walk(rule.cssRules); } } };
  for (const sheet of document.styleSheets) { try { walk(sheet.cssRules); } catch (e) { urls.push('unreadable:' + (sheet.href || 'inline')); } }
  const faces = Array.from(document.fonts).map(f => ({family: f.family, weight: f.weight, status: f.status}));
  return {urls, faces};
}"""

#: FR-UI-65 on the page: the title, the favicon links (resolved), the top-bar home link.
BRAND_PROBE_JS = """() => {
  const icons = Array.from(document.querySelectorAll('link[rel~=icon], link[rel=apple-touch-icon]'))
    .map(l => ({rel: l.getAttribute('rel'), sizes: l.getAttribute('sizes'), href: l.href}));
  const home = document.querySelector('header a.context-home');
  return {title: document.title, icons,
          home: home ? {href: home.getAttribute('href'), text: home.innerText.trim(),
                        mark: !!home.querySelector('svg')} : null};
}"""
