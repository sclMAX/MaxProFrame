"""Unfolded bar of a folded chain (odd/tasks/folded-miter.md, T3: S1 S3 S5 S6 S8 S9 S14 S15 S16 S17 S20).

The chain unbends into one straight solid along X: each folded corner keeps its outer wall whole through the bend
zone and gets a V notch (with its key and relief) in the other walls; the developed length follows the settings of
each corner (odd/tasks/folded-corners.md, T2: S6 outer radius, S7 thickness from the profile, S8 automatic K-factor
of DIN 6935); the cuts made on the segments (miters, holes) move with them. A corner with the ``Stepped`` joint cuts
its inner wall band with tube cross-sections instead of the V (odd/tasks/stepped-corners.md, T1: S2 S3 S5); so does
the open corner of a closed frame at both ends of the bar, on its inner and outer wall bands (T2: S4 S5).
"""

import math
import unittest
from dataclasses import replace
from types import SimpleNamespace

import FreeCAD as App
import Part
from test_end_miter_geometry import polar
from test_folded_chain import RECTANGLE, ChainFixture

from freecad.maxproframe.drill_hole import make_drill_hole
from freecad.maxproframe.folded_chain import build_chain
from freecad.maxproframe.folded_geometry import fold_bar
from freecad.maxproframe.profile_pattern import placed
from freecad.maxproframe.trimmed_profile import TrimmedProfile
from freecad.maxproframe.unfolded_geometry import (
    CornerSettings,
    UnfoldError,
    automatic_k_factor,
    check_settings,
    hinge_height,
    unfold,
)

# 50 x 50 x 2 square tube, centered on its path; its 2 mm walls bend with an inside radius of 3 (outer radius 5) and
# K = 0.4 at every corner.
R, T, K = 3.0, 2.0, 0.4
STEEL = CornerSettings(outer_radius=R + T, k_factor=K)
DEPTH = 50.0
# w of the middle of a side wall: the walls across the bend axis.
SIDE_WALL = DEPTH / 2 - T / 2
# A simple bar: no key (the relief is always on, S8 L36).
PLAIN = dict(key=False)
TOLERANCE = 1e-6
LENGTH_TOLERANCE = 1e-4
# The stepped joint with a 4 mm step (odd/tasks/stepped-corners.md, S2).
S = 4.0
STEPPED = dict(joint="Stepped", step_depth=S)
# A closed rhombus of 300 and 200 mm sides (corners of 60 and 120 degrees): bottom, right, top, left.
_RHOMBUS_C = tuple(p + q for p, q in zip((300, 0, 0), polar(200, 60)))
_RHOMBUS_D = (_RHOMBUS_C[0] - 300, _RHOMBUS_C[1], 0)
# The tube with rounded section edges (odd/tasks/tangent-hinge.md, S3): outer corner radius 4, inner one 2, so with
# the tangent hinge on the notch and the relief start at h = max(t, 4, t + 2) = 4; its corners bend with an outer
# radius of 8 (r = 6, at least h + t, S6).
RS_OUT, RS_IN = 4.0, 2.0
HINGE = 4.0
ROUNDED_R = 6.0
TANGENT = CornerSettings(outer_radius=ROUNDED_R + T, tangent_hinge=True)
RHOMBUS = (
    ((0, 0, 0), (300, 0, 0)),
    ((300, 0, 0), _RHOMBUS_C),
    (_RHOMBUS_C, _RHOMBUS_D),
    (_RHOMBUS_D, (0, 0, 0)),
)


def open_corner(chain):
    """The open corner of the closed ``chain`` seen as a folded corner (point, bend angle, axis, outer normal): the last
    segment meets the first one there."""
    last, first = chain.segments[-1].direction, chain.segments[0].direction
    inward = first - last * first.dot(last)
    return SimpleNamespace(
        point=App.Vector(chain.open_point),
        bend_angle=math.degrees(math.acos(max(-1.0, min(1.0, last.dot(first))))),
        axis=last.cross(first).normalize(),
        outer_normal=inward.normalize() * -1,
    )


def open_frames(chain, placements=None, e=DEPTH / 2):
    """(last, first): the frames of the open corner of ``chain`` on the last and on the first segment, as objects with a
    ``frame``: origin at the virtual sharp of the outer faces (the tube is centered, its outer faces ``e`` from the
    path), u along the segment, v inward from its outer face, w along the corner axis. Folded (where the frame was
    drawn) without ``placements``, else moved onto the unfolded bar by the placements of the last and of the first
    segment."""
    corner = open_corner(chain)
    turned = App.Rotation(corner.axis, corner.bend_angle).multVec(corner.outer_normal)
    h = math.radians(corner.bend_angle) / 2
    sharp = corner.point + (corner.outer_normal + turned).normalize() * (e / math.cos(h))
    frames = []
    for index, normal in ((-1, corner.outer_normal), (0, turned)):
        rotation = App.Rotation(chain.segments[index].direction, normal * -1, corner.axis, "XYZ")
        frame = App.Placement(sharp, rotation)
        if placements is not None:
            frame = placements[index].multiply(frame)
        frames.append(SimpleNamespace(frame=frame))
    return frames


def step_ends(angle, s=S, r=R, t=T, depth=DEPTH):
    """(x_A, x'_B) of a stepped corner (L8): A's end along A and B's end along B, from their bend axis points.

    With y = v - (r + t), the inner bands of A (y in [D - s, D]) and of B (y' in [D - s, D] in B's frame, turned by
    the bend angle) overlap in a parallelogram whose vertices are at x = (cos a - b) / sin and x' = (a - cos b) / sin,
    a and b in {D - s, D}; A ends at its farthest x, B at its farthest x'.
    """
    theta = math.radians(angle)
    top = depth - r - t
    bands = [(a, b) for a in (top - s, top) for b in (top - s, top)]
    x_a = max((math.cos(theta) * a - b) / math.sin(theta) for a, b in bands)
    x_b = max((a - math.cos(theta) * b) / math.sin(theta) for a, b in bands)
    return x_a, x_b


def drill_top(test, piece, vertex, along, across=DEPTH / 2, diameter=10.0):
    """A hole of ``diameter`` in the top wall (z = 25) of ``piece``, ``along`` and ``across`` from its ``vertex``."""
    faces = [
        (index, face)
        for index, face in enumerate(piece.Shape.Faces, 1)
        if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).z > 1 - 1e-9
    ]
    top_face, _ = max(faces, key=lambda item: item[1].CenterOfMass.z)
    name = next(
        f"Vertex{index}"
        for index, found in enumerate(piece.Shape.Vertexes, 1)
        if found.Point.isEqual(App.Vector(*vertex), 1e-6)
    )
    hole = make_drill_hole((piece, (f"Face{top_face}",)), name)
    hole.OffsetAlong = along
    hole.OffsetAcross = across
    hole.Diameter = diameter
    test.doc.recompute()
    test.assertEqual("Valid", hole.getStatusString())
    return hole


def drilled_mitered_rectangle(test):
    """(chain, holes) of the rectangle End Mitered at its open corner (0, 0) with a 10 mm hole in the top wall of each
    end inside the joint zone of a stepped open corner: at (10, 0) on the first tube (bottom) and at (0, 10) on the last
    one (left), clear of the miter plane x = y."""
    chain, miters = FeatureTransferTest.mitered_rectangle(test)
    holes = [drill_top(test, miters[0], (300, -25, 25), 290.0), drill_top(test, miters[1], (25, 200, 25), 190.0)]
    for hole, point in zip(holes, ((10, 0, 24), (0, 10, 24))):
        test.assertFalse(hole.Shape.isInside(App.Vector(*point), TOLERANCE, True))
    chain = build_chain([segment.profile for segment in chain.segments])
    test.assertEqual(holes, [chain.segments[0].tip, chain.segments[-1].tip])
    return chain, holes


def second_step(angle, g=0.0):
    """Where the last tube's outer wall ends along it from the sharp of a stepped open corner of ``angle`` (the bend
    angle), with the clearance ``g`` (pending-followups S3a): its second step, as far as it stays clear of the first
    tube's outer band grown by g / 2 past its start and by g beyond its step face (stepped-corners.md T6).

    Above 90 degrees the first tube's band lies across the notch from the last tube's outer face: the outer wall
    (y in [0, t]) reaches its step face y' = s + g, at x = -(s + g - t cos theta) / sin theta. Below 90 degrees the band
    starts at the sharp: the outer wall reaches its start x' = -g / 2, at x = -(g / 2 + t sin theta) / cos theta.
    """
    theta = math.radians(angle)
    if angle > 90:
        return -(S + g - T * math.cos(theta)) / math.sin(theta)
    return -(g / 2 + T * math.sin(theta)) / math.cos(theta)


def bend(radius=None, **changes):
    """``STEEL`` with ``changes``; ``radius`` is the inside radius (the outer radius is ``radius`` + T)."""
    if radius is not None:
        changes["outer_radius"] = radius + T
    return replace(STEEL, **changes)


def allowance(angle, r=R, k=K):
    return math.radians(angle) * (r + k * T)


def developed(lengths, angles, radii=None, k=K):
    """Developed length by the formula: outside mold line kept, each corner adds its bend allowance."""
    total = sum(lengths)
    for angle, r in zip(angles, radii or [R] * len(angles)):
        tangent = math.tan(math.radians(angle) / 2)
        total += 2 * (DEPTH / 2) * tangent - 2 * (r + T) * tangent + allowance(angle, r, k)
    return total


def miter_line(corner, r=R, g=0.0, depth=DEPTH, t=T):
    """(start, end) of the miter line seen on the side wall of the folded bar, along the flank from the bend axis
    point (0, r + t) inward (S20, L33).

    The edge of the flank of the segment before, moved back g/2: from where it leaves the disc the relief keeps
    (radius r - g around the bend axis point) to the inner corner (v = depth).
    """
    h = math.radians(corner.bend_angle) / 2
    return -math.sqrt((r - g) ** 2 - (g / 2) ** 2), (depth - r - t + (g / 2) * math.sin(h)) / math.cos(h)


def key_along(corner, r=R, along=None, g=0.0, depth=DEPTH, t=T):
    """Where the key center sits on the miter line, from the bend axis point (0, r + t) inward: ``along`` when given
    (the key slid to where it fits, L32), else the middle of ``miter_line``."""
    if along is not None:
        return along
    return sum(miter_line(corner, r, g, depth, t)) / 2


def key_point(corner, x, y, after=False, r=R, along=None, g=0.0, depth=DEPTH, t=T):
    """(u, v) of the point (x, y) of the key frame of the segment before (or ``after``) of ``corner``.

    The key frame has its origin at the key center (``key_along``), on the miter line (the flank without clearance);
    x goes across the flank into the V for the segment before and into the material for the segment after; y goes
    along the flank.
    """
    h = math.radians(corner.bend_angle) / 2
    s = key_along(corner, r, along, g, depth, t) + y
    if after:
        return (
            corner.bend_allowance + s * math.sin(h) + x * math.cos(h),
            r + t + s * math.cos(h) - x * math.sin(h),
        )
    return (-s * math.sin(h) + x * math.cos(h), r + t + s * math.cos(h) + x * math.sin(h))


def key_centers(corner, r=R, diameter=DEPTH / 4):
    """(u, v) of a point in the middle of the tab (segment before) and of the socket (segment after).

    Both are a quarter of the diameter off the miter line, so they meet when the corner folds.
    """
    return key_point(corner, diameter / 4, 0.0, r=r), key_point(corner, diameter / 4, 0.0, after=True, r=r)


