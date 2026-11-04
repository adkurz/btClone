"""Packaging policy and failure preservation; actual builds use package --smoke."""

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest


@pytest.fixture
def packager(monkeypatch):
    script = Path(__file__).resolve().parents[1] / "scripts/package.py"
    monkeypatch.syspath_prepend(str(script.parent))
    spec = importlib.util.spec_from_file_location("package_gate", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def artifact(tmp_path):
    for name in (
        "btClone.exe",
        "_internal/python315.dll",
        "_internal/win32/win32cred.pyd",
        "_internal/wx/_core.cp315-win_amd64.pyd",
        "_internal/btclone/resources/locale/de/LC_MESSAGES/btclone.mo",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test-only-resource")
    with zipfile.ZipFile(tmp_path / "_internal/base_library.zip", "w") as archive:
        archive.writestr("encodings/__init__.pyc", b"test-only-bytecode")
    policy = tmp_path / "compatibility/rclone.json"
    policy.parent.mkdir()
    policy.write_bytes(
        (Path(__file__).resolve().parents[1] / "compatibility/rclone.json").read_bytes()
    )
    return tmp_path


def test_accepts_onedir_runtime_zip_and_german_catalog(packager, artifact):
    assert packager.check_artifact(artifact) == {"files": 7}


def test_package_policy_is_bound_to_manifest_and_preserved_on_mismatch(
    packager, artifact
):
    policy = artifact / "compatibility/rclone.json"
    manifest = artifact / "build-manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "rclone_compatibility": {
                    "path": "compatibility/rclone.json",
                    "sha256": hashlib.sha256(policy.read_bytes()).hexdigest(),
                }
            }
        ),
        encoding="utf-8",
    )
    assert packager.check_artifact(artifact, require_manifest=True) == {"files": 8}
    changed = policy.read_bytes() + b"\n"
    policy.write_bytes(changed)
    with pytest.raises(ValueError, match="build manifest"):
        packager.check_artifact(artifact, require_manifest=True)
    assert policy.read_bytes() == changed
    manifest.unlink()
    with pytest.raises(ValueError, match="Missing compatibility build manifest"):
        packager.check_artifact(artifact, require_manifest=True)
    assert policy.read_bytes() == changed


def test_invalid_package_policy_is_rejected(packager, artifact):
    policy = artifact / "compatibility/rclone.json"
    policy.write_text('{"schema_version": 1}', encoding="utf-8")
    with pytest.raises(ValueError, match="schema"):
        packager.check_artifact(artifact)


def test_invalid_source_policy_blocks_build_before_reserving_output(
    packager, tmp_path, monkeypatch
):
    monkeypatch.setattr(packager, "ROOT", tmp_path)
    (tmp_path / "compatibility").mkdir()
    (tmp_path / "compatibility/rclone.json").write_text(
        '{"schema_version": 1}', encoding="utf-8"
    )
    output = tmp_path / "rejected"
    monkeypatch.setattr(sys, "argv", ["package.py", "--output-dir", str(output)])
    with pytest.raises(ValueError, match="schema"):
        packager.main()
    assert not output.exists()


@pytest.mark.parametrize("failed", [False, True])
def test_catalog_recovery_smoke_restores_resource_even_after_launch_failure(
    packager, artifact, tmp_path, monkeypatch, failed
):
    import json

    catalog = artifact / "_internal/btclone/resources/locale/de/LC_MESSAGES/btclone.mo"
    original = catalog.read_bytes()
    work = tmp_path / "work"
    work.mkdir()
    observed = []

    def run(command, **kwargs):
        observed.append(catalog.read_bytes() if catalog.exists() else None)
        if failed:
            raise subprocess.CalledProcessError(1, command)
        state = Path(command[command.index("--state-dir") + 1])
        state.mkdir()
        (state / "activity.jsonl").write_text(
            "\n".join(
                json.dumps({"code": code})
                for code in ("startup", "catalog", "discovery")
            ),
            encoding="utf-8",
        )

    monkeypatch.setattr(packager.subprocess, "run", run)
    if failed:
        with pytest.raises(subprocess.CalledProcessError):
            packager.smoke_catalog_recovery(artifact, work)
    else:
        assert packager.smoke_catalog_recovery(artifact, work) == 3
        assert observed[0] == b"" and observed[1] and observed[2] is None
    assert catalog.read_bytes() == original


