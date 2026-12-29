"""End Miter at the straight ends of a bent piece: the one of a straight profile there (curved profiles T5b, S7, S4)."""

import itertools
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
import Sketcher
from miter_helpers import keep_auto_preview
from test_bent_bevels import COMBINED, FLAT, OFF, SHARP, TILTS, BevelCase
from test_bent_cut_list import PIPE, SPACE, mirrored, superpose
from test_profile_chain import ANGLE, BEND, FRAME, PICK, REFUSED, TEARDROP, TUBE, line

from freecad.maxproframe import profile_factory
from freecad.maxproframe.create_end_miter_tool import EndMiterTaskPanel, make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.describe import describe
from freecad.maxproframe.piece_table import table_rows
from freecad.maxproframe.populate_ids import bent_shape

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)


class MiterCase(BevelCase):
    def bar(self, start, end, section=TUBE, **placing):
        path = self.doc.addObject("Part::Feature", "Bar")
        path.Shape = Part.makeLine(start, end)
        (bar,) = profile_factory.make_profile([(path, [])], **section, **placing)
        self.doc.recompute()
        return bar

    def miter(self, body, *others, **options):
        made = make_end_miter_profile(body, list(others), **options)
        self.doc.recompute()
        self.assertEqual(made.getStatusString(), "Valid")
        self.assertTrue(made.Shape.isValid())
        self.assertEqual(len(made.Shape.Solids), 1)
        return made

    def cuts(self, piece):
        """Those the lists read, to the decimals every platform agrees on."""
        ends = bent_shape(piece).readings[0].cuts
        return [[(round(c.real, 9) + 0.0, round(c.imag, 9) + 0.0, round(past, 9)) for c, past in end] for end in ends]

    def tips(self, piece):
        """(point, outward direction) of the ends A and B of the path of the bent ``piece``."""
        names, edges = piece.Target[1], piece.Target[0]
        first, last = (edges.getSubObject(names[at]) for at in (0, -1))
        points = [[vertex.Point for vertex in edge.Vertexes] for edge in (first, last)]
        inner = [min(ends, key=lambda p: edge.distToShape(Part.Vertex(p))[0]) for ends, edge in
                 zip(points, (edges.getSubObject(names[1]), edges.getSubObject(names[-2])))]  # fmt: skip
        outer = [max(ends, key=lambda p: (p - joint).Length) for ends, joint in zip(points, inner)]
        return [(end, (end - joint).normalize()) for end, joint in zip(outer, inner)]

    def posts(self, piece, turn=65, section=TUBE):
        """A bar from each end of ``piece``, ``turn`` degrees out of line with it."""
        made = []
        for end, ahead in self.tips(piece):
            side = ahead.cross(App.Vector(0.3, 0.2, 1)).normalize()
            made.append(self.bar(end, end + App.Rotation(side, turn).multVec(ahead) * 400, section))
        return made

    def same(self, a, b, tolerance=1e-6):
        self.assertAlmostEqual(a.Volume / b.Volume, 1, delta=tolerance)
        self.assertLess(a.cut(b).Volume + b.cut(a).Volume, 1e-4 * a.Volume)

    def assert_miters_of_straights(self, path, section=TUBE, options={}, turn=65, combined=False, props={}, **placing):
        """The bent piece mitered at both ends is the pieces to weld with each its own miter; and so its boundaries."""
        (bent,) = self.pieces(path, True, section, combined, **placing)
        welded = self.pieces(path, False, section, combined, **placing)
        names = [piece.Target[1][0] for piece in welded]
        welded = [welded[names.index(name)] for name in bent.Target[1]]
        for name, value in props.items():
            for piece in (bent, welded[-1 if name[5] == "B" or name.startswith(("OffsetB", "BevelEnd")) else 0]):
                setattr(piece, name, value)
        posts = self.posts(bent, turn)
        whole = self.miter(bent, *posts, **options)
        ends = [self.miter(piece, post, **options) for piece, post in zip((welded[0], welded[-1]), posts)]
        for end in ends:
            self.assertLess(end.Shape.cut(whole.Shape).Volume, 1e-5 * end.Shape.Volume)
            for face in end.Shape.Faces:
                if face.Surface.TypeId != "Part::GeomPlane":
                    continue
                normal, axis = face.normalAt(0, 0), end.TrimmedBody.Placement.Rotation.multVec(Z)
                if 1e-6 < abs(normal.dot(axis)) < 1 - 1e-6:
                    self.assertTrue(
                        [other for other in whole.Shape.Faces if abs(other.Area - face.Area) < 1e-4 * face.Area
                         and (other.CenterOfMass - face.CenterOfMass).Length < 1e-4]
                    )  # fmt: skip
        total = sum(piece.Shape.Volume for piece in (*ends, *welded[1:-1]))
        self.assertAlmostEqual(whole.Shape.Volume / total, 1, places=6)
        for post, piece in zip(posts, (welded[0], welded[-1])):
            self.same(self.miter(post, bent, **options).Shape, self.miter(post, piece, **options).Shape)
        return whole


