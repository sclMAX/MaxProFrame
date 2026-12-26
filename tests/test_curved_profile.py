"""A Profile on an open circular arc is a bent profile: its section swept along the arc (curved profiles T2, S2, S4)."""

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

    def section_area(self):
        """Area of the 40x3.0 section, from a straight profile of it."""
        straight = self.make("Edge2")
        return straight.Shape.Volume / straight.Length.Value

    def end_faces(self, profile, angle):
        """Planar faces of ``profile`` normal to the arc at ``angle`` whose centroid is on the arc there."""
        point, tangent = arc_point(angle), arc_tangent(angle)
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
    def test_markers_sit_at_the_arc_ends(self):
        profile = self.make()
        profile.OffsetA = 50.0
        profile.OffsetB = 20.0
        self.doc.recompute()
        provider = ViewProviderProfile.__new__(ViewProviderProfile)
        self.addCleanup(Gui.Selection.removeObserver, provider)
        provider.attach(profile.ViewObject)
        local = profile.Placement.inverse()
        for marker, point in (
            (provider.p1_tr, arc_point(QUARTER + 50 / RADIUS)),
            (provider.p2_tr, arc_point(-20 / RADIUS)),
        ):
            expected = local.multVec(point)
            value = marker.translation.getValue()
            for index in range(3):
                self.assertAlmostEqual(float(value[index]), expected[index], places=4)


class TestBentPaths(BentCase):
    def test_whole_sketch_of_lines_and_arcs_gives_one_profile_per_edge(self):
        profiles = profile_factory.make_profile([(self.sketch, [])], "Square Hollow", "40x3.0")
        self.doc.recompute()
        self.assertEqual([tuple(profile.Target[1]) for profile in profiles], [("Edge1",), ("Edge2",)])
        self.assertAlmostEqual(profiles[0].Length.Value, RADIUS * QUARTER, places=4)
        self.assertAlmostEqual(profiles[1].Length.Value, 400, places=6)


if __name__ == "__main__":
    unittest.main()
