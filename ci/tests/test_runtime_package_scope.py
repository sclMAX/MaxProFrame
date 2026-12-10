"""The runtime package ships alone on the release branch: nothing in it may need the development folders."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEVELOPMENT = re.compile(r"""^\s*(from|import)\s+(tests|tools|ci|docs)\b|["'/](tests|tools|ci|docs|design)/""")


class RuntimePackageScopeTest(unittest.TestCase):
    def test_compile_translations_lives_in_tools_only(self):
        self.assertFalse((ROOT / "freecad/maxproframe/compile_translations.py").exists())
        self.assertTrue((ROOT / "tools/compile_translations.py").exists())

    def test_runtime_package_does_not_reach_development_dirs(self):
        hits = [
            f"{path.relative_to(ROOT)}:{number}"
            for path in sorted((ROOT / "freecad").rglob("*.py"))
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if DEVELOPMENT.search(line)
        ]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
