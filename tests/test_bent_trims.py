"""Extend / Cut at the straight ends of a bent piece: the one of a straight profile there (curved profiles T6a, S8, S4)."""

import itertools
import math
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
import Sketcher
from miter_helpers import keep_auto_preview
from test_bent_bevels import FLAT, OFF, SHARP, TILTS
from test_bent_cut_list import PIPE, SPACE, superpose
from test_bent_miters import MiterCase
from test_profile_chain import ANGLE, BEND, FRAME, REFUSED, TUBE

from freecad.maxproframe import profile_factory
from freecad.maxproframe._utils import get_profile_from_trimmedbody
from freecad.maxproframe.bent_axis import bent_axis
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.describe import describe
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.populate_ids import bent_shape
from freecad.maxproframe.profile import Profile

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
U = [150, (60, 90, 0), 100, (60, 90, 0), 150]


class TrimCase(MiterCase):
    def wall(self, point, normal):
        """A flat face about ``point``, square to ``normal``."""
        face = Part.makePlane(300, 300, App.Vector(), normal)
        face.translate(point - face.CenterOfMass)
        wall = self.doc.addObject("Part::Feature", "Wall")
        wall.Shape = face
        return wall

    def wall_at(self, piece, at, out, turn=0):
        """A wall ``out`` mm ahead of the end ``at`` (0: A, 1: B) of the path of ``piece``, ``turn`` degrees from square."""
        end, ahead = self.tips(piece)[at]
        side = ahead.cross(App.Vector(0.3, 0.2, 1)).normalize()
        return self.wall(end + ahead * out, App.Rotation(side, turn).multVec(ahead))

    def trim(self, body, target, gap=0.0, keep="Auto"):
        made = make_extend_cut_profile(body, target if isinstance(target, tuple) else (target, "Face1"), gap)
        made.KeepEnd = keep
        self.doc.recompute()
        self.assertEqual(made.getStatusString(), "Valid")
        self.assertTrue(made.Shape.isValid())
        self.assertEqual(len(made.Shape.Solids), 1)
        return made

    def modes(self, path, section=TUBE, props={}, **placing):
        """The bent piece over ``path`` and the pieces to weld, from end A to end B, with ``props`` at their ends."""
        (bent,) = self.pieces(path, True, section, **placing)
        welded = self.pieces(path, False, section, **placing)
        names = [piece.Target[1][0] for piece in welded]
        welded = [welded[names.index(name)] for name in bent.Target[1]]
        for name, value in props.items():
            for piece in (bent, welded[-1 if name == "OffsetB" or name.startswith("BevelB") else 0]):
                setattr(piece, name, value)
        self.doc.recompute()
        return bent, welded

    def assert_end_of_straight(self, whole, end, rest, places=6):
        """``whole`` is the trimmed straight piece ``end``, or each of a tuple, and the untouched pieces ``rest``: it has
        all the faces of its profile but those at that end."""
        ends = end if isinstance(end, tuple) else (end,)
        for end in ends:
            self.assertAlmostEqual(end.Shape.common(whole.Shape).Volume / end.Shape.Volume, 1, places=5)
        kept = [(face.Area, face.CenterOfMass) for face in whole.Shape.Faces]
        for face in get_profile_from_trimmedbody(whole).Shape.Faces:
            if any(abs(face.Area - area) < 1e-3 and (face.CenterOfMass - at).Length < 1e-4 for area, at in kept):
                continue
            for vertex in face.Vertexes:
                gaps = [get_profile_from_trimmedbody(end).Shape.distToShape(vertex)[0] for end in ends]
                self.assertLess(min(gaps), 1e-4)
        total = sum(piece.Shape.Volume for piece in (*ends, *rest))
        self.assertAlmostEqual(whole.Shape.Volume / total, 1, places=places)


class TestSameCutAsAStraight(TrimCase):
    """Rule 1, against the pieces of ``one_piece=False``."""

    def test_tilts_senses_and_sections(self):
        for tilt, steps, section in (("x 130", FLAT, ANGLE), ("skew", SPACE[::-1], SHARP)):
            path = self.route(steps, App.Placement(App.Vector(10, -20, 30), TILTS[tilt]))
            bent, welded = self.modes(path, section, **OFF)
            for at, (out, turn) in itertools.product((0, 1), ((-45, 25), (35, -30))):
                with self.subTest(tilt=tilt, at=at, out=out, turn=turn):
                    wall = self.wall_at(bent, at, out, turn)
                    whole, end = self.trim(bent, wall), self.trim(welded[-at], wall)
                    rest = welded[:-1] if at else welded[1:]
                    self.assert_end_of_straight(whole, end, rest)
                    self.assertEqual(whole.CuttingAngleB if at else whole.CuttingAngleA, f"@ {abs(turn):.1f}")

    def test_gap_and_a_whole_target(self):
        """A post across the end: its near face, cut or extended to, and the gap short of it."""
        for section in (SHARP, PIPE):
            bent, welded = self.modes(self.route(SPACE), section)
            for at, out in itertools.product((0, 1), (-20, 60)):
                with self.subTest(section=section["family"], at=at, out=out):
                    end, ahead = self.tips(bent)[at]
                    across = (Z - ahead * ahead.z).normalize() * 150 + ahead * 30
                    post = self.bar(end + ahead * out - across, end + ahead * out + across, SHARP)
                    whole = self.trim(bent, (post, ()), 4.0)
                    straight = self.trim(welded[-at], (post, ()), 4.0)
                    self.assert_end_of_straight(whole, straight, welded[:-1] if at else welded[1:])
                    self.assertAlmostEqual(whole.Shape.distToShape(post.Shape)[0], 4, places=5)

    def test_another_leg_that_crosses_the_plane_is_not_cut(self):
        bent, welded = self.modes(self.route([100, (30, 180, 0), 300]))
        at = 0 if self.tips(bent)[0][0].Length < 1 else 1
        wall = self.wall_at(bent, at, -40)
        whole = self.trim(bent, wall)
        self.assert_end_of_straight(whole, self.trim(welded[-at], wall), welded[:-1] if at else welded[1:])

    def test_too_far_is_the_error_of_a_straight(self):
        bent, welded = self.modes(self.route(FLAT))
        wall = self.wall_at(bent, 0, 900)
        made = [make_extend_cut_profile(piece, (wall, "Face1")) for piece in (bent, welded[0])]
        self.doc.recompute()
        self.assertIn("the joint is too far to extend the profile", made[0].getStatusString())
        self.assertEqual(*(trim.getStatusString() for trim in made))


