"""Welded pieces whose sketch is turned past vertical or edited: probes of the T3e verification (S3, S4, S10)."""

import unittest
from unittest.mock import patch

import FreeCAD as App
import Part
import test_curved_profile_t3d_verify as earlier
import test_profile_chain as chains

from freecad.maxproframe import profile_factory
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.drill_hole import make_drill_hole

X, Y = earlier.X, earlier.Y
PIPE = {"family": "Pipe", "dims": {"height": 30.0, "thickness": 2.0}}
# The path, a bar that ends on each of its straights and one that meets it end to end.
CURVES = (
    *chains.BEND, chains.line(150, -300, 150, 0), chains.line(700, 200, 400, 200), chains.line(400, 300, 700, 300)
)  # fmt: skip


class TurnedCase(earlier.WeldedCase):
    # From one tilt to the other: past vertical, a quarter turn or more, and turned over.
    TURNS = (
        (App.Rotation(X, 80), App.Rotation(X, 100)),
        (App.Rotation(Y, 80), App.Rotation(Y, 100)),
        (App.Rotation(X, 30), App.Rotation(X, 120)),
        (App.Rotation(), App.Rotation(X, 90)),
        (App.Rotation(), App.Rotation(Y, 180)),
        (App.Rotation(X, 90), App.Rotation(X, -90)),
    )

    def frame(self, rotation, section):
        """(sketch, straight along X, straight along Y, bars) with the path in one piece per edge."""
        sketch = self.sketch(CURVES)
        self.turn(sketch, rotation)
        half = 100 * 0.5**0.5
        chain = [self.edge_at(sketch, *middle) for middle in ((150, 0), (300 + half, 100 - half), (400, 200))]
        made = profile_factory.make_profile([(sketch, chain)], **section, one_piece=False)
        bars = [
            profile_factory.make_profile([(sketch, [self.edge_at(sketch, *middle)])], **PIPE)[0]
            for middle in ((150, -150), (550, 200), (550, 300))
        ]
        self.doc.recompute()
        pieces = {profile.Target[1][0]: profile for profile in made}
        return sketch, pieces[chain[0]], pieces[chain[2]], bars

    def turn(self, sketch, rotation):
        sketch.Placement = App.Placement(App.Vector(1, 2, 3), rotation)
        self.doc.recompute()

    @staticmethod
    def face_toward(sketch, piece, way):
        """Name of the outermost flat face of ``piece`` that looks ``way`` in ``sketch``."""
        way = sketch.Placement.Rotation.multVec(way)
        return max(
            (face.CenterOfMass.dot(way), f"Face{index}")
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).getAngle(way) < 1e-3
        )[1]

    @staticmethod
    def seen(sketch, piece):
        """(volume, center) of ``piece`` in ``sketch``."""
        solids = piece.Shape.Solids
        volume = sum(solid.Volume for solid in solids)
        center = sum((solid.CenterOfMass * solid.Volume for solid in solids), App.Vector()) * (1 / volume)
        return volume, sketch.Placement.inverse().multVec(center)


class TestTurnedPastVertical(TurnedCase):
    def test_a_bar_cut_to_a_face_of_a_welded_straight_stays_out_of_it(self):
        """W2: the straight keeps its side of the sketch, and the bar the face it ends on."""
        for section in (chains.TUBE, earlier.RECT, chains.ANGLE):
            for first, second in self.TURNS:
                sketch, along_x, along_y, bars = self.frame(first, section)
                trims = [
                    (make_extend_cut_profile(bar, (piece, (self.face_toward(sketch, piece, way),))), piece)
                    for bar, piece, way in ((bars[0], along_x, -Y), (bars[1], along_y, X))
                ]
                self.doc.recompute()
                self.assertEqual([trim.getStatusString() for trim, _ in trims], ["Valid"] * 2)
                lengths = [trim.Length.Value for trim, _ in trims]
                self.turn(sketch, second)
                for (trim, piece), length, along in zip(trims, lengths, "XY"):
                    with self.subTest(section=section["family"], to=second.toEuler(), along=along):
                        self.assertTrue(piece.isValid())
                        self.assertEqual(trim.getStatusString(), "Valid")
                        self.assertAlmostEqual(trim.Length.Value, length, places=3)
                        self.assertLess(trim.Shape.common(piece.Shape).Volume, 1)

    def test_miters_and_holes_of_a_welded_straight_keep_their_place(self):
        """S3: seen in the sketch, the pieces made from a welded straight are as they were."""
        for first, second in self.TURNS:
            sketch, along_x, along_y, bars = self.frame(first, earlier.RECT)
            made = [
                make_end_miter_profile(along_y, [(bars[2], "")], gap=1.0),
                make_end_miter_profile(bars[2], [(along_y, "")], gap=1.0),
            ]
            for piece, way in ((along_x, -Y), (along_y, X)):
                face = self.face_toward(sketch, piece, way)
                corners = piece.Shape.getElement(face).Vertexes
                vertex = next(
                    f"Vertex{index}"
                    for index, item in enumerate(piece.Shape.Vertexes, 1)
                    if any(item.isSame(corner) for corner in corners)
                )
                hole = make_drill_hole((piece, face), vertex)
                hole.OffsetAlong, hole.OffsetAcross, hole.Diameter = 40, 8, 6
                made.append(hole)
            self.doc.recompute()
            self.assertTrue(all(item.isValid() for item in made))
            before = [(*self.seen(sketch, item), item.CuttingAngleA, item.CuttingAngleB) for item in made]
            self.turn(sketch, second)
            for item, (volume, center, *angles) in zip(made, before):
                with self.subTest(to=second.toEuler(), piece=item.Label):
                    self.assertTrue(item.isValid())
                    now, place = self.seen(sketch, item)
                    self.assertAlmostEqual(now / volume, 1, places=5)
                    self.assertLess((place - center).Length, 0.02)
                    self.assertEqual([item.CuttingAngleA, item.CuttingAngleB], angles)


