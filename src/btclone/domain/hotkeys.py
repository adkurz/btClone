"""Validated, locale-independent shortcuts, following btText's key model."""

from dataclasses import dataclass

DEFAULT_TOGGLE_HOTKEY = "CTRL+SHIFT+ALT+C"
SPECIAL_KEYS = {
    "BACKSPACE": 0x08,
    "ENTER": 0x0D,
    "PAUSE": 0x13,
    "CAPSLOCK": 0x14,
    "ESCAPE": 0x1B,
    "SPACE": 0x20,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "END": 0x23,
    "HOME": 0x24,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    "PRINTSCREEN": 0x2C,
    "INSERT": 0x2D,
    "DELETE": 0x2E,
    "NUMLOCK": 0x90,
    "SCROLLLOCK": 0x91,
}
MODIFIER_KEYS = {0x10, 0x11, 0x12, 0x5B, 0x5C, *range(0xA0, 0xA6)}
MODIFIERS = {"CTRL": 2, "SHIFT": 4, "ALT": 1, "WIN": 8}
ALIASES = {"STRG": "CTRL", "CONTROL": "CTRL", "UMSCHALT": "SHIFT", "WINDOWS": "WIN"}


@dataclass(frozen=True)
class Hotkey:
    """Windows virtual key plus native modifier flags, without UI dependencies."""

    key: int
    modifiers: int

    def __post_init__(self) -> None:
        if (
            type(self.key) is not int
            or not 1 <= self.key <= 0xFE
            or self.key in MODIFIER_KEYS
            or self.key == 0x7B  # F12 is debugger-reserved.
            or type(self.modifiers) is not int
            or not 1 <= self.modifiers <= 15
        ):
            raise ValueError("Invalid hotkey")

    @classmethod
    def parse(cls, value: object) -> Hotkey:
        """Accept btText syntax and German modifiers; reject ambiguous input."""
        if not isinstance(value, str) or len(value) > 100:
            raise ValueError("Invalid hotkey")
        parts = [
            ALIASES.get(p.strip().upper(), p.strip().upper()) for p in value.split("+")
        ]
        modifiers = 0
        keys: list[str] = []
        for part in parts:
            if part in MODIFIERS:
                flag = MODIFIERS[part]
                if modifiers & flag:
                    raise ValueError("Duplicate modifier")
                modifiers |= flag
            else:
                keys.append(part)
        if len(keys) != 1:
            raise ValueError("Exactly one key required")
        key = keys[0]
        if key in SPECIAL_KEYS:
            code = SPECIAL_KEYS[key]
        elif len(key) == 1 and key.isascii() and key.isalnum():
            code = ord(key)
        elif (
            key.startswith("F")
            and key[1:].isascii()
            and key[1:].isdigit()
            and 1 <= int(key[1:]) <= 24
        ):
            code = 0x6F + int(key[1:])
        elif (
            len(key) == 5
            and key.startswith("VK_")
            and all(c in "0123456789ABCDEF" for c in key[3:])
        ):
            code = int(key[3:], 16)
        else:
            raise ValueError("Unsupported key")
        return cls(code, modifiers)

    def __str__(self) -> str:
        if self.key in SPECIAL_KEYS.values():
            key = next(name for name, code in SPECIAL_KEYS.items() if code == self.key)
        elif 0x70 <= self.key <= 0x87:
            key = f"F{self.key - 0x6F}"
        elif 0x30 <= self.key <= 0x39 or 0x41 <= self.key <= 0x5A:
            key = chr(self.key)
        else:
            key = f"VK_{self.key:02X}"
        return "+".join(
            [name for name, flag in MODIFIERS.items() if self.modifiers & flag] + [key]
        )
