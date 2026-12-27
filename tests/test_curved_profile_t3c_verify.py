"""Bent profiles in tilted sketches, close paths and loops in space: probes of the T3c verification (S3, S4, S10, S11)."""

import itertools
import math
import os
import tempfile
import unittest

import FreeCAD as App
import Part
import test_create_profile_chains as panels
import test_profile_chain as chains

from freecad.maxproframe import profile_factory
from freecad.maxproframe.profile_pattern import BETWEEN_FACES, extent_along, global_shape, make_profile_pattern

X, Y, Z = chains.X, chains.Y, chains.Z
PIPE = {"family": "Pipe", "dims": {"height": 30.0, "thickness": 2.0}}
TILT = App.Rotation(App.Vector(1, 1, 0), 40)


def bent_wire(runs, axis=Z):
    """Edges from the origin along X, each tangent to the one before it: ("L", length) or ("R", radius, degrees, roll),
    a bend about ``axis`` turned by ``roll`` degrees about the way so far."""
    point, ahead, edges = App.Vector(), App.Vector(X), []
    for kind, size, *bend in runs:
        if kind == "L":
            edges.append(Part.makeLine(point, point + ahead * size))
            point = point + ahead * size
            continue
        angle, roll = bend
        axis = App.Rotation(ahead, roll).multVec(axis)
        about = axis if angle > 0 else -axis
        center = point + about.cross(ahead) * size
        middle, end = (App.Rotation(about, abs(angle) * part).multVec(point - center) + center for part in (0.5, 1))
        edges.append(Part.Arc(point, middle, end).toShape())
        point, ahead = end, App.Rotation(about, abs(angle)).multVec(ahead)
    return edges


class WireCase(chains.ChainCase):
    def loose(self, runs):
        path = self.doc.addObject("Part::Feature", "Loose")
        path.Shape = Part.Compound(bent_wire(runs))
        return path

    def status(self, runs, section):
        (profile,) = profile_factory.make_profile([(self.loose(runs), [])], **section)
        self.doc.recompute()
        return profile.getStatusString()