class UnfoldFixture(ChainFixture):
    def rectangle(self):
        bottom, right, top, left = self.frame()
        return build_chain([bottom, right, top, left])

    def rounded_rectangle(self, fillet=True):
        """The rectangle of tubes with rounded section edges (``RS_OUT``, ``RS_IN``), drawn only with ``fillet``."""
        profiles = self.frame()
        for profile in profiles:
            profile.RadiusLarge = RS_OUT
            profile.RadiusSmall = RS_IN
            profile.MakeFillet = fillet
        self.doc.recompute()
        return build_chain(profiles)

    def solid(self, bar):
        self.assertEqual(1, len(bar.shape.Solids))
        self.assertTrue(bar.shape.isValid())
        return bar.shape

    def assertLength(self, expected, bar):
        self.assertAlmostEqual(expected, bar.length, places=6)
        box = bar.shape.BoundBox
        self.assertAlmostEqual(0.0, box.XMin, delta=LENGTH_TOLERANCE)
        self.assertAlmostEqual(expected, box.XLength, delta=LENGTH_TOLERANCE)

    def filled(self, bar, corner, u, v, w):
        """Whether the bar has material at (u, v, w) of the frame of ``corner``."""
        return bar.shape.isInside(corner.frame.multVec(App.Vector(u, v, w)), TOLERANCE, True)

    def assertRefused(self, message, chain, corners=STEEL, **options):
        for check in (unfold, check_settings):
            with self.subTest(check=check.__name__):
                with self.assertRaises(UnfoldError) as raised:
                    check(chain, corners, **options)
                self.assertIsInstance(raised.exception, ValueError)
                self.assertEqual(message, str(raised.exception))


class RectangleUnfoldTest(UnfoldFixture):
    def test_rectangle_unfolds_into_one_straight_solid_of_the_developed_length(self):
        bar = unfold(self.rectangle(), bend(**PLAIN))

        shape = self.solid(bar)
        ba = allowance(90)
        self.assertLength(1000 + 3 * (50 - 2 * 5 + (math.pi / 2) * (3 + 0.4 * 2)), bar)
        self.assertAlmostEqual(50.0, shape.BoundBox.YLength, delta=LENGTH_TOLERANCE)
        self.assertAlmostEqual(50.0, shape.BoundBox.ZLength, delta=LENGTH_TOLERANCE)
        # Bend zone starts: X_i + L_i + e tan h - OSSB, with X_{i+1} = X_i + L_i + 2 e tan h - 2 OSSB + BA.
        starts = [320.0, 560.0 + ba, 900.0 + 2 * ba]
        self.assertEqual(3, len(bar.corners))
        for corner, start in zip(bar.corners, starts):
            self.assertAlmostEqual(90.0, corner.bend_angle, places=6)
            self.assertAlmostEqual(R, corner.inside_radius, places=9)
            self.assertAlmostEqual(ba, corner.bend_allowance, places=9)
            self.assertAlmostEqual(start, corner.start, places=6)
            self.assertAlmostEqual(start, corner.frame.Base.x, places=6)
            self.assertVector((1, 0, 0), corner.frame.Rotation.multVec(App.Vector(1, 0, 0)))
            # The origin is on the outside face of the bent wall at the section center: away from the notch (it
            # reaches u = -44 on the inner wall) the tube lies in 0 <= v <= depth, its side walls at w = +-24.
            for v, w, kept in (
                (T / 2, 0, True),
                (-T / 2, 0, False),
                (DEPTH - T / 2, 0, True),
                (DEPTH + T / 2, 0, False),
                (DEPTH / 2, SIDE_WALL, True),
                (DEPTH / 2, -SIDE_WALL, True),
                (DEPTH / 2, 0, False),
            ):
                self.assertEqual(kept, self.filled(bar, corner, -60, v, w), (v, w))

    def test_placements_move_each_segment_path_onto_the_bar(self):
        chain = self.rectangle()

        bar = unfold(chain, bend(**PLAIN))

        ba = allowance(90)
        starts = [0.0, 340.0 + ba, 580.0 + 2 * ba, 920.0 + 3 * ba]
        self.assertEqual(4, len(bar.placements))
        for segment, placement, start in zip(chain.segments, bar.placements, starts):
            self.assertVector((start, 0, 0), placement.multVec(segment.start))
            self.assertVector((start + segment.length, 0, 0), placement.multVec(segment.end))
        for index, (corner, unfolded) in enumerate(zip(chain.corners, bar.corners)):
            # The outer wall of the corner faces -v in its frame on the segments before and after the bend.
            outward = unfolded.frame.Rotation.multVec(App.Vector(0, -1, 0))
            self.assertVector(outward, bar.placements[index].Rotation.multVec(corner.outer_normal))
            after = App.Rotation(corner.axis, corner.bend_angle).multVec(corner.outer_normal)
            self.assertVector(outward, bar.placements[index + 1].Rotation.multVec(after))

    def test_bar_starts_at_the_open_corner_end_of_the_first_segment(self):
        bottom, right, top, left = self.frame()
        chain = build_chain([bottom, right, top, left], open_corner=(bottom, right))

        bar = unfold(chain, bend(**PLAIN))

        self.solid(bar)
        self.assertLength(developed([300, 200, 300, 200], [90] * 3), bar)
        # The first segment runs from (300, 0) back to (0, 0): its first bend starts 300 + 25 - 5 from X = 0.
        self.assertAlmostEqual(320.0, bar.corners[0].start, places=6)
        for corner in bar.corners:
            self.assertTrue(self.filled(bar, corner, corner.bend_allowance / 2, T / 2, 0))
            self.assertFalse(self.filled(bar, corner, corner.bend_allowance / 2, DEPTH - T / 2, 0))

    def test_bent_wall_stays_whole_through_each_bend_and_the_other_walls_open(self):
        chain = self.rectangle()
        for options in (PLAIN, {}):
            with self.subTest(options=options):
                bar = unfold(chain, bend(**options))
                self.solid(bar)
                for corner in bar.corners:
                    ba = corner.bend_allowance
                    for u in (0.0, ba / 4, ba / 2, 3 * ba / 4, ba):
                        for w in (0.0, SIDE_WALL, -SIDE_WALL):
                            self.assertTrue(self.filled(bar, corner, u, T / 2, w), (u, w))
                    self.assertFalse(self.filled(bar, corner, ba / 2, DEPTH - T / 2, 0))
                    self.assertFalse(self.filled(bar, corner, ba / 2, DEPTH / 2, SIDE_WALL))
                    self.assertFalse(self.filled(bar, corner, ba / 2, DEPTH / 2, -SIDE_WALL))

    def test_relief_removes_the_side_walls_next_to_the_bent_wall(self):
        relieved = unfold(self.rectangle(), bend(key=False))

        self.solid(relieved)
        for corner in relieved.corners:
            ba = corner.bend_allowance
            for w in (SIDE_WALL, -SIDE_WALL):
                # Outside the V (its flanks are at u = 2.7 and 3.27 at v = 2.3) and between the relief discs.
                for u in (2.0, ba - 2.0):
                    self.assertFalse(self.filled(relieved, corner, u, 2.3, w), (u, w))
                    self.assertTrue(self.filled(relieved, corner, u, T / 2, w), (u, w))
                # Before and after the bend zone the side walls stay.
                for u in (-2.0, ba + 2.0):
                    self.assertTrue(self.filled(relieved, corner, u, 2.3, w), (u, w))

    def test_relief_follows_the_inside_radius_of_each_corner(self):
        # S8, S20 (L36): the relief radius is the inside radius of each corner, the one given to a single corner
        # included, so the disc it keeps is concentric with the bend axis: it keeps the side walls up to r from the
        # bend axis point of each segment and removes them from there to the bent wall.
        bar = unfold(self.rectangle(), [STEEL, bend(radius=6.0), STEEL])

        self.solid(bar)
        a = math.radians(30)
        for corner, r in zip(bar.corners, (R, 6.0, R)):
            self.assertAlmostEqual(r, corner.inside_radius, places=9)
            # From the bend axis point of each segment toward the bent wall, 30 degrees off it, clear of the V.
            sides = (
                ((0.0, r + T), (math.sin(a), -math.cos(a))),
                ((corner.bend_allowance, r + T), (-math.sin(a), -math.cos(a))),
            )
            for (u0, v0), (du, dv) in sides:
                # r + 0.2 still stays above the bent wall (v > t): r / cos(30 degrees) reaches it.
                for distance, kept in ((r - 0.5, True), (r - 0.1, True), (r + 0.2, False)):
                    u, v = u0 + du * distance, v0 + dv * distance
                    for w in (SIDE_WALL, -SIDE_WALL):
                        self.assertEqual(kept, self.filled(bar, corner, u, v, w), (r, u, v, w, distance))

    def test_relief_has_no_setting(self):
        # S8 (L36): the relief is always on and its radius is the inside radius of each corner.
        chain = self.rectangle()
        for options in (dict(relief=False), dict(relief=True), dict(relief_radius=2.0)):
            with self.subTest(options=options):
                with self.assertRaises(TypeError):
                    unfold(chain, STEEL, **options)

    def test_clearance_moves_each_flank_back_half_of_it(self):
        chain = self.rectangle()
        tight = unfold(chain, bend(**PLAIN))
        loose = unfold(chain, bend(clearance=1.0, **PLAIN))

        self.solid(loose)
        self.assertAlmostEqual(tight.length, loose.length, places=9)
        v = DEPTH / 2
        for tight_corner, loose_corner in zip(tight.corners, loose.corners):
            ba = tight_corner.bend_allowance
            h = math.radians(45)
            # Flanks without clearance at height v, and the way back into the material of each segment.
            flanks = (
                ((-(v - R - T) * math.tan(h), v), (-math.cos(h), -math.sin(h))),
                ((ba + (v - R - T) * math.tan(h), v), (math.cos(h), -math.sin(h))),
            )
            for (u0, v0), (du, dv) in flanks:
                for back, kept in ((0.25, False), (0.75, True)):
                    u, w_v = u0 + back * du, v0 + back * dv
                    self.assertTrue(self.filled(tight, tight_corner, u, w_v, SIDE_WALL), (u, w_v))
                    self.assertEqual(kept, self.filled(loose, loose_corner, u, w_v, SIDE_WALL), (u, w_v, back))

    def test_key_keeps_a_tab_on_one_flank_and_cuts_its_socket_in_the_other(self):
        chain = self.rectangle()
        keyed = unfold(chain, STEEL)
        unkeyed = unfold(chain, bend(key=False))

        self.solid(keyed)
        self.solid(unkeyed)
        for keyed_corner, unkeyed_corner in zip(keyed.corners, unkeyed.corners):
            tab, socket = key_centers(keyed_corner)
            for w in (SIDE_WALL, -SIDE_WALL):
                self.assertTrue(self.filled(keyed, keyed_corner, *tab, w))
                self.assertFalse(self.filled(keyed, keyed_corner, *socket, w))
                self.assertFalse(self.filled(unkeyed, unkeyed_corner, *tab, w))
                self.assertTrue(self.filled(unkeyed, unkeyed_corner, *socket, w))

    def test_clearance_moves_the_relief_arcs_back_by_all_of_it(self):
        # S8 (L26): the arcs of the relief (centered on the bend axis points with the default radius) move back the
        # whole clearance: folded, they face the bent wall, whose face does not move.
        chain = self.rectangle()
        tight = unfold(chain, bend(key=False))
        loose = unfold(chain, bend(clearance=1.0, key=False))

        self.solid(loose)
        a = math.radians(45) / 4
        for tight_corner, loose_corner in zip(tight.corners, loose.corners):
            # From the bend axis point of each segment, between the bent wall and its flank.
            sides = (
                ((0.0, R + T), (math.sin(a), -math.cos(a))),
                ((loose_corner.bend_allowance, R + T), (-math.sin(a), -math.cos(a))),
            )
            for (u0, v0), (du, dv) in sides:
                for distance, kept in ((R - 1.5, True), (R - 0.5, False), (R - 0.1, False)):
                    u, v = u0 + du * distance, v0 + dv * distance
                    for w in (SIDE_WALL, -SIDE_WALL):
                        self.assertTrue(self.filled(tight, tight_corner, u, v, w), (u, v, w))
                        self.assertEqual(kept, self.filled(loose, loose_corner, u, v, w), (u, v, w, distance))

    def test_key_is_a_half_circle_centered_on_the_miter_line(self):
        # S20 (L26): the tab (radius d/2 - g/2) stands out of the flank of the segment before, on the flank moved back
        # half the clearance; the socket (radius d/2 + g/2) is cut into the flank of the segment after; both centered
        # on the miter line at its middle (from the relief arc gap to the inner corner, L33), without a neck.
        g, d = 1.0, DEPTH / 4
        bar = unfold(self.rectangle(), bend(clearance=g))

        self.solid(bar)
        tab, socket = d / 2 - g / 2, d / 2 + g / 2
        for corner in bar.corners:
            for w in (SIDE_WALL, -SIDE_WALL):

                def filled(x, y, after=False):
                    return self.filled(bar, corner, *key_point(corner, x, y, after, g=g), w)

                for angle in (0, 45, 80, -45, -80):
                    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
                    for radius, kept in ((tab - 0.2, True), (tab + 0.2, False)):
                        self.assertEqual(kept, filled(radius * cos, radius * sin), (angle, radius, w))
                    for radius, kept in ((socket - 0.2, False), (socket + 0.2, True)):
                        self.assertEqual(kept, filled(radius * cos, radius * sin, after=True), (angle, radius, w))
                # The tab sits on its flank, moved back half the clearance, with no gap in between.
                self.assertTrue(filled(-g / 4, 0))
                # Past the key, along the flanks, the clearance stays open.
                for y in (tab + 0.5, -(tab + 0.5)):
                    self.assertFalse(filled(-g / 4, y), y)
                    self.assertTrue(filled(-3 * g / 4, y), y)
                for y in (socket + 0.5, -(socket + 0.5)):
                    self.assertFalse(filled(g / 4, y, after=True), y)
                    self.assertTrue(filled(3 * g / 4, y, after=True), y)
                # No neck: nothing stands out a diameter past the flank, and the socket is not cut that deep.
                self.assertFalse(filled(d, 0))
                self.assertTrue(filled(d, 0, after=True))

    def test_radius_outside_its_limits_is_refused(self):
        chain = self.rectangle()
        # S6, S15 (L40): the outer radius is checked: min = 2t; max = (depth - t) / (1 - cos(theta / 2)) - 2t + t, the
        # largest inside radius whose inside of the bend still passes outside the inner corner, less two walls
        # (48 / 0.29289 - 4 = 159.88 at 90 degrees), plus the wall, rounded down to 0.1 mm. With or without the key:
        # the key takes no room from the radius.
        message = "The outer radius of the corner between Profile and Profile001 must be between 4 and 161.8 mm."
        self.assertRefused(message, chain, bend(outer_radius=3.9))
        self.assertRefused(message, chain, bend(outer_radius=161.9))
        self.assertRefused(message, chain, bend(outer_radius=161.9, key=False))
        self.assertRefused(
            "The outer radius of the corner between Profile001 and Profile002 must be between 4 and 161.8 mm.",
            chain,
            [STEEL, bend(outer_radius=161.9), STEEL],
        )

    def test_radius_at_its_limits_is_accepted(self):
        # Legs long enough for the outer arc of the largest radius (161.8 mm from both outer walls).
        chain = build_chain(self.frame(edges=(((0, 0, 0), (600, 0, 0)), ((600, 0, 0), (600, 600, 0)))))
        for outer, options in ((4.0, {}), (161.8, dict(key=False))):
            with self.subTest(outer=outer, options=options):
                bar = unfold(chain, bend(outer_radius=outer, **options))
                self.solid(bar)
                self.assertLength(developed([600, 600], [90], [outer - T]), bar)
                self.assertAlmostEqual(outer - T, bar.corners[0].inside_radius, places=9)
        # With the key at that radius the miter line is 1.7 mm long, below the inner wall: no key fits on it.
        self.assertRefused(
            "The key does not fit in the notch between Profile and Profile001 with this radius: make the radius "
            "smaller or turn the key off.",
            chain,
            bend(outer_radius=161.8),
        )

    def test_largest_radius_follows_the_angle_of_each_corner(self):
        # S15 (L40): 48 / (1 - cos 30) - 4 = 354.28 at 60 degrees, 48 / (1 - cos 67.5) - 4 = 73.76 at 135 degrees, plus
        # the wall for the outer radius; each corner is checked with its own angle and radius, and the message gives
        # its own range.
        a, b = (0, 0, 0), (200, 0, 0)
        c = tuple(p + q for p, q in zip(b, polar(150, 60)))
        d = tuple(p + q for p, q in zip(c, polar(120, 195)))
        chain = build_chain(self.frame(edges=((a, b), (b, c), (c, d))))
        self.assertEqual([60.0, 135.0], [round(corner.bend_angle, 6) for corner in chain.corners])

        self.assertRefused(
            "The outer radius of the corner between Profile001 and Profile002 must be between 4 and 75.7 mm.",
            chain,
            bend(outer_radius=75.8, key=False),
        )
        self.assertRefused(
            "The outer radius of the corner between Profile and Profile001 must be between 4 and 356.2 mm.",
            chain,
            [bend(outer_radius=356.3, key=False), bend(key=False)],
        )

    def test_one_corner_can_have_its_own_radius(self):
        bar = unfold(self.rectangle(), [STEEL, bend(radius=6.0), STEEL])

        self.solid(bar)
        self.assertEqual([R, 6.0, R], [corner.inside_radius for corner in bar.corners])
        self.assertAlmostEqual(allowance(90, 6.0), bar.corners[1].bend_allowance, places=9)
        self.assertLength(developed([300, 200, 300, 200], [90] * 3, [R, 6.0, R]), bar)

    def test_length_follows_the_k_factor_and_the_radius_of_the_corners(self):
        chain = self.rectangle()

        first = unfold(chain, bend(**PLAIN))
        second = unfold(chain, bend(k_factor=0.3, **PLAIN))
        third = unfold(chain, bend(radius=4.0, **PLAIN))

        self.assertAlmostEqual(3 * (math.pi / 2) * (0.4 - 0.3) * 2, first.length - second.length, places=6)
        self.assertLength(developed([300, 200, 300, 200], [90] * 3, k=0.3), second)
        self.assertEqual([4.0] * 3, [corner.inside_radius for corner in third.corners])
        self.assertLength(developed([300, 200, 300, 200], [90] * 3, [4.0] * 3), third)


