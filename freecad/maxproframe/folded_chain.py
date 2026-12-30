"""Chain of tube profiles joined by folded corners: the skeleton a folded bar is built from.

The selected profiles (or any trim, cutout or drill hole made from them) are ordered end to end from the first
selected one. A closed frame opens at one corner: the one given, else where the first and the last selected profiles
meet, else the start of the first selected one's path. Every other corner folds: its bend angle is how far the path
turns, its axis is normal to both paths, and its outer wall (the one that stays whole and bends) faces away from the
turn. The chain is refused, saying why, when its profiles are not one tube that folds into one bar. A bent piece (a
profile over a tangent chain) folds at its straight ends (``folded_bent``). Two pieces that meet at both corners have
the same pair of profiles at both: the first one says which corner opens (``build_chain``).
"""

import math
from dataclasses import dataclass, field
from functools import cached_property

import FreeCAD as App
import Part

from freecad.maxproframe._utils import is_extrudedcutout, is_profile, is_trimmedbody, piece_stack
from freecad.maxproframe.bent_axis import bent_path
from freecad.maxproframe.ff_tools import translate
from freecad.maxproframe.profile import section_shift
from freecad.maxproframe.profile_chain import is_bent, meeting_points, parallel, walk
from freecad.maxproframe.profile_pattern import container_placement, global_shape, newest_piece

FOLDABLE_FAMILIES = ("Square Hollow", "Rectangular Hollow")
# A section moved less than this across a fold continues the previous one (mm).
CONTINUITY_TOLERANCE = 1e-4
SIZE_TOLERANCE = 1e-6


class ChainError(ValueError):
    """The selection cannot fold into one bar; the message says why."""


@dataclass
class Segment:
    profile: object
    tip: object
    start: App.Vector
    end: App.Vector
    direction: App.Vector
    length: float
    x_axis: App.Vector
    y_axis: App.Vector
    width: float
    height: float
    thickness: float
    # Whether it is a straight end run of a bent piece: its other end goes into a bend.
    to_bend: bool = False
    # Its chain when the two pieces of it ``meet_twice``.
    frame: object = field(default=None, repr=False, compare=False)

    @cached_property
    def cut_at_fold(self):
        """The solids that trims against the other piece of its ``frame`` take off at the fold, global: the fold makes
        that joint, and the bar leaves them out (folded-bent.md, S12)."""
        if self.frame is None:
            return []
        partner = next(it.profile for it in self.frame.segments if it.profile != self.profile)
        return [
            solid
            for trim in _trims_against(self, partner)
            for solid in global_shape(trim.TrimmedBody).cut(global_shape(trim)).Solids
            if not nearer_open(self.frame, solid.CenterOfMass)
        ]

    @property
    def first(self):
        """The straight run where the chain enters the piece: all of it, but for a bent one (``BentSegment``)."""
        return self

    @property
    def last(self):
        """The straight run where the chain leaves the piece, as ``first``."""
        return self


@dataclass
class Corner:
    before: int
    after: int
    point: App.Vector
    bend_angle: float
    axis: App.Vector
    outer_normal: App.Vector
    depth: float


@dataclass
class Chain:
    segments: list
    corners: list
    closed: bool
    open_point: App.Vector = None


def _label(obj):
    return obj.Label


def base_profile(obj):
    """The profile ``obj`` is made from, through its trims, cutouts and drill holes; None when there is none."""
    seen = set()
    while obj is not None and obj.Name not in seen:
        seen.add(obj.Name)
        if is_profile(obj):
            return obj
        if is_trimmedbody(obj):
            obj = obj.TrimmedBody
        elif is_extrudedcutout(obj) and obj.baseObject:
            obj = obj.baseObject[0]
        else:
            return None
    return None


def _path_ends(profile):
    """The two ends of the straight path of ``profile``, global."""
    target = getattr(profile, "Target", None)
    if not target or not target[1]:
        raise ChainError(translate("MaxProFrame", "{} has no path to fold.").format(_label(profile)))
    sketch, subs = target
    edge = Part.getShape(sketch, subs[0], needSubElement=True).copy()
    edge.Placement = container_placement(sketch).multiply(edge.Placement)
    if not isinstance(edge.Curve, Part.Line):
        raise ChainError(
            translate("MaxProFrame", "{} follows a curved path: only straight profiles can be folded.").format(
                _label(profile)
            )
        )
    return edge.Vertexes[0].Point, edge.Vertexes[-1].Point


def _size(profile):
    return float(profile.ProfileWidth), float(profile.ProfileHeight), float(profile.Thickness)


def _size_text(size):
    return " x ".join(f"{value:g}" for value in size)


def _check_tubes(profiles):
    for profile in profiles:
        if profile.Family not in FOLDABLE_FAMILIES:
            raise ChainError(
                translate(
                    "MaxProFrame",
                    "{} is a {} profile: only Square Hollow and Rectangular Hollow tubes can be folded.",
                ).format(_label(profile), profile.Family)
            )
    first = profiles[0]
    for profile in profiles[1:]:
        if any(abs(a - b) > SIZE_TOLERANCE for a, b in zip(_size(profile), _size(first))):
            difference = (_size_text(_size(profile)), _size_text(_size(first)))
        elif profile.Material != first.Material:
            difference = (profile.Material, first.Material)
        else:
            continue
        raise ChainError(
            translate("MaxProFrame", "{} is not the same tube as {}: {} instead of {}.").format(
                _label(profile), _label(first), *difference
            )
        )


