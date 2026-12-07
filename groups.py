"""Groups of profiles, keyed by profile folder name.

A group stores folder names only, so renaming a profile in Chrome never breaks it.
Folders that no longer exist in Chrome stay in the group (reported as missing)
until the user removes them. Nothing here ever looks at a profile's display name
to decide membership.
"""
from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional

from profiles import Profile

log = logging.getLogger(__name__)

MAX_NAME_LEN = 40
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


class GroupError(ValueError):
    """An invalid group operation (empty or duplicate name, unknown id...)."""


@dataclass
class Group:
    id: str
    name: str
    profiles: list[str] = field(default_factory=list)   # folder names
    color: Optional[str] = None                          # "#rrggbb" or None

    def to_json(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "color": self.color, "profiles": list(self.profiles)}


@dataclass
class GroupView:
    """A group resolved against the profiles Chrome currently has."""
    group: Group
    present: list[Profile]   # in the group's display order (natural sort)
    missing: list[str]       # folder names Chrome no longer has


def valid_color(value: Any) -> Optional[str]:
    return value.lower() if isinstance(value, str) and _COLOR.match(value) else None


def groups_from_json(data: Any) -> list[Group]:
    """Tolerant loader: skips malformed entries, de-duplicates ids, names and folders."""
    groups: list[Group] = []
    if not isinstance(data, list):
        return groups
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        name = name.strip()[:MAX_NAME_LEN]
        base, n = name, 2
        while name.casefold() in seen_names:
            name = f"{base} ({n})"
            n += 1
        gid = item.get("id")
        if not isinstance(gid, str) or not gid or gid in seen_ids:
            gid = uuid.uuid4().hex
        folders: list[str] = []
        for folder in item.get("profiles") or []:
            if isinstance(folder, str) and folder and folder not in folders:
                folders.append(folder)
        groups.append(Group(id=gid, name=name, profiles=folders, color=valid_color(item.get("color"))))
        seen_ids.add(gid)
        seen_names.add(name.casefold())
    return groups


def groups_to_json(groups: Iterable[Group]) -> list[dict[str, Any]]:
    return [g.to_json() for g in groups]


class GroupBook:
    """Edits a list of groups in place. The list order is the display order."""

    def __init__(self, groups: list[Group]) -> None:
        self.groups = groups

    # -- lookup --
    def get(self, group_id: str) -> Group:
        for g in self.groups:
            if g.id == group_id:
                return g
        raise GroupError("That group no longer exists")

    def index(self, group_id: str) -> int:
        return self.groups.index(self.get(group_id))

    def groups_of(self, folder: str) -> list[Group]:
        return [g for g in self.groups if folder in g.profiles]

    # -- group edits --
    def _check_name(self, name: str, ignore_id: Optional[str] = None) -> str:
        name = (name or "").strip()
        if not name:
            raise GroupError("A group needs a name")
        if len(name) > MAX_NAME_LEN:
            raise GroupError(f"Keep group names to {MAX_NAME_LEN} characters or fewer")
        for g in self.groups:
            if g.id != ignore_id and g.name.casefold() == name.casefold():
                raise GroupError(f"There is already a group called \"{g.name}\"")
        return name

    def create(self, name: str, color: Optional[str] = None) -> Group:
        group = Group(id=uuid.uuid4().hex, name=self._check_name(name), color=valid_color(color))
        self.groups.append(group)
        return group

    def rename(self, group_id: str, name: str) -> None:
        self.get(group_id).name = self._check_name(name, ignore_id=group_id)

    def delete(self, group_id: str) -> None:
        self.groups.remove(self.get(group_id))

    def move(self, group_id: str, delta: int) -> int:
        """Move a group up (negative) or down (positive). Returns its new index."""
        i = self.index(group_id)
        j = max(0, min(len(self.groups) - 1, i + delta))
        if i != j:
            self.groups.insert(j, self.groups.pop(i))
        return j

    def set_color(self, group_id: str, color: Optional[str]) -> None:
        self.get(group_id).color = valid_color(color)

    # -- membership --
    def add_profiles(self, group_id: str, folders: Iterable[str]) -> int:
        group = self.get(group_id)
        added = 0
        for folder in folders:
            if folder and folder not in group.profiles:
                group.profiles.append(folder)
                added += 1
        return added

    def remove_profiles(self, group_id: str, folders: Iterable[str]) -> int:
        group = self.get(group_id)
        drop = set(folders)
        before = len(group.profiles)
        group.profiles = [f for f in group.profiles if f not in drop]
        return before - len(group.profiles)

    def set_member(self, group_id: str, folder: str, member: bool) -> None:
        if member:
            self.add_profiles(group_id, [folder])
        else:
            self.remove_profiles(group_id, [folder])

    def remove_missing(self, group_id: str, known_folders: Iterable[str]) -> list[str]:
        """Remove members Chrome no longer has. Only ever called on the user's request."""
        known = set(known_folders)
        group = self.get(group_id)
        missing = [f for f in group.profiles if f not in known]
        self.remove_profiles(group_id, missing)
        return missing


def resolve(group: Group, profiles: Iterable[Profile]) -> GroupView:
    """Split a group's folders into present profiles (display order) and missing folders."""
    ordered = list(profiles)
    by_folder = {p.folder: p for p in ordered}
    members = set(group.profiles)
    present = [p for p in ordered if p.folder in members]
    missing = [f for f in group.profiles if f not in by_folder]
    return GroupView(group=group, present=present, missing=missing)


def ungrouped(profiles: Iterable[Profile], groups: Iterable[Group]) -> list[Profile]:
    """Profiles that belong to no group, in the order given."""
    grouped = {f for g in groups for f in g.profiles}
    return [p for p in profiles if p.folder not in grouped]


def missing_counts(groups: Iterable[Group], known_folders: Iterable[str]) -> Mapping[str, int]:
    known = set(known_folders)
    return {g.id: sum(1 for f in g.profiles if f not in known) for g in groups}
