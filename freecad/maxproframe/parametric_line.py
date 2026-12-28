# Parametric line
# Initial author : Christophe Grellier (Chris_G)
# LGPL 2.
# Parametric line between two vertexes, or from a vertex along a direction with a length.
# Select 2 vertexes in the 3D View and activate the tool, or activate it and click vertexes in its panel.

import math
import os

import FreeCAD as App
import Part

if App.GuiUp:
    import FreeCADGui as Gui

from freecad.maxproframe._utils import check_choice, check_subelement, resolve_object
from freecad.maxproframe.ff_tools import ICONPATH, QT_TRANSLATE_NOOP, add_command, translate
from freecad.maxproframe.view_restore import restore_view

TOOL_ICON = os.path.join(ICONPATH, "line.svg")

# Global links: a Part receiving the line must not drag the profiles it measures (local links are pulled along).
LINK_TYPE = "App::PropertyLinkSubGlobal"
VERTEX_PROPERTIES = (("Vertex1", "First Vertex"), ("Vertex2", "Second Vertex"))
# Direction "Vertex2" joins the two vertices; the others run from Vertex1 along a global axis, CustomDirection,
# or Angle in Plane.
AXES = {
    "+X": App.Vector(1, 0, 0),
    "-X": App.Vector(-1, 0, 0),
    "+Y": App.Vector(0, 1, 0),
    "-Y": App.Vector(0, -1, 0),
    "+Z": App.Vector(0, 0, 1),
    "-Z": App.Vector(0, 0, -1),
}
# Angle runs in a global plane, counterclockwise from its first axis toward its second.
PLANES = {
    "XY": (App.Vector(1, 0, 0), App.Vector(0, 1, 0)),
    "XZ": (App.Vector(1, 0, 0), App.Vector(0, 0, 1)),
    "YZ": (App.Vector(0, 1, 0), App.Vector(0, 0, 1)),
}
# New directions go last: a saved line keeps the index of its direction.
DIRECTIONS = ["Vertex2", *AXES, "Custom", "Angle"]
DEFAULT_LENGTH = 100.0


def _add_vertex_properties(obj):
    for name, doc in VERTEX_PROPERTIES:
        obj.addProperty(LINK_TYPE, name, "ParametricLine", doc)


def _add_direction_properties(obj):
    """Direction, CustomDirection, Plane, Angle and Length; a line without them (earlier versions) joins its vertices."""
    if "Direction" not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyEnumeration",
            "Direction",
            "ParametricLine",
            "Vertex2 joins the two vertices; an axis, Custom or Angle runs from the first vertex, Length long",
        )
        obj.Direction = DIRECTIONS
    elif obj.getEnumerationsOfProperty("Direction") != DIRECTIONS:
        # A line of an earlier version gets the new directions and keeps its own.
        direction = obj.Direction
        obj.Direction = DIRECTIONS
        obj.Direction = direction
    if "CustomDirection" not in obj.PropertiesList:
        obj.addProperty("App::PropertyVector", "CustomDirection", "ParametricLine", "Global direction when Custom")
        obj.CustomDirection = App.Vector(0, 0, -1)
    if "Plane" not in obj.PropertiesList:
        obj.addProperty("App::PropertyEnumeration", "Plane", "ParametricLine", "Global plane of the Angle")
        obj.Plane = list(PLANES)
    if "Angle" not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyAngle",
            "Angle",
            "ParametricLine",
            "Angle in Plane, counterclockwise from its first axis (XY: from X, XZ: from X, YZ: from Y)",
        )
    if "Length" not in obj.PropertiesList:
        obj.addProperty("App::PropertyLength", "Length", "ParametricLine", "Length of a line along a direction")
        obj.Length = DEFAULT_LENGTH


def _migrate_local_links(obj):
    """Lines saved with local links keep their vertices under global links."""
    for name, doc in VERTEX_PROPERTIES:
        if name in obj.PropertiesList and obj.getTypeIdOfProperty(name) == LINK_TYPE:
            continue
        value = obj.getPropertyByName(name) if name in obj.PropertiesList else None
        if name in obj.PropertiesList:
            # Unlinked first: a property removed while linking leaves the vertex object listing obj twice, and
            # deleting obj then crashes FreeCAD.
            setattr(obj, name, None)
            obj.removeProperty(name)
        obj.addProperty(LINK_TYPE, name, "ParametricLine", doc)
        if value:
            setattr(obj, name, value)


def _group_placement(obj):
    """Global placement of the coordinate system obj's shape is expressed in."""
    parent = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
    return parent.getGlobalPlacement() if parent is not None else App.Placement()


