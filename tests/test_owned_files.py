"""Held filesystem identities reject unsafe replacement and deletion."""

import os

import pytest

from btclone.domain.models import OperationError
from btclone.infrastructure.owned_files import dispose_leaf, held_directory, held_file
from btclone.infrastructure.paths import prepare_directory


def test_held_handles_reject_replacement_hardlinks_and_nonempty_delete(workspace):
    prepare_directory(workspace)
    directory = workspace / "held-artifacts"
    directory.mkdir()
    target = directory / "artifact.bin"
    target.write_bytes(b"original")
    with held_file(target):
        with pytest.raises(OSError):
            target.write_bytes(b"replacement")
        with pytest.raises(OSError):
            target.rename(directory / "moved")
    alias = directory / "alias"
    os.link(target, alias)
    with pytest.raises(OperationError):
        dispose_leaf(target)
    with pytest.raises(OperationError), held_file(target):
        pass
    with held_directory(directory), pytest.raises(OSError):
        directory.rename(directory.with_name("replaced"))
    with pytest.raises(OperationError):
        dispose_leaf(directory, directory=True)
    assert target.read_bytes() == alias.read_bytes() == b"original"
