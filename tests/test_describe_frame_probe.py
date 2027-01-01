"""Verifier probes (odd/tasks/headless-factories.md, L12): describe() on a mitered quadrilateral frame in a moved and
turned Part, checked against the cut list and the BOM; T2b factory rules.
"""

import json
import math
import re
import unittest

import FreeCAD as App
import Part

FAMILY, SIZE = "Square Hollow", "40x3.0"
CORNERS = [(0, 0), (400, 0), (300, 300), (0, 300)]


def ref(obj, sub=None):
    data = {"name": obj.Name, "label": obj.Label}
    if sub:
        data["sub"] = sub
    return data


class FrameProbe(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("DescribeFrameProbe")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)

    def snapshot(self):
        return (
            [o.Name for o in self.doc.Objects],
            [sorted(o.State) for o in self.doc.Objects],
            [str(getattr(o, "Placement", "")) for o in self.doc.Objects],
            self.doc.HasPendingTransaction,
            self.doc.UndoCount,
        )

    def describe(self, *args, **kw):
        from freecad.maxproframe.describe import describe

        before = self.snapshot()
        result = describe(*args, **kw)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        return result

    def build(self, mitered=True):
        from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
        from freecad.maxproframe.profile_factory import make_profile

        part = self.doc.addObject("App::Part", "Frame")
        part.Placement = App.Placement(App.Vector(1000, 50, 7), App.Rotation(App.Vector(0, 0, 1), 30))
        sketch = self.doc.addObject("Sketcher::SketchObject", "Outline")
        part.addObject(sketch)
        n = len(CORNERS)
        for i in range(n):
            a, b = CORNERS[i], CORNERS[(i + 1) % n]
            sketch.addGeometry(Part.LineSegment(App.Vector(*a, 0), App.Vector(*b, 0)), False)
        self.doc.recompute()
        profiles = make_profile([(sketch, [f"Edge{i + 1}" for i in range(n)])], FAMILY, SIZE)
        self.doc.recompute()
        miters = []
        if mitered:
            for i, p in enumerate(profiles):
                prev, nxt = profiles[i - 1], profiles[(i + 1) % n]
                miters.append(make_end_miter_profile(p, [(prev, ""), (nxt, "")]))
            self.doc.recompute()
            self.assertEqual([m.getStatusString() for m in miters], ["Valid"] * n)
        return part, sketch, profiles, miters

    def g(self, part, xy):
        return part.Placement.multVec(App.Vector(xy[0], xy[1], 0))

    def close(self, got, want, tol=1e-4):
        self.assertEqual(len(got), 3)
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, delta=tol, msg=f"{got} != {list(want)}")

    @staticmethod
    def interior(i):
        n = len(CORNERS)
        p, a, b = (App.Vector(*CORNERS[j], 0) for j in ((i - 1) % n, i, (i + 1) % n))
        return math.degrees((p - a).getAngle(b - a))

    def test_mitered_frame_in_moved_part(self):
        from freecad.maxproframe.create_bom import make_bom_from_objects
        from freecad.maxproframe.cut_ends import cut_ends

        part, sketch, profiles, miters = self.build()
        n = len(CORNERS)
        results = [self.describe(m) for m in miters]
        rows = []
        for i, (m, r) in enumerate(zip(miters, results)):
            prev, nxt = profiles[i - 1], profiles[(i + 1) % n]
            first, last = self.g(part, CORNERS[i]), self.g(part, CORNERS[(i + 1) % n])
            self.assertEqual((r["type"], r["frame"]), ("EndMiter", "global"))
            self.assertEqual(r["path"]["name"], sketch.Name)
            self.assertEqual(r["path"]["sub"], f"Edge{i + 1}")
            pts = r["path"]["points"]
            # Each path point is one of the two global sketch corners of the edge.
            at = {}
            for end in "AB":
                if (App.Vector(*pts[end]) - first).Length < 1e-4:
                    at[end] = "first"
                elif (App.Vector(*pts[end]) - last).Length < 1e-4:
                    at[end] = "last"
            self.assertEqual(sorted(at.values()), ["first", "last"], (pts, first, last))
            # One miter at each end, against the neighbour sharing that corner.
            self.assertEqual([len(r["ends"]["A"]), len(r["ends"]["B"])], [1, 1], r["ends"])
            self.assertEqual(r["unresolved_treatments"], [])
            for end in "AB":
                (t,) = r["ends"][end]
                neighbour = prev if at[end] == "first" else nxt
                corner = i if at[end] == "first" else (i + 1) % n
                want_angle = (180 - self.interior(corner)) / 2
                self.assertEqual((t["type"], t["by"], t["boundary"]), ("miter", ref(m), ref(neighbour)), (i, end, t))
                self.assertAlmostEqual(t["angle"], want_angle, places=3, msg=(i, end, t))
            # Cut list: length and the angle per end (end 1 = A, end 2 = B).
            a1, a2, ends = cut_ends(m)
            num = lambda s: float(re.search(r"-?\d+(?:\.\d+)?", str(s)).group())
            rows.append(
                {
                    "piece": m.Label,
                    "describe_len": r["length"],
                    "Length": m.Length.Value,
                    "A": r["ends"]["A"][0]["angle"],
                    "B": r["ends"]["B"][0]["angle"],
                    "cut1": a1,
                    "cut2": a2,
                    "ends": ends,
                    "CuttingAngleA": m.CuttingAngleA,
                    "CuttingAngleB": m.CuttingAngleB,
                    "start": r["start"],
                    "end": r["end"],
                    "pts": pts,
                }
            )
            self.assertAlmostEqual(num(a1), r["ends"]["A"][0]["angle"], places=1, msg=rows[-1])
            self.assertAlmostEqual(num(a2), r["ends"]["B"][0]["angle"], places=1, msg=rows[-1])
            # start/end: path-line points level with the piece ends, half the height past the corner for the
            # outer tip of an extended miter.
            for end, key in (("A", "start"), ("B", "end")):
                corner_pt = App.Vector(*pts[end])
                other = App.Vector(*pts["B" if end == "A" else "A"])
                out = (corner_pt - other).normalize()
                ext = 20 * math.tan(math.radians(r["ends"][end][0]["angle"]))
                self.close(r[key], corner_pt + out * ext, tol=1e-3)
            # axes: z along A->B, global
            az = App.Vector(*r["axes"]["z"])
            self.assertAlmostEqual(az.getAngle(App.Vector(*pts["B"]) - App.Vector(*pts["A"])), 0, places=6)
            # End faces: exactly one at A and one at B, each nearest its own end.
            roles = []
            for k in range(1, len(m.Shape.Faces) + 1):
                s = self.describe(m, f"Face{k}")["subelement"]
                if s.get("role") == "end":
                    roles.append((s["end"], s["nearest_end"]))
                    self.assertEqual(s["end"], s["nearest_end"], s)
                    self.assertEqual(s["owner"], ref(m))
            self.assertEqual(sorted(roles), [("A", "A"), ("B", "B")], roles)
            # Part path gives the same global center.
            via = self.describe(part, f"{m.Name}.Face1")
            self.assertEqual(set(via) - {"subelement"}, {"name", "label", "type", "frame", "units", "bound_box"})
            self.assertEqual(via["subelement"]["center"], self.describe(m, "Face1")["subelement"]["center"])
        bom, cutlist = make_bom_from_objects(list(miters), cut_list=True, doc=self.doc)
        self.doc.recompute()
        by_label = {}
        for row in range(3, 3 + n):
            by_label[bom.get(f"N{row}")] = (bom.get(f"E{row}"), bom.get(f"F{row}"), bom.get(f"G{row}"))
        for r in results:
            length, f, gcol = by_label[r["label"]]
            self.assertAlmostEqual(float(length), r["length"], places=1)

    def test_bad_inputs(self):
        from freecad.maxproframe.describe import describe

        part, sketch, profiles, miters = self.build(mitered=False)
        before = self.snapshot()
        for args in (("NoSuchObject",), (profiles[0], "Face999"), (profiles[0], "Edge0"), (part, "Nope.Face1")):
            with self.assertRaises(ValueError):
                describe(*args, doc=self.doc)
        self.assertEqual(before, self.snapshot())
        generic = self.describe(part)
        self.assertEqual(generic["type"], "App::Part")
        self.describe(sketch, "Edge1")


