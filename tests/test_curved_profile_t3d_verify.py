"""Pieces to weld, their trims and patterns, and paths that all but cross: probes of the T3d verification (S3, S4, S10)."""

import unittest
from unittest.mock import patch

import FreeCAD as App
import Part
import test_curved_profile_t3c_verify as earlier
import test_profile_chain as chains

from freecad.maxproframe import profile_factory
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.profile_pattern import BETWEEN_FACES, make_profile_pattern, offset_axes

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
TILT = earlier.TILT
RECT = {"family": "Rectangular Hollow", "dims": {"width": 50.0, "height": 25.0, "thickness": 2.0}}


class WeldedCase(chains.ChainCase):
    def pieces(self, curves=chains.BEND, rotation=App.Rotation(), section=chains.ANGLE, names=(), **kwargs):
        """(sketch, {edge name: profile}) with one piece per edge."""
        sketch = self.sketch(curves)
        sketch.Placement = App.Placement(App.Vector(), rotation)
        self.doc.recompute()
        made = profile_factory.make_profile([(sketch, list(names))], **section, one_piece=False, **kwargs)
        self.doc.recompute()
        return sketch, {profile.Target[1][0]: profile for profile in made}

    @staticmethod
    def edge_at(sketch, x, y):
        """Name of the edge of ``sketch`` whose middle is at (x, y) in it."""
        middle = sketch.Placement.multVec(App.Vector(x, y, 0))
        return next(
            f"Edge{index}"
            for index, edge in enumerate(sketch.Shape.Edges, 1)
            if (edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2) - middle).Length < 1e-4
        )


