"""Real Windows dropdowns preserve upstream defaults and nonexclusive values."""

from unittest.mock import Mock
from uuid import uuid4

import pytest
import win32con
import win32gui
import wx

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language, OperationError
from btclone.domain.remotes import Option, Provider, Remote, RemoteEditor
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.remote_metadata_text import RemoteMetadataText
from btclone.ui.remote_form import RemoteForm


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("stored", [None, "other", "existing-custom"])
def test_native_dropdown_preserves_defaults_and_saved_values(app, language, stored):
    parent = wx.Frame(None)
    provider = Provider(
        "webdav",
        "WebDAV",
        (
            Option(
                "vendor",
                "",
                default="other",
                examples=(("other", ""), ("nextcloud", "")),
            ),
        ),
    )
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "saved", "webdav")
    display = "Nextcloud server"
    catalog = Mock()
    catalog.pgettext.side_effect = lambda context, source: (
        display if context == "webdav/vendor/choice/''/'nextcloud'" else source
    )
    form = RemoteForm(
        parent,
        RemoteEditor(
            remote if stored is not None else None,
            provider,
            {"vendor": stored} if stored is not None else {},
            frozenset({"vendor"}) if stored is not None else frozenset(),
        ),
        Translation(language).gettext,
        metadata=RemoteMetadataText(provider.name, catalog),
    )
    try:
        field = form.inputs["vendor", ""]
        assert isinstance(field.control, wx.Choice)
        handle = field.control.GetHandle()
        assert win32gui.GetClassName(handle) == "ComboBox"
        assert (
            win32gui.GetWindowLong(handle, win32con.GWL_STYLE) & 3
            == win32con.CBS_DROPDOWNLIST
        )
        children = field.control.GetParent().GetChildren()
        label = children[children.index(field.control) - 1]
        assert isinstance(label, wx.StaticText) and label.GetLabel()
        assert field.value() == (stored or "other")
        form.collect()
        assert not form.parameters and not form.removed
        field.control.SetSelection(field.choices.index("nextcloud"))
        assert field.control.GetStringSelection() == display
        form.collect()
        assert form.parameters == {"vendor": "nextcloud"}
        field.control.SetSelection(0)
        form.collect()
        assert not form.parameters
        assert form.removed == (("vendor",) if stored is not None else ())
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("result", [wx.ID_OK, wx.ID_CANCEL])
def test_custom_values_use_labelled_details_and_respect_cancel(
    app, language, result, monkeypatch
):
    parent = wx.Frame(None)
    provider = Provider(
        "fixture",
        "Fixture",
        (
            Option(
                "port",
                "",
                kind="int",
                default="22",
                examples=(("22", ""), ("2222", "")),
            ),
        ),
    )
    translate = Translation(language).gettext
    form = RemoteForm(parent, RemoteEditor(None, provider, {}), translate)
    field = form.inputs["port", ""]
    answer = "2022"

    def choose(dialog):
        controls = [
            child
            for child in dialog.GetChildren()
            if isinstance(child, wx.TextCtrl) and child.IsEditable()
        ]
        assert len(controls) == 1
        children = dialog.GetChildren()
        assert children[children.index(controls[0]) - 1].GetLabel() == translate(
            "Custom value"
        )
        controls[0].ChangeValue(answer)
        return result

    monkeypatch.setattr(wx.Dialog, "ShowModal", choose)
    try:
        field.show_details(wx.CommandEvent())
        assert field.value() == (answer if result == wx.ID_OK else "22")
        form.collect()
        assert form.parameters == ({"port": answer} if result == wx.ID_OK else {})
        if result == wx.ID_OK:
            answer = "invalid-port"
            field.show_details(wx.CommandEvent())
            with pytest.raises(OperationError):
                form.collect()
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_secret_examples_remain_password_fields(app):
    parent = wx.Frame(None)
    provider = Provider(
        "fixture",
        "Fixture",
        (Option("pass", "", password=True, examples=(("example", ""),)),),
    )
    form = RemoteForm(parent, RemoteEditor(None, provider, {}), lambda text: text)
    try:
        field = form.inputs["pass", ""]
        assert isinstance(field.control, wx.TextCtrl)
        assert field.control.HasFlag(wx.TE_PASSWORD)
        assert field.value() == "" and not field.allows_custom
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("examples", [(), (("suggested-file", ""),)])
def test_file_picker_preserves_text_and_dropdown_inputs(app, examples, monkeypatch):
    parent = wx.Frame(None)
    provider = Provider("sftp", "SFTP", (Option("key_file", "", examples=examples),))
    form = RemoteForm(parent, RemoteEditor(None, provider, {}), lambda text: text)
    chosen = r"C:\fixture\private key ü.pem"
    monkeypatch.setattr(wx.FileDialog, "ShowModal", lambda dialog: wx.ID_OK)
    monkeypatch.setattr(wx.FileDialog, "GetPath", lambda dialog: chosen)
    try:
        field = form.inputs["key_file", ""]
        browse = next(
            child
            for child in field.control.GetParent().GetChildren()
            if isinstance(child, wx.Button) and child.GetLabel() == "Choose file..."
        )
        browse.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.EVT_BUTTON.typeId, browse.GetId())
        )
        form.collect()
        assert field.value() == chosen
        assert form.parameters == {"key_file": chosen}
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.integration
def test_actual_rclone_webdav_metadata_uses_native_choices(app, configs):
    service, _root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT, None
    )
    providers = RemoteService(service).registry(service.verified_active())
    provider = next(item for item in providers if item.name == "webdav")
    parent = wx.Frame(None)
    form = RemoteForm(parent, RemoteEditor(None, provider, {}), lambda text: text)
    try:
        assert isinstance(form.inputs["vendor", ""].control, wx.Choice)
        for field in form.inputs.values():
            assert not isinstance(field.control, wx.ComboBox)
            if field.option.examples and not field.option.secret:
                assert isinstance(field.control, wx.Choice)
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()
