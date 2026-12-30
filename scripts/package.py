"""Build the Windows setup from PyInstaller onedir."""

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid
import zipfile
from importlib.metadata import distributions
from importlib.metadata import version as distribution_version
from pathlib import Path, PurePosixPath

from build_documentation import BUNDLED_DOCUMENTS, build_documentation
from package_notices import write_third_party_notices
from package_resources import trim_runtime_resources
from PyInstaller.archive.readers import pkg_archive_contents
from versioning import project_version, write_windows_version

from installer import compile_setup, compiler_version, find_compiler

ROOT = Path(__file__).resolve().parents[1]


def prepare_output(output: Path) -> None:
    """Allow a shared output directory without following symlinks or junctions."""
    if not output.is_absolute():
        raise ValueError("Build output must be absolute")
    for path in (*output.parents, output):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked build output is forbidden")
    output.mkdir(parents=True, exist_ok=True)


REQUIRED_LOCALE_RESOURCES = (
    "de/LC_MESSAGES/btclone.mo",
    "de/LC_MESSAGES/rclone_options.mo",
    "en/LC_MESSAGES/rclone_options.mo",
    "rclone_options.LICENSE.txt",
)
REQUIRED_PACKAGE_DOCUMENTS = (
    "SCHEDULING.md",
    *(f"_internal/docs/{name}.html" for name, _ in BUNDLED_DOCUMENTS),
    "THIRD_PARTY_NOTICES.txt",
    "PYTHON_LICENSE.txt",
)
# AsyncSSH 2.25 registers these modules via importlib during package import.
# Even a probe restricted to a few host-key types needs the entire registration.
ASYNCSSH_REGISTRATION_MODULES = (
    "asyncssh.sk_eddsa",
    "asyncssh.sk_ecdsa",
    "asyncssh.eddsa",
    "asyncssh.ecdsa",
    "asyncssh.rsa",
    "asyncssh.dsa",
    "asyncssh.kex_dh",
    "asyncssh.kex_rsa",
)


def locale_resources() -> tuple[str, ...]:
    root = ROOT / "src/btclone/resources/locale"
    discovered = {
        path.with_suffix(".mo").relative_to(root).as_posix()
        for domain in ("btclone", "rclone_options")
        for suffix in (".po", ".mo")
        for path in root.glob(f"*/LC_MESSAGES/{domain}{suffix}")
        if path.is_file()
    }
    return tuple(sorted(discovered.union(REQUIRED_LOCALE_RESOURCES)))


def build_command(output: Path, work: Path) -> list[str]:
    """Use the locked interpreter, explicit onedir layout and no UPX/elevation."""
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onedir",
        "--windowed",
        "--noupx",
        "--contents-directory=_internal",
        "--name=btClone",
        f"--version-file={work / 'windows_version_info.txt'}",
        f"--distpath={output}",
        f"--workpath={work / 'work'}",
        f"--specpath={work}",
        f"--paths={ROOT / 'src'}",
        "--exclude-module=paramiko",
        # Paramiko installs bcrypt for tests. The host-key probe never decrypts
        # private keys, so omit this optional AsyncSSH extra from the installer.
        "--exclude-module=bcrypt",
        *(f"--hidden-import={name}" for name in ASYNCSSH_REGISTRATION_MODULES),
        "--hidden-import=keyring.backends.Windows",
        "--hidden-import=win32cred",
        # pywintypes imports this dynamically when returning file timestamps;
        # the module graph cannot infer C-extension imports from held file APIs.
        "--hidden-import=win32timezone",
        "--copy-metadata=keyring",
        # The upstream keyring hook collects every backend. Keep only Windows
        # and keyring's required internal fail backend (which raises errors).
        "--exclude-module=keyring.backends.null",
        "--exclude-module=keyring.backends.chainer",
        "--exclude-module=keyring.backends.macOS",
        "--exclude-module=keyring.backends.kwallet",
        "--exclude-module=keyring.backends.libsecret",
        "--exclude-module=keyring.backends.SecretService",
        # PyInstaller's Babel hook collects the CLDR data. Trim it, along with
        # wxPython's extra data, after validating the fresh onedir layout.
        "--collect-data=wx",
        "--collect-data=tzdata",
        *(
            f"--add-data={ROOT / 'src/btclone/resources/locale' / resource}:"
            + str(
                PurePosixPath("btclone/resources/locale")
                / PurePosixPath(resource).parent
            )
            for resource in locale_resources()
        ),
        str(ROOT / "src/btclone/__main__.py"),
    ]


