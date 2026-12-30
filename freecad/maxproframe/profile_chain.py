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
    NOMINAL_K,
    get_profile_from_trimmedbody,
    is_circular_arc,
    is_extrudedcutout,
    is_profile,
    is_profile_path,
    is_straight_edge,
    piece_stack,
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
# Two arcs one after the other are one bend when their radii (mm) and axes (radians) differ by less.
SAME_RADIUS = 0.05
SAME_PLANE = math.radians(0.05)
# Distance (mm) from the arc axis below which a section reaches it.
AXIS_CLEARANCE = 1e-6
# Depth (mm) a point of a run must have in another one to count as overlapping it: less is contact.
OVERLAP_DEPTH = 1e-3
# Depth (mm) two runs may go into each other between two places that are looked at, at most.
OVERLAP_SKIP = 0.025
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
    ``path``: the edges, end A to end B, of the bent piece a piece of one edge is welded into (``apart``).
    """

    names: tuple
    forward: bool = False
    closed: bool = False
    middle: bool = False
    path: tuple = ()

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

    The edges of a bent piece are followed as it follows them, and name its path: the section of each one is the one the
    bent piece has there (``carried_up``).
    """
    shapes, alone = dict(edges), {name: Piece((name,)) for name, _ in edges}
    for piece in pieces:
        if len(piece.names) > 1:
            senses = _senses([(name, shapes[name]) for name in piece.names], piece.forward)
            for name, forward in zip(piece.names, senses):
                alone[name] = Piece((name,), forward=forward, path=piece.names)
    return list(alone.values())


