"""Where things are on a bent profile: its two ends, each one as an end of a straight bar along its last run, and the
places along it, by their distance from end A on the neutral axis."""

import itertools
import math
from dataclasses import dataclass

import FreeCAD as App
import Part

from freecad.maxproframe._utils import bend_k_factor, get_profile_from_trimmedbody, piece_stack
from freecad.maxproframe.ff_tools import translate
from freecad.maxproframe.profile_chain import JOIN_KINK, Run, is_bent, parallel, refuse_bent

# What a face of a bent piece is (Located.kind): the flat side of a straight run, that of a bend (square to its axis),
# a flat face that cuts the path (an end, square, beveled or trimmed), or a curved one.
STRAIGHT_SIDE, BEND_SIDE, END, CURVED = "straight side", "bend side", "end", "curved"
# Sine of the angle below which a flat face, or what is placed on the piece, goes along a run: the edges of its path may
# be as far from tangent.
PLACED_TOLERANCE = math.sin(JOIN_KINK)
# Two runs are as near to a point when their distances to it (mm) differ by less.
NEAR_TOLERANCE = 1e-6
# Distance (mm) from a run within which a point is in it.
HOLD_TOLERANCE = 1e-3
# The most it may be on a path with rounded coordinates: less than a wall, so no other face or corner is taken for one.
MAX_SLACK = 0.1


@dataclass(frozen=True)
class BentEnd:
    """An end of a bent profile.

    ``frame``: that of the profile as the runs carry it to this end, its origin where the end is, its Z from end A to
    end B along the path; a section drawn in the profile is placed by it there. ``straight``: mm the path goes straight
    at this end, 0 when it finishes in a bend, along ``edges`` runs in line.
    """

    frame: App.Placement
    straight: float
    edges: int


def bent_ends(runs, frame):
    """The BentEnd A and B of the path ``runs`` (profile_chain.Run, end A to end B, OffsetA and OffsetB included), with
    ``frame`` that of the profile at end A; None for a straight profile, which has no runs."""
    if not runs:
        return None
    frames = [frame]
    for run in runs:
        frames.append(run.carry_frame(frames[-1], run.size))
    return _end(runs, frames, -1), _end(runs[::-1], frames[::-1], 1)


def _end(runs, frames, way):
    line = [*itertools.takewhile(lambda run: not run.bent and parallel(run.ahead, runs[0].ahead), runs)]
    straight = sum(run.size for run in line)
    # Straight from the bend next to it, whatever rounding the path has: the section there is that of the bend.
    out = App.Placement(App.Vector(0, 0, way * straight), App.Rotation())
    return BentEnd(frames[len(line)].multiply(out), straight, len(line))


@dataclass(frozen=True)
class Stretch:
    """A run of a bent piece as it is made, OffsetA and OffsetB included.

    ``frame``: that of the profile at its start, ``start`` mm from end A. ``length`` and ``start`` are measured on the
    neutral axis (the centroid of the section), which goes ``radius`` mm per unit of ``run.size`` (Run.radius_of).
    ``origin``: mm from end A to where the path of the run starts, which is not its start in a first run with OffsetA.
    ``gain``: mm its K-factor adds to it on the straight bar (Run.cut_gain): it places nothing on the piece.
    """

    run: Run
    frame: App.Placement
    start: float
    length: float
    radius: float
    origin: float
    gain: float

    def frame_at(self, distance):
        """The frame of the profile ``distance`` mm from end A of the piece; past its ends the run goes on."""
        return self.run.carry_frame(self.frame, (distance - self.start) / self.radius)

    def distance_of(self, point):
        """The distance from end A at which the section goes through ``point``; past the ends of the run it goes on, of a
        bend until the middle of the way back."""
        run = self.run
        if not run.bent:
            return self.start + (point - run.start).dot(run.ahead) * self.radius
        first, now = run.start - run.center, point - run.center
        angle = math.atan2(run.axis.cross(first).dot(now), first.dot(now) - first.dot(run.axis) * now.dot(run.axis))
        angle = (angle - run.size / 2 + math.pi) % (2 * math.pi) - math.pi + run.size / 2
        return self.start + angle * self.radius

    def goes_along(self, normal):
        """Whether a plane that looks along ``normal`` goes along the run: square to the axis of a bend."""
        run = self.run
        return (run.axis.cross(normal).Length if run.bent else abs(run.ahead.dot(normal))) < PLACED_TOLERANCE

    def lay(self, point):
        """``point`` with the run laid out as a straight bar along Z: its place in the section, in the frame of the
        profile there, and the mm on the neutral axis from the origin of the run. In the first run, when it is straight,
        it is ``point`` local to the profile."""
        distance = self.distance_of(point)
        offset = self.frame_at(distance).inverse().multVec(point)
        return App.Vector(offset.x, offset.y, distance - self.origin)

    def place(self, laid):
        """The point that is at ``laid`` in the layout of the run (lay)."""
        return self.frame_at(self.origin + laid.z).multVec(App.Vector(laid.x, laid.y, 0))


