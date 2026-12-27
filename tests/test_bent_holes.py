"""Drill Hole on the flat faces of a bent piece: its straight runs and the sides of its bends, measured along the neutral
axis (curved profiles T7b: S9, S4, S6). Where the holes are is told on the solid, against places worked out by hand."""

import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import Part
from test_bent_bevels import SHARP, TILTS
from test_bent_cut_list import SPACE
from test_bent_miters import MiterCase
from test_profile_chain import ANGLE

from freecad.maxproframe._utils import recompute_frame_objects
from freecad.maxproframe.drill_hole import make_drill_hole

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
# From the origin 100 along X, a quarter turn of radius 100 about (100, 100), 200 along Y: end A is in (200, 300). A tube
# of 40 x 40 x 3 goes along it: its top is at z = 20.
STEPS = [100, (100, 90, 0), 200]
WARNING = "The reference vertex changed: check the hole."
CURVED = "The face {} of {} is curved: on a bent piece, holes and cutouts go on the flat sides only."
ACROSS = "The face {} of {} goes across the bent piece, as its ends do: holes and cutouts go on the flat sides only."
PAST = "Drill Hole: a hole is past the end of its straight or bend: check the offsets and the pattern."
OTHER_RUNS = (
    "Drill Hole: the path of {} has other straights and bends now. Pick the face and the vertex of the hole again."
)
NOTHING = "Drill Hole: there is nothing of {} to drill there: pick the face and the vertex again."
BROKEN = "{} is in error."


def on_bend(degrees, radius=100, z=18.5):
    """The place ``degrees`` along the bend of STEPS from its leg along X, ``radius`` from its center."""
    angle = math.radians(degrees)
    return 100 + radius * math.sin(angle), 100 - radius * math.cos(angle), z


class BentHoleCase(MiterCase):
    def bent(self, steps, section=SHARP, *args, **kwargs):
        return super().bent(steps, section, *args, **kwargs)

    def straight(self, length, section=SHARP):
        return super().straight(length, section)

    def face_at(self, piece, point, way=Z):
        """Name of the flat face of ``piece`` that looks along ``way`` at ``point``."""
        point = Part.Vertex(App.Vector(*point))
        return next(
            f"Face{index}"
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane)
            and (face.normalAt(0, 0) - way).Length < 1e-6
            and face.distToShape(point)[0] < 1e-6
        )

    def vertex_at(self, piece, point):
        point = App.Vector(*point)
        return next(f"Vertex{i}" for i, item in enumerate(piece.Shape.Vertexes, 1) if item.Point.isEqual(point, 1e-5))

    def drill(self, piece, point, vertex, along=0.0, across=0.0, way=Z, **values):
        """A hole on the face of ``piece`` at ``point``, from its corner at ``vertex``."""
        hole = make_drill_hole((piece, self.face_at(piece, point, way)), self.vertex_at(piece, vertex))
        hole.OffsetAlong, hole.OffsetAcross = along, across
        for name, value in values.items():
            setattr(hole, name, value)
        self.doc.recompute()
        return hole

    def assert_holes(self, hole, points, way=Z, wall=3.0, warning=""):
        """What ``hole`` takes off its base is a round plug through a ``wall`` square to ``way`` around each of
        ``points``, and nothing else."""
        self.assertEqual(hole.getStatusString(), "Valid")
        self.assertEqual(hole.ReferenceWarning, warning)
        radius = hole.Diameter.Value / 2
        plugs = hole.baseObject[0].Shape.cut(hole.Shape).Solids
        self.assertEqual(len(plugs), len(points), [tuple(plug.CenterOfMass) for plug in plugs])
        for point in points:
            plug = min(plugs, key=lambda plug: plug.CenterOfMass.distanceToPoint(App.Vector(*point)))
            self.assertLess(plug.CenterOfMass.distanceToPoint(App.Vector(*point)), 1e-4, (plug.CenterOfMass, point))
            self.assertAlmostEqual(plug.Volume, math.pi * radius**2 * wall, places=3)
            (side,) = (face for face in plug.Faces if isinstance(face.Surface, Part.Cylinder))
            self.assertAlmostEqual(side.Surface.Radius, radius, places=6)
            self.assertLess(side.Surface.Axis.cross(way).Length, 1e-6)

    def assert_in_error(self, hole, message):
        self.assertIn("Invalid", hole.State)
        self.assertIn(message, hole.getStatusString())

    def move(self, piece, steps):
        """Move ``piece`` to a new path of ``steps``, attached at its last end as a profile on one edge is."""
        path = self.route(steps)
        names = [f"Edge{index}" for index in range(len(steps), 0, -1)]
        piece.Target = (path, names)
        piece.AttachmentSupport = [(path, names[0])]
        self.doc.recompute()


