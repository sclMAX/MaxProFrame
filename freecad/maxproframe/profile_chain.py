"""Tangent chains of path edges: which picked edges make one bent piece, and the runs its section is carried along.

One bent piece is one Profile whose Target lists the edges of its chain in order, from end A to end B. The first edge
is the one the profile is attached to. FreeCAD's NormalToEdge puts the frame at MapPathParameter of the edge with its
Z against the sense of the edge, whatever its orientation: at 1 (the last end) Z goes into the edge. A first edge
drawn the other way is attached at 0 with MapReversed, which turns the frame about its Y: it is then the frame the
same edge drawn the other way has.
"""

import itertools
import math
from dataclasses import dataclass, replace

import FreeCAD as App
import Part

from freecad.maxproframe._utils import (
    get_profile_from_trimmedbody,
    is_circular_arc,
    is_profile,
    is_profile_path,
    is_straight_edge,
)
from freecad.maxproframe.ff_tools import translate
from freecad.maxproframe.miter_geometry import path_end

# Path ends closer than this meet (mm).
MEET_TOLERANCE = 1e-4
# Squared sine below which two directions are parallel.
PARALLEL_TOLERANCE = 1e-10
# Edges of one bent piece: how far apart their ends may be (mm) and how much their directions may differ (radians). A
# DXF of three decimals stays within both; _joined takes the rounding up.
JOIN_GAP = 0.01
JOIN_KINK = math.radians(0.05)
# Edges past those limits that are still this close are told as nearly joined: a mistake or a coarser rounding.
NEAR_GAP = 1.0
NEAR_KINK = math.radians(1)
# Distance (mm) from the arc axis below which a section reaches it.
AXIS_CLEARANCE = 1e-6
# Depth (mm) a point of a run must have in another one to count as overlapping it.
OVERLAP_DEPTH = 0.01
# Points along an arc of a drawn path.
ARC_STEPS = 32
# Points around a section that tell whether a path overlaps itself.
OUTLINE_POINTS = 32


def parallel(a, b):
    return a.cross(b).Length ** 2 < PARALLEL_TOLERANCE


def _kink(a, b):
    """Angle (radians) by which the unit directions ``a`` and ``b``, each from a joint into its edge, are not opposite."""
    return math.atan2(a.cross(b).Length, -a.dot(b))


def meeting_points(ends, tolerance=MEET_TOLERANCE):
    """[(point, keys)] of ``ends`` ({key: point}): the keys whose points meet, in order."""
    points = []
    for key, end in ends.items():
        for point, keys in points:
            if (point - end).Length <= tolerance:
                keys.append(key)
                break
        else:
            points.append((end, [key]))
    return points


def walk(partner, start, end, count):
    """Edges in order as (index, entry end), from ``start`` entered at ``end``.

    ``partner`` maps each joined (index, end) to ((index, end) it is joined to, point); at most ``count`` edges.
    """
    order = [(start, end)]
    while True:
        index, entry = order[-1]
        found = partner.get((index, 1 - entry))
        if found is None or found[0][0] == start:
            break
        order.append(found[0])
        if len(order) > count:
            break
    return order


@dataclass(frozen=True)
class Piece:
    """The path of one profile: its edge names from end A to end B, and how the profile is attached to the first one.

    ``forward``: the first edge is followed in its own sense (else against it, as a profile on one edge is).
    ``closed``: the ends of the piece meet at one joint; ``middle``: that joint is in the middle of the first edge.
    """

    names: tuple
    forward: bool = False
    closed: bool = False
    middle: bool = False

    @property
    def parameter(self):
        """MapPathParameter of the profile; its MapReversed is ``forward``."""
        return 0.5 if self.middle else 0 if self.forward else 1


@dataclass(frozen=True)
class Split:
    """A point where bent pieces end though the picked edges ``names`` meet there, or nearly do.

    ``kind``: "fork", an edge continues tangent into more than one other; "near", the edges nearly meet or are nearly
    tangent, past the joining limits; "corner", the path has a sharp corner.
    """

    point: App.Vector
    names: tuple
    kind: str


