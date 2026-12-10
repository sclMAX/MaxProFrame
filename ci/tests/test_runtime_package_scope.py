"""The runtime package ships alone on the release branch: nothing in it may need the development folders."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]

# A line-level heuristic over freecad/**/*.py. Do not weaken it to silence a false positive: exclude that case
# explicitly (as URLS does) and pin it in DevelopmentPatternTest.
# - Import branch: a Python import of a top-level development package (`import tests`, `from tools.x import y`).
#   `design` is not there because design/ holds only HTML and Markdown: it cannot be imported.
# - Path branch: a repository path into a development folder written in a string or after a slash
#   ("tests/x", 'docs/a.md', root / "design/..."); design/ is included because its files can be read by path.
DEVELOPMENT = re.compile(r"""^\s*(from|import)\s+(tests|tools|ci|docs)\b|["'/](tests|tools|ci|docs|design)/""")
# A URL may contain /docs/ or /tests/ on a web site (wiki pages, the GitHub repository): it is not a local path.
URLS = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s\"']*")
# tools/compile_translations.py was freecad/maxproframe/compile_translations.py (Addons#220 M4): a relative
# import or a path to it would escape DEVELOPMENT.
MOVED_TOOL = "compile_translations"


def reaches_development(line):
    return bool(DEVELOPMENT.search(URLS.sub("", line)))


def runtime_files():
    """Every file of the runtime package, without Python byte-code caches (stale ones are not shipped)."""
    return sorted(
        path
        for path in (ROOT / "freecad").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    )


class DevelopmentPatternTest(unittest.TestCase):
    def test_development_references_are_found(self):
        for line in (
            "import tests",
            "    from tools.compile_translations import compile_all_translations",
            "from ci import run_tests",
            'path = os.path.join(root, "docs/images/a.png")',
            "path = root / 'design/system.md'",
            'open(root + "/tests/data.json")',
        ):
            with self.subTest(line):
                self.assertTrue(reaches_development(line))

    def test_urls_and_runtime_names_are_not_development_references(self):
        for line in (
            'HELP = "https://wiki.freecad.org/docs/Std_Help"',
            'ISSUES = "https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md"',
            "import design_tools",
            "from .tests_helpers import x",
            'name = "contests/x"',
            'icon = "resources/icons/tools.svg"',
        ):
            with self.subTest(line):
                self.assertFalse(reaches_development(line))


class RuntimePackageScopeTest(unittest.TestCase):
    def test_compile_translations_lives_in_tools_only(self):
        self.assertFalse((ROOT / "freecad/maxproframe/compile_translations.py").exists())
        self.assertTrue((ROOT / "tools/compile_translations.py").exists())

    def test_runtime_package_does_not_reach_development_dirs(self):
        hits = [
            f"{path.relative_to(ROOT)}:{number}"
            for path in sorted((ROOT / "freecad").rglob("*.py"))
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if reaches_development(line)
        ]
        self.assertEqual(hits, [])

    def test_runtime_package_does_not_mention_the_moved_build_tool(self):
        hits = [str(path.relative_to(ROOT)) for path in runtime_files() if MOVED_TOOL.encode() in path.read_bytes()]
        self.assertEqual(hits, [], f"runtime files still referring to {MOVED_TOOL}")


if __name__ == "__main__":
    unittest.main()
