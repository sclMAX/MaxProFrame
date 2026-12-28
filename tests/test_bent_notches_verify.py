"""Notch of a bent piece, from the verification of T6c (curved profiles, S8)."""

import unittest

import FreeCAD as App
from test_bent_bevels import FLAT, SHARP
from test_bent_notches import NotchCase
from test_bent_trims import U

from freecad.maxproframe.create_notch_tool import NotchTaskPanel, make_notch_profile

X, Z = App.Vector(1, 0, 0), App.Vector(0, 0, 1)


class TestNotchVerify(NotchCase):
    def test_a_bent_target_that_goes_on_along_the_piece(self):
        """B1: its next leg runs over the piece, past the straight run of the end."""
        bent, welded = self.modes(self.route(FLAT), SHARP)
        at = 0 if self.tips(bent)[0][0].Length < 1 else 1
        place = App.Placement(X * 20, App.Rotation(Z, 180)).multiply(App.Placement(Z * -75, App.Rotation(X, Z)))
        place = place.multiply(App.Placement(App.Vector(), App.Rotation(X, 90)))
        target = self.bent([200, (60, 90, 0), 200], SHARP, place)
        whole, part = (self.notched(piece, target) for piece in (bent, welded[-at]))
        self.assert_end_of_straight(whole, part, welded[:-1] if at else welded[1:])

    def test_an_extension_puts_nothing_back_in_the_notch(self):
        """B2: it leaves out the bevel; what that had taken where the notch is stays out, as on a straight piece."""
        bent, welded = self.modes(self.route([170, (100, 90, 0), 200]), SHARP)
        at = 0 if self.tips(bent)[0][0].Length < 1 else 1
        post = self.bar(App.Vector(30, -28, -100), App.Vector(30, -28, 100), SHARP)
        for piece in (welded[-at], bent):
            setattr(piece, f"Bevel{'AB'[at]}CutY", -30)
            self.doc.recompute()
            longer = self.trim(self.notched(piece, post, 1.0), self.wall(X * -60, X))
            self.assertAlmostEqual(longer.Shape.distToShape(post.Shape)[0], 1, places=3)

    def test_a_notched_straight_bar_that_becomes_bent_and_back(self):
        bent = self.bent(FLAT, SHARP)
        path, names = bent.Target[0], list(bent.Target[1])
        end, ahead = self.tips(bent)[0]
        post = self.bar(end - ahead * 30 - Z * 150, end - ahead * 30 + Z * 150, SHARP)
        fresh = self.notched(bent, post, 1.0)
        bent.Target = (path, names[:1])
        straight = self.notched(bent, post, 1.0)
        length = straight.Length.Value
        for edges in (names, names[:1], names):
            bent.Target = (path, edges)
            self.doc.recompute()
            for made in (fresh, straight):
                with self.subTest(edges=edges, made=made.Name):
                    self.assertEqual(made.getStatusString(), "Valid")
                    self.assertAlmostEqual(made.Shape.distToShape(post.Shape)[0], 1, places=3)
                    self.assertEqual(self.moved(made), ["A"])
            self.assertAlmostEqual(fresh.Shape.Volume, straight.Shape.Volume, places=3)
            self.assertAlmostEqual(fresh.Length.Value, straight.Length.Value, places=3)
            self.assertGreaterEqual(straight.Length.Value, length)

    def test_it_holds_its_end(self):
        """The target goes from one leg to the other one: an error, by script, copied and saved, until it is back."""
        u = self.bent(U, SHARP)
        (a, ahead), (b, _) = self.tips(u)
        post = self.bar(a - ahead * 30 - Z * 150, a - ahead * 30 + Z * 150, SHARP)
        notch, path = self.notched(u, post, 1.0), post.Target[0]
        self.assertEqual((notch.KeepEnd, self.moved(notch)), ("End", ["A"]))
        volume = notch.Shape.Volume
        path.Placement = App.Placement(b - a, App.Rotation())
        for made in (notch, self.doc.copyObject(notch)):
            made.touch()
            self.doc.recompute()
            self.assertFalse(made.isValid())
            self.assertAlmostEqual(made.Shape.Volume, volume, places=3)
        path.Placement = App.Placement()
        self.doc.recompute()
        self.assertEqual((notch.getStatusString(), self.moved(notch)), ("Valid", ["A"]))

    def test_a_script_notches_each_leg_once(self):
        """Into one beam, as Extend / Cut does; edited in the panel each one keeps its leg, and Flip side changes it."""
        u = self.bent(U, SHARP)
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        beam, farther = (self.bar(a - ahead * at - side * 90, b - ahead * at + side * 90, SHARP) for at in (30, 45))
        first = make_notch_profile(u, beam)
        self.doc.recompute()
        both = make_notch_profile(first, beam)
        self.doc.recompute()
        self.assertEqual(
            [(n.getStatusString(), self.moved(n)) for n in (first, both)], [("Valid", ["A"]), ("Valid", ["A", "B"])]
        )
        with self.assertRaisesRegex(ValueError, "is already cut against this target"):
            make_notch_profile(both, beam)
        for notch in (both, first):
            panel = NotchTaskPanel(edited=notch)
            self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
            panel.set_target(farther, ("",))
            self.assertTrue(panel.accept(), panel._error)
            self.assertEqual((both.getStatusString(), self.moved(both)), ("Valid", ["A", "B"]))
        alone = make_notch_profile(u, beam)
        self.doc.recompute()
        panel = NotchTaskPanel(edited=alone)
        self.addCleanup(lambda: panel._closed or panel.reject())
        panel._flip([u])
        self.assertTrue(panel.accept(), panel._error)
        self.assertEqual((alone.getStatusString(), self.moved(alone)), ("Valid", ["B"]))


if __name__ == "__main__":
    unittest.main()
