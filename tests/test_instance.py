import threading

import pytest

from btclone.infrastructure.instance import SingleInstance


@pytest.mark.integration
def test_real_same_user_activation_and_shutdown(workspace):
    first = SingleInstance(workspace)
    second = None
    delivered = threading.Event()
    try:
        assert first.primary
        assert first.name.startswith("btClone-")
        assert first.pipe_name == "\\\\.\\pipe\\" + first.name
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


@pytest.mark.integration
def test_state_root_aliases_cannot_create_a_second_supervisor(workspace):
    from btclone.infrastructure.paths import resolve_state_directory

    root = resolve_state_directory(workspace)
    alias_parent = root / "alias-parent"
    alias_parent.mkdir()
    alias = resolve_state_directory(alias_parent / "..")
    first = SingleInstance(root)
    try:
        second = SingleInstance(alias)
        try:
            assert not second.primary
            assert first.name == second.name
        finally:
            second.close()
    finally:
        first.close()
