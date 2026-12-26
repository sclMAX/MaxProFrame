"""BOM, Cut List and Piece Table made again in their sheet: replaced there when nothing is lost, else on a new sheet."""

import os
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import FreeCADGui as Gui
from miter_helpers import use_language
from test_cut_list import CutListFixture, cell

from freecad.maxproframe import agent_tools, create_bom_tool
from freecad.maxproframe.create_bom import make_bom_from_objects, write_list
from freecad.maxproframe.piece_table import write_table

RED = (1.0, 0.0, 0.0, 1.0)
BLACK, WHITE = (0.0, 0.0, 0.0, 1.0), (1.0, 1.0, 1.0, 1.0)
NO_RECORD = "it has cells and no record of a list made by MaxProFrame"


def contents(sheet):
    """{address: content} of the cells of ``sheet`` with something in them."""
    return {address: sheet.getContents(address) for address in sheet.getNonEmptyCells()}


def state(sheet):
    """The contents, formats, aliases and merged cells of ``sheet``, and the list it remembers."""
    return sheet.cells.Content, dict(sheet.WrittenList)


def changed(address):
    return f"cell {address} of its list was changed"


def in_the_way(address):
    return f"you wrote in cell {address}, which the new list needs"


def joined(address):
    return f"cell {address} is merged or bound to other cells"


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

    def unrecorded(self, cells):
        """A sheet with ``cells``, as the user or a release without the record wrote them."""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Old")
        for address, content in cells.items():
            sheet.set(address, content)
        self.doc.recompute()
        return sheet

    def assert_warned(self, *kept):
        """One warning for each (kept sheet, reason, new sheet), and no other."""
        self.assertEqual(
            self.warnings,
            [f"{old.Label} was kept as it is: {why}. The new list is in {new.Label}.\n" for old, why, new in kept],
        )

    def assert_bom_goes_to_a_new_sheet(self, bom, objects, reason):
        """The BOM of ``objects`` made on ``bom`` leaves it as it is, with all it has, and is whole on a new sheet."""
        fresh = self.make(objects)[0].cells.Content
        self.doc.recompute()
        # Contents, formats, aliases, merged cells, widths, the record and the label.
        before = bom.Content
        new, _ = self.make(objects, bom)
        self.assertNotEqual(new.Name, bom.Name)
        self.assertEqual(new.TypeId, "Spreadsheet::Sheet")
        self.assertEqual(bom.Content, before)
        self.assertEqual(new.cells.Content, fresh)
        self.assert_warned((bom, reason, new))
        # The new sheet has its record: the next list goes there.
        self.assertEqual(self.make(self.many, new)[0], new)
        self.assertEqual(len(self.warnings), 1)
        return new


