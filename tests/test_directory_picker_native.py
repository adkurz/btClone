"""Native navigation with real directory listings in a disposable configuration."""

import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
import wx
from mnemonic_helpers import assert_unique_mnemonics
from test_crypt_remotes_integration import external_remote_change, ready, selected
from test_native import pump

from btclone.application.remote_browsing import DirectorySession
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.remote_directory import Directory
from btclone.infrastructure.localization import Translation
from btclone.ui.directory_picker import DirectoryPicker, DirectoryWorker, Request
from btclone.ui.remote_directory_dialog import DirectoryDialog


def access_labels(dialog):
    """Collect buttons and the native labels immediately before each input."""
    return [
        control.GetLabel()
        if isinstance(control, wx.Button)
        else control.GetPrevSibling().GetLabel()
        for control in dialog.GetChildren()
        if isinstance(control, (wx.Button, wx.TextCtrl, wx.ListCtrl))
    ]


def check_access_keys(labels):
    # Native controls use English. Check the matching catalog entries separately.
    german = Translation(Language.GERMAN)
    for captions in (labels, [german.gettext(label) for label in labels]):
        assert captions and all("&" in label.replace("&&", "") for label in captions)
        assert_unique_mnemonics(captions)


def key(dialog, code, *, ctrl=False, shift=False, alt=False):
    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    event.SetKeyCode(code)
    event.SetControlDown(ctrl)
    event.SetShiftDown(shift)
    event.SetAltDown(alt)
    dialog.ProcessWindowEvent(event)


@pytest.mark.native
def test_directory_load_announces_progress_without_the_count(monkeypatch):
    announcements = []
    monkeypatch.setattr(
        "btclone.infrastructure.live_region.announce_text",
        lambda hwnd, text: announcements.append(text),
    )
    session = Mock(spec=DirectorySession)
    session.remote = Mock()
    session.remote.name = "picker"
    session.cancel = Mock()
    session.read.side_effect = [
        Directory("", ("Alpha", "Beta"), True),
        Directory("", ("Alpha",), False),
        Directory("Alpha", (), True),
    ]
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            worker = DirectoryWorker(executor, session)
            dialog = DirectoryDialog(
                None, Translation(Language.ENGLISH), worker, "Choose", "", transfer=True
            )
            try:
                dialog.Show()
                pump(app, lambda: worker.active is None)
                assert announcements == ["Loading directory..."]
                assert dialog.count.IsShownOnScreen() and "2" in dialog.count.text

                dialog.filter.SetValue("Al")
                assert "1" in announcements[-1]
                announcements.clear()
                dialog.refresh()
                pump(app, lambda: worker.active is None)
                assert len(announcements) == 2
                assert announcements[0] == "Loading directory..."
                assert "1" in dialog.count.text and "1" not in announcements[1]
                assert not dialog.new.IsEnabled()

                announcements.clear()
                dialog.open_child()
                pump(app, lambda: worker.active is None)
                assert not dialog.count.IsShown()
                assert announcements == ["Loading directory...", "No directories."]
            finally:
                worker.close()
                dialog.Destroy()
                app.Yield()
    finally:
        app.Destroy()


