"""Real isolated Windows provenance, share locks and conflict-aware work cleanup."""

import json
import os
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from conftest import config_service

from btclone.application.config_work import ConfigurationWorkFiles
from btclone.domain.config_work import WorkKind, WorkState
from btclone.domain.configuration import (
    ConfigBackup,
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    PendingConfig,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import config_work
from btclone.infrastructure.config_files import digest, observe, write_private
from btclone.infrastructure.config_repository import encode
from btclone.infrastructure.paths import prepare_private_directory


@pytest.fixture
def work(workspace):
    service = config_service(workspace)
    return service, ConfigurationWorkFiles(service)


def inventory(manager, *, removable_only=False):
    with closing(manager.start_scan()) as scan:
        items = []
        while True:
            page = manager.page(scan, removable_only=removable_only)
            items.extend(page.items)
            if not page.has_more:
                return tuple(items)


def artifact(service, kind=WorkKind.DRAFT, *, active=False):
    identity = str(uuid4())
    relative = {
        WorkKind.AUTH: f"config-runtime/rc-{identity}.auth",
        WorkKind.SEED: f"config-runtime/empty-{identity}.conf",
        WorkKind.DRAFT: f"config-transactions/remote-drafts/{identity}/candidate.conf",
        WorkKind.TEST: f"remote-tests/{identity}/test.conf",
        WorkKind.TRANSACTION: f"config-transactions/{identity}/candidate.conf",
    }[kind]
    path = service.repository.directory / relative
    for parent in reversed(path.parent.parents):
        if (
            service.repository.directory in (parent, *parent.parents)
            and not parent.exists()
        ):
            prepare_private_directory(parent)
    prepare_private_directory(path.parent)
    write_private(path, b"[local]\ntype = local\n")
    config_work.register(service.repository.directory, path, kind)
    if not active:
        config_work.release(service.repository.directory, path)
    return path


@pytest.mark.parametrize(
    "kind", [kind for kind in WorkKind if kind != WorkKind.UNKNOWN]
)
def test_all_work_kinds_remove_only_reviewed_file_and_empty_folder(work, kind):
    service, manager = work
    path = artifact(service, kind)
    (item,) = inventory(manager)
    assert item.kind == kind and item.removable and item.modified_at
    assert b"[local]" not in Path(item.receipt).read_bytes()
    manager.remove(item)
    assert not path.exists() and not Path(item.receipt).exists()
    if kind in {WorkKind.DRAFT, WorkKind.TEST, WorkKind.TRANSACTION}:
        assert not path.parent.exists()
    assert inventory(manager) == ()


def test_live_owner_blocks_cleanup_and_release_retains_changed_token_copy(work):
    service, manager = work
    path = artifact(service, active=True)
    try:
        (item,) = inventory(manager)
        assert item.state == WorkState.ACTIVE and not item.removable
        with pytest.raises(OperationError):
            manager.remove(replace(item, state=WorkState.UNUSED))
        path.write_bytes(b"[local]\ntype = local\ntoken = changed-test-token\n")
    finally:
        config_work.release(service.repository.directory, path)
    (item,) = inventory(manager)
    assert item.removable
    manager.remove(item)


def test_duplicate_registration_keeps_owner_and_clean_release_is_idempotent(work):
    service, manager = work
    path = artifact(service, active=True)
    root = service.repository.directory
    try:
        with pytest.raises(OperationError, match=Issue.CLEANUP):
            config_work.register(root, path, WorkKind.DRAFT)
        (item,) = inventory(manager)
        assert item.state == WorkState.ACTIVE and path.is_file()
    finally:
        config_work.release(root, path)
    (item,) = inventory(manager)
    manager.remove(item)
    config_work.release(root, path)
    assert inventory(manager) == ()


def test_receipt_from_another_work_file_cannot_replace_reviewed_target(work):
    service, manager = work
    artifact(service)
    artifact(service)
    first, second = inventory(manager)
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        manager.remove(replace(first, receipt=second.receipt))
    assert inventory(manager) == (first, second)


@pytest.mark.parametrize(
    "change",
    [
        "bytes",
        "same-bytes-replacement",
        "hardlink",
        "unknown-child",
        "receipt",
        "missing",
    ],
)
def test_review_changes_are_rechecked_without_deleting_other_files(work, change):
    service, manager = work
    path = artifact(service)
    (item,) = inventory(manager)
    original = path.read_bytes()
    if change == "bytes":
        path.write_bytes(b"independent changed bytes")
    elif change == "same-bytes-replacement":
        path.unlink()
        write_private(path, original)
    elif change == "hardlink":
        os.link(path, path.parent / "linked.conf")
    elif change == "unknown-child":
        write_private(path.parent / "unknown.conf", b"preserve")
    elif change == "receipt":
        raw = json.loads(Path(item.receipt).read_bytes())
        raw["path"] = "../external.conf"
        Path(item.receipt).write_text(json.dumps(raw))
    else:
        path.unlink()
    with pytest.raises((OperationError, ValueError)):
        manager.remove(item)
    assert Path(item.receipt).exists()
    if change != "missing":
        assert path.exists()


@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("legacy", [False, True])
def test_pending_and_bound_files_preserved_without_credentials(
    work, source, mode, legacy
):
    service, manager = work
    path = artifact(service)
    (item,) = inventory(manager)
    if legacy:
        Path(item.receipt).unlink()
        (item,) = inventory(manager)
        assert item.state == WorkState.UNVERIFIED
    binding = ConfigBinding(
        str(uuid4()),
        source,
        str(path),
        str(path.parent),
        replace(observe(path), protection=mode),
    )
    service.repository.save(binding, None)
    pending = PendingConfig(
        str(uuid4()),
        binding,
        binding,
        str(path),
        digest(path.read_bytes()),
        "commit_intent",
    )
    service.repository.begin(pending)
    (fresh,) = inventory(manager)
    assert fresh.state == WorkState.RECOVERY and not fresh.can_remove
    with pytest.raises(OperationError):
        manager.remove(item, allow_unverified=legacy)
    assert service.repository.pending() == pending
    assert path.read_bytes() == b"[local]\ntype = local\n"


@pytest.mark.parametrize("reference", ["backup", "inactive", "history"])
def test_retained_references_distinguish_recovery_from_closed_history(work, reference):
    service, manager = work
    path = artifact(service)
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        str(path),
        str(path.parent),
        observe(path),
    )
    if reference == "backup":
        backup = ConfigBackup(
            str(uuid4()),
            binding,
            str(path),
            digest(path.read_bytes()),
            "2026-11-08T00:00:00+00:00",
        )
        service.repository.add_backup(backup)
    elif reference == "inactive":
        with service.repository.connect() as connection:
            connection.execute(
                "INSERT INTO identities VALUES(?,?)",
                (binding.config_id, encode(binding)),
            )
    else:
        pending = PendingConfig(
            str(uuid4()),
            binding,
            binding,
            str(path),
            digest(path.read_bytes()),
            "written",
        )
        with service.repository.connect() as connection:
            connection.execute(
                "INSERT INTO history VALUES(?,?)",
                (pending.operation_id, encode(pending)),
            )
    (item,) = inventory(manager)
    assert item.removable is (reference == "history")
    assert item.history is (reference == "history")
    if reference == "history":
        manager.remove(item)
        with service.repository.connect() as connection:
            assert connection.execute("SELECT count(*) FROM history").fetchone()[0] == 1


