"""K-factor and its calculator in Create Profile and Edit Profile (odd/tasks/bend-k-factor.md, T2, T3: S1, S3, S4)."""

import math
import unittest

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from test_bend_k_factor import NO_LENGTH, drawn, gain
from test_error_messages import ErrorCase
from test_profile_chain import arc, line
from test_qt_wrapper_lifetime import _flush_deferred_deletes, stale_wrappers
from test_user_units import IMPERIAL_DECIMAL, leave, use_schema, write

from freecad.maxproframe.create_profiles_tool import CreateProfileTaskPanel
from freecad.maxproframe.edit_profile_tool import EditProfileTaskPanel
from freecad.maxproframe.expression_fields import expression_of
from freecad.maxproframe.ff_tools import get_param_group
from freecad.maxproframe.profile_chain import edge_run

# The U of the forum (L1): straights of 200 and bends of 90 on the axis of a tube of 20.
U = (
    line(0, 0, 200, 0),
    arc(200, 90, 90, -90, 0),
    line(290, 90, 290, 290),
    arc(200, 290, 90, 0, 90),
    line(200, 380, 0, 380),
)
STRAIGHT = line(0, -500, 100, -500)
FAR_ARC = arc(1000, 0, 100, 0, 90)
FORUM = (874.16, 914.16, 180)
K = 0.3634


class TestMeasuredK(unittest.TestCase):
    """The formula, without a panel."""

    def bend(self, *section):
        """The bend of a quarter turn of 100 about the origin, and the face ``section``, (x, y) from its path."""
        path = Part.ArcOfCircle(Part.Circle(App.Vector(), App.Vector(0, 0, 1), 100), 0, math.pi / 2).toShape()
        points = [App.Vector(100 + x, 0, y) for x, y in section]
        return edge_run(path, True), Part.Face(Part.makePolygon([*points, points[0]]))

    def rectangle(self, depth, height):
        x, y = depth / 2, height / 2
        return self.bend((-x, -y), (x, -y), (x, y), (-x, y))

    def test_the_cases_of_the_document(self):
        run, section = self.rectangle(20, 20)
        for cut, outer, degrees, k_factor in (
            (537.08, 557.08, 90, K),
            (*FORUM, K),
            (541.37, 557.08, 90, 0.5),
            (500, 600, 90, 1 - 100 / (math.pi / 2 * 20)),
        ):
            with self.subTest(cut=cut, outer=outer):
                self.assertAlmostEqual(
                    k_factor, run.measured_k(section, cut, outer, math.radians(degrees)), delta=0.0001
                )

    def test_the_depth_is_that_in_the_plane_of_the_bend(self):
        for depth, height in ((20, 40), (40, 20)):
            run, section = self.rectangle(depth, height)
            expected = 1 - 20 / (math.pi / 2 * depth)
            self.assertAlmostEqual(expected, run.measured_k(section, 500, 520, math.pi / 2), places=9)

    def test_a_section_that_is_not_symmetric(self):
        """A triangle: its centroid is at a third. It undoes what the K-factor adds to the length to cut."""
        run, section = self.bend((0, 0), (30, 0), (0, 30))
        self.assertAlmostEqual(0.5 + 2 / 3 - 20 / (math.pi / 2 * 30), run.measured_k(section, 500, 520, math.pi / 2), 9)
        for k_factor in (0.5, 0.3, -0.2):
            cut = run.size * 110 + run.cut_gain(section, k_factor)
            self.assertAlmostEqual(k_factor, run.measured_k(section, cut, run.size * 130, run.size), places=9)

    def test_nothing_without_the_three_values(self):
        run, section = self.rectangle(20, 20)
        for values in ((0, 520, 1), (500, 0, 1), (500, 520, 0), (-1, 520, 1)):
            self.assertIsNone(run.measured_k(section, *values))


