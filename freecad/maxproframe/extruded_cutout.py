import glob
import math
import os

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide import QtCore, QtGui

from freecad.maxproframe._utils import (
    add_custom_profile_link,
    get_childrens_from_extrudedcutout,
    get_profile_from_extrudedcutout,
    get_trimmedprofile_from_extrudedcutout,
    hide,
    is_extrudedcutout,
    is_foldedbar,
    is_trimmedbody,
    length_along_normal,
    piece_stack,
    readable_trimmed_cutting_angles,
    restore_custom_profile_link,
    restore_length,
    sets_its_length,
)
from freecad.maxproframe.bent_axis import PLACED_TOLERANCE, bent_face_problem, bent_path, bent_side
from freecad.maxproframe.ff_tools import ICONPATH, PROFILEIMAGES_PATH, PROFILESPATH, UIPATH, translate
from freecad.maxproframe.frameforge_exceptions import FrameForgeException
from freecad.maxproframe.profile_chain import bent_problem, is_bent, refuse_bent
from freecad.maxproframe.trimmed_profile import MISSING_ELEMENT_PREFIX
from freecad.maxproframe.version import __version__ as ff_version
from freecad.maxproframe.view_restore import restore_view

# Cut types, in property order: new ones go last so saved documents keep their index.
CUT_TYPES = ["Through All", "Distance", "One wall"]
# Distance below which two points along the cut direction are the same.
TOLERANCE = 1e-6
# Distance (mm) within which a point or a face is on a plane, and angle (radians) within which two look the same way.
REFERENCE_TOLERANCE = 0.001
SAME_WAY = 1e-9**0.5
# How far (mm) from a round outline the points it is measured on along a bend may leave it.
OUTLINE_DEFLECTION = 1e-3
# How the sketch the tool makes on a bent piece is attached: to an edge of its path.
ALONG_PATH = "FrenetTN"
# What is before the side in PathRuns (keep_runs).
SIDE = "; "
# Part of the volume of a piece below which a cut takes nothing off it: rounding.
NO_CUT = 1e-9
# Volume (mm3) below which a hole takes nothing off: the rounding of a boolean, however large the piece is.
IDLE_VOLUME = 1e-5
# Cutouts or holes that cut nothing a warning gives the place of; it counts the rest.
IDLE_LISTED = 3
# Sample points per side of a sketch region where One wall measures the wall.
WALL_SAMPLES = 5
# Pitch of a new pattern side, cutouts a pattern side adds and cutouts a cutout makes at most.
DEFAULT_PITCH = 50.0
MAX_COUNT = 1000
MAX_CUTOUTS = 1000
# Prefixes of the pattern properties of a cutout: a count and a pitch on each side of the sketch.
PATTERN_SIDES = ("AlongBackward", "AlongForward")


def axis_positions(backward, forward, at_point):
    """Positions of the holes on one axis from the point: ``backward`` and ``forward`` are (count, pitch).

    Backward first, from the farthest; then 0 when ``at_point``; then forward, from the nearest.
    """
    (backward_count, backward_pitch), (forward_count, forward_pitch) = backward, forward
    return (
        [-index * backward_pitch for index in range(backward_count, 0, -1)]
        + ([0.0] if at_point else [])
        + [index * forward_pitch for index in range(1, forward_count + 1)]
    )


def _pattern_tips():
    return {
        "AlongBackwardCount": translate(
            "MaxProFrame", "Cutouts the pattern adds before the sketch, toward the start of the profile path"
        ),
        "AlongBackwardPitch": translate("MaxProFrame", "Distance between the cutouts before the sketch"),
        "AlongForwardCount": translate(
            "MaxProFrame", "Cutouts the pattern adds after the sketch, toward the end of the profile path"
        ),
        "AlongForwardPitch": translate("MaxProFrame", "Distance between the cutouts after the sketch"),
    }


def _add_pattern_properties(obj):
    """Add the pattern properties ``obj`` has not got: no cutout on either side of the sketch."""
    tips = _pattern_tips()
    for side in PATTERN_SIDES:
        if not hasattr(obj, f"{side}Count"):
            obj.addProperty("App::PropertyIntegerConstraint", f"{side}Count", "ExtrudedCutout", tips[f"{side}Count"])
            setattr(obj, f"{side}Count", (0, 0, MAX_COUNT, 1))
        if not hasattr(obj, f"{side}Pitch"):
            obj.addProperty("App::PropertyLength", f"{side}Pitch", "ExtrudedCutout", tips[f"{side}Pitch"])
            setattr(obj, f"{side}Pitch", DEFAULT_PITCH)


def _add_warning_property(obj):
    """Add the warning of a cutout ``obj`` has not got (ExtrudedCutout._warn)."""
    if not hasattr(obj, "CutoutWarning"):
        obj.addProperty(
            "App::PropertyString",
            "CutoutWarning",
            "ExtrudedCutout",
            translate("MaxProFrame", "Set when the sketch, or some cutouts of the pattern, cut nothing of the piece"),
        )
        obj.setEditorMode("CutoutWarning", 1)


def pattern_count(sides):
    """Number of cutouts of the pattern ``sides`` ({side: (count, pitch)}), the sketch included."""
    return 1 + sum(count for count, _ in sides.values())


def pattern_sides(fp):
    """{side: (count, pitch)} of the cutout ``fp``; no cutout on either side before it is restored."""
    if not hasattr(fp, "AlongForwardCount"):
        return {side: (0, DEFAULT_PITCH) for side in PATTERN_SIDES}
    return {side: (getattr(fp, f"{side}Count"), getattr(fp, f"{side}Pitch").Value) for side in PATTERN_SIDES}


def pattern_offsets(sides):
    """Offsets of the cutouts from the sketch toward the end of the profile path, 0 for the sketch.

    Raise when there are more than MAX_CUTOUTS.
    """
    total = pattern_count(sides)
    if total > MAX_CUTOUTS:
        raise FrameForgeException(
            translate("MaxProFrame", "Cutout / Hole: the pattern makes {} cutouts, at most {}.").format(
                total, MAX_CUTOUTS
            )
        )
    return axis_positions(sides["AlongBackward"], sides["AlongForward"], True)


def path_direction(normal, axis):
    """Unit direction on the plane of ``normal`` toward the end of the path of a profile extruded along ``axis``."""
    along = axis - normal * axis.dot(normal)
    if along.Length < TOLERANCE:
        raise FrameForgeException(
            translate(
                "MaxProFrame", "Cutout / Hole: the face is square to the profile axis, the pattern has no direction."
            )
        )
    # A profile is attached at the end of its path and extruded back to its start: its path runs against
    # its ``axis``.
    return -along.normalize()


