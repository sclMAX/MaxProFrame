"""KeepEnd names an end of the path; a trim cuts the same tip whatever way its path runs (curved profiles T6a, S8, L71)."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import FreeCADGui as Gui
import Part
from miter_helpers import keep_auto_preview
from test_bent_bevels import FLAT, SHARP
from test_bent_trims import TrimCase, U, X, Y, Z
from test_headless_gui_restore import settle_tree
from test_profile_chain import TEARDROP, line

from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import NotchTaskPanel, make_notch_profile
from freecad.maxproframe.describe import describe
from freecad.maxproframe.parametric_line import make_line_between_vertices
from freecad.maxproframe.profile_factory import make_profile
from freecad.maxproframe.trimmed_profile import TrimmedProfile

GONE = (
    "{}: the end this cut was made at is no longer in its path: put it back, or edit the cut and choose its end again"
)
OTHER = {"Start": "End", "End": "Start", "Auto": "Auto"}


class TipCase(TrimCase):
    def setUp(self):
        super().setUp()
        keep_auto_preview(self, False)

    def drawn(self, a, b):
        """(sketch, tube) of a line from ``a`` to ``b`` along X."""
        sketch = self.sketch([line(a, 0, b, 0)])
        (tube,) = make_profile([(sketch, ["Edge1"])], **SHARP)
        self.doc.recompute()
        return sketch, tube

    def draw(self, sketch, *ends):
        """The line drawn again, another one for FreeCAD, from (x, y) to (x, y), and its tube put on it."""
        tubes = [obj for obj in sketch.InList if hasattr(obj, "Target")]
        sketch.delGeometry(0)
        sketch.addGeometry(line(*ends))
        self.doc.recompute()
        for tube in tubes:
            if tube.Target[1] != ["Edge1"]:  # Out of its place, FreeCAD does not take it for the one it was.
                self.follow(tube, ["Edge1"])
            self.assertEqual(tube.getStatusString(), "Valid")

    def follow(self, piece, names):
        """``piece`` over the edges ``names`` of its path."""
        path = piece.Target[0]
        piece.Target, piece.AttachmentSupport = (path, names), [(path, names[0])]
        self.doc.recompute()

    def drag(self, sketch, **ends):
        """The ends of the line (first, last) moved to (x, y): it is the same line."""
        curve = sketch.Geometry[0]
        first, last = (
            ends.get(name, (at.x, at.y)) for name, at in (("first", curve.StartPoint), ("last", curve.EndPoint))
        )
        # First out of the way, for neither to be on the other one.
        for point, place in ((1, (-7e3, 5e3)), (2, last), (1, first)):
            sketch.moveGeometry(0, point, App.Vector(*place, 0), False)
        self.assertLess((sketch.Geometry[0].StartPoint - App.Vector(*first, 0)).Length, 1e-6)
        self.assertLess((sketch.Geometry[0].EndPoint - App.Vector(*last, 0)).Length, 1e-6)
        self.doc.recompute()

    def wall_x(self, x):
        return self.wall(X * x, X), ("Face1",)

    def post_x(self, x):
        return self.bar(X * x - Y * 200, X * x + Y * 200, SHARP), ()

    def trim(self, body, target, gap=0.0, keep="Auto", joint=make_extend_cut_profile):
        if joint is make_extend_cut_profile:
            return super().trim(body, target, gap, keep)
        made = joint(body, target[0], gap)
        made.KeepEnd = keep
        self.doc.recompute()
        return made

    def runs(self, trim, low, high, keep=None):
        """``trim`` is Valid and goes from ``low`` to ``high`` along X."""
        self.assertEqual(trim.getStatusString(), "Valid")
        box = trim.Shape.BoundBox
        self.assertAlmostEqual(box.XMin, low, places=4)
        self.assertAlmostEqual(box.XMax, high, places=4)
        self.assertAlmostEqual(trim.Length.Value, high - low, places=4)
        self.assertNotIn("Touched", trim.State)
        if keep is not None:
            self.assertEqual(trim.KeepEnd, keep)

    def assert_gone(self, trim, before):
        """In error for the tip, and as it was ``before`` (state)."""
        profile = trim.TrimmedBody
        self.assertEqual(trim.getStatusString(), GONE.format(profile.Label))
        self.assertEqual(self.state(trim), before)

    def state(self, trim):
        box = trim.Shape.BoundBox
        kept = getattr(trim, "KeptTips", "")
        return (
            trim.KeepEnd,
            kept,
            trim.Length.Value,
            round(trim.Shape.Volume, 3),
            round(box.XMin, 4),
            round(box.XMax, 4),
        )

    def reopen(self, *objects):
        """``objects`` in the document saved and opened again."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.doc.saveAs(os.path.join(folder, "tips.FCStd"))
        names = [obj.Name for obj in objects]
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(os.path.join(folder, "tips.FCStd"))
        self.addCleanup(lambda opened: opened in App.listDocuments() and App.closeDocument(opened), self.doc.Name)
        return [self.doc.getObject(name) for name in names]

    def draft(self, *points, radius=0):
        import Draft

        wire = Draft.make_wire([App.Vector(*point) for point in points], face=False)
        wire.FilletRadius = radius
        self.doc.recompute()
        return wire

    def reverse(self, wire):
        """Reverse Wire of Draft."""
        wire.Points = wire.Points[::-1]
        self.doc.recompute()

    def draft_u(self):
        """A bent tube over a Draft wire: legs along X, to x = 0, at y = 0 and y = 300."""
        wire = self.draft((0, 0, 0), (400, 0, 0), (400, 300, 0), (0, 300, 0), radius=60)
        return wire, self.make(wire, SHARP)

    def leg_ends(self, trim):
        """The lowest X of the legs of draft_u at y = 0 and y = 300."""
        self.assertEqual(trim.getStatusString(), "Valid")
        found = []
        for y in (0, 300):
            leg = trim.Shape.common(Part.makeBox(1000, 60, 60, App.Vector(-600, y - 30, -30)))
            found.append(round(leg.BoundBox.XMin, 3))
        return found


