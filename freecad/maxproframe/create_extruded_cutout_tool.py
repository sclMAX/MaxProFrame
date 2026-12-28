import glob
import json
import os

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui

from freecad.maxproframe._utils import check_subelement, hide, is_foldedbar
from freecad.maxproframe.bent_axis import bent_face_problem, bent_path
from freecad.maxproframe.create_end_miter_tool import _alive, _base_profile, _failures
from freecad.maxproframe.create_extend_cut_tool import _selected_items, piece_problem, show_panel
from freecad.maxproframe.create_profiles_tool import place_in_container_of
from freecad.maxproframe.expression_fields import (
    bind,
    count_field,
    expression_of,
    expressions_of,
    fit_width,
    length_field,
    restore_expressions,
)
from freecad.maxproframe.extruded_cutout import (
    ALONG_PATH,
    CUT_TYPES,
    MAX_COUNT,
    ExtrudedCutout,
    ViewProviderExtrudedCutout,
    axis_positions,
    cutout_moved,
    pattern_extents,
    wall_thickness,
    write_runs,
)
from freecad.maxproframe.ff_tools import (
    ICONPATH,
    PROFILEIMAGES_PATH,
    PROFILESPATH,
    QT_TRANSLATE_NOOP,
    UIPATH,
    FormProxy,
    add_command,
    translate,
)
from freecad.maxproframe.folded_bar import release_piece, segment_at
from freecad.maxproframe.frameforge_exceptions import FrameForgeException
from freecad.maxproframe.profile_chain import is_bent
from freecad.maxproframe.qt_lifetime import keep_alive_until_destroyed
from freecad.maxproframe.ui_forms import load_form

# Cut type of the cutouts made from the face panel: the wall under the face only.
GUIDED_CUT_TYPE = "One wall"
# A face whose normal leans this much (cosine) along the profile axis is an end face, not a wall.
END_FACE_TOLERANCE = 1e-6
# Shown names of the cut types, in CUT_TYPES order.
CUT_TYPE_LABELS = {
    "Through All": QT_TRANSLATE_NOOP("MaxProFrame", "Through All"),
    "Distance": QT_TRANSLATE_NOOP("MaxProFrame", "Distance"),
    "One wall": QT_TRANSLATE_NOOP("MaxProFrame", "One wall"),
}
# Depth range of a Distance cut, in mm.
MIN_DEPTH = 0.01
MAX_DEPTH = 1e6
# Rows of the Pattern group: (field name, prefix of the count and pitch properties of the cutout).
PATTERN_ROWS = (("backward", "AlongBackward"), ("forward", "AlongForward"))
PATTERN_PROPERTIES = tuple(f"{prop}{kind}" for _, prop in PATTERN_ROWS for kind in ("Count", "Pitch"))
# Longest pitch a Pattern field is as wide as.
LONGEST_PITCH = 9999.99
# Below this two lengths (mm) are the same.
LENGTH_TOLERANCE = 1e-6


def tube_face(
    obj: "App.DocumentObject", face: "str | list[str]", point: "App.Vector | None" = None
) -> "tuple[App.DocumentObject, str | list[str]]":
    """(object, face name) a cutout of the face ``face`` ("Face3" or ["Face3"]) of ``obj`` is made on.

    A face of a Folded Bar stands for the face of the tube under the global ``point`` (mm; None: the center of the
    face), as a click on the bar does (``folded_bar.segment_at``). ValueError with the reason for a point on a bend.
    Any other object keeps its face: a face resolved once resolves to itself, whatever ``point``.
    """
    if not is_foldedbar(obj):
        return obj, face
    pick = segment_at(obj, face[0] if isinstance(face, (list, tuple)) else face, point)
    if pick.reason:
        raise ValueError(pick.reason)
    return pick.tip, pick.face


def _refuse_bend(obj, face):
    """ValueError when a cutout cannot be made on the ``face`` ("Face3" or ["Face3"]) of ``obj``, a bent piece: one that
    is no flat side of it, or a piece in error."""
    path = bent_path(obj)
    if path is None:
        return
    problem = bent_face_problem(path, obj, check_subelement(obj, face if isinstance(face, str) else face[0], "Face"))
    if problem is not None:
        raise ValueError(problem)


