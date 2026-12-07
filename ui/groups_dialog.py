"""Manage groups: create, rename, delete, reorder, colour, and pick member profiles.

Every change is saved right away (atomically, with a .bak of the previous file).
"""
from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser, messagebox, ttk
from typing import TYPE_CHECKING, Optional

from groups import GroupBook, GroupError, ungrouped
from ui import theme
from ui.widgets import CheckTree, Row, ask_string, center_on, make_swatch

if TYPE_CHECKING:
    from app import App

SHOW_ALL = "All profiles"
SHOW_MEMBERS = "Members only"
SHOW_UNGROUPED = "In no group"


class GroupsDialog:
    def __init__(self, app: "App", select_id: Optional[str] = None) -> None:
        self.app = app
        self.book = GroupBook(app.cfg.groups)
        self.current: Optional[str] = None
        self._swatches: dict[str, tk.PhotoImage] = {}

        top = self.top = tk.Toplevel(app.root, bg=theme.BG)
        top.title("Manage groups")
        top.transient(app.root)
        top.minsize(theme.px(top, 760), theme.px(top, 500))
        top.geometry(f"{theme.px(top, 860)}x{theme.px(top, 580)}")
        top.protocol("WM_DELETE_WINDOW", self.close)

        outer = ttk.Frame(top, padding=14)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(0, weight=1)

        # ---- left: groups ----
        left = ttk.Frame(outer)
        left.grid(row=0, column=0, sticky="nsw", padx=(0, 14))
        left.rowconfigure(1, weight=1)
        ttk.Label(left, text="Groups", style="Title.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self.group_tree = ttk.Treeview(left, show="tree", selectmode="browse", height=12)
        self.group_tree.column("#0", width=theme.px(top, 230))
        self.group_tree.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=(6, 8))
        self.group_tree.bind("<<TreeviewSelect>>", lambda e: self._on_group_select())
        self.group_tree.bind("<F2>", lambda e: self.rename())
        self.group_tree.bind("<Delete>", lambda e: self.delete())
        self.group_tree.bind("<Alt-Up>", lambda e: (self.move(-1), "break")[1])
        self.group_tree.bind("<Alt-Down>", lambda e: (self.move(1), "break")[1])
        self.group_tree.bind("<Double-1>", lambda e: self.rename())

        def btn(text, cmd, r, c):
            b = ttk.Button(left, text=text, style="Small.TButton", command=cmd)
            b.grid(row=r, column=c, sticky="ew", padx=(0 if c == 0 else 4, 0), pady=(0, 4))
            return b

        self.new_btn = btn("New", self.new, 2, 0)
        self.rename_btn = btn("Rename", self.rename, 2, 1)
        self.delete_btn = btn("Delete", self.delete, 2, 2)
        self.up_btn = btn("Move up", lambda: self.move(-1), 3, 0)
        self.down_btn = btn("Move down", lambda: self.move(1), 3, 1)
        self.color_btn = btn("Color", self.pick_color, 3, 2)
        self.ungrouped_label = ttk.Label(left, text="", style="Faint.TLabel", wraplength=theme.px(top, 230), justify="left")
        self.ungrouped_label.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(left, text="F2 rename, Del delete, Alt+Up/Down reorder", style="Faint.TLabel",
                  wraplength=theme.px(top, 230)).grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))

        # ---- right: members ----
        right = ttk.Frame(outer)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(1, weight=1)
        right.rowconfigure(2, weight=1)
        self.members_title = ttk.Label(right, text="", style="Title.TLabel")
        self.members_title.grid(row=0, column=0, columnspan=4, sticky="w")

        ttk.Label(right, text="Search").grid(row=1, column=0, sticky="w", pady=(6, 6))
        self.search_var = tk.StringVar()
        self.search = ttk.Entry(right, textvariable=self.search_var, width=18)
        self.search.grid(row=1, column=1, sticky="ew", padx=(8, 8), pady=(6, 6))
        self.search_var.trace_add("write", lambda *_: self.members.set_filter(self.search_var.get()))
        ttk.Label(right, text="Show").grid(row=1, column=2, sticky="e")
        self.show_var = tk.StringVar(value=SHOW_ALL)
        self.show = ttk.Combobox(right, textvariable=self.show_var, state="readonly", width=14,
                                 values=(SHOW_ALL, SHOW_MEMBERS, SHOW_UNGROUPED))
        self.show.grid(row=1, column=3, sticky="e", padx=(6, 0))
        self.show.bind("<<ComboboxSelected>>", lambda e: self._fill_members())

        self.members = CheckTree(right, toggle_on="box", on_change=self._on_members_changed)
        self.members.grid(row=2, column=0, columnspan=4, sticky="nsew")

        bulk = ttk.Frame(right)
        bulk.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(8, 0))
        self.add_btn = ttk.Button(bulk, text="Add highlighted", style="Small.TButton",
                                  command=lambda: self._bulk(True))
        self.add_btn.pack(side="left")
        self.remove_btn = ttk.Button(bulk, text="Remove highlighted", style="Small.TButton",
                                     command=lambda: self._bulk(False))
        self.remove_btn.pack(side="left", padx=(6, 0))
        self.missing_btn = ttk.Button(bulk, text="Remove missing", style="Small.TButton",
                                      command=self.remove_missing)
        self.missing_btn.pack(side="left", padx=(6, 0))
        self.member_count = ttk.Label(bulk, text="", style="Dim.TLabel")
        self.member_count.pack(side="right")
        ttk.Label(right, text=("Click a box to add or remove one profile. Shift-click or Ctrl-click rows "
                               "to highlight several, then Add or Remove highlighted (or press Space)."),
                  style="Faint.TLabel", wraplength=theme.px(top, 470), justify="left").grid(
            row=4, column=0, columnspan=4, sticky="w", pady=(6, 0))

        # ---- bottom ----
        bottom = ttk.Frame(outer)
        bottom.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Label(bottom, text="Changes are saved as you make them.", style="Faint.TLabel").pack(side="left")
        ttk.Button(bottom, text="Close", style="Accent.TButton", command=self.close).pack(side="right")
        top.bind("<Escape>", lambda e: self.close())

        self._fill_groups(select_id)
        center_on(top, app.root)
        top.grab_set()
        (self.group_tree if self.book.groups else self.new_btn).focus_set()

    # ------------------------------------------------------------------ helpers
    def _known(self) -> list[str]:
        return [p.folder for p in self.app.profiles]

    def _save(self) -> None:
        self.app.groups_changed()

    def _swatch(self, color: Optional[str]) -> tk.PhotoImage:
        key = color or ""
        if key not in self._swatches:
            size = max(12, int(round(14 * float(self.top.tk.call("tk", "scaling")) / 1.333)))
            self._swatches[key] = make_swatch(self.top, size, color)
        return self._swatches[key]

    def _fill_groups(self, select_id: Optional[str] = None) -> None:
        known = set(self._known())
        self.group_tree.delete(*self.group_tree.get_children())
        for g in self.book.groups:
            present = sum(1 for f in g.profiles if f in known)
            missing = len(g.profiles) - present
            text = f"  {g.name}   {present}" + (f"  (+{missing} missing)" if missing else "")
            self.group_tree.insert("", "end", iid=g.id, text=text, image=self._swatch(g.color))
        loose = len(ungrouped(self.app.profiles, self.book.groups))
        self.ungrouped_label.configure(
            text=f"{loose} profile(s) are in no group." if loose else "Every profile is in at least one group.")
        target = select_id if select_id and self.group_tree.exists(select_id) else self.current
        if not (target and self.group_tree.exists(target)):
            kids = self.group_tree.get_children()
            target = kids[0] if kids else None
        if target:
            self.group_tree.selection_set(target)
            self.group_tree.focus(target)
            self.group_tree.see(target)
        self.current = target
        self._fill_members()

    def _on_group_select(self) -> None:
        sel = self.group_tree.selection()
        new = sel[0] if sel else None
        if new != self.current:
            self.current = new
            self._fill_members()

    def _fill_members(self) -> None:
        has = self.current is not None
        for b in (self.rename_btn, self.delete_btn, self.up_btn, self.down_btn, self.color_btn,
                  self.add_btn, self.remove_btn):
            b.state(["!disabled"] if has else ["disabled"])
        if not has:
            self.members_title.configure(text="Create a group to start")
            self.members.set_rows([])
            self.members.set_checked([])
            self.missing_btn.state(["disabled"])
            self.member_count.configure(text="")
            return
        group = self.book.get(self.current)
        self.members_title.configure(text=f"Profiles in “{group.name}”")
        known = set(self._known())
        members = set(group.profiles)
        show = self.show_var.get()
        if show == SHOW_UNGROUPED:
            loose = {p.folder for p in ungrouped(self.app.profiles, self.book.groups)}
            rows = [Row(p.folder, p.name, p.folder) for p in self.app.profiles if p.folder in loose]
        else:
            rows = [Row(p.folder, p.name, p.folder) for p in self.app.profiles
                    if show == SHOW_ALL or p.folder in members]
        missing = [f for f in group.profiles if f not in known]
        rows += [Row(f, f"{f} (no longer in Chrome)", "missing", dim=True) for f in missing]
        self.members.set_rows(rows)
        self.members.set_filter(self.search_var.get())
        self.members.set_checked(members)
        self.missing_btn.configure(text=f"Remove missing ({len(missing)})" if missing else "Remove missing")
        self.missing_btn.state(["!disabled"] if missing else ["disabled"])
        self._update_member_count()

    def _update_member_count(self) -> None:
        if self.current:
            group = self.book.get(self.current)
            self.member_count.configure(text=f"{len(group.profiles)} in group")

    # ------------------------------------------------------------------ membership
    def _on_members_changed(self) -> None:
        if not self.current:
            return
        group = self.book.get(self.current)
        visible_rows = {r.iid for r in self.members.rows}
        checked = self.members.checked
        # Only listed rows can change; members not listed (e.g. under "In no group") are kept.
        keep = [f for f in group.profiles if f in checked or f not in visible_rows]
        added = [r.iid for r in self.members.rows if r.iid in checked and r.iid not in group.profiles]
        group.profiles = keep + added
        self._save()
        self._refresh_counts()   # rows stay put so an accidental uncheck can be undone in place

    def _refresh_counts(self) -> None:
        known = set(self._known())
        for g in self.book.groups:
            if self.group_tree.exists(g.id):
                present = sum(1 for f in g.profiles if f in known)
                missing = len(g.profiles) - present
                self.group_tree.item(g.id, text=f"  {g.name}   {present}" +
                                     (f"  (+{missing} missing)" if missing else ""))
        loose = len(ungrouped(self.app.profiles, self.book.groups))
        self.ungrouped_label.configure(
            text=f"{loose} profile(s) are in no group." if loose else "Every profile is in at least one group.")
        self._update_member_count()

    def _bulk(self, value: bool) -> None:
        sel = self.members.selected_iids()
        if not sel:
            messagebox.showinfo("Manage groups", "Highlight some rows first (Shift-click or Ctrl-click).",
                                parent=self.top)
            return
        self.members.set_many(sel, value)

    def remove_missing(self) -> None:
        if not self.current:
            return
        group = self.book.get(self.current)
        missing = [f for f in group.profiles if f not in set(self._known())]
        if not missing:
            return
        names = ", ".join(missing[:8]) + (" ..." if len(missing) > 8 else "")
        if not messagebox.askyesno("Remove missing profiles",
                                   f"Remove {len(missing)} profile(s) that no longer exist in Chrome from "
                                   f"“{group.name}”?\n\n{names}", parent=self.top):
            return
        self.book.remove_missing(self.current, self._known())
        self._save()
        self._fill_groups(self.current)

    # ------------------------------------------------------------------ group edits
    def _name_error(self, ignore_id: Optional[str] = None):
        def check(name: str) -> Optional[str]:
            try:
                self.book._check_name(name, ignore_id)
            except GroupError as exc:
                return str(exc)
            return None
        return check

    def new(self) -> None:
        name = ask_string(self.top, "New group", "Group name", validate=self._name_error())
        if name is None:
            return
        group = self.book.create(name)
        self._save()
        self._fill_groups(group.id)
        self.group_tree.focus_set()

    def rename(self) -> None:
        if not self.current:
            return
        group = self.book.get(self.current)
        name = ask_string(self.top, "Rename group", "Group name", initial=group.name,
                          validate=self._name_error(group.id))
        if name is None or name == group.name:
            return
        self.book.rename(group.id, name)
        self._save()
        self._fill_groups(group.id)

    def delete(self) -> None:
        if not self.current:
            return
        group = self.book.get(self.current)
        if not messagebox.askyesno("Delete group", f"Delete the group “{group.name}”?\n\n"
                                   "The profiles stay in Chrome; only the group goes away.", parent=self.top):
            return
        idx = self.book.index(group.id)
        self.book.delete(group.id)
        self._save()
        self.current = None
        nxt = self.book.groups[min(idx, len(self.book.groups) - 1)].id if self.book.groups else None
        self._fill_groups(nxt)

    def move(self, delta: int) -> None:
        if not self.current:
            return
        self.book.move(self.current, delta)
        self._save()
        self._fill_groups(self.current)
        self.group_tree.focus_set()

    def pick_color(self) -> None:
        if not self.current:
            return
        menu = tk.Menu(self.top, tearoff=False)
        for label, color in theme.GROUP_COLORS:
            menu.add_command(label=f"  {label}", image=self._swatch(color), compound="left",
                             command=lambda c=color: self._set_color(c))
        menu.add_separator()
        menu.add_command(label="Custom...", command=self._custom_color)
        menu.add_command(label="No color", command=lambda: self._set_color(None))
        b = self.color_btn
        menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _custom_color(self) -> None:
        group = self.book.get(self.current)
        _, hex_color = colorchooser.askcolor(color=group.color or theme.ACCENT, parent=self.top,
                                             title=f"Color for {group.name}")
        if hex_color:
            self._set_color(hex_color)

    def _set_color(self, color: Optional[str]) -> None:
        self.book.set_color(self.current, color)
        self._save()
        self._fill_groups(self.current)

    def close(self) -> None:
        try:
            self.top.grab_release()
        finally:
            self.top.destroy()
            self.app.groups_dialog_closed()
