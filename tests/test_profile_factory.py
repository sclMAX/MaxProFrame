"""make_profile and find_profiles build profiles from explicit inputs, without the task panel or the GUI (S1, S6, S7)."""

import importlib
import json
import unittest
from unittest.mock import Mock, patch

import FreeCAD as App
import Part
from profile_creation_helpers import creation_panel
from test_headless_import import REPO, run_in_freecadcmd

GREEN_PREVIEW = (0.0, 0.8, 0.0)


def factory():
    return importlib.import_module("freecad.maxproframe.profile_factory")


def support_of(profile):
    support = profile.AttachmentSupport
    if isinstance(support, list):
        support = support[0]
    return support[0], tuple(support[1])


class FactoryCase(unittest.TestCase):
    def setUp(self):
        # FreeCAD 1.1.4 keeps active a transaction an earlier test closed without a change; what this test changes would
        # open it here.
        App.closeActiveTransaction(True)
        self.doc = App.newDocument("ProfileFactoryTest")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        self.sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        self.sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(100, 0, 0)), False)
        self.sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(0, 60, 0)), False)
        self.doc.recompute()

    def edge_length(self, edge):
        return self.sketch.getSubObject(edge).Length

    def assert_rejected(self, call, *fragments):
        """call raises ValueError naming every fragment and leaves the document unchanged."""
        before = [obj.Name for obj in self.doc.Objects]
        with self.assertRaises(ValueError) as caught:
            call()
        message = str(caught.exception)
        for fragment in fragments:
            self.assertIn(fragment, message)
        self.assertEqual(before, [obj.Name for obj in self.doc.Objects])
        return message


class TestMakeProfileCatalog(FactoryCase):
    def test_sketch_edge_with_catalog_family_and_size(self):
        before = len(self.doc.Objects)
        profiles = factory().make_profile([(self.sketch, ["Edge1"])], "Square Hollow", "40x3.0")

        self.assertEqual(len(profiles), 1)
        profile = profiles[0]
        self.assertEqual(len(self.doc.Objects), before + 1)
        self.assertFalse(self.doc.HasPendingTransaction)
        self.assertEqual(profile.Name, "Profile_000")
        self.assertEqual(profile.Label, "Profile_40x3.0_000")
        self.assertEqual(profile.Material, "Metal")
        self.assertEqual(profile.Family, "Square Hollow")
        self.assertEqual(profile.CatalogFamily, "Square Hollow")
        self.assertEqual(profile.SizeName, "40x3.0")
        self.assertEqual(
            (
                profile.ProfileWidth,
                profile.ProfileHeight,
                profile.Thickness,
                profile.ThicknessFlange,
                profile.RadiusLarge,
                profile.RadiusSmall,
                profile.LinearWeight,
            ),
            (40.0, 40.0, 3.0, 0.0, 6.0, 3.0, 3.3),
        )
        self.assertTrue(profile.MakeFillet)
        self.assertEqual((profile.AnchorX, profile.AnchorY), ("Center", "Center"))
        self.assertEqual(profile.MapMode, "NormalToEdge")
        self.assertEqual(support_of(profile), (self.sketch, ("Edge1",)))
        self.assertEqual(profile.Target[0], self.sketch)
        self.assertEqual(tuple(profile.Target[1]), ("Edge1",))
        self.assertEqual(profile.Parents, [])
        if getattr(profile, "ViewObject", None) is not None:
            self.assertEqual(type(profile.ViewObject.Proxy).__name__, "ViewProviderProfile")
            self.assertNotEqual(profile.ViewObject.Transparency, 80)
        # No recompute: the caller recomputes.
        self.assertTrue(profile.Shape.isNull())

        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assertAlmostEqual(profile.ProfileLength, self.edge_length("Edge1"))
        self.assertTrue(profile.Shape.isValid())

    def test_part_line_by_name_with_placement_options(self):
        line = self.doc.addObject("Part::Line", "Line")
        line.X2, line.Y2, line.Z2 = 200.0, 0.0, 0.0
        self.doc.recompute()

        (profile,) = factory().make_profile(
            [("Line", [])],
            "IPE",
            "100",
            material="Metal",
            alignment=("Left", "Top"),
            offset_x=5.0,
            offset_y=-2.5,
            rotation=90.0,
            mirror_h=True,
            mirror_v=True,
            pre_extend=True,
        )

        self.assertEqual(support_of(profile), (line, ("Edge1",)))
        self.assertEqual((profile.Family, profile.SizeName, profile.Material), ("IPE", "100", "Metal"))
        self.assertEqual(
            (profile.ProfileWidth, profile.ProfileHeight, profile.Thickness, profile.ThicknessFlange),
            (55.0, 100.0, 4.1, 5.7),
        )
        self.assertEqual((profile.AnchorX, profile.AnchorY), ("Left", "Top"))
        self.assertEqual((profile.OffsetX.Value, profile.OffsetY.Value), (5.0, -2.5))
        self.assertEqual(profile.RotationAngle, 90.0)
        self.assertTrue(profile.MirrorH and profile.MirrorV)
        self.assertEqual((profile.OffsetA, profile.OffsetB), (100.0, 100.0))
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")
        self.assertAlmostEqual(profile.ProfileLength, 400.0)

    def test_one_profile_per_edge_in_input_order(self):
        profiles = factory().make_profile([(self.sketch.Name, ["Edge2", "Edge1"])], "Square Hollow", "40x3.0")

        self.assertEqual([support_of(profile)[1] for profile in profiles], [("Edge2",), ("Edge1",)])
        self.doc.recompute()
        self.assertEqual(
            [round(profile.ProfileLength, 6) for profile in profiles],
            [round(self.edge_length(edge), 6) for edge in ("Edge2", "Edge1")],
        )

    def test_whole_sketch_stands_for_all_its_edges(self):
        profiles = factory().make_profile([(self.sketch, [])], "Flat Sections", "10x3")

        self.assertEqual([support_of(profile)[1] for profile in profiles], [("Edge1",), ("Edge2",)])


