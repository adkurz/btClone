"""Real selected-version CLI is the location oracle; no Python precedence model."""

import shutil
from pathlib import Path

import pytest

from btclone.domain.configuration import ConfigSourceMode, ConfigState
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_environment import config_environment
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.config_locator import ConfigLocator
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.process import run_probe


@pytest.mark.integration
@pytest.mark.parametrize(
    "case",
    [
        "default",
        "portable",
        "legacy",
        "xdg",
        "absolute",
        "relative",
        "absent",
        "empty",
        "nul",
    ],
)
def test_discovery_against_same_context_rclone_oracle(configs, monkeypatch, case):
    service, root = configs
    for key in ("RCLONE_CONFIG", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(key, raising=False)
    for variable, name in (
        ("USERPROFILE", "profile"),
        ("HOME", "home"),
        ("APPDATA", "appdata"),
        ("LOCALAPPDATA", "localappdata"),
    ):
        directory = root / name
        directory.mkdir()
        monkeypatch.setenv(variable, str(directory))
    from btclone.infrastructure.paths import prepare_directory

    portable = root / "portable ü"
    prepare_directory(portable)
    executable = portable / "rclone.exe"
    shutil.copyfile(service.executable.path, executable)
    service.executable = WindowsDependencies(service.cancel).rclone(str(executable))
    if case == "portable":
        write_private(portable / "rclone.conf", b"[local]\ntype = local\n")
    elif case == "legacy":
        write_private(root / "profile/.rclone.conf", b"[legacy]\ntype = local\n")
        write_private(root / "home/.rclone.conf", b"[legacy]\ntype = local\n")
    elif case == "xdg":
        path = root / "xdg/rclone"
        path.mkdir(parents=True)
        (path / "rclone.conf").write_bytes(b"[xdg]\ntype = local\n")
        monkeypatch.setenv("XDG_CONFIG_HOME", str(root / "xdg"))
    elif case in {"absolute", "relative", "absent"}:
        path = root / "selected ü.conf"
        if case != "absent":
            write_private(path, b"[chosen]\ntype = local\n")
        monkeypatch.setenv(
            "RCLONE_CONFIG", path.name if case == "relative" else str(path)
        )
    elif case in {"empty", "nul"}:
        monkeypatch.setenv("RCLONE_CONFIG", "" if case == "empty" else "NUL")
    environment = config_environment(discovery=True)
    assert ("RCLONE_CONFIG" in environment) == (
        case in {"absolute", "relative", "absent", "empty", "nul"}
    )
    output = (
        run_probe(
            executable,
            ("config", "file", "--ask-password=false"),
            service.cancel,
            cwd=root,
            environment=environment,
        )
        .decode("utf-8")
        .strip()
        .splitlines()
    )
    raw = output[-1].strip()
    locator = ConfigLocator(executable, root, service.cancel)
    if output == ["Configuration is in memory only"]:
        with pytest.raises(OperationError) as failure:
            locator.discover()
        assert failure.value.issue == Issue.CONFIG_SPECIAL
    else:
        expected = Path(raw)
        if not expected.is_absolute():
            expected = root / expected
        result = locator.discover()
        assert result == expected.absolute()
        assert result.is_relative_to(root)
        if case == "portable":
            assert result == portable / "rclone.conf"
        if case == "absent":
            assert not result.exists()
        if case not in {"empty", "nul"} and result.exists():
            content = result.read_bytes()
            assert locator.discover() == result
            assert result.read_bytes() == content


@pytest.mark.integration
def test_changed_defaults_picker_precedence_and_same_name_isolation(
    configs, monkeypatch
):
    service, root = configs
    first, second = root / "first.conf", root / "second.conf"
    for path in (first, second):
        write_private(path, b"[same-name]\ntype = local\n")
    monkeypatch.setenv("RCLONE_CONFIG", str(first))
    accepted = service.accept(
        service.inspect(
            service.discover(root), ConfigSourceMode.RCLONE_DEFAULT, root
        ).binding
    )
    monkeypatch.setenv("RCLONE_CONFIG", str(second))
    changed = service.reload()
    assert changed.state == ConfigState.CHANGED
    assert not changed.is_preview
    assert changed.discovered_path == str(second)
    assert changed.binding.config_id == accepted.binding.config_id
    assert service.repository.active().path == str(first)
    explicit = service.accept(
        service.inspect(first, ConfigSourceMode.EXPLICIT_PATH).binding
    )
    assert explicit.binding.config_id == accepted.binding.config_id
    assert service.reload().state == ConfigState.READY
    switched = service.accept(
        service.inspect(second, ConfigSourceMode.EXPLICIT_PATH).binding
    )
    assert switched.binding.config_id != accepted.binding.config_id
    assert first.exists() and second.exists()
    # Existing private files are offered before a newly discovered external source.
    service.repository.path.unlink()
    from btclone.infrastructure.config_repository import ConfigRepository

    service.repository = ConfigRepository(root / "state")
    service.private_directory.mkdir()
    legacy = service.private_directory / "rclone.conf"
    write_private(legacy, b"[legacy]\ntype = local\n")
    preview = service.reload()
    assert preview.state == ConfigState.CHANGED
    assert preview.is_preview
    assert preview.binding.source == ConfigSourceMode.MANAGED_PRIVATE
    assert service.repository.active() is None
    service.accept(preview.binding)
    assert legacy.read_bytes() == b"[legacy]\ntype = local\n"


def test_environment_strips_overrides_and_preserves_exact_location(monkeypatch):
    monkeypatch.setenv("RCLONE_CONFIG", "")
    for key in (
        "RCLONE_CONFIG_PASS",
        "RCLONE_PASSWORD_COMMAND",
        "RCLONE_PASSWORD_CHANGE",
        "RCLONE_CONFIG_SECRET_TYPE",
        "RCLONE_RC_NO_AUTH",
        "RCLONE_DUMP",
        "RCLONE_DEBUG",
        "PYTHONPATH",
    ):
        monkeypatch.setenv(key, "sentinel")
    assert config_environment(discovery=True)["RCLONE_CONFIG"] == ""
    assert not any(key.upper().startswith("RCLONE") for key in config_environment())
    assert "PYTHONPATH" not in config_environment()


def test_program_search_path_is_scoped_to_rclone_operations(monkeypatch):
    from btclone.infrastructure.config_environment import operation_environment
    from btclone.infrastructure.process import probe_environment

    search = r"C:\Program Files\OpenSSH;C:\Tools"
    monkeypatch.setenv("PATH", search)
    monkeypatch.setenv("RCLONE_CONFIG_PASS", "sentinel")
    monkeypatch.setenv("RCLONE_RC_NO_AUTH", "true")
    monkeypatch.setenv("GODEBUG", "execerrdot=0")
    assert "PATH" not in config_environment(discovery=True)
    assert "PATH" not in probe_environment()

    operation = operation_environment(())
    assert operation["PATH"] == search
    assert operation["NoDefaultCurrentDirectoryInExePath"] == "1"
    assert not {"RCLONE_CONFIG_PASS", "RCLONE_RC_NO_AUTH", "GODEBUG"} & operation.keys()
    monkeypatch.delenv("PATH")
    assert "PATH" not in operation_environment(())


@pytest.mark.integration
def test_approved_location_context_is_frozen_and_requires_reacceptance(
    configs, monkeypatch
):
    from btclone.infrastructure.config_environment import operation_environment

    service, root = configs
    path = root / "source.conf"
    write_private(path, b"[local]\ntype = local\n")
    monkeypatch.setenv("HOME", str(root / "original-home"))
    view = service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    monkeypatch.setenv("HOME", str(root / "changed-home"))
    assert operation_environment(view.binding.location_context)["HOME"] == str(
        root / "original-home"
    )
    assert service.reload().state == ConfigState.CHANGED
    assert service.repository.active() == view.binding
    with pytest.raises(OperationError):
        service.verified_active()
    accepted = service.accept(
        service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding
    )
    assert accepted.binding.config_id == view.binding.config_id
    assert service.reload().state == ConfigState.READY
