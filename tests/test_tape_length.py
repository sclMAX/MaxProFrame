"""Tape length: a piece is as long as its longest side along its axis, as a workshop tapes it to cut it.

The longest straight edge of the finished piece parallel to its axis, not the tip-to-tip extent; a round
section has no such edge and keeps the tip-to-tip extent.
"""

import math
import unittest
from types import SimpleNamespace

import FreeCAD as App
import Part
from test_cut_ends import ALONG_X, SLANTED_TARGET
from test_cut_list import KERF, CutListFixture, cell
from test_end_miter_geometry import CENTER
from test_piece_table import PieceTableFixture

from freecad.maxproframe._utils import _is_round, longest_side
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.populate_ids import populate_ids

# Every fixture path runs 300 mm along X; the bevels tilt the ends about the height axis.
PATH = 300.0
SIDE = 40.0


def slant(angle, width=SIDE):
    """How much further one side of a ``width`` wide tube reaches than the other at an end cut ``angle`` off square."""
    return width * math.tan(math.radians(angle))


class TapeLengthFixture(CutListFixture):
    def square_tube(self, **bevels):
        """A 40x40 tube along X with sharp corners, beveled."""
        return self.tube(self.make_sketch(ALONG_X), width=SIDE, height=SIDE, **bevels)

    def parallelogram(self, **props):
        """A 40x40 tube cut 12/12 with both ends tilted the same way: both sides are 300 long."""
        return self.square_tube(BevelACutY=12.0, BevelBCutY=-12.0, **props)

    def tip_to_tip(self, obj):
        return obj.Shape.BoundBox.XLength


