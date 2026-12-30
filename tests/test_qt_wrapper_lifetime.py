"""The cyclic garbage collector must never decide when Qt deletes an addon dialog.

A parentless dialog owned by Python is deleted in C++ as soon as its wrapper is finalized, and a
reference cycle makes that moment the cyclic GC. The GC can run inside QApplication.topLevelWidgets()
while PySide converts the list it just built, so a dialog deleted there leaves a dangling pointer
(SIGSEGV in PySide::getWrapperForQObject). Qt must stay the only owner of that lifetime: a
dialog dropped by Python survives garbage collection and is deleted (and its wrapper
invalidated) only when Qt deletes it.
"""

import gc
import os
import tempfile
import unittest
from unittest.mock import patch

import FreeCAD as App
import FreeCADGui as Gui
import shiboken6
from AttachmentEditor import TaskAttachmentEditor
from PySide import QtCore, QtWidgets
from test_error_messages import notified

from freecad.maxproframe.create_bom_tool import CreateBOMTaskPanel
from freecad.maxproframe.create_link import LinkCommand
from freecad.maxproframe.create_profiles_tool import CreateProfileTaskPanel
from freecad.maxproframe.library_manager import LibraryManager
from freecad.maxproframe.library_manager_dialog import ManageProfileLibrariesCommand, ProfileLibraryManagerDialog


def _flush_deferred_deletes():
    for _ in range(3):
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        QtCore.QCoreApplication.processEvents()


def _live_widgets():
    return {shiboken6.getCppPointer(widget)[0]: widget for widget in QtWidgets.QApplication.allWidgets()}


def stale_wrappers():
    """Return (type name, C++ address) of valid QWidget wrappers whose C++ widget is gone."""
    live = _live_widgets()
    stale = []
    for wrapper in shiboken6.getAllValidWrappers():
        if isinstance(wrapper, QtWidgets.QWidget):
            address = shiboken6.getCppPointer(wrapper)[0]
            if address not in live:
                stale.append((type(wrapper).__name__, address))
    return stale


class TestQtWrapperLifetime(unittest.TestCase):
    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        _flush_deferred_deletes()
        gc.collect()
        self.baseline = set(stale_wrappers())

    def assert_no_new_stale_wrappers(self):
        _flush_deferred_deletes()
        new = sorted(set(stale_wrappers()) - self.baseline)
        self.assertEqual(new, [], "PySide kept wrappers for widgets that C++ deleted")

    def assert_survives_gc_and_dies_with_qt(self, widget):
        address = shiboken6.getCppPointer(widget)[0]
        destroyed = []
        widget.destroyed.connect(lambda *_: destroyed.append(address))
        widget._reference_cycle = widget
        widget = None

        gc.collect()
        self.assertIn(address, _live_widgets(), "the garbage collector deleted the C++ widget")
        self.assertEqual(destroyed, [])

        _live_widgets()[address].deleteLater()
        _flush_deferred_deletes()
        self.assertEqual(destroyed, [address])
        self.assert_no_new_stale_wrappers()

    def test_library_manager_dropped_by_python_is_deleted_only_by_qt(self):
        with tempfile.TemporaryDirectory() as temp:
            manager = LibraryManager(
                user_dir=os.path.join(temp, "user"),
                stock_dir=os.path.join(temp, "stock"),
                registry_path=os.path.join(temp, "registry.json"),
            )
            self.assert_survives_gc_and_dies_with_qt(ProfileLibraryManagerDialog(library_manager=manager))

    def test_the_attachment_editor_of_link_leaves_no_wrapper_once_closed(self):
        """The editor is of FreeCAD. An event allocated where its form was reached an event filter as that form: SIGSEGV."""
        doc = App.newDocument("LinkEditorWrapper")
        self.addCleanup(App.closeDocument, doc.Name)
        self.addCleanup(Gui.Selection.clearSelection)
        self.addCleanup(Gui.Control.closeDialog)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.addObject("App::FeaturePython", "Piece"))
        panels = []
        build = TaskAttachmentEditor.AttachmentEditorTaskPanel
        with patch.object(
            TaskAttachmentEditor, "AttachmentEditorTaskPanel", lambda link: panels.append(build(link)) or panels[0]
        ):
            LinkCommand().Activated()
        # Only its own OK and Cancel stop the editor from watching the selection.
        self.addCleanup(Gui.Selection.removeObserver, panels[0])
        self.assertTrue(Gui.Control.activeDialog())

        Gui.Control.closeDialog()

        # At once, with no event processed: what is allocated next can already take the place of the form.
        self.assertEqual(sorted(set(stale_wrappers()) - self.baseline), [])

    def test_create_profiles_leaves_no_widget_once_closed(self):
        """Its second form is never shown: the task view does not delete it."""
        doc = App.newDocument("CreateProfilesForms")
        self.addCleanup(App.closeDocument, doc.Name)
        self.addCleanup(Gui.Control.closeDialog)
        counts = []
        for _ in range(3):
            Gui.Control.showDialog(CreateProfileTaskPanel())
            QtCore.QCoreApplication.processEvents()
            Gui.Control.closeDialog()
            _flush_deferred_deletes()
            counts.append(len(QtWidgets.QApplication.allWidgets()))
        # The first one also makes widgets FreeCAD keeps.
        self.assertEqual(counts[1:], counts[:1] * 2)
        self.assert_no_new_stale_wrappers()

    def test_loadui_form_dropped_by_python_is_deleted_only_by_qt(self):
        panel = CreateBOMTaskPanel()
        form = panel.form
        panel = None
        self.assert_survives_gc_and_dies_with_qt(form)

    def test_library_manager_command_open_and_close_leaves_no_stale_wrappers(self):
        for _ in range(2):
            ManageProfileLibrariesCommand().Activated()
            dialog = getattr(Gui.getMainWindow(), "_frameforge_library_manager", None)
            self.assertIsNotNone(dialog)
            self.assertTrue(dialog.isVisible())
            dialog.close()
            dialog = None
            _flush_deferred_deletes()
        self.assert_no_new_stale_wrappers()


class TestNotificationRows(unittest.TestCase):
    """What ``notified`` of test_error_messages reads: FreeCAD deletes a row for each message past 1000."""

    def test_an_error_raised_while_it_waits_keeps_no_wrapper_of_a_row(self):
        """The error keeps its stack, and with it what ``notified`` had: rows deleted later by FreeCAD, whose wrappers
        PySide then gave for the next widgets at their addresses (SIGABRT and SIGSEGV in weekly shard 5/5)."""
        caught = []

        def fail():
            try:
                raise RuntimeError("while it waits")
            except RuntimeError as error:
                caught.append(error)

        App.Console.PrintWarning("A row to read\n")
        QtCore.QTimer.singleShot(0, fail)
        self.assertIn("A row to read", [text.strip() for text in notified()])
        self.assertEqual(len(caught), 1)
        rows = [item for item in shiboken6.getAllValidWrappers() if isinstance(item, QtWidgets.QTreeWidgetItem)]
        self.assertEqual(len(rows), 0)


if __name__ == "__main__":
    unittest.main()
