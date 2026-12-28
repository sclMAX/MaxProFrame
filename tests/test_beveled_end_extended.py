"""An extension of a beveled end of a straight profile leaves the end whole (odd/tasks/straight-beveled-extension.md)."""

import unittest

import FreeCAD as App
import Part
from test_end_miter_geometry import CENTER
from test_extend_cut_geometry import ExtendCutFixture

from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.cut_ends import cut_ends

V = App.Vector
AREA = 384  # Of the tube 50x50x2.


class TestABeveledEndExtended(ExtendCutFixture):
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


if __name__ == "__main__":
    unittest.main()
