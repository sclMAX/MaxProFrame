"""An extension of a beveled end leaves alone what stands on the piece, its length and the saved ones (PR #272)."""

import math
import unittest

import FreeCAD as App
import Part
from miter_helpers import keep_auto_preview
from test_beveled_end_extended import BevelCase

from freecad.maxproframe.create_end_miter_tool import EndMiterTaskPanel, make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel
from freecad.maxproframe.create_extruded_cutout_tool import make_cutout_sketch, make_extruded_cutout
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.profile_factory import make_profile

V = App.Vector


class TestWhatElseIsOnThePiece(BevelCase):
    def line(self, start, end):
        path = self.doc.addObject("Part::Feature", "Line")
        path.Shape = Part.makeLine(V(*start), V(*end))
        return path

    def mitered(self, body, x):
        """``body`` mitered with a tube across it at ``x``."""
        miter = make_end_miter_profile(body, [self.bar((x, 0, 0), (x, 300, 0))])
        self.doc.recompute()
        self.assertEqual(miter.getStatusString(), "Valid")
        return miter

    def cutout(self, body, x):
        """A round cutout of 12 mm through ``body`` at ``x``."""
        top = self.face_towards(body, V(0, 0, 1))
        sketch = make_cutout_sketch(body, top)
        self.doc.recompute()
        local = sketch.Placement.inverse().multVec(V(x, 0, 25))
        sketch.addGeometry(Part.Circle(V(local.x, local.y, 0), V(0, 0, 1), 6))
        made = make_extruded_cutout(sketch, (body, [top]))
        self.doc.recompute()
        self.assertEqual(made.getStatusString(), "Valid")
        return made

    def test_a_miter_over_an_extension_does_not_fill_its_holes(self):  # B1
        for bevels in ({"BevelACutY": 30}, {"BevelBCutY": 30}, {"BevelACutY": 30, "BevelBCutY": 30}):
            for end, way in ((0, -1), (400, 1)):
                with self.subTest(bevels=bevels, end=end):
                    extended = self.cut_at(self.beveled(**bevels), end + way * 75)
                    miter = self.mitered(self.cutout(extended, end + way * 40), end + way * 110)
                    hole = Part.makeCylinder(5, 200, V(end + way * 40, 0, -100))
                    self.assertAlmostEqual(miter.Shape.common(hole).Volume, 0, places=3)

    def test_a_trim_into_the_bevel_is_the_same_whatever_the_other_end(self):  # B1
        volumes = []
        for bevels in ({}, {"BevelBCutY": 5}):
            miter = self.mitered(self.cut_at(self.beveled(BevelACutY=45, **bevels), 395), 450)
            volumes.append(miter.Shape.common(Part.makeBox(400, 100, 100, V(200, -50, -50))).Volume)
        self.assertAlmostEqual(*volumes, places=2)

    def test_a_notch_where_the_bevel_took_a_wall_stays_clear(self):  # B2
        for bevel in (45, -45):
            with self.subTest(bevel=bevel):
                dims = {"width": 8.0, "height": 8.0}
                post = make_profile([(self.line((9, 0, -80), (9, 0, 80)), ["Edge1"])], "Square", dims=dims)[0]
                notch = make_notch_profile(self.beveled(BevelBCutX=bevel), post)
                self.doc.recompute()
                trim = self.cut_at(notch, -75)
                self.assertAlmostEqual(trim.Shape.common(post.Shape).Volume, 0, places=3)

    def test_the_length_of_a_pipe_beveled_at_both_ends(self):  # B3
        dims = {"width": 48.0, "height": 48.0, "thickness": 3.0}
        for name, value in (("BevelACutY", 30), ("BevelACutX", 45)):
            with self.subTest(bevel=name):
                pipe = make_profile([(self.line((0, 0, 0), (400, 0, 0)), ["Edge1"])], "Pipe", dims=dims)[0]
                pipe.BevelBCutY = 20
                setattr(pipe, name, value)
                self.doc.recompute()
                trim = self.cut_at(pipe, 475 if pipe.Placement.Base.x > 200 else -75)  # Past end A.
                self.assertAlmostEqual(trim.Length.Value, trim.Shape.optimalBoundingBox(False).XLength, places=2)

    def test_a_pipe_is_left_whole(self):
        """FreeCAD cannot always merge the faces of a pipe, nor compare two equal ones by a cut."""
        dims = {"width": 48.0, "height": 48.0, "thickness": 3.0}
        area = math.pi * (24**2 - 21**2)
        for length, bevels in (
            (400, {"BevelACutX": 20, "BevelBCutY": 30}),
            (600, {"BevelBCutX": -45}),
            (600, {"BevelACutY": 30, "BevelBCutX": -45}),
        ):
            for x in (-75, length + 75):
                with self.subTest(bevels=bevels, x=x):
                    pipe = make_profile([(self.line((0, 0, 0), (length, 0, 0)), ["Edge1"])], "Pipe", dims=dims)[0]
                    for name, value in bevels.items():
                        setattr(pipe, name, value)
                    self.doc.recompute()
                    self.assertAlmostEqual(self.cut_at(pipe, x).Shape.Volume, area * (length + 75), delta=0.5)

    def test_a_saved_trim_with_a_cutout_on_it_keeps_its_slot_once_changed(self):
        """The cutout goes by a face whose name would be lost with the slot."""
        keep_auto_preview(self, True)
        for on_it in (True, False):
            with self.subTest(cutout=on_it):
                trim = self.cut_at(self.beveled(BevelBCutY=30), -75)
                whole = trim.Shape.Volume
                trim.removeProperty("WholeEnds")
                trim.touch()
                self.doc.recompute()
                slot = whole - trim.Shape.Volume
                self.assertGreater(slot, 100)
                cutout = self.cutout(trim, 200) if on_it else None
                length = trim.Length.Value
                panel = ExtendCutTaskPanel(edited=trim)
                panel.form.sb_gap.setValue(2)
                self.assertTrue(panel.accept(), panel._error)
                section = whole / length
                self.assertAlmostEqual(trim.Shape.Volume, whole - 2 * section - (slot if on_it else 0), delta=0.5)
                if on_it:
                    self.assertEqual(cutout.getStatusString(), "Valid")

    def test_a_large_section_is_left_whole_once_its_other_end_is_trimmed(self):
        """The rounding of a boolean grows with the section: an end nobody touched is not a changed one."""
        for family, size, length in (("Rectangular Hollow", "350x250x10", 3000), ("IPE", "330", 3320)):
            with self.subTest(size=size):
                body = make_profile([(self.line((0, 0, 0), (length, 0, 0)), ["Edge1"])], family, size)[0]
                body.BevelBCutY = 30
                self.doc.recompute()
                area = body.Shape.Volume / length  # The bevel turns about the axis.
                ends = [length + 100, -100]  # End A, then the beveled end B.
                if body.Placement.Base.x < length / 2:
                    ends.reverse()
                trim = self.cut_at(self.cut_at(body, ends[0]), ends[1])
                self.assertAlmostEqual(trim.Shape.Volume, area * (length + 200), delta=5)
                self.assertAlmostEqual(trim.Length.Value, length + 200, places=2)

    def test_a_saved_miter_with_a_cutout_on_it_keeps_its_slot_once_changed(self):
        miter = self.mitered(self.beveled(BevelBCutY=30), -75)
        whole = miter.Shape.Volume
        miter.removeProperty("WholeEnds")
        miter.touch()
        self.doc.recompute()
        self.assertLess(miter.Shape.Volume, whole - 100)
        cutout = self.cutout(miter, 200)
        panel = EndMiterTaskPanel([], edited=miter)
        panel.form.sb_gap.setValue(2)
        self.assertTrue(panel.accept())
        self.assertAlmostEqual(miter.MiterGap.Value, 2)
        self.assertFalse(getattr(miter, "WholeEnds", False))
        self.assertEqual(cutout.getStatusString(), "Valid")

    def test_ok_without_a_change_keeps_a_saved_slot_whatever_its_gap(self):  # B4
        """The field shows 1.59 for a gap of 1.5875 (1/16 in)."""
        keep_auto_preview(self, True)
        for tool in (ExtendCutTaskPanel, EndMiterTaskPanel):
            with self.subTest(tool=tool.__name__):
                body = self.beveled(BevelBCutY=30)
                trim = self.mitered(body, -60) if tool is EndMiterTaskPanel else self.cut_at(body, -75)
                gap = "MiterGap" if tool is EndMiterTaskPanel else "TrimGap"
                setattr(trim, gap, 1.5875)
                trim.removeProperty("WholeEnds")
                trim.touch()
                self.doc.recompute()
                slot = trim.Shape.Volume
                panel = tool(edited=trim)
                self.assertTrue(panel.accept(), panel._error)
                self.assertAlmostEqual(trim.Shape.Volume, slot, places=3)
                self.assertEqual(getattr(trim, gap).Value, 1.5875)

    def test_too_far_names_the_tool(self):  # B5
        for bevels in ({}, {"BevelBCutY": 30}):
            wall = self.doc.addObject("Part::Feature", "Wall")
            wall.Shape = Part.makePlane(400, 400, V(-3000, -200, 200), V(1, 0, 0))
            trim = self.extend_cut(self.beveled(**bevels), wall, ("Face1",))
            self.assertIn("Extend / Cut: the joint is too far", trim.getStatusString())


if __name__ == "__main__":
    unittest.main()
