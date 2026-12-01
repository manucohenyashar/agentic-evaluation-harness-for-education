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
        self._handle = self._api.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimits()
        limits.basic.flags = _ACTIVE_PROCESS | _JOB_MEMORY | _NO_CRASH_DIALOG | _KILL_ON_CLOSE
        limits.basic.active_processes = processes
        limits.job_memory = min(memory_bytes, ctypes.c_size_t(-1).value)
        if not self._api.SetInformationJobObject(
                self._handle, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def add(self, process: subprocess.Popen) -> None:
        # Popen has no public accessor for its process handle.
        if not self._api.AssignProcessToJobObject(
                self._handle, int(process._handle)):  # noqa: SLF001
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self) -> None:
        self._api.TerminateJobObject(self._handle, 1)

    def close(self) -> None:
        self._api.CloseHandle(self._handle)
