"""describe(): a document object in frame terms, as plain data for scripts and agents.

Headless: no GUI, no transaction, no recompute, nothing in the document changes.
"""

import re
from typing import NamedTuple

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
from freecad.maxproframe.profile_chain import is_bent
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
# The hollow ones: a face a cut makes inside one of their walls (Thickness thick) belongs to that wall.
HOLLOW_FAMILIES = ("Square Hollow", "Rectangular Hollow")
# Why the ends, sides and walls of a bent piece are not told.
BENT_REASON = "a bent piece: it has no one straight axis"
# What _face_role tells of a face.
FACE_FIELDS = ("role", "end", "side", "layer", "wall")
X, Y, Z = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)


def describe(
    obj: "App.DocumentObject | str", subelement: "str | None" = None, *, doc: "App.Document | None" = None
) -> dict:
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
      "z" along the axis from end A to end B. End A is the end the cut list and BevelACut call A: the lowest axial
      position. CuttingAngleA is the angle of that end. End A is not necessarily the first vertex of the path edge: "path"
      "points" gives which path point is at A and which at B;
    - "start" and "end": the points of the path line level with ends A and B of the piece;
    - "path": the edge the profile is drawn on (reference with "sub"), its "length" and its "points" {"A", "B"};
    - "ends": {"A": [...], "B": [...]}, the treatments of each end, from the profile up to this piece. Each has "type"
      and "by" (the object making it): "bevel" ("angle_y", "angle_x": BevelACutY/X or BevelBCutY/X), "miter"
      ("boundary", "angle" from a square cut, "gap", "extend"), "extend_cut" ("boundary", "angle", "gap"), "notch"
      ("boundary", "gap"), one per trimming boundary; at both ends, a notch from one leg of a bent target to
      another one. A treatment whose end cannot be read, or a boundary the trim does not cut against (a Notch or an
      Extend / Cut uses its first one only), goes in "unresolved_treatments" with a "reason";
    - "cutouts": {"by", "type", "face", "sketch", "cut_type"} and "holes": {"by", "face", "vertex", "diameter",
      "count", "cut_type"}, from the profile up to this piece.

    Fields that cannot be read (no profile under the piece, no shape yet) are None, with a "reason". So are "axes",
    "start", "end" and "path" of a bent piece, which has no one straight axis; its "ends" have its bevels
    and trims.

    "subelement" holds "sub" (as given), "type" ("Face", "Edge" or "Vertex"), "center" (point; the point of a vertex)
    and, for an element of a piece, "nearest_end" ("A" or "B") and "owner" (the piece, a reference). A face adds
    "role", "end", "side", "layer", "wall", and "reason" when one of them is None for lack of a reliable answer (a
    curved or slanted face, a section without walls):

    - "role": "end" for a face looking along the axis that reaches end A or B of the piece (its "end"); "side" for a
      face of the profile itself along the axis; "cut" for a flat face a cut made inside the piece (a wall of a slot
      or of a cutout), its "end" and "layer" None; None for a curved face across the axis (a round hole);
    - "side": where a side or cut face looks to, its outward normal ("left", "right", "bottom", "top");
    - "layer": "outer" on the outline of the section, "inner" on the other faces of the profile;
    - "wall": the wall of a rectangular section, hollow or solid, a side face belongs to (the inner face of the top
      wall of a tube looks to the "bottom" side, its wall is "top"), or of a hollow one whose thickness holds a cut
      face (both walls of a slot through the top wall: "top"); None for an end face and on round, open or custom
      sections.

    On a bent piece all of these and "nearest_end" are None, with a "reason".

    An edge or a vertex adds "faces" (each face it bounds, with its "sub" in the form of the given one, a path
    included, and the fields above), "end" (the end of the end faces among them, None unless one), "sides" and
    "walls" (those of its side and cut faces).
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


def _bound_box(obj, exact=False):
    """Global bounding box of ``obj``. ``exact``: FreeCAD's quick box is loose around the curved faces of a bend."""
    try:
        shape = Part.getShape(obj)
    except Exception:
        return None
    if shape.isNull():
        return None
    shape = shape.copy()
    shape.transformShape(_container_placement(obj).toMatrix())
    box = shape.optimalBoundingBox(False) if exact else shape.BoundBox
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
    if is_bent(profile):
        data.update(reason=BENT_REASON, bound_box=_bound_box(obj, exact=True))
        _treatments(obj, True, data)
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
    """(path entry of ``profile``, whether the first point of its edge is at end A), (None, None) without a path or
    with a bent one."""
    target = getattr(profile, "Target", None)
    if is_bent(profile) or not target or target[0] is None or not target[1] or not target[1][0]:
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


