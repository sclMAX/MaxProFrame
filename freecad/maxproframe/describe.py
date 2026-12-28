"""describe(): a document object in frame terms, as plain data for scripts and agents.

Headless: no GUI, no transaction, no recompute, nothing in the document changes.
"""

import itertools
import math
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
from freecad.maxproframe.bent_axis import PLACED_TOLERANCE, bent_axis
from freecad.maxproframe.cut_ends import _in_profile_frame
from freecad.maxproframe.drill_hole import (
    LAID_AXIS,
    MISSING_ELEMENT_PREFIX,
    _pattern,
    _plane_axes,
    offset_origin,
    pattern_count,
)
from freecad.maxproframe.extruded_cutout import _bent_regions, _middle, _run_under, cut_face
from freecad.maxproframe.profile_chain import is_bent, parallel
from freecad.maxproframe.trimmed_profile import (
    _container_placement,
    _path_frame,
    face_normal,
    in_frame_of,
    is_flat_face,
)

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
SEVERAL_REASON = "over several straights or bends of the piece: no one run or distance"
# Cosine of the angle within which a face looks as the side of the section it is swept from does: a rounded edge turns by
# more than a path with rounded coordinates.
SAME_LOOK = 0.99
# Points along each side of a face, among which one inside it is looked for.
FACE_SAMPLES = 5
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
    and trims. Each of the "holes" and "cutouts" of a bent piece also has "run" and "distance" (below): those of the
    point the pattern of a hole is measured from (its first hole at the point) and of the middle of the closed outlines
    of the sketch of a cutout, not of the copies of its pattern. Both are None when they cannot be told: an object in
    error or not recomputed, or a sketch with outlines in several runs.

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

    On a bent piece they are the same, told in the run (straight or bend) the element is in, laid out as a straight bar:
    the section is carried along the path without turning. So the outer and inner faces of a bend, curved, have the
    "side", "layer" and "wall" of the side of the section they are swept from. "nearest_end" goes by the length on the
    neutral axis; a closed piece has no ends. An element of a bent piece adds, always:

    - "run": {"index": its order from end A, from 0, "kind": "straight" or "bend"}; None for an element over several
      runs or where two of them meet;
    - "distance": mm from end A to its center on the neutral axis. The ends are those of the piece with OffsetA and
      OffsetB, before its bevels, miters and trims: what goes past end A is negative. None for an element over several
      runs, and all around a bend of a whole turn.

    A piece in error, or without its path, tells none of this: all is None, with a "reason".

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
    bent = _bent_piece(obj) if _is_piece(obj) else None
    if _is_piece(obj):
        result.update(_piece(obj, bent))
    elif obj.TypeId == "App::Link":
        linked = obj.LinkedObject
        result["linked"] = _ref(linked[0] if isinstance(linked, tuple) else linked)
    if subelement is not None:
        result["subelement"] = _subelement(obj, subelement, bent)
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


def _piece(obj, bent):
    """What ``obj`` adds as a piece; ``bent``: its _BentPiece, None on a straight one."""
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
    data.update(_cutouts_and_holes(obj, bent))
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


def _cutouts_and_holes(obj, bent):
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
        if bent is not None:
            (holes if _kind(item) == "DrillHole" else cutouts)[-1].update(bent.place_of(item))
    return {"cutouts": cutouts, "holes": holes}


def _center(shape):
    return shape.Point if isinstance(shape, Part.Vertex) else shape.CenterOfMass


def _subelement(obj, sub, bent):
    path, _, element = sub.rpartition(".")
    data = {"sub": sub, "type": re.match(r"[A-Za-z]+", element)[0]}
    data["center"] = _point(_container_placement(obj).multVec(_center(obj.getSubObject(sub))))
    owner = obj.getSubObject(path + ".", retType=1) if path else obj
    profile = get_profile_from_trimmedbody(owner) if _is_piece(owner) else None
    if profile is None or not is_profile(profile):
        return data
    if is_bent(profile):
        bent = bent if owner is obj else _bent_piece(owner)
        return {**data, "owner": _ref(owner), **bent.element(element, path)}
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
    data.update(_faces_around(shape, shape_element, path, lambda face: _face_role(face, frame)))
    return data