@pytest.mark.native
def test_edits_during_directory_requests_survive_delivery(monkeypatch):
    errors = Mock()
    monkeypatch.setattr("btclone.ui.remote_directory_dialog.show_details", errors)
    session = Mock(spec=DirectorySession)
    session.remote = Mock()
    session.remote.name = "picker"
    session.cancel = Mock()

    def read(path, *, refresh):
        if path in {"missing", "Alpha/missing"}:
            raise OperationError(Issue.REMOTE_CONNECTION)
        return Directory(path, ("Alpha", "Beta"), True)

    session.read.side_effect = read
    session.create.return_value = Directory("Beta", ("Alpha", "Beta", "New"), True)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            worker = DirectoryWorker(executor, session)
            dialog = DirectoryDialog(
                None,
                Translation(Language.ENGLISH),
                worker,
                "Choose",
                "/Alpha/missing/",
                transfer=True,
            )

            def wait():
                pump(app, lambda: worker.active is None)

            try:
                dialog.Show()
                wait()
                errors.assert_called_once()
                assert dialog.path.GetValue() == "/Alpha/missing/"
                assert dialog.navigation.current is None
                assert not dialog.select.IsEnabled() and not dialog.new.IsEnabled()
                errors.reset_mock()
                dialog.go_up()
                wait()
                assert dialog.path.GetValue() == dialog.location() == "Alpha"
                dialog.root()
                wait()
                # Worker completions reach the dialog only when we pump wx again.
                dialog.open_child()
                dialog.path.SetValue("Beta")
                dialog.filter.SetValue("Al")
                wait()
                assert dialog.location() == "Alpha"
                assert dialog.path.GetValue() == "Beta"
                assert dialog.filter.GetValue() == "Al"
                assert dialog.table.rows == ("Alpha",)
                assert not dialog.select.IsEnabled() and not dialog.new.IsEnabled()
                key(dialog, wx.WXK_RETURN, ctrl=True)
                assert not worker.closing

                dialog.open_path()
                wait()
                assert dialog.location() == "Beta" and dialog.select.IsEnabled()
                assert not dialog.filter.GetValue() and dialog.new.IsEnabled()

                for stop in (False, True):
                    dialog.path.SetValue("missing")
                    dialog.open_path()
                    dialog.path.SetValue("Alpha")
                    if stop:
                        dialog.interrupt()
                    wait()
                    assert dialog.location() == "Beta"
                    assert dialog.path.GetValue() == "Alpha"
                    assert not dialog.select.IsEnabled() and not dialog.new.IsEnabled()
                errors.assert_called_once()

                dialog.path.SetValue("Beta")
                dialog.load(Request("Beta", create="New"))
                assert not dialog.stop.IsEnabled()
                key(dialog, wx.WXK_ESCAPE)
                assert not worker.closing and not worker.stopping
                dialog.filter.SetValue("Al")
                wait()
                assert dialog.table.rows == ("Alpha",)
                assert dialog.select.IsEnabled() and dialog.new.IsEnabled()

                dialog.root()
                dialog.path.SetValue("/Alpha/")
                dialog.open_path()
                dialog.filter.SetValue("Be")
                wait()
                assert dialog.path.GetValue() == dialog.location() == "Alpha"
                assert dialog.table.rows == ("Beta",)
            finally:
                worker.close()
                dialog.Destroy()
                app.Yield()
    finally:
        app.Destroy()


@pytest.mark.native
@pytest.mark.integration
def test_escape_closes_picker_while_webdav_is_still_waiting(configs, monkeypatch):
    from remote_workflow_servers import ListingPause, writable_webdav

    _, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    pause = ListingPause()
    pause.enabled.set()

    errors = Mock()
    monkeypatch.setattr("btclone.ui.remote_directory_dialog.show_details", errors)
    with (
        writable_webdav(root, pause=pause) as parameters,
        ThreadPoolExecutor(max_workers=1) as executor,
    ):
        remotes.begin("web", "webdav", parameters)
        session = DirectorySession(remotes, selected(remotes, "web"))
        app = wx.App(False)
        app.SetExitOnFrameDelete(False)
        worker = DirectoryWorker(executor, session)
        dialog = DirectoryDialog(
            None, Translation(Language.ENGLISH), worker, "Choose", "", transfer=True
        )
        escaped = []

        def dismiss(event):
            if not pause.entered.is_set():
                return
            poll.Stop()
            escaped.append(time.monotonic())
            key(dialog, wx.WXK_ESCAPE)

        poll = wx.Timer(dialog)
        dialog.Bind(wx.EVT_TIMER, dismiss, poll)
        timer = wx.CallLater(20000, dialog.EndModal, wx.ID_ABORT)
        try:
            poll.Start(20)
            assert dialog.ShowModal() == wx.ID_CANCEL
            assert escaped and time.monotonic() - escaped[0] < 2
            assert session.rc is None
            errors.assert_not_called()
        finally:
            poll.Stop()
            timer.Stop()
            pause.release.set()
            worker.close()
            dialog.Destroy()
            app.Yield()
            app.Destroy()


