"""Drill Hole panel on bent pieces (curved profiles T7c: S9): the flat sides of their straights and of their bends. Where
its circles and its holes are is told against places worked out by hand, the holes on the solid."""

import itertools
import math
import unittest

import FreeCAD as App
import Part
from test_bent_bevels import SHARP
from test_bent_holes import ACROSS, BROKEN, CURVED, OTHER_RUNS, PAST, STEPS, BentHoleCase, X, Y, Z, on_bend
from test_drill_hole_panel import NO_FACE, MidpointFixture

QUARTER = 50 * math.pi  # Length of the bend of STEPS.
SNAPSHOT = [
    f"Reference{name}" for name in ("Name", "Point", "Normal", "Anchor", "Side", "Run", "Vertex", "Warning")
] + ["PathRuns"]
# Of the face of STEPS on its leg along X, on its bend and on its leg along Y: a point, and the places of its circles.
LEG = (30, 5, 20), {
    "corner": [(0, -20, 20), (0, 20, 20), (100, -20, 20), (100, 20, 20)],
    "along": [(50, -20, 20), (50, 20, 20)],
    "across": [(0, 0, 20), (100, 0, 20)],
    "center": [(50, 0, 20)],
}
BEND = on_bend(40, 95, 20), {
    "corner": [(100, -20, 20), (100, 20, 20), (220, 100, 20), (180, 100, 20)],
    "along": [on_bend(45, 120, 20), on_bend(45, 80, 20)],
    "across": [(100, 0, 20), (200, 100, 20)],
    "center": [on_bend(45, 100, 20)],
}
LAST = (205, 190, 20), {
    "corner": [(180, 100, 20), (220, 100, 20), (180, 300, 20), (220, 300, 20)],
    "along": [(180, 200, 20), (220, 200, 20)],
    "across": [(200, 100, 20), (200, 300, 20)],
    "center": [(200, 200, 20)],
}


def turned(length, radius=100):
    """The place in the wall of the top ``length`` mm along the bend, ``radius`` from its center."""
    return on_bend(math.degrees(length / 100), radius)


class BentPanelCase(MidpointFixture, BentHoleCase):
    vertex_at = BentHoleCase.vertex_at

    def marker(self, panel, point):
        """Name of the one circle at ``point``."""
        (name,) = (name for name, at in panel.reference_markers() if at.isEqual(App.Vector(*point), 1e-5))
        return name

    def assert_circles(self, panel, expected, move=(0, 0, 0)):
        for kind, points in expected.items():
            found = [
                at - App.Vector(*move) for name, at in panel.reference_markers() if panel.marker_kind(name) == kind
            ]
            self.assertEqual(len(found), len(points), (kind, found))
            for point in points:
                self.assertTrue(any(at.isEqual(App.Vector(*point), 1e-5) for at in found), (kind, point, found))

    def pick_face(self, panel, piece, point, way=Z):
        """A click on the flat face of ``piece`` at ``point``: the name of the face."""
        face = self.face_at(piece, point, way)
        self.click_at(piece, face, point)
        self.wait()
        self.assertEqual((panel.face, self.message(panel)), ((piece, face), ""))
        return face

    def pick_circle(self, panel, point):
        self.assertTrue(panel.pick_marker(self.marker(panel, point)))
        self.wait()
        self.assertTrue(panel.origin_marker().isEqual(App.Vector(*point), 1e-5), panel.origin_marker())

    def run_command(self, *items):
        self.close_dialog()
        return super().run_command(*items)

    def snapshot(self, hole):
        return {name: getattr(hole, name) for name in SNAPSHOT if hasattr(hole, name)}