def _faces_around(shape, element, path, role):
    """{"faces", "end", "sides", "walls"} of an edge or vertex of ``shape``, from the ``role`` of each face it bounds."""
    # The faces are named as the element was: through the same path into a Part or link.
    prefix = f"{path}." if path else ""
    faces = []
    for face in shape.ancestorsOfType(element, Part.Face):
        index = next(i for i, other in enumerate(shape.Faces, 1) if other.isSame(face))
        faces.append({"sub": f"{prefix}Face{index}", **role(face)})
    ends = {face["end"] for face in faces if face["end"]}
    return {
        "faces": faces,
        "end": ends.pop() if len(ends) == 1 else None,
        "sides": sorted({face["side"] for face in faces if face["side"]}),
        "walls": sorted({face["wall"] for face in faces if face["wall"]}),
    }


class _SectionFrame(NamedTuple):
    """What a face of a piece is told by, all in the frame of its profile."""

    section: "App.BoundBox"  # bounding box of the profile
    family: str  # section family of the profile
    thickness: float  # wall thickness of the profile (Thickness)
    planes: list  # (outward normal, offset along it) of each flat side face of the profile itself
    ends: tuple  # (ZMin, ZMax) of the piece: its ends A and B along the axis
    tilt: float = AXIS_TOLERANCE
    near: float = POSITION_TOLERANCE


def _section_frame(profile, box):
    """The _SectionFrame of a piece of ``profile`` whose bounding box in the frame of the profile is ``box``."""
    shape = _in_profile_frame(profile, profile, profile.Shape)
    return _SectionFrame(shape.BoundBox, profile.Family, profile.Thickness, _side_planes(shape), (box.ZMin, box.ZMax))


def _side_planes(shape):
    """(outward normal, offset along it) of each flat side face of ``shape``, a bar along Z."""
    planes = []
    for face in shape.Faces:
        if is_flat_face(face):
            normal = face_normal(face)
            if abs(normal.z) <= AXIS_TOLERANCE:
                planes.append((normal, normal.dot(face.CenterOfMass)))
    return planes


