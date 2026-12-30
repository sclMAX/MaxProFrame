"""Public factories take explicit inputs and run without the GUI (odd/tasks/headless-factories.md, S2).

The factory calls run in a freecadcmd child (``run_in_freecadcmd``), on documents of hand-built profiles; the
commands that keep their GUI part are checked here, in the GUI.
"""

import sys
import unittest
from unittest.mock import Mock, patch

import FreeCAD as App
from test_headless_import import REPO, run_in_freecadcmd

# Builders shared by the freecadcmd child and the GUI tests: an L of two 50 x 50 x 2 tubes, 300 and 200 mm long.
BUILDERS = r"""
import FreeCAD as App
import Part

from freecad.maxproframe.profile import Profile


def sketch(doc, *edges):
    obj = doc.addObject("Sketcher::SketchObject", "Path")
    for a, b in edges:
        obj.addGeometry(Part.LineSegment(App.Vector(*a), App.Vector(*b)))
    doc.recompute()
    return obj


def tube(doc, path, edge, label):
    obj = doc.addObject("Part::FeaturePython", "Profile")
    obj.addExtension("Part::AttachExtensionPython")
    obj.MapMode = "NormalToEdge"
    obj.AttachmentSupport = (path, edge)
    obj.MapPathParameter = 1
    Profile(
        obj, init_w=50.0, init_h=50.0, init_mt=2.0, init_ft=0.0, init_r1=0.0, init_r2=0.0, init_len=0.0,
        init_wg=1.0, init_unit_price=1.0, init_mf=False, init_anchor_x=1, init_anchor_y=1, material="Steel",
        fam="Square Hollow", size_name="50x50x2", bevels_combined=False, catalog_family="Square Hollow",
        link_sub=(path, (edge,)),
    )
    obj.Label = label
    doc.recompute()
    return obj


def frame(name):
    # The tubes are Profile ("Bottom", along X) and Profile001 ("Right", along Y), on the sketch Path.
    doc = App.newDocument(name)
    path = sketch(doc, ((0, 0, 0), (300, 0, 0)), ((300, 0, 0), (300, 200, 0)))
    return doc, path, tube(doc, path, "Edge1", "Bottom"), tube(doc, path, "Edge2", "Right")
"""

