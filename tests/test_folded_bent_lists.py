"""BOM, Cut List, Piece Table, IDs and Fingers of folded bars with bent members (odd/tasks/folded-bent.md, T2: S7)."""

import math
import unittest
from dataclasses import replace
from unittest import mock

import FreeCAD as App
import Part
from test_bent_cut_list import WARNING, BentListCase, cell
from test_folded_bent import MITER, SQUARE, Pieces

from freecad.maxproframe.create_interlock_tool import corner_faces, picked_corner, picked_face
from freecad.maxproframe.folded_bar import make_folded_bar, make_unfolded_bar
from freecad.maxproframe.interlock import make_interlock
from freecad.maxproframe.piece_table import table_rows
from freecad.maxproframe.populate_ids import bent_shape
from freecad.maxproframe.unfolded_geometry import CornerSettings, sound_solid

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
# Two bends of different radius with straights between them: along X, then Y, then X again.
STEPS = [300, (100, 90, 0), 200, (150, 90, 180), 250]
BENDS = ["R100.0 90.0°", "R150.0 90.0°"]
LENGTH = 750 + 125 * math.pi
QUARTER = [300, (100, 90, 0), 200]


class BarCase(BentListCase):
    drill = Pieces.drill

    def tube(self, start, end):
        return self.make(self.path([Part.makeLine(start, end)]), SQUARE)

    def pieces(self, steps, first=None, last=None, place=App.Placement()):
        """A bent piece over ``steps``, with tubes to its ends from ``first`` and to ``last``, seen from them."""
        path = self.route(steps, place)
        ends = [place.multVec(App.Vector()), None]
        ends[1] = max((vertex.Point for vertex in path.Shape.Vertexes), key=lambda p: p.distanceToPoint(ends[0]))
        pieces = [self.make(path, SQUARE)]
        if first:
            pieces.insert(0, self.tube(ends[0] + place.Rotation.multVec(first), ends[0]))
        if last:
            pieces.append(self.tube(ends[1], ends[1] + place.Rotation.multVec(last)))
        return pieces

    def fold(self, pieces, corners=MITER):
        bar = make_folded_bar(pieces, corners, doc=self.doc)
        self.assertEqual("Valid", bar.getStatusString())
        return bar

    def bar(self, *args, corners=MITER, turned=False, **kwargs):
        return self.fold(self.pieces(*args, **kwargs)[:: -1 if turned else 1], corners)

    def straight_bar(self, *points):
        points = [App.Vector(*point) for point in points]
        return self.fold([self.tube(*ends) for ends in zip(points, points[1:])])

    def table(self, *pieces):
        with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
            return table_rows([list(pieces)])[0]


class TestBendsOfABar(BarCase):
    def test_every_list_shows_the_bends_in_chain_order(self):
        """Those of the factory, with their radius on the neutral axis, not the folds; from the start of the bar."""
        for turned in (False, True):
            with self.subTest(turned=turned):
                bar = self.bar(STEPS, Y * 250, Y * 250, turned=turned)
                text = " / ".join(BENDS[:: -1 if turned else 1])
                (pid,) = self.number(bar)
                length = f"{bar.DevelopedLength.Value:.1f}"
                self.assertGreater(float(length), LENGTH + 400)
                bom, cuts = self.lists(bar)
                self.assertEqual([[pid, length, "", "", "", text]], self.rows(bom, 3, "BEFGHO"))
                self.assertEqual([[pid, length, "", "", "", text]], self.rows(cuts, 2, "CDEFGI"))
                self.assertEqual(["Bends"] * 2, [cell(bom, "O2"), cell(cuts, "I1")])
                self.assertEqual([text], [row[-1] for row in self.table(bar)])

    def test_the_bends_of_two_bent_pieces(self):
        first = self.pieces(QUARTER)[0]
        # From the end of the first one, (400, 300), towards +X and then up.
        points = [App.Vector(*p) for p in ((400, 300, 0), (600, 300, 0), (800, 300, 200), (800, 300, 400))]
        middle = App.Vector(600 + 200 * 0.5**0.5, 300, 200 - 200 * 0.5**0.5)
        edges = [
            Part.makeLine(*points[:2]),
            Part.Arc(points[1], middle, points[2]).toShape(),
            Part.makeLine(*points[2:]),
        ]
        second = self.make(self.path(edges), SQUARE)
        bom, _ = self.lists(self.fold([first, second]))
        self.assertEqual("R100.0 90.0° / R200.0 90.0°", cell(bom, "O3"))

    def test_a_bar_in_error_keeps_its_bends(self):
        pieces = self.pieces(STEPS, Y * 250)
        bars = [self.fold(pieces), self.bar(STEPS, Y * 250)]
        bars[0].Corners[0].OuterRadius = 500
        self.doc.recompute()
        self.assertFalse(bars[0].isValid())
        with mock.patch.object(App.Console, "PrintWarning") as warn:
            bom, _ = self.lists(*bars)
        self.assertEqual(
            [WARNING.format(bars[0].Label, bars[0].getStatusString())], [c.args[0] for c in warn.mock_calls]
        )
        self.assertEqual([["1", " / ".join(BENDS)]] * 2, self.rows(bom, 3, "JO") or None)
        self.assertNotEqual(*self.number(*bars))

    def test_straight_bars_have_no_bends(self):
        bars = [self.straight_bar((0, 250, z), (0, 0, z), (400, 0, z)) for z in (0, 500)]
        self.assertEqual(["1", "1"], self.number(*bars))
        bom, cuts = self.lists(*bars)
        self.assertEqual([["2", ""]], self.rows(bom, 3, "JO"))
        self.assertEqual([["2", ""]], self.rows(cuts, 2, "HI"))
        self.assertEqual(["", ""], [cell(bom, "O2"), cell(cuts, "I1")])


