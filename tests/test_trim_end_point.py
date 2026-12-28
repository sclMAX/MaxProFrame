"""KeepEnd names an end of the path; a trim cuts the same tip whatever way its path runs (curved profiles T6a, S8, L71)."""

import itertools
import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from miter_helpers import keep_auto_preview
from test_bent_bevels import FLAT, SHARP
from test_bent_trims import TrimCase, U, X, Y, Z
from test_headless_gui_restore import settle_tree
from test_profile_chain import arc, line

from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import NotchTaskPanel, make_notch_profile
from freecad.maxproframe.describe import describe
from freecad.maxproframe.parametric_line import make_line_between_vertices
from freecad.maxproframe.profile_factory import make_profile
from freecad.maxproframe.trimmed_profile import TrimmedProfile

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


class TestSketchEdges(TipCase):
    """The edges of a sketch have a name of their own: they tell the tip that is cut, whatever way the path runs (#276)."""

    def bent_on_sketch(self, *ways):
        """An L: a leg of 200 along X to its tip at 0, and one of 300 along Y; each line drawn from its tip or to it."""
        curves = [line(0, 0, 200, 0), arc(200, 100, 100, 270, 360), line(300, 100, 300, 400)]
        curves[0] = curves[0] if ways[0] else line(200, 0, 0, 0)
        curves[2] = curves[2] if ways[1] else line(300, 400, 300, 100)
        return self.make(self.sketch(curves), SHARP)

    def leg(self, piece, tip):
        """The name of the edge of the path of ``piece`` that ends at ``tip``: FreeCAD numbers them along the path."""
        path = piece.Target[0]
        ends = {f"Edge{i}": edge.Vertexes for i, edge in enumerate(path.Shape.Edges, 1)}
        return next(name for name, points in ends.items() if min((at.Point - tip).Length for at in points) < 1e-6)

    def tip_at(self, piece, point):
        """Which end of ``piece`` is at ``point``: 0, A, or 1, B."""
        return next(at for at, (tip, _) in enumerate(self.tips(piece)) if (tip - point).Length < 1e-6)

    def test_a_bent_piece_left_with_the_leg_of_the_cut(self):
        for ways, out in itertools.product(itertools.product((0, 1), repeat=2), (-30, 40)):
            for tip, length in ((App.Vector(), 200), (App.Vector(300, 400, 0), 300)):
                with self.subTest(ways=ways, out=out, length=length):
                    bent = self.bent_on_sketch(*ways)
                    names, at = bent.Target[1], self.tip_at(bent, tip)
                    trim = self.trim(bent, self.wall_at(bent, at, out), keep="Start" if at else "End")
                    whole = trim.Shape.copy()
                    self.follow(bent, [self.leg(bent, tip)])
                    self.assertEqual(trim.getStatusString(), "Valid")
                    self.assertAlmostEqual(trim.Length.Value, length + out, places=4)
                    self.assertAlmostEqual(trim.Shape.cut(whole).Volume, 0, delta=1)
                    self.follow(bent, names)
                    self.assertEqual(trim.getStatusString(), "Valid")
                    self.same(trim.Shape, whole)

    def test_a_bent_piece_left_with_the_other_leg_for_a_while(self):
        for ways in itertools.product((0, 1), repeat=2):
            tips = App.Vector(), App.Vector(300, 400, 0)
            for tip, other in (tips, tips[::-1]):
                with self.subTest(ways=ways, tip=tuple(tip)):
                    bent = self.bent_on_sketch(*ways)
                    names, at = bent.Target[1], self.tip_at(bent, tip)
                    trim = self.trim(bent, self.wall_at(bent, at, 40), keep="Start" if at else "End")
                    whole, keep = trim.Shape.copy(), trim.KeepEnd
                    for edges in ([self.leg(bent, other)], names):
                        self.follow(bent, edges)
                    self.assertEqual((trim.getStatusString(), trim.KeepEnd), ("Valid", keep))
                    self.same(trim.Shape, whole)

    def test_a_line_edited(self):
        cases = (
            ({"last": (500, 0)}, (0, 300)), ({"first": (-80, 0)}, (-80, 300)),
            ({"first": (50, 0), "last": (450, 0)}, (50, 300)), ({"first": (-400, 0), "last": (0, 0)}, (-400, 300)),
        )  # fmt: skip
        for ends, left in cases:
            with self.subTest(ends=ends):
                sketch, tube = self.drawn(0, 400)
                trim = self.trim(tube, self.wall_x(300), keep="Start")
                self.drag(sketch, **ends)
                self.runs(trim, *left, "Start")