def _meeting_points(ends, labels):
    """Points where path ends meet, each with the (segment, end) pairs there; raises on three at one point."""
    points = meeting_points(
        {(index, end): vertex for index, points in enumerate(ends) for end, vertex in enumerate(points)}
    )
    meetings = [point for point in points if len(point[1]) > 1]
    if any(len(ends) > 2 for _, ends in meetings):
        raise ChainError(translate("MaxProFrame", "More than two of the selected profiles meet at one point."))
    partner = {}
    for point, (first, second) in meetings:
        partner[first] = (second, point)
        partner[second] = (first, point)
    for index, label in enumerate(labels):
        if (index, 0) not in partner and (index, 1) not in partner:
            raise ChainError(
                translate(
                    "MaxProFrame", "The selected profiles do not form one chain: {} meets none of the others."
                ).format(label)
            )
    return partner


def _corner_between(partner, first, second):
    for end in (0, 1):
        found = partner.get((first, end))
        if found and found[0][0] == second:
            return end, found[1]
    return None


def _segment(profile, points, entry):
    start, end = points[entry], points[1 - entry]
    rotation = container_placement(profile).multiply(profile.Placement).Rotation
    width, height, thickness = _size(profile)
    return Segment(
        profile=profile,
        tip=newest_piece(profile),
        start=start,
        end=end,
        direction=(end - start).normalize(),
        length=(end - start).Length,
        x_axis=rotation.multVec(App.Vector(1, 0, 0)),
        y_axis=rotation.multVec(App.Vector(0, 1, 0)),
        width=width,
        height=height,
        thickness=thickness,
    )


def section_offset(segment):
    """Center of the section of ``segment`` seen from its path: the anchor, offsets and rotation together."""
    profile = segment.profile
    local = section_shift(profile) + App.Vector(segment.width / 2, segment.height / 2, 0)
    center = container_placement(profile).multiply(profile.Placement).multVec(local) - segment.start
    return center - segment.direction * center.dot(segment.direction)


def _corner(index, before, after):
    first, second = before.last, after.first
    labels = (_label(first.profile), _label(second.profile))
    d1, d2 = first.direction, second.direction
    if parallel(d1, d2):
        if d1.dot(d2) > 0:
            message = translate("MaxProFrame", "{} and {} are in line: there is nothing to fold.").format(*labels)
        else:
            message = translate(
                "MaxProFrame", "{1} turns back on {0}: a corner can fold less than 180 degrees."
            ).format(*labels)
        raise ChainError(message)
    axis = d1.cross(d2).normalize()
    if not (parallel(axis, first.x_axis) or parallel(axis, first.y_axis)):
        raise ChainError(
            translate(
                "MaxProFrame",
                "The corner between {} and {} bends across a corner of the tube: "
                "its walls must be parallel to the bend.",
            ).format(*labels)
        )
    fold = App.Rotation(d1, d2)
    turned_x = fold.multVec(first.x_axis)
    same_axes = parallel(turned_x, second.x_axis) or (
        abs(first.width - first.height) <= SIZE_TOLERANCE and parallel(turned_x, second.y_axis)
    )
    moved = (fold.multVec(section_offset(first)) - section_offset(second)).Length
    if not same_axes or moved > CONTINUITY_TOLERANCE:
        raise ChainError(
            translate(
                "MaxProFrame",
                "{1} does not continue {0} across the fold: give both the same anchor, offsets and rotation.",
            ).format(*labels)
        )
    inward = d2 - d1 * d2.dot(d1)
    outer = inward.normalize() * -1
    depth = first.width if parallel(outer, first.x_axis) else first.height
    bend_angle = math.degrees(math.acos(max(-1.0, min(1.0, d1.dot(d2)))))
    return Corner(index, index + 1, App.Vector(first.end), bend_angle, axis, outer, depth)


def meet_twice(chain):
    """Whether ``chain`` is a closed frame of two pieces: they meet at its folded corner and at its open one."""
    return chain.closed and len(chain.segments) == 2


def nearer_open(chain, point):
    """Whether ``point`` is nearer the open corner of a ``chain`` whose two pieces ``meet_twice`` than its fold."""
    return point.distanceToPoint(chain.open_point) < point.distanceToPoint(chain.corners[0].point)


def _cuts_open_end(chain, trim):
    """Whether ``trim`` cuts at the open corner of a ``chain`` of two pieces that ``meet_twice``, also when it cuts at
    the folded one too, as an End Miter does: some of the vertexes it makes are there."""
    before = [vertex.Point for vertex in global_shape(trim.TrimmedBody).Vertexes]
    made = [
        vertex.Point
        for vertex in global_shape(trim).Vertexes
        if not any(vertex.Point.isEqual(point, CONTINUITY_TOLERANCE) for point in before)
    ]
    return not made or any(nearer_open(chain, point) for point in made)