class PanelCase(ErrorCase):
    def setUp(self):
        super().setUp()
        get_param_group(writable=True).SetString("Default Profile Size", "20x2.0")

    def sketch(self, *curves):
        sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        for curve in curves:
            sketch.addGeometry(curve, False)
        self.doc.recompute()
        return sketch

    def panel(self, sketch=None, *edges):
        """Create Profile over ``edges`` of ``sketch``, all of them without any."""
        Gui.Selection.clearSelection()
        if sketch is not None:
            for edge in edges or ("",):
                Gui.Selection.addSelection(self.doc.Name, sketch.Name, edge)
        return self.opened(CreateProfileTaskPanel())

    def edit(self, profile):
        return self.opened(EditProfileTaskPanel(profile))

    def opened(self, panel):
        creates = isinstance(panel, CreateProfileTaskPanel)

        def close():
            if creates:
                Gui.Selection.removeObserver(panel)
                if not panel._preview_closed:
                    panel.reject()
            for form in panel.form:
                form.close()

        self.addCleanup(close)
        panel.open()
        if creates:
            Gui.Selection.addObserver(panel)
        return panel

    def field(self, panel):
        return panel.form[0].findChild(QtWidgets.QDoubleSpinBox, "sb_bend_k_factor")

    def shows(self, panel, name="sb_bend_k_factor"):
        return panel.form[0].findChild(QtWidgets.QWidget, name).isVisibleTo(panel.form[0])

    def type(self, spin, text):
        write(spin, text)
        leave(spin)

    def select(self, panel, *rows):
        """Select ``rows`` of the list, the last one the current one."""
        listed = panel.edge_list_widget.list_widget
        listed.clearSelection()
        for row in rows:
            listed.setCurrentRow(row, QtCore.QItemSelectionModel.Select)

    def calculate(self, panel, cut, outer, degrees=None):
        """Open the calculator, fill it in and give the K-factor it shows."""
        if not self.shows(panel, "bend_k_calculator"):
            panel.btn_bend_k_calculator.click()
        panel.sb_test_cut.setValue(cut)
        panel.sb_test_outer.setValue(outer)
        if degrees is not None:
            panel.sb_test_angle.setValue(degrees)
        return panel.label_calculated_k.text()

    def profiles(self):
        """The K-factor of each profile, by its edges in order."""
        found = [obj for obj in self.doc.Objects if hasattr(obj, "BendKFactor")]
        return {",".join(sorted(obj.Target[1])).replace("Edge", ""): obj.BendKFactor for obj in found}

    def errors(self, panel):
        label = panel.label_errors
        return label.text() if label.isVisibleTo(panel.form[0]) else ""


