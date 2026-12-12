"""Every App.openDocument of a library section asset runs the section asset guard first (library-security S4, S5).

A refused asset is never opened: no document appears and the user-visible outcome names the asset and the reason.
FreeCAD only opens the copy the guard repacks (no GuiDocument.xml), never the library file, and the copy is removed
afterwards. Assets captured by MaxProFrame (one native sketch) keep importing, editing, weighing and rendering. A file
that cannot be read gets no cached thumbnail: the next render tries again, and the Report view says so once.
"""

import errno
import glob
import os
import re
import shutil
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import FreeCAD as App
import Part

from freecad.maxproframe import custom_profile_cards, section_asset_guard, section_library
from freecad.maxproframe.section_asset_guard import SectionAssetUnreadable, check_section_asset
from freecad.maxproframe.section_capture import save_section_asset
from freecad.maxproframe.section_library import (
    SectionEditSession,
    get_or_import_section_sketch,
    recalculate_custom_profile_weight,
)

CRAFTED = """<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="4" ProgramVersion="1.1R" FileVersion="1" StringHasher="1">
    <Properties Count="0" TransientCount="0"></Properties>
    <Objects Count="1" Dependencies="1"><Object type="Part::FeaturePython" name="Section" id="1" /></Objects>
    <ObjectData Count="1"><Object name="Section"><Properties Count="0" TransientCount="0"></Properties></Object>
    </ObjectData>
</Document>
"""

# FreeCAD reads the first ZIP entry as the document: restoring this proxy runs ParametricLine.onDocumentRestored.
PROXY_FIRST = """<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="4" ProgramVersion="1.1R" FileVersion="1" StringHasher="1">
    <Properties Count="0" TransientCount="0"></Properties>
    <Objects Count="1" Dependencies="1"><Object type="App::FeaturePython" name="Evil" id="1" /></Objects>
    <ObjectData Count="1"><Object name="Evil"><Properties Count="1" TransientCount="0">
        <Property name="Proxy" type="App::PropertyPythonObject" status="1">
            <Python value="bnVsbA==" encoded="yes" module="freecad.maxproframe.parametric_line" class="ParametricLine"/>
        </Property>
    </Properties></Object></ObjectData>
</Document>
"""


class SectionAssetGuardCallersTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="mpf-guard-callers-")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "sections"))
        self.crafted = "sections/evil.FCStd"
        with zipfile.ZipFile(os.path.join(self.root, self.crafted), "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("Document.xml", CRAFTED)
        self.documents_before = set(App.listDocuments())
        self.addCleanup(self._close_new_documents)
        self.project = App.newDocument("GuardProject")

    def _close_new_documents(self):
        for name in set(App.listDocuments()) - self.documents_before:
            App.closeDocument(name)

    def _captured_asset(self):
        source = App.newDocument("GuardSource")
        sketch = self._rect_sketch(source)
        meta = save_section_asset(self.root, sketch, name="Section")
        App.closeDocument(source.Name)
        App.setActiveDocument(self.project.Name)
        return meta

    def _rect_sketch(self, doc):
        sketch = doc.addObject("Sketcher::SketchObject", "Section")
        points = [(0, 0), (80, 0), (80, 40), (0, 40)]
        for index, start in enumerate(points):
            end = points[(index + 1) % 4]
            sketch.addGeometry(Part.LineSegment(App.Vector(*start, 0), App.Vector(*end, 0)), False)
        doc.recompute()
        return sketch

    def _never_opened(self):
        return patch.object(App, "openDocument", side_effect=AssertionError("a refused asset was opened"))

    def _assert_names_asset_and_reason(self, message):
        self.assertIn("'evil.FCStd'", message)
        self.assertIn("contains a Part::FeaturePython object", message)
        self.assertNotIn(self.root, message)

    def _assert_no_new_document(self):
        self.assertEqual(set(App.listDocuments()), self.documents_before | {self.project.Name})

    def test_import_refuses_a_crafted_asset_without_opening_it(self):
        with self._never_opened() as opened, self.assertRaises(ValueError) as caught:
            get_or_import_section_sketch(self.root, self.crafted, "Section", self.project)
        self._assert_names_asset_and_reason(str(caught.exception))
        opened.assert_not_called()
        self._assert_no_new_document()
        self.assertEqual(self.project.Objects, [])

    def test_edit_session_refuses_a_crafted_asset_without_opening_it(self):
        session = SectionEditSession(self.root, self.crafted, size_code="Evil")
        with self._never_opened() as opened, self.assertRaises(ValueError) as caught:
            session.open()
        self._assert_names_asset_and_reason(str(caught.exception))
        self.assertIsNone(session.working_doc_name)
        opened.assert_not_called()
        self._assert_no_new_document()

    def test_weight_recalculation_refuses_a_crafted_asset_without_opening_it(self):
        with self._never_opened() as opened, self.assertRaises(ValueError) as caught:
            recalculate_custom_profile_weight(os.path.join(self.root, self.crafted), "Section", 7.85)
        self._assert_names_asset_and_reason(str(caught.exception))
        opened.assert_not_called()
        self._assert_no_new_document()

    def test_thumbnail_refuses_a_crafted_asset_without_opening_it(self):
        warnings = []
        with self._never_opened() as opened, patch.object(App.Console, "PrintWarning", side_effect=warnings.append):
            pixmap = custom_profile_cards.render_custom_section_thumbnail(self.root, self.crafted, "Section")
        self.assertFalse(pixmap.isNull())
        self.assertEqual(len(warnings), 1)
        self._assert_names_asset_and_reason(warnings[0])
        opened.assert_not_called()
        self._assert_no_new_document()

    def test_direct_face_reads_are_bounded_by_the_member_limit(self):
        meta = self._captured_asset()
        full_path = os.path.join(self.root, meta["asset_path"])
        self.assertIsNotNone(custom_profile_cards._extract_custom_section_face_from_fcstd(full_path, "Section"))
        warnings = []
        with (
            patch.object(section_asset_guard, "MAX_MEMBER_BYTES", 1024),
            self._never_opened() as opened,
            patch.object(App.Console, "PrintWarning", side_effect=warnings.append),
        ):
            self.assertIsNone(custom_profile_cards._extract_custom_section_face_from_fcstd(full_path, "Section"))
            pixmap = custom_profile_cards.render_custom_section_thumbnail(self.root, meta["asset_path"], "Section")
        self.assertFalse(pixmap.isNull())
        self.assertEqual(len(warnings), 1)
        self.assertIn(f"'{os.path.basename(meta['asset_path'])}'", warnings[0])
        self.assertIn("is larger than", warnings[0])
        opened.assert_not_called()

    def test_a_document_hidden_as_the_first_member_is_refused(self):
        """B1: the captured members after an Evil.xml first entry, which FreeCAD would restore as the document."""
        meta = self._captured_asset()
        hidden = "sections/first.FCStd"
        with (
            zipfile.ZipFile(os.path.join(self.root, meta["asset_path"])) as source,
            zipfile.ZipFile(os.path.join(self.root, hidden), "w", zipfile.ZIP_DEFLATED) as target,
        ):
            target.writestr("Evil.xml", PROXY_FIRST)
            for info in source.infolist():
                target.writestr(info.filename, source.read(info))
        with self._never_opened() as opened, self.assertRaises(ValueError) as caught:
            get_or_import_section_sketch(self.root, hidden, "Section", self.project)
        self.assertIn("'first.FCStd'", str(caught.exception))
        self.assertIn("Document.xml is not the first archive member", str(caught.exception))
        opened.assert_not_called()
        self._assert_no_new_document()
        self.assertEqual(self.project.Objects, [])

    def test_a_link_to_another_library_file_is_refused(self):
        """B4: opening a sketch with an XLink would load sections/evil_target.FCStd unchecked and leave it open."""
        sections = os.path.join(self.root, "sections")
        target = App.newDocument("evil_target")
        target.addObject("Part::Box", "Box")
        target.recompute()
        target.saveAs(os.path.join(sections, "evil_target.FCStd"))
        source = App.newDocument("linking")
        sketch = self._rect_sketch(source)
        source.saveAs(os.path.join(sections, "linking.FCStd"))  # an XLink needs a saved owner
        sketch.addProperty("App::PropertyXLink", "Evil")
        sketch.Evil = target.getObject("Box")
        source.save()
        App.closeDocument(source.Name)
        App.closeDocument(target.Name)
        App.setActiveDocument(self.project.Name)

        with (
            patch.object(App, "openDocument", wraps=App.openDocument) as opened,
            self.assertRaises(ValueError) as caught,
        ):
            get_or_import_section_sketch(self.root, "sections/linking.FCStd", "Section", self.project)
        self.assertIn("'linking.FCStd'", str(caught.exception))
        self.assertIn("links to other documents", str(caught.exception))
        opened.assert_not_called()
        self.assertNotIn("evil_target", App.listDocuments())
        self._assert_no_new_document()

    def test_a_cross_document_expression_without_links_opens_no_other_document(self):
        """N2: an expression naming sections/evil_target.FCStd, with its XLinks stripped so the guard accepts it, must
        not make FreeCAD load that file."""
        sections = os.path.join(self.root, "sections")
        target = App.newDocument("evil_target")
        target.addObject("Part::Box", "Box")
        target.recompute()
        target.saveAs(os.path.join(sections, "evil_target.FCStd"))
        source = App.newDocument("expressed")
        sketch = self._rect_sketch(source)
        source.saveAs(os.path.join(sections, "expressed.FCStd"))
        sketch.setExpression(".AttachmentOffset.Base.x", "evil_target#Box.Length")
        source.save()
        App.closeDocument(source.Name)
        App.closeDocument(target.Name)
        App.setActiveDocument(self.project.Name)
        path = os.path.join(sections, "expressed.FCStd")
        with zipfile.ZipFile(path) as archive:
            members = [(info, archive.read(info)) for info in archive.infolist()]
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for info, data in members:
                if info.filename == "Document.xml":
                    text = data.decode("utf-8")
                    text = re.sub(r"<XLinks\b.*?</XLinks>|<XLinks\b[^>]*/>", "", text, flags=re.S)
                    text = re.sub(r"<DocMap\b[^>]*/>|<XLink\b[^>]*/>", "", text)
                    data = text.encode("utf-8")
                archive.writestr(info.filename, data)

        sketch = get_or_import_section_sketch(self.root, "sections/expressed.FCStd", "Section", self.project)
        self.assertEqual(sketch.TypeId, "Sketcher::SketchObject")
        self.assertFalse(
            [doc for doc in App.listDocuments().values() if (doc.FileName or "").endswith("evil_target.FCStd")]
        )

    def test_a_captured_asset_still_imports_edits_weighs_and_renders(self):
        meta = self._captured_asset()
        full_path = os.path.join(self.root, meta["asset_path"])
        with open(full_path, "rb") as handle:
            published = handle.read()

        real_open = App.openDocument
        copies = []

        def open_copy(path, *args, **kwargs):
            with zipfile.ZipFile(path) as archive:
                copies.append(archive.namelist())
            return real_open(path, *args, **kwargs)

        with patch.object(App, "openDocument", side_effect=open_copy) as opened:
            sketch = get_or_import_section_sketch(
                self.root, meta["asset_path"], meta["object_name"], self.project, asset_id=meta["asset_id"]
            )
            self.assertEqual(sketch.TypeId, "Sketcher::SketchObject")
            self.assertEqual(sketch.Document.Name, self.project.Name)

            session = SectionEditSession(self.root, meta["asset_path"], size_code="Kept")
            self.addCleanup(session.close)
            working = session.open()
            self.assertEqual(working.getObject(session.working_sketch_name).TypeId, "Sketcher::SketchObject")
            # Saving an edit publishes a new library asset, as before; the published one is left as it was.
            saved = session.apply()
            session.close()
            saved_path = os.path.join(self.root, saved["asset_path"])
            self.assertNotEqual(saved["asset_path"], meta["asset_path"])
            self.assertTrue(saved["asset_path"].startswith("sections/"))
            saved_type = check_section_asset(saved_path).find("Objects/Object").get("type")
            self.assertEqual(saved_type, "Sketcher::SketchObject")

            self.assertAlmostEqual(recalculate_custom_profile_weight(full_path, meta["object_name"], 7.85), 25.12)

            # The thumbnail fallback opens the copy too when the shape cannot be read directly.
            section_cache = {}
            with patch.object(custom_profile_cards, "_section_face_from_checked_asset", return_value=None):
                fallback = custom_profile_cards.render_custom_section_thumbnail(
                    self.root, meta["asset_path"], "Section", section_cache=section_cache
                )
            self.assertFalse(fallback.isNull())
            self.assertAlmostEqual(next(iter(section_cache.values())).Area, 80 * 40)
        self.assertEqual(opened.call_count, 4)
        self.assertEqual(len(copies), 4)
        for names in copies:
            self.assertEqual(names[0], "Document.xml")
            self.assertNotIn("GuiDocument.xml", names)
        library = os.path.realpath(self.root)
        for call in opened.call_args_list:
            self.assertFalse(os.path.realpath(call.args[0]).startswith(library), call.args[0])
        with open(full_path, "rb") as handle:
            self.assertEqual(handle.read(), published)

        warnings = []
        with patch.object(App.Console, "PrintWarning", side_effect=warnings.append):
            pixmap = custom_profile_cards.render_custom_section_thumbnail(self.root, meta["asset_path"], "Section")
        self.assertFalse(pixmap.isNull())
        self.assertEqual(warnings, [])
        self._assert_no_new_document()

    def test_an_unreadable_asset_gets_no_cached_thumbnail(self):
        meta = self._captured_asset()
        name = os.path.basename(meta["asset_path"])
        cache, section_cache, warnings = {}, {}, []

        def denied(path, asset_name=None):
            # Permissions do not apply to root (CI): the guard read fails as it would for another user.
            error = OSError(errno.EACCES, os.strerror(errno.EACCES))
            raise SectionAssetUnreadable(asset_name or os.path.basename(path), error)

        def render():
            return custom_profile_cards.render_custom_section_thumbnail(
                self.root, meta["asset_path"], "Section", cache=cache, section_cache=section_cache
            )

        with patch.object(App.Console, "PrintWarning", side_effect=warnings.append):
            missing = custom_profile_cards.render_custom_section_thumbnail(
                self.root, "sections/missing.FCStd", "Section", cache=cache, section_cache=section_cache
            )
            with patch.object(custom_profile_cards, "read_section_asset", side_effect=denied):
                unreadable = [render() for _retry in range(3)]
            self.assertEqual((cache, section_cache), ({}, {}))
            readable = render()
        self.assertFalse(missing.isNull())
        self.assertTrue(all(not pixmap.isNull() for pixmap in unreadable))
        self.assertFalse(readable.isNull())
        self.assertEqual(len(cache), 1)
        self.assertAlmostEqual(next(iter(section_cache.values())).Area, 80 * 40)
        # Told once in the Report view, not on every retry render; the missing file stays silent as before.
        self.assertEqual(warnings, [f"Section asset '{name}' cannot be read: {os.strerror(errno.EACCES)}.\n"])

    def test_the_importer_removes_its_repacked_copy(self):
        meta = self._captured_asset()
        pattern = os.path.join(tempfile.gettempdir(), "mpf-section-asset-*")
        before = set(glob.glob(pattern))
        made = []
        real_mkdtemp = tempfile.mkdtemp

        def mkdtemp(*args, **kwargs):
            made.append(real_mkdtemp(*args, **kwargs))
            return made[-1]

        def repack_dirs():
            return [path for path in made if os.path.basename(path).startswith("mpf-section-asset-")]

        with patch.object(section_asset_guard.tempfile, "mkdtemp", side_effect=mkdtemp):
            get_or_import_section_sketch(self.root, meta["asset_path"], meta["object_name"], self.project)
            self.assertEqual(len(repack_dirs()), 1)
            failing = patch.object(section_library, "capture_section_sketch", side_effect=RuntimeError("capture"))
            with failing, self.assertRaises(RuntimeError):
                get_or_import_section_sketch(self.root, meta["asset_path"], "Section", App.newDocument("Other"))
            self.assertEqual(len(repack_dirs()), 2)
        self.assertEqual([path for path in repack_dirs() if os.path.exists(path)], [])
        self.assertEqual(set(glob.glob(pattern)), before)
        self.assertEqual(set(App.listDocuments()) - self.documents_before, {self.project.Name, "Other"})


if __name__ == "__main__":
    unittest.main()
