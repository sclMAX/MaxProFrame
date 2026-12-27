"""Which ends of a bent piece and of another one make a joint (miter_joints), from their paths alone."""

import itertools
import math
import unittest

import FreeCAD as App
import Part

from freecad.maxproframe.miter_joints import find_joints, meeting_pairs


def line(start, end):
    return Part.makeLine(App.Vector(*start), App.Vector(*end))


class TestSecondJoint(unittest.TestCase):
    def u(self, size, width, tip=0.0, drop=0.0, way=1):
        """Two legs ``width`` apart, their ends at ``tip`` and ``tip - drop``, looking to ``way`` along Y."""
        far = tip - way * 10 * size
        lines = line((0, tip, 0), (0, far, 0)), line((width, far, 0), (width, tip - drop, 0))
        return lines, size * math.sqrt(2)

    def bar(self, size, start, end):
        return line(start, end), size * math.sqrt(2)

    def assert_joints(self, first, second, count):
        joints, skipped = find_joints([first, second])
        self.assertEqual((len(joints), skipped), (count, []))
        ends = sorted((joint.ends[0][1], joint.ends[1][1]) for joint in joints)
        self.assertEqual(sorted(meeting_pairs(first, second)), ends)
        self.assertEqual(sorted(meeting_pairs(second, first)), sorted(pair[::-1] for pair in ends))
        return ends

    def test_a_post_whose_free_end_comes_near_the_other_end(self):
        """Its length and the width of the U in sections, and its degrees towards the other leg."""
        posts = (
            (0, 1.25, 2.25),
            (30, 2.5, 2.5),
            (45, 2.25, 2.25),
            (60, 2.25, 2.25),
            (45, 1.2, 1.5),
            (70, 1.5, 2.5),
            (115, 2.2, 2.25),
        )
        for size, (degrees, length, width) in itertools.product((20, 40, 100), posts):
            with self.subTest(size=size, degrees=degrees, length=length):
                turn = math.radians(degrees)
                end = math.sin(turn) * length * size, math.cos(turn) * length * size, 0
                post = self.bar(size, (0, 0, 0), end)
                self.assertEqual(self.assert_joints(self.u(size, width * size), post, 1), [(True, True)])

    def test_a_bar_that_closes_it(self):
        """Exact, drawn between the inner faces of the legs or over them, and off or short at one end."""
        for leg, bar in ((40, 40), (100, 100), (100, 40), (40, 100)):
            width, half = 4 * leg, min(leg, bar) / 2
            paths = [((0, 0, 0), (width, 0, 0)), ((0, 0, 0), (width - half, 0, 0)), ((0, 0, 0), (width, half, 0))]
            paths += [((x, y, 0), (width - x, y, 0)) for x, y in ((leg / 2, 0), (0, leg / 2), (-leg / 2, 0))]
            for start, end in paths:
                with self.subTest(leg=leg, bar=bar, start=start, end=end):
                    ends = self.assert_joints(self.u(leg, width), self.bar(bar, start, end), 2)
                    self.assertEqual(ends, [(False, False), (True, True)])

    def test_two_u_pieces_face_to_face(self):
        """Turned out of line, as parallel ends only meet on one line; with a gap, and one leg shorter."""
        for size, (gap, drop) in itertools.product((40, 100), ((0, 0), (0.5, 0), (0, 0.5), (0.3, 0.3))):
            with self.subTest(size=size, gap=gap, drop=drop):
                first = self.u(size, 4 * size, drop=drop * size)
                lines, diagonal = self.u(size, 4 * size, gap * size, way=-1)
                for path in lines:
                    path.rotate(App.Vector(0, gap * size, 0), App.Vector(1, 0, 0), 90)
                self.assert_joints(first, (lines, diagonal), 2)


if __name__ == "__main__":
    unittest.main()
