"""Cutout / Hole on the flat faces of a bent piece: its straight runs and the sides of its bends, its pattern along the
neutral axis (curved profiles T7d: S9, S4, S6). What is cut is told on the solid, against places worked out by hand."""

import math
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import FreeCADGui as Gui
import Part
from test_bent_bevels import SHARP, TILTS
from test_bent_holes import ACROSS, BROKEN, CURVED, STEPS, BentHoleCase, X, Y, Z, on_bend
from test_cutout_pattern_panel import PAST_THE_FACE, PatternPanelFixture
from test_profile_chain import ANGLE, FRAME, REFUSED

from freecad.maxproframe import extruded_cutout
from freecad.maxproframe._utils import recompute_frame_objects
from freecad.maxproframe.bent_axis import bent_axis, bent_path, bent_side
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.create_extruded_cutout_tool import (
    AddExtrudedCutoutCommandClass,
    CreateExtrudedCutoutTaskPanel,
    face_at,
    make_cutout_sketch,
    make_extruded_cutout,
)
from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.frameforge_exceptions import FrameForgeException

SLANTED = "Cutout / Hole: the sketch is not parallel to the face {} of {}, as it must be on a bent piece."
OFF_RUN = "Cutout / Hole: the pattern has no direction: its face does not go along the straight or bend."
OTHER_RUNS = (
    "Cutout / Hole: the path of {} has other straights and bends now. Double-click the cutout, check where it is and press "
    "OK."
)
OTHER_FACE = "Cutout / Hole: it is on another side of {} now. Double-click the cutout, check where it is and press OK."
TWO_RUNS = (
    "Cutout / Hole: the pattern goes along one straight or bend, and the sketch has shapes in more than one: use a cutout "
    "for each."
)
OTHER_PATH = "Cutout / Hole: {} follows another path than the sketch of the cutout: attach the sketch again."
SECTION = (
    "Cutout / Hole: the section of {} was moved on its path. Double-click the cutout, check where it is and press OK."
)
NOTHING = "Cutout / Hole: the sketch cuts nothing of {}: check where it is."
PAST = "Cutout / Hole: a cutout is past the end of its straight or bend: check the counts and pitches."
# An outline that tells which way it is turned: (along, across) from its place.
MARK = ((-6, -4), (6, -4), (6, 0), (-6, 8))
TURN = 100 * math.radians(1)  # Length of a degree of the bend of STEPS.


def mark(x, y, heading=0, z=20.0, size=1.0):
    """The corners of a MARK at (x, y), its along ``heading`` degrees from X, level at ``z``."""
    cos, sin = math.cos(math.radians(heading)), math.sin(math.radians(heading))
    return [App.Vector(x + (a * cos - b * sin) * size, y + (a * sin + b * cos) * size, z) for a, b in MARK]


def bend_mark(degrees, radius=100, z=20.0, size=1.0):
    """A MARK on the bend of STEPS, along it."""
    x, y, _ = on_bend(degrees, radius)
    return mark(x, y, degrees, z, size)


def upright(x, z, y):
    """A MARK on a side that looks along Y or against it, its along X and its across Z."""
    return [App.Vector(x + a, y, z + b) for a, b in MARK]


class BentCutoutCase(BentHoleCase):
    def drawn(self, *outlines, way=Z):
        """A sketch of the closed ``outlines`` (points in the plane of the first one, which looks along ``way``)."""
        sketch = self.doc.addObject("Sketcher::SketchObject", "Drawn")
        sketch.Placement = App.Placement(outlines[0][0], App.Rotation(Z, way))
        for points in outlines:
            self.outline(sketch, points)
        self.doc.recompute()
        return sketch

    def outline(self, sketch, points):
        local = [sketch.Placement.inverse().multVec(point) for point in points]
        for point in local:
            self.assertAlmostEqual(point.z, 0, 5)
            point.z = 0
        for start, end in zip(local, local[1:] + local[:1]):
            sketch.addGeometry(Part.LineSegment(start, end), False)

    def make_cutout(self, piece, on, sketch, way=Z, **values):
        """A cutout of ``sketch`` on the face of ``piece`` at ``on``."""
        cutout = make_extruded_cutout(sketch, (piece, self.face_at(piece, on, way)))
        values = {"CutType": "One wall", **values}
        for name, value in values.items():
            setattr(cutout, name, value)
        self.doc.recompute()
        return cutout

    def assert_cut(self, cutout, outlines, way=Z, wall=3.0):
        """What ``cutout`` takes off its base is a prism ``wall`` deep under each of ``outlines``, and nothing else."""
        self.assertEqual(cutout.getStatusString(), "Valid")
        self.assertTrue(cutout.Shape.isValid())
        removed = cutout.baseObject[0].Shape.cut(cutout.Shape)
        self.assertEqual(len(removed.Solids), len(outlines), [tuple(it.CenterOfMass) for it in removed.Solids])
        prisms = [Part.Face(Part.makePolygon([*points, points[0]])).extrude(way * -wall) for points in outlines]
        for points, prism in zip(outlines, prisms):
            self.assertAlmostEqual(removed.common(prism).Volume, prism.Volume, 2, tuple(points[0]))
        self.assertAlmostEqual(removed.Volume, sum(prism.Volume for prism in prisms), 2)

    def pattern(self, cutout, backward=(0, 50.0), forward=(0, 50.0)):
        cutout.AlongBackwardCount, cutout.AlongBackwardPitch = backward
        cutout.AlongForwardCount, cutout.AlongForwardPitch = forward
        self.doc.recompute()
        return cutout

    def make_attached(self, piece, on, points, way=Z):
        """The sketch the tool makes on the face of ``piece`` at ``on``, with the outline ``points`` drawn on it."""
        sketch = make_cutout_sketch(piece, self.face_at(piece, on, way))
        self.doc.recompute()
        self.assertEqual(sketch.getStatusString(), "Valid")
        self.outline(sketch, points)
        self.doc.recompute()
        return sketch


