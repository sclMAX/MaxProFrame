"""Sections of your own drawn with splines: the piece is the one the same outline gives in lines and arcs."""

import math
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import FreeCAD as App
import Part
from test_cut_ends import ALONG_X
from test_tape_length import TapeLengthFixture

from freecad.maxproframe._utils import _is_round
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.custom_section_geometry import build_custom_section_face
from freecad.maxproframe.drill_hole import make_drill_hole

UP = App.Vector(0, 0, 1)
FRAME = 400.0


def line(start, end):
    return Part.makeLine(App.Vector(*start), App.Vector(*end))


def arc(center, radius, start, end):
    """The arc from ``start`` to ``end`` degrees, counterclockwise."""
    turned = App.Placement(App.Vector(*center), App.Rotation(UP, start))
    circle = Part.Circle(App.Vector(), UP, radius)
    circle.transform(turned.toMatrix())
    return circle.toShape(0, math.radians(end - start))


def polygon(*points):
    return [line(*pair) for pair in zip(points, points[1:] + points[:1])]


def rounded(width, height, radius):
    """A ``width`` x ``height`` rectangle with round corners; without the sides the corners leave no room for."""
    x, y = width / 2 - radius, height / 2 - radius
    corners = [((x, -y), 270), ((x, y), 0), ((-x, y), 90), ((-x, -y), 180)]
    arcs = [arc(center, radius, start, start + 90) for center, start in corners]
    edges = []
    for one, other in zip(arcs, arcs[1:] + arcs[:1]):
        start, end = one.valueAt(one.LastParameter), other.valueAt(other.FirstParameter)
        edges += [one] + ([Part.makeLine(start, end)] if start.distanceToPoint(end) > 1e-6 else [])
    return edges


OUTLINES = {
    "slot": lambda: [
        line((-15, -10), (15, -10)),
        arc((15, 0), 10, -90, 90),
        line((15, 10), (-15, 10)),
        arc((-15, 0), 10, 90, 270),
    ],
    "rounded rectangle": lambda: rounded(50, 20, 5),
    "D": lambda: [line((0, 20), (0, -20)), arc((0, 0), 20, -90, 90)],
    "rectangle": lambda: polygon((-20, -10), (20, -10), (20, 10), (-20, 10)),
    "circle": lambda: [Part.makeCircle(20)],
    "ellipse": lambda: [Part.Ellipse(App.Vector(), 20, 10).toShape()],
}


def free_halves():
    """An outline of two free curves that meet at a corner on each side."""
    halves = []
    for side in (1, -1):
        half = Part.BSplineCurve()
        half.interpolate([App.Vector(x * side, y * side) for x, y in ((-20, 0), (-9, 9), (4, 6), (20, 0))])
        halves.append(half.toShape())
    return halves


def in_one_spline(edges, first=0, part=0.0, backwards=False):
    """The closed outline of ``edges`` as a single edge that starts ``part`` of the way along the edge ``first``."""
    turned = edges[first:] + edges[:first]
    stretches = [(edge, *edge.ParameterRange) for edge in turned]
    if part:
        edge, low, high = stretches[0]
        middle = low + (high - low) * part
        stretches = [(edge, middle, high), *stretches[1:], (edge, low, middle)]
    joined, *others = [edge.Curve.toBSpline(low, high) for edge, low, high in stretches]
    for other in others:
        assert joined.join(other)
    if backwards:
        joined.reverse()
    return joined.toShape()


def spline(edge):
    return edge.Curve.toBSpline(*edge.ParameterRange).toShape()


def without_splines(edges):
    return not any(isinstance(edge.Curve, (Part.BSplineCurve, Part.BezierCurve)) for edge in edges)


