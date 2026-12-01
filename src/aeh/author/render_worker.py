"""The render worker: the process that decodes an untrusted page, so that it can be ended.

Started by `render_process.py`, which owns its deadline, its memory bound and its scratch
folder. It says it is ready, reads one request from stdin, writes one reply to stdout and
exits. Both are a JSON line and raw bytes; nothing in a reply is ever executed or unpickled.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, BinaryIO

from .preview_budget import Budget, PasswordProtected, SourceCorrupt, SourceOverLimit
from .render_docx import convert_docx
from .render_errors import InvalidPage, LayoutUnavailable, RenderOverLimit
from .render_pdf import DrawnPage, render_pdf_page
from .settings import SourceLimits

READY = b"R"


def main() -> None:
    replies = _take_stdout()
    _hide_error_dialogs()
    # What drawing needs is loaded before the clock starts.
    import PIL.Image  # noqa: F401
    import pypdf  # noqa: F401
    import pypdfium2  # noqa: F401
    replies.write(READY)
    replies.flush()
    request = json.loads(sys.stdin.buffer.readline())
    reply, image = _answer(request, sys.stdin.buffer.read(request["size"]))
    replies.write(json.dumps(reply).encode("ascii") + b"\n")
    replies.write(image)
    replies.flush()


def _take_stdout() -> BinaryIO:
    """The reply channel, with fd 1 pointed elsewhere so that no library writes into it."""
    replies = os.fdopen(os.dup(1), "wb")
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    return replies


def _hide_error_dialogs() -> None:
    if sys.platform == "win32":
        import ctypes
        # SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX
        ctypes.windll.kernel32.SetErrorMode(0x8003)


def _answer(request: dict[str, Any], data: bytes) -> tuple[dict[str, Any], bytes]:
    converted = False
    try:
        budget = Budget(SourceLimits(**request["limits"]))
        if request["scratch"]:
            data = convert_docx(
                data, Path(request["scratch"]), request["docx_renderer"], budget)
            converted = True
        return _drawn(request, render_pdf_page(data, request["page"], request["dpi"], budget))
    except InvalidPage:
        return {"error": "invalid_page"}, b""
    except (SourceOverLimit, RenderOverLimit) as over:
        return {"error": "limit_exceeded", "limit": over.limit}, b""
    except MemoryError:
        return {"error": "limit_exceeded", "limit": "memory"}, b""
    except LayoutUnavailable as unavailable:
        cause = unavailable.cause
    except PasswordProtected:
        cause = "password_protected"
    except SourceCorrupt:
        cause = "corrupt"
    except Exception:  # noqa: BLE001 - its message may quote the document, so it goes nowhere
        cause = "renderer_failed"
    if converted:
        cause = "renderer_failed"  # a bad copy says nothing about the teacher's own file
    return {"error": "layout_unavailable", "cause": cause}, b""


def _drawn(request: dict[str, Any], page: DrawnPage) -> tuple[dict[str, Any], bytes]:
    return {"error": None, "page": request["page"], "width": page.width,
            "height": page.height, "page_count": page.page_count,
            "repaired": page.repaired,
            "unchecked_pictures": page.unchecked_pictures,
            "unshown_fields": page.unshown_fields}, page.png
