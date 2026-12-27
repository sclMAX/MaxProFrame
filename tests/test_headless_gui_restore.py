"""A document built without the GUI opens in the GUI as if built there (odd/tasks/headless-factories.md, T7, L33;
T7b, L36, L37).

A frame in a Part (four End Miters, a Drill Hole on one, a Cutout on another) is built and saved by the factories in a
freecadcmd child (``run_in_freecadcmd``), then opened here, in the GUI: every MaxProFrame object has its MaxProFrame
view provider, the trims nest their profile in the tree, the pieces a trim, hole or cutout is made from are hidden,
the Part holding them is shown, the profiles have the Create Profile grey, and opening leaves the document
unmodified. What a script hid or showed after the factories opens as the file saves it. The same frame built in the
GUI opens again as it was saved.

The other kinds of MaxProFrame objects (``KINDS``), each built in a freecadcmd child and opened here, open as the same
document built in the GUI shows them.

T7c (L40): every kind built and saved in the GUI opens with the view state it was saved with, restore_view attaching
nothing; a frame merged into a saved document opens as its own file saves it, not as the target file does; a file
whose saved visibility cannot be read opens its pieces shown, with one message.
"""

import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

import FreeCAD as App
import FreeCADGui as Gui
from test_headless_import import REPO, run_in_freecadcmd

# The shape colour the Create Profile panel gives a profile (L37).
GREY = (0.44, 0.47, 0.5)

# Seconds the GUI event loop runs after an open: FreeCAD 1.1.4 lists an opened document in the tree on a timer (about
# 0.15 s), and only then do the view providers claim, and hide, their children.
TREE_DELAY = 1.0

# The frame, built the same way in the freecadcmd child and here. ``build(doc)`` returns the Names of its objects.
FRAME = """
import FreeCAD as App
import Part


def _face_and_vertex(obj):
    # The largest flat face of ``obj`` along its length, and a vertex of it: "FaceN", "VertexN".
    axis = obj.Shape.BoundBox
    along = App.Vector(1, 0, 0) if axis.XLength > axis.YLength else App.Vector(0, 1, 0)
    faces = [
        (face.Area, index, face)
        for index, face in enumerate(obj.Shape.Faces, 1)
        if face.Surface.TypeId == "Part::GeomPlane" and abs(face.normalAt(0, 0).dot(along)) < 1e-6
    ]
    _, index, face = max(faces, key=lambda item: item[:2])
    vertex = next(i for i, v in enumerate(obj.Shape.Vertexes, 1) if v.isSame(face.Vertexes[0]))
    return f"Face{index}", f"Vertex{vertex}", face


def build(doc):
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
    from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout
    from freecad.maxproframe.drill_hole import make_drill_hole
    from freecad.maxproframe.profile_factory import make_profile

    # In a Part, as a frame usually is: what opening does to its pieces must not touch it.
    part = doc.addObject("App::Part", "Frame")
    outline = doc.addObject("Sketcher::SketchObject", "Outline")
    part.addObject(outline)
    corners = [App.Vector(0, 0, 0), App.Vector(600, 0, 0), App.Vector(600, 400, 0), App.Vector(0, 400, 0)]
    for i in range(4):
        outline.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    doc.recompute()
    profiles = make_profile([(outline, [])], "Square Hollow", "40x3.0")
    doc.recompute()
    miters = [make_end_miter_profile(p, [profiles[i - 1], profiles[(i + 1) % 4]]) for i, p in enumerate(profiles)]
    doc.recompute()
    face, vertex, _ = _face_and_vertex(miters[0])
    hole = make_drill_hole((miters[0], face), vertex)
    face, _, flat = _face_and_vertex(miters[2])
    sketch = doc.addObject("Sketcher::SketchObject", "CutoutSketch")
    sketch.Placement = App.Placement(flat.CenterOfMass, App.Rotation(App.Vector(0, 0, 1), flat.normalAt(0, 0)))
    sketch.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 5))
    cutout = make_extruded_cutout(sketch, (miters[2], face))
    doc.recompute()
    return {
        "profiles": [p.Name for p in profiles],
        "miters": [m.Name for m in miters],
        "hole": hole.Name,
        "cutout": cutout.Name,
        "sketch": sketch.Name,
        "invalid": [obj.Name for obj in doc.Objects if not obj.isValid()],
    }
"""

