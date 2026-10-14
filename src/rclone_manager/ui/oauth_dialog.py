"""Reviewable native authorization progress; cancellation waits for the worker."""

import queue
from collections.abc import Callable

import wx

from rclone_manager.application.remote_oauth import request_cancel
from rclone_manager.application.remotes import RemoteService


class OAuthDialog(wx.Dialog):
    def __init__(
        self, parent: wx.Window, service: RemoteService, _: Callable[[str], str]
    ) -> None:
        super().__init__(
            parent,
            title=_("Browser authorization"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.service, self._ = service, _
        self.url = ""
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(self, label=_("Authorization status")), 0, wx.ALL, 12)
        self.status = wx.TextCtrl(
            self,
            value=_(
                "Waiting for rclone to start browser authorization. Complete the provider's sign-in in your browser, then return here. Provider pages may have their own accessibility limitations. The original configuration remains unchanged until validation and save finish."
            ),
            style=wx.TE_MULTILINE | wx.TE_READONLY,
        )
        layout.Add(self.status, 1, wx.EXPAND | wx.ALL, 12)
        self.open = wx.Button(self, label=_("&Open authorization in browser"))
        self.open.Disable()
        layout.Add(self.open, 0, wx.ALL, 12)
        self.cancel = wx.Button(self, wx.ID_CANCEL, _("&Cancel"))
        layout.Add(self.cancel, 0, wx.ALL | wx.ALIGN_RIGHT, 12)
        self.SetSizer(layout)
        self.SetSize(self.FromDIP((650, 350)))
        self.SetMinSize(self.FromDIP((500, 300)))
        self.open.Bind(wx.EVT_BUTTON, lambda event: wx.LaunchDefaultBrowser(self.url))
        self.cancel.Bind(wx.EVT_BUTTON, self.request_cancel)
        self.Bind(wx.EVT_CLOSE, self.request_cancel)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.poll, self.timer)
        self.timer.Start(100)
        self.status.SetFocus()

    def request_cancel(self, event: wx.Event) -> None:
        if isinstance(event, wx.CloseEvent) and event.CanVeto():
            event.Veto()
        accepted = request_cancel(self.service)
        self.cancel.Disable()
        self.open.Disable()
        self.status.ChangeValue(
            self._(
                "Cancellation requested. Waiting for the owned authorization process to stop."
            )
            if accepted
            else self._(
                "Authorization has finished and saving has started. Waiting for the verified save outcome; cancellation is no longer available."
            )
        )

    def poll(self, event: wx.TimerEvent) -> None:
        if self.service.auth_committing.is_set():
            self.cancel.Disable()
            self.open.Disable()
            message = self._(
                "Authorization has finished and saving has started. Waiting for the verified save outcome; cancellation is no longer available."
            )
            if self.status.GetValue() != message:
                self.status.ChangeValue(message)
            return
        try:
            self.url = self.service.auth_urls.get_nowait()
        except queue.Empty:
            return
        if not self.service.auth_cancel.is_set():
            self.open.Enable()
            self.status.ChangeValue(
                self._(
                    "Authorization is running. Complete sign-in in your browser. This setup expires ten minutes after it began."
                )
            )
            wx.LaunchDefaultBrowser(self.url)

    def dispose(self) -> None:
        self.timer.Stop()
        self.url = ""
        self.Destroy()
