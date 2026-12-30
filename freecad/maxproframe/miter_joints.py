"""Miter joints found among selected members from their path ends.

Two members form a joint when the closest pair of their path ends meet: those ends lie
within the sum of both section diagonals of each other, the crossing of both end axes
reaches each end as a corner, and the members are not parallel in the same direction.
Each end of a bent piece looks its own way, so two members may meet at both ends of one: a second pair of ends makes a
joint too only when they are as close as the closest pair, or no farther apart than half the diagonal of the smaller
section.
A member end claimed by two or more joints is a point where three or more members
meet; those joints are skipped and the point is reported.
"""

import itertools
import math

from freecad.maxproframe.miter_geometry import EXTENSION_LIMIT, axes_crossing, meeting_ends, parallel, path_end

# Deepest crossing inside a member, in section diagonals, that still counts as a corner.
CORNER_DEPTH = 1.0
# Distance, in mm, within which two ends are as close to a third one.
SAME_DISTANCE = 1e-3
# Distance, in mm, below which two parallel axes count as collinear.
COLLINEAR_TOLERANCE = 1e-6


class Joint:
    """Two members meeting at ``point``; ``ends`` holds (member index, at start) for both."""

    def __init__(self, first, first_at_start, second, second_at_start, point):
        self.first = first
        self.second = second
        self.ends = ((first, first_at_start), (second, second_at_start))
        self.point = point


class SkippedPoint:
    """A point where three or more members meet; ``members`` are sorted member indices."""

    def __init__(self, point, members):
        self.point = point
        self.members = members


def find_joints(members):
    """Joints and skipped points for ``members``, a sequence of (path edge, section diagonal); a bent piece has the pair
    of the lines it starts and ends with.

    Returns ``(joints, skipped)`` where joints reference members by index.
    """
    candidates = []
    for first, second in itertools.combinations(range(len(members)), 2):
        for (at_start, other_at_start), point in _corners(members[first], members[second]):
            candidates.append(Joint(first, at_start, second, other_at_start, point))

    claims = {}
    for joint in candidates:
        for end in joint.ends:
            claims.setdefault(end, []).append(joint)
    crowded = {end for end, claimed in claims.items() if len(claimed) > 1}

    joints = [joint for joint in candidates if not crowded.intersection(joint.ends)]
    skipped = _skipped_points([joint for joint in candidates if crowded.intersection(joint.ends)], members)
    return joints, skipped


def meeting_pairs(member, other, at_start=None):
    """[(member at start, other at start)] of the ends where ``member`` and ``other`` (as in find_joints) meet: their
    closest ones, and, when one is bent, the second pair that makes a joint too. With ``at_start``, only the pair of that
    end of ``member``, with the closest end of ``other`` when they make no joint there."""
    found = [ends for ends, _ in _corners(member, other) if at_start in (None, ends[0])]
    return found or [meeting_ends(member[0], other[0], at_start)]


def _corners(member, other):
    """[(ends, point)] of the joints of two members, ``ends`` as (member at start, other at start)."""
    pairs = [meeting_ends(member[0], other[0])]
    if isinstance(member[0], tuple) or isinstance(other[0], tuple):
        pairs = list(itertools.product((True, False), repeat=2))

    def gap(ends):
        return (path_end(member[0], ends[0])[0] - path_end(other[0], ends[1])[0]).Length

    # The free end of a short piece is within reach of the other end of a U it does not meet: a pair farther than the
    # closest one meets only within half the diagonal of the smaller section.
    closest, limit = min(map(gap, pairs)) + SAME_DISTANCE, min(member[1], other[1]) / 2
    found = [(ends, _corner(member, other, *ends)) for ends in pairs]
    found = [
        (ends, point)
        for ends, point in found
        if point is not None and (gap(ends) <= closest or _apart(member, other, ends, point) <= limit)
    ]

    # An end also within reach of the far end of the other piece meets the near one only.
    return [
        (ends, point)
        for ends, point in found
        if all(
            gap(ends) <= gap(rival) + SAME_DISTANCE for rival, _ in found if ends[0] == rival[0] or ends[1] == rival[1]
        )
    ]


def _apart(member, other, ends, crossing):
    """The distance between those ends of two members that meet at ``crossing``, each one that a miter there may have
    taken past it, as far as its section needs at that angle, taken back to it."""
    (point, inward), (other_point, other_inward) = path_end(member[0], ends[0]), path_end(other[0], ends[1])
    slope = math.tan(inward.getAngle(other_inward) / 2)
    points = []
    for end, ahead, diagonal in ((point, inward, member[1]), (other_point, other_inward, other[1])):
        past = (crossing - end).dot(ahead)
        points.append(end + ahead * past if 0 < past * slope <= diagonal / 2 else end)
    return (points[0] - points[1]).Length


def _corner(member, other, at_start, other_at_start):
    """The point where those ends of two members meet at a corner, or None."""
    edge, diagonal = member
    other_edge, other_diagonal = other
    point, inward = path_end(edge, at_start)
    other_point, other_inward = path_end(other_edge, other_at_start)

    # Closest ends farther apart than both sections belong to opposite members of a frame.
    if (other_point - point).Length > diagonal + other_diagonal:
        return None
    if parallel(inward, other_inward):
        if inward.dot(other_inward) > 0:
            return None
        # Opposite directions only meet end to end on a common line.
        if (other_point - point).cross(inward).Length > COLLINEAR_TOLERANCE:
            return None

    crossing = axes_crossing(point, inward, other_point, other_inward)
    if not _reaches_corner(point, inward, diagonal, crossing):
        return None
    if not _reaches_corner(other_point, other_inward, other_diagonal, crossing):
        return None
    return crossing


def _reaches_corner(end, inward, diagonal, crossing):
    """Whether ``crossing`` is a corner for the member end: within reach and not deep inside it."""
    if (crossing - end).Length > EXTENSION_LIMIT * diagonal:
        return False
    # A crossing deep inside a member is a T or a cross, not a corner.
    return (crossing - end).dot(inward) <= CORNER_DEPTH * diagonal


def _skipped_points(joints, members):
    """Group skipped joints that share member ends into one reported point each."""
    owner = {}

    def root(end):
        while owner.setdefault(end, end) != end:
            end = owner[end]
        return end

    for joint in joints:
        first, second = (root(end) for end in joint.ends)
        owner[first] = second

    groups = {}
    for end in owner:
        groups.setdefault(root(end), []).append(end)

    skipped = []
    for ends in groups.values():
        points = [path_end(members[index][0], at_start)[0] for index, at_start in ends]
        center = sum(points[1:], points[0]) * (1.0 / len(points))
        skipped.append(SkippedPoint(center, sorted({index for index, _ in ends})))
    return skipped