class TestEditedSketch(TurnedCase):
    KWARGS = {"offset_x": 5.0, "offset_y": -3.0, "mirror_h": True}

    def places(self, sketch, profiles):
        inverse = sketch.Placement.inverse()
        return [[inverse.multVec(vertex.Point) for vertex in profile.Shape.Vertexes] for profile in profiles]

    def assert_as_before(self, sketch, profiles, before):
        for profile, places, corners in zip(profiles, self.places(sketch, profiles), before):
            self.assertEqual(profile.getStatusString(), "Valid")
            for place in places:
                self.assertLess(min((place - corner).Length for corner in corners), 1e-3, profile.Target[1])

    def test_a_straight_made_construction_and_back_matches_its_bend_again(self):
        """L24: while its edge is gone the piece is in error and stays as it was, as without its sketch."""
        sketch, made = self.pieces(rotation=App.Rotation(X, 30), **self.KWARGS)
        profiles, before = list(made.values()), self.places(sketch, made.values())
        index = next(
            index for index, geometry in enumerate(sketch.Geometry)
            if isinstance(geometry, Part.LineSegment) and abs(geometry.EndPoint.y - geometry.StartPoint.y) < 1e-6
        )  # fmt: skip
        sketch.toggleConstruction(index)
        self.doc.recompute()
        self.assertEqual(sum("Invalid" in profile.State for profile in profiles), 1)
        sketch.toggleConstruction(index)
        self.doc.recompute()
        self.assert_as_before(sketch, profiles, before)

    def test_a_bend_that_goes_and_comes_back_is_matched_again(self):
        """L24: the arc made construction, or an end moved off tangency, and back. A piece apart says so once."""
        sketch, made = self.pieces(rotation=App.Rotation(X, 30), **self.KWARGS)
        profiles, before = list(made.values()), self.places(sketch, made.values())
        arc = next(index for index, geometry in enumerate(sketch.Geometry) if isinstance(geometry, Part.ArcOfCircle))
        straight = made[self.edge_at(sketch, 150, 0)]
        for _ in range(2):
            sketch.toggleConstruction(arc)
            with patch.object(App.Console, "PrintWarning") as warn:
                self.doc.recompute()
                straight.touch()
                self.doc.recompute()
            self.assertEqual(sum(straight.Label in str(call) for call in warn.call_args_list), 1)
            self.assertEqual(straight.getStatusString(), "Valid")
            self.assertNotIn("BendRoll", straight.PropertiesList)
            sketch.toggleConstruction(arc)
            self.doc.recompute()
            self.assert_as_before(sketch, profiles, before)

    def test_edges_added_beside_the_path_change_nothing(self):
        """S3: from either end of the path, from a joint of it, from the middle of a straight and apart."""
        for added in (
            (400, 300, 700, 300),
            (0, 0, 0, 200),
            (400, 100, 600, 50),
            (150, 0, 150, -200),
            (900, 0, 900, 90),
        ):
            for one_piece in (True, False):
                with self.subTest(added=added, one_piece=one_piece):
                    sketch = self.sketch(chains.BEND)
                    self.turn(sketch, App.Rotation(X, 30))
                    profiles = profile_factory.make_profile(
                        [(sketch, [])], **chains.ANGLE, **self.KWARGS, one_piece=one_piece
                    )
                    self.doc.recompute()
                    before = self.places(sketch, profiles)
                    sketch.addGeometry(chains.line(*added), False)
                    self.doc.recompute()
                    self.assert_as_before(sketch, profiles, before)
                    self.turn(sketch, App.Rotation(X, 130))
                    self.assert_as_before(sketch, profiles, before)


if __name__ == "__main__":
    unittest.main()
