"""Projects saved while MaxProFrame does not load get their pieces back (odd/tasks/restore-lost-proxies.md: S2-S9).

Each document of ``BUILDERS`` is saved twice: as it is, and as FreeCAD saves it again without MaxProFrame, every
``Proxy`` null and all the rest kept. Both are opened, the second one repaired: everything their objects hold is the
same, right after the repair and after the same edits.
"""

import os
import re
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from test_headless_gui_restore import FRAME, KINDS_SOURCE
from test_profile_chain import BEND, TUBE, line

from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.create_extruded_cutout_tool import make_cutout_sketch, make_extruded_cutout
from freecad.maxproframe.create_notch_tool import make_notch_profile
from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.folded_bar import make_unfolded_bar
from freecad.maxproframe.profile import Profile
from freecad.maxproframe.profile_factory import make_profile
from freecad.maxproframe.proxy_restore import ProjectRepair, restore_proxies
from freecad.maxproframe.view_restore import PACKAGE, VIEW_PROVIDERS

HELPERS, KINDS = {}, {}
exec(compile(FRAME, "FRAME", "exec"), HELPERS)
exec(compile(KINDS_SOURCE, "KINDS", "exec"), KINDS)
SEPARATE = {"Type": "Profile", "bevels_combined": False}
COMBINED = {"Type": "Profile", "bevels_combined": True}
# What the versions that made each kind first did not save yet (tags v1.5.0 to v1.18.0).
ADDED_LATER = {
    "BendKFactor", "CutoutWarning", "KeepEnd", "CenterAlong", "CenterAcross", "ReferenceAnchor", "ReferenceSide",
    "BaseTubes", "TangentHinge", "Plane", "Angle",
}  # fmt: skip


# The other edits: Direction and Length are those of a Parametric Line, and Length what a recompute gives a piece.
EDITS = {"Diameter": 7.0, "Count": 2, "OuterRadius": 9.0, "BevelStartCut": 30.0, "Direction": "-Z", "Length": 150.0}


def sketch(doc, *curves):
    made = doc.addObject("Sketcher::SketchObject", "Path")
    for curve in curves:
        made.addGeometry(curve)
    doc.recompute()
    return made


def tubes(doc, *curves):
    made = make_profile([(sketch(doc, *curves), [])], **TUBE)
    doc.recompute()
    return made


def chain(doc):
    """profile + miter + notch + cutout + hole in a Part, and a beveled end; the hole is saved touched."""
    part = doc.addObject("App::Part", "Frame")
    path = sketch(doc, line(0, 0, 600, 0), line(600, 0, 600, 400), line(300, -200, 300, 200))
    part.addObject(path)
    base, side, post = make_profile([(path, [])], **TUBE)
    doc.recompute()
    side.BevelACutY = 20.0
    doc.recompute()
    miter = make_end_miter_profile(base, [side])
    doc.recompute()
    notch = make_notch_profile(miter, post)
    doc.recompute()
    face, _, flat = HELPERS["_face_and_vertex"](notch)
    path = make_cutout_sketch(notch, face)
    middle = path.Placement.inverse().multVec(flat.CenterOfMass)
    path.addGeometry(Part.Circle(App.Vector(middle.x, middle.y, 0), App.Vector(0, 0, 1), 5))
    path.Label = "Cutout Sketch"
    cutout = make_extruded_cutout(path, (notch, face))
    doc.recompute()
    face, vertex, _ = HELPERS["_face_and_vertex"](cutout)
    hole = make_drill_hole((cutout, face), vertex)
    hole.OffsetAlong = 30.0
    doc.recompute()
    hole.touch()


def bent(doc):
    """An Extend / Cut on a bent piece, whose proxy it reads, and the straight bar of it."""
    path = sketch(doc, *BEND)
    path.Label = "Bend"
    (piece,) = make_profile([(path, [])], **TUBE)
    doc.recompute()
    (wall,) = tubes(doc, line(-100, -200, -100, 200))
    make_extend_cut_profile(piece, (wall, (KINDS["face_towards"](wall, App.Vector(1, 0, 0)),)))
    doc.recompute()
    make_unfolded_bar(piece)