class TestMakeProfileView(FactoryCase):
    def test_profiles_get_the_create_profile_grey_in_the_gui(self):
        # L37: the colour the Create Profile panel gives the profiles it makes.
        profiles = factory().make_profile([(self.sketch, ["Edge1", "Edge2"])], "Square Hollow", "40x3.0")

        for profile in profiles:
            with self.subTest(profile=profile.Name):
                for channel, expected in zip(profile.ViewObject.ShapeColor[:3], (0.44, 0.47, 0.5)):
                    self.assertAlmostEqual(channel, expected, places=2)


class TestMakeProfileDims(FactoryCase):
    def test_dims_override_the_catalog_with_free_labels(self):
        (profile,) = factory().make_profile(
            [(self.sketch, ["Edge1"])],
            "Rectangular Hollow",
            "Shop 50x30",
            dims={"width": 30, "height": 50, "thickness": 2, "weight": 2.4},
        )

        self.assertEqual((profile.Family, profile.CatalogFamily), ("Rectangular Hollow", "Rectangular Hollow"))
        self.assertEqual((profile.SizeName, profile.Material), ("Shop 50x30", ""))
        self.assertEqual(
            (profile.ProfileWidth, profile.ProfileHeight, profile.Thickness, profile.RadiusLarge, profile.LinearWeight),
            (30.0, 50.0, 2.0, 0.0, 2.4),
        )
        self.assertFalse(profile.MakeFillet)
        self.doc.recompute()
        self.assertEqual(profile.getStatusString(), "Valid")

    def test_dims_missing_a_needed_dimension_is_named(self):
        self.assert_rejected(
            lambda: factory().make_profile([(self.sketch, ["Edge1"])], "Square Hollow", None, dims={"width": 40}),
            "height",
            "thickness",
        )

    def test_dims_unknown_key_is_rejected(self):
        self.assert_rejected(
            lambda: factory().make_profile(
                [(self.sketch, ["Edge1"])], "Flat Sections", None, dims={"width": 40, "height": 5, "thicknes": 1}
            ),
            "thicknes",
            "thickness",
        )

    def test_dims_value_that_is_not_a_number_names_the_dimension(self):
        self.assert_rejected(
            lambda: factory().make_profile(
                [(self.sketch, ["Edge1"])], "Flat Sections", None, dims={"width": "abc", "height": 5}
            ),
            "width",
            "abc",
        )


class TestMakeProfileParent(FactoryCase):
    def test_default_parent_is_the_source_part(self):
        part = self.doc.addObject("App::Part", "Part")
        part.addObject(self.sketch)

        (profile,) = factory().make_profile([(self.sketch, ["Edge1"])], "Square Hollow", "40x3.0")

        self.assertIn(profile, part.Group)

    def test_given_part_receives_the_profiles(self):
        part = self.doc.addObject("App::Part", "Assembly")

        profiles = factory().make_profile([(self.sketch, ["Edge1", "Edge2"])], "Square Hollow", "40x3.0", parent=part)

        self.assertEqual([profile in part.Group for profile in profiles], [True, True])
        self.assertNotIn(self.sketch, part.Group)

    def test_given_body_hands_the_profiles_to_its_part_and_warns(self):
        part = self.doc.addObject("App::Part", "Assembly")
        body = self.doc.addObject("PartDesign::Body", "Body")
        part.addObject(body)
        warnings = []

        (profile,) = factory().make_profile(
            [(self.sketch, ["Edge1"])], "Square Hollow", "40x3.0", parent=body, warnings=warnings
        )

        self.assertNotIn(profile, body.Group)
        self.assertIn(profile, part.Group)
        self.assertEqual(len(warnings), 1)
        self.assertIn("Body", warnings[0])