def make_extruded_cutout(
    sketch: "App.DocumentObject | None",
    selected_face: "tuple | list",
    *,
    point: "App.Vector | None" = None,
) -> "App.DocumentObject":
    """A cutout of the face ``selected_face`` (object, "FaceN" or ["FaceN"]) by ``sketch``, as Cutout / Hole makes it.

    ``sketch``: the sketch whose closed wires are cut, or None to make the cutout before its sketch: until its
    ``Sketch`` property is set, a recompute cuts nothing and reports on the console that the sketch is missing.

    A face of a Folded Bar stands for the face of the tube under the global ``point`` (``tube_face``): the cutout
    cuts that tube and the bar folds it at the next recompute of the document, with or without the GUI. The
    sketch joins the folder or Part/Body holding the object of the face, then the cutout does, before either links to
    anything; it is hidden, with or without the GUI (``_utils.hide``). A face already resolved by ``tube_face`` is kept
    as it is, without ``point``. A bent piece takes cutouts on the flat sides of its straight runs and of its bends, the
    sketch parallel to the face. ValueError, before anything is made, for a point on a bend of a bar, and for a curved
    face or an end of a bent piece, or one in error. No transaction, no recompute.
    """
    selected_face = tube_face(*selected_face, point)
    selected_object = selected_face[0]
    _refuse_bend(*selected_face)
    if sketch is not None:
        # A Part receiving the sketch later would drag in what the cutout links to, up to the profiles of other
        # Parts a trim is cut against.
        place_in_container_of(sketch, selected_object)
    obj = selected_object.Document.addObject("Part::FeaturePython", f"{selected_object.Name}_Ex")
    # Named after the object, labelled after its label, as trims are (_Tr, _Mt).
    obj.Label = f"{selected_object.Label}_Ex"
    obj.addExtension("Part::AttachExtensionPython")
    # Placed before it links to its base, so the Part does not drag in what the base links to.
    place_in_container_of(obj, selected_object)
    ExtrudedCutout(obj, sketch, selected_face)
    if getattr(obj, "ViewObject", None) is not None:
        ViewProviderExtrudedCutout(obj.ViewObject)
    if sketch is not None:
        # As the tree does as it lists the sketch under the cutout; without the GUI in the saved Visibility.
        hide(sketch)
    return obj


def face_outline(obj, face):
    """Names of the edges of ``obj`` that bound its face ``face``."""
    edges = obj.Shape.getElement(face).Edges
    return [
        f"Edge{index}"
        for index, edge in enumerate(obj.Shape.Edges, start=1)
        if any(edge.isSame(face_edge) for face_edge in edges)
    ]


def _attach_along(sketch, path, obj, face):
    """Attach ``sketch`` to the ``face`` of ``obj``, bent along ``path``, by the path edge of the bend nearest to the run
    of the face: at the end of the bend toward that run, on the bending plane whatever the tilt of the path.

    Not by the face or a corner of it: a bevel, a miter or a trim moves the corners and numbers them again.
    """
    shape = obj.Shape.getElement(face)
    run = path.runs_of(shape)[0]
    index = path.stretches.index(run)
    bends = [place for place, stretch in enumerate(path.stretches) if stretch.run.bent]
    bend = min(bends, key=lambda place: abs(place - index))
    first = index < bend or index == bend > 0 or len(path.stretches) == 1
    stretch = path.stretches[bend]
    joint = stretch.frame_at(stretch.start + (0 if first else stretch.length))
    source, names = _base_profile(obj).Target
    sketch.AttachmentSupport = [(source, names[bend % len(names)])]
    sketch.MapMode = ALONG_PATH
    ends = {}
    for parameter in (0, 1):
        sketch.MapPathParameter = parameter
        sketch.positionBySupport()
        ends[parameter] = sketch.Placement
    parameter = min(ends, key=lambda end: ends[end].Base.distanceToPoint(joint.Base))
    frame, normal = ends[parameter], shape.normalAt(0, 0)
    along = joint.Rotation.multVec(App.Vector(0, 0, 1))
    origin = frame.Base - normal * (frame.Base - shape.CenterOfMass).dot(normal)
    placed = App.Placement(origin, App.Rotation(along, normal.cross(along), normal, "ZXY"))
    sketch.MapPathParameter = parameter
    sketch.AttachmentOffset = frame.inverse().multiply(placed)


def make_cutout_sketch(
    obj: "App.DocumentObject", face: str, *, point: "App.Vector | None" = None
) -> "App.DocumentObject":
    """A sketch on the face ``face`` ("FaceN") of ``obj``, in its container, holding the face outline.

    The outline is external geometry, so construction: it builds no wire of the cut. A face of a Folded Bar stands
    for the face of the tube under the global ``point`` (``tube_face``), and the cutout made with the sketch goes on
    that tube, which the bar folds at the next recompute. ValueError, before anything is made,
    for a point on a bend of a bar, and for a curved face or an end of a bent piece, or one in error. No transaction, no
    recompute.
    """
    obj, face = tube_face(obj, face, point)
    _refuse_bend(obj, face)
    sketch = obj.Document.addObject("Sketcher::SketchObject", f"{obj.Name}_Sketch")
    sketch.Label = f"{obj.Label}_Sketch"
    # Sketcher rejects external geometry from outside the sketch's own container.
    place_in_container_of(sketch, obj)
    path = bent_path(obj)
    if path is None:
        sketch.AttachmentSupport = [(obj, face)]
        sketch.MapMode = "FlatFace"
    else:
        # FlatFace goes by where the piece is attached, its end A: a sketch on another run would not go with its face.
        _attach_along(sketch, path, obj, face)
    for edge in face_outline(obj, face):
        sketch.addExternal(obj.Name, edge)
    return sketch


