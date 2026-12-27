"""A bent target met from leg to leg (curved profiles T6b, S8, S4): the findings of its verification."""

import unittest

import FreeCAD as App
from test_bent_bevels import SHARP, TILTS
from test_bent_cut_list import PIPE
from test_bent_targets import TargetCase
from test_profile_chain import ANGLE, FRAME

from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.describe import describe

ROD = {"family": "Round Bar", "dims": {"height": 12.0}}
UPN = {"family": "UPN", "dims": {"width": 40.0, "height": 60.0, "thickness": 5.0, "flange_thickness": 6.0}}
WIDE = [300, (60, 90, 0), 200, (60, 90, 0), 300]
A, B = App.Vector(200, 0, 0), App.Vector(200, 320, 0)


class TestFromLegToLeg(TargetCase):
    def test_from_a_joint_of_two_runs(self):
        """In the middle of the longest side of a closed piece, where it is joined, and where a side is drawn as two
        edges: both runs are the leg the kept end is in."""
        low, high = App.Vector(250, 0, 0), App.Vector(250, 300, 0)
        split = [200, 100, (60, 90, 0), 200, (60, 90, 0), 300]
        for path, start, end, other in ((self.sketch(FRAME), high, low, 0), (self.route(split), A, B, 5)):
            with self.subTest(start=tuple(start)):
                bent, welded = self.modes(path, SHARP)
                bar, name = self.bar(start, end, ROD), f"Edge{other + 1}"
                (leg,) = [piece for piece in welded if piece.Target[1] == [name]]
                self.same(self.trim(bar, (bent, ())).Shape, self.trim(bar, (leg, ())).Shape)

    def test_notched_from_where_the_bends_start(self):
        """The bar ends at the joints of the straights and the bends, as drawn from vertex to vertex of the path."""
        for tilt in ("flat", "skew"):
            place = App.Placement(App.Vector(3, 4, 5), TILTS[tilt])
            bent = self.bent(WIDE, SHARP, place)
            ends = [place.multVec(App.Vector(300, y, 0)) for y in (0, 320)]
            for start, end in (ends, ends[::-1]):
                with self.subTest(tilt=tilt, start=tuple(start)):
                    length = self.notch(self.bar(start, end, ROD), bent, 1.0).Length.Value
                    self.assertGreater(length, 270)

    def test_between_the_openings_of_an_open_section(self):
        """The path of a channel or of an angle goes outside its material: the ends of the bar are in its legs too."""
        for section in (UPN, ANGLE):
            bent, welded = self.modes(self.route(WIDE), section)
            for start, end, first, last in ((A, B, welded[0], welded[-1]), (B, A, welded[-1], welded[0])):
                near, far = (first, last) if (start - first.Shape.BoundBox.Center).Length < 200 else (last, first)
                bar = self.bar(start, end, ROD)
                with self.subTest(section=section["family"], start=tuple(start)):
                    self.same(self.trim(bar, (bent, ())).Shape, self.trim(bar, (far, ())).Shape)
                    self.same(self.notch(bar, bent).Shape, self.notch(self.notch(bar, near), far).Shape)

    def test_both_notched_ends_are_told(self):
        bent, welded = self.modes(self.route(WIDE), PIPE)
        bar = self.bar(A, B, ROD)
        whole, pieces = self.notch(bar, bent), self.notch(self.notch(bar, welded[0]), welded[-1])
        self.same(whole.Shape, pieces.Shape)
        self.assertEqual((pieces.CuttingAngleA, pieces.CuttingAngleB), ("@ P", "@ P"))
        self.assertEqual((whole.CuttingAngleA, whole.CuttingAngleB), ("@ P", "@ P"))
        self.assertEqual(cut_ends(whole), cut_ends(pieces))
        self.assertEqual([len(ends) for ends in describe(whole)["ends"].values()], [1, 1])
        self.assertEqual(*self.number(whole, pieces))


if __name__ == "__main__":
    unittest.main()
