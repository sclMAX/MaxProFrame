"""Bevels at the straight ends of a bent piece: the same end as on a straight profile (curved profiles T5a, S7, S4)."""

import itertools
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
import Sketcher
from test_bent_cut_list import PIPE, SPACE, BentListCase, mirrored, superpose
from test_profile_chain import ANGLE, BEND, FRAME, TEARDROP, TUBE, flipped, line

from freecad.maxproframe import profile_factory
from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.describe import describe
from freecad.maxproframe.piece_table import table_rows
from freecad.maxproframe.profile_chain import apart, group_edges

SPLIT = {"BevelACutY": 35.0, "BevelACutX": -20.0, "BevelBCutY": 25.0, "BevelBCutX": 40.0}
# With sharp corners: the angles of a straight tube with rounded ones are not read when its cut is compound.
SHARP = {"family": "Square Hollow", "dims": {"width": 40.0, "height": 40.0, "thickness": 3.0}}
COMBINED = {"BevelStartCut": 35.0, "BevelStartRotate": 50.0, "BevelEndCut": -25.0, "BevelEndRotate": 40.0}
CUSTOM = "custom"
# A section off its path every way it can be.
OFF = {"alignment": ("Left", "Top"), "offset_x": 7.0, "offset_y": -4.0, "rotation": 25.0, "mirror_h": True}
TILTS = {
    "flat": App.Rotation(),
    "x 30": App.Rotation(App.Vector(1, 0, 0), 30),
    "x 130": App.Rotation(App.Vector(1, 0, 0), 130),
    "vertical": App.Rotation(App.Vector(1, 0, 0), 90),
    "skew": App.Rotation(App.Vector(1, 2, 3), 77),
}
FLAT = [120, (100, 90, 0), 200]


# The ends of TEARDROP meet square at its corner.
MITER = {"BevelACutY": 45.0, "BevelBCutY": 45.0}


class BevelCase(BentListCase):
    def pieces(self, path, one_piece, section=TUBE, combined=False, **placing):
        """The bent piece over ``path``, or the pieces to weld, in its order from end A to end B."""
        if section != CUSTOM and not combined:
            made = profile_factory.make_profile([(path, [])], **section, one_piece=one_piece, **placing)
        else:
            edges = [(f"Edge{i}", edge) for i, edge in enumerate(path.Shape.Edges, 1)]
            pieces = group_edges(edges)[0]
            pieces = pieces if one_piece else apart(edges, pieces)
            size = {"width": 60.0, "height": 30.0} if section == CUSTOM else section["dims"]
            family = "Custom Profile" if section == CUSTOM else section["family"]
            custom = self.custom_section() if section == CUSTOM else None
            made = [
                profile_factory.build_profile(
                    self.doc, "Piece", path, piece, material="", family=family, catalog_family=family, size="",
                    dims=dict(dict.fromkeys(profile_factory.DIM_NAMES, 0.0), **size), make_fillet=False,
                    custom_profile=custom, combined_bevel=combined,
                )
                for piece in pieces
            ]  # fmt: skip
        self.doc.recompute()
        self.assertEqual({piece.getStatusString() for piece in made}, {"Valid"})
        return made

    def assert_ends_of_straights(self, path, section=TUBE, bevels=SPLIT, offsets=(0, 0), **placing):
        """The bent piece with ``bevels`` is the pieces to weld with them at its ends, which are straight profiles."""
        combined = bevels is COMBINED
        (bent,) = self.pieces(path, True, section, combined, **placing)
        welded = self.pieces(path, False, section, combined, **placing)
        names = [piece.Target[1][0] for piece in welded]
        welded = [welded[names.index(name)] for name in bent.Target[1]]
        ends = [("A", welded[0]), ("B", welded[-1])]
        for (name, piece), offset in zip(ends, offsets):
            self.assertFalse(hasattr(piece, "BendRadius"))
            for obj in (bent, piece):
                setattr(obj, f"Offset{name}", offset)
        start = [name for name in bevels if "ACut" in name or "Start" in name]
        for prop, value in bevels.items():
            for obj in (bent, welded[0] if prop in start else welded[-1]):
                setattr(obj, prop, value)
        self.doc.recompute()
        self.assertEqual(bent.getStatusString(), "Valid")
        self.assertTrue(bent.Shape.isValid())
        self.assertEqual(len(bent.Shape.Solids), 1)
        for name, piece in ends:
            if bevels is not MITER:  # Its two ends touch: OCC compares no solid with it.
                self.assertLess(piece.Shape.cut(bent.Shape).Volume, 1e-3 * piece.Shape.Volume, name)
            ahead = piece.Placement.Rotation.multVec(App.Vector(0, 0, 1))
            (cut,) = (
                face for face in piece.Shape.Faces
                if isinstance(face.Surface, Part.Plane) and 1e-6 < abs(face.normalAt(0, 0).dot(ahead)) < 1 - 1e-6
            )  # fmt: skip
            same = [
                face for face in bent.Shape.Faces
                if isinstance(face.Surface, Part.Plane) and abs(face.Area - cut.Area) < 1e-5 * cut.Area
                and (face.CenterOfMass - cut.CenterOfMass).Length < 1e-5
                and (face.normalAt(0, 0) - cut.normalAt(0, 0)).Length < 1e-7
            ]  # fmt: skip
            self.assertTrue(same, name)
            for vertex in cut.Vertexes:
                self.assertLess(same[0].distToShape(vertex)[0], 1e-5, (name, tuple(vertex.Point)))
        whole = sum(piece.Shape.Volume for piece in welded)
        self.assertAlmostEqual(bent.Shape.Volume / whole, 1, places=6)
        return bent

    def beveled(self, steps, section=TUBE, place=App.Placement(), offsets=(0, 0), placing=None, **bevels):
        piece = self.bent(steps, section, place, **(placing or {}))
        piece.OffsetA, piece.OffsetB = offsets
        for prop, value in bevels.items():
            setattr(piece, prop, value)
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")
        return piece