class CornerSettingsUnfoldTest(UnfoldFixture):
    """odd/tasks/folded-corners.md, T2: every corner has its own outer radius (S6), the wall thickness of its tube
    (S7), clearance, key and K-factor, automatic by DIN 6935 unless given (S8)."""

    LENGTHS = [300, 200, 300, 200]

    def test_automatic_k_factor_follows_din_6935(self):
        # S8 (L9): K = 0.325 + 0.25 log10(r / t), 0.5 from r / t = 5 on.
        for ratio, expected in (
            (1.0, 0.325),
            (2.0, 0.325 + 0.25 * math.log10(2.0)),
            (3.0, 0.325 + 0.25 * math.log10(3.0)),
            (5.0, 0.5),
            (10.0, 0.5),
        ):
            with self.subTest(ratio=ratio):
                self.assertAlmostEqual(expected, automatic_k_factor(ratio * T, T), places=12)
                self.assertAlmostEqual(expected, automatic_k_factor(ratio * 1.5, 1.5), places=12)
        self.assertAlmostEqual(0.400, automatic_k_factor(2 * T, T), places=3)
        self.assertAlmostEqual(0.444, automatic_k_factor(3 * T, T), places=3)

    def test_k_factor_0_is_automatic_for_each_corner(self):
        # r / t = 2 (outer 6, inside 4): K = 0.400; r / t = 5 (outer 12) and 6 (outer 14): K = 0.5.
        small = 0.325 + 0.25 * math.log10(2.0)
        self.assertEqual(0.0, CornerSettings(outer_radius=6.0).k_factor)
        for outer, k in ((6.0, small), (12.0, 0.5), (14.0, 0.5)):
            with self.subTest(outer=outer):
                bar = unfold(self.rectangle(), CornerSettings(outer_radius=outer, key=False))
                self.solid(bar)
                r = outer - T
                for corner in bar.corners:
                    self.assertAlmostEqual(r, corner.inside_radius, places=9)
                    self.assertAlmostEqual(allowance(90, r, k), corner.bend_allowance, places=9)
                self.assertLength(developed(self.LENGTHS, [90] * 3, [r] * 3, k=k), bar)

    def test_k_factor_given_overrides_the_automatic_one(self):
        chain = self.rectangle()

        bar = unfold(chain, CornerSettings(outer_radius=6.0, key=False, k_factor=0.3))

        self.assertLength(developed(self.LENGTHS, [90] * 3, [4.0] * 3, k=0.3), bar)
        self.assertIsNone(check_settings(chain, CornerSettings(outer_radius=6.0, k_factor=1.0)))

    def test_k_factor_outside_0_to_1_is_refused(self):
        chain = self.rectangle()
        for k in (1.5, -0.1):
            with self.subTest(k=k):
                self.assertRefused(
                    "The K-factor of the corner between Profile and Profile001 must be between 0 and 1.",
                    chain,
                    bend(k_factor=k),
                )
        self.assertRefused(
            "The K-factor of the corner between Profile002 and Profile003 must be between 0 and 1.",
            chain,
            [STEEL, STEEL, bend(k_factor=1.01)],
        )

    def test_outer_radius_30_bends_with_the_inside_radius_of_the_tube_walls(self):
        # S6 (L2): 30 mm outside on a 1.5 mm tube bends with an inside radius of 28.5 mm (r / t = 19: K = 0.5).
        tubes = self.frame(family="Rectangular Hollow", width=40.0, height=80.0, thickness=1.5)

        bar = unfold(build_chain(tubes), CornerSettings(outer_radius=30.0, key=False))

        self.solid(bar)
        for corner in bar.corners:
            self.assertAlmostEqual(28.5, corner.inside_radius, places=9)
            self.assertAlmostEqual(math.radians(90) * (28.5 + 0.5 * 1.5), corner.bend_allowance, places=9)

    def test_outer_radius_of_twice_the_wall_is_the_smallest(self):
        chain = self.rectangle()

        bar = unfold(chain, bend(outer_radius=2 * T, **PLAIN))

        self.solid(bar)
        self.assertEqual([T] * 3, [corner.inside_radius for corner in bar.corners])
        self.assertLength(developed(self.LENGTHS, [90] * 3, [T] * 3), bar)
        self.assertRefused(
            "The outer radius of the corner between Profile and Profile001 must be between 4 and 161.8 mm.",
            chain,
            bend(outer_radius=2 * T - 0.01),
        )

    def test_each_corner_keeps_its_own_clearance_key_and_radius(self):
        # The key on the first corner only, 1 mm of clearance on the second one, an inside radius of 6 on the third.
        corners = [STEEL, bend(clearance=1.0, key=False), bend(radius=6.0, key=False)]

        bar = unfold(self.rectangle(), corners)

        self.solid(bar)
        self.assertEqual([R, R, 6.0], [corner.inside_radius for corner in bar.corners])
        self.assertLength(developed(self.LENGTHS, [90] * 3, [R, R, 6.0]), bar)
        for corner, r, keyed in zip(bar.corners, (R, R, 6.0), (True, False, False)):
            tab, socket = key_centers(corner, r=r)
            for w in (SIDE_WALL, -SIDE_WALL):
                self.assertEqual(keyed, self.filled(bar, corner, *tab, w), (r, keyed, w))
                self.assertEqual(not keyed, self.filled(bar, corner, *socket, w), (r, keyed, w))
        # Half the clearance back from the flank of the segment before, at mid depth: open on the second corner only.
        h, v = math.radians(45), DEPTH / 2
        for corner, r, kept in zip(bar.corners[1:], (R, 6.0), (False, True)):
            u = -(v - r - T) * math.tan(h) - 0.25 * math.cos(h)
            self.assertEqual(kept, self.filled(bar, corner, u, v - 0.25 * math.sin(h), SIDE_WALL), r)

    def test_wrong_number_of_corner_settings_is_refused(self):
        chain = self.rectangle()
        for corners in ([STEEL, STEEL], [STEEL] * 4, []):
            for check in (unfold, check_settings):
                with self.subTest(count=len(corners), check=check.__name__):
                    with self.assertRaises(ValueError) as raised:
                        check(chain, corners)
                    self.assertNotIsInstance(raised.exception, UnfoldError)
                    self.assertEqual(
                        f"Give one CornerSettings per corner of the chain: it has 3 corners, {len(corners)} given.",
                        str(raised.exception),
                    )

    def test_check_settings_builds_no_shape(self):
        chain = self.rectangle()

        self.assertIsNone(check_settings(chain, STEEL))
        self.assertIsNone(check_settings(chain, [STEEL, bend(radius=6.0), bend(clearance=0.5)]))


