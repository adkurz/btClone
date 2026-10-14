"""Product identity, isolated storage and exact credential namespaces."""

import threading
from dataclasses import asdict
from importlib.metadata import distribution
from pathlib import Path
from uuid import uuid4

import pytest

from btclone.application.configurations import ConfigBindingService
from btclone.domain.configuration import CredentialReference
from btclone.domain.models import Issue, Language, OperationError
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.installation_files import InstallationFiles
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.paths import application_directory, prepare_directory


def test_installed_metadata_and_entry_point():
    package = distribution("btclone")
    assert package.metadata["Name"] == "btclone"
    entry = next(
        entry for entry in package.entry_points if entry.group == "gui_scripts"
    )
    assert (entry.name, entry.value) == ("btclone", "btclone.main:main")


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_product_name_in_real_catalog(language):
    assert Translation(language).gettext("btClone") == "btClone"


@pytest.mark.parametrize("suffix", ["", "Dependencies"])
def test_fresh_storage_uses_product_name_without_creating_files(workspace, suffix):
    assert application_directory(workspace, suffix=suffix) == workspace / (
        "btClone" + suffix
    )
    assert not workspace.exists()


@pytest.mark.parametrize("suffix", ["", "Dependencies"])
def test_other_product_storage_is_never_selected(workspace, suffix):
    prepare_directory(workspace)
    other = workspace / ("OtherProduct" + suffix)
    prepare_directory(other)
    evidence = other / "pending.json"
    evidence.write_bytes(b"preserve")
    current = workspace / ("btClone" + suffix)
    assert application_directory(workspace, suffix=suffix) == current
    assert not current.exists()
    prepare_directory(current)
    assert application_directory(workspace, suffix=suffix) == current
    assert evidence.read_bytes() == b"preserve"


def test_non_directory_product_storage_is_rejected(workspace):
    prepare_directory(workspace)
    path = workspace / "btClone"
    path.write_bytes(b"retained")
    with pytest.raises(OperationError) as failure:
        application_directory(workspace)
    assert failure.value.issue == Issue.STATE_STORAGE
    assert path.read_bytes() == b"retained"


@pytest.mark.parametrize("failure", [PermissionError("denied"), OSError("unreadable")])
def test_unreadable_storage_is_not_treated_as_absent(workspace, monkeypatch, failure):
    original = Path.lstat

    def inspect(path, *args, **kwargs):
        if path == workspace / "btClone":
            raise failure
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", inspect)
    with pytest.raises(OperationError) as result:
        application_directory(workspace)
    assert result.value.issue == Issue.STATE_STORAGE
    assert not workspace.exists()


@pytest.mark.parametrize(
    "namespace", ["OtherProduct", "OtherProduct-test-123", "btclone", "btClone/invalid"]
)
def test_foreign_credential_namespaces_are_rejected(namespace):
    with pytest.raises(ValueError, match="Invalid credential namespace"):
        CredentialReference(str(uuid4()), str(uuid4()), namespace)


def test_product_vault_references_survive_repository_round_trip(workspace, monkeypatch):
    prepare_directory(workspace)
    reference = CredentialReference.new(str(uuid4()))
    repository = ConfigRepository(workspace / "state")
    repository.retain_reference(reference)
    monkeypatch.setattr(
        "btclone.infrastructure.credentials.backend",
        lambda: pytest.fail("Reading metadata must not probe the vault"),
    )
    reopened = ConfigRepository(repository.directory)
    assert tuple(reopened.references()) == (reference,)
    assert CredentialReference(**asdict(reference)).service == reference.service
    service = ConfigBindingService(
        reopened, WindowsCredentialStore(), threading.Event(), workspace / "private"
    )
    assert service.namespace == "btClone"
    assert CredentialReference.new(
        reference.config_id, service.namespace
    ).service.startswith("btClone/config/")


def test_dependency_root_uses_product_name(workspace, monkeypatch):
    prepare_directory(workspace)
    monkeypatch.setattr(
        "btclone.infrastructure.installation_files.state_directory",
        lambda: workspace / "btClone",
    )
    files = InstallationFiles(workspace)
    assert files.program_root == workspace / "Programs/btCloneDependencies"
    assert files.destination("1.75.2") == files.program_root / "rclone/1.75.2"
    assert not files.program_root.exists()


def test_windows_version_resource_names():
    from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file

    resource = (
        Path(__file__).resolve().parents[1]
        / "src/btclone/resources/windows_version_info.txt"
    )
    version = load_version_info_from_text_file(str(resource))
    strings = version.kids[0].kids[0].kids
    values = {entry.name: entry.val for entry in strings}
    assert (
        values["ProductName"]
        == values["FileDescription"]
        == values["InternalName"]
        == "btClone"
    )
    assert values["OriginalFilename"] == "btClone.exe"
