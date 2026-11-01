import threading

import pytest
import win32pipe

from btclone.infrastructure.activation_pipe import exchange
from btclone.infrastructure.instance import SingleInstance


@pytest.mark.integration
@pytest.mark.parametrize("message", [b"WRONG", b"X" * 40])
def test_malformed_activation_never_dispatches_and_listener_recovers(
    workspace, message
):
    first = SingleInstance(workspace)
    delivered = threading.Event()
    try:
        first.listen(delivered.set)
        win32pipe.WaitNamedPipe(first.pipe_name, 1000)
        assert exchange(first.pipe_name, message, threading.Event()) is None
        assert not delivered.is_set()
        assert first.activate()
        assert delivered.wait(1)
        assert not first.failed.is_set()
    finally:
        first.close()