def face_problem(obj, sub):
    """Why the element ``sub`` of ``obj`` cannot be the face to cut, or None when it can."""
    problem = piece_problem(None, obj)
    if problem is not None:
        return problem
    try:
        path = bent_path(obj)
    except ValueError as refusal:
        return str(refusal)
    if not sub:
        return translate("MaxProFrame", "{}: pick one of its faces").format(obj.Label)
    face = obj.getSubObject(sub)
    if not isinstance(face, Part.Face):
        return translate("MaxProFrame", "{}: {} is not a face").format(obj.Label, sub)
    if path is not None:
        return bent_face_problem(path, obj, sub)
    if not isinstance(face.Surface, Part.Plane):
        return translate("MaxProFrame", "{}: {} is not planar").format(obj.Label, sub)
    profile = _base_profile(obj)
    if profile is not None:
        # Profiles are extruded along their local Z: a wall face lies along it.
        axis = profile.Placement.Rotation.multVec(App.Vector(0, 0, 1))
        if abs(face.normalAt(0, 0).dot(axis)) > END_FACE_TOLERANCE:
            return translate("MaxProFrame", "{}: {} is an end face (wall thickness)").format(obj.Label, sub)
    return None


def face_at(obj, sub, point=None):
    """(object, face name, problem): what a click on the element ``sub`` of ``obj`` cuts; ``problem``: None or why.

    A click on a Folded Bar stands for the face, under the clicked global ``point``, of the tube the bar folds there
    (``folded_bar.segment_at``): the sketch and the cutout are made on that tube face, never on the bar, which folds
    the new cutout at the next recompute of the document. A click on a bend is refused with its reason.
    """
    if is_foldedbar(obj):
        if not sub:
            return obj, sub, translate("MaxProFrame", "{}: pick one of its faces").format(obj.Label)
        pick = segment_at(obj, sub, point)
        if pick.reason:
            return obj, sub, pick.reason
        obj, sub = pick.tip, pick.face
    return obj, sub, face_problem(obj, sub)


def _picked_point(obj, sub):
    """The global point the selection holds for the element ``sub`` of ``obj``, or None."""
    for item in Gui.Selection.getSelectionEx():
        if item.Object.Document.Name != obj.Document.Name or item.Object.Name != obj.Name:
            continue
        for name, point in zip(item.SubElementNames, item.PickedPoints):
            if name == sub:
                return point
    return None


def _folded(piece):
    """Whether a Folded Bar folds ``piece`` (it hides it)."""
    return any(is_foldedbar(obj) and piece in obj.Segments for obj in piece.InList)


def _edit_sketch(doc_name, name, cutout_name=None, created=True):
    """Open the sketch ``name`` in the Sketcher, unless it is gone (undone, document closed).

    FreeCAD shows one task dialog at a time: another one open leaves the sketch closed.
    With ``cutout_name``, closing the sketch opens the depth panel of that cutout, a new one
    when ``created``.
    """
    doc = App.listDocuments().get(doc_name)
    sketch = doc.getObject(name) if doc is not None else None
    if sketch is not None and not Gui.Control.activeDialog():
        if cutout_name is not None:
            _DepthAfterSketch(doc_name, name, cutout_name, created)
        Gui.getDocument(doc_name).setEdit(sketch)


def _show_depth_panel(doc_name, cutout_name, created=True):
    """Open the depth panel of the cutout ``cutout_name``, unless it is gone or a dialog is open."""
    doc = App.listDocuments().get(doc_name)
    cutout = doc.getObject(cutout_name) if doc is not None else None
    if cutout is not None and not Gui.Control.activeDialog():
        Gui.Control.showDialog(CreateExtrudedCutoutTaskPanel(cutout, created=created))


class _DepthAfterSketch:
    """Opens the depth panel of a cutout once its sketch leaves the Sketcher, then stops listening."""

    # FreeCAD holds observers weakly enough to drop them: keep them alive while they listen.
    _listening = set()

    def __init__(self, doc_name, sketch_name, cutout_name, created=True):
        self.doc_name, self.sketch_name, self.cutout_name = doc_name, sketch_name, cutout_name
        self.created = created
        self._listening.add(self)
        Gui.addDocumentObserver(self)

    def slotResetEdit(self, vobj):
        obj = getattr(vobj, "Object", None)
        if obj is None or obj.Document.Name != self.doc_name or obj.Name != self.sketch_name:
            return
        self.stop()
        # The Sketcher closes its own task dialog after this signal.
        QtCore.QTimer.singleShot(0, lambda: _show_depth_panel(self.doc_name, self.cutout_name, self.created))

    def slotDeletedDocument(self, gui_doc):
        if gui_doc.Document.Name == self.doc_name:
            self.stop()

    def stop(self):
        self._listening.discard(self)
        try:
            Gui.removeDocumentObserver(self)
        except Exception:
            pass


