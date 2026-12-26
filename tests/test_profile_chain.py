"""One bent piece over a tangent chain of edges (curved profiles T3a: S3, S4, S10, S11)."""

import itertools
import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import Part
import Sketcher

from freecad.maxproframe import (
    create_end_miter_tool,
    create_extend_cut_tool,
    create_extruded_cutout_tool,
    create_notch_tool,
    drill_hole,
    folded_chain,
    profile_factory,
    profile_pattern,
)
from freecad.maxproframe.describe import describe
from freecad.maxproframe.profile_chain import Piece, group_edges

Z = App.Vector(0, 0, 1)
HALF_PI = math.pi / 2
REFUSED = "is one bent piece over several path edges: this tool does not work on it yet."
ANGLE = {"family": "Unequal Leg Angles", "dims": {"width": 30.0, "height": 40.0, "thickness": 4.0}}
TUBE = {"family": "Square Hollow", "size": "40x3.0"}


def line(x1, y1, x2, y2):
    return Part.LineSegment(App.Vector(x1, y1, 0), App.Vector(x2, y2, 0))


def arc(x, y, radius, first, last):
    """An arc around (x, y) from ``first`` to ``last`` degrees, counterclockwise."""
    circle = Part.Circle(App.Vector(x, y, 0), Z, radius)
    return Part.ArcOfCircle(circle, math.radians(first), math.radians(last))


# Straight 300 along X, a quarter turn of radius 100 to the left, straight 200 along Y: ends (0, 0) and (400, 300).
BEND = (line(0, 0, 300, 0), arc(300, 100, 100, -90, 0), line(400, 100, 400, 300))
# The same start, a turn to the left and one of radius 150 to the right, a straight 100 along X.
S_SHAPE = (*BEND[:2], arc(550, 100, 150, 90, 180), line(550, 250, 650, 250))
# A closed frame 500 x 300 with corners of radius 50: the straights at the bottom and the top are 400 long.
FRAME = (
    line(50, 0, 450, 0),
    arc(450, 50, 50, -90, 0),
    line(500, 50, 500, 250),
    arc(450, 250, 50, 0, 90),
    line(450, 300, 50, 300),
    arc(50, 250, 50, 90, 180),
    line(0, 250, 0, 50),
    arc(50, 50, 50, 180, 270),
)
# A circle of radius 100 in two halves: closed, without a straight edge.
RING = (arc(0, 0, 100, 0, 180), arc(0, 0, 100, 180, 360))


def flipped(edge):
    """``edge`` drawn the other way: its first end is the last one of ``edge``."""
    start, end = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
    if isinstance(edge.Curve, Part.Line):
        return Part.makeLine(end, start)
    middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2)
    return Part.Arc(end, middle, start).toShape()


