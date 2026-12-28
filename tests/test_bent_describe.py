"""describe() on a bent piece: its faces, edges and vertices told in the straight or bend they are in, and where its holes
and cutouts are along it (curved profiles T7e: S9, S4). Values worked out by hand, or those of a straight bar."""

import json
import math
import unittest
from unittest import mock

import FreeCAD as App
import Part
from test_bent_bevels import MITER, SHARP, TILTS
from test_bent_cut_list import PIPE
from test_bent_cutouts import BentCutoutCase, bend_mark, mark
from test_bent_holes import PAST, STEPS, X, Y, Z, on_bend
from test_profile_chain import ANGLE, FRAME, REASON, RING, TEARDROP, TUBE

from freecad.maxproframe import describe as describe_module
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.describe import describe

QUARTER = 50 * math.pi
LENGTH = 300 + QUARTER
ROLE = ("role", "end", "side", "layer", "wall")
A_LEG, BEND, B_LEG = ({"index": i, "kind": kind} for i, kind in enumerate(("straight", "bend", "straight")))
OPPOSITE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}


def leg_a(right, up, y=200):
    """The point of the leg of STEPS along Y, to its end A, that is at (right, up) in the section."""
    return App.Vector(200 + right, y, up)


def leg_b(right, up, x=50):
    return App.Vector(x, -right, up)


def bend(right, up, degrees=45):
    return App.Vector(*on_bend(degrees, 100 + right, up))


class BentDescribeCase(BentCutoutCase):
    def describe(self, obj, sub=None):
        """describe(), checked to be JSON data that leaves the document as it was."""

        def state():
            return [(it.Name, sorted(it.State)) for it in self.doc.Objects], self.doc.UndoCount

        before = state()
        data = describe(obj, sub)
        self.assertEqual(state(), before)
        self.assertEqual(json.loads(json.dumps(data)), data)
        return data

    def told(self, piece, sub):
        return self.describe(piece, sub)["subelement"]

    def at(self, piece, point, way):
        """The name of the face of ``piece``, flat or curved, that goes through ``point`` looking along ``way``."""
        for index, face in enumerate(piece.Shape.Faces, 1):
            if face.distToShape(Part.Vertex(point))[0] < 1e-6:
                normal = face.normalAt(*face.Surface.parameter(point))
                if (normal - way).Length < 1e-5:
                    return f"Face{index}"
        self.fail(f"no face at {tuple(point)} along {tuple(way)}")

    def edge_at(self, piece, *points):
        """The name of the edge of ``piece`` through ``points``."""
        points = [Part.Vertex(App.Vector(*point)) for point in points]
        names = [
            f"Edge{index}"
            for index, edge in enumerate(piece.Shape.Edges, 1)
            if all(edge.distToShape(point)[0] < 1e-6 for point in points)
        ]
        self.assertEqual(len(names), 1)
        return names[0]

    def assert_role(self, face, *expected):
        self.assertEqual(tuple(face[key] for key in ROLE), expected, face)

    def assert_place(self, item, run, distance, places=4):
        self.assertEqual(item["run"], run, item)
        if distance is None:
            self.assertIsNone(item["distance"], item)
        else:
            self.assertAlmostEqual(item["distance"], distance, places)

    def assert_untold(self, told, reason):
        self.assert_role(told, *[None] * 5)
        self.assert_place(told, None, None)
        self.assertIsNone(told["nearest_end"])
        self.assertIn(reason, told["reason"])

    def cut_to(self, piece, point, normal):
        """``piece`` cut to a wall at ``point`` square to ``normal``."""
        wall = self.doc.addObject("Part::Feature", "Wall")
        plane = Part.makePlane(300, 300, App.Vector(), App.Vector(*normal))
        plane.translate(App.Vector(*point) - plane.CenterOfMass)
        wall.Shape = plane
        trim = make_extend_cut_profile(piece, (wall, "Face1"))
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        return trim


