import math
import os

import BOPTools.SplitAPI
import FreeCAD as App
import FreeCADGui as Gui
import Part

from freecad.maxproframe._utils import (
    add_custom_profile_link,
    get_childrens_from_trimmedbody,
    get_profile_from_trimmedbody,
    hide,
    is_extrudedcutout,
    is_foldedbar,
    is_profile,
    is_trimmedbody,
    length_along_normal,
    readable_trimmed_cutting_angles,
    restore_custom_profile_link,
    restore_length,
)
from freecad.maxproframe.bent_axis import PLACED_TOLERANCE, STRAIGHT_SIDE, bent_ends, bent_path, path_marks, same_path
from freecad.maxproframe.ff_tools import ICONPATH, translate
from freecad.maxproframe.miter_geometry import (
    MOVED_TOLERANCE,
    SECTIONS,
    TOLERANCE,
    Member,
    MiterError,
    MiterPlane,
    _reach,
    miter_plane,
    path_end,
    real_stretch,
)
from freecad.maxproframe.miter_joints import meeting_pairs
from freecad.maxproframe.profile import _reach_across, cut_normals, cut_slope
from freecad.maxproframe.profile_chain import bent_problem, is_bent, is_chain, miter_problem, refuse_bent, refuse_chain
from freecad.maxproframe.version import __version__ as ff_version
from freecad.maxproframe.view_restore import restore_view

# TrimmedProfileType -> TrimmedProfile method giving (body shape, cut shapes).
JOINTS = {"Notch": "_notch", "End Miter": "_end_miter", "Extend Cut": "_extend_cut"}
# TrimmedProfileType -> tree icon: the icon of the command making that joint.
JOINT_ICONS = {"Notch": "corner-notch.svg", "End Miter": "corner-end-miter.svg", "Extend Cut": "corner-end-trim.svg"}
# Distance, in mm, within which the profile axis still counts as crossing a target face.
CROSSING_TOLERANCE = 1e-4
# KeepEnd values: the automatic rule, or the axis end whose piece stays when the target crosses the profile.
AUTO, START, END = "Auto", "Start", "End"
KEEP_ENDS = [AUTO, START, END]
# Tolerances, in mm, tried in turn to grow a target that is no straight profile by the gap of a Notch:
# nearly tangent faces (a fillet meeting a tapered flange) make the finest one fail.
NOTCH_OFFSET_TOLERANCES = (1e-6, 1e-3)
# Share of the section area a grown section may miss and still count as holding it.
NOTCH_SECTION_TOLERANCE = 1e-6
# (document name, trim name) -> the moves between the containers of its body and of its targets its last
# recompute used. Kept out of the proxy, which is saved with the document.
_TRIM_MOVES = {}
# Prefix FreeCAD gives a linked element it cannot find any more after the linked shape changed, as Drill Hole reads it.
MISSING_ELEMENT_PREFIX = "?"
# Part of its volume by which a profile may differ from its end face extruded along it and still be that prism.
PRISM_TOLERANCE = 1e-6
# Distance (mm) and angle (radians) within which a face of a target lies on the plane of the face a trim ended on.
FACE_TOLERANCE = 1e-3
FACE_ANGLE_TOLERANCE = 1e-5
# (document name, trim name) -> (target name, face name, point, normal): the face of its target an Extend Cut
# ends on, its point and normal in the frame of the path of the profile the target is built on. Taken from the
# face its link names when the link is set, on opening and after an Undo or Redo, and from every face found on
# its plane again, so a face FreeCAD loses or names after another face on the next change is found again.
# Of a bent target: (target name, face name, path_marks, *_side_place), only from the link. The face name is the one the
# last recompute linked, "" while an Undo or Redo sets the link (_link_untouched).
_TARGET_FACES = {}
# (document name, trim name) -> whether the piece a Notch kept at its last recompute reaches the axis start, so
# reading its end (cut angles, describe) needs no second crossing test.
_NOTCH_KEPT_START = {}
# (document name, trim name) -> the miter planes of the End Miter being recomputed, for the cut angles read from it at the
# end of the recompute not to work them out again. Only during that recompute.
_MITER_PLANES = {}
# Hidden property of an End Miter or an Extend / Cut of a bent piece: what its last recompute worked out
# (keep_bent_miters).
BENT_MITERS = "BentMiters"
# Hidden property of an Extend / Cut of a bent piece: whether the path was "Bent" or "Straight" when the side it keeps was
# last chosen (path_kind). A recompute only writes the first one, the user the others: a path of the other kind asks again.
CUT_PATH = "CutPath"
# Hidden property of a trim: whether a beveled end of a straight piece it extends is left whole. Those saved before it
# lack it and leave a slot where the bevel was, until the panel changes them: a hole or a cutout made on one stands on
# its faces and vertices, which change with the slot.
WHOLE_ENDS = "WholeEnds"
# Hidden property of a Notch made by one cut, and of an End Miter that extends its piece by making it longer, both
# faster. One saved without it is made as it was, by splitting its body or by joining a prism to each end: its faces are
# told by other names, and the holes and cutouts on them could move.
ONE_CUT = "OneCut"
# Hidden property of an End Miter that cuts one of the two corners where its piece and its partner meet: the end of the
# path of its piece it cuts, "Start" or "End" as KeepEnd names them. Without it, every end a boundary meets.
MITER_END = "MiterEnd"


def _container_placement(obj):
    """Global placement of the container (Part, Body) of ``obj``, identity outside any."""
    group = obj.getParentGeoFeatureGroup()
    return group.getGlobalPlacement() if group is not None else App.Placement()


def in_frame_of(body, obj, shape):
    """``shape``, local to the container of ``obj``, in the coordinates of the container of ``body``."""
    move = _container_placement(body).inverse().multiply(_container_placement(obj))
    if shape is None or move.isIdentity():
        return shape
    shape = shape.copy()
    shape.transformShape(move.toMatrix())
    return shape


def _target_moves(trim):
    """The moves ``in_frame_of`` applies to each target of ``trim``."""
    body = trim.TrimmedBody
    return [
        _container_placement(body).inverse().multiply(_container_placement(target))
        for target, _ in trim.TrimmingBoundary
    ]


def _moved_since_recompute(trim):
    """Whether a target of ``trim`` moved against its body since its last recompute (always, without one)."""
    used = _TRIM_MOVES.get((trim.Document.Name, trim.Name))
    moves = _target_moves(trim)
    return used is None or len(used) != len(moves) or any(not a.isSame(b, TOLERANCE) for a, b in zip(used, moves))


def face_normal(face):
    """Normal of the flat ``face``, read on the face itself: (0, 0) may lie off it, where a NURBS can look the other way."""
    return face.normalAt(*face.Surface.parameter(face.CenterOfMass))


def _containers(obj):
    """The containers (Part, Body) holding ``obj``, innermost first."""
    chain = []
    group = obj.getParentGeoFeatureGroup() if obj is not None else None
    while group is not None and group not in chain:
        chain.append(group)
        group = group.getParentGeoFeatureGroup()
    return chain


def trims_moved_by(group):
    """The trims a new placement of ``group`` moves against their target: it holds the body or the target, not both."""
    trims = []
    for obj in group.Document.Objects:
        if not isinstance(getattr(obj, "Proxy", None), TrimmedProfile) or obj.TrimmedBody is None:
            continue
        in_body = group in _containers(obj.TrimmedBody)
        if any(in_body != (group in _containers(target)) for target, _ in obj.TrimmingBoundary):
            trims.append(obj)
    return trims


class TrimPlacementObserver:
    """Touches the trims a moved Part concerns: a trim links its body and target, not the Parts holding them.

    A link to those Parts would make a cycle (the trim lives in the Part of its body), so the next recompute
    of the document is what moves the cut. A placement set again to where the trim already saw it (an
    expression recomputing its Part after the trim) leaves the trim alone.

    It also releases what is kept by object name: the sections of a profile whose shape changes, and everything of an
    object deleted or whose document closes.
    """

    def slotChangedObject(self, obj, prop):
        if prop == "Shape":
            SECTIONS.pop((obj.Document.Name, obj.Name), None)
            return
        # Opening a document sets every placement: the trims saved with it are already where they belong.
        if prop != "Placement" or getattr(obj.Document, "Restoring", False):
            return
        if not obj.hasExtension("App::GeoFeatureGroupExtension"):
            return
        for trim in trims_moved_by(obj):
            if _moved_since_recompute(trim):
                trim.touch()

    def slotDeletedObject(self, obj):
        for kept in (_TRIM_MOVES, _TARGET_FACES, _NOTCH_KEPT_START, SECTIONS):
            kept.pop((obj.Document.Name, obj.Name), None)

    def slotUndoDocument(self, doc):
        remember_target_faces(doc)

    def slotRedoDocument(self, doc):
        remember_target_faces(doc)

    def slotDeletedDocument(self, doc):
        for kept in (_TRIM_MOVES, _TARGET_FACES, _NOTCH_KEPT_START, SECTIONS):
            for key in [key for key in kept if key[0] == doc.Name]:
                del kept[key]


# The key ``observers`` installs ``TrimPlacementObserver`` under.
TRIM_PLACEMENT_OBSERVER_KEY = "trimmed_profile.TrimPlacementObserver"


def ensure_observer():
    """The ``TrimPlacementObserver``, installed on first use of a trim."""
    from freecad.maxproframe import observers

    return observers.ensure(TRIM_PLACEMENT_OBSERVER_KEY, TrimPlacementObserver)


def is_flat_face(face):
    """Whether ``face`` is a flat face, whatever its surface type (a plane, or a flat NURBS)."""
    return isinstance(face, Part.Face) and face.findPlane() is not None


def _own_placement(obj):
    """Placement of ``obj`` in its container, as FreeCAD places its shape (a Link's included)."""
    return App.Placement(obj.getLinkedObject(True, App.Matrix())[1])


