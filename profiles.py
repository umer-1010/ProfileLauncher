"""Read Chrome's profile list from ``Local State`` (read-only) and sort it naturally.

Profiles are identified by their folder name ("Default", "Profile 3"). The display
name is shown exactly as Chrome stores it and is used for nothing but display and
sort order.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Optional

log = logging.getLogger(__name__)

LOCAL_STATE = "Local State"
_DIGITS = re.compile(r"([0-9]+)")


class ProfileReadError(Exception):
    """Local State is missing or not in the expected shape."""


@dataclass(frozen=True)
class Profile:
    folder: str   # stable id, e.g. "Profile 3"
    name: str     # display name exactly as Chrome stores it


def default_user_data_dir(env: Optional[Mapping[str, str]] = None) -> Path:
    """``%LOCALAPPDATA%\\Google\\Chrome\\User Data``."""
    env = os.environ if env is None else env
    base = env.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Google" / "Chrome" / "User Data"


def natural_key(text: str) -> tuple:
    """Sort key where digit runs compare as numbers: "a3" < "a11". Case-insensitive."""
    parts = _DIGITS.split(text.casefold())
    key = []
    for i, part in enumerate(parts):
        if i % 2:  # odd indexes are the digit runs
            key.append((0, int(part), part))
        elif part:
            key.append((1, 0, part))
    return tuple(key)


def sort_profiles(profiles: Iterable[Profile]) -> list[Profile]:
    """Natural sort by display name; ties broken by the exact name, then by folder."""
    return sorted(profiles, key=lambda p: (natural_key(p.name), p.name, natural_key(p.folder)))


def parse_local_state(text: str) -> list[Profile]:
    """Profiles from the text of a ``Local State`` file, naturally sorted.

    A profile without a usable ``name`` is shown under its folder name.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProfileReadError(f"Local State is not valid JSON ({exc.msg} at line {exc.lineno})") from exc
    cache = data.get("profile", {}).get("info_cache") if isinstance(data, dict) else None
    if not isinstance(cache, dict):
        raise ProfileReadError("Local State has no profile.info_cache section")
    profiles = []
    for folder, info in cache.items():
        if not isinstance(folder, str) or not folder:
            continue
        name = info.get("name") if isinstance(info, dict) else None
        if not isinstance(name, str) or not name.strip():
            name = folder
        profiles.append(Profile(folder=folder, name=name))
    return sort_profiles(profiles)


def read_profiles(user_data_dir: Optional[Path] = None) -> list[Profile]:
    """Read and parse ``<User Data>\\Local State``. Opens the file read-only."""
    path = (user_data_dir or default_user_data_dir()) / LOCAL_STATE
    try:
        raw = path.read_bytes()
    except FileNotFoundError as exc:
        raise ProfileReadError(f"Chrome's Local State file was not found at {path}") from exc
    except OSError as exc:
        raise ProfileReadError(f"Could not read {path}: {exc.strerror or exc}") from exc
    profiles = parse_local_state(raw.decode("utf-8-sig", errors="replace"))
    log.info("Read %d profiles from %s", len(profiles), path)
    return profiles
