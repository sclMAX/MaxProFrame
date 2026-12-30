"""Bent pieces in a folded bar: a Profile over an arc or a tangent chain, folded at its straight ends.

The straight end runs of a bent piece fold as straight tubes do: a chain with bent pieces is split at their bends into
straight sub-chains, which hold every corner and go through ``unfold`` and ``fold_bar``, and the legs of the bent
pieces between them. Folded, those legs stay where they are; unfolded, a straight one moves rigidly onto the axis of
the bar and a bend is its section along its length on the neutral axis, with the K-factor of its piece. A hole or
cutout that touches a bend is cut whole at the end: where the piece has it and, unfolded, as ``unfolded_bent`` lays it
out. A closed frame is the same: its ends at the open corner are free ends, never with a Stepped joint. See
odd/tasks/folded-bent.md.
"""

from dataclasses import dataclass, replace
from functools import cached_property

import FreeCAD as App
import Part

from freecad.maxproframe._utils import is_extrudedcutout, piece_stack
from freecad.maxproframe.ff_tools import translate
from freecad.maxproframe.folded_chain import Chain, Segment
from freecad.maxproframe.folded_geometry import fold_bar
from freecad.maxproframe.profile_chain import parallel
from freecad.maxproframe.profile_pattern import container_placement, global_shape, newest_piece, placed
from freecad.maxproframe.unfolded_geometry import (
    STEPPED,
    VOLUME_TOLERANCE,
    X_AXIS,
    UnfoldedBar,
    UnfoldError,
    _box,
    _per_corner,
    check_settings,
    refine,
    unfold,
)

# How far (relative) the volume of the joined parts may be from the sum of theirs: FreeCAD measures that of an unfolded
# corner of a large radius some 2e-6 off.
SAME_VOLUME = 1e-5


@dataclass(frozen=True)
class Leg:
    """A bend of a bent piece, or a straight run of it (its edges in line are one), in the sense of the chain.

    ``frames``: those of the profile where the chain enters and leaves it, ``ways``: the unit directions of the chain
    there, global; ``length``: mm it takes of the straight bar, on the neutral axis and with its K-factor, OffsetA and
    OffsetB included; ``stretches``: those of its path.
    """

    stretches: list
    frames: tuple
    ways: tuple
    length: float

    @property
    def bent(self):
        return self.stretches[0].run.bent


class RunPiece:
    """The straight end run of a bent piece that folds, read by ``unfold`` and ``fold_bar`` as a profile or, ``cut``, as
    its tip: its attributes are those of the profile, its shape is that of the run."""

    def __init__(self, segment, end, cut):
        self._segment, self._end, self._cut = segment, end, cut
        self.Label, self.Placement = segment.profile.Label, segment.legs[end].frames[end]

    def __getattr__(self, name):
        return getattr(self._segment.profile, name)

    def getGlobalPlacement(self):
        return self.Placement

    @property
    def Shape(self):
        plain = self._segment.plain(self._end)
        return self._segment.cut(plain) if self._cut else plain

    @property
    def cut_from_bend(self):
        """mm of the run, from its bend, that the cuts on the bends of the piece take on the straight bar."""
        segment, length = self._segment, self._segment.legs[self._end].length
        if (self._end == 0) != segment.turned:  # The run at end A of the piece.
            return max((length - _box(solid).ZMin for solid in segment.laid), default=0)
        start = sum(leg.length for leg in segment.legs) - length
        return max((_box(solid).ZMax - start for solid in segment.laid), default=0)


class UncutAtFold:
    """The tip of a straight piece without what its trims take off at the fold (``cut_at_fold``), read by ``unfold``."""

    def __init__(self, segment):
        self._segment = segment

    def __getattr__(self, name):
        return getattr(self._segment.tip, name)

    @cached_property
    def Shape(self):
        whole = global_shape(self._segment.tip).fuse(self._segment.cut_at_fold)
        return placed(whole, container_placement(self._segment.tip).inverse())