class TestTapeLength(TapeLengthFixture):
    def test_a_square_cut_piece_keeps_its_length(self):
        self.assertAlmostEqual(self.square_tube().Length.Value, PATH, places=6)

    def test_a_trapezoid_is_as_long_as_its_long_side_tip_to_tip(self):
        # Cuts converging: the long side runs tip to tip, half the 80 width past each end of the path.
        obj = self.tube_along_x(BevelACutY=45.0, BevelBCutY=45.0)
        self.assertAlmostEqual(obj.Length.Value, PATH + slant(45.0, 80.0), places=6)
        self.assertAlmostEqual(obj.Length.Value, self.tip_to_tip(obj), places=6)

    def test_a_parallelogram_is_as_long_as_its_sides_not_tip_to_tip(self):
        # Both sides are 300 long; tip to tip is one 40 * tan 12 = 8.5 slant longer.
        obj = self.parallelogram()
        self.assertAlmostEqual(obj.Length.Value, PATH, places=6)
        self.assertAlmostEqual(self.tip_to_tip(obj) - obj.Length.Value, slant(12.0), places=6)

    def test_a_45_end_and_a_12_end_tilted_apart_give_the_longer_side(self):
        # The 45 end lengthens one side by 20, the 12 end shortens that same side by 20 * tan 12.
        obj = self.square_tube(BevelACutY=45.0, BevelBCutY=-12.0)
        self.assertAlmostEqual(obj.Length.Value, PATH + slant(45.0, 20.0) - slant(12.0, 20.0), places=6)
        self.assertAlmostEqual(self.tip_to_tip(obj) - obj.Length.Value, slant(12.0), places=6)

    def test_a_tube_with_rounded_corners_is_as_long_as_its_flat_sides(self):
        obj = self.parallelogram(MakeFillet=True, RadiusLarge=4.0, RadiusSmall=2.0)
        self.assertGreater(len(obj.Shape.Faces), 10)
        self.assertAlmostEqual(obj.Length.Value, PATH, places=6)

    def test_a_round_tube_keeps_its_tip_to_tip_length(self):
        # No straight edge runs along a round tube: nothing to tape but tip to tip.
        pipe = self.tube(self.make_sketch(ALONG_X), family="Pipe", width=SIDE, height=SIDE, BevelBCutY=30.0)
        self.assertAlmostEqual(pipe.Length.Value, PATH + slant(30.0, 20.0), places=6)
        self.assertAlmostEqual(pipe.Length.Value, self.tip_to_tip(pipe), places=6)

    def test_a_round_piece_extended_is_tip_to_tip(self):
        """Where the bevel or the extension was joined FreeCAD may leave a line along the cylinder: it is no side."""
        for family in ("Pipe", "Round Bar"):
            for name in (None, "BevelACutY", "BevelBCutY"):
                for x in (-75, 375):
                    with self.subTest(family=family, bevel=name, x=x):
                        bevels = {name: 20.0} if name else {}
                        body = self.tube(self.make_sketch(ALONG_X), family=family, width=SIDE, height=SIDE, **bevels)
                        wall = self.doc.addObject("Part::Feature", "Wall")
                        wall.Shape = Part.makePlane(400, 400, App.Vector(x, -200, 200), App.Vector(1, 0, 0))
                        obj = self.valid_extend_cut(body, wall, ("Face1",))
                        # The bevel stays at the end that is not extended, and its tip is half the slant further.
                        extended = "BevelACutY" if (body.Placement.Base.x > 1) == (x > 0) else "BevelBCutY"
                        tips = PATH + 75 + (slant(20.0, 20.0) if name not in (None, extended) else 0)
                        self.assertAlmostEqual(obj.Length.Value, tips, places=4)

    def test_a_round_piece_extended_is_measured_along_its_path_wherever_it_goes(self):
        for way in ((1, 2, 2), (0, 0, 3), (0, 0, -3), (-3, 0, 0)):
            with self.subTest(way=way):
                ahead, path = App.Vector(*way) / 3, self.doc.addObject("Part::Feature", "Line")
                path.Shape = Part.makeLine(App.Vector(), ahead * PATH)
                body = self.tube(path, family="Pipe", width=SIDE, height=SIDE, BevelACutY=20.0)
                wall, out = self.doc.addObject("Part::Feature", "Wall"), 375 if body.Placement.Base.Length < 1 else -75
                wall.Shape = Part.Face(Part.Wire(Part.makeCircle(200, ahead * out, ahead)))
                obj = self.valid_extend_cut(body, wall, ("Face1",))
                self.assertAlmostEqual(obj.Length.Value, PATH + 75 + slant(20.0, 20.0), places=4)

    def test_a_round_piece_notched_over_a_flat_sided_rail(self):
        """The notch leaves short straight edges, and may cut the line along the cylinder."""
        for family in ("Pipe", "Round Bar"):
            for side in (20.0, 25.0):
                for way in (App.Vector(0, 150, 0), App.Vector(0, 0, 150), App.Vector(0, -150, 0)):
                    with self.subTest(family=family, side=side, way=tuple(way)):
                        body = self.tube(self.make_sketch(ALONG_X), family=family, width=SIDE, height=SIDE)
                        path = self.doc.addObject("Part::Feature", "Rail")
                        path.Shape = Part.makeLine(way * -1, way)
                        notch = make_notch_profile(body, self.tube(path, width=side, height=side))
                        self.doc.recompute()
                        self.assertEqual(notch.getStatusString(), "Valid")
                        self.assertAlmostEqual(notch.Length.Value, self.tip_to_tip(notch), places=4)

    def test_an_extended_round_piece_notched_over_a_thicker_one(self):
        """The saddle the notch leaves is a cylinder too, across the piece: it says nothing of the line along it."""
        for name in ("BevelACutY", "BevelBCutY"):
            for way in (App.Vector(0, 200, 0), App.Vector(0, 0, 200)):
                with self.subTest(bevel=name, way=tuple(way)):
                    body = self.tube(self.make_sketch(ALONG_X), family="Pipe", width=SIDE, height=SIDE, **{name: 20.0})
                    # The beveled end is the one extended: the line along the piece stays in parts.
                    x = 375 if (body.Placement.Base.x > 1) == (name == "BevelACutY") else -75
                    wall, rail = (self.doc.addObject("Part::Feature", label) for label in ("Wall", "Rail"))
                    wall.Shape = Part.makePlane(400, 400, App.Vector(x, -200, 200), App.Vector(1, 0, 0))
                    longer = self.valid_extend_cut(body, wall, ("Face1",))
                    rail.Shape = Part.makeLine(App.Vector(x, 0, 0) - way, App.Vector(x, 0, 0) + way)
                    notch = make_notch_profile(longer, self.tube(rail, family="Pipe", width=90.0, height=90.0))
                    self.doc.recompute()
                    self.assertEqual(notch.getStatusString(), "Valid")
                    self.assertAlmostEqual(notch.Length.Value, notch.Shape.optimalBoundingBox(False).XLength, places=4)

    def test_a_round_piece_beveled_any_way_is_tip_to_tip(self):
        """The line FreeCAD leaves along a cylinder is anywhere on it: its ends are not the tips."""
        for family in ("Pipe", "Round Bar"):
            for bevels in ({"BevelBCutX": 30.0}, {"BevelACutX": -30.0, "BevelBCutY": 20.0}):
                with self.subTest(family=family, bevels=bevels):
                    piece = self.tube(self.make_sketch(ALONG_X), family=family, width=SIDE, height=SIDE, **bevels)
                    tips = PATH + sum(slant(abs(angle), 20.0) for angle in bevels.values())
                    self.assertAlmostEqual(piece.Length.Value, tips, places=4)

    def test_a_round_section_of_your_own_is_tip_to_tip(self):
        """Drawn as one circle or in arcs, solid or with a square bore."""
        circle = Part.Wire(Part.makeCircle(20))
        halves = Part.Wire([Part.makeCircle(20, App.Vector(), App.Vector(0, 0, 1), a, a + 180) for a in (0, 180)])
        square = Part.makePolygon([App.Vector(x, y) for x, y in ((-5, -5), (5, -5), (5, 5), (-5, 5), (-5, -5))])
        for name, wires in (("circle", [circle]), ("halves", [halves]), ("square bore", [circle, square])):
            for bevel in ("BevelBCutX", "BevelBCutY"):
                with self.subTest(section=name, bevel=bevel):
                    section = self.doc.addObject("Part::Feature", "Section")
                    section.Shape = Part.makeCompound(wires)
                    piece = self.tube(self.make_sketch(ALONG_X), width=SIDE, height=SIDE, **{bevel: 45.0})
                    piece.CustomProfile = section
                    piece.Family = "Custom Profile"
                    self.doc.recompute()
                    self.assertEqual(piece.getStatusString(), "Valid")
                    self.assertAlmostEqual(piece.Length.Value, PATH + 20.0, places=4)

    def beveled_with(self, name, wires, bevel):
        """A piece of 300 mm beveled 45 degrees at its end with the section drawn as ``wires``."""
        section = self.doc.addObject("Part::Feature", "Section")
        section.Shape = Part.makeCompound(wires)
        piece = self.tube(self.make_sketch(ALONG_X), width=SIDE, height=SIDE, **{bevel: 45.0})
        piece.CustomProfile = section
        piece.Family = "Custom Profile"
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid", name)
        return piece

    @staticmethod
    def in_one_spline(edges):
        """The closed outline of ``edges`` as a single edge."""
        first, *others = Part.Wire(Part.__sortEdges__(edges)).OrderedEdges
        joined = first.Curve.toBSpline(*first.ParameterRange)
        for edge in others:
            assert joined.join(edge.Curve.toBSpline(*edge.ParameterRange))
        return joined.toShape()

    def test_a_curved_outline_of_many_short_splines_is_tip_to_tip(self):
        """As a drawing may bring it: each one is almost its chord."""
        circle = Part.Circle(App.Vector(), App.Vector(0, 0, 1), 20)
        turns = [index * 2 * math.pi / 1000 for index in range(1001)]
        edges = [circle.toBSpline(*pair).toShape() for pair in zip(turns, turns[1:])]
        section = self.doc.addObject("Part::Feature", "Section")
        section.Shape = Part.Wire(edges)
        self.assertTrue(_is_round(SimpleNamespace(Family="Custom Profile", CustomProfile=section)))

    def test_a_section_of_your_own_without_a_straight_side_is_tip_to_tip(self):
        """The line FreeCAD leaves along it, where its outline starts or its curves meet, is no side of it."""
        up = App.Vector(0, 0, 1)
        circle = Part.Circle(App.Vector(), up, 20).toBSpline()
        ellipse = Part.Ellipse(App.Vector(), 20, 10)
        lens = [Part.Arc(App.Vector(-20, 0), App.Vector(0, y), App.Vector(20, 0)).toShape() for y in (8, -12)]
        square = Part.makePolygon([App.Vector(x, y) for x, y in ((-5, -5), (5, -5), (5, 5), (-5, 5), (-5, -5))])
        for name, wires, halves in (
            ("circle as a spline", [Part.Wire(circle.toShape())], (20, 20)),
            ("ellipse", [Part.Wire(ellipse.toShape())], (10, 20)),
            ("ellipse as a spline", [Part.Wire(ellipse.toBSpline().toShape())], (10, 20)),
            ("ellipse with a square bore", [Part.Wire(ellipse.toShape()), square], (10, 20)),
            ("lens", [Part.Wire(Part.__sortEdges__(lens))], (None, 20)),
        ):
            for bevel, half in zip(("BevelBCutX", "BevelBCutY"), halves):
                with self.subTest(section=name, bevel=bevel):
                    piece = self.beveled_with(name, wires, bevel)
                    self.assertAlmostEqual(piece.Length.Value, piece.Shape.optimalBoundingBox(False).XLength, places=4)
                    if half:
                        self.assertAlmostEqual(piece.Length.Value, PATH + half, delta=1e-3)

    def test_a_section_of_your_own_with_a_straight_side_keeps_its_longest_side(self):
        """Also one side, or drawn as a spline: that is what the tape measures."""
        ends = (App.Vector(-15, 10), App.Vector(15, 10)), (App.Vector(15, -10), App.Vector(-15, -10))
        rounds = [
            Part.Arc(App.Vector(x, 10), App.Vector(x * 5 / 3, 0), App.Vector(x, -10)).toShape() for x in (-15, 15)
        ]
        lines = [Part.LineSegment(*pair) for pair in ends]
        half = Part.Arc(App.Vector(-15, 10), App.Vector(0, -10), App.Vector(15, 10)).toShape()
        for name, edges in (
            ("slot", [line.toShape() for line in lines] + rounds),
            ("slot with sides as splines", [line.toBSpline().toShape() for line in lines] + rounds),
            ("one side", [lines[0].toShape(), half]),
            ("slot in one spline", [self.in_one_spline([line.toShape() for line in lines] + rounds)]),
        ):
            for bevel, half in (("BevelBCutX", 10), ("BevelBCutY", 15)):
                with self.subTest(section=name, bevel=bevel):
                    piece = self.beveled_with(name, [Part.Wire(Part.__sortEdges__(edges))], bevel)
                    side = longest_side(piece.Shape, App.Vector(1, 0, 0))
                    self.assertAlmostEqual(piece.Length.Value, side, places=6)
                    if name == "one side":
                        self.assertNotAlmostEqual(side, PATH, places=1)
                    else:
                        self.assertAlmostEqual(side, PATH + half, places=4)

    def test_a_mitered_round_section_of_your_own_is_tip_to_tip(self):
        section = self.doc.addObject("Part::Feature", "Section")
        section.Shape = Part.Wire(Part.makeCircle(20))
        for turn in (0, 90):
            with self.subTest(turn=turn):
                sides = []
                for end in (App.Vector(300, 0, 0), App.Vector(0, 300, 0)):
                    path = self.doc.addObject("Part::Feature", "Side")
                    path.Shape = Part.makeLine(App.Vector(), end)
                    side = self.tube(path, width=SIDE, height=SIDE)
                    side.CustomProfile = section
                    side.Family = "Custom Profile"
                    side.RotationAngle = turn
                    sides.append(side)
                self.doc.recompute()
                miter = make_end_miter_profile(sides[0], [sides[1]])
                self.doc.recompute()
                self.assertEqual(miter.getStatusString(), "Valid")
                self.assertAlmostEqual(miter.Length.Value, PATH + 20.0, places=4)

    def test_the_four_sides_of_a_round_frame_are_one_piece(self):
        """However each one is turned: same length, same ID, same bar used."""
        corners = [App.Vector(*xy, 0) for xy in ((0, 0), (400, 0), (400, 400), (0, 400))]
        for turns in ((0, 0, 0, 0), (0, 90, 0, 90), (0, 90, 45, 17)):
            with self.subTest(turns=turns):
                sides = []
                for index, turn in enumerate(turns):
                    path = self.doc.addObject("Part::Feature", "Side")
                    path.Shape = Part.makeLine(corners[index], corners[(index + 1) % 4])
                    side = self.tube(path, family="Pipe", width=48.0, height=48.0)
                    side.RotationAngle = turn
                    sides.append(side)
                self.doc.recompute()
                frame = [make_end_miter_profile(s, [sides[i - 1], sides[(i + 1) % 4]]) for i, s in enumerate(sides)]
                self.doc.recompute()
                for piece in frame:
                    self.assertEqual(piece.getStatusString(), "Valid")
                    self.assertAlmostEqual(piece.Length.Value, 448.0, places=4)
                populate_ids(frame, [], frame, [], "all_numbers", False, True, False, False, "fill_selection")
                self.assertEqual(len({piece.PID for piece in frame}), 1, [piece.PID for piece in frame])
                sheet = self.cut_list(self.pieces(*frame))
                self.assertAlmostEqual(float(self.statistics(sheet)[0]), 4 * (448.0 + KERF))

    def test_a_trimmed_piece_is_as_long_as_its_longest_side(self):
        # The Extend Cut end, 30 off square, tilts the same way as the 30 bevel of the other end.
        body = self.square_tube(BevelBCutY=30.0)
        target = self.make_profile(self.make_sketch(SLANTED_TARGET), "Edge1", **CENTER)
        obj = self.valid_extend_cut(body, target)
        self.assertAlmostEqual(self.tip_to_tip(obj) - obj.Length.Value, slant(30.0), places=6)

    def test_a_trimmed_piece_measures_a_side_split_by_the_trim_whole(self):
        # Extending a beveled end leaves the long side in two edges on one line: the side is still tip to tip.
        body = self.square_tube(BevelACutY=30.0)
        target = self.make_profile(self.make_sketch(SLANTED_TARGET), "Edge1", **CENTER)
        obj = self.valid_extend_cut(body, target)
        self.assertAlmostEqual(obj.Length.Value, self.tip_to_tip(obj), places=6)

    def test_a_cutout_is_as_long_as_the_piece_it_cuts(self):
        cutout = self.hole_in_the_middle(self.parallelogram())
        self.assertAlmostEqual(cutout.Length.Value, PATH, places=6)