class ArbitraryAnglesUnfoldTest(UnfoldFixture):
    def chain(self):
        a = (0, 0, 0)
        b = (200, 0, 0)
        c = tuple(p + q for p, q in zip(b, polar(150, 60)))
        d = tuple(p + q for p, q in zip(c, polar(120, 195)))
        return build_chain(self.frame(edges=((a, b), (b, c), (c, d))))

    def test_any_angle_unfolds_by_the_formula(self):
        bar = unfold(self.chain(), STEEL)

        self.solid(bar)
        self.assertLength(developed([200, 150, 120], [60, 135]), bar)
        self.assertEqual([60.0, 135.0], [round(corner.bend_angle, 6) for corner in bar.corners])
        for corner in bar.corners:
            ba = corner.bend_allowance
            self.assertAlmostEqual(allowance(corner.bend_angle), ba, places=9)
            for u in (0.0, ba / 2, ba):
                self.assertTrue(self.filled(bar, corner, u, T / 2, 0))
            self.assertFalse(self.filled(bar, corner, ba / 2, DEPTH - T / 2, 0))
            tab, socket = key_centers(corner)
            self.assertTrue(self.filled(bar, corner, *tab, SIDE_WALL))
            self.assertFalse(self.filled(bar, corner, *socket, SIDE_WALL))
        tangent = math.tan(math.radians(30))
        self.assertAlmostEqual(200 + 25 * tangent - 5 * tangent, bar.corners[0].start, places=6)


class KeyRoomUnfoldTest(UnfoldFixture):
    def narrow_chain(self):
        """Two tubes with a 30 degree corner: a narrow V."""
        bend = tuple(p + q for p, q in zip((200, 0, 0), polar(150, 30)))
        return build_chain(self.frame(edges=(((0, 0, 0), (200, 0, 0)), ((200, 0, 0), bend))))

    def assertKeyAt(self, bar, d=DEPTH / 4, g=0.0, r=R, along=None, depth=DEPTH, t=T, side_wall=SIDE_WALL):
        """The tab (radius d/2 - g/2) and the socket (radius d/2 + g/2) of every corner are half circles centered on
        the miter line at ``along`` (its middle when None, ``key_along``)."""
        tab, socket = d / 2 - g / 2, d / 2 + g / 2
        for corner in bar.corners:
            for w in (side_wall, -side_wall):

                def filled(x, y, after=False):
                    point = key_point(corner, x, y, after, r, along, g, depth, t)
                    return self.filled(bar, corner, *point, w)

                for angle in (0, 45, 80, -45, -80):
                    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
                    for radius, kept in ((tab - 0.05, True), (tab + 0.05, False)):
                        self.assertEqual(kept, filled(radius * cos, radius * sin), (angle, radius, w))
                    for radius, kept in ((socket - 0.05, False), (socket + 0.05, True)):
                        self.assertEqual(kept, filled(radius * cos, radius * sin, after=True), (angle, radius, w))

    def test_key_sits_at_the_middle_of_the_miter_line_below_the_bend_axis(self):
        # L32, L33: an 80x40x1.5 tube bent across its 40 mm side with r = 25. The miter line seen on the folded bar runs
        # from the gap around the disc the relief keeps (radius 25 - 0.5 around the bend axis) to the inner corner:
        # 43.84 mm, as measured on the folded bar; its middle falls 2.6 mm below the bend axis point, in that disc,
        # where the 8 mm key fits.
        tubes = self.frame(family="Rectangular Hollow", width=40.0, height=80.0, thickness=1.5)
        chain = build_chain(tubes)
        self.assertEqual([40.0] * 3, [round(corner.depth, 6) for corner in chain.corners])
        line = dict(r=25.0, g=0.5, depth=40.0, t=1.5)

        bar = unfold(chain, CornerSettings(outer_radius=26.5, k_factor=0.4, clearance=0.5, key_diameter=8.0))

        self.solid(bar)
        start, end = miter_line(bar.corners[0], **line)
        self.assertAlmostEqual(43.84, end - start, places=2)
        self.assertAlmostEqual(-2.58, (start + end) / 2, places=2)
        self.assertKeyAt(bar, d=8.0, side_wall=40.0 - 1.5 / 2, **line)

    def test_radius_above_the_old_key_room_unfolds_with_the_key(self):
        # S15 (L39, L40): the key no longer takes its diameter from the largest radius (was depth - 2t - d = 33.5 mm).
        chain = self.rectangle()
        bar = unfold(chain, bend(radius=40.0))

        self.solid(bar)
        self.assertLength(developed([300, 200, 300, 200], [90] * 3, [40.0] * 3), bar)
        self.assertKeyAt(bar, r=40.0)

    def test_users_radius_30_on_the_80x40_tube_unfolds_with_the_key(self):
        # L39: an 80x40x1.5 tube bent across its 40 mm side with r = 30, the default key (10 mm) and 1 mm of clearance
        # was refused with "between 1.5 and 27 mm"; at 90 degrees the largest radius is now
        # 38.5 / (1 - cos 45) - 3 = 128.45 mm (L40), rounded down to 0.1 mm.
        tubes = self.frame(family="Rectangular Hollow", width=40.0, height=80.0, thickness=1.5)
        chain = build_chain(tubes)
        corners = CornerSettings(outer_radius=31.5, k_factor=0.4, clearance=1.0)

        bar = unfold(chain, corners)

        self.solid(bar)
        self.assertEqual([30.0] * 3, [corner.inside_radius for corner in bar.corners])
        self.assertKeyAt(bar, d=10.0, g=1.0, r=30.0, depth=40.0, t=1.5, side_wall=40.0 - 1.5 / 2)
        self.assertRefused(
            "The outer radius of the corner between Profile and Profile001 must be between 3 and 129.9 mm.",
            chain,
            replace(corners, outer_radius=130.0),
        )

    def test_users_40x40_tube_folds_with_an_outer_radius_of_130(self):
        # L40: two 40x40x1.5 tubes at 90 degrees bent with an outer radius of about 130 mm (r = 128.4, the largest):
        # the bend axis is past the inner wall, the inside of the bend passes 1.3 mm outside the inner corner. The
        # bar unfolds into one solid of the developed length; with the key on, the miter line (1.3 mm) has no room.
        r, t, depth = 128.4, 1.5, 40.0
        tubes = self.frame(
            edges=(((0, 0, 0), (600, 0, 0)), ((600, 0, 0), (600, 600, 0))), width=depth, height=depth, thickness=t
        )
        chain = build_chain(tubes)
        corners = CornerSettings(outer_radius=r + t, k_factor=0.4)

        bar = unfold(chain, replace(corners, key=False))

        self.solid(bar)
        h = math.radians(45)
        self.assertLength(1200 + 2 * (depth / 2 - r - t) * math.tan(h) + math.radians(90) * (r + 0.4 * t), bar)
        self.assertRefused(
            "The key does not fit in the notch between Profile and Profile001 with this radius: make the radius "
            "smaller or turn the key off.",
            chain,
            corners,
        )

    def test_key_slides_inward_out_of_a_narrow_v(self):
        # At 30 degrees the V is narrow near the bent wall: centered at the middle of the miter line (21.8 mm in), a
        # 30 mm tab would cross the other flank. It slides inward until it touches it: (d/2) / sin(theta) mm from where
        # the flanks meet, BA / (2 sin(theta / 2)) mm outward from the bend axis point.
        chain = self.narrow_chain()
        bar = unfold(chain, bend(key_diameter=30.0))

        self.solid(bar)
        corner = bar.corners[0]
        h = math.radians(corner.bend_angle) / 2
        self.assertAlmostEqual(21.8, key_along(corner), places=1)
        self.assertKeyAt(bar, d=30.0, along=15.0 / math.sin(2 * h) - corner.bend_allowance / (2 * math.sin(h)))

    def test_key_slides_outward_off_the_inner_wall(self):
        # With r = 2, centered at the middle of the miter line (v = 26.3), the tab of a 44 mm key would reach into
        # the inner wall (v = 48): it slides outward until its tab touches it, at v = 48 - 22.
        bar = unfold(self.rectangle(), bend(radius=2.0, key_diameter=44.0))

        self.solid(bar)
        corner = bar.corners[0]
        self.assertAlmostEqual(26.3, 2.0 + T + key_along(corner, r=2.0) * math.cos(math.radians(45)), places=1)
        self.assertKeyAt(bar, d=44.0, r=2.0, along=(26.0 - 2.0 - T) / math.cos(math.radians(45)))

    def test_key_that_fits_nowhere_on_the_miter_line_is_refused(self):
        # At 30 degrees a 43 mm key is too wide for the V wherever its tab stays below the inner wall; a smaller one
        # fits.
        self.assertRefused(
            "The key does not fit in the notch between Profile and Profile001: make it smaller.",
            self.narrow_chain(),
            bend(key_diameter=43.0),
        )

    def test_key_the_clearance_leaves_no_room_for_is_refused(self):
        # With 18 mm of clearance even the smallest key (37 mm across, its tab just past its flank) has a 27.5 mm
        # socket: taller than the side wall between the bent wall and the inner wall wherever it sits on the miter line.
        message = (
            "The key does not fit in the notch between Profile and Profile001 with this radius: make the radius "
            "smaller or turn the key off."
        )
        self.assertRefused(message, self.rectangle(), bend(clearance=18.0, key_diameter=37.0))


class ShortTubeUnfoldTest(UnfoldFixture):
    """S23 (L41, L42): along its outer wall, a tube must hold the setbacks ((r + t) tan(theta / 2)) of the folded
    corners at its ends; an open end takes none. The rectangle's right tube (Profile001, 200 mm path) is 250 mm long
    on its outer wall, from one virtual sharp to the other."""

    SHORT = "Profile001 is too short for the radius of its corners."

    def test_tube_too_short_for_the_bends_at_both_ends_is_refused(self):
        # r = 130: 2 x 132 = 264 mm of setbacks on 250 mm. Checked after the radius range, before the key.
        chain = self.rectangle()
        self.assertRefused(self.SHORT, chain, bend(radius=130.0))
        self.assertRefused(self.SHORT, chain, bend(radius=130.0, key=False))
        self.assertRefused(
            "The outer radius of the corner between Profile and Profile001 must be between 4 and 161.8 mm.",
            chain,
            bend(radius=159.9),
        )

    def test_tube_long_enough_for_its_bends_unfolds_into_one_solid(self):
        # r = 120: 2 x 122 = 244 mm on 250, 6 mm of straight outer wall left between the bends.
        chain = self.rectangle()
        bar = unfold(chain, bend(radius=120.0, **PLAIN))

        self.solid(bar)
        self.assertLength(developed([300, 200, 300, 200], [90] * 3, [120.0] * 3), bar)
        straight = bar.corners[1].start - (bar.corners[0].start + bar.corners[0].bend_allowance)
        self.assertAlmostEqual(250 - 2 * (120 + T), straight, places=6)

    def test_tube_with_no_straight_part_left_is_refused(self):
        # r = 123: 2 x 125 = 250 mm, no straight outer wall left: the tube would come apart (2 solids), so S23 refuses
        # it; with 0.1 mm of straight wall (r = 122.95) it unfolds into one solid.
        chain = self.rectangle()
        self.assertRefused(self.SHORT, chain, bend(radius=123.0, key=False))

        bar = unfold(chain, bend(radius=122.95, **PLAIN))
        self.solid(bar)

    def test_a_corner_radius_names_the_one_tube_it_makes_too_short(self):
        # Open at bottom-right: the chain runs bottom, left (Profile003, 200 mm), top (Profile002, 300 mm), right.
        # 130 at the corner between left and top: left holds 122 + 132 = 254 mm on 250, top 254 on 350.
        bottom, right, top, left = self.frame()
        chain = build_chain([bottom, right, top, left], open_corner=(bottom, right))
        self.solid(unfold(chain, bend(radius=120.0, **PLAIN)))

        self.assertRefused(
            "Profile003 is too short for the radius of its corners.",
            chain,
            [bend(radius=120.0), bend(radius=130.0), bend(radius=120.0)],
        )

    def test_open_end_takes_no_setback(self):
        # Two 200 mm tubes, one corner, r = 130: each tube holds one setback (132 mm) on 225 mm, the open end none.
        chain = build_chain(self.frame(edges=(((0, 0, 0), (200, 0, 0)), ((200, 0, 0), (200, 200, 0)))))

        bar = unfold(chain, bend(radius=130.0, **PLAIN))

        self.solid(bar)
        self.assertLength(developed([200, 200], [90], [130.0]), bar)


