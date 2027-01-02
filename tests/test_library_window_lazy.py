"""The library window shows before it reads the libraries, and the thumbnails of its cards are drawn one by one."""

import os
import tempfile
import unittest
from unittest.mock import patch

import FreeCAD as App
import Part
from PySide import QtCore, QtWidgets

from freecad.maxproframe import custom_profile_cards as cards
from freecad.maxproframe.library_manager import LibraryManager
from freecad.maxproframe.library_manager_dialog import ProfileLibraryManagerDialog

COUNT = 3


def turn():
    QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents)


class TestLibraryWindowLazy(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory(prefix="mpf_lazy_")
        self.addCleanup(workspace.cleanup)
        self.root = os.path.join(workspace.name, "Lib")
        stock = os.path.join(workspace.name, "stock")
        user = os.path.join(workspace.name, "user")
        os.makedirs(stock)
        os.makedirs(user)
        self.manager = LibraryManager(user_dir=user, stock_dir=stock)
        sizes = {}
        for n in range(COUNT):
            sizes["P%d" % n] = {
                "Height": "20",
                "Width": "20",
                "Weight": "1",
                "asset_path": "sections/p%d.FCStd" % n,
                "object_name": "Section",
            }
        bar = {"40": {"Height": "40", "Width": "40", "Weight": "1"}}
        data = {
            "Custom Profile": {"canonical_family": "Custom Profile", "sizes": sizes},
            "Square": {"canonical_family": "Square", "sizes": bar},
        }
        self.manager.create_folder_library(self.root, "Lib", material="Steel", density=7.85, data=data)
        os.makedirs(os.path.join(self.root, "sections"), exist_ok=True)
        for n in range(COUNT):
            self.write_section(n, 10 + n)
        self.drawn = []
        real = cards.render_face_silhouette

        def render(face, *args):
            self.drawn.append(round(face.BoundBox.XLength))
            return real(face, *args)

        patcher = patch.object(cards, "render_face_silhouette", render)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_section(self, n, side, comment=""):
        active = App.ActiveDocument.Name if App.ActiveDocument else None
        doc = App.newDocument("LazySection", hidden=True)
        sketch = doc.addObject("Sketcher::SketchObject", "Section")
        corners = [App.Vector(*p, 0) for p in ((0, 0), (side, 0), (side, 20), (0, 20), (0, 0))]
        for a, b in zip(corners, corners[1:]):
            sketch.addGeometry(Part.LineSegment(a, b))
        doc.Comment = comment
        doc.recompute()
        doc.saveAs(os.path.join(self.root, "sections", "p%d.FCStd" % n))
        App.closeDocument(doc.Name)
        if active:
            App.setActiveDocument(active)

    def open(self, **options):
        dialog = ProfileLibraryManagerDialog(library_manager=self.manager, **options)
        self.addCleanup(self.close, dialog)
        return dialog

    @staticmethod
    def close(dialog):
        dialog.is_dirty = False
        dialog.close()

    def wait(self, done):
        timer = QtCore.QElapsedTimer()
        timer.start()
        while not done() and timer.elapsed() < 5000:
            turn()
        self.assertTrue(done())

    def images(self, dialog):
        return [card.thumbnail_label.pixmap() for card in dialog.cards_view.cards]

    def drawn_all(self, dialog):
        return len(self.images(dialog)) == COUNT and None not in self.images(dialog)

    def test_the_window_shows_before_the_libraries_are_read(self):
        with patch.object(self.manager, "list_libraries", wraps=self.manager.list_libraries) as listing:
            dialog = self.open(load_when_shown=True)
            dialog.show()
            self.assertEqual(listing.call_count, 0)
            self.wait(lambda: self.drawn_all(dialog))
            self.assertEqual(listing.call_count, 1)
        self.assertEqual(dialog.current_lib_meta["name"], "Lib")
        self.assertEqual(self.drawn, [10, 11, 12])
        self.assertIsNone(QtWidgets.QApplication.overrideCursor())

    def test_a_window_not_shown_is_made_complete(self):
        self.assertTrue(self.drawn_all(self.open()))

    def test_the_load_leaves_what_a_script_loaded_and_edited(self):
        dialog = self.open(load_when_shown=True)
        dialog.show()
        dialog.refresh_libraries()
        dialog.le_norm.setText("EDITED")
        for _ in range(20):
            turn()
        self.assertEqual(dialog.le_norm.text(), "EDITED")
        self.assertTrue(dialog.is_dirty)

    def test_closed_before_it_loads_reads_nothing(self):
        with patch.object(self.manager, "list_libraries", wraps=self.manager.list_libraries) as listing:
            dialog = self.open(load_when_shown=True)
            dialog.show()
            dialog.close()
            for _ in range(20):
                turn()
            self.assertEqual(listing.call_count, 0)

    def shown_with_cards_pending(self):
        dialog = self.open()
        dialog.show()
        cards._session_thumbnails.clear()
        dialog.cards_view._thumbnail_cache.clear()
        self.drawn.clear()
        dialog.cards_view.load_from_table(dialog.table_sizes, dialog)
        self.assertEqual(self.images(dialog), [None] * COUNT)
        return dialog

    def test_one_thumbnail_is_drawn_at_a_time(self):
        dialog = self.shown_with_cards_pending()
        dialog.cards_view._draw_next()
        self.assertEqual(self.drawn, [10])
        self.assertEqual([image is None for image in self.images(dialog)], [False, True, True])
        self.wait(lambda: self.drawn_all(dialog))
        self.assertEqual(self.drawn, [10, 11, 12])

    def test_another_family_stops_the_drawing_and_coming_back_ends_it(self):
        dialog = self.shown_with_cards_pending()
        dialog.list_families.setCurrentRow(1)
        for _ in range(20):
            turn()
        self.assertEqual(self.drawn, [])
        dialog.list_families.setCurrentRow(0)
        self.wait(lambda: self.drawn_all(dialog))
        self.assertEqual(self.drawn, [10, 11, 12])

    def test_closing_stops_the_drawing(self):
        dialog = self.shown_with_cards_pending()
        dialog.close()
        for _ in range(20):
            turn()
        self.assertEqual(self.drawn, [])

    def test_cards_replaced_while_one_is_drawn(self):
        dialog = self.shown_with_cards_pending()
        view = dialog.cards_view
        real = view._thumbnail

        def replaced(row):
            view._thumbnail = real
            view.load_from_table(dialog.table_sizes, dialog)
            return real(row)

        view._thumbnail = replaced
        view._draw_next()
        self.assertEqual(self.images(dialog), [None] * COUNT)
        self.wait(lambda: self.drawn_all(dialog))

    def test_the_next_window_draws_only_the_changed_section(self):
        self.close(self.open())
        self.assertEqual(self.drawn, [10, 11, 12])
        self.drawn.clear()
        self.close(self.open())
        self.assertEqual(self.drawn, [])
        path = os.path.join(self.root, "sections", "p1.FCStd")
        before = os.path.getmtime(path)
        self.write_section(1, 50)
        os.utime(path, (before + 2, before + 2))
        self.open()
        self.assertEqual(self.drawn, [50])

    def test_an_edited_section_is_drawn_again_with_the_same_time(self):
        dialog = self.open()
        path = os.path.join(self.root, "sections", "p1.FCStd")
        stat = os.stat(path)
        self.drawn.clear()
        self.write_section(1, 50)
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        dialog.cards_view.refresh_card(1)
        self.assertEqual(self.drawn, [50])

    def test_a_section_without_preview_is_tried_again_by_the_next_window(self):
        path = os.path.join(self.root, "sections", "p1.FCStd")
        with open(path, "wb") as handle:
            handle.write(b"no section")
        with patch.object(cards, "read_section_asset", wraps=cards.read_section_asset) as read:
            self.close(self.open())
            self.assertEqual(read.call_count, COUNT)
            read.reset_mock()
            self.open()
            self.assertEqual(read.call_count, 1)

    def test_a_replaced_section_with_the_same_time_is_drawn_by_the_next_window(self):
        self.close(self.open())
        path = os.path.join(self.root, "sections", "p1.FCStd")
        stat = os.stat(path)
        self.drawn.clear()
        # Another size for sure: Windows may keep the creation time too.
        self.write_section(1, 50, comment=os.urandom(200).hex())
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        self.open()
        self.assertEqual(self.drawn, [50])

    def test_a_section_freecad_had_to_open_is_kept_too(self):
        with patch.object(cards, "_section_face_from_checked_asset", return_value=None):
            self.close(self.open())
            self.assertEqual(self.drawn, [10, 11, 12])
            self.drawn.clear()
            self.assertTrue(self.drawn_all(self.open()))
        self.assertEqual(self.drawn, [])

    def test_a_thumbnail_that_fails_does_not_stop_the_others(self):
        dialog = self.shown_with_cards_pending()
        view = dialog.cards_view
        real = view._thumbnail
        view._thumbnail = lambda row: real(row) if row else 1 / 0
        with self.assertRaises(ZeroDivisionError):
            view._draw_next()
        self.wait(lambda: None not in self.images(dialog)[1:])
        self.assertEqual(self.drawn, [11, 12])
