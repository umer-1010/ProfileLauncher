"""Main window: group buttons, search, the profile checklist, launch controls and progress."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Optional, Sequence

from groups import Group, missing_counts, ungrouped
from profiles import Profile
from ui import theme
from ui.widgets import CheckTree, Row, Tooltip, WrapFrame

if TYPE_CHECKING:
    from app import App


class MainWindow:
    def __init__(self, root: tk.Tk, app: "App") -> None:
        self.root = root
        self.app = app
        self._launching = False

        root.title("ProfileLauncher")
        root.minsize(theme.px(root, 420), theme.px(root, 440))

        outer = ttk.Frame(root, padding=(12, 10, 12, 10))
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)

        # -- top: groups + tools --
        top = ttk.Frame(outer)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(0, weight=1)
        self.group_bar = WrapFrame(top, gap=6)
        self.group_bar.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.no_groups_label = ttk.Label(top, text="No groups yet. Use Manage groups to create some.",
                                         style="Faint.TLabel")
        tools = ttk.Frame(top)
        tools.grid(row=0, column=1, sticky="ne")
        self.manage_btn = ttk.Button(tools, text="Manage groups", style="Small.TButton",
                                     command=app.open_groups_dialog)
        self.manage_btn.pack(side="left")
        self.settings_btn = ttk.Button(tools, text="Settings", style="Small.TButton", command=app.open_settings)
        self.settings_btn.pack(side="left", padx=(6, 0))

        # -- banner (new ungrouped profiles, config warnings) --
        self.banner = ttk.Frame(outer, style="Banner.TFrame", padding=(10, 6))
        self.banner.columnconfigure(0, weight=1)
        self.banner_label = ttk.Label(self.banner, text="", style="Banner.TLabel", wraplength=theme.px(root, 460))
        self.banner_label.grid(row=0, column=0, sticky="w")
        ttk.Button(self.banner, text="Dismiss", style="Banner.TButton",
                   command=self.hide_banner).grid(row=0, column=1, padx=(8, 0))

        # -- search row --
        search_row = ttk.Frame(outer)
        search_row.grid(row=2, column=0, sticky="ew", pady=(10, 6))
        search_row.columnconfigure(1, weight=1)
        ttk.Label(search_row, text="Search").grid(row=0, column=0, padx=(0, 8))
        self.search_var = tk.StringVar()
        self.search = ttk.Entry(search_row, textvariable=self.search_var)
        self.search.grid(row=0, column=1, sticky="ew")
        self.search_var.trace_add("write", lambda *_: self._on_search())
        self.refresh_btn = ttk.Button(search_row, text="Refresh", style="Small.TButton",
                                      command=app.refresh_profiles)
        self.refresh_btn.grid(row=0, column=2, padx=(8, 0))
        Tooltip(self.refresh_btn, "Re-read Chrome's profile list (F5)")

        # -- list --
        self.list = CheckTree(outer, toggle_on="row", on_change=self._on_check_change,
                              on_activate=self._on_activate)
        self.list.grid(row=3, column=0, sticky="nsew")
        outer.rowconfigure(3, weight=1)
        self.count_label = ttk.Label(outer, text="", style="Dim.TLabel")
        self.count_label.grid(row=4, column=0, sticky="e", pady=(4, 0))

        # -- action row --
        actions = ttk.Frame(outer)
        actions.grid(row=5, column=0, sticky="ew", pady=(4, 0))
        self.open_btn = ttk.Button(actions, text="Open selected", style="Accent.TButton",
                                   command=self._open_selected)
        self.open_btn.pack(side="left")
        for text, cmd in (("Select all", self._select_all), ("Clear", self._clear), ("Invert", self._invert)):
            ttk.Button(actions, text=text, style="Small.TButton", command=cmd).pack(side="left", padx=(6, 0))

        # -- progress (only while launching) --
        self.progress = ttk.Frame(outer)
        self.progress.columnconfigure(0, weight=1)
        self.progress_label = ttk.Label(self.progress, text="")
        self.progress_label.grid(row=0, column=0, sticky="w")
        self.progress_bar = ttk.Progressbar(self.progress, mode="determinate")
        self.progress_bar.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.cancel_btn = ttk.Button(self.progress, text="Cancel", style="Small.TButton",
                                     command=app.cancel_launch)
        self.cancel_btn.grid(row=0, column=1, rowspan=2, padx=(10, 0), sticky="e")

        # -- status --
        self.status = ttk.Label(outer, text="", style="Dim.TLabel", wraplength=theme.px(root, 460), justify="left")
        self.status.grid(row=7, column=0, sticky="ew", pady=(8, 0))
        outer.bind("<Configure>", self._on_resize)

        # -- keys --
        root.bind("<Control-f>", lambda e: self._focus_search())
        root.bind("<F5>", lambda e: app.refresh_profiles())
        root.bind("<Control-Return>", lambda e: self._open_selected())
        self.list.tree.bind("<Return>", lambda e: (self._open_selected(), "break")[1])
        self.list.tree.bind("<Control-a>", lambda e: (self._select_all(), "break")[1])
        self.search.bind("<Escape>", lambda e: self.search_var.set(""))
        self.search.bind("<Down>", lambda e: (self.list.tree.focus_set(), self.list._on_focus_in(), "break")[2])
        self.search.bind("<Return>", lambda e: self._open_selected())

    # ------------------------------------------------------------------ render
    def render_profiles(self, profiles: Sequence[Profile], groups: Sequence[Group]) -> None:
        self.list.set_rows(Row(p.folder, p.name, p.folder) for p in profiles)
        self.render_groups(profiles, groups)
        self._update_count()

    def render_groups(self, profiles: Sequence[Profile], groups: Sequence[Group]) -> None:
        known = [p.folder for p in profiles]
        missing = missing_counts(groups, known)
        buttons: list[tk.Widget] = []
        for g in groups:
            buttons.append(self._group_button(g, len(g.profiles) - missing[g.id], missing[g.id]))
        loose = ungrouped(profiles, groups) if groups else []
        if loose:
            b = tk.Button(self.group_bar, text=f"Ungrouped  {len(loose)}", bg=theme.BG, fg=theme.TEXT_DIM,
                          activebackground=theme.SURFACE_HI, activeforeground=theme.TEXT, relief="solid",
                          bd=1, padx=10, pady=3, cursor="hand2", highlightthickness=2,
                          highlightbackground=theme.BG, highlightcolor=theme.ACCENT, takefocus=True,
                          command=lambda: self.select_folders([p.folder for p in loose], replace=True))
            Tooltip(b, "Select the profiles that are in no group (never opens them by itself)")
            buttons.append(b)
        self.group_bar.set_items(buttons)
        if groups:
            self.no_groups_label.grid_remove()
            self.group_bar.grid()
        else:
            self.group_bar.grid_remove()
            self.no_groups_label.grid(row=0, column=0, sticky="w")

    def _group_button(self, g: Group, present: int, missing: int) -> tk.Button:
        bg = g.color or theme.SURFACE_HI
        fg = theme.text_on(g.color) if g.color else theme.TEXT
        label = f"{g.name}  {present}" + (f"  (+{missing} missing)" if missing else "")
        b = tk.Button(self.group_bar, text=label, bg=bg, fg=fg, activebackground=theme.shade(bg, 1.18),
                      activeforeground=fg, relief="flat", bd=0, padx=12, pady=4, cursor="hand2",
                      font=(theme.FONT_FAMILY, 10, "bold"), highlightthickness=2,
                      highlightbackground=theme.BG, highlightcolor=theme.TEXT, takefocus=True,
                      command=lambda gid=g.id: self.app.on_group(gid, "default"))
        b.bind("<Button-3>", lambda e, gid=g.id: self._group_menu(e, gid))
        b.bind("<Shift-F10>", lambda e, gid=g.id: self._group_menu(e, gid))
        b.bind("<App>", lambda e, gid=g.id: self._group_menu(e, gid))
        action = "Opens" if self.app.cfg.settings.group_click == "launch" else "Selects"
        tip = f"{action} the {present} profiles in {g.name}. Right-click for more."
        if missing:
            tip += f" {missing} member(s) no longer exist in Chrome; fix that in Manage groups."
        Tooltip(b, tip)
        return b

    def _group_menu(self, event, gid: str) -> str:
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label="Open all now", command=lambda: self.app.on_group(gid, "launch"))
        menu.add_command(label="Select only these", command=lambda: self.app.on_group(gid, "select"))
        menu.add_command(label="Add to selection", command=lambda: self.app.on_group(gid, "add"))
        menu.add_separator()
        menu.add_command(label="Manage groups...", command=lambda: self.app.open_groups_dialog(gid))
        w = event.widget
        x = event.x_root if event.x_root > 0 else w.winfo_rootx() + 10
        y = event.y_root if event.y_root > 0 else w.winfo_rooty() + w.winfo_height()
        menu.tk_popup(x, y)
        return "break"

    # ------------------------------------------------------------------ selection
    def checked_folders(self) -> list[str]:
        return self.list.checked_in_order()

    def set_checked(self, folders: Sequence[str]) -> None:
        self.list.set_checked(folders)
        self._update_count()

    def select_folders(self, folders: Sequence[str], replace: bool) -> None:
        if replace:
            self.list.set_checked(folders, notify=True)
        else:
            self.list.set_many(folders, True)
        first = next((f for f in self.list.visible_iids() if f in set(folders)), None)
        if first:
            self.list.tree.see(first)

    def _on_check_change(self) -> None:
        self._update_count()
        self.app.selection_changed(self.checked_folders())

    def _update_count(self) -> None:
        total = len(self.list.rows)
        checked = len(self.list.checked & {r.iid for r in self.list.rows})
        shown = len(self.list.visible_iids())
        text = f"{checked} of {total} selected"
        if shown != total:
            hidden_checked = checked - len([i for i in self.list.visible_iids() if i in self.list.checked])
            text = f"{shown} shown, {checked} selected" + (f" ({hidden_checked} hidden)" if hidden_checked else "")
        self.count_label.configure(text=text)
        self.open_btn.configure(text=f"Open selected ({checked})" if checked else "Open selected")
        self._sync_open_state()

    def _sync_open_state(self) -> None:
        state = "disabled" if self._launching or not self.list.checked else "normal"
        self.open_btn.state(["disabled"] if state == "disabled" else ["!disabled"])

    def _on_search(self) -> None:
        self.list.set_filter(self.search_var.get())
        self._update_count()

    def _focus_search(self) -> None:
        self.search.focus_set()
        self.search.select_range(0, "end")

    def _select_all(self) -> None:
        self.list.set_many(self.list.visible_iids(), True)

    def _clear(self) -> None:
        self.list.set_many(self.list.visible_iids(), False)

    def _invert(self) -> None:
        self.list.invert(self.list.visible_iids())

    def _open_selected(self) -> None:
        if self._launching:
            return
        self.app.launch_folders(self.checked_folders())

    def _on_activate(self, folder: str) -> None:
        if not self._launching:
            self.app.launch_folders([folder])

    # ------------------------------------------------------------------ banner / status / progress
    def show_banner(self, text: str) -> None:
        self.banner_label.configure(text=text)
        self.banner.grid(row=1, column=0, sticky="ew", pady=(8, 0))

    def hide_banner(self) -> None:
        self.banner.grid_remove()

    def set_status(self, text: str, kind: str = "dim") -> None:
        style = {"dim": "Dim.TLabel", "ok": "Ok.TLabel", "warn": "Warn.TLabel", "error": "Error.TLabel"}[kind]
        self.status.configure(text=text, style=style)

    def set_launching(self, launching: bool, total: int = 0) -> None:
        self._launching = launching
        if launching:
            self.progress_bar.configure(maximum=max(1, total), value=0)
            self.progress_label.configure(text="Starting...")
            self.cancel_btn.state(["!disabled"])
            self.progress.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        else:
            self.progress.grid_remove()
        self._sync_open_state()

    def set_progress(self, index: int, total: int, name: str) -> None:
        self.progress_bar.configure(maximum=max(1, total), value=index - 1)
        self.progress_label.configure(text=f"Opening {index}/{total}: {name}...")

    def set_cancelling(self) -> None:
        self.cancel_btn.state(["disabled"])
        self.progress_label.configure(text="Cancelling...")

    def _on_resize(self, event) -> None:
        wrap = max(theme.px(self.root, 200), event.width - theme.px(self.root, 30))
        self.status.configure(wraplength=wrap)
        self.banner_label.configure(wraplength=wrap - theme.px(self.root, 120))

    def focus_list(self) -> None:
        self.list.tree.focus_set()
        self.list._on_focus_in()
