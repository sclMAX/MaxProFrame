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
# DXF of four decimals stays within both, one of three only where its edges are long and its bends wide enough;
# _joined takes the rounding up.
JOIN_GAP = 0.01
JOIN_KINK = math.radians(0.05)
# Edges past those limits that are still this close are told as nearly joined: a mistake or a coarser rounding.
NEAR_GAP = 1.0
NEAR_KINK = math.radians(1)
# Distance (mm) from the arc axis below which a section reaches it.
AXIS_CLEARANCE = 1e-6
# Depth (mm) a point of a run must have in another one to count as overlapping it: less is contact.
OVERLAP_DEPTH = 1e-3
# Points along an arc of a drawn path.
ARC_STEPS = 32
# Angle (radians) past which a bend turns back on what is next to it: half a circle, but for the rounding.
HALF_TURN = math.pi + 1e-6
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
    ``bend``: the arc edge whose bending plane a straight piece takes its orientation from (``apart``).
    """

    names: tuple
    forward: bool = False
    closed: bool = False
    middle: bool = False
    bend: str = None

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
    one Piece each. Pieces are in the order of their first edge in ``edges``. What each one is depends on the geometry
    only, not on the order or the sense of the edges: end A is the end of the chain with the greatest x (then y, then
    z), and a closed chain has its joint in the middle of its longest straight edge, or between two arcs without one.
    """
    ends = {
        (index, end): path_end(edge, end == 0)
        for index, (_, edge) in enumerate(edges)
        for end in ((0, 1) if is_profile_path(edge) else ())
    }
    nodes = meeting_points({key: point for key, (point, _) in ends.items()}, JOIN_GAP)
    ways, partner = {}, {}
    for _, keys in nodes:
        short = any((index, 1 - end) in keys for index, end in keys)
        for key in keys:
            ways[key] = [
                other for other in keys if other[0] != key[0] and _kink(ends[key][1], ends[other][1]) <= JOIN_KINK
            ]
            if short and ways[key]:
                # An edge no longer than JOIN_GAP has both ends here: the edges at each one continue it, not each other.
                gaps = [(ends[other][0] - ends[key][0]).Length for other in ways[key]]
                ways[key] = [other for other, gap in zip(ways[key], gaps) if gap <= min(gaps) + MEET_TOLERANCE]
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


def apart(edges, pieces):
    """The Piece of each of the ``edges`` of group_edges on its own, in order, to weld those of each of its ``pieces``.

    The edges of a bent piece are followed the same way, so that their sections match at the joints: the way the first
    straight one is followed as a profile on one edge. A straight one names the arc nearest along the chain, the one
    before it when two are as near: both turn their section to its bending plane.
    """
    shapes, alone = dict(edges), {name: Piece((name,)) for name, _ in edges}
    for piece in pieces:
        if len(piece.names) == 1:
            continue
        chain = [(name, shapes[name]) for name in piece.names]
        senses = _senses(chain, piece.forward)
        arcs = [index for index, (_, edge) in enumerate(chain) if is_circular_arc(edge)]
        kept = next((index for index in range(len(chain)) if index not in arcs), 0)

        for index, name in enumerate(piece.names):
            ways = [(abs(arc - index), arc) for arc in arcs]
            if piece.closed:
                ways += [(len(chain) - way, arc) for way, arc in ways]
            bend = None if index in arcs else piece.names[min(ways)[1]]
            alone[name] = Piece((name,), forward=senses[index] != senses[kept], bend=bend)
    return list(alone.values())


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


def _senses(edges, forward):
    """Whether each of the chained ``edges`` ([(name, edge)]) is followed in its own sense, the first one ``forward``.

    ValueError when an edge does not continue the one before it, tangent to it.
    """
    senses = [forward]
    for (before_name, before), (name, edge) in zip(edges, edges[1:]):
        sense = next((way for way in (True, False) if _continues(edge, way, before, senses[-1])), None)
        if sense is None:
            raise ValueError(f"{name} does not continue {before_name} tangent to it")
        senses.append(sense)
    return senses


def chain_runs(edges, forward, middle):
    """(runs, closed) along the chained ``edges`` ([(name, edge)], end A to end B), attached as a Piece says.

    ValueError when an edge does not continue the one before it, tangent to it, or when ``middle`` and the last one
    does not come back to the first.
    """
    senses = _senses(edges, forward)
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


