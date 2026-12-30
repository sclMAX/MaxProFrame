import cmath
import itertools
import math
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property, lru_cache

import FreeCAD as App
import Part

from freecad.maxproframe._utils import (
    check_choice,
    get_profile_from_extrudedcutout,
    get_profile_from_trimmedbody,
    is_extrudedcutout,
    is_foldedbar,
    is_pattern_link,
    is_profile,
    is_trimmedbody,
    piece_stack,
    resolve_object,
)
from freecad.maxproframe.ff_tools import ICONPATH, PROFILEIMAGES_PATH, PROFILESPATH, UIPATH, translate
from freecad.maxproframe.folded_bar import bar_chain, bar_tubes
from freecad.maxproframe.folded_bent import BentSegment, chain_ways
from freecad.maxproframe.folded_chain import ChainError
from freecad.maxproframe.profile import bent_path, cut_normals, cut_slope, section_shift
from freecad.maxproframe.profile_chain import parallel
from freecad.maxproframe.profile_pattern import global_shape
from freecad.maxproframe.section_outline import build_section_face
from freecad.maxproframe.trimmed_profile import BentMember, face_normal, in_frame_of
from freecad.maxproframe.version import __version__ as ff_version

# The optional count populate_ids appends to an ID: "12 x3".
COUNT_SUFFIX = re.compile(r" x[1-9][0-9]*\Z")
# Relative tolerance on the measures of two finished solids that are the same piece. Float noise between copies
# of one piece, moved or turned, is about 1e-14; a hole moved 0.05 mm along a 400 mm tube changes them by 1e-6.
SHAPE_TOLERANCE = 1e-6
# Bent pieces whose lengths (mm) and angles (degrees) differ less are the same piece: the BOM writes one decimal.
BEND_TOLERANCE = 0.05
# What the cuts take off a bent piece is compared by itself, however long the bar: where it is and how it sits within
# this distance (mm), its volume within this share. The same cut on bars of up to 12 m, moved and turned, differs by
# 6e-4 mm and 9e-5.
CUT_DISTANCE = 0.05
CUT_VOLUME_TOLERANCE = 1e-3
# A bent profile has one of these properties, or the other.
BEND_NAMES = {"BendRadius", "BendRadii"}
# What the section of a profile is built from.
SECTION_PARAMETERS = (
    "Family",
    "ProfileWidth",
    "ProfileHeight",
    "Thickness",
    "ThicknessFlange",
    "RadiusLarge",
    "RadiusSmall",
    "MakeFillet",
    "LipLength",
)
# Numbering mode of the profiles and of the links for each numbering type.
NUMBERING_MODES = {
    "all_numbers": ("number", "number"),
    "all_letters": ("letter", "letter"),
    "number_for_profiles_letters_for_links": ("number", "letter"),
    "letters_for_profiles_number_for_links": ("letter", "number"),
}
# Numbering schemes, in the order of the Populate IDs panel, and the IdGenerator strategy of each.
NUMBERING_SCHEMES = {
    "fill_selection": "fill_gaps",
    "fill_document": "fill_gaps",
    "continue_document": "continue",
    "start_at": "start_at",
}


def ambiguous_prefix(prefix, mode):
    """True when ``prefix`` ends in a character of the ``mode`` numbering: "P" + "A" reads back as "PA"."""
    return bool(re.search(r"[A-Za-z]\Z" if mode == "letter" else r"[0-9]\Z", prefix))


def count_like_prefix(prefix, mode):
    """True when ``prefix`` + a number reads back as a count: "P x" + "3" is P with COUNT_SUFFIX " x3"."""
    return mode == "number" and bool(COUNT_SUFFIX.search(prefix + "1"))


def letters_to_int(s: str) -> int:
    """
    'A' -> 1
    'Z' -> 26
    'AA' -> 27
    """
    s = s.strip().upper()
    value = 0
    for c in s:
        if not ("A" <= c <= "Z"):
            raise ValueError(f"Invalid letter ID: {s}")
        value = value * 26 + (ord(c) - ord("A") + 1)
    return value


def int_to_letters(n: int) -> str:
    """
    1 -> 'A'
    26 -> 'Z'
    27 -> 'AA'
    """
    if n <= 0:
        raise ValueError("Letter IDs must be >= 1")

    result = []
    while n > 0:
        n -= 1
        n, r = divmod(n, 26)
        result.append(chr(ord("A") + r))
    return "".join(reversed(result))


def number_str_to_int(s: str) -> int:
    return int(s)


def int_to_number_str(n: int) -> str:
    if n <= 0:
        raise ValueError("Numeric IDs must be >= 1")
    return str(n)


class IdGenerator:
    def __init__(self, used_ids: set[str], mode: str, strategy: str, start_value: str | None = None, prefix: str = ""):
        """
        mode: "number" or "letter"
        strategy: "start_at", "continue", "fill_gaps"
        start_value: string, e.g. "1" or "A"; with "start_at", ValueError from check_start when it is no first ID
        prefix: put before every ID; only the used IDs that carry it are reserved
        """
        self.mode = mode
        self.strategy = strategy
        self.prefix = prefix

        # Choose converters
        if mode == "number":
            self.to_int = number_str_to_int
            self.from_int = int_to_number_str
        elif mode == "letter":
            self.to_int = letters_to_int
            self.from_int = int_to_letters
        else:
            raise ValueError("mode must be 'number' or 'letter'")

        # Convert used ids to ints
        self.used = set()
        for s in used_ids:
            # Reserve the ID, not the optional count appended by populate_ids.
            s = COUNT_SUFFIX.sub("", s)
            if not s.startswith(prefix):
                continue  # another prefix: another numbering
            try:
                self.used.add(self.to_int(s[len(prefix) :]))
            except Exception:
                pass  # ignore invalid IDs if needed

        # Initialize cursor
        if strategy == "start_at":
            check_start(start_value, mode)
            self.cursor = self.to_int(start_value)

        elif strategy == "continue":
            self.cursor = max(self.used) + 1 if self.used else 1

        elif strategy == "fill_gaps":
            self.cursor = 1

        else:
            raise ValueError("Unknown strategy")

    def next(self) -> str:
        n = self.cursor

        if self.strategy == "fill_gaps":
            while n in self.used:
                n += 1
        else:
            while n in self.used:
                n += 1

        # Reserve it
        self.used.add(n)

        # Move cursor forward for next call
        self.cursor = n + 1

        return self.prefix + self.from_int(n)


