"""Keep a mount draft alive until its worker confirms the profile write."""

import threading
from dataclasses import replace
from uuid import uuid4

import pytest
import wx
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.ui.controller import Controller
from btclone.ui.mount_form import MountForm


def click(dialog, identity):
    button = dialog.FindWindow(identity)
    event = wx.CommandEvent(wx.wxEVT_BUTTON, identity)
    event.SetEventObject(button)
    button.ProcessWindowEvent(event)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_mount_save_retains_draft_for_retry_or_cancel(native_mount, monkeypatch):
    state = native_mount
    owner, service = state.owner, state.mounts
    ui = owner.mounts
    remote = owner.frame.remotes.rows[0]
    original = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "Original"
    )
    state.read_on_worker(lambda: service.save(original))
    ui.render(((original,), ()))
    ui.view.table.Select(0)
    ui.view.table.Focus(0)
    store = service.store.save
    show_modal = wx.Dialog.ShowModal

    def dismiss_error(dialog):
        wx.CallAfter(click, dialog, wx.ID_OK)
        return show_modal(dialog)

    monkeypatch.setattr(wx.Dialog, "ShowModal", dismiss_error)

    def exercise(action, *, cancel=False):
        attempts, dialogs, failures, returned, issues = [], [], [], [], []

        def fail_once(profile):
            assert threading.current_thread() is not threading.main_thread()
            attempts.append(profile)
            if len(attempts) == 1:
                raise OperationError(Issue.STATE_STORAGE)
            store(profile)

        def on_error(issue):
            issues.append(issue)
            dialog = dialogs[0]
            if not dialog or not dialog.IsModal():
                return
            try:
                assert len(issues) == 1
                Controller.error(owner, issue)
                assert dialog.result is None and not dialog.pending
                assert dialog.IsModal()
                assert dialog.fields["name"].GetValue() == "Draft"
                assert dialog.fields["subpath"].GetValue() == "Music"
                assert dialog.fields["buffer_mib"].GetValue() == "42"
                assert dialog.automount.GetValue()
                assert dialog.body.IsEnabled() and not dialog.mode.IsEnabled()
                assert dialog.FindWindow(wx.ID_OK).IsEnabled()
                assert dialog.FindWindow(wx.ID_CANCEL).IsEnabled()
                assert not dialog.save_status.IsShown()
                dialog.fields["name"].SetValue("Corrected")
                wx.CallAfter(click, dialog, wx.ID_CANCEL if cancel else wx.ID_OK)
            except BaseException as exc:
                failures.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        def start_save(dialog):
            try:
                assert not dialog.save_status.IsShown()
                click(dialog, wx.ID_OK)
                assert dialog.pending and dialog.result is None
                assert dialog.save_status.IsShownOnScreen()
                assert dialog.save_status.GetPrevSibling() == dialog.save_status_label
                assert dialog.save_status_label.IsShownOnScreen()
                assert not dialog.save_status.IsEditable()
                assert not dialog.body.IsEnabled()
                assert not dialog.FindWindow(wx.ID_OK).IsEnabled()
                assert not dialog.FindWindow(wx.ID_CANCEL).IsEnabled()
                click(dialog, wx.ID_OK)
                click(dialog, wx.ID_CANCEL)
                escape = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
                escape.SetKeyCode(wx.WXK_ESCAPE)
                assert dialog.ProcessWindowEvent(escape)
                assert not dialog.Close()
                assert dialog.IsModal() and dialog.pending
            except BaseException as exc:
                failures.append(exc)
                if dialog.IsModal() and not owner.busy:
                    dialog.EndModal(wx.ID_CANCEL)

        def modal(dialog):
            dialogs.append(dialog)
            dialog.fields["name"].SetValue("Draft")
            dialog.fields["subpath"].SetValue("Music")
            dialog.fields["buffer_mib"].SetValue("42")
            dialog.automount.SetValue(True)
            dialog.target_type.SetSelection(2)
            dialog.target_changed()
            dialog.fields["parent_folder"].SetValue(str(state.backend))
            dialog.fields["folder_name"].SetValue("Custom")
            wx.CallAfter(start_save, dialog)
            deadline = wx.CallLater(20000, dialog.EndModal, wx.ID_CANCEL)
            try:
                result = show_modal(dialog)
                returned.append(result)
                return result
            finally:
                deadline.Stop()

        monkeypatch.setattr(service.store, "save", fail_once)
        monkeypatch.setattr(owner, "error", on_error)
        monkeypatch.setattr(MountForm, "ShowModal", modal)
        action()
        pump(state.app, lambda: returned and not owner.busy, timeout=30)
        if failures:
            raise failures[0]
        assert issues == [Issue.STATE_STORAGE]
        assert len(dialogs) == 1
        assert returned == [wx.ID_CANCEL if cancel else wx.ID_OK]
        if cancel:
            assert len(attempts) == 1
            return
        assert len(attempts) == 2
        assert attempts[1] == replace(attempts[0], name="Corrected")
        assert ui.view.selected() == attempts[1]
        return attempts[1]

    exercise(ui.edit, cancel=True)
    assert state.read_on_worker(service.profiles) == (original,)
    copy = exercise(ui.duplicate)
    assert copy.profile_id != original.profile_id
    created = exercise(ui.create)
    assert len({original.profile_id, copy.profile_id, created.profile_id}) == 3
    assert set(state.read_on_worker(service.profiles)) == {original, copy, created}
    assert not service.active()
