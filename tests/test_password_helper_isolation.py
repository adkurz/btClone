"""Untrusted configuration directories cannot supply password-helper Python code."""

import os
import shlex
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    CredentialReference,
)
from btclone.infrastructure import config_environment
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.paths import prepare_directory


def test_frozen_helper_keeps_application_dispatch(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    executable = str(tmp_path / "installed application ü" / "btClone.exe")
    monkeypatch.setattr(sys, "executable", executable)
    reference = CredentialReference.new(str(uuid4()), f"btClone-test-{uuid4()}")
    state = str(tmp_path / "private state ü")
    assert shlex.split(
        config_environment.helper_command(reference, directory=state)
    ) == [
        executable,
        "--config-password",
        reference.config_id,
        reference.config_id,
        reference.generation,
        "none",
        reference.namespace,
        state,
    ]


def plant_shadow(directory: Path, shape: str) -> Path:
    """A harmless marker detects import execution without reading any credentials."""
    marker = directory / "shadow-executed"
    code = (
        f"open({str(marker)!r}, 'wb').write(b'untrusted import')\n"
        "print('untrusted helper output')\n"
    )
    if shape == "package":
        package = directory / "btclone"
        package.mkdir()
        (package / "__init__.py").write_text(code, encoding="utf-8")
        (package / "password_helper.py").write_text(code, encoding="utf-8")
    else:
        name = {"module": "btclone", "stdlib": "sqlite3", "startup": "sitecustomize"}[
            shape
        ]
        (directory / (name + ".py")).write_text(code, encoding="utf-8")
    return marker


@pytest.mark.integration
@pytest.mark.parametrize("shape", ["module", "package", "stdlib", "startup"])
def test_source_helper_rejects_unregistered_reference_without_importing_cwd(
    workspace, shape
):
    prepare_directory(workspace)
    state = workspace / "state"
    prepare_directory(state)
    cwd = workspace / "external configuration ü"
    cwd.mkdir()
    marker = plant_shadow(cwd, shape)
    reference = CredentialReference.new(str(uuid4()), f"btClone-test-{uuid4()}")
    result = subprocess.run(
        shlex.split(config_environment.helper_command(reference, directory=str(state))),
        cwd=cwd,
        env=config_environment.operation_environment(()),
        capture_output=True,
        timeout=10,
    )
    assert not marker.exists(), "A module from the configuration directory executed"
    assert result.returncode == 1
    assert result.stdout == result.stderr == b""


@pytest.mark.integration
@pytest.mark.parametrize("override", ["PYTHONPATH", "PYTHONHOME"])
def test_source_helper_ignores_python_import_environment(workspace, override):
    prepare_directory(workspace)
    state = workspace / "state"
    prepare_directory(state)
    shadow = workspace / "untrusted Python path ü"
    shadow.mkdir()
    marker = plant_shadow(shadow, "package")
    reference = CredentialReference.new(str(uuid4()), f"btClone-test-{uuid4()}")
    result = subprocess.run(
        shlex.split(config_environment.helper_command(reference, directory=str(state))),
        cwd=workspace,
        env={
            **os.environ,
            override: str(shadow if override == "PYTHONPATH" else shadow / "missing"),
        },
        capture_output=True,
        timeout=10,
    )
    assert not marker.exists()
    assert result.returncode == 1
    assert result.stdout == result.stderr == b""


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_rclone_helper_ignores_shadow_package_and_preserves_modes(
    configs, monkeypatch, source, mode
):
    service, _, root = ready(configs, mode, source, monkeypatch)
    binding = service.verified_active()
    path = Path(binding.path)
    original = path.read_bytes()
    definitions = service.definitions(binding)
    references = service.repository.references()
    marker = plant_shadow(Path(binding.cwd), "package")
    if mode == ConfigProtectionMode.PLAINTEXT:
        monkeypatch.setattr(
            config_environment,
            "helper_command",
            lambda *args, **kwargs: pytest.fail("Plaintext invoked the helper"),
        )
    assert service.definitions(binding) == definitions
    # Exercise rclone's real Go command parser through both RC and CLI launches.
    command(service.context(binding), ("listremotes",), service.cancel)
    assert service.reload(startup=True).state == ConfigState.READY
    assert service.repository.active() == binding
    assert service.repository.references() == references
    assert path.read_bytes() == original
    assert not marker.exists()
    if mode == ConfigProtectionMode.ENCRYPTED:
        rotated = (
            ConfigTransactions(service)
            .change_protection(mode, "Isolated-helper-rotation-ü-fixture!")
            .binding
        )
        assert rotated.config_id == binding.config_id
        assert rotated.credential != binding.credential
        assert rotated.observation.protection == mode
        assert service.definitions(rotated) == definitions
        assert service.reload(startup=True).state == ConfigState.READY
        assert not marker.exists()
    assert not list(root.rglob("*.auth"))