def _path_frame(profile):
    """Global placement of the path of ``profile``: where its attachment puts it, before its own offset.

    The attachment offset turns and moves the section (RotationAngle, OffsetX, OffsetY): left out, a face
    keeps its place in this frame only while the section stays as it was. The turn of a bent or welded piece to
    its bending plane (BendRoll) is of the path: the upright frame may turn over as its sketch is tilted, the section not.
    """
    refuse_chain(profile, MiterError)
    return _without_offset(profile, _container_placement(profile).multiply(_own_placement(profile)))


def _without_offset(profile, placement):
    """The frame of the path of ``profile`` where ``placement`` is that of its section (_path_frame)."""
    if getattr(profile, "MapMode", "Deactivated") != "Deactivated" and hasattr(profile, "AttachmentOffset"):
        placement = placement.multiply(profile.AttachmentOffset.inverse())
        roll = App.Rotation(App.Vector(0, 0, 1), getattr(profile, "BendRoll", 0.0))
        placement = placement.multiply(App.Placement(App.Vector(), roll))
    return placement


def _target_frame(target):
    """Placement, in the coordinates of the shape of ``target``, of the path of the profile it is built on.

    A piece moves with the path of its profile: its side faces keep their normal and their distance to the
    axis in this frame, wherever a new size of the sketch takes the path. A Link stands for the piece it
    links, moved where the Link puts it.
    """
    linked, matrix = target.getLinkedObject(True, App.Matrix())
    frame = _container_placement(linked).inverse().multiply(_path_frame(get_profile_from_trimmedbody(linked)))
    if linked is not target:
        # The Link places the shape of the linked piece instead of its own placement.
        own = linked.getLinkedObject(True, App.Matrix())[1]
        frame = App.Placement(matrix.multiply(own.inverse())).multiply(frame)
    return frame


def _face_snapshot(target, face, name):
    """(point, normal) of the flat ``face`` ``name`` of ``target`` in the frame of the profile it is built on; of a bent
    one, the marks of its path and its _side_place."""
    profile = get_profile_from_trimmedbody(target)
    if is_chain(profile):
        sides = _straight_sides(target)
        return path_marks(profile), *_side_place(sides, next(side for side in sides if side[0] == name))
    frame = _target_frame(target).inverse()
    return frame.multVec(face.CenterOfMass), frame.Rotation.multVec(face_normal(face))


def _straight_sides(target):
    """[(face name, face, run, normal, offset)] of the flat sides of the straight runs of the bent piece ``target``:
    ``run`` by its place in the path, ``normal`` and the distance along it (mm) in the frame of the path there."""
    profile, path, sides = get_profile_from_trimmedbody(target), bent_path(target, MiterError), []
    for index, face in enumerate(target.Shape.Faces, 1):
        place = path.locate_face(face) if is_flat_face(face) else None
        if place is None or place.kind != STRAIGHT_SIDE or not path.holds(place.stretch, face.CenterOfMass):
            continue
        frame = _without_offset(profile, place.stretch.frame).inverse()
        normal, run = frame.Rotation.multVec(face_normal(face)), path.stretches.index(place.stretch)
        sides.append((f"Face{index}", face, run, normal, frame.multVec(face.CenterOfMass).dot(normal)))
    return sides


def _side_place(sides, side):
    """(run, normal, rank, count) that tell ``side`` among ``sides`` (_straight_sides) whatever the size of the section:
    its plane is the ``rank``-th of the ``count`` its run has that look the same way."""
    _, _, run, normal, offset = side
    alike = sorted(at for *_, other, way, at in sides if other == run and way.getAngle(normal) < PLACED_TOLERANCE)
    planes = [at for before, at in zip([-math.inf, *alike], alike) if at - before > FACE_TOLERANCE]
    return run, normal, sum(at <= offset + FACE_TOLERANCE for at in planes), len(planes)


def target_problem(target, sub, body=None):
    """Why an Extend / Cut of ``body`` cannot end on the face ``sub`` ("": none) of ``target`` for being bent, or None."""
    problem, profile = miter_problem(target, body), get_profile_from_trimmedbody(target)
    if problem is not None or not is_chain(profile):
        return problem
    try:
        if any(side[0] == sub for side in _straight_sides(target)):
            return None
    except MiterError as error:
        return str(error)
    return translate(
        "MaxProFrame",
        "{} is a bent piece: pick a flat face of one of its straight runs, not the whole piece, a bend or an end.",
    ).format(profile.Label)


def take_target_face(fp):
    """Remember the face the link of the trim ``fp`` names now as the face it ends on; forget it without one.

    For a link set, opened or put back by Undo / Redo: the shapes are the ones the face was picked on.
    Only an Extend / Cut links a face.
    """
    key = (fp.Document.Name, fp.Name)
    try:
        target, subs = fp.TrimmingBoundary[0] if fp.TrimmingBoundary else (None, ())
        sub = subs[0] if subs else ""
        face = target.getSubObject(sub) if sub and not sub.startswith(MISSING_ELEMENT_PREFIX) else None
        if is_flat_face(face):
            told = "" if fp.Document.Transacting else sub
            _TARGET_FACES[key] = (target.Name, told, *_face_snapshot(target, face, sub))
            return
    except Exception:
        # The next recompute reports what is wrong with the target.
        pass
    _TARGET_FACES.pop(key, None)


def _link_untouched(fp):
    """Whether the link of ``fp`` to a face of a bent target is the one its last recompute left, not set by the Undo or Redo
    just done. The names a recompute links are in no step: after one the link may name another face, not the one kept.
    """
    kept = _TARGET_FACES.get((fp.Document.Name, fp.Name), ())
    if len(kept) < 5 or not fp.TrimmingBoundary:
        return False
    target, subs = fp.TrimmingBoundary[0]
    return target is not None and (target.Name, subs[0].removeprefix(MISSING_ELEMENT_PREFIX)) == kept[:2]


def remember_target_faces(doc):
    """After an Undo or Redo, every trim of ``doc`` remembers the face its link names in the state brought back.

    A trim deleted and brought back, or whose link was set back, is as it was. The links Undo sets one by one
    are read again here, once every shape is back.
    """
    for obj in doc.Objects:
        if isinstance(getattr(obj, "Proxy", None), TrimmedProfile) and not _link_untouched(obj):
            take_target_face(obj)


def _on_plane(face, point, normal):
    """Whether ``face`` is flat, looks along ``normal`` and its plane holds ``point``."""
    if not is_flat_face(face):
        return False
    return (
        face_normal(face).getAngle(normal) < FACE_ANGLE_TOLERANCE
        and abs((point - face.CenterOfMass).dot(normal)) <= FACE_TOLERANCE
    )


def _face_on_plane(target, name, point, normal):
    """(face, face name, True) of ``target`` on the plane through ``point`` with ``normal``, or None.

    The face called ``name`` when it is on the plane, else the one nearest ``point``.
    """
    # Part.getShape: a Link has its shape there, as getSubObject reads its faces.
    faces = [(f"Face{index}", face) for index, face in enumerate(Part.getShape(target).Faces, 1)]
    faces = [(face_name, face) for face_name, face in faces if _on_plane(face, point, normal)]
    named = [(face, face_name, True) for face_name, face in faces if face_name == name]
    if named:
        return named[0]
    nearest = min(faces, key=lambda item: item[1].distToShape(Part.Vertex(point))[0], default=None)
    return None if nearest is None else (nearest[1], nearest[0], True)


def _between(ends, origin, normal):
    """Whether the plane through ``origin`` with ``normal`` lies strictly between the two ``ends``."""
    start, end = ((point - origin).dot(normal) for point in ends)
    return start * end < 0 and min(abs(start), abs(end)) > TOLERANCE