def lost_base(obj):
    """The trim or cutout under the piece ``obj``, or itself, whose own base was deleted; None when it has them all."""
    if not (is_trimmedbody(obj) or is_extrudedcutout(obj)):
        return None
    *_, last = piece_stack(obj)
    return last if is_trimmedbody(last) or is_extrudedcutout(last) else None


def is_lost_link(obj):
    """Whether ``obj`` is a link that shows nothing: what it linked was deleted, or its file was not found."""
    return obj.TypeId == "App::Link" and obj.LinkedObject is None


def warn_lost_link(obj):
    """Name on the console the link ``obj``, an ``is_lost_link``."""
    App.Console.PrintWarning(
        translate("MaxProFrame", "{}: what this link shows was deleted, or its file was not found.\n").format(obj.Label)
    )


def profile_source(profile):
    """The profile a trim or cutout is made from, which holds its ID; a profile is its own source.

    A Profile Pattern copy has the source of the piece it copies. A piece whose profile was deleted has none left: the
    ID is held by the last piece there is (``lost_base``).
    """
    if is_pattern_link(profile) and profile.LinkedObject is not None:
        return profile_source(profile.LinkedObject)
    lost = lost_base(profile)
    if lost is not None:
        return lost
    if is_trimmedbody(profile):
        return get_profile_from_trimmedbody(profile)
    if is_extrudedcutout(profile):
        return get_profile_from_extrudedcutout(profile)
    return profile


def set_profile_pid(profile, pid):
    if is_pattern_link(profile) and profile.LinkedObject is not None:
        # A Profile Pattern copy carries the ID of the piece it copies.
        profile = profile.LinkedObject
    source = profile_source(profile)
    source.PID = pid
    # Keep the selected object's BOM data current without waiting for recompute.
    if source is not profile:
        profile.PID = pid
    sync_copies(source)


def pattern_copies(source):
    """The Profile Pattern copies of the profile ``source``, or of a trim or cutout of it."""
    return [
        obj for obj in getattr(source, "InListRecursive", ()) if is_pattern_link(obj) and profile_source(obj) is source
    ]


def sync_copies(source):
    """Give the Profile Pattern copies of ``source``, or of a trim or cutout of it, the ID of what they copy."""
    for obj in pattern_copies(source):
        if obj.PID != obj.LinkedObject.PID:
            obj.PID = obj.LinkedObject.PID


def originals(pieces):
    """``pieces`` with the Profile Pattern copies left out, and the pieces they copy added once when missing."""
    seen = {id(obj) for obj in pieces if not is_pattern_link(obj)}
    found = []
    for obj in pieces:
        if is_pattern_link(obj):
            obj = obj.LinkedObject
            if obj is None or id(obj) in seen:
                continue
            seen.add(id(obj))
        found.append(obj)
    return found


def set_piece_pid(source, pid):
    """Write ``pid`` on a profile and on the trims and cutouts made from it, as their recompute copies it.

    Their Profile Pattern copies follow; a copy itself takes it from its profile.
    """
    if is_pattern_link(source):
        return
    for obj in (source, *getattr(source, "InListRecursive", ())):
        if obj is not source and not (is_trimmedbody(obj) or is_extrudedcutout(obj)):
            continue
        if getattr(obj, "PID", pid) != pid and profile_source(obj) is source:
            obj.PID = pid
    sync_copies(source)


def profile_family(obj):
    """The custom profile label, or the family."""
    custom = getattr(obj, "CustomProfile", None)
    if custom:
        return getattr(getattr(custom, "LinkedObject", custom), "Label", "CustomProfile")
    return getattr(obj, "Family", "N/A")


def shape_measures(obj):
    """Measures of the finished solid that its placement does not change, or None when it has no solid.

    Faces, volume, area and principal moments of inertia of each solid: the same piece moved, rotated or turned
    end for end has the same measures. A piece and its mirror image have the same measures too.
    """
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull() or not shape.Solids:
        return None
    return sorted(
        (len(solid.Faces), solid.Volume, solid.Area, *sorted(solid.PrincipalProperties["Moments"]))
        for solid in shape.Solids
    )


def same_measures(a, b):
    return len(a) == len(b) and all(
        x[0] == y[0] and all(math.isclose(u, v, rel_tol=SHAPE_TOLERANCE) for u, v in zip(x[1:], y[1:]))
        for x, y in zip(a, b)
    )


def bent_profile(obj):
    """The bent profile the piece ``obj`` is, or is made from by cutouts, drill holes, End Miters and Extend / Cuts
    only; else None.

    A Notch of a bent profile is not told as bent yet (curved profiles T6b).
    """
    if not (is_profile(obj) or is_trimmedbody(obj) or is_extrudedcutout(obj)):
        return None
    *cuts, profile = piece_stack(obj)
    if not is_profile(profile) or any(is_trimmedbody(piece) and piece.TrimmedProfileType == "Notch" for piece in cuts):
        return None
    return profile if BEND_NAMES.intersection(profile.PropertiesList) else None


def bend_list(obj):
    """[(radius, angle)] of the bends of the piece ``obj`` from end A to end B: mm on the neutral axis, and degrees.

    Empty for a piece without ``bent_profile``. An arc drawn as several edges may have one entry per edge:
    ``bent_shape`` takes them as one bend.
    """
    profile = bent_profile(obj)
    if profile is None:
        return []
    if "BendRadii" in profile.PropertiesList:
        return list(zip(profile.BendRadii, profile.BendAngles))
    return [(profile.BendRadius.Value, profile.BendAngle.Value)]