SCENARIOS = r"""
import json
import traceback

results = {"gui_up": bool(App.GuiUp)}


def names(doc):
    return sorted(obj.Name for obj in doc.Objects)


def refused(call, doc):
    # The ValueError message of ``call``, and whether the objects of ``doc`` stayed the same.
    before = names(doc)
    try:
        call()
    except ValueError as error:
        return {"message": str(error), "unchanged": names(doc) == before}
    return {"message": None, "unchanged": names(doc) == before}


def text(sheet, address):
    # A cell as written, without the quote that keeps it text.
    return sheet.getContents(address).removeprefix("'")


def scenario(function):
    try:
        results[function.__name__] = function()
    except BaseException as error:
        results[function.__name__] = {
            "error": "%s: %s" % (type(error).__name__, error), "trace": traceback.format_exc()[-3000:]
        }
    return function


@scenario
def link():
    from freecad.maxproframe.create_link import makeLink

    doc, path, bottom, right = frame("HeadlessLink")
    other = App.newDocument("HeadlessLinkOther")
    count = len(doc.Objects)
    links = [makeLink(bottom, doc=doc), makeLink("Profile001", doc=doc)]
    doc.recompute()
    return {
        "created": len(doc.Objects) - count,
        "other": len(other.Objects),
        "types": [obj.TypeId for obj in links],
        "linked": [obj.LinkedObject.Name for obj in links],
        "valid": [obj.isValid() for obj in links],
        "pid": ["PID" in obj.PropertiesList for obj in links],
        "refused": refused(lambda: makeLink("Profle", doc=doc), doc),
    }


@scenario
def pattern():
    from freecad.maxproframe.profile_pattern import make_profile_pattern

    doc = App.newDocument("HeadlessPattern")
    sketch(doc, ((0, 0, 0), (0, 1000, 0)))
    slat = tube(doc, sketch(doc, ((0, 0, 0), (300, 0, 0))), "Edge1", "Slat")
    count = len(doc.Objects)
    refusals = {
        "mode": refused(lambda: make_profile_pattern("Profile", ("Path", "Edge1"), mode="Diagonal", doc=doc), doc),
        "sense": refused(lambda: make_profile_pattern("Profile", ("Path", "Edge1"), sense="Sideways", doc=doc), doc),
        "edge": refused(lambda: make_profile_pattern("Profile", ("Path", "Edge9"), doc=doc), doc),
        "piece": refused(lambda: make_profile_pattern("Slab", ("Path", "Edge1"), doc=doc), doc),
    }
    obj = make_profile_pattern("Profile", ("Path", "Edge1"), count=3, pitch=200.0, doc=doc)
    doc.recompute()
    return {
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "status": obj.getStatusString(),
        "piece": obj.Piece.Name,
        "linked": [copy.LinkedObject.Name for copy in obj.Copies],
        "moves": [round(copy.Placement.Base.y - slat.Placement.Base.y, 6) for copy in obj.Copies],
    }


@scenario
def populate():
    from freecad.maxproframe._utils import get_profiles_and_links_from_document
    from freecad.maxproframe.populate_ids import add_link_properties, populate_ids, reset_ids

    doc, path, bottom, right = frame("HeadlessPopulate")
    plain = doc.addObject("App::Link", "Plain")
    plain.LinkedObject = path
    App.newDocument("HeadlessPopulateOther")
    doc_profiles, doc_links = get_profiles_and_links_from_document(doc=doc)
    numbers = (False, False, False, False, "fill_document")

    def numbered(numbering_type="all_numbers", scheme="fill_document", **prefixes):
        populate_ids(
            ["Profile", "Profile001"], ["Plain"], doc_profiles, doc_links, numbering_type, *numbers[:4], scheme,
            doc=doc, **prefixes,
        )

    refusals = {
        "type": refused(lambda: numbered("roman"), doc),
        "scheme": refused(lambda: numbered(scheme="fill_everything"), doc),
        "prefix": refused(lambda: numbered(profiles_prefix="P1"), doc),
        "count prefix": refused(lambda: numbered(links_prefix="L x"), doc),
    }
    untouched = {"pids": [bottom.PID, right.PID], "plain has PID": "PID" in plain.PropertiesList}
    add_link_properties(plain)
    numbered()
    pids = {obj.Name: obj.PID for obj in (bottom, right, plain)}
    cleared = reset_ids(["Profile"], ["Plain"], doc=doc)
    return {
        "doc lists": [[obj.Name for obj in doc_profiles], [obj.Name for obj in doc_links]],
        "refusals": refusals,
        "untouched": untouched,
        "pids": pids,
        "cleared": [[obj.Name, pid] for obj, pid in cleared],
        "after reset": {obj.Name: obj.PID for obj in (bottom, right, plain)},
    }


@scenario
def line():
    from freecad.maxproframe.parametric_line import make_line_between_vertices, make_line_from_vertex

    doc = App.newDocument("HeadlessLine")
    path = sketch(doc, ((0, 0, 0), (300, 0, 0)))
    other = App.newDocument("HeadlessLineOther")
    count = len(doc.Objects)
    refusals = {
        "direction": refused(lambda: make_line_from_vertex(("Path", "Vertex1"), "Up", 100, doc=doc), doc),
        "vertex": refused(lambda: make_line_from_vertex(("Path", "Vertex3"), "+Z", 100, doc=doc), doc),
        "plane": refused(
            lambda: make_line_from_vertex(("Path", "Vertex1"), "Angle", 100, plane="XW", angle=30, doc=doc), doc
        ),
        "joined": refused(lambda: make_line_between_vertices(("Path", "Vertex1"), ("Path", "Edge1"), doc=doc), doc),
    }
    lines = [
        make_line_from_vertex(("Path", "Vertex2"), "+Z", 100, doc=doc),
        make_line_between_vertices(("Path", "Vertex1"), (path, "Vertex2"), doc=doc),
    ]
    return {
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "other": len(other.Objects),
        "status": [obj.getStatusString() for obj in lines],
        "directions": [obj.Direction for obj in lines],
        "ends": [[[round(c, 6) for c in vertex.Point] for vertex in obj.Shape.Vertexes] for obj in lines],
    }


@scenario
def bom():
    from freecad.maxproframe.create_bom import make_bom_from_objects

    doc, path, bottom, right = frame("HeadlessBom")
    other = App.newDocument("HeadlessBomOther")
    count = len(doc.Objects)
    refusals = {
        "object": refused(lambda: make_bom_from_objects(["Profile", "Path"], doc=doc), doc),
        "name": refused(lambda: make_bom_from_objects(["Profle"], doc=doc), doc),
    }
    bom, cut_list = make_bom_from_objects(["Profile", right], cut_list=True, doc=doc)
    single, no_cut_list = make_bom_from_objects([bottom], doc=doc)
    doc.recompute()
    return {
        "refusals": refusals,
        "created": len(doc.Objects) - count,
        "other": len(other.Objects),
        "sheets": [bom.Name, cut_list.Name, single.Name, no_cut_list],
        "rows": [[text(bom, column + str(row)) for column in "CDN"] for row in (3, 4)],
        "single rows": [[text(single, column + str(row)) for column in "CDN"] for row in (3, 4)],
        "cut list": [text(cut_list, "A1"), text(cut_list, "A2")],
    }


@scenario
def folded():
    from freecad.maxproframe.folded_bar import make_folded_bar, make_unfolded_bar
    from freecad.maxproframe.interlock import make_interlock
    from freecad.maxproframe.unfolded_geometry import CornerSettings

    doc, path, bottom, right = frame("HeadlessFolded")
    other = App.newDocument("HeadlessFoldedOther")
    corner = CornerSettings(outer_radius=5.0, k_factor=0.4, key=False)
    count = len(doc.Objects)
    refusals = {
        "none": refused(lambda: make_folded_bar([], corner, doc=doc), doc),
        "name": refused(lambda: make_folded_bar(["Profile", "Profile002"], corner, doc=doc), doc),
    }
    bar = make_folded_bar(["Profile", "Profile001"], corner, doc=doc)
    made = len(doc.Objects) - count
    interlock_refusals = {
        "kind": refused(lambda: make_interlock(bar.Name, "Profile", "Profile001", Kind="Dovetail", doc=doc), doc),
        "property": refused(lambda: make_interlock(bar, bottom, right, Colour="Red", doc=doc), doc),
        "bar": refused(lambda: make_interlock("Profile", "Profile", "Profile001", doc=doc), doc),
        "unfold": refused(lambda: make_unfolded_bar("Profile", doc=doc), doc),
    }
    interlock = make_interlock(bar.Name, "Profile", "Profile001", doc=doc, Clearance=0.4)
    doc.recompute()
    unfolded = make_unfolded_bar(bar.Name, doc=doc)
    return {
        "refusals": refusals,
        "interlock refusals": interlock_refusals,
        "made": made,
        "other": len(other.Objects),
        "status": [bar.getStatusString(), interlock.getStatusString(), unfolded.getStatusString()],
        "segments": [obj.Name for obj in bar.Segments],
        "corners": len(bar.Corners),
        "interlocks": [obj.Name for obj in bar.Interlocks],
        "pieces": [interlock.PieceA.Name, interlock.PieceB.Name, round(interlock.Clearance.Value, 6)],
        "unfolded": [unfolded.Label, unfolded.FoldedBar.Name, len(unfolded.Shape.Solids)],
    }


def face_towards(obj, point, direction):
    # Name of the planar face of ``obj`` through the global ``point`` whose outward normal runs along ``direction``.
    for index, face in enumerate(obj.Shape.Faces, start=1):
        if (
            isinstance(face.Surface, Part.Plane)
            and face.normalAt(0, 0).getAngle(direction) < 1e-6
            and face.distToShape(Part.Vertex(point))[0] < 1e-6
        ):
            return f"Face{index}"
    raise AssertionError(f"no face of {obj.Name} through {point}")


def hole_sketch(doc, name, center):
    # A free sketch at z = center.z holding a 5 mm hole centered on the global ``center``.
    obj = doc.addObject("Sketcher::SketchObject", name)
    obj.Placement.Base = App.Vector(0, 0, center.z)
    obj.addGeometry(Part.Circle(App.Vector(center.x, center.y, 0), App.Vector(0, 0, 1), 5.0))
    doc.recompute()
    return obj


@scenario
def pattern_documents():
    from freecad.maxproframe.profile_pattern import make_profile_pattern

    # The active document also has a "Path": the edge Name is still read in the document of the piece.
    given = App.newDocument("HeadlessPatternGiven")
    sketch(given, ((0, 0, 0), (0, 500, 0)))
    home = App.newDocument("HeadlessPatternHome")
    sketch(home, ((0, 0, 0), (0, 1000, 0)))
    slat = tube(home, sketch(home, ((0, 0, 0), (300, 0, 0))), "Edge1", "Slat")
    App.setActiveDocument(given.Name)
    given_names, home_count = names(given), len(home.Objects)
    # A piece of another document than the one given is refused, not made in the document of the piece.
    other_document = refused(lambda: make_profile_pattern(slat, ("Path", "Edge1"), doc=given), home)
    by_object = make_profile_pattern(slat, ("Path", "Edge1"), count=2, pitch=200.0)
    by_name = make_profile_pattern("Profile", ("Path", "Edge1"), count=2, pitch=300.0, doc=home)
    home.recompute()
    return {
        "other document": other_document,
        "given unchanged": names(given) == given_names,
        "created": len(home.Objects) - home_count,
        "documents": [obj.Document.Name for obj in (by_object, by_name)],
        "edges": [[obj.Edge[0].Document.Name, obj.Edge[0].Name] for obj in (by_object, by_name)],
        "status": [obj.getStatusString() for obj in (by_object, by_name)],
        "moves": [
            [round(copy.Placement.Base.y - slat.Placement.Base.y, 6) for copy in obj.Copies]
            for obj in (by_object, by_name)
        ],
    }


@scenario
def line_link_sub():
    from freecad.maxproframe.parametric_line import make_line_between_vertices, make_line_from_vertex

    doc = App.newDocument("HeadlessLineLinkSub")
    path = sketch(doc, ((0, 0, 0), (300, 0, 0)))
    lines = [
        make_line_between_vertices((path, ["Vertex1"]), ("Path", ("Vertex2",)), doc=doc),
        make_line_from_vertex(("Path", ["Vertex2"]), "+Z", 50, doc=doc),
    ]
    # A line's own links read back as (object, ["VertexN"]).
    lines.append(make_line_between_vertices(lines[0].Vertex1, lines[0].Vertex2, doc=doc))
    refusals = {
        "two": refused(
            lambda: make_line_between_vertices((path, ["Vertex1", "Vertex2"]), (path, "Vertex2"), doc=doc), doc
        ),
        "none": refused(lambda: make_line_from_vertex((path, []), "+Z", 50, doc=doc), doc),
    }
    return {
        "refusals": refusals,
        "status": [obj.getStatusString() for obj in lines],
        "ends": [[[round(c, 6) for c in vertex.Point] for vertex in obj.Shape.Vertexes] for obj in lines],
    }


@scenario
def cutout_profile():
    from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout

    doc, path, bottom, right = frame("HeadlessCutoutProfile")
    part = doc.addObject("App::Part", "Frame")
    for obj in (path, bottom, right):
        part.addObject(obj)
    doc.recompute()
    top = App.Vector(150, 0, 25)
    face = face_towards(bottom, top, App.Vector(0, 0, 1))
    hole = hole_sketch(doc, "Hole", top)
    volume = bottom.Shape.Volume
    cutout = make_extruded_cutout(hole, (bottom, face))
    doc.recompute()
    return {
        "status": cutout.getStatusString(),
        "base": [cutout.baseObject[0].Name, list(cutout.baseObject[1])],
        "in part": sorted(obj.Name for obj in (hole, cutout) if obj in part.Group),
        "cut": volume - cutout.Shape.Volume > 1.0,
    }


@scenario
def cutout_folded_bar():
    from freecad.maxproframe.create_extruded_cutout_tool import make_cutout_sketch, make_extruded_cutout, tube_face
    from freecad.maxproframe.folded_bar import follow_new_pieces, make_folded_bar
    from freecad.maxproframe.unfolded_geometry import CornerSettings

    doc, path, bottom, right = frame("HeadlessCutoutBar")
    bar = make_folded_bar([bottom, right], CornerSettings(outer_radius=5.0, k_factor=0.4, key=False), doc=doc)
    doc.recompute()
    up = App.Vector(0, 0, 1)
    on_bottom, on_right, on_bend = App.Vector(150, 0, 25), App.Vector(300, 100, 25), App.Vector(285, 5, 25)
    free = hole_sketch(doc, "Hole", on_right)
    bend_face = face_towards(bar, on_bend, up)
    refusals = {
        "sketch": refused(lambda: make_cutout_sketch(bar, bend_face, point=on_bend), doc),
        "cutout": refused(lambda: make_extruded_cutout(free, (bar, bend_face), point=on_bend), doc),
    }
    volume = bar.Shape.Volume
    # The face panel: a sketch on the tube face under the point, then the cutout of that face.
    sketch_on_tube = make_cutout_sketch(bar, face_towards(bar, on_bottom, up), point=on_bottom)
    doc.recompute()
    local = sketch_on_tube.Placement.inverse().multVec(on_bottom)
    sketch_on_tube.addGeometry(Part.Circle(App.Vector(local.x, local.y, 0), up, 5.0))
    panel_cutout = make_extruded_cutout(sketch_on_tube, (bar, [face_towards(bar, on_bottom, up)]), point=on_bottom)
    # The command resolves the tube face once and passes it on: a tube face resolves to itself.
    resolved = tube_face(bar, [face_towards(bar, on_right, up)], on_right)
    resolved_again = tube_face(*resolved)
    # One face and one sketch preselected: the cutout of the tube face under the point.
    direct_cutout = make_extruded_cutout(free, [bar, face_towards(bar, on_right, up)], point=on_right)
    # Without the GUI the bar is told of its new pieces (the GUI does it before the recompute).
    follow_new_pieces(doc)
    doc.recompute()
    return {
        "refusals": refusals,
        "status": [obj.getStatusString() for obj in (bar, panel_cutout, direct_cutout)],
        "support": [[obj.Name, list(subs)] for obj, subs in sketch_on_tube.AttachmentSupport],
        "external": sorted({obj.Name for obj, _ in sketch_on_tube.ExternalGeometry}),
        "bases": [
            [obj.baseObject[0].Name, list(obj.baseObject[1])] for obj in (panel_cutout, direct_cutout)
        ],
        "tube faces": [face_towards(bottom, on_bottom, up), face_towards(right, on_right, up)],
        "resolved": [[obj.Name, face] for obj, face in (resolved, resolved_again)],
        "bar in out lists": [bar in obj.OutList for obj in (sketch_on_tube, panel_cutout, direct_cutout)],
        "segments": sorted(obj.Name for obj in bar.Segments),
        "cutouts": sorted([panel_cutout.Name, direct_cutout.Name]),
        "cut": volume - bar.Shape.Volume > 1.0,
    }


@scenario
def recompute():
    from freecad.maxproframe._utils import recompute_frame_objects

    doc, path, bottom, right = frame("HeadlessRecompute")
    App.newDocument("HeadlessRecomputeOther")
    bottom.ProfileWidth = 60.0
    before = [round(bottom.Shape.BoundBox.YLength, 6), round(bottom.Shape.BoundBox.ZLength, 6)]
    recomputed = recompute_frame_objects(doc=doc)
    return {
        "recomputed": [obj.Name for obj in recomputed],
        "section": [before, [round(bottom.Shape.BoundBox.YLength, 6), round(bottom.Shape.BoundBox.ZLength, 6)]],
    }


print("HEADLESS-RESULT " + json.dumps(results))
"""


