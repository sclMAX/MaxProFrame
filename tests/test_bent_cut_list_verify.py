"""Lists and IDs of bent pieces: cases found by the verification of T4 (curved profiles S3, S4)."""

import os
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
import test_bent_cut_list
from test_bent_cut_list import SPACE, WARNING, BentListCase
from test_cut_list import cell
from test_profile_chain import BEND, TUBE, line

from freecad.maxproframe import profile_factory
from freecad.maxproframe._utils import get_profiles_and_links_from_document
from freecad.maxproframe.create_bom import make_bom_from_objects
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_link import add_link
from freecad.maxproframe.piece_table import table_rows
from freecad.maxproframe.populate_ids import populate_ids
from freecad.maxproframe.profile_pattern import make_profile_pattern

T_SLOT = {"family": "T-Slot", "size": "20x20"}
YELLOW = (1.0, 1.0, 0.0, 1.0)


class TestWhichPiecesAreTheSame(BentListCase):
    def test_a_square_section_turned_to_either_side_is_two_pieces(self):
        """Turned 30 degrees to one side or the other it has the same extents and the same moments."""
        for section in (TUBE, T_SLOT):
            for ends, same in (((100, 250), False), ((100, 100), True)):
                with self.subTest(section["family"], ends=ends):
                    steps = [ends[0], (200, 90, 0), ends[1]]
                    self.assert_same(same, *(self.bent(steps, section, rotation=turn) for turn in (30, -30)))

    def test_arcs_of_another_cut_length_are_two_pieces(self):
        """On a large radius a few hundredths of a degree are millimeters: 3141.6 and 3143.9 mm to cut."""
        pieces = [self.bent([(3000, degrees, 0)]) for degrees in (60, 60.045)]
        self.assert_same(False, *pieces)
        bom, _ = self.lists(*pieces)
        self.assertEqual(self.rows(bom, 3, "EJ"), [["3141.6", "1"], ["3143.9", "1"]])

    def test_an_arc_drawn_in_two_edges_is_the_same_piece(self):
        halves = [100, (150, 45, 0), (150, 45, 0), 200]
        self.assert_same(True, self.bent([100, (150, 90, 0), 200]), self.bent(halves))

    def test_an_arc_drawn_in_several_edges_is_one_bend_in_the_lists(self):
        thirds = self.bent([100, (150, 30, 0), (150, 30, 0), (150, 30, 0), 200])
        # Another radius, or the same one the other way or in another plane, is another bend.
        others = [
            self.bent([100, (150, 45, 0), second, 200]) for second in ((160, 45, 0), (150, 45, 180), (150, 45, 90))
        ]
        self.assertEqual(self.number(thirds, *others), ["1", "2", "3", "4"])
        bom, cuts = self.lists(thirds, *others)
        for sheet, column in ((bom, "O"), (cuts, "I")):
            texts = [text for text in self.column(sheet, column).values() if text != "Bends"]
            self.assertEqual(sorted(text.count("R") for text in texts), [1, 2, 2, 2])
            self.assertIn("R150.0 90.0°", texts)
        with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
            rows, _, _ = table_rows([[thirds]])
        self.assertEqual(rows[0][-1], "R150.0 90.0°")

    def test_a_small_groove_tells_how_a_custom_section_sits(self):
        """40x40 with a groove of 1 x 0.5 mm in the middle of one side: the same extents, nearly the same moments."""
        outline = ((0, 0), (40, 0), (40, 40), (20.5, 40), (20.5, 39.5), (19.5, 39.5), (19.5, 40), (0, 40), (0, 0))
        section = self.sketch([line(*start, *end) for start, end in zip(outline, outline[1:])])
        pieces = []
        for turn in (0, 90, 0):
            piece = self.custom(self.sketch(BEND), section)
            piece.RotationAngle = turn
            self.doc.recompute()
            pieces.append(piece)
        self.assert_same(False, *pieces[:2])
        self.assert_same(True, *pieces[::2])


