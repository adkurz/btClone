import threading

import pytest
import pywintypes
import win32pipe

from rclone_manager.infrastructure.instance import SingleInstance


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
        with pytest.raises(pywintypes.error):
            win32pipe.CallNamedPipe(first.pipe_name, message, 16, 500)
        assert not delivered.is_set()
        assert first.activate()
        assert delivered.wait(1)
        assert not first.failed.is_set()
    finally:
        first.close()
