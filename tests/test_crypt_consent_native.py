"""Native Crypt risk information and exact preservation of imported values."""

from pathlib import Path

import pytest
import wx
from native_setup_helpers import fixture_io, read_on_worker
from test_native import app as app
from test_native import pump
from test_remote_setup_native import click
from test_remote_setup_native import native_setup as native_setup

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.domain.remotes import Option
from btclone.ui.option_input import OptionInput


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_crypt_settings_show_risks_and_save_real_options(
    app, native_setup, language, mode
):
    service, remotes, form, setup, closed = native_setup(
        mode,
        ConfigSourceMode.EXPLICIT_PATH,
        language,
        backend="crypt",
        name="native-vault",
    )
    original = Path(read_on_worker(app, setup, service.repository.active).path)
    before = fixture_io(app, original.read_bytes)
    target = original.parent / "native-content"
    fixture_io(app, target.mkdir)
    form.crypt_target.remote.SetSelection(form.crypt_target.names.index("base") + 1)
    form.crypt_target.path.ChangeValue(str(target))
    form.inputs["password", ""].set_value("Disposable-native-consent-key!")
    for key in ("no_data_encryption", "pass_bad_blocks"):
        form.inputs[key, ""].set_value("true")
    form.advanced.SetValue(True)
    form.variants()
    assert any(
        isinstance(control, wx.StaticText)
        and control.IsShownOnScreen()
        and all(
            key in control.GetLabel()
            for key in ("no_data_encryption", "pass_bad_blocks")
        )
        for control in form.crypt_target.GetChildren()
    )
    assert fixture_io(app, original.read_bytes) == before
    click(form.next)
    pump(app, lambda: bool(closed), timeout=60)
    assert closed == [wx.ID_OK]
    fields = read_on_worker(
        app, setup, lambda: service.definitions(service.verified_active())
    )["native-vault"]
    assert fields["no_data_encryption"] == fields["pass_bad_blocks"] == "true"
    assert (
        read_on_worker(app, setup, service.repository.active).observation.protection
        == mode
    )
    view = form.GetParent()
    view.render(read_on_worker(app, setup, remotes.list))
    row = next(i for i, remote in enumerate(view.rows) if remote.name == "native-vault")
    assert view.table.GetItemText(row, 3) == form._("Crypt (see settings)")


@pytest.mark.native
@pytest.mark.parametrize(("value", "checked"), [("t", True), ("T", True), ("F", False)])
def test_imported_crypt_boolean_checkbox_keeps_unchanged_values(app, value, checked):
    dialog = wx.Dialog(None)
    layout = wx.BoxSizer(wx.VERTICAL)
    try:
        control = OptionInput(
            dialog,
            layout,
            Option("no_data_encryption", "", kind="bool"),
            lambda text: text,
            value,
            editing=True,
            present=True,
        )
        dialog.SetSizerAndFit(layout)
        assert isinstance(control.control, wx.CheckBox)
        assert control.control.GetValue() == checked
        assert control.change() == ("keep", None)
        control.control.SetValue(not checked)
        assert control.change() == ("set", "false" if checked else "true")
    finally:
        dialog.Destroy()
        app.Yield()
