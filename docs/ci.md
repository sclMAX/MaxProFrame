---
title: Continuous integration policy and runner guide
owner: sclMAX
sources:
  - ci/**
  - .github/workflows/**
  - pyproject.toml
verified: 7c27173c
status: current
---

# Continuous Integration Policy and Runner Guide

This document describes MaxProFrame's continuous integration (CI) architecture, reproducibility policies, change-planning logic, and local reproduction procedures.

## Quick path

### 1. Plan changed files
```bash
# In PR, push, or manual dispatch context
python3 ci/changed_files.py
```

### 2. Format checks (Black & isort), lint (ruff) and security scan (bandit)
```bash
# Install exact pinned versions (Black 26.12.0, isort 6.0.1, ruff 0.17.7, bandit 1.9.4)
python3 -m pip install -r ci/requirements-format.txt

# Run incremental check on planned changes
python3 ci/check_format.py --changes /path/to/changes.json --reports /path/to/reports

# Lint and scan the whole runtime package (rules in pyproject.toml; medium and high severity)
ruff check freecad
bandit -ll -r freecad   # plus any -x exclusion the workflow step lists
```

The same job (`Code Formatting (Black & isort)`) runs all four tools; ruff and bandit check all of `freecad/`, not only changed files. The `format` job in `.github/workflows/ci.yml` holds the exact commands, including any build tool left out of the scan. See [development.md](development.md#lint-and-security-scan) for accepted findings.

### 3. Native FreeCAD tests
```bash
# Run offscreen suite inside official FreeCAD 1.1.4 Linux AppImage (default: --target stable)
python3 ci/run_tests.py \
  --freecad-bin /path/to/squashfs-root/AppRun \
  --reports /path/to/reports \
  --timeout 180

# Run offscreen suite inside the pinned FreeCAD weekly-2026.12.23 Linux AppImage (--target weekly)
python3 ci/run_tests.py \
  --freecad-bin /path/to/weekly-squashfs-root/AppRun \
  --reports /path/to/reports \
  --timeout 180 \
  --target weekly
```

Add `--shard 1/2` (then `--shard 2/2`) to run one half of the suite, as one CI shard job does;
see "Parallel shards" below.

### Run one test for investigation

Add `--test test_create_profile_confirm_gui.TestCreateProfileConfirmGui.test_snapshot_form_proxy_raises_attribute_error_on_unknown`
to the native runner command to reproduce one method. A `test_` module name or
`test_module.Class` selects the whole module or class. Names are relative to the
project's `tests/` directory, without `.py`, package prefixes or filesystem paths;
components use ASCII identifiers, with at most module, class and method.
Empty or malformed selectors fail before launching FreeCAD or clearing reports.
Unknown valid names produce failed unittest loader tests, never a skip or success.
`--test` can be repeated to run several selectors in one FreeCAD process; they reach the macro comma-separated in
`FF_TEST`.

`--affected [BASE]` (default `origin/main`, not combined with `--test`) runs the test modules whose imports reach a
file changed since BASE, uncommitted and untracked files included (`ci/affected_tests.py`, a static `ast` import
graph of `tests/` and `freecad/maxproframe/`; importing a submodule also imports its packages). The strings in a
`tests/` module count too, docstrings aside: a `freecad.maxproframe.X` name in a child-process script or a document
fixture is an import of X; a computed name (`"freecad.maxproframe." + name`) or a path into the package outside
`resources/` (sources read by path) depends on every runtime module; a doc it reads (`"docs/scripting.md"`, or
`"docs"` and `"scripting.md"`), the docs under the fixed part of a glob (`"docs/*.md"`) and a `tests/` data file named
with its directory select it. Changes it cannot map
run the full suite and print the reason: `ci/`, `freecad/maxproframe/resources/`, `__init__.py`, `init.py`,
`init_gui.py`, non-Python files in `freecad/`, `tests/` files no test names, unparsable modules and anything outside
the graph (`.github/`, `tools/`, `package.xml`). A doc a test reads, such as `docs/scripting.md`, runs that test;
other changes to `docs/`, `odd/` and Markdown files run nothing and exit 0 before FreeCAD starts; an unknown BASE
exits 1. A test selected twice (`--test a --test a`, or a module and one of its classes) runs once.
`python3 ci/affected_tests.py --explain [--base BASE | --paths PATH...]` shows the selection and its import chains.

Each run writes `durations.json` beside `tests.log` (per test: id, module, class, seconds with setUp and tearDown,
outcome; per module: seconds, tests, class fixture seconds) and ends `tests.log` with the slowest tests and modules.
`durations.jsonl` gets one line per test as it finishes (the same fields), so a run killed by its timeout or a crash
still leaves the durations of every test it finished.
The macro's stdout stays the JSON summary alone. CI uploads `durations.json` and `durations.jsonl` of every shard as the
`test-durations-<target>-shard-<n>` artifact, also when the run passes.

Without `--test`, discovery still runs the entire suite, even if `FF_TEST` was
inherited. The wrapper forwards only an explicit selection to the existing macro
through `FF_TEST`. Selection does not change runtime validation, timeout,
diagnostics, failure/error handling or summary count checks. A targeted pass is
not evidence that the full suite passes; CI continues to run full discovery.

## Policy summary

| Spec | Area | Accepted Policy Rule |
|------|------|----------------------|
| **S1** | Compatibility | Minimum supported: **FreeCAD 1.1.4**. Pinned matrix targets: **stable FreeCAD 1.1.4** (Python 3.11) and **weekly FreeCAD weekly-2026.12.23** (reports Version 27.1.0, Python 3.13), plus **windows FreeCAD 1.1.4** (portable archive, Python 3.11) and **26.3 FreeCAD 26.3** (reports Version 26.3.0, Python 3.13). Never `latest`. Versions validated strictly per-target. The weekly and Windows jobs are informative only; stable and 26.3 are blocking. |
| **S2** | Formatting | **Black + isort**, 120-column limit, pinned tool versions. Enforced strictly on **new or modified Python files** (no retroactive repository reformatting). The same job lints the whole runtime package `freecad/` with **ruff** (rules `F821`, `E722`, `B`, `S307` in `pyproject.toml`) and scans it with **bandit** (`-ll`, medium and high severity); any finding fails it. |
| **S3** | Tests | Full test suite executed on changes to code, tests, runtime resources, or execution configs. Native tests are skipped for purely documentation changes. |
| **S4** | Failure | Formatting and native test targets run in **independent matrix jobs** (`fail-fast: false`), each target split into parallel shards. The CI policy tests (`ci/tests`) run once, in their own job (`CI policy tests`). Any test failure, error, or timeout fails CI immediately without automatic retries. |
| **S5** | Triggers | Active on Pull Requests targeting `main` (a draft runs only stable; see "Draft pull requests"), pushes to `main`, and manual execution via `workflow_dispatch`. Standard Ubuntu runner; the Windows target runs on `windows-latest`, never on pull requests. |
| **S6** | Security | Minimal read-only permissions (`contents: read`). No secrets passed to tests. No automated commits, releases, or package publications. |
| **S7** | Evidence | Small failure reports preserved as unique per-shard artifacts (`test-failure-reports-<target>-shard-<n>`) for **7 days**. Validated on Linux x86_64; the Windows target is informative and macOS is out of scope. |
| **S8** | Scope | Pinned CI scripts, workflow, tests and supporting documentation. A separately authorized importer correction preserves caller transactions (S9); packaging metadata declares minimum 1.1.4. |

## Change detection and diff logic

`ci/changed_files.py` evaluates the repository state without shell interpolation:

- **Pull Requests:** Evaluates `git merge-base(base.sha, head.sha) .. head.sha`.
- **Pushes:** Evaluates `before .. HEAD` directly (safely handling fast-forwards and force pushes). Initial pushes (`before = 000...000`) compare against Git's empty tree SHA (`4b825dc642cb6eb9a060e54bf8d69288fbee4904`).
- **Manual Dispatch:** Evaluates `INPUT_BASE_REF` (default `HEAD^`) against `HEAD`, and always triggers test execution.
- **Documentation Skip:** Changes restricted exclusively to Markdown, reStructuredText, or plain text docs under `docs/`, `odd/`, or root documentation (`README*`, `CHANGELOG*`, `CONTRIBUTING*`) skip native tests. Any change to code, build configs, dependencies (`requirements*.txt`, `pyproject.toml`), or resources triggers the full test suite.
- **Path Safety:** Paths are parsed using NUL-delimited records (`git diff-tree -z`), safely handling spaces, leading hyphens, and option-like names (`--`).

## Native runner and offscreen execution

Official FreeCAD AppImages (such as 1.1.4 and weekly-2026.12.23) ship an `AppRun` script that unconditionally exports `QT_QPA_PLATFORM=xcb` (or falls back to it). In headless environments without X11 or Wayland, this causes Qt initialization failure (exit code 134). Furthermore, FreeCAD's CLI argument parser (Boost Program Options) rejects unrecognized Qt options such as `-platform`, prompting an invisible `QMessageBox` modal dialog in `MainGui.cpp` that blocks headless execution until timeout (exit code 124).

To resolve both issues without patching vendor AppImages:
1. When `--freecad-bin` points to `AppRun` (e.g. `--freecad-bin /path/to/squashfs-root/AppRun`), `ci/run_tests.py` automatically resolves to the native binary (`usr/bin/freecad`), bypassing the vendor `AppRun` script to prevent `QT_QPA_PLATFORM=xcb` from overriding the headless environment.
2. The wrapper reproduces the official AppRun environment bootstrap (`PREFIX`, `PYTHONHOME`, `PATH_TO_FREECAD_LIBDIR`, font and SSL certificate paths) while preserving `QT_QPA_PLATFORM=offscreen`.
3. Execution invokes the native binary with `--user-cfg` and the macro path, omitting any `-platform` command-line argument.
4. Execution occurs inside isolated temporary directories for `HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_CACHE_HOME`, `TMPDIR`, and `FREECAD_USER_HOME` (which suppresses the version migration prompt).
5. Target validation (`--target`, a name in `ci/targets.json`):
   - Default is `--target stable`, requiring FreeCAD 1.1.4 and Python 3.11.
   - `--target 26.3` requires FreeCAD 26.3.0 and Python 3.13.
   - When `--target weekly` is selected, the macro strictly verifies FreeCAD 27.1.0 (`FreeCAD.Version()[:3] == ('27', '1', '0')`) and embedded Python 3.13. Packaging labels (e.g. `weekly-2026.12.23`) are distinguished from the runtime's internal Version tuple (`27.1.0`).
   - Any runtime or Python version mismatch terminates execution immediately with exit code 1 and writes no `summary.json`.
6. Process-group timeouts are enforced (exit code 124 on timeout), and `ci/run-tests.FCMacro` emits structured diagnostic checkpoints (`macro-entry`, `validated-version`, `discovery-start`, `completed-summary`) to `startup.log`.
7. Test outcomes require fresh, strictly validated `summary.json` containing positive test counts, zero failures/errors, and consistent non-negative counts. Previous execution artifacts are cleared before launch to avoid stale false-green results.

### Isolated notification popup preferences

Before launching either runtime, the wrapper seeds only its temporary `--user-cfg`
under `User parameter:BaseApp/Preferences/NotificationArea`:

- Bool `NonIntrusiveNotificationsEnabled=false` (`FCBool`, value `0`).
- Int `MaxOpenNotifications=0` (`FCInt`, value `0`).

Both are needed: disabling nonintrusive notifications alone leaves the repeated-message
popup branch enabled. The zero maximum blocks the popup show guard even for repeats.
Native evidence captured a reentrant notification mutex wait when showing a popup
produced an offscreen Qt unsupported-raise warning. This seed targets that popup path;
it is not yet proof that native timeouts or the separate SIGSEGV are resolved.

`NotificationAreaEnabled` is untouched (disabling it deletes the widget). Console
observers, logging severity/subscriptions, warnings/errors, critical-message
confirmations and unittest verdicts remain unchanged. No real user preferences
are written; the isolated profile is removed after execution.

Supported preference behavior is confirmed in tagged
[1.1.4 NotificationArea.cpp](https://github.com/FreeCAD/FreeCAD/blob/1.1.4/src/Gui/NotificationArea.cpp)
and [26.3rc2 NotificationArea.cpp](https://github.com/FreeCAD/FreeCAD/blob/26.3rc2/src/Gui/NotificationArea.cpp);
the startup XML format follows
[Parameter.cpp](https://github.com/FreeCAD/FreeCAD/blob/1.1.4/src/Base/Parameter.cpp).

## Timeout diagnostic evidence

The macro writes evidence into the existing `--reports` directory (included in
failure artifacts), without changing the runner deadline, verdicts or dialogs:

- `python-stacks.log`: the all-thread Python stack when the run times out or
  crashes, nothing otherwise. On a timeout (Linux) `ci/run_tests.py` sends
  `SIGUSR1` to FreeCAD, which the macro registered with `faulthandler.register`,
  gives it at most 2 seconds to write the dump, then kills the process group as
  before (exit 124). The dump is taken while the run hangs, independently of the
  Qt event loop. Windows has no `SIGUSR1`: there only a crash writes the file.
  Under `--native-diagnostics` the runner's child is gdb, not FreeCAD, so the
  timeout `SIGUSR1` dump is skipped: the runner kills gdb's inferior instead, and
  gdb's own stack capture goes to `native-stacks.jsonl`. The macro still arms the
  crash handler (`faulthandler.enable`) in FreeCAD, but gdb stops the inferior at
  the crash signal and ends the run (`ci/gdb_driver.py`) before that handler
  runs, so there a crash may leave `python-stacks.log` empty.
  CPython bounds each dump to 100 threads, 100 frames per thread and 500
  characters per string; no locals or source lines are collected.
  There is no periodic dump any more. The old one (every 60 seconds,
  `faulthandler.dump_traceback_later`) ran in a watchdog thread that walked the
  frames of the running main thread without the GIL. A frame popped during the
  walk killed FreeCAD with SIGSEGV (exit -11, no `Fatal Python error`, the dump
  cut off at `File `), blamed on whatever test was running (issue #220).
  A native crash (SIGSEGV, SIGABRT, SIGBUS, SIGFPE, SIGILL) appends a
  `Fatal Python error` and the all-thread stack at the moment of the crash, with
  the same bounds, then chains to FreeCAD's own handler, so the exit code and the
  crash diagnosis do not change. This is the only Python trace of a crash that
  does not reproduce in the gdb rerun.
- `modal-state.jsonl`: a snapshot every 30 seconds on the GUI thread until the
  suite ends, at most 30 (900 seconds, the longest target timeout in
  `ci/targets.json`).
  Only the active modal class (80 characters) and elapsed time are recorded. The
  other top-level widgets are not listed: wrapping each of them from the timer
  crashed PySide on a widget Qt was destroying. No window titles, widget text,
  object names, environment or credentials are collected.

### Structural Qt observer evidence

The optional structural observer helper never pumps events or answers dialogs.
`qt-events.jsonl` retains at most 272 records: the first 192 ordinary widget
Show/Hide/Close/WindowBlocked/WindowUnblocked events, the latest 64 modal widget
events, and 16 deduplicated structural errors. Separate modal/error capacity
prevents ordinary startup widgets from hiding later modal evidence. Modal events
remain a bounded tail, not a complete history. Records contain event number,
class (80 characters), visibility, modality and elapsed time, never widget text.
PySide enums use `.value` before integer conversion. Exception messages are
excluded. An initial modal snapshot supplements existing periodic snapshots.
This helper is inactive unless explicit manual instrumentation installs it.

Diagnostics never pump events, dismiss or answer dialogs. If the GUI thread is
blocked outside a nested event loop, Qt snapshots may stop; the `SIGUSR1` stack
dump written at timeout (Linux, not under `--native-diagnostics`) still records
where it is blocked. A native call holding the GIL may also
prevent Python timer callbacks. Empty/missing evidence can mean early startup
failure or unavailable diagnostics, not proof that no modal existed. A short
runner timeout can expire before the first modal snapshot (30 s). Diagnostic setup/I/O failures
are nonfatal and do not replace summary validation. Old diagnostic files are
cleared with other stale reports before launch.

The hosted stable timeout at 420 seconds remains unexplained: both original local
450-test suites passed. This slice collects evidence, not a preventive dialog fix;
a native modal escaping the existing offscreen fixture remains unproven.

## Pinned targets (`ci/targets.json`)

`ci/targets.json` is the single source of truth for the native targets, `stable`, `26.3`, `weekly` and `windows`. Each entry holds `label`, `url`, `sha256`, `timeout`, `blocking`, `shards` (parallel jobs, see "Parallel shards"), `platform` (`linux` runs on `ubuntu-24.04`, `windows` on `windows-latest`), `pull_request` (`false` keeps the target off pull requests), `expected_freecad` (the three strings of `FreeCAD.Version()[:3]`) and `expected_python` (major, minor). Everything else reads it:

- `ci.yml`: the `targets` job turns the file into two matrices: one job per target shard (`Native FreeCAD (<target>, shard <n>/<count>)`, `strategy.matrix: ${{ fromJSON(needs.targets.outputs.matrix) }}`) and one gate job per target (`Native FreeCAD (<target>)`, `${{ fromJSON(needs.targets.outputs.gates) }}`). The required check names do not change.
- `nightly.yml`: reads the `stable` URL and SHA-256.
- `ci/run-tests.FCMacro`: validates the runtime against `expected_freecad` and `expected_python` of the selected target.
- `ci/run_tests.py`: `--target` accepts the names in the file (default `stable`).

The `26.3` entry is the final release FreeCAD 26.3; its `sha256` is the digest GitHub publishes for the release asset. It is **blocking**, like `stable`: a failure in one of its shards also fails the required check `Native FreeCAD (stable)`, so it blocks the merge without a new required check. A draft does not run it.

The `weekly` entry is **informative**: its shard jobs set `continue-on-error: ${{ !matrix.blocking }}`, so a weekly failure is visible in the run (and its reports are uploaded) but does not turn the workflow red, and its gate job never fails. `stable` and `26.3` (`blocking: true`) stay blocking. The weekly build is pinned to an exact release URL and SHA-256 (never `latest`).

The pin is kept out of `.github/` on purpose: the default `GITHUB_TOKEN` cannot push changes to workflow files, so the automatic bump could not open its pull request if the pin lived there.

To bump the weekly pin by hand, edit **only** `ci/targets.json` (the `weekly` entry: `label`, `url`, `sha256` verified with `sha256sum` of the downloaded AppImage, `expected_freecad`, `expected_python`) and refresh the current-state references in this document (tag, version, Python, SHA-256). `ci/bump_weekly.py apply` does both.

## Parallel shards

The native suite of each target is split into `shards` parallel jobs (`ci/targets.json`: 7 for stable, 6 for the others; stable and weekly had 2 until the folded-bar-tools tests outgrew them, issue #148, stable had 4 until PR #229, and weekly had 5 until a shard was cut at 720 s in PR #326), each with its own `timeout` (stable 840 s; 26.3, weekly and windows 900 s; stable and weekly had 720 s until slow runners cut shards that take some 500 s, in PRs #325, #327 and #331; stable had 480 s and weekly 540 s until a weekly shard took 513 s, on `main` after PR #254). Each job sets up its own runtime (apt packages, cached AppImage, extraction) and runs one shard, so wall time drops while the total of minutes grows slightly. Measured before sharding, the whole stable job took 3m34s and weekly 4m31s. The suite then grew past what two shards run within their timeout (issue #148): with four shards each job runs about a quarter of the tests after the same setup (stable shards 4m12s to 5m27s, weekly 4m45s to 5m24s, setup included, in PR #150). The stable suite kept growing: its four shard jobs took 5m23s to 6m49s in PR #219 and 7m33s to 8m16s in PR #228, setup included, and in PR #229 stable shard 1/4 hit the 480 s timeout with no failing test, so stable went to five shards. In PR #241 the tests of bent pieces took stable shard 3/5 and weekly shard 1/4 past their timeouts, again with no failing test, so stable went to six shards and weekly to five. Windows was already at 570 s of its 600 s with three shards, and all three timed out on `main` after that merge: it went to five. Its slowest shard still took 577 s and 591 s in two runs of the same tests, and the same shard 351 s and 577 s, so its timeout went from 600 s to 900 s: with about one minute of setup, a shard that times out still ends well within the 30 minutes of the job. 26.3 started with four shards; the slowest took 651 s of its 720 s in PR #261, so it got a fifth one before it became blocking. With five, one took 615 s and another 611 s on `main` while the same ones took 497 s and 409 s in other runs, so its timeout went to 900 s: with setup and the gdb rerun of a crash, it still fits the 20 minutes of the job. The suite kept growing: in PR #342 a 26.3 shard took 891 s of its 900 s, and on `main` after PR #340 a windows shard was cut at 900 s with no failing test, so both went to six shards, and `ci/slow_tests.json` was measured again. Stable got its seventh shard for the slow runners: in PR #346 its shard 3/6 took 747 s of tests, near its 840 s, and 441 to 482 s in three other runs of the same tests, and on `main` after PR #347 it was shard 5/6 that took 751 s. The shards were even; any of them can get a slow runner.

`python3 ci/run_tests.py --shard INDEX/COUNT` runs shard INDEX (1-based) of COUNT. The tests are dealt by their measured seconds, heaviest first, each to the shard with the least time so far (ties: discovery order, lowest shard), and run in discovery order inside the shard. Each discovered test runs in exactly one shard, and the COUNT shards together run the whole suite (or the `--test` selection). The partition does not depend on the machine or on `--shuffle-seed`, which only reorders the tests inside the shard. `--shard 1/1` is the unsharded run. Values other than `INDEX/COUNT` with `1 <= INDEX <= COUNT` (for example `0/2`, `3/2`, `a/b`, `1/0`) are rejected before launching FreeCAD, with exit 2. A shard with no tests fails like any run that executes zero tests.

`ci/slow_tests.json` holds those seconds: `tests` lists only the tests of 6 s or more (the slower of stable and weekly), `other_tests_seconds` is the mean of the rest and counts for every test not listed, new ones included, and `run` is the GitHub run they come from. The file only balances the shards: a name that no longer exists is ignored, and without a usable file every test counts the same (a line in stderr says so). The tests of a class can go to different shards, each of which then runs its `setUpClass`.

Refresh the file when the shard times drift apart or a new test takes many seconds. Take a run whose stable and weekly shards all finished, download its durations into a new directory and rebuild the file with `jq`:

```bash
run=52231070972 dir=$(mktemp -d)
gh run download "$run" -p 'test-durations-stable-*' -p 'test-durations-weekly-*' -D "$dir"
jq -s --arg run "$run" '[.[].tests[]] | group_by(.id) | map({key: .[0].id, value: (map(.seconds) | max)}) | {
  run: $run,
  other_tests_seconds: (map(.value | select(. < 6)) | add / length * 100 | round / 100),
  tests: (map(select(.value >= 6) | .value |= (. * 10 | round / 10)) | sort_by(-.value) | from_entries)
}' "$dir"/*/durations.json > ci/slow_tests.json
```

Run one shard locally exactly like CI does:

```bash
python3 ci/run_tests.py \
  --freecad-bin /path/to/squashfs-root/AppRun \
  --reports /path/to/reports \
  --timeout 840 \
  --target stable \
  --shard 1/2
