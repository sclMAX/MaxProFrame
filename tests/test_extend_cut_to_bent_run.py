"""Extend / Cut up to a flat face of a straight run of a bent piece."""

import math
import os
import shutil
import tempfile
import unittest

import FreeCAD as App
import Part
from test_profile_chain import BEND, PICK, TUBE, ChainCase, arc, flipped, line

from freecad.maxproframe import profile_factory
from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
AGAIN = "the face this cut ends on cannot be told since the piece changed: edit the cut and pick the face again."
# A U of legs along Y at x = 0 and x = 400, open at the top.
U = (
    line(0, 400, 0, 60),
    arc(60, 60, 60, 180, 270),
    line(60, 0, 340, 0),
    arc(340, 60, 60, -90, 0),
    line(400, 60, 400, 400),
)
# Two bent pieces that make a frame of 500 x 400: their straight ends cross at (500, 0) and (0, 400).
LOWER = (line(0, 400, 0, 60), arc(60, 60, 60, 180, 270), line(60, 0, 500, 0))
UPPER = (line(500, 0, 500, 340), arc(440, 340, 60, 0, 90), line(440, 400, 0, 400))
L_LENGTH = 340 + 440 + 30 * math.pi


class RunCase(ChainCase):
    def side(self, piece, normal, at):
        """Name of the flat face of ``piece`` that looks along ``normal``, ``at`` mm along it."""
        return next(
            f"Face{index}"
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane)
            and (face.normalAt(0, 0) - normal).Length < 1e-6
            and abs(face.CenterOfMass.dot(normal) - at) < 1e-4
        )

    def bar(self, *ends):
        return self.make(self.sketch((line(*ends),)))

    def cut(self, body, target, normal, at, gap=0.0):
        made = make_extend_cut_profile(body, (target, self.side(target, normal, at)), gap)
        self.doc.recompute()
        self.assert_valid(made)
        return made

    def assert_valid(self, piece):
        self.assertEqual(piece.getStatusString(), "Valid")
        self.assertTrue(piece.Shape.isValid())
        self.assertEqual(len(piece.Shape.Solids), 1)

    def assert_asks_again(self, trim, target, length):
        self.doc.recompute()
        self.assertIn("Invalid", trim.State)
        self.assertEqual(trim.getStatusString(), f"{target.Label}: {AGAIN}")
        self.assertAlmostEqual(trim.Length.Value, length, places=4)

    def assert_spans(self, piece, low, high):
        self.assertAlmostEqual(piece.Shape.BoundBox.XMin, low, places=4)
        self.assertAlmostEqual(piece.Shape.BoundBox.XMax, high, places=4)
        self.assertAlmostEqual(piece.Length.Value, high - low, places=4)

    def reopen(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "bent.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.addCleanup(lambda name=self.doc.Name: name in App.listDocuments() and App.closeDocument(name))


class TestStraightBody(RunCase):
    """S1: a crossbar between the legs of a U."""

    def test_it_is_cut_and_extended_to_the_legs(self):
        u, bar = self.make(self.sketch(U)), self.bar(10, 250, 300, 250)
        left = self.cut(bar, u, X, 20)
        self.assert_spans(left, 20, 300)
        both = self.cut(left, u, -X, -380, gap=5)
        self.assert_spans(both, 20, 375)
        self.assertAlmostEqual(both.Shape.Volume, self.area() * 355, places=2)

    def test_up_to_a_trim_of_a_bent_piece(self):
        u = self.make(self.sketch(U))
        short = make_extend_cut_profile(u, (self.bar(-100, 350, 100, 350), "Face1"))
        beam = short.TrimmingBoundary[0][0]
        short.TrimmingBoundary = [(beam, (self.side(beam, -Y, -330),))]
        self.doc.recompute()
        self.assert_valid(short)
        self.assert_spans(self.cut(self.bar(100, 250, 300, 250), short, X, 20), 20, 300)

    def test_the_target_changes_and_the_cut_follows(self):
        """Another size, another length of the leg, moved, and saved and opened between."""
        path = self.sketch(U)
        u = self.make(path)
        trim = self.cut(self.bar(100, 250, 300, 250), u, X, 20)
        u.ProfileWidth, u.ProfileHeight = 60, 60
        self.doc.recompute()
        self.assert_valid(trim)
        self.assert_spans(trim, 30, 300)
        names = [obj.Name for obj in (path, u, trim)]
        for shift in (-15, 25):
            self.reopen()
            path, u, trim = map(self.doc.getObject, names)
            path.Placement.Base.x = shift
            self.doc.recompute()
            self.assert_valid(trim)
            self.assert_spans(trim, 30 + shift, 300)

    def test_a_target_turned_with_its_sketch(self):
        """A new cut is made whatever the rotation of the section and the turn of the sketch."""
        rect = {"family": "Rectangular Hollow", "dims": {"width": 60.0, "height": 40.0, "thickness": 3.0}}
        for axis, turn, rotation, section, half in (
            (Z, 90, 90, TUBE, 20),
            (Z, 90, 90, rect, 20),
            (Z, 90, 0, rect, 30),
            (Z, 30, 270, TUBE, 20),
            (X, 90, 180, TUBE, 20),
            (Y, 30, 90, rect, 20),
        ):
            with self.subTest(axis=tuple(axis), turn=turn, rotation=rotation, half=half):
                place = App.Placement(App.Vector(5, 6, 7), App.Rotation(axis, turn))
                paths = [self.sketch(U), self.sketch((line(100, 250, 300, 250),))]
                for path in paths:
                    path.Placement = place
                u, bar = self.make(paths[0], section, rotation=float(rotation)), self.make(paths[1])
                ahead = place.Rotation.multVec(X)
                face = next(
                    f"Face{index}"
                    for index, face in enumerate(u.Shape.Faces, 1)
                    if isinstance(face.Surface, Part.Plane)
                    and (face.normalAt(0, 0) - ahead).Length < 1e-6
                    and abs(place.inverse().multVec(face.CenterOfMass).x - half) < 1e-4
                )
                trim = make_extend_cut_profile(bar, (u, face))
                self.doc.recompute()
                self.assert_valid(trim)
                self.assertAlmostEqual(trim.Length.Value, 300 - half, places=4)


class TestRefused(RunCase):
    """S2: nothing is made, and the message says what to pick."""

    def targets(self, u):
        bend = max(
            (face for face in enumerate(u.Shape.Faces, 1) if isinstance(face[1].Surface, Part.Cylinder)),
            key=lambda face: face[1].Area,
        )[0]
        flat = next(
            index
            for index, face in enumerate(u.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane) and any(isinstance(e.Curve, Part.Circle) for e in face.Edges)
        )
        return {"whole": (), "round": f"Face{bend}", "flat of a bend": f"Face{flat}", "end": self.side(u, Y, 400)}

    def test_what_is_no_side_of_a_straight_run(self):
        u, bar = self.make(self.sketch(U)), self.bar(100, 250, 300, 250)
        before = [obj.Name for obj in self.doc.Objects]
        panel = ExtendCutTaskPanel()
        self.addCleanup(panel.reject)
        for name, faces in self.targets(u).items():
            with self.subTest(name):
                with self.assertRaises(ValueError) as caught:
                    make_extend_cut_profile(bar, (u, faces))
                self.assertEqual(str(caught.exception), f"{u.Label} {PICK}")
                if name != "round":  # The panel says of any curved face that it is not planar.
                    subs = (faces,) if faces else ()
                    self.assertEqual(panel._set_target(u, subs), [f"{u.Label} {PICK}"])
                self.assertEqual([obj.Name for obj in self.doc.Objects], before)

    def test_a_link_set_by_hand_is_an_error(self):
        u, bar = self.make(self.sketch(U)), self.bar(100, 250, 300, 250)
        trim = self.cut(bar, u, X, 20)
        for name, faces in self.targets(u).items():
            with self.subTest(name):
                trim.TrimmingBoundary = [(u, (faces or "",))]
                self.doc.recompute()
                self.assertEqual(trim.getStatusString(), f"{u.Label} {PICK}")


class TestRunsChange(RunCase):
    """S4: the face is found again or asked for; never another one."""

    def test_a_leg_more_asks_for_the_face_until_it_is_picked(self):
        path = self.sketch((*BEND, arc(300, 300, 100, 0, 90), line(300, 400, 100, 400)))
        bent = self.make(path)
        bent.Target = (path, ["Edge3", "Edge2", "Edge1"])
        bent.AttachmentSupport = [(path, "Edge3")]
        self.doc.recompute()
        trim = self.cut(self.bar(100, 200, 300, 200), bent, -X, -380)
        self.assert_spans(trim, 100, 380)
        bent.Target = (path, ["Edge5", "Edge4", "Edge3", "Edge2", "Edge1"])
        bent.AttachmentSupport, bent.MapReversed, bent.MapPathParameter = [(path, "Edge5")], False, 1
        self.assert_asks_again(trim, bent, 280)
        names = [bent.Name, trim.Name]
        self.reopen()
        bent, trim = map(self.doc.getObject, names)
        trim.touch()
        self.assert_asks_again(trim, bent, 280)
        panel = ExtendCutTaskPanel(edited=trim)
        self.addCleanup(panel.reject)
        self.assertEqual(panel._set_target(bent, (self.side(bent, -X, -380),)), [])
        self.assertTrue(panel.accept())
        self.assert_valid(trim)
        self.assert_spans(trim, 100, 380)

    def test_the_path_as_it_was_recovers_the_cut(self):
        path = self.sketch((*BEND, arc(300, 300, 100, 0, 90)))
        bent = self.make(path)
        whole = tuple(bent.Target[1])
        trim = self.cut(self.bar(100, 200, 300, 200), bent, -X, -380)
        values = bent.AttachmentSupport, bent.MapReversed, bent.MapPathParameter
        bent.Target = (path, ["Edge3", "Edge2", "Edge1"])
        bent.AttachmentSupport, bent.MapReversed, bent.MapPathParameter = [(path, "Edge3")], False, 1
        self.assert_asks_again(trim, bent, 280)
        bent.Target = (path, whole)
        bent.AttachmentSupport, bent.MapReversed, bent.MapPathParameter = values
        self.doc.recompute()
        self.assert_valid(trim)
        self.assert_spans(trim, 100, 380)

    def test_a_target_that_is_bent_or_straight_now(self):
        path = self.sketch(BEND)
        for names, others in ((["Edge3", "Edge2", "Edge1"], ["Edge3"]), (["Edge3"], ["Edge3", "Edge2", "Edge1"])):
            with self.subTest(names):
                (target,) = profile_factory.make_profile([(path, names)], **TUBE)
                self.doc.recompute()
                trim = self.cut(self.bar(100, 200, 300, 200), target, -X, -380)
                target.Target = (path, others)
                self.assert_asks_again(trim, target, 280)

    def test_undo_of_a_change_of_the_runs(self):
        path = self.sketch((*BEND, arc(300, 300, 100, 0, 90)))
        bent = self.make(path)
        trim = self.cut(self.bar(100, 200, 300, 200), bent, -X, -380)
        self.doc.UndoMode = 1
        self.doc.openTransaction("Fewer runs")
        bent.Target = (path, ["Edge3", "Edge2", "Edge1"])
        bent.AttachmentSupport, bent.MapReversed, bent.MapPathParameter = [(path, "Edge3")], False, 1
        self.assert_asks_again(trim, bent, 280)
        self.doc.commitTransaction()
        self.doc.undo()
        self.doc.recompute()
        self.assert_valid(trim)
        self.assert_spans(trim, 100, 380)

    def test_undo_and_redo_of_a_change_of_the_section(self):
        """Its faces are numbered again after the step: the names in the cuts are not in it, and Undo leaves them."""
        for change in ({"RotationAngle": 180}, {"MirrorH": True}):
            for between in (True, False):
                with self.subTest(change=change, recomputed_between=between):
                    u = self.make(self.sketch(U))
                    both = self.cut(self.cut(self.bar(100, 250, 300, 250), u, X, 20), u, -X, -380)
                    self.doc.UndoMode = 1
                    self.doc.openTransaction("Edit Profile")
                    for name, value in change.items():
                        setattr(u, name, value)
                    u.recompute()
                    self.doc.commitTransaction()  # Before the recompute of the document, as the panel does.
                    self.doc.recompute()
                    self.assert_spans(both, 20, 380)
                    for step in (self.doc.undo, self.doc.redo, self.doc.undo):
                        step()
                        if between:
                            self.doc.recompute()
                            self.assert_valid(both)
                            self.assert_spans(both, 20, 380)
                    self.doc.recompute()
                    self.assert_valid(both)
                    self.assert_spans(both, 20, 380)

    def test_undo_of_another_face_picked(self):
        u = self.make(self.sketch(U))
        trim = self.cut(self.bar(100, 250, 300, 250), u, X, 20)
        self.doc.UndoMode = 1
        self.doc.openTransaction("Pick")
        trim.TrimmingBoundary = [(u, (self.side(u, -X, 20),))]
        self.doc.recompute()
        self.doc.commitTransaction()
        for step, low in ((self.doc.undo, 20), (self.doc.redo, -20), (self.doc.undo, 20)):
            step()
            self.doc.recompute()
            self.assert_valid(trim)
            self.assert_spans(trim, low, 300)

    def test_two_steps_undone_and_redone_in_a_row(self):
        """The section changed and then another face picked, without a recompute between the two."""
        u = self.make(self.sketch(U))
        trim = self.cut(self.bar(100, 250, 300, 250), u, X, 20)
        self.doc.UndoMode = 1
        self.doc.openTransaction("Edit Profile")
        u.RotationAngle = 180
        u.recompute()
        self.doc.commitTransaction()
        self.doc.recompute()
        self.doc.openTransaction("Pick")
        trim.TrimmingBoundary = [(u, (self.side(u, -X, 20),))]
        self.doc.commitTransaction()
        self.doc.recompute()
        for step, low in ((self.doc.undo, 20), (self.doc.redo, -20)):
            step()
            step()
            self.doc.recompute()
            self.assert_valid(trim)
            self.assert_spans(trim, low, 300)

    def test_undo_of_a_line_deleted_or_split(self):
        """The recompute after the step finds the path broken or another; Undo brings the cut back."""
        for name, change in (
            ("deleted", lambda path: path.delGeometry(4)),
            ("split", lambda path: path.split(4, App.Vector(400, 200, 0))),
        ):
            with self.subTest(name):
                path = self.sketch(U)
                u = self.make(path)
                trim = self.cut(self.bar(100, 250, 300, 250), u, X, 20)
                self.doc.UndoMode = 1
                self.doc.openTransaction(name)
                change(path)
                self.doc.commitTransaction()
                self.doc.recompute()
                self.doc.undo()
                self.doc.recompute()
                self.assertEqual(u.getStatusString(), "Valid")
                self.assert_valid(trim)
                self.assert_spans(trim, 20, 300)

    def test_a_target_taken_off_its_path_asks(self):
        u = self.make(self.sketch(U), rotation=180.0)
        trim = self.cut(self.bar(100, 250, 300, 250), u, X, 20)
        u.MapMode = "Deactivated"
        self.assert_asks_again(trim, u, 280)

    def test_a_copy_follows_its_own_path(self):
        u = self.make(self.sketch(U))
        trim = self.cut(self.cut(self.bar(100, 250, 300, 250), u, X, 20), u, -X, -380)
        copy = self.doc.copyObject(trim, True)
        self.doc.recompute()
        self.assert_valid(copy)
        self.assert_spans(copy, 20, 380)
        # Its lines have names now: they are told by them, not by where they were.
        target = copy.TrimmingBoundary[0][0]
        self.assertNotEqual(target.Name, u.Name)
        target.Target[0].addGeometry(line(0, 900, 50, 900), False)
        target.Target[0].Placement.Base.x = 7
        self.doc.recompute()
        self.assert_valid(copy)
        self.assert_spans(copy, 27, 387)
        self.assert_spans(trim, 20, 380)

    def test_a_path_without_names_reversed_is_asked_for(self):
        """The edges of a wire are told by their place only: turned round, its Edge1 is the other leg."""
        edges = [curve.toShape() for curve in U]
        path = self.path(edges)
        u = self.make(path)
        trim = self.cut(self.bar(100, 250, 300, 250), u, X, 20)
        path.Placement.Base.x = -7
        self.doc.recompute()
        self.assert_valid(trim)
        self.assert_spans(trim, 13, 300)
        path.Shape = Part.Wire([flipped(edge) for edge in edges[::-1]])
        self.assert_asks_again(trim, u, 287)

    def test_other_lines_of_the_sketch_change_nothing(self):
        """Their edges are numbered again; saved and opened too."""
        path = self.sketch((line(0, 900, 50, 900), *BEND))
        bent = self.doc.getObject(self.bent_over(path))
        trim = self.cut(self.bar(100, 200, 300, 200), bent, -X, -380)
        names = [path.Name, bent.Name, trim.Name]
        self.reopen()
        path, bent, trim = map(self.doc.getObject, names)
        path.delGeometry(0)
        self.doc.recompute()
        self.assertEqual(tuple(bent.Target[1]), ("Edge3", "Edge2", "Edge1"))
        self.assert_valid(trim)
        self.assert_spans(trim, 100, 380)

    def bent_over(self, path):
        (bent,) = profile_factory.make_profile([(path, ["Edge2", "Edge3", "Edge4"])], **TUBE)
        self.doc.recompute()
        return bent.Name


class TestTwoBentPieces(RunCase):
    """S5: the frame of two bent pieces, and which end is cut."""

    def assert_butt(self, lower, upper):
        for piece, length, box in (
            (lower, L_LENGTH - 40, (-20, -20, 480, 380)),
            (upper, L_LENGTH + 40, (-20, -20, 520, 420)),
        ):
            self.assert_valid(piece)
            self.assertAlmostEqual(piece.Length.Value, length, places=4)
            self.assertAlmostEqual(piece.Shape.Volume / (self.area() * length), 1, places=6)
            bounds = piece.Shape.BoundBox
            for value, expected in zip((bounds.XMin, bounds.YMin, bounds.XMax, bounds.YMax), box):
                self.assertAlmostEqual(value, expected, places=4)
        self.assertAlmostEqual(lower.Shape.common(upper.Shape).Volume, 0, places=4)
        self.assertAlmostEqual(lower.Shape.distToShape(upper.Shape)[0], 0, places=6)

    def test_the_frame_from_python(self):
        lower, upper = self.make(self.sketch(LOWER)), self.make(self.sketch(UPPER))
        cut = self.cut(self.cut(lower, upper, -X, -480), upper, -Y, -380)
        longer = self.cut(self.cut(upper, cut, -Y, 20), cut, -X, 20)
        self.assert_butt(cut, longer)

    def test_the_frame_from_the_panel(self):
        """One corner after the other, on the pieces seen after each step."""
        lower, upper = self.make(self.sketch(LOWER)), self.make(self.sketch(UPPER))
        for normal, at_lower, at_upper in ((X, -480, 20), (Y, -380, 20)):
            lower = self.from_panel(lower, upper, -normal, at_lower)
            upper = self.from_panel(upper, lower, Y * -1 if normal == X else X * -1, at_upper)
        self.assert_butt(lower, upper)

    def test_a_copy_of_the_frame(self):
        lower, upper = self.make(self.sketch(LOWER)), self.make(self.sketch(UPPER))
        cut = self.cut(self.cut(lower, upper, -X, -480), upper, -Y, -380)
        longer = self.cut(self.cut(upper, cut, -Y, 20), cut, -X, 20)
        before = {obj.Name for obj in self.doc.Objects}
        self.doc.copyObject(longer, True)
        self.doc.recompute()
        made = [obj for obj in self.doc.Objects if obj.Name not in before and hasattr(obj, "TrimmedBody")]
        tops = [obj for obj in made if not any(getattr(over, "TrimmedBody", None) == obj for over in made)]
        self.assertEqual((len(made), len(tops)), (4, 2))
        self.assert_butt(*sorted(tops, key=lambda obj: obj.Length.Value))

    def from_panel(self, body, target, normal, at):
        face = self.side(target, normal, at)
        before = {obj.Name for obj in self.doc.Objects}
        panel = ExtendCutTaskPanel([(target, (face,)), (body, ("",))])
        self.assertEqual((panel._messages, panel._error), ([], ""))
        self.assertTrue(panel.accept())
        (made,) = [obj for obj in self.doc.Objects if obj.Name not in before]
        return made

    def test_the_end_near_the_face_is_cut(self):
        """The other leg is nearer to the plane of the face, but far from the face."""
        body = self.make(self.sketch((line(300, 0, 60, 0), arc(60, -100, 100, 90, 270), line(60, -200, 320, -200))))
        target = self.make(
            self.sketch((line(350, -50, 350, 200), arc(450, 200, 100, 90, 180), line(450, 300, 600, 300)))
        )
        trim = self.cut(body, target, -X, -330)
        self.assertAlmostEqual(trim.Length.Value, body.Length.Value + 30, places=4)
        self.assertAlmostEqual(trim.Shape.distToShape(target.Shape)[0], 0, places=6)


if __name__ == "__main__":
    unittest.main()
