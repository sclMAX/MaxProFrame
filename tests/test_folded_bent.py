"""Folded bars with bent members (odd/tasks/folded-bent.md, T1: S1-S6, S8).

A bent piece folds at its straight ends. Unfolded, a bar with one is the bar of straight tubes as long as its developed
length, and folded both have the same volume: these tests compare them, the straight one going through the code of the
straight chains.
"""

import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import FreeCADGui as Gui
import Part
from miter_helpers import use_language
from test_folded_bar_panel import FoldedPanelFixture, overlay_points
from test_profile_chain import BEND, BEND_LENGTH, FRAME, HALF_PI, RING, S_SHAPE, ChainCase, arc, line

from freecad.maxproframe import profile_factory
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import fold_problem, make_extend_cut_profile
from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout
from freecad.maxproframe.create_folded_bar_tool import FoldedBarCommand
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.ff_tools import translate
from freecad.maxproframe.folded_bar import bar_chain, make_folded_bar, make_unfolded_bar
from freecad.maxproframe.folded_chain import ChainError, build_chain, cut_at_fold_message, cuts_at_folds
from freecad.maxproframe.folded_geometry import fold_bar
from freecad.maxproframe.profile_pattern import global_shape, placed
from freecad.maxproframe.unfolded_bent import unfold_piece
from freecad.maxproframe.unfolded_geometry import CornerSettings, UnfoldError, check_settings, sound_solid, unfold

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
SQUARE = {"family": "Square Hollow", "size": "40x3.0"}
RECT = {"family": "Rectangular Hollow", "size": "60x40x3"}
MITER = CornerSettings(outer_radius=6)
STEPPED = CornerSettings(outer_radius=6, joint="Stepped")
TANGENT = CornerSettings(outer_radius=12, tangent_hinge=True)
S_LENGTH = 300 + 250 * HALF_PI + 100
# BEND goes from (0, 0) along X to (400, 300) along Y; the tubes folded to its ends are 250 long.
ENDS = ((0, 250, 0), (0, 0, 0)), ((400, 300, 0), (150, 300, 0))
OUT_OF_PLANE = ((0, 0, 250), (0, 0, 0)), ((400, 300, 0), (400, 300, 250))
# Two bends with a straight 200 between them: (400, 100) to (400, 300).
LONG = (*BEND, arc(500, 300, 100, 90, 180), line(500, 400, 700, 400))
LONG_LENGTH = 300 + 200 * HALF_PI + 200 + 200
SHORT = "{} needs at least {:g} mm of straight between its fold and its bend: it has {:g} mm."
OFF_BEND = "{} is on a side of {} that does not follow its bend there: it has no place on its straight bar."
CUT_TO_FOLD = "{} has a cut on a bend that reaches its fold: move it, or leave more straight between them."
OPEN_STEPPED = "{} is bent: the open corner of its frame cannot be Stepped, set its Joint to Miter."
CUT_AT_FOLD = "{} cuts {} at its folded corner with {}: delete it or make that corner the open one."
THROUGH = "The bar goes through itself with the bends of {}."
# The frame of the user (L11): two bent pieces that meet at both corners, at LOW and at HIGH.
FLAT = {"family": "Rectangular Hollow", "dims": {"width": 40.0, "height": 80.0, "thickness": 3.0}}
LOW, HIGH = App.Vector(400, -300, 0), App.Vector(-400, 300, 0)
LEFT = (line(400, -300, -300, -300), arc(-300, -200, 100, 180, 270), line(-400, -200, -400, 300))
RIGHT = (line(400, -300, 400, -100), arc(0, -100, 400, 0, 90), line(0, 300, -400, 300))
TWO_LENGTH = 700 + 100 * HALF_PI + 500 + 200 + 400 * HALF_PI + 400


def fold_gain(angle, corners):
    """What a corner folded ``angle`` degrees adds to the length of the paths of a tube 40 mm deep, 3 mm thick."""
    turn = math.radians(angle)
    return (40 - 2 * corners.outer_radius) * math.tan(turn / 2) + turn * (
        corners.outer_radius - 3 + corners.k_factor * 3
    )


def straight_ends(length, out=False):
    """The tubes of 250 folded to the ends of a straight tube along X, as ENDS or OUT_OF_PLANE to those of BEND."""
    far = (length, 0, 250) if out else (length, 250, 0)
    return (OUT_OF_PLANE if out else ENDS)[0], ((length, 0, 0), far)


def bend_of(straight):
    """BEND with ``straight`` mm at each end."""
    return (line(300 - straight, 0, 300, 0), arc(300, 100, 100, -90, 0), line(400, 100, 400, 100 + straight))