def turn_to(direction, other):
    """App.Rotation(direction, other), which FreeCAD gives as not a number, or far off, for some directions that are the
    same or opposite but for the rounding."""
    if direction.dot(other) < -0.999:
        axes = App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)
        side = min(axes, key=lambda axis: abs(axis.dot(direction)))
        return turn_to(-direction, other).multiply(App.Rotation(direction.cross(side), 180))
    turn = App.Rotation(direction, other)
    return turn if math.isfinite(turn.Angle) else App.Rotation()


def along_extent(shape, direction):
    """(min, max) distance of ``shape`` along the unit ``direction``, from the origin."""
    # Turned about the origin so ``direction`` is X: the distances along it are the X of the exact box.
    rotation = turn_to(direction, App.Vector(1, 0, 0))
    turned = shape.copy()
    turned.rotate(App.Vector(), rotation.Axis, math.degrees(rotation.Angle))
    box = turned.optimalBoundingBox(False)
    return box.XMin, box.XMax


def pattern_extents(fp):
    """((min, max) of the cut regions of the sketch, (min, max) of the face) of the cutout ``fp``, along the path.

    None when there is nothing to measure: no closed region, a face or a profile no longer found.
    On a bent piece both are measured on the neutral axis, in the run the sketch is in, and the face is all there is in
    that run on its plane. Raise FrameForgeException when the pattern has no direction, on a face square to the profile
    axis for one, and on a bent piece also when the cutout cannot be made.
    """
    if fp.Sketch is None or not fp.baseObject:
        return None
    wires = [wire for wire in fp.Sketch.Shape.Wires if wire.isClosed()]
    if not wires or get_profile_from_extrudedcutout(fp) is None:
        return None
    try:
        _, face = cut_face(fp)
    except FrameForgeException:
        # A face name the body no longer has, after a change of its shape, or no face name at all.
        return None
    path = bent_path(fp.baseObject[0], FrameForgeException)
    if path is not None:
        regions = _bent_regions(fp, path, face)
        run = _run_under(path, face, _middle(regions))
        low, high = _run_extent(fp.baseObject[0].Shape, path, run, face)
        edges = [edge for region in regions for edge in region.Edges]
        along = [run.lay(point).z for edge in edges for point in edge.discretize(Deflection=OUTLINE_DEFLECTION)]
        # The end of the profile path is end A, where a run starts.
        return (-max(along), -min(along)), (-high, -low)
    direction = profile_path_direction(fp, face.normalAt(0, 0))
    return along_extent(Part.Compound(wires), direction), along_extent(face, direction)


def cut_face(fp):
    """(body, face) the cutout ``fp`` is drawn on.

    Raise FrameForgeException when the link names no face, or the body no longer has the face, after a
    change of its shape.
    """
    base, face_names = fp.baseObject
    if not face_names:
        raise FrameForgeException(translate("MaxProFrame", "Cutout / Hole: no face to cut."))
    face_name = face_names[0]
    try:
        return base, base.Shape.getElement(face_name)
    except (IndexError, ValueError, Part.OCCError) as error:
        raise FrameForgeException(
            translate("MaxProFrame", "Cutout / Hole: {} no longer has the face {}.").format(base.Label, face_name)
        ) from error


def may_lengthen(piece):
    """Whether ``piece`` has an Extend Cut, and no End Miter: FreeCAD gives its faces other names as the cut goes from
    shortening the profile to lengthening it, or back. On any other piece it finds a lost face again once the piece is as it
    was, and a name written here would be that of another side then."""
    joints = {part.TrimmedProfileType for part in piece_stack(piece) if is_trimmedbody(part)}
    return "Extend Cut" in joints and "End Miter" not in joints


def follow_face(fp):
    """Link the cutout ``fp`` of a straight piece that may_lengthen by the name its face has now, when FreeCAD lost it
    ("?Face6") as it recomputed the piece, and its sketch too when it is attached to that face.

    It is the face on the plane of the sketch, looking as the sketch does, that the outline of the sketch is on, or would
    be moved along the piece, which may end before it now: the nearest one. The sketch is still where it was, as it is
    recomputed after the piece. Without such a face the link stays lost (cut_face).
    """
    piece, (lost, *_) = fp.baseObject
    sketch, profile = fp.Sketch, get_profile_from_extrudedcutout(fp)
    wires = [wire for wire in sketch.Shape.Wires if wire.isClosed()] if sketch is not None else []
    if not wires or is_bent(profile) or not may_lengthen(piece):
        return
    turn, box, center = sketch.Placement.Rotation, piece.Shape.BoundBox, wires[0].CenterOfMass
    # Profiles are extruded along their local Z.
    along = profile.Placement.Rotation.multVec(App.Vector(0, 0, box.DiagonalLength + (center - box.Center).Length))
    points = [center] + [vertex.Point for vertex in wires[0].Vertexes]
    lines = Part.Compound([Part.makeLine(point - along, point + along) for point in points])
    found = [
        (face.distToShape(Part.Vertex(center))[0], f"Face{index}")
        for index, face in enumerate(piece.Shape.Faces, 1)
        if _on_plane(face, turn.multVec(App.Vector(0, 0, 1)), center)
        and face.distToShape(lines)[0] <= REFERENCE_TOLERANCE
    ]
    if not found:
        return
    name = min(found)[1]
    fp.baseObject = (piece, [name])
    # FreeCAD may not have marked the face of the sketch as lost yet.
    if sketch.AttachmentSupport in ([(piece, (lost,))], [(piece, (lost.removeprefix(MISSING_ELEMENT_PREFIX),))]):
        sketch.AttachmentSupport = [(piece, name)]


def follow_found_face(fp):
    """Attach the sketch of the cutout ``fp`` to the face FreeCAD found again for the cutout, when the sketch is on it:
    1.1.4 may lose it for the sketch alone, on a piece with an End Miter that is back as it was."""
    (piece, (name, *_)), sketch = fp.baseObject, fp.Sketch
    # FreeCAD may not have marked the face of the sketch as lost yet.
    if sketch is None or sketch.AttachmentSupport not in (
        [(piece, (name,))],
        [(piece, (MISSING_ELEMENT_PREFIX + name,))],
    ):
        return
    normal = sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1))
    if _on_plane(piece.Shape.getElement(name), normal, sketch.Placement.Base):
        sketch.AttachmentSupport = [(piece, name)]


