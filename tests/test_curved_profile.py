"""A Profile on an open circular arc is a bent profile: its section swept along the arc (curved profiles T2, S2, S4)."""

import itertools
import math
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import FreeCAD as App
import FreeCADGui as Gui
import Part

from freecad.maxproframe import profile_factory
from freecad.maxproframe.describe import describe
from freecad.maxproframe.profile import ViewProviderProfile

RADIUS = 500.0
CENTER = App.Vector(0, 0, 0)
QUARTER = math.pi / 2


def arc_point(angle, radius=RADIUS):
    return CENTER + App.Vector(radius * math.cos(angle), radius * math.sin(angle), 0)


def arc_tangent(angle):
    return App.Vector(-math.sin(angle), math.cos(angle), 0)


class BentCase(unittest.TestCase):
    """A sketch whose Edge1 is a 90 degree arc of radius 500 around the origin and Edge2 a straight line."""

    def setUp(self):
        self.doc = App.newDocument("CurvedProfileTest")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        self.sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        self.sketch.addGeometry(Part.ArcOfCircle(Part.Circle(CENTER, App.Vector(0, 0, 1), RADIUS), 0, QUARTER), False)
        self.sketch.addGeometry(Part.LineSegment(App.Vector(0, -100, 0), App.Vector(400, -100, 0)), False)
        self.doc.recompute()

    def make(self, edge="Edge1", **kwargs):
        (profile,) = profile_factory.make_profile([(self.sketch, [edge])], "Square Hollow", "40x3.0", **kwargs)
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        return profile

    def retarget(self, profile, edge):
        """Move ``profile`` to another edge of the sketch, with one recompute."""
        profile.Target = (self.sketch, [edge])
        profile.AttachmentSupport = [(self.sketch, edge)]
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")

    def section_area(self):
        """Area of the 40x3.0 section, from a straight profile of it."""
        straight = self.make("Edge2")
        return straight.Shape.Volume / straight.Length.Value

    def end_faces(self, profile, angle, radius=RADIUS):
        """Planar faces of ``profile`` normal to the arc at ``angle`` with their centroid there, at ``radius``."""
        point, tangent = arc_point(angle, radius), arc_tangent(angle)
        return [
            face
            for face in profile.Shape.Faces
            if isinstance(face.Surface, Part.Plane)
            and abs(abs(face.normalAt(0, 0).dot(tangent)) - 1) < 1e-6
            and face.CenterOfMass.distanceToPoint(point) < 1e-3
        ]


class TestBentSolid(BentCase):
    def test_section_is_swept_along_the_arc(self):
        profile = self.make()
        shape = profile.Shape
        self.assertTrue(shape.isValid())
        self.assertEqual(len(shape.Solids), 1)
        # Every point of the solid stays within half the section of the arc, in the arc plane and across it.
        for vertex in shape.Vertexes:
            radial = math.hypot(vertex.Point.x, vertex.Point.y)
            self.assertLessEqual(abs(radial - RADIUS), 20 + 1e-6, vertex.Point)
            self.assertLessEqual(abs(vertex.Point.z), 20 + 1e-6, vertex.Point)
        box = shape.BoundBox
        for value, expected in ((box.XMin, 0), (box.YMin, 0), (box.XMax, RADIUS + 20), (box.YMax, RADIUS + 20)):
            self.assertAlmostEqual(value, expected, places=4)
        # End A is the end of the arc (90 degrees), end B its start (0 degrees): one end face each.
        self.assertEqual(len(self.end_faces(profile, QUARTER)), 1)
        self.assertEqual(len(self.end_faces(profile, 0)), 1)

    def test_offsets_extend_and_shorten_the_path_along_the_arc(self):
        profile = self.make()
        profile.OffsetA = 50.0
        profile.OffsetB = -25.0
        self.doc.recompute()
        self.assertTrue(profile.Shape.isValid())
        self.assertEqual(len(profile.Shape.Solids), 1)
        self.assertEqual(len(self.end_faces(profile, QUARTER + 50 / RADIUS)), 1)
        self.assertEqual(len(self.end_faces(profile, 25 / RADIUS)), 1)
        self.assertAlmostEqual(profile.Length.Value, RADIUS * (QUARTER + 25 / RADIUS), places=4)

    def test_offsets_are_measured_on_the_neutral_axis(self):
        area = self.section_area()
        profile = self.make(offset_x=20.0)
        profile.OffsetA = 50.0
        profile.OffsetB = 50.0
        self.doc.recompute()
        bend_radius = RADIUS + 20
        developed = bend_radius * QUARTER + 100
        self.assertAlmostEqual(profile.BendRadius.Value, bend_radius, places=4)
        self.assertAlmostEqual(profile.BendAngle.Value, math.degrees(developed / bend_radius), places=6)
        self.assertAlmostEqual(profile.Length.Value, developed, places=4)
        self.assertAlmostEqual(profile.ProfileLength, developed, places=4)
        self.assertAlmostEqual(profile.ApproxWeight, profile.LinearWeight * developed / 1000, places=6)
        self.assertAlmostEqual(profile.Price, profile.UnitPrice * developed / 1000, places=6)
        self.assertAlmostEqual(profile.Shape.Volume / (area * developed), 1, places=6)
        # 50 mm at each end, on that axis.
        self.assertEqual(len(self.end_faces(profile, QUARTER + 50 / bend_radius, bend_radius)), 1)
        self.assertEqual(len(self.end_faces(profile, -50 / bend_radius, bend_radius)), 1)


class TestOffsetLimits(BentCase):
    """OffsetA and OffsetB that leave no bend, or more than a turn, are refused: the profile stays as it was."""

    def state(self, profile):
        return (
            profile.Length.Value,
            profile.ProfileLength,
            profile.ApproxWeight,
            profile.Price,
            profile.BendRadius.Value,
            profile.BendAngle.Value,
            profile.Shape.Volume,
        )

    def assert_refused_then_recovers(self, offset_a, offset_b, cause):
        profile = self.make(offset_x=20.0)
        before = self.state(profile)
        profile.OffsetA, profile.OffsetB = offset_a, offset_b
        self.doc.recompute()
        self.assertIn("Invalid", profile.State)
        status = profile.getStatusString()
        self.assertIn(profile.Label, status)
        self.assertIn(cause, status)
        self.assertEqual(self.state(profile), before)
        profile.OffsetA = profile.OffsetB = 0.0
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        for value, expected in zip(self.state(profile), before):
            self.assertAlmostEqual(value, expected, places=6)

    def test_offsets_that_leave_no_bend_are_refused(self):
        length = (RADIUS + 20) * QUARTER
        # The limit itself, at one end and shared between both, and past it.
        for offset_a, offset_b in ((-length, 0.0), (-length / 2, -length / 2), (-length, -100.0)):
            with self.subTest(offset_a=offset_a, offset_b=offset_b):
                self.assert_refused_then_recovers(offset_a, offset_b, "leave no bend")

    def test_offsets_past_a_full_turn_are_refused(self):
        rest = (RADIUS + 20) * 3 * QUARTER
        for offset_a, offset_b in ((rest + 1, 0.0), (rest / 2, rest / 2 + 1)):
            with self.subTest(offset_a=offset_a, offset_b=offset_b):
                self.assert_refused_then_recovers(offset_a, offset_b, "more than 360 degrees")

    def test_a_profile_refused_on_its_first_recompute_has_no_length(self):
        (profile,) = profile_factory.make_profile([(self.sketch, ["Edge1"])], "Square Hollow", "40x3.0")
        profile.OffsetA = -2 * RADIUS * QUARTER
        self.doc.recompute()
        self.assertIn("Invalid", profile.State)
        self.assertTrue(profile.Shape.isNull())
        self.assertEqual((profile.Length.Value, profile.ApproxWeight, profile.Price), (0, 0, 0))

    def test_offsets_up_to_the_limits_are_built(self):
        area = self.section_area()
        full = (RADIUS + 20) * 4 * QUARTER
        # From 1 mm left on the neutral axis to a closed ring.
        for developed in (1.0, full - 1, full):
            with self.subTest(developed=developed):
                profile = self.make(offset_x=20.0)
                profile.OffsetA = developed - full / 4
                self.doc.recompute()
                self.assertEqual(profile.getStatusString(), "Valid")
                self.assertTrue(profile.Shape.isValid())
                self.assertAlmostEqual(profile.Length.Value, developed, places=4)
                self.assertAlmostEqual(profile.Shape.Volume / (area * developed), 1, places=6)

    def test_offsets_that_take_off_the_length_of_the_sketch_arc_keep_the_rest(self):
        profile = self.make(offset_x=20.0)
        profile.OffsetA = -profile.Target[0].Shape.Edge1.Length
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assertAlmostEqual(profile.Length.Value, 20 * QUARTER, places=4)

    def test_a_section_that_reaches_the_axis_of_the_arc_is_refused(self):
        """Touching the axis included: nothing is written (F1, F2). 0.01 mm short of it is built."""
        profile = self.make()
        before = self.state(profile)
        for offset in (-RADIUS + 20, -RADIUS + 5, -RADIUS, -RADIUS - 30):
            with self.subTest(offset=offset):
                profile.OffsetX = offset
                self.doc.recompute()
                self.assertIn("Invalid", profile.State)
                self.assertIn(profile.Label, profile.getStatusString())
                self.assertIn("reaches the axis of the bend at Edge1", profile.getStatusString())
                self.assertEqual(self.state(profile), before)
        profile.OffsetX = -RADIUS + 20.01
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assertTrue(profile.Shape.isValid())


