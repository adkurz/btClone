"""Path identity, bounded picker history and hostile directory responses."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from btclone.application import remote_browsing as browsing
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_directory import (
    Direction,
    Directory,
    Navigation,
    checked_path,
    child,
    parent,
)


def test_relative_and_absolute_roots():
    assert checked_path("/folder/") == "folder"
    assert checked_path("/folder/", absolute=True) == "/folder"
    assert parent(child("/", "folder")) == "/"
    assert parent(child("", "folder")) == ""
    assert child("É", "中") == "É/中"
    for path in ("//other", "x:y", "a\\b", "a/../b", "x//y", ".", "\x01", "x" * 32769):
        with pytest.raises(OperationError):
            checked_path(path)
    with pytest.raises(OperationError):
        child("x" * 32768, "new")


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
    assert browsing.directory_names({"list": [good]}, "") == ("ok",)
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
            browsing.directory_names(result, "")


@pytest.mark.parametrize("capability", [False, None, "missing", "unknown"])
def test_empty_folder_capability_is_required_for_writes(capability):
    service, rc = Mock(), Mock()
    service.service.cancel.is_set.return_value = False
    service.snapshot.return_value = rc.context.binding, rc.definitions.return_value, ()

    def call(route, values, **kwargs):
        if route == "operations/list":
            return {"list": []}
        assert route == "operations/fsinfo"
        if capability == "missing":
            raise OperationError(Issue.REMOTE_UNSUPPORTED)
        return {"Features": {"CanHaveEmptyDirectories": capability}}

    rc.call.side_effect = call
    session = browsing.DirectorySession(service, SimpleNamespace(name="test"))
    session.rc = rc
    assert not session.read("").can_create
    with pytest.raises(OperationError) as error:
        session.create("", "new")
    assert error.value.issue == Issue.REMOTE_UNSUPPORTED


def test_creation_requires_readback_and_matching_configuration():
    service, rc = Mock(), Mock()
    service.service.cancel.is_set.return_value = False
    service.snapshot.return_value = rc.context.binding, {}, ()
    session = browsing.DirectorySession(service, SimpleNamespace(name="test"))
    session.rc = rc
    with pytest.raises(OperationError) as error:
        session.create("", "new")
    assert error.value.issue == Issue.REMOTE_STALE
    rc.call.assert_not_called()
    rc.definitions.return_value = {}
    rc.call.return_value = {"list": [], "Features": {"CanHaveEmptyDirectories": True}}
    with pytest.raises(OperationError) as error:
        session.create("", "new")
    assert error.value.issue == Issue.REMOTE_CONNECTION
    assert [a.args[0] for a in rc.call.call_args_list].count("operations/mkdir") == 1
    rc.call.side_effect = [{"list": []}, OperationError(Issue.CONFIG_LOCKED)]
    with pytest.raises(OperationError) as error:
        session.read("", refresh=True)
    assert error.value.issue == Issue.CONFIG_LOCKED
    assert not session.cache.entries
