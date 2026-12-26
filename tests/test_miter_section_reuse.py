"""A profile section is sliced once while its inputs stay the same, and never reused after one of them changes.

Only the current shape of each live profile is kept for it.
"""

import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import FreeCAD as App
import Part
from test_end_miter_geometry import CENTER, CHAINED, MiterFixture, polar

from freecad.maxproframe import miter_geometry
from freecad.maxproframe.describe import describe
from freecad.maxproframe.miter_geometry import Member
from freecad.maxproframe.trimmed_profile import ensure_observer

TURNED = (CHAINED[0], ((0, 0, 0), polar(300, 60)))


def count_slices():
    """Patch the function slicing a profile with one that counts its calls."""
    return patch.object(miter_geometry, "_slice", wraps=miter_geometry._slice)


def kept_shapes(doc_name):
    """{profile name: shape} of the shapes kept with their sections for the profiles of a document."""
    return {name: shape for (doc, name), (shape, _) in miter_geometry.SECTIONS.items() if doc == doc_name}


class SameHash:
    """Stands for ``shape`` with the hash of every other ``SameHash`` (FreeCAD gives a null subclass of Part.Shape)."""

    def __init__(self, shape):
        self.shape = shape

    def __getattr__(self, name):
        return getattr(self.shape, name)

    def hashCode(self, *_):
        return 1

    def isEqual(self, other):
        return self.shape.isEqual(other.shape)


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

    def owner(self):
        """An object standing for the profile a ``Member`` is built for, released as one is."""
        ensure_observer()
        return self.doc.addObject("Part::Feature", "Owner")

    def assert_kept(self, *profiles):
        """The current shape of each of ``profiles`` is all that is kept for the current document."""
        kept = kept_shapes(self.doc.Name)
        self.assertEqual(sorted(kept), sorted(profile.Name for profile in profiles))
        for profile in profiles:
            self.assertTrue(kept[profile.Name].isEqual(profile.Shape), profile.Name)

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

    def test_the_sections_kept_for_a_shape_are_bounded(self):
        owner, box = self.owner(), Part.makeBox(10, 10, 100)
        lines = [
            Part.makeLine(App.Vector(5, 5, 0), App.Vector(5, 5, 20 + 2 * index))
            for index in range(miter_geometry.SECTIONS_PER_PROFILE + 1)
        ]
        for line in lines:
            Member(line, box, owner)
        with count_slices() as sliced:
            Member(lines[-1], box, owner)
            self.assertEqual(sliced.call_count, 0)
            Member(lines[0], box, owner)
            self.assertEqual(sliced.call_count, 1)

    def test_changing_a_returned_section_leaves_the_next_one_as_it_was(self):
        line = Part.makeLine(App.Vector(5, 5, -10), App.Vector(5, 5, 30))
        owner, box = self.owner(), Part.makeBox(10, 10, 20)
        for _ in range(2):
            section = Member(line, box, owner).section
            self.assertLess(section.getTolerance(1), 0.1)
            section.fixTolerance(0.5)
            self.assertAlmostEqual(section.getTolerance(1), 0.5)

    def test_a_reused_section_is_the_one_of_a_direct_slice(self):
        sketch, (first, _), _ = self.corner()
        edge = sketch.getSubObject("Edge1")
        direct = Member(edge, first.Shape).section
        with count_slices() as sliced:
            reused = Member(edge, first.Shape, first).section
            self.assertEqual(sliced.call_count, 0)
        self.assertTrue(direct.ElementMap)
        self.assertEqual(reused.ElementMap, direct.ElementMap)
        self.assertEqual(len(reused.Faces), 1)
        # The outline of the tube and its hole.
        self.assertEqual(len(reused.Wires), 2)
        self.assertAlmostEqual(reused.Area, 50.0**2 - 46.0**2, places=5)
        for kind in ("Faces", "Wires", "Edges"):
            pairs = list(zip(getattr(reused, kind), getattr(direct, kind), strict=True))
            self.assertEqual([a.Orientation for a, _ in pairs], [b.Orientation for _, b in pairs])
            self.assert_numbers([a.Length for a, _ in pairs], [b.Length for _, b in pairs])


