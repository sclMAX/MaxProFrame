"""S5 (library-security): library JSON files (registry, folder library.json, user and stock catalogs) larger than the
limit are refused before they are read whole, with the failure each call site already gives an unreadable file.

The limit is patched to 1 KiB through file_limits.MAX_FILE_BYTES; no test writes a 64 MiB file."""

import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from freecad.maxproframe import file_limits
from freecad.maxproframe import library_manager as library_module
from freecad.maxproframe.file_limits import FileTooLarge
from freecad.maxproframe.library_manager import LibraryManager

LIMIT = 1024
PAD = "a" * (2 * LIMIT)


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(data, stream)


def _read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


class SizeLimitFixture(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="mpf_test_size_limits_")
        self.addCleanup(shutil.rmtree, self.root)
        self.user_dir = os.path.join(self.root, "user")
        self.stock_dir = os.path.join(self.root, "stock")
        self.registry_path = os.path.join(self.user_dir, ".registry", "folders.json")
        _write_json(
            os.path.join(self.stock_dir, "metal.json"),
            {"_metadata": {"name": "Metal", "material": "Steel", "density": 7.85}, "StockFamily": {"sizes": {}}},
        )
        _write_json(
            os.path.join(self.user_dir, "legacy.json"),
            {"_metadata": {"name": "Legacy", "material": "Wood (Soft)", "density": 0.55}, "UserFamily": {"sizes": {}}},
        )
        self.manager = LibraryManager(self.user_dir, self.stock_dir, self.registry_path)
        limit = patch.object(file_limits, "MAX_FILE_BYTES", LIMIT)
        limit.start()
        self.addCleanup(limit.stop)

    def folder(self, relative, name, family, pad=False):
        """A folder library on disk (not registered); returns its canonical root."""
        root = os.path.join(self.root, relative)
        data = {
            "_metadata": {"name": name, "material": "Aluminium", "density": 2.7, "is_folder": True},
            family: {"sizes": {}},
        }
        if pad:
            data["_metadata"]["pad"] = PAD
        _write_json(os.path.join(root, "library.json"), data)
        return os.path.realpath(root)

    def register_raw(self, *roots, pad=False):
        data = {"version": 1, "folders": list(roots)}
        if pad:
            data["pad"] = PAD
        _write_json(self.registry_path, data)

    def names(self):
        return [lib["name"] for lib in self.manager.list_libraries()]

    def assert_too_large(self, error, filename):
        message = str(error)
        self.assertIn(f"'{filename}'", message)
        self.assertIn("1 KiB", message)


class NotARegularRegistryTest(SizeLimitFixture):
    def test_a_registry_that_is_not_a_regular_file_is_a_corrupt_registry(self):
        os.makedirs(self.registry_path)
        self.assertEqual(self.names(), ["Legacy", "Metal"])
        problem = self.manager.get_registry_error()
        self.assertIn("Corrupt registry at", problem)
        self.assertIn(self.registry_path, problem)
        with self.assertRaisesRegex(ValueError, "Corrupt registry at"):
            self.manager.register_folder_library(self.folder("Good", "Good", "GoodFamily"))
        self.assertTrue(os.path.isdir(self.registry_path))


class OversizeRegistryTest(SizeLimitFixture):
    def setUp(self):
        super().setUp()
        self.good = self.folder("Good", "Good", "GoodFamily")
        self.register_raw(self.good, pad=True)
        self.assertGreater(os.path.getsize(self.registry_path), LIMIT)
        self.before = _read_bytes(self.registry_path)

    def test_listing_keeps_stock_and_user_and_reports_the_registry(self):
        with patch.object(library_module, "_report_warning") as report:
            self.assertEqual(self.names(), ["Legacy", "Metal"])
        report.assert_called_once()
        problem = self.manager.get_registry_error()
        self.assertIn(self.registry_path, problem)
        self.assert_too_large(problem, "folders.json")
        self.assertIn(problem, report.call_args[0][0])
        self.assertIn("StockFamily", self.manager.get_library("Metal"))
        self.assertIn("UserFamily", self.manager.get_library("Legacy"))
        self.assertEqual(sorted(self.manager.get_all_profiles()), ["Legacy", "Metal"])
        with self.assertRaises(FileNotFoundError):
            self.manager.get_library("Good")
        self.assertEqual(_read_bytes(self.registry_path), self.before)

    def test_writes_that_need_the_registry_refuse(self):
        writes = {
            "register": lambda: self.manager.register_folder_library(self.good),
            "create": lambda: self.manager.create_folder_library(os.path.join(self.root, "new"), "New"),
            "unregister": lambda: self.manager.unregister_folder_library(self.good),
            "save folder": lambda: self.manager.save_folder_library(self.good, {"GoodFamily": {"sizes": {}}}),
        }
        for label, write in writes.items():
            with self.subTest(write=label):
                with self.assertRaises(ValueError) as caught:
                    write()
                self.assertIn(self.registry_path, str(caught.exception))
                self.assert_too_large(caught.exception, "folders.json")
        self.assertEqual(_read_bytes(self.registry_path), self.before)
        self.assertFalse(os.path.exists(os.path.join(self.root, "new")))


