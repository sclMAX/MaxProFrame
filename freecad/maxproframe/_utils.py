# -*- coding: utf-8 -*-

__title__ = "Curves workbench utilities"
__author__ = "Christophe Grellier (Chris_G)"
__license__ = "LGPL 2.1"
__doc__ = "Curves workbench utilities common to all tools."

import difflib
import math
import re
from numbers import Number

import FreeCAD
import Part

from freecad.maxproframe.ff_tools import translate

# The K-factor of a bend as long as the axis through the centroid of its section: the length it is drawn with.
NOMINAL_K = 0.5


def getRootObject(obj):
    if obj.isDerivedFrom("PartDesign::Feature"):
        body = obj.getParentGeoFeatureGroup()
        if body:
            return body

    return obj


def is_fusion(obj):
    if obj.TypeId == "Part::MultiFuse":
        shape = obj.Shape
        if shape is not None and (shape.ShapeType == "Compound" or shape.isValid() and len(shape.Faces) > 0):
            return True
    return False


def is_part(obj):
    return obj.TypeId == "App::Part"


def is_group(obj):
    return obj.TypeId == "App::DocumentObjectGroup"


def is_profile(obj):
    if obj.TypeId == "Part::FeaturePython":
        if hasattr(obj, "ProfileWidth") and hasattr(obj, "ProfileHeight") and hasattr(obj, "ProfileLength"):
            return True
    return False


def is_trimmedbody(obj):
    if obj.TypeId == "Part::FeaturePython":
        if hasattr(obj, "TrimmedBody"):
            return True
    return False


def is_extrudedcutout(obj):
    if obj.TypeId == "Part::FeaturePython":
        if hasattr(obj, "baseObject"):
            return True
    return False


def is_tab_piece(obj):
    """The piece of a Tabs Interlock that fuses its tabs on the crossbar (``tab_interlock``): a cutout-like piece."""
    return is_extrudedcutout(obj) and getattr(obj, "InterlockRole", None) == "Tabs"


def is_finger_piece(obj):
    """The piece of a tube at an End Miter corner with the fingers of its Interlock (``miter_finger_interlock``): a
    cutout-like piece."""
    return is_extrudedcutout(obj) and getattr(obj, "InterlockRole", None) in ("FingersA", "FingersB")


def sets_its_length(obj):
    """Whether the piece ``obj`` keeps a Length of its own, past the shape it is made from: the tabs of a Tabs
    Interlock, the fingers at an End Miter corner, which may reach past the end of their tube."""
    return is_tab_piece(obj) or is_finger_piece(obj)


def is_link(obj):
    return obj.TypeId == "App::Link" and hasattr(obj, "AttachmentOffset")


def is_straight_edge(element):
    """A straight edge with two ends: the only path a Profile's straight extrusion follows."""
    return isinstance(element, Part.Edge) and isinstance(element.Curve, Part.Line) and len(element.Vertexes) == 2


def bend_k_factor(profile):
    """The K-factor of the bends of ``profile``: NOMINAL_K for one saved before it, until its document is open."""
    return getattr(profile, "BendKFactor", NOMINAL_K)


def is_circular_arc(element):
    """An arc of a circle with two ends (not a whole circle): the path of a bent Profile."""
    return isinstance(element, Part.Edge) and isinstance(element.Curve, Part.Circle) and len(element.Vertexes) == 2


def is_profile_path(element):
    """An edge a Profile follows: straight, or an open circular arc it is bent along."""
    return is_straight_edge(element) or is_circular_arc(element)


def is_foldedbar(obj):
    """A Folded Bar: tubes joined by folded corners, one piece of its developed length."""
    return obj.TypeId == "Part::FeaturePython" and hasattr(obj, "Segments") and hasattr(obj, "DevelopedLength")


def is_unfoldedbar(obj):
    """An Unfolded Bar: the straight bar of a Folded Bar or of a bent piece, the same piece."""
    return obj.TypeId == "Part::FeaturePython" and hasattr(obj, "FoldedBar")


