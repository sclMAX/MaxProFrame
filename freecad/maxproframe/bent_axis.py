"""Where things are on a bent profile: its two ends, each one as an end of a straight bar along its last run, and the
places along it, by their distance from end A on the neutral axis."""

import itertools
import math
from dataclasses import dataclass

import FreeCAD as App
import Part

from freecad.maxproframe.profile_chain import Run, is_bent, parallel

# What a face of a bent piece is (Located.kind): the flat side of a straight run, that of a bend (square to its axis),
# a flat face that cuts the path (an end, square, beveled or trimmed), or a curved one.
STRAIGHT_SIDE, BEND_SIDE, END, CURVED = "straight side", "bend side", "end", "curved"
# Sine of the angle below which a flat face goes along a run.
ALONG_TOLERANCE = 1e-6
# Two runs are as near to a point when their distances to it (mm) differ by less.
NEAR_TOLERANCE = 1e-6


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
    """

    run: Run
    frame: App.Placement
    start: float
    length: float
    radius: float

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


class BentAxis:
    """The path of a bent piece from end A to end B, in the coordinates of the container of its profile (bent_axis).

    ``stretches``: its runs; ``length``: mm on the neutral axis; ``closed``: whether its ends meet at one joint.
    """

    def __init__(self, stretches, section, closed):
        self.stretches, self.closed, self._section = stretches, closed, section
        self.length = stretches[-1].start + stretches[-1].length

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
            return _of_kind(place, STRAIGHT_SIDE if across(place) < ALONG_TOLERANCE else END)
        return _of_kind(place, BEND_SIDE if run.axis.cross(normal).Length < ALONG_TOLERANCE else END)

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
            gap = math.hypot(past, self._section.distToShape(Part.Vertex(offset))[0])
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
        stretches.append(Stretch(run.extended(before, after, radius), first, start, length, radius))
        frame, start = run.carry_frame(frame, run.size), start + length
    return BentAxis(stretches, section, closed)