class CutoutTaskPanel:
    """One planar face of a profile, trimmed profile, cutout or folded bar; OK draws a cut on it.

    ``selection`` items are (object, sub-element names): the first usable face is the face to
    cut, every other item is explained. A click picks another face. OK creates, in one Undo
    step, a sketch on the face (see make_cutout_sketch) and the cutout made with it, then opens
    the sketch once the panel is closed. Nothing changes the document before OK.
    """

    def __init__(self, selection=()):
        self.form = keep_alive_until_destroyed(load_form(os.path.join(UIPATH, "create_cutout.ui")))
        # FreeCAD may close the dialog without OK or Cancel: the form is then deleted.
        self.form.destroyed.connect(self._form_gone)
        self._translate_form()
        self.face = None
        self._closed = False
        messages = []
        for obj, subs in selection:
            messages += self._add_item(obj, subs)
        self._show(messages)

    def _translate_form(self):
        """Designer strings are not in the catalog: set their translations here."""
        form = self.form
        for setter, text in (
            (form.setWindowTitle, translate("MaxProFrame", "Cutout / Hole")),
            (form.groupBox_face.setTitle, translate("MaxProFrame", "Face")),
            (
                form.hint_label.setText,
                translate(
                    "MaxProFrame",
                    "Click another face to change it. OK creates a sketch on the face and opens it to draw the cutout.",
                ),
            ),
        ):
            setter(text)

    def _add_item(self, obj, subs):
        """Take the first usable face of ``obj`` among ``subs`` unless one is taken; return the problems."""
        if not is_foldedbar(obj):
            problem = piece_problem(None, obj)
            if problem is not None:
                return [problem]
        messages = []
        for sub in subs:
            source, face, problem = face_at(obj, sub, _picked_point(obj, sub) if is_foldedbar(obj) else None)
            if problem is not None:
                messages.append(problem)
            elif self.face is None:
                self.face = (source, face)
            else:
                messages.append(
                    translate("MaxProFrame", "{}: {} is not used, a cutout takes one face").format(obj.Label, sub)
                )
        return messages

    def _show(self, messages):
        if self.face is not None and not _alive(self.face[0]):
            self.face = None
        if self.face is None:
            text = translate(
                "MaxProFrame", "Click a planar face of a profile, a trimmed profile, a cutout or a folded bar."
            )
        else:
            obj, sub = self.face
            text = f"{obj.Label} ({obj.Name}) {sub}"
        self.form.face_label.setText(text)
        self.form.message_label.setText("\n".join(messages))

    def addSelection(self, doc, obj, sub, other):
        if self._closed:
            return
        document = App.getDocument(doc)
        source = document.getObject(getattr(obj, "Name", obj)) if document else None
        if source is None:
            return
        # ``other`` is the clicked point: on a Folded Bar it picks the tube.
        source, sub, problem = face_at(source, sub, other)
        if problem is not None:
            self._show([problem])
            return
        self.face = (source, sub)
        # Ctrl+Click keeps the faces clicked before selected: only this last one is used.
        faces = sum(
            isinstance(element, Part.Face)
            for item in Gui.Selection.getSelectionEx("", 0)
            for element in item.SubObjects
        )
        self._show(
            [translate("MaxProFrame", "Only the last face clicked is used: a cutout takes one face.")]
            if faces > 1
            else []
        )

    def removeSelection(self, doc, obj, sub):
        pass

    def clearSelection(self, other):
        pass

    def _form_gone(self, *args):
        self.clean()

    def closed(self):
        self.clean()

    def clean(self):
        self._closed = True
        try:
            Gui.Selection.removeObserver(self)
        except Exception:
            pass

    def reject(self):
        # Nothing was created before OK.
        self.clean()
        return True

    def accept(self):
        if self.face is None or not _alive(self.face[0]):
            self.face = None
            self._show(
                [
                    translate(
                        "MaxProFrame", "Select a planar face of a profile, a trimmed profile, a cutout or a folded bar."
                    )
                ]
            )
            return False
        obj, sub = self.face
        doc = obj.Document
        doc.openTransaction("Create Cutout")
        try:
            sketch = make_cutout_sketch(obj, sub)
            cutout = make_extruded_cutout(sketch, (obj, [sub]))
            cutout.CutType = GUIDED_CUT_TYPE
            doc.recompute()
            error = _failures([sketch, cutout])
        except Exception as exception:
            error = str(exception)
        if error:
            # Nothing is kept: the panel stays open with the error.
            doc.abortTransaction()
            doc.recompute()
            self._show([error])
            return False
        doc.commitTransaction()
        self.clean()
        # The sketch editor opens its own task dialog, once this one is closed; closing it opens the depth panel.
        doc_name, name, cutout_name = doc.Name, sketch.Name, cutout.Name
        QtCore.QTimer.singleShot(0, lambda: _edit_sketch(doc_name, name, cutout_name))
        return True