@pytest.mark.parametrize(
    "name",
    [
        "rclone.exe",
        "_internal/RCLONE-1.0.zip",
        "winfsp-x64.dll",
        "nested/a.msi",
        "_internal/arbitrary.zip",
        "rclone.conf",
        "settings.sqlite3",
        "Tests/fixture.py",
    ],
)
def test_rejects_payloads_even_in_internal_directory(packager, artifact, name):
    file = artifact / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"forbidden-test-payload")
    with pytest.raises(ValueError, match="Forbidden"):
        packager.check_artifact(artifact)


@pytest.mark.parametrize(
    "member",
    ["rclone.exe", "../stdlib.pyc", "/stdlib.pyc", "Tests/test.pyc", "a\\b.pyc"],
)
def test_runtime_zip_cannot_hide_payloads(packager, artifact, member):
    file = artifact / "_internal/base_library.zip"
    with zipfile.ZipFile(file, "a") as archive:
        archive.writestr(member, b"forbidden-test-member")
    if "\\" in member:
        # zipfile normalizes Windows separators while writing; model a raw
        # untrusted archive by replacing both same-length header names.
        file.write_bytes(file.read_bytes().replace(b"a/b.pyc", b"a\\b.pyc"))
    with pytest.raises(ValueError, match="Forbidden runtime ZIP"):
        packager.check_artifact(artifact)


@pytest.mark.parametrize(
    "name",
    [
        "btClone.exe",
        "_internal/python315.dll",
        "_internal/win32/win32cred.pyd",
        "_internal/wx/_core.cp315-win_amd64.pyd",
        "_internal/btclone/resources/locale/de/LC_MESSAGES/btclone.mo",
        "compatibility/rclone.json",
    ],
)
def test_missing_runtime_is_rejected(packager, artifact, name):
    (artifact / name).unlink()
    with pytest.raises(ValueError, match="Missing"):
        packager.check_artifact(artifact)


@pytest.mark.parametrize(
    ("current", "obsolete"),
    [
        ("_internal/python315.dll", "_internal/python314.dll"),
        (
            "_internal/wx/_core.cp315-win_amd64.pyd",
            "_internal/wx/_core.cp314-win_amd64.pyd",
        ),
    ],
)
def test_previous_python_abi_cannot_replace_current_runtime(
    packager, artifact, current, obsolete
):
    (artifact / current).rename(artifact / obsolete)
    with pytest.raises(ValueError, match="Missing"):
        packager.check_artifact(artifact)


def test_build_retains_existing_and_incomplete_outputs(packager, tmp_path):
    output = tmp_path / "fresh"
    packager.prepare_output(output)
    marker = output / "build.incomplete"
    original = marker.read_bytes()
    with pytest.raises(FileExistsError):
        packager.prepare_output(output)
    assert marker.read_bytes() == original
    with pytest.raises(ValueError, match="absolute"):
        packager.prepare_output(Path("relative"))


def test_linked_output_and_artifacts_are_rejected(packager, tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "junction"
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        check=True,
        capture_output=True,
    )
    try:
        with pytest.raises(ValueError, match="Linked"):
            packager.prepare_output(link / "build")
        with pytest.raises(ValueError, match="Linked"):
            packager.check_artifact(link)
    finally:
        link.rmdir()  # Remove only the test junction, not its target.
    assert target.is_dir()