class Pieces:
    """What the tests make their bars of, for a test case with a ``doc``."""

    sketch, path, make = ChainCase.sketch, ChainCase.path, ChainCase.make

    def tube(self, start, end, section=SQUARE, **kwargs):
        return self.make(self.path([Part.makeLine(App.Vector(*start), App.Vector(*end))]), section, **kwargs)

    def bent(self, curves=BEND, section=SQUARE, **kwargs):
        return self.make(self.sketch(curves), section, **kwargs)

    def drill(self, piece, point, end, along):
        """A hole in the top of ``piece`` over ``point``, in the middle of it, ``along`` mm from its end ``end``."""
        point, end = (Part.Vertex(App.Vector(*place)) for place in (point, end))
        height = piece.Shape.BoundBox.ZMax
        point.translate(Z * height)
        end.translate(Z * height)
        faces = [
            f"Face{index}"
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane)
            and abs(face.normalAt(0, 0).z - 1) < 1e-6
            and face.distToShape(point)[0] < 1e-6
        ]
        vertexes = [(end.distToShape(vertex)[0], f"Vertex{i}") for i, vertex in enumerate(piece.Shape.Vertexes, 1)]
        hole = make_drill_hole((piece, faces[0]), min(vertexes)[1])
        hole.OffsetAlong, hole.CenterAcross = along, True
        self.doc.recompute()
        self.assertEqual("Valid", hole.getStatusString())
        return hole

    def cutout(self, piece, point, x, y):
        """A square cutout of 20 mm around (``x``, ``y``) in the top of ``piece``, on its face at ``point``."""
        corners = [(x - 10, y - 10), (x + 10, y - 10), (x + 10, y + 10), (x - 10, y + 10)]
        sketch = self.sketch([line(*start, *end) for start, end in zip(corners, corners[1:] + corners[:1])])
        sketch.Placement.Base.z = 20
        face = next(
            f"Face{index}"
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane)
            and abs(face.normalAt(0, 0).z - 1) < 1e-6
            and face.distToShape(Part.Vertex(App.Vector(*point)))[0] < 1e-6
        )
        cutout = make_extruded_cutout(sketch, (piece, [face]))
        cutout.CutType, cutout.ExtrusionLength = "One wall", 10.0
        self.doc.recompute()
        self.assertEqual("Valid", cutout.getStatusString())
        return cutout

    def cutout_beside(self, piece):
        """A cutout in the outer side of the straight of ``piece``, BEND, past the start of its bend, where that side
        turns away."""
        sketch = self.sketch(
            [line(305, -5, 315, -5), line(315, -5, 315, 5), line(315, 5, 305, 5), line(305, 5, 305, -5)]
        )
        sketch.Placement = App.Placement(App.Vector(0, -20, 0), App.Rotation(X, 90))
        cutout = make_extruded_cutout(sketch, (piece, [Frames.wall(self, piece, (250, -20, 0), -Y)]))
        cutout.CutType, cutout.ExtrusionLength = "Distance", 10.0
        self.doc.recompute()
        self.assertEqual("Valid", cutout.getStatusString())
        return cutout

    def shapes(self, pieces, corners=MITER):
        """(folded, unfolded, length) of the bar of ``pieces``, both one sound solid; the check says nothing of it."""
        chain = build_chain(pieces)
        check_settings(chain, corners)
        unfolded = unfold(chain, corners)
        folded = fold_bar(chain, unfolded)
        for shape in (folded, unfolded.shape):
            self.assertIs(shape, sound_solid(shape))
        return folded, unfolded.shape, unfolded.length

    def assert_same_solid(self, shape, other):
        self.assertAlmostEqual(shape.Volume, other.Volume, delta=0.05)
        self.assertLess(shape.cut(other).Volume + other.cut(shape).Volume, 0.05)

    def assert_same_flat(self, shape, other):
        """``shape`` is ``other`` along X, turned about it a number of quarters: each starts on a side of its tube."""
        self.assertAlmostEqual(shape.Volume, other.Volume, delta=0.05)
        turns = [placed(other, App.Placement(App.Vector(), App.Rotation(X, 90 * turn))) for turn in range(4)]
        self.assertLess(min(shape.cut(turned).Volume + turned.cut(shape).Volume for turned in turns), 0.05)

    def assert_as_straight(self, pieces, straight, corners=MITER):
        """The bar of ``pieces`` unfolds as that of the ``straight`` tubes and folds as much of it; gives its shapes."""
        folded, unfolded, length = self.shapes(pieces, corners)
        expected, flat, flat_length = self.shapes(straight, corners)
        self.assertAlmostEqual(length, flat_length, places=5)
        self.assert_same_flat(unfolded, flat)
        self.assertAlmostEqual(folded.Volume, expected.Volume, delta=0.05)
        return folded, unfolded


class TestShapes(ChainCase, Pieces):
    def check(self, curves, length, ends, straight, corners=MITER, section=SQUARE, turns=(0, 0, 0), **kwargs):
        """The bent piece over ``curves`` between two tubes, from either end, folds and unfolds as ``length`` mm."""
        bent = self.bent(curves, section)
        tubes = [self.tube(*end, section=section, rotation=turn) for end, turn in zip(ends, turns)]
        middle = self.tube((0, 0, 0), (length, 0, 0), section=section, rotation=turns[2])
        others = [tubes[0], self.tube(*straight[1], section=section, rotation=turns[1])]
        pieces, plain = [tubes[0], bent, tubes[1]], [others[0], middle, others[1]]
        folded, _ = self.assert_as_straight(pieces, plain, corners)
        self.assert_same_solid(self.shapes(pieces[::-1], corners)[0], folded)
        # The bend stays where it is drawn, and so do the tubes, away from the corners.
        drawn = bent.Shape.common(Part.makeBox(150, 150, 60, App.Vector(290, -30, -30)))
        self.assertLess(drawn.cut(folded).Volume, 1e-3)
        for tube in tubes:
            box = Part.makeBox(80, 80, 80, tube.Shape.BoundBox.Center - App.Vector(40, 40, 40))
            near = tube.Shape.common(box)
            self.assertGreater(near.Volume, 1000)
            self.assertLess(near.cut(folded).Volume, 1e-3)

    def test_bend_in_the_plane_of_the_folds_and_out_of_it(self):
        self.check(BEND, BEND_LENGTH, ENDS, straight_ends(BEND_LENGTH))
        self.check(BEND, BEND_LENGTH, OUT_OF_PLANE, straight_ends(BEND_LENGTH, out=True))

    def test_s_shape(self):
        ends = ENDS[0], ((650, 250, 0), (650, 500, 0))
        self.check(S_SHAPE, S_LENGTH, ends, straight_ends(S_LENGTH))

    def test_stepped_and_tangent_hinge(self):
        for corners in (STEPPED, TANGENT, [MITER, STEPPED]):
            with self.subTest(corners=corners):
                bent, tubes = self.bent(), [self.tube(*end) for end in ENDS]
                ends = [self.tube(*end) for end in straight_ends(BEND_LENGTH)]
                middle = self.tube((0, 0, 0), (BEND_LENGTH, 0, 0))
                self.assert_as_straight([tubes[0], bent, tubes[1]], [ends[0], middle, ends[1]], corners)

    def test_rectangular_tube(self):
        """Folded across its width and bent the same way, the tube on its side."""
        bent = self.bent(section=RECT)
        for turn in (0, 90):
            tubes = [self.tube(*end, section=RECT, rotation=turn) for end in ENDS]
            try:
                build_chain([tubes[0], bent, tubes[1]])
            except ChainError:
                continue
            break
        plain = [((0, 0, 0), (BEND_LENGTH, 0, 0)), straight_ends(BEND_LENGTH)[1]]
        plain = [self.tube(*end, section=RECT, rotation=turn) for end in plain]
        self.assert_as_straight([tubes[0], bent, tubes[1]], [tubes[0], *plain])

    def test_first_and_last(self):
        first, last = (self.tube(*end) for end in ENDS)
        bent, middle = self.bent(), self.tube((0, 0, 0), (BEND_LENGTH, 0, 0))
        self.assert_as_straight([first, bent], [first, middle])
        self.assert_as_straight([bent, first], [middle, first])
        self.assert_as_straight([last, bent], [self.tube(*straight_ends(BEND_LENGTH)[1]), middle])

    def test_two_in_a_row(self):
        """They meet at a corner between their end runs, each bent in its own plane."""
        first = self.bent()
        up = [
            Part.makeLine(App.Vector(400, 300, 0), App.Vector(250, 300, 0)),
            Part.Arc(
                App.Vector(250, 300, 0),
                App.Vector(250 - 100 * 0.5**0.5, 300, 100 - 100 * 0.5**0.5),
                App.Vector(150, 300, 100),
            ).toShape(),
            Part.makeLine(App.Vector(150, 300, 100), App.Vector(150, 300, 200)),
        ]
        second = self.make(self.path(up), SQUARE)
        far = 150 + 100 * HALF_PI + 100
        middle = self.tube((0, 0, 0), (BEND_LENGTH, 0, 0))
        self.assert_as_straight([first, second], [middle, self.tube((BEND_LENGTH, 0, 0), (BEND_LENGTH, far, 0))])

    def test_two_with_their_sections_turned(self):
        """Merging every face of this bar unfolded, OCC never ended (UnifySameDomain)."""
        ends = App.Vector(400, 300, 0), App.Vector(600, 300, 0), App.Vector(700, 300, 100), App.Vector(700, 300, 300)
        middle = App.Vector(600 + 100 * 0.5**0.5, 300, 100 - 100 * 0.5**0.5)
        up = [Part.makeLine(*ends[:2]), Part.Arc(ends[1], middle, ends[2]).toShape(), Part.makeLine(*ends[2:])]
        far = 400 + 100 * HALF_PI
        straight = self.tube((0, 0, 0), (BEND_LENGTH, 0, 0)), self.tube((BEND_LENGTH, 0, 0), (BEND_LENGTH, far, 0))
        self.assert_as_straight([self.bent(), self.make(self.path(up), SQUARE)], straight)

    def test_a_piece_that_ends_in_a_bend(self):
        """At a free end of the bar a bend may be the last thing of it."""
        bent = self.bent(BEND[:2])
        first, middle = self.tube(*ENDS[0]), self.tube((0, 0, 0), (300 + 100 * HALF_PI, 0, 0))
        self.assert_as_straight([first, bent], [first, middle])

    def test_offsets(self):
        """As those of a straight tube: at a free end the bar is so much longer, at a fold they change nothing."""
        first = self.tube(*ENDS[0])
        for offsets in ((-30, 0), (0, 25)):
            with self.subTest(offsets=offsets):
                bent, middle = self.bent(), self.tube((0, 0, 0), (BEND_LENGTH, 0, 0))
                # End A of the bent piece is the free one, that of the straight tube the one of its last vertex.
                for piece in (bent, middle):
                    piece.OffsetA, piece.OffsetB = offsets
                self.doc.recompute()
                self.assert_as_straight([first, bent], [first, middle])
                self.assertAlmostEqual(
                    self.shapes([first, bent])[2] - offsets[0], self.shapes([first, self.bent()])[2], places=5
                )