class TestReplacedInPlace(RewrittenListsFixture):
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
        parts = next(row for row in range(1, 200) if cell(bom, f"A{row}") == "Parts")
        self.assertEqual(cell(bom, f"B{parts + 2}"), "L1")
        self.assertEqual(self.make(self.one, bom, cuts), (bom, cuts))
        self.assertEqual(contents(bom), contents(self.make(self.one)[0]))

    def test_the_same_list_twice_gives_the_same_sheet(self):
        sheets = self.make(self.many)
        before = [sheet.Content for sheet in sheets]
        self.assertEqual(self.make(self.many, *sheets), sheets)
        self.assertEqual([sheet.Content for sheet in sheets], before)
        self.assertEqual(self.warnings, [])

    def test_another_language_in_between(self):
        fresh = [contents(sheet) for sheet in self.make(self.one)]
        sheets = self.make(self.one)
        use_language(self, "Spanish", "es_ES")
        self.assertEqual(self.make(self.many, *sheets), sheets)
        self.assertEqual(cell(sheets[0], "A1"), "Perfiles")
        use_language(self, "English", "en_US")
        self.assertEqual(self.make(self.one, *sheets), sheets)
        self.assertEqual([contents(sheet) for sheet in sheets], fresh)

    def test_an_empty_sheet_with_formats_and_aliases_is_used(self):
        fresh = contents(self.make(self.one)[0])
        sheet = self.unrecorded({})
        sheet.setAlias("E3", "first_length")
        sheet.setBackground("E3", RED)
        self.assertEqual(self.make(self.one, sheet)[0], sheet)
        self.assertEqual(contents(sheet), fresh)
        self.assertEqual((sheet.getAlias("E3"), sheet.getBackground("E3")), ("first_length", RED))
        self.assertEqual(self.warnings, [])

    def test_what_the_user_added_beside_and_below_stays(self):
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
            sheet.mergeCells("B60:D61")
        # Another sheet uses the alias.
        other = self.unrecorded({"A1": f"={sheets[0].Name}.margin * 4"})
        self.assertEqual(self.make(self.one, *sheets), sheets)
        for sheet, cells in zip(sheets, fresh):
            self.assertEqual(
                contents(sheet), cells | {"Q2": "'Notes", "Q3": "2.5", "A60": "=margin * 2", "B60": "'Checked by Ana"}
            )
            self.assertEqual((sheet.getAlias("Q3"), sheet.getBackground("Q3")), ("margin", RED))
            self.assertEqual((sheet.getStyle("A60"), sheet.get("A60")), ({"bold"}, 5.0))
            self.assertIn('rowSpan="2" colSpan="3"', sheet.cells.Content)
        self.assertEqual((other.getContents("A1"), other.get("A1")), (f"={sheets[0].Name}.margin * 4", 10.0))
        self.assertEqual(self.warnings, [])

    def test_a_note_in_a_blank_row_of_the_list_stays(self):
        bom, cuts = self.make(self.many)
        fresh = contents(bom)
        bom.set("A15", "left side")
        bom.setStyle("A15", "italic")
        self.assertEqual(self.make(self.many, bom, cuts), (bom, cuts))
        self.assertEqual(contents(bom), fresh | {"A15": "'left side"})
        self.assertEqual(bom.getStyle("A15"), {"italic"})

    def test_format_and_alias_given_to_cells_of_the_list_stay(self):
        bom, cuts = self.make(self.many)
        # E3 is in both lists, E12 only in the long one, A4 empty in both.
        aliases = {"E3": "first_length", "E12": "last_length", "A4": "no_parent"}
        for address, alias in aliases.items():
            bom.setAlias(address, alias)
            bom.setBackground(address, RED)
            bom.setStyle(address, "bold")
            bom.setAlignment(address, "right")
        bom.setColumnWidth("E", 222)
        other = self.unrecorded({"A1": f"={bom.Name}.last_length * 2"})
        length = bom.get("E12")
        self.assertEqual(self.make(self.one, bom, cuts), (bom, cuts))
        self.assertNotIn("E12", bom.getNonEmptyCells())
        for address, alias in aliases.items():
            self.assertEqual(
                (bom.getAlias(address), bom.getBackground(address), bom.getStyle(address), bom.getAlignment(address)),
                (alias, RED, {"bold"}, {"right"}),
            )
        self.assertEqual(bom.getColumnWidth("E"), 222)
        self.make(self.many, bom, cuts)
        self.assertEqual(bom.get("last_length"), length)
        self.assertEqual((other.getContents("A1"), other.get("A1")), (f"={bom.Name}.last_length * 2", length * 2))

    def test_a_copy_of_the_list_further_down_stays(self):
        bom, cuts = self.make(self.one)
        fresh = contents(bom)
        copy = {f"{a[0]}{int(a[1:]) + 40}": text for a, text in fresh.items()}
        for address, content in copy.items():
            bom.set(address, content)
        self.assertEqual(self.make(self.one, bom, cuts), (bom, cuts))
        self.assertEqual(contents(bom), fresh | copy)

    def test_undo_and_redo_in_one_step(self):
        def state(sheet):
            # What the user sees of each cell. The undo of FreeCAD 27.1 (weekly) gives every cell explicit default
            # colors, black on white, which the saved form shows.
            cells = {}
            for address in sheet.getUsedCells():
                colors = sheet.getForeground(address), sheet.getBackground(address)
                seen = (
                    sheet.getContents(address),
                    sheet.getAlias(address),
                    sheet.getStyle(address),
                    *(None if color == plain else color for color, plain in zip(colors, (BLACK, WHITE))),
                )
                if any(seen):
                    cells[address] = seen
            return cells, dict(sheet.WrittenList)

        sheets = self.make(self.many)
        sheets[0].setBackground("E9", RED)
        sheets[0].setAlias("E9", "seventh")
        sheets[0].set("Q3", "=seventh * 2")
        self.doc.recompute()
        before, double = [state(sheet) for sheet in sheets], sheets[0].get("Q3")
        undo_count = self.doc.UndoCount
        self.doc.openTransaction("Make BOM")
        self.assertEqual(self.make(self.one, *sheets), sheets)
        self.doc.commitTransaction()
        self.assertEqual(self.doc.UndoCount, undo_count + 1)
        after = [state(sheet) for sheet in sheets]
        for _ in range(2):
            self.doc.undo()
            self.doc.recompute()
            self.assertEqual([state(sheet) for sheet in sheets], before)
            self.assertEqual((sheets[0].get("seventh"), sheets[0].get("Q3")), (double / 2, double))
            self.doc.redo()
            self.assertEqual([state(sheet) for sheet in sheets], after)
        self.doc.undo()
        # The list undone is still known as the list.
        self.assertEqual(self.make(self.one, *sheets), sheets)
        self.assertEqual([state(sheet) for sheet in sheets], after)

    def test_a_sheet_the_user_emptied_is_used_again(self):
        for sheet in (sheets := self.make(self.many)):
            for address in sheet.getNonEmptyCells():
                sheet.clear(address)
        self.doc.recompute()
        self.assertEqual(self.make(self.one, *sheets), sheets)
        self.assertEqual([contents(sheet) for sheet in sheets], [contents(sheet) for sheet in self.make(self.one)])

    def test_saved_reopened_renamed_and_copied_sheets(self):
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
            pair = tuple(doc.getObject(sheet.Name) for sheet in pair)
            pair[0].set("Q3", "mine")
            written = make_bom_from_objects(
                [doc.getObject(self.one[0].Name)],
                cut_list=True,
                bom_spreadsheet=pair[0],
                cutlist_spreadsheet=pair[1],
                doc=doc,
            )
            self.assertEqual(written, pair)
            self.assertEqual([contents(sheet) for sheet in pair], [fresh[0] | {"Q3": "'mine"}, fresh[1]])
        self.assertEqual(self.warnings, [])