def measured_from_moved_edge(fp):
    """Whether a constraint of the sketch of the cutout ``fp`` goes by an edge of the piece that FreeCAD lost and that is no
    longer where the sketch has it: FreeCAD leaves the lost edge, and what is measured from it, where they were."""
    sketch, piece = fp.Sketch, fp.baseObject[0]
    for constraint in getattr(sketch, "Constraints", ()):
        if not (constraint.Driving and constraint.IsActive):
            continue
        for index, place in (
            (constraint.First, constraint.FirstPos),
            (constraint.Second, constraint.SecondPos),
            (constraint.Third, constraint.ThirdPos),
        ):
            # The external edges are numbered from -3, after the two axes; a number far below stands for none.
            if not -len(sketch.ExternalGeo) <= index <= -3:
                continue
            line = Sketcher.ExternalGeometryFacade(sketch.ExternalGeo[-index - 1])
            if not line.testFlag("Missing") or not line.Ref.startswith(f"{piece.Name}."):
                continue
            # The end the constraint takes is still a corner, or the line it takes goes along an edge.
            points = [sketch.Placement.multVec(sketch.getPoint(index, end)) for end in ([place] if place else (1, 2))]
            corners = [
                [vertex.Point for vertex in edge.Vertexes] for edge in piece.Shape.Edges if len(edge.Vertexes) == 2
            ]
            if place:
                there = any(points[0].isEqual(corner, REFERENCE_TOLERANCE) for ends in corners for corner in ends)
            else:
                there = any(
                    all(point.distanceToLine(start, end - start) <= REFERENCE_TOLERANCE for point in points)
                    for start, end in corners
                )
            if not there:
                return True
    return False


def profile_path_direction(fp, normal):
    """path_direction on the face of normal ``normal`` of the cutout ``fp`` of a straight piece."""
    profile = get_profile_from_extrudedcutout(fp)
    # Profiles are extruded along their local Z.
    return path_direction(normal, profile.Placement.Rotation.multVec(App.Vector(0, 0, 1)))


def _on_plane(face, normal, point, slack=0):
    """Whether ``face`` is planar, faces along ``normal`` and its plane holds ``point``. ``slack``: that of a bent piece
    (BentAxis.slack), whose path may have rounded coordinates."""
    return (
        isinstance(face.Surface, Part.Plane)
        and face.normalAt(0, 0).getAngle(normal) < (PLACED_TOLERANCE if slack else SAME_WAY)
        and abs((point - face.CenterOfMass).dot(normal)) <= REFERENCE_TOLERANCE + slack
    )


def bent_depth(path, normal, point):
    """How deep a cut goes in from ``point``, against ``normal``, to go through all of the run of a piece bent along
    ``path`` they are laid out with (bent_axis.Stretch.lay): to the far side of the section and no farther, as another
    leg of the piece may be right behind it."""
    through = along_extent(path.section, -normal)[1] + point.dot(normal)
    # From past the far side there is nothing to cut.
    return max(through, 0) + REFERENCE_TOLERANCE


def runs_changed(fp, path, placed):
    """Whether the piece the cutout or drill hole ``fp`` is on has other straights and bends than when it was ``placed``
    there: the names of its faces and the order of its runs may stand for others now. ``path``: that of the piece now
    (bent_path), None on a straight one. A straight bar bent over one arc, or back, is still that one run.
    """
    now = _path_runs(path)
    # Nothing is written on a cutout of a straight piece: placed without it, it was on one.
    before = getattr(fp, "PathRuns", _path_runs(None) if placed else "").partition(SIDE)[0] or now
    return now != before and (" " in now or " " in before)


def _path_runs(path):
    """The straights and bends of ``path`` from end A: "straight bend straight"."""
    return " ".join("bend" if run.run.bent else "straight" for run in path.stretches) if path else "straight"


def _side_of(path, face):
    """Which side of a piece bent along ``path`` the ``face`` is: its run, from end A, unless it goes along several, and
    the way it looks in the section. "" for one that is no flat side."""
    runs = path.runs_of(face) if bent_side(path, face) else []
    if not runs:
        return ""
    place = path.stretches.index(runs[0]) if len(runs) == 1 else "-"
    normal = runs[0].frame.Rotation.inverted().multVec(face.normalAt(0, 0))
    return " ".join([str(place), *(f"{round(value, 3) + 0:g}" for value in normal)])


def _place_of(fp, path, face):
    """The _side_of ``face``, and the run the sketch of the cutout ``fp`` is in ("-": in several) with the way it looks,
    out of the face or into it; without a closed region, only the side."""
    side = _side_of(path, face)
    wires = [wire for wire in fp.Sketch.Shape.Wires if wire.isClosed()] if side and fp.Sketch is not None else []
    if not wires:
        return side
    runs = [_run_under(path, face, Part.Face(wire).CenterOfMass) for wire in wires]
    alone = runs[0] is not None and all(run is runs[0] for run in runs)
    outward = fp.Sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1)).dot(face.normalAt(0, 0)) > 0
    return f"{side} {path.stretches.index(runs[0]) if alone else '-'} {'+' if outward else '-'}"


def side_changed(fp, path, face):
    """Whether the ``face`` of the cutout ``fp`` is another side of the piece bent along ``path`` than the one it was
    placed on, or its sketch is in another run of it: FreeCAD names the faces by their order, which a hole under it may
    change, and a sketch goes where its attachment takes it."""
    before = "".join(getattr(fp, "PathRuns", "").split(SIDE)[2:]).split()
    now = _place_of(fp, path, face).split() if before and path is not None else []
    # A sketch that was empty has its place once something is drawn on it.
    return any(one != other for one, other in zip(before, now))


def _section_of(fp):
    """How the section of the piece of the cutout ``fp`` sits on its path, for a sketch that goes with the path; "-" for
    one attached to something else, which may go with the section."""
    if fp.Sketch is None or fp.Sketch.MapMode != ALONG_PATH:
        return "-"
    profile, values = get_profile_from_extrudedcutout(fp), []
    for name in ("OffsetX", "OffsetY", "RotationAngle", "AnchorX", "AnchorY", "MirrorH", "MirrorV"):
        value = getattr(profile, name, 0)
        value = getattr(value, "Value", value)
        values.append(value if isinstance(value, str) else f"{value:g}")
    return "/".join(values)