class TestSameMiterAsAStraight(MiterCase):
    """Rules 1, 2 and 6: the body and the boundary, against the pieces of ``one_piece=False``."""

    def test_tilts_senses_and_sections(self):
        for (name, tilt), steps in itertools.product(TILTS.items(), (FLAT, SPACE, SPACE[::-1])):
            for section in (TUBE, ANGLE):
                with self.subTest(tilt=name, steps=steps, section=section["family"]):
                    path = self.route(steps, App.Placement(App.Vector(10, -20, 30), tilt))
                    self.assert_miters_of_straights(path, section, **OFF)

    def test_gap_extension_and_angles(self):
        path = self.route(SPACE)
        for options in ({"gap": 4.0}, {"extend": False}, {"extend": False, "gap": 3.0}):
            for turn, section in ((30, SHARP), (110, PIPE)):
                with self.subTest(options=options, turn=turn):
                    self.assert_miters_of_straights(path, section, options, turn)

    def test_an_end_with_an_offset_or_a_bevel(self):
        path = self.route(SPACE)
        self.assert_miters_of_straights(path, ANGLE, props={"OffsetA": 30.0, "OffsetB": 15.0})
        self.assert_miters_of_straights(path, SHARP, {"extend": False}, props={"OffsetA": -8.0, "BevelBCutY": 20.0})
        self.assert_miters_of_straights(path, SHARP, {"extend": False}, combined=True, props=COMBINED)

    def test_an_extended_end_goes_on_to_its_miter_from_wherever_it_ends(self):
        """Its own bevel and offset go with the end the miter replaces; the other end keeps its own."""
        plain, cut = self.bent(FLAT, SHARP), self.beveled(FLAT, SHARP, offsets=(-30, 0), BevelACutY=20.0)
        post = self.posts(plain)[0]
        self.same(self.miter(cut, post).Shape, self.miter(plain, post).Shape)

    def test_bent_with_bent(self):
        """Two corners of a ring of two U pieces: one boundary each, met at both ends."""
        u = [150, (60, 90, 0), 200, (60, 90, 0), 150]
        ends = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 1, 0), 90))
        first, second = self.bent(u), self.bent(u, place=ends)
        a, b = self.miter(first, second), self.miter(second, first)
        self.assertLess(a.Shape.common(b.Shape).Volume, 1e-3)
        # Each leg loses at one side what it gains at the other.
        for piece in (a, b):
            self.assertAlmostEqual(piece.Shape.Volume, first.Shape.Volume, places=2)
            self.assertAlmostEqual(piece.Length.Value, first.Length.Value + 40, places=4)
        self.assertAlmostEqual(a.Shape.distToShape(b.Shape)[0], 0, places=6)

    def test_a_bar_that_closes_a_bent_piece(self):
        """Met at both ends of both, also when they are near each other."""
        for width in (200, 40):
            u = self.bent([150, (60, 90, 0), width, (60, 90, 0), 150])
            (a, _), (b, _) = self.tips(u)
            bar = self.bar(a, b, SHARP)
            closed = self.miter(bar, u)
            self.assertAlmostEqual(closed.Length.Value, (a - b).Length + 40, places=4)
            self.assertAlmostEqual(self.miter(u, bar).Length.Value, u.Length.Value + 40, places=4)
            self.assertEqual([e[0]["type"] for e in describe(closed)["ends"].values()], ["miter", "miter"])

    def test_a_slanted_bar_that_closes_a_bent_piece_already_mitered(self):
        """The miter took the end at its sharp corner far past the bar: they meet there all the same."""
        u = self.bent([150, (60, 90, 0), 80, (60, 90, 0), 280])
        (a, _), (b, _) = self.tips(u)
        bar = self.bar(a, b)
        shapes = [self.miter(piece, other).Shape for piece, other in ((u, bar), (bar, u))]
        for piece, other, shape in ((u, bar, shapes[0]), (bar, u, shapes[1])):
            self.same(self.miter(piece, self.miter(other, piece)).Shape, shape)

    def test_two_boundaries_at_one_end(self):
        path = self.route(FLAT)
        (bent,), welded = self.pieces(path, True, SHARP), self.pieces(path, False, SHARP)
        (end, ahead), _ = self.tips(bent)
        straight = next(piece for piece in welded if piece.Target[1][0] == bent.Target[1][0])
        others = [self.bar(end, end + way * 300, SHARP) for way in (Z, ahead.cross(Z))]
        whole, part = self.miter(bent, *others), self.miter(straight, *others)
        self.assertLess(part.Shape.cut(whole.Shape).Volume, 1e-3)
        self.assertAlmostEqual(
            whole.Shape.Volume - bent.Shape.Volume, part.Shape.Volume - straight.Shape.Volume, places=2
        )
        stacked = self.miter(self.miter(bent, others[0]), others[1])
        self.same(stacked.Shape, whole.Shape)
        self.assertEqual(self.number(whole, stacked), ["1", "1"])
        self.assertEqual(self.number(whole, self.miter(bent, others[0])), ["1", "2"])