class TestCuts(ChainCase, Pieces):
    def test_holes_on_the_straight_runs(self):
        """At both folds and between two bends: where they are drawn, and as far along the straight bar."""
        ends = ENDS[0], ((700, 400, 0), (700, 650, 0))
        first, last = (self.tube(*end) for end in ends)
        bent, middle = self.bent(LONG), self.tube((0, 0, 0), (LONG_LENGTH, 0, 0))
        whole = self.shapes([first, bent, last])[0]
        places = (
            ((150, 0, 0), (0, 0, 0), 100, 100, (100, 0)),
            ((400, 200, 0), (400, 100, 0), 80, 300 + 100 * HALF_PI + 80, (400, 180)),
            ((600, 400, 0), (700, 400, 0), 60, LONG_LENGTH - 60, (640, 400)),
        )
        for point, end, along, far, _ in places:
            bent = self.drill(bent, point, end, along)
            middle = self.drill(middle, (LONG_LENGTH / 2, 0, 0), (0, 0, 0), far)
        plain = [first, middle, self.tube(*straight_ends(LONG_LENGTH)[1])]
        folded, _ = self.assert_as_straight([first, bent, last], plain)
        taken = whole.cut(folded).Solids
        self.assertEqual(3, len(taken))
        for *_, place in places:
            self.assertTrue(any((plug.CenterOfMass - App.Vector(*place, 18.5)).Length < 1e-3 for plug in taken))

    def test_trims_at_the_free_end(self):
        """An End Miter and an Extend / Cut on the free end run of a bent piece stay, with a hole under them."""
        first = self.tube(*ENDS[0])
        for name in ("miter", "extend"):
            with self.subTest(name):
                bent, middle = self.bent(), self.tube((0, 0, 0), (BEND_LENGTH, 0, 0))
                if name == "miter":
                    others = self.tube(*ENDS[1]), self.tube(*straight_ends(BEND_LENGTH)[1])
                    made = [make_end_miter_profile(piece, [wall]) for piece, wall in zip((bent, middle), others)]
                else:
                    others = (
                        (self.tube((200, 380, 0), (600, 380, 0)), -Y),
                        (self.tube((BEND_LENGTH + 80, -200, 0), (BEND_LENGTH + 80, 200, 0)), -X),
                    )
                    made = []
                    for piece, (wall, way) in zip((bent, middle), others):
                        face = max(
                            (face.CenterOfMass.dot(way), index)
                            for index, face in enumerate(wall.Shape.Faces, 1)
                            if isinstance(face.Surface, Part.Plane) and (face.normalAt(0, 0) - way).Length < 1e-6
                        )[1]
                        made.append(make_extend_cut_profile(piece, (wall, f"Face{face}")))
                self.doc.recompute()
                self.assertEqual(["Valid"] * 2, [piece.getStatusString() for piece in made])
                bent = self.drill(made[0], (400, 200, 0), (400, 100, 0), 80)
                middle = self.drill(made[1], (200, 0, 0), (0, 0, 0), 300 + 100 * HALF_PI + 80)
                self.assert_as_straight([first, bent], [first, middle])
                self.assert_as_straight([bent, first], [middle, first])

    def test_bevels_of_the_piece(self):
        """The bevel of a free end stays, folded and unfolded; one at a fold changes nothing, as on a straight tube."""
        first, last = (self.tube(*end) for end in ENDS)
        bent = self.bent()
        plain = self.shapes([first, bent])
        whole = self.shapes([first, bent, last])
        bent.BevelACutY = 30.0
        self.doc.recompute()
        self.assertEqual("Valid", bent.getStatusString())
        end = Part.makeBox(80, 80, 80, App.Vector(360, 260, -40))
        folded, unfolded, length = self.shapes([first, bent])
        self.assert_same_solid(folded.common(end), bent.Shape.common(end))
        self.assertGreater(plain[0].common(end).cut(folded).Volume, 1000)
        # The longest side goes 20 tan 30 mm on.
        self.assertAlmostEqual(plain[2] + 20 * math.tan(math.radians(30)), length, places=4)
        self.assertAlmostEqual(folded.Volume - plain[0].Volume, unfolded.Volume - plain[1].Volume, delta=0.05)
        for shape, before in zip(self.shapes([first, bent, last])[:2], whole):
            self.assert_same_solid(shape, before)


