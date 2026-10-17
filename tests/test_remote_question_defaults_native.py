"""Native form defaults are real rclone answer overrides, independent of backend."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
import wx
from phase5_servers import oauth_endpoint
from test_native import app as app
from test_native import pump
from test_remote_setup_native import click
from test_remote_setup_native import native_setup as native_setup

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language, OperationError
from btclone.domain.remotes import Option, Provider, RemoteEditor
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_form import RemoteForm

pytestmark = pytest.mark.native


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_new_question_form_collects_applicable_defaults_and_defers_missing_inputs(
    app, language
):
    provider = Provider(
        "fixture",
        "Fixture",
        (
            Option("provider", "", default="one"),
            Option("choice", "", default="accepted", provider="one"),
            Option("choice", "", default="other", provider="two"),
            Option("flag", "", kind="bool", default="false", advanced=True),
            Option("optional", ""),
            Option("path", "", default="default-directory"),
            Option("required", "", required=True),
            Option("required_default", "", default="native-default", required=True),
            Option("pass", "", password=True),
            Option("token", "", default="private-default", sensitive=True),
            Option("hidden", "", default="hidden-default", hidden=True),
            Option("count", "", kind="uint8", default="1", advanced=True),
        ),
    )
    parent = wx.Frame(None)
    form = RemoteForm(
        parent, RemoteEditor(None, provider, {}), Translation(language).gettext
    )
    try:
        form.ask_all.SetValue(True)
        form.collect()
        assert form.parameters == {
            "provider": "one",
            "choice": "accepted",
            "flag": "false",
            "optional": "",
            "path": "default-directory",
            "required_default": "native-default",
            "count": "1",
        }
        # Choosing Use default must use the metadata value, not an empty bool.
        form.inputs["flag", ""].control.SetSelection(0)
        form.collect()
        assert form.parameters["flag"] == "false"
        form.inputs["flag", ""].set_value("true")
        form.collect()
        assert form.parameters["flag"] == "true"
        form.inputs["path", ""].set_value("")
        form.inputs["required_default", ""].set_value("")
        form.collect()
        assert form.parameters["path"] == ""
        assert "required_default" not in form.parameters
        form.inputs["provider", ""].set_value("two")
        form.inputs["pass", ""].set_value("disposable-password")
        form.collect()
        assert form.parameters["choice"] == "other"
        assert form.parameters["pass"] == "disposable-password"
        form.inputs["count", ""].set_value("256")
        with pytest.raises(OperationError):
            form.collect()
        form.inputs["count", ""].set_value("1")
        form.inputs["flag", ""].set_value("false")
        form.inputs["required_default", ""].set_value("native-default")
        form.ask_all.SetValue(False)
        with pytest.raises(OperationError):
            form.collect()
        form.inputs["required", ""].set_value("filled")
        form.collect()
        assert "flag" not in form.parameters and "optional" not in form.parameters
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("changed", [False, True])
@pytest.mark.integration
def test_real_crypt_advanced_yes_opens_fields_and_preserves_continuation_edits(
    app, native_setup, monkeypatch, mode, source, changed
):
    language = Language.GERMAN if changed else Language.ENGLISH
    service, remotes, form, setup, closed = native_setup(
        mode, source, language, backend="crypt"
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    previous = service.definitions(service.verified_active())
    monkeypatch.setattr("btclone.ui.remote_setup.confirmation", lambda *args: True)
    form.name.ChangeValue("question-vault")
    form.crypt_target.remote.SetSelection(form.crypt_target.names.index("base") + 1)
    form.inputs["password", ""].set_value("Disposable-question-key!")
    form.advanced.SetValue(True)
    form.variants()
    form.ask_all.SetValue(True)
    if changed:
        form.inputs["filename_encryption", ""].set_value("off")
        form.inputs["directory_name_encryption", ""].set_value("false")
    expected = {
        name: input_.value() or input_.option.default
        for (name, _), input_ in form.inputs.items()
        if not input_.option.secret and input_.option.applies_to(form.variant())
    }
    click(form.next)
    click(form.next)
    pump(app, lambda: not setup.busy, timeout=45)
    seen = []
    advanced_rounds = 0
    advanced_seen = []
    for _ in range(64):
        if setup.ready:
            break
        assert setup.question is not None
        option = setup.question.option
        seen.append(option.name)
        assert option.name != "password"
        if option.name == "config_fs_advanced":
            if advanced_rounds:
                assert advanced_seen, "Yes skipped every advanced field"
            answer = "true" if advanced_rounds < 2 else "false"
            advanced_rounds += 1
        elif option.advanced:
            assert advanced_rounds in {1, 2}
            advanced_seen.append(option.name)
            # Rclone must offer the current candidate value, including an edit
            # from the previous round, rather than resetting to form defaults.
            if option.name in expected:
                assert option.default == expected[option.name]
                assert setup.input.value() == expected[option.name]
            answer = option.default
            if option.name == "no_data_encryption" and advanced_rounds == 1:
                answer = "true" if answer == "false" else "false"
                expected[option.name] = answer
        else:
            assert option.name not in expected
            assert option.name == "password2" and option.password
            answer = "Disposable-question-salt!"
        setup.input.set_value(answer)
        click(form.next)
        pump(app, lambda: not setup.busy, timeout=45)
    assert setup.ready and advanced_rounds == 3
    assert advanced_seen.count("no_data_encryption") == 2
    assert seen.count("password2") == 1
    assert not closed and original.read_bytes() == before
    assert "Disposable-question" not in form.review.GetValue()
    candidate = service.definitions(remotes.candidate(remotes.setup))["question-vault"]
    assert all(candidate.get(k) == v for k, v in expected.items())
    click(form.next)
    pump(app, lambda: not setup.busy, timeout=45)
    assert closed == [wx.ID_OK]
    active = service.verified_active()
    assert active.path == str(original) and active.observation.protection == mode
    stored = service.definitions(active)
    assert {k: v for k, v in stored.items() if k != "question-vault"} == previous
    assert all(stored["question-vault"].get(k) == v for k, v in expected.items())
    assert not service.repository.pending() and remotes.setup is None


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("back", [False, True])
def test_advanced_question_cancel_and_back_discard_only_the_candidate(
    app, native_setup, monkeypatch, mode, back
):
    service, remotes, form, setup, closed = native_setup(
        mode,
        ConfigSourceMode.EXPLICIT_PATH,
        Language.GERMAN if back else Language.ENGLISH,
        backend="crypt",
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    monkeypatch.setattr("btclone.ui.remote_setup.confirmation", lambda *args: True)
    form.name.ChangeValue("discard-vault")
    form.crypt_target.remote.SetSelection(form.crypt_target.names.index("base") + 1)
    form.inputs["password", ""].set_value("Disposable-cancel-key!")
    form.inputs["password2", ""].set_value("Disposable-cancel-salt!")
    form.ask_all.SetValue(True)
    click(form.next)
    click(form.next)
    pump(app, lambda: not setup.busy, timeout=45)
    assert setup.question.option.name == "config_fs_advanced"
    setup.input.set_value("true")
    click(form.next)
    pump(app, lambda: not setup.busy, timeout=45)
    assert setup.question.option.advanced
    if back:
        for _ in range(32):
            if setup.ready:
                break
            option = setup.question.option
            setup.input.set_value(
                "true" if option.name == "no_data_encryption" else option.default
            )
            click(form.next)
            pump(app, lambda: not setup.busy, timeout=45)
        assert setup.ready
        click(form.back)
        pump(app, lambda: not setup.busy, timeout=45)
        assert form.step == 1 and not service.repository.pending()
        assert remotes.setup is None and not closed
        # Recollection starts a new draft with the original form values.
        assert form.inputs["no_data_encryption", ""].value() == "false"
        click(form.next)
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.question.option.name == "config_fs_advanced"
        setup.input.set_value("false")
        click(form.next)
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.ready
    click(form.FindWindowById(wx.ID_CANCEL))
    pump(app, lambda: not setup.busy, timeout=45)
    assert closed == [wx.ID_CANCEL]
    assert original.read_bytes() == before
    assert not service.repository.pending() and remotes.setup is None


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_form_answers_preserve_new_oauth_questions_and_explicit_save(
    app, native_setup, monkeypatch, mode
):
    service, remotes, form, setup, closed = native_setup(
        mode, ConfigSourceMode.EXPLICIT_PATH
    )
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    launches = []
    monkeypatch.setattr(
        wx, "LaunchDefaultBrowser", lambda url: launches.append(url) or True
    )
    form.ask_all.SetValue(True)
    form.name.ChangeValue("question-oauth")
    setup.browser.SetValue(False)
    with oauth_endpoint() as (endpoint, exchanges):
        for name, value in {
            "client_id": "fixture-client-id",
            "client_secret": "fixture-client-secret",
            "auth_url": endpoint + "/authorize",
            "token_url": endpoint + "/token",
        }.items():
            form.inputs[name, ""].set_value(value)
        click(form.next)
        click(form.next)
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.question.option.name == "config_fs_advanced"
        setup.answer("false")
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.question.option.name == "config_is_local"
        assert not closed and path.read_bytes() == before
        setup.answer("true")
        pump(app, lambda: bool(launches), timeout=45)

        def browser():
            with httpx.Client(
                follow_redirects=True, trust_env=False, timeout=5
            ) as peer:
                return peer.get(launches[0]).status_code

        with ThreadPoolExecutor(max_workers=1) as workers:
            assert workers.submit(browser).result(timeout=10) == 200
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.ready and not closed and path.read_bytes() == before
        assert len(exchanges) == 1
        click(form.next)
        pump(app, lambda: not setup.busy, timeout=45)
        assert closed == [wx.ID_OK] and remotes.setup is None