class TestCreate(PanelCase):
    def test_it_shows_only_for_a_bent_piece(self):
        """As the rows selected and Curved path change."""
        panel = self.panel(self.sketch(*U, STRAIGHT))
        self.assertEqual("K-factor", panel.label_bend_k.text())
        for row, shown in ((0, True), (1, False), (0, True)):
            self.select(panel, row)
            self.assertEqual(shown, self.shows(panel))
        panel.combo_piece_mode.setCurrentIndex(1)
        for row in range(6):
            self.select(panel, row)
            self.assertEqual(row in (1, 3), self.shows(panel), row)
        self.select(panel, 0, 1)
        self.assertTrue(self.shows(panel))
        self.select(panel, 0, 2)
        self.assertFalse(self.shows(panel))
        self.select(panel)
        self.assertFalse(self.shows(panel))

    def test_it_takes_no_room_with_a_straight_profile(self):
        panel = self.panel(self.sketch(STRAIGHT))
        self.assertFalse(self.shows(panel))
        placement = panel.form[0].groupBox_4.layout()
        height = placement.sizeHint().height()
        placement.removeWidget(panel.widget_bend_k)
        placement.activate()
        self.assertEqual(height, placement.sizeHint().height())
        panel.reject()
        self.assertFalse(self.shows(self.panel()))

    def test_ok_writes_it_and_the_drawing_stays(self):
        sketch = self.sketch(*U)
        undos = self.doc.UndoCount
        panel = self.panel(sketch)
        (preview,) = panel._objects.values()
        self.assertEqual((0.5, 0.5), (self.field(panel).value(), preview.BendKFactor))
        self.assertAlmostEqual(882.74, preview.Length.Value, places=2)
        shape = drawn(preview)
        self.type(self.field(panel), "0.3634")
        self.assertAlmostEqual(874.16, preview.Length.Value, places=2)
        self.assertEqual(shape, drawn(preview))
        self.assertTrue(panel.accept(defer=False))
        self.assertEqual({"1,2,3,4,5": K}, self.profiles())
        self.assertAlmostEqual(874.16, preview.Length.Value, places=2)
        self.assertEqual(undos + 1, self.doc.UndoCount)
        self.doc.undo()
        self.assertEqual({}, self.profiles())

    def test_cancel_writes_nothing(self):
        sketch = self.sketch(*U)
        names, undos = [obj.Name for obj in self.doc.Objects], self.doc.UndoCount
        panel = self.panel(sketch)
        self.type(self.field(panel), "0.3634")
        self.assertTrue(panel.reject())
        self.assertEqual((names, undos), ([obj.Name for obj in self.doc.Objects], self.doc.UndoCount))

    def test_a_new_panel_starts_at_the_nominal_one(self):
        panel = self.panel(self.sketch(*U))
        self.type(self.field(panel), "0.3634")
        self.assertTrue(panel.accept(defer=False))
        self.assertEqual([], [key for _, key, _ in get_param_group().GetContents() if "Bend" in key or "Factor" in key])
        panel = self.panel(self.sketch(*U))
        (preview,) = panel._objects.values()
        self.assertEqual((0.5, 0.5), (self.field(panel).value(), preview.BendKFactor))

    def test_each_piece_has_its_own(self):
        panel = self.panel(self.sketch(*U, STRAIGHT, FAR_ARC))
        field = self.field(panel)
        self.select(panel, 0)
        self.type(field, "0.3634")
        self.select(panel, 2)
        self.assertEqual(0.5, field.value())
        self.type(field, "-0.2")
        self.assertEqual({"1,2,3,4,5": K, "6": 0.5, "7": -0.2}, self.profiles())
        self.select(panel, 0)
        self.assertEqual(K, field.value())
        # Both, with the straight one between them, which has none.
        self.select(panel, 0, 2, 1)
        self.assertTrue(self.shows(panel))
        self.assertTrue(field.property("mixedValues"))
        self.type(field, "1.2")
        self.assertFalse(field.property("mixedValues"))
        self.assertEqual({"1,2,3,4,5": 1.2, "6": 0.5, "7": 1.2}, self.profiles())
        self.select(panel, 1, 0)
        self.assertFalse(field.property("mixedValues"))
        self.assertEqual(1.2, field.value())
        self.assertTrue(panel.accept(defer=False))
        self.assertEqual({"1,2,3,4,5": 1.2, "6": 0.5, "7": 1.2}, self.profiles())

    def test_the_arrows_change_it(self):
        panel = self.panel(self.sketch(*U))
        self.field(panel).stepDown()
        self.assertEqual({"1,2,3,4,5": 0.49}, self.profiles())

    def test_use_sets_every_selected_piece(self):
        """Also when the field shows that value already, over mixed ones."""
        panel = self.panel(self.sketch(*U, FAR_ARC))
        self.select(panel, 0)
        self.calculate(panel, *FORUM)
        panel.btn_use_k.click()
        self.assertEqual({"1,2,3,4,5": K, "6": 0.5}, self.profiles())
        self.select(panel, 1, 0)
        self.assertEqual((K, True), (self.field(panel).value(), self.field(panel).property("mixedValues")))
        panel.btn_use_k.click()
        self.assertEqual({"1,2,3,4,5": K, "6": K}, self.profiles())
        self.assertFalse(self.field(panel).property("mixedValues"))

    def test_curved_path_keeps_it_and_an_added_piece_does_not_take_it(self):
        sketch = self.sketch(*U, FAR_ARC)
        panel = self.panel(sketch, *(f"Edge{number}" for number in range(1, 6)))
        self.type(self.field(panel), "0.3634")
        panel.combo_piece_mode.setCurrentIndex(1)
        self.assertEqual([K, K], [self.profiles()[edge] for edge in "24"])
        panel.combo_piece_mode.setCurrentIndex(0)
        self.assertEqual({"1,2,3,4,5": K}, self.profiles())
        Gui.Selection.addSelection(self.doc.Name, sketch.Name, "Edge6")
        self.assertEqual({"1,2,3,4,5": K, "6": 0.5}, self.profiles())

    def test_a_bend_without_length_is_told(self):
        panel = self.panel(self.sketch(*U))
        (preview,) = panel._objects.values()
        self.type(self.field(panel), "-5")
        self.assertEqual(NO_LENGTH.format(preview.Label, "-5", "Edge4", "-4"), self.errors(panel))
        # The calculator helps to correct it, in the section as it is turned now.
        panel.form_proxy.combo_size.setCurrentText("20x2.5")
        self.assertEqual("0.3634", self.calculate(panel, *FORUM))
        panel.btn_use_k.click()
        self.assertEqual("", self.errors(panel))
        self.assertEqual("Valid", preview.getStatusString())
        self.assertAlmostEqual(874.16, preview.Length.Value, places=2)


