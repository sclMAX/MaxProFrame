"""Public selector envelope and native-free macro dispatch contracts."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from ci.tests import test_affected_tests, test_policy


class TestSelection(unittest.TestCase):
    def setUp(self):
        self.fixture = test_policy.TestRunTestsPolicy()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.work = self.fixture.work_dir

    def run_host(self, selector=None, env=None):
        command = [
            sys.executable,
            str(test_policy.CI_DIR / "run_tests.py"),
            "--freecad-bin",
            str(self.fixture.fake_bin),
            "--reports",
            str(self.fixture.reports_dir),
        ]
        if selector is not None:
            command += ["--test", selector]
        return subprocess.run(command, env=dict(os.environ, **(env or {})), capture_output=True, text=True)

    def passing_env(self, dump):
        summary = dict(tests=1, failures=0, errors=0, skipped=0, successful=True)
        return dict(
            FAKE_ENV_DUMP=str(dump),
            FF_TEST="test_inherited",
            FAKE_SUMMARY_PATH=str(self.fixture.reports_dir / "summary.json"),
            FAKE_SUMMARY_CONTENT=json.dumps(summary),
        )

    def run_args(self, *args, env=None, script=None):
        command = [
            sys.executable,
            str(script or test_policy.CI_DIR / "run_tests.py"),
            "--freecad-bin",
            str(self.fixture.fake_bin),
            "--reports",
            str(self.fixture.reports_dir),
            *args,
        ]
        return subprocess.run(command, env=dict(os.environ, **(env or {})), capture_output=True, text=True)

    def test_repeated_test_option_forwards_every_selector(self):
        dump = self.work / "env.json"
        proc = self.run_args(
            "--test", "test_a", "--test", "test_b.Case", "--test", "test_c.Case.m", env=self.passing_env(dump)
        )
        self.assertEqual(
            (proc.returncode, proc.stdout, proc.stderr),
            (0, "run_tests: Test suite succeeded (1 tests executed).\n", ""),
        )
        self.assertEqual(json.loads(dump.read_text())["FF_TEST"], "test_a,test_b.Case,test_c.Case.m")

    def test_one_invalid_selector_among_several_is_rejected_before_launch(self):
        dump = self.work / "launched.json"
        proc = self.run_args("--test", "test_a", "--test", "os.path", env=dict(FAKE_ENV_DUMP=str(dump)))
        self.assertEqual((proc.returncode, proc.stdout), (2, ""))
        self.assertIn("--test must be", proc.stderr)
        self.assertFalse(dump.exists())

    def test_affected_and_test_are_mutually_exclusive(self):
        dump = self.work / "launched.json"
        proc = self.run_args("--affected", "--test", "test_a", env=dict(FAKE_ENV_DUMP=str(dump)))
        self.assertEqual((proc.returncode, proc.stdout), (2, ""))
        self.assertIn("not allowed with argument", proc.stderr)
        self.assertFalse(dump.exists())

    def test_stale_durations_are_removed_before_a_run(self):
        stale = [self.fixture.reports_dir / name for name in ("durations.json", "durations.jsonl")]
        for path in stale:
            path.write_text("stale", encoding="utf-8")
        proc = self.run_args(env=dict(FAKE_EXIT_CODE="7"))
        self.assertEqual(proc.returncode, 7)
        self.assertEqual([], [path.name for path in stale if path.exists()])

    def test_help_documents_test_and_affected(self):
        done = subprocess.run(
            [sys.executable, str(test_policy.CI_DIR / "run_tests.py"), "--help"], capture_output=True, text=True
        )
        self.assertEqual(done.returncode, 0)
        text = " ".join(done.stdout.split())
        for words in ("--test TEST", "repeat", "--affected [BASE]", "origin/main", "full suite", "nothing"):
            self.assertIn(words, text)

    def test_explicit_selection_and_default_environment(self):
        dump = self.work / "env.json"
        summary = dict(tests=1, failures=0, errors=0, skipped=0, successful=True)
        env = dict(
            FAKE_ENV_DUMP=str(dump),
            FF_TEST="test_inherited",
            FAKE_SUMMARY_PATH=str(self.fixture.reports_dir / "summary.json"),
            FAKE_SUMMARY_CONTENT=json.dumps(summary),
        )
        for selector in ("test_example", "test_example.Case", "test_example.Case.test_ok", None):
            with self.subTest(selector=selector):
                proc = self.run_host(selector, env)
                self.assertEqual(
                    (proc.returncode, proc.stdout, proc.stderr),
                    (0, "run_tests: Test suite succeeded (1 tests executed).\n", ""),
                )
                child = json.loads(dump.read_text())
                self.assertEqual(child.get("FF_TEST"), selector)

    def test_invalid_selection_preserves_reports_without_launch(self):
        sentinel = self.fixture.reports_dir / "summary.json"
        dump = self.work / "launched.json"
        for selector in ("", "../test_x", "test_x/py", "os.path", "test_x..Case", " test_x", "test_x.C.m.extra"):
            with self.subTest(selector=selector):
                sentinel.write_text("sentinel")
                proc = self.run_host(selector, dict(FAKE_ENV_DUMP=str(dump)))
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertIn("--test must be", proc.stderr)
                self.assertEqual(sentinel.read_text(), "sentinel")
                self.assertFalse(dump.exists())

    def test_macro_dispatch_preserves_outcomes(self):
        root = self.work / "fixture"
        tests = root / "tests"
        tests.mkdir(parents=True)
        (tests / "test_selected.py").write_text(
            "import unittest\nclass Case(unittest.TestCase):\n"
            " def test_ok(self): pass\n"
            " def test_fail(self): self.fail('selected failure')\n"
            " def test_error(self): raise RuntimeError('selected error')\n"
        )
        (tests / "test_other.py").write_text(
            "import unittest\nclass Other(unittest.TestCase):\n def test_other(self): pass\n"
        )
        driver = self.work / "macro_driver.py"
        driver.write_text(
            "import os, sys, types, runpy\n"
            "sys.modules['FreeCAD'] = types.SimpleNamespace(Version=lambda: ['1','1','4'])\n"
            "for name in ('FreeCADGui', 'Part', 'freecad'):\n"
            " sys.modules[name] = types.ModuleType(name)\n"
            "sys.modules['freecad'].__path__ = []\n"
            "sys.version_info = (3,11,0)\n"
            "runpy.run_path(sys.argv[1])\n"
        )
        cases = [
            (None, 4, 1, 1),
            ("test_selected", 3, 1, 1),
            ("test_selected.Case", 3, 1, 1),
            ("test_selected.Case.test_ok", 1, 0, 0),
            ("test_selected.Case.test_fail", 1, 1, 0),
            ("test_selected.Case.test_error", 1, 0, 1),
            ("test_missing", 1, 0, 1),
            ("test_selected.Unknown", 1, 0, 1),
            ("test_selected.Case.test_missing", 1, 0, 1),
            ("test_selected.Case.test_ok,test_other", 2, 0, 0),
            ("test_other,test_selected.Case.test_fail", 2, 1, 0),
        ]
        for selector, count, failures, errors in cases:
            with self.subTest(selector=selector):
                env = dict(os.environ, FF_ROOT=str(root), FF_REPORTS=str(self.fixture.reports_dir), FF_TARGET="stable")
                env.pop("FF_TEST", None)
                if selector is not None:
                    env["FF_TEST"] = selector
                proc = subprocess.run(
                    [sys.executable, str(driver), str(test_policy.CI_DIR / "run-tests.FCMacro")],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                summary = json.loads((self.fixture.reports_dir / "summary.json").read_text())
                self.assertEqual((summary["tests"], summary["failures"], summary["errors"]), (count, failures, errors))
                self.assertEqual(summary["skipped"], 0)
                self.assertEqual(proc.returncode, int(bool(failures or errors)))
                self.assertEqual(proc.stderr, "")
                self.assertEqual(json.loads(proc.stdout), summary)

    def test_selection_does_not_import_unrelated_packages(self):
        root = self.work / "local"
        tests = root / "tests"
        package = tests / "test_unrelated"
        package.mkdir(parents=True)
        marker = self.work / "imported"
        (package / "__init__.py").write_text(f"open({str(marker)!r}, 'w').close()\n")
        (tests / "test_local.py").write_text(
            "import unittest\nclass Case(unittest.TestCase):\n def test_ok(self): pass\n"
        )
        import io

        from ci.run_tests import selected_suite

        self.addCleanup(lambda: sys.path.remove(str(tests.resolve())))
        self.addCleanup(lambda: sys.modules.pop("test_local", None))
        suite = selected_suite(tests, "test_local.Case.test_ok")
        result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.testsRun, 1)
        self.assertFalse(marker.exists())


class TestAffectedOption(unittest.TestCase):
    """`run_tests.py --affected [BASE]` in a fake repository holding a copy of the runner."""

    def setUp(self):
        self.fixture = test_policy.TestRunTestsPolicy()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        test_affected_tests.make_tree(self.root)
        for name in ("run_tests.py", "affected_tests.py", "targets.json", "run-tests.FCMacro"):
            shutil.copy(test_policy.CI_DIR / name, self.root / "ci" / name)
        test_affected_tests.make_repo(self.root, {})
        self.dump = self.fixture.work_dir / "env.json"
        self.sentinel = self.fixture.reports_dir / "summary.json"

    def run_affected(self, *args):
        summary = dict(tests=1, failures=0, errors=0, skipped=0, successful=True)
        env = dict(
            os.environ,
            FAKE_ENV_DUMP=str(self.dump),
            FF_TEST="test_inherited",
            FAKE_SUMMARY_PATH=str(self.sentinel),
            FAKE_SUMMARY_CONTENT=json.dumps(summary),
        )
        command = [
            sys.executable,
            str(self.root / "ci/run_tests.py"),
            "--freecad-bin",
            str(self.fixture.fake_bin),
            "--reports",
            str(self.fixture.reports_dir),
            *args,
        ]
        return subprocess.run(command, env=env, capture_output=True, text=True)

    def change(self, relative, commit=True):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# changed\n", encoding="utf-8")
        if commit:
            test_affected_tests.git(self.root, "add", "-A")
            test_affected_tests.git(self.root, "commit", "-qm", "change")

    def test_selected_modules_are_forwarded_against_the_default_base(self):
        self.change("freecad/maxproframe/other.py")
        self.change("tests/test_unrelated.py", commit=False)
        proc = self.run_affected("--affected", "--shard", "1/2")
        self.assertEqual(proc.stderr, "")
        self.assertEqual(
            (proc.returncode, proc.stdout),
            (
                0,
                "run_tests: affected test modules (base origin/main): test_dynamic, test_importlib, test_unrelated\n"
                "run_tests: shard 1/2\nrun_tests: Test suite succeeded (1 tests executed).\n",
            ),
        )
        child = json.loads(self.dump.read_text())
        self.assertEqual((child["FF_TEST"], child["FF_SHARD"]), ("test_dynamic,test_importlib,test_unrelated", "1/2"))

    def test_docs_only_runs_nothing(self):
        self.change("docs/guide.md")
        self.sentinel.write_text("sentinel")
        proc = self.run_affected("--affected", "main")
        self.assertEqual(
            (proc.returncode, proc.stdout, proc.stderr),
            (0, "run_tests: no test module is affected by the changes since main; nothing to run.\n", ""),
        )
        self.assertFalse(self.dump.exists())
        self.assertEqual(self.sentinel.read_text(), "sentinel")

    def test_unmappable_change_runs_the_full_suite(self):
        self.change("freecad/maxproframe/resources/icons/a.svg")
        proc = self.run_affected("--affected")
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        self.assertTrue(proc.stdout.startswith("run_tests: full suite: freecad/maxproframe/resources/icons/a.svg "))
        self.assertNotIn("FF_TEST", json.loads(self.dump.read_text()))

    def test_unknown_base_is_an_error_before_launch(self):
        proc = self.run_affected("--affected", "no-such-ref")
        self.assertEqual((proc.returncode, proc.stdout), (1, ""))
        self.assertIn("run_tests error: cannot diff against no-such-ref", proc.stderr)
        self.assertFalse(self.dump.exists())


class TestSelectedShards(unittest.TestCase):
    def test_shards_partition_a_multi_module_selection(self):
        import io

        from ci.run_tests import flatten_suite, selected_suite

        tests = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tests)
        for module in ("test_m1", "test_m2", "test_m3"):
            (tests / f"{module}.py").write_text(
                "import unittest\nclass Case(unittest.TestCase):\n def test_a(self): pass\n def test_b(self): pass\n"
            )
            self.addCleanup(sys.modules.pop, module, None)
        self.addCleanup(lambda: [sys.path.remove(p) for p in list(sys.path) if p == str(tests.resolve())])

        def ids(suite):
            return [test.id() for test in flatten_suite(suite)]

        selection = "test_m1,test_m3"
        whole = ids(selected_suite(tests, selection))
        self.assertEqual(
            whole, ["test_m1.Case.test_a", "test_m1.Case.test_b", "test_m3.Case.test_a", "test_m3.Case.test_b"]
        )
        parts = ids(selected_suite(tests, selection, shard=(1, 2))) + ids(
            selected_suite(tests, selection, shard=(2, 2))
        )
        self.assertEqual(sorted(parts), sorted(whole))
        result = unittest.TextTestRunner(stream=io.StringIO()).run(selected_suite(tests, selection))
        self.assertEqual(result.testsRun, 4)

    def test_repeated_selectors_run_each_test_once_in_first_seen_order(self):
        import io

        from ci.run_tests import flatten_suite, selected_suite

        tests = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tests)
        for module in ("test_m1", "test_m2"):
            (tests / f"{module}.py").write_text(
                "import unittest\nclass Case(unittest.TestCase):\n def test_a(self): pass\n def test_b(self): pass\n"
            )
            self.addCleanup(sys.modules.pop, module, None)
        self.addCleanup(lambda: [sys.path.remove(p) for p in list(sys.path) if p == str(tests.resolve())])

        def ids(selection):
            return [test.id() for test in flatten_suite(selected_suite(tests, selection))]

        self.assertEqual(ids("test_m1,test_m1"), ["test_m1.Case.test_a", "test_m1.Case.test_b"])
        self.assertEqual(
            ids("test_m1.Case.test_b,test_m2.Case.test_a,test_m1,test_m2.Case"),
            ["test_m1.Case.test_b", "test_m2.Case.test_a", "test_m1.Case.test_a", "test_m2.Case.test_b"],
        )
        result = unittest.TextTestRunner(stream=io.StringIO()).run(selected_suite(tests, "test_m1,test_m1.Case"))
        self.assertEqual((result.testsRun, result.wasSuccessful()), (2, True))
        # Distinct modules that fail to import keep one error each, as before.
        for module in ("test_bad1", "test_bad2"):
            (tests / f"{module}.py").write_text("raise RuntimeError('broken')\n")
            self.addCleanup(sys.modules.pop, module, None)
        result = unittest.TextTestRunner(stream=io.StringIO()).run(selected_suite(tests, "test_bad1,test_bad2"))
        self.assertEqual((result.testsRun, len(result.errors)), (2, 2))

    def test_only_a_test_of_an_earlier_selector_is_dropped(self):
        import io

        from ci.run_tests import flatten_suite, selected_suite

        tests = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tests)
        (tests / "test_variants.py").write_text(
            "import unittest\n"
            "class Case(unittest.TestCase):\n"
            " def __init__(self, method='runTest', variant=None):\n"
            "  super().__init__(method)\n"
            "  self.variant = variant\n"
            " def test_a(self): pass\n"
            "def load_tests(loader, tests, pattern):\n"
            " return unittest.TestSuite(Case('test_a', variant) for variant in ('x', 'y', 'y'))\n"
        )
        (tests / "test_plain.py").write_text(
            "import unittest\nclass Case(unittest.TestCase):\n def test_a(self): pass\n"
        )
        for module in ("test_variants", "test_plain"):
            self.addCleanup(sys.modules.pop, module, None)
        self.addCleanup(lambda: [sys.path.remove(p) for p in list(sys.path) if p == str(tests.resolve())])

        def variants(selection):
            suite = selected_suite(tests, selection)
            return [getattr(test, "variant", "plain") for test in flatten_suite(suite)]

        # Instances of one selector that share an id all run, as with that selector alone.
        self.assertEqual(variants("test_variants"), ["x", "y", "y"])
        self.assertEqual(variants("test_variants,test_plain"), ["x", "y", "y", "plain"])
        self.assertEqual(variants("test_variants,test_variants"), ["x", "y", "y"])
        # The loader's own instance of the method is not one of the variants.
        self.assertEqual(variants("test_variants.Case.test_a,test_variants"), [None, "x", "y", "y"])
        # Two modules without the class: one error each, although the loader gives both the same id.
        result = unittest.TextTestRunner(stream=io.StringIO()).run(
            selected_suite(tests, "test_variants.Missing,test_plain.Missing")
        )
        self.assertEqual((result.testsRun, len(result.errors)), (2, 2))
        self.assertIn("test_variants", result.errors[0][1])
        self.assertIn("test_plain", result.errors[1][1])
