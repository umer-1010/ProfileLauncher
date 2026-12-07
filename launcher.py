"""Open Chrome profiles one after another and make each new window maximized or full screen.

``--start-maximized`` only works when Chrome isn't running yet, so after each launch
the job looks for the new top-level ``Chrome_WidgetWin_1`` window (one that wasn't
there before the launch) and maximizes it itself. Full-screen mode then brings the
window to the front and presses F11, but only after checking that the window really
is in the foreground, so the key can never land in another app.

All Win32 access goes through :class:`WindowApi`, which tests replace with a fake.
"""
from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, Protocol, Sequence

from config import MODE_FULLSCREEN
from profiles import Profile

log = logging.getLogger(__name__)

CHROME_WINDOW_CLASS = "Chrome_WidgetWin_1"
POLL_SECONDS = 0.1
SETTLE_SECONDS = 0.5     # after the first new window shows, wait this long for siblings (session restore)
MIN_WINDOW_SIZE = (200, 150)
MAXIMIZE_CHECK_SECONDS = 0.3
FULLSCREEN_CHECK_SECONDS = 0.15


class WindowApi(Protocol):
    def chrome_windows(self) -> set[int]: ...
    def exists(self, hwnd: int) -> bool: ...
    def is_maximized(self, hwnd: int) -> bool: ...
    def maximize(self, hwnd: int) -> None: ...
    def is_fullscreen(self, hwnd: int) -> bool: ...
    def bring_to_front(self, hwnd: int) -> bool: ...
    def foreground(self) -> int: ...
    def press_f11(self) -> bool: ...


def build_command(chrome: Path, folder: str, start_url: str = "") -> list[str]:
    """Argument list for one profile. ``--start-maximized`` covers the Chrome-not-running case."""
    args = [str(chrome), f"--profile-directory={folder}", "--start-maximized"]
    if start_url.strip():
        args.append(start_url.strip())
    return args


@dataclass
class LaunchResult:
    profile: Profile
    ok: bool
    error: str = ""          # why the launch failed (ok=False)
    note: str = ""           # window not found / not maximized / not full screen (ok=True)


@dataclass
class LaunchSummary:
    total: int
    results: list[LaunchResult] = field(default_factory=list)
    cancelled: bool = False
    skipped_missing: list[str] = field(default_factory=list)

    @property
    def opened(self) -> list[LaunchResult]:
        return [r for r in self.results if r.ok]

    @property
    def failed(self) -> list[LaunchResult]:
        return [r for r in self.results if not r.ok]

    @property
    def notes(self) -> list[LaunchResult]:
        return [r for r in self.results if r.ok and r.note]

    def headline(self) -> str:
        """e.g. ``19 opened, 1 failed: s 2 - Chrome exited with code 1``."""
        parts = [f"{len(self.opened)} opened"]
        if self.failed:
            details = "; ".join(f"{r.profile.name} - {r.error}" for r in self.failed[:3])
            more = f" (+{len(self.failed) - 3} more)" if len(self.failed) > 3 else ""
            parts.append(f"{len(self.failed)} failed: {details}{more}")
        text = ", ".join(parts)
        if self.cancelled:
            text += f". Cancelled, {self.total - len(self.results)} not opened"
        if self.skipped_missing:
            text += f". Skipped {len(self.skipped_missing)} missing from Chrome"
        return text

    def details(self) -> str:
        lines = [self.headline() + "."]
        for r in self.failed:
            lines.append(f"Failed: {r.profile.name} ({r.profile.folder}): {r.error}")
        for r in self.notes:
            lines.append(f"Note: {r.profile.name}: {r.note}")
        for folder in self.skipped_missing:
            lines.append(f"Skipped: {folder} is no longer in Chrome")
        return "\n".join(lines)


ProgressCallback = Callable[[int, int, Profile], None]
FinishedCallback = Callable[[LaunchSummary], None]