class TestSameEndAsAStraight(BevelCase):
    """Rules 2 and 8: the two modes, one bent piece and the pieces to weld, have the same beveled ends."""

    def test_tilts_and_senses(self):
        edges = [curve.toShape() for curve in BEND]
        for (name, tilt), senses in itertools.product(TILTS.items(), ((), (0, 2), (0, 1, 2))):
            for section in (TUBE, ANGLE):
                with self.subTest(tilt=name, senses=senses, section=section["family"]):
                    path = self.path([flipped(edge) if i in senses else edge for i, edge in enumerate(edges)])
                    path.Placement = App.Placement(App.Vector(10, -20, 30), tilt)
                    self.assert_ends_of_straights(path, section, **OFF)

    def test_a_sketch(self):
        for name, tilt in TILTS.items():
            with self.subTest(tilt=name):
                sketch = self.sketch((line(300, 0, 0, 0), *BEND[1:]))
                sketch.Placement = App.Placement(App.Vector(10, -20, 30), tilt)
                self.doc.recompute()
                self.assert_ends_of_straights(sketch, ANGLE, rotation=90.0)

    def test_a_path_in_space(self):
        """Bends in two planes, both senses of the path; sections with and without symmetry, and a custom one."""
        for steps, section in itertools.product((SPACE, SPACE[::-1]), (TUBE, ANGLE, PIPE, CUSTOM)):
            with self.subTest(steps=steps, section=section):
                self.assert_ends_of_straights(self.route(steps), section, **({} if section == CUSTOM else OFF))

    def test_a_combined_bevel_that_is_only_rotated_is_square(self):
        (arc,) = self.pieces(self.route([(500, 90, 0)]), True, ANGLE, True)
        volume = arc.Shape.Volume
        arc.BevelStartRotate = arc.BevelEndRotate = 20.0
        self.doc.recompute()
        self.assertEqual(arc.getStatusString(), "Valid")
        self.assertAlmostEqual(arc.Shape.Volume, volume, places=4)

    def test_combined_bevels(self):
        self.assert_ends_of_straights(self.route(SPACE), ANGLE, COMBINED)

    def test_offsets_move_the_cut(self):
        self.assert_ends_of_straights(self.route(SPACE), ANGLE, offsets=(35, -45))

    def test_a_straight_end_drawn_as_several_edges(self):
        split, whole = (self.beveled(steps, ANGLE, **SPLIT) for steps in ([10, 20, 90, *FLAT[1:]], FLAT))
        self.assertAlmostEqual(split.Length.Value, whole.Length.Value, places=5)
        self.assertLess(split.Shape.cut(whole.Shape).Volume + whole.Shape.cut(split.Shape).Volume, 1e-3)


