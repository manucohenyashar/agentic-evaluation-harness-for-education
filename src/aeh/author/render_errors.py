"""The ways drawing a page can end without one, shared by the worker's stages."""

from __future__ import annotations

from .preview_types import RasterCause, RasterLimitClass


class InvalidPage(Exception):
    """The document has no such page."""


class LayoutUnavailable(Exception):
    """The page cannot be shown as it looks; `cause` says why."""

    def __init__(self, cause: RasterCause) -> None:
        self.cause = cause
        super().__init__(cause)


class RenderOverLimit(Exception):
    """A bound only drawing has was reached; `limit` is its class."""

    def __init__(self, limit: RasterLimitClass) -> None:
        self.limit = limit
        super().__init__(limit)
