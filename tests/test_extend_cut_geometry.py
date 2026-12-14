"""Extend Cut: the profile end nearest the target plane ends on that plane, extended or cut."""

import unittest

import FreeCAD as App
import Part
from miter_helpers import use_language
from test_end_miter_geometry import CENTER
from test_notch_geometry import TrimFixture

from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.cut_ends import cut_ends

# The target runs along Y at X = 400: its faces lie on X = 375 and X = 425.
TARGET_EDGE = ((400, -200, 0), (400, 200, 0))
NEAR, FAR = 375.0, 425.0


class ExtendCutFixture(TrimFixture):
    def setUp(self):
        super().setUp()
        # Error texts are translated: pin English whatever an earlier test left active.
        use_language(self, "English", "en_US")

    def target(self):
        return self.make_profile(self.make_sketch(TARGET_EDGE), "Edge1", **CENTER)

    def profile(self, a, b):
        """A profile on the X axis with no end offsets: its body runs exactly from a to b."""
        return self.make_profile(self.make_sketch(((a, 0, 0), (b, 0, 0))), "Edge1", extension=0.0, **CENTER)

    def extend_cut(self, body, target, subs=(), gap=0.0):
        obj = make_extend_cut_profile(body, (target, tuple(subs)), gap)
        self.doc.recompute()
        return obj

    def valid_extend_cut(self, body, target, subs=(), gap=0.0):
        obj = self.extend_cut(body, target, subs, gap)
        self.assertEqual(obj.getStatusString(), "Valid")
        self.assertTrue(obj.Shape.isValid())
        return obj

    def assert_runs(self, obj, x_min, x_max):
        box = obj.Shape.BoundBox
        self.assertAlmostEqual(box.XMin, x_min, places=5)
        self.assertAlmostEqual(box.XMax, x_max, places=5)
        self.assertAlmostEqual(obj.Length.Value, x_max - x_min, places=5)
        # The volume follows the length: nothing is left past the plane.
        body = obj.TrimmedBody.Shape
        self.assertAlmostEqual(obj.Shape.Volume, body.Volume / body.BoundBox.XLength * (x_max - x_min), places=3)

    def assert_invalid(self, obj, text):
        self.assertFalse(obj.isValid())
        self.assertIn(text, obj.getStatusString())


