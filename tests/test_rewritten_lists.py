"""BOM, Cut List and Piece Table made again in their sheet: the whole old list goes, what the user added stays."""

import os
import re
import tempfile
import unittest

import FreeCAD as App
from miter_helpers import use_language
from test_cut_list import CutListFixture, cell

from freecad.maxproframe.create_bom import make_bom_from_objects
from freecad.maxproframe.piece_table import write_table

RED = (1.0, 0.0, 0.0, 1.0)


def contents(sheet):
    """{address: content} of the cells of ``sheet`` with something in them."""
    return {address: sheet.getContents(address) for address in sheet.getNonEmptyCells()}


class RewrittenListsFixture(CutListFixture):
    def setUp(self):
        super().setUp()
        self.doc.UndoMode = 1
        self.warnings = []
        self.addCleanup(setattr, App.Console, "PrintWarning", App.Console.PrintWarning)
        App.Console.PrintWarning = self.warnings.append
        self.many = [self.tube_with_id(str(number), BevelACutY=45.0) for number in range(1, 13)]
        self.one = self.many[:1]

    def make(self, objects, bom=None, cuts=None, **options):
        sheets = make_bom_from_objects(
            objects, name="List", cut_list=True, bom_spreadsheet=bom, cutlist_spreadsheet=cuts, doc=self.doc, **options
        )
        self.doc.recompute()
        return sheets

    def unrecorded(self, *lists):
        """A sheet with the cells of ``lists`` written over each other, as the releases before this one left them."""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Old")
        for cells in lists:
            for address, content in cells.items():
                sheet.set(address, content)
        self.doc.recompute()
        return sheet

    def row_of(self, sheet, text):
        return next(row for row in range(1, 200) if cell(sheet, f"A{row}") == text)


