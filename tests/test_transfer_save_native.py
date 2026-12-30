"""Retain real modal transfer drafts across worker validation/storage failures."""

import threading
import time
from uuid import uuid4

import pytest
import wx
from native_keyboard_helpers import dispatch_shortcut
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountObservation, MountProfile, MountState
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.transfer_store import TransferStore
from btclone.ui.controller import Controller
from btclone.ui.messages import issue_text
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm


def click(dialog, identity):
    button = dialog.FindWindowById(identity, dialog)
    event = wx.CommandEvent(wx.wxEVT_BUTTON, identity)
    event.SetEventObject(button)
    button.GetEventHandler().ProcessEvent(event)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_native_edit_shortcut_targets_focused_profile_list(native_mount, monkeypatch):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    remote = frame.remotes.rows[0]
    mount = MountProfile(str(uuid4()), remote.config_id, remote.remote_id, "Mount")
    transfer = TransferProfile(
        str(uuid4()),
        remote.config_id,
        "Transfer",
        Endpoint(str(state.backend)),
        Endpoint(str(state.root / "destination")),
    )
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = transfers = TransferController(owner, service)
    transfers.next_poll = float("inf")
    transfers.loaded = True
    owner.mounts.render(((mount,), ()))
    frame.transfers.render((transfer,), ())
    for table in (frame.mounts.table, frame.transfers.table):
        table.Select(0)
        table.Focus(0)

    # Check routing at the editor boundary. The save and duplication workflows
    # exercise the real forms and their asynchronous preparation separately.
    requests = []
    for controller in (owner.mounts, transfers):

        def record(profile, *, duplicate=False, controller=controller):
            requests.append((controller.view, profile, duplicate))

        monkeypatch.setattr(controller, "form", record)

    def press(page, window, expected=None, *, ctrl=True, key="E"):
        frame.notebook.SetSelection(frame.notebook.FindPage(page))
        window.SetFocus()
        app.Yield()
        requests.clear()
        dispatch_shortcut(app, window, ord(key), ctrl=ctrl)
        assert not state.errors and not owner.busy
        if expected is None:
            assert not requests
            return
        ((target, profile, duplicate),) = requests
        assert target is page and duplicate == (key == "D")
        if duplicate and page is frame.mounts:
            # Mounts clone before opening the form. Transfers clone inside it.
            assert profile.profile_id != expected.profile_id
            assert profile.name == "Copy of Mount"
            assert profile.remote_id == expected.remote_id
        else:
            assert profile == expected

    assert owner.mounts.availability(mount)["edit"] and frame.mounts.selected() == mount
    assert transfers.availability()["edit"] and frame.transfers.selected() == transfer
    press(frame.mounts, frame.mounts.table, mount)
    press(frame.transfers, frame.transfers.table, transfer)
    press(frame.mounts, frame.mounts.table, mount, key="D")
    press(frame.transfers, frame.transfers.table, transfer, key="D")
    press(frame.transfer_history, frame.transfer_history.table, key="D")
    press(frame.activity, frame.activity_text, key="D")
    press(frame.transfer_history, frame.transfer_history.table)
    press(frame.activity, frame.activity_text)
    press(frame.transfers, frame.transfers.table, ctrl=False)
    transfers.preparing = True
    press(frame.transfers, frame.transfers.table)
    press(frame.transfers, frame.transfers.table, key="D")
    owner.mounts.view.observations[mount.profile_id] = MountObservation(
        mount.profile_id, MountState.MOUNTED, pid=123
    )
    press(frame.mounts, frame.mounts.table)
    press(frame.mounts, frame.mounts.table, mount, key="D")
    frame.mounts.table.Select(0, False)
    frame.transfers.table.Select(0, False)
    transfers.preparing = False
    press(frame.mounts, frame.mounts.table)
    press(frame.transfers, frame.transfers.table)
    press(frame.mounts, frame.mounts.table, key="D")
    press(frame.transfers, frame.transfers.table, key="D")


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_native_transfer_save_failure_correction_and_cancel(native_mount, monkeypatch):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    ui.next_poll = float("inf")
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    original_modal = wx.Dialog.ShowModal
    original_save, original_store = service.save, service.store.save
    entered, release = threading.Event(), threading.Event()
    attempts, errors, drafts = [], [], []
    monkeypatch.setattr(owner, "error", Controller.error.__get__(owner))

    def held_save(profile):
        assert threading.current_thread() is not threading.main_thread()
        attempts.append(profile)
        if len(attempts) == 1:
            entered.set()
            assert release.wait(10)
        original_save(profile)

    monkeypatch.setattr(service, "save", held_save)

    # Exercise a real nested error dialog and its OK dismissal, retaining the
    # standard safe error text and the controller's focus restoration.
    def error_modal(dialog):
        values = [
            child.GetValue()
            for child in dialog.GetChildren()
            if isinstance(child, wx.TextCtrl)
        ]
        assert len(values) == 2 and all(values)
        wx.CallAfter(lambda: click(dialog, wx.ID_OK))
        result = original_modal(dialog)
        assert result == wx.ID_OK
        errors.append(values[0])
        return result

    monkeypatch.setattr(wx.Dialog, "ShowModal", error_modal)

    def drive(action, steps):
        failures, returned = [], []
        timer = None

        def modal(dialog):
            nonlocal timer
            drafts.append(dialog)
            assert not dialog.save_status.IsShown()
            assert not dialog.save_status_label.IsShown()
            iterator = iter(steps(dialog))
            waiting = None
            deadline = time.monotonic() + 25

            def advance():
                nonlocal waiting, timer
                try:
                    assert time.monotonic() < deadline, "Transfer draft timed out"
                    if waiting is None or waiting():
                        waiting = next(iterator)
                except StopIteration:
                    return
                except BaseException as exc:
                    failures.append(exc)
                    release.set()
                    timer = wx.CallLater(10, abort)
                    return
                timer = wx.CallLater(10, advance)

            def abort():
                nonlocal timer
                if owner.busy:
                    timer = wx.CallLater(10, abort)
                elif dialog.IsModal():
                    dialog.EndModal(wx.ID_CANCEL)

            timer = wx.CallLater(20, advance)
            result = original_modal(dialog)
            if timer:
                timer.Stop()
            returned.append(result)
            return result

        monkeypatch.setattr(TransferForm, "ShowModal", modal)
        action()
        pump(app, lambda: returned and not owner.busy, timeout=35)
        if failures:
            raise failures[0]
        return returned[0]

    def retained(dialog, expected, issue):
        assert dialog.IsModal() and dialog.IsShown() and not dialog.pending
        assert not dialog.save_status.IsShown()
        assert not dialog.save_status_label.IsShown()
        assert dialog.result is None and dialog.collect() == expected
        assert errors[-1] == issue_text(issue, owner._)
        assert not hasattr(dialog, "error")
        assert all(control.IsEnabled() for control in dialog.fields.values())
        assert dialog.FindWindowById(wx.ID_OK, dialog).IsEnabled()
        assert dialog.FindWindowById(wx.ID_CANCEL, dialog).IsEnabled()

    def read_profiles():
        found = []
        owner.submit(service.profiles, found.append, "transfer")
        yield lambda: found and not owner.busy
        return found[0]

    def create(dialog):
        dialog.fields["name"].ChangeValue("retained transfer")
        dialog.fields["source"].ChangeValue(
            str(state.config.repository.directory / "mount-cache")
        )
        dialog.fields["destination"].ChangeValue(str(state.root / "output"))
        dialog.fields["backup"].ChangeValue(str(state.root / "versions"))
        dialog.fields["includes"].ChangeValue("*.txt\nfolder/**")
        dialog.fields["excludes"].ChangeValue("*.tmp")
        dialog.fields["bandwidth"].ChangeValue("1234")
        dialog.checksum.SetValue(True)
        expected = dialog.collect()
        dialog.fields["bandwidth"].ChangeValue("invalid")
        click(dialog, wx.ID_OK)
        assert dialog.IsModal() and not dialog.pending and not attempts
        assert len(errors) == 1 and dialog.result is None
        dialog.fields["bandwidth"].ChangeValue("1234")
        assert dialog.collect() == expected
        click(dialog, wx.ID_OK)
        yield entered.is_set
        assert dialog.pending and not dialog.Close()
        assert dialog.save_status.IsShownOnScreen()
        assert dialog.save_status_label.IsShownOnScreen()
        assert not dialog.fields["source"].IsEnabled()
        assert not dialog.FindWindowById(wx.ID_OK, dialog).IsEnabled()
        assert not dialog.FindWindowById(wx.ID_CANCEL, dialog).IsEnabled()
        click(dialog, wx.ID_OK)
        click(dialog, wx.ID_CANCEL)
        escape = wx.KeyEvent(wx.EVT_CHAR_HOOK.typeId)
        escape.SetKeyCode(wx.WXK_ESCAPE)
        assert dialog.ProcessWindowEvent(escape)
        assert dialog.IsModal() and len(attempts) == 1
        release.set()
        yield lambda: not dialog.pending and len(errors) == 2
        retained(dialog, expected, Issue.TRANSFER_INPUT)
        assert not (yield from read_profiles())
        dialog.fields["source"].ChangeValue(str(state.backend / "ambiguous."))
        expected = dialog.collect()
        click(dialog, wx.ID_OK)
        yield lambda: not dialog.pending and len(errors) == 3
        retained(dialog, expected, Issue.TRANSFER_INPUT)
        assert not (yield from read_profiles())
        dialog.fields["source"].ChangeValue(str(state.backend))
        click(dialog, wx.ID_OK)

    try:
        assert drive(ui.create, create) == wx.ID_OK
        assert len(drafts) == 1 and len(attempts) == 3
        assert len({attempt.profile_id for attempt in attempts}) == 1
        saved = state.read_on_worker(service.profiles)[0]
        assert saved == attempts[2]
        assert frame.transfers.selected() == saved

        def fail_store(profile):
            assert threading.current_thread() is not threading.main_thread()
            raise OperationError(Issue.STATE_STORAGE)

        monkeypatch.setattr(service.store, "save", fail_store)

        def edit(dialog):
            assert dialog.collect() == saved
            dialog.fields["name"].ChangeValue("corrected transfer")
            dialog.kind.SetSelection(1)
            expected = dialog.collect()
            click(dialog, wx.ID_OK)
            yield lambda: not dialog.pending and len(errors) == 4
            retained(dialog, expected, Issue.STATE_STORAGE)
            assert (yield from read_profiles()) == (saved,)
            monkeypatch.setattr(service.store, "save", original_store)
            click(dialog, wx.ID_OK)

        assert drive(ui.edit, edit) == wx.ID_OK
        corrected = state.read_on_worker(
            lambda: TransferStore(service.store.path.parent).profiles()
        )[0]
        assert corrected.name == "corrected transfer"
        assert corrected.profile_id == saved.profile_id
        assert frame.transfers.selected() == corrected

        def cancel(dialog):
            assert dialog.collect() == corrected
            dialog.fields["name"].ChangeValue("cancelled draft")
            dialog.fields["source"].ChangeValue(
                str(state.config.repository.directory / "mount-cache")
            )
            expected = dialog.collect()
            click(dialog, wx.ID_OK)
            yield lambda: not dialog.pending and len(errors) == 5
            retained(dialog, expected, Issue.TRANSFER_INPUT)
            click(dialog, wx.ID_CANCEL)

        assert drive(ui.edit, cancel) == wx.ID_CANCEL
        assert state.read_on_worker(service.profiles) == (corrected,)
        assert not service.active() and not state.read_on_worker(service.history)
        assert not state.read_on_worker(lambda: (state.root / "output").exists())
        assert not state.errors
    finally:
        release.set()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_native_remote_slash_paths_save_without_backup(native_mount):
    """Reproduce the reported draft using real aliases to disposable directories."""
    state = native_mount
    owner, app = state.owner, state.app

    def setup():
        source = state.backend / "test"
        source.mkdir()
        (source / "payload.txt").write_bytes(b"remote-relative fixture")
        destination = state.root / "remote-destination"
        destination.mkdir()

    state.read_on_worker(setup)
    # Each real configuration operation gets its own existing bounded worker
    # wait; batching two encrypted writes and default discovery exceeds it.
    for name, path in (
        ("Dropbox", state.backend),
        ("Rattenschlüssel", state.root / "remote-destination"),
    ):
        state.read_on_worker(
            lambda name=name, path=path: state.remotes.begin(
                name, "alias", {"remote": str(path)}
            )
        )
    rows = state.read_on_worker(state.remotes.list)
    service = state.read_on_worker(lambda: TransferService(state.config))
    binding = state.read_on_worker(state.config.repository.active)
    defaults = state.read_on_worker(lambda: service.defaults(binding.config_id))
    failures = []
    dialog = TransferForm(
        owner.frame, owner.frame.translation, binding.config_id, rows, defaults=defaults
    )

    def submit(profile):
        owner.submit(
            lambda: service.save(profile),
            lambda _: dialog.saved(profile),
            "transfer",
            failed=lambda issue: (
                failures.append(issue),
                dialog.EndModal(wx.ID_CANCEL),
            ),
        )

    dialog.submit = submit
    try:
        dialog.fields["name"].ChangeValue("Dropbox to Rattenschlüssel")
        for key, name, path in (
            ("source", "Dropbox", "/test"),
            ("destination", "Rattenschlüssel", "/"),
        ):
            index = next(i + 1 for i, row in enumerate(rows) if row.name == name)
            dialog.endpoints[key].location.SetSelection(index)
            dialog.fields[key].ChangeValue(path)
        assert dialog.fields["backup"].GetValue() == ""
        expected = dialog.collect()
        assert expected.source.path == "test" and expected.destination.path == ""
        assert expected.backup is None
        wx.CallAfter(lambda: click(dialog, wx.ID_OK))
        assert dialog.ShowModal() == wx.ID_OK
        assert not failures and not state.errors
        assert dialog.result == expected
        assert state.read_on_worker(service.profiles) == (expected,)
        reopened = TransferForm(
            owner.frame,
            owner.frame.translation,
            binding.config_id,
            rows,
            expected,
            defaults=defaults,
        )
        try:
            assert reopened.collect() == expected
            assert reopened.collect().destination == Endpoint(
                "", expected.destination.remote_id
            )
        finally:
            reopened.Destroy()
        assert not service.active() and not state.read_on_worker(service.history)
        assert not state.read_on_worker(
            lambda: (state.root / "remote-destination" / "payload.txt").exists()
        )
    finally:
        dialog.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
