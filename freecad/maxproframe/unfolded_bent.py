"""The straight bar of a bent piece that is in no Folded Bar (odd/tasks/bend-k-factor.md, S5 and S6), and the cuts on
the bends of those that are in one (``laid_tools``; folded-bent.md, S11).

The piece with its bevels and trims, without holes, is laid out as the bent pieces of a folded bar are
(``folded_bent.unfold_bent``). Then each hole and cutout is cut in the straight bar with the tool it cuts the piece
with, moved rigidly (``lay_out``): it keeps the shape and size it is drawn with, its center as far along the neutral
axis (at the same part of a bend that its K-factor makes longer or shorter) and in the same place of the section. What
has no one place on the bar is refused.
"""

from dataclasses import replace

import FreeCAD as App
import Part

from freecad.maxproframe._utils import is_extrudedcutout, piece_stack
from freecad.maxproframe.bent_axis import bent_path
from freecad.maxproframe.drill_hole import _builds_on
from freecad.maxproframe.extruded_cutout import (
    IDLE_VOLUME,
    _bent_cut,
    cut_face,
    cut_tools,
    pattern_offsets,
    pattern_sides,
)
from freecad.maxproframe.ff_tools import translate
from freecad.maxproframe.folded_bent import bent_segment, unfold_bent
from freecad.maxproframe.folded_chain import Chain, base_profile
from freecad.maxproframe.profile import VOLUME_TOLERANCE
from freecad.maxproframe.profile_pattern import container_placement, newest_piece, placed
from freecad.maxproframe.unfolded_geometry import UnfoldError, sound_solid

# How far (relative to the piece) what a cut takes off may be from what its tools take off: the rounding of a boolean.
SAME_CUT = 1e-7


def lay_out(stretch, distance, start):
    """The placement that moves a cut of a bent piece onto its straight bar: rigidly, from the frame of the profile
    ``distance`` mm along the neutral axis, in the run ``stretch`` (bent_axis.Stretch), to that at the same part
    of the run on the bar. ``start``: the frame of the profile where the run starts, on the bar."""
    along = (distance - stretch.start) * (1 + stretch.gain / stretch.length)
    ahead = App.Placement(App.Vector(0, 0, along), App.Rotation())
    return start.multiply(ahead).multiply(stretch.frame_at(distance).inverse())


class _Unwritten:
    """A drill hole to be read: what its proxy writes on it stays here."""

    def __init__(self, obj):
        self._obj = obj

    def __getattr__(self, name):
        return getattr(self._obj, name)


def _cuts(cut, path):
    """[(center, normal, tool)] of the drill hole or cutout ``cut`` of a piece bent along ``path``, one for each hole or
    region that cuts, as its recompute makes them: its middle, the way its face looks and its solid."""
    shape = cut.baseObject[0].Shape
    cut_type, depth = cut.CutType, cut.ExtrusionLength.Value
    if hasattr(cut, "ReferenceVertex"):
        normal, centers, through = cut.Proxy.bent_centers(_Unwritten(cut), path)
        regions = [Part.Face(Part.Wire(Part.makeCircle(cut.Diameter.Value / 2, it, normal))) for it in centers]
    else:
        face = cut_face(cut)[1]
        normal = face.normalAt(0, 0)
        regions, through = _bent_cut(cut, path, face, pattern_offsets(pattern_sides(cut))) or ([], 0)
    if cut_type == "Through All":
        cut_type, depth = "Distance", through
    centers = [region.CenterOfMass for region in regions]
    tools = [cut_tools(shape, [it], -normal, cut_type, depth, center) for it, center in zip(regions, centers)]
    return [(center, normal, tool) for center, tool in zip(centers, tools) if tool is not None]


def _stretch_under(path, center, normal):
    """The run of ``path`` a cut with its ``center`` on a flat side that looks along ``normal`` is in; None when that
    side does not go along the piece there."""
    runs = [run for run in path.stretches if path.holds(run, center)]
    return next((run for run in (*runs, path.locate(center).stretch) if run.goes_along(normal)), None)


def _in_one_place(segment, legs, index, tool):
    """Whether what ``tool``, a cut with its center in the leg ``index`` of ``segment``, takes off ``legs``, their
    solids, is together along the piece: in that leg, and in others only from the joint where it leaves the one before.
    """
    slack = segment.path.slack
    outline = Part.Face(segment.path.section.Faces[0].OuterWire)
    for way, others in ((-1, range(index - 1, -1, -1)), (1, range(index + 1, len(legs)))):
        reached = True
        for other in others:
            taken = []
            if tool.BoundBox.intersect(legs[other].BoundBox):
                taken = [solid for solid in tool.common(legs[other]).Solids if solid.Volume > IDLE_VOLUME]
            joint = placed(outline, segment.legs[other].frames[way < 0])
            if taken and not (reached and all(solid.distToShape(joint)[0] <= slack for solid in taken)):
                return False
            reached = bool(taken)
    return True