class TestTotals(BentListCase):
    def test_groups_parts_and_patterns_keep_the_number_of_pieces_and_their_length(self):
        group, box = self.doc.addObject("App::DocumentObjectGroup", "Frame"), self.doc.addObject("App::Part", "Box")
        group.addObject(box)
        pieces = [self.bent(SPACE), self.bent(SPACE), self.bent([(500, 90, 0)]), self.straight(500)]
        for piece, home in zip(pieces, (group, box, box, group)):
            home.addObject(piece)
        rail = self.doc.addObject("Part::Feature", "Rail")
        rail.Shape = Part.makeLine(App.Vector(), App.Vector(0, 0, 900))
        make_profile_pattern(pieces[0], (rail, "Edge1"), count=3, pitch=100.0)
        self.doc.recompute()
        self.number(*pieces)
        length = sum(piece.Length.Value for piece in pieces) + 3 * pieces[0].Length.Value
        for grouped in (False, True):
            with self.subTest(grouped=grouped):
                bom, cuts = make_bom_from_objects(
                    [group], group=grouped, cut_list=True, stock_length=2000.0, kerf=2.0, doc=self.doc
                )
                rows = [(int(n), float(size)) for size, n in self.rows(bom, 3, "EJ")]
                self.assertEqual(sum(n for n, _ in rows), 7)
                self.assertAlmostEqual(sum(n * size for n, size in rows), length, delta=0.05 * 7)
                count, row = 0, 2
                while cell(cuts, f"A{row}") != "Stock statistics":
                    if cell(cuts, f"A{row}"):
                        bars = len(cell(cuts, f"B{row}").split(", "))
                        self.assertNotIn("left = -", cell(cuts, f"A{row}"))
                    count += bars * int(cell(cuts, f"H{row}") or 0)
                    row += 1
                self.assertEqual(count, 7)


class TestRewrittenSheets(BentListCase):
    def rewrite(self, sheets, *pieces):
        self.lists(*pieces, bom_spreadsheet=sheets[0], cutlist_spreadsheet=sheets[1])

    def test_the_format_of_the_bends_column_is_kept(self):
        """As that of the other columns: the color, the style and the alias the user gave its cells."""
        pieces = self.bent([(500, 90, 0)]), self.bent(SPACE)
        sheets = self.lists(*pieces)
        for sheet, columns, title in zip(sheets, ("NO", "HI"), (2, 1)):
            for address in (f"{column}{row}" for column in columns for row in (title, title + 1)):
                sheet.setBackground(address, YELLOW)
                sheet.setStyle(address, "bold")
                sheet.setAlias(address, f"mine_{address}")
        self.rewrite(sheets, *pieces)
        for sheet, columns, title in zip(sheets, ("NO", "HI"), (2, 1)):
            for address in (f"{column}{row}" for column in columns for row in (title, title + 1)):
                with self.subTest(sheet.Label, address=address):
                    self.assertEqual(sheet.getBackground(address), YELLOW)
                    self.assertEqual(sheet.getStyle(address), {"bold"})
                    self.assertEqual(sheet.getAlias(address), f"mine_{address}")

    def test_a_copy_of_the_bends_the_user_made_is_kept(self):
        arc, chain, bar = self.bent([(500, 90, 0)]), self.bent(SPACE), self.straight(500)
        sheets = self.lists(arc, chain)
        mine = ("'Before", "'R510.0 90.0°", "'checked")
        for sheet, title in zip(sheets, (2, 1)):
            for row, text in enumerate(mine, title):
                sheet.set(f"Q{row}", text)
        for pieces in ((arc, chain), (bar, bar), (arc, chain)):
            self.rewrite(sheets, *pieces)
            for sheet, title in zip(sheets, (2, 1)):
                self.assertEqual(tuple(sheet.getContents(f"Q{title + k}") for k in range(3)), mine)

    def test_a_note_of_the_user_under_the_bends_is_kept(self):
        arcs = [self.bent([100 + 10 * k, (150, 90, 0), 200]) for k in range(6)]
        sheets = self.lists(*arcs[:2])
        for sheet, column in zip(sheets, "OI"):
            sheet.set(f"{column}6", "'Bent at ACME")
        self.rewrite(sheets, *arcs)
        for sheet in sheets:
            texts = [sheet.getContents(address) for address in sheet.getNonEmptyCells()]
            self.assertIn("'Bent at ACME", texts)

    def test_undo_brings_back_the_bends(self):
        sheets = self.lists(self.bent([(500, 90, 0)]), self.bent(SPACE))
        before = [{a: s.getContents(a) for a in s.getNonEmptyCells()} for s in sheets]
        bar = self.straight(500)
        self.doc.UndoMode = 1
        self.doc.openTransaction("BOM")
        self.rewrite(sheets, bar, bar)
        self.doc.commitTransaction()
        self.assertEqual(self.column(sheets[0], "O"), {})
        self.doc.undo()
        self.assertEqual([{a: s.getContents(a) for a in s.getNonEmptyCells()} for s in sheets], before)