class SplineSectionFixture(TapeLengthFixture):
    def section(self, *outlines):
        """A section whose outline and bores are the closed lists of edges ``outlines``."""
        section = self.doc.addObject("Part::Feature", "Section")
        wires = [Part.Wire(edges) for edges in outlines]
        section.Shape = wires[0] if len(wires) == 1 else Part.makeCompound(wires)
        return section

    def piece(self, path, section, **bevels):
        piece = self.tube(path, width=40.0, height=40.0, **bevels)
        piece.CustomProfile = section
        piece.Family = "Custom Profile"
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")
        return piece

    def frame(self, section):
        """The four sides of a square of 400 mm, mitered at both ends."""
        corners = [App.Vector(*xy, 0) for xy in ((0, 0), (FRAME, 0), (FRAME, FRAME), (0, FRAME))]
        sides = []
        for start, end in zip(corners, corners[1:] + corners[:1]):
            path = self.doc.addObject("Part::Feature", "Side")
            path.Shape = Part.makeLine(start, end)
            sides.append(self.piece(path, section))
        frame = [make_end_miter_profile(s, [sides[i - 1], sides[(i + 1) % 4]]) for i, s in enumerate(sides)]
        self.doc.recompute()
        return frame

    def assert_same_piece(self, piece, expected, volume=None, delta=1e-6):
        self.assertEqual(piece.getStatusString(), "Valid")
        self.assertTrue(piece.Shape.isValid())
        self.assertAlmostEqual(piece.Length.Value, expected.Length.Value, delta=1e-3)
        self.assertAlmostEqual(piece.Shape.Volume / (volume or expected.Shape.Volume), 1.0, delta=delta)
        self.assertEqual(len(piece.Shape.Faces), len(expected.Shape.Faces))
        # FreeCAD measures the section in lines and arcs on what it shows, when it has shown it: up to 0.05 mm less.
        self.assertAlmostEqual(piece.Width.Value, expected.Width.Value, delta=0.06)
        self.assertAlmostEqual(piece.Height.Value, expected.Height.Value, delta=0.06)
        centers = [obj.Shape.BoundBox.Center for obj in (piece, expected)]
        self.assertLess(centers[0].distanceToPoint(centers[1]), 0.1)

    def assert_same_frame(self, section, expected, delta=1e-6):
        for piece, side in zip(self.frame(section), expected):
            self.assert_same_piece(piece, side, delta=delta)


