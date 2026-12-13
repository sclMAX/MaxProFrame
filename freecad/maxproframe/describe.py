"""describe(): a document object in frame terms, as plain data for scripts and agents.

Headless: no GUI, no transaction, no recompute, nothing in the document changes.
"""

import re

import FreeCAD as App
import Part

from freecad.maxproframe._utils import (
    check_subelement,
    get_profile_from_trimmedbody,
    is_extrudedcutout,
    is_profile,
    is_trimmedbody,
    piece_stack,
    resolve_object,
)
from freecad.maxproframe.cut_ends import _in_profile_frame
from freecad.maxproframe.drill_hole import _pattern, pattern_count
from freecad.maxproframe.trimmed_profile import _container_placement, _path_frame, face_normal, is_flat_face

FRAME = "global"
UNITS = {"length": "mm", "angle": "deg"}
# Decimals kept on every number: 45.00000000000001 reads 45.0.
DIGITS = 6
# A unit normal whose component along an axis is below this is square to it.
AXIS_TOLERANCE = 1e-6
# Distance (mm) within which a face lies on the bounding box of the section.
POSITION_TOLERANCE = 1e-4
# TrimmedProfileType -> (describe type, end treatment type).
TRIMS = {"End Miter": ("EndMiter", "miter"), "Notch": ("Notch", "notch"), "Extend Cut": ("ExtendCut", "extend_cut")}
# (axis of the section frame, sign of the outward normal) -> side.
SIDES = {(0, 1): "right", (0, -1): "left", (1, 1): "top", (1, -1): "bottom"}
# Rectangular sections, hollow or solid: each flat side face lies on one of their four walls.
WALLED_FAMILIES = ("Square Hollow", "Rectangular Hollow", "Square", "Flat Sections")
X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)


def describe(obj: "App.DocumentObject | str", subelement: "str | None" = None, *, doc: "App.Document | None" = None):
    """What ``obj`` is in frame terms, as a dict of JSON primitives (str, float, int, bool, None, lists, dicts).

    ``obj`` is a document object or its Name, looked up in ``doc`` (by default the active document). ``subelement``
    ("Face2", "Edge5", "Vertex1", or a path into a Part or Link such as "Profile.Face2") adds a "subelement" entry;
    it is checked as ``_utils.check_subelement`` checks it: ValueError naming the valid range otherwise.

    Units: lengths in mm, angles in degrees. Every point is in global coordinates: the placements of the Parts and
    Bodies holding the object are applied ("frame": "global").

    A reference to another object is ``{"name": Name, "label": Label}``, with ``"sub": "Face3"`` when it names a
    sub-element, in the form ``check_subelement`` and the make_* factories accept unchanged.

    Every object gives: "name", "label", "type" (a MaxProFrame kind such as "Profile", "EndMiter", "Notch",
    "ExtendCut", "ExtrudedCutout", "DrillHole", "FoldedBar", "Link", else the FreeCAD TypeId), "frame", "units",
    "bound_box" ({"min": [x, y, z], "max": [x, y, z]}, None without a shape). A "Link" adds "linked" (reference).

    A piece (a Profile, or a trim, cutout or hole built on one) adds:

    - "family" (catalog family, as make_profile takes it), "section_family", "size", "material", "width", "height";
    - "length": the cut length of the cut list (property Length), else the profile length;
    - "profile", "base" (the piece it is made from, None for a Profile) and "derived" (pieces made from it): references;
    - "axes": global unit vectors of the section frame: "x" across the width (right), "y" across the height (top),
      "z" along the axis from end A to end B. End A is the end MaxProFrame itself calls A (BevelACut, CuttingAngleA,
      the cut list): the lowest axial position. It is not necessarily the first vertex of the path edge: "path"
      "points" gives which path point is at A and which at B;
    - "start" and "end": the points of the path line level with ends A and B of the piece;
    - "path": the edge the profile is drawn on (reference with "sub"), its "length" and its "points" {"A", "B"};
    - "ends": {"A": [...], "B": [...]}, the treatments of each end, from the profile up to this piece. Each has "type"
      and "by" (the object making it): "bevel" ("angle_y", "angle_x": BevelACutY/X or BevelBCutY/X), "miter"
      ("boundary", "angle" from a square cut, "gap", "extend"), "extend_cut" ("boundary", "angle", "gap"), "notch"
      ("boundary", "gap"). A treatment whose end cannot be read goes in "unresolved_treatments" with a "reason";
    - "cutouts": {"by", "type", "face", "sketch", "cut_type"} and "holes": {"by", "face", "vertex", "diameter",
      "count", "cut_type"}, from the profile up to this piece.

    Fields that cannot be read (no profile under the piece, no shape yet) are None, with a "reason".

    "subelement" holds "sub" (as given), "type" ("Face", "Edge" or "Vertex"), "center" (point; the point of a vertex)
    and, for an element of a piece, "nearest_end" ("A" or "B") and "owner" (the piece, a reference). A face adds
    "role" ("end", "side" or None), "end" ("A"/"B" for an end face, by the way it looks along the axis), "side"
    (where a side face looks to, its outward normal: "left", "right", "bottom", "top"), "layer" ("outer" on the
    outline of the section, else "inner"), "wall" (the wall of a rectangular section, hollow or solid, the side face
    belongs to: the inner face of the top wall of a tube looks to the "bottom" side, its wall is "top"; None for an end
    face and on round, open or custom sections), and "reason" when one of them is None for lack of a reliable answer
    (a curved or slanted face, a section without walls). An edge or a vertex adds "faces" (each face it bounds, with
    its "sub" and the fields above), "end" (the end of the end faces among them, None unless one), "sides" and
    "walls" (those of its side faces).
    """
    obj = resolve_object(obj, doc)
    if subelement is not None:
        check_subelement(obj, subelement)
    result = {
        "name": obj.Name,
        "label": obj.Label,
        "type": _kind(obj),
        "frame": FRAME,
        "units": dict(UNITS),
        "bound_box": _bound_box(obj),
    }
    if _is_piece(obj):
        result.update(_piece(obj))
    elif obj.TypeId == "App::Link":
        linked = obj.LinkedObject
        result["linked"] = _ref(linked[0] if isinstance(linked, tuple) else linked)
    if subelement is not None:
        result["subelement"] = _subelement(obj, subelement)
    return result