class TestTiltedArc(chains.ChainCase):
    """L21: what else reads or drives the attachment of a profile that has a BendRoll."""

    def tilted(self, rotation, curves):
        sketch = self.sketch(curves)
        sketch.Placement = App.Placement(App.Vector(), rotation)
        self.doc.recompute()
        return sketch

    def test_between_faces_moves_a_tilted_arc_along_the_edge(self):
        """The piece goes to its slot at the first recompute, straight along the edge: its bend does not change."""
        for rotation in (App.Rotation(), App.Rotation(X, 30), TILT):
            with self.subTest(rotation=rotation.toEuler()):
                normal = rotation.multVec(Z)
                sketch = self.tilted(rotation, (chains.arc(0, 0, 300, 0, 90),))
                plates = []
                for height in (-300, 300):
                    plate = self.doc.addObject("Part::Box", "Plate")
                    plate.Length, plate.Width, plate.Height = 1000, 1000, 5
                    plate.Placement = App.Placement(App.Vector(), rotation).multiply(
                        App.Placement(App.Vector(-500, -500, height), App.Rotation())
                    )
                    plates.append(plate)
                profile = self.make(sketch, chains.ANGLE)
                radius = profile.BendRadius.Value

                def face(plate, side):
                    return next(
                        f"Face{index}"
                        for index, item in enumerate(plate.Shape.Faces, 1)
                        if (item.normalAt(0, 0) - normal * side).Length < 1e-6
                    )

                edge = next(
                    f"Edge{index}"
                    for index, item in enumerate(plates[0].Shape.Edges, 1)
                    if item.tangentAt(0).cross(normal).Length < 1e-6
                )
                pattern = make_profile_pattern(
                    profile, (plates[0], edge), BETWEEN_FACES, 2, faces=((plates[0], face(plates[0], 1)), (plates[1], face(plates[1], -1)))
                )  # fmt: skip
                self.doc.recompute()
                self.assertEqual(pattern.getStatusString(), "Valid")
                low, _high = extent_along(global_shape(profile), normal)
                self.assertAlmostEqual(low - -295, pattern.Gap.Value, places=3)
                self.assertAlmostEqual(profile.BendRadius.Value, radius, places=3)

    def test_expressions_of_the_user_are_not_replaced(self):
        """One on OffsetX or RotationAngle, and one put over those of the attachment itself."""
        for prop, expression in (
            ("OffsetX", "3 mm + 4 mm"),
            ("RotationAngle", "20 + 5"),
            (".AttachmentOffset.Base.x", "12 mm"),
            (".AttachmentOffset.Rotation.Angle", "RotationAngle + 10"),
        ):
            with self.subTest(prop=prop):
                sketch = self.sketch(chains.BEND)
                profile = self.make(sketch, chains.ANGLE)
                profile.setExpression(prop, expression)
                self.doc.recompute()
                sketch.Placement = App.Placement(App.Vector(), TILT)
                self.doc.recompute()
                kept = dict(profile.ExpressionEngine).get(prop)
                refused = "Invalid" in profile.State and profile.Label in profile.getStatusString()
                self.assertTrue(kept == expression or refused, f"{prop} is now {kept}, {profile.getStatusString()}")

    def test_the_section_is_the_same_edited_or_made(self):
        """Rotation, offsets, mirror and alignment set later give the section they give at creation."""
        sketch = self.tilted(TILT, chains.S_SHAPE)
        made = self.make(
            sketch, chains.ANGLE, offset_x=7.0, offset_y=-3.0, rotation=25.0, mirror_h=True, alignment=("Left", "Top")
        )
        edited = self.make(sketch, chains.ANGLE)
        for name, value in (("AnchorX", "Left"), ("AnchorY", "Top"), ("MirrorH", True), ("OffsetY", -3.0),
                            ("RotationAngle", 25.0), ("OffsetX", 7.0)):  # fmt: skip
            setattr(edited, name, value)
        self.doc.recompute()
        self.assertEqual(edited.getStatusString(), "Valid")
        self.assertNotIn("Touched", edited.State)
        for one, other in zip(made.Shape.Vertexes, edited.Shape.Vertexes):
            self.assertLess((one.Point - other.Point).Length, 1e-5)


class TestClosePaths(WireCase):
    def coil(self, climb, turns=3):
        """A racetrack in space, each half turn ``climb`` mm above the one before it."""
        slope = math.degrees(math.asin(climb / 200))
        runs = []
        for index in range(2 * turns):
            runs += [("L", 300), ("R", 100, 180, slope * (2 if index else 1))]
        return runs

    def test_a_coil_is_refused_only_when_its_turns_overlap(self):
        # A pipe of 30: two half turns take it up by 30.4 or 28.
        self.assertEqual(self.status(self.coil(15.2), PIPE), "Valid")
        self.assertIn("crosses or overlaps itself", self.status(self.coil(14), PIPE))

    def test_legs_that_come_near_each_other(self):
        for gap, valid in ((-0.05, False), (0.05, True), (1, True)):
            slant = math.degrees(math.acos(1 - (160 - gap) / 240))
            leg = [("L", 200), ("R", 60, -slant, 0), ("R", 60, slant, 0), ("L", 50)]
            runs = [*leg, ("R", 100, 180, 0), ("L", 50), ("R", 60, slant, 0), ("R", 60, -slant, 0), ("L", 200)]
            with self.subTest(gap=gap):
                self.assertEqual(self.status(runs, chains.TUBE) == "Valid", valid)


