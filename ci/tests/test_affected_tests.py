"""Change-based selection of native test modules: `ci/affected_tests.py` (faster-tests S3)."""

import importlib
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

CI_DIR = pathlib.Path(__file__).resolve().parents[1]


def tool():
    """ci/affected_tests.py, imported when a test uses it."""
    return importlib.import_module("ci.affected_tests")


# A small repository: runtime modules, helpers and test modules with every import form the real tests use.
FAKE_TREE = {
    ".gitignore": "__pycache__/\n",
    "freecad/maxproframe/__init__.py": "",
    "freecad/maxproframe/init_gui.py": "",
    "freecad/maxproframe/core.py": "VALUE = 1\n",
    "freecad/maxproframe/mid.py": "from .core import VALUE\n",
    "freecad/maxproframe/other.py": "",
    "freecad/maxproframe/resources/icons/a.svg": "<svg/>\n",
    "freecad/maxproframe/agent/skill.md": "# skill\n",
    "tests/helper_h.py": "from freecad.maxproframe import mid\n",
    "tests/orphan_helper.py": "",
    "tests/test_direct.py": "import freecad.maxproframe.core\n",
    "tests/test_via_helper.py": "def load():\n    import helper_h\n",
    "tests/test_importlib.py": "import importlib\nimportlib.import_module('freecad.maxproframe.other')\n",
    "tests/test_dynamic.py": "import importlib\n\ndef load(name):\n"
    "    return importlib.import_module('freecad.maxproframe.' + name)\n",
    "tests/test_unrelated.py": "import os\n",
    "ci/run_tests.py": "",
    "docs/guide.md": "",
    "package.xml": "<package/>\n",
}


