"""S2/S3 (library-security): qualified names instead of shadowing, and a corrupt registry that hides nothing else."""

import json
import os
import shutil
import tempfile
import unicodedata
import unittest
from unittest.mock import patch

from freecad.maxproframe import library_manager as library_module
from freecad.maxproframe.library_manager import LibraryManager


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(data, stream)


def _read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


class LibraryFixture(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ff_test_shadowing_")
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

    def folder(self, relative, name, family, material="Aluminium", density=2.7):
        """A folder library on disk (not registered); returns its canonical root."""
        root = os.path.join(self.root, relative)
        _write_json(
            os.path.join(root, "library.json"),
            {
                "_metadata": {"name": name, "material": material, "density": density, "is_folder": True},
                family: {"sizes": {}},
            },
        )
        return os.path.realpath(root)

    def register_raw(self, *roots):
        """Registry written as an older MaxProFrame or another user left it: no collision check."""
        _write_json(self.registry_path, {"version": 1, "folders": list(roots)})

    def names(self):
        return [lib["name"] for lib in self.manager.list_libraries()]


class QualifiedNamesTest(LibraryFixture):
    def test_folder_named_like_stock_is_listed_with_its_folder_name(self):
        taller = self.folder("Taller", "Metal", "FolderFamily")
        self.register_raw(taller)
        libs = {lib["name"]: lib for lib in self.manager.list_libraries()}
        self.assertEqual(sorted(libs), ["Legacy", "Metal", "Metal (Taller)"])
        self.assertFalse(libs["Metal"]["is_user"])
        self.assertTrue(libs["Metal (Taller)"]["is_folder"])
        self.assertEqual(libs["Metal (Taller)"]["folder_path"], taller)
        self.assertEqual(libs["Metal (Taller)"]["library_name"], "Metal")

    def test_folder_named_like_user_library_is_listed_with_its_folder_name(self):
        shop = self.folder("Shop", "legacy", "FolderFamily")
        self.register_raw(shop)
        libs = {lib["name"]: lib for lib in self.manager.list_libraries()}
        self.assertEqual(sorted(libs), ["Legacy", "Metal", "legacy (Shop)"])
        self.assertFalse(libs["Legacy"].get("is_folder", False))
        self.assertEqual(libs["legacy (Shop)"]["folder_path"], shop)

    def test_later_folder_with_the_same_name_is_qualified_in_registry_order(self):
        first = self.folder("A", "Shared", "FirstFamily")
        second = self.folder("B", "SHARED", "SecondFamily")
        self.register_raw(first, second)
        libs = {lib["name"]: lib for lib in self.manager.list_libraries()}
        self.assertEqual(libs["Shared"]["folder_path"], first)
        self.assertEqual(libs["SHARED (B)"]["folder_path"], second)

    def test_qualified_name_that_still_collides_is_made_unique(self):
        one = self.folder(os.path.join("x", "Taller"), "Metal", "OneFamily")
        two = self.folder(os.path.join("y", "Taller"), "Metal", "TwoFamily")
        self.register_raw(one, two)
        libs = {lib["name"]: lib for lib in self.manager.list_libraries()}
        self.assertEqual(libs["Metal (Taller)"]["folder_path"], one)
        self.assertEqual(libs["Metal (Taller 2)"]["folder_path"], two)
        self.assertEqual(len(libs), 4)

    def test_whitespace_variant_of_stock_name_is_qualified(self):
        # Whitespace, invisible format characters and compatibility forms that display as "Metal".
        for variant in ("Metal ", " Metal", "Metal ", "Metal\t", "Metal​", "﻿Metal", "Ｍetal"):
            with self.subTest(variant=repr(variant)):
                taller = self.folder("Taller", variant, "FolderFamily")
                self.register_raw(taller)
                libs = self.manager.list_libraries()
                plain = [lib for lib in libs if lib["name"].strip().casefold() == "metal"]
                self.assertEqual(len(plain), 1)
                self.assertFalse(plain[0]["is_user"])
                folder = next(lib for lib in libs if lib.get("is_folder"))
                # Listed as the visible name, without invisible format characters, plus the folder name.
                visible = "".join(ch for ch in variant if unicodedata.category(ch) != "Cf").strip()
                self.assertEqual(folder["name"], f"{visible} (Taller)")
                self.assertEqual(folder["library_name"], variant)
                self.assertIn("FolderFamily", self.manager.get_library(folder["name"]))
                self.assertEqual(list(self.manager.get_all_profiles()[folder["name"]]), ["FolderFamily"])
                self.assertEqual(self.manager._get_registered_folder(folder["name"]), taller)
                self.assertEqual(self.manager.get_library_material_info(folder["name"]), ("Aluminium", 2.7))
                for stock_name in ("Metal", variant):
                    self.assertIn("StockFamily", self.manager.get_library(stock_name))
                    self.assertIsNone(self.manager._get_registered_folder(stock_name))

    def test_dialog_style_save_of_whitespace_named_folder_keeps_its_families(self):
        for variant in ("Metal ", "Metal "):
            with self.subTest(variant=repr(variant)):
                taller = self.folder("Taller", variant, "FolderFamily")
                self.register_raw(taller)
                folder = next(lib for lib in self.manager.list_libraries() if lib.get("is_folder"))
                data = self.manager.get_library(folder["name"])
                data["FolderFamily"]["norm"] = "edited"
                self.manager.save_folder_library(folder["folder_path"], data)
                with open(os.path.join(taller, "library.json"), encoding="utf-8") as stream:
                    saved = json.load(stream)
                self.assertEqual(saved["FolderFamily"]["norm"], "edited")
                self.assertNotIn("StockFamily", saved)
                self.assertEqual(saved["_metadata"]["name"], variant)

    def test_saving_another_librarys_data_into_a_folder_is_a_refused_rename(self):
        # Same material as the stock library, so only the name can refuse the save.
        taller = self.folder("Taller", "Metal ", "FolderFamily", material="Steel", density=7.85)
        self.register_raw(taller)
        manifest = os.path.join(taller, "library.json")
        before = _read_bytes(manifest)
        with self.assertRaisesRegex(ValueError, "collides with an existing library"):
            self.manager.save_folder_library(taller, self.manager.get_library("Metal"))
        self.assertEqual(_read_bytes(manifest), before)

    def test_default_ignorable_variants_of_stock_name_are_qualified(self):
        # Invisible characters outside category Cf (combining grapheme joiner, variation selectors, Hangul fillers,
        # Khmer inherent vowel, blank braille) must not let a folder show as the stock "Metal".
        for variant in ("Metal͏", "Metal️", "Metal឴", "Metalᅟ", "Metalㅤ", "Metalﾠ", "Metal⠀", "Metal\U000e0100"):
            with self.subTest(variant=repr(variant)):
                taller = self.folder("Taller", variant, "FolderFamily")
                self.register_raw(taller)
                libs = {lib["name"]: lib for lib in self.manager.list_libraries()}
                entry = next(lib for lib in libs.values() if lib.get("folder_path") == taller)
                self.assertEqual(entry["name"], "Metal (Taller)")
                self.assertIn("FolderFamily", self.manager.get_library(entry["name"]))
                self.assertIn("StockFamily", self.manager.get_library("Metal"))

    def test_a_folder_name_that_is_not_text_does_not_break_the_listing(self):
        # A shared library.json may hold any JSON value as its name: it must not hide every library.
        for bad in (42, ["Metal"], {"name": "Metal"}, True):
            with self.subTest(name=repr(bad)):
                taller = self.folder("Taller", bad, "FolderFamily")
                self.register_raw(taller)
                libs = self.manager.list_libraries()
                names = [lib["name"] for lib in libs]
                self.assertIn("Metal", names)
                entry = next(lib for lib in libs if lib.get("folder_path") == taller)
                self.assertIsInstance(entry["name"], str)
                self.assertIn("FolderFamily", self.manager.get_library(entry["name"]))
                self.assertIn("StockFamily", self.manager.get_library("Metal"))

    def test_nfd_variant_of_user_name_is_qualified(self):
        _write_json(
            os.path.join(self.user_dir, "cafe.json"),
            {"_metadata": {"name": "Café"}, "UserCafe": {"sizes": {}}},
        )
        shop = self.folder("Shop", "Café", "FolderFamily")
        self.register_raw(shop)
        libs = {lib["name"]: lib for lib in self.manager.list_libraries()}
        self.assertEqual(sorted(libs), sorted(["Café", "Café (Shop)", "Legacy", "Metal"]))
        self.assertIn("UserCafe", self.manager.get_library("Café"))
        self.assertIn("FolderFamily", self.manager.get_library("Café (Shop)"))
        self.assertEqual(self.manager._get_registered_folder("Café (Shop)"), shop)

    def test_create_refuses_a_whitespace_or_nfd_variant_of_a_taken_name(self):
        for index, name in enumerate(("Metal ", "LEGACY", "Legacy ")):
            with self.subTest(name=repr(name)), self.assertRaisesRegex(ValueError, "collides"):
                self.manager.create_folder_library(os.path.join(self.root, f"new{index}"), name)
        self.assertFalse(os.path.exists(self.registry_path))

    def test_every_lookup_resolves_plain_and_qualified_names_alike(self):
        taller = self.folder("Taller", "Metal", "FolderFamily")
        self.register_raw(taller)
        self.assertIn("StockFamily", self.manager.get_library("Metal"))
        self.assertIn("FolderFamily", self.manager.get_library("Metal (Taller)"))
        self.assertIn("FolderFamily", self.manager.get_library("metal (taller)"))
        self.assertIsNone(self.manager._get_registered_folder("Metal"))
        self.assertEqual(self.manager._get_registered_folder("Metal (Taller)"), taller)
        self.assertEqual(self.manager.get_folder_library_path("Metal (Taller)"), taller)
        self.assertEqual(self.manager._get_registered_folder(taller), taller)
        profiles = self.manager.get_all_profiles()
        self.assertEqual(list(profiles["Metal"]), ["StockFamily"])
        self.assertEqual(list(profiles["Metal (Taller)"]), ["FolderFamily"])
        self.assertEqual(self.manager.get_library_material_info("Metal"), ("Steel", 7.85))
        self.assertEqual(self.manager.get_library_material_info("Metal (Taller)"), ("Aluminium", 2.7))

    def test_duplicate_resolves_the_source_by_the_same_precedence(self):
        taller = self.folder("Taller", "Metal", "FolderFamily")
        self.register_raw(taller)
        from_folder = self.manager.duplicate_library("Metal (Taller)", "From Folder")
        from_stock = self.manager.duplicate_library("Metal", "From Stock")
        with open(from_folder, encoding="utf-8") as stream:
            self.assertIn("FolderFamily", json.load(stream))
        with open(from_stock, encoding="utf-8") as stream:
            self.assertIn("StockFamily", json.load(stream))

    def test_saving_a_qualified_folder_library_keeps_its_own_name(self):
        taller = self.folder("Taller", "Metal", "FolderFamily")
        self.register_raw(taller)
        manifest = os.path.join(taller, "library.json")
        for target in ("Metal (Taller)", taller):
            with self.subTest(target=target):
                data = self.manager.get_library("Metal (Taller)")
                data["FolderFamily"]["norm"] = f"saved via {target}"
                self.manager.save_folder_library(target, data)
                with open(manifest, encoding="utf-8") as stream:
                    saved = json.load(stream)
                self.assertEqual(saved["_metadata"]["name"], "Metal")
                self.assertEqual(saved["FolderFamily"]["norm"], f"saved via {target}")
        self.assertIn("StockFamily", self.manager.get_library("Metal"))
        self.assertEqual(self.names(), ["Legacy", "Metal (Taller)", "Metal"])

    def test_saving_the_user_library_never_writes_the_folder_with_its_name(self):
        shop = self.folder("Shop", "Legacy", "FolderFamily")
        self.register_raw(shop)
        folder_before = _read_bytes(os.path.join(shop, "library.json"))
        data = self.manager.get_library("Legacy")
        data["UserFamily"]["norm"] = "user edit"
        self.manager.save_user_library("Legacy", data)
        self.assertEqual(self.manager.get_library("Legacy")["UserFamily"]["norm"], "user edit")
        self.assertEqual(_read_bytes(os.path.join(shop, "library.json")), folder_before)

    def test_listing_without_collisions_is_unchanged(self):  # PRESERVE
        plain = self.folder("Plain", "Plain", "PlainFamily")
        self.register_raw(plain)
        libs = self.manager.list_libraries()
        self.assertEqual([lib["name"] for lib in libs], ["Legacy", "Plain", "Metal"])
        self.assertEqual(
            libs[1],
            {
                "name": "Plain",
                "filename": "library.json",
                "path": os.path.join(plain, "library.json"),
                "is_user": True,
                "can_delete": False,
                "is_folder": True,
                "folder_path": plain,
                "can_unregister": True,
                "material": "Aluminium",
                "density": 2.7,
            },
        )
        self.assertNotIn("library_name", libs[0])
        self.assertNotIn("library_name", libs[2])

    def test_create_and_register_still_refuse_a_taken_name(self):  # PRESERVE
        taller = self.folder("Taller", "Metal", "FolderFamily")
        with self.assertRaisesRegex(ValueError, "collides with an existing library"):
            self.manager.register_folder_library(taller)
        with self.assertRaisesRegex(ValueError, "collides with an existing library"):
            self.manager.create_folder_library(os.path.join(self.root, "new"), "legacy")
        self.assertFalse(os.path.exists(self.registry_path))
        self.assertEqual(self.names(), ["Legacy", "Metal"])


class CorruptRegistryTest(LibraryFixture):
    DAMAGE = {"json": b"{bad", "decode": b"\xff", "schema": b'{"folders": 42}'}

    def corrupt(self, damage):
        good = self.folder("Good", "Good", "GoodFamily")
        self.register_raw(good)
        with open(self.registry_path, "wb") as stream:
            stream.write(self.DAMAGE[damage])
        return good

    def test_corrupt_registry_lists_stock_and_user_reports_and_keeps_the_file(self):
        for damage in self.DAMAGE:
            with self.subTest(damage=damage):
                self.corrupt(damage)
                before = _read_bytes(self.registry_path)
                with patch.object(library_module, "_report_warning") as report:
                    self.assertEqual(self.names(), ["Legacy", "Metal"])
                    self.assertEqual(self.names(), ["Legacy", "Metal"])
                report.assert_called_once()
                self.assertIn(self.registry_path, report.call_args[0][0])
                problem = self.manager.get_registry_error()
                self.assertIn(self.registry_path, problem)
                self.assertEqual(_read_bytes(self.registry_path), before)

    def test_corrupt_registry_report_reaches_the_freecad_console(self):
        try:
            import FreeCAD
        except ImportError:
            self.skipTest("FreeCAD console not available")
        self.corrupt("json")
        with patch.object(FreeCAD.Console, "PrintWarning") as console:
            self.names()
        console.assert_called_once()
        self.assertIn(self.registry_path, console.call_args[0][0])

    def test_corrupt_registry_report_is_translated(self):
        try:
            import FreeCAD
            from miter_helpers import use_language
        except ImportError:
            self.skipTest("FreeCAD GUI translations not available")
        use_language(self, "Spanish", "es_ES")
        self.corrupt("json")
        with patch.object(FreeCAD.Console, "PrintWarning") as console:
            self.names()
        message = console.call_args[0][0]
        self.assertTrue(message.startswith("MaxProFrame: No se puede leer el registro"), message)
        self.assertIn(self.manager.get_registry_error(), message)

    def test_deeply_nested_registry_is_a_corrupt_registry(self):
        good = self.corrupt("json")
        with open(self.registry_path, "wb") as stream:
            stream.write(b"[" * 200000)
        before = _read_bytes(self.registry_path)
        with patch.object(library_module, "_report_warning") as report:
            self.assertEqual(self.names(), ["Legacy", "Metal"])
        report.assert_called_once()
        self.assertIn(self.registry_path, self.manager.get_registry_error())
        self.assertIn("StockFamily", self.manager.get_library("Metal"))
        for label, write in {
            "register": lambda: self.manager.register_folder_library(good),
            "create": lambda: self.manager.create_folder_library(os.path.join(self.root, "new"), "New"),
            "save folder": lambda: self.manager.save_folder_library(good, {"GoodFamily": {"sizes": {}}}),
        }.items():
            with self.subTest(write=label), self.assertRaises(ValueError):
                write()
        self.assertEqual(_read_bytes(self.registry_path), before)
        self.assertFalse(os.path.exists(os.path.join(self.root, "new", "library.json")))

    def test_healthy_registry_reports_no_problem(self):  # PRESERVE
        self.assertIsNone(self.manager.get_registry_error())
        self.register_raw(self.folder("Good", "Good", "GoodFamily"))
        self.assertIsNone(self.manager.get_registry_error())

    def test_corrupt_registry_lookups_still_find_stock_and_user_libraries(self):
        self.corrupt("json")
        before = _read_bytes(self.registry_path)
        self.assertIn("StockFamily", self.manager.get_library("Metal"))
        self.assertIn("UserFamily", self.manager.get_library("Legacy"))
        self.assertEqual(self.manager.get_library_material_info("Metal"), ("Steel", 7.85))
        self.assertEqual(sorted(self.manager.get_all_profiles()), ["Legacy", "Metal"])
        self.assertIsNone(self.manager._get_registered_folder("Good"))
        with self.assertRaises(FileNotFoundError):
            self.manager.get_library("Good")
        self.assertEqual(_read_bytes(self.registry_path), before)

    def test_corrupt_registry_writes_still_refuse(self):  # PRESERVE
        good = self.folder("Good", "Good", "GoodFamily")
        self.register_raw(good)
        archive = os.path.join(self.root, "good.zip")
        self.manager.export_library_zip("Good", archive)
        with open(self.registry_path, "wb") as stream:
            stream.write(self.DAMAGE["json"])
        before = _read_bytes(self.registry_path)
        manifest = _read_bytes(os.path.join(good, "library.json"))
        writes = {
            "save folder": lambda: self.manager.save_folder_library(good, {"GoodFamily": {"sizes": {}}}),
            "save folder by name": lambda: self.manager.save_folder_library("Good", {"GoodFamily": {"sizes": {}}}),
            "zip import": lambda: self.manager.import_library_zip(archive, os.path.join(self.root, "imported")),
            "duplicate": lambda: self.manager.duplicate_library("Metal", "Copy"),
        }
        for label, write in writes.items():
            with self.subTest(write=label), self.assertRaises((ValueError, OSError)):
                write()
        self.assertEqual(_read_bytes(self.registry_path), before)
        self.assertEqual(_read_bytes(os.path.join(good, "library.json")), manifest)
        self.assertFalse(os.path.exists(os.path.join(self.root, "imported", "library.json")))


if __name__ == "__main__":
    unittest.main()
