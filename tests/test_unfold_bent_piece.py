"""Unfold Bar of a bent piece that is in no Folded Bar (odd/tasks/bend-k-factor.md, T0: S5, S6).

The straight bar goes from end A of the piece, at X = 0, along +X. Drawn from the origin, end A is the far end of a
path: the bar is that of a straight tube as long, with the same cuts at the same distances, seen from its far end."""

import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import FreeCADGui as Gui
import Part
from test_bent_bevels import SHARP
from test_bent_cutouts import STEPS, TURN, BentCutoutCase, bend_mark, mark, upright
from test_bent_holes import X, Y, Z, on_bend
from test_headless_factories import BUILDERS
from test_headless_import import REPO, run_in_freecadcmd
from test_profile_chain import ANGLE, BEND, FRAME, RING, TEARDROP

from freecad.maxproframe._utils import get_profiles_and_links_from_document, get_profiles_and_links_from_object
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.create_folded_bar_tool import UnfoldBarCommand
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.folded_bar import make_folded_bar, make_unfolded_bar
from freecad.maxproframe.profile_pattern import placed
from freecad.maxproframe.unfolded_geometry import CornerSettings

# The U of the forum (L1): straights of 200 and bends of 90 on the axis of a tube of 20.
SMALL = {"family": "Square Hollow", "dims": {"width": 20.0, "height": 20.0, "thickness": 2.0}}
U = [200, (90, 90, 0), 200, (90, 90, 0), 200]
U_LENGTH = 600 + 90 * math.pi
LENGTH = 300 + 50 * math.pi  # Of STEPS.
APART = "{} cuts {} in places that are apart along it: they have no one place on its straight bar. Use a cut for each."
OFF_BEND = "{} is on a side of {} that does not follow its bend there: it has no place on its straight bar."
FOLDED = "{} is folded into {}: unfold that bar."
BROKEN = "{} is in error."
BRANCHES = "{} has cuts that are not made one on another: its straight bar would lack some of them."
STALE = "{} is not up to date: recompute it, and check its sketch and values."


HEADLESS = r"""
import json
from freecad.maxproframe import profile_factory
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.folded_bar import make_unfolded_bar

doc = App.newDocument("UnfoldBent")
path = doc.addObject("Part::Feature", "Path")
arc = Part.Arc(App.Vector(300, 0, 0), App.Vector(300 + 50 * 2**0.5, 100 - 50 * 2**0.5, 0), App.Vector(400, 100, 0))
path.Shape = Part.Wire([Part.makeLine(App.Vector(), App.Vector(300, 0, 0)), arc.toShape()])
(piece,) = profile_factory.make_profile([(path, [])], family="Square Hollow", size="40x3.0")
doc.recompute()
bar = make_unfolded_bar(piece)
volumes, states = [bar.Shape.Volume], []


def recompute():
    doc.recompute()
    volumes.append(bar.Shape.Volume)
    states.append([bar.getStatusString(), [obj.Name for obj in doc.Objects if "Touched" in obj.State]])


top = next(i for i, f in enumerate(piece.Shape.Faces, 1) if f.BoundBox.ZMin > piece.Shape.BoundBox.ZMax - 1e-3)
corner = piece.Shape.Faces[top - 1].Vertexes[0].Point
vertex = next(i for i, v in enumerate(piece.Shape.Vertexes, 1) if v.Point.isEqual(corner, 1e-6))
hole = make_drill_hole((piece, f"Face{top}"), f"Vertex{vertex}")
hole.CenterAlong = hole.CenterAcross = True
recompute()
doc.removeObject(hole.Name)
recompute()
print("HEADLESS-RESULT " + json.dumps([bool(App.GuiUp), volumes, states]))
"""


