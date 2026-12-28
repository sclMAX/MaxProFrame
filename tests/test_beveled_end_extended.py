"""An extension of a beveled end of a straight profile leaves the end whole (odd/tasks/straight-beveled-extension.md)."""

import itertools
import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import Part
from miter_helpers import keep_auto_preview
from test_end_miter_geometry import CENTER
from test_extend_cut_geometry import ExtendCutFixture

from freecad.maxproframe.create_end_miter_tool import EndMiterTaskPanel, make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.drill_hole import make_drill_hole

V = App.Vector
AREA = 384  # Of the tube 50x50x2.


class BevelCase(ExtendCutFixture):
    def bar(self, start, end, **bevels):
        """A tube 50x50x2; its end B is at ``start``."""
        bar = self.make_profile(self.make_sketch((start, end)), "Edge1", extension=0.0, **CENTER)
        for name, value in bevels.items():
            setattr(bar, name, value)
        self.doc.recompute()
        self.assertEqual(bar.getStatusString(), "Valid")
        return bar

    def beveled(self, **bevels):
        return self.bar((0, 0, 0), (400, 0, 0), **bevels)

    def cut_at(self, body, x):
        """An Extend / Cut of ``body`` up to a flat face at ``x``."""
        wall = self.doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makePlane(400, 400, V(x, -200, 200), V(1, 0, 0))
        trim = make_extend_cut_profile(body, (wall, "Face1"))
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        return trim

    def assert_whole(self, piece, length, volume=None):
        self.assertAlmostEqual(piece.Shape.Volume, AREA * length if volume is None else volume, places=2)
        self.assertAlmostEqual(piece.Length.Value, length, places=4)
        self.assertTrue(piece.Shape.isValid())
        self.assertEqual(len(piece.Shape.Solids), 1)


class TestABeveledEndExtended(BevelCase):
    def test_extend_cut(self):
        for bevels in (
            {"BevelBCutY": 30},
            {"BevelBCutX": -45},
            {"BevelBCutY": 20, "BevelBCutX": 35},
            {"BevelBCutY": 30, "OffsetB": 6},
            {"BevelBCutY": 30, "OffsetB": 50},
        ):
            for out in (75, 5):
                with self.subTest(bevels=bevels, out=out):
                    trim = self.cut_at(self.beveled(**bevels), -out)
                    self.assert_whole(trim, 400 + out)
                    self.assertEqual(cut_ends(trim), ("0.0", "0.0", ""))
                    self.assertEqual(len(trim.Shape.Faces), 10)  # Those of a tube: no seam where the bevel was.

    def test_end_a(self):
        """At X = 400: its own bevel and offset, whatever those of end B."""
        for bevels in ({"BevelACutY": 30}, {"BevelACutX": -45, "OffsetA": 6}, {"BevelACutY": 30, "BevelBCutY": 20}):
            with self.subTest(bevels=bevels):
                trim = self.cut_at(self.beveled(**bevels), 475)
                longer = 25 * math.tan(math.radians(20)) if "BevelBCutY" in bevels else 0
                self.assert_whole(trim, 475 + longer, AREA * 475)

    def test_the_other_end_keeps_its_bevel(self):
        body = self.beveled(BevelACutY=30, BevelBCutY=30)
        self.assert_whole(self.cut_at(body, -75), 475 + 25 * 3**-0.5, AREA * 475)

    def test_end_miter(self):
        plain, beveled = self.beveled(), self.beveled(BevelBCutY=30)
        other = self.bar((-60, 0, 0), (-60, 300, 0))
        made = [make_end_miter_profile(body, [other]) for body in (plain, beveled)]
        for miter in made:
            miter.MiterExtend = True
        self.doc.recompute()
        self.assertEqual([miter.getStatusString() for miter in made], ["Valid"] * 2)
        self.assert_whole(made[1], made[0].Length.Value, made[0].Shape.Volume)
        self.assertEqual(cut_ends(made[1]), cut_ends(made[0]))

    def test_a_cut_into_the_end_keeps_what_the_bevel_left(self):
        for x in (5, 60):
            body = self.beveled(BevelBCutY=30)
            trim = self.cut_at(body, x)
            left = body.Shape.common(Part.makeBox(600, 600, 600, V(x, -300, -300)))
            self.assertAlmostEqual(trim.Shape.Volume, left.Volume, places=2)

    def test_what_a_notch_took_is_not_given_back(self):
        path = self.doc.addObject("Part::Feature", "Line")
        path.Shape = Part.makeLine(V(10, -28, -100), V(10, -28, 100))
        post = self.make_profile(path, "Edge1", extension=0.0, **CENTER)
        for bevel in (30, -30):
            notch = make_notch_profile(self.beveled(BevelBCutY=bevel), post, 1.0)
            self.doc.recompute()
            trim = self.cut_at(notch, -75)
            clear = post.Shape.distToShape(trim.Shape.common(Part.makeBox(399, 600, 600, V(1, -300, -300))))[0]
            self.assertAlmostEqual(clear, 1, places=3)