class FeatureTransferTest(UnfoldFixture):
    def mitered_rectangle(self):
        """Rectangle whose bottom and left profiles are End Mitered at the open corner (0, 0)."""
        bottom, right, top, left = self.frame()
        miters = []
        for body, boundary in ((bottom, left), (left, bottom)):
            miter = self.doc.addObject("Part::FeaturePython", "Miter")
            TrimmedProfile(miter)
            miter.TrimmedBody = body
            miter.TrimmingBoundary = [(boundary, ("Edge1",))]
            miter.TrimmedProfileType = "End Miter"
            miters.append(miter)
        self.doc.recompute()
        for miter in miters:
            self.assertEqual("Valid", miter.getStatusString())
        return build_chain([bottom, right, top, left]), miters

    @staticmethod
    def ends_normal_to_x(shape):
        return [
            face
            for face in shape.Faces
            if isinstance(face.Surface, Part.Plane) and abs(face.normalAt(0, 0).x) > 1 - 1e-9
        ]

    def test_end_miter_at_the_open_corner_slants_the_bar_ends(self):
        plain = unfold(self.rectangle(), bend(**PLAIN))
        chain, miters = self.mitered_rectangle()

        bar = unfold(chain, bend(**PLAIN))

        shape = self.solid(bar)
        self.assertEqual(2, len(self.ends_normal_to_x(plain.shape)))
        self.assertEqual([], self.ends_normal_to_x(shape))
        # Each miter reaches the outer corner of the frame: 25 mm past the path end on the outer wall.
        self.assertLength(plain.length + 2 * 25, bar)
        changed = sum(miter.Shape.Volume - miter.TrimmedBody.Shape.Volume for miter in miters)
        self.assertAlmostEqual(plain.shape.Volume + changed, shape.Volume, delta=1e-3)
        first, last = bar.corners[0], bar.corners[-1]
        # The 45 degree miter: the outer wall reaches the bar ends, the inner wall stops one depth (50 mm) earlier.
        for corner, end, inward in ((first, 0.0, 1), (last, bar.length, -1)):
            self.assertTrue(self.filled(bar, corner, end + inward * 2 - corner.start, T / 2, 0))
            self.assertFalse(self.filled(bar, corner, end + inward * 2 - corner.start, DEPTH - T / 2, 0))
            self.assertTrue(self.filled(bar, corner, end + inward * 51 - corner.start, DEPTH - T / 2, 0))
        for plain_corner, corner in zip(plain.corners, bar.corners):
            self.assertAlmostEqual(plain_corner.start + 25, corner.start, places=6)

    def test_hole_drilled_in_a_segment_moves_with_it(self):
        bottom, right, top, left = self.frame()
        faces = [
            (index, face)
            for index, face in enumerate(right.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).z > 1 - 1e-9
        ]
        top_face, _ = max(faces, key=lambda item: item[1].CenterOfMass.z)
        vertex = next(
            f"Vertex{index}"
            for index, found in enumerate(right.Shape.Vertexes, 1)
            if found.Point.isEqual(App.Vector(275, 0, 25), 1e-6)
        )
        plain = unfold(build_chain([bottom, right, top, left]), bend(**PLAIN))
        hole = make_drill_hole((right, (f"Face{top_face}",)), vertex)
        hole.OffsetAlong = 100.0
        hole.OffsetAcross = 25.0
        hole.Diameter = 10.0
        self.doc.recompute()
        self.assertEqual("Valid", hole.getStatusString())
        self.assertFalse(hole.Shape.isInside(App.Vector(300, 100, 24), TOLERANCE, True))

        bar = unfold(build_chain([bottom, right, top, left]), bend(**PLAIN))

        self.solid(bar)
        self.assertAlmostEqual(plain.length, bar.length, places=9)
        self.assertAlmostEqual(plain.shape.Volume - math.pi * 5**2 * T, bar.shape.Volume, delta=1e-3)
        corner = bar.corners[0]
        # The path of the right profile starts at u = BA + e tan h - OSSB in the frame of the first corner,
        # its outer wall is the bent wall and the top of the frame (global +Z) is the bend axis side w > 0.
        along = corner.bend_allowance + 20 + 100
        self.assertFalse(self.filled(bar, corner, along, DEPTH / 2, SIDE_WALL))
        self.assertTrue(self.filled(bar, corner, along + 10, DEPTH / 2, SIDE_WALL))
        self.assertTrue(self.filled(plain, plain.corners[0], along, DEPTH / 2, SIDE_WALL))