def make_tree(root, files=FAKE_TREE):
    for relative, text in files.items():
        path = pathlib.Path(root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def git(root, *args):
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    done = subprocess.run(command + list(args), cwd=root, capture_output=True, text=True)
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return done.stdout


def make_repo(root, files=FAKE_TREE):
    """A Git repository whose `main` and `origin/main` hold ``files``, checked out on branch `work`."""
    make_tree(root, files)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(root, "checkout", "-q", "-b", "work")


class TestSelection(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        make_tree(self.root)

    def select(self, *paths):
        return tool().select(self.root, list(paths))

    def test_direct_transitive_and_dynamic_importers_are_selected(self):
        result = self.select("freecad/maxproframe/core.py")
        self.assertIsNone(result.fallback)
        self.assertEqual(result.modules, ["test_direct", "test_dynamic", "test_via_helper"])
        self.assertIn(
            "helper_h -> freecad.maxproframe.mid -> freecad.maxproframe.core", result.reasons["test_via_helper"]
        )
        self.assertIn("dynamic import", result.reasons["test_dynamic"])

    def test_import_module_string_literal_is_an_import(self):
        result = self.select("freecad/maxproframe/other.py")
        self.assertEqual((result.fallback, result.modules), (None, ["test_dynamic", "test_importlib"]))

    def test_changed_test_module_and_helper(self):
        self.assertEqual(self.select("tests/test_unrelated.py").modules, ["test_unrelated"])
        self.assertEqual(self.select("tests/helper_h.py").modules, ["test_via_helper"])

    def test_deleted_test_module_selects_nothing(self):
        self.assertEqual(
            (self.select("tests/test_gone.py").modules, self.select("tests/test_gone.py").fallback), ([], None)
        )

    def test_docs_only_selects_nothing(self):
        result = self.select("docs/guide.md", "odd/tasks/x.md", "README.md", "docs/img.png")
        self.assertEqual((result.modules, result.fallback), ([], None))

    def test_docs_do_not_hide_a_code_change(self):
        self.assertEqual(self.select("docs/guide.md", "tests/test_unrelated.py").modules, ["test_unrelated"])

    def test_unmappable_changes_fall_back_to_the_full_suite(self):
        cases = {
            "freecad/maxproframe/resources/icons/a.svg": "resources",
            "freecad/maxproframe/resources/profiles/x.json": "resources",
            "ci/run_tests.py": "ci/",
            "ci/run-tests.FCMacro": "ci/",
            "freecad/maxproframe/__init__.py": "startup",
            "freecad/maxproframe/init_gui.py": "startup",
            "package.xml": "outside",
            "freecad/maxproframe/agent/skill.md": "unknown file type",
            "tests/orphan_helper.py": "not imported",
            "tests/data/fixture.json": "not a plain importable module",
        }
        for path, words in cases.items():
            with self.subTest(path=path):
                result = self.select(path, "freecad/maxproframe/core.py")
                self.assertEqual(result.modules, [])
                self.assertIn(path, result.fallback)
                self.assertIn(words, result.fallback)

    def test_unparsable_module_falls_back(self):
        (self.root / "freecad/maxproframe/broken.py").write_text("def (:\n", encoding="utf-8")
        result = self.select("freecad/maxproframe/core.py")
        self.assertIn("freecad/maxproframe/broken.py", result.fallback)


# Tests that reach runtime modules, docs and data without an import statement, and a runtime subpackage.
HIDDEN_TREE = {
    "freecad/maxproframe/__init__.py": "",
    "freecad/maxproframe/core.py": "",
    "freecad/maxproframe/listed.py": "",
    "freecad/maxproframe/fixture_target.py": "",
    "freecad/maxproframe/patched.py": "",
    "freecad/maxproframe/pkg/__init__.py": "from . import sibling\nfrom .leaf import x\n",
    "freecad/maxproframe/pkg/sibling.py": "",
    "freecad/maxproframe/pkg/leaf.py": "x = 1\n",
    "tests/test_child_script.py": 'SCRIPT = """\nimport freecad.maxproframe.core\n'
    'from freecad.maxproframe import (\n    listed,\n)\n"""\n',
    "tests/test_fixture.py": 'XML = \'<Python module="freecad.maxproframe.fixture_target" class="X"/>\'\n',
    "tests/test_concat.py": 'SCRIPT = """\nfor name in NAMES:\n'
    '    importlib.import_module("freecad.maxproframe." + name)\n"""\n',
    "tests/test_fstring.py": 'def name(x):\n    return f"freecad.maxproframe.{x}"\n',
    "tests/test_by_path.py": 'ROOT = Path(__file__).parents[1] / "freecad" / "maxproframe"\n'
    'TEXT = (ROOT / "core.py").read_text()\n',
    "tests/test_resource_path.py": 'ICON = "freecad/maxproframe/resources/icons/a.svg"\n',
    "tests/test_doc_parts.py": 'DOC = REPO / "docs" / "guide.md"\n',
    "tests/test_doc_literal.py": 'TEXT = open("docs/sub/other.md").read()\n',
    "tests/test_doc_dir.py": 'PAGES = (REPO / "docs").glob("*.md")\n',
    "tests/test_data.py": 'DATA = HERE / "data" / "sample.FCStd"\n',
    "tests/test_docstring.py": '"""Prose: freecad.maxproframe.core, freecad/maxproframe, docs/guide.md."""\n',
    "tests/test_pkg.py": "import freecad.maxproframe.pkg\n",
    "tests/test_patch_target.py": 'TARGET = "freecad.maxproframe.patched.Thing.method"\n',
    "tests/test_pkg_child.py": "from freecad.maxproframe.pkg.leaf import x\n",
    "docs/guide.md": "",
    "docs/sub/other.md": "",
    "docs/unread.md": "",
    "tests/data/sample.FCStd": "x",
    "tests/data/unknown.FCStd": "x",
}
# Every runtime module reaches them: a computed module name or package files read by path.
EVERY_RUNTIME_MODULE = {"test_by_path", "test_concat", "test_fstring"}


class TestHiddenDependencies(unittest.TestCase):
    """S3: string scripts, fixtures, computed names, package paths, docs and data that tests read."""

    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        make_tree(self.root, HIDDEN_TREE)

    def selected(self, *paths):
        result = tool().select(self.root, list(paths))
        self.assertIsNone(result.fallback)
        return set(result.modules)

    def test_a_dotted_target_in_a_string_reaches_its_module_and_packages(self):
        """A mock.patch target names package.module.Class.method: a change to the module selects the test."""
        self.assertIn("test_patch_target", self.selected("freecad/maxproframe/patched.py"))

    def test_a_module_named_in_a_string_is_an_import(self):
        self.assertEqual(self.selected("freecad/maxproframe/core.py"), {"test_child_script"} | EVERY_RUNTIME_MODULE)
        self.assertEqual(self.selected("freecad/maxproframe/listed.py"), {"test_child_script"} | EVERY_RUNTIME_MODULE)
        self.assertEqual(
            self.selected("freecad/maxproframe/fixture_target.py"), {"test_fixture"} | EVERY_RUNTIME_MODULE
        )

    def test_docstrings_and_resource_paths_are_not_dependencies(self):
        selected = self.selected("freecad/maxproframe/core.py", "docs/guide.md")
        self.assertNotIn("test_docstring", selected)
        self.assertNotIn("test_resource_path", selected)

    def test_docs_a_test_reads_select_it(self):
        result = tool().select(self.root, ["docs/guide.md"])
        self.assertEqual(result.modules, ["test_doc_dir", "test_doc_parts"])
        self.assertEqual(result.reasons["test_doc_parts"], "docs/guide.md (changed)")
        self.assertEqual(self.selected("docs/sub/other.md"), {"test_doc_dir", "test_doc_literal"})
        self.assertEqual(self.selected("docs/unread.md"), {"test_doc_dir"})

    def test_a_docs_glob_in_one_literal_selects_its_reader(self):
        make_tree(
            self.root,
            {
                "tests/test_glob.py": 'PAGES = glob.glob("docs/*.md")\n',
                "tests/test_glob_deep.py": 'PAGES = REPO.glob("../docs/**/*.md")\n',
                "tests/test_glob_sub.py": 'PAGES = REPO.glob("docs/sub/o*.md")\n',
            },
        )
        self.assertEqual(self.selected("docs/unread.md"), {"test_doc_dir", "test_glob", "test_glob_deep"})
        self.assertLessEqual({"test_glob_deep", "test_glob_sub"}, self.selected("docs/sub/other.md"))
        self.assertEqual(self.selected("odd/tasks/x.md"), set())

    def test_test_data_selects_the_tests_naming_it_and_unknown_data_falls_back(self):
        self.assertEqual(self.selected("tests/data/sample.FCStd"), {"test_data"})
        result = tool().select(self.root, ["tests/data/unknown.FCStd"])
        self.assertEqual(result.modules, [])
        self.assertIn("tests/data/unknown.FCStd is test infrastructure", result.fallback)

    def test_package_init_has_the_package_name_and_its_relative_imports_resolve_against_it(self):
        self.assertEqual(tool().module_name("freecad/maxproframe/pkg/__init__.py"), "freecad.maxproframe.pkg")
        for path in ("freecad/maxproframe/pkg/sibling.py", "freecad/maxproframe/pkg/leaf.py"):
            with self.subTest(path=path):
                # Importing pkg.leaf runs pkg/__init__.py first, so test_pkg_child reaches the sibling too.
                self.assertEqual(self.selected(path), {"test_pkg", "test_pkg_child"} | EVERY_RUNTIME_MODULE)


class TestRealTreeHiddenDependencies(unittest.TestCase):
    """S3: tests that reach runtime code or docs without an import statement are still selected."""

    ROOT = pathlib.Path(__file__).resolve().parents[2]

    def assertRuns(self, path, test):
        result = tool().select(self.ROOT, [path])
        self.assertIsNone(result.fallback, f"{path} must be mapped, not run the full suite")
        self.assertIn(test, result.modules, f"{path} must select {test}")

    def test_a_full_suite_fallback_does_not_count_as_a_selection(self):
        with self.assertRaisesRegex(AssertionError, "ci/ test infrastructure"):
            self.assertRuns("ci/run_tests.py", "test_headless_import")

    def test_child_process_imports_select_the_headless_tests(self):
        for name in ("describe", "drill_hole", "tab_interlock", "folded_corner"):
            self.assertRuns(f"freecad/maxproframe/{name}.py", "test_headless_import")
        for name in ("drill_hole", "create_notch_tool", "tab_interlock", "folded_corner"):
            self.assertRuns(f"freecad/maxproframe/{name}.py", "test_headless_trims")

    def test_the_scripting_doc_runs_its_test(self):
        self.assertRuns("docs/scripting.md", "test_scripting_doc")
        self.assertRuns("freecad/maxproframe/describe.py", "test_scripting_doc")

    def test_source_read_by_path_selects_its_reader(self):
        self.assertRuns("freecad/maxproframe/library_manager_dialog.py", "test_library_translations")

    def test_a_module_named_in_a_fixture_selects_its_test(self):
        self.assertRuns("freecad/maxproframe/parametric_line.py", "test_section_asset_guard_callers")


class TestChangedPathsAndCommand(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        make_repo(self.root)
        (self.root / "ci/affected_tests.py").write_text((CI_DIR / "affected_tests.py").read_text(), encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "tool")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.root, "update-ref", "refs/heads/main", "HEAD")

    def command(self, *args):
        return subprocess.run(
            [sys.executable, str(self.root / "ci/affected_tests.py"), *args],
            cwd=self.root,
            capture_output=True,
            text=True,
        )

    def test_committed_uncommitted_and_untracked_changes(self):
        (self.root / "freecad/maxproframe/core.py").write_text("VALUE = 2\n", encoding="utf-8")
        git(self.root, "commit", "-qam", "core")
        (self.root / "freecad/maxproframe/other.py").write_text("X = 1\n", encoding="utf-8")
        (self.root / "tests/test_new.py").write_text("", encoding="utf-8")
        self.assertEqual(
            tool().changed_paths(self.root, "origin/main"),
            ["freecad/maxproframe/core.py", "freecad/maxproframe/other.py", "tests/test_new.py"],
        )
        done = self.command()
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(
            done.stdout.splitlines(), ["test_direct", "test_dynamic", "test_importlib", "test_new", "test_via_helper"]
        )

    def test_explicit_paths_explain_and_fallback(self):
        done = self.command("--explain", "--paths", "freecad/maxproframe/mid.py")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(
            done.stdout.splitlines(),
            [
                "test_dynamic: dynamic import -> freecad.maxproframe.mid (changed)",
                "test_via_helper: helper_h -> freecad.maxproframe.mid (changed)",
            ],
        )
        done = self.command("--paths", "ci/run_tests.py")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(
            done.stdout, "full suite: ci/run_tests.py is ci/ test infrastructure (runner, macro, diagnostics)\n"
        )

    def test_no_change_selects_nothing(self):
        done = self.command("--base", "main")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "no test module is affected\n", ""))

    def test_unknown_base_is_an_error(self):
        done = self.command("--base", "no-such-ref")
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("affected_tests error: cannot diff against no-such-ref", done.stderr)

    def test_an_empty_base_is_an_error(self):
        """Git reads "...HEAD" as HEAD...HEAD: the committed changes would be left out without a word."""
        for base in ("", " "):
            done = self.command("--base", base)
            self.assertEqual((done.returncode, done.stdout), (1, ""))
            self.assertIn("affected_tests error: the base ref is empty", done.stderr)

    def test_help_documents_the_options(self):
        done = self.command("--help")
        self.assertEqual(done.returncode, 0)
        text = " ".join(done.stdout.split())
        for words in ("--base BASE", "origin/main", "--paths PATH", "--explain"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
