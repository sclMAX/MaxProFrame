"""Drill Hole: round holes on a planar face of a profile, placed from a vertex of that face.

On a bent piece the face is that of a straight run or the flat side of a bend. Its run is laid out as a straight bar along
Z (bent_axis.Stretch.lay), its length that of the neutral axis: the holes are placed there and carried back.

A drill hole is a cutout without a sketch: it keeps ``baseObject`` and the profile data of a cutout,
so the cut list, the IDs and the trims treat it as one.
"""

import os
import re

import FreeCAD as App
import Part

from freecad.maxproframe._utils import (
    check_choice,
    check_subelement,
    get_childrens_from_extrudedcutout,
    get_profile_from_extrudedcutout,
    hide,
    is_extrudedcutout,
    is_foldedbar,
    is_profile,
    is_trimmedbody,
    name_and_label,
    resolve_object,
)
from freecad.maxproframe.bent_axis import PLACED_TOLERANCE, bent_face_problem, bent_path, not_a_side
from freecad.maxproframe.expression_fields import expression_of
from freecad.maxproframe.extruded_cutout import (
    REFERENCE_TOLERANCE,
    ExtrudedCutout,
    ViewProviderExtrudedCutout,
    _on_plane,
    axis_positions,
    bent_depth,
    cut_tools,
    cuts_nothing,
    idle_tools,
    keep_runs,
    restore_cut_length,
    runs_changed,
)
from freecad.maxproframe.ff_tools import ICONPATH, place_in_container_of, translate
from freecad.maxproframe.frameforge_exceptions import FrameForgeException
from freecad.maxproframe.profile import section_shift
from freecad.maxproframe.view_restore import restore_view

# Depth of a new drill hole: the wall under the face.
DEFAULT_CUT_TYPE = "One wall"
DEFAULT_DIAMETER = 10.0
DEFAULT_PITCH = 50.0
# Holes a pattern side adds, and holes a drill hole makes at most.
MAX_COUNT = 1000
MAX_HOLES = 1000
# Prefixes of the pattern properties: a count and a pitch on each side of the point, along and across.
PATTERN_SIDES = ("AlongBackward", "AlongForward", "AcrossBackward", "AcrossForward")
# Below this a component of a direction is zero.
TOLERANCE = 1e-9
# Prefix FreeCAD gives a linked element it cannot find any more after the linked shape changed.
MISSING_ELEMENT_PREFIX = "?"
# Axis of a run of a bent piece laid out as a straight bar (bent_axis.Stretch.lay).
LAID_AXIS = App.Vector(0, 0, 1)
# Distance (mm) a hole may be past the end of its run on a bent piece: rounding.
END_TOLERANCE = 1e-6
# Holes that drill nothing a warning gives the place of; it counts the rest.
IDLE_LISTED = 3


def bent_face_vertices(path, piece, face_name):
    """{vertex name: run (bent_axis.Stretch) of ``path``} of the vertices a hole on the face ``face_name`` of the bent
    ``piece`` can be placed from, and the run it is in then: that of the middle of the face when it has the vertex, else
    another one the face goes along. ValueError for a face that is no flat side.
    """
    problem = bent_face_problem(path, piece, face_name)
    if problem is not None:
        raise ValueError(problem)
    face = piece.Shape.getElement(face_name)
    normal, runs, found = face.normalAt(0, 0), path.runs_of(face), {}
    for index, vertex in enumerate(piece.Shape.Vertexes, 1):
        if _on_plane(face, normal, vertex.Point, path.slack):
            run = next((run for run in runs if path.holds(run, vertex.Point)), None)
            if run is not None:
                found[f"Vertex{index}"] = run
    return found


def bent_face_run(path, piece, face_name, vertex_name):
    """The run a hole on the face ``face_name`` of the bent ``piece`` is in when placed from ``vertex_name``.

    ValueError for a face that is no flat side and for a vertex off the plane of the face or in none of its runs.
    """
    found = bent_face_vertices(path, piece, face_name)
    return found[check_choice(vertex_name, found, _vertex_of(piece, face_name))]


def _vertex_of(piece, face_name):
    return f"vertex on the plane of {face_name} of {name_and_label(piece)}"


def _checked_face(selected_face, vertex, doc):
    """((object, (face name,)), vertex name) of ``selected_face`` and ``vertex`` once checked (``make_drill_hole``)."""
    selected_object, faces = selected_face
    selected_object = resolve_object(selected_object, doc)
    if not (is_profile(selected_object) or is_trimmedbody(selected_object) or is_extrudedcutout(selected_object)):
        raise ValueError(translate("MaxProFrame", "{} is not a profile").format(selected_object.Label))
    path = bent_path(selected_object)
    faces = [faces] if isinstance(faces, str) else list(faces)
    if len(faces) != 1:
        raise ValueError(f"expected one face name such as 'Face3', got {faces}")
    face = check_subelement(selected_object, faces[0], "Face")
    vertex = check_subelement(selected_object, vertex, "Vertex")
    if path is not None:
        bent_face_run(path, selected_object, face, vertex)
        return (selected_object, (face,)), vertex
    shape = selected_object.Shape
    face_shape = shape.getElement(face)
    if not isinstance(face_shape.Surface, Part.Plane):
        # Made as before: its recompute fails with the reason (DrillHole.reference).
        return (selected_object, (face,)), vertex
    normal = face_shape.normalAt(0, 0)
    on_plane = [
        f"Vertex{index}" for index, found in enumerate(shape.Vertexes, 1) if _on_plane(face_shape, normal, found.Point)
    ]
    check_choice(vertex, on_plane, _vertex_of(selected_object, face))
    return (selected_object, (face,)), vertex


