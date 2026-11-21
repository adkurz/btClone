"""Untrusted remote graphs and stale identities cannot redirect transfers."""

import threading
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest

from btclone.application import transfer_safety
from btclone.application.transfer_safety import prepare
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
)
from btclone.infrastructure.paths import prepare_directory


@pytest.fixture
def safety(workspace, monkeypatch):
    prepare_directory(workspace)
    (workspace / "src").mkdir()
    binding = SimpleNamespace(
        config_id=str(uuid4()),
        cwd=str(workspace),
    )
    rows = tuple(
        SimpleNamespace(remote_id=str(uuid4()), name=name)
        for name in ("first", "second", "wrapped")
    )
    definitions = {
        "first": {"type": "webdav", "url": "http://127.0.0.1/first"},
        "second": {"type": "webdav", "url": "http://127.0.0.1/second"},
        "wrapped": {"type": "crypt", "remote": "first:encrypted"},
    }
    providers = tuple(
        SimpleNamespace(name=name, virtual=name in {"crypt", "alias", "chunker"})
        for name in ("webdav", "crypt", "alias", "chunker", "local", "sftp")
    )
    service = SimpleNamespace(
        context=lambda b: b,
        cancel=threading.Event(),
    )
    remotes = SimpleNamespace(
        snapshot=lambda: (binding, definitions, rows),
        registry=lambda b: providers,
        repository=SimpleNamespace(directory=workspace / "state"),
        service=service,
        selected=lambda *a: None,
    )
    p = TransferProfile.new(
        binding.config_id,
        "safe",
        Endpoint("subdir", rows[0].remote_id),
        Endpoint("destination", rows[1].remote_id),
    )
    return remotes, p, definitions, rows, workspace


def test_rclone_resolves_provider_specific_endpoints(safety):
    remotes, p, definitions, rows, root = safety
    assert prepare(remotes, p).source == "first:subdir"
    assert prepare(remotes, p).destination == "second:destination"
    local = replace(p, source=Endpoint(str(root / "src")))
    assert prepare(remotes, local).source == str(root / "src")
    with pytest.raises(OperationError, match=Issue.REMOTE_STALE):
        prepare(remotes, replace(p, config_id=str(uuid4())))
    with pytest.raises(OperationError, match=Issue.REMOTE_STALE):
        prepare(remotes, replace(p, source=Endpoint("", str(uuid4()))))
    definitions["first"]["password_command"] = "private-command"
    assert prepare(remotes, p).source == "first:subdir"
    definitions["first"] = {"type": "sftp"}
    assert prepare(remotes, p).source == "first:subdir"
    definitions["first"] = {"type": "unknown"}
    assert prepare(remotes, p).source == "first:subdir"


def test_bisync_webdav_locations_include_ports_and_exclude_backups(safety):
    remotes, profile, definitions, rows, _ = safety
    definitions["wrapped"] = {
        "type": "webdav",
        "url": "http://127.0.0.1/versions",
    }
    profile = replace(
        profile, kind=TransferKind.BISYNC, backup=Endpoint("", rows[2].remote_id)
    )
    initial = prepare(remotes, profile)
    assert len(initial.bisync_roots) == 2
    for name in ("first", "second"):
        fields = definitions[name]
        original_url = fields["url"]
        fields["url"] = original_url.replace("127.0.0.1", "127.0.0.1:8080")
        assert prepare(remotes, profile).bisync_roots != initial.bisync_roots
        fields["url"] = original_url

    definitions["wrapped"]["url"] = "http://127.0.0.1/other-versions"
    definitions["first"]["pass"] = "changed-disposable-credential"
    assert prepare(remotes, profile).bisync_roots == initial.bisync_roots


