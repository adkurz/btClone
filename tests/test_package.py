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
        "_internal/btclone/resources/locale/de/LC_MESSAGES/rclone_options.mo",
        "_internal/btclone/resources/locale/en/LC_MESSAGES/rclone_options.mo",
        "_internal/btclone/resources/locale/rclone_options.LICENSE.txt",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test-only-resource")
    with zipfile.ZipFile(tmp_path / "_internal/base_library.zip", "w") as archive:
        archive.writestr("encodings/__init__.pyc", b"test-only-bytecode")
    return tmp_path


def test_accepts_onedir_runtime_zip_and_german_catalog(packager, artifact):
    assert packager.check_artifact(artifact) == {"files": 9}


@pytest.mark.parametrize("name", ["btClone.exe", "build-manifest.json"])
def test_complete_package_inventory_detects_changes_without_phase_metadata(
    packager, artifact, name
):
    manifest = artifact / "build-manifest.json"
    manifest.write_text(
        json.dumps({"application": "btClone", "application_version": "1.0.0rc1"}),
        encoding="utf-8",
    )
    packager.seal(artifact, release_target="1.0")
    assert packager.check_artifact(artifact, require_manifest=True) == {"files": 11}
    target = artifact / name
    changed = target.read_bytes() + b"\n"
    target.write_bytes(changed)
    with pytest.raises(ValueError, match="release manifest"):
        packager.check_artifact(artifact, require_manifest=True)
    assert target.read_bytes() == changed


def test_complete_package_requires_both_manifests(packager, artifact):
    manifest = artifact / "build-manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        packager.check_artifact(artifact, require_manifest=True)
    packager.seal(artifact, release_target="1.0")
    manifest.unlink()
    with pytest.raises(ValueError, match="Missing build manifest"):
        packager.check_artifact(artifact, require_manifest=True)


def test_invalid_build_manifest_rejected(packager, artifact):
    (artifact / "build-manifest.json").write_text("[]", encoding="utf-8")
    packager.seal(artifact, release_target="1.0")
    with pytest.raises(ValueError, match="Invalid build manifest"):
        packager.check_artifact(artifact, require_manifest=True)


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
        "_internal/btclone/resources/locale/de/LC_MESSAGES/rclone_options.mo",
        "_internal/btclone/resources/locale/en/LC_MESSAGES/rclone_options.mo",
        "_internal/btclone/resources/locale/rclone_options.LICENSE.txt",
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


def test_output_directory_can_be_reused(packager, tmp_path):
    output = tmp_path / "dist"
    packager.prepare_output(output)
    previous = output / "btClone-0.1-windows-x64.zip"
    previous.write_bytes(b"existing package")
    packager.prepare_output(output)
    assert previous.read_bytes() == b"existing package"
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
    monkeypatch.setattr(sys, "argv", ["package.py", "--output-dir", str(output)])

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(packager.subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        packager.main()
    (work,) = (tmp_path / "target").glob("package-*")
    assert (work / "build.incomplete").is_file()
    assert not (work / "package-evidence.json").exists()
    assert not list(output.iterdir())
    monkeypatch.setattr(
        sys, "argv", ["package.py", "--check-only", str(work / "btClone")]
    )
    with pytest.raises(ValueError, match="Incomplete"):
        packager.main()


def test_new_catalogs_join_package_and_assembly_validation(
    packager, artifact, tmp_path, monkeypatch
):
    root = tmp_path / "source"
    monkeypatch.setattr(packager, "ROOT", root)
    locale = root / "src/btclone/resources/locale"
    for filename in (
        "fr_CA/LC_MESSAGES/rclone_options.mo",
        "pt_BR/LC_MESSAGES/btclone.po",
    ):
        resource = locale / filename
        resource.parent.mkdir(parents=True, exist_ok=True)
        resource.touch()
    resources = packager.locale_resources()
    extra = ("fr_CA/LC_MESSAGES/rclone_options.mo", "pt_BR/LC_MESSAGES/btclone.mo")
    assert set(extra).issubset(resources)
    command = packager.build_command(tmp_path / "output", tmp_path / "work")
    for filename in extra:
        assert any(
            arg.startswith(f"--add-data={locale / filename}:") for arg in command
        )
    original_count = packager.check_artifact(artifact)["files"]
    with pytest.raises(ValueError, match="Missing"):
        packager.check_artifact(artifact, resources=resources)
    for filename in extra:
        resource = artifact / "_internal/btclone/resources/locale" / filename
        resource.parent.mkdir(parents=True, exist_ok=True)
        resource.touch()
    assert packager.check_artifact(artifact, resources=resources) == {
        "files": original_count + len(extra)
    }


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


@pytest.mark.parametrize("archive_fails", [False, True])
def test_build_publishes_only_the_versioned_zip_after_verification(
    packager, artifact, tmp_path, monkeypatch, archive_fails
):
    from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file

    root = tmp_path / "source"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nversion = "2.3.4rc2"\n', encoding="utf-8"
    )
    (root / "uv.lock").write_text("test-only lock snapshot", encoding="utf-8")
    (root / "docs").mkdir(exist_ok=True)
    for name in ("PORTABLE_README.txt", "SCHEDULING.md"):
        (root / "docs" / name).write_text("Preserve documentation", encoding="utf-8")
    output = root / "dist"
    monkeypatch.setattr(packager, "ROOT", root)
    monkeypatch.setattr(sys, "argv", ["package.py"])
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
            dist_path = Path(
                next(
                    item for item in command if item.startswith("--distpath=")
                ).removeprefix("--distpath=")
            )
            shutil.copytree(
                artifact, dist_path / "btClone", ignore=shutil.ignore_patterns("source")
            )
        elif Path(command[0]).name == "cyclonedx-py.exe":
            Path(command[-1]).write_text("{}", encoding="utf-8")

    monkeypatch.setattr(packager.subprocess, "run", run)
    if archive_fails:

        def fail_after_writing_archive(directory, path):
            path.write_bytes(b"incomplete ZIP")
            raise ValueError("Portable ZIP hash mismatch")

        monkeypatch.setattr(packager, "create_portable", fail_after_writing_archive)
        with pytest.raises(ValueError, match="ZIP hash mismatch"):
            packager.main()
        (work,) = (root / "target").glob("package-*")
        assert (work / "btClone" / "btClone.exe").is_file()
        assert (work / "build.incomplete").is_file()
        assert not list(output.iterdir())
        return

    assert packager.main() == 0
    assert observed == ["2.3.4rc2", "2.3.4rc2"]
    archive = output / "btClone-2.3.4rc2-windows-x64.zip"
    assert list(output.iterdir()) == [archive]
    with zipfile.ZipFile(archive) as contents:
        build = json.loads(contents.read("btClone/build-manifest.json"))
        release = json.loads(contents.read("btClone/release-manifest.json"))
        assert contents.read("btClone/PORTABLE_README.txt") == b"Preserve documentation"
    assert build["application_version"] == "2.3.4rc2"
    assert build["release_acceptance"] == release["acceptance"] == "pending"
    assert build["release_target"] == release["release_target"] == "2.3"
    (work,) = (root / "target").glob("package-*")
    assert not (work / "btClone").exists()
    assert not (work / "build.incomplete").exists()
    evidence = json.loads((work / "package-evidence.json").read_text(encoding="utf-8"))
    original = archive.read_bytes()
    assert evidence["portable_zip"] == str(archive)
    assert evidence["portable_zip_sha256"] == hashlib.sha256(original).hexdigest()
    with pytest.raises(FileExistsError):
        packager.main()
    assert archive.read_bytes() == original
