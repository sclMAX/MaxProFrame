"""K-factor of a bent piece (odd/tasks/bend-k-factor.md, T1: S1, S2, S3, S5).

Each bend is cut angle x (K - 0.5) x H longer than its axis through the centroid, H the depth of the section in its
plane. Only lengths change: what is drawn stays."""

import math
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
from test_bent_bevels import SHARP
from test_bent_cutouts import STEPS, mark
from test_bent_holes import Y, on_bend
from test_folded_bent_lists import QUARTER, BarCase
from test_profile_chain import ANGLE
from test_unfold_bent_piece import SMALL, U_LENGTH
from test_unfold_bent_piece import U as FORUM
from test_unfold_bent_piece import UnfoldCase

from freecad.maxproframe.best_fit import PieceTooLong
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.describe import describe
from freecad.maxproframe.folded_bar import make_unfolded_bar
from freecad.maxproframe.piece_table import table_rows
from freecad.maxproframe.profile_factory import make_profile

K = 0.36338  # Of the forum (L1): the U is cut to 874.16 mm.
Z = App.Vector(0, 0, 1)
ARC = [(300, 90, 0)]
NO_LENGTH = "{}: with a K-factor of {} nothing is left of the bend at {} to cut: make it larger than {}"


def gain(k_factor, *bends):
    """What ``k_factor`` adds to the length of a piece with ``bends``, (degrees, depth of the section) each."""
    return sum(math.radians(degrees) * (k_factor - 0.5) * depth for degrees, depth in bends)


def drawn(obj):
    """What is drawn of ``obj``: the corners, faces and volume of its solid."""
    shape = obj.Shape
    return [tuple(vertex.Point) for vertex in shape.Vertexes], [face.Area for face in shape.Faces], shape.Volume