class TestKeptWithANewSheet(RewrittenListsFixture):
    def decorated(self, objects):
        """The BOM of ``objects`` with a format, an alias, a width, merged notes and a column of the user."""
        bom, _ = self.make(objects)
        bom.setBackground("E3", RED)
        bom.setAlias("E3", "first_length")
        bom.setColumnWidth("E", 222)
        bom.set("Q3", "=first_length * 2")
        bom.set("Q70", "Checked by Ana")
        bom.mergeCells("Q70:S71")
        self.doc.recompute()
        return bom

    def test_a_cell_of_the_list_was_edited(self):
        # M3 is in the new list too, M9 is not; B3 is what the new list would write.
        for address, content in (("M3", "25"), ("M9", "25"), ("B3", "7"), ("N5", "'")):
            with self.subTest(address):
                self.warnings.clear()
                self.one[0].PID = "1"
                bom = self.decorated(self.many)
                bom.set(address, content)
                self.one[0].PID = "7"
                self.assert_bom_goes_to_a_new_sheet(bom, self.one, changed(address))

    def test_two_cells_of_the_list_were_sorted(self):
        bom = self.decorated(self.many)
        bom.set("B3", "2")
        bom.set("B4", "1")
        self.assert_bom_goes_to_a_new_sheet(bom, self.many, changed("B3"))

    def test_rows_or_columns_were_inserted_or_removed(self):
        def insert_and_remove(bom):
            bom.insertRows("6", 1)
            bom.set("C6", "by hand")
            bom.removeRows("9", 1)

        for name, change, address in (
            ("rows inserted", lambda bom: bom.insertRows("6", 2), "B6"),
            ("rows removed", lambda bom: bom.removeRows("6", 2), "B6"),
            ("one inserted, one removed", insert_and_remove, "B6"),
            ("column inserted", lambda bom: bom.insertColumns("C", 1), "C2"),
            ("column removed", lambda bom: bom.removeColumns("C", 1), "C2"),
        ):
            for objects in (self.one, self.many):
                with self.subTest(name, pieces=len(objects)):
                    self.warnings.clear()
                    bom = self.decorated(self.many)
                    change(bom)
                    self.assert_bom_goes_to_a_new_sheet(bom, objects, changed(address))

    def test_rows_inserted_in_a_list_with_a_copy_below(self):
        bom = self.decorated(self.many)
        for address, content in contents(bom).items():
            if address[0] != "Q":
                bom.set(f"{address[0]}{int(address[1:]) + 80}", content)
        bom.insertRows("6", 2)
        self.assert_bom_goes_to_a_new_sheet(bom, self.one, changed("B6"))

    def test_notes_where_the_new_list_grows(self):
        bom = self.decorated(self.one)
        bom.set("C18", "120")
        bom.setAlias("C18", "transport")
        bom.set("C19", "=transport * 2")
        other = self.unrecorded({"A1": f"={bom.Name}.transport * 3"})
        bom.set("D12", "note")
        self.assert_bom_goes_to_a_new_sheet(bom, self.many, in_the_way("D12"))
        self.assertEqual((other.getContents("A1"), other.get("A1")), (f"={bom.Name}.transport * 3", 360.0))

    def test_a_note_beside_a_list_that_gets_wider(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Wider")
        narrow = {"A1": "ID", "B1": "Length", "A2": "1", "B2": "300"}
        write_list(sheet, narrow, "Wider")
        sheet.set("C1", "mine")
        before = sheet.Content
        wide = narrow | {"C1": "Bends", "C2": "'R100.0 90.0°"}
        new = write_list(sheet, wide, "Wider")
        self.assertEqual(sheet.Content, before)
        self.assertEqual(
            [cell(new, address) for address in wide], ["ID", "Length", "1", "300", "Bends", "R100.0 90.0°"]
        )
        self.assert_warned((sheet, in_the_way("C1"), new))
        # Without the note the column comes and goes in the same sheet.
        self.assertEqual(write_list(new, narrow, "Wider"), new)
        self.assertEqual(set(contents(new)), set(narrow))

    def test_a_note_in_a_blank_cell_of_the_list(self):
        parent = self.doc.addObject("App::DocumentObjectGroup", "Frame")
        bom = self.decorated(self.many)
        bom.set("A5", "4")
        bom.setAlias("A5", "feet")
        box = self.doc.addObject("Part::Box", "Box")
        box.setExpression("Length", f"{bom.Name}.feet * 3")
        parent.Group = self.many
        self.assert_bom_goes_to_a_new_sheet(bom, [parent], in_the_way("A5"))
        self.assertEqual(box.Length.Value, 12.0)

    def test_merged_cells_below_between_or_beside(self):
        for name, cells, note, address in (
            ("below", "A17:D18", "A17", "A17"),
            ("between", "A4:N5", "A4", "A4"),
            ("empty", "C10:D11", None, "C10"),
        ):
            with self.subTest(name):
                self.warnings.clear()
                bom = self.decorated(self.one)
                if note:
                    bom.set(note, "Transport")
                bom.mergeCells(cells)
                reason = joined(address)
                self.assert_bom_goes_to_a_new_sheet(bom, self.many, reason)
        # Beside: the note starts out of the list and the new column reaches its second cell.
        self.warnings.clear()
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Wider")
        write_list(sheet, {"A1": "ID", "A2": "1"}, "Wider")
        sheet.set("C1", "note")
        sheet.mergeCells("C1:D3")
        before = sheet.Content
        new = write_list(sheet, {"A1": "ID", "A2": "1", "D2": "x"}, "Wider")
        self.assertEqual(sheet.Content, before)
        self.assertEqual(contents(new), {"A1": "'ID", "A2": "1", "D2": "'x"})
        self.assert_warned((sheet, joined("D2"), new))

    def test_cells_of_the_list_were_merged(self):
        bom = self.decorated(self.many)
        # Its text is still the one written, and the blank cells beside it have none.
        bom.mergeCells("A1:D1")
        self.assert_bom_goes_to_a_new_sheet(bom, self.one, joined("A1"))

    def test_cells_bound_to_another_sheet(self):
        source = self.unrecorded({"A1": "source"})
        bom = self.decorated(self.one)
        bom.setExpression(".cells.Bind.C10.D11", f"tuple({source.Name}.cells, <<H1>>, <<I2>>)")
        self.doc.recompute()
        self.assert_bom_goes_to_a_new_sheet(bom, self.many, joined("C10"))
        self.assertEqual(bom.ExpressionEngine[0][0], ".cells.Bind.C10.D11")

    def test_a_sheet_without_record(self):
        listed = contents(self.make(self.many)[0])
        for name, cells in (
            ("of an earlier version", listed),
            # A column of the user with a title of the list, and rows typed as those of the list.
            (
                "with own rows and columns",
                listed | {"O2": "Quantity", "O3": "4", "B15": "99", "E15": "300", "J15": "2"},
            ),
            ("of the user", {"A1": "My notes", "B2": "2", "B3": "=B2 * 2"}),
            ("with one cell out of the way", {"Z99": "mine"}),
        ):
            with self.subTest(name):
                self.warnings.clear()
                sheet = self.unrecorded(cells)
                sheet.setBackground("B2", RED)
                sheet.setAlias("B2", "two")
                self.assert_bom_goes_to_a_new_sheet(sheet, self.one, NO_RECORD)

    def test_a_record_an_earlier_version_left_behind(self):
        three = contents(self.make(self.many[:3])[0])
        bom = self.decorated(self.many)
        # An earlier version writes over the list and knows of no record.
        for address, content in three.items():
            bom.set(address, content)
        self.doc.recompute()
        self.assert_bom_goes_to_a_new_sheet(bom, self.one, changed("B9"))

    def test_the_bom_and_the_cut_list_decide_apart(self):
        fresh = [sheet.cells.Content for sheet in self.make(self.one)]
        for edited in (0, 1):
            with self.subTest(edited=edited):
                self.warnings.clear()
                old = self.make(self.many)
                old[edited].set("B1", "mine")
                old[edited].set("B2", "mine")
                self.doc.recompute()
                before = old[edited].Content
                new = self.make(self.one, *old)
                self.assertEqual(new[1 - edited], old[1 - edited])
                self.assertNotIn(new[edited], old)
                self.assertEqual(old[edited].Content, before)
                self.assertEqual([contents(s) for s in new], [contents(s) for s in self.make(self.one)])
                self.assertEqual(new[edited].cells.Content, fresh[edited])
                self.assertEqual(len(self.warnings), 1)
                self.assertTrue(self.warnings[0].startswith(f"{old[edited].Label} was kept as it is: "))
                self.assertTrue(self.warnings[0].endswith(f"The new list is in {new[edited].Label}.\n"))

    def test_the_panel_makes_the_new_sheet_in_one_undo_step(self):
        sheets = self.make(self.many)
        sheets[0].set("M3", "25")
        self.doc.recompute()
        before = sheets[0].Content
        names = {obj.Name for obj in self.doc.Objects}
        undo_count = self.doc.UndoCount
        Gui.Selection.clearSelection()
        self.addCleanup(Gui.Selection.clearSelection)
        for obj in (*sheets, *self.one):
            Gui.Selection.addSelection(obj)
        # The options stay out of the preferences.
        with mock.patch.object(create_bom_tool, "get_param_group"):
            panel = create_bom_tool.CreateBOMTaskPanel()
            panel.form.bom_name_te.setText("Shop")
            panel.form.cut_list_cb.setChecked(True)
            panel.form.group_profiles_cb.setChecked(False)
            panel.open()
            self.assertTrue(panel.accept())
        (new,) = (obj for obj in self.doc.Objects if obj.Name not in names)
        self.assertEqual(new.Label, "Shop")
        fresh = self.make(self.one)
        self.assertEqual([contents(new), contents(sheets[1])], [contents(sheet) for sheet in fresh])
        self.assertEqual(sheets[0].Content, before)
        self.assert_warned((sheets[0], changed("M3"), new))
        for sheet in fresh:
            self.doc.removeObject(sheet.Name)
        while self.doc.UndoCount > undo_count + 1:
            self.doc.undo()
        self.doc.undo()
        self.assertEqual({obj.Name for obj in self.doc.Objects}, names)
        self.assertEqual(sheets[0].Content, before)
        self.doc.redo()
        self.assertEqual(contents(self.doc.getObject("Shop"))["B3"], "1")

    def test_the_agent_tool_returns_the_sheet_written(self):
        bom, cuts = self.make(self.many)
        bom.set("M3", "25")
        result = agent_tools.make_bom(
            [self.one[0].Name],
            name="List",
            cut_list=True,
            bom_spreadsheet=bom.Name,
            cutlist_spreadsheet=cuts.Name,
            doc=self.doc,
        )
        self.assertNotEqual(result["bom"], bom)
        self.assertEqual(result["cut_list"], cuts)
        self.assertEqual(result["bom_rows"][2][1], "1")
        self.assertEqual(result["bom_rows"][5][0], "Legend")
        self.assert_warned((bom, changed("M3"), result["bom"]))

    def test_the_warning_is_translated(self):
        for language, locale, text in (
            (
                "Spanish",
                "es_ES",
                "{} se dejó como está: se cambió la celda M3 de su lista. La lista nueva está en {}.\n",
            ),
            ("Russian", "ru_RU", "{} оставлен без изменений: ячейка M3 его списка изменена. Новый список — в {}.\n"),
        ):
            with self.subTest(language):
                self.warnings.clear()
                use_language(self, language, locale)
                bom, cuts = self.make(self.one)
                bom.set("M3", "25")
                new, _ = self.make(self.one, bom, cuts)
                self.assertEqual(self.warnings, [text.format(bom.Label, new.Label)])


class TestRewrittenPieceTable(RewrittenListsFixture):
    def rows(self, count):
        return [(str(number), "80x40x2", "1", "1442,0", "45,0 <80", "0,0") for number in range(1, count + 1)]

    def table(self, rows):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "PieceTable")
        self.assertEqual(write_table(sheet, rows), (sheet, f"F{len(rows) + 1}"))
        self.doc.recompute()
        return sheet

    def test_twelve_rows_to_one_and_back_keep_what_the_user_added(self):
        one, many = (contents(self.table(self.rows(count))) for count in (1, 12))
        sheet = self.table(self.rows(12))
        sheet.set("H2", "3")
        sheet.setAlias("H2", "coats")
        sheet.set("A20", "=coats * 2")
        sheet.setBackground("C9", RED)
        sheet.setStyle("H5", "bold")
        mine = {"H2": "3", "A20": "=coats * 2"}
        for count, expected in ((1, one), (12, many)):
            self.assertEqual(write_table(sheet, self.rows(count)), (sheet, f"F{count + 1}"))
            self.assertEqual(contents(sheet), expected | mine)
            self.assertEqual((sheet.getBackground("C9"), sheet.getAlias("H2")), (RED, "coats"))
            self.assertEqual(sheet.getStyle("H5"), {"bold"})
        self.assertEqual(self.warnings, [])

    def test_an_edited_column_of_750_rows(self):
        sheet = self.table(self.rows(750))
        for row in range(2, 752):
            sheet.set(f"B{row}", f"Tube {row}")
        self.doc.recompute()
        before = sheet.Content
        new, end = write_table(sheet, self.rows(700))
        self.assertEqual(end, "F701")
        self.assertEqual(sheet.Content, before)
        self.assertEqual(contents(new), contents(self.table(self.rows(700))))
        self.assert_warned((sheet, changed("B2"), new))