def make_drill_hole(selected_face: "tuple", vertex: str, *, doc: "App.Document | None" = None) -> "App.DocumentObject":
    """A drill hole on the face ``selected_face`` placed from ``vertex``.

    ``selected_face``: (object or its Name in ``doc``, by default the active document; "Face3" or ("Face3",)), a
    planar face of a profile, or of a trim, cutout or drill hole made from one. ``vertex``: "Vertex5", a vertex of
    that object on the plane of the face (a corner of the face, or of another face in its plane). The hole is
    ``DEFAULT_DIAMETER`` mm across, at the vertex until its offsets (mm) are set. It is in the folder or Part/Body
    holding the object of the face. ValueError, before anything is made, for a Name in no object, an object that is
    no profile, more than one face name, a sub-element that is not one or a vertex off the plane of a planar face
    (the message names the valid ones). A face that is not planar is made, and its recompute fails with the reason.
    A bent piece takes holes on the flat sides of its straight runs and of its bends, placed from a vertex in the same
    run and measured along the neutral axis; ValueError for a curved face, an end or a piece in error. No
    transaction, no recompute.
    """
    selected_face, vertex = _checked_face(selected_face, vertex, doc)
    selected_object = selected_face[0]
    obj = selected_object.Document.addObject("Part::FeaturePython", f"{selected_object.Name}_Dh")
    # Named after the object, labelled after its label, as cutouts are (_Ex).
    obj.Label = f"{selected_object.Label}_Dh"
    obj.addExtension("Part::AttachExtensionPython")
    # Placed before it links to its base, so the Part does not drag in what the base links to.
    place_in_container_of(obj, selected_object)
    DrillHole(obj, selected_face, vertex)
    if getattr(obj, "ViewObject", None) is not None:
        ViewProviderDrillHole(obj.ViewObject)
    return obj


def _inward(direction, vertex, center):
    """``direction``, or its opposite, so that it points from ``vertex`` into the face at ``center``."""
    return -direction if (center - vertex).dot(direction) < -TOLERANCE else direction


def face_axes(face, axis, vertex, center_along=False, center_across=False):
    """(along, across) unit directions the offsets go in on ``face`` (see _plane_axes).

    ``along`` follows the profile ``axis``; ``across`` is square to it on the face.
    """
    return _plane_axes(face.normalAt(0, 0), axis, vertex, face.CenterOfMass, center_along, center_across)


def _plane_axes(normal, axis, vertex, center, center_along=False, center_across=False):
    """(along, across) unit directions the offsets go in on the plane of ``normal``.

    A direction measured from ``vertex`` points from it to ``center``, into the face. A centered one
    (``center_along``, ``center_across``) is fixed whatever the vertex: along toward the end of the
    path of the profile, across ``normal`` x that along.
    """
    along = axis - normal * axis.dot(normal)
    if along.Length < TOLERANCE:
        raise FrameForgeException(translate("MaxProFrame", "Drill Hole: the face is square to the profile axis."))
    along.normalize()
    across = normal.cross(along)
    # A profile is attached at the end of its path and extruded back to its start: its path runs against
    # its ``axis``.
    path = -along
    return (
        path if center_along else _inward(along, vertex, center),
        normal.cross(path) if center_across else _inward(across, vertex, center),
    )


def _middle_shift(face, vertex, direction):
    """Distance along ``direction`` from ``vertex`` to the middle of the extent of ``face``; 0 without a face."""
    if face is None or not face.Vertexes:
        return 0.0
    distances = [(point.Point - vertex).dot(direction) for point in face.Vertexes]
    return (min(distances) + max(distances)) / 2


def offset_origin(face, vertex, along, across, center_along, center_across):
    """Point the offsets are measured from: ``vertex``, moved to the middle of ``face`` along and/or across."""
    origin = vertex
    if center_along:
        origin = origin + along * _middle_shift(face, vertex, along)
    if center_across:
        origin = origin + across * _middle_shift(face, vertex, across)
    return origin


def bent_face_origin(path, run, face, vertex, center_along, center_across):
    """As ``offset_origin`` for the point ``vertex`` of ``face``, in the ``run`` of a piece bent along ``path``: in the
    middle of what of the face is in the run, along on the neutral axis."""
    laid, vertex = path.lay_face(run, face), run.lay(vertex)
    normal = run.frame.Rotation.inverted().multVec(face.normalAt(0, 0))
    axes = _plane_axes(normal, LAID_AXIS, vertex, laid.CenterOfMass, center_along, center_across)
    return run.place(offset_origin(laid, vertex, *axes, center_along, center_across))


def _add_reference_anchor(obj, shift=None):
    """Give ``obj`` the anchor shift of its section when the reference was taken, unless it has it."""
    if hasattr(obj, "ReferenceAnchor"):
        return
    obj.addProperty(
        "App::PropertyVector",
        "ReferenceAnchor",
        "DrillHole",
        translate("MaxProFrame", "Where the anchor put the section when the reference was taken, local to the profile"),
    )
    obj.setEditorMode("ReferenceAnchor", ["ReadOnly", "Hidden"])
    if shift is not None:
        obj.ReferenceAnchor = shift