# A line from 0 to 400: (joint, target, gap, {KeepEnd: what is left}).
STRAIGHT = (
    (make_extend_cut_profile, "wall_x", 5, {"Auto": (0, 295), "Start": (0, 295), "End": (305, 400)}),
    (make_extend_cut_profile, "post_x", 0, {"Auto": (0, 280), "Start": (0, 280), "End": (320, 400)}),
    (make_notch_profile, "post_x", 2, {"Auto": (0, 278), "Start": (0, 278), "End": (322, 400)}),
)


class TestTheOtherWay(TipCase):
    """Rule 1."""

    def test_a_line_drawn_again_from_its_other_end(self):
        self.assert_same_tip(STRAIGHT[:2])

    def test_a_line_drawn_again_under_a_notch(self):
        self.assert_same_tip(STRAIGHT[2:])

    def assert_same_tip(self, joints):
        for joint, target, gap, cases in joints:
            for keep, left in cases.items():
                with self.subTest(joint=joint.__name__, target=target, keep=keep):
                    sketch, tube = self.drawn(0, 400)
                    trim = self.trim(tube, getattr(self, target)(300), gap, keep, joint)
                    self.runs(trim, *left, keep)
                    self.draw(sketch, 400, 0, 0, 0)
                    self.runs(trim, *left, OTHER[keep])
                    self.draw(sketch, 0, 0, 400, 0)
                    self.runs(trim, *left, keep)

    def test_a_draft_line_reversed(self):
        wire = self.draft((0, 0, 0), (400, 0, 0))
        (tube,) = make_profile([(wire, ["Edge1"])], **SHARP)
        self.doc.recompute()
        trim = self.trim(tube, self.wall_x(300), keep="End")
        self.reverse(wire)
        self.runs(trim, 300, 400, "Start")
        self.reverse(wire)
        self.runs(trim, 300, 400, "End")

    def test_a_draft_wire_reversed_under_a_bent_piece(self):
        wire, u = self.draft_u()
        for keep in ("Start", "End"):
            with self.subTest(keep=keep):
                trim = self.trim(u, self.wall_x(-50), keep=keep)
                ends, before = self.leg_ends(trim), trim.Shape.copy()
                self.assertEqual(sorted(ends), [-50, 0])
                for kept in (OTHER[keep], keep):
                    self.reverse(wire)
                    self.assertEqual((trim.KeepEnd, self.leg_ends(trim)), (kept, ends))
                    self.same(trim.Shape, before)

    def test_each_trim_of_a_bent_piece_keeps_its_leg(self):
        wire, u = self.draft_u()
        lower = self.trim(u, self.wall_x(-50), keep="Start")
        ends = self.leg_ends(lower)
        upper = self.trim(lower, self.wall_x(30), keep="End")
        both = self.leg_ends(upper)
        self.assertEqual((sorted(ends), sorted(both)), ([-50, 0], [-50, 30]))
        self.assertEqual(both.index(-50), ends.index(-50))
        for keep in ("End", "Start"):
            self.reverse(wire)
            self.assertEqual((self.leg_ends(lower), self.leg_ends(upper)), (ends, both))
            self.assertEqual((lower.KeepEnd, upper.KeepEnd), (keep, OTHER[keep]))

    def test_a_sharp_loop_turned_round(self):
        """Its two tips are at one point: their directions tell them."""
        piece = self.make(self.path([curve.toShape() for curve in TEARDROP]))
        trim = self.trim(piece, self.wall_at(piece, 0, -40), keep="End")
        before = trim.Shape.copy()
        for kept in ("Start", "End"):
            piece.MapReversed = not piece.MapReversed
            piece.MapPathParameter = 0 if piece.MapReversed else 1
            self.follow(piece, piece.Target[1][::-1])
            self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", kept))
            self.same(trim.Shape, before)


class TestTurnedInSpace(TipCase):
    """The tips are told in the coordinates of the sketch: one turned round is the same path."""

    def test_the_sketch_or_its_part(self):
        for holder in ("sketch", "part"):
            for keep, left in (("End", (100, 300)), ("Start", (-100, 100))):
                with self.subTest(holder=holder, keep=keep):
                    sketch, tube = self.drawn(-100, 300)
                    moved, wall = sketch, self.wall_x(100)
                    trim = self.trim(tube, wall, keep=keep)
                    self.runs(trim, *left)
                    if holder == "part":
                        moved = self.doc.addObject("App::Part", "Part")
                        for obj in (sketch, tube, trim, wall[0]):
                            moved.addObject(obj)
                        self.doc.recompute()
                    moved.Placement = App.Placement(X * 200, App.Rotation(Z, 180))
                    self.doc.recompute()
                    # The part takes the wall with it: nothing changes in it.
                    turned = left if holder == "part" else {"End": (-100, 100), "Start": (100, 300)}[keep]
                    self.runs(trim, *turned, keep)

    def test_a_draft_wire_moved_and_turned(self):
        wire, u = self.draft_u()
        trim = self.trim(u, self.wall_x(30), keep="End")
        volume = trim.Shape.Volume
        wire.Placement = App.Placement(App.Vector(5, 300, 0), App.Rotation(X, 180))
        self.doc.recompute()
        self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", "End"))
        self.assertAlmostEqual(trim.Shape.Volume, volume, delta=5e3)


