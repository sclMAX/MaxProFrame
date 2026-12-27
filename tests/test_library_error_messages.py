"""What stops an action of the library manager is told where the user is looking, not in a window (S4)."""

import copy
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

import test_library_usability as library_tests
import test_sketch_section_review as review_tests
import test_unified_custom_profile_editor as editor_tests
from PySide import QtCore, QtWidgets
from test_error_messages import notified, reported

from freecad.maxproframe import library_manager_dialog as ui
from freecad.maxproframe.ff_tools import translate

DUPLICATE = "Duplicate size codes found: %s. Each size must have a unique code."
SECTIONS = "freecad.maxproframe.section_library."


def watch_windows(case):
    """The one mock behind every window that only informs, checked to stay closed when ``case`` ends."""
    windows = Mock()
    box = patch.multiple(QtWidgets.QMessageBox, warning=windows, critical=windows, information=windows)
    box.start()
    case.addCleanup(box.stop)
    case.addCleanup(windows.assert_not_called)
    return windows


class ToldCase(unittest.TestCase):
    def assert_told(self, label, action, text):
        """``action`` shows ``text`` in ``label`` and writes it in the Report view once, without a notification."""
        before = reported(text)
        action()
        self.assertEqual(label.text(), text)
        self.assertFalse(label.isHidden())
        self.assertFalse(any(text in message for message in notified()))
        self.assertEqual(reported(text), before + 1)