@pytest.mark.parametrize(
    "kind", [kind for kind in WorkKind if kind != WorkKind.UNKNOWN]
)
def test_legacy_generated_entries_require_explicit_removal(work, kind):
    service, manager = work
    path = artifact(service, kind)
    (item,) = inventory(manager)
    Path(item.receipt).unlink()
    (item,) = inventory(manager)
    assert item.state == WorkState.UNVERIFIED and item.can_remove
    with pytest.raises(OperationError):
        manager.remove(item)
    assert path.exists()
    manager.remove(item, allow_unverified=True)
    assert not path.exists() and inventory(manager) == ()


def test_legacy_empty_folder_can_be_removed_but_not_replaced_folder(work):
    service, manager = work
    path = artifact(service, WorkKind.TEST)
    (item,) = inventory(manager)
    Path(item.receipt).unlink()
    path.unlink()
    (item,) = inventory(manager)
    assert item.state == WorkState.UNVERIFIED and item.can_remove
    previous = path.parent.rename(path.parent.with_name("earlier"))
    prepare_private_directory(path.parent)
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        manager.remove(item, allow_unverified=True)
    items = {Path(item.path): item for item in inventory(manager)}
    assert not items[previous].can_remove
    manager.remove(items[path.parent], allow_unverified=True)
    assert previous.exists() and not path.parent.exists()


def test_legacy_folder_with_unexpected_child_is_preserved(work):
    service, manager = work
    path = artifact(service)
    (item,) = inventory(manager)
    Path(item.receipt).unlink()
    (item,) = inventory(manager)
    extra = path.with_name("notes.conf")
    write_private(extra, b"preserve")
    with pytest.raises(OperationError):
        manager.remove(item, allow_unverified=True)
    (fresh,) = inventory(manager)
    assert fresh.state == WorkState.UNKNOWN and not fresh.can_remove
    assert path.exists() and extra.read_bytes() == b"preserve"


def test_missing_payload_can_remove_only_receipt_and_empty_folder(work):
    service, manager = work
    path = artifact(service)
    path.unlink()
    (item,) = inventory(manager)
    assert item.removable and not item.modified_at
    manager.remove(item)
    assert not path.parent.exists()


def test_changed_unowned_payload_requires_new_review_and_explicit_removal(work):
    service, manager = work
    path = artifact(service)
    path.write_bytes(b"later external change")
    (item,) = inventory(manager)
    assert item.state == WorkState.UNVERIFIED and item.can_remove
    with pytest.raises(OperationError):
        manager.remove(item)
    path.write_bytes(b"changed again since review")
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        manager.remove(item, allow_unverified=True)
    (fresh,) = inventory(manager)
    manager.remove(fresh, allow_unverified=True)
    assert not path.exists()


