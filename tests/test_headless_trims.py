"""The trim, hole and interlock factories take explicit inputs and run without the GUI
(odd/tasks/headless-factories.md, T4: S3, S4).

Each factory runs in a freecadcmd child (``run_in_freecadcmd``) on a document of profiles made by
``profile_factory.make_profile``: what it makes recomputes Valid, and an unknown Name, a sub-element that is not one
or an unknown choice raises ValueError naming the valid options and leaves the objects of the document as they were.
"""

import re
import sys
import unittest

from test_headless_import import REPO, run_in_freecadcmd

SCENARIOS = r"""
import json
import traceback

import FreeCAD as App
import Part

from freecad.maxproframe import profile_factory

results = {"gui_up": bool(App.GuiUp)}
X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)


def names(doc):
    return sorted(obj.Name for obj in doc.Objects)


def refused(call, doc):
    # The error of ``call`` (its type and message), and whether the objects of ``doc`` stayed the same.
    before = names(doc)
    try:
        call()
    except Exception as error:
        return {"type": type(error).__name__, "message": str(error), "unchanged": names(doc) == before}
    return {"type": None, "message": None, "unchanged": names(doc) == before}


def scenario(function):
    try:
        results[function.__name__] = function()
    except BaseException as error:
        results[function.__name__] = {
            "error": "%s: %s" % (type(error).__name__, error), "trace": traceback.format_exc()[-3000:]
        }
    return function


def scene(name, *edges, labels):
    # A document with the sketch "Path" of ``edges`` and one 40 x 40 x 3 tube per edge, labelled ``labels``.
    doc = App.newDocument(name)
    path = doc.addObject("Sketcher::SketchObject", "Path")
    for a, b in edges:
        path.addGeometry(Part.LineSegment(App.Vector(*a), App.Vector(*b)))
    doc.recompute()
    edge_names = ["Edge%d" % (index + 1) for index in range(len(edges))]
    tubes = profile_factory.make_profile([("Path", edge_names)], "Square Hollow", "40x3.0", doc=doc)
    for tube, label in zip(tubes, labels):
        tube.Label = label
    doc.recompute()
    return (doc, *tubes)


def corner(name):
    # An L: Bottom along +X up to (300, 0), Right from there along +Y.
    return scene(name, ((0, 0, 0), (300, 0, 0)), ((300, 0, 0), (300, 200, 0)), labels=("Bottom", "Right"))


def tee(name):
    # A T: Crossbar along +X up to the middle of Rail, which runs along Y at x = 300.
    return scene(name, ((0, 0, 0), (300, 0, 0)), ((300, -200, 0), (300, 200, 0)), labels=("Crossbar", "Rail"))


def face_towards(obj, direction):
    # Name of the planar face of ``obj`` whose outward normal runs along ``direction``, farthest that way.
    faces = [
        (face.CenterOfMass.dot(direction), "Face%d" % index)
        for index, face in enumerate(obj.Shape.Faces, start=1)
        if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).getAngle(direction) < 1e-6
    ]
    return max(faces)[1]


def status(*objects):
    return [obj.getStatusString() for obj in objects]


@scenario
def end_miter():
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

    doc, bottom, right = corner("HeadlessEndMiter")
    A, B = bottom.Name, right.Name
    refusals = {
        "body": refused(lambda: make_end_miter_profile("Profle", [B], doc=doc), doc),
        "not a piece": refused(lambda: make_end_miter_profile("Path", [B], doc=doc), doc),
        "boundary": refused(lambda: make_end_miter_profile(A, ["Rigth"], doc=doc), doc),
        "sub": refused(lambda: make_end_miter_profile(bottom, [(right, "Face99")]), doc),
    }
    count = len(doc.Objects)
    by_name = make_end_miter_profile(A, [B], doc=doc)
    # The positional form the Miter Ends panel and the scripts use.
    by_object = make_end_miter_profile(right, [(bottom, "")], True, 0.5)
    doc.recompute()
    return {
        "names": [A, B],
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "status": status(by_name, by_object),
        "type": [obj.TrimmedProfileType for obj in (by_name, by_object)],
        "body": [obj.TrimmedBody.Name for obj in (by_name, by_object)],
        "boundary": [[link[0].Name for link in obj.TrimmingBoundary] for obj in (by_name, by_object)],
        "gap": by_object.MiterGap.Value,
    }


@scenario
def end_miter_forms():
    # Pinning: a drill hole (a cutout) as the body, as make_target_joint takes it, and boundaries given as a list of
    # faces and as a path into a Part.
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
    from freecad.maxproframe.drill_hole import make_drill_hole

    doc, bottom, right = corner("HeadlessEndMiterForms")
    top = face_towards(bottom, Z)
    corner_vertex = next(
        "Vertex%d" % index
        for index, vertex in enumerate(bottom.Shape.Vertexes, start=1)
        if any(vertex.Point.isEqual(other.Point, 1e-3) for other in bottom.Shape.getElement(top).Vertexes)
    )
    hole = make_drill_hole((bottom, top), corner_vertex)
    doc.recompute()
    faces = [face_towards(right, -X), face_towards(right, Z)]
    box = doc.addObject("App::Part", "Box")
    box.addObject(right)
    doc.recompute()
    count = len(doc.Objects)
    on_hole = make_end_miter_profile(hole, [right])
    listed = make_end_miter_profile(hole.Name, [(right.Name, faces)], doc=doc)
    path = make_end_miter_profile(hole, [(box, "%s.%s" % (right.Name, faces[0]))])
    refused_path = refused(lambda: make_end_miter_profile(hole, [(box, "%s.Face99" % right.Name)]), doc)
    return {
        "hole": hole.Name,
        "created": len(doc.Objects) - count,
        "body": [obj.TrimmedBody.Name for obj in (on_hole, listed, path)],
        "boundary": [
            [[link[0].Name, list(link[1])] for link in obj.TrimmingBoundary] for obj in (on_hole, listed, path)
        ],
        "faces": faces,
        "right": right.Name,
        "refused path": refused_path,
    }


@scenario
def notch():
    from freecad.maxproframe.create_notch_tool import make_notch_profile

    doc, bottom, right = corner("HeadlessNotch")
    A, B = bottom.Name, right.Name
    refusals = {
        "body": refused(lambda: make_notch_profile("Profle", B, doc=doc), doc),
        "target": refused(lambda: make_notch_profile(B, "Botom", doc=doc), doc),
        "not a piece": refused(lambda: make_notch_profile("Path", A, doc=doc), doc),
    }
    count = len(doc.Objects)
    obj = make_notch_profile(B, A, 1.0, doc=doc)
    doc.recompute()
    return {
        "names": [A, B],
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "status": status(obj),
        "type": obj.TrimmedProfileType,
        "body": obj.TrimmedBody.Name,
        "boundary": [[link[0].Name, list(link[1])] for link in obj.TrimmingBoundary],
        "gap": obj.TrimGap.Value,
    }


@scenario
def extend_cut():
    from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile, make_target_joint

    doc, bottom, right = corner("HeadlessExtendCut")
    A, B = bottom.Name, right.Name
    face = face_towards(right, -X)
    refusals = {
        "body": refused(lambda: make_extend_cut_profile("Profle", (B, face), doc=doc), doc),
        "target": refused(lambda: make_extend_cut_profile(A, ("Rigth", face), doc=doc), doc),
        "face": refused(lambda: make_extend_cut_profile(A, (B, "Face99"), doc=doc), doc),
        "edge": refused(lambda: make_extend_cut_profile(bottom, (right, ("Edge1",))), doc),
        "joint": refused(lambda: make_target_joint(A, (B, face), "Mitre", doc=doc), doc),
        "not a piece": refused(lambda: make_target_joint("Path", (B, face), "Notch", doc=doc), doc),
    }
    count = len(doc.Objects)
    by_name = make_extend_cut_profile(A, (B, face), doc=doc)
    doc.recompute()
    cut_status = status(by_name)
    # The positional form the Extend / Cut panel and the scripts use, here a whole-profile target.
    joint = make_target_joint(right, (bottom, ()), "Notch")
    doc.recompute()
    return {
        "names": [A, B],
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "status": cut_status + status(joint),
        "type": [obj.TrimmedProfileType for obj in (by_name, joint)],
        "boundary": [[[link[0].Name, list(link[1])] for link in obj.TrimmingBoundary] for obj in (by_name, joint)],
        "face": face,
    }


@scenario
def drill_hole():
    from freecad.maxproframe.drill_hole import make_drill_hole

    doc, bottom, right = corner("HeadlessDrillHole")
    A, B = bottom.Name, right.Name
    face = face_towards(bottom, Z)
    face_shape = bottom.Shape.getElement(face)
    on_face = [
        "Vertex%d" % index
        for index, vertex in enumerate(bottom.Shape.Vertexes, start=1)
        if any(vertex.Point.isEqual(other.Point, 1e-3) for other in face_shape.Vertexes)
    ]
    on_plane = [
        "Vertex%d" % index
        for index, vertex in enumerate(bottom.Shape.Vertexes, start=1)
        if abs((vertex.Point - face_shape.CenterOfMass).dot(Z)) <= 1e-3
    ]
    off_face = next(
        "Vertex%d" % index for index in range(1, len(bottom.Shape.Vertexes) + 1) if "Vertex%d" % index not in on_plane
    )
    curved = next(
        "Face%d" % index for index, f in enumerate(right.Shape.Faces, 1) if not isinstance(f.Surface, Part.Plane)
    )
    refusals = {
        "object": refused(lambda: make_drill_hole(("Profle", face), on_face[0], doc=doc), doc),
        "not a piece": refused(lambda: make_drill_hole(("Path", "Edge1"), "Vertex1", doc=doc), doc),
        "face": refused(lambda: make_drill_hole((A, "Face99"), on_face[0], doc=doc), doc),
        "vertex": refused(lambda: make_drill_hole((bottom, (face,)), "Vertex999"), doc),
        "off face": refused(lambda: make_drill_hole((bottom, (face,)), off_face), doc),
        "faces": refused(lambda: make_drill_hole((bottom, (face, "Face1")), on_face[0]), doc),
        "no face": refused(lambda: make_drill_hole((bottom, ()), on_face[0]), doc),
    }
    count = len(doc.Objects)
    by_name = make_drill_hole((A, face), on_face[0], doc=doc)
    doc.recompute()
    made = len(doc.Objects) - count
    # A face that is not planar is made, as the Drill Hole panel never gives it: its recompute tells why it fails.
    on_curved = make_drill_hole((right, curved), "Vertex1")
    doc.recompute()
    return {
        "names": [A, B],
        "refusals": refusals,
        "created": made,
        "status": status(by_name),
        "curved status": on_curved.getStatusString(),
        "base": [by_name.baseObject[0].Name, list(by_name.baseObject[1])],
        "vertex": by_name.ReferenceVertex,
        "face": face,
        "on face": on_face,
        "on plane": on_plane,
        "off face": off_face,
        "curved": curved,
        "cut": round(bottom.Shape.Volume - by_name.Shape.Volume, 3),
    }


@scenario
def drill_hole_coplanar():
    # An IPE: the two faces under its top flange, one each side of the web, lie in one plane. The hole is placed from
    # a vertex of the other face, moved to the middle of the face it drills.
    from freecad.maxproframe.drill_hole import make_drill_hole

    doc = App.newDocument("HeadlessDrillCoplanar")
    path = doc.addObject("Sketcher::SketchObject", "Path")
    path.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(300, 0, 0)))
    doc.recompute()
    (beam,) = profile_factory.make_profile([(path, ["Edge1"])], "IPE", "100", doc=doc)
    doc.recompute()
    down = [
        (index, face)
        for index, face in enumerate(beam.Shape.Faces, start=1)
        if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).getAngle(-Z) < 1e-6
    ]
    top = max(face.CenterOfMass.z for _, face in down)
    (index, face), (_, other) = [(i, f) for i, f in down if abs(f.CenterOfMass.z - top) < 1e-6]

    def at(vertex, shape):
        return any(vertex.Point.isEqual(corner.Point, 1e-6) for corner in shape.Vertexes)

    vertex_index, vertex = next(
        (i, v) for i, v in enumerate(beam.Shape.Vertexes, start=1) if at(v, other) and not at(v, face)
    )
    count = len(doc.Objects)
    hole = make_drill_hole((beam, "Face%d" % index), "Vertex%d" % vertex_index)
    hole.OffsetAlong = abs(face.CenterOfMass.x - vertex.Point.x)
    hole.OffsetAcross = abs(face.CenterOfMass.y - vertex.Point.y)
    doc.recompute()
    return {
        "created": len(doc.Objects) - count,
        "status": status(hole),
        "vertex": hole.ReferenceVertex,
        "expected vertex": "Vertex%d" % vertex_index,
        "beam": beam.Name,
        "base": [hole.baseObject[0].Name, list(hole.baseObject[1])],
        "face": "Face%d" % index,
        "cut": round(beam.Shape.Volume - hole.Shape.Volume, 3),
    }


@scenario
def tab_interlock():
    from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
    from freecad.maxproframe.tab_interlock import make_tab_interlock, tab_pieces

    doc, crossbar, rail = tee("HeadlessTabs")
    A, B = crossbar.Name, rail.Name
    trim = make_extend_cut_profile(crossbar, (rail, (face_towards(rail, -X),)))
    doc.recompute()
    wall, rail_face = face_towards(trim, Y), face_towards(rail, -X)
    refusals = {
        "crossbar": refused(lambda: make_tab_interlock("Trimm", wall, B, rail_face, doc=doc), doc),
        "rail": refused(lambda: make_tab_interlock(trim.Name, wall, "Rial", rail_face, doc=doc), doc),
        "face": refused(lambda: make_tab_interlock(trim.Name, wall, B, "Face99", doc=doc), doc),
        "edge": refused(lambda: make_tab_interlock(trim.Name, wall, B, "Edge1", doc=doc), doc),
        "vertex": refused(lambda: make_tab_interlock(trim.Name, wall, B, "Vertex1", doc=doc), doc),
        "tip": refused(lambda: make_tab_interlock(trim, wall, rail, rail_face, Tip="Pointy"), doc),
        "setting": refused(lambda: make_tab_interlock(trim, wall, rail, rail_face, Colour=1), doc),
        "faces": refused(lambda: make_tab_interlock(trim, (wall, "Face1"), rail, rail_face), doc),
    }
    count = len(doc.Objects)
    obj = make_tab_interlock(trim.Name, wall, B, rail_face, doc=doc, Count=2, Length=3.0)
    doc.recompute()
    return {
        "names": [A, B],
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "status": status(obj, *tab_pieces(obj)),
        "pieces": [obj.PieceA.Name, obj.PieceB.Name],
        "count": obj.Count,
    }


@scenario
def miter_fingers():
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
    from freecad.maxproframe.miter_finger_interlock import MiterFace, make_miter_fingers, miter_pieces

    doc, bottom, right = corner("HeadlessMiterFingers")
    A, B = bottom.Name, right.Name
    miter_a = make_end_miter_profile(bottom, [right], True, 0.0)
    miter_b = make_end_miter_profile(right, [bottom], True, 0.0)
    doc.recompute()
    face_a, face_b = face_towards(miter_a, Y), face_towards(miter_b, -X)
    first, second = (miter_a.Name, face_a), (miter_b.Name, face_b)
    refusals = {
        "piece": refused(lambda: make_miter_fingers(("Mitre", face_a), second, doc=doc), doc),
        "face": refused(lambda: make_miter_fingers(first, (miter_b.Name, "Face99"), doc=doc), doc),
        "edge": refused(lambda: make_miter_fingers(first, (miter_b.Name, "Edge1"), doc=doc), doc),
        "vertex": refused(lambda: make_miter_fingers(first, (miter_b.Name, "Vertex1"), doc=doc), doc),
        "tip": refused(lambda: make_miter_fingers(first, second, doc=doc, Tip="Pointy"), doc),
        "setting": refused(lambda: make_miter_fingers(first, second, doc=doc, Colour=1), doc),
    }
    count = len(doc.Objects)
    obj = make_miter_fingers(first, second, doc=doc, Count=3)
    doc.recompute()
    made = {
        "names": [A, B],
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "status": status(obj, *miter_pieces(obj)),
        "pieces": [obj.PieceA.Name, obj.PieceB.Name],
    }
    # The MiterFace form the Interlock panel gives, on a corner of its own.
    doc, bottom, right = corner("HeadlessMiterFingersFaces")
    miter_a = make_end_miter_profile(bottom, [right], True, 0.0)
    miter_b = make_end_miter_profile(right, [bottom], True, 0.0)
    doc.recompute()
    obj = make_miter_fingers(
        MiterFace(miter_a, face_towards(miter_a, Y), None), MiterFace(miter_b, face_towards(miter_b, -X), None)
    )
    doc.recompute()
    made["faces status"] = status(obj, *miter_pieces(obj))
    return made


@scenario
def interlock_on_a_bar():
    # A vertex, with and without its point, and an edge without a point, given for a face of a Folded Bar of Bottom
    # and Right; the other face is a wall of a loose tube, Post (T4d: L32).
    from freecad.maxproframe.folded_bar import make_folded_bar
    from freecad.maxproframe.miter_finger_interlock import make_miter_fingers
    from freecad.maxproframe.tab_interlock import make_tab_interlock
    from freecad.maxproframe.unfolded_geometry import CornerSettings

    doc, bottom, right, post = scene(
        "HeadlessInterlockOnABar",
        ((0, 0, 0), (300, 0, 0)),
        ((300, 0, 0), (300, 200, 0)),
        ((0, 100, 0), (200, 100, 0)),
        labels=("Bottom", "Right", "Post"),
    )
    bar = make_folded_bar([bottom, right], CornerSettings(outer_radius=8.0, k_factor=0.4, key=False), doc=doc)
    doc.recompute()
    if bar.Shape.isNull():
        # Said by the status check of the test, before any refusal.
        return {"status": status(bar), "refusals": {}}
    wall = face_towards(post, -Y)
    vertex = bar.Shape.Vertexes[0].Point

    def flat_faces_through(point):
        return [
            face
            for face in bar.Shape.Faces
            if isinstance(face.Surface, Part.Plane) and face.distToShape(Part.Vertex(point))[0] <= 1e-6
        ]

    # A straight edge along Bottom whose center lies on one flat face only: where a wall meets a rounded corner.
    edge = next(
        (
            "Edge%d" % index
            for index, shape in enumerate(bar.Shape.Edges, start=1)
            if isinstance(shape.Curve, Part.Line)
            and 50 < shape.CenterOfMass.x < 250
            and abs(shape.CenterOfMass.y) < 20
            and len(flat_faces_through(shape.CenterOfMass)) == 1
        ),
        None,
    )
    if edge is None:
        # Said by the test, before any refusal.
        return {"status": status(bar), "edge": None, "refusals": {}}
    subs = {"vertex": ("Vertex1", None), "vertex at its point": ("Vertex1", vertex), "edge": (edge, None)}
    refusals = {}
    for kind, (sub, point) in subs.items():
        refusals["tabs " + kind] = refused(
            lambda: make_tab_interlock(post.Name, wall, bar.Name, sub, rail_point=point, doc=doc), doc
        )
        refusals["fingers " + kind] = refused(
            lambda: make_miter_fingers((post.Name, wall), (bar.Name, sub, point), doc=doc), doc
        )
    return {"refusals": refusals, "status": status(bar), "edge": edge}


@scenario
def folded_corner():
    from freecad.maxproframe.folded_corner import make_folded_corner
    from freecad.maxproframe.unfolded_geometry import CornerSettings

    doc, bottom, right = corner("HeadlessFoldedCorner")
    A, B = bottom.Name, right.Name
    settings = CornerSettings(outer_radius=5.0)
    refusals = {
        "piece": refused(lambda: make_folded_corner(A, "Profle", B, settings, doc=doc), doc),
        "joint": refused(
            lambda: make_folded_corner(bottom, bottom, right, CornerSettings(outer_radius=5.0, joint="Bent")), doc
        ),
    }
    count = len(doc.Objects)
    by_name = make_folded_corner(A, A, B, settings, doc=doc)
    by_object = make_folded_corner(bottom, bottom, right, settings, True)
    doc.recompute()
    return {
        "names": [A, B],
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "status": status(by_name, by_object),
        "pieces": [[obj.PieceA.Name, obj.PieceB.Name] for obj in (by_name, by_object)],
        "open": [obj.Open for obj in (by_name, by_object)],
        "radius": by_name.OuterRadius.Value,
    }


print("HEADLESS-RESULT " + json.dumps(results))
"""

