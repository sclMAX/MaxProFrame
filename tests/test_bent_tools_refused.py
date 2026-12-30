"""Tools that follow one straight axis on a profile bent over one arc (curved profiles T4b: S7, S8, S9).

They refuse it as they refuse a bent piece over several edges, until T5, T6 and T7 bring them back. Drill Hole and
Cutout / Hole take its flat sides (test_bent_holes.py, test_bent_holes_panel.py, test_bent_cutouts.py) and refuse the
rest with their own reasons. What is right on an arc as it is stays: a cutout straight into a flat face, a pattern by
count and pitch, and every tool on the straight pieces of a welded path.
"""

import math
import unittest

import FreeCAD as App
import Part
from test_bent_holes import ACROSS, CURVED
from test_profile_chain import BEND, REASON, REFUSED, TUBE, ChainCase, arc, line

from freecad.maxproframe import (
    create_drill_hole_tool,
    create_end_miter_tool,
    create_extend_cut_tool,
    create_extruded_cutout_tool,
    create_interlock_tool,
    create_notch_tool,
    drill_hole,
    folded_chain,
    miter_finger_interlock,
    profile_factory,
    profile_pattern,
    tab_interlock,
)
from freecad.maxproframe._utils import recompute_frame_objects
from freecad.maxproframe.describe import describe
from freecad.maxproframe.unfolded_geometry import CornerSettings, check_settings

X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
RADIUS = 300
RAIL = {"family": "Square Hollow", "size": "60x3.0"}


class BentToolCase(ChainCase):
    """``bent``: a tube on a quarter turn of radius 300 about the origin, from (300, 0) to (0, 300)."""

    def setUp(self):
        super().setUp()
        self.curve = arc(0, 0, RADIUS, 0, 90)

    def bar(self, *ends, section=TUBE):
        return self.make(self.sketch((line(*ends),)), section)

    def bent_bar(self):
        bent = self.make(self.sketch((self.curve,)))
        self.message = f"{bent.Label} {REFUSED}"
        return bent

    def bend(self, profile, curve):
        """Move ``profile`` to a sketch of ``curve``, without a recompute."""
        path = self.sketch((curve,))
        profile.Target = (path, ["Edge1"])
        profile.AttachmentSupport = [(path, "Edge1")]
        self.message = f"{profile.Label} {REFUSED}"

    def face(self, piece, way, at):
        """Name of the flat outer face of ``piece`` looking along ``way`` with its center ``at`` along it."""
        return next(
            f"Face{index}"
            for index, face in enumerate(piece.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane)
            and (face.normalAt(0, 0) - way).Length < 1e-6
            and abs(face.CenterOfMass.dot(way) - at) < 1e-4
        )

    def top(self, piece):
        return self.face(piece, Z, 20)

    def vertex(self, piece, face):
        corner = piece.Shape.getElement(face).Vertexes[0]
        return next(f"Vertex{index}" for index, item in enumerate(piece.Shape.Vertexes, 1) if item.isSame(corner))

    def square(self, x, y, z=20):
        """A sketch of a 10 x 10 square around (x, y), level at ``z``."""
        corners = [(x - 5, y - 5), (x + 5, y - 5), (x + 5, y + 5), (x - 5, y + 5)]
        sketch = self.sketch([line(*start, *end) for start, end in zip(corners, corners[1:] + corners[:1])])
        sketch.Placement.Base.z = z
        self.doc.recompute()
        return sketch

    def cutout(self, piece, face, sketch, cut_type="One wall"):
        cutout = create_extruded_cutout_tool.make_extruded_cutout(sketch, (piece, [face]))
        cutout.CutType, cutout.ExtrusionLength = cut_type, 10.0
        self.doc.recompute()
        return cutout

    def assert_refused(self, call, message=None):
        before = [obj.Name for obj in self.doc.Objects]
        with self.assertRaises(ValueError) as caught:
            call()
        self.assertEqual(str(caught.exception), message or self.message)
        self.assertEqual([obj.Name for obj in self.doc.Objects], before)

    def assert_in_error(self, obj):
        self.assertIn("Invalid", obj.State)
        self.assertIn(self.message, obj.getStatusString())

    def assert_valid(self, obj):
        self.assertEqual(obj.getStatusString(), "Valid")
        self.assertTrue(obj.Shape.isValid())