class CreateExtrudedCutoutTaskPanel:
    """Cut type and depth of a cutout, previewed live; OK keeps them in one Undo step.

    ``created``: the cutout was just made by the face panel and its sketch closed; Cancel then asks
    to delete the cutout with its sketch. Otherwise Cancel restores the values the panel opened with.
    Edit sketch keeps the values like OK, opens the sketch and opens this panel again once the
    sketch is closed, still ``created`` for a new cutout.
    """

    def __init__(self, obj, created=False):
        self.obj = obj
        self.created = created
        self.doc = obj.Document
        self._initial = (obj.CutType, obj.ExtrusionLength.Value)
        self._initial_pattern = self._pattern_of(obj)
        self._initial_expressions = expressions_of(obj, ("ExtrusionLength", *PATTERN_PROPERTIES))
        # A recompute pumps Qt events: a change, OK or Cancel arriving during it waits for it to end.
        self._recomputing = False
        self._pending = False
        self._deferred = None
        self.form = self._build_form()
        self.doc.openTransaction("Edit Cutout")
        # The faces of the piece may be others than when the cutout was placed: it is shown where it is now, and OK leaves
        # it there.
        self._initial_runs = getattr(obj, "PathRuns", None)
        self._placed_again = self._moved()
        if self._placed_again:
            write_runs(obj, "")
            self._apply()

    def _moved(self):
        try:
            return cutout_moved(self.obj)
        except Exception:  # noqa: BLE001 - a piece gone or in error: the cutout says so.
            return False

    def _build_form(self):
        form = QtGui.QWidget()
        form.setWindowTitle(translate("MaxProFrame", "Cutout / Hole"))
        layout = QtGui.QFormLayout(form)
        form.label_cut_type = QtGui.QLabel(translate("MaxProFrame", "Cut type"))
        form.combo_cut_type = QtGui.QComboBox()
        for cut_type in CUT_TYPES:
            form.combo_cut_type.addItem(translate("MaxProFrame", CUT_TYPE_LABELS[cut_type]), cut_type)
        form.combo_cut_type.setCurrentIndex(max(form.combo_cut_type.findData(self.obj.CutType), 0))
        form.label_depth = QtGui.QLabel(translate("MaxProFrame", "Depth"))
        form.spin_depth = length_field(MIN_DEPTH, MAX_DEPTH, self._initial_depth())
        bind(form.spin_depth, self.obj, "ExtrusionLength")
        form.button_edit_sketch = QtGui.QPushButton(translate("MaxProFrame", "Edit sketch"))
        form.button_edit_sketch.setEnabled(self.obj.Sketch is not None)
        if self.obj.Sketch is not None and getattr(self.obj.Sketch, "ViewObject", None) is not None:
            form.button_edit_sketch.setIcon(self.obj.Sketch.ViewObject.Icon)
        layout.addRow(form.label_cut_type, form.combo_cut_type)
        layout.addRow(form.label_depth, form.spin_depth)
        self._build_pattern(form)
        layout.addRow(form.groupBox_pattern)
        form.warning_label = QtGui.QLabel()
        form.warning_label.setWordWrap(True)
        form.warning_label.setHidden(True)
        layout.addRow(form.warning_label)
        layout.addRow(form.button_edit_sketch)
        form.button_edit_sketch.clicked.connect(self._edit_sketch)
        form.combo_cut_type.currentIndexChanged.connect(self._apply)
        form.spin_depth.valueChanged.connect(self._apply)
        form.groupBox_pattern.toggled.connect(self._on_pattern_toggled)
        for spin in self._pattern_spins(form):
            spin.valueChanged.connect(self._apply)
        form.spin_depth.setEnabled(self.obj.CutType == "Distance")
        self._show_pattern(form)
        return form

    @staticmethod
    def _pattern_of(obj):
        """(count, pitch) of each row of ``obj``'s pattern."""
        return tuple((getattr(obj, f"{prop}Count"), getattr(obj, f"{prop}Pitch").Value) for _, prop in PATTERN_ROWS)

    def _build_pattern(self, form):
        """The checkable Pattern group: a count and a pitch on each side of the sketch, along the profile.

        The fields sit in ``form.pattern_fields``, hidden while the group is unchecked; it opens checked when
        the cutout has a cutout on either side.
        """
        form.groupBox_pattern = QtGui.QGroupBox(translate("MaxProFrame", "Pattern"))
        form.groupBox_pattern.setCheckable(True)
        form.pattern_fields = QtGui.QWidget()
        QtGui.QVBoxLayout(form.groupBox_pattern).addWidget(form.pattern_fields)
        grid = QtGui.QGridLayout(form.pattern_fields)
        grid.setContentsMargins(0, 0, 0, 0)
        # The fields keep their width: the labels take the room left.
        grid.setColumnStretch(0, 1)
        form.label_pattern_count = QtGui.QLabel(translate("MaxProFrame", "Cutouts per side"))
        form.label_pattern_pitch = QtGui.QLabel(translate("MaxProFrame", "Pitch"))
        grid.addWidget(form.label_pattern_count, 0, 1)
        grid.addWidget(form.label_pattern_pitch, 0, 2)
        labels = (translate("MaxProFrame", "← Backward"), translate("MaxProFrame", "Forward →"))
        for line, ((row, prop), label) in enumerate(zip(PATTERN_ROWS, labels), start=1):
            count = count_field(0, MAX_COUNT, getattr(self.obj, f"{prop}Count"))
            pitch = length_field(MIN_DEPTH, MAX_DEPTH, getattr(self.obj, f"{prop}Pitch").Value)
            fit_width(count, MAX_COUNT)
            fit_width(pitch, LONGEST_PITCH)
            bind(count, self.obj, f"{prop}Count")
            bind(pitch, self.obj, f"{prop}Pitch")
            setattr(form, f"label_{row}", QtGui.QLabel(label))
            setattr(form, f"spin_{row}_count", count)
            setattr(form, f"spin_{row}_pitch", pitch)
            for column, widget in enumerate((getattr(form, f"label_{row}"), count, pitch)):
                grid.addWidget(widget, line, column)
        # An expression on a count is a pattern too, even while it gives 0: unchecked would remove it.
        checked = any(count > 0 for count, _ in self._pattern_of(self.obj)) or any(
            expression_of(self.obj, f"{prop}Count") is not None for _, prop in PATTERN_ROWS
        )
        form.groupBox_pattern.setChecked(checked)
        form.pattern_fields.setHidden(not checked)

    @staticmethod
    def _pattern_spins(form):
        """The count and pitch fields of the Pattern group, in PATTERN_PROPERTIES order."""
        return [getattr(form, f"spin_{row}_{kind}") for row, _ in PATTERN_ROWS for kind in ("count", "pitch")]

    def _pattern_wanted(self, form):
        """(count, pitch) of each row the cutout gets: none on either side while the group is unchecked."""
        checked = form.groupBox_pattern.isChecked()
        return tuple(
            (getattr(form, f"spin_{row}_count").value() if checked else 0, getattr(form, f"spin_{row}_pitch").value())
            for row, _ in PATTERN_ROWS
        )

    def _on_pattern_toggled(self, checked):
        self.form.pattern_fields.setHidden(not checked)
        self._apply()

    def _pattern_title(self, form):
        """ "Pattern", followed by the number of cutouts, the sketch included, when checked: "Pattern: 4 cutouts"."""
        if not form.groupBox_pattern.isChecked():
            return translate("MaxProFrame", "Pattern")
        total = 1 + sum(count for count, _ in self._pattern_wanted(form))
        text = translate("MaxProFrame", "{} cutout") if total == 1 else translate("MaxProFrame", "{} cutouts")
        return translate("MaxProFrame", "Pattern: {}").format(text.format(total))

    def _pattern_warnings(self, form):
        """Lines on the pattern while checked: a cutout past the end of the face, copies on an end face.

        No overlap warning: a sketch may be meant to overlap its copies, and the preview shows them.
        """
        if not form.groupBox_pattern.isChecked():
            return []
        backward, forward = self._pattern_wanted(form)
        try:
            extents = pattern_extents(self.obj)
        except FrameForgeException as error:
            # A face square to the profile axis: only copies need a direction.
            return [str(error)] if backward[0] or forward[0] else []
        if extents is None:
            return []
        (sketch_min, sketch_max), (face_min, face_max) = extents
        lines = []
        offsets = axis_positions(backward, forward, True)
        if (
            sketch_min + offsets[0] < face_min - LENGTH_TOLERANCE
            or sketch_max + offsets[-1] > face_max + LENGTH_TOLERANCE
        ):
            lines.append(translate("MaxProFrame", "A cutout reaches past the end of the face."))
        return lines

    def _show_pattern(self, form):
        from freecad.maxproframe.create_drill_hole_tool import DrillHoleTaskPanel

        form.groupBox_pattern.setTitle(self._pattern_title(form))
        if is_bent(_base_profile(self.obj)) and not self.obj.isValid():
            # The cutout keeps its last shape: why, also for what a straight piece takes.
            warnings = [self.obj.getStatusString()]
        else:
            warnings = self._pattern_warnings(form)
            if self.obj.CutoutWarning:
                warnings.append(self.obj.CutoutWarning)
        form.warning_label.setHidden(not warnings)
        DrillHoleTaskPanel._tell(form.warning_label, "\n".join(warnings))

    def _initial_depth(self):
        """The stored depth of a Distance cut, else the thickness of the wall under the face."""
        if self.obj.CutType == "Distance":
            return self.obj.ExtrusionLength.Value
        try:
            base, (face_name, *_) = self.obj.baseObject
            thickness = wall_thickness(base.Shape, base.Shape.getElement(face_name))
        except Exception:
            thickness = None
        return thickness if thickness else self.obj.ExtrusionLength.Value

    def _apply(self, *args):
        """Preview the panel values; never recomputes inside a recompute of the panel.

        FreeCAD skips a recompute started during another one ("Recursive calling of recompute"), which left
        the cutout cut for a value typed halfway. A change meanwhile makes the running loop recompute once
        more, so the preview ends at the last values.
        """
        self.form.spin_depth.setEnabled(self.form.combo_cut_type.currentData() == "Distance")
        if self._recomputing:
            self._pending = True
            self._show_pattern(self.form)
            return
        self._recomputing = True
        try:
            while True:
                self._pending = False
                self._write()
                self.doc.recompute()
                # OK pressed meanwhile writes the last values itself, Cancel drops them.
                if not self._pending or self._deferred is not None:
                    break
        finally:
            self._recomputing = False
        try:
            self._show_pattern(self.form)
        finally:
            # OK or Cancel pressed meanwhile runs even when the warnings fail.
            deferred, self._deferred = self._deferred, None
            if deferred is not None and deferred() and Gui.Control.activeDialog():
                Gui.Control.closeDialog()

    def _defer(self, button):
        """OK or Cancel pressed during a recompute of the panel: run it once that recompute ends."""
        if not self._recomputing:
            return False
        self._deferred = button
        return True

    def _write(self):
        """Give the cutout the panel values."""
        cut_type = self.form.combo_cut_type.currentData()
        if self.obj.CutType != cut_type:
            self.obj.CutType = cut_type
        # An expression drives the depth on its own: the field only shows its value.
        if cut_type == "Distance" and expression_of(self.obj, "ExtrusionLength") is None:
            self.obj.ExtrusionLength = self.form.spin_depth.value()
        if not self.form.groupBox_pattern.isChecked():
            # Unchecked cuts the sketch alone: an expression on a count would keep the copies. Cancel brings it back.
            for _, prop in PATTERN_ROWS:
                if expression_of(self.obj, f"{prop}Count") is not None:
                    self.obj.setExpression(f"{prop}Count", None)
        self._set_pattern(self._pattern_wanted(self.form))

    def _set_pattern(self, pattern):
        """Give the cutout ``pattern`` ((count, pitch) per row); an expression drives its property on its own."""
        for (_, prop), (count, pitch) in zip(PATTERN_ROWS, pattern):
            for name, value in ((f"{prop}Count", count), (f"{prop}Pitch", pitch)):
                current = getattr(self.obj, name)
                current = current.Value if hasattr(current, "Value") else current
                if expression_of(self.obj, name) is None and abs(current - value) > LENGTH_TOLERANCE:
                    setattr(self.obj, name, value)

    def _edit_sketch(self, *args):
        """Keep the values in one Undo step, close the panel and open the sketch; closing it comes back here."""
        if self.obj.Sketch is None:
            return
        self.doc.commitTransaction()
        doc_name, sketch_name, cutout_name, created = self.doc.Name, self.obj.Sketch.Name, self.obj.Name, self.created
        # The button belongs to the dialog being closed: close it once its click is handled.
        QtCore.QTimer.singleShot(0, lambda: self._close_for_sketch(doc_name, sketch_name, cutout_name, created))

    def _close_for_sketch(self, doc_name, sketch_name, cutout_name, created):
        self._leave_edit()
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()
        QtCore.QTimer.singleShot(0, lambda: _edit_sketch(doc_name, sketch_name, cutout_name, created))

    def _leave_edit(self):
        gui_doc = Gui.getDocument(self.doc.Name)
        in_edit = gui_doc.getInEdit() if gui_doc is not None else None
        if in_edit is not None and in_edit.Object == self.obj:
            gui_doc.resetEdit()

    def accept(self):
        if self._defer(self.accept):
            return False
        # The last values, also when OK waited for a recompute that a change arrived during. A change during
        # this recompute only asks for one more, as in the preview, and lands in the same Undo step.
        self._recomputing = True
        try:
            while True:
                self._pending = False
                self._write()
                self.doc.recompute()
                if not self._pending:
                    break
        finally:
            self._recomputing = False
            self._deferred = None
        self.doc.commitTransaction()
        if self.obj.Sketch is not None and getattr(self.obj.Sketch, "ViewObject", None) is not None:
            self.obj.Sketch.ViewObject.hide()
        self._leave_edit()
        return True

    def reject(self):
        if self._defer(self.reject):
            return False
        if self.created:
            answer = QtGui.QMessageBox.question(
                Gui.getMainWindow(),
                translate("MaxProFrame", "Cutout / Hole"),
                translate("MaxProFrame", "Delete the cutout and its sketch?"),
                QtGui.QMessageBox.Yes | QtGui.QMessageBox.No,
                QtGui.QMessageBox.No,
            )
            if answer != QtGui.QMessageBox.Yes:
                return False
        self.doc.abortTransaction()
        if self.created:
            self._delete_cutout()
        else:
            # Abort undoes the preview; set the values again in case the transaction held nothing.
            restore_expressions(self.obj, self._initial_expressions)
            cut_type, depth = self._initial
            if self.obj.CutType != cut_type:
                self.obj.CutType = cut_type
            if abs(self.obj.ExtrusionLength.Value - depth) > 1e-9:
                self.obj.ExtrusionLength = depth
            self._set_pattern(self._initial_pattern)
            if self._placed_again and self._initial_runs is not None:
                write_runs(self.obj, self._initial_runs)
            elif self._placed_again and hasattr(self.obj, "PathRuns"):
                self.obj.removeProperty("PathRuns")
                self.obj.touch()  # Taking a property away asks for no recompute.
            self._leave_edit()
        self.doc.recompute()
        return True

    def _delete_cutout(self):
        """Remove the new cutout and its sketch in one Undo step, showing the face's object again."""
        base = self.obj.baseObject[0] if self.obj.baseObject else None
        sketch = self.obj.Sketch
        self.doc.openTransaction("Delete Cutout")
        # A Folded Bar folding the cutout folds its base again, in this Undo step: it never links a removed object.
        release_piece(self.obj)
        self.doc.removeObject(self.obj.Name)
        if sketch is not None:
            self.doc.removeObject(sketch.Name)
        self.doc.commitTransaction()
        # A base a Folded Bar folds stays hidden: the bar shows it.
        if base is not None and getattr(base, "ViewObject", None) is not None and not _folded(base):
            base.ViewObject.Visibility = True