@dataclass(frozen=True)
class Located:
    """A place on a bent piece: in ``stretch``, ``distance`` mm from end A of the piece on its neutral axis, and
    ``offset`` across, in the frame of the profile there (its Z is 0). ``carry(distance).multVec(offset)`` is the point.

    ``kind``: STRAIGHT_SIDE, BEND_SIDE, END or CURVED for a face; None for a point.
    """

    stretch: Stretch
    distance: float
    offset: App.Vector
    kind: str = None


@dataclass(frozen=True)
class LaidFace:
    """What is in a run of a face laid out with it (Stretch.lay), as much of a flat face as Drill Hole measures: its
    ``Vertexes`` and, for ``CenterOfMass``, the middle of their extents."""

    Vertexes: list
    CenterOfMass: App.Vector


class BentAxis:
    """The path of a bent piece from end A to end B, in the coordinates of the container of its profile (bent_axis).

    ``stretches``: its runs; ``length``: mm on the neutral axis; ``closed``: whether its ends meet at one joint;
    ``section``: the face it is swept from, in the frame of the profile; ``slack``: mm within which a point is on a run.
    """

    def __init__(self, stretches, section, closed):
        self.stretches, self.closed, self.section = stretches, closed, section
        self.length = stretches[-1].start + stretches[-1].length
        # With rounded coordinates a run is not quite square to the section carried to it: its corners are off by as much,
        # and so is a beveled end, which goes straight along the section.
        ahead, across = App.Vector(0, 0, 1), section.BoundBox.DiagonalLength
        kinks = [(run.frame.Rotation.multVec(ahead).cross(run.run.ahead).Length, run.length) for run in stretches]
        self.slack = min(HOLD_TOLERANCE + 2 * max(kink * (across + length) for kink, length in kinks), MAX_SLACK)

    def carry(self, distance):
        """The frame of the profile ``distance`` mm from end A on the neutral axis: its origin on the path, its Z ahead,
        toward end B. Past an end, the run there goes on, as OffsetA and OffsetB make it longer."""
        ends = (stretch for stretch in self.stretches if distance <= stretch.start + stretch.length)
        return next(ends, self.stretches[-1]).frame_at(distance)

    def locate(self, point):
        """The Located of ``point``: in the run whose section, carried along it, goes nearest to it."""
        return min(self._places(point), key=lambda place: place[0])[1]

    def locate_face(self, face, point=None):
        """The Located of ``face``, one of the piece or of what is cut from it, at the ``point`` of it; without one, in
        its middle. A face over several runs is told by the point."""
        if point is None:
            point = face.distToShape(Part.Vertex(face.CenterOfMass))[1][0][0]
        places = self._places(point)
        nearest = min(gap for gap, _ in places)
        places = [place for gap, place in places if gap <= nearest + NEAR_TOLERANCE]
        if not isinstance(face.Surface, Part.Plane):
            return _of_kind(places[0], CURVED)
        normal = face.Surface.Axis

        def across(place):
            return abs(place.stretch.run.ahead_at(self._amount(place)).dot(normal))

        # Where the ends of a loop meet, the end of one leg is along the other one.
        place = max(places, key=across)
        run = place.stretch.run
        if not run.bent:
            return _of_kind(place, STRAIGHT_SIDE if across(place) < PLACED_TOLERANCE else END)
        return _of_kind(place, BEND_SIDE if run.axis.cross(normal).Length < PLACED_TOLERANCE else END)

    def holds(self, stretch, point):
        """Whether ``point`` of the piece is in the run ``stretch``, its ends included, or past the end of the piece
        there, as far as a bevel, a miter or a trim may take it."""
        past = self._past(stretch, point)
        if past <= self.slack:
            return True
        # Past an end there may be another leg, in line with this one.
        return past < math.inf and past <= min(self._past(other, point) for other in self.stretches) + self.slack

    def _past(self, stretch, point):
        """How far (mm) past an end of the piece ``point`` is in the run ``stretch``: 0 in it, inf when not of it."""
        distance = stretch.distance_of(point)
        before, after = stretch.start - distance, distance - stretch.start - stretch.length
        if (before > self.slack and stretch is not self.stretches[0]) or (
            after > self.slack and stretch is not self.stretches[-1]
        ):
            return math.inf
        offset = stretch.frame_at(distance).inverse().multVec(point)
        off = self.section.distToShape(Part.Vertex(offset))[0]
        return max(before, after, 0) if off <= self.slack else math.inf

    def lay_face(self, stretch, face):
        """The LaidFace of what of ``face`` is in the run ``stretch``; None when it does not go along it."""
        laid = [stretch.lay(vertex.Point) for vertex in face.Vertexes if self.holds(stretch, vertex.Point)]
        first = stretch.start - stretch.origin
        for edge in face.Edges:
            # Two runs in line may be one face, with no vertex left where they meet.
            ends = [stretch.lay(vertex.Point) for vertex in edge.Vertexes]
            along = [end.z for end in ends]
            for z in (first, first + stretch.length):
                if min(along) < z - self.slack and max(along) > z + self.slack:
                    joint = App.Vector(ends[0].x, ends[0].y, z)
                    if edge.distToShape(Part.Vertex(stretch.place(joint)))[0] <= self.slack:
                        laid.append(joint)
        if not laid:
            return None
        low, high = (App.Vector(*(pick(values) for values in zip(*laid))) for pick in (min, max))
        if high.z - low.z <= self.slack:
            return None
        return LaidFace([Part.Vertex(point) for point in laid], (low + high) * 0.5)

    def runs_of(self, face):
        """The runs ``face`` goes along, that of its middle first."""
        middle = self.locate_face(face).stretch
        runs = sorted(self.stretches, key=lambda stretch: stretch is not middle)
        return [stretch for stretch in runs if self.lay_face(stretch, face) is not None]

    @staticmethod
    def _amount(place):
        return (place.distance - place.stretch.start) / place.stretch.radius

    def _places(self, point):
        """[(gap, Located)] of ``point`` in each run: how far (mm) it is from its section, or past its ends."""
        places = []
        for stretch in self.stretches:
            distance = stretch.distance_of(point)
            offset = stretch.frame_at(distance).inverse().multVec(point)
            past = max(stretch.start - distance, distance - stretch.start - stretch.length, 0)
            gap = math.hypot(past, self.section.distToShape(Part.Vertex(offset))[0])
            places.append((gap, Located(stretch, distance, offset)))
        return places


