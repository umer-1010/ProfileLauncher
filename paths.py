"""Where ProfileLauncher keeps its files."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "ProfileLauncher"
HOME_ENV = "PROFILELAUNCHER_HOME"


def is_frozen() -> bool:
    """True when running from the PyInstaller .exe."""
    return bool(getattr(sys, "frozen", False))


def app_home() -> Path:
    """``%APPDATA%\\ProfileLauncher`` (or ``PROFILELAUNCHER_HOME`` for testing). Created if missing."""
    override = os.environ.get(HOME_ENV)
    if override:
        home = Path(override)
    else:
        home = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_NAME
    home.mkdir(parents=True, exist_ok=True)
    return home


def resource_path(relative: str) -> Path:
    """Path to a bundled file, both from source and inside the onefile .exe."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative
