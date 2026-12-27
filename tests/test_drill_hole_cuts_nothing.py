"""A drill hole that cuts nothing is in error and says what to check, told hole by hole also in a pattern, on straight and
bent pieces (curved profiles T7, L-T7.11). What a hole cuts is measured on the solid."""

import math
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
from test_bent_bevels import SHARP
from test_bent_holes import NOTHING, STEPS, WARNING, BentHoleCase, X, Y, Z, on_bend
from test_drill_hole_folded_bar import DrillHoleFoldedBarFixture
from test_drill_hole_panel import CORNER, DrillHolePanelFixture
from test_profile_chain import ANGLE

from freecad.maxproframe import extruded_cutout
from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout
from freecad.maxproframe.drill_hole import make_drill_hole

SOME = (
    "Drill Hole: {} of the {} holes drill nothing of {}, the first one {} mm along and {} mm across from the point: "
    "check the offsets and the pattern."
)
# What a hole of 10 mm takes off a wall of 3 mm.
PLUG = math.pi * 5**2 * 3
# The middle of the top of a bar of 40 x 40 x 3 along X from the origin, 300 long, and its corner there.
TOP, START = (150, 0, 20), (0, -20, 20)


def taken(hole):
    """Volume ``hole`` takes off its base."""
    return hole.baseObject[0].Shape.Volume - hole.Shape.Volume


class NothingCase(BentHoleCase):
    def assert_takes(self, hole, volume, places=3):
        self.assertEqual(hole.getStatusString(), "Valid")
        self.assertAlmostEqual(taken(hole), volume, places=places)

    def assert_some(self, hole, *values):
        """In error: ``values`` are how many of how many holes, and where the first one is."""
        count, total, along, across = values
        self.assert_in_error(hole, SOME.format(count, total, hole.baseObject[0].Label, along, across))

    def set(self, hole, **values):
        for name, value in values.items():
            setattr(hole, name, value)
        self.doc.recompute()

    def mitered(self):
        """A bar 300 long along X from (0, 500, 0) with a miter at its far end: its top is 280 long at y = 480 and 320
        at y = 520, or the other way round."""
        bar = self.bar(App.Vector(0, 500, 0), App.Vector(300, 500, 0), SHARP)
        return self.miter(bar, self.bar(App.Vector(300, 500, 0), App.Vector(300, 800, 0), SHARP))


