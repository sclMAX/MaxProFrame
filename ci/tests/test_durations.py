"""Every native run writes each test's duration to its reports directory and lists the slowest ones (S2).

The macro runs against a fixture suite with fake FreeCAD modules, as in test_immediate_failures.py.
"""

import json
import os
import re
import subprocess
import sys
import unittest

import test_policy

SLOW_MODULE = (
    "import time, unittest\n"
    "class Slow(unittest.TestCase):\n"
    " @classmethod\n"
    " def setUpClass(cls): time.sleep(0.3)\n"
    " def setUp(self): time.sleep(0.15)\n"
    " def test_fails(self): self.fail('slow-failure')\n"
    " def test_passes(self): pass\n"
)
MIXED_MODULE = (
    "import time, unittest\n"
    "class Mixed(unittest.TestCase):\n"
    " def test_errors(self): raise RuntimeError('boom')\n"
    " def test_skipped(self): self.skipTest('not here')\n"
    " def test_subtest_fails(self):\n"
    "  with self.subTest(case=1): self.fail('sub')\n"
    " def test_sleeps(self): time.sleep(0.05)\n"
)
FILLER_MODULE = (
    "import unittest\nclass Filler(unittest.TestCase):\n def test_one(self): pass\n def test_two(self): pass\n"
)
ROW = re.compile(r"^\s+(\d+\.\d{3})s  (\S+)$")


