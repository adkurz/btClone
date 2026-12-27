"""Path identity, bounded picker history and hostile directory responses."""

from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from btclone.application import remote_browsing as browsing
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    Observation,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_directory import (
    Direction,
    Directory,
    Navigation,
    checked_path,
    child,
    parent,
)
from btclone.domain.remotes import Provider


def test_relative_and_absolute_roots():
    assert checked_path("/folder/") == "folder"
    assert checked_path("/folder/", absolute=True) == "/folder"
    assert parent(child("/", "folder")) == "/"
    assert parent(child("", "folder")) == ""
    assert child("É", "中") == "É/中"
    for path in ("//other", "x:y", "a\\b", "a/../b", "x//y", ".", "\x01"):
        with pytest.raises(OperationError):
            checked_path(path)
    assert child("x" * 32768, "new") == "x" * 32768 + "/new"


def test_navigation_replaces_future_and_restores_selection():
    nav = Navigation()
    root = Directory("", ("x", "y"), True)
    nested = Directory("x", ("inner",), True)
    assert nav.arrive(root, "", Direction.OPEN) == ""
    assert nav.arrive(root, "x", Direction.OPEN) == "x"
    assert not nav.arrive(nested, "x", Direction.OPEN)
    assert nav.arrive(root, "inner", Direction.BACK) == "x"
    assert nav.arrive(nested, "x", Direction.FORWARD) == "inner"
    assert nav.arrive(root, "inner", Direction.OPEN) == "x"
    nav.arrive(nested, "y", Direction.BACK)
    nav.arrive(Directory("other", (), False), "", Direction.OPEN)
    assert not nav.forward
    for i in range(110):
        nav.arrive(Directory(str(i), (), None), "", Direction.OPEN)
    assert len(nav.back) == 100


def test_history_evicts_large_visits_without_rejecting_navigation(monkeypatch):
    monkeypatch.setattr("btclone.domain.remote_directory._HISTORY_BYTES", 512)
    nav = Navigation()
    nav.arrive(Directory("first", (), None), "", Direction.OPEN)
    large = Directory("x" * 1000, (), None)
    nav.arrive(large, "", Direction.OPEN)
    assert nav.current == large and nav.back
    nav.arrive(Directory("last", (), None), "", Direction.OPEN)
    assert not nav.back and nav.current.path == "last"


def test_directory_cache_bounds_and_age(monkeypatch):
    clock = Mock(return_value=100)
    monkeypatch.setattr(browsing, "time", SimpleNamespace(monotonic=clock))
    cache = browsing.DirectoryCache()
    for i in range(50):
        cache.put(Directory(str(i), (), None))
    assert cache.get("0")
    cache.put(Directory("50", (), None))
    assert not cache.get("1") and cache.get("0")
    clock.return_value = 160
    assert not cache.get("0")
    monkeypatch.setattr(browsing, "MAX_BYTES", 200)
    cache.put(Directory("large", ("a" * 256,), True))
    assert cache.get("large") is None
    cache.put(Directory("small", (), True))
    assert cache.get("small") and cache.size <= 200


def test_ambiguous_or_malformed_listing_is_never_partial():
    good = {"IsDir": True, "Name": "ok", "Path": "ok"}
    assert browsing.directory_names({"list": [good]}) == ("ok",)
    for result in (
        {},
        {"list": [good, good]},
        {"list": [None]},
        {"list": [dict(good, IsDir=False)]},
        {"list": [dict(good, Name="other")]},
        {"list": [dict(good, Name="..", Path="..")]},
        {"list": [good] * 50001},
    ):
        with pytest.raises(OperationError):
            browsing.directory_names(result)


@pytest.fixture
def picker(workspace):
    path = str(workspace / "picker.conf")
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        path,
        str(workspace),
        Observation(
            path, path, "a" * 64, "file", ConfigProtectionMode.PLAINTEXT, True, True
        ),
    )
    definitions = {"test": {"type": "local"}}
    service, rc = Mock(), Mock()
    service.service.cancel.is_set.return_value = False
    service.repository.active.return_value = binding
    service.registry.return_value = (Provider("local", "Local", (), virtual=False),)
    service.controller.return_value.running.return_value = nullcontext(rc)
    service.service.observe_binding.return_value = rc.context.binding = binding
    rc.definitions.return_value = definitions
    rc.call.return_value = {"list": [], "Features": {"CanHaveEmptyDirectories": True}}
    service.snapshot.return_value = binding, definitions, ()
    session = browsing.DirectorySession(service, SimpleNamespace(name="test"))
    yield session, service, rc
    session.close()


@pytest.mark.parametrize("capability", [False, None, "missing", "unknown"])
def test_empty_folder_capability_is_required_for_writes(picker, capability):
    session, _, rc = picker

    def call(route, values, **kwargs):
        if route == "operations/list":
            return {"list": []}
        assert route == "operations/fsinfo"
        if capability == "missing":
            raise OperationError(Issue.REMOTE_UNSUPPORTED)
        return {"Features": {"CanHaveEmptyDirectories": capability}}

    rc.call.side_effect = call
    assert not session.read("").can_create
    with pytest.raises(OperationError) as error:
        session.create("", "new")
    assert error.value.issue == Issue.REMOTE_UNSUPPORTED


