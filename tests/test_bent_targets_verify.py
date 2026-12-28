"""A bent target met from leg to leg (curved profiles T6b, S8, S4): the findings of its verification."""

import unittest

import FreeCAD as App
import Part
from miter_helpers import keep_auto_preview
from test_bent_bevels import SHARP, TILTS
from test_bent_cut_list import PIPE
from test_bent_targets import TargetCase
from test_profile_chain import ANGLE, FRAME, arc, line

from freecad.maxproframe import profile_factory
from freecad.maxproframe._utils import recompute_frame_objects
from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import make_notch_profile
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


class TestFromLegToLeg(TargetCase):
    def test_from_a_joint_of_two_runs(self):
        """In the middle of the longest side of a closed piece, where it is joined, and where a side is drawn as two
        edges: both runs are the leg the kept end is in."""
        low, high = App.Vector(250, 0, 0), App.Vector(250, 300, 0)
        split = [200, 100, (60, 90, 0), 200, (60, 90, 0), 300]
        for path, start, end, other in ((self.sketch(FRAME), high, low, 0), (self.route(split), A, B, 5)):
            with self.subTest(start=tuple(start)):
                bent, welded = self.modes(path, SHARP)
                bar, name = self.bar(start, end, ROD), f"Edge{other + 1}"
                (leg,) = [piece for piece in welded if piece.Target[1] == [name]]
                self.same(self.trim(bar, (bent, ())).Shape, self.trim(bar, (leg, ())).Shape)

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
                    self.same(self.trim(bar, (bent, ())).Shape, self.trim(bar, (far, ())).Shape)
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


class TestEachLegKeepsItsCut(TargetCase):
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
        self.assertIn("is not planar", trim.getStatusString())
        self.assertAlmostEqual(trim.Length.Value, length, places=4)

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
        both = self.trim(self.trim(rung, (bent, ())), (bent, ()), keep="End")
        for trim, flipped in ((both, True), (both.TrimmedBody, False)):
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

    def test_a_rung_cut_twice_by_script(self):  # B6: an error, not the first cut again
        bent = self.bent(WIDE, SHARP)
        first = self.trim(self.bar(V(150, 0, 0), V(150, 320, 0), ROD), (bent, ()))
        again = make_extend_cut_profile(first, (bent, ()))
        self.assert_fails(again, f"{first.Label} already cuts that end to this target")
        again.KeepEnd = "End"
        self.doc.recompute()
        self.assertEqual((again.getStatusString(), round(again.Length.Value, 4)), ("Valid", 280))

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
        first = self.trim(rung, (bent, ()))
        both = self.trim(first, (bent, ()), keep="End")
        for trim in (both, first):
            edit = ExtendCutTaskPanel(edited=trim)
            edit.set_target(same, ("",))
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


if __name__ == "__main__":
    unittest.main()
