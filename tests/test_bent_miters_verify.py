"""Findings of the verifier of T5b (curved profiles, S7)."""

import unittest
from unittest import mock

import FreeCAD as App
from miter_helpers import keep_auto_preview
from test_bent_miters import MiterCase

from freecad.maxproframe.create_end_miter_tool import EndMiterTaskPanel, make_end_miter_profile
from freecad.maxproframe.profile import Profile

Z = App.Vector(0, 0, 1)


class TestBentMitersVerify(MiterCase):
    def test_a_short_post_at_one_end_leaves_the_other_end_alone(self):
        """Both ends of the U are near the free end of the post, which meets one of them only."""
        keep_auto_preview(self, False)
        for ahead, length in ((Z, 50), (App.Vector(-1, 1, 0), 90)):
            ahead = App.Vector(ahead).normalize()
            with self.subTest(ahead=tuple(ahead), length=length):
                u = self.bent([200, (45, 180, 0), 200])
                tips = sorted(self.tips(u), key=lambda tip: tip[0].Length)
                (end, _), (free, out) = tips
                post = self.bar(end, end + ahead * length)
                _, joints, _, _ = EndMiterTaskPanel([u, post]).analysis()
                self.assertEqual(len(joints), 1)
                cut, foot = self.miter(u, post), self.miter(post, u)
                square = [
                    face for face in cut.Shape.Faces
                    if abs((face.CenterOfMass - free).dot(out)) < 1e-4 and abs(face.normalAt(0, 0).dot(out)) > 1 - 1e-6
                ]  # fmt: skip
                self.assertTrue(square, "the free end of the U was cut")
                square = [
                    face for face in foot.Shape.Faces
                    if abs((face.CenterOfMass - end).dot(ahead) - length) < 1e-4
                    and abs(face.normalAt(0, 0).dot(ahead)) > 1 - 1e-6
                ]  # fmt: skip
                self.assertTrue(square, "the free end of the post was cut")

    def test_the_work_grows_with_the_pieces(self):
        """Corners mitered one by one along a path, each against the pieces shown then, as the panel makes them."""
        read = Profile.bent_parts

        def calls(count):
            place, bars = App.Placement(), []
            for index in range(count):
                way = 1 if index % 2 else -1
                bars.append(self.bent([100, (60, 90, 0 if way > 0 else 180), 100], place=place))
                turn = App.Placement(App.Vector(160, 160 * way, 0), App.Rotation(Z, 90 * way - 60 * way))
                place = place.multiply(turn)
            last, miters = bars[0], []
            for bar in bars[1:]:
                miters.append(make_end_miter_profile(last, [bar]))
                last = make_end_miter_profile(bar, [last])
                miters.append(last)
            with mock.patch.object(Profile, "bent_parts", autospec=True, side_effect=read) as reads:
                self.doc.recompute()
                self.lists(*miters)
            self.assertEqual({miter.getStatusString() for miter in miters}, {"Valid"})
            return reads.call_count

        self.assertLess(calls(4), 4 * calls(2))  # Three times the joints; over five times the calls on 7c390fb.


if __name__ == "__main__":
    unittest.main()