class TestStatusLine(ToldCase):
    def setUp(self):
        library_tests.TestLibraryUsability.setUp(self)
        self.windows = watch_windows(self)

    def check(self, cases):
        """Each case, from the library as saved: its name, the action, whether it is an error, the text, its values."""
        for name, action, is_error, text, *values in cases:
            with self.subTest(name):
                self.dialog.is_dirty = False
                self.dialog._active_edit_session = None
                self.dialog.refresh_libraries(select_name="Catalog")
                self.dialog.combo_family.setCurrentText("Custom Profile")
                self.assert_told(
                    self.dialog.lbl_status, action, translate("MaxProFrame", text) % tuple(values) if values else text
                )
                self.assertEqual(self.dialog.lbl_status.property("is_error"), is_error)
                self.assertEqual(self.dialog.lbl_status.property("is_warning"), not is_error)

    def duplicate_code(self):
        self.dialog.table_sizes.item(1, 0).setText("PGC100")

    def test_library_and_family_errors(self):
        dialog, manager = self.dialog, self.manager
        failure = OSError("no disk")

        def failing(method, action):
            def run():
                with (
                    patch.object(manager, method, side_effect=failure),
                    patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.Yes),
                    patch.object(QtWidgets.QFileDialog, "getExistingDirectory", return_value="folder"),
                ):
                    action()

            return run

        def other_family(select):
            def run():
                self.duplicate_code()
                select()
                self.assertEqual(dialog.current_family, "Custom Profile")
                self.assertEqual(dialog.combo_family.currentText(), "Custom Profile")
                self.assertEqual(dialog.list_families.currentRow(), dialog.combo_family.currentIndex())

            return run

        load = "Error loading library '%s': %s"
        unregister = "Could not unregister folder library '%s': %s"
        self.check(
            (
                (
                    "list",
                    failing("list_libraries", dialog.refresh_libraries),
                    True,
                    "Error loading libraries: %s",
                    failure,
                ),
                ("load", failing("get_library", dialog.refresh_libraries), True, load, "Catalog", failure),
                (
                    "register",
                    failing("register_folder_library", dialog._on_register_folder_library),
                    True,
                    "Could not register folder library: %s",
                    failure,
                ),
                (
                    "unregister",
                    failing("unregister_folder_library", dialog._on_delete_library),
                    True,
                    unregister,
                    "Catalog",
                    failure,
                ),
                ("combo", other_family(lambda: dialog.combo_family.setCurrentText("Pipe")), False, DUPLICATE, "PGC100"),
                ("list row", other_family(lambda: dialog.list_families.setCurrentRow(1)), False, DUPLICATE, "PGC100"),
            )
        )

    def test_size_errors(self):
        dialog = self.dialog

        def no_row():
            dialog.table_sizes.setCurrentCell(-1, -1)
            dialog._on_calc_weight()

        def bad_height():
            dialog.table_sizes.item(0, 1).setText("tall")
            dialog.table_sizes.selectRow(0)
            with patch.object(QtWidgets.QInputDialog, "getItem", return_value=("Steel (7.85 g/cm³)", True)):
                dialog._on_calc_weight()

        def with_asset(action):
            def run():
                item = dialog.table_sizes.item(0, 0)
                item.setData(QtCore.Qt.UserRole, {**item.data(QtCore.Qt.UserRole), "asset_path": "../a.FCStd"})
                dialog.table_sizes.selectRow(0)
                with (
                    patch(SECTIONS + "resolve_and_validate_asset_path", side_effect=ValueError("outside")),
                    patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.Yes),
                ):
                    action()
                self.assertEqual(dialog.table_sizes.rowCount(), 2)

            return run

        def save_deleted():
            dialog._staged_deleted_assets.add("../b.FCStd")
            dialog._on_save_library()

        def save_duplicate():
            self.duplicate_code()
            dialog._on_save_library()

        stored = copy.deepcopy(self.manager.get_library("Catalog"))
        weight = "Error calculating weight: %s"
        deleting = "Cannot delete size with invalid asset path: %s"
        saving = "Error saving library: %s"
        self.check(
            (
                ("no row", no_row, False, translate("MaxProFrame", "Select a row to calculate weight.")),
                ("weight", bad_height, True, weight, "could not convert string to float: 'tall'"),
                ("delete", with_asset(dialog._on_delete_size), True, deleting, "outside"),
                ("save", with_asset(dialog._on_save_library), True, saving, "outside"),
                ("save deleted", with_asset(save_deleted), True, saving, "outside"),
                ("save duplicate", save_duplicate, True, DUPLICATE, "PGC100"),
            )
        )
        self.assertEqual(self.manager.get_library("Catalog"), stored)

    def session(self, **changes):
        index = QtCore.QPersistentModelIndex(self.dialog.table_sizes.model().index(0, 0))
        values = {"library_root": self.folder, "family": "Custom Profile", "persistent_index": index, **changes}
        self.dialog._active_edit_session = Mock(**values)
        return self.dialog._active_edit_session

    def test_section_errors(self):
        dialog = self.dialog

        def capture():
            dialog.current_lib_meta = {**dialog.current_lib_meta, "is_folder": False}
            dialog._on_capture_section()

        def import_editing():
            self.session()
            dialog._on_import_dxf()

        def edit(row, props=None, **patches):
            def run():
                dialog.table_sizes.setCurrentCell(row, 0)
                if props:
                    dialog.table_sizes.item(row, 0).setData(QtCore.Qt.UserRole, props)
                with patch.multiple(SECTIONS[:-1], **patches) if patches else nullcontext():
                    dialog._on_edit_section()
                self.assertIsNone(dialog._active_edit_session)

            return run

        def apply(**changes):
            def run():
                session = self.session(**changes)
                dialog.apply_section_edit()
                self.assertIs(dialog._active_edit_session, session)
                session.close.assert_not_called()

            return run

        asset = {"asset_path": "sections/a.FCStd"}
        outside = Mock(side_effect=ValueError("outside"))
        locked = Mock(**{"return_value.open.side_effect": OSError("locked")})

        def plain(text):
            return translate("MaxProFrame", text)

        self.check(
            (
                (
                    "capture",
                    capture,
                    False,
                    plain("Custom section capture is only available for folder libraries."),
                ),
                ("import", import_editing, False, plain("Finish the active section edit before importing DXF.")),
                ("no row", edit(-1), False, plain("Select a section row to edit.")),
                ("no asset", edit(0), False, plain("Selected row does not have a linked section geometry asset.")),
                (
                    "path",
                    edit(0, asset, resolve_and_validate_asset_path=outside),
                    True,
                    "Invalid asset path: %s",
                    "outside",
                ),
                (
                    "open",
                    edit(0, asset, resolve_and_validate_asset_path=Mock(), SectionEditSession=locked),
                    True,
                    "Failed to open section for editing: %s",
                    "locked",
                ),
                (
                    "no session",
                    dialog.apply_section_edit,
                    False,
                    plain("No active section edit session. Click 'Edit Section' first."),
                ),
                (
                    "library",
                    apply(library_root=self.temp.name),
                    False,
                    plain("Active edit session belongs to a different library."),
                ),
                ("family", apply(family="Pipe"), False, plain("Active edit session belongs to a different family.")),
                (
                    "apply",
                    apply(**{"apply.side_effect": ValueError("open wire")}),
                    True,
                    "Failed to apply section edit: %s",
                    "open wire",
                ),
            )
        )

    def test_an_edit_closed_with_its_changes_lost_still_opens_a_window(self):
        self.dialog.combo_family.setCurrentText("Custom Profile")
        for index, text in (
            (None, "Target section row was removed or is invalid."),
            (Mock(**{"row.return_value": 99}), "Target section row index is out of bounds."),
        ):
            with self.subTest(text):
                session = self.session(persistent_index=index)
                self.dialog.apply_section_edit()
                self.windows.assert_called_once_with(
                    self.dialog, translate("MaxProFrame", "Warning"), translate("MaxProFrame", text)
                )
                session.close.assert_called_once_with(discard_uncommitted=True)
                self.windows.reset_mock()

    def test_the_reason_is_in_sight_while_the_unsaved_changes_question_is_open(self):
        self.dialog.combo_family.setCurrentText("Custom Profile")
        self.dialog.show()
        self.duplicate_code()
        text = translate("MaxProFrame", DUPLICATE) % "PGC100"
        seen = []

        def cancel(*args):
            seen.append((self.dialog.lbl_status.isVisible(), self.dialog.lbl_status.text()))
            return QtWidgets.QMessageBox.Cancel

        with patch.object(QtWidgets.QMessageBox, "question", side_effect=cancel):
            self.assert_told(self.dialog.lbl_status, self.dialog._on_new_library, text)
        self.assertEqual(seen, [(True, text)])
        self.assertTrue(self.dialog.is_dirty)

    def test_adding_a_family_keeps_the_reason_the_current_one_cannot_be_left(self):
        self.dialog.combo_family.setCurrentText("Custom Profile")
        self.duplicate_code()
        with (
            patch.object(ui.AddFamilyDialog, "exec_", return_value=QtWidgets.QDialog.Accepted),
            patch.object(ui.AddFamilyDialog, "get_values", return_value=("Round Bar", False)),
        ):
            self.assert_told(
                self.dialog.lbl_status,
                self.dialog.btn_add_family.click,
                translate("MaxProFrame", DUPLICATE) % "PGC100",
            )
        self.assertIn("Round Bar", self.dialog.current_lib_data)
        self.assertEqual(self.dialog.current_family, "Custom Profile")
        self.assertTrue(self.dialog.is_dirty)

    def test_a_long_text_wraps_without_widening_the_window(self):
        self.dialog.show()
        self.dialog.resize(self.dialog.minimumSize())
        self.app.processEvents()
        width, least = self.dialog.width(), self.dialog.minimumSizeHint().width()
        label = self.dialog.lbl_status
        self.assertEqual(label.textFormat(), QtCore.Qt.PlainText)
        for reason in ("<b>a reason</b> " * 40, "x" * 600):
            with self.subTest(reason[:12]):
                with patch.object(self.manager, "list_libraries", side_effect=OSError(reason)):
                    self.dialog.refresh_libraries()
                self.app.processEvents()
                self.assertEqual(self.dialog.width(), width)
                self.assertEqual(self.dialog.minimumSizeHint().width(), least)
                self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))