class TestSameBar(BarCase):
    def test_moved_turned_and_from_the_other_end(self):
        spin = App.Rotation(App.Vector(1, 1, 1), 120)
        for last, rotation, turned in (
            (X * 250, App.Rotation(Z, 37), False),
            (X * 250, App.Rotation(X, 180), True),
            (Z * 250, App.Rotation(), True),
            (Z * 250, spin, False),
            (Z * 250, spin, True),
        ):
            with self.subTest(last=last, rotation=rotation, turned=turned):
                place = App.Placement(App.Vector(3000, -500, 70), rotation)
                bars = self.bar(QUARTER, Y * 250, last), self.bar(QUARTER, Y * 250, last, place=place, turned=turned)
                self.assert_same(True, *bars)

    def test_in_a_part(self):
        pieces = self.pieces(QUARTER, None, Z * 250)
        part = self.doc.addObject("App::Part", "Part")
        part.addObjects([*(piece.Target[0] for piece in pieces), *pieces])
        part.Placement = App.Placement(App.Vector(100, -50, 70), App.Rotation(App.Vector(1, 2, 3), 40))
        self.doc.recompute()
        bars = [self.fold(pieces), *(self.bar(QUARTER, None, Z * height) for height in (250, -250))]
        self.assertIn(bars[0], part.Group)
        self.assertEqual(["1", "1", "2"], self.number(*bars))

    def test_mirrored(self):
        self.assert_same(False, *(self.bar(QUARTER, None, Z * height) for height in (250, -250)))
        # A flat bar turned over is its mirror image.
        flat = App.Placement(App.Vector(0, 2000, 0), App.Rotation(X, 180))
        self.assert_same(True, self.bar(STEPS, Y * 250), self.bar(STEPS, Y * 250, place=flat))

    def test_mirrored_straight_bars(self):
        points = (0, 250, 0), (0, 0, 0), (400, 0, 0)
        up, down = (self.straight_bar(*points, (400, 0, height)) for height in (300, -300))
        self.assert_same(False, up, down)
        self.assert_same(True, up, self.straight_bar((400, 0, 300), *points[::-1]))

    def test_holes_of_straight_bars(self):
        """In another place, and on the left and right hand of one bar."""

        def drilled(along, height=250):
            tube, corner = self.tube(App.Vector(), App.Vector(400, 0, 0)), App.Vector(400, 0, 0)
            hole = self.drill(tube, (150, 0, 0), (0, 0, 0), along)
            return self.fold([hole, self.tube(corner, corner + Y * height)])

        bar = drilled(100)
        self.assert_same(True, bar, drilled(100))
        self.assert_same(False, bar, drilled(120))
        # The hole goes through one wall: turned over, it is not on top any more.
        self.assert_same(False, bar, drilled(100, -250))

    def test_the_bends_and_where_they_are(self):
        """Each as long as the first one: another radius, another place, another plane, another way."""
        bar = self.bar(QUARTER, Y * 250, X * 250)
        same = 100 * math.pi / 4
        for steps, first in (
            ([300 + same, (50, 90, 0), 200], Y * 250),
            ([350, (100, 90, 0), 150], Y * 250),
            (QUARTER, Z * 250),
            (QUARTER, Y * -250),
        ):
            with self.subTest(steps=steps, first=first):
                other = self.bar(steps, first, X * 250)
                self.assertAlmostEqual(bar.DevelopedLength.Value, other.DevelopedLength.Value, places=4)
                self.assert_same(False, bar, other)

    def test_a_straight_bar_as_long(self):
        bar = self.bar(QUARTER, Y * 250)
        length = 500 + 50 * math.pi
        self.assert_same(False, bar, self.straight_bar((0, 250, 0), (0, 0, 0), (length, 0, 0)))

    def test_holes_and_corners(self):
        """A hole in another place, or on the other side of a flat bar, and another corner are another bar."""

        def drilled(along, across=0.0):
            pieces = self.pieces(QUARTER, None, Z * 250)
            hole = self.drill(pieces[0], (150, 0, 0), (0, 0, 0), along)
            if across:
                hole.CenterAcross, hole.OffsetAcross = False, across
            return self.fold([hole, pieces[1]])

        bar = drilled(100)
        self.assert_same(True, bar, drilled(100))
        self.assert_same(False, bar, drilled(101))
        self.assert_same(False, drilled(100, 12.0), drilled(100, 28.0))
        self.assert_same(False, self.bar(QUARTER, Y * 250), self.bar(QUARTER, Y * 250, corners=CornerSettings(8)))

    def test_another_developed_length_of_the_same_solid(self):
        """The K-factor of a corner is in the length to cut only."""
        bars = [self.bar(QUARTER, Y * 250, corners=CornerSettings(6, k_factor=factor)) for factor in (0.3, 0.5)]
        self.assertNotEqual(*(round(bar.DevelopedLength.Value, 1) for bar in bars))
        self.assertNotEqual(*self.number(*bars))