class TestCutsOnBends(ChainCase, Pieces):
    """S11. The bars start 250 mm and a fold before the bent piece."""

    CORNERS = CornerSettings(outer_radius=6, k_factor=0.4)
    START = 250 + fold_gain(90, CORNERS)

    def hole(self, piece, along=50 * HALF_PI, diameter=10):
        """A hole through ``piece``, BEND, ``along`` mm from the start of its bend."""
        hole = self.drill(piece, (300 + 100 * 0.5**0.5, 100 - 100 * 0.5**0.5, 0), (300, 0, 0), along)
        hole.CutType, hole.Diameter = "Through All", diameter
        self.doc.recompute()
        self.assertEqual("Valid", hole.getStatusString())
        return hole

    def assert_cut(self, pieces, plain, places):
        """The bar of ``pieces``, of which ``plain`` are the ones without holes: folded, it lacks what they lack;
        unfolded, it has round holes at ``places`` from its start. Gives it unfolded."""
        folded, flat, _ = self.shapes(pieces, self.CORNERS)
        whole, whole_flat, _ = self.shapes(plain, self.CORNERS)
        holes = [global_shape(base).cut(global_shape(piece)) for base, piece in zip(plain, pieces)]
        self.assert_same_solid(folded, whole.cut([hole for hole in holes if hole.Solids]))
        self.assertAlmostEqual(whole.Volume - folded.Volume, whole_flat.Volume - flat.Volume, places=2)
        self.assert_holes(places, flat)
        return flat

    def assert_holes(self, places, flat):
        found = []
        for face in flat.Faces:
            rims = [edge for edge in face.Edges if isinstance(edge.Curve, Part.Circle) and edge.isClosed()]
            if isinstance(face.Surface, Part.Cylinder) and len(rims) == 2:
                found.append(round(face.Surface.Center.x, 3))
        self.assertEqual(sorted(round(place, 3) for place in places), sorted(found))

    def test_a_hole_in_the_middle_of_a_bend(self):
        """And one on the straight run before it."""
        first, bent = self.tube(*ENDS[0]), self.bent()
        hole = self.hole(self.drill(bent, (150, 0, 0), (0, 0, 0), 100))
        places = [self.START + place for place in (100, 300 + 50 * HALF_PI, 300 + 50 * HALF_PI)]
        self.assert_holes(places, unfold(build_chain([first, hole]), self.CORNERS).shape)

    def test_with_a_k_factor(self):
        """At the same part of the bend, as long as its K-factor makes it. The second hole goes on into the straight,
        which ends the bar, and is cut once."""
        first, bent = self.tube(*ENDS[0]), self.bent()
        hole = self.hole(self.hole(bent, 30 * HALF_PI), 95 * HALF_PI, 24)
        bent.BendKFactor = 0.3
        self.doc.recompute()
        length = (100 + (0.3 - 0.5) * 40) * HALF_PI
        places = [self.START + 300 + length * part for part in (0.3, 0.95)] * 2
        self.assert_cut([first, hole], [first, bent], places)

    def test_as_in_the_straight_bar_of_the_piece_alone(self):
        """From its other end, a cutout that starts on the straight and enters the bend, with a hole on the bend."""
        last, bent = self.tube(*ENDS[1]), self.bent()
        cutout = self.cutout(self.hole(bent), (250, 0, 20), 295, 3)
        # The straight bar of a piece starts at its end A, here that of the leg along Y.
        alone = unfold_piece(cutout).shape
        alone.translate(X * self.START)
        flat = self.assert_cut([last, cutout], [last, bent], [self.START + 200 + 50 * HALF_PI] * 2)
        away = Part.makeBox(BEND_LENGTH, 100, 100, App.Vector(self.START + 50, -50, -50))
        self.assert_same_flat(flat.common(away), alone.common(away))

    def test_a_cut_that_reaches_the_fold(self):
        """A 40 mm tube folded 90 degrees takes 20 mm of the straight; the cutout, 15 mm from the bend."""
        for size in (34, 36):
            first, bent = self.tube((300 - size, 250, 0), (300 - size, 0, 0)), self.bent(bend_of(size))
            cutout = self.cutout(bent, (300 - size / 2, 0, 20), 295, 0)
            if size == 34:
                TestRefused.assert_refused(self, CUT_TO_FOLD.format(bent.Label), [first, cutout], self.CORNERS)
            else:
                check_settings(build_chain([first, cutout]), self.CORNERS)