@dataclass(frozen=True)
class Curve:
    """An edge of a section, its points as complex numbers x + iy: a segment (``center`` None) between its two points,
    or an arc through its three points, a whole circle when the last one is the first one.
    """

    points: tuple
    center: complex = None

    def moved(self, move):
        return Curve(
            tuple(_rounded(move(point)) for point in self.points),
            None if self.center is None else _rounded(move(self.center)),
        )

    def samples(self):
        """Points along the curve, its ends included, the same ones whatever its sense."""
        start, end = self.points[0], self.points[-1]
        if self.center is None:
            return [start + (end - start) * step / 4 for step in range(5)]
        # From its middle, which tells the way it goes round.
        middle = self.points[1] - self.center
        return [self.center + middle * cmath.rect(1, self.half_angle * step / 2) for step in range(-2, 3)]

    @cached_property
    def half_angle(self):
        middle = self.points[1] - self.center
        return abs(cmath.phase((self.points[0] - self.center) / middle))

    def distance(self, point):
        start, end = self.points[0], self.points[-1]
        if self.center is None:
            along = end - start
            share = ((point - start) * along.conjugate()).real / abs(along) ** 2
            return abs(point - start - along * min(1.0, max(0.0, share)))
        radial, middle = point - self.center, self.points[1] - self.center
        if radial and abs(cmath.phase(radial / middle)) <= self.half_angle:
            return abs(abs(radial) - abs(middle))
        return min(abs(point - start), abs(point - end))


def _rounded(point):
    # Far under BEND_TOLERANCE: only so that equal sections are the same key for same_outline.
    return complex(round(point.real, 5), round(point.imag, 5))


def _placed(outline, move):
    """``outline`` moved by ``move``, without the curves that round to a point."""
    curves = (curve.moved(move) for curve in outline)
    return tuple(curve for curve in curves if len(set(curve.points)) > 1)


def section_outline(face):
    """The Curves of the edges of the section ``face``, about its centroid."""

    def flat(point):
        return complex(point.x - center.x, point.y - center.y)

    center, curves = face.CenterOfMass, []
    for edge in face.Edges:
        first, last = edge.FirstParameter, edge.LastParameter
        ends = flat(edge.valueAt(first)), flat(edge.valueAt(last))
        if isinstance(edge.Curve, Part.Line):
            curves.append(Curve(ends))
        elif isinstance(edge.Curve, Part.Circle):
            middle = flat(edge.valueAt((first + last) / 2))
            curves.append(Curve((ends[0], middle, ends[1]), flat(edge.Curve.Center)))
        else:
            points = [flat(point) for point in edge.discretize(Deflection=BEND_TOLERANCE / 10)]
            curves.extend(Curve(pair) for pair in zip(points, points[1:]) if pair[0] != pair[1])
    return tuple(curves)


@lru_cache(maxsize=256)
def catalog_outline(values):
    """The ``_section_data`` of the section of SECTION_PARAMETERS ``values`` ((name, value) pairs): one for many pieces."""
    return _section_data(build_section_face(dict(values)).Faces[0])


def _section_data(face):
    """(outline, area, middle of the box, centroid) of the section ``face``, the last two from the corner of its box."""
    box, center = face.BoundBox, face.CenterOfMass
    middle = complex(box.XLength, box.YLength) / 2
    return section_outline(face), face.Area, middle, complex(center.x - box.XMin, center.y - box.YMin)


@lru_cache(maxsize=4096)
def same_outline(a, b):
    """Whether the outlines ``a`` and ``b`` are one: each point of either lies on the other, within BEND_TOLERANCE."""

    def on(curves, others):
        return all(
            any(other.distance(point) < BEND_TOLERANCE for other in others)
            for curve in curves
            for point in curve.samples()
        )

    return a == b or on(a, b) and on(b, a)


@dataclass(frozen=True)
class Reading:
    """A bent piece read from one of its ends.

    ``lengths`` (mm, on the neutral axis): the straight before, between and after the bends, the radii, the developed
    length of each bend and that of the piece; ``angles`` (degrees) of the bends; ``twists``: degrees the piece turns
    about its path from the plane of each bend to that of the next one (0: a U, 180: an S); ``section``: the outline as
    it sits in the first bend, X to its center and Y along its axis; ``cuts``: the planes of the
    near end and those of the far one, each as the mm it goes further per mm across the section, as it sits there
    (x + iy; 0 for a square cut), and the mm it is past the first one on the neutral axis; ``axes``: to the center of
    that bend, along its axis and ahead, where it starts, in the coordinates of the container of the piece.
    """

    lengths: list
    angles: list
    twists: list
    section: tuple
    cuts: tuple
    axes: tuple


@dataclass(frozen=True)
class BentShape:
    """What a bent piece is, wherever it is placed: its ``bends`` [(radius, angle)] from end A to end B, the area of its
    section and its ``readings`` from end A and from end B."""

    bends: list
    area: float
    readings: tuple


@dataclass(frozen=True)
class BentBar:
    """What a Folded Bar with bent pieces is, wherever it is placed: the ``bends`` [(radius, angle)] of those pieces
    from its start, its developed ``length`` and the ``readings`` of its faces (``_moments``) from its start and end.
    """

    bends: list
    length: float
    readings: tuple


@dataclass(frozen=True)
class PieceInError:
    """A piece in error, bent or straight: why, and the ``bends`` [(radius, angle)] it had."""

    reason: str
    bends: tuple = ()


def warn_if_in_error(obj, shape):
    """Warn on the console when the piece ``obj``, of ``bent_shape`` ``shape``, is in error."""
    if not isinstance(shape, PieceInError):
        return
    App.Console.PrintWarning(
        translate(
            "MaxProFrame",
            "{}: this piece is in error ({}): its length, cuts and bends here are those of its last valid recompute, "
            "or 0.\n",
        ).format(obj.Label, shape.reason)
    )


def warn_not_measured(obj, error):
    """Name on the console the piece ``obj``, whose ``cut_moments`` failed with ``error``."""
    App.Console.PrintWarning(
        translate(
            "MaxProFrame",
            "{}: what its holes and cutouts take off could not be measured ({}): it was not compared with the other "
            "pieces, and has an ID of its own.\n",
        ).format(obj.Label, error)
    )