@dataclass
class BentSegment(Segment):
    """The segment of a bent piece. Its direction and axes are those where the chain enters it, its length is that of
    its path on the neutral axis; ``first`` and ``last`` are its straight end runs, 0 mm long where it ends in a bend.
    """

    path: object = None
    legs: list = None

    @property
    def turned(self):
        """Whether the chain enters the piece by its end B."""
        return self.legs[0].stretches[0] is not self.path.stretches[0]

    @cached_property
    def first(self):
        return self._end_run(0)

    @cached_property
    def last(self):
        return self._end_run(-1)

    @cached_property
    def _removed(self):
        """(what the trims, but at the fold of a frame of two pieces (``cut_at_fold``), and the holes and cutouts that
        touch no bend, take off the profile, None without them;
        [(hole or cutout that touches a bend, what it takes off)]), global."""
        if self.tip is self.profile:
            return None, []
        removed, on_bends = global_shape(self.profile).cut(global_shape(self.tip)), []
        removed = _without(removed, self.cut_at_fold)
        bends = Part.Compound([self.plain(index) for index, leg in enumerate(self.legs) if leg.bent])
        if removed.common(bends).Volume > VOLUME_TOLERANCE:
            for cut in filter(is_extrudedcutout, piece_stack(self.tip)):
                taken = global_shape(cut.baseObject[0]).cut(global_shape(cut))
                if taken.common(bends).Volume > VOLUME_TOLERANCE:
                    on_bends.append((cut, taken))
            removed = _without(removed, [taken for _, taken in on_bends])
        return removed if removed.Solids else None, on_bends

    @property
    def on_bends(self):
        """What the holes and cutouts that touch a bend take off the piece, global."""
        return [taken for _, taken in self._removed[1]]

    @cached_property
    def laid(self):
        """The solids that cut the holes and cutouts that touch a bend in the straight bar of the piece, from its end A
        at the origin along Z. UnfoldError when one has no place there."""
        from freecad.maxproframe.unfolded_bent import laid_tools

        cuts = [cut for cut, _ in self._removed[1]]
        legs = [self.plain(index) for index in range(len(self.legs))] if cuts else []
        return [solid for cut in cuts for solid in laid_tools(self, legs, cut, App.Placement())]

    def cut(self, plain):
        """The shape ``plain`` of a straight run with its trims, holes and cutouts, but those that touch a bend."""
        removed = self._removed[0]
        return plain if removed is None else plain.cut(removed)

    def plain(self, index):
        """The leg ``index`` as its section makes it, global."""
        runs = [it.run.sweep(placed(self.path.section, it.frame)) for it in self.legs[index].stretches]
        return placed(runs[0].fuse(runs[1:]) if len(runs) > 1 else runs[0], container_placement(self.profile))

    def leg_shape(self, index):
        """What of the piece is in the leg ``index``, global, without the holes and cutouts that touch a bend."""
        leg = self.legs[index]
        if leg.bent:
            return self.plain(index)
        if index not in (0, len(self.legs) - 1) or self.path.closed:
            return self.cut(self.plain(index))
        # At a free end the bevels of the profile and what a trim adds count too: what of the tip is past the joint.
        joint = placed(Part.Face(self.path.section.Faces[0].OuterWire), leg.frames[1 if index == 0 else 0])
        back = container_placement(self.profile).inverse()

        def holds(vertex):
            point = back.multVec(vertex.Point)
            return any(self.path.holds(stretch, point) for stretch in leg.stretches)

        tip = global_shape(self.tip)
        tip = refine(tip.fuse(self.on_bends)) if self.on_bends else tip
        solids = tip.generalFuse([joint])[0].Solids
        solids = [solid for solid in solids if all(map(holds, solid.Vertexes))]
        return solids[0] if len(solids) == 1 else Part.makeCompound(solids)

    def _end_run(self, end):
        leg = self.legs[end]
        frame, way = leg.frames[end], leg.ways[end]
        start, stop = self.start, self.end
        if end == 0:
            stop = start if leg.bent else start + way * (leg.frames[1].Base - start).dot(way)
        else:
            start = stop if leg.bent else stop - way * (stop - leg.frames[0].Base).dot(way)
        profile = RunPiece(self, end, False)
        return Segment(
            profile=profile,
            tip=profile if self.tip is self.profile else RunPiece(self, end, True),
            start=start,
            end=stop,
            direction=way,
            length=(stop - start).Length,
            x_axis=frame.Rotation.multVec(App.Vector(1, 0, 0)),
            y_axis=frame.Rotation.multVec(App.Vector(0, 1, 0)),
            width=self.width,
            height=self.height,
            thickness=self.thickness,
            to_bend=True,
        )