class _Region:
    """The outline of a section (its hollow counts as material), drawn flat: every place in it is (u, v)."""

    def __init__(self, faces):
        self.lines, self.spots, inner = [], [], []
        for face in faces:
            wire = face.OuterWire
            for edge in wire.Edges:
                straight = isinstance(edge.Curve, Part.Line)
                # The middle of a short side too: its corners may slide along the outline of the other run.
                count = max(math.ceil(edge.Length / wire.Length * OUTLINE_POINTS) + 1, 3)
                places = self._places(edge, **({"Number": 2} if straight else {"Deflection": OVERLAP_DEPTH}))
                self.lines += [(*start, *end) for start, end in zip(places, places[1:])]
                self.spots += self._places(
                    edge, **({"Number": count} if straight else {"Deflection": OVERLAP_DEPTH * 4})
                )
            around = self._places(wire, Number=OUTLINE_POINTS) + [(vertex.X, vertex.Y) for vertex in wire.Vertexes]
            third = len(around) // 3
            # Two runs that go one along the other have only these inside each other.
            inner += [((a + c) / 2, (b + d) / 2) for (a, b), (c, d) in zip(around, around[third:] + around[:third])]
        self.left, self.right = (limit(u for line in self.lines for u in line[::2]) for limit in (min, max))
        self.bottom, self.top = (limit(v for line in self.lines for v in line[1::2]) for limit in (min, max))
        self.spots += [spot for spot in inner if self.away(*spot) == 0]
        self.middle = ((self.left + self.right) / 2, (self.bottom + self.top) / 2)
        self.radius = max(math.dist(self.middle, line[:2]) for line in self.lines) + OVERLAP_DEPTH

    @staticmethod
    def _places(shape, **how):
        # Rounded, for the edges of an outline to meet exactly: ``away`` counts how many are to one side of a place.
        return [(round(point.x, 7), round(point.y, 7)) for point in shape.discretize(**how)]

    def away(self, u, v):
        """0 for a place more than OVERLAP_DEPTH inside the outline, else a length > 0, how far it is from it at least."""
        outside = math.hypot(max(self.left - u, u - self.right, 0), max(self.bottom - v, v - self.top, 0))
        if outside > 0:
            return outside
        inside, nearest = False, math.inf
        for u1, v1, u2, v2 in self.lines:
            if (v1 > v) != (v2 > v) and u < u1 + (v - v1) * (u2 - u1) / (v2 - v1):
                inside = not inside
            along, up = u2 - u1, v2 - v1
            part = ((u - u1) * along + (v - v1) * up) / ((along * along + up * up) or 1)
            part = min(max(part, 0), 1)
            nearest = min(nearest, math.hypot(u1 + part * along - u, v1 + part * up - v))
        return 0 if inside and nearest > OVERLAP_DEPTH else max(nearest, OVERLAP_DEPTH)


