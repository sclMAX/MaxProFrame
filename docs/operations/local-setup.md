---
title: Local setup
owner: sclMAX
sources:
  - tools/freecad-test.py
  - tools/compile_translations.py
  - ci/run_tests.py
  - ci/run-tests.FCMacro
  - ci/install_format_hook.py
  - ci/requirements-dev.txt
  - ci/requirements-format.txt
  - ci/targets.json
  - pyproject.toml
verified: 0e7f30c
status: current
---

# Running it locally

MaxProFrame runs inside FreeCAD, so "running it" means pointing a FreeCAD at this checkout. Two guides hold the
details; this page is the short path through them:

- [docs/local-freecad-testing.md](../local-freecad-testing.md): run the FreeCAD 1.1.4, 26.3 and weekly AppImages against
  the checkout in isolated profiles, and run the native suite.
- [docs/development.md](../development.md): the formatting hook, lint and security scan, and the release tool.

## Prerequisites

| Need | Version | Source |
|---|---|---|
| FreeCAD | 1.1.4 or newer; the CI pins the official 1.1.4 and 26.3 Linux AppImages and a weekly | `package.xml` `<freecadmin>`, `ci/targets.json` |
| Python (inside FreeCAD) | 3.11 or newer | `package.xml` `<pythonmin>` |
| Host Python for `ci/` and `tools/` scripts | `python3`; CI uses 3.11 | `ci.yml` `actions/setup-python` `python-version: '3.11'` |
| Format tools (optional, for commits) | Python 3.12 venv, pinned Black, isort, ruff, bandit | [development.md](../development.md), `ci/requirements-format.txt` |
| Git | any | `tools/build_release_branch.py`, `ci/changed_files.py` |

The add-on has no third-party runtime dependency (`pyproject.toml` `dependencies = []`).

## Steps

Option A, isolated test profiles (Linux AppImages; recommended for development). Put
`FreeCAD_1.1.4-Linux-x86_64-py311.AppImage` (or the 26.3 or weekly AppImage named by its `url` in `ci/targets.json`) in the
checkout's parent directory, executable, then from the repository root:

```bash
python3 tools/freecad-test.py 1.1.4
python3 tools/freecad-test.py 26.3
python3 tools/freecad-test.py weekly
python3 tools/freecad-test.py 1.1.4 /absolute/path/to/copy.FCStd   # optionally open a document
```

`tools/freecad-test.py:main` creates `.freecad-test/<version>/` with its own `HOME`, `XDG_*`, `FREECAD_USER_HOME`,
`FREECAD_USER_DATA`, `FREECAD_USER_TEMP` and `TMPDIR`, symlinks `data/FreeCAD/Mod/MaxProFrame` to the checkout and
refuses to replace an unrelated module path. Your normal FreeCAD profile is not touched.

Option B, your own FreeCAD. Link or clone the checkout into the FreeCAD `Mod` folder (the folder printed by
`App.getUserAppDataDir()` plus `Mod`, as in `README.md` "Manual installation"):

```bash
ln -s "$PWD" "<FreeCAD user data>/Mod/MaxProFrame"
```

> Inferred: Option B shares your real preferences (`Preferences/Mod/MaxProFrame`) and libraries
> (`<FreeCAD user data>/MaxProFrame/profiles`) with the checkout; prefer Option A to keep them apart.

Then start FreeCAD and pick **MaxProFrame** in the workbench selector. Restart FreeCAD after changing Python code
([local-freecad-testing.md](../local-freecad-testing.md#launch)).

## Run the tests

| Suite | Command | Runs in |
|---|---|---|
| Host CI policy tests | `python3 -m unittest discover -s ci/tests -p 'test_*.py' -v` | Host Python (`ci.yml` step "Run host CI policy regression tests") |
| Native suite, as CI | `python3 ci/run_tests.py --freecad-bin /path/to/squashfs-root/AppRun --reports /tmp/reports --timeout 720 --target stable --shard 1/6` | FreeCAD offscreen, isolated profile |
| One native test | `python3 ci/run_tests.py --freecad-bin … --reports … --test test_module[.Class[.method]]` | same |
| Launcher tests | `python3 -m unittest discover -s ci/tests -p 'test_freecad_test_launcher.py' -v` | Host Python |

`ci/run_tests.py` options (`ci/run_tests.py:main`): `--freecad-bin`, `--reports` (required), `--timeout` (default
180 s), `--target` (a name in `ci/targets.json`, default `stable`), `--shard INDEX/COUNT`, `--test`,
`--shuffle-seed`, `--no-crash-rerun`, `--native-diagnostics`. Extract each AppImage in its own empty directory with
`--appimage-extract` first. Every option, exit code and the shard rules are explained in [docs/ci.md](../ci.md).

## Compile translations

After editing a `.ts` catalog in `freecad/maxproframe/resources/translations/` (Qt Linguist), regenerate the `.qm`
files from the repository root:

```bash
python3 tools/compile_translations.py
```

`tools/compile_translations.py:compile_all_translations` writes one `.qm` per `.ts`, plus the Spanish locale aliases
(`maxproframe_es-AR.qm`, `-CO`, `-ES`) FreeCAD looks up. It is a development tool and does not ship
(`tools/` is not on the release branch). Commit the `.qm` files with the `.ts` changes.

## Verify

- FreeCAD shows the **MaxProFrame** workbench and its toolbars; `App.Console` shows no
  `MaxProFrame: <module> is not available` warning (`init_gui.py:MaxProFrame.Initialize`).
- In FreeCAD's Python console, `import freecad.maxproframe; freecad.maxproframe.__version__` prints the version of
  `freecad/maxproframe/version.py`.
- `ci/run_tests.py` exits 0 and writes `summary.json` with zero failures and errors in `--reports`.

## Common problems

| Symptom | Fix |
|---|---|
| `AppImage not found: …` | Put the AppImage in the checkout's parent directory (or the main worktree's parent), named as in `tools/freecad-test.py:IMAGES`. |
| `AppImage is not executable; run: chmod u+x …` | Run the printed `chmod`. |
| `Refusing to replace existing module path: …` | `.freecad-test/<version>/data/FreeCAD/Mod/MaxProFrame` points elsewhere; inspect and remove it by hand. |
| Native run exits 124 | The process-group timeout fired; raise `--timeout` or run a shard ([ci.md: Timeout diagnostic evidence](../ci.md#timeout-diagnostic-evidence)). |
| Native run exits 1 before any test | Runtime version mismatch with the `--target` entry of `ci/targets.json` ([ci.md: Native runner](../ci.md#native-runner-and-offscreen-execution)). |
| Code changes have no effect | Restart FreeCAD; modules are imported once per session. |