class UnfoldCase(BentCutoutCase):
    def unfold(self, piece):
        """The Unfolded Bar of ``piece``: one valid solid from X = 0."""
        bar = make_unfolded_bar(piece)
        self.assert_bar(bar)
        return bar

    def assert_bar(self, bar, length=None):
        self.assertEqual("Valid", bar.getStatusString())
        self.assertTrue(bar.Shape.isValid())
        self.assertEqual((1, "Solid"), (len(bar.Shape.Solids), bar.Shape.ShapeType))
        box = bar.Shape.optimalBoundingBox(False)
        self.assertAlmostEqual(0, box.XMin, places=5)
        if length is not None:
            self.assertAlmostEqual(length, box.XMax, places=4)

    def holes(self, bar, radius=5.0):
        """[(along, across)] of the round holes of ``bar``, a face for each wall they go through."""
        found = []
        for face in bar.Shape.Faces:
            if isinstance(face.Surface, Part.Cylinder) and abs(face.Surface.Axis.x) < 1e-6:
                self.assertAlmostEqual(radius, face.Surface.Radius, places=6)
                rims = [edge for edge in face.Edges if isinstance(edge.Curve, Part.Circle)]
                self.assertEqual([True] * 2, [edge.isClosed() for edge in rims])
                center = face.Surface.Center
                found.append((round(center.x, 2), round(center.dot(X.cross(face.Surface.Axis)), 4) + 0.0))
        return sorted(found)

    def assert_as_straight(self, bar, straight, length=LENGTH):
        """``bar`` is the ``straight`` piece drawn from the origin, from its far end and turned about X."""
        self.assert_bar(bar, length)
        far = App.Placement(App.Vector(length, 0, 0), App.Rotation(Y, 180))
        self.assertAlmostEqual(straight.Shape.Volume, bar.Shape.Volume, places=1)
        left = []
        for turn in range(4):
            other = placed(placed(straight.Shape, far), App.Placement(App.Vector(), App.Rotation(X, 90 * turn)))
            left.append(bar.Shape.cut(other).Volume + other.cut(bar.Shape).Volume)
        self.assertLess(min(left), 0.1)

    def assert_refused(self, message, piece):
        """Nothing is made, and it says why."""
        names = [obj.Name for obj in self.doc.Objects]
        with self.assertRaises(ValueError) as caught:
            make_unfolded_bar(piece)
        self.assertEqual(message, str(caught.exception))
        self.assertEqual(names, [obj.Name for obj in self.doc.Objects])

    def square(self, center, heading=0):
        """A sketch of a rectangle of 10 x 8 around ``center``, its long side ``heading`` degrees from X."""
        place = App.Placement(App.Vector(*center), App.Rotation(Z, heading))
        return self.drawn([place.multVec(App.Vector(a, b, 0)) for a, b in ((-5, -4), (5, -4), (5, 4), (-5, 4))])

    def centered(self, piece, point, vertex, **values):
        """A hole in the middle of the run of ``piece`` its face at ``point`` is in."""
        return self.drill(piece, point, vertex, CenterAlong=True, CenterAcross=True, **values)

    def u_with_holes(self, **values):
        """The U with a hole in the middle of each straight."""
        piece = self.bent(U, SMALL)
        for point, vertex in (
            ((100, 0, 10), (0, 10, 10)),
            ((290, 190, 10), (280, 90, 10)),
            ((100, 380, 10), (0, 370, 10)),
        ):
            piece = self.centered(piece, point, vertex, **values)
        return piece