@pytest.mark.native
@pytest.mark.integration
def test_directory_picker_native(configs, monkeypatch):
    _, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    location = root / "picker"
    (location / "Alpha").mkdir(parents=True)
    (location / "Öffnen" / "2026").mkdir(parents=True)
    remotes.begin("picker", "alias", {"remote": str(location)})
    remote = selected(remotes, "picker")
    errors = []
    monkeypatch.setattr(
        "btclone.ui.remote_directory_dialog.show_details",
        lambda *a, **kw: errors.append(a),
    )
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    translation = Translation(Language.ENGLISH)
    frame = wx.Frame(None)
    frame.Show()
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            worker = DirectoryWorker(executor, DirectorySession(remotes, remote))
            dialog = DirectoryDialog(
                frame, translation, worker, "Choose", "", transfer=True
            )

            def wait():
                pump(app, lambda: worker.active is None, timeout=16)

            try:
                dialog.Show()
                wait()
                assert not errors
                assert dialog.table.rows == ("Alpha", "Öffnen")
                assert dialog.table.GetItemText(1) == "Öffnen"
                check_access_keys(access_labels(dialog))
                # Leave localized path mnemonics to the native dialog in both languages.
                for letter in ("A", "D"):
                    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
                    event.SetAltDown(True)
                    event.SetKeyCode(ord(letter))
                    dialog.key(event)
                    assert event.GetSkipped()
                for field in (dialog.path, dialog.filter, dialog.table):
                    label = field.GetPrevSibling()
                    assert isinstance(label, wx.StaticText) and label.GetLabelText()
                dialog.filter.SetValue("Öf")
                assert dialog.table.rows == ("Öffnen",)
                dialog.open_child()
                wait()
                assert dialog.path.GetValue() == "Öffnen"
                dialog.open_child()
                wait()
                assert not dialog.table.rows and dialog.select.IsEnabled()
                dialog.go_up()
                wait()
                dialog.go_up()
                wait()
                assert dialog.table.selected() == "Öffnen"
                key(dialog, wx.WXK_LEFT, alt=True)
                wait()
                assert dialog.location() == "Öffnen"
                key(dialog, wx.WXK_RIGHT, alt=True)
                wait()
                assert dialog.location() == ""
                dialog.path.SetValue("/Öffnen/2025/")
                dialog.open_path()
                wait()
                assert len(errors) == 1 and dialog.location() == ""
                assert dialog.path.GetValue() == "/Öffnen/2025/"
                assert dialog.table.selected() == "Öffnen"
                assert not dialog.select.IsEnabled() and not dialog.new.IsEnabled()
                key(dialog, wx.WXK_RETURN, ctrl=True)
                assert not worker.closing

                dialog.path.SetValue("/Öffnen/2026/")
                dialog.open_path()
                wait()
                assert dialog.path.GetValue() == dialog.location() == "Öffnen/2026"
                assert dialog.select.IsEnabled() and dialog.new.IsEnabled()
                key(dialog, wx.WXK_LEFT, alt=True)
                wait()
                assert dialog.path.GetValue() == dialog.location() == ""
                assert dialog.table.selected() == "Öffnen"

                prompt_labels = []

                def fill_name():
                    prompt = next(
                        w
                        for w in wx.GetTopLevelWindows()
                        if isinstance(w, wx.Dialog) and w.IsModal()
                    )
                    prompt_labels.extend(access_labels(prompt))
                    name = next(
                        w
                        for w in prompt.GetChildren()
                        if isinstance(w, wx.TextCtrl) and w.IsEditable()
                    )
                    name.ChangeValue("New")
                    prompt.ProcessWindowEvent(
                        wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_OK)
                    )

                wx.CallAfter(fill_name)
                key(dialog, ord("N"), ctrl=True, shift=True)
                wait()
                check_access_keys(prompt_labels)
                assert (location / "New").is_dir() and dialog.table.selected() == "New"
                assert len(errors) == 1
                dialog.root()
                dialog.open_child()
                key(dialog, wx.WXK_F5)
                wait()
                assert dialog.location() == ""
                dialog.path.ChangeValue("Öffnen")
                dialog.open_path()
                dialog.interrupt()
                wait()
                assert dialog.location() == "" and not worker.stopping
                assert dialog.select.IsEnabled()
            finally:
                worker.close()
                dialog.Destroy()
                app.Yield()

            picker = DirectoryPicker(executor, remotes, translation)
            field = wx.TextCtrl(frame, value="Öffnen/2026")
            for operation, expected in (
                ("cancel", "Öffnen/2026"),
                ("current", "/"),
                ("stopped", "/"),
                ("marked", "Alpha"),
            ):
                deadline = time.monotonic() + 16
                stopped = False

                def drive(operation=operation, deadline=deadline):
                    nonlocal stopped
                    window = next(
                        w
                        for w in wx.GetTopLevelWindows()
                        if isinstance(w, DirectoryDialog) and w.IsModal()
                    )
                    if time.monotonic() > deadline:
                        errors.append("timeout")
                        window.dismiss()
                    elif not window.select.IsEnabled():
                        wx.CallLater(20, drive)
                    elif window.location():
                        key(window, wx.WXK_HOME, ctrl=True)
                        wx.CallLater(20, drive)
                    elif operation == "cancel":
                        key(window, wx.WXK_ESCAPE)
                    elif operation == "stopped" and not stopped:
                        stopped = True
                        window.open_child()
                        window.interrupt()
                        wx.CallLater(20, drive)
                    elif operation in {"current", "stopped"}:
                        key(window, wx.WXK_RETURN, ctrl=True)
                    else:
                        window.accept(selected=True)

                wx.CallLater(20, drive)
                picker.choose(field, remote, "Choose", transfer=True, optional=True)
                assert field.GetValue() == expected
                assert not picker.worker and len(errors) == 1

            # A row displayed before an independent edit must not reach the form.
            replacement = root / "replacement"
            replacement.mkdir()
            change = None
            deadline = time.monotonic() + 16

            def retarget():
                nonlocal change
                window = next(
                    w
                    for w in wx.GetTopLevelWindows()
                    if isinstance(w, DirectoryDialog) and w.IsModal()
                )
                if time.monotonic() > deadline:
                    errors.append("timeout")
                    window.dismiss()
                    return
                if window.select.IsEnabled():
                    if change is None:
                        change = executor.submit(
                            external_remote_change,
                            remotes,
                            "update",
                            "picker",
                            {"remote": str(replacement)},
                        )
                    elif change.done():
                        window.accept(selected=True)
                        return
                wx.CallLater(20, retarget)

            field.ChangeValue("")
            wx.CallLater(20, retarget)
            picker.choose(field, remote, "Choose", transfer=True)
            assert change is not None and change.result()
            assert field.GetValue() == "" and not picker.worker
            assert len(errors) == 2 and "timeout" not in errors
    finally:
        frame.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