class TestSectionGone(BentListCase):
    def test_a_section_link_that_lost_its_source_does_not_stop_the_lists(self):
        section = self.custom_section()
        link = self.doc.addObject("App::Link", "SectionLink")
        link.LinkedObject = section
        self.doc.recompute()
        lost, sound = self.custom(self.sketch(BEND), link), self.bent(SPACE)
        self.doc.removeObject(section.Name)
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.number(lost, sound), ["1", "2"])
            bom, cuts = self.lists(lost, sound)
        self.assertEqual(len(self.rows(bom, 3, "E")), 2)
        self.assertEqual(sum(row > 1 for row in self.column(cuts, "I")), 2)
        told = [call.args[0] for call in warning.call_args_list]
        self.assertTrue(all(text.startswith(WARNING.split("({})")[0].format(lost.Label)) for text in told) and told)

    def test_an_emptied_section_does_not_stop_the_lists(self):
        section = self.doc.addObject("Part::Feature", "Section")
        section.Shape = Part.Face(Part.makePolygon([App.Vector(*p) for p in ((0, 0), (40, 0), (40, 20), (0, 0))]))
        for shape in (Part.Shape(), Part.makeLine(App.Vector(), App.Vector(9, 0, 0)), Part.makeBox(1, 1, 1)):
            with self.subTest(shape=shape.ShapeType if not shape.isNull() else "null"):
                full = section.Shape
                lost, sound = self.custom(self.sketch(BEND), section), self.bent(SPACE)
                section.Shape = shape
                with mock.patch.object(App.Console, "PrintWarning") as warning:
                    self.assertEqual(self.number(lost, sound), ["1", "2"])
                    self.lists(lost, sound)
                self.assertEqual(warning.call_count, 2)
                section.Shape = full


class TestNeverValid(BentListCase):
    def refused(self, *steps):
        """A bent piece whose section reaches the axis of its bend: it never had a valid recompute."""
        (piece,) = profile_factory.make_profile([(self.route(list(steps)), [])], **TUBE)
        self.doc.recompute()
        self.assertFalse(piece.isValid())
        return piece

    def test_a_bent_piece_that_was_never_valid_is_named_and_equal_to_no_other(self):
        pieces = [self.refused((10, 90, 0)), self.refused((10, 45, 0)), self.refused(100, (10, 90, 0), 100)]
        start = WARNING.split("({})")[0]
        for grouped in (True, False):
            with self.subTest(grouped=grouped), mock.patch.object(App.Console, "PrintWarning") as warning:
                everything, links = get_profiles_and_links_from_document(doc=self.doc)
                populate_ids(
                    pieces, [], everything, links, "all_numbers", False, grouped, False, False, "fill_selection"
                )
                self.assertEqual([piece.PID for piece in pieces], ["1", "2", "3"])
                told = [call.args[0] for call in warning.call_args_list]
                self.assertEqual(len(told), 3)
                for text, piece in zip(told, pieces):
                    self.assertTrue(text.startswith(start.format(piece.Label)), text)
        bom, _ = self.lists(*pieces)
        self.assertEqual(self.rows(bom, 3, "EJ"), [["0.0", "1"]] * 3)


