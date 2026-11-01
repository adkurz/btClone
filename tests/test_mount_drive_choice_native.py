"""EN/DE native free-letter selection, refresh, failures and worker lifetime."""

import threading
from uuid import uuid4

import pytest
import wx
from test_native import app as app
from test_native import pump

from btclone.domain.models import Language
from btclone.domain.mounts import MountProfile
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_targets import free_drive_letters, target_free
from btclone.ui.mount_form import MountForm

pytestmark = pytest.mark.native


def form_for(language, target="auto"):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    profile = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "fixture", target=target
    )
    return MountForm(None, Translation(language), (remote,), profile)


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_real_drive_snapshot_and_manual_save(app, language):
    form = form_for(language)
    try:
        assert not form.drive.IsShown()
        form.target_type.SetSelection(1)
        form.target_changed()
        pump(app, lambda: form.drive.pending is None)
        assert isinstance(form.drive.choice, wx.Choice)
        children = list(form.drive.GetChildren())
        assert children[0].GetLabel() == Translation(language).gettext(
            "Free &drive letter (D: to Z:)"
        )
        assert tuple(form.drive.choice.GetStrings()) == free_drive_letters()
        assert not form.fields["target"].IsShown()
        assert not form.target_label.IsShown()
        assert not form.browse_button.IsShown()
        assert form.drive.IsShown() and form.mode.IsEnabled()
        if not form.drive.choice.GetCount():
            pytest.skip("No free drive letter in the native session")
        target = form.drive.value()
        target_free(target)
        wx.CallAfter(form.save, wx.CommandEvent())
        assert form.ShowModal() == wx.ID_OK
        assert form.result.target == target
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_refresh_preserves_selection_and_never_replaces_unavailable_saved_letter(
    app, monkeypatch, language
):
    letters = ("R:", "S:")
    threads = []

    def available():
        threads.append(threading.get_ident())
        return letters

    monkeypatch.setattr("btclone.ui.mount_drive_choice.free_drive_letters", available)
    form = form_for(language, "S:")
    errors = []
    monkeypatch.setattr(wx, "MessageBox", lambda *args: errors.append(args))
    try:
        pump(app, lambda: form.drive.pending is None)
        assert form.drive.value() == "S:"
        assert all(identity != threading.get_ident() for identity in threads)
        form.Show()
        app.Yield()
        form.drive.refresh_button.SetFocus()
        letters = ("R:",)
        form.drive.refresh()
        pump(app, lambda: form.drive.pending is None)
        assert form.drive.choice.GetStrings() == ["R:"]
        assert form.drive.choice.GetSelection() == wx.NOT_FOUND
        assert wx.Window.FindFocus() == form.drive.refresh_button
        form.save(wx.CommandEvent())
        assert errors and form.result is None
        form.drive.choice.SetSelection(0)
        form.target_type.SetSelection(2)
        form.target_changed()
        form.fields["target"].ChangeValue("C:\\parent\\new-folder")
        assert form.fields["target"].IsShown() and not form.drive.IsShown()
        assert form.mode.GetSelection() == 0 and not form.mode.IsEnabled()
        form.target_type.SetSelection(1)
        form.target_changed()
        pump(app, lambda: form.drive.pending is None)
        assert form.drive.value() == "R:"
        assert form.fields["target"].GetValue() == "C:\\parent\\new-folder"
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("failure", [False, True])
def test_empty_or_failed_snapshot_blocks_save_and_allows_retry(
    app, monkeypatch, language, failure
):
    def unavailable():
        if failure:
            raise OSError("probe failed")
        return ()

    monkeypatch.setattr("btclone.ui.mount_drive_choice.free_drive_letters", unavailable)
    form = form_for(language, "R:")
    errors = []
    monkeypatch.setattr(wx, "MessageBox", lambda *args: errors.append(args))
    try:
        pump(app, lambda: form.drive.pending is None)
        assert not form.drive.choice.IsEnabled()
        assert form.drive.refresh_button.IsEnabled()
        expected = (
            "Drive letters could not be checked. Refresh to try again."
            if failure
            else "No free drive letters are available. Refresh to check again."
        )
        assert form.drive.status.GetLabel().replace("\n", " ") == Translation(
            language
        ).gettext(expected)
        form.save(wx.CommandEvent())
        assert errors and form.result is None
        monkeypatch.setattr(
            "btclone.ui.mount_drive_choice.free_drive_letters", lambda: ("R:",)
        )
        form.drive.refresh()
        pump(app, lambda: form.drive.pending is None)
        assert form.drive.value() == "R:"
    finally:
        form.Destroy()
        app.Yield()


def test_close_during_query_keeps_one_worker_and_no_late_widget_delivery(
    app, monkeypatch
):
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    calls = []

    def query():
        calls.append(1)
        entered.set()
        assert release.wait(8)
        finished.set()
        return ("R:",)

    monkeypatch.setattr("btclone.ui.mount_drive_choice.free_drive_letters", query)
    form = form_for(Language.ENGLISH, "R:")
    try:
        pump(app, entered.is_set)
        for _ in range(10):
            form.drive.refresh()
        with pytest.raises(ValueError):
            form.drive.value()
        form.Destroy()
        app.Yield()
    finally:
        release.set()
    assert finished.wait(2)
    app.Yield()
    assert len(calls) == 1