def _direction(obj):
    """Global unit vector of a line along a direction, or None when it has none (zero custom vector)."""
    if obj.Direction == "Angle":
        return angle_direction(obj.Plane, obj.Angle.Value)
    vector = App.Vector(obj.CustomDirection) if obj.Direction == "Custom" else App.Vector(AXES[obj.Direction])
    if vector.Length < 1e-9:
        return None
    return vector.normalize()


def angle_direction(plane, angle):
    """Global unit vector at ``angle`` degrees in the global ``plane``, counterclockwise from its first axis."""
    first, second = PLANES[plane]
    radians = math.radians(angle)
    return first * math.cos(radians) + second * math.sin(radians)


def _global_vertex(link):
    """Global point of a (object, ["VertexN"]) link, or None when it is broken."""
    if not link:
        return None
    source, subs = link
    sub = subs[0] if subs else ""
    shape = getattr(source, "Shape", None)
    if not sub.startswith("Vertex") or not sub[6:].isdigit() or shape is None:
        return None
    index = int(sub[6:])
    if not 1 <= index <= len(shape.Vertexes):
        return None
    return _group_placement(source).multVec(shape.Vertexes[index - 1].Point)


class ParametricLine:
    """Creates a parametric line between two vertexes"""

    def __init__(self, obj):
        """Add the properties"""
        _add_vertex_properties(obj)
        _add_direction_properties(obj)
        obj.Proxy = self

    def onDocumentRestored(self, obj):
        _migrate_local_links(obj)
        _add_direction_properties(obj)
        restore_view(obj)

    def execute(self, obj):
        p1 = _global_vertex(obj.Vertex1)
        if obj.Direction == "Vertex2":
            p2 = _global_vertex(obj.Vertex2)
        else:
            direction = _direction(obj)
            # An invalid line draws nothing rather than the line it was before.
            if direction is None:
                App.Console.PrintError("{}: the custom direction is a zero vector.\n".format(obj.Label))
                obj.Shape = Part.Shape()
                return
            if obj.Length.Value <= 0:
                App.Console.PrintError("{}: the length must be greater than zero.\n".format(obj.Label))
                obj.Shape = Part.Shape()
                return
            p2 = p1 + direction * obj.Length.Value if p1 is not None else None
        if p1 is not None and p2 is not None:
            # Drawn in the coordinates of the group holding the line.
            to_local = _group_placement(obj).inverse()
            ls = Part.LineSegment(to_local.multVec(p1), to_local.multVec(p2))
            obj.Shape = ls.toShape()
        else:
            App.Console.PrintError("{} broken !\n".format(obj.Label))


def _vertex(vertex, doc):
    """(object, "VertexN") of the reference ``vertex``, its object given or named in ``doc``; ValueError otherwise.

    The vertex is "VertexN" or, as a line's own Vertex1 and Vertex2 read back, a list or tuple of that one name. The
    vertex of an object not computed yet (a Box just added) is left to the recompute of the line.
    """
    source, sub = vertex
    if isinstance(sub, (list, tuple)):
        if len(sub) != 1:
            raise ValueError(f"Expected one vertex name, such as 'Vertex1' or ['Vertex1'], got {list(sub)!r}")
        (sub,) = sub
    source = resolve_object(source, doc)
    if not Part.getShape(source).isNull():
        check_subelement(source, sub, "Vertex")
    return source, sub


def make_line_from_vertex(
    vertex: "tuple[App.DocumentObject | str, str | list[str]]",
    direction: str,
    length: float,
    custom: "App.Vector | None" = None,
    recompute: bool = True,
    plane: "str | None" = None,
    angle: "float | None" = None,
    *,
    doc: "App.Document | None" = None,
) -> "App.DocumentObject":
    """A parametric line in ``doc`` (by default the active document) from ``vertex``, ``length`` mm long.

    ``vertex``: (object or its Name, "VertexN" or ["VertexN"]). ``direction``: an axis of AXES ("+X" ... "-Z"),
    "Custom" along the ``custom`` vector (global), or "Angle": ``angle`` degrees counterclockwise in the global
    ``plane`` ("XY", "XZ" or "YZ") from its first axis. ``recompute``: recompute ``doc`` once made. ValueError, before
    anything is made, for an unknown direction or plane, or a vertex that is not one. No transaction.
    """
    doc = doc if doc is not None else App.ActiveDocument
    vertex = _vertex(vertex, doc)
    check_choice(direction, [*AXES, "Custom", "Angle"], "direction")
    if plane is not None:
        check_choice(plane, list(PLANES), "plane")
    obj = doc.addObject("Part::FeaturePython", "ParametricLine")
    ParametricLine(obj)
    if App.GuiUp:
        ParametricLineViewProvider(obj.ViewObject)
    obj.Vertex1 = vertex
    obj.Direction = direction
    if custom is not None:
        obj.CustomDirection = custom
    if plane is not None:
        obj.Plane = plane
    if angle is not None:
        obj.Angle = angle
    obj.Length = length
    if recompute:
        doc.recompute()
    return obj


