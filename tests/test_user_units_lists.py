"""BOM, cut list and Piece Table in the unit of the user; scripts write mm (odd/tasks/user-units.md, S3, S4, S6)."""

import unittest
from unittest import mock

from test_bent_cut_list import BentListCase
from test_cut_list import cell
from test_user_units import BUILDING, CENTIMETER, IMPERIAL_DECIMAL, INTERNAL, use_schema

from freecad.maxproframe.create_bom import make_bom_from_objects
from freecad.maxproframe.piece_table import table_rows, write_table

# 19.6875 in: 500.1 mm rounded to the tenth would be 19.689 in.
LENGTH = 500.0625
CUT_LIST = dict(cut_list=True, stock_length=6096.0, kerf=2.54)


class ListUnitsTest(BentListCase):
    def lists_of(self, *pieces, **options):
        self.doc.recompute()
        bom, cuts = make_bom_from_objects(list(pieces), doc=self.doc, **CUT_LIST, **options)
        self.doc.recompute()
        return bom, cuts

    def cells(self, sheet, *addresses):
        return [cell(sheet, address) for address in addresses]

    def rows_by_id(self, sheet, first, columns):
        """{ID: texts} of the two rows of pieces from ``first``; the first of ``columns`` holds the ID."""
        found = {}
        for address in sorted(sheet.getUsedCells(), key=lambda a: int(a[1:])):
            row = int(address[1:])
            if address[0] == columns[0] and row >= first and len(found) < 2:
                found[cell(sheet, address)] = [cell(sheet, f"{column}{row}") for column in columns[1:]]
        return found

    def test_the_lists_of_the_panel_are_in_the_unit_of_the_user(self):
        straight, arc = self.straight(LENGTH), self.bent([(508, 90, 0)])
        self.number(straight, arc)
        weight = straight.ApproxWeight / 0.45359237
        # Feet and fractions are written in decimal inches: a column adds up.
        for schema in (IMPERIAL_DECIMAL, BUILDING):
            for group in (False, True):
                with self.subTest(schema=schema, group=group):
                    use_schema(self, schema)
                    bom, cuts = self.lists_of(straight, arc, user_units=True, group=group)
                    self.assertEqual(self.cells(bom, "E2", "L2"), ["Length (in)", "ApproxWeight (lb)"])
                    rows = self.rows_by_id(bom, 3, "BELO")
                    self.assertEqual(rows["1"], ["19.6875", f"{weight:.3f}", ""])
                    self.assertEqual((rows["2"][0], rows["2"][2]), ("31.4159", "R20.0000 90.0°"))
                    self.assertIsInstance(bom.get("E3"), float)
                    self.assertEqual(self.cells(cuts, "D1", "I1"), ["Length (in)", "Bends"])
                    rows = self.rows_by_id(cuts, 2, "CDI")
                    self.assertEqual(rows, {"1": ["19.6875", ""], "2": ["31.4159", "R20.0000 90.0°"]})
                    # Used: both pieces and two saw cuts of 0.1 in, of a bar of 240 in.
                    self.assertIn("used = 51.3034, left = 188.6966", cell(cuts, "A2"))
                    texts = [cell(cuts, address) for address in cuts.getUsedCells()]
                    for text in ("Length Used (in)", "Stock Used (in)", "51.3034", "240"):
                        self.assertIn(text, texts)
                    self.assertTrue([text for text in texts if "neutral axis (in)" in text])

    def test_a_metric_unit_keeps_the_weight_in_kg(self):
        piece = self.straight(LENGTH)
        use_schema(self, CENTIMETER)
        bom, _ = self.lists_of(piece, user_units=True)
        self.assertEqual(self.cells(bom, "E2", "E3", "L2"), ["Length (cm)", "50.01", "ApproxWeight (kg)"])
        self.assertEqual(bom.get("L3"), piece.ApproxWeight)

    def test_scripts_and_the_schemas_in_mm_write_the_list_in_mm(self):
        pieces = self.straight(LENGTH), self.bent([(508, 90, 0)])
        self.number(*pieces)
        use_schema(self, INTERNAL)
        expected = [{a: cell(s, a) for a in s.getUsedCells()} for s in self.lists_of(*pieces)]
        self.assertEqual(expected[0]["E2"], "Length")
        for schema, options in ((INTERNAL, dict(user_units=True)), (IMPERIAL_DECIMAL, {})):
            with self.subTest(schema=schema):
                use_schema(self, schema)
                sheets = self.lists_of(*pieces, **options)
                self.assertEqual([{a: cell(s, a) for a in s.getUsedCells()} for s in sheets], expected)

    def test_the_piece_table_is_in_the_unit_of_the_user(self):
        straight, arc = self.straight(LENGTH), self.bent([(508, 90, 0)])
        self.number(straight, arc)
        use_schema(self, IMPERIAL_DECIMAL)
        with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
            rows, _, _ = table_rows([[straight, arc]])
        self.assertEqual([(row[3], row[6]) for row in rows], [("19.6875", ""), ("31.4159", "R20.0000 90.0°")])
        sheet, _ = write_table(self.doc.addObject("Spreadsheet::Sheet", "Table"), rows)
        self.assertEqual(self.cells(sheet, "D1", "D2"), ["Length (in)", "19.6875"])


if __name__ == "__main__":
    unittest.main()
