"""Projects saved while MaxProFrame does not load get their pieces back (odd/tasks/restore-lost-proxies.md).

FreeCAD opens such a project with every ``Proxy`` null and saves it so: the properties, shapes and links stay, but
nothing recomputes the pieces. ``restore_proxies`` gives each one the proxy its factory gives it. ``ProjectRepair``
does it in the GUI to the documents open while the workbench is active, and tells the user.
"""

import importlib

import FreeCAD as App

from freecad.maxproframe.interlock import FINGERS_A_ROLE, FINGERS_B_ROLE, SLOTS_ROLE, TABS_ROLE
from freecad.maxproframe.view_restore import PACKAGE

VERSION = "MaxProFrameVersion"
CUTOUT = {"baseObject", "Sketch", "CutType"}
INTERLOCK_PIECE = "InterlockRole"
LINE = "parametric_line:ParametricLine"

# ("module:Class" of the proxy, type of the object, properties every version saves). A drill hole and an Interlock piece
# have those of a cutout too: the kind with more of them is the one.
KINDS = (
    ("profile:Profile", "Part::FeaturePython", {"ProfileWidth", "ProfileHeight", "ProfileLength"}),
    ("trimmed_profile:TrimmedProfile", "Part::FeaturePython", {"TrimmedBody", "TrimmedProfileType"}),
    ("extruded_cutout:ExtrudedCutout", "Part::FeaturePython", CUTOUT),
    ("drill_hole:DrillHole", "Part::FeaturePython", CUTOUT | {"ReferenceVertex", "Diameter"}),
    (INTERLOCK_PIECE, "Part::FeaturePython", CUTOUT | {"Interlock", "InterlockRole"}),
    ("interlock:Interlock", "App::FeaturePython", {"PieceA", "PieceB", "Kind"}),
    ("folded_bar:FoldedBar", "Part::FeaturePython", {"Segments", "Corners", "DevelopedLength"}),
    ("folded_bar:UnfoldedBar", "Part::FeaturePython", {"FoldedBar"}),
    ("folded_corner:FoldedCorner", "App::FeaturePython", {"PieceA", "PieceB", "OuterRadius"}),
    ("profile_pattern:ProfilePattern", "App::FeaturePython", {"Piece", "Edge", "Copies"}),
    (LINE, "Part::FeaturePython", {"Vertex1", "Vertex2"}),
)
# ``InterlockRole`` of an Interlock piece -> its proxy.
PIECES = {
    TABS_ROLE: "tab_interlock:TabPiece",
    SLOTS_ROLE: "tab_interlock:SlotPiece",
    FINGERS_A_ROLE: "miter_finger_interlock:FingerPiece",
    FINGERS_B_ROLE: "miter_finger_interlock:FingerPiece",
}
# ``Profile.bevels_combined`` -> the bevel properties a profile made with it has.
BEVELS = {
    False: {"BevelACutY", "BevelACutX", "BevelBCutY", "BevelBCutX"},
    True: {"BevelStartCut", "BevelStartRotate", "BevelEndCut", "BevelEndRotate"},
}


def _is_line(obj):
    """Whether ``obj`` has the vertices of a Parametric Line, the one kind that saves no version."""
    return "Vertex1" in obj.PropertiesList and obj.getGroupOfProperty("Vertex1") == "ParametricLine"


def _kind(obj):
    """The "module:Class" of the proxy of ``obj``, or None when it does not match exactly one kind."""
    properties = set(obj.PropertiesList)
    found = [(name, needs) for name, type_id, needs in KINDS if obj.TypeId == type_id and needs <= properties]
    found = [name for name, needs in found if not any(needs < more for _, more in found)]
    if len(found) != 1:
        return None
    if found[0] == INTERLOCK_PIECE:
        return PIECES.get(obj.InterlockRole)
    if found[0] == LINE and "Direction" not in properties:
        # With local links, as MaxProFrame saved its lines until 1.9.0 and as FrameForge saves its own.
        if obj.getTypeIdOfProperty("Vertex1") == "App::PropertyLinkSub":
            return None
    return found[0]


def _new_proxy(obj):
    """The proxy the factory of ``obj`` gives it, with its state, or None when they cannot be told."""
    kind = _kind(obj)
    if kind is None:
        return None
    module, name = kind.split(":")
    cls = getattr(importlib.import_module(f"{PACKAGE}.{module}"), name)
    proxy = cls.__new__(cls)  # Its constructor adds the properties again, with their first values.
    if name == "Profile":
        combined = [value for value, bevels in BEVELS.items() if bevels <= set(obj.PropertiesList)]
        if len(combined) != 1:
            return None
        proxy.Type, proxy.bevels_combined = "Profile", combined[0]
    return proxy


