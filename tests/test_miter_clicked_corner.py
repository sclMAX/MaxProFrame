"""End Miter at the corner nearest the clicks, of two pieces that meet at both (odd/tasks/miter-clicked-corner.md)."""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
from miter_helpers import keep_auto_preview
from PySide import QtWidgets
from test_folded_bar_panel import FoldedPanelFixture
from test_folded_bar_tools import face_at
from test_folded_bent import HIGH, LEFT, LOW, TWO_LENGTH, FrameTrims, Z, fold_gain
from test_profile_chain import line

from freecad.maxproframe import create_end_miter_tool
from freecad.maxproframe.create_end_miter_tool import EndMiterTaskPanel, make_end_miter_profile
from freecad.maxproframe.folded_bar import make_folded_bar

# Clicks on the top of the two pieces of the frame, 100 mm from each corner.
LEFT_LOW, LEFT_HIGH = App.Vector(300, -300, 40), App.Vector(-400, 200, 40)
RIGHT_LOW, RIGHT_HIGH = App.Vector(400, -200, 40), App.Vector(-300, 300, 40)
REFUSED = "{} cannot be cut at its folded corner with {}."


class CornerCase(FoldedPanelFixture, FrameTrims):
    def setUp(self):
        super().setUp()
        keep_auto_preview(self, False)
        self.opened = []
        self.addCleanup(lambda: [panel.closed() for panel in self.opened])

    def open_panel(self, *clicks, gap=0.0, **options):
        """The panel after ``clicks``, (object, point); without a point, as one in the tree."""
        for panel in self.opened:
            panel.closed()
        panel = EndMiterTaskPanel(**options)
        self.opened.append(panel)
        Gui.Selection.clearSelection()
        Gui.Selection.addObserver(panel)
        for obj, point in clicks:
            self.click(obj, point)
        panel.form.sb_gap.setValue(gap)
        return panel

    def click(self, obj, point=None):
        where = () if point is None else (face_at(obj, point), *point)
        Gui.Selection.addSelection(self.doc.Name, obj.Name, *where)
        self.events()

    def accept(self, panel):
        """The End Miters OK makes."""
        before = self.trims()
        self.assertTrue(panel.accept(), panel.form.message_label.text())
        made = [obj for obj in self.trims() if obj not in before]
        self.assertEqual(["Valid"] * len(made), [obj.getStatusString() for obj in made])
        return made

    def trims(self):
        return [obj for obj in self.doc.Objects if getattr(obj, "TrimmedProfileType", None) == "End Miter"]

    def assert_cuts(self, trims, *corners):
        """Each of ``trims`` changes its body at ``corners``, not at the other one."""
        for trim in trims:
            self.assertEqual("Valid", trim.getStatusString())
            self.assertEqual({corner.x for corner in corners}, self.cut_corners(trim), trim.Label)

    def cut_corners(self, trim):
        """The X of the corners of the frame where ``trim`` changes its body."""
        new, old = trim.Shape, trim.TrimmedBody.Shape
        changed = [solid.CenterOfMass for one, two in ((new, old), (old, new)) for solid in one.cut(two).Solids]
        return {min((LOW, HIGH), key=point.distanceToPoint).x for point in changed}

    def gap(self, pieces, corner):
        box = Part.makeBox(200, 200, 200, corner - App.Vector(100, 100, 100))
        one, two = (piece.Shape.common(box) for piece in pieces)
        return one.distToShape(two)[0]

    def assert_markers(self, panel, *corners):
        points = [point for point, _ in panel.markers()]
        self.assertEqual(len(corners), len(points))
        for point, corner in zip(points, corners):
            self.assertLess(point.distanceToPoint(corner), 1e-3)

    def assert_refused(self, panel, *pairs):
        messages = [REFUSED.format(a.Label, b.Label) for a, b in pairs]
        self.assertEqual("\n".join(messages), panel.form.message_label.text())
        box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        panel.modifyStandardButtons(box)
        self.assertFalse(box.button(QtWidgets.QDialogButtonBox.Ok).isEnabled())
        self.assertFalse(panel.accept())
        self.assertEqual(([], []), (self.trims(), panel.markers()))