def _is_piece(obj):
    return is_profile(obj) or is_trimmedbody(obj) or is_extrudedcutout(obj)


def _kind(obj):
    """The MaxProFrame kind of ``obj`` (its proxy class, a joint for a trim), "Link", or its TypeId."""
    proxy = getattr(obj, "Proxy", None)
    if type(proxy).__module__.startswith("freecad.maxproframe."):
        if is_trimmedbody(obj):
            return TRIMS.get(obj.TrimmedProfileType, ("TrimmedProfile",))[0]
        return type(proxy).__name__
    return "Link" if obj.TypeId == "App::Link" else obj.TypeId


def _number(value):
    # Adding 0.0 turns -0.0 into 0.0.
    return round(float(value), DIGITS) + 0.0


def _point(vector):
    return [_number(coordinate) for coordinate in vector]


def _ref(obj, sub=None):
    if obj is None:
        return None
    ref = {"name": obj.Name, "label": obj.Label}
    if sub:
        ref["sub"] = sub
    return ref


def _value(quantity):
    return getattr(quantity, "Value", quantity)


def _bound_box(obj):
    try:
        shape = Part.getShape(obj)
    except Exception:
        return None
    if shape.isNull():
        return None
    shape = shape.copy()
    shape.transformShape(_container_placement(obj).toMatrix())
    box = shape.BoundBox
    return {"min": _point((box.XMin, box.YMin, box.ZMin)), "max": _point((box.XMax, box.YMax, box.ZMax))}


def _base(obj):
    if is_trimmedbody(obj):
        return obj.TrimmedBody
    if is_extrudedcutout(obj) and obj.baseObject:
        return obj.baseObject[0]
    return None


