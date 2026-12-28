"""A drill hole keeps its place when FreeCAD gives the face it links to another name: only the user picks a new one. A hole
over a trim, a cutout or another hole, once something under it changes, on straight and bent pieces."""

import itertools
import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import Part
from test_bent_holes import STEPS, WARNING, BentHoleCase, X, Y, Z, on_bend
from test_bent_holes_panel import BentPanelCase

from freecad.maxproframe._utils import recompute_frame_objects
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout

# How far a bevel of 20 degrees takes a corner at 20 mm of the path.
SLOPE = 20 * math.tan(math.radians(20))


class PickOnce:
    """A document observer that gives ``hole`` the ``face`` once ``source`` is recomputed."""

    def __init__(self, source, hole, face):
        self.source, self.hole, self.face, self.done = source, hole, face, False

    def slotRecomputedObject(self, obj):
        if obj == self.source and not self.done:
            self.done = True
            self.hole.baseObject = self.face


class RenamedCase(BentHoleCase):
    def plug(self, hole, status="Valid"):
        self.assertEqual(hole.getStatusString(), status)
        self.assertEqual(hole.ReferenceWarning, "")
        (plug,) = hole.baseObject[0].Shape.cut(hole.Shape).Solids
        return plug.CenterOfMass

    def trimmed(self, bar, at=380):
        """``bar``, along X from the origin, cut at X = ``at``."""
        wall = self.doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makePlane(300, 300, App.Vector(0, 150, -150), X)
        wall.Placement.Base.x = at
        trim = make_extend_cut_profile(bar, (wall, "Face1"))
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")
        return trim, wall

    def body(self, kind, bar):
        """``bar``, or the "trim" or the other "hole" made on it."""
        if kind == "trim":
            return self.trimmed(bar)[0]
        return bar if kind == "bar" else self.drill(bar, (20, 0, 20), (0, -20, 20), 200, 20)

    def holes(self, base, spots):
        """{hole: (its corner, its place)} of one hole from each corner (x, y) of the top of ``base`` in ``spots``."""
        made = {}
        for on, corner in spots:
            hole = self.drill(base, on, (*corner, 20), 40, 9)
            made[hole] = corner, self.plug(hole)
        return made

    def assert_follow(self, holes, moves, status="Valid"):
        """Each hole is where it was, or goes with its corner by ``moves`` {corner: vector}."""
        for hole, (corner, was) in holes.items():
            with self.subTest(base=hole.baseObject[0].Label, corner=corner):
                self.assertLess((self.plug(hole, status) - was - moves.get(corner, App.Vector())).Length, 1e-4)

    def cutout(self, bar):
        """``bar`` with a slot through its top wall, about X = 200."""
        sketch = self.doc.addObject("Sketcher::SketchObject", "Slot")
        sketch.Placement.Base = App.Vector(200, 0, 20)
        corners = [App.Vector(x, y, 0) for x, y in ((-15, -4), (15, -4), (15, 4), (-15, 4))]
        for start, end in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(start, end), False)
        cutout = make_extruded_cutout(sketch, (bar, self.face_at(bar, (200, 0, 20))))
        self.doc.recompute()
        self.assertEqual(cutout.getStatusString(), "Valid")
        return cutout

    def reopened(self, *objects):
        """The ``objects`` as they are in the document saved and opened again, the one of the test from now on."""
        folder = tempfile.mkdtemp(prefix="renamed_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "renamed.FCStd")
        self.doc.saveCopy(path)
        self.doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, self.doc.Name)
        return [self.doc.getObject(piece.Name) for piece in objects]

    def corner(self, piece, x, y, z=20):
        """The corner of ``piece`` now on the line along X at ``y`` and ``z``, at the end next to ``x``."""
        line = [at.Point for at in piece.Shape.Vertexes if abs(at.Point.y - y) < 1e-6 and abs(at.Point.z - z) < 1e-6]
        return tuple(min(line, key=lambda point: abs(point.x - x)))

    def pick(self, hole, point, way=Z):
        """Give ``hole`` the face of its base looking along ``way`` and its corner at ``point``, as they are named now."""
        base = hole.baseObject[0]
        hole.baseObject = (base, [self.face_at(base, point, way)])
        hole.ReferenceVertex = self.vertex_at(base, point)

    def set(self, piece, **values):
        for name, value in values.items():
            setattr(piece, name, value)
        self.doc.recompute()
        self.assertEqual(piece.getStatusString(), "Valid")