class HeadlessFactoriesTest(unittest.TestCase):
    """Each factory, called in freecadcmd with object Names and an explicit document that is not the active one."""

    @classmethod
    def setUpClass(cls):
        prelude = f"import freecad\nfreecad.__path__.insert(0, {str(REPO / 'freecad')!r})\n"
        cls.results = run_in_freecadcmd(prelude + BUILDERS + SCENARIOS, timeout=600)

    def scenario(self, name):
        self.assertFalse(self.results["gui_up"], "freecadcmd must run without the GUI")
        result = self.results[name]
        self.assertNotIn("error", result, result.get("trace"))
        return result

    def test_link(self):
        result = self.scenario("link")

        self.assertEqual(2, result["created"])
        self.assertEqual(0, result["other"])
        self.assertEqual(["App::Link"] * 2, result["types"])
        self.assertEqual(["Profile", "Profile001"], result["linked"])
        self.assertEqual([True, True], result["valid"])
        self.assertEqual([True, True], result["pid"])
        self.assertEqual(
            {
                "message": "No object named or labelled 'Profle' in document 'HeadlessLink'. Valid: Path, Profile ('Bottom'), "
                "Profile001 ('Right'), Bottom_Link, Right_Link",
                "unchanged": True,
            },
            result["refused"],
        )

    def test_profile_pattern_recomputes_its_copies(self):
        result = self.scenario("pattern")

        self.assertEqual(
            {
                "mode": "Unknown mode 'Diagonal'. Valid: Count and pitch, Between faces",
                "sense": "Unknown sense 'Sideways'. Valid: Edge sense, Inverted, Symmetric",
                "edge": "'Edge9' is not an edge of Path. Valid: Edge1",
                "piece": "No object named or labelled 'Slab' in document 'HeadlessPattern'. Valid: Path, Path001, Profile ('Slat')",
            },
            {key: refusal["message"] for key, refusal in result["refusals"].items()},
        )
        self.assertTrue(all(refusal["unchanged"] for refusal in result["refusals"].values()))
        # The pattern and its three copies.
        self.assertEqual(4, result["created"])
        self.assertEqual("Valid", result["status"])
        self.assertEqual("Profile", result["piece"])
        self.assertEqual(["Profile"] * 3, result["linked"])
        self.assertEqual([200.0, 400.0, 600.0], result["moves"])

    def test_populate_and_reset_ids(self):
        result = self.scenario("populate")

        self.assertEqual([["Profile", "Profile001"], ["Plain"]], result["doc lists"])
        self.assertEqual(
            {
                "type": "Unknown numbering type 'roman'. Valid: all_numbers, all_letters, "
                "number_for_profiles_letters_for_links, letters_for_profiles_number_for_links",
                "scheme": "Unknown numbering scheme 'fill_everything'. Valid: fill_selection, fill_document, "
                "continue_document, start_at",
                "prefix": "The profiles prefix 'P1' cannot end in a digit when its IDs use numbers.",
                "count prefix": 'The links prefix \'L x\' cannot end in " x" when its IDs use numbers: "L x" + "3" '
                "reads back as L with a count of 3.",
            },
            {key: refusal["message"] for key, refusal in result["refusals"].items()},
        )
        self.assertTrue(all(refusal["unchanged"] for refusal in result["refusals"].values()))
        self.assertEqual({"pids": ["", ""], "plain has PID": False}, result["untouched"])
        # One numbering for profiles and links: the plain link, given its PID, is numbered after the profiles.
        self.assertEqual({"Profile": "1", "Profile001": "2", "Plain": "3"}, result["pids"])
        self.assertEqual([["Profile", "1"], ["Plain", "3"]], result["cleared"])
        self.assertEqual({"Profile": "", "Profile001": "2", "Plain": ""}, result["after reset"])

    def test_parametric_lines(self):
        result = self.scenario("line")

        self.assertEqual(
            {
                "direction": "Unknown direction 'Up'. Valid: +X, -X, +Y, -Y, +Z, -Z, Custom, Angle",
                "vertex": "'Vertex3' is not a vertex of Path. Valid: Vertex1..Vertex2",
                "plane": "Unknown plane 'XW'. Valid: XY, XZ, YZ",
                "joined": "'Edge1' is not a vertex of Path. Valid: Vertex1..Vertex2",
            },
            {key: refusal["message"] for key, refusal in result["refusals"].items()},
        )
        self.assertTrue(all(refusal["unchanged"] for refusal in result["refusals"].values()))
        self.assertEqual(2, result["created"])
        self.assertEqual(0, result["other"])
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertEqual(["+Z", "Vertex2"], result["directions"])
        self.assertEqual([[[300, 0, 0], [300, 0, 100]], [[0, 0, 0], [300, 0, 0]]], result["ends"])

    def test_bom_and_cut_list(self):
        result = self.scenario("bom")

        self.assertEqual(
            {
                "object": "Not a piece, group, Part or fusion: Path. A BOM lists profiles, trims, cutouts, Folded "
                "Bars and links, alone or in groups, Parts or fusions.",
                "name": "No object named or labelled 'Profle' in document 'HeadlessBom'. Valid: Path, Profile ('Bottom'), "
                "Profile001 ('Right')",
            },
            {key: refusal["message"] for key, refusal in result["refusals"].items()},
        )
        self.assertTrue(all(refusal["unchanged"] for refusal in result["refusals"].values()))
        self.assertEqual(3, result["created"])
        self.assertEqual(0, result["other"])
        self.assertEqual(["BOM", "BOM_CutList", "Bottom_BOM", None], result["sheets"])
        self.assertEqual(
            [["Square Hollow", "50x50x2", "Bottom"], ["Square Hollow", "50x50x2", "Right"]], result["rows"]
        )
        self.assertEqual([["Square Hollow", "50x50x2", "Bottom"], ["", "", ""]], result["single rows"])
        self.assertEqual("Material", result["cut list"][0])
        self.assertTrue(result["cut list"][1].startswith("Steel_Square Hollow_50x50x2 / used = "), result["cut list"])

    def test_folded_bar_interlock_and_unfolded_bar(self):
        result = self.scenario("folded")

        self.assertEqual(
            {
                "none": "A Folded Bar needs tube pieces: none given.",
                "name": "No object named or labelled 'Profile002' in document 'HeadlessFolded'. Valid: Path, Profile ('Bottom'), "
                "Profile001 ('Right')",
            },
            {key: refusal["message"] for key, refusal in result["refusals"].items()},
        )
        refusals = result["interlock refusals"]
        self.assertEqual("Unknown Kind 'Dovetail'. Valid: Fingers, Tabs", refusals["kind"]["message"])
        self.assertTrue(
            refusals["property"]["message"].startswith("Unknown Interlock property 'Colour'. Closest: "),
            refusals["property"]["message"],
        )
        self.assertEqual("Profile ('Bottom') is not a Folded Bar.", refusals["bar"]["message"])
        self.assertEqual("Profile ('Bottom') is not a Folded Bar.", refusals["unfold"]["message"])
        for refusal in (*result["refusals"].values(), *refusals.values()):
            self.assertTrue(refusal["unchanged"], refusal)
        # The bar and the Folded Corner of its one corner.
        self.assertEqual(2, result["made"])
        self.assertEqual(0, result["other"])
        self.assertEqual(["Valid", "Valid", "Valid"], result["status"])
        self.assertEqual(["Profile", "Profile001"], result["segments"])
        self.assertEqual(1, result["corners"])
        self.assertEqual(["Interlock"], result["interlocks"])
        self.assertEqual(["Profile", "Profile001", 0.4], result["pieces"])
        self.assertEqual(["FoldedBar_Unfolded", "FoldedBar", 1], result["unfolded"])

    def test_profile_pattern_reads_names_and_is_made_in_the_document_of_the_piece(self):
        result = self.scenario("pattern_documents")

        self.assertEqual(
            {
                "message": "The piece 'Profile' is in the document 'HeadlessPatternHome', not in the given document "
                "'HeadlessPatternGiven'.",
                "unchanged": True,
            },
            result["other document"],
        )
        self.assertTrue(result["given unchanged"])
        # Two patterns of two copies each.
        self.assertEqual(6, result["created"])
        self.assertEqual(["HeadlessPatternHome"] * 2, result["documents"])
        self.assertEqual([["HeadlessPatternHome", "Path"]] * 2, result["edges"])
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertEqual([[200.0, 400.0], [300.0, 600.0]], result["moves"])

    def test_parametric_lines_take_the_link_sub_form_of_one_vertex(self):
        result = self.scenario("line_link_sub")

        self.assertEqual(
            {
                "two": "Expected one vertex name, such as 'Vertex1' or ['Vertex1'], got ['Vertex1', 'Vertex2']",
                "none": "Expected one vertex name, such as 'Vertex1' or ['Vertex1'], got []",
            },
            {key: refusal["message"] for key, refusal in result["refusals"].items()},
        )
        self.assertTrue(all(refusal["unchanged"] for refusal in result["refusals"].values()))
        self.assertEqual(["Valid"] * 3, result["status"])
        self.assertEqual(
            [[[0, 0, 0], [300, 0, 0]], [[300, 0, 0], [300, 0, 50]], [[0, 0, 0], [300, 0, 0]]], result["ends"]
        )

    def test_a_cutout_of_a_profile_puts_its_sketch_in_the_part_of_the_profile(self):
        result = self.scenario("cutout_profile")

        self.assertEqual("Valid", result["status"])
        self.assertEqual("Profile", result["base"][0])
        # The command's container rule: the free sketch joins the Part of the profile before the cutout links it.
        self.assertEqual(["Hole", "Profile_Ex"], result["in part"])
        self.assertTrue(result["cut"])

    def test_a_cutout_of_a_folded_bar_face_cuts_the_tube_under_the_point(self):
        result = self.scenario("cutout_folded_bar")

        self.assertEqual(
            {
                "sketch": "Click a straight part of the folded bar.",
                "cutout": "Click a straight part of the folded bar.",
            },
            {key: refusal["message"] for key, refusal in result["refusals"].items()},
        )
        self.assertTrue(all(refusal["unchanged"] for refusal in result["refusals"].values()))
        self.assertEqual(["Valid"] * 3, result["status"])
        bottom_face, right_face = result["tube faces"]
        self.assertEqual([["Profile", [bottom_face]]], result["support"])
        self.assertEqual(["Profile"], result["external"])
        self.assertEqual([["Profile", [bottom_face]], ["Profile001", [right_face]]], result["bases"])
        # Pinning (R2-004): the invariant the Cutout / Hole command relies on to resolve the face once.
        self.assertEqual([["Profile001", right_face]] * 2, result["resolved"])
        self.assertEqual([False, False, False], result["bar in out lists"])
        # The bar folds both cutouts at the recompute of the document.
        self.assertEqual(result["cutouts"], result["segments"])
        self.assertTrue(result["cut"])

    def test_recompute_frame_objects_recomputes_the_profiles_of_the_given_document(self):
        result = self.scenario("recompute")

        self.assertEqual(["Profile", "Profile001"], result["recomputed"])
        before, after = result["section"]
        self.assertEqual([50.0, 50.0], before)
        self.assertIn(60.0, after)


