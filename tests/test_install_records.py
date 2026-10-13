import threading

from rclone_manager.infrastructure import install_records


def test_records_are_only_hints_with_bounded_known_fields(monkeypatch):
    class Key:
        def __init__(self, entry=None):
            self.entry = entry

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def open_key(root, name, *args):
        return Key(name if isinstance(root, Key) else None)

    def query(key, field):
        if field == "DisplayName":
            return ("rclone" if key.entry == "rclone-entry" else "Other program", 1)
        return (r"C:\Tools", 1)

    monkeypatch.setattr(install_records.winreg, "OpenKey", open_key)
    monkeypatch.setattr(install_records.winreg, "QueryInfoKey", lambda key: (2, 0, 0))
    monkeypatch.setattr(
        install_records.winreg,
        "EnumKey",
        lambda key, index: ("other", "rclone-entry")[index],
    )
    monkeypatch.setattr(install_records.winreg, "QueryValueEx", query)
    assert install_records.rclone_locations(threading.Event()) == (r"C:\Tools",)
    cancel = threading.Event()
    cancel.set()
    assert install_records.rclone_locations(cancel) == ()


def test_unavailable_optional_records_do_not_fail_discovery(monkeypatch):
    def missing(*args):
        raise FileNotFoundError()

    monkeypatch.setattr(install_records.winreg, "OpenKey", missing)
    assert install_records.rclone_locations(threading.Event()) == ()
