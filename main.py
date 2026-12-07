"""ProfileLauncher entry point: single instance, logging, then the Tk app."""
from __future__ import annotations

import logging
import os
import sys
import threading
import tkinter as tk
from logging.handlers import RotatingFileHandler
from pathlib import Path

import win32 as w
from paths import app_home, resource_path

log = logging.getLogger("profilelauncher")

MUTEX_NAME = "Local\\ProfileLauncher.SingleInstance.v1"


def setup_logging(home: Path) -> None:
    handler = RotatingFileHandler(home / "app.log", maxBytes=256 * 1024, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr is not None:  # running from a console, not the --noconsole .exe
        root.addHandler(logging.StreamHandler())
    sys.excepthook = lambda *exc: log.critical("Unhandled error", exc_info=exc)
    threading.excepthook = lambda a: log.critical("Unhandled error in %s", a.thread.name if a.thread else "?",
                                                  exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def main() -> int:
    home = app_home()
    setup_logging(home)
    mutex = w.CreateMutexW(None, False, MUTEX_NAME)
    if mutex and w.last_error() == w.ERROR_ALREADY_EXISTS:
        from shell import signal_running_instance
        log.info("Already running; asking the other instance to show itself")
        signal_running_instance()
        return 0

    w.enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    try:
        from app import App
        user_data = os.environ.get("PROFILELAUNCHER_USER_DATA")   # testing only
        App(root, home, resource_path("assets/profilelauncher.ico"), Path(user_data) if user_data else None)
    except Exception:
        log.exception("Startup failed")
        from tkinter import messagebox
        messagebox.showerror("ProfileLauncher", f"ProfileLauncher could not start. Details are in\n{home / 'app.log'}")
        return 1
    root.deiconify()
    log.info("ProfileLauncher started (home %s)", home)
    root.mainloop()
    if mutex:
        w.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
