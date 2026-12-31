"""Create Profile and Edit Profile panels on tangent chains with arcs (curved profiles T3b: S3, S10, S11)."""

import math
import os
import unittest
from unittest.mock import patch

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher  # Registers the native sketch type.
from PySide import QtCore, QtWidgets

from freecad.maxproframe.create_profiles_tool import CreateProfileTaskPanel
from freecad.maxproframe.edit_profile_tool import EditProfileTaskPanel
from freecad.maxproframe.ff_tools import TRANSLATIONSPATH, get_param_group
from freecad.maxproframe.profile import Profile

Z = App.Vector(0, 0, 1)


def line(x1, y1, x2, y2):
    return Part.LineSegment(App.Vector(x1, y1, 0), App.Vector(x2, y2, 0))


def arc(x, y, radius, first, last):
    """An arc around (x, y) from ``first`` to ``last`` degrees, counterclockwise."""
    circle = Part.Circle(App.Vector(x, y, 0), Z, radius)
    return Part.ArcOfCircle(circle, math.radians(first), math.radians(last))


# Straight 300 along X, a quarter turn of radius 100, straight 200 along Y: 657.08 mm on its axis.
BEND = (line(0, 0, 300, 0), arc(300, 100, 100, -90, 0), line(400, 100, 400, 300))
BEND_LENGTH = 500 + 50 * math.pi
# A closed frame 500 x 300 with corners of radius 50.
FRAME = (
    line(50, 0, 450, 0),
    arc(450, 50, 50, -90, 0),
    line(500, 50, 500, 250),
    arc(450, 250, 50, 0, 90),
    line(450, 300, 50, 300),
    arc(50, 250, 50, 90, 180),
    line(0, 250, 0, 50),
    arc(50, 50, 50, 180, 270),
)
CTRL = QtCore.Qt.ControlModifier