class TestSplineSections(SplineSectionFixture):
    def test_a_frame_of_a_section_in_one_spline_is_the_one_of_its_lines_and_arcs(self):
        for name, outline in OUTLINES.items():
            expected = self.frame(self.section(outline()))
            lengths = [piece.Length.Value for piece in expected]
            self.assertAlmostEqual(max(lengths), min(lengths), places=4)
            for first, part, backwards in ((0, 0.0, False), (0, 0.0, True), (-1, 0.3, False), (0, 0.6, True)):
                with self.subTest(section=name, first=first, part=part, backwards=backwards):
                    drawn = in_one_spline(outline(), first, part, backwards)
                    # FreeCAD gives the four equal sides of a true ellipse volumes up to 5e-6 apart.
                    self.assert_same_frame(self.section([drawn]), expected, 1e-5 if name == "ellipse" else 1e-6)

    def test_a_frame_with_a_bore(self):
        bore = [Part.makeCircle(6)]
        square = polygon((-5, -5), (5, -5), (5, 5), (-5, 5))
        for name, drawn, straight in (
            ("spline in spline", [in_one_spline(bore, part=0.2)], bore),
            ("lines in spline", square, square),
        ):
            with self.subTest(bore=name):
                expected = self.frame(self.section(OUTLINES["slot"](), straight))
                self.assert_same_frame(self.section([in_one_spline(OUTLINES["slot"](), 1, 0.5)], drawn), expected)

    def test_a_beveled_piece(self):
        for name, outline in OUTLINES.items():
            for bevel in ("BevelBCutX", "BevelBCutY"):
                with self.subTest(section=name, bevel=bevel):
                    path = self.make_sketch(ALONG_X)
                    expected = self.piece(path, self.section(outline()), **{bevel: 45.0})
                    drawn = self.piece(path, self.section([in_one_spline(outline(), -1, 0.4)]), **{bevel: 45.0})
                    self.assert_same_piece(drawn, expected)

    def test_an_extended_and_a_cut_piece(self):
        """With the volume of the section by the length at its middle: FreeCAD gives that of a true ellipse 0.2 % off."""
        for name in ("slot", "rounded rectangle", "circle", "ellipse"):
            for x in (250, 375):
                with self.subTest(section=name, x=x):
                    wall = self.doc.addObject("Part::Feature", "Wall")
                    wall.Shape = Part.makePlane(400, 400, App.Vector(x, -200, 200), App.Vector(1, 0, 0.3))
                    drawn, expected = (
                        self.valid_extend_cut(self.piece(self.make_sketch(ALONG_X), section), wall, ("Face1",))
                        for section in (
                            self.section([in_one_spline(OUTLINES[name](), 0, 0.5)]),
                            self.section(OUTLINES[name]()),
                        )
                    )
                    area = Part.Face(Part.Wire(OUTLINES[name]())).Area
                    self.assert_same_piece(drawn, expected, area * (x + 0.3 * 200))

    def test_a_bent_piece(self):
        path = self.doc.addObject("Part::Feature", "Bend")
        path.Shape = Part.makeCircle(200, App.Vector(), UP, 0, 90)
        expected = self.piece(path, self.section(OUTLINES["slot"]()))
        self.assert_same_piece(self.piece(path, self.section([in_one_spline(OUTLINES["slot"](), 0, 0.5)])), expected)

    def test_a_free_curve_stays_a_spline_split_at_its_corners(self):
        """The same outline in two edges, that meet at its corners, and in one that starts at or between them."""
        expected = self.frame(self.section(free_halves()))
        for part in (0.0, 0.4):
            with self.subTest(part=part):
                self.assert_same_frame(self.section([in_one_spline(free_halves(), 0, part)]), expected)


class TestSavedPieces(SplineSectionFixture):
    """A piece saved before the splines of its section were read as lines and arcs."""

    maxDiff = None

    def test_a_drill_hole_stays_in_its_place(self):
        slot = OUTLINES["slot"]()
        halves = [line((-15, -10), (0, -10)), line((0, -10), (15, -10))]
        rest, *others = [edge.Curve.toBSpline(*edge.ParameterRange) for edge in slot[1:]]
        for other in others:
            self.assertTrue(rest.join(other))
        outlines = {
            "a side in two lines": [*halves, spline(slot[1]), slot[2], spline(slot[3])],
            "one spline and a side": [rest.toShape(), slot[0]],
            "a side and one spline": [slot[0], rest.toShape()],
            "corners": [edge if isinstance(edge.Curve, Part.Line) else spline(edge) for edge in rounded(50, 20, 5)],
        }
        for name, edges in outlines.items():
            with self.subTest(name=name):
                try:
                    self.saved_and_reopened(edges)
                finally:
                    App.closeDocument(self.doc.Name)
                    self.doc = App.newDocument("EndMiterGeometry")  # The one the fixture closes.

    def saved_and_reopened(self, edges):
        holes = {}
        with mock.patch("freecad.maxproframe.custom_section_geometry.exact_wires", return_value=None):
            piece = self.piece(self.make_sketch(ALONG_X), self.section(edges))
            for number, face in enumerate(piece.Shape.Faces, 1):
                if not isinstance(face.Surface, Part.Plane) or abs(face.normalAt(0, 0).z) < 0.9:
                    continue
                for corner, vertex in enumerate(piece.Shape.Vertexes, 1):
                    if any(vertex.isSame(own) for own in face.Vertexes):
                        hole = make_drill_hole((piece, (f"Face{number}",)), f"Vertex{corner}")
                        hole.Diameter, hole.OffsetAlong, hole.OffsetAcross = 3, 40, 5
                        holes[hole.Name] = None
            self.doc.recompute()
            valid = [name for name in holes if self.doc.getObject(name).getStatusString() == "Valid"]
            holes = {name: self.place(name) for name in valid}
            self.assertGreaterEqual(len(holes), 4)
        wrong = []
        for step in ("recomputed", "reopened"):
            for item in self.doc.Objects:
                item.touch()
            self.doc.recompute()
            for name, place in holes.items():
                hole = self.doc.getObject(name)
                self.assertGreater(len(hole.baseObject[0].Shape.ElementMap), 0)
                status = hole.getStatusString()
                moved = self.place(name).distanceToPoint(place) if status == "Valid" else None
                if moved is None or moved > 0.5:
                    wrong.append((step, name, *hole.baseObject[1], hole.ReferenceName, moved, status[:50]))
            if step == "recomputed":
                with tempfile.TemporaryDirectory() as folder:
                    path = f"{folder}/piece.FCStd"
                    self.doc.saveAs(path)
                    App.closeDocument(self.doc.Name)
                    self.doc = App.openDocument(path)
        self.assertEqual(wrong, [], f"of {len(holes)}")

    def place(self, name):
        hole = self.doc.getObject(name)
        return hole.baseObject[0].Shape.cut(hole.Shape).Solids[0].CenterOfMass


