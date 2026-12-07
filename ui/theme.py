"""Dark theme: colours, fonts and the ttk style setup shared by every window."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Optional

BG = "#15171c"
SURFACE = "#1e2128"
SURFACE_HI = "#2a2e37"
BORDER = "#4a5060"        # 3:1+ against BG and SURFACE for control borders
TEXT = "#e8eaef"
TEXT_DIM = "#a3abba"      # 7.9:1 on BG
TEXT_FAINT = "#868e9d"    # 5.2:1 on BG, used for hints and missing profiles
ACCENT = "#5aa9ff"
ACCENT_HI = "#7dbcff"
ACCENT_TEXT = "#0b1422"
SELECT_BG = "#2d4a6e"
OK = "#5fd38d"
WARN = "#ffbd5a"
DANGER = "#ff7676"
BANNER_BG = "#2f2814"

FONT_FAMILY = "Segoe UI"

GROUP_COLORS = [  # presets offered in the groups dialog
    ("Blue", "#3d8bfd"), ("Teal", "#20b2aa"), ("Green", "#3fae5a"), ("Amber", "#e0a020"),
    ("Orange", "#f07a2a"), ("Red", "#e5484d"), ("Pink", "#d6409f"), ("Purple", "#8e5cf0"),
    ("Slate", "#6b7385"),
]


def text_on(color: Optional[str]) -> str:
    """Black or white text, whichever contrasts more with ``color``."""
    if not color:
        return TEXT
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
    return "#000000" if (lum + 0.05) / 0.05 > 1.05 / (lum + 0.05) else "#ffffff"


def shade(color: str, factor: float) -> str:
    """Lighten (factor > 1) or darken (factor < 1) a hex colour."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    if factor >= 1:
        r, g, b = (int(c + (255 - c) * (factor - 1)) for c in (r, g, b))
    else:
        r, g, b = (int(c * factor) for c in (r, g, b))
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def px(widget: tk.Misc, n: float) -> int:
    """Scale a 96-DPI pixel size to the display's DPI (Tk measures geometry in real pixels)."""
    return int(round(n * float(widget.tk.call("tk", "scaling")) / (96 / 72)))


def fonts(root: tk.Misc) -> dict[str, tuple]:
    return {
        "base": (FONT_FAMILY, 10),
        "small": (FONT_FAMILY, 9),
        "bold": ("Segoe UI Semibold", 10),
        "title": ("Segoe UI Semibold", 12),
    }


