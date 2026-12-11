"""Shared ground of the click-to-add tools on a Folded Bar (odd/tasks/folded-bar-tools.md, T1: S4 S5).

The layout is the user's (L1): a Folded Bar of three tubes (right, top, left) with the bottom tube loose. A click on
the bar names the tube under the clicked point and that tube's own face (``folded_bar.segment_at``): the side walls
of the bar span several tubes, so the point picks the tube, not the face name. A point on a bend zone is on no single
straight tube face: the tools that need a face or a point refuse it with "Click a straight part of the folded bar.",
the whole-profile ones take the nearest tube. A piece made later on a tube of the bar is folded into it at the next
recompute of the document, without touching the bar, and the tube stays hidden (S4). A piece released from the bar
(``folded_bar.release_piece``) before it is removed leaves the bar folding the piece under it, as before.
"""

import math
import os
import shutil
import tempfile
import unittest
import unittest.mock

import FreeCAD as App
import Part
from test_folded_bar import FoldedBarFixture
from test_unfolded_geometry import PLAIN, STEEL, bend

from freecad.maxproframe import folded_bar, observers
from freecad.maxproframe._utils import piece_stack
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_extruded_cutout_tool import make_cutout_sketch, make_extruded_cutout
from freecad.maxproframe.drill_hole import _builds_on
from freecad.maxproframe.folded_chain import build_chain
from freecad.maxproframe.folded_geometry import fold
from freecad.maxproframe.profile_pattern import container_placement, placed

BEND_MESSAGE = "Click a straight part of the folded bar."
ON_FACE = 1e-6
PARALLEL = 1e-9


def global_shape(obj):
    return placed(obj.Shape, container_placement(obj))


def face_at(obj, point):
    """Name of the face of ``obj`` the global ``point`` lies on (the first one), or None."""
    vertex = Part.Vertex(point)
    for index, face in enumerate(global_shape(obj).Faces, 1):
        if face.distToShape(vertex)[0] <= ON_FACE:
            return f"Face{index}"
    return None


def normal_of(obj, sub):
    face = global_shape(obj).getElement(sub)
    return face.Surface.Axis


def remove_observers(test):
    """``observers.remove_all()`` for ``test``: its cleanup removes those the test installed and installs again those
    removed here (by their factory, as their object type does), so the session goes on with the observers it had."""
    # The registry's own entries: the factory and the selection flag are what installs each one again.
    removed = list(observers._INSTALLED.items())
    observers.remove_all()

    def reinstall():
        observers.remove_all()
        for name, entry in removed:
            observers.ensure(name, entry.factory, entry.selection)

    test.addCleanup(reinstall)


def close_documents(but=()):
    """Close every document but those named ``but``: an earlier test may have left one open, and some tests close the
    last open document."""
    for name in list(App.listDocuments()):
        if name not in but:
            App.closeDocument(name)
    if App.GuiUp:
        from PySide import QtWidgets

        QtWidgets.QApplication.processEvents()


class FoldedBarToolsFixture(FoldedBarFixture):
    def make_legs(self):
        """The user's layout: the right, top and left tubes folded into one bar, the bottom one loose."""
        bottom, right, top, left = self.frame()
        bar = folded_bar.make_folded_bar([right, top, left], bend(**PLAIN))
        self.assertOneSolid(bar)
        return (bottom, right, top, left), bar

    def bend_point(self, bar, degrees):
        """Point on the outer face of the bend of the corner between the right and top tubes, ``degrees`` from +X."""
        radius = STEEL.outer_radius
        center = App.Vector(325 - radius, 225 - radius, 0)
        point = center + App.Vector(math.cos(math.radians(degrees)), math.sin(math.radians(degrees)), 0) * radius
        self.assertIsNotNone(face_at(bar, point), "the point is not on the bar")
        return point

    def pick(self, bar, point, nearest=False):
        sub = face_at(bar, point)
        self.assertIsNotNone(sub, f"{point} is not on the bar")
        return folded_bar.segment_at(bar, sub, point, nearest=nearest)

    def assertPicked(self, tube, normal, pick, point):
        self.assertIsNone(pick.reason)
        self.assertEqual(tube, pick.tip)
        self.assertIsNotNone(pick.face)
        face = global_shape(tube).getElement(pick.face)
        self.assertLessEqual(face.distToShape(Part.Vertex(point))[0], ON_FACE)
        self.assertLess(face.Surface.Axis.cross(App.Vector(*normal)).Length, PARALLEL)
        self.assertLess((pick.point - point).Length, ON_FACE)


