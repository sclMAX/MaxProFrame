import os
from collections import namedtuple

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

from freecad.maxproframe._utils import (
    check_choice,
    check_subelement,
    is_extrudedcutout,
    is_foldedbar,
    is_profile,
    is_trimmedbody,
    resolve_object,
)
from freecad.maxproframe.create_profiles_tool import place_in_container_of
from freecad.maxproframe.error_messages import failures as _failures
from freecad.maxproframe.expression_fields import show_user_unit
from freecad.maxproframe.ff_tools import (
    ICONPATH,
    QT_TRANSLATE_NOOP,
    UIPATH,
    add_command,
    get_param_group,
    translate,
)
from freecad.maxproframe.folded_bar import bar_chain, folding_bar, release_piece, segment_at
from freecad.maxproframe.folded_bar_ends import free_end_tubes, is_whole_bar
from freecad.maxproframe.miter_geometry import Member, real_stretch
from freecad.maxproframe.miter_joints import find_joints
from freecad.maxproframe.profile_chain import is_bent, miter_problem
from freecad.maxproframe.qt_lifetime import invalidate_wrapper_on_destroy, keep_alive_until_destroyed
from freecad.maxproframe.recompute_gate import RecomputeGate
from freecad.maxproframe.trimmed_profile import (
    END,
    START,
    BentMember,
    TrimmedProfile,
    ViewProviderTrimmedProfile,
    cut_once,
    ends_whole_once_changed,
    ensure_observer,
    leave_ends_whole,
    set_miter_end,
)
from freecad.maxproframe.ui_forms import load_form

# Remembered state of the panel's "Update automatically" check box.
AUTO_PREVIEW_PARAM = "Miter Auto Preview"
# Marker kinds: a joint that is mitered, a point where three or more profiles meet and are skipped.
JOINT = "joint"
SKIPPED = "skipped"
MARKER_COLORS = {JOINT: (0.0, 0.6, 1.0), SKIPPED: (1.0, 0.0, 0.0)}
# Typing a Gap fires once per keystroke: the preview waits this long for the next one.
GAP_DELAY_MS = 250

# The End Miter previewing a member, and whether the member was visible before it.
_Preview = namedtuple("_Preview", ("obj", "member", "visible"))


def _base_profile(obj):
    """The attached profile under a chain of trimmed profiles and cutouts, or None."""
    while obj is not None:
        if is_trimmedbody(obj):
            obj = obj.TrimmedBody
        elif is_extrudedcutout(obj):
            obj = obj.baseObject[0] if obj.baseObject else None
        elif is_profile(obj):
            return obj if getattr(obj, "Target", None) else None
        else:
            return None
    return None


def _has_splines(obj):
    """Whether ``obj`` has a section of the user's with a spline: its miters may come out with a wrong length."""
    profile = _base_profile(obj)
    if getattr(profile, "Family", "") != "Custom Profile":
        return False
    edges = getattr(getattr(profile.CustomProfile, "Shape", None), "Edges", ())
    return any(isinstance(edge.Curve, (Part.BSplineCurve, Part.BezierCurve)) for edge in edges)


def _clicked_piece(obj, sub="", point=None):
    """The piece a click on ``obj`` stands for: on a Folded Bar, the current piece of its tube under the clicked
    point (else the nearest one), as a click on that tube would; ``obj`` itself otherwise.

    The bar hides its tubes: a miter is made on a tube, against tubes, and the bar folds it.
    """
    if obj is not None and is_foldedbar(obj):
        return segment_at(obj, sub, point, nearest=True).tip
    return obj


def _clicked_pieces(obj, sub="", point=None):
    """(pieces, note) a pick of ``sub`` of ``obj`` at ``point`` stands for (``_clicked_piece``).

    A whole Folded Bar (selected in the tree: no face, no point) stands for the tubes at its free ends; a closed one
    for none, and ``note`` says why (odd/tasks/pending-followups.md, S4d). ``note`` is None otherwise.
    """
    if is_whole_bar(obj, sub, point):
        return free_end_tubes(obj)
    return [_clicked_piece(obj, sub, point)], None


def _click_point(point):
    """The global ``point`` of a click as a vector; None without one (the tree, a script), given as None or the origin."""
    point = App.Vector(*point) if point is not None else App.Vector()
    return point if point.Length > 0 else None