class InErrorCase(BentListCase):
    def assert_in_error(self, lost, sound, bends=None):
        """Every list names each piece of ``lost`` once and keeps it apart, the ``sound`` one too, never stopping."""
        pieces = [*lost, sound]
        apart = [str(k) for k in range(1, len(pieces) + 1)]
        everything, links = get_profiles_and_links_from_document(doc=self.doc)
        for grouped in (True, False):
            with mock.patch.object(App.Console, "PrintWarning") as warning:
                populate_ids(
                    pieces, [], everything, links, "all_numbers", False, grouped, False, False, "fill_selection"
                )
            self.assertEqual([piece.PID for piece in pieces], apart)
            self.assert_told(warning, lost)
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            bom, cuts = self.lists(*pieces)
        self.assert_told(warning, lost)
        self.assertEqual([row[0] for row in self.rows(bom, 3, "J")], ["1"] * len(pieces))
        self.assertEqual(sorted(text for text in self.column(cuts, "C").values() if text in apart), apart)
        with (
            mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view),
            mock.patch.object(App.Console, "PrintWarning") as warning,
        ):
            rows, _, _ = table_rows([pieces])
        self.assert_told(warning, lost)
        self.assertEqual([row[0] for row in rows], apart)
        if bends is not None:
            self.assertEqual([row[-1] for row in rows], bends)
            self.assertEqual(
                sorted(t for t in self.column(bom, "O").values() if t != "Bends"), sorted(filter(None, bends))
            )

    def assert_told(self, warning, lost):
        start = WARNING.split("({})")[0]
        told = [call.args[0] for call in warning.call_args_list]
        self.assertEqual(
            sorted(text[: len(start.format(piece.Label))] for text, piece in zip(told, lost)),
            sorted(start.format(piece.Label) for piece in lost),
        )
        self.assertEqual(len(told), len(lost))


class TestBrokenTarget(InErrorCase):
    BREAKS = {
        "no object": lambda piece, path: setattr(piece, "Target", None),
        "no edge name": lambda piece, path: setattr(piece, "Target", (path, [])),
        "an edge that is gone": lambda piece, path: setattr(piece, "Target", (path, ["Edge9"])),
        "an empty path": lambda piece, path: setattr(path, "Shape", Part.Shape()),
        # The pole of a sphere: OCC gives no curve for it.
        "an edge without curve": lambda piece, path: (
            setattr(path, "Shape", Part.makeSphere(10)),
            setattr(piece, "Target", (path, [edge_without_curve(path)])),
        ),
    }

    def test_a_broken_target_is_listed_in_error(self):
        for name, steps in (("straight", [500]), ("arc", [(500, 90, 0)]), ("chain", SPACE)):
            for how, break_target in self.BREAKS.items():
                for recompute in (False, True):
                    with self.subTest(name, how=how, recompute=recompute):
                        lost = [self.bent(steps), self.bent(steps)]
                        sound = self.bent(steps)
                        for piece in lost:
                            break_target(piece, piece.Target[0])
                        if recompute:
                            self.doc.recompute()
                        self.assert_in_error(lost, sound)

    def test_a_straight_bar_that_was_never_valid(self):
        path = self.route([500])
        (piece,) = profile_factory.make_profile([(path, [])], **TUBE)
        piece.Target = (path, ["Edge9"])
        self.doc.recompute()
        self.assert_in_error([piece], self.straight(500))

    def test_a_bar_without_a_path_is_sound(self):
        """Its length is written by hand: it has no Target at all."""
        bar = self.straight(500)
        bar.Target = None
        bar.removeProperty("Target")
        self.doc.recompute()
        self.assertTrue(bar.isValid())
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.number(bar, self.straight(500)), ["1", "1"])
        warning.assert_not_called()


def edge_without_curve(path):
    """The name of the edge of ``path`` without a curve."""
    for index, edge in enumerate(path.Shape.Edges, 1):
        try:
            edge.Curve
        except TypeError:
            return f"Edge{index}"
    raise AssertionError("every edge has a curve")