class TestPlaces(BentHoleCase):
    def test_on_the_straight_runs(self):
        """From each corner of the face, into it."""
        piece = self.bent(STEPS)
        for on, vertex, along, across, place in (
            ((50, 0, 20), (0, -20, 20), 30, 8, (30, -12)),
            ((50, 0, 20), (100, 20, 20), 25, 9, (75, 11)),
            ((200, 200, 20), (180, 300, 20), 40, 9, (189, 260)),
            ((200, 200, 20), (220, 100, 20), 0, 12, (208, 100)),
        ):
            with self.subTest(vertex=vertex):
                self.assert_holes(self.drill(piece, on, vertex, along, across), [(*place, 18.5)])
        side = self.drill(piece, (50, -20, 0), (0, -20, -20), 30, 10, -Y)
        self.assert_holes(side, [(30, -18.5, -10)], Y)

    def test_on_the_side_of_a_bend(self):
        """Along on the neutral axis, whatever side of the face it is measured from; across square to it."""
        piece = self.bent(STEPS)
        on = on_bend(45, z=20)
        for vertex, along, across, degrees, radius in (
            ((100, -20, 20), 30, 9, 30, 111),
            ((100, 20, 20), 30, 9, 30, 89),
            ((220, 100, 20), 20, 20, 70, 100),
            ((180, 100, 20), 90, 0, 0, 80),
        ):
            with self.subTest(vertex=vertex):
                hole = self.drill(piece, on, vertex, 100 * math.radians(along), across, Diameter=6)
                if across:
                    self.assert_holes(hole, [on_bend(degrees, radius)])
                else:  # Half of it is off the edge of the face.
                    self.assertEqual(hole.getStatusString(), "Valid")
        below = self.drill(piece, on_bend(45, z=-20), (100, -20, -20), 100 * math.radians(30), 9, -Z)
        self.assert_holes(below, [on_bend(30, 111, -18.5)])

    def test_centered(self):
        """In the middle of the face within its run; positive toward the end of the path, and to the same side."""
        piece = self.bent(STEPS)
        centered = {"CenterAlong": True, "CenterAcross": True}
        for on, vertex, place in (
            ((50, 0, 20), (0, -20, 20), (50 + 10, 5, 18.5)),
            (on_bend(45, z=20), (100, 20, 20), on_bend(45 + math.degrees(0.1), 95)),
            ((200, 200, 20), (220, 100, 20), (195, 200 + 10, 18.5)),
        ):
            with self.subTest(vertex=vertex):
                self.assert_holes(self.drill(piece, on, vertex, 10, 5, **centered), [place])

    def test_a_pattern_along_a_bend(self):
        piece = self.bent(STEPS)
        pitch = 100 * math.radians(20)
        pattern = {
            "AlongForwardCount": 2,
            "AlongForwardPitch": pitch,
            "AcrossForwardCount": 1,
            "AcrossForwardPitch": 18,
        }
        hole = self.drill(piece, on_bend(45, z=20), (100, -20, 20), pitch / 2, 11, **pattern)
        self.assert_holes(hole, [on_bend(degrees, radius) for degrees in (10, 30, 50) for radius in (109, 91)])
        self.assertAlmostEqual(hole.Length.Value, piece.Length.Value, places=6)

    def test_the_neutral_axis_is_that_of_the_centroid(self):
        """An angle has it away from its path: the pitch is an angle on that radius."""
        piece = self.bent(STEPS, ANGLE)
        end = next(face for face in piece.Shape.Faces if face.BoundBox.XMax < 1e-6)
        neutral = 100 - end.CenterOfMass.y
        self.assertGreater(abs(neutral - 100), 1)
        face = max(
            (f for f in piece.Shape.Faces if isinstance(f.Surface, Part.Plane) and self.in_the_bend(f)),
            key=lambda f: f.Area,
        )
        way = face.normalAt(0, 0)
        corner = min((v.Point for v in face.Vertexes), key=lambda p: (round(p.x, 3), p.y))
        self.assertAlmostEqual(corner.x, 100, 5)
        pattern = {"AlongForwardCount": 2, "AlongForwardPitch": 30, "Diameter": 4}
        hole = self.drill(piece, face.CenterOfMass, corner, 20, 6, way, **pattern)
        z = (corner - way * 2).z
        points = [on_bend(math.degrees(along / neutral), 100 - corner.y - 6, z) for along in (20, 50, 80)]
        self.assert_holes(hole, points, wall=4.0)

    def in_the_bend(self, face):
        return abs(face.normalAt(0, 0).z) > 0.999 and face.BoundBox.XMin > 99 and face.BoundBox.YMax < 101

    def test_on_a_single_arc_and_past_its_drawn_ends(self):
        """OffsetA and OffsetB make the arc longer: the corner of the face is where the piece ends."""
        for offset in (0, 10):
            with self.subTest(offset=offset):
                piece = self.bent([(300, 90, 0)])
                piece.OffsetA = piece.OffsetB = 300 * math.radians(offset)
                self.doc.recompute()

                def place(degrees, radius, z):
                    angle = math.radians(degrees)
                    return App.Vector(radius * math.sin(angle), 300 - radius * math.cos(angle), z)

                along = 300 * math.radians(15)
                for end, degrees in ((-offset, 15 - offset), (90 + offset, 75 + offset)):
                    hole = self.drill(piece, place(45, 300, 20), place(end, 320, 20), along, 12)
                    self.assert_holes(hole, [place(degrees, 308, 18.5)])

    def test_offsets_of_the_ends(self):
        piece = self.bent(STEPS)
        piece.OffsetA, piece.OffsetB = 30, -20
        self.doc.recompute()
        self.assert_holes(self.drill(piece, (200, 200, 20), (180, 330, 20), 10, 20), [(200, 320, 18.5)])
        self.assert_holes(self.drill(piece, (50, 0, 20), (20, 20, 20), 10, 20), [(30, 0, 18.5)])

    def test_tilted(self):
        """In every way the plane of the bend may look, and on a path out of one plane."""
        for name, turn in TILTS.items():
            with self.subTest(name):
                place = App.Placement(App.Vector(30, -20, 50), turn)
                piece, way = self.bent(STEPS, SHARP, place), turn.multVec(Z)
                for on, vertex, along, point in (
                    ((50, 0, 20), (0, -20, 20), 30, (30, -12, 18.5)),
                    (on_bend(45, z=20), (100, -20, 20), 100 * math.radians(30), on_bend(30, 112)),
                    ((200, 200, 20), (220, 100, 20), 40, (212, 140, 18.5)),
                ):
                    at, corner, middle = (place.multVec(App.Vector(*it)) for it in (on, vertex, point))
                    self.assert_holes(self.drill(piece, at, corner, along, 8, way), [middle], way)
        half = math.radians(22.5)
        piece = self.bent(SPACE)  # The second bend goes up about (y, z) = (250, 200).
        centered = {"CenterAlong": True, "CenterAcross": True}
        middle = App.Vector(218.5, 250 + 200 * math.sin(half), 200 - 200 * math.cos(half))
        hole = self.drill(piece, middle + X * 1.5, (220, 250, -20), way=X, **centered)
        self.assert_holes(hole, [middle], X)

    def test_over_another_hole(self):
        piece = self.bent(STEPS)
        first = self.drill(piece, on_bend(45, z=20), (100, -20, 20), 100 * math.radians(20), 20)
        second = self.drill(first, on_bend(45, z=20), (100, -20, 20), 100 * math.radians(60), 20)
        third = self.drill(second, (50, 0, 20), (0, -20, 20), 30, 20)
        self.assert_holes(first, [on_bend(20)])
        self.assert_holes(second, [on_bend(60)])
        self.assert_holes(third, [(30, 0, 18.5)])
        first.OffsetAlong = 100 * math.radians(35)
        self.doc.recompute()
        self.assert_holes(first, [on_bend(35)])
        self.assert_holes(second, [on_bend(60)])
        self.assert_holes(third, [(30, 0, 18.5)])

    def test_on_the_leg_of_a_miter(self):
        """The cut goes past the end of the path on one side of the leg and stays short of it on the other."""
        piece = self.miter(self.bent(STEPS), self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP))
        on = (200, 200, 20)
        self.assert_holes(self.drill(piece, on, (180, 320, 20), 30, 10), [(190, 290, 18.5)])
        self.assert_holes(self.drill(piece, on, (180, 320, 20), 14, 5, Diameter=4), [(185, 306, 18.5)])
        self.assert_holes(self.drill(piece, on, (220, 280, 20), 30, 10), [(210, 250, 18.5)])
        middle = self.drill(piece, on, (220, 280, 20), CenterAlong=True, CenterAcross=True)
        self.assert_holes(middle, [(200, 210, 18.5)])
        past = self.drill(piece, on, (180, 320, 20), -1, 10)
        self.assert_in_error(past, PAST)


