"""Suspended creation and job ownership bound rclone's password-helper children."""

import ctypes as c
from ctypes import wintypes as w

from rclone_manager.domain.models import Issue, OperationError


class ThreadEntry(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("usage", w.DWORD),
        ("thread", w.DWORD),
        ("process", w.DWORD),
        ("base_priority", w.LONG),
        ("delta_priority", w.LONG),
        ("flags", w.DWORD),
    ]


class BasicLimits(c.Structure):
    _fields_ = [
        ("process_time", c.c_int64),
        ("job_time", c.c_int64),
        ("flags", w.DWORD),
        ("minimum", c.c_size_t),
        ("maximum", c.c_size_t),
        ("processes", w.DWORD),
        ("affinity", c.c_size_t),
        ("priority", w.DWORD),
        ("scheduling", w.DWORD),
    ]


class IoCounters(c.Structure):
    _fields_ = [
        ("read_ops", c.c_uint64),
        ("write_ops", c.c_uint64),
        ("other_ops", c.c_uint64),
        ("read_bytes", c.c_uint64),
        ("write_bytes", c.c_uint64),
        ("other_bytes", c.c_uint64),
    ]


class ExtendedLimits(c.Structure):
    _fields_ = [
        ("basic", BasicLimits),
        ("io", IoCounters),
        ("process_memory", c.c_size_t),
        ("job_memory", c.c_size_t),
        ("peak_process", c.c_size_t),
        ("peak_job", c.c_size_t),
    ]


class ProcessTree:
    """Assign before resuming the sole initial thread; descendants cannot escape.

    Call only for a child just created with CREATE_SUSPENDED. Job close kills
    exactly its owned process tree, including a stuck no-GUI password helper.
    No breakaway permission, name-based enumeration or user-process termination.
    """

    def __init__(self, pid: int) -> None:
        self.kernel = c.WinDLL("kernel32", use_last_error=True)
        self.job = None
        create = self.kernel.CreateJobObjectW
        create.argtypes, create.restype = [c.c_void_p, w.LPCWSTR], w.HANDLE
        configure = self.kernel.SetInformationJobObject
        configure.argtypes, configure.restype = (
            [w.HANDLE, c.c_int, c.c_void_p, w.DWORD],
            w.BOOL,
        )
        open_process = self.kernel.OpenProcess
        open_process.argtypes, open_process.restype = (
            [w.DWORD, w.BOOL, w.DWORD],
            w.HANDLE,
        )
        assign = self.kernel.AssignProcessToJobObject
        assign.argtypes, assign.restype = [w.HANDLE, w.HANDLE], w.BOOL
        self.close_handle = self.kernel.CloseHandle
        self.close_handle.argtypes, self.close_handle.restype = [w.HANDLE], w.BOOL
        try:
            self.job = create(None, None)
            limits = ExtendedLimits()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE.
            if not self.job or not configure(
                self.job, 9, c.byref(limits), c.sizeof(limits)
            ):
                raise OperationError(Issue.CHECK_FAILED)
            process = open_process(0x0101, False, pid)  # SET_QUOTA | TERMINATE.
            if not process:
                raise OperationError(Issue.CHECK_FAILED)
            try:
                if not assign(self.job, process):
                    raise OperationError(Issue.CHECK_FAILED)
            finally:
                self.close_handle(process)
            self._resume(pid)
        except Exception:
            self.close()
            raise

    def _resume(self, pid: int) -> None:
        snapshot_api = self.kernel.CreateToolhelp32Snapshot
        snapshot_api.argtypes, snapshot_api.restype = [w.DWORD, w.DWORD], w.HANDLE
        first = self.kernel.Thread32First
        next_entry = self.kernel.Thread32Next
        for function in (first, next_entry):
            function.argtypes, function.restype = (
                [w.HANDLE, c.POINTER(ThreadEntry)],
                w.BOOL,
            )
        open_thread = self.kernel.OpenThread
        open_thread.argtypes, open_thread.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
        resume = self.kernel.ResumeThread
        resume.argtypes, resume.restype = [w.HANDLE], w.DWORD
        snapshot = snapshot_api(4, 0)  # TH32CS_SNAPTHREAD.
        if not snapshot or snapshot == c.c_void_p(-1).value:
            raise OperationError(Issue.CHECK_FAILED)
        try:
            entry = ThreadEntry()
            entry.size = c.sizeof(entry)
            present = first(snapshot, c.byref(entry))
            for _ in range(65536):
                if not present:
                    break
                if entry.process == pid:
                    thread = open_thread(2, False, entry.thread)
                    if not thread:
                        raise OperationError(Issue.CHECK_FAILED)
                    try:
                        if resume(thread) != 1:
                            raise OperationError(Issue.CHECK_FAILED)
                        return
                    finally:
                        self.close_handle(thread)
                present = next_entry(snapshot, c.byref(entry))
            raise OperationError(Issue.CHECK_FAILED)
        finally:
            self.close_handle(snapshot)

    def close(self) -> None:
        if self.job:
            self.close_handle(self.job)
            self.job = None
