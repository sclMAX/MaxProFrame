"""Length fields in the unit schema the user chose in FreeCAD, with their value in mm (odd/tasks/user-units.md)."""

import unittest

import FreeCAD as App
import FreeCADGui as Gui
from miter_helpers import use_language
from PySide import QtCore, QtGui, QtWidgets

from freecad.maxproframe.expression_fields import bind, length_field

INTERNAL, IMPERIAL_DECIMAL, CENTIMETER, BUILDING = 0, 3, 4, 5
INCH = 25.4


def use_schema(test, schema):
    """Show the unit ``schema`` during ``test``, set on its document: FreeCAD goes back to it on activation."""
    test.addCleanup(App.Units.setSchema, App.Units.getSchema())
    QtWidgets.QApplication.processEvents()  # The activation of a document just made is still due.
    test.doc.UnitSystem = test.doc.getEnumerationsOfProperty("UnitSystem")[schema]
    App.setActiveDocument(test.doc.Name)
    App.Units.setSchema(schema)


def write(spin, text):
    """Write ``text`` over the text of ``spin``, key by key."""
    line = spin.lineEdit()
    line.selectAll()
    for char in text:
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            key = QtGui.QKeyEvent(kind, 0, QtCore.Qt.NoModifier, char)
            QtWidgets.QApplication.sendEvent(line, key)


def leave(spin):
    """Take the focus out of ``spin``, which writes its value again."""
    QtWidgets.QApplication.sendEvent(spin, QtGui.QFocusEvent(QtCore.QEvent.FocusOut))
    QtWidgets.QApplication.processEvents()


class UnitFieldTest(unittest.TestCase):
    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        use_language(self, "English", "en_US")
        self.doc = App.newDocument("UserUnitsTest")
        self.addCleanup(App.closeDocument, self.doc.Name)
        self.window = QtWidgets.QWidget()
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)
        self.layout = QtWidgets.QVBoxLayout(self.window)

    def field(self, value, minimum=0.0, maximum=1000.0):
        spin = length_field(minimum, maximum, value)
        self.layout.addWidget(spin)
        self.window.show()
        self.app.processEvents()
        return spin

    def test_the_schemas_in_mm_keep_the_field_in_mm(self):
        use_schema(self, INTERNAL)
        spin = self.field(12.25)

        self.assertIsInstance(spin, QtWidgets.QDoubleSpinBox)
        self.assertEqual((spin.lineEdit().text(), spin.value()), ("12.25 mm", 12.25))

    def test_the_field_shows_the_unit_of_the_user(self):
        for schema, text in ((IMPERIAL_DECIMAL, "0.0625 in"), (CENTIMETER, "0.159 cm")):
            with self.subTest(schema=schema):
                use_schema(self, schema)
                self.assertEqual(self.field(INCH / 16).lineEdit().text(), text)

    def test_a_value_nobody_touched_stays_exact(self):
        for schema in (IMPERIAL_DECIMAL, CENTIMETER, BUILDING):
            with self.subTest(schema=schema):
                use_schema(self, schema)
                spin = self.field(30.123456)
                changes = []
                spin.valueChanged.connect(changes.append)
                spin.interpretText()
                leave(spin)

                self.assertEqual((spin.value(), changes), (30.123456, []))

    def test_what_is_written_is_read_in_the_unit_of_the_user_or_in_its_own(self):
        for schema in (IMPERIAL_DECIMAL, BUILDING):
            use_schema(self, schema)
            for text, value in (
                ("2", 50.8),
                ("0.0625", INCH / 16),
                ("12.5 mm", 12.5),
                ("1' 6\"", 457.2),
                ('1" + 1/2"', 38.1),
            ):
                with self.subTest(schema=schema, text=text):
                    spin = self.field(10.0)
                    changes = []
                    spin.valueChanged.connect(changes.append)
                    write(spin, text)
                    self.assertAlmostEqual(spin.value(), value, places=9)
                    leave(spin)
                    self.assertAlmostEqual(spin.value(), value, places=9)
                    self.assertAlmostEqual(changes[-1], value, places=9)

    def test_an_unknown_text_goes_back_to_the_value(self):
        use_schema(self, IMPERIAL_DECIMAL)
        spin = self.field(INCH)
        write(spin, "abc")
        leave(spin)

        self.assertEqual((spin.value(), spin.lineEdit().text()), (INCH, "1.0000 in"))

    def test_the_range_is_in_mm(self):
        use_schema(self, IMPERIAL_DECIMAL)
        spin = self.field(10.0, minimum=5.0, maximum=50.8)
        spin.setValue(1.0)
        self.assertEqual(spin.value(), 5.0)
        write(spin, "3")
        leave(spin)

        self.assertEqual((spin.value(), spin.lineEdit().text()), (50.8, "2.0000 in"))

    def test_the_arrows_stop_at_the_range(self):
        use_schema(self, IMPERIAL_DECIMAL)
        spin = self.field(50.0, maximum=50.8)
        spin.stepUp()

        self.assertEqual((spin.value(), spin.lineEdit().text()), (50.8, "2.0000 in"))

    def test_the_minimum_shows_its_special_text_until_a_value_is_written(self):
        use_schema(self, IMPERIAL_DECIMAL)
        spin = self.field(0.0)
        spin.setSpecialValueText("Automatic")
        self.window.hide()
        self.window.show()
        leave(spin)
        self.assertEqual((spin.value(), spin.lineEdit().text()), (0.0, "Automatic"))
        write(spin, "1")
        leave(spin)
        self.assertEqual((spin.value(), spin.lineEdit().text()), (INCH, "1.0000 in"))
        spin.setValue(0.0)
        self.assertEqual(spin.lineEdit().text(), "Automatic")

    def test_a_panel_told_of_a_change_may_set_another_value(self):
        use_schema(self, IMPERIAL_DECIMAL)
        spin = self.field(10.0)
        spin.valueChanged.connect(lambda value: spin.setValue(50.8))
        spin.setValue(25.4)

        self.assertEqual((spin.value(), spin.lineEdit().text()), (50.8, "2.0000 in"))

    def test_set_value_tells_the_change_in_mm_unless_blocked(self):
        use_schema(self, IMPERIAL_DECIMAL)
        spin = self.field(10.0)
        changes = []
        spin.valueChanged.connect(changes.append)
        spin.setValue(30.123456)
        spin.setValue(30.123456)
        spin.blockSignals(True)
        spin.setValue(20.0)
        spin.blockSignals(False)

        self.assertEqual((spin.value(), changes), (20.0, [30.123456]))

    def test_an_expression_drives_the_field(self):
        use_schema(self, IMPERIAL_DECIMAL)
        varset = self.doc.addObject("App::VarSet", "VarSet")
        varset.addProperty("App::PropertyLength", "Size")
        varset.Size = 50.8
        box = self.doc.addObject("Part::Box", "Box")
        spin = self.field(10.0)
        self.assertTrue(bind(spin, box, "Length"))
        box.setExpression("Length", "VarSet.Size")
        self.doc.recompute()

        self.assertTrue(Gui.ExpressionBinding(spin).hasExpression())
        self.assertTrue(spin.isReadOnly())
        self.assertAlmostEqual(spin.value(), 50.8, places=9)


if __name__ == "__main__":
    unittest.main()
