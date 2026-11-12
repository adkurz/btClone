"""Omit completed rounds without swallowing unanswered or rejected fields."""

import threading
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from btclone.application.remote_continuation import step
from btclone.application.remote_setup_state import Setup
from btclone.domain.remotes import Option, Provider, Question


def draft(options, parameters=None):
    return Setup(
        SimpleNamespace(),
        Provider("fixture", "Fixture", tuple(options)),
        "fixture-name",
        {},
        dict(parameters or {}),
        (),
        (),
        SimpleNamespace(),
        ask_all=True,
    )


@pytest.mark.parametrize("answer", ["", "false", "true"])
def test_supplied_advanced_answers_skip_the_prompt_without_mutating_parameters(answer):
    setup = draft([Option("flag", "", advanced=True)], {"flag": answer})
    assert setup.parameters_for_step(None) == {
        "flag": answer,
        "config_fs_advanced": "false",
    }
    assert setup.parameters == {"flag": answer}
    setup.ask_all = False
    assert setup.parameters_for_step(None) == {"flag": answer}


@pytest.mark.parametrize(
    "field, variant, open_",
    [
        (Option("flag", "", advanced=True), "one", True),
        (Option("flag", "", default="false", advanced=True), "one", True),
        (Option("flag", "", advanced=True, password=True), "one", True),
        (Option("flag", "", advanced=True, required=True), "one", True),
        (Option("flag", "", advanced=True, hidden=True), "one", False),
        (Option("flag", "", advanced=True, provider="two"), "one", False),
        (Option("flag", "", advanced=True, provider="!one"), "one", False),
        (Option("flag", "", advanced=True, provider="one,two"), "one", True),
        (Option("flag", "", advanced=True, provider="two"), "", True),
        (Option("basic", "", required=True), "one", False),
    ],
)
def test_only_unanswered_configurator_fields_keep_the_advanced_question(
    field, variant, open_
):
    setup = draft([field], {"provider": variant})
    assert ("config_fs_advanced" not in setup.parameters_for_step(None)) == open_


def test_provider_answer_selects_the_applicable_variant_before_the_next_question():
    selector = Option("provider", "", default="one")
    setup = draft([selector, Option("flag", "", advanced=True, provider="two")])
    setup.question = Question(selector)
    assert setup.parameters_for_step(None)["config_fs_advanced"] == "false"
    assert "config_fs_advanced" not in setup.parameters_for_step("two")
    setup.accept_answer("two")
    setup.question = None
    assert "config_fs_advanced" not in setup.parameters_for_step(None)


@pytest.mark.parametrize("retry", [False, True])
def test_last_answer_skips_a_repeat_but_rejected_answers_remain_open(retry):
    field = Option("private_value", "", advanced=True, private_input=True)
    setup = draft([field])
    setup.question = Question(field)
    setup.state = "backend-question"
    requests = []

    @contextmanager
    def running():
        def call(route, values):
            requests.append(values)
            return {
                "State": "backend-question",
                "Error": "Rejected" if retry else "",
                "Option": {"Name": "private_value", "Advanced": True},
            }

        yield SimpleNamespace(call=call)

    service = SimpleNamespace(
        setup=setup,
        auth_cancel=threading.Event(),
        candidate=lambda setup: None,
        controller=lambda binding: SimpleNamespace(running=running),
    )
    result = step(service, "config/update", "private-answer")
    assert requests[0]["parameters"] == {"config_fs_advanced": "false"}
    assert result.question.retry == retry
    assert ("private_value" in setup.answered_options) != retry
    assert ("config_fs_advanced" in setup.parameters_for_step(None)) != retry
    assert "private-answer" not in repr(setup)
    assert setup.parameters == {}