def section_moved(fp):
    """Whether the section of the bent piece of the cutout ``fp`` was moved, turned or mirrored on its path since the
    cutout was placed: its sketch goes with the path, not with the section."""
    before = getattr(fp, "PathRuns", "").split(SIDE)
    return len(before) == 3 and "-" not in (now := _section_of(fp), before[1]) and now != before[1]


def keep_runs(fp, path, face=None):
    """Write on ``fp`` the straights and bends of the ``path`` it is placed on now (runs_changed), and for a cutout how the
    section sits on it (section_moved), the side its ``face`` is and the run of its sketch (side_changed)."""
    if path is None and not hasattr(fp, "PathRuns"):
        return
    side = _place_of(fp, path, face) if path is not None and face is not None else ""
    write_runs(fp, SIDE.join([_path_runs(path), _section_of(fp), side]) if side else _path_runs(path))


def write_runs(fp, runs):
    if not hasattr(fp, "PathRuns"):
        fp.addProperty(
            "App::PropertyString",
            "PathRuns",
            "ExtrudedCutout",
            translate(
                "MaxProFrame", "Straights and bends of the bent piece when this was placed on it, from its end A"
            ),
        )
        fp.setEditorMode("PathRuns", ["ReadOnly", "Hidden"])
    if fp.PathRuns != runs:
        fp.PathRuns = runs


def cutout_moved(fp):
    """Whether the cutout ``fp`` may not be where it was placed on a bent piece (runs_changed, section_moved,
    side_changed): it is in error until it is placed again."""
    path = bent_path(fp.baseObject[0])
    if path is not None and section_moved(fp):
        return True
    return runs_changed(fp, path, not fp.Shape.isNull()) or side_changed(fp, path, cut_face(fp)[1])


def _bent_regions(fp, path, face):
    """The regions the cutout ``fp`` cuts straight in from the ``face`` of a piece bent along ``path``; [] without a
    closed wire: nothing is cut then, on any face.

    FrameForgeException for a face that is no flat side, for a sketch in error and for one out of line with the face:
    left where it was as the piece was bent.
    """
    if fp.Sketch is None:
        return []
    regions = [Part.Face(wire) for wire in fp.Sketch.Shape.Wires if wire.isClosed()]
    if not regions:
        return []
    piece, (face_name, *_) = fp.baseObject
    problem, normal = bent_face_problem(path, piece, face_name), face.normalAt(0, 0)
    along_path = fp.Sketch.MapMode == ALONG_PATH
    # A path with rounded coordinates carries its sketch a hair off the face.
    slant = PLACED_TOLERANCE if along_path else TOLERANCE
    if problem is None and any(region.normalAt(0, 0).cross(normal).Length >= slant for region in regions):
        problem = translate(
            "MaxProFrame",
            "Cutout / Hole: the sketch is not parallel to the face {} of {}, as it must be on a bent piece.",
        ).format(face_name, piece.Label)
    if problem is None and not fp.Sketch.isValid():
        # Attached to a side that is gone: its outline is the one it had before.
        problem = translate("MaxProFrame", "{} is in error.").format(fp.Sketch.Label)
    if problem is None and along_path and not _on_path_of(fp):
        problem = translate(
            "MaxProFrame",
            "Cutout / Hole: {} follows another path than the sketch of the cutout: attach the sketch again.",
        ).format(piece.Label)
    if problem is not None:
        raise FrameForgeException(problem)
    return _laid_on(face, regions) if along_path else regions


def _laid_on(face, regions):
    """``regions`` moved onto the plane of ``face``, which they are parallel to but for the rounding of the path: their
    sketch goes with the path, and the face is where the size of the section puts it."""
    normal, middle = face.normalAt(0, 0), _middle(regions)
    out = regions[0].normalAt(0, 0)
    turn = turn_to(out, normal if out.dot(normal) > 0 else -normal)
    laid = []
    for region in regions:
        region = region.copy()
        region.rotate(middle, turn.Axis, math.degrees(turn.Angle))
        region.translate(normal * (face.CenterOfMass - middle).dot(normal))
        laid.append(region)
    return laid


def _on_path_of(fp):
    """Whether the sketch of the cutout ``fp`` is attached to an edge of the path its piece follows."""
    source, names = get_profile_from_extrudedcutout(fp).Target
    return any(link == source and set(edges) & set(names) for link, edges in fp.Sketch.AttachmentSupport)


def _middle(regions):
    area = sum(region.Area for region in regions)
    return sum((region.CenterOfMass * region.Area for region in regions), App.Vector()) * (1 / area)


def _run_under(path, face, middle):
    """The run (bent_axis.Stretch) of ``path`` a sketch with its ``middle`` over the plane of ``face`` is in: not always
    one of the face, but at a joint the one of the face. None when the plane does not go along it."""
    normal = face.normalAt(0, 0)
    point = middle - normal * (middle - face.CenterOfMass).dot(normal)
    runs = [run for run in (*path.runs_of(face), *path.stretches) if path.holds(run, point)]
    return next((run for run in (*runs, path.locate(point).stretch) if run.goes_along(normal)), None)


def _run_extent(shape, path, run, face):
    """(low, high) of ``shape`` on the plane of ``face`` along the ``run`` it is laid out with: a free end of the piece
    is where its corners are, beveled, mitered or trimmed. FrameForgeException when it has no face there."""
    laid = []
    if run is not None:
        normal = face.normalAt(0, 0)
        faces = [other for other in shape.Faces if _on_plane(other, normal, face.CenterOfMass, path.slack)]
        laid = [found for found in (path.lay_face(run, other) for other in faces) if found is not None]
    if not laid:
        raise FrameForgeException(
            translate(
                "MaxProFrame",
                "Cutout / Hole: the pattern has no direction: its face does not go along the straight or bend.",
            )
        )
    ends = [vertex.Point.z for found in laid for vertex in found.Vertexes]
    return min(ends), max(ends)