class TestOnlyItsEnd(MiterCase):
    """Rules 3 and 4."""

    def test_another_leg_in_the_miter_plane_is_not_cut(self):
        path = self.route([300, (30, 180, 0), 100])
        whole = self.assert_miters_of_straights(path, TUBE, turn=90)
        self.assertGreater(whole.Shape.Volume, 0)
        longer = self.route([100, (30, 180, 0), 300])
        self.assert_miters_of_straights(longer, TUBE, turn=-80)

    def assert_fails(self, obj, message):
        self.doc.recompute()
        self.assertFalse(obj.isValid())
        self.assertEqual(obj.getStatusString(), message)

    def test_an_end_in_a_bend(self):
        chain = self.bent([(100, 90, 0), 200])
        at = 0 if chain.Target[1][0] == "Edge1" else 1
        post = self.bar(App.Vector(), App.Vector(0, -300, 0))
        message = "{}: its end {} finishes in a bend: an end is cut on a straight run only, add one there"
        for miter in (make_end_miter_profile(chain, [post]), make_end_miter_profile(post, [chain])):
            self.assert_fails(miter, message.format(chain.Label, "AB"[at]))
        # At its other end it is mitered.
        end, ahead = self.tips(self.bent(FLAT))[0]
        self.miter(chain, self.posts(chain)[1 - at])

    def test_a_sketch_edited_too_short_and_long_again(self):
        sketch = self.sketch(BEND)
        piece, post = self.make(sketch), self.bar(X * 0, Y * 300)
        miter = self.miter(piece, post)
        volume = miter.Shape.Volume
        for constraint in (
            ("Distance", 2, 200), ("Coincident", 0, 1, -1, 1), ("Horizontal", 0), ("Tangent", 0, 2, 1, 1),
            ("Tangent", 1, 2, 2, 1), ("Vertical", 2), ("Distance", 0, 300), ("Radius", 1, 100),
        ):  # fmt: skip
            sketch.addConstraint(Sketcher.Constraint(*constraint))
        sketch.setDatum(0, 200)
        sketch.setDatum(6, 15)
        self.assert_fails(
            miter,
            f"{piece.Label}: the cut at end B goes 20 mm into the piece, which has 15 mm of straight there: "
            "an end is cut on a straight run only, make it longer",
        )
        sketch.setDatum(6, 300)
        self.doc.recompute()
        self.assertEqual(miter.getStatusString(), "Valid")
        self.assertAlmostEqual(miter.Shape.Volume, volume, places=3)

    def test_still_refused(self):
        """Rule 5: an arc alone, a loop with itself, a Link to a bent piece, the joint of a closed one."""
        post, arc, loop = self.bar(X * 0, Z * 300), self.bent([(300, 90, 0)]), self.make(self.sketch(TEARDROP))
        link = self.doc.addObject("App::Link", "Copy")
        link.LinkedObject = chain = self.bent(FLAT)
        self.doc.recompute()
        for body, other, bent in ((arc, post, arc), (post, arc, arc), (loop, loop, loop), (post, link, chain)):
            with self.assertRaises(ValueError) as caught:
                make_end_miter_profile(body, [other])
            self.assertEqual(str(caught.exception), f"{bent.Label} {REFUSED}")
        frame = self.make(self.sketch(FRAME))
        joint = frame.Placement.Base
        self.assert_fails(
            make_end_miter_profile(frame, [self.bar(joint, joint + Z * 300)]),
            f"{frame.Label}: its path is closed: its two ends meet at one joint, where no cut can be made",
        )

    def test_notch_and_a_bent_target_refuse_a_mitered_bent_piece(self):
        bent = self.bent(FLAT)
        miter, post = self.miter(bent, self.posts(bent)[0]), self.bar(Z * 0, Z * 300)
        for call, pairs, refusal in (
            (make_notch_profile, ((miter, post), (post, miter)), REFUSED),
            (lambda a, b: make_extend_cut_profile(a, (b, ())), ((post, miter),), PICK),
        ):
            for pair in pairs:
                with self.assertRaises(ValueError) as caught:
                    call(*pair)
                self.assertEqual(str(caught.exception), f"{bent.Label} {refusal}")