class BentMember(Member):
    """A bent piece for End Miter and Extend / Cut: each of its ends is that of a straight bar along the run it
    finishes in.

    ``edge``: the lines of those two runs, from end A to end B; the start of the member is end A. As for a straight
    piece (real_stretch), an end that a trim moved is where the piece ``body`` ends now. ``miters``: the cuts of the
    trims of ``body`` (bent_miters).
    """

    def __init__(self, body):
        self.profile = profile = get_profile_from_trimmedbody(body)
        self.section, runs, self.closed = profile.Proxy.bent_parts(profile)
        self.ends = bent_ends(runs, App.Placement())
        self.miters = bent_miters(body)
        self.frames = [profile.Placement.multiply(end.frame) for end in self.ends]
        self.moved = [self._moved(at) for at in (0, 1)]
        lines = []
        for frame, end, moved, way in zip(self.frames, self.ends, self.moved, (-1, 1)):
            # In a bend, only its tangent: ``check_end`` refuses it.
            points = [frame.multVec(App.Vector(0, 0, z)) for z in (moved, moved - way * (end.straight or 1))]
            lines.append(Part.LineSegment(*points[::-way]).toShape())
        self.edge = tuple(lines)

    def _offset(self, at):
        """How far (mm) the profile goes past end ``at`` (0: A, 1: B) of its path."""
        return self.profile.OffsetB if at else self.profile.OffsetA

    def end_bar(self, at, miters=None):
        """The straight run at end ``at`` with its cuts, in the frame of that end of the profile, offset included."""
        straight = self.ends[at].straight + self._offset(at)
        bar = self.profile.Proxy.end_bar(self.profile, self.section, self.miters if miters is None else miters)
        return bar(-straight if at else 0, 0 if at else straight, at)

    def _moved(self, at):
        """Z of the end ``at`` in its frame: 0, or where the trims under this piece left it."""
        if at not in self.miters:
            return 0
        way, axis = 1 if at else -1, App.Vector(0, 0, 1)
        now, before = (_reach(self.end_bar(at, miters), App.Vector(), axis)[at] for miters in (None, {}))
        return 0 if abs(now - before) <= MOVED_TOLERANCE else now + way * self._offset(at)

    def section_at(self, at_start):
        at = 0 if at_start else 1
        return self.section.transformed(
            self.frames[at].multiply(App.Placement(App.Vector(0, 0, self.moved[at]), App.Rotation())).toMatrix()
        )

    def _end_frame(self, at_start):
        return *path_end(self.edge, at_start), None

    def far_point(self, at_start):
        inward, centroid = self.end(at_start)[1:]
        return centroid + inward * self.ends[0 if at_start else 1].straight

    def check_end(self, at_start):
        """MiterError when that end takes no miter nor trim."""
        name = "A" if at_start else "B"
        if self.closed:
            raise MiterError(
                translate(
                    "MaxProFrame", "{}: its path is closed: its two ends meet at one joint, where no cut can be made"
                ).format(self.profile.Label)
            )
        if not self.ends[0 if at_start else 1].edges:
            raise MiterError(
                translate(
                    "MaxProFrame",
                    "{}: its end {} finishes in a bend: an end is cut on a straight run only, add one there",
                ).format(self.profile.Label, name)
            )

    def cut(self, plane):
        """(slope, past) of the MiterPlane ``plane`` at the end it cuts, as Profile.mitered takes it."""
        at = 0 if plane.at_start else 1
        local = self.frames[at].inverse()
        kept, origin = local.Rotation.multVec(plane.normal), local.multVec(plane.origin)
        return complex(kept.x, kept.y) / abs(kept.z), -kept.dot(origin) / abs(kept.z) - self._offset(at)

    def go_on(self, at, cut, cuts):
        """Whether ``cut`` (slope, past) is anywhere past the end ``at``, which then goes on to it, and those of the
        ``cuts`` of the trims under it that are left: on a straight piece the section is added from the end on, over
        all they took off past it; what they cut into the piece stays cut."""
        end = (self.moved[at] if at else -self.moved[at]) - self._offset(at)
        if _reach_across(self.section, -cut[0]) + cut[1] <= end + TOLERANCE:
            return False, cuts
        return True, [
            (slope, past) for slope, past in cuts if _reach_across(self.section, slope) - past > MOVED_TOLERANCE - end
        ]

    def reaches(self, at, cut, cuts):
        """Whether the end ``at`` ends on the plane of ``cut`` (slope, past) over ``cuts``, those of go_on, at least in
        part. A cut that takes all of the straight run is not told here (Profile._beveled_ends)."""
        if not cuts:
            return True
        (slope, past), way = cut, 1 if at else -1
        bar = self.end_bar(at, {at: ([*cuts, cut], True)})
        point, outward = App.Vector(0, 0, way * past), App.Vector(-slope.real, -slope.imag, way).normalize()
        return not bar.Solids or any(_on_plane(face, point, outward) for face in bar.Faces)

    def check_reach(self, at, cut, cuts, body):
        """MiterError when a trim of ``body`` stops ``cut`` before its plane (reaches), naming that trim: without it and
        those over it, the cut reaches."""
        if self.reaches(at, cut, cuts):
            return
        while not self.reaches(at, cut, self.go_on(at, cut, bent_miters(body.TrimmedBody).get(at, ([],))[0])[1]):
            body = body.TrimmedBody
        raise MiterError(
            translate(
                "MaxProFrame",
                "{}: the cut at end {} does not reach its target: {}, made before it, left that end shorter: change or "
                "delete it",
            ).format(self.profile.Label, "AB"[at], body.Label)
        )


def bent_miters(piece):
    """The cuts of the End Miters and the Extend / Cuts ``piece`` is made of over a bent profile, as Profile.mitered
    takes them: {end (0: A, 1: B): ([(slope, past)], extended)}.

    Those of its last recompute, as a straight piece has its solid: worked out again, each piece would work out those of
    its boundaries, and theirs. MiterError when it was never recomputed.
    """
    if not is_trimmedbody(piece):
        return {}
    if BENT_MITERS not in piece.PropertiesList:
        raise MiterError(f"{piece.Label}: its cut is not worked out yet, recompute it")
    found = {}
    for end, extended, x, y, past in zip(*[iter(getattr(piece, BENT_MITERS))] * 5):
        found.setdefault(int(end), ([], bool(extended)))[0].append((complex(x, y), past))
    return found


def keep_bent_miters(piece, miters):
    """Keep ``miters`` (work_out_bent_miters) in ``piece``, saved, undone and copied with its solid: five numbers per
    plane, in the frame of its end."""
    if BENT_MITERS not in piece.PropertiesList:
        piece.addProperty("App::PropertyFloatList", BENT_MITERS, "TrimmedProfile", "", 0, True, True)
    kept = [
        (end, extended, slope.real, slope.imag, past)
        for end, (planes, extended) in miters.items()
        for slope, past in planes
    ]
    setattr(piece, BENT_MITERS, [float(value) for plane in kept for value in plane])


def work_out_bent_miters(piece):
    """The bent_miters of the End Miter or Extend / Cut ``piece``, from those of its body and of its boundaries.

    An Extend / Cut that goes past the end of the path leaves out the bevel there, as an End Miter that extends does;
    one that only cuts keeps it. MiterError when a trim under it stops it before its plane (check_reach).
    """
    body, trim = piece.TrimmedBody, piece.TrimmedProfileType == "Extend Cut"
    found = bent_miters(body)
    if trim:
        # Its ends are those of the profile, whatever trims are under it, as for a straight piece.
        member = BentMember(get_profile_from_trimmedbody(body))
        planes, tool = [piece.Proxy.extend_cut_plane(piece, member)], translate("MaxProFrame", "Extend / Cut")
    else:
        member, tool = BentMember(body), "End Miter"
        planes = [plane.shifted(piece.MiterGap.Value / 2.0) for plane in piece.Proxy.miter_planes(piece, member)]
    cuts = [(0 if plane.at_start else 1, member.cut(plane)) for plane in planes]
    if trim or piece.MiterExtend:
        for plane, (at, cut) in zip(planes, cuts):
            plane.extension(tool)  # Too far is an error, as for a straight piece.
            under, extended = found.get(at, ([], False))
            longer, under = member.go_on(at, cut, under)
            member.check_reach(at, cut, under, body)
            found[at] = under, extended or longer or not trim
    for at, cut in cuts:
        under, extended = found.get(at, ([], False))
        found[at] = [*under, cut], extended
    return found


def saved_end(fp):
    """The KeepEnd of the end that the last recompute of the Extend / Cut ``fp`` of a bent piece cut, read in what it kept
    (BentMiters); AUTO when that does not tell one end."""
    if fp.TrimmedProfileType != "Extend Cut" or not getattr(fp, BENT_MITERS, ()) or fp.TrimmedBody is None:
        return AUTO
    try:
        now, before = bent_miters(fp), bent_miters(fp.TrimmedBody)
    except MiterError:  # Its body was never recomputed.
        return AUTO
    cut = [at for at in now if now[at] != before.get(at)]
    return (END, START)[cut[0]] if len(cut) == 1 else AUTO


def keep_saved_end(fp):
    """Make the Extend / Cut ``fp`` of a bent piece, saved on Auto, hold the end it cut (saved_end), as a new one does."""
    if getattr(fp, "KeepEnd", None) != AUTO or path_kind(fp) != "Bent" or asks_side(fp):
        return
    if saved_end(fp) != AUTO:
        fp.KeepEnd = saved_end(fp)


def _open_outline(section):
    """Whether the outline of the flat face ``section`` goes inward somewhere: it has points on both sides of one of its
    edges, taken as chords when they are curved."""
    normal = section.normalAt(0, 0)
    edges = [edge.discretize(2 if isinstance(edge.Curve, Part.Line) else 9) for edge in section.OuterWire.Edges]
    points = [point for chords in edges for point in chords]
    for chords in edges:
        for start, end in zip(chords, chords[1:]):
            aside = normal.cross(end - start).normalize()
            off = [(point - start).dot(aside) for point in points]
            if min(off) < -FACE_TOLERANCE and max(off) > FACE_TOLERANCE:
                return True
    return False


def _merged(shape):
    """``shape`` with its faces on one surface made one; as it is, with lines on them, when FreeCAD cannot do it, as on
    some pipes."""
    try:
        return shape.removeSplitter()
    except Part.OCCError:
        return shape


def _same_solid(a, b):
    """Whether ``a`` and ``b``, the end of a profile and that end once other tools worked on it, are the same. Told by
    volume and center: a cut between two equal pipes may leave all of one. The rounding of the volume of a boolean grows
    with it: up to 4e-9 of it was seen on large sections."""
    if abs(a.Volume - b.Volume) > max(CROSSING_TOLERANCE, 2e-8 * a.Volume):
        return False
    centers = [sum((s.CenterOfMass * s.Volume for s in shape.Solids), App.Vector()) for shape in (a, b)]
    return (centers[0] - centers[1]).Length <= MOVED_TOLERANCE * max(a.Volume, 1)


def ends_whole_once_changed(fp):
    """Whether the trim ``fp``, saved with WHOLE_ENDS or not, leaves its ends whole once a panel changes it: not one saved
    before with a cutout or a drill hole on it: the face or the corner it goes by may go with the slot."""
    return getattr(fp, WHOLE_ENDS, False) or not any(map(is_extrudedcutout, fp.InListRecursive))


def leave_ends_whole(fp, whole=True):
    """Make the trim ``fp`` leave whole a beveled end it extends, or not (WHOLE_ENDS)."""
    if WHOLE_ENDS not in fp.PropertiesList:
        if not whole:
            return
        fp.addProperty("App::PropertyBool", WHOLE_ENDS, "TrimmedProfile", "", 0, True, True)
    if getattr(fp, WHOLE_ENDS) != whole:
        setattr(fp, WHOLE_ENDS, whole)


def cut_once(fp):
    """Make the new Notch or End Miter ``fp`` the faster way (ONE_CUT)."""
    fp.addProperty("App::PropertyBool", ONE_CUT, "TrimmedProfile", "", 0, True, True)
    setattr(fp, ONE_CUT, True)


