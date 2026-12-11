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
import urllib.parse

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "build_release_branch.py"

# README links to the development files (docs, images) that the release branch drops: they must point at main.
MAIN_BRANCH_URL = re.compile(
    r"^(?i:https://(?:raw\.githubusercontent\.com/sclMAX/MaxProFrame/main"
    r"|github\.com/sclMAX/MaxProFrame/(?:blob|tree|raw)/main))/([^?#]+)(?:\?[^#]*)?(?:#(.*))?$"
)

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
EXPECTED_RELEASE_TREE = ["CHANGELOG.md", "LICENSE-Assets", "LICENSE-Code", "README.md", "freecad/x.py", "package.xml"]


def load_tool():
    spec = importlib.util.spec_from_file_location("build_release_branch", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
        self.assertNotIn("freecad/x.py", result.stdout, "a refused run must not read like a built release")


class BuildTest(ReleaseBranchTestCase):
    def test_release_commit_holds_exactly_the_addon_files(self):
        head = self.git("rev-parse", "HEAD")
        result = self.tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        release = self.ref()
        self.assertIsNotNone(release)
        self.assertEqual(self.tree_files(release), EXPECTED_RELEASE_TREE)
        self.assertEqual(self.parents(release), [], "a new release branch has no parent")
        self.assertEqual(self.git("log", "-1", "--format=%s", release), f"release: MaxProFrame 9.8.7 from {head[:7]}")
        for path in EXPECTED_RELEASE_TREE:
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
        self.assertEqual(self.tree_files(second), sorted(EXPECTED_RELEASE_TREE + ["freecad/y.py"]))
        self.assertIn(head[:7], self.git("log", "-1", "--format=%s", second))

    def test_working_tree_index_and_head_are_untouched(self):
        self.write("freecad/x.py", "X = 'staged'\n")
        self.git("add", "freecad/x.py")
        self.write("README.md", "# unstaged edit\n")
        self.write("scratch.txt", "untracked\n")

        def snapshot():
            # Logical index content: git status may refresh the stat data of the index file itself.
            return (
                self.git("symbolic-ref", "HEAD"),
                self.git("rev-parse", "HEAD"),
                self.git("ls-files", "-s"),
                self.git("diff", "--cached", "--name-status"),
                self.git("status", "--porcelain=v1", "--untracked-files=all"),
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
        self.assertIn(f"git tag v9.8.7 {self.git('rev-parse', 'HEAD')} ", result.stdout)
        self.assertIn("git push origin v9.8.7", result.stdout)

    def test_missing_git_identity_is_explained(self):
        for key in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
            del self.env[key]
        # No guessing from the host name: git needs user.name and user.email.
        self.git("config", "user.useConfigOnly", "true")
        refs = self.all_refs()
        result = self.tool()
        self.assert_refused(result, r"user\.name and user\.email")
        self.assertNotIn("Please tell me", result.stderr)
        self.assertEqual(self.all_refs(), refs)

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
        self.assertIn("Dry run", result.stdout.splitlines()[0], "the list is labelled as a candidate, not a release")
        listed = [line.strip() for line in result.stdout.splitlines()]
        for path in EXPECTED_RELEASE_TREE:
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

    def test_missing_local_branch_with_a_remote_one_is_refused(self):
        """Without the published tip as parent, the release would not be a fast-forward for the users."""
        self.assertEqual(self.tool().returncode, 0)
        published = self.ref()
        self.git("update-ref", "refs/remotes/origin/release", published)
        self.git("update-ref", "-d", "refs/heads/release")
        self.write("freecad/x.py", "X = 5\n")
        self.commit_on_main()
        refs = self.all_refs()
        for args in ((), ("--dry-run",)):
            with self.subTest(args=args):
                self.assert_refused(self.tool(*args), r"origin/release")
                self.assertEqual(self.all_refs(), refs)
        self.assertIsNone(self.ref())

    def test_local_branch_behind_or_diverged_from_the_remote_one_is_refused(self):
        self.assertEqual(self.tool().returncode, 0)
        first = self.ref()
        self.write("freecad/x.py", "X = 6\n")
        self.commit_on_main()
        self.assertEqual(self.tool().returncode, 0)
        second = self.ref()
        self.write("freecad/x.py", "X = 7\n")
        self.commit_on_main()
        cases = {
            "behind": (first, second),
            "diverged": (second, self.git("commit-tree", "-p", first, "-m", "elsewhere", f"{first}^{{tree}}")),
        }
        for name, (local, published) in cases.items():
            with self.subTest(name):
                self.git("update-ref", "refs/heads/release", local)
                self.git("update-ref", "refs/remotes/origin/release", published)
                refs = self.all_refs()
                self.assert_refused(self.tool(), r"does not contain origin/release")
                self.assertEqual(self.all_refs(), refs)

    def test_invalid_branch_name_is_refused(self):
        refs = self.all_refs()
        for name in ("-x", "bad..name", "a b"):
            with self.subTest(name):
                self.assert_refused(self.tool(f"--branch={name}"), r"not a valid branch name")
                self.assertEqual(self.all_refs(), refs)

    def test_a_previous_branch_shorthand_is_refused(self):
        # git check-ref-format --branch expands @{-1} to the branch checked out before: not a name as written.
        self.git("checkout", "-q", "-b", "elsewhere")
        self.git("checkout", "-q", "-")
        refs = self.all_refs()
        for args in ([], ["--dry-run"]):
            with self.subTest(args=args):
                self.assert_refused(self.tool("--branch=@{-1}", *args), r"not a valid branch name")
                self.assertEqual(self.all_refs(), refs)

    def test_unreadable_package_version_is_refused(self):
        cases = {
            "malformed": ("<package><version>1.0</package>", r"package\.xml cannot be read"),
            "no version": (PACKAGE_XML.replace("  <version>9.8.7</version>\n", ""), r"package\.xml has no <version>"),
            "empty version": (PACKAGE_XML.replace("9.8.7", " "), r"package\.xml has no <version>"),
        }
        for name, (content, message) in cases.items():
            with self.subTest(name):
                self.write("package.xml", content)
                self.commit_on_main(name)
                refs = self.all_refs()
                self.assert_refused(self.tool(), message)
                self.assertEqual(self.all_refs(), refs)


README_LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|(?:src|href)=\"([^\"]+)\"")


def readme_links(text):
    return [match.group(1) or match.group(2) for match in README_LINK.finditer(text)]


def heading_anchors(markdown):
    """The anchors GitHub gives the headings of a Markdown file (code fences are not headings)."""
    anchors, seen, fenced = set(), {}, False
    for line in markdown.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        heading = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if fenced or not heading:
            continue
        slug = re.sub(r"[^\w\- ]", "", heading.group(1).strip().lower()).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        anchors.add(slug if count == 0 else f"{slug}-{count}")
    return anchors


def tracked(root, path):
    """Whether git tracks ``path`` (a file, or a folder holding tracked files) in the repository at ``root``."""
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--error-unmatch", "--", str(path.relative_to(root))],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def broken_main_branch_links(text, root):
    """(checked, broken): links to the main branch of this repository, and those whose file or heading is missing.

    Other hosts, repositories and branches are not checked.
    """
    checked, broken = [], []
    for target in readme_links(text):
        match = MAIN_BRANCH_URL.match(target)
        if not match:
            continue
        checked.append(target)
        path = root / urllib.parse.unquote(match.group(1)).strip("/")
        anchor = match.group(2)
        if not path.exists():
            broken.append(f"{target}: no {path.relative_to(root)}")
        elif not tracked(root, path):
            # An untracked or ignored file exists here but not on GitHub's main branch.
            broken.append(f"{target}: {path.relative_to(root)} is not tracked")
        elif anchor and path.suffix == ".md" and anchor not in heading_anchors(path.read_text(encoding="utf-8")):
            broken.append(f"{target}: no heading #{anchor}")
    return checked, broken


class ReadmeLinksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool_module = load_tool()
        cls.readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    def test_readme_links_resolve_on_the_release_branch(self):
        """README.md is the Addon Manager page of the release branch, where docs/ and the images do not exist."""
        relative = [
            target
            for target in readme_links(self.readme)
            if not re.match(r"^[a-z][a-z0-9+.-]*:", target) and not target.startswith("#")
        ]
        self.assertTrue(relative, "README.md keeps its relative links to the kept files")
        outside = [target for target in relative if not self.tool_module.is_release_path(target.split("#", 1)[0])]
        self.assertEqual(outside, [], "relative README links to files missing from the release branch")

    def test_readme_main_branch_urls_point_to_existing_files(self):
        """The docs and images the release branch drops are linked on main: each linked file and heading exists."""
        checked, broken = broken_main_branch_links(self.readme, REPO_ROOT)
        self.assertTrue(checked, "README.md links its docs and images on the main branch")
        self.assertEqual(broken, [], "README links to main-branch files or headings that do not exist")

    def test_broken_main_branch_urls_are_reported(self):
        base = "https://github.com/sclMAX/MaxProFrame"
        raw = "https://raw.githubusercontent.com/sclMAX/MaxProFrame/main"
        with tempfile.TemporaryDirectory(prefix="mpf-readme-") as tmp:
            root = pathlib.Path(tmp)
            (root / "docs/images").mkdir(parents=True)
            (root / "docs/images/a.png").write_bytes(b"")
            (root / "docs/guide.md").write_text(
                "# Guide\n## Folded miters\n```sh\n# not a heading\n```\n## Folded miters\n", encoding="utf-8"
            )
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "add", "docs"], check=True)
            (root / "docs/images/untracked.png").write_bytes(b"")
            text = "\n".join(
                [
                    f"![ok]({raw}/docs/images/a.png)",
                    f'<img src="{raw}/docs/images/missing.png">',
                    f"![untracked]({raw}/docs/images/untracked.png)",
                    f"[ok]({base}/blob/main/docs/guide.md#folded-miters)",
                    f"[ok]({base}/blob/main/docs/guide.md#folded-miters-1)",
                    f"[ok]({base}/tree/main/docs/images)",
                    f"[gone]({base}/blob/main/docs/gone.md)",
                    f"[anchor]({base}/blob/main/docs/guide.md#not-a-heading)",
                    f"[other branch]({base}/blob/dev/docs/gone.md)",
                    "[other repo](https://github.com/lukh/frameforge/blob/main/docs/gone.md)",
                    f"[site]({base}/releases)",
                ]
            )
            checked, broken = broken_main_branch_links(text, root)
        self.assertEqual(len(checked), 8)
        self.assertEqual(
            broken,
            [
                f"{raw}/docs/images/missing.png: no docs/images/missing.png",
                f"{raw}/docs/images/untracked.png: docs/images/untracked.png is not tracked",
                f"{base}/blob/main/docs/gone.md: no docs/gone.md",
                f"{base}/blob/main/docs/guide.md#not-a-heading: no heading #not-a-heading",
            ],
        )


if __name__ == "__main__":
    unittest.main()