def bent_shape(obj):
    """The BentShape of the piece ``obj``, the BentBar of a Folded Bar with bent pieces, None when it is straight, a
    PieceInError when it is in error, bent or not."""
    if not (is_profile(obj) or is_trimmedbody(obj) or is_extrudedcutout(obj) or is_foldedbar(obj)):
        return None
    reason, profile = _error_of(obj), bent_profile(obj)
    if is_foldedbar(obj) and any(map(bent_profile, bar_tubes(obj))):
        return _bent_bar(obj, reason)
    if profile is None:
        return None if reason is None else PieceInError(reason)
    entries, runs, bends = bend_list(profile), [], None
    if _path_error(profile) is None:
        try:
            runs, _ = bent_path(profile)
            bends = _merged_bends(runs, entries)
        except (ValueError, Part.OCCError) as error:
            reason = reason or str(error)
    if bends is None:  # Its path is not the one of its bends any more.
        return PieceInError(reason or f"{profile.Label}: the path of this bent piece is another one", tuple(entries))
    if reason is None:
        try:
            section, cuts = _section_of(profile), bent_cuts(obj)
        except (ValueError, RuntimeError, Part.OCCError) as error:
            reason = str(error)
    if reason is not None:
        return PieceInError(reason, tuple(bends))
    return _read_bends(profile, runs, bends, cuts, *section)


def _bent_bar(bar, reason):
    """The BentBar of the Folded Bar ``bar``, which has bent pieces; a PieceInError when in error, for ``reason``."""
    try:
        chain = bar_chain(bar)
        tubes = [(it.profile, isinstance(it, BentSegment) and it.turned) for it in chain.segments]
    except ChainError as error:
        reason, tubes = reason or str(error), [(tube, False) for tube in bar_tubes(bar)]
    bends = []
    for tube, turned in tubes:
        shape = bent_shape(tube)
        if shape is not None:
            bends += shape.bends[:: -1 if turned else 1]
    if reason is not None:
        return PieceInError(reason, tuple(bends))
    solid, ways = global_shape(bar).Solids[0], chain_ways(chain)
    readings = []
    for path in (ways, [way * -1 for way in reversed(ways)]):
        # The plane of the first turn, a fold or a bend, with the hand of the bar: its mirror image reads otherwise.
        ahead = path[0]
        axis = ahead.cross(next(way for way in path if not parallel(way, ahead))).normalize()
        readings.append(_moments(solid.Faces, solid.CenterOfMass, (ahead, axis, ahead.cross(axis))))
    return BentBar(bends, bar.DevelopedLength.Value, tuple(readings))


def bent_cuts(obj):
    """[(slope, past)] (profile._bar_maker) of the planes that cut each end, A and B, of the bent piece ``obj`` before it
    is bent: its bevel, or what its trims leave."""
    profile = bent_profile(obj)
    cuts = [[(cut_slope(normal), 0.0)] for normal in cut_normals(profile)]
    trim = next(filter(is_trimmedbody, piece_stack(obj)), None)  # Also under drill holes.
    if trim is not None:
        member = BentMember(trim)
        for at in member.miters:
            cuts[at] = _end_planes(member.end_bar(at), 1 if at else -1)
    return cuts


def _end_planes(bar, way):
    """The planes, as bent_cuts, of the end of ``bar`` (BentMember.end_bar) that looks to ``way`` along Z."""
    planes = []
    for face in bar.Faces:
        normal = face_normal(face) if isinstance(face.Surface, Part.Plane) else App.Vector()
        if normal.z * way <= SHAPE_TOLERANCE:
            continue
        slope, center = cut_slope(normal), face.CenterOfMass
        past = center.z * way - (slope.conjugate() * complex(center.x, center.y)).real
        if all(abs(slope - other) + abs(past - far) > SHAPE_TOLERANCE for other, far in planes):
            planes.append((slope, past))
    return planes


def _error_of(obj):
    """Why the piece ``obj``, or one it is made from, is in error; None when they are all sound."""
    pieces = list(piece_stack(obj))
    for piece in pieces:
        if not piece.isValid():
            return piece.getStatusString()
    if lost_base(obj):
        return f"{obj.Label}: the piece it is made from is gone"
    return next(filter(None, map(_unseen_error, pieces)), None)


def _unseen_error(piece):
    """Why ``piece``, which FreeCAD reports as valid, is in error by itself; None when it is sound."""
    if is_trimmedbody(piece) and not piece.TrimmingBoundary:
        return f"{piece.Label}: what it is trimmed to is gone"
    if is_trimmedbody(piece):
        # FreeCAD does not recompute it then, and it keeps the length it had.
        for target, _ in piece.TrimmingBoundary:
            reason = _error_of(target)
            if reason is not None:
                return f"{piece.Label}: what it is trimmed to, {target.Label}, is in error ({reason})"
    # A drill hole and the pieces of an Interlock are cutouts that never have a sketch.
    if is_extrudedcutout(piece) and piece.Sketch is None:
        if not {"ReferenceVertex", "InterlockRole"}.intersection(piece.PropertiesList):
            return f"{piece.Label}: its sketch is gone"
    if is_foldedbar(piece):
        return next(filter(None, map(_error_of, piece.Segments)), None)
    if is_profile(piece):
        if piece.Family == "Custom Profile" and _custom_shape(piece) is None:
            return f"{piece.Label}: its custom section is gone"
        reason = _path_error(piece)
        if reason is not None:
            return reason
    if piece.Shape.isNull() or bent_profile(piece) and not piece.Shape.Solids:
        return f"{piece.Label}: it has no solid, recompute it"
    return None


def _path_error(profile):
    """Why the path of ``profile`` cannot be read, also before a recompute finds it; None when each of its edges is
    there. A profile whose length is written by hand has no Target, and no path to lose."""
    if "Target" not in profile.PropertiesList:
        return None
    if not profile.Target or profile.Target[0] is None:
        return f"{profile.Label}: its path is gone"
    source, names = profile.Target
    if not names:
        return f"{profile.Label}: its Target names no edge of {source.Label}"
    for name in names:
        try:
            edge = source.getSubObject(name)
            found = isinstance(edge, Part.Edge) and edge.Curve is not None
        except (ValueError, IndexError, TypeError, Part.OCCError):
            # No such element, by version of FreeCAD; TypeError: an edge OCC gives no curve for (a pole).
            found = False
        if not found:
            return f"{profile.Label}: {source.Label} has no edge {name} to follow any more"
    return None


