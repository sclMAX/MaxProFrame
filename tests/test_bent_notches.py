"""Notch at the straight ends of a bent piece: the one of a straight profile there (curved profiles T6c, S8, S4)."""

import itertools
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
from miter_helpers import keep_auto_preview
from test_bent_bevels import FLAT, SHARP, TILTS
from test_bent_cut_list import PIPE, SPACE, mirrored, superpose
from test_bent_targets import TargetCase, U
from test_profile_chain import FRAME, REFUSED, TEARDROP

from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import NotchTaskPanel, make_notch_profile
from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.describe import describe
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.populate_ids import bent_shape
from freecad.maxproframe.profile import Profile

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
# Wider than the pieces: a pipe as wide leaves the tip past it held by a line.
POST = {"family": "Pipe", "dims": {"height": 50.0, "thickness": 2.0}}
WIDER = {"family": "Pipe", "dims": {"height": 60.0, "thickness": 2.0}}
ROUND = {"family": "Round Bar", "dims": {"height": 16.0}}
WIDE = {"family": "Rectangular Hollow", "dims": {"width": 70.0, "height": 70.0, "thickness": 3.0}}


class NotchCase(TargetCase):
    def across(self, piece, at, out, section=SHARP, turn=0, off=0):
        """A bar across the line of the end ``at`` of ``piece``, ``out`` mm ahead of it, ``off`` mm beside it, ``turn``
        degrees from square to it."""
        end, ahead = self.tips(piece)[at]
        side = ahead.cross(App.Vector(0.3, 0.2, 1)).normalize()
        way = App.Rotation(ahead.cross(side), turn).multVec(side)
        middle = end + ahead * out + ahead.cross(side) * off
        return self.bar(middle - way * 150, middle + way * 150, section)

    def notched(self, body, target, gap=0.0, keep="Auto"):
        made = make_notch_profile(body, target, gap)
        made.KeepEnd = keep
        self.doc.recompute()
        self.assertEqual(made.getStatusString(), "Valid")
        self.assertTrue(made.Shape.isValid())
        self.assertEqual(len(made.Shape.Solids), 1)
        return made

    def moved(self, trim):
        """The ends that have a notch, by describe."""
        ends = describe(trim)["ends"]
        return [name for name in "AB" if "notch" in [entry["type"] for entry in ends[name]]]

    def assert_fails(self, trim, message):
        self.doc.recompute()
        self.assertFalse(trim.isValid())
        self.assertEqual(trim.getStatusString(), message)


