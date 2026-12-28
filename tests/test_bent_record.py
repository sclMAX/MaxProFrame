"""What a trim of or to a bent piece keeps: the one record of L76 (curved profiles T6b, S8), and what it must not ask.

Every piece is judged by its finished solid, against corners and a length worked out by hand: Valid and right, or in
error; never Valid and wrong. Faults of L59, L63 to L65 and L68, by number, that other tests hold on the finished piece:

2 both ends notched, told as one:
  test_bent_targets_verify.TestFromLegToLeg.test_both_notched_ends_are_told
4 beam moved: test_bent_trims.TestWhichEnd.test_the_ends_stay_when_the_target_moves
5 other path edges: test_bent_targets.TestItFollows.test_a_run_that_is_gone_is_an_error,
  test_other_edges_and_other_names
6 later bevel: test_bent_targets.TestItFollows.test_an_end_of_the_target_that_gets_or_loses_a_bevel
7 edited or turned: test_bent_trims.TestEditedToAnotherTarget.test_a_wall_at_the_other_end_takes_flip_side,
  TestTheEndCutIsKept.test_by_script
9 edited to another beam: test_bent_targets_verify.TestEachLegKeepsItsCut.test_edited_to_another_beam
11 another sketch: test_bent_targets_verify.TestEachLegKeepsItsCut.test_another_sketch_drawn_in_another_order
12 three passes: test_bent_targets_verify.TestEachLegKeepsItsCut.test_a_bar_over_three_passes
15 line deleted: test_bent_targets_verify.TestEachLegKeepsItsCut.test_a_line_deleted_in_the_sketch_of_a_closed_piece
16 nothing to keep: test_bent_targets_verify.TestEachLegKeepsItsCut.test_a_notch_that_leaves_nothing_to_keep
18 end on its target: test_bent_targets_verify.TestEachLegKeepsItsCut.test_an_end_already_on_its_target
19 wide gap: test_bent_targets_verify.TestEachLegKeepsItsCut.test_a_notch_with_more_gap_than_its_ends_go_in,
  test_the_panel_tells_a_side_flipped_of_a_rung
20 whole bent target: test_bent_targets.TestAWholePiece.test_it_is_refused,
  test_bent_targets_verify.TestTheEndThatStays.test_a_rung_follows_its_legs, TestNotchHolds.test_legs_that_move_apart
21 run gone: test_bent_targets_verify.TestARunThatIsGone.test_undone_and_redone, test_saved_and_opened

Here: 1, 3, 8, 10, 13, 14, 17 on a bent target, 22 and 24 to 27. Limits, without a test: 23, a straight bar whose line
is drawn again from its other end; 28, a bent piece in a Part taken by a path from a script, already in main.
"""

import itertools
import math
import os
import shutil
import sys
import tempfile
import unittest
from collections import Counter

import FreeCAD as App
import Part
import Sketcher
from miter_helpers import keep_auto_preview
from test_bent_targets import TargetCase
from test_profile_chain import FRAME, arc, line

from freecad.maxproframe._utils import recompute_frame_objects
from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, make_extend_cut_profile
from freecad.maxproframe.create_extruded_cutout_tool import make_cutout_sketch, make_extruded_cutout
from freecad.maxproframe.create_notch_tool import NotchTaskPanel, make_notch_profile
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.profile_factory import make_profile

V, Placement, Rotation = App.Vector, App.Placement, App.Rotation
X, Y, Z = V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)
RADIUS = 60.0
RIGHT, WRONG, ERROR = "right", "WRONG", "in error"
# Plain edits a trim may ask about, "scene: edit", each one accepted by the user or the Orquestador. None yet.
ACCEPTED = ()
COUNTS = Counter()


def tearDownModule():
    if COUNTS:
        total = sum(COUNTS.values())
        sys.stderr.write(
            f"ERRORS TOO MANY: edits {total}, Valid and right {COUNTS[RIGHT]}, Valid and WRONG {COUNTS[WRONG]}, "
            f"in error {COUNTS[ERROR]}\n"
        )


def tube(size, wall=3.0):
    return {"family": "Square Hollow", "dims": {"width": size, "height": size, "thickness": wall}}


class Path:
    """A sketch with two joined lines that are of no profile, drawn first, and a path from its origin along X: a line,
    or a U that turns to the left and comes back. Constrained, so that a size is changed as the user does."""

    def __init__(self, case, bent, place=None, **sizes):
        self.bent, self.place = bent, Placement() if place is None else place
        self.sizes = {"near": 300.0, **({"back": 200.0, "far": 300.0} if bent else {}), **sizes}
        near, back, far = (self.sizes.get(name, 0) for name in ("near", "back", "far"))
        curves = [line(-460, 0, -400, 0), line(-400, 0, -400, 60), line(0, 0, near, 0)]
        rules = [("", "Coincident", 0, 2, 1, 1), ("", "Coincident", 2, 1, -1, 1), ("", "Horizontal", 2)]
        rules += [("near", "Distance", 2, near)]
        if bent:
            x, top = near + RADIUS, back + 2 * RADIUS
            curves += [arc(near, RADIUS, RADIUS, -90, 0), line(x, RADIUS, x, RADIUS + back)]
            curves += [arc(near, RADIUS + back, RADIUS, 0, 90), line(near, top, near - far, top)]
            rules += [("", "Tangent", at, 2, at + 1, 1) for at in (2, 3, 4, 5)]
            rules += [("", "Radius", 3, RADIUS), ("", "Radius", 5, RADIUS), ("", "Vertical", 4), ("", "Horizontal", 6)]
            rules += [("back", "Distance", 4, back), ("far", "Distance", 6, far)]
        self.sketch = case.sketch(curves)
        for name, *rule in rules:
            index = self.sketch.addConstraint(Sketcher.Constraint(*rule))
            if name:
                self.sketch.renameConstraint(index, name)
        self.sketch.Placement = self.place
        case.doc.recompute()
        case.assertEqual(self.sketch.solve(), 0)

    def set(self, name, value):
        index = next(i for i, rule in enumerate(self.sketch.Constraints) if rule.Name == name)
        self.sketch.setDatum(index, value)
        self.sizes[name] = float(value)

    def put(self, place):
        self.sketch.Placement = self.place = place

    def names(self):
        """Those of the edges of the path, not of the lines beside it."""
        back = self.sketch.Placement.inverse()
        edges = enumerate(self.sketch.Shape.Edges, 1)
        return [f"Edge{index}" for index, edge in edges if back.multVec(edge.CenterOfMass).x > -350]

    def profile(self, size, wall):
        (piece,) = make_profile([(self.sketch, self.names())], **tube(size, wall))
        return piece

    def tip(self, at):
        """(point, way out) of the start, 0, or the end, 1, of the path."""
        if at == 0:
            point, ahead = V(), -X
        elif self.bent:
            point, ahead = V(self.sizes["near"] - self.sizes["far"], self.sizes["back"] + 2 * RADIUS, 0), -X
        else:
            point, ahead = V(self.sizes["near"], 0, 0), X
        return self.place.multVec(point), self.place.Rotation.multVec(ahead)

    @property
    def length(self):
        return sum(self.sizes.values()) + (math.pi * RADIUS if self.bent else 0)