def _preselected():
    """(pieces, notes, clicks) of the selection before the command: on a Folded Bar, the tube nearest each selected
    point of it, or the tubes at its free ends when the whole bar is selected (``_clicked_pieces``). ``clicks``: piece
    Name -> where it was clicked (``_click_point``)."""
    pieces, notes, clicks = [], [], {}
    for selection in Gui.Selection.getSelectionEx():
        obj = selection.Object
        points = list(selection.PickedPoints)
        if not is_foldedbar(obj):
            pieces.append(obj)
            clicks[obj.Name] = _click_point(points[-1] if points else None)
            continue
        picks = [
            (sub, points[index] if index < len(points) else None) for index, sub in enumerate(selection.SubElementNames)
        ]
        for sub, point in picks or [("", None)]:
            found, note = _clicked_pieces(obj, sub, point)
            pieces.extend(found)
            clicks.update((piece.Name, _click_point(point)) for piece in found if piece is not None)
            notes.extend([note] if note else [])
    return pieces, notes, clicks


def _fold_problem(piece, point):
    """Why ``piece`` takes no miter at its end nearest the global ``point``: a Folded Bar folds that end. None when none
    does."""
    bar, profile = folding_bar(piece), _base_profile(piece)
    if bar is None:
        return None
    try:
        segments = bar_chain(bar).segments
    except Exception:
        return None  # It does not fold now, and says why.
    index = [segment.profile for segment in segments].index(profile)
    segment = segments[index]
    other = index + (1 if point.distanceToPoint(segment.end) < point.distanceToPoint(segment.start) else -1)
    if not 0 <= other < len(segments):
        return None
    return translate("MaxProFrame", "{} cannot be cut at its folded corner with {}.").format(
        profile.Label, segments[other].profile.Label
    )


def _built_on(obj):
    """The bodies ``obj`` is built on, through trims and cutouts (``obj`` excluded)."""
    found = []
    while obj is not None:
        if is_trimmedbody(obj):
            obj = obj.TrimmedBody
        elif is_extrudedcutout(obj):
            obj = obj.baseObject[0] if obj.baseObject else None
        else:
            break
        if obj is not None:
            found.append(obj)
    return found


def _alive(obj):
    try:
        return obj.Document is not None
    except Exception:
        return False


def _alive_document(doc):
    try:
        return doc is not None and doc.Name in App.listDocuments()
    except Exception:
        return False


def scene_graph(doc):
    """The scene graph of the 3D view of ``doc``, or None (offscreen or another view type)."""
    try:
        return Gui.getDocument(doc.Name).ActiveView.getSceneGraph()
    except Exception:
        return None


def remove_overlay(overlay):
    """Remove an overlay node added to a scene graph, given as (scene, node) or None."""
    if overlay is not None:
        scene, node = overlay
        try:
            scene.removeChild(node)
        except Exception:
            pass


def marker_group(points, color, size=9):
    """A Coin group drawing the global ``points`` as filled circles ``size`` pixels wide, in ``color``."""
    from pivy import coin

    try:
        index = Gui.getMarkerIndex("CIRCLE_FILLED", size)
    except Exception:
        index = coin.SoMarkerSet.CIRCLE_FILLED_9_9
    group = coin.SoSeparator()
    base_color = coin.SoBaseColor()
    base_color.rgb.setValue(*color)
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, len(points), [(p.x, p.y, p.z) for p in points])
    marker_set = coin.SoMarkerSet()
    marker_set.markerIndex.setValue(index)
    for child in (base_color, coordinates, marker_set):
        group.addChild(child)
    return group


def miters_to_edit(edited):
    """``edited`` and the End Miters of its boundaries that miter back against it."""
    partners = [link[0] for link in edited.TrimmingBoundary]
    back = [edited, edited.TrimmedBody]
    found = [edited]
    for obj in edited.Document.Objects:
        if obj is edited or getattr(obj, "TrimmedProfileType", None) != "End Miter":
            continue
        if obj.TrimmedBody in partners and any(link[0] in back for link in obj.TrimmingBoundary):
            found.append(obj)
    return found


def _global_point(obj, point):
    """``point`` of the path of ``obj`` in document coordinates (paths are local to their container)."""
    group = _base_profile(obj).Target[0].getParentGeoFeatureGroup()
    return group.getGlobalPlacement().multVec(point) if group is not None else point


def _boundary(item, doc, body):
    """The trimming boundary ``item`` of the piece ``body`` with its object found and its sub-elements checked
    (``make_end_miter_profile``)."""
    whole = not isinstance(item, (tuple, list))
    obj, subs = (item, ()) if whole else item
    obj = resolve_object(obj, doc)
    problem = miter_problem(obj, body)
    if problem is not None:
        raise ValueError(problem)
    if whole:
        return obj
    for sub in [subs] if isinstance(subs, str) else subs:
        if sub:
            check_subelement(obj, sub)
    return (obj, subs)


