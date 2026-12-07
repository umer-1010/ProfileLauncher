from __future__ import annotations

import json

import pytest

from config import Config, load_config, save_config
from groups import GroupBook, GroupError, groups_from_json, groups_to_json, missing_counts, resolve, ungrouped
from profiles import Profile, parse_local_state


def make_book():
    return GroupBook([])


def test_create_rename_delete_reorder():
    book = make_book()
    a = book.create("Work", "#AABBCC")
    b = book.create("Shops")
    c = book.create("Ads")
    assert a.color == "#aabbcc"
    book.rename(b.id, "Stores")
    assert [g.name for g in book.groups] == ["Work", "Stores", "Ads"]
    assert book.move(c.id, -1) == 1
    assert [g.name for g in book.groups] == ["Work", "Ads", "Stores"]
    assert book.move(c.id, -5) == 0          # clamped
    book.delete(a.id)
    assert [g.name for g in book.groups] == ["Ads", "Stores"]


@pytest.mark.parametrize("name", ["", "   ", "x" * 41])
def test_bad_names_rejected(name):
    with pytest.raises(GroupError):
        make_book().create(name)


def test_duplicate_name_rejected_case_insensitive():
    book = make_book()
    g = book.create("Work")
    with pytest.raises(GroupError):
        book.create("work")
    book.rename(g.id, "WORK")                 # renaming itself is fine
    assert g.name == "WORK"


def test_profile_can_be_in_several_groups():
    book = make_book()
    a, b = book.create("A"), book.create("B")
    book.add_profiles(a.id, ["Profile 3", "Default", "Profile 3"])
    book.add_profiles(b.id, ["Profile 3"])
    assert a.profiles == ["Profile 3", "Default"]
    assert [g.name for g in book.groups_of("Profile 3")] == ["A", "B"]
    book.set_member(a.id, "Profile 3", False)
    assert a.profiles == ["Default"]


def test_invalid_color_dropped():
    book = make_book()
    g = book.create("A", "red")
    assert g.color is None


def test_round_trip_through_config_file(tmp_path, local_state_text):
    path = tmp_path / "config.json"
    cfg = Config()
    book = GroupBook(cfg.groups)
    g = book.create("🚀 Launch", "#112233")
    book.add_profiles(g.id, ["Profile 3", "Profile 12"])
    cfg.ui.last_selection = ["Default"]
    save_config(path, cfg)

    loaded, warning = load_config(path)
    assert warning is None
    assert len(loaded.groups) == 1
    assert loaded.groups[0].name == "🚀 Launch"
    assert loaded.groups[0].profiles == ["Profile 3", "Profile 12"]
    assert loaded.groups[0].color == "#112233"
    assert loaded.groups[0].id == g.id
    assert loaded.ui.last_selection == ["Default"]
    # stored with real characters, not \u escapes
    assert "🚀" in path.read_text(encoding="utf-8")


def test_renamed_profile_stays_in_group(local_state_text):
    profiles = parse_local_state(local_state_text)
    book = make_book()
    g = book.create("Sales")
    book.add_profiles(g.id, ["Profile 3"])

    data = json.loads(local_state_text)
    data["profile"]["info_cache"]["Profile 3"]["name"] = "renamed in Chrome"
    renamed = parse_local_state(json.dumps(data))

    view_before = resolve(g, profiles)
    view_after = resolve(g, renamed)
    assert [p.folder for p in view_before.present] == ["Profile 3"]
    assert [p.folder for p in view_after.present] == ["Profile 3"]
    assert view_after.present[0].name == "renamed in Chrome"
    assert view_after.missing == []


def test_new_profile_is_ungrouped_and_groups_unchanged(local_state_text):
    profiles = parse_local_state(local_state_text)
    book = make_book()
    g = book.create("All known")
    book.add_profiles(g.id, [p.folder for p in profiles])
    snapshot = groups_to_json(book.groups)
    assert ungrouped(profiles, book.groups) == []

    data = json.loads(local_state_text)
    data["profile"]["info_cache"]["Profile 99"] = {"name": "brand new"}
    refreshed = parse_local_state(json.dumps(data))

    assert [p.folder for p in ungrouped(refreshed, book.groups)] == ["Profile 99"]
    assert groups_to_json(book.groups) == snapshot      # nothing touched


def test_deleted_profile_reported_missing_not_removed(local_state_text):
    profiles = parse_local_state(local_state_text)
    book = make_book()
    g = book.create("Mixed")
    book.add_profiles(g.id, ["Profile 3", "Profile 7"])

    data = json.loads(local_state_text)
    del data["profile"]["info_cache"]["Profile 7"]
    refreshed = parse_local_state(json.dumps(data))

    view = resolve(g, refreshed)
    assert [p.folder for p in view.present] == ["Profile 3"]
    assert view.missing == ["Profile 7"]
    assert g.profiles == ["Profile 3", "Profile 7"]          # still stored
    assert missing_counts(book.groups, [p.folder for p in refreshed]) == {g.id: 1}

    removed = book.remove_missing(g.id, [p.folder for p in refreshed])   # explicit user action
    assert removed == ["Profile 7"]
    assert g.profiles == ["Profile 3"]
    assert profiles  # original list untouched


def test_resolve_uses_display_order_not_insertion_order():
    profiles = [Profile("Profile 2", "a2"), Profile("Profile 10", "a10")]
    book = make_book()
    g = book.create("G")
    book.add_profiles(g.id, ["Profile 10", "Profile 2"])
    assert [p.name for p in resolve(g, profiles).present] == ["a2", "a10"]


def test_groups_from_json_is_tolerant():
    data = [
        {"id": "x", "name": "A", "profiles": ["P1", "P1", 5, ""], "color": "#zzzzzz"},
        {"id": "x", "name": "a", "profiles": []},     # duplicate id and name
        {"name": ""},                                  # no name: skipped
        "garbage",
    ]
    groups = groups_from_json(data)
    assert [g.name for g in groups] == ["A", "a (2)"]
    assert groups[0].profiles == ["P1"]
    assert groups[0].color is None
    assert groups[0].id != groups[1].id
    assert groups_from_json({"not": "a list"}) == []