class TestRefused(ChainCase, Pieces):
    def assert_refused(self, message, pieces, corners=MITER):
        """The check of the panel and the unfold say ``message``."""
        chain = build_chain(pieces)
        for call in (check_settings, unfold):
            with self.assertRaises(UnfoldError) as caught:
                call(chain, corners)
            self.assertEqual(message, str(caught.exception))

    def assert_no_chain(self, message, pieces):
        with self.assertRaises(ChainError) as caught:
            build_chain(pieces)
        self.assertEqual(message, str(caught.exception))

    def test_a_cut_without_a_place_on_the_straight_bar(self):
        """As Unfold Bar says of the piece alone."""
        first, bent = self.tube(*ENDS[0]), self.bent()
        cutout = self.cutout_beside(bent)
        self.assert_refused(OFF_BEND.format(cutout.Label, bent.Label), [first, bent])

    def test_too_little_straight(self):
        """A 40 mm tube folded 90 degrees takes 20 mm of the straight, what its miter cuts back on the inside."""
        for size in (19, 20):
            # The one after turns to the other side: the two would meet above a bend this short.
            before = self.tube((300 - size, 250, 0), (300 - size, 0, 0))
            after = self.tube((400, 100 + size, 0), (650, 100 + size, 0))
            bent = self.bent(bend_of(size))
            if size == 19:
                self.assert_refused(SHORT.format(bent.Label, 20, 19), [before, bent])
                self.assert_refused(SHORT.format(bent.Label, 20, 19), [bent, after])
                continue
            length = 100 * HALF_PI + 40
            straight = self.tube((0, 0, 0), (length, 0, 0)), self.tube((length, 0, 0), (length, -250, 0))
            self.assert_as_straight([before, bent, after], [self.tube(*ENDS[0]), *straight])

    def test_what_the_message_asks_for_is_enough(self):
        """The need is what the corner cuts back: its V, band, key, clearance and radius."""
        wide = CornerSettings(outer_radius=40, clearance=1.0)
        for corners in (STEPPED, TANGENT, wide):
            with self.subTest(corners=corners):
                bent = self.bent(bend_of(5))
                first = self.tube((295, 250, 0), (295, 0, 0))
                with self.assertRaises(UnfoldError) as caught:
                    unfold(build_chain([first, bent]), corners)
                need = float(str(caught.exception).split(" mm")[0].split()[-1])
                self.assertEqual(SHORT.format(bent.Label, need, 5), str(caught.exception))
                near = round(need - 0.2, 6)
                bent, first = self.bent(bend_of(near)), self.tube((300 - near, 250, 0), (300 - near, 0, 0))
                self.assert_refused(SHORT.format(bent.Label, need, near), [first, bent], corners)
                bent, first = self.bent(bend_of(need)), self.tube((300 - need, 250, 0), (300 - need, 0, 0))
                straight = self.tube((0, 0, 0), (100 * HALF_PI + 2 * need, 0, 0))
                self.assert_as_straight([first, bent], [self.tube(*ENDS[0]), straight], corners)

    def test_a_bend_at_a_fold(self):
        bent = self.bent(BEND[1:])
        self.assert_refused(SHORT.format(bent.Label, 20, 0), [self.tube((300, 250, 0), (300, 0, 0)), bent])

    def test_a_piece_closed_on_its_own(self):
        self.assert_no_chain("The selected profiles do not form one chain.", [self.bent(FRAME), self.bent(RING)])

    def test_a_piece_in_error(self):
        """Its shape is the one it had before: it is named, not folded."""
        bent, first = self.bent(), self.tube(*ENDS[0])
        bent.OffsetB = -400
        self.doc.recompute()
        self.assertFalse(bent.isValid())
        self.assert_no_chain(f"{bent.Label} is in error.", [first, bent])

    def test_a_bar_through_itself(self):
        bent = self.bent()
        pieces = [self.tube((0, 400, 0), (0, 0, 0)), bent, self.tube((400, 300, 0), (-100, 300, 0))]
        chain = build_chain(pieces)
        with self.assertRaises(UnfoldError) as caught:
            fold_bar(chain, unfold(chain, MITER))
        self.assertEqual(THROUGH.format(bent.Label), str(caught.exception))


class Frames(Pieces):
    """Closed frames with bent pieces."""

    def butt(self, piece, other, point, way):
        """An Extend / Cut of ``piece`` to the flat wall of ``other`` that looks to ``way`` at ``point``."""
        trim = make_extend_cut_profile(piece, (other, self.wall(other, point, way)))
        self.doc.recompute()
        self.assertEqual("Valid", trim.getStatusString())
        return trim

    def wall(self, piece, point, way):
        return next(
            f"Face{index}"
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane)
            and (face.normalAt(0, 0) - way).Length < 1e-6
            and face.distToShape(Part.Vertex(App.Vector(*point)))[0] < 1e-3
        )

    def two(self):
        return self.bent(LEFT, FLAT), self.bent(RIGHT, FLAT)

    def butt_low(self, left, right):
        """The joint of the user at LOW: the left piece goes on to the outside of the right one, which stops on it."""
        left = self.butt(left, right, (420, -200, 0), X)
        return left, self.butt(right, left, (300, -280, 0), Y)

    def butt_high(self, left, right):
        left = self.butt(left, right, (-300, 320, 0), Y)
        return left, self.butt(right, left, (-380, 200, 0), X)

    def cut_messages(self, chain):
        return [cut_at_fold_message(chain, cut) for cut in cuts_at_folds(chain)]

    def expected(self, trims, left, right):
        return [
            CUT_AT_FOLD.format(trims[0].Label, left.Label, right.Label),
            CUT_AT_FOLD.format(trims[1].Label, right.Label, left.Label),
        ]