class TestCircles(BentPanelCase):
    def test_nine_on_each_straight_and_on_the_bend(self):
        piece = self.bent(STEPS)
        panel = self.run_command()
        for on, circles in (LEG, BEND, LAST):
            with self.subTest(on=on):
                self.pick_face(panel, piece, on)
                self.assert_circles(panel, circles)
        self.pick_face(panel, piece, (40, -20, 5), -Y)
        self.assert_circles(panel, {"center": [(50, -20, 0)], "along": [(50, -20, 20), (50, -20, -20)]})

    def test_on_an_arc_with_offsets_at_its_ends(self):
        """The face ends where the piece does."""
        piece = self.bent([(300, 90, 0)])
        piece.OffsetA, piece.OffsetB = 300 * math.radians(10), 300 * math.radians(20)
        self.doc.recompute()

        def place(degrees, radius):
            angle = math.radians(degrees)
            return radius * math.sin(angle), 300 - radius * math.cos(angle), 20

        # End A is the last one of the route: the arc goes from -20 to 100 degrees, or from -10 to 110.
        first = -10 if any(v.Point.isEqual(App.Vector(*place(-10, 320)), 1e-5) for v in piece.Shape.Vertexes) else -20
        last, middle = first + 120, first + 60
        panel = self.run_command()
        self.pick_face(panel, piece, place(30, 305))
        self.assert_circles(
            panel,
            {
                "corner": [place(degrees, radius) for degrees in (first, last) for radius in (280, 320)],
                "along": [place(middle, 280), place(middle, 320)],
                "across": [place(first, 300), place(last, 300)],
                "center": [place(middle, 300)],
            },
        )

    def test_in_a_moved_container(self):
        piece, move = self.bent(STEPS), App.Vector(1000, 200, -30)
        part = self.doc.addObject("App::Part", "Part")
        part.addObjects([piece.AttachmentSupport[0][0], piece])
        part.Placement.Base = move
        self.doc.recompute()
        panel = self.run_command()
        near = App.Vector(*on_bend(80, 81, 20)) + move
        self.click_at(piece, self.face_at(piece, on_bend(45, z=20)), near)
        self.assert_circles(panel, BEND[1], move)
        self.assertEqual(panel.vertex, self.vertex_at(piece, (180, 100, 20)))

    def test_the_legs_of_a_u_are_told_apart(self):
        piece = self.bent([200, (30, 180, 0), 200])
        panel = self.run_command()
        for y in (0, 60):
            self.pick_face(panel, piece, (90, y, 20))
            self.assert_circles(
                panel, {"center": [(100, y, 20)], "corner": [(x, y + d, 20) for x in (0, 200) for d in (-20, 20)]}
            )

    def mitered(self, steps):
        return self.miter(self.bent(steps), self.bar(App.Vector(200, 300, 0), App.Vector(500, 300, 0), SHARP))

    def test_a_mitered_leg(self):
        """Its corners go past the end of the path on one side and stay short of it on the other."""
        piece, panel = self.mitered(STEPS), self.run_command()
        for on, center in (((201, 211, 20), (200, 210)), ((49, 1, 20), (50, 0))):
            self.pick_face(panel, piece, on)
            self.assertEqual(panel.form.vertex_label.text(), "Center of the face")
            self.assertTrue(panel.origin_marker().isEqual(App.Vector(*center, 20), 1e-5), panel.origin_marker())
            self.assert_holes(panel.obj, [(*center, 18.5)])

    def test_one_face_over_two_edges_in_line(self):
        """A miter leaves no vertex where they meet: the circles are those of the one clicked, up to there."""
        piece, panel = self.mitered([100, (100, 90, 0), 80, 120]), self.run_command()
        for on, center, circles in (
            (
                (201, 139, 20),
                (200, 140),
                {
                    "corner": [(180, 100, 20), (220, 100, 20)],
                    "along": [(180, 140, 20), (220, 140, 20)],
                    "across": [(200, 100, 20)],
                },
            ),
            (
                (199, 251, 20),
                (200, 250),
                {
                    "corner": [(180, 320, 20), (220, 280, 20)],
                    "along": [(180, 250, 20), (220, 230, 20)],
                    "across": [(200, 300, 20)],
                },
            ),
        ):
            with self.subTest(center=center):
                self.assertEqual(self.pick_face(panel, piece, on), self.face_at(piece, (200, 180, 20)))
                self.assert_circles(panel, {**circles, "center": [(*center, 20)]})
                self.assertTrue(panel.origin_marker().isEqual(App.Vector(*center, 20), 1e-5), panel.origin_marker())
                self.assert_holes(panel.obj, [(*center, 18.5)])
        self.pick_circle(panel, (180, 250, 20))
        self.assertTrue(panel.form.vertex_label.text().startswith("Middle of Edge"))


