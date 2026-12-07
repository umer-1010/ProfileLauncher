"""Parse hotkey strings such as ``"ctrl+alt+p"`` into RegisterHotKey modifiers and a virtual key."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MOD_NAMES = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "shift": MOD_SHIFT, "alt": MOD_ALT,
              "win": MOD_WIN, "windows": MOD_WIN}
_MOD_ORDER = ((MOD_CONTROL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift"), (MOD_WIN, "Win"))
_NAMED_KEYS = {"space": 0x20, "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
               "pageup": 0x21, "pagedown": 0x22, "pause": 0x13,
               "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, ";": 0xBA, ",": 0xBC, ".": 0xBE,
               "/": 0xBF}


class HotkeyError(ValueError):
    """A hotkey string could not be parsed."""


@dataclass(frozen=True)
class Hotkey:
    modifiers: int
    vk: int

    def label(self) -> str:
        mods = [name for bit, name in _MOD_ORDER if self.modifiers & bit]
        key = next((n for n, v in _NAMED_KEYS.items() if v == self.vk), None)
        if key is None:
            key = f"F{self.vk - 0x6F}" if 0x70 <= self.vk <= 0x87 else chr(self.vk)
        return "+".join(mods + [key.upper() if len(key) == 1 else key.capitalize()])


def _key_vk(name: str) -> Optional[int]:
    if len(name) == 1 and name.isascii() and name.isalnum():
        return ord(name.upper())
    if name in _NAMED_KEYS:
        return _NAMED_KEYS[name]
    if name.startswith("f") and name[1:].isdigit() and 1 <= int(name[1:]) <= 24:
        return 0x6F + int(name[1:])
    return None


def parse_hotkey(text: str) -> Optional[Hotkey]:
    """``"ctrl+alt+p"`` -> Hotkey. Blank returns None (off). Raises :class:`HotkeyError`."""
    t = (text or "").strip().lower().replace(" ", "")
    if not t:
        return None
    parts = t.split("+")
    if any(not p for p in parts):
        raise HotkeyError(f"'{text}' has an empty part")
    mods = 0
    for p in parts[:-1]:
        if p not in _MOD_NAMES:
            raise HotkeyError(f"'{p}' is not a modifier (use ctrl, alt, shift, win)")
        mods |= _MOD_NAMES[p]
    vk = _key_vk(parts[-1])
    if vk is None:
        raise HotkeyError(f"'{parts[-1]}' is not a supported key")
    if not 0x70 <= vk <= 0x87 and not mods & (MOD_CONTROL | MOD_ALT | MOD_WIN):
        raise HotkeyError("Add Ctrl, Alt or Win so the hotkey doesn't block normal typing")
    return Hotkey(mods, vk)