class TestSides(BentDescribeCase):
    def test_every_side_of_a_tube_in_every_run(self):
        """Its right looks out of the bend and its top up. The outer and inner sides of the bend are curved."""
        for name, turn in TILTS.items():
            place = App.Placement(App.Vector(30, -20, 50), turn)
            piece = self.bent(STEPS, SHARP, place)
            half = math.sqrt(0.5)
            # The top looks up, or toward +Y when it is level, and end A is that of the greatest x: with one of them the
            # other way the right looks to the center of the bend.
            over = [round(turn.multVec(Z)[i], 6) for i in (2, 1, 0)] < [0, 0, 0]
            back = turn.multVec(App.Vector(200, 300, 0)).x < 0
            for leg, right, run, distance in (
                (leg_a, X, A_LEG, 100),
                (bend, App.Vector(half, -half, 0), BEND, 200 + QUARTER / 2),
                (leg_b, -Y, B_LEG, 250 + QUARTER),
            ):
                if back:
                    run, distance = {**run, "index": 2 - run["index"]}, LENGTH - distance
                for side, across, up in (("right", 1, 0), ("left", -1, 0), ("top", 0, 1), ("bottom", 0, -1)):
                    way = turn.multVec(right * across + Z * up)
                    outer = self.at(piece, place.multVec(leg(20 * across, 20 * up)), way)
                    inner = self.at(piece, place.multVec(leg(17 * across, 17 * up)), -way)
                    wall = OPPOSITE[side] if (over if up else over != back) else side
                    with self.subTest(name, run=run, side=side):
                        for sub, looks, layer in ((outer, wall, "outer"), (inner, OPPOSITE[wall], "inner")):
                            face = self.told(piece, sub)
                            self.assert_role(face, "side", None, looks, layer, wall)
                            self.assert_place(face, run, distance)
                            self.assertEqual(face["nearest_end"], "A" if distance < LENGTH / 2 else "B")
                            self.assertNotIn("reason", face)
                            self.assertEqual(face["owner"], {"name": piece.Name, "label": piece.Label})

    def test_every_face_as_on_a_straight_bar(self):
        """A straight bar drawn over the leg along X: each of its faces, rounded ones too, carried along the path."""
        for section in (TUBE, ANGLE, PIPE):
            bar, piece = self.straight(400, section), self.bent(STEPS, section)
            sides = 0
            for index, face in enumerate(bar.Shape.Faces, 1):
                expected = self.told(bar, f"Face{index}")
                if expected["role"] == "end":
                    continue
                sides += 1
                u, v = face.ParameterRange[:2], face.ParameterRange[2:]
                point = face.valueAt(sum(u) / 2, sum(v) / 2)
                normal = face.normalAt(sum(u) / 2, sum(v) / 2)
                for run, turn, move in ((B_LEG, 0, 50), (BEND, 45, 100), (A_LEG, 90, 100)):
                    with self.subTest(section["family"], face=index, run=run):
                        frame = App.Rotation(Z, turn)
                        around = App.Vector(100, 100, 0)
                        there = frame.multVec(App.Vector(move, point.y, point.z) - around) + around
                        if run is A_LEG:
                            there.y += 50
                        told = self.told(piece, self.at(piece, there, frame.multVec(normal)))
                        self.assert_role(told, *(expected[key] for key in ROLE))
                        self.assertEqual(told.get("reason"), expected.get("reason"))
                        self.assertEqual(told["run"], run)
            self.assertEqual(sides, {"Square Hollow": 16, "Unequal Leg Angles": 6}.get(section["family"], sides))
            self.assertGreaterEqual(sides, 2)

    def test_a_path_with_rounded_coordinates(self):
        """Its section is a hair out of square to its runs: each face and each corner is told as on the exact path."""
        place = App.Placement(App.Vector(30, -20, 50), TILTS["skew"])
        exact = self.bent(STEPS, TUBE, place)
        points = [(0, 0, 0), (100, 0, 0), on_bend(45, z=0), (200, 100, 0), (200, 300, 0)]
        points = [App.Vector(*(round(value, 4) for value in place.multVec(App.Vector(*it)))) for it in points]
        edges = [Part.makeLine(*points[:2]), Part.Arc(*points[1:4]).toShape(), Part.makeLine(*points[3:])]
        path = self.doc.addObject("Part::Feature", "Rounded")
        path.Shape = Part.Compound(edges)
        rounded = self.make(path, TUBE)
        for kind, elements in (("Face", exact.Shape.Faces), ("Vertex", exact.Shape.Vertexes)):
            self.assertEqual(len(getattr(rounded.Shape, kind + ("s" if kind == "Face" else "es"))), len(elements))
            for index in range(1, len(elements) + 1):
                one, other = (self.told(piece, f"{kind}{index}") for piece in (exact, rounded))
                with self.subTest(one["sub"]):
                    for key in ("role", "end", "side", "layer", "wall", "sides", "walls", "nearest_end", "run"):
                        self.assertEqual(one.get(key), other.get(key), key)
                    self.assertAlmostEqual(one["distance"], other["distance"], 2)

    def test_one_arc_and_offsets(self):
        """OffsetA and OffsetB make it longer: the distance is from where it is made."""
        piece = self.bent([(300, 90, 0)])
        run = {"index": 0, "kind": "bend"}
        for degrees in (0, 10):
            piece.OffsetA = 300 * math.radians(degrees)
            piece.OffsetB = 600 * math.radians(degrees)
            self.doc.recompute()
            total = 300 * math.radians(90 + 3 * degrees)
            point = App.Vector(300 * math.sin(math.pi / 4), 300 - 300 * math.cos(math.pi / 4), 20)
            face = self.told(piece, self.at(piece, point, Z))
            self.assert_role(face, "side", None, "top", "outer", "top")
            self.assert_place(face, run, total / 2)
            corner = self.told(piece, self.vertex_at(piece, self.turned(90 + degrees, 320)))
            self.assertEqual((corner["end"], corner["nearest_end"], corner["run"]), ("A", "A", run))
            self.assert_place(corner, run, 0)
            corner = self.told(piece, self.vertex_at(piece, self.turned(-2 * degrees, 320)))
            self.assertEqual((corner["end"], corner["nearest_end"]), ("B", "B"))
            self.assert_place(corner, run, total)

    def turned(self, degrees, radius):
        angle = math.radians(degrees)
        return radius * math.sin(angle), 300 - radius * math.cos(angle), 20

    def test_a_face_over_several_runs(self):
        """The values that are the same in all of them, and no one run."""
        for profile, corner in (
            (self.bent(STEPS), (200, 100)),
            (self.make(self.sketch(FRAME), SHARP), (450, 0)),
        ):
            # A hole at a joint whose shape is made that of the profile again, its faces joined.
            vertex = (corner[0] + 20 * (corner[1] == 100), corner[1] - 20 * (corner[1] == 0), 20)
            on = (200, 200, 20) if corner[1] else (250, 0, 20)
            piece = self.drill(profile, on, vertex)
            piece.Shape = profile.Shape.removeSplitter()
            piece.purgeTouched()  # As a recompute leaves it.
            top = next(i for i, face in enumerate(piece.Shape.Faces, 1) if face.BoundBox.ZMin > 20 - 1e-6)
            self.assertLess(len(piece.Shape.Faces), len(profile.Shape.Faces))
            face = describe(piece, f"Face{top}")["subelement"]
            self.assert_role(face, "side", None, "top", "outer", "top")
            self.assert_place(face, None, None)
            self.assertIsNone(face["nearest_end"])
            self.assertIn("several", face["reason"])

    def test_closed_pieces_have_no_ends(self):
        frame = self.make(self.sketch(FRAME), SHARP)
        half = self.told(frame, self.at(frame, App.Vector(150, 300, 20), Z))
        other = self.told(frame, self.at(frame, App.Vector(350, 300, 20), Z))
        self.assertEqual({half["run"]["index"], other["run"]["index"]}, {0, 8})
        self.assertAlmostEqual(half["distance"] + other["distance"], frame.Length.Value, 4)
        ring = self.make(self.sketch(RING), SHARP)
        for piece in (frame, ring):
            for index in range(1, len(piece.Shape.Faces) + 1):
                face = self.told(piece, f"Face{index}")
                self.assertEqual((face["role"], face["end"], face["nearest_end"]), ("side", None, None))
                self.assertTrue(face["wall"])


