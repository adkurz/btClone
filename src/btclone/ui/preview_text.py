"""Localized preview columns and selectable per-operation explanations."""

from collections.abc import Callable

from btclone.domain.models import SizeUnit
from btclone.domain.transfer_preview import (
    PreviewAction,
    PreviewEntry,
    PreviewSide,
    PreviewType,
)
from btclone.domain.transfers import TransferRun
from btclone.ui.transfer_metrics import byte_size


def action_text(action: PreviewAction, _: Callable[[str], str]) -> str:
    return {
        PreviewAction.CREATE: _("Create"),
        PreviewAction.OVERWRITE: _("Overwrite"),
        PreviewAction.DELETE: _("Delete"),
        PreviewAction.REMOVE_SOURCE: _("Remove after successful transfer"),
        PreviewAction.CONTAINS: _("Contains changes"),
        PreviewAction.METADATA: _("Update properties"),
    }[action]


def side_text(side: PreviewSide, _: Callable[[str], str]) -> str:
    return _("Source") if side == PreviewSide.SOURCE else _("Destination")


def type_text(kind: PreviewType, _: Callable[[str], str]) -> str:
    return _("File") if kind == PreviewType.FILE else _("Directory")


def columns(
    entry: PreviewEntry,
    _: Callable[[str], str],
    language: str = "en",
    size_unit: SizeUnit = SizeUnit.AUTOMATIC,
) -> tuple[str, ...]:
    return (
        entry.name,
        side_text(entry.side, _),
        action_text(entry.action, _),
        type_text(entry.kind, _),
        ""
        if entry.kind == PreviewType.DIRECTORY
        else _("Unknown")
        if entry.size is None
        else byte_size(entry.size, language, size_unit),
        entry.path,
    )


def entry_details(
    entry: PreviewEntry, run: TransferRun, _: Callable[[str], str]
) -> str:
    endpoint = run.source if entry.side == PreviewSide.SOURCE else run.destination
    explanation = {
        PreviewAction.CREATE: _(
            "This item is expected to be created on the indicated side."
        ),
        PreviewAction.OVERWRITE: _(
            "The existing destination file is expected to be overwritten with source content."
        ),
        PreviewAction.DELETE: _(
            "This item is expected to be removed from the indicated side. Configured version backups still apply."
        ),
        PreviewAction.REMOVE_SOURCE: _(
            "The source file is expected to be removed only after a successful transfer or verification of identical destination content."
        ),
        PreviewAction.CONTAINS: _(
            "This directory contains affected items. This row does not mean the directory itself will be created or deleted."
        ),
        PreviewAction.METADATA: _(
            "rclone reports a planned change to file properties, such as its modification time."
        )
        if entry.kind == PreviewType.FILE
        else _(
            "rclone reports a planned change to directory properties, such as its modification time."
        ),
    }[entry.action]
    return _(
        "Name: %(name)s\nChanges on: %(side)s\nAction: %(action)s\nType: %(type)s\nEndpoint: %(endpoint)s\nRelative path: %(path)s\n\n%(explanation)s"
    ) % {
        "name": entry.name,
        "side": side_text(entry.side, _),
        "action": action_text(entry.action, _),
        "type": type_text(entry.kind, _),
        "endpoint": endpoint,
        "path": entry.path,
        "explanation": explanation,
    }