class TestPlaces(BentCutoutCase):
    def test_one_on_each_flat_side(self):
        """Where its sketch is, also over the end of a run; as long as the piece."""
        piece = self.bent(STEPS)
        for on, outline, way in (
            ((50, 0, 20), mark(40, 5), Z),
            (on_bend(45, z=20), bend_mark(30, 105), Z),
            (on_bend(45, z=-20), bend_mark(30, 105, -20), -Z),
            ((200, 200, 20), mark(195, 250, 90), Z),
            ((50, -20, 0), upright(40, 2, -20), -Y),
            ((50, 0, 20), mark(100, 0), Z),
        ):
            with self.subTest(on=on, at=tuple(outline[0])):
                cutout = self.make_cutout(piece, on, self.drawn(outline, way=way), way)
                self.assert_cut(cutout, [outline], way)
                self.assertAlmostEqual(cutout.Length.Value, piece.Length.Value, 6)

    def test_a_pattern_on_a_straight_run(self):
        piece = self.bent(STEPS)
        cutout = self.make_cutout(piece, (200, 200, 20), self.drawn(mark(195, 180, 90)))
        self.pattern(cutout, (2, 30), (1, 70))
        self.assert_cut(cutout, [mark(195, y, 90) for y in (120, 150, 180, 250)])

    def test_a_pattern_on_a_bend(self):
        """The pitch is an angle on the neutral axis, wherever the sketch is across; the copies turn with the bend."""
        piece = self.bent(STEPS)
        for radius in (92, 100, 110):
            with self.subTest(radius=radius):
                cutout = self.make_cutout(piece, on_bend(45, z=20), self.drawn(bend_mark(35, radius)))
                self.pattern(cutout, (1, 25 * TURN), (2, 20 * TURN))
                self.assert_cut(cutout, [bend_mark(degrees, radius) for degrees in (10, 35, 55, 75)])

    def test_a_pattern_on_a_single_arc_and_past_its_drawn_ends(self):
        piece = self.bent([(300, 90, 0)])
        piece.OffsetA = piece.OffsetB = 300 * math.radians(10)
        self.doc.recompute()

        def place(degrees):
            angle = math.radians(degrees)
            return mark(300 * math.sin(angle), 300 - 300 * math.cos(angle), degrees)

        x, y = 300 * math.sin(math.pi / 4), 300 - 300 * math.cos(math.pi / 4)
        cutout = self.make_cutout(piece, (x, y, 20), self.drawn(place(45)))
        self.pattern(cutout, (1, 300 * math.radians(50)), (2, 300 * math.radians(25)))
        self.assert_cut(cutout, [place(degrees) for degrees in (-5, 45, 70, 95)])

    def test_forward_is_the_way_of_a_straight_profile(self):
        """Both paths are drawn from the origin along X: the same pattern makes the same cutouts on both."""
        for piece in (self.straight(400), self.bent(STEPS), self.bent([300, (100, 90, 0), 50])):
            with self.subTest(length=piece.Length.Value):
                cutout = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(50, 0)))
                self.pattern(cutout, (1, 20), (1, 35))
                self.assert_cut(cutout, [mark(x, 0) for x in (30, 50, 85)])

    def test_the_neutral_axis_is_that_of_the_centroid(self):
        """An angle has it away from its path."""
        piece = self.bent(STEPS, ANGLE)
        end = next(face for face in piece.Shape.Faces if face.BoundBox.XMax < 1e-6)
        neutral = 100 - end.CenterOfMass.y
        self.assertGreater(abs(neutral - 100), 1)
        sides = [face for face in piece.Shape.Faces if isinstance(face.Surface, Part.Plane) and self.in_the_bend(face)]
        side = max(sides, key=lambda face: face.Area)
        way, z = side.normalAt(0, 0), side.CenterOfMass.z
        radii = [math.hypot(vertex.X - 100, vertex.Y - 100) for vertex in side.Vertexes]
        radius = (min(radii) + max(radii)) / 2
        middle = on_bend(45, radius, z)
        cutout = self.make_cutout(piece, middle, self.drawn(bend_mark(20, radius, z, 0.4), way=way), way)
        self.pattern(cutout, forward=(2, 40))
        step = math.degrees(40 / neutral)
        self.assert_cut(cutout, [bend_mark(20 + step * k, radius, z, 0.4) for k in range(3)], way, 4.0)

    def in_the_bend(self, face):
        return abs(face.normalAt(0, 0).z) > 0.999 and face.BoundBox.XMin > 99 and face.BoundBox.YMax < 101

    def test_offsets_of_the_ends(self):
        """The runs at the ends are as long as the piece."""
        piece = self.bent(STEPS)
        piece.OffsetA, piece.OffsetB = 30, -20
        self.doc.recompute()
        end = self.make_cutout(piece, (200, 200, 20), self.drawn(mark(200, 260, 90)))
        self.assert_cut(self.pattern(end, forward=(2, 30)), [mark(200, y, 90) for y in (260, 290, 320)])
        start = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(80, 0)))
        self.assert_cut(self.pattern(start, (1, 45)), [mark(x, 0) for x in (35, 80)])
        self.assert_in_error(self.pattern(start, (1, 65)), PAST)

    def test_tilted(self):
        """In every way the plane of the bend may look."""
        for name, turn in TILTS.items():
            with self.subTest(name):
                place = App.Placement(App.Vector(30, -20, 50), turn)
                piece, way = self.bent(STEPS, SHARP, place), turn.multVec(Z)
                for on, outlines, pitch in (
                    ((50, 0, 20), [mark(x, 5) for x in (20, 50, 80)], 30),
                    (on_bend(45, z=20), [bend_mark(degrees, 105) for degrees in (20, 45, 70)], 25 * TURN),
                    ((200, 200, 20), [mark(205, y, 90) for y in (150, 200, 250)], 50),
                ):
                    outlines = [[place.multVec(point) for point in points] for points in outlines]
                    sketch = self.drawn(outlines[1], way=way)
                    cutout = self.make_cutout(piece, place.multVec(App.Vector(*on)), sketch, way)
                    self.assert_cut(self.pattern(cutout, (1, pitch), (1, pitch)), outlines, way)

    def test_a_sketch_in_another_run_than_the_picked_face(self):
        """Along the one the sketch is in: the other leg of a U, against the first one, and its bend."""
        u = self.bent([200, (30, 180, 0), 200])  # Its legs are at y = 0 and y = 60: end A is the end of the second one.
        first = (100, 0, 20)
        leg = self.make_cutout(u, first, self.drawn(mark(100, 60, 180)))
        self.assert_cut(self.pattern(leg, (1, 40), (1, 60)), [mark(x, 60, 180) for x in (140, 100, 40)])

        def turned(degrees):
            angle = math.radians(degrees)
            return mark(200 + 30 * math.sin(angle), 30 - 30 * math.cos(angle), degrees)

        bend = self.make_cutout(u, first, self.drawn(turned(90)))
        pitch = 30 * math.radians(50)
        self.assert_cut(self.pattern(bend, (1, pitch), (1, pitch)), [turned(degrees) for degrees in (40, 90, 140)])

    def test_the_side_of_a_leg_with_the_sketch_past_it(self):
        """The plane of the side does not go along the bend: a pattern has no way to go there, one cutout has."""
        piece = self.bent(STEPS)
        cutout = self.make_cutout(piece, (50, -20, 0), self.drawn(upright(115, 0, -20), way=-Y), -Y)
        for cut_type in ("Distance", "Through All"):
            cutout.CutType, cutout.ExtrusionLength = cut_type, 10
            self.doc.recompute()
            self.assertEqual(cutout.getStatusString(), "Valid")
            self.assertGreater(piece.Shape.Volume - cutout.Shape.Volume, 100)
        self.assert_in_error(self.pattern(cutout, (1, 80)), OFF_RUN)

    def test_shapes_in_more_than_one_run(self):
        """One cutout of them all, as drawn; a pattern has no one way to carry them."""
        piece = self.bent(STEPS)
        for outlines in ([mark(50, 0), mark(200, 200, 90)], [mark(60, 0), bend_mark(12)]):
            cutout = self.make_cutout(piece, (50, 0, 20), self.drawn(*outlines))
            self.assert_cut(cutout, outlines)
            self.assert_in_error(self.pattern(cutout, forward=(1, 20)), TWO_RUNS)
        both = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(30, 0), mark(60, 0)))
        self.assert_cut(self.pattern(both, forward=(1, 15)), [mark(x, 0) for x in (30, 60, 45, 75)])

    def test_over_a_hole_and_over_another_cutout(self):
        piece = self.bent(STEPS)
        hole = self.drill(piece, on_bend(45, z=20), (100, -20, 20), 20 * TURN, 20)
        cutout = self.make_cutout(hole, on_bend(45, z=20), self.drawn(bend_mark(45)))
        self.assert_cut(self.pattern(cutout, forward=(1, 25 * TURN)), [bend_mark(45), bend_mark(70)])
        over = self.make_cutout(cutout, (50, 0, 20), self.drawn(mark(30, 0)))
        self.assert_cut(self.pattern(over, forward=(1, 40)), [mark(30, 0), mark(70, 0)])
        after = self.drill(over, (200, 200, 20), (180, 300, 20), 40, 20)
        self.assert_holes(after, [(200, 260, 18.5)])
        hole.OffsetAlong = 25 * TURN
        self.doc.recompute()
        self.assert_cut(cutout, [bend_mark(45), bend_mark(70)])
        self.assert_cut(over, [mark(30, 0), mark(70, 0)])

    def test_over_a_miter(self):
        """Its leg is as long as its corners: past the end of the path on one side, short of it on the other."""
        piece = self.miter(self.bent(STEPS), self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP))
        on = (200, 200, 20)
        cutout = self.make_cutout(piece, on, self.drawn(mark(190, 200, 90, size=0.5)))
        self.pattern(cutout, (1, 80), (2, 50))
        self.assert_cut(cutout, [mark(190, y, 90, size=0.5) for y in (120, 200, 250, 300)])
        # Past the path of the leg, at its longer side.
        self.assertEqual(self.pattern(cutout, forward=(1, 118)).getStatusString(), "Valid")
        self.assert_in_error(self.pattern(cutout, forward=(2, 61)), PAST)
        self.assertAlmostEqual(cutout.Length.Value, piece.Length.Value, 6)

    def test_over_an_extend_cut(self):
        """The leg to end A goes up to the target, shorter or longer than its path; the other leg and the bend are as
        they were. A copy past the target is an error, and the cutouts follow the target."""
        piece = self.bent(STEPS)
        target = self.doc.addObject("Part::Feature", "Wall")
        plane = Part.makePlane(300, 300, App.Vector(50, 0, -150), Y)  # Square to the leg, at y = 0.
        target.Shape = plane

        def move(y):
            target.Placement.Base.y = y
            self.doc.recompute()

        move(260)
        trim = make_extend_cut_profile(piece, (target, "Face1"))
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        self.assertAlmostEqual(trim.Shape.BoundBox.YMax, 260, 5)
        leg = self.make_cutout(trim, (200, 180, 20), self.drawn(mark(200, 150, 90)))
        self.pattern(leg, forward=(2, 40))
        bend = self.make_cutout(trim, on_bend(45, z=20), self.drawn(bend_mark(30)))
        self.pattern(bend, forward=(1, 25 * TURN))
        tip = self.drill(trim, (200, 180, 20), (180, 260, 20), 30, 20)
        for y in (260, 340, 260):
            with self.subTest(y=y):
                move(y)
                self.assertAlmostEqual(trim.Shape.BoundBox.YMax, y, 5)
                self.assert_cut(leg, [mark(200, along, 90) for along in (150, 190, 230)])
                self.assert_cut(bend, [bend_mark(30), bend_mark(55)])
                self.assert_holes(tip, [(200, y - 30, 18.5)])
                for cut in (leg, bend, tip):
                    self.assertAlmostEqual(cut.Length.Value, trim.Length.Value, 6)
        move(220)
        self.assert_in_error(leg, PAST)
        self.assert_cut(bend, [bend_mark(30), bend_mark(55)])
        self.assert_holes(tip, [(200, 190, 18.5)])

    def test_the_lists_tell_the_oblique_cut_under_it(self):
        """The angles, the mark of the ends and the ID are those of the trim, not of the profile (#258)."""
        cutouts = []
        for sign in (1, -1):
            for tool in ("Extend Cut", "End Miter"):
                bent = self.bent(STEPS)
                end = App.Vector(200, 300, 0)
                if tool == "Extend Cut":
                    wall = self.doc.addObject("Part::Feature", "Wall")
                    wall.Shape = Part.makePlane(300, 300, App.Vector(), App.Vector(sign, 1, 0))
                    wall.Placement.Base = end - wall.Shape.CenterOfMass
                    trim = make_extend_cut_profile(bent, (wall, "Face1"))
                    self.doc.recompute()
                else:
                    trim = self.miter(bent, self.bar(end, end + X * sign * 300, SHARP))
                self.assertEqual(trim.getStatusString(), "Valid")
                sketch = self.make_attached(trim, (200, 200, 20), mark(200, 200, 90))
                cutout = self.make_cutout(trim, (200, 200, 20), sketch)
                self.assert_cut(cutout, [mark(200, 200, 90)])
                self.assertEqual(cut_ends(cutout), cut_ends(trim))
                self.assertEqual(cut_ends(cutout)[:2], ("45.0 <40", "0.0"), (tool, sign))
                self.assertAlmostEqual(cutout.Length.Value, trim.Length.Value, 6)
                cutouts.append(cutout)
        ids = self.number(*cutouts)
        self.assertEqual([[a == b for b in ids] for a in ids], [[i // 2 == j // 2 for j in range(4)] for i in range(4)])

    def test_save_and_reopen(self):
        piece = self.bent(STEPS)
        sketch = self.make_attached(piece, on_bend(45, z=20), bend_mark(30, 105))
        cutout = self.make_cutout(piece, on_bend(45, z=20), sketch)
        outlines = [bend_mark(degrees, 105) for degrees in (30, 55)]
        self.assert_cut(self.pattern(cutout, forward=(1, 25 * TURN)), outlines)
        folder = tempfile.mkdtemp(prefix="bent_cutouts_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "cutouts.FCStd")
        self.doc.saveCopy(path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        opened = doc.getObject(cutout.Name)
        self.assert_cut(opened, outlines)
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        self.assert_cut(opened, outlines)
        self.assertAlmostEqual(opened.Length.Value, piece.Length.Value, 6)

    def test_a_file_saved_with_the_names_freecad_gave(self):
        """Before, the faces of a bent piece had names of FreeCAD, not their order: what was on a face is on the same one
        in the file opened now, recomputed too."""
        outlines = {
            (50, 0, 20): [mark(50, 0), mark(75, 0)],
            on_bend(45, z=20): [bend_mark(30), bend_mark(30 + 25 / TURN)],
            (200, 200, 20): [mark(200, 180, 90), mark(200, 205, 90)],
        }
        with mock.patch("freecad.maxproframe.profile._by_order", lambda solid: solid):
            piece, cutouts, holes = self.bent(STEPS), {}, {}
            for on, (outline, _) in outlines.items():
                cutout = self.make_cutout(piece, on, self.make_attached(piece, on, outline))
                self.assert_cut(self.pattern(cutout, forward=(1, 25)), outlines[on])
                cutouts[cutout.Name] = outlines[on]
            for on, vertex, place in (
                ((50, 0, 20), (0, -20, 20), (30, 0, 18.5)),
                ((200, 200, 20), (180, 300, 20), (200, 270, 18.5)),
            ):
                holes[self.drill(piece, on, vertex, 30, 20).Name] = place
            folder = tempfile.mkdtemp(prefix="bent_names_")
            self.addCleanup(shutil.rmtree, folder, True)
            path = os.path.join(folder, "names.FCStd")
            self.doc.saveCopy(path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        for step in ("opened", "recomputed", "recomputed again"):
            if step != "opened":
                for obj in doc.Objects:
                    obj.touch()
                doc.recompute()
            for name, expected in cutouts.items():
                with self.subTest(step, cutout=name):
                    self.assert_cut(doc.getObject(name), expected)
            for name, place in holes.items():
                with self.subTest(step, hole=name):
                    self.assert_holes(doc.getObject(name), [place])


class TestTurnTo(unittest.TestCase):
    def test_directions_that_are_the_same_but_for_the_rounding(self):
        """FreeCAD's own Rotation is not a number for some of them."""
        for seed in range(200):
            first = App.Vector(math.sin(seed), math.cos(3 * seed), math.sin(7 * seed + 1)).normalize()
            aside = first.cross(App.Vector(1, 2, 3)).normalize()
            for off in (0, 1e-16, 1e-12, 1e-9, 1e-7, 1e-3, 1):
                for sign in (1, -1):
                    other = ((first + aside * off) * sign).normalize()
                    turned = extruded_cutout.turn_to(first, other).multVec(first)
                    self.assertLess((turned - other).Length, 1e-7, (seed, off, sign))


class TestDepth(BentCutoutCase):
    def test_every_cut_type_with_another_leg_behind(self):
        """Through All goes through its own leg and never into the other one."""
        u = self.bent([200, (30, 180, 0), 200])
        for way, near, far in ((-Y, -20, 17), (Y, 80, 43)):
            sketch = self.drawn(upright(70, 0, near), way=way)
            cutout = self.make_cutout(u, (100, near, 0), sketch, way)
            self.pattern(cutout, forward=(1, 45))
            xs = (70, 115) if near == -20 else (70, 25)  # Toward end A, at the end of the leg at y = 60.
            walls = [upright(x, 0, near) for x in xs]
            self.assert_cut(cutout, walls, way)
            cutout.CutType, cutout.ExtrusionLength = "Distance", 2
            self.doc.recompute()
            self.assert_cut(cutout, walls, way, 2)
            cutout.CutType = "Through All"
            self.doc.recompute()
            both = walls + [upright(x, 0, far) for x in xs]
            self.assert_cut(cutout, both, way)
            sketch.Placement.Base.y += 7 * way.y  # Off the face, square to it.
            self.doc.recompute()
            self.assert_cut(cutout, both, way)
            sketch.Placement.Base.y -= 100 * way.y  # Past its leg: nothing of it is ahead.
            self.doc.recompute()
            self.assert_in_error(cutout, NOTHING.format(u.Label))

    def test_through_the_bend_with_a_leg_behind(self):
        """A quarter turn, 200 along Y, back over it at z = 80 or under it at z = -80, and past the bend."""
        for roll in (90, -90):
            with self.subTest(roll=roll):
                piece = self.bent([(100, 90, 0), 200, (40, 180, roll), 300])
                up = 1 if piece.Shape.BoundBox.ZMin > -30 else -1  # Where the leg behind is.

                def at(degrees, z):
                    angle = math.radians(degrees)
                    return mark(100 * math.sin(angle), 100 - 100 * math.cos(angle), degrees, z)

                way = Z * -up
                on = (100 * math.sin(1), 100 - 100 * math.cos(1), -20 * up)
                cutout = self.make_cutout(piece, on, self.drawn(at(40, -20 * up), way=way), way, CutType="Through All")
                self.pattern(cutout, forward=(1, 40 * TURN))
                self.assert_cut(cutout, [at(degrees, z * up) for degrees in (40, 80) for z in (-20, 17)], way)


class TestPastTheEnd(BentCutoutCase):
    def test_a_copy_past_the_end_of_its_run(self):
        """The middle of a copy may be at the very end; past it, it is an error. The sketch is where it was drawn."""
        piece = self.bent(STEPS)
        middle = Part.Face(Part.makePolygon([*mark(0, 0), mark(0, 0)[0]])).CenterOfMass.x
        for on, outline, room in (
            ((50, 0, 20), mark(20, 0), 80 - middle),
            ((200, 200, 20), mark(200, 220, 90), 80 - middle),
        ):
            with self.subTest(on=on):
                cutout = self.make_cutout(piece, on, self.drawn(outline), CutType="Distance", ExtrusionLength=3)
                before = self.pattern(cutout, forward=(1, room - 1e-3)).Shape.Volume
                self.assertEqual(cutout.getStatusString(), "Valid")
                self.assertGreater(piece.Shape.Volume - before, 300)
                for count, pitch in ((1, room + 1e-3), (2, room / 2 + 1), (1, 1000)):
                    self.assert_in_error(self.pattern(cutout, forward=(count, pitch)), PAST)
                self.assertEqual(self.pattern(cutout).getStatusString(), "Valid")
        bend = self.make_cutout(piece, on_bend(45, z=20), self.drawn(bend_mark(30)))
        self.assertEqual(self.pattern(bend, (1, 29 * TURN), (1, 59 * TURN)).getStatusString(), "Valid")
        for backward, forward in (((1, 31 * TURN), (0, 5)), ((0, 5), (1, 61 * TURN))):
            self.assert_in_error(self.pattern(bend, backward, forward), PAST)

    def test_a_straight_bar_takes_it_as_before(self):
        bar = self.straight(300)
        cutout = self.make_cutout(bar, (150, 0, 20), self.drawn(mark(200, 0)))
        self.assert_cut(self.pattern(cutout, forward=(2, 70)), [mark(200, 0), mark(270, 0)])


class TestFollows(BentCutoutCase):
    """The sketch the tool makes is attached to its face: it stays on it, and the cutout goes with it."""

    def reshape(self, piece, steps):
        """Draw the path of ``piece`` again along ``steps``."""
        edges = self.route(steps).Shape.Edges
        # Drawn there: a copy of the edges would bring the names they have in the other object.
        drawn = [edge.Curve.toShape(edge.FirstParameter, edge.LastParameter) for edge in edges]
        piece.Target[0].Shape = Part.Wire(drawn)
        self.doc.recompute()

    def test_another_path_object(self):
        """The sketch stays with the path it was made on: never cut from there on the piece that follows another one."""
        piece = self.bent(STEPS)
        old = (piece.Target, piece.AttachmentSupport)
        cutout = self.make_cutout(piece, (50, 0, 20), self.make_attached(piece, (50, 0, 20), mark(50, 0)))
        self.move(piece, [90, (100, 90, 0), 200])
        self.assertEqual(piece.getStatusString(), "Valid")
        self.assert_in_error(cutout, OTHER_PATH.format(piece.Label))
        piece.Target, piece.AttachmentSupport = old
        self.doc.recompute()
        self.assert_cut(cutout, [mark(50, 0)])

    def test_the_path_when_it_changes(self):
        """It keeps its place from the end of the bend, and turns with it; also on a hole."""
        piece = self.bent(STEPS)
        hole = self.drill(piece, (50, 0, 20), (0, -20, 20), 15, 20)
        for body in (piece, hole):
            cutouts = {}
            for name, on, outline in (
                ("leg", (50, 0, 20), mark(50, 0)),
                ("bend", on_bend(45, z=20), bend_mark(70)),
                ("last", (200, 200, 20), mark(200, 160, 90)),
            ):
                cutout = self.make_cutout(body, on, self.make_attached(body, on, outline))
                cutouts[name] = self.pattern(cutout, forward=(1, 25))
            for x, radius, degrees, y in (
                (100, 100, 90, 200),
                (100, 150, 90, 200),
                (130, 150, 90, 260),
                (100, 100, 60, 200),
                (100, 100, 90, 200),
            ):
                with self.subTest(body=body.Name, x=x, radius=radius, degrees=degrees, y=y):
                    self.reshape(piece, [x, (radius, degrees, 0), y])
                    heading = App.Rotation(Z, degrees - 90)

                    def moved(outline, corner, now, heading=heading):
                        return [now + heading.multVec(point - App.Vector(*corner)) for point in outline]

                    end = App.Vector(*on_bend(degrees)) - App.Vector(100, 100, 18.5)  # From the center, for 100.
                    end = App.Vector(x, radius, 0) + end * (radius / 100)
                    self.assert_cut(cutouts["leg"], [mark(x - 50, 0), mark(x - 25, 0)])
                    last = [mark(200, along, 90) for along in (160, 185)]
                    self.assert_cut(cutouts["last"], [moved(it, (200, 100, 0), end) for it in last])
                    bend = moved(bend_mark(70), (200, 100, 0), end)
                    turn = App.Rotation(Z, math.degrees(25 / radius))
                    turn = App.Placement(App.Vector(), turn, App.Vector(x, radius, 0))
                    self.assert_cut(cutouts["bend"], [bend, [turn.multVec(point) for point in bend]])

    def test_a_straight_bar_that_is_bent_and_back(self):
        """Its pattern goes round the arc; over several edges it waits for a check."""
        bar = self.straight(400)
        cutout = self.make_cutout(bar, (200, 0, 20), self.drawn(mark(50, 0)))
        self.assert_cut(self.pattern(cutout, forward=(1, 30)), [mark(50, 0), mark(80, 0)])
        self.move(bar, [(300, 90, 0)])
        turn = App.Placement(App.Vector(), App.Rotation(Z, math.degrees(30 / 300)), App.Vector(0, 300, 0))
        self.assert_cut(cutout, [mark(50, 0), [turn.multVec(point) for point in mark(50, 0)]])
        self.move(bar, STEPS)
        self.assert_in_error(cutout, OTHER_RUNS.format(bar.Label))
        self.move(bar, [400])
        self.assert_cut(cutout, [mark(50, 0), mark(80, 0)])

    def test_other_runs(self):
        """With edges added or taken away, before its run or after it, the names of the faces may stand for others: never
        on another one and Valid. It is right again with the path it was placed on."""
        piece = self.bent(STEPS)
        own = piece.Target, piece.AttachmentSupport
        cutouts = {}
        for on, outline in (((50, 0, 20), mark(50, 0)), ((200, 200, 20), mark(200, 200, 90))):
            cutouts[self.make_cutout(piece, on, self.make_attached(piece, on, outline))] = outline
        drawn = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(30, 0)))
        cutouts[drawn] = mark(30, 0)
        more = [*STEPS, (100, 90, 0), 200]
        for steps in ([400], [(300, 90, 0)], more, [*more, (100, 90, 0), 200], STEPS[:2], STEPS[1:]):
            with self.subTest(steps=steps):
                self.move(piece, steps)
                self.assertEqual(piece.getStatusString(), "Valid")
                recompute_frame_objects(doc=self.doc)  # Also those FreeCAD leaves, with their sketch in error.
                for cutout in cutouts:
                    self.assertIn("Invalid", cutout.State)
                self.assertIn(OTHER_RUNS.format(piece.Label), drawn.getStatusString())
        piece.Target, piece.AttachmentSupport = own
        self.doc.recompute()
        for cutout, outline in cutouts.items():
            self.assert_cut(cutout, [outline])

    def on_each_side(self, piece, every=1):
        """{cutout: (volume, center) of what it takes off} of a cutout on each flat side (or one of ``every`` so many) of ``piece``, 3 mm round in the
        middle of its run, its sketch as the tool makes it."""
        path, cutouts = bent_path(piece), []
        faces = [(i, face) for i, face in enumerate(piece.Shape.Faces, 1) if face.Area >= 900 and bent_side(path, face)]
        for index, face in faces[::every]:
            run = path.locate_face(face).stretch
            sketch = make_cutout_sketch(piece, f"Face{index}")
            self.doc.recompute()
            middle = sketch.Placement.inverse().multVec(run.place(path.lay_face(run, face).CenterOfMass))
            self.assertAlmostEqual(middle.z, 0, 5)
            sketch.addGeometry(Part.Circle(App.Vector(middle.x, middle.y, 0), Z, 3), False)
            cutouts.append(make_extruded_cutout(sketch, (piece, f"Face{index}")))
            cutouts[-1].CutType = "One wall"
        self.doc.recompute()
        self.assertGreater(len(cutouts) * every, 5)
        return {cutout: self.taken(cutout) for cutout in cutouts}

    def assert_in_place(self, cutouts):
        for cutout, (volume, center) in cutouts.items():
            self.assertEqual(cutout.getStatusString(), "Valid", cutout.baseObject[1])
            now, at = self.taken(cutout)
            self.assertAlmostEqual(now, volume, 3)
            self.assertLess((at - center).Length, 1e-4)

    def test_bevels_set_after_it(self):
        """On each run, outside and on the inner side of a wall, and tilted: the cuts of the ends leave it where it was."""
        for steps, section, tilt in (
            ([100, (100, 90, 0), 200, (80, 90, 180), 150], SHARP, "flat"),
            (STEPS, ANGLE, "skew"),
        ):
            piece = self.bent(steps, section, App.Placement(App.Vector(30, -20, 50), TILTS[tilt]))
            cutouts = self.on_each_side(piece, 2)
            for bevels in (
                {"BevelACutY": 3},
                {"BevelACutY": 20},
                {"BevelBCutY": -25},
                {"BevelACutX": 30, "BevelBCutX": 15},
                {},
            ):
                with self.subTest(section=section["family"], bevels=bevels):
                    for name in ("BevelACutX", "BevelACutY", "BevelBCutX", "BevelBCutY"):
                        setattr(piece, name, bevels.get(name, 0))
                    self.doc.recompute()
                    self.assertEqual(piece.getStatusString(), "Valid")
                    self.assert_in_place(cutouts)

    def test_the_offsets_of_the_ends(self):
        piece = self.bent(STEPS)
        cutouts = self.on_each_side(piece)
        for offsets in ((30, 20), (-30, -20), (0, 0)):
            piece.OffsetA, piece.OffsetB = offsets
            self.doc.recompute()
            self.assert_in_place(cutouts)

    def test_over_a_miter_that_changes(self):
        """Mitered up to the other piece or not: its corners go elsewhere, the cutouts do not."""
        for section in (SHARP, ANGLE):
            miter = self.miter(
                self.bent(STEPS, section), self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP)
            )
            cutouts = self.on_each_side(miter)
            for extend in (False, True):
                with self.subTest(section=section["family"], extend=extend):
                    miter.MiterExtend = extend
                    self.doc.recompute()
                    self.assertEqual(miter.getStatusString(), "Valid")
                    self.assert_in_place(cutouts)

    def test_on_a_closed_path_that_grows(self):
        """A frame of 500 x 300 with corners of 50, its joint in the middle of the top, drawn 100 wider: each cutout goes
        with the corner next to it."""

        def frame(width):
            edges = [curve.toShape() for curve in FRAME]
            moved = [App.Vector(width - 500 if x > 250 else 0, 0, 0) for x in range(501)]
            points = [[edge.valueAt(at) for at in self.places_along(edge)] for edge in edges]
            points = [[point + moved[round(point.x)] for point in some] for some in points]
            return [
                (Part.makeLine(some[0], some[2]) if isinstance(edge.Curve, Part.Line) else Part.Arc(*some).toShape())
                for edge, some in zip(edges, points)
            ]

        piece = self.make(self.path(frame(500)), SHARP)
        far = 50 + 50 * math.sqrt(0.5)
        shift, cutouts = App.Vector(100, 0, 0), {}
        for x, y in ((150, 300), (350, 300), (0, 150), (500, 150), (250, 0)) + tuple(
            (x, y) for x in (100 - far, 400 + far) for y in (100 - far, 200 + far)
        ):
            outline = mark(x, y, size=0.5)
            cutouts[self.make_cutout(piece, (x, y, 20), self.make_attached(piece, (x, y, 20), outline))] = (x, outline)
        for cutout, (_, outline) in cutouts.items():
            self.assert_cut(cutout, [outline])
        piece.Target[0].Shape = Part.Wire(frame(600))
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")
        for cutout, (x, outline) in cutouts.items():
            with self.subTest(at=tuple(outline[0])):
                # In the middle of the bottom, with one corner or with the other.
                goes = self.taken(cutout)[1].x > 300 if x == 250 else x > 250
                self.assert_cut(cutout, [[point + shift for point in outline] if goes else outline])

    def places_along(self, edge):
        first, last = edge.FirstParameter, edge.LastParameter
        return first, (first + last) / 2, last

    def test_a_leg_cut_shorter_than_its_place(self):
        """The cutout does not go to the bend with the end of the leg: it cuts nothing, and says so."""
        piece = self.bent(STEPS)
        wall = self.doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makePlane(300, 300, App.Vector(50, 0, -150), Y)
        wall.Placement.Base.y = 280
        trim = make_extend_cut_profile(piece, (wall, "Face1"))
        self.doc.recompute()
        cutout = self.make_cutout(trim, (200, 200, 20), self.make_attached(trim, (200, 200, 20), mark(200, 240, 90)))
        self.assert_cut(cutout, [mark(200, 240, 90)])
        for y in (200, 130):
            wall.Placement.Base.y = y
            self.doc.recompute()
            self.assertEqual(trim.getStatusString(), "Valid")
            self.assert_in_error(cutout, NOTHING.format(trim.Label))
        wall.Placement.Base.y = 400
        self.doc.recompute()
        self.assert_cut(cutout, [mark(200, 240, 90)])

    def test_another_size_of_the_section(self):
        """The sketch goes with the path, and the cut starts at its face wherever the section has it."""
        piece = self.bent(STEPS)
        cutouts = {}
        for on, outline in (((50, 0, 20), mark(50, 0)), (on_bend(45, z=20), bend_mark(45))):
            cutouts[self.make_cutout(piece, on, self.make_attached(piece, on, outline))] = outline
        for size in (50, 30, 40):
            piece.ProfileHeight = piece.ProfileWidth = size
            self.doc.recompute()
            for cutout, outline in cutouts.items():
                top = [App.Vector(point.x, point.y, size / 2) for point in outline]
                self.assert_cut(cutout, [top])

    def test_the_section_moved_on_its_path(self):
        """The sketch goes with the path: never left where the section was, Valid. A sketch of the user goes by its own
        attachment, and one that is dimensioned to the outline of the face is right as it is: the panel keeps it."""
        piece = self.bent(STEPS)
        cutout = self.make_cutout(piece, (50, 0, 20), self.make_attached(piece, (50, 0, 20), mark(50, 0)))
        drawn = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(70, 0)))
        changes = {"OffsetX": 9, "OffsetY": 5, "RotationAngle": 90, "AnchorX": 0, "AnchorY": 0, "MirrorH": True}
        changes["MirrorV"] = True
        own = {name: getattr(piece, name) for name in changes}
        for name, value in changes.items():
            with self.subTest(name):
                setattr(piece, name, value)
                self.doc.recompute()
                self.assertEqual(piece.getStatusString(), "Valid")
                self.assert_in_error(cutout, SECTION.format(piece.Label))
                self.assertNotIn(SECTION.format(piece.Label), drawn.getStatusString())
                setattr(piece, name, own[name])
                self.doc.recompute()
                self.assert_cut(cutout, [mark(50, 0)])
        piece.OffsetX = 3
        self.doc.recompute()
        self.assert_in_error(cutout, SECTION.format(piece.Label))
        panel = CreateExtrudedCutoutTaskPanel(cutout)
        self.assertEqual(panel.form.warning_label.text(), "")
        self.assertTrue(panel.accept())
        self.assert_cut(cutout, [mark(50, 0)])
        self.assertIn("; 3/0/0/", cutout.PathRuns)

    def rounded(self, steps, turn, decimals):
        """The edges of the route of ``steps`` turned by ``turn``, drawn through points of so many ``decimals``."""
        edges = []
        for edge in self.route(steps, App.Placement(App.Vector(30, -20, 50), turn)).Shape.Edges:
            first, last = edge.FirstParameter, edge.LastParameter
            points = [edge.valueAt(at) for at in (first, (first + last) / 2, last)]
            points = [App.Vector(*(round(value, decimals) for value in point)) for point in points]
            straight = isinstance(edge.Curve, Part.Line)
            edges.append(Part.makeLine(points[0], points[2]) if straight else Part.Arc(*points).toShape())
        return edges

    def test_a_tilted_path_with_rounded_coordinates(self):
        """Of four decimals or three, as an imported one: right as made, once the path changes and with a bevel, cutouts
        and holes."""
        flat, space = [100, (100, 90, 0), 200, (80, 90, 180), 150], [140, (100, 70, 37), 180, (90, 50, -65), 130]
        third = App.Rotation(App.Vector(1, 0.2, 0.1), 130)
        for steps, section, wall, turn, decimals, changes in (
            (flat, SHARP, 3, TILTS["skew"], 4, ({1: (130, 70, 0)}, {2: 240, 3: (90, 90, 180)})),
            (flat, ANGLE, 4, third, 4, ({1: (100, 115, 0)},)),
            (space, ANGLE, 4, App.Rotation(), 3, ({1: (130, 70, 37)}, {0: 128, 2: 168})),
            (flat, SHARP, 3, third, 3, ({1: (100, 115, 0)}, {0: 88, 2: 188, 4: 138})),
        ):
            piece = self.make(self.path(self.rounded(steps, turn, decimals)), section)
            cutouts, holes = self.on_each_side(piece, 7), self.some_holes(piece)
            self.assertGreater(len(holes), 1)
            volumes = [9 * math.pi * wall] * len(holes)
            for change, bevel in (({}, -20), *((change, 0) for change in changes), ({}, 0)):
                with self.subTest(section=section["family"], decimals=decimals, change=change, bevel=bevel):
                    drawn = self.rounded([change.get(i, step) for i, step in enumerate(steps)], turn, decimals)
                    piece.Target[0].Shape, piece.BevelBCutY = Part.Wire(drawn), bevel
                    self.doc.recompute()
                    self.assertEqual(piece.getStatusString(), "Valid")
                    for cutout, (volume, _) in cutouts.items():
                        self.assertEqual(cutout.getStatusString(), "Valid", cutout.baseObject[1])
                        self.assertAlmostEqual(self.taken(cutout)[0], volume, 1)
                    for hole, volume in zip(holes, volumes):
                        where = hole.baseObject[1], hole.ReferenceVertex
                        self.assertEqual((hole.getStatusString(), hole.ReferenceWarning), ("Valid", ""), where)
                        self.assertAlmostEqual(piece.Shape.cut(hole.Shape).Volume, volume, 1, where)

    def some_holes(self, piece):
        path, holes = bent_path(piece), []
        faces = [(i, face) for i, face in enumerate(piece.Shape.Faces, 1) if face.Area >= 900 and bent_side(path, face)]
        for index, face in faces[1::7]:
            corner = face.Vertexes[0]
            name = next(f"Vertex{i}" for i, item in enumerate(piece.Shape.Vertexes, 1) if item.isSame(corner))
            hole = make_drill_hole((piece, f"Face{index}"), name)
            hole.OffsetAlong, hole.OffsetAcross, hole.Diameter = 45, 10, 6
            holes.append(hole)
        self.doc.recompute()
        return holes

    def test_a_bend_turned_the_other_way(self):
        """The sketch goes with its bend, to the other side of the plane: never cut there."""
        steps = [100, (100, 90, 0), 200, (80, 90, 180), 150]
        piece = self.bent(steps)
        cutouts = self.on_each_side(piece)
        steps[3] = (80, 90, 0)
        self.reshape(piece, steps)
        self.assertEqual(piece.getStatusString(), "Valid")
        path = bent_axis(piece)
        for cutout, (volume, _) in cutouts.items():
            if "Invalid" in cutout.State:
                self.assertIn("Cutout / Hole: ", cutout.getStatusString())
                continue
            now, at = self.taken(cutout)
            face = piece.Shape.getElement(cutout.baseObject[1][0])
            self.assertAlmostEqual(now, volume, 3)
            self.assertIs(path.locate(at).stretch, path.locate_face(face).stretch)

    def taken(self, cutout):
        """(volume, center) of what ``cutout`` takes off its base."""
        (off,) = cutout.baseObject[0].Shape.cut(cutout.Shape).Solids
        self.assertGreater(off.Volume, 50)
        return off.Volume, off.CenterOfMass

    def test_its_face_is_another_side(self):
        """Named by their order, the faces may be others: in error, not cut there; right again on its own."""
        piece = self.bent(STEPS)
        cutout = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(50, 0)))
        own = cutout.baseObject[1][0]
        for on in ((200, 200, 20), on_bend(45, z=20)):
            cutout.baseObject = (piece, [self.face_at(piece, on)])
            self.doc.recompute()
            self.assert_in_error(cutout, OTHER_FACE.format(piece.Label))
        cutout.baseObject = (piece, [own])
        self.doc.recompute()
        self.assert_cut(cutout, [mark(50, 0)])

    def test_a_sketch_off_the_piece(self):
        """A straight bar takes it, uncut, as before."""
        for piece, message in ((self.bent(STEPS), NOTHING), (self.straight(400), None)):
            sketch = self.drawn(mark(50, 0))
            cutout = self.make_cutout(piece, (50, 0, 20), sketch)
            for cut_type in ("One wall", "Distance", "Through All"):
                cutout.CutType = cut_type
                sketch.Placement.Base.y = -100
                self.doc.recompute()
                if message:
                    self.assert_in_error(cutout, message.format(piece.Label))
                else:
                    self.assertEqual(cutout.getStatusString(), "Valid")
                sketch.Placement.Base.y = -4
                self.doc.recompute()
                self.assertEqual(cutout.getStatusString(), "Valid")
        self.assertFalse(hasattr(cutout, "PathRuns"))

    def test_the_side_it_is_on_becomes_curved(self):
        """FreeCAD leaves the cutout Touched, on its old shape, while its attached sketch is in error; recomputed on
        its own it is in error too, and it is right again with the side flat (L44, L46)."""
        bar = self.straight(400)
        cutout = self.make_cutout(
            bar, (200, -20, 0), self.make_attached(bar, (200, -20, 0), upright(60, 0, -20), -Y), -Y
        )
        self.assert_cut(cutout, [upright(60, 0, -20)], -Y)
        self.move(bar, [(300, 90, 0)])
        self.assertEqual(bar.getStatusString(), "Valid")
        self.assertIn("Invalid", cutout.Sketch.State)
        self.assertIn("Touched", cutout.State)
        self.assertNotIn("Invalid", cutout.State)
        self.assertIn(cutout, recompute_frame_objects(doc=self.doc))
        self.assert_in_error(cutout, CURVED.format(cutout.baseObject[1][0], bar.Label))
        self.move(bar, [400])
        self.assert_cut(cutout, [upright(60, 0, -20)], -Y)

    def test_its_sketch_is_in_error(self):
        """Its outline is the one it had before: recomputed on its own, the cutout is not Valid on it (L44)."""
        piece = self.bent(STEPS)
        sketch = self.make_attached(piece, (50, 0, 20), mark(50, 0))
        cutout = self.make_cutout(piece, (50, 0, 20), sketch)
        support, face = sketch.AttachmentSupport, cutout.baseObject[1][0]
        sketch.AttachmentSupport = [(piece, face), (piece, "Vertex999")]
        self.doc.recompute()
        self.assertIn("Invalid", sketch.State)
        recompute_frame_objects(doc=self.doc)
        self.assert_in_error(cutout, BROKEN.format(sketch.Label))
        sketch.AttachmentSupport = support
        self.doc.recompute()
        self.assert_cut(cutout, [mark(50, 0)])