class TestEnds(BentDescribeCase):
    def assert_end(self, piece, point, way, end, run, distance):
        face = self.told(piece, self.at(piece, App.Vector(*point), App.Vector(*way).normalize()))
        self.assert_role(face, "end", end, None, None, None)
        self.assertEqual(face["nearest_end"], end)
        self.assert_place(face, run, distance)
        self.assertNotIn("reason", face)

    def test_plain_ends(self):
        for section in (SHARP, PIPE):
            piece = self.bent(STEPS, section)
            self.assert_end(piece, (219, 300, 0), Y, "A", A_LEG, 0)
            self.assert_end(piece, (0, 19, 0), -X, "B", B_LEG, LENGTH)

    def test_beveled_mitered_and_cut_ends(self):
        """Distances are those of the piece before its ends are cut: longer or shorter they may be past them."""
        for section in (SHARP, PIPE):
            with self.subTest(section["family"]):
                beveled = self.bent(STEPS, section)
                beveled.BevelACutY = 45
                self.doc.recompute()
                (cut,) = (f for f in beveled.Shape.Faces if abs(f.normalAt(0, 0).dot(Y)) < 0.9 and f.CenterOfMass.y > 290
                          and isinstance(f.Surface, Part.Plane) and abs(f.normalAt(0, 0).dot(Y)) > 0.1)  # fmt: skip
                self.assert_end(beveled, cut.Vertexes[0].Point, cut.normalAt(0, 0), "A", A_LEG, 0)
                self.assert_end(beveled, (0, 19, 0), -X, "B", B_LEG, LENGTH)
                post = self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), section)
                mitered = self.miter(self.bent(STEPS, section), post)
                self.assert_end(mitered, (181, 319, 0), (1, 1, 0), "A", A_LEG, 0)
                for y in (350, 220):
                    trim = self.cut_to(self.bent(STEPS, section), (200, y, 0), (0, 1, 0))
                    self.assert_end(trim, (219, y, 0), Y, "A", A_LEG, 300 - y)
                    self.assert_end(trim, (0, 19, 0), -X, "B", B_LEG, LENGTH)

    def test_nearest_end_goes_by_the_ends_there_are(self):
        """As on a straight piece: with its leg to end A cut short, or longer, the middle is another place."""
        piece = self.bent([400, (100, 90, 0), 400])  # 957 long; its bend is from 400 to 557.
        point = App.Vector(*on_bend(45, z=20)) + X * 300
        edge = self.vertex_at(piece, (400, -20, 20))
        self.assertEqual(self.told(piece, edge)["nearest_end"], "B")
        trim = self.cut_to(piece, (500, 200, 0), (0, 1, 0))
        self.assertEqual(self.told(trim, self.at(trim, point, Z))["nearest_end"], "A")
        trim = self.cut_to(piece, (500, 800, 0), (0, 1, 0))
        self.assertEqual(self.told(trim, self.at(trim, point, Z))["nearest_end"], "B")

    def test_both_ends_of_a_loop_at_its_corner(self):
        """The straights leave the corner at (0, 0) along (1, 1) and (-1, 1), square across each other,
        mitered into each other or mitered to meet."""
        for bevels in ({}, MITER, {name: -45.0 for name in MITER}):
            with self.subTest(bevels=bevels):
                piece = self.make(self.sketch(TEARDROP), SHARP)
                for name, value in bevels.items():
                    setattr(piece, name, value)
                self.doc.recompute()
                self.assertEqual(piece.getStatusString(), "Valid")
                found = {}
                for index, face in enumerate(piece.Shape.Faces, 1):
                    told = self.told(piece, f"Face{index}")
                    if told["role"] == "end":
                        found[told["end"]] = face, told
                    else:
                        self.assert_role(told, "side", None, told["side"], told["layer"], told["wall"])
                        self.assertTrue(told["side"] and told["layer"] and told["wall"] and told["run"], told)
                self.assertEqual(sorted(found), ["A", "B"])
                for end, (_, told) in found.items():
                    # Each one faces the corner from its own leg.
                    legs = {"A": 0, "B": 2}
                    self.assert_place(
                        told, {"index": legs[end], "kind": "straight"}, 0 if end == "A" else piece.ProfileLength
                    )
                    self.assertEqual(told["nearest_end"], end)
                ways = {end: face.normalAt(0, 0) for end, (face, _) in found.items()}
                meet = {None: 0, 45.0: 1, -45.0: -1}[bevels.get("BevelACutY")]
                self.assertAlmostEqual(ways["A"].dot(ways["B"]), meet, 5)
                for end, (face, _) in found.items():
                    # Around it, the faces of its leg: its sides start or end there.
                    around = [f for edge in face.Edges for f in piece.Shape.ancestorsOfType(edge, Part.Face)]
                    sides = [f.CenterOfMass.x for f in around if not f.isSame(face)]
                    self.assertTrue(all((x > 0) == (end == "A") for x in sides), sides)