def _after(a, b):
    """Whether the coordinates ``a`` come after ``b``: the first one that differs is greater."""
    return next((x > y for x, y in zip(a, b) if abs(x - y) > MEET_TOLERANCE), False)


def above(axis):
    """``axis`` or its opposite: the one that looks up, in a level pair toward +Y, else +X."""
    return axis if _after((axis.z, axis.y, axis.x), (-axis.z, -axis.y, -axis.x)) else -axis


def _last(items, key):
    best = items[0]
    for item in items[1:]:
        if _after(key(item), key(best)):
            best = item
    return best


def _flipped(order):
    return [(index, 1 - entry) for index, entry in reversed(order)]


def group_edges(edges):
    """(pieces, splits): the profiles of one piece the picked ``edges`` ([(name, edge)], each once) make.

    Edges whose ends meet tangent (within JOIN_GAP and JOIN_KINK) are joined; a sharp corner is not, and neither is an
    edge with more than one tangent way on. A chain with an arc is one Piece; the edges of a chain of straight edges are
    one Piece each. Pieces are in the order of their first edge in ``edges``. What each one is depends on the geometry only, not on
    the order or the sense of the edges: end A is the end of the chain with the greatest x (then y, then z), and a
    closed chain has its joint in the middle of its longest straight edge, or between two arcs without one.
    """
    ends = {
        (index, end): path_end(edge, end == 0)
        for index, (_, edge) in enumerate(edges)
        for end in ((0, 1) if is_profile_path(edge) else ())
    }
    nodes = meeting_points({key: point for key, (point, _) in ends.items()}, JOIN_GAP)
    ways, partner = {}, {}
    for _, keys in nodes:
        for key in keys:
            ways[key] = [
                other for other in keys if other[0] != key[0] and _kink(ends[key][1], ends[other][1]) <= JOIN_KINK
            ]
        for key in keys:
            if len(ways[key]) == 1 and ways[ways[key][0]] == [key]:
                partner[key] = (ways[key][0], ends[key][0])

    pieces, bent, owner = [], set(), {}
    for index, (name, _) in enumerate(edges):
        if index in bent:
            continue
        chain = _chain(partner, index, len(edges))
        if any(is_circular_arc(edges[item][1]) for item, _ in chain):
            bent.update(item for item, _ in chain)
        else:
            chain = chain[:1]
        owner.update((item, index) for item, _ in chain)
        pieces.append(Piece((name,)) if len(chain) == 1 else _piece(edges, ends, partner, chain))

    splits, loose_ends = [], []

    def split(point, keys, kind):
        splits.append(Split(App.Vector(point), tuple(sorted({edges[index][0] for index, _ in keys})), kind))

    for point, keys in nodes:
        loose = [key for key in keys if key not in partner]
        for other, others in loose_ends:
            if (other - point).Length > NEAR_GAP + 2 * JOIN_GAP:
                continue
            near = [(a, b) for a in others for b in loose if (ends[a][0] - ends[b][0]).Length <= NEAR_GAP]
            near = [pair for pair in near if pair[0][0] != pair[1][0] and not bent.isdisjoint(key[0] for key in pair)]
            if near:
                split(ends[near[0][0]][0], {key for pair in near for key in pair}, "near")
        loose_ends.append((point, loose))
        if len(loose) < 2 or all(index not in bent for index, _ in loose):
            continue
        if any(ways[key] for key in loose):
            split(point, loose, "fork")
        elif any(_kink(ends[a][1], ends[b][1]) <= NEAR_KINK for a in loose for b in loose if a[0] != b[0]):
            split(point, loose, "near")
        elif len({owner[index] for index, _ in loose}) > 1:  # Else a loop: the two ends of one piece.
            split(point, loose, "corner")
    return pieces, splits