def _add_reference_side(obj, side):
    """Give ``obj`` the end of its face the reference vertex was on when the reference was taken, unless it has it."""
    if hasattr(obj, "ReferenceSide"):
        return
    obj.addProperty(
        "App::PropertyFloat",
        "ReferenceSide",
        "DrillHole",
        translate("MaxProFrame", "End of the face along the profile the reference vertex was on: 1, -1 or 0"),
    )
    obj.setEditorMode("ReferenceSide", ["ReadOnly", "Hidden"])
    obj.ReferenceSide = side


def _set_reference_run(obj, run):
    """Give ``obj``, a hole on a bent piece, the ``run`` its reference is in: its index from end A."""
    if not hasattr(obj, "ReferenceRun"):
        obj.addProperty(
            "App::PropertyInteger",
            "ReferenceRun",
            "DrillHole",
            translate("MaxProFrame", "Straight or bend of the bent piece the reference is on, from 0 at its end A"),
        )
        obj.setEditorMode("ReferenceRun", ["ReadOnly", "Hidden"])
    obj.ReferenceRun = run


def _side(point, face, axis):
    """1 or -1 when ``point`` is on the end of ``face`` along ``axis`` or on the other one; 0 in its middle."""
    shift = (point - face.CenterOfMass).dot(axis)
    return 0.0 if abs(shift) <= REFERENCE_TOLERANCE else (1.0 if shift > 0 else -1.0)


def _follow_along(face, point, axis, side, slack=0):
    """Point of the vertex of ``face`` the reference vertex at ``point`` slid to along ``axis``, or None.

    An end of the piece moved along the profile (a longer or shorter piece, another trim): the vertex is on
    the line through ``point`` along ``axis``, at the end ``side`` of the face; the outermost one there. Without
    a side, the vertex on the line nearest ``point``.
    """
    on_line = [
        vertex.Point
        for vertex in face.Vertexes
        if (vertex.Point - point).cross(axis).Length <= REFERENCE_TOLERANCE + slack
    ]
    if side:
        ends = [candidate for candidate in on_line if _side(candidate, face, axis) == side]
        return max(ends, key=lambda candidate: candidate.dot(axis) * side, default=None)
    return min(on_line, key=lambda candidate: candidate.distanceToPoint(point), default=None)


def _add_center_properties(obj):
    """Add CenterAlong and CenterAcross, off, when ``obj`` has not got them."""
    for name, tip in (
        ("CenterAlong", translate("MaxProFrame", "Measure the offset along from the middle of the face length")),
        ("CenterAcross", translate("MaxProFrame", "Measure the offset across from the middle of the face width")),
    ):
        if not hasattr(obj, name):
            obj.addProperty("App::PropertyBool", name, "DrillHole", tip)
            setattr(obj, name, False)


def _pattern_tips():
    """{property: tooltip} of the pattern properties, in the order they are added."""
    return {
        "AlongBackwardCount": translate("MaxProFrame", "Number of holes backward of the point, along the profile"),
        "AlongBackwardPitch": translate(
            "MaxProFrame", "Distance between the holes backward of the point, along the profile"
        ),
        "AlongForwardCount": translate("MaxProFrame", "Number of holes forward of the point, along the profile"),
        "AlongForwardPitch": translate(
            "MaxProFrame", "Distance between the holes forward of the point, along the profile"
        ),
        "AcrossBackwardCount": translate("MaxProFrame", "Number of holes backward of the point, across the profile"),
        "AcrossBackwardPitch": translate(
            "MaxProFrame", "Distance between the holes backward of the point, across the profile"
        ),
        "AcrossForwardCount": translate("MaxProFrame", "Number of holes forward of the point, across the profile"),
        "AcrossForwardPitch": translate(
            "MaxProFrame", "Distance between the holes forward of the point, across the profile"
        ),
        "HoleAtPoint": translate("MaxProFrame", "Drill a hole at the point the offsets give"),
    }


def _add_pattern_properties(obj):
    """Add the pattern properties ``obj`` has not got: no count on any side, a hole at the point."""
    for name, tip in _pattern_tips().items():
        if hasattr(obj, name):
            continue
        if name.endswith("Count"):
            obj.addProperty("App::PropertyIntegerConstraint", name, "DrillHole", tip)
            setattr(obj, name, (0, 0, MAX_COUNT, 1))
        elif name.endswith("Pitch"):
            obj.addProperty("App::PropertyLength", name, "DrillHole", tip)
            setattr(obj, name, DEFAULT_PITCH)
        else:
            obj.addProperty("App::PropertyBool", name, "DrillHole", tip)
            setattr(obj, name, True)


def _migrate_count_pitch(obj):
    """Turn the Count and Pitch of a drill hole saved by 1.5.0 into holes forward along (S4).

    Count holes from the point, Pitch apart, are the hole at the point and Count - 1 forward. An
    expression on Pitch moves to AlongForwardPitch, one on Count becomes ``(expression) - 1`` on
    AlongForwardCount. Count and Pitch are then removed.
    """
    if not (hasattr(obj, "Count") and hasattr(obj, "Pitch")) or hasattr(obj, "AlongForwardCount"):
        return
    count, pitch = obj.Count, obj.Pitch.Value
    expressions = {path.lstrip("."): expression for path, expression in obj.ExpressionEngine}
    _add_pattern_properties(obj)
    obj.AlongForwardCount = max(count - 1, 0)
    obj.AlongForwardPitch = pitch
    for old, new, expression in (
        ("Pitch", "AlongForwardPitch", expressions.get("Pitch")),
        ("Count", "AlongForwardCount", f"({expressions['Count']}) - 1" if expressions.get("Count") else None),
    ):
        if expressions.get(old):
            obj.setExpression(old, None)
        if expression:
            obj.setExpression(new, expression)
        obj.removeProperty(old)


