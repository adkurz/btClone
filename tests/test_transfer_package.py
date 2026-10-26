"""Packaged review consent waits for observed readiness and fails closed."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def transfer_package(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    module = importlib.import_module("verify_transfer_package")
    monkeypatch.setattr(module, "children", lambda dialog: [10, 20])
    return module


@pytest.mark.parametrize(
    "caption", ["&Start this transfer", "Diese Übertragung &starten"]
)
def test_package_review_click_waits_for_enabled_start(
    transfer_package, monkeypatch, caption
):
    module = transfer_package
    enabled = False
    clicks = []
    monkeypatch.setattr(
        module.win32gui, "GetWindowText", lambda handle: caption if handle == 20 else ""
    )
    monkeypatch.setattr(
        module.win32gui, "IsWindowEnabled", lambda handle: handle == 20 and enabled
    )

    def wait(predicate):
        nonlocal enabled
        assert not predicate()
        assert not clicks
        enabled = True
        control = predicate()
        assert control == 20
        return control

    def post(handle, message, wparam, lparam):
        assert enabled
        clicks.append((handle, message, wparam, lparam))

    monkeypatch.setattr(module, "wait_for", wait)
    monkeypatch.setattr(module.win32gui, "PostMessage", post)
    module.start_review(1, caption)
    assert clicks == [(20, module.win32con.BM_CLICK, 0, 0)]


@pytest.mark.parametrize("missing", [False, True])
def test_package_review_never_clicks_when_start_is_unavailable(
    transfer_package, monkeypatch, missing
):
    module = transfer_package
    clicks = []
    if missing:
        monkeypatch.setattr(module, "children", lambda dialog: [])
    monkeypatch.setattr(module.win32gui, "GetWindowText", lambda handle: "Start")
    monkeypatch.setattr(module.win32gui, "IsWindowEnabled", lambda handle: False)
    monkeypatch.setattr(
        module.win32gui, "PostMessage", lambda *args: clicks.append(args)
    )

    def timeout(predicate):
        assert not predicate()
        raise ValueError("Readiness timeout")

    monkeypatch.setattr(module, "wait_for", timeout)
    with pytest.raises(ValueError, match="Readiness timeout"):
        module.start_review(1, "Start")
    assert not clicks


def test_package_review_waits_for_summary_control_construction(
    transfer_package, monkeypatch
):
    module = transfer_package
    constructed = False
    monkeypatch.setattr(
        module, "children", lambda dialog: [10, 20] if constructed else []
    )
    monkeypatch.setattr(
        module.win32gui,
        "GetClassName",
        lambda handle: "Edit" if handle == 20 else "Button",
    )

    def wait(predicate):
        nonlocal constructed
        assert predicate() is None
        constructed = True
        return predicate()

    monkeypatch.setattr(module, "wait_for", wait)
    assert module.review_text_control(1) == 20


def test_package_review_missing_summary_times_out(transfer_package, monkeypatch):
    module = transfer_package
    monkeypatch.setattr(module, "children", lambda dialog: [])

    def timeout(predicate):
        assert predicate() is None
        raise ValueError("Construction timeout")

    monkeypatch.setattr(module, "wait_for", timeout)
    with pytest.raises(ValueError, match="Construction timeout"):
        module.review_text_control(1)