class TestMakeProfileErrors(FactoryCase):
    def make(self, edges=None, family="Square Hollow", size="40x3.0", **kwargs):
        edges = [(self.sketch, ["Edge1"])] if edges is None else edges
        return lambda: factory().make_profile(edges, family, size, **kwargs)

    def test_unknown_family_lists_closest_matches(self):
        self.assert_rejected(self.make(family="Square Holow"), "Square Holow", "Square Hollow")

    def test_unknown_size_lists_closest_matches(self):
        self.assert_rejected(self.make(size="40x3"), "40x3", "40x3.0")

    def test_unknown_material_lists_libraries(self):
        self.assert_rejected(self.make(material="Metall"), "Metall", "Metal")

    def test_size_is_required_without_dims(self):
        self.assert_rejected(self.make(size=None), "size")

    def test_missing_object(self):
        self.assert_rejected(self.make(edges=[("NoSuchPath", ["Edge1"])]), "NoSuchPath")

    def test_missing_edge(self):
        self.assert_rejected(self.make(edges=[(self.sketch, ["Edge1", "Edge9"])]), "Edge9")

    def add_curve(self, curve):
        self.sketch.addGeometry(curve, False)
        self.doc.recompute()

    def add_ellipse_arc(self):
        self.add_curve(Part.ArcOfEllipse(Part.Ellipse(App.Vector(100, 30, 0), 40, 20), -1.5708, 1.5708))

    def test_curved_edge_is_rejected(self):
        """Curved profiles S1, S2: a profile is never built on a curve other than a circular arc."""
        self.add_ellipse_arc()
        message = self.assert_rejected(self.make(edges=[(self.sketch, ["Edge1", "Edge3"])]), "Path", "Edge3")
        self.assertIn("straight", message)

    def test_whole_sketch_with_a_curved_edge_is_rejected(self):
        self.add_ellipse_arc()
        self.assert_rejected(self.make(edges=[(self.sketch, [])]), "Path", "Edge3")

    def test_full_circle_is_rejected(self):
        self.add_curve(Part.Circle(App.Vector(100, 30, 0), App.Vector(0, 0, 1), 30))
        self.assert_rejected(self.make(edges=[(self.sketch, ["Edge3"])]), "Path", "Edge3")

    def test_circular_arc_is_accepted(self):
        """Curved profiles S2: a profile follows an open circular arc, also from the whole sketch."""
        self.add_curve(Part.ArcOfCircle(Part.Circle(App.Vector(100, 30, 0), App.Vector(0, 0, 1), 30), -1.5708, 1.5708))
        profiles = self.make(edges=[(self.sketch, [])], one_piece=False)()
        self.assertEqual([tuple(profile.Target[1]) for profile in profiles], [("Edge1",), ("Edge2",), ("Edge3",)])

    def test_sub_element_that_is_not_an_edge(self):
        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.assert_rejected(self.make(edges=[(box, ["Face1"])]), "Face1")

    def test_solid_without_named_edges(self):
        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.assert_rejected(self.make(edges=[(box, [])]), "Box")

    def test_label_is_a_reference(self):
        # L20: a string is a Name first, then a Label.
        self.sketch.Label = "MyPath"

        (profile,) = self.make(edges=[("MyPath", ["Edge1"])])()

        self.assertEqual(profile.Target[0], self.sketch)
        self.assertEqual(tuple(profile.Target[1]), ("Edge1",))

    def test_empty_edge_list(self):
        self.assert_rejected(self.make(edges=[]), "at least one edge")

    def test_unknown_alignment_lists_names(self):
        self.assert_rejected(self.make(alignment=("Middle", "Top")), "Middle", "Left, Center, Right")

    def test_parent_that_is_not_a_group(self):
        self.assert_rejected(self.make(parent=self.sketch), "is not a Part or group")

    def test_container_as_edge_source(self):
        part = self.doc.addObject("App::Part", "Part")
        self.assert_rejected(self.make(edges=[(part, [])]), "is a container")

    def test_rotation_or_offset_that_is_not_a_number_names_the_argument(self):
        # R3-004: checked with the other inputs, before any profile is made.
        for name, value in (("rotation", "ninety"), ("offset_x", None), ("offset_y", "left")):
            with self.subTest(name=name):
                message = self.assert_rejected(self.make(edges=[(self.sketch, ["Edge1", "Edge2"])], **{name: value}))
                self.assertTrue(message.startswith(f"{name} must be a number"), message)
                self.assertIn(repr(value), message)

    def test_alignment_index_is_an_int_0_to_2_or_a_name(self):
        # R3-004: True, 1.0, 3 or None is no alignment, though True == 1 and 1.0 == 1.
        for value in (True, 1.0, 3, -1, None):
            with self.subTest(value=value):
                message = self.assert_rejected(self.make(alignment=("Left", value)), "vertical alignment")
                self.assertIn("Valid: 0, 1, 2, Bottom, Center, Top", message)
        (profile,) = factory().make_profile([(self.sketch, ["Edge1"])], "Square Hollow", "40x3.0", alignment=(0, 2))
        self.assertEqual((profile.AnchorX, profile.AnchorY), ("Left", "Top"))

    def test_a_failure_on_the_second_edge_removes_the_first_profile(self):
        # R3-005: the profiles made before a failure are removed again; the document is as it was.
        module = factory()
        build_profile = module.build_profile
        calls = []

        def failing_second(*args, **kwargs):
            calls.append(args)
            if len(calls) == 2:
                raise RuntimeError("second edge failed")
            return build_profile(*args, **kwargs)

        before = [obj.Name for obj in self.doc.Objects]
        with patch.object(module, "build_profile", failing_second):
            with self.assertRaises(RuntimeError):
                module.make_profile([(self.sketch, ["Edge1", "Edge2"])], "Square Hollow", "40x3.0")

        self.assertEqual(2, len(calls))
        self.assertEqual(before, [obj.Name for obj in self.doc.Objects])
        self.assertFalse(self.doc.HasPendingTransaction)

    def test_a_transaction_an_earlier_test_closed_without_a_change_is_not_taken_for_one_of_make_profile(self):
        """Nightly 52303196389: a failed Refresh Balloons ran just before test_no_transaction_is_left_open."""
        self.doc.openTransaction("Nothing changed")
        self.doc.abortTransaction()
        case = type(self)("test_no_transaction_is_left_open")
        result = case.run()
        self.assertEqual(result.failures + result.errors, [])

    def test_no_transaction_is_left_open(self):
        factory().make_profile([(self.sketch, ["Edge1", "Edge2"])], "Square Hollow", "40x3.0")
        self.assertFalse(self.doc.HasPendingTransaction)


