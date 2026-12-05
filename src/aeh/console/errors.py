"""The errors the console raises, and telling a schema fault from a busy database."""

from __future__ import annotations


#: What SQLite says when a query names something the store does not have. Matched on the
#: message because SQLite raises one exception type for "no such table" and for "database is
#: locked", and `FR-CONSOLE-37` treats those oppositely.
_SCHEMA_FAULTS: tuple[str, ...] = ("no such table", "no such column", "has no column named")


def _is_schema_fault(error: BaseException) -> bool:
    """Whether this `OperationalError` was caused by the query (the schema) rather than by the
    database being unavailable."""
    text = str(error).lower()
    return any(marker in text for marker in _SCHEMA_FAULTS)


class ConsoleReadError(RuntimeError):
    """A screen's query failed because of the schema, so the screen cannot be shown
    (FR-CONSOLE-37).

    The distinction this type exists to make: a ledger that is missing, locked or corrupt is
    one ledger's bad luck and the page renders without it, counted. A table or column that is
    not there is the page asking the store for something the store has never had — and the old
    `except Exception: continue` turned that into an empty row list, which every caller
    downstream rendered as **zero**. A teacher reading "0 flagged" cannot tell it from "the
    query is wrong", and the second one is the case that shipped.

    Carries the query and the tier, because "the console could not read" is not actionable and
    "`SELECT ... FROM review_queue` against cohort `c-2026` names no such column" is."""

    def __init__(self, query: str, tier: str, cause: BaseException | None = None) -> None:
        self.query = str(query)
        self.tier = str(tier)
        super().__init__(
            f"this view could not be read: {self.query!r} against {self.tier} "
            f"failed on the schema ({cause})"
        )


class ConsoleBindRefused(Exception):
    """The console refused to start: the deployment profile forbids it, or the address is not
    loopback (FR-CONSOLE-05).

    This is enforced in code, not just documented, because the console has no accounts and holds
    student records; binding only to loopback is what makes that acceptable (R68, §3.19)."""


# --- the run-command surface's refusals (§4.8.7, FR-CONSOLE-102, #1001) ---------------------
#
# Each carries the HTTP status the design's matrix pins, so the transport answers 400/404/409/503
# from the refusal itself rather than guessing from a message. Raised by `perform` and mapped in
# `api_handler._api_control`; a refusal is never a 200 with a success payload.


class RunCommandInvalid(ValueError):
    """The command is malformed: a missing run, cohort, command id or revision (400)."""


class RunCommandNotFound(LookupError):
    """No run of that id exists in the named cohort, or it is out of this console's scope (404)."""


class RunCommandConflict(Exception):
    """The revision is stale or the transition is illegal, or Delete is protected (409)."""


class RunCommandUnavailable(RuntimeError):
    """The lifecycle authority cannot answer right now (503). Nothing was written."""


class _RefreshRequired(Exception):
    """Raised inside a real-store action when the owning module refused because the teacher's
    screen is out of date (M-REVIEW's `StaleReviewItemError`, CT-REVIEW-15). `perform` turns it
    into `refused=True, refresh_required=True`, so the refusal is reported with a request to
    refresh, never dropped silently (FR-CONSOLE-02)."""


class ProvenanceRefused(Exception):
    """The export gate refused because the package contains real student text (FR-CONSOLE-23, R71).
    It is raised rather than returned, because a quietly failed export looks like a successful one
    to the teacher."""