class TestPlaces(UnfoldCase):
    def test_the_u_of_the_forum(self):
        plain = self.unfold(self.bent(U, SMALL))
        self.assert_bar(plain, U_LENGTH)
        self.assertAlmostEqual(882.74, plain.Shape.BoundBox.XMax, places=2)
        self.assertAlmostEqual((20 * 20 - 16 * 16) * U_LENGTH, plain.Shape.Volume, places=2)
        for cut_type, walls in (("One wall", 1), ("Through All", 2)):
            with self.subTest(cut_type):
                bar = self.unfold(self.u_with_holes(CutType=cut_type))
                self.assert_bar(bar, U_LENGTH)
                expected = [(x, 0.0) for x in (100.0, 441.37, 782.74) for _ in range(walls)]
                self.assertEqual(expected, self.holes(bar))
                taken = walls * 3 * math.pi * 25 * 2
                self.assertAlmostEqual(plain.Shape.Volume - taken, bar.Shape.Volume, places=2)

    def test_a_round_hole_in_the_middle_of_a_bend(self):
        """Round, on the axis; and beside it, on the side it is drawn: the inner one, as one of the straight."""
        angle = math.radians(45)
        point = 200 + 90 * math.cos(angle), 290 + 90 * math.sin(angle), 10
        hole = self.centered(self.bent(U, SMALL), point, (200, 370, 10), CutType="Through All")
        self.assertEqual([(270.69, 0.0)] * 2, self.holes(self.unfold(hole)))
        piece = self.bent(U, SMALL)
        inner = self.drill(piece, point, (200, 370, 10), across=7, CenterAlong=True, Diameter=6.0)
        both = self.drill(inner, (100, 380, 10), (0, 370, 10), across=7, CenterAlong=True, Diameter=6.0)
        (first, side), (second, other) = self.holes(self.unfold(both), 3.0)
        self.assertEqual((100.0, 270.69, 3.0), (first, second, abs(side)))
        self.assertEqual(side, other)

    def test_cutouts_keep_their_outline_and_go_by_their_own_center(self):
        """On both sides of a bend, on the straights, over their joints and in patterns: as on a straight tube."""
        bent, straight = self.bent(STEPS), self.straight(LENGTH)
        middle = on_bend(45, z=20)

        def at(degrees, radius=100, z=20.0):
            """The bend_mark with its center, which is not its place, as far along the straight tube."""
            outline = mark(0, 0, z=0)
            center = Part.Face(Part.makePolygon([*outline, outline[0]])).CenterOfMass
            past = math.atan2(center.x, radius - center.y)
            along = 100 + 100 * (math.radians(degrees) + past)
            across = 100 - math.hypot(center.x, radius - center.y)
            place = App.Placement(App.Vector(along, across, z), App.Rotation(Z, -math.degrees(past)))
            return [place.multVec(point - center) for point in outline]

        cuts = (
            ((50, 0, 20), [mark(40, 5)], [mark(40, 5)], Z, {}),
            (middle, [bend_mark(30, 105)], [at(30, 105)], Z, {}),
            (middle, [bend_mark(60, 92)], [at(60, 92)], Z, {"CutType": "Distance", "ExtrusionLength": 10.0}),
            (on_bend(45, z=-20), [bend_mark(45, 105, -20)], [at(45, 105, -20)], -Z, {}),
            (middle, [bend_mark(80), bend_mark(3, 110)], [at(80), at(3, 110)], Z, {"CutType": "Through All"}),
            ((50, -20, 0), [upright(20, 2, -20)], [upright(20, 2, -20)], -Y, {"CutType": "Through All"}),
        )
        for on, drawn, laid, way, values in cuts:
            bent = self.make_cutout(bent, on, self.drawn(*drawn, way=way), way, **values)
            self.assertEqual("Valid", bent.getStatusString())
            face = (400, laid[0][0].y, laid[0][0].z)
            straight = self.make_cutout(straight, face, self.drawn(*laid, way=way), way, **values)
            with self.subTest(at=tuple(laid[0][0])):
                self.assert_as_straight(self.unfold(bent), straight)

    def test_a_pattern_of_cutouts_on_a_bend(self):
        """Each copy by its own center, one pitch from the last."""
        bent = self.make_cutout(self.bent(STEPS), on_bend(45, z=20), self.square(on_bend(35, z=20), 35))
        straight = self.make_cutout(self.straight(LENGTH), (50, 0, 20), self.square((100 + 35 * TURN, 0, 20)))
        for cutout in (bent, straight):
            self.pattern(cutout, (1, 25 * TURN), (2, 20 * TURN))
        self.assert_as_straight(self.unfold(bent), straight)

    def test_a_pattern_of_holes_on_a_bend(self):
        hole = self.drill(self.bent(STEPS), on_bend(45, z=20), (100, -20, 20), 30, 20, CutType="Through All")
        hole.AlongForwardCount, hole.AlongForwardPitch = 3, 25
        hole.AcrossForwardCount, hole.AcrossForwardPitch = 1, 11
        self.doc.recompute()
        self.assertEqual("Valid", hole.getStatusString())
        # From the start of the bend, which is 200 and the bend from end A.
        places = [round(LENGTH - 100 - along, 2) for along in (105, 80, 55, 30)]
        found = [(along, abs(across)) for along, across in self.holes(self.unfold(hole))]
        self.assertEqual(sorted((along, across) for along in places for across in (0.0, 11.0) * 2), sorted(found))

    def test_a_section_that_is_not_symmetric(self):
        """As long as its centroid goes, not its path."""
        piece = self.bent(STEPS, ANGLE)
        bar = self.unfold(piece)
        self.assert_bar(bar, piece.Length.Value)
        self.assertAlmostEqual(piece.Shape.Volume, bar.Shape.Volume, places=2)

    def test_in_a_part(self):
        """The bar stays at the origin, wherever the piece is."""
        piece = self.u_with_holes()
        expected = self.unfold(piece)
        part = self.doc.addObject("App::Part", "Part")
        part.addObjects([obj for obj in self.doc.Objects if obj not in (part, expected)])
        part.Placement = App.Placement(App.Vector(100, -50, 70), App.Rotation(App.Vector(1, 2, 3), 40))
        self.doc.recompute()
        bar = self.unfold(piece)
        self.assertNotIn(bar, part.Group)
        self.assertEqual(self.holes(expected), self.holes(bar))
        self.assertLess(bar.Shape.cut(expected.Shape).Volume + expected.Shape.cut(bar.Shape).Volume, 0.01)