class SegmentAtTest(FoldedBarToolsFixture):
    def test_a_point_on_a_side_wall_spanning_the_tubes_picks_the_tube_under_it_and_its_face(self):
        (_, right, top, left), bar = self.make_legs()
        points = {right: App.Vector(300, 100, 25), top: App.Vector(150, 200, 25), left: App.Vector(0, 100, 25)}

        # One face of the bar is the top wall of the three tubes.
        self.assertEqual(1, len({face_at(bar, point) for point in points.values()}))
        for tube, point in points.items():
            with self.subTest(tube=tube.Label):
                self.assertPicked(tube, (0, 0, 1), self.pick(bar, point), point)

    def test_a_point_on_an_outer_wall_picks_the_tube_under_it_and_its_face(self):
        (_, right, top, left), bar = self.make_legs()

        for tube, point, normal in (
            (right, App.Vector(325, 100, 0), (1, 0, 0)),
            (top, App.Vector(150, 225, 0), (0, 1, 0)),
            (left, App.Vector(-25, 100, 0), (1, 0, 0)),
        ):
            with self.subTest(tube=tube.Label):
                self.assertPicked(tube, normal, self.pick(bar, point), point)

    def test_a_point_on_a_bend_zone_is_refused_with_the_message(self):
        _, bar = self.make_legs()

        # The round outer wall of the bend, and the side wall where the two tubes meet at the corner.
        for point in (self.bend_point(bar, 45.0), App.Vector(285, 195, 25)):
            with self.subTest(point=point):
                pick = self.pick(bar, point)
                self.assertEqual(BEND_MESSAGE, pick.reason)
                self.assertIsNone(pick.tip)
                self.assertIsNone(pick.face)

    def test_nearest_mode_takes_the_nearest_tube_on_a_bend_and_the_face_on_a_straight_part(self):
        (_, right, top, _), bar = self.make_legs()

        for degrees, tube in ((20.0, right), (70.0, top)):
            with self.subTest(degrees=degrees):
                pick = self.pick(bar, self.bend_point(bar, degrees), nearest=True)
                self.assertIsNone(pick.reason)
                self.assertEqual(tube, pick.tip)
                self.assertIsNone(pick.face)
        point = App.Vector(150, 200, 25)
        self.assertPicked(top, (0, 0, 1), self.pick(bar, point, nearest=True), point)

    def test_without_a_point_the_center_of_the_clicked_face_picks(self):
        (_, right, _, _), bar = self.make_legs()
        point = App.Vector(325, 100, 0)

        pick = folded_bar.segment_at(bar, face_at(bar, point), None)

        self.assertIsNone(pick.reason)
        self.assertEqual(right, pick.tip)
        self.assertIsNotNone(pick.face)


