"""A library section .FCStd is checked without FreeCAD before it is opened (library-security S4, S5).

Only native sketches are allowed: every object a Sketcher::SketchObject, no Python object or Python extension, no
link to another document, a UTF-8 Document.xml without DTD, entities or namespaces, and ZIP members within
library_archive's limits. FreeCAD only ever opens the copy the guard repacks from the members it validated; the view
provider data (GuiDocument.xml) is never copied. A file that cannot be read is an OSError, not a refusal.
"""

import errno
import io
import os
import shutil
import sys
import tempfile
import unittest
import warnings
import xml.etree.ElementTree as ElementTree
import zipfile
from unittest.mock import patch
from xml.parsers import expat

from freecad.maxproframe import safe_xml, section_asset_guard
from freecad.maxproframe.section_asset_guard import SectionAssetRefused, SectionAssetUnreadable, check_section_asset

SKETCH = '<Object type="Sketcher::SketchObject" name="Section" id="1" />'

SKETCH_DATA = """<Object name="Section" Extensions="True">
    <Extensions Count="1"><Extension type="Part::AttachExtension" name="AttachExtension"></Extension></Extensions>
    <Properties Count="1" TransientCount="0">
        <Property name="Label" type="App::PropertyString" status="134217728"><String value="Section"/></Property>
    </Properties>
</Object>"""