class TestNothingIsMade(BentToolCase):
    def setUp(self):
        super().setUp()
        self.bent = self.bent_bar()
        self.post = self.bar(150, 0, 150, 500)

    def test_trims(self):
        """As the piece to trim and as what it is trimmed against, whole or by a face, itself or a Link to it."""
        link = self.doc.addObject("App::Link", "Copy")
        link.LinkedObject = self.bent
        self.doc.recompute()
        miter, extend = create_end_miter_tool.make_end_miter_profile, create_extend_cut_tool.make_extend_cut_profile
        notch, top = create_notch_tool.make_notch_profile, self.top(self.bent)
        side = self.face(self.post, X, 170)
        calls = {
            "miter body": lambda: miter(self.bent, [self.post]),
            "miter boundary": lambda: miter(self.post, [self.bent]),
            "miter boundary face": lambda: miter(self.post, [(self.bent, "")]),
            "miter boundary link": lambda: miter(self.post, [link]),
            "extend body": lambda: extend(self.bent, (self.post, side)),
            "extend target": lambda: extend(self.post, (self.bent, ())),
            "extend target face": lambda: extend(self.post, (self.bent, top)),
            "extend target link": lambda: extend(self.post, (link, top)),
            "notch body": lambda: notch(self.bent, self.post),
            "notch target": lambda: notch(self.post, self.bent),
            "notch target with a gap": lambda: notch(self.post, self.bent, 2.0),
            "notch target link": lambda: notch(self.post, link),
        }
        for name, call in calls.items():
            with self.subTest(name):
                self.assert_refused(call)

    def test_cutouts_and_interlocks(self):
        top, rail = self.top(self.bent), self.bar(330, -200, 330, 200, section=RAIL)
        curved = next(
            f"Face{index}"
            for index, face in enumerate(self.bent.Shape.Faces, 1)
            if not isinstance(face.Surface, Part.Plane)
        )
        tabs, side = tab_interlock.make_tab_interlock, self.face(rail, -X, -300)
        fingers = miter_finger_interlock.make_miter_fingers
        calls = {
            "tabs crossbar": lambda: tabs(self.bent, top, rail, side),
            "tabs rail": lambda: tabs(self.post, self.top(self.post), self.bent, top),
            "tabs rail, curved face": lambda: tabs(self.post, self.top(self.post), self.bent, curved),
            "fingers first": lambda: fingers((self.bent, top), (self.post, self.top(self.post))),
            "fingers second": lambda: fingers((self.post, self.top(self.post)), (self.bent, curved)),
        }
        for name, call in calls.items():
            with self.subTest(name):
                self.assert_refused(call)
        reason = CURVED.format(curved, self.bent.Label)
        self.assert_refused(lambda: create_extruded_cutout_tool.make_extruded_cutout(None, (self.bent, curved)), reason)
        self.assert_refused(lambda: create_extruded_cutout_tool.make_cutout_sketch(self.bent, curved), reason)

    def test_a_folded_bar_says_why_in_its_own_words(self):
        """An arc alone has no straight run to fold at (test_folded_bent.py)."""
        reason = f"{self.bent.Label} needs at least 20 mm of straight between its fold and its bend: it has 0 mm."
        chain = folded_chain.build_chain([self.bent, self.bar(300, 0, 0, 0)])
        self.assert_refused(lambda: check_settings(chain, CornerSettings(outer_radius=6)), reason)

    def test_before_its_first_recompute_and_without_its_path(self):
        (new,) = profile_factory.make_profile([(self.sketch((self.curve,)), [])], **TUBE)
        self.assert_refused(lambda: create_notch_tool.make_notch_profile(self.post, new), f"{new.Label} {REFUSED}")
        self.doc.removeObject(self.bent.Target[0].Name)
        self.assert_refused(lambda: create_notch_tool.make_notch_profile(self.post, self.bent))

    def test_the_panels_say_it(self):
        top = self.top(self.bent)
        for panel in (create_extend_cut_tool.ExtendCutTaskPanel(), create_notch_tool.NotchTaskPanel()):
            self.addCleanup(panel.reject)
            self.assertEqual(panel._add_profile(self.bent), [self.message])
            self.assertEqual(panel._set_target(self.bent, (top,)), [self.message])
            self.assertEqual((panel.profiles, panel.target), ([], None))
        miter = create_end_miter_tool.EndMiterTaskPanel()
        self.addCleanup(miter.reject)
        miter.members = [self.bent, self.bar(300, 0, 0, 0)]
        usable, joints, _, errors = miter.analysis()
        self.assertEqual((usable, joints, errors), (miter.members[1:], [], [self.message]))
        drill = create_drill_hole_tool.DrillHoleTaskPanel()
        self.addCleanup(drill.reject)
        self.assertEqual(drill._pick(self.bent, top), (True, []))
        self.assertEqual(drill.face, (self.bent, top))
        interlock = create_interlock_tool.InterlockTaskPanel()
        self.addCleanup(interlock.reject)
        for piece in (self.bent, self.post):
            sub = self.top(piece)
            interlock._pick(piece, sub, piece.Shape.getElement(sub).CenterOfMass)
        self.assertEqual((interlock._refusal, interlock.obj), (self.message, None))