class TestSectionsKept(CornerFixture):
    """What is kept: the current shape of each profile of an open document."""

    def test_resizing_a_profile_keeps_only_its_current_shape(self):
        _, profiles, _ = self.corner()
        for size in (30.0, 35.0, 40.0, 45.0, 55.0):
            profiles[0].ProfileWidth = size
            self.doc.recompute()
            self.assert_kept(*profiles)

    def test_a_profile_no_miter_uses_any_more_keeps_no_old_shape(self):
        _, (first, second), miters = self.corner()
        for miter in miters:
            self.doc.removeObject(miter.Name)
        first.ProfileWidth = 30.0
        self.doc.recompute()
        self.assert_kept(second)

    def test_deleting_a_profile_releases_it(self):
        _, (first, second), _ = self.corner()
        self.doc.removeObject(first.Name)
        self.assert_kept(second)

    def test_closing_a_document_releases_its_profiles_only(self):
        first_doc = self.doc
        _, first_profiles, _ = self.corner()
        self.doc = App.newDocument("ClosedSections")
        name = self.doc.Name
        _, profiles, _ = self.corner()
        self.assert_kept(*profiles)
        App.closeDocument(name)
        self.assertEqual(kept_shapes(name), {})
        self.doc = first_doc
        self.assert_kept(*first_profiles)

    def test_a_null_shape_fails_as_a_direct_slice_and_is_not_kept(self):
        line = Part.makeLine(App.Vector(5, 5, -10), App.Vector(5, 5, 30))
        owner = self.owner()
        with self.assertRaises(ValueError) as direct:
            miter_geometry._slice(line, Part.Shape(), 0.0)
        self.assertEqual(str(direct.exception), "Null shape")
        for before in (None, None, Part.makeBox(10, 10, 20)):
            if before is not None:
                Member(line, before, owner)
            for _ in range(2):
                with self.assertRaises(ValueError) as error:
                    Member(line, Part.Shape(), owner)
                self.assertEqual(str(error.exception), "Null shape")
                self.assertEqual(kept_shapes(self.doc.Name), {})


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

        self.assert_same_corner(miters, self.from_scratch(change, edges))

    def from_scratch(self, change, edges=CHAINED):
        """The miters of a corner made in a new document after ``change(sketch, first profile, second profile)``."""
        self.use_document("FromScratch")
        sketch = self.make_sketch(*edges)
        others = [self.make_profile(sketch, f"Edge{n}", **CENTER) for n in (1, 2)]
        change(sketch, *others)
        self.doc.recompute()
        scratch = self.make_miter(others[0], others[1]), self.make_miter(others[1], others[0])
        self.doc.recompute()
        return scratch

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
        owner, box = self.owner(), Part.makeBox(10, 10, 20)
        for start, end, center in (
            ((5, 5, -10), (5, 5, 30), (5, 5, 10)),
            ((5, 5, -10), (5, 5, 40), (5, 5, 15)),
            ((-10, 5, 10), (20, 5, 10), (5, 5, 10)),
        ):
            section = Member(Part.makeLine(App.Vector(*start), App.Vector(*end)), box, owner).section
            self.assert_numbers(numbers(section.CenterOfMass), center)
            self.assertAlmostEqual(section.Area, 100.0 if start[2] < 0 else 200.0, places=5)

    def test_another_shape_with_the_same_hash_is_sliced_again(self):
        line = Part.makeLine(App.Vector(5, 5, -10), App.Vector(5, 5, 30))
        owner = self.owner()
        small, large = SameHash(Part.makeBox(10, 10, 20)), SameHash(Part.makeBox(30, 10, 20))
        self.assertEqual(small.hashCode(), large.hashCode())
        for shape, area in ((small, 100.0), (large, 300.0), (small, 100.0)):
            with count_slices() as sliced:
                self.assertAlmostEqual(Member(line, shape, owner).section.Area, area, places=5)
            self.assertEqual(sliced.call_count, 1)

    def test_undo_and_redo_of_a_deleted_profile(self):
        _, (first, second), miters = self.corner()
        self.doc.UndoMode = 1
        before = [planes_of(miter) for miter in miters]
        name = first.Name
        self.doc.openTransaction("Delete")
        self.doc.removeObject(name)
        self.doc.commitTransaction()
        for _ in range(2):
            self.doc.undo()
            for recompute in (False, True):
                if recompute:
                    self.doc.recompute()
                for miter, planes in zip(miters, before, strict=True):
                    self.assert_numbers(planes_of(miter), planes)
            self.assert_kept(self.doc.getObject(name), second)
            self.doc.redo()
            self.assert_kept(second)

    def test_a_new_document_with_the_names_of_a_closed_one(self):
        _, profiles, _ = self.corner()
        doc_name, names = self.doc.Name, [profile.Name for profile in profiles]
        App.closeDocument(doc_name)
        # The cleanup of the fixture closes this one, by the same name.
        self.doc = App.newDocument(doc_name)
        sketch = self.make_sketch(*CHAINED)
        profiles = [self.make_profile(sketch, f"Edge{n}", **CENTER) for n in (1, 2)]
        self.assertEqual((self.doc.Name, [profile.Name for profile in profiles]), (doc_name, names))
        for profile in profiles:
            profile.ProfileWidth = profile.ProfileHeight = 30.0
        self.doc.recompute()
        miter = self.make_miter(*profiles)
        self.doc.recompute()
        self.assertAlmostEqual(miter.Proxy.miter_planes(miter)[0].section.Area, 30.0**2 - 26.0**2, places=5)
        self.assert_kept(*profiles)

    def test_a_reopened_corner_has_the_same_miters_and_follows_an_edit(self):
        _, profiles, miters = self.corner()
        profile_names, miter_names = [obj.Name for obj in profiles], [obj.Name for obj in miters]
        before = [planes_of(miter) for miter in miters]
        folder = tempfile.mkdtemp(prefix="mpf_miter_sections_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, f"{self.doc.Name}.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        # The cleanup of the fixture closes this one, by the same name.
        self.doc = App.openDocument(path)
        profiles, miters = ([self.doc.getObject(name) for name in names] for names in (profile_names, miter_names))
        for miter, planes in zip(miters, before, strict=True):
            self.assert_numbers(planes_of(miter), planes)

        def change(_, first, second):
            for profile in (first, second):
                profile.ProfileWidth = 30.0

        change(None, *profiles)
        self.doc.recompute()
        self.assert_kept(*profiles)
        self.assert_same_corner(miters, self.from_scratch(change))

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
