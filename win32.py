"""ctypes bindings for the Win32 calls ProfileLauncher uses, plus a message-window thread.

Every function gets explicit ``argtypes``/``restype`` so 64-bit handles are never
truncated. Nothing here touches tkinter.
"""
from __future__ import annotations

import ctypes
import logging
import os
import threading
from ctypes import wintypes as wt
from typing import Optional

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
LONG_PTR = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

# ----- messages -----------------------------------------------------------------
WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_CONTEXTMENU = 0x007B
WM_HOTKEY = 0x0312
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_APP = 0x8000

# ----- window styles / show commands -------------------------------------------
GWL_STYLE = -16
GWL_EXSTYLE = -20
GW_OWNER = 4
WS_MAXIMIZEBOX = 0x00010000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
SW_SHOW = 5
SW_MAXIMIZE = 3
SW_RESTORE = 9
MONITOR_DEFAULTTONEAREST = 2
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)

# ----- input --------------------------------------------------------------------
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_F11 = 0x7A

# ----- tray / menus -------------------------------------------------------------
NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIF_MESSAGE = 0x01
NIF_ICON = 0x02
NIF_TIP = 0x04
MF_STRING = 0x0000
MF_GRAYED = 0x0001
MF_SEPARATOR = 0x0800
MF_POPUP = 0x0010
TPM_RIGHTBUTTON = 0x0002
TPM_NONOTIFY = 0x0080
TPM_RETURNCMD = 0x0100
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
SM_CXSMICON = 49
SM_CYSMICON = 50
IDI_APPLICATION = 32512

# ----- process ------------------------------------------------------------------
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# ----- errors -------------------------------------------------------------------
ERROR_ALREADY_EXISTS = 183
ERROR_CLASS_ALREADY_EXISTS = 1410
ERROR_HOTKEY_ALREADY_REGISTERED = 1409


# ----- structures ---------------------------------------------------------------
class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", wt.BYTE * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
        ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
        ("guidItem", GUID), ("hBalloonIcon", wt.HICON),
    ]


def _bind(dll, name, restype, *argtypes):
    func = getattr(dll, name)
    func.restype = restype
    func.argtypes = argtypes
    return func