class TestHoles(BentPanelCase):
    def test_from_each_kind_of_circle(self):
        """One Undo step each, as deep as the wall."""
        piece = self.bent(STEPS)
        self.doc.clearUndos()
        for (on, _), circle, along, across, place in (
            (LEG, (0, -20, 20), 30, 8, (30, -12, 18.5)),
            (LEG, (50, 20, 20), 0, 20, (50, 0, 18.5)),
            (LAST, (200, 300, 20), 40, 0, (200, 260, 18.5)),
            (BEND, (100, -20, 20), 50, 9, turned(50, 111)),
            (BEND, (180, 100, 20), 50, 9, turned(QUARTER - 50, 89)),
            (BEND, on_bend(45, 120, 20), 0, 12, on_bend(45, 108)),
            (BEND, (200, 100, 20), 50, 0, turned(QUARTER - 50)),
            (BEND, on_bend(45, 100, 20), 10, 5, turned(QUARTER / 2 + 10, 95)),
        ):
            with self.subTest(circle=circle):
                before = self.names()
                panel = self.run_command()
                self.pick_face(panel, piece, on)
                self.pick_circle(panel, circle)
                self.set_values(panel, along, across, diameter=8)
                self.wait()
                self.assertEqual((self.message(panel), self.status(panel)), ("", "Preview updated"))
                self.assertAlmostEqual(panel.form.spin_depth.value(), 3)
                self.assertTrue(panel.accept())
                hole = self.preview(before)
                self.assertEqual(self.doc.UndoCount, 1)
                self.assert_holes(hole, [place])
                self.doc.undo()
                self.doc.clearUndos()
                self.assertEqual(self.names(), before)

    def test_a_pattern_along_and_across(self):
        piece, before = self.bent(STEPS), self.names()
        panel = self.run_command()
        self.pick_face(panel, piece, BEND[0])
        self.pick_circle(panel, on_bend(45, 100, 20))
        self.set_pattern(panel, False, along_backward=(1, 25), along_forward=(2, 30), across_forward=(1, 9))
        self.set_values(panel, 0, 0, diameter=6)
        self.wait()
        self.assertEqual(self.message(panel), "")
        self.assertTrue(panel.accept())
        hole = self.preview(before)
        # Across goes to a fixed side: that of the offset across in test_from_each_kind_of_circle.
        self.assert_holes(hole, [turned(QUARTER / 2 + along, 91) for along in (-25, 30, 60)])

    def test_preselected(self):
        piece, before = self.bent(STEPS), self.names()
        on, corner = on_bend(45, z=20), (100, -20, 20)
        face, vertex = self.face_at(piece, on), self.vertex_at(piece, corner)
        panel = self.run_command((piece, face), (piece, vertex))
        self.assertEqual((panel.face, panel.vertex, self.message(panel)), ((piece, face), vertex, ""))
        self.assert_circles(panel, BEND[1])
        self.set_values(panel, 50, 9)
        self.wait()
        self.assertTrue(panel.accept())
        self.assert_holes(self.preview(before), [turned(50, 111)])

    def test_over_another_hole(self):
        """On the one just applied, and a click on the preview stands for what it is made on."""
        piece, before = self.bent(STEPS), self.names()
        panel = self.run_command()
        self.pick_face(panel, piece, LEG[0])
        self.pick_circle(panel, (50, 0, 20))
        self.wait()
        self.assertTrue(panel.apply_and_continue())
        first = self.preview(before)
        self.pick_face(panel, first, BEND[0])
        self.pick_circle(panel, on_bend(45, 100, 20))
        second = panel.obj
        self.assert_holes(second, [on_bend(45)])
        self.click_at(second, self.face_at(second, LAST[0]), (199, 201, 20))
        self.wait()
        self.assertEqual(panel.face, (first, self.face_at(first, LAST[0])))
        self.assertTrue(panel.accept())
        self.assert_holes(first, [(50, 0, 18.5)])
        self.assert_holes(second, [(200, 200, 18.5)])
        self.assertEqual(second.baseObject[0], first)

    def test_past_the_end_of_its_run(self):
        """Shown, and OK keeps the panel open; back in it, OK makes the hole."""
        piece, before = self.bent(STEPS), self.names()
        for (on, _), length, place in ((LEG, 100, (90, 0, 18.5)), (BEND, 157, turned(147))):
            panel = self.run_command()
            self.pick_face(panel, piece, on)
            self.pick_circle(panel, (0, -20, 20) if length == 100 else (100, -20, 20))
            self.set_values(panel, length + 1, 20)
            self.wait()
            self.assertIn(PAST, self.message(panel))
            self.assertFalse(panel.accept())
            self.assertIn(PAST, self.message(panel))
            self.set_values(panel, length - 10, 20)
            self.wait()
            self.assertEqual(self.message(panel), "")
            self.assertTrue(panel.accept())
            hole = self.preview(before)
            self.assert_holes(hole, [place])
            self.doc.undo()


