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
            for data in (ENTITY_BOMB, EXTERNAL_ENTITY, ENTITY_BOMB.decode(), b"<!doctype x><x/>"):
                with self.assertRaises(ValueError):
                    safe_xml.fromstring(data)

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

    def test_crafted_document_gives_no_section(self):
        for data in (ENTITY_BOMB, EXTERNAL_ENTITY):
            with WithoutDefusedXml():
                self.assertIsNone(_extract_custom_section_face_from_fcstd(self._fcstd(data), "Section"))


if __name__ == "__main__":
    unittest.main()
