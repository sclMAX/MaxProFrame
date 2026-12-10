"""Release branch builder (odd/tasks/addons-220-review.md S4): the `release` branch holds only the addon.

tools/build_release_branch.py runs against a throwaway repository, through its command line. It must build a commit
with only package.xml, freecad/, README.md, CHANGELOG.md and LICENSE*, on top of the previous release tip, without
touching the working tree, the index or HEAD, and without pushing (ci-policy S6: no automatic releases).
"""

import hashlib
import importlib.util
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "build_release_branch.py"

PACKAGE_XML = """<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<package format="1" xmlns="https://wiki.freecad.org/Package_Metadata">
  <name>MaxProFrame</name>
  <version>9.8.7</version>
</package>
"""

SOURCE_FILES = {
    "package.xml": PACKAGE_XML,
    "freecad/x.py": "X = 1\n",
    "README.md": "# Addon\n",
    "CHANGELOG.md": "# Changelog\n",
    "LICENSE-Code": "code license\n",
    "LICENSE-Assets": "assets license\n",
    "tests/t.py": "T = 1\n",
    "docs/d.md": "doc\n",
    "ci/c.py": "C = 1\n",
}
RELEASE_FILES = ["CHANGELOG.md", "LICENSE-Assets", "LICENSE-Code", "README.md", "freecad/x.py", "package.xml"]