class TestClickedCorner(CornerCase):
    def test_each_corner_has_its_own_miter(self):
        """S1, S2, S5: edited, saved and opened, copied and with the sketch changed, each keeps its corner."""
        left, right = self.two()
        panel = self.open_panel((left, LEFT_LOW), (right, RIGHT_LOW), gap=1)
        self.assertEqual("1 joint will be created.", panel.form.message_label.text())
        self.assert_markers(panel, LOW)
        low = self.accept(panel)
        self.assertEqual([left, right], [trim.TrimmedBody for trim in low])
        self.assert_cuts(low, LOW)

        high = self.accept(self.open_panel((low[0], LEFT_HIGH), (low[1], RIGHT_HIGH), gap=2))
        self.assertEqual(low, [trim.TrimmedBody for trim in high])
        self.assert_cuts(high, HIGH)

        panel = self.open_panel(edited=low[0])
        panel.form.sb_gap.setValue(3)
        self.assertTrue(panel.accept())
        self.assert_cuts(low, LOW)
        self.assert_cuts(high, HIGH)
        self.assertAlmostEqual(3, self.gap(high, LOW), places=4)
        self.assertAlmostEqual(2, self.gap(high, HIGH), places=4)

        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        file = os.path.join(folder, "corners.FCStd")
        self.doc.saveCopy(file)
        again = App.openDocument(file)
        self.addCleanup(App.closeDocument, again.Name)
        saved = [again.getObject(trim.Name) for trim in (*low, *high)]
        for trim in saved:
            trim.touch()
        again.recompute()
        self.assert_cuts(saved[:2], LOW)
        self.assert_cuts(saved[2:], HIGH)
        copied = again.copyObject(saved[0], True)
        again.recompute()
        self.assert_cuts([copied], LOW)
        # The left piece ends 60 mm before the corner: they meet at the other one only, and the miter goes on to its own.
        sketch = saved[0].TrimmedBody.Target[0]
        sketch.Geometry = [line(340, -300, -300, -300), *sketch.Geometry[1:]]
        again.recompute()
        self.assert_cuts(saved[:2], LOW)

    def test_the_click_nearest_a_corner_decides_and_a_new_one_replaces_it(self):
        left, right = self.two()
        middle = App.Vector(-300, -300, 40)
        panel = self.open_panel((left, middle), (right, RIGHT_HIGH))
        self.assert_markers(panel, HIGH)
        self.click(left, LEFT_LOW + App.Vector(50, 0, 0))
        self.assert_markers(panel, LOW)
        panel.form.cb_auto_update.setChecked(True)
        self.assert_cuts(self.trims(), LOW)
        # The preview follows the click to the other corner.
        for trim, point in zip(self.trims(), (LEFT_HIGH, RIGHT_HIGH)):
            self.click(trim, point)
        self.assert_cuts(self.trims(), HIGH)
        self.assertTrue(panel.reject())

    def test_a_u_closed_by_a_straight_tube_selected_before_the_command(self):
        left, right = self.bent(LEFT), self.tube(tuple(HIGH), tuple(LOW))
        for obj, point in ((left, App.Vector(300, -300, 20)), (right, App.Vector(320, -240, 20))):
            self.click(obj, point)
        pieces, _, clicks = create_end_miter_tool._preselected()
        self.assertEqual([left, right], pieces)
        self.assert_cuts(self.accept(self.open_panel(members=pieces, clicks=clicks)), LOW)

    def test_without_a_point_both_corners(self):
        """S3, and S5: the miters of a script and of the saved projects."""
        left, right = self.two()
        panel = self.open_panel((left, None), (right, None))
        self.assertEqual("2 joints will be created.", panel.form.message_label.text())
        self.assert_cuts(self.accept(panel), LOW, HIGH)

    def test_from_a_script(self):
        left, right = self.two()
        both, start = make_end_miter_profile(left, [right]), make_end_miter_profile(left, [right], end="Start")
        end = make_end_miter_profile(left, [right], end="End")
        self.doc.recompute()
        self.assert_cuts([both], LOW, HIGH)
        self.assertCountEqual([{LOW.x}, {HIGH.x}], [self.cut_corners(start), self.cut_corners(end)])
        # Edited, a miter of both corners is still one.
        panel = self.open_panel(edited=both)
        panel.form.sb_gap.setValue(3)
        self.assertTrue(panel.accept())
        self.assert_cuts([both], LOW, HIGH)
        count = len(self.doc.Objects)
        with self.assertRaisesRegex(ValueError, "Unknown end 'A'. Valid: Start, End"):
            make_end_miter_profile(left, [right], end="A")
        self.assertEqual(count, len(self.doc.Objects))


class TestFoldedCorner(CornerCase):
    def test_a_folded_frame_of_two_pieces(self):
        """S3, S4: on the bar."""
        left, right = self.two()
        bar = make_folded_bar([left, right], self.CORNERS)
        whole = bar.Shape.copy()
        self.assert_refused(self.open_panel((bar, LEFT_HIGH), (bar, RIGHT_HIGH)), (left, right))
        # From the tree, only the open corner.
        panel = self.open_panel((left, None), (right, None))
        self.assert_markers(panel, LOW)
        panel.clean()
        made = self.accept(self.open_panel((bar, LEFT_LOW), (bar, RIGHT_LOW), gap=1))
        self.assert_cuts(made, LOW)
        self.assert_frame(bar, whole, made, LOW, TWO_LENGTH + fold_gain(90, self.CORNERS) + 40 - 2**0.5)

    def test_a_folded_frame_of_straight_tubes(self):
        """S4: whatever is picked, and also a loose tube at the fold; the open corner takes its miter."""
        tubes, _ = self.make_bar()
        bottom, right, _, left = tubes
        self.assert_refused(
            self.open_panel((bottom, App.Vector(250, 0, 25)), (right, App.Vector(300, 50, 25))), (bottom, right)
        )
        self.assert_refused(self.open_panel((bottom, None), (right, None)), (bottom, right))
        loose = self.tube((300, 0, 0), (300, 0, 300))
        self.assert_refused(self.open_panel((bottom, App.Vector(250, 0, 25)), (loose, None)), (bottom, right))
        # From the tree the folds are left out while another corner is there to miter.
        self.assert_markers(self.open_panel(*((tube, None) for tube in tubes)), App.Vector())
        made = self.accept(self.open_panel((bottom, App.Vector(50, 0, 25)), (left, App.Vector(0, 50, 25))))
        self.assertEqual([bottom, left], [trim.TrimmedBody for trim in made])