def check_artifact(
    directory: Path,
    *,
    resources: tuple[str, ...] = REQUIRED_LOCALE_RESOURCES,
    require_documents: bool = True,
) -> dict[str, int]:
    """Check the assembled application's structure and required files."""
    for parent in (directory, *directory.parents):
        if parent.is_symlink() or parent.is_junction():
            raise ValueError(f"Linked distribution directory: {parent}")
    files = tuple(directory.rglob("*"))
    for file in files:
        name = file.name.casefold()
        relative = file.relative_to(directory)
        if file.is_symlink() or file.is_junction():
            raise ValueError(f"Linked distribution payload: {file}")
        if (
            name == "rclone.exe"
            or name.startswith(("rclone-", "winfsp"))
            or file.suffix.casefold() in {".msi", ".sqlite3", ".conf"}
            or (
                file.suffix.casefold() == ".zip"
                and relative != Path("_internal/base_library.zip")
            )
            or "tests" in (part.casefold() for part in relative.parts)
            or contains_paramiko(relative.parts)
        ):
            raise ValueError(f"Forbidden distribution payload: {file}")
    required = (
        directory / "btClone.exe",
        *(
            directory / "_internal/btclone/resources/locale" / name
            for name in resources
        ),
        directory / "_internal/python315.dll",
        directory / "_internal/base_library.zip",
        directory / "_internal/win32/win32cred.pyd",
        directory / "_internal/wx/_core.cp315-win_amd64.pyd",
        directory / "_internal/wx/locale/de/LC_MESSAGES/wxstd.mo",
        directory / "_internal/babel/global.dat",
        *(
            directory / f"_internal/babel/locale-data/{code}.dat"
            for code in ("root", "en", "de")
        ),
    )
    if not all(file.is_file() for file in required):
        raise ValueError("Missing executable, onedir runtime or language resource")
    if require_documents and not all(
        (directory / name).is_file() for name in REQUIRED_PACKAGE_DOCUMENTS
    ):
        raise ValueError("Missing package documentation or license notices")
    # The sole allowed ZIP contains stdlib bytecode, never vendor payloads.
    with zipfile.ZipFile(directory / "_internal/base_library.zip") as archive:
        for member in archive.infolist():
            # ZipInfo.filename normalizes Windows backslashes on read; inspect
            # the original header name so unsafe separators cannot be hidden.
            path = PurePosixPath(member.orig_filename)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in member.orig_filename
                or path.suffix != ".pyc"
                or "tests" in (part.casefold() for part in path.parts)
                or contains_paramiko(path.parts)
            ):
                raise ValueError(f"Forbidden runtime ZIP member: {member.filename}")
    # Pure Python modules live inside the executable, outside the onedir tree.
    archive = pkg_archive_contents(str(directory / "btClone.exe"))
    for member in archive:
        if contains_paramiko(PurePosixPath(member.replace("\\", "/")).parts):
            raise ValueError(f"Forbidden frozen module or payload: {member}")
    missing = {"asyncssh", *ASYNCSSH_REGISTRATION_MODULES}.difference(archive)
    if missing:
        raise ValueError(
            f"Missing AsyncSSH modules in the frozen runtime: {sorted(missing)}"
        )
    return {"files": sum(file.is_file() for file in files)}


def contains_paramiko(parts: tuple[str, ...]) -> bool:
    """Recognize the test package, module names and distribution metadata."""
    return any(
        part.casefold().partition(".")[0].partition("-")[0] == "paramiko"
        for part in parts
    )