```

When a shard crashes, the gdb rerun of the single crashing test runs that test alone (outside the shard); a seeded replay (`--shuffle-seed`) replays the same shard and seed.

### Draft pull requests

| Event | Native targets |
|-------|----------------|
| Draft pull request (opened, reopened or a push to it) | stable |
| Draft marked "Ready for review" (`ready_for_review`) | stable, 26.3 and weekly |
| Ready pull request (opened, reopened or a push to it) | stable, 26.3 and weekly |
| Push to `main`, `workflow_dispatch` | all: stable, 26.3, weekly and windows |

GitHub runs at most 20 jobs at once for this account. A ready pull request has 25 jobs: 19 shards, `targets`, `format`, `policy` and three gates. Up to 21 of them ask to run at the same time, as the shards wait for `targets` and the gates for the shards: one waits for `format`, the shortest, to end. A push to `main` and a manual dispatch ask for 27 at the same time (25 shards, `format` and `policy`), so a few wait for a free runner.

Marking a draft as ready starts a new run, which repeats stable and cancels the draft's run if it is still going. Re-running a draft's old run keeps its draft state, so it does not add the other targets. To run every target on a draft's branch, dispatch the workflow on that branch.

### Required checks and gate jobs

Branch protection on `main` requires exactly `Native FreeCAD (stable)` and `Code Formatting (Black & isort)`. Shard jobs have their own names, so `Native FreeCAD (<target>)` is now a small gate job per target that `needs` the targets job, every shard job and the `CI policy tests` job and runs with `if: always()`: a skipped required check would count as passed, so the gate always runs and decides itself.

- A blocking target's gate fails unless both `needs.test.result` and `needs.policy.result` are `success`. The `CI policy tests` job is not a required check itself: when it fails, is cancelled or is skipped, `Native FreeCAD (stable)` fails and blocks the merge. Shards of non-blocking targets run with `continue-on-error`, so their failures do not change `needs.test.result`; only a failed, cancelled or skipped blocking shard does. With more than one blocking target, a failure in any of them fails every blocking gate.
- A non-blocking target's gate never fails; it points to its shard jobs, which show the target's real result.

Each shard uploads its own reports on failure as `test-failure-reports-<target>-shard-<n>`.

## Windows target

`windows` in `ci/targets.json` runs the native suite inside the official portable FreeCAD 1.1.4 for Windows, `FreeCAD_1.1.4-Windows-x86_64-py311.7z` (SHA-256 `4828741fc91ee37fafcdb97a1abacb18b04ba451ac4372d9ff7a7349b36f4d6d`), on `windows-latest`, in 6 shards with a 900 s timeout each. It validates the same runtime as stable: FreeCAD 1.1.4 and Python 3.11.

- **Informative:** `blocking: false`, so its shards run with `continue-on-error` and its gate `Native FreeCAD (windows)` never fails the workflow.
- **Triggers:** push to `main` and `workflow_dispatch`, never on pull requests. Its `"pull_request": false` makes the `targets` job leave it out of both matrices (shards and gate) on `pull_request` events.
- **Steps:** the Linux-only steps (apt packages with gdb, AppImage cache, download, checksum and extraction, AppRun launch) are skipped on Windows; the Windows steps use `pwsh`. The portable archive is cached with `actions/cache` under `freecad-portable-<sha256>`, downloaded with `curl.exe` only on a cache miss, verified with `Get-FileHash` on every run (cache hits included) and extracted with the preinstalled `7z`. The runner uses the first `bin\FreeCAD.exe` inside it.
- **Launch:** `ci/run_tests.py` keeps the isolated environment of Linux (`HOME`, `XDG_*`, `TMPDIR`, `FREECAD_USER_HOME`, offscreen Qt, a temporary `--user-cfg`) and adds the Windows profile variables `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `TEMP` and `TMP`, all inside its temporary directory. The child starts in a new process group, its output is read as UTF-8, and a timeout kills the whole process tree with `taskkill /T /F` (exit 124, "killed process tree"), because `os.killpg` does not exist on Windows.
- **Crash diagnosis:** the crashing test and stderr tail are still reported, but the rerun is skipped with "gdb crash reruns are not available on Windows; crash rerun skipped.". `--native-diagnostics` stays stable-only.