def _same_circle(before, run):
    """Whether two consecutive arcs, tangent, are one: as large, the same way in the same plane, their center is one."""
    radius = before.radius_of(before.start) - run.radius_of(run.start)
    return abs(radius) < BEND_TOLERANCE and math.degrees(before.axis.getAngle(run.axis)) < BEND_TOLERANCE


def _goes_on(runs):
    """For each of ``runs``, whether it is the arc before it, drawn in one more edge."""
    return [False, *(a.bent and b.bent and _same_circle(a, b) for a, b in zip(runs, runs[1:]))]


def _merged_bends(runs, entries):
    """``entries`` (``bend_list``) with one per bend of the path ``runs``, also when they have one per edge, as an arc
    drawn as several edges may have; None when they are those of another path."""
    more = [again for run, again in zip(runs, _goes_on(runs)) if run.bent]
    if len(entries) == len(more) - sum(more):
        return entries
    if len(entries) != len(more):
        return None
    bends = []
    for (radius, angle), again in zip(entries, more):
        if again:
            length = math.radians(bends[-1][1]) * bends[-1][0] + math.radians(angle) * radius
            angle += bends[-1][1]
            radius = length / math.radians(angle)
            bends.pop()
        bends.append((radius, angle))
    return bends


def _custom_shape(profile):
    """The shape of the custom section of ``profile``; None when it is gone or empty."""
    # A Link whose source was deleted has no shape.
    shape = getattr(getattr(profile, "CustomProfile", None), "Shape", None)
    return None if shape is None or shape.isNull() else shape


def _section_of(profile):
    """The ``_section_data`` of the section of ``profile``, without its mirrors."""
    parameters = tuple((name, getattr(profile, name)) for name in SECTION_PARAMETERS if hasattr(profile, name))
    if profile.Family != "Custom Profile":
        return catalog_outline(parameters)
    return _section_data(build_section_face(dict(parameters), _custom_shape(profile)).Faces[0])


def _read_bends(obj, runs, bends, cuts, outline, area, middle, center):
    """The BentShape of the bent profile ``obj`` along ``runs`` (``bent_path``), with one of ``bends`` per bend and the
    ``cuts`` (``bent_cuts``) of its ends."""
    local, last = obj.Placement.inverse(), len(runs) - 1
    straights, inwards, axes, carried = [0.0], [], [], App.Rotation()
    for index, (run, again) in enumerate(zip(runs, _goes_on(runs))):
        before = obj.OffsetA if index == 0 else 0
        after = obj.OffsetB if index == last else 0
        if not run.bent:
            straights[-1] += run.size + before + after
            continue
        there = run.placed(local)
        if not again:
            # Where the bend goes, on the section as it was at end A.
            inward = carried.inverted().multVec(there.axis.cross(there.ahead))
            inwards.append(math.degrees(math.atan2(inward.y, inward.x)))
            straights.append(0.0)
            ahead = run.ahead_at(-before / bends[len(axes)][0])
            axes.append([(run.axis.cross(ahead), run.axis, ahead), None])
        carried = App.Rotation(there.axis, math.degrees(run.size)).multiply(carried)
        back = -run.ahead_at(run.size + after / bends[len(axes) - 1][0])
        axes[-1][1] = (back.cross(run.axis), -run.axis, back)

    def mirrored(point):
        point = -point.conjugate() if getattr(obj, "MirrorH", False) else point
        return point.conjugate() if getattr(obj, "MirrorV", False) else point

    # The cuts are about the path: the bar goes from one to the other on its neutral axis, wherever the path is.
    shift = section_shift(obj)
    center = complex(shift.x, shift.y) + middle + mirrored(center - middle)
    ends = []
    for end, planes in zip((0, -1), cuts):
        far = [past + (slope.conjugate() * center).real for slope, past in planes]
        straights[end] += min(far)
        ends.append([(slope, past - min(far)) for (slope, _), past in zip(planes, far)])

    def reading(way, inward, axes):
        turn = cmath.rect(1, -math.radians(inward))

        def across(point):
            return point * turn if way > 0 else (point * turn).conjugate()  # From end B it is seen from behind.

        radii, angles = zip(*bends[::way])
        developed = [radius * math.radians(angle) for radius, angle in bends[::way]]
        # Read from end B the piece turns the same way about its path.
        twists = [after - before for before, after in zip(inwards, inwards[1:])][::way]
        lengths = [*straights[::way], *radii, *developed, sum(straights) + sum(developed)]
        section = _placed(outline, lambda point: across(mirrored(point)))
        cuts = tuple([(across(slope), past) for slope, past in planes] for planes in ends[::way])
        return Reading(lengths, list(angles), twists, section, cuts, axes)

    return BentShape(bends, area, (reading(1, inwards[0], axes[0][0]), reading(-1, inwards[-1], axes[-1][1])))


def _turn(degrees):
    """``degrees`` from -180 to 180."""
    return (degrees + 180) % 360 - 180


def bend_matches(a, b):
    """The ways, not turned (0) and turned end for end (1), the ``BentShape`` ``b`` is bent as ``a``: the indexes of the
    ``readings`` of ``b`` that are the first one of ``a``.

    The same bends in the same planes with the same straights between them, and the section and the cuts of the ends the
    same way in them:
    moving and turning one piece gives the other. A mirror image is another piece unless it also is the piece turned
    over, as that of a flat piece whose section is symmetric about its bending plane.
    """
    if len(a.bends) != len(b.bends) or not math.isclose(a.area, b.area, rel_tol=SHAPE_TOLERANCE):
        return []

    def near(ours, theirs):
        return all(abs(x - y) < BEND_TOLERANCE for x, y in zip(ours, theirs))

    def same_planes(ours, theirs):
        return len(ours) == len(theirs) and all(
            any(abs(cut - other) * reach < BEND_TOLERANCE and abs(past - far) < BEND_TOLERANCE for other, far in theirs)
            for cut, past in ours
        )

    ours = a.readings[0]
    reach = max(abs(point) for curve in ours.section for point in curve.points)
    return [
        way
        for way, theirs in enumerate(b.readings)
        if near(ours.lengths, theirs.lengths)
        and near(ours.angles, theirs.angles)
        and all(abs(_turn(x - y)) < BEND_TOLERANCE for x, y in zip(ours.twists, theirs.twists))
        and all(map(same_planes, ours.cuts, theirs.cuts))
        and same_outline(ours.section, theirs.section)
    ]