def _trims_against(segment, partner):
    """The trims ``segment`` is made of against the profile ``partner``, or a piece made from it."""
    return [
        piece
        for piece in piece_stack(segment.tip)
        if is_trimmedbody(piece)
        and any(base_profile(link[0]) == partner for link in piece.TrimmingBoundary if link[0] is not None)
    ]


def cuts_at_folds(chain):
    """(trim, segment profile, other profile) of each trim of a segment against the other segment of one of its
    folded corners: an End Miter, an Extend / Cut or a Notch there would cut what the fold keeps (S12). In a frame of
    two pieces that ``meet_twice``, only those that do not cut at its open corner."""
    found = []
    for corner in chain.corners:
        for mine, other in ((corner.before, corner.after), (corner.after, corner.before)):
            segment, partner = chain.segments[mine], chain.segments[other].profile
            for piece in _trims_against(segment, partner):
                if not (meet_twice(chain) and _cuts_open_end(chain, piece)):
                    found.append((piece, segment.profile, partner))
    return found


def cut_at_fold_message(chain, cut):
    """What the panel says about one entry of ``cuts_at_folds``."""
    trim, profile, partner = cut
    if chain.closed:
        text = translate(
            "MaxProFrame", "{} cuts {} at its folded corner with {}: delete it or make that corner the open one."
        )
    else:
        text = translate("MaxProFrame", "{} cuts {} at its folded corner with {}: delete it.")
    return text.format(_label(trim), _label(profile), _label(partner))


def build_chain(selection, open_corner=None):
    """The chain of the profiles in ``selection``, from the first selected one.

    ``open_corner`` is an optional pair of objects of ``selection`` (or made from its profiles) whose profiles meet at
    the corner a closed frame opens at; the first selected profile must be one of them. Two pieces that meet at both
    corners open at the first end of the path of the one of the lower Name when it is selected first, and at the other
    corner when the other one is.
    """
    from freecad.maxproframe.folded_bent import bent_segment, path_points

    profiles = []
    for obj in selection:
        profile = base_profile(obj)
        if profile is None:
            raise ChainError(translate("MaxProFrame", "{} is not a profile.").format(_label(obj)))
        if profile in profiles:
            raise ChainError(translate("MaxProFrame", "{} is selected more than once.").format(_label(profile)))
        profiles.append(profile)
    if len(profiles) < 2:
        raise ChainError(translate("MaxProFrame", "Select at least two profiles that meet end to end."))
    _check_tubes(profiles)
    paths = [bent_path(newest_piece(profile), ChainError) if is_bent(profile) else None for profile in profiles]
    ends = [path_points(profile, path) if path else _path_ends(profile) for profile, path in zip(profiles, paths)]
    labels = [_label(profile) for profile in profiles]
    partner = _meeting_points(ends, labels)
    free_ends = [(index, end) for index in range(len(profiles)) for end in (0, 1) if (index, end) not in partner]
    closed = not free_ends
    if not closed:
        if open_corner is not None:
            raise ChainError(
                translate(
                    "MaxProFrame", "Only a closed frame has an open corner: these profiles already have two free ends."
                )
            )
        start_end = next((end for index, end in free_ends if index == 0), None)
        if start_end is None:
            raise ChainError(
                translate("MaxProFrame", "Select first a profile at one end of the chain: {} is in its middle.").format(
                    labels[0]
                )
            )
        open_point = None
    elif open_corner is not None:
        pair = [base_profile(obj) for obj in open_corner]
        indexes = [profiles.index(profile) if profile in profiles else None for profile in pair]
        found = None if None in indexes else _corner_between(partner, *indexes)
        if found is None:
            raise ChainError(
                translate("MaxProFrame", "{} and {} do not meet at a corner.").format(*(_label(p) for p in pair))
            )
        if 0 not in indexes:
            raise ChainError(
                translate(
                    "MaxProFrame", "The open corner must be at one end of the first selected profile ({})."
                ).format(labels[0])
            )
        other = indexes[1] if indexes[0] == 0 else indexes[0]
        start_end, open_point = _corner_between(partner, 0, other)
    else:
        found = _corner_between(partner, 0, len(profiles) - 1)
        start_end, open_point = found if found else (0, partner[(0, 0)][1])
    if closed and len(profiles) == 2:
        start_end = 0 if profiles[0].Name < profiles[1].Name else partner[(1, 1)][0][1]
        open_point = partner[(0, start_end)][1]

    order = walk(partner, 0, start_end, len(profiles))
    if len(order) != len(profiles):
        raise ChainError(translate("MaxProFrame", "The selected profiles do not form one chain."))
    segments = [
        (
            bent_segment(profiles[index], paths[index], ends[index], entry)
            if paths[index]
            else _segment(profiles[index], ends[index], entry)
        )
        for index, entry in order
    ]
    corners = [_corner(index, segments[index], segments[index + 1]) for index in range(len(segments) - 1)]
    chain = Chain(segments, corners, closed, App.Vector(open_point) if open_point is not None else None)
    if meet_twice(chain):
        for segment in segments:
            segment.frame = chain
    return chain
