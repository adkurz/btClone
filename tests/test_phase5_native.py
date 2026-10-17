"""Native crypt selector and OAuth progress with real services; injected decisions."""

import queue
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
import wx
from phase5_servers import oauth_endpoint
from test_native import app as app
from test_native import pump
from test_phase5_oauth import begin
from test_phase5_remotes import ready

from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language
from btclone.domain.remotes import RemoteEditor
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.oauth_dialog import OAuthDialog
from btclone.ui.option_input import OptionInput
from btclone.ui.remote_form import RemoteForm


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_native_crypt_and_dependency_review(app, configs, monkeypatch, language):
    service, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    remotes.begin("base", "local", {})
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    preferences.select(service.executable.path)
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame,
        preferences,
        activity_logger(root / "state"),
        service.cancel,
        (),
        configurations=service,
    )
    errors = []
    owner.error = errors.append
    owner.remotes.service = remotes
    workflow = owner.remotes.workflows
    workflow.service = remotes
    workflow.advanced.service = remotes
    monkeypatch.setattr(
        owner.configuration,
        "shared_confirmation",
        lambda caption: pytest.fail("Remote action repeated configuration consent"),
    )
    monkeypatch.setattr("btclone.ui.remote_setup.confirmation", lambda *args: True)
    frame.Show()
    try:
        owner.configuration.render(service.reload())
        pump(app, lambda: not owner.busy, timeout=45)
        catalog = remotes.catalog()
        provider = next(p for p in catalog.providers if p.name == "crypt")

        show_modal = RemoteForm.ShowModal

        def form_choice(form):
            assert form.crypt_target and isinstance(form.crypt_target.remote, wx.Choice)
            children = list(form.crypt_target.GetChildren())
            assert isinstance(
                children[children.index(form.crypt_target.remote) - 1], wx.StaticText
            )
            assert isinstance(
                children[children.index(form.crypt_target.path) - 1], wx.StaticText
            )
            form.name.SetValue("native-vault")
            form.crypt_target.remote.SetSelection(
                form.crypt_target.names.index("base") + 1
            )
            form.crypt_target.path.SetValue(str(root / "empty-content"))
            form.inputs["password", ""].control.SetValue("Disposable-native-crypt-key!")
            form.validate(wx.CommandEvent())
            form.validate(wx.CommandEvent())
            assert form.step == 3 and "Disposable-native" not in form.review.GetValue()
            from native_setup_helpers import save_when_ready

            return save_when_ready(form, show_modal)

        monkeypatch.setattr(RemoteForm, "ShowModal", form_choice)
        workflow.form(
            RemoteEditor(
                None,
                provider,
                {},
                scope=(catalog.config_id, catalog.revision),
                targets=catalog.remotes,
            )
        )
        pump(app, lambda: not owner.busy, timeout=45)
        assert not errors and any(r.name == "native-vault" for r in frame.remotes.rows)
        assert service.definitions(service.verified_active())["native-vault"][
            "remote"
        ].startswith("base:")
        assert (
            owner.frame.actions["remote_dependencies"]
            and owner.frame.actions["remote_authorize"]
        )
        monkeypatch.setattr(wx.TextEntryDialog, "ShowModal", lambda dialog: wx.ID_OK)
        monkeypatch.setattr(wx.TextEntryDialog, "GetValue", lambda dialog: "vault-copy")
        accepted = False
        duplication = []

        def confirm_duplicate(parent, caption, message):
            duplication.append(caption)
            return accepted

        monkeypatch.setattr(
            "btclone.ui.remote_workflows.confirmation", confirm_duplicate
        )
        table = frame.remotes.table
        table.Select(table.GetFirstSelected(), False)
        table.Select(
            next(
                i for i, r in enumerate(frame.remotes.rows) if r.name == "native-vault"
            )
        )
        path = Path(service.repository.active().path)
        before_bytes = path.read_bytes()
        workflow.basic("duplicate")
        assert not owner.busy and path.read_bytes() == before_bytes
        accepted = True
        workflow.basic("duplicate")
        pump(app, lambda: not owner.busy, timeout=45)
        assert duplication == [owner._("Duplicate crypt remote")] * 2
        definitions = service.definitions(service.verified_active())
        assert definitions["vault-copy"] == definitions["native-vault"]
        assert not errors
        base = next(r for r in frame.remotes.rows if r.name == "base")
        reviewed = []
        monkeypatch.setattr(
            "btclone.ui.remote_advanced.confirmation",
            lambda *args: reviewed.append(args[-1]) or False,
        )
        workflow.advanced.review_change("rename", base, "renamed")
        pump(app, lambda: not owner.busy, timeout=45)
        assert "native-vault" in reviewed[0] and "base" in service.definitions(
            service.verified_active()
        )
        before = service.repository.active()
        workflow.advanced.review_change("delete", base, "")
        pump(app, lambda: not owner.busy, timeout=45)
        assert errors == [Issue.REMOTE_DEPENDENCY]
        assert service.repository.active() == before
        assert "base" in service.definitions(service.verified_active())
        errors.clear()
        monkeypatch.setattr(
            "btclone.ui.remote_advanced.confirmation",
            lambda *args: reviewed.append(args[-1]) or True,
        )
        workflow.advanced.review_change("rename", base, "renamed")
        pump(app, lambda: not owner.busy, timeout=45)
        assert not errors and len(reviewed) == 2
        definitions = service.definitions(service.verified_active())
        assert "base" not in definitions and "renamed" in definitions
        assert all(
            definitions[name]["remote"].startswith("renamed:")
            for name in ("native-vault", "vault-copy")
        )
    finally:
        if owner.busy:
            service.cancel.set()
            pump(app, lambda: not owner.busy, timeout=45)
        frame.Close()
        app.Yield()
        for handler in owner.logger.handlers:
            handler.close()


