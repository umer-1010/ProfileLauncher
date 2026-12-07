from __future__ import annotations

import json

from config import (MODE_MAXIMIZED, STAGGER_MAX, STAGGER_MIN, Config, backup_path, load_config,
                    save_config)
from groups import GroupBook


def test_missing_config_gives_defaults_with_no_groups(tmp_path):
    cfg, warning = load_config(tmp_path / "config.json")
    assert warning is None
    assert cfg.groups == []
    assert cfg.settings.window_mode == MODE_MAXIMIZED
    assert cfg.settings.stagger_seconds == 1.5
    assert cfg.settings.start_url == ""


def test_save_keeps_previous_version_as_bak(tmp_path):
    path = tmp_path / "config.json"
    cfg = Config()
    book = GroupBook(cfg.groups)
    book.create("First")
    save_config(path, cfg)
    assert not backup_path(path).exists()

    book.create("Second")
    save_config(path, cfg)
    bak = json.loads(backup_path(path).read_text(encoding="utf-8"))
    assert [g["name"] for g in bak["groups"]] == ["First"]
    cur = json.loads(path.read_text(encoding="utf-8"))
    assert [g["name"] for g in cur["groups"]] == ["First", "Second"]


def test_unchanged_save_does_not_rotate_bak(tmp_path):
    path = tmp_path / "config.json"
    cfg = Config()
    GroupBook(cfg.groups).create("One")
    save_config(path, cfg)
    cfg.groups[0].name = "Two"
    save_config(path, cfg)                 # bak = One
    save_config(path, cfg)                 # unchanged: bak must stay One
    bak = json.loads(backup_path(path).read_text(encoding="utf-8"))
    assert bak["groups"][0]["name"] == "One"


def test_no_temp_files_left_behind(tmp_path):
    path = tmp_path / "config.json"
    save_config(path, Config())
    save_config(path, Config(groups=GroupBook([]).groups))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["config.json"]


def test_corrupt_config_falls_back_to_bak_and_keeps_bad_file(tmp_path):
    path = tmp_path / "config.json"
    cfg = Config()
    GroupBook(cfg.groups).create("Saved")
    save_config(path, cfg)
    cfg.groups[0].name = "Saved 2"
    save_config(path, cfg)
    path.write_text("{ broken", encoding="utf-8")

    loaded, warning = load_config(path)
    assert warning and "config.json.bak" in warning
    assert [g.name for g in loaded.groups] == ["Saved"]
    assert any(p.name.startswith("config.json.broken-") for p in tmp_path.iterdir())
    assert backup_path(path).exists()          # good backup not overwritten


def test_corrupt_config_without_bak_starts_fresh(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("[]", encoding="utf-8")
    loaded, warning = load_config(path)
    assert warning
    assert loaded.groups == []


def test_settings_are_sanitized(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"settings": {
        "stagger_seconds": 99, "window_mode": "weird", "group_click": 3,
        "start_url": "  https://example.com  ", "tray_icon": "yes"}}), encoding="utf-8")
    cfg, _ = load_config(path)
    assert cfg.settings.stagger_seconds == STAGGER_MAX
    assert cfg.settings.window_mode == MODE_MAXIMIZED
    assert cfg.settings.group_click == "launch"
    assert cfg.settings.start_url == "https://example.com"
    assert cfg.settings.tray_icon is True

    path.write_text(json.dumps({"settings": {"stagger_seconds": 0.01}}), encoding="utf-8")
    cfg, _ = load_config(path)
    assert cfg.settings.stagger_seconds == STAGGER_MIN
