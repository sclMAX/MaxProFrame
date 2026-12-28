"""A trimmed bent piece on a sketch left with the one straight edge of its cut keeps that cut (curved profiles, #276)."""

import itertools
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
from miter_helpers import keep_auto_preview
from test_bent_bevels import SHARP
from test_bent_trims import TrimCase, U
from test_profile_chain import arc, line

from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel

WAYS = tuple(itertools.product((0, 1), repeat=2))
TIPS = (App.Vector(), 200), (App.Vector(300, 400, 0), 300)


class TestLeftStraight(TrimCase):
    def setUp(self):
        super().setUp()
        keep_auto_preview(self, False)

    def bent_on_sketch(self, *ways):
        """An L: a leg of 200 along X to its tip at 0, and one of 300 along Y; each line drawn from its tip or to it."""
        curves = [line(0, 0, 200, 0), arc(200, 100, 100, 270, 360), line(300, 100, 300, 400)]
        curves[0] = curves[0] if ways[0] else line(200, 0, 0, 0)
        curves[2] = curves[2] if ways[1] else line(300, 400, 300, 100)
        return self.make(self.sketch(curves), SHARP)

    def leg(self, piece, tip):
        """The name of the edge of the path of ``piece`` that ends at ``tip``: FreeCAD numbers them along the path."""
        path = piece.Target[0]
        ends = {f"Edge{i}": edge.Vertexes for i, edge in enumerate(path.Shape.Edges, 1)}
        return next(name for name, points in ends.items() if min((at.Point - tip).Length for at in points) < 1e-6)

    def tip_at(self, piece, point):
        """Which end of ``piece`` is at ``point``: 0, A, or 1, B."""
        return next(at for at, (tip, _) in enumerate(self.tips(piece)) if (tip - point).Length < 1e-6)

    def follow(self, piece, names):
        """``piece`` over the edges ``names`` of its path."""
        path = piece.Target[0]
        piece.Target, piece.AttachmentSupport = (path, names), [(path, names[0])]
        self.doc.recompute()

    def trimmed(self, ways, tip, out):
        """(the bent piece, its trim ``out`` ahead of ``tip``, the edge of the cut)."""
        bent = self.bent_on_sketch(*ways)
        at = self.tip_at(bent, tip)
        trim = self.trim(bent, self.wall_at(bent, at, out), keep="Start" if at else "End")
        return bent, trim, self.leg(bent, tip)

    def assert_length(self, trim, length):
        self.assertEqual(trim.getStatusString(), "Valid")
        self.assertAlmostEqual(trim.Length.Value, length, places=4)

    def test_it_keeps_the_leg_of_its_cut(self):
        for ways, (tip, length), out in itertools.product(WAYS, TIPS, (-30, 40)):
            with self.subTest(ways=ways, length=length, out=out):
                bent, trim, leg = self.trimmed(ways, tip, out)
                whole, keep, names = trim.Shape.copy(), trim.KeepEnd, bent.Target[1]
                for _ in range(2):
                    self.follow(bent, [leg])
                    self.assert_length(trim, length + out)
                    self.assertAlmostEqual(trim.Shape.cut(whole).Volume, 0, delta=1)
                    self.follow(bent, names)
                    self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", keep))
                    self.same(trim.Shape, whole)

    def test_the_leg_edited_meanwhile(self):
        for ways in WAYS:
            with self.subTest(ways=ways):
                bent, trim, leg = self.trimmed(ways, App.Vector(), -30)
                self.follow(bent, [leg])
                sketch = bent.Target[0]
                joint = 2 if ways[0] else 1
                tip = 3 - joint
                for point, x, length in ((joint, 250, 220), (tip, -40, 220), (joint, 350, 320), (tip, 0, 320)):
                    sketch.moveGeometry(0, point, App.Vector(x, 0, 0), False)
                    self.doc.recompute()
                    self.assert_length(trim, length)

    def test_the_other_leg_for_a_while(self):
        for ways, (tip, _) in itertools.product(WAYS, TIPS):
            with self.subTest(ways=ways, tip=tuple(tip)):
                bent, trim, _ = self.trimmed(ways, tip, 40)
                whole, keep, names = trim.Shape.copy(), trim.KeepEnd, bent.Target[1]
                other = next(self.leg(bent, at) for at, _ in TIPS if at != tip)
                for edges in ([other], names):
                    self.follow(bent, edges)
                self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", keep))
                self.same(trim.Shape, whole)

    def test_both_legs_keep_their_trims_once_bent_again(self):
        u = self.bent(U, SHARP)
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        beam = self.bar(a + ahead * 60 - side * 100, b + ahead * 60 + side * 100)
        both = self.trim(self.trim(u, (beam, ()), keep="End"), (beam, ()), keep="Start")
        before, names = both.Shape.copy(), u.Target[1]
        for edges in (names[:1], names):
            self.follow(u, edges)
        self.assertEqual(both.getStatusString(), "Valid")
        self.same(both.Shape, before)

    def test_the_side_changed_while_it_is_straight(self):
        """By the panel, whatever KeepEnd says."""
        for ways in WAYS:
            with self.subTest(ways=ways):
                bent, trim, leg = self.trimmed(ways, App.Vector(), -30)
                self.follow(bent, [leg])
                self.assert_length(trim, 170)
                before = trim.KeepEnd
                panel = ExtendCutTaskPanel(edited=trim)
                self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
                panel._flip(panel.profiles)
                panel._update_preview(force=True)
                self.assert_length(trim, 30)
                self.assertTrue(panel.reject())
                self.assert_length(trim, 170)
                self.assertEqual(trim.KeepEnd, before)
                panel = ExtendCutTaskPanel(edited=trim)
                panel.form.sb_gap.setValue(5)
                self.assertTrue(panel.accept(), panel._error)
                self.assert_length(trim, 165)
                panel = ExtendCutTaskPanel(edited=trim)
                panel._flip(panel.profiles)
                self.assertTrue(panel.accept(), panel._error)
                self.assert_length(trim, 25)

    def test_keep_end_set_by_hand_while_it_is_straight(self):
        """It names an end of the line as it runs from then on, also once it is set back."""
        for ways in WAYS:
            with self.subTest(ways=ways):
                bent, trim, leg = self.trimmed(ways, App.Vector(), -30)
                self.follow(bent, [leg])
                first, other = trim.KeepEnd, "End" if trim.KeepEnd == "Start" else "Start"
                for keep in (other, first, other):
                    trim.KeepEnd = keep
                    self.doc.recompute()
                    # The line runs from its first point; the wall is 30 from the tip at 0.
                    start_is_tip = bool(ways[0])
                    self.assert_length(trim, 30 if (keep == "Start") == start_is_tip else 170)

    def test_the_line_attached_the_other_way(self):
        for ways in WAYS:
            with self.subTest(ways=ways):
                bent, trim, leg = self.trimmed(ways, App.Vector(), -30)
                self.follow(bent, [leg])
                for reverse in (True, False):
                    bent.MapReversed, bent.MapPathParameter = reverse, 0 if reverse else 1
                    self.doc.recompute()
                    self.assertEqual(bent.getStatusString(), "Valid")
                    self.assert_length(trim, 170)

    def test_saved_and_opened(self):
        """Bent, and already left straight; then without its path, which the panel still opens."""
        bent, trim, leg = self.trimmed((1, 1), App.Vector(), -30)
        names = bent.Target[1]
        for edges in (names, [leg]):
            self.follow(bent, edges)
            folder = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, folder, True)
            path = os.path.join(folder, "left.FCStd")
            self.doc.saveAs(path)
            opened = bent.Name, trim.Name
            App.closeDocument(self.doc.Name)
            self.doc = App.openDocument(path)
            bent, trim = (self.doc.getObject(name) for name in opened)
            self.assertEqual([obj.Name for obj in self.doc.Objects if "Touched" in obj.State], [])
            self.follow(bent, [leg])
            trim.touch()
            self.doc.recompute()
            self.assert_length(trim, 170)
        self.doc.removeObject(bent.Target[0].Name)
        self.doc.recompute()
        ExtendCutTaskPanel(edited=trim).reject()

    def test_undo(self):
        self.doc.UndoMode = 1
        bent, trim, leg = self.trimmed((1, 1), App.Vector(), -30)
        whole, names = trim.Length.Value, bent.Target[1]
        for edges in ([leg], names, [leg]):
            self.doc.openTransaction("edges")
            path = bent.Target[0]
            bent.Target, bent.AttachmentSupport = (path, edges), [(path, edges[0])]
            self.doc.commitTransaction()
            self.doc.recompute()
        self.assert_length(trim, 170)
        for length in (whole, 170, whole):
            self.doc.undo()
            self.doc.recompute()
            self.assert_length(trim, length)


if __name__ == "__main__":
    unittest.main()