class TestClosedFrames(ChainCase, Frames):
    CORNERS, assert_holes = TestCutsOnBends.CORNERS, TestCutsOnBends.assert_holes

    def test_two_pieces_that_meet_at_both_corners(self):
        left, right = self.two()
        self.assertEqual((40, 80), (left.ProfileWidth, left.ProfileHeight))
        low = self.butt_low(left, right)
        # Each opens the frame at one corner, and only the trims at the folded one are in the way.
        chain, other = build_chain([left, right]), build_chain([right, left])
        self.assertLess((chain.open_point - LOW).Length + (chain.corners[0].point - HIGH).Length, 1e-6)
        self.assertLess((other.open_point - HIGH).Length + (other.corners[0].point - LOW).Length, 1e-6)
        self.assertEqual([], self.cut_messages(chain))
        self.assertCountEqual(self.expected(low, left, right), self.cut_messages(other))
        corners = CornerSettings(outer_radius=6, k_factor=0.4)
        folded, _, length = self.shapes([left, right], corners)
        self.assertAlmostEqual(TWO_LENGTH + fold_gain(90, corners), length, places=4)
        # Away from the fold it is the two pieces as they are drawn.
        corner = Part.makeBox(120, 120, 120, HIGH - App.Vector(60, 60, 60))
        drawn = [global_shape(piece).cut(corner) for piece in low]
        self.assert_same_solid(folded.cut(corner), drawn[0].fuse(drawn[1]))
        high = self.butt_high(*low)
        self.assertCountEqual(self.expected(high, left, right), self.cut_messages(build_chain([left, right])))
        self.assertCountEqual(self.expected(low, left, right), self.cut_messages(build_chain([right, left])))

    def test_holes_on_the_bends_of_both_pieces(self):
        """From either corner; the bends have their middle at 45 degrees."""
        left, right = self.two()
        turn, gain = 0.5**0.5, fold_gain(90, self.CORNERS)
        pieces = (
            self.drill(left, (-300 - 100 * turn, -200 - 100 * turn, 0), (-300, -320, 0), 50 * HALF_PI),
            self.drill(right, (400 * turn, -100 + 400 * turn, 0), (420, -100, 0), 200 * HALF_PI),
        )
        ahead = 700 + 50 * HALF_PI, 200 + 200 * HALF_PI
        whole = 1200 + 100 * HALF_PI, 600 + 400 * HALF_PI
        places = ahead[0], whole[0] + gain + whole[1] - ahead[1]
        TestCutsOnBends.assert_cut(self, pieces, (left, right), places)
        places = whole[1] - ahead[1], whole[1] + gain + ahead[0]
        TestCutsOnBends.assert_cut(self, pieces[::-1], (right, left), places)

    def test_four_pieces_open_where_chosen(self):
        """Its ends are as drawn: they go into each other at the open corner, as those of straight tubes."""
        points = (400, 300, 0), (100, 300, 0), (0, 200, 0), (0, 0, 0)
        bent, tubes = self.bent(), [self.tube(*ends) for ends in zip(points, points[1:])]
        pieces, corners = [bent, *tubes], CornerSettings(outer_radius=6, k_factor=0.4)
        length = BEND_LENGTH + 300 + 100 * 2**0.5 + 200 + 2 * fold_gain(45, corners)
        for pair, start in ((None, (0, 0, 0)), ((bent, tubes[0]), (400, 300, 0))):
            with self.subTest(start=start):
                chain = build_chain(pieces, open_corner=pair)
                self.assertLess((chain.open_point - App.Vector(*start)).Length, 1e-6)
                unfolded = unfold(chain, corners, open_corner=corners)
                folded = fold_bar(chain, unfolded)
                for shape in (folded, unfolded.shape):
                    self.assertIs(shape, sound_solid(shape))
                self.assertAlmostEqual(length + fold_gain(90, corners), unfolded.length, places=4)
        for call in (check_settings, unfold):
            with self.assertRaises(UnfoldError) as caught:
                call(chain, corners, open_corner=STEPPED)
            self.assertEqual(OPEN_STEPPED.format(bent.Label), str(caught.exception))


class FrameTrims(Frames):
    """S12: the joint of the open corner of a frame of two pieces is made by a trim; its fold is that of the bar without
    it."""

    CORNERS = CornerSettings(outer_radius=6, k_factor=0.4)

    def miters(self, left, right, gap=1.0):
        made = [make_end_miter_profile(*pair, gap=gap) for pair in ((left, [right]), (right, [left]))]
        self.doc.recompute()
        self.assertEqual(["Valid"] * 2, [miter.getStatusString() for miter in made])
        return made

    def assert_frame(self, bar, whole, trims, open_at, length):
        """``bar`` has the fold of ``whole``, its shape without trims, and ``trims`` as they are at ``open_at``; it and
        its straight bar are as long as ``length``."""
        self.assertEqual("Valid", bar.getStatusString())
        self.assertEqual((1, True), (len(bar.Shape.Solids), bar.Shape.isValid()))
        fold_at = HIGH if open_at is LOW else LOW
        near = [Part.makeBox(160, 160, 160, point - App.Vector(80, 80, 80)) for point in (fold_at, open_at)]
        self.assert_same_solid(bar.Shape.common(near[0]), whole.common(near[0]))
        drawn = [global_shape(trim).common(near[1]) for trim in trims]
        self.assert_same_solid(bar.Shape.common(near[1]), drawn[0].fuse(drawn[1]))
        self.assertAlmostEqual(length, bar.DevelopedLength.Value, places=4)
        straight = next((obj for obj in self.doc.Objects if "FoldedBar" in obj.PropertiesList), None)
        straight = straight or make_unfolded_bar(bar)
        self.assertEqual("Valid", straight.getStatusString())
        self.assertEqual((1, True), (len(straight.Shape.Solids), straight.Shape.isValid()))
        self.assertAlmostEqual(length, straight.Shape.BoundBox.XMax, places=4)


class TestFrameTrims(ChainCase, FrameTrims):
    LENGTH = TWO_LENGTH + fold_gain(90, FrameTrims.CORNERS)

    def test_an_end_miter_after_folding(self):
        """It cuts both ends of each piece. Each end of the bar is 20 mm longer, less half the gap along it."""
        left, right = self.two()
        bar = make_folded_bar([left, right], self.CORNERS)
        whole = bar.Shape.copy()
        made = self.miters(left, right)
        self.assert_frame(bar, whole, made, LOW, self.LENGTH + 40 - 2**0.5)
        for miter in made:
            miter.MiterGap = 3
        self.doc.recompute()
        self.assert_frame(bar, whole, made, LOW, self.LENGTH + 40 - 3 * 2**0.5)

    def test_extend_cuts_after_folding(self):
        """The left piece goes on 20 mm, to the outside of the right one, which stops 20 mm before."""
        left, right = self.two()
        bar = make_folded_bar([left, right], self.CORNERS)
        whole = bar.Shape.copy()
        self.assert_frame(bar, whole, self.butt_low(left, right), LOW, self.LENGTH)

    def test_a_u_closed_by_a_straight_tube(self):
        """The miter also cuts both ends of the straight one. At LOW it turns the tube by 2 a, with tan(a) = 3: each end
        is 20 tan(a) longer, less half the gap over cos(a)."""
        curves = (line(400, -300, -300, -300), arc(-300, -200, 100, 180, 270), line(-400, -200, -400, 300))
        pieces = self.bent(curves), self.tube(tuple(HIGH), tuple(LOW))
        corners = CornerSettings(outer_radius=6, k_factor=0.4, key=False)
        chain = build_chain(pieces)
        unfolded = unfold(chain, corners)
        whole = fold_bar(chain, unfolded)
        made = self.miters(*pieces)
        self.assertEqual([], self.cut_messages(build_chain(pieces)))
        bar = make_folded_bar(pieces, corners)
        self.assert_frame(bar, whole, made, LOW, unfolded.length + 120 - 10**0.5)