class TestCuts(BentDescribeCase):
    def test_the_walls_of_a_slot_on_a_straight_run(self):
        """In the top wall of the leg to end A: 180 to 200 along Y and 195 to 205 along X."""
        piece = self.bent(STEPS)
        outline = [App.Vector(x, y, 20) for x, y in ((195, 180), (205, 180), (205, 200), (195, 200))]
        slot = self.make_cutout(piece, (200, 200, 20), self.drawn(outline))
        for point, way, side, distance in (
            ((205, 190, 18), -X, "left", 110),
            ((195, 190, 18), X, "right", 110),
            ((200, 200, 18), -Y, None, 100),
            ((200, 180, 18), Y, None, 120),
        ):
            with self.subTest(way=tuple(way)):
                face = self.told(slot, self.at(slot, App.Vector(*point), way))
                self.assert_role(face, "cut", None, side, None, "top")
                self.assert_place(face, A_LEG, distance)
        # The top face it is cut from, and the ends, are what they were.
        self.assert_role(
            self.told(slot, self.at(slot, App.Vector(190, 250, 20), Z)), "side", None, "top", "outer", "top"
        )
        self.assert_role(self.told(slot, self.at(slot, App.Vector(219, 300, 0), Y)), "end", "A", None, None, None)
        end_b = self.told(slot, self.at(slot, App.Vector(0, 19, 0), -X))
        self.assert_role(end_b, "end", "B", None, None, None)

    def test_the_walls_of_a_cutout_on_a_bend(self):
        """20 x 10 on the middle of the bend, turned with it: two walls look across it and two along it."""
        piece = self.bent(STEPS)
        turn, middle = App.Rotation(Z, 45), App.Vector(*on_bend(45, z=20))
        corners = ((-10, -5), (10, -5), (10, 5), (-10, 5))
        outline = [middle + turn.multVec(App.Vector(x, y, 0)) for x, y in corners]
        cutout = self.make_cutout(piece, middle, self.drawn(outline))
        for at, way, side, ahead in (
            ((0, 5), -Y, "right", 0),  # The left of the section looks to the center of the bend.
            ((0, -5), Y, "left", 0),
            ((-10, 0), X, None, 10),
            ((10, 0), -X, None, -10),
        ):
            with self.subTest(at=at):
                point = middle + turn.multVec(App.Vector(*at, -1.5))
                face = self.told(cutout, self.at(cutout, point, turn.multVec(way)))
                self.assert_role(face, "cut", None, side, None, "top")
                self.assert_place(face, BEND, 200 + QUARTER / 2 + 100 * math.atan(ahead / 100))

    def test_a_round_hole(self):
        piece = self.bent(STEPS)
        hole = self.drill(piece, on_bend(45, z=20), (100, -20, 20), 100 * math.radians(30), 20)
        (index,) = (i for i, f in enumerate(hole.Shape.Faces, 1) if isinstance(f.Surface, Part.Cylinder)
                    and abs(f.Surface.Axis.z) > 0.9 and abs(f.Surface.Radius - 5) < 1e-6)  # fmt: skip
        face = self.told(hole, f"Face{index}")
        self.assert_role(face, *[None] * 5)
        self.assertIn("curved face across the axis", face["reason"])
        self.assert_place(face, BEND, 200 + 100 * math.radians(60))
        self.assertEqual(face["nearest_end"], "B")


