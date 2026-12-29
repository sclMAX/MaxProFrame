"""The library editor in the unit of the user; the library keeps mm and kg/m (odd/tasks/user-units.md, S4-S6)."""

import unittest

import FreeCAD as App
import test_library_manager_dialog
from miter_helpers import use_language
from PySide import QtCore, QtWidgets
from test_user_units import CENTIMETER, IMPERIAL_DECIMAL, use_schema

from freecad.maxproframe.library_manager_dialog import ProfileLibraryManagerDialog
from freecad.maxproframe.user_units import INCHES, linear_weight_text, shown_number, stored_number

SIZE = {"Size": "2x2", "Height": "50.8", "Width": "50.8", "Thickness": "1.234567", "Weight": "2.98"}


class UnitNumbersTest(unittest.TestCase):
    def test_numbers_go_to_the_unit_of_the_user_and_back(self):
        for stored, shown in (("50.8", "2"), ("1.5875", "0.0625"), ("0", "0"), ("", ""), ("abc", "abc")):
            with self.subTest(stored=stored):
                self.assertEqual(shown_number(stored, INCHES.mm), shown)
                self.assertEqual(stored_number(shown, INCHES.mm), stored)
        for written, stored in (("0,0625", "1.5875"), ("12 mm", "12"), ("1/2 in", "12.7"), ("3 kg", "3 kg")):
            with self.subTest(written=written):
                self.assertEqual(stored_number(written, INCHES.mm), stored)


class LibraryInInches(unittest.TestCase):
    # The dialogs of those tests, without running them again.
    setUpClass, tearDownClass = (
        test_library_manager_dialog.TestLibraryManagerDialog.setUpClass,
        test_library_manager_dialog.TestLibraryManagerDialog.tearDownClass,
    )
    _own_manager = test_library_manager_dialog.TestLibraryManagerDialog._own_manager
    _close_owned_managers = test_library_manager_dialog.TestLibraryManagerDialog._close_owned_managers
    _reset_translations = test_library_manager_dialog.TestLibraryManagerDialog._reset_translations

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        use_language(self, "English", "en_US")
        self.doc = App.newDocument("UnitsLibraryTest")
        self.addCleanup(App.closeDocument, self.doc.Name)
        test_library_manager_dialog.TestLibraryManagerDialog.setUp(self)
        self.manager.save_user_library(
            "Mine", {"Tubes": {"canonical_family": "Square", "norm": "", "fillet": False, "sizes": {"2x2": dict(SIZE)}}}
        )

    def dialog(self):
        dialog = self._own_manager(ProfileLibraryManagerDialog(library_manager=self.manager))
        dialog.refresh_libraries(select_name="Mine")
        return dialog

    def shown(self, table, column):
        index = table.model().index(0, column)
        return table.itemDelegateForIndex(index).displayText(index.data(), QtCore.QLocale())

    def edit(self, table, column, text=None):
        """Open the editor of a cell of the first row, write ``text`` if any and close it."""
        index = table.model().index(0, column)
        delegate = table.itemDelegateForIndex(index)
        editor = delegate.createEditor(table, QtWidgets.QStyleOptionViewItem(), index)
        self.addCleanup(editor.deleteLater)
        delegate.setEditorData(editor, index)
        if text is not None:
            editor.setText(text)
        delegate.setModelData(editor, table.model(), index)

    def test_the_table_shows_and_takes_inches_and_keeps_mm(self):
        use_schema(self, IMPERIAL_DECIMAL)
        table = self.dialog().table_sizes
        titles = [table.horizontalHeaderItem(column).text() for column in (1, 3, 7)]
        self.assertEqual(titles, ["Side [in]", "Thickness [in]", "Weight [lb/ft]"])
        self.assertEqual([self.shown(table, column) for column in (0, 1, 3, 7)], ["2x2", "2", "0.0486", "2.0025"])
        self.edit(table, 3)
        self.assertEqual(table.item(0, 3).text(), "1.234567")
        self.edit(table, 7, "3")
        self.assertAlmostEqual(float(table.item(0, 7).text()), 4.464492, places=6)
        self.edit(table, 1, "2.5")
        self.assertEqual(table.item(0, 1).text(), "63.5")
        self.assertEqual(table.item(0, 2).text(), "63.5")

    def test_a_metric_unit_keeps_the_weight_in_kg_m(self):
        use_schema(self, CENTIMETER)
        table = self.dialog().table_sizes
        self.assertEqual([table.horizontalHeaderItem(c).text() for c in (1, 7)], ["Side [cm]", "Weight [kg/m]"])
        self.assertEqual([self.shown(table, column) for column in (1, 7)], ["5.08", "2.98"])

    def test_in_mm_the_table_is_as_it_was(self):
        use_schema(self, 0)
        table = self.dialog().table_sizes
        self.assertEqual([table.horizontalHeaderItem(c).text() for c in (1, 7)], ["Side [mm]", "Weight [kg/m]"])
        self.assertIsNone(table.itemDelegateForColumn(1))

    def test_a_linear_weight_is_written_in_lb_ft_in_the_imperial_schemas(self):
        for schema, text in ((0, "2.98 kg/m"), (CENTIMETER, "2.98 kg/m"), (IMPERIAL_DECIMAL, "2.0025 lb/ft")):
            use_schema(self, schema)
            self.assertEqual(linear_weight_text(2.98), text)


if __name__ == "__main__":
    unittest.main()