class TestTheCutStaysAtItsEnd(BevelCase):
    """Rule 3."""

    # The last leg comes down to the first one: ``gap`` mm from its side.
    @staticmethod
    def hook(gap):
        return [300, (50, 90, 0), 100, (50, 90, 0), 150, (50, 90, 0), 130 - gap]

    def test_a_leg_beside_the_end_is_not_cut(self):
        for steps in ([300, (30, 180, 0), 100], [100, (30, 180, 0), 300], self.hook(15)):
            for sign in (1, -1):
                bevels = {name: sign * 30.0 for name in ("BevelACutX", "BevelBCutY")}
                with self.subTest(steps=steps, sign=sign):
                    self.assert_ends_of_straights(self.route(steps), TUBE, bevels)

    def test_a_tip_that_goes_into_another_leg_is_refused(self):
        piece = self.beveled(self.hook(5), BevelACutY=10.0)
        volume = piece.Shape.Volume
        for prop in ("BevelACutY", "BevelACutX"):  # The tip on the side of the first leg, or over all its width.
            piece.BevelACutY, piece.BevelACutX = 0.0, 0.0
            setattr(piece, prop, 45.0)
            self.doc.recompute()
            self.assertEqual(
                piece.getStatusString(),
                f"{piece.Label}: its path crosses or overlaps itself: the bent piece goes through Edge7 and Edge1",
            )
            self.assertAlmostEqual(piece.Shape.Volume, volume, places=4)

    def test_the_two_ends_of_a_loop_may_overlap_at_its_corner(self):
        self.assert_ends_of_straights(self.sketch(TEARDROP), TUBE, MITER)

    def test_a_loop_whose_ends_are_drawn_as_several_edges(self):
        """Its tips go into each other at the corner, as they may with one edge per end."""
        split = []
        for edge in TEARDROP:
            if isinstance(edge, Part.LineSegment):
                middle = (edge.StartPoint + edge.EndPoint) * 0.5
                split += [Part.LineSegment(edge.StartPoint, middle), Part.LineSegment(middle, edge.EndPoint)]
            else:
                split.append(edge)
        volumes = []
        for curves in (TEARDROP, split):
            (piece,) = self.pieces(self.sketch(curves), True)
            piece.BevelACutY = piece.BevelBCutY = 45.0
            self.doc.recompute()
            self.assertEqual(piece.getStatusString(), "Valid")
            volumes.append(piece.Shape.Volume)
        self.assertAlmostEqual(*volumes, places=3)