def _chain(partner, index, count):
    """The edges joined to the edge ``index`` in order, as (index, entry end)."""
    last, entry = walk(partner, index, 0, count)[-1]
    if (last, 1 - entry) in partner:
        return walk(partner, index, 0, count)  # Closed: back at the edge it starts from.
    return walk(partner, last, 1 - entry, count)


def _piece(edges, ends, partner, order):
    def place(key):
        # The direction tells apart the two ends of a chain that meet at a sharp corner.
        point, ahead = ends[key]
        return (*point, *ahead)

    closed, middle = order[0] in partner, False
    if not closed:
        if _after(place((order[-1][0], 1 - order[-1][1])), place(order[0])):
            order = _flipped(order)
    else:
        straight = [item for item in order if is_straight_edge(edges[item[0]][1])]

        def length_and_middle(item):
            near, far = ends[item[0], 0][0], ends[item[0], 1][0]
            return ((far - near).Length, *((near + far) * 0.5))

        middle = bool(straight)
        joint = order.index(_last(straight, length_and_middle) if middle else _last(order, place))
        order = order[joint:] + order[:joint]
        ahead = ends[order[0]][1]
        if _after(ahead, -ahead):
            # Entered at the joint the other way: the joint edge stays first when the joint is on it.
            order = _flipped(order[1:] + order[:1]) if middle else _flipped(order)
    return Piece(tuple(edges[index][0] for index, _ in order), order[0][1] == 0, closed, middle)


@dataclass(frozen=True)
class Run:
    """One edge of a path as its section goes along it: ``size`` mm straight, or radians about an arc ``axis``."""

    start: App.Vector
    ahead: App.Vector
    size: float
    center: App.Vector = None
    axis: App.Vector = None

    @property
    def bent(self):
        return self.axis is not None

    def carry(self, thing, amount):
        """A copy of the shape ``thing`` moved ``amount`` along the run."""
        thing = thing.copy()
        if self.bent:
            thing.rotate(self.center, self.axis, math.degrees(amount))
        else:
            thing.translate(self.ahead * amount)
        return thing

    def point(self, point, amount):
        """``point`` moved ``amount`` along the run."""
        if not self.bent:
            return point + self.ahead * amount
        return App.Rotation(self.axis, math.degrees(amount)).multVec(point - self.center) + self.center

    def ahead_at(self, amount):
        """Unit tangent ``amount`` along the run."""
        return App.Rotation(self.axis, math.degrees(amount)).multVec(self.ahead) if self.bent else self.ahead

    def radius_of(self, point):
        """Length ``point`` goes per unit of ``size``: its distance from the arc axis, 1 on a straight run."""
        if not self.bent:
            return 1.0
        radial = point - self.center
        return (radial - self.axis * radial.dot(self.axis)).Length

    def clears(self, section):
        """Whether ``section``, at the start of the run, is wholly on the outer side of the arc axis, not touching it."""
        if not self.bent:
            return True
        reach = section.BoundBox.DiagonalLength + (section.BoundBox.Center - self.center).Length
        axis = Part.makeLine(self.center - self.axis * reach, self.center + self.axis * reach)
        outward = section.Faces[0].CenterOfMass - self.center
        return outward.dot(self.start - self.center) > 0 and section.distToShape(axis)[0] > AXIS_CLEARANCE

    def foot(self, point):
        """(amount, start): ``point`` is ``start``, a point level with the start of the run, moved ``amount`` along it."""
        if not self.bent:
            amount = (point - self.start).dot(self.ahead)
            return amount, point - self.ahead * amount
        first, radial = self.start - self.center, point - self.center
        amount = math.atan2(self.axis.cross(first).dot(radial), first.dot(radial)) % (2 * math.pi)
        return amount, self.point(point, -amount)

    def extended(self, before, after, radius):
        """The run made longer by ``before`` and ``after`` mm, measured at ``radius`` (radius_of)."""
        first = -before / radius
        return replace(
            self,
            start=self.point(self.start, first),
            ahead=self.ahead_at(first),
            size=self.size + (before + after) / radius,
        )

    def placed(self, placement):
        rotation = placement.Rotation
        return replace(
            self,
            start=placement.multVec(self.start),
            ahead=rotation.multVec(self.ahead),
            center=placement.multVec(self.center) if self.bent else None,
            axis=rotation.multVec(self.axis) if self.bent else None,
        )

    def sweep(self, section):
        """``section`` (a face, or a wire of one), at the start of the run, swept along it: a section normal to a planar
        arc keeps its orientation along it, so its sweep is a revolution."""
        if self.bent:
            return section.revolve(self.center, self.axis, math.degrees(self.size))
        return section.extrude(self.ahead * self.size)

    def points(self):
        """Points along the run, to draw it."""
        steps = ARC_STEPS if self.bent else 1
        return [self.point(self.start, self.size * step / steps) for step in range(steps + 1)]