class TestAnotherFrame(TipCase):
    """S8: the same tip or an error, also when the points of the path are told in other coordinates than before."""

    def held(self, trim, low, high):
        """In error, or from ``low`` to ``high`` along X."""
        if trim.isValid():
            self.runs(trim, low, high)

    def tube_on(self, path):
        (tube,) = make_profile([(path, ["Edge1"])], **SHARP)
        self.doc.recompute()
        return tube

    def test_a_frame_turned_round_with_its_target(self):  # B1
        """The line between two vertices of a sketch, and the wall, go round with it: nothing changes in the piece."""
        for axis in (Z, Y):
            for keep, left in (("End", (-200, -100)), ("Start", (-100, 200))):
                with self.subTest(axis=tuple(axis), keep=keep):
                    sketch = self.sketch([line(-200, 0, 200, 0)])
                    path = make_line_between_vertices((sketch, "Vertex1"), (sketch, "Vertex2"), doc=self.doc)
                    wall, faces = self.wall_x(100)
                    trim = self.trim(self.tube_on(path), (wall, faces), keep=keep)
                    turned = App.Placement(App.Vector(), App.Rotation(axis, 180))
                    sketch.Placement = turned
                    wall.Placement = turned.multiply(wall.Placement)
                    self.doc.recompute()
                    self.held(trim, *left)

    def test_what_only_gives_a_number_is_turned(self):
        """A line as long as a post says is not made from it: turning the post leaves the line where it is."""
        post = self.doc.addObject("Part::Box", "Post")
        post.Height, post.Placement.Base = 1000, App.Vector(100, 50, 0)
        path = self.doc.addObject("Part::Line", "Line")
        path.X1 = path.Y1 = path.Z1 = path.Y2 = path.Z2 = 0
        path.setExpression("X2", "Post.Height")
        self.doc.recompute()
        for keep, low, high in (("Start", 0, 400), ("End", 400, 1000)):
            with self.subTest(keep=keep):
                trim = self.trim(self.tube_on(path), self.wall_x(400), keep=keep)
                self.runs(trim, low, high)
                for turn in (180, 90, 0):
                    post.Placement.Rotation = App.Rotation(Z, turn)
                    path.touch()
                    self.doc.recompute()
                    self.runs(trim, low, high, keep)

    def test_a_path_in_another_sketch(self):  # B2 a, b
        """The line of a sketch that looks the other way: its points say nothing of those of the first one."""
        for ends in ((200, 0, -200, 0), (-200, 0, 200, 0)):  # From -200 to 200 in the document, and back.
            for keep, left in (("End", (100, 200)), ("Start", (-200, 100))):
                with self.subTest(ends=ends, keep=keep):
                    _, tube = self.drawn(-200, 200)
                    trim = self.trim(tube, self.wall_x(100), keep=keep)
                    other = self.sketch([line(*ends)])
                    other.Placement.Rotation = App.Rotation(Z, 180)
                    tube.Target, tube.AttachmentSupport = (other, ["Edge1"]), [(other, "Edge1")]
                    self.doc.recompute()
                    self.held(trim, *left)

    def test_a_wire_drawn_again_from_its_other_end(self):  # B2 c
        """As the Draft command makes it: its placement is at its first point."""
        import Draft

        points = [App.Vector(*point) for point in ((0, 0, 0), (400, 0, 0), (400, 300, 0), (0, 300, 0))]
        for keep in ("Start", "End"):
            with self.subTest(keep=keep):
                wires = []
                for places in (points, points[::-1]):
                    wire = Draft.make_wire(places, placement=App.Placement(places[0], App.Rotation()), face=False)
                    wire.FilletRadius = 60
                    wires.append(wire)
                self.doc.recompute()
                u = self.make(wires[0], SHARP)
                trim = self.trim(u, self.wall_x(30), keep=keep)
                ends, names = self.leg_ends(trim), u.Target[1]
                u.Target, u.AttachmentSupport = (wires[1], names), [(wires[1], names[0])]
                self.doc.recompute()
                self.assertEqual(u.getStatusString(), "Valid")
                if trim.isValid():
                    self.assertEqual(self.leg_ends(trim), ends)

    def test_a_link_to_another_sketch(self):  # B2 d
        """Its line has the same name, g1, and is another one."""
        for keep, left in (("End", (100, 230)), ("Start", (-230, 100))):
            with self.subTest(keep=keep):
                first, second = self.sketch([line(-200, 0, 200, 0)]), self.sketch([line(230, 0, -230, 0)])
                link = self.doc.addObject("App::Link", "Path")
                link.LinkedObject = first
                self.doc.recompute()
                trim = self.trim(self.tube_on(link), self.wall_x(100), keep=keep)
                link.LinkedObject = second
                self.doc.recompute()
                self.held(trim, *left)

    def test_the_gap_edited_before_the_path_is_recomputed(self):  # B3
        """Turned, or turned and undone, with the recompute still to come: the panel changes the gap, not the tip."""
        for joint, panel_class, target, low in (
            (make_extend_cut_profile, ExtendCutTaskPanel, "wall_x", 305),
            (make_notch_profile, NotchTaskPanel, "post_x", 325),
        ):
            for undone in (False, True):
                with self.subTest(joint=joint.__name__, undone=undone):
                    self.doc.UndoMode = 1
                    sketch, tube = self.drawn(0, 400)
                    trim = self.trim(tube, getattr(self, target)(300), keep="End", joint=joint)
                    self.doc.openTransaction("draw")
                    sketch.delGeometry(0)
                    sketch.addGeometry(line(400, 0, 0, 0))
                    self.doc.commitTransaction()
                    if undone:
                        self.doc.recompute()
                        self.doc.undo()
                    panel = panel_class(edited=trim)
                    self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
                    panel.form.sb_gap.setValue(5)
                    panel._update_preview(force=True)
                    self.assertTrue(panel.accept(), panel._error)
                    self.doc.recompute()
                    self.runs(trim, low, 400)

    def made_from(self, sketch, kind):
        """A path along the line of ``sketch``, made from it."""
        if kind == "line":
            return make_line_between_vertices((sketch, "Vertex1"), (sketch, "Vertex2"), doc=self.doc)
        if kind == "binder":
            path = self.doc.addObject("PartDesign::SubShapeBinder", "Binder")
            path.Support = [(sketch, "Edge1")]
        else:
            path = self.doc.addObject("Part::Extrusion", "Extrusion")
            path.Base, path.DirMode, path.Dir, path.LengthFwd = sketch, "Custom", Z, 10
        self.doc.recompute()
        return path

    def test_a_path_made_from_a_sketch(self):
        """Its frame turned round changes nothing; drawn between its points the other way, it is the path the other way."""
        for kind in ("line", "binder", "extrusion"):
            with self.subTest(kind):
                sketch = self.sketch([line(-200, 0, 150, 0)])
                path = self.made_from(sketch, kind)
                names = [f"Edge{i}" for i, edge in enumerate(path.Shape.Edges, 1) if abs(edge.Length - 350) < 1e-6]
                (tube,) = make_profile([(path, names[:1])], **SHARP)
                wall, faces = self.wall_x(100)
                trim = self.trim(tube, (wall, faces), keep="End")
                self.runs(trim, 100, 150)
                turned = App.Placement(X * 30, App.Rotation(Z, 180))
                sketch.Placement, wall.Placement = turned, turned.multiply(wall.Placement)
                self.doc.recompute()
                self.runs(trim, -120, -70, "End")
                if kind == "line":
                    path.Vertex1, path.Vertex2 = path.Vertex2, path.Vertex1
                    self.doc.recompute()
                    self.runs(trim, -120, -70, "Start")

    def test_a_path_placed_apart_from_its_sketch(self):
        """What is made turned on its own, or only the Part of its sketch, the line outside it not told of it yet."""
        sketch = self.sketch([line(-200, 0, 150, 0)])
        path = self.made_from(sketch, "extrusion")
        names = [f"Edge{i}" for i, edge in enumerate(path.Shape.Edges, 1) if abs(edge.Length - 350) < 1e-6]
        (tube,) = make_profile([(path, names[:1])], **SHARP)
        wall, faces = self.wall_x(100)
        trim = self.trim(tube, (wall, faces), keep="End")
        turned = App.Placement(X * -50, App.Rotation(Z, 180))
        path.Placement, wall.Placement = turned, turned.multiply(wall.Placement)
        self.doc.recompute()
        self.runs(trim, -200, -150, "End")
        part = self.doc.addObject("App::Part", "Part")
        sketch = self.sketch([line(-200, 0, 200, 0)])
        part.addObject(sketch)
        trim = self.trim(self.tube_on(self.made_from(sketch, "line")), self.wall_x(100), keep="End")
        part.Placement = App.Placement(App.Vector(), App.Rotation(Z, 180))
        trim.touch()
        self.doc.recompute()
        self.held(trim, 100, 200)

    def test_another_path_told_by_its_points(self):
        """The same one moved or turned at once, by those of its own; one drawn again in place, by those in the document."""
        cases = {
            "moved": ((0, 0, 400, 0), App.Placement(X * 400, App.Rotation()), (700, 800), "End"),
            "turned": ((0, 0, 400, 0), App.Placement(Y * 90, App.Rotation(Z, 180)), (-400, -300), "End"),
            "in place": ((-50, 0, -450, 0), App.Placement(X * 450, App.Rotation()), (300, 400), "Start"),
        }
        for name, (ends, place, left, keep) in cases.items():
            with self.subTest(name):
                _, tube = self.drawn(0, 400)
                wall, faces = self.wall_x(300)
                trim = self.trim(tube, (wall, faces), keep="End")
                other = self.sketch([line(*ends)])
                other.Placement = place
                tube.Target, tube.AttachmentSupport = (other, ["Edge1"]), [(other, "Edge1")]
                if name != "in place":
                    wall.Placement = place.multiply(wall.Placement)
                self.doc.recompute()
                self.runs(trim, *left, keep)

    def test_the_panel_recomputes_only_what_is_pending(self):
        """Before its transaction; Flip side then takes the other side of the piece as it is."""
        self.doc.UndoMode = 1
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        with mock.patch.object(TrimmedProfile, "_cut", autospec=True, side_effect=TrimmedProfile._cut) as run:
            ExtendCutTaskPanel(edited=trim).reject()
            run.assert_not_called()
            sketch.delGeometry(0)
            sketch.addGeometry(line(400, 0, 0, 0))
            steps = self.doc.UndoCount
            panel = ExtendCutTaskPanel(edited=trim)
            self.addCleanup(lambda: panel._closed or panel.reject())
            run.assert_called_once()
        self.runs(trim, 300, 400, "Start")
        panel._flip(panel.profiles)
        self.assertTrue(panel.accept(), panel._error)
        self.runs(trim, 0, 300)
        self.assertEqual(self.doc.UndoCount, steps + 1)
        self.doc.undo()
        self.doc.recompute()
        self.runs(trim, 300, 400, "Start")


