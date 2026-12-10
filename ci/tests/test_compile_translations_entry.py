"""`python3 tools/compile_translations.py` (docs/library-translations.md) compiles the addon's catalogs.

The entry point runs from a copy of the tool in a throwaway repository layout, so the committed .qm files, built with
Qt's lrelease, are never rewritten by the tests.
"""

import importlib.util
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "compile_translations.py"
TRANSLATIONS = pathlib.Path("freecad", "maxproframe", "resources", "translations")


def load_tool():
    spec = importlib.util.spec_from_file_location("compile_translations", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CompileTranslationsEntryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="mpf-translations-")
        self.addCleanup(self._tmp.cleanup)
        self.repo = pathlib.Path(self._tmp.name)
        (self.repo / "tools").mkdir()
        shutil.copy2(TOOL, self.repo / "tools" / TOOL.name)
        self.translations = self.repo / TRANSLATIONS
        self.translations.mkdir(parents=True)

    def run_tool(self):
        return subprocess.run(
            [sys.executable, str(pathlib.Path("tools", TOOL.name))],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def test_default_translations_dir_is_the_addon_catalog_folder(self):
        default = pathlib.Path(load_tool().default_translations_dir())
        self.assertEqual(default, REPO_ROOT / TRANSLATIONS)
        self.assertTrue(sorted(default.glob("*.ts")), f"no .ts catalog in {default}")

    def test_entry_point_compiles_the_repository_catalogs(self):
        catalogs = sorted((REPO_ROOT / TRANSLATIONS).glob("*.ts"))
        for catalog in catalogs:
            shutil.copy2(catalog, self.translations / catalog.name)
        result = self.run_tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        produced = {path.name for path in self.translations.glob("*.qm")}
        spanish_copies = {f"maxproframe_{locale}.qm" for locale in ("es-ES", "es-CO", "es-AR")}
        self.assertEqual(produced, {f"{catalog.stem}.qm" for catalog in catalogs} | spanish_copies)
        self.assertIn(f"Compiled {len(produced)} translation file(s)", result.stdout)

    def test_entry_point_without_catalogs_fails(self):
        for case, prepare in {
            "empty folder": lambda: None,
            "missing folder": lambda: self.translations.rmdir(),
        }.items():
            with self.subTest(case):
                prepare()
                result = self.run_tool()
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("No .ts translation catalog", result.stderr)
                self.assertIn(str(TRANSLATIONS), result.stderr)
                self.assertNotIn("Compiled", result.stdout)
                self.assertEqual(list(self.repo.glob("**/*.qm")), [])


if __name__ == "__main__":
    unittest.main()
