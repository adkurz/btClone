"""Build a PyInstaller onedir application; never overwrite an existing build."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import struct
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from portable import create as create_portable
from portable import seal
from portable import verify as verify_portable
from rclone_policy import load_policy
from versioning import project_version, write_windows_version

ROOT = Path(__file__).resolve().parents[1]


def prepare_output(output: Path) -> None:
    """Reserve a fresh destination, retaining incomplete builds for inspection."""
    if not output.is_absolute():
        raise ValueError("Build output must be absolute")
    for path in (*output.parents, output):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked build output is forbidden")
    output.mkdir(parents=True, exist_ok=False)
    (output / "build.incomplete").write_text(
        "Build not yet verified\n", encoding="utf-8"
    )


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
        # Reviewed artifact tooling is for local fixtures only. The application
        # detects/selects existing dependencies and never downloads or installs.
        "--exclude-module=btclone.infrastructure.download",
        "--exclude-module=btclone.infrastructure.archives",
        "--exclude-module=btclone.infrastructure.manifest",
        "--exclude-module=btclone.infrastructure.installer_trust",
        "--exclude-module=btclone.infrastructure.windows_trust",
        "--exclude-module=btclone.trust_helper",
        "--collect-data=babel",
        "--collect-data=wx",
        "--collect-data=tzdata",
        f"--add-data={ROOT / 'src/btclone/resources/locale/de/LC_MESSAGES/btclone.mo'}:btclone/resources/locale/de/LC_MESSAGES",
        str(ROOT / "src/btclone/__main__.py"),
    ]


def check_artifact(
    directory: Path, *, require_manifest: bool = False
) -> dict[str, int]:
    """Check resources during assembly; completed delivery also needs its manifest."""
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
        ):
            raise ValueError(f"Forbidden distribution payload: {file}")
    required = (
        directory / "btClone.exe",
        directory / "_internal/btclone/resources/locale/de/LC_MESSAGES/btclone.mo",
        directory / "_internal/python315.dll",
        directory / "_internal/base_library.zip",
        directory / "_internal/win32/win32cred.pyd",
        directory / "_internal/wx/_core.cp315-win_amd64.pyd",
        directory / "compatibility/rclone.json",
    )
    if not all(file.is_file() for file in required):
        raise ValueError("Missing executable, onedir runtime or German resource")
    policy = directory / "compatibility/rclone.json"
    load_policy(policy)
    manifest = directory / "build-manifest.json"
    if require_manifest and not manifest.is_file():
        raise ValueError("Missing compatibility build manifest")
    if manifest.exists():
        recorded = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(recorded, dict) or recorded.get("rclone_compatibility") != {
            "path": "compatibility/rclone.json",
            "sha256": hashlib.sha256(policy.read_bytes()).hexdigest(),
        }:
            raise ValueError("Compatibility policy does not match the build manifest")
        if recorded.get("phase", 0) >= 8:
            verify_portable(directory)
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
            ):
                raise ValueError(f"Forbidden runtime ZIP member: {member.filename}")
    return {"files": sum(file.is_file() for file in files)}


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
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist/phase1")
    args = parser.parse_args()
    if args.check_only:
        if (args.check_only.parent / "build.incomplete").exists():
            raise ValueError("Incomplete build is not a deliverable")
        print(check_artifact(args.check_only, require_manifest=True))
        return 0
    if os.name != "nt" or sys.maxsize <= 2**32:
        raise ValueError("Packaging requires Windows x64")
    load_policy(ROOT / "compatibility/rclone.json", evidence_root=ROOT)
    version = project_version(ROOT)
    release_target = f"{version.major}.{version.minor}"
    output = args.output_dir.absolute()
    prepare_output(output)
    work = ROOT / "target" / f"package-{uuid.uuid4().hex}"
    work.mkdir(parents=True)
    write_windows_version(work / "windows_version_info.txt", version)
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/translations.py"), "compile"],
        cwd=ROOT,
        check=True,
        timeout=60,
    )
    subprocess.run(build_command(output, work), cwd=ROOT, check=True, timeout=1200)
    directory = output / "btClone"
    (directory / "compatibility").mkdir()
    shutil.copyfile(
        ROOT / "compatibility/rclone.json", directory / "compatibility/rclone.json"
    )
    check_artifact(directory)
    manifest = {
        "application": "btClone",
        "application_version": str(version),
        "phase": 10,
        "release_target": release_target,
        "release_acceptance": "pending",
        "packager": {
            "name": "PyInstaller",
            "version": importlib.metadata.version("PyInstaller"),
            "mode": "onedir",
            "contents_directory": "_internal",
        },
        "python": sys.version,
        "lock_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "external_dependencies_bundled": False,
        "rclone_compatibility": {
            "path": "compatibility/rclone.json",
            "sha256": hashlib.sha256(
                (directory / "compatibility/rclone.json").read_bytes()
            ).hexdigest(),
        },
        "build_environment": {
            distribution.metadata["Name"]: distribution.version
            for distribution in importlib.metadata.distributions()
        },
        "note": "Build environment includes quality tools; the SBOM describes that environment, not only shipped modules.",
    }
    (directory / "build-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    subprocess.run(
        [
            str(Path(sys.executable).with_name("cyclonedx-py.exe")),
            "environment",
            "--gather-license-texts",
            "--output-reproducible",
            "-o",
            str(directory / "build-environment-sbom.json"),
        ],
        check=True,
        cwd=ROOT,
        timeout=120,
    )
    notices = [
        "Build-environment notices include development tools as well as runtime dependencies. See the SBOM for package identities."
    ]
    for distribution in sorted(
        importlib.metadata.distributions(),
        key=lambda item: item.metadata["Name"].casefold(),
    ):
        name = distribution.metadata["Name"]
        notices.append(
            f"{name} {distribution.version}: {distribution.metadata.get('License-Expression') or distribution.metadata.get('License') or 'See SBOM and upstream distribution'}"
        )
        for file in distribution.files or ():
            if "license" in file.name.casefold() or "copying" in file.name.casefold():
                source = Path(distribution.locate_file(file))
                if source.is_file() and source.stat().st_size < 1024 * 1024:
                    notices.append(source.read_text(encoding="utf-8", errors="replace"))
    (directory / "THIRD_PARTY_NOTICES.txt").write_text(
        "\n\n".join(notices), encoding="utf-8"
    )
    shutil.copyfile(
        Path(sys.base_prefix) / "LICENSE.txt", directory / "PYTHON_LICENSE.txt"
    )
    shutil.copyfile(
        ROOT / "docs/PORTABLE_README.txt", directory / "PORTABLE_README.txt"
    )
    shutil.copyfile(ROOT / "docs/SCHEDULING.md", directory / "SCHEDULING.md")
    seal(directory, release_target=release_target)
    evidence = check_artifact(directory, require_manifest=True)
    evidence["smoke_runs"] = 0
    evidence["catalog_recovery_smoke_runs"] = 0
    if args.smoke:
        for language in ("en", "de"):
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
        from verify_config_package import verify

        config_evidence = verify(directory)
        evidence["config_smoke_evidence"] = str(config_evidence)
        from verify_desktop_package import verify as verify_desktop

        evidence["desktop_smoke_evidence"] = str(verify_desktop(directory))
        from verify_transfer_package import verify as verify_transfers

        evidence["transfer_smoke_evidence"] = str(verify_transfers(directory))
        from verify_scheduling_package import verify as verify_schedules

        evidence["schedule_smoke_evidence"] = str(verify_schedules(directory))
    evidence["portable_zip"] = str(
        create_portable(
            directory,
            output / f"btClone-{version}-windows-x64.zip",
        )
    )
    (output / "package-evidence.json").write_text(
        json.dumps(evidence, indent=2), encoding="utf-8"
    )
    (output / "build.incomplete").unlink()
    print(directory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