@pytest.mark.native
def test_reauthorization_skips_refresh_confirmation_for_browser_choice(
    app, configs, monkeypatch
):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    with remotes.controller(service.verified_active()).running() as rc:
        rc.call(
            "config/create",
            {
                "name": "account",
                "type": "dropbox",
                "parameters": {
                    "token": '{"access_token":"fixture-only"}',
                    "config_refresh_token": "false",
                },
                "opt": {"nonInteractive": True},
            },
        )
    service.reload()
    from btclone.application.remote_oauth import reauthorize

    remote = next(r for r in remotes.list() if r.name == "account")
    result = reauthorize(remotes, remote)
    assert result.question.option.name == "config_is_local"
    dialog = wx.Dialog(None)
    layout = wx.BoxSizer(wx.VERTICAL)
    try:
        control = OptionInput(
            dialog,
            layout,
            result.question.option,
            Translation(Language.GERMAN).gettext,
            result.question.option.default,
        )
        dialog.SetSizerAndFit(layout)
        assert isinstance(control.control, wx.Choice)
        assert control.value() == "true"
        control.control.SetSelection(control.choices.index("false"))
        assert (
            remotes.answer(result.question, control.value()).question.option.name
            == "config_token"
        )
        remotes.abort()
        control.clear()
    finally:
        dialog.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("cancelled", [False, True])
def test_native_oauth_progress_owned_cancel(
    app, configs, monkeypatch, language, cancelled
):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    frame = wx.Frame(None)
    frame.Show()
    translation = Translation(language)
    launches = queue.Queue()
    monkeypatch.setattr(
        wx, "LaunchDefaultBrowser", lambda url: launches.put(url) or True
    )
    dialog = None
    try:
        with oauth_endpoint() as (endpoint, exchanges):
            question = begin(remotes, endpoint)
            dialog = OAuthDialog(frame, remotes, translation.gettext)
            dialog.Show()
            with ThreadPoolExecutor(max_workers=2) as workers:
                future = workers.submit(remotes.answer, question, "true")
                pump(app, lambda: not launches.empty() or future.done(), timeout=25)
                assert not launches.empty()
                url = launches.get_nowait()
                assert (
                    isinstance(dialog.status, wx.TextCtrl)
                    and dialog.status.GetWindowStyle() & wx.TE_READONLY
                )
                assert dialog.open.IsEnabled()
                if cancelled:
                    dialog.request_cancel(wx.CommandEvent())
                    assert (
                        not dialog.cancel.IsEnabled() and remotes.auth_cancel.is_set()
                    )
                else:

                    def browser():
                        with httpx.Client(
                            trust_env=False, follow_redirects=True, timeout=5
                        ) as peer:
                            assert peer.get(url).status_code == 200

                    workers.submit(browser).result(timeout=10)
                pump(app, future.done, timeout=25)
                if cancelled:
                    from btclone.domain.models import OperationError

                    with pytest.raises(OperationError):
                        future.result()
                    assert not exchanges
                else:
                    assert future.result().question is None and len(exchanges) == 1
                    pump(app, lambda: not dialog.cancel.IsEnabled())
                    assert not dialog.cancel.IsEnabled() and not dialog.open.IsEnabled()
                    dialog.request_cancel(wx.CommandEvent())
                    assert not remotes.auth_cancel.is_set()
    finally:
        if dialog is not None:
            dialog.dispose()
            app.Yield()
        frame.Destroy()
        app.Yield()
