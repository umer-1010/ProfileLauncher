"""Settings dialog."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, ttk
from typing import TYPE_CHECKING, Optional

from chrome_locator import find_chrome
from config import (CLICK_LAUNCH, CLICK_SELECT, MODE_FULLSCREEN, MODE_MAXIMIZED, STAGGER_MAX, STAGGER_MIN,
                    TIMEOUT_MAX, TIMEOUT_MIN, Settings)
from hotkeys import HotkeyError, parse_hotkey
from ui import theme
from ui.widgets import center_on

if TYPE_CHECKING:
    from app import App


class SettingsDialog:
    def __init__(self, app: "App") -> None:
        self.app = app
        s = app.cfg.settings
        top = self.top = tk.Toplevel(app.root, bg=theme.BG)
        top.title("Settings")
        top.transient(app.root)
        top.resizable(False, False)
        top.protocol("WM_DELETE_WINDOW", self.close)

        f = ttk.Frame(top, padding=16)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        r = 0

        # Chrome
        ttk.Label(f, text="Chrome", style="Title.TLabel").grid(row=r, column=0, columnspan=3, sticky="w", pady=(0, 4))
        r += 1
        ttk.Label(f, text="chrome.exe path").grid(row=r, column=0, sticky="w", pady=4)
        self.chrome_var = tk.StringVar(value=s.chrome_path)
        self.chrome_entry = ttk.Entry(f, textvariable=self.chrome_var, width=46)
        self.chrome_entry.grid(row=r, column=1, sticky="ew", padx=8, pady=4)
        ttk.Button(f, text="Browse", style="Small.TButton", command=self._browse).grid(row=r, column=2, pady=4)
        r += 1
        self.chrome_hint = ttk.Label(f, text="", style="Faint.TLabel", wraplength=theme.px(top, 460), justify="left")
        self.chrome_hint.grid(row=r, column=1, columnspan=2, sticky="w", padx=8)
        self.chrome_var.trace_add("write", lambda *_: self._update_chrome_hint())
        self._update_chrome_hint()
        r += 1

        # Launching
        ttk.Separator(f).grid(row=r, column=0, columnspan=3, sticky="ew", pady=12)
        r += 1
        ttk.Label(f, text="Opening profiles", style="Title.TLabel").grid(row=r, column=0, columnspan=3, sticky="w", pady=(0, 4))
        r += 1
        ttk.Label(f, text="Window").grid(row=r, column=0, sticky="nw", pady=4)
        self.mode_var = tk.StringVar(value=s.window_mode)
        modes = ttk.Frame(f)
        modes.grid(row=r, column=1, columnspan=2, sticky="w", padx=8, pady=4)
        ttk.Radiobutton(modes, text="Maximized", value=MODE_MAXIMIZED, variable=self.mode_var).pack(anchor="w")
        ttk.Radiobutton(modes, text="Full screen (F11 style)", value=MODE_FULLSCREEN,
                        variable=self.mode_var).pack(anchor="w")
        r += 1
        ttk.Label(f, text="Delay between profiles").grid(row=r, column=0, sticky="w", pady=4)
        row = ttk.Frame(f)
        row.grid(row=r, column=1, columnspan=2, sticky="w", padx=8, pady=4)
        self.stagger_var = tk.StringVar(value=f"{s.stagger_seconds:g}")
        ttk.Spinbox(row, from_=STAGGER_MIN, to=STAGGER_MAX, increment=0.5, width=6,
                    textvariable=self.stagger_var).pack(side="left")
        ttk.Label(row, text=f"seconds ({STAGGER_MIN:g} to {STAGGER_MAX:g})", style="Dim.TLabel").pack(
            side="left", padx=(8, 0))
        r += 1
        ttk.Label(f, text="Wait for window up to").grid(row=r, column=0, sticky="w", pady=4)
        row = ttk.Frame(f)
        row.grid(row=r, column=1, columnspan=2, sticky="w", padx=8, pady=4)
        self.timeout_var = tk.StringVar(value=f"{s.window_timeout_seconds:g}")
        ttk.Spinbox(row, from_=TIMEOUT_MIN, to=TIMEOUT_MAX, increment=1, width=6,
                    textvariable=self.timeout_var).pack(side="left")
        ttk.Label(row, text="seconds before leaving a window as Chrome opened it",
                  style="Dim.TLabel").pack(side="left", padx=(8, 0))
        r += 1
        ttk.Label(f, text="Start URL").grid(row=r, column=0, sticky="w", pady=4)
        self.url_var = tk.StringVar(value=s.start_url)
        ttk.Entry(f, textvariable=self.url_var).grid(row=r, column=1, columnspan=2, sticky="ew", padx=8, pady=4)
        r += 1
        ttk.Label(f, text="Leave empty to open each profile normally.", style="Faint.TLabel").grid(
            row=r, column=1, columnspan=2, sticky="w", padx=8)
        r += 1
        ttk.Label(f, text="Group buttons").grid(row=r, column=0, sticky="nw", pady=4)
        self.click_var = tk.StringVar(value=s.group_click)
        clicks = ttk.Frame(f)
        clicks.grid(row=r, column=1, columnspan=2, sticky="w", padx=8, pady=4)
        ttk.Radiobutton(clicks, text="Open the group right away", value=CLICK_LAUNCH,
                        variable=self.click_var).pack(anchor="w")
        ttk.Radiobutton(clicks, text="Only select its profiles", value=CLICK_SELECT,
                        variable=self.click_var).pack(anchor="w")
        r += 1

        # Background
        ttk.Separator(f).grid(row=r, column=0, columnspan=3, sticky="ew", pady=12)
        r += 1
        ttk.Label(f, text="Background", style="Title.TLabel").grid(row=r, column=0, columnspan=3, sticky="w", pady=(0, 4))
        r += 1
        ttk.Label(f, text="Show/hide hotkey").grid(row=r, column=0, sticky="w", pady=4)
        self.hotkey_var = tk.StringVar(value=s.hotkey)
        ttk.Entry(f, textvariable=self.hotkey_var, width=18).grid(row=r, column=1, sticky="w", padx=8, pady=4)
        r += 1
        hint = "For example ctrl+alt+p. Leave empty to turn it off."
        if app.hotkey_error:
            hint += f"  Now: {app.hotkey_error}."
        ttk.Label(f, text=hint, style="Faint.TLabel").grid(row=r, column=1, columnspan=2, sticky="w", padx=8)
        r += 1
        self.tray_var = tk.BooleanVar(value=s.tray_icon)
        self.close_var = tk.BooleanVar(value=s.close_to_tray)
        ttk.Checkbutton(f, text="Tray icon with your groups", variable=self.tray_var,
                        command=self._sync_close).grid(row=r, column=1, columnspan=2, sticky="w", padx=8, pady=4)
        r += 1
        self.close_check = ttk.Checkbutton(f, text="Close button hides to the tray instead of quitting",
                                           variable=self.close_var)
        self.close_check.grid(row=r, column=1, columnspan=2, sticky="w", padx=8, pady=4)
        self._sync_close()
        r += 1

        self.error = ttk.Label(f, text="", style="Error.TLabel", wraplength=theme.px(top, 460), justify="left")
        self.error.grid(row=r, column=0, columnspan=3, sticky="w", pady=(10, 0))
        r += 1
        buttons = ttk.Frame(f)
        buttons.grid(row=r, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right")
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=self.save).pack(side="right", padx=(0, 8))
        top.bind("<Escape>", lambda e: self.close())
        top.bind("<Return>", lambda e: self.save())

        center_on(top, app.root)
        top.grab_set()
        self.chrome_entry.focus_set()

    def _sync_close(self) -> None:
        self.close_check.state(["!disabled"] if self.tray_var.get() else ["disabled"])

    def _browse(self) -> None:
        path = filedialog.askopenfilename(parent=self.top, title="Find chrome.exe",
                                          filetypes=[("chrome.exe", "chrome.exe"), ("Programs", "*.exe")])
        if path:
            self.chrome_var.set(str(Path(path)))

    def _update_chrome_hint(self) -> None:
        override = self.chrome_var.get().strip()
        loc = find_chrome(override)
        if override and (loc is None or loc.source != "settings"):
            self.chrome_hint.configure(text="That file doesn't exist." +
                                       (f" Would use {loc.path} instead." if loc else ""), style="Warn.TLabel")
        elif loc:
            self.chrome_hint.configure(text=("Using this path." if override else
                                             f"Empty = detect. Found: {loc.path} ({loc.source})"),
                                       style="Faint.TLabel")
        else:
            self.chrome_hint.configure(text="Chrome was not found. Enter the path to chrome.exe.",
                                       style="Warn.TLabel")

    def _number(self, var: tk.StringVar, lo: float, hi: float, label: str) -> Optional[float]:
        try:
            v = float(var.get().replace(",", "."))
        except ValueError:
            self.error.configure(text=f"{label} must be a number.")
            return None
        if not lo <= v <= hi:
            self.error.configure(text=f"{label} must be between {lo:g} and {hi:g}.")
            return None
        return v

    def save(self) -> None:
        self.error.configure(text="")
        stagger = self._number(self.stagger_var, STAGGER_MIN, STAGGER_MAX, "Delay between profiles")
        if stagger is None:
            return
        timeout = self._number(self.timeout_var, TIMEOUT_MIN, TIMEOUT_MAX, "Wait for window")
        if timeout is None:
            return
        hotkey = self.hotkey_var.get().strip().lower()
        try:
            parse_hotkey(hotkey)
        except HotkeyError as exc:
            self.error.configure(text=f"Hotkey: {exc}")
            return
        chrome = self.chrome_var.get().strip().strip('"')
        if chrome and not Path(chrome).is_file():
            self.error.configure(text="The chrome.exe path doesn't exist. Fix it or leave it empty to detect.")
            return
        url = self.url_var.get().strip()
        new: Settings = replace(self.app.cfg.settings, chrome_path=chrome, window_mode=self.mode_var.get(),
                                stagger_seconds=stagger, window_timeout_seconds=timeout, start_url=url,
                                group_click=self.click_var.get(), hotkey=hotkey, tray_icon=self.tray_var.get(),
                                close_to_tray=self.close_var.get() and self.tray_var.get())
        self.close()
        self.app.apply_settings(new)

    def close(self) -> None:
        try:
            self.top.grab_release()
        finally:
            self.top.destroy()
            self.app.settings_dialog_closed()