class TestStraight(RenamedCase):
    CORNERS = (((20, 0, 20), (0, -20)), ((20, 0, 20), (0, 20)))

    def test_over_a_trim_and_over_another_hole(self):
        """At the far end from the bevel nothing moves; at the beveled end the corner takes its hole along."""
        for base in ("trim", "hole", "hole over a trim", "cutout"):
            bar = self.straight(400)
            body = self.trimmed(bar)[0] if "trim" in base else bar
            if "hole" in base:
                body = self.drill(body, (20, 0, 20), (0, -20, 20), 200, 20)
            elif base == "cutout":
                body = self.cutout(bar)
            holes = self.holes(body, self.CORNERS)
            for values, slides in (
                ({"BevelACutY": 20}, 0),
                ({"BevelACutY": 0}, 0),
                ({"BevelBCutY": 20}, SLOPE),
                ({"BevelBCutY": 0}, 0),
                ({"BevelACutX": 15}, 0),
                ({"BevelACutX": 0}, 0),
            ):
                with self.subTest(base=base, values=values):
                    self.set(bar, **values)
                    if base == "cutout" and not body.isValid():
                        self.assertEqual(values, {"BevelACutY": 0})
                        break  # It loses its own face with a bevel taken away: the piece keeps its last shape.
                    # One corner goes out, the other one in.
                    self.assert_follow(holes, {(0, y): App.Vector(slides * y / 20, 0, 0) for y in (-20, 20)})

    def test_another_length(self):
        """With a bevel at the end that moves: the far corners stay, and the hole with them."""
        for base in ("trim", "hole", "cutout"):
            bar = self.straight(400)
            if base == "trim":
                body = self.trimmed(bar)[0]
            elif base == "cutout":
                body = self.cutout(bar)
            else:
                body = self.drill(bar, (20, 0, 20), (0, -20, 20), 200, 20)
            holes = self.holes(body, self.CORNERS)
            for offset, bevel in ((60, 0), (60, 20), (-10, 20), (0, 0)):
                with self.subTest(base=base, offset=offset, bevel=bevel):
                    self.set(bar, OffsetA=offset, BevelACutY=bevel)
                    if base == "cutout" and not body.isValid():
                        self.assertNotEqual((offset, bevel), (60, 0))
                        break
                    self.assert_follow(holes, {})

    def test_the_pieces_recomputed_one_by_one(self):
        """As a script or a panel may, not the document."""
        for base in ("trim", "hole"):
            bar = self.straight(400)
            body = self.trimmed(bar)[0]
            if base == "hole":
                body = self.drill(body, (20, 0, 20), (0, -20, 20), 200, 20)
            holes = self.holes(body, self.CORNERS)
            for bevel in (20, 0):
                with self.subTest(base=base, bevel=bevel):
                    bar.BevelACutY = bevel
                    for piece in (bar, *([body.baseObject[0]] if base == "hole" else []), body, *holes):
                        piece.recompute()
                    self.assert_follow(holes, {}, "Touched")
                    recompute_frame_objects(doc=self.doc)
                    self.doc.recompute()
                    self.assert_follow(holes, {})

    def test_the_target_of_the_trim_moves_too(self):
        bar = self.straight(400)
        trim, wall = self.trimmed(bar)
        holes = self.holes(trim, (*self.CORNERS, ((20, 0, 20), (380, -20))))
        for x, bevel in ((395, 20), (350, 0), (380, 25), (380, 0)):
            wall.Placement.Base.x = x
            self.set(bar, BevelACutY=bevel)
            self.assert_follow(holes, {(380, -20): App.Vector(x - 380, 0, 0)})

    def test_what_the_user_picks_is_a_new_reference(self):
        """Another face, another vertex, and both, also right after FreeCAD gave the face another name; and with undo."""
        bar = self.straight(400)
        trim, _ = self.trimmed(bar)
        hole = self.drill(trim, (20, 0, 20), (0, -20, 20), 40, 9)
        self.doc.UndoMode = 1
        for bevel in (20, 0):
            self.set(bar, BevelACutY=bevel)
            hole.ReferenceVertex = self.vertex_at(trim, (380, -20, 20))
            self.doc.recompute()
            self.assert_holes(hole, [(340, -11, 18.5)])
            hole.baseObject = (trim, [self.face_at(trim, (200, -20, 0), -Y)])
            self.doc.recompute()
            self.assert_holes(hole, [(340, -18.5, 11)], Y)
            self.doc.openTransaction("Pick")
            hole.baseObject = (trim, [self.face_at(trim, (200, 0, 20))])
            hole.ReferenceVertex = self.vertex_at(trim, (0, -20, 20))
            self.doc.commitTransaction()
            self.doc.recompute()
            self.assert_holes(hole, [(40, -11, 18.5)])
            self.doc.undo()
            self.doc.recompute()
            self.assert_holes(hole, [(340, -18.5, 11)], Y)
            self.doc.redo()
            self.doc.recompute()
            self.assert_holes(hole, [(40, -11, 18.5)])

    def test_a_vertex_picked_by_an_expression(self):
        """It changes as the document recomputes, alone and with the bevel that changes the name of the face."""
        bar = self.straight(400)
        trim, _ = self.trimmed(bar)
        hole = self.drill(trim, (20, 0, 20), (0, -20, 20), 40, 9)
        near, far = hole.ReferenceVertex, self.vertex_at(trim, (380, -20, 20))
        choice = self.doc.addObject("App::FeaturePython", "Choice")
        choice.addProperty("App::PropertyString", "Vertex").Vertex = near
        hole.setExpression("ReferenceVertex", "Choice.Vertex")
        self.doc.recompute()
        self.assert_holes(hole, [(40, -11, 18.5)])
        choice.Vertex = far
        self.doc.recompute()
        self.assert_holes(hole, [(340, -11, 18.5)])
        for bevel in (20, 0):  # The names change under what the expression says: it still says it, and nothing moves.
            self.set(bar, BevelACutY=bevel)
            self.assertEqual(hole.ReferenceVertex, far)
            self.assertEqual([path.lstrip(".") for path, _ in hole.ExpressionEngine], ["ReferenceVertex"])
            self.assert_holes(hole, [(340, -11, 18.5)])
        bar.BevelACutY = 20
        bar.recompute()
        trim.recompute()
        choice.Vertex = self.vertex_at(trim, (0, -20, 20))
        self.doc.recompute()
        self.assert_holes(hole, [(40, -11, 18.5)])

    def test_a_face_picked_by_a_script_as_the_document_recomputes(self):
        bar = self.straight(400)
        trim, _ = self.trimmed(bar)
        hole = self.drill(trim, (20, 0, 20), (0, -20, 20), 40, 9)
        side = self.face_at(trim, (200, -20, 0), -Y)

        class Picker:
            def execute(self, fp):
                if fp.Face:
                    hole.baseObject = (trim, [fp.Face])

        picker = self.doc.addObject("App::FeaturePython", "Picker")
        picker.addProperty("App::PropertyString", "Face")
        picker.Proxy = Picker()
        self.doc.recompute()
        picker.Face = side
        self.doc.recompute()
        self.doc.recompute()
        self.assert_holes(hole, [(40, -18.5, 11)], Y)

    def test_a_face_picked_by_an_observer_as_the_document_recomputes(self):
        """The corner is on both faces: its name stays. Told as the bar, the trim or another object is recomputed."""
        for told in ("bar", "trim", "other"):
            bar = self.straight(400)
            trim, _ = self.trimmed(bar)
            hole = self.drill(trim, (20, 0, 20), (0, -20, 20), 40, 9)
            side = self.face_at(trim, (200, -20, 0), -Y)
            other = self.doc.addObject("App::FeaturePython", "Other")
            self.doc.recompute()
            source = {"bar": bar, "trim": trim, "other": other}[told]

            observer = PickOnce(source, hole, (trim, [side]))
            App.addDocumentObserver(observer)
            try:
                source.touch()
                self.doc.recompute()
            finally:
                App.removeDocumentObserver(observer)
            with self.subTest(told=told):
                self.assertTrue(observer.done)
                self.doc.recompute()
                self.assert_holes(hole, [(40, -18.5, 11)], Y)

    def test_every_corner_can_be_picked_after_the_names_changed(self):
        """Also the one with the number the corner of the hole had, on the bar, a trim and another hole; saved or not."""
        for base, saved in itertools.product(("bar", "trim", "hole"), (False, True)):
            bar = self.straight(400)
            end = 380 if base == "trim" else 400
            body = self.body(base, bar)
            hole = self.drill(body, (20, 0, 20), (0, 20, 20), 47, 11)
            for bevel in (20, 0, 15):
                self.set(bar, BevelACutY=bevel)
                if saved:
                    bar, body, hole = self.reopened(bar, body, hole)
                corners = ((end, 20, Z), (end, -20, Z), (0, -20, Z), (end, 20, Y), (0, 20, Y), (0, 20, Z))
                for x, y, way in corners:
                    with self.subTest(base=base, saved=saved, bevel=bevel, corner=(x, y), way=tuple(way)):
                        at = self.corner(body, x, y)
                        self.pick(hole, at, way)
                        self.doc.recompute()
                        along = at[0] + (47 if x == 0 else -47)
                        place = (along, y * 9 / 20, 18.5) if way == Z else (along, 18.5, 9)
                        self.assert_holes(hole, [place], way)

    def test_what_the_hole_links_is_where_it_is_measured_from(self):
        """Its face and its vertex have the names of now; a hole that lost its vertex keeps the ones it had."""
        for base in ("bar", "trim"):
            bar = self.straight(400)
            body = self.body(base, bar)
            hole = self.drill(body, (20, 0, 20), (0, 20, 20), 47, 11)
            body.Visibility, label = True, hole.Label
            for bevel in (20, 0, 15, 0):
                with self.subTest(base=base, bevel=bevel):
                    self.set(bar, BevelACutY=bevel)
                    self.assertEqual(hole.State, ["Up-to-date"])
                    self.assertEqual(self.doc.recompute(), 0)
                    self.assertEqual((body.Visibility, hole.Label), (False, label))
                    self.assertEqual(hole.baseObject, (body, [self.face_at(body, (200, 0, 20))]))
                    self.assertEqual(hole.ReferenceVertex, self.vertex_at(body, (0, 20, 20)))
                    self.assert_holes(hole, [(47, 9, 18.5)])
        kept = hole.baseObject, hole.ReferenceVertex
        self.set(bar, ProfileWidth=60, ProfileHeight=60)
        self.assertEqual(hole.ReferenceWarning, WARNING)
        self.assertEqual((hole.baseObject, hole.ReferenceVertex), kept)

    def test_a_hole_saved_with_the_names_of_another_time(self):
        """As those of v1.17.4: the numbers it was made with, that are of other elements now, or a face that was lost."""
        bar = self.straight(400)
        trim, _ = self.trimmed(bar)
        for lost in ("", "?"):
            hole = self.drill(trim, (20, 0, 20), (0, 20, 20), 47, 11)
            names = self.face_at(trim, (200, 0, 20)), self.vertex_at(trim, (0, 20, 20))
            self.set(bar, BevelACutY=20)
            hole.baseObject = (trim, [lost + names[0]])
            hole.ReferenceVertex, hole.ReferenceName = names[1], "/".join(names)
            now = self.face_at(trim, (200, 0, 20)), self.vertex_at(trim, (0, 20, 20))
            with self.subTest(lost=lost):
                self.assertEqual(hole.baseObject[1], [lost + names[0]])
                self.assertTrue(now[0] != names[0] and now[1] != names[1], (names, now))
                self.doc.recompute()
                self.assert_holes(hole, [(47, 9, 18.5)])
                self.assertEqual((hole.baseObject[1], hole.ReferenceVertex), ([now[0]], now[1]))
            self.set(bar, BevelACutY=0)

    def test_undo_of_what_changed_the_name(self):
        """With the recompute in the transaction, as in the property editor, and after it."""
        for inside in (True, False):
            bar = self.straight(400)
            holes = self.holes(self.trimmed(bar)[0], self.CORNERS)
            self.doc.UndoMode = 1
            self.doc.clearUndos()
            self.doc.openTransaction("Bevel")
            bar.BevelACutY = 20
            if inside:
                self.doc.recompute()
            self.doc.commitTransaction()
            self.doc.recompute()
            self.assertEqual(self.doc.UndoCount, 1)
            for step in (self.doc.undo, self.doc.redo, self.doc.undo):
                step()
                self.doc.recompute()
                with self.subTest(inside=inside):
                    self.assert_follow(holes, {})

    def test_saved_with_the_other_name(self):
        bar = self.straight(400)
        holes = self.holes(self.trimmed(bar)[0], self.CORNERS)
        self.set(bar, BevelACutY=20)
        folder = tempfile.mkdtemp(prefix="renamed_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "renamed.FCStd")
        self.doc.saveCopy(path)
        places = {hole.Name: was for hole, (_, was) in holes.items()}
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        for bevel in (20, 0, 30):
            doc.getObject(bar.Name).BevelACutY = bevel
            doc.getObject(bar.Name).touch()
            doc.recompute()
            for name, was in places.items():
                self.assertLess((self.plug(doc.getObject(name)) - was).Length, 1e-4)

    def test_saved_and_opened_between_changes(self):
        """Opening gives the face its name of then: as when FreeCAD recomputes, nobody picked it."""
        for base in ("bar", "trim", "hole"):
            bar = self.straight(400)
            body = self.body(base, bar)
            hole = self.drill(body, (20, 0, 20), (0, 20, 20), 47, 11)
            for bevel in (20, 0, 15, 0, 20):
                self.set(bar, BevelACutY=bevel)
                bar, body, hole = self.reopened(bar, body, hole)
                with self.subTest(base=base, bevel=bevel):
                    self.assert_holes(hole, [(47, 9, 18.5)])

    def test_a_pick_saved_without_a_recompute(self):
        """It is taken once the document is opened and recomputed."""
        for base in ("bar", "trim"):
            for bevel in (20, 0):
                bar = self.straight(400)
                body = self.body(base, bar)
                hole = self.drill(body, (20, 0, 20), (0, 20, 20), 47, 11)
                self.set(bar, BevelACutY=20)
                self.set(bar, BevelACutY=bevel)
                end = self.corner(body, 400, 20)
                self.pick(hole, end, Y)
                (hole,) = self.reopened(hole)
                self.doc.recompute()
                with self.subTest(base=base, bevel=bevel):
                    self.assert_holes(hole, [(end[0] - 47, 18.5, 9)], Y)


class TestPanel(BentPanelCase, RenamedCase):
    def test_the_corner_that_has_the_old_number_now(self):
        """Picked in the panel, then OK, or Cancel, with undo and without it."""
        for base in ("bar", "trim"):
            for undo_mode in (1, 0):
                bar = self.straight(400)
                body = self.body(base, bar)
                hole = self.drill(body, (20, 0, 20), (0, 20, 20), 47, 11)
                self.set(bar, BevelACutY=20)
                self.doc.UndoMode = undo_mode
                self.addCleanup(setattr, self.doc, "UndoMode", 1)
                top, below = self.corner(body, 400, 20), self.corner(body, 400, 20, -20)
                for corner, way, place in (
                    (top, Z, (top[0] - 47, 9, 18.5)),
                    (top, Y, (top[0] - 47, 18.5, 9)),
                    (below, Y, (below[0] - 47, 18.5, -9)),
                ):
                    was = self.plug(hole)
                    for button in ("reject", "accept"):
                        with self.subTest(base=base, undo=undo_mode, corner=corner, way=tuple(way), button=button):
                            panel = self.edit(hole)
                            self.click_at(body, self.face_at(body, corner, way), corner)
                            self.wait()
                            self.assert_holes(hole, [place], way)
                            getattr(panel, button)()
                            self.events()
                            self.doc.recompute()
                            if button == "accept":
                                self.assert_holes(hole, [place], way)
                            else:
                                self.assertLess((self.plug(hole) - was).Length, 1e-4)

    def test_the_names_change_while_the_panel_is_open(self):
        """A value typed then does not move the hole, nor does Cancel."""
        for undo_mode in (1, 0):
            bar = self.straight(400)
            trim, _ = self.trimmed(bar)
            hole = self.drill(trim, (20, 0, 20), (0, 20, 20), 47, 11)
            self.doc.UndoMode = undo_mode
            self.addCleanup(setattr, self.doc, "UndoMode", 1)
            for button, along in (("reject", 47), ("accept", 60)):
                with self.subTest(undo=undo_mode, button=button):
                    panel = self.edit(hole)
                    self.set(bar, BevelACutY=20 if button == "reject" else 0)
                    for value in (55, 60):
                        panel.form.spin_offset_along.setValue(value)
                        self.wait()
                        self.assert_holes(hole, [(value, 9, 18.5)])
                    getattr(panel, button)()
                    self.events()
                    self.doc.recompute()
                    self.assert_holes(hole, [(along, 9, 18.5)])


class TestBent(RenamedCase):
    def test_every_corner_can_be_picked_after_the_names_changed(self):
        """On another hole of the last straight, at the end of the bevel."""
        piece = self.bent(STEPS)
        older = self.drill(piece, (200, 200, 20), (180, 300, 20), 60, 20, CutType="Through All")
        hole = self.drill(older, (200, 200, 20), (180, 300, 20), 30, 9)
        at = App.Vector(180, 300, 20)
        for bevel in (20, 0, 15):
            self.set(piece, BevelACutX=bevel, BevelBCutY=bevel)
            face = self.face_at(older, (200, 200, 20))
            self.assertEqual(hole.baseObject[1], [face])
            corners = [vertex.Point for vertex in older.Shape.getElement(face).Vertexes]
            corners = [at for at in corners if abs(abs(at.x - 200) - 20) < 1e-6]
            at = min(corners, key=at.distanceToPoint)
            self.assertEqual(hole.ReferenceVertex, self.vertex_at(older, at))
            for at in corners:
                with self.subTest(bevel=bevel, corner=tuple(at)):
                    self.pick(hole, tuple(at))
                    self.doc.recompute()
                    away = 30 if at.y < 200 else -30
                    self.assert_holes(hole, [(at.x + (9 if at.x < 200 else -9), at.y + away, 18.5)])

    def test_over_another_hole(self):
        """From each corner of the leg to end B and of the bend, with bevels at both ends."""
        leg = [((20, 0, 20), corner) for corner in ((0, -20), (0, 20), (100, -20), (100, 20))]
        bend = [(on_bend(45, z=20), corner) for corner in ((100, -20), (100, 20), (180, 100), (220, 100))]
        for name, at in (("leg", ((50, 0, 20), (0, -20, 20), 60)), ("bend", (on_bend(45, z=20), (100, -20, 20), 30))):
            piece = self.bent(STEPS)
            on, corner, along = at
            older = self.drill(piece, on, corner, along, 20, CutType="Through All")
            holes = self.holes(older, [spot for spot in (*leg, *bend) if spot[1] != (100, -20) or name == "leg"])
            for values, slides in (
                ({"BevelACutY": 20}, 0),
                ({"BevelBCutY": 20}, SLOPE),
                ({"BevelACutY": 0, "BevelBCutY": 0}, 0),
            ):
                with self.subTest(older=name, values=values):
                    self.set(piece, **values)
                    self.assert_follow(holes, {(0, y): App.Vector(slides * y / 20, 0, 0) for y in (-20, 20)})


if __name__ == "__main__":
    unittest.main()
