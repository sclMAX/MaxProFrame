#!/usr/bin/env python3
"""Host runner wrapper for native FreeCAD test suite.

Launches the official FreeCAD 1.1.4 Linux GUI binary in an isolated headless
environment, unsetting display variables and setting offscreen configuration.
Extracted AppRun inputs resolve to the bundled binary with equivalent bootstrap
variables, without vendor platform overrides or unsupported Qt CLI options.
On Windows the portable bin/FreeCAD.exe runs with an isolated user profile.
Enforces process-group (Windows: process-tree) timeouts (exit 124) and validates summary.json.
With --shard INDEX/COUNT only that shard of the discovered tests runs.
--test (repeatable) or --affected [BASE] (ci/affected_tests.py) select the test modules; the selectors reach the
macro comma-separated in FF_TEST.
"""

import argparse
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tempfile
import time

MAX_LOG_BYTES = 1024 * 1024  # 1MB per log file
# At most this long a timed-out FreeCAD gets to write the stack dump SIGUSR1 asks for, before the kill.
STACK_DUMP_WAIT_SECONDS = 2.0
WINDOWS = os.name == "nt"
# subprocess.CREATE_NEW_PROCESS_GROUP, which only exists on Windows.
CREATE_NEW_PROCESS_GROUP = 0x00000200


TARGETS_PATH = pathlib.Path(__file__).resolve().parent / "targets.json"
# Measured seconds of the slow tests, which balance the shards; docs/ci.md ("Parallel shards") says how to refresh it.
SLOW_TESTS_PATH = pathlib.Path(__file__).resolve().parent / "slow_tests.json"


def target_names():
    """Target names pinned in ci/targets.json (the single source of truth for the runtimes)."""
    with open(TARGETS_PATH, encoding="utf-8") as handle:
        return list(json.load(handle))