class TestFingers(BarCase):
    def wall(self, bar, piece, inside, near):
        """The PickedFace of a click at ``near`` on the wall of ``bar`` that looks to ``inside``."""
        name = next(
            f"Face{index}"
            for index, face in enumerate(bar.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane)
            and face.normalAt(0, 0).dot(inside) > 1 - 1e-6
            and face.distToShape(Part.Vertex(near))[0] < 1e-6
        )
        face, refusal = picked_face(bar, name, near)
        self.assertIsNone(refusal)
        self.assertEqual(piece, face.profile)
        return face

    def test_fingers_next_to_a_bend(self):
        """At a fold after the bend and at one before it: clicked, shown, folded and unfolded as on a straight tube."""
        corners = replace(MITER, key=False)
        first, bent, last = self.pieces(QUARTER, Y * 250, X * -250)
        bar = self.fold([first, bent, last], corners)
        length = 500 + 50 * math.pi
        plain = [
            self.tube(App.Vector(*a), App.Vector(*b))
            for a, b in (((0, 250, 0), (0, 0, 0)), ((0, 0, 0), (length, 0, 0)))
        ]
        plain.append(self.tube(App.Vector(length, 0, 0), App.Vector(length, 250, 0)))
        other = self.fold(plain, corners)
        before = bar.Shape.Volume
        half = 20.0
        clicks = (
            ((first, X, App.Vector(half, 120, 0)), (bent, Y, App.Vector(150, half, 0))),
            ((bent, X * -1, App.Vector(400 - half, 200, 0)), (last, Y * -1, App.Vector(300, 300 - half, 0))),
        )
        for at, pair in enumerate(clicks):
            with self.subTest(corner=at):
                chain, corner, refusal = picked_corner(*(self.wall(bar, *click) for click in pair))
                self.assertIsNone(refusal)
                self.assertEqual((at, at + 1), (corner.before, corner.after))
                made = make_interlock(bar, *(click[0] for click in pair), Clearance=0.4)
                make_interlock(other, plain[at], plain[at + 1], Clearance=0.4)
                self.doc.recompute()
                for (piece, faces), (_, inside, near) in zip(corner_faces(made), pair):
                    self.assertTrue(faces, piece.Label)
                    self.assertTrue(all(abs((face.CenterOfMass - near).dot(inside)) < 1e-4 for face in faces))
                    self.assertTrue(any(face.distToShape(Part.Vertex(near))[0] < 1e-4 for face in faces))
        unfolded = [make_unfolded_bar(it) for it in (bar, other)]
        for bent_one, straight in ((bar, other), unfolded):
            self.assertEqual(["Valid"] * 2, [bent_one.getStatusString(), straight.getStatusString()])
            self.assertIsNotNone(sound_solid(bent_one.Shape))
            self.assertEqual(1, len(bent_one.Shape.Solids))
            self.assertAlmostEqual(straight.Shape.Volume, bent_one.Shape.Volume, delta=0.05)
        self.assertGreater(abs(before - bar.Shape.Volume), 1)
        self.assertAlmostEqual(other.DevelopedLength.Value, bar.DevelopedLength.Value, places=5)


del BentListCase


if __name__ == "__main__":
    unittest.main()
