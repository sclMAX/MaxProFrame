"""What is wrong with a profile is told where the user looks (odd/tasks/error-messages.md: S1, S2, S3, S5)."""

import math
import sys
import time
import unittest
from unittest.mock import patch

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher  # Registers the native sketch type.
from miter_helpers import use_language
from PySide import QtCore, QtGui, QtWidgets

from freecad.maxproframe import create_profiles_tool
from freecad.maxproframe.create_profiles_tool import CreateProfileTaskPanel
from freecad.maxproframe.edit_profile_tool import EditProfileTaskPanel
from freecad.maxproframe.error_messages import color_errors, tell
from freecad.maxproframe.ff_tools import get_param_group
from freecad.maxproframe.profile_factory import make_profile

Z = App.Vector(0, 0, 1)
REACHED = (
    "{}: the section reaches the axis of the bend at {}: the radius is {} mm and the section reaches {} mm toward the "
    "center. Make the radius larger or move the section away from the center."
)
TOUCHED = (
    "{}: the section reaches the axis of the bend at {}: the radius is {} mm and the section reaches just as far "
    "toward the center. Make the radius larger or move the section away from the center."
)
NOTHING = "Select Edges or set Length to create a profile"


def notified():
    """The messages FreeCAD's notification area lists, once its event loop has run."""
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(100, loop.quit)
    loop.exec_()
    # A slow step leaves the texts of the Report view posted behind the timer.
    QtWidgets.QApplication.processEvents()
    menu = Gui.getMainWindow().findChild(QtWidgets.QPushButton, "notificationArea").menu()
    menu.aboutToShow.emit()
    (tree,) = menu.findChildren(QtWidgets.QTreeWidget)
    # From the model, not from the rows: an error raised in the event loop above keeps this frame, and FreeCAD deletes
    # the rows past 1000 messages while PySide still takes their wrappers as valid.
    model = tree.model()
    return [model.index(row, column).data() or "" for row in range(model.rowCount()) for column in range(4)]


def reported(text):
    """How many times the Report view has ``text``."""
    views = Gui.getMainWindow().findChildren(QtWidgets.QTextEdit)
    return sum(view.toPlainText().count(text) for view in views)


class ErrorCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        use_language(self, "English", "en_US")
        param = get_param_group(writable=True)
        setters = {"Boolean": param.SetBool, "Integer": param.SetInt, "String": param.SetString}
        saved = param.GetContents() or []

        def restore_preferences():
            param.Clear()
            for kind, key, value in saved:
                setters.get(kind, lambda *args: None)(key, value)

        # OK stores the panel defaults.
        self.addCleanup(restore_preferences)
        param.Clear()
        param.SetString("Default Profile Material", "Metal")
        param.SetString("Default Profile Family", "Square Hollow")
        param.SetString("Default Profile Size", "40x3.0")
        self.doc = App.newDocument("ErrorMessages")
        self.doc.UndoMode = 1
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        App.setActiveDocument(name)
        Gui.Selection.clearSelection()
        self.addCleanup(Gui.Selection.clearSelection)

    def arcs(self, count, *others, radius=100):
        """A sketch of ``count`` separate quarter turns of ``radius``, and the curves ``others``."""
        sketch = self.doc.addObject("Sketcher::SketchObject", "Path")
        for index in range(count):
            circle = Part.Circle(App.Vector(1000 * index, 0, 0), Z, radius)
            sketch.addGeometry(Part.ArcOfCircle(circle, 0, math.pi / 2), False)
        for curve in others:
            sketch.addGeometry(curve, False)
        self.doc.recompute()
        return sketch

    def bent(self, sketch, edge="Edge1", **options):
        (profile,) = make_profile([(sketch, [edge])], "Square Hollow", "40x3.0", **options)
        self.doc.recompute()
        return profile