class TestSectionOutline(SplineSectionFixture):
    """The face a section is read as."""

    def edges(self, *outlines):
        return build_custom_section_face(self.section(*outlines)).Edges

    def test_lines_and_arcs_joined_at_the_points_of_the_drawing(self):
        for name, count in (("slot", 4), ("rounded rectangle", 8), ("D", 2), ("rectangle", 4), ("circle", 1)):
            for first, part in ((0, 0.0), (0, 0.001), (0, 0.5), (-1, 0.5)):
                with self.subTest(section=name, first=first, part=part):
                    edges = self.edges([in_one_spline(OUTLINES[name](), first, part)])
                    self.assertTrue(without_splines(edges))
                    self.assertEqual(len(edges), count)
                    if count > 1:
                        for vertex in Part.Wire(OUTLINES[name]()).Vertexes:
                            gap = min(vertex.Point.distanceToPoint(v.Point) for e in edges for v in e.Vertexes)
                            self.assertLess(gap, 1e-7)

    def test_beziers_are_read_as_splines(self):
        sides = []
        for edge in OUTLINES["rectangle"]():
            side = Part.BezierCurve()
            side.setPoles([edge.valueAt(edge.Length * part) for part in (0, 0.3, 1)])
            sides.append(side.toShape())
        self.assertTrue(without_splines(self.edges(sides)))

    def test_edges_drawn_apart_stay_apart(self):
        """Joined, the corner between them would go, and with it the drill holes of saved pieces measured from it."""
        side = [line((-15, -10), (0, -10)), line((0, -10), (15, -10))]
        ends = [spline(OUTLINES["slot"]()[1]), OUTLINES["slot"]()[2], spline(OUTLINES["slot"]()[3])]
        quarters = [spline(arc((0, 0), 20, start, start + 90)) for start in range(0, 360, 90)]
        for name, edges in (("slot", side + ends), ("circle", quarters)):
            with self.subTest(name=name):
                read = self.edges(edges)
                self.assertTrue(without_splines(read))
                self.assertEqual(len(read), len(edges))

    def test_a_smooth_curve_of_many_points_stays_one_spline(self):
        """Between two points close together it is almost an arc, or a line: it is not drawn as one."""
        for count in (60, 400):
            with self.subTest(points=count):
                turns = [index * 2 * math.pi / count for index in range(count)]
                curve = Part.BSplineCurve()
                curve.interpolate([App.Vector(20 * math.cos(t), 10 * math.sin(t)) for t in turns], PeriodicFlag=True)
                (edge,) = self.edges([curve.toShape()])
                self.assertIsInstance(edge.Curve, Part.BSplineCurve)

    def test_a_free_curve_is_split_only_at_its_corners(self):
        for part, backwards in ((0.0, False), (0.4, False), (0.4, True)):
            with self.subTest(part=part, backwards=backwards):
                edges = self.edges([in_one_spline(free_halves(), 0, part, backwards)])
                self.assertEqual([type(edge.Curve) for edge in edges], [Part.BSplineCurve] * 2)
                ends = sorted(round(vertex.X, 6) for edge in edges for vertex in edge.Vertexes)
                self.assertEqual(ends, [-20, -20, 20, 20])

    def test_a_drawn_face_and_a_moved_one(self):
        wire = Part.Wire([in_one_spline(OUTLINES["slot"](), 0, 0.5)])
        for name, shape in (("face", Part.Face(wire)), ("moved wire", wire.copy())):
            with self.subTest(source=name):
                shape.Placement = App.Placement(App.Vector(7, 5, 0), App.Rotation(UP, 30))
                face = build_custom_section_face(SimpleNamespace(Shape=shape))
                self.assertTrue(without_splines(face.Edges))
                self.assertLess(face.CenterOfMass.distanceToPoint(App.Vector(7, 5, 0)), 1e-6)

    def test_the_drawing_is_not_written(self):
        section = self.section([in_one_spline(OUTLINES["slot"](), 0, 0.5)])
        self.doc.recompute()
        shape = section.Shape
        (edge,) = shape.Edges
        self.piece(self.make_sketch(ALONG_X), section)
        self.assertTrue(section.Shape.isSame(shape))
        self.assertEqual(section.Shape.Edge1.Curve.getPoles(), edge.Curve.getPoles())
        self.assertNotIn("Touched", section.State)


