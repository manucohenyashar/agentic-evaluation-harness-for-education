"""Starting the render worker, bounding it, and making sure it is gone (NFR-AUTHOR-09).

A page decoder can spend minutes inside one native call, so its time bound cannot be
cooperative: the worker is a separate process, ended with everything it started when its
deadline passes. On Windows it lives in a job object (`windows_job.py`), which also caps its
memory and ends it if this process dies.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .settings import RenditionSettings, SourceLimits

_ON_WINDOWS = sys.platform == "win32"

#: Run by the worker's interpreter in isolated mode. Its import path is this process's own,
#: so it runs this code and not another installed copy.
_BOOTSTRAP = ("import sys, json; sys.path[:] = json.loads(sys.argv[1]); "
              "from aeh.author.render_worker import main; main()")
#: What the worker inherits. No secret of this process is among it.
_INHERITED = ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "PATH", "LD_LIBRARY_PATH",
              "DYLD_LIBRARY_PATH", "LANG")
#: A PDF page starts no process of its own; a document converter may start a few.
_PDF_PROCESSES, _CONVERTER_PROCESSES = 1, 32
_PIPE_PIECE_BYTES = 1024 * 1024
#: What pdfium's allocator exits with when memory runs out.
_OUT_OF_MEMORY_EXIT = 0xE0000008


@dataclass(frozen=True)
class RenderRequest:
    data: bytes
    page: int
    limits: SourceLimits
    settings: RenditionSettings
    is_docx: bool
    seconds: float


@dataclass(frozen=True)
class WorkerReply:
    """The worker's answer as it came: a status and what may be a picture. Neither is
    trusted."""

    status: dict[str, Any]
    image: bytes = b""


_TIMED_OUT = WorkerReply({"error": "limit_exceeded", "limit": "time"})
_OUT_OF_MEMORY = WorkerReply({"error": "limit_exceeded", "limit": "memory"})
_FAILED = WorkerReply({"error": "layout_unavailable", "cause": "renderer_failed"})
_NOT_STARTED = WorkerReply({"error": "layout_unavailable", "cause": "worker_unavailable"})


def run_render_worker(request: RenderRequest) -> WorkerReply:
    """One request in one worker. When this returns, the worker and its scratch are gone."""
    if not request.is_docx:
        return _run(request, None)
    try:
        scratch = Path(tempfile.mkdtemp(prefix="aeh-rendition-"))
    except OSError:
        return _NOT_STARTED
    try:
        return _run(request, scratch)
    finally:
        _remove(scratch)


def _run(request: RenderRequest, scratch: Path | None) -> WorkerReply:
    try:
        worker = _Worker(request)
    except OSError:
        return _NOT_STARTED
    try:
        with _Deadline(request.settings.start_seconds, worker.end) as starting:
            ready = worker.read(1)
        if not ready or starting.passed:
            return _NOT_STARTED
        with _Deadline(request.seconds, worker.end) as drawing:
            worker.send(_header(request, scratch))
            worker.send(request.data)
            # A picture of the largest size allowed, uncompressed, with room for its header.
            most = request.limits.max_raster_pixels * 4 + 1024 * 1024
            answer = worker.read(most + 1)
            exit_code = worker.wait() if len(answer) <= most else None
    finally:
        worker.close()
    if drawing.passed:
        return _TIMED_OUT
    if worker.hit_memory_limit:
        # pdfium leaves out what it had no memory for and reports success.
        return _OUT_OF_MEMORY
    if exit_code == 0:
        return _parsed(answer)
    return _OUT_OF_MEMORY if exit_code == _OUT_OF_MEMORY_EXIT else _FAILED


def _header(request: RenderRequest, scratch: Path | None) -> bytes:
    return json.dumps({
        "size": len(request.data), "page": request.page, "dpi": request.settings.dpi,
        "limits": asdict(request.limits), "scratch": str(scratch) if scratch else None,
        "docx_renderer": list(request.settings.docx_renderer),
    }).encode("ascii") + b"\n"


def _parsed(answer: bytes) -> WorkerReply:
    line, _, image = answer.partition(b"\n")
    try:
        status = json.loads(line)
    except (ValueError, RecursionError):
        return _FAILED
    return WorkerReply(status, image) if isinstance(status, dict) else _FAILED


class _Deadline:
    """Calls `end` if the block is still running after `seconds`. Once the block is left,
    `end` has either run completely or never will."""

    def __init__(self, seconds: float, end: Callable[[], None]) -> None:
        self.passed = False
        self._end = end
        self._left = False
        self._lock = threading.Lock()
        self._timer = threading.Timer(min(seconds, threading.TIMEOUT_MAX), self._expire)
        self._timer.daemon = True

    def _expire(self) -> None:
        with self._lock:
            if not self._left:
                self.passed = True
                self._end()

    def __enter__(self) -> "_Deadline":
        self._timer.start()
        return self

    def __exit__(self, *_: object) -> None:
        with self._lock:
            self._left = True
        self._timer.cancel()


class _Worker:
    """The worker process and everything it starts. It is contained before it is given
    anything to do: until then it waits for its request."""

    def __init__(self, request: RenderRequest) -> None:
        self._job = None
        self.hit_memory_limit = False
        if _ON_WINDOWS:
            from .windows_job import WindowsJob
            self._job = WindowsJob(
                request.limits.max_memory_bytes,
                _CONVERTER_PROCESSES if request.is_docx else _PDF_PROCESSES)
        try:
            self._process = _start(request)
        except BaseException:
            if self._job:
                self._job.close()
            raise
        try:
            if self._job:
                self._job.add(self._process)
        except BaseException:
            self.close()
            raise

    def send(self, data: bytes) -> None:
        view = memoryview(data)
        try:
            while view:
                view = view[self._process.stdin.write(view[:_PIPE_PIECE_BYTES]):]
        except OSError:
            pass  # it ended early; its exit says how

    def read(self, most: int) -> bytes:
        """`most` bytes, or fewer when the worker wrote fewer before it ended."""
        pieces = []
        while most > 0 and (
                piece := self._process.stdout.read(min(most, _PIPE_PIECE_BYTES))):
            pieces.append(piece)
            most -= len(piece)
        return b"".join(pieces)

    def wait(self) -> int:
        return self._process.wait()

    def end(self) -> None:
        """End every process of the worker, whatever state it is in."""
        if self._job:
            self._job.terminate()
        elif not _ON_WINDOWS:
            try:
                os.killpg(self._process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        self._process.kill()

    def close(self) -> None:
        self.end()
        self._process.wait()
        if self._job:
            self.hit_memory_limit = self._job.hit_memory_limit()
            self._job.close()
        for pipe in (self._process.stdin, self._process.stdout):
            try:
                pipe.close()
            except OSError:
                pass


def _start(request: RenderRequest) -> subprocess.Popen:
    # A virtual environment's python.exe on Windows only starts the real one, as a second
    # process outside the job. The import path is handed over, so the real one will do.
    program = getattr(sys, "_base_executable", None) if _ON_WINDOWS else None
    import_path = [str(Path(__file__).resolve().parents[2]),
                   *(entry for entry in sys.path if os.path.isabs(entry))]
    return subprocess.Popen(
        [program or sys.executable, "-I", "-S", "-B", "-c", _BOOTSTRAP,
         json.dumps(import_path)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        env={name: os.environ[name] for name in _INHERITED if name in os.environ},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        start_new_session=not _ON_WINDOWS,
        preexec_fn=None if _ON_WINDOWS else _posix_bounds(request))


def _posix_bounds(request: RenderRequest) -> Callable[[], None]:
    """Run in the child before it starts: its memory bound, and an alarm that ends it should
    this process die first."""
    import resource
    memory = request.limits.max_memory_bytes
    seconds = int(min(request.settings.start_seconds + request.seconds, 86_400)) + 1

    def bound() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        signal.alarm(seconds)

    return bound


def _remove(scratch: Path) -> None:
    """Remove the scratch folder. Windows lets go of a file a moment after its process ends."""
    for _ in range(100):
        shutil.rmtree(scratch, ignore_errors=True)
        if not scratch.exists():
            return
        time.sleep(0.05)
