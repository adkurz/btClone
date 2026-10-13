"""Win32 ownership failures must close only handles acquired by this scope."""

import ctypes as c

import pytest
from native_faults import library

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure import process_tree as jobs


@pytest.mark.parametrize(
    "fault",
    [
        "create",
        "configure",
        "open_process",
        "assign",
        "snapshot",
        "no_thread",
        "open_thread",
        "resume",
    ],
)
def test_job_failure_never_resumes_unowned_child_and_closes_handles(monkeypatch, fault):
    closed, resumed = [], []

    def first(snapshot, pointer):
        if fault == "no_thread":
            return False
        c.cast(pointer, c.POINTER(jobs.ThreadEntry)).contents.process = 123
        c.cast(pointer, c.POINTER(jobs.ThreadEntry)).contents.thread = 456
        return True

    kernel = library(
        CreateJobObjectW=lambda *args: 0 if fault == "create" else 11,
        SetInformationJobObject=lambda *args: fault != "configure",
        OpenProcess=lambda *args: 0 if fault == "open_process" else 12,
        AssignProcessToJobObject=lambda *args: fault != "assign",
        CloseHandle=lambda handle: closed.append(handle) or True,
        CreateToolhelp32Snapshot=lambda *args: (
            c.c_void_p(-1).value if fault == "snapshot" else 13
        ),
        Thread32First=first,
        Thread32Next=lambda *args: False,
        OpenThread=lambda *args: 0 if fault == "open_thread" else 14,
        ResumeThread=lambda handle: resumed.append(handle) or 0,
    )
    monkeypatch.setattr(jobs.c, "WinDLL", lambda *args, **kwargs: kernel)
    with pytest.raises(OperationError) as failure:
        jobs.ProcessTree(123)
    assert failure.value.issue == Issue.CHECK_FAILED
    assert resumed == ([14] if fault == "resume" else [])
    assert (11 in closed) == (fault != "create")
    if fault in {"assign", "snapshot", "no_thread", "open_thread", "resume"}:
        assert 12 in closed
    if fault in {"no_thread", "open_thread", "resume"}:
        assert 13 in closed
    if fault == "resume":
        assert 14 in closed
    assert len(closed) == len(set(closed))


def test_failed_snapshot_enumeration_and_foreign_threads_are_not_resumed(monkeypatch):
    closed, next_calls = [], []

    def first(snapshot, pointer):
        c.cast(pointer, c.POINTER(jobs.ThreadEntry)).contents.process = 999
        return True

    kernel = library(
        CreateToolhelp32Snapshot=lambda *args: 13,
        Thread32First=first,
        Thread32Next=lambda *args: next_calls.append(True) or False,
        OpenThread=lambda *args: pytest.fail("Foreign thread must not be opened"),
        ResumeThread=lambda *args: pytest.fail("Foreign thread must not be resumed"),
    )
    tree = object.__new__(jobs.ProcessTree)
    tree.kernel, tree.close_handle = kernel, lambda handle: closed.append(handle)
    with pytest.raises(OperationError):
        tree._resume(123)
    assert closed == [13] and next_calls == [True]
