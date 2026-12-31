---
title: Test MaxProFrame in FreeCAD 1.1.4, 26.3 and weekly
owner: sclMAX
sources:
  - tools/freecad-test.py
  - ci/run_tests.py
  - ci/affected_tests.py
  - ci/targets.json
verified: 5027b899
status: current
---

# Test MaxProFrame in FreeCAD 1.1.4, 26.3 and weekly

Run the downloaded AppImages against this checkout, with separate preferences, data, cache, temporary files and logs. Gear Lever and the normal FreeCAD profile are not changed.

## Launch

Place these executable AppImages in the checkout's parent directory:

- `FreeCAD_1.1.4-Linux-x86_64-py311.AppImage` ([download](https://github.com/FreeCAD/FreeCAD/releases/download/1.1.4/FreeCAD_1.1.4-Linux-x86_64-py311.AppImage))
- `FreeCAD_26.3-Linux-x86_64.AppImage` ([download](https://github.com/FreeCAD/FreeCAD/releases/download/26.3/FreeCAD_26.3-Linux-x86_64.AppImage)), the one pinned for CI.
- The weekly pinned for CI: download the AppImage at the `url` of the `weekly` entry in `ci/targets.json` and check it with its `sha256`.

`weekly` takes the file name from that `url`, so after a weekly bump (see [CI](ci.md)) download the new AppImage; the old one can be deleted.

From the repository root:

```bash
python3 tools/freecad-test.py 1.1.4
python3 tools/freecad-test.py 26.3
python3 tools/freecad-test.py weekly
# Optionally open a test document:
python3 tools/freecad-test.py 1.1.4 /absolute/path/to/copy.FCStd
```

Select **MaxProFrame** in the workbench selector. Restart the application after changing Python code.

## Launcher checks

Run launcher tests with the host Python interpreter, not inside FreeCAD:

```bash
python3 -m unittest discover -s ci/tests -p 'test_freecad_test_launcher.py' -v
```

These host-only tests live in `ci/tests/` so native FreeCAD test discovery does not launch the embedded FreeCAD executable as if it were Python.

## Profiles and logs

Each version uses `.freecad-test/<version>/` (`1.1.4`, `26.3` or `weekly`, ignored by Git). Its `data/FreeCAD/Mod/MaxProFrame` is a symbolic link to this checkout, not an installed copy. All of them therefore see the same source revision. The launcher refuses to replace an existing, unrelated module path.

Preferences are stored in `config/user.cfg` and `config/system.cfg`; process output is appended to `FreeCAD.log`. These logs may contain warnings even when the application launches successfully. User data is isolated, but the applications still share the source checkout and can write Python bytecode caches there; this is not a security sandbox.

Locally prepared `.desktop` shortcuts under `.freecad-test/` use absolute paths. Recreate them if you move the checkout. Depending on the file manager, mark each shortcut as trusted / allow launching before double-clicking it. They are not installed into the system application menu.

## Look at the panels without using the screen

The native test suite runs without a window: it does not see a text below the visible part of a panel, a squeezed field
or a color that cannot be read. To look at them while someone else uses the computer, run FreeCAD on a virtual screen of
KWin (Linux with KDE Plasma 6 and Xwayland). Nothing opens on the desktop, and the pointer and the focus stay where they
are.

A macro drives FreeCAD, takes the pictures and closes it. Save this as `.freecad-test/look.FCMacro`:

```python
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets


def pump(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec_()


def look():
    try:
        window = Gui.getMainWindow()
        window.showMaximized()
        window.activateWindow()  # FreeCAD shows its notifications only on an active window.
        Gui.activateWorkbench("MaxProFrame")
        App.newDocument("Look")
        Gui.runCommand("MaxProFrame_CreateProfiles")
        pump(1500)  # The panel is laid out in several steps.
        for box in window.findChildren(QtWidgets.QDialogButtonBox):
            button = box.button(QtWidgets.QDialogButtonBox.Ok)
            if button is not None and button.isVisible():
                button.click()
        pump(500)
        window.grab().save("/tmp/look.png")
        Gui.Control.closeDialog()
    finally:
        App.closeDocument("Look")
        window.close()


QtCore.QTimer.singleShot(3000, look)  # Once FreeCAD has started.
```

Run it from the repository root. `timeout` ends FreeCAD if the macro leaves a dialog open:

```bash
timeout 240 dbus-run-session -- kwin_wayland --virtual --width 1600 --height 1000 --no-lockscreen --xwayland \
  --socket look-$$ --exit-with-session "env -u WAYLAND_DISPLAY QT_QPA_PLATFORM=xcb \
  python3 $PWD/tools/freecad-test.py 1.1.4 $PWD/.freecad-test/look.FCMacro"
```

- `dbus-run-session` gives it a D-Bus session of its own, apart from the one of the desktop.
- `window.grab()` leaves out the other windows. Grab dialogs and notifications by themselves: they are in
  `QtWidgets.QApplication.topLevelWidgets()`.
- Look at both themes: before starting, copy `usr/share/Gui/PreferencePacks/FreeCAD Dark/FreeCAD Dark.cfg` (or
  `FreeCAD Light`) of the extracted AppImage **of the same version** to `.freecad-test/<version>/config/user.cfg`. It
  replaces the preferences of that test profile. The language is the text `Language` of `BaseApp/Preferences/General`.
- In 1.1.4 the 3D view comes out with noise in `grab()`; take it with `saveImage()` of the view, or use the weekly.
- The clicks of a macro are not those of a mouse: this does not check hover, dragging or the focus of the keyboard.

## Compare behavior

Use separate copies of the same starting document. In each version, activate MaxProFrame, create profiles, apply miters and trims, generate a BOM, then save, close and reopen. Never overwrite the original document with the weekly: backwards-compatible saving is not guaranteed.

An automated startup smoke check establishes loading and workbench activation only; it does not establish that all modeling operations work correctly in every release.

## Native test suite

Run the full suite on each version, as CI does, from extracted AppImages (see [CI](ci.md)):

```bash
python3 ci/run_tests.py --freecad-bin /path/to/1.1.4/squashfs-root/AppRun --reports /tmp/reports-stable --timeout 840 --shard 1/6
python3 ci/run_tests.py --freecad-bin /path/to/26.3/squashfs-root/AppRun --reports /tmp/reports-26.3 --timeout 900 --target 26.3 --shard 1/5
python3 ci/run_tests.py --freecad-bin /path/to/weekly/squashfs-root/AppRun --reports /tmp/reports-weekly --timeout 900 --target weekly --shard 1/6
```

Each command runs the first shard: repeat it with the others (`2/6`, `3/6`...) and another reports directory. The whole suite in one process does not fit those timeouts.

Extract each AppImage in its own empty directory with `./FreeCAD_<...>.AppImage --appimage-extract`.

The full suite takes about 45 minutes on a desktop in two local shards, and about 10 minutes on CI, where every
shard has its own machine. Work with the two speeds:

1. **While you work, run only the modules your change reaches.** `--affected` compares the branch with
   `origin/main` (or the base you give it), adds uncommitted and untracked files, and runs the test modules whose
   imports reach a changed file:

   ```bash
   python3 ci/run_tests.py --freecad-bin /path/to/1.1.4/squashfs-root/AppRun --reports /tmp/reports-stable --affected
   python3 ci/affected_tests.py --explain            # which modules, and why, without running them
   ```

   A change it cannot map to modules (anything in `ci/`, the resources, the init files, a non-Python file in
   `freecad/`) runs the full suite and says why. A doc a test reads, such as `docs/scripting.md`, runs that test;
   a change to other docs only runs nothing. `--test` can also be given several times to run a hand-picked list;
   a test named twice runs once.
2. **Run the full suite on CI.** Push the branch and open a draft pull request: every push runs the whole suite on
   stable. Marking it ready for review runs it on 26.3 and weekly too. Run it locally only when CI cannot.

Every run writes `durations.json` to its reports directory (each test's seconds, setUp and tearDown included, and
each module's total with its class fixtures) and ends `tests.log` with the 15 slowest tests and the 10 slowest
modules. `durations.jsonl` beside it gets each test as it finishes, so a killed or crashed run keeps the ones it
finished. CI keeps `durations.json` and `durations.jsonl` of each shard as the `test-durations-<target>-shard-<n>` artifact. See
[CI](ci.md) for the selection rules.