class TestShapes(UnfoldCase):
    def test_one_arc(self):
        """No straight at all, longer and shorter by its offsets."""
        piece = self.bent([(300, 90, 0)])
        x, y = 300 * math.sin(math.pi / 4), 300 - 300 * math.cos(math.pi / 4)
        hole = self.centered(piece, (x, y, 20), (0, 20, 20))
        for offsets in ((0, 0), (30, -10)):
            with self.subTest(offsets=offsets):
                piece.OffsetA, piece.OffsetB = offsets
                self.doc.recompute()
                length = 150 * math.pi + sum(offsets)
                bar = self.unfold(hole)
                self.assert_bar(bar, length)
                self.assertEqual([(round(length / 2, 2), 0.0)], self.holes(bar))

    def test_offsets_of_the_ends(self):
        piece = self.bent(U, SMALL)
        piece.OffsetA, piece.OffsetB = 30, -20
        self.doc.recompute()
        hole = self.centered(piece, (290, 190, 10), (280, 90, 10))
        bar = self.unfold(hole)
        self.assert_bar(bar, U_LENGTH + 10)
        self.assertEqual([(471.37, 0.0)], self.holes(bar))

    def test_a_closed_piece(self):
        """The bar goes from the joint of its ends round to it, also where the joint is in a straight."""
        for curves, length in ((FRAME, 1200 + 100 * math.pi), (RING, 200 * math.pi)):
            with self.subTest(length=length):
                piece = self.make(self.sketch(curves), SHARP)
                bar = self.unfold(piece)
                self.assert_bar(bar, length)
                self.assertAlmostEqual((40 * 40 - 34 * 34) * length, bar.Shape.Volume, places=1)

    def test_a_hole_at_the_joint_of_a_closed_piece(self):
        """Half of it is at each end of the bar: refused. Near it, it is in its place."""
        piece = self.make(self.sketch(FRAME), SHARP)
        joint = App.Vector(250, 300, 20)
        across = self.make_cutout(piece, joint, self.square(joint))
        self.assertEqual("Valid", across.getStatusString())
        self.assert_refused(APART.format(across.Label, piece.Label), across)
        self.doc.removeObject(across.Name)
        beside = self.make_cutout(piece, joint, self.square(joint + X * 30))
        bar = self.unfold(beside)
        self.assertAlmostEqual(piece.Shape.Volume - beside.Shape.Volume, 80 * 3, places=2)
        self.assertAlmostEqual(beside.Shape.Volume, bar.Shape.Volume, places=1)
        ends = [Part.makeBox(50, 60, 60, App.Vector(at, -30, -30)) for at in (0, bar.Shape.BoundBox.XMax - 50)]
        taken = sorted(50 * (40 * 40 - 34 * 34) - bar.Shape.common(end).Volume for end in ends)
        self.assertAlmostEqual(0, taken[0], places=2)
        self.assertAlmostEqual(240, taken[1], places=2)

    def test_a_loop_with_a_sharp_corner(self):
        """Its two ends go through each other there; the bar has both whole."""
        piece = self.make(self.sketch(TEARDROP), SHARP)
        bar = self.unfold(piece)
        self.assert_bar(bar, piece.Length.Value)
        self.assertAlmostEqual((40 * 40 - 34 * 34) * piece.Length.Value, bar.Shape.Volume, places=1)

    def test_bevels(self):
        """Of either end, each on its own, turned as on a straight tube."""
        for values in ({"BevelACutY": 30.0}, {"BevelBCutX": -20.0}, {"BevelACutX": 25.0, "BevelBCutY": 40.0}):
            with self.subTest(values):
                pieces = self.bent(STEPS), self.straight(LENGTH)
                for piece in pieces:
                    for name, value in values.items():
                        setattr(piece, name, value)
                self.doc.recompute()
                bar, plain = self.unfold(pieces[0]), self.unfold(self.bent(STEPS))
                self.assert_bar(bar, pieces[0].Length.Value)
                self.assertAlmostEqual(pieces[1].Shape.Volume, bar.Shape.Volume, places=1)
                for at, name in ((0, "BevelA"), (pieces[0].Length.Value - 1, "BevelB")):
                    end = Part.makeBox(1, 60, 60, App.Vector(at, -30, -30))
                    whole = plain.Shape.common(Part.makeBox(1, 60, 60, App.Vector(100, -30, -30))).Volume
                    cut = any(value.startswith(name) for value in values)
                    self.assertEqual(cut, bar.Shape.common(end).Volume < whole - 1, name)

    def test_miters_and_extend_cut_with_a_hole_over_them(self):
        """The bar is as long as the piece and has as much of it."""
        bent = self.bent(STEPS)
        wall = self.doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makePlane(300, 300, App.Vector(50, 340, -150), Y)
        extended = make_extend_cut_profile(bent, (wall, "Face1"))
        self.doc.recompute()
        other = self.bent(STEPS)
        mitered = self.miter(other, self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP))
        for trim, length in ((extended, LENGTH + 40), (mitered, LENGTH + 20)):
            with self.subTest(trim.TrimmedProfileType):
                self.assertEqual("Valid", trim.getStatusString())
                bar = self.unfold(trim)
                self.assert_bar(bar, length)
                self.assertAlmostEqual(trim.Shape.Volume, bar.Shape.Volume, places=1)
                hole = self.centered(trim, on_bend(45, z=20), (100, -20, 20))
                bar = self.unfold(hole)
                self.assert_bar(bar, length)
                self.assertEqual([(round(length - 100 - 25 * math.pi, 2), 0.0)], self.holes(bar))