def _pattern(fp):
    """(hole at the point, {side: (count, pitch)}) of the drill hole ``fp``.

    A drill hole saved with Count and Pitch has not got the pattern until it is restored: the same holes.
    """
    if not hasattr(fp, "AlongForwardCount") and hasattr(fp, "Count"):
        sides = {side: (0, 0.0) for side in PATTERN_SIDES}
        sides["AlongForward"] = (max(fp.Count - 1, 0), fp.Pitch.Value)
        return True, sides
    return fp.HoleAtPoint, {
        side: (getattr(fp, f"{side}Count"), getattr(fp, f"{side}Pitch").Value) for side in PATTERN_SIDES
    }


def _pattern_axes(at_point, sides):
    """(along, across) positions of the pattern ``sides``, ([], []) when it has no hole at all.

    An axis without holes still holds the point's line (position 0) for the holes of the other axis.
    """
    along = axis_positions(sides["AlongBackward"], sides["AlongForward"], at_point)
    across = axis_positions(sides["AcrossBackward"], sides["AcrossForward"], at_point)
    if not along and not across:
        return [], []
    return along or [0.0], across or [0.0]


def pattern_count(at_point, sides):
    """Number of holes of the pattern, as pattern_positions makes them: 0 when it has none.

    Not limited to MAX_HOLES, which pattern_positions refuses.
    """
    along, across = _pattern_axes(at_point, sides)
    return len(along) * len(across)


def pattern_positions(at_point, sides):
    """(along, across) positions of the holes from the point: every combination of one along and one across.

    An axis without holes still holds the point's line (position 0) for the holes of the other axis.
    Raise when there is no hole at all or more than MAX_HOLES.
    """
    along, across = _pattern_axes(at_point, sides)
    if not along:
        raise FrameForgeException(
            translate(
                "MaxProFrame", "Drill Hole: no hole to drill. Check Hole at the point or set a count in the pattern."
            )
        )
    total = len(along) * len(across)
    if total > MAX_HOLES:
        raise FrameForgeException(
            translate("MaxProFrame", "Drill Hole: the pattern makes {} holes, at most {}.").format(total, MAX_HOLES)
        )
    return [(a, b) for b in across for a in along]


def _element(elements, name, prefix):
    """The element ``name`` (``prefix`` and a number from 1) of ``elements``, or None when there is none."""
    number = name[len(prefix) :]
    if name.startswith(prefix) and number.isdigit() and 1 <= int(number) <= len(elements):
        return elements[int(number) - 1]
    return None


def _name_now(elements, name, prefix, same):
    """``name`` when its element of ``elements`` is ``same``, else the name of the first that is, or None."""
    named = _element(elements, name, prefix)
    if named is not None and same(named):
        return name
    return next((f"{prefix}{index}" for index, element in enumerate(elements, 1) if same(element)), None)


def _resolve_vertex(shape, name, point, slack=0):
    """The point of vertex ``name`` of ``shape`` when it is at ``point``, else of the nearest vertex at ``point``.

    None when no vertex of ``shape`` is at ``point`` any more.
    """
    named = _element(shape.Vertexes, name, "Vertex")
    if named is not None and named.Point.distanceToPoint(point) <= REFERENCE_TOLERANCE + slack:
        return named.Point
    nearest = min(shape.Vertexes, key=lambda vertex: vertex.Point.distanceToPoint(point), default=None)
    if nearest is not None and nearest.Point.distanceToPoint(point) <= REFERENCE_TOLERANCE + slack:
        return nearest.Point
    return None


def _resolve_face(shape, name, normal, point, usable=lambda face: True, slack=0):
    """Face ``name`` of ``shape`` when it is on the reference plane, else the nearest face on it, else None.

    Only the faces that are ``usable`` count.
    """
    named = _element(shape.Faces, name, "Face")
    if named is not None and _on_plane(named, normal, point, slack) and usable(named):
        return named
    faces = [face for face in shape.Faces if _on_plane(face, normal, point, slack) and usable(face)]
    return min(faces, key=lambda face: face.distToShape(Part.Vertex(point))[0], default=None)


def _profile_axis(profile):
    """Direction ``profile`` is extruded along: its local Z."""
    return profile.Placement.Rotation.multVec(App.Vector(0, 0, 1))


def _hole_centers(fp, vertex, normal, axis, center, face):
    """Centers of the holes of ``fp`` on the plane of ``normal`` (see DrillHole.centers), on a bar along ``axis``."""
    # A drill hole saved before the centers has not got them until it is restored.
    center_along, center_across = getattr(fp, "CenterAlong", False), getattr(fp, "CenterAcross", False)
    along, across = _plane_axes(normal, axis, vertex, center, center_along, center_across)
    origin = offset_origin(face, vertex, along, across, center_along, center_across)
    point = origin + along * fp.OffsetAlong.Value + across * fp.OffsetAcross.Value
    return [point + along * a + across * b for a, b in pattern_positions(*_pattern(fp))]


def _other_runs(piece):
    return FrameForgeException(
        translate(
            "MaxProFrame",
            "Drill Hole: the path of {} has other straights and bends now. Pick the face and the vertex of the hole again.",
        ).format(piece.Label)
    )


