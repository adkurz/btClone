"""Native label order for lists and provider search without duplicated names."""

import pytest
import win32con
from native_keyboard_helpers import keyboard_modifiers, post_key
from native_label_helpers import assert_native_label
from test_native import app as app
from test_native import pump

from btclone.domain.models import Language
from btclone.domain.remotes import Provider
from btclone.infrastructure.localization import Translation
from btclone.ui.frame import MainFrame
from btclone.ui.provider_picker import ProviderPicker


@pytest.mark.native
def test_main_lists_and_provider_search_keep_native_labels(app):
    translation = Translation(Language.ENGLISH)
    frame = MainFrame(translation, Language.ENGLISH)
    picker = ProviderPicker(
        frame,
        (Provider("local", "Local", ()),),
        lambda provider: provider.description,
        translation.gettext,
    )
    try:
        for control in (
            frame.installation_window.rclone_list,
            frame.transfers.table,
            frame.transfer_queue.table,
            frame.transfer_history.table,
            picker.search,
            picker.providers,
        ):
            assert_native_label(control)
        frame.Show()
        picker.Show()
        app.Yield()
        picker.search.ChangeValue("local")
        picker.filter()
        assert picker.providers.GetCount() == 1
        assert picker.selected.name == "local"
        picker.search.ChangeValue("no such provider")
        picker.filter()
        assert picker.providers.GetCount() == 0
        assert picker.selected is None and not picker.ok.IsEnabled()
        assert picker.ok.GetParent() == picker
        for control in (picker.search, picker.providers):
            assert_native_label(control)
    finally:
        picker.Destroy()
        frame.Destroy()
        app.Yield()


@pytest.mark.native
def test_transfer_tabs_are_reachable_from_main_tab_headers(app):
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    notebook = frame.notebook
    try:
        frame.Show()
        frame.Raise()
        notebook.SetSelection(notebook.FindPage(frame.mounts))
        notebook.SetFocus()
        pages = (frame.transfers, frame.transfer_queue, frame.transfer_history)
        with keyboard_modifiers():
            for key, destinations in (
                (win32con.VK_RIGHT, pages),
                (win32con.VK_LEFT, (frame.transfer_queue, frame.transfers)),
            ):
                for page in destinations:
                    post_key(notebook, key)
                    pump(app, lambda page=page: notebook.GetCurrentPage() == page)
                    for candidate in pages:
                        assert candidate.table.IsShownOnScreen() == (candidate is page)
    finally:
        frame.Destroy()
        app.Yield()
