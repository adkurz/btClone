"""Native remote lifecycle with real rclone, injected user choices and readback."""

import threading
from contextlib import ExitStack
from pathlib import Path

import pytest
import wx
from native_context_helpers import context_command
from native_label_helpers import assert_native_label
from native_remote_helpers import RemoteActions
from native_remote_helpers import remote_window as remote_window
from native_setup_helpers import read_on_worker
from test_native import app as app
from test_native import pump

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language
from btclone.domain.remotes import ConnectionState, Option, Provider, RemoteEditor
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.provider_picker import ProviderPicker
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_name_dialog import RemoteNameDialog
from btclone.ui.remote_text import connection_status, connection_text


def choose_provider(dialog: ProviderPicker, *, name: str) -> int:
    dialog.search.SetValue(name)
    dialog.providers.SetSelection(
        next(i for i, provider in enumerate(dialog.matches) if provider.name == name)
    )
    return wx.ID_OK


def prepare_local_form(actions: RemoteActions) -> None:
    """Create with nounc enabled, then edit the saved value back to false."""
    show_name = RemoteNameDialog.ShowModal
    show_form = RemoteForm.ShowModal

    def enter_new_name(dialog):
        name = "native-created"
        if name in dialog.existing:
            name = "native-cancelled"
        dialog.entry.SetValue(name)
        wx.CallAfter(dialog.accept, wx.CommandEvent())
        return show_name(dialog)

    def change_boolean(form):
        assert threading.get_ident() == actions.gui_thread
        assert form.name == "native-created" and form.step == 0
        option = form.inputs["nounc", ""]
        assert isinstance(option.control, wx.CheckBox)
        assert option.control.GetValue() == (form.editor.remote is not None)
        option.control.SetValue(form.editor.remote is None)
        form.validate(wx.CommandEvent())
        assert form.step == 2
        assert form.parameters == {"nounc": "false" if form.editor.remote else "true"}
        deadline = wx.CallLater(60000, form.EndModal, wx.ID_CANCEL)
        try:
            result = show_form(form)
        finally:
            deadline.Stop()
        assert result == wx.ID_OK
        return result

    actions.patch.setattr(RemoteNameDialog, "ShowModal", enter_new_name)
    actions.patch.setattr(
        ProviderPicker,
        "ShowModal",
        lambda dialog: choose_provider(dialog, name="local"),
    )
    actions.patch.setattr(RemoteForm, "ShowModal", change_boolean)


def check_cancelled_creation(actions: RemoteActions) -> None:
    offered = []

    def cancel_provider(dialog):
        offered.append(dialog.GetTitle())
        return wx.ID_CANCEL

    with actions.patch.context() as patch, actions.unchanged(allow_reads=True):
        patch.setattr(ProviderPicker, "ShowModal", cancel_provider)
        context_command(
            patch, actions.panel.table, actions.controller.captions["remote_create"]
        )
        actions.wait()
        assert offered == [actions.owner._("Choose remote type")]


def check_connections(actions: RemoteActions, root: Path) -> list[str]:
    panel, _ = actions.panel, actions.owner._
    identity = panel.selected().remote_id
    results = []

    def show_result(parent, title, text, **kwargs):
        assert threading.get_ident() == actions.gui_thread
        assert title == _("Remote test result")
        results.append(text)

    def enter_path(dialog, path):
        assert dialog.GetTitle() == _("Read-only remote test")
        dialog.SetValue(str(path))
        return wx.ID_OK

    actions.patch.setattr("btclone.ui.remote_controller.show_details", show_result)
    with actions.patch.context() as patch:
        for index, (path, state) in enumerate(
            ((root, ConnectionState.SUCCESS), (root / "missing", ConnectionState.PATH)),
            1,
        ):
            patch.setattr(
                wx.TextEntryDialog,
                "ShowModal",
                lambda dialog, path=path: enter_path(dialog, path),
            )
            actions.menu("remote_test")
            assert panel.tests[identity].state == state
            assert len(results) == index
            assert "native-created" in results[-1]
            assert connection_text(state, _) in results[-1]
            assert panel.table.GetItemText(0, 2) == connection_status(state, _)
    return results


