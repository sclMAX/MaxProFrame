"""A bent piece as the target of Extend / Cut and Notch: as each of the pieces to weld (curved profiles T6b, S8)."""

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
from test_bent_bevels import FLAT, SHARP, TILTS
from test_bent_cut_list import PIPE, SPACE
from test_bent_trims import TrimCase
from test_profile_chain import ANGLE, BEND, arc, line

from freecad.maxproframe import profile_factory, trimmed_profile
from freecad.maxproframe.bent_axis import bent_axis
from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_notch_tool import NotchTaskPanel, make_notch_profile
from freecad.maxproframe.profile import Profile

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
U = [150, (60, 90, 0), 100, (60, 90, 0), 150]


class TargetCase(TrimCase):
    def side(self, piece, way):
        """(name, center, normal) of the largest flat face of ``piece`` that looks most along ``way``."""
        flat = [(i, f) for i, f in enumerate(piece.Shape.Faces, 1) if isinstance(f.Surface, Part.Plane)]
        index, face = max(flat, key=lambda item: (round(item[1].normalAt(0, 0).dot(way), 3), item[1].Area))
        return f"Face{index}", face.CenterOfMass, face.normalAt(0, 0)

    def like(self, piece, center, normal):
        """The name of the face of ``piece`` at ``center``."""
        (name,) = [
            f"Face{i}" for i, f in enumerate(piece.Shape.Faces, 1)
            if isinstance(f.Surface, Part.Plane) and (f.CenterOfMass - center).Length < 1e-4
            and (f.normalAt(0, 0) - normal).Length < 1e-6
        ]  # fmt: skip
        return name

    def toward(self, center, normal, near=30, section=SHARP):
        """A bar that comes to ``center`` askew, against ``normal``, ``near`` mm short of it."""
        way = (normal + normal.cross(App.Vector(0.3, 0.2, 1)).normalize() * 0.3).normalize()
        return self.bar(center + way * 250, center + way * near, section)

    def notch(self, body, target, gap=0.0):
        made = make_notch_profile(body, target, gap)
        self.doc.recompute()
        self.assertEqual(made.getStatusString(), "Valid")
        self.assertEqual(len(made.Shape.Solids), 1)
        return made

    def assert_fails(self, trim, message):
        self.doc.recompute()
        self.assertFalse(trim.isValid())
        self.assertIn(message, trim.getStatusString())


class TestAFace(TargetCase):
    def test_every_flat_face_is_that_of_the_piece_there(self):
        """Of each run, one out of line with the plane of the path and one in it, and both ends; cut and extended to."""
        for steps, section, tilt in ((FLAT, SHARP, "x 130"), (SPACE, ANGLE, "skew")):
            path = self.route(steps, App.Placement(App.Vector(10, -20, 30), TILTS[tilt]))
            bent, welded = self.modes(path, section)
            faces = [(piece, *self.side(piece, way)) for piece in welded for way in (Z, X, Y)]
            faces += [(welded[-at], *self.side(welded[-at], ahead)) for at, (_, ahead) in enumerate(self.tips(bent))]
            faces = {tuple(center): (piece, name, center, normal) for piece, name, center, normal in faces}.values()
            for index, (piece, name, center, normal) in enumerate(faces):
                try:
                    same = self.like(bent, center, normal)
                except ValueError:  # The end of a piece to weld at a joint: no face of the bent one.
                    continue
                with self.subTest(section=section["family"], face=name, piece=piece.Label):
                    bar = self.toward(center, normal, -30 if index % 2 else 30)
                    self.same(self.trim(bar, (bent, same), 2.0).Shape, self.trim(bar, (piece, name), 2.0).Shape)

    def test_a_bent_body(self):
        bent, welded = self.modes(self.route(FLAT))
        name, center, normal = self.side(welded[1], Z)
        way = App.Rotation(X, 20).multVec(normal)
        body = self.bent(FLAT, place=App.Placement(center + way * 20, App.Rotation(X, way)))
        trims = [self.trim(body, target) for target in ((bent, self.like(bent, center, normal)), (welded[1], name))]
        self.same(*(trim.Shape for trim in trims))
        self.assertAlmostEqual(*(trim.Length.Value for trim in trims), places=6)

    def test_a_curved_face_is_refused(self):
        bent = self.bent(FLAT)
        name = next(f"Face{i}" for i, f in enumerate(bent.Shape.Faces, 1) if f.Area > 500 and f.findPlane() is None)
        trim = make_extend_cut_profile(self.bar(Z * 300, Z * 400), (bent, name))
        self.assert_fails(trim, f"the target face {name} of {bent.Label} is not planar")
        panel = ExtendCutTaskPanel([(bent, (name,))])
        self.addCleanup(panel.reject)
        self.assertEqual(panel.form.message_label.text(), f"{bent.Label}: {name} is not a planar face")