class SteppedCornerUnfoldTest(UnfoldFixture):
    """odd/tasks/stepped-corners.md, T1: the Stepped joint of a folded corner (S2, S3, S5)."""

    def chain_at(self, angle):
        """Two 200 mm tubes meeting at a corner of ``angle`` (the bend angle)."""
        corner = tuple(p + q for p, q in zip((200, 0, 0), polar(200, angle)))
        return build_chain(self.frame(edges=(((0, 0, 0), (200, 0, 0)), ((200, 0, 0), corner))))

    def local_faces(self, bar, corner, reach):
        """(normal, box) in the frame of ``corner`` of the faces of the bar within ``reach`` of the corner along u."""
        back = corner.frame.inverse()
        found = []
        for face in bar.shape.Faces:
            local = face.copy()
            local.Placement = back.multiply(local.Placement)
            box = local.BoundBox
            if box.XMin >= reach[0] and box.XMax <= reach[1]:
                found.append((back.Rotation.multVec(face.normalAt(*face.Surface.parameter(face.CenterOfMass))), box))
        return found

    def edge_along_u(self, bar, corner, v, w, empty, full):
        """u where the bar changes from empty (at u = ``empty``) to filled (at u = ``full``), within 1e-5 mm."""
        self.assertFalse(self.filled(bar, corner, empty, v, w))
        self.assertTrue(self.filled(bar, corner, full, v, w))
        while abs(full - empty) > 1e-5:
            middle = (empty + full) / 2
            if self.filled(bar, corner, middle, v, w):
                full = middle
            else:
                empty = middle
        return (empty + full) / 2

    def test_miter_is_the_default_joint_and_ignores_the_step_settings(self):
        # S1, S5: Miter is today's joint; its step settings are neither used nor checked.
        settings = CornerSettings(outer_radius=R + T)
        self.assertEqual(("Miter", 0.0, False), (settings.joint, settings.step_depth, settings.step_flip))
        chain = self.rectangle()

        plain = unfold(chain, STEEL)
        ignored = unfold(chain, bend(joint="Miter", step_depth=1.0, step_flip=True))

        self.solid(ignored)
        self.assertAlmostEqual(plain.shape.Volume, ignored.shape.Volume, delta=TOLERANCE)
        self.assertEqual(len(plain.shape.Faces), len(ignored.shape.Faces))
        self.assertEqual(0.0, plain.shape.cut(ignored.shape).Volume)

    def test_unknown_joint_is_refused(self):
        with self.assertRaises(ValueError) as raised:
            check_settings(self.rectangle(), bend(joint="Dovetail"))
        self.assertNotIsInstance(raised.exception, UnfoldError)
        self.assertEqual("Unknown joint 'Dovetail': give Miter or Stepped.", str(raised.exception))

    def test_inner_walls_end_at_cross_sections_at_90_degrees(self):
        # S2, S3: at 90 degrees A's inner band runs to x_A = -(D - s) (flush with B's inner face) and B's starts at
        # x'_B = D (on A's visible face); below the band the side walls keep the V flanks (u = -+(v - r - t)).
        chain = self.rectangle()
        stepped = unfold(chain, bend(**STEPPED))
        miter = unfold(chain, STEEL)

        self.solid(stepped)
        x_a, x_b = step_ends(90)
        self.assertAlmostEqual(-(DEPTH - R - T - S), x_a, places=9)
        self.assertAlmostEqual(DEPTH - R - T, x_b, places=9)
        for corner, miter_corner in zip(stepped.corners, miter.corners):
            ba = corner.bend_allowance
            # The inner wall, and the side walls in the band (d - s < v < d - t).
            for v, w in ((DEPTH - T / 2, 0.0), (DEPTH - (S + T) / 2, SIDE_WALL), (DEPTH - (S + T) / 2, -SIDE_WALL)):
                for u, kept in ((x_a - 0.1, True), (x_a + 0.1, False), (ba + x_b - 0.1, False), (ba + x_b + 0.1, True)):
                    self.assertEqual(kept, self.filled(stepped, corner, u, v, w), (u, v, w))
                # The miter cuts both at the V flanks (u = -(v - 5) and BA + v - 5): A short of x_A, B past x'_B.
                self.assertFalse(self.filled(miter, miter_corner, x_a - 0.1, v, w))
                self.assertTrue(self.filled(miter, miter_corner, ba + x_b - 0.1, v, w))
            v = DEPTH - S - 0.5
            for u, kept in ((-(v - R - T) - 0.1, True), (-(v - R - T) + 0.1, False)):
                self.assertEqual(kept, self.filled(stepped, corner, u, v, SIDE_WALL), (u, v))
            for u, kept in ((ba + v - R - T - 0.1, False), (ba + v - R - T + 0.1, True)):
                self.assertEqual(kept, self.filled(stepped, corner, u, v, SIDE_WALL), (u, v))

    def test_every_cut_through_the_inner_wall_is_a_cross_section(self):
        # S2: every cut face of the stepped corner contains w; the ones through the inner wall are tube cross-sections
        # (normal along u). The miter cuts the inner wall at theta / 2.
        for angle in (60, 90, 120):
            with self.subTest(angle=angle):
                bar = unfold(self.chain_at(angle), bend(**STEPPED))
                self.solid(bar)
                corner = bar.corners[0]
                x_a, x_b = step_ends(corner.bend_angle)
                tangent = math.tan(math.radians(corner.bend_angle) / 2)
                reach = (min(x_a, -DEPTH * tangent) - 10, corner.bend_allowance + max(x_b, DEPTH * tangent) + 10)
                faces = self.local_faces(bar, corner, reach)
                through = 0
                for normal, box in faces:
                    if abs(normal.z) > 1 - TOLERANCE or abs(normal.y) > 1 - TOLERANCE:
                        continue  # a face of the tube walls, or a step face (normal along v)
                    self.assertAlmostEqual(0.0, normal.z, delta=TOLERANCE, msg=(normal, box))
                    if box.YMax > DEPTH - T + 0.01:
                        self.assertAlmostEqual(1.0, abs(normal.x), delta=TOLERANCE, msg=(normal, box))
                        through += 1
                # A's end and B's end.
                self.assertGreaterEqual(through, 2)
        miter = unfold(self.chain_at(90), STEEL)
        corner = miter.corners[0]
        faces = self.local_faces(miter, corner, (-DEPTH - 10, corner.bend_allowance + DEPTH + 10))
        tilted = [
            normal
            for normal, box in faces
            if box.YMax > DEPTH - T + 0.01 and max(abs(normal.x), abs(normal.y), abs(normal.z)) < 1 - TOLERANCE
        ]
        self.assertTrue(tilted)

    def test_wedge_on_the_visible_face_of_b_is_s_cot_theta_wide_at_60_degrees(self):
        # S3: B's inner wall ends s cot(theta) past where A's visible face meets B's (D tan(theta / 2) along B).
        bar = unfold(self.chain_at(60), bend(**STEPPED))

        self.solid(bar)
        corner = bar.corners[0]
        ba = corner.bend_allowance
        x_a, x_b = step_ends(corner.bend_angle)
        b_end = self.edge_along_u(bar, corner, DEPTH - T / 2, 0.0, ba + x_b - 0.5, ba + x_b + 0.5) - ba
        a_end = self.edge_along_u(bar, corner, DEPTH - T / 2, 0.0, x_a + 0.5, x_a - 0.5)
        self.assertAlmostEqual(x_b, b_end, delta=1e-4)
        self.assertAlmostEqual(x_a, a_end, delta=1e-4)
        wedge = b_end - (DEPTH - R - T) * math.tan(math.radians(30))
        self.assertAlmostEqual(S / math.tan(math.radians(60)), wedge, delta=1e-4)

    def test_tab_of_a_trims_the_side_walls_of_b_where_it_folds_into_them(self):
        # L8: below 90 degrees A's tab (its band past the miter line) folds onto B's side walls below B's band: T'
        # removes them from B. The miter keeps them, and has no tab.
        chain = self.chain_at(60)
        stepped = unfold(chain, bend(**STEPPED))
        miter = unfold(chain, STEEL)

        self.solid(stepped)
        theta = math.radians(60)
        top = DEPTH - R - T
        x_a, _ = step_ends(60)
        # In A's tab, near its lower end; B's frame turns by theta about the bend axis point.
        x, y = x_a - 0.3, top - S + 0.3
        x_b, y_b = x * math.cos(theta) + y * math.sin(theta), -x * math.sin(theta) + y * math.cos(theta)
        self.assertLess(y_b, top - S)
        self.assertGreater(x_b, y_b * math.tan(theta / 2))
        for w in (SIDE_WALL, -SIDE_WALL):
            for bar, kept in ((stepped, True), (miter, False)):
                corner = bar.corners[0]
                self.assertEqual(kept, self.filled(bar, corner, x, R + T + y, w), w)
                self.assertEqual(not kept, self.filled(bar, corner, corner.bend_allowance + x_b, R + T + y_b, w), w)

    def test_clearance_opens_every_step_face_pair_by_all_of_it(self):
        # S5, T6: A's end moves back g/2 along A and B's step face (the top of its side walls under the band, where
        # A's end rests at 90 degrees) g/2 down: g between them; B's end moves back g along B, from A's inner face
        # (which stays) where it rests at 90 degrees.
        g = 1.0
        chain = self.rectangle()
        tight = unfold(chain, bend(**STEPPED))
        loose = unfold(chain, bend(clearance=g, **STEPPED))

        self.solid(loose)
        x_a, x_b = step_ends(90)
        for tight_corner, corner in zip(tight.corners, loose.corners):
            ba = corner.bend_allowance
            for v, w in ((DEPTH - T / 2, 0.0), (DEPTH - (S + T) / 2, SIDE_WALL)):
                for u, kept in (
                    (x_a - g / 2 - 0.1, True),
                    (x_a - g / 2 + 0.1, False),
                    (ba + x_b + g - 0.1, False),
                    (ba + x_b + g + 0.1, True),
                ):
                    self.assertEqual(kept, self.filled(loose, corner, u, v, w), (u, v, w))
                self.assertTrue(self.filled(tight, tight_corner, x_a - g / 2 + 0.1, v, w))
                self.assertTrue(self.filled(tight, tight_corner, ba + x_b + 0.1, v, w))
            for v, kept in ((DEPTH - S - g / 4, False), (DEPTH - S - 3 * g / 4, True)):
                for w in (SIDE_WALL, -SIDE_WALL):
                    self.assertTrue(self.filled(tight, tight_corner, ba + x_b - 2, v, w))
                    self.assertEqual(kept, self.filled(loose, corner, ba + x_b - 2, v, w), (v, w))

    def test_step_flip_gives_the_tab_to_the_segment_after(self):
        # S5: StepFlip swaps A and B: mirrored about the middle of the bend zone.
        chain = self.rectangle()
        normal = unfold(chain, bend(**STEPPED))
        flipped = unfold(chain, bend(step_flip=True, **STEPPED))

        self.solid(flipped)
        x_a, x_b = step_ends(90)
        for normal_corner, corner in zip(normal.corners, flipped.corners):
            ba = corner.bend_allowance
            for v, w in ((DEPTH - T / 2, 0.0), (DEPTH - (S + T) / 2, SIDE_WALL)):
                for u, kept in (
                    (-x_b - 0.1, True),
                    (-x_b + 0.1, False),
                    (ba - x_a - 0.1, False),
                    (ba - x_a + 0.1, True),
                ):
                    self.assertEqual(kept, self.filled(flipped, corner, u, v, w), (u, v, w))
                self.assertTrue(self.filled(normal, normal_corner, -x_b + 0.1, v, w))
                self.assertFalse(self.filled(normal, normal_corner, ba - x_a + 0.1, v, w))

    def test_key_stays_below_the_band(self):
        # The miter line seen on the side walls ends at the band (v = d - s): the key sits at its middle, from the gap
        # around the relief disc (2 mm outward from the bend axis point) to d - s, and must fit below the band. A 44 mm
        # key on r = 2 fits with s = 3; past s = 4 its tab would reach into the band wherever its socket clears the
        # bent wall (the miter fits it below the inner wall, d - t).
        corners = bend(radius=2.0, key_diameter=44.0, joint="Stepped", step_depth=3.0)
        chain = self.rectangle()
        bar = unfold(chain, corners)

        self.solid(bar)
        along = (-2.0 + (DEPTH - 3.0 - 2.0 - T) / math.cos(math.radians(45))) / 2
        KeyRoomUnfoldTest.assertKeyAt(self, bar, d=44.0, r=2.0, along=along)
        self.assertRefused(
            "The key does not fit in the notch between Profile and Profile001: make it smaller.",
            chain,
            replace(corners, step_depth=4.1),
        )
        self.solid(unfold(chain, replace(corners, joint="Miter")))

    def test_step_depth_outside_its_limits_is_refused(self):
        # S5: at least the wall thickness, under half the depth (rounded down to 0.1 mm) and above the relief: t + r
        # while its kept discs leave the top of its rectangle, lower where they overlap.
        chain = self.rectangle()
        message = "The step depth of the corner between Profile and Profile001 must be between 2 and 24.9 mm."
        for step in (1.9, 25.0, 24.95):
            with self.subTest(step=step):
                self.assertRefused(message, chain, bend(joint="Stepped", step_depth=step))
        self.assertRefused(
            "The step depth of the corner between Profile001 and Profile002 must be between 2 and 24.9 mm.",
            chain,
            [STEEL, bend(joint="Stepped", step_depth=1.0), STEEL],
        )
        for step in (2.0, 24.9):
            with self.subTest(step=step):
                self.solid(unfold(chain, bend(joint="Stepped", step_depth=step, **PLAIN)))
        # r = 30: the discs (radius 30 at u = 0 and u = BA = 48.4) overlap, so the relief only reaches
        # v = 32 - sqrt(30^2 - 24.2^2) = 14.3: half the depth limits the step, not t + r = 32.
        self.solid(unfold(chain, bend(radius=30.0, joint="Stepped", step_depth=24.9, **PLAIN)))
        # r = 60: the bend axis (v = 62) is past the inner wall; the relief reaches 62 - sqrt(60^2 - 47.75^2) = 25.67,
        # so s <= 50 - 25.67.
        self.assertRefused(
            "The step depth of the corner between Profile and Profile001 must be between 2 and 24.3 mm.",
            chain,
            bend(radius=60.0, joint="Stepped", step_depth=24.4),
        )
        self.solid(unfold(chain, bend(radius=60.0, joint="Stepped", step_depth=24.3, **PLAIN)))
        # r = 100 (outer radius 102, the tutorial's example) with automatic K (0.5 at r / t = 50):
        # 102 - sqrt(100^2 - 79.33^2) = 41.11, so s <= 8.8.
        self.assertRefused(
            "The step depth of the corner between Profile and Profile001 must be between 2 and 8.8 mm.",
            chain,
            bend(radius=100.0, k_factor=0.0, joint="Stepped", step_depth=8.9),
        )

    def test_step_that_does_not_fit_at_the_angle_is_refused(self):
        # L8: at 30 degrees the bands overlap far along A: past s = 11.5 A's tab reaches B's side of the V.
        chain = self.chain_at(30)
        self.assertRefused(
            "The step of the corner between Profile and Profile001 does not fit at this angle: make the step depth "
            "smaller.",
            chain,
            bend(joint="Stepped", step_depth=12.0),
        )
        self.solid(unfold(chain, bend(joint="Stepped", step_depth=11.0, **PLAIN)))

    def test_automatic_step_depth_is_the_wall_or_the_outer_corner_radius_of_the_tube(self):
        # S5: 0 = automatic: the larger of the wall thickness and the outer corner radius of the tube (RadiusLarge).
        from freecad.maxproframe.unfolded_geometry import automatic_step_depth

        self.assertEqual(2.0, automatic_step_depth(2.0, 0.0))
        self.assertEqual(2.0, automatic_step_depth(2.0, 1.5))
        self.assertEqual(5.0, automatic_step_depth(2.0, 5.0))
        bottom, right, top, left = self.frame()
        chain = build_chain([bottom, right, top, left])
        for corner_radius, step in ((0.0, T), (1.5, T), (5.0, 5.0)):
            with self.subTest(corner_radius=corner_radius):
                for profile in (bottom, right, top, left):
                    profile.RadiusLarge = corner_radius
                self.doc.recompute()
                bar = unfold(chain, bend(joint="Stepped", **PLAIN))
                x_a, x_b = step_ends(90, s=step)
                for corner in bar.corners:
                    for u, kept in ((x_a - 0.1, True), (x_a + 0.1, False)):
                        self.assertEqual(kept, self.filled(bar, corner, u, DEPTH - T / 2, 0.0), (u, step))
                    v = DEPTH - step - 0.1
                    self.assertFalse(self.filled(bar, corner, -(v - R - T) + 0.1, v, SIDE_WALL), (v, step))


