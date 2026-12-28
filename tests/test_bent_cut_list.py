"""BOM, Cut List, Piece Table and Populate IDs of bent pieces: their bends, and which are the same piece (T4, S4)."""

import math
import unittest
from unittest import mock

import FreeCAD as App
import Part
from miter_helpers import use_language
from test_cut_list import LEGEND_MARKS, cell
from test_profile_chain import ANGLE, BEND, FRAME, TUBE, ChainCase, line

from freecad.maxproframe import cut_ends as cut_ends_module
from freecad.maxproframe import populate_ids as populate_ids_module
from freecad.maxproframe import profile_factory
from freecad.maxproframe._utils import get_profiles_and_links_from_document
from freecad.maxproframe.create_bom import bends_text, make_bom_from_objects
from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.extruded_cutout import ExtrudedCutout
from freecad.maxproframe.piece_table import table_rows, write_table
from freecad.maxproframe.populate_ids import bent_shape, populate_ids
from freecad.maxproframe.profile_chain import group_edges

FLAT = {"family": "Rectangular Hollow", "dims": {"width": 80.0, "height": 40.0, "thickness": 2.0}}
PIPE = {"family": "Pipe", "dims": {"height": 40.0, "thickness": 2.0}}
# Straight 100, a quarter turn of radius 100, straight 150, an eighth of radius 200 turned ``roll`` about the path,
# straight 300: a list of straight lengths and (radius, degrees, roll) for ``BentListCase.route``.
SPACE = [100, (100, 90, 0), 150, (200, 45, 90), 300]
SPACE_BENDS = ["R100.0 90.0°", "R200.0 45.0°"]
WARNING = (
    "{}: this piece is in error ({}): its length, cuts and bends here are those of its last valid recompute, or 0.\n"
)

UNMEASURED = (
    "{}: what its holes and cutouts take off could not be measured (Null shape): it was not compared with the other "
    "pieces, and has an ID of its own.\n"
)


def mirrored(steps):
    """The mirror image of ``steps``: every turn about the path goes the other way."""
    return [(step[0], step[1], -step[2]) if isinstance(step, tuple) else step for step in steps]


def superpose(a, b):
    """Whether moving and turning the solid ``b``, never mirroring it, puts it on the solid ``a``.

    Told on the solids alone, not on their paths: ``b`` is laid on ``a`` by the principal axes of both, in the four
    ways that keep its hand, and points of the edges of each one must lie on the surface of the other.
    """

    def axes(solid):
        found = solid.PrincipalProperties
        names = ("First", "Second", "Third")
        pairs = sorted(zip(found["Moments"], (found[f"{name}AxisOfInertia"] for name in names)), key=lambda p: p[0])
        first, second = pairs[0][1], pairs[1][1]
        return first, second

    def frame(first, second, solid):
        third = first.cross(second)
        columns = zip(first, second, third, solid.CenterOfMass)
        return App.Matrix(*(value for row in columns for value in row), 0, 0, 0, 1)

    def on(points, solid):
        return all(solid.Shells[0].distToShape(Part.Vertex(point))[0] < 1e-3 for point in points)

    def points(solid):
        return [point for edge in solid.Edges for point in edge.discretize(Number=3)]

    (a,), (b,) = a.Solids, b.Solids
    target = frame(*axes(a), a)
    first, second = axes(b)
    for x, y in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        moved = b.copy()
        moved.transformShape(target.multiply(frame(first * x, second * y, b).inverse()), True)
        if on(points(moved), a) and on(points(a), moved):
            return True
    return False