class TestTapeLengthInTheLists(TapeLengthFixture):
    def test_the_bom_shows_the_longest_side(self):
        sheet = self.bom(self.pieces(self.parallelogram()))
        self.assertEqual(cell(sheet, "E2"), "Length")
        self.assertAlmostEqual(float(cell(sheet, "E3")), PATH)

    def test_the_cut_list_and_its_stock_bars_use_the_longest_side(self):
        pieces = [self.parallelogram() for _ in range(2)]
        for obj in pieces:
            obj.PID = "3"
        sheet = self.cut_list(self.pieces(*pieces))
        self.assertAlmostEqual(float(cell(sheet, "D2")), PATH)
        self.assertEqual(cell(sheet, "H2"), "2")
        used, stock, count = self.statistics(sheet)
        self.assertAlmostEqual(float(used), 2 * (PATH + KERF))
        self.assertEqual([stock, count], ["6000", "1"])


class TestTapeLengthInThePieceTable(PieceTableFixture, TapeLengthFixture):
    def test_the_piece_table_shows_the_longest_side(self):
        obj = self.parallelogram()
        obj.PID = "3"
        self.run_command(self.add_view("View", obj))
        self.assertEqual(self.rows(self.table().Source)[1], ["3", "40x40x2", "1", "300.0", "12.0 <40", "12.0 <40"])


if __name__ == "__main__":
    unittest.main()
