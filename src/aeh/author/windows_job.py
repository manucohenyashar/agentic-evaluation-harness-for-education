"""A Windows job object around the render worker."""

from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes

_ACTIVE_PROCESS = 0x8
_JOB_MEMORY = 0x200
_NO_CRASH_DIALOG = 0x400
_KILL_ON_CLOSE = 0x2000
_EXTENDED_LIMITS = 9
_COMPLETION_PORT = 7
#: A process of the job asked for memory past the limit and was refused.
_MEMORY_LIMIT_MESSAGES = (9, 10)


class _BasicLimits(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
                ("max_working_set", ctypes.c_size_t), ("active_processes", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD)]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [("basic", _BasicLimits), ("io_counters", ctypes.c_uint64 * 6),
                ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t)]


class _Port(ctypes.Structure):
    _fields_ = [("key", ctypes.c_void_p), ("port", wintypes.HANDLE)]


class WindowsJob:
    """The processes put into it share a memory cap and an upper count, and none of them
    outlives this process. Raises `OSError` when the system refuses."""

    def __init__(self, memory_bytes: int, processes: int) -> None:
        self._api = ctypes.WinDLL("kernel32", use_last_error=True)
        self._api.CreateJobObjectW.restype = wintypes.HANDLE
        self._api.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._api.SetInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        self._api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self._api.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self._api.CloseHandle.argtypes = [wintypes.HANDLE]
        self._api.CreateIoCompletionPort.restype = wintypes.HANDLE
        self._api.CreateIoCompletionPort.argtypes = [
            wintypes.HANDLE, wintypes.HANDLE, ctypes.c_size_t, wintypes.DWORD]
        self._api.GetQueuedCompletionStatus.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(ctypes.c_size_t),
            ctypes.POINTER(ctypes.c_void_p), wintypes.DWORD]
        self._port = None
        self._handle = self._api.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimits()
        limits.basic.flags = _ACTIVE_PROCESS | _JOB_MEMORY | _NO_CRASH_DIALOG | _KILL_ON_CLOSE
        limits.basic.active_processes = processes
        limits.job_memory = min(memory_bytes, ctypes.c_size_t(-1).value)
        self._port = self._api.CreateIoCompletionPort(
            wintypes.HANDLE(-1).value, None, 0, 1)
        port = _Port(None, self._port)
        if not (self._port and self._set(_EXTENDED_LIMITS, limits)
                and self._set(_COMPLETION_PORT, port)):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def _set(self, kind: int, value: ctypes.Structure) -> bool:
        return bool(self._api.SetInformationJobObject(
            self._handle, kind, ctypes.byref(value), ctypes.sizeof(value)))

    def add(self, process: subprocess.Popen) -> None:
        # Popen has no public accessor for its process handle.
        if not self._api.AssignProcessToJobObject(
                self._handle, int(process._handle)):  # noqa: SLF001
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self) -> None:
        self._api.TerminateJobObject(self._handle, 1)

    def hit_memory_limit(self) -> bool:
        """Whether the cap ever refused memory, up to now. Reads the job's messages away."""
        message, key, detail = wintypes.DWORD(), ctypes.c_size_t(), ctypes.c_void_p()
        hit = False
        while self._api.GetQueuedCompletionStatus(
                self._port, ctypes.byref(message), ctypes.byref(key), ctypes.byref(detail), 0):
            hit = hit or message.value in _MEMORY_LIMIT_MESSAGES
        return hit

    def close(self) -> None:
        self._api.CloseHandle(self._handle)
        if self._port:
            self._api.CloseHandle(self._port)