class TestWhichEnd(TrimCase):
    """Rule 2."""

    def moved(self, trim):
        """The ends (0: A, 1: B) of the trim that are not those of its profile, by the treatments of describe."""
        ends = describe(trim)["ends"]
        return [at for at, name in enumerate("AB") if [entry["type"] for entry in ends[name]] == ["extend_cut"]]

    def test_along_the_tangent_of_each_end(self):
        """The wall is nearer to the tip of the other leg, but runs almost along it: far from it along its own line."""
        bent = self.bent([200, (100, 80, 0), 200])
        for at in (0, 1):
            (end, ahead), (other, _) = self.tips(bent)[at], self.tips(bent)[1 - at]
            self.assertLess(abs((end - ahead * 180 - other).dot(ahead)), 180)
            trim = self.trim(bent, self.wall_at(bent, at, -180))
            self.assertEqual(self.moved(trim), [at])
            self.assertAlmostEqual(trim.Length.Value, bent.Length.Value - 180, places=4)

    def test_keep_end_chooses_where_the_plane_crosses_both(self):
        for tilt in ("flat", "x 130"):
            u = self.bent(U, place=App.Placement(App.Vector(5, 6, 7), TILTS[tilt]))
            wall = self.wall_at(u, 0, -40)
            volume = u.Shape.Volume
            for keep, at in (("Start", 1), ("End", 0), ("Auto", 0)):  # As near: end A, whatever the rounding.
                trim = self.trim(u, wall, keep=keep)
                self.assertEqual(self.moved(trim), [at], (tilt, keep))
                self.assertAlmostEqual(trim.Length.Value, u.Length.Value - 40, places=4)
                self.assertLess(trim.Shape.Volume, volume)

    def test_keep_end_means_nothing_for_an_end_that_cannot_reach(self):
        bent = self.bent(FLAT)
        for at in (0, 1):
            for keep in ("Start", "End"):
                self.assertEqual(self.moved(self.trim(bent, self.wall_at(bent, at, 30), keep=keep)), [at])

    def test_both_legs_up_to_one_target(self):
        u = self.bent(U)
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        beam = self.bar(a + ahead * 60 - side * 100, b + ahead * 60 + side * 100)
        lower = self.trim(u, (beam, ()), keep="End")
        both = self.trim(lower, (beam, ()), keep="Start")
        self.assertAlmostEqual(both.Length.Value, u.Length.Value + 80, places=4)
        self.assertAlmostEqual(both.Shape.common(beam.Shape).Volume, 0, places=4)
        # A post before one leg only: that leg, though the other one is as near its plane.
        for at, tip in enumerate((a, b)):
            post = self.bar(tip + ahead * 60 - Z * 100, tip + ahead * 60 + Z * 100)
            for target in ((post, ()), self.wall_like(post, ahead)):
                self.assertEqual(self.moved(self.trim(u, target)), [at])

    def wall_like(self, post, ahead):
        faces = enumerate(post.Shape.Faces, 1)
        index, _ = min(faces, key=lambda item: item[1].normalAt(0, 0).dot(ahead) if item[1].Area > 5000 else 1)
        return post, f"Face{index}"

    def test_the_panel(self):
        keep_auto_preview(self, True)
        self.doc.UndoMode = 1
        u = self.bent(U)
        wall = self.wall_at(u, 0, -40)
        panel = ExtendCutTaskPanel([(wall, ("Face1",)), (u, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        self.assertEqual(panel.form.message_label.text(), "")
        self.assertTrue(panel.discarded())
        panel._flip([u])
        self.assertEqual(panel.form.message_label.text(), "")
        self.assertTrue(panel.apply_and_continue(), panel._error)
        (trim,) = panel.profiles
        self.assertEqual((trim.KeepEnd, self.moved(trim)), ("Start", [1]))
        # The other end against the same wall; a third time there is no end left.
        self.assertEqual(panel._set_target(wall, ("Face1",)), [])
        self.assertEqual(panel.keep_ends, {})
        self.assertTrue(panel.accept(), panel._error)
        both = next(obj for obj in self.doc.Objects if getattr(obj, "TrimmedBody", None) == trim)
        self.assertAlmostEqual(both.Length.Value, u.Length.Value - 80, places=4)
        more = ExtendCutTaskPanel([(wall, ("Face1",)), (both, ("",))])
        self.addCleanup(more.reject)
        self.assertEqual(more.form.message_label.text(), f"{u.Label} is already cut against this target")
        edit = ExtendCutTaskPanel(edited=both)
        edit.form.sb_gap.setValue(10)
        self.assertTrue(edit.accept())
        self.assertAlmostEqual(both.Length.Value, u.Length.Value - 90, places=4)

    def test_the_panel_cuts_each_end_once(self):
        """R3-001: the end already cut against a target is not cut again, and Auto goes to the one that is left."""
        keep_auto_preview(self, False)
        u, bent = self.bent(U), self.bent(FLAT)
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        beam = self.bar(a + ahead * 60 - side * 100, b + ahead * 60 + side * 100)
        for target, piece, keeps in (
            ((beam, ""), u, ["End", "Start"]),
            ((self.wall_at(bent, 0, -30), "Face1"), bent, ["Auto"]),
        ):
            body, moved = piece, []
            for keep in (*keeps, None):
                panel = ExtendCutTaskPanel([(target[0], (target[1],)), (body, ("",))])
                self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
                again = "" if keep else f"{piece.Label} is already cut against this target"
                self.assertEqual(panel.form.message_label.text(), again)
                if keep:
                    self.assertTrue(panel.accept(), panel._error)
                    body = next(obj for obj in self.doc.Objects if getattr(obj, "TrimmedBody", None) == body)
                    moved.append(body.KeepEnd)
            self.assertEqual(moved, keeps)
            self.assertAlmostEqual(body.Length.Value, piece.Length.Value + (80 if piece is u else -30), places=4)
        # As when the target is what is picked last.
        first = self.trim(u, (beam, ()))
        panel = ExtendCutTaskPanel()
        self.addCleanup(panel.reject)
        self.assertEqual(panel._add_profile(first), [])
        self.assertEqual(panel._set_target(beam, ("",)), [])
        self.assertEqual(panel.keep_ends, {first.Name: "Start"})

    def beam_over(self, u, out=60):
        """A beam across both legs of the U ``u``, ``out`` mm ahead of their tips."""
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        return self.bar(a + ahead * out - side * 100, b + ahead * out + side * 100)

    def cut(self, body, target):
        """As a script makes it: KeepEnd is left as it comes."""
        made = make_extend_cut_profile(body, target)
        self.doc.recompute()
        self.assertEqual(made.getStatusString(), "Valid")
        return made

    def test_a_script_cuts_each_end_once(self):
        u, bent = self.bent(U), self.bent(FLAT)
        beam, wall = self.beam_over(u), self.wall_at(bent, 0, -30)
        self.doc.recompute()
        first = self.cut(u, (beam, ()))
        both = self.cut(first, (beam, ()))
        self.assertAlmostEqual(first.Length.Value, u.Length.Value + 40, places=4)
        self.assertAlmostEqual(both.Length.Value, u.Length.Value + 80, places=4)
        # Without a recompute between them too.
        self.assertAlmostEqual(
            self.cut(make_extend_cut_profile(u, (beam, ())), (beam, ())).Length.Value, both.Length.Value, places=4
        )
        one, count = self.cut(bent, (wall, "Face1")), len(self.doc.Objects)
        for body, target in ((both, (beam, ())), (one, (wall, "Face1"))):
            with self.assertRaises(ValueError) as caught:
                make_extend_cut_profile(body, target)
            name = get_profile_from_trimmedbody(body).Label
            self.assertEqual(str(caught.exception), f"{name} is already cut against this target")
        self.assertEqual(len(self.doc.Objects), count)
        # What was never recomputed, or is in error, is left to the recompute.
        (new,) = profile_factory.make_profile([(self.route(U), [])], **TUBE)
        self.assertEqual(make_extend_cut_profile(new, (beam, ())).KeepEnd, "Auto")
        one.TrimGap = 500
        self.doc.recompute()
        self.assertFalse(one.isValid())
        self.assertEqual(make_extend_cut_profile(one, (wall, "Face1")).TrimmedBody, one)

    def test_an_end_that_cannot_be_cut_is_no_other_end(self):
        bent = self.bent([(200, 20, 0), 300])
        end, ahead = self.tips(bent)[0 if bent.Target[1][0] == "Edge2" else 1]
        wall = self.wall(end + ahead * 20, ahead)
        self.doc.recompute()
        cut = self.cut(bent, (wall, "Face1"))
        with self.assertRaisesRegex(ValueError, "is already cut against this target"):
            make_extend_cut_profile(cut, (wall, "Face1"))

    def test_the_ends_stay_when_the_target_moves(self):
        """Tilted either way, so that either end is the nearest; and off one leg, whose trim says so."""
        u = self.bent(U)
        beam = self.beam_over(u)
        (a, ahead), (b, _) = self.tips(u)
        first = self.cut(u, (beam, ()))
        both = self.cut(first, (beam, ()))
        path, middle = beam.Target[0], (a + b) * 0.5 + ahead * 60
        shape = path.Shape.copy()
        for degrees in (12, -12):
            path.Shape = shape.copy().rotate(middle, Z, degrees)
            self.doc.recompute()
            self.assertEqual((first.getStatusString(), both.getStatusString()), ("Valid", "Valid"))
            self.assertEqual((self.moved(first), self.moved(both)), ([0], [0, 1]))
            self.assertLess(both.Shape.common(beam.Shape).Volume, 1e-3)
            self.assertLess(max(piece.distToShape(beam.Shape)[0] for piece in self.ends_of(both, u)), 1e-4)
        for way, missed in ((b - a, first), (a - b, both)):
            path.Shape = shape.translated(way * 0.8)
            self.doc.recompute()
            self.assertEqual(first.isValid(), missed is both)
            message = f"Extend / Cut: the profile axis crosses no face of {beam.Label}."
            self.assertEqual(missed.getStatusString(), message)

    def ends_of(self, trim, u):
        """The faces of ``trim`` at the tips of the legs of ``u``."""
        return [
            min(trim.Shape.Faces, key=lambda face: (face.CenterOfMass - tip - ahead * 40).Length)
            for tip, ahead in self.tips(u)
        ]

    def test_the_panel_keeps_the_end_and_flips_it(self):
        """The end kept shows as no side flipped; Flip side goes to an end that is free, and says when it is not."""
        keep_auto_preview(self, True)
        self.doc.UndoMode = 1
        u = self.bent(U)
        beam = self.beam_over(u)
        first = self.cut(u, (beam, ()))
        self.assertEqual(first.KeepEnd, "End")
        steps = self.doc.UndoCount
        edit = ExtendCutTaskPanel(edited=first)
        self.addCleanup(lambda: edit._closed or edit.reject())
        self.assertNotIn("flipped", edit.form.profiles_list.item(0).text())
        self.assertTrue(edit.accept())
        self.assertEqual((first.KeepEnd, self.doc.UndoCount), ("End", steps))
        edit = ExtendCutTaskPanel(edited=first)
        for keep, shown in (("Start", True), ("End", False)):
            edit._flip([u])
            self.assertEqual(edit.form.message_label.text(), "")
            self.assertEqual(first.KeepEnd, keep)
            self.assertEqual("flipped" in edit.form.profiles_list.item(0).text(), shown)
        self.assertTrue(edit.accept())
        both = self.cut(first, (beam, ()))
        edit = ExtendCutTaskPanel(edited=both)
        self.addCleanup(lambda: edit._closed or edit.reject())
        edit._flip([first])
        self.assertEqual(edit.form.message_label.text(), f"{u.Label} is already cut against this target")
        self.assertEqual(edit._set_target(beam, (self.wall_like(beam, self.tips(u)[0][1])[1],)), [])
        self.assertTrue(edit.accept())
        self.assertEqual((both.KeepEnd, self.moved(both)), ("Start", [0, 1]))

    def test_the_panel_with_a_trim_in_error_under_it(self):
        """R3-003: what the other trims say is not lost, and a third one is refused."""
        keep_auto_preview(self, False)
        u = self.bent(U)
        beam = self.beam_over(u)
        first = self.cut(u, (beam, ()))
        both = self.cut(first, (beam, ()))
        for broken in (first, both):
            kept = broken.TrimmingBoundary
            broken.TrimmingBoundary = [(beam, ("?Face1",))]
            self.doc.recompute()
            self.assertFalse(broken.isValid())
            panel = ExtendCutTaskPanel([(beam, ("",)), (both, ("",))])
            self.addCleanup(panel.reject)
            self.assertEqual(panel.form.message_label.text(), f"{u.Label} is already cut against this target")
            self.assertEqual(panel.profiles, [])
            broken.TrimmingBoundary = kept


class TestRefused(TrimCase):
    """Rule 3 (L42, L54)."""

    def assert_fails(self, trim, message):
        self.doc.recompute()
        self.assertFalse(trim.isValid())
        self.assertEqual(trim.getStatusString(), message)

    def test_past_the_straight_of_its_end(self):
        """A sketch edited until the cut does not fit in the straight run, and back; the piece keeps its last cut."""
        sketch = self.sketch(BEND)
        piece = self.make(sketch)
        for constraint in (
            ("Distance", 2, 200), ("Coincident", 0, 1, -1, 1), ("Horizontal", 0), ("Tangent", 0, 2, 1, 1),
            ("Tangent", 1, 2, 2, 1), ("Vertical", 2), ("Distance", 0, 300), ("Radius", 1, 100),
        ):  # fmt: skip
            sketch.addConstraint(Sketcher.Constraint(*constraint))
        self.doc.recompute()
        at = next(at for at, (_, ahead) in enumerate(self.tips(piece)) if abs(ahead.y) > 0.9)
        trim = self.trim(piece, self.wall_at(piece, at, -150))
        before = trim.Shape.Volume, trim.Length.Value
        self.assertAlmostEqual(before[1], piece.Length.Value - 150, places=4)
        message = (
            "{}: the cut at end {} goes {} mm into the piece, which has 200 mm of straight there: an end is cut on a "
            "straight run only, make it longer"
        )
        for gap in (60, 50):  # With all of the straight run off, the piece would end in its bend too.
            trim.TrimGap = gap
            self.assert_fails(trim, message.format(piece.Label, "AB"[at], 150 + gap))
            self.assertAlmostEqual(trim.Shape.Volume, before[0], places=4)
            self.assertEqual(trim.Length.Value, before[1])
        trim.TrimGap = 0
        sketch.setDatum(0, 400)
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        self.assertAlmostEqual(trim.Shape.Volume, before[0], places=3)

    STOPPED = (
        "{}: the cut at end A does not reach its target: {}, made before it, left that end shorter: change or delete it"
    )

    def test_a_cut_under_it_stops_it(self):
        """Never Valid and short of its target, wherever that is past the cut; the error names the trim of that end."""
        bent = self.bent(FLAT)
        for out, turn, target in ((-20, 0, 80), (-20, 0, -2), (-5, 30, 80)):
            with self.subTest(out=out, turn=turn, target=target):
                lower = self.trim(bent, self.wall_at(bent, 0, out, turn))
                other = self.trim(lower, self.wall_at(bent, 1, -10))
                trim = make_extend_cut_profile(other, (self.wall_at(bent, 0, target), "Face1"))
                self.assert_fails(trim, self.STOPPED.format(bent.Label, lower.Label))

    def test_a_cut_stopped_later_keeps_its_state_and_recovers(self):
        bent = self.bent(FLAT)
        lower = self.trim(bent, self.wall_at(bent, 0, 10))
        trim = self.trim(lower, self.wall_at(bent, 0, 80))
        kept = trim.Length.Value, trim.Shape.Volume
        self.assertAlmostEqual(kept[0], bent.Length.Value + 80, places=4)
        lower.TrimGap = 30
        self.assert_fails(trim, self.STOPPED.format(bent.Label, lower.Label))
        self.assertEqual((trim.Length.Value, trim.Shape.Volume), kept)
        lower.TrimGap = 0
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        self.assertAlmostEqual(trim.Shape.Volume, kept[1], places=4)

    def test_an_end_miter_over_an_oblique_cut(self):
        """The same error when it extends; without extending it cuts nothing, as on a straight piece."""
        bent = self.bent(FLAT)
        end, ahead = self.tips(bent)[0]
        lower = self.trim(bent, self.wall_at(bent, 0, -5, 30))
        post = self.bar(end + ahead * 80, end + ahead * 80 + Z * 300)
        self.assert_fails(make_end_miter_profile(lower, [post]), self.STOPPED.format(bent.Label, lower.Label))
        self.same(self.miter(lower, post, extend=False).Shape, lower.Shape)

    def test_an_end_in_a_bend_and_a_closed_path(self):
        chain = self.bent([(100, 90, 0), 200])
        at = 0 if chain.Target[1][0] == "Edge1" else 1
        for out in (-20, 20):
            self.assert_fails(
                make_extend_cut_profile(chain, (self.wall(X * -out, X), "Face1")),
                f"{chain.Label}: its end {'AB'[at]} finishes in a bend: an end is cut on a straight run only, add one "
                "there",
            )
        self.trim(chain, self.wall_at(chain, 1 - at, -30))
        frame = self.make(self.sketch(FRAME))
        joint, ahead = frame.Placement.Base, frame.Placement.Rotation.multVec(Z)
        self.assert_fails(
            make_extend_cut_profile(frame, (self.wall(joint + ahead * 5, ahead), "Face1")),
            f"{frame.Label}: its path is closed: its two ends meet at one joint, where no cut can be made",
        )

    def test_still_refused(self):
        """An arc alone."""
        arc, post = self.bent([(300, 90, 0)]), self.bar(Z * 0, Z * 300)
        with self.assertRaises(ValueError) as caught:
            make_extend_cut_profile(arc, (post, ()))
        self.assertEqual(str(caught.exception), f"{arc.Label} {REFUSED}")


class TestStacked(TrimCase):
    """Rule 4: as the straight pieces, where they are one solid."""

    def test_over_a_bevel_and_an_offset(self):
        """The bevel and the offset that a cut leaves stay; an end that goes on to its wall goes on whole."""
        props = {"OffsetA": -8.0, "BevelBCutY": 30.0}
        bent, welded = self.modes(self.route(FLAT), SHARP, props)
        plain, _ = self.modes(self.route(FLAT), SHARP)
        for at, out in ((0, -4), (0, -30), (1, -5), (1, -40)):
            wall = self.wall_at(bent, at, out)
            end = self.trim(welded[-at], wall)
            self.assert_end_of_straight(self.trim(bent, wall), end, welded[:-1] if at else welded[1:])
        whole = self.trim(self.trim(bent, self.wall_at(bent, 0, 25)), self.wall_at(bent, 1, 15))
        self.assertAlmostEqual(whole.Length.Value, plain.Length.Value + 40, places=4)
        self.assertEqual(cut_ends(whole)[:2], ("0.0", "0.0"))

    def test_two_trims(self):
        """At one end, each farther in, farther out or across the other; and one at each end."""
        bent, welded = self.modes(self.route(FLAT), SHARP)
        for first, second in (((30, 0), (55, 0)), ((40, 0), (-30, 20)), ((-60, 35), (-60, -35)), ((-30, 0), (-50, 20))):
            with self.subTest(first=first, second=second):
                walls = [self.wall_at(bent, 0, *place) for place in (first, second)]
                whole, end = (self.trim(self.trim(piece, walls[0]), walls[1]) for piece in (bent, welded[0]))
                self.assert_end_of_straight(whole, end, welded[1:])
        # Against the same plane the end is already there.
        lower = self.trim(bent, self.wall_at(bent, 0, -40, 20))
        self.same(self.trim(lower, self.wall_at(bent, 0, -40, 20)).Shape, lower.Shape)
        ends = [self.wall_at(bent, at, out, 20) for at, out in ((0, -40), (1, 30))]
        for order in (ends, ends[::-1]):
            whole = self.trim(self.trim(bent, order[0]), order[1])
            straights = tuple(self.trim(piece, wall) for piece, wall in zip((welded[0], welded[-1]), ends))
            self.assert_end_of_straight(whole, straights, welded[1:-1])

    def test_over_and_under_an_end_miter(self):
        bent, welded = self.modes(self.route(FLAT), SHARP)
        end, ahead = self.tips(bent)[0]
        post = self.bar(end, end + Z * 300, SHARP)
        wall = self.wall_at(bent, 0, -10)
        over, straight = (self.trim(self.miter(piece, post), wall) for piece in (bent, welded[0]))
        self.assert_end_of_straight(over, straight, welded[1:])
        # The trimmed end is mitered where it is now, past what cut it.
        for out in (-50, 50):
            foot = end + ahead * out
            wall, post = self.wall_at(bent, 0, out), self.bar(foot, foot + (Z + ahead * 0.3) * 200, SHARP)
            under, straight = (self.miter(self.trim(piece, wall), post) for piece in (bent, welded[0]))
            self.assert_end_of_straight(under, straight, welded[1:])
            whole, part = (self.miter(post, self.trim(piece, wall)) for piece in (bent, welded[0]))
            self.same(whole.Shape, part.Shape)


class TestLengthAndLists(TrimCase):
    """Rules 5, 6 and 7."""

    def test_the_values_are_those_of_the_straight_bar(self):
        for section, placing, bevel in ((SHARP, {}, 25.0), (ANGLE, OFF, 0.0)):
            bent = self.beveled(FLAT, section, placing=placing, BevelBCutY=bevel)
            straight = self.bar(X * 0, X * bent.ProfileLength, section, **placing)
            straight.BevelBCutY = bevel
            wall = self.wall_at(bent, 0, -30, 25)
            there = self.wall(X * 0, Z)
            there.Shape = wall.Shape.transformed(straight.Placement.multiply(bent.Placement.inverse()).toMatrix(), True)
            a, b = self.trim(bent, wall, 3.0), self.trim(straight, there, 3.0)
            for prop in ("ApproxWeight", "Price"):
                self.assertAlmostEqual(getattr(a, prop), getattr(b, prop), places=5)
            self.assertAlmostEqual(a.Length.Value, b.Length.Value, places=4)
            self.assertAlmostEqual(a.Shape.Volume / b.Shape.Volume, 1, places=6)
            self.assertEqual(cut_ends(a), cut_ends(b))
            self.assertEqual((a.CuttingAngleA, a.CuttingAngleB), (b.CuttingAngleA, b.CuttingAngleB))
            (told,), others = describe(a)["ends"]["A"], describe(a)["ends"]["B"]
            self.assertEqual((told["type"], told["by"]["name"], told["gap"]), ("extend_cut", a.Name, 3.0))
            self.assertEqual(told["boundary"], {"name": wall.Name, "label": wall.Label, "sub": "Face1"})
            self.assertAlmostEqual(told["angle"], 25, places=5)
            self.assertEqual([entry["type"] for entry in others], ["bevel"] * bool(bevel))
            self.assertEqual(describe(a)["unresolved_treatments"], [])

    def test_every_list_shows_it(self):
        bent = self.bent(FLAT)
        end, ahead = self.tips(bent)[0]
        piece = self.trim(bent, self.wall(end, ahead + Z))
        self.assertEqual(self.number(piece), ["1"])
        bom, cuts = self.lists(piece)
        expected = ["1", f"{bent.ProfileLength + 20:.1f}", "45.0 <40", "0.0", "|_/", "R100.0 90.0°"]
        self.assertEqual(self.rows(bom, 3, "BEFGHO"), [expected])
        self.assertEqual([sorted(row) for row in self.rows(cuts, 2, "CDEFGI")], [sorted(expected)])

    def test_the_solids_say_which_are_the_same(self):
        """Trims, a miter and bevels that leave one solid are one piece, also moved and turned end for end."""
        away = App.Placement(App.Vector(700, -300, 50), App.Rotation(App.Vector(1, 2, 3), 160))
        for section in (SHARP, ANGLE):
            pieces = []
            for place, at, sign in ((App.Placement(), 0, 1), (App.Placement(), 0, -1), (away, 1, 1)):
                bent = self.bent(FLAT, section, place)
                (end, ahead), axis = self.tips(bent)[at], bent_axis(bent)
                side = axis.carry(axis.length if at else 0).Rotation.multVec(X * sign)
                pieces.append(self.trim(bent, self.wall(end, ahead + side)))
            pieces.append(self.miter(bent, self.bar(end, end + side * 300)))
            pieces += [self.beveled(FLAT, section, **{f"Bevel{e}CutY": a}) for e, a in (("A", 45.0), ("A", -45.0))]
            pairs = itertools.combinations(range(len(pieces)), 2)
            alike = {pair for pair in pairs if superpose(*(pieces[index].Shape for index in pair))}
            same = [[i == j or (min(i, j), max(i, j)) in alike for j in range(len(pieces))] for i in range(len(pieces))]
            ids = self.number(*pieces)
            self.assertEqual([[a == b for b in ids] for a in ids], same, ids)
            if section is SHARP:  # The path is on the centroid: a miter at a right angle is a bevel of 45 degrees.
                self.assertEqual(ids[2], ids[3])
                self.assertEqual(sorted(ids[4:]), sorted(ids[:2]))

    def test_the_work_grows_with_the_pieces(self):
        """And not with the edges of their paths."""
        read = Profile.bent_parts

        def calls(count, steps):
            trims = []
            for index in range(count):
                bent = self.bent(steps, place=App.Placement(Z * 100 * index, App.Rotation()))
                lower = make_extend_cut_profile(bent, (self.wall_at(bent, 0, -20), "Face1"))
                trims.append(make_extend_cut_profile(lower, (self.wall_at(bent, 1, -20), "Face1")))
            with mock.patch.object(Profile, "bent_parts", autospec=True, side_effect=read) as reads:
                self.doc.recompute()
                self.lists(*trims)
            self.assertEqual({trim.getStatusString() for trim in trims}, {"Valid"})
            return reads.call_count

        one = calls(1, FLAT)
        self.assertLessEqual(calls(3, FLAT), 3 * one)
        self.assertEqual(calls(1, SPACE), one)


class TestItFollows(TrimCase):
    """Rule 8."""

    def shown(self, trim):
        return cut_ends(trim), self.cuts(trim), round(trim.Length.Value, 9)

    def test_the_sketch_tilted_and_the_target_moved(self):
        bent = self.bent(FLAT, ANGLE)
        path, wall = bent.Target[0], self.wall_at(bent, 1, -30, 20)
        trim = self.trim(bent, wall)
        shapes = path.Shape.copy(), wall.Shape.copy()
        for degrees in (100, 170):
            for source, shape in zip((path, wall), shapes):
                moved = shape.copy()
                moved.transformShape(App.Placement(App.Vector(), App.Rotation(X, degrees)).toMatrix(), True)
                source.Shape = moved
            self.doc.recompute()
            self.assertEqual(trim.getStatusString(), "Valid")
            self.same(trim.Shape, self.trim(bent, wall).Shape)
        length = trim.Length.Value
        moved.translate(self.tips(bent)[1][1] * 12)
        wall.Shape = moved
        self.doc.recompute()
        self.assertAlmostEqual(trim.Length.Value, length + 12, places=4)

    def test_a_target_resized(self):
        """The face of a post it ends on is found again when a new section moves it."""
        bent = self.bent(FLAT)
        end, ahead = self.tips(bent)[0]
        post = self.bar(end + ahead * 60 - Z * 100, end + ahead * 60 + Z * 100, SHARP)
        trim = self.trim(bent, (post, ()))
        self.assertAlmostEqual(trim.Length.Value, bent.Length.Value + 40, places=4)
        post.ProfileWidth = post.ProfileHeight = 60
        self.doc.recompute()
        self.assertAlmostEqual(trim.Length.Value, bent.Length.Value + 30, places=4)

    def test_undo_copy_reopen_and_a_deleted_target(self):
        self.doc.UndoMode = 1
        bent = self.bent(FLAT)
        lower = self.trim(bent, self.wall_at(bent, 0, -30, 20))
        shown = [self.shown(lower)]
        self.doc.openTransaction("gap")
        lower.TrimGap = 10
        self.doc.recompute()
        self.doc.commitTransaction()
        shown.append(self.shown(lower))
        self.assertNotEqual(*shown)
        for step, expected in ((self.doc.undo, 0), (self.doc.redo, 1), (self.doc.undo, 0)):
            step()
            self.assertEqual(self.shown(lower), shown[expected])
        self.assertEqual(self.shown(self.doc.copyObject(lower)), shown[0])
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        name, volume = lower.Name, lower.Shape.Volume
        self.doc.saveAs(os.path.join(folder, "trim.FCStd"))
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(os.path.join(folder, "trim.FCStd"))
        self.addCleanup(lambda opened: opened in App.listDocuments() and App.closeDocument(opened), self.doc.Name)
        lower = self.doc.getObject(name)
        self.assertEqual(self.shown(lower), shown[0])
        # A miter made over it without a recompute of the trim.
        bent = lower.TrimmedBody
        end, _ = self.tips(bent)[1]
        upper = make_end_miter_profile(lower, [self.bar(end, end + Z * 300)])
        upper.recompute()
        self.assertNotIn("0.0", cut_ends(upper)[:2])
        self.doc.removeObject(lower.TrimmingBoundary[0][0].Name)
        self.doc.recompute()
        self.assertAlmostEqual(lower.Shape.Volume, volume, places=3)
        self.assertEqual(cut_ends(lower)[:2], (lower.CuttingAngleA, lower.CuttingAngleB))
        self.assertEqual(cut_ends(lower)[:2], ("@ 20.0", "0.0"))
        self.assertIn(f"{lower.Label}: what it is trimmed to is gone", bent_shape(lower).reason)


class TestHoleOverATrim(TrimCase):
    """A drill hole on the flat side of a trimmed end (T7 over T6a)."""

    def drilled(self, out, along=25):
        """(trim, hole) of a piece whose straight end at the origin, along X, is cut ``out`` mm ahead of it (< 0: into it),
        the hole ``along`` mm from the corner of the cut."""
        bent = self.bent([100, (100, 90, 0), 200], SHARP)
        at = min((0, 1), key=lambda index: self.tips(bent)[index][0].Length)
        trim = self.trim(bent, self.wall_at(bent, at, out))
        top = next(
            index for index, face in enumerate(trim.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).isEqual(Z, 1e-6)
            and face.distToShape(Part.Vertex(60, 0, 20))[0] < 1e-6
        )  # fmt: skip
        corner = next(
            index for index, vertex in enumerate(trim.Shape.Vertexes, 1)
            if vertex.Point.isEqual(App.Vector(-out, -20, 20), 1e-5)
        )  # fmt: skip
        hole = make_drill_hole((trim, f"Face{top}"), f"Vertex{corner}")
        hole.Diameter = 8
        for name, value in (("OffsetAlong", along), ("OffsetAcross", 20)):
            setattr(hole, name, value)
        self.doc.recompute()
        self.assertEqual(hole.getStatusString(), "Valid")
        return trim, hole

    def plug(self, trim, hole):
        (plug,) = trim.Shape.cut(hole.Shape).Solids
        self.assertAlmostEqual(plug.Volume, math.pi * 16 * 3, places=2)
        return plug.CenterOfMass

    def test_it_stays_by_the_cut_and_in_the_lists(self):
        trim, hole = self.drilled(-30)
        first = self.plug(trim, hole)
        self.assertAlmostEqual(abs(first.x - 30), 25, places=4)
        self.assertAlmostEqual(abs(first.y + 20), 20, places=4)
        self.assertEqual(hole.Length, trim.Length)
        self.assertEqual(cut_ends(hole), cut_ends(trim))
        same, other = self.drilled(-30)[1], self.drilled(-30, 35)[1]
        numbers = self.number(trim, hole, same, other)
        self.assertEqual(numbers[1], numbers[2])
        self.assertEqual(len(set(numbers)), 3)
        wall = trim.TrimmingBoundary[0][0]
        wall.Placement.Base += App.Vector(10, 0, 0)
        self.doc.recompute()
        self.assertEqual((trim.getStatusString(), hole.getStatusString()), ("Valid", "Valid"))
        self.assertAlmostEqual(self.plug(trim, hole).x - first.x, 10, places=4)
        self.assertEqual(hole.Length, trim.Length)

    def test_the_lists_tell_the_oblique_cut_under_it(self):
        """The angles and the ID are those of the trim, not of the profile; also with one hole over another one."""
        holes = []
        for sign in (1, -1):
            for tool in ("Extend Cut", "End Miter"):
                bent = self.bent(FLAT, SHARP)
                end, ahead = self.tips(bent)[0]
                side = ahead.cross(Z) * sign
                if tool == "Extend Cut":
                    trim = self.trim(bent, self.wall(end, ahead + side))
                else:
                    trim = self.miter(bent, self.bar(end, end + side * 300, SHARP))
                first = self.hole(trim)
                holes.append(self.hole(first))
                for piece in (trim, first, holes[-1]):
                    self.assertEqual(cut_ends(piece), ("45.0 <40", "0.0", "|_/"), (tool, sign, piece.Label))
        ids = self.number(*holes)
        self.assertEqual([[a == b for b in ids] for a in ids], [[i // 2 == j // 2 for j in range(4)] for i in range(4)])
        bom, _ = self.lists(*holes)
        self.assertEqual([row[2:] for row in self.rows(bom, 3, "BEFGH")], [["45.0 <40", "0.0", "|_/"]] * 2)
        # In error, or without what it is trimmed to, it keeps its last angles.
        kept = trim.CuttingAngleA, trim.CuttingAngleB, ""
        trim.MiterGap = 600
        self.doc.recompute()
        self.assertFalse(trim.isValid())
        self.assertEqual(cut_ends(holes[-1]), kept)
        trim.MiterGap = 0
        self.doc.recompute()
        self.assertEqual(cut_ends(holes[-1]), ("45.0 <40", "0.0", "|_/"))
        trim.TrimmingBoundary = []
        self.assertEqual(cut_ends(holes[-1]), kept)


if __name__ == "__main__":
    unittest.main()