class TestFoldedBar(ChainCase, Pieces):
    def pieces(self):
        """The three pieces of a path drawn in one sketch, and it."""
        path = self.sketch((line(0, 250, 0, 0), *BEND, line(400, 300, 150, 300)))
        pieces = profile_factory.make_profile([(path, [])], **SQUARE)
        self.doc.recompute()
        self.assertEqual(3, len(pieces))
        return path, pieces

    def assert_bar(self, bar, pieces, length):
        """``bar`` is the bar of ``pieces``, ``length`` mm unfolded, where they are."""
        self.assertEqual("Valid", bar.getStatusString())
        self.assertAlmostEqual(length, bar.DevelopedLength.Value, places=5)
        folded, unfolded, _ = self.shapes(pieces)
        self.assert_same_solid(global_shape(bar), folded)
        straight = next(obj for obj in self.doc.Objects if "FoldedBar" in obj.PropertiesList)
        self.assertEqual("Valid", straight.getStatusString())
        self.assert_same_solid(straight.Shape, unfolded)

    def test_follows_its_sketch_and_opens_again(self):
        path, pieces = self.pieces()
        bar = make_folded_bar(pieces, MITER)
        make_unfolded_bar(bar)
        length = bar.DevelopedLength.Value
        self.assert_bar(bar, pieces, length)
        self.assertEqual([False] * 3, [piece.Visibility for piece in pieces])
        # The far leg of the bend 40 mm longer, and the sketch turned over.
        for index, end, point in ((3, 2, (400, 340)), (4, 1, (400, 340)), (4, 2, (150, 340))):
            path.moveGeometry(index, end, App.Vector(*point, 0))
        path.Placement = App.Placement(App.Vector(10, 20, 30), App.Rotation(X, 90))
        self.doc.recompute()
        self.assert_bar(bar, pieces, length + 40)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        file = os.path.join(folder, "bent.FCStd")
        self.doc.saveAs(file)
        names, volume = [obj.Name for obj in (bar, *pieces)], bar.Shape.Volume
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(file)
        self.addCleanup(lambda name=self.doc.Name: name in App.listDocuments() and App.closeDocument(name))
        bar, *pieces = (self.doc.getObject(name) for name in names)
        self.assertAlmostEqual(volume, bar.Shape.Volume, places=3)
        for obj in (*pieces, bar):
            obj.touch()
        self.doc.recompute()
        self.assert_bar(bar, pieces, length + 40)

    def test_in_a_part(self):
        path, pieces = self.pieces()
        folded = self.shapes(pieces)[0]
        part = self.doc.addObject("App::Part", "Part")
        part.addObjects([path, *pieces])
        part.Placement = App.Placement(App.Vector(100, -50, 70), App.Rotation(App.Vector(1, 2, 3), 40))
        self.doc.recompute()
        bar = make_folded_bar(pieces, MITER)
        self.assertEqual("Valid", bar.getStatusString())
        self.assertIn(bar, part.Group)
        self.assert_same_solid(global_shape(bar), placed(folded, part.Placement))

    def test_a_hole_made_later_and_one_on_the_bend(self):
        """The bar takes both; one with no place on the straight bar leaves it in error, saying why."""
        _, pieces = self.pieces()
        bar = make_folded_bar(pieces, MITER)
        volume = bar.Shape.Volume
        hole = self.drill(pieces[1], (150, 0, 0), (0, 0, 0), 100)
        self.assertEqual("Valid", bar.getStatusString())
        self.assertAlmostEqual(volume - pieces[1].Shape.cut(hole.Shape).Volume, bar.Shape.Volume, delta=0.05)
        cutout = self.cutout(hole, (250, 0, 20), 295, 0)
        self.assertEqual("Valid", bar.getStatusString())
        self.assertAlmostEqual(volume - pieces[1].Shape.cut(cutout.Shape).Volume, bar.Shape.Volume, delta=0.05)
        cutout = self.cutout_beside(cutout)
        self.assertFalse(bar.isValid())
        self.assertIn(OFF_BEND.format(cutout.Label, pieces[1].Label), bar.getStatusString())

    def test_a_straight_member_becomes_bent(self):
        first, last = (self.tube(*end) for end in ENDS)
        middle = self.tube((0, 0, 0), (400, 300, 0))
        bar = make_folded_bar([first, middle, last], MITER)
        make_unfolded_bar(bar)
        self.assertEqual("Valid", bar.getStatusString())
        path = self.sketch(BEND)
        middle.Target = (path, ["Edge3", "Edge2", "Edge1"])
        middle.AttachmentSupport = [(path, "Edge3")]
        self.doc.recompute()
        length = self.shapes([first, middle, last])[2]
        self.assertAlmostEqual(length, self.shapes([first, self.bent(), last])[2], places=5)
        self.assert_bar(bar, [first, middle, last], length)