class TestRefused(BentCutoutCase):
    def test_curved_faces_and_ends(self):
        """Before anything is made: the sketch stays where it is, shown, and the piece too."""
        for steps in (STEPS, [(300, 90, 0)]):
            piece = self.bent(steps)
            part = self.doc.addObject("App::Part", "Part")
            part.addObject(piece)
            sketch = self.drawn(mark(50, 0))
            curved = [f"Face{i}" for i, f in enumerate(piece.Shape.Faces, 1) if not isinstance(f.Surface, Part.Plane)]
            end = self.face_at(piece, (0, -19, 0), -X)
            before = [obj.Name for obj in self.doc.Objects]
            for face, message in ((curved[0], CURVED), (end, ACROSS)):
                message = message.format(face, piece.Label)
                for call, args in (
                    (make_extruded_cutout, (sketch, (piece, face))),
                    (make_extruded_cutout, (None, (piece, [face]))),
                    (make_cutout_sketch, (piece, face)),
                ):
                    with self.assertRaises(ValueError) as caught:
                        call(*args)
                    self.assertEqual(str(caught.exception), message)
                self.assertEqual(face_at(piece, face), (piece, face, message))
            with self.assertRaises(ValueError):
                make_extruded_cutout(sketch, (piece, "Face99"))
            self.assertEqual([obj.Name for obj in self.doc.Objects], before)
            self.assertNotIn(sketch, part.Group)
            self.assertTrue(sketch.Visibility and piece.Visibility)

    def test_a_cutout_put_on_a_curved_face_or_an_end(self):
        """Without an outline nothing is cut, on any face."""
        piece = self.bent(STEPS)
        cutout = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(50, 0)))
        curved = next(f"Face{i}" for i, f in enumerate(piece.Shape.Faces, 1) if not isinstance(f.Surface, Part.Plane))
        end = self.face_at(piece, (0, -19, 0), -X)
        for face, message in ((curved, CURVED), (end, ACROSS)):
            cutout.baseObject = (piece, [face])
            for forward in ((0, 50), (1, 20)):
                self.assert_in_error(self.pattern(cutout, forward=forward), message.format(face, piece.Label))
        cutout.Sketch.deleteAllGeometry()
        self.doc.recompute()
        self.assertEqual(cutout.getStatusString(), "Valid")
        self.assertAlmostEqual(cutout.Shape.Volume, piece.Shape.Volume, 3)
        # Placed on no side yet: put on one, with something drawn, it is there.
        self.outline(cutout.Sketch, mark(50, 0))
        cutout.baseObject = (piece, [self.face_at(piece, (50, 0, 20))])
        self.assert_cut(self.pattern(cutout), [mark(50, 0)])

    def test_a_sketch_that_is_not_parallel_to_the_face(self):
        piece = self.bent(STEPS)
        sketch = self.drawn(mark(50, 0))
        cutout = self.make_cutout(piece, (50, 0, 20), sketch)
        self.assert_cut(cutout, [mark(50, 0)])
        sketch.Placement.Rotation = App.Rotation(X, 5)
        self.doc.recompute()
        self.assert_in_error(cutout, SLANTED.format(cutout.baseObject[1][0], piece.Label))

    def test_on_a_piece_in_error(self):
        piece = self.bent(STEPS)
        first = self.drill(piece, (50, 0, 20), (0, -20, 20), 30, 20)
        second = self.make_cutout(first, (50, 0, 20), self.drawn(mark(60, 0)))
        self.assert_cut(second, [mark(60, 0)])
        first.OffsetAlong = 130
        self.doc.recompute()
        recompute_frame_objects(doc=self.doc)
        self.assert_in_error(second, BROKEN.format(first.Label))
        before = [obj.Name for obj in self.doc.Objects]
        for call in (make_cutout_sketch, lambda obj, face: make_extruded_cutout(None, (obj, face))):
            with self.assertRaises(ValueError) as caught:
                call(first, second.baseObject[1][0])
            self.assertEqual(str(caught.exception), BROKEN.format(first.Label))
        self.assertEqual([obj.Name for obj in self.doc.Objects], before)
        first.OffsetAlong = 30
        self.doc.recompute()
        self.assert_cut(second, [mark(60, 0)])

    def test_a_link_to_a_bent_piece(self):
        link = self.doc.addObject("App::Link", "Copy")
        link.LinkedObject = piece = self.bent(STEPS)
        self.doc.recompute()
        before = [obj.Name for obj in self.doc.Objects]
        for call in (make_cutout_sketch, lambda obj, face: make_extruded_cutout(None, (obj, face))):
            with self.assertRaises(ValueError) as caught:
                call(link, self.face_at(piece, (50, 0, 20)))
            self.assertEqual(str(caught.exception), f"{piece.Label} {REFUSED}")
        self.assertEqual([obj.Name for obj in self.doc.Objects], before)