def piece_stack(obj):
    """``obj`` and what it is made from, down to its profile: the trims and cutouts under it."""
    seen = set()
    while obj is not None and obj.Name not in seen:
        seen.add(obj.Name)
        yield obj
        if is_trimmedbody(obj):
            obj = obj.TrimmedBody
        elif is_extrudedcutout(obj) and obj.baseObject:
            obj = obj.baseObject[0]
        else:
            obj = None


def folded_into_bar(obj):
    """Whether ``obj`` is a segment of a Folded Bar or a piece under one: the bar counts it."""
    return any(
        is_foldedbar(parent) and any(obj in piece_stack(segment) for segment in parent.Segments)
        for parent in getattr(obj, "InListRecursive", ())
    )


def is_part_or_part_design(obj):
    return obj.TypeId.startswith(("Part::", "PartDesign::"))


def is_profile_pattern(obj):
    """A Profile Pattern: the object repeating a piece as Links."""
    return obj.TypeId == "App::FeaturePython" and "Piece" in obj.PropertiesList and "Copies" in obj.PropertiesList


def is_pattern_link(obj):
    """A copy a Profile Pattern made of its piece: a Link it keeps in its Copies, counted as that piece."""
    return obj.TypeId == "App::Link" and any(
        is_profile_pattern(parent) and obj.Name in (copy.Name for copy in parent.Copies) for parent in obj.InList
    )


def get_profiles_and_links_from_object(profiles, links, obj):
    if is_fusion(obj):
        for child in obj.Shapes:
            get_profiles_and_links_from_object(profiles, links, child)

    elif is_group(obj):
        for child in obj.Group:
            get_profiles_and_links_from_object(profiles, links, child)

    elif is_part(obj):
        for child in obj.Group:
            # TODO: Fix this ugly way to find children
            # I didn't find another way when into a Part
            # It makes it mandatory to have visible object when generating BOM
            if child.getParentGroup() in (obj, None) and child.Visibility:
                get_profiles_and_links_from_object(profiles, links, child)

    elif is_unfoldedbar(obj) or folded_into_bar(obj):
        # The straight bar is the piece it is made from, and the pieces folded into a bar are that bar.
        pass

    elif is_profile(obj) or is_trimmedbody(obj) or is_extrudedcutout(obj) or is_pattern_link(obj) or is_foldedbar(obj):
        # A Profile Pattern copy is one more piece of what it copies, not a link of its own.
        profiles.append(obj)

    elif is_link(obj):
        links.append(obj)


def get_profiles_and_links_from_document(*, doc: "FreeCAD.Document | None" = None) -> "tuple[list, list]":
    """(profiles, Profile Pattern copies and Folded Bars, other links) of ``doc``, by default the active document.

    The profiles folded into a bar are left out: the bar is the piece.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument
    copies = [o for o in doc.Objects if is_pattern_link(o)]
    names = {o.Name for o in copies}
    bars = [o for o in doc.Objects if is_foldedbar(o)]
    return (
        [o for o in doc.Objects if is_profile(o) and not (bars and folded_into_bar(o))] + copies + bars,
        [o for o in doc.Objects if is_link(o) and o.Name not in names],
    )


def recompute_frame_objects(*, doc: "FreeCAD.Document | None" = None) -> list:
    """Recompute the profiles, trims and cutouts of ``doc`` (by default the active document), each after the frame
    objects it is made from, as Recompute MaxProFrame objects does; the rest of the document is left as it is.

    Returns the objects in the order they were recomputed, each once. Each recompute is reported on the console.
    No transaction.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument
    recomputed, seen = [], set()

    def recursive_recompute(objs):
        for obj in objs:
            if obj.Name in seen:
                continue
            seen.add(obj.Name)
            if is_profile(obj) or is_trimmedbody(obj) or is_extrudedcutout(obj):
                recursive_recompute(obj.OutList)
                FreeCAD.Console.PrintMessage(f"{obj.Label} ...")
                obj.recompute()
                recomputed.append(obj)
                FreeCAD.Console.PrintMessage("ok\n")

    recursive_recompute(doc.Objects)
    return recomputed


