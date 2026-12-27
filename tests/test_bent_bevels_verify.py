"""Verifier's regression tests of the bevels of bent pieces (curved profiles T5a)."""

import unittest

from test_bent_bevels import FLAT, SHARP, BevelCase
from test_bent_cut_list import PIPE

from freecad.maxproframe.cut_ends import cut_ends


class TestABevelPastItsLimitByExpression(BevelCase):
    """An expression keeps driving its property past the 60 degrees the bar is cut at: the lists show the bar."""

    def test_the_lists_show_the_angle_that_is_cut(self):
        for prop, combined in (("BevelACutY", False), ("BevelBCutX", False), ("BevelStartCut", True)):
            with self.subTest(prop):
                driven, typed = (self.pieces(self.route(FLAT), True, SHARP, combined)[0] for _ in range(2))
                driven.setExpression(prop, "75")
                setattr(typed, prop, 60.0)
                self.doc.recompute()
                self.assertEqual({piece.getStatusString() for piece in (driven, typed)}, {"Valid"})
                self.assertAlmostEqual(driven.Shape.Volume, typed.Shape.Volume, places=3)
                self.assertAlmostEqual(driven.Length.Value, typed.Length.Value, places=5)
                self.assertEqual(cut_ends(driven), cut_ends(typed))
                self.assertEqual(self.number(driven, typed), ["1", "1"])


class TestABevelThatTakesAllOfTheStraight(BevelCase):
    """F1: the cut of a round section has one vertex, which may be where the bend starts."""

    def test_round_sections_fit_exactly(self):
        for family in ("Pipe", "Round Bar"):
            for prop in ("BevelACutY", "BevelBCutY"):
                for angle in (45.0, -45.0):
                    with self.subTest(family, prop=prop, angle=angle):
                        section = PIPE if family == "Pipe" else {"family": family, "dims": {"height": 40.0}}
                        piece = self.beveled([20, (100, 90, 0), 20], section, **{prop: angle})
                        self.assertTrue(piece.Shape.isValid())
                        self.assertEqual(len(piece.Shape.Solids), 1)


if __name__ == "__main__":
    unittest.main()
