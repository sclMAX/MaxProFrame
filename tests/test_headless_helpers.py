"""Probes of the reference helpers, and refusals that leave the document as it was (T2 verify L8, T2b).

``resolve_object``, ``check_subelement`` and ``check_choice`` read the (object Name, "Edge3") references of the
factories. A ``populate_ids`` or ``make_interlock`` call refused with ValueError writes no ID, adds no object and
changes no group.
"""

import sys
import unittest
from unittest.mock import Mock

import FreeCAD as App
from test_headless_factories import _builders

from freecad.maxproframe._utils import (
    check_choice,
    check_subelement,
    get_profiles_and_links_from_document,
    resolve_object,
)
from freecad.maxproframe.populate_ids import add_link_properties, populate_ids

NOT_AN_OBJECT = "Expected a document object or its Name, got "


class ReferenceProbe(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("HeadlessHelpers")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        self.box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()

    def refused(self, call):
        with self.assertRaises(ValueError) as caught:
            call()
        return str(caught.exception)


class ResolveObjectTest(ReferenceProbe):
    def test_an_object_or_a_stand_in_is_returned_as_given(self):
        stand_in = Mock()
        self.assertIs(stand_in, resolve_object(stand_in))
        self.assertIs(self.box, resolve_object(self.box, self.doc))

    def test_a_name_is_looked_up_in_the_document(self):
        self.assertIs(self.box, resolve_object("Box", self.doc))

    def test_a_label_resolves(self):
        self.box.Label = "MyBox"

        self.assertIs(self.box, resolve_object("MyBox", self.doc))

    def test_a_name_wins_over_another_objects_label(self):
        self.box.Label = "Crate"
        other = self.doc.addObject("Part::Box", "Other")
        other.Label = "Box"

        self.assertIs(self.box, resolve_object("Box", self.doc))
        self.assertIs(other, resolve_object("Other", self.doc))

    def test_a_label_two_objects_share_is_refused_naming_both(self):
        params = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        before = params.GetBool("DuplicateLabels", False)
        params.SetBool("DuplicateLabels", True)
        self.addCleanup(params.SetBool, "DuplicateLabels", before)
        other = self.doc.addObject("Part::Box", "Other")
        self.box.Label = other.Label = "Twin"
        self.assertEqual(["Twin", "Twin"], [self.box.Label, other.Label])

        message = self.refused(lambda: resolve_object("Twin", self.doc))

        self.assertEqual(
            f"Label 'Twin' names 2 objects in document '{self.doc.Name}': Box ('Twin'), Other ('Twin'). "
            "Pass one of their Names.",
            message,
        )

    def test_a_miss_names_the_objects_by_name_and_label(self):
        self.box.Label = "MyBox"

        message = self.refused(lambda: resolve_object("MyBx", self.doc))

        self.assertEqual(
            f"No object named or labelled 'MyBx' in document '{self.doc.Name}'. Valid: Box ('MyBox')", message
        )

    def test_none_a_number_or_bytes_is_no_reference(self):
        for ref in (None, 3, 2.5, b"Box"):
            with self.subTest(ref=ref):
                message = self.refused(lambda ref=ref: resolve_object(ref, self.doc))
                self.assertEqual(f"{NOT_AN_OBJECT}{type(ref).__name__}: {ref!r}", message)


class CheckSubelementTest(ReferenceProbe):
    def part_holding_the_box(self):
        part = self.doc.addObject("App::Part", "Assembly")
        part.addObject(self.box)
        self.doc.recompute()
        return part

    def test_a_path_through_a_link_to_a_part_names_the_element_it_ends_at(self):
        link = self.doc.addObject("App::Link", "AssemblyLink")
        link.LinkedObject = self.part_holding_the_box()
        self.doc.recompute()

        self.assertEqual("Box.Edge3", check_subelement(link, "Box.Edge3", "Edge"))

    def test_an_edge_out_of_range_names_the_valid_range(self):
        message = self.refused(lambda: check_subelement(self.box, "Edge13", "Edge"))

        self.assertEqual("'Edge13' is not an edge of Box. Valid: Edge1..Edge12", message)

    def test_a_path_to_no_sub_object_is_named(self):
        part = self.part_holding_the_box()

        message = self.refused(lambda: check_subelement(part, "Nope.Edge3", "Edge"))

        self.assertEqual("'Nope.Edge3': Assembly has no sub-object 'Nope'.", message)

    def test_an_element_name_in_lower_case_is_refused(self):
        message = self.refused(lambda: check_subelement(self.box, "edge3"))

        self.assertEqual(
            "'edge3' is not a sub-element of Box. Valid: Face1..Face6, Edge1..Edge12, Vertex1..Vertex8", message
        )

    def test_an_object_not_recomputed_yet_asks_for_a_recompute(self):
        fresh = self.doc.addObject("Part::Box", "Fresh")

        message = self.refused(lambda: check_subelement(fresh, "Edge1", "Edge"))

        self.assertEqual("Fresh has no shape to take 'Edge1' from: recompute it first.", message)


class CheckChoiceTest(unittest.TestCase):
    def test_a_valid_choice_is_returned_and_an_unknown_one_lists_the_options(self):
        self.assertEqual("XY", check_choice("XY", ("XY", "XZ", "YZ"), "plane"))
        with self.assertRaises(ValueError) as caught:
            check_choice("xy", ("XY", "XZ", "YZ"), "plane")

        self.assertEqual("Unknown plane 'xy'. Valid: XY, XZ, YZ", str(caught.exception))


class PopulateIdsTest(unittest.TestCase):
    """Refused inputs write no ID; start_at reads the first value of a kind only when that kind gets IDs."""

    def setUp(self):
        self.doc, self.path, self.bottom, self.right = _builders()["frame"]("HeadlessHelpersIds")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        self.link = self.doc.addObject("App::Link", "Plain")
        self.link.LinkedObject = self.path
        add_link_properties(self.link)
        self.bottom.PID, self.right.PID, self.link.PID = "7", "8", "L1"

    def pids(self):
        return [obj.PID for obj in (self.bottom, self.right, self.link)]

    def populate(self, profiles, links, numbering_type="all_numbers", scheme="fill_document", **kwargs):
        doc_profiles, doc_links = get_profiles_and_links_from_document(doc=self.doc)
        populate_ids(
            profiles, links, doc_profiles, doc_links, numbering_type, False, False, False, False, scheme, **kwargs
        )

    def test_refused_inputs_leave_every_id_unchanged(self):
        cases = {
            "letter prefix": (
                {"numbering_type": "all_letters", "profiles_prefix": "P"},
                "The profiles prefix 'P' cannot end in a letter when its IDs use letters.",
            ),
            "count prefix": (
                {"profiles_prefix": "P x"},
                'The profiles prefix \'P x\' cannot end in " x" when its IDs use numbers: "P x" + "3" reads back as '
                "P with a count of 3.",
            ),
            "start letter": (
                {"numbering_type": "all_letters", "scheme": "start_at", "start_letter": "1"},
                "start letter must be letters A-Z, such as A or AA, got '1'",
            ),
            "start number": (
                {"scheme": "start_at", "start_number": "x"},
                "start number must be a whole number ≥ 1, got 'x'",
            ),
            "start number zero": (
                {"scheme": "start_at", "start_number": "0"},
                "start number must be a whole number ≥ 1, got '0'",
            ),
            "start number of the links": (
                {"numbering_type": "letters_for_profiles_number_for_links", "scheme": "start_at", "start_number": "0"},
                "start number must be a whole number ≥ 1, got '0'",
            ),
            "numbering type": (
                {"numbering_type": "numbers"},
                "Unknown numbering type 'numbers'. Valid: all_numbers, all_letters, "
                "number_for_profiles_letters_for_links, letters_for_profiles_number_for_links",
            ),
        }
        names = [obj.Name for obj in self.doc.Objects]
        for case, (kwargs, expected) in cases.items():
            with self.subTest(case=case):
                with self.assertRaises(ValueError) as caught:
                    self.populate([self.bottom, self.right], [self.link], **kwargs)
                self.assertEqual(expected, str(caught.exception))
                self.assertEqual(["7", "8", "L1"], self.pids())
                self.assertEqual(names, [obj.Name for obj in self.doc.Objects])

    def test_start_at_with_mixed_modes_ignores_the_first_value_of_a_kind_with_nothing_selected(self):
        for letter in ("A", "", "1"):
            with self.subTest(letter=letter):
                self.populate(
                    [self.bottom, self.right],
                    [],
                    "number_for_profiles_letters_for_links",
                    "start_at",
                    start_number="5",
                    start_letter=letter,
                )
                self.assertEqual(["5", "6", "L1"], self.pids())
        for number in ("1", "0", "x"):
            with self.subTest(number=number):
                self.populate(
                    [],
                    [self.link],
                    "number_for_profiles_letters_for_links",
                    "start_at",
                    start_number=number,
                    start_letter="c",
                )
                self.assertEqual(["5", "6", "C"], self.pids())


class IdGeneratorStartTest(unittest.TestCase):
    """IdGenerator holds the start-value rule populate_ids applies: one rule, one message (L11 R2-002)."""

    def test_a_first_value_that_is_no_id_raises_the_populate_ids_message(self):
        from freecad.maxproframe.populate_ids import IdGenerator

        cases = {
            ("number", "0"): "start number must be a whole number ≥ 1, got '0'",
            ("number", "x"): "start number must be a whole number ≥ 1, got 'x'",
            ("number", True): "start number must be a whole number ≥ 1, got True",
            ("letter", "1"): "start letter must be letters A-Z, such as A or AA, got '1'",
            ("letter", ""): "start letter must be letters A-Z, such as A or AA, got ''",
        }
        for (mode, value), message in cases.items():
            with self.subTest(mode=mode, value=value):
                with self.assertRaises(ValueError) as caught:
                    IdGenerator(set(), mode, "start_at", value)
                self.assertEqual(message, str(caught.exception))

    def test_a_valid_first_value_starts_the_numbering(self):
        # Pinning: the forms populate_ids already accepts.
        from freecad.maxproframe.populate_ids import IdGenerator

        for mode, value, first in (("number", " 7 ", "7"), ("number", 7, "7"), ("letter", " c ", "C")):
            with self.subTest(mode=mode, value=value):
                self.assertEqual(first, IdGenerator(set(), mode, "start_at", value).next())


class InterlockRefusalTest(unittest.TestCase):
    """make_interlock refused inside an App::Part: no object, no Part member and no Interlocks entry is left."""

    def setUp(self):
        from freecad.maxproframe.folded_bar import make_folded_bar
        from freecad.maxproframe.unfolded_geometry import CornerSettings

        self.doc, path, self.bottom, self.right = _builders()["frame"]("HeadlessHelpersInterlock")
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        self.part = self.doc.addObject("App::Part", "Frame")
        for obj in (path, self.bottom, self.right):
            self.part.addObject(obj)
        self.bar = make_folded_bar(
            [self.bottom, self.right], CornerSettings(outer_radius=5.0, k_factor=0.4, key=False), doc=self.doc
        )
        self.doc.recompute()

    def state(self):
        return (
            sorted(obj.Name for obj in self.doc.Objects),
            sorted(obj.Name for obj in self.part.Group),
            [obj.Name for obj in self.bar.Interlocks],
        )

    def test_an_unknown_property_or_value_leaves_the_document_and_the_part_unchanged(self):
        from freecad.maxproframe.interlock import make_interlock

        self.assertIn(self.bar, self.part.Group)
        before = self.state()
        for values, expected in (
            ({"Colour": "Red"}, "Unknown Interlock property 'Colour'. Closest: "),
            ({"Kind": "Dovetail"}, "Unknown Kind 'Dovetail'. Valid: Fingers, Tabs"),
        ):
            with self.subTest(values=values):
                with self.assertRaises(ValueError) as caught:
                    make_interlock(self.bar, self.bottom, self.right, doc=self.doc, **values)
                self.assertTrue(str(caught.exception).startswith(expected), str(caught.exception))
                self.assertEqual(before, self.state())


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
