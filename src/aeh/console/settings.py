"""The console's bind address, port and time budgets, and the knobs read at call time."""

from __future__ import annotations

import os

from aeh.review import REVIEW_BLIND_RESERVE_MINUTES


# --- the declared knobs (design §3.19, Configuration line) -------------------------------------------
#
# Production values are the defaults; `CONSOLE_PORT` has no declared default and stays None
# (the suite asserts only that the knob exists — asserting a value would assert a guess).

CONSOLE_BIND = "127.0.0.1"


CONSOLE_PORT: int | None = None


CONSOLE_POLL_INTERVAL_MS = 3000


#: The bind an adversarial operator reaches for; the refusal must not be defeatable by it.
ROUTABLE_BIND = "0.0.0.0"


#: The upload walk's chunk size, env-gated (seam 3): a slower box shrinks it without a code
#: change, and the 1-second handler budget holds either way because the walk never touches the
#: declared size as a whole.
_UPLOAD_CHUNK_DEFAULT = 4 * 1024 * 1024


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as error:
        raise ValueError(f"environment knob {name}={raw!r} is not an integer.") from error


def upload_chunk_bytes() -> int:
    """The upload chunk size for this call (the setting is read each time)."""
    return max(1, _env_int("HARNESS_CONSOLE_UPLOAD_CHUNK_BYTES", _UPLOAD_CHUNK_DEFAULT))


#: The blind reservation the queue makes when the store carries no `review_budget` row:
#: `M-REVIEW`'s declared default (`CT-REVIEW-02`), not a number this module recomputes.
#: Env-gated (seam 3) and read at call time, like every knob here.
def blind_reserve_minutes() -> int:
    """The default time reserved for blind review (the setting is read each time)."""
    return max(0, _env_int("HARNESS_CONSOLE_BLIND_RESERVE_MINUTES", REVIEW_BLIND_RESERVE_MINUTES))


#: The headless driver's deterministic batch size: how many synthetic submissions
#: `finalize_batch` settles when no store is attached. A knob, so a slower box can
#: shrink it and a load test can grow it without a code change.
def headless_batch_size() -> int:
    """How many submissions the headless driver finalizes per batch."""
    return max(1, _env_int("HARNESS_CONSOLE_HEADLESS_BATCH", 12))


#: The logs read's page size (FR-CONSOLE-51, #755): how many store-held stage records one
#: answer carries before it says more remain. Env-gated (seam 3) and read at call time,
#: like every knob here — a slower box shrinks it without a code change.
def approval_mvvp_wait_seconds() -> int:
    """How long `approve draft package` waits for the published test's MVVP (FR-STATS-36, #889)
    before answering, so the approval's writes have landed when the teacher (or the next read)
    sees it published. The MVVP as scheduled reads stored labels and makes no model call, so the
    production wait is short in practice; the knob (seam 3) lets a slower box wait longer, and 0
    answers at once and leaves the measurement running."""
    return max(0, _env_int("HARNESS_CONSOLE_APPROVAL_MVVP_WAIT_S", 60))


def logs_page_size() -> int:
    """How many log records one logs-read answer carries (the setting is read each time)."""
    return max(1, _env_int("HARNESS_CONSOLE_LOG_PAGE", 200))


#: The AI-call read's page size (FR-CONSOLE-78): 50 journal records per page. Env-gated
#: (seam 3) and read at call time, like every knob here.
def ai_calls_page_size() -> int:
    """How many AI-call records one page of the read carries (the setting is read each time)."""
    return max(1, _env_int("HARNESS_CONSOLE_AI_CALLS_PAGE", 50))


#: The readable package export's page depth (FR-CONSOLE-59, #762): how many text lines one
#: page of the deterministic PDF carries before a continuation page starts. Env-gated
#: (seam 3) and read at call time, like every knob here; the production default is the
#: emitter's own constant (`aeh.grade.pdf.PDF_PAGE_LINES`), not a number this module
#: recomputes — imported lazily inside the function, so the settings module stays
#: import-light.
def pdf_page_lines() -> int:
    """How many text lines one readable-export PDF page carries (the setting is read each time)."""
    from aeh.grade.pdf import PDF_PAGE_LINES

    return max(1, _env_int("HARNESS_CONSOLE_PDF_PAGE_LINES", PDF_PAGE_LINES))