def is_piece(shape, path, size, wall, planes, up):
    """Whether ``shape`` is the tube over the Path ``path`` with its ends on the ``planes`` {0 or 1: (point, normal)},
    and square at the others: the four corners of each end, and the volume of its length. ``up``: along a side of the
    section.
    """
    if len(shape.Solids) != 1:
        return False
    length, corners = path.length, []
    for at in (0, 1):
        tip, ahead = path.tip(at)
        point, normal = planes.get(at, (tip, ahead))
        side = ahead.cross(up)
        length += (point - tip).dot(normal) / ahead.dot(normal)
        for a, b in itertools.product((-size / 2, size / 2), repeat=2):
            corner = tip + side * a + up * b
            corners.append(corner + ahead * ((point - corner).dot(normal) / ahead.dot(normal)))
    points = [vertex.Point for vertex in shape.Vertexes]
    found = all(min((corner - point).Length for point in points) < 1e-3 for corner in corners)
    return found and abs(shape.Volume / (area(size, wall) * length) - 1) < 1e-5


def area(size, wall):
    return size**2 - (size - 2 * wall) ** 2


def middle(shape):
    """Its center of mass: a compound, as a cut leaves on a straight piece, tells none."""
    return shape.Solids[0].CenterOfMass


def is_bar(shape, start, end, size=20.0, wall=2.0):
    """Whether ``shape`` is the straight tube from ``start`` to ``end``, square at both."""
    volume = area(size, wall) * (end - start).Length
    return len(shape.Solids) == 1 and (
        abs(shape.Volume / volume - 1) < 1e-5 and (middle(shape) - (start + end) * 0.5).Length < 1e-3
    )


# Where a trim meets its target, in the coordinates of the path of the target, of ``size``: (point, normal).
def far_inside(path, size):
    return V(150, path.sizes["back"] + 2 * RADIUS - size / 2, 0), -Y


def near_inside(path, size):
    return V(150, size / 2, 0), Y


def near_outside(path, size):
    return V(150, -size / 2, 0), -Y


UP, BESIDE = Rotation(Z, 90), Placement(V(-60, -150, 0), Rotation(Z, 90))
# Scene: (Notch or not, target bent, body bent, the target by its face, {end of the body: where it meets the target},
# place of the target, place of the body, length of a straight body).
SCENES = {
    "Extend / Cut, straight to bent": (0, 1, 0, 1, {1: far_inside}, Placement(), Placement(V(150, 90, 0), UP), 160),
    "Extend / Cut, bent to straight face": (0, 0, 1, 1, {0: near_outside}, BESIDE, Placement(), 0),
    "Extend / Cut, bent to straight whole": (0, 0, 1, 0, {0: near_outside}, BESIDE, Placement(), 0),
    "Extend / Cut, bent to bent": (0, 1, 1, 1, {0: near_outside}, BESIDE, Placement(), 0),
    "Notch, one leg": (1, 1, 0, 0, {1: far_inside}, Placement(), Placement(V(150, 90, 0), UP), 230),
    "Notch, leg to leg": (1, 1, 0, 0, {0: near_inside, 1: far_inside}, Placement(), Placement(V(150, 0, 0), UP), 320),
    "straight face": (
        0,
        0,
        0,
        1,
        {1: near_outside},
        Placement(V(0, 320, 0), Rotation()),
        Placement(V(150, 90, 0), UP),
        160,
    ),
    "straight whole": (
        0,
        0,
        0,
        0,
        {1: near_outside},
        Placement(V(0, 320, 0), Rotation()),
        Placement(V(150, 90, 0), UP),
        160,
    ),
    "straight notch": (
        1,
        0,
        0,
        0,
        {1: near_outside},
        Placement(V(0, 320, 0), Rotation()),
        Placement(V(150, 90, 0), UP),
        230,
    ),
}
BENT = [name for name in SCENES if not name.startswith("straight")]
FACE, POST, WHOLE, BOTH, NOTCH, RUNG = BENT


class Scene:
    """A trim, what it is made of, and what it must be now."""

    def __init__(self, case, name, on="", **target_sizes):
        notch, bent_target, bent_body, by_face, self.meets, target_place, body_place, length = SCENES[name]
        self.case, self.gap = case, 0.0
        self.target_path = Path(case, bool(bent_target), target_place, **target_sizes)
        self.body_path = Path(case, bool(bent_body), body_place, **({"near": float(length)} if length else {}))
        self.size, self.body_size, self.body_wall = 40.0, *((40.0, 3.0) if bent_body else (20.0, 2.0))
        self.piece = self.target_path.profile(40.0, 3.0)
        self.body = self.body_path.profile(self.body_size, self.body_wall)
        case.doc.recompute()
        self.first = [self.rolled(path, piece) for path, piece in self.pieces()]
        self.target = {"": lambda: self.piece, "hole": self.drill, "cutout": self.cut_out}[on]()
        if notch:
            self.trim = make_notch_profile(self.body, self.target)
        else:
            names = [case.face_at(self.target, *plane) for plane in self.planes().values()] if by_face else ()
            self.trim = make_extend_cut_profile(self.body, (self.target, names))
        case.assertEqual(self.judged(), RIGHT, (name, self.trim.getStatusString()))

    def pieces(self):
        return (self.target_path, self.piece), (self.body_path, self.body)

    @staticmethod
    def rolled(path, piece):
        return path.place.Rotation.inverted().multiply(piece.Placement.Rotation)

    def way(self, which, vector):
        """``vector`` of the path of the target, 0, or of the body, 1, as it is now: with it goes the section, which on
        a straight one may turn about the path as the sketch is tilted."""
        path, piece = self.pieces()[which]
        if not path.bent:
            vector = self.rolled(path, piece).multiply(self.first[which].inverted()).multVec(vector)
        return path.place.Rotation.multVec(vector)

    def planes(self):
        """{end: (point, normal)} the trim must end on, with its gap."""
        found = {}
        for at, meets in self.meets.items():
            point, normal = meets(self.target_path, self.size)
            on_path = point - normal * (self.size / 2)
            normal = self.way(0, normal)
            found[at] = self.target_path.place.multVec(on_path) + normal * (self.size / 2 + self.gap), normal
        return found

    def judged(self):
        """RIGHT, WRONG or ERROR, once recomputed."""
        self.case.doc.recompute()
        self.case.assertEqual([self.target.getStatusString(), self.body.getStatusString()], ["Valid"] * 2)
        if not self.trim.isValid():
            return ERROR
        return RIGHT if self.is_right() else WRONG

    def is_right(self):
        return is_piece(self.trim.Shape, self.body_path, self.body_size, self.body_wall, self.planes(), self.way(1, Z))

    def now(self):
        """Where the trim is, for a message."""
        box = self.trim.Shape.BoundBox
        return [round(v, 2) for v in (box.XMin, box.XMax, box.YMin, box.YMax)], self.trim.getStatusString()

    # The edits.
    def paths(self):
        return self.target_path, self.body_path

    def move(self, move, *paths):
        for path in paths or (self.target_path,):
            path.put(move.multiply(path.place))

    def turn(self, degrees):
        (point, _), *_ = self.planes().values()
        self.move(Placement(V(), Rotation(Z, degrees), point))

    def resize(self, size):
        self.size, self.piece.ProfileWidth, self.piece.ProfileHeight = size, size, size

    def widen(self, size):
        """Only across the leg: a hole on top stays in its side."""
        self.size = self.piece.ProfileWidth = size

    def resize_body(self, by):
        self.body_size += by
        self.body.ProfileWidth = self.body.ProfileHeight = self.body_size

    def set_gap(self, gap):
        self.gap = self.trim.TrimGap = gap

    def top(self):
        """The point over where the trim meets the target, on the side that looks up of the leg there."""
        at = self.target_path.tip(1)[0] if self.meets.get(1) is far_inside else self.target_path.place.Base
        way = self.target_path.place.Rotation
        across = way.multVec(Y)
        return self.target_path.place.multVec(V(150, 0, 20)) + across * (at - self.target_path.place.Base).dot(across)

    def drill(self):
        """A hole on that side, by the corner of the tip of the leg: narrower, its other wall is in the hole."""
        name = self.case.face_at(self.piece, self.top(), Z)
        face = self.piece.Shape.getElement(name)
        tip = self.target_path.tip(1 if self.meets.get(1) is far_inside else 0)[0]
        corner = min(face.Vertexes, key=lambda vertex: (vertex.Point - tip).Length).Point
        corner = next(i for i, v in enumerate(self.piece.Shape.Vertexes, 1) if (v.Point - corner).Length < 1e-6)
        self.hole = make_drill_hole((self.piece, name), f"Vertex{corner}")
        self.hole.OffsetAlong, self.hole.OffsetAcross, self.hole.Diameter = 40, 28, 8
        self.case.doc.recompute()
        self.case.assertEqual(self.hole.getStatusString(), "Valid")
        self.case.assertLess(self.hole.Shape.Volume, self.piece.Shape.Volume - 1)
        return self.hole

    def cut_out(self):
        """A slot on that side, 60 mm beside where they meet."""
        top = self.top()
        sketch = make_cutout_sketch(self.piece, self.case.face_at(self.piece, top, Z))
        self.case.doc.recompute()
        along, across = (self.target_path.place.Rotation.multVec(way) for way in (X, Y))
        points = [top + along * a + across * b for a, b in ((60, -5), (80, -5), (80, 5), (60, 5))]
        points = [sketch.Placement.inverse().multVec(point) for point in points]
        for start, end in zip(points, points[1:] + points[:1]):
            sketch.addGeometry(Part.LineSegment(start, end), False)
        cutout = make_extruded_cutout(sketch, (self.piece, self.case.face_at(self.piece, top, Z)))
        cutout.CutType = "One wall"
        self.case.doc.recompute()
        self.case.assertEqual(cutout.getStatusString(), "Valid")
        self.case.assertLess(cutout.Shape.Volume, self.piece.Shape.Volume - 1)
        return cutout

    def take(self, objects):
        """Go on with ``objects``, those of the scene in another document or their copies, in the order of ``made``."""
        self.trim, self.target, self.piece, self.body = objects[:4]
        self.target_path.sketch, self.body_path.sketch = objects[4:]

    def made(self):
        return self.trim, self.target, self.piece, self.body, self.target_path.sketch, self.body_path.sketch

    def reopen(self):
        names = [obj.Name for obj in self.made()]
        self.case.reopen()
        self.take([self.case.doc.getObject(name) for name in names])
        for obj in self.made():
            obj.touch()