def carried_up(edges, name, forward, upward):
    """Where the up of the section of the piece bent over the ``edges`` ([(name, edge)], end A to end B; None for one
    that is gone) looks at the start of its edge ``name``, followed ``forward``.

    ``upward`` gives the up of the first bend by its axis: the section is carried from there. Only the edges still
    joined to ``name`` count; None when no arc is among them.
    """
    count, index = len(edges), [other for other, _ in edges].index(name)

    def joined(before, after):
        pair = edges[before % count][1], edges[after % count][1]
        return all(map(is_profile_path, pair)) and any(
            _continues(pair[1], way, pair[0], other) for way, other in itertools.product((True, False), repeat=2)
        )

    joints = [joined(place, place + 1) for place in range(count)]  # The last one is that of a closed path.
    if not all(joints[:-1]):
        while joints[index - 1]:
            index -= 1
        order = [index % count]
        while joints[order[-1]]:
            order.append((order[-1] + 1) % count)
        edges = [edges[place] for place in order]
    if not any(is_circular_arc(edge) for _, edge in edges):
        return None
    index, found = [other for other, _ in edges].index(name), []
    for first in (True, False):
        try:
            found.append(_senses(edges, first))
        except ValueError:
            continue
    if not found:
        return None
    # Two arcs that make a ring go on both ways.
    senses = max(found, key=lambda senses: senses[index] == forward)
    runs = [edge_run(edge, sense) for (_, edge), sense in zip(edges, senses)]
    up = upward(next(run.axis for run in runs if run.bent))
    for run in runs[:index]:
        up = run.turned(up)
    return up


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

    def carry_frame(self, frame, amount):
        """The Placement ``frame`` moved ``amount`` along the run, as ``carry`` moves a shape."""
        turn = App.Rotation(self.axis, math.degrees(amount)) if self.bent else App.Rotation()
        return App.Placement(self.point(frame.Base, amount), turn.multiply(frame.Rotation))

    def point(self, point, amount):
        """``point`` moved ``amount`` along the run."""
        if not self.bent:
            return point + self.ahead * amount
        return App.Rotation(self.axis, math.degrees(amount)).multVec(point - self.center) + self.center

    def turned(self, way):
        """The direction ``way`` as it is once carried along the whole run."""
        return App.Rotation(self.axis, math.degrees(self.size)).multVec(way) if self.bent else way

    def goes_on(self, before):
        """Whether the run is one bend with the run ``before`` it: as large, the same way, in the same plane."""
        return (
            self.bent
            and before.bent
            and abs(self.radius_of(self.start) - before.radius_of(before.start)) < SAME_RADIUS
            and self.axis.getAngle(before.axis) < SAME_PLANE
        )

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

    def _facing_out(self, section):
        """``section``, at the start of the bend, turned to have its outer side toward +X."""
        outward = self.start - self.center
        outward -= self.axis * outward.dot(self.axis)
        frame = App.Placement(App.Vector(), App.Rotation(outward, self.axis, App.Vector(), "XYZ"))
        return section.transformed(frame.inverse().toMatrix())

    def depth_of(self, section):
        """How deep (mm) ``section``, at the start of the bend, is in its plane, from inner to outer side."""
        return self._facing_out(section).optimalBoundingBox(False).XLength

    def cut_gain(self, section, k_factor):
        """Mm the ``k_factor`` of a piece adds to what the run takes of its straight bar, its ``section`` at the start
        of the run: angle x (K - 0.5) x depth of the section in a bend. 0 on a straight run and with NOMINAL_K."""
        if not self.bent or k_factor == NOMINAL_K:
            return 0.0
        return self.size * (k_factor - NOMINAL_K) * self.depth_of(section)

    def measured_k(self, section, cut, outer, angle):
        """The K-factor that a test piece with ``section``, at the start of the bend, gives: cut ``cut`` mm long, it is
        ``outer`` mm along its outer face once bent ``angle`` radians in all. None without the three of them."""
        if min(cut, outer, angle) <= 0:
            return None
        section = self._facing_out(section)
        box, area = section.optimalBoundingBox(False), sum(face.Area for face in section.Faces)
        centroid = sum(face.CenterOfMass.x * face.Area for face in section.Faces) / area
        return NOMINAL_K + (box.XMax - centroid - (outer - cut) / angle) / box.XLength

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
    """The outline of a section (its hollow counts as material), drawn flat: every place in it is (u, v).

    ``spots``: the places looked at. ``more``: those between them that only two bends need, whose round sides may touch
    away from the corners; as close as it takes at the ``radius`` of the tightest one not to miss OVERLAP_SKIP.
    """

    def __init__(self, faces, radius):
        self.lines, self.spots, self.more, inner, area = [], [], [], [], 0
        spacing = math.sqrt(3 * radius * OVERLAP_SKIP)
        for face in faces:
            wire = face.OuterWire
            for edge in wire.Edges:
                if isinstance(edge.Curve, Part.Line):
                    # The middle of a side too: its corners may slide along the outline of the other run.
                    line, spots = {"Number": 2}, {"Number": 3}
                    self.more += self._places(edge, Number=math.ceil(edge.Length / spacing) + 1)
                else:
                    line, spots = {"Deflection": OVERLAP_DEPTH}, {"Deflection": OVERLAP_DEPTH * 8}
                places = self._places(edge, **line)
                self.lines += [(*start, *end) for start, end in zip(places, places[1:])]
                self.spots += self._places(edge, **spots)
            area += abs(sum(u1 * v2 - u2 * v1 for u1, v1, u2, v2 in self._around(wire)) / 2)
            around = self._places(wire, Number=OUTLINE_POINTS) + [(vertex.X, vertex.Y) for vertex in wire.Vertexes]
            third = len(around) // 3
            # Two runs that go one along the other have only these inside each other.
            inner += [((a + c) / 2, (b + d) / 2) for (a, b), (c, d) in zip(around, around[third:] + around[:third])]
        corners = _hull({line[:2] for line in self.lines})
        sides = list(zip(corners, corners[1:] + corners[:1]))
        # (normal, reach) of each side: the outline is on the inner side of all of them, and is them when convex.
        self.sides = []
        for (u1, v1), (u2, v2) in sides:
            size = math.dist((u1, v1), (u2, v2))
            normal = (v2 - v1) / size, (u1 - u2) / size
            self.sides.append((*normal, u1 * normal[0] + v1 * normal[1]))
        self.convex = len(faces) == 1 and area > (1 - 1e-6) * sum(u1 * v2 - u2 * v1 for (u1, v1), (u2, v2) in sides) / 2
        us, vs = zip(*corners)
        self.box = ((1, 0, max(us)), (-1, 0, -min(us)), (0, 1, max(vs)), (0, -1, -min(vs)))
        self.middle = ((min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2)
        self.radius = max(math.dist(self.middle, corner) for corner in corners) + OVERLAP_DEPTH
        self.spots = list(dict.fromkeys(self.spots + [spot for spot in inner if self.away(*spot)[0] < -OVERLAP_DEPTH]))
        self.more = [spot for spot in dict.fromkeys(self.more) if spot not in self.spots]

    @staticmethod
    def _places(shape, **how):
        # Rounded, for the edges of an outline to meet exactly: ``away`` counts how many are to one side of a place.
        return [(round(point.x, 7), round(point.y, 7)) for point in shape.discretize(**how)]

    def _around(self, wire):
        """The lines of the outline ``wire``, end to end."""
        places = []
        for edge in wire.OrderedEdges:
            how = {"Number": 2} if isinstance(edge.Curve, Part.Line) else {"Deflection": OVERLAP_DEPTH}
            some = self._places(edge, **how)
            places += some if edge.Orientation == "Forward" else some[::-1]
        return [(*start, *end) for start, end in zip(places, places[1:] + places[:1])]

    def away(self, u, v):
        """(off, normal): how far the place (u, v) is outside the outline, at least (negative: inside, by how much), and
        the normal (u, v) of a line with all of the outline behind it that is as far; None in a recess of it."""
        for sides in (self.box, self.sides):
            off, *normal = max((u * nu + v * nv - reach, nu, nv) for nu, nv, reach in sides)
            if off > OVERLAP_SKIP:
                return off, normal
        if off > 0 or self.convex:
            return off, normal
        inside, nearest = False, math.inf
        for u1, v1, u2, v2 in self.lines:
            if (v1 > v) != (v2 > v) and u < u1 + (v - v1) * (u2 - u1) / (v2 - v1):
                inside = not inside
            along, up = u2 - u1, v2 - v1
            part = ((u - u1) * along + (v - v1) * up) / ((along * along + up * up) or 1)
            part = min(max(part, 0), 1)
            nearest = min(nearest, math.hypot(u1 + part * along - u, v1 + part * up - v))
        return (-nearest if inside else nearest), None

    def beyond(self, u, v):
        """As ``away``, for the middle of another section of this size: until both may touch."""
        far = math.dist(self.middle, (u, v))
        normal = ((u - self.middle[0]) / far, (v - self.middle[1]) / far) if far else None
        return far - 2 * self.radius - OVERLAP_DEPTH, normal


def _hull(places):
    """The corners of the smallest convex outline around ``places``, counterclockwise."""
    corners = []
    for way in (1, -1):
        side = []
        for place in sorted(places)[::way]:
            while len(side) > 1:
                (u1, v1), (u2, v2) = side[-2:]
                if (u2 - u1) * (place[1] - v1) - (v2 - v1) * (place[0] - u1) > 0:
                    break
                side.pop()
            side.append(place)
        corners += side[:-1]
    return corners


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
        return _Lane(run, self.run.turned(self.across), self.run.turned(self.up))

    def start(self, spot):
        return self.run.start + self.across * spot[0] + self.up * spot[1]

    def foot(self, point, way, turn):
        """(gap, place, pace, change, radius) of ``point``, which goes the unit direction ``way`` and turns by ``turn``
        per mm: its place in the section, the pace of that place and its change, and its distance from the arc axis.

        ``gap``: how far (mm) it is at least from being beside the run, 0 from OVERLAP_DEPTH after its start, where its
        neighbor ends, to as much before its end.
        """
        run = self.run
        if not run.bent:
            point = point - run.start
            along = point.dot(run.ahead)
            gap = max(OVERLAP_DEPTH - along, along - run.size + OVERLAP_DEPTH, 0)
            place, pace, change = ((it.dot(self.across), it.dot(self.up)) for it in (point, way, turn))
            return gap, place, pace, change, math.inf
        point = point - run.center
        out, on, level = point.dot(self.out), point.dot(self.on), point.dot(run.axis)
        radius = math.hypot(out, on)
        angle, margin = math.atan2(on, out) % (2 * math.pi), OVERLAP_DEPTH / max(radius, OVERLAP_DEPTH)
        gap = 0
        if not margin < angle < run.size - margin:
            past = angle - run.size if angle > run.size else 0
            gap = max(radius * math.sin(min(past, 2 * math.pi - angle, math.pi / 2)), OVERLAP_DEPTH)
        outward = (self.out * out + self.on * on) * (1 / (radius or 1))
        about = run.axis.cross(outward).dot(way)
        moves = ((way.dot(outward), way), (turn.dot(outward) + about * about / (radius or 1), turn))
        place = [first + radius * each + level * other for first, each, other in self.flat]
        pace, change = (
            [away * each + move.dot(run.axis) * other for _, each, other in self.flat] for away, move in moves
        )
        return gap, place, pace, change, radius

    def meets(self, spot, other, away, margin=0):
        """Whether the place ``spot`` of the section, going along this run, comes OVERLAP_DEPTH into the outline ``away``
        tells of, in the section of the lane ``other``, beside that run or up to ``margin`` past it.

        From each place looked at it goes on as far as it may without going OVERLAP_SKIP into it: by its pace toward the
        outline, the change of it, and how much that change can grow. A run beside another one is so followed in a few
        steps however long and close they are, and a corner that goes through is not missed. A straight run beside a
        straight one is followed only where it is beside it.
        """
        run, point = self.run, self.start(spot)
        first, last = 0, run.size
        if run.bent:
            base = run.center + run.axis * (point - run.center).dot(run.axis)
            radial = point - base
            size = radial.Length  # Of a radian.
            radial = radial * (1 / size)
            tangent, bend = run.axis.cross(radial), 1 / size
        else:
            size, bend = 1, 0
            if not other.run.bent:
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
                cos, sin = math.cos(amount), math.sin(amount)
                outward = radial * cos + tangent * sin
                at, way, turn = base + outward * size, tangent * cos - radial * sin, outward * -bend
            else:
                at, way, turn = point + run.ahead * amount, run.ahead, App.Vector()
            gap, place, pace, change, radius = other.foot(at, way, turn)
            off, normal = away(*place)
            if gap <= margin and off < -OVERLAP_DEPTH:
                return True
            if amount >= last:
                return False
            room = max(off + OVERLAP_SKIP, 0)
            if normal:
                toward, more = (max(-it[0] * normal[0] - it[1] * normal[1], 0) for it in (pace, change))
            else:
                toward, more = math.hypot(*pace), math.hypot(*change)
            # The change grows at most by this per mm until the distance from the arc axis of the other run halves.
            radius = max(radius, OVERLAP_DEPTH)  # On that axis only the room tells how far to go on.
            growth = 2 * bend * bend + 6 * bend / radius + 12 / (radius * radius)
            slow = toward + math.sqrt(toward * toward + 1.2 * room * more)
            stride = min(
                1.2 * room / slow if slow else math.inf,
                (2.4 * room / growth) ** (1 / 3) if growth else math.inf,
                radius / 2,
            )
            stride = max(stride, room, gap - margin + OVERLAP_SKIP if gap > margin else 0)
            amount = amount + stride / size if stride < (last - amount) * size else last


def overlap(runs, section, loop):
    """Indexes (i, j) of two ``runs`` where the solid of ``section`` along them goes through itself, or None.

    Told on points of the section, taken along one run and back along the other one to its start: the arithmetic
    always ends, where an intersection of the solids may not. The hollow of a tube counts as material. Runs that touch
    without going into each other do not overlap; those that go some 0.05 mm into each other always do. ``loop``: the
    path ends where it starts; its two ends may overlap at that corner, as those of two profiles before their miter.
    """
    frame = App.Placement(runs[0].start, App.Rotation(App.Vector(0, 0, 1), runs[0].ahead))
    flat = section.transformed(frame.inverse().toMatrix())
    # That of the outer side of the section, half as wide at least.
    tightest = (
        min(run.radius_of(run.start) for run in runs if run.bent)
        + min(flat.BoundBox.XLength, flat.BoundBox.YLength) / 2
    )
    region = _Region(flat.Faces, tightest)
    lanes = [_Lane(runs[0], *(frame.Rotation.multVec(App.Vector(*way)) for way in ((1, 0, 0), (0, 1, 0))))]
    for run in runs[1:]:
        lanes.append(lanes[-1].next(run))
    for i, j in itertools.combinations(range(len(runs)), 2):
        if loop and (i, j) == (0, len(runs) - 1):
            continue
        # Two runs one after the other are on either side of the section between them, unless one turns more than half
        # a circle.
        if j == i + 1 and not any(runs[k].bent and runs[k].size > HALF_TURN for k in (i, j)):
            continue
        if not lanes[i].meets(region.middle, lanes[j], region.beyond, region.radius):
            continue
        spots = region.spots + (region.more if runs[i].bent and runs[j].bent else [])
        for one, other in ((lanes[i], lanes[j]), (lanes[j], lanes[i])):
            if any(one.meets(spot, other, region.away) for spot in spots):
                return i, j
    return None


def is_chain(profile):
    """Whether ``profile`` is a Profile over several path edges, also after its path is deleted."""
    if profile is None or not is_profile(profile):
        return False
    target = getattr(profile, "Target", None)
    return len(target[1]) > 1 if target and any(target[1]) else hasattr(profile, "BendRadii")


def path_edge(profile):
    """The edge ``profile`` is attached to, or None: the path or the edge is gone."""
    target = getattr(profile, "Target", None)
    try:
        edge = target[0].getSubObject(target[1][0])
    except Exception:
        return None
    return edge if isinstance(edge, Part.Edge) else None


def is_bent(profile):
    """Whether ``profile`` is a Profile over an arc or a chain, also after its path is deleted; not a straight edge of a
    welded path (BendEdge)."""
    if is_chain(profile):
        return True
    if profile is None or not is_profile(profile):
        return False
    edge = path_edge(profile)
    # The edge first: the bend of a profile just moved to another one is that of its last recompute.
    return is_circular_arc(edge) if edge is not None else hasattr(profile, "BendRadius")


def _problem(piece, refused):
    """The refusal of ``piece`` (a Link stands for what it links) when its profile is ``refused``, else None."""
    if piece is None:
        return None
    profile = get_profile_from_trimmedbody(piece.getLinkedObject(True))
    if not refused(profile):
        return None
    return translate("MaxProFrame", "{} is a bent piece: this tool does not follow its bends yet.").format(
        profile.Label
    )


def bent_problem(piece):
    """Why a tool that follows one straight axis cannot take ``piece``, made from a bent profile; None when it can."""
    return _problem(piece, is_bent)


def refuse_bent(piece, error=ValueError):
    """Raise ``error`` with bent_problem when ``piece`` is made from a bent profile."""
    problem = bent_problem(piece)
    if problem is not None:
        raise error(problem)


def miter_problem(piece, body=None):
    """Why End Miter cannot take ``piece``, as the body or as a boundary of ``body``, nor Extend / Cut as the body; None
    when they can: a bent piece is cut at its straight ends, but not one over a single arc, a Link to one, one with holes
    or cutouts, or a loop with itself."""
    profile = get_profile_from_trimmedbody(piece)
    itself = body is not None and get_profile_from_trimmedbody(body) == profile
    if is_chain(profile) and not itself and not any(map(is_extrudedcutout, piece_stack(piece))):
        return None
    return bent_problem(piece)


def chain_problem(piece):
    """As bent_problem, for a tool that takes a profile over one arc but not over several path edges."""
    return _problem(piece, is_chain)


def refuse_chain(piece, error=ValueError):
    """Raise ``error`` with chain_problem when ``piece`` is made from a profile over a chain."""
    problem = chain_problem(piece)
    if problem is not None:
        raise error(problem)