class TestDevelopedLength(BentCase):
    def test_centered_section_is_cut_to_the_arc_length(self):
        area = self.section_area()
        profile = self.make()
        developed = RADIUS * QUARTER
        self.assertAlmostEqual(profile.Length.Value, developed, places=4)
        self.assertAlmostEqual(profile.ProfileLength, developed, places=4)
        self.assertAlmostEqual(profile.ApproxWeight, profile.LinearWeight * developed / 1000, places=6)
        self.assertAlmostEqual(profile.Price, profile.UnitPrice * developed / 1000, places=6)
        # Pappus: the swept volume is the section area times the path of its centroid.
        self.assertAlmostEqual(profile.Shape.Volume / (area * developed), 1, places=6)

    def test_section_shifted_outward_is_cut_on_its_centroid_axis(self):
        area = self.section_area()
        profile = self.make(offset_x=20.0)
        developed = (RADIUS + 20) * QUARTER
        self.assertAlmostEqual(profile.BendRadius.Value, RADIUS + 20, places=4)
        self.assertAlmostEqual(profile.Length.Value, developed, places=4)
        self.assertAlmostEqual(profile.ApproxWeight, profile.LinearWeight * developed / 1000, places=6)
        self.assertAlmostEqual(profile.Shape.Volume / (area * developed), 1, places=6)
        # The shift is outward: the solid reaches 40 mm past the arc.
        self.assertAlmostEqual(profile.Shape.BoundBox.XMax, RADIUS + 40, places=4)


class TestBendProperties(BentCase):
    def test_bent_profile_reports_its_bend_and_a_straight_one_does_not(self):
        profile = self.make()
        straight = self.make("Edge2")
        self.assertAlmostEqual(profile.BendRadius.Value, RADIUS, places=4)
        self.assertAlmostEqual(profile.BendAngle.Value, 90, places=4)
        for prop in ("BendRadius", "BendAngle"):
            self.assertEqual(profile.getGroupOfProperty(prop), "Bend")
            self.assertIn("ReadOnly", profile.getEditorMode(prop))
            self.assertNotIn(prop, straight.PropertiesList)
        self.assertAlmostEqual(straight.Length.Value, 400, places=6)
        self.assertAlmostEqual(straight.ProfileLength, 400, places=6)

    def test_restored_document_keeps_the_developed_length(self):
        profile = self.make()
        profile.OffsetA = 30.0
        self.doc.recompute()
        straight = self.make("Edge2")
        expected = {
            profile.Name: (profile.Length.Value, profile.BendRadius.Value, profile.BendAngle.Value),
            straight.Name: (straight.Length.Value, None, None),
        }
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "bent.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        for obj_name, (length, radius, angle) in expected.items():
            obj = self.doc.getObject(obj_name)
            self.assertAlmostEqual(obj.Length.Value, length, places=6)
            if radius is None:
                self.assertNotIn("BendRadius", obj.PropertiesList)
            else:
                self.assertAlmostEqual(obj.BendRadius.Value, radius, places=6)
                self.assertAlmostEqual(obj.BendAngle.Value, angle, places=6)


class TestBevelsOnArcs(BentCase):
    """Bevels on a bent profile are T5: until then they leave its shape as without them."""

    def test_split_bevels_are_ignored(self):
        profile = self.make()
        volume = profile.Shape.Volume
        profile.BevelACutY = 30.0
        profile.BevelBCutX = 20.0
        self.doc.recompute()
        self.assertTrue(profile.Shape.isValid())
        self.assertEqual(len(profile.Shape.Solids), 1)
        self.assertAlmostEqual(profile.Shape.Volume, volume, places=4)
        # A bevel would tilt an end face (keeping the volume of a centred section): both stay normal to the arc.
        self.assertEqual(len(self.end_faces(profile, QUARTER)), 1)
        self.assertEqual(len(self.end_faces(profile, 0)), 1)

    def test_a_bevel_set_on_a_bent_profile_warns(self):
        profile = self.make()
        profile.touch()
        with patch.object(App.Console, "PrintWarning") as warning:
            self.doc.recompute()
        warning.assert_not_called()
        profile.BevelACutY = 30.0
        with patch.object(App.Console, "PrintWarning") as warning:
            self.doc.recompute()
        warning.assert_called_once_with(
            f"{profile.Label}: bevels are not cut on a bent profile yet; its ends stay square to the arc.\n"
        )

    def test_combined_bevels_are_ignored(self):
        dims = dict.fromkeys(profile_factory.DIM_NAMES, 0.0)
        dims.update(width=40.0, height=40.0, thickness=3.0)
        profile = profile_factory.build_profile(
            self.doc,
            "Combined",
            self.sketch,
            "Edge1",
            material="",
            family="Square Hollow",
            catalog_family="Square Hollow",
            size="",
            dims=dims,
            make_fillet=False,
            combined_bevel=True,
        )
        self.doc.recompute()
        volume = profile.Shape.Volume
        profile.BevelStartCut = 30.0
        profile.BevelEndRotate = 20.0
        self.doc.recompute()
        self.assertTrue(profile.Shape.isValid())
        self.assertEqual(len(profile.Shape.Solids), 1)
        self.assertAlmostEqual(profile.Shape.Volume, volume, places=4)
        # A bevel would tilt an end face (keeping the volume of a centred section): both stay normal to the arc.
        self.assertEqual(len(self.end_faces(profile, QUARTER)), 1)
        self.assertEqual(len(self.end_faces(profile, 0)), 1)