@pytest.mark.parametrize(
    "trust", [{}, {"known_hosts_file": "none"}, {"pin_host_key": "true"}]
)
def test_sftp_host_policy_reaches_transfer_preparation(safety, trust):
    remotes, profile, definitions, rows, _ = safety
    definitions["first"] = {"type": "sftp", "host": "example.invalid", **trust}
    assert prepare(remotes, profile).source == "first:subdir"
    assert (
        prepare(
            remotes, replace(profile, source=Endpoint("", rows[2].remote_id))
        ).source
        == "wrapped:"
    )
    assert definitions["first"] == {"type": "sftp", "host": "example.invalid", **trust}


def test_endpoint_evidence_is_isolated_between_preparations(safety, monkeypatch):
    remotes, profile, definitions, rows, root = safety
    definitions["first"]["password"] = "private-endpoint-fixture"
    resolver_type = transfer_safety._EndpointResolver
    representations = []

    def resolver(*args):
        value = resolver_type(*args)
        representations.append(repr(value))
        return value

    monkeypatch.setattr(transfer_safety, "_EndpointResolver", resolver)
    first = prepare(remotes, replace(profile, source=Endpoint(str(root / "src"))))
    assert first.local_roots == (str(root / "src"),)
    # Local observations from one preparation stay scoped to that call.
    with pytest.raises(OperationError, match=Issue.REMOTE_STALE):
        prepare(
            remotes,
            replace(
                profile,
                source=Endpoint(str(root / "src")),
                destination=Endpoint("", str(uuid4())),
            ),
        )
    second = prepare(remotes, profile)
    assert second.local_roots == ()
    assert second.bisync_roots == ()
    assert first.local_roots == (str(root / "src"),)
    assert all("private-endpoint-fixture" not in value for value in representations)


@pytest.mark.parametrize("role", ["source", "destination", "backup", "source_backup"])
@pytest.mark.parametrize(
    "connection",
    [
        ":local:{absolute}",
        ":local,nounc='true':{relative}",
        "first,nounc:{absolute}",
        "second,type=local:{absolute}",
        "unconfigured,type=local:{absolute}",
        ":alias,remote=':local,nounc=''true'':{absolute}':",
        ":hasher,remote=':local,nounc=''true'':{absolute}':",
    ],
)
def test_local_connection_strings_keep_the_cache_checks(safety, role, connection):
    remotes, profile, definitions, rows, root = safety
    profile = replace(profile, kind=TransferKind.BISYNC)
    profile = replace(profile, **{role: Endpoint("", rows[2].remote_id)})
    definitions["first"] = {"type": "local"}
    # Keep the other endpoints on their ordinary remote paths.
    if role != "source":
        profile = replace(profile, source=Endpoint(str(root / "src")))

    for folder in (root / "state" / "mount-cache", root / "ordinary"):
        folder.mkdir(parents=True, exist_ok=True)
        definitions["wrapped"] = {
            "type": "alias",
            "remote": connection.format(
                absolute=folder.as_posix(), relative=folder.relative_to(root).as_posix()
            ),
        }
        if folder.name == "mount-cache":
            with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                prepare(remotes, profile)
        else:
            assert str(folder) in prepare(remotes, profile).local_roots


def test_wrapper_child_with_leading_slash_stays_below_local_root(safety):
    remotes, profile, definitions, rows, root = safety
    (root / "state" / "mount-cache").mkdir(parents=True)
    definitions["first"] = {"type": "alias", "remote": f":local:{root.as_posix()}"}
    definitions["wrapped"] = {"type": "alias", "remote": "first:/state/mount-cache"}
    profile = replace(profile, source=Endpoint("", rows[2].remote_id))
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, profile)