def _bent_cut(fp, path, face, offsets):
    """(regions, how deep they go through all of their run) the cutout ``fp`` cuts in from the ``face`` of a piece bent
    along ``path``: those of its sketch, carried along its run by each of ``offsets`` on the neutral axis. None without
    a closed wire.

    FrameForgeException for a copy with its middle past the end of the run; the sketch itself is where it was drawn.
    """
    regions = _bent_regions(fp, path, face)
    if not regions:
        return None
    middle = _middle(regions)
    run = _run_under(path, face, middle)
    if len(offsets) > 1:
        if any(_run_under(path, face, region.CenterOfMass) is not run for region in regions):
            raise FrameForgeException(
                translate(
                    "MaxProFrame",
                    "Cutout / Hole: the pattern goes along one straight or bend, and the sketch has shapes in more than "
                    "one: use a cutout for each.",
                )
            )
        low, high = _run_extent(fp.baseObject[0].Shape, path, run, face)
        # Forward is toward the end of the profile path: end A, where a run starts.
        place = run.lay(middle).z
        if not all(low - TOLERANCE <= place - offset <= high + TOLERANCE for offset in offsets if offset):
            raise FrameForgeException(
                translate(
                    "MaxProFrame",
                    "Cutout / Hole: a cutout is past the end of its straight or bend: check the counts and pitches.",
                )
            )
        regions = [run.run.carry(region, -offset / run.radius) for offset in offsets for region in regions]
    elif run is None:
        run = path.locate_face(face).stretch
    normal = run.frame.Rotation.inverted().multVec(face.normalAt(0, 0))
    return regions, bent_depth(path, normal, run.lay(middle))


def _wall_samples(face):
    """Points inside ``face``: its center of mass and a grid over it, else its vertices."""
    umin, umax, vmin, vmax = face.ParameterRange
    grid = [
        face.valueAt(umin + (umax - umin) * (i + 0.5) / WALL_SAMPLES, vmin + (vmax - vmin) * (j + 0.5) / WALL_SAMPLES)
        for i in range(WALL_SAMPLES)
        for j in range(WALL_SAMPLES)
    ]
    inside = [point for point in [face.CenterOfMass] + grid if face.isInside(point, TOLERANCE, True)]
    return inside or [vertex.Point for vertex in face.Vertexes]


def _material_along(shape, points, direction):
    """For each of ``points``, the material of ``shape`` on a line along ``direction``.

    Each item is a sorted list of (start, end) distances from the point along ``direction``,
    touching pieces merged. One boolean with every line at once.
    """
    length = shape.BoundBox.DiagonalLength + max((point - shape.BoundBox.Center).Length for point in points)
    lines = Part.Compound([Part.makeLine(point - direction * length, point + direction * length) for point in points])
    segments = [[] for _ in points]
    for edge in shape.common(lines).Edges:
        ends = [vertex.Point for vertex in edge.Vertexes]
        if len(ends) != 2:
            continue

        def off_line(point, start=ends[0]):
            offset = start - point
            return (offset - direction * offset.dot(direction)).Length

        index = min(range(len(points)), key=lambda i: off_line(points[i]))
        segments[index].append(tuple(sorted((end - points[index]).dot(direction) for end in ends)))
    merged = []
    for pieces in segments:
        joined = []
        for start, end in sorted(pieces):
            if joined and start - joined[-1][1] < TOLERANCE:
                joined[-1] = (joined[-1][0], max(joined[-1][1], end))
            else:
                joined.append((start, end))
        merged.append(joined)
    return merged


def one_wall_depth(shape, face, direction):
    """How deep ``face`` cuts ``shape`` along ``direction`` to go through one wall, or None.

    The wall is the material that starts at the sketch plane, measured on lines through points
    of ``face``: its thinnest reading, so a point over a perpendicular wall (a hole across a
    corner) does not make it run through the profile, and a point over a void (an older hole)
    or off the profile is not read. The cut runs past the inner face of the wall by half the
    wall, or half the gap to the next material when it is closer. None: no wall under ``face``.
    """
    readings = _wall_readings(shape, face, direction)
    if not readings:
        return None
    thickness, gap = min(readings)
    return thickness + min(thickness, gap) / 2


def wall_thickness(shape, face):
    """Thickness of the wall of ``shape`` under its own planar ``face``, or None without a wall."""
    readings = _wall_readings(shape, face, -face.normalAt(0, 0))
    return min(readings)[0] if readings else None


def _wall_readings(shape, face, direction):
    """(thickness, gap to the next material) of the wall starting at ``face``, per point of ``face``."""
    readings = []
    for pieces in _material_along(shape, _wall_samples(face), direction):
        # The first piece that reaches past the plane, starting on it (not across a void).
        wall = next(((start, end) for start, end in pieces if end > TOLERANCE), None)
        if wall is None or wall[0] > TOLERANCE:
            continue
        thickness = wall[1]
        following = [start for start, _ in pieces if start > thickness + TOLERANCE]
        gap = following[0] - thickness if following else math.inf
        readings.append((thickness, gap))
    return readings


def cut_tools(shape, faces, direction, cut_type, distance, center):
    """The solids that cut ``faces`` into ``shape`` along ``direction``, or None when none does.

    ``distance`` is the depth of a Distance cut; ``center`` is where the faces are, for Through All.
    """
    if cut_type == "One wall":
        # Each region goes through the wall under it, as deep as that wall.
        tools = []
        for face in faces:
            depth = one_wall_depth(shape, face, direction)
            if depth is not None:
                tools.append(face.extrude(direction * depth))
        return Part.Compound(tools) if tools else None
    if cut_type == "Distance":
        length = distance
    else:
        length = shape.BoundBox.DiagonalLength + (center - shape.BoundBox.Center).Length
    return Part.Compound(faces).extrude(direction * length)


def cuts_nothing(shape, cut):
    """Whether ``cut``, what a cut left of ``shape``, is all of it."""
    return shape.Volume - cut.Volume <= NO_CUT * shape.Volume


def idle_tools(shape, tools):
    """Indexes of ``tools``, what cut_tools gives for one face each, that cut nothing of ``shape``.

    One boolean for all: it splits them where they overlap, so a tool has what it cuts also when another one cuts it.
    """
    owners = [(index, solid) for index, tool in enumerate(tools) if tool is not None for solid in tool.Solids]
    solids = [solid for _, solid in owners] + shape.Solids
    _, parts = solids[0].generalFuse(solids[1:])
    # One it leaves whole has no parts: it is in the result itself, and in the piece when it is all inside.
    parts = [part or [solid] for part, solid in zip(parts, solids)]
    own = {}
    for part in parts[len(owners) :]:
        for piece in part:
            own.setdefault(piece.hashCode(), []).append(piece)
    cut = [0.0] * len(tools)
    for (index, _), part in zip(owners, parts):
        shared = (piece for piece in part if any(piece.isSame(other) for other in own.get(piece.hashCode(), [])))
        cut[index] += sum(piece.Volume for piece in shared)
    return [index for index, volume in enumerate(cut) if volume <= IDLE_VOLUME and _takes_nothing(shape, tools[index])]