Run one shard on a Windows machine (PowerShell, from the repository root, after extracting the archive):

```powershell
python ci\run_tests.py `
  --freecad-bin C:\path\to\FreeCAD_1.1.4-Windows-x86_64-py311\bin\FreeCAD.exe `
  --reports C:\path\to\reports `
  --timeout 900 `
  --target windows `
  --shard 1/6
```

## Automatic weekly bump

`.github/workflows/weekly-bump.yml` ("Weekly FreeCAD bump") keeps the pinned weekly current without making the pin float. It runs on Wednesdays (06:23 UTC, after the weekly release) and on manual dispatch. When a newer `weekly-YYYY.MM.DD` release with a Linux x86_64 AppImage exists, it opens a pull request that rewrites the pin; it never merges or changes `main`.

### What it does

1. **`detect` job** runs `ci/bump_weekly.py detect`, which reads the public releases API and compares the newest weekly with the tag pinned in `ci/targets.json` (`changed` is true only for a strictly newer tag). If changed, it downloads the AppImage, checks its SHA-256 against the API digest (when the API gives none, it uses the computed hash and the PR says so), extracts it and runs `freecadcmd` with `PYTHONHOME`/`PYTHONPATH` unset and an isolated `HOME` to read `FreeCAD.Version()[:3]` and the Python `major.minor`.
2. **`open-pr` job** runs `ci/bump_weekly.py apply` on a checkout of `main`, fails if the diff touches anything under `.github/`, runs the host policy tests, and only if they pass creates the branch `ci/weekly-bump-<tag>`, commits `ci: bump pinned weekly to <tag>`, pushes it and opens a PR labelled `type:chore`. The PR body lists old/new tag, URL, SHA-256 and its source, and the FreeCAD/Python versions.
3. **Retries:** if any PR (open, closed or merged) already exists for that branch, the job does nothing, so a PR closed on purpose is not reopened every week. If the branch exists on the remote but no PR was ever opened from it (the push worked and `gh pr create` failed), the job opens the PR from that branch instead of skipping forever; it does not push again.

If the new weekly changes FreeCAD's major or minor version, the PR still opens. Its native weekly job shows whether the suite passes; weekly stays informative.

### Permission split

- The workflow default is `contents: read`. `detect` keeps it: it is the only job that downloads and **executes** third-party binaries, so a compromised build cannot reach a write token.
- `open-pr` is the only job with `contents: write` and `pull-requests: write`. It only edits text files and calls `git` and `gh`; it never downloads or runs the AppImage. Everything it receives from `detect` (tag, URL, hashes, versions) reaches the shell through `env` and is validated by `ci/bump_weekly.py` before any file changes.
- **Why `.github/` is never touched:** `GITHUB_TOKEN` cannot write changes under `.github/workflows/` (it has no `workflows` permission), and granting that would need a personal token or GitHub App secret. Instead the pin lives in `ci/targets.json`, `apply` only writes that file and this document, and a guard step fails the job if the diff contains a `.github/` path.
- Actions are pinned by full SHA, like the other workflows.

### Run CI on the opened PR

PRs opened with the default `GITHUB_TOKEN` do not trigger workflows, so the PR starts with no checks. The maintainer triggers them by closing and reopening the PR, or by adding an empty commit to the bump branch:

```bash
git fetch origin ci/weekly-bump-<tag> && git switch ci/weekly-bump-<tag>
git commit --allow-empty -m "ci: trigger" && git push
```

The repository setting "Allow GitHub Actions to create and approve pull requests" must be enabled for `open-pr` to work.

### Bump manually

Find the tag, then run the same tool the workflow uses (the SHA-256 is that of the downloaded AppImage; the versions are what `freecadcmd -c` prints for `FreeCAD.Version()[:3]` and `sys.version_info[:2]`):

```bash
python3 ci/bump_weekly.py detect          # JSON: current vs latest, field "changed"
python3 ci/bump_weekly.py apply <tag> <url> <sha256> <fc-version> <python-version>
python3 -m unittest discover -s ci/tests -p 'test_*.py'
```

`apply` rewrites exactly the weekly values in `ci/targets.json` and the current-state references in this document, never anything under `.github/`, and fails without writing if an expected anchor is missing. It is idempotent. Editing `ci/targets.json` by hand is equivalent.

## Crash diagnosis (automatic, diagnostic only)

When the native FreeCAD child dies by a signal (for example exit -11, SIGSEGV), or
exits without a valid `summary.json` while a test was still running, `run_tests.py`:

1. Finds the test that was running: the last test line in `tests.log` without a result.
2. Writes a short diagnosis to stderr and, when `GITHUB_STEP_SUMMARY` is set, appends
   a Markdown section to the job summary: target, signal/exit code, crashing test id and
   the last `stderr.log` lines (Qt/GL noise and consecutive repeats removed).
3. Reruns **only that test once** under `gdb` (120 s limit, isolated reports directory).
   When the run was started with `--shuffle-seed N`, it instead replays the **same seeded
   suite** (same `FF_TEST` selection and `FF_SHUFFLE_SEED`), so order-dependent crashes get
   a backtrace; that replay is bounded by 1.5x the run's `--timeout`, at least 120 s and at
   most 1800 s. The diagnosis states the mode (`single test` or `seeded suite replay, seed N`).
   It saves `bt 60` plus a Python traceback (`faulthandler`, called from inside the
   stopped process because FreeCAD's own SIGSEGV handler hides it) to
   `<reports>/crash-backtrace.txt`. The existing failure-report artifact uploads it.

If gdb exits without the process receiving a signal, the diagnosis and the header of
`crash-backtrace.txt` say the crash did not reproduce under gdb.

The rerun never changes the outcome: the runner exits with the original failure
status, a rerun that passes or fails is only evidence, and a missing `gdb`, a gdb error
or a timeout is noted in the diagnosis instead of failing differently. A normal failing
suite (valid summary with failures) and timeouts (exit 124) do not trigger it. The
hosted test job installs `gdb` next to the other headless dependencies.

Pass `--no-crash-rerun` locally to keep the diagnosis but skip the gdb rerun. The
rerun is also skipped under `--native-diagnostics`, which already runs under gdb.

## Explicit manual native investigation (stable only)

Dispatch CI with the boolean `native_diagnostics` enabled (default: false).
Only the stable shard jobs pass `--native-diagnostics`; PR, push,
Weekly and ordinary manual runs retain the normal launch path and deadlines.
Locally, add `--native-diagnostics --target stable --timeout 840` to the native
runner command above. GDB must already be installed; timeouts <=160 are rejected.

The inferior is launched under GDB, not attached by a sibling process. AppImage
Python bootstrap paths are applied to the inferior only, not GDB's Python.
No sudo debugger, ptrace-policy changes or external debug-symbol downloads are used.
At 150 seconds an independent debugger timer requests SIGSTOP, collects up to
64 threads and 64 function names per thread (160 characters/name, no arguments,
locals or source text), then continues the **same** inferior without delivering
SIGSTOP. The original runner deadline and summary validation remain authoritative.
Unexpected debugger stops record their bounded signal and native frames before
interrupting the diagnostic run with failure, not success. In particular SIGSEGV
is never suppressed or continued.
Missing GDB fails explicitly; no retry or fallback suite is launched.

Additional reports:

- `native-stacks.jsonl`: arming, bounded native frames, structural capture errors
  and inferior exit code. An early successful run has no capture frames.
- `native-inferior.pid`: runtime-owned PID used for timeout cleanup, including
  GDB's separate inferior process group within the runner's session.
- `qt-events.jsonl`: bounded structural observer evidence described above.

The stable report artifact is uploaded for this explicit mode even on success,
as `test-failure-reports-stable-shard-<n>` (every stable shard runs this mode) with seven-day retention.
Missing/empty native frames or Qt events cannot exclude a modal or prove a cause.
Diagnostics do not dismiss dialogs, synthesize input, skip tests or repair the GUI.

## AppImage cache and superseded runs

- **AppImage cache:** each Linux native job restores the FreeCAD AppImage from `actions/cache` under the key `freecad-appimage-<sha256>` (Windows: the portable archive under `freecad-portable-<sha256>`), so a pinned build is downloaded once and reused. The download step runs only on a cache miss, and the checksum step always runs, so a cached file is verified against the pinned SHA-256 exactly like a fresh download. Bumping a target's URL and SHA-256 creates a new key automatically.
- **Superseded runs:** the workflow uses `concurrency` grouped by workflow and ref. A new push to the same branch or PR cancels the older run. On `main` the group is the commit SHA, so no run waits on or replaces another (a shared group would still cancel a pending run) and every `main` commit keeps its own result.

## Nightly flakiness run

`.github/workflows/nightly.yml` ("Nightly native flakiness") looks for tests that fail only sometimes. It runs on a daily schedule (04:17 UTC) and on manual dispatch, with read-only permissions, on `ubuntu-24.04`, against the pinned stable target (FreeCAD 1.1.4, same URL, SHA-256, cache key and action SHAs as `ci.yml`; the checksum is verified on cache hits too).

- **What it runs:** the full native suite `repetitions` times (default 2) in the original order, plus one run in a random order from `--shuffle-seed`. The default seed is the workflow run id and is printed at the start of the shuffled run.
- **Shards:** every run is split into the stable shards of `ci/targets.json` (`--shard 1/7` to `--shard 7/7`), each stopped at the per-shard `timeout` (840 s), as in `ci.yml`. The whole suite in one process no longer fits that timeout. The shuffled run shuffles the tests inside each shard. The job budget (355 minutes) covers every shard of 2 repetitions plus the shuffled run timing out, plus setup (20 repetitions before the stable suite went to 4 shards, 9 before it went to 5, 7 before it went to 6, 6 before its timeout went to 720 s, 3 before it went to 7). A stable `timeout` or `shards` that is not a positive integer stops the job at the first step with a message naming the value.
- **Failures are never hidden:** every run executes even after a failure, there are no automatic retries, and the job fails if any run failed, even once.
- **Reports:** each shard of each run writes to its own directory (`run-<run>-<shard>`). The job summary has one row per shard with the run and shard number, order or seed, result, test count and the crashing test (if any). The reports of all failing runs are uploaded as one `nightly-failure-reports` artifact kept for 7 days.

### Replay a failure locally

Use the seed from the failed run's log or job summary. The same seed gives the same order:

```bash
python3 ci/run_tests.py \
  --freecad-bin /path/to/squashfs-root/AppRun \
  --reports /path/to/reports \
  --timeout 840 \
  --target stable \
  --shard 1/2 \
  --shuffle-seed 123456789