class TestLoopInSpace(WireCase):
    """S11: six straights and six quarter turns in three planes, back to the start with the section as it left."""

    LOOP = tuple(
        itertools.chain.from_iterable((("L", 120), ("R", 40, 90, roll)) for roll in (0, 0, 90, -90, 0, 90))
    )  # fmt: skip

    def test_one_valid_solid_that_goes_through_step(self):
        for section, shells in ((chains.TUBE, 2), (chains.ANGLE, 1)):
            with self.subTest(section=section["family"]):
                profile = self.make(self.loose(self.LOOP), section)
                self.assertTrue(profile.ClosedPath)
                shape = profile.Shape
                self.assertEqual((shape.isValid(), len(shape.Solids), len(shape.Shells)), (True, 1, shells))
                self.assertAlmostEqual(shape.Volume / (self.area(section) * profile.Length.Value), 1, places=6)
                with tempfile.TemporaryDirectory() as folder:
                    name = os.path.join(folder, "loop.step")
                    shape.exportStep(name)
                    read = Part.read(name)
                self.assertEqual((read.isValid(), len(read.Solids)), (True, 1))
                self.assertAlmostEqual(read.Volume / shape.Volume, 1, places=5)

    def test_face_names_stay_after_a_size_change(self):
        for runs in (self.LOOP, (("L", 0.02), ("R", 60, 30, 0), ("L", 0.5), ("R", 60, -30, 0), ("L", 100))):
            with self.subTest(edges=len(runs)):
                profile = self.make(self.loose(runs))
                before = [(type(face.Surface), face.CenterOfMass) for face in profile.Shape.Faces]
                profile.ProfileWidth = profile.ProfileHeight = 40.4
                self.doc.recompute()
                self.assertEqual(profile.getStatusString(), "Valid")
                after = [(type(face.Surface), face.CenterOfMass) for face in profile.Shape.Faces]
                self.assertEqual([kind for kind, _ in after], [kind for kind, _ in before])
                self.assertLess(max((a - b).Length for (_, a), (_, b) in zip(after, before)), 0.5)


class TestPanelModes(panels.TestProfileChains):
    locals().update({name: None for name in dir(panels.TestProfileChains) if name.startswith("test_")})

    def test_an_excluded_edge_stays_out_as_the_mode_changes(self):
        sketch = self.sketch(*panels.BEND)
        panel = self.panel(sketch)
        self.mode(panel).setCurrentIndex(1)
        self.pick(sketch, "Edge1")
        panel.set_rotation(90)
        self.pick(sketch, "Edge2", panels.CTRL)
        panel.combo_piece_mode.setCurrentIndex(0)
        self.assertEqual(self.paths(), [["Edge1"], ["Edge3"]])
        self.assertEqual({p.Target[1][0]: p.RotationAngle for p in self.profiles()}, {"Edge1": 90, "Edge3": 0})
        self.assertTrue(panel.reject())
        self.assertEqual(self.profiles(), [])

    def test_two_paths_keep_their_values_and_ok_is_one_undo_and_redo(self):
        first = self.sketch(*panels.BEND, name="First")
        second = self.sketch(
            panels.line(1000, 0, 1300, 0), panels.arc(1300, 100, 100, -90, 0), panels.line(1400, 100, 1400, 300), name="Second"
        )  # fmt: skip
        panel = self.panel(first)
        panels.Gui.Selection.addSelection(self.doc.Name, second.Name)
        self.pick(first, "Edge2")
        panel.set_rotation(90)
        self.pick(second, "Edge2")
        sizes = panel.form_proxy.combo_size
        sizes.setCurrentIndex(sizes.currentIndex() + 2)

        def values():
            return sorted((p.Target[0].Name, len(p.Target[1]), p.SizeName, p.RotationAngle) for p in self.profiles())

        before = values()
        self.assertEqual([(value[0], value[1], value[3]) for value in before], [("First", 3, 90), ("Second", 3, 0)])
        self.assertNotEqual(before[0][2], before[1][2])
        for index in (1, 0):
            panel.combo_piece_mode.setCurrentIndex(index)
        self.assertEqual(values(), before)
        self.assertTrue(panel.accept(defer=False))
        self.doc.undo()
        self.assertEqual(self.profiles(), [])
        self.doc.redo()
        self.doc.recompute()
        self.assertEqual(values(), before)
        for profile in self.profiles():
            self.assert_valid(profile)


if __name__ == "__main__":
    unittest.main()