class BentListCase(ChainCase):
    def setUp(self):
        super().setUp()
        use_language(self, "English", "en_US")

    def route(self, steps, place=App.Placement()):
        """A wire from the origin along X, bent first to the left, moved by ``place``."""
        point, ahead, axis, edges = App.Vector(), App.Vector(1, 0, 0), App.Vector(0, 0, 1), []
        for step in steps:
            if isinstance(step, tuple):
                radius, degrees, roll = step
                axis = App.Rotation(ahead, roll).multVec(axis)
                center = point + axis.cross(ahead) * radius
                points = [App.Rotation(axis, degrees * k / 2).multVec(point - center) + center for k in range(3)]
                edges.append(Part.Arc(*points).toShape())
                point, ahead = points[2], App.Rotation(axis, degrees).multVec(ahead)
            else:
                edges.append(Part.makeLine(point, point + ahead * step))
                point = point + ahead * step
        wire = Part.Wire(edges)
        wire.transformShape(place.toMatrix(), True)
        path = self.doc.addObject("Part::Feature", "Route")
        path.Shape = wire
        return path

    def bent(self, steps, section=TUBE, place=App.Placement(), **kwargs):
        return self.make(self.route(steps, place), section, **kwargs)

    def straight(self, length, section=TUBE):
        (profile,) = profile_factory.make_profile([(self.route([length]), [])], **section)
        self.doc.recompute()
        return profile

    def top(self, body, side=1):
        """The number of the flat face of ``body`` that looks up, on its top; of the one below with ``side`` -1."""
        box = body.Shape.BoundBox
        faces = enumerate(body.Shape.Faces, 1)
        if side < 0:
            return next(i for i, f in faces if f.BoundBox.ZMax < box.ZMin + 1e-3)
        return next(i for i, f in faces if f.BoundBox.ZMin > box.ZMax - 1e-3)

    def cutout(self, body, point, wall=0):
        """``body`` with a square hole of 10 mm at ``point``, through it all; with ``wall``, only through its top wall
        (1) or its bottom one (-1)."""
        sketch = self.doc.addObject("Sketcher::SketchObject", "CutSketch")
        box = body.Shape.BoundBox
        sketch.Placement.Base = App.Vector(point.x, point.y, box.ZMin if wall < 0 else box.ZMax)
        corners = [App.Vector(x, y, 0) for x, y in ((-5, -5), (5, -5), (5, 5), (-5, 5))]
        for index in range(4):
            sketch.addGeometry(Part.LineSegment(corners[index], corners[(index + 1) % 4]), False)
        cutout = self.doc.addObject("Part::FeaturePython", "Cutout")
        ExtrudedCutout(cutout, sketch, (body, (f"Face{self.top(body, wall or 1)}",)))
        if wall:
            cutout.CutType, cutout.ExtrusionLength = "Distance", 10.0
        return self.cut(cutout, body)

    def hole(self, body):
        face = self.top(body)
        shape = body.Shape
        corner = shape.Faces[face - 1].Vertexes[0].Point
        vertex = next(i for i, v in enumerate(shape.Vertexes, 1) if v.Point.isEqual(corner, 1e-6))
        hole = make_drill_hole((body, (f"Face{face}",)), f"Vertex{vertex}", doc=self.doc)
        hole.Diameter = 8.0  # At the vertex, a corner of the top face.
        return self.cut(hole, body)

    def cut(self, piece, body):
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")
        self.assertLess(piece.Shape.Volume, body.Shape.Volume - 1)
        return piece

    def custom_section(self):
        """A section 60x30 with a hole to one side."""
        section = self.sketch((line(0, 0, 60, 0), line(60, 0, 60, 30), line(60, 30, 0, 30), line(0, 30, 0, 0)))
        section.addGeometry(Part.Circle(App.Vector(15, 15, 0), App.Vector(0, 0, 1), 8), False)
        self.doc.recompute()
        return section

    def custom(self, path, section):
        """The bent piece of the custom ``section`` along the sketch ``path``."""
        (piece,), _ = group_edges([(f"Edge{i}", edge) for i, edge in enumerate(path.Shape.Edges, 1)])
        dims = dict(dict.fromkeys(profile_factory.DIM_NAMES, 0.0), width=60.0, height=30.0)
        profile = profile_factory.build_profile(
            self.doc, "Custom", path, piece, material="", family="Custom Profile", catalog_family="Custom Profile",
            size="", dims=dims, make_fillet=False, custom_profile=section,
        )  # fmt: skip
        self.doc.recompute()
        return profile

    def number(self, *pieces):
        """The IDs Populate IDs gives ``pieces``, grouping the identical ones."""
        everything, links = get_profiles_and_links_from_document(doc=self.doc)
        populate_ids(list(pieces), [], everything, links, "all_numbers", False, True, False, False, "fill_selection")
        return [piece.PID for piece in pieces]

    def lists(self, *pieces, stock_length=6000.0, **options):
        return make_bom_from_objects(
            list(pieces), group=True, cut_list=True, stock_length=stock_length, doc=self.doc, **options
        )

    def rows(self, sheet, first, columns, last=200):
        """The cells of ``columns`` in the rows of ``sheet`` from ``first`` while they have a length."""
        length = "E" if first == 3 else "D"
        rows = []
        for row in range(first, last):
            if not cell(sheet, f"{length}{row}"):
                break
            texts = [cell(sheet, f"{column}{row}") for column in columns]
            # A length is a number: 500 for 500.0.
            rows.append([f"{float(t):.1f}" if c == length else t for c, t in zip(columns, texts)])
        return rows

    def column(self, sheet, column):
        """{row: text} of ``column``."""
        return {int(a[1:]): cell(sheet, a) for a in sheet.getNonEmptyCells() if a[0] == column}

    def assert_same(self, same, *pieces):
        """``pieces`` (two) are one piece, or two, for Populate IDs, the BOM and the Cut List."""
        self.assertEqual(superpose(*(piece.Shape for piece in pieces)), same, "the solids")
        ids = self.number(*pieces)
        self.assertEqual(ids[0] == ids[1], same, ids)
        for piece in pieces:  # Nothing but the pieces themselves tells them apart in the sheets.
            piece.PID = "7"
        bom, cuts = self.lists(*pieces)
        expected = ["2"] if same else ["1", "1"]
        self.assertEqual([row[0] for row in self.rows(bom, 3, "J")], expected)
        self.assertEqual([row[0] for row in self.rows(cuts, 2, "H")], expected)


