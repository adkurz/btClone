"""Public backend identifiers retain real names without exposing option values."""

import pytest
import wx
from test_native import app as app

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
)
from btclone.domain.models import Language, OperationError
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.config_rc import metadata
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.provider_metadata import providers
from btclone.infrastructure.remote_repository import safe_backend
from btclone.ui.config_dialog import ConfigurationDialog


@pytest.mark.parametrize(
    "name",
    ["local", "google cloud storage", "google photos", "future_backend2", "a" * 128],
)
def test_backend_identifier_preserved_across_public_boundaries(name):
    assert safe_backend(name) == name
    assert metadata({"fixture": {"type": name, "token": "private"}})[0].backend == name
    assert providers({"providers": [{"Name": name}]})[0].name == name


@pytest.mark.parametrize(
    "name",
    [
        "",
        "9backend",
        "UPPERCASE",
        "secret\nvalue",
        "secret\rvalue",
        "secret\tvalue",
        "secret\0value",
        "secret\x7fvalue",
        "backend\u202evalue",
        "https://example.invalid/?token=private",
        "a" * 129,
    ],
)
def test_backend_identifier_rejects_untrusted_or_oversized_values(name):
    assert safe_backend(name) == ""
    assert metadata({"fixture": {"type": name, "token": "private"}})[0].backend == ""
    with pytest.raises(OperationError):
        providers({"providers": [{"Name": name}]})


@pytest.mark.integration
@pytest.mark.native
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_spaced_provider_metadata_reaches_native_views_unchanged(
    app, configs, monkeypatch, mode, source
):
    service, root = configs
    if mode == ConfigProtectionMode.PLAINTEXT:
        monkeypatch.setattr(
            "btclone.infrastructure.credentials.backend",
            lambda: pytest.fail("Plaintext metadata must not access keyring"),
        )
    if source == ConfigSourceMode.MANAGED_PRIVATE:
        prepare_directory(service.private_directory)
        path = service.private_directory / "public provider names ü.conf"
    else:
        path = root / "external provider names ü.conf"
    write_private(
        path,
        b"[cloud]\ntype = google cloud storage\ntoken = private-metadata-fixture\n"
        b"\n[local]\ntype = local\n",
    )
    if source == ConfigSourceMode.RCLONE_DEFAULT:
        monkeypatch.setenv("RCLONE_CONFIG", str(path))
    service.accept(service.inspect(path, source, root).binding)
    if mode == ConfigProtectionMode.ENCRYPTED:
        ConfigTransactions(service).change_protection(mode, "Metadata-test-unlock!")
    binding = service.repository.active()
    original = path.read_bytes()
    remotes = RemoteService(service)
    registry = remotes.registry(binding)
    assert "google cloud storage" in {provider.name for provider in registry}
    expected = {"cloud": "google cloud storage", "local": "local"}
    identities = {remote.name: remote.remote_id for remote in remotes.list()}
    parent = wx.Frame(None)
    try:
        for language in (Language.ENGLISH, Language.GERMAN):
            dialog = ConfigurationDialog(parent, Translation(language))
            try:
                view = service.reload()
                assert {
                    remote.name: remote.backend for remote in view.remotes
                } == expected
                dialog.render(view)
                dialog.Show()
                app.Yield()
                table = dialog.remotes
                assert isinstance(table, wx.ListCtrl) and table.GetColumnCount() == 2
                assert {
                    table.GetItemText(index): table.GetItemText(index, 1)
                    for index in range(table.GetItemCount())
                } == expected
                assert "private-metadata-fixture" not in dialog.details.GetValue()
            finally:
                dialog.Destroy()
                app.Yield()
        assert {
            remote.name: remote.remote_id for remote in remotes.list()
        } == identities
        assert path.read_bytes() == original
        assert service.repository.active().config_id == binding.config_id
        assert service.repository.active().path == str(path)
        assert service.repository.active().observation.protection == mode
    finally:
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_native_unknown_backend_fallback_remains_localized(app, language):
    translation = Translation(language)
    parent = wx.Frame(None)
    dialog = ConfigurationDialog(parent, translation)
    try:
        dialog.render(
            ConfigView(
                None,
                ConfigState.MISSING,
                metadata({"fixture": {"type": "secret\nvalue", "token": "private"}}),
            )
        )
        assert dialog.remotes.GetItemText(0, 1) == translation.gettext(
            "Unknown upstream backend"
        )
        assert "secret" not in dialog.remotes.GetItemText(0, 1)
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