class TestOneHole(NothingCase):
    def test_the_section_changed(self):
        """The case of L-T7.11: 32 holes, from each corner of the flat faces, outside and inside. Those on the wall that
        moves away are in error and keep their shape; the others drill, and all do once the section is back."""
        bar = self.straight(400)
        holes = []
        for index, face in enumerate(bar.Shape.Faces, 1):
            if abs(face.normalAt(0, 0).x) < 1e-6:
                for vertex in face.Vertexes:
                    hole = make_drill_hole((bar, f"Face{index}"), self.vertex_at(bar, vertex.Point))
                    hole.OffsetAlong, hole.OffsetAcross = 60, 10
                    holes.append(hole)
        self.doc.recompute()
        self.assertEqual(len(holes), 32)
        for hole in holes:
            self.assert_takes(hole, PLUG)
        for name, size in (("ProfileHeight", 50), ("ProfileHeight", 30), ("ProfileWidth", 50)):
            with self.subTest(name=name, size=size):
                before = {hole.Name: hole.Shape.Volume for hole in holes}
                self.set(bar, **{name: size})
                wrong = [hole for hole in holes if "Invalid" in hole.State]
                self.assertEqual(len(wrong), 8)
                for hole in holes:
                    if hole in wrong:
                        self.assert_in_error(hole, NOTHING.format(bar.Label))
                        self.assertEqual(hole.ReferenceWarning, WARNING)
                        self.assertAlmostEqual(hole.Shape.Volume, before[hole.Name], places=3)
                    else:
                        self.assertGreater(taken(hole), 100)
                self.set(bar, **{name: 40})
                for hole in holes:
                    self.assert_takes(hole, PLUG)

    def test_off_the_piece_and_back(self):
        bar = self.straight(300)
        hole = self.drill(bar, TOP, START, 50, 20)
        for depth in ("One wall", "Through All"):
            for values in ({"OffsetAlong": 306}, {"OffsetAcross": -6}):
                with self.subTest(depth=depth, values=values):
                    self.set(hole, CutType=depth, **values)
                    self.assert_in_error(hole, NOTHING.format(bar.Label))
                    self.set(hole, OffsetAlong=50, OffsetAcross=20)
                    self.assert_takes(hole, PLUG * (1 if depth == "One wall" else 2))

    def test_part_of_it_off_the_piece(self):
        """Half over the end, over the edge of the face and over a miter, and a sliver of it: right, as before."""
        bar = self.straight(300)
        self.assert_takes(self.drill(bar, TOP, START, 300, 20), PLUG / 2)
        self.assert_takes(self.drill(bar, TOP, START, 300, 20, CutType="Through All"), PLUG)
        sliver = 25 * math.acos(0.9) - 4.5 * math.sqrt(25 - 4.5**2)
        self.assert_takes(self.drill(bar, TOP, START, 304.5, 20, CutType="Through All"), sliver * 6)
        self.assertGreater(taken(self.drill(bar, TOP, START, 150, 0)), PLUG / 2)
        self.assert_takes(self.drill(self.mitered(), (100, 500, 20), (0, 480, 20), 300, 20), PLUG / 2)

    def test_over_an_older_hole(self):
        """Over a larger one nothing of the wall is left; all the way through a tube, the far wall still is."""
        older = self.drill(self.straight(300), TOP, START, 150, 20, Diameter=20)
        hole = self.drill(older, (5, 0, 20), START, 150, 20)
        self.assert_in_error(hole, NOTHING.format(older.Label))
        self.set(hole, CutType="Through All")
        self.assert_holes(hole, [(150, 0, -18.5)])
        self.set(older, CutType="Through All")
        self.assert_in_error(hole, NOTHING.format(older.Label))
        self.set(hole, OffsetAlong=170)
        self.assert_holes(hole, [(170, 0, 18.5), (170, 0, -18.5)])

    def test_a_cutout_off_a_straight_piece_is_as_before(self):
        """Only holes: a sketch that cuts nothing of a straight piece leaves it uncut, Valid."""
        bar = self.straight(300)
        sketch = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry(Part.Circle(App.Vector(500, 0, 0), Z, 5))
        sketch.Placement.Base.z = 20
        self.doc.recompute()
        cutout = make_extruded_cutout(sketch, (bar, (self.face_at(bar, TOP),)))
        self.doc.recompute()
        self.assert_takes(cutout, 0)