class TestBendsColumn(BentListCase):
    def test_every_list_shows_the_bends_of_a_bent_piece(self):
        pieces = [self.straight(500), self.bent([(500, 90, 0)]), self.bent(SPACE)]
        self.assertEqual(self.number(*pieces), ["1", "2", "3"])
        ends = [["R500.0 90.0°"], SPACE_BENDS if pieces[2].BendRadii[0] < 150 else SPACE_BENDS[::-1]]
        bends = {"1": "", "2": ends[0][0], "3": " / ".join(ends[1])}
        lengths = {"1": "500.0", "2": "785.4", "3": f"{550 + 100 * math.pi:.1f}"}
        bom, cuts = self.lists(*pieces)
        self.assertEqual([cell(bom, address) for address in ("N2", "O2", "P2")], ["Name", "Bends", ""])
        self.assertEqual({row[0]: row[1:] for row in self.rows(bom, 3, "BEFGHO")}, self.expected(lengths, bends))
        self.assertEqual([cell(cuts, address) for address in ("H1", "I1", "J1")], ["Quantity", "Bends", ""])
        self.assertEqual({row[0]: row[1:] for row in self.rows(cuts, 2, "CDEFGI")}, self.expected(lengths, bends))
        for sheet in (bom, cuts):
            last = [address for address in sheet.getUsedCells() if address.startswith("A")]
            row = max(int(address[1:]) for address in last)
            self.assertEqual(cell(sheet, f"A{row}"), "R")
            self.assertIn("neutral axis", cell(sheet, f"B{row}"))

    def expected(self, lengths, bends):
        return {pid: [lengths[pid], "0.0", "0.0", "", bends[pid]] for pid in lengths}

    def test_the_piece_table_shows_the_bends(self):
        straight, arc = self.straight(500), self.bent([(500, 90, 0)])
        self.number(straight, arc)
        with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
            rows, _, _ = table_rows([[straight, arc]])
            plain, _, _ = table_rows([[straight]])
        self.assertEqual(
            [row[3:] for row in rows], [("500.0", "0.0", "0.0", ""), ("785.4", "0.0", "0.0", "R500.0 90.0°")]
        )
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Table")
        self.assertEqual(write_table(sheet, rows), (sheet, "G3"))
        self.assertEqual([cell(sheet, address) for address in ("G1", "G2", "G3")], ["Bends", "", "R500.0 90.0°"])
        # Without bent pieces the table is the one it was, also over the sheet of the other one.
        self.assertEqual(plain, [("1", "40x3.0", "1", "500.0", "0.0", "0.0")])
        self.assertEqual(write_table(sheet, plain), (sheet, "F2"))
        self.assertFalse([address for address in sheet.getUsedCells() if address.startswith("G")])

    def test_a_list_without_bent_pieces_has_no_new_cell(self):
        straight, arc = self.straight(500), self.bent([(500, 90, 0)])
        sheets = self.lists(straight)
        for sheet, column in zip(sheets, "OI"):
            used = sheet.getUsedCells()
            self.assertFalse([address for address in used if address.startswith(column)])
            marks = [cell(sheet, address) for address in sorted(used, key=lambda a: int(a[1:])) if address[0] == "A"]
            self.assertEqual(marks[-len(LEGEND_MARKS) - 1 :], ["Legend", *LEGEND_MARKS])
        # A sheet rewritten without its bent piece does not keep the bends of its old rows.
        old = self.lists(arc)
        self.assertEqual([cell(old[0], "O3"), cell(old[1], "I2")], ["R500.0 90.0°"] * 2)
        self.lists(straight, bom_spreadsheet=old[0], cutlist_spreadsheet=old[1])
        for sheet, column in zip(old, "OI"):
            self.assertFalse([address for address in sheet.getUsedCells() if address.startswith(column)])
            self.assertEqual(self.legend_marks(sheet), LEGEND_MARKS)

    def legend_marks(self, sheet):
        """What column A holds below the last title "Legend", in any language."""
        rows = sorted(int(address[1:]) for address in sheet.getNonEmptyCells() if address[0] == "A")
        texts = [cell(sheet, f"A{row}") for row in rows]
        start = max(i for i, text in enumerate(texts) if text in ("Legend", "Leyenda"))
        return texts[start + 1 :]

    def test_a_sheet_rewritten_in_another_language_keeps_no_old_bends(self):
        straight, arc, chain = self.straight(500), self.bent([(500, 90, 0)]), self.bent(SPACE)
        sheets = self.lists(arc, chain)
        # Notes the user added beside the lists, one of them in the column of the bends.
        for sheet, column in zip(sheets, "PJ"):
            sheet.set(f"{column}2", "'R12 bolts")
            sheet.set(f"{column}4", "'90°")
        for sheet, column in zip(sheets, "OI"):
            sheet.set(f"{column}40", "'Checked")
        use_language(self, "Spanish", "es_ES")
        self.lists(straight, arc, bom_spreadsheet=sheets[0], cutlist_spreadsheet=sheets[1])
        for sheet, column, title_row in zip(sheets, "OI", (2, 1)):
            found = self.column(sheet, column)
            self.assertEqual(sorted(found.values()), ["Checked", "Curvas", "R500,0 90,0°"])
            self.assertEqual(found[title_row], "Curvas")
        use_language(self, "English", "en_US")
        self.lists(straight, bom_spreadsheet=sheets[0], cutlist_spreadsheet=sheets[1])
        for sheet, bends, notes in zip(sheets, "OI", "PJ"):
            self.assertEqual(self.column(sheet, bends), {40: "Checked"})
            self.assertEqual(self.column(sheet, notes), {2: "R12 bolts", 4: "90°"})

    def test_the_bends_do_not_overwrite_a_column_of_the_user(self):
        """The sheet stays as it is and the list goes to a new one (rewritten lists S3)."""
        straight, arc = self.straight(500), self.bent([(500, 90, 0)])
        sheets = self.lists(straight)
        for sheet, column, title_row in zip(sheets, "OI", (2, 1)):
            sheet.set(f"{column}{title_row}", "'Notes")
            sheet.set(f"{column}{title_row + 1}", "'Painted")
        written = self.lists(arc, bom_spreadsheet=sheets[0], cutlist_spreadsheet=sheets[1])
        for sheet, new, column, title_row in zip(sheets, written, "OI", (2, 1)):
            self.assertNotEqual(new, sheet)
            self.assertEqual(self.column(sheet, column), {title_row: "Notes", title_row + 1: "Painted"})
            self.assertEqual(self.column(new, column), {title_row: "Bends", title_row + 1: "R500.0 90.0°"})

    def test_a_table_takes_the_width_of_its_widest_row(self):
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Table")
        plain = ("1", "40x3.0", "1", "500.0", "0.0", "0.0")
        self.assertEqual(write_table(sheet, [plain, (*plain, "R500.0 90.0°")]), (sheet, "G3"))
        self.assertEqual([cell(sheet, address) for address in ("G1", "G2", "G3")], ["Bends", "", "R500.0 90.0°"])
        self.assertEqual(write_table(sheet, []), (sheet, "F1"))

    def test_the_bends_follow_the_language(self):
        use_language(self, "Spanish", "es_ES")
        bom, cuts = self.lists(self.bent([(500, 90, 0)]))
        self.assertEqual([cell(bom, "O2"), cell(bom, "O3")], ["Curvas", "R500,0 90,0°"])
        self.assertEqual([cell(cuts, "I1"), cell(cuts, "I2")], ["Curvas", "R500,0 90,0°"])