class TestRefused(UnfoldCase):
    def test_a_straight_profile(self):
        straight = self.straight(300)
        self.assert_refused(f"{straight.Name} is not a Folded Bar.", straight)

    def test_a_piece_in_error(self):
        piece = self.bent(STEPS)
        hole = self.centered(piece, (50, 0, 20), (0, 20, 20))
        piece.OffsetB = -400
        self.doc.recompute()
        self.assertFalse(piece.isValid())
        self.assert_refused(BROKEN.format(piece.Label), piece)
        self.assert_refused(BROKEN.format(piece.Label), hole)

    def test_a_piece_of_a_folded_bar(self):
        piece = self.make(self.sketch(BEND), SHARP)
        bar = make_folded_bar(
            [self.bar(App.Vector(0, 250, 0), App.Vector(), SHARP), piece], CornerSettings(outer_radius=6)
        )
        self.assertEqual("Valid", bar.getStatusString())
        self.assert_refused(FOLDED.format(piece.Label, bar.Label), piece)
        # That bar unfolds as before, with nothing of a bent piece on it.
        unfolded = make_unfolded_bar(bar)
        self.assert_bar(unfolded, bar.DevelopedLength.Value)
        self.assertEqual(bar, unfolded.FoldedBar)
        self.assertNotIn("BentPiece", unfolded.PropertiesList)

    def test_a_cut_that_goes_on_into_another_leg(self):
        """Along the straight bar those two places are far apart. To the far side of its own leg it is one place."""
        piece = self.bent([200, (30, 180, 0), 200])
        side = self.drawn(upright(100, 0, -20), way=-Y)
        cutout = self.make_cutout(piece, (50, -20, 0), side, -Y, CutType="Distance", ExtrusionLength=200.0)
        self.assertEqual("Valid", cutout.getStatusString())
        self.assert_refused(APART.format(cutout.Label, piece.Label), cutout)
        cutout.CutType = "Through All"
        self.doc.recompute()
        self.unfold(cutout)

    def test_cuts_that_are_not_made_one_on_another(self):
        """Two holes made from the same piece: neither has the other."""
        piece = self.bent(STEPS)
        holes = [self.centered(piece, (50, 0, 20), (0, 20, 20)) for _ in range(2)]
        for picked in (piece, *holes):
            self.assert_refused(BRANCHES.format(piece.Label), picked)
        # The one that is not shown.
        holes[0].Visibility = False
        self.assert_refused(BRANCHES.format(piece.Label), holes[0])
        self.unfold(holes[1])

    def test_a_cutout_without_its_sketch(self):
        """It keeps the shape it had: what it cuts is not known any more."""
        cutout = self.make_cutout(self.bent(STEPS), (50, 0, 20), self.square((50, 0, 20)))
        self.doc.removeObject(cutout.Sketch.Name)
        self.doc.recompute()
        self.assert_refused(STALE.format(cutout.Label), cutout)

    def test_a_piece_not_recomputed_yet(self):
        piece = self.bent(STEPS)
        hole = make_drill_hole((piece, self.face_at(piece, (50, 0, 20))), self.vertex_at(piece, (0, 20, 20)))
        self.assert_refused(STALE.format(hole.Label), hole)

    def test_a_cut_beside_a_bend(self):
        """Its face is that of the straight: past it the side of the piece turns away."""
        piece = self.bent(STEPS)
        side = self.drawn(upright(115, 0, -20), way=-Y)
        cutout = self.make_cutout(piece, (50, -20, 0), side, -Y, CutType="Distance", ExtrusionLength=10.0)
        self.assertEqual("Valid", cutout.getStatusString())
        self.assert_refused(OFF_BEND.format(cutout.Label, piece.Label), cutout)


