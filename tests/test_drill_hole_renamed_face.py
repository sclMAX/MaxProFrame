"""A drill hole keeps its place when FreeCAD gives the face it links to another name: only the user picks a new one. A hole
over a trim, a cutout or another hole, once something under it changes, on straight and bent pieces."""

import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import Part
from test_bent_holes import STEPS, BentHoleCase, X, Y, Z, on_bend

from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile

# How far a bevel of 20 degrees takes a corner at 20 mm of the path.
SLOPE = 20 * math.tan(math.radians(20))


class RenamedCase(BentHoleCase):
    def plug(self, hole):
        self.assertEqual((hole.getStatusString(), hole.ReferenceWarning), ("Valid", ""))
        (plug,) = hole.baseObject[0].Shape.cut(hole.Shape).Solids
        return plug.CenterOfMass

    def trimmed(self, bar, at=380):
        """``bar``, along X from the origin, cut at X = ``at``."""
        wall = self.doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makePlane(300, 300, App.Vector(0, 150, -150), X)
        wall.Placement.Base.x = at
        trim = make_extend_cut_profile(bar, (wall, "Face1"))
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        return trim, wall

    def holes(self, base, spots):
        """{hole: (its corner, its place)} of one hole from each corner (x, y) of the top of ``base`` in ``spots``."""
        made = {}
        for on, corner in spots:
            hole = self.drill(base, on, (*corner, 20), 40, 9)
            made[hole] = corner, self.plug(hole)
        return made

    def assert_follow(self, holes, moves):
        """Each hole is where it was, or goes with its corner by ``moves`` {corner: vector}."""
        for hole, (corner, was) in holes.items():
            with self.subTest(base=hole.baseObject[0].Label, corner=corner):
                self.assertLess((self.plug(hole) - was - moves.get(corner, App.Vector())).Length, 1e-4)

    def set(self, piece, **values):
        for name, value in values.items():
            setattr(piece, name, value)
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")