@pytest.mark.parametrize("upstream", [".", "first:", ":local:", ""])
def test_hasher_checks_effective_local_subdirectory_and_keeps_bisync_scope(
    safety, upstream
):
    remotes, profile, definitions, rows, root = safety
    definitions["first"] = {"type": "local"}
    definitions["wrapped"] = {"type": "hasher", "remote": upstream}
    protected = root / "state" / "mount-cache"
    protected.mkdir(parents=True)
    profile = replace(
        profile, kind=TransferKind.BISYNC, source=Endpoint("src", rows[2].remote_id)
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(
            remotes,
            replace(profile, source=Endpoint("state/mount-cache", rows[2].remote_id)),
        )

    prepared = prepare(remotes, profile)
    assert prepared.source == "wrapped:src"
    assert prepared.local_roots == (str(root / "src"),)
    assert len(prepared.bisync_roots) == 1  # The ordinary WebDAV destination.


@pytest.mark.parametrize("role", ["source", "destination", "backup", "source_backup"])
@pytest.mark.parametrize("backend", ["combine", "union"])
def test_aggregate_backends_protect_every_transfer_endpoint(safety, role, backend):
    remotes, profile, definitions, rows, root = safety
    protected = root / "state" / "mount-cache"
    protected.mkdir(parents=True)
    definitions["first"] = {"type": "alias", "remote": "second:"}
    definitions["second"] = {
        "type": "combine",
        "upstreams": f'"Protected Files={protected.as_posix()}"',
    }
    path = "Protected Files"
    if backend == "union":
        definitions["first"] = {
            "type": "union",
            "upstreams": f'"{(root / "src").as_posix()}:nc" "second::writeback"',
        }
    definitions["wrapped"] = {"type": "alias", "remote": "first:"}
    profile = replace(
        profile,
        kind=TransferKind.BISYNC,
        source=Endpoint(str(root / "src")),
        destination=Endpoint(str(root / "output")),
    )
    profile = replace(profile, **{role: Endpoint(path, rows[2].remote_id)})
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, profile)


def test_union_upstream_paths_keep_tags_and_quoted_connection_options_distinct(safety):
    remotes, profile, definitions, rows, root = safety
    profile = replace(profile, source=Endpoint("folder with spaces", rows[2].remote_id))
    definitions["first"] = {"type": "local"}
    definitions["wrapped"] = {
        "type": "union",
        "upstreams": '":local,nounc=""true"":src:ro" first:ro',
    }
    prepared = prepare(remotes, profile)
    assert prepared.local_roots == (
        str(root / "src" / "folder with spaces"),
        str(root / "ro" / "folder with spaces"),
    )
    definitions["wrapped"] = {"type": "union", "remotes": "first:src first:ro"}
    assert prepare(remotes, profile).local_roots == prepared.local_roots


def test_combine_checks_only_selected_branch_and_keeps_legacy_bisync_scope(safety):
    remotes, profile, definitions, rows, root = safety
    definitions["wrapped"] = {
        "type": "combine",
        "upstreams": '"Safe Branch=src" "Protected Branch=state/mount-cache"',
    }
    profile = replace(
        profile,
        kind=TransferKind.BISYNC,
        source=Endpoint("Safe Branch/child", rows[2].remote_id),
    )
    prepared = prepare(remotes, profile)
    assert prepared.local_roots == (str(root / "src" / "child"),)
    assert len(prepared.bisync_roots) == 1  # The ordinary WebDAV destination.
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, replace(profile, source=Endpoint("", rows[2].remote_id)))


@pytest.mark.parametrize(
    ("backend", "upstreams"),
    [("union", '"unterminated'), ("combine", "missing-assignment")],
)
def test_aggregate_rejects_an_unparseable_upstream_list(safety, backend, upstreams):
    remotes, profile, definitions, rows, _ = safety
    definitions["wrapped"] = {"type": backend, "upstreams": upstreams}
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, replace(profile, source=Endpoint("", rows[2].remote_id)))


def test_cyclic_aggregate_branch_does_not_hide_other_local_storage(safety):
    remotes, profile, definitions, rows, _ = safety
    definitions["wrapped"] = {"type": "union", "upstreams": "first: state/mount-cache"}
    definitions["first"] = {"type": "alias", "remote": "wrapped:child"}
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, replace(profile, source=Endpoint("", rows[2].remote_id)))