def _of_kind(place, kind):
    return Located(place.stretch, place.distance, place.offset, kind)


def bent_axis(profile):
    """The BentAxis of ``profile``, a Profile whose last recompute left it valid; None when it is straight.

    ValueError naming it when its path is gone or broken.
    """
    if not is_bent(profile):
        return None
    section, runs, closed = profile.Proxy.bent_parts(profile)
    area = sum(face.Area for face in section.Faces)
    centroid = sum((face.CenterOfMass * face.Area for face in section.Faces), App.Vector()) * (1 / area)
    frame, start, stretches = profile.Placement, 0, []
    for index, run in enumerate([run.placed(frame) for run in runs]):
        radius = run.radius_of(frame.multVec(centroid))
        before = profile.OffsetA if index == 0 else 0
        after = profile.OffsetB if index == len(runs) - 1 else 0
        first = run.carry_frame(frame, -before / radius)
        length = radius * run.size + before + after
        whole = run.extended(before, after, radius)
        gain = whole.cut_gain(section.transformed(first.toMatrix()), bend_k_factor(profile))
        stretches.append(Stretch(whole, first, start, length, radius, start + before, gain))
        frame, start = run.carry_frame(frame, run.size), start + length
    return BentAxis(stretches, section, closed)


def path_marks(profile):
    """What tells the path of the bent ``profile`` is still the same edges in the same order (same_path): its object,
    whether the profile is attached, and of each edge (name, place). The name is that of its line in the sketch, which
    stays when others come or go; "" without one, as of a wire, or while the sketch is copied. The place is in the object.
    """
    source, subs = profile.Target
    shape, home, marks = Part.getShape(source), source.Placement.inverse(), []
    for sub in subs:
        name = shape.getElementMappedName(sub).split(";")[0]
        points = [home.multVec(vertex.Point) for vertex in source.getSubObject(sub).Vertexes]
        place = [round(value, 3) for point in points for value in point]
        marks.append(("" if name.startswith("Edge") else name, place))
    return (source.Name, profile.MapMode == "Deactivated", len(marks)), marks