def _builders():
    namespace = {}
    exec(BUILDERS, namespace)  # nosec B102: the builders above, shared with the freecadcmd child
    return namespace


class CommandsKeepTheirGuiTest(unittest.TestCase):
    """The commands whose factory moved or changed behave as before in the GUI (PRESERVE)."""

    def setUp(self):
        import FreeCADGui as Gui

        self.Gui = Gui
        self.builders = _builders()
        self.doc, self.path, self.bottom, self.right = self.builders["frame"]("HeadlessFactoryCommands")
        self.addCleanup(App.closeDocument, self.doc.Name)
        Gui.Selection.clearSelection()
        self.addCleanup(Gui.Selection.clearSelection)

    def select(self, *objs):
        for obj in objs:
            self.Gui.Selection.addSelection(obj)

    def test_link_command_links_the_selection_and_opens_the_attachment_editor(self):
        from freecad.maxproframe.create_link import LinkCommand

        self.select(self.bottom)
        command = LinkCommand()
        self.addCleanup(self.Gui.Control.closeDialog)

        self.assertTrue(command.IsActive())
        command.Activated()

        links = [obj for obj in self.doc.Objects if obj.TypeId == "App::Link"]
        self.assertEqual(["Profile"], [obj.LinkedObject.Name for obj in links])
        self.assertEqual("", links[0].PID)
        self.assertTrue(self.Gui.Control.activeDialog())

    def test_link_command_waits_for_the_open_panel(self):
        from freecad.maxproframe.create_link import LinkCommand

        self.select(self.bottom)
        self.addCleanup(self.Gui.Control.closeDialog)
        LinkCommand().Activated()

        self.assertFalse(LinkCommand().IsActive())
        self.Gui.Control.closeDialog()
        self.assertTrue(LinkCommand().IsActive())

    def test_link_command_links_several_pieces_without_the_editor(self):
        from freecad.maxproframe.create_link import LinkCommand

        self.doc.UndoMode = 1
        self.select(self.bottom, self.right)
        self.addCleanup(self.Gui.Control.closeDialog)
        LinkCommand().Activated()

        links = [obj for obj in self.doc.Objects if obj.TypeId == "App::Link"]
        self.assertEqual({self.bottom, self.right}, {obj.LinkedObject for obj in links})
        self.assertFalse(self.Gui.Control.activeDialog())
        self.assertFalse(self.doc.HasPendingTransaction)
        self.doc.undo()
        self.assertEqual([], [obj for obj in self.doc.Objects if obj.TypeId == "App::Link"])

    def test_create_bom_panel_writes_what_the_bom_functions_write(self):
        from freecad.maxproframe.best_fit import CutPart, best_fit_decreasing
        from freecad.maxproframe.create_bom import group_profiles, make_bom, make_cut_list, traverse_assembly
        from freecad.maxproframe.create_bom_tool import CreateBOMTaskPanel

        self.select(self.bottom, self.right)
        with patch("freecad.maxproframe.create_bom_tool.get_param_group", return_value=Mock()):
            panel = CreateBOMTaskPanel()
            self.addCleanup(panel.form.deleteLater)
            panel.form.bom_name_te.setText("")
            panel.form.full_parent_path.setChecked(False)
            panel.form.include_links_cb.setChecked(False)
            panel.form.group_profiles_cb.setChecked(True)
            panel.form.cut_list_cb.setChecked(True)
            panel.form.stock_length_sb.setValue(1000.0)
            panel.form.kerf_sb.setValue(2.0)
            panel.open()
            self.assertTrue(panel.accept())

        profiles = []
        for obj in (self.bottom, self.right):
            traverse_assembly(profiles, [], obj)
        expected_bom = self.doc.addObject("Spreadsheet::Sheet", "ExpectedBOM")
        make_bom(group_profiles(profiles), [], spreadsheet=expected_bom)
        parts = [CutPart(p["label"], float(p["length"]), 2.0, p) for p in profiles]
        expected_cut_list = self.doc.addObject("Spreadsheet::Sheet", "ExpectedCutList")
        make_cut_list(
            {"Steel_Square Hollow_50x50x2": best_fit_decreasing(1000.0, parts)}, spreadsheet=expected_cut_list
        )
        for written, expected in (("BOM", expected_bom), ("BOM_CutList", expected_cut_list)):
            sheet = self.doc.getObject(written)
            self.assertIsNotNone(sheet, written)
            self.assertEqual(self.contents(expected), self.contents(sheet))

    @staticmethod
    def contents(sheet):
        return {address: sheet.getContents(address) for address in sheet.getUsedCells()}