class TestGroupEdges(unittest.TestCase):
    def group(self, curves):
        return group_edges([(f"E{index}", curve.toShape()) for index, curve in enumerate(curves, 1)])

    def test_tangent_line_arc_line_is_one_piece(self):
        pieces, splits = self.group(BEND)
        # End A is the end with the greatest x: the last edge comes first, against its sense.
        self.assertEqual(pieces, [Piece(("E3", "E2", "E1"))])
        self.assertEqual(splits, [])
        self.assertEqual((pieces[0].parameter, pieces[0].forward), (1, False))

    def test_a_sharp_corner_splits_and_is_told(self):
        pieces, splits = self.group((*BEND, line(400, 300, 100, 300)))
        self.assertEqual([piece.names for piece in pieces], [("E3", "E2", "E1"), ("E4",)])
        self.assertEqual(len(splits), 1)
        self.assertLess((splits[0].point - App.Vector(400, 300, 0)).Length, 1e-6)
        self.assertEqual((splits[0].names, splits[0].fork), (("E3", "E4"), False))

    def test_straight_edges_stay_one_piece_each(self):
        # In line, and at a corner: nothing to tell either.
        pieces, splits = self.group((line(0, 0, 100, 0), line(100, 0, 200, 0), line(200, 0, 200, 80)))
        self.assertEqual(pieces, [Piece(("E1",)), Piece(("E2",)), Piece(("E3",))])
        self.assertEqual(splits, [])

    def test_a_branch_at_a_fork_is_its_own_piece(self):
        pieces, splits = self.group((*BEND, line(300, 0, 300, -200)))
        self.assertEqual([piece.names for piece in pieces], [("E3", "E2", "E1"), ("E4",)])
        self.assertEqual(splits, [])

    def test_two_tangent_ways_end_the_pieces(self):
        pieces, splits = self.group((*BEND, arc(300, -100, 100, 0, 90)))
        self.assertEqual([piece.names for piece in pieces], [("E1",), ("E3", "E2"), ("E4",)])
        self.assertEqual([(split.names, split.fork) for split in splits], [(("E1", "E2", "E4"), True)])

    def test_two_tangent_pairs_crossing_at_a_point_both_go_on(self):
        crossing = (line(300, -100, 300, 0), arc(200, 0, 100, 0, 90))
        pieces, splits = self.group((*BEND, *crossing))
        self.assertEqual([set(piece.names) for piece in pieces], [{"E1", "E2", "E3"}, {"E4", "E5"}])
        self.assertEqual(splits, [])

    def test_a_closed_chain_has_its_joint_on_its_longest_straight(self):
        pieces, splits = self.group(FRAME)
        self.assertEqual(len(pieces), 1)
        # The bottom and the top are as long: the one with the greatest y.
        self.assertEqual((pieces[0].names[0], len(pieces[0].names)), ("E5", 8))
        self.assertEqual((pieces[0].closed, pieces[0].middle, pieces[0].parameter), (True, True, 0.5))
        self.assertEqual(splits, [])

    def test_a_closed_chain_of_arcs_has_its_joint_between_two_of_them(self):
        pieces, splits = self.group(RING)
        self.assertEqual(len(pieces), 1)
        self.assertEqual((set(pieces[0].names), pieces[0].closed, pieces[0].middle), ({"E1", "E2"}, True, False))
        self.assertEqual(splits, [])

    def test_the_order_and_the_sense_of_the_edges_do_not_change_the_pieces(self):
        """The same path from the same end A, whatever the order and the sense the edges are drawn in."""

        def outcome(edges):
            shapes = dict(edges)
            found = set()
            pieces, splits = group_edges(edges)
            for piece in pieces:
                first = shapes[piece.names[0]]
                # Where the frame of the profile is, and the way it goes: what the attachment reads.
                param = first.FirstParameter + piece.parameter * (first.LastParameter - first.FirstParameter)
                ahead = first.tangentAt(param) * (1 if piece.forward else -1)
                place = tuple(round(value, 5) + 0.0 for value in (*first.valueAt(param), *ahead))
                found.add((piece.names, piece.closed, piece.middle, place if len(piece.names) > 1 else None))
            return found, {(split.names, split.fork) for split in splits}

        sharp = (*BEND, line(400, 300, 100, 300))
        for name, curves in (("bend", BEND), ("s", S_SHAPE), ("sharp", sharp), ("ring", RING), ("frame", FRAME)):
            edges = [(f"E{index}", curve.toShape()) for index, curve in enumerate(curves, 1)]
            expected = outcome(edges)
            orders = list(itertools.permutations(range(len(edges)))) if len(edges) < 5 else [range(8), range(7, -1, -1)]
            for order in orders:
                for flips in itertools.product((False, True), repeat=len(edges)):
                    given = [(edges[i][0], flipped(edges[i][1]) if flips[i] else edges[i][1]) for i in order]
                    with self.subTest(path=name, order=tuple(order), flips=flips):
                        self.assertEqual(outcome(given), expected)


class ChainCase(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("ProfileChainTest")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)

    def sketch(self, curves):
        sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        for curve in curves:
            sketch.addGeometry(curve, False)
        self.doc.recompute()
        return sketch

    def path(self, edges):
        path = self.doc.addObject("Part::Feature", "Wire")
        path.Shape = Part.Wire(edges)
        return path

    def make(self, path, section=TUBE, **kwargs):
        """The one bent piece over every edge of ``path``."""
        (profile,) = profile_factory.make_profile([(path, [])], **section, **kwargs)
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        return profile

    def area(self, section=TUBE):
        straight = self.doc.addObject("Part::Line", "Straight")
        straight.X2, straight.Y2, straight.Z2 = 100, 0, 0
        (profile,) = profile_factory.make_profile([(straight, [])], **section)
        self.doc.recompute()
        return profile.Shape.Volume / 100

    def assert_one_solid(self, profile, length, section=TUBE, shells=1):
        """A valid solid whose volume is its section along ``length``, which is its cut length.

        ``shells``: 2 for a closed tube, its hollow being closed too."""
        shape = profile.Shape
        self.assertTrue(shape.isValid())
        self.assertEqual(len(shape.Solids), 1)
        self.assertEqual(len(shape.Shells), shells)
        self.assertAlmostEqual(profile.Length.Value, length, places=4)
        self.assertAlmostEqual(profile.ProfileLength, length, places=4)
        self.assertAlmostEqual(profile.ApproxWeight, profile.LinearWeight * length / 1000, places=6)
        self.assertAlmostEqual(profile.Price, profile.UnitPrice * length / 1000, places=6)
        self.assertAlmostEqual(shape.Volume / (self.area(section) * length), 1, places=6)

    def faces_across(self, profile, point, ahead):
        """The flat faces of ``profile`` in the plane through ``point`` square to ``ahead``."""
        return [
            face
            for face in profile.Shape.Faces
            if isinstance(face.Surface, Part.Plane)
            and abs(abs(face.normalAt(0, 0).dot(ahead)) - 1) < 1e-6
            and abs((face.CenterOfMass - point).dot(ahead)) < 1e-4
            and (face.CenterOfMass - point).Length < 60
        ]

    def section_at(self, profile, point, ahead, up):
        """Corners of the end face at ``point``, as (across, up) seen along ``ahead``."""
        (face,) = self.faces_across(profile, point, ahead)
        side = up.cross(ahead)
        return sorted(
            (round((v.Point - point).dot(side), 4) + 0.0, round((v.Point - point).dot(up), 4) + 0.0)
            for v in face.Vertexes
        )