def same_bends(a, b):
    """Whether the ``bent_shape`` ``a`` and ``b`` may be those of one piece: both straight, or bent alike
    (``bend_matches``). One in error is equal to no other. Two Folded Bars with bent pieces are one when moving and
    turning puts each face of one on one of the other, and they are cut as long."""
    if isinstance(a, BentShape) and isinstance(b, BentShape):
        return bool(bend_matches(a, b))
    if isinstance(a, BentBar) and isinstance(b, BentBar):
        same_length = abs(a.length - b.length) < BEND_TOLERANCE
        return same_length and any(_same_parts(a.readings[0], reading) for reading in b.readings)
    return a is None and b is None


def cut_moments(obj, bends):
    """What the cutouts and drill holes of the bent piece ``obj``, of ``bent_shape`` ``bends``, take off, read from each
    end of the piece: [(volume, center from that of the bare piece, mm; second moments by volume about its own center,
    mm2)] of each solid. None when they take nothing off.

    On the axes of the first bend and, turned end for end, on those of the last one: a piece and its mirror image have
    different ones. Measured on the solids taken off, not as the bare piece less the finished one: a small hole is lost
    in the rounding of a long bar, and OCC integrates the faces of a bent pipe with holes to a few mm3 only.
    """
    profile = bent_profile(obj)
    middle = profile.Shape.Solids[0].CenterOfMass
    solids = profile.Shape.cut(in_frame_of(profile, obj, obj.Shape)).Solids
    if not solids:
        return None
    if not all(solid.Volume for solid in solids):  # So does OCC with some small holes at a vertex.
        raise ValueError("a solid without volume")
    return [_moments(solids, middle, reading.axes) for reading in bends.readings]


def _moments(parts, middle, axes):
    """[(volume, center from ``middle``, second moments by volume about its own center)] of each of the solids ``parts``
    on the ``axes``; of faces, by their area."""
    pairs = list(itertools.combinations_with_replacement(range(3), 2))
    return [
        (
            part.Mass,
            [(part.CenterOfMass - middle).dot(axis) for axis in axes],
            [axes[i].dot(part.MatrixOfInertia.multVec(axes[j])) / part.Mass for i, j in pairs],
        )
        for part in parts
    ]


def same_cuts(a, b, ways):
    """Whether the ``cut_moments`` ``a`` and ``b`` are those of one piece in one of the ``bend_matches`` ``ways``."""
    if a is None or b is None:
        return a is b
    return any(_same_parts(a[0], b[way]) for way in ways)


def _same_parts(ours, theirs):
    """Whether each part of the ``_moments`` of one reading is one of the other: the same volume, place and way it sits.

    One by one: cuts far apart would hide in their common moments how each one sits.
    """

    def near(first, second, tolerance):
        return all(abs(x - y) <= tolerance for x, y in zip(first, second))

    left = list(theirs)
    for volume, center, second in ours:
        # What moving the solid CUT_DISTANCE from its center does to its second moments.
        reach = 2 * CUT_DISTANCE * math.sqrt(max(map(abs, second)))
        for other in left:
            if (
                math.isclose(volume, other[0], rel_tol=CUT_VOLUME_TOLERANCE)
                and near(center, other[1], CUT_DISTANCE)
                and near(second, other[2], reach)
            ):
                left.remove(other)
                break
        else:
            return False
    return not left


def group_identical_profiles(profiles):
    """Profiles of the same material, family and size whose finished solids are the same shape, wherever placed.

    Bent profiles are compared by their bends (``same_bends``), as the BOM and the cut list do; those with cutouts or
    drill holes by what these take off too, and never as mirror images (``same_cuts``). So are the Folded Bars with bent
    pieces, by their faces.
    A piece in error is named on the console and is a group of its own, as one whose cuts cannot be measured to compare
    it with another.
    Objects without a solid are grouped by their length, cutting angles and cutout flag, as before.
    """
    groups, measured = [], {}

    def cuts_of(piece, shape):
        """(whether they are known, the ``cut_moments`` of ``piece``), each measured once and only when it is asked: it
        is a slow boolean."""
        if not is_extrudedcutout(piece):
            return True, None
        if piece not in measured:
            try:
                measured[piece] = True, cut_moments(piece, shape)
            except (ValueError, RuntimeError, Part.OCCError) as error:  # OCC gives no shape for some sound pieces.
                warn_not_measured(piece, error)
                measured[piece] = False, None
        return measured[piece]

    for obj in profiles:
        bends = bent_shape(obj)
        warn_if_in_error(obj, bends)
        measures = shape_measures(obj) if bends is None else None
        if bends is not None:
            key = (profile_family(obj), obj.Material, obj.SizeName)
        elif measures is None and is_foldedbar(obj):
            # A Folded Bar has no cutting angles: its developed length tells it apart.
            key = (profile_family(obj), round(float(obj.DevelopedLength.Value), 1), obj.Material, obj.SizeName)
        elif measures is None:
            key = (
                profile_family(obj), round(float(obj.Length.Value), 1), obj.Material, obj.SizeName,
                obj.CuttingAngleA, obj.CuttingAngleB, obj.Cutout,
            )  # fmt: skip
        else:
            key = (profile_family(obj), obj.Material, obj.SizeName)
        for group_key, group_bends, group_measures, members in groups:
            if measures and group_measures:
                same_shape = same_measures(measures, group_measures)
            else:
                same_shape = measures is group_measures
            same_shape = same_shape and group_key == key and same_bends(bends, group_bends)
            if same_shape and isinstance(bends, BentShape):
                (known, cuts), (group_known, group_cuts) = cuts_of(obj, bends), cuts_of(members[0], group_bends)
                same_shape = known and group_known and same_cuts(cuts, group_cuts, bend_matches(bends, group_bends))
            if same_shape:
                members.append(obj)
                break
        else:
            groups.append((key, bends, measures, [obj]))
    return [members for *_, members in groups]