# TODO move this code into TrimmedProfile ?
def get_profile_from_trimmedbody(obj):
    if is_trimmedbody(obj):
        return get_profile_from_trimmedbody(obj.TrimmedBody)
    elif is_extrudedcutout(obj):
        return get_profile_from_extrudedcutout(obj)
    else:
        return obj


def hide(obj):
    """Hide ``obj``, a piece another one made from it replaces or the sketch of a cutout: in the 3D view, or without
    the GUI (freecadcmd) in the ``Visibility`` saved with the document, so it opens hidden in the GUI as well.

    Only when shown: even a write of the same value marks the GUI document modified, and view providers hide their
    children each time the tree lists them, also right after a document is opened."""
    view = getattr(obj, "ViewObject", None)
    target = view if view is not None else obj
    if target.Visibility:
        target.Visibility = False


# TODO move this code into TrimmedProfile ?
def get_childrens_from_trimmedbody(obj):
    yield obj
    if is_trimmedbody(obj):
        yield from get_childrens_from_trimmedbody(obj.TrimmedBody)


# TODO move this code into ExtrudedCutOut ?
def get_profile_from_extrudedcutout(obj):
    if is_extrudedcutout(obj):
        bo = obj.baseObject[0]
        if is_profile(bo):
            return bo
        elif is_trimmedbody(bo):
            return get_profile_from_trimmedbody(bo)
        elif is_extrudedcutout(bo):
            return get_profile_from_extrudedcutout(bo)
        else:
            return None

    else:
        raise Exception("Not an extruded cutout")


# TODO move this code into ExtrudedCutOut ?
def get_childrens_from_extrudedcutout(obj):
    yield obj
    if is_trimmedbody(obj):
        yield from get_childrens_from_trimmedbody(obj.TrimmedBody)
    elif is_extrudedcutout(obj):
        yield from get_childrens_from_extrudedcutout(obj.baseObject[0])


# TODO move this code into ExtrudedCutOut ?
def get_trimmedprofile_from_extrudedcutout(obj):
    if is_extrudedcutout(obj):
        bo = obj.baseObject[0]
        if is_trimmedbody(bo):
            return bo
        elif is_extrudedcutout(bo):
            return get_trimmedprofile_from_extrudedcutout(bo)
        else:
            return None
    else:
        raise Exception("Not an extruded cutout")


# TODO move this code into TrimmedProfile ?
def readable_trimmed_cutting_angles(prof, trim):
    """(CuttingAngleA, CuttingAngleB) of a piece of the profile ``prof`` cut by ``trim`` and the trims under it.

    Each trim cut is on the end describe() puts it (``describe.trim_angles_by_end``), not in the order of the
    trimming boundaries; an end without a cut shows its own bevel. ``trim`` None: the bevels of ``prof`` only.
    """
    # describe imports this module.
    from freecad.maxproframe.describe import trim_angles_by_end

    bevels = [getattr(prof, f"Bevel{end}Cut{axis}", "N/A") for end in "AB" for axis in "YX"]
    a_cuts, b_cuts = trim_angles_by_end(trim) if trim else ((), ())
    if not (a_cuts or b_cuts) or len(a_cuts) > 1 or len(b_cuts) > 1:
        return get_readable_cutting_angles(*bevels, *a_cuts, *b_cuts)
    return _end_angle(a_cuts, *bevels[:2]), _end_angle(b_cuts, *bevels[2:])


def _end_angle(cuts, y, x):
    """Readable angle of one end: its single trim cut (``cuts``), else its bevel of ``y`` and ``x`` degrees."""
    # A trim cut replaces the bevel of its end.
    if cuts:
        return f"@ {cuts[0]:.1f}" if isinstance(cuts[0], float) else f"@ {cuts[0]}"
    if "N/A" in (y, x):
        return "N/A"
    if y == 0 or x == 0:
        return f"{abs(y + x):.1f}"
    return f"{y:.1f} / {x:.1f}"


