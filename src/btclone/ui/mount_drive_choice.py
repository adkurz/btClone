"""Native free-letter selection with bounded background namespace queries."""

from concurrent.futures import Future, ThreadPoolExecutor

import wx

from btclone.domain.models import OperationError
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_targets import free_drive_letters


class MountDriveChoice(wx.Panel):
    """Own one query at a time; deliver results only while the panel exists."""

    def __init__(
        self,
        parent: wx.Window,
        translation: Translation,
        target: str = "",
        *,
        assigned: tuple[str, ...] = (),
    ) -> None:
        super().__init__(parent)
        self._ = _ = translation.gettext
        self.preferred = target
        self.assigned = assigned
        self.worker = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="drive-choice"
        )
        self.pending: Future[tuple[str, ...]] | None = None
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(self, label=_("Free &drive letter (D: to Z:)")))
        self.choice = wx.Choice(self)
        layout.Add(self.choice, 0, wx.EXPAND | wx.TOP, 6)
        self.refresh_button = wx.Button(self, label=_("Refresh drive &letters"))
        layout.Add(self.refresh_button, 0, wx.TOP, 6)
        self.status = wx.StaticText(self, label="")
        layout.Add(self.status, 0, wx.EXPAND | wx.TOP, 6)
        self.SetSizer(layout)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.loaded, self.timer)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.destroyed)
        self.refresh_button.Bind(wx.EVT_BUTTON, self.refresh)

    def refresh(self, event: wx.Event | None = None) -> None:
        if self.pending is not None:
            return
        self.preferred = self.choice.GetStringSelection() or self.preferred
        self.choice.Disable()
        self.status.SetLabel(self._("Checking free drive letters..."))
        self.pending = self.worker.submit(free_drive_letters)
        self.timer.Start(50)

    def loaded(self, event: wx.Event) -> None:
        if self.pending is None or not self.pending.done():
            return
        self.timer.Stop()
        pending, self.pending = self.pending, None
        try:
            letters = pending.result()
        except OSError, OperationError:
            letters = ()
            message = self._(
                "Drive letters could not be checked. Refresh to try again."
            )
        else:
            message = (
                self._("No free drive letters are available. Refresh to check again.")
                if not letters
                else self._(
                    "The previous drive letter is unavailable. Select a free letter."
                )
                if self.preferred and self.preferred not in letters
                else self._(
                    "Only currently free letters are listed. Availability is checked again when mounting."
                )
            )
        self.choice.SetItems(letters)
        if self.preferred in letters:
            self.choice.SetStringSelection(self.preferred)
        elif letters and not self.preferred:
            # A stopped profile's drive may be free in Windows. Leave those
            # letters available for explicit selection, but never suggest one.
            suggested = next(
                (letter for letter in letters if letter not in self.assigned), None
            )
            if suggested:
                self.choice.SetStringSelection(suggested)
            else:
                self.choice.SetSelection(wx.NOT_FOUND)
                message = self._(
                    "All free letters are used by saved profiles. Choose a letter or use automatic selection."
                )
        self.choice.Enable(bool(letters))
        self.status.SetLabel(message)
        self.status.Wrap(self.FromDIP(500))
        self.GetParent().Layout()
        self.GetParent().FitInside()

    def destroyed(self, event: wx.WindowDestroyEvent) -> None:
        if event.GetEventObject() is self:
            self.timer.Stop()
            self.worker.shutdown(wait=False, cancel_futures=True)
        event.Skip()

    def value(self) -> str:
        """Require a completed successful query and an explicit valid selection."""
        if self.pending is not None or not (value := self.choice.GetStringSelection()):
            raise ValueError("No free drive letter selected")
        return value