def edge_run(edge, forward):
    """The Run along the path edge ``edge``, in its own sense when ``forward``, else against it."""
    start, ahead = path_end(edge, forward)
    if not is_circular_arc(edge):
        return Run(start, ahead, (path_end(edge, not forward)[0] - start).Length)
    center, axis = edge.Curve.Center, edge.Curve.Axis
    if axis.cross(start - center).dot(ahead) < 0:
        axis = -axis
    return Run(start, ahead, edge.LastParameter - edge.FirstParameter, center, axis)


def _continues(edge, forward, after, after_forward):
    """Whether ``edge``, followed ``forward``, starts where ``after`` ends, tangent to it."""
    point, ahead = path_end(edge, forward)
    end, back = path_end(after, not after_forward)
    return (point - end).Length <= JOIN_GAP and _kink(ahead, back) <= JOIN_KINK


def chain_runs(edges, forward, middle):
    """(runs, closed) along the chained ``edges`` ([(name, edge)], end A to end B), attached as a Piece says.

    ValueError when an edge does not continue the one before it, tangent to it, or when ``middle`` and the last one
    does not come back to the first.
    """
    senses = [forward]
    for (before_name, before), (name, edge) in zip(edges, edges[1:]):
        sense = next((way for way in (True, False) if _continues(edge, way, before, senses[-1])), None)
        if sense is None:
            raise ValueError(f"{name} does not continue {before_name} tangent to it")
        senses.append(sense)
    closed = _continues(edges[0][1], forward, edges[-1][1], senses[-1])
    if middle and not closed:
        raise ValueError(f"{edges[0][0]} does not continue {edges[-1][0]} tangent to it")
    runs = [edge_run(edge, sense) for (_, edge), sense in zip(edges, senses)]
    if middle:
        whole = runs[0]
        half = replace(whole, size=whole.size / 2)
        second = replace(half, start=whole.point(whole.start, half.size), ahead=whole.ahead_at(half.size))
        runs = [second, *runs[1:], half]
    return _joined(runs, closed), closed


def _joined(runs, closed):
    """``runs`` made exactly continuous, so that a section carried along them (and round to a closed joint) meets the
    next one: each takes up the rounding of its joints, within JOIN_GAP and JOIN_KINK, and none adds up.

    A straight run goes from where the one before it ends to where the next one starts. An arc turns the section square
    to the straight edge after it (or to the first edge, at a closed joint), about its own axis; before another arc,
    which cannot take up a gap, its center moves so that it ends where that one starts.
    """
    point, ahead, joined = runs[0].start, runs[0].ahead, []
    for index, run in enumerate(runs):
        last = index == len(runs) - 1
        after = runs[index + 1] if not last else runs[0] if closed else None
        end = after.start if after is not None else run.point(run.start, run.size)
        run = replace(run, start=point)
        if not run.bent:
            way = end - point
            run = replace(run, ahead=way * (1 / way.Length), size=way.Length)
        elif after is not None:
            size, center = run.size, run.center
            if last or not after.bent:
                turned = App.Rotation(run.axis, math.degrees(size)).multVec(ahead)
                size += math.atan2(turned.cross(after.ahead).dot(run.axis), turned.dot(after.ahead))
            if last or after.bent:
                chord = end - point
                chord -= run.axis * chord.dot(run.axis)
                center = point + chord * 0.5 + run.axis.cross(chord) * (0.5 / math.tan(size / 2))
            run = replace(run, size=size, center=center)
        if run.bent:
            ahead = App.Rotation(run.axis, math.degrees(run.size)).multVec(ahead)
        point = run.point(point, run.size)
        joined.append(run)
    return joined