def normalize_anchor(val):
    """Normalize anchor to int 0–2. Accepts bool (legacy: True→1, False→0) or int; e.g. from custom macros."""
    if isinstance(val, bool):
        return 1 if val else 0
    return max(0, min(2, int(val)))


# A straight edge whose direction is this far (sine of the angle) from the axis still runs along it.
PARALLEL_TOLERANCE = 1e-6
# Straight edges whose lines are this close lie on one side of the piece.
COLLINEAR_TOLERANCE = 1e-6
# A spline this close to its chord is drawn as a line; an arc of 0.1 mm of a pipe is further.
STRAIGHT_TOLERANCE = 1e-5
# Families without a side along the axis: FreeCAD leaves a line along the cylinder, which is none.
ROUND_FAMILIES = ("Pipe", "Round Bar")


def longest_side(shape, axis):
    """Length of the longest side of ``shape`` along the unit vector ``axis``, as a tape measures it.

    A side is a line of straight edges parallel to ``axis``; a side left in several edges on one line
    (split by a trim) is measured from its first to its last end. None when no straight edge runs along ``axis``.
    """
    sides = []  # [point of the line off the axis, lowest projection, highest projection]
    for edge in shape.Edges:
        curve = edge.Curve
        if not isinstance(curve, Part.Line) or curve.Direction.cross(axis).Length > PARALLEL_TOLERANCE:
            continue
        # Not edge.Vertexes, some forty times slower: it took most of the time of a section with many edges.
        first, last = edge.firstVertex().Point, edge.lastVertex().Point
        start, end = first.dot(axis), last.dot(axis)
        offset = first - axis * start
        for side in sides:
            if (side[0] - offset).Length <= COLLINEAR_TOLERANCE:
                side[1], side[2] = min(side[1], start, end), max(side[2], start, end)
                break
        else:
            sides.append([offset, min(start, end), max(start, end)])
    return max((high - low for _, low, high in sides), default=None)


def _is_round(obj):
    """Whether the section of ``obj`` has no straight side outside: a pipe, a round bar or such a section of the user's."""
    if getattr(obj, "Family", "") != "Custom Profile":
        return getattr(obj, "Family", "") in ROUND_FAMILIES
    wires = getattr(getattr(getattr(obj, "CustomProfile", None), "Shape", None), "Wires", None)
    if not wires:
        return False
    outline = max(wires, key=lambda wire: wire.BoundBox.DiagonalLength).Edges
    return not any(_is_straight(edge) for edge in outline)


def _is_straight(edge):
    """Whether ``edge`` is straight, or a spline with a straight stretch: a drawing may bring a whole outline in one."""
    if isinstance(edge.Curve, Part.BSplineCurve):
        curve = edge.Curve.copy()
        curve.segment(*edge.ParameterRange)
        return any(_in_line(stretch.getPoles()) for stretch in curve.toBezier())
    if isinstance(edge.Curve, Part.BezierCurve):
        return _in_line(edge.Curve.getPoles())
    return isinstance(edge.Curve, Part.Line)


def _in_line(points):
    """Whether ``points`` lie on the line from the first to the last, which are not the same."""
    along = points[-1] - points[0]
    return along.Length > STRAIGHT_TOLERANCE and all(
        (point - points[0]).cross(along).Length <= STRAIGHT_TOLERANCE * along.Length for point in points
    )


def _tip_to_tip(shape, axis):
    """Extent of ``shape`` along the unit vector ``axis``: the tip of an oblique cut of a cylinder is seldom at a vertex."""
    turned = shape.copy()
    along = FreeCAD.Rotation(FreeCAD.Vector(), FreeCAD.Vector(), axis, "ZXY")
    turned.Placement = FreeCAD.Placement(FreeCAD.Vector(), along).inverse().multiply(turned.Placement)
    return turned.optimalBoundingBox(False).ZLength


