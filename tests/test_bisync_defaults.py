"""Dynamic Bisync defaults without presets or parsing unrelated flag values."""

from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from btclone.domain.bisync import BisyncOptions
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.bisync_defaults import (
    LIMIT,
    parse_bisync_defaults,
    read_bisync_defaults,
)


def help_text(winner="none", loser="num", check="true"):
    return (
        f'      --conflict-resolve string  Choice (default: {winner}) (default "{winner}")\n'
        f"      --conflict-loser ConflictLoserAction  Choice (default: {loser})\n"
        f'      --check-sync string  Choice (default: {check}) (default "{check}")\n'
        "      --max-delete int  Unrelated global default (default -1)\n"
    ).encode()


@pytest.mark.parametrize(
    "values", [("none", "num", "true"), ("older", "delete", "only")]
)
def test_defaults_follow_selected_executable_instead_of_presets(values):
    assert parse_bisync_defaults(help_text(*values)) == BisyncOptions(
        conflict_resolve=values[0], conflict_loser=values[1], check_sync=values[2]
    )


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\xff",
        b"x" * (LIMIT + 1),
        help_text() + help_text(),
        help_text("unknown"),
        help_text(loser=""),
        help_text(check="yes"),
        help_text().replace(b"--check-sync", b"--unrelated"),
        help_text().replace(b'(default: true) (default "true")', b"no default"),
    ],
    ids=[
        "empty",
        "encoding",
        "oversize",
        "duplicate",
        "winner",
        "loser",
        "check",
        "missing",
        "no-default",
    ],
)
def test_missing_ambiguous_or_unsupported_help_never_guesses(raw):
    with pytest.raises(OperationError, match=Issue.TRANSFER_DEFAULTS):
        parse_bisync_defaults(raw)


def test_probe_is_held_bounded_and_needs_no_config_or_secret(monkeypatch):
    import threading

    held = []
    executable = Path("C:/rclone/rclone.exe")
    context = SimpleNamespace()
    cancel = threading.Event()

    @contextmanager
    def verified(actual, event):
        assert actual is context and event is cancel
        held.append(True)
        yield executable
        held.clear()

    def probe(path, arguments, event, **kwargs):
        assert held and path == executable and event is cancel
        assert arguments == ("bisync", "--help")
        assert kwargs == {"output_limit": LIMIT, "failure": Issue.TRANSFER_DEFAULTS}
        return help_text()

    monkeypatch.setattr(
        "btclone.infrastructure.bisync_defaults.verified_executable", verified
    )
    monkeypatch.setattr("btclone.infrastructure.bisync_defaults.run_probe", probe)
    assert read_bisync_defaults(context, cancel) == parse_bisync_defaults(help_text())
    assert not held