class TestPattern(NothingCase):
    def test_some_of_a_straight_piece(self):
        """How many, and where the first one is from the point; the shape stays as it was until all of them drill."""
        bar = self.straight(300)
        older = self.drill(bar, TOP, START, 150, 20, Diameter=20)
        mitered = self.mitered()
        for name, base, on, corner, along, across, pattern, values in (
            ("end", bar, TOP, START, 150, 20, {"AlongForwardCount": 5, "AlongForwardPitch": 60}, (3, 6, 180, 0)),
            ("start", bar, TOP, START, 34, 20, {"AlongBackwardCount": 2, "AlongBackwardPitch": 36.5}, (1, 3, -73, 0)),
            ("edge", bar, TOP, START, 150, 20, {"AcrossForwardCount": 2, "AcrossForwardPitch": 15}, (1, 3, 0, 30)),
            (
                "grid",
                bar,
                TOP,
                START,
                150,
                10,
                {
                    "AlongForwardCount": 3,
                    "AlongForwardPitch": 60,
                    "AcrossForwardCount": 1,
                    "AcrossForwardPitch": 20,
                },
                (2, 8, 180, 0),
            ),
            ("all", bar, TOP, START, 310, 20, {"AlongForwardCount": 1, "AlongForwardPitch": 20}, (2, 2, 0, 0)),
            ("hole", older, (5, 0, 20), START, 100, 20, {"AlongForwardCount": 2}, (1, 3, 50, 0)),
            (
                "miter",
                mitered,
                (100, 500, 20),
                (0, 480, 20),
                200,
                20,
                {"AlongForwardCount": 3, "AlongForwardPitch": 40},
                (1, 4, 120, 0),
            ),
        ):
            with self.subTest(name):
                hole = self.drill(base, on, corner, 50, 20)
                before = hole.Shape.Volume
                self.set(hole, OffsetAlong=along, OffsetAcross=across, **pattern)
                self.assert_some(hole, *values)
                self.assertAlmostEqual(hole.Shape.Volume, before, places=6)
                self.set(hole, OffsetAlong=50, OffsetAcross=20, **{key: 0 for key in pattern if key.endswith("Count")})
                self.assert_takes(hole, PLUG)

    def test_all_the_way_through_a_tube(self):
        """The far wall is enough; where that is gone too, it is not."""
        older = self.drill(self.straight(300), TOP, START, 150, 20, Diameter=20)
        hole = self.drill(older, (5, 0, 20), START, 100, 20, CutType="Through All", AlongForwardCount=2)
        self.assert_takes(hole, 5 * PLUG)
        self.set(older, CutType="Through All")
        self.assert_some(hole, 1, 3, 50, 0)

    def test_holes_over_each_other(self):
        """Each drills what the others do: none of them is told off."""
        bar = self.straight(300)
        same = self.drill(bar, TOP, START, 50, 20, AlongForwardCount=2, AlongForwardPitch=0)
        self.assert_takes(same, PLUG)
        row = self.drill(bar, TOP, START, 50, 20, AlongForwardCount=4, AlongForwardPitch=3)
        self.assertGreater(taken(row), PLUG + 4 * 3 * 9 * 3)
        self.set(row, OffsetAlong=296)
        self.assert_some(row, 2, 5, 9, 0)

    def test_an_open_section(self):
        """An angle of 30 x 40 x 4: off its leg there is nothing behind, whatever the depth."""
        angle = self.straight(300, ANGLE)
        outside = (150, 15, 0), (0, 15, 20), 50, 10, Y
        inside = (150, 11, 2), (0, 11, 20), 50, 10, -Y
        for on, corner, along, across, way in (outside, inside):
            for depth in ("One wall", "Through All"):
                with self.subTest(way=way, depth=depth):
                    hole = self.drill(angle, on, corner, along, across, way, CutType=depth, Diameter=6)
                    self.assert_takes(hole, math.pi * 9 * 4)
                    self.set(hole, AcrossBackwardCount=1, AcrossBackwardPitch=14)
                    self.assert_some(hole, 1, 2, 0, -14)

    def test_on_a_bent_piece(self):
        piece = self.bent(STEPS)
        for name, on, corner, place in (
            ("leg", (50, 0, 20), START, (50, 0, 18.5)),
            ("bend", on_bend(45, z=20), (100, -20, 20), on_bend(math.degrees(0.5))),
        ):
            with self.subTest(name):
                hole = self.drill(piece, on, corner, 50, 20)
                self.assert_holes(hole, [place])
                self.set(hole, AcrossForwardCount=2, AcrossForwardPitch=15)
                self.assert_some(hole, 1, 3, 0, 30)
                self.assertAlmostEqual(taken(hole), PLUG, places=3)
                self.set(hole, AcrossForwardCount=0)
                self.assert_holes(hole, [place])


