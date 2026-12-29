"""The panels in inches: OK keeps every length nobody touched and reads a new one in inches (odd/tasks/user-units.md)."""

import unittest
from unittest.mock import Mock, patch

import test_profile_edit_expressions
from test_cutout_pattern_panel import PatternPanelFixture as CutoutPanelFixture
from test_drill_hole_panel import DrillHolePanelFixture
from test_extend_cut_panel import EditFixture
from test_folded_bar_panel import FoldedPanelFixture
from test_interlock_panel import PLAIN, InterlockPanelFixture
from test_parametric_line_panel import CORNERS, ParametricLinePanelFixture
from test_user_units import IMPERIAL_DECIMAL, leave, use_schema, write

from freecad.maxproframe.create_bom_tool import CreateBOMTaskPanel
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


class ProfileInInches(unittest.TestCase):
    # The profile and the panel of those tests, without running them again.
    setUp, tearDown = (
        test_profile_edit_expressions.TestProfileEditExpressions.setUp,
        test_profile_edit_expressions.TestProfileEditExpressions.tearDown,
    )
    edit_panel, field = (
        test_profile_edit_expressions.TestProfileEditExpressions.edit_panel,
        test_profile_edit_expressions.TestProfileEditExpressions.field,
    )

    def test_untouched_lengths_stay_and_a_new_one_is_in_inches(self):
        use_schema(self, IMPERIAL_DECIMAL)
        self.profile.ProfileLength, self.profile.OffsetX = 250.123456, 3.123456
        self.doc.recompute()
        panel = self.edit_panel()
        self.assertEqual(text(self.field(panel, "sb_length")), "9.8474 in")
        self.assertEqual(panel.information_values["Width"].text().replace(",", "."), "1.5748 in")
        for name in ("sb_length", "sb_offset_x"):
            self.assertTrue(panel.form[0].isAncestorOf(self.field(panel, name)))
            leave(self.field(panel, name))
        self.assertTrue(panel.accept())
        self.assertEqual(
            (self.profile.ProfileWidth, self.profile.ProfileLength, self.profile.OffsetX.Value),
            (40.0, 250.123456, 3.123456),
        )

        panel = self.edit_panel()
        type_length(self.field(panel, "sb_length"), "20")
        type_length(self.field(panel, "sb_offset_y"), "1/2 in")
        self.assertTrue(panel.accept())
        self.assertAlmostEqual(self.profile.ProfileLength, 508.0, places=9)
        self.assertAlmostEqual(self.profile.OffsetY.Value, 12.7, places=9)
        self.assertEqual((self.profile.LinearWeight, self.profile.UnitPrice), (2.3, 3.0))


class BomInInches(ParametricLinePanelFixture):
    def test_the_stock_length_and_the_kerf_are_in_inches_and_stored_in_mm(self):
        use_schema(self, IMPERIAL_DECIMAL)
        param = Mock()
        param.IsEmpty.return_value = param.GetBool.return_value = False
        param.GetFloat.side_effect = lambda name, default: {"Stock Length": 6096.0, "Kerf": 1.234567}[name]
        with patch("freecad.maxproframe.create_bom_tool.get_param_group", return_value=param):
            form = CreateBOMTaskPanel().form
        self.addCleanup(form.deleteLater)
        self.assertEqual((text(form.stock_length_sb), text(form.kerf_sb)), ("240.0000 in", "0.0486 in"))
        self.assertEqual((form.stock_length_sb.value(), form.kerf_sb.value()), (6096.0, 1.234567))
        self.assertTrue(form.isAncestorOf(form.stock_length_sb))
        type_length(form.stock_length_sb, "20'")
        self.assertAlmostEqual(form.stock_length_sb.value(), 6096.0, places=9)


class ExtendCutInInches(EditFixture):
    def test_an_untouched_gap_stays_and_a_new_one_is_in_inches(self):
        use_schema(self, IMPERIAL_DECIMAL)
        _, _, obj = self.existing(gap=2.123456)
        for typed, gap in ((None, 2.123456), ("0.1", 2.54)):
            with self.subTest(typed=typed):
                panel = self.capture_panel(obj.ViewObject.Proxy.edit)
                self.assertTrue(panel.form.isAncestorOf(panel.form.sb_gap))
                self.assertEqual(text(panel.form.sb_gap), "0.0836 in")
                leave(panel.form.sb_gap)
                if typed:
                    type_length(panel.form.sb_gap, typed)
                self.assertTrue(panel.accept())
                self.assertAlmostEqual(obj.TrimGap.Value, gap, places=9)


if __name__ == "__main__":
    unittest.main()