def test_picker_routes_mount_crypt_and_bisync(rclone_defaults):
    from uuid import uuid4

    from btclone.domain.remotes import Provider, Remote, RemoteEditor
    from btclone.domain.transfers import TransferKind
    from btclone.ui.mount_form import MountForm
    from btclone.ui.remote_form import RemoteForm
    from btclone.ui.transfer_form import TransferForm

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    translation = Translation(Language.ENGLISH)
    remote = Remote(str(uuid4()), str(uuid4()), "0" * 64, "storage", "local")
    picker = Mock()
    mount = MountForm(None, translation, (remote,), selected=remote, picker=picker)
    editor = RemoteEditor(None, Provider("crypt", "Crypt", ()), {}, targets=(remote,))
    crypt = RemoteForm(None, editor, translation.gettext, picker=picker)
    transfer = TransferForm(
        None,
        translation,
        remote.config_id,
        (remote,),
        defaults=rclone_defaults,
        picker=picker,
    )
    try:
        button = mount.remote_browse
        button.ProcessWindowEvent(wx.CommandEvent(wx.wxEVT_BUTTON, button.GetId()))
        picker.choose.assert_called_once_with(
            mount.fields["subpath"], remote, button.GetLabelText()
        )
        target = crypt.crypt_target
        assert not target.button.IsEnabled()
        target.remote.SetSelection(1)
        target.update_button()
        target.browse(None)
        picker.choose.assert_called_with(
            target.path, remote, target.button.GetLabelText()
        )
        transfer.kind.SetSelection(transfer.operations.index(TransferKind.BISYNC))
        endpoint = transfer.endpoints["source_backup"]
        endpoint.location.SetSelection(1)
        endpoint.show(True)
        assert endpoint.button.IsShown()
        endpoint.browse()
        picker.choose.assert_called_with(
            endpoint.path,
            remote,
            endpoint.button.GetLabelText(),
            transfer=True,
            optional=True,
        )
        # A picker result must reach each native editor without truncation.
        path = "🦉" * 70_000
        for field in (mount.fields["subpath"], target.path, endpoint.path):
            field.ChangeValue(path)
            assert field.GetValue() == path
        assert target.value() == "storage:" + path
        assert endpoint.collect().path == path
        wx.CallAfter(mount.save, wx.CommandEvent())
        assert mount.ShowModal() == wx.ID_OK
        assert mount.result.subpath == path
    finally:
        transfer.Destroy()
        crypt.Destroy()
        mount.Destroy()
        app.Yield()
        app.Destroy()
