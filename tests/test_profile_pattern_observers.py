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
        observers().remove_all()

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
        observers().remove_all()
        with patch.object(App, "addDocumentObserver", wraps=App.addDocumentObserver) as spy:
            # The cleanup of the fixture closes the document by this same name.
            self.doc = App.openDocument(path)

        (installed,) = added(spy, profile_pattern.NewestPieceObserver)
        self.assertIs(installed, observers().installed()[profile_pattern.NEWEST_PIECE_OBSERVER_KEY])

    def test_a_pattern_of_a_piece_with_a_newer_one_follows_it_at_its_first_recompute(self):
        # Made while no pattern exists: nothing follows the pieces yet.
        hole = self.drill(self.slat)
        observers().remove_all()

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


if __name__ == "__main__":
    unittest.main()
