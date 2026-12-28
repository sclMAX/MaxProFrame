"""No Extend / Cut up to a whole profile keeps a piece that goes through it: Auto asks for the side, and a chosen side
ends on the face that looks at it.

The profile runs along X from 0 to 400 and the target along Y, 50 mm wide: near the middle, the face seen from the end
farthest from the target may be nearer to that same end than to the other one.
"""

import math
import unittest

import FreeCAD as App
import Part
from miter_helpers import keep_auto_preview, use_language
from PySide import QtCore, QtGui, QtWidgets
from test_end_miter_geometry import CENTER
from test_extend_cut_geometry import ExtendCutFixture

from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.ff_tools import get_param_group
from freecad.maxproframe.profile_factory import make_profile
from freecad.maxproframe.trimmed_profile import _open_outline

UNCLEAR = "{}: the side to keep is not clear: this cut would leave it going through {}. Choose the side with Flip side."
NO_FACE = "Extend / Cut: the profile axis crosses no face of {}."
X = App.Vector(1, 0, 0)
OPENING = ((-15, -15, 0), (15, -15, 0), (15, 15, 0), (-15, 15, 0))


class SideCase(ExtendCutFixture):
    def beam(self, at, lean=0):
        """A 50 mm tube that crosses the X axis at ``at``, ``lean`` mm further along it 200 mm to the side."""
        edge = ((at - lean, -200, 0), (at + lean, 200, 0))
        return self.make_profile(self.make_sketch(edge), "Edge1", **CENTER)

    def kept(self, trim):
        box = trim.Shape.BoundBox
        return round(box.XMin, 3), round(box.XMax, 3)

    def side_face(self, target, direction):
        """Name of the outer long face of ``target`` that looks most along ``direction``, also of a leaning one."""
        faces = [(f.normalAt(0, 0).dot(direction), f.Area, f"Face{i}") for i, f in enumerate(target.Shape.Faces, 1)]
        most = max(along for along, _, _ in faces)
        return (
            max(item for item in faces if item[0] > most - 1e-6)[2]
            if most < 0.999
            else self.face_towards(target, direction)
        )

    def assert_unclear(self, trim, body, target):
        self.assertFalse(trim.isValid())
        self.assertEqual(trim.getStatusString(), UNCLEAR.format(body.Label, target.Label))


class TargetCase(SideCase):
    def across(self, up, at=150, **section):
        """A profile of a catalog section across the X axis at ``at``, ``up`` mm above it."""
        line = self.doc.addObject("Part::Feature", "Line")
        line.Shape = Part.makeLine(App.Vector(at, -300, up), App.Vector(at, 300, up))
        (made,) = make_profile([(line, ["Edge1"])], **section)
        self.doc.recompute()
        return made


class TestAuto(SideCase):
    def test_a_piece_through_the_target_is_an_error_until_a_side_is_chosen(self):
        for at, clear, kept in ((180, "End", (205, 400)), (220, "Start", (0, 195))):
            with self.subTest(at=at):
                body, target = self.profile(0, 400), self.beam(at)
                trim = self.extend_cut(body, target)
                self.assert_unclear(trim, body, target)
                trim.KeepEnd = clear
                self.doc.recompute()
                self.assertEqual(trim.getStatusString(), "Valid")
                self.assertEqual(self.kept(trim), kept)
                self.assertAlmostEqual(trim.Shape.common(target.Shape).Volume, 0, places=4)

    def test_with_a_gap_and_a_leaning_target(self):
        for at, gap, lean in ((180, 3, 0), (180, 0, 100), (215, 10, 60)):
            with self.subTest(at=at, gap=gap, lean=lean):
                body, target = self.profile(0, 400), self.beam(at, lean)
                self.assert_unclear(self.extend_cut(body, target, gap=gap), body, target)

    def test_a_target_moved_to_the_middle_and_away(self):
        body, target = self.profile(0, 400), self.beam(100)
        trim = self.valid_extend_cut(body, target)
        self.assertEqual(self.kept(trim), (125, 400))
        sketch = target.AttachmentSupport[0][0]
        sketch.Placement.Base = X * 80
        self.doc.recompute()
        self.assert_unclear(trim, body, target)
        sketch.Placement.Base = X * 200
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        self.assertEqual(self.kept(trim), (0, 275))


class TestChosenSide(SideCase):
    def test_each_side_ends_on_the_face_that_looks_at_it(self):
        for at in (150, 180, 200, 220, 250):
            for keep, kept in (("Start", (0, at - 25)), ("End", (at + 25, 400))):
                with self.subTest(at=at, keep=keep):
                    body, target = self.profile(0, 400), self.beam(at)
                    trim = self.extend_cut(body, target)
                    trim.KeepEnd = keep
                    self.doc.recompute()
                    self.assertEqual(trim.getStatusString(), "Valid")
                    self.assertEqual(self.kept(trim), kept)
                    self.assertAlmostEqual(trim.Length.Value, kept[1] - kept[0], places=5)

    def test_it_is_the_cut_up_to_that_face(self):
        for at, keep, gap, lean in ((180, "Start", 3, 0), (180, "Start", 0, 100), (220, "End", 4, 60)):
            with self.subTest(at=at, keep=keep, gap=gap, lean=lean):
                body, target = self.profile(0, 400), self.beam(at, lean)
                trim = self.extend_cut(body, target, gap=gap)
                trim.KeepEnd = keep
                near = self.side_face(target, X * (-1 if keep == "Start" else 1))
                same = self.extend_cut(body, target, (near,), gap)
                same.KeepEnd = keep
                self.doc.recompute()
                self.assertEqual((trim.getStatusString(), same.getStatusString()), ("Valid", "Valid"))
                self.assertAlmostEqual(trim.Shape.common(target.Shape).Volume, 0, places=4)
                self.assertAlmostEqual(trim.Shape.cut(same.Shape).Volume, 0, places=4)
                self.assertAlmostEqual(same.Shape.cut(trim.Shape).Volume, 0, places=4)

    def test_what_is_made_over_it_stays_in_its_place(self):
        body, target = self.profile(0, 400), self.beam(180)
        trim = self.extend_cut(body, target)
        trim.KeepEnd = "Start"
        self.doc.recompute()
        up = App.Vector(0, 0, 1)
        top = self.face_towards(trim, up)
        corner = next(
            f"Vertex{index}"
            for index, vertex in enumerate(trim.Shape.Vertexes, 1)
            if vertex.Point.isEqual(App.Vector(0, -25, 25), 1e-6)
        )
        hole = make_drill_hole((trim, (top,)), corner)
        hole.Diameter, hole.OffsetAlong, hole.OffsetAcross = 10, 40, 25
        self.doc.recompute()
        self.assertEqual(hole.getStatusString(), "Valid")
        self.assertFalse(hole.Shape.isInside(App.Vector(40, 0, 24), 1e-6, True))
        self.assertTrue(hole.Shape.isInside(App.Vector(60, 0, 24), 1e-6, True))
        self.assertEqual(self.kept(hole), (0, 155))


