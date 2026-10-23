"""Native job and history lists with stable selection and selectable measured details."""

from collections.abc import Callable
from datetime import datetime

import wx
from babel.numbers import format_decimal

from btclone.domain.models import Issue
from btclone.domain.transfers import (
    TransferKind,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.summary import Summary
from btclone.ui.transfer_metrics import megabytes


def state_text(state: TransferState, _: Callable[[str], str]) -> str:
    return {
        TransferState.PREVIEWING: _("Preparing preview"),
        TransferState.REVIEW: _("Ready for review"),
        TransferState.RUNNING: _("Running"),
        TransferState.CANCELLING: _("Cancelling"),
        TransferState.SUCCEEDED: _("Completed"),
        TransferState.FAILED: _("Failed / partial results possible"),
        TransferState.CANCELLED: _("Cancelled / partial results possible"),
        TransferState.INTERRUPTED: _("Interrupted / review required"),
    }[state]


def run_state_text(run: TransferRun, _: Callable[[str], str]) -> str:
    """Expired dry-runs require another preview; they have no uncertain writes."""
    if run.preview and run.state == TransferState.INTERRUPTED:
        return _("New preview required")
    return state_text(run.state, _)


def run_status_text(run: TransferRun, _: Callable[[str], str]) -> str:
    """Keep failure details discoverable without announcing provider text."""
    result = run_state_text(run, _)
    if run.issue != Issue.NONE:
        result += "\n" + issue_text(run.issue, _)
    if run.state == TransferState.FAILED or run.diagnostics:
        result += "\n" + _(
            "Open Transfer > Details to review the recorded error messages."
        )
    return result


def settings_text(p: TransferProfile, _: Callable[[str], str]) -> str:
    def limit(value: int | None) -> str:
        return str(value) if value is not None else _("rclone default")

    return _(
        "Include patterns: %(includes)s\nExclude patterns: %(excludes)s\nBandwidth limit (bytes/second; 0 is unlimited): %(bandwidth)s\nConcurrent file transfers: %(transfers)s\nConcurrent checks: %(checkers)s\nSync deletion limit: %(limit)s\nChecksum comparison: %(checksum)s\nBackup directory (empty disables version backups): %(backup)s\nBackup remote UUID: %(backup_id)s"
    ) % {
        "includes": "\n".join(p.includes),
        "excludes": "\n".join(p.excludes),
        "bandwidth": limit(p.bandwidth),
        "transfers": limit(p.transfers),
        "checkers": limit(p.checkers),
        "limit": limit(p.max_delete),
        "checksum": _("Yes") if p.checksum else _("No"),
        "backup": p.backup.path if p.backup else "",
        "backup_id": p.backup.remote_id if p.backup else "",
    }


def profile_text(p: TransferProfile, _: Callable[[str], str]) -> str:
    return (
        _(
            "Profile: %(name)s\nConfiguration UUID: %(config)s\nOperation: %(operation)s\nSource directory: %(source)s\nSource remote UUID: %(source_id)s\nDestination directory: %(destination)s\nDestination remote UUID: %(destination_id)s"
        )
        % {
            "name": p.name,
            "config": p.config_id,
            "operation": {
                TransferKind.COPY: _("Copy"),
                TransferKind.MOVE: _("Move"),
                TransferKind.SYNC: _("One-way sync"),
            }[p.kind],
            "source": p.source.path,
            "source_id": p.source.remote_id,
            "destination": p.destination.path,
            "destination_id": p.destination.remote_id,
        }
        + "\n\n"
        + settings_text(p, _)
    )


def detail_text(run: TransferRun, _: Callable[[str], str], language: str = "en") -> str:
    unknown = _("Unknown")
    m, p = run.metrics, run.profile

    def value(v):
        return str(v) if v is not None else unknown

    def amount(v: int | float | None) -> str:
        return megabytes(v, language) if v is not None else unknown

    result = _(
        "Profile: %(profile)s\nState: %(state)s\nStarted: %(start)s\nFinished: %(end)s\nRun UUID: %(run)s\nConfiguration UUID: %(config)s"
    ) % {
        "profile": p.name,
        "state": run_state_text(run, _),
        "start": run.started_at,
        "end": run.finished_at or unknown,
        "run": run.run_id,
        "config": p.config_id,
    }
    result += "\n" + _(
        "Operation: %(operation)s\nDry-run: %(preview)s\nExit code: %(exit)s"
    ) % {
        "operation": {
            TransferKind.COPY: _("Copy"),
            TransferKind.MOVE: _("Move"),
            TransferKind.SYNC: _("One-way sync"),
        }[p.kind],
        "preview": _("Yes") if run.preview else _("No"),
        "exit": value(run.exit_code),
    }
    result += "\n\n" + _(
        "Observed transferred (MB): %(bytes)s\nObserved total (MB): %(total)s\nSpeed (MB/s): %(speed)s\nETA seconds: %(eta)s\nCompleted file transfers: %(files)s\nChecks: %(checks)s\nErrors: %(errors)s\nObserved deletions: %(deletes)s"
    ) % {
        "bytes": amount(m.bytes),
        "total": amount(m.total),
        "speed": amount(m.speed),
        "eta": value(m.eta),
        "files": value(m.transfers),
        "checks": value(m.checks),
        "errors": value(m.errors),
        "deletes": value(m.deletes),
    }
    if run.preview:
        result += "\n\n" + _(
            "Preview: new files %(added)s; differing files / possible overwrites %(changed)s; destination-only files %(removed)s; possible source removals %(source)s; comparison errors %(errors)s. Sync deletion limit: %(limit)s."
        ) % {
            "added": run.added,
            "changed": run.changed,
            "removed": run.removed,
            "source": run.source_removals,
            "errors": run.report_errors,
            "limit": str(p.max_delete)
            if p.max_delete is not None
            else _("rclone default"),
        }
    result += "\n\n" + _(
        "Source: %(source)s\nSource remote UUID: %(source_id)s\nDestination: %(destination)s\nDestination remote UUID: %(destination_id)s"
    ) % {
        "source": run.source or p.source.path,
        "source_id": p.source.remote_id,
        "destination": run.destination or p.destination.path,
        "destination_id": p.destination.remote_id,
    }
    result += "\n" + _("Configuration file: %(path)s") % {"path": run.config_path}
    result += "\n\n" + settings_text(p, _)
    if run.issue != Issue.NONE:
        result += "\n\n" + issue_text(run.issue, _)
    if run.diagnostics:
        result += "\n\n" + _(
            "rclone error messages (sensitive details removed; original language):"
        )
        result += "\n" + "\n".join(run.diagnostics)
    elif run.state == TransferState.FAILED:
        result += "\n\n" + _("No detailed rclone error was recorded for this run.")
    if run.diagnostics_truncated:
        result += "\n" + _(
            "Some error messages or message text were omitted because of the diagnostic limits."
        )
    return result


def review_text(run: TransferRun, _: Callable[[str], str], language: str = "en") -> str:
    kind = {
        TransferKind.COPY: _("Copy"),
        TransferKind.MOVE: _("Move"),
        TransferKind.SYNC: _("One-way sync"),
    }[run.profile.kind]
    return (
        kind
        + "\n\n"
        + detail_text(run, _, language)
        + "\n\n"
        + _(
            "Start this operation? Existing destination files may be overwritten. Move removes transferred source files; sync deletes destination-only files up to the configured limit. A dry-run is an estimate, not a transaction or snapshot: local and remote data may change before execution. Stop other writers. Cancellation cannot undo completed changes. No automatic retry is performed."
        )
    )


class TransfersPanel(wx.Panel):
    def __init__(self, parent, translation: Translation) -> None:
        super().__init__(parent)
        self._ = _ = translation.gettext
        self.translation = translation
        self.rows: tuple[TransferProfile, ...] = ()
        self.runs: tuple[TransferRun, ...] = ()
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(self, label=_("Transfer profiles")), 0, wx.ALL, 8)
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, caption in enumerate(
            (
                _("Profile"),
                _("Operation"),
                _("State"),
                _("Transferred (MB)"),
                _("Total (MB)"),
                _("Speed (MB/s)"),
                _("ETA seconds"),
            )
        ):
            self.table.InsertColumn(i, caption, width=self.FromDIP(220))
        layout.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)
        self.status = Summary(
            self,
            _(
                "Use Transfer > Add to prepare a real job. Preview is required before every start. Only one transfer runs at a time; running mounts require an additional start confirmation."
            ),
        )
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 8)
        layout.Add(
            wx.StaticText(self, label=_("Run history (newest first)")), 0, wx.ALL, 8
        )
        self.history = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, caption in enumerate((_("Profile"), _("State"), _("Started"))):
            self.history.InsertColumn(i, caption, width=self.FromDIP(220))
        layout.Add(self.history, 1, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(layout)

    def selected(self) -> TransferProfile | None:
        row = self.table.GetFirstSelected()
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def render(
        self, rows: tuple[TransferProfile, ...], runs: tuple[TransferRun, ...]
    ) -> None:
        selection = self.selected()
        history_row = self.history.GetFirstSelected()
        history_id = (
            self.runs[history_row].run_id if 0 <= history_row < len(self.runs) else None
        )
        focused = {}
        for table, values in ((self.table, self.rows), (self.history, self.runs)):
            index = table.GetFocusedItem()
            if 0 <= index < len(values):
                item = values[index]
                focused[table] = (
                    item.profile_id
                    if isinstance(item, TransferProfile)
                    else item.run_id
                )
        self.rows, self.runs = rows, runs
        # Update stable native rows in place so polling does not steal focus or
        # recreate the accessibility tree every second.
        for table, values in ((self.table, rows), (self.history, runs)):
            while table.GetItemCount() > len(values):
                table.DeleteItem(table.GetItemCount() - 1)
            for i, item in enumerate(values):
                run = (
                    next(
                        (r for r in runs if r.profile.profile_id == item.profile_id),
                        None,
                    )
                    if isinstance(item, TransferProfile)
                    else item
                )
                name = (
                    item.name
                    if isinstance(item, TransferProfile)
                    else item.profile.name
                )
                if i >= table.GetItemCount():
                    table.InsertItem(i, name)
                elif table.GetItemText(i) != name:
                    table.SetItem(i, 0, name)
                operation = (
                    {
                        TransferKind.COPY: self._("Copy"),
                        TransferKind.MOVE: self._("Move"),
                        TransferKind.SYNC: self._("One-way sync"),
                    }[item.kind]
                    if isinstance(item, TransferProfile)
                    else run_state_text(item, self._)
                )
                state = (
                    run_state_text(run, self._)
                    if isinstance(item, TransferProfile) and run
                    else self._("Not run")
                    if isinstance(item, TransferProfile)
                    else self.translation.time(datetime.fromisoformat(item.started_at))
                )
                for column, text in ((1, operation), (2, state)):
                    if table.GetItemText(i, column) != text:
                        table.SetItem(i, column, text)
                if isinstance(item, TransferProfile):
                    for column, metric in enumerate(
                        ("bytes", "total", "speed", "eta"), 3
                    ):
                        value = getattr(run.metrics, metric) if run else None
                        display = (
                            self._("Unknown")
                            if value is None
                            else megabytes(value, self.translation.language)
                            if metric != "eta"
                            else format_decimal(value, locale=self.translation.language)
                        )
                        if table.GetItemText(i, column) != display:
                            table.SetItem(i, column, display)
                chosen = bool(
                    selection
                    and isinstance(item, TransferProfile)
                    and selection.profile_id == item.profile_id
                ) or bool(isinstance(item, TransferRun) and history_id == item.run_id)
                if bool(table.GetItemState(i, wx.LIST_STATE_SELECTED)) != chosen:
                    table.Select(i, chosen)
                identity = (
                    item.profile_id
                    if isinstance(item, TransferProfile)
                    else item.run_id
                )
                if focused.get(table) == identity and table.GetFocusedItem() != i:
                    table.Focus(i)