def _run_gone():
    return FrameForgeException(
        translate(
            "MaxProFrame",
            "Drill Hole: the straight or bend the hole was on is gone. Pick its face and its vertex again.",
        )
    )


def _drills_nothing(piece, holes):
    """The error of a drill hole when none of its ``holes``, how many it makes, takes anything off ``piece``."""
    if holes == 1:
        message = translate(
            "MaxProFrame",
            "Drill Hole: there is nothing of {} to drill there: check the offsets, the face and the vertex.",
        ).format(piece.Label)
    else:
        message = translate(
            "MaxProFrame", "Drill Hole: none of the {} holes drills anything of {}: check the offsets and the pattern."
        ).format(holes, piece.Label)
    return FrameForgeException(message)


def _idle_warning(fp, idle):
    """The warning of ``fp`` when only its holes ``idle``, by their place in the pattern, take nothing off its piece."""
    positions = pattern_positions(*_pattern(fp))
    # Plus 0.0: no "-0".
    places = ", ".join("({:g}, {:g})".format(*(value + 0.0 for value in positions[at])) for at in idle[:IDLE_LISTED])
    counts = fp.baseObject[0].Label, len(idle), len(positions), places
    if len(idle) > IDLE_LISTED:
        return translate(
            "MaxProFrame",
            "Holes that drill nothing of {}: {} of {}. Along and across from the point: {} mm, and {} more.",
        ).format(*counts, len(idle) - IDLE_LISTED)
    return translate(
        "MaxProFrame", "Holes that drill nothing of {}: {} of {}. Along and across from the point: {} mm."
    ).format(*counts)


def _builds_on(obj, base):
    """Whether ``obj`` is a cutout or a trim made from ``base``."""
    if is_extrudedcutout(obj):
        return bool(obj.baseObject) and obj.baseObject[0] == base
    return is_trimmedbody(obj) and obj.TrimmedBody == base


def _show_unless_built_on(base, left_by):
    """Show ``base`` again once ``left_by`` no longer cuts it, unless another cutout or trim builds on it."""
    if getattr(base, "ViewObject", None) is None or base.Document is None:
        return
    if any(_builds_on(obj, base) for obj in base.InList if obj != left_by):
        return
    base.ViewObject.Visibility = True


def _relabel(fp, left, base):
    """Label ``fp`` after ``base`` when it still has the label it got from ``left``; a user label stays."""
    # FreeCAD may number a duplicate label: Profile_Dh001.
    if re.fullmatch(re.escape(f"{left.Label}_Dh") + r"\d*", fp.Label):
        fp.Label = f"{base.Label}_Dh"


def _is_recomputing(obj):
    """Whether ``obj`` itself is recomputed now, with its document or on its own: what else changes a link while the
    document recomputes (an expression, a script) is a pick."""
    return "Recompute" in obj.State


def _reference_name(face, vertex):
    """What ReferenceName says of a reference taken from ``face`` and ``vertex``."""
    return f"{face.removeprefix(MISSING_ELEMENT_PREFIX)}/{vertex}"