def _face_role(face, frame):
    """{"role", "end", "side", "layer", "wall"[, "reason"]} of ``face`` of a piece, in the frame of its profile.

    ``frame`` is the _SectionFrame of the piece.
    """
    role = dict.fromkeys(FACE_FIELDS)
    section, family = frame.section, frame.family
    if is_flat_face(face):
        normal = face_normal(face)
        if abs(normal.z) > frame.tilt:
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
                outer = abs(face.CenterOfMass[axis] - limit[axis]) <= frame.near
                if not outer and not _on_profile(face, normal, frame):
                    return {**role, "role": "cut", "side": side, **_wall_holding(face, frame)}
                role.update(side=side, layer="outer" if outer else "inner")
                if family not in WALLED_FAMILIES:
                    return {**role, "reason": f"{family} section: round, open or custom, no walls"}
                # An inner face looks away from its wall, into the hollow.
                return {**role, "wall": SIDES[(axis, sign if outer else -sign)]}
        return {**role, "reason": "slanted face: it looks to no side or wall of the section"}
    axis = getattr(face.Surface, "Axis", None)
    if axis is None or axis.cross(Z).Length > frame.tilt:
        return {**role, "reason": "curved face across the axis (a hole or a cut): no end, side or wall"}
    box = face.BoundBox
    outer = (
        box.XMax >= section.XMax - frame.near
        or box.XMin <= section.XMin + frame.near
        or box.YMax >= section.YMax - frame.near
        or box.YMin <= section.YMin + frame.near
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
        return "A" if box.ZMin <= low + frame.near else None
    return "B" if box.ZMax >= high - frame.near else None


def _on_profile(face, normal, frame):
    """Whether the flat side ``face`` (outward ``normal``) lies on a side face of the profile, not on one a cut made."""
    offset = normal.dot(face.CenterOfMass)
    return any(
        (normal - other).Length <= frame.tilt and abs(offset - other_offset) <= frame.near
        for other, other_offset in frame.planes
    )


def _wall_holding(face, frame):
    """{"wall": the wall of a hollow rectangular section whose thickness holds the cut ``face``}, else a "reason"."""
    if frame.family not in WALLED_FAMILIES:
        return {"reason": f"{frame.family} section: round, open or custom, no walls"}
    if frame.family not in HOLLOW_FAMILIES:
        return {"reason": f"{frame.family} section: solid, a cut inside it is in no wall"}
    section, reach, center = frame.section, frame.thickness + frame.near, face.CenterOfMass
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


class _BentPiece:
    """A piece made from a bent profile, its elements told in the run (bent_axis.Stretch) they are in.

    ``path``: the BentAxis of its profile, worked out once; None when it cannot be told, with ``reason`` why.
    """

    def __init__(self, piece, profile):
        self.path, self.reason = None, None
        try:
            if profile.isValid():
                self.path = bent_axis(profile)
        except Exception as error:
            self.reason = f"{type(error).__name__}: {error}"
        broken = _in_error(piece)
        if broken is not None:
            self.reason = f"{broken.Label} is in error: its shape is the one it had before"
        elif (changed := _not_recomputed(piece)) is not None:
            self.reason = f"{changed.Label} was changed and not recomputed: the shape is the one before"
        if self.path is None or self.reason is not None:
            return
        self.shape = in_frame_of(profile, piece, piece.Shape)
        # A length of straight bar: what is told of the faces swept from its section is what is told of its own.
        self.bar = self.path.section.extrude(Z)
        self.frame = _SectionFrame(
            self.bar.BoundBox,
            profile.Family,
            profile.Thickness,
            _side_planes(self.bar),
            (-math.inf, math.inf),
            PLACED_TOLERANCE,
            self.path.slack,
        )

    def element(self, name, path):
        """What the element ``name`` of the piece adds to "subelement"; ``path``: that of its name into a Part or Link."""
        is_face = name.startswith("Face")
        if self.reason is not None:
            fields = dict.fromkeys(FACE_FIELDS) if is_face else {"faces": [], "end": None, "sides": [], "walls": []}
            return {"nearest_end": None, **fields, **_run_and_distance(), "reason": self.reason}
        self.ends = {} if self.path.closed else {end: self._end_faces(end) for end in "AB"}
        element = self.shape.getElement(name)
        fields = self._role(element) if is_face else _faces_around(self.shape, element, path, self._role)
        stretch, distance = self._place(element, fields["end"])
        if stretch is None and distance is None:
            fields.setdefault("reason", SEVERAL_REASON)
        run = _run_and_distance(self.path, stretch, distance)
        return {"nearest_end": self._nearest_end(distance), **fields, **run}

    def place_of(self, item):
        """{"run", "distance"} of the hole or cutout ``item`` of the piece."""
        if self.path is None or _not_recomputed(item) is not None or _in_error(item) is not None:
            return _run_and_distance()
        try:
            where = _hole_place if _kind(item) == "DrillHole" else _cutout_place
            return _run_and_distance(self.path, *where(item, self.path))
        except Exception:
            return _run_and_distance()

    def _end_faces(self, end):
        """[(face, how far (mm) past the end of its run it reaches, how square it is to the path)] of the flat faces
        that look out of the piece in the straight, or the bend, at its ``end``: the end itself and the walls of cuts.
        """
        stretches = self.path.stretches[:: 1 if end == "A" else -1]
        last, out, found = stretches[0], -1 if end == "A" else 1, []
        line = [last]
        if not last.run.bent:
            line = [
                *itertools.takewhile(lambda it: not it.run.bent and parallel(it.run.ahead, last.run.ahead), stretches)
            ]
        for face in filter(is_flat_face, self.shape.Faces):
            ahead = last.frame_at(last.distance_of(face.CenterOfMass)).Rotation.multVec(Z)
            square = face_normal(face).dot(ahead) * out
            if square <= PLACED_TOLERANCE or not any(
                self.path.holds(stretch, vertex.Point) for vertex in face.Vertexes for stretch in line
            ):
                continue
            # The ends of a loop may go into each other at its corner: the sides around each one tell its leg.
            around = (other for edge in face.Edges for other in self.shape.ancestorsOfType(edge, Part.Face))
            if not any(self._place(other, None)[0] in line for other in around if self._swept_from(other)):
                continue
            if last.run.bent:
                along = [last.distance_of(vertex.Point) - last.start for vertex in face.Vertexes]
            else:
                box = _moved(face, last.frame).optimalBoundingBox(False)
                along = [box.ZMin, box.ZMax]
            found.append((face, -min(along) if end == "A" else max(along) - last.length, square))
        return found

    def _reach(self, end):
        """How far (mm) the piece goes past its ``end`` before its bevels, miters and trims; negative short of it."""
        return max((past for _, past, _ in self.ends[end]), default=0)

    def _end_of(self, face):
        """The end of the piece the flat ``face`` is, "A" or "B", as _end_reached; None for a wall of a cut."""
        found = [
            (square, end)
            for end, faces in self.ends.items()
            for other, past, square in faces
            if other.isSame(face) and past >= self._reach(end) - self.frame.near
        ]
        return max(found)[1] if found else None

    def _role(self, face):
        """The _face_role of ``face`` with its run laid out as a straight bar."""
        end = self._end_of(face)
        if end is not None:
            return {**dict.fromkeys(FACE_FIELDS), "role": "end", "end": end}
        swept = self._swept_from(face)
        if swept is None:  # Made by a cut.
            center = face.CenterOfMass
            stretch = self.path.locate(center).stretch
            swept = _moved(face, stretch.frame_at(stretch.distance_of(center)))
        return _face_role(swept, self.frame)

    def _swept_from(self, face):
        """The side face of the bar that ``face`` of the piece is swept from; None for an end or one a cut made."""
        point = _point_on(face)
        normal = face.normalAt(*face.Surface.parameter(point))
        best, found = SAME_LOOK, None
        for stretch in self.path.stretches:
            if not self.path.holds(stretch, point):
                continue
            to_section = stretch.frame_at(stretch.distance_of(point)).inverse()
            laid, way = to_section.multVec(point), to_section.Rotation.multVec(normal)
            for side in self.bar.Faces:
                if side.distToShape(Part.Vertex(laid + Z * 0.5))[0] <= self.frame.near:
                    look = side.normalAt(*side.Surface.parameter(laid)).dot(way)
                    if look > best:
                        best, found = look, side
        return found

    def _place(self, element, end):
        """(Stretch, distance) of the center of ``element``, at the ``end`` of the piece or at none (None): (None, None)
        over several runs, (None, distance) where two of them meet."""
        path, center = self.path, _center(element)
        if end is not None:
            stretch = path.stretches[0 if end == "A" else -1]
            return stretch, stretch.distance_of(center)
        stretch = path.locate(_point_on(element)).stretch
        if isinstance(element, Part.Vertex) or path.lay_face(stretch, element) is None:
            stretch = path.locate(center).stretch  # Across the path: its center is in the section.
        elif self._goes_on(element, stretch):
            return None, None
        if stretch.run.bent and stretch.run.radius_of(center) <= self.frame.near:
            return stretch, None  # All around: its center is that of the bend.
        distance = stretch.distance_of(center)
        joints = [other.start for other in path.stretches[1:]] + ([0, path.length] if path.closed else [])
        meets = any(abs(distance - joint) <= self.frame.near for joint in joints)
        return None if meets else stretch, distance

    def _goes_on(self, element, stretch):
        """Whether ``element``, which goes along ``stretch``, goes on along the run before it or the one after it."""
        path = self.path
        index, count = path.stretches.index(stretch), len(path.stretches)
        for step in (-1, 1):
            if count == 1 or not (path.closed or 0 <= index + step < count):
                continue
            other = path.stretches[(index + step) % count]
            if self._reaches(element, stretch, step) and self._reaches(element, other, -step):
                return True
        return False

    def _reaches(self, element, stretch, way):
        """Whether ``element`` goes along ``stretch`` up to its start (``way`` -1) or to its end (1)."""
        laid = self.path.lay_face(stretch, element)
        if laid is None:
            return False
        # An edge of another run may cross the plane of an end of this one, far from it.
        held = [vertex.Point for vertex in laid.Vertexes if self.path.holds(stretch, stretch.place(vertex.Point))]
        along, first = [point.z for point in held], stretch.start - stretch.origin
        if not along or max(along) - min(along) <= self.frame.near:
            return False
        if way < 0:
            return min(along) <= first + self.frame.near
        return max(along) >= first + stretch.length - self.frame.near

    def _nearest_end(self, distance):
        """As on a straight piece, to the ends it has, cut or extended."""
        if distance is None or not self.ends:
            return None
        to_a, to_b = distance + self._reach("A"), self.path.length + self._reach("B") - distance
        return "A" if to_a <= to_b else "B"


def _bent_piece(piece):
    """The _BentPiece of ``piece``; None when it is straight or made from no profile."""
    profile = get_profile_from_trimmedbody(piece)
    return _BentPiece(piece, profile) if is_bent(profile) else None


def _in_error(piece):
    """The first object ``piece`` is made from, itself included, that is in error, or None."""
    return next((under for under in piece_stack(piece) if not under.isValid()), None)


def _not_recomputed(piece):
    """The first object ``piece`` depends on (its path, a sketch, a target), itself included, changed since the last
    recompute, or None."""
    return next((under for under in (piece, *piece.OutListRecursive) if "Touched" in under.State), None)


def _run_and_distance(path=None, stretch=None, distance=None):
    run = None
    if stretch is not None:
        run = {"index": path.stretches.index(stretch), "kind": "bend" if stretch.run.bent else "straight"}
    return {"run": run, "distance": None if distance is None else _number(distance)}


def _moved(shape, frame):
    """``shape`` as it is in ``frame``."""
    shape = shape.copy()
    shape.transformShape(frame.inverse().toMatrix())
    return shape


def _point_on(element):
    """A point of ``element`` near its center; of a face, not one of its border, where it may be tangent to the next."""
    center = _center(element)
    if isinstance(element, Part.Face):
        low_u, high_u, low_v, high_v = element.ParameterRange
        steps = [(step + 0.5) / FACE_SAMPLES for step in range(FACE_SAMPLES)]
        grid = [
            element.valueAt(low_u + (high_u - low_u) * u, low_v + (high_v - low_v) * v) for u in steps for v in steps
        ]
        near = [center, *sorted(grid, key=center.distanceToPoint)]
        inside = next((point for point in near if element.isInside(point, AXIS_TOLERANCE, True)), None)
        if inside is not None:
            return inside
    return element.distToShape(Part.Vertex(center))[1][0][0]


def _hole_place(hole, path):
    """(Stretch, distance) of the point the pattern of the drill ``hole`` is measured from, on a piece bent along
    ``path``. ``hole`` is recomputed: nothing is written on it."""
    face = hole.baseObject[1][0].removeprefix(MISSING_ELEMENT_PREFIX)
    if hole.ReferenceName != f"{face}/{hole.ReferenceVertex}":
        return None, None
    run, vertex, normal, extents, laid, _ = hole.Proxy._bent_reference(hole, path)
    centered = hole.CenterAlong, hole.CenterAcross
    along, across = _plane_axes(normal, LAID_AXIS, vertex, extents.CenterOfMass, *centered)
    point = offset_origin(laid, vertex, along, across, *centered) + along * hole.OffsetAlong.Value
    return run, run.origin + point.z


def _cutout_place(cutout, path):
    """(Stretch, distance) of the middle of the outlines of the sketch of ``cutout``, on a piece bent along ``path``;
    (None, None) without one, or with them in several runs."""
    _, face = cut_face(cutout)
    regions = _bent_regions(cutout, path, face)
    if not regions:
        return None, None
    middle = _middle(regions)
    run = _run_under(path, face, middle)
    if run is None or any(_run_under(path, face, region.CenterOfMass) is not run for region in regions):
        return None, None
    return run, run.distance_of(middle)