def length_along_normal(obj):
    """Length of a piece along its axis, the direction of its path edge: its longest side, as taped to cut it.

    A section without a straight edge along the axis (round tube or bar) keeps its tip-to-tip extent.
    """
    if sets_its_length(obj):
        # The tabs of a Tabs Interlock reach past the crossbar end, the fingers of a miter corner may reach past the
        # miter: the piece keeps its length to their tips.
        return obj.Length.Value
    # The document of the piece, not the active one: a document being opened is not always active.
    doc = obj.Document

    if is_profile(obj):
        if hasattr(obj, "BendAngle"):
            # A bent profile is cut to its developed length, on the axis through its section's centroid.
            # What its K-factor adds is in the length its recompute worked out.
            if bend_k_factor(obj) != NOMINAL_K:
                return obj.ProfileLength
            return obj.BendRadius.Value * math.radians(obj.BendAngle.Value)
        if hasattr(obj, "BendRadii"):
            # One bent piece over a chain of edges: the straights and every bend, as its recompute adds them up.
            return obj.ProfileLength
        if hasattr(obj, "Target"):
            target = obj.Target
            edge = doc.getObject(target[0].Name).getSubObject(target[1][0])
        else:
            return obj.ProfileLength

    elif is_trimmedbody(obj):

        def resolve_edge(link):
            target = obj.Proxy.getTarget(link)
            return doc.getObject(target[0].Name).getSubObject(target[1][0])

        edge = resolve_edge(obj.TrimmedBody)

    else:
        return 0.0

    dir_vec = (edge.Vertexes[-1].Point.sub(edge.Vertexes[0].Point)).normalize()
    n = dir_vec.normalize()

    if _is_round(obj):
        return _tip_to_tip(obj.Shape, n)
    side = longest_side(obj.Shape, n)
    if side is not None:
        return side

    vertices = obj.Shape.Vertexes

    projections = [v.Point.dot(n) for v in vertices]

    length = max(projections) - min(projections)
    return length


def restore_length(obj, measured=lambda obj: obj):
    """Set the Length of ``obj`` to the tape length of ``measured(obj)`` as its shape is, without recomputing it.

    For a document being opened: a piece saved before the tape length gets it at once. Every shape is read from
    the file before any object is told the document is restored, whatever the order of the objects. A path or
    shape that gives no length (missing, empty) keeps the saved Length. ``obj`` stays as touched as it was: the
    shape is unchanged, so a Length set here asks for no recompute.
    """
    try:
        length = length_along_normal(measured(obj))
        saved = obj.Length.Value
    except Exception:
        return
    if not isinstance(length, Number) or not math.isfinite(length) or length == saved:
        return
    touched = "Touched" in obj.State
    obj.Length = length
    if not touched:
        obj.purgeTouched()


def add_custom_profile_link(obj, read_only=True):
    """Give ``obj`` its CustomProfile: a global link, as library sections live outside its Part.

    A profile keeps it editable (``read_only=False``); the pieces made from it only show it.
    """
    obj.addProperty("App::PropertyLinkGlobal", "CustomProfile", "Profile", "Target profile")
    if read_only:
        obj.setEditorMode("CustomProfile", 1)


def restore_custom_profile_link(obj, read_only=True):
    """Turn the local CustomProfile link of ``obj``, as saved before it was global, into a global one.

    For a document being opened: the link keeps its section (or none), ``obj`` saved without it gains an
    empty one, and ``obj`` stays as touched as it was. Opening never fails on it: a link that cannot be
    turned is reported on the console.
    """
    try:
        section = None
        if "CustomProfile" in obj.PropertiesList:
            if obj.getTypeIdOfProperty("CustomProfile") == "App::PropertyLinkGlobal":
                return
            section = obj.CustomProfile
        touched = "Touched" in obj.State
        if "CustomProfile" in obj.PropertiesList:
            # Unlinked first: a property removed while linking leaves the section listing ``obj`` twice, and
            # deleting ``obj`` then crashes FreeCAD.
            obj.CustomProfile = None
            obj.removeProperty("CustomProfile")
        add_custom_profile_link(obj, read_only)
        obj.CustomProfile = section
        if not touched:
            obj.purgeTouched()
    except Exception:
        FreeCAD.Console.PrintWarning(
            translate("MaxProFrame", "{}: its CustomProfile link could not be turned into a global one.\n").format(
                getattr(obj, "Label", "")
            )
        )