class TestStillFollowed(TipCase):
    """Rules 2 to 4: an edited path keeps the tip, by its edge or by the one that did not move."""

    def test_a_line_of_a_sketch_edited(self):
        cases = {
            "the cut tip": ({"last": (500, 0)}, (0, 300)),
            "the other tip": ({"first": (-80, 0)}, (-80, 300)),
            "both": ({"first": (-80, 0), "last": (500, 0)}, (-80, 300)),
            "moved": ({"first": (50, 0), "last": (450, 0)}, (50, 300)),
            "moved by its own length": ({"first": (-400, 0), "last": (0, 0)}, (-400, 300)),
        }
        for name, (ends, left) in cases.items():
            with self.subTest(name):
                sketch, tube = self.drawn(0, 400)
                trim = self.trim(tube, self.wall_x(300), keep="Start")
                self.drag(sketch, **ends)
                self.runs(trim, *left, "Start")

    def test_a_line_turned_round_by_dragging_its_ends(self):
        """Rule 2: past each other, each end of the line is still the one it was."""
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="Start")
        self.drag(sketch, first=(420, 0), last=(100, 0))
        self.runs(trim, 300, 420, "Start")

    def test_a_line_replaced_from_the_same_point(self):
        """Rule 3: longer, drawn either way, from the tip that stays or from the one that is cut."""
        for ends, left, keep in (
            ((0, 0, 600, 0), (0, 300), "Start"),
            ((600, 0, 0, 0), (0, 300), "End"),
            ((-90, 0, 400, 0), (-90, 300), "Start"),
            ((400, 0, -90, 0), (-90, 300), "End"),
        ):
            with self.subTest(ends=ends):
                sketch, tube = self.drawn(0, 400)
                trim = self.trim(tube, self.wall_x(300), keep="Start")
                self.draw(sketch, *ends)
                self.runs(trim, *left, keep)

    def test_a_draft_line_edited(self):
        """Rule 4: it has no identities; both points changed, it is the same while it runs about the same way."""
        for points, left in (
            (((0, 0, 0), (600, 0, 0)), (0, 300)),
            (((-90, 0, 0), (400, 0, 0)), (-90, 300)),
            (((-90, 0, 0), (500, 0, 0)), (-90, 300)),
            (((700, 0, 0), (400, 0, 0)), (300, 700)),  # Its first point past the other one.
        ):
            with self.subTest(points=points):
                wire = self.draft((0, 0, 0), (400, 0, 0))
                (tube,) = make_profile([(wire, ["Edge1"])], **SHARP)
                self.doc.recompute()
                trim = self.trim(tube, self.wall_x(300), keep="Start")
                wire.Points = [App.Vector(*point) for point in points]
                self.doc.recompute()
                self.runs(trim, *left, "Start")

    def test_a_bent_wire_edited(self):
        wire, u = self.draft_u()
        trim = self.trim(u, self.wall_x(30), keep="End")
        ends = self.leg_ends(trim)
        self.assertEqual(sorted(ends), [0, 30])
        points = wire.Points
        for leg, index in enumerate((0, 3)):
            points[index] = points[index] - X * 25
            wire.Points = points
            self.doc.recompute()
            now = [30 if end == 30 else -25 if at <= leg else 0 for at, end in enumerate(ends)]
            self.assertEqual((trim.KeepEnd, self.leg_ends(trim)), ("End", now))


