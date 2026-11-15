"""Untrusted remote graphs and stale identities cannot redirect transfers."""

import threading
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest

from btclone.application import transfer_safety
from btclone.application.transfer_safety import prepare
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint, TransferKind, TransferProfile
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.paths import prepare_directory


@pytest.fixture
def safety(workspace, monkeypatch):
    prepare_directory(workspace)
    (workspace / "src").mkdir()
    config = workspace / "config.conf"
    write_private(config, b"fixture")
    observation = SimpleNamespace(target=str(config))
    binding = SimpleNamespace(
        config_id=str(uuid4()),
        cwd=str(workspace),
        path=str(config),
        observation=observation,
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
        private_directory=workspace / "private",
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
    monkeypatch.setattr(transfer_safety, "observe", lambda p: observation)
    return remotes, p, definitions, rows, workspace


@pytest.mark.parametrize("role", ["source", "destination", "backup"])
@pytest.mark.parametrize("wrapped", [False, True])
def test_physical_configuration_target_protects_each_local_endpoint(
    safety, role, wrapped
):
    remotes, profile, definitions, rows, root = safety
    physical = root / "physical"
    physical.mkdir()
    # The approved name is elsewhere; only the observed physical target reveals
    # that the endpoint contains the configuration. Include an ancestor case.
    remotes.snapshot()[0].observation.target = str(physical / "nested" / "active.conf")
    definitions["first"] = {"type": "alias", "remote": str(physical)}
    definitions["second"] = {"type": "alias", "remote": "first:"}
    unsafe = Endpoint("", rows[1].remote_id) if wrapped else Endpoint(str(physical))
    profile = replace(
        profile,
        source=Endpoint(str(root / "src")),
        destination=(
            Endpoint("output", rows[1].remote_id)
            if role == "backup" and wrapped
            else Endpoint(str(physical / "output"))
        ),
    )
    profile = replace(profile, **{role: unsafe})
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, profile)

    # Lexical prefixes are not containment: a separate sibling stays usable.
    sibling = root / "physical-sibling"
    sibling.mkdir()
    definitions["first"]["remote"] = str(sibling)
    safe = Endpoint("", rows[1].remote_id) if wrapped else Endpoint(str(sibling))
    if role == "backup" and wrapped:
        safe = replace(safe, path="versions")
    prepared = prepare(remotes, replace(profile, **{role: safe}))
    assert any(path.startswith(str(sibling)) for path in prepared.local_roots)


def test_known_remote_endpoints_and_unknown_wrapper_rejection(safety):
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
    with pytest.raises(OperationError, match=Issue.REMOTE_UNSUPPORTED):
        prepare(remotes, p)
    definitions["first"] = {"type": "sftp"}
    assert prepare(remotes, p).source == "first:subdir"
    definitions["first"] = {"type": "unknown"}
    with pytest.raises(OperationError, match=Issue.REMOTE_DEPENDENCY):
        prepare(remotes, p)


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
    # A failed resolution may have already accumulated source evidence. Neither
    # it nor a previous successful local source may leak into the next profile.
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


def test_canonical_alias_local_paths_backups_and_config_changes(safety, monkeypatch):
    remotes, p, definitions, rows, root = safety
    definitions["first"] = {"type": "local"}
    p = replace(p, source=Endpoint("src", rows[0].remote_id))
    assert prepare(remotes, p).source == "first:src"
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, replace(p, source=Endpoint("missing", rows[0].remote_id)))
    definitions["first"] = {"type": "alias", "remote": str(root / "src")}
    assert (
        prepare(remotes, replace(p, source=Endpoint("", rows[0].remote_id))).source
        == "first:"
    )
    definitions["wrapped"] = {"type": "alias", "remote": "first:"}
    assert (
        prepare(remotes, replace(p, source=Endpoint("", rows[2].remote_id))).source
        == "wrapped:"
    )
    backup = replace(
        p,
        source=Endpoint("", rows[0].remote_id),
        backup=Endpoint("versions", rows[1].remote_id),
    )
    assert prepare(remotes, backup).backup == "second:versions"
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(
            remotes,
            replace(backup, backup=Endpoint("destination/versions", rows[1].remote_id)),
        )
    monkeypatch.setattr(transfer_safety, "observe", lambda p: object())
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        prepare(remotes, backup)


def test_same_underlying_backend_and_crypt_collision_fail_closed(safety):
    remotes, p, definitions, rows, _ = safety
    definitions["second"] = dict(definitions["first"])
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(
            remotes, replace(p, destination=Endpoint("subdir/child", rows[1].remote_id))
        )
    # Wrapper filename transformations prevent reliable lexical disjointness.
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(
            remotes,
            replace(
                p,
                source=Endpoint("unrelated", rows[2].remote_id),
                destination=Endpoint("encrypted/anywhere", rows[1].remote_id),
            ),
        )
    p = replace(
        p,
        destination=Endpoint("other", rows[1].remote_id),
        backup=Endpoint("subdir/versions", rows[1].remote_id),
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, p)


@pytest.mark.parametrize("wrapper", ["alias", "crypt", "chunker"])
def test_nested_webdav_roots_and_wrappers_cannot_hide_overlap(safety, wrapper):
    remotes, p, definitions, rows, _ = safety
    definitions["second"] = {
        "type": "webdav",
        "url": "http://127.0.0.1/first/subdir/",
        "vendor": "other",
    }
    definitions["wrapped"] = {"type": wrapper, "remote": "first:subdir"}
    for source in (
        Endpoint("subdir", rows[0].remote_id),
        Endpoint("nested", rows[2].remote_id),
    ):
        profile = replace(p, source=source, destination=Endpoint("", rows[1].remote_id))
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            prepare(remotes, profile)
    # Backup disjoint from destination but inside the other definition's source.
    profile = replace(
        p,
        source=Endpoint("subdir/versions", rows[0].remote_id),
        destination=Endpoint("output", rows[1].remote_id),
        backup=Endpoint("versions", rows[1].remote_id),
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, profile)


@pytest.mark.parametrize("wrapper", ["alias", "crypt", "chunker"])
@pytest.mark.parametrize("option", ["copy_links", "links"])
def test_local_link_options_are_checked_through_wrappers_even_without_links(
    safety, wrapper, option
):
    remotes, p, definitions, rows, root = safety
    definitions["first"] = {"type": "local", option: "true"}
    definitions["wrapped"] = {"type": wrapper, "remote": "first:src"}
    profile = replace(p, source=Endpoint("", rows[2].remote_id))
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, profile)
    definitions["first"][option] = "false"
    prepared = prepare(remotes, profile)
    assert prepared.source == "wrapped:"
    assert prepared.local_roots == (str(root / "src"),)