def test_failed_build_keeps_marker_and_cannot_be_checked_as_complete(
    packager, tmp_path, monkeypatch
):
    output = tmp_path / "failed"
    monkeypatch.setattr(packager, "ROOT", tmp_path)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "2.3.4rc2"\n', encoding="utf-8"
    )
    (tmp_path / "compatibility").mkdir()
    (tmp_path / "compatibility/rclone.json").write_bytes(
        (Path(__file__).resolve().parents[1] / "compatibility/rclone.json").read_bytes()
    )
    recorded_policy = json.loads(
        (tmp_path / "compatibility/rclone.json").read_text(encoding="utf-8")
    )
    for record in [
        *recorded_policy["tested_versions"],
        recorded_policy["phase_acceptance"],
    ]:
        for reference in record["evidence"]:
            evidence = tmp_path / reference
            evidence.parent.mkdir(parents=True, exist_ok=True)
            evidence.write_text("Test-only repository evidence", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["package.py", "--output-dir", str(output)])

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(packager.subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        packager.main()
    assert (output / "build.incomplete").is_file()
    assert not (output / "package-evidence.json").exists()
    monkeypatch.setattr(
        sys, "argv", ["package.py", "--check-only", str(output / "btClone")]
    )
    with pytest.raises(ValueError, match="Incomplete"):
        packager.main()


def test_command_keeps_explicit_onedir_and_resource_policy(packager, tmp_path):
    command = packager.build_command(tmp_path / "output ä", tmp_path / "work ä")
    assert command[:3] == [sys.executable, "-m", "PyInstaller"]
    assert {
        "--onedir",
        "--windowed",
        "--noupx",
        "--contents-directory=_internal",
        "--hidden-import=keyring.backends.Windows",
        "--hidden-import=win32cred",
        "--hidden-import=win32timezone",
        "--copy-metadata=keyring",
        f"--version-file={tmp_path / 'work ä/windows_version_info.txt'}",
    } <= set(command)
    assert not {"--onefile", "--noconfirm", "--clean", "--uac-admin"} & set(command)
    assert {
        f"--exclude-module=keyring.backends.{name}"
        for name in (
            "null",
            "chainer",
            "macOS",
            "kwallet",
            "libsecret",
            "SecretService",
        )
    } <= set(command)
    assert any(
        item.startswith("--add-data=") and "btclone.mo" in item for item in command
    )
    assert not any("dependency_sources.json" in item for item in command)


def test_toml_bump_reaches_exe_manifests_and_zip_with_stale_installed_metadata(
    packager, artifact, tmp_path, monkeypatch
):
    from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file

    root = tmp_path / "source"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nversion = "2.3.4rc2"\n', encoding="utf-8"
    )
    (root / "uv.lock").write_text("test-only lock snapshot", encoding="utf-8")
    policy = root / "compatibility/rclone.json"
    policy.parent.mkdir()
    policy.write_bytes((artifact / "compatibility/rclone.json").read_bytes())
    recorded_policy = json.loads(policy.read_text(encoding="utf-8"))
    for record in [
        *recorded_policy["tested_versions"],
        recorded_policy["phase_acceptance"],
    ]:
        for reference in record["evidence"]:
            evidence = root / reference
            evidence.parent.mkdir(parents=True, exist_ok=True)
            evidence.write_text("Test-only policy evidence", encoding="utf-8")
    (root / "docs").mkdir(exist_ok=True)
    for name in ("PORTABLE_README.txt", "SCHEDULING.md"):
        (root / "docs" / name).write_text("Preserve documentation", encoding="utf-8")
    output = root / "dist/new"
    monkeypatch.setattr(packager, "ROOT", root)
    monkeypatch.setattr(sys, "argv", ["package.py", "--output-dir", str(output)])
    # Installed distribution metadata deliberately disagrees with the source.
    monkeypatch.setattr(packager.importlib.metadata, "version", lambda name: "0.0.1")
    monkeypatch.setattr(packager.importlib.metadata, "distributions", lambda: ())
    observed = []

    def run(command, **kwargs):
        if "PyInstaller" in command:
            version_file = Path(
                next(
                    item.split("=", 1)[1]
                    for item in command
                    if item.startswith("--version-file=")
                )
            )
            native = load_version_info_from_text_file(str(version_file))
            observed.extend(
                item.val
                for item in native.kids[0].kids[0].kids
                if item.name in {"FileVersion", "ProductVersion"}
            )
            shutil.copytree(
                artifact,
                output / "btClone",
                ignore=shutil.ignore_patterns("compatibility", "source"),
            )
        elif Path(command[0]).name == "cyclonedx-py.exe":
            Path(command[-1]).write_text("{}", encoding="utf-8")

    monkeypatch.setattr(packager.subprocess, "run", run)
    assert packager.main() == 0
    assert observed == ["2.3.4rc2", "2.3.4rc2"]
    directory = output / "btClone"
    build = json.loads((directory / "build-manifest.json").read_text(encoding="utf-8"))
    release = json.loads(
        (directory / "release-manifest.json").read_text(encoding="utf-8")
    )
    assert build["application_version"] == "2.3.4rc2"
    assert recorded_policy["phase_acceptance"]["status"] == "accepted"
    assert build["release_acceptance"] == release["acceptance"] == "pending"
    assert build["release_target"] == release["release_target"] == "2.3"
    assert (output / "btClone-2.3.4rc2-windows-x64.zip").is_file()
    assert (directory / "PORTABLE_README.txt").read_text() == "Preserve documentation"
    assert not (output / "build.incomplete").exists()