class TestCalculator(PanelCase):
    def test_the_forum(self):
        """Nothing changes until Use. Its 541.37 is rounded: 0.49993."""
        panel = self.panel(self.sketch(*U))
        (preview,) = panel._objects.values()
        self.assertFalse(self.shows(panel, "bend_k_calculator"))
        panel.btn_bend_k_calculator.click()
        self.assertTrue(self.shows(panel, "bend_k_calculator"))
        self.assertEqual((90, "", False), self.state(panel))
        self.assertEqual("0.3634", self.calculate(panel, 537.08, 557.08))
        self.assertEqual("0.4999", self.calculate(panel, 541.37, 557.08))
        self.assertEqual("0.3634", self.calculate(panel, *FORUM))
        self.assertEqual((0.5, 0.5), (self.field(panel).value(), preview.BendKFactor))
        panel.btn_use_k.click()
        self.assertEqual((K, K), (self.field(panel).value(), preview.BendKFactor))
        self.assertAlmostEqual(874.16, preview.Length.Value, places=2)
        panel.btn_bend_k_calculator.click()
        self.assertFalse(self.shows(panel, "bend_k_calculator"))

    def state(self, panel):
        return panel.sb_test_angle.value(), panel.label_calculated_k.text(), panel.btn_use_k.isEnabled()

    def test_without_a_value_there_is_no_k(self):
        panel = self.panel(self.sketch(*U))
        for values in ((0, 557.08, 90), (537.08, 0, 90), (537.08, 557.08, 0)):
            self.assertEqual("", self.calculate(panel, *values))
            self.assertFalse(panel.btn_use_k.isEnabled())
            self.assertEqual("", self.errors(panel))
        self.assertEqual("-0.5915", self.calculate(panel, 500, 550, 90))
        self.assertTrue(panel.btn_use_k.isEnabled())
        self.assertEqual("1.3183", self.calculate(panel, 510, 500, 90))

    def test_the_section_of_the_panel(self):
        """40 x 20, flat and on edge: also turned while the piece is in error."""
        param = get_param_group(writable=True)
        param.SetString("Default Profile Family", "Rectangular Hollow")
        param.SetString("Default Profile Size", "40x20x2")
        panel = self.panel(self.sketch(*U))
        self.assertEqual("0.3634", self.calculate(panel, 537.08, 557.08))
        panel.set_rotation(90)
        self.assertEqual("0.6817", panel.label_calculated_k.text())
        self.type(self.field(panel), "-900")
        self.assertNotEqual("", self.errors(panel))
        self.assertEqual("0.6817", panel.label_calculated_k.text())
        panel.set_rotation(0)
        self.assertNotEqual("", self.errors(panel))
        self.assertEqual("0.3634", panel.label_calculated_k.text())
        panel.btn_use_k.click()
        self.assertEqual("", self.errors(panel))
        panel.form_proxy.combo_family.setCurrentText("Square Hollow")
        panel.form_proxy.combo_size.setCurrentText("40x3.0")
        self.assertEqual("0.6817", panel.label_calculated_k.text())

    def test_an_angle_section(self):
        """The outer face of a piece bent on its nominal length gives 0.5, turned and mirrored too."""
        param = get_param_group(writable=True)
        param.SetString("Default Profile Family", "Unequal Leg Angles")
        param.SetString("Default Profile Size", "40x20x4")
        panel = self.panel(self.sketch(arc(0, 0, 100, 0, 90)))
        (preview,) = panel._objects.values()
        differences = set()
        for turn in (0, 90):
            for mirrored in (False, True):
                with self.subTest(turn=turn, mirrored=mirrored):
                    panel.set_rotation(turn)
                    panel.form_proxy.cb_mirror_h.setChecked(mirrored)
                    panel.form_proxy.cb_mirror_v.setChecked(mirrored)
                    outer = preview.Shape.optimalBoundingBox(False).XMax * math.pi / 2
                    nominal = preview.BendRadius.Value * math.pi / 2
                    differences.add(round(outer - nominal, 2))
                    more = gain(0.3, (90, 40 if turn else 20))
                    # The fields round the lengths to 0.01 mm.
                    self.assertAlmostEqual(0.5, float(self.calculate(panel, nominal, outer)), delta=0.0004)
                    self.assertAlmostEqual(0.3, float(self.calculate(panel, nominal + more, outer)), delta=0.0004)
        self.assertEqual(4, len(differences))

    def test_in_inches(self):
        use_schema(self, IMPERIAL_DECIMAL)
        panel = self.panel(self.sketch(*U))
        panel.btn_bend_k_calculator.click()
        self.type(panel.sb_test_cut, "34.4157")
        self.type(panel.sb_test_outer, "35.9905")
        self.type(panel.sb_test_angle, "180")
        self.assertAlmostEqual(874.16, panel.sb_test_cut.value(), delta=0.002)
        self.assertEqual("0.3634", panel.label_calculated_k.text())
        self.assertNotIn("in", self.field(panel).text())
        panel.btn_use_k.click()
        self.assertEqual({"1,2,3,4,5": K}, self.profiles())


