"""The two ends of a bent profile, for what is cut there: each one as an end of a straight bar along its last run."""

import itertools
from dataclasses import dataclass

import FreeCAD as App

from freecad.maxproframe.profile_chain import parallel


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