class TestCreateProfilePanel(ErrorCase):
    def panel(self, sketch):
        Gui.Selection.addSelection(self.doc.Name, sketch.Name)
        panel = CreateProfileTaskPanel()

        def close():
            Gui.Selection.removeObserver(panel)
            if not panel._preview_closed:
                panel.reject()
            for form in panel.form:
                form.close()

        self.addCleanup(close)
        panel.open()
        Gui.Selection.addObserver(panel)
        return panel

    def shown(self, panel):
        """The lines of the error area of ``panel``; [] when it is hidden."""
        label = panel.form[0].findChild(QtWidgets.QLabel, "label_errors")
        return label.text().split("\n") if label.isVisibleTo(panel.form[0]) else []

    def test_a_failed_preview_tells_why_until_it_is_corrected(self):
        panel = self.panel(self.arcs(1, Part.Circle(App.Vector(0, 500, 0), Z, 50)))
        (preview,) = panel._objects.values()
        self.assertEqual(self.shown(panel), [])
        notice = panel.label_ignored_selection.text()
        self.assertEqual(notice, "Curved edges are skipped: Path Edge2")

        panel.form_proxy.sb_offset_x.setValue(-105)

        self.assertEqual(self.shown(panel), [REACHED.format(preview.Label, "Edge1", 100, 125)])
        self.assertEqual(panel.label_ignored_selection.text(), notice)
        self.assertTrue(panel.label_ignored_selection.isVisibleTo(panel.form[0]))
        panel.placement_button.click()  # Collapsed: the error is not part of Placement.
        self.assertEqual(len(self.shown(panel)), 1)
        panel.placement_button.click()

        panel.form_proxy.sb_offset_x.setValue(0)

        self.assertEqual(self.shown(panel), [])
        self.assertEqual(panel.label_ignored_selection.text(), notice)

    def test_several_failures_are_one_line_each_up_to_a_limit(self):
        sketch = self.arcs(5)
        panel = self.panel(sketch)
        panel.edge_list_widget.list_widget.selectAll()
        panel.form_proxy.sb_offset_x.setValue(-105)

        shown = self.shown(panel)
        labels = [preview.Label for preview in panel._objects.values()]
        expected = [REACHED.format(label, f"Edge{i}", 100, 125) for i, label in enumerate(labels, 1)]
        self.assertEqual(shown, [*expected[:3], "2 more in error"])

        panel._on_edge_removed((sketch, "Edge1"))
        panel._on_edge_removed((sketch, "Edge2"))
        self.assertEqual(self.shown(panel), expected[2:])

        for edge in ("Edge3", "Edge4", "Edge5"):
            panel._on_edge_removed((sketch, edge))
        self.assertEqual(self.shown(panel), [])

    def test_undo_and_a_correction_outside_the_panel_clear_it(self):
        panel = self.panel(self.arcs(1))
        (preview,) = panel._objects.values()
        panel.form_proxy.sb_offset_x.setValue(-105)
        self.assertEqual(len(self.shown(panel)), 1)
        preview.OffsetX = 0
        self.doc.recompute()
        self.assertEqual(self.shown(panel), [])

        preview.OffsetX = -105
        self.doc.recompute()
        self.assertEqual(len(self.shown(panel)), 1)
        name = preview.Name
        self.doc.undo()
        self.assertIsNone(self.doc.getObject(name))
        self.assertEqual(self.shown(panel), [])

    def test_ok_keeps_the_profile_in_error(self):
        """As before: nothing is lost, and it can be corrected later."""
        panel = self.panel(self.arcs(1))
        (preview,) = panel._objects.values()
        panel.form_proxy.sb_offset_x.setValue(-105)

        self.assertTrue(panel.accept())

        self.assertIn("Invalid", preview.State)
        self.assertEqual(preview.OffsetX.Value, -105)
        preview.OffsetX = 0
        self.doc.recompute()
        self.assertEqual(preview.getStatusString(), "Valid")

    def test_edit_profile_tells_it_when_opened_and_until_it_is_corrected(self):
        profile = self.bent(self.arcs(1), offset_x=-105)
        self.assertIn("Invalid", profile.State)
        panel = EditProfileTaskPanel(profile)
        self.addCleanup(lambda: [form.close() for form in panel.form])
        panel.open()
        self.addCleanup(panel.reject)
        self.assertEqual(self.shown(panel), [REACHED.format(profile.Label, "Edge1", 100, 125)])
        panel.form_proxy.sb_offset_x.setValue(0)
        self.assertEqual(self.shown(panel), [])
        panel.form_proxy.sb_offset_x.setValue(-100)
        self.assertEqual(self.shown(panel), [REACHED.format(profile.Label, "Edge1", 100, 120)])