class TestBentGizmo(BentCase):
    def assert_local(self, profile, value, point):
        """The Coin vector ``value``, in the frame of ``profile``, is the global ``point``."""
        expected = profile.Placement.inverse().multVec(point)
        for index in range(3):
            self.assertAlmostEqual(float(value[index]), expected[index], places=3)

    def assert_gizmo(self, profile, provider, bend_radius):
        """Markers and direction line of ``provider`` run between the ends of ``profile``, on the sketch arc."""
        end_a = arc_point(QUARTER + profile.OffsetA / bend_radius)
        end_b = arc_point(-profile.OffsetB / bend_radius)
        self.assert_local(profile, provider.p1_tr.translation.getValue(), end_a)
        self.assert_local(profile, provider.p2_tr.translation.getValue(), end_b)
        points = provider.dir_coords.point
        self.assertGreater(points.getNum(), 2)
        self.assert_local(profile, points[0], end_a)
        self.assert_local(profile, points[points.getNum() - 1], end_b)

    def test_markers_sit_at_the_arc_ends(self):
        profile = self.make()
        profile.OffsetA = 50.0
        profile.OffsetB = 20.0
        self.doc.recompute()
        provider = ViewProviderProfile.__new__(ViewProviderProfile)
        self.addCleanup(Gui.Selection.removeObserver, provider)
        provider.attach(profile.ViewObject)
        self.assert_gizmo(profile, provider, RADIUS)

    def test_offsets_are_drawn_where_the_solid_ends(self):
        profile = self.make(offset_x=20.0)
        profile.OffsetA = 50.0
        profile.OffsetB = 20.0
        self.doc.recompute()
        self.assert_gizmo(profile, profile.ViewObject.Proxy, RADIUS + 20)
        # Moving the section changes the bend radius, and with it where the offsets end.
        profile.OffsetX = -20.0
        self.doc.recompute()
        self.assert_gizmo(profile, profile.ViewObject.Proxy, RADIUS - 20)

    def test_a_selected_profile_keeps_its_markers_when_it_is_recomputed(self):
        profile = self.make()
        provider = profile.ViewObject.Proxy
        provider.addSelection(self.doc.Name, profile.Name, "", None)
        shown = provider.helpersSwitch.whichChild.getValue()
        profile.ProfileWidth = 60.0
        self.doc.recompute()
        self.assertEqual(provider.helpersSwitch.whichChild.getValue(), shown)
        provider.clearSelection(self.doc.Name)
        hidden = provider.helpersSwitch.whichChild.getValue()
        self.assertNotEqual(hidden, shown)
        profile.ProfileWidth = 40.0
        self.doc.recompute()
        self.assertEqual(provider.helpersSwitch.whichChild.getValue(), hidden)

    def test_direction_line_of_a_path_that_becomes_straight_has_two_points(self):
        profile = self.make()
        provider = profile.ViewObject.Proxy
        self.assertGreater(provider.dir_coords.point.getNum(), 2)
        self.retarget(profile, "Edge2")
        self.assertEqual(provider.dir_coords.point.getNum(), 2)
        self.retarget(profile, "Edge1")
        self.assert_gizmo(profile, provider, RADIUS)


class TestBentPaths(BentCase):
    def test_whole_sketch_of_lines_and_arcs_gives_one_profile_per_edge(self):
        profiles = profile_factory.make_profile([(self.sketch, [])], "Square Hollow", "40x3.0")
        self.doc.recompute()
        self.assertEqual([tuple(profile.Target[1]) for profile in profiles], [("Edge1",), ("Edge2",)])
        self.assertAlmostEqual(profiles[0].Length.Value, RADIUS * QUARTER, places=4)
        self.assertAlmostEqual(profiles[1].Length.Value, 400, places=6)

    def test_path_changed_to_a_line_and_back_to_the_arc(self):
        area = self.section_area()
        profile = self.make()
        for edge, length in (("Edge2", 400), ("Edge1", RADIUS * QUARTER)):
            with self.subTest(edge=edge):
                self.retarget(profile, edge)
                self.assertAlmostEqual(profile.Length.Value, length, places=4)
                self.assertAlmostEqual(profile.ProfileLength, length, places=4)
                self.assertAlmostEqual(profile.ApproxWeight, profile.LinearWeight * length / 1000, places=6)
                self.assertAlmostEqual(profile.Shape.Volume / (area * length), 1, places=6)
                box = profile.Shape.BoundBox
                if edge == "Edge2":
                    self.assertNotIn("BendRadius", profile.PropertiesList)
                    self.assertNotIn("BendAngle", profile.PropertiesList)
                    for value, expected in ((box.XMin, 0), (box.XMax, 400), (box.YMin, -120), (box.YMax, -80)):
                        self.assertAlmostEqual(value, expected, places=4)
                else:
                    self.assertAlmostEqual(profile.BendRadius.Value, RADIUS, places=4)
                    self.assertAlmostEqual(profile.BendAngle.Value, 90, places=4)
                    self.assertEqual(len(self.end_faces(profile, QUARTER)), 1)
                    self.assertEqual(len(self.end_faces(profile, 0)), 1)


class TestArcFrames(unittest.TestCase):
    """The solid lies between the ends of its arc, whatever the frame of the arc and the section."""

    ANGLE = {"width": 60.0, "height": 40.0, "thickness": 5.0}

    def setUp(self):
        self.doc = App.newDocument("ArcFramesTest")
        self.addCleanup(App.closeDocument, self.doc.Name)

    def path(self, shape):
        path = self.doc.addObject("Part::Feature", "Path")
        path.Shape = shape
        return path

    def arc(self, axis=App.Vector(0, 0, 1), radius=300.0):
        return Part.makeCircle(radius, App.Vector(10, 20, 30), axis, 20, 95)

    def area(self, section, **kwargs):
        line = self.path(Part.makeLine(App.Vector(), App.Vector(100, 0, 0)))
        (straight,) = profile_factory.make_profile([(line, ["Edge1"])], **section, **kwargs)
        self.doc.recompute()
        return straight.Shape.Volume / straight.Length.Value

    def assert_follows(self, path, name="Edge1", section=None, **kwargs):
        section = section or {"family": "Square Hollow", "size": "40x3.0"}
        (profile,) = profile_factory.make_profile([(path, [name])], **section, **kwargs)
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        shape = profile.Shape
        self.assertTrue(shape.isValid())
        self.assertEqual(len(shape.Solids), 1)
        self.assertAlmostEqual(profile.Length.Value / (shape.Volume / self.area(section, **kwargs)), 1, places=6)
        # Angle of every vertex about the arc axis, from the first end of the arc toward the last one.
        edge = path.getSubObject(name)
        circle = edge.Curve
        first = edge.valueAt(edge.FirstParameter) - circle.Center
        side = circle.Axis.cross(first)
        sweep = edge.LastParameter - edge.FirstParameter
        angles = []
        for vertex in shape.Vertexes:
            radial = vertex.Point - circle.Center
            angles.append(math.atan2(radial.dot(side), radial.dot(first)))
        self.assertAlmostEqual(min(angles), 0, places=6)
        self.assertAlmostEqual(max(angles), sweep, places=6)
        # Those are the ends; the middle of the arc is where the material is (not the other way round).
        middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2) - circle.Center
        self.assertGreater((shape.Solids[0].CenterOfMass - circle.Center).dot(middle), 0)
        return profile

    def test_circle_axis_down(self):
        self.assert_follows(self.path(self.arc(App.Vector(0, 0, -1))))

    def test_tilted_plane(self):
        self.assert_follows(self.path(self.arc(App.Vector(1, 2, 3))))

    def test_reversed_edge(self):
        edge = self.arc()
        edge.reverse()
        self.assertEqual(edge.Orientation, "Reversed")
        self.assert_follows(self.path(edge))

    def test_circular_edges_of_a_filleted_solid(self):
        box = Part.makeBox(300, 200, 100)
        upright = [edge for edge in box.Edges if abs(edge.tangentAt(edge.FirstParameter).z) > 0.99]
        solid = self.path(box.makeFillet(80, upright))
        names = [f"Edge{i}" for i, edge in enumerate(solid.Shape.Edges, 1) if isinstance(edge.Curve, Part.Circle)]
        self.assertEqual(len(names), 8)
        for name in names:
            with self.subTest(edge=name):
                self.assert_follows(solid, name)

    def test_asymmetric_section_mirrored_rotated_and_anchored(self):
        path = self.path(self.arc(App.Vector(1, 2, 3)))
        section = {"family": "Unequal Leg Angles", "dims": self.ANGLE}
        radii = set()
        for kwargs in (
            {},
            {"mirror_h": True},
            {"mirror_v": True},
            {"rotation": 30.0},
            {"alignment": ("Left", "Top")},
            {"mirror_h": True, "rotation": 120.0, "alignment": ("Right", "Bottom")},
        ):
            with self.subTest(**kwargs):
                profile = self.assert_follows(path, section=section, **kwargs)
                radii.add(round(profile.BendRadius.Value, 3))
        # The bend radius follows the centroid, off the path edge and elsewhere in each setup.
        self.assertGreater(len(radii), 3)
        self.assertNotIn(300.0, radii)