#: The teacher-document size ceiling (CT-CONSOLE-36): `HARNESS_AUTHOR_DOC_MAX_BYTES`,
#: default 10 MB. Values at or below zero, or above 100 MB, are refused with a message
#: naming the knob, the value and the domain — the declared knob discipline (seam 3) —
#: and the bound is enforced before a document is read, not after.
_AUTHOR_DOC_MIN_BYTES = 1


_AUTHOR_DOC_CEILING_BYTES = 100 * 1024 * 1024


def author_doc_max_bytes() -> int:
    """The largest teacher document intake will read (the setting is read each time)."""
    value = _env_int("HARNESS_AUTHOR_DOC_MAX_BYTES", 10 * 1024 * 1024)
    if value < _AUTHOR_DOC_MIN_BYTES or value > _AUTHOR_DOC_CEILING_BYTES:
        raise ValueError(
            f"environment knob HARNESS_AUTHOR_DOC_MAX_BYTES={value} is outside its domain "
            f"(a whole number of bytes from {_AUTHOR_DOC_MIN_BYTES} to "
            f"{_AUTHOR_DOC_CEILING_BYTES}); the teacher-document size ceiling stays "
            f"unconfigured."
        )
    return value


#: The roster-file text ceiling (FR-CONSOLE-63, #761): `HARNESS_ROSTER_IMPORT_MAX_BYTES`,
#: default 2 MB — a roster of thousands of students is a few hundred kilobytes of text, so
#: a 2 MB ceiling is a mistake-sized file, not a class-sized one. Same declared-knob
#: discipline as the document ceiling above: domain-checked, read at call time, and
#: enforced on both sides of the import — the preview read refuses before it parses, and
#: the `import roster file` commit refuses again before it writes, in bytes not characters.
_ROSTER_MIN_BYTES = 1


_ROSTER_CEILING_BYTES = 100 * 1024 * 1024


def roster_import_max_bytes() -> int:
    """The largest roster file's text the preview read will parse (the setting is read each
    time)."""
    value = _env_int("HARNESS_ROSTER_IMPORT_MAX_BYTES", 2 * 1024 * 1024)
    if value < _ROSTER_MIN_BYTES or value > _ROSTER_CEILING_BYTES:
        raise ValueError(
            f"environment knob HARNESS_ROSTER_IMPORT_MAX_BYTES={value} is outside its "
            f"domain (a whole number of bytes from {_ROSTER_MIN_BYTES} to "
            f"{_ROSTER_CEILING_BYTES}); the roster-file size ceiling stays unconfigured."
        )
    return value


#: Budgets the console declares (§6.11.19): the handler budget for uploads, the two page
#: budgets for the screens the rollup story owns, the load they are sized for, and the
#: memory bound an upload must stay under (a ratio, not an absolute, with a floor so a
#: shrunk probe cannot blow the ratio on incidental allocations).
HANDLER_BUDGET_SECONDS = 1.0


REVIEW_QUEUE_BUDGET_SECONDS = 2.0


ROLLUP_BUDGET_SECONDS = 3.0


REFERENCE_COHORT_SIZE = 350


UPLOAD_RSS_RATIO_CEILING = 0.25


MEMORY_FLOOR_BYTES = 8 * 1024 * 1024


# --- the four observability metrics (design §3.19, Observability line) --------------------------------

RENDER_TIME_METRIC = "page_render_time"


CONTROL_ACTION_METRIC = "control_actions_by_type"


SKIP_RATE_METRIC = "skip_rate_per_setup_step"


REVIEW_BUDGET_METRIC = "review_budget_requested_vs_used"


OBSERVABILITY_METRICS = frozenset(
    {RENDER_TIME_METRIC, CONTROL_ACTION_METRIC, SKIP_RATE_METRIC, REVIEW_BUDGET_METRIC}
)


#: FR-CONSOLE-106/109 (#1054): the page size of the answer-level reads (`/ai-decisions`,
#: `/results/questions`). Env-gated (seam 3) and read at call time; 100 in production.
UI_PAGE_SIZE_DEFAULT = 100


def ui_page_size() -> int:
    """How many rows one page of an answer-level read carries (the setting is read each time)."""
    return max(1, _env_int("HARNESS_UI_PAGE_SIZE", UI_PAGE_SIZE_DEFAULT))