# What a script does to the frame after the factories (T7b, L36): it hides a piece and shows a profile its End Miter
# replaces again, as a file saved before the factories hid anything (522d446) saves it too, and hides the Part.
# Beside the frame, Parts without MaxProFrame pieces.
SCRIPT = """
def script(doc, names):
    doc.getObject(names["miters"][1]).Visibility = False
    doc.getObject(names["profiles"][1]).Visibility = True
    doc.getObject("Frame").Visibility = False
    other = doc.addObject("App::Part", "Other")
    other.addObject(doc.addObject("Part::Box", "Box"))
    doc.addObject("App::Part", "Empty")
    doc.recompute()
"""

CHILD = """
import json, traceback
import FreeCAD as App
import freecad
freecad.__path__.insert(0, {package!r})
results = {{"gui_up": bool(App.GuiUp)}}
try:
    exec(compile({frame!r}, "FRAME", "exec"))
    exec(compile({script!r}, "SCRIPT", "exec"))
    doc = App.newDocument("HeadlessFrame")
    results["names"] = build(doc)
    results["visibility"] = {{obj.Name: obj.Visibility for obj in doc.Objects}}
    doc.saveAs({path!r})
    doc = App.newDocument("ScriptedFrame")
    script(doc, build(doc))
    doc.saveAs({scripted!r})
except BaseException:
    results["error"] = traceback.format_exc()
print("HEADLESS-RESULT " + json.dumps(results))
"""

# The other kinds of MaxProFrame objects, built the same way in a freecadcmd child and here: ``KINDS[kind](doc)``.
KINDS_SOURCE = """
import FreeCAD as App
import Part

from freecad.maxproframe.profile_factory import make_profile

X, Y = App.Vector(1, 0, 0), App.Vector(0, 1, 0)


def path(doc, *edges, name="Path"):
    sketch = doc.addObject("Sketcher::SketchObject", name)
    for a, b in edges:
        sketch.addGeometry(Part.LineSegment(App.Vector(*a), App.Vector(*b)))
    doc.recompute()
    return sketch


def tubes(sketch):
    made = make_profile([(sketch, [])], "Square Hollow", "40x3.0")
    sketch.Document.recompute()
    return made


def face_towards(obj, direction):
    # Name of the planar face of ``obj`` whose outward normal runs along ``direction``, farthest that way.
    faces = [
        (face.CenterOfMass.dot(direction), "Face%d" % index)
        for index, face in enumerate(obj.Shape.Faces, start=1)
        if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).getAngle(direction) < 1e-6
    ]
    return max(faces)[1]


def folded(doc):
    # A Folded Bar of an L in a folder, its Folded Corner and its Unfolded Bar.
    from freecad.maxproframe.folded_bar import make_folded_bar, make_unfolded_bar
    from freecad.maxproframe.unfolded_geometry import CornerSettings

    folder = doc.addObject("App::DocumentObjectGroup", "Folder")
    sketch = path(doc, ((0, 0, 0), (300, 0, 0)), ((300, 0, 0), (300, 200, 0)))
    folder.addObject(sketch)
    bottom, right = tubes(sketch)
    bar = make_folded_bar([bottom, right], CornerSettings(outer_radius=8.0, k_factor=0.4, key=False), doc=doc)
    doc.recompute()
    make_unfolded_bar(bar.Name, doc=doc)
    doc.recompute()


def tabs(doc):
    # A Tabs Interlock with its tabs and slots pieces, on a T: Crossbar cut to Rail.
    from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
    from freecad.maxproframe.tab_interlock import make_tab_interlock

    crossbar, rail = tubes(path(doc, ((0, 0, 0), (300, 0, 0)), ((300, -200, 0), (300, 200, 0))))
    trim = make_extend_cut_profile(crossbar, (rail, (face_towards(rail, -X),)))
    doc.recompute()
    make_tab_interlock(trim.Name, face_towards(trim, Y), rail.Name, face_towards(rail, -X), doc=doc)
    doc.recompute()


def fingers(doc):
    # A Fingers Interlock with its finger pieces, on an L of two End Miters.
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
    from freecad.maxproframe.miter_finger_interlock import make_miter_fingers

    bottom, right = tubes(path(doc, ((0, 0, 0), (300, 0, 0)), ((300, 0, 0), (300, 200, 0))))
    miter_a = make_end_miter_profile(bottom, [right], True, 0.0)
    miter_b = make_end_miter_profile(right, [bottom], True, 0.0)
    doc.recompute()
    make_miter_fingers((miter_a.Name, face_towards(miter_a, Y)), (miter_b.Name, face_towards(miter_b, -X)), doc=doc)
    doc.recompute()


def pattern(doc):
    # A Profile Pattern of three slats along a guide.
    from freecad.maxproframe.profile_pattern import make_profile_pattern

    guide = path(doc, ((0, 0, 0), (0, 1000, 0)), name="Guide")
    (slat,) = tubes(path(doc, ((0, 0, 0), (300, 0, 0))))
    make_profile_pattern(slat, (guide, "Edge1"), count=3, pitch=200.0)
    doc.recompute()


def line(doc):
    # A Parametric Line up from the end of a sketch, with a profile on it.
    from freecad.maxproframe.parametric_line import make_line_from_vertex

    upright = make_line_from_vertex((path(doc, ((0, 0, 0), (300, 0, 0))), "Vertex2"), "+Z", 100.0, doc=doc)
    doc.recompute()
    tubes(upright)


def custom(doc):
    # A Custom Profile of a 20 x 30 rectangle, as the Create Profile panel builds it.
    from freecad.maxproframe.profile_factory import CUSTOM_FAMILY, DIM_NAMES, build_profile

    corners = [(0, 0, 0), (20, 0, 0), (20, 30, 0), (0, 30, 0)]
    section = path(doc, *zip(corners, corners[1:] + corners[:1]), name="Section")
    build_profile(
        doc,
        "Profile_000",
        path(doc, ((0, 0, 0), (300, 0, 0))),
        "Edge1",
        material="",
        family=CUSTOM_FAMILY,
        catalog_family=CUSTOM_FAMILY,
        size="Section",
        dims={name: 0.0 for name in DIM_NAMES if name != "lip_length"},
        make_fillet=False,
        custom_profile=section,
    )
    doc.recompute()


KINDS = {"folded": folded, "tabs": tabs, "fingers": fingers, "pattern": pattern, "line": line, "custom": custom}
"""

