"""Findings of the verification of T6a on trims of bent pieces (S8)."""

import unittest

import FreeCAD as App
from miter_helpers import keep_auto_preview
from test_bent_bevels import FLAT
from test_bent_trims import TrimCase

from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile


class TestTrimsVerified(TrimCase):
    def test_an_extension_over_an_oblique_cut_reaches_its_target(self):
        """As the straight piece, one solid that ends on the wall; or an error, never Valid and short of it."""
        bent, welded = self.modes(self.route(FLAT))
        end, _ = self.tips(bent)[0]
        post, wall = self.bar(end, end + App.Vector(0, 0, 300)), self.wall_at(bent, 0, 80)
        for cut in (
            lambda piece: self.miter(piece, post),
            lambda piece: self.trim(piece, self.wall_at(bent, 0, -5, 30)),
        ):
            whole, end_piece = (make_extend_cut_profile(cut(piece), (wall, "Face1")) for piece in (bent, welded[0]))
            self.doc.recompute()
            self.assertEqual(len(end_piece.Shape.Solids), 1)
            self.assertAlmostEqual(end_piece.Shape.distToShape(wall.Shape)[0], 0, places=5)
            if whole.isValid():
                self.assertAlmostEqual(whole.Shape.distToShape(wall.Shape)[0], 0, places=5)
                self.assertAlmostEqual(whole.Length.Value, bent.Length.Value + 80, places=4)

    def test_two_cuts_over_an_extension(self):
        """The tip past the path is all gone at the first cut: the second one has nothing left to cut there."""
        bent = self.bent(FLAT)
        piece = bent
        for out in (40, -20, -40):
            piece = self.trim(piece, self.wall_at(bent, 0, out))
            self.assertAlmostEqual(piece.Length.Value, bent.Length.Value + out, places=4)

    def test_the_panel_flips_an_end_that_cannot_be_cut(self):
        """Auto takes the end in a bend, nearer along its own line: the panel can still choose the straight one."""
        keep_auto_preview(self, True)
        self.doc.UndoMode = 1
        bent = self.bent([(200, 20, 0), 300])
        at = 0 if bent.Target[1][0] == "Edge2" else 1
        end, ahead = self.tips(bent)[at]
        panel = ExtendCutTaskPanel([(self.wall(end - ahead * 200, ahead), ("Face1",)), (bent, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        self.assertIn("finishes in a bend", panel.form.message_label.text())
        panel._flip([bent])
        self.assertTrue(panel.accept(), panel._error)
        trim = next(obj for obj in self.doc.Objects if getattr(obj, "TrimmedBody", None) == bent)
        self.assertAlmostEqual(trim.Length.Value, bent.Length.Value - 200, places=4)


if __name__ == "__main__":
    unittest.main()