class TestReview(ToldCase):
    snapshot = review_tests.TestSketchSectionReview.snapshot
    sketch = review_tests.TestSketchSectionReview.sketch
    start = review_tests.TestSketchSectionReview.start

    def setUp(self):
        review_tests.TestSketchSectionReview.setUp(self)

    def test_the_reason_is_in_the_review_until_it_is_corrected(self):
        first, second = self.sketch("First"), self.sketch("Second", 20)
        ui.Gui.Selection.clearSelection()
        review = self.start()
        ui.Gui.Selection.addSelection(first.Document.Name, first.Name)
        errors = review.label_errors
        self.assertTrue(errors.isHidden())
        review.le_code.setText("")
        empty = "No se pudo agregar la sección: Introduzca un código de tamaño no vacío."
        self.assert_told(errors, review.btn_add.click, empty)
        for field in (review.le_code, review.le_description):
            self.assertGreaterEqual(field.height(), field.minimumSizeHint().height())

        for corrected in (
            lambda: review.le_code.setText(" "),
            lambda: review.combo_sketch.setCurrentIndex(
                review.combo_sketch.findData((second.Document.Name, second.Name))
            ),
            lambda: ui.Gui.Selection.addSelection(first.Document.Name, first.Name),
        ):
            corrected()
            self.assertTrue(errors.isHidden())
            review.btn_add.click()
            self.assertTrue(errors.isVisible())

        review.le_code.setText("A")
        seen = []

        def full(*args, **kwargs):
            seen.append(errors.isHidden())
            raise OSError("Disk full")

        with patch.object(ui, "save_section_asset", side_effect=full):
            for _ in range(2):
                review.btn_add.click()
                self.assertTrue(errors.isVisible())
                self.assertEqual(errors.text(), "No se pudo agregar la sección: Disk full")
        self.assertEqual(seen, [True, True])


