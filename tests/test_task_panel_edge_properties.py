import os
import re
import shutil
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

from freecad.maxproframe.alignment_widget import AlignmentWidget
from freecad.maxproframe.create_profiles_tool import CreateProfileTaskPanel
from freecad.maxproframe.edit_profile_tool import EditProfileTaskPanel
from freecad.maxproframe.ff_tools import get_param_group, translate
from freecad.maxproframe.library_manager import LibraryManager
from freecad.maxproframe.profile import Profile


class TestTaskPanelEdgeProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FREECAD_QT_QPA_PLATFORM"] = "offscreen"
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["test"])

    def setUp(self):
        # Earlier suites may leave a non-English locale installed; these assertions expect English text.
        prefs = App.ParamGet("User parameter:BaseApp/Preferences/General")
        language, locale, default = prefs.GetString("Language", ""), Gui.getLocale(), QtCore.QLocale()

        def restore_language():
            prefs.SetString("Language", language)
            Gui.setLocale(locale)
            Gui.updateLocale()
            QtCore.QLocale.setDefault(default)

        self.addCleanup(restore_language)
        prefs.SetString("Language", "English")
        Gui.setLocale("English")
        Gui.updateLocale()
        QtCore.QLocale.setDefault(QtCore.QLocale("en_US"))
        self.test_user_dir = tempfile.mkdtemp(prefix="ff_test_edge_props_")
        self.manager = LibraryManager(user_dir=self.test_user_dir)
        self.doc_count = 0
        self.created_docs = []
        self.panels = []
        self.msg_stack = ExitStack()
        self.msg_stack.enter_context(
            patch.object(QtWidgets.QMessageBox, "exec_", return_value=QtWidgets.QMessageBox.Ok)
        )
        if hasattr(QtGui, "QMessageBox") and QtGui.QMessageBox is not QtWidgets.QMessageBox:
            self.msg_stack.enter_context(patch.object(QtGui.QMessageBox, "exec_", return_value=QtGui.QMessageBox.Ok))
        self.addCleanup(self.msg_stack.close)

    def tearDown(self):
        for panel in self.panels:
            try:
                panel.reject()
            except Exception:
                pass
            try:
                panel.clean()
            except Exception:
                pass
            for f in getattr(panel, "form", []):
                try:
                    f.close()
                except Exception:
                    pass
        if hasattr(Gui, "Selection"):
            try:
                Gui.Selection.clearSelection()
            except Exception:
                pass
        try:
            param = get_param_group(writable=True)
            param.RemBool("Default Pre Extend")
            param.RemBool("Default Mirror Horizontally")
            param.RemBool("Default Mirror Vertically")
        except Exception:
            pass
        for doc_name in self.created_docs:
            try:
                doc = App.getDocument(doc_name) if hasattr(App, "getDocument") else None
                if doc:
                    try:
                        doc.abortTransaction()
                    except Exception:
                        pass
                App.closeDocument(doc_name)
            except Exception:
                pass
        if os.path.exists(self.test_user_dir):
            shutil.rmtree(self.test_user_dir)

    def _new_doc(self, prefix="TestDoc"):
        self.doc_count += 1
        name = f"{prefix}_{self.doc_count}_{id(self)}"
        doc = App.newDocument(name)
        App.setActiveDocument(name)
        self.created_docs.append(name)
        return doc

    def _select_square_hollow(self, panel):
        """Use a family whose width and height are editable."""
        panel.form_proxy.combo_material.setCurrentText("Metal")
        panel.form_proxy.combo_family.setCurrentText("Square Hollow")

    def _create_rectangle_sketch(self, doc, name="RectanglePath", width=100.0, height=80.0):
        sk = doc.addObject("Sketcher::SketchObject", name)
        p1 = App.Vector(0, 0, 0)
        p2 = App.Vector(width, 0, 0)
        p3 = App.Vector(width, height, 0)
        p4 = App.Vector(0, height, 0)
        sk.addGeometry(Part.LineSegment(p1, p2), False)
        sk.addGeometry(Part.LineSegment(p2, p3), False)
        sk.addGeometry(Part.LineSegment(p3, p4), False)
        sk.addGeometry(Part.LineSegment(p4, p1), False)
        doc.recompute()
        return sk

    def test_s1_collapsible_sections_and_profile_name(self):
        """S1: Profile, Placement, and Advanced sections; Advanced is collapsible and collapsed by default."""
        doc = self._new_doc("DocS1")
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()

        # Profile and Placement sections are visible
        self.assertTrue(panel.form[0].groupBox.isVisibleTo(panel.form[0]))
        self.assertTrue(panel.form[0].groupBox_4.isVisibleTo(panel.form[0]))

        placement = panel.form[0].groupBox_4
        layout = placement.layout()
        mirror_row = next(
            row
            for row in range(layout.rowCount())
            if (item := layout.itemAt(row, QtWidgets.QFormLayout.SpanningRole)) is not None
            and item.layout() is not None
            and item.layout().indexOf(panel.btn_mirror_h) >= 0
        )
        self.assertEqual(mirror_row, layout.rowCount() - 1)
        group = panel.advanced_button.parentWidget()
        self.assertIs(group.parentWidget(), placement.parentWidget())
        outer = panel.form[0].layout()
        self.assertEqual(outer.indexOf(group), outer.indexOf(placement) + 1)
        self.assertIs(panel.advanced_content.parentWidget(), group)
        self.assertIs(panel.form_proxy.groupBox_5.parentWidget(), panel.advanced_content)
        self.assertIs(panel.form_proxy.sb_unitprice.parentWidget(), panel.advanced_content)
        self.assertFalse(placement.isAncestorOf(group))
        print(
            "settings sibling order:",
            outer.indexOf(placement),
            outer.indexOf(group),
            "parents:",
            placement.parentWidget().objectName(),
            group.parentWidget().objectName(),
        )
        placement = panel.form[0]
        self.assertEqual(panel.advanced_button.text(), " " + translate("MaxProFrame", "Settings"))
        self.assertEqual(panel.form_proxy.groupBox_5.title(), "")
        self.assertTrue(panel.form_proxy.groupBox_5.isFlat())
        self.assertFalse(panel.advanced_button.isChecked())
        self.assertFalse(panel.advanced_content.isVisibleTo(placement))
        panel.advanced_button.setChecked(True)
        self.assertTrue(panel.advanced_content.isVisibleTo(placement))
        controls = [
            getattr(panel.form_proxy, name)
            for name in (
                "rb_profiles_in_place",
                "rb_profiles_in_part",
                "rb_profiles_in_group",
                "cb_sketch_in_name",
                "cb_family_in_name",
                "cb_size_in_name",
                "cb_prefix_profile_in_name",
            )
        ]
        for control in controls:
            self.assertTrue(control.isVisibleTo(placement))
        controls[1].setChecked(True)
        controls[3].setChecked(not controls[3].isChecked())
        checked = controls[3].isChecked()
        price = panel.form_proxy.sb_unitprice
        self.assertTrue(price.isVisibleTo(placement))
        price.setValue(12.5)
        panel.advanced_button.setChecked(False)
        self.assertFalse(panel.advanced_content.isVisibleTo(placement))
        panel.advanced_button.setChecked(True)
        self.assertTrue(controls[1].isChecked())
        self.assertEqual(controls[3].isChecked(), checked)
        self.assertEqual(price.value(), 12.5)
        # Combined bevels remain an internal compatibility control, not a panel option.
        self.assertFalse(panel.form_proxy.cb_combined_bevel.isVisibleTo(panel._legacy_form))

        # Profile name label displays current size
        self.assertTrue(hasattr(panel, "label_profile_name"))
        size_text = panel.form_proxy.combo_size.currentText()
        self.assertIn(size_text, panel.label_profile_name.text())

    def test_configuration_heading_style_and_keyboard(self):
        self._new_doc("DocSettingsHeading")
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        form = panel.form[0]
        form.resize(420, 900)
        # Representative OpenDark rules: group title spacing and styled tool buttons.
        form.setStyleSheet("""
            QWidget { background-color: #282828; color: #eeeeee; }
            QGroupBox { margin-top: 1.5ex; padding-top: 10px; border-top: 3px solid #777777; }
            QToolButton { border: 1px solid #4488cc; background-color: #333333; }
            QToolButton:checked { background-color: #2266aa; }
            QFrame { border: 0px solid transparent; }
        """)
        form.show()
        self.app.processEvents()
        button = panel.advanced_button
        placement = form.groupBox_4
        group = button.parentWidget()
        header = next(filter(None, (group.layout().itemAt(i).layout() for i in range(group.layout().count()))))
        placement = form
        lines = [
            header.itemAt(i).widget()
            for i in range(header.count())
            if isinstance(header.itemAt(i).widget(), QtWidgets.QFrame)
        ]
        self.assertEqual(len(lines), 1)
        line = lines[0]
        visual_dir = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), ".freecad-test", "profile-placement-collapse-visual"
        )
        os.makedirs(visual_dir, exist_ok=True)
        self.assertTrue(placement.grab().save(os.path.join(visual_dir, "settings-collapsed.png")))
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
        self.app.processEvents()
        self.assertTrue(placement.grab().save(os.path.join(visual_dir, "settings-expanded.png")))
        self.assertTrue(panel.advanced_content.isVisibleTo(placement))
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
        self.app.processEvents()
        print("settings geometry:", placement.width(), header.geometry(), button.geometry(), line.geometry())
        self.assertGreater(line.width(), 40, "heading rule must fill the remaining row")
        image = line.grab().toImage()
        colors = {image.pixelColor(x, y).rgba() for x in range(image.width()) for y in range(image.height())}
        self.assertGreater(len(colors), 1, "heading rule must actually render under a dark theme")
        self.assertEqual(line.frameShape(), QtWidgets.QFrame.HLine)
        self.assertTrue(button.font().bold())
        self.assertTrue(button.autoRaise())
        self.assertTrue(button.icon().isNull())
        self.assertEqual(button.arrowType(), QtCore.Qt.RightArrow)
        for section in (panel.profile_button, panel.placement_button):
            row = next(
                form.layout().itemAt(i).layout()
                for i in range(form.layout().count())
                if form.layout().itemAt(i).layout() is not None
                and form.layout().itemAt(i).layout().indexOf(section) >= 0
            )
            rule = row.itemAt(1).widget()
            self.assertEqual(type(rule), type(line))
            self.assertTrue(section.font().bold())
            self.assertTrue(section.autoRaise())
            self.assertIn("palette(highlight)", section.styleSheet())
            self.assertGreater(rule.width(), 40)
            self.assertGreater(rule.geometry().left(), section.geometry().right())
            self.assertLessEqual(abs(rule.geometry().center().y() - section.geometry().center().y()), 2)
        self.assertGreater(line.geometry().left(), button.geometry().right())
        self.assertLessEqual(abs(line.geometry().center().y() - button.geometry().center().y()), 2)
        self.assertIn("margin-top: 0", panel.form_proxy.groupBox_5.styleSheet())
        form.window().activateWindow()
        self.app.setActiveWindow(form.window())
        button.setFocus(QtCore.Qt.TabFocusReason)
        self.app.processEvents()
        QtTest.QTest.keyClick(button, QtCore.Qt.Key_Space)
        self.app.processEvents()
        self.assertTrue(button.hasFocus())
        self.assertEqual(button.arrowType(), QtCore.Qt.DownArrow)
        self.assertTrue(panel.advanced_content.isVisibleTo(placement))
        QtTest.QTest.keyClick(button, QtCore.Qt.Key_Space)
        self.assertEqual(button.arrowType(), QtCore.Qt.RightArrow)
        self.assertFalse(panel.advanced_content.isVisibleTo(placement))

    def test_profile_placement_independent_collapse(self):
        doc, sk, panel = self._canvas_panel()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        panel.set_rotation(90)
        panel.btn_mirror_h.setChecked(True)
        form = panel.form[0]
        form.resize(420, 900)
        form.setStyleSheet("QWidget { background: #282828; color: #eeeeee; } QFrame { border: 0; }")
        form.show()
        self.app.processEvents()
        profile, placement = panel.profile_button, panel.placement_button
        groups = (form.groupBox, form.groupBox_4)
        self.assertTrue(profile.isChecked())
        self.assertTrue(placement.isChecked())
        self.assertFalse(panel.advanced_button.isChecked())
        self.assertTrue(all(group.isVisibleTo(form) for group in groups))
        obj = panel._objects[(sk, "Edge1")]

        def state():
            return (
                panel.form_proxy.combo_size.currentText(),
                panel.get_rotation(),
                panel.btn_mirror_h.isChecked(),
                panel.edge_list_widget.get_selected_edges(),
                [(s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()],
                obj.Shape.exportBrepToString(),
                obj.RotationAngle,
                obj.MirrorH,
                panel.form_proxy.label_image.pixmap().cacheKey(),
            )

        before = state()
        visual = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), ".freecad-test", "profile-placement-collapse-visual"
        )
        os.makedirs(visual, exist_ok=True)
        QtTest.QTest.mouseClick(profile, QtCore.Qt.LeftButton)
        self.app.processEvents()
        self.assertFalse(groups[0].isVisibleTo(form))
        self.assertTrue(groups[1].isVisibleTo(form))
        self.assertEqual(state(), before)
        self.assertTrue(form.grab().save(os.path.join(visual, "profile-collapsed.png")))
        form.window().activateWindow()
        self.app.setActiveWindow(form.window())
        placement.setFocus(QtCore.Qt.TabFocusReason)
        QtTest.QTest.keyClick(placement, QtCore.Qt.Key_Space)
        self.app.processEvents()
        self.assertFalse(groups[1].isVisibleTo(form))
        self.assertFalse(groups[0].isVisibleTo(form))
        self.assertEqual(state(), before)
        QtTest.QTest.mouseClick(profile, QtCore.Qt.LeftButton)
        self.app.processEvents()
        self.assertTrue(groups[0].isVisibleTo(form))
        self.assertFalse(groups[1].isVisibleTo(form))
        self.assertEqual(state(), before)
        self.assertTrue(form.grab().save(os.path.join(visual, "placement-collapsed.png")))
        QtTest.QTest.keyClick(placement, QtCore.Qt.Key_Space)
        self.assertTrue(groups[1].isVisibleTo(form))
        self.assertEqual(state(), before)
        for button in (profile, placement):
            self.assertTrue(button.font().bold())
            self.assertEqual(button.arrowType(), QtCore.Qt.DownArrow)

    def test_s4_toggle_buttons_with_icons_and_sync(self):
        """S4: Mirror H, Mirror V, and Extend are toggle buttons with icons synced to checkboxes."""
        doc = self._new_doc("DocS4")
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()

        # Button exists, checkable, and has icon
        self.assertTrue(panel.btn_mirror_h.isCheckable())
        self.assertFalse(panel.btn_mirror_h.icon().isNull())
        self.assertTrue(panel.btn_mirror_v.isCheckable())
        self.assertFalse(panel.btn_mirror_v.icon().isNull())
        self.assertTrue(panel.btn_pre_extend.isCheckable())
        self.assertFalse(panel.btn_pre_extend.icon().isNull())

        # Toggle button -> sets checkbox
        panel.btn_mirror_h.setChecked(True)
        self.assertTrue(panel.form_proxy.cb_mirror_h.isChecked())
        panel.btn_mirror_h.setChecked(False)
        self.assertFalse(panel.form_proxy.cb_mirror_h.isChecked())

        panel.btn_mirror_v.setChecked(True)
        self.assertTrue(panel.form_proxy.cb_mirror_v.isChecked())
        panel.btn_mirror_v.setChecked(False)
        self.assertFalse(panel.form_proxy.cb_mirror_v.isChecked())

        panel.btn_pre_extend.setChecked(False)
        self.assertFalse(panel.form_proxy.cb_pre_extend.isChecked())
        panel.btn_pre_extend.setChecked(True)
        self.assertTrue(panel.form_proxy.cb_pre_extend.isChecked())

        # Checkbox change -> sets toggle button
        panel.form_proxy.cb_mirror_h.setChecked(True)
        self.assertTrue(panel.btn_mirror_h.isChecked())
        panel.form_proxy.cb_mirror_h.setChecked(False)
        self.assertFalse(panel.btn_mirror_h.isChecked())

    def _naming_panel(self, family=True):
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        proxy = panel.form_proxy
        proxy.cb_prefix_profile_in_name.setChecked(True)
        proxy.cb_sketch_in_name.setChecked(False)
        proxy.cb_family_in_name.setChecked(family)
        proxy.cb_size_in_name.setChecked(True)
        return panel

    def _other_size(self, panel):
        combo = panel.form_proxy.combo_size
        current = combo.currentText()
        index = next(i for i in range(combo.count()) if combo.itemText(i) != current)
        return index, combo.itemText(index)

    def test_size_change_relabels_only_the_edited_edge_profile(self):
        """A size change relabels the edited edge preview; its internal Name never carries the size."""
        doc = self._new_doc("DocSizeLabel")
        sk = self._create_rectangle_sketch(doc)
        panel = self._naming_panel()
        family = re.escape(panel.form_proxy.combo_family.currentText().replace(" ", "_"))
        name_family = re.sub(r"\W", "_", panel.form_proxy.combo_family.currentText())
        first = panel.form_proxy.combo_size.currentText()
        e1, e2 = (sk, "Edge1"), (sk, "Edge2")
        panel._saved_selection = [
            type("SelEx", (), {"Object": sk, "ObjectName": sk.Name, "SubElementNames": ["Edge1", "Edge2"]})()
        ]
        panel.update_selection()
        panel.proceed()
        p1, p2 = panel._objects[e1], panel._objects[e2]
        names = (p1.Name, p2.Name)
        for profile in (p1, p2):
            self.assertRegex(profile.Name, rf"^Profile_{name_family}_\d+$")
            self.assertRegex(profile.Label, rf"^Profile_{family}_{first}_\d+$")

        panel.edge_list_widget.select_edge(e1)
        index, second = self._other_size(panel)
        panel.form_proxy.combo_size.setCurrentIndex(index)

        self.assertIs(panel._objects[e1], p1)
        self.assertEqual(p1.SizeName, second)
        self.assertRegex(p1.Label, rf"^Profile_{family}_{second}_\d+$")
        self.assertRegex(p2.Label, rf"^Profile_{family}_{first}_\d+$")
        self.assertEqual((p1.Name, p2.Name), names)

        # Unrelated edits keep the current label instead of renumbering it.
        label = p1.Label
        panel.set_rotation(90.0)
        panel.on_input_changed()
        self.assertEqual(p1.Label, label)

    def test_size_change_relabels_length_profile_in_place(self):
        """Without a path, a size change updates the same preview and its label."""
        self._new_doc("DocLengthLabel")
        panel = self._naming_panel(family=False)
        panel.form_proxy.sb_length.setValue(250.0)
        panel.proceed()
        (key,) = panel._objects
        profile = panel._objects[key]
        self.assertRegex(profile.Name, r"^Profile_\d+$")

        index, second = self._other_size(panel)
        panel.form_proxy.combo_size.setCurrentIndex(index)
        panel.proceed()

        self.assertIs(panel._objects[key], profile)
        self.assertEqual(profile.SizeName, second)
        self.assertRegex(profile.Label, rf"^Profile_{second}_\d+$")
        self.assertRegex(profile.Name, r"^Profile_\d+$")

    def test_s2_edge_list(self):
        """The edge list is always available without a mode selector."""
        doc = self._new_doc("DocModeSwitch")
        sk = self._create_rectangle_sketch(doc)

        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()

        # Simulate selection of rectangle (4 edges)
        panel._saved_selection = [
            type(
                "SelEx",
                (),
                {"Object": sk, "ObjectName": sk.Name, "SubElementNames": ["Edge1", "Edge2", "Edge3", "Edge4"]},
            )()
        ]
        panel.update_selection()

        self.assertFalse(hasattr(panel, "mode_switch"))
        self.assertTrue(panel.edge_list_widget.isVisibleTo(panel.form[0]))
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 4)
        self.assertTrue(panel.form[0].label_14.isHidden())
        self.assertTrue(panel.form_proxy.label_attach.isHidden())

    def test_s3_per_edge_property_editing_and_badges(self):
        """S3: In Individual mode, modifying rotation/mirrors modifies only the active edge and updates its badge."""
        doc = self._new_doc("DocPerEdgeProps")
        sk = self._create_rectangle_sketch(doc)

        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()

        # Select 2 edges
        e1_key = (sk, "Edge1")
        e2_key = (sk, "Edge2")
        panel._saved_selection = [
            type("SelEx", (), {"Object": sk, "ObjectName": sk.Name, "SubElementNames": ["Edge1", "Edge2"]})()
        ]
        panel.update_selection()
        panel.proceed()

        self.assertIn(e1_key, panel._objects)
        self.assertIn(e2_key, panel._objects)

        panel.edge_list_widget.select_edge(e1_key)

        # Edit edge 1: set rotation to 90 and mirror H
        panel.set_rotation(90.0)
        panel.btn_mirror_h.setChecked(True)
        panel.on_input_changed()

        # Verify edge 1 properties updated
        props_e1 = panel._get_properties_for_edge(sk, "Edge1")
        self.assertEqual(props_e1["rotation"], 90.0)
        self.assertTrue(props_e1["mirror_h"])

        # Verify edge 2 remained at default rotation and mirror
        props_e2 = panel._get_properties_for_edge(sk, "Edge2")
        self.assertEqual(props_e2["rotation"], 0.0)
        self.assertFalse(props_e2["mirror_h"])

        # Verify edge 1 3D preview profile has RotationAngle=90 and MirrorH=True
        prof_e1 = panel._objects[e1_key]
        prof_e2 = panel._objects[e2_key]
        self.assertEqual(getattr(prof_e1, "RotationAngle", 0.0), 90.0)
        self.assertTrue(getattr(prof_e1, "MirrorH", False))
        self.assertEqual(getattr(prof_e2, "RotationAngle", 0.0), 0.0)
        self.assertFalse(getattr(prof_e2, "MirrorH", False))

        # Verify badge updated
        _, item_widget_e1 = panel.edge_list_widget._items[e1_key]
        self.assertIn("90", item_widget_e1.lbl_badge.text())
        self.assertIn("Mirror H", item_widget_e1.lbl_badge.text())

        # Switching rows reloads the complete section state without editing either profile.
        before = [(p.RotationAngle, p.MirrorH, p.Shape.Volume) for p in (prof_e1, prof_e2)]
        selection_before = [(s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()]
        baseline = (prof_e2.ViewObject.LineColor, prof_e2.ViewObject.LineWidth, prof_e2.ViewObject.Transparency)
        panel.edge_list_widget.select_edge(e2_key)
        self.assertEqual(panel.get_rotation(), 0.0)
        self.assertFalse(panel.btn_mirror_h.isChecked())
        self.assertEqual(panel.alignment_widget.rotation, 0.0)
        self.assertEqual(panel.alignment_widget.mirrors, (False, False))
        self.assertIn("Edge 2", panel.label_editing_edge.text())
        self.assertEqual(prof_e1.ViewObject.Transparency, 80)
        self.assertEqual(prof_e2.ViewObject.Transparency, 35)
        self.assertGreaterEqual(prof_e2.ViewObject.LineWidth, 3.0)
        panel.edge_list_widget.select_edge(e1_key)
        self.assertEqual(panel.alignment_widget.rotation, 90.0)
        self.assertEqual(panel.alignment_widget.mirrors, (True, False))
        self.assertEqual(
            (prof_e2.ViewObject.LineColor, prof_e2.ViewObject.LineWidth, prof_e2.ViewObject.Transparency),
            baseline,
        )
        self.assertEqual([(p.RotationAngle, p.MirrorH, p.Shape.Volume) for p in (prof_e1, prof_e2)], before)
        self.assertEqual(
            [(s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()], selection_before
        )
        # Extension edits recompute the active solid immediately and leave its sibling unchanged.
        panel.edge_list_widget.select_edge(e2_key)
        volume = prof_e2.Shape.Volume
        sibling_shape = prof_e1.Shape.exportBrepToString()
        panel.btn_pre_extend.setChecked(True)
        offset = max(panel.form_proxy.sb_width.value(), panel.form_proxy.sb_height.value())
        self.assertEqual(prof_e2.OffsetA, offset)
        self.assertEqual(prof_e2.OffsetB, offset)
        self.assertGreater(prof_e2.Shape.Volume, volume)
        self.assertEqual(prof_e1.Shape.exportBrepToString(), sibling_shape)
        panel.btn_pre_extend.setChecked(False)
        self.assertAlmostEqual(prof_e2.Shape.Volume, volume)

        panel.clean()
        self.assertTrue(all(p.ViewObject.Transparency == 80 for p in (prof_e1, prof_e2)))

    def _canvas_panel(self):
        doc = self._new_doc("DocPersistentPaths")
        sk = self._create_rectangle_sketch(doc)
        Gui.Selection.clearSelection()
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        Gui.Selection.addObserver(panel)
        return doc, sk, panel

    def test_information_follows_selected_edge_without_changing_previews(self):
        doc, sk, panel = self._canvas_panel()
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        first, second = (sk, "Edge1"), (sk, "Edge2")
        panel.edge_list_widget.select_edge(first)
        sizes = panel.form_proxy.combo_size
        self.assertGreater(sizes.count(), 1)
        sizes.setCurrentIndex((sizes.currentIndex() + 1) % sizes.count())
        objects = [panel._objects[first], panel._objects[second]]
        before = [(p.ProfileWidth, p.ProfileHeight, p.MakeFillet, p.Shape.exportBrepToString()) for p in objects]
        panel.information_button.setChecked(True)
        panel.edge_list_widget.select_edge(second)
        self.assertEqual(panel.information_values["Height"].text(), "%g mm" % objects[1].ProfileHeight)
        panel.edge_list_widget.select_edge(first)
        self.assertEqual(panel.information_values["Height"].text(), "%g mm" % objects[0].ProfileHeight)
        panel.edge_list_widget.list_widget.item(1).setSelected(True)
        if objects[0].ProfileHeight != objects[1].ProfileHeight:
            self.assertEqual(panel.information_values["Height"].text(), translate("MaxProFrame", "Mixed values"))
        self.assertEqual(
            [(p.ProfileWidth, p.ProfileHeight, p.MakeFillet, p.Shape.exportBrepToString()) for p in objects], before
        )

    def test_canvas_latest_pick_activates_editor(self):
        doc, sk, panel = self._canvas_panel()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        first = panel._objects[(sk, "Edge1")]
        panel.set_rotation(90)
        before = (first.Shape.exportBrepToString(), first.RotationAngle)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge2")
        self.assertEqual(panel.edge_list_widget.get_selected_edges(), [(sk, "Edge2")])
        self.assertEqual(panel._objects[(sk, "Edge2")].ViewObject.Transparency, 35)
        self.assertEqual(panel.get_rotation(), 90)
        self.assertEqual((first.Shape.exportBrepToString(), first.RotationAngle), before)

    def test_canvas_preview_pick_activates_base_without_derived_profile(self):
        doc, sk, panel = self._canvas_panel()
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        first, second = panel._objects[(sk, "Edge1")], panel._objects[(sk, "Edge2")]
        before = [(p.Name, p.Shape.exportBrepToString(), p.RotationAngle) for p in (first, second)]
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, first.Name, "Edge1")
        self.assertEqual(panel.edge_list_widget.get_selected_edges(), [(sk, "Edge1")])
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 2)
        self.assertEqual([(p.Name, p.Shape.exportBrepToString(), p.RotationAngle) for p in (first, second)], before)
        self.assertEqual(first.ViewObject.Transparency, 35)

    def test_canvas_ctrl_remove_selected_base_on_remove_event(self):
        doc, sk, panel = self._canvas_panel()
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        removed = panel._objects[(sk, "Edge1")].Name
        sibling = panel._objects[(sk, "Edge2")]
        with patch.object(QtWidgets.QApplication, "keyboardModifiers", return_value=QtCore.Qt.ControlModifier):
            Gui.Selection.removeSelection(doc.Name, sk.Name, "Edge1")
        self.app.processEvents()
        self.assertIsNone(doc.getObject(removed))
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 1)
        self.assertTrue(panel.apply())
        self.assertIsNone(doc.getObject(removed))
        self.assertIs(doc.getObject(sibling.Name), sibling)
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 2)

    def test_canvas_ctrl_remove_preview_on_add_event(self):
        doc, sk, panel = self._canvas_panel()
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        removed = panel._objects[(sk, "Edge1")].Name
        sibling = panel._objects[(sk, "Edge2")]
        with patch.object(QtWidgets.QApplication, "keyboardModifiers", return_value=QtCore.Qt.ControlModifier):
            Gui.Selection.addSelection(doc.Name, removed, "Edge1")
        self.app.processEvents()
        self.assertIsNone(doc.getObject(removed))
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 1)
        self.assertTrue(panel.apply())
        self.assertIs(doc.getObject(sibling.Name), sibling)

    def test_canvas_pending_removal_before_apply_or_accept(self):
        for action in ("apply", "accept"):
            with self.subTest(action=action):
                doc, sk, panel = self._canvas_panel()
                for edge in ("Edge1", "Edge2"):
                    Gui.Selection.addSelection(doc.Name, sk.Name, edge)
                removed = panel._objects[(sk, "Edge1")].Name
                sibling = panel._objects[(sk, "Edge2")]
                sibling_name, shape = sibling.Name, sibling.Shape.exportBrepToString()
                with patch.object(QtWidgets.QApplication, "keyboardModifiers", return_value=QtCore.Qt.ControlModifier):
                    Gui.Selection.removeSelection(doc.Name, sk.Name, "Edge1")
                self.assertTrue(panel.apply() if action == "apply" else panel.accept(defer=False))
                self.app.processEvents()
                self.assertIsNone(doc.getObject(removed))
                self.assertIs(doc.getObject(sibling_name), sibling)
                self.assertEqual(sibling.Shape.exportBrepToString(), shape)
                self.assertEqual(panel.edge_list_widget.list_widget.count(), 1)
                panel.clean()

    def test_canvas_pending_removal_cancelled_by_normal_repick(self):
        doc, sk, panel = self._canvas_panel()
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        first = panel._objects[(sk, "Edge1")]
        name, shape = first.Name, first.Shape.exportBrepToString()
        with patch.object(QtWidgets.QApplication, "keyboardModifiers", return_value=QtCore.Qt.ControlModifier):
            Gui.Selection.removeSelection(doc.Name, sk.Name, "Edge1")
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        self.app.processEvents()
        self.assertIs(doc.getObject(name), first)
        self.assertEqual(first.Shape.exportBrepToString(), shape)
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 2)
        self.assertEqual(panel.edge_list_widget.get_selected_edges(), [(sk, "Edge1")])

    def test_canvas_control_removes_last_path_and_normal_pick_readds_it(self):
        doc, sk, panel = self._canvas_panel()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        removed = panel._objects[(sk, "Edge1")].Name
        # Offscreen QtTest cannot set the physical keyboard modifier state.
        # Inject only that input; exercise native selection dispatch and removal.
        with patch.object(QtWidgets.QApplication, "keyboardModifiers", return_value=QtCore.Qt.ControlModifier):
            Gui.Selection.removeSelection(doc.Name, sk.Name, "Edge1")
        self.app.processEvents()
        self.assertIsNone(doc.getObject(removed))
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 0)
        with patch.object(QtWidgets.QApplication, "keyboardModifiers", return_value=QtCore.Qt.NoModifier):
            Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        self.app.processEvents()
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 1)
        self.assertEqual(panel.edge_list_widget.get_selected_edges(), [(sk, "Edge1")])
        self.assertFalse(panel._objects[(sk, "Edge1")].Shape.isNull())

    def test_canvas_existing_profile_remains_support(self):
        doc, sk, panel = self._canvas_panel()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        existing = panel._objects[(sk, "Edge1")]
        self.assertTrue(panel.accept(defer=False))
        Gui.Selection.clearSelection()
        next_panel = CreateProfileTaskPanel()
        self.panels.append(next_panel)
        next_panel.open()
        Gui.Selection.addObserver(next_panel)
        Gui.Selection.addSelection(doc.Name, existing.Name, "Edge1")
        self.assertEqual(next_panel.edge_list_widget.get_selected_edges(), [(existing, "Edge1")])
        self.assertEqual(next_panel.edge_list_widget.list_widget.count(), 1)
        self.assertIs(doc.getObject(existing.Name), existing)

    def test_canvas_replacement_keeps_previous_path(self):
        doc, sk, panel = self._canvas_panel()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        first = panel._objects[(sk, "Edge1")]
        name, shape = first.Name, first.Shape.exportBrepToString()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge2")
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 2)
        self.assertIs(doc.getObject(name), first)
        self.assertEqual(first.Shape.exportBrepToString(), shape)
        self.assertFalse(panel._objects[(sk, "Edge2")].Shape.isNull())

    def test_canvas_clear_keeps_paths_through_apply_and_ok(self):
        doc, sk, panel = self._canvas_panel()
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        profiles = list(panel._objects.values())
        before = [(p.Name, p.Shape.exportBrepToString(), p.RotationAngle, p.MirrorH) for p in profiles]
        Gui.Selection.clearSelection()
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 2)
        self.assertFalse(panel.form_proxy.sb_length.isEnabled())
        self.assertTrue(panel.apply())
        self.assertTrue(panel.accept(defer=False))
        self.assertEqual([(p.Name, p.Shape.exportBrepToString(), p.RotationAngle, p.MirrorH) for p in profiles], before)
        self.assertTrue(all(doc.getObject(p.Name) is p for p in profiles))

    def test_canvas_can_readd_explicitly_removed_path(self):
        doc, sk, panel = self._canvas_panel()
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        key = (sk, "Edge1")
        removed_name = panel._objects[key].Name
        sibling = panel._objects[(sk, "Edge2")]
        panel.edge_list_widget._items[key][1].btn_remove.click()
        self.assertIsNone(doc.getObject(removed_name))
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 1)
        panel.apply()
        self.assertIsNone(doc.getObject(removed_name))
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 2)
        self.assertFalse(panel._objects[key].Shape.isNull())
        self.assertIs(panel._objects[(sk, "Edge2")], sibling)

    def test_per_edge_selection_callbacks_reconcile_previews(self):
        doc = self._new_doc("DocSelectionCallbacks")
        sk = self._create_rectangle_sketch(doc)
        Gui.Selection.clearSelection()
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        Gui.Selection.addObserver(panel)
        e1, e2, e3 = ((sk, f"Edge{i}") for i in (1, 2, 3))

        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        self.assertIn(e1, panel._objects)
        self.assertFalse(panel._objects[e1].Shape.isNull())
        panel.edge_list_widget.select_edge(e1)
        panel.set_rotation(90.0)
        panel.btn_mirror_h.setChecked(True)
        original = dict(panel._edge_properties[e1])

        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge2")
        self.assertEqual(panel.edge_list_widget.get_selected_edge(), e2)
        self.assertEqual(panel._edge_properties[e1], original)
        self.assertEqual(panel._objects[e1].RotationAngle, 90.0)
        self.assertTrue(panel._objects[e1].MirrorH)
        self.assertIn(e2, panel._objects)
        self.assertFalse(panel._objects[e2].Shape.isNull())
        removed_name = panel._objects[e2].Name
        Gui.Selection.removeSelection(doc.Name, sk.Name, "Edge2")
        self.assertIn(e2, panel._objects)
        self.assertIsNotNone(doc.getObject(removed_name))
        self.assertEqual(panel._edge_properties[e1], original)

        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge2")
        panel.edge_list_widget._items[e2][1].btn_remove.click()
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge3")
        self.assertNotIn(e2, panel._objects)
        self.assertIn(e3, panel._objects)
        self.assertEqual(panel._edge_properties[e1], original)
        Gui.Selection.clearSelection()
        self.assertIn(e1, panel._objects)
        self.assertIn(e3, panel._objects)

    def test_sketch_interior_selection_callbacks_create_outline_profiles(self):
        for per_edge in (False, True):
            with self.subTest(per_edge=per_edge):
                doc = self._new_doc("DocSketchInterior")
                sk = self._create_rectangle_sketch(doc)
                Gui.Selection.clearSelection()
                panel = CreateProfileTaskPanel()
                self.panels.append(panel)
                panel.open()
                Gui.Selection.addObserver(panel)
                # Model the GUI's generated filled-face token, including when
                # the sketch's stored shape does not contain a Face1. An actual
                # GUI selection event drives the observer and preview lifecycle.
                names = ["Face1", "Edge1", "Face1", "Vertex1", "Edge999"]
                selection = type("SelEx", (), {"Object": sk, "ObjectName": sk.Name, "SubElementNames": names})()
                with patch.object(Gui.Selection, "getSelectionEx", return_value=[selection]):
                    Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
                    expected = {(sk, f"Edge{i}") for i in range(1, len(sk.Shape.Edges) + 1)}
                    self.assertEqual(set(panel._objects), expected)
                    self.assertEqual(panel.edge_list_widget.list_widget.count(), len(expected))
                    for (source, edge), profile in panel._objects.items():
                        self.assertFalse(profile.Shape.isNull())
                        self.assertTrue(profile.Shape.isValid())
                        self.assertNotIn("Invalid", profile.State)
                        support = (
                            profile.AttachmentSupport if hasattr(profile, "AttachmentSupport") else profile.Support
                        )
                        supports = support if isinstance(support[0], (tuple, list)) else [support]
                        self.assertEqual(len(supports), 1)
                        support_object, subelements = supports[0]
                        self.assertEqual(support_object, source)
                        self.assertEqual(
                            (subelements,) if isinstance(subelements, str) else tuple(subelements), (edge,)
                        )
                        self.assertEqual(profile.MapMode, "NormalToEdge")
                    self.assertEqual(names, ["Face1", "Edge1", "Face1", "Vertex1", "Edge999"])
                panel.reject()
                Gui.Selection.clearSelection()

    def test_selection_normalization_preserves_edges_and_ignores_unsupported_paths(self):
        doc = self._new_doc("DocNormalizedPaths")
        sk = self._create_rectangle_sketch(doc)
        solid = doc.addObject("Part::Feature", "Solid")
        solid.Shape = Part.makeBox(10, 10, 10)
        doc.recompute()
        select = lambda obj, names: type("SelEx", (), {"Object": obj, "SubElementNames": names})()
        normalize = CreateProfileTaskPanel._selection_edges
        self.assertEqual(normalize(select(sk, [])), [f"Edge{i}" for i in range(1, 5)])
        names = ["Edge2", "Edge2", "Vertex1", "Edge999"]
        self.assertEqual(normalize(select(sk, names)), ["Edge2"])
        self.assertEqual(names, ["Edge2", "Edge2", "Vertex1", "Edge999"])
        self.assertEqual(normalize(select(solid, ["Face1", "Vertex1", "Edge1"])), ["Edge1"])
        self.assertEqual(normalize(select(solid, ["Face1", "Vertex1"])), [])
        # A whole solid is not a path; only explicitly picked edges of it are.
        self.assertEqual(normalize(select(solid, [])), [])

    def test_per_edge_face_colors_restore_on_row_mode_and_clean(self):
        doc = self._new_doc("DocFaceColors")
        sk = self._create_rectangle_sketch(doc)
        Gui.Selection.clearSelection()
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        Gui.Selection.addObserver(panel)
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge2")
        e1, e2 = (sk, "Edge1"), (sk, "Edge2")
        p1, p2 = panel._objects[e1], panel._objects[e2]
        panel.edge_list_widget.list_widget.clearSelection()
        p1.ViewObject.ShapeColor = (0.7, 0.2, 0.1)
        p2.ViewObject.ShapeColor = (0.1, 0.7, 0.2)
        if hasattr(p1.ViewObject, "DiffuseColor"):
            p1.ViewObject.DiffuseColor = [(0.3, 0.2, 0.6)] * len(p1.Shape.Faces)

        def appearance(profile):
            view = profile.ViewObject
            return (
                view.ShapeColor,
                list(view.DiffuseColor) if hasattr(view, "DiffuseColor") else None,
                view.LineColor,
                view.LineWidth,
                view.Transparency,
            )

        before1, before2 = appearance(p1), appearance(p2)
        selection = [(s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()]
        panel.edge_list_widget.select_edge(e1)
        self.assertNotEqual(p1.ViewObject.ShapeColor, before1[0])
        if before1[1]:
            self.assertNotEqual(list(p1.ViewObject.DiffuseColor), before1[1])
        panel.edge_list_widget.list_widget.item(1).setSelected(True)
        self.assertNotEqual(p1.ViewObject.ShapeColor, before1[0])
        self.assertNotEqual(p2.ViewObject.ShapeColor, before2[0])
        panel.edge_list_widget.list_widget.item(0).setSelected(False)
        self.assertEqual(appearance(p1), before1)
        self.assertNotEqual(p2.ViewObject.ShapeColor, before2[0])
        panel.clean()
        self.assertEqual(appearance(p2), before2)
        self.assertEqual([(s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()], selection)

    def test_mixed_selection_is_display_only_and_edits_one_property(self):
        doc = self._new_doc("DocMixedSelection")
        sk = self._create_rectangle_sketch(doc)
        Gui.Selection.clearSelection()
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        self._select_square_hollow(panel)
        Gui.Selection.addObserver(panel)
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge1")
        Gui.Selection.addSelection(doc.Name, sk.Name, "Edge2")
        e1, e2 = (sk, "Edge1"), (sk, "Edge2")
        panel.edge_list_widget.select_edge(e1)
        panel.set_rotation(90)
        panel.btn_mirror_h.setChecked(True)
        panel.alignment_widget.anchorClicked.emit(0, 0)
        size_combo = panel.form_proxy.combo_size
        has_alternative_size = size_combo.count() > 1
        if has_alternative_size:
            size_combo.setCurrentIndex((size_combo.currentIndex() + 1) % size_combo.count())
        self.assertTrue(panel.form_proxy.sb_width.isEnabled())
        panel.form_proxy.sb_width.setValue(panel.form_proxy.sb_width.value() + 1)
        panel.edge_list_widget.select_edge(e2)
        panel.set_rotation(180)
        p1, p2 = panel._objects[e1], panel._objects[e2]

        def state(p):
            return (
                p.RotationAngle,
                p.MirrorH,
                p.MirrorV,
                p.AnchorX,
                p.AnchorY,
                p.Material,
                p.CatalogFamily,
                p.SizeName,
                p.ProfileWidth,
                p.ProfileHeight,
                p.Thickness,
                p.OffsetA,
                p.OffsetB,
                p.Shape.exportBrepToString(),
            )

        before = [state(p) for p in (p1, p2)]
        panel.edge_list_widget.list_widget.item(0).setSelected(True)
        self.assertEqual([state(p) for p in (p1, p2)], before)
        self.assertIn("2", panel.label_editing_edge.text())
        self.assertTrue(panel.form_proxy.combo_rotation.property("mixedValues"))
        self.assertTrue(panel.btn_mirror_h.property("mixedValues"))
        self.assertIsNone(panel.alignment_widget.selected_anchor)
        self.assertFalse(panel.form_proxy.combo_material.property("mixedValues"))
        if has_alternative_size:
            self.assertTrue(panel.form_proxy.combo_size.property("mixedValues"))
        if before[0][8] != before[1][8]:
            self.assertTrue(panel.form_proxy.sb_width.property("mixedValues"))
        panel.btn_mirror_h.click()
        self.assertTrue(p1.MirrorH)
        self.assertTrue(p2.MirrorH)
        self.assertEqual(p1.RotationAngle, 90)
        self.assertEqual(p2.RotationAngle, 180)
        self.assertEqual((p1.AnchorX, p1.AnchorY), before[0][3:5])
        self.assertEqual((p2.AnchorX, p2.AnchorY), before[1][3:5])
        self.assertEqual(state(p1)[5:11], before[0][5:11])
        self.assertEqual(state(p2)[5:11], before[1][5:11])
        for button, property_name in ((panel.btn_mirror_v, "MirrorV"), (panel.btn_pre_extend, None)):
            panel.edge_list_widget.select_edge(e2)
            button.setChecked(False)
            panel.edge_list_widget.select_edge(e1)
            button.setChecked(True)
            panel.edge_list_widget.list_widget.item(1).setSelected(True)
            before_toggle = [state(p) for p in (p1, p2)]
            self.assertTrue(button.property("mixedValues"))
            button.click()
            for index, p in enumerate((p1, p2)):
                current = state(p)
                if property_name:
                    self.assertTrue(getattr(p, property_name))
                    self.assertEqual(current[:2], before_toggle[index][:2])
                    self.assertEqual(current[3:13], before_toggle[index][3:13])
                else:
                    self.assertEqual(current[:11], before_toggle[index][:11])
                    self.assertGreater(p.OffsetA, 0)
                    self.assertEqual(p.OffsetA, p.OffsetB)
        after = [state(p) for p in (p1, p2)]
        panel.edge_list_widget.list_widget.clearSelection()
        self.assertFalse(panel.form_proxy.combo_rotation.isEnabled())
        self.assertEqual([state(p) for p in (p1, p2)], after)
        panel.edge_list_widget.select_edge(e1)
        self.assertTrue(panel.form_proxy.combo_rotation.isEnabled())
        self.assertEqual([state(p) for p in (p1, p2)], after)

    def test_mixed_numeric_reference_commit_and_focus_without_edit(self):
        doc = self._new_doc("DocMixedNumeric")
        sk = self._create_rectangle_sketch(doc)
        Gui.Selection.clearSelection()
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        self._select_square_hollow(panel)
        Gui.Selection.addObserver(panel)
        for edge in ("Edge1", "Edge2", "Edge3"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        keys = [(sk, f"Edge{i}") for i in (1, 2, 3)]
        panel.edge_list_widget.select_edge(keys[0])
        width = panel.form_proxy.sb_width
        self.assertTrue(width.isEnabled())
        width.setValue(width.value() + 5)
        panel.set_rotation(90)
        panel.btn_mirror_h.setChecked(True)
        panel.alignment_widget.anchorClicked.emit(0, 0)
        panel.edge_list_widget.select_edge(keys[1])
        panel.set_rotation(180)
        panel.btn_mirror_v.setChecked(True)
        profiles = [panel._objects[key] for key in keys]

        def state(p):
            return (
                p.ProfileWidth,
                p.RotationAngle,
                p.MirrorH,
                p.MirrorV,
                p.AnchorX,
                p.AnchorY,
                p.Material,
                p.CatalogFamily,
                p.SizeName,
                p.Shape.exportBrepToString(),
            )

        before = [state(p) for p in profiles]
        panel.edge_list_widget.list_widget.item(0).setSelected(True)
        self.assertTrue(width.property("mixedValues"))
        self.assertEqual([state(p) for p in profiles], before)
        for form in panel.form:
            form.show()
        width.setFocus()
        self.app.processEvents()
        panel.form_proxy.combo_rotation.setFocus()
        self.app.processEvents()
        self.assertEqual([state(p) for p in profiles], before)
        self.assertTrue(width.property("mixedValues"))
        reference = width.value()
        reference_text = width.cleanText()
        width.setFocus()
        edit = width.lineEdit()
        edit.selectAll()
        QtTest.QTest.keyClicks(edit, reference_text)
        QtTest.QTest.keyClick(edit, QtCore.Qt.Key_Return)
        self.app.processEvents()
        self.assertEqual([p.ProfileWidth for p in profiles[:2]], [reference, reference])
        for index, p in enumerate(profiles[:2]):
            self.assertEqual(state(p)[1:9], before[index][1:9])
            self.assertTrue(p.Shape.isValid())
        self.assertEqual(state(profiles[2]), before[2])
        after_width = [state(p) for p in profiles]
        panel.alignment_widget.anchorClicked.emit(2, 2)
        for index, p in enumerate(profiles[:2]):
            self.assertEqual((p.AnchorX, p.AnchorY), ("Right", "Top"))
            self.assertEqual(state(p)[:4], after_width[index][:4])
            self.assertEqual(state(p)[6:9], after_width[index][6:9])
            self.assertTrue(p.Shape.isValid())
        self.assertEqual(state(profiles[2]), after_width[2])

    def test_mixed_numeric_shows_mixed_values_while_the_edges_differ(self):
        doc = self._new_doc("DocMixedLabel")
        sk = self._create_rectangle_sketch(doc)
        Gui.Selection.clearSelection()
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        self._select_square_hollow(panel)
        Gui.Selection.addObserver(panel)
        for edge in ("Edge1", "Edge2"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        width = panel.form_proxy.sb_width
        panel.edge_list_widget.select_edge((sk, "Edge1"))
        width.setValue(width.value() + 5)
        window = width.window()
        self.addCleanup(window.hide)
        window.show()
        self.app.processEvents()

        def mixed_label():
            labels = [label for label in width.findChildren(QtWidgets.QLabel) if label.isVisible()]
            return [label.text() for label in labels if label.text() == translate("MaxProFrame", "Mixed values")]

        self.assertEqual([], mixed_label())
        panel.edge_list_widget.list_widget.item(1).setSelected(True)
        self.app.processEvents()
        self.assertTrue(width.property("mixedValues"))
        self.assertEqual(["Mixed values"], mixed_label())
        # The label covers the value: the field looks the same whatever value lies under it.
        before = width.grab().toImage()
        width.blockSignals(True)
        width.setValue(width.value() + 1)
        width.blockSignals(False)
        self.app.processEvents()
        self.assertTrue(before == width.grab().toImage())
        panel.edge_list_widget.list_widget.item(1).setSelected(False)
        self.app.processEvents()
        self.assertFalse(width.property("mixedValues"))
        self.assertEqual([], mixed_label())

    def test_selected_removal_restores_survivor_appearance_and_exclusion(self):
        doc = self._new_doc("DocRemoveHighlighted")
        sk = self._create_rectangle_sketch(doc)
        source_shape = sk.Shape.exportBrepToString()
        Gui.Selection.clearSelection()
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        Gui.Selection.addObserver(panel)
        for edge in ("Edge1", "Edge2", "Edge3"):
            Gui.Selection.addSelection(doc.Name, sk.Name, edge)
        keys = [(sk, f"Edge{i}") for i in (1, 2, 3)]
        rows = panel.edge_list_widget.list_widget
        rows.clearSelection()
        p1, removed, p3 = [panel._objects[key] for key in keys]
        p1.ViewObject.ShapeColor = (0.7, 0.2, 0.1)
        p3.ViewObject.ShapeColor = (0.1, 0.7, 0.2)
        p1.ViewObject.Transparency = 60
        p3.ViewObject.Transparency = 70

        def appearance(p):
            view = p.ViewObject
            return (view.ShapeColor, list(view.DiffuseColor), view.LineColor, view.LineWidth, view.Transparency)

        original = [appearance(p1), appearance(p3)]
        selection = [(s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()]
        rows.selectAll()
        removed_name = removed.Name
        panel.edge_list_widget._items[keys[1]][1].btn_remove.click()
        self.assertIsNone(doc.getObject(removed_name))
        self.assertEqual(sk.Shape.exportBrepToString(), source_shape)
        self.assertEqual([(s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()], selection)
        panel.update_selection()
        panel.proceed()
        self.assertIsNone(doc.getObject(removed_name))
        self.assertEqual(panel.edge_list_widget.list_widget.count(), 2)
        rows.clearSelection()
        self.assertEqual([appearance(p1), appearance(p3)], original)
        rows.selectAll()
        panel.clean()
        self.assertEqual([appearance(p1), appearance(p3)], original)
        self.assertEqual([(s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()], selection)
        self.assertEqual(sk.Shape.exportBrepToString(), source_shape)

    def test_s3_edge_removal(self):
        """S3: Clicking remove on an edge removes it from properties and removes its preview object, remaining absent on subsequent input changes."""
        doc = self._new_doc("DocRemoveEdge")
        sk = self._create_rectangle_sketch(doc)

        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()

        e1_key = (sk, "Edge1")
        e2_key = (sk, "Edge2")
        panel._saved_selection = [
            type("SelEx", (), {"Object": sk, "ObjectName": sk.Name, "SubElementNames": ["Edge1", "Edge2"]})()
        ]
        panel.update_selection()
        panel.proceed()

        self.assertEqual(len(panel._objects), 2)
        prof_e2_name = panel._objects[e2_key].Name

        # Remove Edge2
        panel._on_edge_removed(e2_key)

        self.assertNotIn(e2_key, panel._objects)
        self.assertNotIn(e2_key, panel._edge_properties)
        self.assertIsNone(doc.getObject(prof_e2_name))

        # Subsequent input change must NOT resurrect the removed edge (Finding R3-001)
        panel.set_rotation(45.0)
        panel.on_input_changed()

        self.assertNotIn(e2_key, panel._objects)
        self.assertNotIn(e2_key, panel._edge_properties)
        self.assertIsNone(doc.getObject(prof_e2_name))
        remaining_keys = [
            panel.edge_list_widget.list_widget.item(i).data(QtCore.Qt.UserRole)
            for i in range(panel.edge_list_widget.list_widget.count())
        ]
        self.assertNotIn(e2_key, remaining_keys)

    def test_s5_edit_profile_task_panel_compatibility(self):
        """S5: EditProfileTaskPanel continues to initialize and operate cleanly with collapsible headers and toggle buttons."""
        doc = self._new_doc("DocEditCompat")
        sk = self._create_rectangle_sketch(doc)

        # Create an existing profile
        obj = doc.addObject("Part::FeaturePython", "SampleProfile")
        obj.addExtension("Part::AttachExtensionPython")
        Profile(
            obj,
            init_w=40.0,
            init_h=40.0,
            init_mt=2.0,
            init_ft=0.0,
            init_r1=0.0,
            init_r2=0.0,
            init_len=500.0,
            init_wg=2.0,
            init_unit_price=10.0,
            init_mf=False,
            init_anchor_x=1,
            init_anchor_y=1,
            material="Metal",
            fam="Square Hollow",
            size_name="40x40x2",
            bevels_combined=False,
            catalog_family="Square Hollow",
            init_rotation=45.0,
            init_mirror_h=True,
        )
        doc.recompute()

        edit_panel = EditProfileTaskPanel(obj)
        self.panels.append(edit_panel)
        edit_panel.initialize_ui()

        # Collapsing either group must not change live edit values.
        self.assertTrue(edit_panel.profile_button.isChecked())
        self.assertTrue(edit_panel.placement_button.isChecked())
        edit_panel.profile_button.click()
        edit_panel.placement_button.click()
        self.assertEqual(obj.RotationAngle, 45.0)
        self.assertTrue(obj.MirrorH)
        edit_panel.profile_button.click()
        edit_panel.placement_button.click()
        self.assertEqual(obj.RotationAngle, 45.0)
        self.assertTrue(obj.MirrorH)
        # Check that advanced section exists and toggle buttons reflect profile state
        self.assertTrue(hasattr(edit_panel, "advanced_button"))
        edit_panel.advanced_button.setChecked(True)
        self.assertFalse(edit_panel.form_proxy.groupBox_5.isEnabled())
        self.assertEqual(edit_panel.form_proxy.sb_unitprice.value(), 10.0)
        self.assertTrue(hasattr(edit_panel, "btn_mirror_h"))
        self.assertTrue(edit_panel.btn_mirror_h.isChecked())
        self.assertFalse(edit_panel.btn_mirror_v.isChecked())
        self.assertEqual(edit_panel.get_rotation(), 45.0)
        edit_panel.form_proxy.combo_rotation.setCurrentText("90")
        self.assertEqual(obj.RotationAngle, 90.0)
        edit_panel.form_proxy.cb_mirror_h.setChecked(False)
        self.assertFalse(obj.MirrorH)
        edit_panel.alignment_widget.set_state((2, 0), 45, True, False)
        self.assertEqual(edit_panel.alignment_widget.selected_anchor, (2, 0))
        self.assertEqual(edit_panel.alignment_widget.rotation, 45.0)
        self.assertEqual(edit_panel.alignment_widget.mirrors, (True, False))

    def test_alignment_unset_keyboard_and_mouse(self):
        widget = AlignmentWidget()
        widget.resize(220, 180)
        widget.set_section(Part.makePlane(40, 30))
        clicked = []
        widget.anchorClicked.connect(lambda x, y: clicked.append((x, y)))
        widget.set_state(None)
        self.assertIsNone(widget.selected_anchor)
        self.assertEqual(clicked, [])
        event = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Right, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(widget, event)
        self.assertEqual(widget.selected_anchor, (2, 1))
        self.assertEqual(clicked, [(2, 1)])
        widget.set_state((1, 1), 90, True, False)
        self.assertEqual(widget.selected_anchor, (1, 1))
        self.assertEqual(widget.rotation, 90.0)
        self.assertEqual(widget.mirrors, (True, False))
        position = widget.anchor_position(0, 2).toPoint()
        mouse = QtGui.QMouseEvent(
            QtCore.QEvent.MouseButtonPress,
            position,
            QtCore.Qt.LeftButton,
            QtCore.Qt.LeftButton,
            QtCore.Qt.NoModifier,
        )
        QtWidgets.QApplication.sendEvent(widget, mouse)
        self.assertEqual(widget.selected_anchor, (0, 2))
        self.assertEqual(clicked, [(2, 1), (0, 2)])

    def test_per_edge_offset_controls(self):
        """Offset X/Y are per-edge placement values applied to the selected previews only."""
        doc = self._new_doc("DocEdgeOffset")
        sk = self._create_rectangle_sketch(doc)
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        offset_x, offset_y = panel.form_proxy.sb_offset_x, panel.form_proxy.sb_offset_y
        self.assertEqual((offset_x.value(), offset_y.value()), (0.0, 0.0))
        self.assertEqual(offset_x.suffix(), " mm")
        self.assertEqual(offset_x.accessibleName(), "Offset X")
        self.assertEqual(offset_y.accessibleName(), "Offset Y")
        self.assertLess(offset_x.minimum(), 0.0)
        # Values set before any edge is picked seed new edges and their new profiles.
        offset_x.setValue(4.0)
        e1, e2 = (sk, "Edge1"), (sk, "Edge2")
        panel._saved_selection = [
            type("SelEx", (), {"Object": sk, "ObjectName": sk.Name, "SubElementNames": ["Edge1", "Edge2"]})()
        ]
        panel.update_selection()
        panel.proceed()
        p1, p2 = panel._objects[e1], panel._objects[e2]
        self.assertEqual((p1.OffsetX.Value, p1.OffsetY.Value), (4.0, 0.0))
        self.assertEqual((p2.OffsetX.Value, p2.OffsetY.Value), (4.0, 0.0))

        panel.edge_list_widget.select_edge(e1)
        sibling = p2.Shape.exportBrepToString()
        center = p1.Shape.BoundBox.Center
        offset_x.setValue(10.0)
        offset_y.setValue(-3.0)
        props = panel._get_properties_for_edge(*e1)
        self.assertEqual((props["offset_x"], props["offset_y"]), (10.0, -3.0))
        self.assertEqual((p1.OffsetX.Value, p1.OffsetY.Value), (10.0, -3.0))
        self.assertNotEqual(p1.Shape.BoundBox.Center, center)
        self.assertEqual(p2.Shape.exportBrepToString(), sibling)
        self.assertEqual((p2.OffsetX.Value, p2.OffsetY.Value), (4.0, 0.0))

        # Switching rows reloads each edge's offsets without editing either profile.
        panel.edge_list_widget.select_edge(e2)
        self.assertEqual((offset_x.value(), offset_y.value()), (4.0, 0.0))
        panel.edge_list_widget.select_edge(e1)
        self.assertEqual((offset_x.value(), offset_y.value()), (10.0, -3.0))
        self.assertEqual(panel.alignment_widget.offset, (10.0, -3.0))
        self.assertEqual((p1.OffsetX.Value, p1.OffsetY.Value), (10.0, -3.0))
        self.assertEqual((p2.OffsetX.Value, p2.OffsetY.Value), (4.0, 0.0))

        # Mixed X stays per edge while a Y edit reaches every selected edge.
        panel.edge_list_widget.list_widget.item(1).setSelected(True)
        self.assertTrue(offset_x.property("mixedValues"))
        self.assertTrue(offset_y.property("mixedValues"))
        self.assertEqual((p1.OffsetX.Value, p2.OffsetX.Value), (10.0, 4.0))
        offset_y.setValue(2.5)
        self.assertEqual((p1.OffsetX.Value, p1.OffsetY.Value), (10.0, 2.5))
        self.assertEqual((p2.OffsetX.Value, p2.OffsetY.Value), (4.0, 2.5))
        self.assertTrue(offset_x.property("mixedValues"))
        self.assertFalse(offset_y.property("mixedValues"))
        # The preview cannot place the edge while X differs between edges.
        self.assertIsNone(panel.alignment_widget.offset)

        panel.edge_list_widget.list_widget.clearSelection()
        self.assertFalse(offset_x.isEnabled())
        self.assertFalse(offset_y.isEnabled())
        panel.edge_list_widget.select_edge(e1)
        self.assertTrue(offset_x.isEnabled())
        self.assertEqual((p1.OffsetX.Value, p1.OffsetY.Value), (10.0, 2.5))

        # Accept keeps the per-edge values and does not store the offset as a default.
        panel.accept()
        self.app.processEvents()
        self.assertEqual((p1.OffsetX.Value, p1.OffsetY.Value), (10.0, 2.5))
        self.assertEqual((p2.OffsetX.Value, p2.OffsetY.Value), (4.0, 2.5))
        keys = [k for _t, k, _v in get_param_group().GetContents()]
        self.assertFalse(any("Offset" in k for k in keys))

    def test_edit_panel_loads_and_updates_offsets(self):
        doc = self._new_doc("DocEditOffset")
        obj = doc.addObject("Part::FeaturePython", "OffsetProfile")
        obj.addExtension("Part::AttachExtensionPython")
        Profile(
            obj,
            init_w=40.0,
            init_h=40.0,
            init_mt=2.0,
            init_ft=0.0,
            init_r1=0.0,
            init_r2=0.0,
            init_len=500.0,
            init_wg=2.0,
            init_unit_price=10.0,
            init_mf=False,
            init_anchor_x=1,
            init_anchor_y=1,
            material="Metal",
            fam="Square Hollow",
            size_name="40x40x2",
            bevels_combined=False,
            catalog_family="Square Hollow",
            init_offset_x=5.0,
            init_offset_y=-2.0,
        )
        doc.recompute()
        edit_panel = EditProfileTaskPanel(obj)
        self.panels.append(edit_panel)
        edit_panel.initialize_ui()
        self.assertEqual(edit_panel.form_proxy.sb_offset_x.value(), 5.0)
        self.assertEqual(edit_panel.form_proxy.sb_offset_y.value(), -2.0)
        self.assertEqual((obj.OffsetX.Value, obj.OffsetY.Value), (5.0, -2.0))
        edit_panel.form_proxy.sb_offset_x.setValue(7.0)
        self.assertEqual((obj.OffsetX.Value, obj.OffsetY.Value), (7.0, -2.0))
        edit_panel.form_proxy.sb_offset_y.setValue(0.0)
        self.assertEqual((obj.OffsetX.Value, obj.OffsetY.Value), (7.0, 0.0))
        self.assertEqual(obj.AttachmentOffset.Base, App.Vector(7.0, 0.0, 0.0))

    def _saved_profile(self, doc, label):
        obj = doc.addObject("Part::FeaturePython", "SavedProfile")
        obj.addExtension("Part::AttachExtensionPython")
        Profile(
            obj,
            init_w=40.0,
            init_h=40.0,
            init_mt=2.0,
            init_ft=0.0,
            init_r1=0.0,
            init_r2=0.0,
            init_len=500.0,
            init_wg=2.0,
            init_unit_price=10.0,
            init_mf=False,
            init_anchor_x=1,
            init_anchor_y=1,
            material="Metal",
            fam="Square Hollow",
            size_name="40x40x2",
            bevels_combined=False,
            catalog_family="Square Hollow",
        )
        obj.Label = label
        doc.recompute()
        return obj

    def _edit_to_other_size(self, obj):
        panel = EditProfileTaskPanel(obj)
        self.panels.append(panel)
        panel.initialize_ui()
        combo = panel.form_proxy.combo_size
        index = next(i for i in range(combo.count()) if combo.itemText(i) != "40x40x2")
        combo.setCurrentIndex(index)
        panel.proceed()
        return combo.itemText(index)

    def test_edit_size_change_replaces_size_in_label(self):
        """Editing the size replaces the old size in the label and keeps the rest of it."""
        doc = self._new_doc("DocEditLabel")
        obj = self._saved_profile(doc, "Profile_40x40x2_001")
        name = obj.Name
        size = self._edit_to_other_size(obj)
        self.assertEqual(obj.SizeName, size)
        self.assertEqual(obj.Label, f"Profile_{size}_001")
        self.assertEqual(obj.Name, name)

    def test_edit_size_change_keeps_label_without_old_size(self):
        """A label the user wrote without the size, or with it inside a word, stays as written."""
        doc = self._new_doc("DocEditCustomLabel")
        for label in ("Left rail", "Rail40x40x2b"):
            obj = self._saved_profile(doc, label)
            size = self._edit_to_other_size(obj)
            self.assertEqual(obj.SizeName, size)
            self.assertEqual(obj.Label, label)

    def test_edit_cancel_restores_label_and_size(self):
        """Cancelling Edit Profile after a size change brings back the old label and size."""
        doc = self._new_doc("DocEditCancelLabel")
        obj = self._saved_profile(doc, "Profile_40x40x2_001")
        panel = EditProfileTaskPanel(obj)
        self.panels.append(panel)
        panel.open()
        combo = panel.form_proxy.combo_size
        index = next(i for i in range(combo.count()) if combo.itemText(i) != "40x40x2")
        combo.setCurrentIndex(index)
        panel.proceed()
        self.assertEqual(obj.Label, f"Profile_{combo.itemText(index)}_001")
        panel.reject()
        self.assertEqual(obj.Label, "Profile_40x40x2_001")
        self.assertEqual(obj.SizeName, "40x40x2")

    def _edit_to_other_family(self, obj):
        panel = EditProfileTaskPanel(obj)
        self.panels.append(panel)
        panel.initialize_ui()
        panel.form_proxy.combo_family.setCurrentText("Rectangular Hollow")
        panel.proceed()
        return panel.form_proxy.combo_family.currentText(), panel.form_proxy.combo_size.currentText()

    def test_edit_family_change_replaces_family_and_size_in_label(self):
        """Editing the family replaces the old family and size in the label and keeps the rest of it."""
        doc = self._new_doc("DocEditFamilyLabel")
        obj = self._saved_profile(doc, "Profile_Square_Hollow_40x40x2_001")
        name = obj.Name
        family, size = self._edit_to_other_family(obj)
        self.assertEqual(family, "Rectangular Hollow")
        self.assertEqual(obj.CatalogFamily, family)
        self.assertEqual(obj.SizeName, size)
        self.assertEqual(obj.Label, f"Profile_Rectangular_Hollow_{size}_001")
        self.assertEqual(obj.Name, name)

    def test_edit_family_change_keeps_label_without_old_family(self):
        """A label the user wrote without the family or size stays as written after a family change."""
        doc = self._new_doc("DocEditFamilyCustomLabel")
        obj = self._saved_profile(doc, "Left rail")
        family, size = self._edit_to_other_family(obj)
        self.assertEqual(obj.CatalogFamily, family)
        self.assertEqual(obj.SizeName, size)
        self.assertEqual(obj.Label, "Left rail")

    def test_edit_family_change_updates_profile_only_with_new_family_sizes(self):
        """Switching family in Edit Profile never rebuilds the profile with the new family and the old size."""
        doc = self._new_doc("DocEditFamilySizes")
        obj = self._saved_profile(doc, "Left rail")
        panel = EditProfileTaskPanel(obj)
        self.panels.append(panel)
        panel.initialize_ui()
        sizes = panel.profiles["Metal"]["Rectangular Hollow"]["sizes"]
        self.assertTrue(panel.profiles["Metal"]["Rectangular Hollow"]["fillet"])
        self.assertFalse(panel.form_proxy.cb_make_fillet.isChecked())
        proceed = panel.proceed
        seen = []

        def spy():
            seen.append((panel.form_proxy.combo_family.currentText(), panel.form_proxy.combo_size.currentText()))
            proceed()

        with patch.object(panel, "proceed", side_effect=spy):
            panel.form_proxy.combo_family.setCurrentText("Rectangular Hollow")
        self.assertTrue(seen)
        for family, size in seen:
            self.assertEqual(family, "Rectangular Hollow")
            self.assertTrue(size in sizes, f"proceed ran with size {size}")
        self.assertTrue(panel.form_proxy.cb_make_fillet.isChecked())
        self.assertEqual(obj.CatalogFamily, "Rectangular Hollow")
        self.assertEqual(obj.SizeName, panel.form_proxy.combo_size.currentText())
        self.assertTrue(obj.SizeName in sizes, obj.SizeName)
        self.assertTrue(obj.MakeFillet)
        self.assertTrue(obj.Shape.isValid())

    def _fixed_section_material(self, profiles):
        return next(material for material, families in profiles.items() if "V-Slot" in families)

    def _use_default_catalog(self, material, family):
        """Make the panels open on the given catalog family, restoring the previous defaults afterwards."""
        param = get_param_group(writable=True)
        keys = [k for _t, k, _v in param.GetContents() or []]
        for key, value in (("Default Profile Material", material), ("Default Profile Family", family)):
            if key in keys:
                self.addCleanup(param.SetString, key, param.GetString(key))
            else:
                self.addCleanup(param.RemString, key)
            param.SetString(key, value)

    def test_fixed_section_families_keep_width_and_height_read_only(self):
        """V-Slot and T-Slot sections exist only in their catalog sizes, so width and height are read-only."""
        self._new_doc("DocFixedSection")
        panel = CreateProfileTaskPanel()
        self.panels.append(panel)
        panel.open()
        proxy = panel.form_proxy
        material = self._fixed_section_material(panel.profiles)
        proxy.combo_material.setCurrentText(material)
        for family, family_data in panel.profiles[material].items():
            proxy.combo_family.setCurrentText(family)
            for size, entry in family_data["sizes"].items():
                proxy.combo_size.setCurrentText(size)
                self.assertFalse(proxy.sb_width.isEnabled(), f"{family} {size}")
                self.assertFalse(proxy.sb_height.isEnabled(), f"{family} {size}")
                self.assertEqual(proxy.sb_width.value(), float(entry["Width"]))
                self.assertEqual(proxy.sb_height.value(), float(entry["Height"]))
        proxy.combo_material.setCurrentText("Metal")
        proxy.combo_family.setCurrentText("Square Hollow")
        self.assertTrue(proxy.sb_width.isEnabled())
        self.assertTrue(proxy.sb_height.isEnabled())
        self.assertTrue(proxy.sb_main_thickness.isEnabled())

    def test_edit_fixed_section_profile_keeps_width_and_height_read_only(self):
        """Edit Profile opens a saved V-Slot with read-only width and height, whatever family Create defaults to."""
        doc = self._new_doc("DocEditFixedSection")
        material = self._fixed_section_material(LibraryManager().get_all_profiles())
        self._use_default_catalog("Metal", "Square Hollow")
        obj = doc.addObject("Part::FeaturePython", "SavedVSlot")
        obj.addExtension("Part::AttachExtensionPython")
        Profile(
            obj,
            init_w=40.0,
            init_h=20.0,
            init_mt=0.0,
            init_ft=0.0,
            init_r1=0.0,
            init_r2=0.0,
            init_len=500.0,
            init_wg=0.0,
            init_unit_price=0.0,
            init_mf=False,
            init_anchor_x=1,
            init_anchor_y=1,
            material=material,
            fam="V-Slot",
            size_name="20x40",
            bevels_combined=False,
            catalog_family="V-Slot",
        )
        doc.recompute()
        panel = EditProfileTaskPanel(obj)
        self.panels.append(panel)
        panel.initialize_ui()
        self.assertFalse(panel.form_proxy.sb_width.isEnabled())
        self.assertFalse(panel.form_proxy.sb_height.isEnabled())
        self.assertEqual(panel.form_proxy.sb_width.value(), 40.0)
        self.assertEqual(panel.form_proxy.sb_height.value(), 20.0)

    def test_edit_parametric_profile_keeps_width_and_height_editable_after_fixed_default(self):
        """A Square Hollow opened in Edit Profile keeps editable width and height when Create defaults to V-Slot."""
        doc = self._new_doc("DocEditParametricAfterFixed")
        self._use_default_catalog(self._fixed_section_material(LibraryManager().get_all_profiles()), "V-Slot")
        obj = self._saved_profile(doc, "Left rail")
        panel = EditProfileTaskPanel(obj)
        self.panels.append(panel)
        panel.initialize_ui()
        self.assertTrue(panel.form_proxy.sb_width.isEnabled())
        self.assertTrue(panel.form_proxy.sb_height.isEnabled())
        self.assertEqual(panel.form_proxy.sb_width.value(), 40.0)
        self.assertEqual(panel.form_proxy.sb_height.value(), 40.0)


if __name__ == "__main__":
    unittest.main()