class TestCreateProfileOk(ErrorCase):
    """What stops OK in the panel as FreeCAD opens it, without a window (S4)."""

    def setUp(self):
        super().setUp()
        box = patch.object(create_profiles_tool.QtGui.QMessageBox, "exec_")
        self.window = box.start()
        self.addCleanup(box.stop)
        self.sketch = self.arcs(1)
        self.before = self.state()

    def state(self):
        return [obj.Name for obj in self.doc.Objects], self.doc.UndoCount

    def open(self):
        """The panel in the task view, and its OK button."""
        panel = CreateProfileTaskPanel()
        Gui.Selection.addObserver(panel)
        self.addCleanup(Gui.Selection.removeObserver, panel)
        Gui.Control.showDialog(panel)
        self.addCleanup(Gui.Control.closeDialog)
        boxes = Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox)
        (button,) = filter(None, (box.button(QtWidgets.QDialogButtonBox.Ok) for box in boxes))
        return panel, button

    def shown(self, panel):
        label = panel.label_errors
        return label.text() if label.isVisibleTo(panel.form[0]) else None

    def test_nothing_to_make_is_told_in_the_panel_until_there_is_something(self):
        def set_length(panel):
            panel.form_proxy.sb_length.setValue(100)

        def select_edge(panel):
            Gui.Selection.addSelection(self.doc.Name, self.sketch.Name, "Edge1")

        for action, correct in (("ok", set_length), ("ok", select_edge), ("apply", set_length), ("apply", select_edge)):
            with self.subTest(action=action, correct=correct.__name__):
                panel, button = self.open()
                self.assertIsNone(self.shown(panel))
                notified()  # The first panel of a FreeCAD still changes the document in its event loop.
                opened = self.state()
                reports = reported(NOTHING)
                if action == "ok":
                    button.click()
                else:
                    self.assertFalse(panel.apply())

                self.window.assert_not_called()
                self.assertTrue(Gui.Control.activeDialog())
                self.assertEqual(self.shown(panel), NOTHING)
                self.assertFalse(any(NOTHING in message for message in notified()))
                self.assertEqual(reported(NOTHING), reports + 1)
                self.assertEqual(self.state(), opened)
                self.sketch.touch()
                self.doc.recompute()
                self.assertEqual(self.shown(panel), NOTHING)
                panel.form_proxy.sb_offset_x.setValue(5)
                self.assertEqual(self.shown(panel), NOTHING)

                correct(panel)

                self.assertEqual(len(panel._objects), 1)
                self.assertIsNone(self.shown(panel))
                self.assertEqual(reported(NOTHING), reports + 1)
                panel.reject()
                Gui.Control.closeDialog()
                Gui.Selection.clearSelection()
                self.assertEqual(self.state(), self.before)

    def told_below_the_fold(self):
        """The panel in a window shorter than it, its scroll area, after an OK with nothing to make."""
        window = Gui.getMainWindow()
        size, shown = window.size(), window.isVisible()
        self.addCleanup(lambda: (window.resize(size), window.setVisible(shown)))
        window.resize(1200, 700)
        window.show()
        panel, button = self.open()
        area = panel.label_errors.parentWidget()
        while not isinstance(area, QtWidgets.QScrollArea):
            area = area.parentWidget()
        button.click()
        self.wait_for(lambda: self.place(panel, area.widget())[0] > area.viewport().height())
        return panel, area

    def place(self, panel, widget):
        """Where the text starts and ends in ``widget``, from its top."""
        label = panel.label_errors
        top = label.mapTo(widget, QtCore.QPoint(0, 0)).y()
        return top, top + label.height()

    def in_sight(self, panel, area):
        top, bottom = self.place(panel, area.viewport())
        return 0 <= top and bottom <= area.viewport().height()

    def wait_for(self, condition):
        """Run the event loop until ``condition``: FreeCAD lays the panel out in several steps, slower on some systems."""
        deadline = time.monotonic() + 20
        while not condition():
            self.assertLess(time.monotonic(), deadline, "the panel did not get there")
            notified()

    def test_it_is_scrolled_into_sight(self):
        """The panel is taller than most screens, and the text is below the part it opens with."""
        panel, area = self.told_below_the_fold()
        self.wait_for(lambda: self.in_sight(panel, area))

    def test_it_stays_in_sight_while_the_panel_is_still_laid_out(self):
        panel, area = self.told_below_the_fold()
        self.wait_for(lambda: self.in_sight(panel, area))

        for height in (400, 600):
            before = self.place(panel, area.widget())[0]
            panel.edge_list_widget.setFixedHeight(height)  # What is above it takes its size after the text is told.
            self.wait_for(lambda before=before: self.place(panel, area.widget())[0] > before)
            self.wait_for(lambda: self.in_sight(panel, area))

    def test_the_user_can_scroll_away_from_it(self):
        panel, area = self.told_below_the_fold()
        self.wait_for(lambda: self.in_sight(panel, area))

        bar = area.verticalScrollBar()
        bar.triggerAction(QtWidgets.QAbstractSlider.SliderToMinimum)
        before = self.place(panel, area.widget())[0]
        panel.edge_list_widget.setFixedHeight(400)
        self.wait_for(lambda: self.place(panel, area.widget())[0] > before)
        notified()

        self.assertEqual(bar.value(), bar.minimum())

    def failing_ok(self, panel, button, reason, deferred):
        """Click OK on a profile that fails with ``reason``; the notifications it adds."""
        text = f"Failed to create profile: {reason}"
        panel.form_proxy.sb_length.setValue(100)
        self.assertEqual(len(panel._objects), 1)
        with (
            patch.object(panel, "_needs_first_custom_import", return_value=deferred),
            patch.object(panel, "update_profile", side_effect=RuntimeError(reason)),
        ):
            button.click()
            messages = notified()  # Its event loop runs the deferred OK.
        self.window.assert_not_called()
        self.assertEqual(reported(text), 1)
        self.assertEqual(self.state(), self.before)
        self.assertFalse(self.doc.HasPendingTransaction)
        return sum(text in message for message in messages)

    def test_a_failed_creation_is_told_in_the_panel_that_stays_open(self):
        panel, button = self.open()
        button.click()
        self.assertEqual(self.shown(panel), NOTHING)

        self.assertEqual(self.failing_ok(panel, button, "kept open", deferred=False), 0)

        self.assertTrue(Gui.Control.activeDialog())
        self.assertEqual(self.shown(panel), "Failed to create profile: kept open")
        self.doc.recompute()
        self.assertEqual(self.shown(panel), "Failed to create profile: kept open")

    def test_a_failed_creation_is_notified_once_the_panel_is_closed(self):
        panel, button = self.open()

        self.assertEqual(self.failing_ok(panel, button, "already closed", deferred=True), 1)

        self.assertFalse(Gui.Control.activeDialog())

    def click(self, name):
        """Click the button ``name`` of the task view."""
        boxes = Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox)
        (button,) = filter(None, (box.button(getattr(QtWidgets.QDialogButtonBox, name)) for box in boxes))
        button.click()

    def profiles(self):
        return [obj for obj in self.doc.Objects if hasattr(obj, "ProfileLength")]

    def fail_ok(self, panel, reason, error=RuntimeError):
        """An OK that fails in ``panel`` and leaves it open, without previews."""
        with patch.object(panel, "create_or_update_profile", side_effect=error(reason)):
            self.click("Ok")
        self.assertTrue(Gui.Control.activeDialog())
        self.assertEqual(self.shown(panel), f"Failed to create profile: {reason}")
        self.assertEqual(self.profiles(), [])

    def test_after_a_failed_ok_a_change_brings_the_preview_back_and_ok_creates_it_once(self):
        for error in (RuntimeError, ReferenceError):
            with self.subTest(error=error.__name__):
                panel, _button = self.open()
                panel.form_proxy.sb_length.setValue(100)
                self.fail_ok(panel, "not now", error)
                self.assertEqual(self.state(), self.before)

                panel.form_proxy.sb_length.setValue(200)

                (preview,) = self.profiles()
                self.assertAlmostEqual(preview.ProfileLength, 200)
                self.assertIsNone(self.shown(panel))
                self.click("Ok")
                self.assertFalse(Gui.Control.activeDialog())
                self.assertEqual(self.profiles(), [preview])
                self.assertEqual(preview.getStatusString(), "Valid")
                self.assertEqual(preview.ViewObject.Transparency, 0)
                self.assertEqual(self.doc.UndoCount, self.before[1] + 1)
                self.doc.undo()
                self.assertEqual(self.state(), self.before)

    def test_after_a_failed_ok_the_edges_are_still_edited_one_by_one(self):
        self.sketch = self.arcs(2)
        self.before = self.state()
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(self.doc.Name, self.sketch.Name, edge)
        panel, _button = self.open()
        first, second = panel._edge_properties
        self.assertEqual(len(self.profiles()), 2)
        self.fail_ok(panel, "not now")
        self.assertEqual(self.state(), self.before)

        panel.edge_list_widget.select_edge(second)
        self.assertEqual(self.shown(panel), "Failed to create profile: not now")
        panel.form_proxy.sb_offset_x.setValue(5)

        self.assertIsNone(self.shown(panel))
        self.assertEqual(list(panel._objects), [first, second])
        self.assertEqual([panel._objects[key].OffsetX for key in (first, second)], [0, 5])
        self.assertCountEqual(self.profiles(), panel._objects.values())
        panel.form_proxy.sb_offset_x.setValue(-105)
        reached = panel._objects[second]
        self.assertEqual(self.shown(panel), f"{reached.Label}: {reached.getStatusString().split(': ', 1)[1]}")
        panel.form_proxy.sb_offset_x.setValue(7)
        self.assertIsNone(self.shown(panel))
        self.click("Ok")
        self.assertFalse(Gui.Control.activeDialog())
        self.assertEqual(sorted(profile.OffsetX for profile in self.profiles()), [0, 7])
        self.assertEqual(self.doc.UndoCount, self.before[1] + 1)

    def test_after_a_failed_ok_the_selection_still_adds_and_removes_edges(self):
        self.sketch = self.arcs(2)
        self.before = self.state()
        Gui.Selection.addSelection(self.doc.Name, self.sketch.Name, "Edge1")
        panel, _button = self.open()
        (first,) = panel._edge_properties
        self.fail_ok(panel, "not now")

        Gui.Selection.addSelection(self.doc.Name, self.sketch.Name, "Edge2")

        self.assertIsNone(self.shown(panel))
        self.assertEqual(len(self.profiles()), 2)
        self.fail_ok(panel, "again")
        panel.edge_list_widget.edgeRemoved.emit(first)
        self.assertIsNone(self.shown(panel))
        (left,) = self.profiles()
        self.assertEqual(list(left.Target[1]), ["Edge2"])

        self.fail_ok(panel, "the last one")
        panel.edge_list_widget.edgeRemoved.emit(*panel._edge_properties)
        self.assertIsNone(self.shown(panel))
        self.assertEqual(self.state()[0], self.before[0])

    def test_after_a_failed_ok_a_preview_that_still_fails_tells_its_own_reason(self):
        panel, _button = self.open()
        panel.form_proxy.sb_length.setValue(100)
        self.fail_ok(panel, "the first reason")
        self.doc.recompute()
        self.assertEqual(self.shown(panel), "Failed to create profile: the first reason")

        # As before OK, the live preview leaves its error to sys.excepthook.
        with (
            patch.object(sys, "excepthook"),
            patch.object(panel, "create_or_update_profile", side_effect=RuntimeError("the second reason")),
        ):
            panel.form_proxy.sb_length.setValue(150)
        self.assertEqual(self.shown(panel), "Failed to create profile: the second reason")

        panel.form_proxy.sb_length.setValue(200)
        self.assertIsNone(self.shown(panel))
        self.assertEqual(len(self.profiles()), 1)

    def test_after_a_failed_ok_the_part_is_made_again(self):
        Gui.Selection.addSelection(self.doc.Name, self.sketch.Name, "Edge1")
        panel, _button = self.open()
        panel.form_proxy.rb_profiles_in_part.setChecked(True)
        self.assertIsNotNone(self.sketch.getParentGeoFeatureGroup())
        self.fail_ok(panel, "not now")
        self.assertEqual(self.state(), self.before)
        self.assertIsNone(self.sketch.getParentGeoFeatureGroup())

        panel.form_proxy.sb_offset_x.setValue(5)
        self.click("Ok")

        self.assertFalse(Gui.Control.activeDialog())
        (part,) = self.doc.findObjects("App::Part")
        (profile,) = self.profiles()
        self.assertCountEqual([obj for obj in part.Group if obj in (self.sketch, profile)], [self.sketch, profile])

    def test_after_a_failed_ok_cancel_and_close_leave_nothing(self):
        def cancel(panel):
            self.click("Cancel")

        def close(panel):
            Gui.Control.closeDialog()
            QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)

        for leave in (cancel, close):
            for corrected in (False, True):
                with (
                    self.subTest(leave=leave.__name__, corrected=corrected),
                    # FreeCAD looks the slots up when the panel starts observing.
                    patch.object(CreateProfileTaskPanel, "slotRecomputedDocument") as recomputed,
                    patch.object(CreateProfileTaskPanel, "clearSelection") as cleared,
                ):
                    panel, _button = self.open()
                    panel.form_proxy.sb_length.setValue(100)
                    self.fail_ok(panel, "not now")
                    for observed in (recomputed, cleared):
                        observed.reset_mock()
                    Gui.Selection.addSelection(self.doc.Name, self.sketch.Name)
                    Gui.Selection.clearSelection()
                    self.assertEqual(cleared.call_count, 1)
                    self.sketch.touch()
                    self.doc.recompute()
                    self.assertEqual(recomputed.call_count, 1)
                    if corrected:
                        panel.edge_list_widget.edgeRemoved.emit(*panel._edge_properties)
                        panel.form_proxy.sb_length.setValue(200)
                        self.assertEqual(len(self.profiles()), 1)

                    leave(panel)

                    self.assertFalse(Gui.Control.activeDialog())
                    self.assertEqual(self.state(), self.before)
                    self.assertFalse(self.doc.HasPendingTransaction)
                    for observed in (recomputed, cleared):
                        observed.reset_mock()
                    Gui.Selection.addSelection(self.doc.Name, self.sketch.Name)
                    Gui.Selection.clearSelection()
                    self.sketch.touch()
                    self.doc.recompute()
                    recomputed.assert_not_called()
                    cleared.assert_not_called()
                    self.assertEqual(self.state(), self.before)