class BarFollowsTest(FoldedBarToolsFixture):
    def miter_right(self, bottom, right):
        """An End Miter of the right tube against the loose bottom one: the free end of the bar."""
        return make_end_miter_profile(right, [bottom])

    def test_a_piece_made_on_a_tube_is_folded_in_at_the_next_recompute_and_stays_hidden(self):
        (bottom, right, top, left), bar = self.make_legs()
        self.assertAlmostEqual(0.0, bar.Shape.BoundBox.YMin, delta=ON_FACE)

        miter = self.miter_right(bottom, right)
        self.doc.recompute()

        self.assertEqual("Valid", miter.getStatusString())
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertOneSolid(bar)
        self.assertNotIn("Touched", bar.State)
        self.assertFalse(miter.Visibility)
        self.assertFalse(right.Visibility)
        expected = fold(build_chain([miter, top, left]), bend(**PLAIN))
        self.assertSameVolume(expected, bar.Shape)
        # The miter reaches the outside of the bottom tube.
        self.assertAlmostEqual(-25.0, bar.Shape.BoundBox.YMin, delta=ON_FACE)

    def test_a_released_piece_removed_leaves_the_bar_as_before(self):
        (bottom, right, top, left), bar = self.make_legs()
        volume = bar.Shape.Volume
        miter = self.miter_right(bottom, right)
        self.doc.recompute()
        self.assertEqual([miter, top, left], list(bar.Segments))

        folded_bar.release_piece(miter)
        self.assertEqual([right, top, left], list(bar.Segments))
        if getattr(miter, "ViewObject", None) is not None:
            # As a delete in the tree would: the trimmed tube shows again.
            miter.ViewObject.Proxy.onDelete(miter.ViewObject, [])
        self.doc.removeObject(miter.Name)
        self.doc.recompute()

        self.assertEqual([right, top, left], list(bar.Segments))
        self.assertOneSolid(bar)
        self.assertAlmostEqual(volume, bar.Shape.Volume, delta=1e-3)
        # Without the miter: the bar ends at the path again.
        self.assertAlmostEqual(0.0, bar.Shape.BoundBox.YMin, delta=ON_FACE)
        self.assertFalse(right.Visibility)

    def test_a_segment_piece_removed_without_release_gives_the_bar_its_tube_back(self):
        (bottom, right, top, left), bar = self.make_legs()
        volume = bar.Shape.Volume
        miter = self.miter_right(bottom, right)
        self.doc.recompute()

        # Removed without release (no tool, no tree delete): the bar keeps its base tubes (pending-followups S4c), so
        # the follow before the recompute gives the segment its tube back.
        self.doc.removeObject(miter.Name)
        self.doc.recompute()

        self.assertEqual("Valid", right.getStatusString())
        self.assertEqual([right, top, left], list(bar.Segments))
        self.assertOneSolid(bar)
        self.assertAlmostEqual(volume, bar.Shape.Volume, delta=1e-3)
        self.assertFalse(right.Visibility)

    def test_a_base_tube_removed_drops_out_of_the_bar_and_the_others_still_recompute(self):
        (_, right, top, left), bar = self.make_legs()

        # The tube itself removed: nothing is left to fall back to, the bar folds the tubes left.
        self.doc.removeObject(right.Name)
        self.doc.recompute()

        self.assertEqual([top, left], list(bar.Segments))
        self.assertEqual([top, left], list(bar.BaseTubes))
        self.assertOneSolid(bar)