class TestRewrittenLists(RewrittenListsFixture):
    def test_a_new_bom_has_the_cells_it_always_had(self):
        self.one[0].Label = "Post"
        bom, _ = self.make(self.one)
        weight, price = (self.unrecorded({"A1": str(value)}) for value in (self.one[0].ApproxWeight, self.one[0].Price))
        cells = contents(bom)
        self.assertEqual(
            [cells.pop(f"{column}3") for column in "BCDEFGHJKLMN"],
            ["1", "'Rectangular Hollow", "'80x40x2", f"{self.one[0].Length.Value:g}", "'45.0 <80", "'0.0", "'|_/"]
            + ["1", "'Metal", weight.getContents("A1"), price.getContents("A1"), "'Post"],
        )
        self.assertEqual(cells.pop("A1"), "'Profiles")
        titles = "Parent ID Family SizeName Length CutAngle1 CutAngle2 Ends Drill/Cutout Quantity Material ApproxWeight"
        self.assertEqual(
            [cells.pop(f"{column}2") for column in "ABCDEFGHIJKLMN"],
            [f"'{title}" for title in (*titles.split(), "Price/U", "Name")],
        )
        # What is left is the legend, two rows below: its title and nine marks with their text.
        self.assertEqual(cells.pop("A6"), "'Legend")
        self.assertEqual(set(cells), {f"{column}{row}" for column in "AB" for row in range(7, 16)})
        self.assertEqual(set(bom.getUsedCells()), set(contents(bom)))

    def test_twelve_pieces_to_one_and_back_leave_nothing_of_the_old_list(self):
        many = [contents(sheet) for sheet in self.make(self.many)]
        one = [contents(sheet) for sheet in self.make(self.one)]
        sheets = self.make(self.many)
        for objects, expected in ((self.one, one), (self.many, many), (self.one, one)):
            self.assertEqual(sheets, self.make(objects, *sheets))
            self.assertEqual([contents(sheet) for sheet in sheets], expected)
            self.assertEqual([set(sheet.getUsedCells()) for sheet in sheets], [set(cells) for cells in expected])
        self.assertEqual(self.warnings, [])

    def test_the_parts_section_goes_too(self):
        link = self.doc.addObject("App::Link", "TubeLink")
        link.LinkedObject = self.many[0]
        link.addExtension("Part::AttachExtensionPython")
        link.addProperty("App::PropertyString", "PID", "MaxProFrame", "Profile ID").PID = "L1"
        bom, cuts = self.make([*self.many, link], include_links=True)
        self.assertEqual(cell(bom, f"B{self.row_of(bom, 'Parts') + 2}"), "L1")
        fresh = contents(self.make(self.one)[0])
        old = self.unrecorded(contents(bom))
        for sheet in (bom, old):
            self.make(self.one, sheet, cuts)
            self.assertEqual(contents(sheet), fresh)

    def test_the_same_list_twice_gives_the_same_sheet(self):
        sheets = self.make(self.many)
        before = [contents(sheet) for sheet in sheets]
        self.make(self.many, *sheets)
        self.assertEqual([contents(sheet) for sheet in sheets], before)

    def test_another_language_in_between(self):
        fresh = [contents(sheet) for sheet in self.make(self.one)]
        sheets = self.make(self.one)
        use_language(self, "Spanish", "es_ES")
        self.make(self.many, *sheets)
        self.assertEqual(cell(sheets[0], "A1"), "Perfiles")
        use_language(self, "English", "en_US")
        self.make(self.one, *sheets)
        self.assertEqual([contents(sheet) for sheet in sheets], fresh)

    def test_texts_formulas_formats_and_aliases_beside_and_below_stay(self):
        fresh = [contents(sheet) for sheet in self.make(self.one)]
        sheets = self.make(self.many)
        for sheet in sheets:
            sheet.set("Q2", "Notes")
            sheet.set("Q3", "2.5")
            sheet.setAlias("Q3", "margin")
            sheet.setBackground("Q3", RED)
            sheet.set("A60", "=margin * 2")
            sheet.setStyle("A60", "bold")
            sheet.set("B60", "Checked by Ana")
        self.make(self.one, *sheets)
        for sheet, cells in zip(sheets, fresh):
            self.assertEqual(
                contents(sheet), cells | {"Q2": "'Notes", "Q3": "2.5", "A60": "=margin * 2", "B60": "'Checked by Ana"}
            )
            self.assertEqual((sheet.getAlias("Q3"), sheet.getBackground("Q3")), ("margin", RED))
            self.assertEqual((sheet.getStyle("A60"), sheet.get("A60")), ({"bold"}, 5.0))

    def test_format_and_alias_given_to_cells_of_the_list_stay(self):
        bom, cuts = self.make(self.many)
        # E3 is in both lists, E12 only in the long one, A4 empty in both.
        for address, alias in (("E3", "first_length"), ("E12", "last_length"), ("A4", "no_parent")):
            bom.setAlias(address, alias)
            bom.setBackground(address, RED)
            bom.setStyle(address, "bold")
            bom.setAlignment(address, "right")
        bom.setColumnWidth("E", 222)
        self.make(self.one, bom, cuts)
        self.assertEqual(cell(bom, "E12"), "")
        self.assertNotIn("E12", bom.getNonEmptyCells())
        for address, alias in (("E3", "first_length"), ("E12", "last_length"), ("A4", "no_parent")):
            self.assertEqual(
                (bom.getAlias(address), bom.getBackground(address), bom.getStyle(address), bom.getAlignment(address)),
                (alias, RED, {"bold"}, {"right"}),
            )
        self.assertEqual(bom.getColumnWidth("E"), 222)
        self.make(self.many, bom, cuts)
        self.assertEqual(bom.get("last_length"), bom.get("E12"))

    def test_an_edited_cell_the_new_list_does_not_need_stays(self):
        fresh = contents(self.make(self.one)[0])
        bom, cuts = self.make(self.many)
        bom.set("M9", "25")
        self.make(self.one, bom, cuts)
        self.assertEqual(contents(bom), fresh | {"M9": "25"})
        self.assertEqual(self.warnings, [])

    def test_an_edited_cell_the_new_list_needs_moves_beside_with_a_warning(self):
        bom, cuts = self.make(self.many)
        fresh = contents(bom)
        bom.set("M9", "25")
        bom.setBackground("M9", RED)
        bom.setAlias("M9", "price")
        self.make(self.many, bom, cuts)
        self.assertEqual(contents(bom), fresh | {"O9": "25"})
        self.assertEqual((bom.getBackground("O9"), bom.getBackground("M9")), (RED, RED))
        # The alias names a cell of the list.
        self.assertEqual(bom.getAlias("M9"), "price")
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("M9 -> O9", self.warnings[0])
        self.make(self.many, bom, cuts)
        self.assertEqual(contents(bom), fresh | {"O9": "25"})
        self.assertEqual(len(self.warnings), 1)

    def test_an_edit_equal_to_the_new_list_is_the_list(self):
        bom, cuts = self.make(self.one)
        self.one[0].PID = "7"
        bom.set("B3", "7")
        self.make(self.one, bom, cuts)
        self.assertEqual(contents(bom), contents(self.make(self.one)[0]))
        self.assertEqual(self.warnings, [])

    def test_a_note_in_an_empty_cell_of_the_list_stays_there(self):
        bom, cuts = self.make(self.many)
        fresh = contents(bom)
        bom.set("A5", "left side")
        bom.setStyle("A5", "italic")
        self.make(self.many, bom, cuts)
        self.assertEqual(contents(bom), fresh | {"A5": "'left side"})
        self.assertEqual(bom.getStyle("A5"), {"italic"})

    def test_a_value_inside_the_list_moves_with_its_alias_and_what_uses_it(self):
        parent = self.doc.addObject("App::DocumentObjectGroup", "Frame")
        bom, cuts = self.make(self.many)
        bom.set("A5", "4")
        bom.setAlias("A5", "feet")
        bom.set("Q1", "=feet * 2")
        box = self.doc.addObject("Part::Box", "Box")
        box.setExpression("Length", f"{bom.Name}.feet * 3")
        self.doc.recompute()
        parent.Group = self.many
        self.make([parent], bom, cuts)
        self.assertEqual(cell(bom, "A5"), "Frame")
        self.assertEqual((bom.getContents("R5"), bom.getAlias("R5"), bom.getAlias("A5")), ("4", "feet", None))
        self.assertEqual((bom.getContents("Q1"), bom.get("Q1"), box.Length.Value), ("=feet * 2", 8.0, 12.0))
        self.assertIn("A5 -> R5", self.warnings[0])

    def test_what_is_below_goes_down_when_the_list_grows(self):
        fresh = contents(self.make(self.many)[0])
        bom, cuts = self.make(self.one)
        end = max(int(re.search(r"\d+", address).group()) for address in contents(bom))
        bom.set(f"A{end + 2}", "Transport")
        bom.set(f"C{end + 2}", "120")
        bom.setAlias(f"C{end + 2}", "transport")
        bom.setBackground(f"C{end + 2}", RED)
        bom.set(f"C{end + 3}", f"=C{end + 2} * 2")
        bom.set("Q3", f"=C{end + 3} + 1")
        self.doc.recompute()
        self.make(self.many, bom, cuts)
        below = end + 2 + 11
        self.assertEqual(
            contents(bom),
            fresh
            | {f"A{below}": "'Transport", f"C{below}": "120", f"C{below + 1}": f"=C{below} * 2"}
            | {"Q3": f"=C{below + 1} + 1"},
        )
        self.assertEqual((bom.getAlias(f"C{below}"), bom.getBackground(f"C{below}")), ("transport", RED))
        self.assertEqual(bom.get("Q3"), 241.0)
        # Going back and forth moves nothing more.
        after = contents(bom)
        self.make(self.one, bom, cuts)
        self.make(self.many, bom, cuts)
        self.assertEqual(contents(bom), after)
        self.assertEqual(self.warnings, [])

    def test_what_is_beside_goes_right_when_the_list_gets_wider(self):
        bom, cuts = self.make(self.many)
        fresh = contents(bom)
        # A BOM written over the cut list, six columns narrower.
        cuts.set("I2", "Note")
        cuts.set("I3", "=J3 * 2")
        cuts.set("J3", "3")
        cuts.setColumnWidth("I", 222)
        self.make(self.many, cuts, bom)
        self.assertEqual(contents(cuts), fresh | {"O2": "'Note", "O3": "=P3 * 2", "P3": "3"})
        self.assertEqual(cuts.getColumnWidth("O"), 222)

    def test_rows_and_columns_inserted_in_the_list(self):
        fresh = contents(self.make(self.one)[0])
        for change in ("rows", "columns", "both"):
            with self.subTest(change):
                bom, cuts = self.make(self.many)
                if change != "columns":
                    bom.insertRows("6", 2)
                    bom.set("P7", "by hand")
                if change != "rows":
                    bom.insertColumns("C", 1)
                    bom.set("C20", "mine")
                self.doc.recompute()
                kept = {
                    "rows": {"P7": "'by hand"},
                    "columns": {"C20": "'mine"},
                    "both": {"Q7": "'by hand", "C20": "'mine"},
                }[change]
                self.make(self.one, bom, cuts)
                self.assertEqual(contents(bom), fresh | kept)
        self.assertEqual(self.warnings, [])

    def test_a_removed_row_in_the_list(self):
        fresh = contents(self.make(self.one)[0])
        bom, cuts = self.make(self.many)
        bom.removeRows("6", 2)
        self.make(self.one, bom, cuts)
        self.assertEqual(contents(bom), fresh)

    def test_a_copy_of_the_list_in_the_sheet_is_the_users(self):
        bom, cuts = self.make(self.one)
        fresh = contents(bom)
        copy = {re.sub(r"\d+", lambda row: str(int(row.group()) + 40), a): text for a, text in fresh.items()}
        for address, content in copy.items():
            bom.set(address, content)
        bom.set("M3", "25")
        self.make(self.one, bom, cuts)
        self.assertEqual(contents(bom), fresh | copy | {"O3": "25"})

    def test_a_sheet_of_the_user_goes_below_the_list(self):
        sheet = self.unrecorded({"A1": "My notes", "B2": "2", "B3": "=B2 * 2"})
        fresh = contents(self.make(self.one)[0])
        self.make(self.one, sheet, None)
        self.assertEqual(contents(sheet), fresh | {"A16": "'My notes", "B17": "2", "B18": "=B17 * 2"})

    def test_undo_and_redo_in_one_step(self):
        sheets = self.make(self.many)
        old = self.unrecorded(contents(sheets[0]))
        sheets[0].setBackground("E9", RED)
        sheets[0].set("M3", "25")
        for first in (sheets[0], old):
            before = [contents(sheet) for sheet in (first, sheets[1])]
            undo_count = self.doc.UndoCount
            self.doc.openTransaction("Make BOM")
            self.make(self.one, first, sheets[1])
            self.doc.commitTransaction()
            self.assertEqual(self.doc.UndoCount, undo_count + 1)
            after = [contents(sheet) for sheet in (first, sheets[1])]
            self.doc.undo()
            self.assertEqual([contents(sheet) for sheet in (first, sheets[1])], before)
            self.assertEqual(sheets[0].getBackground("E9"), RED)
            self.doc.redo()
            self.assertEqual([contents(sheet) for sheet in (first, sheets[1])], after)
            self.doc.undo()
            # The list undone is still known as the list.
            self.make(self.one, first, sheets[1])
            self.assertEqual([contents(sheet) for sheet in (first, sheets[1])], after)
            self.make(self.many, None, sheets[1])

    def test_saved_reopened_renamed_moved_and_copied_sheets(self):
        self.many[3].Label = 'Post <4> "ñ" & co'
        fresh = [contents(sheet) for sheet in self.make(self.one)]
        sheets = self.make(self.many)
        sheets[0].Label = "Shop list"
        self.doc.addObject("App::DocumentObjectGroup", "Lists").Group = list(sheets)
        copies = [self.doc.copyObject(sheet) for sheet in sheets]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "lists.FCStd")
            self.doc.saveCopy(path)
            reopened = App.openDocument(path)
            self.addCleanup(App.closeDocument, reopened.Name)
        for doc, pair in ((self.doc, copies), (reopened, sheets)):
            pair = [doc.getObject(sheet.Name) for sheet in pair]
            pair[0].set("Q3", "mine")
            make_bom_from_objects(
                [doc.getObject(self.one[0].Name)],
                cut_list=True,
                bom_spreadsheet=pair[0],
                cutlist_spreadsheet=pair[1],
                doc=doc,
            )
            self.assertEqual([contents(sheet) for sheet in pair], [fresh[0] | {"Q3": "'mine"}, fresh[1]])