class TestRefused(BentPanelCase):
    def test_curved_faces_ends_and_the_rest(self):
        """Clicked and preselected: why, and nothing is made."""
        for steps in (STEPS, [(300, 90, 0)]):
            piece = self.bent(steps)
            name = next(f"Face{i}" for i, f in enumerate(piece.Shape.Faces, 1) if not isinstance(f.Surface, Part.Plane))
            end = self.face_at(piece, (0, -19, 0), -X)
            before = self.names()
            panel = self.run_command()
            for sub, message in (
                (name, CURVED.format(name, piece.Label)),
                (end, ACROSS.format(end, piece.Label)),
                ("Edge1", f"{piece.Label}: Edge1 is not a face"),
                ("", f"{piece.Label}: pick one of its faces"),
                ("Vertex1", "Click a face first, then one of its vertices."),
            ):
                with self.subTest(sub=sub, steps=steps):
                    self.click(piece, sub)
                    self.assertEqual((panel.face, self.message(panel)), (None, message))
                    self.assertEqual(panel.reference_markers(), [])
                    if sub != "Vertex1":
                        other = self.run_command((piece, sub))
                        self.assertEqual((other.face, self.message(other)), (None, message))
                        self.assertEqual(other.form.face_label.text(), NO_FACE)
                        panel = self.run_command()
            self.close_dialog()
            self.assertEqual(self.names(), before)

    def test_a_refused_pick_keeps_the_last_one(self):
        piece = self.bent(STEPS)
        panel = self.run_command()
        face = self.pick_face(panel, piece, LEG[0])
        vertex = panel.vertex
        end = self.face_at(piece, (0, -19, 0), -X)
        far = self.vertex_at(piece, (220, 100, 20))
        for sub, message in (
            (end, ACROSS.format(end, piece.Label)),
            (far, f"{piece.Label}: {far} is not a vertex of {face}"),
        ):
            self.click(piece, sub)
            self.assertEqual((panel.face, panel.vertex, self.message(panel)), ((piece, face), vertex, message))
        # One of both runs, clicked, is a corner of the face picked.
        self.click(piece, self.vertex_at(piece, (100, 20, 20)))
        self.assert_circles(panel, LEG[1])

    def test_a_piece_in_error(self):
        piece = self.bent(STEPS)
        hole = self.drill(piece, LEG[0], (0, -20, 20), 130, 20)
        self.assert_in_error(hole, PAST)
        panel = self.run_command((hole, "Face1"))
        self.assertEqual((panel.face, self.message(panel)), (None, BROKEN.format(hole.Label)))
        self.click(hole, "Face1")
        self.assertEqual((panel.face, self.message(panel)), (None, BROKEN.format(hole.Label)))