class TestFindProfiles(unittest.TestCase):
    def test_entries_carry_material_family_size_and_dims(self):
        entries = factory().find_profiles()

        entry = next(
            e for e in entries if (e["material"], e["family"], e["size"]) == ("Metal", "Square Hollow", "40x3.0")
        )
        self.assertEqual(entry["canonical_family"], "Square Hollow")
        self.assertTrue(entry["fillet"])
        self.assertEqual(entry["dims"]["width"], 40.0)
        self.assertEqual(entry["dims"]["thickness"], 3.0)
        self.assertEqual(entry["dims"]["flange_thickness"], 0.0)
        json.dumps(entries)

    def test_family_filter(self):
        entries = factory().find_profiles(family="V-Slot")

        self.assertEqual([e["size"] for e in entries], ["20x20", "20x40", "20x60", "20x80"])
        self.assertEqual({(e["material"], e["family"]) for e in entries}, {("Aluminium Extrusion", "V-Slot")})

    def test_query_matches_size_or_family_ignoring_case(self):
        sizes = factory().find_profiles(query="20X4")
        families = factory().find_profiles(query="hollow")

        self.assertIn(("V-Slot", "20x40"), [(e["family"], e["size"]) for e in sizes])
        self.assertTrue(all("20x4" in e["size"].lower() or "20x4" in e["family"].lower() for e in sizes))
        self.assertEqual({e["family"] for e in families}, {"Square Hollow", "Rectangular Hollow"})

    def test_unknown_family_lists_closest_matches(self):
        with self.assertRaises(ValueError) as caught:
            factory().find_profiles(family="Square Holow")
        self.assertIn("Square Hollow", str(caught.exception))


