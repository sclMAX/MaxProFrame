"""A document built without the GUI opens in the GUI as if built there (odd/tasks/headless-factories.md, T7, L33).

A frame in a Part (four End Miters, a Drill Hole on one, a Cutout on another) is built and saved by the factories in a
freecadcmd child (``run_in_freecadcmd``), then opened here, in the GUI: every MaxProFrame object has its MaxProFrame
view provider, the trims nest their profile in the tree, the pieces a trim, hole or cutout is made from are hidden,
and opening leaves the document unmodified. The same frame built in the GUI opens again as it was saved.
"""

import os
import shutil
import sys
import tempfile
import unittest

import FreeCAD as App
import FreeCADGui as Gui
from test_headless_import import REPO, run_in_freecadcmd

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

CHILD = """
import json, traceback
import FreeCAD as App
import freecad
freecad.__path__.insert(0, {package!r})
results = {{"gui_up": bool(App.GuiUp)}}
try:
    exec(compile({frame!r}, "FRAME", "exec"))
    doc = App.newDocument("HeadlessFrame")
    results["names"] = build(doc)
    results["visibility"] = {{obj.Name: obj.Visibility for obj in doc.Objects}}
    doc.saveAs({path!r})
except BaseException:
    results["error"] = traceback.format_exc()
print("HEADLESS-RESULT " + json.dumps(results))
"""


def settle():
    """Run the GUI event loop once: the tree lists the objects, and their view providers claim their children."""
    from PySide import QtWidgets

    QtWidgets.QApplication.processEvents()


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


class HeadlessDocumentInGuiTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.mkdtemp(prefix="mpf_headless_gui_")
        cls.path = os.path.join(cls.scratch, "headless_frame.FCStd")
        script = CHILD.format(package=str(REPO / "freecad"), frame=FRAME, path=cls.path)
        cls.results = run_in_freecadcmd(script, timeout=600)
        if "error" not in cls.results:
            # FreeCAD 1.1.4 marks the first document with a sketch a process opens modified: it sets the line and point
            # colours of the sketches then, with or without MaxProFrame. Opened once here, the tests see what opening
            # it does.
            doc = App.openDocument(cls.path)
            settle()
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
        doc = self.open(self.path)
        self.assertFalse(Gui.getDocument(doc.Name).Modified)
        self.assertEqual([], [obj.Name for obj in doc.Objects if "Touched" in obj.State])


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


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