class TestFollows(UnfoldCase):
    def test_a_new_radius_and_a_hole_that_moves(self):
        piece = self.bent(U, SMALL)
        hole = self.drill(piece, (100, 380, 10), (0, 370, 10), 50, 10)
        bar = self.unfold(hole)
        self.assertEqual([(50.0, 0.0)], self.holes(bar))
        path = piece.Target[0]
        path.Shape = self.route([200, (120, 90, 0), 200, (90, 90, 0), 200]).Shape
        self.doc.recompute()
        self.assert_bar(bar, 600 + 105 * math.pi)
        hole.OffsetAlong = 80
        self.doc.recompute()
        self.assertEqual([(80.0, 0.0)], self.holes(bar))

    def test_a_cut_made_later_and_removed(self):
        piece = self.bent(U, SMALL)
        bar = self.unfold(piece)
        point, vertex = (100, 380, 10), (0, 370, 10)
        hole = self.drill(piece, point, vertex, 50, 10)
        self.assertEqual([(50.0, 0.0)], self.holes(bar))
        self.assertEqual("Valid", bar.getStatusString())
        over = self.drill(hole, point, vertex, 90, 10)
        self.assertEqual([(50.0, 0.0), (90.0, 0.0)], self.holes(bar))
        warnings = hole.ReferenceWarning, over.ReferenceWarning
        self.assertEqual([], [obj.Name for obj in self.doc.Objects if "Touched" in obj.State])
        for left, name in (([(50.0, 0.0)], over.Name), ([], hole.Name)):
            self.doc.removeObject(name)
            self.doc.recompute()
            self.assertEqual(left, self.holes(bar))
            self.assert_bar(bar, U_LENGTH)
        self.assertEqual(("", ""), warnings)

    def test_without_the_gui(self):
        """At the one recompute after a hole is made, and after it is removed."""
        prelude = f"import freecad\nfreecad.__path__.insert(0, {str(REPO / 'freecad')!r})\n"
        gui, (before, drilled, after), states = run_in_freecadcmd(prelude + BUILDERS + HEADLESS, timeout=600)
        self.assertFalse(gui)
        self.assertAlmostEqual(math.pi * 25 * 3, before - drilled, places=2)
        self.assertAlmostEqual(before, after, places=2)
        self.assertEqual([["Valid", []]] * 2, states)

    def test_the_warning_of_a_hole_stays(self):
        """Unfolding writes nothing on the hole."""
        hole = self.drill(self.bent(STEPS), (50, 0, 20), (0, -20, 20), 30, 20)
        hole.AcrossForwardCount, hole.AcrossForwardPitch = 1, 40
        self.doc.recompute()
        warning = hole.ReferenceWarning
        self.assertIn("Holes that drill nothing", warning)
        self.assertEqual([(round(LENGTH - 30, 2), 0.0)], self.holes(self.unfold(hole)))
        self.assertEqual(warning, hole.ReferenceWarning)
        self.assertNotIn("Touched", hole.State)

    def test_a_piece_that_cannot_be_unfolded_any_more(self):
        """The bar is in error, saying why, until it can."""
        piece = self.bent([200, (30, 180, 0), 200])
        side = self.drawn(upright(100, 0, -20), way=-Y)
        cutout = self.make_cutout(piece, (50, -20, 0), side, -Y)
        bar = self.unfold(cutout)
        cutout.CutType, cutout.ExtrusionLength = "Distance", 200.0
        self.doc.recompute()
        self.assertFalse(bar.isValid())
        self.assertIn(APART.format(cutout.Label, piece.Label), bar.getStatusString())
        cutout.CutType = "One wall"
        self.doc.recompute()
        self.assert_bar(bar)

    def test_save_and_reopen(self):
        hole = self.drill(self.bent(U, SMALL), (100, 380, 10), (0, 370, 10), 50, 10)
        bar = self.unfold(hole)
        folder = tempfile.mkdtemp(prefix="unfold_bent_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "bar.FCStd")
        self.doc.saveCopy(path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        opened, hole = doc.getObject(bar.Name), doc.getObject(hole.Name)
        self.assertEqual([], [obj.Name for obj in doc.Objects if "Touched" in obj.State])
        self.assertEqual([(50.0, 0.0)], self.holes(opened))
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        self.assert_bar(opened, U_LENGTH)
        hole.OffsetAlong = 70
        self.drill(hole, (290, 190, 10), (280, 90, 10), 20, 10)
        doc.recompute()
        self.assertEqual(2, len(self.holes(opened)))
        self.assertEqual((70.0, 0.0), self.holes(opened)[0])


class TestCommandAndLists(UnfoldCase):
    def select(self, *objects):
        Gui.Selection.clearSelection()
        for obj in objects:
            Gui.Selection.addSelection(obj)
        self.addCleanup(Gui.Selection.clearSelection)

    def test_the_command_takes_a_bent_piece_in_one_undo_step(self):
        piece = self.bent(U, SMALL)
        hole = self.centered(piece, (100, 0, 10), (0, 10, 10))
        straight = self.straight(200)
        for selection, active in (
            ((piece,), True),
            ((hole,), True),
            ((piece, hole), False),
            ((straight,), False),
            ((piece.Target[0],), False),
        ):
            self.select(*selection)
            self.assertEqual(active, UnfoldBarCommand().IsActive(), [obj.Label for obj in selection])
        names, undos = [obj.Name for obj in self.doc.Objects], len(self.doc.UndoNames)
        self.select(hole)
        UnfoldBarCommand().Activated()
        (bar,) = [obj for obj in self.doc.Objects if obj.Name not in names]
        self.assert_bar(bar, U_LENGTH)
        self.assertEqual(f"{piece.Label}_Unfolded", bar.Label)
        self.assertEqual((undos + 1, "Unfold Bar"), (len(self.doc.UndoNames), self.doc.UndoNames[0]))
        self.doc.undo()
        self.assertEqual(names, [obj.Name for obj in self.doc.Objects])
        self.doc.redo()
        self.doc.recompute()
        (bar,) = [obj for obj in self.doc.Objects if obj.Name not in names]
        self.assert_bar(bar, U_LENGTH)

    def test_the_command_says_why_not(self):
        piece = self.bent(STEPS)
        piece.OffsetB = -400
        self.doc.recompute()
        names, undos = [obj.Name for obj in self.doc.Objects], len(self.doc.UndoNames)
        self.select(piece)
        self.assertTrue(UnfoldBarCommand().IsActive())
        UnfoldBarCommand().Activated()
        self.assertEqual((names, undos), ([obj.Name for obj in self.doc.Objects], len(self.doc.UndoNames)))
        self.assertIn(BROKEN.format(piece.Label), Gui.getMainWindow().statusBar().currentMessage())

    def test_the_lists_do_not_count_the_bar_again(self):
        hole = self.centered(self.bent(U, SMALL), (100, 0, 10), (0, 10, 10))
        before = get_profiles_and_links_from_document()
        bom, cuts = self.lists(hole)
        rows = self.rows(bom, 3, "BEJ"), self.rows(cuts, 2, "CDH")
        bar = self.unfold(hole)
        self.assertEqual(before, get_profiles_and_links_from_document())
        found = [], []
        get_profiles_and_links_from_object(*found, bar)
        self.assertEqual(([], []), found)
        group = self.doc.addObject("App::DocumentObjectGroup", "Group")
        group.addObjects([hole, bar])
        bom, cuts = self.lists(group)
        self.assertEqual(rows, (self.rows(bom, 3, "BEJ"), self.rows(cuts, 2, "CDH")))


del BentCutoutCase


if __name__ == "__main__":
    unittest.main()
