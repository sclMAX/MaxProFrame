"""describe() tells an object in frame terms, as JSON-safe data (odd/tasks/headless-factories.md, S5, L5, L7).

The scenes are built with the public factories. Every result goes through ``self.describe``, which checks that it is
plain JSON data and that the document stayed as it was.
"""

import importlib
import json
import re
import unittest

import FreeCAD as App
import Part
from test_headless_import import REPO, run_in_freecadcmd

FAMILY, SIZE, MATERIAL = "Square Hollow", "40x3.0", "Metal"
UNITS = {"length": "mm", "angle": "deg"}
X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)


def module():
    return importlib.import_module("freecad.maxproframe.describe")


def factory():
    return importlib.import_module("freecad.maxproframe.profile_factory")


def ref(obj, sub=None):
    data = {"name": obj.Name, "label": obj.Label}
    if sub:
        data["sub"] = sub
    return data


def plain(value):
    """Whether ``value`` holds only JSON primitives, lists and dicts with str keys."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return True
    if isinstance(value, list):
        return all(plain(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and plain(item) for key, item in value.items())
    return False


def references(value, top=True):
    """Every object reference (a dict with "name" and "label") inside a describe() result, the identity left out."""
    found = []
    if isinstance(value, dict):
        if not top and "name" in value and "label" in value:
            found.append(value)
        for item in value.values():
            found.extend(references(item, top=False))
    elif isinstance(value, list):
        for item in value:
            found.extend(references(item, top=False))
    return found


def face_name(obj, normal, where=lambda center: True):
    """Name of the one flat face of ``obj`` looking along ``normal`` (in its container) whose center ``where`` takes."""
    names = []
    for index, face in enumerate(obj.Shape.Faces, 1):
        if not isinstance(face.Surface, Part.Plane):
            continue
        look = face.normalAt(*face.Surface.parameter(face.CenterOfMass))
        if look.getAngle(normal) < 1e-6 and where(face.CenterOfMass):
            names.append(f"Face{index}")
    assert len(names) == 1, f"{obj.Name}: faces {names} look along {normal}"
    return names[0]


def vertex_name(obj, face):
    vertex = obj.Shape.getElement(face).Vertexes[0]
    index = next(i for i, other in enumerate(obj.Shape.Vertexes, 1) if other.isSame(vertex))
    return f"Vertex{index}"


class DescribeCase(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("DescribeTest")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)

    def sketch(self, *segments, parent=None):
        obj = self.doc.addObject("Sketcher::SketchObject", "Path")
        if parent is not None:
            parent.addObject(obj)
        for start, end in segments:
            obj.addGeometry(Part.LineSegment(App.Vector(*start), App.Vector(*end)), False)
        self.doc.recompute()
        return obj

    def profiles(self, path, *edges):
        made = factory().make_profile([(path, list(edges))], FAMILY, SIZE)
        self.doc.recompute()
        return made

    def snapshot(self):
        return (
            [obj.Name for obj in self.doc.Objects],
            [sorted(obj.State) for obj in self.doc.Objects],
            self.doc.HasPendingTransaction,
            self.doc.UndoCount,
        )

    def describe(self, *args, **kwargs):
        """describe(), checked to be plain JSON data that leaves the document as it was."""
        before = self.snapshot()
        result = module().describe(*args, **kwargs)
        self.assertEqual(before, self.snapshot())
        self.assertTrue(plain(result), result)
        self.assertEqual(result, json.loads(json.dumps(result)))
        return result

    def assert_point(self, actual, expected):
        self.assertEqual(len(actual), 3)
        for got, want in zip(actual, expected):
            self.assertAlmostEqual(got, want, places=5)


class TestProfile(DescribeCase):
    def test_plain_profile(self):
        path = self.sketch(((0, 0, 0), (300, 0, 0)))
        (profile,) = self.profiles(path, "Edge1")

        result = self.describe(profile)

        self.assertEqual(
            {key: result[key] for key in ("name", "label", "type", "frame", "units")},
            {"name": profile.Name, "label": profile.Label, "type": "Profile", "frame": "global", "units": UNITS},
        )
        self.assertEqual(
            (result["family"], result["section_family"], result["size"], result["material"]),
            (FAMILY, FAMILY, SIZE, MATERIAL),
        )
        self.assertEqual((result["width"], result["height"], result["length"]), (40.0, 40.0, 300.0))
        # End A is where BevelACut and CuttingAngleA apply: the lowest end of the profile along its axis.
        self.assert_point(result["start"], (300, 0, 0))
        self.assert_point(result["end"], (0, 0, 0))
        self.assert_point(result["axes"]["z"], (-1, 0, 0))
        self.assertEqual(
            {**ref(path, "Edge1"), "length": 300.0}, {k: v for k, v in result["path"].items() if k != "points"}
        )
        self.assert_point(result["path"]["points"]["A"], (300, 0, 0))
        self.assert_point(result["path"]["points"]["B"], (0, 0, 0))
        self.assertEqual((result["profile"], result["base"], result["derived"]), (ref(profile), None, []))
        self.assertEqual(result["ends"], {"A": [], "B": []})
        self.assertEqual((result["unresolved_treatments"], result["cutouts"], result["holes"]), ([], [], []))
        self.assert_point(result["bound_box"]["min"], (0, -20, -20))
        self.assert_point(result["bound_box"]["max"], (300, 20, 20))

    def test_name_and_document(self):
        path = self.sketch(((0, 0, 0), (300, 0, 0)))
        (profile,) = self.profiles(path, "Edge1")

        self.assertEqual(self.describe(profile.Name, doc=self.doc), self.describe(profile))

    def test_profile_bevels_are_end_treatments(self):
        path = self.sketch(((0, 0, 0), (300, 0, 0)))
        (profile,) = self.profiles(path, "Edge1")
        profile.BevelACutY = 30.0
        self.doc.recompute()

        result = self.describe(profile)

        self.assertEqual(result["ends"]["A"], [{"type": "bevel", "by": ref(profile), "angle_y": 30.0, "angle_x": 0.0}])
        self.assertEqual(result["ends"]["B"], [])

    def test_profile_in_a_moved_part_is_in_global_coordinates(self):
        part = self.doc.addObject("App::Part", "Assembly")
        part.Placement.Base = App.Vector(1000, 50, 0)
        path = self.sketch(((0, 0, 0), (300, 0, 0)), parent=part)
        (profile,) = self.profiles(path, "Edge1")
        self.assertIn(profile, part.Group)
        self.assertAlmostEqual(profile.Placement.Base.x, 300.0)

        result = self.describe(profile)

        self.assert_point(result["start"], (1300, 50, 0))
        self.assert_point(result["end"], (1000, 50, 0))
        self.assert_point(result["path"]["points"]["A"], (1300, 50, 0))
        self.assert_point(result["bound_box"]["min"], (1000, 30, -20))


class TestTreatments(DescribeCase):
    def corner(self):
        """Profile along X (0 -> 300) and Profile001 along Y (300 -> 300, 200), each mitered against the other."""
        from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

        path = self.sketch(((0, 0, 0), (300, 0, 0)), ((300, 0, 0), (300, 200, 0)))
        bottom, right = self.profiles(path, "Edge1", "Edge2")
        first = make_end_miter_profile(bottom, [(right, "")])
        second = make_end_miter_profile(right, [(bottom, "")])
        self.doc.recompute()
        self.assertEqual([first.getStatusString(), second.getStatusString()], ["Valid", "Valid"])
        return bottom, right, first, second

    def test_mitered_corner(self):
        bottom, right, first, second = self.corner()

        along_x, along_y = self.describe(first), self.describe(second)

        self.assertEqual(along_x["type"], "EndMiter")
        self.assertEqual((along_x["profile"], along_x["base"]), (ref(bottom), ref(bottom)))
        self.assertEqual(along_x["length"], 320.0)
        miter = {"type": "miter", "boundary": ref(right), "angle": 45.0, "gap": 0.0, "extend": True}
        # The corner is at the path end of the X tube (its end A) and at the path start of the Y tube (its end B).
        self.assertEqual(along_x["ends"], {"A": [{**miter, "by": ref(first)}], "B": []})
        self.assertEqual(along_y["ends"], {"A": [], "B": [{**miter, "boundary": ref(bottom), "by": ref(second)}]})
        self.assert_point(along_x["start"], (320, 0, 0))
        self.assert_point(along_y["end"], (300, -20, 0))
        self.assertEqual(self.describe(bottom)["derived"], [ref(first)])

    def tee(self):
        """Profile along X with two posts on it: Profile001 extended / cut to its top face, Profile002 notched into it."""
        from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
        from freecad.maxproframe.create_notch_tool import make_notch_profile

        path = self.sketch(((0, 0, 0), (300, 0, 0)), ((100, 0, 0), (100, 200, 0)), ((200, 0, 0), (200, 200, 0)))
        beam, post, other = self.profiles(path, "Edge1", "Edge2", "Edge3")
        top = face_name(beam, Y, lambda center: abs(center.y - 20) < 1e-6)
        cut = make_extend_cut_profile(post, (beam, (top,)))
        notch = make_notch_profile(other, beam)
        self.doc.recompute()
        self.assertEqual([cut.getStatusString(), notch.getStatusString()], ["Valid", "Valid"])
        return beam, top, cut, notch

    def test_extend_cut_and_notch(self):
        beam, top, cut, notch = self.tee()

        extended, notched = self.describe(cut), self.describe(notch)

        self.assertEqual((extended["type"], notched["type"]), ("ExtendCut", "Notch"))
        self.assertEqual(
            extended["ends"],
            {
                "A": [],
                "B": [{"type": "extend_cut", "by": ref(cut), "boundary": ref(beam, top), "angle": 0.0, "gap": 0.0}],
            },
        )
        self.assertEqual(extended["length"], 180.0)
        self.assert_point(extended["end"], (100, 20, 0))
        self.assertEqual(
            notched["ends"], {"A": [], "B": [{"type": "notch", "by": ref(notch), "boundary": ref(beam), "gap": 0.0}]}
        )

    def test_every_boundary_of_a_trim_is_reported(self):
        beam, top, cut, notch = self.tee()
        post = cut.TrimmedBody
        # A Notch cuts against its first boundary only; one given more (by hand, an older file) still names each.
        notch.TrimmingBoundary = [(beam, ""), (post, "")]
        self.doc.recompute()
        self.assertEqual((notch.getStatusString(), len(notch.TrimmingBoundary)), ("Valid", 2))

        result = self.describe(notch)

        notching = {"type": "notch", "by": ref(notch), "gap": 0.0}
        self.assertEqual(result["ends"], {"A": [], "B": [{**notching, "boundary": ref(beam)}]})
        self.assertEqual(
            result["unresolved_treatments"],
            [
                {
                    **notching,
                    "boundary": ref(post),
                    "reason": "a Notch cuts against its first boundary only: this one cuts nothing",
                }
            ],
        )

    def holed(self):
        """A drill hole on the top face of a profile, then a sketch cutout on the top face of that hole piece."""
        from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout
        from freecad.maxproframe.drill_hole import make_drill_hole

        path = self.sketch(((0, 0, 0), (300, 0, 0)))
        (profile,) = self.profiles(path, "Edge1")
        top = face_name(profile, Z, lambda center: abs(center.z - 20) < 1e-6)
        vertex = vertex_name(profile, top)
        hole = make_drill_hole((profile, (top,)), vertex)
        self.doc.recompute()
        drawing = self.doc.addObject("Sketcher::SketchObject", "CutoutSketch")
        drawing.Placement = App.Placement(App.Vector(0, 0, 20), App.Rotation())
        drawing.addGeometry(Part.Circle(App.Vector(200, 0, 0), App.Vector(0, 0, 1), 5), False)
        self.doc.recompute()
        hole_top = face_name(hole, Z, lambda center: abs(center.z - 20) < 1e-6)
        cutout = make_extruded_cutout(drawing, (hole, (hole_top,)))
        self.doc.recompute()
        self.assertEqual([hole.getStatusString(), cutout.getStatusString()], ["Valid", "Valid"])
        return profile, top, vertex, hole, hole_top, drawing, cutout

    def test_holes_and_cutouts_are_listed(self):
        profile, top, vertex, hole, hole_top, drawing, cutout = self.holed()

        result = self.describe(cutout)

        self.assertEqual(
            (result["type"], result["base"], result["profile"]), ("ExtrudedCutout", ref(hole), ref(profile))
        )
        self.assertEqual(
            result["holes"],
            [
                {
                    "by": ref(hole),
                    "face": ref(profile, top),
                    "vertex": ref(profile, vertex),
                    "diameter": 10.0,
                    "count": 1,
                    "cut_type": "One wall",
                }
            ],
        )
        self.assertEqual(
            result["cutouts"],
            [
                {
                    "by": ref(cutout),
                    "type": "ExtrudedCutout",
                    "face": ref(hole, hole_top),
                    "sketch": ref(drawing),
                    "cut_type": "Through All",
                }
            ],
        )
        self.assertEqual(self.describe(hole)["type"], "DrillHole")

    def test_every_reference_round_trips_into_the_factories(self):
        from freecad.maxproframe._utils import check_subelement
        from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
        from freecad.maxproframe.drill_hole import make_drill_hole

        beam, top, cut, notch = self.tee()
        holed = self.holed()
        results = [self.describe(obj) for obj in (beam, cut, notch, holed[-1])]

        found = [item for result in results for item in references(result)]
        self.assertTrue(any("sub" in item for item in found))
        for item in found:
            obj = self.doc.getObject(item["name"])
            self.assertEqual(obj.Label, item["label"], item)
            if "sub" in item:
                self.assertEqual(check_subelement(obj, item["sub"]), item["sub"])

        described = results[1]
        path = described["path"]
        (again,) = factory().make_profile(
            [(path["name"], [path["sub"]])], described["family"], described["size"], material=described["material"]
        )
        (boundary,) = [item["boundary"] for item in described["ends"]["B"]]
        trim = make_extend_cut_profile(again, (self.doc.getObject(boundary["name"]), (boundary["sub"],)))
        (hole,) = self.describe(holed[-1])["holes"]
        drilled = make_drill_hole(
            (self.doc.getObject(hole["face"]["name"]), (hole["face"]["sub"],)), hole["vertex"]["sub"]
        )
        self.doc.recompute()
        self.assertEqual([again.getStatusString(), trim.getStatusString(), drilled.getStatusString()], ["Valid"] * 3)
        self.assertAlmostEqual(trim.Length.Value, cut.Length.Value)


class TestSubElements(DescribeCase):
    def setUp(self):
        super().setUp()
        self.part = self.doc.addObject("App::Part", "Assembly")
        self.part.Placement.Base = App.Vector(1000, 50, 0)
        (self.profile,) = self.profiles(self.sketch(((0, 0, 0), (300, 0, 0)), parent=self.part), "Edge1")

    def face(self, normal, where=lambda center: True):
        return face_name(self.profile, normal, where)

    def test_end_faces(self):
        at_a, at_b = self.face(X), self.face(-X)

        first, second = (self.describe(self.profile, sub)["subelement"] for sub in (at_a, at_b))

        self.assertEqual(
            {key: first[key] for key in ("sub", "type", "role", "end", "side", "layer", "nearest_end")},
            {"sub": at_a, "type": "Face", "role": "end", "end": "A", "side": None, "layer": None, "nearest_end": "A"},
        )
        self.assert_point(first["center"], (1300, 50, 0))
        self.assertEqual((second["role"], second["end"], second["nearest_end"]), ("end", "B", "B"))

    def test_side_faces(self):
        outer = self.face(Z, lambda center: abs(center.z - 20) < 1e-6)
        inner = self.face(-Z, lambda center: abs(center.z - 17) < 1e-6)
        left = self.face(Y, lambda center: abs(center.y - 20) < 1e-6)

        described = [self.describe(self.profile, sub)["subelement"] for sub in (outer, inner, left)]

        # The section frame: local Y (top) is global +Z here, local X (right) is global -Y.
        self.assertEqual(
            [(item["role"], item["end"], item["side"], item["layer"]) for item in described],
            [("side", None, "top", "outer"), ("side", None, "bottom", "inner"), ("side", None, "left", "outer")],
        )
        self.assert_point(described[0]["center"], (1150, 50, 20))

    def test_inner_and_outer_faces_of_a_wall_name_that_wall(self):
        outer = self.face(Z, lambda center: abs(center.z - 20) < 1e-6)
        inner = self.face(-Z, lambda center: abs(center.z - 17) < 1e-6)
        inner_right = self.face(Y, lambda center: abs(center.y + 17) < 1e-6)

        described = [self.describe(self.profile, sub)["subelement"] for sub in (outer, inner, inner_right)]

        # The inner face of the top wall looks down; the inner face of the right wall (global -Y) looks left.
        self.assertEqual(
            [(item["side"], item["layer"], item["wall"]) for item in described],
            [("top", "outer", "top"), ("bottom", "inner", "top"), ("left", "inner", "right")],
        )

    def test_round_and_open_sections_have_no_wall(self):
        path = self.sketch(((0, 0, 0), (300, 0, 0)))
        (pipe,) = factory().make_profile([(path, ["Edge1"])], "Pipe", "P", dims={"height": 40, "thickness": 3})
        (beam,) = factory().make_profile([(path, ["Edge1"])], "IPE", "100")
        self.doc.recompute()
        curved = next(
            f"Face{i}" for i, face in enumerate(pipe.Shape.Faces, 1) if face.Surface.TypeId == "Part::GeomCylinder"
        )
        flange = face_name(beam, Z, lambda center: abs(center.z - 50) < 1e-6)

        described = [self.describe(obj, sub)["subelement"] for obj, sub in ((pipe, curved), (beam, flange))]

        self.assertEqual([item["wall"] for item in described], [None, None])
        self.assertTrue(all(item["reason"] for item in described))
        self.assertEqual((described[1]["side"], described[1]["layer"]), ("top", "outer"))

    def test_vertex_lists_its_faces(self):
        result = self.describe(self.profile, "Vertex1")["subelement"]

        self.assertEqual(result["type"], "Vertex")
        self.assertIn(result["end"], ("A", "B"))
        self.assertEqual(result["end"], result["nearest_end"])
        self.assertTrue(result["faces"])
        self.assertTrue(all(re.fullmatch(r"Face\d+", face["sub"]) for face in result["faces"]))
        self.assertTrue(set(result["sides"]) <= {"left", "right", "top", "bottom"})
        self.assertTrue(result["walls"])
        self.assertEqual(result["walls"], sorted({face["wall"] for face in result["faces"] if face["wall"]}))

    def test_faces_of_an_edge_or_vertex_given_by_a_path_keep_that_path(self):
        from freecad.maxproframe._utils import check_subelement

        for element in ("Vertex1", "Edge1"):
            sub = f"{self.profile.Name}.{element}"

            faces = self.describe(self.part, sub)["subelement"]["faces"]

            direct = self.describe(self.profile, element)["subelement"]["faces"]
            self.assertTrue(direct)
            self.assertEqual(faces, [{**face, "sub": f"{self.profile.Name}.{face['sub']}"} for face in direct])
            for face in faces:
                self.assertEqual(check_subelement(self.part, face["sub"]), face["sub"])

    def test_link_path_sub_element_round_trips(self):
        from freecad.maxproframe._utils import check_subelement

        sub = f"{self.profile.Name}.{self.face(X)}"

        result = self.describe(self.part, sub)["subelement"]

        self.assertEqual((result["sub"], result["owner"], result["end"]), (sub, ref(self.profile), "A"))
        self.assert_point(result["center"], (1300, 50, 0))
        self.assertEqual(check_subelement(self.part, result["sub"]), sub)

    def test_bad_sub_element_lists_the_valid_range(self):
        count = len(self.profile.Shape.Faces)
        before = self.snapshot()
        for sub in (f"Face{count + 1}", "Side1"):
            with self.assertRaises(ValueError) as caught:
                module().describe(self.profile, sub)
            self.assertIn(f"Valid: Face1..Face{count}, Edge1..Edge", str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            module().describe("NoSuchProfile", doc=self.doc)
        self.assertIn("NoSuchProfile", str(caught.exception))
        self.assertEqual(before, self.snapshot())


class TestCutFaces(DescribeCase):
    def slotted(self):
        """A 100 x 10 mm slot through the top wall only of a profile along X (0 -> 300), on its axis."""
        from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout

        (profile,) = self.profiles(self.sketch(((0, 0, 0), (300, 0, 0))), "Edge1")
        top = face_name(profile, Z, lambda center: abs(center.z - 20) < 1e-6)
        slot = self.doc.addObject("Sketcher::SketchObject", "Slot")
        slot.Placement = App.Placement(App.Vector(0, 0, 20), App.Rotation())
        corners = [(100, -5), (200, -5), (200, 5), (100, 5)]
        for start, end in zip(corners, corners[1:] + corners[:1]):
            slot.addGeometry(Part.LineSegment(App.Vector(*start, 0), App.Vector(*end, 0)), False)
        self.doc.recompute()
        cutout = make_extruded_cutout(slot, (profile, (top,)))
        cutout.CutType = "One wall"
        self.doc.recompute()
        self.assertEqual(cutout.getStatusString(), "Valid")
        self.assertAlmostEqual(profile.Shape.Volume - cutout.Shape.Volume, 100 * 10 * 3, places=3)
        return cutout

    def test_slot_walls_are_cut_faces_of_the_wall_they_go_through(self):
        cutout = self.slotted()
        faces = {
            # End A is at x = 300: the wall at x = 100 looks towards it, the one at x = 200 towards end B.
            "looks to A": face_name(cutout, X, lambda center: abs(center.x - 100) < 1e-6),
            "looks to B": face_name(cutout, -X, lambda center: abs(center.x - 200) < 1e-6),
            # Local X (right) is global -Y.
            "looks right": face_name(cutout, -Y, lambda center: abs(center.y - 5) < 1e-6),
            "looks left": face_name(cutout, Y, lambda center: abs(center.y + 5) < 1e-6),
        }

        described = {key: self.describe(cutout, sub)["subelement"] for key, sub in faces.items()}

        self.assertEqual(
            {
                key: [item[field] for field in ("role", "end", "side", "layer", "wall")]
                for key, item in described.items()
            },
            {
                "looks to A": ["cut", None, None, None, "top"],
                "looks to B": ["cut", None, None, None, "top"],
                "looks right": ["cut", None, "right", None, "top"],
                "looks left": ["cut", None, "left", None, "top"],
            },
        )

    def test_the_end_faces_of_a_slotted_piece_stay_its_ends(self):
        cutout = self.slotted()
        at_a = face_name(cutout, X, lambda center: abs(center.x - 300) < 1e-6)
        at_b = face_name(cutout, -X, lambda center: abs(center.x) < 1e-6)

        described = [self.describe(cutout, sub)["subelement"] for sub in (at_a, at_b)]

        self.assertEqual([(item["role"], item["end"]) for item in described], [("end", "A"), ("end", "B")])


class TestOtherObjects(DescribeCase):
    def test_unknown_object_gives_identity_and_bounding_box(self):
        part = self.doc.addObject("App::Part", "Assembly")
        part.Placement.Base = App.Vector(1000, 50, 0)
        box = self.doc.addObject("Part::Box", "Box")
        part.addObject(box)
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        self.doc.recompute()

        self.assertEqual(
            self.describe(box),
            {
                "name": "Box",
                "label": "Box",
                "type": "Part::Box",
                "frame": "global",
                "units": UNITS,
                "bound_box": {"min": [1000.0, 50.0, 0.0], "max": [1010.0, 60.0, 10.0]},
            },
        )
        self.assertIsNone(self.describe(sheet)["bound_box"])

    def test_link_names_what_it_links(self):
        from freecad.maxproframe.create_link import makeLink

        (profile,) = self.profiles(self.sketch(((0, 0, 0), (300, 0, 0))), "Edge1")
        link = makeLink(profile, doc=self.doc)

        result = self.describe(link)

        self.assertEqual((result["type"], result["linked"]), ("Link", ref(profile)))

    def test_document_stays_unchanged_for_every_object_and_sub_element(self):
        from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

        path = self.sketch(((0, 0, 0), (300, 0, 0)), ((300, 0, 0), (300, 200, 0)))
        bottom, right = self.profiles(path, "Edge1", "Edge2")
        make_end_miter_profile(bottom, [(right, "")])
        self.doc.recompute()

        for obj in self.doc.Objects:
            self.describe(obj)
            shape = getattr(obj, "Shape", None)
            if shape is not None and not shape.isNull():
                for sub in ("Face1", "Edge1", "Vertex1"):
                    if shape.Faces or not sub.startswith("Face"):
                        self.describe(obj, sub)


HEADLESS_SCRIPT = """
import json
import FreeCAD, freecad, Part
freecad.__path__.insert(0, {package!r})
from freecad.maxproframe import profile_factory
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.describe import describe
doc = FreeCAD.newDocument("HeadlessDescribe")
path = doc.addObject("Sketcher::SketchObject", "Path")
path.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(300, 0, 0)), False)
path.addGeometry(Part.LineSegment(FreeCAD.Vector(300, 0, 0), FreeCAD.Vector(300, 200, 0)), False)
doc.recompute()
bottom, right = profile_factory.make_profile([("Path", ["Edge1", "Edge2"])], "Square Hollow", "40x3.0", doc=doc)
miter = make_end_miter_profile(bottom, [(right, "")])
doc.recompute()
result = {{"gui_up": bool(FreeCAD.GuiUp), "described": describe(miter.Name, "Vertex1", doc=doc)}}
print("HEADLESS-RESULT " + json.dumps(result))
"""


class TestHeadless(unittest.TestCase):
    def test_describe_runs_under_freecadcmd(self):
        result = run_in_freecadcmd(HEADLESS_SCRIPT.format(package=str(REPO / "freecad")))

        self.assertFalse(result["gui_up"])
        described = result["described"]
        self.assertEqual((described["type"], described["length"]), ("EndMiter", 320.0))
        self.assertEqual([(t["type"], t["angle"]) for t in described["ends"]["A"]], [("miter", 45.0)])
        self.assertEqual(described["subelement"]["type"], "Vertex")


if __name__ == "__main__":
    unittest.main()
