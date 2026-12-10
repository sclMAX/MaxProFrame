"""Host-side checks of the Addon Manager metadata and the packaging files (odd/tasks/addons-220-review.md S5, S6)."""

import pathlib
import tomllib
import unittest
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[2]
NS = {"p": "https://wiki.freecad.org/Package_Metadata"}
LGPL_TITLE = "GNU LESSER GENERAL PUBLIC LICENSE"
ASSETS_DIR = "freecad/maxproframe/resources"


class PackageXmlTests(unittest.TestCase):
    def setUp(self):
        self.root = ET.parse(ROOT / "package.xml").getroot()

    def test_readme_url_is_the_raw_release_readme(self):
        urls = {url.get("type"): url.text for url in self.root.findall("p:url", NS)}
        self.assertEqual(urls["readme"], "https://raw.githubusercontent.com/sclMAX/MaxProFrame/release/README.md")

    def test_author_is_the_maintainer(self):
        authors = self.root.findall("p:author", NS)
        self.assertEqual([(a.text, a.get("email")) for a in authors], [("sclMAX", "maxi.indumatics@gmail.com")])
        maintainer = self.root.find("p:maintainer", NS)
        self.assertEqual((maintainer.text, maintainer.get("email")), ("sclMAX", "maxi.indumatics@gmail.com"))

    def test_python_minimum_is_3_11(self):
        self.assertEqual(self.root.findtext("p:pythonmin", namespaces=NS), "3.11")

    def test_internal_workbench_dependencies_are_declared(self):
        internal = [d.text for d in self.root.findall("p:depend", NS) if d.get("type") == "internal"]
        self.assertEqual(internal, ["Sketcher", "Part", "PartDesign", "TechDraw"])

    def test_code_and_assets_licenses_are_separate_lgpl_3_files(self):
        licenses = [(lic.get("file"), lic.text) for lic in self.root.findall("p:license", NS)]
        self.assertEqual(licenses, [("LICENSE-Code", "LGPL-3.0-only"), ("LICENSE-Assets", "LGPL-3.0-only")])
        for name, _ in licenses:
            with self.subTest(name):
                text = (ROOT / name).read_text(encoding="utf-8")
                self.assertIn(LGPL_TITLE, text)
                self.assertIn("Version 3, 29 June 2007", text)
        self.assertFalse((ROOT / "LICENSE").exists())

    def test_assets_license_names_the_resources_and_the_inherited_icons(self):
        preface = (ROOT / "LICENSE-Assets").read_text(encoding="utf-8").split(LGPL_TITLE)[0]
        self.assertIn(ASSETS_DIR, preface)
        self.assertIn("FrameForge", preface)

    def test_license_texts_are_the_same_lgpl(self):
        code = (ROOT / "LICENSE-Code").read_text(encoding="utf-8")
        assets = (ROOT / "LICENSE-Assets").read_text(encoding="utf-8")
        self.assertTrue(code.lstrip().startswith(LGPL_TITLE))
        self.assertEqual(assets[assets.index(LGPL_TITLE) :], code[code.index(LGPL_TITLE) :])


class PyprojectTests(unittest.TestCase):
    def setUp(self):
        with open(ROOT / "pyproject.toml", "rb") as handle:
            self.config = tomllib.load(handle)

    def test_requires_python_is_3_11(self):
        self.assertEqual(self.config["project"]["requires-python"], ">=3.11")

    def test_one_setuptools_build_backend_and_no_poetry(self):
        self.assertEqual(self.config["build-system"]["build-backend"], "setuptools.build_meta")
        self.assertNotIn("poetry", self.config.get("tool", {}))

    def test_legacy_packaging_files_are_gone(self):
        for name in ("setup.py", "CMakeLists.txt", "MANIFEST.in", "poetry.lock"):
            with self.subTest(name):
                self.assertFalse((ROOT / name).exists())


if __name__ == "__main__":
    unittest.main()
