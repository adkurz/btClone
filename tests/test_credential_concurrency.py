"""Six real peers must retain immutable values and leave no test credentials."""

import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import pywintypes
import win32cred

from btclone.domain.configuration import CredentialReference
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.process_tree import ProcessTree


def entries(namespace):
    try:
        return win32cred.CredEnumerate(namespace + "/*", 0)
    except pywintypes.error as error:
        if error.winerror != 1168:
            raise
        return []


@pytest.mark.integration
def test_real_concurrent_vault_cycles_keep_values_and_remove_owned_entries():
    namespace = "btClone-test-" + uuid4().hex
    peers = []
    try:
        for _ in range(6):
            process = subprocess.Popen(
                [
                    sys.executable,
                    str(Path(__file__).with_name("credential_vault_worker.py")),
                    namespace,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004,
            )
            try:
                tree = ProcessTree(process.pid)
            except Exception:
                process.kill()
                process.wait(timeout=5)
                raise
            peers.append((process, tree))
        for process, _ in peers:
            output, errors = process.communicate(timeout=45)
            assert process.returncode == 0, errors.decode("utf-8", "replace")
            assert json.loads(output) == {"completed": 100}
        assert not entries(namespace), "Owned vault entries survived verified deletion"
    finally:
        for process, tree in peers:
            tree.close()
            process.wait(timeout=5)
            if process.stdout:
                process.stdout.close()
            if process.stderr:
                process.stderr.close()
        # Failure cleanup is restricted to this run's newly allocated namespace.
        store = WindowsCredentialStore()
        for record in entries(namespace):
            prefix, kind, config_id, unlock, version, generation = record[
                "TargetName"
            ].split("/")
            assert (prefix, kind, unlock, version, record["UserName"]) == (
                namespace,
                "config",
                "unlock",
                "v1",
                "config-unlock",
            )
            store.delete(CredentialReference(config_id, generation, namespace))