class TestSameNotchAsAStraight(NotchCase):
    """Rules 1 and 2, against the pieces of ``one_piece=False``."""

    def assert_both_ends(self, steps, section, tilt, places=6):
        """A rod or a pipe askew and off the axis: a notch turned or mirrored would not be the same."""
        bent, welded = self.modes(self.route(steps, App.Placement(App.Vector(10, -20, 30), TILTS[tilt])), section)
        for at, other, gap in ((0, POST, 2.0), (1, ROUND, 0.0)):
            with self.subTest(at=at, gap=gap):
                post = self.across(bent, at, -30, other, 25, 6)
                whole, end = (self.notched(piece, post, gap) for piece in (bent, welded[-at]))
                self.assert_end_of_straight(whole, end, welded[:-1] if at else welded[1:], places)
                self.assertEqual(self.moved(whole), ["AB"[at]])

    def test_a_tube(self):
        self.assert_both_ends(FLAT, SHARP, "x 130")

    def test_a_pipe(self):
        self.assert_both_ends(SPACE, PIPE, "skew", 3)  # The volume of a cut pipe is only as good as its integration.

    def test_into_a_bent_piece(self):
        bent, welded = self.modes(self.route(FLAT), SHARP)
        end, ahead = self.tips(bent)[0]
        target = self.bent(U, PIPE, App.Placement(end - ahead * 30 - Z * 100, App.Rotation(X, Z)))
        for gap in (0.0, 1.5):
            whole, part = (self.notched(piece, target, gap) for piece in (bent, welded[0]))
            self.assert_end_of_straight(whole, part, welded[1:])

    def test_another_leg_in_the_way_is_not_cut(self):
        bent, welded = self.modes(self.route(U), SHARP)
        a, _ = self.tips(bent)[0]
        side = 1 if a.y < 100 else -1
        bar = self.bar(
            a + App.Vector(30, 0, 0) - App.Vector(180, 110 * side, 0), a + App.Vector(210, 110 * side, 0), ROUND
        )
        self.assertGreater(welded[2].Shape.common(bar.Shape).Volume, 100)
        whole, part = (self.notched(piece, bar) for piece in (bent, welded[0]))
        self.assert_end_of_straight(whole, part, welded[1:])

    def test_the_end_whose_run_meets_the_target(self):
        """Though the other tip is nearer to it."""
        bent, welded = self.modes(self.route([100, (40, 180, 0), 300]), SHARP)
        at = max((0, 1), key=lambda index: welded[-index].Length.Value)
        end, ahead = self.tips(bent)[at]
        post = self.bar(end - ahead * 200 - Z * 150, end - ahead * 200 + Z * 150, SHARP)
        tips = [post.Shape.distToShape(Part.Vertex(end))[0] for end, _ in self.tips(bent)]
        self.assertLess(tips[1 - at], tips[at])
        whole = self.notched(bent, post)
        self.assertEqual(self.moved(whole), ["AB"[at]])
        self.assertAlmostEqual(whole.Length.Value, bent.Length.Value - 220, places=4)

    def test_both_legs_into_one_beam(self):
        u, welded = self.modes(self.route(U), SHARP)
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        beam = self.bar(a - ahead * 40 - side * 100, b - ahead * 40 + side * 100, POST)
        for keep, end in (("Auto", "A"), ("End", "A"), ("Start", "B")):
            self.assertEqual(self.moved(self.notched(u, beam, 1.0, keep)), [end])
        both = self.notched(self.notched(u, beam, 1.0), beam, 1.0, "Start")
        self.assertEqual((self.moved(both), both.Proxy.kept_end(both)), (["A", "B"], (True, True)))
        parts = tuple(self.notched(piece, beam, 1.0) for piece in (welded[0], welded[-1]))
        self.assert_end_of_straight(both, parts, welded[1:-1])

    def test_a_target_that_does_not_meet_it(self):
        """An error that keeps the last cut, also when the target goes away later."""
        bent = self.bent(FLAT)
        message = f"{bent.Label}: this cut leaves it as it was: check its target, its gap and the end it cuts"
        self.assert_fails(make_notch_profile(bent, self.across(bent, 0, 60)), message)
        post = self.across(bent, 0, -30)
        trim = self.notched(bent, post)
        volume = trim.Shape.Volume
        post.Target[0].Placement = App.Placement(self.tips(bent)[0][1] * 90, App.Rotation())
        self.assert_fails(trim, message)
        self.assertAlmostEqual(trim.Shape.Volume, volume, places=4)