class TestGone(TipCase):
    """Rule 5: never the other tip."""

    def test_a_line_drawn_again_elsewhere(self):
        for ends in ((50, 0, 450, 0), (450, 0, 50, 0), (400, 0, 800, 0)):
            for keep, left in (("Start", (0, 300)), ("End", (300, 400))):
                with self.subTest(ends=ends, keep=keep):
                    sketch, tube = self.drawn(0, 400)
                    trim = self.trim(tube, self.wall_x(300), keep=keep)
                    before = self.state(trim)
                    self.draw(sketch, *ends)
                    self.assert_gone(trim, before)
                    self.draw(sketch, 400, 0, 0, 0)
                    self.runs(trim, *left, OTHER[keep])

    def test_a_tube_put_on_the_next_line(self):
        """It has a tip where the cut one was: that of another bar."""
        for ends in ((400, 0, 400, 300), (400, 300, 400, 0), (400, 0, 800, 0)):
            with self.subTest(ends=ends):
                sketch, tube = self.drawn(0, 400)
                sketch.addGeometry(line(*ends))
                self.doc.recompute()
                trim = self.trim(tube, self.wall_x(300), keep="Start")
                before = self.state(trim)
                self.follow(tube, ["Edge2"])
                self.assertEqual(tube.getStatusString(), "Valid")
                self.assert_gone(trim, before)
                self.follow(tube, ["Edge1"])
                self.runs(trim, 0, 300, "Start")

    def test_a_draft_line_moved_and_turned_round(self):
        for points in (
            ((420, 0, 0), (-90, 0, 0)),
            ((400, 0, 0), (800, 0, 0)),
        ):  # The cut tip in the place of the other.
            with self.subTest(points=points):
                wire = self.draft((0, 0, 0), (400, 0, 0))
                (tube,) = make_profile([(wire, ["Edge1"])], **SHARP)
                self.doc.recompute()
                trim = self.trim(tube, self.wall_x(300), keep="Start")
                before = self.state(trim)
                wire.Points = [App.Vector(*point) for point in points]
                self.doc.recompute()
                self.assert_gone(trim, before)

    def test_a_tip_on_the_place_of_the_other_one(self):
        """The edge says one tip and the place the other one, as when a new line takes the name of a deleted one."""
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="Start")
        before = self.state(trim)
        self.drag(sketch, first=(400, 0), last=(150, 0))
        self.assert_gone(trim, before)
        self.drag(sketch, first=(0, 0), last=(400, 0))
        self.runs(trim, 0, 300, "Start")

    def test_a_deleted_line_whose_name_a_new_one_takes_once_opened(self):
        """FreeCAD numbers the lines of an opened sketch from those it has left."""
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="Start")
        sketch.delGeometry(0)
        self.doc.recompute()
        sketch, trim = self.reopen(sketch, trim)
        sketch.addGeometry(line(400, 0, -90, 0))
        self.doc.recompute()
        self.assertEqual(sketch.Shape.getElementMappedName("Edge1").split(";")[0], "g1")
        self.assertFalse(trim.isValid())
        self.assertAlmostEqual(trim.Length.Value, 300, places=4)

    def test_a_bent_piece_left_with_one_edge(self):
        self.assert_one_edge(((0, -30), (0, 40)))

    def test_a_bent_piece_left_with_one_edge_at_its_other_end(self):
        self.assert_one_edge(((1, -30), (1, 40)))

    def assert_one_edge(self, cases):
        """The leg of the tip keeps its cut, whatever way its edge runs; with another edge it is an error until back."""
        for at, out in cases:
            with self.subTest(at=at, out=out):
                bent = self.bent(FLAT, SHARP)
                names = bent.Target[1]
                trim = self.trim(bent, self.wall_at(bent, at, out), keep="Start" if at else "End")
                whole, before = trim.Shape.copy(), self.state(trim)
                for edges in (names[at * 2 :][:1], names, names[(1 - at) * 2 :][:1], names):
                    self.follow(bent, edges)
                    if edges == names:
                        self.assertEqual(trim.getStatusString(), "Valid")
                        self.same(trim.Shape, whole)
                        before = self.state(trim)
                    elif edges[0] == names[at * 2]:
                        self.assertEqual(trim.getStatusString(), "Valid")
                        self.assertAlmostEqual(trim.Length.Value, bent.ProfileLength + out, places=4)
                        self.assertAlmostEqual(trim.Shape.cut(whole).Volume, 0, delta=1)
                        before = self.state(trim)
                    else:
                        self.assertFalse(trim.isValid())
                        self.assertEqual(self.state(trim), before)

    def test_the_side_chosen_is_kept_once_bent_again(self):
        """Flip side is the choice of the user: one edge for a while, also one the target runs along, never undoes it."""
        for edge, out in ((0, -40), (2, 40)):
            with self.subTest(edge=edge, out=out):
                u = self.bent(U, SHARP)
                names = u.Target[1]
                trim = self.trim(u, self.wall_at(u, 0, out), keep="Start")
                before = trim.Shape.copy()
                for edges in ([names[edge]], names):
                    self.follow(u, edges)
                self.assertEqual(trim.getStatusString(), "Valid")
                self.same(trim.Shape, before)

    def test_both_legs_keep_their_trims_once_bent_again(self):
        u = self.bent(U, SHARP)
        (a, ahead), (b, _) = self.tips(u)
        side = (b - a).normalize()
        beam = self.bar(a + ahead * 60 - side * 100, b + ahead * 60 + side * 100)
        both = self.trim(self.trim(u, (beam, ()), keep="End"), (beam, ()), keep="Start")
        before, names = both.Shape.copy(), u.Target[1]
        for edges in (names[:1], names):
            self.follow(u, edges)
        self.assertEqual(both.getStatusString(), "Valid")
        self.same(both.Shape, before)

    def test_a_longer_chain_is_not_the_same_end(self):
        """The path goes on past the cut tip, which is now a joint."""
        wire, u = self.draft_u()
        points, wall = wire.Points, self.wall_x(30)
        for keep in ("Start", "End"):
            trim = self.trim(u, wall, keep=keep)
            cut = self.leg_ends(trim).index(30)
            before = self.state(trim)
            wire.Points = points + [App.Vector(0, 600, 0)] if cut else [App.Vector(0, -300, 0)] + points
            wire.recompute()
            self.follow(u, [f"Edge{i}" for i in range(7, 0, -1)])
            self.assertEqual((u.getStatusString(), trim.isValid()), ("Valid", False))
            self.assertEqual(self.state(trim), before)
            wire.Points = points
            wire.recompute()
            self.follow(u, [f"Edge{i}" for i in range(5, 0, -1)])
            self.assertEqual(trim.getStatusString(), "Valid")
            self.assertEqual(self.leg_ends(trim).index(30), cut)

    def gone(self):
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        self.draw(sketch, 450, 0, 50, 0)
        self.assertFalse(trim.isValid())
        return sketch, trim

    def test_another_error_leaves_what_was_kept_too(self):
        wire = self.draft((0, 0, 0), (400, 0, 0))
        (tube,) = make_profile([(wire, ["Edge1"])], **SHARP)
        self.doc.recompute()
        wall, faces = self.wall_x(300)
        trim = self.trim(tube, (wall, faces), keep="End")
        before = self.state(trim)
        wall.Placement.Rotation = App.Rotation(Z, 90)
        self.reverse(wire)
        self.assertFalse(trim.isValid())
        self.assertEqual(self.state(trim), before)
        wall.Placement.Rotation = App.Rotation()
        self.doc.recompute()
        self.runs(trim, 300, 400, "Start")

    def test_saved_in_error_and_opened(self):
        sketch, trim = self.gone()
        sketch, trim = self.reopen(sketch, trim)
        trim.touch()
        self.doc.recompute()
        self.assertFalse(trim.isValid())
        self.draw(sketch, 400, 0, 0, 0)
        self.runs(trim, 300, 400, "Start")

    def test_the_way_out_by_keep_end(self):
        for chosen, left in (("Start", (300, 450)), ("Auto", (50, 300))):
            with self.subTest(chosen=chosen):
                _, trim = self.gone()
                trim.KeepEnd = chosen
                self.doc.recompute()
                self.runs(trim, *left, chosen)

    def test_the_way_out_by_the_panel(self):
        for undo in (1, 0):
            self.doc.UndoMode = undo
            _, trim = self.gone()
            before = self.state(trim)
            panel = ExtendCutTaskPanel(edited=trim)
            self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
            self.assertEqual(panel.form.message_label.text(), f"{trim.Label}: {trim.getStatusString()}")
            panel._update_preview(force=True)
            panel._preview_edit()
            self.runs(trim, 50, 300, "Auto")
            self.assertTrue(panel.reject())
            # Without Undo no Cancel brings back the shape of a trim in error.
            now = self.state(trim)
            self.assertEqual((trim.isValid(), now if undo else now[:2]), (False, before if undo else before[:2]))
            panel = ExtendCutTaskPanel(edited=trim)
            self.assertTrue(panel.accept(), panel._error)
            self.runs(trim, 50, 300, "Auto")

    def test_the_way_out_of_a_bent_piece_by_the_panel(self):
        """The end it takes now is held from then on."""
        for undo in (1, 0):
            self.doc.UndoMode = undo
            hook = self.bent(U, SHARP)
            path, names = hook.Target
            trim = self.trim(hook, self.wall_at(hook, 0, 40), keep="End")
            # The points of the path turned round and moved, not its placement.
            turned = App.Placement(App.Vector(900, 0, 0), App.Rotation(Z, 180)).toMatrix()
            edges = [edge.copy() for edge in path.Shape.Edges]
            for edge in edges:
                edge.transformShape(turned, True)
            path.Shape = Part.Wire(edges)
            self.doc.recompute()
            self.assertEqual((hook.getStatusString(), trim.isValid()), ("Valid", False))
            before = self.state(trim)
            panel = ExtendCutTaskPanel(edited=trim)
            self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
            panel.set_target(self.wall_at(hook, 1, -30), ("Face1",))
            self.assertTrue(panel.accept(), panel._error)
            self.assertEqual(trim.getStatusString(), "Valid")
            self.assertNotEqual((self.state(trim), trim.KeepEnd), (before, "Auto"))
            self.assertAlmostEqual(trim.Length.Value, hook.Length.Value - 30, places=4)