class TestEditor(ToldCase):
    def setUp(self):
        self.case = editor_tests.TestUnifiedCustomProfileEditor("test_accept_restores_workbench")
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.dialog = self.case.dialog
        watch_windows(self)

    def test_the_reason_is_in_the_editor_until_it_is_corrected(self):
        def edit(modal):
            errors = modal.label_errors
            self.assertTrue(errors.isHidden())
            modal.code.setText("")
            text = translate("MaxProFrame", "Enter a non-empty size code.")
            self.assert_told(errors, modal.accept, text)
            for field in (modal.code, modal.description, modal.weight):
                self.assertGreaterEqual(field.height(), field.minimumSizeHint().height())
            for field, value in ((modal.code, " "), (modal.description, "new"), (modal.weight, "3")):
                field.setText(value)
                self.assertTrue(errors.isHidden())
                modal.accept()
                self.assertTrue(errors.isVisible())
            modal.code.setText("A")
            with patch.object(modal, "_validate", side_effect=lambda: self.assertTrue(errors.isHidden())):
                errors.show()
                modal.accept()

        self.case.open_properties(edit)
        self.assertEqual(self.dialog.table_sizes.item(0, 7).text(), "3")

    def test_a_section_that_cannot_be_opened_is_told_in_the_reopened_editor(self):
        text = translate("MaxProFrame", "Failed to open section for editing: %s") % "locked"
        status = self.dialog.lbl_status.text()
        found = []

        def returned():
            modal = self.case.app.activeModalWidget()
            if modal is None:
                QtCore.QTimer.singleShot(10, returned)
                return
            try:
                found.append((modal.label_errors.isVisible(), modal.label_errors.text(), modal.description.text()))
            finally:
                modal.reject()

        def open_section(modal):
            modal.description.setText("Kept")
            QtCore.QTimer.singleShot(50, returned)
            modal.btn_geometry.click()

        locked = Mock(**{"return_value.open.side_effect": OSError("locked")})
        before = reported(text)
        with patch(SECTIONS + "SectionEditSession", locked):
            self.case.open_properties(open_section)
        self.assertEqual(found, [(True, text, "Kept")])
        self.assertEqual(self.dialog.lbl_status.text(), status)
        self.assertFalse(any(text in message for message in notified()))
        self.assertEqual(reported(text), before + 1)

    def test_a_section_that_cannot_be_applied_is_told_in_the_editor(self):
        editor, working, _ = self.case.begin_geometry()
        text = translate("MaxProFrame", "Failed to apply section edit: %s") % "open wire"
        seen = []

        def fail(**kwargs):
            seen.append(editor.label_errors.isHidden())
            raise ValueError("open wire")

        with patch.object(self.dialog._active_edit_session, "apply", side_effect=fail):
            self.assert_told(editor.label_errors, editor.accept, text)
            self.assertTrue(editor.label_errors.isVisible())
            editor.accept()
        self.assertEqual(seen, [True, True])
        self.assertTrue(editor.isVisible())
        self.assertFalse(self.dialog.isVisible())
        self.assertIsNotNone(ui.Gui.getDocument(working.Name).getInEdit())
        self.assertEqual(self.case.files(), self.case.original_files)
