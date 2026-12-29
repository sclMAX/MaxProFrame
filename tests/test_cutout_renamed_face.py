"""A cutout on a trimmed profile keeps its place when the trim comes to lengthen the profile, or to shorten it, and FreeCAD
gives its face another name. Its sketch goes with it, and one that cannot be told is in error."""

import unittest

import FreeCAD as App
import Part
import Sketcher
from test_drill_hole_renamed_face import RenamedCase
from test_profile_chain import TUBE

from freecad.maxproframe import profile_factory
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.create_extruded_cutout_tool import make_cutout_sketch, make_extruded_cutout

LOST_FACE = "Cutout / Hole: {} no longer has the face ?Face"
MOVED_EDGE = (
    "Cutout / Hole: a dimension of {} is taken from an edge of the piece that moved without it. Edit the sketch and take it "
    "from the end that stays."
)
SIDES = (App.Vector(0, 0, 1), App.Vector(0, 1, 0), App.Vector(0, 0, -1), App.Vector(0, -1, 0))
# Where the middle of the post is: the bar, 500 long, is shorter up to the first ones and longer up to the others.
SHORTER, LONGER = (400, 450), (600, 700)
# Where the holes are along the bar.
PLACE = 150


class TestCutoutRenamedFace(RenamedCase):
    def trimmed_to(self, x):
        """(trim, line): a bar of 500 along X cut up to a whole post, and the line the post is on, across at ``x``."""
        body = self.straight(500)
        line = self.doc.addObject("Part::Feature", "PostLine")
        self.move(line, x)
        (post,) = profile_factory.make_profile([(line, [])], **TUBE)
        self.doc.recompute()
        trim = make_extend_cut_profile(body, (post, ()))
        self.doc.recompute()
        return trim, line

    def move(self, line, x):
        line.Shape = Part.makeLine(App.Vector(x, -300, 0), App.Vector(x, 300, 0))
        self.doc.recompute()

    def cut_on(self, trim, side):
        """A round hole of 10 through the wall of ``trim`` that looks to ``side``, drawn as the tool does."""
        face = self.face_at(trim, tuple(side * 20 + App.Vector(PLACE, 0, 0)), side)
        sketch = make_cutout_sketch(trim, face)
        self.doc.recompute()
        center = sketch.Placement.inverse().multVec(App.Vector(PLACE, 0, 0))
        sketch.addGeometry(Part.Circle(App.Vector(center.x, center.y, 0), App.Vector(0, 0, 1), 5))
        cutout = make_extruded_cutout(sketch, (trim, face))
        cutout.CutType = "One wall"
        self.doc.recompute()
        return cutout

    def assert_cut(self, cutout, side, x=PLACE):
        self.assertEqual((cutout.Sketch.getStatusString(), cutout.getStatusString()), ("Valid", "Valid"))
        (plug,) = cutout.baseObject[0].Shape.cut(cutout.Shape).Solids
        self.assertLess((plug.CenterOfMass - side * 18.5 - App.Vector(x, 0, 0)).Length, 1e-4)

    def test_it_follows_its_face_on_every_side_and_both_ways(self):
        for start, places in ((400, LONGER + SHORTER + LONGER), (700, SHORTER + LONGER + SHORTER)):
            trim, line = self.trimmed_to(start)
            cutouts = [(self.cut_on(trim, side), side) for side in SIDES]
            first = [cutout.baseObject[1] for cutout, _ in cutouts]
            for x in places:
                self.move(line, x)
                for cutout, side in cutouts:
                    with self.subTest(start=start, x=x, side=tuple(side)):
                        self.assert_cut(cutout, side)
                if x == places[0]:
                    # The number of a face is not enough to tell it: that of some is another side now.
                    self.assertNotEqual([cutout.baseObject[1] for cutout, _ in cutouts], first)

    def test_saved_and_opened_between_moves(self):
        trim, line = self.trimmed_to(400)
        cutouts = [self.cut_on(trim, side) for side in SIDES]
        for x in (600, 450, 700):
            self.move(line, x)
            line, *cutouts = self.reopened(line, *cutouts)
            for cutout, side in zip(cutouts, SIDES):
                with self.subTest(x=x, side=tuple(side)):
                    cutout.baseObject[0].touch()
                    self.doc.recompute()
                    self.assert_cut(cutout, side)

    def test_undo_and_redo(self):
        self.doc.UndoMode = 1
        trim, line = self.trimmed_to(400)
        cutouts = [self.cut_on(trim, side) for side in SIDES]
        self.doc.openTransaction("Move the post")
        self.move(line, 600)
        self.doc.commitTransaction()
        for step, length in ((self.doc.undo, 380), (self.doc.redo, 580), (self.doc.undo, 380)):
            step()
            self.doc.recompute()
            self.assertAlmostEqual(trim.Shape.BoundBox.XMax, length, places=4)
            for cutout, side in zip(cutouts, SIDES):
                with self.subTest(step=step.__name__, length=length, side=tuple(side)):
                    self.assert_cut(cutout, side)

    def test_a_cut_that_takes_the_part_with_the_hole_for_a_while(self):
        """The face is told all the same, and the hole is back with that part, wherever the post goes next."""
        trim, line = self.trimmed_to(700)
        cutouts = [self.cut_on(trim, side) for side in SIDES]
        self.move(line, 200)
        for cutout in cutouts:
            self.assertEqual(cutout.getStatusString(), "Valid")
            self.assertIn("the sketch cuts nothing", cutout.CutoutWarning)
        self.move(line, 450)
        for cutout, side in zip(cutouts, SIDES):
            self.assert_cut(cutout, side)

    def test_a_face_that_is_gone_leaves_the_cutout_in_error(self):
        """The section shrinks as the faces get other names: no face is where the hole was drawn, nor is another cut."""
        trim, line = self.trimmed_to(400)
        cutouts = [self.cut_on(trim, side) for side in SIDES]
        # FreeCAD does not recompute a cutout whose sketch has lost its face too: this one is attached to none.
        cutouts[0].Sketch.MapMode = "Deactivated"
        volumes = [cutout.Shape.Volume for cutout in cutouts]
        body = trim.TrimmedBody
        body.ProfileWidth = body.ProfileHeight = 30
        self.move(line, 600)
        self.assertAlmostEqual(trim.Shape.BoundBox.ZMax, 15, places=4)
        for cutout, volume in zip(cutouts, volumes):
            self.assertFalse(cutout.isValid() and cutout.Sketch.isValid())
            self.assertTrue(cutout.baseObject[1][0].startswith("?Face"))
            self.assertAlmostEqual(cutout.Shape.Volume, volume, places=3)
        self.assertIn(LOST_FACE.format(trim.Label), cutouts[0].getStatusString())

    def test_a_sketch_measured_from_the_outline_of_the_face(self):
        """From the end that stays, and from the edge along the bar, the hole stays. From the end that moved FreeCAD does
        not take it along: the cutout is in error, not cut at another distance than the sketch says."""
        for end, wrong in ((0, False), (380, True)):
            trim, line = self.trimmed_to(400)
            cutout = self.cut_on(trim, SIDES[0])
            sketch = cutout.Sketch
            ends = {
                (index, place): sketch.Placement.multVec(sketch.getPoint(index, place))
                for index in range(-3, -7, -1)
                for place in (1, 2)
            }
            corner = next(spot for spot, point in ends.items() if abs(point.x - end) < 1e-6)
            along = next(index for index, _ in ends if abs(ends[index, 1].x - ends[index, 2].x) > 1)
            away = sketch.getPoint(0, 3) - sketch.getPoint(*corner)
            across = App.Vector(0, 1, 0)
            width = abs((ends[along, 1] - App.Vector(PLACE, 0, 0)).dot(across))
            sketch.addConstraint(Sketcher.Constraint("DistanceX", *corner, 0, 3, away.x))
            sketch.addConstraint(Sketcher.Constraint("Distance", 0, 3, along, width))
            self.doc.recompute()
            self.assert_cut(cutout, SIDES[0])
            self.move(line, 600)
            with self.subTest(end=end):
                if wrong:
                    self.assertEqual(cutout.getStatusString(), MOVED_EDGE.format(sketch.Label))
                else:
                    self.assert_cut(cutout, SIDES[0])
                self.move(line, 450)
                self.assert_cut(cutout, SIDES[0], PLACE + (50 if wrong else 0))

    def test_a_bevel_taken_away_and_put_back(self):
        """On a piece without a trim FreeCAD finds the face again by itself once its shape is back."""
        for prop in ("BevelACutY", "BevelBCutY", "BevelACutX", "BevelBCutX"):
            bar = self.straight(500)
            setattr(bar, prop, 20)
            self.doc.recompute()
            cutouts = [(self.cut_on(bar, side), side) for side in SIDES]
            for bevel in (0, 20):
                setattr(bar, prop, bevel)
                self.doc.recompute()
            for cutout, side in cutouts:
                with self.subTest(prop=prop, side=tuple(side)):
                    self.assert_cut(cutout, side)

    def test_an_offset_and_a_bevel_put_back_under_an_end_miter(self):
        """As without a trim: the hole is back in its place with the piece."""
        for back in (("OffsetA", "BevelACutX"), ("BevelACutX", "OffsetA")):
            bar = self.straight(500)
            line = self.doc.addObject("Part::Feature", "SideLine")
            line.Shape = Part.makeLine(App.Vector(500, 0, 0), App.Vector(500, 400, 0))
            (other,) = profile_factory.make_profile([(line, [])], **TUBE)
            self.doc.recompute()
            trim = make_end_miter_profile(bar, [other])
            self.doc.recompute()
            cutouts = [(self.cut_on(trim, side), side) for side in SIDES]
            for name, value in (("OffsetA", -30), ("BevelACutX", 30), *((name, 0) for name in back)):
                setattr(bar, name, value)
                self.doc.recompute()
            for cutout, side in cutouts:
                with self.subTest(back=back, side=tuple(side)):
                    self.assert_cut(cutout, side)

    def test_an_extend_cut_and_an_end_miter_on_one_piece(self):
        """The cutouts are not linked to another name: in error with the post moved, right once it is back."""
        bar = self.straight(500)
        line = self.doc.addObject("Part::Feature", "SideLine")
        line.Shape = Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 400, 0))
        (other,) = profile_factory.make_profile([(line, [])], **TUBE)
        post_line = self.doc.addObject("Part::Feature", "PostLine")
        self.move(post_line, 400)
        (post,) = profile_factory.make_profile([(post_line, [])], **TUBE)
        self.doc.recompute()
        mitered = make_end_miter_profile(bar, [other])
        self.doc.recompute()
        trim = make_extend_cut_profile(mitered, (post, ()))
        self.doc.recompute()
        cutouts = [(self.cut_on(trim, side), side) for side in SIDES]
        self.move(post_line, 600)
        for cutout, side in cutouts:
            with self.subTest("moved", side=tuple(side)):
                self.assertFalse(cutout.isValid() and cutout.Sketch.isValid())
        self.move(post_line, 400)
        for cutout, side in cutouts:
            with self.subTest("back", side=tuple(side)):
                self.assert_cut(cutout, side)

    def test_a_bevel_and_a_trim_that_change(self):
        for prop in ("BevelACutY", "BevelBCutY", "BevelACutX", "BevelBCutX"):
            for start, moved in ((400, 600), (600, 400)):
                trim, line = self.trimmed_to(start)
                cutouts = [(self.cut_on(trim, side), side) for side in SIDES]
                for bevel, x in ((20, start), (20, moved), (0, moved), (0, start), (20, start), (0, moved)):
                    setattr(trim.TrimmedBody, prop, bevel)
                    self.move(line, x)
                    for cutout, side in cutouts:
                        with self.subTest(prop=prop, start=start, bevel=bevel, x=x, side=tuple(side)):
                            self.assert_cut(cutout, side)

    def test_a_dimension_that_does_not_place_the_hole(self):
        """A reference dimension from the end that moved, or one that is off, is no reason for an error."""
        for switch in ("setDriving", "setActive"):
            trim, line = self.trimmed_to(400)
            cutout = self.cut_on(trim, SIDES[0])
            sketch = cutout.Sketch
            corner = next(
                (index, place)
                for index in range(-3, -7, -1)
                for place in (1, 2)
                if abs(sketch.Placement.multVec(sketch.getPoint(index, place)).x - 380) < 1e-6
            )
            away = sketch.getPoint(0, 3) - sketch.getPoint(*corner)
            getattr(sketch, switch)(
                sketch.addConstraint(Sketcher.Constraint("DistanceX", *corner, 0, 3, away.x)), False
            )
            self.doc.recompute()
            self.move(line, 600)
            with self.subTest(switch):
                self.assert_cut(cutout, SIDES[0])


if __name__ == "__main__":
    unittest.main()