def combined(doc):
    obj = doc.addObject("Part::FeaturePython", "Profile")
    obj.addExtension("Part::AttachExtensionPython")
    Profile(
        obj, 50.0, 50.0, 2.0, 0.0, 0.0, 0.0, 250.0, 8.0, 3.0, False, 1, 1, "Metal", "Square Hollow", "Probe",
        bevels_combined=True, link_sub=(sketch(doc, line(0, 0, 250, 0)), ("Edge1",)),
    )  # fmt: skip
    obj.BevelStartCut = 20.0
    doc.recompute()


BUILDERS = {
    "chain": chain,
    "bent": bent,
    "combined": combined,
    **KINDS["KINDS"],
}


def edit(doc):
    """Make every path and section a quarter longer, and what each kind takes by itself other."""
    for path in [obj for obj in doc.Objects if obj.TypeId == "Sketcher::SketchObject"]:
        move = getattr(path, "moveGeometry", None) or path.movePoint  # FreeCAD 26.3 and 1.1.4.
        if path.Label == "Bend":
            move(0, 1, App.Vector(-50, 0, 0))
        elif all(isinstance(curve, Part.LineSegment) for curve in path.Geometry):
            for index, curve in enumerate(path.Geometry):
                move(index, 1, curve.StartPoint * 1.25)
                move(index, 2, curve.EndPoint * 1.25)
    for prop, value in EDITS.items():
        for obj in [obj for obj in doc.Objects if prop in obj.PropertiesList]:
            setattr(obj, prop, value)
    for bar in [obj for obj in doc.Objects if "DevelopedLength" in obj.PropertiesList]:
        bar.Label = "Renamed bar"
    doc.recompute()


def plain(value):
    """``value`` of a property as text that two documents can be compared by."""
    if isinstance(value, Part.Shape):
        # Without the flags of each subshape: one of them only tells whether it was checked since.
        return re.sub(r"(?m)^[01]{7}$", "", value.exportBrepToString())
    if isinstance(value, App.DocumentObject):
        return value.Name
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    return re.sub(r" at 0x\w+", "", str(value))


def state(doc):
    """All that the objects of ``doc`` hold but their proxies."""
    return {
        obj.Name: {
            "State": obj.State,
            **{
                name: (
                    obj.getTypeIdOfProperty(name),
                    obj.getGroupOfProperty(name),
                    obj.getEditorMode(name),
                    plain(getattr(obj, name, None)),
                )
                for name in obj.PropertiesList
                if name != "Proxy"
            },
        }
        for obj in doc.Objects
    }


def shapes(doc):
    return {obj.Name: plain(obj.Shape) for obj in doc.Objects if "Shape" in obj.PropertiesList}


def with_proxy(doc):
    return [obj for obj in doc.Objects if "Proxy" in obj.PropertiesList]


def lose_proxies(doc):
    """What opening and saving ``doc`` without MaxProFrame leaves."""
    untouched = [obj for obj in doc.Objects if "Touched" not in obj.State]
    for obj in with_proxy(doc):
        obj.Proxy = None
        obj.ViewObject.Proxy = None
    for obj in untouched:
        obj.purgeTouched()


class ProxyRestoreCase(unittest.TestCase):
    maxDiff = 2000

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="mpf_proxy_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.addCleanup(self.close_all)

    @staticmethod
    def close_all():
        for name in App.listDocuments():
            App.closeDocument(name)

    def reopened(self, build):
        """The document ``build`` makes, opened as saved and as saved without MaxProFrame."""
        self.close_all()
        doc = App.newDocument("Built")
        build(doc)
        paths = [os.path.join(self.folder, name) for name in ("intact.FCStd", "damaged.FCStd")]
        doc.saveAs(paths[0])  # FreeCAD 1.1.4 saves no view data in a copy.
        lose_proxies(doc)
        doc.saveAs(paths[1])
        App.closeDocument(doc.Name)
        return [App.openDocument(path) for path in paths]

    def assert_same(self, expected, found):
        self.assertEqual(list(expected), list(found))
        for name, properties in expected.items():
            for prop in {**properties, **found[name]}:
                self.assertEqual(properties.get(prop), found[name].get(prop), f"{name}.{prop}")


