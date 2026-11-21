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


def test_package_transfer_table_waits_for_label_and_sibling(
    transfer_package, monkeypatch
):
    module = transfer_package
    label_ready = table_ready = False
    monkeypatch.setattr(module, "children", lambda frame: [10] if label_ready else [])
    monkeypatch.setattr(module.win32gui, "GetWindowText", lambda handle: "Profiles")
    monkeypatch.setattr(
        module.win32gui, "GetWindow", lambda *args: 20 if table_ready else 0
    )

    def class_name(handle):
        assert table_ready and handle == 20
        return "SysListView32"

    def wait(predicate):
        nonlocal label_ready, table_ready
        assert predicate() is None
        label_ready = True
        assert predicate() is None
        table_ready = True
        return predicate()

    monkeypatch.setattr(module.win32gui, "GetClassName", class_name)
    monkeypatch.setattr(module, "wait_for", wait)
    assert module.transfer_table(1, "Profiles") == 20


@pytest.mark.parametrize("operation", ["GetWindow", "GetClassName"])
def test_package_transfer_table_reobserves_expired_handles(
    transfer_package, monkeypatch, operation
):
    module = transfer_package
    monkeypatch.setattr(module, "children", lambda frame: [10])
    monkeypatch.setattr(module.win32gui, "GetWindowText", lambda handle: "Profiles")
    monkeypatch.setattr(module.win32gui, "GetWindow", lambda *args: 20)
    monkeypatch.setattr(module.win32gui, "GetClassName", lambda handle: "SysListView32")
    original = getattr(module.win32gui, operation)
    expired = True

    def inspect(*args):
        nonlocal expired
        if expired:
            expired = False
            raise module.pywintypes.error(1400, operation, "expired fixture handle")
        return original(*args)

    def wait(predicate):
        assert predicate() is None
        return predicate()

    monkeypatch.setattr(module.win32gui, operation, inspect)
    monkeypatch.setattr(module, "wait_for", wait)
    assert module.transfer_table(1, "Profiles") == 20


def test_package_transfer_table_refuses_wrong_label_association(
    transfer_package, monkeypatch
):
    module = transfer_package
    monkeypatch.setattr(module, "children", lambda frame: [10])
    monkeypatch.setattr(module.win32gui, "GetWindowText", lambda handle: "Profiles")
    monkeypatch.setattr(module.win32gui, "GetWindow", lambda *args: 20)
    monkeypatch.setattr(module.win32gui, "GetClassName", lambda handle: "Button")
    monkeypatch.setattr(module, "wait_for", lambda predicate: predicate())
    with pytest.raises(ValueError, match="label association is invalid"):
        module.transfer_table(1, "Profiles")


def test_package_transfer_table_preserves_other_native_errors(
    transfer_package, monkeypatch
):
    module = transfer_package
    monkeypatch.setattr(module, "children", lambda frame: [10])
    monkeypatch.setattr(module.win32gui, "GetWindowText", lambda handle: "Profiles")

    def denied(*args):
        raise module.pywintypes.error(5, "GetWindow", "denied fixture access")

    monkeypatch.setattr(module.win32gui, "GetWindow", denied)
    monkeypatch.setattr(module, "wait_for", lambda predicate: predicate())
    with pytest.raises(module.pywintypes.error) as failure:
        module.transfer_table(1, "Profiles")
    assert failure.value.winerror == 5


def test_package_transfer_table_keeps_construction_deadline(
    transfer_package, monkeypatch
):
    module = transfer_package
    monkeypatch.setattr(module, "children", lambda frame: [])

    def timeout(predicate):
        assert predicate() is None
        raise ValueError("Construction timeout")

    monkeypatch.setattr(module, "wait_for", timeout)
    with pytest.raises(ValueError, match="Construction timeout"):
        module.transfer_table(1, "Profiles")


def test_package_waits_for_observed_profile_selection(transfer_package, monkeypatch):
    module = transfer_package
    selected_and_focused = module.commctrl.LVNI_SELECTED | module.commctrl.LVNI_FOCUSED
    count = presses = 0
    tab_requested = visible = False
    monkeypatch.setattr(module.win32gui, "GetParent", {20: 30, 30: 40}.__getitem__)
    monkeypatch.setattr(
        module.win32gui, "GetClassName", {40: "_wx_SysTabCtl32"}.__getitem__
    )
    monkeypatch.setattr(module.win32gui, "IsWindowVisible", lambda handle: visible)

    def focus_tab(handle, message, wparam, lparam, flags, timeout):
        nonlocal tab_requested
        assert (handle, message, wparam, lparam) == (
            40,
            module.commctrl.TCM_SETCURFOCUS,
            module.TRANSFER_PROFILES_TAB,
            0,
        )
        assert flags == module.win32con.SMTO_ABORTIFHUNG and timeout > 0
        tab_requested = True

    def send(handle, message, wparam, lparam):
        nonlocal presses
        assert handle == 20
        if message == module.commctrl.LVM_GETITEMCOUNT:
            return count
        if message == module.commctrl.LVM_GETNEXTITEM:
            assert wparam == -1
            assert lparam == selected_and_focused
            return 0 if presses == 2 else -1
        assert (message, wparam, lparam) == (
            module.win32con.WM_KEYDOWN,
            module.win32con.VK_HOME,
            0,
        )
        presses += 1

    def wait(predicate):
        nonlocal count, visible
        assert tab_requested
        assert not predicate() and presses == 0
        if not visible:
            visible = True
            assert predicate()
            return
        count = 1
        assert not predicate() and presses == 1
        assert not predicate() and presses == 2
        assert predicate() and presses == 2

    monkeypatch.setattr(module.win32gui, "SendMessageTimeout", focus_tab)
    monkeypatch.setattr(module.win32gui, "SendMessage", send)
    monkeypatch.setattr(module, "wait_for", wait)
    module.select_transfer_profile(20)
