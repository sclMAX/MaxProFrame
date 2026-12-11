"""A library section .FCStd is checked without FreeCAD before it is opened (library-security S4, S5).

Only native sketches are allowed: every object a Sketcher::SketchObject, no Python object, view-provider proxy or
Python extension, no link to another document, XML without DTD, entities or namespaces, and ZIP members within
library_archive's limits. FreeCAD only ever opens the copy the guard repacks from the members it validated.
"""

import io
import os
import shutil
import tempfile
import unittest
import warnings
import zipfile
from unittest.mock import patch

from freecad.maxproframe import section_asset_guard
from freecad.maxproframe.section_asset_guard import SectionAssetRefused, check_section_asset

SKETCH = '<Object type="Sketcher::SketchObject" name="Section" id="1" />'

SKETCH_DATA = """<Object name="Section" Extensions="True">
    <Extensions Count="1"><Extension type="Part::AttachExtension" name="AttachExtension"></Extension></Extensions>
    <Properties Count="1" TransientCount="0">
        <Property name="Label" type="App::PropertyString" status="134217728"><String value="Section"/></Property>
    </Properties>
</Object>"""

# FreeCAD 1.1.4 saves the sketch view provider's own TempoVis property, empty: JSON null, no module or class.
TEMPOVIS = (
    '<Property name="TempoVis" type="App::PropertyPythonObject" status="16777217">'
    '<Python value="{value}" encoded="yes" json="yes"{extra}/></Property>'
)
EMPTY_TEMPOVIS = TEMPOVIS.format(value="bnVsbA==", extra="")

GUI_PLAIN = (
    """<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="1" HasExpansion="1">
    <ViewProviderData Count="1">
        <ViewProvider name="Section" expanded="0">
            <Properties Count="2" TransientCount="0">
                """
    + EMPTY_TEMPOVIS
    + """
                <Property name="Visibility" type="App::PropertyBool" status="1"><Bool value="false"/></Property>
            </Properties>
        </ViewProvider>
    </ViewProviderData>
</Document>
"""
)

GUI_PROXY = GUI_PLAIN.replace(
    '<Property name="Visibility"',
    '<Property name="Proxy" type="App::PropertyPythonObject" status="1">'
    '<Python value="bnVsbA==" encoded="yes" module="mymod" class="ViewProvider"/></Property>'
    '<Property name="Visibility"',
)


def document(objects=SKETCH, data=SKETCH_DATA, prolog=""):
    return f"""<?xml version='1.0' encoding='utf-8'?>
{prolog}<Document SchemaVersion="4" ProgramVersion="1.1R" FileVersion="1" StringHasher="1">
    <Properties Count="0" TransientCount="0"></Properties>
    <Objects Count="1" Dependencies="1">{objects}</Objects>
    <ObjectData Count="1">{data}</ObjectData>
</Document>
"""


class SectionAssetGuardTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="mpf-asset-guard-")
        self.addCleanup(shutil.rmtree, self.root)

    def asset(self, members, name="evil.FCStd"):
        path = os.path.join(self.root, name)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # duplicate member names warn while writing
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for member, content in members:
                    archive.writestr(member, content)
        return path

    def refusal(self, path):
        with self.assertRaises(SectionAssetRefused) as caught:
            check_section_asset(path)
        message = str(caught.exception)
        self.assertIn("'evil.FCStd'", message)
        self.assertNotIn(self.root, message)
        self.assertIsInstance(caught.exception, ValueError)
        return message

    def test_a_native_sketch_passes(self):
        path = self.asset([("Document.xml", document()), ("GuiDocument.xml", GUI_PLAIN), ("Section.Shape.brp", "brep")])
        root = check_section_asset(path)
        self.assertEqual(root.tag, "Document")
        self.assertEqual(root.find("Objects/Object").get("name"), "Section")

    def test_the_refusal_names_the_asset_and_the_reason(self):
        path = self.asset([("Document.xml", document(data=SKETCH_DATA + '<Python module="os" class="system"/>'))])
        self.assertEqual(self.refusal(path), "Section asset 'evil.FCStd' was refused: contains Python objects.")

    def test_the_display_name_replaces_the_file_name(self):
        path = self.asset([("Document.xml", "")], name="inspect.FCStd")
        with self.assertRaises(SectionAssetRefused) as caught:
            check_section_asset(path, "sec_1.FCStd")
        self.assertIn("'sec_1.FCStd'", str(caught.exception))
        self.assertNotIn("inspect", str(caught.exception))

    def test_a_second_object_of_another_type_is_refused(self):
        objects = SKETCH + '<Object type="Part::Box" name="Box" id="2" />'
        message = self.refusal(self.asset([("Document.xml", document(objects))]))
        self.assertIn("contains a Part::Box object", message)

    def test_python_features_are_refused(self):
        for kind in ("App::FeaturePython", "Part::FeaturePython", "Sketcher::SketchObjectPython"):
            with self.subTest(kind=kind):
                objects = f'<Object type="{kind}" name="Section" id="1" />'
                message = self.refusal(self.asset([("Document.xml", document(objects))]))
                self.assertIn(f"contains a {kind} object", message)

    def test_a_python_element_is_refused(self):
        prop = '<Property name="Proxy" type="App::PropertyString"><Python module="os" class="system"/></Property>'
        data = SKETCH_DATA.replace("</Properties>", prop + "</Properties>")
        self.assertIn("contains Python objects", self.refusal(self.asset([("Document.xml", document(data=data))])))

    def test_a_python_object_property_is_refused(self):
        prop = '<Property name="Proxy" type="App::PropertyPythonObject" status="1"/>'
        data = SKETCH_DATA.replace("</Properties>", prop + "</Properties>")
        self.assertIn("contains Python objects", self.refusal(self.asset([("Document.xml", document(data=data))])))

    def test_a_python_extension_is_refused(self):
        data = SKETCH_DATA.replace("Part::AttachExtension", "App::GroupExtensionPython")
        self.assertIn("contains Python objects", self.refusal(self.asset([("Document.xml", document(data=data))])))

    def test_a_python_view_provider_proxy_is_refused(self):
        path = self.asset([("Document.xml", document()), ("GuiDocument.xml", GUI_PROXY)])
        self.assertIn("contains Python objects", self.refusal(path))

    def test_a_tempovis_holding_an_object_is_refused(self):
        """Only the empty TempoVis of a sketch saved outside edit mode passes; a class or any value is refused."""
        for tempovis in (
            TEMPOVIS.format(value="bnVsbA==", extra=' module="Show.TempoVis" class="TempoVis"'),
            TEMPOVIS.format(value="eyJhIjogMX0=", extra=""),
            EMPTY_TEMPOVIS.replace('name="TempoVis"', 'name="Proxy"'),
            EMPTY_TEMPOVIS.replace("</Property>", '<Python value="bnVsbA==" encoded="yes" json="yes"/></Property>'),
        ):
            with self.subTest(tempovis=tempovis):
                gui = GUI_PLAIN.replace(EMPTY_TEMPOVIS, tempovis)
                path = self.asset([("Document.xml", document()), ("GuiDocument.xml", gui)])
                self.assertIn("contains Python objects", self.refusal(path))

    def test_a_document_without_objects_is_refused(self):
        message = self.refusal(self.asset([("Document.xml", document(objects="", data=""))]))
        self.assertIn("contains no sketch", message)

    def test_a_missing_document_is_refused(self):
        message = self.refusal(self.asset([("GuiDocument.xml", GUI_PLAIN)]))
        self.assertIn("no Document.xml", message)

    def test_dtd_and_entities_are_refused(self):
        bomb = '<!DOCTYPE lolz [<!ENTITY lol "lol">]>\n'
        for members in (
            [("Document.xml", document(prolog=bomb))],
            [("Document.xml", document()), ("GuiDocument.xml", GUI_PLAIN.replace("<Document", bomb + "<Document"))],
        ):
            with self.subTest(member=members[-1][0]):
                message = self.refusal(self.asset(members))
                self.assertIn(f"{members[-1][0]} is malformed or declares a DTD or entities", message)

    def test_a_member_over_the_size_limit_is_refused_before_it_is_read(self):
        path = self.asset([("Document.xml", document()), ("Section.Shape.brp", b"0" * (1024 * 1024 + 1))])
        with (
            patch.object(section_asset_guard, "MAX_MEMBER_BYTES", 1024 * 1024),
            patch.object(zipfile.ZipFile, "read", side_effect=AssertionError("unbounded read")),
        ):
            message = self.refusal(path)
        self.assertIn("member Section.Shape.brp is larger than 1 MiB", message)

    def test_the_default_member_limit_is_the_library_archive_one(self):
        from freecad.maxproframe import library_archive

        self.assertEqual(section_asset_guard.MAX_MEMBER_BYTES, library_archive.MAX_MEMBER_BYTES)
        self.assertEqual(section_asset_guard.MAX_MEMBER_BYTES, 64 * 1024 * 1024)
        self.assertEqual(section_asset_guard.MAX_MEMBERS, library_archive.MAX_MEMBERS)
        self.assertEqual(section_asset_guard.MAX_EXPANDED_BYTES, library_archive.MAX_EXPANDED_BYTES)

    def test_too_many_members_are_refused(self):
        members = [("Document.xml", document())] + [(f"extra{index}.txt", "x") for index in range(3)]
        with patch.object(section_asset_guard, "MAX_MEMBERS", 3):
            self.assertIn("more than 3 archive members", self.refusal(self.asset(members)))

    def test_a_total_over_the_expanded_limit_is_refused(self):
        members = [("Document.xml", document())] + [(f"part{index}.brp", b"0" * 1024 * 1024) for index in range(2)]
        with patch.object(section_asset_guard, "MAX_EXPANDED_BYTES", 2 * 1024 * 1024):
            self.assertIn("archive expands to more than 2 MiB", self.refusal(self.asset(members)))

    def test_a_duplicated_member_is_refused(self):
        path = self.asset([("Document.xml", document()), ("Document.xml", document())])
        self.assertIn("member Document.xml is duplicated, encrypted or uses", self.refusal(path))

    def test_document_xml_must_be_the_first_member(self):
        """FreeCAD reads the first ZIP entry as the document, whatever its name."""
        evil = document('<Object type="App::FeaturePython" name="Evil" id="1" />', data="")
        for members, reason in (
            ([("Evil.xml", evil), ("Document.xml", document())], "Document.xml is not the first archive member"),
            ([("document.xml", evil)], "no Document.xml"),
            ([("Document.xml", document()), ("document.xml", evil)], "member document.xml is duplicated"),
            (
                [("Document.xml", document()), ("GuiDocument.xml", GUI_PLAIN), ("GUIDOCUMENT.XML", GUI_PROXY)],
                "member GUIDOCUMENT.XML is duplicated",
            ),
        ):
            with self.subTest(members=[name for name, _ in members]):
                self.assertIn(reason, self.refusal(self.asset(members)))

    def test_data_before_the_archive_is_refused(self):
        """Python zipfile skips bytes before the archive; FreeCAD reads them as the first entry."""
        evil = io.BytesIO()
        with zipfile.ZipFile(evil, "w") as archive:
            archive.writestr("Document.xml", document('<Object type="Part::Box" name="Box" id="1" />', data=""))
        path = self.asset([("Document.xml", document())])
        with open(path, "rb") as handle:
            valid = handle.read()
        with open(path, "wb") as handle:
            handle.write(evil.getvalue() + valid)
        self.assertIn("data precedes the first archive member", self.refusal(path))

    def test_a_local_name_differing_from_the_directory_is_refused(self):
        """FreeCAD reads the local headers: a GuiDocument.xml listed under another name would be applied unchecked."""
        path = self.asset([("Document.xml", document()), ("GuiDocument.xml", GUI_PROXY)])
        with open(path, "rb") as handle:
            data = handle.read()
        cut = data.rindex(b"GuiDocument.xml")  # the central directory record comes after the local header
        with open(path, "wb") as handle:
            handle.write(data[:cut] + b"Gui_ocument.xml" + data[cut + len(b"GuiDocument.xml") :])
        self.assertIn("member Gui_ocument.xml has another name in its local header", self.refusal(path))

    def test_namespaced_elements_are_refused(self):
        """FreeCAD matches the bare element name, ElementTree sees '{urn:x}Object': no namespace is read."""
        box = '<n:Object xmlns:n="urn:x" type="Part::Box" name="Box" id="2" />'
        for members in (
            [("Document.xml", document(SKETCH + box))],
            [("Document.xml", document().replace("<Document ", '<Document xmlns="urn:x" '))],
            [("Document.xml", document().replace("<Document ", '<Document xmlns:n="urn:x" '))],
            [("Document.xml", document().replace('id="1"', 'n:id="1" xmlns:n="urn:x"'))],
            [
                ("Document.xml", document()),
                ("GuiDocument.xml", GUI_PLAIN.replace("<ViewProvider ", '<ViewProvider xmlns="urn:x" ')),
            ],
        ):
            with self.subTest(member=members[-1][0], text=members[-1][1][-300:]):
                self.assertIn(f"{members[-1][0]} uses XML namespaces", self.refusal(self.asset(members)))

    def test_links_to_other_documents_are_refused(self):
        xlink = (
            '<Property name="Evil" type="App::PropertyXLink{}" status="1">'
            '<XLink file="evil_target.FCStd" name="Box"/></Property>'
        )
        engine = (
            '<Property name="ExpressionEngine" type="App::PropertyExpressionEngine" status="1">'
            '<ExpressionEngine count="0"><XLinks count="1" docs="1"><DocMap name="t" label="t" index="0"/>'
            '<XLink file="evil_target.FCStd" name="Box"/></XLinks></ExpressionEngine></Property>'
        )
        for prop in (xlink.format(""), xlink.format("Sub"), xlink.format("SubList"), xlink.format("List"), engine):
            with self.subTest(prop=prop):
                data = SKETCH_DATA.replace("</Properties>", prop + "</Properties>")
                path = self.asset([("Document.xml", document(data=data))])
                self.assertIn("links to other documents", self.refusal(path))

    def test_the_repacked_copy_holds_only_the_validated_members_document_first(self):
        data = SKETCH_DATA.replace(
            "</Properties>",
            '<Property name="Shape" type="Part::PropertyPartShape"><Part file="Section.Shape.brp"/></Property>'
            '<Property name="Map" type="Part::PropertyPartShape"><ElementMap2 file="Section.Shape.Map.txt"/></Property>'
            "</Properties>",
        )
        gui = GUI_PLAIN.replace(
            "</Properties>",
            '<Property name="LineColorArray" type="App::PropertyColorList"><ColorList file="LineColorArray"/></Property>'
            "</Properties>",
        )
        members = [
            ("Document.xml", document(data=data)),
            ("Section.Shape.brp", b"brep"),
            ("Section.Shape.Map.txt", b"map"),
            ("Unreferenced.brp", b"other"),
            ("GuiDocument.xml", gui),
            ("thumbnails/Thumbnail.png", b"png"),
            ("LineColorArray", b"colors"),
        ]
        path = self.asset(members)
        with open(path, "rb") as handle:
            original = handle.read()
        with section_asset_guard.repacked_section_asset(path) as repacked:
            directory = os.path.dirname(repacked)
            self.assertNotEqual(os.path.realpath(directory), os.path.realpath(self.root))
            self.assertEqual(os.path.basename(repacked), "evil.FCStd")
            with zipfile.ZipFile(repacked) as archive:
                infos = archive.infolist()
                self.assertEqual(
                    [info.filename for info in infos],
                    ["Document.xml", "Section.Shape.brp", "Section.Shape.Map.txt", "GuiDocument.xml", "LineColorArray"],
                )
                self.assertEqual(infos[0].header_offset, 0)
                kept = dict(members)
                for info in infos:
                    expected = kept[info.filename]
                    self.assertEqual(archive.read(info), expected.encode() if isinstance(expected, str) else expected)
        self.assertFalse(os.path.exists(directory))
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), original)

    def test_a_refused_asset_leaves_no_repacked_copy(self):
        made = []
        real_mkdtemp = tempfile.mkdtemp

        def mkdtemp(*args, **kwargs):
            made.append(real_mkdtemp(*args, **kwargs))
            return made[-1]

        path = self.asset([("Document.xml", document('<Object type="Part::Box" name="Box" id="1" />'))])
        with (
            patch.object(section_asset_guard.tempfile, "mkdtemp", side_effect=mkdtemp),
            self.assertRaises(SectionAssetRefused),
            section_asset_guard.repacked_section_asset(path),
        ):
            self.fail("a refused asset was repacked")
        self.assertTrue(all(not os.path.exists(directory) for directory in made))

    def test_a_file_that_is_not_an_archive_is_refused(self):
        path = os.path.join(self.root, "evil.FCStd")
        with open(path, "wb") as handle:
            handle.write(b"not a zip")
        self.assertIn("not a valid FCStd archive", self.refusal(path))


if __name__ == "__main__":
    unittest.main()
