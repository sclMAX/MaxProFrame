"""One bent piece over a tangent chain: probes of its verification (curved profiles T3a: S3, S4, S10, S11)."""

import math
import subprocess

import FreeCAD as App
import Part
import test_profile_chain as chains
from test_headless_import import REPO, run_in_freecadcmd

from freecad.maxproframe import profile_factory

X, Y, Z = chains.X, chains.Y, chains.Z


class ProbeCase(chains.ChainCase):
    def section(self, profile, point, ahead, up=Z, reach=60):
        """(area, across, up) of the section of ``profile`` at ``point`` of its path, seen along ``ahead``."""
        wires = [
            wire
            for wire in profile.Shape.slice(ahead, point.dot(ahead))
            if (wire.BoundBox.Center - point).Length < reach
        ]
        face = Part.makeFace(wires, "Part::FaceMakerBullseye")
        away = face.CenterOfMass - point
        return face.Area, away.dot(up.cross(ahead)), away.dot(up)

    def compound(self, curves):
        path = self.doc.addObject("Part::Feature", "Loose")
        path.Shape = Part.Compound([curve.toShape() for curve in curves])
        return path


class TestStations(ProbeCase):
    def test_the_section_is_the_same_all_along_with_unequal_offsets(self):
        """S4: at the middle of each straight and bend of an S, off its path."""
        profile = self.make(
            self.sketch(chains.S_SHAPE), chains.ANGLE, offset_x=15.0, offset_y=-7.0, rotation=30.0, mirror_h=True
        )
        profile.OffsetA, profile.OffsetB = -20.0, 35.0
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        half = math.sqrt(0.5)
        slanted = App.Vector(half, half, 0)
        stations = (
            (App.Vector(150, 0, 0), X),
            (App.Vector(300 + 100 * half, 100 - 100 * half, 0), slanted),
            (App.Vector(550 - 150 * half, 100 + 150 * half, 0), slanted),
            (App.Vector(600, 250, 0), X),
        )
        area = self.area(chains.ANGLE)
        first = self.section(profile, *stations[0])
        for point, ahead in stations:
            with self.subTest(point=point):
                found = self.section(profile, point, ahead)
                self.assertAlmostEqual(found[0] / area, 1, places=3)
                for value, expected in zip(found[1:], first[1:]):
                    self.assertAlmostEqual(value, expected, places=2)
        # Left of the way is inward of the first turn and outward of the second one.
        left = first[1]
        self.assert_one_solid(profile, 400 + 250 * chains.HALF_PI + 15, chains.ANGLE)
        for radius, expected in zip(profile.BendRadii, (150 + left, 100 - left)):
            self.assertAlmostEqual(radius, expected, places=2)


class TestReferences(ProbeCase):
    def test_a_wire_of_reversed_edges_is_the_same_piece(self):
        """S10: the orientation of an edge in its wire is not the sense of its curve."""
        shapes = [curve.toShape() for curve in chains.S_SHAPE]
        expected = self.make(self.path(shapes)).Shape
        path = self.doc.addObject("Part::Feature", "Reversed")
        path.Shape = Part.Wire(shapes).reversed()
        self.assertIn("Reversed", [edge.Orientation for edge in path.Shape.Edges])
        profile = self.make(path)
        self.assertAlmostEqual(profile.Shape.common(expected).Volume / expected.Volume, 1, places=6)

    def test_joints_rounded_to_a_millionth_are_one_piece(self):
        """S10: the rounding of FreeCAD's DXF import, 6 decimals."""
        path = self.compound(chains.BEND)
        edges = [edge.copy() for edge in path.Shape.Edges]
        edges[2].translate(App.Vector(1e-6, -1e-6, 0))
        path.Shape = Part.Compound(edges)
        self.assert_one_solid(self.make(path), chains.BEND_LENGTH)


