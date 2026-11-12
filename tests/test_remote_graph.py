"""Fail-closed dependency graph, exact references and cycle detection."""

import json

import pytest

from btclone.domain.models import OperationError
from btclone.domain.remote_graph import (
    ReferenceBudget,
    RemoteGraph,
    mentions_remote,
    target,
)
from btclone.domain.remotes import Provider

PROVIDERS = tuple(
    Provider(n, n, (), virtual=n != "local")
    for n in ("local", "crypt", "alias", "chunker", "union")
)


def test_nested_graph_exact_rewrite():
    definitions = {
        "base": {"type": "local"},
        "Base": {"type": "local"},
        "vault": {"type": "crypt", "remote": "base:sub:dir", "password": "unchanged"},
        "alias": {"type": "alias", "remote": "vault:"},
        "chunk": {"type": "chunker", "remote": "alias:"},
        "localalias": {"type": "alias", "remote": "C:\\existing\\directory"},
    }
    graph = RemoteGraph.build(definitions, PROVIDERS)
    assert graph.dependents("base") == ("alias", "chunk", "vault")
    assert graph.dependents("Base") == ()
    assert graph.lineage("chunk") == ("chunk", "alias", "vault", "base")
    expected = graph.renamed(definitions, "base", "new")
    assert expected["vault"]["remote"] == "new:sub:dir"
    assert (
        expected["Base"] == definitions["Base"]
        and definitions["vault"]["remote"] == "base:sub:dir"
    )
    assert target("/absolute/local", set()) is None
    with pytest.raises(OperationError):
        graph.lineage("missing")


@pytest.mark.parametrize(
    "definitions",
    [
        {"base": {"type": "unknown"}},
        {"base": {"type": "crypt", "remote": "base:"}},
        {
            "base": {"type": "alias", "remote": "other:"},
            "other": {"type": "chunker", "remote": "base:"},
        },
        {"base": {"type": "union", "upstreams": "unknown:"}},
        {"base": {"type": "crypt"}},
        {"base": {"type": "crypt", "remote": ":inline,secret=x:"}},
        {"base": {"type": "crypt", "remote": "missing:"}},
        {"base": {"type": "crypt", "remote": "relative/local"}},
        {"base": {"type": "local", "future_remote": "unknown:"}},
        {"base": {"type": "local", "new_field": "base:foo"}},
        {"base": {"type": "crypt", "remote": "base:", "new_remotes": "unknown:"}},
    ],
)
def test_uncertain_and_cyclic_graphs_block(definitions):
    graph = RemoteGraph.build(definitions, PROVIDERS)
    with pytest.raises(OperationError):
        graph.require_safe()
    with pytest.raises(OperationError):
        graph.lineage("base")


@pytest.mark.parametrize(
    "unrelated",
    [
        {"other": {"type": "future_backend"}},
        {"other": {"type": "union", "upstreams": "base:"}},
        {"other": {"type": "alias", "remote": "missing:"}},
        {"other": {"type": "alias", "remote": "other:"}},
    ],
)
def test_lineage_ignores_unrelated_uncertainty_but_incoming_references_need_it(
    unrelated,
):
    graph = RemoteGraph.build(
        {
            "base": {"type": "local"},
            "selected": {"type": "alias", "remote": "base:directory"},
            **unrelated,
        },
        PROVIDERS,
    )
    assert graph.lineage("selected") == ("selected", "base")
    with pytest.raises(OperationError):
        graph.require_safe()
    with pytest.raises(OperationError):
        graph.lineage("other")


def test_scoped_graph_only_scans_reachable_fields():
    definitions = {
        "base": {"type": "local"},
        "selected": {"type": "alias", "remote": "base:"},
        "other": {"type": "local", "opaque": ":" * 5000},
    }
    scoped = RemoteGraph.build(definitions, PROVIDERS, root="selected")
    assert scoped.lineage("selected") == ("selected", "base")
    with pytest.raises(OperationError):
        RemoteGraph.build(definitions, PROVIDERS)


def test_connection_lineage_rejects_unknown_edge_and_unverified_provider():
    with pytest.raises(OperationError):
        RemoteGraph({"base": "missing"}, frozenset()).lineage("base")
    graph = RemoteGraph.build(
        {"base": {"type": "future"}}, (Provider("future", "", ()),)
    )
    with pytest.raises(OperationError):
        graph.lineage("base")


@pytest.mark.parametrize(
    "value",
    ["", "a\0b", "x" * 32769, "unknown:"],
    ids=["empty", "nul", "oversized", "unknown"],
)
def test_bad_targets(value):
    with pytest.raises(OperationError):
        target(value, set())


def test_bounds_and_unknown_edge():
    with pytest.raises(OperationError):
        RemoteGraph.build({str(i): {} for i in range(4097)}, PROVIDERS)
    with pytest.raises(OperationError):
        RemoteGraph({"base": "missing"}, frozenset()).require_safe()


def test_unknown_options_cannot_hide_references_after_prose_or_spaces():
    names = {"base", "Name with spaces"}
    assert mentions_remote("future dependency base:dir", names)
    assert mentions_remote("prefix Name with spaces:dir", names)
    assert mentions_remote("base:dir", names)
    assert not mentions_remote("database:dir", names)
    assert not mentions_remote("BASE:dir", names)
    graph = RemoteGraph.build(
        {
            "base": {"type": "local"},
            "other": {
                "type": "local",
                "future_extension": "future dependency base:dir",
            },
        },
        PROVIDERS,
    )
    with pytest.raises(OperationError):
        graph.require_safe()


def test_hostile_prefixes_are_linear_and_share_a_work_bound():
    assert not mentions_remote(" " * 20000 + "/unrelated:", {"base"})
    assert not mentions_remote(" " * 20000, {"base"})
    budget = ReferenceBudget(remaining=10)
    with pytest.raises(OperationError):
        mentions_remote(":" * 50, {"base"}, budget)
    assert budget.remaining < 0


def test_work_bound_supports_many_ordinary_token_bearing_remotes():
    token = json.dumps(
        {
            "access_token": "fixture-" + "x" * 1024,
            "refresh_token": "fixture-" + "y" * 1024,
            "token_type": "Bearer",
            "expiry": "2026-10-14T12:00:00Z",
            "scope": "https://provider.invalid/scope",
        }
    )
    definitions = {f"account{i}": {"type": "local", "token": token} for i in range(100)}
    RemoteGraph.build(definitions, PROVIDERS).require_safe()