class TestAsBefore(TipCase):
    """Where which tip it is cannot be known, KeepEnd names an end of the path as it runs, without an error."""

    TURN = App.Placement(App.Vector(), App.Rotation(Z, 180))

    def link(self, obj):
        made = self.doc.addObject("App::Link", "Link")
        made.LinkedObject = obj
        self.doc.recompute()
        return made

    def binder(self, *support):
        made = self.doc.addObject("PartDesign::SubShapeBinder", "Binder")
        made.Support = list(support)
        self.doc.recompute()
        return made

    def compound(self, *objects):
        made = self.doc.addObject("Part::Compound", "Compound")
        made.Links = list(objects)
        self.doc.recompute()
        return made

    def joining(self, obj):
        return make_line_between_vertices((obj, "Vertex1"), (obj, "Vertex2"), doc=self.doc)

    def extrusion(self, base):
        made = self.doc.addObject("Part::Extrusion", "Extrusion")
        made.Base, made.DirMode, made.Dir, made.LengthFwd = base, "Custom", Z, 10
        self.doc.recompute()
        return made

    def in_part(self):
        part, sketch = self.doc.addObject("App::Part", "Part"), self.sketch([line(-200, 0, 200, 0)])
        part.addObject(sketch)
        self.doc.recompute()
        return part, sketch

    def two(self):
        return self.sketch([line(-200, 300, 200, 300)]), self.sketch([line(-200, 0, 200, 0)])

    def assert_held(self, build):
        """``build`` gives (the path, what is turned)."""
        for keep, low, high in (("End", -200, -100), ("Start", -100, 200)):
            with self.subTest(keep=keep):
                path, turned = build()
                name = next(
                    f"Edge{index}"
                    for index, edge in enumerate(Part.getShape(path).Edges, 1)
                    if abs(edge.Length - 400) < 1e-6 and abs(edge.CenterOfMass.y) < 1e-6
                )
                (tube,) = make_profile([(path, [name])], **SHARP)
                self.doc.recompute()
                wall, faces = self.wall_x(100)
                trim = self.trim(tube, (wall, faces), keep=keep)
                self.runs(trim, *((100, 200) if keep == "End" else (-200, 100)))
                for obj in (turned, wall):
                    obj.Placement = self.TURN.multiply(obj.Placement)
                self.doc.recompute()
                self.assertEqual(tube.getStatusString(), "Valid")
                self.runs(trim, low, high, keep)

    def test_a_binder_of_a_sketch_picked_in_its_part(self):
        for turned in (0, 1):
            with self.subTest(turned=turned):

                def build(turned=turned):
                    held = self.in_part()
                    return self.binder((held[0], f"{held[1].Name}.Edge1")), held[turned]

                self.assert_held(build)

    def test_a_compound_of_a_part(self):
        for turned in (0, 1):
            with self.subTest(turned=turned):

                def build(turned=turned):
                    held = self.in_part()
                    return self.compound(held[0]), held[turned]

                self.assert_held(build)

    def test_one_of_two_sources_turned_alone(self):
        def compound():
            other, sketch = self.two()
            return self.compound(other, sketch), sketch

        def linked_compound():
            path, sketch = compound()
            return self.link(path), sketch

        def binder():
            other, sketch = self.two()
            return self.binder((other, "Edge1"), (sketch, "Edge1")), sketch

        for build in (compound, linked_compound, binder):
            with self.subTest(build.__name__):
                self.assert_held(build)

    def test_made_from_a_link_to_what_is_made_from_a_sketch(self):
        for made in (self.joining, self.extrusion):
            with self.subTest(made.__name__):

                def build(made=made):
                    sketch = self.sketch([line(-200, 0, 200, 0)])
                    return made(self.link(self.joining(sketch))), sketch

                self.assert_held(build)

    def test_a_line_that_follows_external_geometry(self):
        def build():
            master, sketch = self.sketch([line(-200, 0, 200, 0)]), self.doc.addObject("Sketcher::SketchObject", "Ends")
            for vertex in ("Vertex1", "Vertex2"):
                sketch.addExternal(master.Name, vertex)
            sketch.addGeometry(line(-199, 1, 199, 1), False)
            for at in (1, 2):
                sketch.addConstraint(Sketcher.Constraint("Coincident", 0, at, -2 - at, 1))
            self.doc.recompute()
            return sketch, master

        self.assert_held(build)

    def test_the_side_chosen_is_kept_once_bent_again(self):
        """Flip side is the choice of the user: one edge for a while, also one the target runs along, never undoes it."""
        for build in (self.bent, lambda _, section: self.draft_u()[1]):
            for edge, out in itertools.product((0, -1), (-40, 40)):
                with self.subTest(edge=edge, out=out):
                    u = build(U, SHARP)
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

    def test_a_line_drawn_elsewhere(self):
        for ends, left in (((50, 0, 450, 0), (50, 300)), ((450, 0, 50, 0), (300, 450))):
            with self.subTest(ends=ends):
                sketch, tube = self.drawn(0, 400)
                trim = self.trim(tube, self.wall_x(300), keep="Start")
                self.draw(sketch, *ends)
                self.runs(trim, *left, "Start")

    def test_the_line_left_behind_is_forgotten(self):
        """Once drawn elsewhere, the new line is the one compared: also dragged to where the old one was."""
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="Start")
        self.draw(sketch, 450, 0, 50, 0)
        self.runs(trim, 300, 450, "Start")
        self.drag(sketch, first=(400, 0), last=(0, 0))
        self.runs(trim, 300, 400, "Start")
        self.draw(sketch, 0, 0, 400, 0)
        self.runs(trim, 300, 400, "End")

    def test_a_new_sketch_with_the_name_of_the_deleted_one(self):
        sketch, tube = self.drawn(0, 400)
        trim = self.trim(tube, self.wall_x(300), keep="Start")
        name = sketch.Name
        self.doc.removeObject(name)
        self.doc.recompute()
        again = self.sketch([line(400, 0, 0, 0)])
        self.assertEqual(again.Name, name)
        tube.Target, tube.AttachmentSupport = (again, ["Edge1"]), [(again, "Edge1")]
        self.doc.recompute()
        self.runs(trim, 300, 400, "Start")


