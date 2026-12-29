"""The panels in inches: OK keeps every length nobody touched and reads a new one in inches (odd/tasks/user-units.md)."""

import unittest

from test_cutout_pattern_panel import PatternPanelFixture as CutoutPanelFixture
from test_drill_hole_panel import DrillHolePanelFixture
from test_folded_bar_panel import FoldedPanelFixture
from test_interlock_panel import PLAIN, InterlockPanelFixture
from test_parametric_line_panel import CORNERS, ParametricLinePanelFixture
from test_user_units import IMPERIAL_DECIMAL, leave, use_schema, write

from freecad.maxproframe.interlock import make_interlock
from freecad.maxproframe.parametric_line import make_line_from_vertex

FIVE_INCHES = 127.0


def text(spin):
    """The text of ``spin`` with a decimal point, whatever the language of the panel."""
    return spin.lineEdit().text().replace(",", ".")


def type_length(spin, value):
    write(spin, value)
    leave(spin)


class DrillHoleInInches(DrillHolePanelFixture):
    def test_untouched_lengths_stay_and_a_new_one_is_in_inches(self):
        use_schema(self, IMPERIAL_DECIMAL)
        fine = dict(OffsetAlong=30.123456, OffsetAcross=24.876543, Diameter=4.7625, AlongForwardPitch=50.0625)
        body, obj = self.existing(AlongForwardCount=1, CutType="Distance", ExtrusionLength=1.0625, **fine)
        stored = self.values(obj)
        panel = self.edit(obj)
        self.assertEqual(text(panel.form.spin_diameter), "0.1875 in")
        leave(panel.form.spin_offset_along)
        self.assertTrue(panel.accept())
        self.events()
        self.assertEqual((self.values(obj), self.doc.UndoCount), (stored, 0))

        panel = self.edit(obj)
        type_length(panel.form.spin_diameter, "0.25")
        self.assertTrue(panel.accept())
        self.events()
        self.assertAlmostEqual(obj.Diameter.Value, 6.35, places=9)
        self.assertEqual((obj.OffsetAlong.Value, obj.OffsetAcross.Value), (30.123456, 24.876543))


class CutoutInInches(CutoutPanelFixture):
    def test_untouched_lengths_stay_and_a_new_one_is_in_inches(self):
        use_schema(self, IMPERIAL_DECIMAL)
        body, cutout, _ = self.new_panel()
        cutout.CutType = "Distance"
        cutout.ExtrusionLength = 1.234567
        cutout.AlongForwardCount, cutout.AlongForwardPitch = 1, 30.123456
        self.doc.recompute()
        panel = self.edit_cutout(cutout)
        self.assertEqual(text(panel.form.spin_forward_pitch), "1.1860 in")
        leave(panel.form.spin_forward_pitch)
        leave(panel.form.spin_depth)
        self.assertTrue(panel.accept())
        self.events()
        self.assertEqual((cutout.ExtrusionLength.Value, cutout.AlongForwardPitch.Value), (1.234567, 30.123456))

        panel = self.edit_cutout(cutout)
        type_length(panel.form.spin_forward_pitch, "2")
        self.assertTrue(panel.accept())
        self.events()
        self.assertAlmostEqual(cutout.AlongForwardPitch.Value, 50.8, places=9)


class ParametricLineInInches(ParametricLinePanelFixture):
    def test_untouched_lengths_stay_and_a_new_one_is_in_inches(self):
        use_schema(self, IMPERIAL_DECIMAL)
        line = make_line_from_vertex((self.sketch, self.corner(CORNERS[2])), "-Z", 700.123456)
        for typed, length in ((None, 700.123456), ("5", FIVE_INCHES)):
            with self.subTest(typed=typed):
                line.ViewObject.Document.setEdit(line, 0)
                self.events()
                spin = self.recorded[-1].form.spin_length
                leave(spin)
                if typed:
                    type_length(spin, typed)
                self.assertTrue(self.recorded[-1].accept())
                self.events()
                self.assertAlmostEqual(line.Length.Value, length, places=9)


class InterlockInInches(InterlockPanelFixture):
    def test_untouched_lengths_stay_and_a_new_one_is_in_inches(self):
        use_schema(self, IMPERIAL_DECIMAL)
        (bottom, right, _, _), bar = self.make_bar(**PLAIN)
        made = make_interlock(bar, bottom, right, Count=4, Tip="Chamfer", TipSize=1.012345, Clearance=0.412345)
        self.doc.recompute()
        for typed, clearance in ((None, 0.412345), ("0.01", 0.254)):
            with self.subTest(typed=typed):
                panel = self.edit(made)
                self.assertEqual(panel.form.spin_depth.lineEdit().text(), "Automatic")
                for spin in panel._spins(panel.form):
                    leave(spin)
                if typed:
                    type_length(panel.form.spin_clearance, typed)
                self.assertTrue(panel.accept())
                self.close_dialog()
                self.assertAlmostEqual(made.Clearance.Value, clearance, places=9)
                self.assertEqual((made.TipSize.Value, made.Depth.Value), (1.012345, 0.0))


class FoldedBarInInches(FoldedPanelFixture):
    def test_untouched_lengths_stay_and_a_new_one_is_in_inches(self):
        use_schema(self, IMPERIAL_DECIMAL)
        _, bar = self.make_bar()
        corner = self.folded_corners(bar)[0]
        corner.OuterRadius, corner.Clearance, corner.KFactor = 6.012345, 0.312345, 0.41
        self.doc.recompute()
        for typed, clearance in ((None, 0.312345), ("0.01", 0.254)):
            with self.subTest(typed=typed):
                panel = self.edit(bar)
                self.pick(panel, 0)
                form = panel.form
                self.assertEqual(text(form.spin_outer_radius), "0.2367 in")
                self.assertTrue(text(form.spin_k_factor).startswith("0.41"))
                self.assertNotIn("in", text(form.spin_k_factor))
                for spin in (form.spin_outer_radius, form.spin_clearance, form.spin_k_factor):
                    leave(spin)
                if typed:
                    type_length(form.spin_clearance, typed)
                self.assertTrue(panel.accept())
                self.close_dialog()
                self.assertAlmostEqual(corner.Clearance.Value, clearance, places=9)
                self.assertEqual((corner.OuterRadius.Value, corner.KFactor), (6.012345, 0.41))


if __name__ == "__main__":
    unittest.main()