def _piece(obj):
    profile = get_profile_from_trimmedbody(obj)
    profile = profile if profile is not None and is_profile(profile) else None
    length = _value(getattr(obj, "Length", None))
    if not length and profile is not None:
        length = profile.ProfileLength
    data = {
        "family": getattr(obj, "CatalogFamily", "") or obj.Family,
        "section_family": obj.Family,
        "size": obj.SizeName,
        "material": obj.Material,
        "width": _number(_value(obj.Width)),
        "height": _number(_value(obj.Height)),
        "length": _number(length) if length else None,
        "profile": _ref(profile),
        "base": _ref(_base(obj)),
        "derived": [_ref(other) for other in sorted(obj.InList, key=lambda o: o.Name) if _base(other) == obj],
        "axes": None,
        "start": None,
        "end": None,
        "path": None,
        "ends": {"A": [], "B": []},
        "unresolved_treatments": [],
    }
    data.update(_cutouts_and_holes(obj))
    if profile is None:
        data["reason"] = "no profile under this piece: no section frame"
        return data
    if obj.Shape.isNull():
        data["reason"] = "no shape yet: recompute the document"
        return data
    to_global = _container_placement(profile).multiply(profile.Placement)
    box = _in_profile_frame(profile, obj, obj.Shape).BoundBox
    path_frame = _path_frame(profile)
    data["axes"] = {name: _point(to_global.Rotation.multVec(axis)) for name, axis in zip("xyz", (X, Y, Z))}
    data["start"] = _point(path_frame.multVec(App.Vector(0, 0, box.ZMin)))
    data["end"] = _point(path_frame.multVec(App.Vector(0, 0, box.ZMax)))
    data["path"], first_is_a = _path(profile, to_global.inverse())
    _treatments(obj, first_is_a, data)
    return data


def _path(profile, to_local):
    """(path entry of ``profile``, whether the first point of its edge is at end A), (None, None) without a path."""
    target = getattr(profile, "Target", None)
    if not target or target[0] is None or not target[1] or not target[1][0]:
        return None, None
    source, sub = target[0], target[1][0]
    edge = source.getSubObject(sub)
    to_global = _container_placement(source)
    first, last = (to_global.multVec(edge.valueAt(param)) for param in (edge.FirstParameter, edge.LastParameter))
    first_is_a = to_local.multVec(first).z <= to_local.multVec(last).z
    a, b = (first, last) if first_is_a else (last, first)
    return {**_ref(source, sub), "length": _number(edge.Length), "points": {"A": _point(a), "B": _point(b)}}, first_is_a


def _treatments(obj, first_is_a, data):
    """Put the end treatments of ``obj`` and of the pieces under it, profile first, in ``data``."""
    for item in reversed(list(piece_stack(obj))):
        if is_profile(item):
            for end in "AB":
                angle_y, angle_x = (getattr(item, f"Bevel{end}Cut{axis}", 0.0) for axis in "YX")
                if angle_y or angle_x:
                    data["ends"][end].append(
                        {"type": "bevel", "by": _ref(item), "angle_y": _number(angle_y), "angle_x": _number(angle_x)}
                    )
        elif is_trimmedbody(item) and item.TrimmedProfileType in TRIMS:
            for entry, at_start, reason in _trim_treatments(item):
                if reason is None and first_is_a is not None:
                    data["ends"]["A" if at_start == first_is_a else "B"].append(entry)
                else:
                    data["unresolved_treatments"].append({**entry, "reason": reason or "the profile has no path edge"})


def _trim_treatments(item):
    """(treatment, whether it is at the first point of the path edge, reason it cannot be read or None) of a trim."""
    proxy = item.Proxy
    kind = TRIMS[item.TrimmedProfileType][1]
    gap = item.MiterGap if kind == "miter" else item.TrimGap
    entries = [
        {"type": kind, "by": _ref(item), "boundary": _ref(target, subs[0] if subs else None), "gap": _number(gap.Value)}
        for target, subs in item.TrimmingBoundary
    ]
    try:
        if kind == "miter":
            source, subs = proxy.getTarget(item)
            edge = source.getSubObject(subs[0])
            tangent = edge.tangentAt(edge.FirstParameter)
            # The inward direction of a plane points into the member: along the edge at its first point.
            planes = proxy.miter_planes(item)
            for entry, plane in zip(entries, planes):
                entry.update(angle=_number(plane.cut_angle()), extend=bool(item.MiterExtend))
            return [(entry, plane.inward.dot(tangent) > 0, None) for entry, plane in zip(entries, planes)]
        # The end a Notch or an Extend / Cut moves is the one it does not keep.
        far_start = proxy.kept_end(item)[0]
        if kind == "extend_cut":
            entries[0]["angle"] = _number(proxy.extend_cut_plane(item).cut_angle())
        return [(entries[0], not far_start, None)]
    except Exception as error:
        return [(entry, None, f"{type(error).__name__}: {error}") for entry in entries]