class TestSamePiece(BentListCase):
    PLACE = App.Placement(App.Vector(700, -300, 50), App.Rotation(App.Vector(1, 2, 3), 77))
    BACK = App.Placement(App.Vector(700, -300, 0), App.Rotation(App.Vector(0, 0, 1), 180))

    def test_the_same_piece_anywhere_and_from_either_end(self):
        """End A depends on where the piece is: read from the other end, it is still the same piece."""
        for section in (TUBE, PIPE):
            for place in (self.PLACE, self.BACK):
                with self.subTest(section["family"], place=place):
                    self.assert_same(True, self.bent(SPACE, section), self.bent(SPACE, section, place))
        with self.subTest("drawn from the other end"):
            # The order of the bends and the lengths, and the way each one turns, are read backwards.
            pieces = self.bent(SPACE), self.bent(SPACE[::-1][:1] + [(200, 45, 0), 150, (100, 90, 90), 100])
            self.assert_same(True, *pieces)

    def test_an_angle_section_from_either_end(self):
        """An L 30x40 turned end for end starts at its other end, where its legs look the other way unless mirrored."""
        self.assert_same(True, self.bent(SPACE[:3], ANGLE), self.bent(SPACE[:3], ANGLE, self.BACK, mirror_h=True))
        self.assert_same(False, self.bent(SPACE[:3], ANGLE), self.bent(SPACE[:3], ANGLE, self.BACK))

    def test_the_two_hands_of_a_piece_in_two_planes_are_two(self):
        for section in (TUBE, PIPE):
            with self.subTest(section["family"]):
                self.assert_same(False, self.bent(SPACE, section), self.bent(mirrored(SPACE), section))
        # Neither turned end for end, nor when it reads the same from both ends.
        self.assert_same(False, self.bent(SPACE), self.bent(mirrored(SPACE), place=self.BACK))
        even = [100, (100, 90, 0), 150, (100, 90, 90), 100]
        self.assert_same(False, self.bent(even), self.bent(mirrored(even)))

    def test_the_mirror_image_of_a_flat_piece_is_that_piece_turned_over(self):
        for steps, other in (
            (SPACE[:3], [100, (100, 90, 180), 150]),
            ([100, (100, 90, 0), 150, (200, 45, 180), 300], [100, (100, 90, 180), 150, (200, 45, 180), 300]),
        ):
            with self.subTest(bends=len(steps) // 2):
                self.assert_same(True, self.bent(steps), self.bent(other))

    def test_an_angle_section_and_its_mirror_image(self):
        """An L 30x40 with a leg up or down from the bending plane: the same piece only when turning it over, which
        swaps its ends, leaves its straight ends as they were."""
        for ends, same in (((100, 150), False), ((100, 100), True)):
            with self.subTest(ends=ends):
                steps = [ends[0], (100, 90, 0), ends[1]]
                self.assert_same(same, self.bent(steps, ANGLE), self.bent(steps, ANGLE, mirror_v=True))

    def test_a_straight_piece_of_the_same_length_is_another(self):
        arc = self.bent([(500, 90, 0)])
        self.assert_same(False, arc, self.straight(arc.Length.Value))

    def test_other_bends_of_the_same_length_are_another(self):
        self.assert_same(False, self.bent([(500, 90, 0)]), self.bent([(1000, 45, 0)]))

    def test_another_length_between_the_bends_is_another(self):
        other = [150, (100, 90, 0), 100, (200, 45, 90), 300]
        self.assert_same(False, self.bent(SPACE), self.bent(other))

    def test_a_u_an_s_and_pieces_in_two_planes_are_different(self):
        def steps(roll):
            return [100, (100, 90, 0), 150, (100, 90, roll), 100]

        for section in (TUBE, PIPE):
            pieces = [self.bent(steps(roll), section) for roll in (0, 180, 90, -90, 60)]
            self.assertEqual(self.number(*pieces), ["1", "2", "3", "4", "5"])
            for piece in pieces:
                piece.PID = "7"
            bom, cuts = self.lists(*pieces)
            self.assertEqual(self.rows(bom, 3, "J"), [["1"]] * 5)
            self.assertEqual(self.rows(cuts, 2, "H"), [["1"]] * 5)

    def test_a_twist_that_changes_hand_is_another(self):
        def steps(roll):
            return [100, (100, 90, 0), 100, (100, 90, 60), 100, (100, 90, roll), 100]

        self.assert_same(False, self.bent(steps(60), PIPE), self.bent(steps(-60), PIPE))

    def test_a_section_bent_the_other_way_is_another(self):
        steps = SPACE[:3]
        for section, turn in ((FLAT, 90), (ANGLE, 180)):
            with self.subTest(section["family"]):
                self.assert_same(False, self.bent(steps, section), self.bent(steps, section, rotation=turn))
        # A square tube, or a rectangular one turned half a turn, is the same.
        for section, turn in ((TUBE, 90), (FLAT, 180)):
            with self.subTest(section["family"], turn=turn):
                self.assert_same(True, self.bent(steps, section), self.bent(steps, section, rotation=turn))

    def test_another_wall_of_the_same_size_is_another(self):
        pieces = self.bent(SPACE[:3]), self.bent(SPACE[:3])
        pieces[1].Thickness = 2.9
        self.doc.recompute()
        self.assert_same(False, *pieces)

    def test_the_area_of_a_small_section_counts(self):
        """A pipe of 6 mm with a wall of 1 mm or 0.998 mm: 0.025 mm2 are 0.2 % of it, told apart as straight ones."""
        thin = {"family": "Pipe", "dims": {"height": 6.0, "thickness": 0.998}}
        full = {"family": "Pipe", "dims": {"height": 6.0, "thickness": 1.0}}
        pieces = [self.bent(SPACE[:3], section) for section in (thin, full)]
        bars = [self.straight(500, section) for section in (thin, full)]
        for piece in (*pieces, *bars):
            piece.SizeName = "6x1"
        self.assertEqual(self.number(*bars), ["1", "2"])
        self.assert_same(False, *pieces)

    def test_offsets_count_in_the_straight_ends(self):
        longer = self.bent([90, *SPACE[1:-1], 280])
        longer.OffsetA = longer.OffsetB = 0
        first = self.bent(SPACE)
        ends = (10, 20) if longer.BendRadii[0] < 150 else (20, 10)
        longer.OffsetA, longer.OffsetB = ends
        self.doc.recompute()
        self.assert_same(True, first, longer)

    def test_one_piece_per_edge_gives_one_row_per_different_piece(self):
        pieces = profile_factory.make_profile([(self.sketch(FRAME), [])], one_piece=False, **TUBE)
        self.doc.recompute()
        self.assertEqual(len(set(self.number(*pieces))), 3)
        bom, _ = self.lists(*pieces)
        self.assertEqual(
            self.rows(bom, 3, "EJO"),
            [["78.5", "4", "R50.0 90.0°"], ["200.0", "2", ""], ["400.0", "2", ""]],
        )


class TestCutPieces(BentListCase):
    """A cutout or a drill hole over a bent profile is that bent piece."""

    MIDDLE = App.Vector(500 * math.sin(math.pi / 4), 500 - 500 * math.cos(math.pi / 4), 0)

    def assert_bent_row(self, cut):
        """The rows of ``cut``, made of a bent profile, and of the same cut on a straight bar."""
        body = self.straight(785.398163)
        straight = self.cutout(body, App.Vector(400, 0, 0))
        self.assertEqual(len(set(self.number(cut, straight))), 2)
        cut.PID = straight.PID = "7"
        bom, cuts = self.lists(cut, straight)
        columns = [["785.4", "0.0", "0.0", "", "Yes", "1", bends] for bends in ("", "R500.0 90.0°")]
        self.assertEqual(sorted(self.rows(bom, 3, "EFGHIJO"), key=lambda row: row[-1]), columns)
        self.assertEqual(sorted(row[-1] for row in self.rows(cuts, 2, "HI")), ["", "R500.0 90.0°"])

    def test_a_cutout_over_a_bent_profile(self):
        self.assert_bent_row(self.cutout(self.bent([(500, 90, 0)]), self.MIDDLE))

    def test_a_drill_hole_over_a_cutout_of_a_bent_profile(self):
        self.assert_bent_row(self.hole(self.bent([(500, 90, 0)])))
        self.assert_bent_row(self.hole(self.cutout(self.bent([(500, 90, 0)]), self.MIDDLE)))

    def test_ids_still_tell_the_holes_apart(self):
        plain, *cuts = [self.bent([(500, 90, 0)]) for _ in range(4)]
        cuts = [self.cutout(cuts[0], self.MIDDLE), self.cutout(cuts[1], self.MIDDLE), self.hole(cuts[2])]
        self.assertEqual(self.number(plain, *cuts), ["1", "2", "2", "3"])

    def test_ids_tell_the_two_hands_of_a_cut_out_piece_apart(self):
        """A hole in the top wall near an end, in the bottom wall there, and in the top wall near the other end."""
        near, far = (
            App.Vector(500 * math.sin(angle), 500 - 500 * math.cos(angle), 0)
            for angle in (math.pi / 12, math.pi * 5 / 12)
        )
        places = ((near, 1), (near, -1), (far, 1), (near, 0), (far, 0))
        cuts = [self.cutout(self.bent([(500, 90, 0)]), *place) for place in places]
        # The first one elsewhere, and on a shorter arc that OffsetA (its far end has the greatest x) makes as long.
        back = TestSamePiece.BACK
        cuts.append(self.cutout(self.bent([(500, 90, 0)], place=back), back.multVec(near), 1))
        shorter = self.bent([(500, 80, 0)])
        shorter.OffsetA = 500 * math.radians(10)
        self.doc.recompute()
        cuts.append(self.cutout(shorter, near, 1))
        same = [[superpose(a.Shape, b.Shape) for b in cuts] for a in cuts]
        ids = self.number(*cuts)
        self.assertEqual([[a == b for b in ids] for a in ids], same)
        self.assertEqual(ids, ["1", "2", "2", "3", "3", "1", "1"])

    def long_cut(self, *holes, place=App.Placement()):
        """A bar of 5 m on an arc of 60 degrees, moved by ``place``, with square holes through its top wall: (mm along
        the bar from its start, mm from its middle to the inside of the bend) of each, and after the first one its size,
        (x, y), when it is not 10 mm."""
        radius = 5000 / math.radians(60)

        def spot(along, across):
            angle, reach = along / radius, radius - across
            return App.Vector(reach * math.sin(angle), radius - reach * math.cos(angle), 0)

        first, *others = (spot(*hole[:2]) for hole in holes)
        cut = self.cutout(self.bent([(radius, 60, 0)]), first, 1)
        profile, sketch = cut.baseObject[0], cut.Sketch
        for hole, point in zip(holes[1:], others):
            x, y = (size / 2 for size in (hole[2:] or (10, 10)))
            corners = [App.Vector(*corner, 0) + point - first for corner in ((-x, -y), (x, -y), (x, y), (-x, y))]
            for ends in zip(corners, corners[1:] + corners[:1]):
                sketch.addGeometry(Part.LineSegment(*ends), False)
        path, shape = profile.Target[0], profile.Target[0].Shape.copy()
        shape.transformShape(place.toMatrix(), True)
        path.Shape, sketch.Placement = shape, place.multiply(sketch.Placement)
        profile.recompute()
        # The face under the holes, wherever the bar went.
        faces, there = profile.Shape.Faces, Part.Vertex(sketch.Placement.Base)
        cut.baseObject = (profile, f"Face{min(range(len(faces)), key=lambda i: faces[i].distToShape(there)[0]) + 1}")
        self.doc.recompute()
        self.assertEqual(cut.getStatusString(), "Valid")
        volume = sum(3 * math.prod(hole[2:] or (10, 10)) for hole in holes)
        self.assertAlmostEqual(profile.Shape.Volume - cut.Shape.Volume, volume, delta=0.1)
        return cut

    def test_the_place_of_a_small_hole_counts_however_long_the_bar(self):
        """0.2 mm further is another piece, wherever the pieces are; the bar is 5 m long."""
        away = App.Placement(App.Vector(4000, -7000, 900), App.Rotation(App.Vector(1, 2, 3), 77))
        cuts = [self.long_cut((along, 0), place=place) for along in (2560, 2560.2) for place in (App.Placement(), away)]
        cuts += [self.long_cut((along, 0)) for along in (100, 4900)]
        self.assertEqual(self.number(*cuts), ["1", "1", "2", "2", "3", "4"])

    def test_how_small_holes_sit_around_their_middle_counts(self):
        """Two holes along the bar or across it: the same volume off around the same place."""
        along, *across = [((1993, 0), (2007, 0)), ((2000, -7), (2000, 7)), ((2000, 7), (2000, -7))]
        self.assertEqual(self.number(*(self.long_cut(*holes) for holes in (along, *across))), ["1", "2", "2"])

    def test_each_cut_is_compared_by_itself(self):
        """R3-001: slots far apart, turned; and three holes, of the same middle and moments when turned half a circle."""
        slots = [[(2500, 0), (200, 0, *size), (4800, 0, *size)] for size in ((16, 8), (8, 16))]
        holes = [[(2500 + way * x, way * y) for x, y in ((10, 0), (-5, 8.66), (-5, -8.66))] for way in (1, -1)]
        for first, second in (slots, holes):
            cuts = [self.long_cut(*first), self.long_cut(*second), self.long_cut(*first, place=TestSamePiece.BACK)]
            self.assertEqual(self.number(*cuts), ["1", "2", "1"])

    def test_the_same_hole_in_a_bent_pipe_is_one_piece_wherever_it_is(self):
        """Its faces are parts of a torus: with a hole, their volume is integrated to a few mm3 only."""
        steps, places = [(4775, 60, 0)], [
            App.Placement(App.Vector(700, -300, 50), App.Rotation(App.Vector(1, 2, 3), turn)) for turn in (0, 23, 77)
        ]
        edge = self.route(steps).Shape.Edges[0]
        bodies = [(self.bent(steps, PIPE, place), place) for place in places * 2]
        pieces = []
        for index, (body, place) in enumerate(bodies):
            along = edge.valueAt(0.3 + index // 3 * 0.2 / 4775)  # The last three 0.2 mm further.
            tool = Part.makeCylinder(12.5, 100, along, App.Vector(0, 0, 1))
            tool.transformShape(place.toMatrix(), True)
            sketch = self.doc.addObject("Sketcher::SketchObject", "CutSketch")
            pieces.append(self.doc.addObject("Part::FeaturePython", "Cutout"))
            ExtrudedCutout(pieces[-1], sketch, (body, ("Face1",)))
            pieces[-1].Shape = body.Shape.cut(tool)
        self.assertEqual(self.number(*pieces), ["1"] * 3 + ["2"] * 3)

    def test_cutouts_that_take_nothing_off_are_one_piece(self):
        cuts = [self.cutout(self.bent([(500, 90, 0)]), self.MIDDLE) for _ in range(3)]
        for cut in cuts[:2]:
            cut.Sketch.deleteAllGeometry()
        self.doc.recompute()
        self.assertEqual(self.number(*cuts), ["1", "1", "2"])

    def test_a_cutout_over_a_straight_profile_keeps_its_row(self):
        body = self.straight(500)
        body.BevelACutY = 45.0
        self.doc.recompute()
        cut = self.cutout(body, App.Vector(250, 0, 0))
        self.assertEqual(self.number(cut), ["1"])
        bom, cuts = self.lists(cut)
        self.assertEqual(self.rows(bom, 3, "BEFGHIJO"), [["1", "520.0", "45.0 <40", "0.0", "|_/", "Yes", "1", ""]])
        self.assertEqual(self.rows(cuts, 2, "CDEFGHI"), [["1", "520.0", "45.0 <40", "0.0", "|_/", "1", ""]])


class TestWhatIsMeasured(BentListCase):
    """What the cuts take off is measured with a boolean, 0.05 to 0.4 s per piece: only for the pieces it may tell
    apart (T7e, L45)."""

    def measured(self, *pieces):
        """(the IDs of ``pieces``, the pieces whose cuts were measured to give them)."""
        with mock.patch.object(populate_ids_module, "cut_moments", wraps=populate_ids_module.cut_moments) as measure:
            ids = self.number(*pieces)
        return ids, [call.args[0].Name for call in measure.call_args_list]

    def drilled(self, length, along=0.0):
        """A bent tube that starts with ``length`` mm straight, with a hole ``along`` mm further from its corner."""
        hole = self.hole(self.bent([length, (100, 90, 0), 150]))
        hole.OffsetAlong = hole.OffsetAlong.Value + along
        self.doc.recompute()
        return hole

    def test_not_the_pieces_no_other_is_bent_as(self):
        pieces = [self.drilled(length) for length in (100, 110, 120)]
        self.assertEqual(self.measured(*pieces, self.bent([130, (100, 90, 0), 150])), (["1", "2", "3", "4"], []))

    def test_each_of_the_others_once(self):
        """Two equal ones, one with its hole elsewhere and one without a hole; another bent piece among them."""
        pieces = [self.drilled(100), self.drilled(200), self.drilled(100), self.drilled(100, 5)]
        ids, measured = self.measured(*pieces, self.bent([100, (100, 90, 0), 150]))
        self.assertEqual(ids, ["1", "2", "1", "3", "4"])
        self.assertEqual(sorted(measured), sorted(piece.Name for piece in (pieces[0], *pieces[2:])))

    def test_the_first_of_a_group_is_the_one_compared(self):
        """0.04 mm from each to the next: the tolerance is 0.05."""
        self.assertEqual(self.number(*(self.drilled(200 + 0.04 * i) for i in range(4))), ["1", "1", "2", "2"])

    def unmeasured(self, *failing):
        """``cut_moments`` failing for the pieces ``failing``, as OCC does for some sound ones (L-T7e.2)."""
        real = populate_ids_module.cut_moments

        def measure(piece, bends):
            if piece in failing:
                raise ValueError("Null shape")
            return real(piece, bends)

        return mock.patch.object(populate_ids_module, "cut_moments", side_effect=measure)

    def test_one_that_cannot_be_measured_is_named_once_and_is_of_no_group(self):
        """Wherever it is in the list; the others are grouped as if it was not there."""
        broken, *twins = [self.drilled(200) for _ in range(4)]
        for pieces, ids in (((broken, *twins), "1222"), ((twins[0], broken, *twins[1:]), "1211")):
            with (
                self.subTest(ids=ids),
                self.unmeasured(broken) as measure,
                mock.patch.object(App.Console, "PrintWarning") as warning,
            ):
                self.assertEqual("".join(self.number(*pieces)), ids)
                self.assertEqual([call.args[0] for call in measure.call_args_list].count(broken), 1)
            warning.assert_called_once_with(UNMEASURED.format(broken.Label))

    def test_two_that_cannot_be_measured_have_an_id_each(self):
        twins = [self.drilled(200), self.drilled(200)]
        with self.unmeasured(*twins), mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.number(*twins), ["1", "2"])
        told = sorted(call.args[0] for call in warning.call_args_list)
        self.assertEqual(told, [UNMEASURED.format(piece.Label) for piece in twins])

    def test_one_with_no_other_like_it_needs_no_measure(self):
        alone, other = self.drilled(100), self.drilled(200)
        with self.unmeasured(alone), mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.number(alone, other), ["1", "2"])
        warning.assert_not_called()

    def test_small_holes_at_a_corner_of_the_face_never_stop_the_numbering(self):
        """1 mm holes at a vertex: OCC gives no shape for what they take off, or a solid without volume (L-T7e.2)."""
        cases = (
            ("Null shape", [101.8708, (245.0379, 61.7937, 0), 197.0192], "Face12", "Vertex21"),
            ("a solid without volume", [100, (100, 90, 0), 150], "Face12", "Vertex21"),
            ("a solid without volume", [(500, 90, 0)], "Face15", "Vertex30"),
        )
        for reason, steps, face, vertex in cases:
            with self.subTest(reason, bends=len(steps)):
                twins = [make_drill_hole((self.bent(steps), face), vertex, doc=self.doc) for _ in range(2)]
                for hole in twins:
                    hole.Diameter = 1.0
                other = self.bent(steps)
                self.doc.recompute()
                self.assertEqual([hole.getStatusString() for hole in twins], ["Valid"] * 2)
                with mock.patch.object(App.Console, "PrintWarning") as warning:
                    ids = self.number(other, *twins)
                told = sorted(call.args[0] for call in warning.call_args_list)
                if told:
                    self.assertEqual(ids, ["1", "2", "3"])
                    named = [UNMEASURED.format(hole.Label).replace("Null shape", reason) for hole in twins]
                    self.assertEqual(told, sorted(named))
                else:  # An OCC that measures them.
                    self.assertEqual(ids, ["1", "2", "2"])

    def test_one_in_error_with_no_other_like_it_is_still_named(self):
        lost, sound = (self.cutout(self.bent([(radius, 90, 0)]), TestCutPieces.MIDDLE) for radius in (500, 500))
        self.doc.removeObject(lost.Sketch.Name)
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.measured(lost, sound), (["1", "2"], []))
        warning.assert_called_once_with(WARNING.format(lost.Label, f"{lost.Label}: its sketch is gone"))