class TestStraightTooShort(BevelCase):
    """Rule 4 (L42)."""

    def state(self, piece):
        return (
            piece.Shape.Volume, piece.Length.Value, piece.ProfileLength, piece.ApproxWeight, piece.Price,
            piece.CuttingAngleA, piece.CuttingAngleB,
        )  # fmt: skip

    def assert_refused(self, piece, message, **values):
        """``values`` set on ``piece`` are an error with ``message``; the piece stays as it was, and comes back."""
        before = self.state(piece)
        old = {prop: getattr(piece, prop) for prop in values}
        for prop, value in values.items():
            setattr(piece, prop, value)
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), f"{piece.Label}: {message}")
        self.assertEqual(self.state(piece), before)
        for prop, value in old.items():
            setattr(piece, prop, value)
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")
        for value, expected in zip(self.state(piece), before):
            self.assertAlmostEqual(value, expected, places=4) if isinstance(value, float) else None

    def too_deep(self, end, depth, straight):
        return (
            f"the bevel at end {end} goes {depth} mm into the piece, which has {straight} mm of straight there: "
            "a bevel is cut on a straight run only, make it longer"
        )

    def test_an_end_that_finishes_in_a_bend(self):
        arc = self.bent([(500, 90, 0)])
        for end in "AB":
            self.assert_refused(arc, self.too_deep(end, 20, 0), **{f"Bevel{end}CutX": 45.0})
        chain = self.bent([(100, 90, 0), 200])
        first = chain.Target[1][0]  # The arc is Edge1.
        end = "A" if first == "Edge1" else "B"
        self.assert_refused(chain, self.too_deep(end, 20, 0), **{f"Bevel{end}CutY": -45.0})

    def test_a_bevel_deeper_than_the_straight(self):
        piece = self.bent([15, (100, 90, 0), 200])
        end = "A" if piece.Target[1][0] == "Edge1" else "B"
        bevel, offset = f"Bevel{end}CutY", f"Offset{end}"
        self.assert_refused(piece, self.too_deep(end, 20, 15), **{bevel: 45.0})
        # The offset counts in the straight, which the cut may take up whole.
        self.assert_refused(piece, self.too_deep(end, 20, 19), **{bevel: 45.0, offset: 4.0})
        setattr(piece, offset, 5.0)
        setattr(piece, bevel, 45.0)
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")
        self.assertTrue(piece.Shape.isValid())
        self.assert_refused(piece, self.too_deep(end, 20, 18), **{offset: 3.0})

    def test_the_joint_of_a_closed_piece_takes_no_bevel(self):
        frame = self.make(self.sketch(FRAME))
        for end in "AB":
            message = f"its path is closed: its two ends meet at one joint, where a bevel at end {end} cannot be cut"
            self.assert_refused(frame, message, **{f"Bevel{end}CutY": 30.0})

    def test_a_sketch_edited_too_short_and_long_again(self):
        self.doc.UndoMode = 1
        sketch = self.sketch(BEND)
        piece = self.make(sketch)
        piece.BevelACutY, piece.BevelBCutX = 45.0, 30.0
        self.doc.recompute()
        before = self.state(piece)

        for constraint in (
            ("Distance", 2, 200), ("Coincident", 0, 1, -1, 1), ("Horizontal", 0), ("Tangent", 0, 2, 1, 1),
            ("Tangent", 1, 2, 2, 1), ("Vertical", 2), ("Distance", 0, 300), ("Radius", 1, 100),
        ):  # fmt: skip
            sketch.addConstraint(Sketcher.Constraint(*constraint))

        def straight(size):
            sketch.setDatum(0, size)
            self.doc.recompute()

        self.doc.openTransaction("short")
        straight(10)
        self.doc.commitTransaction()
        self.assertEqual(piece.getStatusString(), f"{piece.Label}: {self.too_deep('A', 20, 10)}")
        for value, expected in zip(self.state(piece)[:5], before):
            self.assertAlmostEqual(value, expected, places=6)
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual((piece.getStatusString(), self.state(piece)[-2:]), ("Valid", before[-2:]))
        self.doc.redo()
        self.doc.recompute()
        self.assertFalse(piece.isValid())
        straight(200)
        self.assertEqual(piece.getStatusString(), "Valid")
        self.assertAlmostEqual(piece.Shape.Volume, before[0], places=3)
        self.assertAlmostEqual(piece.Length.Value, before[1], places=5)


