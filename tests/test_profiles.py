from __future__ import annotations

import json

import pytest

from profiles import Profile, ProfileReadError, natural_key, parse_local_state, read_profiles, sort_profiles


def test_parse_maps_folder_to_display_name_with_emoji(local_state_text):
    profiles = {p.folder: p.name for p in parse_local_state(local_state_text)}
    assert profiles["Profile 3"] == "a11 🚀 sales"
    assert profiles["Profile 12"] == "👩‍💻 Dev"          # ZWJ sequence kept intact
    assert profiles["Default"] == "Person 1"              # "name", never gaia_name


def test_missing_or_blank_name_falls_back_to_folder(local_state_text):
    profiles = {p.folder: p.name for p in parse_local_state(local_state_text)}
    assert profiles["Profile 20"] == "Profile 20"
    assert profiles["Profile 21"] == "Profile 21"


def test_parse_returns_natural_order(local_state_text):
    names = [p.name for p in parse_local_state(local_state_text)]
    assert names.index("a3 café") < names.index("a11 🚀 sales")


def test_read_profiles_from_disk_does_not_modify_file(user_data_dir):
    path = user_data_dir / "Local State"
    before = path.read_bytes()
    mtime = path.stat().st_mtime_ns
    assert len(read_profiles(user_data_dir)) == 8
    assert path.read_bytes() == before
    assert path.stat().st_mtime_ns == mtime


def test_read_profiles_handles_utf8_bom(tmp_path, local_state_text):
    (tmp_path / "Local State").write_bytes(b"\xef\xbb\xbf" + local_state_text.encode("utf-8"))
    assert len(read_profiles(tmp_path)) == 8


@pytest.mark.parametrize("text", ["not json", "[]", json.dumps({"profile": {}}),
                                  json.dumps({"profile": {"info_cache": []}})])
def test_bad_local_state_raises(text):
    with pytest.raises(ProfileReadError):
        parse_local_state(text)


def test_missing_local_state_raises(tmp_path):
    with pytest.raises(ProfileReadError, match="not found"):
        read_profiles(tmp_path)


def test_natural_sort_numbers():
    names = ["a11", "a3", "a2", "a100", "b1", "a20"]
    assert sorted(names, key=natural_key) == ["a2", "a3", "a11", "a20", "a100", "b1"]


def test_natural_sort_is_case_insensitive_and_stable_for_ties():
    profiles = [Profile("Profile 9", "Beta"), Profile("Profile 2", "alpha"), Profile("Profile 1", "Alpha")]
    out = sort_profiles(profiles)
    assert [p.folder for p in out] == ["Profile 1", "Profile 2", "Profile 9"]


def test_natural_sort_multiple_number_runs():
    names = ["s 2 x10", "s 2 x9", "s 10", "s 1"]
    assert sorted(names, key=natural_key) == ["s 1", "s 2 x9", "s 2 x10", "s 10"]


def test_natural_sort_emoji_does_not_crash():
    names = ["🚀 10", "🚀 9", "a", "😀"]
    assert sorted(names, key=natural_key) == ["a", "😀", "🚀 9", "🚀 10"]