class TestWhatTheUserTypesInBlankCells(RewrittenListsFixture):
    """A blank cell of the new list is one it needs: a text of the user there would read as data of a piece."""

    def assert_kept(self, old, before, new, fresh):
        self.assertNotEqual(new, old)
        self.assertEqual(old.Content, before)
        self.assertEqual(contents(new), contents(fresh))
        self.assertEqual(len(self.warnings), 1)

    def test_ids_typed_beside_pieces_without_id(self):  # S3
        pieces = self.many[:3]
        for obj in pieces:
            obj.PID = ""
        for index, column, first in ((0, "B", 3), (1, "C", 2)):
            with self.subTest(sheet=index):
                self.warnings.clear()
                fresh = self.make(pieces[1:])
                sheets = self.make(pieces)
                for number in range(3):
                    sheets[index].set(f"{column}{first + number}", f"P{number + 1}")
                self.doc.recompute()
                before = sheets[index].Content
                new = self.make(pieces[1:], *sheets)
                self.assert_kept(sheets[index], before, new[index], fresh[index])

    def test_a_note_beside_the_legend_where_the_new_list_has_a_blank_cell(self):  # S3
        fresh = self.make(self.many)[0]
        bom, cuts = self.make(self.one)
        # I9 is the Drill/Cutout of the seventh piece, which has none.
        bom.set("I9", "Yes")
        self.doc.recompute()
        before = bom.Content
        new, _ = self.make(self.many, bom, cuts)
        self.assert_kept(bom, before, new, fresh)

    def test_a_note_in_a_blank_angle_of_the_piece_table(self):  # S3
        def rows(*ids):
            return [(pid, "80x40x2", "1", "300,0", "", "") for pid in ids]

        fresh, sheet = (self.doc.addObject("Spreadsheet::Sheet", "PieceTable") for _ in range(2))
        write_table(fresh, rows("0", "1", "2"))
        write_table(sheet, rows("1", "2"))
        sheet.set("E2", "notch")
        before = sheet.Content
        new, end = write_table(sheet, rows("0", "1", "2"))
        self.assertEqual(end, "F4")
        self.assert_kept(sheet, before, new, fresh)


