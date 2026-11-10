"""Native English Bisync editing, explicit resync and selectable dry-run review."""

import time
from dataclasses import replace
from pprint import pformat
from types import SimpleNamespace

import pytest
import wx
from native_focus_helpers import focus_state
from native_mount_helpers import MOUNT_CASES
from native_mount_helpers import native_mount as native_mount
from test_bisync import bisync
from test_native import pump
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.domain.bisync import BisyncOptions
from btclone.domain.models import Language
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferMetrics,
    TransferState,
)
from btclone.infrastructure.bisync_runtime import BisyncPreview
from btclone.infrastructure.localization import Translation
from btclone.ui.bisync_options import BisyncOptionsPanel, choose_resync
from btclone.ui.bisync_text import access_check_notice
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_endpoint import TransferInputError
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_review_dialog import TransferReviewDialog
from btclone.ui.transfers_panel import TransfersPanel


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("saved", ["inherited", "different", "same"])
def test_native_bisync_choices_show_dynamic_defaults_and_preserve_overrides(
    language, saved
):
    app = wx.App(False)
    parent = wx.Frame(None)
    _ = Translation(language).gettext
    defaults = BisyncOptions(
        conflict_resolve="older", conflict_loser="delete", check_sync="only"
    )
    explicit = saved != "inherited"
    options = (
        BisyncOptions(conflict_resolve="none", conflict_loser="num", check_sync="true")
        if explicit
        else BisyncOptions()
    )
    if saved == "same":
        options = defaults
    panel = BisyncOptionsPanel(parent, _, options, defaults)
    try:
        for key, values in panel.choices.items():
            control = panel.controls[key]
            assert control.GetCount() == len(values)
            assert _("rclone default") not in control.GetStrings()
            assert values[control.GetSelection()] == getattr(
                options if explicit else defaults, key
            )
            label = control.GetPrevSibling()
            assert isinstance(label, wx.StaticText) and label.GetLabel()
        assert panel.collect() == options
        # Selecting alternatives saves overrides; returning to an inherited
        # default delegates again. Explicit saved values remain explicit.
        for key, values in panel.choices.items():
            alternative = next(v for v in values if v != getattr(defaults, key))
            panel.controls[key].SetSelection(values.index(alternative))
            assert getattr(panel.collect(), key) == alternative
            panel.controls[key].SetSelection(values.index(getattr(defaults, key)))
            assert getattr(panel.collect(), key) == (
                getattr(defaults, key) if explicit else ""
            )
    finally:
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    "truncated,incomplete", [(False, False), (True, False), (False, True)]
)
def test_native_bisync_form_defaults_options_and_report(
    language, truncated, incomplete, rclone_defaults, monkeypatch
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    translation = Translation(language)
    _ = translation.gettext
    p = bisync()
    form = TransferForm(
        parent, translation, p.config_id, (), p, defaults=rclone_defaults
    )
    try:
        form.Show()
        app.Yield()
        assert form.kind.GetStringSelection() == _(
            "Bisync (bidirectional synchronization)"
        )
        assert form.bisync_notice.IsShownOnScreen()
        assert not form.bisync_options.IsShownOnScreen()
        form.advanced.SetValue(True)
        form.update_advanced()
        assert form.bisync_options.IsShownOnScreen()
        assert form.bisync_options.IsShown()
        assert form.bisync_options.access_notice.IsShown()
        assert " ".join(
            form.bisync_options.access_notice.GetLabel().split()
        ) == " ".join(access_check_notice(_).split())
        assert not form.fields["max_delete"].IsShown()
        assert form.fields["source_backup"].IsShown()
        assert form.collect().bisync == BisyncOptions()
        assert form.bisync_options.controls[
            "conflict_resolve"
        ].GetStringSelection() == _("Keep both versions")
        assert not form.bisync_options.controls["force"].GetValue()
        form.bisync_options.controls["compare"].ChangeValue("invalid comparison")
        with pytest.raises(TransferInputError) as problem:
            form.collect()
        assert problem.value.control == form.bisync_options.controls["compare"]
        form.bisync_options.controls["compare"].ChangeValue("")
        form.fields["transfers"].ChangeValue("64")
        form.fields["checkers"].ChangeValue("128")
        form.fields["source_backup"].ChangeValue("C:\\source-versions")
        form.bisync_options.controls["max_delete"].ChangeValue("75")
        form.bisync_options.controls["force"].SetValue(True)
        saved = form.collect()
        assert saved.transfers == 64 and saved.checkers == 128
        assert saved.bisync.max_delete == 75 and saved.bisync.force
        assert saved.source_backup == Endpoint("C:\\source-versions")
        form.set_pending(True)
        assert not form.bisync_options.IsEnabled()
        form.set_pending(False)
        form.kind.SetSelection(list(TransferKind).index(TransferKind.COPY))
        form.update_kind()
        assert not form.bisync_options.IsShown()
        assert not form.fields["source_backup"].IsShown()
        assert not form.fields["max_delete"].IsShown()
        form.kind.SetSelection(list(TransferKind).index(TransferKind.SYNC))
        form.update_kind()
        assert form.fields["max_delete"].IsShownOnScreen()
    finally:
        form.Destroy()
    r = run(profile=p, state=TransferState.REVIEW)
    panel = TransfersPanel(parent, translation)
    planned = replace(r, metrics=TransferMetrics(bytes=9, total=99, speed=2, eta=1))
    panel.render((p,), (planned,), (planned,))
    assert all(
        panel.table.GetItemText(0, column) == _("Unknown") for column in (3, 5, 6)
    )
    report = BisyncPreview(r.run_id)
    path = "nested/Müller's ausführlicher Dateiname_2026-11-01.txt"
    report.add({"msg": "Skipped copy", "object": path, "skipped": "copy"})
    report.add(
        {
            "msg": "Skipped remove directory",
            "object": "nested",
            "skipped": "remove directory",
        }
    )
    report.finish(True)
    report.truncated = truncated
    report.deletion_check_incomplete = incomplete
    controller = SimpleNamespace(
        service=SimpleNamespace(
            review=(r, None, time.monotonic()), preview_catalog=report
        ),
        owner=SimpleNamespace(busy=False),
        _=_,
    )
    dialog = TransferReviewDialog(
        parent, _("Review and start transfer"), "fixture", _, controller, r
    )
    try:
        dialog.Show()
        app.Yield()
        assert dialog.browser is None and dialog.valid()
        assert dialog.notebook.GetPageText(1) == _("Dry-run report")
        field = next(
            c
            for c in dialog.notebook.GetPage(1).GetChildren()
            if isinstance(c, wx.TextCtrl)
        )
        assert not field.IsEditable() and path in field.GetValue()
        assert dialog.notebook.GetSelection() == 0
        assert path in dialog.summary.GetValue()
        for control in (field, dialog.summary):
            text = control.GetValue()
            assert text.count(report.deletions_with_copies) == 1
            assert text.index(report.deletions_with_copies) < text.index(path)
        assert _("Dry-run report") in dialog.summary.GetValue()
        assert not dialog.summary.IsEditable()
        notice = _(
            "The displayed Bisync report was shortened. This does not limit the transfer; review both directories and the settings before starting."
        )
        assert (notice in dialog.summary.GetValue()) == truncated
        assert (notice in field.GetValue()) == truncated
        incomplete_notice = _(
            "The Bisync deletion check is incomplete. Some deletions may lack a matching-copy warning. Review both sides before starting."
        )
        for control in (dialog.summary, field):
            text = control.GetValue()
            assert (incomplete_notice in text) == incomplete
            if incomplete:
                assert text.index(incomplete_notice) < text.index(
                    report.deletions_with_copies
                )
        assert dialog.GetDefaultItem() == dialog.cancel
        dialog.summary.SelectAll()
        assert dialog.summary.GetStringSelection() == dialog.summary.GetValue()
        field.SelectAll()
        assert field.GetStringSelection() == field.GetValue()
        from unittest.mock import MagicMock

        event = MagicMock()
        event.ControlDown.return_value = True
        event.GetKeyCode.return_value = ord("F")
        dialog.key(event)
        event.Skip.assert_called_once()
        report.close()
        dialog.update()
        assert not dialog.valid() and not dialog.start.IsEnabled()
    finally:
        dialog.stop()
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES[:2])
def test_native_real_bisync_resync_review_start_and_cancel(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    service = state.read_on_worker(lambda: TransferService(state.config))
    first, second = state.root / "bisync-first", state.root / "bisync-second"

    def setup():
        first.mkdir()
        second.mkdir()
        (first / "one.txt").write_bytes(b"native path1")
        (second / "two.txt").write_bytes(b"native path2")
        p = replace(
            bisync(),
            config_id=state.config.verified_active().config_id,
            source=Endpoint(str(first)),
            destination=Endpoint(str(second)),
        )
        service.save(p)
        return p

    p = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    ui.next_poll = float("inf")
    ui.reload()
    pump(app, lambda: not owner.busy and ui.loaded)
    frame.transfers.table.Select(0)
    ui.enable()
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_resync"])
    monkeypatch.setattr("btclone.ui.bisync_options.choose_resync", lambda *_: "default")
    original = TransferReviewDialog.ShowModal
    reviews = []
    accept = [False]

    def show(dialog):
        def inspect():
            assert dialog.run.bisync_resync == "default"
            assert dialog.valid() and dialog.browser is None
            assert dialog.summary.GetValue()
            assert "one.txt" in dialog.summary.GetValue()
            assert "two.txt" in dialog.summary.GetValue()
            assert wx.Window.FindFocus() == dialog.summary
            reviews.append(dialog.report.text)
            dialog.EndModal(wx.ID_YES if accept[0] else wx.ID_CANCEL)

        wx.CallAfter(inspect)
        return original(dialog)

    monkeypatch.setattr(TransferReviewDialog, "ShowModal", show)
    ui.resync()
    pump(app, lambda: not owner.busy and not ui.preparing)
    assert reviews and service.review is None
    assert wx.Window.FindFocus() == ui.view.table, pformat(focus_state(ui.view.table))
    assert not state.read_on_worker(lambda: (second / "one.txt").exists())
    accept[0] = True
    ui.resync()
    pump(app, lambda: not owner.busy and ui.current.state == TransferState.SUCCEEDED)
    assert (
        state.read_on_worker(lambda: (second / "one.txt").read_bytes())
        == b"native path1"
    )
    assert (
        state.read_on_worker(lambda: (first / "two.txt").read_bytes())
        == b"native path2"
    )
    assert ui.current.profile == p and not state.errors
    assert wx.Window.FindFocus() == ui.view.table, pformat(focus_state(ui.view.table))


@pytest.mark.native
def test_resync_choice_cancel_and_default(monkeypatch):
    app = wx.App(False)
    parent = wx.Frame(None)
    results = iter((wx.ID_CANCEL, wx.ID_OK))
    monkeypatch.setattr(wx.SingleChoiceDialog, "ShowModal", lambda self: next(results))
    try:
        assert choose_resync(parent, lambda s: s) == ""
        assert choose_resync(parent, lambda s: s) == "default"
    finally:
        parent.Destroy()
        app.Yield()
        app.Destroy()