class TestCreateProfilePanelPreserved(unittest.TestCase):
    """The task panel keeps creating the same profile from its form values."""

    def test_panel_profile_properties(self):
        doc = App.newDocument("PanelProfileTest")
        self.addCleanup(App.closeDocument, doc.Name)
        sketch = doc.addObject("Sketcher::SketchObject", "Path")
        sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(100, 0, 0)), False)
        doc.recompute()
        panel = creation_panel(
            family="Square Hollow", size="40x3.0", material="Metal", width=40.0, height=30.0, weight=3.3, unitprice=2.5
        )
        form = panel.form_proxy
        for name, value in (("sb_main_thickness", 3.0), ("sb_radius1", 6.0), ("sb_radius2", 3.0), ("sb_offset_x", 5)):
            setattr(form, name, Mock(value=Mock(return_value=value)))
        for name in ("cb_make_fillet", "cb_pre_extend", "cb_mirror_h"):
            setattr(form, name, Mock(isChecked=Mock(return_value=True)))
        panel.get_anchor = lambda: (0, 2)
        panel.get_rotation = lambda: 90.0

        profile = panel.make_profile(sketch, "Edge1", "Profile_000")

        self.assertEqual(profile.Name, "Profile_000")
        self.assertEqual(
            (profile.Material, profile.Family, profile.CatalogFamily, profile.SizeName),
            ("Metal", "Square Hollow", "Square Hollow", "40x3.0"),
        )
        self.assertEqual(
            (
                profile.ProfileWidth,
                profile.ProfileHeight,
                profile.Thickness,
                profile.ThicknessFlange,
                profile.RadiusLarge,
                profile.RadiusSmall,
                profile.ProfileLength,
                profile.LinearWeight,
                profile.UnitPrice,
            ),
            (40.0, 30.0, 3.0, 1.0, 6.0, 3.0, 100.0, 3.3, 2.5),
        )
        self.assertTrue(profile.MakeFillet)
        self.assertEqual((profile.AnchorX, profile.AnchorY), ("Left", "Top"))
        self.assertEqual((profile.MirrorH, profile.MirrorV, profile.RotationAngle), (True, False, 90.0))
        self.assertEqual((profile.OffsetX.Value, profile.OffsetY.Value), (5.0, 0.0))
        self.assertEqual((profile.OffsetA, profile.OffsetB), (40.0, 40.0))
        self.assertTrue(hasattr(profile, "BevelACutY"))
        self.assertEqual(profile.MapMode, "NormalToEdge")
        self.assertEqual(profile.MapPathParameter, 1)
        self.assertEqual(support_of(profile), (sketch, ("Edge1",)))
        self.assertEqual(profile.Target[0], sketch)
        if getattr(profile, "ViewObject", None) is not None:
            self.assertEqual(profile.ViewObject.Transparency, 80)
            for channel, expected in zip(profile.ViewObject.ShapeColor[:3], GREEN_PREVIEW):
                self.assertAlmostEqual(channel, expected, places=6)
            self.assertEqual(type(profile.ViewObject.Proxy).__name__, "ViewProviderProfile")


HEADLESS_SCRIPT = """
import json
import FreeCAD, freecad, Part
freecad.__path__.insert(0, {package!r})
from freecad.maxproframe.library_manager import LibraryManager
from freecad.maxproframe import profile_factory
doc = FreeCAD.newDocument("Headless")
sketch = doc.addObject("Sketcher::SketchObject", "Path")
sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(250, 0, 0)), False)
doc.recompute()
profiles = profile_factory.make_profile([("Path", ["Edge1"])], "Square Hollow", "40x3.0")
doc.recompute()
profile = profiles[0]
result = {{
    "gui_up": bool(FreeCAD.GuiUp),
    "libraries": sorted(LibraryManager().get_all_profiles()),
    "found": len(profile_factory.find_profiles(family="Square Hollow")),
    "status": profile.getStatusString(),
    "length": profile.ProfileLength,
    "shape_valid": profile.Shape.isValid(),
    "view_object": getattr(profile, "ViewObject", None) is not None,
}}
print("HEADLESS-RESULT " + json.dumps(result))
"""


class TestHeadlessFactory(unittest.TestCase):
    def test_make_profile_and_find_profiles_run_under_freecadcmd(self):
        result = run_in_freecadcmd(HEADLESS_SCRIPT.format(package=str(REPO / "freecad")))

        self.assertFalse(result["gui_up"])
        self.assertIn("Metal", result["libraries"])
        self.assertGreater(result["found"], 0)
        self.assertEqual(result["status"], "Valid")
        self.assertAlmostEqual(result["length"], 250.0)
        self.assertTrue(result["shape_valid"])
        self.assertFalse(result["view_object"])


if __name__ == "__main__":
    unittest.main()