def windows_profile_env(home, tmp):
    """Windows profile variables inside the isolated HOME and TMP; FreeCAD reads its user dirs from them."""
    home = pathlib.Path(home)
    paths = {
        "USERPROFILE": home,
        "APPDATA": home / "AppData" / "Roaming",
        "LOCALAPPDATA": home / "AppData" / "Local",
        "TEMP": pathlib.Path(tmp),
        "TMP": pathlib.Path(tmp),
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return {name: str(path) for name, path in paths.items()}


def launch_options(windows=WINDOWS):
    """Popen options that let kill_process_tree reach everything the child starts and read any output it writes:
    FreeCAD can end in the middle of a character, and that is not a test failure."""
    output = {"encoding": "utf-8", "errors": "replace"}
    if windows:
        return {"creationflags": CREATE_NEW_PROCESS_GROUP, **output}
    return {"start_new_session": True, **output}


def kill_process_tree(proc, windows=WINDOWS):
    """Kill the child and its descendants: `taskkill /T /F` on Windows (no os.killpg), the process group elsewhere."""
    if windows:
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        except OSError:
            pass
        proc.kill()
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except ProcessLookupError:
        pass


def request_stack_dump(proc, stacks, windows=WINDOWS, wait=STACK_DUMP_WAIT_SECONDS):
    """Ask the timed-out child for the Python stack of every thread (SIGUSR1, registered by ci/diagnostics.py)
    and give it at most ``wait`` seconds to write it to ``stacks``. The child is never reaped here, so the kill
    that follows still finds its process group. No signal on Windows, which has no SIGUSR1."""
    if windows:
        return

    def size():
        try:
            return stacks.stat().st_size
        except OSError:
            return 0

    before = size()
    try:
        os.kill(proc.pid, signal.SIGUSR1)
    except OSError:
        return
    deadline = time.monotonic() + wait
    last = before
    while time.monotonic() < deadline:
        time.sleep(0.1)
        current = size()
        if current > before and current == last:
            break  # Written and no longer growing.
        last = current


def write_bounded_file(dest: pathlib.Path, text: str) -> None:
    encoded = text.encode("utf-8")
    if len(encoded) > MAX_LOG_BYTES:
        # The end too: after a crash, FreeCAD prints the native stack last.
        half = MAX_LOG_BYTES // 2
        encoded = encoded[:half] + b"\n... [TRUNCATED DUE TO SIZE LIMIT] ...\n" + encoded[-half:]
    dest.write_bytes(encoded)


def valid_test_selector(value: str) -> bool:
    """Only a test module and optional class/method, never an import path."""
    return re.fullmatch(r"test_[A-Za-z0-9_]+(?:\.[A-Za-z_][A-Za-z0-9_]*){0,2}", value) is not None


SHARD_PATTERN = re.compile(r"([1-9][0-9]*)/([1-9][0-9]*)")
SHARD_ERROR = "--shard must be INDEX/COUNT with 1 <= INDEX <= COUNT, e.g. 1/2"


def parse_shard(value):
    """Return (index, count) for INDEX/COUNT, both positive and index <= count; raise ValueError otherwise."""
    match = SHARD_PATTERN.fullmatch(value)
    if match is None or int(match.group(1)) > int(match.group(2)):
        raise ValueError(SHARD_ERROR)
    return int(match.group(1)), int(match.group(2))


def flatten_suite(suite):
    """Yield the individual tests of a (nested) suite in execution order."""
    import unittest

    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten_suite(item)
        else:
            yield item


def shuffled(suite, seed):
    """Deterministically reorder every test across modules and classes for a given seed."""
    import random
    import unittest

    tests = list(flatten_suite(suite))
    random.Random(seed).shuffle(tests)
    return unittest.TestSuite(tests)


def test_seconds():
    """The seconds of each slow test by id and those any other test counts, from ci/slow_tests.json. The file only
    balances the shards: one that cannot be used makes every test count the same."""
    try:
        with open(SLOW_TESTS_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
        return {name: float(seconds) for name, seconds in data["tests"].items()}, float(data["other_tests_seconds"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        sys.stderr.write(
            f"run_tests: every test counts the same in the shards, cannot use {SLOW_TESTS_PATH}: "
            f"{type(exc).__name__}: {exc}\n"
        )
        return {}, 1.0


def sharded(suite, index, count):
    """Shard INDEX (1-based) of COUNT with about the same measured seconds each: the tests go, heaviest first, to the
    lightest shard, ties by position. The shards run each test exactly once, in the discovery order."""
    import unittest

    if count == 1:
        return suite
    tests = list(flatten_suite(suite))
    slow, other = test_seconds()
    seconds = [slow.get(test.id(), other) for test in tests]
    loads, chosen = [0.0] * count, []
    for position in sorted(range(len(tests)), key=lambda position: -seconds[position]):
        lightest = loads.index(min(loads))
        loads[lightest] += seconds[position]
        if lightest == index - 1:
            chosen.append(position)
    return unittest.TestSuite([tests[position] for position in sorted(chosen)])


def selected_suite(tests_dir, selector, shuffle_seed=None, shard=None):
    """Select the suite, keep only SHARD (index, count) and, with a seed, shuffle it reproducibly."""
    suite = _selected_suite(tests_dir, selector)
    if shard is not None:
        suite = sharded(suite, *shard)
    return suite if shuffle_seed is None else shuffled(suite, shuffle_seed)


def _selected_suite(tests_dir, selector, loaded=None):
    """Discover only the local module; resolve attributes without further imports."""
    import importlib.util
    import types
    import unittest

    loader = unittest.TestLoader()
    if selector is None:
        return loader.discover(str(tests_dir), pattern="test_*.py")
    if "," in selector:
        # A test that several selectors name (repeated, or a module and one of its classes) runs once, where it
        # first appears; each module is imported once. The id alone does not identify a test: instances a load_tests
        # builds with different arguments share it, and so do loader errors, so their attributes must be equal too.
        loaded, tests, earlier = {}, [], {}
        for part in selector.split(","):
            selected = list(flatten_suite(_selected_suite(tests_dir, part, loaded)))
            tests += [test for test in selected if vars(test) not in earlier.get(test.id(), ())]
            for test in selected:
                earlier.setdefault(test.id(), []).append(vars(test))
        return unittest.TestSuite(tests)
    if not valid_test_selector(selector):
        raise ValueError("invalid test selector")
    module_name, _, suffix = selector.partition(".")
    if loaded is not None and module_name in loaded:
        module = loaded[module_name]
        return loader.loadTestsFromName(suffix, module) if suffix else loader.loadTestsFromModule(module)
    tests_dir = pathlib.Path(tests_dir).resolve()
    module_path = tests_dir / (module_name + ".py")
    if not module_path.is_file() or module_path.resolve().parent != tests_dir:
        # A missing local module must be a real loader error, not an empty suite.
        return loader.loadTestsFromName(module_name, types.ModuleType("missing_local_test"))
    sys.path.insert(0, str(tests_dir))
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:

        def import_error(error=exc):
            raise error

        return unittest.TestSuite([unittest.FunctionTestCase(import_error)])
    if loaded is not None:
        loaded[module_name] = module
    if suffix:
        return loader.loadTestsFromName(suffix, module)
    return loader.loadTestsFromModule(module)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run native FreeCAD test suite offscreen with isolated configuration.")
    parser.add_argument(
        "--freecad-bin",
        required=True,
        help="Path to the FreeCAD executable, an extracted AppImage AppRun, or on Windows the portable "
        "archive's bin/FreeCAD.exe",
    )
    parser.add_argument(
        "--reports",
        required=True,
        help="Directory to save test logs and summary report",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=180.0,
        help="Process group timeout in seconds (default: 180)",
    )
    parser.add_argument(
        "--target",
        choices=target_names(),
        default="stable",
        help="Target FreeCAD runtime to validate and test, as pinned in ci/targets.json (default: stable)",
    )
    parser.add_argument(
        "--native-diagnostics",
        action="store_true",
        help="Manual stable-only GDB capture at 150s, then continue; requires gdb and timeout >160s",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--test",
        action="append",
        help="Run a dotted test_ module[.Class[.method]] from tests/; repeat it to run several (default: full "
        "discovery)",
    )
    selection.add_argument(
        "--affected",
        nargs="?",
        const="origin/main",
        metavar="BASE",
        help="Run only the test modules whose imports reach a file changed since BASE (default: origin/main), "
        "including uncommitted and untracked files (see ci/affected_tests.py); a doc a test reads runs that test, "
        "other docs run nothing, and a change that cannot be mapped runs the full suite",
    )
    parser.add_argument(
        "--no-crash-rerun",
        action="store_true",
        help="Skip the diagnostic gdb rerun of the crashing test (the crash summary is still written)",
    )
    parser.add_argument(
        "--shuffle-seed",
        type=int,
        help="Run the selected tests in a random order reproducible from this integer seed (default: original order)",
    )
    parser.add_argument(
        "--shard",
        metavar="INDEX/COUNT",
        help="Run only shard INDEX of COUNT (e.g. 1/2) of the selected tests, dealt so that the shards take about "
        "the same time (ci/slow_tests.json); each test runs in exactly one shard (default: all selected tests)",
    )
    args = parser.parse_args()
    if args.test is not None and not all(map(valid_test_selector, args.test)):
        parser.error("--test must be test_module[.Class[.method]] using ASCII identifiers, without paths")
    if args.shard is not None:
        try:
            parse_shard(args.shard)
        except ValueError as exc:
            parser.error(str(exc))
    if args.native_diagnostics and (args.target != "stable" or args.timeout <= 160):
        parser.error("--native-diagnostics requires --target stable and --timeout greater than 160")
    if args.affected is not None:
        import affected_tests

        root = pathlib.Path(__file__).resolve().parents[1]
        try:
            paths = affected_tests.changed_paths(root, args.affected)
        except RuntimeError as exc:
            sys.stderr.write(f"run_tests error: {exc}\n")
            sys.exit(1)
        affected = affected_tests.select(root, paths)
        if affected.fallback:
            sys.stdout.write(f"run_tests: full suite: {affected.fallback}\n")
        elif not affected.modules:
            sys.stdout.write(
                f"run_tests: no test module is affected by the changes since {args.affected}; nothing to run.\n"
            )
            sys.exit(0)
        else:
            sys.stdout.write(
                f"run_tests: affected test modules (base {args.affected}): {', '.join(affected.modules)}\n"
            )
            args.test = affected.modules
        sys.stdout.flush()

    freecad_bin = pathlib.Path(args.freecad_bin).resolve()
    if not freecad_bin.is_file():
        sys.stderr.write(f"run_tests error: FreeCAD binary not found: {freecad_bin}\n")
        sys.exit(1)

    reports_dir = pathlib.Path(args.reports).resolve()
    reports_dir.mkdir(parents=True, exist_ok=True)

    repo_root = pathlib.Path(__file__).resolve().parents[1]
    macro_path = repo_root / "ci" / "run-tests.FCMacro"
    if not macro_path.is_file():
        sys.stderr.write(f"run_tests error: Macro file not found: {macro_path}\n")
        sys.exit(1)

    # Clear stale evidence from previous invocations before launching
    for stale_name in (
        "summary.json",
        "tests.log",
        "stdout.log",
        "stderr.log",
        "startup.log",
        "python-stacks.log",
        "modal-state.jsonl",
        "qt-events.jsonl",
        "native-stacks.jsonl",
        "native-inferior.pid",
        "durations.json",
        "durations.jsonl",
    ):
        stale_file = reports_dir / stale_name
        if stale_file.is_file():
            stale_file.unlink()

    # Check whether freecad_bin points to an extracted AppRun
    target_bin = freecad_bin
    is_apprun_layout = freecad_bin.name == "AppRun"
    appimage_dist_root = None

    if is_apprun_layout:
        appimage_dist_root = freecad_bin.parent
        native_bin = appimage_dist_root / "usr" / "bin" / "freecad"
        if not native_bin.is_file() or not os.access(native_bin, os.X_OK):
            sys.stderr.write(f"run_tests error: Native FreeCAD executable not found in AppImage layout: {native_bin}\n")
            sys.exit(1)
        target_bin = native_bin

    # Prepare isolated environment
    with tempfile.TemporaryDirectory() as scratch_dir:
        scratch = pathlib.Path(scratch_dir)
        if os.name == "nt":
            # The runner TEMP is an 8.3 short path (C:\Users\RUNNER~1); FreeCAD and the tests resolve
            # long names, so give the isolated profile its long form.
            scratch = scratch.resolve()
        isolated_home = scratch / "home"
        isolated_config = scratch / "config"
        isolated_data = scratch / "data"
        isolated_cache = scratch / "cache"
        isolated_tmp = scratch / "tmp"
        isolated_fc_home = scratch / "freecad"
        isolated_profiles = scratch / "profiles"

        isolated_home.mkdir()
        isolated_config.mkdir()
        isolated_data.mkdir()
        isolated_cache.mkdir()
        isolated_tmp.mkdir()
        isolated_fc_home.mkdir()
        isolated_profiles.mkdir()

        user_cfg = isolated_config / "user.cfg"
        # The tests run in English whatever the system language; a test that needs another one sets it.
        # Prevent popup reentry from offscreen Qt warnings, including repeated messages.
        # Keep the notification area, Console observers and severity settings intact.
        user_cfg.write_text(
            """<FCParameters>
  <FCParamGroup Name="Root">
    <FCParamGroup Name="BaseApp">
      <FCParamGroup Name="Preferences">
        <FCParamGroup Name="General">
          <FCText Name="Language">English</FCText>
        </FCParamGroup>
        <FCParamGroup Name="NotificationArea">
          <FCBool Name="NonIntrusiveNotificationsEnabled" Value="0"/>
          <FCInt Name="MaxOpenNotifications" Value="0"/>
        </FCParamGroup>
      </FCParamGroup>
    </FCParamGroup>
  </FCParamGroup>
</FCParameters>
""",
            encoding="utf-8",
        )

        env = os.environ.copy()
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        env["HOME"] = str(isolated_home)
        env["XDG_CONFIG_HOME"] = str(isolated_config)
        env["XDG_DATA_HOME"] = str(isolated_data)
        env["XDG_CACHE_HOME"] = str(isolated_cache)
        env["TMPDIR"] = str(isolated_tmp)
        env["FREECAD_USER_HOME"] = str(isolated_fc_home)
        env["MAXPROFRAME_USER_PROFILES_DIR"] = str(isolated_profiles)
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["FREECAD_QT_QPA_PLATFORM"] = "offscreen"
        env["FF_ROOT"] = str(repo_root)
        env["FF_REPORTS"] = str(reports_dir)
        env["FF_TARGET"] = args.target
        if WINDOWS:
            env.update(windows_profile_env(isolated_home, isolated_tmp))
        env.pop("FF_TEST", None)
        if args.test is not None:
            env["FF_TEST"] = ",".join(args.test)
        env.pop("FF_SHARD", None)
        if args.shard is not None:
            env["FF_SHARD"] = args.shard
            sys.stdout.write(f"run_tests: shard {args.shard}\n")
            sys.stdout.flush()
        env.pop("FF_SHUFFLE_SEED", None)
        if args.shuffle_seed is not None:
            env["FF_SHUFFLE_SEED"] = str(args.shuffle_seed)
            sys.stdout.write(f"run_tests: shuffle seed {args.shuffle_seed}\n")
            sys.stdout.flush()
        env.pop("FF_NATIVE_DIAGNOSTICS", None)
        if args.native_diagnostics:
            env["FF_NATIVE_DIAGNOSTICS"] = "1"

        # Reproduce official AppRun environment bootstrap when launched via AppRun without executing AppRun script
        if is_apprun_layout and appimage_dist_root:
            env["PREFIX"] = str(appimage_dist_root / "usr")
            env["PYTHONHOME"] = str(appimage_dist_root / "usr")
            env["PATH_TO_FREECAD_LIBDIR"] = str(appimage_dist_root / "usr" / "lib")
            env["SSL_CERT_FILE"] = str(appimage_dist_root / "usr" / "ssl" / "cacert.pem")
            env["GIT_SSL_CAINFO"] = str(appimage_dist_root / "usr" / "ssl" / "cacert.pem")
            env["FONTCONFIG_FILE"] = "/etc/fonts/fonts.conf"
            env["FONTCONFIG_PATH"] = "/etc/fonts"

        # Launch native binary without -platform argument (FreeCAD Boost CLI rejects -platform)
        cmd = [
            str(target_bin),
            "--user-cfg",
            str(user_cfg),
            str(macro_path),
        ]

        native = None
        if args.native_diagnostics:
            import native_diagnostics as native

            try:
                cmd, env = native.prepare(cmd, env, scratch, reports_dir)
            except RuntimeError as exc:
                sys.stderr.write(f"run_tests error: {exc}.\n")
                sys.exit(1)

        def replay_hint():
            if args.shuffle_seed is not None:
                sys.stderr.write(f"run_tests: replay with --shuffle-seed {args.shuffle_seed}\n")

        timed_out = False
        proc = subprocess.Popen(
            cmd,
            cwd=repo_root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            **launch_options(),
        )

        try:
            stdout_text, stderr_text = proc.communicate(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            if native is not None:
                native.kill_inferior(reports_dir, proc.pid)
            else:
                # The child is FreeCAD itself (not gdb, as under --native-diagnostics): ask it for its stacks.
                request_stack_dump(proc, reports_dir / "python-stacks.log")
            kill_process_tree(proc)
            stdout_text, stderr_text = proc.communicate()

        if native is not None:
            native.kill_inferior(reports_dir, proc.pid)
        write_bounded_file(reports_dir / "stdout.log", stdout_text)
        write_bounded_file(reports_dir / "stderr.log", stderr_text)

        if timed_out:
            killed = "process tree" if WINDOWS else "process group"
            sys.stderr.write(f"run_tests error: FreeCAD process timed out after {args.timeout}s (killed {killed}).\n")
            replay_hint()
            sys.exit(124)

        def diagnose_crash():
            """Diagnostic only: any failure here must not change the runner's exit status."""
            try:
                import crash_diagnosis

                if not crash_diagnosis.is_crash(proc.returncode, reports_dir):
                    return
                test_id = crash_diagnosis.inflight_test(crash_diagnosis.read_text(reports_dir / "tests.log"))
                if args.no_crash_rerun:
                    note = "rerun disabled by --no-crash-rerun."
                elif native is not None:
                    note = "rerun skipped: --native-diagnostics already runs under gdb."
                elif args.shuffle_seed is not None:
                    note = crash_diagnosis.rerun_under_gdb(
                        cmd,
                        env,
                        test_id,
                        reports_dir,
                        scratch,
                        timeout=crash_diagnosis.seeded_timeout(args.timeout),
                        shuffle_seed=args.shuffle_seed,
                    )
                elif test_id is None:
                    note = "rerun skipped: no unfinished test was found in tests.log."
                elif not valid_test_selector(test_id):
                    note = f"rerun skipped: {test_id} is not a selectable tests/ test."
                else:
                    note = crash_diagnosis.rerun_under_gdb(cmd, env, test_id, reports_dir, scratch)
                plain, markdown = crash_diagnosis.report(args.target, proc.returncode, test_id, stderr_text, note)
                crash_diagnosis.publish(plain, markdown, sys.stderr)
            except Exception as exc:
                sys.stderr.write(f"run_tests crash diagnosis failed: {type(exc).__name__}: {exc}\n")

        if proc.returncode != 0:
            sys.stderr.write(f"run_tests error: FreeCAD child process failed with exit code {proc.returncode}.\n")
            diagnose_crash()
            replay_hint()
            sys.exit(proc.returncode)

        # Validate summary report
        summary_file = reports_dir / "summary.json"
        if not summary_file.is_file():
            sys.stderr.write("run_tests error: summary.json was not generated.\n")
            diagnose_crash()
            replay_hint()
            sys.exit(1)

        try:
            summary = json.loads(summary_file.read_text(encoding="utf-8"))
        except Exception as exc:
            sys.stderr.write(f"run_tests error: Failed to parse summary.json: {exc}\n")
            sys.exit(1)

        if not isinstance(summary, dict):
            sys.stderr.write("run_tests error: summary.json must be a JSON object.\n")
            sys.exit(1)

        required_keys = {"tests", "failures", "errors", "skipped", "successful"}
        missing_keys = required_keys - set(summary.keys())
        if missing_keys:
            sys.stderr.write(f"run_tests error: summary.json missing required keys: {sorted(missing_keys)}\n")
            sys.exit(1)

        if not isinstance(summary["successful"], bool):
            sys.stderr.write("run_tests error: 'successful' field must be an exact boolean.\n")
            sys.exit(1)

        for count_field in ("tests", "failures", "errors", "skipped"):
            val = summary[count_field]
            if type(val) is not int or val < 0:
                sys.stderr.write(
                    f"run_tests error: '{count_field}' field must be a non-negative integer (got {repr(val)}).\n"
                )
                sys.exit(1)

        tests_run = summary["tests"]
        failures = summary["failures"]
        errors = summary["errors"]
        skipped = summary["skipped"]
        successful = summary["successful"]

        if tests_run <= 0:
            sys.stderr.write("run_tests error: Zero tests were executed.\n")
            sys.exit(1)

        if skipped > tests_run:
            sys.stderr.write(
                f"run_tests error: Inconsistent counts: skipped ({skipped}) exceeds total tests ({tests_run}).\n"
            )
            sys.exit(1)

        if failures > 0 or errors > 0 or not successful:
            sys.stderr.write(
                f"run_tests error: Test suite reported failures ({failures}), errors ({errors}), or successful is False.\n"
            )
            replay_hint()
            sys.exit(1)

    sys.stdout.write(f"run_tests: Test suite succeeded ({tests_run} tests executed).\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