class TestAsBefore(SideCase):
    """What was right stays right: a document saved before gets no new error."""

    def test_wherever_auto_does_not_go_through(self):
        for at, kept in ((-100, (-75, 400)), (0, (25, 400)), (150, (175, 400)), (250, (0, 225)), (400, (0, 375))):
            with self.subTest(at=at):
                self.assertEqual(self.kept(self.valid_extend_cut(self.profile(0, 400), self.beam(at))), kept)

    def test_a_face_the_user_picked(self):
        """The far face of the target is a joint too: the profile goes through it up to there."""
        target = self.beam(180)
        far = self.face_towards(target, X)
        self.assertEqual(self.kept(self.valid_extend_cut(self.profile(0, 400), target, (far,))), (0, 205))

    def test_a_piece_that_enters_an_open_target(self):
        for family, size, rotation in (("UPN", "100", 90), ("Equal Leg Angles", "100x100x10", 0)):
            with self.subTest(family=family):
                sketch = self.make_sketch(((150, -200, 0), (150, 200, 0)))
                (target,) = make_profile([(sketch, [])], family, size, rotation=rotation)
                self.doc.recompute()
                trim = self.valid_extend_cut(self.profile(0, 400), target)
                self.assertLess(trim.Shape.BoundBox.XMin, target.Shape.BoundBox.XMax - 5)

    def test_a_gap_that_keeps_it_short_of_the_flange_of_an_open_target(self):
        """It ends 1 mm before a flange 10 mm thick, and touches the other one, as any piece in that hollow."""
        sketch = self.make_sketch(((240, -200, 0), (240, 200, 0)))
        (target,) = make_profile([(sketch, [])], "Equal Leg Angles", "100x100x10")
        self.doc.recompute()
        body = self.profile(0, 400)
        for keep in ("Auto", "Start", "End"):
            with self.subTest(keep=keep):
                cuts = [self.extend_cut(body, target, gap=gap) for gap in (0, 11)]
                for cut in cuts:
                    cut.KeepEnd = keep
                self.doc.recompute()
                self.assertEqual(cuts[1].getStatusString(), "Valid")
                if keep == "Auto":
                    self.assertFalse(cuts[0].isValid())

    def test_over_a_cut_that_already_took_the_piece_out_of_the_target(self):
        body, target = self.profile(0, 400), self.beam(180)
        first = make_extend_cut_profile(body, (target, ()))
        first.KeepEnd = "End"
        self.doc.recompute()
        self.assertEqual(self.kept(first), (205, 400))
        end = self.valid_extend_cut(first, self.beam(450))
        self.assertEqual(self.kept(end), (205, 425))

    def test_a_chosen_side_that_does_not_touch_the_target(self):
        """The target goes through an opening of the profile, or lies against the web of a channel."""
        body = self.profile(0, 400)
        sketch = self.make_sketch(*zip(OPENING, OPENING[1:] + OPENING[:1]))
        sketch.Placement = App.Placement(App.Vector(195, -25, 0), App.Rotation(X, 90))
        opened = make_extruded_cutout(sketch, (body, [self.face_towards(body, App.Vector(0, -1, 0))]))
        path = self.make_sketch(((195, -200, 0), (195, 200, 0)))
        (bar,) = make_profile([(path, [])], "Square", "20x20")
        self.doc.recompute()
        self.assertEqual(opened.getStatusString(), "Valid")
        for gap, end in ((0, 205), (3, 202)):
            for keep, kept in (("Start", (0, end)), ("Auto", None)):
                with self.subTest(gap=gap, keep=keep):
                    trim = self.extend_cut(opened, bar, gap=gap)
                    trim.KeepEnd = keep
                    self.doc.recompute()
                    self.assertEqual(trim.getStatusString(), "Valid")
                    self.assertAlmostEqual(trim.Shape.common(bar.Shape).Volume, 0, places=4)
                    if kept is not None:
                        self.assertEqual(self.kept(trim), kept)


