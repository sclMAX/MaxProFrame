"""A section asset that cannot be read tells the user which one, at every caller (library-security S4).

Import (OK in Create Profile), edit (Library Manager) and weight (duplicate with recalculation) show the guard's
"Section asset '<file>' cannot be read: <reason>." without the library path, not a refusal, and open no document.
Permissions do not apply to root (CI), so the guard read is patched to fail as it would for another user or on an I/O
error.
"""

import errno
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import FreeCAD as App
import FreeCADGui as Gui
import Part
import test_create_profile_confirm_gui as confirm_gui
import test_custom_profile_cards as cards
from PySide import QtWidgets
from test_error_messages import notified

from freecad.maxproframe import section_asset_guard
from freecad.maxproframe.create_profiles_tool import CreateProfileTaskPanel
from freecad.maxproframe.library_manager import LibraryManager
from freecad.maxproframe.section_asset_guard import SectionAssetUnreadable
from freecad.maxproframe.section_capture import save_section_asset
from freecad.maxproframe.section_library import (
    SectionEditSession,
    get_or_import_section_sketch,
    recalculate_custom_profile_weight,
)


def unreadable(number=errno.EACCES):
    """Make the guard read of every section asset fail with the OSError ``number``."""

    def read(path, asset_name=None):
        raise SectionAssetUnreadable(asset_name or os.path.basename(path), OSError(number, os.strerror(number)))

    return patch.object(section_asset_guard, "read_section_asset", side_effect=read)


def cannot_be_read(asset, number=errno.EACCES):
    return f"Section asset '{asset}' cannot be read: {os.strerror(number)}."


def captured_asset(root):
    """Save a captured 80 x 40 rectangle section into ``root``/sections; its save_section_asset metadata."""
    source = App.newDocument("UnreadableSource")
    sketch = source.addObject("Sketcher::SketchObject", "Section")
    points = [(0, 0), (80, 0), (80, 40), (0, 40)]
    for index, start in enumerate(points):
        end = points[(index + 1) % 4]
        sketch.addGeometry(Part.LineSegment(App.Vector(*start, 0), App.Vector(*end, 0)), False)
    source.recompute()
    meta = save_section_asset(root, sketch, name="Section")
    App.closeDocument(source.Name)
    return meta