def smoke_catalog_recovery(directory: Path, work: Path) -> int:
    """Exercise real fallback in this new build, restoring its catalog on failure.

    Called only while the fresh output retains build.incomplete. Corrupt/missing
    resources are confined to that build; source and earlier builds are untouched.
    """
    catalog = directory / "_internal/btclone/resources/locale/de/LC_MESSAGES/btclone.mo"
    original = catalog.read_bytes()
    completed = 0
    try:
        for index, content in enumerate((b"", struct.pack("<2I", 0x950412DE, 0), None)):
            if content is None:
                catalog.unlink()
            else:
                catalog.write_bytes(content)
            state = work / f"catalog recovery {index} ä"
            subprocess.run(
                [
                    str(directory / "btClone.exe"),
                    "--state-dir",
                    str(state),
                    "--language",
                    "de",
                    "--smoke-seconds",
                    "2",
                ],
                cwd=work,
                check=True,
                timeout=30,
            )
            records = [
                json.loads(line)
                for line in (state / "activity.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]
            if (
                sum(item["code"] == "catalog" for item in records) != 1
                or not any(item["code"] == "discovery" for item in records)
                or any(item["code"] == "error" for item in records)
            ):
                raise ValueError("Packaged English catalog recovery failed")
            completed += 1
    finally:
        catalog.write_bytes(original)
    return completed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--check-only", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--portable-only", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--inno-compiler", type=Path, help="Absolute path to Inno Setup 7 ISCC.exe"
    )
    args = parser.parse_args()
    if args.portable_only:
        parser.error(
            "Portable ZIP builds are temporarily disabled. "
            "Run without --portable-only to build the Windows installer."
        )
    if args.check_only:
        if (args.check_only.parent / "build.incomplete").exists():
            raise ValueError("Incomplete build is not a deliverable")
        print(check_artifact(args.check_only))
        return 0
    if os.name != "nt" or sys.maxsize <= 2**32:
        raise ValueError("Packaging requires Windows x64")
    version = project_version(ROOT)
    release_target = f"{version.major}.{version.minor}"
    compiler = find_compiler(args.inno_compiler)
    compiler_info = {
        "name": "Inno Setup",
        "path": str(compiler),
        "version": compiler_version(compiler),
    }
    output = args.output_dir.absolute()
    prepare_output(output)
    destination = output / f"btClone-{version}-setup-windows-x64.exe"
    if destination.is_symlink() or destination.is_junction():
        raise ValueError(f"Linked package destination: {destination}")
    target = ROOT / "target"
    prepare_output(target)
    work = target / f"package-{uuid.uuid4().hex}"
    work.mkdir()
    marker = work / "build.incomplete"
    marker.write_text("Build not yet verified\n", encoding="utf-8")
    write_windows_version(work / "windows_version_info.txt", version)
    for script in ("translations.py", "rclone_translations.py"):
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / script), "compile"],
            cwd=ROOT,
            check=True,
            timeout=60,
        )
    subprocess.run(build_command(work, work), cwd=ROOT, check=True, timeout=1200)
    directory = work / "btClone"
    resources = locale_resources()
    check_artifact(directory, resources=resources, require_documents=False)
    trim_runtime_resources(directory / "_internal", resources)
    manifest = {
        "application": "btClone",
        "application_version": str(version),
        "release_target": release_target,
        "packager": {
            "name": "PyInstaller",
            "version": distribution_version("PyInstaller"),
            "mode": "onedir",
            "contents_directory": "_internal",
        },
        "python": sys.version,
        "lock_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "external_dependencies_bundled": False,
        "installer_compiler": compiler_info,
        "build_environment": {
            distribution.metadata["Name"]: distribution.version
            for distribution in distributions()
        },
    }
    (work / "build-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    write_third_party_notices(directory / "THIRD_PARTY_NOTICES.txt", distributions())
    shutil.copyfile(
        Path(sys.base_prefix) / "LICENSE.txt", directory / "PYTHON_LICENSE.txt"
    )
    shutil.copyfile(ROOT / "docs/SCHEDULING.md", directory / "SCHEDULING.md")
    build_documentation(ROOT / "docs", directory / "_internal/docs")
    evidence = check_artifact(directory, resources=resources)
    evidence["payload_bytes"] = sum(
        path.stat().st_size for path in directory.rglob("*") if path.is_file()
    )
    evidence["smoke_runs"] = 0
    evidence["catalog_recovery_smoke_runs"] = 0
    if args.smoke:
        for language in ("en",):
            state = work / f"package smoke {language} ä"
            subprocess.run(
                [
                    str(directory / "btClone.exe"),
                    "--state-dir",
                    str(state),
                    "--language",
                    language,
                    "--smoke-seconds",
                    "2",
                ],
                cwd=work,
                check=True,
                timeout=30,
            )
            with (state / "activity.jsonl").open(encoding="utf-8") as stream:
                records = [json.loads(line) for line in stream]
            if not any(item["code"] == "discovery" for item in records) or any(
                item["code"] in {"error", "catalog"} for item in records
            ):
                raise ValueError("Packaged discovery or translation smoke failed")
            evidence["smoke_runs"] += 1
        evidence["catalog_recovery_smoke_runs"] = smoke_catalog_recovery(
            directory, work
        )
        from verify_ssh_host_key_package import verify as verify_ssh

        evidence["ssh_host_key_smoke_evidence"] = str(verify_ssh(directory))
        from verify_config_package import verify

        config_evidence = verify(directory)
        evidence["config_smoke_evidence"] = str(config_evidence)
        from verify_desktop_package import verify as verify_desktop

        evidence["desktop_smoke_evidence"] = str(verify_desktop(directory))
        from verify_transfer_package import verify as verify_transfers

        evidence["transfer_smoke_evidence"] = str(verify_transfers(directory))
        from verify_scheduling_package import verify as verify_schedules

        evidence["schedule_smoke_evidence"] = str(verify_schedules(directory))
    evidence_path = work / "package-evidence.json"
    # Stage on the destination volume so the previous build stays intact until the
    # verified replacement is ready to publish atomically.
    with tempfile.TemporaryDirectory(prefix=".package-", dir=output) as staging:
        staged = Path(staging) / destination.name
        artifact = compile_setup(
            compiler, ROOT / "installer/btClone.iss", directory, staged, version
        )
        with artifact.open("rb") as stream:
            evidence["installer_sha256"] = hashlib.file_digest(
                stream, "sha256"
            ).hexdigest()
        evidence["installer_bytes"] = artifact.stat().st_size
        evidence["installer"] = str(destination)
        evidence_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        if directory.resolve() != directory or not directory.is_relative_to(target):
            raise ValueError(f"Unexpected build cleanup path: {directory}")
        artifact.replace(destination)
    shutil.rmtree(directory)
    marker.unlink()
    print(destination)
    print(f"Build evidence: {evidence_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