class LaunchJob(threading.Thread):
    """Launches ``profiles`` on a worker thread. Callbacks run on this thread."""

    def __init__(self, chrome: Path, profiles: Sequence[Profile], *, mode: str, stagger: float,
                 start_url: str = "", window_timeout: float = 15.0,
                 on_progress: Optional[ProgressCallback] = None,
                 on_finished: Optional[FinishedCallback] = None,
                 skipped_missing: Sequence[str] = (),
                 window_api: Optional[WindowApi] = None,
                 popen: Callable[..., subprocess.Popen] = subprocess.Popen,
                 clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__(name="LaunchJob", daemon=True)
        self.chrome = chrome
        self.profiles = list(profiles)
        self.mode = mode
        self.stagger = stagger
        self.start_url = start_url
        self.window_timeout = window_timeout
        self.on_progress = on_progress
        self.on_finished = on_finished
        self.skipped_missing = list(skipped_missing)
        self._api = window_api
        self._popen = popen
        self._clock = clock
        self._cancel = threading.Event()
        self._procs: list[subprocess.Popen] = []
        self._claimed: set[int] = set()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def _wait(self, seconds: float) -> bool:
        """Sleep, waking early on cancel. Returns True if cancelled."""
        return self._cancel.wait(max(0.0, seconds))

    # -- thread --
    def run(self) -> None:
        summary = LaunchSummary(total=len(self.profiles), skipped_missing=self.skipped_missing)
        try:
            if self._api is None:
                self._api = Win32WindowApi(self.chrome)
            for index, profile in enumerate(self.profiles, start=1):
                if self.cancelled:
                    break
                if self.on_progress:
                    self.on_progress(index, len(self.profiles), profile)
                started = self._clock()
                summary.results.append(self._launch_one(profile))
                if index < len(self.profiles):
                    if self._wait(self.stagger - (self._clock() - started)):
                        break
            summary.cancelled = self.cancelled and len(summary.results) < len(self.profiles)
        except Exception as exc:  # never leave the UI waiting
            log.exception("Launch job crashed")
            done = {r.profile.folder for r in summary.results}
            for p in self.profiles:
                if p.folder not in done:
                    summary.results.append(LaunchResult(p, False, f"internal error: {exc}"))
        finally:
            for proc in self._procs:
                proc.poll()   # reap launcher stubs that already handed off to Chrome
            log.info("Launch finished: %s", summary.headline())
            if self.on_finished:
                self.on_finished(summary)

    def _launch_one(self, profile: Profile) -> LaunchResult:
        api = self._api
        assert api is not None
        before = api.chrome_windows() | self._claimed
        args = build_command(self.chrome, profile.folder, self.start_url)
        log.info("Launching %s", profile.folder)
        try:
            proc = self._popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, close_fds=True,
                               creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except OSError as exc:
            log.warning("Launch of %s failed: %s", profile.folder, exc)
            return LaunchResult(profile, False, exc.strerror or str(exc))
        self._procs.append(proc)

        new = self._wait_for_new_windows(before, proc)
        if new is None:   # cancelled while waiting
            return LaunchResult(profile, True, note="cancelled before the window was arranged")
        if not new:
            code = proc.poll()
            if code not in (None, 0):
                return LaunchResult(profile, False, f"Chrome exited with code {code}")
            return LaunchResult(profile, True,
                                note=f"no new window seen within {self.window_timeout:g} s, left as Chrome opened it")
        self._claimed.update(new)
        notes = [n for n in (self._arrange(h) for h in new) if n]
        return LaunchResult(profile, True, note="; ".join(dict.fromkeys(notes)))

    def _wait_for_new_windows(self, before: set[int], proc: subprocess.Popen) -> Optional[list[int]]:
        api = self._api
        assert api is not None
        deadline = self._clock() + self.window_timeout
        first_seen: Optional[float] = None
        found: list[int] = []
        while True:
            for hwnd in api.chrome_windows() - before:
                if hwnd not in found:
                    found.append(hwnd)
            now = self._clock()
            if found and first_seen is None:
                first_seen = now
            if first_seen is not None and now - first_seen >= SETTLE_SECONDS:
                return found
            if now >= deadline:
                return found
            if not found and proc.poll() not in (None, 0):
                return found   # launcher died with an error; nothing will appear
            if self._wait(POLL_SECONDS):
                return None

    def _arrange(self, hwnd: int) -> str:
        """Maximize (and maybe full-screen) one window. Returns a note, or "" if all went well."""
        api = self._api
        assert api is not None
        if not api.exists(hwnd):
            return "window closed before it could be arranged"
        if self.mode == MODE_FULLSCREEN and api.is_fullscreen(hwnd):
            return ""
        if not api.is_maximized(hwnd):
            for _ in range(3):
                api.maximize(hwnd)
                if self._wait(MAXIMIZE_CHECK_SECONDS) or api.is_maximized(hwnd):
                    break
        if not api.is_maximized(hwnd) and not self.cancelled:
            return "Chrome did not accept maximize"
        if self.mode != MODE_FULLSCREEN or self.cancelled:
            return ""
        if not api.bring_to_front(hwnd):
            return "could not bring the window to the front for F11, left maximized"
        if api.foreground() != hwnd:   # last check right before the key goes out
            return "another window took focus, F11 not sent, left maximized"
        if not api.press_f11():
            return "F11 could not be sent (blocked by Windows), left maximized"
        for _ in range(10):
            if self._wait(FULLSCREEN_CHECK_SECONDS) or api.is_fullscreen(hwnd):
                break
        return "" if api.is_fullscreen(hwnd) else "F11 sent but the window is not full screen"


class Win32WindowApi:
    """Real :class:`WindowApi` backed by user32. Only matches windows of the given chrome.exe."""

    def __init__(self, chrome: Path) -> None:
        import win32 as w
        self._w = w
        self._chrome = os.path.normcase(str(chrome))
        self._chrome_name = os.path.basename(self._chrome)
        self._pid_ok: dict[int, bool] = {}
        self._dpi_set = False

    def _ensure_dpi(self) -> None:
        if not self._dpi_set:   # first call happens on the worker thread
            self._w.use_physical_pixels_on_this_thread()
            self._dpi_set = True

    def _is_chrome_pid(self, pid: int) -> bool:
        if pid not in self._pid_ok:
            path = self._w.process_image_path(pid)
            if path is None:
                ok = False
            else:
                norm = os.path.normcase(path)
                ok = norm == self._chrome or os.path.basename(norm) == self._chrome_name
            self._pid_ok[pid] = ok
        return self._pid_ok[pid]

    def is_browser_window(self, hwnd: int) -> bool:
        w = self._w
        if not w.IsWindowVisible(hwnd) or w.class_name(hwnd) != CHROME_WINDOW_CLASS:
            return False
        if w.GetWindow(hwnd, w.GW_OWNER):
            return False
        ex = w.GetWindowLongPtrW(hwnd, w.GWL_EXSTYLE)
        if ex & (w.WS_EX_TOOLWINDOW | w.WS_EX_NOACTIVATE):
            return False
        style = w.GetWindowLongPtrW(hwnd, w.GWL_STYLE)
        if not style & w.WS_MAXIMIZEBOX and not self.is_fullscreen(hwnd):
            return False
        left, top, right, bottom = w.window_rect(hwnd)
        if not w.IsIconic(hwnd) and (right - left < MIN_WINDOW_SIZE[0] or bottom - top < MIN_WINDOW_SIZE[1]):
            return False
        return self._is_chrome_pid(w.window_process_id(hwnd))

    def chrome_windows(self) -> set[int]:
        self._ensure_dpi()
        return {h for h in self._w.top_level_windows() if self.is_browser_window(h)}

    def exists(self, hwnd: int) -> bool:
        return bool(self._w.IsWindow(hwnd))

    def is_maximized(self, hwnd: int) -> bool:
        return bool(self._w.IsZoomed(hwnd))

    def maximize(self, hwnd: int) -> None:
        self._w.ShowWindow(hwnd, self._w.SW_MAXIMIZE)

    def is_fullscreen(self, hwnd: int) -> bool:
        self._ensure_dpi()
        w = self._w
        if w.IsZoomed(hwnd) or w.IsIconic(hwnd):
            return False
        mon = w.monitor_rect(hwnd)
        return mon is not None and w.window_rect(hwnd) == mon

    def bring_to_front(self, hwnd: int) -> bool:
        return self._w.force_foreground(hwnd)

    def foreground(self) -> int:
        return self._w.GetForegroundWindow() or 0

    def press_f11(self) -> bool:
        return self._w.send_key(self._w.VK_F11)