class TestRoundedEdge(TargetCase):
    """The axis enters a turned beam by a rounded edge, where no flat face is crossed."""

    def turned(self, angle, up, lean=0):
        target = self.beam(150, lean)
        target.MakeFillet, target.RadiusLarge, target.RadiusSmall = True, 4, 2
        target.RotationAngle = angle
        target.AttachmentSupport[0][0].Placement.Base = App.Vector(0, 0, up)
        self.doc.recompute()
        return target

    def assert_ends_on(self, trim, target):
        self.assertEqual(trim.getStatusString(), "Valid")
        self.assertAlmostEqual(trim.Shape.common(target.Shape).Volume, 0, places=4)
        self.assertAlmostEqual(trim.Shape.distToShape(target.Shape)[0], 0, places=5)

    def test_the_piece_ends_on_the_beam_not_in_it(self):
        for angle, up in ((45, 0), (45, 2), (45, -2), (30, 8), (20, 12), (10, 20)):
            target = self.turned(angle, up)
            for length, keeps in ((400, ("Auto", "Start", "End")), (100, ("Auto",))):
                trim = self.extend_cut(self.profile(0, length), target)
                for keep in keeps:
                    with self.subTest(angle=angle, up=up, length=length, keep=keep):
                        trim.KeepEnd = keep
                        self.doc.recompute()
                        self.assert_ends_on(trim, target)

    def test_it_is_the_cut_a_sharp_edge_gives(self):
        for angle, up in ((45, 2), (30, 8)):
            with self.subTest(angle=angle, up=up):
                target, sharp = self.turned(angle, up), self.turned(angle, up)
                sharp.MakeFillet = False
                body = self.profile(0, 100)
                rounded, same = self.extend_cut(body, target), self.extend_cut(body, sharp)
                self.assertAlmostEqual(rounded.Shape.cut(same.Shape).Volume, 0, places=4)
                self.assertAlmostEqual(same.Shape.cut(rounded.Shape).Volume, 0, places=4)

    def test_a_slot_on_the_rounded_edge_changes_nothing(self):
        """The walls of a slot are beside the edge too, but they are no side of the beam."""
        target = self.turned(45, 2, lean=73)
        body = self.profile(0, 100)
        whole = self.extend_cut(body, target)
        self.assert_ends_on(whole, target)
        along = App.Vector(73, 200, 0).normalize()
        entry = min(target.Shape.common(Part.makeLine(App.Vector(), X * 300)).Vertexes, key=lambda v: v.X).Point
        for size in ((8, 20, 4), (8, 4, 20), (8, 20, 20)):
            for shift in (-30, 30):
                with self.subTest(size=size, shift=shift):
                    slot = Part.makeBox(*size, App.Vector(*size) * -0.5)
                    slot.Placement = App.Placement(entry + along * shift, App.Rotation(App.Vector(0, 1, 0), along))
                    slotted = self.doc.addObject("Part::Feature", "Slotted")
                    slotted.Shape = target.Shape.cut(slot)
                    trim = self.extend_cut(body, slotted)
                    self.assertAlmostEqual(trim.Length.Value, whole.Length.Value, places=5)
                    self.assertAlmostEqual(trim.Shape.common(slotted.Shape).Volume, 0, places=4)

    def start(self, target):
        trim = self.extend_cut(self.profile(0, 400), target)
        trim.KeepEnd = "Start"
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        return trim

    def test_a_toe_without_a_flat_tip(self):
        """It rounds one side only: there is no sharp edge to end on."""
        for turn, up in ((100, 20.28), (165, -21.69), (175, -21.17)):
            with self.subTest(turn=turn):
                angle = dict(family="Equal Leg Angles", size="40x40x3", rotation=turn)
                rounded, sharp = self.across(up, **angle), self.across(up, make_fillet=False, **angle)
                self.assertAlmostEqual(self.start(sharp).Shape.common(sharp.Shape).Volume, 0, places=3)
                self.assertAlmostEqual(self.start(rounded).Shape.common(rounded.Shape).Volume, 0, places=3)

    def drilled(self, up, turn, side=1, at=150, **dims):
        """A rounded tube across the X axis with a drill hole where the axis enters it from ``side``."""
        beam = self.across(up, at, family="Square Hollow", dims=dims, make_fillet=True, rotation=turn)
        line = Part.makeLine(App.Vector(), X * 500)
        entry = min(beam.Shape.common(line).Vertexes, key=lambda vertex: vertex.X * side)
        face = next(i for i, f in enumerate(beam.Shape.Faces, 1) if f.distToShape(entry)[0] < 1e-6)
        corner = beam.Shape.Faces[face - 1].Vertexes[0].Point
        name = next(f"Vertex{i}" for i, v in enumerate(beam.Shape.Vertexes, 1) if v.Point.isEqual(corner, 1e-6))
        hole = make_drill_hole((beam, (f"Face{face}",)), name)
        reach = entry.Point - corner
        hole.Diameter, hole.OffsetAlong = 7.5, abs(reach.y)
        hole.OffsetAcross = App.Vector(reach.x, 0, reach.z).Length
        self.doc.recompute()
        self.assertEqual(hole.getStatusString(), "Valid")
        return hole

    def test_through_a_hole_and_a_rounded_edge(self):
        """The hole does not count: Auto asks for the side, and each side ends on the beam."""
        hole = self.drilled(-23.92, 251.146, width=100, height=100, thickness=8, radius1=20, radius2=12)
        body = self.profile(0, 400)
        trim = self.extend_cut(body, hole)
        self.assert_unclear(trim, body, hole)
        for keep in ("Start", "End"):
            trim.KeepEnd = keep
            self.doc.recompute()
            self.assert_ends_on(trim, hole)

    def test_with_a_gap_larger_than_the_wall(self):
        hole = self.drilled(-9.45, 23.6, side=-1, at=220, width=50, height=50, thickness=2, radius1=4, radius2=2)
        body = self.profile(0, 400)
        self.assert_unclear(self.extend_cut(body, hole, gap=2.5), body, hole)

    def test_in_the_hollow_of_an_open_profile(self):
        """The axis enters by the toe of a flange and crosses no flat face; the piece meets the other flange."""
        for turn, up in ((60, 40), (120, -40)):
            with self.subTest(turn=turn):
                beam = self.across(up, family="UPN", size="80", rotation=turn)
                trim = self.extend_cut(self.profile(0, 400), beam)
                self.assertEqual(trim.getStatusString(), "Valid")
                self.assertAlmostEqual(trim.Length.Value, 284.449, places=2)
                self.assertGreater(trim.Shape.common(beam.Shape).Volume, 100)

    def test_which_sections_are_open(self):
        def ring(*edges):
            return Part.Face(Part.Wire(Part.__sortEdges__(list(edges))))

        def arc(radius, start, end):
            return Part.makeCircle(radius, App.Vector(), App.Vector(0, 0, 1), start, end)

        def line(*ends):
            return Part.makeLine(*(App.Vector(*end) for end in ends))

        sections = {
            "gutter": (
                ring(arc(20, 180, 360), arc(18, 180, 360), line((-20, 0), (-18, 0)), line((18, 0), (20, 0))),
                True,
            ),
            "half round": (ring(arc(20, 0, 180), line((-20, 0), (20, 0))), False),
            "round": (Part.Face(Part.Wire(Part.makeCircle(20))), False),
        }
        for name, (face, is_open) in sections.items():
            with self.subTest(name=name):
                self.assertEqual(_open_outline(face), is_open)