X, Y = App.Vector(1, 0, 0), App.Vector(0, 1, 0)
BEND_LENGTH = 300 + 100 * HALF_PI + 200


class TestChainSolid(ChainCase):
    def test_line_arc_line_is_one_continuous_solid(self):
        profile = self.make(self.sketch(BEND))
        self.assertEqual(tuple(profile.Target[1]), ("Edge3", "Edge2", "Edge1"))
        self.assert_one_solid(profile, BEND_LENGTH)
        # One end face at each end, and none left inside at the joints.
        self.assertEqual(len(self.faces_across(profile, App.Vector(400, 300, 0), Y)), 1)
        self.assertEqual(len(self.faces_across(profile, App.Vector(), X)), 1)
        self.assertEqual(self.faces_across(profile, App.Vector(300, 0, 0), X), [])
        self.assertEqual(self.faces_across(profile, App.Vector(400, 100, 0), Y), [])

    def test_an_asymmetric_section_keeps_its_orientation(self):
        for name, curves, end, ahead in (
            ("line arc line", BEND, App.Vector(400, 300, 0), Y),
            ("s shape", S_SHAPE, App.Vector(650, 250, 0), X),
        ):
            for kwargs in ({}, {"rotation": 30.0, "offset_x": 15.0, "offset_y": -7.0, "mirror_h": True}):
                with self.subTest(path=name, **kwargs):
                    profile = self.make(self.sketch(curves), ANGLE, **kwargs)
                    at_a = self.section_at(profile, end, ahead, Z)
                    self.assertEqual(self.section_at(profile, App.Vector(), X, Z), at_a)
                    self.assertEqual(len(profile.Shape.Solids), 1)
                    self.assertTrue(profile.Shape.isValid())

    def test_a_wire_in_space_turns_the_section_about_each_arc(self):
        # Along X, a turn to Y in the XY plane, a turn to Z in the YZ plane.
        wire = [
            Part.makeLine(App.Vector(0, 0, 0), App.Vector(200, 0, 0)),
            Part.makeCircle(100, App.Vector(200, 100, 0), Z, 270, 360),
            Part.makeLine(App.Vector(300, 100, 0), App.Vector(300, 200, 0)),
            Part.Arc(
                App.Vector(300, 200, 0),
                App.Vector(300, 200 + 80 * math.sin(math.pi / 4), 80 - 80 * math.cos(math.pi / 4)),
                App.Vector(300, 280, 80),
            ).toShape(),
            Part.makeLine(App.Vector(300, 280, 80), App.Vector(300, 280, 230)),
        ]
        profile = self.make(self.path(wire), TUBE)
        self.assert_one_solid(profile, 200 + 100 * HALF_PI + 100 + 80 * HALF_PI + 150)
        profile = self.make(self.path(wire), ANGLE, offset_x=10.0)
        # Up at the start (Z) looks back (-Y) once the path goes up.
        self.assertEqual(
            self.section_at(profile, App.Vector(), X, Z),
            self.section_at(profile, App.Vector(300, 280, 230), Z, -Y),
        )

    def test_every_section_family_follows_a_chain(self):
        sketch = self.sketch(S_SHAPE)
        for family, size in (("Pipe", None), ("Round Bar", None), ("IPE", "100"), ("V-Slot", "20x20"), ("UPN", None)):
            if size is None:
                size = profile_factory.find_profiles(family=family)[0]["size"]
            with self.subTest(family=family):
                profile = self.make(sketch, {"family": family, "size": size})
                self.assertTrue(profile.Shape.isValid())
                self.assertEqual(len(profile.Shape.Solids), 1)
                section = {"family": family, "size": size}
                self.assertAlmostEqual(profile.Shape.Volume / (self.area(section) * profile.Length.Value), 1, places=5)

    def test_the_sense_of_the_edges_does_not_change_the_solid(self):
        expected = None
        for flips in itertools.product((False, True), repeat=3):
            edges = [curve.toShape() for curve in BEND]
            path = self.doc.addObject("Part::Feature", "Loose")
            path.Shape = Part.Compound([flipped(edge) if flip else edge for edge, flip in zip(edges, flips)])
            with self.subTest(flips=flips):
                profile = self.make(path, ANGLE, offset_x=12.0, rotation=20.0)
                corners = sorted(tuple(round(c, 4) + 0.0 for c in v.Point) for v in profile.Shape.Vertexes)
                expected = expected or corners
                self.assertEqual(corners, expected)