def trim_angles_by_end(trim):
    """(cut angles at end A, cut angles at end B) of ``trim`` and the trims under it, profile first.

    The ends are those of "ends": a trim cut is where its treatment is. An angle is in degrees to one decimal,
    "P" for a Notch (no single angle), "?" when it cannot be read. A cut whose end cannot be read counts at end B.
    """
    profile = get_profile_from_trimmedbody(trim)
    # The start of a bent piece is its end A (trimmed_profile.BentMember).
    first_is_a = True if is_bent(profile) else None
    if not first_is_a and profile is not None and is_profile(profile):
        first_is_a = _path(profile, _container_placement(profile).multiply(profile.Placement).inverse())[1]
    ends = ([], [])
    for item in reversed(list(piece_stack(trim))):
        if not (is_trimmedbody(item) and item.TrimmedProfileType in TRIMS):
            continue
        kind = TRIMS[item.TrimmedProfileType][1]
        treatments = _trim_treatments(item)
        if kind != "miter":
            # A Notch or an Extend / Cut cuts against its first boundary only; a Notch may cut both ends.
            treatments = [treatment for treatment in treatments if treatment[2] is None] or treatments[:1]
        for entry, at_start, _ in treatments:
            at_a = at_start is not None and first_is_a is not None and at_start == first_is_a
            angle = round(entry["angle"], 1) if "angle" in entry else "?"
            ends[0 if at_a else 1].append("P" if kind == "notch" else angle)
    return ends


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
            # One plane per boundary, or two when it meets both ends of a bent piece.
            extend = bool(item.MiterExtend)
            return [
                (
                    {**entries[plane.boundary], "angle": _number(plane.cut_angle()), "extend": extend},
                    plane.at_start,
                    None,
                )
                for plane in proxy.miter_planes(item)
            ]
        if kind == "extend_cut":
            plane = proxy.extend_cut_plane(item)
            entries[0]["angle"], starts = _number(plane.cut_angle()), [plane.at_start]
        else:
            # The end a Notch cuts is the one it does not keep; both, from one leg of a bent target to another one.
            kept = proxy.kept_start(item)
            starts = [True, False] if kept is None else [not kept]
        unused = f"a {item.TrimmedProfileType} cuts against its first boundary only: this one cuts nothing"
        cuts = [({**entries[0]}, at_start, None) for at_start in starts]
        return cuts + [(entry, None, unused) for entry in entries[1:]]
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
    if is_bent(profile):
        # Ends, sides and walls are told along one straight axis.
        fields = (
            dict.fromkeys(FACE_FIELDS)
            if data["type"] == "Face"
            else {"faces": [], "end": None, "sides": [], "walls": []}
        )
        return {**data, "owner": _ref(owner), "nearest_end": None, **fields, "reason": BENT_REASON}
    shape = _in_profile_frame(profile, owner, owner.Shape)
    box = shape.optimalBoundingBox(False)
    frame = _section_frame(profile, box)
    shape_element = shape.getElement(element)
    z = _center(shape_element).z
    data["owner"] = _ref(owner)
    data["nearest_end"] = "A" if z - box.ZMin <= box.ZMax - z else "B"
    if data["type"] == "Face":
        data.update(_face_role(shape_element, frame))
        return data
    # The faces are named as the element was: through the same path into a Part or link.
    prefix = f"{path}." if path else ""
    faces = []
    for face in shape.ancestorsOfType(shape_element, Part.Face):
        index = next(i for i, other in enumerate(shape.Faces, 1) if other.isSame(face))
        faces.append({"sub": f"{prefix}Face{index}", **_face_role(face, frame)})
    ends = {face["end"] for face in faces if face["end"]}
    data["faces"] = faces
    data["end"] = ends.pop() if len(ends) == 1 else None
    data["sides"] = sorted({face["side"] for face in faces if face["side"]})
    data["walls"] = sorted({face["wall"] for face in faces if face["wall"]})
    return data