class TestEdgesAndVertices(BentDescribeCase):
    def test_an_edge_along_each_run(self):
        """That of the top and the outer side."""
        piece = self.bent(STEPS)
        for leg, run, distance in (
            (leg_a, A_LEG, 100),
            (bend, BEND, 200 + QUARTER / 2),
            (leg_b, B_LEG, 250 + QUARTER),
        ):
            with self.subTest(run=run):
                edge = self.told(piece, self.edge_at(piece, leg(20, 20)))
                self.assertEqual(
                    (edge["end"], edge["sides"], edge["walls"]), (None, ["right", "top"], ["right", "top"])
                )
                self.assertEqual([face["role"] for face in edge["faces"]], ["side", "side"])
                self.assertEqual({face["layer"] for face in edge["faces"]}, {"outer"})
                self.assert_place(edge, run, distance)
                self.assertNotIn("reason", edge)

    def test_an_edge_and_a_corner_at_an_end(self):
        piece = self.bent(STEPS)
        edge = self.told(piece, self.edge_at(piece, (200, 300, 20)))
        self.assertEqual((edge["end"], edge["sides"], edge["walls"], edge["nearest_end"]), ("A", ["top"], ["top"], "A"))
        self.assert_place(edge, A_LEG, 0)
        corner = self.told(piece, self.vertex_at(piece, (0, -20, 20)))
        self.assertEqual((corner["end"], corner["sides"], corner["nearest_end"]), ("B", ["right", "top"], "B"))
        self.assertEqual(len(corner["faces"]), 3)
        self.assert_place(corner, B_LEG, LENGTH)

    def test_where_two_runs_meet(self):
        """It is in both: at a distance, in no one run."""
        piece = self.bent(STEPS)
        for sub in (self.edge_at(piece, (200, 100, 20)), self.vertex_at(piece, (220, 100, 20))):
            told = self.told(piece, sub)
            self.assert_place(told, None, 200)
            self.assertEqual((told["end"], told["nearest_end"]), (None, "A"))
            self.assertIn("top", told["sides"])

    def test_through_a_path_and_in_a_moved_part(self):
        piece = self.bent(STEPS)
        part = self.doc.addObject("App::Part", "Assembly")
        part.addObjects([piece.Target[0], piece])
        part.Placement = App.Placement(App.Vector(1000, 50, 7), App.Rotation(Z, 30))
        self.doc.recompute()
        sub = self.at(piece, leg_a(0, 20), Z)
        direct, through = self.told(piece, sub), self.told(part, f"{piece.Name}.{sub}")
        self.assertEqual({**through, "sub": sub}, direct)
        self.assert_role(direct, "side", None, "top", "outer", "top")
        self.assert_place(direct, A_LEG, 100)
        vertex = self.told(part, f"{piece.Name}.{self.vertex_at(piece, (220, 300, 20))}")
        self.assertTrue(all(face["sub"].startswith(f"{piece.Name}.Face") for face in vertex["faces"]))