def set_miter_end(fp, end):
    """Make the End Miter ``fp`` cut only the ``end`` (START or END) of the path of its piece; None: every end a boundary
    meets (MITER_END)."""
    if MITER_END not in fp.PropertiesList:
        if end is None:
            return
        fp.addProperty("App::PropertyString", MITER_END, "TrimmedProfile", "", 0, True, True)
    setattr(fp, MITER_END, end or "")


def path_kind(fp):
    """Whether the path of the piece the trim ``fp`` cuts is "Bent" or "Straight"."""
    return "Bent" if is_bent(get_profile_from_trimmedbody(fp.TrimmedBody)) else "Straight"


def chosen_path(fp):
    """The kind of path the side of the Extend / Cut ``fp`` was last chosen on: CUT_PATH or, without it, whether it ever cut
    a bent piece, which keeps BENT_MITERS at every recompute, also in the versions before CUT_PATH."""
    return getattr(fp, CUT_PATH, "") or ("Bent" if BENT_MITERS in fp.PropertiesList else "Straight")


def asks_side(fp):
    """Whether the side the Extend / Cut ``fp`` keeps was chosen on a path of the other kind: KeepEnd names an end of the path
    as it runs, which may be the other one now; and Auto may take the other leg of a piece bent since. Nothing was chosen
    before its first cut. Auto set by hand on a bent piece was chosen on it, and goes on working the side out."""
    if fp.TrimmedProfileType != "Extend Cut" or fp.TrimmedBody is None or fp.Shape.isNull():
        return False
    now = path_kind(fp)
    if now == "Straight" and not getattr(fp, CUT_PATH, "") and getattr(fp, "KeepEnd", AUTO) == AUTO:
        return False  # Bent for a while in a version before CUT_PATH: straight, Auto cuts it as it always did.
    return chosen_path(fp) != now


def _keep_path(fp, kind):
    if CUT_PATH not in fp.PropertiesList:
        fp.addProperty("App::PropertyString", CUT_PATH, "TrimmedProfile", "", 0, True, True)
    if getattr(fp, CUT_PATH) != kind:
        setattr(fp, CUT_PATH, kind)


def confirm_side(fp):
    """Take the side the trim ``fp`` keeps for the one chosen on its path as it is now. Not while its body is in error: it
    is not cut again then, and nobody saw what is confirmed."""
    if asks_side(fp) and fp.TrimmedBody.isValid():
        _keep_path(fp, path_kind(fp))