class _SectionFrame(NamedTuple):
    """What a face of a piece is told by, all in the frame of its profile."""

    section: "App.BoundBox"  # bounding box of the profile
    family: str  # section family of the profile
    thickness: float  # wall thickness of the profile (Thickness)
    planes: list  # (outward normal, offset along it) of each flat side face of the profile itself
    ends: tuple  # (ZMin, ZMax) of the piece: its ends A and B along the axis


def _section_frame(profile, box):
    """The _SectionFrame of a piece of ``profile`` whose bounding box in the frame of the profile is ``box``."""
    shape = _in_profile_frame(profile, profile, profile.Shape)
    planes = []
    for face in shape.Faces:
        if is_flat_face(face):
            normal = face_normal(face)
            if abs(normal.z) <= AXIS_TOLERANCE:
                planes.append((normal, normal.dot(face.CenterOfMass)))
    return _SectionFrame(shape.BoundBox, profile.Family, profile.Thickness, planes, (box.ZMin, box.ZMax))


def _face_role(face, frame):
    """{"role", "end", "side", "layer", "wall"[, "reason"]} of ``face`` of a piece, in the frame of its profile.

    ``frame`` is the _SectionFrame of the piece.
    """
    role = dict.fromkeys(FACE_FIELDS)
    section, family = frame.section, frame.family
    if is_flat_face(face):
        normal = face_normal(face)
        if abs(normal.z) > AXIS_TOLERANCE:
            end = _end_reached(face, normal, frame)
            if end is not None:
                return {**role, "role": "end", "end": end}
            # Looking along the axis inside the piece: a wall of a slot or a cutout.
            return {**role, "role": "cut", **_wall_holding(face, frame)}
        role["role"] = "side"
        for axis in (0, 1):
            if abs(normal[axis]) >= 1 - AXIS_TOLERANCE:
                sign = 1 if normal[axis] > 0 else -1
                side = SIDES[(axis, sign)]
                limit = (section.XMax, section.YMax) if sign > 0 else (section.XMin, section.YMin)
                outer = abs(face.CenterOfMass[axis] - limit[axis]) <= POSITION_TOLERANCE
                if not outer and not _on_profile(face, normal, frame):
                    return {**role, "role": "cut", "side": side, **_wall_holding(face, frame)}
                role.update(side=side, layer="outer" if outer else "inner")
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


def _end_reached(face, normal, frame):
    """The end ("A" or "B") the flat ``face`` looks to along the axis when it reaches that end of the piece, else None.

    A slot or a cutout away from the ends has walls looking along the axis too: they reach neither end.
    """
    box = face.optimalBoundingBox(False)
    low, high = frame.ends
    if normal.z < 0:
        return "A" if box.ZMin <= low + POSITION_TOLERANCE else None
    return "B" if box.ZMax >= high - POSITION_TOLERANCE else None


def _on_profile(face, normal, frame):
    """Whether the flat side ``face`` (outward ``normal``) lies on a side face of the profile, not on one a cut made."""
    offset = normal.dot(face.CenterOfMass)
    return any(
        (normal - other).Length <= AXIS_TOLERANCE and abs(offset - other_offset) <= POSITION_TOLERANCE
        for other, other_offset in frame.planes
    )


def _wall_holding(face, frame):
    """{"wall": the wall of a hollow rectangular section whose thickness holds the cut ``face``}, else a "reason"."""
    if frame.family not in WALLED_FAMILIES:
        return {"reason": f"{frame.family} section: round, open or custom, no walls"}
    if frame.family not in HOLLOW_FAMILIES:
        return {"reason": f"{frame.family} section: solid, a cut inside it is in no wall"}
    section, reach, center = frame.section, frame.thickness + POSITION_TOLERANCE, face.CenterOfMass
    walls = [
        wall
        for wall, inside in (
            ("top", center.y >= section.YMax - reach),
            ("bottom", center.y <= section.YMin + reach),
            ("right", center.x >= section.XMax - reach),
            ("left", center.x <= section.XMin + reach),
        )
        if inside
    ]
    if len(walls) == 1:
        return {"wall": walls[0]}
    return {"reason": "cut face in a corner or across the hollow of the section: no single wall"}
