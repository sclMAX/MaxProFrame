"""The observer of the Profile Patterns (odd/tasks/addons-220-review.md, S2; FreeCAD/Addons#220, M2).

A pattern installs it on first use, once. A piece made from the piece of a pattern relinks the copies at the recompute
the command making it runs in its own Undo step: one Undo takes back both. A recompute with nothing new on the pieces
leaves the patterns alone.
"""

import os
import shutil
import tempfile
import unittest
from unittest.mock import call, patch

import FreeCAD as App
from test_end_miter_geometry import CENTER
from test_folded_bar_tools import remove_observers
from test_profile_pattern import PatternFixture, face_named

from freecad.maxproframe import profile_pattern
from freecad.maxproframe.drill_hole import make_drill_hole

Z = App.Vector(0, 0, 1)


def observers():
    """The observer registry (imported when used)."""
    from freecad.maxproframe import observers as module

    return module


def added(spy, kind):
    return [call.args[0] for call in spy.call_args_list if isinstance(call.args[0], kind)]


class PatternObserverTest(PatternFixture):
    def setUp(self):
        super().setUp()
        remove_observers(self)

    def test_a_pattern_installs_one_newest_piece_observer_also_when_reopened(self):
        with patch.object(App, "addDocumentObserver", wraps=App.addDocumentObserver) as spy:
            self.pattern(count=2, pitch=100.0)
            self.pattern(count=1, pitch=200.0)

        (installed,) = added(spy, profile_pattern.NewestPieceObserver)
        self.assertIs(installed, observers().installed()[profile_pattern.NEWEST_PIECE_OBSERVER_KEY])

        folder = tempfile.mkdtemp(prefix="mpf_pattern_observer_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, f"{self.doc.Name}.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        observers().remove_all()  # the cleanup of setUp installs them again
        with patch.object(App, "addDocumentObserver", wraps=App.addDocumentObserver) as spy:
            # The cleanup of the fixture closes the document by this same name.
            self.doc = App.openDocument(path)

        (installed,) = added(spy, profile_pattern.NewestPieceObserver)
        self.assertIs(installed, observers().installed()[profile_pattern.NEWEST_PIECE_OBSERVER_KEY])

    def test_a_pattern_of_a_piece_with_a_newer_one_follows_it_at_its_first_recompute(self):
        # Made while no pattern exists: nothing follows the pieces yet.
        hole = self.drill(self.slat)
        observers().remove_all()  # the cleanup of setUp installs them again

        with patch.object(profile_pattern, "follow_newest_pieces", wraps=profile_pattern.follow_newest_pieces) as spy:
            obj = self.pattern(count=2, pitch=100.0)

        self.assertEqual([call(self.doc)], spy.call_args_list)
        self.assert_copies_are(obj, hole)

    def test_a_hole_made_on_the_piece_relinks_the_copies_in_its_undo_step(self):
        obj = self.pattern(count=2, pitch=100.0)
        self.doc.UndoMode = 1
        steps = self.doc.UndoCount
        top = face_named(self.slat, Z, 25)
        point = self.slat.Shape.getElement(top).Vertexes[0].Point
        vertex = next(f"Vertex{i}" for i, v in enumerate(self.slat.Shape.Vertexes, 1) if v.Point.isEqual(point, 1e-6))

        self.doc.openTransaction("Drill Hole")
        hole = make_drill_hole((self.slat, (top,)), vertex)
        hole.OffsetAlong, hole.OffsetAcross = 100.0, 25.0
        self.doc.recompute()
        self.doc.commitTransaction()

        self.assertEqual(steps + 1, self.doc.UndoCount)
        self.assert_copies_are(obj, hole)
        name = hole.Name

        self.doc.undo()

        # Before any recompute: the relink was in the step.
        self.assertIsNone(self.doc.getObject(name))
        self.assertEqual([self.slat, self.slat], [link.LinkedObject for link in obj.Copies])
        self.doc.recompute()
        self.assert_copies_are(obj, self.slat)
        self.assertEqual([200.0, 300.0], self.copy_centers(obj))

    def test_a_recompute_with_nothing_new_on_the_pieces_does_not_follow_them(self):
        obj = self.pattern(count=2, pitch=100.0)
        follow = profile_pattern.follow_newest_pieces

        with patch.object(profile_pattern, "follow_newest_pieces", wraps=follow) as spy:
            obj.Pitch = 150.0
            self.doc.recompute()

        spy.assert_not_called()
        self.assertEqual([250.0, 400.0], self.copy_centers(obj))


class PatternArmingTest(PatternFixture):
    """What marks a document for the pattern's follow (``observers.PieceFollower``): each case leaves the copies on
    the newest piece of their chain after the next recompute."""

    def follower(self):
        return observers().installed()[profile_pattern.NEWEST_PIECE_OBSERVER_KEY]

    def assertFollowedAtTheNextRecompute(self, obj, piece):
        self.assertTrue(self.follower().is_waiting(self.doc))
        self.doc.recompute()
        self.assert_copies_are(obj, piece)
        self.assertFalse(self.follower().is_waiting(self.doc))

    def hole_then_recompute(self):
        """A drill hole on the slat made in an Undo step of its own, followed by a recompute after that step."""
        self.doc.UndoMode = 1
        top = face_named(self.slat, Z, 25)
        point = self.slat.Shape.getElement(top).Vertexes[0].Point
        vertex = next(f"Vertex{i}" for i, v in enumerate(self.slat.Shape.Vertexes, 1) if v.Point.isEqual(point, 1e-6))
        self.doc.openTransaction("Drill Hole")
        hole = make_drill_hole((self.slat, (top,)), vertex)
        hole.OffsetAlong, hole.OffsetAcross = 100.0, 25.0
        self.doc.commitTransaction()
        self.doc.recompute()
        return hole

    def test_the_piece_set_to_one_with_a_newer_piece_has_the_copies_follow_it(self):
        other = self.make_profile(self.make_sketch(((400, 0, 0), (400, 600, 0))), "Edge1", **CENTER)
        self.doc.recompute()
        obj = self.pattern(count=2, pitch=100.0)
        hole = self.drill(other)
        self.assert_copies_are(obj, self.slat)
        self.assertFalse(self.follower().is_waiting(self.doc))

        # In the property editor: the pattern's own link names the piece, not its newest one.
        obj.Piece = other

        self.assertFollowedAtTheNextRecompute(obj, hole)

    def test_a_piece_hidden_outside_a_recompute_has_the_copies_follow_the_one_shown(self):
        obj = self.pattern(count=2, pitch=100.0)
        first = self.drill(self.slat)
        second = self.drill(self.slat, along=300.0)
        # Two pieces shown on the slat: none is the newest.
        self.assertEqual([self.slat, self.slat], [link.LinkedObject for link in obj.Copies])
        self.assertFalse(self.follower().is_waiting(self.doc))

        first.Visibility = False

        self.assertFollowedAtTheNextRecompute(obj, second)

    def test_a_piece_deleted_has_the_copies_follow_the_one_under_it(self):
        obj = self.pattern(count=2, pitch=100.0)
        hole = self.drill(self.slat)
        self.assert_copies_are(obj, hole)
        self.assertFalse(self.follower().is_waiting(self.doc))

        self.doc.removeObject(hole.Name)

        self.assertFollowedAtTheNextRecompute(obj, self.slat)

    def test_an_undo_bringing_a_piece_back_has_the_copies_follow_it(self):
        obj = self.pattern(count=2, pitch=100.0)
        hole = self.hole_then_recompute()
        name = hole.Name
        self.doc.openTransaction("Delete")
        self.doc.removeObject(name)
        self.doc.commitTransaction()
        self.doc.recompute()
        self.assert_copies_are(obj, self.slat)

        self.doc.undo()

        self.assertIsNotNone(self.doc.getObject(name))
        self.assertFollowedAtTheNextRecompute(obj, self.doc.getObject(name))

    def test_a_redo_bringing_a_piece_back_has_the_copies_follow_it(self):
        obj = self.pattern(count=2, pitch=100.0)
        hole = self.hole_then_recompute()
        name = hole.Name
        self.assert_copies_are(obj, hole)
        self.doc.undo()
        self.doc.recompute()
        self.assert_copies_are(obj, self.slat)

        self.doc.redo()

        self.assertIsNotNone(self.doc.getObject(name))
        self.assertFollowedAtTheNextRecompute(obj, self.doc.getObject(name))


if __name__ == "__main__":
    unittest.main()