class TestOneArcInError(InErrorCase):
    HALVES = [100, (150, 45, 0), (150, 45, 0), 200]

    def test_a_split_arc_in_error_is_one_bend_while_its_path_is_there(self):
        lost, sound = self.bent(self.HALVES), self.bent(self.HALVES)
        lost.OffsetA = -5000  # More than its end has: refused, the path is as it was.
        self.doc.recompute()
        self.assertFalse(lost.isValid())
        self.assert_in_error([lost], sound, ["R150.0 90.0°"] * 2)

    def test_the_lists_of_bends_may_have_one_entry_per_bend(self):
        """As profile.py is to write them: the same piece as one with an entry per edge, named so without its path."""
        steps = [*self.HALVES, (200, 30, 90), (200, 30, 0), 120]
        merged, split = self.bent(steps), self.bent(steps)
        bends = [(150.0, 90.0), (200.0, 60.0)]
        order = bends if split.BendRadii[0] < 175 else bends[::-1]
        merged.BendRadii, merged.BendAngles = map(list, zip(*order))
        # As a document saved before has them.
        halves = [(radius, angle / 2) for radius, angle in order for _ in range(2)]
        split.BendRadii, split.BendAngles = map(list, zip(*halves))
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.number(merged, split), ["1", "1"])
        warning.assert_not_called()
        self.doc.removeObject(merged.Target[0].Name)
        text = " / ".join(f"R{radius} {angle}°" for radius, angle in order)
        self.assert_in_error([merged], split, [text] * 2)

    def test_a_split_arc_without_its_path_is_one_bend(self):
        lost, sound = self.bent(self.HALVES), self.bent(self.HALVES)
        self.doc.removeObject(lost.Target[0].Name)
        self.assert_in_error([lost], sound, ["R150.0 90.0°"] * 2)


class TestSmallCurves(BentListCase):
    def test_a_segment_that_rounds_to_no_length(self):
        """Two corners 2e-6 mm apart in the drawn section."""
        corners = ((0, 0), (40, 0), (40, 20), (40 - 2e-6, 20), (0, 20), (0, 0))
        section = self.doc.addObject("Part::Feature", "Section")
        section.Shape = Part.Face(Part.makePolygon([App.Vector(*corner) for corner in corners]))
        path = self.sketch(BEND)
        pieces = [self.custom(path, section) for _ in range(3)]
        pieces[1].RotationAngle, pieces[2].RotationAngle = 180, 90
        self.doc.recompute()
        self.assertEqual(self.number(*pieces), ["1", "1", "2"])


class TestLinksInError(InErrorCase):
    def test_the_piece_table_names_a_piece_once_whatever_its_links(self):
        lost, sound = self.bent([(500, 90, 0)]), self.straight(500)
        lost.PID, sound.PID = "1", "2"
        links = []
        for _ in range(3):
            link = self.doc.addObject("App::Link", "Copy")
            link.LinkedObject = lost
            link.addProperty("App::PropertyString", "PID", "MaxProFrame", "Profile ID").PID = "1"
            links.append(link)
        lost.Target = None
        for pieces in ([lost, *links, sound], [*links, sound]):
            with (
                mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view),
                mock.patch.object(App.Console, "PrintWarning") as warning,
            ):
                rows, _, _ = table_rows([pieces])
            self.assert_told(warning, [lost])
            self.assertEqual([(row[2], row[-1]) for row in rows], [(str(len(pieces) - 1), "R500.0 90.0°"), ("1", "")])

    def test_pieces_with_one_name_in_two_documents_keep_their_own_bends(self):
        """A Name is unique in its document only, and a Link may show a piece of another one."""
        here = self.doc
        with tempfile.TemporaryDirectory() as folder:
            other = App.newDocument("OtherBends")
            self.addCleanup(App.closeDocument, other.Name)
            self.doc = other
            there = self.bent([(300, 45, 0)])
            self.doc = here
            piece = self.bent([(500, 90, 0)])
            self.assertEqual(piece.Name, there.Name)
            for doc in (other, here):
                doc.saveAs(os.path.join(folder, f"{doc.Name}.FCStd"))
            link = here.addObject("App::Link", "Copy")
            link.LinkedObject = there
            link.addProperty("App::PropertyString", "PID", "MaxProFrame", "Profile ID").PID = "2"
            piece.PID = "1"
            with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
                rows, _, _ = table_rows([[piece, link]])
        self.assertEqual([row[-1] for row in rows], ["R500.0 90.0°", "R300.0 45.0°"])