class TestOpenings(TargetCase):
    """An opening of a whole target on the axis does not count: the piece ends on the side it is in."""

    def slot(self, target, normal, at, along, across):
        """A cutout / Hole through one wall of ``target``, ``along`` by ``across`` mm, on its side towards ``normal``."""
        name = self.face_towards(target, normal)
        sketch = self.doc.addObject("Sketcher::SketchObject", "Slot")
        face = target.Shape.getElement(name)
        side = App.Vector(0, 1, 0)
        sketch.Placement = App.Placement(at, App.Rotation(side, normal.cross(side), normal, "ZXY"))
        corners = [App.Vector(x * along / 2, y * across / 2, 0) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for start, end in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(start, end))
        self.doc.recompute()
        self.assertAlmostEqual((at - face.CenterOfMass).dot(normal), 0, places=6)
        cut = make_extruded_cutout(sketch, (target, [name]))
        cut.CutType = "One wall"
        self.doc.recompute()
        self.assertEqual(cut.getStatusString(), "Valid")
        self.assertLess(cut.Shape.Volume, target.Shape.Volume)
        return cut

    def assert_kept(self, body, target, kept, gaps=(0, 3, 60)):
        """``kept``: KeepEnd to (start, end) of the piece at gap 0."""
        trim = self.extend_cut(body, target)
        for keep, (low, high) in kept.items():
            for gap in gaps:
                with self.subTest(keep=keep, gap=gap):
                    trim.KeepEnd, trim.TrimGap = keep, gap
                    self.doc.recompute()
                    self.assertEqual(trim.getStatusString(), "Valid")
                    ends = (low + gap, high) if low > 0 else (low, high - gap)
                    self.assertEqual(self.kept(trim), tuple(round(end, 3) for end in ends))
        return trim

    def test_a_slot_or_two_facing(self):
        left, right = App.Vector(75, 0, 0), App.Vector(125, 0, 0)
        one = self.slot(self.beam(100), X * -1, left, 20, 20)
        both = self.slot(self.slot(self.beam(100), X * -1, left, 20, 20), X, right, 20, 20)
        for name, target in (("one", one), ("both", both)):
            with self.subTest(name):
                # The other end, through the slot, is no side Auto takes: the beam is nearer the start.
                self.assert_kept(
                    self.profile(0, 400), target, {"Auto": (125, 400), "Start": (0, 75), "End": (125, 400)}
                )
                self.assert_kept(self.profile(0, 50), target, {"Auto": (0, 75)}, gaps=(0, 3))

    def test_auto_near_the_middle_asks_for_the_side(self):
        for facing in (False, True):
            with self.subTest(facing=facing):
                target = self.slot(self.beam(180), X * -1, App.Vector(155, 0, 0), 20, 20)
                if facing:
                    target = self.slot(target, X, App.Vector(205, 0, 0), 20, 20)
                body = self.profile(0, 400)
                self.assert_unclear(self.extend_cut(body, target), body, target)

    def test_a_thin_bar_that_fits_in_the_slot_does_not_enter(self):
        target = self.slot(self.beam(100), X * -1, App.Vector(75, 0, 0), 30, 30)
        body = self.profile(0, 50)
        body.ProfileWidth = body.ProfileHeight = 20
        self.doc.recompute()
        self.assert_kept(body, target, {"Auto": (0, 75)}, gaps=(0,))
        # Who wants to go in picks the face.
        inner = next(
            f"Face{i}"
            for i, f in enumerate(target.Shape.Faces, 1)
            if abs(f.CenterOfMass.x - 123) < 1e-6 and (f.normalAt(0, 0) + X).Length < 1e-6
        )
        self.assertEqual(self.kept(self.extend_cut(body, target, (inner,))), (0, 123))

    def assert_as_without(self, body, target, whole, gaps=(0, 3, 60)):
        """Every side and gap against ``target`` gives what it gives against ``whole``, without its openings."""
        target.Label, whole.Label = "Opened beam", "Whole beam"
        trim, same = self.extend_cut(body, target), self.extend_cut(body, whole)
        for keep in ("Auto", "Start", "End"):
            for gap in gaps:
                with self.subTest(keep=keep, gap=gap):
                    for each in (trim, same):
                        each.KeepEnd, each.TrimGap = keep, gap
                    self.doc.recompute()
                    self.assertEqual(
                        trim.getStatusString().replace(target.Label, "@"),
                        same.getStatusString().replace(whole.Label, "@"),
                    )
                    if same.getStatusString() == "Valid":
                        self.assertEqual(self.kept(trim), self.kept(same))

    def test_a_thin_bar_that_fits_through_the_beam(self):
        """It touches nothing on its way, but it goes through the beam."""
        body = self.profile(0, 400)
        body.ProfileWidth = body.ProfileHeight = 10
        for at in (100, 180, 200, 220):
            whole = self.beam(at)
            one = self.slot(whole, X * -1, App.Vector(at - 25, 0, 0), 20, 20)
            both = self.slot(one, X, App.Vector(at + 25, 0, 0), 20, 20)
            for name, target in (("one", one), ("both", both)):
                with self.subTest(at=at, slots=name):
                    self.assert_as_without(body, target, whole)

    def test_the_hole_does_not_choose_the_end(self):
        """A beam centred on the piece is as near to both ends, with a hole on one side or without it."""
        whole = self.beam(200)
        for side in (1, -1):
            with self.subTest(side=side):
                target = self.slot(whole, X * side, App.Vector(200 + 25 * side, 0, 0), 12, 12)
                self.assert_as_without(self.profile(0, 400), target, whole)

    def test_an_open_or_notched_target_with_a_hole_elsewhere(self):
        """What a trim took off the target is no opening of it."""
        channel = self.across(0, 150, family="UPN", size="100", rotation=90)
        other = self.make_profile(self.make_sketch(((-300, 30, 0), (300, 30, 0))), "Edge1", **CENTER)
        whole = make_notch_profile(channel, other)
        self.doc.recompute()
        self.assertEqual(whole.getStatusString(), "Valid")
        flat = max((f for f in whole.Shape.Faces if isinstance(f.Surface, Part.Plane)), key=lambda f: f.Area)
        normal = flat.normalAt(0, 0)
        at = flat.CenterOfMass
        target = self.slot(whole, normal, App.Vector(at.x, at.y, at.z), 10, 10)
        self.assert_as_without(self.profile(0, 400), target, whole, gaps=(0, 3))

    def test_an_opening_that_reaches_the_cut_end(self):
        """A flat bar cut through by the opening, met at that end: the error is the one of a target without wall."""
        line = self.doc.addObject("Part::Feature", "Line")
        line.Shape = Part.makeLine(App.Vector(300, -300, 0), App.Vector(100, 300, 0))
        dims = dict(width=60, height=10)
        (flat,) = make_profile([(line, ["Edge1"])], family="Flat Sections", dims=dims)
        self.doc.recompute()
        along = App.Vector(-200, 600, 0).normalize()
        side = App.Vector(-along.y, along.x, 0)
        entry = min(flat.Shape.common(Part.makeLine(App.Vector(), X * 500)).Vertexes, key=lambda v: v.X).Point
        sketch = self.doc.addObject("Sketcher::SketchObject", "Slot")
        sketch.Placement = App.Placement(entry, App.Rotation(along, side.cross(along), side, "ZXY"))
        corners = [App.Vector(x * 10, y * 10, 0) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for start, end in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(start, end))
        self.doc.recompute()
        target = make_extruded_cutout(sketch, (flat, [self.side_face(flat, side)]))
        self.doc.recompute()
        self.assertEqual(target.getStatusString(), "Valid")
        body = self.bent(45)
        trim = self.extend_cut(body, target)
        for keep in ("Auto", "Start", "End"):
            with self.subTest(keep=keep):
                trim.KeepEnd = keep
                self.doc.recompute()
                self.assertEqual(trim.getStatusString(), NO_FACE.format(target.Label))

    def test_a_picked_face_is_the_one_cut_to(self):
        """Outside or inside, with the opening on the axis: the user chose it."""
        target = self.slot(self.beam(100), X * -1, App.Vector(75, 0, 0), 20, 20)
        body = self.profile(0, 400)
        for at, side in ((75, -1), (77, 1), (123, -1), (125, 1)):
            name = next(
                f"Face{i}"
                for i, f in enumerate(target.Shape.Faces, 1)
                if abs(f.CenterOfMass.x - at) < 1e-6 and (f.normalAt(0, 0) - X * side).Length < 1e-6
            )
            trim = self.extend_cut(body, target, (name,))
            for keep, kept in (("Auto", (at, 400)), ("Start", (0, at)), ("End", (at, 400))):
                with self.subTest(at=at, keep=keep):
                    trim.KeepEnd = keep
                    self.doc.recompute()
                    self.assertEqual((trim.getStatusString(), self.kept(trim)), ("Valid", kept))
                    self.assertEqual(trim.TrimmingBoundary, [(target, (name,))])

    def test_a_trim_over_the_hole(self):
        """A mitered or cut beam: its side is still there around the opening."""
        target = self.slot(self.beam(100), X * -1, App.Vector(75, 0, 0), 20, 20)
        stop = self.make_profile(self.make_sketch(((-300, 150, 0), (300, 150, 0))), "Edge1", **CENTER)
        target = self.extend_cut(target, stop)
        self.assertEqual(target.getStatusString(), "Valid")
        self.assert_kept(self.profile(0, 50), target, {"Auto": (0, 75)}, gaps=(0, 3))

    def test_no_wall_left_there_is_an_error(self):
        body = self.profile(0, 50)
        for name, along, across, y in (
            ("as wide as the side", 40, 50, 0),
            ("open to the end of the beam", 300, 20, -140),
        ):
            with self.subTest(name):
                target = self.slot(self.beam(100), X * -1, App.Vector(75, y, 0), along, across)
                trim = self.extend_cut(body, target)
                self.assertEqual(trim.getStatusString(), NO_FACE.format(target.Label))

    def test_no_wall_left_on_one_side(self):
        """An error when that side is the one the piece would end on, never the other end instead."""
        error = "no face"
        for at, normal, kept in (
            (100, X * -1, {"Auto": (125, 400), "Start": error, "End": (125, 400)}),
            (100, X, {"Auto": error, "Start": (0, 75), "End": error}),
            (180, X * -1, {"Auto": error, "Start": error, "End": (205, 400)}),
            (180, X, {"Auto": error, "Start": (0, 155), "End": error}),
        ):
            target = self.slot(self.beam(at), normal, App.Vector(at, 0, 0) + normal * 25, 30, 50)
            trim = self.extend_cut(self.profile(0, 400), target)
            for keep, ends in kept.items():
                with self.subTest(at=at, normal=normal.x, keep=keep):
                    trim.KeepEnd = keep
                    self.doc.recompute()
                    valid = trim.getStatusString() == "Valid"
                    self.assertEqual(self.kept(trim) if valid else error, ends, trim.getStatusString())
                    if not valid:
                        self.assertEqual(trim.getStatusString(), NO_FACE.format(target.Label))
        # Through both: no wall to be seen from the end chosen.
        through = self.slot(
            self.slot(self.beam(180), X * -1, App.Vector(155, 0, 0), 60, 30), X, App.Vector(205, 0, 0), 30, 50
        )
        trim = self.extend_cut(self.profile(0, 400), through)
        for keep, status in (("Auto", NO_FACE), ("Start", "Valid"), ("End", NO_FACE)):
            with self.subTest(through=keep):
                trim.KeepEnd = keep
                self.doc.recompute()
                self.assertEqual(trim.getStatusString(), status.format(through.Label))
                if status == "Valid":
                    self.assertEqual(self.kept(trim), (0, 155))
        behind = self.slot(self.beam(100), X, App.Vector(125, 0, 0), 30, 50)
        self.assertEqual(self.kept(self.extend_cut(self.profile(0, 50), behind)), (0, 75))

    def bent(self, turn):
        """A 40x40x3 tube with two straight ends of 200 mm: along X from the origin, and ``turn`` degrees from it."""
        path = self.doc.addObject("Sketcher::SketchObject", "Bent")
        center, angle = App.Vector(200, 100, 0), math.radians(turn)
        bend = Part.ArcOfCircle(Part.Circle(center, App.Vector(0, 0, 1), 100), -math.pi / 2, angle - math.pi / 2)
        way = App.Vector(math.cos(angle), math.sin(angle), 0)
        start = center + App.Vector(math.sin(angle), -math.cos(angle), 0) * 100
        ends = ((App.Vector(), App.Vector(200, 0, 0)), (start, start + way * 200))
        path.addGeometry([Part.LineSegment(*ends[0]), bend, Part.LineSegment(*ends[1])], False)
        self.doc.recompute()
        (made,) = make_profile([(path, [])], family="Square Hollow", size="40x3.0")
        self.doc.recompute()
        return made

    def test_a_bent_piece(self):
        bent = self.bent(90)
        for at, side, low in ((-60, 1, -35), (60, 1, 85)):
            with self.subTest(at=at):
                target = self.slot(self.beam(at), X * side, App.Vector(at + 25 * side, 0, 0), 20, 20)
                trim = self.extend_cut(bent, target)
                self.assertEqual(trim.getStatusString(), "Valid")
                self.assertEqual(self.kept(trim)[0], low)

    def test_a_bent_piece_whose_other_end_misses_the_target(self):
        """The line of the other end passes beyond the beam, or through a side without wall: that is no error of this one."""
        for turn in (45, 60, 90, 135):
            bent = self.bent(turn)
            for at in (-60, 60, 120):
                for y in (80, -80):
                    with self.subTest(turn=turn, at=at, y=y):
                        plain = self.beam(at)
                        drilled = self.slot(plain, X, App.Vector(at + 25, y, 0), 20, 50)
                        same, trim = self.extend_cut(bent, plain), self.extend_cut(bent, drilled)
                        self.assertEqual((same.getStatusString(), trim.getStatusString()), ("Valid", "Valid"))
                        self.assertAlmostEqual(trim.Shape.cut(same.Shape).Volume, 0, places=3)
                        self.assertAlmostEqual(same.Shape.cut(trim.Shape).Volume, 0, places=3)

    def test_the_end_wall_of_a_slot_as_wide_as_the_side(self):
        """A thin leaning bar meets it inside the beam: that is no end of the beam."""
        target = self.slot(self.beam(100), X * -1, App.Vector(75, 0, 0), 60, 50)
        body = self.make_profile(self.make_sketch(((0, -23.2, 0), (60, 18.8, 0))), "Edge1", **CENTER)
        body.ProfileWidth = body.ProfileHeight = 10
        self.doc.recompute()
        trim = self.extend_cut(body, target)
        self.assertEqual(trim.getStatusString(), NO_FACE.format(target.Label))

    def test_a_hole_elsewhere_changes_nothing(self):
        target = self.slot(self.beam(100), X * -1, App.Vector(75, 80, 0), 20, 20)
        self.assert_kept(self.profile(0, 400), target, {"Auto": (125, 400), "Start": (0, 75), "End": (125, 400)})
        # The end of the beam, met head on.
        end = self.make_profile(self.make_sketch(((24, -600, 0), (24, -300, 0))), "Edge1", **CENTER)
        straight = self.slot(self.beam(0), X * -1, App.Vector(-25, 80, 0), 20, 20)
        plain = self.extend_cut(end, self.beam(0))
        drilled = self.extend_cut(end, straight)
        self.assertEqual((plain.getStatusString(), drilled.getStatusString()), ("Valid", "Valid"))
        self.assertAlmostEqual(plain.Length.Value, drilled.Length.Value, places=6)

    def test_the_hollow_of_an_open_profile_is_no_opening(self):
        channel = self.across(0, 150, family="UPN", size="100", rotation=0)
        plain = {k: self.kept_with(channel, k) for k in ("Auto", "Start", "End")}
        hole = self.slot(channel, App.Vector(0, 0, 1), App.Vector(150, 100, channel.Shape.BoundBox.ZMax), 10, 10)
        self.assertEqual({k: self.kept_with(hole, k) for k in plain}, plain)

    def kept_with(self, target, keep):
        trim = self.extend_cut(self.profile(0, 400), target)
        trim.KeepEnd = keep
        self.doc.recompute()
        return (
            trim.getStatusString() == "Valid"
            and self.kept(trim)
            or (trim.getStatusString().replace(target.Label, ""), 0)
        )


