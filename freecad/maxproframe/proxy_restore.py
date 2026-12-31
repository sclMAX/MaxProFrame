"""Projects saved while MaxProFrame does not load get their pieces back (odd/tasks/restore-lost-proxies.md).

FreeCAD opens such a project with every ``Proxy`` null and saves it so: the properties, shapes and links stay, but
nothing recomputes the pieces. ``restore_proxies`` gives each one the proxy its factory gives it. ``ProjectRepair``
does it in the GUI to the documents open while the workbench is active, and tells the user.
"""

import importlib

import FreeCAD as App

from freecad.maxproframe.interlock import FINGERS_A_ROLE, FINGERS_B_ROLE, SLOTS_ROLE, TABS_ROLE
from freecad.maxproframe.view_restore import PACKAGE, restore_view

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


def _lost(doc):
    """The objects of ``doc`` that look like MaxProFrame's and whose ``Proxy`` was lost."""
    lost = [obj for obj in doc.Objects if "Proxy" in obj.PropertiesList and obj.Proxy is None]
    ours = any(VERSION in obj.PropertiesList for obj in lost)
    # The lines of FrameForge look like those of MaxProFrame: alone, one that cannot be told is taken for FrameForge's.
    return [obj for obj in lost if VERSION in obj.PropertiesList or (_is_line(obj) and (ours or _kind(obj)))]


def restore_proxies(doc):
    """Give each MaxProFrame object of the open document ``doc`` whose ``Proxy`` was lost its own back.

    Returns (objects repaired, objects that look like MaxProFrame's whose kind or state cannot be told); these, those of
    other addons and those with a proxy are left as they are. Each one repaired is told the document is restored, as on
    opening it, and no object ends more touched than it was. With the GUI, that attaches view providers too
    (``view_restore``).
    """
    ours = [(obj, _new_proxy(obj)) for obj in _lost(doc)]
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
            App.Console.PrintWarning(f"MaxProFrame: {obj.Label} was not brought up to date: {error}\n")
    for obj in untouched:
        if "Touched" in obj.State:
            obj.purgeTouched()
    return [obj for obj, _ in repaired], [obj for obj, proxy in ours if proxy is None]


translate = App.Qt.translate


# Milliseconds until a document that could not be repaired yet is tried again.
RETRY = 500
# The names the message box shows at most: the Report view has them all.
MAX_NAMES = 10


def _message(label, repaired, left, limit=None):
    """What the user is told of the document ``label``, with ``limit`` names at most when given."""
    lines = [translate("MaxProFrame", "{}: this project was saved while MaxProFrame was not loaded.").format(label)]
    if repaired:
        lines.append(
            translate(
                "MaxProFrame", "Pieces repaired: {}. Recompute the project, check it and save it to keep the repair."
            ).format(len(repaired))
        )
    if left:
        names = ", ".join(obj.Label for obj in left[:limit])
        if len(left[:limit]) < len(left):
            names += " …"
        lines.append(translate("MaxProFrame", "Not repaired, make them again: {}").format(names))
    return "\n".join(lines)


def _has_view_provider(obj):
    # FreeCAD gives a number to the views it opens without one.
    return not isinstance(getattr(obj.ViewObject, "Proxy", None), (int, type(None)))


def _restore_views(repaired, bare, looks):
    """Give each of ``repaired`` its view provider, attached if it was in ``bare``, and its look of ``looks``."""
    # Those that no onDocumentRestored gave theirs: a corner without its bar, a trim without its body.
    restore_view(*repaired)
    for obj in repaired:
        view = obj.ViewObject
        try:
            if obj in bare and hasattr(view.Proxy, "attach"):
                # FreeCAD does not attach a view provider given to an open document: no children nor panels without it.
                view.Proxy.attach(view)
                if not view.DisplayMode and view.listDisplayModes():
                    # Nor lists the display modes attach adds, all a pattern has: without one it counts as hidden.
                    view.DisplayMode = view.listDisplayModes()
            if obj.Name in looks:
                view.ShapeAppearance = looks[obj.Name]
        except Exception as error:
            App.Console.PrintError(f"MaxProFrame: the view of {obj.Label} was not restored: {error}\n")


class ProjectRepair:
    """Repairs the documents open while it is installed: those open already and each one opened later. The workbench
    installs it while it is active: MaxProFrame leaves no observer when it is not used (FreeCAD/Addons#220)."""

    def __init__(self):
        self._installed = False
        self._waiting = set()  # Names of the documents a timer will look at.
        self._told = {}  # Name -> document whose pieces not repaired were told.

    def install(self):
        if not self._installed:
            App.addDocumentObserver(self)
            self._installed = True
        for name in App.listDocuments():
            self._later(name)

    def remove(self):
        if self._installed:
            App.removeDocumentObserver(self)
            self._installed = False

    def slotCreatedDocument(self, doc):
        # One opened for the links of another is never activated.
        self._later(doc.Name)

    def slotActivateDocument(self, doc):
        # FreeCAD activates a document it opens once its objects are there.
        self._later(doc.Name)

    def slotAbortTransaction(self, doc):
        # It takes the repair back when its command was open unseen: FreeCAD 26.3 hides it while another document is active.
        self._later(doc.Name)

    slotUndoDocument = slotAbortTransaction

    def _later(self, name, delay=0):
        """Look at the document ``name`` once FreeCAD is done with what it is doing, opening it above all."""
        from PySide import QtCore

        if name not in self._waiting:
            self._waiting.add(name)
            QtCore.QTimer.singleShot(delay, lambda: self._look(name))

    def _look(self, name):
        self._waiting.discard(name)
        if self._installed:
            self.repair(name)

    @staticmethod
    def _busy(doc):
        """Whether ``doc`` is still opening, or a command is open whose Cancel or Undo would take the repair back."""
        import FreeCADGui as Gui

        return doc.Restoring or doc.HasPendingTransaction or App.getActiveTransaction() or Gui.Control.activeDialog()

    def repair(self, name):
        doc = App.listDocuments().get(name)
        if doc is None or not (doc.Restoring or _lost(doc)):
            return
        if self._busy(doc):
            # Tried again on a timer: FreeCAD tells no observer that a panel, or a transaction without changes, ended.
            self._later(name, RETRY)
            return
        views = {obj.Name: obj.ViewObject for obj in doc.Objects}
        looks = {name: view.ShapeAppearance for name, view in views.items() if hasattr(view, "ShapeAppearance")}
        bare = [obj for obj in doc.Objects if not _has_view_provider(obj)]
        repaired, left = restore_proxies(doc)
        _restore_views(repaired, bare, looks)
        for obj in repaired:
            # What it is made from may have changed while it was dead: nothing in the file tells.
            obj.touch()
        if repaired or (left and self._told.get(name) is not doc):
            self._told[name] = doc
            App.Console.PrintWarning(f"{_message(doc.Label, repaired, left)}\n")
            self._tell(_message(doc.Label, repaired, left, MAX_NAMES))

    @staticmethod
    def _tell(text):
        import FreeCADGui as Gui
        from PySide import QtCore, QtWidgets

        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Warning, "MaxProFrame", text, parent=Gui.getMainWindow())
        box.setObjectName("MaxProFrameProjectRepaired")
        box.setTextFormat(QtCore.Qt.PlainText)  # Labels may hold markup.
        box.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        box.open()


# The one the workbench installs and removes: it remembers what it told while another workbench is active.
project_repair = ProjectRepair()
