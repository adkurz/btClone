"""Explicit location context and mode-aware launch policy; no password overrides."""

import os
import sys
from pathlib import Path

from btclone.domain.configuration import ConfigSourceMode, CredentialReference


def config_environment(*, discovery: bool = False) -> dict[str, str]:
    allowed = {
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "COMSPEC",
        "USERPROFILE",
        "HOME",
        "HOMEDRIVE",
        "HOMEPATH",
        "APPDATA",
        "LOCALAPPDATA",
        "XDG_CONFIG_HOME",
    }
    if discovery:
        allowed.add("RCLONE_CONFIG")
    return {key: value for key, value in os.environ.items() if key.upper() in allowed}


def location_context(source: ConfigSourceMode) -> tuple[tuple[str, str], ...]:
    keys = {
        "USERPROFILE",
        "HOME",
        "HOMEDRIVE",
        "HOMEPATH",
        "APPDATA",
        "LOCALAPPDATA",
        "XDG_CONFIG_HOME",
    }
    if source == ConfigSourceMode.RCLONE_DEFAULT:
        keys.add("RCLONE_CONFIG")
    return tuple(
        sorted(
            (key.upper(), value)
            for key, value in os.environ.items()
            if key.upper() in keys
        )
    )


def operation_environment(context: tuple[tuple[str, str], ...]) -> dict[str, str]:
    environment = config_environment()
    # Configured external SSH clients can be command names. OpenSSH also needs
    # ProgramData for initialization, even with ssh -F.
    for key in ("PATH", "PROGRAMDATA"):
        if (value := os.environ.get(key)) is not None:
            environment[key] = value
    # A configuration directory cannot shadow tools found on PATH.
    environment["NoDefaultCurrentDirectoryInExePath"] = "1"
    if context:
        for key in (
            "USERPROFILE",
            "HOME",
            "HOMEDRIVE",
            "HOMEPATH",
            "APPDATA",
            "LOCALAPPDATA",
            "XDG_CONFIG_HOME",
        ):
            environment.pop(key, None)
        environment.update(
            (key, value) for key, value in context if key != "RCLONE_CONFIG"
        )
    return environment


def helper_command(
    old: CredentialReference | None,
    new: CredentialReference | None = None,
    *,
    directory: str,
) -> str:
    """Rclone shlex parsing needs quoted Windows paths with literal backslashes."""
    reference = old or new
    if reference is None:
        raise ValueError("Plaintext operations cannot invoke the helper")
    # Rclone inherits the configuration's working directory. Isolate source
    # imports from that untrusted directory, user site and PYTHON* overrides.
    # The installed environment still supplies btClone and its dependencies.
    prefix = (
        [sys.executable, "--config-password"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-I", "-m", "btclone.password_helper"]
    )
    parts = [
        *prefix,
        old.config_id if old else reference.config_id,
        new.config_id if new else reference.config_id,
        old.generation if old else "none",
        new.generation if new else "none",
        reference.namespace,
        directory,
    ]
    # Go shellquote accepts double quoted paths; backslashes are literal except
    # before quote/backslash. Double them, unlike Windows command-line quoting.
    return " ".join(
        '"' + item.replace("\\", "\\\\").replace('"', '\\"') + '"' for item in parts
    )


def config_arguments(
    path: Path,
    old: CredentialReference | None,
    new: CredentialReference | None = None,
    *,
    directory: str = "",
) -> tuple[str, ...]:
    arguments: tuple[str, ...] = ("--config", str(path), "--ask-password=false")
    if old or new:
        arguments += (
            "--password-command",
            helper_command(old, new, directory=directory),
        )
    return arguments