class TestLengthAndLists(BevelCase):
    """Rules 5 and 6: a bent piece is, before it is bent, the straight bar of its developed length."""

    CUTS = (
        {"BevelACutY": 45.0, "BevelBCutY": 45.0},
        {"BevelACutY": 12.0, "BevelBCutY": -12.0},
        {"BevelBCutX": 30.0},
        {"BevelACutY": 30.0, "BevelBCutX": 20.0},
        SPLIT,
        {},
    )

    def test_length_weight_and_angles_are_those_of_the_straight_bar(self):
        for section, placing in ((SHARP, {}), (ANGLE, OFF), (PIPE, {})):
            for steps, cuts in itertools.product((FLAT, SPACE), self.CUTS):
                if section == PIPE and cuts not in self.CUTS[::5]:
                    continue  # Below: a straight pipe is measured along the seam of its faces, not tip to tip.
                with self.subTest(section=section, steps=steps, cuts=cuts):
                    piece = self.beveled(steps, section, placing=placing, **cuts)
                    bar = self.doc.addObject("Part::Line", "Bar")
                    bar.X2, bar.Y2, bar.Z2 = piece.ProfileLength, 0, 0
                    (straight,) = profile_factory.make_profile([(bar, [])], **section, **placing)
                    for prop, value in cuts.items():
                        setattr(straight, prop, value)
                    self.doc.recompute()
                    for prop in ("ProfileLength", "ApproxWeight", "Price"):
                        self.assertAlmostEqual(getattr(piece, prop), getattr(straight, prop), places=5)
                    self.assertAlmostEqual(piece.Length.Value, straight.Length.Value, places=5)
                    self.assertAlmostEqual(piece.Shape.Volume / straight.Shape.Volume, 1, places=7)
                    self.assertEqual(cut_ends(piece), cut_ends(straight))
                    angles = [(p.CuttingAngleA, p.CuttingAngleB) for p in (piece, straight)]
                    self.assertEqual(*angles)

    def test_a_round_piece_is_taped_tip_to_tip(self):
        for axis, other in itertools.product("XY", (45.0, -45.0)):
            piece = self.beveled(FLAT, PIPE, **{f"BevelACut{axis}": 45.0, f"BevelBCut{axis}": other})
            self.assertAlmostEqual(piece.Length.Value, piece.ProfileLength + 40, places=5)

    def test_every_list_shows_the_cuts(self):
        piece = self.beveled(FLAT, BevelACutY=45.0, BevelBCutY=-45.0)
        plain = self.bent(FLAT)
        self.assertEqual(self.number(piece, plain), ["1", "2"])
        length = f"{piece.ProfileLength:.1f}"
        bom, cuts = self.lists(piece, plain)
        bends = "R100.0 90.0°"
        expected = [["1", length, "45.0 <40", "45.0 <40", "/_/", bends], ["2", length, "0.0", "0.0", "", bends]]
        self.assertEqual(sorted(self.rows(bom, 3, "BEFGHO")), expected)
        self.assertEqual(sorted(self.rows(cuts, 2, "CDEFGI")), expected)
        with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
            rows, _, _ = table_rows([[piece, plain]])
        self.assertEqual([[row[0], *row[3:]] for row in rows], [[*row[:4], row[5]] for row in expected])

    def test_a_refused_bevel_is_not_listed(self):
        piece = self.beveled(FLAT, BevelACutY=30.0)
        self.assertEqual(cut_ends(piece), ("30.0 <40", "0.0", "|_/"))
        piece.OffsetA, piece.BevelACutY = -185.0, 45.0
        self.doc.recompute()
        self.assertFalse(piece.isValid())
        self.assertEqual(cut_ends(piece), ("30.0", "0.0", ""))

    def test_describe_tells_the_bevels(self):
        piece = self.beveled(FLAT, **SPLIT)
        self.assertEqual(
            describe(piece)["ends"],
            {
                end: [{"type": "bevel", "by": {"name": piece.Name, "label": piece.Label}, "angle_y": y, "angle_x": x}]
                for end, y, x in (("A", 35.0, -20.0), ("B", 25.0, 40.0))
            },
        )


