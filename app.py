"""Application controller: owns config, profiles, the launch job and the background shell.

Threads: the Tk main thread does all UI work. The launch job and the shell thread
only put events on ``App.events``; ``_pump`` drains that queue on the main thread
(re-armed with ``root.after``), so no other thread ever touches tkinter.
"""
from __future__ import annotations

import logging
import queue
import re
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Any, Optional, Sequence

import win32 as w
from chrome_locator import find_chrome
from config import CLICK_LAUNCH, Config, Settings, load_config, save_config
from groups import GroupBook, GroupError, missing_counts, resolve, ungrouped
from hotkeys import HotkeyError, parse_hotkey
from launcher import LaunchJob, LaunchSummary
from profiles import Profile, ProfileReadError, read_profiles
from shell import Shell
from ui import theme
from ui.groups_dialog import GroupsDialog
from ui.main_window import MainWindow
from ui.settings import SettingsDialog

log = logging.getLogger(__name__)

PUMP_MS = 50
SAVE_DELAY_MS = 800
_GEOMETRY = re.compile(r"^(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)$")


class App:
    def __init__(self, root: tk.Tk, home: Path, icon_path: Path, user_data_dir: Optional[Path] = None) -> None:
        self.root = root
        self.home = home
        self.icon_path = icon_path
        self.user_data_dir = user_data_dir
        self.config_path = home / "config.json"
        self.cfg: Config
        self.cfg, config_warning = load_config(self.config_path)
        self.book = GroupBook(self.cfg.groups)
        self.profiles: list[Profile] = []
        self.events: "queue.Queue[tuple[str, Any]]" = queue.Queue()
        self.job: Optional[LaunchJob] = None
        self.shell: Optional[Shell] = None
        self.hotkey_error: Optional[str] = None
        self._groups_dialog: Optional[GroupsDialog] = None
        self._settings_dialog: Optional[SettingsDialog] = None
        self._save_after: Optional[str] = None
        self._closing = False

        theme.apply(root)
        if icon_path.exists():
            try:
                root.iconbitmap(default=str(icon_path))
            except tk.TclError:
                log.warning("Could not set window icon")
        self.window = MainWindow(root, self)
        self._restore_geometry()

        self.refresh_profiles(initial=True)
        known = {p.folder for p in self.profiles}
        self.window.set_checked([f for f in self.cfg.ui.last_selection if f in known])
        if config_warning:
            self.window.show_banner(config_warning)

        self._start_shell()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(PUMP_MS, self._pump)
        root.after_idle(self.window.focus_list)

    # ------------------------------------------------------------------ profiles
    def refresh_profiles(self, initial: bool = False) -> None:
        try:
            profiles = read_profiles(self.user_data_dir)
        except ProfileReadError as exc:
            log.error("%s", exc)
            self.window.set_status(f"{exc}", "error")
            if initial:
                self.window.render_profiles([], self.cfg.groups)
            return
        previous_checked = set(self.window.checked_folders())
        self.profiles = profiles
        folders = [p.folder for p in profiles]
        self.window.render_profiles(profiles, self.cfg.groups)
        self.window.set_checked([f for f in folders if f in previous_checked] if not initial else [])

        # New profiles since the last refresh that are in no group: tell the user, change nothing.
        known_before = set(self.cfg.ui.known_profiles)
        loose = {p.folder for p in ungrouped(profiles, self.cfg.groups)}
        new_loose = [p for p in profiles if p.folder not in known_before and p.folder in loose]
        if known_before and new_loose and self.cfg.groups:
            names = ", ".join(p.name for p in new_loose[:5]) + (" ..." if len(new_loose) > 5 else "")
            self.window.show_banner(f"New in Chrome and not in any group yet: {names}. "
                                    f"They are under Ungrouped; add them in Manage groups.")
        self.cfg.ui.known_profiles = folders

        missing = missing_counts(self.cfg.groups, folders)
        broken = [(g.name, missing[g.id]) for g in self.cfg.groups if missing[g.id]]
        text = f"{len(profiles)} profiles" + ("" if initial else " (refreshed)")
        if broken:
            detail = ", ".join(f"{name} ({n})" for name, n in broken[:3])
            self.window.set_status(f"{text}. Some group members no longer exist in Chrome: {detail}. "
                                   f"They are kept until you remove them in Manage groups.", "warn")
        else:
            self.window.set_status(text)
        self._sync_shell_groups()
        self.save_soon()

    def profile_by_folder(self) -> dict[str, Profile]:
        return {p.folder: p for p in self.profiles}

    # ------------------------------------------------------------------ launching
    def launch_folders(self, folders: Sequence[str], skipped_missing: Sequence[str] = (),
                       label: str = "") -> None:
        if self.job is not None:
            self.window.set_status("Already opening profiles. Wait or press Cancel.", "warn")
            return
        by_folder = self.profile_by_folder()
        profiles = [by_folder[f] for f in folders if f in by_folder]
        if not profiles:
            self.window.set_status("Nothing to open." + (f" All of {label} is missing from Chrome." if
                                                        label and skipped_missing else ""), "warn")
            return
        loc = find_chrome(self.cfg.settings.chrome_path)
        if loc is None:
            messagebox.showerror("Chrome not found", "Chrome could not be found. Set the path to chrome.exe "
                                 "in Settings.", parent=self.root)
            return
        s = self.cfg.settings
        log.info("Opening %d profiles with %s (%s)", len(profiles), loc.path, s.window_mode)
        self.job = LaunchJob(loc.path, profiles, mode=s.window_mode, stagger=s.stagger_seconds,
                             start_url=s.start_url, window_timeout=s.window_timeout_seconds,
                             on_progress=lambda i, n, p: self.events.put(("progress", (i, n, p.name))),
                             on_finished=lambda summary: self.events.put(("finished", summary)),
                             skipped_missing=skipped_missing)
        self.window.set_launching(True, len(profiles))
        self.window.set_status(f"Opening {len(profiles)} profile(s)" + (f" from {label}" if label else "") + "...")
        self.job.start()

    def cancel_launch(self) -> None:
        if self.job is not None:
            self.job.cancel()
            self.window.set_cancelling()

    def _finished(self, summary: LaunchSummary) -> None:
        self.job = None
        self.window.set_launching(False)
        text = summary.headline()
        notes = summary.notes
        if notes:
            text += f". {len(notes)} window note(s): {notes[0].profile.name}: {notes[0].note}"
        kind = "error" if summary.failed else ("warn" if notes or summary.cancelled or summary.skipped_missing
                                               else "ok")
        self.window.set_status(text, kind)
        if summary.failed and not self._closing:
            messagebox.showwarning("Some profiles did not open", summary.details(), parent=self.root)

    # ------------------------------------------------------------------ groups
    def on_group(self, group_id: str, action: str) -> None:
        try:
            group = self.book.get(group_id)
        except GroupError:
            return
        if action == "default":
            action = "launch" if self.cfg.settings.group_click == CLICK_LAUNCH else "select"
        view = resolve(group, self.profiles)
        folders = [p.folder for p in view.present]
        if action == "launch":
            self.launch_folders(folders, skipped_missing=view.missing, label=group.name)
        else:
            self.window.select_folders(folders, replace=(action == "select"))
            msg = f"Selected {len(folders)} from {group.name}"
            if view.missing:
                msg += f" ({len(view.missing)} missing from Chrome)"
            self.window.set_status(msg + ".")

    def groups_changed(self) -> None:
        self.save_now()
        self.window.render_groups(self.profiles, self.cfg.groups)
        self._sync_shell_groups()

    def open_groups_dialog(self, select_id: Optional[str] = None) -> None:
        if self._groups_dialog is not None:
            self._groups_dialog.top.lift()
            return
        if self._settings_dialog is not None:
            self._settings_dialog.top.lift()
            return
        self.show_window()
        self._groups_dialog = GroupsDialog(self, select_id)

    def groups_dialog_closed(self) -> None:
        self._groups_dialog = None
        self.window.render_groups(self.profiles, self.cfg.groups)
        self.window.focus_list()

    # ------------------------------------------------------------------ settings
    def open_settings(self) -> None:
        if self._settings_dialog is not None:
            self._settings_dialog.top.lift()
            return
        if self._groups_dialog is not None:
            self._groups_dialog.top.lift()
            return
        self.show_window()
        self._settings_dialog = SettingsDialog(self)

    def settings_dialog_closed(self) -> None:
        self._settings_dialog = None

    def apply_settings(self, new: Settings) -> None:
        self.cfg.settings = new
        self.save_now()
        self._configure_shell()
        self.window.render_groups(self.profiles, self.cfg.groups)
        self.window.set_status("Settings saved.", "ok")

    # ------------------------------------------------------------------ persistence
    def selection_changed(self, folders: list[str]) -> None:
        self.cfg.ui.last_selection = folders
        self.save_soon()

    def save_soon(self) -> None:
        if self._save_after is not None:
            self.root.after_cancel(self._save_after)
        self._save_after = self.root.after(SAVE_DELAY_MS, self.save_now)

    def save_now(self) -> None:
        if self._save_after is not None:
            self.root.after_cancel(self._save_after)
            self._save_after = None
        try:
            save_config(self.config_path, self.cfg)
        except OSError as exc:
            log.exception("Saving config failed")
            self.window.set_status(f"Could not save settings: {exc}", "error")

    def _restore_geometry(self) -> None:
        m = _GEOMETRY.match(self.cfg.ui.geometry or "")
        if not m:
            self.root.geometry(f"{theme.px(self.root, 520)}x{theme.px(self.root, 620)}")
            return
        width, height = int(m.group(1)), int(m.group(2))
        x, y = int(m.group(3)), int(m.group(4))
        vx, vy = w.GetSystemMetrics(76), w.GetSystemMetrics(77)
        vw, vh = w.GetSystemMetrics(78), w.GetSystemMetrics(79)
        if vw and not (vx - 50 <= x <= vx + vw - 100 and vy - 10 <= y <= vy + vh - 60):
            self.root.geometry(f"{width}x{height}")   # saved spot is off-screen now (monitor unplugged)
        else:
            self.root.geometry(self.cfg.ui.geometry)

    def _remember_geometry(self) -> None:
        if self.root.state() == "normal":
            self.cfg.ui.geometry = self.root.wm_geometry()

    # ------------------------------------------------------------------ shell / window
    def _start_shell(self) -> None:
        self.shell = Shell(self.icon_path, on_command=lambda name, arg: self.events.put(("shell", (name, arg))),
                           on_hotkey_status=lambda status: self.events.put(("hotkey_status", status)))
        try:
            self.shell.start_and_wait()
        except Exception as exc:
            log.exception("Shell failed to start")
            self.shell = None
            self.window.set_status(f"Tray and hotkey unavailable: {exc}", "warn")
            return
        self._sync_shell_groups()
        self._configure_shell()

    def _configure_shell(self) -> None:
        if self.shell is None:
            return
        try:
            hotkey = parse_hotkey(self.cfg.settings.hotkey)
        except HotkeyError as exc:
            self.hotkey_error = str(exc)
            hotkey = None
        self.shell.configure(self.cfg.settings.tray_icon, hotkey)

    def _sync_shell_groups(self) -> None:
        if self.shell is None:
            return
        known = {p.folder for p in self.profiles}
        self.shell.set_groups([(g.id, f"{g.name}  ({sum(1 for f in g.profiles if f in known)})")
                               for g in self.cfg.groups])

    def _hwnd(self) -> int:
        return int(self.root.wm_frame(), 16)

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        try:
            w.force_foreground(self._hwnd())
        except Exception:
            log.debug("force_foreground failed", exc_info=True)
        self.root.focus_force()
        if self.shell:
            self.shell.set_window_visible(True)

    def hide_window(self) -> None:
        self._remember_geometry()
        if self.shell and self.shell.tray_active:
            self.root.withdraw()
        else:
            self.root.iconify()
        if self.shell:
            self.shell.set_window_visible(False)
        self.save_soon()

    def toggle_window(self) -> None:
        visible = self.root.state() == "normal"
        focused = visible and w.GetForegroundWindow() == self._hwnd()
        if focused:
            self.hide_window()
        else:
            self.show_window()

    def on_close(self) -> None:
        if self.cfg.settings.close_to_tray and self.shell and self.shell.tray_active:
            self.hide_window()
        else:
            self.quit()

    def quit(self) -> None:
        if self._closing:
            return
        self._closing = True
        if self.job is not None:
            self.job.cancel()
        self._remember_geometry()
        self.save_now()
        if self.shell is not None:
            self.shell.stop()
        self.root.destroy()

    # ------------------------------------------------------------------ event pump
    def _pump(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                try:
                    self._handle(kind, payload)
                except Exception:
                    log.exception("Error handling %s", kind)
        except queue.Empty:
            pass
        if not self._closing:
            self.root.after(PUMP_MS, self._pump)

    def _handle(self, kind: str, payload: Any) -> None:
        if kind == "progress":
            self.window.set_progress(*payload)
        elif kind == "finished":
            self._finished(payload)
        elif kind == "hotkey_status":
            self.hotkey_error = payload
            if payload:
                self.window.set_status(f"Hotkey: {payload}. Pick another one in Settings.", "warn")
        elif kind == "shell":
            name, arg = payload
            if name == "toggle":
                self.toggle_window()
            elif name == "show":
                self.show_window()
            elif name == "settings":
                self.open_settings()
            elif name == "quit":
                self.quit()
            elif name == "group" and arg:
                self.on_group(arg, "launch")
