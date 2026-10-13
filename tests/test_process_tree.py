"""A real descendant cannot outlive the owned rclone-style process scope."""

import sys
import threading
from pathlib import Path

import pytest
import pywintypes
import win32api
import win32event

from rclone_manager.infrastructure.process import run_probe


@pytest.mark.integration
def test_owned_job_closes_inherited_pipe_and_terminates_descendant():
    script = "import subprocess,sys; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(20)']); print(p.pid,flush=True)"
    output = run_probe(
        Path(sys.executable), ("-c", script), threading.Event(), timeout=3
    )
    pid = int(output)
    try:
        handle = win32api.OpenProcess(0x00100000, False, pid)
    except pywintypes.error as exc:
        assert exc.winerror == 87  # Gone rather than still running.
    else:
        try:
            assert (
                win32event.WaitForSingleObject(handle, 2000) == win32event.WAIT_OBJECT_0
            )
        finally:
            handle.Close()