class TestChainLength(ChainCase):
    def test_a_section_off_the_path_is_cut_on_its_centroid_axis(self):
        # Outward of the first turn is inward of the second one.
        profile = self.make(self.sketch(S_SHAPE), offset_x=20.0)
        radii = profile.BendRadii
        self.assertAlmostEqual(sum(radii), 250, places=6)
        self.assertAlmostEqual(abs(radii[0] - 150), 20, places=6)
        self.assert_one_solid(profile, 300 + 100 + sum(radii) * HALF_PI)

    def test_offsets_add_to_the_two_straight_ends(self):
        profile = self.make(self.sketch(BEND), offset_x=20.0)
        radius = profile.BendRadii[0]
        profile.OffsetA, profile.OffsetB = 50.0, -30.0
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assert_one_solid(profile, 500 + radius * HALF_PI + 20)
        self.assertEqual(len(self.faces_across(profile, App.Vector(400, 350, 0), Y)), 1)
        self.assertEqual(len(self.faces_across(profile, App.Vector(30, 0, 0), X)), 1)
        self.assertEqual([round(angle, 6) for angle in profile.BendAngles], [90])

    def test_offsets_at_a_bent_end_go_along_the_arc(self):
        # Ends (0, 0), straight, and (400, 100), the end of the arc: end A.
        profile = self.make(self.sketch(BEND[:2]))
        profile.OffsetA, profile.OffsetB = 25.0, 10.0
        self.doc.recompute()
        self.assert_one_solid(profile, 300 + 100 * HALF_PI + 35)
        self.assertAlmostEqual(profile.BendAngles[0], 90 + math.degrees(0.25), places=6)
        turned = App.Vector(300 + 100 * math.cos(0.25), 100 + 100 * math.sin(0.25), 0)
        ahead = App.Vector(-math.sin(0.25), math.cos(0.25), 0)
        self.assertEqual(len(self.faces_across(profile, turned, ahead)), 1)

    def test_impossible_offsets_are_refused(self):
        profile = self.make(self.sketch(BEND[:2]))
        before = (profile.Length.Value, profile.ApproxWeight, profile.BendAngles, profile.Shape.Volume)
        for offset_a, offset_b, cause in (
            (-100 * HALF_PI, 0, "OffsetA (-157.08 mm) takes off all"),
            (0, -300, "OffsetB (-300 mm) takes off all"),
            (0, -900, "OffsetB (-900 mm) takes off all"),
            (100 * 3 * HALF_PI + 1, 0, "leaves a bend of more than 360 degrees"),
        ):
            with self.subTest(offset_a=offset_a, offset_b=offset_b):
                profile.OffsetA, profile.OffsetB = offset_a, offset_b
                self.doc.recompute()
                self.assertIn("Invalid", profile.State)
                self.assertIn(profile.Label, profile.getStatusString())
                self.assertIn(cause, profile.getStatusString())
                after = (profile.Length.Value, profile.ApproxWeight, profile.BendAngles, profile.Shape.Volume)
                self.assertEqual(after, before)
        profile.OffsetA, profile.OffsetB = 0, -299
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assertAlmostEqual(profile.Length.Value, 1 + 100 * HALF_PI, places=4)

    def test_markers_sit_at_the_real_ends(self):
        for curves in (BEND, BEND[:2]):
            with self.subTest(edges=len(curves)):
                profile = self.make(self.sketch(curves), offset_x=20.0)
                profile.OffsetA, profile.OffsetB = 50.0, 30.0
                self.doc.recompute()
                if len(curves) == 3:
                    end_a = App.Vector(400, 350, 0)
                else:
                    angle = 50 / profile.BendRadii[0]
                    end_a = App.Vector(300 + 100 * math.cos(angle), 100 + 100 * math.sin(angle), 0)
                provider = profile.ViewObject.Proxy
                points = provider.dir_coords.point
                for value, expected in (
                    (provider.p1_tr.translation.getValue(), end_a),
                    (provider.p2_tr.translation.getValue(), App.Vector(-30, 0, 0)),
                    (points[0], end_a),
                    (points[points.getNum() - 1], App.Vector(-30, 0, 0)),
                ):
                    local = profile.Placement.inverse().multVec(expected)
                    for index in range(3):
                        self.assertAlmostEqual(float(value[index]), local[index], places=3)