# Above this many valid options, a ValueError of check_choice or resolve_object names only the closest ones.
MAX_LISTED_OPTIONS = 10
CLOSEST_COUNT = 5
# Sub-element kinds of a shape, in the order a ValueError of check_subelement lists them.
ELEMENT_KINDS = ("Face", "Edge", "Vertex")


def _valid_options(value, options):
    """The list of ``options`` for a message: "Valid: a, b, c", or "Closest: ..." (difflib) past MAX_LISTED_OPTIONS."""
    options = [str(option) for option in options]
    if len(options) > MAX_LISTED_OPTIONS:
        return "Closest: " + ", ".join(difflib.get_close_matches(str(value), options, n=CLOSEST_COUNT, cutoff=0))
    return "Valid: " + (", ".join(options) or "none")


def check_choice(value, options, what: str):
    """``value`` when it is one of ``options``; else ValueError "Unknown <what> '<value>'. Valid: a, b, c".

    With more than MAX_LISTED_OPTIONS options the message names the closest ones instead ("Closest: ...").
    """
    if value in options:
        return value
    raise ValueError(f"Unknown {what} '{value}'. {_valid_options(value, options)}")


def name_and_label(obj) -> str:
    """``Name ('Label')`` of ``obj`` for a message, or the Name alone when the label is the name."""
    return obj.Name if obj.Label == obj.Name else f"{obj.Name} ('{obj.Label}')"


def resolve_object(ref: "FreeCAD.DocumentObject | str", doc: "FreeCAD.Document | None" = None):
    """The document object ``ref`` stands for: the object itself, or its Name or Label in ``doc``.

    A string is looked up in ``doc``, by default the active document: as a Name first, then as a Label. Anything else
    but None, a number or bytes is taken as the object (callers and tests may give stand-ins). ValueError when no
    object has that Name or Label (the message lists the objects, or the closest Names and Labels when there are
    many), when two or more objects share that Label (the message lists them), when there is no document, or for
    None, a number or bytes.
    """
    if ref is None or isinstance(ref, (Number, bytes)):
        raise ValueError(f"Expected a document object or its Name, got {type(ref).__name__}: {ref!r}")
    if not isinstance(ref, str):
        return ref
    doc = doc if doc is not None else FreeCAD.ActiveDocument
    if doc is None:
        raise ValueError(f"No document to find object '{ref}' in: pass the document or open one.")
    obj = doc.getObject(ref)
    if obj is not None:
        return obj
    labelled = doc.getObjectsByLabel(ref)
    if len(labelled) == 1:
        return labelled[0]
    if labelled:
        listed = ", ".join(name_and_label(candidate) for candidate in labelled)
        raise ValueError(
            f"Label '{ref}' names {len(labelled)} objects in document '{doc.Name}': {listed}. Pass one of their Names."
        )
    objects = doc.Objects
    if len(objects) > MAX_LISTED_OPTIONS:
        by_text = {}
        for candidate in objects:
            by_text.setdefault(candidate.Name, candidate)
            by_text.setdefault(candidate.Label, candidate)
        closest = difflib.get_close_matches(ref, list(by_text), n=CLOSEST_COUNT, cutoff=0)
        objects = list({by_text[text].Name: by_text[text] for text in closest}.values())
        options = "Closest: "
    else:
        options = "Valid: "
    listed = ", ".join(name_and_label(candidate) for candidate in objects) or "none"
    raise ValueError(f"No object named or labelled '{ref}' in document '{doc.Name}'. {options}{listed}")