class TestLength(BentHoleCase):
    def test_that_of_the_piece_with_its_cut_ends(self):
        """A bevel and a miter change the length to cut: a hole has that of its base, also in a file opened again."""
        plain = self.bent(STEPS)
        beveled = self.bent(STEPS)
        beveled.BevelACutY = 30
        self.doc.recompute()
        mitered = self.miter(plain, self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP))
        pairs = []
        for base in (beveled, mitered):
            self.assertGreater(abs(base.Length.Value - (300 + 50 * math.pi)), 1)
            hole = self.drill(base, (50, 0, 20), (0, -20, 20), 30, 20)
            self.assert_holes(hole, [(30, 0, 18.5)])
            self.assertAlmostEqual(hole.Length.Value, base.Length.Value, places=6)
            self.assertEqual([hole.CuttingAngleA, hole.CuttingAngleB], [base.CuttingAngleA, base.CuttingAngleB])
            pairs.append((hole.Name, base.Name, base.Length.Value))
        folder = tempfile.mkdtemp(prefix="bent_holes_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "holes.FCStd")
        self.doc.saveCopy(path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        for recompute in (False, True):
            if recompute:
                for name, _, _ in pairs:
                    doc.getObject(name).touch()
                doc.recompute()
            for name, base, length in pairs:
                with self.subTest(base=base, recompute=recompute):
                    hole = doc.getObject(name)
                    self.assertAlmostEqual(hole.Length.Value, length, places=6)
                    self.assertAlmostEqual(doc.getObject(base).Length.Value, length, places=6)
                    self.assert_holes(hole, [(30, 0, 18.5)])


class TestDepth(BentHoleCase):
    def test_through_all_goes_through_its_own_run_only(self):
        u = self.bent([200, (30, 180, 0), 200])  # Its legs are at y = 0 and y = 60.
        for way, near, far in ((-Y, -18.5, 18.5), (Y, 78.5, 41.5)):
            y = 1.5 * way.y + near
            hole = self.drill(u, (100, y, 0), (0, y, -20), 50, 20, way)
            self.assert_holes(hole, [(50, near, 0)], Y)
            hole.CutType = "Through All"
            self.doc.recompute()
            self.assert_holes(hole, [(50, near, 0), (50, far, 0)], Y)
            hole.CutType, hole.ExtrusionLength = "Distance", 10
            self.doc.recompute()
            self.assert_holes(hole, [(50, near, 0)], Y)

    def test_through_the_bend_with_a_leg_behind(self):
        """A quarter turn, 200 along Y, back over it at z = 80 or under it at z = -80, and past the bend."""
        for roll in (90, -90):
            with self.subTest(roll=roll):
                piece = self.bent([(100, 90, 0), 200, (40, 180, roll), 300])
                level = piece.Shape.BoundBox
                up = 1 if level.ZMin > -30 else -1  # Where the leg behind is.
                angle = math.radians(80)
                point = 100 * math.sin(angle), 100 - 100 * math.cos(angle)
                hole = self.drill(
                    piece, (*point, -20 * up), (0, -20, -20 * up), 100 * angle, 20, Z * -up, CutType="Through All"
                )
                self.assert_holes(hole, [(*point, 18.5), (*point, -18.5)])
                self.assertGreater(max(abs(level.ZMin), abs(level.ZMax)), 99)


class TestFollows(BentHoleCase):
    def test_what_is_before_and_after_its_run(self):
        """The hole stays at its place in its run, from the end its vertex is on."""
        piece = self.bent(STEPS)
        leg = self.drill(piece, (200, 200, 20), (220, 100, 20), 40, 12)
        tip = self.drill(piece, (200, 200, 20), (180, 300, 20), 40, 12)
        first = self.drill(piece, (50, 0, 20), (0, -20, 20), 30, 20)
        inner = self.drill(piece, (50, 0, 20), (100, -20, 20), 30, 20)
        bend = self.drill(piece, on_bend(45, z=20), (100, -20, 20), 50, 20)
        back = self.drill(piece, on_bend(45, z=20), (220, 100, 20), 50, 20)
        for radius, x, y in ((100, 100, 200), (150, 100, 200), (150, 160, 200), (80, 60, 260), (100, 100, 200)):
            with self.subTest(radius=radius, x=x, y=y):
                self.move(piece, [x, (radius, 90, 0), y])

                def turned(angle, radius=radius, x=x):
                    return x + radius * math.sin(angle), radius - radius * math.cos(angle), 18.5

                self.assert_holes(leg, [(x + radius + 8, radius + 40, 18.5)])
                self.assert_holes(tip, [(x + radius - 8, radius + y - 40, 18.5)])
                self.assert_holes(first, [(30, 0, 18.5)])
                self.assert_holes(inner, [(x - 30, 0, 18.5)])
                self.assert_holes(bend, [turned(50 / radius)])
                self.assert_holes(back, [turned(math.pi / 2 - 50 / radius)])

    def test_another_angle_of_the_bend(self):
        piece = self.bent(STEPS)
        bend = self.drill(piece, on_bend(45, z=20), (220, 100, 20), 50, 20)
        leg = self.drill(piece, (200, 200, 20), (220, 100, 20), 40, 20)
        self.move(piece, [100, (100, 60, 0), 200])
        self.assert_holes(bend, [on_bend(60 - math.degrees(0.5))])
        x, y, z = on_bend(60)
        self.assert_holes(leg, [(x + 40 * math.cos(math.radians(60)), y + 40 * math.sin(math.radians(60)), z)])

    def test_the_offsets_of_the_ends(self):
        piece = self.bent(STEPS)
        tip = self.drill(piece, (200, 200, 20), (180, 300, 20), 40, 20)
        leg = self.drill(piece, (200, 200, 20), (180, 100, 20), 40, 20)
        for offset in (50, -30):
            piece.OffsetA = offset
            self.doc.recompute()
            self.assert_holes(tip, [(200, 260 + offset, 18.5)])
            self.assert_holes(leg, [(200, 140, 18.5)])

    def test_a_straight_bar_that_is_bent_over_an_arc(self):
        bar = self.straight(400)  # From the origin to (400, 0, 0), its end A.
        end = self.drill(bar, (200, 0, 20), (400, -20, 20), 60, 8)
        start = self.drill(bar, (200, 0, 20), (0, -20, 20), 60, 8)
        side = self.drill(bar, (200, -20, 0), (0, -20, 20), 60, 20, -Y)
        self.assert_holes(end, [(340, -12, 18.5)])
        self.assert_holes(start, [(60, -12, 18.5)])
        self.assertFalse(hasattr(end, "ReferenceRun"))
        self.move(bar, [(300, 90, 0)])
        angle = 60 / 300
        self.assert_holes(end, [(312 * math.cos(angle), 300 - 312 * math.sin(angle), 18.5)])
        self.assert_holes(start, [(312 * math.sin(angle), 300 - 312 * math.cos(angle), 18.5)])
        self.assert_in_error(side, CURVED.format(side.baseObject[1][0].lstrip("?"), bar.Label))
        self.move(bar, [400])
        self.assert_holes(end, [(340, -12, 18.5)])
        self.assert_holes(start, [(60, -12, 18.5)])
        self.assert_holes(side, [(60, -18.5, 0)], Y)

    def test_a_straight_bar_that_becomes_a_chain(self):
        """Nothing tells which of its runs the hole goes on: never on one of them and Valid."""
        bar = self.straight(400)
        hole = self.drill(bar, (200, 0, 20), (400, -20, 20), 60, 8)
        self.move(bar, STEPS)
        self.assertEqual(bar.getStatusString(), "Valid")
        self.assert_in_error(hole, OTHER_RUNS.format(bar.Label))
        self.move(bar, [400])
        self.assert_holes(hole, [(340, -12, 18.5)])

    def test_other_runs(self):
        """With edges added or taken away, before its run or after it, the order of the runs says nothing: never
        somewhere else and Valid."""
        piece = self.bent(STEPS)
        leg = self.drill(piece, (50, 0, 20), (0, -20, 20), 30, 20)
        first = self.drill(piece, (200, 200, 20), (180, 300, 20), 40, 20)
        more = [*STEPS, (100, 90, 0), 200]
        for steps in ([400], [(300, 90, 0)], more, [*more, (100, 90, 0), 200], STEPS[:2], STEPS[1:]):
            with self.subTest(steps=steps):
                self.move(piece, steps)
                self.assertEqual(piece.getStatusString(), "Valid")
                for hole in (leg, first):
                    self.assert_in_error(hole, OTHER_RUNS.format(piece.Label))
        self.move(piece, STEPS)
        self.assert_holes(leg, [(30, 0, 18.5)])
        self.assert_holes(first, [(200, 260, 18.5)])

    def test_another_anchor(self):
        """The holes go with the section, and along the bend on the neutral axis it has now."""
        piece = self.bent(STEPS)
        leg = self.drill(piece, (50, 0, 20), (0, -20, 20), 30, 20)
        bend = self.drill(piece, on_bend(45, z=20), (100, -20, 20), 50, 20)
        for anchor, side in (("AnchorX", "Left"), ("AnchorY", "Bottom")):
            with self.subTest(anchor):
                setattr(piece, anchor, side)
                self.doc.recompute()
                box = next(face for face in piece.Shape.Faces if face.BoundBox.XMax < 1e-6).BoundBox
                y, z = box.Center.y, box.Center.z
                self.assertAlmostEqual(abs(y) + abs(z), 20 if anchor == "AnchorX" else 40, places=5)
                self.assert_holes(leg, [(30, y, z + 18.5)])
                self.assert_holes(bend, [on_bend(math.degrees(50 / (100 - y)), 100 - y, z + 18.5)])

    def test_the_corner_is_gone(self):
        """The hole keeps its place and warns, on a leg and on a bend; with its face gone from there it would drill
        nothing, and is in error."""
        piece = self.bent(STEPS)
        leg = self.drill(piece, (50, 0, 20), (0, -20, 20), 30, 20)
        bend = self.drill(piece, on_bend(45, z=20), (100, -20, 20), 50, 20)
        piece.ProfileWidth = 50
        self.doc.recompute()
        for hole in (leg, bend):
            self.assertEqual((hole.getStatusString(), hole.ReferenceWarning), ("Valid", WARNING))
        piece.ProfileHeight = 50
        self.doc.recompute()
        for hole in (leg, bend):
            self.assert_in_error(hole, NOTHING.format(piece.Label))
        piece.ProfileWidth = piece.ProfileHeight = 40
        self.doc.recompute()
        self.assert_holes(leg, [(30, 0, 18.5)])
        self.assert_holes(bend, [on_bend(math.degrees(0.5))])

    def test_bevels_set_after_it(self):
        """From each corner of a leg, at the end beveled and at its bend: only the corner the bevel moves takes its hole
        along, by as much; and back once the bevel is taken away."""
        piece = self.bent(STEPS)
        holes = []
        for on, corners in (
            ((200, 200, 20), ((180, 300), (220, 300), (180, 100), (220, 100))),
            ((50, 0, 20), ((0, -20), (0, 20), (100, -20), (100, 20))),
            (on_bend(45, z=20), ((100, -20), (180, 100))),
        ):
            for x, y in corners:
                hole = self.drill(piece, on, (x, y, 20), 40, 9)
                self.assertEqual(hole.getStatusString(), "Valid")
                holes.append((hole, (x, y), self.plug(hole)))
        slope = 20 * math.tan(math.radians(20))
        for name, end in (("BevelACutY", 300), ("BevelACutX", 300), ("BevelBCutY", 0)):
            for degrees in (20, 0):
                setattr(piece, name, degrees)
                self.doc.recompute()
                self.assertEqual(piece.getStatusString(), "Valid")
                for hole, corner, was in holes:
                    with self.subTest(bevel=name, degrees=degrees, corner=corner):
                        self.assertEqual((hole.getStatusString(), hole.ReferenceWarning), ("Valid", ""))
                        moved = self.plug(hole) - was
                        at_end = (corner[0] if end == 0 else corner[1]) == end
                        self.assertAlmostEqual(moved.Length, slope if degrees and at_end else 0, places=4)
                        went = self.tip(piece, corner, end) - App.Vector(*corner, 20) if at_end else App.Vector()
                        self.assertLess((moved - went).Length, 1e-4)

    def tip(self, piece, corner, end):
        """Where the corner of the top of ``piece`` at its ``end`` (300: that of the leg along Y, 0: along X) is now."""
        x, y = corner
        points = [vertex.Point for vertex in piece.Shape.Vertexes if abs(vertex.Z - 20) < 1e-3]
        if end:
            return max((point for point in points if abs(point.x - x) < 1e-3), key=lambda point: point.y)
        return min((point for point in points if abs(point.y - y) < 1e-3), key=lambda point: point.x)

    def plug(self, hole):
        (plug,) = hole.baseObject[0].Shape.cut(hole.Shape).Solids
        return plug.CenterOfMass


class TestRefused(BentHoleCase):
    def assert_refused(self, piece, face, vertex, message):
        before = [obj.Name for obj in self.doc.Objects]
        with self.assertRaises(ValueError) as caught:
            make_drill_hole((piece, face), vertex)
        self.assertIn(message, str(caught.exception))
        self.assertEqual([obj.Name for obj in self.doc.Objects], before)
        self.assertTrue(piece.Visibility)

    def test_curved_faces_and_ends(self):
        for steps in (STEPS, [(300, 90, 0)]):
            piece = self.bent(steps)
            curved = [f"Face{i}" for i, f in enumerate(piece.Shape.Faces, 1) if not isinstance(f.Surface, Part.Plane)]
            self.assertEqual(len(curved), 4)
            for face in curved:
                self.assert_refused(piece, face, "Vertex1", CURVED.format(face, piece.Label))
            end = self.face_at(piece, (0, -19, 0), -X)
            self.assert_refused(piece, end, self.vertex_at(piece, (0, -20, 20)), ACROSS.format(end, piece.Label))

    def test_a_vertex_of_another_run_or_leg(self):
        piece = self.bent([200, (30, 180, 0), 200])
        face = self.face_at(piece, (100, 0, 20))
        for point in ((0, 40, 20), (200, 80, 20)):
            vertex = self.vertex_at(piece, point)
            self.assert_refused(piece, face, vertex, f"Unknown vertex on the plane of {face} of {piece.Name}")
        on_leg = [self.vertex_at(piece, (x, y, 20)) for x in (0, 200) for y in (-20, 20)]
        with self.assertRaises(ValueError) as caught:
            make_drill_hole((piece, face), "Vertex1" if "Vertex1" not in on_leg else self.vertex_at(piece, (0, 40, 20)))
        listed = str(caught.exception).split("Valid: ")[1].split(", ")
        # The corners of the leg, and those of the hollow are at another level.
        self.assertEqual(sorted(listed), sorted(on_leg))

    def test_a_hole_past_the_end_of_its_run(self):
        """Its very end is still in it. A straight bar takes it while some of it is on the bar."""
        piece = self.bent(STEPS)
        leg = self.drill(piece, (50, 0, 20), (0, -20, 20), 100, 20)
        self.assert_holes(leg, [(100, 0, 18.5)])
        bend = self.drill(piece, on_bend(45, z=20), (100, -20, 20), 50 * math.pi, 20)
        self.assert_holes(bend, [(200, 100, 18.5)])
        for hole, length in ((leg, 100), (bend, 50 * math.pi)):
            hole.OffsetAlong = length + 0.01
            self.doc.recompute()
            self.assert_in_error(hole, PAST)
            hole.OffsetAlong = length - 60
            hole.AlongForwardCount, hole.AlongForwardPitch = 3, 25
            self.doc.recompute()
            self.assert_in_error(hole, PAST)
            hole.AlongForwardCount = 2
            self.doc.recompute()
            self.assertEqual(hole.getStatusString(), "Valid")
        bar = self.straight(300)
        past = self.drill(bar, (150, 0, 20), (0, -20, 20), 250, 20, AlongForwardCount=1, AlongForwardPitch=50)
        self.assertEqual(past.getStatusString(), "Valid")
        self.assertAlmostEqual(bar.Shape.Volume - past.Shape.Volume, math.pi * 25 * 3 * 1.5, places=3)
        past.AlongForwardPitch = 53
        self.doc.recompute()
        self.assertEqual(past.getStatusString(), "Valid")
        past.AlongForwardPitch = 80
        self.doc.recompute()
        self.assert_in_error(past, "Drill Hole: 1 of the 2 holes drill nothing")

    def test_on_a_piece_in_error(self):
        """Its shape is the one it had before: the hole is not Valid on it, nor is a new one made."""
        piece = self.bent(STEPS)
        first = self.drill(piece, (50, 0, 20), (0, -20, 20), 30, 20)
        second = self.drill(first, (50, 0, 20), (0, -20, 20), 70, 20)
        face, vertex = second.baseObject[1][0], second.ReferenceVertex
        first.OffsetAlong = 130
        self.doc.recompute()
        self.assert_in_error(first, PAST)
        recompute_frame_objects(doc=self.doc)
        self.assert_in_error(second, BROKEN.format(first.Label))
        with self.assertRaises(ValueError) as caught:
            make_drill_hole((first, face), vertex)
        self.assertEqual(str(caught.exception), BROKEN.format(first.Label))
        first.OffsetAlong = 30
        piece.OffsetB = -500  # Nothing is left of its last leg.
        self.doc.recompute()
        self.assertIn("Invalid", piece.State)
        recompute_frame_objects(doc=self.doc)
        self.assert_in_error(first, BROKEN.format(piece.Label))
        piece.OffsetB = 0
        self.doc.recompute()
        self.assert_holes(first, [(30, 0, 18.5)])
        self.assert_holes(second, [(70, 0, 18.5)])


if __name__ == "__main__":
    unittest.main()