class TestStraightThatIsBentLater(BentToolCase):
    """Made on a straight bar whose path becomes an arc: in error, never a wrong piece reported Valid."""

    def test_trims_and_holes(self):
        bar, along = self.bar(300, 0, 300, 400), self.bar(300, 0, 0, 0)
        cross = self.bar(200, 150, 500, 150)
        top = self.top(bar)
        pieces = {
            "miter body": create_end_miter_tool.make_end_miter_profile(bar, [along]),
            "miter boundary": create_end_miter_tool.make_end_miter_profile(along, [bar]),
            "extend body": create_extend_cut_tool.make_extend_cut_profile(bar, (cross, self.face(cross, -Y, -130))),
            "extend target": create_extend_cut_tool.make_extend_cut_profile(cross, (bar, self.face(bar, X, 320))),
            "notch body": create_notch_tool.make_notch_profile(bar, cross),
            "notch target": create_notch_tool.make_notch_profile(cross, bar),
        }
        # Drill Hole follows the arc: at a corner of the top, and across it to its middle.
        hole = drill_hole.make_drill_hole((bar, top), self.vertex(bar, top))
        hole.OffsetAlong, hole.CenterAcross = 60, True
        self.doc.recompute()
        for obj in (*pieces.values(), hole):
            self.assert_valid(obj)
        over = self.cutout(pieces["extend body"], self.top(pieces["extend body"]), self.square(300, 300))
        self.assert_valid(over)
        pieces_and_hole = {**pieces, "hole": hole}
        volumes = {name: obj.Shape.Volume for name, obj in pieces_and_hole.items()}
        straight = bar.Target[0]
        self.bend(bar, self.curve)
        self.doc.recompute()
        self.assert_valid(bar)
        for name, obj in pieces.items():
            with self.subTest(name):
                self.assert_in_error(obj)
        self.assert_valid(hole)
        (plug,) = bar.Shape.cut(hole.Shape).Solids
        self.assertAlmostEqual(plug.Volume, 75 * math.pi, places=3)
        self.assertAlmostEqual(math.hypot(plug.CenterOfMass.x, plug.CenterOfMass.y), RADIUS, places=4)
        along = math.atan2(plug.CenterOfMass.y, plug.CenterOfMass.x) * RADIUS
        self.assertAlmostEqual(min(along, RADIUS * math.pi / 2 - along), 60, places=4)
        with self.subTest("a cutout over a trim in error, recomputed on its own"):
            recompute_frame_objects(doc=self.doc)
            self.message = f"{over.baseObject[0].Label} is in error."
            self.assert_in_error(over)
        bar.Target = (straight, ["Edge1"])
        bar.AttachmentSupport = [(straight, "Edge1")]
        self.doc.recompute()
        for name, obj in (*pieces_and_hole.items(), ("cutout", over)):
            with self.subTest(name, straight="again"):
                self.assert_valid(obj)
                if name in volumes:
                    self.assertAlmostEqual(obj.Shape.Volume, volumes[name], places=3)

    def test_tabs(self):
        for bent in ("crossbar", "rail"):
            with self.subTest(bent):
                rail, bar = self.bar(130, -200, 130, 200, section=RAIL), self.bar(0, 0, 100, 0)
                interlock = tab_interlock.make_tab_interlock(bar, self.top(bar), rail, self.face(rail, -X, -100))
                self.doc.recompute()
                pieces = tab_interlock.tab_pieces(interlock)
                for piece in pieces:
                    self.assert_valid(piece)
                if bent == "rail":
                    self.bend(rail, arc(130, -1000, 1000, 60, 120))
                else:
                    self.bend(bar, arc(100, -300, 300, 90, 150))
                self.doc.recompute()
                for piece in pieces:
                    self.assert_in_error(piece)

    def test_fingers(self):
        along, up = self.bar(0, 0, 300, 0), self.bar(0, 0, 0, 300)
        miters = [
            create_end_miter_tool.make_end_miter_profile(along, [up]),
            create_end_miter_tool.make_end_miter_profile(up, [along]),
        ]
        self.doc.recompute()
        interlock = miter_finger_interlock.make_miter_fingers(
            (along, self.face(along, Y, 20)), (up, self.face(up, X, 20))
        )
        self.doc.recompute()
        pieces = miter_finger_interlock.miter_pieces(interlock)
        for piece in pieces:
            self.assert_valid(piece)
        self.bend(along, arc(0, 300, 300, -90, 0))
        self.doc.recompute()
        for miter in miters:
            self.assert_in_error(miter)
        # FreeCAD leaves alone what is made from a piece in error; on their own they refuse it too.
        recompute_frame_objects(doc=self.doc)
        for piece in pieces:
            self.assert_in_error(piece)

    def test_cutouts(self):
        """Right where its sketch follows a flat side, its pattern along the arc; else in error, when it is on a side
        that is curved now or on an end."""
        bar = self.bar(300, 0, 300, 400)
        attached = create_extruded_cutout_tool.make_cutout_sketch(bar, self.top(bar))
        for curve in self.square(0, 0).Geometry:
            attached.addGeometry(curve, False)
        follows = self.cutout(bar, self.top(bar), attached)
        repeated = self.cutout(bar, self.top(bar), self.square(290, 50))
        repeated.AlongForwardCount = 1

        def upright(place, way):
            sketch = self.square(0, 0)
            sketch.Placement = App.Placement(place, App.Rotation(Z, way))
            self.doc.recompute()
            return sketch

        side = self.cutout(bar, self.face(bar, X, 320), upright(App.Vector(320, 200, 0), X))
        end = self.cutout(bar, self.face(bar, Y, 400), upright(App.Vector(300, 400, 0), Y), "Through All")
        for cutout in (follows, repeated, side, end):
            self.assert_valid(cutout)
        self.bend(bar, self.curve)
        self.doc.recompute()
        self.assert_valid(follows)
        under = Part.Face(attached.Shape.Wires[0]).extrude(Z * -3).common(bar.Shape).Volume
        self.assertGreater(under, 100)
        self.assertAlmostEqual(bar.Shape.Volume - follows.Shape.Volume, under, places=3)
        self.assert_valid(repeated)
        plugs = sorted(bar.Shape.cut(repeated.Shape).Solids, key=lambda plug: plug.CenterOfMass.y)
        self.assertEqual(len(plugs), 2)
        first, second = (math.atan2(plug.CenterOfMass.y, plug.CenterOfMass.x) for plug in plugs)
        self.assertAlmostEqual((second - first) * RADIUS, 50, places=4)
        for name, cutout, reason in (("curved side", side, CURVED), ("end", end, ACROSS)):
            with self.subTest(name):
                self.message = reason.format(cutout.baseObject[1][0], bar.Label)
                self.assert_in_error(cutout)
        side.Sketch.deleteAllGeometry()
        self.doc.recompute()
        self.assert_valid(side)
        self.assertAlmostEqual(side.Shape.Volume, bar.Shape.Volume, places=3)

    def test_a_hole_of_an_older_file_opens(self):
        """Without ReferenceSide, on a profile an older version made straight along an arc: read, and not in error."""
        bar = self.bar(300, 0, 300, 400)
        hole = drill_hole.make_drill_hole((bar, self.top(bar)), self.vertex(bar, self.top(bar)))
        self.doc.recompute()
        side = hole.ReferenceSide
        hole.removeProperty("ReferenceSide")
        self.bend(bar, self.curve)
        hole.Proxy.onDocumentRestored(hole)
        self.assertEqual(hole.ReferenceSide, side)
        self.assertNotIn("Invalid", hole.State)