def _takes_nothing(shape, tool):
    """Whether ``tool`` alone takes nothing off ``shape``: with many that overlap the boolean may leave one whole that
    cuts. False when either is not a valid solid, as those of a sketch that crosses itself: no boolean can tell."""
    if tool is None or not shape.BoundBox.intersect(tool.BoundBox):
        return True
    return shape.isValid() and tool.isValid() and shape.common(tool).Volume <= IDLE_VOLUME


def idle_text(few, more, piece, idle, places):
    """The text that ``idle``, indexes of the ``places`` of a pattern, cut nothing of ``piece``: ``few`` with the piece, how
    many of how many and the places, or ``more`` with how many places are left out too, past IDLE_LISTED."""
    listed = ", ".join(places[index] for index in idle[:IDLE_LISTED])
    left_out = len(idle) - IDLE_LISTED
    return (more if left_out > 0 else few).format(piece.Label, len(idle), len(places), listed, left_out)


def _nothing_cut(piece):
    """The text of a cutout whose sketch, without a pattern, cuts nothing of ``piece``."""
    return translate("MaxProFrame", "Cutout / Hole: the sketch cuts nothing of {}: check where it is.").format(
        piece.Label
    )


def _idle_warning(piece, idle, offsets):
    """The warning of a cutout of the straight ``piece`` when the ``idle`` of its copies, by their index in ``offsets``
    (pattern_offsets), cut nothing of it; "" when all of them cut."""
    if not idle:
        return ""
    if len(offsets) == 1:
        return _nothing_cut(piece)
    if len(idle) == len(offsets):
        return translate(
            "MaxProFrame",
            "Cutout / Hole: none of the {} cutouts cuts anything of {}: check the sketch and the pattern.",
        ).format(len(offsets), piece.Label)
    return idle_text(
        translate("MaxProFrame", "Cutouts that cut nothing of {}: {} of {}. Along the profile from the sketch: {} mm."),
        translate(
            "MaxProFrame",
            "Cutouts that cut nothing of {}: {} of {}. Along the profile from the sketch: {} mm, and {} more.",
        ),
        piece,
        idle,
        [f"{offset:g}" for offset in offsets],
    )


def _uncut_shape(shape):
    """A copy of ``shape`` with its placement moved into its geometry.

    During a recompute FreeCAD replaces the placement of an assigned shape by the cutout's own
    (identity) Placement, as it does for the result of a cut.
    """
    uncut = shape.copy()
    placement = uncut.Placement
    uncut.Placement = App.Placement()
    # Copied: without a copy a rigid transform only sets the location again.
    uncut.transformShape(placement.toMatrix(), True)
    return uncut


def measured_piece(cutout):
    """The piece whose length is the Length of ``cutout``: the nearest piece under it that sets a length (the tabs of
    a Tabs Interlock, which reach past the crossbar end, the fingers at an End Miter corner), else the trimmed profile
    it cuts, else the profile."""
    piece = cutout.baseObject[0] if cutout.baseObject else None
    while piece is not None and is_extrudedcutout(piece):
        if sets_its_length(piece):
            return piece
        piece = piece.baseObject[0] if piece.baseObject else None
    return get_trimmedprofile_from_extrudedcutout(cutout) or get_profile_from_extrudedcutout(cutout)


def cut_length(cutout):
    """The Length of ``cutout``: that of the piece it cuts (measured_piece), as taped. A bent piece has its own, which
    counts the bevels and miters of its ends: it has no one axis to measure it along again."""
    piece = measured_piece(cutout)
    return length_along_normal(piece) if bent_problem(piece) is None else piece.Length.Value


def restore_cut_length(cutout):
    """restore_length of ``cutout`` as it opens. One of a bent piece keeps its Length: none is older than the tape
    length."""

    def straight_piece(cutout):
        piece = measured_piece(cutout)
        refuse_bent(piece)
        return piece

    restore_length(cutout, straight_piece)


