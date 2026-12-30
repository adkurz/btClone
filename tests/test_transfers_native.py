"""Real native English transfer workflows on the serialized application worker."""

import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Event
from types import SimpleNamespace

import pytest
import wx
from native_context_helpers import context_command
from native_mount_helpers import MOUNT_CASES, UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Language, SizeUnit, State
from btclone.domain.scheduling import Schedule, ScheduleState
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_review import TransferLaunch
from btclone.ui.transfer_text import detail_text, review_text


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_recorded_errors_are_selectable_after_history_reopen(
    workspace, language, monkeypatch
):
    from test_transfers import log_error, run

    from btclone.domain.models import Issue
    from btclone.infrastructure.transfer_store import TransferStore
    from btclone.ui.transfer_history import TransferHistory

    store = TransferStore(workspace)
    failed = log_error(
        run(state=TransferState.FAILED, issue=Issue.TRANSFER_FAILED, preview=False),
        "Failed to copy: 423 Locked https://user:canary-secret@host/private",
        object="folder/content.txt",
    )
    store.record(failed)
    reopened = TransferStore(workspace).history()[0]
    _ = Translation(language).gettext
    message = detail_text(reopened, _)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    focus = wx.Button(parent, label="fixture")
    parent.Show()
    focus.SetFocus()
    app.Yield()
    observed, copied = [], []
    monkeypatch.setattr(
        "btclone.ui.dialogs.copy_text", lambda value: copied.append(value) or True
    )
    history = TransferHistory(
        SimpleNamespace(
            owner=SimpleNamespace(frame=parent),
            service=SimpleNamespace(error_output=lambda _: ((), False)),
            history_view=SimpleNamespace(
                older=wx.Button(parent), newest=wx.Button(parent)
            ),
            view=SimpleNamespace(
                translation=Translation(language),
                size_unit=SizeUnit.AUTOMATIC,
                saved_profile=lambda _: None,
            ),
            _=_,
        )
    )
    original_modal = wx.Dialog.ShowModal

    def show(dialog):
        def inspect():
            try:
                fields = [c for c in dialog.GetChildren() if isinstance(c, wx.TextCtrl)]
                assert len(fields) == 2 and not any(
                    field.IsEditable() for field in fields
                )
                field, technical = fields
                assert field.GetValue() == message
                assert "423" in field.GetValue()
                assert "canary" not in field.GetValue()
                assert "folder/content.txt" not in field.GetValue()
                field.SelectAll()
                assert field.GetStringSelection() == message
                copy = next(
                    child
                    for child in dialog.GetChildren()
                    if isinstance(child, wx.Button)
                    and child.GetLabel() == _("&Copy details")
                )
                copy.GetEventHandler().ProcessEvent(
                    wx.CommandEvent(wx.EVT_BUTTON.typeId, copy.GetId())
                )
                assert copied == [technical.GetValue()]
                assert "423" in copied[0] and "canary" not in copied[0]
                observed.append(True)
            finally:
                dialog.EndModal(wx.ID_OK)

        wx.CallAfter(inspect)
        return original_modal(dialog)

    monkeypatch.setattr(wx.Dialog, "ShowModal", show)
    try:
        history.show(reopened)
        assert observed
    finally:
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES)
def test_native_real_transfer_profile_preview_confirm_cancel_and_history(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    unit = list(SizeUnit)[MOUNT_CASES.index((source, mode, language)) % len(SizeUnit)]

    def save_unit():
        owner.service.settings = owner.service.store.save(
            replace(owner.service.settings, size_unit=unit)
        )

    state.read_on_worker(save_unit)
    frame.transfers.size_unit = owner.service.settings.size_unit
    service = state.read_on_worker(lambda: TransferService(state.config))
    defaults = state.read_on_worker(
        lambda: service.defaults(state.config.repository.active().config_id)
    )
    owner.transfers = ui = TransferController(owner, service)
    payload = b"x" * 1_234_567
    state.read_on_worker(lambda: (state.backend / "payload.txt").write_bytes(payload))
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    ui.next_poll = float("inf")
    ui.reload()
    pump(app, lambda: not owner.busy and ui.loaded)
    original_modal = TransferForm.ShowModal

    def edited(dialog):
        for key in ("bandwidth", "transfers", "checkers", "max_delete"):
            assert dialog.fields[key].GetValue() == str(getattr(defaults, key))
        dialog.fields["name"].ChangeValue("native transfer")
        dialog.fields["source"].ChangeValue(str(state.backend))
        dialog.fields["destination"].ChangeValue(str(state.root / "transfer-output"))
        dialog.fields["excludes"].ChangeValue("*.tmp")
        wx.CallAfter(dialog.save)
        return original_modal(dialog)

    monkeypatch.setattr(TransferForm, "ShowModal", edited)

    def choose(key):
        context_command(monkeypatch, frame.transfers.table, ui.captions[key])

    def click(button):
        assert button.IsEnabled() and button.IsShownOnScreen()
        event = wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
        event.SetEventObject(button)
        assert button.ProcessWindowEvent(event)

    assert not ui.availability()["start"]
    assert not any(
        isinstance(child, wx.Button) for child in frame.transfers.GetChildren()
    )
    assert frame.transfers.table.IsShownOnScreen()
    assert not frame.transfer_history.table.IsShownOnScreen()
    choose("create")
    pump(app, lambda: not owner.busy and len(frame.transfers.rows) == 1)
    p = frame.transfers.rows[0]
    assert p.max_delete == defaults.max_delete
    assert state.read_on_worker(service.profiles) == (p,)
    assert frame.transfers.selected() == p
    assert frame.transfers.table.GetFocusedItem() == 0
    frame.transfers.table.SetFocus()
    app.Yield()
    from btclone.ui.transfer_preview import TransferPreviewDialog

    original_progress = TransferPreviewDialog.ShowModal
    progress = []

    def preparing(dialog):
        def inspect():
            progress.append(dialog.IsModal() and not frame.IsEnabled())

        wx.CallAfter(inspect)
        result = original_progress(dialog)
        assert not dialog.IsModal()
        return result

    monkeypatch.setattr(TransferPreviewDialog, "ShowModal", preparing)
    reviews = []
    monkeypatch.setattr(
        "btclone.ui.transfer_controller.confirm_transfer",
        lambda *args: reviews.append(args[2]) or False,
    )
    choose("start")
    pump(app, lambda: not owner.busy and not ui.preparing)
    assert reviews and not ui.review_id
    assert service.review is None
    assert ui.current.state == TransferState.REVIEW
    first_preview = ui.current.run_id
    assert frame.transfers.table.GetItemText(0, 3) == owner._("Unknown")
    assert not state.read_on_worker(lambda: (state.root / "transfer-output").exists())
    assert ui.availability()["start"]
    assert not service.active()
    monkeypatch.setattr(
        "btclone.ui.transfer_controller.confirm_transfer", lambda *args: True
    )
    started = ui.started
    gauge = frame.transfers.gauge
    launched_with_gauge = []

    def observe_start(run):
        started(run)
        if not run.preview:
            launched_with_gauge.append(gauge.IsShownOnScreen())

    monkeypatch.setattr(ui, "started", observe_start)
    ui.start()
    pump(app, lambda: not owner.busy and ui.current.state == TransferState.SUCCEEDED)
    assert launched_with_gauge == [True] and not gauge.IsShown()
    assert (
        state.read_on_worker(
            lambda: (state.root / "transfer-output" / "payload.txt").read_bytes()
        )
        == payload
    )
    assert not state.errors
    assert len(frame.transfer_history.runs) == 3
    table = frame.transfers.table
    from btclone.ui.transfer_metrics import byte_size

    expected_amount = byte_size(len(payload), frame.translation.language, unit)
    assert table.GetItemText(0, 3) == table.GetItemText(0, 4) == expected_amount
    assert expected_amount in reviews[-1]
    assert table.GetColumn(3).GetText() == owner._("Transferred")
    assert table.GetColumn(4).GetText() == owner._("Total")
    assert table.GetColumn(5).GetText() == owner._("Speed")
    assert progress == [True, True]
    assert frame.transfer_history.runs[1].run_id != first_preview
    captured = []
    monkeypatch.setattr(
        "btclone.ui.transfer_history.show_details",
        lambda *args, **kwargs: captured.append(args[-1]),
    )
    ui.details()
    assert expected_amount in captured[-1]
    history = frame.transfer_history
    frame.notebook.SetSelection(frame.notebook.FindPage(history))
    assert not table.IsShownOnScreen()
    assert history.table.IsShownOnScreen()
    assert not history.run_details.IsEnabled()
    history.table.Select(1)
    history.table.Focus(1)
    assert history.run_details.IsEnabled()
    history.run_details.SetFocus()
    click(history.run_details)
    assert captured[-1] == detail_text(
        history.runs[1], owner._, frame.translation.language, unit
    )
    assert history.runs[1].run_id not in captured[-1]
    context_command(monkeypatch, history.table, owner._("Run detai&ls..."))
    assert captured[-1] == captured[-2]
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    assert frame.transfers.selected() == p
    assert ui.availability()["start"]
    # A real second read preserves complete profile settings; retry is a new
    # preview and never silently replays the historical destructive operation.
    assert state.read_on_worker(lambda: TransferService(state.config).profiles()) == (
        p,
    )
    ui.next_poll = float("inf")


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("max_delete", [None, -1, 0, 7])
def test_native_transfer_form_labels_saved_values_and_review(
    language, max_delete, rclone_defaults, monkeypatch
):
    from mnemonic_helpers import assert_unique_mnemonics, control_labels
    from test_transfers import profile, run

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    p = replace(
        profile(),
        kind=TransferKind.SYNC,
        includes=("*.txt",),
        excludes=("secret/**",),
        bandwidth=12345,
        transfers=3,
        checkers=5,
        max_delete=rclone_defaults.max_delete if max_delete is None else max_delete,
        checksum=True,
    )
    dialog = TransferForm(
        parent, Translation(language), p.config_id, (), p, defaults=rclone_defaults
    )
    try:
        dialog.Show()
        app.Yield()
        assert dialog.collect() == p
        label = " ".join(
            dialog.fields["max_delete"].GetPrevSibling().GetLabel().split()
        )
        assert label == (
            "Maximum destination deletions per sync (-1 is unlimited; 0 blocks deletions)"
        )
        assert_unique_mnemonics(control_labels(dialog))
        dialog.advanced.SetValue(True)
        dialog.update_advanced()
        assert_unique_mnemonics(control_labels(dialog))
        for control in (
            *dialog.fields.values(),
            *(endpoint.location for endpoint in dialog.endpoints.values()),
            dialog.kind,
        ):
            previous = control.GetPrevSibling()
            assert isinstance(previous, wx.StaticText) and previous.GetLabel()
        assert dialog.checksum.GetLabel()
        r = run(profile=p, state=TransferState.REVIEW)
        message = review_text(r, Translation(language).gettext)
        assert "%(" not in message and r.run_id not in message
        assert Translation(language).gettext("Unknown") in detail_text(
            r, Translation(language).gettext
        )
        dialog.fields["max_delete"].ChangeValue("-2")
        errors = []
        monkeypatch.setattr(
            "btclone.ui.transfer_form.show_error", lambda *args: errors.append(args)
        )
        dialog.save()
        assert len(errors) == 1 and errors[-1][0] == dialog and errors[-1][2]
        assert not hasattr(dialog, "error")
        dialog.fields["max_delete"].ChangeValue("-1")
        assert dialog.collect().max_delete == -1
        dialog.fields["transfers"].ChangeValue("invalid")
        dialog.save()
        assert len(errors) == 2 and errors[-1][2]
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("result", [wx.ID_CANCEL, wx.ID_YES, wx.ID_APPLY])
def test_native_selectable_review_has_cancel_default(language, result, monkeypatch):
    from btclone.ui.transfer_review import confirm_transfer
    from btclone.ui.transfer_review_dialog import TransferReviewDialog

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    focus = wx.Button(parent, label="fixture")
    parent.Show()
    focus.SetFocus()
    app.Yield()
    translation = Translation(language)
    _ = translation.gettext
    errors, inspected = [], []
    original_modal = TransferReviewDialog.ShowModal

    def show(dialog):
        # This source-independent UI case supplies completed page readiness;
        # real worker/catalog workflows are covered in test_preview_native.py.
        dialog.browser.timer.Stop()

        def inspect():
            try:
                field = dialog.summary
                assert field.GetValue() == message and not field.IsEditable()
                assert isinstance(field.GetPrevSibling(), wx.StaticText)
                field.SelectAll()
                assert field.GetStringSelection() == message
                assert dialog.GetDefaultItem() == dialog.cancel
                assert not dialog.start.IsEnabled()
                dialog.browser.ready = True
                dialog.update()
                assert dialog.start.IsEnabled()
                inspected.append(True)
                if result == wx.ID_YES:
                    dialog.accept()
                elif result == wx.ID_APPLY:
                    dialog.renew()
                else:
                    dialog.EndModal(wx.ID_CANCEL)
            except BaseException as exc:
                errors.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(inspect)
        return original_modal(dialog)

    monkeypatch.setattr(TransferReviewDialog, "ShowModal", show)
    from test_transfers import run

    reviewed = run(state=TransferState.REVIEW, exit_code=0)
    controller = SimpleNamespace(
        current=reviewed,
        service=SimpleNamespace(review=(reviewed, None, time.monotonic())),
        owner=SimpleNamespace(busy=False),
        scheduling=SimpleNamespace(launch_paused=False),
        view=SimpleNamespace(translation=translation, size_unit=SizeUnit.AUTOMATIC),
        _=_,
    )
    message = review_text(reviewed, _, Translation(language).language)
    assert reviewed.run_id not in message and reviewed.profile.config_id not in message
    assert _("Ready to transfer") in message
    assert ("Exit code:") not in message
    assert ("To transfer:") in message
    assert ("Speed:") not in message
    changes_section = next(
        section
        for section in message.split("\n\n")
        if section.startswith("Expected changes")
    )
    assert changes_section.endswith(
        _("Reported deletions (preview): %(deletes)s") % {"deletes": _("Unknown")}
    )
    try:
        actual = confirm_transfer(parent, _("Transfer preview"), message, _, controller)
        assert not errors, errors
        assert inspected
        assert actual is (None if result == wx.ID_APPLY else result == wx.ID_YES)
    finally:
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    "state",
    [
        "ready",
        "busy",
        "background",
        "active",
        "preparing",
        "unobserved",
        "unavailable",
        "missing_rclone",
        "other",
    ],
)
@pytest.mark.parametrize("kind", list(TransferKind))
def test_native_transfer_context_actions_and_empty_space(
    language, state, kind, monkeypatch
):
    from types import SimpleNamespace

    from test_transfers import profile, run

    from btclone.ui.frame import MainFrame

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    translation = Translation(language)
    frame = MainFrame(translation, language)
    p = replace(profile(), kind=kind)
    recoveries = []
    owner = SimpleNamespace(
        frame=frame,
        _=translation.gettext,
        busy=state in {"busy", "background"},
        background=state == "background",
        closing=False,
        selected=None
        if state == "missing_rclone"
        else SimpleNamespace(state=State.READY),
        remotes=SimpleNamespace(
            ready=state not in {"unavailable", "missing_rclone"},
            config_id="other" if state == "other" else p.config_id,
        ),
        configuration=SimpleNamespace(
            current=ConfigView(None, ConfigState.MISSING),
            rclone_ready=lambda: state != "missing_rclone",
            operations=SimpleNamespace(open_recovery=recoveries.append),
        ),
    )
    service = SimpleNamespace(
        active=lambda: state in {"active", "unobserved"},
        cancel=Event(),
        cancel_run_id=None,
    )
    ui = TransferController(owner, service)
    ui.loaded = True
    ui.preparing = state == "preparing"
    if ui.preparing:
        ui.launch = TransferLaunch(p)
    latest = run(profile=p, state=TransferState.RUNNING, preview=False)
    if state == "active":
        ui.current = latest
    frame.transfers.render((p,), (latest,))
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    frame.Show()
    app.Yield()
    table = frame.transfers.table
    table.Select(0)
    table.Focus(0)
    menus = []
    invoked = []

    prompts = []

    def answer(dialog):
        prompts.append(dialog.GetMessage())
        return wx.ID_NO if len(prompts) == 1 else wx.ID_YES

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", answer)

    def record_cancel(target, event):
        ui.confirm_cancel(target, event)
        invoked.append("cancel")

    for key in ui.handlers:
        if key == "cancel":
            ui.handlers[key] = record_cancel
        else:
            ui.handlers[key] = lambda event, key=key: invoked.append(key)

    def capture(menu):
        menus.append(
            [
                (item.GetItemLabel(), item.IsEnabled())
                for item in menu.GetMenuItems()
                if not item.IsSeparator()
            ]
        )
        for item in menu.GetMenuItems():
            if not item.IsSeparator() and item.IsEnabled():
                menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))

    monkeypatch.setattr(
        table,
        "PopupMenu",
        capture,
    )

    def context(position):
        event = wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId(), position)
        event.SetEventObject(table)
        ui.context(event)

    try:
        system_action = []
        if state in {"unavailable", "missing_rclone"}:
            key = "configuration" if state == "unavailable" else "installations"
            item = frame.GetMenuBar().FindItemById(frame.actions[key])
            system_action = [(item.GetItemLabel(), item.IsEnabled())]
        context(wx.DefaultPosition)
        assert not service.cancel.is_set() and service.cancel_run_id is None
        if state in {"active", "preparing"}:
            assert len(prompts) == 1 and p.name in prompts[0]
        context(table.ClientToScreen(table.GetItemRect(0).GetTopLeft()))
        assert menus[0] == menus[1]
        order = [
            "run_now",
            "enqueue",
            "start",
            *(["resync"] if kind == TransferKind.BISYNC else []),
            "create",
            "edit",
            "duplicate",
            "delete",
            "cancel",
            "details",
            "schedule",
        ]
        enabled = (
            {"details", "delete", "create", "edit", "start", "enqueue", "run_now"}
            if state == "ready"
            else {"details"}
        )
        if state in {"other", "unavailable", "missing_rclone"}:
            enabled.add("delete")
        if state in {"other", "background"}:
            enabled.add("create")
        if state in {"ready", "background"}:
            enabled.update(("duplicate", "run_now"))
        if state in {"active", "unobserved", "background"}:
            enabled.add("enqueue")
        if state == "ready" and kind == TransferKind.BISYNC:
            enabled.add("resync")
        can_cancel = state in {"active", "preparing"}
        if can_cancel:
            enabled.add("cancel")
        assert (
            menus[0]
            == [
                (
                    ui.captions[key],
                    key in enabled,
                )
                for key in order
            ]
            + system_action
        )
        assert invoked == [key for key in order if key in enabled] * 2
        assert service.cancel.is_set() == (state == "preparing")
        if state == "active":
            assert service.cancel_run_id == latest.run_id
        context(table.ClientToScreen((10, table.GetClientSize().height - 5)))
        assert (
            menus[-1]
            == [
                (ui.captions["create"], state in {"ready", "other", "background"}),
            ]
            + ([(ui.captions["cancel"], True)] if can_cancel else [])
            + system_action
        )
        context(wx.DefaultPosition)
        assert menus[-1] == menus[-2]
        assert frame.transfers.selected() is None
        frame.transfers.render((), ())
        context(wx.DefaultPosition)
        assert menus[-1] == menus[-2]
        app.Yield()
        assert recoveries == ([table] * 5 if system_action else [])
        assert not hasattr(frame.transfers, "resolve")
        assert table.GetFirstSelected() == -1
        frame.transfers.render((p,), (run(profile=p),))
        table.Select(0)
        history = frame.transfer_history
        history.render((run(profile=p),))
        frame.notebook.SetSelection(frame.notebook.FindPage(history))
        run_details = []
        monkeypatch.setattr(
            ui.history,
            "details",
            lambda event: run_details.append(history.selected_run()),
        )
        table = history.table
        monkeypatch.setattr(table, "PopupMenu", capture)
        table.Select(0)
        table.Focus(0)
        context(wx.DefaultPosition)
        assert menus[-1] == [(translation.gettext("Run detai&ls..."), True)]
        assert run_details == [history.runs[0]]
        table.Select(0, False)
        count = len(menus)
        context(wx.DefaultPosition)
        assert len(menus) == count
        assert table.GetFirstSelected() == -1
        context(table.ClientToScreen(table.GetItemRect(0).GetTopLeft()))
        assert menus[-1] == [(translation.gettext("Run detai&ls..."), True)]
        assert run_details == [history.runs[0]] * 2
        count = len(menus)
        context(table.ClientToScreen((10, table.GetClientSize().height - 5)))
        assert len(menus) == count
        assert table.GetFirstSelected() == -1
    finally:
        frame.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_profile_menu_cancel_cannot_stop_unreported_scheduled_transfer(
    native_mount, monkeypatch
):
    state = native_mount
    owner, frame = state.owner, state.owner.frame
    destination = state.root / "scheduled-output"
    payload = b"scheduled follow-up\n" * 16_384

    def start_first():
        (state.backend / "payload.txt").write_bytes(payload)
        binding = state.config.verified_active()
        service = TransferService(state.config)
        scheduler = Scheduler(service)
        initial = TransferProfile.new(
            binding.config_id,
            "Initial copy",
            Endpoint(str(state.backend)),
            Endpoint(str(state.root / "initial-output")),
        )
        scheduled = TransferProfile.new(
            binding.config_id,
            "Scheduled copy",
            initial.source,
            Endpoint(str(destination)),
        )
        service.save(initial)
        service.save(scheduled)
        scheduler.save(
            Schedule(
                scheduled,
                binding.source,
                binding.path,
                binding.cwd,
                binding.location_context,
                state=ScheduleState.ENABLED,
            ),
            datetime.now(UTC) - timedelta(hours=2),
        )
        return service, scheduler, service.start(initial.profile_id), scheduled

    service, scheduler, initial, scheduled = state.read_on_worker(start_first)
    owner.transfers = ui = TransferController(owner, service, scheduler)
    ui.started(initial)
    ui.next_poll = float("inf")
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))

    def launch_after_completion():
        completed = wait(service)
        assert completed.run_id == initial.run_id
        assert completed.state == TransferState.SUCCEEDED
        return ui.scheduling.tick(completed)

    try:
        # The worker has launched a follow-up, but its readback is not yet visible.
        following = state.read_on_worker(launch_after_completion)
        assert following is not None and following.profile == scheduled
        assert ui.current == initial and service.active()
        monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: wx.ID_YES)
        context_command(monkeypatch, frame.transfers.table, ui.captions["cancel"])
        ui.next_poll = float("inf")
        assert not service.cancel.is_set()
        assert service.cancel_run_id == initial.run_id

        def verify():
            result = wait(service)
            assert result.run_id == following.run_id
            assert result.state == TransferState.SUCCEEDED
            assert (destination / "payload.txt").read_bytes() == payload

        state.read_on_worker(verify)
    finally:
        if service.active():
            service.cancel.set()
            state.read_on_worker(lambda: wait(service))


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", [MOUNT_CASES[0]])
def test_native_start_failure_refreshes_durable_history_without_f5(
    native_mount, monkeypatch
):
    from btclone.domain.models import Issue, OperationError
    from btclone.domain.transfers import Endpoint, TransferProfile

    state, owner = native_mount, native_mount.owner
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    state.read_on_worker(
        lambda: (state.backend / "payload").write_bytes(b"start failure fixture")
    )
    p = TransferProfile.new(
        state.read_on_worker(lambda: state.config.repository.active().config_id),
        "failed start",
        Endpoint(str(state.backend)),
        Endpoint(str(state.root / "failed-output")),
    )
    state.read_on_worker(lambda: service.save(p))
    ui.reload()
    pump(state.app, lambda: ui.loaded and not owner.busy)
    owner.frame.transfers.table.Select(0)
    monkeypatch.setattr(
        "btclone.ui.transfer_controller.confirm_transfer", lambda *args: True
    )

    from btclone.infrastructure.transfer_process import TransferProcess

    original_start = TransferProcess.start

    def failed_start(process, *args):
        if not process.run.preview:
            raise OperationError(Issue.CHECK_FAILED)
        return original_start(process, *args)

    monkeypatch.setattr(
        "btclone.infrastructure.transfer_process.TransferProcess.start", failed_start
    )
    ui.start()
    pump(state.app, lambda: state.errors and not owner.busy)
    assert state.errors == [Issue.CHECK_FAILED]
    state.errors.clear()
    pump(
        state.app,
        lambda: (
            owner.frame.transfer_history.runs
            and owner.frame.transfer_history.runs[0].state == TransferState.FAILED
            and not owner.busy
        ),
    )
    assert not service.active() and not ui.preparing and not ui.review_id
    assert owner.frame.transfers.table.GetItemText(0, 2) == owner._(
        "Failed / partial results possible"
    )
    assert not state.read_on_worker(lambda: (state.root / "failed-output").exists())
    ui.next_poll = float("inf")


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", [MOUNT_CASES[0]])
def test_native_defaults_failure_reports_error_without_opening_form(
    native_mount, monkeypatch
):
    import threading

    from btclone.domain.models import Issue, OperationError

    state, owner = native_mount, native_mount.owner
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    ui.reload()
    pump(state.app, lambda: ui.loaded and not owner.busy)
    calls = []

    def unavailable(config_id, *, include_bisync):
        assert threading.current_thread() is not threading.main_thread()
        assert include_bisync
        calls.append(config_id)
        raise OperationError(Issue.TRANSFER_DEFAULTS)

    def forbidden_dialog(*args, **kwargs):
        pytest.fail("Missing live defaults must never open a guessed profile")

    monkeypatch.setattr(service, "defaults", unavailable)
    monkeypatch.setattr(TransferForm, "ShowModal", forbidden_dialog)
    ui.create()
    pump(state.app, lambda: state.errors and not owner.busy)
    assert calls and state.errors == [Issue.TRANSFER_DEFAULTS]
    state.errors.clear()
    assert not state.read_on_worker(service.profiles)
    assert not service.active() and ui.loaded
    ui.next_poll = float("inf")