class TestRightAsItIs(BentToolCase):
    def test_a_cutout_goes_straight_into_a_flat_side(self):
        """Where its sketch is, square to the face, as deep as its cut type says."""
        bent, middle = self.bent_bar(), RADIUS * math.sqrt(0.5)
        for cut_type, volume in (("One wall", 300), ("Distance", 300), ("Through All", 600)):
            with self.subTest(cut_type):
                cutout = self.cutout(bent, self.top(bent), self.square(middle, middle), cut_type)
                self.assert_valid(cutout)
                removed = bent.Shape.cut(cutout.Shape)
                self.assertAlmostEqual(removed.Volume, volume, places=3)
                box = removed.BoundBox
                for value, expected in zip(
                    (box.XMin, box.XMax, box.YMin, box.YMax, box.ZMax),
                    (middle - 5, middle + 5, middle - 5, middle + 5, 20),
                ):
                    self.assertAlmostEqual(value, expected, places=3)
                self.assertAlmostEqual(cutout.Length.Value, bent.Length.Value, places=6)

    def test_the_cutout_panel_takes_the_sides_and_no_end(self):
        bent = self.bent_bar()
        problem = create_extruded_cutout_tool.face_problem
        for way, at in ((Z, 20), (-Z, 20)):
            self.assertIsNone(problem(bent, self.face(bent, way, at)))
        for way in (-X, -Y):
            name = self.face(bent, way, 0)
            self.assertEqual(problem(bent, name), ACROSS.format(name, bent.Label))

    def test_count_and_pitch(self):
        """Each copy is the bent piece itself, moved along the edge by its pitch."""
        bent, guide = self.bent_bar(), self.doc.addObject("Part::Line", "Guide")
        guide.X2, guide.Y2, guide.Z2 = 30, 40, 0
        self.doc.recompute()
        pattern = profile_pattern.make_profile_pattern(bent, (guide, "Edge1"), count=2, pitch=100)
        self.doc.recompute()
        self.assertEqual(pattern.getStatusString(), "Valid")
        self.assertEqual(len(pattern.Copies), 2)
        for index, copy in enumerate(pattern.Copies, 1):
            moved = bent.Shape.copy()
            moved.translate(App.Vector(60, 80, 0) * index)
            shape = Part.getShape(copy)
            self.assertAlmostEqual(shape.common(moved).Volume, bent.Shape.Volume, places=2)
            self.assertAlmostEqual(shape.Volume, bent.Shape.Volume, places=4)

    def test_every_tool_works_on_the_straight_pieces_of_a_welded_path(self):
        path = self.sketch(BEND)
        pieces = profile_factory.make_profile([(path, [])], one_piece=False, **TUBE)
        self.doc.recompute()
        straight = next(piece for piece in pieces if piece.Target[1][0] == "Edge1")
        self.assertTrue(straight.BendEdge)
        post, cross = self.bar(0, 0, 0, 400), self.bar(150, -200, 150, 200)
        top, notch = self.top(straight), create_notch_tool.make_notch_profile
        hole = drill_hole.make_drill_hole((straight, top), self.vertex(straight, top))
        hole.OffsetAlong, hole.OffsetAcross, hole.AlongForwardCount = 50.0, 14.0, 2
        cutout = self.cutout(straight, top, self.square(100, 0))
        cutout.AlongForwardCount = 1
        made = {
            "miter body": create_end_miter_tool.make_end_miter_profile(straight, [post]),
            "miter boundary": create_end_miter_tool.make_end_miter_profile(post, [straight]),
            "extend body": create_extend_cut_tool.make_extend_cut_profile(straight, (cross, self.face(cross, X, 170))),
            "extend target": create_extend_cut_tool.make_extend_cut_profile(cross, (straight, self.face(straight, Y, 20))),
            "notch body": notch(straight, cross),
            "notch target": notch(cross, straight, 1.0),
            "hole": hole,
            "cutout": cutout,
        }  # fmt: skip
        self.doc.recompute()
        for name, obj in made.items():
            with self.subTest(name):
                self.assert_valid(obj)
                self.assertGreater(obj.Shape.Volume, 1000)
        self.assertAlmostEqual(straight.Shape.Volume - hole.Shape.Volume, 3 * math.pi * 25 * 3, places=2)
        self.assertAlmostEqual(straight.Shape.Volume - cutout.Shape.Volume, 600, places=3)
        self.assertEqual(describe(straight)["path"]["sub"], "Edge1")
        # The end away from the bend, against a rail.
        rail = self.bar(-30, -200, -30, 200, section=RAIL)
        interlock = tab_interlock.make_tab_interlock(straight, top, rail, self.face(rail, X, 0))
        self.doc.recompute()
        for piece in tab_interlock.tab_pieces(interlock):
            self.assert_valid(piece)


class TestDescribe(BentToolCase):
    def test_a_piece_on_an_arc_has_no_one_axis(self):
        bent = self.bent_bar()
        data = describe(bent)
        self.assertEqual(data["reason"], REASON)
        self.assertEqual([data[key] for key in ("axes", "start", "end", "path")], [None] * 4)
        self.assertAlmostEqual(data["length"], RADIUS * math.pi / 2, places=4)
        for side, expected in (("min", (0, 0, -20)), ("max", (320, 320, 20))):
            for value, limit in zip(data["bound_box"][side], expected):
                self.assertAlmostEqual(value, limit, places=3)
        found = []
        for way in (-X, -Y):
            face = describe(bent, self.face(bent, way, 0))["subelement"]
            self.assertEqual([face[key] for key in ("role", "side", "layer", "wall")], ["end", None, None, None])
            self.assertEqual(face["end"], face["nearest_end"])
            self.assertNotIn("reason", face)
            found.append(face["end"])
        self.assertEqual(sorted(found), ["A", "B"])


if __name__ == "__main__":
    unittest.main()