class TestChosen(TipCase):
    """KeepEnd changed by the user names an end of the path as it runs then."""

    def test_by_hand_with_the_path_turned_in_the_same_change(self):
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        trim.KeepEnd = "Start"
        self.draw(sketch, 400, 0, 0, 0)
        self.runs(trim, 300, 400, "Start")
        trim.KeepEnd = "End"
        self.doc.recompute()
        self.runs(trim, 0, 300, "End")

    def test_auto_forgets(self):
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        trim.KeepEnd = "Auto"
        self.doc.recompute()
        self.assertFalse(trim.KeptTips)
        self.draw(sketch, 450, 0, 50, 0)
        trim.KeepEnd = "End"
        self.doc.recompute()
        self.runs(trim, 50, 300, "End")

    def test_an_expression_names_an_end_of_the_path(self):
        """It cannot be renamed: it keeps that end whatever way the path runs, as before, without an error."""
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        trim.setExpression("KeepEnd", "1")
        self.doc.recompute()
        self.runs(trim, 0, 300, "Start")
        self.assertFalse(trim.KeptTips)
        for ends, left in (((400, 0, 0, 0), (300, 400)), ((50, 0, 450, 0), (50, 300))):
            self.draw(sketch, *ends)
            for _ in range(2):
                self.runs(trim, *left, "Start")
                trim.touch()
                self.doc.recompute()
        trim.setExpression("KeepEnd", None)
        self.doc.recompute()
        self.draw(sketch, 450, 0, 50, 0)
        self.runs(trim, 50, 300, "End")

    def test_flip_side_once_the_path_was_turned(self):
        for joint, panel_class in ((make_extend_cut_profile, ExtendCutTaskPanel), (make_notch_profile, NotchTaskPanel)):
            with self.subTest(joint=joint.__name__):
                sketch, tube = self.drawn(0, 400)
                target = self.post_x(300) if joint is make_notch_profile else self.wall_x(300)
                start, end = (
                    self.state(self.trim(tube, target, keep=keep, joint=joint))[-2:] for keep in ("Start", "End")
                )
                trim = self.trim(tube, target, keep="End", joint=joint)
                self.assertLessEqual(start[1], end[0])
                self.draw(sketch, 400, 0, 0, 0)
                self.runs(trim, *end, "Start")
                panel = panel_class(edited=trim)
                self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
                panel._flip(panel.profiles)
                self.assertTrue(panel.accept(), panel._error)
                self.runs(trim, *start)


