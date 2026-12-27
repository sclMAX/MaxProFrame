"""Places on a bent piece: from a point or a face to its run and its distance along the neutral axis, and back (T7a)."""

import math
import unittest

import FreeCAD as App
import Part
from test_bent_bevels import OFF, TILTS
from test_bent_cut_list import FLAT, PIPE, SPACE, BentListCase
from test_profile_chain import ANGLE, FRAME, RING, TEARDROP, TUBE

from freecad.maxproframe.bent_axis import BEND_SIDE, CURVED, END, STRAIGHT_SIDE, bent_axis

# Straight 100 along X from the origin, a quarter turn of radius 100 to the left, straight 200 along Y: it ends, at its
# end A, in (200, 300).
STEPS = [100, (100, 90, 0), 200]
QUARTER = 50 * math.pi


class BentLocateCase(BentListCase):
    def assert_point(self, point, expected, places=6):
        for got, value in zip(point, expected):
            self.assertAlmostEqual(got, value, places, (tuple(point), expected))

    def located(self, axis, point):
        found = axis.locate(App.Vector(*point))
        self.assert_point(axis.carry(found.distance).multVec(found.offset), point)
        return found


class LocateTests(BentLocateCase):
    def test_a_straight_profile_has_no_bent_axis(self):
        self.assertIsNone(bent_axis(self.straight(300)))

    def test_a_piece_is_measured_from_its_end_a_along_its_runs(self):
        axis = bent_axis(self.bent(STEPS))
        self.assertAlmostEqual(axis.length, 300 + QUARTER, 6)
        self.assertEqual([stretch.run.bent for stretch in axis.stretches], [False, True, False])
        for stretch, start, length in zip(axis.stretches, (0, 200, 200 + QUARTER), (200, QUARTER, 100)):
            self.assertAlmostEqual(stretch.start, start, 6)
            self.assertAlmostEqual(stretch.length, length, 6)
        half = 100 * math.sqrt(0.5)
        for distance, point, ahead in (
            (0, (200, 300, 0), (0, -1, 0)),
            (50, (200, 250, 0), (0, -1, 0)),
            (200 + QUARTER / 2, (100 + half, 100 - half, 0), (-math.sqrt(0.5), -math.sqrt(0.5), 0)),
            (axis.length, (0, 0, 0), (-1, 0, 0)),
            (-10, (200, 310, 0), (0, -1, 0)),
            (axis.length + 10, (-10, 0, 0), (-1, 0, 0)),
        ):
            with self.subTest(distance=distance):
                frame = axis.carry(distance)
                self.assert_point(frame.Base, point)
                self.assert_point(frame.Rotation.multVec(App.Vector(0, 0, 1)), ahead)
                found = self.located(axis, point)
                self.assertAlmostEqual(found.distance, distance, 6)
                self.assertAlmostEqual(found.offset.Length, 0, 6)

    def test_a_bend_is_measured_on_the_neutral_axis(self):
        """An angle has its centroid away from its path, and its outer leg away from both."""
        piece = self.bent(STEPS, ANGLE)
        section, _, _ = piece.Proxy.bent_parts(piece)
        axis = bent_axis(piece)
        self.assertAlmostEqual(axis.length, piece.Length.Value, 6)
        center = piece.Placement.multVec(section.CenterOfMass)
        radius = center.x - 100  # At end A, straight above the bend: the arc has its center at (100, 100).
        self.assertGreater(abs(radius - 100), 1)
        half = math.sqrt(0.5)
        for out in (80, 100, 130):
            found = self.located(axis, (100 + out * half, 100 - out * half, 5))
            self.assertIs(found.stretch, axis.stretches[1])
            self.assertAlmostEqual(found.distance, 200 + radius * math.pi / 4, 6)

    def test_offsets_count_from_the_ends_they_leave(self):
        for steps in (STEPS, [(100, 90, 0)]):
            for offsets in ((30, 20), (-30, -20)):
                with self.subTest(steps=steps, offsets=offsets):
                    piece = self.bent(steps, ANGLE)
                    piece.OffsetA, piece.OffsetB = offsets
                    self.doc.recompute()
                    axis = bent_axis(piece)
                    self.assertAlmostEqual(axis.length, piece.Length.Value, 6)
                    ends = [face for face in piece.Shape.Faces if axis.locate_face(face).kind == END]
                    distances = sorted(axis.locate_face(face).distance for face in ends)
                    self.assertEqual(len(distances), 2)
                    self.assertAlmostEqual(distances[0], 0, 6)
                    self.assertAlmostEqual(distances[1], axis.length, 6)

    def test_every_vertex_goes_there_and_back(self):
        """On every path, section and tilt, it is the place of the section it is swept from."""
        cases = [(TUBE, place, {}) for place in TILTS.values()]
        cases += [(ANGLE, TILTS["skew"], {}), (FLAT, TILTS["skew"], OFF), (PIPE, TILTS["skew"], {})]
        for section, place, placing in cases:
            with self.subTest(section=section["family"], place=place):
                piece = self.bent(SPACE, section, App.Placement(App.Vector(30, -20, 50), place), **placing)
                axis = bent_axis(piece)
                self.assertAlmostEqual(axis.length, piece.Length.Value, 5)
                face = piece.Proxy.bent_parts(piece)[0]
                for vertex in piece.Shape.Vertexes:
                    found = self.located(axis, vertex.Point)
                    self.assertAlmostEqual(found.offset.z, 0, 6)
                    self.assertLess(face.distToShape(Part.Vertex(found.offset))[0], 1e-5)

    def test_a_point_is_on_the_leg_it_is_nearest_to(self):
        """The legs of a U are beside each other: the distance along both fits, the section tells them apart."""
        axis = bent_axis(self.bent([200, (30, 180, 0), 200]))
        distances = [self.located(axis, (50, y, 20)).distance for y in (-20, 20, 40, 80)]
        self.assertAlmostEqual(distances[0], distances[1], 6)
        self.assertAlmostEqual(distances[2], distances[3], 6)
        self.assertAlmostEqual(abs(distances[0] - distances[2]), 300 + 30 * math.pi, 6)

    def test_how_far_a_point_may_be_from_a_run(self):
        """By the rounding of the path, and never as much as a wall, however long its runs."""
        self.assertAlmostEqual(bent_axis(self.bent(STEPS)).slack, 1e-3, 6)
        for length, kink, low, high in ((200, 1e-5, 2e-3, 0.02), (6000, 8e-4, 0.1, 0.1)):
            path = self.path(
                [
                    Part.makeLine(App.Vector(-length, -length * kink, 0), App.Vector()),
                    Part.Arc(
                        App.Vector(), App.Vector(100 * math.sin(math.pi / 4), 100 - 100 * math.cos(math.pi / 4), 0),
                        App.Vector(100, 100, 0),
                    ).toShape(),
                    Part.makeLine(App.Vector(100, 100, 0), App.Vector(100 + length * kink, 100 + length, 0)),
                ]
            )  # fmt: skip
            slack = bent_axis(self.make(path)).slack
            self.assertGreaterEqual(slack, low)
            self.assertLessEqual(slack, high)