class TestEdit(PanelCase):
    def piece(self, *curves, **options):
        (profile,) = self.make(self.sketch(*curves), **options)
        return profile

    def make(self, sketch, k_factor=0.5):
        panel = self.panel(sketch)
        self.assertTrue(panel.accept(defer=False))
        profiles = [obj for obj in self.doc.Objects if hasattr(obj, "BendKFactor")]
        for profile in profiles:
            profile.BendKFactor = k_factor
        self.doc.recompute()
        self.doc.clearUndos()
        return profiles

    def test_an_untouched_value_stays_to_the_last_digit(self):
        profile = self.piece(*U, k_factor=0.363380123456)
        panel = self.edit(profile)
        self.assertTrue(self.shows(panel))
        self.assertEqual(K, self.field(panel).value())
        leave(self.field(panel))
        panel.set_offset(3, 0)
        self.assertEqual(0.363380123456, profile.BendKFactor)
        self.assertTrue(panel.accept())
        self.assertEqual((0.363380123456, 3), (profile.BendKFactor, profile.OffsetX.Value))

    def test_it_changes_it_in_one_undo_step(self):
        profile = self.piece(*U)
        panel = self.edit(profile)
        self.assertAlmostEqual(882.74, panel.form_proxy.sb_length.value(), delta=0.06)
        self.type(self.field(panel), "0.3634")
        self.assertAlmostEqual(874.16, profile.Length.Value, places=2)
        self.assertAlmostEqual(874.16, panel.form_proxy.sb_length.value(), delta=0.06)
        self.assertTrue(panel.accept())
        self.assertEqual((K, 1), (profile.BendKFactor, self.doc.UndoCount))
        self.assertAlmostEqual(874.16, profile.Length.Value, places=2)
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(0.5, profile.BendKFactor)

    def test_cancel_gives_it_back(self):
        profile = self.piece(*U, k_factor=0.363380123456)
        before = profile.Length.Value
        panel = self.edit(profile)
        self.type(self.field(panel), "0.2")
        self.assertEqual(0.2, profile.BendKFactor)
        self.assertTrue(panel.reject())
        self.doc.recompute()
        self.assertEqual((0.363380123456, before), (profile.BendKFactor, profile.Length.Value))

    def test_the_calculator(self):
        profile = self.piece(*U)
        panel = self.edit(profile)
        self.assertEqual("0.3634", self.calculate(panel, *FORUM))
        self.assertEqual(0.5, profile.BendKFactor)
        panel.btn_use_k.click()
        self.assertTrue(panel.accept())
        self.assertEqual(K, profile.BendKFactor)
        self.assertAlmostEqual(874.16, profile.Length.Value, places=2)

    def test_a_bend_without_length_is_told(self):
        profile = self.piece(*U)
        panel = self.edit(profile)
        self.type(self.field(panel), "-5")
        self.assertEqual(NO_LENGTH.format(profile.Label, "-5", "Edge4", "-4"), self.errors(panel))
        self.type(self.field(panel), "0")
        self.assertEqual("", self.errors(panel))

    def test_a_straight_profile_has_none_and_keeps_its_own(self):
        profile = self.piece(STRAIGHT, k_factor=0.123456789)
        panel = self.edit(profile)
        self.assertFalse(self.shows(panel))
        panel.set_offset(3, 0)
        self.assertTrue(panel.accept())
        self.assertEqual(0.123456789, profile.BendKFactor)

    def test_an_expression_drives_it(self):
        profile = self.piece(*U)
        panel = self.edit(profile)
        self.assertTrue(Gui.ExpressionBinding(self.field(panel)).isBound())
        self.calculate(panel, *FORUM)
        self.assertTrue(panel.btn_use_k.isEnabled())
        self.assertTrue(panel.reject())
        profile.setExpression("BendKFactor", "0.1 + 0.2")
        self.doc.recompute()
        panel = self.edit(profile)
        self.assertAlmostEqual(0.3, self.field(panel).value())
        self.assertEqual("0.3634", self.calculate(panel, *FORUM))
        self.assertFalse(panel.btn_use_k.isEnabled())
        panel.set_offset(3, 0)
        self.assertTrue(panel.accept())
        self.assertIsNotNone(expression_of(profile, "BendKFactor"))
        self.assertAlmostEqual(0.3, profile.BendKFactor)


class TestLifetime(PanelCase):
    def test_it_leaves_no_widget_and_no_wrapper(self):
        sketch = self.sketch(*U)
        self.addCleanup(Gui.Control.closeDialog)
        _flush_deferred_deletes()
        baseline, counts = set(stale_wrappers()), []
        for _ in range(3):
            Gui.Selection.addSelection(self.doc.Name, sketch.Name)
            panel = CreateProfileTaskPanel()
            Gui.Control.showDialog(panel)
            self.calculate(panel, *FORUM)
            panel.btn_use_k.click()
            QtCore.QCoreApplication.processEvents()
            panel.reject()
            panel = None
            Gui.Control.closeDialog()
            Gui.Selection.clearSelection()
            _flush_deferred_deletes()
            counts.append(len(QtWidgets.QApplication.allWidgets()))
        self.assertEqual(counts[1:], counts[:1] * 2)
        self.assertEqual([], sorted(set(stale_wrappers()) - baseline))


del ErrorCase, PanelCase


if __name__ == "__main__":
    unittest.main()