class _Lane:
    """The space a section sweeps along ``run``, with ``across`` and ``up`` the axes of its places at the start."""

    def __init__(self, run, across, up):
        self.run, self.across, self.up = run, across, up
        if run.bent:
            radial = run.start - run.center
            self.out = (radial - run.axis * radial.dot(run.axis)).normalize()
            self.on = run.axis.cross(self.out)
            level = run.center - run.start
            self.flat = [(level.dot(way), self.out.dot(way), run.axis.dot(way)) for way in (across, up)]

    def next(self, run):
        turn = App.Rotation(self.run.axis, math.degrees(self.run.size)) if self.run.bent else App.Rotation()
        return _Lane(run, turn.multVec(self.across), turn.multVec(self.up))

    def start(self, spot):
        return self.run.start + self.across * spot[0] + self.up * spot[1]

    def foot(self, point):
        """(gap, u, v): the place of ``point`` in the section, and how far (mm) it is at least from being beside the run:
        none (0) from OVERLAP_DEPTH after its start, where its neighbor ends, to as much before its end."""
        run = self.run
        if not run.bent:
            point = point - run.start
            along = point.dot(run.ahead)
            gap = max(OVERLAP_DEPTH - along, along - run.size + OVERLAP_DEPTH, 0)
            return gap, point.dot(self.across), point.dot(self.up)
        point = point - run.center
        out, on, level = point.dot(self.out), point.dot(self.on), point.dot(run.axis)
        radius = math.hypot(out, on)
        angle, margin = math.atan2(on, out) % (2 * math.pi), OVERLAP_DEPTH / max(radius, OVERLAP_DEPTH)
        gap = 0
        if not margin < angle < run.size - margin:
            past = angle - run.size if angle > run.size else 0
            gap = max(radius * math.sin(min(past, 2 * math.pi - angle, math.pi / 2)), OVERLAP_DEPTH)
        return gap, *(first + radius * each + level * other for first, each, other in self.flat)

    def meets(self, spot, other, away, step, margin=0):
        """Whether the place ``spot`` of the section, going along this run, comes to where ``away`` (of its place in
        the section of the lane ``other``) is 0, beside that run or up to ``margin`` past it. Told every ``step`` mm.

        A place that is some way off goes on by as much at once: it cannot be there before. Beside a straight run, a
        straight one is followed only where it is beside it, by how much it moves across it: not at all when parallel.
        """
        run, point = self.run, self.start(spot)
        first, last = 0, run.size
        if run.bent:
            base = run.center + run.axis * (point - run.center).dot(run.axis)
            radial = point - base
            tangent, speed = run.axis.cross(radial), radial.Length
        elif other.run.bent:
            speed = 1
        else:
            speed = run.ahead.cross(other.run.ahead).Length
            along, pace = (point - other.run.start).dot(other.run.ahead), run.ahead.dot(other.run.ahead)
            low, high = OVERLAP_DEPTH - margin - along, other.run.size - OVERLAP_DEPTH + margin - along
            if abs(pace) < PARALLEL_TOLERANCE:
                if not low < 0 < high:
                    return False
            else:
                low, high = sorted((low / pace, high / pace))
                first, last = max(first, low), min(last, high)
                if first >= last:
                    return False
            margin = math.inf
        amount = first
        while True:
            if run.bent:
                at = base + radial * math.cos(amount) + tangent * math.sin(amount)
            else:
                at = point + run.ahead * amount
            gap, u, v = other.foot(at)
            off = max(away(u, v), gap - margin)
            if off <= 0:
                return True
            if amount >= last:
                return False
            # Finer where it all but touches: a round side dips into another one for less than a step.
            stride = max(off, step if off > step / 4 else step / 4)
            amount = amount + stride / speed if speed * (last - amount) > stride else last


def overlap(runs, section, loop):
    """Indexes (i, j) of two ``runs`` where the solid of ``section`` along them goes through itself, or None.

    Told on points of the section every few mm of a run, taken back along the other one to its start: the arithmetic
    always ends, where an intersection of the solids may not. The hollow of a tube counts as material. Runs that touch
    without going into each other (OVERLAP_DEPTH) do not overlap. ``loop``: the path ends where it starts; its two ends
    may overlap at that corner, as those of two profiles before their miter.
    """
    frame = App.Placement(runs[0].start, App.Rotation(App.Vector(0, 0, 1), runs[0].ahead))
    region = _Region(section.transformed(frame.inverse().toMatrix()).Faces)
    lanes = [_Lane(runs[0], *(frame.Rotation.multVec(App.Vector(*way)) for way in ((1, 0, 0), (0, 1, 0))))]
    for run in runs[1:]:
        lanes.append(lanes[-1].next(run))
    step = sum(Part.Face(face.OuterWire).Area for face in section.Faces) / region.radius / 6

    def beyond(u, v):
        return max(math.dist(region.middle, (u, v)) - 2 * region.radius, 0)

    for i, j in itertools.combinations(range(len(runs)), 2):
        if loop and (i, j) == (0, len(runs) - 1):
            continue
        # Two runs one after the other are on either side of the section between them, unless one turns more than half
        # a circle.
        if j == i + 1 and not any(runs[k].bent and runs[k].size > HALF_TURN for k in (i, j)):
            continue
        if not lanes[i].meets(region.middle, lanes[j], beyond, step, region.radius):
            continue
        for one, other in ((lanes[i], lanes[j]), (lanes[j], lanes[i])):
            if any(one.meets(spot, other, region.away, step) for spot in region.spots):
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