class TestItFollows(TargetCase):
    """The same face of the same run, against the trims to the pieces to weld."""

    def pairs(self, bent, *faces):
        """[(trim to ``bent``, trim to the piece to weld)] of a bar to each of the ``faces`` (piece, way)."""
        found = []
        for piece, way in faces:
            name, center, normal = self.side(piece, way)
            bar = self.toward(center, normal)
            found.append((self.trim(bar, (bent, self.like(bent, center, normal))), self.trim(bar, (piece, name))))
        return found

    def assert_followed(self, pairs):
        self.doc.recompute()
        for whole, part in pairs:
            self.assertTrue(whole.isValid() and part.isValid(), (whole.getStatusString(), part.getStatusString()))
            self.same(whole.Shape, part.Shape)
        return [round(whole.Length.Value, 3) for whole, _ in pairs]

    def test_as_the_face_of_the_piece_to_weld(self):
        """The path stretched and tilted past vertical, a new size and offset; undone, saved and opened again."""
        self.doc.UndoMode = 1
        path = self.route(U)
        bent, welded = self.modes(path, SHARP)
        pairs = self.pairs(bent, (welded[0], Y), (welded[1], Z), (welded[2], X), (welded[-1], -Y))
        paths = [whole.TrimmedBody.Target[0] for whole, _ in pairs]
        straight = [bar.Shape.copy() for bar in paths]
        first = seen = self.assert_followed(pairs)

        def wire(steps, turn):  # Of new edges: those of another object bring its names along.
            edges = self.route(steps, turn).Shape.Edges
            return Part.Wire([edge.Curve.toShape(edge.FirstParameter, edge.LastParameter) for edge in edges])

        for steps, degrees in (([180, *U[1:]], 0), (U, 100), (U, 170)):
            with self.subTest(steps=steps, degrees=degrees):
                turn = App.Placement(App.Vector(), App.Rotation(X, degrees))
                path.Shape = wire(steps, turn)
                for bar, shape in zip(paths, straight):
                    bar.Shape = shape.transformed(turn.toMatrix(), True)
                before, seen = seen, self.assert_followed(pairs)
                self.assertNotEqual(seen, before)
        self.doc.openTransaction("size")
        for piece in (bent, *welded):
            piece.ProfileWidth = piece.ProfileHeight = 46
        for piece in (bent, welded[0]):
            piece.OffsetA = 12
        self.assertNotEqual(self.assert_followed(pairs), seen)
        self.doc.commitTransaction()
        self.doc.undo()
        self.assertEqual(self.assert_followed(pairs), seen)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        names, file = [[trim.Name for trim in pair] for pair in pairs], os.path.join(folder, "target.FCStd")
        stretched, name = wire([180, *U[1:]], turn), path.Name
        self.doc.saveAs(file)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(file)
        self.addCleanup(lambda name: name in App.listDocuments() and App.closeDocument(name), self.doc.Name)
        pairs = [[self.doc.getObject(name) for name in pair] for pair in names]
        self.doc.getObject(name).Shape = stretched
        self.assertNotEqual(self.assert_followed(pairs), seen)

    def test_a_touch_and_an_edited_sketch(self):
        """Told by its place on its run: the names FreeCAD gives the faces of a bent piece may change at any recompute."""
        sketch = self.sketch(BEND)
        for constraint in (
            ("Coincident", 0, 1, -1, 1), ("Horizontal", 0), ("Tangent", 0, 2, 1, 1), ("Tangent", 1, 2, 2, 1),
            ("Vertical", 2), ("Distance", 0, 300), ("Radius", 1, 100), ("Distance", 2, 200),
        ):  # fmt: skip
            sketch.addConstraint(Sketcher.Constraint(*constraint))
        bent, welded = self.modes(sketch, SHARP)
        last = next(piece for piece in welded if piece.Target[1] == ["Edge3"])
        pairs = self.pairs(bent, (last, X), (last, Z))
        first = self.assert_followed(pairs)
        for datum in (300, 300, 270):
            bent.touch()
            sketch.setDatum(5, datum)
            lengths = self.assert_followed(pairs)
            self.assertEqual(lengths[0] == first[0], datum == 300)
        name = pairs[0][0].TrimmingBoundary[0][1][0]
        for size, renamed in ((46, name), (50, f"Face{int(name[4:]) + 12}"), (54, f"?{name}")):
            # As FreeCAD names it: twelve faces later is the wall inside the tube there.
            with mock.patch.object(trimmed_profile, "take_target_face"):
                pairs[0][0].TrimmingBoundary = [(bent, (renamed,))]
            for piece in (bent, *welded):
                piece.ProfileWidth = piece.ProfileHeight = size
            before, lengths = lengths, self.assert_followed(pairs)
            self.assertNotEqual(lengths, before)
            self.assertEqual(pairs[0][0].TrimmingBoundary, [(bent, (name,))])

    def test_a_run_that_is_gone_is_an_error(self):
        """Never the face of another run that has its name, or its place on a run as it was."""
        path = self.route(U)
        bent, welded = self.modes(path, SHARP)
        (first, _), (last, _) = self.pairs(bent, (welded[0], Y), (welded[-1], -Y))
        for trim, kept in ((first, slice(2, None)), (last, slice(0, 3))):
            names, volume = bent.Target[1], trim.Shape.Volume
            for edges in (names[kept], names):
                bent.Target = (path, edges)
                bent.AttachmentSupport = [(path, edges[0])]
                self.doc.recompute()
                self.assertTrue(bent.isValid(), bent.getStatusString())
                if edges is names:
                    self.assertEqual(trim.getStatusString(), "Valid")
                else:
                    self.assert_fails(trim, f"of {bent.Label} is not planar")
                self.assertAlmostEqual(trim.Shape.Volume, volume, places=3)

    def test_an_end_of_the_target_that_gets_or_loses_a_bevel(self):
        """The sides of that run get other numbers: the same face, or an error with a new size at the same time."""
        bent, welded = self.modes(self.route(FLAT), ANGLE)
        end, ahead = welded[-1], self.tips(bent)[1][1]

        def sides():
            """(normal, center) of every side of the run, always in the same order."""
            flat = [(face.normalAt(0, 0), face.CenterOfMass) for face in end.Shape.Faces if face.findPlane()]
            flat = [(normal, center) for normal, center in flat if abs(normal.dot(ahead)) < 1e-6]
            return sorted(flat, key=lambda side: (*(round(v) for v in side[0]), side[0].dot(side[1])))

        trims = [self.trim(self.toward(c, n), (bent, self.like(bent, c, n))) for n, c in sides()]
        self.assertEqual(len(trims), 6)
        for bevel, width, both in ((25, 34, 1), (0, 34, 0), (25, 34, 0), (0, 38, 1)):
            for piece in (bent, end):
                piece.BevelBCutY, piece.ProfileWidth = bevel, width
            self.doc.recompute()
            for index, (trim, (normal, center)) in enumerate(zip(trims, sides())):
                with self.subTest(bevel=bevel, width=width, side=index):
                    if both and not trim.isValid():
                        self.assertIn(f"of {bent.Label} is not planar", trim.getStatusString())
                        continue
                    self.assertEqual(trim.getStatusString(), "Valid")
                    flat = [(face.CenterOfMass, face.normalAt(0, 0)) for face in trim.Shape.Faces if face.findPlane()]
                    gaps = [abs((at - center).dot(normal)) + way.cross(normal).Length for at, way in flat]
                    self.assertLess(min(gaps), 1e-4)

    def follow(self, bent, names):
        path = bent.Target[0]
        bent.Target = (path, names)
        bent.AttachmentSupport = [(path, names[0])]
        self.doc.recompute()
        self.assertEqual(bent.getStatusString(), "Valid")

    def test_other_edges_and_other_names(self):
        """R3-002: on as many other edges, a trim goes with its edge or is in error; a sketch that is edited gives the
        same edges other names."""
        curves = (*BEND, arc(300, 300, 100, 0, 90), line(300, 400, 0, 400))
        for count in (3, 2):
            with self.subTest(edges=count):
                sketch = self.sketch((line(-500, 0, -400, 0), *curves))
                (bent,) = profile_factory.make_profile([(sketch, [f"Edge{i}" for i in range(2, 7)])], **SHARP)
                self.doc.recompute()
                names = list(bent.Target[1])
                self.assertEqual(names[0], "Edge6")
                self.follow(bent, names[:count])
                # The outer side of the first straight, the flat one of the bend and the outer one of the next straight.
                places = ((App.Vector(150, 420, 0), Y), (App.Vector(371, 371, 20), Z), (App.Vector(420, 200, 0), X))
                trims = []
                for at, way in places[:count]:
                    faces = [(i, f) for i, f in enumerate(bent.Shape.Faces, 1) if f.findPlane()]
                    faces = [(i, f) for i, f in faces if f.normalAt(0, 0).isEqual(way, 1e-6)]
                    index, face = min(faces, key=lambda item: item[1].distToShape(Part.Vertex(at))[0])
                    bar = self.toward(face.CenterOfMass, way)
                    trims.append(self.trim(bar, (bent, f"Face{index}")))
                lengths = [trim.Length.Value for trim in trims]
                sketch.delGeometry(0)
                self.doc.recompute()
                names = [f"Edge{int(name[4:]) - 1}" for name in names]
                self.assertEqual(list(bent.Target[1]), names[:count])
                for edges, gone in (
                    (names[:count], 0),
                    (names[count - 1 : 2 * count - 1], count - 1),
                    (names[:count], 0),
                ):
                    self.follow(bent, edges)
                    for trim, length in list(zip(trims, lengths))[:gone]:
                        self.assert_fails(trim, f"of {bent.Label} is not planar")
                    for trim, length in list(zip(trims, lengths))[gone:]:
                        self.assertEqual(trim.getStatusString(), "Valid")
                        self.assertAlmostEqual(trim.Length.Value, length, places=4)


