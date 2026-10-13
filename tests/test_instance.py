import threading

import pytest

from rclone_manager.infrastructure.instance import SingleInstance


@pytest.mark.integration
def test_real_same_user_activation_and_shutdown(workspace):
    first = SingleInstance(workspace)
    second = None
    delivered = threading.Event()
    try:
        assert first.primary
        first.listen(delivered.set)
        second = SingleInstance(workspace)
        assert not second.primary
        assert second.activate()
        assert delivered.wait(1)
        assert not first.failed.is_set()
    finally:
        if second:
            second.close()
        first.close()
    assert not first.thread.is_alive()
    third = SingleInstance(workspace)
    try:
        assert third.primary
    finally:
        third.close()