def check_copy_and_rename(actions: RemoteActions) -> None:
    panel, _ = actions.panel, actions.owner._
    initial = panel.selected().remote_id

    def enter_name(dialog):
        if dialog.GetTitle() == _("Duplicate remote"):
            assert dialog.GetValue() == ""
            dialog.SetValue("native-copy")
        else:
            assert dialog.GetTitle() == _("Rename remote")
            assert dialog.GetValue() == panel.selected().name
            text = next(
                child
                for child in dialog.GetChildren()
                if isinstance(child, wx.TextCtrl)
            )
            assert text.IsEditable()
            text.SetSelection(-1, -1)
            text.WriteText("native-renamed")
            assert text.GetValue() == "native-renamed"
            # Transfer the native edit value as the real OK handler does.
            assert dialog.TransferDataFromWindow()
            assert dialog.GetValue() == "native-renamed"
        return wx.ID_OK

    def cancel_name(dialog):
        enter_name(dialog)
        return wx.ID_CANCEL

    with actions.patch.context() as patch:
        patch.setattr(wx.TextEntryDialog, "ShowModal", cancel_name)
        with actions.unchanged():
            actions.menu("remote_duplicate")
        with actions.unchanged():
            actions.rename_with_f2()
        patch.setattr(wx.TextEntryDialog, "ShowModal", enter_name)
        actions.menu("remote_duplicate")
        assert panel.selected().name == "native-copy"
        assert panel.selected().remote_id != initial
        actions.select("native-created")
        check_occupied_name(actions)
        assert panel.selected().remote_id == initial
        actions.rename_with_f2()
        assert panel.selected().remote_id == initial
        actions.select("native-renamed")
        assert panel.selected().remote_id == initial


def check_occupied_name(actions: RemoteActions) -> None:
    dialogs = []

    def use_occupied_name(dialog):
        dialog.SetValue("native-copy")
        return wx.ID_OK

    def dismiss_error(parent, title, message, diagnostic, details_label):
        dialogs.append((message, diagnostic))

    with actions.patch.context() as patch:
        patch.setattr(wx.TextEntryDialog, "ShowModal", use_occupied_name)
        patch.setattr(actions.owner, "error", actions.show_error)
        patch.setattr("btclone.ui.controller.show_error", dismiss_error)
        actions.rename_with_f2()
    issue, _ = Issue.REMOTE_NAME_EXISTS, actions.owner._
    assert dialogs == [
        (
            issue_text(issue, _),
            _("Safe diagnostic code: %(code)s") % {"code": issue.value},
        )
    ]
    assert {row.name for row in actions.panel.rows} == {"native-created", "native-copy"}


def check_deletion(actions: RemoteActions) -> None:
    confirmations = []
    accepted = False

    def confirm_delete(parent, caption, message):
        confirmations.append((caption, message))
        return accepted

    with actions.patch.context() as patch:
        patch.setattr("btclone.ui.remote_workflows.confirmation", confirm_delete)
        with actions.unchanged():
            actions.menu("remote_delete")
        accepted = True
        actions.menu("remote_delete")
    assert len(confirmations) == 2
    assert all(
        caption == actions.owner._("Remove remote definition")
        and "native-renamed" in message
        for caption, message in confirmations
    )
    assert [row.name for row in actions.panel.rows] == ["native-copy"]


def check_crypt_targets(actions: RemoteActions) -> None:
    """Only the surviving copy may be offered as a target for a new Crypt remote."""
    offered = []
    workflow = actions.controller.workflows
    with actions.patch.context() as patch:
        patch.setattr(
            ProviderPicker,
            "ShowModal",
            lambda dialog: choose_provider(dialog, name="crypt"),
        )
        patch.setattr(workflow, "form", lambda editor, **kwargs: offered.append(editor))
        workflow.create()
        pump(actions.app, lambda: not actions.owner.busy and bool(offered), timeout=45)
        assert not actions.errors
        (editor,) = offered
        assert editor.provider.name == "crypt" and editor.targets == actions.panel.rows


