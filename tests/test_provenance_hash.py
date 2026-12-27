"""FF_Provenance stores a hash of the canonical library root, never its absolute path (library-security S6).

The hash still identifies the library for reuse. A sketch whose FF_Provenance still holds the legacy absolute path is
recognised, and every legacy absolute value of a document, whatever library it names, is replaced by the hash of that
path once MaxProFrame has reused or fully imported a section in that document. Documents MaxProFrame does not touch keep
their value.
"""

import hashlib
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import FreeCAD as App
import Part

from freecad.maxproframe import create_profiles_tool, section_library
from freecad.maxproframe.section_capture import save_section_asset
from freecad.maxproframe.section_library import find_existing_section_sketch, get_or_import_section_sketch


def expected_hash(root):
    """The documented format: "sha256:" + hex SHA-256 of the canonical root's UTF-8 path."""
    canonical = os.path.realpath(os.path.abspath(root))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class _FailingLabel:
    """A profile code whose label cannot be made: the last step of an import fails."""

    def __str__(self):
        raise RuntimeError("label")


class _Combo:
    def __init__(self, text):
        self._text = text

    def currentText(self):
        return self._text


class ProvenanceHashTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="mpf-provenance-root-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.canonical = os.path.realpath(self.root)
        self.documents_before = set(App.listDocuments())
        self.addCleanup(self._close_new_documents)
        self.project = App.newDocument("ProvenanceProject")
        self.asset_a = self._captured_asset(self.root, 80)
        self.asset_b = self._captured_asset(self.root, 60)

    def _close_new_documents(self):
        for name in set(App.listDocuments()) - self.documents_before:
            App.closeDocument(name)

    def _captured_asset(self, root, width):
        source = App.newDocument("ProvenanceSource")
        sketch = source.addObject("Sketcher::SketchObject", "Section")
        points = [(0, 0), (width, 0), (width, 40), (0, 40)]
        for index, start in enumerate(points):
            end = points[(index + 1) % 4]
            sketch.addGeometry(Part.LineSegment(App.Vector(*start, 0), App.Vector(*end, 0)), False)
        source.recompute()
        meta = save_section_asset(root, sketch, name="Section")
        App.closeDocument(source.Name)
        App.setActiveDocument(self.project.Name)
        return meta

    def _import(self, meta, doc=None, root=None):
        return get_or_import_section_sketch(
            root or self.root, meta["asset_path"], meta["object_name"], doc or self.project, meta["asset_id"]
        )

    def _sources(self, doc=None):
        return [o for o in (doc or self.project).Objects if hasattr(o, "FF_Provenance")]

    def _legacy(self, sketch, root=None):
        """Rewrite sketch as MaxProFrame wrote it before S6: FF_Provenance holds the absolute canonical root."""
        sketch.FF_Provenance = os.path.realpath(root or self.root)
        return sketch

    def _never_opened(self):
        return patch.object(App, "openDocument", side_effect=AssertionError("a reuse opened the asset"))

    def test_fresh_import_stores_the_hash_and_no_part_of_the_root(self):
        sketch = self._import(self.asset_a)
        self.assertEqual(sketch.FF_Provenance, expected_hash(self.root))
        self.assertEqual(section_library.provenance_of(self.root), expected_hash(self.root))
        self.assertEqual(sketch.FF_AssetPath, self.asset_a["asset_path"])
        self.assertEqual(sketch.FF_ObjectName, "Section")
        self.assertEqual(sketch.FF_AssetId, self.asset_a["asset_id"])
        root_parts = [part for part in self.canonical.split(os.sep) if part]
        for name in sketch.PropertiesList:
            if name.startswith("FF_"):
                value = str(getattr(sketch, name))
                self.assertNotIn(self.canonical, value, name)
                self.assertNotIn(os.path.basename(self.canonical), value, name)
                for part in root_parts:
                    self.assertNotIn(os.sep + part, value, name)

    def test_reimport_in_the_same_document_reuses_the_sketch(self):
        first = self._import(self.asset_a)
        with self._never_opened() as opened:
            second = self._import(self.asset_a)
            observed = find_existing_section_sketch(
                self.root, self.asset_a["asset_path"], "Section", self.project, self.asset_a["asset_id"]
            )
        opened.assert_not_called()
        self.assertIs(second, first)
        self.assertIs(observed, first)
        self.assertEqual(len(self._sources()), 1)

    def _foreign(self, value):
        """A sketch of self.project imported from another library, whose FF_Provenance is ``value``."""
        sketch = self.project.addObject("Sketcher::SketchObject", "Foreign")
        sketch.addProperty("App::PropertyString", "FF_Provenance", "MaxProFrame", "Source library root")
        sketch.FF_Provenance = value
        return sketch

    def test_a_foreign_legacy_value_is_hashed_without_touching_the_filesystem(self):
        # The stored text was already canonical when written; resolving it again would reach out to whatever it
        # names (an SMB host on Windows, a stale network mount on POSIX).
        # Canonical on Windows too: with its drive.
        drive = os.path.splitdrive(self.canonical)[0]
        foreign_root = os.path.join(drive + os.sep, "mnt", "offline-share", "Lib")
        foreign = self._foreign(foreign_root)
        with patch.object(section_library.os.path, "realpath", wraps=os.path.realpath) as resolved:
            self._import(self.asset_a)
        self.assertEqual(foreign.FF_Provenance, expected_hash(foreign_root))
        self.assertNotIn(foreign_root, [call.args[0] for call in resolved.call_args_list])

    def test_legacy_value_is_reused_and_replaced_by_the_hash(self):
        legacy_a = self._import(self.asset_a)
        legacy_b = self._import(self.asset_b)
        self._legacy(legacy_a)
        self._legacy(legacy_b)
        # S6: every legacy absolute value of the document goes, also one naming another library.
        other_root = os.path.join(self.canonical, "elsewhere")
        legacy_b_other = self._foreign(other_root)
        hashed_other = self._foreign("sha256:" + "f" * 64)
        with self._never_opened() as opened:
            reused = self._import(self.asset_a)
        opened.assert_not_called()
        self.assertIs(reused, legacy_a)
        self.assertEqual(len(self._sources()), 4)
        self.assertEqual(legacy_a.FF_Provenance, expected_hash(self.root))
        self.assertEqual(legacy_b.FF_Provenance, expected_hash(self.root))
        self.assertEqual(legacy_b_other.FF_Provenance, expected_hash(other_root))
        self.assertEqual(hashed_other.FF_Provenance, "sha256:" + "f" * 64)
        self.assertEqual(legacy_a.FF_AssetPath, self.asset_a["asset_path"])
        self.assertEqual(legacy_a.FF_AssetId, self.asset_a["asset_id"])

    def test_legacy_values_are_replaced_when_an_import_is_needed(self):
        legacy_a = self._legacy(self._import(self.asset_a))
        other_root = os.path.join(self.canonical, "elsewhere")
        legacy_other = self._foreign(other_root)
        imported_b = self._import(self.asset_b)
        self.assertIsNot(imported_b, legacy_a)
        self.assertEqual(len(self._sources()), 3)
        self.assertEqual(imported_b.FF_Provenance, expected_hash(self.root))
        self.assertEqual(legacy_a.FF_Provenance, expected_hash(self.root))
        self.assertEqual(legacy_other.FF_Provenance, expected_hash(other_root))

    def test_documents_maxproframe_does_not_import_into_are_unchanged(self):
        other = App.newDocument("ProvenanceUntouched")
        legacy = self._legacy(self._import(self.asset_a, doc=other))
        # Observing a document (alignment preview) recognises the legacy value without writing it.
        self.assertIs(
            find_existing_section_sketch(
                self.root, self.asset_a["asset_path"], "Section", other, self.asset_a["asset_id"]
            ),
            legacy,
        )
        self._import(self.asset_a)
        self._import(self.asset_b)
        self.assertEqual(legacy.FF_Provenance, self.canonical)
        # Opening a saved document does not migrate it either.
        saved = os.path.join(tempfile.mkdtemp(prefix="mpf-provenance-saved-"), "legacy.FCStd")
        self.addCleanup(shutil.rmtree, os.path.dirname(saved), True)
        legacy_name = legacy.Name
        other.saveAs(saved)
        App.closeDocument(other.Name)
        reopened = App.openDocument(saved)
        self.assertEqual(reopened.getObject(legacy_name).FF_Provenance, self.canonical)

    def test_sketch_from_another_library_root_is_not_reused(self):
        other_root = tempfile.mkdtemp(prefix="mpf-provenance-other-")
        self.addCleanup(shutil.rmtree, other_root, True)
        os.makedirs(os.path.join(other_root, "sections"))
        shutil.copy2(
            os.path.join(self.root, self.asset_a["asset_path"]), os.path.join(other_root, self.asset_a["asset_path"])
        )
        from_other = self._import(self.asset_a, root=other_root)
        from_self = self._import(self.asset_a)
        self.assertIsNot(from_self, from_other)
        self.assertEqual(len(self._sources()), 2)
        self.assertEqual(from_other.FF_Provenance, expected_hash(other_root))
        self.assertNotEqual(expected_hash(other_root), expected_hash(self.root))
        self.assertFalse(section_library.provenance_matches(from_other.FF_Provenance, self.root))
        self.assertFalse(section_library.provenance_matches(os.path.realpath(other_root), self.root))

    def test_provenance_matches_accepts_the_hash_and_the_legacy_path(self):
        self.assertTrue(section_library.provenance_matches(expected_hash(self.root), self.root))
        self.assertTrue(section_library.provenance_matches(self.canonical, self.root))
        for value in (None, "", 7, "sha256:", self.canonical + os.sep + "x", expected_hash(self.root).upper()):
            with self.subTest(value=value):
                self.assertFalse(section_library.provenance_matches(value, self.root))

    def _panel(self, doc):
        """The state _needs_first_custom_import reads, for the Custom Profile entry of asset A."""
        entry = dict(self.asset_a)
        profiles = {"ProvLib": {"Custom Profile": {"sizes": {"A": entry}}}}
        return SimpleNamespace(
            form_proxy=SimpleNamespace(
                combo_material=_Combo("ProvLib"), combo_family=_Combo("Custom Profile"), combo_size=_Combo("A")
            ),
            profiles=profiles,
            library_manager=SimpleNamespace(_get_registered_folder=lambda name: self.root),
            _target_doc=doc,
        )

    def test_create_profiles_import_check_agrees_with_the_shared_helper(self):
        needs = create_profiles_tool.CreateProfileTaskPanel._needs_first_custom_import
        empty = App.newDocument("ProvenanceEmpty")
        self.assertTrue(needs(self._panel(empty)))
        hashed = self._import(self.asset_a)
        self.assertFalse(needs(self._panel(self.project)))
        legacy_doc = App.newDocument("ProvenanceLegacyCheck")
        legacy = self._legacy(self._import(self.asset_a, doc=legacy_doc))
        self.assertFalse(needs(self._panel(legacy_doc)))
        self.assertEqual(legacy.FF_Provenance, self.canonical, "the check only observes")
        for value, matches in ((hashed.FF_Provenance, True), (self.canonical, True), ("sha256:" + "0" * 64, False)):
            with self.subTest(value=value):
                legacy.FF_Provenance = value
                self.assertEqual(section_library.provenance_matches(value, self.root), matches)
                self.assertEqual(needs(self._panel(legacy_doc)), not matches)

    def test_a_failed_import_leaves_legacy_values(self):
        legacy = self._legacy(self._import(self.asset_a))
        with self.assertRaises(ValueError):
            get_or_import_section_sketch(
                self.root, self.asset_b["asset_path"], "NoSuchObject", self.project, self.asset_b["asset_id"]
            )
        path_b = os.path.join(self.root, self.asset_b["asset_path"])
        with open(path_b, "wb") as handle:
            handle.write(b"not a zip")
        with self.assertRaises(ValueError):
            self._import(self.asset_b)
        os.remove(path_b)
        with self.assertRaises(OSError):
            self._import(self.asset_b)
        self.assertEqual(legacy.FF_Provenance, self.canonical)
        self.assertEqual(len(self._sources()), 1)

    def test_a_failure_after_the_capture_leaves_legacy_values(self):
        """The rewrite waits until the import is complete: a step after the capture fails, nothing is rewritten."""
        legacy = self._legacy(self._import(self.asset_a))
        other_root = os.path.join(self.canonical, "elsewhere")
        foreign = self._foreign(other_root)
        real_capture = section_library.capture_section_sketch
        captured = []

        def capture(*args, **kwargs):
            captured.append(real_capture(*args, **kwargs))
            return captured[-1]

        # The label comes after FF_Provenance, FF_AssetId, FF_ObjectName and FF_AssetPath are set.
        with (
            patch.object(section_library, "capture_section_sketch", side_effect=capture),
            self.assertRaises(RuntimeError),
        ):
            get_or_import_section_sketch(
                self.root,
                self.asset_b["asset_path"],
                self.asset_b["object_name"],
                self.project,
                self.asset_b["asset_id"],
                profile_code=_FailingLabel(),
            )
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0].FF_AssetPath, self.asset_b["asset_path"])
        self.assertEqual(legacy.FF_Provenance, self.canonical)
        self.assertEqual(foreign.FF_Provenance, other_root)
        self.assertEqual(set(App.listDocuments()) - self.documents_before, {self.project.Name})

    def test_symlink_trailing_slash_and_relative_roots_match(self):
        link = os.path.join(tempfile.mkdtemp(prefix="mpf-provenance-link-"), "link")
        self.addCleanup(shutil.rmtree, os.path.dirname(link), True)
        os.symlink(self.root, link)
        first = self._import(self.asset_a, root=link)
        self.assertEqual(first.FF_Provenance, expected_hash(self.root))
        for root in (self.root, self.root + os.sep, link + os.sep, os.path.join(link, ".")):
            with self.subTest(root=root):
                self.assertIs(self._import(self.asset_a, root=root), first)
        self._legacy(first)
        self.assertIs(self._import(self.asset_a, root=link + os.sep), first)
        self.assertEqual(first.FF_Provenance, expected_hash(self.root))
        self.assertEqual(len(self._sources()), 1)

    def test_a_root_sharing_a_prefix_is_not_reused(self):
        other = self.canonical + "2"
        self.addCleanup(shutil.rmtree, other, True)
        os.makedirs(os.path.join(other, "sections"))
        shutil.copy2(
            os.path.join(self.root, self.asset_a["asset_path"]), os.path.join(other, self.asset_a["asset_path"])
        )
        from_other = self._legacy(self._import(self.asset_a, root=other), root=other)
        mine = self._import(self.asset_a)
        self.assertIsNot(mine, from_other)
        # Not reused, yet its legacy value is replaced by the hash of its own root (S6).
        self.assertEqual(from_other.FF_Provenance, expected_hash(other))


if __name__ == "__main__":
    unittest.main()
