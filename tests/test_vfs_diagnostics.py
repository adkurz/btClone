"""Unknown-state handling, bounded parsers and safe metadata action guards."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.application.vfs_diagnostics import diagnostics, forget_directories
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import WriteStatus
from btclone.domain.vfs_diagnostics import count, queue_entries


def entry(**kwargs):
    return {
        "name": "private/file.txt",
        "size": 12,
        "tries": 1,
        "expiry": -1.5,
        "uploading": False,
        **kwargs,
    }


@pytest.mark.parametrize(
    "values",
    [
        None,
        "bad",
        {},
        [None],
        [entry(size=True)],
        [entry(size=-1)],
        [entry(tries=-1)],
        [entry(expiry=float("nan"))],
        [entry(expiry=True)],
        [entry(expiry=float("inf"))],
        [entry(uploading=1)],
        [entry(name="")],
        [entry(name="line\n")],
        [entry(name="x" * 4097)],
        [{}] * 4097,
    ],
    ids=[
        "none",
        "str",
        "dict",
        "item",
        "bool-size",
        "negative-size",
        "tries",
        "nan",
        "bool-expiry",
        "inf",
        "uploading",
        "empty",
        "newline",
        "long",
        "many",
    ],
)
def test_malformed_queue_not_empty(values):
    if values is None:
        assert queue_entries({}) is None
    else:
        with pytest.raises(OperationError):
            queue_entries({"queue": values})


def test_measured_queue_preserves_actual_values():
    assert queue_entries({"queue": []}) == ()
    found = queue_entries({"queue": [entry()]})[0]
    assert found.name == "private/file.txt" and found.size == 12
    assert found.expiry == -1.5 and found.tries == 1 and not found.uploading
    for bad in (True, -1, 2**63, 1.0, "0", None):
        assert count(bad) is None
    assert count(0) == 0


@pytest.fixture
def service():
    process = MagicMock()
    process.allow_webdav_command = False
    process.alive.return_value = True
    process.remote = "local:C:/fixture"
    replies = {
        "rc/list": {
            "commands": [
                {"Path": path}
                for path in (
                    "vfs/queue",
                    "vfs/stats",
                    "operations/fsinfo",
                    "vfs/forget",
                )
            ]
        },
        "vfs/queue": {"queue": [entry()]},
        "vfs/stats": {"diskCache": {"bytesUsed": 12, "files": 1, "outOfSpace": False}},
        "operations/fsinfo": {
            "Features": {"Copy": True, "Move": False, "untrusted": "private canary"}
        },
        "vfs/forget": {"forgotten": []},
    }
    process.call.side_effect = lambda route, values=None: replies[route]
    service = SimpleNamespace(
        processes={"fixture": process},
        inspect=MagicMock(
            return_value=SimpleNamespace(
                ready=True, writes=WriteStatus(0, 0, 0, 0, False)
            )
        ),
    )
    service.replies = replies
    return service


def test_observation_uses_exact_live_process_and_whitelist(service):
    result = diagnostics(service, "fixture")
    assert result.issue == Issue.NONE and result.checked_at
    assert (
        result.bytes_used == 12 and result.files == 1 and result.out_of_space is False
    )
    assert result.features == (("Copy", True), ("Move", False))
    assert len(result.queue) == 1 and "canary" not in repr(result)
    assert forget_directories(service, "fixture", confirmed=True).queue == result.queue
    with pytest.raises(OperationError):
        forget_directories(service, "fixture")


def test_changed_mount_config_cannot_trigger_a_new_token_command(service, monkeypatch):
    process = service.processes["fixture"]
    process.allow_webdav_command = True
    process.context.binding.path = "C:/fixture.conf"
    process.live_configuration.binding.observation = object()
    monkeypatch.setattr(
        "btclone.application.vfs_diagnostics.observe", lambda _: object()
    )
    result = diagnostics(service, "fixture")
    assert result.issue == Issue.CONFIG_CONFLICT
    assert result.features is None and result.queue
    assert all(
        call.args[0] != "operations/fsinfo" for call in process.call.call_args_list
    )


@pytest.mark.parametrize(
    "route,value",
    [
        ("rc/list", {}),
        ("rc/list", {"commands": "bad"}),
        ("rc/list", {"commands": [{"Path": 1}]}),
        ("rc/list", {"commands": [{}] * 2049}),
        ("vfs/stats", {"diskCache": "bad"}),
        ("operations/fsinfo", {"Features": "bad"}),
    ],
)
def test_unknown_or_malformed_api_honest(service, route, value):
    service.replies[route] = value
    assert diagnostics(service, "fixture").issue == Issue.RC


def test_unsupported_and_cache_off_do_not_claim_zero(service):
    service.replies["rc/list"] = {"commands": []}
    observed = diagnostics(service, "fixture")
    assert (
        observed.queue is None
        and observed.bytes_used is None
        and observed.features is None
    )
    with pytest.raises(OperationError, match="remote_unsupported"):
        forget_directories(service, "fixture", confirmed=True)
    service.replies["rc/list"] = {
        "commands": [{"Path": "vfs/queue"}, {"Path": "vfs/stats"}]
    }
    service.replies["vfs/queue"] = {}
    service.replies["vfs/stats"] = {}
    assert diagnostics(service, "fixture").queue is None


def test_unknown_failure_and_no_process_never_forget(service):
    for values in (
        WriteStatus(),
        WriteStatus(1, 0, 0, 0, False),
        WriteStatus(0, 0, 1, 0, False),
    ):
        service.inspect.return_value.writes = values
        with pytest.raises(OperationError, match="mount_writes"):
            forget_directories(service, "fixture", confirmed=True)
    service.inspect.return_value.writes = WriteStatus(0, 0, 0, 0, False)
    service.replies["vfs/forget"] = {}
    with pytest.raises(OperationError, match="rc"):
        forget_directories(service, "fixture", confirmed=True)
    service.processes["fixture"].call.side_effect = OperationError(Issue.TIMEOUT)
    assert diagnostics(service, "fixture").issue == Issue.TIMEOUT
    service.processes["fixture"].alive.return_value = False
    with pytest.raises(OperationError, match="mount_busy"):
        diagnostics(service, "fixture")
    service.processes.clear()
    with pytest.raises(OperationError, match="mount_busy"):
        diagnostics(service, "fixture")
