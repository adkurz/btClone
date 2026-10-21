"""Translate editable shortcut names without changing their stored identity."""

from collections.abc import Callable

from btclone.domain.hotkeys import Hotkey


class HotkeyText:
    """Keep display and input names tied to the running interface language."""

    def __init__(self, _: Callable[[str], str]) -> None:
        self.names = {
            "CTRL": _("Ctrl"),
            "SHIFT": _("Shift"),
            "ALT": _("Alt"),
            "WIN": _("Win"),
            "BACKSPACE": _("Backspace"),
            "ENTER": _("Enter"),
            "PAUSE": _("Pause"),
            "CAPSLOCK": _("Caps Lock"),
            "ESCAPE": _("Escape"),
            "SPACE": _("Space"),
            "PAGEUP": _("Page Up"),
            "PAGEDOWN": _("Page Down"),
            "END": _("End"),
            "HOME": _("Home"),
            "LEFT": _("Left"),
            "UP": _("Up"),
            "RIGHT": _("Right"),
            "DOWN": _("Down"),
            "PRINTSCREEN": _("Print Screen"),
            "INSERT": _("Insert"),
            "DELETE": _("Delete"),
            "NUMLOCK": _("Num Lock"),
            "SCROLLLOCK": _("Scroll Lock"),
        }
        self.canonical_names = {
            label.upper(): name for name, label in self.names.items()
        }

    def format(self, hotkey: Hotkey) -> str:
        """Use translated names while preserving function, letter and VK tokens."""
        return "+".join(self.names.get(part, part) for part in str(hotkey).split("+"))

    def parse(self, value: str) -> Hotkey:
        """Accept displayed names as well as the existing portable input syntax."""
        if len(value) > 100:
            raise ValueError("Invalid hotkey")
        return Hotkey.parse(
            "+".join(
                self.canonical_names.get(part.strip().upper(), part.strip().upper())
                for part in value.split("+")
            )
        )