class TestClosedChain(ChainCase):
    LENGTH = 2 * 400 + 2 * 200 + 50 * 4 * HALF_PI

    def test_a_frame_is_one_piece_with_its_joint_in_the_middle_of_a_longest_straight(self):
        profile = self.make(self.sketch(FRAME))
        self.assert_one_solid(profile, self.LENGTH, shells=2)
        self.assertEqual(len(profile.Target[1]), 8)
        self.assertEqual([round(radius, 6) for radius in profile.BendRadii], [50] * 4)
        joint = profile.Placement.Base
        self.assertAlmostEqual(joint.x, 250, places=6)
        self.assertIn(round(joint.y, 6), (0, 300))
        # Shortened at both ends, the ends face each other across the joint.
        profile.OffsetA = profile.OffsetB = -2.0
        self.doc.recompute()
        self.assert_one_solid(profile, self.LENGTH - 4)
        for x in (248, 252):
            self.assertEqual(len(self.faces_across(profile, App.Vector(x, joint.y, 0), X)), 1)

    def test_the_longest_straight_alone_has_the_joint(self):
        # 300 x 500: the longest straights are the sides; the right one has the greatest x.
        curves = (
            line(50, 0, 250, 0),
            arc(250, 50, 50, -90, 0),
            line(300, 50, 300, 450),
            arc(250, 450, 50, 0, 90),
            line(250, 500, 50, 500),
            arc(50, 450, 50, 90, 180),
            line(0, 450, 0, 50),
            arc(50, 50, 50, 180, 270),
        )
        profile = self.make(self.sketch(curves))
        self.assertLess((profile.Placement.Base - App.Vector(300, 250, 0)).Length, 1e-6)
        self.assertEqual(profile.Target[1][0], "Edge3")

    def test_an_arc_ring_is_one_piece(self):
        profile = self.make(self.sketch(RING))
        self.assert_one_solid(profile, 100 * 4 * HALF_PI, shells=2)
        self.assertEqual([round(angle, 6) for angle in profile.BendAngles], [180, 180])

    def test_ends_that_overlap_at_the_joint_are_refused(self):
        profile = self.make(self.sketch(FRAME))
        profile.OffsetA = 5.0
        self.doc.recompute()
        self.assertIn("Invalid", profile.State)
        self.assertIn("overlap at the joint", profile.getStatusString())
        # One end may go past the joint when the other one is as much shorter.
        profile.OffsetB = -5.0
        self.doc.recompute()
        self.assert_one_solid(profile, self.LENGTH, shells=2)

    def test_pre_extend_leaves_a_closed_piece_as_it_is(self):
        profile = self.make(self.sketch(FRAME), pre_extend=True)
        self.assertEqual((profile.OffsetA, profile.OffsetB), (0, 0))
        self.assert_one_solid(profile, self.LENGTH, shells=2)


class TestBendData(ChainCase):
    def test_every_bend_is_listed_from_end_a_to_end_b(self):
        profile = self.make(self.sketch(S_SHAPE))
        self.assertEqual([round(radius, 6) for radius in profile.BendRadii], [150, 100])
        self.assertEqual([round(angle, 6) for angle in profile.BendAngles], [90, 90])
        for name in ("BendRadii", "BendAngles"):
            self.assertEqual(profile.getGroupOfProperty(name), "Bend")
            self.assertIn("ReadOnly", profile.getEditorMode(name))
        for name in ("BendRadius", "BendAngle"):
            self.assertNotIn(name, profile.PropertiesList)

    def test_a_profile_on_one_edge_keeps_its_own_properties(self):
        sketch = self.sketch(BEND)
        straight, bent, _ = profile_factory.make_profile([(sketch, [])], **TUBE, one_piece=False)
        self.doc.recompute()
        for profile in (straight, bent):
            self.assertNotIn("BendRadii", profile.PropertiesList)
            self.assertNotIn("BendAngles", profile.PropertiesList)
            self.assertEqual((profile.MapPathParameter, profile.MapReversed), (1, False))
        self.assertNotIn("BendRadius", straight.PropertiesList)
        self.assertAlmostEqual(bent.BendRadius.Value, 100, places=6)
        self.assertAlmostEqual(bent.BendAngle.Value, 90, places=6)

    def test_a_chain_cut_down_to_one_edge_swaps_its_properties(self):
        sketch = self.sketch(BEND)
        profile = self.make(sketch)
        profile.Target = (sketch, ["Edge2"])
        profile.AttachmentSupport = [(sketch, "Edge2")]
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assertNotIn("BendRadii", profile.PropertiesList)
        self.assertAlmostEqual(profile.BendRadius.Value, 100, places=6)
        self.assertAlmostEqual(profile.Length.Value, 100 * HALF_PI, places=4)