def isolated_git_env():
    """No user or system git configuration, no inherited repository variables (a hook may set GIT_DIR)."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="Tester",
        GIT_AUTHOR_EMAIL="tester@example.invalid",
        GIT_COMMITTER_NAME="Tester",
        GIT_COMMITTER_EMAIL="tester@example.invalid",
    )
    return env


class ReleaseBranchTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="mpf-release-")
        self.addCleanup(self._tmp.cleanup)
        self.repo = pathlib.Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        self.env = isolated_git_env()
        self.git("init", "-q", "-b", "main")
        for path, content in SOURCE_FILES.items():
            self.write(path, content)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "initial")

    def git(self, *args, cwd=None):
        result = subprocess.run(
            ["git", *args], cwd=cwd or self.repo, env=self.env, capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, f"git {' '.join(args)} failed: {result.stderr}")
        return result.stdout.strip()

    def write(self, path, content):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def tool(self, *args):
        return subprocess.run(
            [sys.executable, str(TOOL), *args],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def ref(self, name="release"):
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{name}"],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        return result.stdout.strip() or None

    def all_refs(self):
        return self.git("for-each-ref", "--format=%(refname) %(objectname)")

    def tree_files(self, rev):
        return self.git("ls-tree", "-r", "--name-only", rev).splitlines()

    def parents(self, rev):
        return self.git("rev-list", "--parents", "-n", "1", rev).split()[1:]

    def commit_on_main(self, message="change"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def assert_refused(self, result, message_pattern):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertRegex(result.stderr, message_pattern)


class BuildTest(ReleaseBranchTestCase):
    def test_release_commit_holds_exactly_the_addon_files(self):
        head = self.git("rev-parse", "HEAD")
        result = self.tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        release = self.ref()
        self.assertIsNotNone(release)
        self.assertEqual(self.tree_files(release), RELEASE_FILES)
        self.assertEqual(self.parents(release), [], "a new release branch has no parent")
        self.assertEqual(self.git("log", "-1", "--format=%s", release), f"release: MaxProFrame 9.8.7 from {head[:7]}")
        for path in RELEASE_FILES:
            with self.subTest(path):
                self.assertEqual(self.git("rev-parse", f"{release}:{path}"), self.git("rev-parse", f"{head}:{path}"))

    def test_source_and_target_options(self):
        self.write("freecad/x.py", "X = 2\n")
        source = self.commit_on_main()
        self.git("branch", "old", "HEAD~1")
        result = self.tool("--source", "old", "--branch", "addon")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(self.ref("release"))
        self.assertEqual(self.git("show", "addon:freecad/x.py"), "X = 1")
        self.assertNotEqual(self.git("rev-parse", "addon^{tree}"), self.git("rev-parse", f"{source}^{{tree}}"))

    def test_second_release_is_a_fast_forward_of_the_previous_tip(self):
        self.assertEqual(self.tool().returncode, 0)
        first = self.ref()
        self.write("freecad/x.py", "X = 2\n")
        self.write("freecad/y.py", "Y = 1\n")
        head = self.commit_on_main()
        result = self.tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        second = self.ref()
        self.assertEqual(self.parents(second), [first])
        self.assertEqual(self.tree_files(second), sorted(RELEASE_FILES + ["freecad/y.py"]))
        self.assertIn(head[:7], self.git("log", "-1", "--format=%s", second))

    def test_working_tree_index_and_head_are_untouched(self):
        self.write("freecad/x.py", "X = 'staged'\n")
        self.git("add", "freecad/x.py")
        self.write("README.md", "# unstaged edit\n")
        self.write("scratch.txt", "untracked\n")

        def snapshot():
            index = (self.repo / ".git" / "index").read_bytes()
            return (
                self.git("symbolic-ref", "HEAD"),
                self.git("rev-parse", "HEAD"),
                self.git("status", "--porcelain=v1", "--untracked-files=all"),
                hashlib.sha256(index).hexdigest(),
                {path: (self.repo / path).read_bytes() for path in ("freecad/x.py", "README.md", "scratch.txt")},
            )

        before = snapshot()
        result = self.tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(snapshot(), before)
        # The release is built from the committed source, not from the working tree or the index.
        self.assertEqual(self.git("show", "release:freecad/x.py"), "X = 1")
        self.assertEqual(self.git("show", "release:README.md"), "# Addon")

    def test_never_pushes_and_prints_the_manual_commands(self):
        self.assertEqual(self.git("remote"), "", "the fixture repository has no remote")
        result = self.tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("git push origin release", result.stdout)
        self.assertRegex(result.stdout, r"git tag v9\.8\.7 [0-9a-f]{7,}")
        self.assertIn("git push origin v9.8.7", result.stdout)

    def test_a_configured_remote_receives_nothing(self):
        bare = pathlib.Path(self._tmp.name) / "origin.git"
        self.git("init", "-q", "--bare", str(bare))
        self.git("remote", "add", "origin", str(bare))
        result = self.tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("for-each-ref", cwd=bare), "")


class DryRunTest(ReleaseBranchTestCase):
    def test_dry_run_lists_the_files_and_changes_nothing(self):
        refs = self.all_refs()
        objects = self.git("count-objects", "-v")
        result = self.tool("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        listed = [line.strip() for line in result.stdout.splitlines()]
        for path in RELEASE_FILES:
            self.assertIn(path, listed)
        for path in ("tests/t.py", "docs/d.md", "ci/c.py"):
            self.assertNotIn(path, listed)
        self.assertEqual(self.all_refs(), refs)
        self.assertIsNone(self.ref())
        self.assertEqual(self.git("count-objects", "-v"), objects, "a dry run writes no objects")


class RefusalTest(ReleaseBranchTestCase):
    def test_missing_package_xml_is_refused(self):
        self.assertEqual(self.tool().returncode, 0)
        release = self.ref()
        self.git("rm", "-q", "package.xml")
        self.write("freecad/x.py", "X = 3\n")
        self.commit_on_main("drop package.xml")
        result = self.tool()
        self.assert_refused(result, r"package\.xml")
        self.assertEqual(self.ref(), release)

    def test_missing_freecad_package_is_refused(self):
        self.git("rm", "-q", "-r", "freecad")
        self.commit_on_main("drop freecad")
        result = self.tool()
        self.assert_refused(result, r"freecad/")
        self.assertIsNone(self.ref())

    def test_nothing_to_release_is_refused(self):
        self.assertEqual(self.tool().returncode, 0)
        release = self.ref()
        # Development-only changes do not reach the release tree.
        self.write("docs/d.md", "doc 2\n")
        self.write("tests/t.py", "T = 2\n")
        self.commit_on_main("dev only")
        for args in ((), ("--dry-run",)):
            with self.subTest(args=args):
                result = self.tool(*args)
                self.assert_refused(result, r"[Nn]othing to release")
                self.assertEqual(self.ref(), release)

    def test_unknown_source_is_refused(self):
        result = self.tool("--source", "no-such-ref")
        self.assert_refused(result, r"no-such-ref")
        self.assertIsNone(self.ref())

    def test_checked_out_target_is_refused(self):
        self.assertEqual(self.tool().returncode, 0)
        self.write("freecad/x.py", "X = 4\n")
        self.commit_on_main()
        self.git("switch", "-q", "release")
        release = self.ref()
        result = self.tool("--source", "main")
        self.assert_refused(result, r"checked out")
        self.assertEqual(self.ref(), release)

    def test_local_branch_behind_the_remote_one_is_refused(self):
        """Without the published tip as parent, the release would not be a fast-forward for the users."""
        self.assertEqual(self.tool().returncode, 0)
        published = self.ref()
        self.git("update-ref", "refs/remotes/origin/release", published)
        self.git("update-ref", "-d", "refs/heads/release")
        self.write("freecad/x.py", "X = 5\n")
        self.commit_on_main()
        result = self.tool()
        self.assert_refused(result, r"origin/release")
        self.assertIsNone(self.ref())


def kept_path(path):
    """Whether a repository path exists on the release branch, as decided by the tool."""
    spec = importlib.util.spec_from_file_location("build_release_branch", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.is_release_path(path)


class ReadmeLinksTest(unittest.TestCase):
    LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|(?:src|href)=\"([^\"]+)\"")

    def test_readme_links_resolve_on_the_release_branch(self):
        """README.md is the Addon Manager page of the release branch, where docs/ and the images do not exist."""
        text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        relative = []
        for match in self.LINK.finditer(text):
            target = match.group(1) or match.group(2)
            if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                continue
            relative.append(target)
        self.assertTrue(relative, "README.md keeps its relative links to the kept files")
        outside = [target for target in relative if not kept_path(target.split("#", 1)[0])]
        self.assertEqual(outside, [], "relative README links to files missing from the release branch")


if __name__ == "__main__":
    unittest.main()