class TestLengthAndLists(MiterCase):
    """Rules 6, 7 and 8."""

    def test_the_values_are_those_of_the_straight_bar(self):
        for section, placing in ((SHARP, {}), (ANGLE, OFF)):
            for bevel in (0.0, 25.0):
                bent = self.beveled(FLAT, section, placing=placing, BevelBCutY=bevel)
                (end, ahead), _ = self.tips(bent)
                axis = bent.Placement.Rotation
                straight = self.bar(X * 0, X * bent.ProfileLength, section, **placing)
                straight.BevelBCutY = bevel
                self.doc.recompute()
                turn = straight.Placement.Rotation.multiply(axis.inverted())
                foot = min((X * 0, X * bent.ProfileLength), key=lambda p: (p - straight.Placement.Base).Length)
                other = axis.multVec(App.Vector(0.6, 0.3, -0.5))
                bodies = (bent, self.bar(end, end + other * 300)), (
                    straight,
                    self.bar(foot, foot + turn.multVec(other) * 300),
                )
                a, b = (self.miter(*pair) for pair in bodies)
                for prop in ("ApproxWeight", "Price"):
                    self.assertAlmostEqual(getattr(a, prop), getattr(b, prop), places=5)
                self.assertAlmostEqual(a.Length.Value, b.Length.Value, places=4)
                self.assertAlmostEqual(a.Shape.Volume / b.Shape.Volume, 1, places=6)
                self.assertEqual(cut_ends(a), cut_ends(b))
                self.assertEqual((a.CuttingAngleA, a.CuttingAngleB), (b.CuttingAngleA, b.CuttingAngleB))
                treatments = describe(a)["ends"]
                self.assertEqual([t["type"] for t in treatments["A"]], ["miter"])
                self.assertEqual([t["type"] for t in treatments["B"]], ["bevel"] * bool(bevel))
                self.assertAlmostEqual(treatments["A"][0]["angle"], describe(b)["ends"]["A"][0]["angle"], places=5)

    def test_every_list_shows_it(self):
        bent = self.bent(FLAT)
        (end, _), _ = self.tips(bent)
        piece = self.miter(bent, self.bar(end, end + Z * 300))
        self.assertEqual(self.number(piece), ["1"])
        bom, cuts = self.lists(piece)
        length = f"{bent.ProfileLength + 20:.1f}"
        expected = [["1", length, "45.0 <40", "0.0", "|_/", "R100.0 90.0°"]]
        self.assertEqual(self.rows(bom, 3, "BEFGHO"), expected)
        self.assertEqual([sorted(row) for row in self.rows(cuts, 2, "CDEFGI")], [sorted(expected[0])])
        with mock.patch("freecad.maxproframe.piece_table.view_sources", side_effect=lambda view: view):
            rows, _, _ = table_rows([[piece]])
        self.assertEqual([[row[0], *row[3:]] for row in rows], [[*expected[0][:4], expected[0][5]]])

    def test_the_solids_say_which_are_the_same(self):
        """A miter and a bevel alike, a piece moved, turned end for end, and its mirror image."""
        away = App.Placement(App.Vector(700, -300, 50), App.Rotation(App.Vector(1, 2, 3), 160))
        for section in (SHARP, ANGLE):
            pieces = []
            for steps, place in ((SPACE, App.Placement()), (SPACE, away), (mirrored(SPACE), away)):
                for at, sign in itertools.product((0, 1), (1, -1)):
                    bent = self.bent(steps, section, place)
                    end, ahead = self.tips(bent)[at]
                    frame = bent.Placement.Rotation if not at else self.end_rotation(bent)
                    pieces.append(self.miter(bent, self.bar(end, end + frame.multVec(X * sign) * 300)))
            pieces += [self.beveled(SPACE, section, **{f"Bevel{e}CutY": a}) for e in "AB" for a in (45.0, -45.0)]
            alike = {
                (i, j): superpose(pieces[i].Shape, pieces[j].Shape)
                for i, j in itertools.combinations_with_replacement(range(len(pieces)), 2)
            }
            same = [[alike[min(i, j), max(i, j)] for j in range(len(pieces))] for i in range(len(pieces))]
            ids = self.number(*pieces)
            self.assertEqual([[a == b for b in ids] for a in ids], same, ids)
            if section is SHARP:  # The path is on the centroid: a miter at a right angle is a bevel of 45 degrees.
                self.assertGreaterEqual(len(set(ids[-4:]) & set(ids[:-4])), 2)
            for piece in pieces:
                (piece.TrimmedBody if hasattr(piece, "TrimmedBody") else piece).PID = piece.PID = "7"
            bom, cuts = self.lists(*pieces, stock_length=30000.0)
            counts = sorted(str(ids.count(pid)) for pid in set(ids))
            self.assertEqual(sorted(row[0] for row in self.rows(bom, 3, "J")), counts)
            self.assertEqual(sorted(row[0] for row in self.rows(cuts, 2, "H")), counts)

    def end_rotation(self, bent):
        _, (_, ahead) = self.tips(bent)
        face = min(bent.Shape.Faces, key=lambda f: (f.CenterOfMass - self.tips(bent)[1][0]).Length)
        side = max((edge for edge in face.Edges if edge.Curve.TypeId == "Part::GeomLine"), key=lambda e: e.Length)
        return App.Rotation(
            side.tangentAt(side.FirstParameter), ahead.cross(side.tangentAt(side.FirstParameter)), ahead
        )