class TestReadable(ErrorCase):
    @staticmethod
    def luminance(color):
        parts = (color.redF(), color.greenF(), color.blueF())
        red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    def test_the_errors_are_read_on_the_background_of_any_theme(self):
        """The backgrounds of the FreeCAD themes; 4.5 is the contrast WCAG asks of a text."""
        style = self.app.styleSheet()
        self.addCleanup(self.app.setStyleSheet, style)
        for ink, paper in (
            ("#000000", "#fafafa"),
            ("#000000", "#f0f0f0"),
            ("#ffffff", "#2d2d2d"),
            ("#ffffff", "#5a5a5a"),
        ):
            with self.subTest(paper=paper):
                self.app.setStyleSheet(f"QWidget {{ color: {ink}; background-color: {paper}; }}")
                label = QtWidgets.QLabel("Why")
                self.addCleanup(label.deleteLater)
                color_errors(label)
                label.ensurePolished()
                color = label.palette().color(label.foregroundRole())
                self.assertGreater(color.red(), color.blue())  # Still an orange, not the ink of the theme.
                dark, light = sorted((self.luminance(color), self.luminance(QtGui.QColor(paper))))
                self.assertGreaterEqual((light + 0.05) / (dark + 0.05), 4.5)


class TestAxisText(ErrorCase):
    def test_it_measures_the_section_where_it_is(self):
        """From the path line toward the center, both numbers; the section is 40 wide, its corners of radius 6."""
        sketch = self.arcs(1)
        corner = 14 * math.sqrt(2) + 6  # From its middle.
        for options, reach in (
            ({"offset_x": -105}, "125"),
            ({"offset_x": -300}, "320"),
            ({"offset_x": -80.24}, "100.2"),
            ({"offset_x": -80, "rotation": 45}, f"{80 + corner:.1f}"),
            ({"offset_x": -80, "alignment": (2, 1)}, "120"),
            ({"offset_x": -80, "alignment": (2, 1), "offset_y": 500}, "120"),
            # It touches the axis, or passes it by less than what is shown: no two equal numbers.
            ({"offset_x": -80}, None),
            ({"offset_x": -80.04}, None),
        ):
            with self.subTest(**options):
                profile = self.bent(sketch, **options)
                self.assertIn("Invalid", profile.State)
                text = TOUCHED if reach is None else REACHED
                self.assertEqual(profile.getStatusString(), text.format(profile.Label, "Edge1", 100, reach))

    def test_it_is_told_in_the_language_of_the_user(self):
        sketch = self.arcs(1)
        for language, locale, reached, touched in (
            (
                "Spanish",
                "es_ES",
                "{}: la sección alcanza el eje de la curva en Edge1: el radio es 100 mm y el perfil llega a 125 mm "
                "hacia el centro. Agrandá el radio o corré el perfil hacia afuera.",
                "{}: la sección alcanza el eje de la curva en Edge1: el radio es 100 mm y el perfil llega justo hasta "
                "el centro. Agrandá el radio o corré el perfil hacia afuera.",
            ),
            (
                "Russian",
                "ru_RU",
                "{}: сечение достигает оси изгиба на Edge1: радиус равен 100 мм, а профиль доходит до 125 мм в сторону "
                "центра. Увеличьте радиус или сместите профиль наружу.",
                "{}: сечение достигает оси изгиба на Edge1: радиус равен 100 мм, и профиль доходит точно до центра. "
                "Увеличьте радиус или сместите профиль наружу.",
            ),
        ):
            use_language(self, language, locale)
            for offset, text in ((-105, reached), (-80, touched)):
                with self.subTest(language=language, offset=offset):
                    profile = self.bent(sketch, offset_x=offset)
                    self.assertEqual(profile.getStatusString(), text.format(profile.Label))