class TestBendingPlane(unittest.TestCase):
    """F6 (user, L21): one side of the tube lies in the bending plane whatever the tilt of the sketch; rotation,
    offsets, alignment and mirrors apply from there. The section up (Y) looks along the axis of the bend."""

    ANGLE = {"family": "Unequal Leg Angles", "dims": {"width": 30.0, "height": 40.0, "thickness": 4.0}}
    KWARGS = {"offset_x": 7.0, "offset_y": -3.0, "rotation": 25.0, "mirror_h": True, "alignment": ("Left", "Top")}
    TILTS = {
        "flat": App.Rotation(),
        "x 30": App.Rotation(App.Vector(1, 0, 0), 30),
        "y -50": App.Rotation(App.Vector(0, 1, 0), -50),
        "xy 40": App.Rotation(App.Vector(1, 1, 0), 40),
        "upside down": App.Rotation(App.Vector(1, 0, 0), 180),
        "x 130": App.Rotation(App.Vector(1, 0, 0), 130),
        "XZ": App.Rotation(App.Vector(1, 0, 0), 90),
        "YZ": App.Rotation(App.Vector(1, 1, 1), 120),
    }

    def setUp(self):
        self.doc = App.newDocument("BendingPlaneTest")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)

    def sketch(self, rotation=App.Rotation(), arcs_only=False):
        """Straight, quarter turn of radius 100 to the left, straight 200; or the turn alone."""
        sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        if not arcs_only:
            sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(300, 0, 0)), False)
        circle = Part.Circle(App.Vector(300, 100, 0), App.Vector(0, 0, 1), 100)
        sketch.addGeometry(Part.ArcOfCircle(circle, -QUARTER, 0), False)
        if not arcs_only:
            sketch.addGeometry(Part.LineSegment(App.Vector(400, 100, 0), App.Vector(400, 300, 0)), False)
        sketch.Placement = App.Placement(App.Vector(10, 20, 30), rotation)
        self.doc.recompute()
        return sketch

    def make(self, sketch, section=None, names=(), **kwargs):
        (profile,) = profile_factory.make_profile([(sketch, list(names))], **(section or self.ANGLE), **kwargs)
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        return profile

    def section(self, profile, sketch):
        """Corners of the end face at the end of the arc or of the last straight, as (outward, up along the normal)."""
        end = App.Vector(400, 300, 0) if len(profile.Target[1]) > 1 else App.Vector(400, 100, 0)
        local = profile.Shape.copy()
        local.transformShape(sketch.Placement.inverse().toMatrix(), True)
        (face,) = [
            face
            for face in local.Faces
            if isinstance(face.Surface, Part.Plane)
            and abs(abs(face.normalAt(0, 0).y) - 1) < 1e-6
            and abs(face.CenterOfMass.y - end.y) < 1e-3
        ]
        return sorted(tuple(round(value, 4) + 0.0 for value in (v.X - end.x, v.Z)) for v in face.Vertexes)

    def test_a_tilted_sketch_gives_the_same_section_on_the_bending_plane(self):
        for arcs_only in (True, False):
            for kwargs in ({}, self.KWARGS):
                expected = self.section(self.make(flat := self.sketch(arcs_only=arcs_only), **kwargs), flat)
                for name, rotation in self.TILTS.items():
                    with self.subTest(tilt=name, arcs_only=arcs_only, **kwargs):
                        sketch = self.sketch(rotation, arcs_only)
                        profile = self.make(sketch, **kwargs)
                        self.assertEqual(self.section(profile, sketch), expected)

    def test_the_section_keeps_its_side_wherever_its_sketch_is(self):
        """W2: up is told in the source of the path: attached to a face, in a Part, or a wire with its own placement."""
        flat = self.sketch()
        expected = self.section(self.make(flat, **self.KWARGS), flat)
        wall = self.doc.addObject("Part::Box", "Wall")
        attached = self.sketch()
        attached.AttachmentSupport, attached.MapMode = (wall, "Face1"), "FlatFace"
        part = self.doc.addObject("App::Part", "Part")
        inside = self.sketch(self.TILTS["x 130"])
        part.addObject(inside)
        part.Placement = App.Placement(App.Vector(5, 6, 7), self.TILTS["XZ"])
        wire = self.doc.addObject("Part::Feature", "Wire")
        shape = flat.Shape.copy()
        shape.Placement = App.Placement()
        wire.Shape = shape
        for path, rotations in ((attached, ()), (inside, ()), (wire, self.TILTS.values())):
            for rotation in rotations or (None,):
                with self.subTest(path=path.Name, rotation=rotation):
                    if rotation is not None:
                        path.Placement = App.Placement(App.Vector(1, 2, 3), rotation)
                    self.doc.recompute()
                    profile = self.make(path, **self.KWARGS)
                    up = profile.Placement.Rotation.multVec(
                        App.Rotation(App.Vector(0, 0, 1), -25).multVec(App.Vector(0, 1, 0))
                    )
                    self.assertAlmostEqual(up.dot(path.Placement.Rotation.multVec(App.Vector(0, 0, 1))), 1, places=6)
                    if path is not attached:  # Its end with the greatest x, end A, is the other one.
                        self.assertEqual(self.section(profile, path), expected)

    def test_a_wire_with_its_tilt_in_its_geometry(self):
        """It has no frame but that of its document: up as before, and level ones as FreeCAD attaches them."""
        flat = self.sketch()
        for name, up in (("flat", 1), ("x 30", 1), ("xy 40", 1), ("YZ", 1), ("upside down", -1), ("XZ", -1)):
            with self.subTest(tilt=name):
                wire = self.doc.addObject("Part::Feature", "Wire")
                turn, edges = App.Placement(App.Vector(1, 2, 3), self.TILTS[name]), []
                for edge in flat.Shape.Edges:
                    points = [turn.multVec(flat.Placement.inverse().multVec(point)) for point in edge.discretize(3)]
                    straight = isinstance(edge.Curve, Part.Line)
                    edges.append(Part.makeLine(points[0], points[2]) if straight else Part.Arc(*points).toShape())
                wire.Shape = Part.Compound(edges)
                self.assertTrue(wire.Placement.isIdentity())
                profile = self.make(wire)
                normal = self.TILTS[name].multVec(App.Vector(0, 0, 1))
                self.assertAlmostEqual(
                    profile.Placement.Rotation.multVec(App.Vector(0, 1, 0)).dot(normal), up, places=6
                )

    def test_a_square_tube_lies_flat_on_the_bending_plane(self):
        for name, rotation in self.TILTS.items():
            with self.subTest(tilt=name):
                sketch = self.sketch(rotation)
                profile = self.make(sketch, {"family": "Square Hollow", "size": "40x3.0"})
                shape = profile.Shape.copy()
                shape.transformShape(sketch.Placement.inverse().toMatrix(), True)
                box = shape.optimalBoundingBox(False)
                self.assertAlmostEqual(box.ZMin, -20, places=4)
                self.assertAlmostEqual(box.ZMax, 20, places=4)
                self.assertAlmostEqual(box.XMax, 420, places=4)
                self.assertAlmostEqual(profile.BendRadii[0], 100, places=6)

    def test_offset_x_stays_in_the_bending_plane(self):
        for name, rotation in self.TILTS.items():
            with self.subTest(tilt=name):
                profile = self.make(
                    self.sketch(rotation), {"family": "Square Hollow", "size": "40x3.0"}, offset_x=20.0, offset_y=15.0
                )
                self.assertAlmostEqual(abs(profile.BendRadii[0] - 100), 20, places=6)

    def test_a_straight_profile_keeps_its_frame(self):
        """Preserved: upright, as FreeCAD attaches it, when it is not made with a bend it is tangent to."""
        for name, rotation in self.TILTS.items():
            with self.subTest(tilt=name):
                sketch = self.sketch(rotation)
                straight, other = profile_factory.make_profile(
                    [(sketch, ["Edge1", "Edge3"])], **self.ANGLE, **self.KWARGS, one_piece=False
                )
                self.doc.recompute()
                attached = self.doc.addObject("Part::FeaturePython", "Attached")
                attached.addExtension("Part::AttachExtensionPython")
                attached.MapMode, attached.MapPathParameter = "NormalToEdge", 1
                attached.AttachmentSupport = (sketch, "Edge1")
                attached.AttachmentOffset = App.Placement(App.Vector(7, -3, 0), App.Rotation(App.Vector(0, 0, 1), 25))
                self.doc.recompute()
                self.assertTrue(straight.Placement.isSame(attached.Placement, 1e-9))
                for profile in (straight, other):
                    self.assertEqual((profile.MapPathParameter, profile.MapReversed), (1, False))
                    for name in ("BendRadius", "BendEdge", "BendRoll"):
                        self.assertNotIn(name, profile.PropertiesList)
                    self.assertIn((".AttachmentOffset.Base.x", "OffsetX"), profile.ExpressionEngine)

    def test_the_section_follows_the_sketch_as_it_is_tilted_again(self):
        sketch = self.sketch()
        profile = self.make(sketch, **self.KWARGS)
        expected = self.section(profile, sketch)
        for name in ("x 30", "xy 40", "YZ", "x 130", "upside down", "XZ", "flat"):
            with self.subTest(tilt=name):
                sketch.Placement = App.Placement(App.Vector(1, 2, 3), self.TILTS[name])
                self.doc.recompute()
                self.assertEqual(profile.getStatusString(), "Valid")
                self.assertEqual(self.section(profile, sketch), expected)

    def test_a_path_changed_to_a_straight_edge_and_back(self):
        sketch = self.sketch(self.TILTS["x 30"])
        profile = self.make(sketch, names=("Edge2",), **self.KWARGS)
        placement, expected = App.Placement(profile.Placement), self.section(profile, sketch)
        straight = self.make(sketch, names=("Edge1",), **self.KWARGS)
        for name, wanted in (("Edge1", straight.Placement), ("Edge2", placement)):
            profile.Target = (sketch, [name])
            profile.AttachmentSupport = [(sketch, name)]
            self.doc.recompute()
            self.assertEqual(profile.getStatusString(), "Valid")
            self.assertTrue(profile.Placement.isSame(wanted, 1e-9))
        self.assertEqual(self.section(profile, sketch), expected)

    def test_undo_gives_the_section_back(self):
        """Before any recompute: FreeCAD attaches the profile again as it undoes a change."""
        self.doc.UndoMode = 1
        sketch = self.sketch(self.TILTS["xy 40"])
        profile = self.make(sketch, **self.KWARGS)
        placement, expected = App.Placement(profile.Placement), self.section(profile, sketch)
        for name, value in (("RotationAngle", 80.0), ("OffsetX", 1.0), ("ProfileWidth", 25.0)):
            with self.subTest(changed=name):
                self.doc.openTransaction(name)
                setattr(profile, name, value)
                self.doc.recompute()
                self.doc.commitTransaction()
                self.assertNotEqual(self.section(profile, sketch), expected)
                self.doc.undo()
                self.assertTrue(profile.Placement.isSame(placement, 1e-9))
                self.assertEqual(self.section(profile, sketch), expected)

    def test_a_level_path_and_a_straight_edge_have_no_roll(self):
        level, tilted = self.sketch(), self.sketch(self.TILTS["xy 40"])
        profile = self.make(level, **self.KWARGS)
        self.assertNotIn("BendRoll", profile.PropertiesList)
        self.assertIn((".AttachmentOffset.Rotation.Angle", "RotationAngle"), profile.ExpressionEngine)
        profile = self.make(tilted, names=("Edge2",), **self.KWARGS)
        self.assertIn("BendRoll", profile.PropertiesList)
        plain = self.make(tilted, names=("Edge1",), **self.KWARGS)
        profile.Target = (tilted, ["Edge1"])
        profile.AttachmentSupport = [(tilted, "Edge1")]
        self.doc.recompute()
        self.assertNotIn("BendRoll", profile.PropertiesList)
        self.assertEqual(sorted(profile.ExpressionEngine), sorted(plain.ExpressionEngine))

    def test_a_restored_document_keeps_the_section(self):
        sketch = self.sketch(self.TILTS["xy 40"])
        profile = self.make(sketch, **self.KWARGS)
        expected, placement = self.section(profile, sketch), App.Placement(profile.Placement)
        names = sketch.Name, profile.Name
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "tilted.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        sketch, profile = (self.doc.getObject(item) for item in names)
        for recompute in (False, True):
            with self.subTest(recompute=recompute):
                if recompute:
                    profile.touch()
                    self.doc.recompute()
                self.assertTrue(profile.Placement.isSame(placement, 1e-9))
                self.assertEqual(self.section(profile, sketch), expected)

    def test_a_path_in_space_takes_the_plane_of_its_first_bend(self):
        rotation = self.TILTS["x 30"]
        shape = Part.Wire(
            [
                Part.makeLine(App.Vector(0, 0, 0), App.Vector(200, 0, 0)),
                Part.makeCircle(100, App.Vector(200, 100, 0), App.Vector(0, 0, 1), 270, 360),
                Part.makeLine(App.Vector(300, 100, 0), App.Vector(300, 200, 0)),
                Part.Arc(
                    App.Vector(300, 200, 0),
                    App.Vector(300, 200 + 80 * math.sin(math.pi / 4), 80 - 80 * math.cos(math.pi / 4)),
                    App.Vector(300, 280, 80),
                ).toShape(),
            ]
        )
        shape.rotate(App.Vector(), rotation.Axis, math.degrees(rotation.Angle))
        path = self.doc.addObject("Part::Feature", "Wire")
        path.Shape = shape
        profile = self.make(path, {"family": "Square Hollow", "size": "40x3.0"}, offset_x=10.0)
        up = profile.Placement.Rotation.multVec(App.Vector(0, 1, 0))
        first = path.getSubObject(next(n for n in profile.Target[1] if hasattr(path.getSubObject(n).Curve, "Radius")))
        self.assertAlmostEqual(abs(up.dot(first.Curve.Axis)), 1, places=6)
        self.assertAlmostEqual(abs(profile.BendRadii[0] - first.Curve.Radius), 10, places=6)

    def test_expressions_of_the_user_on_the_attachment_stay(self):
        """V2: kept, with the attachment they give and a warning, until every one is the profile's own again."""
        sketch = self.sketch(self.TILTS["x 30"])
        wanted = self.section(self.make(sketch), sketch)
        for path, own in (("Base.x", "OffsetX"), ("Base.y", "OffsetY"), ("Rotation.Angle", "RotationAngle")):
            for tilted_first in (False, True):
                with self.subTest(path=path, tilted_first=tilted_first):
                    moved = self.sketch(self.TILTS["x 30" if tilted_first else "flat"])
                    profile = self.make(moved)
                    path_property = f".AttachmentOffset.{path}"
                    value = "12" if path == "Rotation.Angle" else "12 mm"
                    profile.setExpression(path_property, value)
                    moved.Placement = App.Placement(App.Vector(1, 2, 3), self.TILTS["xy 40"])
                    with patch.object(App.Console, "PrintWarning") as warn:
                        self.doc.recompute()
                    self.assertEqual(profile.getStatusString(), "Valid")
                    self.assertIn((path_property, value), profile.ExpressionEngine)
                    offset = profile.AttachmentOffset
                    shown = {"Base.x": offset.Base.x, "Base.y": offset.Base.y}
                    self.assertAlmostEqual(shown.get(path, math.degrees(offset.Rotation.Angle)), 12, places=6)
                    self.assertTrue(any(profile.Label in str(call) for call in warn.call_args_list))
                    profile.setExpression(path_property, own)
                    self.doc.recompute()
                    self.assertEqual(profile.getStatusString(), "Valid")
                    self.assertEqual(self.section(profile, moved), wanted)

    def test_an_attachment_moved_along_the_path_says_so(self):
        sketch = self.sketch()
        for names in ((), ("Edge2",)):
            with self.subTest(edges=names):
                profile = self.make(sketch, names=names)
                before = profile.Length.Value, profile.Shape.Volume
                for z, valid in ((15.0, False), (0.0, True)):
                    offset = profile.AttachmentOffset
                    offset.Base = App.Vector(offset.Base.x, offset.Base.y, z)
                    profile.AttachmentOffset = offset
                    self.doc.recompute()
                    self.assertEqual((profile.Length.Value, profile.Shape.Volume), before)
                    status = profile.getStatusString()
                    self.assertEqual(status == "Valid", valid)
                    if not valid:
                        self.assertIn(f"{profile.Label}: its AttachmentOffset moves it 15 mm along its path", status)