class TestSheetsWithoutRecord(RewrittenListsFixture):
    def test_the_old_list_is_recognised_in_each_language(self):
        fresh = [contents(sheet) for sheet in self.make(self.one)]
        for language, locale in (("English", "en_US"), ("Spanish", "es_ES"), ("Russian", "ru_RU")):
            with self.subTest(language):
                use_language(self, language, locale)
                old = [self.unrecorded(contents(sheet)) for sheet in self.make(self.many)]
                use_language(self, "English", "en_US")
                old[0].set("Q3", "mine")
                old[0].set("A60", "Quantity")
                self.make(self.one, *old)
                self.assertEqual(
                    [contents(sheet) for sheet in old], [fresh[0] | {"Q3": "'mine", "A60": "'Quantity"}, fresh[1]]
                )
        self.assertEqual(self.warnings, [])

    def test_what_an_older_release_left_of_a_longer_list_goes(self):
        one, many = ([contents(sheet) for sheet in self.make(objects)] for objects in (self.one, self.many))
        three = [contents(sheet) for sheet in self.make(self.many[:3])]
        for lists in ((many, three, one), (one, three), (three, many, one, three)):
            old = [self.unrecorded(*cells) for cells in zip(*lists)]
            self.make(self.one, *old)
            self.assertEqual([contents(sheet) for sheet in old], one)

    def test_the_layout_without_ends_is_recognised(self):
        fresh = [contents(sheet) for sheet in self.make(self.one)]
        legend = {"A7": "'*", "B7": "Angles 1 and 2 are rotated 90° along the edge", "A8": "'-", "B8": "Same direction"}
        titles = "Parent ID Family SizeName Length CutAngle1 CutAngle2 Drill/Cutout Quantity Material ApproxWeight"
        bom = {"A1": "Profiles", "A6": "Legend"} | legend
        bom |= zip((f"{column}2" for column in "ABCDEFGHIJKLM"), (*titles.split(), "Price/U", "Name"))
        for row in "34":
            values = ("Frame", "P1", "Pipe", "30x2", "300.0", "'0.0", "'0.0", "'", "1", "Metal", "0.4", "0.0", "Post")
            bom |= zip((f"{column}{row}" for column in "ABCDEFGHIJKLM"), values)
        cuts = dict(zip(("A1", "B1", "C1", "D1"), ("Material", "Stock", "CutPart ID", "Length")))
        cuts |= {
            "E1": "CutAngle1",
            "F1": "CutAngle2",
            "G1": "Quantity",
            "A2": "Metal_Pipe_30x2 / used = 1.0, left = 2.0",
        }
        cuts |= {"B2": "0", "C2": "P1", "D2": "300.0", "E2": "'0.0", "F2": "'0.0", "G2": "1"}
        cuts |= {"A4": "Stock statistics", "B4": "Length Used", "C4": "Stock Used", "D4": "Stock Count"}
        cuts |= {"A5": "Metal_Pipe_30x2", "B5": "301.0", "C5": "6000.0", "D5": "1", "A6": "Legend"} | legend
        old = [self.unrecorded(cells) for cells in (bom, cuts)]
        self.make(self.one, *old)
        self.assertEqual([contents(sheet) for sheet in old], fresh)

    def test_doubtful_cells_stay(self):
        fresh = contents(self.make(self.one)[0])
        old = self.unrecorded(contents(self.make(self.many)[0]))
        # A formula, a blank row filled by hand, a table beside with the titles of the list, notes below the legend.
        mine = {"L9": "=2 * 3", "C15": "'to weld", "Q4": "'Name", "R4": "'Quantity", "Q5": "'Screw", "R5": "8"}
        mine |= {"A40": "'P", "B40": "'Paint"}
        for address, content in mine.items():
            old.set(address, content)
        self.make(self.one, old)
        self.assertEqual(contents(old), fresh | mine)

    def test_a_table_of_the_user_with_the_same_words_is_not_a_list(self):
        mine = {
            "A1": "ID",
            "B1": "Name",
            "C1": "Length",
            "D1": "Quantity",
            "A2": "1",
            "B2": "Bolt",
            "C2": "20",
            "D2": "4",
        }
        sheet = self.unrecorded(mine)
        self.make(self.one, sheet)
        self.assertEqual([cell(sheet, f"{column}17") for column in "ABCD"], ["1", "Bolt", "20", "4"])