class TestItFollows(MiterCase):
    """Rule 9."""

    def values(self, piece):
        return piece.Length.Value, piece.Shape.Volume, piece.Shape.BoundBox.DiagonalLength

    def assert_values(self, piece, expected):
        self.assertEqual(piece.getStatusString(), "Valid")
        for value, wanted in zip(self.values(piece), expected):
            self.assertAlmostEqual(value, wanted, places=3)

    def test_the_sketch_tilted_past_vertical_and_the_boundary_moved(self):
        bent = self.bent(FLAT)
        path, post = bent.Target[0], self.posts(bent)[0]
        miter = self.miter(bent, post)
        expected = self.values(miter)[:2]
        shapes = path.Shape.copy(), post.Target[0].Shape.copy()
        for degrees in (60, 100, 170):
            turn = App.Placement(App.Vector(), App.Rotation(X, degrees))
            for source, shape in zip((path, post.Target[0]), shapes):
                moved = shape.copy()
                moved.transformShape(turn.toMatrix(), True)
                source.Shape = moved
            self.doc.recompute()
            self.assert_values(miter, expected)
        moved.translate(X * 5)
        post.Target[0].Shape = moved
        self.doc.recompute()
        self.assert_values(miter, self.values(self.miter(bent, post)))

    def test_undo_reopen_and_a_boundary_bent_straight_and_deleted(self):
        self.doc.UndoMode = 1
        bent, other = self.bent(SPACE), self.bar(X * 0, Y * 300)
        miter = self.miter(bent, other)
        cut = self.values(miter)
        self.doc.openTransaction("gap")
        miter.MiterGap = 10
        self.doc.recompute()
        self.doc.commitTransaction()
        self.assertLess(miter.Shape.Volume, cut[1])
        self.doc.undo()
        self.doc.recompute()
        self.assert_values(miter, cut)
        path, straight = other.Target[0], other.Target
        curved = self.route([200, (100, 90, 0), 100], App.Placement(App.Vector(), App.Rotation(Z, 90)))
        names = ["Edge1", "Edge2", "Edge3"] if curved.Shape.Edges[0].Vertexes[0].X > 0 else ["Edge3", "Edge2", "Edge1"]
        probe = self.make(curved)
        other.Target, other.AttachmentSupport = probe.Target, probe.AttachmentSupport
        other.MapPathParameter, other.MapReversed = probe.MapPathParameter, probe.MapReversed
        self.doc.recompute()
        self.assertEqual(sorted(other.Target[1]), sorted(names))
        self.assert_values(miter, cut)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = path.Name
        file, name, first = os.path.join(folder, "miter.FCStd"), miter.Name, other.Name
        self.doc.saveAs(file)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(file)
        opened = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(opened) if opened in App.listDocuments() else None)
        miter, other = self.doc.getObject(name), self.doc.getObject(first)
        self.assert_values(miter, cut)
        miter.touch()
        self.doc.recompute()
        self.assert_values(miter, cut)
        path = self.doc.getObject(path)
        other.Target, other.AttachmentSupport = (path, straight[1]), [(path, straight[1][0])]
        other.MapPathParameter, other.MapReversed = 1, False
        self.doc.recompute()
        self.assert_values(miter, cut)
        self.doc.removeObject(other.Name)
        self.doc.recompute()
        self.assertAlmostEqual(miter.Shape.Volume, cut[1], places=3)

    def test_a_miter_whose_boundary_was_deleted_is_not_told_as_square(self):
        """It keeps its cut: the lists show that angle and an ID of its own, and a miter over it does not undo it."""
        plain, bent = self.bent(SPACE), self.bent(SPACE)
        first, second = self.posts(bent)
        lower = self.miter(bent, first)
        upper = self.miter(lower, second)
        angles, volumes = cut_ends(lower)[:2], [piece.Shape.Volume for piece in (lower, upper)]
        self.assertNotEqual(angles, ("0.0", "0.0"))
        self.doc.removeObject(first.Name)
        self.doc.recompute()
        upper.touch()
        self.doc.recompute()
        self.assertEqual(cut_ends(lower)[:2], (lower.CuttingAngleA, lower.CuttingAngleB))
        self.assertNotEqual(cut_ends(lower)[:2], ("0.0", "0.0"))
        self.assertEqual(len(set(self.number(plain, lower))), 2)
        for piece, volume in zip((lower, upper), volumes):
            self.assertAlmostEqual(piece.Shape.Volume, volume, places=3)
        self.assertEqual(upper.getStatusString(), "Valid")
        self.assertNotIn("0.0", cut_ends(upper)[:2])
        self.assertIn(f"{lower.Label}: what it is trimmed to is gone", bent_shape(upper).reason)

    def test_a_miter_keeps_its_cut_without_a_recompute(self):
        """Undone and redone, copied, and saved and opened: what is made over it, and the lists, still see it."""
        self.doc.UndoMode = 1
        bent = self.bent(FLAT)
        first, second = self.posts(bent)
        lower = self.miter(bent, first)
        shown = [(cut_ends(lower), self.cuts(lower))]
        whole = self.miter(lower, second).Shape.Volume
        self.doc.openTransaction("cut")
        lower.MiterExtend, lower.MiterGap = False, 6
        self.doc.recompute()
        self.doc.commitTransaction()
        shown.append((cut_ends(lower), self.cuts(lower)))
        self.assertNotEqual(shown[0][1], shown[1][1])
        for step, expected in ((self.doc.undo, shown[0]), (self.doc.redo, shown[1]), (self.doc.undo, shown[0])):
            step()
            self.assertEqual((cut_ends(lower), self.cuts(lower)), expected)
        copy = self.doc.copyObject(lower)
        self.assertEqual(self.cuts(copy), shown[0][1])
        self.assertAlmostEqual(self.miter(copy, second).Shape.Volume, whole, places=3)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        names = lower.Name, second.Name
        self.doc.saveAs(os.path.join(folder, "kept.FCStd"))
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(os.path.join(folder, "kept.FCStd"))
        self.addCleanup(lambda opened: opened in App.listDocuments() and App.closeDocument(opened), self.doc.Name)
        lower, second = map(self.doc.getObject, names)
        self.assertEqual((cut_ends(lower), self.cuts(lower)), shown[0])
        upper = make_end_miter_profile(lower, [second])
        upper.recompute()
        self.assertAlmostEqual(upper.Shape.Volume, whole, places=3)


