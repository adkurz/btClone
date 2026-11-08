"""Native label order for lists and provider search without duplicated names."""

import pytest
import wx
from native_label_helpers import assert_native_label
from test_native import app as app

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
            frame.transfers.history,
            picker.search,
            picker.providers,
        ):
            assert_native_label(control)
        frame.Show()
        picker.Show()
        app.Yield()
        picker.search.SetFocus()
        app.Yield()
        assert wx.Window.FindFocus() == picker.search
        picker.search.ChangeValue("local")
        picker.filter()
        assert picker.providers.GetCount() == 1
        assert picker.selected.name == "local"
        picker.search.ChangeValue("no such provider")
        picker.filter()
        assert picker.providers.GetCount() == 0
        assert picker.selected is None and not picker.ok.IsEnabled()
        for control in (picker.search, picker.providers):
            assert_native_label(control)
    finally:
        picker.Destroy()
        frame.Destroy()
        app.Yield()
