"""Native inputs preserve upstream defaults and accept nonexclusive values."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from uuid import uuid4

import pytest
import win32con
import win32gui
import wx
from test_crypt_remotes_integration import ready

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
def test_suggestions_preserve_defaults_and_saved_values(app, language, stored):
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
        assert isinstance(field.control, wx.TextCtrl) and field.control.IsEditable()
        suggestions = field.suggestions
        assert isinstance(suggestions, wx.Choice)
        handle = suggestions.GetHandle()
        assert win32gui.GetClassName(handle) == "ComboBox"
        assert (
            win32gui.GetWindowLong(handle, win32con.GWL_STYLE) & 3
            == win32con.CBS_DROPDOWNLIST
        )
        children = field.control.GetParent().GetChildren()
        for control in (field.control, suggestions):
            label = children[children.index(control) - 1]
            assert isinstance(label, wx.StaticText) and label.GetLabel()
        assert field.value() == (stored or "other")
        form.collect()
        assert not form.parameters and not form.removed
        select_suggestion(suggestions, field.choices.index("nextcloud"))
        assert suggestions.GetStringSelection() == display
        form.collect()
        assert form.parameters == {"vendor": "nextcloud"}
        field.control.SetValue("typed-custom")
        assert suggestions.GetSelection() == wx.NOT_FOUND
        form.collect()
        assert form.parameters == {"vendor": "typed-custom"}
        select_suggestion(suggestions, 0)
        form.collect()
        assert not form.parameters
        assert form.removed == (("vendor",) if stored is not None else ())
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


def select_suggestion(choice: wx.Choice, index: int) -> None:
    choice.SetSelection(index)
    event = wx.CommandEvent(wx.EVT_CHOICE.typeId, choice.GetId())
    event.SetInt(index)
    choice.GetEventHandler().ProcessEvent(event)


@pytest.mark.native
@pytest.mark.parametrize(
    ("kind", "saved", "display"),
    [("SizeSuffix", "16Mi", "16Mi"), ("Duration", "-1", "-1s")],
)
def test_numeric_off_suggestion_preserves_saved_values(app, kind, saved, display):
    parent = wx.Frame(None)
    option = Option(
        "limit", "", kind=kind, default="off", examples=(("off", ""), (saved, ""))
    )
    provider = Provider("fixture", "Fixture", (option,))
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "saved", provider.name)
    form = RemoteForm(
        parent,
        RemoteEditor(remote, provider, {"limit": saved}, frozenset({"limit"})),
        Translation(Language.ENGLISH).gettext,
    )
    try:
        field = form.inputs["limit", ""]
        assert field.control.GetValue() == display
        assert field.suggestions.GetSelection() == field.choices.index(saved)
        form.collect()
        assert not form.parameters and not form.removed
        select_suggestion(field.suggestions, field.choices.index("off"))
        assert field.control.GetValue() == "-1"
        assert field.suggestions.GetStringSelection() == "-1"
        form.collect()
        assert form.parameters == {"limit": "off"}
        select_suggestion(field.suggestions, 0)
        form.collect()
        assert not form.parameters and form.removed == ("limit",)
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_numeric_off_edit_round_trips_through_real_rclone(
    app, configs, monkeypatch, mode
):
    def prepare():
        service, remotes, _ = ready(
            configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
        )
        remotes.begin(
            "fixture-http",
            "http",
            {"url": "https://example.invalid", "no_head_size": "16Mi"},
        )
        remote = next(row for row in remotes.list() if row.name == "fixture-http")
        return service, remotes, remote, remotes.editor(remote)

    with ThreadPoolExecutor(max_workers=1) as worker:
        service, remotes, remote, editor = worker.submit(prepare).result()
        parent = wx.Frame(None)
        form = RemoteForm(parent, editor, Translation(Language.ENGLISH).gettext)
        try:
            field = form.inputs["no_head_size", ""]
            field.control.SetValue("-1")
            form.collect()
            assert form.parameters == {"no_head_size": "off"}
            worker.submit(
                remotes.begin, remote.name, remote.backend, form.parameters, remote
            ).result()
        finally:
            form.dispose()
            parent.Destroy()
            app.Yield()

        def read_back():
            binding = service.verified_active()
            assert binding.observation.protection == mode
            assert service.definitions(binding)[remote.name]["no_head_size"] == "off"
            return remotes.editor(
                next(row for row in remotes.list() if row.name == remote.name)
            )

        saved = worker.submit(read_back).result()
    parent = wx.Frame(None)
    form = RemoteForm(parent, saved, Translation(Language.ENGLISH).gettext)
    try:
        assert form.inputs["no_head_size", ""].control.GetValue() == "-1"
        form.collect()
        assert not form.parameters and not form.removed
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_custom_values_use_inline_validation(app):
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
    form = RemoteForm(parent, RemoteEditor(None, provider, {}), lambda text: text)
    field = form.inputs["port", ""]
    try:
        assert isinstance(field.control, wx.TextCtrl)
        field.control.SetValue("2022")
        form.collect()
        assert form.parameters == {"port": "2022"}
        field.control.SetValue("invalid-port")
        with pytest.raises(OperationError):
            form.collect()
        field.control.SetValue("22")
        form.collect()
        assert not form.parameters and not form.removed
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
        assert field.value() == "" and field.suggestions is None
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("examples", [(), (("suggested-file", ""),)])
def test_file_picker_preserves_text_with_or_without_suggestions(
    app, examples, monkeypatch
):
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
@pytest.mark.parametrize(("backend", "key"), [("seafile", "url"), ("webdav", "vendor")])
def test_actual_rclone_suggestions_allow_inline_custom_values(
    app, configs, backend, key
):
    service, _root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT, None
    )
    providers = RemoteService(service).registry(service.verified_active())
    provider = next(item for item in providers if item.name == backend)
    parent = wx.Frame(None)
    form = RemoteForm(
        parent,
        RemoteEditor(None, provider, {}),
        lambda text: text,
        initial_name="new-remote",
    )
    try:
        form.validate(wx.CommandEvent())
        assert form.step == 0 and form.invalid_input is form.inputs["url", ""]
        field = form.inputs[key, ""]
        assert isinstance(field.control, wx.TextCtrl) and field.control.IsEditable()
        assert field.suggestions is not None
        assert field.value() == ""
        url = "https://server.example.invalid/storage"
        expected = {"url": url}
        form.inputs["url", ""].control.SetValue(url)
        if backend == "seafile":
            form.inputs["user", ""].control.SetValue("fixture-user")
            expected["user"] = "fixture-user"
        else:
            field.control.SetValue("custom-vendor")
            expected["vendor"] = "custom-vendor"
        form.validate(wx.CommandEvent())
        assert form.step == 1 and form.parameters == expected
        assert all(value not in form.review.GetValue() for value in expected.values())
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()