class OversizeFolderManifestTest(SizeLimitFixture):
    def setUp(self):
        super().setUp()
        self.good = self.folder("Good", "Good", "GoodFamily")
        self.big = self.folder("Big", "Huge", "HugeFamily", pad=True)
        self.manifest = os.path.join(self.big, "library.json")
        self.assertGreater(os.path.getsize(self.manifest), LIMIT)
        self.register_raw(self.good, self.big)
        self.before = _read_bytes(self.manifest)

    def test_listed_like_an_unreadable_manifest_without_reading_it(self):
        # Like any unreadable manifest: listed under its file name, its own name and families never read.
        self.assertEqual(self.names(), ["Good", "Legacy", "Library", "Metal"])
        self.assertIsNone(self.manager.get_registry_error())
        profiles = self.manager.get_all_profiles()
        self.assertEqual(sorted(profiles), ["Good", "Legacy", "Metal"])
        self.assertIn("GoodFamily", profiles["Good"])
        self.assertEqual(_read_bytes(self.manifest), self.before)

    def test_the_name_inside_an_oversize_manifest_is_never_used(self):
        with self.assertRaises(FileNotFoundError):
            self.manager.get_library("Huge")

    def test_explicit_reads_raise_the_size_error(self):
        reads = {
            "get_library by name": lambda: self.manager.get_library("Library"),
            "get_library by path": lambda: self.manager.get_library(self.big),
            "export": lambda: self.manager.export_library_zip(self.big, os.path.join(self.root, "big.zip")),
        }
        for label, read in reads.items():
            with self.subTest(read=label):
                with self.assertRaises(FileTooLarge) as caught:
                    read()
                self.assert_too_large(caught.exception, "library.json")
        self.assertFalse(os.path.exists(os.path.join(self.root, "big.zip")))

    def test_writes_refuse_and_keep_the_manifest(self):
        writes = {
            "register": lambda: self.manager.register_folder_library(self.big),
            "save folder": lambda: self.manager.save_folder_library(self.big, {"HugeFamily": {"sizes": {}}}),
            "duplicate": lambda: self.manager.duplicate_folder_library(self.big, os.path.join(self.root, "Copy")),
        }
        for label, write in writes.items():
            with self.subTest(write=label):
                with self.assertRaises(ValueError) as caught:
                    write()
                self.assert_too_large(caught.exception, "library.json")
        self.assertEqual(_read_bytes(self.manifest), self.before)
        self.assertFalse(os.path.exists(os.path.join(self.root, "Copy", "library.json")))

    def test_register_of_an_unregistered_oversize_folder_is_a_clear_error(self):
        self.register_raw(self.good)
        registry = _read_bytes(self.registry_path)
        with self.assertRaisesRegex(ValueError, "Cannot read manifest") as caught:
            self.manager.register_folder_library(self.big)
        self.assert_too_large(caught.exception, "library.json")
        self.assertEqual(_read_bytes(self.registry_path), registry)


class OversizeCatalogTest(SizeLimitFixture):
    def catalog(self, directory):
        path = os.path.join(directory, "big_catalog.json")
        _write_json(path, {"_metadata": {"name": "Huge", "material": "Steel", "pad": PAD}, "HugeFamily": {}})
        self.assertGreater(os.path.getsize(path), LIMIT)
        return path

    def test_user_and_stock_catalogs_are_listed_like_unreadable_ones(self):
        for directory in (self.user_dir, self.stock_dir):
            with self.subTest(directory=os.path.basename(directory)):
                path = self.catalog(directory)
                before = _read_bytes(path)
                self.assertEqual(sorted(self.names()), ["Big Catalog", "Legacy", "Metal"])
                self.assertEqual(sorted(self.manager.get_all_profiles()), ["Legacy", "Metal"])
                for name in ("Big Catalog", "big_catalog"):
                    with self.assertRaises(FileTooLarge) as caught:
                        self.manager.get_library(name)
                    self.assert_too_large(caught.exception, "big_catalog.json")
                self.assertEqual(_read_bytes(path), before)
                os.remove(path)

    def test_saving_over_an_oversize_user_catalog_refuses(self):
        path = self.catalog(self.user_dir)
        before = _read_bytes(path)
        with self.assertRaises(FileTooLarge) as caught:
            self.manager.save_user_library("Big Catalog", {"HugeFamily": {}})
        self.assert_too_large(caught.exception, "big_catalog.json")
        self.assertEqual(_read_bytes(path), before)


class NormalSizesTest(SizeLimitFixture):  # PRESERVE
    def test_files_at_the_limit_are_read_as_before(self):
        good = self.folder("Good", "Good", "GoodFamily")
        self.register_raw(good)
        largest = max(
            os.path.getsize(path)
            for path in (
                self.registry_path,
                os.path.join(good, "library.json"),
                os.path.join(self.user_dir, "legacy.json"),
                os.path.join(self.stock_dir, "metal.json"),
            )
        )
        with patch.object(file_limits, "MAX_FILE_BYTES", largest):
            self.assertEqual(self.names(), ["Good", "Legacy", "Metal"])
            self.assertIsNone(self.manager.get_registry_error())
            self.assertIn("GoodFamily", self.manager.get_library("Good"))
            self.assertIn("UserFamily", self.manager.get_library("legacy"))
            self.assertEqual(self.manager.get_library_material_info("Good"), ("Aluminium", 2.7))
            self.assertEqual(self.manager.register_folder_library(good)["name"], "Good")
            self.assertEqual(sorted(self.manager.get_all_profiles()), ["Good", "Legacy", "Metal"])


if __name__ == "__main__":
    unittest.main()
