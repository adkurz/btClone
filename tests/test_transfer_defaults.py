"""Authoritative live defaults, bounded parsing and no stale/guessed fallback."""

from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace

import pytest

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferDefaults
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.transfer_defaults import parse_defaults


def metadata(transfers=4, checkers=8, max_delete=-1, checksum=False):
    return {
        "main": [
            {"Name": name, "Default": value, "Value": "never use current overrides"}
            for name, value in {
                "transfers": transfers,
                "checkers": checkers,
                "max_delete": max_delete,
                "checksum": checksum,
                "bwlimit": "",
            }.items()
        ]
    }


@pytest.mark.parametrize("values", [(4, 8, -1, False), (6, 12, 7, True)])
def test_public_defaults_are_dynamic_and_ignore_current_overrides(values):
    raw = metadata(*values)
    raw["main"].append({"Name": "future_option", "Default": {"unknown": True}})
    assert parse_defaults(raw) == TransferDefaults(0, *values)


@pytest.mark.parametrize(
    "raw", [{}, {"main": {}}, {"main": []}, {"main": [None]}, {"main": [{}] * 4097}]
)
def test_malformed_default_blocks_fail_closed(raw):
    with pytest.raises(OperationError, match=Issue.TRANSFER_DEFAULTS):
        parse_defaults(raw)


@pytest.mark.parametrize(
    "name,value",
    [
        ("transfers", True),
        ("transfers", 0),
        ("transfers", 2**63),
        ("checkers", "8"),
        ("checkers", 0),
        ("checkers", 2**63),
        ("max_delete", None),
        ("max_delete", -2),
        ("max_delete", 2**63),
        ("checksum", 1),
        ("bwlimit", None),
        ("bwlimit", "1M"),
    ],
)
def test_unsupported_default_values_are_never_replaced_with_btclone_values(name, value):
    raw = metadata()
    next(row for row in raw["main"] if row["Name"] == name)["Default"] = value
    with pytest.raises(OperationError, match=Issue.TRANSFER_DEFAULTS):
        parse_defaults(raw)


@pytest.mark.parametrize("fault", ["missing", "duplicate", "no_default"])
def test_incomplete_or_ambiguous_defaults_are_rejected(fault):
    raw = metadata()
    if fault == "missing":
        raw["main"].pop()
    elif fault == "duplicate":
        raw["main"].append(deepcopy(raw["main"][0]))
    else:
        raw["main"][0].pop("Default")
    with pytest.raises(OperationError, match=Issue.TRANSFER_DEFAULTS):
        parse_defaults(raw)


def test_defaults_query_is_fresh_scoped_and_rejects_changed_context(monkeypatch):
    import threading

    from btclone.domain.bisync import BisyncOptions

    binding = SimpleNamespace(config_id="config")
    context = ["first executable hash"]
    raw = [metadata()]
    queries = []

    @contextmanager
    def running():
        def call(route, parameters):
            queries.append((route, parameters))
            return raw[0]

        yield SimpleNamespace(call=call)

    service = TransferService.__new__(TransferService)
    service.configurations = SimpleNamespace(
        verified_active=lambda: binding,
        context=lambda _: context[0],
        cancel=threading.Event(),
    )
    bisync = BisyncOptions(
        conflict_resolve="newer", conflict_loser="pathname", check_sync="false"
    )
    probes = []

    def read(context, cancel):
        probes.append(context)
        return bisync

    monkeypatch.setattr("btclone.application.transfers.read_bisync_defaults", read)
    service.remotes = SimpleNamespace(
        controller=lambda _: SimpleNamespace(running=running)
    )
    assert service.defaults("config").transfers == 4
    assert service.defaults("config").bisync == bisync
    raw[0] = metadata(6, 12)
    assert service.defaults("config").transfers == 6
    assert queries == [("options/info", {"blocks": "main"})] * 3
    assert probes == [context[0]] * 3
    raw[0] = {}
    with pytest.raises(OperationError, match=Issue.TRANSFER_DEFAULTS):
        service.defaults("config")
    with pytest.raises(OperationError, match=Issue.REMOTE_STALE):
        service.defaults("another config")
    contexts = iter(("before", "after"))
    service.configurations.context = lambda _: next(contexts)
    raw[0] = metadata()
    with pytest.raises(OperationError, match=Issue.CHANGED):
        service.defaults("config")


@pytest.mark.parametrize(
    "parameters", [{}, {"blocks": "all"}, {"blocks": "main", "extra": True}]
)
def test_option_metadata_route_is_limited_to_main_defaults(parameters):
    import threading

    controller = ConfigController(
        SimpleNamespace(), SimpleNamespace(), threading.Event()
    )
    with pytest.raises(OperationError, match=Issue.RC):
        controller.call("options/info", parameters)
