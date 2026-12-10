# Console redesign mockups

Static mockups of the proposed look from
[console-visual-rebuild-plan.md](../console-visual-rebuild-plan.md). They illustrate the
direction only: they are not the shipped UI and not a pixel spec. The plan's work packages
and acceptance criteria govern the implementation.

| Image | Shows | Plan sections / issues |
|---|---|---|
| [brand.png](brand.png) | Four name and logo options (Lantern recommended), palette, type scale, core components | B.2, B.3, B.4 · VI-001–007, VI-174 |
| [home.png](home.png) | Dashboard: next-step hero, the nine stages as a flow graph, stat tiles, activity, what to reteach | B.5, B.6, WP-04/05 · VI-020–046 |
| [results.png](results.png) | Results Overview tab: status banner, KPI tiles, "What to reteach" chart, grade distribution, student table | WP-18 · VI-120–127, VI-210/211 |
| [review.png](review.png) | Review queue: time budget, progress, one disputed answer, level cards with grader votes, queue rail | WP-17 · VI-110–115 |
| [monitor.png](monitor.png) | Running grading run: progress ring, stage pipeline, per-criterion grader progress (never per student, R63), overflow menu with danger item | WP-15 · VI-102–105 |

The sample class, students and numbers are invented. The Lantern name is a placeholder
until a name is chosen.

## Regenerate

The sources are in `src/`: HTML, `mock.css` (the B.3 token proposal) and `shell.js` (the
shared top bar, sidebar and inline icons). They use only the vendored Inter fonts from
`ui/src/fonts`, so they render offline.

```powershell
.venv\Scripts\python.exe docs\design\mockups\src\render.py
```

This writes 1440 px-wide full-page PNGs next to this README. It uses Playwright with the
Edge channel.
