import struct
import threading

import pytest

from btclone.domain.models import Issue, OperationError, State
from btclone.infrastructure import dependencies


@pytest.mark.parametrize(
    "offset,signature", [(0, b"PE\0\0"), (1024 * 1024 + 1, b"PE\0\0"), (64, b"BAD!")]
)
def test_pe_header_bounds_and_signature(tmp_path, offset, signature):
    payload = bytearray(128)
    payload[:2] = b"MZ"
    struct.pack_into("<I", payload, 60, offset)
    payload[64:68] = signature
    file = tmp_path / "program.exe"
    file.write_bytes(payload)
    with pytest.raises(OperationError):
        dependencies.pe_architecture(file)


def test_oversized_fingerprint_refused(tmp_path):
    file = tmp_path / "huge.exe"
    with file.open("wb") as stream:
        stream.truncate(256 * 1024 * 1024 + 1)
    with pytest.raises(OperationError) as error:
        dependencies.fingerprint(file, threading.Event())
    assert error.value.issue == Issue.PATH


@pytest.mark.parametrize(
    "output", [b"rclone v1.0.0\nos/type: linux\nos/arch: amd64", b"\xff"]
)
def test_untrusted_version_output(monkeypatch, external_rclone, output):
    monkeypatch.setattr(dependencies, "run_probe", lambda *args: output)
    result = dependencies.WindowsDependencies(threading.Event()).rclone(external_rclone)
    assert result.state == State.INVALID


def test_replaced_executable_detection(monkeypatch, external_rclone):
    seen = 0

    def fingerprint(*args):
        nonlocal seen
        seen += 1
        return str(seen), "identity"

    monkeypatch.setattr(dependencies, "fingerprint", fingerprint)
    assert (
        dependencies.WindowsDependencies(threading.Event())
        .rclone(external_rclone)
        .issue
        == Issue.CHANGED
    )


def test_candidate_bound_and_cancellation(tmp_path, monkeypatch):
    monkeypatch.setattr(dependencies, "rclone_locations", lambda cancel: ())
    directories = []
    for index in range(20):
        directory = tmp_path / str(index)
        directory.mkdir()
        (directory / "rclone.exe").write_bytes(b"test-only")
        directories.append(str(directory))
    monkeypatch.setattr(
        dependencies, "current_search_path", lambda: ";".join(directories)
    )
    cancel = threading.Event()
    probe = dependencies.WindowsDependencies(cancel)
    assert len(probe.candidates()) == 16
    cancel.set()
    assert probe.candidates() == ()