def path_points(profile, path):
    """(end A, end B) of the ``path`` (bent_axis) of ``profile``, global, without OffsetA and OffsetB: as those of a
    straight tube, they only make a free end of the bar longer."""
    container = container_placement(profile)
    first, last = path.stretches[0], path.stretches[-1]
    size = (path.length - float(profile.OffsetB) - last.start) / last.radius
    ends = first.run.point(first.run.start, float(profile.OffsetA) / first.radius), last.run.point(last.run.start, size)
    return tuple(container.multVec(end) for end in ends)


def bent_segment(profile, path, points, turned):
    """The BentSegment of ``profile``, bent along ``path`` (bent_axis) between ``points`` (path_points); ``turned``: the
    chain enters it by its end B."""
    container, groups = container_placement(profile), []
    for stretch in path.stretches:
        before = groups[-1][-1].run if groups else None
        if before and not before.bent and not stretch.run.bent and parallel(before.ahead, stretch.run.ahead):
            groups[-1].append(stretch)
        else:
            groups.append([stretch])
    order, legs = -1 if turned else 1, []
    for group in groups[::order]:
        last = group[-1]
        frames = [container.multiply(it) for it in (group[0].frame, last.frame_at(last.start + last.length))]
        ways = [container.Rotation.multVec(it) * order for it in (group[0].run.ahead, last.run.ahead_at(last.run.size))]
        legs.append(Leg(group, frames[::order], ways[::order], sum(it.length + it.gain for it in group)))
    rotation = legs[0].frames[0].Rotation
    return BentSegment(
        profile=profile,
        tip=newest_piece(profile),
        start=points[turned],
        end=points[not turned],
        direction=legs[0].ways[0],
        length=path.length - float(profile.OffsetA) - float(profile.OffsetB),
        x_axis=rotation.multVec(App.Vector(1, 0, 0)),
        y_axis=rotation.multVec(App.Vector(0, 1, 0)),
        width=float(profile.ProfileWidth),
        height=float(profile.ProfileHeight),
        thickness=float(profile.Thickness),
        path=path,
        legs=legs,
    )


def is_bent_chain(chain):
    return any(isinstance(segment, BentSegment) for segment in chain.segments)


def chain_ways(chain):
    """The unit directions of the path of ``chain`` from its start, global: of each straight and, of each bend, where
    it starts, across it and where it ends."""
    ways = []
    for segment in chain.segments:
        if not isinstance(segment, BentSegment):
            ways.append(segment.direction)
            continue
        for leg in segment.legs:
            start, end = (frame.Base for frame in leg.frames)
            ways += [leg.ways[0], (end - start).normalize(), leg.ways[1]]
    return ways


def _parts(chain):
    """What ``chain`` is made of, in order: straight sub-chains (Chain), which hold its corners, and the legs of its
    bent pieces that are in none, each as (its BentSegment, index of the leg)."""
    parts, run, corners = [], [], iter(chain.corners)

    def close():
        inside = [replace(next(corners), before=index, after=index + 1) for index in range(len(run) - 1)]
        parts.append(Chain(list(run), inside, False))
        run.clear()

    for index, segment in enumerate(chain.segments):
        if not isinstance(segment, BentSegment):
            run.append(replace(segment, tip=UncutAtFold(segment)) if segment.cut_at_fold else segment)
            continue
        legs = [(segment, leg) for leg in range(len(segment.legs))]
        if index > 0:
            run.append(segment.first)
            close()
            legs = legs[1:]
        if index < len(chain.segments) - 1:
            run.append(segment.last)
            legs = legs[:-1]
        parts.extend(legs)
    if run:
        close()
    return parts


def _refine_flat(shape):
    """``refine`` of an unfolded bar, but for the rounded edges of the tube where its parts meet: OCC never ends merging
    some of them, where two bent pieces have their sections turned from one another."""
    unify = Part.ShapeUpgrade.UnifySameDomain(shape, False, True, False)
    unify.keepShapes([edge for edge in shape.Edges if not isinstance(edge.Curve, Part.Line)])
    unify.build()
    return unify.shape()


def _without(shape, solids):
    """``shape`` less ``solids``, one solid when it is."""
    if not solids:
        return shape
    shape = shape.cut(solids)
    return shape.Solids[0] if len(shape.Solids) == 1 else shape