class KFactorCase(UnfoldCase):
    def set_k(self, piece, k_factor):
        piece.BendKFactor = k_factor
        self.doc.recompute()
        self.assertEqual("Valid", piece.getStatusString())

    def assert_lengths(self, length, piece, places=4):
        self.assertAlmostEqual(length, piece.Length.Value, places=places)
        self.assertAlmostEqual(length, piece.ProfileLength, places=places)

    def assert_gains(self, piece, *bends, base=None, k_factor=0.3):
        """``piece`` is ``bends`` (gain) longer with ``k_factor`` in its profile ``base``, once, and drawn as it was;
        its straight bar follows it. Gives that bar."""
        base = base or piece
        before, shape, nominal = piece.Length.Value, drawn(piece), base.ProfileLength
        self.set_k(base, k_factor)
        more = gain(k_factor, *bends)
        self.assertGreater(abs(more), 1)
        self.assertEqual("Valid", piece.getStatusString())
        self.assertAlmostEqual(before + more, piece.Length.Value, places=4)
        self.assertAlmostEqual(nominal + more, base.ProfileLength, places=4)
        self.assertEqual(shape, drawn(piece))
        bar = self.unfold(piece)
        self.assert_bar(bar, before + more)
        return bar

    def depths(self, piece):
        """(across the first bend from the origin, along its axis): the size of the section at the origin."""
        end = next(face for face in piece.Shape.Faces if face.BoundBox.XMax < 1e-6)
        box = end.optimalBoundingBox(False)
        return box.YLength, box.ZLength

    def reopen(self):
        folder = tempfile.mkdtemp(prefix="bend_k_factor_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "saved.FCStd")
        self.doc.saveCopy(path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        return doc


class TestLength(KFactorCase):
    def test_the_u_of_the_forum(self):
        piece = self.bent(FORUM, SMALL)
        self.assertEqual(0.5, piece.BendKFactor)
        self.assert_lengths(882.74, piece, places=2)
        shape = drawn(piece)
        self.set_k(piece, K)
        self.assert_lengths(874.16, piece, places=2)
        self.assertEqual(shape, drawn(piece))
        self.assertEqual([90.0, 90.0], [round(radius, 6) for radius in piece.BendRadii])

    def test_the_property(self):
        piece = self.bent(FORUM, SMALL)
        self.assertEqual("Bend", piece.getGroupOfProperty("BendKFactor"))
        self.assertNotIn("ReadOnly", piece.getEditorMode("BendKFactor"))
        self.assertFalse(hasattr(piece, "KFactor"))

    def test_make_profile_takes_it(self):
        self.assert_lengths(874.16, self.bent(FORUM, SMALL, bend_k_factor=K), places=2)
        path = self.route(FORUM)
        names = [obj.Name for obj in self.doc.Objects]
        with self.assertRaisesRegex(ValueError, "bend_k_factor must be a number, not 'soft'"):
            make_profile([(path, [])], **SMALL, bend_k_factor="soft")
        self.assertEqual(names, [obj.Name for obj in self.doc.Objects])

    def test_one_arc_and_its_offsets(self):
        """What the offsets add to a bend is bent too."""
        for offsets in ((0, 0), (30, -10)):
            with self.subTest(offsets=offsets):
                piece = self.bent(ARC, SMALL)
                piece.OffsetA, piece.OffsetB = offsets
                self.doc.recompute()
                degrees = 90 + math.degrees(sum(offsets) / 300)
                self.assert_gains(piece, (degrees, 20))

    def test_a_bend_over_several_edges_is_one(self):
        piece = self.bent([200, (90, 30, 0), (90, 60, 0), 200], SMALL)
        self.assert_gains(piece, (90, 20))

    def test_each_bend_takes_its_own_depth(self):
        """Bent flat and on edge in one piece."""
        section = {"family": "Rectangular Hollow", "dims": {"width": 40.0, "height": 20.0, "thickness": 2.0}}
        piece = self.bent([200, (100, 90, 0), 200, (100, 45, 90), 200], section)
        across, along = self.depths(piece)
        self.assertEqual([20, 40], sorted((round(across, 4), round(along, 4))))
        self.assert_gains(piece, (90, across), (45, along))

    def test_a_section_that_is_not_symmetric(self):
        """From its inner side to its outer one; 0.5 is its centroid, as before."""
        for turn in (0, 90, 30):
            with self.subTest(rotation=turn):
                piece = self.bent(STEPS, ANGLE, rotation=turn)
                self.assertAlmostEqual(
                    300 + piece.BendRadii[0] * math.pi / 2, piece.Length.Value, places=4, msg="on its centroid"
                )
                self.assert_gains(piece, (90, self.depths(piece)[0]))

    def test_a_closed_piece(self):
        """Its joint is in the middle of a straight, or between two arcs."""
        frame = [200, (50, 90, 0), 200, (50, 90, 0), 400, (50, 90, 0), 200, (50, 90, 0), 200]
        for steps in (frame, [(100, 180, 0)] * 2):
            with self.subTest(bends=len(steps)):
                self.assert_gains(self.bent(steps, SMALL), (360, 20))

    def test_under_0_and_over_1(self):
        for k_factor in (-0.4, 0.0, 1.3):
            with self.subTest(k_factor=k_factor):
                self.assert_gains(self.bent(FORUM, SMALL), (180, 20), k_factor=k_factor)

    def test_price_and_weight_go_by_the_length(self):
        piece = self.bent(STEPS, {"family": "Square Hollow", "size": "40x3.0"})
        piece.UnitPrice = 20.0
        hole = self.centered(piece, on_bend(45, z=20), next(v.Point for v in self.top_corners(piece)))
        self.set_k(piece, 0.3)
        length = 300 + 50 * math.pi + gain(0.3, (90, 40))
        for obj in (piece, hole):
            self.assertAlmostEqual(20 * length / 1000, obj.Price, places=6)
        self.assertAlmostEqual(piece.LinearWeight * length / 1000, piece.ApproxWeight, places=6)

    def top_corners(self, piece):
        """The vertices of the flat side of the bend of STEPS that looks up."""
        face = piece.Shape.getElement(self.face_at(piece, on_bend(45, z=20)))
        return [vertex for vertex in face.Vertexes if vertex.Point.x > 100 - 1e-6 and vertex.Point.y < 100 + 1e-6]

    def test_a_bend_without_length_is_an_error(self):
        """And the piece keeps what it had. The least K leaves the bend at no length: 0.5 - radius / depth."""
        piece = self.bent(FORUM, SMALL)
        before = piece.Length.Value, piece.ProfileLength, piece.Price, drawn(piece)
        for k_factor in (-4.0, -5.0):
            piece.BendKFactor = k_factor
            self.doc.recompute()
            self.assertFalse(piece.isValid())
            text = NO_LENGTH.format(piece.Label, f"{k_factor:g}", "Edge4", "-4")
            self.assertEqual(text, piece.getStatusString())
            self.assertEqual(before, (piece.Length.Value, piece.ProfileLength, piece.Price, drawn(piece)))
        self.set_k(piece, -3.9)
        self.assert_lengths(U_LENGTH + gain(-3.9, (180, 20)), piece)

    def test_a_straight_profile_does_not_change(self):
        plain, made = self.straight(300), self.straight(300)
        made.BendKFactor = 0.2
        self.doc.recompute()
        self.assertEqual("Valid", made.getStatusString())
        for name in ("Length", "ProfileLength", "Price", "ApproxWeight"):
            self.assertEqual(getattr(plain, name), getattr(made, name))
        self.assertEqual(drawn(plain), drawn(made))
        self.assertEqual(["1", "1"], self.number(plain, made))

    def test_it_is_kept_while_the_path_is_straight(self):
        piece = self.bent(ARC, SMALL)
        self.set_k(piece, 0.3)
        self.move(piece, [400])
        self.assertEqual("Valid", piece.getStatusString())
        self.assertNotIn("BendRadius", piece.PropertiesList)
        self.assert_lengths(400, piece)
        self.move(piece, ARC)
        self.assertEqual("Valid", piece.getStatusString())
        self.assertEqual(0.3, piece.BendKFactor)
        self.assert_lengths(150 * math.pi + gain(0.3, (90, 20)), piece)


class TestMadeOnIt(KFactorCase):
    def test_bevels(self):
        piece = self.bent(STEPS)
        piece.BevelACutY, piece.BevelBCutX = 30.0, -20.0
        self.doc.recompute()
        self.assertGreater(piece.Length.Value, piece.ProfileLength + 1)
        self.assert_gains(piece, (90, 40))

    def test_an_end_miter_and_an_extend_cut(self):
        first = self.bent(STEPS)
        wall = self.doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makePlane(300, 300, App.Vector(50, 340, -150), Y)
        extended = make_extend_cut_profile(first, (wall, "Face1"))
        second = self.bent(STEPS)
        mitered = self.miter(second, self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP))
        for base, trim in ((first, extended), (second, mitered)):
            with self.subTest(trim.TrimmedProfileType):
                self.assert_gains(trim, (90, 40), base=base)
                self.assertAlmostEqual(base.Price, trim.Price)

    def test_holes_on_the_straight_bar(self):
        """The U of the forum with a hole in the middle of each straight: they go with the bar."""
        hole = self.u_with_holes(CutType="One wall")
        profile = hole.baseObject[0].baseObject[0].baseObject[0]
        bar, before = self.unfold(hole), drawn(hole)
        self.assertEqual([(100.0, 0.0), (441.37, 0.0), (782.74, 0.0)], self.holes(bar))
        self.set_k(profile, K)
        self.assertAlmostEqual(874.16, hole.Length.Value, places=2)
        self.assertEqual(before, drawn(hole))
        self.assert_bar(bar, hole.Length.Value)
        self.assertEqual([(100.0, 0.0), (437.08, 0.0), (774.16, 0.0)], self.holes(bar))
        self.assertEqual([], [obj.Name for obj in self.doc.Objects if "Touched" in obj.State])

    def test_a_hole_on_a_bend_goes_to_the_same_part_of_it(self):
        """In its middle, and a third of the way along it; round, as it is drawn."""
        for degrees, along in ((45, 268.54), (30, 200 + (90 * math.pi / 2 + gain(K, (90, 20))) * 2 / 3)):
            with self.subTest(degrees=degrees):
                angle = math.radians(degrees)
                point = 200 + 90 * math.cos(angle), 290 + 90 * math.sin(angle), 10
                piece = self.bent(FORUM, SMALL)
                # From end A: the leg at y = 380 is the first one.
                offset = {45: 45, 30: 60}[degrees]
                hole = self.drill(piece, point, (200, 370, 10), 90 * math.radians(offset), 10, CutType="Through All")
                self.assertEqual("Valid", hole.getStatusString())
                self.set_k(piece, K)
                self.assertEqual([(round(along, 2), 0.0)] * 2, self.holes(self.unfold(hole)))

    def test_a_cutout_on_each_run(self):
        """What they take off is what they take off the piece."""
        piece = self.bent(STEPS)
        cutout = self.make_cutout(piece, (200, 200, 20), self.drawn(mark(195, 250, 90)))
        cutout = self.make_cutout(cutout, (50, 0, 20), self.drawn(mark(40, 5)))
        plain = self.unfold(self.bent(STEPS, bend_k_factor=0.3))
        bar = self.assert_gains(cutout, (90, 40), base=piece)
        taken = piece.Shape.Volume - cutout.Shape.Volume
        self.assertAlmostEqual(taken, plain.Shape.Volume - bar.Shape.Volume, places=1)
        sides = plain.Shape.cut(bar.Shape).Solids
        long, middle = cutout.Length.Value, Part.Face(Part.makePolygon([*mark(0, 0), mark(0, 0)[0]])).CenterOfMass.x
        # End A is that of the second leg, 300 from the axis of the first one.
        expected = sorted((50 - middle, long - 40 - middle))
        for wanted, side in zip(expected, sorted(side.CenterOfMass.x for side in sides)):
            self.assertAlmostEqual(wanted, side, places=3)

    def test_describe(self):
        """The K-factor when it is not that of the drawn length, and the same places."""
        hole = self.u_with_holes()
        profile = hole.baseObject[0].baseObject[0].baseObject[0]
        before = describe(hole, "Face1")
        self.assertNotIn("bend_k_factor", before)
        self.set_k(profile, K)
        after = describe(hole, "Face1")
        self.assertEqual(K, after.pop("bend_k_factor"))
        self.assertAlmostEqual(before.pop("length") + gain(K, (180, 20)), after.pop("length"), places=4)
        self.assertEqual(before, after)
        straight = self.straight(300)
        straight.BendKFactor = 0.3
        self.doc.recompute()
        self.assertNotIn("bend_k_factor", describe(straight))


class TestLists(KFactorCase):
    def assert_pieces(self, same, *pieces):
        """``pieces`` (two) have one ID and row, or two each."""
        ids = self.number(*pieces)
        self.assertEqual(same, ids[0] == ids[1], ids)
        for piece in pieces:  # Nothing but the pieces themselves tells them apart in the sheets.
            piece.PID = "7"
        bom, cuts = self.lists(*pieces)
        expected = ["2"] if same else ["1", "1"]
        self.assertEqual(expected, [row[0] for row in self.rows(bom, 3, "J")])
        self.assertEqual(expected, [row[0] for row in self.rows(cuts, 2, "H")])

    def test_every_list_has_the_length_to_cut(self):
        piece = self.bent(FORUM, SMALL, bend_k_factor=K)
        bom, cuts = self.lists(piece)
        bends = "R90.0 90.0° / R90.0 90.0°"
        self.assertEqual([["874.2", bends]], self.rows(bom, 3, "EO"))
        self.assertEqual([["874.2", bends]], self.rows(cuts, 2, "DI"))
        self.number(piece)
        with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
            rows, _, _ = table_rows([[piece]])
        self.assertEqual("874.2", rows[0][3])

    def test_it_takes_its_length_of_a_stock_bar(self):
        with self.assertRaises(PieceTooLong):
            self.lists(self.bent(FORUM, SMALL), stock_length=880)
        self.lists(self.bent(FORUM, SMALL, bend_k_factor=K), stock_length=880)

    def test_pieces_with_another_k_are_others(self):
        """As the lists tell two bent pieces of lengths that differ 0.05 mm or more, also when both are written the
        same; closer, they are one."""
        piece = self.bent(FORUM, SMALL, bend_k_factor=K)
        each = 1 / gain(1.5, (180, 20))  # What K changes for 1 mm.
        for more, same in ((0.0, True), (0.03, True), (0.07, False), (5.0, False)):
            with self.subTest(more=more):
                other = self.bent(FORUM, SMALL, bend_k_factor=K + more * each)
                self.assertAlmostEqual(more, other.Length.Value - piece.Length.Value, places=5)
                if more < 0.08:
                    self.assertEqual("874.2", f"{other.Length.Value:.1f}")
                self.assert_pieces(same, piece, other)

    def test_what_is_made_on_them_too(self):
        holes = []
        for k_factor in (0.5, 0.3, 0.3):
            piece = self.bent(FORUM, SMALL, bend_k_factor=k_factor)
            holes.append(self.centered(piece, (100, 380, 10), (0, 370, 10)))
        self.assert_pieces(False, *holes[:2])
        self.assert_pieces(True, *holes[1:])


class TestSaved(KFactorCase):
    def pieces(self):
        arc, u = self.bent(ARC, SMALL), self.bent(FORUM, SMALL)
        hole = self.centered(u, (100, 380, 10), (0, 370, 10))
        beveled = self.bent(STEPS)
        beveled.BevelACutY = 30.0
        return [arc, u, hole, beveled, self.straight(300)]

    def lengths(self, pieces):
        return [(it.Length.Value, getattr(it, "ProfileLength", None), it.Price) for it in pieces]

    def assert_same_lengths(self, expected, pieces):
        """But for the last digit of a path read from a file."""
        for before, after in zip(expected, self.lengths(pieces)):
            for old, new in zip(before, after):
                self.assertEqual(old is None, new is None)
                self.assertAlmostEqual(old or 0, new or 0, places=9)

    def test_save_and_reopen(self):
        pieces = self.pieces()
        bar = self.unfold(pieces[2])
        for piece in (pieces[0], pieces[1], pieces[3]):
            piece.BendKFactor = 0.3
        self.doc.recompute()
        expected = self.lengths(pieces)
        doc = self.reopen()
        opened = [doc.getObject(piece.Name) for piece in pieces]
        self.assertEqual([], [obj.Name for obj in doc.Objects if "Touched" in obj.State])
        self.assertEqual([0.3, 0.3, 0.3], [opened[at].BendKFactor for at in (0, 1, 3)])
        self.assertEqual(expected, self.lengths(opened))
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        self.assert_same_lengths(expected, opened)
        self.assert_bar(doc.getObject(bar.Name), expected[2][0])

    def test_a_document_saved_before_it(self):
        """It opens with 0.5, nothing to recompute and the same lengths, to the last digit."""
        pieces = self.pieces()
        profiles = [piece for piece in pieces if piece is not pieces[2]]
        expected = self.lengths(pieces)
        for piece in profiles:
            piece.removeProperty("BendKFactor")
        self.doc.recompute()
        self.assertEqual(expected, self.lengths(pieces))
        self.assertAlmostEqual(150 * math.pi, expected[0][0], places=4)
        doc = self.reopen()
        opened = [doc.getObject(piece.Name) for piece in pieces]
        self.assertEqual([], [obj.Name for obj in doc.Objects if "Touched" in obj.State])
        self.assertEqual([0.5] * 4, [doc.getObject(piece.Name).BendKFactor for piece in profiles])
        self.assertEqual(expected, self.lengths(opened))
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        self.assert_same_lengths(expected, opened)


class TestFoldedBar(BarCase):
    def test_its_length_and_its_straight_bar(self):
        """A bent tube between two others: the bar is as much longer, and folds as it is drawn."""
        pieces = self.pieces(QUARTER, Y * 250, App.Vector(250, 0, 0))
        pieces[1].UnitPrice = pieces[0].UnitPrice = 20.0
        bar = self.fold(pieces)
        flat = make_unfolded_bar(bar)
        before, price, shape = bar.DevelopedLength.Value, bar.Price, drawn(bar)
        area = pieces[0].Shape.Volume / 250
        volume = flat.Shape.Volume
        self.assertAlmostEqual(20 * before / 1000, price, places=6)
        pieces[1].BendKFactor = 0.3
        self.doc.recompute()
        more = gain(0.3, (90, 40))
        self.assertEqual(["Valid"] * 2, [bar.getStatusString(), flat.getStatusString()])
        self.assertAlmostEqual(before + more, bar.DevelopedLength.Value, places=4)
        self.assertAlmostEqual(price + 20 * more / 1000, bar.Price, places=6)
        self.assertAlmostEqual(before + more, flat.Shape.optimalBoundingBox(False).XMax, places=4)
        self.assertAlmostEqual(volume + area * more, flat.Shape.Volume, places=1)
        self.assertEqual(shape, drawn(bar))
        bom, _ = self.lists(bar)
        self.assertEqual([[f"{before + more:.1f}"]], self.rows(bom, 3, "E"))

    def test_bars_with_another_k_are_others(self):
        bars = []
        for k_factor in (0.5, 0.3, 0.3):
            pieces = self.pieces(QUARTER, Y * 250)
            pieces[1].BendKFactor = k_factor
            self.doc.recompute()
            bars.append(self.fold(pieces))
        self.assertEqual(["1", "2", "2"], self.number(*bars))
        for bar in bars:
            bar.PID = "7"
        bom, cuts = self.lists(*bars)
        self.assertEqual(["1", "2"], sorted(row[0] for row in self.rows(bom, 3, "J")))
        self.assertEqual(["1", "2"], sorted(row[0] for row in self.rows(cuts, 2, "H")))


del BarCase, UnfoldCase


if __name__ == "__main__":
    unittest.main()