class TestSectionsWithoutSplines(SplineSectionFixture):
    @staticmethod
    def from_the_first_vertex(shape):
        """The curve and the ends of every edge of ``shape``, in the order of their names."""
        start = shape.Vertexes[0].Point
        return [
            (type(edge.Curve).__name__, *(round(at, 6) + 0.0 for v in edge.Vertexes for at in v.Point - start))
            for edge in shape.Edges
        ]

    def test_the_edges_are_the_ones_of_the_drawing(self):
        """The very same names, order and geometry, also two edges on one line or circle and an ellipse."""
        split = [line((-20, -10), (0, -10)), line((0, -10), (20, -10)), *OUTLINES["rectangle"]()[1:]]
        halves = [arc((0, 0), 20, 0, 180), arc((0, 0), 20, 180, 360)]
        outlines = {name: [outline()] for name, outline in OUTLINES.items()}
        outlines |= {"split side": [split], "halves": [halves], "bore": [OUTLINES["slot"](), [Part.makeCircle(6)]]}
        for name, edges in outlines.items():
            with self.subTest(section=name):
                section = self.section(*edges)
                drawn = Part.makeFace(section.Shape.Wires, "Part::FaceMakerBullseye").Faces[0]
                face = build_custom_section_face(section)
                self.assertEqual(face.exportBrepToString(), drawn.exportBrepToString())
                again = build_custom_section_face(SimpleNamespace(Shape=drawn))
                self.assertTrue(again.isSame(drawn))
                piece = self.piece(self.make_sketch(ALONG_X), section)
                box = section.Shape.BoundBox
                self.assertEqual((piece.ProfileWidth, piece.ProfileHeight), (box.XLength, box.YLength))
                straight = drawn.extrude(App.Vector(0, 0, 300))
                straight.Placement.Rotation = piece.Placement.Rotation
                self.assertEqual(self.from_the_first_vertex(piece.Shape), self.from_the_first_vertex(straight))


if __name__ == "__main__":
    unittest.main()