class TestTurnedStraight(WeldedCase):
    def test_retargeted_to_another_path_it_is_a_profile_like_any_other(self):
        """L24: only a straight edge tangent to a bend is turned to it; the bend it left does not turn it any more."""
        sketch, made = self.pieces(rotation=TILT)
        straight = made[self.edge_at(sketch, 150, 0)]
        self.assertIn("BendRoll", straight.PropertiesList)
        other = self.sketch([chains.line(0, 0, 0, 250)])
        other.Placement = App.Placement(App.Vector(0, 0, 900), App.Rotation(X, 30))
        self.doc.recompute()
        straight.Target = (other, ["Edge1"])
        straight.AttachmentSupport = [(other, "Edge1")]
        self.doc.recompute()
        (new,) = profile_factory.make_profile([(other, ["Edge1"])], **chains.ANGLE)
        self.doc.recompute()
        self.assertEqual(straight.getStatusString(), "Valid")
        self.assertTrue(straight.Placement.isSame(new.Placement, 1e-6), (straight.Placement, new.Placement))

    def test_without_its_sketch_nothing_of_it_changes(self):
        sketch, made = self.pieces(rotation=TILT)
        straight = made[self.edge_at(sketch, 150, 0)]

        def values():
            offset = straight.AttachmentOffset
            numbers = (*offset.Base, *offset.Rotation.Q, *straight.Placement.Base, *straight.Placement.Rotation.Q)
            return [round(number, 6) for number in numbers], sorted(straight.ExpressionEngine)

        before, roll = values(), straight.BendRoll
        self.doc.removeObject(sketch.Name)
        straight.touch()
        self.doc.recompute()
        self.assertIn("Invalid", straight.State)
        self.assertEqual(getattr(straight, "BendRoll", None), roll)
        self.assertEqual(values(), before)

    def test_the_other_bend_is_matched_when_the_one_it_names_is_deleted(self):
        """L24: a straight between two bends names one of them; without it, it is still tangent to the other."""
        curves = (
            chains.line(0, 0, 300, 0), chains.arc(300, 100, 100, -90, 0), chains.line(400, 100, 400, 300),
            chains.arc(500, 300, 100, 90, 180), chains.line(500, 400, 700, 400),
        )  # fmt: skip
        sketch, made = self.pieces(curves, TILT)
        middle, half = made[self.edge_at(sketch, 400, 200)], 100 * 0.5**0.5
        first = made[self.edge_at(sketch, 300 + half, 100 - half)]
        second = made[self.edge_at(sketch, 500 - half, 300 + half)]
        named = middle.BendEdge[1][0] == first.Target[1][0]
        other, joint, center = (second, 300, 300) if named else (first, 100, 500)
        gone = next(
            index for index, geometry in enumerate(sketch.Geometry)
            if isinstance(geometry, Part.ArcOfCircle) and abs(geometry.Center.x - center) < 1e-6
        )  # fmt: skip
        sketch.delGeometry(gone)
        self.doc.recompute()
        self.assertEqual((middle.getStatusString(), other.getStatusString()), ("Valid", "Valid"))
        point, ahead = sketch.Placement.multVec(App.Vector(400, joint, 0)), sketch.Placement.Rotation.multVec(Y)
        faces = [
            next(
                face for face in piece.Shape.Faces
                if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).cross(ahead).Length < 1e-6
                and abs((face.CenterOfMass - point).dot(ahead)) < 1e-4
            )
            for piece in (middle, other)
        ]  # fmt: skip
        self.assertGreater(faces[0].common(faces[1]).Area / faces[0].Area, 0.999)

    def test_the_mode_does_not_move_the_section_to_the_other_side(self):
        """S3, S4: the same total length in both modes, whatever the sense the edges are drawn in."""
        for backwards in ((), (0,), (2,), (0, 2)):
            for kwargs in ({}, {"offset_x": 10.0}):
                with self.subTest(backwards=backwards, **kwargs):
                    curves = list(chains.BEND)
                    for index in backwards:
                        curves[index] = Part.LineSegment(curves[index].EndPoint, curves[index].StartPoint)
                    sketch, made = self.pieces(curves, **kwargs)
                    whole = self.make(sketch, chains.ANGLE, **kwargs)
                    self.assertAlmostEqual(sum(p.Length.Value for p in made.values()), whole.Length.Value, places=3)

    def test_both_ends_of_a_straight_attached_the_other_way(self):
        """OffsetA and OffsetB act at the ends the marks A and B show, whatever the sense of the edge."""
        first_back = (Part.LineSegment(App.Vector(300, 0, 0), App.Vector(0, 0, 0)), *chains.BEND[1:])
        last_back = (*chains.BEND[:2], Part.LineSegment(App.Vector(400, 300, 0), App.Vector(400, 100, 0)))
        seen = set()
        for curves in (chains.BEND, first_back, last_back):
            for rotation in (App.Rotation(), TILT):
                sketch, made = self.pieces(curves, rotation, RECT)
                for x, y in ((150, 0), (400, 200)):
                    straight = made[self.edge_at(sketch, x, y)]
                    seen.add(straight.MapReversed)
                    length = straight.Length.Value
                    for prop, mark, sign in (("OffsetA", "p1_tr", -1), ("OffsetB", "p2_tr", 1)):
                        setattr(straight, prop, 30.0)
                        self.doc.recompute()
                        self.assertAlmostEqual(straight.Length.Value, length + 30, places=5)
                        local = straight.Shape.copy()
                        local.transformShape(straight.Placement.inverse().toMatrix())
                        box = local.BoundBox
                        tip = box.ZMin if sign < 0 else box.ZMax
                        shown = getattr(straight.ViewObject.Proxy, mark).translation.getValue()[2]
                        self.assertAlmostEqual(tip, shown, places=3)
                        setattr(straight, prop, 0.0)
        self.assertEqual(seen, {False, True})


class TestUserAttachment(WeldedCase):
    def test_a_section_left_off_the_bending_plane_is_told(self):
        """V2: every way of driving the attachment keeps the expression, and warns when the section is off the plane."""
        for path, expression in (
            (".AttachmentOffset.Rotation.Angle", "RotationAngle + 10"),
            (".AttachmentOffset.Rotation.Yaw", "33 deg"),
            ("AttachmentOffset", "placement(vector(3; 4; 0); rotation(vector(0; 0; 1); 15))"),
        ):
            with self.subTest(path=path):
                sketch, made = self.pieces(rotation=TILT)
                straight = made[self.edge_at(sketch, 150, 0)]
                straight.setExpression(path, expression)
                with patch.object(App.Console, "PrintWarning") as warn:
                    self.doc.recompute()
                self.assertIn((path, expression), straight.ExpressionEngine)
                self.assertTrue(any(straight.Label in str(call) for call in warn.call_args_list))