def test_copied_receipt_cannot_bypass_an_active_owner(work):
    service, manager = work
    path = artifact(service, active=True)
    try:
        original = config_work.receipt_path(service.repository.directory, path)
        duplicate = original.with_name(f"{uuid4()}.json")
        write_private(duplicate, original.read_bytes())
        items = inventory(manager)
        assert len(items) == 2 and not any(item.removable for item in items)
        assert {item.state for item in items} == {WorkState.ACTIVE, WorkState.UNKNOWN}
    finally:
        config_work.release(service.repository.directory, path)


def test_unused_work_file_can_be_removed_with_other_workloads(work):
    service, manager = work
    path = artifact(service)
    (item,) = inventory(manager)
    service.workloads = lambda: True
    manager.remove(item)
    assert not path.exists() and not Path(item.receipt).exists()


def test_failed_deletion_preserves_receipt(work, monkeypatch):
    service, manager = work
    path = artifact(service)
    (item,) = inventory(manager)

    def fail(*args, **kwargs):
        raise OperationError(Issue.CLEANUP)

    monkeypatch.setattr("btclone.application.config_work.dispose_leaf", fail)
    with pytest.raises(OperationError, match=Issue.CLEANUP):
        manager.remove(item)
    assert path.exists() and Path(item.receipt).exists()


def test_empty_inventory_does_not_create_storage_and_cancel_is_honored(work):
    service, manager = work
    assert inventory(manager) == ()
    assert not (service.repository.directory / "config-work").exists()
    artifact(service)
    (item,) = inventory(manager)
    service.cancel.set()
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        inventory(manager)
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        manager.remove(item)
    assert Path(item.path).exists()


def test_file_replacement_at_delete_is_rejected_by_held_identity_check(
    work, monkeypatch
):
    service, manager = work
    path = artifact(service)
    (item,) = inventory(manager)
    from btclone.infrastructure.owned_files import dispose_leaf

    def replaced(target, **kwargs):
        if target == path:
            data = target.read_bytes()
            target.unlink()
            write_private(target, data)
        return dispose_leaf(target, **kwargs)

    monkeypatch.setattr("btclone.application.config_work.dispose_leaf", replaced)
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        manager.remove(item)
    assert path.exists() and Path(item.receipt).exists()


def test_inventory_pages_can_be_cleaned_and_refreshed_without_duplicates(
    work, monkeypatch
):
    service, manager = work
    paths = {str(artifact(service)) for _ in range(3)}
    monkeypatch.setattr("btclone.application.config_work.PAGE_SIZE", 2)
    with closing(manager.start_scan()) as scan:
        page = manager.page(scan)
        assert len(page.items) == 2 and page.has_more
        assert len(manager.page(scan).items) == 1
    items = inventory(manager)
    assert len(items) == 3 and {item.path for item in items} == paths
    manager.remove(items[0])
    remaining = inventory(manager)
    assert len(remaining) == 2 and all(item.path != items[0].path for item in remaining)


def test_batch_reports_stale_and_damaged_entries_and_keeps_processing(work):
    service, manager = work
    stale = artifact(service)
    damaged = artifact(service, WorkKind.TEST)
    unused = artifact(service, WorkKind.AUTH)
    items = {Path(item.path): item for item in inventory(manager)}
    stale.write_bytes(b"externally changed")
    receipt = Path(items[damaged].receipt)
    receipt.write_bytes(b"{")

    results = manager.remove_many(tuple(items[p] for p in (stale, damaged, unused)))

    assert [(Path(result.path), result.issue) for result in results] == [
        (stale, Issue.CONFIG_CONFLICT),
        (damaged, Issue.CLEANUP),
        (unused, Issue.NONE),
    ]
    assert stale.read_bytes() == b"externally changed"
    assert damaged.exists() and receipt.exists()
    assert not unused.exists() and not Path(items[unused].receipt).exists()


def test_filtered_scan_reaches_legacy_entry_beyond_former_inventory_limit(work):
    service, manager = work
    root = service.repository.directory
    legacy = artifact(service, WorkKind.TEST)
    config_work.receipt_path(root, legacy).unlink()
    active = artifact(service, active=True)
    try:
        for index in range(1001):
            (root / "config-work" / f"unknown-{index}").touch()
        with closing(manager.start_scan()) as scan:
            first = manager.page(scan, removable_only=True)
            assert first.has_more and not first.items
        all_items = inventory(manager)
        assert len(all_items) == 1003
        assert any(
            item.path == str(active) and not item.can_remove for item in all_items
        )
        (item,) = inventory(manager, removable_only=True)
        assert item.path == str(legacy.parent) and item.state == WorkState.UNVERIFIED
        manager.remove(item, allow_unverified=True)
        assert active.exists() and not legacy.exists()
        assert len(list((root / "config-work").iterdir())) == 1002
    finally:
        config_work.release(root, active)
