"""The manuals pages as the server-rendered console serves them (M-HELP, FR-HELP-01).

The SPA's Q&A panel cites manual sections, and a citation "resolves" only when following it
lands on a page that carries an element of that id — so the pages the citations point at are
part of the citation rule. They are served here, from the console's server-rendered surface
(the `/assets/console.css` precedent in `server.do_GET`), as pure functions of the packaged
manuals: a read creates and touches no stored byte, and the SPA itself never calls the
manuals reads, so the panel's traffic is exactly the ask endpoint (TC-REQ-129).

Anchors. `aeh.help` derives each section's anchor within its manual; this page renders all
manuals from one origin, so a section's element id is the anchor the read payload carries,
verbatim, and the manual's id rides in the path: a citation is
`/manuals/{manual_id}#{anchor}`. Two pages therefore share the convention — this renderer
owns the target side, the SPA builds the href side — and both quote it in their docstrings.

Presentation. A manual is for a teacher to read, so its source Markdown is rendered as real
headings, lists, tables and code (`aeh.console.manual_markdown`) instead of escaped plain
text. The `data-role` markers stay on the same elements the citation rule and the tests read.
"""

from __future__ import annotations

from html import escape

from .html import _page
from .help_read import MANUAL_ID_PARAM
from .manual_markdown import render_markdown

_LIBRARY_TITLE = "Manuals"
_MANUAL_TITLE_TEMPLATE = "Manual: {title}"


def _toc_link(manual_id: str, anchor: str, heading: str) -> str:
    quoted = escape(manual_id, quote=True)
    return (
        f'<li><a href="/manuals/{quoted}#{escape(anchor)}">{escape(heading)}</a></li>'
    )


def manuals_library_html() -> str:
    """The library page: every packaged manual with its table of contents, linking into the
    manual's own page at the section's anchor."""
    from aeh.help import load_manuals

    sections = []
    for manual in load_manuals():
        links = "".join(
            _toc_link(manual.manual_id, entry.anchor, entry.heading)
            for entry in manual.toc
        )
        quoted = escape(manual.manual_id, quote=True)
        sections.append(
            f'<section class="manual-card" data-role="manual-listing" data-manual="{quoted}">'
            f'<h2><a href="/manuals/{quoted}">{escape(manual.title)}</a></h2>'
            f'<ul class="manual-card-toc" data-role="manual-toc">{links}</ul></section>'
        )
    return _page(
        _LIBRARY_TITLE,
        '<main class="manual-library" data-role="manual-library">'
        '<p class="manual-lede">Every manual the console ships. Start with the teacher guide; '
        "the operating tutorial walks each screen, and the operator manuals cover setup and "
        "the live-test day.</p>"
        f'{"".join(sections)}</main>',
        body_class="manual-body manual-library-body",
    )


def _manual_head() -> str:
    return (
        '<header class="manual-head">'
        '<nav class="manual-nav" aria-label="Manual navigation">'
        '<a href="/">← Back to the console</a>'
        '<a href="/manuals">All manuals</a>'
        "</nav>"
        "</header>"
    )


def manual_page_html(manual_id: str) -> str | None:
    """One manual as a page, or `None` when no packaged manual carries the id — the caller
    answers an unknown id with a 404, never a guessed manual."""
    from aeh.help import load_manuals

    for manual in load_manuals():
        if manual.manual_id != manual_id:
            continue
        toc = "".join(
            f'<li><a href="#{escape(entry.anchor)}">{escape(entry.heading)}</a></li>'
            for entry in manual.toc
        )
        sections = "".join(
            f'<section class="manual-section" data-role="manual-section" '
            f'id="{escape(s.anchor)}">'
            f"<h{min(6, max(2, s.level))}>{escape(s.heading)}</h{min(6, max(2, s.level))}>"
            f'<div class="manual-text" data-role="manual-text">{render_markdown(s.text)}</div>'
            "</section>"
            for s in manual.sections
        )
        title = _MANUAL_TITLE_TEMPLATE.format(title=manual.title)
        return _page(
            title,
            '<main class="manual-page" data-role="manual-page">'
            f"{_manual_head()}"
            f'<nav class="manual-toc" data-role="manual-toc" aria-label="On this page">'
            f"<h2>On this page</h2><ol>{toc}</ol></nav>"
            f'<article class="manual-article">{sections}</article>'
            "</main>",
            body_class="manual-body manual-page-body",
        )
    return None


__all__ = ["MANUAL_ID_PARAM", "manual_page_html", "manuals_library_html"]
