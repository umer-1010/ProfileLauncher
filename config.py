"""Settings, groups and UI state in ``%APPDATA%\\ProfileLauncher\\config.json``.

Saving is atomic (temp file + rename) and the previous version is kept as
``config.json.bak``. A config that can't be parsed is moved aside (never
overwritten) and the ``.bak`` is used instead.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Optional

from fileutil import atomic_write_text
from groups import Group, groups_from_json, groups_to_json

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
CONFIG_NAME = "config.json"

MODE_MAXIMIZED = "maximized"
MODE_FULLSCREEN = "fullscreen"
WINDOW_MODES = (MODE_MAXIMIZED, MODE_FULLSCREEN)

CLICK_LAUNCH = "launch"
CLICK_SELECT = "select"
GROUP_CLICK_MODES = (CLICK_LAUNCH, CLICK_SELECT)

STAGGER_MIN, STAGGER_MAX, STAGGER_DEFAULT = 0.5, 5.0, 1.5
TIMEOUT_MIN, TIMEOUT_MAX, TIMEOUT_DEFAULT = 3.0, 60.0, 15.0


@dataclass
class Settings:
    chrome_path: str = ""                    # manual override; empty = detect
    window_mode: str = MODE_MAXIMIZED
    stagger_seconds: float = STAGGER_DEFAULT
    window_timeout_seconds: float = TIMEOUT_DEFAULT
    start_url: str = ""
    group_click: str = CLICK_LAUNCH
    hotkey: str = "ctrl+alt+p"               # empty = off
    tray_icon: bool = True
    close_to_tray: bool = False


@dataclass
class UiState:
    last_selection: list[str] = field(default_factory=list)   # profile folders
    geometry: str = ""                                          # Tk geometry "WxH+X+Y"
    known_profiles: list[str] = field(default_factory=list)    # folders seen at last refresh


@dataclass
class Config:
    settings: Settings = field(default_factory=Settings)
    groups: list[Group] = field(default_factory=list)
    ui: UiState = field(default_factory=UiState)


def _clamp(value: Any, lo: float, hi: float, default: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:  # NaN
        return default
    return max(lo, min(hi, v))


def _str_list(value: Any) -> list[str]:
    out: list[str] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item and item not in out:
                out.append(item)
    return out


def settings_from_json(data: Any) -> Settings:
    s = Settings()
    if not isinstance(data, dict):
        return s
    for f in fields(Settings):
        if f.name not in data:
            continue
        value = data[f.name]
        default = getattr(s, f.name)
        if isinstance(default, bool):
            if isinstance(value, bool):
                setattr(s, f.name, value)
        elif isinstance(default, str):
            if isinstance(value, str):
                setattr(s, f.name, value.strip())
    s.stagger_seconds = _clamp(data.get("stagger_seconds"), STAGGER_MIN, STAGGER_MAX, STAGGER_DEFAULT)
    s.window_timeout_seconds = _clamp(data.get("window_timeout_seconds"), TIMEOUT_MIN, TIMEOUT_MAX,
                                      TIMEOUT_DEFAULT)
    if s.window_mode not in WINDOW_MODES:
        s.window_mode = MODE_MAXIMIZED
    if s.group_click not in GROUP_CLICK_MODES:
        s.group_click = CLICK_LAUNCH
    return s


def config_from_json(data: Any) -> Config:
    if not isinstance(data, dict):
        raise ValueError("config root is not an object")
    ui_data = data.get("ui") if isinstance(data.get("ui"), dict) else {}
    ui = UiState(
        last_selection=_str_list(ui_data.get("last_selection")),
        geometry=ui_data.get("geometry") if isinstance(ui_data.get("geometry"), str) else "",
        known_profiles=_str_list(ui_data.get("known_profiles")),
    )
    return Config(settings=settings_from_json(data.get("settings")),
                  groups=groups_from_json(data.get("groups")), ui=ui)


def config_to_json(cfg: Config) -> dict[str, Any]:
    return {
        "version": SCHEMA_VERSION,
        "settings": asdict(cfg.settings),
        "groups": groups_to_json(cfg.groups),
        "ui": asdict(cfg.ui),
    }


def backup_path(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


def _read(path: Path) -> Config:
    return config_from_json(json.loads(path.read_text(encoding="utf-8-sig")))


def load_config(path: Path) -> tuple[Config, Optional[str]]:
    """Load the config. Returns ``(config, warning)``; warning is None when all went well.

    Missing file: defaults (no groups). Unreadable file: moved aside as
    ``config.json.broken-<time>`` and the ``.bak`` is tried.
    """
    if not path.exists():
        bak = backup_path(path)
        if bak.exists():
            try:
                return _read(bak), "config.json was missing; restored your groups from config.json.bak"
            except (OSError, ValueError) as exc:
                log.warning("Backup config unreadable: %s", exc)
        return Config(), None
    try:
        return _read(path), None
    except (OSError, ValueError) as exc:
        log.error("Config %s unreadable: %s", path, exc)
        broken = path.with_name(f"{path.name}.broken-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            path.replace(broken)
        except OSError:
            broken = path
        bak = backup_path(path)
        if bak.exists():
            try:
                return _read(bak), (f"config.json could not be read, so the previous version "
                                    f"(config.json.bak) was loaded. The bad file was kept as {broken.name}.")
            except (OSError, ValueError) as exc2:
                log.error("Backup config unreadable too: %s", exc2)
        return Config(), (f"config.json could not be read and there was no usable backup. "
                          f"Starting with defaults. The bad file was kept as {broken.name}.")


def save_config(path: Path, cfg: Config) -> None:
    """Keep the current file as ``.bak``, then write the new one atomically."""
    text = json.dumps(config_to_json(cfg), indent=2, ensure_ascii=False) + "\n"
    if path.exists():
        try:
            current = path.read_text(encoding="utf-8-sig")
            if current == text:
                return  # nothing changed; keep the older .bak
            json.loads(current)  # only back up a file that parses
            atomic_write_text(backup_path(path), current)
        except (OSError, ValueError) as exc:
            log.warning("Not backing up unreadable %s: %s", path, exc)
    atomic_write_text(path, text)