class TestPanel(FoldedPanelFixture, FrameTrims):
    def test_a_mitered_frame_opens_at_either_corner(self):
        """No miter is in the way: each serves at the corner that is open."""
        left, right = self.two()
        corners = CornerSettings(outer_radius=10, clearance=0.5)
        whole = {}
        for name, pieces in (("low", [left, right]), ("high", [right, left])):
            chain = build_chain(pieces)
            whole[name] = fold_bar(chain, unfold(chain, corners))
        length = unfold(chain, corners).length + 40 - 2**0.5
        made = self.miters(left, right)
        panel = self.run_command(*made)
        self.assertEqual(([], True), (panel.problems(), panel.can_accept()))
        self.assertTrue(panel.accept(), panel.problems())
        (bar,) = self.bars()
        self.assert_frame(bar, whole["low"], made, LOW, length)
        self.close_dialog()
        panel = self.edit(bar)
        self.pick(panel, 0)
        self.assertTrue(panel.remove_corners())
        self.assertEqual([], panel.problems())
        self.assertTrue(panel.accept(), panel.problems())
        self.assert_frame(bar, whole["high"], made, HIGH, length)

    def test_the_corner_nearest_the_clicks_folds(self):
        """In either order, clicked with the panel open or before it; in the tree, the first piece says it."""
        left, right = self.two()
        # On the top faces, 80 mm from each corner.
        spots = {id(LOW): ((320, -300, 40), (400, -220, 40)), id(HIGH): ((-400, 220, 40), (-320, 300, 40))}

        def click(at, *pieces):
            for piece in pieces:
                point = spots[id(at)][piece is right]
                face = next(
                    f"Face{index}"
                    for index, face in enumerate(piece.Shape.Faces, 1)
                    if face.distToShape(Part.Vertex(App.Vector(*point)))[0] < 1e-6
                )
                Gui.Selection.addSelection(self.doc.Name, piece.Name, face, *point)
                self.events()

        def folded(panel):
            (corner,) = panel._chain.corners
            return corner.point

        for at in (LOW, HIGH):
            for pieces in ((left, right), (right, left)):
                for before in (False, True):
                    with self.subTest(at=tuple(at), first=pieces[0].Label, before=before):
                        Gui.Selection.clearSelection()
                        if before:
                            click(at, *pieces)
                            FoldedBarCommand().Activated()
                            self.events()
                            panel = self.recorded[-1]
                        else:
                            panel = self.run_command()
                            click(at, *pieces)
                        self.assertEqual([], panel.problems())
                        self.assertLess((folded(panel) - at).Length, 1e-3)
                        # Remove still opens the frame there.
                        self.pick(panel, 0)
                        self.assertTrue(panel.remove_corners())
                        self.assertGreater((folded(panel) - at).Length, 1)
                        self.close_dialog()
        found = []
        for pieces in ((left, right), (right, left)):
            Gui.Selection.clearSelection()
            found.append(folded(self.run_command(*pieces)))
            self.close_dialog()
        self.assertGreater((found[0] - found[1]).Length, 1)

    def test_the_panel_opens_a_frame_of_two_pieces_at_either_corner(self):
        left, right = self.two()
        high = self.butt_high(left, right)
        panel = self.run_command(*high)
        in_the_way = self.expected(high, left, right)
        self.assertCountEqual(in_the_way, panel.problems())
        self.pick(panel, 0)
        self.assertTrue(panel.remove_corners())
        self.assertEqual([], panel.problems())
        self.assertEqual(f"Open · {left.Label} → {right.Label}", self.rows(panel)[1])
        self.pick(panel, 1)
        panel.form.combo_joint.setCurrentIndex(1)
        self.assertEqual([OPEN_STEPPED.format(right.Label)], panel.problems())
        self.assertFalse(panel.can_accept())
        panel.form.combo_joint.setCurrentIndex(0)
        self.assertTrue(panel.accept(), panel.problems())

        (bar,) = self.bars()
        self.assertEqual("Valid", bar.getStatusString())
        names = [obj.Name for obj in bar.Corners]
        self.assertEqual([False, True], [obj.Open for obj in bar.Corners])
        # A cut at the open corner is welcome, one at the folded corner is not.
        faces = self.wall(right, (-300, 320, 0), Y), self.wall(right, (420, -200, 0), X)
        self.assertIsNone(fold_problem(left, (right, (faces[0],))))
        message = f"{left.Label} cannot be cut at its folded corner with {right.Label}."
        self.assertEqual(message, fold_problem(left, (right, (faces[1],))))

        self.close_dialog()
        # Opened at the other corner and back, with another radius: the same corner objects.
        panel = self.edit(bar)
        for problems in (in_the_way, []):
            self.pick(panel, 0)
            self.assertTrue(panel.remove_corners())
            self.assertCountEqual(problems, panel.problems())
        self.pick(panel, 0)
        panel.form.spin_outer_radius.setValue(12)
        self.assertTrue(panel.accept())
        self.assertEqual(names, [obj.Name for obj in bar.Corners])
        self.assertEqual((12, [False, True]), (bar.Corners[0].OuterRadius.Value, [obj.Open for obj in bar.Corners]))

        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        length, name, file = bar.DevelopedLength.Value, bar.Name, os.path.join(folder, "frame.FCStd")
        self.doc.saveCopy(file)
        again = App.openDocument(file)
        self.addCleanup(App.closeDocument, again.Name)
        bar = again.getObject(name)
        bar.touch()
        again.recompute()
        self.assertEqual("Valid", bar.getStatusString())
        self.assertLess((bar_chain(bar).open_point - HIGH).Length, 1e-6)
        self.assertEqual(names, [obj.Name for obj in bar.Corners])
        self.assertAlmostEqual(length, bar.DevelopedLength.Value, places=5)

    def test_the_panel_folds_a_bent_piece(self):
        first, last = (self.tube(*end) for end in ENDS)
        bent = self.bent()
        panel = self.run_command(first, bent, last)
        self.assertEqual(([], 2), (panel.problems(), len(self.rows(panel))))
        scene, children = self.scene()
        self.pick(panel, 1)
        self.assertIsNotNone(self.overlay(scene, children))
        (points,) = overlay_points(self.overlay(scene, children))
        self.assertAround(points, App.Vector(400, 300, 0), 120)
        self.assertTrue(panel.accept())
        (bar,) = self.bars()
        self.assertEqual("Valid", bar.getStatusString())
        expected = CornerSettings(outer_radius=10, clearance=0.5)
        self.assertAlmostEqual(self.shapes([first, bent, last], expected)[2], bar.DevelopedLength.Value, places=5)

    def test_the_panel_says_why_not(self):
        """OK stays disabled and the panel open, with the message of the unfold."""
        first, bent = self.tube((285, 250, 0), (285, 0, 0)), self.bent(bend_of(15))
        panel = self.run_command(first, bent)
        (problem,) = panel.problems()
        with self.assertRaises(UnfoldError) as caught:
            unfold(build_chain([first, bent]), CornerSettings(outer_radius=10, clearance=0.5))
        self.assertEqual(str(caught.exception), problem)
        self.assertIn("mm of straight between its fold and its bend: it has 15 mm.", problem)
        self.assertEqual((False, problem), (panel.can_accept(), self.messages(panel)))
        self.close_dialog()
        first, bent = self.tube(*ENDS[0]), self.bent()
        cutout = self.cutout_beside(bent)
        panel = self.run_command(first, bent)
        self.assertEqual([OFF_BEND.format(cutout.Label, bent.Label)], panel.problems())
        self.assertFalse(panel.can_accept())

    def test_the_messages_in_spanish(self):
        use_language(self, "Spanish", "es_ES")
        first, bent = self.tube(*ENDS[0]), self.bent()
        cutout = self.cutout_beside(bent)
        expected = (
            f"{cutout.Label} está en un lado de {bent.Label} que ahí no sigue la curva: no tiene lugar en su barra "
            "recta."
        )
        self.assertEqual([expected], self.run_command(first, bent).problems())
        for text in (SHORT, OPEN_STEPPED, THROUGH, CUT_TO_FOLD):
            source = text.replace("{:g}", "{need:g}", 1).replace("{:g}", "{length:g}", 1)
            self.assertNotEqual(source, translate("MaxProFrame", source))


del ChainCase, FoldedPanelFixture


if __name__ == "__main__":
    unittest.main()
