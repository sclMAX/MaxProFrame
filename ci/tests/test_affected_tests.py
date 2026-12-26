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

    def test_help_documents_the_options(self):
        done = self.command("--help")
        self.assertEqual(done.returncode, 0)
        text = " ".join(done.stdout.split())
        for words in ("--base BASE", "origin/main", "--paths PATH", "--explain"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