class TestLostLinks(InErrorCase):
    GONE = "{}: what this link shows was deleted, or its file was not found.\n"

    def assert_named(self, warning, *links):
        self.assertEqual([call.args[0] for call in warning.call_args_list], [self.GONE.format(o.Label) for o in links])

    def assert_lost(self, links, sound):
        """Every list names each of ``links`` once and goes on, and none is the same as another."""
        everything, found = get_profiles_and_links_from_document(doc=self.doc)
        for grouped in (True, False):
            with mock.patch.object(App.Console, "PrintWarning") as warning:
                populate_ids(
                    [sound], links, everything, found, "number_for_profiles_letters_for_links", False, grouped, False,
                    False, "fill_selection",
                )  # fmt: skip
            self.assert_named(warning, *links)
            self.assertEqual([obj.PID for obj in (sound, *links)], ["1", "A", "B"])
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            bom, _ = self.lists(sound, *links, include_links=True)
        self.assert_named(warning, *links)
        parts = next(row for row, text in self.column(bom, "A").items() if text == "Parts")
        rows = [[cell(bom, f"{column}{parts + 2 + k}") for column in "BCDEF"] for k in range(3)]
        self.assertEqual(rows, [["A", "", "N/A", "1", links[0].Label], ["B", "", "N/A", "1", links[1].Label], [""] * 5])
        with (
            mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view),
            mock.patch.object(App.Console, "PrintWarning") as warning,
        ):
            rows, _, _ = table_rows([[sound, *links]])
        self.assert_named(warning, *links)
        self.assertEqual([row[:4] for row in rows[1:]], [(o.PID, o.Label, "1", "") for o in links])

    def test_links_whose_object_was_deleted(self):
        box, links = self.doc.addObject("Part::Box", "Bolt"), [add_link(self.doc, "Copy") for _ in range(2)]
        for link in links:
            link.LinkedObject = box
        self.doc.removeObject(box.Name)
        self.assert_lost(links, self.straight(500))

    def test_links_whose_file_is_missing(self):
        sound, names = self.straight(500).Name, []
        with tempfile.TemporaryDirectory() as folder:
            other = App.newDocument("Bolts")
            box = other.addObject("Part::Box", "Bolt")
            for doc in (other, self.doc):
                doc.saveAs(os.path.join(folder, f"{doc.Name}.FCStd"))
            for _ in range(2):
                link = add_link(self.doc, "Copy")
                link.LinkedObject = box
                names.append(link.Name)
            self.doc.save()
            here = self.doc.FileName
            App.closeDocument(self.doc.Name)
            App.closeDocument(other.Name)
            os.rename(os.path.join(folder, "Bolts.FCStd"), os.path.join(folder, "Moved.FCStd"))
            self.doc = App.openDocument(here)
            self.assert_lost([self.doc.getObject(name) for name in names], self.doc.getObject(sound))

    def test_a_link_made_without_maxproframe(self):
        """It has no attachment and no ID of its own, and reads those of what it links while it is there."""
        bolt, link = self.straight(300), self.doc.addObject("App::Link", "Copy")
        link.LinkedObject = bolt
        self.doc.removeObject(bolt.Name)
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            bom, _ = self.lists(self.straight(500), link, include_links=True)
        self.assert_named(warning, link)
        self.assertIn(link.Label, self.column(bom, "F").values())

    def test_the_copies_of_a_pattern_whose_piece_was_deleted(self):
        piece, sound, rail = self.bent(SPACE), self.straight(500), self.doc.addObject("Part::Feature", "Rail")
        rail.Shape = Part.makeLine(App.Vector(), App.Vector(0, 0, 900))
        copies = make_profile_pattern(piece, (rail, "Edge1"), count=2, pitch=100.0)
        self.doc.recompute()
        copies = copies.Copies
        self.doc.removeObject(piece.Name)
        everything, links = get_profiles_and_links_from_document(doc=self.doc)
        for made in (
            lambda: populate_ids(
                [sound, *copies], [], everything, links, "all_numbers", False, True, False, False, "fill_selection"
            ),
            lambda: self.lists(sound, *copies),
        ):
            with mock.patch.object(App.Console, "PrintWarning") as warning:
                made()
            self.assert_named(warning, *copies)
        self.assertEqual(sound.PID, "1")


