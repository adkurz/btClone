"""Held hash reuse must never survive ownership, cancellation or file changes."""

import contextvars
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from btclone.application.remote_operations import verified_operation
from btclone.domain.models import Issue, OperationError, State
from btclone.infrastructure import executable_lease as leases
from btclone.infrastructure.dependencies import fingerprint


@pytest.fixture
def measured_lease(monkeypatch, tmp_path):
    events = []

    @contextmanager
    def held(path):
        events.append(("open", path))
        try:
            yield
        finally:
            events.append(("close", path))

    def measured(path, cancel):
        events.append(("hash", path))
        return "a" * 64, "identity"

    monkeypatch.setattr(leases, "held_file", held)
    monkeypatch.setattr(leases.dependencies, "fingerprint", measured)
    return tmp_path / "selected.exe", threading.Event(), events


def test_nested_calls_share_only_the_open_handle(measured_lease):
    path, cancel, events = measured_lease
    with leases.executable_lease(path, "a" * 64, cancel):
        with leases.executable_lease(path, "a" * 64, cancel) as selected:
            assert selected == path
        assert events == [("open", path), ("hash", path)]
    with leases.executable_lease(path, "a" * 64, cancel):
        pass
    assert events == [(kind, path) for kind in ("open", "hash", "close") * 2]


@pytest.mark.parametrize("fault", ["hash", "body", "cancel"])
def test_failure_releases_handle_and_never_authorizes_next_call(measured_lease, fault):
    path, cancel, events = measured_lease
    with (
        pytest.raises(ValueError if fault == "body" else OperationError),
        leases.executable_lease(path, ("b" if fault == "hash" else "a") * 64, cancel),
    ):
        if fault == "body":
            raise ValueError("test-only failure")
        cancel.set()
        with leases.executable_lease(path, "a" * 64, cancel):
            pytest.fail("Cancellation must prevent nested reuse")
    cancel.clear()
    with leases.executable_lease(path, "a" * 64, cancel):
        pass
    assert [kind for kind, _ in events] == ["open", "hash", "close"] * 2


def test_other_path_or_hash_requires_its_own_validation(measured_lease):
    path, cancel, events = measured_lease
    other = path.with_name("other.exe")
    with leases.executable_lease(path, "a" * 64, cancel):
        with leases.executable_lease(other, "a" * 64, cancel):
            pass
        with (
            pytest.raises(OperationError) as error,
            leases.executable_lease(path, "b" * 64, cancel),
        ):
            pytest.fail("A different expected hash must be checked")
        assert error.value.issue == Issue.CHANGED
        with leases.executable_lease(path, "a" * 64, cancel):
            pass
    assert [p for kind, p in events if kind == "hash"] == [path, other, path]


@pytest.mark.parametrize("expired", [False, True])
def test_copied_context_cannot_reuse_other_thread_or_expired_handle(
    measured_lease, expired
):
    path, cancel, events = measured_lease

    def nested():
        with leases.executable_lease(path, "a" * 64, cancel):
            pass

    with leases.executable_lease(path, "a" * 64, cancel):
        copied = contextvars.copy_context()
        if not expired:
            with ThreadPoolExecutor(max_workers=1) as worker:
                worker.submit(copied.run, nested).result(timeout=2)
    if expired:
        copied.run(nested)
    assert sum(kind == "hash" for kind, _ in events) == 2
    assert sum(kind == "close" for kind, _ in events) == 2


@pytest.mark.parametrize("state", [None, State.INVALID])
def test_worker_operation_refuses_unavailable_selection_without_opening_file(
    measured_lease, state
):
    _, cancel, events = measured_lease
    target = SimpleNamespace(
        service=SimpleNamespace(
            executable=None if state is None else SimpleNamespace(state=state),
            cancel=cancel,
        )
    )

    @verified_operation
    def operation(service):
        pytest.fail("Unavailable selections must not enter the operation")

    with pytest.raises(OperationError) as failure:
        operation(target)
    assert failure.value.issue == Issue.CHECK_FAILED
    assert not events


def test_worker_releases_before_next_question_or_save(measured_lease):
    path, cancel, events = measured_lease
    target = SimpleNamespace(
        service=SimpleNamespace(
            executable=SimpleNamespace(
                state=State.READY, path=str(path), sha256="a" * 64
            ),
            cancel=cancel,
        )
    )

    @verified_operation
    def operation(service):
        with leases.executable_lease(path, "a" * 64, cancel):
            return "next question"

    assert operation(target) == "next question"
    assert events == [(kind, path) for kind in ("open", "hash", "close")]
    assert operation(target) == "next question"
    assert events == [(kind, path) for kind in ("open", "hash", "close") * 2]


@pytest.mark.integration
def test_real_handle_blocks_writes_and_detects_changes_after_release(workspace):
    workspace.mkdir()
    path = workspace / "owned-fixture.exe"
    path.write_bytes(b"original disposable executable fixture")
    cancel = threading.Event()
    original, _ = fingerprint(path, cancel)
    with (
        leases.executable_lease(path, original, cancel),
        leases.executable_lease(path, original, cancel),
    ):
        with pytest.raises(OSError):
            path.write_bytes(b"must not overwrite held file")
        with pytest.raises(OSError):
            path.rename(path.with_suffix(".moved"))
    path.write_bytes(b"external replacement after operation")
    with (
        pytest.raises(OperationError) as failure,
        leases.executable_lease(path, original, cancel),
    ):
        pytest.fail("A released lease must not hide a changed executable")
    assert failure.value.issue == Issue.CHANGED
    assert path.read_bytes() == b"external replacement after operation"
