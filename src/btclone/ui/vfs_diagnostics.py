"""Selectable native diagnostics; queue names remain ephemeral and unlogged."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from btclone.application.vfs_diagnostics import diagnostics, forget_directories
from btclone.domain.vfs_diagnostics import VfsDiagnostics
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text

if TYPE_CHECKING:
    from btclone.ui.mount_controller import MountController


def text(result: VfsDiagnostics, _: Callable[[str], str]) -> str:
    def known(value: int | None) -> str:
        return str(value) if value is not None else _("Unknown")

    lines = [
        _(
            "Observed: %(time)s\nCache bytes: %(bytes)s; cached files: %(files)s\nOut of space: %(space)s"
        )
        % {
            "time": result.checked_at,
            "bytes": known(result.bytes_used),
            "files": known(result.files),
            "space": _("Unknown")
            if result.out_of_space is None
            else _("Yes")
            if result.out_of_space
            else _("No"),
        }
    ]
    lines.append(
        _("Supported control operations: %(routes)s")
        % {
            "routes": ", ".join(sorted(result.routes))
            if result.routes is not None
            else _("Unknown")
        }
    )
    lines.append(
        _("Backend capabilities: %(features)s")
        % {
            "features": ", ".join(
                key + ": " + (_("Yes") if value else _("No"))
                for key, value in result.features
            )
            if result.features is not None
            else _("Unknown")
        }
    )
    if result.queue is None:
        lines.append(
            _("Upload queue unavailable. This does not mean that it is empty.")
        )
    else:
        lines.append(
            _("Observed upload queue — entries: %(count)s")
            % {"count": len(result.queue)}
        )
        for entry in result.queue:
            lines.append(
                _(
                    "%(name)s\nBytes: %(size)s; attempts: %(tries)s; eligible in seconds: %(expiry)s; uploading: %(uploading)s"
                )
                % {
                    "name": entry.name,
                    "size": entry.size,
                    "tries": entry.tries,
                    "expiry": entry.expiry,
                    "uploading": _("Yes") if entry.uploading else _("No"),
                }
            )
    lines.append(issue_text(result.issue, _))
    return "\n\n".join(lines)


def show(controller: MountController, event: wx.Event | None = None) -> None:
    profile = controller.view.selected()
    if profile:
        controller.owner.submit(
            lambda: diagnostics(controller.service, profile.profile_id),
            lambda result: show_details(
                controller.owner.frame,
                controller._("VFS queue and capabilities"),
                text(result, controller._),
            ),
            "mount",
        )


def forget(controller: MountController, event: wx.Event | None = None) -> None:
    profile = controller.view.selected()
    if profile and confirmation(
        controller.owner.frame,
        controller._("Forget directory metadata"),
        controller._(
            "Close applications using this mount. Forget its cached directory listings so that rclone reads them again? Pending, failed or unknown writes block this action. Cached file contents and upload data are preserved."
        ),
    ):
        controller.owner.submit(
            lambda: forget_directories(
                controller.service, profile.profile_id, confirmed=True
            ),
            lambda result: show_details(
                controller.owner.frame,
                controller._("VFS queue and capabilities"),
                text(result, controller._),
            ),
            "mount",
        )