class TestOneSheetForBothLists(InErrorCase):
    def test_it_is_refused_before_anything_is_written(self):
        arc, bar = self.bent([(500, 90, 0)]), self.straight(500)
        sheet, _ = self.lists(arc)
        before, objects = sheet.cells.Content, len(self.doc.Objects)
        for given in (sheet, sheet.Name):
            with self.assertRaisesRegex(ValueError, f"The sheet '{sheet.Name}' is given for both lists"):
                self.lists(bar, bom_spreadsheet=sheet, cutlist_spreadsheet=given)
        self.assertEqual((sheet.cells.Content, len(self.doc.Objects)), (before, objects))
        # Without a cut list there is only one list to write.
        bom, cuts = make_bom_from_objects([bar], bom_spreadsheet=sheet, cutlist_spreadsheet=sheet, doc=self.doc)
        self.assertEqual((bom, cuts), (sheet, None))


class TestNotRecomputed(InErrorCase):
    def test_straight_and_bent_pieces_as_a_script_leaves_them(self):
        for steps in ([500], [(500, 90, 0)], SPACE):
            with self.subTest(steps=steps):
                sound, path = self.bent(steps), self.route(steps)
                lost = [profile_factory.make_profile([(path, [])], **TUBE)[0] for _ in range(2)]
                self.assert_in_error(lost, sound)

    def test_an_edited_piece_not_recomputed_yet_is_sound(self):
        pieces = [self.straight(500), self.straight(500)]
        pieces[0].Label = "Post"
        pieces[0].touch()
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.number(*pieces), ["1", "1"])
        warning.assert_not_called()

    def test_a_straight_custom_profile_without_its_section(self):
        for linked in (False, True):
            with self.subTest(linked=linked):
                sections = [self.custom_section() for _ in range(2)]
                used = sections[0]
                if linked:
                    used = self.doc.addObject("App::Link", "SectionLink")
                    used.LinkedObject = sections[0]
                    self.doc.recompute()
                path = self.sketch([line(0, 0, 500, 0)])
                lost, sound = self.custom(path, used), self.custom(path, sections[1])
                self.doc.removeObject(sections[0].Name)
                self.assertTrue(lost.isValid())
                self.assert_in_error([lost], sound)