class TestProfileChains(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.prefs = App.ParamGet("User parameter:BaseApp/Preferences/General")
        language, locale, default = self.prefs.GetString("Language", ""), Gui.getLocale(), QtCore.QLocale()

        def restore_language():
            self.prefs.SetString("Language", language)
            Gui.setLocale(locale)
            Gui.updateLocale()
            QtCore.QLocale.setDefault(default)

        self.addCleanup(restore_language)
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
        Gui.addLanguagePath(TRANSLATIONSPATH)
        self.language("English", "en_US")
        self.doc = App.newDocument("ProfileChains")
        self.doc.UndoMode = 1
        name = self.doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        App.setActiveDocument(name)
        Gui.Selection.clearSelection()
        self.addCleanup(Gui.Selection.clearSelection)

    def language(self, language, default):
        self.prefs.SetString("Language", language)
        Gui.setLocale(language)
        Gui.updateLocale()
        QtCore.QLocale.setDefault(QtCore.QLocale(default))

    def sketch(self, *curves, name="Path"):
        sketch = self.doc.addObject("Sketcher::SketchObject", name)
        for curve in curves:
            sketch.addGeometry(curve, False)
        self.doc.recompute()
        self.assertEqual(len(sketch.Shape.Edges), len(curves))
        return sketch

    def wire(self, *curves, name="Path"):
        """A path whose edges keep the order of ``curves``: a sketch numbers those of a fork by its wires."""
        wire = self.doc.addObject("Part::Feature", name)
        wire.Shape = Part.Compound([curve.toShape() for curve in curves])
        return wire

    def panel(self, sketch=None, *edges):
        for edge in edges or ("",) * (sketch is not None):
            Gui.Selection.addSelection(self.doc.Name, sketch.Name, edge)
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

    def pick(self, sketch, edge, modifiers=None):
        """One click in the 3D view: it replaces the selection, except with Ctrl."""
        if modifiers is None:
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(self.doc.Name, sketch.Name, edge)
            return
        with patch.object(QtWidgets.QApplication, "keyboardModifiers", return_value=modifiers):
            Gui.Selection.addSelection(self.doc.Name, sketch.Name, edge)
        self.app.processEvents()

    def profiles(self):
        return [obj for obj in self.doc.Objects if hasattr(obj, "ProfileLength")]

    def paths(self):
        """The path edges of every profile in the document, each one sorted."""
        return sorted(sorted(profile.Target[1]) for profile in self.profiles())

    def rows(self, panel):
        rows = panel.edge_list_widget.list_widget
        return [rows.itemWidget(rows.item(index)).lbl_name.text() for index in range(rows.count())]

    def mode(self, panel):
        """The mode control when it shows, else None."""
        return None if panel.widget_piece_mode.isHidden() else panel.combo_piece_mode

    def notice(self, panel):
        label = panel.label_ignored_selection
        return None if label.isHidden() else label.text()

    def assert_valid(self, profile):
        self.assertTrue(profile.Shape.isValid())
        self.assertEqual(len(profile.Shape.Solids), 1)
        self.assertNotIn("Invalid", profile.State)
        self.assertNotIn("Error", profile.State)

    def count_recomputes(self):
        """The name of each profile recomputed from now on, in order. Call it before the profiles are made: FreeCAD
        keeps the ``execute`` it finds then."""
        recomputed, execute = [], Profile.execute

        def counted(proxy, obj, *args, **kwargs):
            recomputed.append(obj.Name)
            return execute(proxy, obj, *args, **kwargs)

        patcher = patch.object(Profile, "execute", counted)
        patcher.start()
        self.addCleanup(patcher.stop)
        return recomputed

    def parallel_lines(self, count):
        return self.sketch(*(line(0, 100 * i, 300, 100 * i) for i in range(count)))

    def test_a_pick_recomputes_only_the_new_preview(self):
        recomputed = self.count_recomputes()
        sketch = self.parallel_lines(4)
        self.panel(sketch, "Edge1")
        for edge in ("Edge2", "Edge3", "Edge4"):
            recomputed.clear()
            self.pick(sketch, edge)
            self.assertEqual(recomputed, [self.profiles()[-1].Name])
        self.assertEqual(len(self.profiles()), 4)
        for profile in self.profiles():
            self.assert_valid(profile)
            self.assertAlmostEqual(profile.Shape.BoundBox.XLength, 300, places=4)

    def test_a_value_recomputes_each_selected_piece_once(self):
        recomputed = self.count_recomputes()
        sketch = self.parallel_lines(4)
        panel = self.panel(sketch, "Edge1", "Edge2", "Edge3", "Edge4")
        rows = panel.edge_list_widget.list_widget
        rows.selectAll()
        recomputed.clear()
        panel.form_proxy.sb_offset_x.setValue(15)
        self.assertEqual(sorted(recomputed), sorted(profile.Name for profile in self.profiles()))
        for profile in self.profiles():
            self.assert_valid(profile)
            self.assertAlmostEqual(App.Units.Quantity(profile.OffsetX).Value, 15)
        rows.clearSelection()
        rows.setCurrentRow(1)
        recomputed.clear()
        panel.form_proxy.sb_offset_x.setValue(20)
        self.assertEqual(recomputed, [self.profiles()[1].Name])

    def test_ok_leaves_the_pieces_up_to_date_without_making_them_again(self):
        recomputed = self.count_recomputes()
        sketch = self.parallel_lines(3)
        panel = self.panel(sketch, "Edge1", "Edge2", "Edge3")
        recomputed.clear()
        self.assertTrue(panel.accept())
        self.assertEqual(recomputed, [])
        self.assertEqual([profile.State for profile in self.profiles()], [["Up-to-date"]] * 3)

    def test_previews_follow_a_path_changed_with_the_panel_open(self):
        sketch = self.parallel_lines(2)
        self.panel(sketch, "Edge1", "Edge2")
        sketch.Placement.Base = App.Vector(0, 0, 70)
        self.doc.recompute()
        for profile in self.profiles():
            self.assertAlmostEqual(profile.Shape.BoundBox.Center.z, 70, places=4)

    def test_mode_control_shows_only_for_a_chain_with_an_arc(self):
        straight = self.sketch(line(0, -500, 100, -500), line(100, -500, 200, -500), name="Straight")
        bend = self.sketch(*BEND)
        panel = self.panel(straight)
        self.assertIsNone(self.mode(panel))
        self.assertEqual(self.paths(), [["Edge1"], ["Edge2"]])
        self.assertEqual(self.rows(panel), ["• Edge 1 (Straight)", "• Edge 2 (Straight)"])
        self.pick(bend, "Edge1")
        self.assertIsNone(self.mode(panel))
        self.pick(bend, "Edge2")
        combo = self.mode(panel)
        self.assertEqual([combo.itemText(i) for i in range(combo.count())], ["One bent piece", "One piece per edge"])
        self.assertEqual(combo.currentText(), "One bent piece")
        self.assertEqual(panel.label_piece_mode.text(), "Curved path")

    def test_mode_is_remembered_on_ok(self):
        sketch = self.sketch(*BEND)
        panel = self.panel(sketch)
        self.mode(panel).setCurrentIndex(1)
        panel.reject()
        panel = self.panel()
        self.assertEqual(self.mode(panel).currentIndex(), 0)
        self.mode(panel).setCurrentIndex(1)
        self.assertTrue(panel.accept(defer=False))
        panel = self.panel()
        self.assertEqual(self.mode(panel).currentIndex(), 1)

    def test_one_piece_is_one_row_one_preview_and_one_profile(self):
        sketch = self.sketch(*BEND)
        panel = self.panel(sketch)
        self.assertEqual(self.rows(panel), ["• Edges 1-3 (Path)"])
        self.assertEqual(panel.edge_list_widget.lbl_title.text(), "Selected edges (3):")
        self.assertEqual(panel.form_proxy.label_attach.text(), "3 edges selected")
        self.assertEqual(panel.label_editing_edge.text(), "Editing: Edges 1-3 · Path")
        self.assertIsNone(self.notice(panel))
        self.assertEqual(self.paths(), [["Edge1", "Edge2", "Edge3"]])
        preview = self.profiles()[0]
        self.assertAlmostEqual(preview.Length.Value, BEND_LENGTH, 4)
        if os.environ.get("FF_REPORTS"):
            panel.form[0].resize(380, 900)
            panel.form[0].grab().save(os.path.join(os.environ["FF_REPORTS"], "create-profile-chain.png"))

        # Its placement belongs to the piece.
        panel.set_rotation(90)
        panel.set_anchor(0, 2)
        panel.set_offset(5, -7)
        panel.form_proxy.cb_mirror_h.setChecked(True)
        panel.form_proxy.cb_mirror_v.setChecked(True)
        panel.form_proxy.cb_pre_extend.setChecked(True)
        self.assertTrue(panel.accept(defer=False))
        self.assertEqual(self.paths(), [["Edge1", "Edge2", "Edge3"]])
        profile = self.profiles()[0]
        self.assertEqual(
            (profile.RotationAngle, profile.AnchorX, profile.AnchorY, profile.MirrorH, profile.MirrorV),
            (90, "Left", "Top", True, True),
        )
        self.assertEqual((profile.OffsetX.Value, profile.OffsetY.Value), (5, -7))
        self.assertEqual((profile.OffsetA, profile.OffsetB), (profile.ProfileWidth,) * 2)
        self.assert_valid(profile)

    def test_clicks_on_any_edge_act_on_the_piece(self):
        sketch = self.sketch(*BEND, line(0, -500, 100, -500))
        panel = self.panel(sketch)
        self.assertEqual(self.rows(panel), ["• Edges 1-3 (Path)", "• Edge 4 (Path)"])
        self.pick(sketch, "Edge4")
        self.assertEqual(panel.label_editing_edge.text(), "Editing: Edge 4 · Path")
        self.pick(sketch, "Edge2")
        self.assertEqual(panel.label_editing_edge.text(), "Editing: Edges 1-3 · Path")
        piece = next(profile for profile in self.profiles() if len(profile.Target[1]) == 3)
        self.assertEqual(piece.ViewObject.Transparency, 35)
        panel.edge_list_widget.list_widget.selectAll()
        self.assertEqual(panel.label_editing_edge.text(), "Editing 2 pieces")

        self.pick(sketch, "Edge4")
        self.pick(sketch, "Edge3", CTRL)
        self.assertEqual(self.rows(panel), ["• Edge 4 (Path)"])
        self.assertEqual(self.paths(), [["Edge4"]])
        # Left out as a whole: a later refresh does not bring back the other edges of the piece.
        self.assertTrue(panel.apply())
        self.assertEqual(self.paths(), [["Edge4"]])

        # A normal click on an edge puts back that edge; the row button removes a piece like Ctrl+click.
        self.pick(sketch, "Edge1")
        self.pick(sketch, "Edge2")
        self.assertEqual(self.paths(), [["Edge1", "Edge2"], ["Edge4"]])
        rows = panel.edge_list_widget.list_widget
        rows.itemWidget(rows.item(1)).btn_remove.click()
        self.assertTrue(panel.accept(defer=False))
        self.assertEqual(self.paths(), [["Edge4"]])

    def test_click_again_before_the_removal_keeps_the_piece(self):
        sketch = self.sketch(*BEND)
        panel = self.panel(sketch, "Edge1", "Edge2", "Edge3")
        with patch.object(QtWidgets.QApplication, "keyboardModifiers", return_value=CTRL):
            Gui.Selection.removeSelection(self.doc.Name, sketch.Name, "Edge3")
        Gui.Selection.addSelection(self.doc.Name, sketch.Name, "Edge3")
        self.app.processEvents()
        self.assertEqual(self.rows(panel), ["• Edges 1-3 (Path)"])
        self.assertEqual(self.paths(), [["Edge1", "Edge2", "Edge3"]])

    def test_one_piece_per_edge(self):
        get_param_group(writable=True).SetBool("Default One Piece", False)
        sketch = self.sketch(*BEND, line(400, 300, 100, 300))
        panel = self.panel(sketch)
        self.assertEqual(self.mode(panel).currentText(), "One piece per edge")
        self.assertEqual(self.rows(panel), [f"• Edge {number} (Path)" for number in (1, 2, 3, 4)])
        self.assertEqual(panel.edge_list_widget.lbl_title.text(), "Selected edges (4):")
        self.assertIsNone(self.notice(panel))
        self.pick(sketch, "Edge2")
        panel.set_rotation(90)
        self.assertTrue(panel.accept(defer=False))
        self.assertEqual(self.paths(), [["Edge1"], ["Edge2"], ["Edge3"], ["Edge4"]])
        self.assertEqual({p.Target[1][0]: p.RotationAngle for p in self.profiles()}["Edge2"], 90)
        self.assertEqual(sorted(p.RotationAngle for p in self.profiles()), [0, 0, 0, 90])
        for profile in self.profiles():
            self.assert_valid(profile)

    def test_switching_the_mode_rebuilds_the_previews(self):
        sketch = self.sketch(*BEND, line(0, -500, 100, -500))
        names = [obj.Name for obj in self.doc.Objects]
        undos = self.doc.UndoCount
        panel = self.panel(sketch)
        self.pick(sketch, "Edge4")
        panel.set_rotation(180)
        self.pick(sketch, "Edge1")
        panel.set_rotation(90)
        self.mode(panel).setCurrentIndex(1)
        self.assertEqual(self.paths(), [["Edge1"], ["Edge2"], ["Edge3"], ["Edge4"]])
        self.assertEqual(self.rows(panel), [f"• Edge {number} (Path)" for number in (1, 2, 3, 4)])
        # Every edge has the values of its piece, and the rows of the piece stay selected.
        self.assertEqual({p.Target[1][0]: p.RotationAngle for p in self.profiles()}["Edge4"], 180)
        self.assertEqual(sorted(p.RotationAngle for p in self.profiles()), [90, 90, 90, 180])
        self.assertEqual(panel.label_editing_edge.text(), "Editing 3 edges")

        # Different values: the piece takes those of the edge being edited.
        self.pick(sketch, "Edge2")
        panel.set_rotation(270)
        panel.set_offset(3, 0)
        self.mode(panel).setCurrentIndex(0)
        self.assertEqual(self.rows(panel), ["• Edges 1-3 (Path)", "• Edge 4 (Path)"])
        self.assertEqual(self.paths(), [["Edge1", "Edge2", "Edge3"], ["Edge4"]])
        piece = next(profile for profile in self.profiles() if len(profile.Target[1]) == 3)
        self.assertEqual((piece.RotationAngle, piece.OffsetX.Value), (270, 3))
        self.assertEqual(panel.get_rotation(), 270)
        self.assertEqual(panel.label_editing_edge.text(), "Editing: Edges 1-3 · Path")

        # Or, while another row is edited, those of its first edge in the list.
        self.mode(panel).setCurrentIndex(1)
        self.pick(sketch, "Edge1")
        panel.set_rotation(0)
        self.pick(sketch, "Edge4")
        self.mode(panel).setCurrentIndex(0)
        self.assertEqual(panel.label_editing_edge.text(), "Editing: Edge 4 · Path")
        piece = next(profile for profile in self.profiles() if len(profile.Target[1]) == 3)
        self.assertEqual(piece.RotationAngle, 0)

        self.assertTrue(panel.accept(defer=False))
        self.assertEqual(self.doc.UndoCount, undos + 1)
        self.assertEqual(len(self.profiles()), 2)
        self.doc.undo()
        self.assertEqual([obj.Name for obj in self.doc.Objects], names)

    def test_cancel_after_switching_leaves_the_document(self):
        sketch = self.sketch(*BEND)
        names, undos = [obj.Name for obj in self.doc.Objects], self.doc.UndoCount
        panel = self.panel(sketch)
        self.mode(panel).setCurrentIndex(1)
        self.mode(panel).setCurrentIndex(0)
        self.assertTrue(panel.reject())
        self.assertEqual([obj.Name for obj in self.doc.Objects], names)
        self.assertEqual(self.doc.UndoCount, undos)

    def test_splits_are_told(self):
        # A sharp corner at the end of Edge3, and a second tangent way on at the start of the arc.
        corner = self.sketch(*BEND, line(400, 300, 100, 300))
        fork = self.wire(*BEND, arc(300, -100, 100, 0, 90), name="Fork")
        panel = self.panel(corner)
        told = "Split into separate pieces at sharp corners: Path Edge3 / Edge4"
        self.assertEqual(self.paths(), [["Edge1", "Edge2", "Edge3"], ["Edge4"]])
        self.assertEqual(self.notice(panel), told)
        Gui.Selection.addSelection(self.doc.Name, fork.Name)
        forked = "Split into separate pieces where more than one edge continues the path: Fork Edge1 / Edge2 / Edge4"
        self.assertEqual(self.notice(panel), f"{told}\n{forked}")
        self.mode(panel).setCurrentIndex(1)
        self.assertIsNone(self.notice(panel))

    def test_edges_that_nearly_join_are_told(self):
        gap = self.wire(*BEND[:2], line(400, 100.02, 400, 300), name="Gap")
        kink = self.wire(*BEND[:2], line(400, 100, 401, 300), name="Kink")
        panel = self.panel(gap)
        told = "Separate pieces where edges nearly meet or are nearly tangent: Gap Edge2 / Edge3"
        self.assertEqual(self.paths(), [["Edge1", "Edge2"], ["Edge3"]])
        self.assertEqual(self.notice(panel), told)
        Gui.Selection.addSelection(self.doc.Name, kink.Name)
        self.assertEqual(self.notice(panel), f"{told}, Kink Edge2 / Edge3")
        self.mode(panel).setCurrentIndex(1)
        self.assertIsNone(self.notice(panel))

    def test_a_loop_with_one_corner_has_no_notice(self):
        side = 100 * math.sqrt(2)
        loop = self.sketch(line(0, 0, 100, 100), arc(0, 200, side, -45, 225), line(-100, 100, 0, 0))
        panel = self.panel(loop)
        self.assertEqual(self.rows(panel), ["• Edges 1-3 (Path)"])
        self.assertIsNone(self.notice(panel))
        self.assertTrue(panel.accept(defer=False))
        self.assert_valid(self.profiles()[0])

    def test_a_closed_chain_is_one_piece(self):
        sketch = self.sketch(*FRAME)
        panel = self.panel(sketch)
        self.assertEqual(self.rows(panel), ["• Edges 1-8 (Path)"])
        self.assertIsNone(self.notice(panel))
        # The ends meet at the joint: Extend has nothing to extend, also when it is switched on for the preview.
        panel.form_proxy.cb_pre_extend.setChecked(True)
        self.assertTrue(panel.accept(defer=False))
        profile = self.profiles()[0]
        self.assertEqual(self.paths(), [[f"Edge{number}" for number in range(1, 9)]])
        self.assertEqual((profile.OffsetA, profile.OffsetB), (0, 0))
        self.assertAlmostEqual(profile.Length.Value, 1200 + 100 * math.pi, 3)
        self.assert_valid(profile)

    def test_a_closed_chain_picked_out_of_order(self):
        """Edge by edge, no pick next to the one before: one row and one preview, with the rotation of its edges."""
        sketch = self.sketch(*FRAME)
        panel = self.panel(sketch, "Edge4")
        panel.set_rotation(90)
        for number in (8, 2, 6, 1, 5, 3, 7):
            self.pick(sketch, f"Edge{number}")
        self.assertEqual(self.rows(panel), ["• Edges 1-8 (Path)"])
        self.assertEqual(self.paths(), [[f"Edge{number}" for number in range(1, 9)]])
        self.assertEqual((self.profiles()[0].RotationAngle, panel.get_rotation()), (90, 90))
        self.assertTrue(panel.accept(defer=False))
        (profile,) = self.profiles()
        self.assertEqual(profile.RotationAngle, 90)
        self.assertTrue(profile.ClosedPath)
        self.assert_valid(profile)

    def test_one_piece_per_edge_matches_at_the_joints(self):
        """The previews are made again as a pick joins their edges, with their values, captions and Cancel as ever."""
        get_param_group(writable=True).SetBool("Default One Piece", False)
        sketch = self.sketch(*BEND)
        sketch.Placement = App.Placement(App.Vector(), App.Rotation(App.Vector(1, 1, 0), 40))
        self.doc.recompute()
        panel = self.panel(sketch, "Edge1")
        panel.set_rotation(90)
        self.assertNotIn("BendEdge", self.profiles()[0].PropertiesList)
        self.pick(sketch, "Edge2")
        self.assertEqual(self.rows(panel), ["• Edge 1 (Path)", "• Edge 2 (Path)"])
        self.assertEqual(panel.label_editing_edge.text(), "Editing: Edge 2 · Path")
        panel.edge_list_widget.list_widget.selectAll()
        self.assertEqual(panel.label_editing_edge.text(), "Editing 2 edges")
        straight, bend = sorted(self.profiles(), key=lambda profile: profile.Target[1][0])
        self.assertEqual((straight.RotationAngle, bend.RotationAngle), (90, 90))
        self.assertEqual((straight.BendEdge[0], sorted(straight.BendEdge[1])), (sketch, ["Edge1", "Edge2"]))
        for x in (0, 1):
            ways = [
                profile.Placement.Rotation.multVec(App.Vector(1 - x, x, 0)).cross(
                    sketch.Placement.Rotation.multVec(Z)
                ).Length
                for profile in (straight, bend)
            ]  # fmt: skip
            self.assertAlmostEqual(ways[0], ways[1], places=6)
            self.assertAlmostEqual(ways[0], x == 1 and 1 or 0, places=6)
        # Without the bend the straight one is a profile like any other again.
        rows = panel.edge_list_widget.list_widget
        rows.itemWidget(rows.item(1)).btn_remove.click()
        (straight,) = self.profiles()
        self.assertEqual(straight.RotationAngle, 90)
        self.assertNotIn("BendEdge", straight.PropertiesList)

    def test_adding_and_removing_edges_regroups_the_pieces(self):
        sketch = self.wire(*BEND, arc(300, -100, 100, 0, 90))
        panel = self.panel(sketch, "Edge1")
        panel.set_rotation(90)
        self.pick(sketch, "Edge3")
        panel.set_rotation(180)
        self.assertEqual(self.paths(), [["Edge1"], ["Edge3"]])
        # The arc joins both: one piece with the values of the edge being edited, and no preview left behind.
        self.pick(sketch, "Edge2")
        self.assertEqual(self.rows(panel), ["• Edges 1-3 (Path)"])
        self.assertEqual(self.paths(), [["Edge1", "Edge2", "Edge3"]])
        self.assertEqual(self.profiles()[0].RotationAngle, 180)
        self.assertEqual(panel.label_editing_edge.text(), "Editing: Edges 1-3 · Path")
        # A second way on splits them, and removing it joins them again.
        self.pick(sketch, "Edge4")
        self.assertEqual(self.paths(), [["Edge1"], ["Edge2", "Edge3"], ["Edge4"]])
        self.assertEqual(panel.label_editing_edge.text(), "Editing: Edge 4 · Path")
        self.assertIsNotNone(self.notice(panel))
        rows = panel.edge_list_widget.list_widget
        rows.itemWidget(rows.item(rows.count() - 1)).btn_remove.click()
        self.assertEqual(self.paths(), [["Edge1", "Edge2", "Edge3"]])
        self.assertEqual(self.rows(panel), ["• Edges 1-3 (Path)"])
        self.assertIsNone(self.notice(panel))
        self.assertEqual(self.profiles()[0].RotationAngle, 180)

    def test_edit_panel_on_a_chain(self):
        sketch = self.sketch(*BEND)
        panel = self.panel(sketch)
        panel.set_rotation(90)
        self.assertTrue(panel.accept(defer=False))
        profile = self.profiles()[0]
        target = (profile.Target[0], tuple(profile.Target[1]))
        edit = EditProfileTaskPanel(profile)
        edit.open()
        self.assertEqual(edit.form_proxy.combo_size.currentText(), profile.SizeName)
        self.assertEqual(edit.get_rotation(), 90)
        sizes = edit.form_proxy.combo_size
        sizes.setCurrentIndex((sizes.currentIndex() + 1) % sizes.count())
        edit.set_offset(4, 6)
        size, width = sizes.currentText(), edit.form_proxy.sb_width.value()
        self.assertTrue(edit.accept())
        self.assertEqual((profile.SizeName, profile.ProfileWidth), (size, width))
        self.assertEqual((profile.OffsetX.Value, profile.OffsetY.Value), (4, 6))
        self.assertEqual((profile.Target[0], tuple(profile.Target[1])), target)
        self.assertEqual(len(target[1]), 3)
        self.assert_valid(profile)

    def test_spanish(self):
        self.language("Spanish", "es_ES")
        sketch = self.sketch(*BEND, line(400, 300, 100, 300))
        panel = self.panel(sketch)
        combo = self.mode(panel)
        self.assertEqual(panel.label_piece_mode.text(), "Trayectoria curva")
        self.assertEqual(
            [combo.itemText(i) for i in range(combo.count())], ["Una pieza curvada", "Una pieza por arista"]
        )
        self.assertIn("soldalas", combo.toolTip())
        self.assertEqual(self.rows(panel), ["• Aristas 1-3 (Path)", "• Arista 4 (Path)"])
        self.assertEqual(self.notice(panel), "Se separó en piezas distintas en las esquinas vivas: Path Edge3 / Edge4")
        gap = self.wire(*BEND[:2], line(400, 100.02, 400, 300), name="Gap")
        Gui.Selection.addSelection(self.doc.Name, gap.Name)
        self.assertIn("Piezas separadas donde las aristas casi se tocan o son casi tangentes: Gap", self.notice(panel))


if __name__ == "__main__":
    unittest.main()