class TestRefused(NotchCase):
    """Rule 3."""

    DEEP = (
        "{}: the cut at end {} goes {} mm into the piece, which has {} mm of straight there: an end is cut on a "
        "straight run only, make it longer"
    )

    def test_past_the_straight_of_its_end(self):
        """The post moved into the bend, and one that has the start of the bend in its hollow; it keeps its last cut."""
        bent = self.bent(FLAT, SHARP)
        for section, out, depth in ((SHARP, -110, 130), (WIDE, -120, 155)):
            post = self.across(bent, 0, -40, section)
            trim = self.notched(bent, post)
            kept, place = (trim.Shape.Volume, trim.Length.Value), post.Target[0].Placement
            post.Target[0].Placement = App.Placement(self.tips(bent)[0][1] * (out + 40), App.Rotation())
            straight = 120 if bent.Target[1][0] == "Edge1" else 200
            if straight == 200:
                post.Target[0].Placement.Base -= self.tips(bent)[0][1] * 80
            message = self.DEEP.format(bent.Label, "A", straight + depth - 120, straight)
            self.assert_fails(trim, message)
            self.assertEqual((trim.Shape.Volume, trim.Length.Value), kept)
            post.Target[0].Placement = place
            self.doc.recompute()
            self.assertEqual(trim.getStatusString(), "Valid")
            self.assertAlmostEqual(trim.Shape.Volume, kept[0], places=3)

    def test_on_a_bend_or_a_middle_leg(self):
        bent = self.bent(U, SHARP)
        middle = App.Vector(210, 110, 0)
        self.assertLess(bent.Shape.distToShape(Part.Vertex(middle))[0], 20)
        post = self.bar(middle - Z * 100, middle + Z * 100, ROUND)
        self.assert_fails(
            make_notch_profile(bent, post),
            f"{bent.Label}: {post.Label} does not meet the straight run of its end A, which has 150 mm: a notch is made "
            "on a straight run only, make it longer",
        )

    def test_an_end_in_a_bend_and_a_closed_path(self):
        chain, frame = self.bent([(100, 90, 0), 200]), self.make(self.sketch(FRAME))
        at = 0 if chain.Target[1][0] == "Edge1" else 1
        self.assert_fails(
            make_notch_profile(chain, self.bar(Z * -100, Z * 100)),
            f"{chain.Label}: its end {'AB'[at]} finishes in a bend: an end is cut on a straight run only, add one there",
        )
        self.assertEqual(self.moved(self.notched(chain, self.across(chain, 1 - at, -40))), ["BA"[at]])
        joint = frame.Placement.Base
        self.assert_fails(
            make_notch_profile(frame, self.bar(joint - Z * 100, joint + Z * 100)),
            f"{frame.Label}: its path is closed: its two ends meet at one joint, where no cut can be made",
        )

    def test_an_arc_alone_and_a_loop_into_itself(self):
        arc, loop, post = self.bent([(300, 90, 0)]), self.make(self.sketch(TEARDROP)), self.bar(Z * 0, Z * 300)
        cut = self.trim(loop, self.wall_at(loop, 0, -10))
        for body, target, piece in ((arc, post, arc), (loop, loop, loop), (cut, loop, loop)):
            with self.assertRaises(ValueError) as caught:
                make_notch_profile(body, target)
            self.assertEqual(str(caught.exception), f"{piece.Label} {REFUSED}")


class TestStacked(NotchCase):
    """Rule 4: as the straight pieces, where they are one solid."""

    def assert_stacks(self, *names):
        """Each pair of cuts, one over the other, at end A of a bent piece as at that end of the pieces to weld."""
        bent, welded = self.modes(self.route(FLAT), SHARP, {"BevelACutY": 20.0, "OffsetA": 10.0})
        end, ahead = self.tips(bent)[0]
        corner = self.bar(end, end + (Z + ahead * 0.2) * 300, SHARP)
        cuts = {
            "bite": (self.notched, self.across(bent, 0, 0, ROUND, 15)),
            "askew": (self.notched, self.across(bent, 0, -35, WIDE, 20, 5)),
            "far": (self.notched, self.across(bent, 0, 35, WIDE, 20)),
            "miter": (self.miter, corner),
            "extension": (self.trim, self.wall_at(bent, 0, 60, 15)),
            "cut": (self.trim, self.wall_at(bent, 0, -8, 15)),
        }
        for pair in names:
            with self.subTest(pair):
                pieces = []
                for piece in (bent, welded[0]):
                    for name in pair.split(", "):
                        tool, target = cuts[name]
                        piece = tool(piece, target)
                    pieces.append(piece)
                self.assert_end_of_straight(*pieces, welded[1:])

    def test_over_the_other_cuts(self):
        """The bevel is under all of them."""
        self.assert_stacks("bite", "bite, askew", "miter, askew", "extension, far")

    def test_under_the_other_cuts(self):
        self.assert_stacks("bite, cut", "bite, extension", "bite, miter")

    def test_a_notch_at_one_end_and_a_cut_at_the_other(self):
        bent, welded = self.modes(self.route(FLAT), SHARP)
        post, wall = self.across(bent, 0, -30, POST, 20), self.wall_at(bent, 1, -30, 20)
        cuts = (lambda piece: self.notched(piece, post)), (lambda piece: self.trim(piece, wall))
        parts = cuts[0](welded[0]), cuts[1](welded[-1])
        for first, second in (cuts, cuts[::-1]):
            self.assert_end_of_straight(second(first(bent)), parts, welded[1:-1])

    def test_an_extension_stopped_by_a_notch(self):
        """Through all of the section, the notch leaves nothing to extend: an error that names it (L58)."""
        bent = self.bent(FLAT)
        lower = self.notched(bent, self.across(bent, 0, -30, POST))
        for wall in (self.wall_at(bent, 0, 60), self.wall_at(bent, 0, -4)):
            self.assert_fails(
                make_extend_cut_profile(lower, (wall, "Face1")),
                f"{bent.Label}: the cut at end A does not reach its target: {lower.Label}, made before it, left that "
                "end shorter: change or delete it",
            )