class TestMakeProfileOption(ChainCase):
    def targets(self, profiles):
        return [tuple(profile.Target[1]) for profile in profiles]

    def test_one_piece_is_the_default_and_one_per_edge_the_option(self):
        sketch = self.sketch(BEND)
        self.assertEqual(
            self.targets(profile_factory.make_profile([(sketch, [])], **TUBE)), [("Edge3", "Edge2", "Edge1")]
        )
        welded = profile_factory.make_profile([(sketch, [])], **TUBE, one_piece=False)
        self.assertEqual(self.targets(welded), [("Edge1",), ("Edge2",), ("Edge3",)])
        self.doc.recompute()
        self.assertEqual([round(p.Length.Value, 3) for p in welded], [300, round(100 * HALF_PI, 3), 200])

    def test_pieces_come_in_the_order_of_their_first_edge(self):
        lone = line(-300, -300, -100, -300)
        sketch = self.sketch((lone, *BEND, line(-300, -400, -100, -400)))
        other = self.sketch(BEND)
        profiles = profile_factory.make_profile(
            [(sketch, ["Edge5", "Edge3", "Edge1", "Edge2", "Edge4"]), (other, [])], **TUBE
        )
        self.assertEqual(
            self.targets(profiles),
            [("Edge5",), ("Edge4", "Edge3", "Edge2"), ("Edge1",), ("Edge3", "Edge2", "Edge1")],
        )
        self.assertEqual([profile.Target[0] for profile in profiles], [sketch, sketch, sketch, other])

    def test_a_sharp_corner_goes_to_warnings(self):
        sketch = self.sketch((*BEND, line(400, 300, 100, 300)))
        warnings = []
        profiles = profile_factory.make_profile([(sketch, [])], **TUBE, warnings=warnings)
        self.assertEqual(self.targets(profiles), [("Edge3", "Edge2", "Edge1"), ("Edge4",)])
        self.assertEqual(
            warnings,
            [
                "Path: a bent piece ends at the sharp corner at (400, 300, 0), where Edge3, Edge4 meet: "
                "the path is separate pieces there."
            ],
        )
        warnings.clear()
        profile_factory.make_profile([(sketch, [])], **TUBE, warnings=warnings, one_piece=False)
        self.assertEqual(warnings, [])

    def test_straight_edges_are_as_before(self):
        """Preserved: no arc, no change, an edge given twice and a corner included."""
        sketch = self.sketch((line(0, 0, 100, 0), line(100, 0, 200, 0), line(200, 0, 200, 80)))
        warnings = []
        profiles = profile_factory.make_profile(
            [(sketch, ["Edge3", "Edge1", "Edge2", "Edge1"])], **TUBE, warnings=warnings
        )
        self.assertEqual(self.targets(profiles), [("Edge3",), ("Edge1",), ("Edge2",), ("Edge1",)])
        self.assertEqual(warnings, [])
        self.assertEqual([profile.MapReversed for profile in profiles], [False] * 4)

    def test_an_edge_of_a_bent_piece_given_twice_is_one_edge(self):
        sketch = self.sketch(BEND)
        profiles = profile_factory.make_profile([(sketch, ["Edge1", "Edge2", "Edge1", "Edge3"])], **TUBE)
        self.assertEqual(self.targets(profiles), [("Edge3", "Edge2", "Edge1")])


