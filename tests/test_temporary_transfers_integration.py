"""Temporary transfer operation restrictions with real configurations."""

from dataclasses import replace
from uuid import uuid4

import pytest
from test_bisync_integration import configured

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_temporary_bisync_is_rejected_before_preview(
    configs, monkeypatch, source, mode
):
    service, saved, first, second, _ = configured(configs, monkeypatch, source, mode)
    draft = replace(saved, profile_id=str(uuid4()))
    left, right = first / "one.txt", second / "two.txt"
    left.write_bytes(b"from Path1")
    right.write_bytes(b"from Path2")

    for resync in ("", "path1"):
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            service.preview(draft, temporary=True, bisync_resync=resync)
    assert not service.active() and service.review is None and not service.history()
    assert service.profiles() == (saved,)
    assert not (second / left.name).exists() and not (first / right.name).exists()