class TestPanel(MiterCase):
    def test_joints_preview_and_edit(self):
        keep_auto_preview(self, True)
        self.doc.UndoMode = 1
        u = self.bent([150, (60, 90, 0), 100, (60, 90, 0), 150])
        (a, _), (b, _) = self.tips(u)
        bar = self.bar(a, b)
        panel = EndMiterTaskPanel([u, bar])
        usable, joints, skipped, errors = panel.analysis()
        self.assertEqual((usable, len(joints), skipped, errors), ([u, bar], 2, [], []))
        for joint, tip in zip(sorted(joints, key=lambda j: not j.ends[0][1]), (a, b)):
            self.assertLess((joint.point - tip).Length, 1e-4)
        self.assertTrue(panel.accept(), panel._error)
        miters = [obj for obj in self.doc.Objects if getattr(obj, "TrimmedProfileType", None) == "End Miter"]
        self.assertEqual([obj.getStatusString() for obj in miters], ["Valid"] * 2)
        self.assertEqual([[link[0] for link in obj.TrimmingBoundary] for obj in miters], [[bar], [u]])
        lengths = [obj.Length.Value for obj in miters]
        self.assertAlmostEqual(lengths[0], u.Length.Value + 40, places=4)
        edit = EndMiterTaskPanel(edited=miters[0])
        edit.form.sb_gap.setValue(10)
        self.assertTrue(edit.accept())
        self.assertTrue(all(obj.Length.Value < length - 5 for obj, length in zip(miters, lengths)))

    def test_it_says_why_not(self):
        keep_auto_preview(self, True)
        chain, post = self.bent([(100, 90, 0), 200]), self.bar(X * 0, Y * -300)
        arc = self.bent([(300, 90, 0)])
        before = len(self.doc.Objects)
        panel = EndMiterTaskPanel([chain, post, arc])
        self.addCleanup(panel.reject)
        text = panel.form.message_label.text()
        self.assertIn("finishes in a bend: an end is cut on a straight run only", text)
        self.assertIn(f"{arc.Label} {REFUSED}", text)
        self.assertFalse(panel.accept())
        self.assertEqual(len(self.doc.Objects), before)

    def test_a_loop_and_a_third_piece_are_skipped(self):
        keep_auto_preview(self, False)
        loop, post = self.make(self.sketch(TEARDROP)), self.make(self.sketch((line(0, 0, 0, -300),)))
        panel = EndMiterTaskPanel([loop, post])
        self.addCleanup(panel.reject)
        _, joints, skipped, _ = panel.analysis()
        self.assertEqual((joints, len(skipped)), ([], 1))


if __name__ == "__main__":
    unittest.main()
