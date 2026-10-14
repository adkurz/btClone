"""Real configuration/remote package probes with disposable test namespaces."""

import argparse
import json
import os
import shutil
import subprocess
import threading
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.application.configurations import ConfigBindingService
from rclone_manager.application.remotes import RemoteService
from rclone_manager.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
)
from rclone_manager.domain.models import Language
from rclone_manager.infrastructure.config_repository import ConfigRepository
from rclone_manager.infrastructure.credentials import WindowsCredentialStore
from rclone_manager.infrastructure.dependencies import WindowsDependencies
from rclone_manager.infrastructure.paths import prepare_directory
from rclone_manager.infrastructure.settings import SqliteSettings

ROOT = Path(__file__).resolve().parents[1]


def verify(package: Path) -> Path:
    executable = package / "RcloneManager.exe"
    rclone = shutil.which("rclone.exe")
    if not executable.is_file() or rclone is None:
        raise ValueError("Built package and external rclone required")
    root = ROOT / "target" / f"phase3-package-{uuid4()}"
    root.parent.mkdir(exist_ok=True)
    prepare_directory(root)
    cancel = threading.Event()
    service = ConfigBindingService(
        ConfigRepository(root / "state"),
        WindowsCredentialStore(),
        cancel,
        root / "private",
        namespace=f"RcloneManager-test-{uuid4()}",
    )
    service.executable = WindowsDependencies(cancel).rclone(str(Path(rclone).resolve()))
    transactions = ConfigTransactions(service)
    evidence: dict[str, object] = {
        "rclone": service.executable.version,
        "package": str(package),
        "plaintext_starts": 0,
        "encrypted_starts": 0,
        "helper_rejection": False,
        "helper_cross_identity": False,
        "remote_metadata_probes": 0,
        "remote_identity_restarts": 0,
    }
    try:
        for mode in ConfigProtectionMode:
            view = transactions.create(
                None,
                ConfigSourceMode.MANAGED_PRIVATE,
                mode,
                "Disposable-phase3-package-secret-ä-29!"
                if mode == ConfigProtectionMode.ENCRYPTED
                else None,
            )
            password = view.binding.credential
            remotes = RemoteService(service)
            created = remotes.begin("package-local", "local", {}).remotes[0]
            remotes.begin(
                "package-crypt",
                "crypt",
                {
                    "remote": "package-local:" + str(root),
                    "password": "Disposable-package-crypt-password!",
                },
                acknowledge_crypt=True,
            )
            remotes.begin("package-alias", "alias", {"remote": "package-crypt:"})
            store = SqliteSettings(service.repository.directory)
            for language in (Language.ENGLISH, Language.GERMAN):
                store.save(
                    replace(
                        store.load(), selected=service.executable, language=language
                    )
                )
                result = subprocess.run(
                    [
                        str(executable),
                        "--verify-configuration",
                        str(service.repository.directory),
                    ],
                    capture_output=True,
                    timeout=40,
                )
                proof = json.loads(result.stdout)
                if (
                    result.returncode
                    or proof.get("state") != "ready"
                    or proof.get("protection") != mode.value
                    or mode == ConfigProtectionMode.PLAINTEXT
                    and proof.get("keyring_loaded") is not False
                ):
                    raise ValueError(f"Nonsecret configuration probe failed: {proof}")
                result = subprocess.run(
                    [
                        str(executable),
                        "--verify-remotes",
                        str(service.repository.directory),
                    ],
                    capture_output=True,
                    timeout=60,
                )
                remote_proof = json.loads(result.stdout)
                if (
                    result.returncode
                    or remote_proof.get("provider_count", 0) < 60
                    or remote_proof.get("remote_count") != 3
                    or remote_proof.get("crypt_count") != 1
                    or remote_proof.get("dependency_edges") != 2
                    or mode == ConfigProtectionMode.PLAINTEXT
                    and remote_proof.get("keyring_loaded") is not False
                ):
                    raise ValueError(
                        f"Nonsecret remote metadata probe failed: {remote_proof}"
                    )
                evidence["remote_metadata_probes"] = (
                    int(evidence["remote_metadata_probes"]) + 1
                )
                if (
                    next(
                        r for r in remotes.list() if r.name == "package-local"
                    ).remote_id
                    != created.remote_id
                ):
                    raise ValueError("Packaged restart changed the remote identity")
                evidence["remote_identity_restarts"] = (
                    int(evidence["remote_identity_restarts"]) + 1
                )
                for _ in range(2):
                    subprocess.run(
                        [
                            str(executable),
                            "--state-dir",
                            str(service.repository.directory),
                            "--smoke-seconds",
                            "2",
                        ],
                        check=True,
                        timeout=40,
                    )
                    records = [
                        json.loads(line)
                        for line in (service.repository.directory / "activity.jsonl")
                        .read_text(encoding="utf-8")
                        .splitlines()
                    ]
                    if (
                        records[-1]["code"] != "configuration"
                        or records[-1]["issue"] != "none"
                        or any(
                            record["code"] in {"error", "catalog"} for record in records
                        )
                    ):
                        raise ValueError("Packaged config startup failed")
                    key = "encrypted_starts" if password else "plaintext_starts"
                    evidence[key] = int(evidence[key]) + 1
            if password:
                arguments = [
                    str(executable),
                    "--config-password",
                    password.config_id,
                    password.config_id,
                    password.generation,
                    "none",
                    password.namespace,
                    str(service.repository.directory),
                ]
                result = subprocess.run(
                    arguments, capture_output=True, check=True, timeout=15
                )
                if (
                    result.stdout != "Disposable-phase3-package-secret-ä-29!\n".encode()
                    or result.stderr
                ):
                    raise ValueError("Packaged private helper delivery failed")
                imported = CredentialReference.new(str(uuid4()), service.namespace)
                service.repository.retain_reference(imported)
                service.secrets.store(imported, "Disposable-phase3-import-secret-ü-30!")
                changed = [
                    str(executable),
                    "--config-password",
                    password.config_id,
                    imported.config_id,
                    password.generation,
                    imported.generation,
                    password.namespace,
                    str(service.repository.directory),
                ]
                result = subprocess.run(
                    changed,
                    capture_output=True,
                    check=True,
                    timeout=15,
                    env={**os.environ, "RCLONE_PASSWORD_CHANGE": "1"},
                )
                if (
                    result.stdout != "Disposable-phase3-import-secret-ü-30!\n".encode()
                    or result.stderr
                ):
                    raise ValueError("Packaged cross-identity helper delivery failed")
                evidence["helper_cross_identity"] = True
                service.secrets.delete(password)
                result = subprocess.run(arguments, capture_output=True, timeout=15)
                if result.returncode == 0 or result.stdout:
                    raise ValueError("Packaged helper accepted deleted credential")
                evidence["helper_rejection"] = True
        for file in root.rglob("*"):
            if file.is_file() and any(
                secret in file.read_bytes()
                for secret in (
                    b"Disposable-phase3-package-secret",
                    b"Disposable-phase3-import-secret",
                )
            ):
                raise ValueError("Unlock password leaked to disk")
        destination = root / "package-config-evidence.json"
        destination.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        return destination
    finally:
        # Delete only this run's registered generations; preserve all fixture and
        # journal files/evidence, including on failure. No production entry access.
        for reference in service.repository.references():
            if reference.namespace != service.namespace:
                raise ValueError("Unexpected credential namespace")
            service.secrets.delete(reference)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    args = parser.parse_args()
    print(verify(args.package.absolute()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