@pytest.mark.native
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_native_real_remote_workflows(app, configs, monkeypatch, remote_window):
    service, root = configs
    owner = remote_window
    actions = RemoteActions(app, owner, monkeypatch)
    panel = actions.panel
    diagnostics = []
    monkeypatch.setattr(
        "btclone.ui.remote_workflows.show_details",
        lambda *args, **kwargs: diagnostics.append(args[-1]),
    )

    def inspect_config():
        return service.inspect(
            Path(service.repository.active().path), ConfigSourceMode.MANAGED_PRIVATE
        )

    owner.configuration.render(read_on_worker(app, owner.remotes, inspect_config))
    assert not owner.remotes.ready and not owner.busy
    owner.configuration.reload()
    actions.wait()
    assert actions.routes == ["core/version", "config/dump"]
    assert panel.rows == () and owner.remotes.allowed("remote_create")

    prepare_local_form(actions)
    before = actions.reloads
    actions.menu("remote_create", expect_form=True)
    assert actions.reloads == before + 1
    assert panel.selected().name == "native-created"
    initial = panel.selected().remote_id
    check_cancelled_creation(actions)

    before = actions.reloads
    actions.menu("remote_edit", expect_form=True)
    assert actions.reloads == before + 1
    assert panel.selected().remote_id == initial
    current = owner.configuration.current
    assert current.remote_rows == panel.rows
    assert current.binding.observation.sha256 == panel.selected().revision
    definitions = read_on_worker(
        app, owner.remotes, lambda: service.definitions(service.verified_active())
    )
    assert definitions["native-created"]["nounc"] == "false"
    results = check_connections(actions, root)
    actions.menu("remote_details")
    assert f"nounc: {owner._('No')}" in diagnostics[-1]

    check_copy_and_rename(actions)
    panel.table.Select(panel.table.GetFirstSelected(), False)
    before = actions.reloads
    actions.menu("remote_refresh")
    assert actions.reloads == before + 1
    assert {remote.name for remote in panel.rows} == {"native-renamed", "native-copy"}
    assert len(results) == 2

    actions.select("native-renamed")
    check_deletion(actions)
    actions.select("native-copy")
    check_crypt_targets(actions)
    owner.remotes.writable = False
    owner.remotes.enable()
    with actions.unchanged():
        actions.menu("remote_create")
    assert [row.name for row in panel.rows] == ["native-copy"]


@pytest.mark.native
@pytest.mark.integration
def test_real_provider_labels_and_empty_sftp_secrets(app, configs):
    service, _root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT, None
    )
    remotes = RemoteService(service)
    providers = {p.name: p for p in remotes.registry(service.verified_active())}
    (saved,) = remotes.begin("saved-local", "local", {"nounc": "true"}).remotes
    edit = remotes.editor(saved)
    translate = Translation(Language.ENGLISH).gettext
    with ExitStack() as cleanup:
        parent = wx.Frame(None)
        cleanup.callback(app.Yield)
        cleanup.callback(parent.Destroy)
        for editor in (RemoteEditor(None, providers["local"], {}), edit):
            form = RemoteForm(parent, editor, translate)
            cleanup.callback(form.dispose)
            assert form.inputs
            for input_ in form.inputs.values():
                control = input_.control
                if isinstance(control, wx.CheckBox):
                    assert control.GetLabel()
                else:
                    assert_native_label(control)
                assert isinstance(input_.details, wx.Button)

        sftp = RemoteForm(parent, RemoteEditor(None, providers["sftp"], {}), translate)
        cleanup.callback(sftp.dispose)
        for field in ("pass", "key_file_pass", "key_pem"):
            control = sftp.inputs[field, ""].control
            assert control.GetWindowStyle() & wx.TE_PASSWORD
            assert control.GetValue() == ""


@pytest.mark.native
@pytest.mark.parametrize("exclusive", [False, True])
def test_native_variant_fields_follow_provider_choice(app, exclusive):
    frame = wx.Frame(None)
    provider = Provider(
        "fixture",
        "Fixture",
        (
            Option(
                "provider",
                "",
                default="first",
                exclusive=exclusive,
                examples=(("first", "First"), ("second", "Second")),
            ),
            Option("value", "", provider="first"),
            Option("value", "", kind="int", provider="second"),
        ),
    )
    form = RemoteForm(frame, RemoteEditor(None, provider, {}), lambda text: text)
    try:
        assert form.holders["value", "first"].IsShown()
        assert not form.holders["value", "second"].IsShown()
        field = form.inputs["provider", ""]
        choice = field.control if exclusive else field.suggestions
        assert isinstance(choice, wx.Choice)
        assert choice.GetString(0).endswith(f"({field.option.default})")
        assert field.choices[0] == ""
        choice.SetSelection(2)
        event = wx.CommandEvent(wx.EVT_CHOICE.typeId, choice.GetId())
        event.SetInt(2)
        choice.GetEventHandler().ProcessEvent(event)
        assert not form.holders["value", "first"].IsShown()
        assert form.holders["value", "second"].IsShown()
        form.inputs["value", "first"].control.ChangeValue("hidden-value")
        form.inputs["value", "second"].control.ChangeValue("42")
        form.collect()
        assert form.parameters == {"provider": "second", "value": "42"}
    finally:
        form.dispose()
        frame.Destroy()
        app.Yield()
