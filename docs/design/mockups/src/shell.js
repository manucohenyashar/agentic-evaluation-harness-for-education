// Mockup shell: injects the proposed top bar + sidebar (plan B.5) and inline icons.
const P = {
  home: '<path d="M3 10l9-7 9 7v10a2 2 0 0 1-2 2h-4v-6H9v6H5a2 2 0 0 1-2-2z"/>',
  users: '<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6 7-6s7 2 7 6"/><path d="M17 4a4 4 0 0 1 0 8M22 21c0-3-2-5-4-5.5"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h6"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M17 8l-5-5-5 5M12 3v12"/>',
  play: '<path d="M7 4l13 8-13 8z"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  review: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 14l2 2 4-4"/>',
  chart: '<path d="M3 3v18h18"/><path d="M8 17v-6M13 17V7M18 17v-4"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
  book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5V21h16"/>',
  alert: '<path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
  flag: '<path d="M4 22V4c4-2 8 2 12 0v10c-4 2-8-2-12 0"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  cog: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M2 12h3M19 12h3M4.9 19.1L7 17M17 7l2.1-2.1"/>',
  help: '<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01"/>',
  check: '<path d="M20 6L9 17l-5-5"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5M12 15V3"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
  arrow: '<path d="M5 12h14M13 5l7 7-7 7"/>',
  pkg: '<path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8M12 13v8"/>',
  eye: '<path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
  loader: '<path d="M21 12a9 9 0 1 1-6.2-8.6"/>',
  x: '<path d="M18 6L6 18M6 6l12 12"/>',
  zoom: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M11 8v6M8 11h6"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  wallet: '<path d="M20 7H5a2 2 0 0 1 0-4h13v4"/><path d="M3 5v14a2 2 0 0 0 2 2h15V7"/><circle cx="16" cy="14" r="1"/>',
};
window.icon = (n, extra = '') => `<svg class="i ${extra}" viewBox="0 0 24 24" aria-hidden="true">${P[n] || ''}</svg>`;

window.MARK = (s = 30, dark = false) => (dark ? (x) => x.replaceAll('#3730a3', '#c7d2fe').replace('#fffbeb', '#1e1b4b') : (x) => x)(`<svg width="${s}" height="${s}" viewBox="0 0 32 32" aria-hidden="true">
  <path d="M12.5 3.5h7" stroke="#3730a3" stroke-width="2.4" stroke-linecap="round"/>
  <path d="M10 9h12l-1.8-3.6h-8.4z" fill="#3730a3"/>
  <rect x="8" y="9" width="16" height="16.5" rx="4.5" fill="#fffbeb" stroke="#3730a3" stroke-width="2.4"/>
  <path d="M12 17.6l2.9 2.9 5.2-6" fill="none" stroke="#f59e0b" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M10.5 28.2h11" stroke="#3730a3" stroke-width="2.4" stroke-linecap="round"/>
</svg>`);

const STAGES = ['Set up the class', 'Create the test', 'Mark examples', 'Approve the test', 'Upload the papers', 'Read the papers', 'Grade', 'Review', 'Export results'];

function buildShell() {
  const b = document.body;
  if (b.dataset.noshell !== undefined) {
    b.querySelectorAll('[data-i]').forEach((el) => { el.insertAdjacentHTML('afterbegin', icon(el.dataset.i)); });
    b.querySelectorAll('[data-mark]').forEach((el) => { el.innerHTML = MARK(Number(el.dataset.mark), el.classList.contains('dark')); });
    return;
  }
  const active = b.dataset.active || 'home';
  const cur = Number(b.dataset.step || 9);
  const run = b.dataset.run || 'done';
  const nav = (k, ic, label, count) =>
    `<div class="nav ${k === active ? 'active' : ''}">${icon(ic)}${label}${count ? `<span class="count">${count}</span>` : ''}</div>`;
  const steps = STAGES.map((s, i) => {
    const n = i + 1;
    const cls = (n < cur ? 'done' : n === cur ? 'cur' : '') + (String(n) === b.dataset.on ? ' on' : '');
    return `<li class="${cls}"><span class="sdot">${n < cur ? icon('check') : n}</span>${s}</li>`;
  }).join('');
  const job = run === 'running'
    ? `<span class="job">${icon('loader')}Grading · 70%</span>` : '';
  const top = `<header class="topbar">
    <div class="brand">${MARK(30)}<span>Lantern <small>grading console</small></span></div>
    <nav class="crumbs" aria-label="Context">
      <span class="ctx"><span class="dot"></span><span class="k">Class</span><b>English 7 · Room 4</b>${icon('down')}</span>
      <span class="sep">›</span>
      <span class="ctx"><span class="dot"></span><span class="k">Test</span><b>Reading check 1</b><span class="muted sm">v1</span>${icon('down')}</span>
      <span class="sep">›</span>
      <span class="ctx"><span class="dot ${run === 'running' ? 'info' : ''}"></span><span class="k">Run</span><b>9 Dec</b>${icon('down')}</span>
    </nav>
    <div class="gsearch">${icon('search')}<span>Search students, answers, logs…</span><kbd>Ctrl K</kbd></div>
    <div class="right">${job}<span class="iconbtn">${icon('help')}</span><span class="iconbtn">${icon('more')}</span><span class="avatar-sm">AT</span></div>
  </header>`;
  const side = `<aside class="side">
    ${nav('home', 'home', 'Home')}
    <h6>Grading day</h6>
    <ol class="steps">${steps}</ol>
    <h6>Records</h6>
    ${nav('results', 'chart', 'Results')}
    ${nav('grading', 'list', 'Grades by question')}
    ${nav('review', 'review', 'Review queue', b.dataset.reviewcount || '')}
    ${nav('past', 'history', 'Past tests')}
    ${nav('rubrics', 'file', 'Test & rubrics')}
    <h6>Operations</h6>
    ${nav('parked', 'alert', 'Parked', b.dataset.parked || '')}
    ${nav('logs', 'search', 'Jobs & logs')}
    <div class="foot">${nav('settings', 'cog', 'Settings')}${nav('status', 'activity', 'System status')}${nav('help', 'book', 'Manuals & help')}</div>
  </aside>`;
  const content = b.innerHTML;
  b.innerHTML = top + `<div class="shell">${side}<main>${content}</main></div>` +
    `<div class="watermark">Design mockup · not the shipped UI</div>`;
  b.querySelectorAll('[data-i]').forEach((el) => { el.insertAdjacentHTML('afterbegin', icon(el.dataset.i)); });
  b.querySelectorAll('[data-variant]').forEach((el) => { el.style.display = location.hash === '#' + el.dataset.variant ? '' : 'none'; });
}
document.addEventListener('DOMContentLoaded', buildShell);
