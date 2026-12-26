"""Lists and IDs of bent pieces: cases found by the verification of T4 (curved profiles S3, S4)."""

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
from freecad.maxproframe.piece_table import table_rows
from freecad.maxproframe.populate_ids import populate_ids
from freecad.maxproframe.profile_pattern import make_profile_pattern

T_SLOT = {"family": "T-Slot", "size": "20x20"}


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


class TestBaseGone(BentListCase):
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
