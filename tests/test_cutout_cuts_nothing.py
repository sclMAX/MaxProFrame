"""A Cutout / Hole of a straight piece that cuts nothing, or some copies of whose pattern cut nothing, stays Valid with the
shape it had and warns (curved profiles T7, L-T7.27). What is cut is measured on the solid."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtWidgets
from test_bent_bevels import SHARP
from test_bent_cutouts import NOTHING, BentCutoutCase, mark
from test_bent_holes import STEPS, X, Y
from test_cutout_pattern_panel import PAST_THE_FACE, PatternPanelFixture
from test_drill_hole_cuts_nothing import START, TOP, NothingCase
from test_miter_finger_interlock import MiterFingersFixture

from freecad.maxproframe import extruded_cutout
from freecad.maxproframe._utils import is_extrudedcutout
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.extruded_cutout import idle_tools

SOME = "Cutouts that cut nothing of {}: {} of {}. Along the profile from the sketch: {} mm."
MORE = "Cutouts that cut nothing of {}: {} of {}. Along the profile from the sketch: {} mm, and {} more."
NONE = "Cutout / Hole: none of the {} cutouts cuts anything of {}: check the sketch and the pattern."
PROPERTY = "CutoutWarning"
# What a mark takes off a wall of 3 mm.
PLUG = 96 * 3


def warning(cutout):
    return getattr(cutout, PROPERTY, "")


class CutoutCase(BentCutoutCase, NothingCase):
    def on_top(self, piece, *outlines, **values):
        return self.make_cutout(piece, (5, 0, 20), self.drawn(*outlines), **values)

    def shift(self, cutout, x=0, y=0):
        cutout.Sketch.Placement.Base += App.Vector(x, y, 0)
        self.doc.recompute()

    def data(self, cutout):
        shape = cutout.Shape
        points = [tuple(round(value, 6) for value in vertex.Point) for vertex in shape.Vertexes]
        return points, [round(face.Area, 6) for face in shape.Faces], cutout.Length.Value, cutout.CuttingAngleA

    def assert_warns(self, cutout, text, volume=0):
        """Valid, taking ``volume`` off its piece, with the warning ``text``; uncut, with all that the piece has."""
        self.assert_takes(cutout, volume, 2)
        self.assertEqual(warning(cutout), text)
        if not volume:
            self.assertEqual(self.data(cutout), self.data(cutout.baseObject[0]))

    def reopened(self):
        folder = tempfile.mkdtemp(prefix="cutouts_nothing_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "cutouts.FCStd")
        self.doc.saveCopy(path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        return doc


class TestOneSketch(CutoutCase):
    def test_a_trim_that_shortens_the_piece(self):
        """The sketch stays where it is, past the new end; it cuts again once the piece is as long as before."""
        bar = self.straight(300)
        wall = self.doc.addObject("Part::Feature", "Wall")
        wall.Shape = Part.makePlane(300, 300, App.Vector(0, -150, 150), X)
        wall.Placement.Base.x = 285
        trim = make_extend_cut_profile(bar, (wall, "Face1"))
        self.doc.recompute()
        cutout = self.on_top(trim, mark(275, 0, size=0.5))
        self.assert_cut(cutout, [mark(275, 0, size=0.5)])
        self.assertEqual(warning(cutout), "")
        for x in (260, 265):
            wall.Placement.Base.x = x
            self.doc.recompute()
            self.assertAlmostEqual(trim.Shape.BoundBox.XMax, x, 5)
            self.assert_warns(cutout, NOTHING.format(trim.Label))
        wall.Placement.Base.x = 285
        self.doc.recompute()
        self.assert_cut(cutout, [mark(275, 0, size=0.5)])
        self.assertEqual(warning(cutout), "")

    def test_a_shorter_profile(self):
        """An offset of its end takes the piece away from under the sketch, and gives it back."""
        bar = self.straight(300)
        cutout = self.on_top(bar, mark(50, 0))
        for offset, text in ((-100, NOTHING.format(bar.Label)), (0, "")):
            bar.OffsetB = offset
            self.doc.recompute()
            self.assertAlmostEqual(bar.Shape.BoundBox.XMin, -offset, 5)
            self.assert_warns(cutout, text, 0 if text else PLUG)

    def test_off_the_piece_whatever_the_depth(self):
        """Past the end and off the width; the same text is not lost as the depth changes."""
        bar = self.straight(300)
        for depth in ("One wall", "Through All", "Distance"):
            cutout = self.on_top(bar, mark(150, 0), CutType=depth)
            for x, y in ((200, 0), (0, 50)):
                with self.subTest(depth=depth, x=x, y=y):
                    self.shift(cutout, x, y)
                    self.assert_warns(cutout, NOTHING.format(bar.Label))
                    self.shift(cutout, -x, -y)
                    self.assertGreater(bar.Shape.Volume - cutout.Shape.Volume, PLUG - 1)
                    self.assertEqual(warning(cutout), "")

    def test_inside_an_older_cutout(self):
        older = self.on_top(self.straight(300), mark(150, 0, size=2))
        cutout = self.on_top(older, mark(150, 0))
        self.assert_warns(cutout, NOTHING.format(older.Label))
        cutout.CutType = "Through All"  # The far wall is still there.
        self.doc.recompute()
        self.assert_warns(cutout, "", PLUG)

    def test_nothing_drawn_yet(self):
        """An empty sketch, one that is not closed, and none at all: as before, without a word."""
        bar = self.straight(300)
        empty = self.doc.addObject("Sketcher::SketchObject", "Empty")
        opened = self.doc.addObject("Sketcher::SketchObject", "Open")
        opened.addGeometry(Part.LineSegment(App.Vector(500, 0, 0), App.Vector(510, 0, 0)))
        for sketch in (empty, opened):
            for count in (0, 2):
                with self.subTest(sketch=sketch.Name, count=count):
                    cutout = self.pattern(self.make_cutout(bar, TOP, sketch), forward=(count, 50))
                    self.assert_warns(cutout, "")

    def test_what_cuts_something(self):
        """One outline of two, and a sliver."""
        bar = self.straight(300)
        for depth in ("One wall", "Through All"):
            with self.subTest(depth=depth):
                cutout = self.on_top(bar, mark(150, 0), mark(500, 0), CutType=depth)
                self.assert_warns(cutout, "", PLUG * (1 if depth == "One wall" else 2))
        sliver = self.on_top(bar, mark(305.9, 0), CutType="Through All")
        self.assertLess(0, bar.Shape.Volume - sliver.Shape.Volume)
        self.assertLess(bar.Shape.Volume - sliver.Shape.Volume, 10)
        self.assertEqual((sliver.getStatusString(), warning(sliver)), ("Valid", ""))

    def test_a_small_one_in_a_large_piece(self):
        """What it takes off is less than the rounding of the volume of the piece: told on the cutout itself."""
        bar = self.straight(12000, {"family": "Flat Sections", "dims": {"width": 100.0, "height": 100.0}})
        box = bar.Shape.BoundBox
        on = 6000, box.Center.y, box.ZMax
        sketch = self.drawn(mark(*on[:2], z=on[2], size=0.05))
        cutout = self.make_cutout(bar, on, sketch, CutType="Distance", ExtrusionLength=0.1)
        self.assertEqual((cutout.getStatusString(), warning(cutout)), ("Valid", ""))
        self.assertEqual(len(cutout.Shape.Faces), len(bar.Shape.Faces) + 5)

    def test_undo(self):
        bar = self.straight(300)
        cutout = self.on_top(bar, mark(150, 0))
        self.doc.UndoMode = 1
        self.doc.openTransaction("Off")
        self.shift(cutout, x=200)
        self.doc.commitTransaction()
        self.assert_warns(cutout, NOTHING.format(bar.Label))
        self.doc.undo()
        self.assertEqual(warning(cutout), "")
        self.doc.recompute()
        self.assert_cut(cutout, [mark(150, 0)])
        self.assertEqual(warning(cutout), "")

    def test_the_report_view_gets_it_once_per_change(self):
        bar = self.straight(300)
        cutout = self.on_top(bar, mark(150, 0))
        nothing, some = NOTHING.format(bar.Label), SOME.format(bar.Label, 1, 2, "0")
        lines = []
        with mock.patch.object(App.Console, "PrintWarning", side_effect=lines.append):
            for x, backward, printed, text in (
                (200, 0, [nothing], nothing),
                (0, 0, [], nothing),
                (0, 1, [some], some),
                (-200, 1, [], ""),
                (200, 0, [nothing], nothing),
            ):
                with self.subTest(x=x, backward=backward):
                    lines.clear()
                    cutout.touch()
                    cutout.AlongBackwardCount, cutout.AlongBackwardPitch = backward, 100
                    self.shift(cutout, x)
                    self.assertEqual(lines, [f"{cutout.Label}: {line}\n" for line in printed])
                    self.assertEqual(warning(cutout), text)


class TestPattern(CutoutCase):
    def test_some_of_them(self):
        """How many and where, along the profile from the sketch, toward the end of its path; until all of them cut."""
        bar = self.straight(300)
        older = self.on_top(bar, mark(150, 0, size=2))
        for name, base, x, backward, forward, cuts, values in (
            ("end", bar, 150, (0, 50), (3, 60), 3, (1, 4, "180")),
            ("start", bar, 34, (2, 40.5), (0, 50), 1, (2, 3, "-81, -40.5")),
            ("both ends", bar, 150, (3, 60), (3, 70), 5, (2, 7, "-180, 210")),
            ("the sketch", bar, 350, (2, 100), (0, 50), 2, (1, 3, "0")),
            ("older", older, 100, (0, 50), (2, 50), 2, (1, 3, "50")),
        ):
            with self.subTest(name):
                cutout = self.on_top(base, mark(x, 0))
                self.pattern(cutout, backward, forward)
                self.assert_warns(cutout, SOME.format(base.Label, *values), cuts * PLUG)
                self.pattern(cutout, (1, 100) if x == 350 else (0, 50))
                if x != 350:
                    self.assert_warns(cutout, "", PLUG)

    def test_more_than_three(self):
        bar = self.straight(300)
        cutout = self.pattern(self.on_top(bar, mark(150, 0)), forward=(7, 60))
        self.assert_warns(cutout, MORE.format(bar.Label, 5, 8, "180, 240, 300", 2), 3 * PLUG)

    def test_none_of_them(self):
        bar = self.straight(300)
        for depth in ("One wall", "Through All"):
            with self.subTest(depth=depth):
                cutout = self.on_top(bar, mark(350, 0), CutType=depth)
                self.assert_warns(self.pattern(cutout, forward=(2, 50)), NONE.format(3, bar.Label))
                self.assert_warns(self.pattern(cutout), NOTHING.format(bar.Label))

    def test_what_cuts_something(self):
        """A copy with an outline that misses, and copies over each other: none of them is told."""
        bar = self.straight(300)
        two = self.on_top(bar, mark(150, 0), mark(250, 0))
        self.assert_warns(self.pattern(two, forward=(1, 80)), "", 3 * PLUG)
        same = self.on_top(bar, mark(150, 0))
        self.assert_warns(self.pattern(same, forward=(2, 0)), "", PLUG)
        self.pattern(same, forward=(3, 2))
        self.assertGreater(bar.Shape.Volume - same.Shape.Volume, PLUG)
        self.assertEqual(warning(same), "")

    def test_a_check_that_fails_leaves_the_cut_as_it_is(self):
        """What only looks for the warning never puts the cutout in error nor takes its shape away."""
        cutout = self.on_top(self.straight(300), mark(20, 0))
        with mock.patch.object(extruded_cutout, "idle_tools", side_effect=Part.OCCError("no result")):
            self.pattern(cutout, forward=(2, 40))
        self.assert_warns(cutout, "", 3 * PLUG)

    def test_the_booleans_it_takes(self):
        """None more for one that cuts without a pattern."""
        bar = self.straight(300)
        with mock.patch.object(extruded_cutout, "idle_tools", wraps=extruded_cutout.idle_tools) as idle:
            cutout = self.on_top(bar, mark(150, 0))
            idle.assert_not_called()
            self.pattern(cutout, forward=(1, 50))
            idle.assert_called_once()


class TestSaved(CutoutCase):
    def test_reopened(self):
        """Kept, and not told again by a recompute."""
        bar = self.straight(300)
        cutout = self.pattern(self.on_top(bar, mark(150, 0)), forward=(3, 60))
        text = SOME.format(bar.Label, 1, 4, "180")
        self.assertEqual(warning(cutout), text)
        doc = self.reopened()
        opened = doc.getObject(cutout.Name)
        self.assertEqual(warning(opened), text)
        opened.touch()
        with mock.patch.object(App.Console, "PrintWarning") as printed:
            doc.recompute()
        printed.assert_not_called()
        self.assert_warns(opened, text, 3 * PLUG)

    def test_a_document_saved_before(self):
        """It has no warning property: it opens without a change to save and nothing touched, and recomputed only what cuts
        nothing warns, all with the shape they had."""
        bar = self.straight(300)
        fine, off = self.on_top(bar, mark(150, 0)), self.on_top(bar, mark(350, 0))
        row = self.pattern(self.on_top(bar, mark(150, 0)), forward=(3, 60))
        before = [self.data(cutout) for cutout in (fine, off, row)]
        for cutout in (fine, off, row):
            if hasattr(cutout, PROPERTY):
                cutout.removeProperty(PROPERTY)
                cutout.purgeTouched()
        doc = self.reopened()
        for _ in range(5):
            QtWidgets.QApplication.processEvents()
        cutouts = [doc.getObject(cutout.Name) for cutout in (fine, off, row)]
        self.assertFalse(Gui.getDocument(doc.Name).Modified)
        self.assertEqual([obj.Name for obj in doc.Objects if "Touched" in obj.State], [])
        self.assertEqual([getattr(cutout, PROPERTY, None) for cutout in cutouts], [""] * 3)
        for cutout in cutouts:
            cutout.touch()
        doc.recompute()
        self.assertEqual([obj.Name for obj in doc.Objects if "Touched" in obj.State], [])
        self.assertEqual([self.data(cutout) for cutout in cutouts], before)
        texts = "", NOTHING.format(bar.Label), SOME.format(bar.Label, 1, 4, "180")
        self.assertEqual([(it.getStatusString(), warning(it)) for it in cutouts], [("Valid", text) for text in texts])


class TestOthers(CutoutCase):
    def test_a_bent_piece_keeps_its_error(self):
        piece = self.bent(STEPS)
        cutout = self.make_cutout(piece, (50, 0, 20), self.drawn(mark(50, 0)))
        shape = cutout.Shape.Volume
        self.shift(cutout, y=-100)
        self.assert_in_error(cutout, NOTHING.format(piece.Label))
        self.assertEqual((warning(cutout), cutout.Shape.Volume), ("", shape))
        self.shift(cutout, y=100)
        self.assert_cut(cutout, [mark(50, 0)])

    def test_the_property(self):
        """Read-only on a cutout, and not on a drill hole, which has its own."""
        bar = self.straight(300)
        cutout, hole = self.on_top(bar, mark(150, 0)), self.drill(bar, TOP, START, 50, 20)
        self.assertIn("ReadOnly", cutout.getEditorMode(PROPERTY))
        self.assertNotIn(PROPERTY, hole.PropertiesList)

    def test_an_error_takes_the_warning_away(self):
        """As in a drill hole: what it said may not be so any more."""
        bar = self.straight(300)
        cutout = self.on_top(bar, mark(350, 0))
        self.assert_warns(cutout, NOTHING.format(bar.Label))
        self.pattern(cutout, forward=(1000, 1))
        self.assertIn("at most 1000", cutout.getStatusString())
        self.assertEqual(warning(cutout), "")


class TestInterlock(MiterFingersFixture):
    def test_tabs_slots_and_fingers_have_no_warning(self):
        self.square_t()
        self.fingers()
        pieces = [obj for obj in self.doc.Objects if is_extrudedcutout(obj)]
        self.assertGreaterEqual(len(pieces), 4)
        self.assertFalse([piece.Name for piece in pieces if PROPERTY in piece.PropertiesList])


class TestPanel(PatternPanelFixture):
    """The top of a tube of 50 x 50 from x = -50 to 350, with a circle of 5 mm of radius at x = 150."""

    def shown(self, panel):
        self.events()
        widgets = QtWidgets.QApplication.topLevelWidgets()
        self.assertFalse([box for box in widgets if isinstance(box, QtWidgets.QMessageBox) and box.isVisible()])
        return self.warning(panel)

    def test_a_pattern(self):
        """Shown as it changes, after the one of the face; OK makes it, in one Undo step."""
        body, cutout, panel = self.new_panel()
        self.assertEqual(self.shown(panel), "")
        self.doc.clearUndos()
        some = SOME.format(body.Label, 1, 5, "240")
        for count, text in ((1, ""), (4, f"{PAST_THE_FACE}\n{some}"), (2, ""), (4, f"{PAST_THE_FACE}\n{some}")):
            with self.subTest(count=count):
                self.set_pattern(panel, forward=(count, 60.0))
                self.assertEqual(self.shown(panel), text)
        self.assertTrue(panel.accept())
        self.assertEqual((cutout.getStatusString(), warning(cutout)), ("Valid", some))
        self.assertEqual(self.cut(body, cutout), 4)
        panel = self.edit_cutout(cutout)
        self.assertEqual(self.shown(panel), f"{PAST_THE_FACE}\n{some}")
        self.set_pattern(panel, forward=(2, 60.0))
        self.assertEqual((self.shown(panel), warning(cutout)), ("", ""))
        self.assertTrue(panel.reject())
        self.assertEqual(warning(cutout), some)

    def test_past_the_end_of_the_face_and_still_cutting(self):
        """Half over the end: only the warning of the face, as before."""
        body, cutout, panel = self.new_panel()
        self.set_pattern(panel, forward=(2, 100.0))
        self.assertEqual((self.shown(panel), warning(cutout)), (PAST_THE_FACE, ""))
        self.assertEqual(self.cut(body, cutout), 2.5)

    def test_one_sketch(self):
        """It says so as it opens, and OK leaves it there."""
        body, cutout, panel = self.new_panel()
        self.assertTrue(panel.accept())
        cutout.Sketch.AttachmentOffset.Base += App.Vector(400, 400, 0)
        self.doc.recompute()
        panel = self.edit_cutout(cutout)
        self.assertEqual(self.shown(panel), NOTHING.format(body.Label))
        self.assertTrue(panel.accept())
        self.assertEqual((cutout.getStatusString(), warning(cutout)), ("Valid", NOTHING.format(body.Label)))


class TestIdleTools(unittest.TestCase):
    """What the warning, and the error of drill holes, are told from: a tool that cuts is never named."""

    @staticmethod
    def disks(places, depth, top=3):
        """A tool of 50 mm of diameter down from ``top`` at each (x, y) of ``places``."""
        return [Part.makeCylinder(25, depth, App.Vector(x, y, top), App.Vector(0, 0, -1)) for x, y in places]

    def test_tools_that_overlap_over_older_cuts(self):
        """The boolean of all of them leaves two that cut whole, 77.5 and 127.5."""
        plate = Part.makeBox(300, 50, 3, App.Vector(0, -25, 0))
        for older in self.disks(((102, 25), (127, 25)), 0.5):
            plate = plate.cut(older)
        places = [27.5 + offset for offset in (-40, -20, 0, 50, 100, 150, 200, 250, 300, 350, 400)]
        tools = self.disks([(x, 0) for x in places], 1000)
        self.assertEqual([places[index] for index in idle_tools(plate, tools)], [327.5, 377.5, 427.5])

    def test_a_tool_that_crosses_itself_is_not_judged(self):
        plate = Part.makeBox(300, 50, 3, App.Vector(0, -25, 0))
        corners = ((90, -10), (110, 10), (110, -10), (90, 10), (90, -10))
        crossed = Part.Face(Part.makePolygon([App.Vector(x, y, 3) for x, y in corners])).extrude(App.Vector(0, 0, -3))
        away = Part.makeBox(5, 5, 5, App.Vector(400, 0, 0))
        self.assertFalse(crossed.isValid())
        self.assertEqual(idle_tools(plate, [crossed, away]), [1])
        # Nor any over the piece one is.
        inside = Part.makeBox(1, 1, 1, App.Vector(91, 0, 1))
        self.assertEqual(idle_tools(crossed, [inside, away]), [1])


if __name__ == "__main__":
    unittest.main()