KINDS_CHILD = """
import json, os, traceback
import FreeCAD as App
import freecad
freecad.__path__.insert(0, {package!r})
results = {{"gui_up": bool(App.GuiUp)}}
exec(compile({kinds!r}, "KINDS", "exec"))
for kind, build in KINDS.items():
    try:
        doc = App.newDocument("Headless_" + kind)
        build(doc)
        results[kind] = {{
            "invalid": [obj.Name for obj in doc.Objects if not obj.isValid()],
            "visibility": {{obj.Name: obj.Visibility for obj in doc.Objects}},
        }}
        doc.saveAs(os.path.join({scratch!r}, kind + ".FCStd"))
    except BaseException:
        results[kind] = {{"error": traceback.format_exc()}}
print("HEADLESS-RESULT " + json.dumps(results))
"""

# The view providers each kind has among its objects.
KIND_VIEW_PROVIDERS = {
    "folded": {"ViewProviderFoldedBar", "ViewProviderFoldedCorner", "ViewProviderUnfoldedBar", "ViewProviderProfile"},
    "tabs": {"ViewProviderInterlock", "ViewProviderTabPiece", "ViewProviderSlotPiece", "ViewProviderTrimmedProfile"},
    "fingers": {"ViewProviderInterlock", "ViewProviderFingerPiece", "ViewProviderTrimmedProfile"},
    "pattern": {"ViewProviderProfilePattern", "ViewProviderProfile"},
    "line": {"ParametricLineViewProvider", "ViewProviderProfile"},
    "custom": {"ViewProviderCustomProfile"},
}


def settle():
    """Run the GUI event loop once: the tree lists the objects, and their view providers claim their children."""
    from PySide import QtWidgets

    QtWidgets.QApplication.processEvents()


def settle_tree():
    """Run the GUI event loop for TREE_DELAY: the tree lists the document opened and its view providers claim their
    children, as they do a moment after any open, however fast the machine."""
    deadline = time.monotonic() + TREE_DELAY
    while time.monotonic() < deadline:
        settle()
        time.sleep(0.02)


def build_here(doc):
    scope = {}
    exec(compile(FRAME, "FRAME", "exec"), scope)
    return scope["build"](doc)


def view_providers():
    """{role: view provider class} of the frame's MaxProFrame objects, as the factories give them in the GUI."""
    from freecad.maxproframe.drill_hole import ViewProviderDrillHole
    from freecad.maxproframe.extruded_cutout import ViewProviderExtrudedCutout
    from freecad.maxproframe.profile import ViewProviderProfile
    from freecad.maxproframe.trimmed_profile import ViewProviderTrimmedProfile

    return {
        "profiles": ViewProviderProfile,
        "miters": ViewProviderTrimmedProfile,
        "hole": ViewProviderDrillHole,
        "cutout": ViewProviderExtrudedCutout,
    }