class UnreadableSectionAssetTest(unittest.TestCase):
    """The section_library entry points: import, edit session and weight."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="mpf-unreadable-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.documents_before = set(App.listDocuments())
        self.addCleanup(self._close_new_documents)
        self.project = App.newDocument("UnreadableProject")
        self.meta = captured_asset(self.root)
        App.setActiveDocument(self.project.Name)
        self.name = os.path.basename(self.meta["asset_path"])

    def _close_new_documents(self):
        for name in set(App.listDocuments()) - self.documents_before:
            App.closeDocument(name)

    def assert_cannot_be_read(self, message, number=errno.EACCES):
        self.assertEqual(message, cannot_be_read(self.name, number))
        self.assertNotIn(self.root, message)
        self.assertEqual(set(App.listDocuments()), self.documents_before | {self.project.Name})

    def test_each_entry_point_names_the_asset(self):
        for number in (errno.EACCES, errno.EIO):
            with self.subTest(error=os.strerror(number)), unreadable(number):
                with self.assertRaises(SectionAssetUnreadable) as caught:
                    get_or_import_section_sketch(self.root, self.meta["asset_path"], "Section", self.project)
                self.assert_cannot_be_read(str(caught.exception), number)
                self.assertEqual(self.project.Objects, [])

                session = SectionEditSession(self.root, self.meta["asset_path"], size_code="A")
                with self.assertRaises(SectionAssetUnreadable) as caught:
                    session.open()
                self.assert_cannot_be_read(str(caught.exception), number)
                self.assertIsNone(session.working_doc_name)

                full_path = os.path.join(self.root, self.meta["asset_path"])
                with self.assertRaises(SectionAssetUnreadable) as caught:
                    recalculate_custom_profile_weight(full_path, "Section", 7.85)
                self.assert_cannot_be_read(str(caught.exception), number)


class DuplicateWithRecalculationTest(unittest.TestCase):
    """The weight caller: duplicating a folder library with weight recalculation."""

    def setUp(self):
        self.workspace = tempfile.mkdtemp(prefix="mpf-unreadable-duplicate-")
        self.addCleanup(shutil.rmtree, self.workspace, True)
        directories = {name: os.path.join(self.workspace, name) for name in ("user", "stock", "registry")}
        for directory in directories.values():
            os.makedirs(directory)
        self.manager = LibraryManager(
            user_dir=directories["user"],
            stock_dir=directories["stock"],
            registry_path=os.path.join(directories["registry"], "folders.json"),
        )
        self.source = os.path.join(self.workspace, "Source")
        self.manager.create_folder_library(self.source, "Source", material="Steel", density=7.85, data={})
        meta = captured_asset(self.source)
        self.name = os.path.basename(meta["asset_path"])
        manifest = os.path.join(self.source, "library.json")
        with open(manifest, encoding="utf-8") as handle:
            data = json.load(handle)
        size = {key: meta[key] for key in ("asset_path", "object_name", "asset_id")}
        data["Custom Profile"] = {"canonical_family": "Custom Profile", "sizes": {"A": {"Weight": "25.12", **size}}}
        with open(manifest, "w", encoding="utf-8") as handle:
            json.dump(data, handle)

    def test_the_message_names_the_asset(self):
        target = os.path.join(self.workspace, "Copy")
        with unreadable(errno.EIO), self.assertRaises(ValueError) as caught:
            self.manager.duplicate_library(
                "Source",
                "Copy",
                target_material="Aluminium",
                target_density=2.7,
                recalculate_weights=True,
                target_folder_path=target,
            )
        message = str(caught.exception)
        self.assertIn("Custom Profile/A", message)
        self.assertIn(cannot_be_read(self.name, errno.EIO), message)
        self.assertNotIn(self.workspace, message)
        with self.assertRaises(FileNotFoundError):
            self.manager.get_library("Copy")


class EditSectionDialogTest(unittest.TestCase):
    """The edit caller: Edit Section in the Library Manager."""

    def setUp(self):
        cards.TestCustomProfileCards.setUpClass()
        self.fixture = cards.TestCustomProfileCards("runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.dialog = self.fixture.dialog
        asset = self.fixture._create_published_asset("unreadable", width=80, height=40)
        self.dialog.current_lib_data["Custom Profile"]["sizes"] = {
            "A": {"Weight": "25.12", "asset_path": asset, "object_name": "Section", "asset_id": "unreadable"}
        }
        self.fixture._select_family("Custom Profile")
        self.dialog.table_sizes.setCurrentCell(0, 0)

    def test_the_warning_names_the_asset(self):
        documents = set(App.listDocuments())
        self.fixture.warnings_logged.clear()
        with unreadable():
            self.dialog._on_edit_section()
        self.assertEqual(self.fixture.warnings_logged, [])
        self.assertEqual(
            self.dialog.lbl_status.text(),
            f"Failed to open section for editing: {cannot_be_read('unreadable.FCStd')}",
        )
        self.assertIsNone(self.dialog._active_edit_session)
        self.assertEqual(set(App.listDocuments()), documents)


class CreateProfileOkTest(unittest.TestCase):
    """The import caller: OK in Create Profile with a Custom Profile size."""

    def setUp(self):
        confirm_gui.TestCreateProfileConfirmGui.setUpClass()
        self.fixture = confirm_gui.TestCreateProfileConfirmGui("runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)

    def test_the_error_names_the_asset_and_rolls_back(self):
        fixture = self.fixture
        doc = fixture._new_doc("DocUnreadableAsset")
        App.setActiveDocument(doc.Name)
        with open(os.path.join(fixture.folder_lib_path, "library.json"), encoding="utf-8") as handle:
            asset_path = json.load(handle)["Custom Profile"]["sizes"]["CP-HOLE1"]["asset_path"]
        documents = set(App.listDocuments())
        objects = [obj.Name for obj in doc.Objects]
        fixture.recorded_modals.clear()
        preview_errors = []

        # Unreadable from the start: with a readable asset the preview imports the sketch and OK reuses it.
        # The live preview leaves its import error to sys.excepthook, as for a missing or refused asset.
        with unreadable(), patch.object(sys, "excepthook", side_effect=lambda *info: preview_errors.append(info[1])):
            panel = CreateProfileTaskPanel()
            fixture.panels.append(panel)
            Gui.Control.showDialog(panel)
            fixture._pump_events(50)
            fixture._select_profile(panel, fixture.folder_lib_name, "Custom Profile", "CP-HOLE1")
            panel.form_proxy.sb_length.setValue(100.0)
            ok_button = fixture._find_dialog_button(QtWidgets.QDialogButtonBox.Ok)
            self.assertIsNotNone(ok_button)
            ok_button.click()
            fixture._pump_events(300)

        self.assertEqual(fixture.recorded_modals, [])
        text = f"Failed to create profile: {cannot_be_read(os.path.basename(asset_path))}"
        self.assertEqual([message.strip() for message in notified()].count(text), 1)
        self.assertEqual([obj.Name for obj in doc.Objects], objects)
        self.assertEqual(set(App.listDocuments()), documents)


if __name__ == "__main__":
    unittest.main()