class TestEdit(BentPanelCase):
    def hole(self):
        hole = self.drill(self.bent(STEPS), BEND[0], (100, -20, 20), 50, 9)
        self.assert_holes(hole, [turned(50, 111)])
        self.doc.clearUndos()
        return hole

    def edit(self, hole, undo_mode=1):
        self.doc.UndoMode = 1
        self.close_dialog()
        self.doc.clearUndos()
        panel = super().edit(hole)
        self.addCleanup(setattr, self.doc, "UndoMode", 1)
        self.doc.UndoMode = undo_mode
        return panel

    def test_ok_keeps_another_run_in_one_undo_step(self):
        hole = self.hole()
        piece, panel = hole.baseObject[0], self.edit(hole)
        self.assert_circles(panel, BEND[1])
        self.assertTrue(panel.origin_marker().isEqual(App.Vector(100, -20, 20), 1e-5))
        self.pick_face(panel, piece, LAST[0])
        self.pick_circle(panel, (200, 200, 20))
        self.set_values(panel, 0, 0)
        self.wait()
        self.assert_holes(hole, [(200, 200, 18.5)])
        self.assertTrue(panel.accept())
        self.assertEqual(self.doc.UndoCount, 1)
        self.doc.undo()
        self.doc.recompute()
        self.assert_holes(hole, [turned(50, 111)])

    def test_cancel_puts_everything_back(self):
        for undo_mode in (1, 0):
            with self.subTest(undo_mode=undo_mode):
                hole = self.hole()
                piece, before = hole.baseObject[0], self.snapshot(hole)
                panel = self.edit(hole, undo_mode)
                self.set_values(panel, 10, 5)
                self.pick_face(panel, piece, LEG[0])
                self.assertNotEqual(self.snapshot(hole), before)
                self.assertTrue(panel.reject())
                self.assertEqual(self.snapshot(hole), before)
                self.assert_holes(hole, [turned(50, 111)])
                self.assertEqual(self.doc.UndoCount, 0)

    def test_the_same_reference_again_leaves_no_undo_step(self):
        hole = self.hole()
        before = self.snapshot(hole)
        panel = self.edit(hole)
        self.pick_circle(panel, (100, -20, 20))
        self.assertEqual(self.snapshot(hole), before)
        self.assertTrue(panel.accept())
        self.assertEqual((self.snapshot(hole), self.doc.UndoCount), (before, 0))
        self.assert_holes(hole, [turned(50, 111)])

    def test_the_run_is_gone_and_the_same_names_are_picked_again(self):
        """The hole takes its reference again from any of the three picks; Cancel leaves it as it was, in error."""
        picks = {
            "face": lambda panel, piece, face, vertex: self.click(piece, face),
            "vertex": lambda panel, piece, face, vertex: self.click(piece, vertex),
            "circle": lambda panel, piece, face, vertex: panel.pick_marker(vertex),
        }
        for (name, pick), undo_mode in itertools.product(picks.items(), (1, 0)):
            with self.subTest(pick=name, undo_mode=undo_mode):
                hole = self.hole()
                hole.PathRuns = "bend straight"
                self.doc.recompute()
                self.assert_in_error(hole, OTHER_RUNS.format(hole.baseObject[0].Label))
                before = self.snapshot(hole)
                names = hole.baseObject[0], hole.baseObject[1][0], hole.ReferenceVertex
                panel = self.edit(hole, undo_mode)
                pick(panel, *names)
                self.wait()
                self.assertEqual(self.message(panel), "")
                self.assert_holes(hole, [turned(50, 111)])
                self.assertTrue(panel.reject())
                self.assertEqual(self.snapshot(hole), before)
                self.assert_in_error(hole, OTHER_RUNS.format(hole.baseObject[0].Label))
                panel = self.edit(hole)
                pick(panel, *names)
                self.wait()
                self.assertTrue(panel.accept())
                self.assertEqual(self.doc.UndoCount, 1)
                self.assert_holes(hole, [turned(50, 111)])

    def test_the_run_is_gone_as_the_piece_is_straight_now(self):
        """The error is shown; the names the hole already has, picked again on the bar, are a new reference."""
        piece = self.bent(STEPS)
        hole = self.drill(piece, LEG[0], (0, -20, 20), 30, 20)
        self.move(piece, [400])
        self.assert_in_error(hole, OTHER_RUNS.format(hole.baseObject[0].Label))
        face, vertex = self.face_at(piece, (200, 0, 20)), self.vertex_at(piece, (400, -20, 20))
        for same in (False, True):
            with self.subTest(same=same):
                if same:
                    hole.baseObject, hole.ReferenceVertex = (piece, [face]), vertex
                    hole.ReferenceName, hole.PathRuns = f"{face}/{vertex}", "straight bend"
                    self.doc.recompute()
                    self.assert_in_error(hole, OTHER_RUNS.format(hole.baseObject[0].Label))
                panel = self.edit(hole)
                panel.form.spin_diameter.setValue(8 if same else 9)
                self.wait()
                self.assertIn(OTHER_RUNS.format(piece.Label), self.message(panel))
                self.assertFalse(panel.accept())
                self.click(piece, face)
                self.click(piece, vertex)
                self.wait()
                self.assertEqual(self.message(panel), "")
                self.assertTrue(panel.accept())
                self.assert_holes(hole, [(370, 0, 18.5)])

    def test_a_straight_bar_that_was_never_bent_is_as_before(self):
        """The same corner picked again changes nothing: the hole keeps its reference, and there is no Undo step."""
        bar = self.straight(400)
        hole = self.drill(bar, (200, 0, 20), (0, -20, 20), 30, 20)
        before = self.snapshot(hole)
        self.doc.clearUndos()
        panel = self.edit(hole)
        calls = self.count_recomputes(panel)
        self.click(bar, hole.ReferenceVertex)
        self.wait()
        self.assertEqual((calls.calls, self.status(panel)), (0, "Preview updated"))
        self.assertTrue(panel.accept())
        self.assertEqual((self.snapshot(hole), self.doc.UndoCount), (before, 0))
        self.assertNotIn("ReferenceRun", before)


if __name__ == "__main__":
    unittest.main()