class LocateFaceTests(BentLocateCase):
    def kinds(self, piece):
        axis = bent_axis(piece)
        kinds = [axis.locate_face(face).kind for face in piece.Shape.Faces]
        return {kind: kinds.count(kind) for kind in (STRAIGHT_SIDE, BEND_SIDE, END, CURVED)}

    def test_the_faces_of_each_kind(self):
        for name, place in TILTS.items():
            with self.subTest(name):
                piece = self.bent(STEPS, TUBE, App.Placement(App.Vector(), place))
                flats = [face for face in piece.Shape.Faces if isinstance(face.Surface, Part.Plane)]
                found = self.kinds(piece)
                # Four sides out and in on each leg; of those of the bend only the ones on its plane stay flat.
                self.assertEqual((found[STRAIGHT_SIDE], found[BEND_SIDE], found[END]), (16, 4, 2))
                self.assertEqual(found[CURVED], len(piece.Shape.Faces) - len(flats))
        self.assertEqual({k: v for k, v in self.kinds(self.bent(STEPS, PIPE)).items() if v}, {CURVED: 6, END: 2})

    def test_a_section_turned_on_its_path_has_no_flat_side_in_a_bend(self):
        found = self.kinds(self.bent(STEPS, rotation=30))
        self.assertEqual((found[STRAIGHT_SIDE], found[BEND_SIDE], found[END]), (16, 0, 2))

    def test_a_flat_side_is_found_in_its_run(self):
        piece = self.bent(SPACE)
        axis = bent_axis(piece)
        for face in piece.Shape.Faces:
            found = axis.locate_face(face)
            if found.kind == STRAIGHT_SIDE:
                self.assertFalse(found.stretch.run.bent)
                middle = found.stretch.start + found.stretch.length / 2
                self.assertAlmostEqual(found.distance, middle, 5)
            elif found.kind == BEND_SIDE:
                self.assertTrue(found.stretch.run.bent)

    def test_a_picked_point_tells_the_run_of_a_face_over_several(self):
        """The top of a trimmed piece may be one face, all along it."""
        piece = self.bent(STEPS)
        axis = bent_axis(piece)
        (top,) = (face for face in piece.Shape.removeSplitter().Faces if face.BoundBox.ZMin > 20 - 1e-6)
        for point, kind, distance in (
            ((200, 250, 20), STRAIGHT_SIDE, 50),
            ((100 + 100 * math.sqrt(0.5), 100 - 100 * math.sqrt(0.5), 20), BEND_SIDE, 200 + QUARTER / 2),
            ((30, 0, 20), STRAIGHT_SIDE, 270 + QUARTER),
        ):
            found = axis.locate_face(top, App.Vector(*point))
            self.assertEqual(found.kind, kind)
            self.assertAlmostEqual(found.distance, distance, 6)

    def test_a_face_is_laid_out_run_by_run(self):
        """Every run of a face over all of a trimmed frame, also where its two halves meet and no vertex is left."""
        for shape in ("as it is", "trimmed"):
            axis = bent_axis(piece := self.make(self.sketch(FRAME)))
            faces = (piece.Shape if shape == "as it is" else piece.Shape.removeSplitter()).Faces
            tops = [face for face in faces if face.BoundBox.ZMin > 20 - 1e-6]
            self.assertEqual(len(tops), 9 if shape == "as it is" else 1)
            for index, stretch in enumerate(axis.stretches):
                with self.subTest(shape, run=index):
                    (top,) = (face for face in tops if stretch in axis.runs_of(face))
                    laid = axis.lay_face(stretch, top)
                    along = [vertex.Point.z for vertex in laid.Vertexes]
                    self.assertAlmostEqual(min(along), 0, 5)
                    self.assertAlmostEqual(max(along), stretch.length, 5)
                    self.assertAlmostEqual(laid.CenterOfMass.z, stretch.length / 2, 5)
                    for vertex in laid.Vertexes:
                        self.assertLess(top.distToShape(Part.Vertex(stretch.place(vertex.Point)))[0], 1e-5)

    def test_a_point_is_held_by_the_runs_it_is_in(self):
        """Both where they meet, that of the end past it, and never the other leg of a U or one in line with it."""
        u = bent_axis(self.bent([200, (30, 180, 0), 200]))  # End A in (0, 60).
        # A loop left open 100 mm from (0, 0), its end A, to (-100, 0).
        turn = (30, 90, 0)
        gap = bent_axis(self.bent([100, turn, 100, turn, 300, turn, 100, turn, 100]))
        for axis, point, runs in (
            (u, (50, 10, 20), [2]),
            (u, (200, -10, 20), [1, 2]),
            (u, (-15, -10, 20), [2]),
            (u, (-15, 70, 20), [0]),
            (u, (50, 30, 20), []),
            (gap, (-10, 10, 20), [0]),
            (gap, (-100, 10, 20), [8]),
            (gap, (-60, 10, 20), [8]),
        ):
            with self.subTest(point=point):
                held = [i for i, stretch in enumerate(axis.stretches) if axis.holds(stretch, App.Vector(*point))]
                self.assertEqual(held, runs)

    def test_a_beveled_end_is_an_end(self):
        piece = self.bent(STEPS)
        piece.BevelACutY = 30
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")
        self.assertEqual(self.kinds(piece)[END], 2)

    def test_the_ends_of_a_loop_with_a_corner_are_ends(self):
        """They meet at the corner, where each one is square to its own leg and along the other."""
        axis = bent_axis(piece := self.make(self.sketch(TEARDROP)))
        ends = [axis.locate_face(face) for face in piece.Shape.Faces]
        ends = sorted((end.distance for end in ends if end.kind == END))
        self.assertEqual(len(ends), 2)
        self.assertAlmostEqual(ends[0], 0, 5)
        self.assertAlmostEqual(ends[1], axis.length, 5)

    def test_a_closed_piece_has_no_ends(self):
        for name, path in (("frame", FRAME), ("ring", RING)):
            with self.subTest(name):
                self.assertEqual(self.kinds(self.make(self.sketch(path)))[END], 0)


if __name__ == "__main__":
    unittest.main()