# Messages of _utils.resolve_object, check_subelement and check_choice.
NO_OBJECT = r"No object named or labelled '{}' in document '{}'\. (Valid|Closest): .*{}"
NOT_A_FACE = r"'{}' is not a face of {}\. Valid: Face1\.\.Face\d+$"
NOT_AN_ELEMENT = r"'{}' is not a sub-element of {}\. Valid: Face1\.\.Face\d+, Edge1\.\.Edge\d+, Vertex1\.\.Vertex\d+$"
# An edge given for a face of an interlock: the refusal the Interlock panel shows (L28).
NO_FLAT = "There is no T joint between Crossbar and Rail: pick a flat face of each tube."
NOT_INNER = "The faces of Bottom and Right are not the inner walls of an End Miter corner between them."
# A vertex of a Folded Bar given for a face: folded_bar.straight_part_message (T4d: L32).
STRAIGHT_PART = "Click a straight part of the folded bar."
# An edge along Bottom given without a point for a face of the bar: the face under its center, which Post runs along.
ALONG = "There is no T joint between Post and Bottom: Post runs along the face of Bottom."
NO_MITERS = (
    "The fingers of the corner between Post and Bottom need an End Miter of each tube against the other: make them "
    "with Miter Ends."
)


class HeadlessTrimsTest(unittest.TestCase):
    """Each trim, hole and interlock factory, called in freecadcmd with object Names and an explicit document."""

    @classmethod
    def setUpClass(cls):
        prelude = f"import freecad\nfreecad.__path__.insert(0, {str(REPO / 'freecad')!r})\n"
        cls.results = run_in_freecadcmd(prelude + SCENARIOS, timeout=600)

    def scenario(self, name):
        self.assertFalse(self.results["gui_up"], "freecadcmd must run without the GUI")
        result = self.results[name]
        self.assertNotIn("error", result, result.get("trace"))
        return result

    def assertRefused(self, refusal, pattern, kind="ValueError"):
        """``refusal`` is a ``kind`` error whose message matches ``pattern`` and that left the document as it was."""
        self.assertEqual(kind, refusal["type"], refusal["message"])
        self.assertRegex(refusal["message"], pattern)
        self.assertTrue(refusal["unchanged"], refusal["message"])

    def test_end_miter(self):
        result = self.scenario("end_miter")
        refusals = result["refusals"]
        a, b = result["names"]

        self.assertRefused(refusals["body"], NO_OBJECT.format("Profle", "HeadlessEndMiter", a))
        self.assertRefused(refusals["not a piece"], r"^Path is not a profile$")
        self.assertRefused(refusals["boundary"], NO_OBJECT.format("Rigth", "HeadlessEndMiter", b))
        self.assertRefused(
            refusals["sub"],
            rf"'Face99' is not a sub-element of {b} \('Right'\)\. Valid: Face1\.\.Face\d+, Edge1\.\.Edge\d+, "
            r"Vertex1\.\.Vertex\d+$",
        )
        self.assertEqual(2, result["created"])
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertEqual(["End Miter", "End Miter"], result["type"])
        self.assertEqual([a, b], result["body"])
        self.assertEqual([[b], [a]], result["boundary"])
        self.assertEqual(0.5, result["gap"])

    def test_end_miter_on_a_drill_hole_with_list_and_path_boundaries(self):
        # Pinning: the body check of make_target_joint (a cutout or drill hole is a body), the sub-element forms.
        result = self.scenario("end_miter_forms")
        hole, right, faces = result["hole"], result["right"], result["faces"]

        self.assertEqual(3, result["created"])
        self.assertEqual([hole] * 3, result["body"])
        self.assertEqual([[[right, [""]]], [[right, faces]], [["Box", [f"{right}.{faces[0]}"]]]], result["boundary"])
        self.assertRefused(
            result["refused path"], rf"^'{right}\.Face99' is not a sub-element of {right} \('Right'\)\. Valid: "
        )

    def test_notch(self):
        result = self.scenario("notch")
        refusals = result["refusals"]
        a, b = result["names"]

        self.assertRefused(refusals["body"], NO_OBJECT.format("Profle", "HeadlessNotch", a))
        self.assertRefused(refusals["target"], NO_OBJECT.format("Botom", "HeadlessNotch", a))
        self.assertRefused(refusals["not a piece"], r"^Path is not a profile$")
        self.assertEqual(1, result["created"])
        self.assertEqual(["Valid"], result["status"])
        self.assertEqual("Notch", result["type"])
        self.assertEqual(b, result["body"])
        self.assertEqual([[a, [""]]], result["boundary"])
        self.assertEqual(1.0, result["gap"])

    def test_extend_cut_and_target_joint(self):
        result = self.scenario("extend_cut")
        refusals = result["refusals"]
        a, b = result["names"]

        self.assertRefused(refusals["body"], NO_OBJECT.format("Profle", "HeadlessExtendCut", a))
        self.assertRefused(refusals["target"], NO_OBJECT.format("Rigth", "HeadlessExtendCut", b))
        self.assertRefused(refusals["face"], NOT_A_FACE.format("Face99", re.escape(f"{b} ('Right')")))
        self.assertRefused(refusals["edge"], NOT_A_FACE.format("Edge1", re.escape(f"{b} ('Right')")))
        self.assertRefused(refusals["joint"], r"^Unknown joint 'Mitre'\. Valid: Notch, End Miter, Extend Cut$")
        self.assertRefused(refusals["not a piece"], r"^Path is not a profile$")
        self.assertEqual(2, result["created"])
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertEqual(["Extend Cut", "Notch"], result["type"])
        self.assertEqual([[[b, [result["face"]]]], [[a, [""]]]], result["boundary"])

    def test_drill_hole(self):
        result = self.scenario("drill_hole")
        refusals = result["refusals"]
        a, b = result["names"]
        face = result["face"]

        self.assertRefused(refusals["object"], NO_OBJECT.format("Profle", "HeadlessDrillHole", a))
        self.assertRefused(refusals["not a piece"], r"^Path is not a profile$")
        self.assertRefused(refusals["face"], NOT_A_FACE.format("Face99", re.escape(f"{a} ('Bottom')")))
        self.assertRefused(refusals["faces"], rf"^expected one face name such as 'Face3', got \['{face}', 'Face1'\]$")
        self.assertRefused(refusals["no face"], r"^expected one face name such as 'Face3', got \[\]$")
        self.assertRefused(refusals["vertex"], rf"^'Vertex999' is not a vertex of {a} \('Bottom'\)\. Valid: ")
        on_plane = ", ".join(result["on plane"])
        self.assertRefused(
            refusals["off face"],
            rf"^Unknown vertex on the plane of {face} of {a} \('Bottom'\) '{result['off face']}'\. Valid: {on_plane}$",
        )
        self.assertIn(f"Drill Hole: {result['curved']} of Right is not planar.", result["curved status"])
        self.assertEqual(1, result["created"])
        self.assertEqual(["Valid"], result["status"])
        self.assertEqual([a, [face]], result["base"])
        self.assertEqual(result["on face"][0], result["vertex"])
        self.assertGreater(result["cut"], 0.0)

    def test_drill_hole_from_a_vertex_on_the_plane_of_the_face_that_is_no_corner_of_it(self):
        result = self.scenario("drill_hole_coplanar")

        self.assertEqual(1, result["created"])
        self.assertEqual(["Valid"], result["status"])
        self.assertEqual(result["expected vertex"], result["vertex"])
        self.assertEqual([result["beam"], [result["face"]]], result["base"])
        self.assertGreater(result["cut"], 0.0)

    def test_tab_interlock(self):
        result = self.scenario("tab_interlock")
        refusals = result["refusals"]
        a, b = result["names"]

        self.assertRefused(refusals["crossbar"], NO_OBJECT.format("Trimm", "HeadlessTabs", a))
        self.assertRefused(refusals["rail"], NO_OBJECT.format("Rial", "HeadlessTabs", b))
        self.assertRefused(refusals["edge"], f"^{re.escape(NO_FLAT)}$", "InterlockError")
        self.assertRefused(refusals["vertex"], f"^{re.escape(NO_FLAT)}$", "InterlockError")
        self.assertRefused(refusals["face"], NOT_AN_ELEMENT.format("Face99", re.escape(f"{b} ('Rail')")))
        self.assertRefused(refusals["tip"], r"'Pointy'.*Square, Chamfer,? (or )?Round")
        self.assertRefused(refusals["setting"], r"^Unknown tab settings: Colour; give Count, FingerWidth, Tip")
        # Pinning: one face name each.
        self.assertRefused(refusals["faces"], NOT_AN_ELEMENT.format(r"\('Face\d+', 'Face1'\)", ".*"))
        # The Interlock and its two pieces.
        self.assertEqual(3, result["created"])
        self.assertEqual(["Valid", "Valid", "Valid"], result["status"])
        self.assertEqual([a, b], result["pieces"])
        self.assertEqual(2, result["count"])

    def test_miter_fingers(self):
        result = self.scenario("miter_fingers")
        refusals = result["refusals"]
        a, b = result["names"]

        self.assertRefused(refusals["piece"], NO_OBJECT.format("Mitre", "HeadlessMiterFingers", a))
        self.assertRefused(refusals["edge"], f"^{re.escape(NOT_INNER)}$", "InterlockError")
        self.assertRefused(refusals["vertex"], f"^{re.escape(NOT_INNER)}$", "InterlockError")
        self.assertRefused(refusals["face"], NOT_AN_ELEMENT.format("Face99", re.escape(f"{b}_Mt ('Right_Mt')")))
        self.assertRefused(refusals["tip"], r"'Pointy'.*Square, Chamfer,? (or )?Round")
        self.assertRefused(refusals["setting"], r"^Unknown finger settings: Colour; give Count, FingerWidth, Tip")
        self.assertEqual(3, result["created"])
        self.assertEqual(["Valid", "Valid", "Valid"], result["status"])
        self.assertEqual([a, b], result["pieces"])
        self.assertEqual(["Valid", "Valid", "Valid"], result["faces status"])

    def test_interlock_refuses_a_vertex_or_a_pointless_edge_of_a_folded_bar(self):
        # T4d (L32): never another exception than the InterlockError the Interlock panel shows.
        result = self.scenario("interlock_on_a_bar")
        refusals = result["refusals"]

        self.assertEqual(["Valid"], result["status"])
        self.assertIsNotNone(
            result["edge"], "The bar has no straight edge along Bottom whose center lies on one flat face only."
        )
        for factory in ("tabs", "fingers"):
            for kind in ("vertex", "vertex at its point"):
                with self.subTest(factory=factory, kind=kind):
                    self.assertRefused(refusals[f"{factory} {kind}"], f"^{re.escape(STRAIGHT_PART)}$", "InterlockError")
        self.assertRefused(refusals["tabs edge"], f"^{re.escape(ALONG)}$", "InterlockError")
        self.assertRefused(refusals["fingers edge"], f"^{re.escape(NO_MITERS)}$", "InterlockError")

    def test_folded_corner(self):
        result = self.scenario("folded_corner")
        refusals = result["refusals"]
        a, b = result["names"]

        self.assertRefused(refusals["piece"], NO_OBJECT.format("Profle", "HeadlessFoldedCorner", a))
        self.assertRefused(refusals["joint"], r"^Unknown joint 'Bent'\. Valid: Miter, Stepped$")
        self.assertEqual(2, result["created"])
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertEqual([[a, b], [a, b]], result["pieces"])
        self.assertEqual([False, True], result["open"])
        self.assertEqual(5.0, result["radius"])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
