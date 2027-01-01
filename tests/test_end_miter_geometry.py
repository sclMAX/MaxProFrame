"""End Miter cuts follow the real position of each attached profile."""

import math
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import FreeCAD as App
import Part

from freecad.maxproframe import trimmed_profile
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.describe import describe
from freecad.maxproframe.profile import Profile
from freecad.maxproframe.trimmed_profile import TrimmedProfile

SIZE = 50.0
CENTER = dict(anchor_x=1, anchor_y=1)
LEFT = dict(anchor_x=0, anchor_y=1)
CHAINED = (((200, 0, 0), (0, 0, 0)), ((0, 0, 0), (0, 200, 0)))
START_START = (((0, 0, 0), (200, 0, 0)), ((0, 0, 0), (0, 200, 0)))


def polar(length, degrees):
    return (length * math.cos(math.radians(degrees)), length * math.sin(math.radians(degrees)), 0)


class MiterFixture(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("EndMiterGeometry")
        self.addCleanup(App.closeDocument, self.doc.Name)

    def make_sketch(self, *edges):
        sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        for a, b in edges:
            sketch.addGeometry(Part.LineSegment(App.Vector(*a), App.Vector(*b)))
        self.doc.recompute()
        return sketch

    def make_profile(self, sketch, edge, anchor_x=1, anchor_y=1, rotation=0.0, offset_x=0.0, extension=SIZE):
        obj = self.doc.addObject("Part::FeaturePython", "Profile")
        obj.addExtension("Part::AttachExtensionPython")
        obj.MapMode = "NormalToEdge"
        obj.AttachmentSupport = (sketch, edge)
        obj.MapPathParameter = 1
        Profile(
            obj,
            init_w=SIZE,
            init_h=SIZE,
            init_mt=2.0,
            init_ft=0.0,
            init_r1=0.0,
            init_r2=0.0,
            init_len=0.0,
            init_wg=1.0,
            init_unit_price=1.0,
            init_mf=False,
            init_anchor_x=anchor_x,
            init_anchor_y=anchor_y,
            material="Metal",
            fam="Square Hollow",
            size_name="50x50x2",
            bevels_combined=False,
            catalog_family="Square Hollow",
            link_sub=(sketch, (edge,)),
            init_rotation=rotation,
            init_offset_a=extension,
            init_offset_b=extension,
            init_offset_x=offset_x,
        )
        self.doc.recompute()
        self.assertEqual(obj.getStatusString(), "Valid")
        return obj

    def make_miter(self, body, boundary, **props):
        obj = self.doc.addObject("Part::FeaturePython", "Miter")
        TrimmedProfile(obj)
        obj.TrimmedBody = body
        obj.TrimmingBoundary = [(boundary, ("Edge1",))]
        obj.TrimmedProfileType = "End Miter"
        for key, value in props.items():
            setattr(obj, key, value)
        return obj

    def miter_pair(self, edges, first, second, **props):
        sketch = self.make_sketch(*edges)
        p1 = self.make_profile(sketch, "Edge1", **first)
        p2 = self.make_profile(sketch, "Edge2", **second)
        m1, m2 = self.make_miter(p1, p2, **props), self.make_miter(p2, p1, **props)
        self.doc.recompute()
        for obj in (m1, m2):
            self.assertEqual(obj.getStatusString(), "Valid")
            self.assertTrue(obj.Shape.isValid())
        return (p1, p2), (m1, m2)

    @staticmethod
    def axis(edge):
        a, b = (App.Vector(*p) for p in edge)
        return (b - a).normalize()

    @staticmethod
    def cut_face(shape, axis):
        # The miter face is the planar face, not parallel to the axis, nearest the corner.
        faces = [f for f in shape.Faces if isinstance(f.Surface, Part.Plane) and abs(f.normalAt(0, 0).dot(axis)) > 1e-6]
        return min(faces, key=lambda f: f.CenterOfMass.Length)

    def assert_perfect_joint(self, edges, m1, m2):
        f1 = self.cut_face(m1.Shape, self.axis(edges[0]))
        f2 = self.cut_face(m2.Shape, self.axis(edges[1]))
        self.assertAlmostEqual(m1.Shape.common(m2.Shape).Volume, 0.0, places=4)
        self.assertAlmostEqual(f1.Area, f2.Area, places=3)
        self.assertAlmostEqual(f1.common(f2).Area, f1.Area, places=3)


class TestEndMiterGeometry(MiterFixture):
    def test_start_start_edges_with_left_anchors_meet_face_to_face(self):
        _, (m1, m2) = self.miter_pair(START_START, LEFT, LEFT)
        self.assert_perfect_joint(START_START, m1, m2)

    def test_offset_on_one_profile_moves_the_miter_plane(self):
        _, (m1, m2) = self.miter_pair(CHAINED, dict(CENTER, offset_x=10.0), CENTER)
        self.assert_perfect_joint(CHAINED, m1, m2)

    def test_rotated_profile_with_same_anchor_meets_face_to_face(self):
        _, (m1, m2) = self.miter_pair(CHAINED, dict(LEFT, rotation=180.0), LEFT)
        self.assert_perfect_joint(CHAINED, m1, m2)

    def test_previous_perfect_joints_still_hold(self):
        cases = {
            "chained centered": (CHAINED, CENTER, CENTER),
            "chained left": (CHAINED, LEFT, LEFT),
            "start-start centered": (START_START, CENTER, CENTER),
            "same offsets": (CHAINED, dict(CENTER, offset_x=10.0), dict(CENTER, offset_x=10.0)),
            "60 degrees": ((((200, 0, 0), (0, 0, 0)), ((0, 0, 0), polar(200, 60))), CENTER, CENTER),
            "mixed anchors rotated corner": (((polar(200, 30), (0, 0, 0)), ((0, 0, 0), polar(200, 120))), LEFT, CENTER),
        }
        for name, (edges, first, second) in cases.items():
            with self.subTest(name):
                _, (m1, m2) = self.miter_pair(edges, first, second)
                self.assert_perfect_joint(edges, m1, m2)

    def miter_ends(self, obj):
        """{"A": [angle], "B": [angle]} of the miters describe() puts at each end of ``obj``."""
        ends = describe(obj)["ends"]
        return {end: [entry["angle"] for entry in ends[end] if entry["type"] == "miter"] for end in "AB"}

    def test_cutting_angles_report_the_miter_angle_at_its_end(self):
        # m1 meets the corner at the last point of its edge, m2 at the first: the miter is not always at end B.
        edges = (((200, 0, 0), (0, 0, 0)), ((0, 0, 0), polar(200, 60)))
        _, (m1, m2) = self.miter_pair(edges, CENTER, CENTER)
        seen = set()
        for obj in (m1, m2):
            with self.subTest(obj.Name):
                ends = self.miter_ends(obj)
                mitered = "A" if ends["A"] else "B"
                seen.add(mitered)
                self.assertEqual(ends[mitered], [60.0])
                angles = {"A": obj.CuttingAngleA, "B": obj.CuttingAngleB}
                self.assertEqual(angles[mitered], "@ 60.0")
                self.assertEqual(angles["B" if mitered == "A" else "A"], "0.0")
        self.assertEqual(seen, {"A", "B"})

    def test_cutting_angles_of_two_miters_follow_the_ends_not_the_boundaries(self):
        # A bar mitered at both ends with different angles, its boundaries listed B end first.
        sketch = self.make_sketch(((0, 0, 0), (400, 0, 0)), ((0, 0, 0), (0, 200, 0)), ((400, 0, 0), polar(200, 60)))
        bar, left, right = (self.make_profile(sketch, f"Edge{n}") for n in (1, 2, 3))
        for order in ((right, left), (left, right)):
            with self.subTest(first_boundary=order[0].Name):
                miter = self.make_miter(bar, order[0])
                miter.TrimmingBoundary = [(other, ("Edge1",)) for other in order]
                self.doc.recompute()
                self.assertEqual(miter.getStatusString(), "Valid")
                ends = self.miter_ends(miter)
                self.assertEqual(sorted(len(ends[end]) for end in "AB"), [1, 1])
                self.assertNotEqual(ends["A"], ends["B"])
                expected = tuple(f"@ {ends[end][0]:.1f}" for end in "AB")
                self.assertEqual((miter.CuttingAngleA, miter.CuttingAngleB), expected)
                self.doc.removeObject(miter.Name)

    def new_corner(self, **first):
        """A new End Miter of one of two pieces that meet at the origin, and that piece, along Y: a sketch numbers the
        edges that share a point its own way."""
        edges = (((0, 0, 0), (400, 0, 0)), ((0, 0, 0), (0, 400, 0)))
        sketch = self.make_sketch(*edges)
        one, other = self.make_profile(sketch, "Edge1", **first), self.make_profile(sketch, "Edge2")
        miter = make_end_miter_profile(one, [other], gap=1.0)
        self.doc.recompute()
        self.assertEqual(miter.getStatusString(), "Valid")
        return miter, one

    def assert_same_as_joined(self, miter):
        """``miter`` is the piece that joining a prism to each end gives, as End Miter made it before OneCut."""
        new, ends = miter.Shape.copy(), (miter.Length.Value, miter.CuttingAngleA, miter.CuttingAngleB)
        miter.OneCut = False
        with patch.object(TrimmedProfile, "_longer_body", side_effect=AssertionError("made longer")):
            self.doc.recompute()
        self.assertEqual(miter.getStatusString(), "Valid")
        self.assertAlmostEqual(new.cut(miter.Shape).Volume + miter.Shape.cut(new).Volume, 0.0, places=4)
        self.assertEqual((new.ShapeType, len(new.Faces)), (miter.Shape.ShapeType, len(miter.Shape.Faces)))
        self.assertAlmostEqual(ends[0], miter.Length.Value, places=6)
        self.assertEqual(ends[1:], (miter.CuttingAngleA, miter.CuttingAngleB))

    def test_a_new_miter_makes_its_piece_longer_instead_of_joining_a_prism(self):
        for extension in (0.0, SIZE):
            with self.subTest(extension=extension):
                with patch.object(TrimmedProfile, "_whole_end", side_effect=AssertionError("joined")) as joined:
                    miter, _ = self.new_corner(extension=extension)
                self.assertTrue(miter.OneCut)
                self.assertFalse(joined.called)
                self.assert_same_as_joined(miter)
        # Shorter than its path, the prism would not touch it: the space between is not filled.
        self.assert_same_as_joined(self.new_corner(extension=-5.0)[0])

    def test_a_miter_saved_before_is_made_by_joining_a_prism(self):
        # Its faces keep their names, for the holes and cutouts on them not to move.
        miter, _ = self.new_corner()
        miter.setPropertyStatus("OneCut", "-LockDynamic")
        miter.removeProperty("OneCut")
        with patch.object(TrimmedProfile, "_longer_body", side_effect=AssertionError("made longer")):
            miter.touch()
            self.doc.recompute()
        self.assertEqual(miter.getStatusString(), "Valid")

    def test_what_a_trim_or_a_bevel_did_to_the_other_end_stays(self):
        beveled, one = self.new_corner()
        one.BevelACutY = 30.0  # The end away from the corner: the profile runs towards it.
        self.doc.recompute()
        self.assertIn("30.0", (beveled.CuttingAngleA, beveled.CuttingAngleB))
        self.assert_same_as_joined(beveled)
        trimmed, one = self.new_corner()
        across = self.make_profile(self.make_sketch(((-200, 300, 0), (200, 300, 0))), "Edge1")
        trimmed.TrimmedBody = make_notch_profile(one, across)
        self.doc.recompute()
        self.assertAlmostEqual(trimmed.Shape.BoundBox.YMax, 300 - SIZE / 2, places=5)
        self.assert_same_as_joined(trimmed)

    def test_the_planes_are_worked_out_once_in_each_recompute(self):
        miter, one = self.new_corner()
        sketch = one.Target[0]
        real = trimmed_profile.miter_plane
        with patch.object(trimmed_profile, "miter_plane", side_effect=real) as used:
            sketch.moveGeometry(0, 2, App.Vector(500, 100, 0))
            self.doc.recompute()
        self.assertEqual(used.call_count, 1)
        # None is kept: what is read later comes from where the pieces are then.
        self.assertFalse(trimmed_profile._MITER_PLANES)
        planes = miter.Proxy.miter_planes(miter)
        self.assertAlmostEqual(planes[0].cut_angle(), 90 - (90 - math.degrees(math.atan2(100, 500))) / 2, places=5)
        self.assertIn(f"@ {planes[0].cut_angle():.1f}", (miter.CuttingAngleA, miter.CuttingAngleB))

    def test_unsupported_trimmed_body_raises_instead_of_looping(self):
        proxy = TrimmedProfile.__new__(TrimmedProfile)
        outcome = {}

        def resolve():
            try:
                proxy.getTarget(SimpleNamespace(Name="Box"))
            except Exception as exc:  # noqa: BLE001
                outcome["error"] = exc

        worker = threading.Thread(target=resolve, daemon=True)
        worker.start()
        worker.join(2.0)
        self.assertFalse(worker.is_alive(), "getTarget never returned")
        self.assertIsInstance(outcome.get("error"), RuntimeError)
