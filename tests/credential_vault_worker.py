"""One bounded peer for real concurrent vault read/write/delete regression."""

import json
import sys
from uuid import uuid4

from btclone.domain.configuration import CredentialReference
from btclone.infrastructure.credentials import WindowsCredentialStore


def run(namespace: str) -> None:
    store = WindowsCredentialStore()
    for _ in range(100):
        reference = CredentialReference.new(str(uuid4()), namespace)
        try:
            store.store(reference, "Disposable-concurrency-unlock!")
            assert store.retrieve(reference) == "Disposable-concurrency-unlock!"
        finally:
            store.delete(reference)
    print(json.dumps({"completed": 100}), flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
