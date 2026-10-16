"""Real rclone metadata/readback and native edit fields across config modes."""

from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
import win32con
import win32gui
import wx

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_editing import visible_value
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.domain.remotes import Provider, Remote, RemoteEditor
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.provider_metadata import option
from btclone.ui.remote_form import RemoteForm


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.parametrize(
    "value,visible",
    [
        ("https://example.invalid/dav/remote.php", True),
        ("https://[::1]:8443/dav", True),
        ("custom+scheme://example.invalid/path", True),
        ("fixture-user", True),
        ("127.0.0.1", True),
        ("", True),
        ("https://user:password@example.invalid/dav", False),
        ("https://user@example.invalid/dav", False),
        ("https://@example.invalid/dav", False),
        ("https://example.invalid/dav?sig=private", False),
        ("https://example.invalid/dav#private", False),
        ("https://[broken/dav", False),
        ("https:///missing-host", False),
        ("https://:8443/missing-host", False),
        ("prefix https://example.invalid/dav", False),
        ("https://example.invalid/path/https://user:password@other.invalid", False),
        ("https://example.invalid/ https://user:password@other.invalid", False),
    ],
)
def test_editor_uri_visibility_without_backend_or_field_allowlists(value, visible):
    assert visible_value(value) is visible


@pytest.mark.native
def test_unfamiliar_sensitive_field_uses_native_metadata(app):
    parent = wx.Frame(None)
    field = option({"Name": "future_account", "Sensitive": True, "IsPassword": False})
    identity = str(uuid4())
    form = RemoteForm(
        parent,
        RemoteEditor(
            Remote(identity, identity, "a" * 64, "future-remote", "future_backend"),
            Provider("future_backend", "", (field,)),
            {field.name: "stored-account"},
            frozenset({field.name}),
        ),
        lambda text: text,
    )
    try:
        input_ = form.inputs[field.name, ""]
        assert input_.value() == "stored-account"
        assert not input_.control.GetWindowStyle() & wx.TE_PASSWORD
        form.collect()
        assert not form.parameters and not form.removed
        input_.control.ChangeValue("replacement-account")
        form.collect()
        assert form.parameters == {field.name: "replacement-account"}
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_native_editor_values_and_changed_only_save(
    app, configs, monkeypatch, mode, source
):
    service, root = configs
    transactions = ConfigTransactions(service)
    if source == ConfigSourceMode.MANAGED_PRIVATE:
        transactions.create(
            None,
            source,
            mode,
            "Edit-test-unlock-ä!" if mode == ConfigProtectionMode.ENCRYPTED else None,
        )
    else:
        path = root / "external ü.conf"
        write_private(path, b"[untouched]\ntype = local\nunknown_option = preserved\n")
        if source == ConfigSourceMode.RCLONE_DEFAULT:
            monkeypatch.setenv("RCLONE_CONFIG", str(path))
        service.accept(service.inspect(path, source, root).binding)
        if mode == ConfigProtectionMode.ENCRYPTED:
            transactions.change_protection(mode, "Edit-test-unlock-ä!")
    if mode == ConfigProtectionMode.PLAINTEXT:
        monkeypatch.setattr(
            "btclone.infrastructure.credentials.backend",
            lambda: pytest.fail("Plaintext editor accessed keyring"),
        )
    remotes = RemoteService(service)
    passwords = {
        "webdav": "Fixture-backend-secret!",
        "sftp": "Grüße-密码-e\u0301!",
        "ftp": "🔑-пароль-***",
    }
    for backend in ("webdav", "sftp", "ftp"):
        endpoint = "url" if backend == "webdav" else "host"
        address = "https://example.invalid/dav" if backend == "webdav" else "127.0.0.1"
        remotes.begin(
            backend + "-fixture",
            backend,
            {
                endpoint: address,
                "user": "stored-user",
                "pass": passwords[backend],
            },
        )
    parent = wx.Frame(None)
    try:
        for backend in ("webdav", "sftp", "ftp"):
            remote = next(r for r in remotes.list() if r.name == backend + "-fixture")
            endpoint = "url" if remote.backend == "webdav" else "host"
            path = Path(service.repository.active().path)
            original_bytes = path.read_bytes()
            definitions = service.definitions(service.verified_active())
            model = remotes.editor(remote)
            assert model.values[endpoint] == definitions[remote.name][endpoint]
            assert model.values["user"] == "stored-user"
            assert model.provider.option("user").sensitive
            assert not model.provider.option("user").password
            assert model.provider.option("pass").password
            assert "pass" not in model.values
            assert model.passwords["pass"] == passwords[backend]
            assert not remotes.editor(remote, diagnostics=True).values
            assert not remotes.editor(remote, diagnostics=True).passwords
            for language in (Language.ENGLISH, Language.GERMAN):
                form = RemoteForm(
                    parent,
                    replace(model, passwords=dict(model.passwords)),
                    Translation(language).gettext,
                )
                try:
                    form.Show()
                    form.show_step(1)
                    app.Yield()
                    for name in (endpoint, "user", "pass"):
                        input_ = form.inputs[name, ""]
                        control = input_.control
                        assert win32gui.GetClassName(control.GetHandle()) == "Edit"
                        style = win32gui.GetWindowLong(
                            control.GetHandle(), win32con.GWL_STYLE
                        )
                        assert bool(style & win32con.ES_PASSWORD) == (name == "pass")
                        siblings = list(control.GetParent().GetChildren())
                        label = siblings[siblings.index(control) - 1]
                        assert isinstance(label, wx.StaticText) and label.GetLabel()
                        assert input_.value() == (
                            passwords[backend] if name == "pass" else model.values[name]
                        )
                    form.collect()
                    assert not form.parameters and not form.removed
                    password_input = form.inputs["pass", ""]
                    assert password_input.value() == passwords[backend]
                    assert passwords[backend] not in password_input.notice.GetLabel()
                    form.inputs["user", ""].control.ChangeValue("changed-user")
                    form.collect()
                    assert form.parameters == {"user": "changed-user"}
                    form.inputs["user", ""].control.ChangeValue("stored-user")
                    form.collect()
                    assert not form.parameters and not form.removed
                finally:
                    form.dispose()
                    app.Yield()
            assert path.read_bytes() == original_bytes
            assert not service.repository.pending()
            changed_address = (
                "https://example.invalid/new-dav" if endpoint == "url" else "127.0.0.2"
            )
            result = remotes.begin(
                remote.name,
                remote.backend,
                {endpoint: changed_address, "user": "changed-user"},
                remote,
            )
            saved = service.definitions(service.verified_active())
            expected = {
                **definitions[remote.name],
                endpoint: changed_address,
                "user": "changed-user",
            }
            assert saved[remote.name] == expected
            assert {k: v for k, v in saved.items() if k != remote.name} == {
                k: v for k, v in definitions.items() if k != remote.name
            }
            current = next(r for r in result.remotes if r.name == remote.name)
            assert current.remote_id == remote.remote_id
            assert remotes.editor(current).values[endpoint] == changed_address
            assert service.repository.active().observation.protection == mode
            assert service.repository.active().path == str(path)
    finally:
        parent.Destroy()
        app.Yield()
