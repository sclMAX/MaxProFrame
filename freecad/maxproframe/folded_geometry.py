"""Folded bar of a chain: the unfolded bar bent back into the frame, with the real bend radius.

The folded bar is rebuilt from the unfolded bar (``unfolded_geometry.unfold``), so both always hold the same cuts.
At each folded corner the bend strip (the outer wall in the bend zone) is replaced by its section at the start of the
bend revolved by the bend angle around the bend center, r + t inside the outer face: the outer corners are round and
the outside of the frame keeps its size; with the tangent hinge the strip reaches up to the hinge height h, so the
rounded section edges and the side wall band below h bend with the outer wall (odd/tasks/tangent-hinge.md, S5). The
rest of the bar is split at the notch flanks into its segments, and each
one goes back where its profile was drawn, so its cuts (miters, cutouts, holes) stay there and the key tab of a
segment fills the socket of the next one. At a stepped corner the inner wall band is split inside the gap the band
leaves between both segments instead, so the band that covers the overlap goes with its own segment, flipped or not;
with fingers that split follows each finger level along w (odd/tasks/joint-tabs.md, L7).
See odd/tasks/folded-miter.md, section "T4 design", and odd/tasks/stepped-corners.md (L8).
"""

import math

import FreeCAD as App
import Part

from freecad.maxproframe.profile_pattern import placed
from freecad.maxproframe.unfolded_geometry import _polygon, _prism, _prism_between, refine, unfold

X_AXIS = App.Vector(1, 0, 0)
Z_AXIS = App.Vector(0, 0, 1)
# How far the section of a strip is taken on each side of the start of its bend before slicing it (mm).
SECTION_MARGIN = 1.0


def _in_frame(corner, face, reach):
    """``face`` of the (u, v) plane of ``corner``, extruded through ``reach`` along w, on the bar."""
    return placed(_prism(face, reach), corner.frame)


def _hinge(corner, thickness):
    """The top of the bend strip of ``corner``: its hinge height h (``UnfoldedCorner.hinge_height``), at least the
    wall ``thickness`` (the inside of the bent wall, v = t, without the tangent hinge)."""
    return max(thickness, corner.hinge_height)


def _strip(corner, thickness, reach):
    """The bend strip of ``corner``: u in [0, BA] up to the hinge height (v <= h)."""
    ba, top = corner.bend_allowance, _hinge(corner, thickness)
    return _in_frame(corner, _polygon([(0, -reach), (ba, -reach), (ba, top), (0, top)]), reach)


def _strip_section(bar, corner, thickness, reach):
    """Section of the bar at the start of the bend of ``corner`` (u = 0), through its strip (v <= h), on the bar."""
    m, top = SECTION_MARGIN, _hinge(corner, thickness)
    near = bar.common(_in_frame(corner, _polygon([(-m, -reach), (m, -reach), (m, top), (-m, top)]), reach))
    return Part.makeFace(near.slice(X_AXIS, corner.start), "Part::FaceMakerBullseye")


def _after(corner, thickness, far, reach):
    """What the segment after ``corner`` owns of the bar near it: behind its nominal flank, from the bend start on.

    The flank half plane alone would reach back past the start of the bend (u < 0) when the bend allowance is shorter
    than the outside setback (wide angles), taking the outer wall of the segment before; u >= 0 keeps it there.
    At a stepped corner the segment after owns the stepped band from ``step_split`` on, whichever segment's band
    reaches past the flanks there. With fingers (``finger_split``) it owns, in each finger level along w (the outermost
    ones on past the tube), the band from that level's split on: the levels covered by either segment.
    """
    h = math.radians(corner.bend_angle) / 2
    ba, r, t = corner.bend_allowance, corner.inside_radius, thickness

    def flank(v):
        return ba + (v - r - t) * math.tan(h)

    low, high = -reach, reach
    far = max(far, flank(high)) + reach
    split, fingers = corner.step_split, corner.finger_split
    levels = ()
    if fingers is not None:
        band, levels = fingers
        far = max([far] + [middle + reach for _, _, middle in levels])
        high = band
    elif split is not None:
        band, middle = split
        far = max(far, middle + reach)
        high = band
    behind = _polygon([(flank(low), low), (far, low), (far, high), (flank(high), high)])
    started = _polygon([(0, low), (far, low), (far, high), (0, high)])
    owned = behind.common(started)
    if split is not None:
        owned = owned.fuse(_polygon([(middle, band), (far, band), (far, reach), (middle, reach)])).removeSplitter()
        owned = owned.Faces[0] if len(owned.Faces) == 1 else owned
    if not levels:
        return _in_frame(corner, owned, reach)
    solids = [_prism(owned, reach)]
    for index, (start, end, middle) in enumerate(levels):
        start = -reach if index == 0 else start
        end = reach if index == len(levels) - 1 else end
        face = _polygon([(middle, band), (far, band), (far, reach), (middle, reach)])
        solids.append(_prism_between(face, start, end))
    owned = solids[0].fuse(solids[1:]).removeSplitter()
    return placed(owned.Solids[0] if len(owned.Solids) == 1 else owned, corner.frame)


def fold_bar(chain, unfolded):
    """The folded solid of ``chain`` from its unfolded bar ``unfolded``, in global coordinates (where it was drawn).

    Returns one solid; a boolean that yields more than one gives the shape as it is.
    """
    if unfolded.folds:
        from freecad.maxproframe.folded_bent import fold_bent

        return fold_bent(chain, unfolded)
    first = chain.segments[0]
    thickness = first.thickness
    reach = first.width + first.height
    bar = unfolded.shape
    back = [placement.inverse() for placement in unfolded.placements]

    strips, revolved = [], []
    for index, corner in enumerate(unfolded.corners):
        strips.append(_strip(corner, thickness, reach))
        section = placed(_strip_section(bar, corner, thickness, reach), back[index])
        center = back[index].multVec(corner.frame.multVec(App.Vector(0, corner.inside_radius + thickness, 0)))
        axis = back[index].Rotation.multVec(corner.frame.Rotation.multVec(Z_AXIS))
        revolved.append(section.revolve(center, axis, corner.bend_angle))

    rest = bar.cut(strips) if strips else bar
    far = unfolded.length + reach
    owned = [_after(corner, thickness, far, reach) for corner in unfolded.corners]
    pieces = []
    for index, placement in enumerate(back):
        piece = rest
        if index > 0:
            piece = piece.common(owned[index - 1])
        if index < len(owned):
            piece = piece.cut(owned[index])
        pieces.append(placed(piece, placement))

    folded = pieces[0].fuse(pieces[1:] + revolved) if len(pieces) + len(revolved) > 1 else pieces[0]
    folded = refine(folded)
    if len(folded.Solids) == 1:
        return folded.Solids[0]
    return folded


def fold(chain, corners):
    """The folded solid of ``chain`` bent with ``corners``: one ``CornerSettings`` or one per corner (``unfold``).

    Raises UnfoldError when the chain cannot unfold with these settings.
    """
    return fold_bar(chain, unfold(chain, corners))