class TestExtendCutGeometry(ExtendCutFixture):
    def test_a_short_profile_is_extended_up_to_the_face(self):
        target = self.target()
        body = self.profile(0, 300)
        obj = self.valid_extend_cut(body, target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
        self.assertEqual(obj.TrimmedProfileType, "Extend Cut")
        self.assert_runs(obj, 0.0, NEAR)

    def test_a_long_profile_is_cut_at_the_face(self):
        target = self.target()
        body = self.profile(0, 500)
        obj = self.valid_extend_cut(body, target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
        self.assert_runs(obj, 0.0, NEAR)

    def test_the_end_nearest_the_plane_moves_whatever_the_edge_direction(self):
        cases = {
            "end of a profile before the target": ((0, 300), App.Vector(-1, 0, 0), (0.0, NEAR)),
            "start of a reversed profile before the target": ((300, 0), App.Vector(-1, 0, 0), (0.0, NEAR)),
            "start of a profile after the target": ((600, 1000), App.Vector(1, 0, 0), (FAR, 1000.0)),
            "end of a reversed profile after the target": ((1000, 600), App.Vector(1, 0, 0), (FAR, 1000.0)),
        }
        for name, ((a, b), direction, (x_min, x_max)) in cases.items():
            with self.subTest(name):
                target = self.target()
                obj = self.valid_extend_cut(self.profile(a, b), target, (self.face_towards(target, direction),))
                self.assert_runs(obj, x_min, x_max)

    def test_the_gap_moves_the_end_back_from_the_plane(self):
        target = self.target()
        face = self.face_towards(target, App.Vector(-1, 0, 0))
        short = self.valid_extend_cut(self.profile(0, 300), target, (face,), gap=5.0)
        self.assertAlmostEqual(short.TrimGap.Value, 5.0)
        self.assert_runs(short, 0.0, NEAR - 5.0)
        long = self.valid_extend_cut(self.profile(0, 500), target, (face,), gap=5.0)
        self.assert_runs(long, 0.0, NEAR - 5.0)

    def test_a_whole_profile_target_uses_its_face_seen_from_the_far_end(self):
        cases = {
            "short profile before the target": ((0, 300), (0.0, NEAR)),
            "long profile through the target": ((0, 500), (0.0, NEAR)),
            "profile after the target": ((1000, 600), (FAR, 1000.0)),
        }
        for name, ((a, b), (x_min, x_max)) in cases.items():
            with self.subTest(name):
                obj = self.valid_extend_cut(self.profile(a, b), self.target())
                # A link to a whole object is stored with an empty sub-element name.
                self.assertEqual(obj.TrimmingBoundary, [(obj.TrimmingBoundary[0][0], ("",))])
                self.assert_runs(obj, x_min, x_max)

    def test_an_explicit_face_target_is_used_even_past_the_near_face(self):
        target = self.target()
        obj = self.valid_extend_cut(self.profile(0, 300), target, (self.face_towards(target, App.Vector(1, 0, 0)),))
        self.assert_runs(obj, 0.0, FAR)

    def test_a_profile_in_a_placed_part_ends_on_the_face_where_it_really_is(self):
        target = self.target()
        body = self.profile(0, 300)
        self.in_placed_part(body, App.Vector(100, 0, 0))
        obj = self.valid_extend_cut(body, target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
        # The Part moves the profile 100 mm along X: it ends at x = NEAR in the document, NEAR - 100 in the Part.
        self.assertAlmostEqual(obj.Shape.BoundBox.XMax, NEAR - 100.0, places=5)
        other = self.profile(0, 300)
        self.in_placed_part(other, App.Vector(100, 0, 0))
        whole = self.valid_extend_cut(other, target)
        self.assertAlmostEqual(whole.Shape.BoundBox.XMax, NEAR - 100.0, places=5)

    def test_a_target_in_a_placed_part_is_seen_where_it_really_is(self):
        target = self.target()
        self.in_placed_part(target, App.Vector(100, 0, 0))
        face = self.valid_extend_cut(self.profile(0, 300), target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
        whole = self.valid_extend_cut(self.profile(0, 300), target)
        self.assertAlmostEqual(face.Shape.BoundBox.XMax, NEAR + 100.0, places=5)
        self.assertAlmostEqual(whole.Shape.BoundBox.XMax, NEAR + 100.0, places=5)

    def test_nested_parts_add_their_placements(self):
        target, body = self.target(), self.profile(0, 300)
        outer = self.doc.addObject("App::Part", "Outer")
        outer.Placement.Base = App.Vector(50, 0, 0)
        outer.addObject(self.in_placed_part(body, App.Vector(50, 0, 0)))
        self.doc.recompute()
        obj = self.valid_extend_cut(body, target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
        self.assertAlmostEqual(self.global_box(obj).XMax, NEAR, places=5)

    def test_a_rotated_part_keeps_a_square_end_on_the_face(self):
        target = self.target()
        body = self.make_profile(self.make_sketch(((0, 0, 0), (0, -300, 0))), "Edge1", extension=0.0, **CENTER)
        part = self.in_placed_part(body, App.Vector())
        part.Placement.Rotation = App.Rotation(App.Vector(0, 0, 1), 90)
        self.doc.recompute()
        obj = self.valid_extend_cut(body, target, (self.face_towards(target, App.Vector(-1, 0, 0)),), gap=5.0)
        self.assertAlmostEqual(self.global_box(obj).XMax, NEAR - 5.0, places=5)
        # The profile axis runs from the cut end: it is end A, as the cut list reads it.
        self.assertEqual((obj.CuttingAngleA, obj.CuttingAngleB), ("@ 0.0", "0.0"))
        self.assertAlmostEqual(obj.Length.Value, 370.0, places=5)

    def test_keep_end_is_choosable_only_where_the_target_really_crosses(self):
        target = self.target()
        far = self.profile(0, 1000)
        self.in_placed_part(far, App.Vector(1000, 0, 0))
        obj = self.valid_extend_cut(far, target)
        self.assertFalse(obj.Proxy.kept_end(obj)[1])
        self.assertAlmostEqual(self.global_box(obj).XMin, FAR, places=5)

    def test_a_flat_face_of_any_surface_type_is_a_target(self):
        # Converted to NURBS, the faces of a box are flat but their surface is not a Part.Plane.
        plate = self.doc.addObject("Part::Feature", "Plate")
        plate.Shape = Part.makeBox(10, 400, 100, App.Vector(NEAR, -200, -50)).toNurbs()
        near = next(
            f"Face{index}"
            for index, face in enumerate(plate.Shape.Faces, start=1)
            if face.normalAt(0, 0).getAngle(App.Vector(-1, 0, 0)) < 1e-6
        )
        self.assertNotIsInstance(plate.Shape.getElement(near).Surface, Part.Plane)
        obj = self.valid_extend_cut(self.profile(0, 300), plate, (near,))
        self.assertAlmostEqual(obj.Shape.BoundBox.XMax, NEAR, places=5)
        whole = self.valid_extend_cut(self.profile(0, 300), plate)
        self.assertAlmostEqual(whole.Shape.BoundBox.XMax, NEAR, places=5)

    def test_a_flat_face_degenerate_at_its_first_parameters_is_a_target(self):
        # A flat triangle as a NURBS: its first row of poles collapses to one point, so the surface
        # parameters (0, 0), where the trims read the face normal, fall on a degenerate corner.
        tip, left, right = (App.Vector(NEAR, y, z) for y, z in ((0, 500), (-400, -300), (400, -300)))
        surface = Part.BSplineSurface()
        surface.buildFromPolesMultsKnots(
            [[tip, tip], [left, right]], [2, 2], [2, 2], [0, 1], [0, 1], False, False, 1, 1
        )
        plate = self.doc.addObject("Part::Feature", "Triangle")
        plate.Shape = Part.Face(surface)
        obj = self.valid_extend_cut(self.profile(0, 300), plate, ("Face1",))
        self.assert_runs(obj, 0.0, NEAR)

    def test_flat_nurbs_faces_whose_parameters_start_past_zero_face_the_right_way(self):
        # Knots 1 to 2: (0, 0) lies off the face, where the extended surface folds over and looks the other way.
        a, b, c, d = (App.Vector(NEAR, y, z) for y, z in ((-100, -100), (100, -100), (-100, 100), (500, 500)))
        surface = Part.BSplineSurface()
        surface.buildFromPolesMultsKnots([[a, c], [b, d]], [2, 2], [2, 2], [1, 2], [1, 2], False, False, 1, 1)
        prism = self.doc.addObject("Part::Feature", "Prism")
        prism.Shape = Part.Face(surface).extrude(App.Vector(FAR - NEAR, 0, 0))
        obj = self.valid_extend_cut(self.profile(0, 300), prism)
        self.assertAlmostEqual(obj.Shape.BoundBox.XMax, NEAR, places=5)

    def test_a_target_in_a_rotated_part_is_seen_where_it_really_is(self):
        # Turned half a turn about Z and moved back 800 mm, the target stays where it was, its faces swapped:
        # its local -X face looks along +X in the document, at x = FAR.
        target = self.target()
        part = self.in_placed_part(target, App.Vector(800, 0, 0))
        part.Placement.Rotation = App.Rotation(App.Vector(0, 0, 1), 180)
        self.doc.recompute()
        face = self.valid_extend_cut(self.profile(0, 300), target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
        self.assert_runs(face, 0.0, FAR)
        whole = self.valid_extend_cut(self.profile(0, 300), target)
        self.assert_runs(whole, 0.0, NEAR)

    def test_bom_angle_and_length_of_a_square_and_a_slanted_end(self):
        target = self.target()
        square = self.valid_extend_cut(self.profile(0, 300), target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
        # The profile axis runs from x = 300 to 0: the cut end is end A, as the cut list reads it.
        self.assertEqual((square.CuttingAngleA, square.CuttingAngleB), ("@ 0.0", "0.0"))
        # A plain face on the plane x + y = 375, at 45 degrees to the profile axis.
        wall = self.doc.addObject("Part::Feature", "Wall")
        corners = [App.Vector(475, -100, -100), App.Vector(275, 100, -100), App.Vector(275, 100, 100)]
        corners += [App.Vector(475, -100, 100), corners[0]]
        wall.Shape = Part.Face(Part.makePolygon(corners))
        slanted = self.valid_extend_cut(self.profile(0, 300), wall, ("Face1",))
        self.assertEqual((slanted.CuttingAngleA, slanted.CuttingAngleB), ("@ 45.0", "0.0"))
        self.assertEqual(cut_ends(slanted)[:2], ("45.0 <50", "0.0"))
        # The long side of the section reaches x = 400, the short side x = 350.
        self.assertAlmostEqual(slanted.Shape.BoundBox.XMax, 400.0, places=5)
        self.assertAlmostEqual(slanted.Length.Value, 400.0, places=5)

    def test_a_single_cut_end_shows_the_cut_and_the_other_end_its_own_bevel(self):
        # The cut end is end A: the extend cut replaces its bevel, end B keeps its own.
        # The solid shows a bevel on both axes as the angles on its faces, the property its settings.
        cases = {
            "bevel on the cut end": ({"BevelACutY": 15.0}, ("@ 0.0", "0.0"), ("0.0", "0.0")),
            "bevel on the other end": ({"BevelBCutY": 15.0}, ("@ 0.0", "15.0"), ("0.0", "15.0 <50")),
            "bevels on both ends": (
                {"BevelACutY": 10.0, "BevelBCutY": 15.0},
                ("@ 0.0", "15.0"),
                ("0.0", "15.0 <50"),
            ),
            "other end cut on both axes": (
                {"BevelBCutY": 10.0, "BevelBCutX": 20.0},
                ("@ 0.0", "10.0 / 20.0"),
                ("0.0", "10.6 <50 + 20.0 <50"),
            ),
            "bevel to one decimal": ({"BevelBCutY": 12.34}, ("@ 0.0", "12.3"), ("0.0", "12.3 <50")),
        }
        for name, (bevels, expected, ends) in cases.items():
            with self.subTest(name):
                target = self.target()
                body = self.profile(0, 300)
                for prop, value in bevels.items():
                    setattr(body, prop, value)
                self.doc.recompute()
                obj = self.valid_extend_cut(body, target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
                self.assertEqual((obj.CuttingAngleA, obj.CuttingAngleB), expected)
                self.assertEqual(cut_ends(obj)[:2], ends)

    def test_a_profile_shortened_past_its_path_midpoint_is_still_cut(self):
        # An offset of more than half the path leaves the path midpoint outside the profile body.
        target = self.target()
        body = self.profile(0, 500)
        body.OffsetB = -300.0
        self.doc.recompute()
        box = body.Shape.BoundBox
        self.assertAlmostEqual(box.XLength, 200.0, places=5)
        self.assertFalse(box.XMin <= 250.0 <= box.XMax)
        obj = self.valid_extend_cut(body, target, (self.face_towards(target, App.Vector(-1, 0, 0)),))
        # OffsetB moves the path start: the body runs from x = 300 to 500, and the near face cuts it there.
        self.assert_runs(obj, 300.0, NEAR)

    def test_a_non_planar_face_target_is_an_error(self):
        tube = self.doc.addObject("Part::Feature", "Tube")
        tube.Shape = Part.makeCylinder(10, 100, App.Vector(400, 0, -50))
        lateral = next(
            f"Face{index}"
            for index, face in enumerate(tube.Shape.Faces, start=1)
            if isinstance(face.Surface, Part.Cylinder)
        )
        obj = self.extend_cut(self.profile(0, 300), tube, (lateral,))
        self.assert_invalid(obj, f"the target face {lateral} of {tube.Label} is not planar")

    def test_a_target_plane_parallel_to_the_axis_is_an_error(self):
        target = self.target()
        top = self.face_towards(target, App.Vector(0, 0, 1))
        obj = self.extend_cut(self.profile(0, 300), target, (top,))
        self.assert_invalid(obj, "the target plane is parallel to the profile axis")

    def test_a_whole_profile_target_the_axis_does_not_cross_is_an_error(self):
        aside = self.make_profile(self.make_sketch(((0, 200, 0), (300, 200, 0))), "Edge1", **CENTER)
        obj = self.extend_cut(self.profile(0, 300), aside)
        self.assert_invalid(obj, f"the profile axis crosses no face of {aside.Label}")


if __name__ == "__main__":
    unittest.main()