class ExtrudedCutout:
    # The property of its warnings.
    WARNING = "CutoutWarning"

    def __init__(self, obj, sketch, selected_face):
        """Initialize the parametric Sheet Metal Cut object and add
        properties.
        """

        obj.addProperty(
            "App::PropertyString",
            "MaxProFrameVersion",
            "Profile",
            "MaxProFrame version used to create the object",
        ).MaxProFrameVersion = ff_version

        obj.addProperty(
            "App::PropertyString",
            "PID",
            "Profile",
            "Profile ID",
        ).PID = ""
        obj.setEditorMode("PID", 1)

        obj.addProperty("App::PropertyLinkSub", "baseObject", "ExtrudedCutout", "SelectedFace").baseObject = (
            selected_face
        )

        obj.addProperty(
            "App::PropertyLink",
            "Sketch",
            "ExtrudedCutout",
            translate("MaxProFrame", "The sketch for the cut"),
        ).Sketch = sketch

        obj.addProperty(
            "App::PropertyLength",
            "ExtrusionLength",
            "ExtrudedCutout",
            translate("MaxProFrame", "Length of the extrusion direction 1"),
        ).ExtrusionLength = 500.0
        obj.setEditorMode("ExtrusionLength", 2)  # Hide by default

        # CutType property
        obj.addProperty(
            "App::PropertyEnumeration", "CutType", "ExtrudedCutout", translate("MaxProFrame", "Cut type")
        ).CutType = list(CUT_TYPES)
        obj.CutType = "Through All"

        # related to Profile
        obj.addProperty("App::PropertyString", "Family", "Profile", "")
        obj.setEditorMode("Family", 1)

        obj.addProperty("App::PropertyString", "CatalogFamily", "Profile", "")
        obj.setEditorMode("CatalogFamily", 1)

        add_custom_profile_link(obj)

        obj.addProperty("App::PropertyString", "SizeName", "Profile", "")
        obj.setEditorMode("SizeName", 1)

        obj.addProperty("App::PropertyString", "Material", "Profile", "")
        obj.setEditorMode("Material", 1)

        obj.addProperty("App::PropertyFloat", "ApproxWeight", "Base", "Approximate weight in Kilogram")
        obj.setEditorMode("ApproxWeight", 1)

        obj.addProperty("App::PropertyFloat", "Price", "Base", "Profile Price")
        obj.setEditorMode("Price", 1)

        # structure
        obj.addProperty("App::PropertyLength", "Width", "Structure", "Parameter for structure")
        obj.addProperty("App::PropertyLength", "Height", "Structure", "Parameter for structure")
        obj.addProperty("App::PropertyLength", "Length", "Structure", "Parameter for structure")
        obj.addProperty("App::PropertyBool", "Cutout", "Structure", "Has Cutout").Cutout = True
        obj.setEditorMode("Width", 1)  # user doesn't change !
        obj.setEditorMode("Height", 1)
        obj.setEditorMode("Length", 1)
        obj.setEditorMode("Cutout", 1)

        obj.addProperty(
            "App::PropertyString",
            "CuttingAngleA",
            "Structure",
            "Cutting Angle A",
        )
        obj.setEditorMode("CuttingAngleA", 1)
        obj.addProperty(
            "App::PropertyString",
            "CuttingAngleB",
            "Structure",
            "Cutting Angle B",
        )
        obj.setEditorMode("CuttingAngleB", 1)

        self.add_pattern_properties(obj)

        obj.Proxy = self

    def add_pattern_properties(self, obj):
        """The pattern of the sketch along the profile (see pattern_offsets), and the warning when some of it cuts
        nothing: what only a cutout with a sketch has."""
        _add_pattern_properties(obj)
        _add_warning_property(obj)

    def _warn(self, fp, warning):
        """Keep ``warning``, "" for none, in ``fp``; the Report view gets it once, until it changes."""
        before = getattr(fp, self.WARNING)
        if warning and warning not in before.split("\n"):
            App.Console.PrintWarning(f"{fp.Label}: {warning}\n")
        if before != warning:
            setattr(fp, self.WARNING, warning)

    def onDocumentRestored(self, obj):
        """Cutouts saved before One wall gain it, keeping their cut type; those saved before the pattern or the warning
        gain them.

        Cutouts saved with the tip-to-tip length of their piece open with its longest side.
        """
        if obj.getEnumerationsOfProperty("CutType") != CUT_TYPES:
            current = obj.CutType
            obj.CutType = list(CUT_TYPES)
            obj.CutType = current
        self.add_pattern_properties(obj)
        restore_cut_length(obj)
        restore_custom_profile_link(obj)
        restore_view(obj)

    def onChanged(self, fp, prop):
        """Respond to property changes."""
        if prop == "CutType":
            if fp.CutType == "Distance":
                fp.setEditorMode("ExtrusionLength", 0)  # Show
            else:
                fp.setEditorMode("ExtrusionLength", 2)  # Hide
        elif prop == "baseObject" and fp.Document.Recomputing and fp.baseObject and fp.baseObject[1]:
            if fp.baseObject[1][0].startswith(MISSING_ELEMENT_PREFIX):
                follow_face(fp)
            else:
                follow_found_face(fp)

    def execute(self, fp):
        """Perform the cut when the object is recomputed, and warn when it cuts nothing of a straight piece."""
        warning = ""
        try:
            warning = self._cut(fp)
        finally:
            # One in error says why itself. One recomputed before it is restored has no property yet.
            if hasattr(fp, self.WARNING):
                self._warn(fp, warning)

    def _cut(self, fp):
        """Cut the piece of ``fp``: the warning when that, or some of its pattern, takes nothing off it, else ""."""
        # Out of the try below: too many cutouts fail the recompute, as a drill hole does.
        offsets = pattern_offsets(pattern_sides(fp))
        # Out of the try too: a face the body no longer has, and a pattern on a face square to the profile
        # axis, an end face, which has no direction. And all that a bent piece refuses.
        direction = bent = None
        if fp.baseObject:
            path = bent_path(fp.baseObject[0], FrameForgeException)
            if runs_changed(fp, path, not fp.Shape.isNull()):
                raise FrameForgeException(
                    translate(
                        "MaxProFrame",
                        "Cutout / Hole: the path of {} has other straights and bends now. Double-click the cutout, check "
                        "where it is and press OK.",
                    ).format(fp.baseObject[0].Label)
                )
            if path is not None and section_moved(fp):
                raise FrameForgeException(
                    translate(
                        "MaxProFrame",
                        "Cutout / Hole: the section of {} was moved on its path. Double-click the cutout, check where it is "
                        "and press OK.",
                    ).format(fp.baseObject[0].Label)
                )
            _, face = cut_face(fp)
            if side_changed(fp, path, face):
                raise FrameForgeException(
                    translate(
                        "MaxProFrame",
                        "Cutout / Hole: it is on another side of {} now. Double-click the cutout, check where it is and press OK.",
                    ).format(fp.baseObject[0].Label)
                )
            if path is None and may_lengthen(fp.baseObject[0]) and measured_from_moved_edge(fp):
                raise FrameForgeException(
                    translate(
                        "MaxProFrame",
                        "Cutout / Hole: a dimension of {} is taken from an edge of the piece that moved without it. Edit the "
                        "sketch and take it from the end that stays.",
                    ).format(fp.Sketch.Label)
                )
            if path is not None:
                bent = _bent_cut(fp, path, face, offsets)
            elif len(offsets) > 1:
                direction = profile_path_direction(fp, face.normalAt(0, 0))
            keep_runs(fp, path, face)
        nothing, warning = False, ""
        try:
            # Ensure the Sketch and baseObject properties are valid.
            if fp.Sketch is None or fp.baseObject is None:
                raise FrameForgeException("Both the Sketch and baseObject properties must be set.")

            # hide trimmed body
            for tb in get_childrens_from_extrudedcutout(fp.baseObject[0]):
                hide(tb)

            cutSketch = fp.Sketch
            selected_object, face_name = fp.baseObject

            face_name = face_name[0]
            selected_face = selected_object.Shape.getElement(face_name)
            normal_vector = selected_face.normalAt(0, 0)

            # Create face from sketch: only closed wires bound a cut.
            myFacesList = [Part.Face(wire) for wire in cutSketch.Shape.Wires if wire.isClosed()]

            if not myFacesList:
                # An empty sketch, or one still being drawn, leaves the body uncut.
                fp.Shape = _uncut_shape(selected_object.Shape)
                self._update_structure_data(fp)
                return ""

            center = cutSketch.Shape.BoundBox.Center
            # The faces of each copy: together where they are not told apart, without a pattern and on a bent piece.
            copies = [myFacesList]
            if direction is not None:
                copies = [[face.translated(direction * offset) for face in myFacesList] for offset in offsets]
                center = Part.Compound([face for faces in copies for face in faces]).BoundBox.Center
            cut_type, depth = fp.CutType, fp.ExtrusionLength.Value
            if bent is not None:
                copies[0], through = bent
                if cut_type == "Through All":
                    cut_type, depth = "Distance", through

            whole = selected_object.Shape
            tools = [cut_tools(whole, faces, -normal_vector, cut_type, depth, center) for faces in copies]
            solids = [solid for tool in tools if tool is not None for solid in tool.Solids]
            if not solids and bent is None:
                fp.Shape = _uncut_shape(whole)
                self._update_structure_data(fp)
                return _idle_warning(fp.baseObject[0], range(len(tools)), offsets)

            # Soustraction (Cut)
            cut_shape = whole.cut(Part.Compound(solids)) if solids else whole
            uncut = cuts_nothing(whole, cut_shape)
            nothing = bent is not None and uncut
            if not nothing:
                # Assigne la forme au FeaturePython
                fp.Shape = cut_shape

                self._update_structure_data(fp)
            # What a small cutout takes off a large piece is lost in the rounding of its volume: told on the cutout then.
            if bent is None and (uncut or len(tools) > 1):
                try:
                    # Swept along its own plane a sketch makes no solid that idle_tools could judge.
                    flat = all(abs(face.normalAt(0, 0).dot(normal_vector)) < 1e-7 for face in copies[0])
                    idle = range(len(tools)) if flat and uncut else idle_tools(whole, tools)
                    warning = _idle_warning(fp.baseObject[0], idle, offsets)
                except Part.OCCError:
                    pass  # The cut is made: only its warning cannot be told.

        except FrameForgeException as e:
            App.Console.PrintError(f"Error: {e}\n")
        if nothing:
            # Left off the piece as it was bent, or drawn there: never an uncut piece that looks right.
            raise FrameForgeException(_nothing_cut(fp.baseObject[0]))
        return warning

    def _update_structure_data(self, obj):
        prof = get_profile_from_extrudedcutout(obj)
        trim_prof = get_trimmedprofile_from_extrudedcutout(obj)

        obj.PID = str(prof.PID)
        obj.Width = prof.ProfileWidth
        obj.Height = prof.ProfileHeight
        obj.Family = prof.Family
        if not hasattr(obj, "CatalogFamily"):
            obj.addProperty("App::PropertyString", "CatalogFamily", "Profile", "")
            obj.setEditorMode("CatalogFamily", 1)
        cat_fam = getattr(prof, "CatalogFamily", None)
        obj.CatalogFamily = cat_fam if cat_fam is not None else getattr(prof, "Family", "")
        obj.CustomProfile = prof.CustomProfile
        obj.SizeName = prof.SizeName
        obj.Material = prof.Material
        obj.ApproxWeight = prof.ApproxWeight
        obj.Price = prof.Price

        obj.Length = cut_length(obj)

        obj.CuttingAngleA, obj.CuttingAngleB = readable_trimmed_cutting_angles(prof, trim_prof)