```

Use the shard of the failed row: the same seed and shard give the same order.

`--shuffle-seed <int>` shuffles the selected tests across modules and classes (it combines with `--test`), prints `run_tests: shuffle seed <int>` at start and repeats `run_tests: replay with --shuffle-seed <int>` when the run fails. Without the option the order is unchanged.

### Dispatch manually

In GitHub, open Actions, select "Nightly native flakiness" and use "Run workflow". Optional inputs: `repetitions` (1-2, default 2) and `seed` (non-negative integer, default the run id). With the GitHub CLI: `gh workflow run nightly.yml -f repetitions=2 -f seed=123456789`.

## GitHub Actions runner infrastructure and Node 24

GitHub Actions JavaScript actions execute on the runner's internal Node.js runtime. GitHub Actions has updated official actions to Node 24 and flags workflows invoking Node 20 actions with runner deprecation warnings.

| Action | Pinned Ref / Full SHA | Declared Action Runtime |
|--------|-----------------------|-------------------------|
| `actions/checkout` | `3d3c42e5aac5ba805825da76410c181273ba90b1` (`v7.0.1`) | Node 24 |
| `actions/setup-python` | `5fda3b95a4ea91299a34e894583c3862153e4b97` (`v7.0.0`) | Node 24 |
| `actions/upload-artifact` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` (`v7.0.2`) | Node 24 |
| `actions/cache` | `55cc8345863c7cc4c66a329aec7e433d2d1c52a9` (`v6.1.0`) | Node 24 |

