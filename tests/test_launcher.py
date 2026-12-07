from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import launcher
from config import MODE_FULLSCREEN, MODE_MAXIMIZED
from launcher import LaunchJob, LaunchSummary, LaunchResult, build_command
from profiles import Profile

CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(launcher, "POLL_SECONDS", 0.001)
    monkeypatch.setattr(launcher, "SETTLE_SECONDS", 0.005)
    monkeypatch.setattr(launcher, "MAXIMIZE_CHECK_SECONDS", 0.001)
    monkeypatch.setattr(launcher, "FULLSCREEN_CHECK_SECONDS", 0.001)


class FakeProc:
    def __init__(self, code=0):
        self.code = code

    def poll(self):
        return self.code


class FakeChrome:
    """Plays both the WindowApi and Popen roles."""

    def __init__(self, existing=(), fail_folders=(), exit_codes=None, no_window=(),
                 refuse_maximize=False, steal_focus=False, start_maximized=False):
        self.windows: dict[int, dict] = {h: {"max": True, "full": False} for h in existing}
        self.next = 1000
        self.calls: list[list[str]] = []
        self.fail_folders = set(fail_folders)
        self.exit_codes = exit_codes or {}
        self.no_window = set(no_window)
        self.refuse_maximize = refuse_maximize
        self.steal_focus = steal_focus
        self.start_maximized = start_maximized
        self.fg = 0
        self.f11_sent_to: list[int] = []
        self.kwargs: list[dict] = []

    # Popen
    def __call__(self, args, **kwargs):
        self.calls.append(args)
        self.kwargs.append(kwargs)
        folder = args[1].split("=", 1)[1]
        if folder in self.fail_folders:
            raise FileNotFoundError(2, "The system cannot find the file specified")
        if folder not in self.no_window:
            self.next += 1
            self.windows[self.next] = {"max": self.start_maximized, "full": False}
            self.fg = self.next
        return FakeProc(self.exit_codes.get(folder, 0))

    # WindowApi
    def chrome_windows(self):
        return set(self.windows)

    def exists(self, h):
        return h in self.windows

    def is_maximized(self, h):
        return self.windows[h]["max"]

    def maximize(self, h):
        if not self.refuse_maximize:
            self.windows[h]["max"] = True

    def is_fullscreen(self, h):
        return self.windows[h]["full"]

    def bring_to_front(self, h):
        self.fg = h
        return True

    def foreground(self):
        return 1 if self.steal_focus else self.fg

    def press_f11(self):
        self.f11_sent_to.append(self.fg)
        w = self.windows[self.fg]
        w["full"], w["max"] = True, False
        return True


def run_job(fake, profiles, mode=MODE_MAXIMIZED, **kw) -> tuple[LaunchSummary, list]:
    progress = []
    result = {}
    job = LaunchJob(CHROME, profiles, mode=mode, stagger=kw.pop("stagger", 0.0), window_timeout=0.05,
                    on_progress=lambda i, n, p: progress.append((i, n, p.folder)),
                    on_finished=lambda s: result.setdefault("s", s),
                    window_api=fake, popen=fake, **kw)
    job.start()
    job.join(5)
    assert not job.is_alive()
    return result["s"], progress


P = [Profile("Profile 1", "a1"), Profile("Profile 2", "s 2"), Profile("Profile 3", "a3")]


def test_build_command_is_argument_list_with_folder():
    assert build_command(CHROME, "Profile 3") == [str(CHROME), "--profile-directory=Profile 3",
                                                  "--start-maximized"]
    assert build_command(CHROME, "Default", " https://example.com ")[-1] == "https://example.com"
    # list2cmdline (what Popen uses) quotes the folder with a space as one argument
    assert '"--profile-directory=Profile 3"' in subprocess.list2cmdline(build_command(CHROME, "Profile 3"))