class TestUndoAndPanel(TipCase):
    def test_two_steps_undone_at_once(self):
        self.doc.UndoMode = 1
        for keep, low, high in (("End", 300, 400), ("Start", 0, 300)):
            with self.subTest(keep=keep):
                path = self.doc.addObject("Part::Line", "Line")
                path.X1 = path.Y1 = path.Z1 = path.Y2 = path.Z2 = 0
                path.X2 = 400
                self.doc.recompute()
                (tube,) = make_profile([(path, ["Edge1"])], **SHARP)
                self.doc.recompute()
                wall, faces = self.wall_x(300)
                trim = self.trim(tube, (wall, faces), keep=keep)
                self.doc.openTransaction("move")
                for obj in (path, wall):
                    obj.Placement.Base = obj.Placement.Base + Y * 50
                self.doc.recompute()
                self.doc.commitTransaction()
                self.doc.openTransaction("reverse")
                path.X1, path.X2 = 400, 0
                self.doc.commitTransaction()
                self.doc.recompute()
                self.assertEqual(tube.getStatusString(), "Valid")
                self.runs(trim, low, high, OTHER[keep])
                self.doc.undo()
                self.doc.undo()
                self.doc.recompute()
                self.assertEqual(tube.getStatusString(), "Valid")
                self.runs(trim, low, high, keep)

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
        self.assertEqual(trim.KeptTips, "{}")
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
        self.assertEqual(trim.KeptTips, "{}")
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
        for ends in ((400, 0, 0, 0), (0, 0, 400, 0)):
            self.doc.openTransaction("draw")
            self.draw(sketch, *ends)
            self.doc.commitTransaction()
        self.assertEqual(self.doc.UndoCount, steps + 2)
        self.runs(trim, 300, 400, "End")
        for step, left, keep in (
            ("undo", (300, 400), "Start"), ("undo", (300, 400), "End"),
            ("redo", (300, 400), "Start"), ("redo", (300, 400), "End"),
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
        self.doc.recompute()
        self.draw(again, 400, 0, 0, 0)
        self.runs(other, 300, 400, "Start")
        self.runs(trim, 300, 400, "End")
        self.draw(again, 0, 0, 400, 0)
        self.runs(other, 300, 400, "End")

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
        new = self.trim(tube, self.wall_x(300), keep="End")
        auto = self.trim(u, self.wall_x(-50))
        ends = self.leg_ends(auto)
        sketch, wire, old, new, auto = self.reopen(sketch, wire, old, new, auto)
        self.draw(sketch, 400, 0, 0, 0)
        self.runs(old, 300, 400, "Start")
        self.runs(new, 300, 400, "Start")
        self.reverse(wire)
        self.assertEqual(self.leg_ends(auto), ends)


if __name__ == "__main__":
    unittest.main()