class TrimmedProfile:
    def __init__(self, obj):
        ensure_observer()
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

        obj.addProperty(
            "App::PropertyLink", "TrimmedBody", "TrimmedProfile", translate("App::Property", "Body to be trimmed")
        ).TrimmedBody = None
        obj.addProperty(
            "App::PropertyLinkSubList",
            "TrimmingBoundary",
            "TrimmedProfile",
            translate("App::Property", "Bodies that define boundaries"),
        ).TrimmingBoundary = None

        obj.addProperty(
            "App::PropertyEnumeration",
            "TrimmedProfileType",
            "TrimmedProfile",
            translate("App::Property", "TrimmedProfile Type"),
        ).TrimmedProfileType = ["Notch", "End Miter", "Extend Cut"]
        obj.addProperty(
            "App::PropertyBool",
            "MiterExtend",
            "TrimmedProfile",
            translate("App::Property", "Extend the profile up to the miter plane"),
        ).MiterExtend = True
        obj.addProperty(
            "App::PropertyLength",
            "MiterGap",
            "TrimmedProfile",
            translate("App::Property", "Distance left between the two miter cut faces"),
        ).MiterGap = 0
        obj.addProperty(
            "App::PropertyLength",
            "TrimGap",
            "TrimmedProfile",
            translate(
                "App::Property",
                "Extend / Cut: distance left between the profile end and the target plane."
                " Notch: clearance left all around the target profile.",
            ),
        ).TrimGap = 0
        self.add_keep_end(obj)
        leave_ends_whole(obj)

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
        obj.addProperty("App::PropertyBool", "Cutout", "Structure", "Has Cutout").Cutout = False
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

        obj.Proxy = self

    @staticmethod
    def add_keep_end(obj):
        """Add KeepEnd, set to Auto: trims saved before it existed lack it and behave as Auto."""
        obj.addProperty(
            "App::PropertyEnumeration",
            "KeepEnd",
            "TrimmedProfile",
            translate(
                "App::Property", "Piece kept when the target crosses the profile: Auto, or the one reaching this end"
            ),
        ).KeepEnd = KEEP_ENDS

    def onChanged(self, fp, prop):
        doc = getattr(fp, "Document", None)
        if prop == "TrimmedBody" and doc is not None and not doc.Restoring:
            # Without the GUI there is no ViewProviderTrimmedProfile to hide the body (``updateData``).
            if fp.TrimmedBody is not None and getattr(fp, "ViewObject", None) is None:
                hide_trimmed_body(fp)
            return
        if doc is None or doc.Recomputing or doc.Restoring:
            return
        if prop == "KeepEnd" and not doc.Transacting:
            confirm_side(fp)
        if prop != "TrimmingBoundary":
            return
        # A target set by hand, by the panel or by Undo: its face is the one the link names now (Undo reads
        # it again once every shape is back). FreeCAD renaming a face, and the trim linking a face found
        # again, happen while recomputing and keep the face remembered.
        take_target_face(fp)

    def onDocumentRestored(self, fp):
        """Trims saved with their tip-to-tip length open with their longest side.

        An Extend / Cut remembers the face of its target it ends on as saved: a change of the sketch that
        makes FreeCAD lose its name finds it again.
        """
        ensure_observer()
        restore_length(fp)
        restore_custom_profile_link(fp)
        # Opening never fails on it: the next recompute reports what is wrong with the target.
        take_target_face(fp)
        keep_saved_end(fp)
        restore_view(fp)

    def execute(self, fp):
        if fp.TrimmedBody is None:
            return
        if len(fp.TrimmingBoundary) == 0:
            return
        body, joint = fp.TrimmedBody, fp.TrimmedProfileType
        for piece in (body, *(target for target, _ in fp.TrimmingBoundary)):
            if joint != "Notch":
                problem = miter_problem(piece, None if piece is body else body)
            else:
                problem = bent_problem(piece)
            if problem is not None:
                raise MiterError(problem)
        _TRIM_MOVES[(fp.Document.Name, fp.Name)] = _target_moves(fp)

        profile = get_profile_from_trimmedbody(body)
        if asks_side(fp):
            # Kept before anyone confirms it: Cancel and Undo then ask again.
            _keep_path(fp, chosen_path(fp))
            raise MiterError(
                translate(
                    "MaxProFrame",
                    "{}: its path was bent and now is straight, or the other way round: edit this cut, check the side it "
                    "keeps and press OK, or change it with Flip side",
                ).format(profile.Label)
            )
        if is_bent(profile):
            # Made again with its ends cut as those of straight bars: no other leg of the piece is touched.
            if joint == "Extend Cut":
                self._check_openings(fp, self.extend_cut_plane(fp))
            miters = work_out_bent_miters(fp)
            fp.Shape, length = profile.Proxy.mitered(profile, miters)
            keep_bent_miters(fp, miters)
            if joint == "Extend Cut":
                self._keep_target_face(fp)
                if not getattr(fp, CUT_PATH, ""):
                    _keep_path(fp, "Bent")
            self._update_structure_data(fp, length)
            return

        # One method per joint type: a new joint adds a method instead of growing a chain of cases.
        joint = getattr(self, JOINTS[fp.TrimmedProfileType])
        try:
            self._make_straight(fp, joint)
        finally:
            _MITER_PLANES.pop((fp.Document.Name, fp.Name), None)

    def _make_straight(self, fp, joint):
        """Shape and data of the trim ``fp`` of a straight piece, by its ``joint`` method."""
        body_shape, cut_shapes = joint(fp, fp.TrimmedBody.Shape)
        if cut_shapes is None:
            fp.Shape = body_shape
            self._update_structure_data(fp)
            return

        cut_shape = Part.Shape()
        if len(cut_shapes) > 0:
            cut_shape = Part.Shape(cut_shapes[0])
            for sh in cut_shapes[1:]:
                cut_shape = cut_shape.fuse(sh)

        self.makeShape(fp, cut_shape, body_shape)
        self._update_structure_data(fp)

    def _notch(self, fp, body_shape):
        """(body, cut shapes) of a Notch: the target splits the body, the piece reaching the far end stays. The cut
        shapes are None when the body given is that piece, cut already.

        With a gap the target is grown by it in every direction first, so the kept piece stays that far from it.
        The target is seen where it really is: moved into the coordinates of the container of the body.
        """
        body, target = fp.TrimmedBody, fp.TrimmingBoundary[0][0]
        member = self._miter_member(body)
        target_shape = in_frame_of(body, target, target.Shape)
        # The far end section may lie in a piece an earlier trim removed: the nearest piece stays.
        # Which end is far, and whether the target crosses, come from the real target: the gap only moves the cut.
        kept_start = self._notch_kept_start(fp, member, target_shape)
        _NOTCH_KEPT_START[(fp.Document.Name, fp.Name)] = kept_start
        far_section = member.section_at(kept_start)
        cutter = in_frame_of(body, target, self._notch_cutter(fp, target))
        kept = self._notch_kept_piece(body_shape, cutter, far_section) if getattr(fp, ONE_CUT, False) else None
        if kept is not None:
            return Part.Compound([kept]), None
        pieces = BOPTools.SplitAPI.slice(body_shape, [cutter], mode="Split").Solids
        kept = min(range(len(pieces)), key=lambda index: pieces[index].distToShape(far_section)[0], default=None)
        return body_shape, [Part.Shape(piece) for index, piece in enumerate(pieces) if index != kept]

    @staticmethod
    def _notch_kept_piece(body_shape, cutter, far_section):
        """The piece of ``body_shape`` outside ``cutter`` nearest ``far_section``, or None when a cut does not tell it:
        nothing is cut, or what is in the cutter may be nearer. Splitting the body tells it then, and takes several times
        longer."""
        pieces = body_shape.cut(cutter).Solids
        cut_off = body_shape.Volume - sum(piece.Volume for piece in pieces)
        if cut_off <= max(CROSSING_TOLERANCE, 2e-8 * body_shape.Volume):  # The rounding of a boolean: see _same_solid.
            return None

        def reaches(solid):
            return any(solid.isInside(vertex.Point, TOLERANCE, True) for vertex in far_section.Vertexes)

        near = far_section.BoundBox.intersect(cutter.BoundBox)
        if near and far_section.distToShape(cutter)[0] <= TOLERANCE:
            return None
        reaching = [piece for piece in pieces if reaches(piece)]
        if len(reaching) == 1:
            return reaching[0]
        # An earlier trim took that end off.
        distances = [piece.distToShape(far_section)[0] for piece in pieces]
        if not pieces or min(distances) >= cutter.distToShape(far_section)[0]:
            return None
        return pieces[distances.index(min(distances))]

    def _notch_cutter(self, fp, target):
        """The shape a Notch cuts with, in the container of ``target``: itself, or grown by the gap all around it."""
        gap = fp.TrimGap.Value if hasattr(fp, "TrimGap") else 0.0
        if gap <= 0:
            return target.Shape
        grown = self._grown_profile(target, gap)
        if grown is not None:
            return grown
        reason = ""
        for tolerance in NOTCH_OFFSET_TOLERANCES:
            # Arc joins round the grown edges and corners: the clearance is the gap everywhere, at edges too.
            try:
                grown = target.Shape.makeOffsetShape(gap, tolerance, join=0)
            except Exception as error:
                reason = str(error)
                continue
            if not grown.isNull() and grown.Solids:
                return grown
        raise MiterError(
            translate("MaxProFrame", "Notch: the gap of {} mm cannot be applied to {}. {}")
            .format(f"{gap:g}", target.Label, reason)
            .strip()
        )

    def _grown_profile(self, target, gap):
        """``target`` grown by ``gap``, or None when it is not built on a straight profile.

        The section of its profile is grown by the gap all around in its plane, round at the corners
        (holes shrink), and swept along the profile axis over the length ``target`` reaches, plus the gap
        at each end. Growing the section is exact on every face along the axis, fillets and tapers included,
        where growing the whole solid fails on faces that meet nearly tangent.
        """
        profile = get_profile_from_trimmedbody(target)
        if not is_profile(profile) or profile.Shape.isNull() or target.Shape.isNull():
            return None
        # A profile is its section swept along the Z axis of its placement.
        origin = profile.Placement.Base
        axis = profile.Placement.Rotation.multVec(App.Vector(0, 0, 1))
        base_reach, reach = _reach(profile.Shape, origin, axis), _reach(target.Shape, origin, axis)
        if base_reach is None or reach is None or base_reach[1] - base_reach[0] < TOLERANCE:
            return None
        try:
            member = Member(
                Part.LineSegment(origin + axis * base_reach[0], origin + axis * base_reach[1]).toShape(),
                profile.Shape,
                profile,
            )
            if not member.section.Faces:
                return None
            # A slice may orient its wires against the face (a round tube): fixed, the offset grows the face.
            section = member.section.copy()
            section.fix(TOLERANCE, TOLERANCE, TOLERANCE)
            grown = section.makeOffset2D(gap, join=0)
            # Only a face holding the whole section grows it: anything else is left to the 3D offset.
            if grown.isNull() or not grown.Faces or grown.Area <= section.Area:
                return None
            if abs(grown.common(section).Area - section.Area) > NOTCH_SECTION_TOLERANCE * section.Area:
                return None
        except Exception:
            return None
        at = (member.edge.valueAt(member.param) - origin).dot(axis)
        grown.translate(axis * (reach[0] - gap - at))
        return grown.extrude(axis * (reach[1] - reach[0] + 2 * gap))

    def _end_miter(self, fp, body_shape):
        """(body, cut shapes) of an End Miter: the body is extended up to each miter plane when asked. The cut shapes are
        None when the body given is the piece, cut already."""
        planes = self.miter_planes(fp)
        _MITER_PLANES[(fp.Document.Name, fp.Name)] = planes
        planes = [plane.shifted(fp.MiterGap.Value / 2.0) for plane in planes]
        if fp.MiterExtend:
            longer = self._longer_body(fp, planes) if getattr(fp, ONE_CUT, False) else None
            if longer is not None:
                return longer.cut([plane.removal_volume(longer) for plane in planes]), None
            for plane in planes:
                extension = plane.extension()
                if extension is not None:
                    body_shape = self._whole_end(fp, plane, body_shape).fuse(extension)
            body_shape = _merged(body_shape)
        return body_shape, [plane.removal_volume(body_shape) for plane in planes]

    @staticmethod
    def _longer_body(fp, planes):
        """The piece of the End Miter ``fp`` made again as long as its ``planes`` ask for, in one extrusion: what joining a
        prism to each end gives, several times slower. None when the piece is not a whole profile cut square at both ends:
        what a trim, a hole or a bevel did there has to stay."""
        body = fp.TrimmedBody
        if not is_profile(body) or any(abs(cut_slope(normal)) > 0 for normal in cut_normals(body)):
            return None
        extensions = [plane.extension() for plane in planes]
        origin, axis = body.Placement.Base, body.Placement.Rotation.multVec(App.Vector(0, 0, 1))

        def reach(shape):
            along = [(vertex.Point - origin).dot(axis) for vertex in shape.Vertexes]
            return min(along), max(along)

        low, high = reach(body.Shape)
        section = [face for face in body.Shape.Faces if _on_plane(face, origin + axis * low, -axis)]
        if len(section) != 1 or abs(section[0].Area * (high - low) / body.Shape.Volume - 1) > PRISM_TOLERANCE:
            return None
        start, end = low, high
        for from_, to in (reach(extension) for extension in extensions if extension is not None):
            if (
                from_ > high + TOLERANCE or to < low - TOLERANCE
            ):  # Apart from the piece: it would fill the space between.
                return None
            start, end = min(start, from_), max(end, to)
        return _merged(section[0].translated(axis * (start - low)).extrude(axis * (end - start)))

    def _extend_cut(self, fp, body_shape):
        """(body, cut shapes) of an Extend Cut: the body always ends on the target plane, gap included."""
        if self.auto_goes_through(fp):
            raise MiterError(
                translate(
                    "MaxProFrame",
                    "{}: the side to keep is not clear: this cut would leave it going through {}. Choose the side "
                    "with Flip side.",
                ).format(get_profile_from_trimmedbody(fp.TrimmedBody).Label, fp.TrimmingBoundary[0][0].Label)
            )
        plane = self.extend_cut_plane(fp)
        self._check_openings(fp, plane)
        body_shape = self._whole_end(fp, plane, body_shape, translate("MaxProFrame", "Extend / Cut"))
        body_shape, removed = self._up_to(plane, body_shape)
        self._check_seen(fp, body_shape, removed)
        self._keep_target_face(fp)
        return body_shape, [removed]

    def _check_openings(self, fp, plane):
        """Refuse a whole target whose cutout or drill hole the axis goes through before the face found, which gave
        ``plane`` (extend_cut_plane): the piece would end inside the target."""
        target, subs = fp.TrimmingBoundary[0]
        if subs and subs[0]:
            return
        member = self._cut_member(fp.TrimmedBody)
        plane = plane.shifted(-fp.TrimGap.Value)  # The face itself.
        far, axis = member.far_point(plane.at_start), member.end(plane.at_start)[1]
        way = axis * ((plane.origin - far).dot(plane.normal) / axis.dot(plane.normal))
        if way.Length < TOLERANCE:
            return
        line = Part.makeLine(far, far + way)

        def crossed(piece):
            return line.common(in_frame_of(fp.TrimmedBody, piece, piece.Shape)).Length

        piece = target
        while is_trimmedbody(piece) or (is_extrudedcutout(piece) and piece.baseObject):
            under = piece.TrimmedBody if is_trimmedbody(piece) else piece.baseObject[0]
            if is_extrudedcutout(piece) and crossed(under) > crossed(piece) + CROSSING_TOLERANCE:
                raise self._no_face(target)
            piece = under

    def _check_seen(self, fp, body_shape, removed):
        """Refuse a straight piece left inside a whole target whose flat faces its axis does not cross: a rounded edge gave
        the plane, but an opening on the axis let the piece in. One in the hollow of an open profile may be there."""
        target, subs = fp.TrimmingBoundary[0]
        member = self._cut_member(fp.TrimmedBody)
        if isinstance(member, BentMember) or (subs and subs[0]):
            return
        shape = in_frame_of(fp.TrimmedBody, target, target.Shape)
        if self._flat_crossed(member, self._far_end_is_start(member, target, shape), shape) or self._is_open(target):
            return
        inside = body_shape.cut(removed).common(shape)
        if not inside.isNull() and inside.Volume > CROSSING_TOLERANCE:
            raise self._no_face(target)

    def _is_open(self, target):
        """Whether the profile ``target`` has a section with a hollow open to the outside. False for what is no straight
        profile."""
        try:
            section = self._miter_member(target).section
        except (MiterError, RuntimeError):
            return False
        return bool(section.Faces) and _open_outline(section.Faces[0])

    @staticmethod
    def _no_face(target):
        return MiterError(
            translate(
                "MaxProFrame",
                "Extend / Cut: the profile axis crosses no face of {}, or enters it by a hole or a cutout. Pick the face "
                "to end on.",
            ).format(target.Label)
        )

    @staticmethod
    def _up_to(plane, body_shape):
        """(body, what an Extend Cut takes off it) for a cut on ``plane``, the body extended up to it."""
        extension = plane.extension(tool=translate("MaxProFrame", "Extend / Cut"))
        if extension is not None:
            body_shape = _merged(body_shape.fuse(extension))
        return body_shape, plane.removal_volume(body_shape)

    @staticmethod
    def _whole_end(fp, plane, body_shape, tool="End Miter"):
        """``body_shape``, that of the straight body of ``fp``, without the bevel of the end that goes on to ``plane``: an
        end extended is whole, as that of a bent piece (BentMember.go_on). It is cut square as far as the bevel goes, and
        the section goes on from there. ``tool``: see MiterPlane.extension.

        As it is when ``fp`` was saved before this (WHOLE_ENDS), for what stands on it not to move; when the cut is all
        inside the piece, which keeps its bevel; and when that end is not as the profile makes it: what a trim, a hole or
        a cutout did there stays.
        """
        extension = plane.extension(tool) if getattr(fp, WHOLE_ENDS, False) else None
        profile = get_profile_from_trimmedbody(fp.TrimmedBody)
        length = profile.ProfileLength - profile.OffsetA - profile.OffsetB
        at_z = profile.Placement.inverse().multVec(plane.section.CenterOfMass).z
        at = next((end for end, z in enumerate((0, length)) if abs(at_z - z) < TOLERANCE), None)
        if (
            extension is None
            or at is None
            or abs(cut_slope(cut_normals(profile)[at])) < TOLERANCE
            or (profile.OffsetA, profile.OffsetB)[at] < 0
            or extension.cut(plane.removal_volume(extension)).Volume < CROSSING_TOLERANCE
        ):
            return body_shape
        # How far into the piece the cut of each end goes, along the profile.
        bare, reach = profile.Shape.transformed(profile.Placement.inverse().toMatrix()), []
        for normal, farthest in zip(cut_normals(profile), ("ZMax", "ZMin")):
            cuts = [f for f in bare.Faces if is_flat_face(f) and face_normal(f).isEqual(normal, FACE_ANGLE_TOLERANCE)]
            reach.append([getattr(cut.optimalBoundingBox(False), farthest) for cut in cuts])
        if not all(reach):
            return body_shape
        reach = max(reach[0]), min(reach[1])
        depth = (reach[0], length - reach[1])[at]
        if (
            depth < TOLERANCE or reach[0] > reach[1] - TOLERANCE
        ):  # All past the path, or up to the cut of the other end.
            return body_shape
        section = plane.section.translated(plane.inward * depth)
        square = MiterPlane(section.CenterOfMass, plane.inward, plane.inward, section)
        past = square.removal_volume(profile.Shape.fuse(body_shape))
        if not _same_solid(profile.Shape.common(past), body_shape.common(past)):
            return body_shape
        # On from its own faces there: the line along a pipe is then one, and its length is told by it.
        kept = body_shape.cut(past)
        ends = [face for face in kept.Faces if _on_plane(face, square.origin, -square.normal)]
        return _merged(kept.fuse([face.extrude(-plane.inward * depth) for face in ends]))

    def _keep_target_face(self, fp):
        """Link the face the Extend Cut ``fp`` ends on by its name now, and remember it."""
        found = self.target_face(fp, fp.TrimmingBoundary[0])
        if found is not None:
            target, (sub, *_) = fp.TrimmingBoundary[0]
            # A face found again is linked by its name now: the link stops pointing at a lost or another face.
            if sub != found[1]:
                fp.TrimmingBoundary = [(target, (found[1],))]
        self._remember_target_face(fp, found)

    def target_face(self, fp, boundary):
        """(face, face name, sure) of the target face of ``boundary`` (a TrimmingBoundary item of ``fp``), or None.

        None stands for a whole target. The face is in the coordinates of the container of its target. The face
        ``fp`` ends on is remembered on the plane of the face picked, seen from the profile the target is built
        on: a face FreeCAD lost ("?Face2"), or whose name it gave to a face off that plane, is the face of the
        target on it. ``sure`` is False only for a named face off that plane when no face is on it any more:
        the trim ends there, as the link says, without remembering it. A lost face with none on the plane fails.
        """
        target, subs = boundary
        kept = _TARGET_FACES.get((fp.Document.Name, fp.Name), ())
        # What is remembered of a bent target is longer: it may be straight now.
        if is_chain(get_profile_from_trimmedbody(target)) or len(kept) > 4 and self._is_own(fp, boundary):
            return self._bent_target_face(fp, boundary, kept)
        # A whole target is linked with an empty sub-element name.
        if not (subs and subs[0]):
            return None
        sub = subs[0]
        name = sub.removeprefix(MISSING_ELEMENT_PREFIX)
        named = target.getSubObject(sub) if name == sub else None
        named = named if is_flat_face(named) else None
        plane = self._kept_plane(fp, boundary)
        if plane is None or (named is not None and _on_plane(named, *plane)):
            found = None if named is None else (named, sub, True)
        else:
            found = _face_on_plane(target, name, *plane)
            if found is None and named is not None:
                found = (named, sub, False)
        if found is None:
            raise MiterError(
                translate("MaxProFrame", "Extend / Cut: the target face {} of {} is not planar.").format(
                    sub, target.Label
                )
            )
        return found

    def _bent_target_face(self, fp, boundary, kept):
        """target_face of a bent target: the side remembered (_side_place), not the one its name says, which is another
        once the runs change. MiterError when no face is it any more: the link then names a lost face, so that it is asked
        for until one is picked, also once saved and opened."""
        target, sub = boundary[0], (*boundary[1], "")[0]
        name = sub.removeprefix(MISSING_ELEMENT_PREFIX)
        own = name and self._is_own(fp, boundary)
        if not own or not kept and name == sub:
            problem = target_problem(target, sub)
            if problem is not None:
                raise MiterError(problem)
            if not own:
                return target.getSubObject(sub), sub, True
        found, profile = [], get_profile_from_trimmedbody(target)
        marks = path_marks(profile)
        if kept and same_path(kept[2], marks):
            sides, new = _straight_sides(target), kept[2][1] != marks[1]
            for side in sides:
                run, normal, *rank = _side_place(sides, side)
                if [run, *rank] == [kept[3], *kept[5:]] and normal.getAngle(kept[4]) < PLACED_TOLERANCE:
                    found.append((side[1], side[0], new))  # Of a copy, the names its lines have now are kept.
        if not found:
            if fp.Document.Recomputing:
                fp.TrimmingBoundary = [(target, (MISSING_ELEMENT_PREFIX + name,))]
            raise MiterError(
                translate(
                    "MaxProFrame",
                    "{}: the face this cut ends on cannot be told since the piece changed: edit the cut and pick the face "
                    "again.",
                ).format(profile.Label)
            )
        return next((face for face in found if face[1] == name), found[0])

    @staticmethod
    def _is_own(fp, boundary):
        """Whether ``boundary`` is the link of ``fp``, not a target the panel tries."""
        current = fp.TrimmingBoundary[0] if fp.TrimmingBoundary else None
        return current is not None and current[0] == boundary[0] and tuple(current[1]) == tuple(boundary[1])

    def _kept_plane(self, fp, boundary):
        """(point, normal), in the coordinates of the container of the target, of the face ``fp`` ends on.

        None when it remembers none, or ``boundary`` is not its own link (a target the panel tries).
        """
        kept = _TARGET_FACES.get((fp.Document.Name, fp.Name))
        target = boundary[0]
        if kept is None or not self._is_own(fp, boundary) or kept[0] != target.Name:
            return None
        frame = _target_frame(target)
        return frame.multVec(kept[2]), frame.Rotation.multVec(kept[3])

    @staticmethod
    def _remember_target_face(fp, found):
        """Remember ``found`` (target_face of ``fp``) as the face ``fp`` ends on; None forgets it.

        A face found off the plane remembered leaves it remembered.
        """
        key = (fp.Document.Name, fp.Name)
        if found is None:
            _TARGET_FACES.pop(key, None)
            return
        face, name, sure = found
        if sure:
            target = fp.TrimmingBoundary[0][0]
            _TARGET_FACES[key] = (target.Name, name, *_face_snapshot(target, face, name))
        elif len(_TARGET_FACES.get(key, ())) > 4:
            _TARGET_FACES[key] = (_TARGET_FACES[key][0], name, *_TARGET_FACES[key][2:])

    def extend_cut_plane(self, fp, member=None):
        """Plane the moving end of an Extend Cut ends on, moved by the gap, its normal towards the kept end.

        ``member``: that of the profile of the body (_cut_member), if known. MiterError when it is bent and that end
        takes no cut.
        """
        member = member or self._cut_member(fp.TrimmedBody)
        far_start, origin, normal, _ = self._extend_cut_side(
            fp, member, fp.TrimmingBoundary[0], self._chosen_far_start(fp)
        )
        at_start = not far_start
        if isinstance(member, BentMember):
            member.check_end(at_start)
        _, inward, _ = member.end(at_start)
        if normal.dot(inward) < 0:
            normal = -normal
        plane = MiterPlane(origin, normal, inward, member.section_at(at_start), at_start)
        return plane.shifted(fp.TrimGap.Value)

    def kept_end(self, fp, boundary=None, keep_end=None):
        """(whether the piece kept by ``fp`` reaches the axis start, whether the target lets KeepEnd choose).

        ``boundary`` (a TrimmingBoundary item) and ``keep_end`` stand for the values of ``fp`` when given.
        The target lets KeepEnd choose only while it crosses the profile between its ends: otherwise
        one piece makes sense and the Auto rule keeps it. A bent piece: see _bent_cut_side.
        """
        boundary = fp.TrimmingBoundary[0] if boundary is None else boundary
        chosen = self._chosen_far_start(fp) if keep_end is None else {START: True, END: False}.get(keep_end)
        if fp.TrimmedProfileType == "Extend Cut":
            member = self._cut_member(fp.TrimmedBody)
            far_start, _, _, choosable = self._extend_cut_side(fp, member, boundary, chosen)
            return far_start, choosable
        member, target = self._miter_member(fp.TrimmedBody), boundary[0]
        target_shape = in_frame_of(fp.TrimmedBody, target, target.Shape)
        far_start = self._far_end_is_start(member, target, target_shape)
        choosable = self._target_crosses(member, target_shape)
        return (chosen if choosable and chosen is not None else far_start), choosable

    def auto_goes_through(self, fp, boundary=None):
        """Whether the straight piece the Extend Cut ``fp`` keeps with Auto goes through its target, a whole profile:
        False once KeepEnd chooses. ``boundary`` as for kept_end, which then stands for Auto too."""
        if boundary is None and self._chosen_far_start(fp) is not None:
            return False
        boundary = fp.TrimmingBoundary[0] if boundary is None else boundary
        member = self._cut_member(fp.TrimmedBody)
        if isinstance(member, BentMember) or self.target_face(fp, boundary) is not None:
            return False
        shape = in_frame_of(fp.TrimmedBody, boundary[0], boundary[0].Shape)
        far_start, origin, normal, _ = self._extend_cut_side(fp, member, boundary, None)
        gap = getattr(getattr(fp, "TrimGap", None), "Value", 0.0)
        return self._face_before(fp, member, boundary[0], shape, far_start, origin, normal, gap) is not None

    def _face_before(self, fp, member, target, shape, far_start, origin, normal, gap=0.0):
        """(point, normal) of the face of ``shape`` (of ``target``) that looks at the end ``far_start`` of the straight
        ``member``, when the piece a cut ``gap`` before the face at ``origin`` leaves goes through the target; None when it
        does not: the face looks at that end, the gap already keeps the piece short of the one before it, or the piece
        does not touch the target, as one with an opening for it."""
        end = member.end(far_start)[2]
        if (end - origin).dot(normal) >= 0 or not fp.TrimmedBody.isValid():
            return None
        at_start = not far_start
        _, inward, _ = member.end(at_start)
        try:
            near, near_normal = self._crossed_face(member, target, far_start, shape)
        except MiterError:
            # An opening on the axis, seen from here. The other side is a face the axis crosses, or that of a rounded edge
            # it enters by, crossed off the target: only then is a piece through the target looked for.
            crossing = end + inward * ((origin - end).dot(normal) / inward.dot(normal))
            if shape.distToShape(Part.Vertex(crossing))[0] <= CROSSING_TOLERANCE:
                return None
            near, near_normal = origin, normal
        else:
            reach = (abs((origin - end).dot(normal)) - gap) / abs(inward.dot(normal))
            if reach <= abs((near - end).dot(near_normal)) / abs(inward.dot(near_normal)) + CROSSING_TOLERANCE:
                return None
        towards = normal if normal.dot(inward) > 0 else -normal
        plane = MiterPlane(origin, towards, inward, member.section_at(at_start), at_start)
        body, removed = self._up_to(plane.shifted(gap), fp.TrimmedBody.Shape)
        inside = body.cut(removed).common(shape)
        return (near, near_normal) if not inside.isNull() and inside.Volume > CROSSING_TOLERANCE else None

    def kept_start(self, fp):
        """Whether the piece kept by ``fp`` reaches the axis start, read as ``execute`` does.

        Unlike ``kept_end``, a Notch reuses the end its last recompute kept, else runs the crossing test only for a
        chosen end: a recompute reads it.
        """
        if fp.TrimmedProfileType == "Extend Cut":
            return self.kept_end(fp)[0]
        kept = _NOTCH_KEPT_START.get((fp.Document.Name, fp.Name))
        if kept is not None:
            return kept
        body, target = fp.TrimmedBody, fp.TrimmingBoundary[0][0]
        return self._notch_kept_start(fp, self._miter_member(body), in_frame_of(body, target, target.Shape))

    def _notch_kept_start(self, fp, member, target_shape):
        """Whether the piece a Notch keeps reaches the axis start; only a chosen end needs the crossing test.

        ``target_shape`` is the target in the coordinates of the container of the body.
        """
        chosen = self._chosen_far_start(fp)
        if chosen is not None and self._target_crosses(member, target_shape):
            return chosen
        return self._far_end_is_start(member, None, target_shape)

    def _chosen_far_start(self, fp):
        """Whether KeepEnd keeps the start (True) or the end (False); None for Auto or a trim saved without it."""
        return {START: True, END: False}.get(getattr(fp, "KeepEnd", AUTO))

    def _extend_cut_side(self, fp, member, boundary, chosen):
        """(far end is start, plane point, plane normal, whether KeepEnd can choose) of the Extend Cut ``fp``.

        ``boundary`` is its TrimmingBoundary item. ``chosen`` is the end KeepEnd keeps (True for the start), or
        None for Auto. The target is seen where it really is: moved into the coordinates of the container of the body.
        """
        body = fp.TrimmedBody
        target, subs = boundary
        found = self.target_face(fp, boundary)
        if found is not None:
            target_shape = face = in_frame_of(body, target, found[0])
            point, plane_normal = face.CenterOfMass, face_normal(face)

            def plane_seen_from(far_start):
                return point, plane_normal

        else:
            target_shape = in_frame_of(body, target, target.Shape)

            def plane_seen_from(far_start):
                return self._crossed_face(member, target, far_start, target_shape)

        if isinstance(member, BentMember):
            near = is_chain(get_profile_from_trimmedbody(target))
            return self._bent_cut_side(member, target_shape, plane_seen_from, chosen, near)
        ends = [member.end(at_start)[2] for at_start in (True, False)]
        axis = ends[1] - ends[0]
        axis.normalize()
        # A whole target gives the face seen from the end farthest from it.
        origin, normal = plane_seen_from(subs and subs[0] or self._far_end_is_start(member, target, target_shape))
        if abs(normal.dot(axis)) < TOLERANCE:
            raise MiterError(
                translate("MaxProFrame", "Extend / Cut: the target plane is parallel to the profile axis.")
            )
        # The end nearest the plane moves; the other one, the far end, stays.
        far_start = abs((ends[0] - origin).dot(normal)) > abs((ends[1] - origin).dot(normal))

        # Only a plane between the two ends leaves two pieces to choose from.
        try:
            other_origin, other_normal = plane_seen_from(not far_start)
        except MiterError:
            other_origin = None
        choosable = other_origin is not None and _between(ends, other_origin, other_normal)
        if choosable and chosen == (not far_start):
            far_start, origin, normal = not far_start, other_origin, other_normal
        elif choosable and chosen is not None and found is None:
            # The face was looked for from the other end: the chosen piece ends on the one that looks at it, whatever the
            # gap, which is measured from it.
            before = self._face_before(fp, member, target, target_shape, far_start, origin, normal)
            origin, normal = before or (origin, normal)
        return far_start, origin, normal, choosable

    @staticmethod
    def _bent_cut_side(member, target_shape, plane_seen_from, chosen, near):
        """What _extend_cut_side returns for the BentMember ``member``, each end taken along its own straight run.

        The end nearest the plane along its run moves; of two as near, the one nearest the target, then end A. With
        ``near``, that of a face of a bent target, the nearest the face goes first: its plane goes on past it. KeepEnd
        can choose while the plane crosses the lines of both ends, as on a straight piece, and also when the other end
        can end on the plane too: both legs of a U may look at one target. The cut never goes to the end KeepEnd keeps:
        MiterError when the other one meets no face of the target, or runs along its plane.
        """
        planes, into, missed = [None, None], [math.inf, math.inf], [None, None]
        ends = [member.end(at_start)[1:] for at_start in (True, False)]
        for index, (inward, centroid) in enumerate(ends):
            try:
                origin, normal = plane_seen_from(index == 1)
                if abs(normal.dot(inward)) < TOLERANCE:
                    raise MiterError(
                        translate("MaxProFrame", "Extend / Cut: the target plane is parallel to the profile axis.")
                    )
            except MiterError as problem:
                missed[index] = problem
                continue
            planes[index] = origin, normal
            into[index] = (origin - centroid).dot(normal) / normal.dot(inward)
        cut = 1 if chosen in (None, True) else 0
        if missed[cut] is not None and (chosen is not None or planes == [None, None]):
            raise missed[cut]
        along = [abs(way) for way in into]
        gaps = [
            target_shape.distToShape(Part.Vertex(end))[0] if far < math.inf else far
            for far, (_, end) in zip(along, ends)
        ]
        first, second = (gaps, along) if near else (along, gaps)
        a, b = second if abs(first[0] - first[1]) <= MOVED_TOLERANCE else first
        far_start = a > b + MOVED_TOLERANCE
        other = 0 if far_start else 1
        choosable = into[other] < member.ends[other].straight or 0 < min(into) and max(into) < math.inf
        if chosen == (not far_start):
            far_start, choosable = not far_start, True
        return far_start, *planes[1 if far_start else 0], choosable

    def _target_crosses(self, member, target_shape):
        """Whether the part of ``target_shape`` in the path of the profile section lies strictly between its ends.

        The section is filled: an end in the hollow of a tube target is inside the target.
        """
        ends = [member.end(at_start)[2] for at_start in (True, False)]
        axis = ends[1] - ends[0]
        length = axis.Length
        axis.normalize()
        section = member.section_at(True)
        if not section.Faces:
            return False
        # A prism one millimetre past each end tells a target reaching past an end.
        outline = Part.Face(section.Faces[0].OuterWire).translated(axis * -1.0)
        inside = target_shape.common(outline.extrude(axis * (length + 2.0)))
        if inside.isNull() or inside.Volume < CROSSING_TOLERANCE:
            return False
        # Along the axis: the start at Z = 0, the end at Z = length.
        to_axis = App.Placement(App.Vector(), App.Rotation(axis, App.Vector(0, 0, 1)))
        to_axis = to_axis.multiply(App.Placement(-ends[0], App.Rotation()))
        box = inside.transformed(to_axis.toMatrix()).optimalBoundingBox()
        return box.ZMin > CROSSING_TOLERANCE and box.ZMax < length - CROSSING_TOLERANCE

    def _far_end_is_start(self, member, target, shape=None):
        """Whether the far end of ``member``, the axis end farthest from ``target`` (or its ``shape``), is its start."""
        shape = target.Shape if shape is None else shape
        start, end = (shape.distToShape(Part.Vertex(member.end(at_start)[2]))[0] for at_start in (True, False))
        return start >= end

    @staticmethod
    def _flat_crossed(member, far_start, shape):
        """(distance, point, normal) of the flat faces of ``shape`` the axis crosses, seen from the far end."""
        far, axis = member.far_point(not far_start), member.end(not far_start)[1]  # Towards the far end.
        crossed = []
        for face in shape.Faces:
            if not is_flat_face(face):
                continue
            point, normal = face.CenterOfMass, face_normal(face)
            along = normal.dot(axis)
            # Only faces looking at the far end, crossed by the axis line, count.
            if abs(along) < TOLERANCE or normal.dot(far - point) <= 0:
                continue
            crossing = far + axis * (normal.dot(point - far) / along)
            if face.isInside(crossing, CROSSING_TOLERANCE, True):
                crossed.append(((crossing - far).Length, point, normal))
        return crossed

    def _crossed_face(self, member, target, far_start, shape):
        """(point, normal) of the flat face of ``shape`` (of ``target``) the axis crosses first, seen from the far end."""
        far, axis = member.far_point(not far_start), member.end(not far_start)[1]
        crossed = self._flat_crossed(member, far_start, shape)
        length, *plane = min(crossed, key=lambda item: item[0]) if crossed else (math.inf,)
        found = self._face_beside_round(shape, far, axis * -1.0, length) or plane
        if not found:
            raise self._no_face(target)
        return tuple(found)

    @staticmethod
    def _face_beside_round(shape, far, axis, length):
        """(point, normal) of the flat face of ``shape`` a line from ``far`` along ``axis`` would cross if the rounded edge
        it enters by, before ``length``, were sharp: of the sides it rounds, the last one whose plane it crosses. None
        when it enters by no rounded edge. The wall of a hole is round too, but a line enters it from its hollow side.
        """
        entered, edge = length - CROSSING_TOLERANCE, None
        for face in shape.Faces:
            surface = face.Surface
            if not isinstance(surface, Part.Cylinder):
                continue
            # Where the line first meets the cylinder, from outside it.
            across = axis - surface.Axis * axis.dot(surface.Axis)
            offset = far - surface.Center
            offset = offset - surface.Axis * offset.dot(surface.Axis)
            half, square = offset.dot(across), across.dot(across)
            inside = half * half - square * (offset.dot(offset) - surface.Radius**2)
            if square < TOLERANCE or inside <= 0:
                continue
            at = (-half - math.sqrt(inside)) / square
            point = far + axis * at
            if not 0 < at < entered or not face.isInside(point, CROSSING_TOLERANCE, True):
                continue
            if face.normalAt(*surface.parameter(point)).dot(axis) < 0:
                entered, edge = at, face
        if edge is None:
            return None
        # The sides the edge rounds are tangent to it: beside it there may also be the walls of a slot.
        sides, surface = [], edge.Surface
        for face in shape.Faces:
            if is_flat_face(face):
                point, normal = face.CenterOfMass, face_normal(face)
                off = (point - surface.Center).dot(normal) - surface.Radius
                if abs(normal.dot(surface.Axis)) < TOLERANCE and abs(off) < FACE_TOLERANCE:
                    sides.append((point, normal))
        # A toe rounded from one side to its end, or a round between two parallel sides, has no sharp edge.
        if all(normal.cross(sides[0][1]).Length < FACE_TOLERANCE for _, normal in sides):
            return None
        crossed = [
            (normal.dot(point - far) / normal.dot(axis), point, normal)
            for point, normal in sides
            if normal.dot(axis) < -TOLERANCE
        ]
        return max(crossed, key=lambda item: item[0])[1:] if crossed else None

    def miter_planes(self, fp, member=None):
        """One miter plane per trimming boundary, from the real profile positions; after them, those of the boundaries
        that meet the body at a second corner, when either is bent. With MITER_END, only those at that end. ``member``:
        that of the body, if known."""
        known = _MITER_PLANES.get((fp.Document.Name, fp.Name))
        if known is not None:
            return known
        member = member or self._stretch_member(fp.TrimmedBody)
        only = {START: True, END: False}.get(getattr(fp, MITER_END, ""))
        planes, more = [], []
        for index, (target, _) in enumerate(fp.TrimmingBoundary):
            other = self._stretch_member(target)
            corners = meeting_pairs(*((m.edge, m.section.BoundBox.DiagonalLength) for m in (member, other)), only)
            for ends in corners:
                for piece, at_start in zip((member, other), ends):
                    if isinstance(piece, BentMember):
                        piece.check_end(at_start)
            first, *rest = (miter_plane(member, other, ends, index) for ends in corners)
            planes.append(first)
            more.extend(rest)
        return planes + more

    def _miter_member(self, body):
        target = self.getTarget(body)
        edge = target[0].getSubObject(target[1][0])
        profile = get_profile_from_trimmedbody(body)
        return Member(edge, profile.Shape, profile)

    def _cut_member(self, body):
        """The member of the profile of ``body`` for an Extend Cut: its path ends, whatever trims are under it."""
        profile = get_profile_from_trimmedbody(body)
        return BentMember(profile) if is_chain(profile) else self._miter_member(body)

    def _stretch_member(self, body):
        """The member of ``body`` along its real stretch: End Miter meets bodies where they end, trims included."""
        profile = get_profile_from_trimmedbody(body)
        if is_bent(profile):
            return BentMember(body)
        target = self.getTarget(body)
        edge = target[0].getSubObject(target[1][0])
        return Member(real_stretch(edge, body.Shape, profile.Shape), profile.Shape, profile)

    def _update_structure_data(self, obj, length=None):
        prof = get_profile_from_trimmedbody(obj)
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

        obj.Length = length_along_normal(obj) if length is None else length

        obj.CuttingAngleA, obj.CuttingAngleB = readable_trimmed_cutting_angles(prof, obj)

    def makeShape(self, fp, cutshape, shape=None):
        if shape is None:
            shape = fp.TrimmedBody.Shape
        if not cutshape.isNull():
            fp.Shape = shape.cut(cutshape)
        else:
            placement = shape.Placement
            if not placement.isIdentity():
                # Into its geometry, as a cut gives it: FreeCAD drops the placement of a shape set while recomputing, and
                # the piece would go to the origin. Not in a compound, which gives the faces other names.
                shape = shape.copy()
                shape.Placement = App.Placement()
                shape.transformShape(placement.toMatrix(), True)
            fp.Shape = shape
            App.Console.PrintWarning(
                translate("MaxProFrame", "{}: no trimming face cuts the profile, it is left uncut.\n").format(fp.Label)
            )

    def getTarget(self, link):
        while True:
            if hasattr(link, "Target"):
                refuse_bent(link, MiterError)
                return link.Target
            elif hasattr(link, "TrimmedProfileType"):
                link = link.TrimmedBody
            elif getattr(link, "baseObject", None):
                link = link.baseObject[0]
            else:
                raise RuntimeError(f"{getattr(link, 'Name', link)} is not a profile or a trimmed profile.")


