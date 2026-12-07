"""Find chrome.exe: manual override, registry App Paths, then the usual install folders."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

log = logging.getLogger(__name__)

APP_PATHS_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
_INSTALL_SUFFIX = Path("Google") / "Chrome" / "Application" / "chrome.exe"

RegistryReader = Callable[[], Iterable[tuple[str, str]]]   # yields (value, source label)


@dataclass(frozen=True)
class ChromeLocation:
    path: Path
    source: str   # "settings", "registry (HKLM)", "Program Files", ...


def _clean(raw: str) -> str:
    return os.path.expandvars(raw.strip().strip('"').strip())


def read_app_paths() -> list[tuple[str, str]]:
    """Default values of the ``App Paths\\chrome.exe`` key, HKCU first, both registry views."""
    try:
        import winreg
    except ImportError:  # not on Windows
        return []
    found: list[tuple[str, str]] = []
    hives = ((winreg.HKEY_CURRENT_USER, "HKCU"), (winreg.HKEY_LOCAL_MACHINE, "HKLM"))
    views = (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)
    for hive, label in hives:
        for view in views:
            try:
                with winreg.OpenKey(hive, APP_PATHS_KEY, 0, winreg.KEY_READ | view) as key:
                    value, _ = winreg.QueryValueEx(key, "")
                    if isinstance(value, str) and value and (value, label) not in found:
                        found.append((value, f"registry ({label})"))
            except OSError:
                continue
    return found


def candidates(override: str = "", env: Optional[Mapping[str, str]] = None,
               registry: Optional[RegistryReader] = None) -> list[ChromeLocation]:
    """Every place to look, in priority order (may contain paths that don't exist)."""
    env = os.environ if env is None else env
    registry = read_app_paths if registry is None else registry
    out: list[ChromeLocation] = []
    if override.strip():
        out.append(ChromeLocation(Path(_clean(override)), "settings"))
    for value, source in registry():
        out.append(ChromeLocation(Path(_clean(value)), source))
    for var, label in (("ProgramFiles", "Program Files"), ("ProgramFiles(x86)", "Program Files (x86)"),
                       ("ProgramW6432", "Program Files"), ("LOCALAPPDATA", "%LOCALAPPDATA%")):
        base = env.get(var)
        if base:
            out.append(ChromeLocation(Path(base) / _INSTALL_SUFFIX, label))
    return out


def find_chrome(override: str = "", env: Optional[Mapping[str, str]] = None,
                registry: Optional[RegistryReader] = None,
                is_file: Callable[[Path], bool] = Path.is_file) -> Optional[ChromeLocation]:
    """First existing chrome.exe. A set override that doesn't exist is skipped (and logged)."""
    for loc in candidates(override, env, registry):
        if is_file(loc.path):
            return loc
        if loc.source == "settings":
            log.warning("Chrome path from settings does not exist: %s", loc.path)
    return None