def _out_of_date(piece):
    return UnfoldError(
        translate("MaxProFrame", "{} is not up to date: recompute it, and check its sketch and values.").format(
            piece.Label
        )
    )


def laid_tools(segment, legs, cut, start):
    """The solids of ``cut``, a hole or cutout of the piece of ``segment``, on the straight bar. ``legs``: the solids of
    its legs; ``start``: the frame of the profile at end A, on the bar. UnfoldError when it has no one place there."""
    path, back, laid = segment.path, container_placement(segment.profile), []
    cuts = _cuts(cut, path)
    whole, solids = cut.baseObject[0].Shape, [solid for *_, tool in cuts for solid in tool.Solids]
    taken = whole.Volume - (whole.cut(Part.Compound(solids)) if solids else whole).Volume
    if abs(whole.Volume - cut.Shape.Volume - taken) > SAME_CUT * whole.Volume:
        raise _out_of_date(cut)
    for center, normal, tool in cuts:
        stretch = _stretch_under(path, center, normal)
        if stretch is None:
            raise UnfoldError(
                translate(
                    "MaxProFrame",
                    "{} is on a side of {} that does not follow its bend there: it has no place on its straight bar.",
                ).format(cut.Label, segment.profile.Label)
            )
        index = next(at for at, leg in enumerate(segment.legs) if stretch in leg.stretches)
        if not _in_one_place(segment, legs, index, placed(tool, back)):
            raise UnfoldError(
                translate(
                    "MaxProFrame",
                    "{} cuts {} in places that are apart along it: they have no one place on its straight bar. Use a "
                    "cut for each.",
                ).format(cut.Label, segment.profile.Label)
            )
        before = stretch.start + sum(it.gain for it in path.stretches if it.start < stretch.start)
        begin = start.multiply(App.Placement(App.Vector(0, 0, before), App.Rotation()))
        laid += placed(tool, lay_out(stretch, stretch.distance_of(center), begin)).Solids
    return laid


def unfold_piece(piece):
    """The UnfoldedBar of the bent profile ``piece`` is made from, with its newest trims, cutouts and holes: its solid
    from X = 0 along +X, end A first. UnfoldError saying why when it is straight, in error, or a cut has no place there.
    """
    profile = base_profile(piece)
    newest = newest_piece(profile)
    stack = list(piece_stack(newest))[::-1]
    if piece not in stack or newest == profile and any(_builds_on(it, profile) for it in profile.InList):
        raise UnfoldError(
            translate(
                "MaxProFrame", "{} has cuts that are not made one on another: its straight bar would lack some of them."
            ).format(profile.Label)
        )
    path = bent_path(newest, UnfoldError)
    if path is None:
        raise UnfoldError(translate("MaxProFrame", "{} is not bent any more.").format(profile.Label))
    for it in stack:
        if it.Shape.isNull():
            raise _out_of_date(it)
    # Trims go under the holes and cutouts of a bent piece: no trim takes one with them.
    cuts = [it for it in stack if is_extrudedcutout(it)]
    uncut = next(it for it in stack[::-1] if it not in cuts)
    container = container_placement(profile)
    ends = [container.multVec(path.carry(distance).Base) for distance in (0, path.length)]
    segment = replace(bent_segment(profile, path, ends, False), tip=uncut)
    flat = unfold_bent(Chain([segment], [], False), [])
    bar = flat.shape
    # A bend takes as much of the tube as its length on the neutral axis, and what its K-factor adds.
    volume = uncut.Shape.Volume
    volume += sum(face.Area for face in path.section.Faces) * sum(it.gain for it in path.stretches)
    whole = abs(bar.Volume - volume) <= VOLUME_TOLERANCE * volume
    if whole and cuts:
        start = flat.placements[0].multiply(container).multiply(path.stretches[0].frame)
        legs = [segment.plain(index) for index in range(len(segment.legs))]
        solids = [solid for cut in cuts for solid in laid_tools(segment, legs, cut, start)]
        bar = bar.cut(Part.Compound(solids)) if solids else bar
    bar = sound_solid(bar.Solids[0]) if whole and len(bar.Solids) == 1 else None
    if bar is None:
        raise UnfoldError(
            translate("MaxProFrame", "{} does not unfold into one valid solid: check its cuts.").format(profile.Label)
        )
    return replace(flat, shape=bar)