class TestHolesAndCutouts(BentDescribeCase):
    def test_a_hole_is_where_its_pattern_starts(self):
        piece = self.bent(STEPS)
        leg = self.drill(piece, (200, 200, 20), (220, 100, 20), 40, 12)
        pattern = {"AlongForwardCount": 2, "AlongForwardPitch": 15, "HoleAtPoint": False}
        bend_hole = self.drill(leg, on_bend(45, z=20), (100, -20, 20), 50, 20, **pattern)
        centered = self.drill(bend_hole, (50, 0, 20), (0, 20, 20), 10, CenterAlong=True, CenterAcross=True)
        holes = self.describe(centered)["holes"]
        self.assertEqual([hole["by"]["name"] for hole in holes], [leg.Name, bend_hole.Name, centered.Name])
        self.assertEqual([hole["count"] for hole in holes], [1, 2, 1])
        for hole, run, distance in zip(
            holes, (A_LEG, BEND, B_LEG), (160, 200 + QUARTER - 50, 250 + QUARTER - 10)
        ):  # A centered one is measured toward the end of the path, its end A.
            self.assert_place(hole, run, distance)
            self.assertEqual(list(hole), ["by", "face", "vertex", "diameter", "count", "cut_type", "run", "distance"])

    def test_a_hole_measured_from_a_corner_a_miter_moved(self):
        """From the corner of the mitered end, 20 past the path: 14 from it is 6 before end A."""
        piece = self.miter(self.bent(STEPS), self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP))
        hole = self.drill(piece, (200, 200, 20), (180, 320, 20), 14, 5, Diameter=4)
        self.assertEqual(hole.getStatusString(), "Valid")
        (told,) = self.describe(hole)["holes"]
        self.assert_place(told, A_LEG, -6)

    def test_a_cutout_is_where_its_sketch_is(self):
        piece = self.bent(STEPS)
        square = [App.Vector(x, y, 20) for x, y in ((195, 245), (205, 245), (205, 255), (195, 255))]
        first = self.make_cutout(piece, (200, 200, 20), self.drawn(square))
        self.pattern(first, forward=(2, 15))
        disk = self.doc.addObject("Sketcher::SketchObject", "Disk")
        disk.Placement.Base = App.Vector(*on_bend(30, z=20))
        disk.addGeometry(Part.Circle(App.Vector(), Z, 5), False)
        self.doc.recompute()
        second = self.make_cutout(first, on_bend(45, z=20), disk)
        third = self.make_cutout(second, (50, 0, 20), self.drawn(mark(20, 0), mark(200, 150, 90)))
        cutouts = self.describe(third)["cutouts"]
        self.assert_place(cutouts[0], A_LEG, 50)
        self.assert_place(cutouts[1], BEND, 200 + 100 * math.radians(60))
        self.assert_place(cutouts[2], None, None)  # In two runs.
        self.assertEqual(list(cutouts[0]), ["by", "type", "face", "sketch", "cut_type", "run", "distance"])
        self.assertEqual(self.describe(piece)["holes"], [])

    def test_a_hole_and_a_cutout_in_error(self):
        """Those under it are told; its own elements, of the shape it had, are not."""
        piece = self.bent(STEPS)
        good = self.drill(piece, (200, 200, 20), (220, 100, 20), 40, 12)
        bad = self.drill(good, (50, 0, 20), (0, -20, 20), 30, 20)
        sub = self.at(bad, leg_a(0, 20, 250), Z)
        bad.OffsetAlong = 130
        self.doc.recompute()
        self.assert_in_error(bad, PAST)
        data = self.describe(bad, sub)
        self.assert_place(data["holes"][0], A_LEG, 160)
        self.assert_place(data["holes"][1], None, None)
        self.assert_untold(data["subelement"], "error")
        cutout = self.make_cutout(piece, on_bend(45, z=20), self.drawn(bend_mark(45)))
        self.pattern(cutout, forward=(1, 300))
        self.assertIn("Invalid", cutout.State)
        data = self.describe(cutout)
        self.assert_place(data["cutouts"][0], None, None)
        self.assertEqual(data["reason"], REASON)