class TestSaved(NothingCase):
    def test_a_document_saved_before(self):
        """Nothing changes as it opens. Recomputed, the holes that cut nothing are in error, with their shape; those that
        drill are as they were."""
        bar = self.straight(300)
        pattern = {"AlongForwardCount": 3, "AlongForwardPitch": 60}
        with mock.patch.object(extruded_cutout, "NO_CUT", -1.0):  # As they were made before: Valid.
            alone = self.drill(bar, TOP, START, 310, 20)
            some = self.drill(bar, TOP, START, 150, 20, **pattern)
        fine = self.drill(bar, TOP, START, 50, 20, **pattern)
        half = self.drill(bar, TOP, START, 300, 20, CutType="Through All")
        for hole, volume in ((alone, 0), (some, 3 * PLUG), (fine, 4 * PLUG), (half, PLUG)):
            self.assert_takes(hole, volume)
        folder = tempfile.mkdtemp(prefix="holes_nothing_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "holes.FCStd")
        self.doc.saveCopy(path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        holes = alone, some, fine, half = [doc.getObject(hole.Name) for hole in (alone, some, fine, half)]
        before = [self.state(hole) for hole in holes]
        self.assertEqual([hole.getStatusString() for hole in holes], ["Valid"] * 4)
        for hole in holes:
            hole.touch()
        doc.recompute()
        self.assert_in_error(alone, NOTHING.format(alone.baseObject[0].Label))
        self.assert_some(some, 1, 4, 180, 0)
        self.assertEqual([hole.getStatusString() for hole in (fine, half)], ["Valid"] * 2)
        self.assertEqual([self.state(hole) for hole in holes], before)
        alone.OffsetAlong, some.AlongForwardCount = 290, 2
        doc.recompute()
        self.assert_takes(alone, PLUG)
        self.assert_takes(some, 3 * PLUG)

    def state(self, hole):
        points = [tuple(round(value, 6) for value in vertex.Point) for vertex in hole.Shape.Vertexes]
        areas = [round(face.Area, 6) for face in hole.Shape.Faces]
        return points, areas, hole.Length.Value, hole.ReferenceWarning, hole.CuttingAngleA, hole.CuttingAngleB


class TestPanel(DrillHolePanelFixture):
    """The top of a tube of 50 x 50 x 2, 400 long."""

    def test_a_new_hole(self):
        """The message is shown and OK is refused, as for the other errors; once it drills, OK makes it."""
        body, panel, hole, before = self.previewed_panel()
        for along, forward, message in (
            (410, 0, NOTHING.format(body.Label)),
            (300, 2, SOME.format(1, 3, body.Label, 120, 0)),
        ):
            with self.subTest(forward=forward):
                self.set_values(panel, along=along)
                self.set_pattern(panel, along_forward=(forward, 60))
                self.wait()
                self.assertIn(message, self.message(panel))
                self.assertFalse(panel.accept())
                self.assertIn(message, self.message(panel))
                self.assertEqual(panel.obj, hole)
        self.set_values(panel, along=200)
        self.wait()
        self.assertEqual(self.message(panel), "")
        self.assertTrue(panel.accept())
        self.assertEqual(self.preview(before).getStatusString(), "Valid")
        self.assertEqual(self.doc.UndoCount, 1)

    def test_one_in_error_opened_again(self):
        body, hole = self.existing()
        hole.OffsetAlong = 410
        self.doc.recompute()
        self.doc.clearUndos()
        self.assertIn(NOTHING.format(body.Label), hole.getStatusString())
        panel = self.edit(hole)
        self.assertFalse(panel.accept())
        self.assertIn(NOTHING.format(body.Label), self.message(panel))
        self.set_values(panel, along=100)
        self.wait()
        self.assertEqual(self.message(panel), "")
        self.assertTrue(panel.accept())
        self.assertEqual(hole.getStatusString(), "Valid")
        self.assertTrue(self.empty(hole.Shape, CORNER[0] + 100, 0, 24))


class TestFoldedBar(DrillHoleFoldedBarFixture):
    def test_on_a_tube_of_the_bar(self):
        """The bar keeps the shape it had until the hole drills again."""
        (_, right, _, _), bar, _, _ = self.legs()
        face = next(
            f"Face{index}"
            for index, face in enumerate(right.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane) and abs(face.normalAt(0, 0).z - 1) < 1e-6
        )
        hole = make_drill_hole((right, face), "Vertex" + self.on_face(right, face))
        hole.OffsetAlong, hole.OffsetAcross = 60, 25
        self.doc.recompute()
        self.assertEqual((hole.getStatusString(), bar.getStatusString()), ("Valid", "Valid"))
        volume = bar.Shape.Volume
        hole.OffsetAcross = 500
        self.doc.recompute()
        self.assertIn(NOTHING.format(right.Label), hole.getStatusString())
        self.assertAlmostEqual(bar.Shape.Volume, volume, places=3)
        hole.OffsetAcross = 25
        self.doc.recompute()
        self.assertEqual((hole.getStatusString(), bar.getStatusString()), ("Valid", "Valid"))
        self.assertAlmostEqual(bar.Shape.Volume, volume, places=3)

    def on_face(self, piece, face):
        corner = piece.Shape.getElement(face).Vertexes[0].Point
        return next(
            str(index) for index, item in enumerate(piece.Shape.Vertexes, 1) if item.Point.isEqual(corner, 1e-6)
        )


if __name__ == "__main__":
    unittest.main()