class TestNotification(ErrorCase):
    def test_freecad_notifies_each_profile_a_sketch_edit_breaks(self):
        """S3 stands on it: FreeCAD shows them in one box, so the add-on adds no notification of its own."""
        sketch = self.arcs(2)
        profiles = [self.bent(sketch, edge) for edge in ("Edge1", "Edge2")]
        self.assertEqual([profile.getStatusString() for profile in profiles], ["Valid"] * 2)
        for index in range(2):
            sketch.setDatum(sketch.addConstraint(Sketcher.Constraint("Radius", index, 100)), 15)
        self.doc.recompute()

        shown = notified()
        for index, profile in enumerate(profiles, 1):
            text = REACHED.format(profile.Label, f"Edge{index}", 15, 20)
            self.assertEqual(profile.getStatusString(), text)
            self.assertEqual(sum(text in message for message in shown), 1, shown)

    def test_without_a_panel_freecad_notifies_and_the_console_gets_it_once(self):
        tell("Told without a panel")

        self.assertEqual(sum("Told without a panel" in message for message in notified()), 1)
        self.assertEqual(reported("Told without a panel"), 1)

    def test_a_panel_shows_it_and_the_console_gets_it_once_without_a_notification(self):
        label = QtWidgets.QLabel()
        self.addCleanup(label.deleteLater)
        label.hide()
        tell("Told in a panel", label)

        self.assertEqual(label.text(), "Told in a panel")
        self.assertFalse(label.isHidden())
        self.assertFalse(any("Told in a panel" in message for message in notified()))
        self.assertEqual(reported("Told in a panel"), 1)