def update_counts(pieces, assigned, vacated, write):
    """Give every piece left with an ID numbered here the count of the document pieces that carry it.

    ``vacated``: IDs the selection carried before; only the pieces that show a count get it updated.
    """
    unique = list({id(p): p for p in pieces}.values())
    counts = Counter(COUNT_SUFFIX.sub("", getattr(p, "PID", "")) for p in unique)
    for piece in unique:
        pid = getattr(piece, "PID", "")
        base = COUNT_SUFFIX.sub("", pid)
        if base and (base in assigned or base in vacated and pid != base):
            write(piece, f"{base} x{counts[base]}")


def set_link_pid(link, pid):
    if link.PID != pid:
        link.PID = pid


def check_prefix(prefix, mode, kind):
    """ValueError when IDs of ``mode`` with ``prefix`` read back as other IDs; ``kind``: "profiles" or "links"."""
    if ambiguous_prefix(prefix, mode):
        raise ValueError(
            f"The {kind} prefix '{prefix}' cannot end in a {'letter' if mode == 'letter' else 'digit'} "
            f"when its IDs use {mode}s."
        )
    if count_like_prefix(prefix, mode):
        raise ValueError(
            f'The {kind} prefix \'{prefix}\' cannot end in " x" when its IDs use numbers: "{prefix}" + "3" reads back '
            f"as {prefix[:-2]} with a count of 3."
        )


def check_start(value, mode):
    """ValueError naming the valid form when ``value`` cannot be the first ID of the ``mode`` numbering.

    The one start-value rule: IdGenerator applies it to its "start_at" value.

    A number is a whole number from 1 ("1" or 1); a letter is letters A-Z in either case ("A", "aa").
    """
    if mode == "number":
        text = str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""
        if not re.fullmatch("[0-9]+", text) or int(text) < 1:
            raise ValueError(f"start number must be a whole number ≥ 1, got {value!r}")
    elif not isinstance(value, str) or not re.fullmatch("[A-Za-z]+", value.strip()):
        raise ValueError(f"start letter must be letters A-Z, such as A or AA, got {value!r}")


def add_link_properties(link: "App.DocumentObject") -> None:
    """Give a link the ``PID`` and ``MaxProFrameVersion`` of a MaxProFrame Link when it lacks them.

    Links have no specific proxy: call it on a link made outside MaxProFrame before ``populate_ids`` numbers it (an
    App::Link without its own ``PID`` reads the one of what it links).
    """
    if not hasattr(link, "PID"):
        link.addProperty(
            "App::PropertyString",
            "PID",
            "MaxProFrame",
            "Profile ID",
        ).PID = ""

    if not hasattr(link, "MaxProFrameVersion"):
        link.addProperty(
            "App::PropertyString",
            "MaxProFrameVersion",
            "MaxProFrame",
            "MaxProFrame version used to create the object",
        ).MaxProFrameVersion = ff_version


