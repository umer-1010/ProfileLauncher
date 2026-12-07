"""Reusable widgets: a checkbox list built on ttk.Treeview, a wrapping button row and a text prompt."""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk
from typing import Callable, Iterable, Optional

from ui import theme


# ----- checkbox images ----------------------------------------------------------
def _seg_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    cx, cy = ax + t * dx, ay + t * dy
    return ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5


def make_checkbox_image(master: tk.Misc, size: int, checked: bool, dim: bool = False) -> tk.PhotoImage:
    """A square checkbox drawn pixel by pixel, so it scales with DPI and needs no image files."""
    img = tk.PhotoImage(master=master, width=size, height=size)
    border = theme.TEXT_FAINT if dim else theme.TEXT_DIM
    fill = (theme.TEXT_FAINT if dim else theme.ACCENT) if checked else theme.SURFACE
    tick = theme.ACCENT_TEXT
    bw = max(1, size // 10)
    thick = max(1.4, size / 7.5)
    pts = ((0.24 * size, 0.52 * size), (0.42 * size, 0.70 * size), (0.77 * size, 0.31 * size))
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            if x < bw or y < bw or x >= size - bw or y >= size - bw:
                c = fill if checked else border
            else:
                c = fill
                if checked:
                    d = min(_seg_dist(x + 0.5, y + 0.5, *pts[0], *pts[1]),
                            _seg_dist(x + 0.5, y + 0.5, *pts[1], *pts[2]))
                    if d <= thick / 2:
                        c = tick
            row.append(c)
        rows.append("{" + " ".join(row) + "}")
    img.put(" ".join(rows))
    return img


def make_swatch(master: tk.Misc, size: int, color: Optional[str]) -> tk.PhotoImage:
    img = tk.PhotoImage(master=master, width=size, height=size)
    if color:
        img.put(color, to=(1, 1, size - 1, size - 1))
    else:
        img.put(theme.BORDER, to=(1, 1, size - 1, size - 1))
        img.put(theme.SURFACE, to=(2, 2, size - 2, size - 2))
    return img


# ----- CheckTree ----------------------------------------------------------------
@dataclass
class Row:
    iid: str           # profile folder (unique)
    name: str          # display text
    detail: str = ""   # right-hand column (folder name)
    dim: bool = False  # e.g. a group member that no longer exists in Chrome


class CheckTree(ttk.Frame):
    """A flat list with a checkbox per row.

    ``toggle_on="row"``: a click anywhere on a row toggles it; Shift-click toggles a
    range. ``toggle_on="box"``: only a click on the box toggles; the rest of the
    row is normal extended selection (Shift/Ctrl-click), for bulk actions.
    Space toggles the focused row (or all selected rows in box mode).
    """

    def __init__(self, master: tk.Misc, *, toggle_on: str = "row", detail_heading: str = "Folder",
                 on_change: Optional[Callable[[], None]] = None,
                 on_activate: Optional[Callable[[str], None]] = None) -> None:
        super().__init__(master)
        self.toggle_on = toggle_on
        self.on_change = on_change
        self.on_activate = on_activate
        self.rows: list[Row] = []
        self.checked: set[str] = set()
        self._filter = ""
        self._anchor: Optional[str] = None
        self._last_click_toggled: Optional[str] = None

        size = max(14, int(round(15 * float(self.tk.call("tk", "scaling")) / 1.333)))
        self._img = {
            (False, False): make_checkbox_image(self, size, False),
            (True, False): make_checkbox_image(self, size, True),
            (False, True): make_checkbox_image(self, size, False, dim=True),
            (True, True): make_checkbox_image(self, size, True, dim=True),
        }
        self.tree = ttk.Treeview(self, columns=("detail",), show="tree",
                                 selectmode="extended" if toggle_on == "box" else "browse")
        self.tree.column("#0", stretch=True, minwidth=theme.px(self, 160))
        self.tree.column("detail", width=theme.px(self, 96), minwidth=theme.px(self, 60), stretch=False,
                         anchor="e")
        self.tree.heading("detail", text=detail_heading)
        self.tree.tag_configure("dim", foreground=theme.TEXT_FAINT)
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.scroll.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<space>", self._on_space)
        self.tree.bind("<FocusIn>", self._on_focus_in)

    # -- data --
    def set_rows(self, rows: Iterable[Row]) -> None:
        self.rows = list(rows)
        self._render()

    def set_checked(self, iids: Iterable[str], notify: bool = False) -> None:
        self.checked = set(iids)
        self._refresh_images()
        if notify:
            self._changed()

    def set_filter(self, text: str) -> None:
        self._filter = text.strip().casefold()
        self._render()

    def visible_iids(self) -> list[str]:
        return list(self.tree.get_children())

    def selected_iids(self) -> list[str]:
        return list(self.tree.selection())

    def checked_in_order(self) -> list[str]:
        return [r.iid for r in self.rows if r.iid in self.checked]

    def set_many(self, iids: Iterable[str], value: bool) -> None:
        iids = list(iids)
        if value:
            self.checked.update(iids)
        else:
            self.checked.difference_update(iids)
        self._refresh_images(iids)
        self._changed()

    def toggle(self, iid: str) -> None:
        self.set_many([iid], iid not in self.checked)

    def invert(self, iids: Iterable[str]) -> None:
        iids = list(iids)
        self.checked.symmetric_difference_update(iids)
        self._refresh_images(iids)
        self._changed()

    def focus_row(self, iid: str) -> None:
        if self.tree.exists(iid):
            self.tree.focus(iid)
            self.tree.selection_set(iid)
            self.tree.see(iid)

    # -- rendering --
    def _matches(self, row: Row) -> bool:
        return not self._filter or self._filter in row.name.casefold() or self._filter in row.detail.casefold()

    def _render(self) -> None:
        focus = self.tree.focus()
        selection = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for row in self.rows:
            if not self._matches(row):
                continue
            self.tree.insert("", "end", iid=row.iid, text=f"  {row.name}", values=(row.detail,),
                             image=self._img[(row.iid in self.checked, row.dim)],
                             tags=("dim",) if row.dim else ())
        keep = [i for i in selection if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)
        if focus and self.tree.exists(focus):
            self.tree.focus(focus)

    def _refresh_images(self, iids: Optional[Iterable[str]] = None) -> None:
        dim = {r.iid: r.dim for r in self.rows}
        for iid in (self.tree.get_children() if iids is None else iids):
            if self.tree.exists(iid):
                self.tree.item(iid, image=self._img[(iid in self.checked, dim.get(iid, False))])

    def _changed(self) -> None:
        if self.on_change:
            self.on_change()

    # -- events --
    def _on_focus_in(self, _event=None) -> None:
        if not self.tree.focus():
            kids = self.tree.get_children()
            if kids:
                self.tree.focus(kids[0])
                if self.toggle_on == "row":
                    self.tree.selection_set(kids[0])

    def _on_box(self, event) -> bool:
        return "image" in str(self.tree.identify_element(event.x, event.y))

    def _on_click(self, event):
        iid = self.tree.identify_row(event.y)
        self._last_click_toggled = None
        if not iid:
            return None
        shift = bool(event.state & 0x0001)
        if self.toggle_on == "box":
            if self._on_box(event):
                self.toggle(iid)
                self._last_click_toggled = iid
                self.tree.focus(iid)
                self.tree.focus_set()
                return "break"   # don't change the selection when clicking a box
            return None
        # row mode
        self.tree.focus_set()
        if shift and self._anchor and self.tree.exists(self._anchor):
            kids = list(self.tree.get_children())
            a, b = kids.index(self._anchor), kids.index(iid)
            lo, hi = min(a, b), max(a, b)
            self.set_many(kids[lo:hi + 1], self._anchor in self.checked)
        else:
            self.toggle(iid)
            self._anchor = iid
            self._last_click_toggled = iid
        self.focus_row(iid)
        return "break"

    def _on_double(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return "break"
        if self.toggle_on == "box" and self._on_box(event):
            self.toggle(iid)   # second click on the box: treat as another toggle
            return "break"
        if self._last_click_toggled == iid:
            self.toggle(iid)   # undo the first click's toggle
        if self.on_activate:
            self.on_activate(iid)
        return "break"

    def _on_space(self, _event):
        if self.toggle_on == "box":
            sel = self.selected_iids() or ([self.tree.focus()] if self.tree.focus() else [])
            if sel:
                self.set_many(sel, not all(i in self.checked for i in sel))
        else:
            iid = self.tree.focus()
            if iid:
                self.toggle(iid)
                self._anchor = iid
        return "break"


# ----- WrapFrame ----------------------------------------------------------------
class WrapFrame(tk.Frame):
    """Lays its children out left to right, wrapping onto new rows as the width shrinks."""

    def __init__(self, master: tk.Misc, gap: int = 6, **kw) -> None:
        super().__init__(master, bg=theme.BG, highlightthickness=0, **kw)
        self.gap = gap
        self.items: list[tk.Widget] = []
        self._pending = False
        self.bind("<Configure>", lambda e: self._schedule())

    def set_items(self, widgets: list[tk.Widget]) -> None:
        for w in self.items:
            if w not in widgets:
                w.destroy()
        self.items = widgets
        self._schedule()

    def _schedule(self) -> None:
        if not self._pending:
            self._pending = True
            self.after_idle(self._layout)

    def _layout(self) -> None:
        self._pending = False
        width = max(self.winfo_width(), 1)
        x = y = row_h = 0
        for w in self.items:
            rw, rh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x > 0 and x + rw > width:
                x, y, row_h = 0, y + row_h + self.gap, 0
            w.place(x=x, y=y)
            x += rw + self.gap
            row_h = max(row_h, rh)
        height = y + row_h if self.items else 1
        if int(self.cget("height")) != height:
            self.configure(height=height)


# ----- prompts ------------------------------------------------------------------
def ask_string(parent: tk.Misc, title: str, label: str, initial: str = "",
               validate: Optional[Callable[[str], Optional[str]]] = None) -> Optional[str]:
    """Themed modal text prompt. ``validate`` returns an error message or None."""
    top = tk.Toplevel(parent, bg=theme.BG)
    top.title(title)
    top.transient(parent.winfo_toplevel())
    top.resizable(False, False)
    result: dict[str, Optional[str]] = {"value": None}

    frame = ttk.Frame(top, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=label).pack(anchor="w")
    var = tk.StringVar(value=initial)
    entry = ttk.Entry(frame, textvariable=var, width=36)
    entry.pack(fill="x", pady=(6, 4))
    error = ttk.Label(frame, text="", style="Error.TLabel")
    error.pack(anchor="w")
    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=(10, 0))

    def ok(_e=None):
        value = var.get().strip()
        msg = validate(value) if validate else None
        if msg:
            error.configure(text=msg)
            entry.focus_set()
            return
        result["value"] = value
        top.destroy()

    ttk.Button(buttons, text="Cancel", command=top.destroy).pack(side="right")
    ttk.Button(buttons, text="OK", style="Accent.TButton", command=ok).pack(side="right", padx=(0, 8))
    top.bind("<Return>", ok)
    top.bind("<Escape>", lambda e: top.destroy())
    center_on(top, parent)
    entry.focus_set()
    entry.select_range(0, "end")
    top.grab_set()
    top.wait_window()
    return result["value"]


def center_on(top: tk.Toplevel, parent: tk.Misc) -> None:
    top.update_idletasks()
    p = parent.winfo_toplevel()
    x = p.winfo_rootx() + (p.winfo_width() - top.winfo_reqwidth()) // 2
    y = p.winfo_rooty() + (p.winfo_height() - top.winfo_reqheight()) // 3
    top.geometry(f"+{max(0, x)}+{max(0, y)}")


class Tooltip:
    """Small hover/focus tooltip."""

    def __init__(self, widget: tk.Widget, text: str) -> None:
        self.widget, self.text = widget, text
        self.tip: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<FocusIn>", self.show, add="+")
        widget.bind("<FocusOut>", self.hide, add="+")
        widget.bind("<Destroy>", self.hide, add="+")

    def show(self, _e=None) -> None:
        if self.tip or not self.text:
            return
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        tk.Label(self.tip, text=self.text, bg=theme.SURFACE_HI, fg=theme.TEXT, padx=8, pady=4,
                 justify="left", wraplength=theme.px(self.widget, 360)).pack()
        x = self.widget.winfo_rootx()
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip.wm_geometry(f"+{x}+{y}")

    def hide(self, _e=None) -> None:
        if self.tip:
            self.tip.destroy()
            self.tip = None