class TestAWholePiece(TargetCase):
    def test_the_first_face_from_the_kept_end(self):
        """A straight run, the flat side of a bend, and the two legs of a U, from outside, across and between them."""
        path = self.route(U)
        bent, welded = self.modes(path, SHARP)
        near, bend, far = welded[0], welded[1], welded[-1]
        a, b = (piece.Shape.BoundBox.Center for piece in (near, far))
        rib = self.side(bend, Z)[1]
        way = (b - a).normalize()
        self.assertGreater((b - a).Length, 150)
        for name, start, end, piece in (
            ("a run", a + Z * 200, a + Z * 40, near),
            ("a bend", rib + Z * 200, rib + Z * 40, bend),
            ("both legs", a - way * 300, b + way * 100, near),
            ("both legs, the other way", b + way * 300, a - way * 100, far),
            ("the leg behind is not met", a + way * 60, b - way * 30, far),
            ("from leg to leg", a, b, far),
            ("from leg to leg, the other way", b, a, near),
        ):
            with self.subTest(name):
                bar = self.bar(start, end)
                expected = self.trim(bar, (piece, self.side(piece, (start - end).normalize())[0]), 1.0, "Start")
                self.same(self.trim(bar, (bent, ()), 1.0).Shape, expected.Shape)
        bar = self.bar(a - way * 300, b + way * 100)
        flipped = self.trim(bar, (bent, ()), keep="End")
        self.same(flipped.Shape, self.trim(bar, (far, ()), keep="End").Shape)

    def test_a_curved_face_in_the_way_is_refused(self):
        """Not the leg behind the bend."""
        bent = self.bent(U)
        box = bent.Shape.BoundBox
        middle = App.Vector(box.XMax - 60 + 60 * 0.6, 60 - 60 * 0.8, 0)
        out = App.Vector(0.6, -0.8, 0)
        trim = make_extend_cut_profile(self.bar(middle + out * 250, middle + out * 60), (bent, ()))
        self.assert_fails(trim, f"the profile axis meets a curved face of {bent.Label} first: select one of its flat")

    def test_from_a_bend_of_its_own_leg(self):
        """R3-004: a bar whose kept end is in a bend, or where one starts, goes out through its curved side."""
        bent, welded = self.modes(self.route(U), SHARP)
        far = max(welded, key=lambda piece: piece.Shape.BoundBox.YMax)
        for start, end in (
            (App.Vector(150 + 60 * 0.6, 60 - 60 * 0.8, 0), App.Vector(100, 220, 0)),
            (App.Vector(150, 0, 0), App.Vector(150, 220, 0)),
            (App.Vector(150, 0, 0), App.Vector(150, 190, 0)),
        ):
            with self.subTest(start=tuple(start), end=tuple(end)):
                bar = self.bar(start, end, {"family": "Round Bar", "dims": {"height": 12.0}})
                expected = self.trim(bar, (far, self.side(far, -Y)[0]))
                self.same(self.trim(bar, (bent, ())).Shape, expected.Shape)

    def test_an_arc_alone_a_link_and_a_moved_part(self):
        arc = self.bent([(300, 40, 0)], SHARP)
        name, center, normal = self.side(arc, Z)
        bar = self.toward(center, normal, -30)
        plain = self.trim(bar, (arc, name))
        self.assertAlmostEqual(plain.Shape.distToShape(arc.Shape)[0], 0, places=5)
        self.same(self.trim(bar, (arc, ())).Shape, plain.Shape)
        self.assertAlmostEqual(self.notch(bar, arc, 2.0).Shape.distToShape(arc.Shape)[0], 2, places=5)
        link = self.doc.addObject("App::Link", "Copy")
        link.LinkedObject = arc
        link.Placement = App.Placement(Z * -15, App.Rotation()).multiply(arc.Placement)
        self.doc.recompute()
        trims = [self.trim(bar, (link, face)) for face in (name, ())]
        gap = self.notch(bar, link, 2.0)
        for trim in trims:
            self.assertGreater(abs(trim.Length.Value - plain.Length.Value), 14)
        self.assertAlmostEqual(gap.Shape.distToShape(link.Shape)[0], 2, places=5)
        # One that no trim links yet, or they would go into the Part with it.
        arc, part = self.bent([(300, 40, 0)], SHARP), self.doc.addObject("App::Part", "Part")
        part.addObject(arc.Target[0])
        part.addObject(arc)
        part.Placement = App.Placement(Z * -15, App.Rotation())
        self.doc.recompute()
        inside = self.trim(bar, (arc, name))
        self.same(inside.Shape, trims[0].Shape)
        self.same(self.trim(bar, (arc, ())).Shape, trims[0].Shape)
        self.same(self.notch(bar, arc, 2.0).Shape, gap.Shape)