### Infrastructure boundary vs project dependencies
- **Action infrastructure only:** Node 24 is strictly an execution requirement of GitHub's hosted runner infrastructure. MaxProFrame does **not** depend on Node.js, npm, or JavaScript. MaxProFrame remains a FreeCAD workbench; its native CI suites run offscreen under Python 3.11 / Python 3.13. Contributors and users do not need Node.js installed locally.
- **Runner requirements:** Node 24 actions require GitHub Actions runner `>= 2.327.1`. GitHub-hosted `ubuntu-24.04` runners satisfy this requirement.
- **Full commit SHAs:** All action references in `.github/workflows/ci.yml` are pinned to immutable 40-character commit SHAs with semantic version comments. Floating or moving major tags (`@v4`, `@v5`, `@v7`) are strictly avoided.

## Current scope and validation status

- **Host validation:** CI policy tests (`ci/tests/test_policy.py`) verify planner logic, formatting wrappers, runner process isolation, AppRun binary resolution, `--target` parameter routing, summary validation contracts, and exact pinned action SHAs. Host tests are fully green.
- **Native execution:** CI pins the following official Linux x86_64 AppImage SHA-256 checksums; local native suites used the already-extracted runtimes:
  - Stable: FreeCAD 1.1.4 py311 (`f6dc6ba676e5ac96a565ebc8d657232f94c6158e85b4352141bd1a46f6b43434`).
  - 26.3: FreeCAD 26.3 (`e2028091b1e4168ce75f62f49e9a6694932f7865911a712efed1368ee96c39b2`).
  - Weekly: FreeCAD weekly-2026.12.23 (`d5d739c84c0dc4c52aff0587be0bf5c9ca4a7506597462138ceaa6e94ff8678d`).
  - Historical RC evidence (superseded target): FreeCAD 26.3rc2 (`2cf4212d5a348574e786da7d5a8faeeb3e83dd4245c23898dede92ce82ce4908`).
  Local results:
  - Stable: **355/355 passed** offscreen (exit code 0, 0 failures, 0 errors, 0 skips).
  - Historical RC evidence (initial run, FreeCAD 26.3rc2): **354/355 passed** (exit code 1, 1 failure, 0 errors, 0 skips). `test_named_forward_formula_and_metadata` failed its source BREP snapshot comparison after the test itself changed and restored a sketch datum; the diff included a numerical epsilon (`-8.8817841970012523e-16` versus `0.0`) due to registration-time evaluation in `addCleanup` mixing native OCC recompute precision with capture immutability.
  - Historical RC evidence (corrected boundary run, FreeCAD 26.3rc2): **355/355 passed** offscreen (exit code 0, 0 failures, 0 errors, 0 skips). Causal observation boundaries in `tests/test_t2_independent.py` were corrected to assert exact full source snapshot equality immediately after capture and compare against a fresh post-control baseline after editing the captured copy, without adding tolerances, skips, or application changes. Both native suites are now fully green on their pinned extracted runtimes.
- **Review status:** Independent bounded verification of this stable/RC CI change (historical RC evidence) passed: target-validation probes, six baseline/candidate default-runner comparisons, fixture AST checks and native evidence readback found no candidate-caused blockers. Native review assessment could not resolve the current untracked scope; no native review approval is claimed.
- **Hosted execution:** Matrix jobs test the `stable`, `26.3` and `weekly` targets independently (`fail-fast: false`). Historical RC evidence: prior hosted CI run `39333298411` on `main` at `7b63d90` passed 355/355 on both targets and 37 host tests under prior actions. For this new Node 24 candidate, hosted execution cannot run locally without publishing/dispatch authorization; no hosted CI claim is made for this candidate.