def _cutouts_and_holes(obj):
    cutouts, holes = [], []
    for item in reversed(list(piece_stack(obj))):
        if not (is_extrudedcutout(item) and item.baseObject):
            continue
        base, subs = item.baseObject
        face = _ref(base, subs[0] if subs else None)
        if _kind(item) == "DrillHole":
            holes.append(
                {
                    "by": _ref(item),
                    "face": face,
                    "vertex": _ref(base, item.ReferenceVertex),
                    "diameter": _number(item.Diameter.Value),
                    "count": pattern_count(*_pattern(item)),
                    "cut_type": item.CutType,
                }
            )
        else:
            sketch = getattr(item, "Sketch", None)
            cutouts.append(
                {"by": _ref(item), "type": _kind(item), "face": face, "sketch": _ref(sketch), "cut_type": item.CutType}
            )
    return {"cutouts": cutouts, "holes": holes}


def _center(shape):
    return shape.Point if isinstance(shape, Part.Vertex) else shape.CenterOfMass


def _subelement(obj, sub):
    path, _, element = sub.rpartition(".")
    data = {"sub": sub, "type": re.match(r"[A-Za-z]+", element)[0]}
    data["center"] = _point(_container_placement(obj).multVec(_center(obj.getSubObject(sub))))
    owner = obj.getSubObject(path + ".", retType=1) if path else obj
    profile = get_profile_from_trimmedbody(owner) if _is_piece(owner) else None
    if profile is None or not is_profile(profile):
        return data
    shape = _in_profile_frame(profile, owner, owner.Shape)
    section = _in_profile_frame(profile, profile, profile.Shape).BoundBox
    family = profile.Family
    box = shape.BoundBox
    shape_element = shape.getElement(element)
    z = _center(shape_element).z
    data["owner"] = _ref(owner)
    data["nearest_end"] = "A" if z - box.ZMin <= box.ZMax - z else "B"
    if data["type"] == "Face":
        data.update(_face_role(shape_element, section, family))
        return data
    faces = []
    for face in shape.ancestorsOfType(shape_element, Part.Face):
        index = next(i for i, other in enumerate(shape.Faces, 1) if other.isSame(face))
        faces.append({"sub": f"Face{index}", **_face_role(face, section, family)})
    ends = {face["end"] for face in faces if face["end"]}
    data["faces"] = faces
    data["end"] = ends.pop() if len(ends) == 1 else None
    data["sides"] = sorted({face["side"] for face in faces if face["side"]})
    data["walls"] = sorted({face["wall"] for face in faces if face["wall"]})
    return data


def _face_role(face, section, family):
    """{"role", "end", "side", "layer", "wall"[, "reason"]} of ``face`` of a piece in the frame of its profile.

    ``section`` is the bounding box of the profile in that frame, ``family`` its section family.
    """
    role = {"role": None, "end": None, "side": None, "layer": None, "wall": None}
    if is_flat_face(face):
        normal = face_normal(face)
        if abs(normal.z) > AXIS_TOLERANCE:
            return {**role, "role": "end", "end": "A" if normal.z < 0 else "B"}
        role["role"] = "side"
        for axis in (0, 1):
            if abs(normal[axis]) >= 1 - AXIS_TOLERANCE:
                sign = 1 if normal[axis] > 0 else -1
                limit = (section.XMax, section.YMax) if sign > 0 else (section.XMin, section.YMin)
                outer = abs(face.CenterOfMass[axis] - limit[axis]) <= POSITION_TOLERANCE
                role.update(side=SIDES[(axis, sign)], layer="outer" if outer else "inner")
                if family not in WALLED_FAMILIES:
                    return {**role, "reason": f"{family} section: round, open or custom, no walls"}
                # An inner face looks away from its wall, into the hollow.
                return {**role, "wall": SIDES[(axis, sign if outer else -sign)]}
        return {**role, "reason": "slanted face: it looks to no side or wall of the section"}
    axis = getattr(face.Surface, "Axis", None)
    if axis is None or axis.cross(Z).Length > AXIS_TOLERANCE:
        return {**role, "reason": "curved face across the axis (a hole or a cut): no end, side or wall"}
    box = face.BoundBox
    outer = (
        box.XMax >= section.XMax - POSITION_TOLERANCE
        or box.XMin <= section.XMin + POSITION_TOLERANCE
        or box.YMax >= section.YMax - POSITION_TOLERANCE
        or box.YMin <= section.YMin + POSITION_TOLERANCE
    )
    return {
        **role,
        "role": "side",
        "layer": "outer" if outer else "inner",
        "reason": "curved face: no single side or wall",
    }
