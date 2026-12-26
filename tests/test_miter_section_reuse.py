"""A profile section is sliced once while its inputs stay the same, and never reused after one of them changes."""

import unittest
from unittest.mock import patch

import FreeCAD as App
import Part
from test_end_miter_geometry import CENTER, CHAINED, MiterFixture, polar

from freecad.maxproframe import miter_geometry
from freecad.maxproframe.describe import describe
from freecad.maxproframe.miter_geometry import Member

TURNED = (CHAINED[0], ((0, 0, 0), polar(300, 60)))


def count_slices():
    """Patch the function slicing a profile with one that counts its calls."""
    return patch.object(miter_geometry, "_slice", wraps=miter_geometry._slice)


def numbers(vector):
    return [vector.x, vector.y, vector.z]


def box_numbers(shape):
    box = shape.BoundBox
    return [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]


def planes_of(miter):
    """Every number of the miter planes of ``miter``, their sections included."""
    values = []
    for plane in miter.Proxy.miter_planes(miter):
        section = plane.section
        values += numbers(plane.origin) + numbers(plane.normal) + numbers(plane.inward) + [plane.cut_angle()]
        values += [section.Area] + numbers(section.CenterOfMass) + box_numbers(section)
    return values


class CornerFixture(MiterFixture):
    def corner(self, edges=CHAINED):
        """(sketch, profiles, miters) of a corner in the current document."""
        profiles, miters = self.miter_pair(edges, CENTER, CENTER)
        return profiles[0].Target[0], profiles, miters

    def use_document(self, name):
        self.doc = App.newDocument(name)
        self.addCleanup(App.closeDocument, self.doc.Name)

    def assert_numbers(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for index, (value, other) in enumerate(zip(actual, expected, strict=True)):
            self.assertAlmostEqual(value, other, places=5, msg=f"number {index}: {actual} != {expected}")

    def assert_same_corner(self, miters, others):
        for miter, other in zip(miters, others, strict=True):
            self.assertEqual(miter.getStatusString(), "Valid")
            self.assertEqual(other.getStatusString(), "Valid")
            self.assert_numbers(planes_of(miter), planes_of(other))
            self.assert_numbers(
                [miter.Shape.Volume] + box_numbers(miter.Shape), [other.Shape.Volume] + box_numbers(other.Shape)
            )
            self.assertEqual(
                (miter.CuttingAngleA, miter.CuttingAngleB, miter.Length),
                (other.CuttingAngleA, other.CuttingAngleB, other.Length),
            )


class TestSectionReuse(CornerFixture):
    def test_an_unchanged_corner_is_not_sliced_again(self):
        _, _, miters = self.corner()
        before = [planes_of(miter) for miter in miters]
        with count_slices() as sliced:
            descriptions = [describe(miter)["ends"] for miter in miters]
            again = [describe(miter)["ends"] for miter in miters]
            for miter in miters:
                miter.touch()
            self.doc.recompute()
            self.assertEqual(sliced.call_count, 0)
            self.assertEqual(descriptions, again)
            for miter, planes in zip(miters, before, strict=True):
                self.assert_numbers(planes_of(miter), planes)

    def test_a_new_corner_slices_each_profile_once(self):
        with count_slices() as sliced:
            self.corner()
        self.assertEqual(sliced.call_count, 2)

    def test_changing_one_profile_slices_only_that_one_again(self):
        _, (first, _), _ = self.corner()
        first.ProfileWidth = 40.0
        with count_slices() as sliced:
            self.doc.recompute()
        self.assertEqual(sliced.call_count, 1)

    def test_the_sections_kept_are_bounded(self):
        line = Part.makeLine(App.Vector(5, 5, -10), App.Vector(5, 5, 30))
        boxes = [Part.makeBox(10, 10, 20) for _ in range(miter_geometry.SECTIONS_KEPT + 1)]
        for box in boxes:
            Member(line, box)
        with count_slices() as sliced:
            Member(line, boxes[-1])
            self.assertEqual(sliced.call_count, 0)
            Member(line, boxes[0])
            self.assertEqual(sliced.call_count, 1)

    def test_changing_a_returned_section_leaves_the_next_one_as_it_was(self):
        line = Part.makeLine(App.Vector(5, 5, -10), App.Vector(5, 5, 30))
        box = Part.makeBox(10, 10, 20)
        for _ in range(2):
            section = Member(line, box).section
            self.assertLess(section.getTolerance(1), 0.1)
            section.fixTolerance(0.5)
            self.assertAlmostEqual(section.getTolerance(1), 0.5)


class TestSectionInvalidation(CornerFixture):
    """A corner changed after its sections were taken is the corner built from scratch with the final values."""

    def set_path(self, sketch, edges):
        for index, (a, b) in enumerate(edges):
            sketch.moveGeometry(index, 1, App.Vector(*a))
            sketch.moveGeometry(index, 2, App.Vector(*b))

    def check(self, change, edges=CHAINED, moves_planes=True):
        """Apply ``change(sketch, first profile, second profile)`` to a made corner and to one with no miters yet."""
        sketch, profiles, miters = self.corner()
        before = [planes_of(miter) for miter in miters]
        change(sketch, *profiles)
        self.doc.recompute()
        changed = [planes_of(miter) for miter in miters]
        # A section kept by mistake would be the same in both corners: the change must show in the planes too.
        if moves_planes:
            self.assertNotEqual([round(n, 4) for n in changed[0]], [round(n, 4) for n in before[0]])

        self.use_document("FromScratch")
        sketch = self.make_sketch(*edges)
        others = [self.make_profile(sketch, f"Edge{n}", **CENTER) for n in (1, 2)]
        change(sketch, *others)
        self.doc.recompute()
        scratch = self.make_miter(others[0], others[1]), self.make_miter(others[1], others[0])
        self.doc.recompute()
        self.assert_same_corner(miters, scratch)

    def test_size(self):
        def change(_, first, second):
            for profile in (first, second):
                profile.ProfileWidth = 30.0
                profile.ProfileHeight = 40.0

        self.check(change)

    def test_offsets(self):
        # The path ends stay, and so do the planes; the bodies change.
        def change(_, first, second):
            first.OffsetA = -20.0
            second.OffsetB = 35.0

        self.check(change, moves_planes=False)

    def test_an_offset_that_moves_the_body_off_the_path_midpoint(self):
        def change(_, first, second):
            first.OffsetB = -150.0

        self.check(change, moves_planes=False)

    def test_rotation(self):
        def change(_, first, second):
            first.RotationAngle = 30.0
            second.RotationAngle = 30.0

        self.check(change)

    def test_path_edge(self):
        self.check(lambda sketch, *_: self.set_path(sketch, TURNED), edges=TURNED)

    def test_placement(self):
        placement = App.Placement(App.Vector(30, -40, 50), App.Rotation(App.Vector(1, 2, 3), 35))

        def change(sketch, *_):
            sketch.Placement = placement

        self.check(change)

    def test_a_profile_moved_without_a_recompute(self):
        # Moving a body keeps its geometry and changes only the location of its shape.
        _, (first, _), (miter, _) = self.corner()
        before = miter.Proxy.miter_planes(miter)[0]
        first.MapMode = "Deactivated"
        first.Placement = App.Placement(App.Vector(0, 0, 10), App.Rotation()).multiply(first.Placement)
        moved = miter.Proxy.miter_planes(miter)[0]
        self.assert_numbers(numbers(moved.origin - before.origin), [0, 0, 5])
        self.assert_numbers(numbers(moved.section.CenterOfMass - before.section.CenterOfMass), [0, 0, 10])

    def test_a_body_taken_off_its_path_fails_and_comes_back(self):
        _, (first, _), miters = self.corner()
        before = [planes_of(miter) for miter in miters]
        first.OffsetA, first.OffsetB = 300.0, -250.0
        self.doc.recompute()
        for miter in miters:
            self.assertIn("does not cross its own path", miter.getStatusString())
        first.OffsetA = first.OffsetB = 50.0
        self.doc.recompute()
        for miter, planes in zip(miters, before, strict=True):
            self.assertEqual(miter.getStatusString(), "Valid")
            self.assert_numbers(planes_of(miter), planes)

    def test_another_path_through_the_same_body(self):
        box = Part.makeBox(10, 10, 20)
        for start, end, center in (
            ((5, 5, -10), (5, 5, 30), (5, 5, 10)),
            ((5, 5, -10), (5, 5, 40), (5, 5, 15)),
            ((-10, 5, 10), (20, 5, 10), (5, 5, 10)),
        ):
            section = Member(Part.makeLine(App.Vector(*start), App.Vector(*end)), box).section
            self.assert_numbers(numbers(section.CenterOfMass), center)
            self.assertAlmostEqual(section.Area, 100.0 if start[2] < 0 else 200.0, places=5)

    def test_undo_and_redo(self):
        _, (first, second), miters = self.corner()

        def state():
            return [planes_of(miter) + [miter.Shape.Volume] + box_numbers(miter.Shape) for miter in miters]

        self.doc.UndoMode = 1
        before = state()
        self.doc.openTransaction("Resize")
        for profile in (first, second):
            profile.ProfileWidth = 30.0
        self.doc.recompute()
        self.doc.commitTransaction()
        after = state()
        self.assertNotAlmostEqual(before[0][10], after[0][10], places=2)  # The section area.
        for step, expected in ((self.doc.undo, before), (self.doc.redo, after), (self.doc.undo, before)):
            step()
            for recompute in (False, True):
                if recompute:
                    self.doc.recompute()
                for actual, wanted in zip(state(), expected, strict=True):
                    self.assert_numbers(actual, wanted)

    def test_two_documents_with_the_same_object_names(self):
        _, first_profiles, first = self.corner()
        self.use_document("SameNames")
        _, second_profiles, second = self.corner()
        self.assertEqual([obj.Name for obj in first], [obj.Name for obj in second])
        for profile in second_profiles:
            profile.ProfileWidth = profile.ProfileHeight = 30.0
        self.doc.recompute()
        areas = {50.0: 50.0**2 - 46.0**2, 30.0: 30.0**2 - 26.0**2}
        for _ in range(2):
            for miters, size in ((first, 50.0), (second, 30.0)):
                for miter in miters:
                    self.assertAlmostEqual(miter.Proxy.miter_planes(miter)[0].section.Area, areas[size], places=5)


if __name__ == "__main__":
    unittest.main()
