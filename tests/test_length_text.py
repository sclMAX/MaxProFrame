"""Lengths written in the panels use the decimal separator of the current locale (odd/tasks/pending-followups.md, S4b).

``expression_fields.length_text`` writes the lengths of the Folded Bar corner list and tube label, Profile Pattern
and Drill Hole messages: up to two decimals, no trailing zeros, with the separator the number fields show.
"""

import unittest

import FreeCAD as App
from miter_helpers import use_language
from PySide import QtWidgets
from test_user_units import BUILDING, CENTIMETER, IMPERIAL_DECIMAL, use_schema

from freecad.maxproframe.expression_fields import length_text


class TestLengthText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def assertTexts(self, separator):
        for value, text in (
            (0.5, f"0{separator}5 mm"),
            (0.3, f"0{separator}3 mm"),
            (12.25, f"12{separator}25 mm"),
            (12.5, f"12{separator}5 mm"),
            (10.0, "10 mm"),
            (0.0, "0 mm"),
            (0.004, "0 mm"),
            # No group separator: the fields show none.
            (6000.0, "6000 mm"),
            (1234.5, f"1234{separator}5 mm"),
        ):
            with self.subTest(value=value):
                self.assertEqual(text, length_text(value))

    def test_spanish_writes_a_decimal_comma(self):
        use_language(self, "Spanish", "es_ES")

        self.assertTexts(",")

    def test_english_writes_a_decimal_point(self):
        use_language(self, "English", "en_US")

        self.assertTexts(".")

    def test_it_writes_the_unit_of_the_user_without_trailing_zeros(self):
        use_language(self, "English", "en_US")
        self.doc = App.newDocument("LengthTextTest")
        self.addCleanup(App.closeDocument, self.doc.Name)
        for schema, value, text in (
            (IMPERIAL_DECIMAL, 63.5, "2.5 in"),
            (IMPERIAL_DECIMAL, 254.0, "10 in"),
            (IMPERIAL_DECIMAL, 0.0, "0 in"),
            (CENTIMETER, 12.5, "1.25 cm"),
            (BUILDING, 38.1, '1" + 1/2"'),
        ):
            with self.subTest(schema=schema, value=value):
                use_schema(self, schema)
                self.assertEqual(text, length_text(value).replace(",", "."))


if __name__ == "__main__":
    unittest.main()