def by_role(names):
    """[(role, Name)] of every MaxProFrame object of the frame."""
    pairs = [(role, name) for role in ("profiles", "miters") for name in names[role]]
    return pairs + [("hole", names["hole"]), ("cutout", names["cutout"])]


def hidden(names):
    """The Names the GUI hides as it makes the frame: each profile under its End Miter, the miters under the hole and
    the cutout. The cutout sketch is not one: the tree hides it when it lists it under the cutout."""
    return {*names["profiles"], names["miters"][0], names["miters"][2]}


def visibility(doc, names):
    """{Name: (shown in the view, saved Visibility)} of every MaxProFrame object of the frame in ``doc``."""
    objs = [doc.getObject(name) for _, name in by_role(names)]
    return {obj.Name: (obj.ViewObject.Visibility, obj.Visibility) for obj in objs}


def shown_unless_hidden(doc, names):
    """{Name: (shown, shown)} as ``visibility`` should read: every object shown but the ``hidden`` ones."""
    return {name: (name not in hidden(names),) * 2 for name in visibility(doc, names)}


def views(doc):
    """{Name: (view provider class, shown)} of every object of ``doc``."""
    return {obj.Name: (type(getattr(obj.ViewObject, "Proxy", None)), obj.ViewObject.Visibility) for obj in doc.Objects}


def is_maxproframe(obj):
    return type(getattr(obj, "Proxy", None)).__module__.startswith("freecad.maxproframe.")


def tree(doc):
    """{Name: (view provider class name, shown, Names it nests)} of every MaxProFrame object of ``doc``. The view of
    each is read before any nests: nesting hides what some of them nest."""
    objs = [obj for obj in doc.Objects if is_maxproframe(obj)]
    shown = {obj.Name: obj.ViewObject.Visibility for obj in objs}
    return {
        obj.Name: (
            type(getattr(obj.ViewObject, "Proxy", None)).__name__,
            shown[obj.Name],
            [child.Name for child in obj.ViewObject.claimChildren()],
        )
        for obj in objs
    }


def grey(view):
    """The shape colour of ``view`` rounded to two decimals, as GREY reads."""
    return tuple(round(channel, 2) for channel in view.ShapeColor[:3])


class HeadlessDocumentInGuiTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.mkdtemp(prefix="mpf_headless_gui_")
        cls.path = os.path.join(cls.scratch, "headless_frame.FCStd")
        cls.scripted = os.path.join(cls.scratch, "scripted_frame.FCStd")
        script = CHILD.format(
            package=str(REPO / "freecad"), frame=FRAME, script=SCRIPT, path=cls.path, scripted=cls.scripted
        )
        cls.results = run_in_freecadcmd(script, timeout=600)
        if "error" not in cls.results:
            # FreeCAD 1.1.4 marks the first document with a sketch a process opens modified: it sets the line and point
            # colours of the sketches then, with or without MaxProFrame. Opened once here, the tests see what opening
            # it does.
            doc = App.openDocument(cls.path)
            settle_tree()
            App.closeDocument(doc.Name)
            settle()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.scratch, ignore_errors=True)

    def setUp(self):
        self.assertFalse(self.results["gui_up"], "freecadcmd must run without the GUI")
        self.assertNotIn("error", self.results, self.results.get("error"))
        self.names = self.results["names"]
        self.assertEqual([], self.names["invalid"])

    def open(self, path):
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        settle()
        return doc

    def test_headless_factories_save_hidden_what_the_gui_hides(self):
        saved = {name: self.results["visibility"][name] for _, name in by_role(self.names)}
        self.assertEqual(hidden(self.names), {name for name, shown in saved.items() if not shown})

    def test_every_maxproframe_object_gets_its_view_provider(self):
        doc = self.open(self.path)
        expected = view_providers()
        for role, name in by_role(self.names):
            obj = doc.getObject(name)
            proxy = obj.ViewObject.Proxy
            self.assertIs(expected[role], type(proxy), name)
            # Attached: it knows its object, as the tree and the edit commands need.
            self.assertIs(obj, getattr(proxy, "Object", None), name)

    def test_trims_holes_and_cutouts_nest_what_they_are_made_from(self):
        doc = self.open(self.path)
        names = self.names
        for profile, miter in zip(names["profiles"], names["miters"]):
            children = doc.getObject(miter).ViewObject.claimChildren()
            self.assertEqual([profile], [child.Name for child in children], miter)
        self.assertEqual(
            [names["miters"][0]], [c.Name for c in doc.getObject(names["hole"]).ViewObject.claimChildren()]
        )
        self.assertEqual(
            [names["miters"][2], names["sketch"]],
            [c.Name for c in doc.getObject(names["cutout"]).ViewObject.claimChildren()],
        )

    def test_pieces_made_into_another_are_hidden(self):
        doc = self.open(self.path)
        self.assertEqual(shown_unless_hidden(doc, self.names), visibility(doc, self.names))

    def test_opening_leaves_the_document_unmodified(self):
        # Also once the tree lists it: a view provider hiding a child already hidden would mark it modified.
        doc = self.open(self.path)
        settle_tree()
        self.assertFalse(Gui.getDocument(doc.Name).Modified)
        self.assertEqual([], [obj.Name for obj in doc.Objects if "Touched" in obj.State])

    def test_opening_a_frame_saved_in_the_gui_leaves_it_unmodified(self):
        # The view providers claim their children whatever saved the file.
        doc = App.newDocument("GuiFrame")
        build_here(doc)
        settle_tree()
        path = os.path.join(tempfile.mkdtemp(dir=self.scratch), "gui_frame.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        settle()
        doc = self.open(path)
        settle_tree()
        self.assertFalse(Gui.getDocument(doc.Name).Modified)
        self.assertEqual([], [obj.Name for obj in doc.Objects if "Touched" in obj.State])

    def test_headless_cutout_saves_its_sketch_hidden(self):
        # L37: the GUI hides it as the tree lists it under the cutout.
        self.assertFalse(self.results["visibility"][self.names["sketch"]])

    def test_the_part_holding_the_frame_opens_shown(self):
        # L37: FreeCAD opens every object of a file without view data hidden.
        doc = self.open(self.path)
        self.assertTrue(doc.getObject("Frame").ViewObject.Visibility)

    def test_profiles_open_with_the_create_profile_grey(self):
        doc = self.open(self.path)
        colours = {name: grey(doc.getObject(name).ViewObject) for name in self.names["profiles"]}
        self.assertEqual(dict.fromkeys(self.names["profiles"], GREY), colours)

    def test_a_piece_a_script_hid_opens_hidden(self):
        doc = self.open(self.scripted)
        names = self.names
        expected = {name: shown for name, (shown, _) in shown_unless_hidden(doc, names).items()}
        expected[names["miters"][1]] = False
        self.assertEqual(expected, {name: shown for name, (shown, _) in visibility(doc, names).items()})

    def test_a_replaced_profile_saved_shown_opens_hidden(self):
        # Pinning: shown by a script, or by a file saved before the factories hid it (522d446, L33). Its End Miter
        # hides it again in the GUI as FreeCAD updates the view of the opened document (trimmed_profile.updateData).
        doc = self.open(self.scripted)
        self.assertFalse(doc.getObject(self.names["profiles"][1]).ViewObject.Visibility)

    def test_a_part_the_file_saves_hidden_stays_hidden(self):
        # Pinning: the script hid the Part.
        doc = self.open(self.scripted)
        self.assertFalse(doc.getObject("Frame").ViewObject.Visibility)

    def test_parts_without_maxproframe_pieces_open_as_freecad_opens_them(self):
        # Pinning: a Part holding a Box opens as an empty Part does: hidden on FreeCAD 1.1.4, which opens every object
        # of a file without view data hidden (L35, L39). The Part holding the frame opens shown
        # (test_the_part_holding_the_frame_opens_shown).
        doc = self.open(self.scripted)
        opened = {name: doc.getObject(name).ViewObject.Visibility for name in ("Other", "Empty")}
        if App.Version()[:3] == ["1", "1", "4"]:
            self.assertEqual({"Other": False, "Empty": False}, opened)
        else:
            self.assertEqual(opened["Empty"], opened["Other"])

    def merge(self, source, *taken):
        """A saved document, in which ``taken`` were Boxes saved hidden and then deleted, with ``source`` merged."""
        target = App.newDocument("Target")
        self.addCleanup(App.closeDocument, target.Name)
        for name in taken:
            target.addObject("Part::Box", name)
        target.recompute()
        settle()
        for name in taken:
            target.getObject(name).ViewObject.Visibility = False
        target.saveAs(os.path.join(tempfile.mkdtemp(dir=self.scratch), "target.FCStd"))
        for name in taken:
            target.removeObject(name)
        target.mergeProject(source)
        settle()
        for name in taken:
            # The merged object has the Name the target file saves hidden.
            merged = target.getObject(name)
            self.assertIsNotNone(merged, name)
            self.assertNotEqual("Part::Box", merged.TypeId, name)
        return target

    def test_a_frame_merged_into_a_saved_document_opens_as_its_own_file_saves_it(self):
        # L40: on merge the target document's file saves other objects under the same Names.
        names = self.names
        doc = self.merge(self.path, names["miters"][1], "Frame")
        self.assertEqual(shown_unless_hidden(doc, names), visibility(doc, names))
        self.assertTrue(doc.getObject("Frame").ViewObject.Visibility)

    def test_a_piece_a_script_hid_stays_hidden_merged(self):
        doc = self.merge(self.scripted)
        expected = {name: shown for name, (shown, _) in shown_unless_hidden(doc, self.names).items()}
        expected[self.names["miters"][1]] = False
        self.assertEqual(expected, {name: shown for name, (shown, _) in visibility(doc, self.names).items()})

    def test_a_file_whose_visibility_cannot_be_read_opens_its_pieces_shown_with_one_message(self):
        # L40: read before any view provider is attached; one message for the file, no error per object.
        from freecad.maxproframe import view_restore

        copy = os.path.join(tempfile.mkdtemp(dir=self.scratch), "unreadable.FCStd")
        shutil.copyfile(self.path, copy)
        with (
            patch.object(view_restore.safe_xml, "fromstring", side_effect=ValueError("XML not read: test")),
            patch.object(App.Console, "PrintError") as error,
            patch.object(App.Console, "PrintWarning") as warning,
        ):
            doc = self.open(copy)
        self.assertEqual([], error.call_args_list)
        messages = [call.args[0] for call in warning.call_args_list if "MaxProFrame" in call.args[0]]
        self.assertEqual(1, len(messages), messages)
        # FreeCAD names its files with "/", on Windows too.
        self.assertIn(copy.replace(os.sep, "/"), messages[0])
        expected = view_providers()
        self.assertEqual(
            {name: expected[role] for role, name in by_role(self.names)},
            {name: type(doc.getObject(name).ViewObject.Proxy) for _, name in by_role(self.names)},
        )
        self.assertEqual(shown_unless_hidden(doc, self.names), visibility(doc, self.names))
        self.assertTrue(doc.getObject("Frame").ViewObject.Visibility)


class GuiDocumentTest(unittest.TestCase):
    """A frame built in the GUI: the factories set the view and the saved Visibility alike, and it opens as saved."""

    maxDiff = None

    def setUp(self):
        self.scratch = tempfile.mkdtemp(prefix="mpf_gui_frame_")
        self.addCleanup(shutil.rmtree, self.scratch, True)
        self.doc = App.newDocument("GuiFrame")
        self.names = build_here(self.doc)
        self.assertEqual([], self.names["invalid"])

    def tearDown(self):
        if self.doc is not None:
            App.closeDocument(self.doc.Name)

    def test_gui_factories_hide_the_view_and_the_saved_visibility_alike(self):
        self.assertEqual(shown_unless_hidden(self.doc, self.names), visibility(self.doc, self.names))

    def test_a_part_a_gui_saved_file_stores_hidden_stays_hidden(self):
        # Pinning (L37): only a file without view data has its Part shown.
        settle()
        self.doc.getObject("Frame").ViewObject.Visibility = False
        path = os.path.join(self.scratch, "hidden_part.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = None

        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        settle()
        self.assertFalse(doc.getObject("Frame").ViewObject.Visibility)

    def test_gui_document_opens_as_saved(self):
        settle()
        path = os.path.join(self.scratch, "gui_frame.FCStd")
        self.doc.saveAs(path)
        saved = views(self.doc)
        App.closeDocument(self.doc.Name)
        self.doc = None

        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        settle()
        opened = views(doc)
        self.assertEqual(saved, opened)


# View state set by hand in the GUI before saving (L40): {kind: {Name: {view property: value}}}. A Folded Corner is an
# App::FeaturePython: its view has no ShapeColor, so it is hidden instead and its Folded Bar coloured.
RED, BLUE = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
HAND_SET = {
    "frame": {
        "Frame": {"Visibility": False},
        "Profile_001_Mt": {"Visibility": False},
        "Profile_000": {"ShapeColor": RED},
    },
    "folded": {
        "FoldedCorner": {"Visibility": False},
        "FoldedBar": {"ShapeColor": BLUE},
        "UnfoldedBar": {"Visibility": False},
        "Profile_000": {"ShapeColor": RED},
    },
    "pattern": {"Profile_000": {"ShapeColor": RED}},
    "line": {"Profile_000": {"Visibility": False}},
    "custom": {"Profile_000": {"ShapeColor": BLUE}},
    "tabs": {"Profile_000_Tr_Tb": {"Visibility": False}},
    "fingers": {"Profile_001_Mt_Fg": {"Visibility": False}},
}


def view_state(doc):
    """{Name: (view provider class, shown, shape colour to two decimals or None)} of every object of ``doc``."""
    return {
        obj.Name: (
            type(getattr(obj.ViewObject, "Proxy", None)),
            obj.ViewObject.Visibility,
            grey(obj.ViewObject) if hasattr(obj.ViewObject, "ShapeColor") else None,
        )
        for obj in doc.Objects
    }


class GuiSavedKindsTest(unittest.TestCase):
    """Pinning (L40): every kind built and saved in the GUI, its view state set by hand, opens as saved; FreeCAD
    restores each view provider before onDocumentRestored (none is missing nor an int), so restore_view attaches none.
    """

    maxDiff = None

    def test_every_kind_saved_in_the_gui_opens_with_its_saved_view_state(self):
        from freecad.maxproframe import view_restore

        scratch = tempfile.mkdtemp(prefix="mpf_gui_kinds_")
        self.addCleanup(shutil.rmtree, scratch, True)
        scope = {}
        exec(compile(KINDS_SOURCE, "KINDS", "exec"), scope)
        builders = {**scope["KINDS"], "frame": build_here}
        for kind, build in builders.items():
            with self.subTest(kind=kind):
                doc = App.newDocument("Saved_" + kind)
                build(doc)
                settle()
                for name, properties in HAND_SET.get(kind, {}).items():
                    for prop, value in properties.items():
                        setattr(doc.getObject(name).ViewObject, prop, value)
                settle()
                saved = view_state(doc)
                path = os.path.join(scratch, kind + ".FCStd")
                doc.saveAs(path)
                App.closeDocument(doc.Name)
                settle()

                with patch.object(view_restore, "_view_provider", wraps=view_restore._view_provider) as attached:
                    doc = App.openDocument(path)
                    self.addCleanup(App.closeDocument, doc.Name)
                    settle()
                self.assertEqual([], [call.args[0].Name for call in attached.call_args_list])
                self.assertEqual(saved, view_state(doc))


class SavedVisibilityTest(unittest.TestCase):
    """L40: a file whose saved visibility cannot be read opens its objects shown, with one message for the file."""

    def setUp(self):
        self.scratch = tempfile.mkdtemp(prefix="mpf_saved_visibility_")
        self.addCleanup(shutil.rmtree, self.scratch, True)

    def craft(self, name, document=None):
        """A file ``name`` in the scratch directory: a zip holding ``document`` as Document.xml, or not a zip."""
        path = os.path.join(self.scratch, name)
        if document is None:
            with open(path, "wb") as handle:
                handle.write(b"not a zip")
            return path
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(*document)
        return path

    def test_an_unreadable_file_opens_its_objects_shown_with_one_message(self):
        from freecad.maxproframe.view_restore import saved_visibility

        no_bool = (
            '<Document><ObjectData><Object name="Box"><Properties>'
            '<Property name="Visibility" type="App::PropertyBool"/>'
            "</Properties></Object></ObjectData></Document>"
        )
        files = {
            "not a zip": self.craft("not_a_zip.FCStd"),
            "no Document.xml": self.craft("no_document.FCStd", ("GuiDocument.xml", "<Document/>")),
            "malformed Document.xml": self.craft("malformed.FCStd", ("Document.xml", "<Document")),
            "Visibility without a Bool": self.craft("no_bool.FCStd", ("Document.xml", no_bool)),
        }
        for case, path in files.items():
            with self.subTest(case=case), patch.object(App.Console, "PrintWarning") as warning:
                objs = [
                    SimpleNamespace(Name=name, State=[], Visibility=False, Document=SimpleNamespace(FileName=path))
                    for name in ("Box", "Box001")
                ]
                self.assertEqual([True, True], [saved_visibility(obj) for obj in objs])
                messages = [call.args[0] for call in warning.call_args_list]
                self.assertEqual(1, len(messages), messages)
                self.assertIn(path, messages[0])


class ViewProvidersTest(unittest.TestCase):
    def test_every_view_provider_entry_names_an_existing_class(self):
        # Pinning (L36): a wrong name would raise AttributeError while a document opens.
        import importlib

        from freecad.maxproframe.view_restore import PACKAGE, VIEW_PROVIDERS

        names = {name for pair in VIEW_PROVIDERS.items() for name in pair} | {"profile:ViewProviderCustomProfile"}
        for name in sorted(names):
            module, cls = name.split(":")
            with self.subTest(name=name):
                self.assertTrue(isinstance(getattr(importlib.import_module(f"{PACKAGE}.{module}"), cls), type))


class HeadlessKindsInGuiTest(unittest.TestCase):
    """Each of ``KINDS`` built without the GUI opens as the same document built in the GUI shows it."""

    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.mkdtemp(prefix="mpf_headless_kinds_")
        script = KINDS_CHILD.format(package=str(REPO / "freecad"), kinds=KINDS_SOURCE, scratch=cls.scratch)
        cls.results = run_in_freecadcmd(script, timeout=600)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.scratch, ignore_errors=True)

    def result(self, kind):
        self.assertFalse(self.results["gui_up"], "freecadcmd must run without the GUI")
        result = self.results[kind]
        self.assertNotIn("error", result, result.get("error"))
        self.assertEqual([], result["invalid"])
        return result

    def open(self, kind):
        doc = App.openDocument(os.path.join(self.scratch, kind + ".FCStd"))
        self.addCleanup(App.closeDocument, doc.Name)
        settle()
        return doc

    def built_here(self, kind):
        scope = {}
        exec(compile(KINDS_SOURCE, "KINDS", "exec"), scope)
        doc = App.newDocument("Gui_" + kind)
        self.addCleanup(App.closeDocument, doc.Name)
        scope["KINDS"][kind](doc)
        settle()
        return doc

    def check(self, kind):
        """The kind opens as built in the GUI: view providers, shown or hidden, nesting; saved hidden alike."""
        saved = self.result(kind)["visibility"]
        here = self.built_here(kind)
        expected = tree(here)
        made_here = {obj.Name: obj.Visibility for obj in here.Objects if obj.Name in expected}
        opened = tree(self.open(kind))
        self.assertLessEqual(KIND_VIEW_PROVIDERS[kind], {provider for provider, _, _ in opened.values()})
        self.assertEqual(expected, opened)
        self.assertEqual(made_here, {name: saved[name] for name in made_here})

    def test_folded_bar_with_its_corner_and_unfolded_bar(self):
        self.check("folded")

    def test_the_folder_holding_a_folded_bar_opens_shown(self):
        self.result("folded")
        self.assertTrue(self.open("folded").getObject("Folder").ViewObject.Visibility)

    def test_tabs_interlock_with_its_pieces(self):
        self.check("tabs")

    def test_fingers_interlock_with_its_pieces(self):
        self.check("fingers")

    def test_profile_pattern(self):
        # Pinning: already opened so before T7b.
        self.check("pattern")

    def test_parametric_line(self):
        # Pinning: already opened so before T7b.
        self.check("line")

    def test_custom_profile(self):
        # Pinning: already opened so before T7b.
        self.check("custom")

    def test_an_error_restoring_a_view_is_reported_and_the_document_opens(self):
        # The Interlock restores its pieces after itself: one failing object leaves the others restored.
        self.result("tabs")
        from freecad.maxproframe import view_restore

        replaced = view_restore.replaced

        def failing(obj):
            if obj.Name.startswith("Interlock"):
                raise RuntimeError("no view today")
            return replaced(obj)

        with (
            patch.object(view_restore, "replaced", side_effect=failing),
            patch.object(App.Console, "PrintError") as error,
        ):
            doc = self.open("tabs")
        interlock = next(obj for obj in doc.Objects if obj.Name.startswith("Interlock"))
        reported = "".join(call.args[0] for call in error.call_args_list)
        self.assertIn(interlock.Label, reported)
        self.assertIn("no view today", reported)
        pieces = {
            type(obj.ViewObject.Proxy).__name__
            for obj in doc.Objects
            if type(getattr(obj, "Proxy", None)).__name__ in ("TabPiece", "SlotPiece")
        }
        self.assertEqual({"ViewProviderTabPiece", "ViewProviderSlotPiece"}, pieces)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