class TestRewrittenPieceTable(RewrittenListsFixture):
    ROWS = [(str(number), "80x40x2", "1", "1442,0", "45,0 <80", "0,0") for number in range(1, 13)]

    def table(self, *lists):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "PieceTable")
        for rows in lists:
            self.assertEqual(write_table(sheet, rows), f"F{len(rows) + 1}")
        self.doc.recompute()
        return sheet

    def test_twelve_rows_to_one_and_back_keep_what_the_user_added(self):
        one, many = (contents(self.table(rows)) for rows in (self.ROWS[:1], self.ROWS))
        sheet = self.table(self.ROWS)
        sheet.set("H2", "3")
        sheet.setAlias("H2", "coats")
        sheet.set("A20", "=coats * 2")
        sheet.setBackground("C9", RED)
        sheet.setStyle("H5", "bold")
        mine = {"H2": "3", "A20": "=coats * 2"}
        for rows, expected in ((self.ROWS[:1], one), (self.ROWS, many)):
            write_table(sheet, rows)
            self.assertEqual(contents(sheet), expected | mine)
            self.assertEqual((sheet.getBackground("C9"), sheet.getAlias("H2")), (RED, "coats"))
            self.assertEqual(sheet.getStyle("H5"), {"bold"})

    def test_a_table_without_record_is_recognised(self):
        one, many = (contents(self.table(rows)) for rows in (self.ROWS[:1], self.ROWS))
        sheet = self.unrecorded(many, {"H2": "3", "A20": "note"})
        write_table(sheet, self.ROWS[:1])
        self.assertEqual(contents(sheet), one | {"H2": "3", "A20": "'note"})

    def test_a_column_more_or_less_at_the_end_needs_no_code_of_its_own(self):
        """write_list takes any cells: a list with one more column, then without it."""
        from freecad.maxproframe.create_bom import write_list

        sheet = self.doc.addObject("Spreadsheet::Sheet", "Wider")
        narrow = {"A1": "ID", "B1": "Length", "A2": "1", "B2": "300"}
        write_list(sheet, narrow)
        before = contents(sheet)
        sheet.set("C1", "mine")
        write_list(sheet, narrow | {"C1": "Bends", "C2": "'R100.0 90.0°"})
        self.assertEqual([cell(sheet, address) for address in ("C1", "C2", "D1")], ["Bends", "R100.0 90.0°", "mine"])
        write_list(sheet, narrow)
        self.assertEqual(contents(sheet), before | {"D1": "'mine"})


if __name__ == "__main__":
    unittest.main()
