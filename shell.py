"""Background Win32 window: tray icon, global hotkey, and "show" requests from a second launch.

Runs on its own thread. It never touches tkinter: every user action is reported
through ``on_command(name, arg)``, which the app turns into a queued event.
Commands: ``("toggle", None)``, ``("show", None)``, ``("group", group_id)``,
``("settings", None)``, ``("quit", None)``.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from pathlib import Path
from typing import Callable, Optional

import win32 as w
from hotkeys import MOD_NOREPEAT, Hotkey

log = logging.getLogger(__name__)

SHELL_CLASS = "ProfileLauncherShellWindow"
WM_TRAY = w.WM_APP + 1
WM_SHOW_REQUEST = w.WM_APP + 2
WM_SYNC = w.WM_APP + 3
HOTKEY_ID = 1

_CMD_TOGGLE, _CMD_SETTINGS, _CMD_QUIT, _CMD_GROUP0 = 1, 2, 3, 100


class Shell(w.MessageWindowThread):
    def __init__(self, icon_path: Path, on_command: Callable[[str, Optional[str]], None],
                 on_hotkey_status: Callable[[Optional[str]], None]) -> None:
        super().__init__("ProfileLauncherShell", SHELL_CLASS)
        self._icon_path = icon_path
        self._on_command = on_command
        self._on_hotkey_status = on_hotkey_status
        self._lock = threading.Lock()
        self._want_tray = False
        self._want_hotkey: Optional[Hotkey] = None
        self._groups: list[tuple[str, str]] = []     # (id, label)
        self._visible = True
        self._tray_added = False
        self._hotkey_registered = False
        self._hicon = None
        self._owns_icon = False
        self._taskbar_created = 0

    # -- any thread --
    def configure(self, tray: bool, hotkey: Optional[Hotkey]) -> None:
        with self._lock:
            self._want_tray, self._want_hotkey = tray, hotkey
        self.post(WM_SYNC)

    def set_groups(self, groups: list[tuple[str, str]]) -> None:
        with self._lock:
            self._groups = list(groups)

    def set_window_visible(self, visible: bool) -> None:
        with self._lock:
            self._visible = visible

    @property
    def tray_active(self) -> bool:
        return self._tray_added

    # -- thread side --
    def on_create(self, hwnd: int) -> None:
        self._taskbar_created = w.RegisterWindowMessageW("TaskbarCreated")
        cx, cy = w.GetSystemMetrics(w.SM_CXSMICON), w.GetSystemMetrics(w.SM_CYSMICON)
        if self._icon_path.exists():
            self._hicon = w.LoadImageW(None, str(self._icon_path), w.IMAGE_ICON, cx, cy, w.LR_LOADFROMFILE)
            self._owns_icon = bool(self._hicon)
        if not self._hicon:
            self._hicon = w.LoadIconW(None, ctypes.c_void_p(w.IDI_APPLICATION))
        self._sync(hwnd)

    def on_destroy(self, hwnd: int) -> None:
        if self._hotkey_registered:
            w.UnregisterHotKey(hwnd, HOTKEY_ID)
        if self._tray_added:
            w.Shell_NotifyIconW(w.NIM_DELETE, ctypes.byref(self._nid()))
        if self._owns_icon and self._hicon:
            w.DestroyIcon(self._hicon)

    def on_message(self, hwnd: int, msg: int, wparam: int, lparam: int) -> Optional[int]:
        if msg == w.WM_HOTKEY and wparam == HOTKEY_ID:
            self._on_command("toggle", None)
            return 0
        if msg == WM_TRAY:
            event = lparam & 0xFFFF
            if event == w.WM_LBUTTONUP:
                self._on_command("show", None)
            elif event in (w.WM_RBUTTONUP, w.WM_CONTEXTMENU):
                self._show_menu(hwnd)
            return 0
        if msg == WM_SHOW_REQUEST:
            self._on_command("show", None)
            return 0
        if msg == WM_SYNC:
            self._sync(hwnd)
            return 0
        if self._taskbar_created and msg == self._taskbar_created:
            self._tray_added = False   # Explorer restarted; add the icon again
            self._sync(hwnd)
            return 0
        return None

    def _nid(self) -> w.NOTIFYICONDATAW:
        nid = w.NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(w.NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        return nid

    def _sync(self, hwnd: int) -> None:
        with self._lock:
            want_tray, hotkey = self._want_tray, self._want_hotkey
        # tray
        if want_tray and not self._tray_added:
            nid = self._nid()
            nid.uFlags = w.NIF_MESSAGE | w.NIF_ICON | w.NIF_TIP
            nid.uCallbackMessage = WM_TRAY
            nid.hIcon = self._hicon
            nid.szTip = "ProfileLauncher"
            self._tray_added = bool(w.Shell_NotifyIconW(w.NIM_ADD, ctypes.byref(nid)))
            if not self._tray_added:
                log.warning("Could not add the tray icon")
        elif not want_tray and self._tray_added:
            w.Shell_NotifyIconW(w.NIM_DELETE, ctypes.byref(self._nid()))
            self._tray_added = False
        # hotkey
        if self._hotkey_registered:
            w.UnregisterHotKey(hwnd, HOTKEY_ID)
            self._hotkey_registered = False
        status: Optional[str] = None
        if hotkey is not None:
            if w.RegisterHotKey(hwnd, HOTKEY_ID, hotkey.modifiers | MOD_NOREPEAT, hotkey.vk):
                self._hotkey_registered = True
                log.info("Hotkey %s registered", hotkey.label())
            else:
                err = w.last_error()
                status = (f"{hotkey.label()} is already used by another app" if
                          err == w.ERROR_HOTKEY_ALREADY_REGISTERED else
                          f"{hotkey.label()} could not be registered ({w.error_text(err)})")
                log.warning("Hotkey: %s", status)
        self._on_hotkey_status(status)

    def _show_menu(self, hwnd: int) -> None:
        with self._lock:
            groups, visible = list(self._groups), self._visible
        menu = w.CreatePopupMenu()
        try:
            w.AppendMenuW(menu, w.MF_STRING, _CMD_TOGGLE,
                          "Hide ProfileLauncher" if visible else "Show ProfileLauncher")
            w.AppendMenuW(menu, w.MF_SEPARATOR, 0, None)
            if groups:
                for i, (_gid, label) in enumerate(groups[:200]):
                    w.AppendMenuW(menu, w.MF_STRING, _CMD_GROUP0 + i, label.replace("&", "&&"))
            else:
                w.AppendMenuW(menu, w.MF_STRING | w.MF_GRAYED, 0, "No groups yet")
            w.AppendMenuW(menu, w.MF_SEPARATOR, 0, None)
            w.AppendMenuW(menu, w.MF_STRING, _CMD_SETTINGS, "Settings...")
            w.AppendMenuW(menu, w.MF_STRING, _CMD_QUIT, "Quit")
            pt = w.wt.POINT()
            w.GetCursorPos(ctypes.byref(pt))
            w.SetForegroundWindow(hwnd)  # required so the menu closes when you click away
            cmd = w.TrackPopupMenu(menu, w.TPM_RETURNCMD | w.TPM_NONOTIFY | w.TPM_RIGHTBUTTON,
                                   pt.x, pt.y, 0, hwnd, None)
            w.PostMessageW(hwnd, w.WM_NULL, 0, 0)
        finally:
            w.DestroyMenu(menu)
        if cmd == _CMD_TOGGLE:
            self._on_command("toggle", None)
        elif cmd == _CMD_SETTINGS:
            self._on_command("settings", None)
        elif cmd == _CMD_QUIT:
            self._on_command("quit", None)
        elif cmd >= _CMD_GROUP0 and cmd - _CMD_GROUP0 < len(groups):
            self._on_command("group", groups[cmd - _CMD_GROUP0][0])


def signal_running_instance() -> bool:
    """Ask an already-running ProfileLauncher to show itself. True if one was found."""
    hwnd = w.FindWindowW(SHELL_CLASS, None)
    return bool(hwnd) and bool(w.PostMessageW(hwnd, WM_SHOW_REQUEST, 0, 0))
