"""Remote publication requires a bound configuration in its commit readback."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from btclone.application.remotes import RemoteService
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    Observation,
    PendingConfig,
)
from btclone.domain.models import Issue, OperationError


@pytest.mark.parametrize("has_binding", [False, True])
def test_publication_checks_committed_binding(tmp_path, has_binding):
    path = str(tmp_path / "source.conf")
    observation = Observation(
        path, path, "a" * 64, "fixture", ConfigProtectionMode.PLAINTEXT, True, True
    )
    binding = ConfigBinding(
        str(uuid4()), ConfigSourceMode.EXPLICIT_PATH, path, str(tmp_path), observation
    )
    pending = PendingConfig(
        str(uuid4()),
        binding,
        binding,
        str(tmp_path / "candidate.conf"),
        "a" * 64,
        "validated",
    )
    view = ConfigView(
        binding if has_binding else None, ConfigState.READY, remote_rows=()
    )
    # Isolate the publication-result contract from the real executable/write
    # adapters; source/protection CRUD integration tests cover those boundaries.
    service = SimpleNamespace(
        service=SimpleNamespace(
            guards=SimpleNamespace(require_remote_write=lambda config, affected: None),
            verified_active=lambda: binding,
        ),
        transactions=SimpleNamespace(
            backup_revision=lambda selected: None,
            commit=SimpleNamespace(commit=lambda *args, **kwargs: view),
        ),
    )
    publish = RemoteService.publish.__wrapped__
    if has_binding:
        result = publish(service, pending, binding, {}, (), affected=())
        assert result.config_view is view
        assert result.remotes == ()
    else:
        with pytest.raises(OperationError) as failure:
            publish(service, pending, binding, {}, (), affected=())
        assert failure.value.issue == Issue.CONFIG_RECOVERY