class TestChainAfterEdits(ChainCase):
    def assert_broken(self, profile):
        self.assertIn("Invalid", profile.State)
        self.assertIn(profile.Label, profile.getStatusString())

    def test_moved_geometry_updates_the_piece(self):
        sketch = self.sketch(BEND)
        for constraint in (
            ("Coincident", 0, 1, -1, 1),
            ("Horizontal", 0),
            ("Tangent", 0, 2, 1, 1),
            ("Tangent", 1, 2, 2, 1),
            ("Vertical", 2),
            ("Distance", 0, 300),
            ("Radius", 1, 100),
            ("Distance", 2, 200),
        ):
            sketch.addConstraint(Sketcher.Constraint(*constraint))
        self.doc.recompute()
        profile = self.make(sketch)
        self.assert_one_solid(profile, BEND_LENGTH)
        # 100 more of straight, a radius of 150 and 50 less of the other straight.
        for datum, value in ((5, 400), (6, 150), (7, 150)):
            sketch.setDatum(datum, value)
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assert_one_solid(profile, 400 + 150 * HALF_PI + 150)
        self.assertEqual([round(radius, 6) for radius in profile.BendRadii], [150])
        self.assertEqual(len(self.faces_across(profile, App.Vector(550, 300, 0), Y)), 1)

    def test_a_joint_no_longer_tangent_is_an_error(self):
        sketch = self.sketch(BEND)
        profile = self.make(sketch)
        volume = profile.Shape.Volume
        sketch.moveGeometry(2, 2, App.Vector(450, 300, 0))
        self.doc.recompute()
        self.assert_broken(profile)
        self.assertIn("tangent", profile.getStatusString())
        self.assertAlmostEqual(profile.Shape.Volume, volume, places=4)
        sketch.moveGeometry(2, 2, App.Vector(400, 300, 0))
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assert_one_solid(profile, BEND_LENGTH)

    def test_a_deleted_edge_is_an_error(self):
        for index in range(3):
            with self.subTest(deleted=f"Edge{index + 1}"):
                sketch = self.sketch(BEND)
                profile = self.make(sketch)
                volume = profile.Shape.Volume
                sketch.delGeometry(index)
                self.doc.recompute()
                self.assert_broken(profile)
                self.assertAlmostEqual(profile.Shape.Volume, volume, places=4)

    def test_a_deleted_sketch_is_an_error(self):
        sketch = self.sketch(BEND)
        profile = self.make(sketch)
        self.doc.removeObject(sketch.Name)
        profile.touch()
        self.doc.recompute()
        self.assert_broken(profile)

    def test_an_opened_frame_is_an_error(self):
        sketch = self.sketch(FRAME)
        profile = self.make(sketch)
        sketch.delGeometry(3)
        self.doc.recompute()
        self.assert_broken(profile)

    def test_save_and_reopen(self):
        curves = {"bend": BEND, "frame": FRAME}
        made = {}
        for name, path in curves.items():
            profile = self.make(self.sketch(path))
            made[profile.Name] = (profile.Length.Value, profile.BendRadii, profile.BendAngles, tuple(profile.Target[1]))
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        file = os.path.join(folder, "chain.FCStd")
        self.doc.saveAs(file)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(file)
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        for recompute in (False, True):
            if recompute:
                for obj in self.doc.Objects:
                    obj.touch()
                self.doc.recompute()
            for obj_name, (length, radii, angles, names) in made.items():
                with self.subTest(profile=obj_name, recompute=recompute):
                    obj = self.doc.getObject(obj_name)
                    self.assertEqual(obj.getStatusString(), "Valid")
                    self.assertAlmostEqual(obj.Length.Value, length, places=6)
                    for values, expected in ((obj.BendRadii, radii), (obj.BendAngles, angles)):
                        self.assertEqual([round(v, 6) for v in values], [round(v, 6) for v in expected])
                    self.assertEqual(tuple(obj.Target[1]), names)
                    self.assertEqual(len(obj.Shape.Solids), 1)

    def test_undo_and_redo(self):
        sketch = self.sketch(BEND)
        self.doc.UndoMode = 1
        self.doc.openTransaction("make")
        profile = self.make(sketch)
        self.doc.commitTransaction()
        name = profile.Name
        self.doc.openTransaction("offset")
        profile.OffsetA = 40.0
        self.doc.recompute()
        self.doc.commitTransaction()
        self.doc.undo()
        self.doc.recompute()
        self.assert_one_solid(profile, BEND_LENGTH)
        self.doc.undo()
        self.assertIsNone(self.doc.getObject(name))
        self.doc.redo()
        self.doc.redo()
        self.doc.recompute()
        profile = self.doc.getObject(name)
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assert_one_solid(profile, BEND_LENGTH + 40)