def _is_face_and_sketch(selection):
    """Whether ``selection`` (getSelectionEx) is one face of an object and one sketch, in any order."""
    if len(selection) != 2:
        return False
    sketches = [sel for sel in selection if sel.Object.isDerivedFrom("Sketcher::SketchObject")]
    if len(sketches) != 1:
        return False
    (other,) = [sel for sel in selection if sel is not sketches[0]]
    return len(other.SubObjects) == 1 and isinstance(other.SubObjects[0], Part.Face)


class AddExtrudedCutoutCommandClass:
    """Cutout / Hole command: a cut from a sketch on a face."""

    def GetResources(self):
        return {
            # The name of a svg file available in the resources.
            "Pixmap": os.path.join(ICONPATH, "cutout-hole.svg"),
            "CmdType": "AlterDoc",
            "MenuText": QT_TRANSLATE_NOOP("MaxProFrame_AddExtrudeCutout", "Cutout / Hole"),
            "Accel": "M, H",
            "ToolTip": QT_TRANSLATE_NOOP(
                "MaxProFrame_AddExtrudeCutout",
                "<b>Cutout / Hole</b><br><br>Click a planar face of a profile, a trimmed profile, a cutout or a folded bar, then OK: a sketch holding the face outline is created on the face and opened. Draw the hole and close the sketch to cut it.<br><br>Or preselect one face and one sketch to cut with that sketch directly.",
            ),
        }

    def Activated(self):
        """Cut directly with one preselected face and sketch, else open the face panel."""
        if _is_face_and_sketch(Gui.Selection.getSelectionEx()):
            self._create_from_selection()
        else:
            show_panel(CutoutTaskPanel(_selected_items()))

    def _create_from_selection(self):
        """Create an Extruded Cutout object from the selected face and sketch.

        A face of a Folded Bar stands for the face of the tube under the picked point (``segment_at``): the cutout
        cuts that tube and the bar folds it at once; a face on a bend is refused.
        """
        # Get the selected object and face.
        selection = Gui.Selection.getSelectionEx()[0]
        # When user select first the sketch
        if selection.Object.isDerivedFrom("Sketcher::SketchObject"):
            # Get selected sketch
            cutSketch = selection.Object
            # Check if we have any sub-objects (faces) selected.
            selection = Gui.Selection.getSelectionEx()[1]
            if len(selection.SubObjects) == 0:
                raise FrameForgeException("No face selected. Please select a face.")
            face_selection = selection
        # When user select first the object face.
        else:
            # Check if we have any sub-objects (faces) selected.
            if len(selection.SubObjects) == 0:
                raise FrameForgeException("No face selected. Please select a face.")
            face_selection = selection
            # Get selected sketch.
            selection = Gui.Selection.getSelectionEx()[1]
            cutSketch = selection.Object
        # Get selected object and face.
        selected_object = face_selection.Object
        selected_face = [selected_object, face_selection.SubElementNames[0]]
        points = face_selection.PickedPoints
        try:
            # A face of a Folded Bar stands for the face of the tube under the picked point. Resolved here, once, so
            # a bend is refused before the transaction opens, as a face of a bent piece is; make_extruded_cutout keeps
            # the tube face it is given.
            selected_face = list(tube_face(*selected_face, points[0] if points else None))
            _refuse_bend(*selected_face)
        except ValueError as error:
            raise FrameForgeException(str(error)) from None
        selected_object = selected_face[0]

        if cutSketch is None or not selected_object.Shape:
            raise FrameForgeException("Both a valid sketch and an object with a shape must be selected.")

        doc = App.ActiveDocument
        doc.openTransaction("Create Cutout")

        obj = make_extruded_cutout(cutSketch, selected_face)
        folded = _folded(selected_object)
        if folded:
            # The bar folds the cutout in this Undo step: only a recompute of the document has it follow.
            doc.recompute()

        doc.commitTransaction()

        if not folded:
            obj.recompute()

        panel = CreateExtrudedCutoutTaskPanel(obj)
        Gui.Control.showDialog(panel)

    def IsActive(self):
        # Any selection opens the panel, which explains what it cannot use.
        return App.ActiveDocument is not None


add_command("MaxProFrame_AddExtrudeCutout", AddExtrudedCutoutCommandClass())