class TestNotRecomputed(BentDescribeCase):
    """The shape is that of the last recompute: nothing is told of it by what was changed since."""

    def assert_waits(self, piece, sub, changed, told=0):
        """Nothing is told of ``sub`` nor of the last hole or cutout of ``piece``; the ``told`` ones under it are."""
        data = self.describe(piece, sub)
        self.assert_untold(data["subelement"], f"{changed.Label} was changed and not recomputed")
        items = data["holes"] + data["cutouts"]
        self.assertEqual([item["distance"] is not None for item in items], [True] * told + [False])
        self.doc.recompute()
        data = self.describe(piece, sub)
        self.assertIsNotNone(data["subelement"]["distance"])
        self.assertTrue(all(item["distance"] is not None for item in data["holes"] + data["cutouts"]))

    def test_the_path_the_profile_and_the_hole(self):
        piece = self.bent(STEPS)
        hole = self.drill(piece, (200, 200, 20), (220, 100, 20), 40, 12)
        path, sub = piece.Target[0], self.at(hole, leg_a(0, 20, 250), Z)
        path.touch()
        self.assert_waits(hole, sub, path)
        piece.OffsetA = 10
        self.assert_waits(hole, sub, piece)
        hole.OffsetAlong = 50
        self.assert_waits(hole, sub, hole)

    def test_the_sketch_of_a_cutout(self):
        hole = self.drill(self.bent(STEPS), (200, 200, 20), (220, 100, 20), 40, 12)
        square = [App.Vector(x, y, 20) for x, y in ((195, 245), (205, 245), (205, 255), (195, 255))]
        sketch = self.drawn(square)
        cutout = self.make_cutout(hole, (200, 200, 20), sketch)
        sub = self.at(cutout, leg_a(0, 20, 200), Z)
        sketch.touch()
        self.assert_waits(cutout, sub, sketch, told=1)