class TestToolsRefuseAChain(ChainCase):
    """Tools that follow one path edge refuse a chain, with one message, before they make anything (L16)."""

    def setUp(self):
        super().setUp()
        self.chain = self.make(self.sketch(BEND))
        self.message = f"{self.chain.Label} {REFUSED}"
        post = self.sketch((line(100, -200, 100, 200),))
        self.post = self.make(post)

    def face_across_x(self, piece, x):
        """Name of the flat face of ``piece`` looking along X at ``x``."""
        return next(
            f"Face{index}"
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane)
            and abs(face.normalAt(0, 0).x) > 0.99
            and abs(face.CenterOfMass.x - x) < 1e-4
        )

    def top_face(self, piece):
        return next(
            f"Face{index}"
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane) and abs(face.CenterOfMass.z - 20) < 1e-4
        )

    def test_factories_make_nothing(self):
        chain, post = self.chain, self.post
        post_face = self.face_across_x(post, 80)
        chain_face = self.face_across_x(chain, 0)
        cuts = {
            "miter body": lambda: create_end_miter_tool.make_end_miter_profile(chain, [post]),
            "miter boundary": lambda: create_end_miter_tool.make_end_miter_profile(post, [chain]),
            "miter boundary face": lambda: create_end_miter_tool.make_end_miter_profile(post, [(chain, "")]),
            "extend body": lambda: create_extend_cut_tool.make_extend_cut_profile(chain, (post, post_face)),
            "extend target": lambda: create_extend_cut_tool.make_extend_cut_profile(post, (chain, chain_face)),
            "notch body": lambda: create_notch_tool.make_notch_profile(chain, post),
            "notch target": lambda: create_notch_tool.make_notch_profile(post, chain),
            "drill": lambda: drill_hole.make_drill_hole((chain, self.top_face(chain)), "Vertex1"),
        }
        before = [obj.Name for obj in self.doc.Objects]
        for name, call in cuts.items():
            with self.subTest(tool=name):
                with self.assertRaises(ValueError) as caught:
                    call()
                self.assertEqual(str(caught.exception), self.message)
                self.assertEqual([obj.Name for obj in self.doc.Objects], before)

    def assert_recompute_refuses(self, obj):
        self.doc.recompute()
        self.assertIn("Invalid", obj.State)
        self.assertIn(self.message, obj.getStatusString())

    def test_cuts_of_a_profile_that_becomes_a_chain_fail_their_recompute(self):
        """A trim or a hole made on one edge, whose profile then gets more: its recompute refuses, uncut or not."""
        sketch = self.chain.Target[0]
        (straight,) = profile_factory.make_profile([(sketch, ["Edge1"])], **TUBE)
        self.doc.recompute()
        trims = [
            create_notch_tool.make_notch_profile(straight, self.post),
            create_notch_tool.make_notch_profile(self.post, straight),
            create_end_miter_tool.make_end_miter_profile(straight, [self.post]),
            create_extend_cut_tool.make_extend_cut_profile(straight, (self.post, self.face_across_x(self.post, 80))),
        ]
        top = self.top_face(straight)
        face = straight.Shape.getElement(top)
        vertex = next(
            f"Vertex{index}"
            for index, vertex in enumerate(straight.Shape.Vertexes, 1)
            if vertex.isSame(face.Vertexes[0])
        )
        hole = drill_hole.make_drill_hole((straight, top), vertex)
        cutout = create_extruded_cutout_tool.make_extruded_cutout(self.sketch(()), (straight, [top]))
        self.message = f"{straight.Label} {REFUSED}"
        straight.Target = (sketch, ["Edge3", "Edge2", "Edge1"])
        straight.AttachmentSupport = [(sketch, "Edge3")]
        for obj in (*trims, hole, cutout):
            with self.subTest(piece=obj.Label):
                self.assert_recompute_refuses(obj)

    def test_folded_bar_and_between_faces(self):
        with self.assertRaises(folded_chain.ChainError) as caught:
            folded_chain.build_chain([self.chain, self.post])
        self.assertEqual(str(caught.exception), self.message)
        self.assertEqual(profile_pattern.between_faces_problem(self.chain, Z), self.message)
        with self.assertRaises(ValueError) as caught:
            profile_pattern.offset_axes(self.chain)
        self.assertEqual(str(caught.exception), self.message)

    def test_panels_say_it(self):
        panel = create_extend_cut_tool.ExtendCutTaskPanel()
        self.addCleanup(panel.reject)
        self.assertEqual(panel._add_profile(self.chain), [self.message])
        self.assertEqual(panel._set_target(self.chain, (self.face_across_x(self.chain, 0),)), [self.message])
        self.assertEqual((panel.profiles, panel.target), ([], None))

    def test_the_end_miter_panel_says_it(self):
        panel = create_end_miter_tool.EndMiterTaskPanel()
        self.addCleanup(panel.reject)
        panel.members = [self.chain, self.post]
        usable, joints, _, errors = panel.analysis()
        self.assertEqual((usable, joints, errors), ([self.post], [], [self.message]))

    def test_describe_tells_the_piece_without_one_axis(self):
        data = describe(self.chain)
        self.assertEqual((data["type"], data["family"], data["size"]), ("Profile", "Square Hollow", "40x3.0"))
        self.assertAlmostEqual(data["length"], BEND_LENGTH, places=4)
        self.assertEqual(data["reason"], self.message)
        self.assertEqual([data[key] for key in ("axes", "start", "end", "path")], [None] * 4)
        self.assertEqual((data["ends"], data["unresolved_treatments"]), ({"A": [], "B": []}, []))
        for side, expected in (("min", (0, -20, -20)), ("max", (420, 300, 20))):
            for value, limit in zip(data["bound_box"][side], expected):
                self.assertAlmostEqual(value, limit, places=3)
        face = describe(self.chain, "Face1")["subelement"]
        self.assertEqual(face["owner"]["name"], self.chain.Name)
        self.assertEqual([face[key] for key in ("nearest_end", "role", "end", "side", "layer", "wall")], [None] * 6)
        self.assertEqual(face["reason"], self.message)
        edge = describe(self.chain, "Edge1")["subelement"]
        self.assertEqual((edge["faces"], edge["end"], edge["sides"], edge["walls"]), ([], None, [], []))
        self.assertEqual(edge["reason"], self.message)


if __name__ == "__main__":
    unittest.main()