def make_end_miter_profile(
    trimmed_body: "App.DocumentObject | str | None" = None,
    trimming_boundary: "list | None" = None,
    extend: bool = True,
    gap: float = 0.0,
    *,
    end: "str | None" = None,
    doc: "App.Document | None" = None,
) -> "App.DocumentObject":
    """End Miter of ``trimmed_body`` against every boundary, placed in the body's own container.

    ``trimmed_body``: the piece to miter (a profile, or a trim, cutout or drill hole made from one) or its Name in
    ``doc`` (by default the active document); None makes an End Miter without a body in ``doc``. The boundary Names
    are looked up in the document of the body. ``trimming_boundary``: the pieces it is mitered against, each an object
    or its Name, or (object or its Name, sub-element: "" for the whole object, "Face3", a list of them, or a path
    such as "Box.Face3" into a Part or link). ``extend``: the miter extends the body up to the joint. ``gap`` (mm):
    the clearance left at the joint. A bent piece is mitered at its straight ends, at each one a boundary meets.
    ``end``: "Start" or "End" of the path of the body, to miter it only there, when a boundary meets both.
    ValueError, before anything is made, for a Name in no object, a body that is no profile, a piece bent over a single
    arc, a loop against itself, an unknown ``end`` or a sub-element that is not one (the message names the valid ones).
    No transaction, no recompute.
    """
    if end is not None:
        check_choice(end, [START, END], "end")
    if trimmed_body is not None:
        # Imported here, not at the top: create_extend_cut_tool imports this module at its top, so importing it there
        # would be circular.
        from freecad.maxproframe.create_extend_cut_tool import piece_problem

        trimmed_body = resolve_object(trimmed_body, doc)
        # The body check of make_target_joint. None: there is no End Miter yet, so the check that the body is not
        # made from the miter itself has nothing to look for; only "is it a profile or a piece made from one" runs.
        problem = piece_problem(None, trimmed_body) or miter_problem(trimmed_body)
        if problem is not None:
            raise ValueError(problem)
        doc = trimmed_body.Document
    elif doc is None:
        doc = App.ActiveDocument
    trimming_boundary = [_boundary(item, doc, trimmed_body) for item in trimming_boundary or []]

    name = "TrimmedProfile" if trimmed_body is None else f"{trimmed_body.Name}_Mt"
    trimmed_profile = doc.addObject("Part::FeaturePython", name)

    if trimmed_body is not None:
        # The tree shows the profile it trims, e.g. Profile_TC40x40x1.5_001_Mt.
        trimmed_profile.Label = f"{trimmed_body.Label}_Mt"
        place_in_container_of(trimmed_profile, trimmed_body)

    TrimmedProfile(trimmed_profile)

    if getattr(trimmed_profile, "ViewObject", None) is not None:
        ViewProviderTrimmedProfile(trimmed_profile.ViewObject)
    trimmed_profile.TrimmedBody = trimmed_body
    trimmed_profile.TrimmingBoundary = trimming_boundary
    trimmed_profile.MiterExtend = extend
    trimmed_profile.MiterGap = gap
    cut_once(trimmed_profile)
    set_miter_end(trimmed_profile, end)

    trimmed_profile.TrimmedProfileType = "End Miter"
    return trimmed_profile


def _ctrl_held():
    return bool(QtWidgets.QApplication.keyboardModifiers() & QtCore.Qt.KeyboardModifier.ControlModifier)