class DeleteFromTreeTest(FoldedBarToolsFixture):
    """T8: a miter or cutout deleted from the tree gives its tube back to the bar, which keeps it hidden."""

    def delete_from_tree(self, piece):
        """Delete ``piece`` as the tree does: its ViewProvider ``onDelete``, the removal, then a recompute."""
        view = getattr(piece, "ViewObject", None)
        self.assertIsNotNone(view, "the tree delete needs the GUI")
        self.assertTrue(view.Proxy.onDelete(view, []))
        self.doc.removeObject(piece.Name)
        self.doc.recompute()

    def assertBarFoldsItsTubes(self, bar, tubes, volume):
        self.assertEqual(tubes, list(bar.Segments))
        self.assertOneSolid(bar)
        self.assertNotIn("Touched", bar.State)
        self.assertAlmostEqual(volume, bar.Shape.Volume, delta=1e-3)
        for tube in tubes:
            self.assertFalse(tube.Visibility, tube.Label)

    def test_a_miter_on_a_tube_of_the_bar_deleted_from_the_tree_gives_the_bar_its_tube_back_hidden(self):
        (bottom, right, top, left), bar = self.make_legs()
        volume = bar.Shape.Volume
        miter = make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        self.assertEqual([miter, top, left], list(bar.Segments))

        self.delete_from_tree(miter)

        self.assertBarFoldsItsTubes(bar, [right, top, left], volume)
        self.assertAlmostEqual(0.0, bar.Shape.BoundBox.YMin, delta=ON_FACE)

    def test_a_cutout_on_a_tube_of_the_bar_deleted_from_the_tree_gives_the_bar_its_tube_back_hidden(self):
        (_, right, top, left), bar = self.make_legs()
        volume = bar.Shape.Volume
        point = App.Vector(325, 100, 0)
        face = face_at(right, point)
        sketch = make_cutout_sketch(right, face)
        local = sketch.Placement.inverse().multVec(point)
        sketch.addGeometry(Part.Circle(App.Vector(local.x, local.y, 0), App.Vector(0, 0, 1), 5.0))
        cutout = make_extruded_cutout(sketch, (right, [face]))
        self.doc.recompute()
        self.assertEqual("Valid", cutout.getStatusString())
        self.assertEqual([cutout, top, left], list(bar.Segments))
        self.assertLess(bar.Shape.Volume, volume - 1.0)

        self.delete_from_tree(cutout)

        self.assertBarFoldsItsTubes(bar, [right, top, left], volume)
        # The sketch shows again, as for a cutout of a loose profile.
        self.assertTrue(sketch.Visibility)

    def test_a_miter_on_a_loose_profile_deleted_from_the_tree_shows_the_profile_again(self):
        (bottom, right, top, left), bar = self.make_legs()
        volume = bar.Shape.Volume
        miter = make_end_miter_profile(bottom, [right])
        self.doc.recompute()
        bottom.ViewObject.Visibility = False

        self.delete_from_tree(miter)

        self.assertTrue(bottom.Visibility)
        self.assertBarFoldsItsTubes(bar, [right, top, left], volume)


class BarReopenTest(FoldedBarToolsFixture):
    """The verifier's regressions (L12): a saved bar reopens untouched; releasing a piece no bar folds is a no-op."""

    def test_a_saved_bar_with_a_miter_on_a_leg_reopens_untouched_and_recomputes_the_same(self):
        (bottom, right, top, left), bar = self.make_legs()
        miter = make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        self.assertEqual([miter, top, left], list(bar.Segments))
        names = [segment.Name for segment in bar.Segments]
        volume = bar.Shape.Volume
        bar_name = bar.Name
        folder = tempfile.mkdtemp(prefix="mpf_folded_bar_tools_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, f"{self.doc.Name}.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)

        # The cleanup of the fixture closes the document by this same name.
        self.doc = App.openDocument(path)

        bar = self.doc.getObject(bar_name)
        self.assertEqual([], [obj.Name for obj in self.doc.Objects if "Touched" in obj.State])
        folded_bar.follow_new_pieces(self.doc)
        self.assertEqual([], [obj.Name for obj in self.doc.Objects if "Touched" in obj.State])
        self.assertEqual(names, [segment.Name for segment in bar.Segments])
        self.doc.recompute()
        self.assertEqual(names, [segment.Name for segment in bar.Segments])
        self.assertOneSolid(bar)
        self.assertAlmostEqual(volume, bar.Shape.Volume, delta=1e-3)

    def test_release_of_a_piece_no_bar_folds_changes_nothing(self):
        (bottom, right, top, left), bar = self.make_legs()
        self.doc.recompute()
        self.assertNotIn("Touched", bar.State)

        for piece in (right, bottom, None):
            with self.subTest(piece=getattr(piece, "Label", piece)):
                folded_bar.release_piece(piece)

                self.assertEqual([right, top, left], list(bar.Segments))
                self.assertNotIn("Touched", bar.State)