def restore_proxies(doc):
    """Give each MaxProFrame object of the open document ``doc`` whose ``Proxy`` was lost its own back.

    Returns (objects repaired, objects that look like MaxProFrame's whose kind or state cannot be told); these, those of
    other addons and those with a proxy are left as they are. Each one repaired is told the document is restored, as on
    opening it, and no object ends more touched than it was. With the GUI, that attaches view providers too
    (``view_restore``).
    """
    lost = [obj for obj in doc.Objects if "Proxy" in obj.PropertiesList and obj.Proxy is None]
    ours = [(obj, _new_proxy(obj)) for obj in lost if VERSION in obj.PropertiesList or _is_line(obj)]
    repaired = [(obj, proxy) for obj, proxy in ours if proxy is not None]
    untouched = [obj for obj in doc.Objects if "Touched" not in obj.State] if repaired else []
    # All of them first: a piece reads the proxies of the pieces it is made from.
    for obj, proxy in repaired:
        obj.Proxy = proxy
    for obj, proxy in repaired:
        if not hasattr(proxy, "onDocumentRestored"):
            continue
        try:
            proxy.onDocumentRestored(obj)
        except Exception as error:
            # As when FreeCAD opens a document: the next recompute reports what is wrong with the object.
            App.Console.PrintLog(f"MaxProFrame: {obj.Label} was not brought up to date: {error}\n")
    for obj in untouched:
        if "Touched" in obj.State:
            obj.purgeTouched()
    return [obj for obj, _ in repaired], [obj for obj, proxy in ours if proxy is None]


translate = App.Qt.translate


def _message(label, repaired, left):
    lines = [translate("MaxProFrame", "{}: this project was saved while MaxProFrame was not loaded.").format(label)]
    if repaired:
        lines.append(
            translate("MaxProFrame", "Pieces repaired: {}. Save the project to keep the repair.").format(len(repaired))
        )
    if left:
        names = ", ".join(obj.Label for obj in left)
        lines.append(translate("MaxProFrame", "Not repaired, make them again: {}").format(names))
    return "\n".join(lines)


class ProjectRepair:
    """Repairs the documents open while it is installed: those open already and each one opened later. The workbench
    installs it while it is active: MaxProFrame leaves no observer when it is not used (FreeCAD/Addons#220)."""

    def __init__(self):
        self._told = set()  # Names of the documents whose pieces not repaired were told.

    def install(self):
        App.addDocumentObserver(self)
        for name in App.listDocuments():
            self._later(name)

    def remove(self):
        App.removeDocumentObserver(self)

    def slotActivateDocument(self, doc):
        # FreeCAD activates a document it opens once its objects are there.
        self._later(doc.Name)

    def slotDeletedDocument(self, doc):
        self._told.discard(doc.Name)

    def _later(self, name):
        """Repair the document ``name`` once FreeCAD is done with what it is doing, opening it above all."""
        from PySide import QtCore

        QtCore.QTimer.singleShot(0, lambda: self.repair(name))

    def repair(self, name):
        doc = App.listDocuments().get(name)
        if doc is None or doc.Restoring:
            # Still opening, its colors not read yet: FreeCAD handles events meanwhile. It is activated again at the end.
            return
        colors = {obj.Name: obj.ViewObject.ShapeColor for obj in doc.Objects if hasattr(obj.ViewObject, "ShapeColor")}
        repaired, left = restore_proxies(doc)
        for obj in repaired:
            view = obj.ViewObject
            # FreeCAD does not attach a view provider given to an open document: no children nor panels without it.
            if hasattr(view.Proxy, "attach"):
                view.Proxy.attach(view)
            if obj.Name in colors:
                view.ShapeColor = colors[obj.Name]
        if repaired or (left and name not in self._told):
            self._told.add(name)
            self._tell(_message(doc.Label, repaired, left))

    @staticmethod
    def _tell(text):
        import FreeCADGui as Gui
        from PySide import QtCore, QtWidgets

        App.Console.PrintWarning(f"{text}\n")
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Warning, "MaxProFrame", text, parent=Gui.getMainWindow())
        box.setObjectName("MaxProFrameProjectRepaired")
        box.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        box.open()
