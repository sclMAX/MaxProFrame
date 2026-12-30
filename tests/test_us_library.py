"""The Metal US library: the profiles of the USA, stored in mm like every library."""

import unittest

import FreeCAD as App

from freecad.maxproframe.library_manager import LibraryManager
from freecad.maxproframe.profile_factory import make_profile

LIBRARY = "Metal US"
STEEL = 7.85e-6  # kg/mm3
INCH = 25.4
POUND_PER_FOOT = 0.45359237 / 0.3048


class USLibraryTest(unittest.TestCase):
    def setUp(self):
        self.catalog = LibraryManager().get_all_profiles()
        self.doc = App.newDocument("USLibrary")
        self.addCleanup(App.closeDocument, self.doc.Name)

    def test_dimensions_are_those_of_the_tables_in_inches(self):
        for family, size, expected, weight in (
            ("Square Tube", "2x2x1/8", {"Height": 2, "Width": 2, "Thickness": 0.125}, 3.05),
            ("Square Tube", "1x1x16ga", {"Height": 1, "Width": 1, "Thickness": 0.065}, None),
            ("Rectangular Tube", "4x2x1/4", {"Height": 4, "Width": 2, "Thickness": 0.25}, 8.81),
            ("Round Tube", "1-1/2x14ga", {"Height": 1.5, "Thickness": 0.083}, 1.256),
            ("Steel Pipe", "1-1/2 STD", {"Height": 1.9, "Thickness": 0.145}, 2.72),
            ("Equal Angle", "1-1/2x1-1/2x1/8", {"Height": 1.5, "Width": 1.5, "Thickness": 0.125}, 1.23),
            ("Unequal Angle", "3x2x1/4", {"Height": 3, "Width": 2, "Thickness": 0.25}, 4.1),
            ("S Beam", "S4x7.7", {"Height": 4, "Width": 2.66, "Thickness": 0.193, "Flange Thickness": 0.293}, 7.7),
            ("C Channel", "C4x5.4", {"Height": 1.58, "Width": 4, "Thickness": 0.184, "Flange Thickness": 0.296}, 5.4),
        ):
            with self.subTest(size=size):
                stored = self.catalog[LIBRARY][family]["sizes"][size]
                for name, inches in expected.items():
                    self.assertAlmostEqual(float(stored[name]) / INCH, inches, places=4)
                if weight is not None:
                    self.assertAlmostEqual(float(stored["Weight"]) / POUND_PER_FOOT, weight, delta=0.006)

    def test_every_size_builds_a_section_of_its_weight(self):
        line = self.doc.addObject("Part::Line", "Line")
        line.X2, line.Y2, line.Z2 = 100, 0, 0
        self.doc.recompute()
        for family, data in self.catalog[LIBRARY].items():
            for size, stored in data["sizes"].items():
                with self.subTest(family=family, size=size):
                    (profile,) = make_profile([(line, ["Edge1"])], family, size, material=LIBRARY)
                    profile.recompute()
                    self.assertTrue(profile.isValid(), profile.getStatusString())
                    self.assertTrue(profile.Shape.isValid())
                    weight = profile.Shape.Volume / 100 * 1000 * STEEL
                    # AISC gives C3x3.5 an area that weighs 3.7 lb/ft.
                    delta = 0.05 if size == "C3x3.5" else 0.03
                    self.assertAlmostEqual(weight / float(stored["Weight"]), 1, delta=delta)
                    self.doc.removeObject(profile.Name)

    def test_the_other_libraries_keep_their_families(self):
        """A script that names no library gets what it got before."""
        others = {family for name, library in self.catalog.items() if name != LIBRARY for family in library}
        self.assertFalse(others & set(self.catalog[LIBRARY]))