class TestEdits(ProbeCase):
    def test_an_edge_out_of_the_piece_is_deleted(self):
        """S3: every edge of the piece gets another number and the piece stays as it was."""
        sketch = self.sketch((chains.line(-300, -300, -100, -300), *chains.BEND))
        (profile,) = profile_factory.make_profile([(sketch, ["Edge2", "Edge3", "Edge4"])], **chains.TUBE)
        self.doc.recompute()
        sketch.delGeometry(0)
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assertEqual(tuple(profile.Target[1]), ("Edge3", "Edge2", "Edge1"))
        self.assert_one_solid(profile, chains.BEND_LENGTH)

    def test_an_edge_made_construction_and_back(self):
        """S3: broken while the bend is construction geometry, whole again after."""
        sketch = self.sketch(chains.BEND)
        profile = self.make(sketch)
        sketch.toggleConstruction(1)
        self.doc.recompute()
        self.assertIn("Invalid", profile.State)
        self.assertIn(profile.Label, profile.getStatusString())
        sketch.toggleConstruction(1)
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assert_one_solid(profile, chains.BEND_LENGTH)

    def test_a_bend_too_tight_for_the_section_leaves_the_piece_as_it_was(self):
        """S4: the inner wall goes past the axis of the arc: refused by name, and nothing is written."""
        path = self.compound(chains.BEND)
        profile = self.make(path)

        def state():
            return profile.Length.Value, profile.ProfileLength, profile.ApproxWeight, profile.BendRadii

        before = state()
        tight = (chains.line(0, 0, 300, 0), chains.arc(300, 15, 15, -90, 0), chains.line(315, 15, 315, 300))
        path.Shape = Part.Compound([curve.toShape() for curve in tight])
        self.doc.recompute()
        self.assertIn("Invalid", profile.State)
        self.assertEqual(state(), before)
        self.assertIn(profile.Label, profile.getStatusString())

    def test_a_section_past_the_axis_of_the_bend_is_refused(self):
        """S4: moved 80 mm to the inside of a bend of 50, the bar would fold back over itself."""
        path = self.compound(
            (chains.line(0, 0, 300, 0), chains.arc(300, 50, 50, -90, 0), chains.line(350, 50, 350, 250))
        )
        for offset in (-71.0, -80.0):
            with self.subTest(offset=offset):
                (profile,) = profile_factory.make_profile([(path, [])], **chains.TUBE, offset_x=offset)
                self.doc.recompute()
                self.assertIn("Invalid", profile.State)
                self.assertIn(profile.Label, profile.getStatusString())

    def test_the_joint_of_a_closed_piece_moved_by_hand_is_no_wrong_solid(self):
        """S11: MapPathParameter places the section; the sweep starts in the middle of the edge."""
        profile = self.make(self.sketch(chains.FRAME))
        box = profile.Shape.BoundBox
        profile.MapPathParameter = 0.25
        self.doc.recompute()
        if "Invalid" not in profile.State:
            moved = profile.Shape.BoundBox
            for name in ("XMin", "XMax", "YMin", "YMax"):
                self.assertAlmostEqual(getattr(moved, name), getattr(box, name), places=3)


# An L 30 x 40 x 4 along three arcs and two straights in space, two of the arcs joined in different planes.
FUSE_SCRIPT = """
import json, math
import FreeCAD as App, Part, freecad
freecad.__path__.insert(0, {package!r})
from freecad.maxproframe.profile_factory import make_profile
V = App.Vector
def turned(point, center, axis, angle):
    return App.Rotation(V(*axis), math.degrees(angle)).multVec(point - center) + center
def arc(start, ahead, axis, radius, angle):
    center = V(*start) + V(*axis).cross(V(*ahead)) * radius
    middle, end = (turned(V(*start), center, axis, part) for part in (angle / 2, angle))
    return Part.Arc(V(*start), middle, end).toShape()
edges = [arc((0, 0, 0), (1, 0, 0), (0, 0, -1), 189.58153009974302, 0.705802949073206),
         arc((122.97114113915893, -45.29273981479807, 0), (0.7610909681393089, -0.6486451558570137, 0),
             (0.34521007462355824, 0.4050539305416537, -0.8466175746647092), 263.980293617785, 0.39857399724708226),
         Part.makeLine(V(189.58328804292861, -125.08064696860426, -11.012317104978933),
                       V(262.40763435368086, -251.53088266261125, -41.81662325437324)),
         arc((262.40763435368086, -251.53088266261125, -41.81662325437324),
             (0.48830383777065134, -0.8478776467543849, -0.2065498926475147),
             (0, 0.236686284908937, -0.971586127183795), 174.1842372151475, 1.1286844744754672),
         Part.makeLine(V(252.31410215979247, -432.2991753104878, -85.85324998161313),
                       V(252.31410215979247, -432.2991753104878, -85.85324998161313)
                       + V(-0.5798458061122191, -0.7915767092490472, -0.19283452623563105) * 243.22458139004112)]
doc = App.newDocument("Fuse")
path = doc.addObject("Part::Feature", "Path")
path.Shape = Part.Compound(edges)
(profile,) = make_profile([(path, [])], "Unequal Leg Angles", dims=dict(width=30.0, height=40.0, thickness=4.0),
                          offset_x=11.87, offset_y=7.43, rotation=90, alignment=(0, 0))
doc.recompute()
print("HEADLESS-RESULT " + json.dumps(dict(status=profile.getStatusString(), solids=len(profile.Shape.Solids),
                                           ratio=profile.Shape.Volume / (264 * profile.Length.Value))))
"""


class TestFuse(ProbeCase):
    def test_a_piece_in_space_ends_its_recompute(self):
        """S4: about one recompute in two of this piece never ended, so it is tried a few times."""
        for attempt in range(4):
            with self.subTest(attempt=attempt):
                try:
                    found = run_in_freecadcmd(FUSE_SCRIPT.format(package=str(REPO / "freecad")), timeout=25)
                except subprocess.TimeoutExpired:
                    self.fail("the recompute of the piece does not end")
                self.assertEqual((found["status"], found["solids"]), ("Valid", 1))
                self.assertAlmostEqual(found["ratio"], 1, places=4)
