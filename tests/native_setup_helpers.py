"""Drive explicit final save through a real native modal event loop in tests."""

import time

import wx


def save_when_ready(form, show_modal):
    deadline = time.monotonic() + 60
    pending = [None]

    def finish():
        if form.step == 2 and form.next.IsEnabled():
            form.validate(wx.CommandEvent())
        elif time.monotonic() >= deadline:
            session = form.on_prepare.__self__
            session.service.service.cancel.set()
            form.Close()
            pending[0] = wx.CallLater(20, finish)
        else:
            pending[0] = wx.CallLater(20, finish)

    pending[0] = wx.CallLater(20, finish)
    result = show_modal(form)
    if pending[0] is not None:
        pending[0].Stop()
    assert result == wx.ID_OK
    return result