class TestNotch(TargetCase):
    def test_as_into_the_piece_there(self):
        """On a straight run and on a bend, with and without a gap."""
        for steps, section, tilt in ((FLAT, SHARP, "x 130"), (SPACE, PIPE, "skew")):
            path = self.route(steps, App.Placement(App.Vector(10, -20, 30), TILTS[tilt]))
            bent, welded = self.modes(path, section)
            for piece, gap in itertools.product(welded[:2], (0.0, 1.5)):
                with self.subTest(section=section["family"], piece=piece.Label, gap=gap):
                    stretch = bent_axis(bent).stretches[welded.index(piece)]
                    middle = stretch.run.point(stretch.run.start, stretch.run.size / 2)
                    out = stretch.run.axis or stretch.run.ahead.cross(App.Vector(0.3, 0.2, 1)).normalize()
                    bar = self.bar(middle + out * 250, middle, {"family": "Round Bar", "dims": {"height": 12.0}})
                    whole = self.notch(bar, bent, gap)
                    if gap and piece is welded[1]:  # The gap of an arc alone comes from the same sweep.
                        self.assertAlmostEqual(whole.Shape.distToShape(bent.Shape)[0], gap, places=4)
                    self.same(whole.Shape, self.notch(bar, piece, gap).Shape)

    def test_a_cut_end_and_the_other_legs(self):
        """The gap goes past the end as it is cut; both legs are met only by a bar that goes through both."""
        bent, welded = self.modes(self.route(U), SHARP)
        for piece in (bent, welded[0]):
            piece.BevelACutY = 30.0
        for piece in (bent, welded[-1]):
            piece.OffsetB = -20.0
        self.doc.recompute()
        wall = self.wall_at(bent, 1, -60, 20)
        cut, part = self.trim(bent, wall), self.trim(welded[-1], wall)
        for at, piece in ((0, welded[0]), (1, part)):
            end, ahead = self.tips(bent)[at]
            foot = end - ahead * (60 if at else 0)
            bar = self.bar(foot + Z * 200 + ahead * 10, foot + ahead * 10 - Z * 5)
            self.same(self.notch(bar, cut, 4.0).Shape, self.notch(bar, piece, 4.0).Shape)
        a, b = (piece.Shape.BoundBox.Center for piece in (welded[0], welded[-1]))
        way = (b - a).normalize()
        for start, end, legs in ((a, b, (welded[0], part)), (a - way * 300, b + way * 100, (welded[0],))):
            expected = bar = self.bar(start, end)
            for leg in legs:
                expected = make_notch_profile(expected, leg, 2.0)
                expected.KeepEnd = "Auto" if len(legs) > 1 else "Start"
            self.doc.recompute()
            self.same(self.notch(bar, cut, 2.0).Shape, expected.Shape)

    def test_a_gap_that_does_not_fit(self):
        """Past the axis of the bend: an error, not a wrong notch."""
        bent = self.bent(FLAT)
        bar = self.bar(X * 60 + Z * 200, X * 60)
        trim = make_notch_profile(bar, bent, 85.0)
        self.assert_fails(trim, f"the gap of 85 mm cannot be applied to {bent.Label}")
        trim.TrimGap = 5
        self.doc.recompute()
        self.assertEqual(trim.getStatusString(), "Valid")