class TestStraight(RenamedCase):
    CORNERS = (((20, 0, 20), (0, -20)), ((20, 0, 20), (0, 20)))

    def test_over_a_trim_and_over_another_hole(self):
        """At the far end from the bevel nothing moves; at the beveled end the corner takes its hole along."""
        for base in ("trim", "hole", "hole over a trim"):
            bar = self.straight(400)
            body = self.trimmed(bar)[0] if "trim" in base else bar
            if "hole" in base:
                body = self.drill(body, (20, 0, 20), (0, -20, 20), 200, 20)
            holes = self.holes(body, self.CORNERS)
            for values, slides in (
                ({"BevelACutY": 20}, 0),
                ({"BevelACutY": 0}, 0),
                ({"BevelBCutY": 20}, SLOPE),
                ({"BevelBCutY": 0}, 0),
                ({"BevelACutX": 15}, 0),
                ({"BevelACutX": 0}, 0),
            ):
                with self.subTest(base=base, values=values):
                    self.set(bar, **values)
                    # One corner goes out, the other one in.
                    self.assert_follow(holes, {(0, y): App.Vector(slides * y / 20, 0, 0) for y in (-20, 20)})

    def test_the_target_of_the_trim_moves_too(self):
        bar = self.straight(400)
        trim, wall = self.trimmed(bar)
        holes = self.holes(trim, (*self.CORNERS, ((20, 0, 20), (380, -20))))
        for x, bevel in ((395, 20), (350, 0), (380, 25), (380, 0)):
            wall.Placement.Base.x = x
            self.set(bar, BevelACutY=bevel)
            self.assert_follow(holes, {(380, -20): App.Vector(x - 380, 0, 0)})

    def test_what_the_user_picks_is_a_new_reference(self):
        """Another face, another vertex, and both, also right after FreeCAD gave the face another name; and with undo."""
        bar = self.straight(400)
        trim, _ = self.trimmed(bar)
        hole = self.drill(trim, (20, 0, 20), (0, -20, 20), 40, 9)
        self.doc.UndoMode = 1
        for bevel in (20, 0):
            self.set(bar, BevelACutY=bevel)
            hole.ReferenceVertex = self.vertex_at(trim, (380, -20, 20))
            self.doc.recompute()
            self.assert_holes(hole, [(340, -11, 18.5)])
            hole.baseObject = (trim, [self.face_at(trim, (200, -20, 0), -Y)])
            self.doc.recompute()
            self.assert_holes(hole, [(340, -18.5, 11)], Y)
            self.doc.openTransaction("Pick")
            hole.baseObject = (trim, [self.face_at(trim, (200, 0, 20))])
            hole.ReferenceVertex = self.vertex_at(trim, (0, -20, 20))
            self.doc.commitTransaction()
            self.doc.recompute()
            self.assert_holes(hole, [(40, -11, 18.5)])
            self.doc.undo()
            self.doc.recompute()
            self.assert_holes(hole, [(340, -18.5, 11)], Y)
            self.doc.redo()
            self.doc.recompute()
            self.assert_holes(hole, [(40, -11, 18.5)])

    def test_undo_of_what_changed_the_name(self):
        bar = self.straight(400)
        holes = self.holes(self.trimmed(bar)[0], self.CORNERS)
        self.doc.UndoMode = 1
        self.doc.openTransaction("Bevel")
        self.set(bar, BevelACutY=20)
        self.doc.commitTransaction()
        for step in (self.doc.undo, self.doc.redo, self.doc.undo):
            step()
            self.doc.recompute()
            self.assert_follow(holes, {})

    def test_saved_with_the_other_name(self):
        bar = self.straight(400)
        holes = self.holes(self.trimmed(bar)[0], self.CORNERS)
        self.set(bar, BevelACutY=20)
        folder = tempfile.mkdtemp(prefix="renamed_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "renamed.FCStd")
        self.doc.saveCopy(path)
        places = {hole.Name: was for hole, (_, was) in holes.items()}
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        for bevel in (20, 0, 30):
            doc.getObject(bar.Name).BevelACutY = bevel
            doc.getObject(bar.Name).touch()
            doc.recompute()
            for name, was in places.items():
                self.assertLess((self.plug(doc.getObject(name)) - was).Length, 1e-4)


class TestBent(RenamedCase):
    def test_over_another_hole(self):
        """From each corner of the leg to end B and of the bend, with bevels at both ends."""
        leg = [((20, 0, 20), corner) for corner in ((0, -20), (0, 20), (100, -20), (100, 20))]
        bend = [(on_bend(45, z=20), corner) for corner in ((100, -20), (100, 20), (180, 100), (220, 100))]
        for name, at in (("leg", ((50, 0, 20), (0, -20, 20), 60)), ("bend", (on_bend(45, z=20), (100, -20, 20), 30))):
            piece = self.bent(STEPS)
            on, corner, along = at
            older = self.drill(piece, on, corner, along, 20, CutType="Through All")
            holes = self.holes(older, [spot for spot in (*leg, *bend) if spot[1] != (100, -20) or name == "leg"])
            for values, slides in (
                ({"BevelACutY": 20}, 0),
                ({"BevelBCutY": 20}, SLOPE),
                ({"BevelACutY": 0, "BevelBCutY": 0}, 0),
            ):
                with self.subTest(older=name, values=values):
                    self.set(piece, **values)
                    where = {corner: hole for hole, (corner, _) in holes.items()}
                    moved = {}
                    for corner in ((0, -20), (0, 20)):
                        moved[corner] = self.plug(where[corner]) - holes[where[corner]][1]
                        self.assertAlmostEqual(abs(moved[corner].x), slides, 4)
                        self.assertAlmostEqual(moved[corner].y, 0, 4)
                    self.assert_follow(holes, moved)


if __name__ == "__main__":
    unittest.main()