def check_subelement(obj: "FreeCAD.DocumentObject", sub: str, kind: "str | None" = None) -> str:
    """``sub`` when it names a sub-element of the shape of ``obj`` ("Edge3"), of the kind ``kind`` when given.

    ``kind`` is "Face", "Edge" or "Vertex". A path into a Part or a link ("Box.Edge3") names the element of the
    object it ends at. ValueError naming the valid range ("Edge1..Edge12") otherwise, or when the object has no shape
    yet (recompute it first).
    """
    kinds = ELEMENT_KINDS if kind is None else (check_choice(kind, ELEMENT_KINDS, "sub-element kind"),)
    path, _, element = str(sub).rpartition(".")
    owner = obj.getSubObject(path + ".", retType=1) if path else obj
    if owner is None:
        raise ValueError(f"'{sub}': {name_and_label(obj)} has no sub-object '{path}'.")
    shape = Part.getShape(owner)
    if shape.isNull():
        raise ValueError(f"{name_and_label(owner)} has no shape to take '{sub}' from: recompute it first.")
    counts = {"Face": len(shape.Faces), "Edge": len(shape.Edges), "Vertex": len(shape.Vertexes)}
    match = re.fullmatch(r"(Face|Edge|Vertex)([1-9][0-9]*)", element)
    if match and match[1] in kinds and int(match[2]) <= counts[match[1]]:
        return sub
    ranges = [f"{name}1..{name}{counts[name]}" if counts[name] > 1 else f"{name}1" for name in kinds if counts[name]]
    what = "a sub-element" if kind is None else f"an {kind.lower()}" if kind == "Edge" else f"a {kind.lower()}"
    raise ValueError(f"'{sub}' is not {what} of {name_and_label(owner)}. Valid: {', '.join(ranges) or 'none'}")


def get_readable_cutting_angles(ba_y, ba_x, bb_y, bb_x, *trim_cuts):
    all_bevels = [ba_y, ba_x, bb_y, bb_x]
    start_bevels = [ba_y, ba_x]
    end_bevels = [bb_y, bb_x]

    if len(trim_cuts) == 0:
        if all(b == "N/A" for b in all_bevels):
            return ("N/A", "N/A")

        # a real profile
        if all([b == 0 for b in all_bevels]):
            return ("0.0", "0.0")

        elif ba_y == bb_y == 0.0:
            angles = (ba_x, bb_x)
            angles = angles if (angles[0] * angles[1] < 0) else (abs(angles[0]), abs(angles[1]))
            return (f"{angles[0]:.1f}", f"{angles[1]:.1f}")

        elif ba_x == bb_x == 0.0:
            angles = (ba_y, bb_y)
            angles = angles if (angles[0] * angles[1] < 0) else (abs(angles[0]), abs(angles[1]))
            return (f"{angles[0]:.1f}", f"{angles[1]:.1f}")

        elif (ba_y == 0.0 and bb_x == 0.0) ^ (ba_x == 0.0 and bb_y == 0.0):
            return (f"{(ba_y + ba_x):.1f}", f"* {(bb_y+bb_x):.1f}")

        else:
            return (f"{ba_y:.1f} / {ba_x:.1f}", f"{bb_y:.1f} / {bb_x:.1f}")

    elif len(trim_cuts) == 2:
        trim_cuts = [f"{tc:.1f}" if isinstance(tc, float) else tc for tc in trim_cuts]
        return (f"@ {trim_cuts[0]}", f"@ {trim_cuts[1]}")

    elif len(trim_cuts) == 1:
        bevels_not_zero = [b for b in all_bevels if b != 0]
        if len(bevels_not_zero) == 0:
            return ("0.0", f"@ {trim_cuts[0]}")

        elif len(bevels_not_zero) == 1:
            return (f"{abs(bevels_not_zero[0])}", f"@ {trim_cuts[0]}")

    return ("?", "?")