class TestSamePiece(BevelCase):
    """Rule 6: the solids say which pieces are the same, moved or turned end for end but never mirrored."""

    AWAY = App.Placement(App.Vector(700, -300, 50), App.Rotation(App.Vector(1, 2, 3), 160))

    def assert_ids_of_the_solids(self, pieces):
        same = [[superpose(a.Shape, b.Shape) for b in pieces] for a in pieces]
        ids = self.number(*pieces)
        self.assertEqual([[a == b for b in ids] for a in ids], same, ids)
        for piece in pieces:
            piece.PID = "7"
        bom, cuts = self.lists(*pieces, stock_length=20000.0)  # One bar.
        counts = sorted(str(ids.count(pid)) for pid in set(ids))
        self.assertEqual(sorted(row[0] for row in self.rows(bom, 3, "J")), counts)
        self.assertEqual(sorted(row[0] for row in self.rows(cuts, 2, "H")), counts)
        return len(set(ids))

    def test_a_flat_piece_turned_end_for_end(self):
        cuts = [{f"Bevel{end}Cut{axis}": angle} for end in "AB" for axis in "XY" for angle in (30.0, -30.0)]
        cuts += [{"BevelACutY": 30.0, "BevelBCutY": 20.0}, {"BevelACutY": 20.0, "BevelBCutY": 30.0}, {}]
        pieces = [self.beveled([200, (100, 90, 0), 200], **cut) for cut in cuts]
        # Eight single bevels, two by two the same piece turned over; 30 and 20, turned over too; and square.
        self.assertEqual(self.assert_ids_of_the_solids(pieces), 6)

    def test_a_piece_in_space_and_its_mirror_image(self):
        for section in (TUBE, ANGLE):
            with self.subTest(section=section["family"]):
                pieces = [
                    self.beveled(steps, section, place, **cut)
                    for cut in ({"BevelACutY": 30.0}, {"BevelACutX": 30.0}, {"BevelACutX": -30.0})
                    for steps, place in ((SPACE, App.Placement()), (SPACE, self.AWAY), (mirrored(SPACE), self.AWAY))
                ]
                self.assert_ids_of_the_solids(pieces)

    def test_the_same_cut_drawn_another_way(self):
        """Turned a quarter turn and cut about the other axis; and on a path along another side of the section."""
        first = self.beveled(FLAT, BevelACutY=30.0)
        turned = self.beveled(FLAT, placing={"rotation": 90.0}, BevelACutX=30.0)
        other = self.beveled(FLAT, placing={"rotation": 90.0}, BevelACutX=-30.0)
        self.assertEqual(self.assert_ids_of_the_solids([first, turned, other]), 2)
        # A path on the inner side of the tube, 20 mm from its middle.
        side = self.beveled([120, (80, 90, 0), 200], placing={"alignment": ("Left", "Center")}, BevelACutY=30.0)
        self.assertAlmostEqual(side.BendRadii[0], 100, places=6)
        self.assertFalse(superpose(first.Shape, side.Shape))
        self.assertEqual(len(set(self.number(first, side))), 2)
        slant = side.Length.Value - first.Length.Value
        side.OffsetA = -slant
        self.doc.recompute()
        self.assertEqual(self.assert_ids_of_the_solids([first, side]), 1)

    def test_square_ends_keep_their_ids(self):
        plain, zero = self.bent(SPACE, ANGLE), self.beveled(SPACE, ANGLE, self.AWAY, BevelACutY=0.0)
        self.assert_same(True, plain, zero)


class TestSavedAndUndone(BevelCase):
    def values(self, piece):
        return piece.Length.Value, piece.ApproxWeight, piece.Shape.Volume, len(piece.Shape.Faces)

    def test_reopened(self):
        piece = self.beveled(SPACE, ANGLE, **SPLIT)
        self.assertGreater(piece.Length.Value, piece.ProfileLength + 1)
        expected, angles, name = self.values(piece), cut_ends(piece), piece.Name
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        file = os.path.join(folder, "beveled.FCStd")
        self.doc.saveAs(file)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(file)
        opened = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(opened) if opened in App.listDocuments() else None)
        piece = self.doc.getObject(name)
        for recompute in (False, True):
            if recompute:
                piece.touch()
                self.doc.recompute()
            self.assertEqual(piece.getStatusString(), "Valid")
            for value, wanted in zip(self.values(piece), expected):
                self.assertAlmostEqual(value, wanted, places=5)
            self.assertEqual(cut_ends(piece), angles)

    def test_undo_and_redo(self):
        piece = self.bent(SPACE, ANGLE)
        square = self.values(piece)
        self.doc.UndoMode = 1
        self.doc.openTransaction("bevel")
        piece.BevelACutY = 30.0
        self.doc.recompute()
        self.doc.commitTransaction()
        cut = self.values(piece)
        self.assertGreater(cut[0], square[0] + 1)
        for step, expected in ((self.doc.undo, square), (self.doc.redo, cut)):
            step()
            self.doc.recompute()
            for value, wanted in zip(self.values(piece), expected):
                self.assertAlmostEqual(value, wanted, places=5)


if __name__ == "__main__":
    unittest.main()