class TestRepaired(ProxyRestoreCase):
    def assert_repaired(self, build):
        intact, damaged = self.reopened(build)
        self.assertEqual({None}, {obj.Proxy for obj in with_proxy(damaged)})
        self.assertNotIn(None, [obj.Proxy for obj in with_proxy(intact)])

        repaired, left = restore_proxies(damaged)

        self.assertEqual([obj.Name for obj in with_proxy(intact)], [obj.Name for obj in repaired])
        self.assertEqual([], left)
        for obj in repaired:
            proxy = intact.getObject(obj.Name).Proxy
            self.assertIs(type(proxy), type(obj.Proxy), obj.Name)
            if isinstance(proxy, Profile):
                self.assertEqual(vars(proxy), vars(obj.Proxy), obj.Name)
        self.assert_same(state(intact), state(damaged))
        before = shapes(intact)
        for doc in (intact, damaged):
            edit(doc)
        self.assertEqual({}, {obj.Name: obj.getStatusString() for obj in intact.Objects if not obj.isValid()})
        self.assertEqual([], [name for name, shape in shapes(intact).items() if before[name] == shape])
        self.assert_same(state(intact), state(damaged))
        return {f"{type(obj.Proxy).__module__}:{type(obj.Proxy).__name__}" for obj in repaired}

    def test_every_kind_is_as_never_damaged_and_follows_the_same_edits(self):
        kinds = set()
        for name, build in BUILDERS.items():
            with self.subTest(name):
                kinds |= self.assert_repaired(build)
        self.assertEqual({f"{PACKAGE}.{kind}" for kind in VIEW_PROVIDERS}, kinds)

    def test_what_an_older_version_saved_is_brought_up_to_date_as_on_opening_it(self):
        def older(build):
            def built(doc):
                build(doc)
                for obj in with_proxy(doc):
                    for name in ADDED_LATER.intersection(obj.PropertiesList):
                        obj.removeProperty(name)
                    obj.purgeTouched()

            return built

        for name in ("chain", "folded", "line"):
            with self.subTest(name):
                self.assert_repaired(older(BUILDERS[name]))

    def test_the_bevels_tell_whether_they_are_combined(self):
        for build, expected in ((combined, COMBINED), (KINDS["line"], SEPARATE)):
            damaged = self.reopened(build)[1]
            restore_proxies(damaged)
            found = [vars(obj.Proxy) for obj in damaged.Objects if "ProfileWidth" in obj.PropertiesList]
            self.assertEqual([expected], found)