class BarFollowsInTransactionTest(FoldedBarToolsFixture):
    """Addons#220 M2 (odd/tasks/addons-220-review.md, S2): a piece made on a tube is folded into the bar by the
    recompute the command making it runs in its own Undo step, so one Undo takes back both; a recompute of a document
    with nothing new on its pieces, or of another document, leaves the bars alone."""

    def make_in_step(self, make):
        """``make()`` and a recompute in an Undo step of their own, as a command does; returns what it made."""
        self.doc.UndoMode = 1
        steps = self.doc.UndoCount
        self.doc.openTransaction("Piece")
        made = make()
        self.doc.recompute()
        self.doc.commitTransaction()
        self.assertEqual(steps + 1, self.doc.UndoCount)
        return made

    def assertOneUndoTakesBoth(self, piece, bar, tubes, volume):
        name = piece.Name

        self.doc.undo()

        # Before any recompute: the relink was in the step.
        self.assertIsNone(self.doc.getObject(name))
        self.assertEqual(tubes, list(bar.Segments))
        self.doc.recompute()
        self.assertEqual(tubes, list(bar.Segments))
        self.assertOneSolid(bar)
        self.assertAlmostEqual(volume, bar.Shape.Volume, delta=1e-3)

    def test_a_miter_made_on_a_tube_is_folded_in_by_its_own_undo_step(self):
        (bottom, right, top, left), bar = self.make_legs()
        volume = bar.Shape.Volume

        miter = self.make_in_step(lambda: make_end_miter_profile(right, [bottom]))

        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertOneSolid(bar)
        self.assertAlmostEqual(-25.0, bar.Shape.BoundBox.YMin, delta=ON_FACE)
        self.assertOneUndoTakesBoth(miter, bar, [right, top, left], volume)
        self.assertAlmostEqual(0.0, bar.Shape.BoundBox.YMin, delta=ON_FACE)

    def test_a_cutout_made_on_a_tube_is_folded_in_by_its_own_undo_step(self):
        (_, right, top, left), bar = self.make_legs()
        volume = bar.Shape.Volume
        point = App.Vector(325, 100, 0)
        face = face_at(right, point)

        def cut():
            sketch = make_cutout_sketch(right, face)
            local = sketch.Placement.inverse().multVec(point)
            sketch.addGeometry(Part.Circle(App.Vector(local.x, local.y, 0), App.Vector(0, 0, 1), 5.0))
            return make_extruded_cutout(sketch, (right, [face]))

        cutout = self.make_in_step(cut)

        self.assertEqual([cutout, top, left], list(bar.Segments))
        self.assertOneSolid(bar)
        self.assertLess(bar.Shape.Volume, volume - 1.0)
        self.assertOneUndoTakesBoth(cutout, bar, [right, top, left], volume)

    def other_document(self):
        other = App.newDocument("FoldedBarOther")
        self.addCleanup(App.closeDocument, other.Name)
        other.addObject("Part::Box", "Box")
        return other

    def test_a_recompute_with_nothing_new_on_the_pieces_does_not_follow_them(self):
        (bottom, _, _, _), bar = self.make_legs()
        other = self.other_document()

        with unittest.mock.patch.object(folded_bar, "follow_new_pieces", wraps=folded_bar.follow_new_pieces) as follow:
            other.recompute()
            bottom.touch()
            self.doc.recompute()

        follow.assert_not_called()
        self.assertOneSolid(bar)

    def test_a_piece_made_is_followed_once_by_the_next_recompute_of_its_own_document(self):
        (bottom, right, top, left), bar = self.make_legs()
        other = self.other_document()

        with unittest.mock.patch.object(folded_bar, "follow_new_pieces", wraps=folded_bar.follow_new_pieces) as follow:
            miter = make_end_miter_profile(right, [bottom])
            other.recompute()
            self.assertEqual([], follow.call_args_list)
            self.doc.recompute()
            self.doc.recompute()

        self.assertEqual([unittest.mock.call(self.doc)], follow.call_args_list)
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertOneSolid(bar)

    def spy_follow(self, **options):
        return unittest.mock.patch.object(
            folded_bar, "follow_new_pieces", wraps=folded_bar.follow_new_pieces, **options
        )

    def follower(self):
        return observers.installed()[folded_bar.NEW_PIECE_OBSERVER_KEY]

    def two_miters(self):
        """(bottom, right, top, left, bar, first, second): two End Miters made in turn on the right tube."""
        (bottom, right, top, left), bar = self.make_legs()
        first = make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        second = make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        return bottom, right, top, left, bar, first, second

    def test_a_bar_made_on_a_tube_with_a_newer_piece_follows_it_at_its_first_recompute(self):
        bottom, right, top, left = self.frame()
        # Made while no bar exists: nothing follows the pieces yet.
        miter = make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        remove_observers(self)

        with self.spy_follow() as follow:
            bar = folded_bar.make_folded_bar([right, top, left], bend(**PLAIN))

        self.assertEqual([unittest.mock.call(self.doc)], follow.call_args_list)
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertOneSolid(bar)

    def test_an_undo_bringing_a_piece_back_has_the_bar_follow_it_again(self):
        (bottom, right, top, left), bar = self.make_legs()
        miter = self.make_in_step(lambda: make_end_miter_profile(right, [bottom]))
        name = miter.Name
        self.doc.openTransaction("Delete")
        self.doc.removeObject(name)
        self.doc.commitTransaction()
        self.doc.recompute()
        self.assertEqual([right, top, left], list(bar.Segments))

        with self.spy_follow() as follow:
            self.doc.undo()
            self.doc.recompute()

        miter = self.doc.getObject(name)
        self.assertIsNotNone(miter)
        self.assertEqual([unittest.mock.call(self.doc)], follow.call_args_list)
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertOneSolid(bar)

    def test_a_bar_given_a_tube_with_a_newer_piece_folds_it_at_the_next_recompute(self):
        (bottom, right, top, left), bar = self.make_legs()
        miter = make_end_miter_profile(right, [bottom])
        self.doc.recompute()

        # By hand or by a panel: the bar's own links name the tube, not its newest piece.
        for prop in ("Segments", "BaseTubes"):
            with self.subTest(prop=prop):
                # The right tube taken out of the bar; its corner object stays.
                folded_bar.set_segments(bar, [top, left])
                self.doc.recompute()
                self.assertEqual([top, left], list(bar.Segments))
                self.assertOneSolid(bar)
                self.assertFalse(self.follower().is_waiting(self.doc))

                setattr(bar, prop, [right, top, left])

                self.assertTrue(self.follower().is_waiting(self.doc))
                with self.spy_follow() as follow:
                    self.doc.recompute()
                self.assertEqual([unittest.mock.call(self.doc)], follow.call_args_list)
                self.assertEqual([miter, top, left], list(bar.Segments))
                self.assertOneSolid(bar)
                # What the follow and the recompute write on the bar marks nothing.
                self.assertFalse(self.follower().is_waiting(self.doc))

    def test_a_piece_copied_into_the_document_has_the_next_recompute_follow(self):
        (bottom, right, top, left), bar = self.make_legs()
        miter = make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertFalse(self.follower().is_waiting(self.doc))

        # As Paste and Duplicate selection make it: restored into the document.
        copy = self.doc.copyObject(miter, False)

        self.assertTrue(self.follower().is_waiting(self.doc))
        tips = folded_bar.bar_tips(bar)
        self.assertNotEqual(tips, list(bar.Segments))
        with self.spy_follow() as follow:
            self.doc.recompute()
        self.assertEqual([unittest.mock.call(self.doc)], follow.call_args_list)
        self.assertEqual(tips, list(bar.Segments))
        self.assertIsNotNone(self.doc.getObject(copy.Name))
        self.assertOneSolid(bar)

    def miter_then_recompute(self, tube, other):
        """An End Miter made on ``tube`` in an Undo step of its own, folded by a recompute after that step."""
        self.doc.UndoMode = 1
        self.doc.openTransaction("Miter")
        miter = make_end_miter_profile(tube, [other])
        self.doc.commitTransaction()
        self.doc.recompute()
        return miter

    def test_a_redo_bringing_a_piece_back_has_the_bar_follow_it_again(self):
        (bottom, right, top, left), bar = self.make_legs()
        miter = self.miter_then_recompute(right, bottom)
        name = miter.Name
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual([right, top, left], list(bar.Segments))

        self.doc.redo()

        self.assertTrue(self.follower().is_waiting(self.doc))
        self.doc.recompute()
        miter = self.doc.getObject(name)
        self.assertIsNotNone(miter)
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertOneSolid(bar)

    def test_a_follow_that_fails_is_tried_again_at_the_next_recompute(self):
        (bottom, right, top, left), bar = self.make_legs()
        miter = make_end_miter_profile(right, [bottom])

        with self.spy_follow(side_effect=[RuntimeError("follow failed"), unittest.mock.DEFAULT]) as follow:
            self.doc.recompute()
            self.doc.recompute()

        self.assertEqual([unittest.mock.call(self.doc)] * 2, follow.call_args_list)
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertOneSolid(bar)

    def test_a_piece_shown_outside_a_recompute_is_folded(self):
        _, _, top, left, bar, first, second = self.two_miters()
        self.assertEqual([second, top, left], list(bar.Segments))
        # The recompute hid the piece the bar folds: that marks nothing.
        self.assertFalse(self.follower().is_waiting(self.doc))

        first.Visibility = True

        self.assertTrue(self.follower().is_waiting(self.doc))
        self.doc.recompute()
        self.assertEqual([first, top, left], list(bar.Segments))
        self.assertOneSolid(bar)

    def test_a_piece_removed_has_the_next_recompute_follow(self):
        (bottom, right, top, left), bar = self.make_legs()
        miter = make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        self.assertFalse(self.follower().is_waiting(self.doc))

        self.doc.removeObject(miter.Name)

        self.assertTrue(self.follower().is_waiting(self.doc))
        with self.spy_follow() as follow:
            self.doc.recompute()
        self.assertEqual([unittest.mock.call(self.doc)], follow.call_args_list)
        self.assertEqual([right, top, left], list(bar.Segments))
        self.assertOneSolid(bar)

    def test_closing_another_document_keeps_the_bar_following(self):
        (bottom, right, top, left), bar = self.make_legs()
        other = App.newDocument("FoldedBarOther")
        App.closeDocument(other.Name)
        if App.GuiUp:
            from PySide import QtWidgets

            QtWidgets.QApplication.processEvents()

        miter = make_end_miter_profile(right, [bottom])
        self.doc.recompute()

        self.assertIn(folded_bar.NEW_PIECE_OBSERVER_KEY, observers.installed())
        self.assertEqual([miter, top, left], list(bar.Segments))
        self.assertOneSolid(bar)

    def test_a_document_without_bars_is_not_followed(self):
        self.make_legs()
        other = self.other_document()
        # A piece made on the box: its link marks the document.
        piece = other.addObject("Part::FeaturePython", "Trim")
        piece.addProperty("App::PropertyLink", "TrimmedBody")
        piece.TrimmedBody = other.getObject("Box")

        with self.spy_follow() as follow, unittest.mock.patch.object(folded_bar, "set_segments") as written:
            other.recompute()

        follow.assert_not_called()
        written.assert_not_called()
        self.assertFalse(self.follower().is_waiting(other))

    def test_every_link_newest_piece_walks_marks_the_document(self):
        (bottom, right, _, _), _ = self.make_legs()
        miter = make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        point = App.Vector(325, 100, 0)
        face = face_at(miter, point)
        sketch = make_cutout_sketch(miter, face)
        local = sketch.Placement.inverse().multVec(point)
        sketch.addGeometry(Part.Circle(App.Vector(local.x, local.y, 0), App.Vector(0, 0, 1), 5.0))
        cutout = make_extruded_cutout(sketch, (miter, [face]))
        self.doc.recompute()

        for piece, base in ((miter, right), (cutout, miter)):
            with self.subTest(piece=piece.Label):
                seen = Reads(piece)
                self.assertTrue(_builds_on(seen, base))
                self.assertEqual([seen, base], list(piece_stack(seen))[:2])
                walked = {name for name in seen.names if name in piece.PropertiesList}
                self.assertTrue(walked)
                self.assertLessEqual(walked, set(observers.PIECE_LINKS))


class Reads:
    """``obj`` that records the attributes read on it (``names``)."""

    def __init__(self, obj):
        self.__dict__.update(obj=obj, names=[])

    def __getattr__(self, name):
        self.names.append(name)
        return getattr(self.obj, name)


if __name__ == "__main__":
    unittest.main()