# FreeCAD 1.1.4 saves the sketch view provider's own TempoVis property as a Python object holding JSON null.
GUI_PLAIN = """<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="1" HasExpansion="1">
    <ViewProviderData Count="1">
        <ViewProvider name="Section" expanded="0">
            <Properties Count="2" TransientCount="0">
                <Property name="TempoVis" type="App::PropertyPythonObject" status="16777217">
                    <Python value="bnVsbA==" encoded="yes" json="yes"/>
                </Property>
                <Property name="Visibility" type="App::PropertyBool" status="1"><Bool value="false"/></Property>
            </Properties>
        </ViewProvider>
    </ViewProviderData>
</Document>
"""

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

    def test_gui_document_is_neither_read_nor_copied(self):
        """No caller needs view-provider data: GuiDocument.xml, whatever it holds, never reaches FreeCAD."""
        bomb = '<!DOCTYPE lolz [<!ENTITY lol "lol">]>\n'
        for gui in (
            GUI_PROXY,
            GUI_PLAIN.replace("<Document", bomb + "<Document"),
            GUI_PLAIN.replace("<ViewProvider ", '<ViewProvider xmlns="urn:x" '),
            GUI_PLAIN[:-40],
        ):
            with self.subTest(gui=gui[-120:]):
                path = self.asset([("Document.xml", document()), ("GuiDocument.xml", gui)])
                with section_asset_guard.repacked_section_asset(path) as repacked:
                    with zipfile.ZipFile(repacked) as archive:
                        self.assertEqual(archive.namelist(), ["Document.xml"])

    def test_a_document_without_objects_is_refused(self):
        message = self.refusal(self.asset([("Document.xml", document(objects="", data=""))]))
        self.assertIn("contains no sketch", message)

    def test_a_missing_document_is_refused(self):
        message = self.refusal(self.asset([("GuiDocument.xml", GUI_PLAIN)]))
        self.assertIn("no Document.xml", message)

    def test_dtd_and_entities_are_refused(self):
        bomb = '<!DOCTYPE lolz [<!ENTITY lol "lol">]>\n'
        message = self.refusal(self.asset([("Document.xml", document(prolog=bomb))]))
        self.assertIn("Document.xml is malformed or declares a DTD or entities", message)

    def test_a_document_that_is_not_utf8_is_refused(self):
        """FreeCAD writes UTF-8; another encoding could hide text from a byte-level reader."""
        declared = document().replace("encoding='utf-8'", "encoding='{}'")
        undeclared = document().replace("<?xml version='1.0' encoding='utf-8'?>\n", "")
        for data in (
            declared.format("iso-8859-1").encode("latin-1"),
            declared.format("UTF-16").encode("ascii"),
            declared.format("utf-16").encode("utf-16"),
            declared.format("utf-32").encode("utf-32"),
            undeclared.encode("utf-16-le"),
            undeclared.encode("utf-8").replace(b"Section", b"Secci\xf3n"),
        ):
            with self.subTest(data=data[:24]):
                self.assertIn("Document.xml is not UTF-8", self.refusal(self.asset([("Document.xml", data)])))
        for data in (declared.format("UTF-8"), declared.format("utf8"), undeclared, "\ufeff" + document()):
            with self.subTest(data=data[:24]):
                self.assertEqual(check_section_asset(self.asset([("Document.xml", data)])).tag, "Document")

    def test_every_parse_failure_is_a_refusal(self):
        truncated = document()[:-20]
        backends = [("stdlib", patch.dict(sys.modules, {"defusedxml": None, "defusedxml.ElementTree": None}))]
        try:
            import defusedxml.ElementTree  # noqa: F401 - only probes whether the defusedxml backend runs here
        except ImportError:
            pass
        else:
            backends.append(("defusedxml", patch.dict(sys.modules, {})))
        for name, backend in backends:
            with backend, self.subTest(backend=name):
                message = self.refusal(self.asset([("Document.xml", truncated)]))
                self.assertIn("Document.xml is malformed", message)
        path = self.asset([("Document.xml", document())])
        for error in (
            ElementTree.ParseError("no element found"),
            SyntaxError("no element found"),
            expat.ExpatError("no element found"),
            UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"),
            ValueError("XML not read"),
            RuntimeError("parser failure"),
        ):
            with self.subTest(error=type(error).__name__), patch.object(safe_xml, "fromstring", side_effect=error):
                self.assertIn("Document.xml is malformed", self.refusal(path))

    def test_a_member_over_the_size_limit_is_refused_before_it_is_read(self):
        path = self.asset([("Document.xml", document()), ("Section.Shape.brp", b"0" * (1024 * 1024 + 1))])
        with (
            patch.object(section_asset_guard, "MAX_MEMBER_BYTES", 1024 * 1024),
            patch.object(zipfile.ZipFile, "open", side_effect=AssertionError("member read before its size check")),
        ):
            message = self.refusal(path)
        self.assertIn("member Section.Shape.brp is larger than 1 MiB", message)

    def test_a_member_inflating_past_its_declared_size_is_refused(self):
        """The bytes actually read are counted: a stream longer than the header declares is refused too."""
        data = SKETCH_DATA.replace(
            "</Properties>",
            '<Property name="Shape" type="Part::PropertyPartShape"><Part file="Section.Shape.brp"/></Property>'
            "</Properties>",
        )
        path = self.asset([("Document.xml", document(data=data)), ("Section.Shape.brp", b"0" * 1024)])
        real_open = zipfile.ZipFile.open

        def inflating_open(archive, member, *args, **kwargs):
            name = member if isinstance(member, str) else member.filename
            if name == "Section.Shape.brp":
                return io.BytesIO(b"0" * (2 * 1024 * 1024))
            return real_open(archive, member, *args, **kwargs)

        with (
            patch.object(section_asset_guard, "MAX_MEMBER_BYTES", 1024 * 1024),
            patch.object(zipfile.ZipFile, "open", inflating_open),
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
        """FreeCAD reads the local headers: a member listed under another name would be read unchecked."""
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
        ):
            with self.subTest(text=members[-1][1][-300:]):
                self.assertIn("Document.xml uses XML namespaces", self.refusal(self.asset(members)))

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
            '<Property name="LineColorArray" type="App::PropertyColorList">'
            '<ColorList file="LineColorArray"/></Property>'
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
                    [info.filename for info in infos], ["Document.xml", "Section.Shape.brp", "Section.Shape.Map.txt"]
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
        self.assertNotEqual(made, [])
        self.assertTrue(all(not os.path.exists(directory) for directory in made))

    def unreadable(self, path):
        with self.assertRaises(SectionAssetUnreadable) as caught:
            check_section_asset(path)
        self.assertIsInstance(caught.exception, OSError)
        self.assertNotIsInstance(caught.exception, SectionAssetRefused)
        self.assertNotIn(self.root, str(caught.exception))
        return str(caught.exception)

    def test_a_file_that_cannot_be_read_is_not_a_refusal(self):
        missing = os.path.join(self.root, "evil.FCStd")
        # The system's error text, translated like FreeCAD's own locale; never the full path.
        expected = f"Section asset 'evil.FCStd' cannot be read: {os.strerror(errno.ENOENT)}."
        self.assertEqual(self.unreadable(missing), expected)
        os.mkdir(missing)
        # Opening a directory: Windows denies the access, the others say what it is.
        directory_error = errno.EACCES if os.name == "nt" else errno.EISDIR
        self.assertIn(f"'evil.FCStd' cannot be read: {os.strerror(directory_error)}", self.unreadable(missing))
        path = self.asset([("Document.xml", document())], name="other.FCStd")
        # Permissions do not apply to root (CI): the open itself fails, as it would for another user.
        for number in (errno.EACCES, errno.EIO):
            with self.subTest(error=os.strerror(number)):
                with patch("builtins.open", side_effect=OSError(number, os.strerror(number))):
                    with self.assertRaises(SectionAssetUnreadable) as caught:
                        check_section_asset(path, "evil.FCStd")
                expected = f"Section asset 'evil.FCStd' cannot be read: {os.strerror(number)}."
                self.assertEqual(str(caught.exception), expected)

    def test_an_os_error_once_the_archive_is_open_is_a_refusal(self):
        """Only opening the file and its archive directory can fail as unreadable; after that, crafted data."""
        valid = self.asset([("Document.xml", document())], name="valid.FCStd")
        with open(valid, "rb") as handle:
            data = bytearray(handle.read())
        # A central directory offset past its real place shifts every member offset below zero: seek() fails.
        end = data.rindex(b"PK\x05\x06")
        offset = int.from_bytes(data[end + 16 : end + 20], "little")
        data[end + 16 : end + 20] = (offset + 1000).to_bytes(4, "little")
        shifted = os.path.join(self.root, "evil.FCStd")
        with open(shifted, "wb") as handle:
            handle.write(data)
        self.assertIn("not a valid FCStd archive", self.refusal(shifted))
        path = self.asset([("Document.xml", document())])
        with patch.object(zipfile.ZipFile, "open", side_effect=OSError(errno.EIO, "Input/output error")):
            self.assertIn("not a valid FCStd archive", self.refusal(path))

    def test_a_file_that_is_not_an_archive_is_refused(self):
        path = os.path.join(self.root, "evil.FCStd")
        with open(path, "wb") as handle:
            handle.write(b"not a zip")
        self.assertIn("not a valid FCStd archive", self.refusal(path))


if __name__ == "__main__":
    unittest.main()
