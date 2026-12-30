"""Packaging policy and failure preservation; actual builds use package --smoke."""

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import zipfile
from importlib.metadata import distribution
from pathlib import Path
from urllib.parse import unquote

import pytest


def test_setup_selects_postinstall_launch_only_in_interactive_mode():
    script = Path(__file__).resolve().parents[1] / "installer/btClone.iss"
    definition = script.read_text(encoding="utf-8").replace("\\\n", " ")
    run_section = definition.partition("\n[Run]\n")[2].partition("\n[")[0]
    (launch_entry,) = (
        entry
        for entry in run_section.splitlines()
        if entry.startswith('Filename: "{app}\\{#MyAppExeName}";')
    )
    flags = set(launch_entry.partition("Flags:")[2].split(";", 1)[0].split())
    assert {"postinstall", "skipifsilent"} <= flags
    assert "unchecked" not in flags


@pytest.fixture
def packager(monkeypatch):
    script = Path(__file__).resolve().parents[1] / "scripts/package.py"
    monkeypatch.syspath_prepend(str(script.parent))
    spec = importlib.util.spec_from_file_location("package_gate", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(
        module,
        "pkg_archive_contents",
        lambda _: ["asyncssh", *module.ASYNCSSH_REGISTRATION_MODULES],
    )
    return module


@pytest.fixture
def artifact(tmp_path):
    for name in (
        "btClone.exe",
        "_internal/python315.dll",
        "_internal/win32/win32cred.pyd",
        "_internal/wx/_core.cp315-win_amd64.pyd",
        "_internal/wx/locale/de/LC_MESSAGES/wxstd.mo",
        "_internal/babel/global.dat",
        "_internal/babel/locale-data/root.dat",
        "_internal/babel/locale-data/en.dat",
        "_internal/babel/locale-data/de.dat",
        "_internal/btclone/resources/locale/de/LC_MESSAGES/btclone.mo",
        "_internal/btclone/resources/locale/de/LC_MESSAGES/rclone_options.mo",
        "_internal/btclone/resources/locale/en/LC_MESSAGES/rclone_options.mo",
        "_internal/btclone/resources/locale/rclone_options.LICENSE.txt",
        "SCHEDULING.md",
        "_internal/docs/manual-de.html",
        "_internal/docs/manual-en.html",
        "_internal/docs/changelog-de.html",
        "_internal/docs/changelog-en.html",
        "THIRD_PARTY_NOTICES.txt",
        "PYTHON_LICENSE.txt",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test-only-resource")
    with zipfile.ZipFile(tmp_path / "_internal/base_library.zip", "w") as archive:
        archive.writestr("encodings/__init__.pyc", b"test-only-bytecode")
    return tmp_path


@pytest.mark.parametrize(
    "document",
    [
        "_internal/docs/manual-de.html",
        "_internal/docs/manual-en.html",
        "_internal/docs/changelog-de.html",
        "_internal/docs/changelog-en.html",
        "THIRD_PARTY_NOTICES.txt",
    ],
)
def test_check_only_accepts_complete_package_without_release_manifest(
    packager, artifact, monkeypatch, document
):
    monkeypatch.setattr(sys, "argv", ["package.py", "--check-only", str(artifact)])
    assert packager.main() == 0
    (artifact / document).unlink()
    with pytest.raises(ValueError, match="Missing package documentation"):
        packager.main()


def test_notices_include_asyncssh_wheel_license_and_source(packager, tmp_path):
    ssh = distribution("asyncssh")
    (license_file,) = (
        file for file in ssh.files if file.parts[-2:] == ("licenses", "LICENSE")
    )
    license_text = ssh.locate_file(license_file).read_text(encoding="utf-8")
    destination = tmp_path / "THIRD_PARTY_NOTICES.txt"
    packager.write_third_party_notices(destination, (ssh, distribution("paramiko")))
    notices = destination.read_text(encoding="utf-8")
    assert license_text in notices
    assert "EPL-2.0 OR GPL-2.0-or-later" in notices
    assert f"https://pypi.org/project/asyncssh/{ssh.version}/#files" in notices
    assert "paramiko" not in notices.casefold()


def test_notices_reject_missing_asyncssh_license(packager, tmp_path, monkeypatch):
    ssh = distribution("asyncssh")
    empty_license = tmp_path / "LICENSE"
    empty_license.touch()
    monkeypatch.setattr(ssh, "locate_file", lambda _: empty_license)
    destination = tmp_path / "THIRD_PARTY_NOTICES.txt"
    with pytest.raises(ValueError, match="Missing AsyncSSH EPL-2.0"):
        packager.write_third_party_notices(destination, (ssh,))
    assert not destination.exists()


def test_notices_reject_missing_certifi_license(packager, tmp_path, monkeypatch):
    certificates = distribution("certifi")
    missing_license = tmp_path / "LICENSE"
    monkeypatch.setattr(certificates, "locate_file", lambda _: missing_license)
    destination = tmp_path / "THIRD_PARTY_NOTICES.txt"
    with pytest.raises(ValueError, match="Missing certifi MPL-2.0 notice"):
        packager.write_third_party_notices(
            destination, (distribution("asyncssh"), certificates)
        )
    assert not destination.exists()


@pytest.mark.parametrize("language", ["de", "en"])
def test_manual_has_localized_html_and_navigable_contents(packager, tmp_path, language):
    packager.build_documentation(packager.ROOT / "docs", tmp_path)
    destination = tmp_path / f"manual-{language}.html"
    html = destination.read_text(encoding="utf-8")
    assert f'<html lang="{language}">' in html
    anchors = re.findall(r'<h[1-6] id="([^"]+)"', html)
    sections = re.findall(r'<h2 id="([^"]+)"', html)
    toc = re.search(r'<div class="toc">(.*?)</div>', html, re.DOTALL)
    assert toc is not None
    contents = re.findall(r'<a href="#([^"]+)"', toc[1])
    assert sections and [unquote(link) for link in contents] == sections
    assert len(anchors) == len(set(anchors))
    assert "<table>" in html


@pytest.mark.parametrize("document", ["manual", "changelog"])
def test_document_keeps_raw_html_inert(packager, tmp_path, document):
    from build_documentation import build_document

    source = tmp_path / f"{document}.md"
    source.write_text(
        "# Manual\n\n<script>alert(1)</script>\n\nText with <b>raw HTML</b>.\n",
        encoding="utf-8",
    )
    destination = tmp_path / f"{document}.html"
    build_document(source, destination, language="en")
    html = destination.read_text(encoding="utf-8")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;b&gt;raw HTML&lt;/b&gt;" in html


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
        "_internal/paramiko-5.1.0.dist-info/licenses/LICENSE",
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
    [
        "rclone.exe",
        "../stdlib.pyc",
        "/stdlib.pyc",
        "Tests/test.pyc",
        "a\\b.pyc",
        "paramiko/__init__.pyc",
    ],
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


@pytest.mark.parametrize("member", ["paramiko", "Paramiko.transport"])
def test_rejects_paramiko_inside_executable(packager, artifact, monkeypatch, member):
    monkeypatch.setattr(
        packager, "pkg_archive_contents", lambda _: ["asyncssh", member]
    )
    with pytest.raises(ValueError, match="Forbidden frozen module or payload"):
        packager.check_artifact(artifact)


def test_rejects_executable_missing_asyncssh(packager, artifact, monkeypatch):
    monkeypatch.setattr(packager, "pkg_archive_contents", lambda _: [])
    with pytest.raises(ValueError, match="Missing AsyncSSH"):
        packager.check_artifact(artifact)


@pytest.mark.parametrize("missing", ["asyncssh.sk_eddsa", "asyncssh.kex_dh"])
def test_rejects_incomplete_asyncssh_registration(
    packager, artifact, monkeypatch, missing
):
    modules = packager.pkg_archive_contents(artifact / "btClone.exe")
    modules.remove(missing)
    monkeypatch.setattr(packager, "pkg_archive_contents", lambda _: modules)
    with pytest.raises(ValueError, match=re.escape(missing)):
        packager.check_artifact(artifact)


@pytest.mark.parametrize(
    "name",
    [
        "btClone.exe",
        "_internal/python315.dll",
        "_internal/win32/win32cred.pyd",
        "_internal/wx/_core.cp315-win_amd64.pyd",
        "_internal/wx/locale/de/LC_MESSAGES/wxstd.mo",
        "_internal/babel/global.dat",
        "_internal/babel/locale-data/root.dat",
        "_internal/babel/locale-data/en.dat",
        "_internal/babel/locale-data/de.dat",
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
    monkeypatch.setattr(
        packager, "find_compiler", lambda requested: tmp_path / "ISCC.exe"
    )
    monkeypatch.setattr(packager, "compiler_version", lambda compiler: "7.1.1")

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


def test_portable_build_is_rejected_before_creating_output(
    packager, tmp_path, monkeypatch, capsys
):
    output = tmp_path / "disabled"
    monkeypatch.setattr(packager, "ROOT", tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["package.py", "--portable-only", "--output-dir", str(output)]
    )

    with pytest.raises(SystemExit) as failure:
        packager.main()

    assert failure.value.code == 2
    assert "Portable ZIP builds are temporarily disabled" in capsys.readouterr().err
    assert not output.exists()
    assert not (tmp_path / "target").exists()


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


def test_trim_preserves_catalog_fallbacks_native_libraries_and_time_zones(
    packager, artifact
):
    internal = artifact / "_internal"
    # wxWidgets DLL names vary with the release and the Windows toolchain.
    core_dlls = [
        path.as_posix()
        for path in distribution("wxPython").files
        if path.match("wx/wxmsw*_core*.dll")
    ]
    assert core_dlls
    kept = (
        "babel/locale-data/es_AR.dat",
        "babel/locale-data/es_419.dat",
        "babel/locale-data/es.dat",
        "babel/locale-data/LICENSE.unicode",
        "wx/locale/es/LC_MESSAGES/wxstd.mo",
        "wx/locale/es_ES/LC_MESSAGES/wxstd.mo",
        *core_dlls,
        "tzdata/zoneinfo/Asia/Tokyo",
    )
    omitted = (
        "babel/locale-data/ja.dat",
        "wx/locale/ja/LC_MESSAGES/wxstd.mo",
        "wx/core.pyi",
        "wx/include/wxPython/sip.h",
        "wx/py/PySlices.ico",
        "wx/lib/agw/data/ShortcutEditor_1.png",
    )
    for name in (*kept, *omitted):
        file = internal / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()

    packager.trim_runtime_resources(internal, ("es_AR/LC_MESSAGES/rclone_options.mo",))

    assert all((internal / name).is_file() for name in kept)
    assert not any((internal / name).exists() for name in omitted)
    packager.check_artifact(artifact)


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
        f"--hidden-import={name}" for name in packager.ASYNCSSH_REGISTRATION_MODULES
    } <= set(command)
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


@pytest.mark.parametrize("build_fails", [False, True])
@pytest.mark.parametrize("existing_package", [False, True])
def test_build_publishes_only_the_installer_after_verification(
    packager, artifact, tmp_path, monkeypatch, build_fails, existing_package
):
    from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file

    root = tmp_path / "source"
    root.mkdir()
    (artifact / "_internal/babel/locale-data/ja.dat").touch()
    (root / "pyproject.toml").write_text(
        '[project]\nversion = "2.3.4rc2"\n', encoding="utf-8"
    )
    (root / "uv.lock").write_text("test-only lock snapshot", encoding="utf-8")
    (root / "docs").mkdir(exist_ok=True)
    (root / "docs/SCHEDULING.md").write_bytes(b"Preserve documentation")
    (root / "docs/manual-de.md").write_text("# Testhandbuch\n", encoding="utf-8")
    (root / "docs/manual-en.md").write_text("# Test manual\n", encoding="utf-8")
    (root / "docs/changelog-de.md").write_text("# Änderungen\n", encoding="utf-8")
    (root / "docs/changelog-en.md").write_text("# Changes\n", encoding="utf-8")
    output = root / "dist"
    package = output / "btClone-2.3.4rc2-setup-windows-x64.exe"
    previous = b"previous package"
    if existing_package:
        output.mkdir()
        package.write_bytes(previous)
    monkeypatch.setattr(packager, "ROOT", root)
    compiler = tmp_path / "Compiler with spaces ä" / "ISCC.exe"
    compiler.parent.mkdir()
    compiler.touch()
    monkeypatch.setattr(sys, "argv", ["package.py", "--inno-compiler", str(compiler)])
    # Installed distribution metadata deliberately disagrees with the source.
    monkeypatch.setattr(packager, "distribution_version", lambda name: "0.0.1")
    certificates = distribution("certifi")
    monkeypatch.setattr(
        packager, "distributions", lambda: (distribution("asyncssh"), certificates)
    )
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
                artifact,
                dist_path / "btClone",
                ignore=shutil.ignore_patterns("source", "docs"),
            )
        elif command[0] == str(compiler):
            if command[1] == "--version":
                return subprocess.CompletedProcess(command, 0, stdout=b"7.1.1\r\n")
            assert command[-1] == str(root / "installer/btClone.iss")
            assert "--define=MyAppVersion=2.3.4rc2" in command
            assert "--define=MyWindowsVersion=2.3.4" in command
            source = next(
                arg for arg in command if arg.startswith("--define=MySourceDir=")
            )
            payload = Path(source.split("=", 2)[2])
            assert (payload / "btClone.exe").is_file()
            assert not (payload / "_internal/babel/locale-data/ja.dat").exists()
            assert (payload / "SCHEDULING.md").read_bytes() == b"Preserve documentation"
            notices = (payload / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
            assert f"certifi {certificates.version}: MPL-2.0" in notices
            assert (
                f"https://pypi.org/project/certifi/{certificates.version}/#files"
                in notices
            )
            (certifi_license,) = (
                file
                for file in certificates.files
                if file.parts[-2:] == ("licenses", "LICENSE")
            )
            assert (
                certificates.locate_file(certifi_license).read_text(encoding="utf-8")
                in notices
            )
            assert (payload / "_internal/docs/manual-de.html").is_file()
            assert (payload / "_internal/docs/manual-en.html").is_file()
            for language in ("de", "en"):
                changelog = payload / f"_internal/docs/changelog-{language}.html"
                assert f'<html lang="{language}">' in changelog.read_text(
                    encoding="utf-8"
                )
            stage = next(arg for arg in command if arg.startswith("--output-dir="))
            staging = Path(stage.split("=", 1)[1])
            assert staging.parent == output
            (staging / package.name).write_bytes(b"compiled setup")
            if build_fails:
                raise subprocess.CalledProcessError(2, command)
        else:
            assert command in [
                [sys.executable, str(root / "scripts" / script), "compile"]
                for script in ("translations.py", "rclone_translations.py")
            ]

    monkeypatch.setattr(packager.subprocess, "run", run)
    if build_fails:
        with pytest.raises(subprocess.CalledProcessError):
            packager.main()
        (work,) = (root / "target").glob("package-*")
        assert (work / "btClone" / "btClone.exe").is_file()
        assert (work / "build.incomplete").is_file()
        if existing_package:
            assert list(output.iterdir()) == [package]
            assert package.read_bytes() == previous
        else:
            assert not list(output.iterdir())
        return

    assert packager.main() == 0
    assert observed == ["2.3.4rc2", "2.3.4rc2"]
    assert list(output.iterdir()) == [package]
    assert package.read_bytes() == b"compiled setup"
    (work,) = (root / "target").glob("package-*")
    build = json.loads((work / "build-manifest.json").read_text(encoding="utf-8"))
    assert build["application_version"] == "2.3.4rc2"
    assert build["release_target"] == "2.3"
    assert build["installer_compiler"] == {
        "name": "Inno Setup",
        "path": str(compiler),
        "version": "7.1.1",
    }
    assert not (work / "btClone").exists()
    assert not (work / "build.incomplete").exists()
    evidence = json.loads((work / "package-evidence.json").read_text(encoding="utf-8"))
    assert evidence["installer"] == str(package)
    assert evidence["installer_bytes"] == package.stat().st_size
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    assert evidence["installer_sha256"] == digest
