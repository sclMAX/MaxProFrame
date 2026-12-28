"""An Extend / Cut asks for its side again when its bent piece is left straight, or bent again (curved profiles, #276)."""

import itertools
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
from miter_helpers import keep_auto_preview
from test_bent_bevels import SHARP
from test_bent_trims import TrimCase
from test_profile_chain import arc, line

from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.ff_tools import get_param_group
from freecad.maxproframe.profile_factory import make_profile

WAYS = tuple(itertools.product((0, 1), repeat=2))
ASKS = (
    "{}: its path was bent and now is straight, or the other way round: edit this cut, check the side it keeps and press "
    "OK, or change it with Flip side"
)


class TestTheSideIsAskedAgain(TrimCase):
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

    def assert_asks(self, trim, before):
        """In error for its side, with KeepEnd and the shape it had ``before``."""
        self.assertEqual(trim.getStatusString(), ASKS.format(trim.TrimmedBody.Label))
        self.assertEqual((trim.KeepEnd, trim.Length.Value), before)

    def left(self, ways, tip=App.Vector()):
        """(bent piece, its trim in error now that it is left with the leg of the cut, all its edges)."""
        bent, trim, leg = self.trimmed(ways, tip, -30)
        names, before = bent.Target[1], (trim.KeepEnd, trim.Length.Value)
        self.follow(bent, [leg])
        self.assert_asks(trim, before)
        return bent, trim, names

    def panel(self, trim):
        panel = ExtendCutTaskPanel(edited=trim)
        self.addCleanup(lambda: panel._closed or panel.reject())
        return panel

    def test_it_recovers_when_the_path_is_back(self):
        for ways in WAYS:
            with self.subTest(ways=ways):
                bent, trim, leg = self.trimmed(ways, App.Vector(), -30)
                whole, before, names = trim.Shape.copy(), (trim.KeepEnd, trim.Length.Value), bent.Target[1]
                other = self.leg(bent, App.Vector(300, 400, 0))
                for edge in (leg, other):
                    self.follow(bent, [edge])
                    self.assert_asks(trim, before)
                    self.same(trim.Shape, whole)
                    self.follow(bent, names)
                    self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", before[0]))
                    self.same(trim.Shape, whole)

    def test_ok_flip_side_and_keep_end_confirm_it(self):
        for undo, ways in itertools.product((1, 0), WAYS):
            for how in ("ok", "flip", "keep"):
                with self.subTest(undo=undo, ways=ways, how=how):
                    self.doc.UndoMode = undo
                    bent, trim, names = self.left(ways)
                    before = trim.KeepEnd, trim.Length.Value
                    if how == "keep":
                        self.doc.openTransaction("keep")
                        trim.KeepEnd = "End" if trim.KeepEnd == "Start" else "Start"
                        self.doc.commitTransaction()
                        self.doc.recompute()
                    else:
                        panel = self.panel(trim)
                        if how == "flip":
                            panel._flip(panel.profiles)
                        self.assertTrue(panel.accept(), panel._error)
                    # The name of an end of the line as it runs: from the tip when it was drawn so.
                    named = {"Start": 30, "End": 170}[before[0]] if ways[0] else {"Start": 170, "End": 30}[before[0]]
                    self.assert_length(trim, named if how == "ok" else 200 - named)
                    trim.touch()
                    self.doc.recompute()
                    self.assert_length(trim, named if how == "ok" else 200 - named)
                    if undo:
                        confirmed = trim.KeepEnd, trim.Length.Value
                        self.doc.undo()
                        self.doc.recompute()
                        self.assertFalse(trim.isValid())
                        self.assertEqual(trim.KeepEnd, before[0])
                        self.doc.redo()
                        self.doc.recompute()
                        self.assertEqual((trim.KeepEnd, trim.Length.Value), confirmed)
                    self.follow(bent, names)
                    self.assertFalse(trim.isValid())

    def test_the_panel_opens_with_the_piece_ok_leaves(self):
        """Also with Update automatically off: OK would hold an end nobody saw."""
        param = get_param_group(writable=True)
        for auto in (True, False):
            with (
                self.subTest(auto=auto),
                mock.patch.object(ExtendCutTaskPanel, "auto_preview_param", "Test Auto Preview"),
            ):
                param.SetBool("Test Auto Preview", auto)
                self.addCleanup(param.RemBool, "Test Auto Preview")
                _, trim, _ = self.left((1, 1))
                panel = self.panel(trim)
                self.assertEqual(panel.form.cb_auto_update.isChecked(), auto)
                self.assert_length(trim, 30)
                self.assertEqual(len(panel.form.profiles_list.selectedItems()), 1)
                panel._flip(panel.profiles)
                if not auto:
                    panel._update_preview(force=True)
                self.assert_length(trim, 170)
                self.assertTrue(panel.accept(), panel._error)
                self.assert_length(trim, 170)

    def test_cancel_leaves_it_asking(self):
        for undo in (1, 0):
            with self.subTest(undo=undo):
                self.doc.UndoMode = undo
                bent, trim, names = self.left((1, 1))
                keep = trim.KeepEnd
                panel = self.panel(trim)
                panel._flip(panel.profiles)
                panel._update_preview(force=True)
                self.assertTrue(trim.isValid())
                panel.reject()
                trim.touch()
                self.doc.recompute()
                self.assertEqual((trim.isValid(), trim.KeepEnd), (False, keep))
                self.follow(bent, names)
                self.assertEqual(trim.getStatusString(), "Valid")

    def test_cancel_on_one_saved_without_the_record(self):
        for undo in (1, 0):
            with self.subTest(undo=undo):
                self.doc.UndoMode = undo
                bent, trim, leg = self.trimmed((1, 1), App.Vector(), -30)
                before = trim.KeepEnd, trim.Length.Value
                trim.removeProperty("CutPath")
                panel = self.panel(trim)
                panel.form.sb_gap.setValue(5)
                panel._update_preview(force=True)
                panel.reject()
                trim.touch()
                self.doc.recompute()
                self.follow(bent, [leg])
                self.assert_asks(trim, before)

    def test_keep_end_set_to_the_value_it_has(self):
        for ways in WAYS:
            with self.subTest(ways=ways):
                _, trim, _ = self.left(ways)
                keep = trim.KeepEnd
                trim.KeepEnd = keep
                trim.touch()
                self.doc.recompute()
                self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", keep))

    def test_undo_with_the_recomputes_out_of_the_steps(self):
        self.doc.UndoMode = 1
        bent, trim, leg = self.trimmed((1, 1), App.Vector(), -30)
        path, names, keep, whole = *bent.Target, trim.KeepEnd, trim.Length.Value

        def edges(names):
            bent.Target, bent.AttachmentSupport = (path, names), [(path, names[0])]

        other = "End" if keep == "Start" else "Start"
        steps = (lambda: edges([leg]), lambda: setattr(trim, "KeepEnd", other), lambda: edges(names))
        states = [(True, keep)]
        for step in steps:
            self.doc.openTransaction("step")
            step()
            self.doc.commitTransaction()
            self.doc.recompute()
            states.append((trim.isValid(), trim.KeepEnd))
        self.assertEqual(states, [(True, keep), (False, keep), (True, other), (False, other)])
        for count in (1, 2, 3):
            for move, at in ((self.doc.undo, -1 - count), (self.doc.redo, -1)):
                for _ in range(count):
                    move()
                self.doc.recompute()
                self.assertEqual((trim.isValid(), trim.KeepEnd), states[at])
        for _ in steps:
            self.doc.undo()
        self.doc.recompute()
        self.assert_length(trim, whole)

    def test_saved_opened_and_copied(self):
        bent, trim, names = self.left((1, 1))
        copied = self.doc.copyObject([bent.Target[0], bent, trim.TrimmingBoundary[0][0], trim], False)[-1]
        copied.touch()
        self.doc.recompute()
        self.assertFalse(copied.isValid())
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        opened = bent.Name, trim.Name
        self.doc.saveAs(os.path.join(folder, "asks.FCStd"))
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(os.path.join(folder, "asks.FCStd"))
        self.addCleanup(App.closeDocument, self.doc.Name)
        bent, trim = (self.doc.getObject(name) for name in opened)
        trim.touch()
        self.doc.recompute()
        self.assertFalse(trim.isValid())
        self.follow(bent, names)
        self.assertEqual(trim.getStatusString(), "Valid")

    def born_straight(self, keep):
        """(tube on the first leg of a U, its trim 30 mm into the tip of that leg, the attachment of the whole U)."""
        curves = [line(0, 0, 200, 0), arc(200, 60, 60, 270, 360), line(260, 60, 260, 160)]
        sketch = self.sketch(curves + [arc(200, 160, 60, 0, 90), line(200, 220, 0, 220)])
        whole = self.make(sketch, SHARP)
        bent = whole.Target[1], whole.MapReversed, whole.MapPathParameter
        leg = self.leg(whole, App.Vector())
        self.doc.removeObject(whole.Name)
        (tube,) = make_profile([(sketch, [leg])], **SHARP)
        self.doc.recompute()
        trim = make_extend_cut_profile(tube, (self.wall(App.Vector(30, 0, 0), App.Vector(1, 0, 0)), ("Face1",)))
        trim.KeepEnd = keep
        self.doc.recompute()
        self.assertEqual((trim.getStatusString(), hasattr(trim, "CutPath")), ("Valid", False))
        return tube, trim, bent

    def bend(self, tube, bent):
        names, tube.MapReversed, tube.MapPathParameter = bent
        self.follow(tube, names)
        self.assertEqual(tube.getStatusString(), "Valid")

    def test_a_piece_trimmed_straight_and_bent_later(self):
        """With End, or on Auto with legs of two lengths or a target that leans, the other leg was cut, Valid."""
        for undo, keep in itertools.product((1, 0), ("Auto", "Start", "End")):
            for how in ("ok", "keep"):
                with self.subTest(undo=undo, keep=keep, how=how):
                    self.doc.UndoMode = undo
                    tube, trim, bent = self.born_straight(keep)
                    straight = tube.Target[1], tube.MapReversed, tube.MapPathParameter
                    before = trim.KeepEnd, trim.Length.Value
                    self.bend(tube, bent)
                    self.assert_asks(trim, before)
                    self.bend(tube, straight)
                    self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", keep))
                    self.bend(tube, bent)
                    self.assert_asks(trim, before)
                    expected = keep
                    if how == "ok":
                        self.assertTrue(self.panel(trim).accept())
                        if keep == "Auto":  # The panel holds the end it shows.
                            self.assertNotEqual(trim.KeepEnd, "Auto")
                            expected = trim.KeepEnd
                    else:
                        trim.KeepEnd = keep
                        trim.touch()
                        self.doc.recompute()
                    self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", expected))

    def leg_cut(self, trim):
        """The leg of the U of born_straight that is cut: 0, that of the piece trimmed straight, or 1."""
        full = trim.TrimmedBody.Shape
        boxes = [Part.makeBox(200, 60, 60, App.Vector(-50, y - 30, -30)) for y in (0, 220)]
        cut = [abs(trim.Shape.common(box).Volume - full.common(box).Volume) > 100 for box in boxes]
        self.assertEqual(sum(cut), 1)
        return cut.index(True)

    def test_a_target_that_leans_never_moves_it_to_the_other_leg(self):
        """On Auto it went there when the target leaned, before or after the piece was bent."""
        for lean, before in itertools.product((2, 6, -2, -6), (True, False)):
            with self.subTest(lean=lean, before=before):
                tube, trim, bent = self.born_straight("Auto")
                wall = trim.TrimmingBoundary[0][0]
                leaned = App.Placement(wall.Placement.Base, App.Rotation(App.Vector(0, 0, 1), lean))
                if before:
                    wall.Placement = leaned
                    self.doc.recompute()
                    self.assertEqual(trim.getStatusString(), "Valid")
                length = trim.Length.Value
                self.bend(tube, bent)
                self.assert_asks(trim, ("Auto", length))
                panel = self.panel(trim)
                panel._update_preview(force=True)
                if self.leg_cut(trim):
                    panel._flip(panel.profiles)
                self.assertTrue(panel.accept(), panel._error)
                self.assertEqual(self.leg_cut(trim), 0)
                for turn in (leaned.Rotation, App.Rotation(), leaned.Rotation.inverted()):
                    wall.Placement = App.Placement(wall.Placement.Base, turn)
                    self.doc.recompute()
                    self.assertEqual((trim.getStatusString(), self.leg_cut(trim)), ("Valid", 0))

    def test_auto_set_by_hand_on_a_bent_piece_goes_on_choosing(self):
        """Also undone and redone: what tells it from that of a straight piece is kept in the same step."""
        self.doc.UndoMode = 1
        tube, trim, bent = self.born_straight("Auto")
        self.bend(tube, bent)
        self.assertTrue(self.panel(trim).accept())
        wall, held = trim.TrimmingBoundary[0][0], trim.KeepEnd
        self.doc.openTransaction("auto")
        trim.KeepEnd = "Auto"
        self.doc.commitTransaction()
        self.doc.recompute()
        for move, keep in ((None, "Auto"), (self.doc.undo, held), (self.doc.redo, "Auto")):
            if move is not None:
                move()
                self.doc.recompute()
            self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", keep))
        legs = set()
        for lean in (6, -6):
            wall.Placement = App.Placement(wall.Placement.Base, App.Rotation(App.Vector(0, 0, 1), lean))
            self.doc.recompute()
            self.assertEqual(trim.getStatusString(), "Valid")
            legs.add(self.leg_cut(trim))
        self.assertEqual(legs, {0, 1})

    def test_a_side_chosen_straight_brought_back_by_undo_asks(self):
        """End, then Auto, then bent; both undone and bent again: a U was cut at its other leg, Valid."""
        for between in (0, 1):
            with self.subTest(between=between):
                self.doc.UndoMode = 1
                tube, trim, bent = self.born_straight("End")
                self.doc.openTransaction("auto")
                trim.KeepEnd = "Auto"
                self.doc.commitTransaction()
                self.doc.recompute()
                self.doc.openTransaction("bend")
                names, tube.MapReversed, tube.MapPathParameter = bent
                tube.Target, tube.AttachmentSupport = (tube.Target[0], names), [(tube.Target[0], names[0])]
                self.doc.commitTransaction()
                self.doc.recompute()
                self.assertFalse(trim.isValid())
                for _ in range(2):
                    self.doc.undo()
                    if between:
                        self.doc.recompute()
                self.doc.recompute()
                self.assertEqual((len(tube.Target[1]), trim.KeepEnd, trim.getStatusString()), (1, "End", "Valid"))
                self.bend(tube, bent)
                self.assertEqual((trim.isValid(), trim.KeepEnd), (False, "End"))

    def test_a_confirmation_cancelled_or_undone_asks_again(self):
        for undo in (1, 0):
            with self.subTest(undo=undo):
                self.doc.UndoMode = undo
                tube, trim, bent = self.born_straight("End")
                before = trim.KeepEnd, trim.Length.Value
                self.bend(tube, bent)
                panel = self.panel(trim)
                panel._update_preview(force=True)
                self.assertTrue(trim.isValid())
                panel.reject()
                trim.touch()
                self.doc.recompute()
                self.assertEqual((trim.isValid(), trim.KeepEnd), (False, "End"))
        self.doc.UndoMode = 1
        tube, trim, bent = self.born_straight("End")
        self.bend(tube, bent)
        self.assert_asks(trim, before)
        self.doc.openTransaction("keep")
        trim.KeepEnd = "End"
        self.doc.commitTransaction()
        trim.touch()
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        self.doc.undo()
        trim.touch()
        self.doc.recompute()
        self.assertEqual((trim.isValid(), trim.KeepEnd), (False, "End"))

    def test_one_of_an_earlier_version_left_straight_at_once(self):
        for ways in WAYS:
            with self.subTest(ways=ways):
                bent, trim, leg = self.trimmed(ways, App.Vector(), -30)
                before, names = (trim.KeepEnd, trim.Length.Value), bent.Target[1]
                trim.removeProperty("CutPath")
                self.follow(bent, [leg])
                self.assert_asks(trim, before)
                self.follow(bent, names)
                self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", before[0]))

    def test_auto_chosen_once_straight_stays_when_opened(self):
        """What it kept while it was bent says nothing of the straight piece."""
        bent, trim, _ = self.left((1, 1))
        trim.KeepEnd = "Auto"
        self.doc.recompute()
        self.assert_length(trim, 170)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.doc.saveCopy(os.path.join(folder, "auto.FCStd"))
        opened = App.openDocument(os.path.join(folder, "auto.FCStd"))
        self.addCleanup(App.closeDocument, opened.Name)
        trim = opened.getObject(trim.Name)
        trim.touch()
        opened.recompute()
        self.assertEqual(trim.KeepEnd, "Auto")
        self.assert_length(trim, 170)

    def reopened(self, *objects):
        """``objects`` in their document, saved and opened again, which is now the one of the test."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "again.FCStd")
        self.doc.saveCopy(path)
        self.doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, self.doc.Name)
        return [self.doc.getObject(obj.Name) for obj in objects]

    def test_one_on_auto_once_bent_and_saved_straight_by_an_earlier_version(self):
        """A straight piece bent and put back, or undone, before CutPath was kept on Auto: BentMiters stayed in its trim."""
        tube, trim, _ = self.born_straight("Auto")
        trim.addProperty("App::PropertyFloatList", "BentMiters", "TrimmedProfile", "", 0, True, True)
        trim.BentMiters = [0.0, 0.0, 0.0, 0.0, -30.0]
        self.doc.recompute()
        trim, wall = self.reopened(trim, trim.TrimmingBoundary[0][0])
        self.assert_length(trim, 170)
        wall.Placement.Base.x += 5
        self.doc.recompute()
        self.assert_length(trim, 165)
        self.assertEqual(trim.KeepEnd, "Auto")

    def test_opening_one_that_asks_leaves_its_keep_end(self):
        """It took the end of its last bent cut, and 30 mm were left of 170 once its path was back."""
        tube, trim, bent = self.born_straight("Auto")
        straight = tube.Target[1], tube.MapReversed, tube.MapPathParameter
        self.bend(tube, bent)
        self.assertTrue(self.panel(trim).accept())
        self.bend(tube, straight)
        trim.KeepEnd = "Auto"
        self.doc.recompute()
        self.assert_length(trim, 170)
        self.bend(tube, bent)
        self.assert_asks(trim, ("Auto", trim.Length.Value))
        tube, trim = self.reopened(tube, trim)
        self.assertEqual(trim.KeepEnd, "Auto")
        self.bend(tube, straight)
        self.assert_length(trim, 170)

    def test_ok_on_the_upper_of_two_trims_does_not_answer_for_what_is_not_seen(self):
        """While the lower one asks, the upper one is not cut again: it asks on its own once the lower one is right."""
        tube, lower, bent = self.born_straight("Auto")
        upper = make_extend_cut_profile(lower, (self.wall(App.Vector(60, 0, 0), App.Vector(1, 0, 0)), ("Face1",)))
        self.doc.recompute()
        self.assert_length(upper, 140)
        self.bend(tube, bent)
        self.assertFalse(lower.isValid())
        self.panel(upper).accept()
        self.assertFalse(lower.isValid())
        self.assertAlmostEqual(
            upper.Length.Value, 140, places=4
        )  # Not cut again: FreeCAD skips what hangs from an error.
        self.assertTrue(self.panel(lower).accept())
        self.assertEqual((lower.getStatusString(), upper.isValid()), ("Valid", False))
        self.assertEqual(upper.getStatusString(), ASKS.format(tube.Label))

    def test_one_made_by_an_earlier_version_on_a_bent_piece(self):
        """It lacks the record, and is right: no error, opened and recomputed."""
        for ways in WAYS:
            with self.subTest(ways=ways):
                _, trim, _ = self.trimmed(ways, App.Vector(), -30)
                whole, keep, name = trim.Shape.copy(), trim.KeepEnd, trim.Name
                trim.removeProperty("CutPath")
                folder = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, folder, True)
                self.doc.saveCopy(os.path.join(folder, "main.FCStd"))
                opened = App.openDocument(os.path.join(folder, "main.FCStd"))
                self.addCleanup(App.closeDocument, opened.Name)
                for obj in opened.Objects:
                    obj.touch()
                opened.recompute()
                trim = opened.getObject(name)
                self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", keep))
                self.same(trim.Shape, whole)

    def test_nothing_on_a_piece_always_straight(self):
        sketch = self.sketch([line(0, 0, 400, 0)])
        tube = self.make(sketch, SHARP)
        wall = self.wall(App.Vector(300, 0, 0), App.Vector(1, 0, 0))
        post = self.bar(App.Vector(300, -200, 0), App.Vector(300, 200, 0), SHARP)
        for trim in (make_extend_cut_profile(tube, (wall, ("Face1",))), make_notch_profile(tube, post)):
            trim.KeepEnd = "End"
            self.doc.recompute()
            self.assertEqual((trim.getStatusString(), hasattr(trim, "CutPath")), ("Valid", False))


if __name__ == "__main__":
    unittest.main()
