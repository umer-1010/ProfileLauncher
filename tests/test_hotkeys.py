from __future__ import annotations

import pytest

from hotkeys import MOD_ALT, MOD_CONTROL, MOD_SHIFT, Hotkey, HotkeyError, parse_hotkey


@pytest.mark.parametrize("text,mods,vk", [
    ("ctrl+alt+p", MOD_CONTROL | MOD_ALT, 0x50),
    ("Ctrl + Shift + 1", MOD_CONTROL | MOD_SHIFT, 0x31),
    ("f9", 0, 0x78),
    ("alt+space", MOD_ALT, 0x20),
])
def test_parse(text, mods, vk):
    assert parse_hotkey(text) == Hotkey(mods, vk)


def test_blank_is_off():
    assert parse_hotkey("") is None
    assert parse_hotkey("   ") is None


@pytest.mark.parametrize("text", ["p", "shift+p", "ctrl+", "hyper+p", "ctrl+alt+ü"])
def test_rejects(text):
    with pytest.raises(HotkeyError):
        parse_hotkey(text)


def test_label():
    assert parse_hotkey("ctrl+alt+p").label() == "Ctrl+Alt+P"
    assert parse_hotkey("shift+f11").label() == "Shift+F11"