class T2bProbe(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("FactoryRulesProbe")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)

    def two_profiles(self, parent=None):
        from freecad.maxproframe.profile_factory import make_profile

        sk = self.doc.addObject("Sketcher::SketchObject", "Path")
        if parent is not None:
            parent.addObject(sk)
        sk.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(300, 0, 0)), False)
        sk.addGeometry(Part.LineSegment(App.Vector(0, 100, 0), App.Vector(300, 100, 0)), False)
        self.doc.recompute()
        made = make_profile([(sk, ["Edge1", "Edge2"])], FAMILY, SIZE)
        self.doc.recompute()
        return made

    def test_populate_start_rule(self):
        from freecad.maxproframe.populate_ids import add_link_properties, populate_ids

        profiles = self.two_profiles()
        box = self.doc.addObject("Part::Box", "Box")
        link = self.doc.addObject("App::Link", "BoxLink")
        link.LinkedObject = box
        add_link_properties(link)
        self.doc.recompute()

        def run(links, **kw):
            pids = [p.PID for p in profiles] + [link.PID]
            try:
                populate_ids(
                    profiles, links, profiles, [link], kw.pop("t"), False, False, False, False, "start_at", **kw
                )
                return ("ok", [p.PID for p in profiles] + [link.PID])
            except ValueError as e:
                self.assertEqual(pids, [p.PID for p in profiles] + [link.PID], "written before ValueError")
                return ("ValueError", str(e))

        out = {
            "only_profiles_bad_letter": run(
                [], t="number_for_profiles_letters_for_links", start_number="5", start_letter="1"
            ),
            "with_link_bad_letter": run(
                [link], t="number_for_profiles_letters_for_links", start_number="5", start_letter="1"
            ),
            "zero_number": run([], t="all_numbers", start_number="0"),
            "int_number": run([], t="all_numbers", start_number=7),
            "lower_letter": run([link], t="all_letters", start_letter=" c "),
            "empty_letter_links": run([link], t="number_for_profiles_letters_for_links", start_letter=""),
            "bool_number": run([], t="all_numbers", start_number=True),
        }
        self.assertEqual(out["only_profiles_bad_letter"], ("ok", ["5", "6", ""]))
        self.assertEqual(out["with_link_bad_letter"][0], "ValueError")
        self.assertEqual(out["zero_number"][0], "ValueError")

    def test_parametric_line_vertex_forms(self):
        from freecad.maxproframe.parametric_line import make_line_between_vertices

        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        line = make_line_between_vertices((box, ["Vertex1"]), (box.Name, ("Vertex2",)), doc=self.doc)
        again = make_line_between_vertices(line.Vertex1, line.Vertex2, doc=self.doc)
        self.doc.recompute()
        self.assertEqual([line.getStatusString(), again.getStatusString()], ["Valid", "Valid"])
        count = len(self.doc.Objects)
        for v in ((box, []), (box, ["Vertex1", "Vertex2"]), (box, "Vertex99"), (box, ["Edge1"])):
            with self.assertRaises(ValueError):
                make_line_between_vertices(v, (box, "Vertex2"), doc=self.doc)
        self.assertEqual(count, len(self.doc.Objects))

    def test_cutout_factory_places_sketch(self):
        from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout, tube_face

        part = self.doc.addObject("App::Part", "Asm")
        profiles = self.two_profiles(parent=part)
        p = profiles[0]
        self.assertEqual(tube_face(p, ["Face1"]), (p, ["Face1"]))
        sk = self.doc.addObject("Sketcher::SketchObject", "Cut")
        sk.addGeometry(Part.Circle(App.Vector(150, 0, 20), App.Vector(0, 0, 1), 5), False)
        undo = self.doc.UndoCount
        top = next(
            f"Face{i}"
            for i, f in enumerate(p.Shape.Faces, 1)
            if isinstance(f.Surface, Part.Plane) and abs(f.CenterOfMass.z - 20) < 1e-6
        )
        cut = make_extruded_cutout(sk, (p, [top]))
        self.assertIn(sk, part.Group)
        self.assertIn(cut, part.Group)
        self.assertFalse(self.doc.HasPendingTransaction)
        self.assertEqual(undo, self.doc.UndoCount)
        self.doc.recompute()

    def test_recompute_frame_objects(self):
        from freecad.maxproframe._utils import recompute_frame_objects

        profiles = self.two_profiles()
        done = recompute_frame_objects(doc=self.doc)
        self.assertEqual([o.Name for o in done], [o.Name for o in profiles])

    def test_recompute_frame_objects_recomputes_a_shared_piece_once_and_first(self):
        from freecad.maxproframe._utils import recompute_frame_objects
        from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

        one, other = self.two_profiles()
        miters = [make_end_miter_profile(one, [other]), make_end_miter_profile(other, [one])]
        self.doc.recompute()
        done = [o.Name for o in recompute_frame_objects(doc=self.doc)]
        self.assertEqual(sorted(done), sorted(o.Name for o in (one, other, *miters)))
        for miter in miters:
            self.assertGreater(done.index(miter.Name), max(done.index(one.Name), done.index(other.Name)))