class TestKept(TipCase):
    def test_nothing_on_a_straight_trim_on_auto(self):
        sketch, tube = self.drawn(0, 400)
        trims = [self.trim(tube, self.wall_x(300)), self.trim(tube, self.post_x(300), joint=make_notch_profile)]
        self.draw(sketch, 450, 0, -50, 0)
        for trim in trims:
            self.assertEqual((trim.KeepEnd, hasattr(trim, "KeptTips")), ("Auto", False))

    def test_a_target_that_does_not_cross_the_profile(self):
        """There is one piece to keep, as before."""
        sketch, tube = self.drawn(0, 400)
        for keep in ("Start", "End"):
            trim = self.trim(tube, self.wall_x(450), keep=keep)
            for ends in ((400, 0, 0, 0), (0, 0, 400, 0)):
                self.draw(sketch, *ends)
                self.runs(trim, 0, 450)

    def test_undo_and_redo(self):
        self.doc.UndoMode = 1
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        steps = self.doc.UndoCount
        self.doc.recompute()
        self.assertEqual(self.doc.UndoCount, steps)
        for ends in ((400, 0, 0, 0), (0, 0, 600, 0)):
            self.doc.openTransaction("draw")
            self.draw(sketch, *ends)
            self.doc.commitTransaction()
        self.assertEqual(self.doc.UndoCount, steps + 2)
        self.runs(trim, 300, 600, "End")
        for step, left, keep in (
            ("undo", (300, 400), "Start"), ("undo", (300, 400), "End"),
            ("redo", (300, 400), "Start"), ("redo", (300, 600), "End"),
        ):  # fmt: skip
            getattr(self.doc, step)()
            self.doc.recompute()
            self.runs(trim, *left, keep)

    def test_undo_of_a_path_changed_outside_the_recompute(self):
        self.doc.UndoMode = 1
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        self.doc.openTransaction("draw")
        sketch.delGeometry(0)
        sketch.addGeometry(line(400, 0, 0, 0))
        self.doc.commitTransaction()
        self.doc.recompute()
        self.runs(trim, 300, 400, "Start")
        self.doc.undo()
        self.doc.recompute()
        self.runs(trim, 300, 400, "End")

    def test_a_copy(self):
        """Its path is another object, with the same points."""
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        copied = self.doc.copyObject([sketch, tube, trim], False)
        again, other = copied[0], copied[-1]
        self.draw(again, 400, 0, 0, 0)
        self.runs(other, 300, 400, "Start")
        self.runs(trim, 300, 400, "End")
        self.draw(again, 0, 0, 600, 0)
        self.runs(other, 300, 600, "End")

    def test_links_to_the_trim_and_to_its_body(self):
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="End")
        links = [self.doc.addObject("App::Link", name) for name in ("Shown", "Body")]
        for link, piece in zip(links, (trim, tube)):
            link.LinkedObject = piece
            link.Placement = App.Placement(Y * 500, App.Rotation(Z, 180))
        self.doc.recompute()
        self.draw(sketch, 400, 0, 0, 0)
        self.runs(trim, 300, 400, "Start")
        for link, piece in zip(links, (trim, tube)):
            self.assertAlmostEqual(Part.getShape(link).Volume, piece.Shape.Volume, places=3)
        self.assertAlmostEqual(Part.getShape(links[0]).BoundBox.XMax, -300, places=4)

    def test_opening_changes_nothing(self):
        """Also a trim saved before its tips were kept: they are those of the path saved."""
        sketch, tube = self.drawn(0, 400)
        wire, u = self.draft_u()
        old = self.trim(tube, self.wall_x(300), keep="End")
        old.removeProperty("KeptTips")
        auto = self.trim(u, self.wall_x(-50))
        self.assertEqual((auto.KeepEnd, hasattr(auto, "KeptTips")), ("Auto", False))
        ends, told = self.leg_ends(auto), describe(auto)["ends"]
        shown = self.state(old), auto.Length.Value
        sketch, wire, old, auto = self.reopen(sketch, wire, old, auto)
        settle_tree()
        self.assertFalse(Gui.getDocument(self.doc.Name).Modified)
        self.assertEqual([obj.Name for obj in self.doc.Objects if "Touched" in obj.State], [])
        self.assertEqual([hasattr(trim, "KeptTips") for trim in (old, auto)], [False, False])
        self.assertEqual(describe(auto)["ends"], told)
        self.assertEqual((self.state(old), auto.Length.Value), shown)
        for obj in self.doc.Objects:
            obj.touch()
        self.doc.recompute()
        self.assertEqual((old.KeepEnd, self.state(old)[2:]), ("End", shown[0][2:]))
        self.assertAlmostEqual(auto.Length.Value, shown[1], places=6)
        self.assertEqual(self.leg_ends(auto), ends)

    def test_a_path_turned_first_thing_after_opening(self):
        sketch, tube = self.drawn(0, 400)
        wire, u = self.draft_u()
        old = self.trim(tube, self.wall_x(300), keep="End")
        old.removeProperty("KeptTips")
        auto = self.trim(u, self.wall_x(-50))
        ends = self.leg_ends(auto)
        sketch, wire, old, auto = self.reopen(sketch, wire, old, auto)
        self.draw(sketch, 400, 0, 0, 0)
        self.runs(old, 300, 400, "Start")
        self.reverse(wire)
        self.assertEqual(self.leg_ends(auto), ends)

    def test_the_way_out_of_a_trim_opened(self):
        """Cancel leaves it in error, with undo or without it."""
        for undo in (1, 0):
            sketch, tube = self.drawn(0, 400)
            old = self.trim(tube, self.wall_x(300), keep="End")
            old.removeProperty("KeptTips")
            sketch, old = self.reopen(sketch, old)
            self.doc.UndoMode = undo
            self.draw(sketch, 450, 0, 50, 0)
            self.assertFalse(old.isValid())
            panel = ExtendCutTaskPanel(edited=old)
            self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
            panel._preview_edit()
            self.runs(old, 50, 300, "Auto")
            panel.reject()
            old.touch()
            self.doc.recompute()
            self.assertEqual((old.isValid(), old.KeepEnd), (False, "End"))
            if undo:
                self.assertAlmostEqual(old.Length.Value, 100, places=4)


if __name__ == "__main__":
    unittest.main()