class TestPathGone(unittest.TestCase):
    """A profile on one arc whose path is gone is an error, as one over a chain, and keeps its shape and values."""

    def setUp(self):
        self.doc = App.newDocument("PathGoneTest")
        self.doc.UndoMode = 1
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        self.sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        self.sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(300, 0, 0)), False)
        circle = Part.Circle(App.Vector(300, 100, 0), App.Vector(0, 0, 1), 100)
        self.sketch.addGeometry(Part.ArcOfCircle(circle, -QUARTER, 0), False)
        self.doc.recompute()
        self.profile = self.make("Edge2")
        self.before = self.values(self.profile)

    def make(self, edge):
        (profile,) = profile_factory.make_profile([(self.sketch, [edge])], "Square Hollow", "40x3.0")
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        return profile

    def values(self, profile):
        return [
            round(value, 6)
            for value in (
                profile.Length.Value, profile.ProfileLength, profile.ApproxWeight, profile.Price,
                profile.BendRadius.Value, profile.BendAngle.Value, profile.Shape.Volume, *profile.Shape.BoundBox.Center,
            )
        ]  # fmt: skip

    def assert_gone(self, profile):
        profile.touch()
        self.doc.recompute()
        self.assertIn("Invalid", profile.State)
        self.assertIn(profile.Label, profile.getStatusString())
        self.assertEqual(self.values(profile), self.before)

    def test_a_deleted_sketch_and_its_undo(self):
        self.doc.openTransaction("delete")
        self.doc.removeObject(self.sketch.Name)
        self.doc.commitTransaction()
        self.assert_gone(self.profile)
        self.assertIn("the path of this bent piece is gone", self.profile.getStatusString())
        self.doc.undo()
        self.profile.touch()
        self.doc.recompute()
        self.assertEqual(self.profile.getStatusString(), "Valid")
        self.assertEqual(self.values(self.profile), self.before)

    def test_a_cleared_target(self):
        self.profile.Target = None
        self.assert_gone(self.profile)

    def test_a_target_without_an_edge(self):
        self.profile.Target = (self.sketch, [])
        self.assert_gone(self.profile)

    def test_an_arc_turned_over_says_what_to_set(self):
        self.profile.MapReversed = True
        self.doc.recompute()
        self.assertIn(self.profile.Label, self.profile.getStatusString())
        self.assertEqual(self.values(self.profile)[:7], self.before[:7])
        for name in ("MapReversed", "MapPathParameter"):
            self.assertIn(name, self.profile.getStatusString())
        self.profile.MapPathParameter = 0
        self.doc.recompute()
        self.assertEqual(self.profile.getStatusString(), "Valid")
        self.assertAlmostEqual(self.profile.Length.Value, self.before[0], places=5)

    def test_a_deleted_edge(self):
        self.sketch.delGeometry(1)
        self.doc.recompute()
        self.assert_gone(self.profile)
        self.assertIn("has no straight edge or circular arc", self.profile.getStatusString())

    def test_reopened_without_its_path(self):
        self.doc.removeObject(self.sketch.Name)
        self.assert_gone(self.profile)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "gone.FCStd")
        self.doc.saveAs(path)
        name = self.profile.Name
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        opened = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(opened) if opened in App.listDocuments() else None)
        profile = self.doc.getObject(name)
        self.assertEqual(self.values(profile), self.before)
        self.assert_gone(profile)

    def test_a_straight_profile_stays_as_it_is(self):
        """Preserved: a straight profile keeps its length and shape without its sketch, and one that never had a path
        is valid."""
        straight = self.make("Edge1")
        loose = profile_factory.build_profile(
            self.doc, "Loose", material="", family="Square", catalog_family="Square", size="",
            dims=dict(dict.fromkeys(profile_factory.DIM_NAMES, 0.0), width=20.0, height=20.0), make_fillet=False,
            length=250.0,
        )  # fmt: skip
        self.doc.recompute()
        self.doc.removeObject(self.sketch.Name)
        for profile, length in ((straight, 300), (loose, 250)):
            profile.touch()
            self.doc.recompute()
            self.assertAlmostEqual(profile.Length.Value, length, places=6)
            self.assertAlmostEqual(profile.Shape.BoundBox.DiagonalLength**2 // length**2, 1)
            self.assertNotIn("bent piece", profile.getStatusString())
        self.assertEqual(loose.getStatusString(), "Valid")


class TestWeldedPieces(unittest.TestCase):
    """L24: with one piece per edge the pieces of a bent path match at its joints, whatever the tilt of its sketch and
    the sense its edges are drawn in; rotation, offsets, alignment and mirrors apply alike to all of them."""

    X, Z = App.Vector(1, 0, 0), App.Vector(0, 0, 1)
    BAR = {"family": "Rectangular Hollow", "dims": {"width": 50.0, "height": 25.0, "thickness": 2.0}}
    TILTS = TestBendingPlane.TILTS
    # Straight, a turn to the left, one of radius 150 to the right, straight: a sketch draws every arc counterclockwise,
    # so the path follows the second one backwards.
    ENDS = ((0, 0), (300, 0), (400, 100), (550, 250), (650, 250))

    setUp = TestBendingPlane.setUp

    def sketch(self, rotation=App.Rotation(), backwards=()):
        sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        curves = [
            Part.LineSegment(App.Vector(0, 0, 0), App.Vector(300, 0, 0)),
            Part.ArcOfCircle(Part.Circle(App.Vector(300, 100, 0), self.Z, 100), -QUARTER, 0),
            Part.ArcOfCircle(Part.Circle(App.Vector(550, 100, 0), self.Z, 150), QUARTER, 2 * QUARTER),
            Part.LineSegment(App.Vector(550, 250, 0), App.Vector(650, 250, 0)),
        ]
        for index in backwards:
            curves[index] = Part.LineSegment(curves[index].EndPoint, curves[index].StartPoint)
        for curve in curves:
            sketch.addGeometry(curve, False)
        sketch.Placement = App.Placement(App.Vector(10, 20, 30), rotation)
        self.doc.recompute()
        return sketch

    def make(self, sketch, section=None, names=(), **kwargs):
        """The profiles in the order of the path: a sketch numbers its edges by the way it is drawn."""
        profiles = profile_factory.make_profile(
            [(sketch, list(names))], **(section or self.BAR), one_piece=False, **kwargs
        )
        self.doc.recompute()
        local = sketch.Placement.inverse()
        return sorted(profiles, key=lambda p: local.multVec(sketch.getSubObject(p.Target[1][0]).CenterOfMass).x)

    def end(self, profile, sketch, index):
        """Corners of ``profile`` at the end ``index`` of the path, in the sketch."""
        point = App.Vector(*self.ENDS[index], 0)
        ahead = App.Vector(0, 1, 0) if index == 2 else self.X
        place = sketch.Placement.inverse()
        corners = [place.multVec(vertex.Point) - point for vertex in profile.Shape.Vertexes]
        return sorted(
            tuple(round(value, 4) + 0.0 for value in corner)
            for corner in corners
            if abs(corner.dot(ahead)) < 1e-5 and corner.Length < 90
        )

    def assert_match(self, profiles, sketch):
        for index, (one, other) in enumerate(zip(profiles, profiles[1:]), 1):
            self.assertEqual((one.getStatusString(), other.getStatusString()), ("Valid", "Valid"))
            corners = self.end(one, sketch, index)
            self.assertGreaterEqual(len(corners), 6)
            self.assertEqual(corners, self.end(other, sketch, index), f"joint {index}")

    def test_the_ends_match_in_every_sketch(self):
        angle = TestBendingPlane.ANGLE
        for name, rotation in self.TILTS.items():
            for section, kwargs in ((self.BAR, {}), (angle, {}), (angle, TestBendingPlane.KWARGS)):
                for backwards in ((), (0,), (3,), (0, 3)):
                    with self.subTest(tilt=name, backwards=backwards, section=section["family"], **kwargs):
                        sketch = self.sketch(rotation, backwards)
                        profiles = self.make(sketch, section, **kwargs)
                        self.assert_match(profiles, sketch)
                        self.assertAlmostEqual(profiles[0].Length.Value, 300, places=4)
                        self.assertAlmostEqual(profiles[3].Length.Value, 100, places=4)

    def assert_as_one_piece(self, profiles, path, section, **kwargs):
        """Each corner of ``profiles`` is one of the piece bent over them all, and their lengths add up to its own."""
        (whole,) = profile_factory.make_profile([(path, [])], **section, **kwargs)
        self.doc.recompute()
        self.assertEqual(whole.getStatusString(), "Valid")
        self.assertAlmostEqual(sum(p.Length.Value for p in profiles), whole.Length.Value, places=4)
        corners = whole.Shape.Vertexes
        for profile in profiles:
            self.assertEqual(profile.getStatusString(), "Valid")
            for vertex in profile.Shape.Vertexes:
                self.assertLess(min((vertex.Point - corner.Point).Length for corner in corners), 1e-4)

    def test_the_pieces_are_those_of_the_one_bent_piece(self):
        """W4: whatever the tilt and the sense the edges are drawn in, also along a path in space."""
        angle = TestBendingPlane.ANGLE
        for name, rotation in self.TILTS.items():
            for kwargs in ({}, TestBendingPlane.KWARGS, {"mirror_v": True, "alignment": ("Right", "Bottom")}):
                for backwards in ((), (0,), (3,), (0, 3)):
                    with self.subTest(tilt=name, backwards=backwards, **kwargs):
                        sketch = self.sketch(rotation, backwards)
                        self.assert_as_one_piece(self.make(sketch, angle, **kwargs), sketch, angle, **kwargs)
        for backwards in itertools.product((False, True), repeat=5):
            with self.subTest(space=backwards):
                path = self.space(backwards)
                profiles = profile_factory.make_profile(
                    [(path, [])], **angle, **TestBendingPlane.KWARGS, one_piece=False
                )
                self.doc.recompute()
                self.assert_as_one_piece(profiles, path, angle, **TestBendingPlane.KWARGS)

    def space(self, backwards=(False,) * 5):
        """Straight, a turn, straight, a turn out of the plane of the first one, straight."""
        point, ahead, axis, edges = App.Vector(), App.Vector(self.X), App.Vector(self.Z), []
        for size, turn, roll in ((200, 90, 0), (150, 70, 40), (120, 0, 0)):
            ends = [point, point + ahead * size]
            edges.append(("line", ends))
            point = ends[1]
            if turn:
                axis = App.Rotation(ahead, roll).multVec(axis)
                center = point + axis.cross(ahead) * 100
                ends = [App.Rotation(axis, turn * k).multVec(point - center) + center for k in (0, 0.5, 1)]
                edges.append(("arc", ends))
                point, ahead = ends[2], App.Rotation(axis, turn).multVec(ahead)
        shapes = []
        for (kind, ends), back in zip(edges, backwards):
            ends = ends[::-1] if back else ends
            shapes.append(Part.makeLine(*ends) if kind == "line" else Part.Arc(*ends).toShape())
        path = self.doc.addObject("Part::Feature", "Space")
        path.Shape = Part.Compound(shapes)
        path.Placement = App.Placement(App.Vector(3, 2, 1), self.TILTS["xy 40"])
        return path

    def test_a_piece_whose_joint_breaks_stands_alone_and_says_so_once(self):
        """W3, W6: it goes on with the bends it is still joined to; with none it is a profile like any other."""
        sketch = self.sketch(self.TILTS["xy 40"])
        profiles = self.make(sketch, **TestBendingPlane.KWARGS)
        edge = profiles[0].Target[1][0]
        self.doc.UndoMode = 1
        # The straight at the start leaves the arc by 3 degrees: none of its bends is left.
        self.doc.openTransaction("break")
        sketch.moveGeometry(0, 1, App.Vector(0, 15, 0))
        with patch.object(App.Console, "PrintWarning") as warn:
            self.doc.recompute()
        told = [str(call) for call in warn.call_args_list if profiles[0].Label in str(call)]
        self.assertEqual(len(told), 1, told)
        self.assertNotIn("BendEdge", profiles[0].PropertiesList)
        self.assertNotIn("BendRoll", profiles[0].PropertiesList)
        (alone,) = self.make(sketch, names=(edge,), **TestBendingPlane.KWARGS)
        straight = profiles[0].Shape.BoundBox
        self.assertEqual(profiles[0].getStatusString(), "Valid")
        self.assertAlmostEqual(alone.Length.Value, profiles[0].Length.Value, places=6)
        self.assertAlmostEqual(alone.Shape.BoundBox.DiagonalLength, straight.DiagonalLength, places=4)
        # The other three match as before.
        for index, (one, other) in enumerate(zip(profiles[1:], profiles[2:]), 2):
            self.assertIn("BendEdge", one.PropertiesList)
            self.assertEqual(self.end(one, sketch, index), self.end(other, sketch, index))
        with patch.object(App.Console, "PrintWarning") as warn:
            profiles[0].touch()
            self.doc.recompute()
        self.assertFalse([call for call in warn.call_args_list if profiles[0].Label in str(call)])
        self.doc.removeObject(alone.Name)
        self.doc.commitTransaction()
        self.doc.undo()
        self.doc.recompute()
        self.assertIn("BendEdge", profiles[0].PropertiesList)
        self.assert_match(profiles, sketch)

    def test_an_arc_moved_to_another_path_lies_on_its_own_plane(self):
        path, other = self.space(), self.sketch(self.TILTS["x 30"])
        second = profile_factory.make_profile([(path, [])], **self.BAR, one_piece=False)[3]
        self.doc.recompute()
        edge = next(p.Target[1][0] for p in self.make(other) if hasattr(p, "BendRadius"))
        second.Target = (other, [edge])
        second.AttachmentSupport = [(other, edge)]
        self.doc.recompute()
        self.assertEqual(second.getStatusString(), "Valid")
        self.assertNotIn("BendEdge", second.PropertiesList)
        up = second.Placement.Rotation.multVec(App.Vector(0, 1, 0))
        self.assertAlmostEqual(up.dot(other.Placement.Rotation.multVec(self.Z)), 1, places=6)

    def test_bevels_and_describe_name_the_ends_of_the_marks(self):
        """L31: end A is where the mark A is, also on a straight attached at its first end."""
        seen = set()
        for backwards in ((), (0,), (3,)):
            sketch = self.sketch(self.TILTS["x 30"], backwards)
            for profile in self.make(sketch)[::3]:
                seen.add(profile.MapReversed)
                with self.subTest(backwards=backwards, edge=profile.Target[1][0]):
                    profile.BevelACutY = 30.0
                    self.doc.recompute()
                    local = profile.Placement.inverse()
                    mark = App.Vector(*profile.ViewObject.Proxy.p1_tr.translation.getValue())
                    square = [
                        face for face in profile.Shape.Faces
                        if isinstance(face.Surface, Part.Plane)
                        and abs(local.Rotation.multVec(face.normalAt(0, 0)).z) > 0.999
                    ]  # fmt: skip
                    self.assertEqual(len(square), 1)
                    self.assertGreater(abs(local.multVec(square[0].CenterOfMass).z - mark.z), 50)
                    told = describe(profile)
                    self.assertEqual([len(told["ends"][end]) for end in "AB"], [1, 0])
                    self.assertLess(
                        (App.Vector(*told["path"]["points"]["A"]) - profile.Placement.multVec(mark)).Length, 1e-3
                    )
        self.assertEqual(seen, {False, True})

    def test_the_order_of_the_picks_does_not_matter(self):
        sketch = self.sketch(self.TILTS["xy 40"], (0,))
        expected = [profile.Placement for profile in self.make(sketch)]
        for names in (("Edge3", "Edge1", "Edge4", "Edge2"), ("Edge2", "Edge4", "Edge1", "Edge3")):
            profiles = self.make(sketch, names=names)
            self.assert_match(profiles, sketch)
            for profile, placement in zip(profiles, expected):
                self.assertTrue(profile.Placement.isSame(placement, 1e-9))

    def test_straights_without_a_bend_are_as_they_were(self):
        """Preserved: picked alone, or in a chain of straight edges, whatever the sense they are drawn in."""
        for backwards in ((), (0, 3)):
            sketch = self.sketch(self.TILTS["xy 40"], backwards)
            edges = [p.Target[1][0] for p in self.make(sketch)[::3]]
            for profile in (*self.make(sketch, names=edges), *self.make(sketch, names=edges[:1])):
                self.assertEqual((profile.MapPathParameter, profile.MapReversed), (1, False))
                self.assertNotIn("BendEdge", profile.PropertiesList)
                self.assertNotIn("BendRoll", profile.PropertiesList)

    def test_the_marks_of_the_ends_are_where_the_offsets_act(self):
        sketch = self.sketch(self.TILTS["x 30"], (3,))
        for profile in self.make(sketch):
            profile.OffsetA = 30.0
            self.doc.recompute()
            mark = profile.Placement.multVec(App.Vector(*profile.ViewObject.Proxy.p1_tr.translation.getValue()))
            box = profile.Shape.copy()
            self.assertLess(box.distToShape(Part.Vertex(mark))[0], 25)
            self.assertLess(profile.Placement.inverse().multVec(mark).z, -15)

    def test_the_pieces_follow_the_sketch(self):
        """Tilted and edited later, undone, and off that bend once its edge is no arc any more."""
        self.doc.UndoMode = 1
        sketch = self.sketch()
        profiles = self.make(sketch, **TestBendingPlane.KWARGS)
        self.assertEqual(set(profiles[0].BendEdge[1]), {"Edge1", "Edge2", "Edge3", "Edge4"})
        for name in ("xy 40", "YZ", "flat", "x 130", "XZ"):
            with self.subTest(tilt=name):
                before = [App.Placement(profile.Placement) for profile in profiles]
                self.doc.openTransaction("tilt")
                sketch.Placement = App.Placement(App.Vector(1, 2, 3), self.TILTS[name])
                self.doc.recompute()
                self.doc.commitTransaction()
                self.assert_match(profiles, sketch)
                self.doc.undo()
                for profile, placement in zip(profiles, before):
                    self.assertTrue(profile.Placement.isSame(placement, 1e-9))
                self.doc.redo()
                self.doc.recompute()
                self.assert_match(profiles, sketch)
        for name, value in (("RotationAngle", 40.0), ("OffsetX", 2.0), ("AnchorX", "Right"), ("MirrorH", False)):
            for profile in profiles:
                setattr(profile, name, value)
        self.doc.recompute()
        self.assert_match(profiles, sketch)
        sketch.delGeometry(1)
        self.doc.recompute()
        # Upright, as a straight profile made now would be.
        self.assertNotIn("BendRoll", profiles[0].PropertiesList)
        self.assertNotIn("BendEdge", profiles[0].PropertiesList)
        self.assertEqual(profiles[0].getStatusString(), "Valid")
        self.assertAlmostEqual(profiles[0].Length.Value, 300, places=4)

    def test_reopened_and_copied(self):
        sketch = self.sketch(self.TILTS["xy 40"], (0,))
        profiles = self.make(sketch, **TestBendingPlane.KWARGS)
        self.assert_match(profiles, sketch)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "welded.FCStd")
        self.doc.saveAs(path)
        names = [obj.Name for obj in (sketch, *profiles)]
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        opened = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(opened) if opened in App.listDocuments() else None)
        sketch, *profiles = (self.doc.getObject(name) for name in names)
        self.assert_match(profiles, sketch)
        copied, *copies = self.doc.copyObject([sketch, *profiles], False)
        self.assertEqual(copies[0].BendEdge[0], copied)
        for turned in (sketch, copied):
            turned.Placement = App.Placement(App.Vector(), self.TILTS["x 30"])
        self.doc.recompute()
        self.assert_match(profiles, sketch)
        self.assert_match(copies, copied)


if __name__ == "__main__":
    unittest.main()