class TestLargeGap(SideCase):
    def test_with_a_side_chosen_the_gap_is_from_the_face_that_looks_at_it(self):
        for gap in (0, 10, 49, 51, 80):
            for at, keep, kept in ((180, "Start", (0, 155 - gap)), (220, "End", (245 + gap, 400))):
                with self.subTest(gap=gap, keep=keep):
                    trim = self.extend_cut(self.profile(0, 400), self.beam(at), gap=gap)
                    trim.KeepEnd = keep
                    self.doc.recompute()
                    self.assertEqual((trim.getStatusString(), self.kept(trim)), ("Valid", kept))

    def test_auto_stays_as_it_was(self):
        self.assertEqual(self.kept(self.extend_cut(self.profile(0, 400), self.beam(180), gap=60)), (0, 145))


class TestPanel(SideCase):
    def setUp(self):
        super().setUp()
        keep_auto_preview(self, True)
        self.doc.UndoMode = 1

    def test_it_is_told_while_the_cut_is_set_and_flip_side_solves_it(self):
        body, target = self.profile(0, 400), self.beam(180)
        panel = ExtendCutTaskPanel([(target, ("",)), (body, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        self.assertIn(UNCLEAR.format(body.Label, target.Label), panel.form.message_label.text())

        panel.form.profiles_list.item(0).setSelected(True)
        panel.form.flip_button.click()

        self.assertEqual(panel.form.message_label.text(), "")
        self.assertTrue(panel.accept(), panel._error)
        (trim,) = (obj for obj in self.doc.Objects if getattr(obj, "TrimmedBody", None) == body)
        self.assertEqual((trim.KeepEnd, self.kept(trim)), ("End", (205, 400)))

    def click_row(self, panel, row, keys=QtCore.Qt.NoModifier):
        """A real click on a row, which replaces the selection without ``keys``."""
        rows = panel.form.profiles_list
        at = QtCore.QPointF(rows.visualItemRect(rows.item(row)).center())
        left = QtCore.Qt.LeftButton
        for kind, held in (
            (QtCore.QEvent.MouseButtonPress, left),
            (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton),
        ):
            event = QtGui.QMouseEvent(kind, at, rows.viewport().mapToGlobal(at), left, held, keys)
            QtWidgets.QApplication.sendEvent(rows.viewport(), event)

    def rows(self, panel):
        rows = [panel.form.profiles_list.item(row) for row in range(panel.form.profiles_list.count())]
        return [item.text().split(" (")[0] for item in rows if item.isSelected()]

    def test_the_profiles_that_ask_for_their_side_are_selected(self):
        first, clear, second = self.profile(0, 400), self.profile(0, 500), self.profile(0, 400)
        panel = ExtendCutTaskPanel([(self.beam(180), ("",)), *((body, ("",)) for body in (first, clear, second))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        self.assertEqual(self.rows(panel), [first.Label, second.Label])
        self.assertTrue(panel.form.flip_button.isEnabled())
        panel.form.flip_button.click()
        self.assertEqual(panel.form.message_label.text(), "")
        self.assertEqual(panel.keep_ends, {first.Name: "End", second.Name: "End"})

    def test_a_row_the_user_selected_stays(self):
        unclear, clear = self.profile(0, 400), self.profile(0, 500)
        panel = ExtendCutTaskPanel([(self.beam(180), ("",)), (unclear, ("",)), (clear, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        self.click_row(panel, 1)
        panel.form.sb_gap.setValue(3)
        panel._update_preview()
        self.assertIn("the side to keep is not clear", panel.form.message_label.text())
        self.assertEqual(self.rows(panel), [clear.Label])

    def gap(self, panel, value):
        panel.form.sb_gap.setValue(value)
        panel._update_preview()

    def test_a_selection_is_never_changed(self):
        first, second = self.profile(0, 400), self.profile(0, 400)
        panel = ExtendCutTaskPanel([(self.beam(180), ("",)), (first, ("",)), (second, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        both = [first.Label, second.Label]
        for gap in (60, 300, 3):  # The one the panel made: no profile asks, another error, both ask.
            self.gap(panel, gap)
            self.assertEqual(self.rows(panel), both, gap)
        self.click_row(panel, 1)
        for gap in (0, 60, 0):
            self.gap(panel, gap)
            self.assertEqual(self.rows(panel), [second.Label], gap)

    def test_an_empty_selection_is_looked_at_again(self):
        """After a change of the gap, and after a profile leaves the list."""
        first, clear, second = self.profile(0, 400), self.profile(0, 500), self.profile(0, 400)
        panel = ExtendCutTaskPanel([(self.beam(180), ("",)), *((body, ("",)) for body in (first, clear, second))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        panel.form.profiles_list.clearSelection()
        self.gap(panel, 3)
        self.assertEqual(self.rows(panel), [first.Label, second.Label])
        self.click_row(panel, 0)
        panel.form.remove_button.click()
        panel._update_preview()
        self.assertEqual(self.rows(panel), [second.Label])

    def test_ok_while_editing_selects_the_profile_that_asks(self):
        param, name = get_param_group(writable=True), ExtendCutTaskPanel.auto_preview_param
        self.addCleanup(param.SetBool, name, param.GetBool(name, True))
        trim = self.extend_cut(self.profile(0, 400), self.beam(180))
        for auto in (True, False):
            with self.subTest(auto=auto):
                param.SetBool(name, auto)
                panel = ExtendCutTaskPanel(edited=trim)
                self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
                self.assertFalse(panel.accept())
                self.assertIn("the side to keep is not clear", panel.form.message_label.text())
                self.assertTrue(panel.form.flip_button.isEnabled())
                panel.reject()

    def test_nothing_is_selected_when_no_profile_asks(self):
        body, target = self.profile(0, 500), self.beam(180)
        panel = ExtendCutTaskPanel([(target, ("",)), (body, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        self.assertEqual(self.rows(panel), [])
        panel.form.sb_gap.setValue(400)  # Another error.
        panel._update_preview()
        self.assertNotEqual(panel.form.message_label.text(), "")
        self.assertEqual(self.rows(panel), [])

    def test_flip_side_twice_takes_the_other_side_not_the_error_again(self):
        body, target = self.profile(0, 400), self.beam(180)
        panel = ExtendCutTaskPanel([(target, ("",)), (body, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        for keep, kept in (("End", (205, 400)), ("Start", (0, 155)), ("End", (205, 400))):
            panel.form.profiles_list.item(0).setSelected(True)
            panel.form.flip_button.click()
            self.assertEqual(panel.form.message_label.text(), "")
            (trim,) = (obj for obj in self.doc.Objects if getattr(obj, "TrimmedBody", None) == body)
            self.assertEqual((trim.KeepEnd, self.kept(trim)), (keep, kept))

    def test_flip_side_takes_the_gap_of_the_panel(self):
        """60 mm keep the piece of Auto short of the target, so flipping twice is Auto again; 300 mm leave no piece."""
        param, name = get_param_group(writable=True), ExtendCutTaskPanel.auto_preview_param
        self.addCleanup(param.SetBool, name, param.GetBool(name, True))
        param.SetBool(name, False)
        for gap, valid in ((60, True), (300, False)):
            with self.subTest(gap=gap):
                body, target = self.profile(0, 400), self.beam(180)
                panel = ExtendCutTaskPanel([(target, ("",)), (body, ("",))])
                self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
                panel.form.sb_gap.setValue(gap)
                row = panel.form.profiles_list.item(0).text()
                for _ in range(2 if valid else 1):
                    panel.form.profiles_list.item(0).setSelected(True)
                    panel.form.flip_button.click()
                self.assertEqual(panel.form.profiles_list.item(0).text(), row)
                self.assertEqual(panel.keep_ends, {})
                self.assertEqual(panel.form.message_label.text() == "", valid)
                panel.reject()

    def test_flip_side_of_another_profile_while_one_asks_for_its_side(self):
        unclear, clear = self.profile(0, 400), self.profile(0, 500)
        target = self.beam(180)
        panel = ExtendCutTaskPanel([(target, ("",)), (unclear, ("",)), (clear, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        text = UNCLEAR.format(unclear.Label, target.Label)
        self.assertIn(text, panel.form.message_label.text())
        self.click_row(panel, 1)
        panel.form.flip_button.click()
        self.assertEqual(panel.keep_ends, {clear.Name: "Start"})
        self.assertIn(text, panel.form.message_label.text())
        panel._flip([unclear])
        self.assertEqual(panel.form.message_label.text(), "")
        self.assertEqual(panel.keep_ends, {clear.Name: "Start", unclear.Name: "End"})

    def test_a_trim_in_error_is_solved_by_editing_it(self):
        body, target = self.profile(0, 400), self.beam(180)
        trim = self.extend_cut(body, target)
        self.assert_unclear(trim, body, target)
        panel = ExtendCutTaskPanel(edited=trim)
        self.addCleanup(lambda: panel._closed or panel.reject())
        self.assertIn(UNCLEAR.format(body.Label, target.Label), panel.form.message_label.text())
        self.assertTrue(panel.form.flip_button.isEnabled())
        panel.form.flip_button.click()
        self.assertTrue(panel.accept(), panel._error)
        self.assertEqual((trim.getStatusString(), trim.KeepEnd, self.kept(trim)), ("Valid", "End", (205, 400)))

    def test_it_is_told_in_the_language_of_the_user(self):
        for language, locale, text in (
            (
                "Spanish",
                "es_ES",
                "{}: no está claro qué lado conservar: este corte lo dejaría atravesando {}. Elegí el "
                "lado con Invertir lado.",
            ),
            (
                "Russian",
                "ru_RU",
                "{}: неясно, какую сторону оставить: при такой обрезке профиль проходил бы сквозь {}. "
                "Выберите сторону кнопкой «Обратная сторона».",
            ),
        ):
            with self.subTest(language=language):
                use_language(self, language, locale)
                body, target = self.profile(0, 400), self.beam(180)
                self.assertEqual(self.extend_cut(body, target).getStatusString(), text.format(body.Label, target.Label))

    def test_flip_side_keeps_an_error_of_something_else_in_sight(self):
        """With Update automatically off, Flip side makes the preview itself: its error is not one of the side."""
        param = get_param_group(writable=True)
        name = ExtendCutTaskPanel.auto_preview_param
        self.addCleanup(param.SetBool, name, param.GetBool(name, True))
        param.SetBool(name, False)
        body, target = self.profile(0, 400), self.beam(180)
        panel = ExtendCutTaskPanel([(target, (self.face_towards(target, X * -1),)), (body, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        panel.form.sb_gap.setValue(300)
        row = panel.form.profiles_list.item(0).text()
        panel.form.profiles_list.item(0).setSelected(True)
        panel.form.flip_button.click()
        self.assertTrue(panel.form.message_label.text().startswith(f"{body.Label}_Tr: "))  # The failed trim's own.
        self.assertEqual(panel.form.profiles_list.item(0).text(), row)


if __name__ == "__main__":
    unittest.main()