class TestLeftAlone(ProxyRestoreCase):
    def test_an_intact_document_is_not_changed(self):
        doc = self.reopened(chain)[0]
        before, proxies = state(doc), [obj.Proxy for obj in with_proxy(doc)]
        changes = []

        class Observer:
            def slotChangedObject(self, obj, prop):
                changes.append((obj.Name, prop))

        observer = Observer()
        App.addDocumentObserver(observer)
        try:
            self.assertEqual(([], []), restore_proxies(doc))
        finally:
            App.removeDocumentObserver(observer)

        self.assertEqual([], changes)
        self.assert_same(before, state(doc))
        self.assertTrue(all(a is b.Proxy for a, b in zip(proxies, with_proxy(doc))))

    def test_objects_that_are_not_of_one_kind_are_untouched_and_only_look_alikes_are_named(self):
        def add(doc, name, type_id, *properties):
            obj = doc.addObject(type_id, name)
            for kind, prop, group in properties:
                obj.addProperty(f"App::Property{kind}", prop, group)

        version = ("String", "MaxProFrameVersion", "Profile")
        sizes = [("Float", f"Profile{size}", "Profile") for size in ("Width", "Height", "Length")]
        bevels = [("Float", name, "Profile") for name in ("BevelACutY", "BevelACutX", "BevelBCutY", "BevelBCutX")]
        cutout = [("LinkSub", "baseObject", "Cut"), ("Link", "Sketch", "Cut"), ("Enumeration", "CutType", "Cut")]
        piece = [("LinkGlobal", "Interlock", "Interlock"), ("String", "InterlockRole", "Interlock")]
        local_line = [("LinkSub", f"Vertex{index}", "ParametricLine") for index in (1, 2)]
        body = [("Link", "TrimmedBody", "Trim"), ("LinkSubList", "TrimmingBoundary", "Trim")]
        trim = [*body, ("Enumeration", "TrimmedProfileType", "Trim")]

        def build(doc):
            solid, plain_object = "Part::FeaturePython", "App::FeaturePython"
            add(doc, "Plain", solid)
            add(doc, "PlainApp", plain_object, ("String", "PieceA", "Base"))
            # FrameForge's: the same properties, with its own version.
            add(doc, "FrameForge", solid, ("String", "FrameforgeVersion", "Profile"), *sizes, *bevels)
            # Curves': the same names, in its own group.
            add(doc, "Curves", solid, ("LinkSub", "Vertex1", "Line"), ("LinkSub", "Vertex2", "Line"))
            add(doc, "Unknown", solid, version)
            add(doc, "TwoKinds", solid, version, *sizes, *bevels, *trim)
            add(doc, "NoBevels", solid, version, *sizes)
            add(doc, "NoRole", solid, version, *cutout, *piece)
            add(doc, "OtherType", plain_object, version, *sizes, *bevels)
            # The lines of FrameForge and of MaxProFrame until 1.9.0 are saved the same.
            add(doc, "LocalLine", solid, *local_line)
            for obj in doc.Objects:
                obj.purgeTouched()

        doc = self.reopened(build)[1]
        before = state(doc)

        repaired, left = restore_proxies(doc)

        self.assertEqual([], repaired)
        self.assertEqual(
            ["Unknown", "TwoKinds", "NoBevels", "NoRole", "OtherType", "LocalLine"], [obj.Name for obj in left]
        )
        self.assert_same(before, state(doc))
        self.assertEqual({None}, {obj.Proxy for obj in doc.Objects})

    def test_a_piece_whose_base_is_gone_does_not_keep_the_others_from_their_proxies(self):
        def build(doc):
            chain(doc)
            doc.removeObject(next(obj.Name for obj in doc.Objects if "TrimmedBody" in obj.PropertiesList))
            for obj in doc.Objects:
                obj.purgeTouched()

        intact, damaged = self.reopened(build)
        repaired, left = restore_proxies(damaged)

        self.assertEqual([obj.Name for obj in with_proxy(intact)], [obj.Name for obj in repaired])
        self.assertEqual([], left)
        expected, found = state(intact), state(damaged)
        for properties in (*expected.values(), *found.values()):
            # The view of the trim that lost its body is not restored: its proxy fails before, as on opening it.
            del properties["Visibility"]
        self.assert_same(expected, found)