class TestSquareEnds(BentListCase):
    def test_square_ends_at_once(self):
        pieces = {
            "arc": self.bent([(500, 90, 0)]),
            "chain": self.bent(SPACE, ANGLE),
            "closed": self.make(self.sketch(FRAME)),
        }
        for name, piece in pieces.items():
            with self.subTest(name):
                with mock.patch.object(cut_ends_module, "_section", return_value=None) as sliced:
                    self.assertEqual(cut_ends(piece), ("0.0", "0.0", ""))
                    sliced.assert_not_called()
                    cut_ends(self.straight(500))
                    sliced.assert_called_once()


class TestSections(BentListCase):
    def test_a_custom_section_with_a_hole_to_one_side(self):
        """The hole nearer the inside of the bend or nearer its outside: two pieces."""
        section, path = self.custom_section(), self.sketch(BEND)
        pieces = []
        for turn in (0, 0, 180):
            profile = self.custom(path, section)
            profile.RotationAngle = turn
            self.doc.recompute()
            self.assertEqual(profile.getStatusString(), "Valid")
            pieces.append(profile)
        self.assert_same(True, *pieces[:2])
        self.assert_same(False, *pieces[1:])


class TestStock(BentListCase):
    def test_a_bent_piece_takes_its_developed_length_of_the_bar(self):
        arcs = [self.bent([(500, 90, 0)]) for _ in range(2)]  # 785.4 mm, 707.1 from end to end.
        _, cuts = self.lists(*arcs, stock_length=1573.0)
        self.assertTrue(cell(cuts, "A2").endswith("used = 1572.8, left = 0.2"), cell(cuts, "A2"))
        _, cuts = self.lists(*arcs, stock_length=1572.0)
        self.assertTrue(cell(cuts, "A2").endswith("used = 786.4, left = 785.6 ×2 bars"), cell(cuts, "A2"))
        with self.assertRaisesRegex(ValueError, r"Can't fit .* \(785\.4\) in 760"):
            self.lists(arcs[0], stock_length=760.0)