class EndMiterTaskPanel:
    """Collects whole profiles from canvas clicks and miters every corner they form; of two profiles that meet at both
    of their ends, only the corner nearest the clicks (``_chosen``).

    With ``edited`` (an existing End Miter) the panel only changes Extend and Gap of that
    miter and of the partner miters that cut back against it.

    Without ``edited`` the miters are previewed live, like Create Profile does: the preview
    objects are the End Miters OK keeps, all inside one transaction that Cancel aborts.

    While the panel recomputes, FreeCAD's progress bar runs its timers, keys and clicks: they wait for the
    recompute to end (``_gate``), as an OCC boolean run inside it would wait forever for its threads
    (odd/tasks/panel-recompute-deadlock.md).
    """

    def __init__(self, members=(), edited=None, notes=(), clicks=None):
        ui_file = os.path.join(UIPATH, "create_end_miter.ui")
        self.form = keep_alive_until_destroyed(load_form(ui_file))
        show_user_unit(self.form, ("sb_gap",))
        # FreeCAD may close the dialog without OK, Cancel or closed(): the form is then deleted.
        self.form.destroyed.connect(self._form_gone)
        self._translate_form()
        self.form.remove_button.setIcon(QtGui.QIcon(os.path.join(ICONPATH, "list-remove.svg")))
        self.form.remove_button.clicked.connect(self.remove_selected)

        self.members = []
        # Member name -> the global point it was last clicked at, None without one (``_click_point``).
        self._clicks = dict(clicks or {})
        self._ok_button = None
        self.edited = edited
        self._closed = False
        self._syncing = False
        # Held while the panel recomputes: the previews, selections and buttons asked for meanwhile wait.
        self._gate = RecomputeGate(self._active)
        self.doc = App.ActiveDocument
        # Live preview: member name -> _Preview.
        self._previews = {}
        self._planned = []
        self._previewed = ()
        self._transaction_open = False
        # Message area: the plan, what the last selection explained, then the last preview or OK failure.
        self._lines = []
        self._notes = list(notes)
        self._error = ""
        # (document point, JOINT or SKIPPED) of the planned markers, and the node drawing them.
        self._markers = []
        self._marker_node = None
        self._gap_timer = QtCore.QTimer()
        self._gap_timer.setSingleShot(True)
        self._gap_timer.setInterval(GAP_DELAY_MS)
        self._gap_timer.timeout.connect(self._update_preview)
        if edited is not None:
            self.form.setWindowTitle(translate("MaxProFrame", "Edit Miter"))
            self.form.hint_label.setText(translate("MaxProFrame", "Profile and boundaries of this miter."))
            self.form.remove_button.hide()
            self.form.groupBox_preview.hide()
            self.form.cb_extend.setChecked(getattr(edited, "MiterExtend", False))
            self.form.sb_gap.setValue(edited.MiterGap.Value if hasattr(edited, "MiterGap") else 0.0)
            self._gap_shown = self.form.sb_gap.value()
            self.members = [edited.TrimmedBody] + [link[0] for link in edited.TrimmingBoundary]
        for obj in members:
            self.add_member(obj)
        if edited is None and self.doc is None and self.members:
            self.doc = self.members[0].Document
        self.refresh()
        if edited is None:
            self.form.cb_auto_update.setChecked(get_param_group().GetBool(AUTO_PREVIEW_PARAM, True))
            self.form.cb_auto_update.toggled.connect(self._on_auto_update_toggled)
            self.form.cb_extend.toggled.connect(self._update_preview)
            self.form.sb_gap.valueChanged.connect(self._on_gap_changed)
            self._update_preview()

    def _translate_form(self):
        """Designer strings are not in the catalog: set their translations here."""
        form = self.form
        for setter, text in (
            (form.setWindowTitle, translate("MaxProFrame", "Miter Ends")),
            (form.groupBox_members.setTitle, translate("MaxProFrame", "Profiles")),
            (form.hint_label.setText, translate("MaxProFrame", "Click the profiles to miter (two or more).")),
            (form.remove_button.setText, translate("MaxProFrame", "Remove")),
            (form.groupBox_options.setTitle, translate("MaxProFrame", "Miter")),
            (form.cb_extend.setText, translate("MaxProFrame", "Extend profiles up to the miter")),
            (form.gap_label.setText, translate("MaxProFrame", "Gap")),
            (form.groupBox_preview.setTitle, translate("MaxProFrame", "Preview")),
            (form.cb_auto_update.setText, translate("MaxProFrame", "Update automatically")),
        ):
            setter(text)

    def add_member(self, obj):
        """List ``obj``; one entry per profile: a trim replaces the profile it is built on, and not the reverse."""
        if obj is None or _base_profile(obj) is None or obj in self.members:
            return False
        if any(obj in _built_on(member) for member in self.members):
            return False
        self.members = [member for member in self.members if member not in _built_on(obj)]
        self.members.append(obj)
        return True

    def _member_of(self, obj):
        """The member a preview object of this session stands for, else ``obj`` itself."""
        for preview in self._previews.values():
            if preview.obj == obj:
                return preview.member
        return obj

    def remove_selected(self):
        if self._gate.wait(self.remove_selected):
            return
        rows = {self.form.members_list.row(item) for item in self.form.members_list.selectedItems()}
        self.members = [obj for row, obj in enumerate(self.members) if row not in rows]
        self.refresh()
        self._update_preview()
        self._highlight_members()

    def analysis(self):
        """(usable members, joints, skipped points, errors); joints and points index ``usable``."""
        usable, measured, errors = [], [], []
        ensure_observer()  # No trim may be there yet to release the sections the members keep.
        for obj in self.members:
            problem = miter_problem(obj)
            if problem is not None:
                errors.append(problem)
                continue
            try:
                profile = _base_profile(obj)
                if is_bent(profile):
                    member = BentMember(obj)
                    usable.append(obj)
                    measured.append((member.edge, member.section.BoundBox.DiagonalLength))
                    continue
                sketch, subs = profile.Target
                # Joints are found where the shown bodies end: a trimmed profile may end away from its path ends.
                stretch = real_stretch(sketch.getSubObject(subs[0]), obj.Shape, profile.Shape)
                member = Member(stretch, profile.Shape, profile)
            except Exception as error:
                errors.append(f"{obj.Label}: {error}")
                continue
            usable.append(obj)
            measured.append((member.edge, member.section.BoundBox.DiagonalLength))
        joints, skipped = find_joints(measured) if len(measured) > 1 else ([], [])
        return usable, joints, skipped, errors

    def _chosen(self, usable, joints):
        """(joints to miter, {member index: the end it is cut at}, refusals) of the ``joints`` of ``usable``.

        Of two profiles that meet at two corners, only the one a click on either of them is nearest to, and the end
        there. A corner that a Folded Bar folds is refused when one of its two profiles was clicked; without a click
        it is left out, and refused only when there is no other corner.
        """
        pairs, chosen, ends, refused, left_out = {}, [], {}, [], []
        for joint in joints:
            point = _global_point(usable[joint.first], joint.point)
            pairs.setdefault((joint.first, joint.second), []).append((joint, point))
        for pair, met in pairs.items():
            clicks = [click for click in (self._clicks.get(usable[index].Name) for index in pair) if click is not None]
            kept = met
            if clicks:
                kept = [min(met, key=lambda corner: min(corner[1].distanceToPoint(click) for click in clicks))]
            for joint, point in kept:
                problem = _fold_problem(usable[joint.first], point) or _fold_problem(usable[joint.second], point)
                if problem is not None:
                    (refused if clicks else left_out).append(problem)
                    continue
                chosen.append(joint)
                if len(met) > 1:
                    for index, at_start in joint.ends:
                        # Both corners: every end, as without the property.
                        ends[index] = None if index in ends else START if at_start else END
        return chosen, ends, refused or ([] if chosen else left_out)

    def refresh(self):
        self._plan()
        self._draw_markers()

    def _plan(self):
        """List the members, plan their joints and describe them; the 3D view is left alone."""
        self.members = [obj for obj in self.members if _alive(obj)]
        self.form.members_list.clear()
        for obj in self.members:
            self.form.members_list.addItem(f"{obj.Label} ({obj.Name})")
        self._error = ""

        if self.edited is not None:
            names = ", ".join(obj.Label for obj in miters_to_edit(self.edited))
            self._lines = [translate("MaxProFrame", "Extend and Gap apply to {}.").format(names)]
            self._show_messages()
            return

        usable, joints, skipped, errors = self.analysis()
        joints, ends, refused = self._chosen(usable, joints)
        if refused:
            joints = []
        partners = {}
        for joint in joints:
            # A piece met at both ends of a bent one is one boundary.
            for index, other in ((joint.first, joint.second), (joint.second, joint.first)):
                found = partners.setdefault(index, [])
                if usable[other] not in found:
                    found.append(usable[other])
        # Whole objects: a miter boundary is the partner profile, not one of its faces.
        self._planned = [(usable[index], partners[index], ends.get(index)) for index in sorted(partners)]
        self._markers = [(_global_point(usable[joint.first], joint.point), JOINT) for joint in joints] + [
            (_global_point(usable[point.members[0]], point.point), SKIPPED) for point in skipped
        ]

        lines = []
        if refused:
            lines.extend(refused)
        elif len(self.members) < 2:
            lines.append(translate("MaxProFrame", "Select two or more profiles to miter."))
        elif len(joints) == 1:
            lines.append(translate("MaxProFrame", "1 joint will be created."))
        else:
            lines.append(translate("MaxProFrame", "{} joints will be created.").format(len(joints)))
        for point in skipped:
            x, y, z = (round(value, 1) + 0.0 for value in point.point)
            names = ", ".join(usable[index].Label for index in point.members)
            lines.append(
                translate(
                    "MaxProFrame",
                    "Skipped ({:.1f}, {:.1f}, {:.1f}): three or more profiles meet here and are not mitered ({}).",
                ).format(x, y, z, names)
            )
        lines.extend(
            translate(
                "MaxProFrame",
                "The section of {} has splines: its miters may come out with a wrong length. "
                "Draw the section with lines and arcs.",
            ).format(obj.Label)
            for obj, _partners, _end in self._planned
            if _has_splines(obj)
        )
        lines.extend(errors)
        self._lines = lines
        self._show_messages()

    def _show_messages(self):
        self.form.message_label.setText("\n".join(self._lines + self._notes + ([self._error] if self._error else [])))
        self._enable_ok()

    def _enable_ok(self):
        """OK is disabled while there is no corner to miter."""
        if self._ok_button is not None:
            self._ok_button.setEnabled(self.edited is not None or bool(self._planned))

    def _wanted(self):
        """What the preview must show for the current members, Extend and Gap; () for nothing."""
        if not self._planned:
            return ()
        joints = tuple(
            (member.Name, tuple(obj.Name for obj in partners), end) for member, partners, end in self._planned
        )
        return joints, self.form.cb_extend.isChecked(), round(self.form.sb_gap.value(), 6)

    def _on_auto_update_toggled(self, checked):
        get_param_group(writable=True).SetBool(AUTO_PREVIEW_PARAM, checked)
        self._update_preview()
        self._highlight_members()

    def _on_gap_changed(self, value):
        self._show_status()
        self._gap_timer.start()

    def _active(self):
        """Whether the panel still runs; a form FreeCAD already dropped closes the panel."""
        if self._closed:
            return False
        if self.form is None:
            self._form_gone()
            return False
        return True

    def _form_gone(self, *args):
        if not self._closed:
            self.closed()

    def _update_preview(self, *args, force=False):
        """Make the preview match the panel when Update automatically is checked (or ``force``).

        Asked for while the panel recomputes, it runs right after the recompute, not dropped.
        """
        if not self._active() or self.edited is not None:
            return
        if self._gate.wait(self._forced_preview if force else self._update_preview):
            return
        with self._gate.hold():
            if (force or self.form.cb_auto_update.isChecked()) and self._previewed != self._wanted():
                self._rebuild_preview()
        if not self._closed:
            self._show_status()

    def _forced_preview(self):
        self._update_preview(force=True)

    def _rebuild_preview(self):
        """Update the preview miters; when one fails, discard the whole preview and show why."""
        # Taken before the recompute: a value typed during it is not previewed yet.
        shown = self._wanted()
        extend = self.form.cb_extend.isChecked()
        gap = self.form.sb_gap.value()
        wanted = {member.Name: (member, partners, end) for member, partners, end in self._planned}
        if not self._transaction_open:
            # The miters live in the document of the profiles they cut.
            if self._planned:
                self.doc = self._planned[0][0].Document
            self.doc.openTransaction("Make End Miter Profile")
            self._transaction_open = True
        self._error = ""
        # Removing a selected preview notifies the observer: it is not a user deselection.
        self._syncing = True
        try:
            for name in [name for name in self._previews if name not in wanted]:
                self._drop_preview(name)
            for name, (member, partners, end) in wanted.items():
                preview = self._previews.get(name)
                if preview is None or not _alive(preview.obj):
                    view = getattr(member, "ViewObject", None)
                    visible = view.Visibility if view is not None else None
                    obj = make_end_miter_profile(member, partners, extend, gap)
                    set_miter_end(obj, end)
                    self._previews[name] = _Preview(obj, member, visible)
                    continue
                preview.obj.TrimmingBoundary = partners
                preview.obj.MiterExtend = extend
                preview.obj.MiterGap = gap
                set_miter_end(preview.obj, end)
            # A miter that fails to recompute does not raise: its status tells.
            self.doc.recompute()
            self._error = _failures(preview.obj for preview in self._previews.values())
        except Exception as error:
            self._error = str(error)
        finally:
            self._syncing = False
        if self._error:
            self._discard_preview()
        else:
            self._previewed = shown
        self._show_messages()

    def _drop_preview(self, name):
        """Remove the preview of member ``name`` and show the member as it was before.

        A Folded Bar folding the preview gets the member back first, so it never links a removed object: it folds
        the member again at the next recompute of the document.
        """
        preview = self._previews.pop(name, None)
        if preview is None:
            return
        if _alive(preview.obj):
            release_piece(preview.obj)
            preview.obj.Document.removeObject(preview.obj.Name)
        if preview.visible is not None and _alive(preview.member):
            preview.member.ViewObject.Visibility = preview.visible

    def _folding_bars(self):
        """The Folded Bars folding a preview of this session."""
        shown = [preview.obj for preview in self._previews.values() if _alive(preview.obj)]
        return [bar for obj in shown for bar in obj.InList if is_foldedbar(bar)]

    def _discard_preview(self, form_gone=False):
        """Abort the preview transaction; leftovers (undo disabled) are removed by hand.

        A Folded Bar that folded a preview then folds its tube again, recomputed at once. With ``form_gone``, once FreeCAD
        has deleted the dialog: a recompute runs events, and FreeCAD crashes showing the panels while it deletes them.
        """
        with self._gate.hold():
            self._abort_preview(form_gone)

    def _abort_preview(self, form_gone):
        bars = self._folding_bars()
        # Aborting deletes selected previews: those deselections are not the user's.
        self._syncing = True
        try:
            if self._transaction_open and _alive_document(self.doc):
                try:
                    self.doc.abortTransaction()
                except Exception:
                    pass
            self._transaction_open = False
            for name in list(self._previews):
                self._drop_preview(name)
            if any(_alive(bar) for bar in bars):
                if form_gone:
                    QtCore.QTimer.singleShot(0, self._recompute_alive)
                else:
                    self._recompute_alive()
        finally:
            self._syncing = False
        self._previewed = ()

    def _recompute_alive(self):
        if _alive_document(self.doc):
            self.doc.recompute()

    def _show_status(self):
        if self._previewed != self._wanted():
            text = translate("MaxProFrame", "Pending changes")
        elif self._previews:
            text = translate("MaxProFrame", "Preview updated")
        else:
            text = translate("MaxProFrame", "No preview")
        self.form.status_label.setText(text)

    def markers(self):
        """(document point, JOINT or SKIPPED) of every marker shown."""
        return list(self._markers)

    def _draw_markers(self):
        """Draw the planned markers over the 3D view in place of the previous ones."""
        self._remove_marker_node()
        if self._closed or not self._markers:
            return
        scene = scene_graph(self.doc)
        if scene is None:
            return  # No 3D view (offscreen or another view type): the data is still kept.
        from pivy import coin

        # An annotation is drawn over the shapes, so markers inside a profile stay visible.
        node = coin.SoAnnotation()
        for kind, color in MARKER_COLORS.items():
            points = [point for point, marker_kind in self._markers if marker_kind == kind]
            if points:
                node.addChild(marker_group(points, color))
        scene.addChild(node)
        self._marker_node = (scene, node)

    def _remove_marker_node(self):
        remove_overlay(self._marker_node)
        self._marker_node = None

    def _highlight_members(self):
        """Show every listed member, or its preview, selected as a whole object, never as a face."""
        if self._closed or self._gate.wait(self._highlight_members):
            return
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
            for member in self.members:
                preview = self._previews.get(member.Name)
                obj = preview.obj if preview is not None else member
                parents = obj.Parents
                if parents:
                    top, path = parents[0]
                    Gui.Selection.addSelection(obj.Document.Name, top.Name, path)
                else:
                    Gui.Selection.addSelection(obj.Document.Name, obj.Name)
        finally:
            self._syncing = False

    def _still_selected(self, member):
        """Whether ``member`` or its preview keeps any entry in the selection."""
        preview = self._previews.get(member.Name)
        shown = [member] + ([preview.obj] if preview is not None else [])
        return any(selection.Object in shown for selection in Gui.Selection.getSelectionEx("*"))

    def addSelection(self, doc, obj, sub, point=None):
        if self._syncing or not self._active() or self.edited is not None:
            return
        document = App.getDocument(doc)
        source = document.getObject(getattr(obj, "Name", obj)) if document else None
        # A Folded Bar stands for its tube under the point, the whole bar for the tubes at its free ends; a tube's
        # piece may be a preview miter of this session.
        pieces, note = _clicked_pieces(source, sub, point)
        # The preview hides its member: a click on the preview stands for the member.
        pieces = [self._member_of(piece) for piece in pieces]
        pieces = [piece for piece in pieces if piece is not None and _base_profile(piece) is not None]
        if not pieces and note is None:
            return
        self._notes = [note] if note else []
        click = _click_point(point)
        changed = False
        for source in pieces:
            if _ctrl_held() and source in self.members:
                # Ctrl+click toggles: a listed profile leaves the list.
                self.members.remove(source)
                changed = True
            elif self.add_member(source) or (click is not None and source in self.members):
                # Clicked again, a listed profile takes the new point.
                self._clicks[source.Name] = click
                changed = True
        if changed:
            self._plan()
        else:
            self._show_messages()
        # Never change the selection, the document or the 3D view during FreeCAD's observer dispatch.
        QtCore.QTimer.singleShot(0, self._after_selection)

    def _after_selection(self):
        if not self._active() or self._gate.wait(self._after_selection):
            return
        self._draw_markers()
        self._update_preview()
        self._highlight_members()

    def removeSelection(self, doc, obj, sub):
        # A profile leaves the list once neither it nor its preview has anything selected.
        if self._syncing or not self._active() or self.edited is not None:
            return
        document = App.getDocument(doc)
        source = document.getObject(getattr(obj, "Name", obj)) if document else None
        # No point here: on a Folded Bar the tube nearest the center of the deselected face.
        source = self._member_of(_clicked_piece(source, sub))
        if source in self.members and not self._still_selected(source):
            self.members.remove(source)
            self._plan()
            QtCore.QTimer.singleShot(0, self._after_selection)

    def clearSelection(self, other):
        pass

    def open(self):
        self._highlight_members()

    def modifyStandardButtons(self, box):
        """Keep the OK button (``_enable_ok``)."""
        # The task view deletes the row when the dialog closes: no wrapper may outlive it.
        invalidate_wrapper_on_destroy(box)
        button = box.button(QtGui.QDialogButtonBox.Ok)
        if button is None:
            return
        invalidate_wrapper_on_destroy(button)
        button.destroyed.connect(self._ok_button_gone)
        self._ok_button = button
        self._enable_ok()

    def _ok_button_gone(self, *args):
        self._ok_button = None

    def closed(self):
        # FreeCAD can close the dialog without OK or Cancel (document closed, another dialog shown).
        self.clean()
        if self.edited is None:
            self._discard_preview(form_gone=True)

    def clean(self):
        self._closed = True
        self._gap_timer.stop()
        self._gate.clear()
        self._markers = []
        self._remove_marker_node()
        try:
            Gui.Selection.removeObserver(self)
        except Exception:
            pass
        try:
            Gui.Selection.removeSelectionGate()
        except Exception:
            pass

    def _close_edit(self):
        gui_doc = Gui.getDocument(self.edited.Document.Name)
        if gui_doc is not None and gui_doc.getInEdit() is not None:
            gui_doc.resetEdit()

    def reject(self):
        if self._gate.defer(self.reject):
            # Pressed during a recompute of the panel: Cancel runs once it ends.
            return False
        self.clean()
        if self.edited is not None:
            # Nothing is changed before OK, so there is nothing to restore.
            self._close_edit()
        else:
            self._discard_preview()
            # The profiles were selected to show the panel's list: closed, nothing stays selected.
            Gui.Selection.clearSelection()
        return True

    def accept_edit(self):
        extend = self.form.cb_extend.isChecked()
        gap = self.form.sb_gap.value()
        if gap == self._gap_shown and hasattr(self.edited, "MiterGap"):
            gap = self.edited.MiterGap.Value  # The field shows two decimals: not changed, it is as it was.
        doc = self.edited.Document
        miters = miters_to_edit(self.edited)
        doc.openTransaction("Edit End Miter")
        try:
            # The joint gap is shared: each side of the joint cuts back half of it.
            for obj in miters:
                if (obj.MiterExtend, obj.MiterGap.Value) != (extend, gap) and ends_whole_once_changed(obj):
                    leave_ends_whole(obj)
                obj.MiterExtend = extend
                obj.MiterGap = gap
            # A miter that fails to recompute does not raise: its status tells.
            doc.recompute()
            self._error = _failures(miters)
        except Exception as error:
            self._error = str(error)
        if self._error:
            # Keep the panel open with the miters as they were before OK.
            doc.abortTransaction()
            doc.recompute()
            self._show_messages()
            return False
        doc.commitTransaction()
        self.clean()
        self._close_edit()
        return True

    def accept(self):
        if self._gate.defer(self.accept):
            # Pressed during a recompute of the panel: OK runs once it ends, with the values typed meanwhile.
            return False
        if self.edited is not None:
            # Whatever its recompute is asked meanwhile waits for it to end.
            with self._gate.hold():
                return self.accept_edit()

        if not self._planned:
            return False
        # OK keeps the current values even when the preview is out of date or a Gap edit is pending.
        self._gap_timer.stop()
        self._update_preview(force=True)
        if not self._error:
            # A preview already up to date is not recomputed again: it must still be valid.
            self._error = _failures(preview.obj for preview in self._previews.values())
        if self._error:
            # Nothing invalid is kept: the panel stays open with the error.
            self._discard_preview()
            self._show_messages()
            self._show_status()
            return False
        self.doc.commitTransaction()
        self._transaction_open = False
        self._previews.clear()
        self.clean()
        # The profiles were selected to show the panel's list: closed, nothing stays selected.
        Gui.Selection.clearSelection()
        return True


class CreateEndMiterCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONPATH, "corner-end-miter.svg"),
            "CmdType": "AlterDoc",
            "MenuText": QT_TRANSLATE_NOOP("MaxProFrame_EndMiter", "Create Miter Ends"),
            "Accel": "M, M",
            "ToolTip": QT_TRANSLATE_NOOP(
                "MaxProFrame_EndMiter",
                "<b>Create Miter Ends</b><br><br>Click two or more profiles to miter the corners they form.",
            ),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        pieces, notes, clicks = _preselected()
        panel = EndMiterTaskPanel(pieces, notes=notes, clicks=clicks)
        Gui.Control.showDialog(panel)
        Gui.Selection.addObserver(panel)

    def make_end_miter_profile(self, trimmedBody=None, trimmingBoundary=None):
        return make_end_miter_profile(trimmedBody, trimmingBoundary)


add_command("MaxProFrame_EndMiter", CreateEndMiterCommand())