class DrillHole(ExtrudedCutout):
    def __init__(self, obj, selected_face, vertex):
        super().__init__(obj, None, selected_face)
        obj.setEditorMode("Sketch", 2)
        obj.CutType = DEFAULT_CUT_TYPE
        obj.addProperty(
            "App::PropertyString",
            "ReferenceVertex",
            "DrillHole",
            translate("MaxProFrame", "Vertex of the face the hole is placed from"),
        ).ReferenceVertex = vertex
        obj.addProperty(
            "App::PropertyDistance",
            "OffsetAlong",
            "DrillHole",
            translate(
                "MaxProFrame",
                "Distance from the picked point to the pattern origin (the hole at the point), along the profile",
            ),
        )
        obj.addProperty(
            "App::PropertyDistance",
            "OffsetAcross",
            "DrillHole",
            translate(
                "MaxProFrame",
                "Distance from the picked point to the pattern origin (the hole at the point), across the profile",
            ),
        )
        obj.addProperty(
            "App::PropertyLength", "Diameter", "DrillHole", translate("MaxProFrame", "Hole diameter")
        ).Diameter = DEFAULT_DIAMETER
        _add_pattern_properties(obj)
        # Snapshot of the reference, local to the profile, taken from the face and vertex named ReferenceName.
        for name, kind, tip in (
            (
                "ReferencePoint",
                "App::PropertyVector",
                translate("MaxProFrame", "Reference vertex position, local to the profile"),
            ),
            (
                "ReferenceNormal",
                "App::PropertyVector",
                translate("MaxProFrame", "Reference face normal, local to the profile"),
            ),
            (
                "ReferenceName",
                "App::PropertyString",
                translate("MaxProFrame", "Face and vertex the reference was taken from"),
            ),
        ):
            obj.addProperty(kind, name, "DrillHole", tip)
            obj.setEditorMode(name, ["ReadOnly", "Hidden"])
        _add_reference_anchor(obj)
        obj.addProperty(
            "App::PropertyString",
            "ReferenceWarning",
            "DrillHole",
            translate(
                "MaxProFrame",
                "Set when the reference vertex is gone and the hole kept its place, or some of its holes drill nothing",
            ),
        )
        obj.setEditorMode("ReferenceWarning", 1)
        _add_center_properties(obj)

    def add_pattern_properties(self, obj):
        """None of a cutout's: a drill hole has its own pattern, in its DrillHole group (_add_pattern_properties)."""

    def onDocumentRestored(self, obj):
        """Drill holes saved before CenterAlong and CenterAcross gain them off: measured from their vertex.

        Drill holes saved with Count and Pitch (1.5.0) get the same holes as a pattern; any other one
        gains the pattern properties it lacks: one hole at the point.
        """
        _add_center_properties(obj)
        _migrate_count_pitch(obj)
        _add_pattern_properties(obj)
        # Saved before ReferenceAnchor: the snapshot was taken with the anchor the profile is saved with. Read
        # it now, before an edit of the anchor recomputes the hole.
        profile = get_profile_from_extrudedcutout(obj) if obj.baseObject else None
        if profile is not None:
            _add_reference_anchor(obj, section_shift(profile))
            # Saved before ReferenceSide: the shape is still the one the snapshot matches. Read the end of the face
            # the vertex is on now, before an edit moves it; when it cannot be read, a recompute reads it.
            if not hasattr(obj, "ReferenceSide") and obj.ReferenceName:
                try:
                    point, normal, face = self._snapshot(obj, profile)[:3]
                except Exception:  # noqa: BLE001 - a base not restored yet: read on recompute.
                    face = None
                if face is not None:
                    _add_reference_side(obj, _side(point, face, _profile_axis(profile)))
        # Saved before the tape length: the length of the piece it cuts, as a cutout gets it.
        restore_cut_length(obj)
        restore_view(obj)

    def onBeforeChange(self, fp, prop):
        if prop == "baseObject" and fp.baseObject:
            # A name, not the object: the proxy is saved with the document.
            self._left_base = fp.baseObject[0].Name
            self._left_face = fp.baseObject[1][0] if fp.baseObject[1] else ""

    def onChanged(self, fp, prop):
        super().onChanged(fp, prop)
        if prop == "baseObject":
            name, face = getattr(self, "_left_base", None), getattr(self, "_left_face", None)
            self._left_base = self._left_face = None
            left = fp.Document.getObject(name) if name else None
            if left is not None and (not fp.baseObject or fp.baseObject[0] != left):
                _show_unless_built_on(left, fp)
                if fp.baseObject:
                    _relabel(fp, left, fp.baseObject[0])
            elif left is not None and face and fp.baseObject[1] and _is_recomputing(left):
                self._face_renamed(fp, face)

    def _face_renamed(self, fp, left):
        """FreeCAD gave the face of ``fp``, ``left`` until now, another name as it recomputed what is under it: the
        reference is still the one it was. Only what the user picks, or a script, takes a new one (``reference``)."""
        if getattr(fp, "ReferenceName", "") == _reference_name(left, fp.ReferenceVertex):
            fp.ReferenceName = _reference_name(fp.baseObject[1][0], fp.ReferenceVertex)

    def _snapshot(self, fp, profile):
        """(point, normal, face or None, shape) of the snapshot of ``fp`` on its base shape as it is now."""
        selected_object, (face_name, *_) = fp.baseObject
        shape = selected_object.Shape
        placement = profile.Placement
        # The anchor moves the section, not the profile: the snapshot moves with the section.
        point = placement.multVec(fp.ReferencePoint + section_shift(profile) - fp.ReferenceAnchor)
        normal = placement.Rotation.multVec(fp.ReferenceNormal)
        face = _resolve_face(shape, face_name.removeprefix(MISSING_ELEMENT_PREFIX), normal, point)
        return point, normal, face, shape

    def reference(self, fp):
        """(vertex point, face normal, face center, face or None) the holes are placed from.

        A face or vertex other than the snapshot's (a new hole, or picked by the user) takes a new
        snapshot. Otherwise the snapshot is found again on the base shape: the named vertex, else
        the vertex now at its place, else the vertex it slid to when an end of the piece moved along
        the profile; when none is, the hole keeps the snapshot and warns.
        """
        profile = get_profile_from_extrudedcutout(fp)
        # A new drill hole, or one whose profile could not be read on opening: the anchor it has now.
        _add_reference_anchor(fp, section_shift(profile))
        selected_object, (face_name, *_) = fp.baseObject
        # A face FreeCAD lost track of after an edit of the base is named "?Face3": it is still the
        # face of the snapshot, found again below from its plane.
        face_name = face_name.removeprefix(MISSING_ELEMENT_PREFIX)
        shape = selected_object.Shape
        placement = profile.Placement
        name = f"{face_name}/{fp.ReferenceVertex}"
        if fp.ReferenceName != name:
            face = shape.getElement(face_name)
            if not isinstance(face.Surface, Part.Plane):
                raise FrameForgeException(
                    translate("MaxProFrame", "Drill Hole: {} of {} is not planar.").format(
                        face_name, selected_object.Label
                    )
                )
            vertex = shape.getElement(fp.ReferenceVertex).Point
            normal = face.normalAt(0, 0)
            local = placement.inverse().multVec(vertex), placement.Rotation.inverted().multVec(normal)
            self._take(fp, name, *local, section_shift(profile), _side(vertex, face, _profile_axis(profile)))
            if hasattr(fp, "ReferenceRun"):  # The piece was bent.
                fp.ReferenceRun = 0
            keep_runs(fp, None)
            return vertex, normal, face.CenterOfMass, face
        if runs_changed(fp, None, True):
            raise _other_runs(selected_object)
        point, normal, face, shape = self._snapshot(fp, profile)
        vertex = _resolve_vertex(shape, fp.ReferenceVertex, point)
        if vertex is None and face is not None:
            axis = _profile_axis(profile)
            # Taken before ReferenceSide and not read on opening: the end the snapshot is on now.
            _add_reference_side(fp, _side(point, face, axis))
            vertex = _follow_along(face, point, axis, fp.ReferenceSide)
        if vertex is None or face is None:
            self._warn(fp, translate("MaxProFrame", "The reference vertex changed: check the hole."))
        else:
            self._warn(fp, "")
            self._keep_names(fp, face, vertex)
        center = face.CenterOfMass if face is not None else shape.BoundBox.Center
        return (vertex if vertex is not None else point), normal, center, face

    def _keep_names(self, fp, face, vertex, slack=0):
        """Give ``fp`` the names ``face`` and the vertex at ``vertex``, its reference, have now: what it links is where it
        is measured from, and another name is always a pick. What an expression says stays."""
        piece, (linked, *_) = fp.baseObject
        shape = piece.Shape
        name = _name_now(shape.Faces, linked, "Face", face.isSame)
        if name not in (None, linked) and expression_of(fp, "baseObject") is None:
            fp.baseObject = (piece, [name])
        name = _name_now(
            shape.Vertexes,
            fp.ReferenceVertex,
            "Vertex",
            lambda found: found.Point.distanceToPoint(vertex) <= REFERENCE_TOLERANCE + slack,
        )
        if name not in (None, fp.ReferenceVertex) and expression_of(fp, "ReferenceVertex") is None:
            fp.ReferenceVertex = name
        name = _reference_name(fp.baseObject[1][0], fp.ReferenceVertex)
        if fp.ReferenceName != name:
            fp.ReferenceName = name

    def _take(self, fp, name, point, normal, anchor, side):
        """Take a new snapshot: the ``point`` and ``normal`` of ``name``, local to the profile or laid out with it."""
        fp.ReferencePoint = point
        fp.ReferenceNormal = normal
        fp.ReferenceName = name
        fp.ReferenceAnchor = anchor
        _add_reference_side(fp, side)
        fp.ReferenceSide = side
        self._warn(fp, "")

    def _bent_reference(self, fp, path):
        """(run, vertex point, face normal, extents, face or None) of a hole on a piece bent along ``path``, laid out
        with the run it is in (Stretch.lay), as ``reference`` gives them on a straight one, and the face as it is or
        None. ``extents``: the face, or all there is of the piece in the run without one.

        The snapshot is that of the layout and the run is kept with it, ReferenceRun; a hole made on a straight bar has
        its snapshot local to the profile, which is the layout of the first run.
        """
        anchor = section_shift(get_profile_from_extrudedcutout(fp))
        _add_reference_anchor(fp, anchor)
        piece, (face_name, *_) = fp.baseObject
        face_name = face_name.removeprefix(MISSING_ELEMENT_PREFIX)
        shape = piece.Shape
        name = f"{face_name}/{fp.ReferenceVertex}"
        if fp.ReferenceName != name:
            try:
                run = bent_face_run(path, piece, face_name, fp.ReferenceVertex)
            except ValueError as problem:
                raise FrameForgeException(str(problem)) from problem
            face = shape.getElement(face_name)
            vertex = run.lay(shape.getElement(fp.ReferenceVertex).Point)
            normal = run.frame.Rotation.inverted().multVec(face.normalAt(0, 0))
            laid = path.lay_face(run, face)
            self._take(fp, name, vertex, normal, anchor, _side(vertex, laid, LAID_AXIS))
            _set_reference_run(fp, path.stretches.index(run))
            keep_runs(fp, path)
            return run, vertex, normal, laid, laid, face
        if runs_changed(fp, path, True):
            raise _other_runs(piece)
        run = path.stretches[getattr(fp, "ReferenceRun", 0)]
        point, normal = fp.ReferencePoint + anchor - fp.ReferenceAnchor, App.Vector(fp.ReferenceNormal)
        outward = run.frame.Rotation.multVec(normal)
        across = abs(normal.dot(LAID_AXIS)) > PLACED_TOLERANCE
        if across or (run.run.bent and run.run.axis.cross(outward).Length > PLACED_TOLERANCE):
            raise FrameForgeException(not_a_side(piece, face_name, not across))
        place = run.place(point)
        face = _resolve_face(
            shape, face_name, outward, place, lambda found: path.lay_face(run, found) is not None, path.slack
        )
        laid = path.lay_face(run, face) if face is not None else None
        vertex = _resolve_vertex(shape, fp.ReferenceVertex, place, path.slack)
        vertex = run.lay(vertex) if vertex is not None and path.holds(run, vertex) else None
        if vertex is None and laid is not None:
            _add_reference_side(fp, _side(point, laid, LAID_AXIS))
            vertex = _follow_along(laid, point, LAID_AXIS, fp.ReferenceSide, path.slack)
        lost = vertex is None or laid is None
        self._warn(fp, translate("MaxProFrame", "The reference vertex changed: check the hole.") if lost else "")
        if not lost:
            self._keep_names(fp, face, run.place(vertex), path.slack)
        around = laid or path.lay_face(run, shape)
        if around is None:  # A trim left nothing of the run.
            raise _run_gone()
        return run, (vertex if vertex is not None else point), normal, around, laid, face

    def _warn(self, fp, warning):
        """Keep ``warning``, "" for none, in ``fp``; the Report view gets it once, until it changes."""
        if warning and warning not in fp.ReferenceWarning.split("\n"):
            App.Console.PrintWarning(f"{fp.Label}: {warning}\n")
        if fp.ReferenceWarning != warning:
            fp.ReferenceWarning = warning

    def centers(self, fp):
        """(face normal, centers of the holes on the face plane).

        The offsets are measured from the vertex, positive into the face, or from the middle of the face
        along (CenterAlong) or across (CenterAcross) the profile, positive toward the end of the path of
        the profile along and to a fixed side across. They give the point; the pattern adds holes on each
        side of it, forward in the positive direction of each offset (see pattern_positions).
        """
        vertex, normal, center, face = self.reference(fp)
        axis = _profile_axis(get_profile_from_extrudedcutout(fp))
        return normal, _hole_centers(fp, vertex, normal, axis, center, face)

    def bent_centers(self, fp, path):
        """(face normal, centers of the holes, how deep they go through all of the run) on a piece bent along ``path``.

        As ``centers``, along the neutral axis within the run of the face: FrameForgeException for a hole past its end.
        """
        run, vertex, normal, extents, laid_face, face = self._bent_reference(fp, path)
        laid = _hole_centers(fp, vertex, normal, LAID_AXIS, extents.CenterOfMass, laid_face)
        ends = [end.Point.z for end in extents.Vertexes]
        low, high = min(ends) - END_TOLERANCE, max(ends) + END_TOLERANCE
        if not all(low <= center.z <= high for center in laid):
            raise FrameForgeException(
                translate(
                    "MaxProFrame",
                    "Drill Hole: a hole is past the end of its straight or bend: check the offsets and the pattern.",
                )
            )
        centers, outward = [run.place(center) for center in laid], run.frame.Rotation.multVec(normal)
        if face is not None:
            # On the face itself: a path with rounded coordinates carries it a hair off, where no wall starts.
            outward = face.normalAt(0, 0)
            centers = [center + outward * (face.CenterOfMass - center).dot(outward) for center in centers]
        return outward, centers, bent_depth(path, normal, laid[0])

    def execute(self, fp):
        """Drill the holes when the object is recomputed."""
        if fp.baseObject is None or not fp.baseObject[1]:
            raise FrameForgeException(translate("MaxProFrame", "Drill Hole: no face to drill."))
        path = bent_path(fp.baseObject[0], FrameForgeException)
        # One line each: that of the reference and that of the holes.
        warned = fp.ReferenceWarning.split("\n")
        for child in get_childrens_from_extrudedcutout(fp.baseObject[0]):
            hide(child)
        cut_type, depth = fp.CutType, fp.ExtrusionLength.Value
        if path is None:
            normal, centers = self.centers(fp)
        else:
            normal, centers, through = self.bent_centers(fp, path)
            if cut_type == "Through All":
                cut_type, depth = "Distance", through
        radius = fp.Diameter.Value / 2
        disks = [Part.Face(Part.Wire(Part.makeCircle(radius, center, normal))) for center in centers]
        shape = fp.baseObject[0].Shape
        middle = sum(centers, App.Vector()) * (1.0 / len(centers))
        tools = [cut_tools(shape, [disk], -normal, cut_type, depth, middle) for disk in disks]
        solids = [solid for tool in tools if tool is not None for solid in tool.Solids]
        # Cut the way a cutout is, so both sit where their base is.
        drilled = shape.cut(Part.Compound(solids)) if solids else shape
        # What a small hole takes off a large piece is lost in the rounding of its volume: told on the hole then.
        idle = idle_tools(shape, tools) if solids and (len(tools) > 1 or cuts_nothing(shape, drilled)) else []
        if not solids or len(idle) == len(tools):
            raise _drills_nothing(fp.baseObject[0], len(tools))
        if idle:
            warning = _idle_warning(fp, idle)
            if warning not in warned:
                App.Console.PrintWarning(f"{fp.Label}: {warning}\n")
            # After the one of the reference, set above.
            fp.ReferenceWarning = f"{fp.ReferenceWarning}\n{warning}".lstrip()
        fp.Shape = drilled
        self._update_structure_data(fp)


class ViewProviderDrillHole(ViewProviderExtrudedCutout):
    def claimChildren(self):
        base = self.Object.baseObject[0] if self.Object.baseObject else None
        if base is None:
            return []
        hide(base)
        return [base]

    def onDelete(self, fp, sub):
        """Show the base again; in a Folded Bar the bar folds the base again instead and keeps it hidden."""
        from freecad.maxproframe.folded_bar import release_piece

        obj = self.Object
        folded = any(is_foldedbar(parent) and obj in parent.Segments for parent in obj.InList)
        release_piece(obj)
        if obj.baseObject and not folded:
            obj.baseObject[0].ViewObject.Visibility = True
        return True

    def setEdit(self, vobj, mode):
        """Double-click: the Drill Hole panel on this hole."""
        if mode != 0:
            return None
        from freecad.maxproframe import create_drill_hole_tool

        # The panel listens to clicks: they change the face and the vertex.
        create_drill_hole_tool.show_panel(create_drill_hole_tool.DrillHoleTaskPanel(edited=self.Object))
        return True

    def setupContextMenu(self, vobj, menu):
        """No sketch to edit."""

    def getIcon(self):
        return os.path.join(ICONPATH, "drill-hole.svg")