class TestPiecesInError(BentListCase):
    def test_a_profile_in_error_is_told(self):
        sketch = self.sketch(BEND)
        chain, sound = self.make(sketch), self.straight(500)
        length = f"{chain.Length.Value:.1f}"
        sketch.delGeometry(1)
        self.doc.recompute()
        self.assertFalse(chain.isValid())
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            bom, _ = self.lists(chain, sound)
        warning.assert_called_once_with(WARNING.format(chain.Label, chain.getStatusString()))
        self.assertEqual(self.rows(bom, 3, "E"), [["500.0"], [length]])

    def assert_listed_in_error(self, make, lose, recompute):
        """A piece of ``make`` that ``lose`` leaves without its path: in every list, told, and no other's equal."""
        lost, sound = make(), make()
        length, bends = f"{lost.Length.Value:.1f}", bends_text(bent_shape(lost))
        lose(lost)
        if recompute:
            self.doc.recompute()
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            self.assertEqual(self.number(lost, sound), ["1", "2"])
        self.assert_told(warning, lost)
        with mock.patch.object(App.Console, "PrintWarning") as warning:
            bom, cuts = self.lists(lost, sound)
        self.assert_told(warning, lost)
        self.assertEqual(self.rows(bom, 3, "EJO"), [[length, "1", bends]] * 2)
        # Without its custom section a piece is in a block of its own.
        rows = [row for row in self.column(cuts, "I") if row > 1]
        self.assertEqual(
            [[f"{float(cell(cuts, f'D{row}')):.1f}", cell(cuts, f"I{row}")] for row in rows], [[length, bends]] * 2
        )
        with (
            mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view),
            mock.patch.object(App.Console, "PrintWarning") as warning,
        ):
            rows, _, _ = table_rows([[lost, sound]])
        self.assert_told(warning, lost)
        self.assertEqual([(row[0], row[3], row[6]) for row in rows], [("1", length, bends), ("2", length, bends)])

    def assert_told(self, warning, piece):
        warning.assert_called_once()
        start, end = WARNING.split("({})")
        text = warning.call_args.args[0]
        self.assertTrue(text.startswith(start.format(piece.Label)) and text.endswith(end), text)

    def test_a_piece_without_its_path_is_listed_in_error(self):
        def delete(piece):
            self.doc.removeObject(piece.Target[0].Name)

        def clear(piece):
            piece.Target = None

        for name, steps in (("arc", [(500, 90, 0)]), ("chain", SPACE)):
            for lose in (delete, clear):
                # An arc without its path is recomputed as a valid straight profile (profile.bent_path): see below.
                for recompute in (False, True) if name == "chain" else (False,):
                    with self.subTest(name, lose=lose.__name__, recompute=recompute):
                        self.assert_listed_in_error(lambda: self.bent(steps), lose, recompute)

    def test_an_arc_recomputed_without_its_path_does_not_stop_the_lists(self):
        lost, sound = self.bent([(500, 90, 0)]), self.bent([(500, 90, 0)])
        lost.Target = None
        self.doc.recompute()
        self.assertEqual(self.number(lost, sound), ["1", "2"])
        self.assertEqual(self.rows(self.lists(lost, sound)[0], 3, "EJ"), [["785.4", "1"]] * 2)

    def test_a_cutout_over_a_piece_without_its_path_is_listed_in_error(self):
        def make():
            return self.cutout(self.bent([(500, 90, 0)]), TestCutPieces.MIDDLE)

        def clear(cut):
            cut.baseObject[0].Target = None

        self.assert_listed_in_error(make, clear, False)

    def test_a_bent_piece_without_its_custom_section_is_listed_in_error(self):
        def make():
            return self.custom(self.sketch(BEND), self.custom_section())

        def delete(piece):
            self.doc.removeObject(piece.CustomProfile.Name)

        self.assert_listed_in_error(make, delete, False)


if __name__ == "__main__":
    unittest.main()