class ViewProviderExtrudedCutout:
    """Part WB style ViewProvider."""

    def __init__(self, obj):
        """Set this object to the proxy object of the actual view provider"""
        obj.Proxy = self

    def attach(self, vobj):
        """Setup the scene sub-graph of the view provider, this method is mandatory"""
        self.ViewObject = vobj
        self.Object = vobj.Object
        return

    def updateData(self, fp, prop):
        """If a property of the handled feature has changed we have the chance to handle this here"""
        return

    def getDisplayModes(self, obj):
        """Return a list of display modes."""
        modes = []
        return modes

    def getDefaultDisplayMode(self):
        """Return the name of the default display mode. It must be defined in getDisplayModes."""
        return "FlatLines"

    def setDisplayMode(self, mode):
        """Map the display mode defined in attach with those defined in getDisplayModes.
        Since they have the same names nothing needs to be done. This method is optional.
        """
        return mode

    def claimChildren(self):
        childrens = [self.Object.baseObject[0], self.Object.Sketch]
        if len(childrens) > 0:
            for child in childrens:
                if child:
                    hide(child)
        return childrens

    def onChanged(self, vp, prop):
        pass

    def onDelete(self, fp, sub):
        """Show the base and the sketch again; in a Folded Bar the bar folds the base again and keeps it hidden."""
        from freecad.maxproframe.folded_bar import release_piece

        obj = self.Object
        folded = any(is_foldedbar(parent) and obj in parent.Segments for parent in obj.InList)
        release_piece(obj)
        if obj.baseObject and not folded:
            obj.baseObject[0].ViewObject.Visibility = True
        if self.Object.Sketch:
            self.Object.Sketch.ViewObject.Visibility = True
        return True

    def __getstate__(self):
        """When saving the document this object gets stored using Python's cPickle module.
        Since we have some un-pickable here -- the Coin stuff -- we must define this method
        to return a tuple of all pickable objects or None.
        """
        return None

    def __setstate__(self, state):
        """When restoring the pickled object from document we have the chance to set some
        internals here. Since no data were pickled nothing needs to be done here.
        """
        return None

    def setEdit(self, vobj, mode):
        if mode != 0:
            return None

        import freecad.maxproframe.create_extruded_cutout_tool

        taskd = freecad.maxproframe.create_extruded_cutout_tool.CreateExtrudedCutoutTaskPanel(self.Object)
        Gui.Control.showDialog(taskd)
        return True

    def unsetEdit(self, vobj, mode):
        if mode != 0:
            return None

        Gui.Control.closeDialog()
        return True

    def edit(self):
        Gui.ActiveDocument.setEdit(self.Object, 0)

    def setupContextMenu(self, vobj, menu):
        """Edit sketch: open the sketch of the cutout in the Sketcher."""
        sketch = vobj.Object.Sketch
        action = menu.addAction(translate("MaxProFrame", "Edit sketch"))
        action.setObjectName("edit_cutout_sketch")
        action.setEnabled(sketch is not None)
        if sketch is None:
            return
        if getattr(sketch, "ViewObject", None) is not None:
            action.setIcon(sketch.ViewObject.Icon)
        doc_name, name = sketch.Document.Name, sketch.Name

        def edit_sketch():
            from freecad.maxproframe.create_extruded_cutout_tool import _edit_sketch

            _edit_sketch(doc_name, name)

        action.triggered.connect(edit_sketch)

    def getIcon(self):
        """The icon of the Cutout / Hole command, so the tree tells cutouts apart from profiles and trims."""
        return os.path.join(ICONPATH, "cutout-hole.svg")