class SteppedOpenCornerUnfoldTest(UnfoldFixture):
    """odd/tasks/stepped-corners.md, T2: the Stepped open corner of a closed frame (S4, S5, L11). Around the virtual
    sharp of the outer faces the last segment (A) keeps its inner band over the overlap of both inner bands and ends
    before the overlap of the outer bands, which the first segment (B) covers; the side walls between keep the miter
    through the sharp."""

    def rhombus(self, open_at_60=False):
        """The rhombus open at (0, 0), a 120 degree corner, or at (300, 0), a 60 degree one."""
        bottom, right, top, left = self.frame(edges=RHOMBUS)
        return build_chain([bottom, right, top, left], open_corner=(bottom, right) if open_at_60 else None)

    @staticmethod
    def ends(g=0.0, flip=False):
        """{(v, w): (where the last segment ends, where the first one starts)} along u from the sharp of the rectangle's
        open corner: on the inner wall, the side walls in the inner band, in the middle, in the outer band, and on the
        outer wall."""
        back = (g / 2) / math.cos(math.radians(45))
        # T6: the covering band's end moves back g/2 (A's inner end, B's outer start), the other end g, from a face of
        # the covering band that stays (B's inner start from A's inner face, A's outer end from B's step face).
        inner, outer = (-(DEPTH - S) - g / 2, DEPTH + g), (-S - g, g / 2)
        if flip:
            inner, outer = (-DEPTH - g, DEPTH - S + g / 2), (-g / 2, S + g)
        return {
            (DEPTH - T / 2, 0.0): inner,
            (DEPTH - (S + T) / 2, SIDE_WALL): inner,
            (DEPTH / 2, SIDE_WALL): (-DEPTH / 2 - back, DEPTH / 2 + back),
            ((S + T) / 2, -SIDE_WALL): outer,
            (T / 2, 0.0): outer,
        }

    def assertOpenEnds(self, chain, bar, ends):
        last, first = open_frames(chain, bar.placements)
        for (v, w), (end, start) in ends.items():
            for u, kept in ((end - 0.1, True), (end + 0.1, False)):
                self.assertEqual(kept, self.filled(bar, last, u, v, w), ("last", u, v, w))
            for u, kept in ((start - 0.1, False), (start + 0.1, True)):
                self.assertEqual(kept, self.filled(bar, first, u, v, w), ("first", u, v, w))

    def test_miter_or_no_open_corner_unfolds_as_today(self):
        # S4: with Miter, or with no open corner given, the bar is today's: its ends are the segments' own tips and the
        # step settings are ignored. An open chain has no open corner: the setting is ignored there.
        chain = self.rectangle()
        today = unfold(chain, bend(**PLAIN))
        for open_corner in (None, bend(joint="Miter", step_depth=1.0, step_flip=True, clearance=1.0)):
            with self.subTest(open_corner=open_corner):
                bar = unfold(chain, bend(**PLAIN), open_corner=open_corner)
                self.assertEqual(today.length, bar.length)
                self.assertEqual(today.shape.exportBrepToString(), bar.shape.exportBrepToString())
                self.assertIsNone(check_settings(chain, bend(**PLAIN), open_corner=open_corner))
        two = build_chain(self.frame(edges=RHOMBUS[:2]))
        self.assertFalse(two.closed)
        today = unfold(two, bend(**PLAIN))
        bar = unfold(two, bend(**PLAIN), open_corner=bend(**STEPPED))
        self.assertEqual(today.length, bar.length)
        self.assertEqual(today.shape.exportBrepToString(), bar.shape.exportBrepToString())

    def test_open_corner_steps_both_bands_at_both_ends(self):
        # S4, S5: A's inner band reaches past the miter line (u = -(v + back) on A, v + back on B) to the end of the
        # overlap, B's outer band past it from the sharp; A's outer band and B's inner band end before it. With the
        # clearance the covering ends move back g/2, the others g (T6).
        chain = self.rectangle()
        for g in (0.0, 1.0):
            with self.subTest(clearance=g):
                bar = unfold(chain, bend(**PLAIN), open_corner=bend(clearance=g, **STEPPED))

                self.solid(bar)
                # From B's outer band (g/2 past the sharp) to A's (s + g short of it): the sharps are 25 mm past the
                # path ends.
                self.assertLength(developed([300, 200, 300, 200], [90] * 3) + DEPTH - S - 3 * g / 2, bar)
                self.assertOpenEnds(chain, bar, self.ends(g))
                last, first = open_frames(chain, bar.placements)
                back = (g / 2) / math.cos(math.radians(45))
                inner, outer = DEPTH - T / 2, T / 2
                self.assertTrue(self.filled(bar, last, -(inner + back) + 0.3, inner, 0.0))
                self.assertFalse(self.filled(bar, first, inner + back + 0.3, inner, 0.0))
                self.assertTrue(self.filled(bar, first, outer + back - 0.3, outer, 0.0))
                self.assertFalse(self.filled(bar, last, -(outer + back) - 0.3, outer, 0.0))

    def test_step_flip_swaps_the_ends_on_both_bands(self):
        # S5: StepFlip gives the inner overlap to the first segment and the outer one to the last; mirrored about the
        # miter line, the bar keeps its length and volume.
        chain = self.rectangle()
        normal = unfold(chain, bend(**PLAIN), open_corner=bend(**STEPPED))
        for g in (0.0, 1.0):
            with self.subTest(clearance=g):
                flipped = unfold(chain, bend(**PLAIN), open_corner=bend(clearance=g, step_flip=True, **STEPPED))

                self.solid(flipped)
                self.assertOpenEnds(chain, flipped, self.ends(g, flip=True))
                if g == 0:
                    self.assertAlmostEqual(normal.length, flipped.length, places=9)
                    self.assertAlmostEqual(normal.shape.Volume, flipped.shape.Volume, delta=1e-3)

    def test_every_cut_of_the_open_corner_is_a_cross_section_or_contains_w(self):
        # S4: through the inner and the outer wall both ends are tube cross-sections (normal along u); every other cut
        # face of the joint contains w. At 90, 120 and 60 degrees.
        for chain in (self.rectangle(), self.rhombus(), self.rhombus(open_at_60=True)):
            angle = open_corner(chain).bend_angle
            with self.subTest(angle=round(angle)):
                bar = unfold(chain, bend(**PLAIN), open_corner=bend(**STEPPED))

                self.solid(bar)
                reach = DEPTH * math.tan(math.radians(angle) / 2) + DEPTH
                for end in open_frames(chain, bar.placements):
                    through = 0
                    for normal, box in SteppedCornerUnfoldTest.local_faces(self, bar, end, (-reach, reach)):
                        if abs(normal.z) > 1 - TOLERANCE or abs(normal.y) > 1 - TOLERANCE:
                            continue  # a face of the tube walls, or a step face (normal along v)
                        self.assertAlmostEqual(0.0, normal.z, delta=TOLERANCE, msg=(normal, box))
                        if box.YMax > DEPTH - T + 0.01 or box.YMin < T - 0.01:
                            self.assertAlmostEqual(1.0, abs(normal.x), delta=TOLERANCE, msg=(normal, box))
                            through += 1
                    # The end of the inner band and the end of the outer band.
                    self.assertGreaterEqual(through, 2)

    def test_stepped_open_corner_replaces_the_end_miters_and_keeps_the_other_cuts(self):
        # S4: the stepped open corner replaces the End Miter of both ends there; a hole drilled on the mitered first
        # tube, away from the corner, stays.
        plain = unfold(self.rectangle(), bend(**PLAIN), open_corner=bend(**STEPPED))
        chain, miters = FeatureTransferTest.mitered_rectangle(self)
        mitered = miters[0]
        faces = [
            (index, face)
            for index, face in enumerate(mitered.Shape.Faces, 1)
            if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).z > 1 - 1e-9
        ]
        top_face, _ = max(faces, key=lambda item: item[1].CenterOfMass.z)
        vertex = next(
            f"Vertex{index}"
            for index, found in enumerate(mitered.Shape.Vertexes, 1)
            if found.Point.isEqual(App.Vector(300, -25, 25), 1e-6)
        )
        hole = make_drill_hole((mitered, (f"Face{top_face}",)), vertex)
        hole.OffsetAlong = 100.0
        hole.OffsetAcross = 25.0
        hole.Diameter = 10.0
        self.doc.recompute()
        self.assertEqual("Valid", hole.getStatusString())
        self.assertFalse(hole.Shape.isInside(App.Vector(200, 0, 24), TOLERANCE, True))
        chain = build_chain([segment.profile for segment in chain.segments])
        self.assertIs(hole, chain.segments[0].tip)

        bar = unfold(chain, bend(**PLAIN), open_corner=bend(**STEPPED))

        self.solid(bar)
        self.assertAlmostEqual(plain.length, bar.length, places=9)
        drilled = math.pi * 5**2 * T
        self.assertAlmostEqual(plain.shape.Volume - drilled, bar.shape.Volume, delta=1e-3)
        self.assertAlmostEqual(drilled, plain.shape.cut(bar.shape).Volume, delta=1e-3)
        self.assertAlmostEqual(0.0, bar.shape.cut(plain.shape).Volume, delta=1e-3)
        first = bar.placements[0]
        self.assertFalse(bar.shape.isInside(first.multVec(App.Vector(200, 0, 24)), TOLERANCE, True))
        self.assertTrue(bar.shape.isInside(first.multVec(App.Vector(210, 0, 24)), TOLERANCE, True))

    def test_holes_inside_the_joint_zone_stay_and_only_the_end_miters_are_replaced(self):
        # pending-followups S3b: a hole drilled on each mitered end 10 mm from the open corner's paths, inside the zone
        # the joint rebuilds, stays in the bar; only the End Miters are replaced.
        plain = unfold(self.rectangle(), bend(**PLAIN), open_corner=bend(**STEPPED))
        chain, _ = drilled_mitered_rectangle(self)

        bar = unfold(chain, bend(**PLAIN), open_corner=bend(**STEPPED))

        self.solid(bar)
        self.assertAlmostEqual(plain.length, bar.length, places=9)
        drilled = math.pi * 5**2 * T
        self.assertAlmostEqual(plain.shape.Volume - 2 * drilled, bar.shape.Volume, delta=1e-3)
        self.assertAlmostEqual(2 * drilled, plain.shape.cut(bar.shape).Volume, delta=1e-3)
        self.assertAlmostEqual(0.0, bar.shape.cut(plain.shape).Volume, delta=1e-3)
        for placement, hole, kept in (
            (bar.placements[0], (10, 0, 24), (17, 0, 24)),
            (bar.placements[-1], (0, 10, 24), (0, 17, 24)),
        ):
            self.assertFalse(bar.shape.isInside(placement.multVec(App.Vector(*hole)), TOLERANCE, True))
            self.assertTrue(bar.shape.isInside(placement.multVec(App.Vector(*kept)), TOLERANCE, True))

    def test_end_tube_the_joint_reaches_the_folded_corner_of_is_refused(self):
        # pending-followups S3c: at 90 degrees the joint cuts 50 mm into each end from the sharp (the miter plane at the
        # inner face), the folded corner at the other end of that tube 52 mm from its own sharp (its V, up to the inside
        # of the inner wall, 47 mm back from the bend start, 5 mm from the sharp): an end tube of 50 mm path (100 mm
        # outer length) is refused naming it, one of 55 mm (105 mm) unfolds into one solid.
        def frame(width, height):
            corners = ((0, 0, 0), (width, 0, 0), (width, height, 0), (0, height, 0))
            return build_chain(self.frame(edges=tuple(zip(corners, corners[1:] + corners[:1]))))

        for short, long_enough, end in (((300, 50), (300, 55), -1), ((50, 200), (55, 200), 0)):
            with self.subTest(short=short):
                chain = frame(*short)
                label = chain.segments[end].profile.Label
                message = f"{label} is too short for the stepped joint of the open corner."
                for options in ({}, dict(step_flip=True), dict(clearance=1.0)):
                    self.assertRefused(message, chain, bend(**PLAIN), open_corner=bend(**STEPPED, **options))
                self.solid(unfold(chain, bend(**PLAIN), open_corner=bend(joint="Miter")))
                self.solid(unfold(frame(*long_enough), bend(**PLAIN), open_corner=bend(**STEPPED)))

    def test_automatic_open_step_depth_is_the_wall_or_the_outer_corner_radius(self):
        # S5: 0 = automatic, as at a folded corner: the larger of the wall thickness and the tube's RadiusLarge (0).
        chain = self.rectangle()
        bar = unfold(chain, bend(**PLAIN), open_corner=bend(joint="Stepped"))

        self.solid(bar)
        self.assertLength(developed([300, 200, 300, 200], [90] * 3) + DEPTH - T, bar)

    def test_open_step_depth_outside_its_limits_is_refused(self):
        # S5: at least the wall thickness, under half the depth (rounded down to 0.1 mm); the message names the pieces
        # of the open corner, the first and the last tube.
        chain = self.rectangle()
        message = "The step depth of the corner between Profile and Profile003 must be between 2 and 24.9 mm."
        for step in (1.9, 25.0, 24.95):
            with self.subTest(step=step):
                self.assertRefused(message, chain, bend(**PLAIN), open_corner=bend(joint="Stepped", step_depth=step))
        for step in (2.0, 24.9):
            with self.subTest(step=step):
                self.solid(unfold(chain, bend(**PLAIN), open_corner=bend(joint="Stepped", step_depth=step)))

    def test_open_step_that_does_not_fit_at_the_angle_is_refused(self):
        # S5: at 60 degrees, past s = d / (2 + cos 60) = 20 the inner band of the last tube (Profile001, open at
        # (300, 0)) folds into the outer band of the first one (Profile).
        chain = self.rhombus(open_at_60=True)
        self.assertRefused(
            "The step of the corner between Profile and Profile001 does not fit at this angle: make the step depth "
            "smaller.",
            chain,
            bend(**PLAIN),
            open_corner=bend(joint="Stepped", step_depth=21.0),
        )
        self.solid(unfold(chain, bend(**PLAIN), open_corner=bend(joint="Stepped", step_depth=19.0)))

    def test_rectangle_open_corner_keeps_its_90_degree_joint(self):
        # L13: at 90 degrees the first tube's outer band starts at the sharp, flush with the last tube's outer face:
        # nothing sticks out and nothing is left open, so the bar stays as T2 made it (values measured on 6043270).
        # T6: with g = 1 the last tube's outer band ends s + g short of the sharp (not s + g/2) and the first tube's
        # inner band starts g past the last one's inner face: the bar is g/2 shorter and loses g/2 of the 108 mm2
        # band section twice (108 mm3), plus 4 - 2 sqrt(2) mm3 in both side walls: the first tube's 0.5 x 0.5 mm
        # under its band up to its new inner start, and the last tube's triangle of 0.29 mm sides past its miter, both
        # under the trims grown by g (382905.857 on 6043270).
        chain = self.rectangle()
        for options, length, volume in (
            ({}, 1183.9070781254618, 383367.5308141934),
            (dict(clearance=1.0), 1182.4070781254618, 382796.68557640095),
            (dict(step_flip=True), 1183.9070781254618, 383367.5308141934),
            (dict(step_flip=True, clearance=1.0), 1182.4070781254618, 382796.68557640095),
        ):
            with self.subTest(options=options):
                bar = unfold(chain, bend(**PLAIN), open_corner=bend(**STEPPED, **options))

                self.assertAlmostEqual(length, bar.length, places=9)
                self.assertAlmostEqual(volume, bar.shape.Volume, delta=1e-6)

    def test_outer_band_of_the_first_tube_stops_at_the_outer_face_of_the_last(self):
        # L13: away from 90 degrees the first tube's outer band starts where its cross-section still lies inside the
        # last tube's outer face plane: at the sharp at 60 degrees, s cot(60) past it at 120 degrees. The last tube's
        # outer band ends before the overlap as before (s / sin(60), s tan(60) short of the sharp) in its side walls;
        # pending-followups S3a: its outer wall steps again into the notch (``second_step``): 3.46 mm (60 degrees) and
        # 5.77 mm (120 degrees) short of the sharp instead of 4.62 and 6.93.
        for open_at_60, start, end in (
            (True, 0.0, -S / math.sin(math.radians(60))),
            (False, S / math.tan(math.radians(60)), -S * math.tan(math.radians(60))),
        ):
            chain = self.rhombus(open_at_60)
            angle = 60 if open_at_60 else 120
            for g in (0.0, 1.0):
                with self.subTest(open_at_60=open_at_60, clearance=g):
                    bar = unfold(chain, bend(**PLAIN), open_corner=bend(clearance=g, **STEPPED))

                    self.solid(bar)
                    stepped = second_step(angle, g)
                    self.assertGreater(stepped, end - g + 0.5)
                    self.assertOpenEnds(
                        chain,
                        bar,
                        {
                            (T / 2, 0.0): (stepped, start + g / 2),
                            ((S + T) / 2, SIDE_WALL): (end - g, start + g / 2),
                        },
                    )

    def test_open_corner_in_line_is_refused_when_stepped(self):
        # A closed frame open in the middle of a side: its two ends are in line, there is no corner to step.
        edges = (((0, 0, 0), (150, 0, 0)), ((150, 0, 0), (300, 0, 0))) + RECTANGLE[1:]
        profiles = self.frame(edges=edges)
        chain = build_chain(profiles, open_corner=profiles[:2])
        self.solid(unfold(chain, bend(**PLAIN), open_corner=bend(joint="Miter")))
        self.assertRefused(
            "Profile001 and Profile are in line: there is nothing to fold.",
            chain,
            bend(**PLAIN),
            open_corner=bend(**STEPPED),
        )


