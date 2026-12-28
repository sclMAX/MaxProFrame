"""The messages of the Extend / Cut and Drill Hole panels are in the visible part of the panel (odd/tasks/error-messages.md,
E6): both are taller than most screens, with the messages at their end."""

import time

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from test_drill_hole_geometry import UP
from test_drill_hole_panel import DrillHolePanelFixture
from test_error_messages import notified
from test_extend_cut_side import UNCLEAR, SideCase

from freecad.maxproframe.create_extend_cut_tool import ExtendCutTaskPanel, show_panel


class SightCase:
    def small_window(self):
        window = Gui.getMainWindow()
        size, shown = window.size(), window.isVisible()
        self.addCleanup(lambda: (window.resize(size), window.setVisible(shown)))
        window.resize(1200, 700)
        window.show()

    def area(self, label):
        area = label.parentWidget()
        while not isinstance(area, QtWidgets.QScrollArea):
            area = area.parentWidget()
        return area

    def show_dock(self, widget):
        """FreeCAD 1.1 may keep the dock of the panel, or the overlay the dock is in, hidden in a test run,
        and leaves it a few pixels tall."""
        area = container = self.area(widget)
        self.addCleanup(area.setMinimumHeight, area.minimumHeight())
        area.setMinimumHeight(350)
        while container is not None:
            if container.isHidden():
                container.show()
            container = container.parentWidget()
        self.wait_for(widget.isVisible)

    def in_sight(self, widget):
        area = self.area(widget)
        top = widget.mapTo(area.viewport(), QtCore.QPoint(0, 0)).y()
        return widget.isVisible() and 0 <= top and top + widget.height() <= area.viewport().height()

    def wait_for(self, condition):
        deadline = time.monotonic() + 20
        while not condition():
            self.assertLess(time.monotonic(), deadline, "the panel did not get there")
            notified()


class TestExtendCut(SightCase, SideCase):
    def open(self, *selection, **options):
        self.small_window()
        panel = ExtendCutTaskPanel(*selection, **options)
        self.addCleanup(lambda: panel._closed or panel.reject())
        show_panel(panel)
        self.addCleanup(Gui.Control.closeDialog)
        return panel

    def test_the_reason_and_the_row_to_flip(self):
        self.doc.UndoMode = 1
        body, other, target = self.profile(0, 400), self.profile(0, 500), self.beam(180)
        panel = self.open([(target, ("",)), (other, ("",)), (body, ("",))])
        label = panel.form.message_label
        self.assertIn(UNCLEAR.format(body.Label, target.Label), label.text())
        self.show_dock(label)
        self.wait_for(lambda: self.in_sight(label))
        # The button the text names is ready for the profile that asks for its side.
        self.assertTrue(panel.form.flip_button.isEnabled())
        self.assertEqual(
            [item.text() for item in panel.form.profiles_list.selectedItems()], [f"{body.Label} ({body.Name})"]
        )
        panel.form.flip_button.click()
        self.assertEqual(label.text(), "")
        self.assertEqual(panel.keep_ends, {body.Name: "End"})

    def test_a_row_the_user_selected_stays(self):
        body, other, target = self.profile(0, 400), self.profile(0, 500), self.beam(180)
        panel = self.open([(target, ("",)), (other, ("",))])
        panel.form.profiles_list.item(0).setSelected(True)
        panel._add_profile(body)
        panel._changed()
        panel._update_preview()
        self.assertIn("the side to keep is not clear", panel.form.message_label.text())
        self.assertNotIn(1, [index.row() for index in panel.form.profiles_list.selectedIndexes()])


class TestDrillHole(SightCase, DrillHolePanelFixture):
    def test_the_warning_and_the_field_that_brings_it(self):
        body = self.tube()
        hole = self.hole(body, self.face_towards(body, UP), self.vertex_at(body, (-50, -25, 25)), 30.0, 25.0)
        self.small_window()
        panel = self.edit(hole)
        label, count = panel.form.warning_label, panel.form.spin_across_forward_count
        self.show_dock(panel.form.message_label)
        panel.form.groupBox_pattern.setChecked(True)
        count.setFocus()
        count.setValue(3)  # Past the width of the face: they cut nothing.

        self.wait_for(lambda: not label.isHidden() and label.text() != "" and self.in_sight(label))

        area = self.area(count)
        self.assertTrue(self.in_sight(count), (area.viewport().height(), area.widget().height()))