class TestLengthAndLists(NotchCase):
    """Rules 5 and 6."""

    def test_the_values_are_those_of_the_straight_bar(self):
        for other in (POST, SHARP):  # The second one leaves a square end, told as one.
            bent = self.bent(FLAT, SHARP)
            end, ahead = self.tips(bent)[0]
            straight = self.bar(end, end - ahead * bent.ProfileLength, SHARP)
            way = Z if other is SHARP else App.Rotation(ahead, 25).multVec(Z)
            post = self.bar(end - ahead * 30 - way * 150, end - ahead * 30 + way * 150, other)
            a, b = self.notched(bent, post, 2.0), self.notched(straight, post, 2.0)
            for prop in ("ApproxWeight", "Price"):
                self.assertAlmostEqual(getattr(a, prop), getattr(b, prop), places=5)
            self.assertAlmostEqual(a.Length.Value, b.Length.Value, places=3)
            self.assertAlmostEqual(a.Shape.Volume / b.Shape.Volume, 1, places=5)
            self.assertEqual((a.CuttingAngleA, a.CuttingAngleB), ("@ P", "0.0"))
            texts = cut_ends(b) if "P" in b.CuttingAngleA else (*cut_ends(b)[1::-1], cut_ends(b)[2])
            self.assertEqual(cut_ends(a), texts)
            self.assertEqual(cut_ends(a)[0], "0.0" if other is SHARP else "@ P")
            data = describe(a)
            (told,) = data["ends"]["A"]
            self.assertEqual((told["type"], told["by"]["name"], told["gap"]), ("notch", a.Name, 2.0))
            self.assertEqual(told["boundary"], {"name": post.Name, "label": post.Label})
            self.assertEqual((data["ends"]["B"], data["unresolved_treatments"]), ([], []))

    def test_the_solids_say_which_are_the_same(self):
        """IDs and rows: moved, turned end for end, made another way, mirrored, and into a square end."""
        away = App.Placement(App.Vector(700, -300, 50), App.Rotation(App.Vector(0.1, 0.2, 1), 170))
        pieces = []
        for steps, turn, places in (
            (SPACE, 25, (App.Placement(), away)), (SPACE, -25, (away,)), (mirrored(SPACE), 25, (App.Placement(),)),
        ):  # fmt: skip
            for place in places:
                bent = self.bent(steps, SHARP, place)
                at = min((0, 1), key=lambda index: (self.tips(bent)[index][0] - place.Base).Length)
                end, ahead = self.tips(bent)[at]
                side = place.Rotation.multVec(App.Rotation(X, 90).multVec(App.Vector(0, 0.8, 0.6)))
                way = App.Rotation(ahead.cross(side), turn).multVec(side)
                foot = end - ahead * 30
                target = self.bar(foot - way * 150, foot + way * 150, WIDER)
                if place is away:
                    bent = self.trim(bent, self.wall_at(bent, at, 25))
                pieces.append(self.notched(bent, target))
        square = self.bent(SPACE, SHARP)
        at = min((0, 1), key=lambda index: self.tips(square)[index][0].Length)
        pieces.append(self.notched(square, self.bar(X * 30 - Z * 150, X * 30 + Z * 150, WIDE)))
        pieces.append(self.trim(square, self.wall_at(square, at, -65)))
        self.assertNotEqual(self.moved(pieces[0]), self.moved(pieces[1]))  # One is turned end for end.
        pairs = itertools.combinations(range(len(pieces)), 2)
        alike = {pair for pair in pairs if superpose(*(pieces[index].Shape for index in pair))}
        self.assertEqual(alike, {(0, 1), (4, 5)})
        same = [[i == j or (min(i, j), max(i, j)) in alike for j in range(len(pieces))] for i in range(len(pieces))]
        ids = self.number(*pieces)
        self.assertEqual([[a == b for b in ids] for a in ids], same, ids)
        bom, _ = self.lists(*pieces)
        rows = self.rows(bom, 3, "BG")
        self.assertEqual(sorted(row[0] for row in rows if row[0]), sorted(set(ids)))

    def test_a_hole_reads_its_length(self):
        bent = self.bent(FLAT, SHARP)
        trim = self.notched(bent, self.across(bent, 0, -30, POST, 20))
        face = self.top(trim)
        corner = trim.Shape.Faces[face - 1].Vertexes[0].Point
        vertex = next(i for i, v in enumerate(trim.Shape.Vertexes, 1) if v.Point.isEqual(corner, 1e-6))
        hole = make_drill_hole((trim, (f"Face{face}",)), f"Vertex{vertex}", doc=self.doc)
        for along, across in itertools.product((60, -60), (15, -15)):  # Whichever way the wall is from the corner.
            hole.Diameter, hole.OffsetAlong, hole.OffsetAcross = 8.0, along, across
            self.doc.recompute()
            if hole.isValid() and hole.Shape.Volume < trim.Shape.Volume - 1:
                break
        self.assertEqual(hole.getStatusString(), "Valid")
        self.assertLess(hole.Shape.Volume, trim.Shape.Volume - 1)
        self.assertEqual((hole.Length, cut_ends(hole)), (trim.Length, cut_ends(trim)))
        self.assertLess(trim.Length.Value, bent.Length.Value - 5)
        self.assertEqual(len(set(self.number(trim, hole))), 2)