class TestPanel(PatternPanelFixture, BentCutoutCase):
    def pick(self, piece, on, outline, way=Z, preselected=False):
        """(sketch, cutout, panel) of the command run on the face of ``piece`` at ``on``, clicked or preselected, with
        ``outline`` drawn on its sketch, once it is closed."""
        self.close_dialog()
        face, before = self.face_at(piece, on, way), self.names()
        panel = self.run_command(*([(piece, face)] if preselected else []))
        if not preselected:
            self.click(piece, face)
        self.assertEqual((panel.face, self.message(panel)), ((piece, face), ""))
        self.assertTrue(panel.accept())
        sketch, cutout = self.created(before)
        Gui.Control.closeDialog()
        self.events()
        gui_doc = Gui.getDocument(self.doc.Name)
        self.assertEqual(gui_doc.getInEdit().Object, sketch)
        self.outline(sketch, outline)
        self.doc.recompute()
        gui_doc.resetEdit()
        self.events()
        return sketch, cutout, self.depth_panels[-1]

    def outline(self, *args):
        """That of BentCutoutCase, not the edge names of the fixture."""
        return BentCutoutCase.outline(self, *args)

    def test_a_click_and_a_preselection_on_each_flat_side(self):
        """As deep as the wall, in the steps of a straight bar; on a piece, a hole and a miter."""
        bent = self.bent(STEPS)
        hole = self.drill(self.bent(STEPS), (50, 0, 20), (0, -20, 20), 20, 20)
        miter = self.miter(self.bent(STEPS), self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP))
        for piece, on, outline, way in (
            (bent, (50, 0, 20), mark(60, 0), Z),
            (bent, on_bend(45, z=20), bend_mark(30), Z),
            (bent, (50, -20, 0), upright(50, 0, -20), -Y),
            (hole, on_bend(45, z=20), bend_mark(60), Z),
            (miter, (200, 200, 20), mark(200, 200, 90), Z),
        ):
            for preselected in (False, True):
                with self.subTest(piece=piece.Name, on=on, preselected=preselected):
                    _, cutout, panel = self.pick(piece, on, outline, way, preselected)
                    self.assertAlmostEqual(panel.form.spin_depth.value(), 3)
                    self.assertEqual(self.warning(panel), "")
                    self.assertTrue(panel.accept())
                    self.assert_cut(cutout, [outline], way)

    def test_a_pattern_and_its_warnings(self):
        """An outline over the end of the run warns, as past the end of a face; a middle past it is an error, told."""
        piece = self.bent(STEPS)
        for on, outline, copies, room in (
            ((50, 0, 20), mark(40, 0), lambda along: mark(40 + along, 0), 60),
            ((200, 200, 20), mark(200, 240, 90), lambda along: mark(200, 240 + along, 90), 60),
            (on_bend(45, z=20), bend_mark(56), lambda along: bend_mark(56 + along / TURN), 34 * TURN),
        ):
            with self.subTest(on=on):
                _, cutout, panel = self.pick(piece, on, outline)
                self.set_pattern(panel, (1, 20), (1, 25))
                self.assertEqual((self.warning(panel), panel.form.groupBox_pattern.title()), ("", "Pattern: 3 cutouts"))
                self.assert_cut(cutout, [copies(along) for along in (-20, 0, 25)])
                self.set_pattern(panel, forward=(1, room - 1))
                self.assertEqual(self.warning(panel), PAST_THE_FACE)
                self.assertEqual(cutout.getStatusString(), "Valid")
                self.set_pattern(panel, forward=(1, room + 5))
                self.assertIn(PAST, self.warning(panel))
                self.assertIn("Invalid", cutout.State)
                self.set_pattern(panel, forward=(1, 25))
                self.assertEqual(self.warning(panel), "")
                self.assertTrue(panel.accept())
                self.assert_cut(cutout, [copies(along) for along in (-20, 0, 25)])

    def test_the_extents_of_a_round_cutout_on_a_bend(self):
        """A circle of 10 mm at 100 from the center goes to asin(0.1) on each side."""
        piece = self.bent(STEPS)
        sketch = self.doc.addObject("Sketcher::SketchObject", "Round")
        x, y, _ = on_bend(30)
        sketch.Placement.Base.z = 20
        sketch.addGeometry(Part.Circle(App.Vector(x, y, 0), Z, 10), False)
        self.doc.recompute()
        face = self.face_at(piece, on_bend(45, z=20))
        self.select((piece, face), (sketch, ""))
        AddExtrudedCutoutCommandClass().Activated()
        panel = self.depth_panels[-1]
        reach = 100 * math.asin(0.1)
        for past, message in ((-0.02, ""), (0.02, PAST_THE_FACE)):
            self.set_pattern(panel, forward=(1, 60 * TURN - reach + past))
            self.assertEqual((self.warning(panel), panel.obj.getStatusString()), (message, "Valid"))
            self.set_pattern(panel, (1, 30 * TURN - reach + past), (0, 50))
            self.assertEqual((self.warning(panel), panel.obj.getStatusString()), (message, "Valid"))
        self.assertTrue(panel.accept())

    def test_edit_and_cancel(self):
        piece = self.bent(STEPS)
        _, cutout, panel = self.pick(piece, on_bend(45, z=20), bend_mark(30))
        self.set_pattern(panel, forward=(1, 50))
        self.assertTrue(panel.accept())
        outlines = [bend_mark(30), bend_mark(30 + 50 / TURN)]
        self.assert_cut(cutout, outlines)
        panel = self.edit_cutout(cutout)
        self.assertEqual(panel.form.groupBox_pattern.title(), "Pattern: 2 cutouts")
        self.set_pattern(panel, forward=(3, 26))
        self.assert_cut(cutout, [bend_mark(30 + 26 * k / TURN) for k in range(4)])
        self.assertTrue(panel.reject())
        self.assert_cut(cutout, outlines)
        panel = self.edit_cutout(cutout)
        self.set_pattern(panel, forward=(1, 35))
        self.assertTrue(panel.accept())
        self.assertEqual(self.doc.UndoCount, 1)
        self.assert_cut(cutout, [bend_mark(30), bend_mark(30 + 35 / TURN)])

    def test_the_panel_places_it_again(self):
        """With other straights and bends in the path: opened, it shows the cutout where it is now, and OK leaves it
        there; Cancel leaves it in error, as it was, with undo or without it."""
        for undo_mode in (1, 0):
            for bent_before in (True, False):
                with self.subTest(undo_mode=undo_mode, bent_before=bent_before):
                    piece = self.bent(STEPS) if bent_before else self.straight(400)
                    cutout = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(50, 0)))
                    self.move(piece, [*STEPS, (100, 90, 0), 200])
                    message = OTHER_RUNS.format(piece.Label)
                    self.assert_in_error(cutout, message)
                    before = getattr(cutout, "PathRuns", None)
                    # The names of the faces may have changed: the top of the leg it is over.
                    self.doc.UndoMode = undo_mode
                    self.addCleanup(setattr, self.doc, "UndoMode", 1)
                    panel = self.edit_cutout(cutout)
                    self.assertNotIn(message, self.warning(panel))
                    self.assertTrue(panel.reject())
                    self.assertEqual(getattr(cutout, "PathRuns", None), before)
                    self.assert_in_error(cutout, message)
                    self.doc.UndoMode = 1
                    cutout.baseObject = (piece, [self.face_at(piece, (50, 0, 20))])
                    self.doc.recompute()
                    self.assert_in_error(cutout, message)
                    panel = self.edit_cutout(cutout)
                    self.assertEqual(self.warning(panel), "")
                    self.assertTrue(panel.accept())
                    self.assert_cut(cutout, [mark(50, 0)])
                    self.assertEqual(cutout.PathRuns, "straight bend straight bend straight; -; 4 0 1 0 4 +")

    def test_refused_faces(self):
        """Clicked and preselected: why, and nothing is made; with a sketch too, no Undo step is left open."""
        for steps in (STEPS, [(300, 90, 0)]):
            piece = self.bent(steps)
            curved = next(
                f"Face{i}" for i, f in enumerate(piece.Shape.Faces, 1) if not isinstance(f.Surface, Part.Plane)
            )
            end = self.face_at(piece, (0, -19, 0), -X)
            sketch = self.drawn(mark(50, 0))
            before = self.names()
            for face, message in ((curved, CURVED), (end, ACROSS)):
                message = message.format(face, piece.Label)
                for items in ((), ((piece, face),)):
                    self.close_dialog()
                    panel = self.run_command(*items)
                    self.click(piece, face)
                    self.assertEqual((panel.face, self.message(panel)), (None, message))
                    self.assertFalse(panel.accept())
                self.close_dialog()
                self.select((piece, face), (sketch, ""))
                with self.assertRaises(FrameForgeException) as caught:
                    AddExtrudedCutoutCommandClass().Activated()
                self.assertEqual(str(caught.exception), message)
                self.assertFalse(self.doc.HasPendingTransaction)
            self.assertEqual(self.names(), before)

    def test_a_slanted_sketch_is_told(self):
        """Preselected with its face: the panel says why nothing is cut."""
        piece = self.bent(STEPS)
        sketch = self.drawn(mark(50, 0))
        sketch.Placement.Rotation = App.Rotation(X, 5)
        self.doc.recompute()
        face = self.face_at(piece, (50, 0, 20))
        self.select((piece, face), (sketch, ""))
        AddExtrudedCutoutCommandClass().Activated()
        self.assertIn(SLANTED.format(face, piece.Label), self.warning(self.depth_panels[-1]))


if __name__ == "__main__":
    unittest.main()