class TestSavedBefore(BevelCase):
    """One saved without WholeEnds keeps its slot, and what stands on it its place, until the panel changes it."""

    SLOT = 1996.4772308583779  # The bevel of 30 degrees in the section, mm3.

    def saved(self, make):
        """The trim ``make`` gives of a beveled tube, as saved before, with a hole on it."""
        trim = make(self.beveled(BevelBCutY=30))
        trim.removeProperty("WholeEnds")
        trim.touch()
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        face = self.face_towards(trim, V(0, 1, 0))
        points = [v.Point for v in trim.Shape.getElement(face).Vertexes]
        corner = max(points, key=lambda p: p.x)
        vertex = next(i for i, v in enumerate(trim.Shape.Vertexes, 1) if v.Point.isEqual(corner, 1e-6))
        hole = make_drill_hole((trim, (face,)), f"Vertex{vertex}")
        for along, across in itertools.product((60, -60), (15, -15)):  # Whichever way the wall is from the corner.
            hole.Diameter, hole.OffsetAlong, hole.OffsetAcross = 8, along, across
            self.doc.recompute()
            if hole.isValid() and hole.Shape.Volume < trim.Shape.Volume - 50:
                return trim, hole
        self.fail("no hole")

    def taken(self, trim, hole):
        """Where the hole is, and how much it takes."""
        solid = trim.Shape.cut(hole.Shape)
        return round(solid.Volume, 2), *(round(value, 3) for value in solid.CenterOfGravity)

    def extended(self, body):
        return self.cut_at(body, -75)

    def mitered(self, body):
        miter = make_end_miter_profile(body, [self.bar((-60, 0, 0), (-60, 300, 0))])
        miter.MiterExtend = True
        self.doc.recompute()
        return miter

    def test_it_keeps_its_slot(self):
        for make in (self.extended, self.mitered):
            whole = make(self.beveled(BevelBCutY=30)).Shape.Volume
            trim, hole = self.saved(make)
            self.assertAlmostEqual(trim.Shape.Volume, whole - self.SLOT, places=2)
            place, folder = self.taken(trim, hole), tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, folder, True)
            names = trim.Name, hole.Name
            self.doc.saveCopy(os.path.join(folder, "slot.FCStd"))
            saved = App.openDocument(os.path.join(folder, "slot.FCStd"))
            self.addCleanup(App.closeDocument, saved.Name)
            trim, hole = map(saved.getObject, names)
            for obj in saved.Objects:
                obj.touch()
            saved.recompute()
            self.assertAlmostEqual(trim.Shape.Volume, whole - self.SLOT, places=2)
            self.assertEqual((hole.getStatusString(), self.taken(trim, hole)), ("Valid", place))

    def test_the_panel_keeps_its_slot_under_a_hole(self):
        """The corner the hole goes by may be one of the slot: gone, the hole would slide along the piece."""
        keep_auto_preview(self, True)
        trim, hole = self.saved(self.extended)
        slot, place = trim.Shape.Volume, self.taken(trim, hole)
        panel = ExtendCutTaskPanel(edited=trim)
        panel.form.sb_gap.setValue(3)
        self.assertTrue(panel.accept(), panel._error)
        self.assertAlmostEqual(trim.Shape.Volume, slot - 3 * AREA, places=2)
        self.assertEqual((hole.getStatusString(), self.taken(trim, hole)), ("Valid", place))

    def test_the_panel_leaves_it_whole_once_it_changes_it(self):
        keep_auto_preview(self, True)
        for undo in (1, 0):
            self.doc.UndoMode = undo
            trim, hole = self.saved(self.extended)
            self.doc.removeObject(hole.Name)
            slot = trim.Shape.Volume
            for gap, close, volume in ((3, "reject", slot), (0, "accept", slot), (3, "accept", AREA * 472)):
                panel = ExtendCutTaskPanel(edited=trim)
                self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
                panel.form.sb_gap.setValue(gap)
                panel._update_preview()
                getattr(panel, close)()
                with self.subTest(undo=undo, gap=gap, close=close):
                    self.assertAlmostEqual(trim.Shape.Volume, volume, places=2)

    def test_the_miter_panel_too(self):
        trim, hole = self.saved(self.mitered)
        self.doc.removeObject(hole.Name)
        slot = trim.Shape.Volume
        for gap, close, change in ((0, "accept", False), (4, "reject", False), (4, "accept", True)):
            panel = EndMiterTaskPanel(edited=trim)
            self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
            panel.form.sb_gap.setValue(gap)
            self.assertTrue(getattr(panel, close)(), panel._error)
            if change:
                made = self.mitered(self.beveled())
                made.MiterGap = gap
                self.doc.recompute()
                slot = made.Shape.Volume
            self.assertAlmostEqual(trim.Shape.Volume, slot, places=2)


if __name__ == "__main__":
    unittest.main()