class TestItFollows(NotchCase):
    """Rule 7, and the panel."""

    def shown(self, trim):
        reading = bent_shape(trim).readings[0]
        cuts = [
            [(round(slope.real, 9), round(slope.imag, 9), round(past, 9)) for slope, past in end]
            for end in reading.cuts
        ]
        solids = [[round(volume, 2) for volume, *_ in end] for end in reading.notches]
        return round(trim.Shape.Volume, 3), round(trim.Length.Value, 6), cut_ends(trim), cuts, solids

    def test_the_target_moved_resized_bent_and_deleted(self):
        bent = self.bent(FLAT, SHARP)
        end, ahead = self.tips(bent)[0]
        post = self.bar(end - ahead * 30 - Z * 150, end - ahead * 30 + Z * 150, WIDE)
        trim, path = self.notched(bent, post), post.Target[0]
        middle, way = path.Shape.BoundBox.Center, (path.Shape.Vertexes[1].Point - path.Shape.Vertexes[0].Point) / 300
        bend = Part.Arc(middle - way * 100, middle + ahead * 6, middle + way * 100).toShape()
        lengths = [trim.Length.Value]
        for change in (
            lambda: setattr(path, "Placement", App.Placement(ahead * 5, App.Rotation())),
            lambda: (setattr(post, "ProfileHeight", 90), setattr(post, "ProfileWidth", 90)),
            lambda: (setattr(path, "Placement", App.Placement()), setattr(path, "Shape", bend)),
            lambda: setattr(bent, "OffsetA", 5),
        ):
            change()
            self.doc.recompute()
            self.assertEqual(trim.getStatusString(), "Valid")
            self.same(trim.Shape, self.notched(bent, post).Shape)
            lengths.append(trim.Length.Value)
        self.assertEqual(len({round(length, 3) for length in lengths[:4]}), 4)
        kept = trim.Shape.Volume, trim.Length.Value, trim.CuttingAngleA
        self.doc.removeObject(post.Name)
        self.doc.recompute()
        self.assertEqual((trim.Shape.Volume, trim.Length.Value, trim.CuttingAngleA), kept)
        self.assertIn(f"{trim.Label}: what it is trimmed to is gone", bent_shape(trim).reason)

    def test_undo_copy_and_reopen(self):
        self.doc.UndoMode = 1
        bent = self.bent(FLAT, SHARP)
        trim = self.notched(bent, self.across(bent, 0, -30, POST, 20))
        shown = [self.shown(trim)]
        self.doc.openTransaction("gap")
        trim.TrimGap = 3
        self.doc.recompute()
        self.doc.commitTransaction()
        shown.append(self.shown(trim))
        self.assertNotEqual(*shown)
        for step, expected in ((self.doc.undo, 0), (self.doc.redo, 1), (self.doc.undo, 0)):
            step()
            self.assertEqual(self.shown(trim), shown[expected])
        self.assertEqual(self.shown(self.doc.copyObject(trim)), shown[0])
        folder, name = tempfile.mkdtemp(), trim.Name
        self.addCleanup(shutil.rmtree, folder, True)
        self.doc.saveAs(os.path.join(folder, "notch.FCStd"))
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(os.path.join(folder, "notch.FCStd"))
        self.addCleanup(lambda opened: opened in App.listDocuments() and App.closeDocument(opened), self.doc.Name)
        trim = self.doc.getObject(name)
        self.assertEqual(self.shown(trim), shown[0])
        self.assertEqual(self.moved(trim), ["A"])
        # A cut of the other end made over it without a recompute of the notch keeps it.
        upper = make_extend_cut_profile(trim, (self.wall_at(trim.TrimmedBody, 1, -20), "Face1"))
        upper.recompute()
        self.assertAlmostEqual(upper.Length.Value, trim.Length.Value - 20, places=4)

    def test_the_panel(self):
        keep_auto_preview(self, True)
        u = self.bent(U, SHARP)
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        beam = self.bar(a - ahead * 40 - side * 100, b - ahead * 40 + side * 100, POST)
        body = u
        for keep in ("Auto", "Start", None):
            panel = NotchTaskPanel([(beam, ("",)), (body, ("",))])
            self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
            again = "" if keep else f"{u.Label} is already cut against this target"
            self.assertEqual(panel.form.message_label.text(), again)
            if keep:
                self.assertTrue(panel.accept(), panel._error)
                body = next(obj for obj in self.doc.Objects if getattr(obj, "TrimmedBody", None) == body)
                self.assertEqual((body.TrimmedProfileType, body.KeepEnd), ("Notch", keep))
        self.assertEqual(self.moved(body), ["A", "B"])
        panel = NotchTaskPanel([(beam, ("",)), (u, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        panel._flip([u])
        self.assertEqual((panel.form.message_label.text(), panel.keep_ends), ("", {u.Name: "Start"}))

    def test_the_work_grows_with_the_pieces(self):
        """And not with the edges of their paths."""
        read = Profile.bent_parts

        def calls(count, steps):
            trims = []
            for index in range(count):
                bent = self.bent(steps, SHARP, App.Placement(Z * 400 * index, App.Rotation()))
                lower = make_notch_profile(bent, self.across(bent, 0, -25, ROUND))
                trims.append(make_notch_profile(lower, self.across(bent, 1, -25, ROUND)))
            with mock.patch.object(Profile, "bent_parts", autospec=True, side_effect=read) as reads:
                self.doc.recompute()
                self.lists(*trims)
            self.assertEqual({trim.getStatusString() for trim in trims}, {"Valid"})
            return reads.call_count

        one = calls(1, FLAT)
        self.assertLessEqual(calls(2, FLAT), 2 * one)
        self.assertEqual(calls(1, SPACE), one)


if __name__ == "__main__":
    unittest.main()
