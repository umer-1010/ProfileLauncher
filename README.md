# ProfileLauncher

Pick Chrome profiles (or a saved group) and open them all with one click, each in a
maximized or full-screen window. Windows 10/11 with Google Chrome.

## Download

1. Download **[ProfileLauncher.exe](https://github.com/umer-1010/ProfileLauncher/releases/latest/download/ProfileLauncher.exe)**
   from the [latest release](https://github.com/umer-1010/ProfileLauncher/releases/latest).
2. Double-click it. No install and no Python needed.
3. If Windows SmartScreen says "Windows protected your PC" (the file isn't code-signed),
   click **More info > Run anyway**.

Your profiles appear automatically. Tick some and click **Open selected**, or use
**Manage groups** to save groups you can open with one click. Groups and settings are
stored in `%APPDATA%\ProfileLauncher`.

## Run from source

Needs Python 3.11+ (tkinter and ctypes only, no other packages):

```powershell
git clone https://github.com/umer-1010/ProfileLauncher.git
cd ProfileLauncher
python main.py
```

Only one copy runs at a time; starting it again brings the running one to the front.

## Build the .exe

```powershell
python -m pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --onefile --noconsole --name ProfileLauncher --icon assets/profilelauncher.ico --add-data "assets/profilelauncher.ico;assets" main.py
```

The result is `dist\ProfileLauncher.exe`; copy it anywhere. The icon comes from
`python tools/make_icon.py` (already generated in `assets\`).

## Tests

```powershell
python -m pytest
```

They cover Local State parsing (emoji names), natural sort, group save/load with
`.bak`, corrupt-config recovery, the renamed, new and deleted profile cases, Chrome
detection, hotkey parsing, and the launch sequence with a fake Chrome (order, stagger,
cancel, failures, maximize, and F11 sent only when the new window has focus).

## How it works

- **Profiles** come from `%LOCALAPPDATA%\Google\Chrome\User Data\Local State`
  (`profile.info_cache`), read-only. Names are shown exactly as Chrome stores them
  and natural-sorted (a3 before a11). Nothing is ever decided by a profile's name.
- **Groups** store profile *folder* names ("Profile 3"), so renaming a profile in
  Chrome doesn't break a group. A new profile that's in no group appears under
  **Ungrouped**. A group member Chrome no longer has stays in the group, greyed out,
  until you click **Remove missing** in Manage groups.
- **Opening** runs `chrome.exe --profile-directory=<folder> --start-maximized [start URL]`
  as an argument list (no shell), one profile at a time with a delay (default 1.5 s).
  Chrome ignores `--start-maximized` when it is already running, so after each launch
  the app waits for the new top-level `Chrome_WidgetWin_1` window that belongs to
  chrome.exe and maximizes it with `ShowWindow(SW_MAXIMIZE)`. In full-screen mode it
  then brings that window to the front and presses F11, but only if that window
  really has focus at that moment; otherwise it leaves it maximized and says so in the
  summary.
- **Files**: `%APPDATA%\ProfileLauncher\config.json` (settings, groups, last selection,
  window position), written atomically with the previous version kept as
  `config.json.bak`. Log: `%APPDATA%\ProfileLauncher\app.log`.

## Keys

| Where | Key | Does |
| --- | --- | --- |
| Anywhere | Ctrl+Alt+P | Show or hide the launcher (change it in Settings) |
| Main window | Ctrl+F | Search |
| Main window | F5 | Refresh profiles |
| Main window | Ctrl+Enter, or Enter in the list | Open selected |
| Profile list | Space / click | Check or uncheck; Shift-click checks a range |
| Profile list | Double-click | Open just that profile |
| Group button | Right-click, Shift+F10 | Open, select only, add to selection |
| Manage groups | F2, Del, Alt+Up/Down | Rename, delete, reorder |

## Settings

Chrome path (empty = detect via registry `App Paths`, then Program Files, Program
Files (x86), `%LOCALAPPDATA%`), window mode (Maximized or Full screen), delay between
profiles (0.5 to 5 s), how long to wait for each new window, optional start URL, what
a group button does (open right away or only select), hotkey, tray icon, and whether
the close button hides to the tray.

## Manual test checklist

Before you start, close Chrome completely (check the tray for a Chrome icon).

1. Run `dist\ProfileLauncher.exe`. All your profiles are listed in natural order with
   names (and emoji) as in Chrome. No groups exist yet.
2. **Manage groups** > **New** > "Test A". Tick 3 profiles by clicking their boxes.
   Create "Test B" and add 3 *other* profiles with Ctrl-click on the rows, then
   **Add highlighted**. Give each a color. Close the dialog: two colored buttons
   appear at the top with their counts.
3. **Chrome closed:** click **Test A**. Progress shows "Opening 1/3: ...", one profile
   about every 1.5 s. Check that each window comes up **maximized** and the summary
   reads "3 opened".
4. **Chrome open:** leave those windows open and click **Test B**. Check that each new
   window comes up **maximized** (this is the fallback path) and the summary reads
   "3 opened". Windows that were already open are not touched.
5. Settings > **Full screen (F11 style)** > Save. Click **Test A** again with your
   hands off the keyboard and mouse. Each new window should go full screen. If you
   click elsewhere mid-run, that window stays maximized and the summary says F11 was
   not sent.
6. Start a large launch and press **Cancel**: it stops after the current profile and
   the summary says how many were not opened.
7. Rename a grouped profile in Chrome, press **Refresh**: it stays in its group with
   the new name. Add a new Chrome profile, **Refresh**: a banner names it and it is
   under **Ungrouped**; groups are unchanged.
8. Press Ctrl+Alt+P twice (hide, show). Right-click the tray icon: your groups are
   listed; clicking one opens it.
9. Quit and restart: the last selection and window position come back.
