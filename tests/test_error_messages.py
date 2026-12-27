"""What is wrong with a profile is told where the user looks (odd/tasks/error-messages.md: S1, S2, S3, S5)."""

import math
import unittest

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher  # Registers the native sketch type.
from miter_helpers import use_language
from PySide import QtCore, QtWidgets

from freecad.maxproframe.create_profiles_tool import CreateProfileTaskPanel
from freecad.maxproframe.edit_profile_tool import EditProfileTaskPanel
from freecad.maxproframe.error_messages import tell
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
    def notified(self):
        """The messages FreeCAD's notification area lists, once its event loop has run."""
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(100, loop.quit)
        loop.exec_()
        menu = Gui.getMainWindow().findChild(QtWidgets.QPushButton, "notificationArea").menu()
        menu.aboutToShow.emit()
        (tree,) = menu.findChildren(QtWidgets.QTreeWidget)
        items = [tree.topLevelItem(index) for index in range(tree.topLevelItemCount())]
        return [item.text(column) for item in items for column in range(4)]

    def test_freecad_notifies_each_profile_a_sketch_edit_breaks(self):
        """S3 stands on it: FreeCAD shows them in one box, so the add-on adds no notification of its own."""
        sketch = self.arcs(2)
        profiles = [self.bent(sketch, edge) for edge in ("Edge1", "Edge2")]
        self.assertEqual([profile.getStatusString() for profile in profiles], ["Valid"] * 2)
        for index in range(2):
            sketch.setDatum(sketch.addConstraint(Sketcher.Constraint("Radius", index, 100)), 15)
        self.doc.recompute()

        shown = self.notified()
        for index, profile in enumerate(profiles, 1):
            text = REACHED.format(profile.Label, f"Edge{index}", 15, 20)
            self.assertEqual(profile.getStatusString(), text)
            self.assertEqual(sum(text in message for message in shown), 1, shown)

    def reported(self, text):
        """How many times the Report view has ``text``."""
        views = Gui.getMainWindow().findChildren(QtWidgets.QTextEdit)
        return sum(view.toPlainText().count(text) for view in views)

    def test_without_a_panel_freecad_notifies_and_the_console_gets_it_once(self):
        tell("Told without a panel")

        self.assertEqual(sum("Told without a panel" in message for message in self.notified()), 1)
        self.assertEqual(self.reported("Told without a panel"), 1)

    def test_a_panel_shows_it_and_the_console_gets_it_once_without_a_notification(self):
        label = QtWidgets.QLabel()
        self.addCleanup(label.deleteLater)
        label.hide()
        tell("Told in a panel", label)

        self.assertEqual(label.text(), "Told in a panel")
        self.assertFalse(label.isHidden())
        self.assertFalse(any("Told in a panel" in message for message in self.notified()))
        self.assertEqual(self.reported("Told in a panel"), 1)
