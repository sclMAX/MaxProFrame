"""Lists and IDs of bent pieces: cases found by the final verification of T4 (curved profiles S3, S4)."""

import math
import random
import unittest
from unittest import mock

import FreeCAD as App
import Part
from miter_helpers import use_language
from test_bent_cut_list import SPACE, WARNING, BentListCase
from test_cut_list import cell
from test_folded_bar import FoldedBarFixture
from test_profile_chain import TUBE

from freecad.maxproframe import profile_factory
from freecad.maxproframe._utils import get_profiles_and_links_from_document
from freecad.maxproframe.create_bom import make_bom_from_objects
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.extruded_cutout import ExtrudedCutout
from freecad.maxproframe.piece_table import table_rows
from freecad.maxproframe.populate_ids import populate_ids
from freecad.maxproframe.profile_pattern import make_profile_pattern

Z = App.Vector(0, 0, 1)
VIEW_SOURCES = "freecad.maxproframe.piece_table.view_sources"


def named(warning):
    """The labels of the pieces ``warning`` (a mock of PrintWarning) told in error, one per message."""
    end = WARNING.split("{}")[1].split("(")[0]
    return [call.args[0].split(end)[0] for call in warning.call_args_list if end in call.args[0]]


class TestSmallHoles(BentListCase):
    def drilled(self, along, wall, length, diameter, turn=0):
        """An arc of 60 degrees and ``length`` mm with a round hole through its top (1) or bottom (-1) wall."""
        radius, place = length / math.radians(60), App.Placement(App.Vector(), App.Rotation(Z, turn))
        body = self.bent([(radius, 60, 0)], place=place)
        angle, box = along / radius, body.Shape.BoundBox
        spot = place.multVec(App.Vector(radius * math.sin(angle), radius - radius * math.cos(angle), 0))
        sketch = self.doc.addObject("Sketcher::SketchObject", "CutSketch")
        sketch.Placement.Base = App.Vector(spot.x, spot.y, box.ZMax if wall > 0 else box.ZMin)
        sketch.addGeometry(Part.Circle(App.Vector(), Z, diameter / 2), False)
        cutout = self.doc.addObject("Part::FeaturePython", "Cutout")
        ExtrudedCutout(cutout, sketch, (body, (f"Face{self.top(body, wall)}",)))
        cutout.CutType, cutout.ExtrusionLength = "Distance", 10.0
        return self.cut(cutout, body)

    def test_the_two_hands_of_a_long_bar_with_a_small_hole(self):
        """The hole for an M5 thread near one end of a 40x40x3 bar of 5 m takes off 2e-5 of its volume."""
        for length, diameter in ((3000, 4.2), (5000, 4.2), (6000, 6.0)):
            with self.subTest(length=length, diameter=diameter):
                pieces = [self.drilled(100, *how) for how in ((1, length, diameter), (-1, length, diameter))]
                pieces.append(self.drilled(100, 1, length, diameter, turn=90))
                self.assertEqual(self.number(*pieces), ["1", "2", "1"])

    def test_a_small_hole_at_another_place_of_a_long_bar(self):
        pieces = [self.drilled(along, 1, 5000, 4.2) for along in (2560, 2580)]
        self.assertEqual(self.number(*pieces), ["1", "2"])

    def test_a_hole_on_a_corner_is_the_same_wherever_the_piece_is(self):
        """The cut may leave the same solid with one face in two: the number of faces does not tell pieces apart."""
        pieces = []
        for index, turn in enumerate((0, 37, 90, 143, 180, 270, 301.7)):
            place = App.Placement(App.Vector(130 * index, -70 * index, 0), App.Rotation(Z, turn))
            body = self.bent([(400, 60, 0)], place=place)
            face = self.top(body)
            corner = body.Shape.Faces[face - 1].Vertexes[0].Point
            vertex = next(i for i, v in enumerate(body.Shape.Vertexes, 1) if v.Point.isEqual(corner, 1e-6))
            hole = make_drill_hole((body, (f"Face{face}",)), f"Vertex{vertex}", doc=self.doc)
            hole.Diameter = 8.0
            pieces.append(self.cut(hole, body))
        # The hole is at one corner of the four or another: the volume of the piece tells which.
        by_place = {}
        for piece, pid in zip(pieces, self.number(*pieces)):
            by_place.setdefault(round(piece.Shape.Volume, 3), set()).add(pid)
        self.assertEqual([len(ids) for ids in by_place.values()], [1] * len(by_place), by_place)


class TestLinkGone(BentListCase):
    def test_a_link_without_what_it_links_does_not_stop_the_lists(self):
        for what in ("bent", "straight", "box"):
            with self.subTest(what):
                makers = {"bent": lambda: self.bent(SPACE), "straight": lambda: self.straight(500)}
                target = makers.get(what, lambda: self.doc.addObject("Part::Box", "Bolt"))()
                sound = self.straight(300)
                link = self.doc.addObject("App::Link", "Copy")
                link.LinkedObject = target
                link.addExtension("Part::AttachExtensionPython")
                link.addProperty("App::PropertyString", "PID", "MaxProFrame", "Profile ID")
                self.doc.removeObject(target.Name)
                everything, links = get_profiles_and_links_from_document(doc=self.doc)
                populate_ids(
                    [sound], [link], everything, links, "all_numbers", False, True, False, False, "fill_selection"
                )
                self.assertTrue(sound.PID and link.PID)
                for include in (False, True):
                    bom, cuts = self.lists(sound, link, include_links=include)
                    self.assertEqual(self.rows(bom, 3, "EJ"), [["300.0", "1"]])
                    self.assertEqual(self.rows(cuts, 2, "DH"), [["300.0", "1"]])
                    self.assertEqual(link.Label in self.column(bom, "F").values(), include)