def hide_trimmed_body(fp):
    """Hide the body the trim ``fp`` trims, and the bodies under it: the trim replaces them (``hide``)."""
    for body in get_childrens_from_trimmedbody(fp.TrimmedBody):
        hide(body)


class ViewProviderTrimmedProfile:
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
        # App.Console.PrintMessage("Change {} property: {}\n".format(str(fp), str(prop)))
        if prop == "TrimmedBody":
            if fp.TrimmedBody:
                self.ViewObject.ShapeColor = fp.TrimmedBody.ViewObject.ShapeColor
                hide_trimmed_body(fp)
        elif prop == "TrimmedProfileType" and hasattr(self.ViewObject, "signalChangeIcon"):
            self.ViewObject.signalChangeIcon()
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
        return [self.Object.TrimmedBody]

    def onChanged(self, vp, prop):
        """Print the name of the property that has changed"""
        # App.Console.PrintMessage("Change {} property: {}\n".format(str(vp), str(prop)))
        pass

    def onDelete(self, fp, sub):
        """Show the trimmed body again; in a Folded Bar the bar folds it again instead and keeps it hidden."""
        from freecad.maxproframe.folded_bar import release_piece

        obj = self.Object
        folded = any(is_foldedbar(parent) and obj in parent.Segments for parent in obj.InList)
        release_piece(obj)
        if obj.TrimmedBody and not folded:
            obj.TrimmedBody.ViewObject.Visibility = True
        return True

    def getIcon(self):
        """The icon of the command making this joint, so the tree tells Extend / Cut, Notch and End Miter apart."""
        joint = getattr(getattr(self, "Object", None), "TrimmedProfileType", None)
        return os.path.join(ICONPATH, JOINT_ICONS.get(joint, JOINT_ICONS["Extend Cut"]))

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

        if self.Object.TrimmedProfileType == "End Miter":
            import freecad.maxproframe.create_end_miter_tool

            taskd = freecad.maxproframe.create_end_miter_tool.EndMiterTaskPanel(edited=self.Object)
            Gui.Control.showDialog(taskd)
            return True

        from freecad.maxproframe import create_extend_cut_tool

        if self.Object.TrimmedProfileType == "Notch":
            from freecad.maxproframe import create_notch_tool

            panel = create_notch_tool.NotchTaskPanel(edited=self.Object)
        else:
            panel = create_extend_cut_tool.ExtendCutTaskPanel(edited=self.Object)
        # The panel listens to clicks: they change the target.
        create_extend_cut_tool.show_panel(panel)
        return True

    def unsetEdit(self, vobj, mode):
        if mode != 0:
            return None

        Gui.Control.closeDialog()
        return True

    def edit(self):
        Gui.ActiveDocument.setEdit(self.Object, 0)