def make_line_between_vertices(
    vertex1: "tuple[App.DocumentObject | str, str | list[str]]",
    vertex2: "tuple[App.DocumentObject | str, str | list[str]]",
    *,
    doc: "App.Document | None" = None,
) -> "App.DocumentObject":
    """A parametric line in ``doc`` (by default the active document) joining two vertices, then ``doc`` recomputed.

    Each vertex: (object or its Name, "VertexN" or ["VertexN"], the form a line's Vertex1 reads back); the line
    follows them when they move. ValueError, before anything is made, for a vertex that is not one. No transaction.
    """
    doc = doc if doc is not None else App.ActiveDocument
    vertex1, vertex2 = _vertex(vertex1, doc), _vertex(vertex2, doc)
    obj = doc.addObject("Part::FeaturePython", "ParametricLine")
    ParametricLine(obj)
    if App.GuiUp:
        ParametricLineViewProvider(obj.ViewObject)
    obj.Vertex1 = vertex1
    obj.Vertex2 = vertex2
    doc.recompute()
    return obj


class ParametricLineViewProvider:
    def __init__(self, vobj):
        vobj.Proxy = self

    def getIcon(self):
        return TOOL_ICON

    def attach(self, vobj):
        self.Object = vobj.Object

    def __getstate__(self):
        return {"name": self.Object.Name}

    def __setstate__(self, state):
        self.Object = App.ActiveDocument.getObject(state["name"])
        return None

    def setEdit(self, vobj, mode):
        """Double-click on a line drawn from a vertex: its panel. A line joining two vertices has none."""
        if mode != 0 or getattr(vobj.Object, "Direction", "Vertex2") == "Vertex2":
            return None
        if _task_dialog_open():
            return False
        from freecad.maxproframe import parametric_line_panel

        parametric_line_panel.show_panel(parametric_line_panel.ParametricLineTaskPanel(edited=vobj.Object))
        return True

    def unsetEdit(self, vobj, mode):
        if mode != 0 or getattr(vobj.Object, "Direction", "Vertex2") == "Vertex2":
            return None
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()
        return True


def _selected_vertices():
    """(object, "VertexN") of each vertex selected in the 3D view."""
    verts = []
    for selobj in Gui.Selection.getSelectionEx():
        if selobj.HasSubObjects:
            for shape, name in zip(selobj.SubObjects, selobj.SubElementNames):
                if isinstance(shape, Part.Vertex):
                    verts.append((selobj.Object, name))
    return verts


def _task_dialog_open():
    """Whether another task dialog is open: no line is made and no transaction opened then."""
    if not Gui.Control.activeDialog():
        return False
    App.Console.PrintWarning(
        translate("MaxProFrame", "Close the open task panel before creating or editing a parametric line.") + "\n"
    )
    return True


def _same_sketch(verts):
    """Whether every vertex is of one sketch: corners of a frame sketch get lines along a direction."""
    first = verts[0][0]
    return first.isDerivedFrom("Sketcher::SketchObject") and all(obj is first for obj, _ in verts)


class CreateParametricLineCommand:
    """Creates a parametric line between two vertexes"""

    def make_parametric_line(self, source):
        make_line_between_vertices(source[0], source[1], doc=App.ActiveDocument)

    def Activated(self):
        if _task_dialog_open():
            return
        verts = _selected_vertices()
        if len(verts) == 2 and not _same_sketch(verts):
            self.make_parametric_line(verts)
        else:
            # Any other vertices, or none: the panel, where clicks add and remove lines.
            from freecad.maxproframe import parametric_line_panel

            parametric_line_panel.show_panel(parametric_line_panel.ParametricLineTaskPanel(verts))

    def IsActive(self):
        return App.ActiveDocument is not None

    def GetResources(self):
        return {
            "Pixmap": TOOL_ICON,
            "CmdType": "AlterDoc",
            "MenuText": QT_TRANSLATE_NOOP("MaxProFrame_ParametricLine", "Create a Parametric Line"),
            "Accel": "M, L",
            "ToolTip": QT_TRANSLATE_NOOP(
                "MaxProFrame_ParametricLine",
                "Create a parametric line between two vertices, or from vertices along a direction.<br><br>"
                "Select two vertices to join them at once. Otherwise the panel opens with a line from each "
                "selected vertex (two of the same sketch included): click a vertex to add a line from it along "
                "a global axis, an angle in a global plane or a custom vector, with a length, and click it again "
                "to remove the line.<br><br>To draw by dragging, click the XY, XZ or YZ square at the start of the "
                "last line (or press P to cycle the planes), move the mouse and click. Shift snaps the length to "
                "1 mm; Esc or a right click cancels the drag.",
            ),
        }


add_command("MaxProFrame_ParametricLine", CreateParametricLineCommand())