class TestNeverRecomputed(BentListCase):
    def test_pieces_made_and_not_recomputed_are_named_and_equal_to_no_other(self):
        """As a script leaves them: make_profile does not recompute."""
        paths = [self.route([(500, 90, 0)]), self.route(SPACE)]
        pieces = [piece for path in paths for piece in profile_factory.make_profile([(path, [])], **TUBE)]
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(len(set(self.number(*pieces))), 2)
        self.assertEqual(sorted(named(warning)), sorted(piece.Label for piece in pieces))


class TestPatternInError(BentListCase):
    def test_a_piece_with_copies_is_named_once_and_all_of_them_are_listed(self):
        lost, rail = self.bent(SPACE), self.doc.addObject("Part::Feature", "Rail")
        rail.Shape = Part.makeLine(App.Vector(), App.Vector(0, 0, 900))
        pattern = make_profile_pattern(lost, (rail, "Edge1"), count=3, pitch=100.0)
        self.doc.recompute()
        self.doc.removeObject(lost.Target[0].Name)
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            bom, _ = make_bom_from_objects([lost, *pattern.Copies], doc=self.doc)
        self.assertEqual(self.rows(bom, 3, "J"), [["1"]] * 4)
        self.assertEqual(named(warning), [lost.Label])


class TestFoldedBarInError(FoldedBarFixture):
    def test_a_folded_bar_in_error_is_named_once_by_every_list(self):
        breaks = {
            "a tube in the middle": lambda tubes: tubes[1].Name,
            "the path of its tubes": lambda tubes: tubes[0].Target[0].Name,
        }
        for name, lost in breaks.items():
            with self.subTest(name):
                tubes, bar = self.make_bar()
                length = bar.DevelopedLength.Value
                self.doc.removeObject(lost(tubes))
                self.doc.recompute()
                everything, links = get_profiles_and_links_from_document(doc=self.doc)
                with mock.patch.object(App.Console, "PrintWarning") as warning:
                    populate_ids(
                        [bar], [], everything, links, "all_numbers", False, True, False, False, "fill_selection"
                    )
                self.assertEqual((bar.PID, named(warning)), ("1", [bar.Label]))
                with mock.patch.object(App.Console, "PrintWarning") as warning:
                    bom, _ = make_bom_from_objects([bar], group=True, cut_list=True, doc=self.doc)
                self.assertEqual(named(warning), [bar.Label])
                self.assertAlmostEqual(float(cell(bom, "E3")), length, delta=0.051)
                with (
                    mock.patch(VIEW_SOURCES, side_effect=lambda view: view),
                    mock.patch.object(App.Console, "PrintWarning") as warning,
                ):
                    table_rows([[bar]])
                self.assertEqual(named(warning), [bar.Label])


class TestRewrittenAtRandom(BentListCase):
    def test_bent_and_straight_lists_over_each_other(self):
        """In any language and with notes of the user: the sheet has the new list and the notes, or stays as it was."""
        rng = random.Random(4)
        bent = [self.bent(SPACE), self.bent([(500, 90, 0)]), self.bent([(500, 90, 0)])]
        bars = [self.straight(300 + 50 * index) for index in range(4)]
        self.number(*bent, *bars)

        def contents(sheet):
            return {address: sheet.getContents(address) for address in sheet.getNonEmptyCells()}

        sheets, notes = [None, None], [{}, {}]
        for step in range(24):
            use_language(self, *rng.choice((("English", "en_US"), ("Spanish", "es_ES"), ("Russian", "ru_RU"))))
            pieces = rng.sample(bars, rng.randrange(1, 5)) + rng.sample(bent, rng.choice((0, 0, 1, 3)))
            fresh = [contents(sheet) for sheet in self.lists(*pieces)]
            before = [sheet and contents(sheet) for sheet in sheets]
            written = self.lists(*pieces, bom_spreadsheet=sheets[0], cutlist_spreadsheet=sheets[1])
            for index, sheet in enumerate(written):
                if sheets[index] not in (None, sheet):
                    self.assertEqual(contents(sheets[index]), before[index])
                    notes[index] = {}
                sheets[index] = sheet
                with self.subTest(step=step, sheet=sheet.Label):
                    self.assertEqual(contents(sheet), {**fresh[index], **notes[index]})
                address = rng.choice(("OI"[index], "PJ"[index], "A")) + str(rng.choice((1, 2, 5, 30)))
                if rng.random() < 0.4 and not sheet.getContents(address):
                    sheet.set(address, "'mine: R100.0 90.0°")
                    notes[index][address] = "'mine: R100.0 90.0°"


if __name__ == "__main__":
    unittest.main()