class TestMoreRewrittenLists(RewrittenListsFixture):
    def test_formulas_over_a_range_of_the_list_read_only_the_new_one(self):  # S1
        bom, cuts = self.make(self.many)
        formulas = {"Q3": "=sum(J3:J50)", "Q4": "=count(E3:E14)", "Q5": "=average(L3:L30)", "Q6": "=max(E3:E14)"}
        for address, formula in formulas.items():
            bom.set(address, formula)
        self.doc.recompute()
        self.assertEqual((bom.get("Q3"), bom.get("Q4")), (12, 12))
        self.assertEqual(self.make(self.one, bom, cuts), (bom, cuts))
        fresh = self.make(self.one)[0]
        for address, formula in formulas.items():
            fresh.set(address, formula)
        self.doc.recompute()
        self.assertEqual([bom.get(address) for address in formulas], [fresh.get(address) for address in formulas])
        self.assertEqual(bom.get("Q3"), 1)

    def test_texts_the_sheet_rewrites_do_not_look_changed(self):  # S3, the normal case
        odd = ("=1+1", "=A1", "'5", "''", " ", "a\nb", "a\r\nb", "1e5", "1E400", "05", "1/2", "12/3", "2024-01-02")
        odd += ("1 mm", "3.5 kg", "5'", '5"', "45°", "nan", str(1 / 3), "1.23456789012345678", "😀 ñ ш", "x" * 5000)
        cells = {f"B{row}": text for row, text in enumerate(odd, start=1)}
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Odd")
        write_list(sheet, cells, "Odd")
        self.doc.recompute()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "odd.FCStd")
            self.doc.saveCopy(path)
            reopened = App.openDocument(path)
            self.addCleanup(App.closeDocument, reopened.Name)
        for found in (sheet, reopened.getObject("Odd"), self.doc.copyObject(sheet)):
            self.assertEqual(write_list(found, {"B1": "x"}, "Odd"), found)
            self.assertEqual(contents(found), {"B1": "'x"})
        self.assertEqual(self.warnings, [])


if __name__ == "__main__":
    unittest.main()
