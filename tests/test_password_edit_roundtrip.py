"""Native changed-only passwords publish through real rclone in both modes."""

from pathlib import Path

import pytest
import wx
from test_crypt_remotes_integration import ready

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_form import RemoteForm


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.integration
@pytest.mark.native
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_password_edits_save_exact_values_and_cancel_preserves_config(
    app, configs, monkeypatch, mode, source
):
    service, remotes, _root = ready(configs, mode, source, monkeypatch)
    result = remotes.begin(
        "password-fixture",
        "webdav",
        {
            "url": "https://example.invalid/dav",
            "pass": "Original-密码-🔑",
        },
    )
    remote = next(r for r in result.remotes if r.name == "password-fixture")
    path = Path(service.repository.active().path)
    parent = wx.Frame(None)
    try:
        # Keep both changed-password shapes independently of the UI language.
        for mask_like in (False, True):
            model = remotes.editor(remote)
            original = model.passwords["pass"]
            form = RemoteForm(parent, model, Translation(Language.ENGLISH).gettext)
            try:
                form.collect()
                assert not form.parameters and not form.removed
                replacement = "*********" if mask_like else "Z" + original[1:]
                form.inputs["pass", ""].control.ChangeValue(replacement)
                form.collect()
                assert form.parameters == {"pass": replacement}
                before = path.read_bytes()
                remotes.begin(
                    remote.name,
                    remote.backend,
                    form.parameters,
                    remote,
                    defer_save=True,
                )
                assert path.read_bytes() == before
                remotes.abort()
                assert path.read_bytes() == before
                remotes.begin(
                    remote.name,
                    remote.backend,
                    form.parameters,
                    remote,
                    defer_save=True,
                )
                result = remotes.save_setup()
                remote = next(r for r in result.remotes if r.name == remote.name)
                assert remotes.editor(remote).passwords["pass"] == replacement
                assert service.repository.active().observation.protection == mode
                assert service.repository.active().path == str(path)
            finally:
                form.dispose()
                app.Yield()
        form = RemoteForm(parent, remotes.editor(remote), lambda text: text)
        try:
            form.inputs["pass", ""].control.ChangeValue("")
            form.collect()
            assert not form.parameters and form.removed == ("pass",)
            remotes.begin(
                remote.name, remote.backend, form.parameters, remote, form.removed
            )
            assert (
                "pass"
                not in service.definitions(service.verified_active())[remote.name]
            )
        finally:
            form.dispose()
            app.Yield()
    finally:
        parent.Destroy()
        app.Yield()