class TangentHingeUnfoldTest(UnfoldFixture):
    """The tangent hinge (odd/tasks/tangent-hinge.md, T1: S1 S3-S6) on the tube with rounded section edges."""

    def below_hinge(self, bar, corner, start, end, top=HINGE):
        """Volume of the bar from u = ``start`` to ``end`` of ``corner`` below v = ``top``."""
        region = Part.makeBox(end - start, top + 1.0, DEPTH + 2.0, App.Vector(start, -1.0, -DEPTH / 2 - 1.0))
        return bar.shape.common(placed(region, corner.frame)).Volume

    def assertNothingCutBelow(self, bar, corner, top=HINGE):
        """Around ``corner`` the bar below v = ``top`` holds its whole tube section, as 1 mm far before it does."""
        ba = corner.bend_allowance
        section = self.below_hinge(bar, corner, -50.0, -49.0, top)
        self.assertAlmostEqual(section * (ba + 100.0), self.below_hinge(bar, corner, -50.0, ba + 50.0, top), delta=1e-3)

    def test_hinge_height_takes_the_largest_of_the_wall_and_both_rounded_edges(self):
        # S3: h = max(t, Rs_out, t + Rs_in) with the option on and MakeFillet; t otherwise.
        for large, small, fillet, tangent, expected in (
            (5.0, 1.0, True, True, 5.0),
            (3.0, 2.0, True, True, 4.0),
            (1.0, 0.0, True, True, 2.0),
            (5.0, 1.0, False, True, 2.0),
            (5.0, 1.0, True, False, 2.0),
        ):
            profile = SimpleNamespace(RadiusLarge=large, RadiusSmall=small, MakeFillet=fillet)
            with self.subTest(large=large, small=small, fillet=fillet, tangent=tangent):
                self.assertEqual(expected, hinge_height(profile, T, tangent))

    def test_off_cuts_the_rounded_edges_below_the_hinge_as_today(self):
        # S1, S2: off (the default) the notch and the relief start at v = t, through the rounded section edges.
        chain = self.rounded_rectangle()
        bar = unfold(chain, replace(TANGENT, tangent_hinge=False))

        self.solid(bar)
        default = unfold(chain, CornerSettings(outer_radius=ROUNDED_R + T))
        self.assertAlmostEqual(default.shape.Volume, bar.shape.Volume, delta=TOLERANCE)
        for corner in bar.corners:
            self.assertAlmostEqual(T, corner.hinge_height, places=9)
            ba = corner.bend_allowance
            section = self.below_hinge(bar, corner, -50.0, -49.0)
            self.assertLess(self.below_hinge(bar, corner, -50.0, ba + 50.0), section * (ba + 100.0) - 1.0)
            for w in (SIDE_WALL, -SIDE_WALL):
                self.assertFalse(self.filled(bar, corner, ba / 2, (T + HINGE) / 2, w), w)

    def test_hinge_height_comes_from_the_rounded_edges_of_the_profile(self):
        # S3: h = max(t, Rs_out, t + Rs_in) = 4.
        bar = unfold(self.rounded_rectangle(), TANGENT)

        self.solid(bar)
        self.assertEqual([HINGE] * 3, [corner.hinge_height for corner in bar.corners])

    def test_side_wall_band_below_the_hinge_stays_through_the_bend_zone(self):
        # S4: the side wall band v in [t, h] stays over the whole bend zone u in [0, BA]; the relief cuts just above h
        # between its discs. With the key (the default) nothing of the notch, the key or the relief reaches below h.
        bar = unfold(self.rounded_rectangle(), TANGENT)

        self.solid(bar)
        for corner in bar.corners:
            ba = corner.bend_allowance
            self.assertNothingCutBelow(bar, corner)
            for w in (SIDE_WALL, -SIDE_WALL):
                for u in (0.0, ba / 4, ba / 2, 3 * ba / 4, ba):
                    for v in (T + 0.1, (T + HINGE) / 2, HINGE - 0.1):
                        self.assertTrue(self.filled(bar, corner, u, v, w), (u, v, w))
                self.assertFalse(self.filled(bar, corner, ba / 2, HINGE + 0.3, w), w)

    def test_notch_starts_at_the_hinge(self):
        # S4: the V notch (its apex, 2.6 here, is below h) starts at v = h: between its flanks it cuts from h on.
        bar = unfold(self.rounded_rectangle(), replace(TANGENT, key=False))

        h = math.radians(45)
        for corner in bar.corners:
            ba = corner.bend_allowance
            # The flanks at v = h + 5, above the relief (v <= r + t).
            v = HINGE + 5.0
            before, after = -(v - ROUNDED_R - T) * math.tan(h), ba + (v - ROUNDED_R - T) * math.tan(h)
            for w in (SIDE_WALL, -SIDE_WALL):
                self.assertFalse(self.filled(bar, corner, (before + after) / 2, v, w))
                self.assertTrue(self.filled(bar, corner, before - 0.2, v, w))
                self.assertTrue(self.filled(bar, corner, after + 0.2, v, w))
                self.assertFalse(self.filled(bar, corner, ba / 2, HINGE + 0.1, w))
                self.assertTrue(self.filled(bar, corner, ba / 2, HINGE - 0.1, w))

    def test_relief_discs_keep_r_plus_t_minus_h_less_the_clearance(self):
        # S4: the discs the relief keeps have radius r + t - h - g around each bend axis point; from there to v = h the
        # relief cuts, below h the band stays. Along a ray 30 degrees off the bent wall, clear of the V.
        chain = self.rounded_rectangle()
        a = math.radians(30)
        for g in (0.0, 0.5):
            bar = unfold(chain, replace(TANGENT, clearance=g))
            self.solid(bar)
            kept = ROUNDED_R + T - HINGE - g
            for corner in bar.corners:
                sides = (
                    ((0.0, ROUNDED_R + T), (math.sin(a), -math.cos(a))),
                    ((corner.bend_allowance, ROUNDED_R + T), (-math.sin(a), -math.cos(a))),
                )
                # (r + t - h) / cos(30 degrees) = 4.62 reaches v = h.
                for (u0, v0), (du, dv) in sides:
                    for distance, filled in ((kept - 0.3, True), (kept + 0.2, False), (4.3, False), (4.9, True)):
                        u, v = u0 + du * distance, v0 + dv * distance
                        for w in (SIDE_WALL, -SIDE_WALL):
                            self.assertEqual(filled, self.filled(bar, corner, u, v, w), (g, u, v, w, distance))

    def test_key_and_stepped_joint_unfold_with_the_hinge(self):
        # S4: the key stays above h (its lower limit) and the stepped band checks use h.
        chain = self.rounded_rectangle()
        for options in ({}, dict(clearance=0.5), dict(joint="Stepped"), dict(joint="Stepped", step_flip=True)):
            with self.subTest(options=options):
                bar = unfold(chain, replace(TANGENT, **options))
                self.solid(bar)
                for corner in bar.corners:
                    self.assertNothingCutBelow(bar, corner)

    def test_tube_without_rounded_edges_unfolds_as_with_the_option_off(self):
        # S3: a sharp tube (no radii, or radii without MakeFillet) gives h = t: the same shapes as off.
        for chain in (self.rectangle(), self.rounded_rectangle(fillet=False)):
            on, off = unfold(chain, bend(tangent_hinge=True)), unfold(chain, STEEL)
            self.solid(on)
            self.assertEqual([T] * 3, [corner.hinge_height for corner in on.corners])
            self.assertAlmostEqual(off.shape.Volume, on.shape.Volume, delta=TOLERANCE)
            self.assertAlmostEqual(0.0, on.shape.cut(off.shape).Volume, delta=TOLERANCE)
            self.assertAlmostEqual(0.0, off.shape.cut(on.shape).Volume, delta=TOLERANCE)

    def test_outer_radius_below_h_plus_t_is_refused(self):
        # S6: on, the outer radius is at least h + t = 6 (the band keeps an inside radius of at least t); off it stays
        # 2t = 4.
        chain = self.rounded_rectangle()
        message = "The outer radius of the corner between Profile and Profile001 must be between 6 and 161.8 mm."
        self.assertRefused(message, chain, replace(TANGENT, outer_radius=5.9))
        self.assertRefused(
            "The outer radius of the corner between Profile001 and Profile002 must be between 6 and 161.8 mm.",
            chain,
            [TANGENT, replace(TANGENT, outer_radius=5.9), TANGENT],
        )
        check_settings(chain, replace(TANGENT, outer_radius=5.9, tangent_hinge=False))
        self.solid(unfold(chain, replace(TANGENT, outer_radius=HINGE + T)))

    def test_off_unfolds_and_folds_the_rounded_tube_as_before_the_option(self):
        # S2: values measured before the option existed (d59f47c): outer radius 8, K 0.4, key on, clearance 0.5.
        chain = self.rounded_rectangle()
        bar = unfold(chain, replace(STEEL, outer_radius=8.0, key=True, clearance=0.5))
        self.assertAlmostEqual(371980.777237, bar.shape.Volume, delta=1e-3)
        self.assertAlmostEqual(1134.044245067, bar.length, places=6)
        self.assertEqual(108, len(bar.shape.Faces))
        self.assertAlmostEqual(369668.791859, fold_bar(chain, bar).Volume, delta=1e-3)

    def test_on_keeps_the_outer_rounded_edge_through_the_bend_zone(self):
        # S4: points just inside the outer arc of the rounded edges (centered at v = RS_OUT, |w| = depth / 2 - RS_OUT),
        # at v between t and h, stay through the whole bend zone: no cut crosses the rounded edge.
        bar = unfold(self.rounded_rectangle(), replace(TANGENT, clearance=0.5))
        radius = RS_OUT - 0.05
        for corner in bar.corners:
            ba = corner.bend_allowance
            for u in (0.0, ba / 4, ba / 2, 3 * ba / 4, ba):
                for side in (1, -1):
                    for angle in (60, 80):
                        a = math.radians(angle)
                        v = RS_OUT - radius * math.cos(a)
                        w = side * (DEPTH / 2 - RS_OUT + radius * math.sin(a))
                        self.assertTrue(self.filled(bar, corner, u, v, w), (u, v, w))


if __name__ == "__main__":
    unittest.main()