# ----- user32 -------------------------------------------------------------------
RegisterClassExW = _bind(user32, "RegisterClassExW", wt.ATOM, ctypes.POINTER(WNDCLASSEXW))
UnregisterClassW = _bind(user32, "UnregisterClassW", wt.BOOL, wt.LPCWSTR, wt.HINSTANCE)
CreateWindowExW = _bind(user32, "CreateWindowExW", wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                        wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
DefWindowProcW = _bind(user32, "DefWindowProcW", LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
DestroyWindow = _bind(user32, "DestroyWindow", wt.BOOL, wt.HWND)
GetMessageW = _bind(user32, "GetMessageW", wt.BOOL, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
TranslateMessage = _bind(user32, "TranslateMessage", wt.BOOL, ctypes.POINTER(wt.MSG))
DispatchMessageW = _bind(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(wt.MSG))
PostMessageW = _bind(user32, "PostMessageW", wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
PostQuitMessage = _bind(user32, "PostQuitMessage", None, ctypes.c_int)
RegisterWindowMessageW = _bind(user32, "RegisterWindowMessageW", wt.UINT, wt.LPCWSTR)
FindWindowW = _bind(user32, "FindWindowW", wt.HWND, wt.LPCWSTR, wt.LPCWSTR)

RegisterHotKey = _bind(user32, "RegisterHotKey", wt.BOOL, wt.HWND, ctypes.c_int, wt.UINT, wt.UINT)
UnregisterHotKey = _bind(user32, "UnregisterHotKey", wt.BOOL, wt.HWND, ctypes.c_int)

SendInput = _bind(user32, "SendInput", wt.UINT, wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)

EnumWindows = _bind(user32, "EnumWindows", wt.BOOL, WNDENUMPROC, wt.LPARAM)
GetClassNameW = _bind(user32, "GetClassNameW", ctypes.c_int, wt.HWND, wt.LPWSTR, ctypes.c_int)
GetWindow = _bind(user32, "GetWindow", wt.HWND, wt.HWND, wt.UINT)
IsWindow = _bind(user32, "IsWindow", wt.BOOL, wt.HWND)
IsWindowVisible = _bind(user32, "IsWindowVisible", wt.BOOL, wt.HWND)
IsZoomed = _bind(user32, "IsZoomed", wt.BOOL, wt.HWND)
IsIconic = _bind(user32, "IsIconic", wt.BOOL, wt.HWND)
ShowWindow = _bind(user32, "ShowWindow", wt.BOOL, wt.HWND, ctypes.c_int)
GetWindowRect = _bind(user32, "GetWindowRect", wt.BOOL, wt.HWND, ctypes.POINTER(wt.RECT))
MonitorFromWindow = _bind(user32, "MonitorFromWindow", wt.HMONITOR, wt.HWND, wt.DWORD)
GetMonitorInfoW = _bind(user32, "GetMonitorInfoW", wt.BOOL, wt.HMONITOR, ctypes.POINTER(MONITORINFO))
GetForegroundWindow = _bind(user32, "GetForegroundWindow", wt.HWND)
SetForegroundWindow = _bind(user32, "SetForegroundWindow", wt.BOOL, wt.HWND)
BringWindowToTop = _bind(user32, "BringWindowToTop", wt.BOOL, wt.HWND)
GetWindowThreadProcessId = _bind(user32, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ctypes.POINTER(wt.DWORD))
AttachThreadInput = _bind(user32, "AttachThreadInput", wt.BOOL, wt.DWORD, wt.DWORD, wt.BOOL)
GetCursorPos = _bind(user32, "GetCursorPos", wt.BOOL, ctypes.POINTER(wt.POINT))
GetSystemMetrics = _bind(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)

if ctypes.sizeof(ctypes.c_void_p) == 8:
    GetWindowLongPtrW = _bind(user32, "GetWindowLongPtrW", LONG_PTR, wt.HWND, ctypes.c_int)
else:  # 32-bit Python: the *Ptr variant is a macro
    GetWindowLongPtrW = _bind(user32, "GetWindowLongW", LONG_PTR, wt.HWND, ctypes.c_int)

try:
    SetThreadDpiAwarenessContext = _bind(user32, "SetThreadDpiAwarenessContext", ctypes.c_void_p, ctypes.c_void_p)
except AttributeError:  # Windows 10 before 1607
    SetThreadDpiAwarenessContext = None

CreatePopupMenu = _bind(user32, "CreatePopupMenu", wt.HMENU)
AppendMenuW = _bind(user32, "AppendMenuW", wt.BOOL, wt.HMENU, wt.UINT, ULONG_PTR, wt.LPCWSTR)
TrackPopupMenu = _bind(user32, "TrackPopupMenu", wt.BOOL, wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
                       ctypes.c_int, wt.HWND, wt.LPVOID)
DestroyMenu = _bind(user32, "DestroyMenu", wt.BOOL, wt.HMENU)
LoadImageW = _bind(user32, "LoadImageW", wt.HANDLE, wt.HINSTANCE, wt.LPCWSTR, wt.UINT,
                   ctypes.c_int, ctypes.c_int, wt.UINT)
LoadIconW = _bind(user32, "LoadIconW", wt.HICON, wt.HINSTANCE, wt.LPVOID)
DestroyIcon = _bind(user32, "DestroyIcon", wt.BOOL, wt.HICON)

# ----- kernel32 / shell32 -------------------------------------------------------
GetModuleHandleW = _bind(kernel32, "GetModuleHandleW", wt.HMODULE, wt.LPCWSTR)
GetCurrentThreadId = _bind(kernel32, "GetCurrentThreadId", wt.DWORD)
CreateMutexW = _bind(kernel32, "CreateMutexW", wt.HANDLE, wt.LPVOID, wt.BOOL, wt.LPCWSTR)
CloseHandle = _bind(kernel32, "CloseHandle", wt.BOOL, wt.HANDLE)
OpenProcess = _bind(kernel32, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
QueryFullProcessImageNameW = _bind(kernel32, "QueryFullProcessImageNameW", wt.BOOL, wt.HANDLE, wt.DWORD,
                                   wt.LPWSTR, ctypes.POINTER(wt.DWORD))
Shell_NotifyIconW = _bind(shell32, "Shell_NotifyIconW", wt.BOOL, wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW))


# ----- helpers ------------------------------------------------------------------
def last_error() -> int:
    return ctypes.get_last_error()


def error_text(code: int) -> str:
    return ctypes.FormatError(code).strip()


def window_process_id(hwnd: int) -> int:
    pid = wt.DWORD(0)
    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def is_own_window(hwnd: Optional[int]) -> bool:
    return bool(hwnd) and window_process_id(hwnd) == os.getpid()


def process_image_path(pid: int) -> Optional[str]:
    """Full path of a process's executable, or None if it can't be read."""
    hproc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not hproc:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return buf.value
        return None
    finally:
        CloseHandle(hproc)


def class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    GetClassNameW(hwnd, buf, len(buf))
    return buf.value


def top_level_windows() -> list[int]:
    found: list[int] = []

    def cb(hwnd, _lparam):
        found.append(hwnd)
        return True

    EnumWindows(WNDENUMPROC(cb), 0)
    return found


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def monitor_rect(hwnd: int) -> Optional[tuple[int, int, int, int]]:
    mon = MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if not mon:
        return None
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not GetMonitorInfoW(mon, ctypes.byref(info)):
        return None
    r = info.rcMonitor
    return r.left, r.top, r.right, r.bottom


def send_key(vk: int) -> bool:
    """Press and release one key with SendInput. True if both events were injected."""
    events = (INPUT * 2)()
    for ev, flags in zip(events, (0, KEYEVENTF_KEYUP)):
        ev.type = INPUT_KEYBOARD
        ev.ki.wVk = vk
        ev.ki.dwFlags = flags
    return SendInput(2, events, ctypes.sizeof(INPUT)) == 2


def force_foreground(hwnd: int) -> bool:
    """Bring ``hwnd`` to the front, attaching to the foreground thread if Windows refuses."""
    if GetForegroundWindow() == hwnd:
        return True
    if IsIconic(hwnd):
        ShowWindow(hwnd, SW_RESTORE)
    if SetForegroundWindow(hwnd) and GetForegroundWindow() == hwnd:
        return True
    fg = GetForegroundWindow()
    me = GetCurrentThreadId()
    fg_thread = GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(fg_thread) and fg_thread != me and AttachThreadInput(me, fg_thread, True)
    try:
        BringWindowToTop(hwnd)
        SetForegroundWindow(hwnd)
    finally:
        if attached:
            AttachThreadInput(me, fg_thread, False)
    return GetForegroundWindow() == hwnd


def use_physical_pixels_on_this_thread() -> None:
    """Per-monitor DPI awareness for the calling thread, so window and monitor rects agree."""
    if SetThreadDpiAwarenessContext is not None:
        SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)


def enable_dpi_awareness() -> None:
    """Make the process system-DPI aware so Tk renders sharp on scaled displays."""
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
    except (OSError, AttributeError):
        try:
            user32.SetProcessDPIAware()
        except (OSError, AttributeError):
            pass


class MessageWindowThread(threading.Thread):
    """A hidden window plus its message loop, running on its own daemon thread.

    Subclasses override :meth:`on_create`, :meth:`on_message` and :meth:`on_destroy`;
    those run on this thread. Use :meth:`post` to talk to it from other threads.
    The window is a normal (never shown) top-level window so a second instance can
    find it with ``FindWindowW``.
    """

    def __init__(self, name: str, class_name_: str) -> None:
        super().__init__(name=name, daemon=True)
        self._class_name = class_name_
        self._wndproc = WNDPROC(self._proc)  # must outlive the window
        self._ready = threading.Event()
        self.hwnd: Optional[int] = None
        self.start_error: Optional[BaseException] = None

    def start_and_wait(self, timeout: float = 5.0) -> None:
        self.start()
        if not self._ready.wait(timeout):
            raise TimeoutError(f"{self.name} did not start")
        if self.start_error is not None:
            raise self.start_error

    def stop(self, timeout: float = 2.0) -> None:
        hwnd = self.hwnd
        if hwnd:
            PostMessageW(hwnd, WM_CLOSE, 0, 0)
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout)

    def post(self, msg: int, wparam: int = 0, lparam: int = 0) -> bool:
        hwnd = self.hwnd
        return bool(hwnd) and bool(PostMessageW(hwnd, msg, wparam, lparam))

    def on_create(self, hwnd: int) -> None:
        """Called on the thread right after the window is created."""

    def on_message(self, hwnd: int, msg: int, wparam: int, lparam: int) -> Optional[int]:
        """Handle a message; return a result to stop default processing."""
        return None

    def on_destroy(self, hwnd: int) -> None:
        """Called on the thread just before the window is destroyed."""

    def run(self) -> None:
        try:
            hinst = GetModuleHandleW(None)
            wc = WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = hinst
            wc.lpszClassName = self._class_name
            if not RegisterClassExW(ctypes.byref(wc)):
                err = last_error()
                if err != ERROR_CLASS_ALREADY_EXISTS:
                    raise ctypes.WinError(err)
                UnregisterClassW(self._class_name, hinst)
                if not RegisterClassExW(ctypes.byref(wc)):
                    raise ctypes.WinError(last_error())
            hwnd = CreateWindowExW(WS_EX_TOOLWINDOW, self._class_name, self.name, 0, 0, 0, 0, 0,
                                   None, None, hinst, None)
            if not hwnd:
                raise ctypes.WinError(last_error())
            self.hwnd = hwnd
            self.on_create(hwnd)
        except BaseException as exc:  # reported through start_and_wait
            log.exception("%s failed to start", self.name)
            self.start_error = exc
            if self.hwnd:
                DestroyWindow(self.hwnd)
                self.hwnd = None
            self._ready.set()
            return
        self._ready.set()

        msg = wt.MSG()
        while True:
            result = GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result in (0, -1):
                break
            TranslateMessage(ctypes.byref(msg))
            DispatchMessageW(ctypes.byref(msg))
        self.hwnd = None
        UnregisterClassW(self._class_name, GetModuleHandleW(None))

    def _proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_CLOSE:
                try:
                    self.on_destroy(hwnd)
                finally:
                    DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                PostQuitMessage(0)
                return 0
            result = self.on_message(hwnd, msg, wparam or 0, lparam or 0)
            if result is not None:
                return result
        except Exception:
            log.exception("%s: error handling message 0x%04X", self.name, msg)
        return DefWindowProcW(hwnd, msg, wparam, lparam)