class TestTools(TargetCase):
    def test_the_panel_and_what_is_told(self):
        keep_auto_preview(self, True)
        bent = self.bent(FLAT)
        name, center, normal = self.side(bent, Z)
        bar = self.toward(center, normal)
        panel = ExtendCutTaskPanel([(bent, (name,)), (bar, ("",))])
        self.addCleanup(lambda: panel._closed or panel.reject())
        self.assertEqual(panel.form.message_label.text(), "")
        self.assertTrue(panel.accept(), panel._error)
        (trim,) = [obj for obj in self.doc.Objects if getattr(obj, "TrimmedBody", None) == bar]
        self.same(trim.Shape, self.trim(bar, (bent, name)).Shape)
        whole = ExtendCutTaskPanel([(bent, ("",))])
        self.addCleanup(whole.reject)
        self.assertEqual((whole.form.message_label.text(), whole.target), ("", (bent, ())))
        notch = NotchTaskPanel([(bent, (name,)), (bar, ("",))])
        self.addCleanup(lambda: notch._closed or notch.reject())
        self.assertEqual((notch.form.message_label.text(), notch.target), ("", (bent, ())))

    def test_the_panel_cuts_a_rung_to_both_legs(self):
        """F1: of a straight piece too, the end cut is what counts, by the face of each leg or by the whole piece."""
        keep_auto_preview(self, False)
        bent, welded = self.modes(self.route(U), SHARP)
        a, b = (welded[at].Shape.BoundBox.Center for at in (0, -1))
        names = [self.like(bent, *self.side(welded[at], way)[1:]) for at, way in ((0, b - a), (-1, a - b))]
        length = (b - a).Length - 40
        for picks in (names, ["", ""]):
            with self.subTest(picks=picks):
                body = rung = self.bar(a, b)
                for pick in (*picks, None):
                    panel = ExtendCutTaskPanel([(bent, (pick or picks[0],)), (body, ("",))])
                    self.addCleanup(lambda panel=panel: panel._closed or panel.reject())
                    again = "" if pick is not None else f"{rung.Label} is already cut against this target"
                    self.assertEqual(panel.form.message_label.text(), again)
                    if pick is not None:
                        self.assertTrue(panel.accept(), panel._error)
                        body = next(obj for obj in self.doc.Objects if getattr(obj, "TrimmedBody", None) == body)
                self.assertAlmostEqual(body.Length.Value, length, places=4)
        # A bar through both legs: nothing is left past the first face for a second cut.
        way = (b - a).normalize()
        body = self.trim(self.bar(a - way * 300, b + way * 100), (bent, ()))
        panel = ExtendCutTaskPanel([(bent, ("",)), (body, ("",))])
        self.addCleanup(panel.reject)
        self.assertIn("is already cut against this target", panel.form.message_label.text())

    def test_the_work_grows_with_the_pieces(self):
        read = Profile.bent_parts

        def calls(count, steps):
            trims = []
            for index in range(count):
                bent = self.bent(steps, place=App.Placement(Z * 400 * index, App.Rotation()))
                name, center, normal = self.side(bent, Z)
                bar = self.toward(center, normal, -10)
                trims += [make_extend_cut_profile(bar, (bent, name)), make_notch_profile(bar, bent, 2.0)]
            with mock.patch.object(Profile, "bent_parts", autospec=True, side_effect=read) as reads:
                self.doc.recompute()
            self.assertEqual({trim.getStatusString() for trim in trims}, {"Valid"})
            return reads.call_count

        one = calls(1, FLAT)
        self.assertLessEqual(calls(3, FLAT), 3 * one)
        self.assertEqual(calls(1, SPACE), one)


if __name__ == "__main__":
    unittest.main()
