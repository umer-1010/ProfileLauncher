from __future__ import annotations

from pathlib import Path

from chrome_locator import find_chrome

ENV = {
    "ProgramFiles": r"C:\Program Files",
    "ProgramFiles(x86)": r"C:\Program Files (x86)",
    "LOCALAPPDATA": r"C:\Users\u\AppData\Local",
}


def exists_only(*paths):
    wanted = {str(Path(p)).lower() for p in paths}
    return lambda p: str(p).lower() in wanted


def test_registry_wins_over_program_files():
    reg = lambda: [('"D:\\Apps\\Chrome\\chrome.exe"', "registry (HKLM)")]
    loc = find_chrome(env=ENV, registry=reg,
                      is_file=exists_only(r"D:\Apps\Chrome\chrome.exe",
                                          r"C:\Program Files\Google\Chrome\Application\chrome.exe"))
    assert loc.path == Path(r"D:\Apps\Chrome\chrome.exe")
    assert loc.source == "registry (HKLM)"


def test_falls_back_to_program_files_then_x86_then_localappdata():
    reg = lambda: []
    x86 = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
    local = r"C:\Users\u\AppData\Local\Google\Chrome\Application\chrome.exe"
    assert find_chrome(env=ENV, registry=reg, is_file=exists_only(x86, local)).path == Path(x86)
    assert find_chrome(env=ENV, registry=reg, is_file=exists_only(local)).source == "%LOCALAPPDATA%"


def test_override_used_when_it_exists_and_skipped_when_not():
    reg = lambda: []
    pf = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    loc = find_chrome(r"E:\chrome.exe", env=ENV, registry=reg, is_file=exists_only(r"E:\chrome.exe", pf))
    assert loc.source == "settings"
    loc = find_chrome(r"E:\missing.exe", env=ENV, registry=reg, is_file=exists_only(pf))
    assert loc.path == Path(pf)


def test_none_when_nothing_found():
    assert find_chrome(env=ENV, registry=lambda: [], is_file=lambda p: False) is None