def populate_ids(
    sel_profiles: "list[App.DocumentObject | str]",
    sel_links: "list[App.DocumentObject | str]",
    doc_profiles: "list[App.DocumentObject]",
    doc_links: "list[App.DocumentObject]",
    numbering_type: str,
    allow_duplicated: bool,
    group_ids_for_identical: bool,
    include_part_count_in_pid: bool,
    keep_existing: bool,
    numbering_scheme: str,
    start_number: str = "1",
    start_letter: str = "A",
    profiles_prefix: str = "",
    links_prefix: str = "",
    *,
    doc: "App.Document | None" = None,
) -> None:
    """Write the ``PID`` of the pieces ``sel_profiles`` and of the links ``sel_links``, as Populate IDs does.

    ``sel_profiles``: profiles, trims, cutouts, Folded Bars and Profile Pattern copies (a copy is numbered through
    the piece it copies); ``sel_links``: other App::Link objects with a ``PID`` (``add_link_properties``). Each is
    an object or its Name in ``doc`` (by default the active document); expand groups, Parts and fusions first with
    ``get_profiles_and_links_from_object``. ``doc_profiles`` and ``doc_links``: the pieces and links of the whole
    document whose IDs are taken already (``get_profiles_and_links_from_document``).

    ``numbering_type``: a key of ``NUMBERING_MODES``; ``numbering_scheme``: a key of ``NUMBERING_SCHEMES``.
    ``start_number`` ("1") and ``start_letter`` ("A") start the "start_at" scheme; only the value of a kind that
    gets IDs is read (with numbers for profiles and letters for links, the start letter of a call numbering only
    profiles is ignored). A prefix goes before every ID of its kind. ``group_ids_for_identical`` gives identical
    pieces one ID, ``include_part_count_in_pid`` appends their count (" x3"), ``keep_existing`` numbers only the
    pieces without an ID.

    ValueError, before anything is written, for: a Name in no object; an unknown numbering type or scheme; a
    prefix ending in a letter when its IDs use letters ("P" + "A" reads back as "PA"), in a digit when they use
    numbers, or in " x" when they use numbers ("P x" + "3" reads back as a count); with "start_at", a start number
    that is not a whole number from 1 or a start letter that is not letters A-Z. No transaction, no recompute.
    """
    sel_profiles = [resolve_object(obj, doc) for obj in sel_profiles]
    sel_links = [resolve_object(obj, doc) for obj in sel_links]
    profiles_mode, links_mode = NUMBERING_MODES[check_choice(numbering_type, list(NUMBERING_MODES), "numbering type")]
    strategy = NUMBERING_SCHEMES[check_choice(numbering_scheme, list(NUMBERING_SCHEMES), "numbering scheme")]
    check_prefix(profiles_prefix, profiles_mode, "profiles")
    check_prefix(links_prefix, links_mode, "links")
    start_values = {"number": start_number, "letter": start_letter}

    lost_links = [obj for obj in (*sel_profiles, *sel_links) if is_lost_link(obj)]
    # A Profile Pattern copy is numbered through the piece it copies: it takes that ID.
    sel_profiles = originals(sel_profiles)

    if keep_existing:
        # Pieces that already have an ID keep it: only the others are numbered.
        kept_profiles = {getattr(o, "PID", "") for o in sel_profiles if getattr(o, "PID", "")}
        kept_links = {getattr(o, "PID", "") for o in sel_links if getattr(o, "PID", "")}
        sel_profiles = [o for o in sel_profiles if not getattr(o, "PID", "")]
        sel_links = [o for o in sel_links if not getattr(o, "PID", "")]

    # A kind with nothing to number reads no first value: its numbering is never started.
    shared = (links_mode, links_prefix) == (profiles_mode, profiles_prefix)
    profiles_numbered = bool(sel_profiles) or (shared and bool(sel_links))
    links_numbered = bool(sel_links) and not shared

    if allow_duplicated:
        profiles_used = set()
        links_used = set()

    else:
        if numbering_scheme == "fill_selection":
            # The selection is numbered again from the start: the rest of the document is ignored,
            # only the IDs kept in the selection are reserved.
            profiles_used = kept_profiles if keep_existing else set()
            links_used = kept_links if keep_existing else set()
        else:
            profiles_used = {getattr(o, "PID", "") for o in doc_profiles if getattr(o, "PID", "")}
            links_used = {getattr(o, "PID", "") for o in doc_links if getattr(o, "PID", "")}
            if not keep_existing:
                # The selection is numbered again: its own IDs are free.
                profiles_used -= {getattr(o, "PID", "") for o in sel_profiles if getattr(o, "PID", "")}
                links_used -= {getattr(o, "PID", "") for o in sel_links if getattr(o, "PID", "")}

    if profiles_mode == links_mode:
        # One numbering for both kinds: an ID is unique among the profiles and links that carry its prefix.
        profiles_used = links_used = profiles_used | links_used
    # With "start_at", a first number or letter that is no ID raises ValueError (check_start) when its generator is
    # made, here, before anything is written.
    gen_profiles = gen_links = None
    if profiles_numbered:
        gen_profiles = IdGenerator(
            profiles_used, profiles_mode, strategy, start_values[profiles_mode], prefix=profiles_prefix
        )
    if shared:
        gen_links = gen_profiles
    elif links_numbered:
        # Each numbering reserves only the IDs that carry its prefix: "P-1" and "L-1" do not clash.
        gen_links = IdGenerator(links_used, links_mode, strategy, start_values[links_mode], prefix=links_prefix)

    for link in lost_links:
        warn_lost_link(link)

    # group profiles / links if needed
    if group_ids_for_identical:

        def group_links_key_func(obj):
            if is_lost_link(obj):
                return obj  # Nothing tells it is the same as another.
            return obj.LinkedObject.Label, getattr(obj.LinkedObject, "Price", "N/A")

        links_grouped = defaultdict(list)
        # IDs the selection leaves: the pieces still carrying them get their count updated.
        vacated_profiles = {COUNT_SUFFIX.sub("", getattr(o, "PID", "")) for o in sel_profiles}
        vacated_links = {COUNT_SUFFIX.sub("", getattr(o, "PID", "")) for o in sel_links}
        assigned_profiles, assigned_links = set(), set()

        for group in group_identical_profiles(sel_profiles):
            pid = gen_profiles.next()
            assigned_profiles.add(pid)
            for p in group:
                set_profile_pid(p, pid)

        for sl in sel_links:
            links_grouped[group_links_key_func(sl)].append(sl)

        for _, group in links_grouped.items():
            pid = gen_links.next()
            assigned_links.add(pid)
            for l in group:
                l.PID = pid

        if include_part_count_in_pid:
            # The count covers every piece of the document left with the ID, selected or not.
            sources = [s for s in map(profile_source, sel_profiles) if s is not None]
            update_counts([*sources, *doc_profiles], assigned_profiles, vacated_profiles, set_piece_pid)
            update_counts([*sel_links, *doc_links], assigned_links, vacated_links, set_link_pid)

    else:
        for sp in sel_profiles:
            warn_if_in_error(sp, bent_shape(sp))
            set_profile_pid(sp, gen_profiles.next())
        for sl in sel_links:
            sl.PID = gen_links.next()


def own_pid(obj):
    """The PID property of ``obj`` itself, else "".

    A link Populate IDs never numbered has none, and an App::Link reads the PID of what it links.
    """
    return obj.PID if "PID" in obj.PropertiesList else ""


def ids_to_clear(profiles, links):
    """The objects Reset IDs changes, with their current ID: a trim or cutout and its source profile both.

    A Profile Pattern copy is reset through the piece it copies (see set_profile_pid): that piece, its profile and
    the copies left showing an ID cleared are changed too.
    """
    written, candidates = set(), []
    for obj in profiles:
        piece = obj.LinkedObject if is_pattern_link(obj) and obj.LinkedObject is not None else obj
        source = profile_source(piece)
        written.update((piece.Name, source.Name))
        candidates += [obj, piece, source, *pattern_copies(source)]

    def changed(obj):
        if obj.Name in written:
            return True
        # A copy takes the ID of the piece it copies once that is cleared.
        linked = obj.LinkedObject if is_pattern_link(obj) else None
        return linked is not None and (linked.Name in written or not own_pid(linked))

    cleared, seen = [], set()
    for obj in [o for o in candidates if changed(o)] + list(links):
        pid = own_pid(obj)
        if pid and obj.Name not in seen:
            seen.add(obj.Name)
            cleared.append((obj, pid))
    return cleared


def reset_ids(
    profiles: "list[App.DocumentObject | str]",
    links: "list[App.DocumentObject | str]",
    *,
    doc: "App.Document | None" = None,
) -> "list[tuple[App.DocumentObject, str]]":
    """Clear the IDs of the pieces ``profiles`` and of the links ``links``, as Reset IDs does.

    Each is an object or its Name in ``doc`` (by default the active document); expand groups, Parts and fusions
    first with ``get_profiles_and_links_from_object``. A trim or cutout is cleared on its source profile too, a
    Profile Pattern copy through the piece it copies. Returns ``ids_to_clear``: each object changed with the ID it
    had. ValueError, before anything is cleared, for a Name in no object. No transaction, no recompute.
    """
    profiles = [resolve_object(obj, doc) for obj in profiles]
    links = [resolve_object(obj, doc) for obj in links]
    cleared = ids_to_clear(profiles, links)
    # A trim or cutout copies its ID from the source profile: clear it there too.
    for obj in profiles:
        set_profile_pid(obj, "")
    for obj in links:
        if own_pid(obj):
            obj.PID = ""
    return cleared