def test_creation_requires_readback_and_matching_configuration(picker):
    session, _, rc = picker
    rc.definitions.return_value = {}
    with pytest.raises(OperationError) as error:
        session.create("", "new")
    assert error.value.issue == Issue.REMOTE_STALE
    rc.call.assert_not_called()
    rc.definitions.return_value = {"test": {"type": "local"}}
    with pytest.raises(OperationError) as error:
        session.create("", "new")
    assert error.value.issue == Issue.REMOTE_CONNECTION
    assert [a.args[0] for a in rc.call.call_args_list].count("operations/mkdir") == 1
    assert not any(a.kwargs.get("interrupt_read") for a in rc.call.call_args_list)
    rc.call.side_effect = [{"list": []}, OperationError(Issue.CONFIG_LOCKED)]
    with pytest.raises(OperationError) as error:
        session.read("", refresh=True)
    assert error.value.issue == Issue.CONFIG_LOCKED
    assert not session.cache.entries


@pytest.mark.parametrize("route", ["operations/list", "operations/fsinfo"])
@pytest.mark.parametrize("change", ["target", "binding"])
def test_stopped_read_cannot_rebind_previous_selection(picker, route, change):
    session, service, rc = picker
    session.read("")

    def interrupt(operation, values, **kwargs):
        assert kwargs["interrupt_read"]
        if operation == route:
            session.cancel.set()
            raise OperationError(Issue.RC)
        return {"list": []}

    rc.call.side_effect = interrupt
    with pytest.raises(OperationError) as error:
        session.read("next")
    assert error.value.issue == Issue.CANCELLED
    assert not session.cache.entries and session.rc is None
    session.cancel.clear()
    binding, definitions, rows = service.snapshot.return_value
    if change == "target":
        definitions = {"test": {"type": "local", "encoding": "None"}}
    else:
        binding = replace(binding, config_id=str(uuid4()))
    service.snapshot.return_value = binding, definitions, rows
    service.controller.reset_mock()
    with pytest.raises(OperationError) as error:
        session.verify_selection()
    assert error.value.issue == Issue.REMOTE_STALE
    service.controller.assert_not_called()


def test_stop_preserves_cleanup_failure_for_queued_close(picker):
    session, _, rc = picker
    session.read("")

    def interrupt(*args, **kwargs):
        session.cancel.set()
        raise OperationError(Issue.RC)

    rc.call.side_effect = interrupt
    session.stack.callback(Mock(side_effect=OperationError(Issue.CLEANUP)))
    with pytest.raises(OperationError) as error:
        session.read("next")
    assert error.value.issue == Issue.CLEANUP
    with pytest.raises(OperationError) as error:
        session.close()
    assert error.value.issue == Issue.CLEANUP


@pytest.mark.parametrize("action", ["cached", "refresh", "accept", "write"])
def test_reloaded_config_dump_cannot_redirect_open_picker(picker, action):
    session, service, rc = picker
    session.read("")
    rc.call.reset_mock()
    binding = rc.context.binding
    changed = replace(
        binding, observation=replace(binding.observation, sha256="b" * 64)
    )
    definitions = {"test": {"type": "alias", "remote": "other:"}}
    service.snapshot.return_value = changed, definitions, ()
    rc.definitions.return_value = definitions
    if action == "write":
        # The file changes after the parent listing, just before mkdir.
        service.service.observe_binding.side_effect = [binding, binding, changed]
    else:
        service.service.observe_binding.return_value = changed
    with pytest.raises(OperationError) as error:
        if action == "accept":
            session.verify_selection()
        elif action == "write":
            session.create("", "unexpected")
        else:
            session.read("", refresh=action == "refresh")
    assert error.value.issue == Issue.REMOTE_STALE
    assert not session.cache.entries and session.rc is None
    assert [call.args[0] for call in rc.call.call_args_list] == (
        ["operations/list", "operations/fsinfo"] if action == "write" else []
    )


def test_unrelated_token_refresh_keeps_picker_usable(picker):
    session, service, rc = picker
    original = session.read("")
    binding = rc.context.binding
    changed = replace(
        binding, observation=replace(binding.observation, sha256="b" * 64)
    )
    definitions = {
        **rc.definitions.return_value,
        "other": {"type": "drive", "token": "new"},
    }
    service.snapshot.return_value = changed, definitions, ()
    service.service.observe_binding.return_value = changed
    assert session.read("") is original
    session.verify_selection()
    assert session.rc is rc


def test_changed_binding_blocks_cached_navigation(picker):
    session, service, rc = picker
    session.read("")
    service.repository.active.return_value = replace(
        rc.context.binding, config_id=str(uuid4())
    )
    with pytest.raises(OperationError) as error:
        session.read("")
    assert error.value.issue == Issue.REMOTE_STALE
    assert not session.cache.entries and session.rc is None


def test_different_config_path_at_acceptance_invalidates_picker(picker, workspace):
    session, service, rc = picker
    session.read("")
    binding = rc.context.binding
    path = str(workspace / "replacement.conf")
    other = replace(
        binding,
        config_id=str(uuid4()),
        path=path,
        observation=replace(binding.observation, path=path, target=path),
    )
    service.snapshot.return_value = other, rc.definitions.return_value, ()
    with pytest.raises(OperationError) as error:
        session.verify_selection()
    assert error.value.issue == Issue.REMOTE_STALE
    assert not session.cache.entries and session.rc is None


def test_target_change_during_listing_discards_response(picker):
    session, service, rc = picker
    session.read("")
    binding = rc.context.binding
    changed = replace(
        binding, observation=replace(binding.observation, sha256="c" * 64)
    )
    service.service.observe_binding.side_effect = [binding, changed]
    service.snapshot.return_value = (
        changed,
        {"test": {"type": "local", "token": "other"}},
        (),
    )
    with pytest.raises(OperationError) as error:
        session.read("subdirectory")
    assert error.value.issue == Issue.REMOTE_STALE
    assert not session.cache.entries and session.rc is None
