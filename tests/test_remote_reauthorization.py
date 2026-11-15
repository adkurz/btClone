"""Reauthorization intent answers only the matching rclone protocol question."""

from types import SimpleNamespace

import pytest

from btclone.application.remote_oauth import reauthorize
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Option, Question, RemoteResult
from btclone.ui.remote_workflows import RemoteWorkflows


@pytest.mark.parametrize(
    ("name", "kind", "retry", "answered"),
    [
        ("config_refresh_token", "bool", False, True),
        ("config_refresh_token", "bool", True, False),
        ("config_refresh_token", "string", False, False),
        ("config_is_local", "bool", False, False),
        ("select_account", "bool", False, False),
    ],
)
def test_reauthorization_answers_only_initial_boolean_refresh(
    name, kind, retry, answered
):
    question = Question(Option(name, "", kind=kind), retry=retry)
    initial = RemoteResult(question=question)
    continued = RemoteResult(question=Question(Option("next_choice", "")))
    calls, answers = [], []
    remote = SimpleNamespace(name="account", backend="metadata-provider")
    service = SimpleNamespace(
        snapshot=lambda: (
            "binding",
            {remote.name: {"type": remote.backend}},
            (remote,),
        ),
        selected=lambda selected, binding: None,
        provider=lambda binding, backend: SimpleNamespace(
            options=(Option("token", ""),)
        ),
        begin=lambda *args, **kwargs: calls.append((args, kwargs)) or initial,
        answer=lambda question, value: answers.append((question, value)) or continued,
    )
    result = reauthorize(service, remote, {"client_id": "changed"}, ("old_option",))
    assert result is (continued if answered else initial)
    assert answers == ([(question, "true")] if answered else [])
    assert calls == [
        (
            (
                "account",
                "metadata-provider",
                {"client_id": "changed"},
                remote,
                ("old_option",),
            ),
            {},
        )
    ]


def test_unsupported_reauthorization_does_not_prepare_candidate():
    remote = SimpleNamespace(name="local", backend="local")
    service = SimpleNamespace(
        snapshot=lambda: (
            "binding",
            {remote.name: {"type": remote.backend}},
            (remote,),
        ),
        selected=lambda selected, binding: None,
        provider=lambda binding, backend: SimpleNamespace(options=()),
        begin=lambda *args, **kwargs: pytest.fail("Unsupported candidate created"),
    )
    with pytest.raises(OperationError) as error:
        reauthorize(service, remote)
    assert error.value.issue == Issue.REMOTE_UNSUPPORTED


@pytest.mark.parametrize(
    "result",
    [
        RemoteResult(question=Question(Option("provider_choice", ""))),
    ],
)
def test_incomplete_setup_cannot_replace_committed_rows(result):
    errors = []
    workflow = RemoteWorkflows(
        SimpleNamespace(
            owner=SimpleNamespace(error=errors.append),
            service=None,
            view=None,
            _=lambda text: text,
        )
    )
    workflow.completed(result)
    assert errors == [Issue.REMOTE_SETUP]