class DurationsTest(unittest.TestCase):
    def setUp(self):
        self.fixture = test_policy.TestRunTestsPolicy()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.work = self.fixture.work_dir
        self.root = self.work / "fixture"
        self.reports = self.fixture.reports_dir
        tests = self.root / "tests"
        tests.mkdir(parents=True)
        (tests / "test_mod_a.py").write_text(SLOW_MODULE)
        (tests / "test_mod_b.py").write_text(MIXED_MODULE)
        for number in range(10):
            (tests / f"test_filler_{number:02d}.py").write_text(FILLER_MODULE)
        self.driver = self.work / "macro_driver.py"
        self.driver.write_text(
            "import os, sys, types, runpy\n"
            "sys.modules['FreeCAD'] = types.SimpleNamespace(Version=lambda: ['1','1','4'])\n"
            "for name in ('FreeCADGui', 'Part', 'freecad'):\n"
            " sys.modules[name] = types.ModuleType(name)\n"
            "sys.modules['freecad'].__path__ = []\n"
            "sys.version_info = (3,11,0)\n"
            "runpy.run_path(sys.argv[1])\n"
        )

    def run_macro(self):
        env = dict(os.environ, FF_ROOT=str(self.root), FF_REPORTS=str(self.reports), FF_TARGET="stable")
        for name in ("FF_SHARD", "FF_TEST", "FF_SHUFFLE_SEED"):
            env.pop(name, None)
        proc = subprocess.run(
            [sys.executable, str(self.driver), str(test_policy.CI_DIR / "run-tests.FCMacro")],
            env=env,
            capture_output=True,
            text=True,
        )
        log = (self.reports / "tests.log").read_text()
        # The fixture suite fails on purpose: the verdict is the suite's, whatever the recorder does.
        self.assertEqual(1, proc.returncode, log + proc.stderr)
        self.assertIn("FAILED (failures=2, errors=1, skipped=1)", log.splitlines())
        summary = json.loads((self.reports / "summary.json").read_text())
        self.assertEqual(
            (26, 2, 1, False), (summary["tests"], summary["failures"], summary["errors"], summary["successful"])
        )
        return proc, log

    def durations(self):
        return json.loads((self.reports / "durations.json").read_text())

    def section(self, log, header):
        """The rows printed under the first line of ``log`` starting with ``header``."""
        lines = log.splitlines()
        start = next((n for n, line in enumerate(lines) if line.startswith(header)), None)
        self.assertIsNotNone(start, f"{header!r} is not in tests.log:\n{log}")
        rows = []
        for line in lines[start + 1 :]:
            match = ROW.match(line)
            if not match:
                break
            rows.append((float(match.group(1)), match.group(2)))
        return lines[start], rows

    def test_each_test_is_recorded_with_its_module_class_outcome_and_time_including_set_up(self):
        proc, _ = self.run_macro()
        self.assertEqual("", proc.stderr)

        tests = {row["id"]: row for row in self.durations()["tests"]}
        self.assertEqual(26, len(tests))
        outcomes = {
            "test_mod_a.Slow.test_fails": "fail",
            "test_mod_a.Slow.test_passes": "pass",
            "test_mod_b.Mixed.test_errors": "error",
            "test_mod_b.Mixed.test_skipped": "skip",
            "test_mod_b.Mixed.test_subtest_fails": "fail",
            "test_mod_b.Mixed.test_sleeps": "pass",
            "test_filler_03.Filler.test_two": "pass",
        }
        for test_id, outcome in outcomes.items():
            row = tests[test_id]
            self.assertEqual(outcome, row["outcome"], test_id)
            self.assertEqual(test_id.rsplit(".", 2)[0], row["module"])
            self.assertEqual(test_id.rsplit(".", 2)[1], row["class"])
            self.assertIsInstance(row["seconds"], float)
        # setUp runs inside the test's time; setUpClass goes to the class fixture. Test and fixture times are disjoint
        # intervals, so the fixture holding the whole setUpClass sleep proves the test does not: lower bounds only,
        # which a loaded runner cannot break.
        self.assertGreaterEqual(tests["test_mod_a.Slow.test_fails"]["seconds"], 0.15)
        slow = next(row for row in self.durations()["modules"] if row["module"] == "test_mod_a")
        self.assertGreaterEqual(slow["fixture_seconds"], 0.3)
        self.assertGreaterEqual(tests["test_mod_b.Mixed.test_sleeps"]["seconds"], 0.05)
        # durations.jsonl holds the same tests, one line each, in run order.
        lines = [json.loads(line) for line in (self.reports / "durations.jsonl").read_text().splitlines()]
        self.assertEqual([row["id"] for row in self.durations()["tests"]], [row["id"] for row in lines])
        self.assertEqual("fail", {row["id"]: row for row in lines}["test_mod_b.Mixed.test_subtest_fails"]["outcome"])

    def test_module_totals_count_tests_and_class_fixtures_and_add_up_to_the_total(self):
        self.run_macro()
        data = self.durations()

        modules = {row["module"]: row for row in data["modules"]}
        self.assertEqual(12, len(modules))
        slow = modules["test_mod_a"]
        self.assertEqual(2, slow["tests"])
        self.assertGreaterEqual(slow["fixture_seconds"], 0.3, "setUpClass is the class fixture's time")
        self.assertGreaterEqual(slow["seconds"], 0.6)
        self.assertEqual([row["module"] for row in data["modules"]][0], "test_mod_a", "slowest module first")
        self.assertAlmostEqual(data["total_seconds"], sum(row["seconds"] for row in data["modules"]), places=2)
        tests_and_fixtures = sum(row["seconds"] for row in data["tests"]) + sum(
            row["fixture_seconds"] for row in data["modules"]
        )
        self.assertAlmostEqual(data["total_seconds"], tests_and_fixtures, places=2)

    def test_tests_log_ends_with_the_15_slowest_tests_and_the_10_slowest_modules(self):
        proc, log = self.run_macro()

        header, rows = self.section(log, "Slowest tests")
        self.assertEqual("Slowest tests (15 of 26):", header)
        self.assertEqual(15, len(rows))
        self.assertEqual(sorted(rows, key=lambda row: -row[0]), rows)
        self.assertEqual({"test_mod_a.Slow.test_fails", "test_mod_a.Slow.test_passes"}, {r[1] for r in rows[:2]})
        header, rows = self.section(log, "Slowest modules")
        self.assertEqual("Slowest modules (10 of 12):", header)
        self.assertEqual(10, len(rows))
        self.assertEqual(sorted(rows, key=lambda row: -row[0]), rows)
        self.assertEqual("test_mod_a", rows[0][1])
        self.assertRegex(log.splitlines()[-1], r"^Total: \d+\.\d{3}s in 26 tests$")
        # Only tests.log carries it: stdout stays the summary JSON alone, stderr stays for errors.
        self.assertNotIn("Slowest", proc.stdout)
        self.assertNotIn("Slowest", proc.stderr)

    def test_durations_json_replaces_a_stale_one_without_leaving_a_temporary_file(self):
        (self.reports / "durations.json").write_text("stale, not json")
        self.run_macro()

        self.assertEqual(26, len(self.durations()["tests"]))
        self.assertEqual(["durations.json", "durations.jsonl"], sorted(p.name for p in self.reports.glob("durations*")))

    def test_a_run_killed_mid_way_keeps_every_finished_test_in_durations_jsonl(self):
        (self.reports / "durations.jsonl").write_text('{"id": "stale"}\n')
        (self.root / "tests" / "test_zz_killed.py").write_text(
            "import os, signal, unittest\n"
            "class Killed(unittest.TestCase):\n"
            " def test_kill(self): os.kill(os.getpid(), signal.SIGKILL)\n"
        )
        env = dict(os.environ, FF_ROOT=str(self.root), FF_REPORTS=str(self.reports), FF_TARGET="stable")
        for name in ("FF_SHARD", "FF_TEST", "FF_SHUFFLE_SEED"):
            env.pop(name, None)
        proc = subprocess.run(
            [sys.executable, str(self.driver), str(test_policy.CI_DIR / "run-tests.FCMacro")],
            env=env,
            capture_output=True,
            text=True,
        )

        self.assertEqual(-9, proc.returncode)
        self.assertFalse((self.reports / "durations.json").exists())
        rows = [json.loads(line) for line in (self.reports / "durations.jsonl").read_text().splitlines()]
        self.assertEqual(26, len(rows), "every test that finished before the kill, and no stale line")
        self.assertNotIn("test_zz_killed.Killed.test_kill", {row["id"] for row in rows})
        self.assertEqual({"id", "module", "class", "seconds", "outcome"}, set(rows[0]))

    def test_a_run_that_ends_before_its_report_leaves_no_stale_durations(self):
        (self.reports / "durations.json").write_text("{}")
        env = dict(os.environ, FF_ROOT=str(self.root), FF_REPORTS=str(self.reports), FF_TARGET="no-such-target")
        proc = subprocess.run(
            [sys.executable, str(self.driver), str(test_policy.CI_DIR / "run-tests.FCMacro")],
            env=env,
            capture_output=True,
            text=True,
        )

        self.assertEqual(1, proc.returncode)
        self.assertIn("Unsupported test target 'no-such-target'", proc.stderr)
        self.assertFalse((self.reports / "durations.json").exists())

    def test_a_recorder_error_is_logged_and_never_changes_the_run(self):
        (self.reports / "durations.json").mkdir()  # os.replace cannot overwrite a directory
        proc, log = self.run_macro()

        self.assertIn("durations: cannot write", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue((self.reports / "durations.json").is_dir())
        self.assertEqual([], list(self.reports.glob("durations.json.tmp")))
        # The slowest lists do not depend on the file being written.
        self.assertIn("Slowest tests (15 of 26):", log)


if __name__ == "__main__":
    unittest.main()