class TestBaseGone(InErrorCase):
    def mitered(self, body):
        """An End Miter of ``body``, a bar of 500 mm along X, against a bar across its end."""
        across = self.doc.addObject("Part::Feature", "Across")
        across.Shape = Part.makeLine(App.Vector(500, 0, 0), App.Vector(500, 400, 0))
        (post,) = profile_factory.make_profile([(across, [])], **TUBE)
        self.doc.recompute()
        trim = make_end_miter_profile(body, [post])
        self.doc.recompute()
        self.assertTrue(trim.isValid())
        return trim

    def test_a_trim_without_its_base_and_a_cutout_over_it(self):
        def trim():
            return self.mitered(self.straight(500))

        def cut_trim():
            return self.cutout(self.mitered(self.straight(500)), App.Vector(250, 0, 0))

        def base(piece):
            return piece if hasattr(piece, "TrimmedBody") else piece.baseObject[0]

        for name, make in (("trim", trim), ("cutout over a trim", cut_trim)):
            for recompute in (False, True):
                with self.subTest(name, recompute=recompute):
                    lost, sound = [make(), make()], make()
                    for piece in lost:
                        self.doc.removeObject(base(piece).TrimmedBody.Name)
                    if recompute:
                        self.doc.recompute()
                    self.assert_in_error(lost, sound)
        with self.subTest("the trim under the cutout"):
            lost, sound = [cut_trim(), cut_trim()], cut_trim()
            for piece in lost:
                self.doc.removeObject(piece.baseObject[0].Name)
            self.assert_in_error(lost, sound)

    def test_a_trim_without_its_boundary(self):
        """FreeCAD reports it as valid, with its last shape."""
        for recompute in (False, True):
            with self.subTest(recompute=recompute):
                lost, sound = [self.mitered(self.straight(500)) for _ in range(2)], self.mitered(self.straight(500))
                for piece in lost:
                    self.doc.removeObject(piece.TrimmingBoundary[0][0].Name)
                if recompute:
                    self.doc.recompute()
                    self.assertEqual(lost[0].getStatusString(), "Valid")
                self.assert_in_error(lost, sound)

    def test_a_trim_whose_boundary_is_in_error(self):
        """FreeCAD does not recompute it and reports it as valid: its length may be an old one."""

        def direct():
            trim = self.mitered(self.straight(500))
            return trim, trim.TrimmingBoundary[0][0]

        def through_another_trim():
            inner, post = direct()
            path = self.doc.addObject("Part::Feature", "Side")
            path.Shape = Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 400, 0))
            (side,) = profile_factory.make_profile([(path, [])], **TUBE)
            self.doc.recompute()
            trim = make_end_miter_profile(side, [inner])
            self.doc.recompute()
            return trim, post

        for make in (direct, through_another_trim):
            with self.subTest(make.__name__):
                made, (sound, _) = [make(), make()], make()
                for _, post in made:
                    post.Target = (post.Target[0], ["Edge9"])
                self.doc.recompute()
                for trim, post in made:
                    self.assertFalse(post.isValid())
                    self.assertTrue(trim.isValid())
                self.assert_in_error([trim for trim, _ in made], sound)

    def middle_cut(self, name):
        body = self.straight(500) if name == "straight" else self.bent([(500, 90, 0)])
        point = App.Vector(250, 0, 0) if name == "straight" else test_bent_cut_list.TestCutPieces.MIDDLE
        return self.cutout(body, point)

    def test_a_cutout_without_its_sketch(self):
        for name in ("straight", "bent"):
            for recompute in (False, True):
                with self.subTest(name, recompute=recompute):
                    lost, sound = [self.middle_cut(name) for _ in range(2)], self.middle_cut(name)
                    for piece in lost:
                        self.doc.removeObject(piece.Sketch.Name)
                    if recompute:
                        self.doc.recompute()
                        self.assertEqual(lost[0].getStatusString(), "Valid")
                    self.assert_in_error(lost, sound)

    def test_a_drill_hole_never_has_a_sketch(self):
        holes = [self.hole(self.straight(500)) for _ in range(2)]
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.number(*holes), ["1", "1"])
        warning.assert_not_called()

    def test_a_cutout_over_a_piece_with_an_empty_shape(self):
        for name, empty in (
            ("straight", Part.Shape()),
            ("bent", Part.Shape()),
            ("bent", Part.Compound([])),
        ):
            with self.subTest(name, null=empty.isNull()):
                lost, sound = [self.middle_cut(name) for _ in range(2)], self.middle_cut(name)
                for piece in lost:
                    piece.baseObject[0].Shape = empty
                self.assert_in_error(lost, sound)

    def test_a_cutout_whose_profile_was_deleted_is_listed_in_error(self):
        for name in ("straight", "bent"):
            for recompute in (False, True):
                with self.subTest(name, recompute=recompute):
                    body = self.straight(500) if name == "straight" else self.bent([(500, 90, 0)])
                    point = App.Vector(250, 0, 0) if name == "straight" else test_bent_cut_list.TestCutPieces.MIDDLE
                    lost, sound = self.cutout(body, point), self.straight(300)
                    length = f"{lost.Length.Value:.1f}"
                    self.doc.removeObject(body.Name)
                    if recompute:
                        self.doc.recompute()
                    self.assertEqual(self.number(lost, sound), ["1", "2"])
                    start = WARNING.split("({})")[0].format(lost.Label)
                    with mock.patch.object(App.Console, "PrintWarning") as warning:
                        bom, _ = self.lists(lost, sound)
                    warning.assert_called_once()
                    self.assertTrue(warning.call_args.args[0].startswith(start))
                    self.assertEqual(sorted(self.rows(bom, 3, "EJ")), sorted([[length, "1"], ["300.0", "1"]]))
                    with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
                        rows, _, _ = table_rows([[lost, sound]])
                    self.assertEqual([row[3] for row in rows], [length, "300.0"])


if __name__ == "__main__":
    unittest.main()