@pytest.mark.parametrize("fault", ["blocked_log", "readback", "render", "enable"])
def test_native_saved_profile_closes_despite_postcommit_fault(
    native_mount, monkeypatch, fault
):
    state = native_mount
    owner, frame, app = state.owner, state.owner.frame, state.app
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    ui.next_poll = float("inf")
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    committed, log_entered, log_release = (
        threading.Event(),
        threading.Event(),
        threading.Event(),
    )
    errors, drafts, results, saves, driver_errors = [], [], [], [], []
    monkeypatch.setattr(owner, "error", errors.append)
    real_save, real_readback = service.save, owner._take_configuration_view
    real_render, real_enable = owner.configuration.render, owner._enable
    real_info = owner.logger.info
    injected = []

    def saved(profile):
        saves.append(profile)
        real_save(profile)
        committed.set()

    def readback():
        if committed.is_set() and not injected and fault in {"readback", "render"}:
            if fault == "readback":
                injected.append(True)
                raise OSError("private-readback-canary")
            return owner.configuration.current
        return real_readback()

    def render(view):
        if committed.is_set() and not injected and fault == "render":
            injected.append(True)
            raise RuntimeError("private-render-canary")
        real_render(view)

    def enable(value):
        if committed.is_set() and not injected and fault == "enable":
            injected.append(True)
            raise RuntimeError("private-enable-canary")
        real_enable(value)

    def logging(message):
        if committed.is_set() and fault == "blocked_log":
            log_entered.set()
            assert log_release.wait(10)
        real_info(message)

    monkeypatch.setattr(service, "save", saved)
    monkeypatch.setattr(owner, "_take_configuration_view", readback)
    monkeypatch.setattr(owner.configuration, "render", render)
    monkeypatch.setattr(owner, "_enable", enable)
    monkeypatch.setattr(owner.logger, "info", logging)
    original_modal = TransferForm.ShowModal

    def modal(dialog):
        drafts.append(dialog)
        dialog.fields["name"].ChangeValue("post-commit delivery")
        dialog.fields["source"].ChangeValue(str(state.backend))
        dialog.fields["destination"].ChangeValue(str(state.root / "output"))
        initial_status = dialog.save_status.GetValue()

        def begin():
            try:
                dialog.FindWindowById(wx.ID_OK, dialog).SetFocus()
                click(dialog, wx.ID_OK)
                assert dialog.pending and dialog.IsModal()
                assert not dialog.fields["source"].IsEnabled()
                assert not dialog.FindWindowById(wx.ID_CANCEL, dialog).IsEnabled()
                assert (
                    dialog.save_status.IsEnabled()
                    and not dialog.save_status.IsEditable()
                )
                assert (
                    dialog.save_status.GetName()
                    and dialog.save_status.GetValue() != initial_status
                )
            except BaseException as exc:
                driver_errors.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(begin)
        watchdog = wx.CallLater(20000, lambda: dialog.EndModal(wx.ID_CANCEL))
        try:
            result = original_modal(dialog)
            results.append(result)
            return result
        finally:
            watchdog.Stop()

    monkeypatch.setattr(TransferForm, "ShowModal", modal)
    try:
        ui.create()
        pump(
            app,
            lambda: bool(results) and len(frame.transfers.rows) == 1 and not owner.busy,
            timeout=30,
        )
        if driver_errors:
            raise driver_errors[0]
        assert results == [wx.ID_OK] and committed.is_set()
        assert len(saves) == 1 and drafts[0].result == saves[0]
        assert frame.transfers.selected() == saves[0]
        if fault == "blocked_log":
            pump(app, log_entered.is_set)
            assert not errors
        else:
            assert errors == [Issue.UNEXPECTED] and injected == [True]
        # This second application request must finish even while the writer is held.
        assert state.read_on_worker(service.profiles) == tuple(saves)
        assert not service.active() and not state.errors
        if fault in {"readback", "render"}:
            assert not owner.remotes.ready
        assert "canary" not in frame.activity_text.GetValue()
    finally:
        log_release.set()
        owner.operation_activity.close(timeout=3)