def test_launches_all_and_maximizes_new_windows_only():
    fake = FakeChrome(existing=[1, 2])
    fake.windows[1]["max"] = False          # a pre-existing restored window must be left alone
    summary, progress = run_job(fake, P)
    assert [c[1] for c in fake.calls] == ["--profile-directory=Profile 1", "--profile-directory=Profile 2",
                                          "--profile-directory=Profile 3"]
    assert progress == [(1, 3, "Profile 1"), (2, 3, "Profile 2"), (3, 3, "Profile 3")]
    assert len(summary.opened) == 3 and not summary.failed
    assert all(w["max"] for h, w in fake.windows.items() if h >= 1000)
    assert fake.windows[1]["max"] is False
    assert summary.headline() == "3 opened"
    assert all(k["stdin"] is subprocess.DEVNULL for k in fake.kwargs)


def test_failure_continues_and_is_summarized():
    fake = FakeChrome(fail_folders={"Profile 2"})
    summary, _ = run_job(fake, P)
    assert len(fake.calls) == 3
    assert len(summary.opened) == 2
    assert summary.headline().startswith("2 opened, 1 failed: s 2 - The system cannot find")


def test_nonzero_exit_without_window_is_failure():
    fake = FakeChrome(no_window={"Profile 1"}, exit_codes={"Profile 1": 21})
    summary, _ = run_job(fake, P[:1])
    assert summary.failed[0].error == "Chrome exited with code 21"


def test_no_window_seen_is_a_note_not_a_failure():
    fake = FakeChrome(no_window={"Profile 1"})
    summary, _ = run_job(fake, P[:1])
    assert summary.opened and "no new window" in summary.opened[0].note


def test_already_maximized_window_is_not_touched():
    fake = FakeChrome(start_maximized=True, refuse_maximize=True)
    summary, _ = run_job(fake, P[:1])
    assert summary.opened[0].note == ""


def test_refused_maximize_reported():
    fake = FakeChrome(refuse_maximize=True)
    summary, _ = run_job(fake, P[:1])
    assert "did not accept maximize" in summary.opened[0].note


def test_fullscreen_sends_f11_to_the_new_window():
    fake = FakeChrome()
    summary, _ = run_job(fake, P[:2], mode=MODE_FULLSCREEN)
    assert fake.f11_sent_to == [1001, 1002]
    assert all(fake.windows[h]["full"] for h in (1001, 1002))
    assert not any(r.note for r in summary.results)


def test_fullscreen_never_sends_f11_when_focus_is_elsewhere():
    fake = FakeChrome(steal_focus=True)
    summary, _ = run_job(fake, P[:1], mode=MODE_FULLSCREEN)
    assert fake.f11_sent_to == []
    assert "F11 not sent" in summary.opened[0].note
    assert fake.windows[1001]["max"] is True       # still maximized


def test_cancel_stops_remaining_launches():
    fake = FakeChrome()
    job_holder = {}

    def on_progress(i, n, p):
        if i == 2:
            job_holder["job"].cancel()

    result = {}
    job = LaunchJob(CHROME, P, mode=MODE_MAXIMIZED, stagger=0.0, window_timeout=0.05,
                    on_progress=on_progress, on_finished=lambda s: result.setdefault("s", s),
                    window_api=fake, popen=fake)
    job_holder["job"] = job
    job.start()
    job.join(5)
    summary = result["s"]
    assert len(fake.calls) == 2
    assert summary.cancelled
    assert "Cancelled, 1 not opened" in summary.headline()


def test_stagger_is_applied_between_launches_only():
    import time
    fake = FakeChrome()
    t0 = time.monotonic()
    run_job(fake, P[:3], stagger=0.1)
    elapsed = time.monotonic() - t0
    assert 0.18 <= elapsed < 1.5


def test_summary_mentions_skipped_missing():
    s = LaunchSummary(total=1, results=[LaunchResult(P[0], True)], skipped_missing=["Profile 9"])
    assert s.headline() == "1 opened. Skipped 1 missing from Chrome"
    assert "Profile 9 is no longer in Chrome" in s.details()