def _joined(chain, shapes, merge):
    """The solid of ``shapes``, which meet end to end, its faces merged by ``merge``. UnfoldError when some of them go
    through each other."""
    joined = merge(shapes[0].fuse(shapes[1:]) if len(shapes) > 1 else shapes[0])
    volume = sum(shape.Volume for shape in shapes)
    if chain.closed:
        # Its ends may overlap at the open corner, as those of straight tubes without an End Miter there.
        volume -= shapes[0].common(shapes[-1]).Volume
    if abs(joined.Volume - volume) > SAME_VOLUME * volume:
        bent = [segment.profile.Label for segment in chain.segments if isinstance(segment, BentSegment)]
        raise UnfoldError(
            translate("MaxProFrame", "The bar goes through itself with the bends of {}.").format(", ".join(bent))
        )
    return joined.Solids[0] if len(joined.Solids) == 1 else joined


def _refuse_stepped(chain, open_corner):
    """UnfoldError when the ``open_corner`` (``unfold``) of the closed ``chain`` is Stepped."""
    if chain.closed and open_corner is not None and str(open_corner.joint) == STEPPED:
        raise UnfoldError(
            translate(
                "MaxProFrame", "{} is bent: the open corner of its frame cannot be Stepped, set its Joint to Miter."
            ).format(next(it.profile.Label for it in chain.segments if isinstance(it, BentSegment)))
        )


def check_bent(chain, corners, open_corner=None):
    """``check_settings`` of a ``chain`` with bent pieces."""
    _refuse_stepped(chain, open_corner)
    corners = iter(_per_corner(chain, corners))
    for part in _parts(chain):
        if isinstance(part, Chain):
            check_settings(part, [next(corners) for _ in part.corners])


def unfold_bent(chain, corners, open_corner=None):
    """``unfold`` of a ``chain`` with bent pieces: the UnfoldedBar of each straight sub-chain is in its ``folds``, and
    its one placement is that of the start of the chain."""
    _refuse_stepped(chain, open_corner)
    corners = iter(_per_corner(chain, corners))
    first = chain.segments[0]
    rotation = App.Rotation(first.direction, first.x_axis, first.y_axis, "XYZ").inverted()
    # Where a drawn point goes on the bar: rigid until the next bend or corner.
    begin = lay = App.Placement(rotation.multVec(first.start) * -1, rotation)
    shapes, folds, laid = [], [], {}
    for part in _parts(chain):
        if isinstance(part, Chain):
            flat = unfold(part, [next(corners) for _ in part.corners])
            folds.append(flat)
            move = lay.multiply(flat.placements[0].inverse())
            shapes.append(placed(flat.shape, move))
            lay = move.multiply(flat.placements[-1])
            continue
        segment, index = part
        leg = segment.legs[index]
        if not leg.bent:
            shapes.append(placed(segment.leg_shape(index), lay))
            continue
        enter = lay.multiply(leg.frames[0])
        # The piece is straight on the bar: every bend of it gives the same place for its end A, and so for its cuts.
        # That end is ahead when the chain enters the piece by the other one.
        legs, way = (segment.legs[index:], X_AXIS) if segment.turned else (segment.legs[:index], X_AXIS * -1)
        start = App.Placement(enter.Base + way * sum(it.length for it in legs), enter.Rotation)
        laid[segment.profile.Name] = [placed(solid, start) for solid in segment.laid]
        along = X_AXIS * leg.length
        shapes.append(placed(segment.path.section, enter).extrude(along))
        lay = App.Placement(enter.Base + along, enter.Rotation).multiply(leg.frames[1].inverse())
    x_min, x_max = _box(shapes[0]).XMin, _box(shapes[-1]).XMax
    bar = _without(_joined(chain, shapes, _refine_flat), sum(laid.values(), []))
    shift = App.Vector(-x_min, 0, 0)
    bar.translate(shift)
    return UnfoldedBar(bar, x_max - x_min, [], [App.Placement(shift, App.Rotation()).multiply(begin)], folds)


def fold_bent(chain, unfolded):
    """``fold_bar`` of a ``chain`` with bent pieces from its ``unfold_bent``."""
    folds = iter(unfolded.folds)
    shapes = []
    for part in _parts(chain):
        if isinstance(part, Chain):
            shapes.append(fold_bar(part, next(folds)))
        else:
            segment, index = part
            shapes.append(segment.leg_shape(index))
    on_bends = [taken for it in chain.segments if isinstance(it, BentSegment) for taken in it.on_bends]
    return _without(_joined(chain, shapes, refine), on_bends)