def apply(root: tk.Tk) -> ttk.Style:
    """Configure the ttk 'clam' theme with the dark palette. Call once."""
    f = fonts(root)
    root.configure(bg=BG)
    root.option_add("*Font", f["base"])
    root.option_add("*Menu.background", SURFACE)
    root.option_add("*Menu.foreground", TEXT)
    root.option_add("*Menu.activeBackground", SELECT_BG)
    root.option_add("*Menu.activeForeground", TEXT)
    root.option_add("*Menu.relief", "flat")
    root.option_add("*Listbox.background", SURFACE)
    root.option_add("*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, fieldbackground=SURFACE, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, troughcolor=SURFACE, focuscolor=ACCENT,
                    selectbackground=SELECT_BG, selectforeground=TEXT, insertcolor=TEXT, font=f["base"])
    style.map(".", foreground=[("disabled", TEXT_FAINT)])

    style.configure("TFrame", background=BG)
    style.configure("Surface.TFrame", background=SURFACE)
    style.configure("Banner.TFrame", background=BANNER_BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Dim.TLabel", foreground=TEXT_DIM)
    style.configure("Faint.TLabel", foreground=TEXT_FAINT, font=f["small"])
    style.configure("Title.TLabel", font=f["title"])
    style.configure("Bold.TLabel", font=f["bold"])
    style.configure("Error.TLabel", foreground=DANGER)
    style.configure("Ok.TLabel", foreground=OK)
    style.configure("Warn.TLabel", foreground=WARN)
    style.configure("Banner.TLabel", background=BANNER_BG, foreground=WARN)

    style.configure("TButton", background=SURFACE_HI, foreground=TEXT, padding=(12, 6), borderwidth=1,
                    focusthickness=2, focuscolor=ACCENT, relief="flat")
    style.map("TButton",
              background=[("disabled", SURFACE), ("pressed", BORDER), ("active", "#353a45")],
              bordercolor=[("focus", ACCENT)])
    style.configure("Accent.TButton", background=ACCENT, foreground=ACCENT_TEXT, font=f["bold"])
    style.map("Accent.TButton",
              background=[("disabled", SURFACE_HI), ("pressed", "#4790e0"), ("active", ACCENT_HI)],
              foreground=[("disabled", TEXT_FAINT)], bordercolor=[("focus", TEXT)])
    style.configure("Small.TButton", padding=(8, 4))
    style.configure("Banner.TButton", padding=(8, 2))

    style.configure("TEntry", fieldbackground=SURFACE, foreground=TEXT, padding=(6, 5), insertcolor=TEXT)
    style.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])
    style.configure("TCombobox", fieldbackground=SURFACE, foreground=TEXT, background=SURFACE_HI,
                    arrowcolor=TEXT, padding=(6, 4))
    style.map("TCombobox", fieldbackground=[("readonly", SURFACE)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", SURFACE)], selectforeground=[("readonly", TEXT)],
              bordercolor=[("focus", ACCENT)], background=[("active", "#353a45")])
    style.configure("TSpinbox", fieldbackground=SURFACE, foreground=TEXT, arrowcolor=TEXT, padding=(6, 4),
                    background=SURFACE_HI)
    style.map("TSpinbox", bordercolor=[("focus", ACCENT)])
    style.configure("TCheckbutton", background=BG, foreground=TEXT, indicatorbackground=SURFACE,
                    indicatorforeground=ACCENT_TEXT, focuscolor=ACCENT, indicatorsize=px(root, 14),
                    indicatormargin=(0, 0, px(root, 6), 0), upperbordercolor=TEXT_DIM, lowerbordercolor=TEXT_DIM)
    style.map("TCheckbutton", indicatorbackground=[("selected", ACCENT), ("active", SURFACE_HI)],
              background=[("active", BG)])
    style.configure("TRadiobutton", background=BG, foreground=TEXT, indicatorbackground=SURFACE,
                    indicatorforeground=ACCENT_TEXT, focuscolor=ACCENT, indicatorsize=px(root, 14),
                    indicatormargin=(0, 0, px(root, 6), 0), upperbordercolor=TEXT_DIM, lowerbordercolor=TEXT_DIM)
    style.map("TRadiobutton", indicatorbackground=[("selected", ACCENT), ("active", SURFACE_HI)],
              background=[("active", BG)])
    style.configure("TLabelframe", background=BG, bordercolor=BORDER)
    style.configure("TLabelframe.Label", background=BG, foreground=TEXT_DIM)

    style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                    rowheight=_row_height(root), borderwidth=1, relief="flat")
    style.map("Treeview", background=[("selected", SELECT_BG)], foreground=[("selected", TEXT)],
              bordercolor=[("focus", ACCENT)])
    style.configure("Treeview.Heading", background=SURFACE_HI, foreground=TEXT_DIM, relief="flat")
    style.layout("Treeview", [("Treeview.field", {"sticky": "nswe", "border": 1, "children": [
        ("Treeview.padding", {"sticky": "nswe", "children": [("Treeview.treearea", {"sticky": "nswe"})]})]})])

    style.configure("Vertical.TScrollbar", background=SURFACE_HI, troughcolor=BG, arrowcolor=TEXT_DIM,
                    bordercolor=BG)
    style.configure("TProgressbar", background=ACCENT, troughcolor=SURFACE, bordercolor=BORDER)
    return style


def _row_height(root: tk.Misc) -> int:
    return max(26, int(round(26 * float(root.tk.call("tk", "scaling")) / 1.333)))