class ReferenceHelpersTest(unittest.TestCase):
    """resolve_object, check_subelement and check_choice: how factories read (object Name, "Edge3") references."""

    def setUp(self):
        self.doc = App.newDocument("HeadlessFactoryHelpers")
        self.box = self.doc.addObject("Part::Box", "Box")
        self.box.Label = "Crate"
        self.doc.recompute()

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def test_resolve_object_takes_the_object_or_its_name(self):
        from freecad.maxproframe._utils import resolve_object

        self.assertIs(self.box, resolve_object(self.box))
        self.assertIs(self.box, resolve_object("Box", self.doc))

    def test_resolve_object_unknown_name_names_the_closest_objects(self):
        from freecad.maxproframe._utils import resolve_object

        with self.assertRaises(ValueError) as caught:
            resolve_object("Bx", self.doc)

        self.assertEqual(
            "No object named or labelled 'Bx' in document 'HeadlessFactoryHelpers'. Valid: Box ('Crate')",
            str(caught.exception),
        )

    def test_resolve_object_rejects_what_is_not_an_object(self):
        from freecad.maxproframe._utils import resolve_object

        with self.assertRaises(ValueError) as caught:
            resolve_object(3, self.doc)

        self.assertEqual("Expected a document object or its Name, got int: 3", str(caught.exception))

    def test_check_subelement_returns_a_valid_name(self):
        from freecad.maxproframe._utils import check_subelement

        self.assertEqual("Edge12", check_subelement(self.box, "Edge12"))
        self.assertEqual("Face6", check_subelement(self.box, "Face6", "Face"))
        self.assertEqual("Vertex1", check_subelement(self.box, "Vertex1", "Vertex"))

    def test_check_subelement_follows_a_path_into_a_part(self):
        from freecad.maxproframe._utils import check_subelement

        part = self.doc.addObject("App::Part", "Part")
        part.addObject(self.box)
        self.doc.recompute()

        self.assertEqual("Box.Edge12", check_subelement(part, "Box.Edge12", "Edge"))
        with self.assertRaises(ValueError) as caught:
            check_subelement(part, "Box.Edge13", "Edge")
        self.assertEqual("'Box.Edge13' is not an edge of Box ('Crate'). Valid: Edge1..Edge12", str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            check_subelement(part, "Lid.Edge1", "Edge")
        self.assertEqual("'Lid.Edge1': Part has no sub-object 'Lid'.", str(caught.exception))

    def test_check_subelement_out_of_range_names_the_valid_range(self):
        from freecad.maxproframe._utils import check_subelement

        with self.assertRaises(ValueError) as caught:
            check_subelement(self.box, "Edge13", "Edge")

        self.assertEqual("'Edge13' is not an edge of Box ('Crate'). Valid: Edge1..Edge12", str(caught.exception))

    def test_check_subelement_of_another_kind_names_the_valid_range(self):
        from freecad.maxproframe._utils import check_subelement

        with self.assertRaises(ValueError) as caught:
            check_subelement(self.box, "Face1", "Edge")
        self.assertEqual("'Face1' is not an edge of Box ('Crate'). Valid: Edge1..Edge12", str(caught.exception))

        with self.assertRaises(ValueError) as caught:
            check_subelement(self.box, "Side1")
        self.assertEqual(
            "'Side1' is not a sub-element of Box ('Crate'). Valid: Face1..Face6, Edge1..Edge12, Vertex1..Vertex8",
            str(caught.exception),
        )

    def test_check_choice_lists_the_valid_options(self):
        from freecad.maxproframe._utils import check_choice

        self.assertEqual("b", check_choice("b", ("a", "b", "c"), "mode"))
        with self.assertRaises(ValueError) as caught:
            check_choice("d", ("a", "b", "c"), "mode")

        self.assertEqual("Unknown mode 'd'. Valid: a, b, c", str(caught.exception))

    def test_check_choice_among_many_options_names_the_closest(self):
        from freecad.maxproframe._utils import check_choice

        options = [f"Size{n}" for n in range(1, 30)]
        with self.assertRaises(ValueError) as caught:
            check_choice("Size300", options, "size")

        message = str(caught.exception)
        self.assertTrue(message.startswith("Unknown size 'Size300'. Closest: "), message)
        self.assertIn("Size3", message)
        self.assertLessEqual(len(message.split("Closest: ")[1].split(", ")), 5)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