class RecordCase(TargetCase):
    maxDiff = None

    def setUp(self):
        super().setUp()
        self.doc.UndoMode = 1
        keep_auto_preview(self, False)

    def new_document(self):
        """Go on in an empty document: FreeCAD is slower in one with what the scenes before left."""
        App.closeDocument(self.doc.Name)
        self.doc = App.newDocument("BentRecord")
        self.doc.UndoMode = 1
        self.addCleanup(lambda name: name in App.listDocuments() and App.closeDocument(name), self.doc.Name)

    def reopen(self):
        """Save the document, close it and open it."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.doc.saveAs(os.path.join(folder, "record.FCStd"))
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(os.path.join(folder, "record.FCStd"))
        self.doc.UndoMode = 1
        self.addCleanup(lambda name: name in App.listDocuments() and App.closeDocument(name), self.doc.Name)

    def assert_right(self, scene):
        self.assertEqual(scene.judged(), RIGHT, scene.now())

    def assert_error(self, scene, before):
        """In error, with the shape it had ``before``."""
        self.assertEqual(scene.judged(), ERROR, scene.now())
        self.assertAlmostEqual(scene.trim.Shape.Volume, before.Volume, places=3)
        self.assertLess((middle(scene.trim.Shape) - middle(before)).Length, 1e-4)

    def step(self, change):
        """``change`` in an undo step, and the recompute after it."""
        self.doc.openTransaction("step")
        change()
        self.doc.commitTransaction()
        self.doc.recompute()

    def panel(self, kind, trim):
        panel = kind(edited=trim)
        self.addCleanup(lambda: panel._closed or panel.reject())
        return panel


def on_sketches(edit):
    """``edit`` of the sketch of each path of a scene."""
    return lambda scene: [edit(path.sketch) for path in scene.paths()]


def set_size(which, name, by):
    def edit(scene):
        path = scene.paths()[which]
        path.set(name, path.sizes[name] + by)

    return edit


TILT = Placement(V(30, 20, 10), Rotation(V(1, 1, 0), 40))
MOVED = {"target moved": lambda scene: scene.move(Placement(V(3, 4, 0), Rotation()))}
LEGS = {"target leg longer": set_size(0, "near", 60), "target leg shorter": set_size(0, "near", -100)}
SAVED = {"saved and opened": lambda scene: scene.reopen()}
MOVES = {
    **MOVED,
    "target turned": lambda scene: scene.turn(2),
    "target turned back past it": lambda scene: scene.turn(-4),
    "gap": lambda scene: scene.set_gap(5),
    "all moved": lambda scene: scene.move(Placement(V(30, 20, 10), Rotation(Z, 25)), *scene.paths()),
    "all tilted": lambda scene: scene.move(TILT, *scene.paths()),
}
SIZES = {
    "target size": lambda scene: scene.resize(46),
    "target size smaller": lambda scene: scene.resize(34),
    "body size": lambda scene: scene.resize_body(6),
    **LEGS,
    "body leg longer": set_size(1, "near", 10),
    "body leg shorter": set_size(1, "near", -15),
}
OF_A_BENT_TARGET = {
    "target other leg longer": set_size(0, "far", 60),
    "target other leg shorter": set_size(0, "far", -100),
    "target legs apart": set_size(0, "back", 10),
    "target legs closer": set_size(0, "back", -15),
}
# On the lines beside the path: 0 and 1 are joined at a corner.
SKETCH = {
    "corner rounded": on_sketches(lambda sketch: sketch.fillet(0, 2, 15.0)),
    "line split": on_sketches(lambda sketch: sketch.split(0, V(-440, 0, 0))),
    "edges renumbered": on_sketches(lambda sketch: sketch.toggleConstruction(1)),
    "line deleted": on_sketches(lambda sketch: sketch.delGeometry(0)),
    "line added": on_sketches(lambda sketch: sketch.addGeometry(line(-460, 200, -400, 200), False)),
    **SAVED,
    "hole made on the target": lambda scene: scene.drill(),
    "cutout made on the target": lambda scene: scene.cut_out(),
}
DRILLED = {
    "hole": {
        "target width": lambda scene: scene.widen(46),
        "target width smaller": lambda scene: scene.widen(34),
        **LEGS,
        **MOVED,
        "hole wider": lambda scene: setattr(scene.hole, "Diameter", 12),
        "hole moved": lambda scene: setattr(scene.hole, "OffsetAlong", 70),
        **SAVED,
    },
    "cutout": {name: SIZES[name] for name in ("target size", "target size smaller")} | LEGS | MOVED | SAVED,
}


class ErrorsCase(RecordCase):
    def count(self, found, told=()):
        """``found``: {name of the edit: RIGHT, WRONG or ERROR}; ``told``: what the trims in error say."""
        COUNTS.update(found.values())
        wrong, errors = ([name for name, how in found.items() if how == kind] for kind in (WRONG, ERROR))
        self.assertEqual((wrong, [name for name in errors if name not in ACCEPTED]), ([], []), told)

    def edits(self, name, edits, on=""):
        """Each of ``edits`` after the ones before; on a new trim after one that is not right."""
        found, told, scene = {}, [], None
        for edit, change in edits.items():
            if scene is None:
                self.new_document()
                scene = Scene(self, name, on)
            change(scene)
            how = found[f"{name}{on and f', target with a {on}'}: {edit}"] = scene.judged()
            if how != RIGHT:
                told.append((edit, *scene.now()))
                scene = None
        self.count(found, told)


class ErrorsTooMany:
    """Plain edits that leave the trim what it was made for: Valid and right, not in error, never Valid and wrong."""

    scene = ""

    def test_moved(self):
        self.edits(self.scene, MOVES)

    def test_sizes(self):
        self.edits(self.scene, SIZES | (OF_A_BENT_TARGET if SCENES[self.scene][1] else {}))

    def test_the_sketch_and_the_target(self):
        self.edits(self.scene, SKETCH)


class ErrorsTooManyDrilled(ErrorsTooMany):
    def test_a_target_with_a_hole(self):
        self.edits(self.scene, DRILLED["hole"], "hole")

    def test_a_target_with_a_cutout(self):
        self.edits(self.scene, DRILLED["cutout"], "cutout")


class TestStraightToBent(ErrorsTooManyDrilled, ErrorsCase):
    scene = FACE


class TestBentToStraightFace(ErrorsTooManyDrilled, ErrorsCase):
    scene = POST


class TestBentToStraightWhole(ErrorsTooMany, ErrorsCase):
    scene = WHOLE


class TestBentToBent(ErrorsTooManyDrilled, ErrorsCase):
    scene = BOTH


class TestNotchOneLeg(ErrorsTooManyDrilled, ErrorsCase):
    scene = NOTCH


class TestNotchLegToLeg(ErrorsTooMany, ErrorsCase):
    scene = RUNG


class DrilledCase(ErrorsCase):
    """A bent target with a hole on top, ``far`` or near leg, and a bar to each of its flat faces."""

    def sweep(self, change, along, across, tip, only):
        """{name of the face: RIGHT, WRONG or ERROR}, once ``change`` ({"ProfileWidth" or "ProfileHeight": mm}) is made.
        A bar comes square to each face from 250 mm; with another size, the face goes with the half of it."""
        path = Path(self, True)
        piece = path.profile(40.0, 3.0)
        self.doc.recompute()
        point, ahead = path.tip(tip)
        name = self.face_at(piece, point - ahead * 100 + Z * 20, Z)
        corner = min(piece.Shape.getElement(name).Vertexes, key=lambda vertex: (vertex.Point - point).Length).Point
        corner = next(i for i, v in enumerate(piece.Shape.Vertexes, 1) if (v.Point - corner).Length < 1e-6)
        hole = make_drill_hole((piece, name), f"Vertex{corner}")
        hole.Diameter, hole.OffsetAlong, hole.OffsetAcross = 8, along, across
        self.doc.recompute()
        self.assertEqual(hole.getStatusString(), "Valid")
        axis = Part.Compound([path.sketch.Shape.getElement(name) for name in path.names()])
        faces = {}
        for index, face in enumerate(hole.Shape.Faces, 1):
            if face.findPlane() is None:
                continue
            at, way = face.CenterOfMass, face.normalAt(0, 0)
            if only(at, way):
                out = (at - axis.distToShape(Part.Vertex(at))[1][0][0]).dot(way)
                faces[f"Face{index}"] = at, way, 0 if abs(out) < 1e-3 else math.copysign(1, out)
        lines = []
        for at, way, _ in faces.values():
            lines.append(self.doc.addObject("Part::Feature", "Line"))
            lines[-1].Shape = Part.makeLine(at + way * 250, at + way * 30)
        bars = [make_profile([(line, [])], **tube(20.0, 2.0))[0] for line in lines]
        self.doc.recompute()
        trims = [make_extend_cut_profile(bar, (hole, name)) for bar, name in zip(bars, faces)]
        self.doc.recompute()

        def verdicts(grown):
            found = {}
            for trim, (at, way, out) in zip(trims, faces.values()):
                by = grown.get("ProfileHeight" if abs(way.z) > 0.5 else "ProfileWidth", 0) / 2 * out
                right = trim.isValid() and is_bar(trim.Shape, at + way * 250, at + way * by)
                name = f"face at {[round(v) for v in at]} along {[round(v) for v in way]}"
                found[name] = RIGHT if right else WRONG if trim.isValid() else ERROR
            return found

        self.assertEqual(set(verdicts({}).values()), {RIGHT}, verdicts({}))
        for prop, by in change.items():
            setattr(piece, prop, getattr(piece, prop) + by)
        self.doc.recompute()
        self.assertEqual(hole.getStatusString(), "Valid")
        return verdicts(change)


class TestEveryFaceOfADrilledTarget(DrilledCase):
    """Narrower, the hole meets the wall across: the target has other faces, and the ones picked are where they were."""

    def narrower(self, only):
        found = self.sweep({"ProfileWidth": -6}, 40, 28, 0, only)
        self.count(
            {f"Extend / Cut, every face of a target with a hole, width: {name}": how for name, how in found.items()}
        )

    def test_those_of_the_near_leg(self):
        self.narrower(lambda at, way: at.y < 21)

    def test_those_of_the_far_leg(self):
        self.narrower(lambda at, way: at.y > 299)

    def test_those_between_them(self):
        self.narrower(lambda at, way: 21 <= at.y <= 299)


class TestTheFaults(DrilledCase):
    """The faults no other test holds on the finished piece; see the top of the file for the others."""

    def y_span(self, trim):
        self.assertEqual((trim.getStatusString(), len(trim.Shape.Solids)), ("Valid", 1))
        box = trim.Shape.optimalBoundingBox(False)
        return round(box.YMin, 3) + 0.0, round(box.YMax, 3) + 0.0

    def test_a_bar_from_the_joints_of_a_piece(self):
        """1, L59 B1, no memory: from where a bend starts, where a closed piece starts and where a side is drawn as two
        edges, a bar from leg to leg was cut to a stub."""
        u = self.bent([300, (60, 90, 0), 200, (60, 90, 0), 300], tube(40.0))
        split = self.bent([150, 150, (60, 90, 0), 200, (60, 90, 0), 150, 150], tube(40.0))
        closed = self.make(self.sketch(FRAME), tube(40.0))
        for piece, x, width in ((u, 300, 320), (split, 150, 320), (closed, 250, 300)):
            for start, end in ((V(x, 0, 0), V(x, width, 0)), (V(x, width, 0), V(x, 0, 0))):
                with self.subTest(x=x, start=tuple(start)):
                    trim = make_notch_profile(self.bar(start, end, tube(20.0, 2.0)), piece)
                    self.doc.recompute()
                    self.assertEqual(self.y_span(trim), (20, width - 20))

    def beam(self, body, near=520.0, y=-100.0):
        """(path, profile) of a straight beam before the tips of the U over ``body``, its near side 40 mm from them."""
        path = Path(self, False, Placement(V(-60, y, 0), Rotation(Z, 90)), near=near)
        return path, path.profile(40.0, 3.0)

    def u(self):
        path = Path(self, True)
        return path, path.profile(40.0, 3.0)

    def how(self, trim, body, beam, ends):
        """Whether ``trim`` is the U over the Path ``body``, its ``ends`` (0, 1) on the side of the Path ``beam``."""
        if not trim.isValid():
            return ERROR
        plane = beam.place.multVec(V(0, -20, 0)), beam.place.Rotation.multVec(-Y)
        right = is_piece(trim.Shape, body, 40.0, 3.0, dict.fromkeys(ends, plane), Z)
        return RIGHT if right else WRONG

    def test_the_second_trim_of_a_u_takes_its_other_leg(self):
        """3, L59, no memory: by script, without a word of which leg; there is no third one."""
        body, u = self.u()
        path, beam = self.beam(body)
        self.doc.recompute()
        first = make_extend_cut_profile(u, (beam, ()))
        self.doc.recompute()
        both = make_extend_cut_profile(first, (beam, ()))
        self.doc.recompute()
        self.assertEqual(self.how(both, body, path, (0, 1)), RIGHT)
        self.assertIn(RIGHT, [self.how(first, body, path, ends) for ends in ((0,), (1,))])
        with self.assertRaisesRegex(ValueError, "is already cut against this target"):
            make_extend_cut_profile(both, (beam, ()))

    def test_a_side_left_on_auto_saved_and_opened(self):
        """8, L63 F1, never written: the target leans later to the other leg."""
        for saved, degrees in itertools.product((False, True), (6, -6)):
            with self.subTest(saved=saved, degrees=degrees):
                self.new_document()
                body, u = self.u()
                path, beam = self.beam(body)
                self.doc.recompute()
                trim = make_extend_cut_profile(u, (beam, ()))
                trim.KeepEnd = "Auto"
                self.doc.recompute()
                (cut,) = [ends for ends in ((0,), (1,)) if self.how(trim, body, path, ends) == RIGHT]
                if saved:
                    names = trim.Name, path.sketch.Name
                    self.reopen()
                    trim, path.sketch = (self.doc.getObject(name) for name in names)
                path.put(Placement(V(), Rotation(Z, degrees), V(-60, 160, 0)).multiply(path.place))
                self.doc.recompute()
                self.assertNotEqual(self.how(trim, body, path, cut), WRONG, tuple(trim.Shape.BoundBox.Center))

    def test_a_wall_turned_along_the_leg(self):
        """10, L64 B2, worked out again: the other leg is never cut; in error with its last shape, until it is back."""
        for along in (0, 1):
            with self.subTest(along=along):
                self.new_document()
                bent = self.bent([200, (60, 90, 0), 200], tube(40.0))
                tips = self.tips(bent)
                a, b = (tip + ahead * 40 for tip, ahead in tips)
                across = (b - a).normalize().cross(Z).normalize()
                wall = self.wall((a + b) * 0.5, across)
                home = wall.Placement
                self.doc.recompute()
                trim = self.trim(bent, wall, keep=("End", "Start")[along])
                before = trim.Shape.copy()
                turn = Rotation(across, tips[along][1].cross(Z).normalize())
                wall.Placement = Placement(V(), turn, (a + b) * 0.5).multiply(home)
                self.doc.recompute()
                self.assertFalse(trim.isValid())
                self.same(trim.Shape, before)
                wall.Placement = home
                self.doc.recompute()
                self.assertEqual(trim.getStatusString(), "Valid")
                self.same(trim.Shape, before)

    def test_a_beam_before_one_leg_that_grows_to_both(self):
        """13, L64 B5, worked out again: the first cut stays at its leg, the second at the other, as the beam leans."""
        body, u = self.u()
        path, beam = self.beam(body, 160.0)
        self.doc.recompute()
        first = make_extend_cut_profile(u, (beam, ()))
        self.doc.recompute()
        self.assertEqual(self.how(first, body, path, (0,)), RIGHT)
        path.set("near", 520)
        self.doc.recompute()
        both = make_extend_cut_profile(first, (beam, ()))
        self.doc.recompute()
        self.assertEqual(self.how(both, body, path, (0, 1)), RIGHT)
        for degrees in (5, -10, 5):
            path.put(Placement(V(), Rotation(Z, degrees), V(-60, 160, 0)).multiply(path.place))
            self.doc.recompute()
            with self.subTest(degrees=degrees):
                self.assertEqual([self.how(first, body, path, (0,)), self.how(both, body, path, (0, 1))], [RIGHT] * 2)

    def test_a_rung_cut_twice_at_one_leg(self):
        """14, L64 B6, no memory: in error by script, and when the upper trim is given the target of the lower one."""
        path, bent = self.u()
        self.doc.recompute()
        rung = self.bar(V(150, 0, 0), V(150, 320, 0), tube(20.0, 2.0))
        low = self.trim(rung, (bent, self.face_at(bent, V(150, 20, 0), Y)))
        self.assertTrue(is_bar(low.Shape, V(150, 20, 0), V(150, 320, 0)))
        twice = make_extend_cut_profile(low, low.TrimmingBoundary[0])
        self.doc.recompute()
        self.assertIn("already cuts that end to this target", twice.getStatusString())
        self.assertTrue(twice.Shape.isNull())
        both = self.trim(low, (bent, self.face_at(bent, V(150, 300, 0), -Y)))
        self.assertTrue(is_bar(both.Shape, V(150, 20, 0), V(150, 300, 0)))
        both.TrimmingBoundary = low.TrimmingBoundary
        self.doc.recompute()
        self.assertFalse(both.isValid(), tuple(both.Shape.BoundBox.Center))

    def test_a_bent_target_beveled_and_recomputed_one_by_one(self):
        """17, L64 F2, a name that changed: FreeCAD renaming the face is no pick of the user."""
        path, bent = self.u()
        self.doc.recompute()
        trims = []
        for at, way in ((V(150, 300, 0), -Y), (V(150, 0, 20), Z)):
            bar = self.bar(at + way * 250, at + way * 30, tube(20.0, 2.0))
            trims.append((self.trim(bar, (bent, self.face_at(bent, at, way))), at + way * 250, at))
        for bevel in (30, 0):
            bent.BevelACutY = bent.BevelBCutX = bevel
            recompute_frame_objects(doc=self.doc)
            self.doc.recompute()
            with self.subTest(bevel=bevel):
                self.assertEqual([trim.getStatusString() for trim, _, _ in trims], ["Valid"] * 2)
                self.assertEqual([is_bar(trim.Shape, start, end) for trim, start, end in trims], [True] * 2)

    def test_another_leg_across_a_notch(self):
        """22, L68 B1, worked out again: notched into the far leg, the near one is brought across its free end."""
        for back, by, name in ((50, 150, "past its free end"), (100, 100, "over its free end")):
            with self.subTest(name=name):
                self.new_document()
                scene = Scene(self, NOTCH)
                before = scene.trim.Shape.copy()
                scene.target_path.set("back", back)
                scene.move(Placement(V(0, by, 0), Rotation()))
                self.assert_error(scene, before)
                scene.target_path.set("back", 200)
                scene.move(Placement(V(0, -by, 0), Rotation()))
                self.assert_right(scene)

    def test_one_leg_to_two(self):
        """The class of 22: another leg comes to the free end of a notched bar, that no one asked to cut there."""
        scene = Scene(self, NOTCH)
        before = scene.trim.Shape.copy()
        scene.target_path.set("back", 130)
        scene.move(Placement(V(0, 80, 0), Rotation()))
        self.assert_error(scene, before)

    def test_the_other_side_of_one_bend(self):
        """The class of 22: a bend of 180 degrees is one run; notched where it goes, then met where it comes."""

        def hairpin(legs, radius, at):
            edges = self.route([legs, (radius, 180, 0), legs], Placement(V(0, at, 0), Rotation())).Shape.Edges
            return Part.Wire([edge.Curve.toShape(edge.FirstParameter, edge.LastParameter) for edge in edges])

        for legs in (400, 120):
            with self.subTest(legs=legs):
                self.new_document()
                bent = self.bent([legs, (160, 180, 0), legs], tube(40.0))
                trim = self.notch(self.bar(V(150, 90, 0), V(150, 320, 0), tube(20.0, 2.0)), bent)
                before = trim.Shape.copy()
                bent.Target[0].Shape = hairpin(110, 85, 150)
                self.doc.recompute()
                self.assertEqual(bent.getStatusString(), "Valid")
                self.assertFalse(trim.isValid(), self.y_span(trim) if trim.isValid() else "")
                self.same(trim.Shape, before)

    def test_a_target_left_with_one_edge(self):
        """The class of 21 and 22: with only the other leg it is in error; with its own, or all again, right."""
        for name in (FACE, NOTCH):
            with self.subTest(scene=name):
                self.new_document()
                scene = Scene(self, name)
                before, (sketch, names) = scene.trim.Shape.copy(), scene.piece.Target
                near = min(names, key=lambda edge: sketch.Shape.getElement(edge).CenterOfMass.y)

                def follow(edges, scene=scene, sketch=sketch):
                    scene.piece.Target, scene.piece.AttachmentSupport = (sketch, edges), [(sketch, edges[0])]

                follow([near])
                self.assert_error(scene, before)
                follow(list(names))
                self.assert_right(scene)

    def test_the_edges_of_the_target_in_reverse(self):
        """24, L68 F1, a name that changed: put in Target the other way, never the face of the other side."""
        path, bent = self.u()
        self.doc.recompute()
        trims = []
        for at, way in ((V(150, 300, 0), -Y), (V(150, 20, 0), Y), (V(150, 0, 20), Z), (V(340, 160, 0), -X)):
            bar = self.bar(at + way * 250, at + way * 30, tube(20.0, 2.0))
            trims.append((self.trim(bar, (bent, self.face_at(bent, at, way))), at + way * 250, at))
        sketch, names = bent.Target
        parameter, back = bent.MapPathParameter, bent.MapReversed
        for order, first, turned in ((names[::-1], 1 - parameter, not back), (names, parameter, back)):
            bent.MapPathParameter, bent.MapReversed = first, turned
            bent.Target, bent.AttachmentSupport = (sketch, list(order)), [(sketch, order[0])]
            self.doc.recompute()
            self.assertEqual(bent.getStatusString(), "Valid")
            for index, (trim, start, end) in enumerate(trims):
                with self.subTest(reversed=order != names, trim=index):
                    if order != names and not trim.isValid():
                        continue  # It may ask: no plain edit.
                    self.assertEqual(trim.getStatusString(), "Valid")
                    self.assertTrue(is_bar(trim.Shape, start, end), (tuple(middle(trim.Shape)), trim.Length))

    def drilled_corner(self, tip, height):
        """The faces of the run with a hole at a corner of its end, once the target has another ``height``."""
        y = 320 * tip
        found = self.sweep({"ProfileHeight": height}, 0, 0, tip, lambda at, way: abs(at.y - y) < 21 and at.x < 299)
        self.assertGreaterEqual(len(found), 8)
        self.count(
            {f"Extend / Cut, target with a hole at a corner, height: {name}": how for name, how in found.items()}
        )

    def test_a_drilled_corner_of_the_near_leg(self):
        """25, L68 F2, a name that changed: as many faces as before, with other numbers."""
        self.drilled_corner(0, 6)

    def test_a_drilled_corner_of_the_far_leg(self):
        """25, L68 F2, a name that changed."""
        self.drilled_corner(1, 6)

    def test_a_drilled_target_of_another_size(self):
        """26, L68 F3, a name that changed: the hole is far from the face, and it asked."""
        self.new_document()
        scene = Scene(self, FACE, "hole")
        for size in (46, 34, 40):
            with self.subTest(size=size):
                scene.widen(size)
                self.assert_right(scene)

    def test_the_end_face_of_a_target_that_gets_a_bevel(self):
        """27, L68 F4, a name that changed: a bar to the end of a leg goes on to it as it is cut now."""
        path, bent = self.u()
        self.doc.recompute()
        bar = Path(self, False, Placement(V(-250, 0, 0), Rotation()), near=220.0)
        body = bar.profile(20.0, 2.0)
        self.doc.recompute()
        trim = self.trim(body, (bent, self.face_at(bent, V(0, 18.5, 0), -X)))
        self.assertTrue(is_bar(trim.Shape, V(-250, 0, 0), V()))
        first = (self.tips(bent)[0][0] - V()).Length < 1
        for bevel in (20, 0):
            setattr(bent, "BevelACutY" if first else "BevelBCutY", bevel)
            self.doc.recompute()
            self.assertEqual(bent.getStatusString(), "Valid")
            (cut,) = [
                face for face in bent.Shape.Faces
                if face.findPlane() and face.normalAt(0, 0).x < -0.5 and face.distToShape(Part.Vertex(V()))[0] < 25
                and face.BoundBox.YMin > -21 and face.BoundBox.YMax < 21 and face.BoundBox.XMax < 50
            ]  # fmt: skip
            with self.subTest(bevel=bevel):
                self.assertAlmostEqual(cut.normalAt(0, 0).x, -math.cos(math.radians(bevel)), places=6)
                self.assertEqual(trim.getStatusString(), "Valid")
                plane = cut.CenterOfMass, cut.normalAt(0, 0)
                self.assertTrue(is_piece(trim.Shape, bar, 20.0, 2.0, {1: plane}, Z), trim.Length)


class TestAnotherLineTakesItsPlace(RecordCase):
    """The two cases of the Orquestador (L77)."""

    def test_a_corner_of_the_target_is_rounded(self):
        """Joined with Coincident, both lines keep their names and the arc gets a new one; the piece goes round it."""
        sketch = self.sketch(
            (line(0, 0, 300, 0), arc(300, 60, 60, -90, 0), line(360, 60, 360, 400), line(360, 400, 60, 400))
        )
        for rule in (
            ("Coincident", 0, 1, -1, 1), ("Horizontal", 0), ("Distance", 0, 300), ("Tangent", 0, 2, 1, 1),
            ("Radius", 1, 60), ("Tangent", 1, 2, 2, 1), ("Vertical", 2), ("Coincident", 2, 2, 3, 1), ("Horizontal", 3),
        ):  # fmt: skip
            sketch.addConstraint(Sketcher.Constraint(*rule))
        self.doc.recompute()

        def names(last):
            """The edges of the path up to y = ``last``, whatever their numbers are."""
            return [f"Edge{i}" for i, edge in enumerate(sketch.Shape.Edges, 1) if edge.CenterOfMass.y < last]

        (bent,) = make_profile([(sketch, names(399))], **tube(40.0))
        self.doc.recompute()
        made = []
        for at, way in ((V(150, 20, 0), Y), (V(340, 200, 0), -X), (V(150, 0, 20), Z)):
            start = at + way * 200
            bar = self.bar(start, at + way * 30, tube(20.0, 2.0))
            made.append((self.trim(bar, (bent, self.face_at(bent, at, way))), start, at))
        body = self.bar(V(150, 200, 0), V(150, 0, 0), tube(20.0, 2.0))
        made.append((self.notch(body, bent), V(150, 200, 0), V(150, 20, 0)))

        def check(what):
            self.doc.recompute()
            self.assertEqual(bent.getStatusString(), "Valid")
            for index, (trim, start, end) in enumerate(made):
                with self.subTest(what=what, trim=index):
                    self.assertEqual(trim.getStatusString(), "Valid")
                    self.assertTrue(is_bar(trim.Shape, start, end), tuple(middle(trim.Shape)))

        length = bent.Length.Value
        sketch.fillet(2, 2, 50.0)
        check("rounded")
        self.assertEqual(sketch.Shape.Edges.__len__(), 5)
        self.assertAlmostEqual(bent.Length.Value, length - 50, places=3)
        (whole,) = make_profile([(sketch, names(1e9))], **tube(40.0))
        for name in ("MapPathParameter", "MapReversed", "AttachmentSupport", "Target"):
            setattr(bent, name, getattr(whole, name))
        check("over all the lines")
        self.assertGreater(bent.Length.Value, length + 200)

    def redrawn(self, scene_of):
        """(target, trim) with the last leg of the target and its arc deleted, saved, opened, and two others drawn in
        the same order, that take their names: the leg is 20 mm farther now."""
        curves = [line(0, 0, 300, 0), arc(300, 60, 60, -90, 0), line(360, 60, 360, 260)]
        sketch = self.sketch((*curves, arc(300, 260, 60, 0, 90), line(300, 320, 0, 320)))

        def edge(x, y):
            """The name FreeCAD gives the line through (x, y), and the one of its geometry."""
            at = Part.Vertex(V(x, y, 0))
            edges = enumerate(sketch.Shape.Edges, 1)
            name = next(f"Edge{i}" for i, found in edges if found.distToShape(at)[0] < 1e-6)
            return name, sketch.Shape.getElementMappedName(name).split(";")[0]

        bent = self.make(sketch, tube(40.0))
        trim = scene_of(bent)
        old = edge(150, 320)[1], edge(300 + 60 * math.sqrt(0.5), 260 + 60 * math.sqrt(0.5))[1]
        sketch.delGeometries([3, 4])
        self.doc.recompute()
        names = [obj.Name for obj in (sketch, bent, trim)]
        self.reopen()
        sketch, bent, trim = (self.doc.getObject(name) for name in names)
        sketch.addGeometry(arc(280, 260, 80, 0, 90), False)
        sketch.addGeometry(line(280, 340, 0, 340), False)
        self.doc.recompute()
        new = edge(150, 340)[1], edge(280 + 80 * math.sqrt(0.5), 260 + 80 * math.sqrt(0.5))[1]
        self.assertEqual(new, old)
        (whole,) = make_profile([(sketch, [])], **tube(40.0))
        for name in ("MapPathParameter", "MapReversed", "AttachmentSupport", "Target"):
            setattr(bent, name, getattr(whole, name))
        self.doc.removeObject(whole.Name)
        trim.touch()
        self.doc.recompute()
        self.assertEqual((bent.getStatusString(), len(bent.Target[1])), ("Valid", 5))
        return trim

    def assert_asks(self, trim):
        box = trim.Shape.optimalBoundingBox(False)
        self.assertFalse(trim.isValid(), f"Valid from {box.YMin:.1f} to {box.YMax:.1f}")
        self.assertTrue(is_bar(trim.Shape, V(150, 90, 0), V(150, 300, 0)))

    def test_a_leg_drawn_again_that_takes_its_name_and_that_of_its_arc(self):
        """Extend / Cut to a face of the leg."""

        def trim(bent):
            bar = self.bar(V(150, 90, 0), V(150, 250, 0), tube(20.0, 2.0))
            return self.trim(bar, (bent, self.face_at(bent, V(150, 300, 0), -Y)))

        self.assert_asks(self.redrawn(trim))

    def test_a_notch_in_a_leg_drawn_again_that_takes_both_names(self):
        def trim(bent):
            return self.notch(self.bar(V(150, 90, 0), V(150, 335, 0), tube(20.0, 2.0)), bent)

        self.assert_asks(self.redrawn(trim))


class RecordOf:
    """The record of the trim of ``scene``: only the user changes it, and a recompute only checks it."""

    scene = ""

    def far_away(self, scene, back=1):
        """The target where the trim cannot meet it, or, ``back`` -1, back from there."""
        scene.move(Placement(V(-800, -900, 0) * back, Rotation()))

    def test_many_small_moves_and_back(self):
        """One way in small steps, until another leg or none is there, and back at once: as at the start. Then in sizes
        of twice the wall, the inner side where the outer one was."""
        scene = Scene(self, self.scene)
        place, whole = scene.target_path.place, scene.trim.Shape.copy()
        for way in (V(0, 18, 0), V(-10, -18, 0)):
            for step in range(6):
                scene.move(Placement(way, Rotation()))
                scene.turn(0.5)
                self.assertNotEqual(scene.judged(), WRONG, (tuple(way), step, scene.now()))
            scene.target_path.put(place)
            self.assert_right(scene)
            self.same(scene.trim.Shape, whole)
        for size in (46, 52, 58, 40):
            scene.resize(size)
            self.assertEqual(scene.judged(), RIGHT, (size, scene.now()))

    def test_away_and_back(self):
        """In error it keeps its last shape; back as it was, it is right with nothing asked."""
        scene = Scene(self, self.scene)
        before = scene.trim.Shape.copy()
        self.far_away(scene)
        if scene.judged() == ERROR:
            self.assert_error(scene, before)
        else:
            self.assert_right(scene)
        self.far_away(scene, -1)
        self.assert_right(scene)

    def test_undo_and_redo_with_the_recompute_out_of_the_step(self):
        scene = Scene(self, self.scene)
        start = scene.target_path.place
        for change in (lambda: scene.move(MOVED_IN_A_STEP), lambda: self.far_away(scene)):
            scene.target_path.put(start)
            self.doc.recompute()
            self.step(change)
            place, how = scene.target_path.place, scene.judged()
            self.assertNotEqual(how, WRONG, scene.now())
            self.doc.undo()
            scene.target_path.place = start
            self.assert_right(scene)
            self.doc.redo()
            scene.target_path.place = place
            self.assertEqual(scene.judged(), how, scene.now())

    def test_saved_and_opened_then_moved(self):
        """Also saved in error."""
        scene = Scene(self, self.scene)
        scene.reopen()
        scene.move(MOVED_IN_A_STEP)
        self.assert_right(scene)
        self.far_away(scene)
        how = scene.judged()
        self.assertNotEqual(how, WRONG, scene.now())
        scene.reopen()
        self.assertEqual(scene.judged(), how, scene.now())
        self.far_away(scene, -1)
        self.assert_right(scene)

    def test_copied(self):
        """With all it is made from: the copy goes with its own target, and the first one stays."""
        scene = Scene(self, self.scene)
        made = scene.made()
        copies = self.doc.copyObject(list(dict.fromkeys(made)), False)
        copied = dict(zip([obj.Name for obj in dict.fromkeys(made)], copies))
        self.assert_right(scene)
        scene.take([copied[obj.Name] for obj in made])
        self.assertEqual(scene.trim.TrimmingBoundary[0][0], scene.target)
        self.assert_right(scene)
        place = scene.target_path.place
        scene.move(MOVED_IN_A_STEP)
        self.assert_right(scene)
        scene.take(made)
        scene.target_path.place = place
        self.assert_right(scene)


MOVED_IN_A_STEP = Placement(V(3, 4, 0), Rotation())


class TestRecordStraightToBent(RecordOf, RecordCase):
    scene = FACE


class TestRecordBentToStraight(RecordOf, RecordCase):
    scene = WHOLE


class TestRecordBentToBent(RecordOf, RecordCase):
    scene = BOTH


class TestRecordNotchOneLeg(RecordOf, RecordCase):
    scene = NOTCH


class TestRecordNotchLegToLeg(RecordOf, RecordCase):
    scene = RUNG


class TestOnlyTheUserChangesIt(RecordCase):
    def steps(self, scene, first, second):
        """Undone and redone, with the recompute out of the step: what it met before, and what the user asked for."""
        for _ in range(2):
            self.doc.undo()
            scene.meets = first
            self.assert_right(scene)
            self.doc.redo()
            scene.meets = second
            self.assert_right(scene)

    def test_another_face_picked_in_the_panel(self):
        scene = Scene(self, FACE)
        first, second = scene.meets, {0: near_inside}
        panel = self.panel(ExtendCutTaskPanel, scene.trim)
        panel.set_target(scene.target, (self.face_at(scene.target, *near_inside(scene.target_path, 40.0)),))
        panel._flip([scene.body])
        self.assertTrue(panel.accept(), panel._error)
        scene.meets = second
        self.assert_right(scene)
        self.steps(scene, first, second)
        scene.move(MOVED_IN_A_STEP)
        self.assert_right(scene)

    def test_cancel_changes_nothing(self):
        scene = Scene(self, FACE)
        for undo in (1, 0):
            self.doc.UndoMode = undo
            panel = self.panel(ExtendCutTaskPanel, scene.trim)
            panel.set_target(scene.target, (self.face_at(scene.target, *near_inside(scene.target_path, scene.size)),))
            panel._flip([scene.body])
            panel._update_preview(force=True)
            panel.reject()
            with self.subTest(undo=undo):
                self.assert_right(scene)
                scene.move(MOVED_IN_A_STEP)
                self.assert_right(scene)
                scene.move(MOVED_IN_A_STEP.inverse())
                self.assert_right(scene)

    def test_keep_end_of_a_bent_body(self):
        """The beam goes before both legs: the other one is cut, in the step of KeepEnd."""
        scene = Scene(self, WHOLE)
        scene.target_path.set("near", 800)
        self.assert_right(scene)
        first, second = scene.meets, {1: near_outside}
        other = {"Start": "End", "End": "Start"}[scene.trim.KeepEnd]
        self.step(lambda: setattr(scene.trim, "KeepEnd", other))
        scene.meets = second
        self.assert_right(scene)
        self.steps(scene, first, second)
        scene.turn(3)
        self.assert_right(scene)

    def test_a_notch_picked_again(self):
        """Another leg is across it: in error until the target is picked again; then it is cut as it is now."""
        scene = Scene(self, NOTCH)
        first, second = scene.meets, {1: near_outside}
        place, back = scene.target_path.place, scene.target_path.sizes["back"]

        def across():
            scene.target_path.set("back", 50)
            scene.move(Placement(V(0, 150, 0), Rotation()))

        self.step(across)
        with self.subTest("asks"):
            self.assertEqual(scene.judged(), ERROR, scene.now())
        panel = self.panel(NotchTaskPanel, scene.trim)
        steps = self.doc.UndoCount
        panel.set_target(scene.target, ("",))
        self.assertTrue(panel.accept(), panel._error)
        scene.meets = second
        self.assert_right(scene)
        self.assertEqual(self.doc.UndoCount, steps + 1)
        self.doc.undo()
        with self.subTest("asks again"):
            self.assertEqual(scene.judged(), ERROR, scene.now())
        self.doc.undo()
        scene.meets, scene.target_path.place, scene.target_path.sizes["back"] = first, place, back
        self.assert_right(scene)


# The properties of a trim before any record: a straight piece trimmed to a straight one gets no other.
PROPERTIES = (
    "ApproxWeight CatalogFamily CustomProfile Cutout CuttingAngleA CuttingAngleB ExpressionEngine Family Height "
    "KeepEnd Label Label2 Length Material MaxProFrameVersion MiterExtend MiterGap PID Placement Price Proxy Shape "
    "ShapeMaterial SizeName TrimGap TrimmedBody TrimmedProfileType TrimmingBoundary Visibility WholeEnds "
    "Width _ElementMapVersion"
)


class TestStraightToStraight(ErrorsCase):
    """It keeps nothing new and is cut as before."""

    def nothing_new_and_the_same_shapes(self, name):
        scene = Scene(self, name)
        self.assertEqual(sorted(scene.trim.PropertiesList), PROPERTIES.split())
        for edit, change in (SIZES | SAVED | MOVES).items():
            if (name, edit) == ("straight notch", "all tilted"):
                continue  # The target turns about its path: what a corner of it cuts is not told here.
            change(scene)
            with self.subTest(edit=edit):
                self.assert_right(scene)
                self.assertEqual(sorted(scene.trim.PropertiesList), PROPERTIES.split())

    def test_to_a_face(self):
        self.nothing_new_and_the_same_shapes("straight face")

    def test_to_a_whole_piece(self):
        self.nothing_new_and_the_same_shapes("straight whole")

    def test_notched(self):
        self.nothing_new_and_the_same_shapes("straight notch")


if __name__ == "__main__":
    unittest.main()
