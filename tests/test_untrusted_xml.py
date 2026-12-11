"""XML read from files a user picks (a library .FCStd may come from anyone) is parsed without DTDs or entities."""

import os
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from freecad.maxproframe import safe_xml
from freecad.maxproframe.custom_profile_cards import _extract_custom_section_face_from_fcstd

ENTITY_BOMB = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]>
<Document><Objects>&lol2;</Objects></Document>
"""

EXTERNAL_ENTITY = b"""<?xml version="1.0"?>
<!DOCTYPE doc [<!ENTITY secret SYSTEM "file:///etc/hostname">]>
<Document>&secret;</Document>
"""

PLAIN = b"""<?xml version='1.0' encoding='utf-8'?>
<!--
 FreeCAD Document, see https://www.freecad.org for more information...
-->
<Document SchemaVersion="4"><Objects Count="1"><Object type="Sketcher::SketchObject" name="Section"/></Objects>
</Document>
"""


class WithoutDefusedXml:
    """FreeCAD does not ship defusedxml: the stdlib parser is guarded instead."""

    def __enter__(self):
        self._patch = patch.dict(sys.modules, {"defusedxml": None, "defusedxml.ElementTree": None})
        self._patch.__enter__()
        return self

    def __exit__(self, *exc):
        return self._patch.__exit__(*exc)


class SafeXmlTest(unittest.TestCase):
    def test_plain_document_parses(self):
        for guard in (WithoutDefusedXml(), patch.dict(sys.modules, {})):
            with guard:
                root = safe_xml.fromstring(PLAIN)
                self.assertEqual(root.tag, "Document")
                self.assertEqual(root.find("Objects/Object").get("name"), "Section")

    def test_entity_declarations_are_refused_without_defusedxml(self):
        with WithoutDefusedXml():
            for data in (ENTITY_BOMB, EXTERNAL_ENTITY, ENTITY_BOMB.decode(), b"<!DOCTYPE x><x/>"):
                with self.assertRaises(ValueError):
                    safe_xml.fromstring(data)

    def test_entity_declarations_are_refused_in_any_encoding(self):
        """A UTF-16 or UTF-32 document hides its declarations from a byte search, not from the parser."""
        with WithoutDefusedXml():
            for encoding in ("utf-16", "utf-16-be", "utf-16-le"):
                for document in (ENTITY_BOMB, EXTERNAL_ENTITY):
                    text = document.decode().replace('version="1.0"', f'version="1.0" encoding="{encoding}"')
                    data = text.encode(encoding)
                    if encoding == "utf-16-be":
                        data = b"\xfe\xff" + data
                    with self.subTest(encoding=encoding), self.assertRaises(ValueError):
                        safe_xml.fromstring(data)
            plain = PLAIN.decode().replace("encoding='utf-8'", "encoding='utf-16'").encode("utf-16")
            self.assertEqual(safe_xml.fromstring(plain).tag, "Document")

    def test_defusedxml_is_used_when_installed(self):
        """With defusedxml importable, it parses and is told to forbid DTDs."""
        calls = []

        def defused_fromstring(data, forbid_dtd=False):
            calls.append(forbid_dtd)
            if b"<!DOCTYPE" in data:
                raise ValueError("DTD forbidden")
            return "parsed"

        package = type(sys)("defusedxml")
        module = type(sys)("defusedxml.ElementTree")
        module.fromstring = defused_fromstring
        package.ElementTree = module
        with patch.dict(sys.modules, {"defusedxml": package, "defusedxml.ElementTree": module}):
            self.assertEqual(safe_xml.fromstring(PLAIN), "parsed")
            with self.assertRaises(ValueError):
                safe_xml.fromstring(ENTITY_BOMB)
        self.assertEqual(calls, [True, True])

    def test_entity_declarations_are_refused_with_defusedxml(self):
        try:
            import defusedxml  # noqa: F401
        except ImportError:
            self.skipTest("defusedxml is not installed")
        for data in (ENTITY_BOMB, EXTERNAL_ENTITY):
            with self.assertRaises(ValueError):
                safe_xml.fromstring(data)


class CraftedLibraryFileTest(unittest.TestCase):
    def _fcstd(self, document_xml):
        handle, path = tempfile.mkstemp(suffix=".FCStd")
        os.close(handle)
        self.addCleanup(os.remove, path)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Document.xml", document_xml)
        return path

    def test_the_library_document_is_read_through_safe_xml(self):
        """The section extractor hands the archive's Document.xml to the guard, not to the stdlib parser."""
        from freecad.maxproframe import custom_profile_cards

        path = self._fcstd(PLAIN)
        with patch.object(custom_profile_cards.safe_xml, "fromstring", wraps=safe_xml.fromstring) as guard:
            _extract_custom_section_face_from_fcstd(path, "Section")
        guard.assert_called_once_with(PLAIN)

    def test_malformed_xml_is_a_value_error_with_or_without_defusedxml(self):
        with WithoutDefusedXml(), self.assertRaises(ValueError):
            safe_xml.fromstring(b"<Document><Objects></Document>")

        def defused_fromstring(data, forbid_dtd=False):
            import xml.etree.ElementTree as ElementTree

            return ElementTree.fromstring(data)  # nosec B314 - stands in for defusedxml on a malformed document

        package = type(sys)("defusedxml")
        module = type(sys)("defusedxml.ElementTree")
        module.fromstring = defused_fromstring
        package.ElementTree = module
        with patch.dict(sys.modules, {"defusedxml": package, "defusedxml.ElementTree": module}):
            with self.assertRaises(ValueError):
                safe_xml.fromstring(b"<Document><Objects></Document>")

    def test_crafted_document_gives_no_section(self):
        for data in (ENTITY_BOMB, EXTERNAL_ENTITY):
            with WithoutDefusedXml():
                self.assertIsNone(_extract_custom_section_face_from_fcstd(self._fcstd(data), "Section"))


if __name__ == "__main__":
    unittest.main()