class TestWithoutAnAnswer(BentDescribeCase):
    def test_without_its_path(self):
        piece = self.bent(STEPS)
        hole = self.drill(piece, (200, 200, 20), (220, 100, 20), 40, 12)
        self.doc.removeObject(piece.Target[0].Name)
        for obj in (piece, hole):
            data = self.describe(obj, "Face1")
            self.assertEqual(data["reason"], REASON)
            self.assert_untold(data["subelement"], "")
            edge = self.told(obj, "Edge1")
            self.assertEqual((edge["faces"], edge["end"], edge["sides"], edge["walls"]), ([], None, [], []))
            self.assertTrue(edge["reason"])
        self.assert_place(self.describe(hole)["holes"][0], None, None)

    def test_without_a_shape(self):
        piece = self.bent(STEPS)
        hole = self.drill(piece, (200, 200, 20), (220, 100, 20), 40, 12)
        piece.Shape = Part.Shape()
        hole.Shape = Part.Shape()
        self.assertIn("no shape yet", describe(piece)["reason"])
        data = describe(hole)
        self.assertIn("no shape yet", data["reason"])
        self.assertEqual(sorted(data["holes"][0])[-2:], ["run", "vertex"])

    def test_the_piece_itself_has_no_one_axis(self):
        data = self.describe(self.bent(STEPS), "Face1")
        self.assertEqual([data[key] for key in ("axes", "start", "end", "path")], [None] * 4)
        self.assertEqual(data["reason"], REASON)

    def test_a_straight_piece_has_no_new_keys(self):
        bar = self.straight(400)
        hole = self.drill(bar, (200, 0, 20), (400, -20, 20), 60, 8)
        data = self.describe(hole, "Face1")
        for item in (data["subelement"], data["holes"][0]):
            self.assertFalse({"run", "distance"} & set(item))

    def test_the_path_is_worked_out_once(self):
        piece = self.bent(STEPS)
        hole = self.drill(piece, (200, 200, 20), (220, 100, 20), 40, 12)
        made = describe_module.bent_axis
        with mock.patch.object(describe_module, "bent_axis", side_effect=made) as counted:
            describe(hole, "Vertex1")
        self.assertEqual(counted.call_count, 1)


if __name__ == "__main__":
    unittest.main()
