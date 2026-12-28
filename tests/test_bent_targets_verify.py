"""A bent target met from leg to leg (curved profiles T6b, S8, S4): the findings of its verification."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import Part
from miter_helpers import keep_auto_preview
from test_bent_bevels import SHARP, TILTS
from test_bent_cut_list import PIPE
from test_bent_targets import TargetCase
from test_profile_chain import ANGLE, FRAME, arc, line

from freecad.maxproframe import profile_factory, trimmed_profile
from freecad.maxproframe._utils import recompute_frame_objects
from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import NotchTaskPanel, make_notch_profile
from freecad.maxproframe.cut_ends import cut_ends
from freecad.maxproframe.describe import describe

ROD = {"family": "Round Bar", "dims": {"height": 12.0}}
UPN = {"family": "UPN", "dims": {"width": 40.0, "height": 60.0, "thickness": 5.0, "flange_thickness": 6.0}}
WIDE = [300, (60, 90, 0), 200, (60, 90, 0), 300]
A, B = App.Vector(200, 0, 0), App.Vector(200, 320, 0)
V, Z = App.Vector, App.Vector(0, 0, 1)
U = [150, (60, 90, 0), 100, (60, 90, 0), 150]
RUNS = (line(0, 0, 300, 0), arc(300, 100, 100, -90, 0), line(400, 100, 400, 300),
        arc(300, 300, 100, 0, 90), line(300, 400, 0, 400))  # fmt: skip


class RungCase(TargetCase):
    def rung(self, bar, bent):
        """The trims of ``bar`` to the inner faces of the legs of ``bent`` (WIDE), the one at y = 0 first."""
        low = self.trim(bar, (bent, self.face_at(bent, V(150, 20, 0), V(0, 1, 0))))
        return low, self.trim(low, (bent, self.face_at(bent, V(150, 300, 0), V(0, -1, 0))))


class TestFromLegToLeg(TargetCase):
    def test_notched_from_where_the_bends_start(self):
        """The bar ends at the joints of the straights and the bends, as drawn from vertex to vertex of the path."""
        for tilt in ("flat", "skew"):
            place = App.Placement(App.Vector(3, 4, 5), TILTS[tilt])
            bent = self.bent(WIDE, SHARP, place)
            ends = [place.multVec(App.Vector(300, y, 0)) for y in (0, 320)]
            for start, end in (ends, ends[::-1]):
                with self.subTest(tilt=tilt, start=tuple(start)):
                    length = self.notch(self.bar(start, end, ROD), bent, 1.0).Length.Value
                    self.assertGreater(length, 270)

    def test_between_the_openings_of_an_open_section(self):
        """The path of a channel or of an angle goes outside its material: the ends of the bar are in its legs too."""
        for section in (UPN, ANGLE):
            bent, welded = self.modes(self.route(WIDE), section)
            for start, end, first, last in ((A, B, welded[0], welded[-1]), (B, A, welded[-1], welded[0])):
                near, far = (first, last) if (start - first.Shape.BoundBox.Center).Length < 200 else (last, first)
                bar = self.bar(start, end, ROD)
                with self.subTest(section=section["family"], start=tuple(start)):
                    self.same(self.notch(bar, bent).Shape, self.notch(self.notch(bar, near), far).Shape)

    def test_both_notched_ends_are_told(self):
        bent, welded = self.modes(self.route(WIDE), PIPE)
        bar = self.bar(A, B, ROD)
        whole, pieces = self.notch(bar, bent), self.notch(self.notch(bar, welded[0]), welded[-1])
        self.same(whole.Shape, pieces.Shape)
        self.assertEqual((pieces.CuttingAngleA, pieces.CuttingAngleB), ("@ P", "@ P"))
        self.assertEqual((whole.CuttingAngleA, whole.CuttingAngleB), ("@ P", "@ P"))
        self.assertEqual(cut_ends(whole), cut_ends(pieces))
        self.assertEqual([len(ends) for ends in describe(whole)["ends"].values()], [1, 1])
        self.assertEqual(*self.number(whole, pieces))


class TestEachLegKeepsItsCut(RungCase):
    def beam_over(self, u, out):
        (a, aa), (b, ab) = self.tips(u)
        pa, pb = a + aa * out, b + ab * out
        side = (pb - pa).normalize()
        return self.bar(pa - side * 120, pb + side * 120, SHARP)

    def cut_at(self, trim):
        ends = describe(trim)["ends"]
        return [sum(entry["type"] == "extend_cut" for entry in ends[name]) for name in "AB"]

    def twice(self, made, target):
        for _ in range(2):
            made = make_extend_cut_profile(made, target)
            self.doc.recompute()
        self.assertEqual(made.getStatusString(), "Valid")
        return made

    def side_trim(self, bent, near, way):
        faces = [(f.distToShape(Part.Vertex(near))[0], i, f) for i, f in enumerate(bent.Shape.Faces, 1)
                 if f.findPlane() and f.normalAt(0, 0).isEqual(way, 1e-6)]  # fmt: skip
        _, index, face = min(faces, key=lambda item: item[0])
        return self.trim(self.toward(face.CenterOfMass, way), (bent, f"Face{index}"))

    def test_edited_to_another_beam(self):  # B1
        keep_auto_preview(self, False)
        u = self.bent(U, SHARP)
        beam, farther = self.beam_over(u, 90), self.beam_over(u, 160)
        both = self.twice(u, (beam, ()))
        length = both.Length.Value
        panel = ExtendCutTaskPanel(edited=both)
        self.addCleanup(lambda: panel._closed or panel.reject())
        panel.set_target(farther, ("",))
        self.assertTrue(panel.accept(), panel._error)
        self.assertEqual(self.cut_at(both), [1, 1])
        self.assertAlmostEqual(both.Length.Value, length + 70, places=3)

    def test_a_target_turned_along_the_leg(self):  # B2
        for along in (0, 1):
            bent = self.bent([200, (60, 90, 0), 200], SHARP)
            tips = self.tips(bent)
            a, b = (tip + ahead * 40 for tip, ahead in tips)
            wall = self.wall((a + b) * 0.5, (b - a).normalize().cross(Z).normalize())
            self.doc.recompute()
            made = self.twice(bent, (wall, "Face1"))
            held = {t.KeepEnd: t for t in (made, made.TrimmedBody)}["Start" if along else "End"]
            wall.Shape = self.wall((a + b) * 0.5, tips[along][1].cross(Z).normalize()).Shape.copy()
            self.doc.recompute()
            with self.subTest(along="AB"[along]):
                self.assertIn("parallel to the profile axis", held.getStatusString())

    def test_another_sketch_drawn_in_another_order(self):  # B3
        first, second = self.sketch(RUNS), self.sketch(RUNS[::-1])
        bent, other = (profile_factory.make_profile([(path, [])], **SHARP)[0] for path in (first, second))
        self.doc.recompute()
        trim = self.side_trim(bent, V(150, 380, 0), V(0, -1, 0))
        length = trim.Length.Value
        bent.Target = (second, list(other.Target[1]))
        bent.AttachmentSupport = [(second, other.Target[1][0])]
        self.doc.recompute()
        self.assertEqual(bent.getStatusString(), "Valid")
        self.assertIn("select one of its flat faces", trim.getStatusString())
        self.assertAlmostEqual(trim.Length.Value, length, places=4)

    def test_a_trim_that_keeps_no_face(self):
        """Its target was straight when it was saved: it says what to do, and does not take the face its name is of now."""
        bent = self.bent(U, SHARP)
        trim = self.side_trim(bent, V(75, 20, 0), V(0, 1, 0))
        length, link = trim.Length.Value, trim.TrimmingBoundary[0]
        trim.removeProperty("TargetPlace")
        trim.touch()
        self.assert_fails(trim, f"{bent.Label} is a bent piece: select one of its flat faces as the target")
        self.assertEqual(trim.Length.Value, length)
        panel = ExtendCutTaskPanel(edited=trim)
        self.addCleanup(lambda: panel._closed or panel.reject())
        panel.set_target(*link)
        self.assertTrue(panel.accept(), panel._error)
        self.assertEqual((trim.getStatusString(), trim.Length.Value), ("Valid", length))

    def test_another_sketch_in_another_file(self):
        """The edges of both have the same names."""
        here, folder = self.doc, tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        here.saveAs(os.path.join(folder, "here.FCStd"))
        self.doc = App.newDocument("There")
        self.addCleanup(App.closeDocument, self.doc.Name)
        self.doc.saveAs(os.path.join(folder, "there.FCStd"))
        bent, other = (self.make(self.sketch(runs), SHARP) for runs in (RUNS, RUNS[::-1]))
        self.doc = here
        link = here.addObject("App::Link", "Copy")
        link.LinkedObject = bent
        here.recompute()
        trim = self.side_trim(link, V(150, 380, 0), V(0, -1, 0))
        length = trim.Length.Value
        bent.Target = (other.Target[0], list(other.Target[1]))
        bent.AttachmentSupport = [(other.Target[0], other.Target[1][0])]
        bent.Document.recompute()
        self.assertEqual(bent.getStatusString(), "Valid")
        trim.touch()
        self.assert_fails(trim, "select one of its flat faces")
        self.assertEqual(trim.Length.Value, length)

    def test_a_bar_over_three_passes(self):  # B4
        bent = self.bent([300, (60, 180, 0), 300, (60, 180, 180), 300], SHARP)
        made = make_notch_profile(self.bar(V(150, 0, 0), V(150, 240, 0), ROD), bent)
        self.assert_fails(made, "crosses more than two legs")

    def test_a_notch_with_more_gap_than_its_ends_go_in(self):
        """5 mm into each leg, 10 mm of gap: what is taken off is mostly out of the legs."""
        made = make_notch_profile(self.bar(V(150, 15, 0), V(150, 305, 0), ROD), self.bent(WIDE, SHARP), 10.0)
        self.doc.recompute()
        self.assertEqual(made.getStatusString(), "Valid")
        self.assertAlmostEqual(made.Length.Value, 260, places=4)

    def test_the_panel_tells_a_side_flipped_of_a_rung(self):
        rung = self.bar(V(150, 0, 0), V(150, 320, 0), ROD)
        bent = self.bent(WIDE, SHARP)
        low, both = self.rung(rung, bent)
        crossed = self.trim(rung, (bent, self.face_at(bent, V(150, 20, 0), V(0, 1, 0))), keep="Start")
        for trim, flipped in ((both, False), (low, False), (crossed, True)):
            panel = ExtendCutTaskPanel(edited=trim)
            self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
            self.assertEqual("flipped" in panel.form.profiles_list.item(0).text(), flipped)
            panel.reject()

    def test_a_first_cut_made_before_one_leg_only(self):  # B5
        u = self.bent(U, SHARP)
        beam = self.beam_over(u, 90)
        (a, aa), (b, _) = self.tips(u)
        path, whole, side = beam.Target[0], beam.Target[0].Shape.copy(), (b - a).normalize()
        path.Shape = Part.makeLine(a + aa * 90 - side * 60, a + aa * 90 + side * 60)
        self.doc.recompute()
        first = make_extend_cut_profile(u, (beam, ()))
        self.doc.recompute()
        path.Shape = whole
        self.doc.recompute()
        both = make_extend_cut_profile(first, (beam, ()))
        self.doc.recompute()
        for degrees in (5, -5):
            path.Shape = whole.copy().rotate((a + b) * 0.5 + aa * 90, Z, degrees)
            self.doc.recompute()
            if first.isValid() and both.isValid():
                self.assertEqual((self.cut_at(first), self.cut_at(both)), ([1, 0], [1, 1]))

    def test_a_line_deleted_in_the_sketch_of_a_closed_piece(self):  # B7
        sketch = self.sketch((line(-500, 0, -400, 0), *FRAME))
        (bent,) = profile_factory.make_profile([(sketch, [f"Edge{i}" for i in range(2, 10)])], **SHARP)
        self.doc.recompute()
        trim = self.side_trim(bent, V(520, 150, 0), V(1, 0, 0))
        length = trim.Length.Value
        sketch.delGeometry(0)
        self.doc.recompute()
        self.assertEqual((bent.getStatusString(), trim.getStatusString()), ("Valid", "Valid"))
        self.assertAlmostEqual(trim.Length.Value, length, places=4)

    def test_edited_and_then(self):
        """The lower trim edited to a beam that is nearer to the other leg: undone and redone; Flip side does not take the
        end of the upper one, which is in error when a script does."""
        keep_auto_preview(self, False)
        self.doc.UndoMode = 1
        u = self.bent(U, SHARP)
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        near = self.bar(a + ahead * 110 - side * 120, b + ahead * 70 + side * 120, SHARP)
        first = self.trim(u, (self.beam_over(u, 60), ()), keep="End")
        both = self.trim(first, (first.TrimmingBoundary[0][0], ()), keep="Start")
        edit = ExtendCutTaskPanel(edited=first)
        edit.set_target(near, ("",))
        self.assertTrue(edit.accept(), edit._error)
        lengths = [round(both.Length.Value, 4)]
        for step in (self.doc.undo, self.doc.redo):
            step()
            self.doc.recompute()
            self.assertEqual((both.getStatusString(), self.cut_at(first), self.cut_at(both)), ("Valid", [1, 0], [1, 1]))
            lengths.append(round(both.Length.Value, 4))
        self.assertEqual(lengths[0], lengths[2])
        self.assertNotEqual(lengths[0], lengths[1])
        first.TrimmingBoundary = both.TrimmingBoundary
        self.doc.recompute()
        edit = ExtendCutTaskPanel(edited=first)
        self.addCleanup(lambda: edit._closed or edit.reject())
        edit._flip([u])
        self.assertEqual(edit.form.message_label.text(), f"{u.Label} is already cut against this target")
        edit.reject()
        first.KeepEnd = "Start"
        self.assert_fails(both, f"{first.Label} already cuts that end to this target")

    def test_a_rung_edited_to_another_bent_piece(self):
        keep_auto_preview(self, False)
        bent, same = self.bent(WIDE, SHARP), self.bent(WIDE, SHARP)
        rung = self.bar(V(150, 0, 0), V(150, 320, 0), ROD)
        first, both = self.rung(rung, bent)
        for trim in (both, first):
            edit = ExtendCutTaskPanel(edited=trim)
            edit.set_target(same, trim.TrimmingBoundary[0][1])
            self.assertTrue(edit.accept(), edit._error)
            self.assertEqual((both.getStatusString(), round(both.Length.Value, 4)), ("Valid", 280))

    def test_an_end_already_on_its_target(self):
        """A path drawn up to it: the trim cuts nothing yet, and follows the target later."""
        bent = self.bent([200, (60, 90, 0), 200], SHARP)
        end, ahead = self.tips(bent)[0]
        wall = self.wall(end, ahead)
        trim = self.trim(bent, wall)
        self.assertAlmostEqual(trim.Length.Value, bent.Length.Value, places=4)
        wall.Placement.Base += ahead * 25
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        self.assertAlmostEqual(trim.Length.Value, bent.Length.Value + 25, places=4)

    def test_a_notch_that_leaves_nothing_to_keep(self):
        """From inside a leg to short of the other one, and beside the piece."""
        bent = self.bent(WIDE, SHARP)
        for start, end, message in (
            (V(150, 0, 0), V(150, 292, 0), "that stays is inside"),
            (V(150, 60, 0), V(150, 200, 0), "this cut leaves it as it was"),
        ):
            self.assert_fails(make_notch_profile(self.bar(start, end, ROD), bent), message)

    def test_a_face_renamed_while_its_target_is_recomputed_alone(self):  # F2
        """FreeCAD renames the face in the link, as when the user picks another one: the trim keeps its own."""
        post = self.bar(V(0, 900, 0), V(400, 900, 0), SHARP)
        trims = []
        for way in (Z, V(0, 1, 0), -Z, V(0, -1, 0)):
            name, center, normal = self.side(post, way)
            trims.append(self.trim(self.toward(center, normal), (post, name)))
        lengths = [round(trim.Length.Value, 4) for trim in trims]
        for bevel in (30, 0):
            post.BevelACutY = bevel
            recompute_frame_objects(doc=self.doc)
            self.doc.recompute()
            self.assertEqual([trim.getStatusString() for trim in trims], ["Valid"] * 4)
            self.assertEqual([round(trim.Length.Value, 4) for trim in trims], lengths)


class Held(RungCase):
    """A straight bar between the legs of a bent piece that changes."""

    def setUp(self):
        super().setUp()
        self.doc.UndoMode = 1
        keep_auto_preview(self, False)
        self.piece = self.bent(WIDE, SHARP)

    def path(self, span, at=0, legs=300):
        """The legs ``span`` mm apart, the first one at y = ``at``."""
        place = App.Placement(V(0, at, 0), App.Rotation())
        edges = self.route([legs, (60, 90, 0), span - 120, (60, 90, 0), legs], place).Shape.Edges
        self.piece.Target[0].Shape = Part.Wire([e.Curve.toShape(e.FirstParameter, e.LastParameter) for e in edges])
        self.doc.recompute()
        self.assertEqual(self.piece.getStatusString(), "Valid")

    def edges(self, names):
        self.doc.openTransaction("edges")
        self.piece.Target, self.piece.AttachmentSupport = (self.piece.Target[0], names), [
            (self.piece.Target[0], names[0])
        ]
        self.doc.recompute()
        self.doc.commitTransaction()
        self.assertEqual(self.piece.getStatusString(), "Valid")

    def span(self, trim):
        """Where the bar goes from and to along Y."""
        self.assertEqual(trim.getStatusString(), "Valid")
        box = trim.Shape.optimalBoundingBox(False)
        return round(box.YMin, 3) + 0.0, round(box.YMax, 3) + 0.0

    def reopen(self, *trims):
        folder, names = tempfile.mkdtemp(), [obj.Name for obj in (self.piece, *trims)]
        self.addCleanup(shutil.rmtree, folder, True)
        self.doc.saveAs(os.path.join(folder, "held.FCStd"))
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(os.path.join(folder, "held.FCStd"))
        self.addCleanup(lambda name: name in App.listDocuments() and App.closeDocument(name), self.doc.Name)
        self.piece, *trims = [self.doc.getObject(name) for name in names]
        for trim in trims:
            trim.touch()
        self.doc.recompute()
        return trims


class TestTheEndThatStays(Held):
    def test_a_rung_follows_its_legs(self):
        _, both = self.rung(self.bar(V(150, 0, 0), V(150, 320, 0), SHARP), self.piece)
        self.assertEqual(self.span(both), (20, 300))
        # Wider either way, bent more, and past the middle of the bar, where the other end is the nearest one.
        for span, at, legs in ((380, 0, 300), (380, -60, 300), (320, 0, 240), (320, 200, 300), (320, -200, 300)):
            self.path(span, at, legs)
            self.assertEqual(self.span(both), (at + 20, at + span - 20))
        (both,) = self.reopen(both)
        self.assertEqual(self.span(both), (-180, 100))

    def test_one_cut_never_goes_to_the_other_end(self):
        bar = self.bar(V(150, 0, 0), V(150, 320, 0), SHARP)
        places = ((V(150, 20, 0), V(0, 1, 0)), (V(150, 300, 0), V(0, -1, 0)))
        low, high = (self.trim(bar, (self.piece, self.face_at(self.piece, *place))) for place in places)
        self.path(320, 200)
        self.assertEqual((self.span(low), self.span(high)), ((220, 320), (0, 500)))
        self.path(320, 400)
        self.assert_fails(low, "its end does not finish on the target")
        self.path(320, -330)
        self.assert_fails(high, "its end does not finish on the target")
        self.path(320)
        self.assertEqual((self.span(low), self.span(high)), ((20, 320), (0, 300)))


class TestARunThatIsGone(Held):
    """In error, a trim never takes the face its old name is of now."""

    def in_error(self):
        bar = self.bar(V(150, 90, 0), V(150, 260, 0), ROD)
        trim = self.trim(bar, (self.piece, self.face_at(self.piece, V(150, 300, 0), V(0, -1, 0))))
        self.assertEqual(self.span(trim), (90, 300))
        self.names = self.piece.Target[1]
        self.edges(self.names[:3] if self.piece.Placement.Base.y < 100 else self.names[2:])
        self.assertFalse(trim.isValid())
        return trim

    def assert_gone(self, trim, message="select one of its flat faces"):
        """Until its run is back."""
        trim.touch()
        self.assert_fails(trim, message)
        self.edges(self.names)
        self.assertEqual(self.span(trim), (90, 300))

    def test_undone_and_redone(self):
        trim = self.in_error()
        for step in (self.doc.undo, self.doc.redo):
            step()
            self.doc.recompute()
        self.assert_gone(trim)

    def test_saved_and_opened(self):
        self.assert_gone(*self.reopen(self.in_error()))

    def test_copied(self):
        """With what it is made from: told by the copy of the path; in error as the first one, or as Valid."""
        trim = self.in_error()
        for valid in (False, True):
            if valid:
                self.edges(self.names)
            names = {obj.Name for obj in self.doc.Objects}
            self.doc.copyObject(trim, True)
            (copy,) = [obj for obj in self.doc.Objects if obj.Name not in names and hasattr(obj, "TrimmingBoundary")]
            self.assertNotEqual(copy.TrimmingBoundary[0][0], self.piece)
            copy.touch()
            self.doc.recompute()
            self.assertEqual(copy.isValid(), valid, copy.getStatusString())

    def test_made_straight(self):
        """One edge left is a straight piece, that has a face of that name too."""
        trim = self.in_error()
        self.edges(self.names[:1])
        self.assert_gone(*self.reopen(trim), "is not planar")

    def test_only_a_pick_changes_it(self):
        """The same name picked again in the panel is the face there now; Cancel gives back the one told."""
        trim = self.in_error()
        name = self.face_at(self.piece, V(150, 20, 0), V(0, 1, 0))
        with mock.patch.object(trimmed_profile, "pick_target"):  # As FreeCAD may name it.
            trim.TrimmingBoundary = [(self.piece, (name,))]
        self.doc.recompute()
        self.assertFalse(trim.isValid())
        for undo in (1, 0):
            self.doc.UndoMode = undo
            edit, told = ExtendCutTaskPanel(edited=trim), trim.TargetPlace
            edit.set_target(self.piece, (name,))
            self.assertNotEqual(trim.TargetPlace, told)
            edit.reject()
            self.assertEqual(trim.TargetPlace, told)
            self.assertFalse(trim.isValid())
        edit = ExtendCutTaskPanel(edited=trim)
        self.addCleanup(lambda: edit._closed or edit.reject())
        self.assertFalse(edit.accept())
        edit.set_target(self.piece, (name,))
        self.assertFalse(edit.accept())  # It holds the end it cut, all of the bar here: Flip side cuts the other one.
        self.assertIn("does not finish on the target", edit.form.message_label.text())
        edit._flip([trim.TrimmedBody])
        self.assertTrue(edit.accept(), edit.form.message_label.text())
        self.assertEqual(self.span(trim), (20, 260))

    def test_nothing_is_kept_on_a_trim_to_a_straight_piece(self):
        post = self.bar(V(0, 900, 0), V(400, 900, 0), SHARP)
        name, center, normal = self.side(post, Z)
        bar = self.toward(center, normal)
        for trim in (
            self.trim(bar, (post, name)),
            self.trim(bar, (post, ())),
            self.notch(self.toward(center, normal, -5), post),
        ):
            self.assertNotIn("TargetPlace", trim.PropertiesList)


class TestNotchHolds(Held):
    """A Notch follows its bent target; an end it cut that is no longer cut is an error, never the other one alone."""

    def assert_held(self, trim, message="no longer cuts"):
        """In error, also undone and redone, saved and opened; Valid again once the target is back."""
        self.assert_fails(trim, message)
        (trim,) = self.reopen(trim)
        self.assert_fails(trim, message)
        self.path(320)
        self.assertEqual(self.span(trim), self.cut_first)

    def made(self, start, end):
        trim = self.notch(self.bar(V(150, start, 0), V(150, end, 0), ROD), self.piece)
        self.cut_first = self.span(trim)
        return trim

    def test_legs_that_move_apart(self):
        trim = self.made(0, 320)
        self.assertEqual(self.cut_first, (20, 300))
        self.path(330)
        self.assertEqual(self.span(trim), (20, 310))
        self.path(380)
        self.assert_held(trim)

    def test_the_other_end(self):
        """0 to 300 never becomes 20 to 320: the target goes from one end of the bar to the other one."""
        trim = self.made(150, 320)
        self.assertEqual(self.cut_first, (150, 300))
        self.path(320, 150)
        self.assert_held(trim)

    def test_from_one_leg_to_two(self):
        """The end it cut is cut still: it follows, and back."""
        trim = self.made(60, 320)
        self.path(260, 60)
        self.assertEqual(self.span(trim), (80, 300))
        self.assertEqual(self.span(self.notch(trim.TrimmedBody, self.piece)), (80, 300))
        self.path(320)
        self.assertEqual(self.span(trim), self.cut_first)

    def test_a_run_that_goes_away(self):
        for start in (0, 60):
            with self.subTest(start=start):
                trim, names = self.made(start, 320), self.piece.Target[1]
                far = names[2:] if self.piece.Placement.Base.y > 100 else names[:3]
                self.edges(far)
                self.assert_fails(trim, "no longer cuts")
                for step in (self.doc.undo, self.doc.redo):
                    step()
                    self.doc.recompute()
                self.assert_fails(trim, "no longer cuts")
                self.edges(names)
                self.assertEqual(self.span(trim), self.cut_first)

    def test_beside_a_bend(self):
        """Into the bend, which goes away from the bar and comes back."""
        bar = self.bar(V(500, 160, 0), V(355, 160, 0), ROD)
        trim = self.notch(bar, self.piece)
        self.path(320, 0, 240)
        self.assertIn("leaves it as it was", trim.getStatusString())
        self.path(320, 0, 310)
        self.assertEqual(trim.getStatusString(), "Valid")
        self.same(trim.Shape, self.notch(bar, self.piece).Shape)

    def test_picked_again_or_flipped_it_is_cut_as_it_is_now(self):
        trim = self.made(0, 320)
        self.path(380)
        self.assertFalse(trim.isValid())
        edit = NotchTaskPanel(edited=trim)
        self.assertFalse(edit.accept())
        edit.set_target(self.piece, ("",))
        self.assertTrue(edit.accept(), edit._error)
        self.assertEqual(self.span(trim), (20, 320))
        self.path(320, 280)
        self.assertFalse(trim.isValid())
        trim.KeepEnd = "Start"
        self.doc.recompute()
        self.assertEqual(self.span(trim), (0, 260))


if __name__ == "__main__":
    unittest.main()