class TestTrimsOfTurnedPieces(WeldedCase):
    def test_a_bar_cut_to_a_turned_straight_never_goes_through_it(self):
        """The sketch of both tilted later: the bar ends on the straight, or the trim is refused."""
        curves = (*chains.BEND, chains.line(150, -300, 150, 0))
        for section in (chains.TUBE, RECT, chains.ANGLE):
            sketch, made = self.pieces(curves, App.Rotation(X, 30), section, ("Edge1", "Edge2", "Edge3", "Edge4"))
            straight, bar = made[self.edge_at(sketch, 150, 0)], made[self.edge_at(sketch, 150, -150)]
            toward = sketch.Placement.Rotation.multVec(-Y)
            face = max(
                (item.CenterOfMass.dot(toward), f"Face{index}")
                for index, item in enumerate(straight.Shape.Faces, 1)
                if isinstance(item.Surface, Part.Plane) and item.normalAt(0, 0).getAngle(toward) < 1e-3
            )[1]
            trim = make_extend_cut_profile(bar, (straight, (face,)))
            self.doc.recompute()
            length = trim.Length.Value
            for angle in (30, 60, 80, 90):
                with self.subTest(section=section["family"], angle=angle):
                    sketch.Placement = App.Placement(App.Vector(), App.Rotation(X, angle))
                    self.doc.recompute()
                    if trim.isValid():
                        self.assertLess(trim.Shape.common(straight.Shape).Volume, 1)
                        self.assertAlmostEqual(trim.Length.Value, length, places=3)


class TestPatternAcrossABend(WeldedCase):
    def test_between_faces_never_bends_the_piece_again(self):
        """Along the plane of the bend the offsets change its radius: refused, or its cut length stays."""
        profile = self.make(self.sketch([chains.arc(0, 0, 400, 0, 60)]))
        length, way = profile.Length.Value, offset_axes(profile)[1]
        plates = []
        for side in (-600, 600):
            plate = self.doc.addObject("Part::Feature", "Plate")
            plate.Shape = Part.makeBox(4000, 4000, 5, App.Vector(-2000, -2000, 0))
            plate.Placement = App.Placement(profile.Shape.BoundBox.Center + way * side, App.Rotation(Z, way))
            plates.append(plate)
        self.doc.recompute()
        edge = next(
            f"Edge{index}" for index, item in enumerate(plates[0].Shape.Edges, 1)
            if item.tangentAt(item.FirstParameter).cross(way).Length < 1e-6
        )  # fmt: skip
        faces = [
            (plate, next(f"Face{index}" for index, item in enumerate(plate.Shape.Faces, 1)
                         if (item.normalAt(0, 0) - way * side).Length < 1e-6))
            for plate, side in zip(plates, (1, -1))
        ]  # fmt: skip
        make_profile_pattern(profile, (plates[0], edge), BETWEEN_FACES, 2, faces=faces)
        for _ in range(3):
            self.doc.recompute()
        self.assertAlmostEqual(profile.Length.Value, length, places=3)


class TestCornersThatCross(earlier.WireCase):
    def test_a_corner_that_dips_into_another_leg_is_an_overlap(self):
        """Square tubes on edge whose legs cross corner to corner, one to two mm into each other: shorter than a step."""
        for size, radius, first, second, roll, third, last in (
            (150, 450, 1350, 630, 8.5, 500, 1980),
            (150, 450, 1580, 790, 8, 590, 2140),
            (100, 300, 1570, 340, 8.5, 330, 1240),
            (100, 300, 1090, 340, 8, 390, 1240),
        ):
            with self.subTest(size=size, roll=roll):
                path = self.loose(
                    [("L", first), ("R", radius, 90, 0), ("L", second), ("R", radius, 90, roll), ("L", third),
                     ("R", radius, 90, 0), ("L", last)]
                )  # fmt: skip
                dims = {"width": float(size), "height": float(size), "thickness": 4.0}
                (profile,) = profile_factory.make_profile([(path, [])], "Square Hollow", dims=dims, rotation=45.0)
                self.doc.recompute()
                self.assertIn("crosses or overlaps itself", profile.getStatusString())


if __name__ == "__main__":
    unittest.main()