class TestProjectRepair(ProxyRestoreCase):
    """In the GUI: when it runs, the views and what the user is told (S6-S9)."""

    def setUp(self):
        super().setUp()
        self.told, self.watching = [], []
        self.addCleanup(self.remove_all)
        patcher = patch.object(ProjectRepair, "_tell", staticmethod(self.told.append))
        patcher.start()
        self.addCleanup(patcher.stop)

    def installed(self):
        repair = ProjectRepair()
        repair.install()
        self.watching.append(repair)
        return repair

    def remove_all(self):
        while self.watching:
            self.watching.pop().remove()

    def events(self):
        for _ in range(5):
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)

    def saved(self, build):
        """Paths of the document ``build`` makes, as saved and as saved without MaxProFrame."""
        intact, damaged = self.reopened(build)
        paths = [intact.FileName, damaged.FileName]
        self.close_all()
        return paths

    def test_a_project_open_already_and_one_opened_later_are_repaired(self):
        _, path = self.saved(chain)
        for name in ("open already", "opened later"):
            with self.subTest(name):
                self.told.clear()
                if name == "open already":
                    doc = App.openDocument(path)
                    self.events()
                    self.assertEqual({None}, {obj.Proxy for obj in with_proxy(doc)})
                    self.installed()
                else:
                    self.installed()
                    doc = App.openDocument(path)
                self.events()
                pieces = with_proxy(doc)
                self.assertNotIn(None, [obj.Proxy for obj in pieces])
                self.assertEqual(len(self.told), 1)
                self.assertIn(f"Pieces repaired: {len(pieces)}.", self.told[0])
                self.assertTrue(Gui.getDocument(doc.Name).Modified)
                # Activated again, there is nothing to tell.
                App.setActiveDocument(doc.Name)
                self.events()
                self.assertEqual(len(self.told), 1)
                self.remove_all()
                self.close_all()

    def test_a_document_still_opening_is_left_alone(self):
        doc = App.newDocument("Opening")
        chain(doc)
        lose_proxies(doc)
        opening = Mock(Restoring=True, Objects=doc.Objects)
        with patch.object(App, "listDocuments", return_value={"Opening": opening}):
            ProjectRepair().repair("Opening")
        self.assertEqual({None}, {obj.Proxy for obj in with_proxy(doc)})

    def test_nothing_is_repaired_once_the_workbench_is_left(self):
        _, path = self.saved(chain)
        self.installed()
        self.remove_all()
        doc = App.openDocument(path)
        self.events()
        self.assertEqual({None}, {obj.Proxy for obj in with_proxy(doc)})
        self.assertEqual(self.told, [])

    def test_the_views_are_those_of_the_intact_project(self):
        for name, build in BUILDERS.items():
            with self.subTest(name):
                self.remove_all()
                paths = self.saved(build)
                self.installed()
                intact, damaged = [App.openDocument(path) for path in paths]
                colors = {obj.Name: getattr(obj.ViewObject, "ShapeColor", None) for obj in with_proxy(damaged)}
                self.events()
                for obj in with_proxy(intact):
                    view, found = obj.ViewObject, damaged.getObject(obj.Name).ViewObject
                    self.assertIs(type(view.Proxy), type(found.Proxy), obj.Name)
                    self.assertEqual(view.Visibility, found.Visibility, obj.Name)
                    # That of the file: the user may have changed it.
                    self.assertEqual(colors[obj.Name], getattr(found, "ShapeColor", None), obj.Name)
                    self.assertEqual(
                        [child.Name for child in view.claimChildren()],
                        [child.Name for child in found.claimChildren()],
                        obj.Name,
                    )

    def test_an_intact_project_is_neither_changed_nor_told(self):
        path, _ = self.saved(chain)
        self.installed()
        doc = App.openDocument(path)
        self.events()
        self.assertEqual(self.told, [])
        self.assertFalse(Gui.getDocument(doc.Name).Modified)

    def test_pieces_that_cannot_be_repaired_are_named_once(self):
        def build(doc):
            chain(doc)
            piece = next(obj for obj in doc.Objects if hasattr(obj, "BevelACutX"))
            piece.Label = "Odd piece"
            piece.removeProperty("BevelACutX")

        _, path = self.saved(build)
        self.installed()
        doc = App.openDocument(path)
        self.events()
        App.setActiveDocument(doc.Name)
        self.events()
        self.assertEqual(len(self.told), 1)
        self.assertIn("Not repaired, make them again: Odd piece", self.told[0])


if __name__ == "__main__":
    unittest.main()