def same_path(a, b):
    """Whether two path_marks are of one path: its edges told by name, or by place when one of the two has none."""
    return a[0] == b[0] and all(
        name == other if name and other else place == there for (name, place), (other, there) in zip(a[1], b[1])
    )


def bent_path(piece, error=ValueError):
    """The BentAxis of the bent profile ``piece`` is made from; None when it is straight.

    ``error`` when the piece, or one under it, is in error: its shape is the one it had before; and for a Link to a bent
    piece, which has no face of its own to cut.
    """
    if piece.getLinkedObject(True) != piece:
        refuse_bent(piece, error)
    profile = get_profile_from_trimmedbody(piece)
    if not is_bent(profile):
        return None
    broken = next((under for under in piece_stack(piece) if not under.isValid()), None)
    if broken is not None:
        raise error(translate("MaxProFrame", "{} is in error.").format(broken.Label))
    try:
        return bent_axis(profile)
    except ValueError as problem:
        raise error(str(problem)) from problem


def not_a_side(piece, face_name, curved):
    """Why no hole or cutout goes on the face ``face_name`` of the bent ``piece``, a curved one or one across it."""
    if curved:
        text = translate(
            "MaxProFrame",
            "The face {} of {} is curved: on a bent piece, holes and cutouts go on the flat sides only.",
        )
    else:
        text = translate(
            "MaxProFrame",
            "The face {} of {} goes across the bent piece, as its ends do: holes and cutouts go on the flat sides only.",
        )
    return text.format(face_name, piece.Label)


def bent_side(path, face):
    """Whether ``face``, of a piece bent along ``path``, is a flat side of it: no curved face and no end."""
    return path.locate_face(face).kind not in (CURVED, END)


def bent_face_problem(path, piece, face_name):
    """Why no hole or cutout goes on the face ``face_name`` of ``piece``, bent along ``path`` (bent_path); None on a
    flat side."""
    kind = path.locate_face(piece.Shape.getElement(face_name)).kind
    return not_a_side(piece, face_name, kind == CURVED) if kind in (CURVED, END) else None
