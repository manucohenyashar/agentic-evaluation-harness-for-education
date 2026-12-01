"""The bounds one inspection works under, and the ways it can stop early."""

from __future__ import annotations

import time
import zlib

from .preview_types import SourceLimitClass
from .settings import SourceLimits

#: How much is decompressed or parsed between two checks of the bounds.
CHUNK_BYTES = 64 * 1024


class SourceCorrupt(Exception):
    """The bytes are not a sound file of the type they claim to be."""


class PasswordProtected(Exception):
    """The file opens only with a password."""


class SourceOverLimit(Exception):
    """A configured bound was reached; `limit` is its class."""

    def __init__(self, limit: SourceLimitClass) -> None:
        self.limit = limit
        super().__init__(limit)


class Budget:
    """What one inspection has spent against its limits. Every `spend_*` raises
    `SourceOverLimit` as soon as the limit is passed, so nothing is held past it."""

    def __init__(self, limits: SourceLimits) -> None:
        self.limits = limits
        self.decompressed_bytes = 0
        self.elements = 0
        self._deadline = time.monotonic() + limits.max_seconds

    def check_time(self) -> None:
        if time.monotonic() >= self._deadline:
            raise SourceOverLimit("time")

    def spend_bytes(self, count: int) -> None:
        self.decompressed_bytes += count
        if self.decompressed_bytes > self.limits.max_decompressed_bytes:
            raise SourceOverLimit("decompressed_bytes")
        self.check_time()

    def spend_elements(self, count: int = 1) -> None:
        before = self.elements
        self.elements += count
        if self.elements > self.limits.max_elements:
            raise SourceOverLimit("elements")
        # The clock is read every 1024 elements: often enough to bound the work.
        if before >> 10 != self.elements >> 10:
            self.check_time()

    def check_pages(self, count: int) -> None:
        if count > self.limits.max_pages:
            raise SourceOverLimit("pages")

    def spend_text(self, text: str) -> str:
        """Spend text the preview built itself (a table repeats its cells'), and return it."""
        self.spend_bytes(len(text))
        return text

    def spend_deflated(self, data: bytes) -> bool:
        """Spend what `data` inflates to, one chunk at a time, keeping none of it. Returns
        whether the data was whole; only its checksum may be missing, as readers accept."""
        if not data:
            return True
        member = zlib.decompressobj()
        try:
            for start in range(0, len(data), CHUNK_BYTES):
                pending = data[start:start + CHUNK_BYTES]
                while pending and not member.eof:
                    self.spend_bytes(len(member.decompress(pending, CHUNK_BYTES)))
                    pending = member.unconsumed_tail
                if member.eof:
                    return True
        except zlib.error:
            pass
        return self._all_blocks_present(data)

    def _all_blocks_present(self, data: bytes) -> bool:
        """Whether a deflate stream reaches its final block, leaving the checksum aside."""
        if len(data) < 2 or data[0] & 0x0F != 8 or int.from_bytes(data[:2], "big") % 31:
            return False
        member = zlib.decompressobj(-zlib.MAX_WBITS)
        try:
            for start in range(2, len(data), CHUNK_BYTES):
                pending = data[start:start + CHUNK_BYTES]
                while pending and not member.eof:
                    self.check_time()
                    member.decompress(pending, CHUNK_BYTES)
                    pending = member.unconsumed_tail
                if member.eof:
                    # A checksum that is there and wrong is damage.
                    unread = max(0, len(data) - start - CHUNK_BYTES)
                    return unread + len(member.unused_data) < 4
        except zlib.error:
            pass
        return False