def overlap(runs, section, loop):
    """Indexes (i, j) of two ``runs`` where the solid of ``section`` along them goes through itself, or None.

    Told on points of the section every few mm of a run, taken back along the other one to its start: the arithmetic
    always ends, where an intersection of the solids may not. The hollow of a tube counts as material. ``loop``: the
    path ends where it starts; its two ends may overlap at that corner, as those of two profiles before their miter.
    """
    outlines = [face.OuterWire for face in section.Faces]
    filled = [Part.Face(wire) for wire in outlines]
    points = []
    for wire, face in zip(outlines, filled):
        around = wire.discretize(Number=OUTLINE_POINTS) + [vertex.Point for vertex in wire.Vertexes]
        third = len(around) // 3
        inside = [(a + b) * 0.5 for a, b in zip(around, around[third:] + around[:third])]
        points += around + [point for point in inside if face.isInside(point, OVERLAP_DEPTH, False)]
    box = section.BoundBox
    middle, reach = box.Center, box.DiagonalLength
    step = sum(face.Area for face in filled) / reach / 3

    boxes, places = [], []
    for run in runs:
        boxes.append(Part.Compound([run.sweep(face) for face in filled]).BoundBox)
        places.append((points, middle, filled))
        points = [run.point(point, run.size) for point in points]
        middle = run.point(middle, run.size)
        filled = [run.carry(face, run.size) for face in filled]

    def enters(i, j):
        """Whether a point of the section along the run ``i`` is inside the solid of the run ``j``."""
        run, (around, center, _) = runs[i], places[i]
        other, (_, level, faces) = runs[j], places[j]
        # Points at an end of the other run are on it: its neighbor starts there.
        near = OVERLAP_DEPTH / other.radius_of(level)
        count = math.ceil(run.size * run.radius_of(center) / step)
        for station in range(count + 1):
            amount = run.size * station / count
            if (other.foot(run.point(center, amount))[1] - level).Length > 2 * reach:
                continue
            for point in around:
                along, foot = other.foot(run.point(point, amount))
                if near < along < other.size - near and any(
                    face.isInside(foot, OVERLAP_DEPTH, False) for face in faces
                ):
                    return True
        return False

    for i, j in itertools.combinations(range(len(runs)), 2):
        if loop and (i, j) == (0, len(runs) - 1):
            continue
        # Two runs one after the other are on either side of the section between them, unless one turns more than half
        # a circle.
        if j == i + 1 and not any(runs[k].bent and runs[k].size > math.pi for k in (i, j)):
            continue
        if boxes[i].intersect(boxes[j]) and (enters(i, j) or enters(j, i)):
            return i, j
    return None


def is_chain(profile):
    """Whether ``profile`` is a Profile over several path edges, also after its path is deleted."""
    if profile is None or not is_profile(profile):
        return False
    target = getattr(profile, "Target", None)
    return len(target[1]) > 1 if target else hasattr(profile, "BendRadii")


def chain_problem(piece):
    """Why a tool that follows one path edge cannot take ``piece``, made from a profile over a chain; None when it can."""
    profile = get_profile_from_trimmedbody(piece)
    if not is_chain(profile):
        return None
    return translate(
        "MaxProFrame", "{} is one bent piece over several path edges: this tool does not work on it yet."
    ).format(profile.Label)


def refuse_chain(piece, error=ValueError):
    """Raise ``error`` with chain_problem when ``piece`` is made from a profile over a chain."""
    problem = chain_problem(piece)
    if problem is not None:
        raise error(problem)
